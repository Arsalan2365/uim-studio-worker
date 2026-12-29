"""Phase 3.9.4 End-to-End Tests: Full Process Checkpoint Recovery, Evidence-Grounded
Semantic Visual Intelligence, and Narration-Relevance Shot Reassignment.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from uim_engine_v2.autonomous.documentary_brain import (
    _reassign_chapter_shots_by_relevance,
    build_autonomous_episode,
    compute_narration_asset_relevance,
)
from uim_engine_v2.editing.gemini_tts import GeminiTTSError, compute_tts_cache_key
from uim_engine_v2.visual_intelligence.semantic_plates import (
    extract_evidence_dates,
    extract_evidence_entities,
    generate_evidence_grounded_plates,
)


def _write_wav(path: Path, duration_sec: float = 1.0, sr: int = 48000) -> str:
    import hashlib
    n = int(duration_sec * sr)
    pcm = (np.sin(np.linspace(0, 120, n)) * 6000).astype("<i2")
    stereo = np.stack([pcm, pcm], axis=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase394EndToEndResumeAndSemantics(unittest.TestCase):
    def test_end_to_end_build_episode_checkpoint_pause_and_full_resume(self) -> None:
        """Actually runs build_autonomous_episode -> c02 quota_exhausted -> restart -> c01 cache hit (0 API calls) -> consistent manifest."""
        fake_evidence = [
            {
                "id": "ev1",
                "title": "Apollo Guidance Computer",
                "url": "https://en.wikipedia.org/wiki/Apollo_Guidance_Computer",
                "excerpt": "In 1966 MIT delivered the Block II Apollo Guidance Computer. In 1969 it guided Apollo 11 to the lunar surface.",
            },
            {
                "id": "ev2",
                "title": "Core Rope Memory",
                "url": "https://en.wikipedia.org/wiki/Core_rope_memory",
                "excerpt": "Core rope memory stored software permanently inside woven copper wire and ferrite cores.",
            },
        ]
        fake_chapters_run1 = [
            {
                "chapter_id": "c01", "eyebrow": "ACT I", "title": "Guidance Origins",
                "subtitle": "MIT 1966", "mood": "engineering", "evidence_refs": ["ev1"],
                "narration": "In 1966 engineers delivered the Block II guidance computer for lunar navigation.",
            },
            {
                "chapter_id": "c02", "eyebrow": "ACT II", "title": "Core Rope Memory",
                "subtitle": "Woven Software", "mood": "discovery", "evidence_refs": ["ev2"],
                "narration": "Core rope memory wove binary instructions directly through miniature ferrite cores.",
            },
        ]

        api_calls: list[str] = []
        fail_c02_once = {"flag": True}

        def fake_tts(text, out_wav, *, api_key, config, cache_dir=None, **kwargs):
            ck = compute_tts_cache_key(
                text, model=config.primary_model, voice_name=config.voice_name,
                style=config.style, language_code=config.language_code,
            )
            c_wav = Path(cache_dir) / f"{ck}.wav"
            c_meta = Path(cache_dir) / f"{ck}.json"
            if c_wav.is_file() and c_meta.is_file():
                out_wav.write_bytes(c_wav.read_bytes())
                m = json.loads(c_meta.read_text(encoding="utf-8"))
                m.update({"cache_hit": True, "attempts": 0, "quota_status": "cached"})
                return m

            api_calls.append(text[:24])
            if "Core rope memory" in text and fail_c02_once["flag"]:
                fail_c02_once["flag"] = False
                raise GeminiTTSError("quota exhausted", status_code=429, retryable=False, quota_status="quota_exhausted")

            sha = _write_wav(Path(out_wav), duration_sec=2.0)
            rec = {
                "model": config.primary_model, "voice": config.voice_name,
                "duration_sec": 2.0, "audio_sha256": sha,
                "attempts": 1, "quota_status": "ok", "fallback_status": "none", "cache_hit": False,
            }
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            c_wav.write_bytes(Path(out_wav).read_bytes())
            c_meta.write_text(json.dumps(rec), encoding="utf-8")
            return rec

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            # RUN 1: c01 succeeds & checkpoints, c02 fails with quota_exhausted
            with patch("uim_engine_v2.autonomous.documentary_brain.fetch_wikipedia_evidence", return_value=fake_evidence), \
                 patch("uim_engine_v2.autonomous.documentary_brain.generate_chapters_script", return_value=(fake_chapters_run1, {"mode": "test"})), \
                 patch("uim_engine_v2.autonomous.documentary_brain.synthesize_with_gemini_tts", side_effect=fake_tts), \
                 patch("uim_engine_v2.autonomous.documentary_brain.time.sleep"):
                with self.assertRaises(GeminiTTSError) as ctx:
                    build_autonomous_episode(
                        topic="Apollo Guidance Computer",
                        category="engineering",
                        target_duration_sec=60.0,
                        out_dir=out_dir,
                        api_key="dummy-key",
                        voice_name="Charon",
                        synthesize_tts=True,
                        max_tts_revisions=0,
                        allow_network_assets=False,
                    )
            self.assertEqual(ctx.exception.quota_status, "quota_exhausted")
            self.assertEqual(len(api_calls), 2)

            ck = json.loads((out_dir / "tts_checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(ck["status"], "paused_quota_exhausted")
            self.assertEqual(ck["resume_from_chapter"], "c02")
            self.assertEqual(ck["chapters"]["c01"]["status"], "completed")
            self.assertEqual(ck["chapters"]["c02"]["status"], "failed")

            # RUN 2: restart build_autonomous_episode — MUST reload draft_chapters.json
            # (script generator NOT even called!), restore c01 from cache with 0 API calls,
            # synthesize c02 only, and emit consistent canonical manifest!
            api_calls_before_resume = len(api_calls)
            with patch("uim_engine_v2.autonomous.documentary_brain.fetch_wikipedia_evidence", side_effect=AssertionError("Should reuse saved evidence")), \
                 patch("uim_engine_v2.autonomous.documentary_brain.generate_chapters_script", side_effect=AssertionError("Should reuse saved draft_chapters")), \
                 patch("uim_engine_v2.autonomous.documentary_brain.synthesize_with_gemini_tts", side_effect=fake_tts), \
                 patch("uim_engine_v2.autonomous.documentary_brain.time.sleep"):
                plan = build_autonomous_episode(
                    topic="Apollo Guidance Computer",
                    category="engineering",
                    target_duration_sec=60.0,
                    out_dir=out_dir,
                    api_key="dummy-key",
                    voice_name="Charon",
                    synthesize_tts=True,
                    max_tts_revisions=0,
                    allow_network_assets=False,
                )

            # Exactly ONE new API call (c02 only — c01 restored from cache!)
            self.assertEqual(len(api_calls) - api_calls_before_resume, 1)
            self.assertIn("Core rope memory", api_calls[-1])

            ck_done = json.loads((out_dir / "tts_checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(ck_done["status"], "completed")
            self.assertTrue(ck_done["chapters"]["c01"]["cache_hit"])
            self.assertEqual(ck_done["chapters"]["c01"]["attempts"], 0)
            self.assertFalse(ck_done["chapters"]["c02"]["cache_hit"])
            self.assertEqual(ck_done["chapters"]["c02"]["attempts"], 1)

            # Verify canonical manifest matches checkpoint hashes & voice
            c01_m = plan["chapters"][0]
            c02_m = plan["chapters"][1]
            self.assertEqual(c01_m["audio_sha256"], ck_done["chapters"]["c01"]["audio_sha256"])
            self.assertEqual(c02_m["audio_sha256"], ck_done["chapters"]["c02"]["audio_sha256"])
            self.assertEqual(c01_m["tts_receipt"]["voice"], "Charon")
            self.assertTrue(plan["script_generation"]["resumed_from_checkpoint"])

    def test_semantic_plates_require_real_evidence_no_generic_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # Empty/fact-poor evidence returns [] (honest editorial fallback, ZERO decorative boxes!)
            empty_res = generate_evidence_grounded_plates(
                topic="Unknown Subject",
                chapter_id="c01",
                chapter_title="Overview",
                category="history",
                evidence=[],
                chapter_evidence_refs=[],
                ch_dir=Path(td),
                needed_count=2,
            )
            self.assertEqual(empty_res, [])

            # Fact-rich evidence builds real timeline + entity diagram + comparison with provenance
            ev = [
                {
                    "id": "e1",
                    "title": "Voyager 1",
                    "url": "https://en.wikipedia.org/wiki/Voyager_1",
                    "excerpt": "NASA launched Voyager 1 in 1977 to study Jupiter and Saturn. In 2012 Voyager 1 entered interstellar space.",
                },
                {
                    "id": "e2",
                    "title": "Pale Blue Dot",
                    "url": "https://en.wikipedia.org/wiki/Pale_Blue_Dot",
                    "excerpt": "Carl Sagan requested the Pale Blue Dot photograph in 1990 from six billion kilometers away.",
                },
            ]
            self.assertGreaterEqual(len(extract_evidence_dates(ev)), 2)
            self.assertGreaterEqual(len(extract_evidence_entities(ev, topic="Voyager 1")), 2)

            plates = generate_evidence_grounded_plates(
                topic="Voyager 1",
                chapter_id="c01",
                chapter_title="Interstellar Mission",
                category="space",
                evidence=ev,
                chapter_evidence_refs=["e1", "e2"],
                ch_dir=Path(td),
                needed_count=3,
            )
            self.assertEqual(len(plates), 3)
            for pl in plates:
                self.assertTrue(pl["is_semantic_visual"])
                self.assertTrue(pl["evidence_refs"])
                self.assertTrue(Path(pl["path"]).exists())

    def test_narration_relevance_shot_reassignment_and_motif_preservation(self) -> None:
        assets = [
            {"rel_path": "assets/c01/harbor.jpg", "sha256": "h1", "title": "Island Harbor Coastline Greece", "semantic_terms": "island coast harbor"},
            {"rel_path": "assets/c01/gear.jpg", "sha256": "g1", "title": "Bronze Gear Mechanism Wheel", "semantic_terms": "bronze gear differential wheel"},
        ]
        self.assertGreater(
            compute_narration_asset_relevance("The bronze gear wheel turned smoothly inside the mechanism.", assets[1]),
            compute_narration_asset_relevance("The bronze gear wheel turned smoothly inside the mechanism.", assets[0]),
        )
        shots = [
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/harbor.jpg"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/harbor.jpg"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_file": "assets/c01/harbor.jpg", "is_recurring_motif": True, "narrative_justification": "opening harbor callback"},
        ]
        narr = "Storm waves pushed ships toward the island harbor. Inside the crate sat a corroded bronze gear wheel. The harbor remained the key landmark."
        res = _reassign_chapter_shots_by_relevance(shots, assets, narr)
        self.assertEqual(res[0]["asset_id"], "h1")
        self.assertEqual(res[1]["asset_id"], "g1")  # Switched by relevance, not blind rotation
        self.assertEqual(res[2]["selection_reason"], "justified_recurring_motif")
        self.assertEqual(res[2]["asset_id"], "h1")


if __name__ == "__main__":
    unittest.main()
