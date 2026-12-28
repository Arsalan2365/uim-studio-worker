"""Behavioral tests for 6-chapter episode pipeline, TTS guards, QA blocking, and CI workflows."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.editing import plan_documentary
from uim_engine_v2.editing.episode_pipeline import (
    _verify_and_register_plates,
    load_episode_spec,
    prepare_chapter_audio,
    synthesize_charon_tts,
    validate_wav_file,
)
from uim_engine_v2.editing.remotion_adapter import (
    SUPPORTED_SHOT_PLAYER_ARCHETYPES,
    UNSUPPORTED_SHOT_PLAYER_ARCHETYPES,
    translate_beta_manifest_to_remotion,
)
from uim_engine_v2.visual_memory import VisualMemoryLedger


class TestEpisodePipelineAndCI(unittest.TestCase):
    def test_loads_valid_six_chapter_episode_spec(self) -> None:
        ep = load_episode_spec(ROOT / "episodes" / "constantinople_1453_4min.json")
        self.assertEqual(ep["episode_id"], "uim_v2_c1453_4min_test")
        self.assertEqual(len(ep["scenes"]), 6)
        self.assertEqual(ep["tts_voice"], "Charon")
        ids = [s["scene_id"] for s in ep["scenes"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_rejects_invalid_episode_specs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text(json.dumps({"schema": "wrong"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_episode_spec(bad)

            valid = json.loads((ROOT / "episodes" / "constantinople_1453_4min.json").read_text(encoding="utf-8"))
            valid["tts_voice"] = "RandomVoice"
            bad.write_text(json.dumps(valid), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_episode_spec(bad)

    def test_missing_api_key_refuses_to_fabricate_tts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.wav"
            with self.assertRaises(RuntimeError):
                synthesize_charon_tts("Hello world.", out, api_key="")
            self.assertFalse(out.exists())

    def test_validate_wav_rejects_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_wav = Path(td) / "empty.wav"
            bad_wav.write_bytes(b"tiny")
            with self.assertRaises(ValueError):
                validate_wav_file(bad_wav)

    def test_prepare_chapter_audio_preserves_order_and_real_duration(self) -> None:
        import wave
        ep = load_episode_spec(ROOT / "episodes" / "constantinople_1453_4min.json")
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # Generate valid portable WAV fixture (2.5s, 24kHz mono 16-bit PCM)
            sample_wav = td_path / "fixture_chapter.wav"
            with wave.open(str(sample_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(b"\x00\x00" * int(24000 * 2.5))
            overrides = {s["scene_id"]: sample_wav for s in ep["scenes"]}
            scenes, meta = prepare_chapter_audio(ep, td_path / "out", wav_overrides=overrides, api_key="")
            self.assertEqual(len(scenes), 6)
            self.assertEqual([s["scene_id"] for s in scenes], [s["scene_id"] for s in ep["scenes"]])
            self.assertEqual(meta["chapter_count"], 6)
            self.assertAlmostEqual(meta["actual_duration_sec"], 2.5 * 6, delta=0.5)
            self.assertNotEqual(meta["deviation_from_target_sec"], 0.0)

    def test_missing_plates_rejected_before_render(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):
                _verify_and_register_plates(Path(td) / "empty_plates", Path(td) / "store", "ep_missing")

    def test_full_six_scene_plan_covers_all_chapters_no_duplicates(self) -> None:
        ep = load_episode_spec(ROOT / "episodes" / "constantinople_1453_4min.json")
        scenes_in = [
            {"scene_id": s["scene_id"], "archetype": s["archetype"], "badge": s["badge"], "text": s["text"], "duration_sec": float(s["target_duration_sec"])}
            for s in ep["scenes"]
        ]
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json")
            manifest = plan_documentary(
                video_id=ep["episode_id"],
                title=ep["title"],
                niche_id=ep["niche_id"],
                scenes_input=scenes_in,
                ledger=ledger,
            )
            self.assertEqual(len(manifest["scenes"]), 6)
            self.assertFalse(manifest["visual_memory"]["within_video"]["has_repetition_risk"])
            # Adapter passes audio_src and rejects unsupported ShotPlayer archetypes in strict mode
            rem = translate_beta_manifest_to_remotion(manifest, audio_src="narration_mix.wav", strict_shot_player=False)
            self.assertEqual(rem["audio_src"], "narration_mix.wav")
            with self.assertRaises(ValueError):
                translate_beta_manifest_to_remotion(manifest, strict_shot_player=True)
            self.assertTrue(SUPPORTED_SHOT_PLAYER_ARCHETYPES.isdisjoint(UNSUPPORTED_SHOT_PLAYER_ARCHETYPES))

    def test_workflows_restricted_to_v2_dev_and_required_artifacts(self) -> None:
        wf4 = (ROOT / ".github" / "workflows" / "uim_v2_beta_4min.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", wf4)
        self.assertIn("refs/heads/v2/dev", wf4)
        self.assertIn("GEMINI_API_KEY", wf4)
        self.assertIn("--strict-qa", wf4)
        self.assertIn("qa_report.json", wf4)
        self.assertIn("narration_metadata.json", wf4)
        self.assertIn("contact_sheet_3x3.jpg", wf4)
        self.assertIn("retention-days:", wf4)

        wf1 = (ROOT / ".github" / "workflows" / "uim_v2_stage1_tests.yml").read_text(encoding="utf-8")
        self.assertIn("uim_engine_v2/editing/**", wf1)
        self.assertIn("uim_engine_v2/visual_memory/**", wf1)
        self.assertIn("episodes/**", wf1)


if __name__ == "__main__":
    unittest.main()
