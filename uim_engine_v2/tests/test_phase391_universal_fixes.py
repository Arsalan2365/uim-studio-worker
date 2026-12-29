"""Phase 3.9.1 regression tests for all 5 universal root-cause fixes."""

from __future__ import annotations

import unittest
import numpy as np

from uim_engine_v2.autonomous.documentary_brain import (
    compute_asset_relevance_score,
    extract_json_object,
    is_nasa_allowed_for_category,
)
from uim_engine_v2.editing.universal_renderers import (
    _safe_pill_y,
    render_editorial_shot,
)
from uim_engine_v2.planning.topic_engine import get_category_profile


class TestPhase391UniversalFixes(unittest.TestCase):
    def test_nasa_gating_blocks_non_space_topics(self) -> None:
        self.assertFalse(is_nasa_allowed_for_category("engineering"))
        self.assertFalse(is_nasa_allowed_for_category("history"))
        self.assertFalse(is_nasa_allowed_for_category("technology"))
        self.assertFalse(is_nasa_allowed_for_category("biography"))
        self.assertTrue(is_nasa_allowed_for_category("space"))
        self.assertTrue(is_nasa_allowed_for_category("science"))
        self.assertTrue(is_nasa_allowed_for_category("earth"))

    def test_asset_relevance_rejects_florida_satellite_false_positive(self) -> None:
        topic = "The Antikythera Mechanism: The Ancient Machine That Predicted the Cosmos"
        bad_score = compute_asset_relevance_score(
            topic=topic,
            query="Antikythera breakthrough",
            asset_title="Satellite View of Florida Peninsula",
            asset_attribution="NASA Earth Observatory",
        )
        self.assertLess(bad_score, 0.25)

        good_score = compute_asset_relevance_score(
            topic=topic,
            query="Antikythera mechanism bronze",
            asset_title="File:NAMA Machine d'Anticythère 1.jpg",
            asset_attribution="National Archaeological Museum Antikythera mechanism",
        )
        self.assertGreaterEqual(good_score, 0.25)

    def test_extract_json_object_handles_fences_and_prose(self) -> None:
        fenced = "Here is the script:\n```json\n{\"chapters\": [{\"chapter_id\": \"c01\", \"narration\": \"Hello\"}]}\n```\nEnjoy!"
        parsed = extract_json_object(fenced)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["chapters"][0]["chapter_id"], "c01")
        self.assertIsNone(extract_json_object("no json anywhere here"))

    def test_asset_free_schematic_stage_animates_continuously(self) -> None:
        prof = get_category_profile("engineering")
        spec = {
            "eyebrow": "HOW IT WORKS",
            "title": "Antikythera Wreck",
            "subtitle": "Schematic reconstruction",
            "badge": "VERIFIED ARCHIVE · ENGINEERING",
        }
        f0 = render_editorial_shot(
            treatment="hero_title_archival",
            motion_profile="gentle_push",
            spec=spec,
            color_system=prof.color_system,
            progress=0.05,
            width=640,
            height=360,
            primary_plate=None,
            caption="Gear train reconstruction",
        )
        f1 = render_editorial_shot(
            treatment="hero_title_archival",
            motion_profile="gentle_push",
            spec=spec,
            color_system=prof.color_system,
            progress=0.65,
            width=640,
            height=360,
            primary_plate=None,
            caption="Gear train reconstruction",
        )
        diff = np.mean(np.abs(np.asarray(f1, dtype=np.float32) - np.asarray(f0, dtype=np.float32)))
        self.assertGreater(diff, 0.6, f"Expected real motion in asset-free schematic stage, got MAD={diff}")

    def test_safe_pill_y_prevents_badge_overlap(self) -> None:
        self.assertGreaterEqual(_safe_pill_y(82, True), 98)
        self.assertGreaterEqual(_safe_pill_y(92, True), 98)
        self.assertEqual(_safe_pill_y(116, True), 116)
        self.assertEqual(_safe_pill_y(82, False), 82)

    def test_strict_av_drift_and_true_peak_policies(self) -> None:
        from pathlib import Path
        sm_src = Path("uim_engine_v2/orchestration/stitch_and_mix.py").read_text(encoding="utf-8")
        ap_src = Path("uim_engine_v2/audio/audio_pipeline.py").read_text(encoding="utf-8")
        self.assertIn("av_drift >= 0.05", sm_src)
        self.assertIn("aresample=async=1:first_pts=0", sm_src)
        self.assertIn("DELIVERY_TRUE_PEAK_LIMIT_DBTP = -1.0", ap_src)


if __name__ == "__main__":
    unittest.main()
