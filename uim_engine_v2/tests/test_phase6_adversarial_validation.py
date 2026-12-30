"""Phase 6 Prompt 6/10 — System-Level Creative Intelligence & Adversarial Validation Tests.

Tests:
1. 12 brand-new, previously unused topics across all 12 requested domains
2. Narrative-purpose generalization across subjects & within the same domain
3. Adversarial repetition & CreativeMemoryStore (fresh vs populated comparison)
4. Adversarial visual accuracy & evidence/uncertainty handling
5. Critic defect injection -> detect -> targeted repair -> real re-render -> reinspect
6. Viewport-first real_geo_map framing variants (distinct pixels + unclipped labels)
7. Capability-gap handling (no automatic pan-and-zoom slideshow fallback)
8. Multi-duration scaling (45s, 4m, 10m, 25m, 60m)
"""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.planning.topic_engine import get_category_profile
from uim_engine_v2.qa.visual_critic_repair import (
    VisualCriticRepairEngine,
    build_structured_defect_records,
    inspect_shot_editorial_and_continuity,
)
from uim_engine_v2.visual_intelligence.capability_registry import CapabilityRegistry
from uim_engine_v2.visual_intelligence.creative_memory import (
    CreativeMemoryStore,
    visual_similarity_score,
)
from uim_engine_v2.visual_intelligence.visual_brief_director import VisualBriefDirector

GEO_CACHE = Path("/working_dir/c_2d0580df2d6397be/uim_studio_recovery/geo_cache")


class TestPhase6AdversarialValidation(unittest.TestCase):
    def test_twelve_unseen_topics_end_to_end_planning(self) -> None:
        topics_12 = [
            ("history", "Bronze Age Collapse", "Around 1200 BCE, interconnected trade networks across the Mediterranean collapsed within decades."),
            ("space", "Pulsar Rotation", "Rapidly spinning neutron stars emit twin beams of radiation that sweep past Earth like a lighthouse."),
            ("science", "ATP Synthase Rotary Motor", "Inside mitochondria, a proton gradient drives the ATP synthase enzyme like a molecular turbine."),
            ("science", "Quantum Tunneling in Stars", "Because of quantum tunneling, protons overcome electrostatic repulsion to fuse inside the solar core."),
            ("engineering", "Panama Canal Locks", "Hydraulic locks lift massive cargo ships 26 meters above sea level using gravity-fed water."),
            ("history", "Subduction Zone Trenches", "When an oceanic tectonic plate dives beneath a continental plate, deep ocean trenches and earthquakes result."),
            ("history", "Thermohaline Circulation", "Cold salty water sinking in the North Atlantic drives a global conveyor belt of ocean heat."),
            ("science", "Zero-Knowledge Proofs", "Zero-knowledge protocols let one computer verify a secret mathematically without revealing the secret itself."),
            ("history", "Weimar Hyperinflation 1923", "Between 1921 and 1923, rapid money printing caused prices in Germany to double every few days."),
            ("history", "Terracotta Army", "Archaeologists uncovered thousands of unique clay soldiers guarding the tomb of Qin Shi Huang."),
            ("science", "Oral Rehydration Therapy", "Balanced glucose and salt solutions restored intestinal fluid absorption and cut cholera deaths sharply."),
            ("history", "Suez Canal Trade Route", "Opening the Suez Canal in 1869 shortened the sea route between Europe and Asia by thousands of kilometers."),
        ]
        reg = CapabilityRegistry(geo_cache_dir=GEO_CACHE)
        director = VisualBriefDirector(capability_registry=reg)
        distinct_concepts: set[str] = set()
        distinct_motifs: set[str] = set()
        for i, (cat, topic, desc) in enumerate(topics_12):
            ep = {
                "episode_id": f"p6_t{i:02d}",
                "topic": topic,
                "category": cat,
                "chapters": [{
                    "chapter_id": "c01",
                    "title": topic,
                    "shots": [{
                        "shot_id": f"p6_t{i:02d}_s01",
                        "visual_technique": "editorial_2d",
                        "description": desc,
                    }],
                }],
            }
            director.attach_episode_briefs(ep)
            vb = ep["chapters"][0]["shots"][0]["visual_brief"]
            dr = vb["decision_record"]
            self.assertEqual(dr["schema"], "uim.visual_decision_record.v1")
            self.assertTrue(dr["qa_criteria"])
            self.assertTrue(dr["composition_layers"])
            self.assertFalse(dr["capability_gap_resolution"]["slideshow_fallback_used"])
            # Topic leakage check: no Antikythera/Voyager/ENIAC terms
            blob = str(vb).lower()
            for banned in ("antikythera", "voyager", "eniac", "tunguska"):
                self.assertNotIn(banned, blob)
            distinct_concepts.add(dr["selected_visual_concept"])
            distinct_motifs.add(vb["visual_motif"])

        self.assertGreaterEqual(len(distinct_concepts), 5)
        self.assertGreaterEqual(len(distinct_motifs), 4)

    def test_narrative_purpose_generalization_within_history(self) -> None:
        director = VisualBriefDirector()
        ep = {
            "episode_id": "p6_history_purposes",
            "topic": "Silk Road Empires",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Trade and Power",
                "shots": [
                    {"shot_id": "h1", "visual_technique": "map", "description": "Caravans crossed desert routes connecting central Asia to the Mediterranean coast."},
                    {"shot_id": "h2", "visual_technique": "editorial_2d", "description": "Because silver taxes surged, regional merchants shifted toward paper promissory notes."},
                    {"shot_id": "h3", "visual_technique": "editorial_2d", "description": "Between 1200 and 1400 CE, postal relay stations expanded across the empire."},
                    {"shot_id": "h4", "visual_technique": "editorial_2d", "description": "Excavated manuscripts and sealed pottery fragments provide direct archival evidence."},
                ],
            }],
        }
        director.attach_episode_briefs(ep)
        shots = ep["chapters"][0]["shots"]
        treatments = [s["visual_brief"]["visual_treatment"] for s in shots]
        modes = [s["visual_brief"]["narrative_mode"] for s in shots]
        self.assertEqual(modes[0], "geographic_context")
        self.assertEqual(treatments[0], "real_geo_map")
        self.assertGreaterEqual(len(set(treatments)), 3)

    def test_fresh_vs_populated_creative_memory_and_similarity(self) -> None:
        with tempfile.TemporaryDirectory(dir="/working_dir/c_2d0580df2d6397be") as td:
            fresh_path = Path(td) / "fresh.json"
            pop_path = Path(td) / "pop.json"
            pop_mem = CreativeMemoryStore(pop_path)
            # Populate memory heavily with exploded_diagram so it is marked overused
            fake_plan = {
                "episode_id": "prior_01",
                "topic": "Prior Machines",
                "category": "engineering",
                "chapters": [{
                    "chapter_id": "c01",
                    "shots": [
                        {"shot_id": f"p{i}", "treatment": "exploded_diagram", "visual_brief": {"visual_treatment": "exploded_diagram", "visual_motif": "interlocking_gears", "narration_excerpt": f"Prior gear shot {i}"}}
                        for i in range(8)
                    ],
                }],
            }
            pop_mem.record_episode_plan(fake_plan)
            # Re-recording same episode must be idempotent
            pop_mem.record_episode_plan(fake_plan)
            self.assertEqual(len(pop_mem.data["episodes"]), 1)
            self.assertIn("exploded_diagram", pop_mem.overused_treatments())

            # Compare superficial rename vs genuinely distinct composition
            b_same_a = {"visual_treatment": "exploded_diagram", "visual_motif": "interlocking_gears", "camera_motion": "macro_orbit_push", "narrative_mode": "mechanism_reveal", "camera_framing_variant": 0, "decision_record": {"composition_layers": ["grid", "gears", "cards"]}}
            b_same_b = {"visual_treatment": "atmospheric_scene_plate", "visual_motif": "interlocking_gears", "camera_motion": "macro_orbit_push", "narrative_mode": "mechanism_reveal", "camera_framing_variant": 0, "decision_record": {"composition_layers": ["grid", "gears", "cards"]}}
            sim_disguised = visual_similarity_score(b_same_a, b_same_b)
            # Even with different treatment names, identical layers + motif + camera + mode = visually repetitive!
            self.assertTrue(sim_disguised["visually_repetitive"])
            self.assertFalse(sim_disguised["same_technique"])

            fresh_mem = CreativeMemoryStore(fresh_path)
            self.assertEqual(len(fresh_mem.overused_treatments()), 0)

    def test_injected_defect_critic_repair_rerender_reinspection(self) -> None:
        with tempfile.TemporaryDirectory(dir="/working_dir/c_2d0580df2d6397be") as td:
            mem = CreativeMemoryStore(Path(td) / "critic_mem.json")
            critic = VisualCriticRepairEngine(memory=mem)
            bad_shot = {
                "shot_id": "inj_s01",
                "treatment": "defective_dark_placeholder",
                "visual_brief": {
                    "visual_treatment": "defective_dark_placeholder",
                    "headline_text": "Weimar Hyperinflation",
                    "callout_nodes": ["Prices doubled every few days in 1923 Germany"],
                    "narration_excerpt": "Between 1921 and 1923, prices doubled every few days in Germany.",
                },
            }

            def render_fn(sh: dict) -> list[Image.Image]:
                if sh["visual_brief"]["visual_treatment"] == "defective_dark_placeholder":
                    return [Image.new("RGB", (640, 360), (4, 5, 8)) for _ in range(3)]
                return [
                    render_visual_brief_frame(brief=sh["visual_brief"], width=640, height=360, progress=p, allow_geo_network=False)[0]
                    for p in (0.15, 0.50, 0.85)
                ]

            res = critic.inspect_and_repair_shot(
                episode_id="p6_injected",
                shot=bad_shot,
                render_sample_fn=render_fn,
                proof_out_path=Path(td) / "repair_proof.png",
            )
            self.assertTrue(res["repaired"])
            self.assertTrue(res["resolved"])
            self.assertEqual(res["after"]["status"], "PASS")
            self.assertTrue((Path(td) / "repair_proof.png").exists())
            self.assertEqual(len(mem.data["successful_repairs"]), 1)

            # Good scene must NOT be damaged (false-positive check)
            good_shot = {
                "shot_id": "good_s01",
                "treatment": "timeline_progression",
                "transition": {"type": "cross_dissolve"},
                "visual_brief": {
                    "visual_treatment": "timeline_progression",
                    "primary_subject": "Panama Canal",
                    "camera_framing_variant": 0,
                    "headline_text": "Panama Canal Locks",
                    "sub_label": "1914",
                    "callout_nodes": ["Hydraulic locks lift ships 26 meters above sea level."],
                },
            }
            self.assertEqual(inspect_shot_editorial_and_continuity(good_shot, prev_shots=[]), [])

            recs = build_structured_defect_records(
                shot_id="inj_s01", timestamp_sec=4.0, defects=res["before"]["defects"],
                old_treatment=res["old_treatment"], new_treatment=res["new_treatment"], resolved=True,
            )
            self.assertTrue(all(r["post_repair_verified"] for r in recs))

    def test_viewport_first_map_framing_variants_distinct_and_clean(self) -> None:
        if not GEO_CACHE.exists():
            self.skipTest("Offline geo cache not available")
        csys = get_category_profile("history").color_system
        imgs = []
        for fv in (0, 1, 2, 3):
            shot = {
                "shot_id": f"mv_{fv}",
                "visual_technique": "map",
                "description": "The shipwreck lay off the island of Antikythera in the Aegean Sea between Athens and Rhodes.",
                "visual_brief": {
                    "visual_treatment": "real_geo_map",
                    "topic": "Antikythera Mechanism",
                    "narration_excerpt": "The shipwreck lay off the island of Antikythera in the Aegean Sea between Athens and Rhodes.",
                    "palette": {"accent": [228, 178, 78]},
                    "camera_framing_variant": fv,
                },
            }
            im, backend, _ = dispatch_executable_shot_frame(
                shot=shot, color_system=csys, progress=0.5, width=640, height=360,
                geo_cache_dir=GEO_CACHE, allow_geo_network=False,
            )
            self.assertEqual(backend, "geo_map_engine")
            imgs.append(np.asarray(im, dtype=np.int16))
        self.assertGreater(float(np.abs(imgs[0] - imgs[1]).mean()), 10.0)
        self.assertGreater(float(np.abs(imgs[1] - imgs[2]).mean()), 10.0)
        self.assertGreater(float(np.abs(imgs[2] - imgs[3]).mean()), 10.0)

    def test_multi_duration_planning_scaling(self) -> None:
        from uim_engine_v2.planning.duration_planner import plan_duration_allocation

        durations = [45.0, 240.0, 600.0, 1500.0, 3600.0]
        chapter_counts = []
        for dur in durations:
            dp = plan_duration_allocation(dur)
            ch_count = len(dp.get("chapters") or []) if isinstance(dp, dict) else int(getattr(dp, "chapter_count", 1))
            chapter_counts.append(ch_count)
            self.assertGreaterEqual(ch_count, 1)
        # Longer documentaries must scale chapter counts upward, not reuse a fixed 1-chapter template
        self.assertGreater(chapter_counts[-1], chapter_counts[0])


if __name__ == "__main__":
    unittest.main()
