"""Behavioral tests for Remotion ShotPlayer.tsx adapter and 4-minute episode spec."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.editing import plan_documentary
from uim_engine_v2.editing.remotion_adapter import (
    SHOT_PLAYER_SCHEMA,
    VALID_REMOTION_ARCHETYPES,
    translate_beta_manifest_to_remotion,
)
from uim_engine_v2.visual_memory import VisualMemoryLedger


class TestRemotionAdapterAndEpisodeSpec(unittest.TestCase):
    def test_translates_beta_manifest_to_shot_player_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json")
            beta = plan_documentary(
                video_id="rem_test_01",
                title="Remotion Adapter Test",
                niche_id="history",
                scenes_input=[
                    {"scene_id": "s1", "duration_sec": 10.0, "archetype": "historical_environment", "text": "At dawn on May twenty-ninth.", "badge": "SYNTHETIC RECONSTRUCTION"},
                    {"scene_id": "s2", "duration_sec": 12.5, "archetype": "architectural_cutaway", "text": "The sixty-foot moat and parapet.", "badge": "SYNTHETIC CUTAWAY"},
                ],
                ledger=ledger,
            )
            rem = translate_beta_manifest_to_remotion(beta, fps=24, aspect_ratio="16:9")
            self.assertEqual(rem["schema"], SHOT_PLAYER_SCHEMA)
            self.assertEqual(rem["total_duration_in_frames"], 540)
            self.assertEqual(rem["scenes"][0]["visual_archetype"], "historical_environment_reconstruction")
            self.assertEqual(rem["scenes"][1]["visual_archetype"], "mechanical_cutaway")
            for sc in rem["scenes"]:
                self.assertIn(sc["visual_archetype"], VALID_REMOTION_ARCHETYPES)
                self.assertTrue(sc["evidence_refs"][0]["title"])
                self.assertGreater(sc["duration_in_frames"], 0)

    def test_require_assets_rejects_empty_asset_map(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json")
            beta = plan_documentary(
                video_id="rem_test_02",
                title="Missing Asset Test",
                niche_id="universe_space",
                scenes_input=[{"scene_id": "sp1", "duration_sec": 8.0, "archetype": "scientific_diagram", "text": "Voyager crossed Jupiter orbit."}],
                ledger=ledger,
            )
            with self.assertRaises(ValueError):
                translate_beta_manifest_to_remotion(beta, require_assets=True)

    def test_four_minute_episode_spec_is_coherent_single_topic(self) -> None:
        ep_path = ROOT / "episodes" / "constantinople_1453_4min.json"
        self.assertTrue(ep_path.is_file(), f"Missing episode spec: {ep_path}")
        spec = json.loads(ep_path.read_text(encoding="utf-8"))
        self.assertEqual(spec["niche_id"], "history")
        self.assertEqual(spec["tts_voice"], "Charon")
        self.assertEqual(len(spec["scenes"]), 6)
        total_sec = sum(s["target_duration_sec"] for s in spec["scenes"])
        self.assertGreaterEqual(total_sec, 180)
        self.assertLessEqual(total_sec, 300)
        for s in spec["scenes"]:
            self.assertTrue(s["badge"].strip())
            self.assertGreater(len(s["text"].split()), 50)


if __name__ == "__main__":
    unittest.main()
