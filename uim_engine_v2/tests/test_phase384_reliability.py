"""Phase 3.8.4 reliability, isolation, duration, sync, freeze & QA enforcement tests."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from uim_engine_v2.planning import plan_topic_documentary
from uim_engine_v2.qa.freeze_analyzer import analyze_frame_arrays
from uim_engine_v2.visual_intelligence.editorial_engine import (
    MAX_AV_DRIFT_SEC,
    AssetReuseLedger,
    EditorialShot,
    build_chapter_shot_manifest,
    check_chapter_asset_isolation,
    estimate_word_budget,
    evaluate_anti_slideshow_qa,
)


class TestPhase384Reliability(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[2]

    def test_zero_cross_chapter_asset_leakage(self) -> None:
        # Provenance has an extra unrelated plate ("unrelated_space.jpg")
        prov = {
            "ch1_a.jpg": {"file": "ch1_a.jpg", "verified": True, "sha256": "a" * 64, "source_url": "https://x/1", "license": "PD"},
            "ch1_b.jpg": {"file": "ch1_b.jpg", "verified": True, "sha256": "b" * 64, "source_url": "https://x/2", "license": "PD"},
            "unrelated_space.jpg": {"file": "unrelated_space.jpg", "verified": True, "sha256": "c" * 64, "source_url": "https://x/3", "license": "PD"},
        }
        ch_spec = {
            "title": "Chapter 1",
            "asset_file": "ch1_a.jpg",
            "secondary_assets": ["ch1_b.jpg"],
            "narration": (
                "First sentence about the bronze gear. Second sentence comparing the plates. "
                "Third sentence tracing the ancient voyage across the sea. Fourth sentence closing."
            ),
        }
        shots = build_chapter_shot_manifest(
            chapter_id="c01",
            chapter_spec=ch_spec,
            category="engineering_tech",
            duration_sec=60.0,
            provenance_by_file=prov,
            ledger=AssetReuseLedger(),
            previous_asset="unrelated_space.jpg",  # Must NOT leak into c01!
        )
        iso = check_chapter_asset_isolation(shots, {"c01": {"ch1_a.jpg", "ch1_b.jpg"}})
        self.assertTrue(iso["isolated"], f"Asset leakage detected: {iso['violations']}")

    def test_duration_word_budget_calibrated_for_5min(self) -> None:
        b = estimate_word_budget(300.0)
        self.assertGreaterEqual(b["min_words"], 570)
        self.assertLessEqual(b["max_words"], 630)
        self.assertEqual(b["target_words"], 600)

    def test_single_av_drift_threshold(self) -> None:
        self.assertEqual(MAX_AV_DRIFT_SEC, 0.10)

    def test_freeze_analyzer_distinguishes_dark_motion_from_true_freeze(self) -> None:
        # 1) Dark starfield with subtle moving bright cursor -> NOT frozen!
        moving_frames: list[np.ndarray] = []
        for i in range(10):
            f = np.full((90, 160), 8, dtype=np.uint8)
            x0 = 10 + i * 10
            f[40:52, x0 : x0 + 18] = 220
            moving_frames.append(f)
        res_move = analyze_frame_arrays(moving_frames, sample_fps=2.0, min_freeze_sec=2.0)
        self.assertEqual(res_move["true_freeze_segments"], 0)

        # 2) Genuinely frozen frames for 3 seconds (6 identical frames at 2 fps) -> MUST FAIL!
        static_frame = np.full((90, 160), 42, dtype=np.uint8)
        frozen_frames = [static_frame.copy() for _ in range(7)]
        res_freeze = analyze_frame_arrays(frozen_frames, sample_fps=2.0, min_freeze_sec=2.0)
        self.assertGreaterEqual(res_freeze["true_freeze_segments"], 1)

    def test_antikythera_episode_word_count_and_isolation(self) -> None:
        spec = json.loads((self.root / "episodes" / "antikythera_mechanism_5min.json").read_text(encoding="utf-8"))
        prov = {
            a["file"]: a
            for a in json.loads((self.root / "assets" / "antikythera_verified" / "asset_provenance.json").read_text(encoding="utf-8"))["assets"]
        }
        bp = plan_topic_documentary(topic=spec["title"], category=spec["category"], target_duration_sec=float(spec["target_duration_sec"]))
        self.assertEqual(bp.category, "engineering")
        total_words = sum(len(c["narration"].split()) for c in spec["chapters"])
        self.assertGreaterEqual(total_words, 480, f"Too short: {total_words} words")
        self.assertLessEqual(total_words, 660, f"Too long: {total_words} words")

        ledger = AssetReuseLedger()
        shots: list[EditorialShot] = []
        allowed: dict[str, set[str]] = {}
        for c in spec["chapters"]:
            cid = c["chapter_id"]
            allowed[cid] = {c["asset_file"], *c.get("secondary_assets", [])}
            shots.extend(build_chapter_shot_manifest(
                chapter_id=cid,
                chapter_spec=c,
                category=spec["category"],
                duration_sec=float(c["target_duration_sec"]),
                provenance_by_file=prov,
                ledger=ledger,
            ))

        iso = check_chapter_asset_isolation(shots, allowed)
        self.assertTrue(iso["isolated"], f"Unexpected cross-chapter leak: {iso['violations']}")

        qa = evaluate_anti_slideshow_qa(episode_id=spec["episode_id"], shots=shots, is_live_production_render=False)
        self.assertEqual(qa["fail_count"], 0, f"Unexpected fails: {[g for g in qa['gates'] if g['status'] == 'FAIL']}")
        self.assertEqual(qa["overall_status"], "HOLD")



    def test_universal_renderers_contain_zero_topic_hardcoding(self) -> None:
        src = (self.root / "uim_engine_v2" / "editing" / "universal_renderers.py").read_text(encoding="utf-8").lower()
        for forbidden in ("jupiter", "saturn", "heliopause", "titan iiie", "deep-space", "constantinople", "theodosian"):
            self.assertNotIn(forbidden, src, f"Found forbidden topic hardcoding '{forbidden}' in universal_renderers.py")


if __name__ == "__main__":
    unittest.main()
