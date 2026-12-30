"""Phase 4 Unified Studio Recovery & Integration Test Suite."""

from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from PIL import Image

from uim_engine_v2.acquisition.asset_fulfillment import fulfill_plan_assets
from uim_engine_v2.cinematic.geo_map_engine import GeoDataUnavailableError, render_real_geo_map_frame
from uim_engine_v2.cinematic.transition_director import (
    TRANSITION_TYPES,
    TransitionDirector,
    audit_episode_transitions,
    render_transition_frame,
)
from uim_engine_v2.cinematic.visual_brief_renderer import (
    UnresolvedVisualIntentError,
    render_visual_brief_frame,
)
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.planning.scene_planner import build_executable_scene_plan
from uim_engine_v2.planning.topic_engine import get_category_profile
from uim_engine_v2.qa.visual_critic_repair import VisualCriticRepairEngine, inspect_shot_frames
from uim_engine_v2.visual_intelligence.creative_memory import CreativeMemoryStore


class TestPhase4UnifiedStudio(unittest.TestCase):
    def test_geo_map_fails_explicitly_as_unresolved_when_data_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(GeoDataUnavailableError) as ctx:
                render_real_geo_map_frame(
                    width=320,
                    height=180,
                    progress=0.5,
                    text="The wreck lay off Antikythera island in Greece.",
                    topic="Antikythera",
                    cache_dir=Path(td),
                    allow_network=False,
                )
            self.assertIn("UNRESOLVED", str(ctx.exception))

    def test_missing_archival_plate_fails_explicitly_as_unresolved(self) -> None:
        brief = {
            "schema": "uim.visual_brief.v1",
            "shot_id": "c01_s01",
            "topic": "Antikythera Mechanism",
            "category": "history",
            "visual_treatment": "archival_plate_composite",
            "require_verified_asset": True,
            "headline_text": "Sponge Divers of 1900",
        }
        with self.assertRaises(UnresolvedVisualIntentError) as ctx:
            render_visual_brief_frame(brief=brief, width=640, height=360, progress=0.5, primary_plate=None)
        self.assertIn("UNRESOLVED", str(ctx.exception))

    def test_asset_fulfillment_rejects_unrelated_topic_assets(self) -> None:
        plan = {
            "episode_id": "ep_voyager",
            "topic": "Voyager Golden Record in Interstellar Space",
            "category": "space",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Voyager Probe",
                "shots": [{
                    "shot_id": "c01_s01",
                    "visual_technique": "archival_footage",
                    "description": "Voyager 1 crossed the heliopause into interstellar space.",
                    "narrative_purpose": "Show Voyager spacecraft trajectory.",
                    "provenance": {"source_type": "archival_real", "is_ai_reconstruction": False},
                }],
            }],
        }
        repo_root = Path(__file__).resolve().parents[2]
        res = fulfill_plan_assets(plan, local_bundle_dirs=[repo_root / "assets" / "antikythera_verified"], allow_network=False)
        self.assertEqual(res["shots"]["c01_s01"]["status"], "unfulfilled")

    def test_all_transition_renderers_and_audit(self) -> None:
        a = Image.new("RGB", (320, 180), (220, 80, 40))
        b = Image.new("RGB", (320, 180), (40, 120, 220))
        for tt in TRANSITION_TYPES:
            mid = render_transition_frame(a, b, transition_type=tt, progress=0.5, direction="left_to_right")
            self.assertEqual(mid.size, (320, 180))
        ep = {
            "episode_id": "ep_trans",
            "topic": "Antikythera Mechanism",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Discovery",
                "narration": (
                    "In 1900 sponge divers off Antikythera island found bronze gears. "
                    "Because corrosion fused the plates, scholars struggled to read them. "
                    "Unlike simple sundials, the gear train tracked eclipses across 19 years."
                ),
            }],
        }
        plan = build_executable_scene_plan(ep, run_preflight=True)
        audit = audit_episode_transitions(plan)
        self.assertEqual(audit["consecutive_non_cut_repeats"], 0)
        for sh in plan["chapters"][0]["shots"]:
            self.assertIn("continuity", sh)
            self.assertIn("visual_brief", sh)
            self.assertEqual(sh["transition"]["schema"], "uim.transition_instruction.v1")

    def test_visual_critic_real_inspection_and_targeted_repair(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = CreativeMemoryStore(Path(td) / "creative_memory.json")
            critic = VisualCriticRepairEngine(memory=mem)
            shot = {
                "shot_id": "c01_s02",
                "intentional_static": False,
                "treatment": "dark_placeholder",
                "visual_brief": {
                    "schema": "uim.visual_brief.v1",
                    "shot_id": "c01_s02",
                    "topic": "Antikythera Mechanism",
                    "category": "engineering",
                    "visual_treatment": "dark_placeholder",
                    "headline_text": "Epicyclic Gear Train",
                    "sub_label": "30 BRONZE GEARS",
                    "callout_nodes": ["Main drive wheel", "Pin-and-slot lunar anomaly", "Metonic spiral dial"],
                    "key_metrics": ["30", "19 years", "223 months"],
                    "palette": {"bg": [15, 18, 24], "accent": [235, 162, 66], "secondary": [96, 186, 226], "ink": [242, 240, 232]},
                    "narration_excerpt": "Thirty meshing bronze gears modeled lunar anomalies and eclipses.",
                },
            }

            def _render_samples(s: dict) -> list[Image.Image]:
                if s["visual_brief"]["visual_treatment"] == "dark_placeholder":
                    # Simulate genuine defective dark static placeholder card
                    return [Image.new("RGB", (640, 360), (6, 6, 8)) for _ in range(3)]
                return [
                    render_visual_brief_frame(brief=s["visual_brief"], width=640, height=360, progress=p)[0]
                    for p in (0.1, 0.5, 0.9)
                ]

            proof_path = Path(td) / "repair_proof.png"
            result = critic.inspect_and_repair_shot(
                episode_id="ep_antikythera",
                shot=shot,
                render_sample_fn=_render_samples,
                proof_out_path=proof_path,
            )
            self.assertTrue(result["repaired"])
            self.assertTrue(result["resolved"])
            self.assertEqual(result["before"]["status"], "FAIL")
            self.assertEqual(result["after"]["status"], "PASS")
            self.assertTrue(proof_path.exists())
            # CreativeMemoryStore persisted the successful repair
            reloaded = CreativeMemoryStore(Path(td) / "creative_memory.json")
            self.assertEqual(len(reloaded.data["successful_repairs"]), 1)

    def test_cross_domain_autonomous_planning_and_dispatch(self) -> None:
        domains = [
            ("1815 Eruption of Mount Tambora", "history"),
            ("How mRNA Ribosomes Synthesize Spike Proteins", "science"),
            ("James Webb Space Telescope at Lagrange Point L2", "space"),
            ("1930s Dust Bowl Migration Across the Great Plains", "human"),
        ]
        with tempfile.TemporaryDirectory() as td:
            mem_path = Path(td) / "creative_memory.json"
            all_treatments: set[str] = set()
            for topic, cat in domains:
                plan = build_autonomous_topic_plan(
                    topic=topic,
                    category=cat,
                    target_duration_sec=45.0,
                    allow_network_research=False,
                    creative_memory_path=mem_path,
                )
                self.assertGreater(len(plan["chapters"]), 0)
                shots = [s for c in plan["chapters"] for s in c["shots"]]
                self.assertGreater(len(shots), 0)
                profile = get_category_profile(cat if cat != "human" else "history")
                for sh in shots[:2]:
                    tr = sh["visual_brief"]["visual_treatment"]
                    all_treatments.add(tr)
                    if tr == "real_geo_map":
                        continue
                    img, backend, _ = dispatch_executable_shot_frame(
                        shot=sh,
                        color_system=profile.color_system,
                        progress=0.5,
                        width=640,
                        height=360,
                        allow_geo_network=False,
                    )
                    self.assertEqual(img.size, (640, 360))
                    self.assertTrue(backend)
            self.assertGreaterEqual(len(all_treatments), 3)
            reloaded = CreativeMemoryStore(mem_path)
            self.assertEqual(len(reloaded.data["episodes"]), 4)


if __name__ == "__main__":
    unittest.main()
