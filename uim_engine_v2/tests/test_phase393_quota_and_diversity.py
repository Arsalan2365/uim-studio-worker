"""Phase 3.9.3 Deterministic Tests (Zero Live Gemini Quota Consumed).

Covers:
- HTTP 429 classification: rate_limit vs quota_exhausted vs unknown_429
- Zero wasted retries on exhausted daily quota
- Respect for Retry-After / RetryInfo.retryDelay
- No silent voice or model substitution (preserves Charon)
- Stable content/model/voice hash cache reuse (c01 never regenerated when c02 fails)
- Resumable checkpoint recovery & honest quota probe
- Universal visual diversity: semantic title dedup, procedural reconstruction plates,
  anti-adjacent-repeat shot assignment, and justified recurring motifs
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import wave

import numpy as np

from uim_engine_v2.autonomous.documentary_brain import (
    _de_repeat_chapter_shots,
    _title_token_jaccard,
    generate_procedural_chapter_plates,
)
from uim_engine_v2.editing.gemini_tts import (
    GEMINI_TTS_PRIMARY_MODEL,
    GeminiTTSError,
    TTSConfig,
    classify_429_error,
    compute_tts_cache_key,
    probe_gemini_tts_quota,
    synthesize_with_gemini_tts,
)
from uim_engine_v2.qa.multimodal_review import run_multimodal_alignment_review
from uim_engine_v2.qa.viewer_experience import audit_visual_repetition


def _make_valid_wav_bytes(duration_sec: float = 0.5, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    n = int(duration_sec * sr)
    pcm = (np.sin(np.linspace(0, 80, n)) * 8000).astype("<i2")
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


class _FakeResp:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_429(body: dict, retry_after: str | None = None) -> urllib.error.HTTPError:
    hdrs = {"Retry-After": retry_after} if retry_after is not None else {}
    return urllib.error.HTTPError(
        url="https://generativelanguage.googleapis.com/v1beta/models/test",
        code=429,
        msg="Too Many Requests",
        hdrs=hdrs,
        fp=io.BytesIO(json.dumps(body).encode("utf-8")),
    )


class TestPhase393QuotaAndDiversity(unittest.TestCase):
    def test_classify_429_rate_limit_vs_quota_exhausted(self) -> None:
        daily = classify_429_error(
            429,
            json.dumps({
                "error": {
                    "message": "Quota exceeded for quota metric 'GenerateContent' per day.",
                    "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}],
                }
            }),
        )
        self.assertEqual(daily["quota_status"], "quota_exhausted")
        self.assertFalse(daily["retryable"])

        rpm = classify_429_error(
            429,
            json.dumps({
                "error": {
                    "message": "Rate limit exceeded: requests per minute.",
                    "details": [{"retryDelay": "12.5s"}],
                }
            }),
        )
        self.assertEqual(rpm["quota_status"], "rate_limit")
        self.assertTrue(rpm["retryable"])
        self.assertEqual(rpm["retry_after_sec"], 12.5)

        amb = classify_429_error(429, "{}")
        self.assertEqual(amb["quota_status"], "unknown_429")

    def test_exhausted_daily_quota_stops_after_one_attempt(self) -> None:
        calls = {"n": 0}
        sleeps: list[float] = []

        def fake_open(req, timeout=20):
            calls["n"] += 1
            raise _http_429({
                "error": {"message": "Exceeded daily quota (RPD)."}
            })

        with tempfile.TemporaryDirectory() as td:
            cfg = TTSConfig(max_retries=4, allow_free_tier_fallback=True, fallback_model="gemini-3.8-flash-lite-tts")
            with self.assertRaises(GeminiTTSError) as ctx:
                synthesize_with_gemini_tts(
                    "Short test sentence.",
                    Path(td) / "out.wav",
                    api_key="dummy-key",
                    config=cfg,
                    http_opener=fake_open,
                    sleep_fn=sleeps.append,
                )
            self.assertEqual(ctx.exception.quota_status, "quota_exhausted")
            self.assertEqual(calls["n"], 1, "Must NOT waste 5 attempts or fall back on exhausted daily quota")
            self.assertEqual(sleeps, [])

    def test_rate_limit_respects_retry_after_then_succeeds(self) -> None:
        calls = {"n": 0}
        sleeps: list[float] = []
        wav_b64 = base64.b64encode(_make_valid_wav_bytes()).decode("ascii")

        def fake_open(req, timeout=20):
            calls["n"] += 1
            if calls["n"] == 1:
                raise _http_429({"error": {"message": "Too many requests per minute."}}, retry_after="9")
            return _FakeResp({
                "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": wav_b64}}]}}]
            })

        with tempfile.TemporaryDirectory() as td:
            cfg = TTSConfig(max_retries=3, voice_name="Charon")
            rec = synthesize_with_gemini_tts(
                "Hello documentary world.",
                Path(td) / "out.wav",
                api_key="dummy-key",
                config=cfg,
                http_opener=fake_open,
                sleep_fn=sleeps.append,
            )
            self.assertEqual(calls["n"], 2)
            self.assertEqual(sleeps, [9.0])
            self.assertEqual(rec["voice"], "Charon")
            self.assertEqual(rec["model"], GEMINI_TTS_PRIMARY_MODEL)
            self.assertEqual(rec["fallback_status"], "none")

    def test_chapter_cache_reuse_never_regenerates_c01_after_c02_fails(self) -> None:
        wav_b64 = base64.b64encode(_make_valid_wav_bytes()).decode("ascii")
        api_calls: list[str] = []

        def fake_open(req, timeout=20):
            body = json.loads(req.data.decode("utf-8"))
            txt = body["contents"][0]["parts"][0]["text"]
            api_calls.append(txt)
            if "Chapter two" in txt and api_calls.count(txt) == 1:
                raise _http_429({"error": {"message": "Daily quota exhausted."}})
            return _FakeResp({
                "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": wav_b64}}]}}]
            })

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "audio_cache"
            cfg = TTSConfig(voice_name="Charon", max_retries=2)

            # Run 1: c01 succeeds & caches; c02 fails with quota_exhausted
            r1 = synthesize_with_gemini_tts("Chapter one narration.", root / "c01.wav", api_key="k", config=cfg, cache_dir=cache, http_opener=fake_open)
            self.assertFalse(r1["cache_hit"])
            with self.assertRaises(GeminiTTSError):
                synthesize_with_gemini_tts("Chapter two narration.", root / "c02.wav", api_key="k", config=cfg, cache_dir=cache, http_opener=fake_open)

            # Run 2: resume — c01 MUST be cache hit with ZERO API calls; c02 synthesizes
            calls_before = len(api_calls)
            r1_resume = synthesize_with_gemini_tts("Chapter one narration.", root / "c01_resume.wav", api_key="k", config=cfg, cache_dir=cache, http_opener=fake_open)
            self.assertTrue(r1_resume["cache_hit"])
            self.assertEqual(r1_resume["attempts"], 0)
            self.assertEqual(r1_resume["quota_status"], "cached")
            self.assertEqual(len(api_calls), calls_before, "c01 must NOT be regenerated on resume")

            r2_resume = synthesize_with_gemini_tts("Chapter two narration.", root / "c02_resume.wav", api_key="k", config=cfg, cache_dir=cache, http_opener=fake_open)
            self.assertFalse(r2_resume["cache_hit"])
            self.assertEqual(len(api_calls), calls_before + 1)

    def test_cache_key_changes_with_voice_model_or_text(self) -> None:
        k1 = compute_tts_cache_key("Text A.", model="gemini-3.8-flash-tts", voice_name="Charon", style="Calm")
        k2 = compute_tts_cache_key("Text A.", model="gemini-3.8-flash-tts", voice_name="Fenrir", style="Calm")
        k3 = compute_tts_cache_key("Text A.", model="gemini-3.8-flash-lite-tts", voice_name="Charon", style="Calm")
        k4 = compute_tts_cache_key("Text B.", model="gemini-3.8-flash-tts", voice_name="Charon", style="Calm")
        self.assertEqual(len({k1, k2, k3, k4}), 4)

    def test_honest_quota_probe_never_claims_available_on_429(self) -> None:
        def fake_429(req, timeout=20):
            raise _http_429({"error": {"message": "Per day quota exhausted."}})
        res = probe_gemini_tts_quota(api_key="dummy", http_opener=fake_429)
        self.assertFalse(res["available"])
        self.assertEqual(res["quota_status"], "quota_exhausted")

    def test_universal_visual_diversity_dedup_procedural_and_derepeat(self) -> None:
        # Semantic title dedup catches near-identical names
        self.assertGreaterEqual(
            _title_token_jaccard("File:Mechanism of Antikythera 150 BC 191431.jpg", "File:Mechanism of Antikythera 150 BC 191434.jpg"),
            0.85,
        )
        self.assertLess(
            _title_token_jaccard("File:Mechanism of Antikythera.jpg", "File:Island Harbor Dusk.jpg"),
            0.5,
        )

        # Procedural reconstruction plates fill shortfall cleanly with honest labeling
        with tempfile.TemporaryDirectory() as td:
            plates = generate_procedural_chapter_plates(
                topic="Apollo Guidance Computer",
                chapter_id="c03",
                chapter_title="Core Rope Memory",
                category="engineering",
                ch_dir=Path(td),
                needed_count=2,
                existing_count=1,
            )
            self.assertEqual(len(plates), 2)
            self.assertTrue(all(pl["is_reconstruction"] for pl in plates))
            self.assertEqual(len({pl["sha256"] for pl in plates}), 2)

        # Anti-adjacent-repeat eliminates consecutive identical assets when >= 2 assets exist
        assets = [
            {"rel_path": "assets/c01/a1.png", "sha256": "sha1"},
            {"rel_path": "assets/c01/a2.png", "sha256": "sha2"},
            {"rel_path": "assets/c01/a3.png", "sha256": "sha3"},
        ]
        shots = [
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/a1.png", "asset_id": "sha1"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/a1.png", "asset_id": "sha1"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/a1.png", "asset_id": "sha1"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/a1.png", "asset_id": "sha1"},
        ]
        fixed = _de_repeat_chapter_shots(shots, assets)
        rep = audit_visual_repetition(fixed)
        self.assertEqual(len(rep["adjacent_repeats"]), 0)

    def test_multimodal_review_includes_sampled_timestamps_field(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = run_multimodal_alignment_review(
                video_path=Path(td) / "none.mp4",
                chapters=[],
                out_dir=Path(td),
                enabled=False,
            )
            self.assertEqual(res["status"], "HOLD")
            self.assertIn("sampled_timestamps", res)
            self.assertIn("evidence_samples", res)


if __name__ == "__main__":
    unittest.main()
