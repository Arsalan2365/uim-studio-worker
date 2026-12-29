"""Programmatic Google Gemini 3.8 TTS client for UniverseInMinute Studio V2.

Phase 3.9.3 additions:
- Classifies HTTP 429 responses into `rate_limit` vs `quota_exhausted` vs `unknown_429`
  using actual provider response bodies (`RetryInfo.retryDelay`, `QuotaFailure`,
  `Retry-After`). Never wastes 5 repeated attempts on exhausted daily quota.
- Stable content/model/voice/style hash caching (`compute_tts_cache_key`) so successful
  chapter audio is never regenerated after a later chapter fails.
- Preserves requested voice (`Charon`) and never silently substitutes voice or model.
- Exposes `probe_gemini_tts_quota` so quota availability is never claimed without an
  actual successful API probe.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable
import urllib.error
import urllib.request

GEMINI_TTS_API_VERSION = "v1beta"
GEMINI_TTS_PRIMARY_MODEL = "gemini-3.8-flash-tts"
GEMINI_TTS_FALLBACK_MODEL = "gemini-3.8-flash-lite-tts"
ALLOWED_FREE_TIER_MODELS = frozenset({GEMINI_TTS_PRIMARY_MODEL, GEMINI_TTS_FALLBACK_MODEL})
TRANSIENT_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})

DEFAULT_PRONUNCIATION_DICT: dict[str, str] = {
    "Urban": "OR-ban",
    "Mehmed": "MEH-med",
    "Bosphorus": "BOS-for-us",
    "Galata": "GAH-lah-tah",
    "Genoese": "jen-oh-EEZ",
    "Iberian": "eye-BEER-ee-an",
    "Theodosian": "thee-uh-DOH-zhun",
    "Byzantium": "bih-ZAN-tee-um",
}


class GeminiTTSError(RuntimeError):
    """Structured error raised by programmatic Gemini TTS synthesis."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        quota_status: str = "error",
        retry_after_sec: float | None = None,
        error_detail: str = "",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.quota_status = quota_status
        self.retry_after_sec = retry_after_sec
        self.error_detail = error_detail


@dataclass(frozen=True)
class TTSConfig:
    primary_model: str = GEMINI_TTS_PRIMARY_MODEL
    fallback_model: str | None = None
    allow_free_tier_fallback: bool = False
    voice_name: str = "Charon"
    style: str = "Calm, authoritative historical documentary narration, measured pace"
    language_code: str = "en-US"
    max_retries: int = 3
    retry_base_delay_sec: float = 1.0
    max_retry_delay_sec: float = 60.0
    max_chunk_chars: int = 1200
    target_sample_rate: int = 48000
    target_channels: int = 2
    timeout_sec: int = 180
    pronunciation_dict: dict[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        if self.primary_model not in ALLOWED_FREE_TIER_MODELS:
            raise ValueError(
                f"Unsupported or disallowed TTS model {self.primary_model!r}; "
                f"allowed free-tier models: {sorted(ALLOWED_FREE_TIER_MODELS)}"
            )
        if self.fallback_model is not None and self.fallback_model not in ALLOWED_FREE_TIER_MODELS:
            raise ValueError(
                f"Disallowed fallback model {self.fallback_model!r}; refusing paid or unknown provider fallback."
            )
        if not self.voice_name.strip():
            raise ValueError("voice_name must be non-empty.")
        if self.max_retries < 0 or self.max_retries > 5:
            raise ValueError("max_retries must be between 0 and 5.")
        if self.max_chunk_chars < 80:
            raise ValueError("max_chunk_chars must be >= 80.")


def compute_tts_cache_key(
    text: str,
    *,
    model: str,
    voice_name: str,
    style: str,
    language_code: str = "en-US",
) -> str:
    """Stable content/model/voice/style hash used for resumable chapter narration caching."""
    normalized = " ".join((text or "").split())
    payload = f"{model}|{voice_name}|{style.strip()}|{language_code}|{normalized}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _parse_duration_seconds(raw_val: Any) -> float | None:
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    m = re.match(r"^(\d+(?:\.\d+)?)s?$", s, flags=re.I)
    if not m:
        return None
    try:
        return max(0.0, float(m.group(1)))
    except ValueError:
        return None


def classify_429_error(
    status_code: int,
    body_text: str = "",
    headers: Any = None,
) -> dict[str, Any]:
    """Classify an HTTP 429 response into `rate_limit` vs `quota_exhausted` vs `unknown_429`."""
    if int(status_code) != 429:
        return {"quota_status": f"http_{status_code}", "retryable": int(status_code) in TRANSIENT_HTTP_STATUSES, "retry_after_sec": None, "detail": ""}

    retry_after_sec: float | None = None
    if headers:
        try:
            ra = headers.get("Retry-After")
            if ra is not None:
                retry_after_sec = _parse_duration_seconds(ra)
        except Exception:
            pass

    parsed_msg = body_text or ""
    quota_ids: list[str] = []
    if body_text:
        try:
            obj = json.loads(body_text)
            err = obj.get("error") if isinstance(obj, dict) else {}
            if isinstance(err, dict):
                parsed_msg = str(err.get("message") or parsed_msg)
                for det in (err.get("details") or []):
                    if not isinstance(det, dict):
                        continue
                    if "retryDelay" in det and retry_after_sec is None:
                        retry_after_sec = _parse_duration_seconds(det.get("retryDelay"))
                    for v in (det.get("violations") or []):
                        if isinstance(v, dict) and v.get("quotaId"):
                            quota_ids.append(str(v["quotaId"]))
        except Exception:
            pass

    combined = f"{parsed_msg} {' '.join(quota_ids)}".lower()

    daily_markers = (
        "perday", "per day", "daily", "rpd", "quota_exhausted",
        "generate_content_free_tier_requests", "exhausted your capacity",
        "billing", "monthly",
    )
    rate_markers = (
        "perminute", "per minute", "rpm", "tpm", "rate limit", "rate_limit",
        "too many requests per", "requests per minute",
    )

    is_daily = any(m in combined for m in daily_markers)
    is_rate = any(m in combined for m in rate_markers)

    # Long provider retry delays (> 120s) indicate exhausted quota window rather than short RPM burst
    if is_daily or (retry_after_sec is not None and retry_after_sec > 120.0):
        return {
            "quota_status": "quota_exhausted",
            "retryable": False,
            "retry_after_sec": retry_after_sec,
            "detail": parsed_msg[:240],
        }
    if is_rate or (retry_after_sec is not None and retry_after_sec <= 120.0):
        return {
            "quota_status": "rate_limit",
            "retryable": True,
            "retry_after_sec": retry_after_sec,
            "detail": parsed_msg[:240],
        }
    return {
        "quota_status": "unknown_429",
        "retryable": True,
        "retry_after_sec": retry_after_sec,
        "detail": parsed_msg[:240],
    }


def apply_pronunciation_dict(text: str, pronunciation_dict: dict[str, str]) -> str:
    """Apply whole-word pronunciation substitutions cleanly without corrupting substrings."""
    if not pronunciation_dict:
        return text
    out = text
    for term, phonetic in sorted(pronunciation_dict.items(), key=lambda kv: -len(kv[0])):
        if not term.strip():
            continue
        pattern = re.compile(rf"\b{re.escape(term)}\b")
        out = pattern.sub(phonetic, out)
    return out


def chunk_narration_text(text: str, *, max_chunk_chars: int = 1200) -> list[str]:
    """Split narration on sentence boundaries preserving exact order without dropping or duplicating text."""
    normalized = " ".join((text or "").split())
    if not normalized:
        raise ValueError("Cannot chunk empty narration text.")
    if len(normalized) <= max_chunk_chars:
        return [normalized]

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", normalized) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if len(sent) > max_chunk_chars:
            if current:
                chunks.append(current)
                current = ""
            words = sent.split()
            part = ""
            for w in words:
                candidate = f"{part} {w}".strip()
                if len(candidate) <= max_chunk_chars:
                    part = candidate
                else:
                    if part:
                        chunks.append(part)
                    part = w
            if part:
                chunks.append(part)
            continue

        candidate = f"{current} {sent}".strip()
        if len(candidate) <= max_chunk_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sent

    if current:
        chunks.append(current)
    return chunks


def build_gemini_38_request_payload(
    transcript_text: str,
    *,
    voice_name: str,
    style: str,
    language_code: str = "en-US",
) -> dict[str, Any]:
    """Build official Gemini 3.8 TTS generateContent request payload."""
    clean_text = transcript_text.strip()
    if not clean_text:
        raise ValueError("Transcript text cannot be empty.")

    part: dict[str, Any] = {"text": clean_text}
    if style and style.strip():
        part["speechMetadata"] = {"style": style.strip()}

    return {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "languageCode": language_code,
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name},
                },
            },
        },
    }


def detect_audio_container(raw_bytes: bytes, mime_type: str = "") -> str:
    """Detect whether API bytes are genuine RIFF/WAVE or headerless raw PCM."""
    if not raw_bytes or len(raw_bytes) < 16:
        raise ValueError(f"Audio payload is empty or too short ({len(raw_bytes) if raw_bytes else 0} bytes).")
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        if len(raw_bytes) < 44:
            raise ValueError("Truncated RIFF/WAVE header in TTS response.")
        return "wav"
    head = raw_bytes[:32].lstrip()
    if head.startswith((b"{", b"[", b"<", b"<!DOCTYPE", b"HTTP/")):
        raise ValueError("TTS payload appears to be text/HTML/JSON rather than audio bytes.")
    mt = (mime_type or "").lower().strip()
    if any(tok in mt for tok in ("audio/l16", "audio/pcm", "pcm", "s16le")):
        if len(raw_bytes) % 2 != 0:
            raise ValueError("Raw 16-bit PCM payload has odd byte length.")
        return "pcm_s16le"
    if "audio/wav" in mt or "audio/x-wav" in mt or "audio/wave" in mt:
        raise ValueError("Response declared audio/wav but lacks valid RIFF/WAVE magic header.")
    raise ValueError(f"Unsupported or unrecognized audio payload format (mime={mime_type!r}).")


def probe_and_validate_audio(wav_path: Path, *, min_duration_sec: float = 0.1) -> dict[str, Any]:
    """Probe WAV with ffprobe and validate codec, sample rate, channels, bit depth, and duration."""
    if not wav_path.is_file() or wav_path.stat().st_size < 1024:
        raise ValueError(f"Invalid or empty WAV file: {wav_path}")
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_name,sample_rate,channels,bits_per_sample,duration",
            "-of", "json", str(wav_path),
        ],
        text=True,
    )
    streams = json.loads(out).get("streams") or []
    if not streams:
        raise ValueError(f"No audio stream found in {wav_path}")
    s = streams[0]
    dur = float(s.get("duration") or 0.0)
    sr = int(s.get("sample_rate") or 0)
    ch = int(s.get("channels") or 0)
    bits = int(s.get("bits_per_sample") or 0)
    codec = str(s.get("codec_name") or "")
    if dur < min_duration_sec:
        raise ValueError(f"Audio duration {dur:.3f}s is below minimum {min_duration_sec:.3f}s: {wav_path}")
    if sr <= 0 or ch <= 0:
        raise ValueError(f"Invalid audio stream parameters (sr={sr}, ch={ch}) in {wav_path}")
    return {
        "codec": codec,
        "sample_rate": sr,
        "channels": ch,
        "bits_per_sample": bits,
        "duration_sec": round(dur, 4),
        "size_bytes": wav_path.stat().st_size,
        "sha256": hashlib.sha256(wav_path.read_bytes()).hexdigest(),
    }


def _parse_retry_after(headers: Any, default_delay: float, *, max_delay: float = 60.0) -> float:
    if not headers:
        return min(default_delay, max_delay)
    val = None
    try:
        val = headers.get("Retry-After")
    except Exception:
        val = None
    parsed = _parse_duration_seconds(val)
    if parsed is None:
        return min(default_delay, max_delay)
    return max(0.0, min(parsed, max_delay))


def _extract_inline_audio(body: dict[str, Any]) -> tuple[bytes, str]:
    candidates = body.get("candidates") or []
    if not candidates:
        raise GeminiTTSError("Gemini TTS returned no candidates.", retryable=False)
    parts = candidates[0].get("content", {}).get("parts") or []
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            raw = base64.b64decode(inline["data"])
            mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
            return raw, mime
    raise GeminiTTSError("Gemini TTS response missing inline audio data.", retryable=False)


def _decode_chunk_to_wav(raw_bytes: bytes, mime_type: str, out_chunk_wav: Path, *, target_sr: int, target_ch: int) -> str:
    kind = detect_audio_container(raw_bytes, mime_type)
    out_chunk_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_in = out_chunk_wav.with_suffix(".in_audio")
    tmp_in.write_bytes(raw_bytes)
    try:
        if kind == "wav":
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(tmp_in),
                "-ar", str(target_sr), "-ac", str(target_ch), "-c:a", "pcm_s16le",
                str(out_chunk_wav),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "s16le", "-ar", "24000", "-ac", "1",
                "-i", str(tmp_in),
                "-ar", str(target_sr), "-ac", str(target_ch), "-c:a", "pcm_s16le",
                str(out_chunk_wav),
            ]
        subprocess.run(cmd, check=True)
    finally:
        tmp_in.unlink(missing_ok=True)
    probe_and_validate_audio(out_chunk_wav)
    return kind


def _read_http_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read()
        return raw.decode("utf-8", errors="replace") if raw else ""
    except Exception:
        return ""


def _call_model_with_retry(
    model: str,
    payload: dict[str, Any],
    *,
    api_key: str,
    config: TTSConfig,
    http_opener: Callable[..., Any],
    sleep_fn: Callable[[float], None],
) -> tuple[bytes, str, int]:
    url = f"https://generativelanguage.googleapis.com/{GEMINI_TTS_API_VERSION}/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    attempts = 0
    last_err: Exception | None = None
    for attempt in range(config.max_retries + 1):
        attempts += 1
        try:
            with http_opener(req, timeout=config.timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            raw_bytes, mime_type = _extract_inline_audio(body)
            return raw_bytes, mime_type, attempts
        except urllib.error.HTTPError as exc:
            last_err = exc
            code = int(exc.code)
            err_body = _read_http_error_body(exc)
            headers = getattr(exc, "headers", None)
            cls = classify_429_error(code, err_body, headers) if code == 429 else {
                "quota_status": f"http_{code}",
                "retryable": code in TRANSIENT_HTTP_STATUSES,
                "retry_after_sec": _parse_retry_after(headers, config.retry_base_delay_sec * (2 ** attempt), max_delay=config.max_retry_delay_sec),
                "detail": err_body[:240],
            }

            # CRITICAL: Do NOT waste repeated attempts on exhausted daily quota!
            if cls["quota_status"] == "quota_exhausted":
                raise GeminiTTSError(
                    f"Gemini TTS quota exhausted (HTTP 429) on model '{model}' after {attempts} attempt(s).",
                    status_code=code,
                    retryable=False,
                    quota_status="quota_exhausted",
                    retry_after_sec=cls["retry_after_sec"],
                    error_detail=cls["detail"],
                ) from None

            # For ambiguous 429, bound retries tightly (at most 1 retry)
            effective_max = min(config.max_retries, 1) if cls["quota_status"] == "unknown_429" else config.max_retries
            if cls["retryable"] and attempt < effective_max:
                default_delay = config.retry_base_delay_sec * (2 ** attempt)
                delay = cls["retry_after_sec"] if cls["retry_after_sec"] is not None else default_delay
                delay = max(0.0, min(float(delay), config.max_retry_delay_sec))
                sleep_fn(delay)
                continue

            raise GeminiTTSError(
                f"Gemini TTS HTTP {code} ({cls['quota_status']}) on model '{model}' after {attempts} attempt(s).",
                status_code=code,
                retryable=bool(cls["retryable"]),
                quota_status=cls["quota_status"],
                retry_after_sec=cls["retry_after_sec"],
                error_detail=cls["detail"],
            ) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < config.max_retries:
                sleep_fn(min(config.retry_base_delay_sec * (2 ** attempt), config.max_retry_delay_sec))
                continue
            raise GeminiTTSError(
                f"Gemini TTS network/timeout error on model '{model}' after {attempts} attempt(s).",
                retryable=True,
                quota_status="network_error",
            ) from None
    raise GeminiTTSError(f"Gemini TTS failed on model '{model}': {type(last_err).__name__}")


def probe_gemini_tts_quota(
    *,
    api_key: str,
    model: str = GEMINI_TTS_PRIMARY_MODEL,
    voice_name: str = "Charon",
    http_opener: Callable[..., Any] | None = None,
    timeout_sec: int = 20,
) -> dict[str, Any]:
    """Perform a tiny real probe; never claims availability without an HTTP 200 audio response."""
    clean_key = (api_key or "").strip()
    if not clean_key:
        return {"available": False, "quota_status": "missing_api_key", "model": model, "voice": voice_name}
    opener = http_opener or urllib.request.urlopen
    payload = build_gemini_38_request_payload(
        "Probe.",
        voice_name=voice_name,
        style="Calm neutral test.",
    )
    url = f"https://generativelanguage.googleapis.com/{GEMINI_TTS_API_VERSION}/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": clean_key},
        method="POST",
    )
    try:
        with opener(req, timeout=timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        _extract_inline_audio(body)
        return {"available": True, "quota_status": "available", "model": model, "voice": voice_name}
    except urllib.error.HTTPError as exc:
        cls = classify_429_error(int(exc.code), _read_http_error_body(exc), getattr(exc, "headers", None))
        return {
            "available": False,
            "quota_status": cls["quota_status"],
            "status_code": int(exc.code),
            "retry_after_sec": cls["retry_after_sec"],
            "model": model,
            "voice": voice_name,
        }
    except Exception as exc:
        return {"available": False, "quota_status": f"probe_error:{type(exc).__name__}", "model": model, "voice": voice_name}


def synthesize_with_gemini_tts(
    text: str,
    out_wav: Path,
    *,
    api_key: str,
    config: TTSConfig | None = None,
    cache_dir: Path | None = None,
    http_opener: Callable[..., Any] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Synthesize script text to a validated 48 kHz stereo PCM WAV with caching & full provenance.

    Never logs API keys. Never silently substitutes voice or model.
    """
    cfg = config or TTSConfig()
    cfg.validate()
    clean_key = (api_key or "").strip()
    if not (text or "").strip():
        raise ValueError("Cannot synthesize empty narration text.")

    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cache_key = compute_tts_cache_key(
        text,
        model=cfg.primary_model,
        voice_name=cfg.voice_name,
        style=cfg.style,
        language_code=cfg.language_code,
    )

    # Resumable cache lookup BEFORE any API call (requires valid probed audio)
    if cache_dir is not None:
        c_root = Path(cache_dir)
        cached_wav = c_root / f"{cache_key}.wav"
        cached_meta = c_root / f"{cache_key}.json"
        if cached_wav.is_file() and cached_meta.is_file():
            try:
                probe = probe_and_validate_audio(cached_wav)
                meta = json.loads(cached_meta.read_text(encoding="utf-8"))
                out_wav.write_bytes(cached_wav.read_bytes())
                meta.update({
                    "cache_hit": True,
                    "cache_key": cache_key,
                    "attempts": 0,
                    "quota_status": "cached",
                    "audio_sha256": probe["sha256"],
                    "duration_sec": probe["duration_sec"],
        "sample_rate": probe["sample_rate"],
        "channels": probe["channels"],
        "codec": probe["codec"],
                })
                return meta
            except Exception:
                pass

    if not clean_key:
        raise GeminiTTSError("GEMINI_API_KEY is missing; refusing to fabricate narration audio.", quota_status="missing_api_key")

    opener = http_opener or urllib.request.urlopen
    processed_text = apply_pronunciation_dict(text, cfg.pronunciation_dict)
    chunks = chunk_narration_text(processed_text, max_chunk_chars=cfg.max_chunk_chars)

    chunk_wavs: list[Path] = []
    detected_formats: list[str] = []
    t_start = time.perf_counter()
    total_attempts = 0
    model_used = cfg.primary_model
    fallback_status = "none"

    try:
        for idx, chunk_text in enumerate(chunks):
            payload = build_gemini_38_request_payload(
                chunk_text,
                voice_name=cfg.voice_name,
                style=cfg.style,
                language_code=cfg.language_code,
            )
            try:
                raw_bytes, mime_type, attempts = _call_model_with_retry(
                    cfg.primary_model,
                    payload,
                    api_key=clean_key,
                    config=cfg,
                    http_opener=opener,
                    sleep_fn=sleep_fn,
                )
                total_attempts += attempts
            except GeminiTTSError as primary_exc:
                # Only fall back when EXPLICITLY opted in AND not daily quota exhausted
                if (
                    cfg.allow_free_tier_fallback
                    and cfg.fallback_model
                    and cfg.fallback_model != cfg.primary_model
                    and primary_exc.retryable
                    and primary_exc.quota_status != "quota_exhausted"
                ):
                    raw_bytes, mime_type, attempts = _call_model_with_retry(
                        cfg.fallback_model,
                        payload,
                        api_key=clean_key,
                        config=cfg,
                        http_opener=opener,
                        sleep_fn=sleep_fn,
                    )
                    total_attempts += attempts
                    model_used = cfg.fallback_model
                    fallback_status = "explicit_free_tier_model_fallback"
                else:
                    raise

            c_path = out_wav.parent / f"._{out_wav.stem}_chunk_{idx:03d}.wav"
            fmt = _decode_chunk_to_wav(
                raw_bytes,
                mime_type,
                c_path,
                target_sr=cfg.target_sample_rate,
                target_ch=cfg.target_channels,
            )
            chunk_wavs.append(c_path)
            detected_formats.append(fmt)

        if len(chunk_wavs) == 1:
            chunk_wavs[0].replace(out_wav)
            chunk_wavs.clear()
        else:
            concat_list = out_wav.parent / f"._{out_wav.stem}_concat.txt"
            concat_list.write_text("\n".join(f"file '{p.name}'" for p in chunk_wavs) + "\n", encoding="utf-8")
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", str(concat_list),
                        "-ar", str(cfg.target_sample_rate), "-ac", str(cfg.target_channels),
                        "-c:a", "pcm_s16le", str(out_wav),
                    ],
                    check=True,
                )
            finally:
                concat_list.unlink(missing_ok=True)
    finally:
        for p in chunk_wavs:
            p.unlink(missing_ok=True)

    probe = probe_and_validate_audio(out_wav)
    receipt = {
        "status": "SUCCESS",
        "provider": "google_gemini_api",
        "model_used": model_used,
        "fallback_used": fallback_status != "none",
        "model": model_used,
        "requested_model": cfg.primary_model,
        "voice": cfg.voice_name,
        "style": cfg.style,
        "language_code": cfg.language_code,
        "duration_sec": probe["duration_sec"],
        "sample_rate": probe["sample_rate"],
        "channels": probe["channels"],
        "codec": probe["codec"],
        "audio_sha256": probe["sha256"],
        "size_bytes": probe["size_bytes"],
        "chunks": len(chunks),
        "detected_formats": detected_formats,
        "input_formats_detected": detected_formats,
        "attempts": total_attempts,
        "quota_status": "ok",
        "fallback_status": fallback_status,
        "cache_hit": False,
        "cache_key": cache_key,
        "elapsed_sec": round(time.perf_counter() - t_start, 3),
    }

    if cache_dir is not None:
        c_root = Path(cache_dir)
        c_root.mkdir(parents=True, exist_ok=True)
        (c_root / f"{cache_key}.wav").write_bytes(out_wav.read_bytes())
        (c_root / f"{cache_key}.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    return receipt
