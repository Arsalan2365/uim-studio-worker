"""Phase 3.15 tests for renderer dispatch, asset fulfillment, and MP4 production integration."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from uim_engine_v2.acquisition.asset_fulfillment import fulfill_plan_assets
from uim_engine_v2.orchestration.produce_executable import produce_executable_video
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.planning.scene_planner import build_executable_scene_plan
from uim_engine_v2.planning.topic_engine import get_category_profile

_REPO_ROOT = Path(__file__).resolve().parents[2]


class TestPhase315ProductionIntegration(unittest.TestCase):
    def test_asset_fulfillment_verifies_sha_and_never_fabricates(self) -> None:
        ep = json.loads((_REPO_ROOT / "episodes" / "antikythera_mechanism_5min.json").read_text(encoding="utf-8"))
        plan = build_executable_scene_plan(ep, run_preflight=False)

        # With verified local bundle: zero unfulfilled archival shots, all SHA-verified
        res_ok = fulfill_plan_assets(plan, local_bundle_dirs=[_REPO_ROOT / "assets" / "antikythera_verified"])
        self.assertEqual(res_ok["bundle_failures"], [])
        self.assertEqual(res_ok["summary"]["unfulfilled_archival"], 0)
        self.assertGreater(res_ok["summary"]["fulfilled_archival"], 0)

        # Without bundle & offline: archival shots stay honestly unfulfilled (never fabricated)
        res_empty = fulfill_plan_assets(plan, local_bundle_dirs=[], allow_network=False)
        self.assertGreater(res_empty["summary"]["unfulfilled_archival"], 0)
        for sh in res_empty["shots"].values():
            if sh["source_type"] == "archival_real":
                self.assertEqual(sh["status"], "unfulfilled")
                self.assertFalse(sh["sha256_verified"])

    def test_renderer_dispatch_routes_distinct_backends(self) -> None:
        cs = get_category_profile("space").color_system

        # physical_simulation -> science_wave_field_3d (distinct from space_planet_3d)
        _, b_sim, _ = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_sim",
                "visual_technique": "physical_simulation",
                "description": "Orbital signal propagation.",
                "renderer_compat": {"phase312": {"threejs_scene_id": "space", "render_backend": "cinematic_cpu"}},
            },
            color_system=cs,
            progress=0.3,
            width=320,
            height=180,
        )
        self.assertEqual(b_sim, "phase311_science_wave_field_3d")

        # scene_3d (space) -> space_planet_3d
        _, b_space, note_sp = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_sp",
                "visual_technique": "scene_3d",
                "description": "Deep space spacecraft crossing terminator.",
                "renderer_compat": {"phase312": {"threejs_scene_id": "space", "render_backend": "threejs"}},
            },
            color_system=cs,
            progress=0.4,
            width=320,
            height=180,
        )
        self.assertEqual(b_space, "phase311_space_planet_3d")
        self.assertIn("threejs_scene_id='space'", note_sp)

        # scene_3d (engineering) -> engineering_gear_3d
        _, b_eng, _ = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_eng",
                "visual_technique": "scene_3d",
                "description": "Bronze gear assembly.",
                "renderer_compat": {"phase312": {"threejs_scene_id": "engineering", "render_backend": "threejs"}},
            },
            color_system=cs,
            progress=0.5,
            width=320,
            height=180,
        )
        self.assertEqual(b_eng, "phase311_engineering_gear_3d")

        # editorial_2d -> editorial_renderer
        _, b_ed, _ = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_ed",
                "visual_technique": "editorial_2d",
                "treatment": "annotated_evidence",
                "description": "Comparison of two telescope plates.",
                "provenance": {"source_type": "editorial_graphic", "is_ai_reconstruction": False},
            },
            color_system=cs,
            progress=0.5,
            width=320,
            height=180,
        )
        self.assertEqual(b_ed, "editorial_renderer")

    def test_produce_executable_video_small_smoke_mp4(self) -> None:
        ep = json.loads((_REPO_ROOT / "episodes" / "voyager_golden_record_5min.json").read_text(encoding="utf-8"))
        plan = build_executable_scene_plan(ep, run_preflight=False)
        with tempfile.TemporaryDirectory() as td:
            qa = produce_executable_video(
                plan,
                out_dir=Path(td),
                local_bundle_dirs=[_REPO_ROOT / "assets" / "voyager_verified"],
                width=320,
                height=180,
                fps=12,
                max_shots=3,
                shot_duration_cap_sec=0.5,
            )
            self.assertEqual(qa["status"], "PASS")
            self.assertEqual(qa["gemini_tts_calls_made"], 0)
            self.assertTrue(Path(qa["mp4_path"]).exists())
            self.assertTrue(Path(qa["srt_path"]).exists())
            self.assertTrue(Path(qa["contact_sheet_path"]).exists())
            self.assertTrue(Path(qa["provenance_manifest_path"]).exists())
            self.assertGreater(qa["mp4_bytes"], 1000)


if __name__ == "__main__":
    unittest.main()
