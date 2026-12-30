"""Phase 5 Prompt 5/10 — Universal Autonomous Visual Intelligence Tests.

Covers:
- Live-probed CapabilityRegistry & honest 6-step gap resolver (no slideshow fallback)
- Narrative-driven visual decision records across 8 unseen documentary domains
- Feature-based visual similarity scoring in CreativeMemoryStore
- Structured defect records in VisualCriticRepairEngine
- Meta-narration stripping & complete clause preservation
- Actual rendered pixel difference between repeated map camera_framing_variants
"""

from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.planning.topic_engine import get_category_profile
from uim_engine_v2.qa.visual_critic_repair import build_structured_defect_records
from uim_engine_v2.visual_intelligence.capability_registry import CapabilityRegistry
from uim_engine_v2.visual_intelligence.creative_memory import visual_similarity_score
from uim_engine_v2.visual_intelligence.visual_brief_director import (
    VisualBriefDirector,
    split_semantic_clauses,
)

GEO_CACHE = Path("/working_dir/c_2d0580df2d6397be/uim_studio_recovery/geo_cache")


class TestPhase5VisualIntelligence(unittest.TestCase):
    def test_capability_registry_and_honest_gap_resolution(self) -> None:
        reg = CapabilityRegistry(geo_cache_dir=GEO_CACHE)
        manifest = reg.to_manifest()
        self.assertIn("procedural_2d_graphics", manifest["available"])
        self.assertIn("kinetic_typography", manifest["available"])
        self.assertIn("external_ai_image_video_gen", manifest["unavailable"])
        self.assertIn("photorealistic_3d_blender_cgi", manifest["unavailable"])

        gap = reg.resolve_capability_gap(
            required_capabilities=["photorealistic_3d_blender_cgi", "kinetic_typography"],
            narrative_mode="mechanism_reveal",
            has_verified_asset=False,
            requires_process_motion=True,
        )
        self.assertTrue(gap["gap_detected"])
        self.assertFalse(gap["slideshow_fallback_used"])
        self.assertIn("mechanical_structural_viz", gap["resolved_capabilities"])
        self.assertTrue(len(gap["limitation_note"]) > 10)

    def test_eight_unseen_domains_decision_records(self) -> None:
        unseen_cases = [
            ("history", "The Printing Press of Johannes Gutenberg", "In 1450 Mainz, Johannes Gutenberg assembled movable metal type to print books rapidly across Europe."),
            ("space", "Neutron Star Collisions and Gravitational Waves", "In 2017, two neutron stars collided and sent ripples of gravitational waves across deep space."),
            ("science", "CRISPR-Cas9 Gene Editing", "A guide RNA molecule directs the Cas9 enzyme to a specific DNA sequence inside the living cell."),
            ("engineering", "Suspension Bridge Load Distribution", "Steel suspension cables transfer tension forces downward into massive anchored towers."),
            ("history", "Shrinking of the Aral Sea", "Between 1960 and 2000, diverting two major rivers caused the Aral Sea shoreline to retreat dramatically."),
            ("science", "Public-Key Cryptography", "Unlike symmetric ciphers, public-key encryption uses paired mathematical keys to protect online messages."),
            ("history", "Bretton Woods Conference of 1944", "Delegates from 44 nations met in 1944 to establish fixed currency exchange rules and trade stability."),
            ("history", "Carved Pillars of Gobekli Tepe", "Archaeologists excavated 11,000-year-old limestone pillars carved with animal reliefs in southern Turkey."),
        ]
        reg = CapabilityRegistry(geo_cache_dir=GEO_CACHE)
        director = VisualBriefDirector(capability_registry=reg)
        seen_concepts = set()

        for idx, (cat, topic, narration) in enumerate(unseen_cases):
            ep = {
                "episode_id": f"unseen_{idx}",
                "topic": topic,
                "category": cat,
                "chapters": [{
                    "chapter_id": "c01",
                    "title": topic,
                    "shots": [{
                        "shot_id": f"u{idx}_s01",
                        "visual_technique": "editorial_2d",
                        "description": narration,
                    }],
                }],
            }
            director.attach_episode_briefs(ep)
            brief = ep["chapters"][0]["shots"][0]["visual_brief"]
            dr = brief.get("decision_record")
            self.assertIsNotNone(dr)
            self.assertEqual(dr["schema"], "uim.visual_decision_record.v1")
            self.assertTrue(len(dr["information_dimensions"]) >= 1)
            self.assertTrue(len(dr["composition_layers"]) >= 2)
            self.assertTrue(len(dr["qa_criteria"]) >= 4)
            self.assertTrue(len(dr["alternative_concepts_considered"]) >= 1)
            # Every required capability reported must genuinely be available or honestly gap-resolved
            for cap in dr["required_capabilities"]:
                if not reg.is_available(cap):
                    self.assertTrue(dr["capability_gap_resolution"]["gap_detected"])
            seen_concepts.add(dr["selected_visual_concept"])

        # Across 8 completely different domains, the director must produce multiple distinct concepts
        self.assertGreaterEqual(len(seen_concepts), 4)

    def test_meta_narration_stripping_and_no_trailing_stub(self) -> None:
        c1 = split_semantic_clauses("In this chapter, we examine the Antikythera wreck near Crete.", max_chars=128)
        self.assertFalse(c1[0].lower().startswith("in this chapter"))
        self.assertIn("Antikythera wreck", c1[0])

        long_stmt = (
            "It could also be used to track the four-year cycle of athletic games, "
            "similar to an olympiad, the cycle of the ancient Olympic Games."
        )
        c2 = split_semantic_clauses(long_stmt, max_chars=128)
        for clause in c2:
            self.assertFalse(clause.lower().endswith("the cycle"))

    def test_visual_similarity_and_structured_defects(self) -> None:
        b1 = {
            "visual_treatment": "exploded_diagram",
            "visual_motif": "interlocking_gears",
            "camera_motion": "macro_orbit_push",
            "narrative_mode": "mechanism_reveal",
            "camera_framing_variant": 0,
            "decision_record": {"composition_layers": ["a", "b", "c"]},
        }
        b2 = dict(b1)
        b3 = {
            "visual_treatment": "cause_effect_flow",
            "visual_motif": "astronomical_cycles",
            "camera_motion": "field_flow_sweep",
            "narrative_mode": "cause_and_effect",
            "camera_framing_variant": 1,
            "decision_record": {"composition_layers": ["x", "y"]},
        }
        sim_same = visual_similarity_score(b1, b2)
        sim_diff = visual_similarity_score(b1, b3)
        self.assertTrue(sim_same["visually_repetitive"])
        self.assertFalse(sim_diff["visually_repetitive"])
        self.assertGreater(sim_same["similarity_score"], sim_diff["similarity_score"])

        recs = build_structured_defect_records(
            shot_id="c01_s02",
            timestamp_sec=14.5,
            defects=["repeated_framing", "unsupported_label"],
            old_treatment="real_geo_map",
            new_treatment="real_geo_map",
            resolved=True,
        )
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["scene_id"], "c01_s02")
        self.assertTrue(recs[0]["post_repair_verified"])

    def test_real_geo_map_framing_variants_differ_in_rendered_pixels(self) -> None:
        if not GEO_CACHE.exists():
            self.skipTest("Offline geo cache not available")
        color_sys = get_category_profile("history").color_system
        base_shot = {
            "shot_id": "m1",
            "visual_technique": "map",
            "description": "The shipwreck lay off the island of Antikythera in the Aegean Sea between Athens and Rhodes.",
            "visual_brief": {
                "visual_treatment": "real_geo_map",
                "topic": "Antikythera Mechanism",
                "narration_excerpt": "The shipwreck lay off the island of Antikythera in the Aegean Sea between Athens and Rhodes.",
                "palette": {"accent": [228, 178, 78]},
                "camera_framing_variant": 0,
            },
        }
        shot_v1 = {
            **base_shot,
            "visual_brief": {**base_shot["visual_brief"], "camera_framing_variant": 1},
        }
        shot_v2 = {
            **base_shot,
            "visual_brief": {**base_shot["visual_brief"], "camera_framing_variant": 2},
        }
        im0, _, _ = dispatch_executable_shot_frame(shot=base_shot, color_system=color_sys, progress=0.5, width=640, height=360, geo_cache_dir=GEO_CACHE, allow_geo_network=False)
        im1, _, _ = dispatch_executable_shot_frame(shot=shot_v1, color_system=color_sys, progress=0.5, width=640, height=360, geo_cache_dir=GEO_CACHE, allow_geo_network=False)
        im2, _, _ = dispatch_executable_shot_frame(shot=shot_v2, color_system=color_sys, progress=0.5, width=640, height=360, geo_cache_dir=GEO_CACHE, allow_geo_network=False)
        diff_01 = float(np.abs(np.asarray(im0, dtype=np.int16) - np.asarray(im1, dtype=np.int16)).mean())
        diff_12 = float(np.abs(np.asarray(im1, dtype=np.int16) - np.asarray(im2, dtype=np.int16)).mean())
        self.assertGreater(diff_01, 12.0, f"Map framing v0 vs v1 too similar: MAE={diff_01:.2f}")
        self.assertGreater(diff_12, 12.0, f"Map framing v1 vs v2 too similar: MAE={diff_12:.2f}")


if __name__ == "__main__":
    unittest.main()
