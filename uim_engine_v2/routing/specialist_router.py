"""Unified Specialist Free-Tier Model Router & Persistent Quota Scheduler (Phase 3.6).

Recovers and hardens the legacy V3 role separation (`00_model_router.py`) into the
Unified V2 engine with:
- Strictly separated specialist roles (`visual_director`, `script_director`,
  `visual_qa`, `decision_filter`, `workhorse`, `tts`, `transcription`).
- Verified free-tier-only allowlist (zero silent fallback to `0/0` paid models).
- Persistent file-locked quota ledger (`fcntl.flock` + atomic temp-file replace)
  enforcing per-model RPM sliding windows, UTC-day RPD caps, and cooldowns.
- Deterministic SHA-256 prompt/model/config response caching with TTL invalidation.
- `Retry-After` handling, bounded exponential backoff, and secret-free logging.

NOTE ON GLOBAL ENFORCEMENT:
Independent GitHub Actions runners do not share an atomic in-memory or local-disk
database across concurrent jobs. `PersistentQuotaLedger` provides strict atomic
enforcement across threads/processes sharing the same filesystem (and persists across
runs when cached), and supports conservative per-runner quota caps via
`runner_share_fraction` (e.g., 0.5 for 2 parallel jobs). Never treat isolated
runner files as a globally atomic database without an external lock store.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Literal
import urllib.error
import urllib.request

from ..editing.gemini_tts import (
    ALLOWED_FREE_TIER_MODELS as TTS_ALLOWED_FREE_MODELS,
    GEMINI_TTS_FALLBACK_MODEL,
    GEMINI_TTS_PRIMARY_MODEL,
)

RoleType = Literal[
    "visual_director",
    "script_director",
    "visual_qa",
    "decision_filter",
    "workhorse",
    "tts",
    "transcription",
    "sound_director",
    "image_generation",
]

USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class UnsupportedModelError(ValueError):
    """Raised when a model is paid (`0/0`), unverified, or disallowed for the role."""


class QuotaExhaustedError(RuntimeError):
    """Raised when every eligible free model in a role pool is exhausted or cooling down."""


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    display_name: str
    role: RoleType
    rpm: int
    rpd: int
    tpm: int
    free_tier_verified: bool
    supports_media_generation: bool = False
    deprecation_note: str = ""
    api_family: str = "generateContent"


# Verified strictly against user-provided Google AI Studio Rate Limit screenshots (2026-12-29).
MODEL_REGISTRY: dict[str, ModelSpec] = {
    # Visual Director (planners/directors ONLY — NOT image or video generators)
    "gemini-helium": ModelSpec(
        "gemini-helium", "Gemini Helium", "visual_director", rpm=5, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    "gemini-4-hydrogen": ModelSpec(
        "gemini-4-hydrogen", "Gemini 4 Hydrogen", "visual_director", rpm=5, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    # Script Director (Flash family ONLY — keeps Helium/Hydrogen pool reserved for visual planning)
    "gemini-3.8-flash": ModelSpec(
        "gemini-3.8-flash", "Gemini 3.8 Flash", "script_director", rpm=5, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    "gemini-3.6-flash": ModelSpec(
        "gemini-3.6-flash", "Gemini 3.6 Flash", "script_director", rpm=5, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    "gemini-3-flash-preview": ModelSpec(
        "gemini-3-flash-preview", "Gemini 3 Flash", "script_director", rpm=5, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    # Visual QA (high-RPD open weights hosted on Gemini API)
    "gemma-4-31b-it": ModelSpec(
        "gemma-4-31b-it", "Gemma 4 31B", "visual_qa", rpm=30, rpd=14_400, tpm=16_000, free_tier_verified=True
    ),
    "gemma-4-26b-a4b-it": ModelSpec(
        "gemma-4-26b-a4b-it", "Gemma 4 26B", "visual_qa", rpm=30, rpd=14_400, tpm=16_000, free_tier_verified=True
    ),
    # Decision / Filter (Decisions API — calibrated pass/fail, zero output tokens)
    "gemini-decision-2": ModelSpec(
        "gemini-decision-2", "Gemini Decision 2", "decision_filter",
        rpm=200, rpd=10_000, tpm=50_000, free_tier_verified=True, api_family="decisions",
    ),
    "gemini-decision-1": ModelSpec(
        "gemini-decision-1", "Gemini Decision 1", "decision_filter",
        rpm=200, rpd=10_000, tpm=50_000, free_tier_verified=True, api_family="decisions",
    ),
    # Workhorse (fast, inexpensive formatting, extraction, metadata, summarization)
    "gemini-3.5-flash-lite": ModelSpec(
        "gemini-3.5-flash-lite", "Gemini 3.5 Flash Lite", "workhorse", rpm=15, rpd=500, tpm=250_000, free_tier_verified=True
    ),
    "gemini-3.1-flash-lite": ModelSpec(
        "gemini-3.1-flash-lite", "Gemini 3.1 Flash Lite", "workhorse", rpm=15, rpd=500, tpm=250_000, free_tier_verified=True
    ),
    "gemini-2.5-flash-lite": ModelSpec(
        "gemini-2.5-flash-lite", "Gemini 2.5 Flash Lite", "workhorse", rpm=10, rpd=20, tpm=250_000, free_tier_verified=True
    ),
    # TTS (delegates strictly to verified Phase 3.3 `editing/gemini_tts.py` models)
    GEMINI_TTS_PRIMARY_MODEL: ModelSpec(
        GEMINI_TTS_PRIMARY_MODEL, "Gemini 3.8 Flash TTS", "tts", rpm=3, rpd=10, tpm=10_000, free_tier_verified=True
    ),
    GEMINI_TTS_FALLBACK_MODEL: ModelSpec(
        GEMINI_TTS_FALLBACK_MODEL, "Gemini 3.8 Flash Lite TTS", "tts", rpm=3, rpd=10, tpm=10_000, free_tier_verified=True
    ),
    # Transcription candidate (Live/STT API — evaluated vs local faster-whisper CPU)
    "gemini-transcribe-1": ModelSpec(
        "gemini-transcribe-1", "Gemini Transcribe 1", "transcription",
        rpm=30, rpd=300, tpm=100_000, free_tier_verified=True, api_family="transcribe",
    ),
}

# Verified `0/0` paid or shut-down models — ALWAYS rejected by the router.
FORBIDDEN_PAID_MODELS: frozenset[str] = frozenset({
    "gemini-4-carbon",
    "gemini-4-neon",
    "gemini-3.1-pro",
    "gemini-3.1-pro-preview",
    "gemini-2-flash",
    "gemini-2-flash-lite",
    "gemini-2.5-pro-preview-tts",
    "gemini-2.5-flash-preview-tts",  # Shuts down Jan 30, 2027 — excluded from active rotation
    "gemini-nano-banana-3",
    "gemini-nano-banana-2.1",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3-pro-image",
    "gemini-2.5-flash-image",
    "gemini-omni-1.2-flash",
    "genie-4",
    "lyria-4",
    "lyria-3-pro",
    "lyria-3-clip",
    "deep-research-pro-preview",
    "computer-use-preview",
    "imagen-4.0-generate",
})

ROLE_POOLS: dict[RoleType, tuple[str, ...]] = {
    "visual_director": ("gemini-helium", "gemini-4-hydrogen"),
    "script_director": ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3-flash-preview"),
    "visual_qa": ("gemma-4-31b-it", "gemma-4-26b-a4b-it"),
    "decision_filter": ("gemini-decision-2", "gemini-decision-1"),
    "workhorse": ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"),
    "tts": (GEMINI_TTS_PRIMARY_MODEL, GEMINI_TTS_FALLBACK_MODEL),
    "transcription": ("gemini-transcribe-1",),
}

ALLOWED_FREE_MODEL_IDS: frozenset[str] = frozenset(MODEL_REGISTRY.keys())


def _utc_day(now_ts: float | None = None) -> str:
    return dt.datetime.fromtimestamp(now_ts if now_ts is not None else time.time(), tz=dt.timezone.utc).strftime("%Y-%m-%d")


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _redact_secrets(text: str) -> str:
    if not text:
        return text
    for env_name in ("GEMINI_API_KEY", "GEMINI_API_KEYS", "GOOGLE_API_KEY", "GITHUB_TOKEN", "CLOUDFLARE_API_TOKEN"):
        val = os.environ.get(env_name, "")
        if val and len(val) >= 6:
            text = text.replace(val, "[REDACTED]")
    return text


def _parse_retry_after(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        secs = float(raw.strip())
        return max(0.0, min(secs, 300.0))
    except ValueError:
        return None


@dataclass
class TranscriptionDecision:
    backend: Literal["faster-whisper", "gemini-transcribe-1"]
    reason: str
    estimated_free_rpd: int | None


def choose_transcription_backend(
    *,
    audio_duration_sec: float,
    prefer_zero_quota: bool = True,
    gemini_transcribe_rpd_remaining: int = 300,
) -> TranscriptionDecision:
    """Select between local CPU `faster-whisper` and free `gemini-transcribe-1` (300 RPD)."""
    if prefer_zero_quota or gemini_transcribe_rpd_remaining <= 5:
        return TranscriptionDecision(
            backend="faster-whisper",
            reason="Zero-quota deterministic CPU word-level alignment (no API dependency).",
            estimated_free_rpd=None,
        )
    if audio_duration_sec <= 600.0:
        return TranscriptionDecision(
            backend="gemini-transcribe-1",
            reason="Short clip within 300 RPD free quota; offloads CPU decode.",
            estimated_free_rpd=gemini_transcribe_rpd_remaining,
        )
    return TranscriptionDecision(
        backend="faster-whisper",
        reason="Long-form audio (>10 min) routed to unlimited local faster-whisper CPU.",
        estimated_free_rpd=None,
    )


class PersistentQuotaLedger:
    """File-locked persistent RPM/RPD/cooldown ledger shared across local processes."""

    def __init__(
        self,
        ledger_path: Path,
        *,
        runner_share_fraction: float = 1.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not (0.1 <= runner_share_fraction <= 1.0):
            raise ValueError("runner_share_fraction must be between 0.1 and 1.0")
        self.ledger_path = Path(ledger_path)
        self.lock_path = self.ledger_path.with_suffix(".lock")
        self.runner_share_fraction = runner_share_fraction
        self._clock = clock
        self._thread_lock = threading.Lock()
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def _effective_limit(self, raw_limit: int) -> int:
        return max(1, int(raw_limit * self.runner_share_fraction))

    def _load(self) -> dict[str, Any]:
        if not self.ledger_path.is_file():
            return {"version": "3.6", "day": _utc_day(self._clock()), "models": {}, "notes": "local_atomic_only"}
        try:
            data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        except Exception:
            return {"version": "3.6", "day": _utc_day(self._clock()), "models": {}, "notes": "recovered_corrupt"}
        today = _utc_day(self._clock())
        if data.get("day") != today:
            data = {"version": "3.6", "day": today, "models": {}, "notes": "daily_reset"}
        return data

    def _with_lock(self, fn: Callable[[dict[str, Any]], Any]) -> Any:
        with self._thread_lock:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.lock_path, "a+", encoding="utf-8") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
                try:
                    state = self._load()
                    result = fn(state)
                    _atomic_write_json(self.ledger_path, state)
                    return result
                finally:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def try_reserve(self, model_id: str) -> tuple[bool, str]:
        spec = MODEL_REGISTRY.get(model_id)
        if spec is None or not spec.free_tier_verified:
            return False, "model_not_in_free_allowlist"
        now = self._clock()
        rpm_cap = self._effective_limit(spec.rpm)
        rpd_cap = self._effective_limit(spec.rpd)

        def _op(state: dict[str, Any]) -> tuple[bool, str]:
            entry = state["models"].setdefault(model_id, {"count_today": 0, "recent_ts": [], "cooldown_until": 0.0, "last_latency_sec": None, "errors": 0})
            if now < float(entry.get("cooldown_until", 0.0)):
                return False, f"cooldown:{entry['cooldown_until'] - now:.1f}s"
            recent = [t for t in entry.get("recent_ts", []) if now - float(t) < 60.0]
            entry["recent_ts"] = recent
            if int(entry.get("count_today", 0)) >= rpd_cap:
                return False, f"rpd_exhausted:{entry['count_today']}/{rpd_cap}"
            if len(recent) >= rpm_cap:
                return False, f"rpm_exhausted:{len(recent)}/{rpm_cap}"
            entry["count_today"] = int(entry.get("count_today", 0)) + 1
            entry["recent_ts"].append(now)
            return True, "reserved"

        return self._with_lock(_op)

    def record_outcome(
        self,
        model_id: str,
        *,
        ok: bool,
        latency_sec: float | None = None,
        cooldown_sec: float = 0.0,
    ) -> None:
        now = self._clock()

        def _op(state: dict[str, Any]) -> None:
            entry = state["models"].setdefault(model_id, {"count_today": 0, "recent_ts": [], "cooldown_until": 0.0, "last_latency_sec": None, "errors": 0})
            if latency_sec is not None:
                entry["last_latency_sec"] = round(latency_sec, 3)
            if not ok:
                entry["errors"] = int(entry.get("errors", 0)) + 1
            if cooldown_sec > 0.0:
                entry["cooldown_until"] = max(float(entry.get("cooldown_until", 0.0)), now + cooldown_sec)

        self._with_lock(_op)

    def snapshot(self) -> dict[str, Any]:
        return self._with_lock(lambda s: json.loads(json.dumps(s)))


class ResponseCache:
    """Deterministic SHA-256 disk cache keyed by `(role, model_id, prompt, config)`."""

    def __init__(self, cache_dir: Path, *, default_ttl_sec: float = 86_400.0 * 7) -> None:
        self.cache_dir = Path(cache_dir)
        self.default_ttl_sec = default_ttl_sec
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(role: str, model_id: str, prompt: str, config: dict[str, Any] | None = None) -> str:
        payload = json.dumps(
            {"role": role, "model": model_id, "prompt": prompt, "config": config or {}},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, key: str, *, now: float | None = None) -> dict[str, Any] | None:
        p = self.cache_dir / f"{key}.json"
        if not p.is_file():
            self.misses += 1
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            ts = now if now is not None else time.time()
            if ts - float(data.get("created_at", 0.0)) > float(data.get("ttl_sec", self.default_ttl_sec)):
                self.misses += 1
                return None
            self.hits += 1
            return data.get("response")
        except Exception:
            self.misses += 1
            return None

    def put(self, key: str, response: dict[str, Any], *, ttl_sec: float | None = None, now: float | None = None) -> None:
        p = self.cache_dir / f"{key}.json"
        _atomic_write_json(
            p,
            {
                "created_at": now if now is not None else time.time(),
                "ttl_sec": ttl_sec if ttl_sec is not None else self.default_ttl_sec,
                "response": response,
            },
        )

    def invalidate(self, key: str) -> bool:
        p = self.cache_dir / f"{key}.json"
        if p.is_file():
            p.unlink()
            return True
        return False


@dataclass
class RoutingDecision:
    role: RoleType
    model_used: str
    cache_hit: bool
    attempts: int
    fallback_used: bool
    skipped_models: list[str] = field(default_factory=list)
    latency_sec: float = 0.0
    text: str = ""
    raw_response: dict[str, Any] = field(default_factory=dict)


TransportFn = Callable[[str, dict[str, Any], str], tuple[int, dict[str, Any], dict[str, str]]]


def _default_urllib_transport(url: str, payload: dict[str, Any], api_key: str) -> tuple[int, dict[str, Any], dict[str, str]]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, body, headers
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
        try:
            body = json.loads(exc.read().decode("utf-8", errors="replace"))
        except Exception:
            body = {"error": {"message": _redact_secrets(str(exc))}}
        return exc.code, body, headers


class SpecialistModelRouter:
    """Role-separated, quota-aware, strictly free-tier Gemini model router."""

    def __init__(
        self,
        *,
        ledger: PersistentQuotaLedger,
        cache: ResponseCache | None = None,
        api_key: str | None = None,
        transport: TransportFn | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        max_retries_per_model: int = 2,
        base_backoff_sec: float = 1.0,
        max_backoff_sec: float = 16.0,
    ) -> None:
        self.ledger = ledger
        self.cache = cache
        self._api_key = api_key
        self._transport = transport or _default_urllib_transport
        self._sleeper = sleeper
        self.max_retries_per_model = max_retries_per_model
        self.base_backoff_sec = base_backoff_sec
        self.max_backoff_sec = max_backoff_sec

    def _resolve_api_key(self) -> str:
        key = self._api_key or os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")
        if not key:
            raise RuntimeError("Missing GEMINI_API_KEY (free-tier API key required; never logged).")
        return key

    def validate_model_for_role(self, role: RoleType, model_id: str) -> ModelSpec:
        if model_id in FORBIDDEN_PAID_MODELS:
            raise UnsupportedModelError(f"Model '{model_id}' is paid (0/0 quota) or deprecated and forbidden.")
        spec = MODEL_REGISTRY.get(model_id)
        if spec is None or not spec.free_tier_verified:
            raise UnsupportedModelError(f"Model '{model_id}' is not in the verified free-tier allowlist.")
        if role not in ROLE_POOLS or model_id not in ROLE_POOLS[role]:
            raise UnsupportedModelError(f"Model '{model_id}' is not permitted for role '{role}'.")
        if role == "tts" and model_id not in TTS_ALLOWED_FREE_MODELS:
            raise UnsupportedModelError(f"TTS model '{model_id}' is outside Phase 3.3 verified free TTS allowlist.")
        return spec

    def route_text(
        self,
        role: RoleType,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        preferred_model: str | None = None,
        use_cache: bool = True,
    ) -> RoutingDecision:
        if role == "tts":
            raise UnsupportedModelError("Use `editing.gemini_tts.synthesize_gemini_tts` for TTS narration.")
        if role not in ROLE_POOLS:
            raise UnsupportedModelError(f"Unknown role: {role}")

        candidates = list(ROLE_POOLS[role])
        if preferred_model is not None:
            self.validate_model_for_role(role, preferred_model)
            candidates = [preferred_model] + [m for m in candidates if m != preferred_model]

        skipped: list[str] = []
        total_attempts = 0
        for idx, model_id in enumerate(candidates):
            self.validate_model_for_role(role, model_id)
            cache_key = ResponseCache.make_key(role, model_id, prompt, config)
            if use_cache and self.cache is not None:
                cached = self.cache.get(cache_key)
                if cached is not None:
                    return RoutingDecision(
                        role=role,
                        model_used=model_id,
                        cache_hit=True,
                        attempts=0,
                        fallback_used=idx > 0,
                        skipped_models=skipped,
                        text=self._extract_text(cached),
                        raw_response=cached,
                    )

            api_key = self._resolve_api_key()
            url = f"{GEMINI_API_BASE}/{model_id}:generateContent"
            payload: dict[str, Any] = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
            if config:
                payload["generationConfig"] = config

            for attempt in range(self.max_retries_per_model + 1):
                ok_res, reason = self.ledger.try_reserve(model_id)
                if not ok_res:
                    skipped.append(f"{model_id}:{reason}")
                    break
                total_attempts += 1
                t0 = time.monotonic()
                status, body, headers = self._transport(url, payload, api_key)
                latency = time.monotonic() - t0
                if 200 <= status < 300:
                    self.ledger.record_outcome(model_id, ok=True, latency_sec=latency)
                    if use_cache and self.cache is not None:
                        self.cache.put(cache_key, body)
                    return RoutingDecision(
                        role=role,
                        model_used=model_id,
                        cache_hit=False,
                        attempts=total_attempts,
                        fallback_used=idx > 0,
                        skipped_models=skipped,
                        latency_sec=round(latency, 3),
                        text=self._extract_text(body),
                        raw_response=body,
                    )
                if status in (429, 500, 502, 503, 504):
                    retry_after = _parse_retry_after(headers.get("retry-after"))
                    backoff = min(self.max_backoff_sec, self.base_backoff_sec * (2 ** attempt))
                    wait_s = retry_after if retry_after is not None else backoff
                    self.ledger.record_outcome(model_id, ok=False, latency_sec=latency, cooldown_sec=wait_s)
                    if attempt < self.max_retries_per_model:
                        self._sleeper(wait_s)
                        continue
                    skipped.append(f"{model_id}:http_{status}_exhausted")
                    break
                # Non-retryable 4xx (e.g. model unavailable) -> cool down briefly and try next free model
                self.ledger.record_outcome(model_id, ok=False, latency_sec=latency, cooldown_sec=60.0)
                skipped.append(f"{model_id}:http_{status}")
                break

        raise QuotaExhaustedError(
            f"All eligible free models exhausted for role '{role}': {skipped}"
        )

    @staticmethod
    def _extract_text(response: dict[str, Any]) -> str:
        cands = response.get("candidates") or []
        if not cands:
            return str(response.get("text", ""))
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()


# --- Phase 4.8: Sound Director Role & Cloudflare Workers AI FLUX Provider ---
CLOUDFLARE_AI_BASE = "https://api.cloudflare.com/client/v4/accounts"
CLOUDFLARE_FLUX_FREE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CLOUDFLARE_DAILY_FREE_NEURONS = 10_000
CLOUDFLARE_FLUX_ESTIMATED_NEURONS_PER_IMAGE = 110

MODEL_REGISTRY.setdefault(
    CLOUDFLARE_FLUX_FREE_MODEL,
    ModelSpec(
        CLOUDFLARE_FLUX_FREE_MODEL,
        "Cloudflare Workers AI FLUX.1 Schnell",
        "image_generation",
        rpm=10,
        rpd=80,
        tpm=0,
        free_tier_verified=True,
        supports_media_generation=True,
        api_family="cloudflare_workers_ai",
    ),
)

ROLE_POOLS["sound_director"] = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
ROLE_POOLS["image_generation"] = (CLOUDFLARE_FLUX_FREE_MODEL,)


class CloudflareFluxProvider:
    """Free-tier Cloudflare Workers AI FLUX image generator with truthful fallback.

    Enforces the 10,000 daily free Neurons cap and never fabricates image output
    when credentials, quota, or network access are unavailable.
    """

    def __init__(
        self,
        *,
        account_id: str | None = None,
        api_token: str | None = None,
        model_id: str = CLOUDFLARE_FLUX_FREE_MODEL,
        daily_neuron_cap: int = CLOUDFLARE_DAILY_FREE_NEURONS,
        transport: Callable[..., Any] | None = None,
    ) -> None:
        self.account_id = (account_id if account_id is not None else os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")).strip()
        self.api_token = (api_token if api_token is not None else os.environ.get("CLOUDFLARE_API_TOKEN", "")).strip()
        self.model_id = model_id
        self.daily_neuron_cap = max(0, int(daily_neuron_cap))
        self.neurons_used_session = 0
        self._transport = transport

    def is_configured(self) -> bool:
        return bool(self.account_id and self.api_token)

    def endpoint_url(self) -> str:
        return f"{CLOUDFLARE_AI_BASE}/{self.account_id}/ai/run/{self.model_id}"

    def generate_image(
        self,
        prompt: str,
        *,
        steps: int = 4,
        out_path: Path | None = None,
        timeout_sec: int = 45,
        allow_network: bool = True,
    ) -> dict[str, Any]:
        if not self.is_configured():
            return {
                "ok": False,
                "status": "unavailable",
                "provider": "cloudflare_workers_ai",
                "model_id": self.model_id,
                "reason": "cloudflare_credentials_missing",
            }
        if not allow_network:
            return {
                "ok": False,
                "status": "unavailable",
                "provider": "cloudflare_workers_ai",
                "model_id": self.model_id,
                "reason": "network_disabled",
            }
        if self.neurons_used_session + CLOUDFLARE_FLUX_ESTIMATED_NEURONS_PER_IMAGE > self.daily_neuron_cap:
            return {
                "ok": False,
                "status": "quota_exhausted",
                "provider": "cloudflare_workers_ai",
                "model_id": self.model_id,
                "reason": "cloudflare_free_tier_neuron_cap_reached",
            }
        payload = json.dumps({"prompt": str(prompt)[:1000], "steps": max(1, min(8, int(steps)))}).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        try:
            if self._transport is not None:
                raw = self._transport(self.endpoint_url(), payload, headers, timeout_sec)
            else:
                req = urllib.request.Request(self.endpoint_url(), data=payload, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    raw = resp.read()
        except Exception as exc:
            return {
                "ok": False,
                "status": "error",
                "provider": "cloudflare_workers_ai",
                "model_id": self.model_id,
                "reason": _redact_secrets(f"{type(exc).__name__}: {exc}"),
            }

        img_bytes: bytes | None = None
        if isinstance(raw, (bytes, bytearray)) and raw[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1"):
            img_bytes = bytes(raw)
        else:
            try:
                parsed = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
                b64_img = ((parsed.get("result") or {}).get("image") if isinstance(parsed, dict) else None)
                if b64_img:
                    import base64
                    img_bytes = base64.b64decode(b64_img)
            except Exception:
                img_bytes = None

        if not img_bytes:
            return {
                "ok": False,
                "status": "error",
                "provider": "cloudflare_workers_ai",
                "model_id": self.model_id,
                "reason": "empty_or_invalid_image_payload",
            }
        self.neurons_used_session += CLOUDFLARE_FLUX_ESTIMATED_NEURONS_PER_IMAGE
        saved = None
        if out_path is not None:
            p = Path(out_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(img_bytes)
            saved = str(p)
        return {
            "ok": True,
            "status": "generated",
            "provider": "cloudflare_workers_ai",
            "model_id": self.model_id,
            "bytes": len(img_bytes),
            "path": saved,
            "neurons_used_session": self.neurons_used_session,
        }


def get_router_capability_snapshot() -> dict[str, Any]:
    """Return a secret-free summary of active specialist roles and provider readiness."""
    cf = CloudflareFluxProvider()
    return {
        "roles": sorted({spec.role for spec in MODEL_REGISTRY.values()} | {"sound_director", "image_generation"}),
        "free_tier_models": sorted(mid for mid, spec in MODEL_REGISTRY.items() if spec.free_tier_verified),
        "gemini_api_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "cloudflare_flux_configured": cf.is_configured(),
        "cloudflare_flux_model": cf.model_id,
        "tts_fallback_chain": list(TTS_ALLOWED_FREE_MODELS),
    }
