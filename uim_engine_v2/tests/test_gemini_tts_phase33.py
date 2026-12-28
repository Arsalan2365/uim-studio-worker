"""Phase 3.3 unit tests for programmatic Gemini 3.8 TTS (100% mocked, zero network)."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import wave

from uim_engine_v2.editing import episode_pipeline
from uim_engine_v2.editing.gemini_tts import (
    DEFAULT_PRONUNCIATION_DICT,
    GEMINI_TTS_FALLBACK_MODEL,
    GEMINI_TTS_PRIMARY_MODEL,
    GeminiTTSError,
    TTSConfig,
    apply_pronunciation_dict,
    build_gemini_38_request_payload,
    chunk_narration_text,
    detect_audio_container,
    synthesize_with_gemini_tts,
)


def _make_pcm_bytes(duration_s: float = 0.25, sr: int = 24000) -> bytes:
    n_samples = int(duration_s * sr)
    return b"\x00\x01" * n_samples


def _make_wav_bytes(duration_s: float = 0.25, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(_make_pcm_bytes(duration_s, sr))
    return buf.getvalue()


class _FakeHTTPResp:
    def __init__(self, body_dict: dict) -> None:
        self._data = json.dumps(body_dict).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> _FakeHTTPResp:
        return self

    def __exit__(self, *args) -> None:
        return None


def _audio_body(raw_bytes: bytes, mime_type: str = "audio/wav") -> dict:
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": base64.b64encode(raw_bytes).decode("ascii"),
                            }
                        }
                    ]
                }
            }
        ]
    }


class TestGemini38TTSPhase33(unittest.TestCase):
    def test_schema_keeps_style_out_of_transcript(self) -> None:
        text = "In fourteen fifty-three, Constantinople stood between two worlds."
        style = "Calm, authoritative documentary narration"
        payload = build_gemini_38_request_payload(text, voice_name="Charon", style=style, language_code="en-US")
        part = payload["contents"][0]["parts"][0]
        self.assertEqual(part["text"], text)
        self.assertNotIn("Calm", part["text"])
        self.assertEqual(part["speechMetadata"]["style"], style)
        self.assertNotIn("speaker", part["speechMetadata"])  # single-speaker omits speaker
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(
            payload["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Charon",
        )

    def test_wav_and_pcm_detection_and_rejection(self) -> None:
        wav_b = _make_wav_bytes(0.2)
        pcm_b = _make_pcm_bytes(0.2)
        self.assertEqual(detect_audio_container(wav_b, "audio/wav"), "wav")
        # Even if MIME erroneously claims PCM, RIFF/WAVE magic wins (never treat WAV as headerless PCM!)
        self.assertEqual(detect_audio_container(wav_b, "audio/l16"), "wav")
        self.assertEqual(detect_audio_container(pcm_b, "audio/l16;rate=24000"), "pcm_s16le")
        with self.assertRaises(ValueError):
            detect_audio_container(b"", "audio/wav")
        with self.assertRaises(ValueError):
            detect_audio_container(b"<html>error</html>", "audio/wav")
        with self.assertRaises(ValueError):
            detect_audio_container(b'{"error":"bad"}', "audio/l16")
        with self.assertRaises(ValueError):
            detect_audio_container(pcm_b, "audio/wav")  # declared WAV but missing RIFF magic

    def test_chunk_ordering_no_loss_no_duplication(self) -> None:
        sents = [f"Sentence number {i} describes a historical turning point clearly." for i in range(1, 10)]
        full = " ".join(sents)
        chunks = chunk_narration_text(full, max_chunk_chars=140)
        self.assertGreater(len(chunks), 2)
        self.assertEqual(" ".join(chunks), full)

    def test_pronunciation_substitutions(self) -> None:
        out = apply_pronunciation_dict("Urban built artillery for Mehmed near the Bosphorus and Galata.", DEFAULT_PRONUNCIATION_DICT)
        self.assertIn("OR-ban", out)
        self.assertIn("MEH-med", out)
        self.assertIn("BOS-for-us", out)
        self.assertIn("GAH-lah-tah", out)
        # Ensure whole-word boundary avoids corrupting substrings like "Suburban"
        self.assertEqual(apply_pronunciation_dict("Suburban area", DEFAULT_PRONUNCIATION_DICT), "Suburban area")

    def test_synthesize_wav_and_pcm_end_to_end_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "test_wav.wav"
            seen_headers: list[dict] = []

            def opener_wav(req, timeout=180):
                seen_headers.append(dict(req.header_items()))
                self.assertIn(GEMINI_TTS_PRIMARY_MODEL, req.full_url)
                self.assertNotIn("key=", req.full_url)  # API key never in URL query string
                return _FakeHTTPResp(_audio_body(_make_wav_bytes(0.3), "audio/wav"))

            prov = synthesize_with_gemini_tts(
                "Short test narration sentence.",
                out_wav,
                api_key="TEST_FAKE_KEY_NEVER_LOGGED",
                http_opener=opener_wav,
            )
            self.assertEqual(prov["status"], "SUCCESS")
            self.assertEqual(prov["provider"], "google_gemini_api")
            self.assertEqual(prov["model_used"], GEMINI_TTS_PRIMARY_MODEL)
            self.assertEqual(prov["sample_rate"], 48000)
            self.assertEqual(prov["channels"], 2)
            self.assertEqual(prov["input_formats_detected"], ["wav"])
            self.assertNotIn("TEST_FAKE_KEY_NEVER_LOGGED", json.dumps(prov))

            # Raw PCM path
            out_pcm = Path(td) / "test_pcm.wav"
            prov_pcm = synthesize_with_gemini_tts(
                "Raw PCM test sentence.",
                out_pcm,
                api_key="TEST_FAKE_KEY_NEVER_LOGGED",
                http_opener=lambda req, timeout=180: _FakeHTTPResp(_audio_body(_make_pcm_bytes(0.3), "audio/l16")),
            )
            self.assertEqual(prov_pcm["input_formats_detected"], ["pcm_s16le"])
            self.assertEqual(prov_pcm["sample_rate"], 48000)

    def test_http_429_retry_after_and_bounded_limit(self) -> None:
        calls = {"n": 0}
        sleeps: list[float] = []

        def opener_429_then_ok(req, timeout=180):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "2.5"}, None)
            return _FakeHTTPResp(_audio_body(_make_wav_bytes(0.25), "audio/wav"))

        with tempfile.TemporaryDirectory() as td:
            prov = synthesize_with_gemini_tts(
                "Retry test.",
                Path(td) / "r.wav",
                api_key="FAKE",
                config=TTSConfig(max_retries=2),
                http_opener=opener_429_then_ok,
                sleep_fn=sleeps.append,
            )
            self.assertEqual(calls["n"], 2)
            self.assertEqual(sleeps, [2.5])
            self.assertEqual(prov["attempts"], 2)

        # Verify bounded retry stops strictly at max_retries + 1
        calls2 = {"n": 0}

        def opener_always_503(req, timeout=180):
            calls2["n"] += 1
            raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", {}, None)

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(GeminiTTSError) as ctx:
                synthesize_with_gemini_tts(
                    "Fail test.",
                    Path(td) / "f.wav",
                    api_key="FAKE",
                    config=TTSConfig(max_retries=2),
                    http_opener=opener_always_503,
                    sleep_fn=lambda _: None,
                )
            self.assertEqual(calls2["n"], 3)
            self.assertEqual(ctx.exception.status_code, 503)

    def test_missing_key_missing_audio_and_no_paid_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(GeminiTTSError):
                synthesize_with_gemini_tts("Hi.", Path(td) / "x.wav", api_key="")

            with self.assertRaises(GeminiTTSError):
                synthesize_with_gemini_tts(
                    "Hi.",
                    Path(td) / "y.wav",
                    api_key="FAKE",
                    http_opener=lambda req, timeout=180: _FakeHTTPResp({"candidates": [{"content": {"parts": [{"text": "oops"}]}}]}),
                )

        # Disallowed paid/unknown fallback model must raise ValueError
        with self.assertRaises(ValueError):
            TTSConfig(fallback_model="openai-tts-1", allow_free_tier_fallback=True).validate()
        with self.assertRaises(ValueError):
            TTSConfig(primary_model="gemini-2.5-pro-preview-tts").validate()

    def test_explicit_free_tier_fallback_only_when_enabled(self) -> None:
        seen_models: list[str] = []

        def opener_primary_fail(req, timeout=180):
            if GEMINI_TTS_PRIMARY_MODEL in req.full_url:
                seen_models.append(GEMINI_TTS_PRIMARY_MODEL)
                raise urllib.error.HTTPError(req.full_url, 429, "Quota", {}, None)
            seen_models.append(GEMINI_TTS_FALLBACK_MODEL)
            return _FakeHTTPResp(_audio_body(_make_wav_bytes(0.25), "audio/wav"))

        with tempfile.TemporaryDirectory() as td:
            prov = synthesize_with_gemini_tts(
                "Fallback test.",
                Path(td) / "fb.wav",
                api_key="FAKE",
                config=TTSConfig(
                    primary_model=GEMINI_TTS_PRIMARY_MODEL,
                    fallback_model=GEMINI_TTS_FALLBACK_MODEL,
                    allow_free_tier_fallback=True,
                    max_retries=0,
                ),
                http_opener=opener_primary_fail,
                sleep_fn=lambda _: None,
            )
            self.assertEqual(prov["model_used"], GEMINI_TTS_FALLBACK_MODEL)
            self.assertTrue(prov["fallback_used"])
            self.assertEqual(seen_models, [GEMINI_TTS_PRIMARY_MODEL, GEMINI_TTS_FALLBACK_MODEL])

    def test_episode_pipeline_uses_gemini_38_model(self) -> None:
        self.assertEqual(episode_pipeline.GEMINI_TTS_MODEL, "gemini-3.8-flash-tts")


if __name__ == "__main__":
    unittest.main()
