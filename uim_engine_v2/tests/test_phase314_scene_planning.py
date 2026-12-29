"""Phase 3.14 tests for production-ready executable documentary scene planning."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from uim_engine_v2.planning.scene_planner import (
    PHASE312_THREEJS_SCENES,
    VISUAL_TECHNIQUES,
    build_executable_scene_plan,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]


class TestPhase314ScenePlanning(unittest.TestCase):
    def test_two_distinct_documentary_topics_generate_complete_executable_plans(self) -> None:
        topics = [
            ("antikythera_mechanism_5min.json", "engineering"),
            ("voyager_golden_record_5min.json", "space"),
        ]
        for filename, expected_p312_scene in topics:
            ep_path = _REPO_ROOT / "episodes" / filename
            episode = json.loads(ep_path.read_text(encoding="utf-8"))
            snap = copy.deepcopy(episode)

            plan = build_executable_scene_plan(episode, run_preflight=True)
            self.assertEqual(episode, snap, f"Must not mutate input episode {filename}")
            self.assertEqual(plan["schema"], "uim.executable_scene_plan.v1")
            self.assertGreater(plan["coverage_summary"]["scene_count"], 15)
            self.assertGreaterEqual(plan["coverage_summary"]["techniques_distinct_count"], 5)

            # Check Phase 3.12 Three.js scene mapping
            p312_counts = plan["coverage_summary"]["phase312_threejs_scenes"]
            self.assertIn(expected_p312_scene, p312_counts)
            for scene_id in p312_counts:
                self.assertIn(scene_id, PHASE312_THREEJS_SCENES)

            # Check every single scene carries all required executable fields
            for ch in plan["chapters"]:
                for sh in ch["shots"]:
                    self.assertTrue(sh["narrative_purpose"])
                    self.assertTrue(sh["motion_profile"])
                    self.assertTrue(sh["motion_description"])
                    self.assertTrue(sh["camera"]["movement"])
                    self.assertTrue(sh["camera"]["shot_size"])
                    self.assertTrue(sh["composition"])
                    self.assertTrue(sh["transition"]["type"])
                    self.assertGreater(sh["duration_sec"], 0.0)
                    self.assertIn(sh["visual_technique"], VISUAL_TECHNIQUES)
                    self.assertTrue(sh["assets"]["required"])

                    # Provenance & archival vs AI reconstruction separation
                    prov = sh["provenance"]
                    self.assertIn(
                        prov["source_type"],
                        ("archival_real", "verified_map", "procedural_simulation", "ai_reconstruction", "editorial_graphic"),
                    )
                    if prov["source_type"] == "ai_reconstruction":
                        self.assertTrue(prov["is_ai_reconstruction"])
                        self.assertTrue(prov["disclosure_tag"])
                    elif prov["source_type"] == "archival_real":
                        self.assertFalse(prov["is_ai_reconstruction"])

                    # Renderer compatibility blocks (Phase 3.11 + Phase 3.12)
                    compat = sh["renderer_compat"]
                    self.assertIn("phase311", compat)
                    self.assertIn("phase312", compat)
                    self.assertTrue(compat["phase311"]["environment_id"])
                    self.assertTrue(compat["phase311"]["light_rig_id"])
                    if compat["phase312"]["threejs_supported"]:
                        self.assertIn(compat["phase312"]["threejs_scene_id"], PHASE312_THREEJS_SCENES)

            # Preflight completeness confirms explicit shot-level plan with zero missing motion metadata
            pf = plan["preflight_report"]
            self.assertIsNotNone(pf)
            self.assertEqual(pf["plan_completeness"]["granularity"], "shot_level")
            self.assertEqual(pf["plan_completeness"]["motion_metadata_missing_count"], 0)
            self.assertEqual(pf["slideshow_risk"]["motion_evidence_coverage"], 1.0)
            self.assertFalse(pf["slideshow_risk"]["has_uncertainty"])

    def test_deterministic_generation(self) -> None:
        ep = json.loads((_REPO_ROOT / "episodes" / "antikythera_mechanism_5min.json").read_text(encoding="utf-8"))
        p1 = build_executable_scene_plan(ep, run_preflight=True)
        p2 = build_executable_scene_plan(ep, run_preflight=True)
        p1["preflight_report"].pop("elapsed_ms", None)
        p2["preflight_report"].pop("elapsed_ms", None)
        self.assertEqual(json.dumps(p1, sort_keys=True), json.dumps(p2, sort_keys=True))

    def test_legacy_scene_list_episode_supported(self) -> None:
        ep = json.loads((_REPO_ROOT / "episodes" / "constantinople_1453_4min.json").read_text(encoding="utf-8"))
        plan = build_executable_scene_plan(ep, run_preflight=True)
        self.assertGreater(plan["coverage_summary"]["scene_count"], 0)
        self.assertEqual(plan["preflight_report"]["plan_completeness"]["granularity"], "shot_level")
        self.assertEqual(plan["preflight_report"]["plan_completeness"]["motion_metadata_missing_count"], 0)

    def test_empty_episode_returns_clean_schema(self) -> None:
        plan = build_executable_scene_plan({"episode_id": "empty_test"}, run_preflight=False)
        self.assertEqual(plan["coverage_summary"]["scene_count"], 0)
        self.assertEqual(plan["chapters"], [])


if __name__ == "__main__":
    unittest.main()
