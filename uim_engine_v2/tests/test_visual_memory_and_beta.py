"""Behavioral tests for Visual Memory, 7-niche profiles, Beat Planner, and Beta QA wiring."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.editing import NICHE_PROFILES, get_niche_profile, plan_documentary
from uim_engine_v2.editing.beat_planner import infer_archetype_from_narration, split_narration_into_beats
from uim_engine_v2.visual_memory import TreatmentSignature, VisualMemoryLedger


class TestVisualMemoryAndBetaPlanner(unittest.TestCase):
    def test_all_seven_niches_defined_and_distinct(self) -> None:
        expected = {
            "universe_space",
            "history",
            "mystery",
            "ocean",
            "ancient_civilizations",
            "inventions_tech",
            "science_facts",
        }
        self.assertEqual(set(NICHE_PROFILES.keys()), expected)
        bgs = {p.bg_hex for p in NICHE_PROFILES.values()}
        badges = {p.badge_prefix for p in NICHE_PROFILES.values()}
        self.assertEqual(len(badges), 7)
        self.assertGreaterEqual(len(bgs), 6)
        with self.assertRaises(ValueError):
            get_niche_profile("unknown_niche")

    def test_cold_start_disclosure_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "ledger.json"
            ledger = VisualMemoryLedger(lp, history_window=15)
            self.assertTrue(ledger.is_cold_start)
            self.assertIn("Cold start", ledger.cold_start_disclosure())

            sig = TreatmentSignature(
                archetype="geographic_theater",
                layout="relief_peninsula_focus",
                camera_move="orbital_push_north",
                transition="cross_dissolve_cartographic",
                typography="cartographic_serif_labels",
                graphic_treatment="coastal_current_arcs",
                audio_cue="sonar_map_ping",
            )
            ledger.record_completed_video(
                video_id="vid_001",
                niche="history",
                title="Episode 1",
                treatments=[sig],
                asset_ids=["map_001"],
            )
            reloaded = VisualMemoryLedger(lp, history_window=15)
            self.assertEqual(len(reloaded.records), 1)
            self.assertEqual(reloaded.records[0].treatments[0].combo_key(), sig.combo_key())
            self.assertIn("Limited history", reloaded.cold_start_disclosure())

    def test_within_video_repetition_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json")
            s1 = TreatmentSignature("geographic_theater", "relief_peninsula_focus", "zoom_to_flank", "soft_wipe_east", "callout_pill_pins", "coastal_current_arcs", "sonar_map_ping")
            audit = ledger.audit_within_video([s1, s1])
            self.assertTrue(audit["has_repetition_risk"])
            self.assertIn(s1.combo_key(), audit["duplicate_treatment_combos"])
            self.assertEqual(audit["consecutive_camera_repeats"], [1])
            self.assertEqual(audit["consecutive_transition_repeats"], [1])
            self.assertEqual(audit["consecutive_layout_repeats"], [1])

    def test_editorial_reuse_changes_treatment_instead_of_banning_map(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json", history_window=15)
            used_first, _ = ledger.select_treatment("geographic_theater", within_video_used=[], editorial_required=True)
            for i in range(4):
                ledger.record_completed_video(
                    video_id=f"vid_{i:02d}",
                    niche="history",
                    title=f"Ep {i}",
                    treatments=[used_first],
                )
            self.assertFalse(ledger.is_cold_start)
            # Request a map again — MUST return a geographic_theater map, but NOT the exact repeated treatment combo!
            used_next, meta = ledger.select_treatment("geographic_theater", within_video_used=[], editorial_required=True)
            self.assertEqual(used_next.archetype, "geographic_theater")
            self.assertNotEqual(used_next.combo_key(), used_first.combo_key())
            self.assertTrue(meta["editorial_required"])

    def test_cross_video_window_caps_at_configured_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json", history_window=12)
            for i in range(18):
                sig = TreatmentSignature("kinetic_thesis", f"layout_{i}", "cam", "tr", "ty", "gr", "au")
                ledger.record_completed_video(video_id=f"v_{i}", niche="history", title=f"V{i}", treatments=[sig], asset_ids=[f"ast_{i}"])
            self.assertEqual(len(ledger.recent_videos), 12)
            old_sig = TreatmentSignature("kinetic_thesis", "layout_0", "cam", "tr", "ty", "gr", "au")
            audit = ledger.audit_cross_video([old_sig], asset_ids=["ast_0", "ast_17"])
            self.assertEqual(audit["videos_compared"], 12)
            self.assertEqual(audit["reused_treatment_combos"], [])
            self.assertEqual(audit["reused_asset_ids"], ["ast_17"])

    def test_narration_beat_planner_covers_exact_duration(self) -> None:
        text = "Built on a jagged triangular peninsula, two sides touched the Sea of Marmara and the Golden Horn."
        niche = get_niche_profile("history")
        self.assertEqual(infer_archetype_from_narration(text, niche), "geographic_theater")
        beats = split_narration_into_beats(text, start_sec=10.0, duration_sec=12.5)
        self.assertAlmostEqual(beats[0]["start_sec"], 10.0, places=3)
        self.assertAlmostEqual(beats[-1]["end_sec"], 22.5, places=3)
        for i in range(1, len(beats)):
            self.assertAlmostEqual(beats[i]["start_sec"], beats[i - 1]["end_sec"], places=3)

    def test_plan_documentary_avoids_within_video_duplicate_combos(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = VisualMemoryLedger(Path(td) / "ledger.json")
            manifest = plan_documentary(
                video_id="plan_test",
                title="Plan Test",
                niche_id="ancient_civilizations",
                scenes_input=[
                    {"scene_id": "s1", "duration_sec": 10.0, "text": "Look closely at the map of the peninsula and strait."},
                    {"scene_id": "s2", "duration_sec": 12.0, "text": "The western wall, sixty-foot moat, and parapet held firm."},
                    {"scene_id": "s3", "duration_sec": 11.0, "text": "Another map of the coastal current and river border."},
                ],
                ledger=ledger,
                asset_ids=["a1", "a2"],
            )
            self.assertFalse(manifest["visual_memory"]["within_video"]["has_repetition_risk"])
            self.assertEqual(manifest["total_duration_sec"], 33.0)
            self.assertEqual(manifest["scenes"][0]["archetype"], "geographic_theater")
            self.assertEqual(manifest["scenes"][1]["archetype"], "architectural_cutaway")
            self.assertEqual(manifest["scenes"][2]["archetype"], "geographic_theater")
            # Maps kept when needed, but treatment combination changed!
            self.assertNotEqual(
                manifest["scenes"][0]["treatment"],
                manifest["scenes"][2]["treatment"],
            )


if __name__ == "__main__":
    unittest.main()
