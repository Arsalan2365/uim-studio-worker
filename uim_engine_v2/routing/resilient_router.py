"""Resilient Free-Tier Model Router & Circuit Breaker (Phase 3.9).

Extends the Phase 3.6 `specialist_router` registry with:
- Explicit model lifecycle statuses (never conflating registration with free-tier
  or production validation):
  `REGISTERED`, `FREE_TIER_VERIFIED`, `API_PROBE_OK`, `PRODUCTION_VALIDATED`,
  `TEMPORARILY_UNAVAILABLE`, `UNSUPPORTED_OR_PAID`.
- Per-model circuit breaker (CLOSED -> OPEN -> HALF_OPEN) with cooldown timers.
- Retry-After header parsing + bounded exponential backoff with jitter.
- Quota-aware role scheduling that never falls back to paid/unverified models.
- Planning-job-only guard (`allow_network_calls=False` for parallel render workers).
- Honest failure reporting with redacted secrets.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import enum
import json
import os
from pathlib import Path
import random
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request

from .specialist_router import (
    FORBIDDEN_PAID_MODELS,
    GEMINI_API_BASE,
    MODEL_REGISTRY,
    ROLE_POOLS,
    USER_AGENT,
    QuotaExhaustedError,
    RoleType,
    UnsupportedModelError,
    _atomic_write_json,
    _parse_retry_after,
    _redact_secrets,
)


class ModelStatus(str, enum.Enum):
    REGISTERED = "REGISTERED"
    FREE_TIER_VERIFIED = "FREE_TIER_VERIFIED"
    API_PROBE_OK = "API_PROBE_OK"
    PRODUCTION_VALIDATED = "PRODUCTION_VALIDATED"
    TEMPORARILY_UNAVAILABLE = "TEMPORARILY_UNAVAILABLE"
    UNSUPPORTED_OR_PAID = "UNSUPPORTED_OR_PAID"


# Honest baseline classification grounded in Phase 3.8.1–3.8.4 probes and CI runs.
DEFAULT_MODEL_STATUS: dict[str, ModelStatus] = {
    # Production validated in real CI documentary renders (Phases 3.8.1–3.8.4)
    "gemini-3.8-flash-tts": ModelStatus.PRODUCTION_VALIDATED,
    "gemini-3.8-flash-lite-tts": ModelStatus.FREE_TIER_VERIFIED,
    # Verified in AI Studio rate-limit screenshots; API probed ok when not overloaded
    "gemini-3.5-flash-lite": ModelStatus.API_PROBE_OK,
    "gemini-3.1-flash-lite": ModelStatus.API_PROBE_OK,
    "gemini-2.5-flash-lite": ModelStatus.FREE_TIER_VERIFIED,
    "gemini-helium": ModelStatus.FREE_TIER_VERIFIED,
    "gemini-4-hydrogen": ModelStatus.TEMPORARILY_UNAVAILABLE,  # Frequent HTTP 503/timeout in live probes
    "gemini-3.8-flash": ModelStatus.TEMPORARILY_UNAVAILABLE,   # Frequent HTTP 503 in live probes
    "gemini-3.6-flash": ModelStatus.TEMPORARILY_UNAVAILABLE,   # Frequent HTTP 503 in live probes
    "gemini-3-flash-preview": ModelStatus.FREE_TIER_VERIFIED,
    "gemma-4-31b-it": ModelStatus.TEMPORARILY_UNAVAILABLE,     # Frequent HTTP 503/timeout in live probes
    "gemma-4-26b-a4b-it": ModelStatus.TEMPORARILY_UNAVAILABLE, # Frequent HTTP 503/timeout in live probes
    "gemini-decision-2": ModelStatus.UNSUPPORTED_OR_PAID,      # HTTP 404 on v1beta generateContent
    "gemini-decision-1": ModelStatus.REGISTERED,
    "gemini-transcribe-1": ModelStatus.FREE_TIER_VERIFIED,
}


def classify_model_status(model_id: str) -> ModelStatus:
    """Return the honest lifecycle status of any model ID."""
    if model_id in FORBIDDEN_PAID_MODELS:
        return ModelStatus.UNSUPPORTED_OR_PAID
    if model_id not in MODEL_REGISTRY:
        return ModelStatus.UNSUPPORTED_OR_PAID
    return DEFAULT_MODEL_STATUS.get(model_id, ModelStatus.REGISTERED)


@dataclass
class CircuitState:
    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    consecutive_failures: int = 0
    opened_at: float = 0.0
    cooldown_sec: float = 0.0
    last_status_code: int | None = None
    last_error: str = ""
    total_successes: int = 0
    total_failures: int = 0

    def is_available(self, now: float) -> bool:
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN":
            if now - self.opened_at >= self.cooldown_sec:
                self.state = "HALF_OPEN"
                return True
            return False
        # HALF_OPEN allows a single probe attempt
        return True

    def record_success(self) -> None:
        self.state = "CLOSED"
        self.consecutive_failures = 0
        self.opened_at = 0.0
        self.cooldown_sec = 0.0
        self.last_status_code = 200
        self.last_error = ""
        self.total_successes += 1

    def record_failure(
        self,
        now: float,
        *,
        status_code: int | None,
        error: str,
        failure_threshold: int = 2,
        base_cooldown_sec: float = 60.0,
        max_cooldown_sec: float = 900.0,
        retry_after_sec: float | None = None,
    ) -> None:
        self.consecutive_failures += 1
        self.last_status_code = status_code
        self.last_error = _redact_secrets(str(error))[:240]
        self.total_failures += 1

        if status_code in (400, 401, 403, 404):
            # Non-retryable client/unsupported error: open circuit immediately for extended cooldown.
            self.state = "OPEN"
            self.opened_at = now
            self.cooldown_sec = max_cooldown_sec
            return

        if self.consecutive_failures >= failure_threshold or self.state == "HALF_OPEN":
            exp_cd = min(max_cooldown_sec, base_cooldown_sec * (2 ** max(0, self.consecutive_failures - failure_threshold)))
            self.cooldown_sec = max(exp_cd, retry_after_sec or 0.0)
            self.opened_at = now
            self.state = "OPEN"


@dataclass
class CallOutcome:
    ok: bool
    role: str
    model_id: str | None
    status_code: int | None
    text: str = ""
    attempts: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    degraded: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ResilientModelRouter:
    """Centralized, quota-aware, circuit-broken free-tier Gemini router."""

    def __init__(
        self,
        *,
        state_path: Path | None = None,
        allow_network_calls: bool = True,
        failure_threshold: int = 2,
        base_cooldown_sec: float = 60.0,
        max_cooldown_sec: float = 900.0,
        max_backoff_sec: float = 20.0,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], None] | None = None,
        http_poster: Callable[[str, dict[str, str], bytes, int], tuple[int, dict[str, str], bytes]] | None = None,
    ) -> None:
        self.state_path = Path(state_path) if state_path else None
        self.allow_network_calls = allow_network_calls
        self.failure_threshold = failure_threshold
        self.base_cooldown_sec = base_cooldown_sec
        self.max_cooldown_sec = max_cooldown_sec
        self.max_backoff_sec = max_backoff_sec
        self._clock = clock or time.time
        self._sleep = sleeper or time.sleep
        self._http_poster = http_poster or self._default_http_post
        self._lock = threading.Lock()
        self._circuits: dict[str, CircuitState] = {}
        if self.state_path and self.state_path.exists():
            self._load_state()

    def _load_state(self) -> None:
        if not self.state_path or not self.state_path.exists():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            for mid, info in (raw.get("circuits") or {}).items():
                if mid in MODEL_REGISTRY:
                    self._circuits[mid] = CircuitState(**{k: v for k, v in info.items() if k in CircuitState.__dataclass_fields__})
        except Exception:
            pass

    def _save_state(self) -> None:
        if not self.state_path:
            return
        payload = {
            "updated_at": self._clock(),
            "circuits": {mid: asdict(st) for mid, st in self._circuits.items()},
        }
        _atomic_write_json(self.state_path, payload)

    def _get_circuit(self, model_id: str) -> CircuitState:
        if model_id not in self._circuits:
            self._circuits[model_id] = CircuitState()
        return self._circuits[model_id]

    @staticmethod
    def _default_http_post(url: str, headers: dict[str, str], body: bytes, timeout: int) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers.items()) if exc.headers else {}, exc.read()

    def eligible_models_for_role(self, role: RoleType) -> list[str]:
        if role not in ROLE_POOLS:
            raise UnsupportedModelError(f"Unknown role: {role}")
        now = self._clock()
        out: list[str] = []
        for mid in ROLE_POOLS[role]:
            if mid in FORBIDDEN_PAID_MODELS:
                continue
            spec = MODEL_REGISTRY.get(mid)
            if not spec or not spec.free_tier_verified:
                continue
            if self._get_circuit(mid).is_available(now):
                out.append(mid)
        return out

    def snapshot_registry(self) -> dict[str, Any]:
        now = self._clock()
        rows: list[dict[str, Any]] = []
        for mid, spec in MODEL_REGISTRY.items():
            st = self._get_circuit(mid)
            status = classify_model_status(mid)
            if st.state == "OPEN" and (now - st.opened_at) < st.cooldown_sec:
                effective = ModelStatus.TEMPORARILY_UNAVAILABLE.value
            else:
                effective = status.value
            rows.append({
                "model_id": mid,
                "role": spec.role,
                "api_family": spec.api_family,
                "rpm": spec.rpm,
                "rpd": spec.rpd,
                "baseline_status": status.value,
                "effective_status": effective,
                "circuit_state": st.state,
                "consecutive_failures": st.consecutive_failures,
                "total_successes": st.total_successes,
                "total_failures": st.total_failures,
                "last_status_code": st.last_status_code,
            })
        return {
            "allow_network_calls": self.allow_network_calls,
            "forbidden_paid_models_count": len(FORBIDDEN_PAID_MODELS),
            "models": rows,
        }

    def generate_text(
        self,
        *,
        role: RoleType,
        prompt: str,
        system_instruction: str = "",
        max_output_tokens: int = 2048,
        temperature: float = 0.3,
        timeout_sec: int = 45,
        retries_per_model: int = 1,
        api_key: str | None = None,
    ) -> CallOutcome:
        """Execute a free-tier `generateContent` call with retry, backoff, and circuit breaking.

        Always uses `x-goog-api-key` header (never query string).
        Returns `CallOutcome(ok=False, degraded=True)` instead of faking success when unavailable.
        """
        if not self.allow_network_calls:
            return CallOutcome(
                ok=False,
                role=role,
                model_id=None,
                status_code=None,
                error="network_calls_disabled_in_worker_mode",
                degraded=True,
            )

        key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        if not key:
            return CallOutcome(
                ok=False,
                role=role,
                model_id=None,
                status_code=None,
                error="missing_GEMINI_API_KEY",
                degraded=True,
            )

        candidates = self.eligible_models_for_role(role)
        if not candidates:
            return CallOutcome(
                ok=False,
                role=role,
                model_id=None,
                status_code=None,
                error=f"no_available_free_models_for_role:{role}",
                degraded=True,
            )

        payload_dict: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens,
            },
        }
        if system_instruction.strip():
            payload_dict["systemInstruction"] = {"parts": [{"text": system_instruction.strip()}]}
        body = json.dumps(payload_dict).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-goog-api-key": key,
        }

        attempts: list[dict[str, Any]] = []
        last_err = ""
        last_code: int | None = None

        for mid in candidates:
            spec = MODEL_REGISTRY[mid]
            if spec.api_family != "generateContent":
                attempts.append({"model_id": mid, "skipped": f"unsupported_api_family:{spec.api_family}"})
                continue

            url = f"{GEMINI_API_BASE}/{mid}:generateContent"
            for attempt_idx in range(retries_per_model + 1):
                now = self._clock()
                try:
                    status_code, resp_headers, raw = self._http_poster(url, headers, body, timeout_sec)
                except Exception as exc:
                    msg = _redact_secrets(str(exc))
                    last_err = msg
                    last_code = None
                    attempts.append({"model_id": mid, "attempt": attempt_idx + 1, "error": msg[:180]})
                    with self._lock:
                        self._get_circuit(mid).record_failure(
                            now,
                            status_code=None,
                            error=msg,
                            failure_threshold=self.failure_threshold,
                            base_cooldown_sec=self.base_cooldown_sec,
                            max_cooldown_sec=self.max_cooldown_sec,
                        )
                        self._save_state()
                    break

                last_code = status_code
                if status_code == 200:
                    try:
                        parsed = json.loads(raw.decode("utf-8"))
                        text = (
                            parsed.get("candidates", [{}])[0]
                            .get("content", {})
                            .get("parts", [{}])[0]
                            .get("text", "")
                        )
                        if text.strip():
                            with self._lock:
                                self._get_circuit(mid).record_success()
                                self._save_state()
                            attempts.append({"model_id": mid, "attempt": attempt_idx + 1, "status_code": 200})
                            return CallOutcome(
                                ok=True,
                                role=role,
                                model_id=mid,
                                status_code=200,
                                text=text.strip(),
                                attempts=attempts,
                            )
                        last_err = "empty_model_response"
                    except Exception as exc:
                        last_err = f"parse_error:{exc}"
                    attempts.append({"model_id": mid, "attempt": attempt_idx + 1, "status_code": 200, "error": last_err})
                    break

                # Parse Retry-After if present
                ra_raw = None
                for hk, hv in resp_headers.items():
                    if hk.lower() == "retry-after":
                        ra_raw = hv
                        break
                retry_after = _parse_retry_after(ra_raw)
                err_excerpt = _redact_secrets(raw.decode("utf-8", errors="ignore"))[:180]
                last_err = f"HTTP_{status_code}:{err_excerpt}"
                attempts.append({
                    "model_id": mid,
                    "attempt": attempt_idx + 1,
                    "status_code": status_code,
                    "retry_after_sec": retry_after,
                })

                with self._lock:
                    self._get_circuit(mid).record_failure(
                        now,
                        status_code=status_code,
                        error=last_err,
                        failure_threshold=self.failure_threshold,
                        base_cooldown_sec=self.base_cooldown_sec,
                        max_cooldown_sec=self.max_cooldown_sec,
                        retry_after_sec=retry_after,
                    )
                    self._save_state()

                # Do NOT retry non-retryable client/unsupported statuses
                if status_code in (400, 401, 403, 404):
                    break

                if status_code in (429, 500, 502, 503, 504) and attempt_idx < retries_per_model:
                    delay = retry_after if retry_after is not None else min(self.max_backoff_sec, (2.0 ** attempt_idx) * 2.0 + random.uniform(0.1, 0.8))
                    self._sleep(delay)
                    continue
                break

        return CallOutcome(
            ok=False,
            role=role,
            model_id=None,
            status_code=last_code,
            attempts=attempts,
            error=last_err or "all_candidates_failed",
            degraded=True,
        )
