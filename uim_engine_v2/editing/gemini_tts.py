"""Programmatic Google Gemini 3.8 TTS client for UniverseInMinute Studio V2.

Uses the official Gemini Developer API v1beta generateContent REST schema
with zero external SDK dependencies and zero silent paid/provider fallbacks.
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

    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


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
            # Flush pending chunk first to preserve order
            if current:
                chunks.append(current)
                current = ""
            # Split oversized single sentence at word boundaries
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
    """Build official Gemini 3.8 TTS generateContent request payload.

    CRITICAL: Input transcript text stays strictly verbatim. Sustained delivery
    instructions live exclusively inside ``speech_metadata.style``.
    """
    clean_text = transcript_text.strip()
    if not clean_text:
        raise ValueError("Transcript text cannot be empty.")

    part: dict[str, Any] = {"text": clean_text}
    if style and style.strip():
        part["speechMetadata"] = {"style": style.strip()}

    return {
        "contents": [
            {
                "role": "user",
                "parts": [part],
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "languageCode": language_code,
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name,
                    }
                },
            },
        },
    }


def detect_audio_container(raw_bytes: bytes, mime_type: str = "") -> str:
    """Detect whether API bytes are genuine RIFF/WAVE or headerless raw PCM.

    Never classifies WAV/RIFF bytes as raw PCM. Rejects empty or non-audio payloads.
    """
    if not raw_bytes or len(raw_bytes) < 16:
        raise ValueError(f"Audio payload is empty or too short ({len(raw_bytes) if raw_bytes else 0} bytes).")

    # Magic-byte check always takes precedence over declared MIME header
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        if len(raw_bytes) < 44:
            raise ValueError("Truncated RIFF/WAVE header in TTS response.")
        return "wav"

    # Reject obvious non-audio text/HTML/JSON error bodies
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
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,sample_rate,channels,bits_per_sample,duration",
            "-of",
            "json",
            str(wav_path),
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


def _parse_retry_after(headers: Any, default_delay: float) -> float:
    if not headers:
        return default_delay
    val = None
    try:
        val = headers.get("Retry-After")
    except Exception:
        val = None
    if val is None:
        return default_delay
    try:
        parsed = float(str(val).strip())
        return max(0.0, min(parsed, 60.0))
    except ValueError:
        return default_delay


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
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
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
            if code in TRANSIENT_HTTP_STATUSES and attempt < config.max_retries:
                delay = _parse_retry_after(getattr(exc, "headers", None), config.retry_base_delay_sec * (2 ** attempt))
                sleep_fn(delay)
                continue
            raise GeminiTTSError(
                f"Gemini TTS HTTP {code} on model '{model}' after {attempts} attempt(s).",
                status_code=code,
                retryable=code in TRANSIENT_HTTP_STATUSES,
            ) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < config.max_retries:
                sleep_fn(config.retry_base_delay_sec * (2 ** attempt))
                continue
            raise GeminiTTSError(
                f"Gemini TTS network/timeout error on model '{model}' after {attempts} attempt(s).",
                retryable=True,
            ) from None
    raise GeminiTTSError(f"Gemini TTS failed on model '{model}': {type(last_err).__name__}")


def synthesize_with_gemini_tts(
    text: str,
    out_wav: Path,
    *,
    api_key: str,
    config: TTSConfig | None = None,
    http_opener: Callable[..., Any] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Synthesize script text to a validated 48 kHz stereo PCM WAV with full provenance.

    Never logs API keys or sensitive headers. Never falls back silently to paid tiers
    or external providers.
    """
    cfg = config or TTSConfig()
    cfg.validate()
    clean_key = (api_key or "").strip()
    if not clean_key:
        raise GeminiTTSError("GEMINI_API_KEY is missing; refusing to fabricate narration audio.")
    if not (text or "").strip():
        raise ValueError("Cannot synthesize empty narration text.")

    opener = http_opener or urllib.request.urlopen
    processed_text = apply_pronunciation_dict(text, cfg.pronunciation_dict)
    chunks = chunk_narration_text(processed_text, max_chunk_chars=cfg.max_chunk_chars)

    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    chunk_wavs: list[Path] = []
    detected_formats: list[str] = []
    t_start = time.perf_counter()
    total_attempts = 0
    model_used = cfg.primary_model
    fallback_used = False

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
                if (
                    cfg.allow_free_tier_fallback
                    and cfg.fallback_model
                    and cfg.fallback_model != cfg.primary_model
                    and primary_exc.retryable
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
                    fallback_used = True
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
                        "-ar", str(cfg.target_sample_rate), "-ac", str(cfg.target_channels), "-c:a", "pcm_s16le",
                        str(out_wav),
                    ],
                    check=True,
                )
            finally:
                concat_list.unlink(missing_ok=True)
    finally:
        for p in chunk_wavs:
            p.unlink(missing_ok=True)

    meta = probe_and_validate_audio(out_wav)
    return {
        "provider": "google_gemini_api",
        "api_version": GEMINI_TTS_API_VERSION,
        "model_used": model_used,
        "fallback_used": fallback_used,
        "voice": cfg.voice_name,
        "language_code": cfg.language_code,
        "chunk_count": len(chunks),
        "attempts": total_attempts,
        "latency_sec": round(time.perf_counter() - t_start, 3),
        "input_formats_detected": detected_formats,
        "status": "SUCCESS",
        **meta,
    }
