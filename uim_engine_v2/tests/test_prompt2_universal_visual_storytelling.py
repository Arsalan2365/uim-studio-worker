"""Prompt 2/12 — Universal Autonomous Visual Storytelling Engine Tests.

Verifies topic-independent narrative understanding, domain routing across 8 unseen
domains, causal accuracy, evidence/reconstruction distinction, composition
repetition detection (including Antikythera-style repeated gears), and real CPU
frame rendering without hardcoding topics.
"""

from __future__ import annotations

import unittest

from PIL import Image

from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.qa.visual_critic_repair import (
    inspect_shot_editorial_and_continuity,
    inspect_shot_frames,
)
from uim_engine_v2.visual_intelligence.creative_memory import audit_episode_repetition
from uim_engine_v2.visual_intelligence.visual_brief_director import (
    VisualBriefDirector,
    analyze_narrative_beat,
    classify_visual_motif,
    extract_causal_pair,
)

EIGHT_UNSEEN_DOMAINS: tuple[tuple[str, str], ...] = (
    ("The Fall of the Inca Empire", "history"),
    ("How Neutron Stars Collapse into Black Holes", "astronomy"),
    ("How mRNA Vaccines Train the Immune System", "biology"),
    ("How the Panama Canal Locks Lift Massive Ships", "engineering"),
    ("The 1997 Asian Financial Crisis and Currency Contagion", "economics"),
    ("Why the Strait of Hormuz Controls Global Oil", "geography"),
    ("How Extreme Ultraviolet Lithography Prints 2nm Chips", "technology"),
    ("Ada Lovelace and the Analytical Engine", "biography"),
)


class TestPrompt2UniversalVisualStorytelling(unittest.TestCase):
    def test_narrative_understanding_and_evidence_strength(self) -> None:
        bio_nu = analyze_narrative_beat(
            "Inside human cells, mRNA vaccines instruct ribosomes to synthesize a harmless spike protein, training antibodies.",
            category="biology",
            topic="mRNA Vaccines",
        )
        self.assertEqual(bio_nu["process_kind"], "physical_process")
        self.assertTrue(bio_nu["is_reconstruction"])
        self.assertIn("Reconstruction", bio_nu["evidence_disclosure"])

        uncertain_nu = analyze_narrative_beat(
            "Historians still debate whether a sudden drought may have triggered the collapse of the ancient settlement.",
            category="history",
            topic="Ancient Settlement",
        )
        self.assertEqual(uncertain_nu["evidence_strength"], "uncertain_or_disputed")
        self.assertIn("Disputed", uncertain_nu["evidence_disclosure"])

        archival_nu = analyze_narrative_beat(
            "The 1901 shipwreck photograph documents the recovered bronze fragments in Athens.",
            category="history",
            topic="Shipwreck",
            has_verified_plate=True,
        )
        self.assertEqual(archival_nu["evidence_strength"], "verified_archival")
        self.assertFalse(archival_nu["is_reconstruction"])
        self.assertIn("1901", archival_nu["dates"])

    def test_causal_pair_extraction_accuracy(self) -> None:
        cp = extract_causal_pair(
            "Thailand floated the baht in 1997, which triggered rapid capital outflows across Southeast Asian markets."
        )
        self.assertIsNotNone(cp)
        assert cp is not None
        self.assertIn("baht", cp["cause"].lower())
        self.assertIn("capital outflows", cp["effect"].lower())

        cp2 = extract_causal_pair(
            "Gravity-fed water lifts massive cargo ships 26 meters inside dual hydraulic lock chambers."
        )
        self.assertIsNotNone(cp2)
        assert cp2 is not None
        self.assertIn("water", cp2["cause"].lower())
        self.assertIn("ships", cp2["effect"].lower())

    def test_eight_unseen_domains_no_collapse_and_relevance(self) -> None:
        for topic, category in EIGHT_UNSEEN_DOMAINS:
            plan = build_autonomous_topic_plan(
                topic=topic,
                category=category,
                target_duration_sec=180.0,
                allow_network_research=False,
            )
            shots = [s for ch in plan["chapters"] for s in ch["shots"]]
            self.assertGreaterEqual(len(shots), 4, f"Too few shots for {topic}")

            techniques = {s["visual_technique"] for s in shots}
            treatments = {(s.get("visual_brief") or {}).get("visual_treatment") for s in shots}
            self.assertGreaterEqual(
                len(techniques),
                2,
                f"Domain '{category}' ({topic}) collapsed to 1 technique: {techniques}",
            )
            self.assertGreaterEqual(
                len(treatments),
                2,
                f"Domain '{category}' ({topic}) collapsed to 1 visual treatment: {treatments}",
            )

            # Economics must not collapse to archival-only
            if category == "economics":
                self.assertNotEqual(techniques, {"archival_footage"})

            # Biography must not collapse to scene_3d-only
            if category == "biography":
                self.assertNotEqual(techniques, {"scene_3d"})

            # mRNA vaccines must never receive irrelevant geographic maps
            if "mRNA" in topic:
                self.assertNotIn("map", techniques, "mRNA vaccines received an irrelevant map technique")
                self.assertNotIn("real_geo_map", treatments, "mRNA vaccines received an irrelevant real_geo_map")

            # Every shot carries narrative_understanding and decision_record with evidence_strength
            for sh in shots:
                vb = sh.get("visual_brief") or {}
                self.assertIn("narrative_understanding", vb)
                self.assertIn("evidence_strength", vb.get("decision_record") or {})

    def test_domain_specific_motifs_generalize_without_gears_fallback(self) -> None:
        self.assertEqual(
            classify_visual_motif(
                "Hydraulic lock chambers lift cargo ships 26 meters above sea level using gravity-fed water.",
                category="engineering",
            ),
            "hydraulic_chamber",
        )
        self.assertEqual(
            classify_visual_motif(
                "When a neutron star exceeds the Tolman-Oppenheimer-Volkoff limit, gravitational collapse forms a black hole.",
                category="astronomy",
            ),
            "gravitational_collapse",
        )
        self.assertEqual(
            classify_visual_motif(
                "Extreme ultraviolet lithography bounces 13.5nm light off multilayer mirrors to print 2nm transistors on a silicon wafer.",
                category="technology",
            ),
            "optical_lithography_beam",
        )
        self.assertEqual(
            classify_visual_motif(
                "Currency devaluation and foreign reserve depletion triggered financial crisis contagion across regional banks.",
                category="economics",
            ),
            "economic_flow_network",
        )
        self.assertEqual(
            classify_visual_motif(
                "Mathematician Ada Lovelace published visionary notes on the Analytical Engine, shaping her lifelong legacy.",
                category="biography",
            ),
            "biographical_arc",
        )

    def test_repetition_detection_catches_antikythera_repeated_gears_and_empty_space(self) -> None:
        synthetic_plan = {
            "episode_id": "test_rep",
            "chapters": [
                {
                    "chapter_id": "c01",
                    "shots": [
                        {
                            "shot_id": f"c01_s0{i}",
                            "transition": {"type": "cut"},
                            "visual_brief": {
                                "visual_treatment": "exploded_diagram",
                                "narrative_mode": "mechanism_reveal",
                                "visual_motif": "interlocking_gears",
                                "camera_framing_variant": 0,
                                "primary_subject": "Antikythera",
                                "headline_text": "Antikythera",
                                "callout_nodes": ["Bronze gear train"],
                            },
                        }
                        for i in range(1, 5)
                    ],
                }
            ],
        }
        rep = audit_episode_repetition(synthetic_plan)
        self.assertFalse(rep["passed"])
        issue_types = {iss["type"] for iss in rep["issues"]}
        self.assertIn("repeated_diagram_motif", issue_types)
        self.assertIn("repeated_scene_layout", issue_types)
        self.assertIn("reused_camera_framing", issue_types)
        self.assertIn("repeated_transition", issue_types)

        ed_defects = inspect_shot_editorial_and_continuity(
            synthetic_plan["chapters"][0]["shots"][3],
            prev_shots=synthetic_plan["chapters"][0]["shots"][:3],
        )
        self.assertIn("repeated_diagram_motif", ed_defects)

        # Synthetic mostly-empty dark frame must trigger excessive_empty_space / dark_or_blank_frame
        dark_img = Image.new("RGB", (640, 360), (14, 16, 22))
        critic_res = inspect_shot_frames([dark_img, dark_img])
        self.assertEqual(critic_res["status"], "FAIL")
        self.assertIn("excessive_empty_space", critic_res["defects"])

    def test_real_cpu_frame_rendering_across_new_motifs_and_tight_cards(self) -> None:
        director = VisualBriefDirector()
        samples = [
            ("engineering", "Panama Canal Locks", "Hydraulic lock chambers lift massive cargo ships 26 meters above sea level using gravity-fed water.", "scene_3d", "exploded_diagram"),
            ("astronomy", "Neutron Star Collapse", "When a massive neutron star exceeds its mass limit, gravitational collapse creates an event horizon.", "physical_simulation", "exploded_diagram"),
            ("technology", "EUV Lithography", "Extreme ultraviolet lithography reflects 13.5nm light off multilayer mirrors onto a silicon wafer.", "scene_3d", "exploded_diagram"),
            ("economics", "1997 Asian Financial Crisis", "Currency devaluation in 1997 triggered rapid capital flight and financial contagion across Asian markets.", "editorial_2d", "cause_effect_flow"),
            ("biography", "Ada Lovelace", "Mathematician Ada Lovelace published visionary notes on the Analytical Engine in 1843.", "editorial_2d", "atmospheric_scene_plate"),
            ("history", "Editorial Thesis", "Short thesis statement that should fit tightly inside its editorial card without empty voids.", "typography", "kinetic_statement"),
        ]
        for idx, (cat, topic, text, tech, force_tr) in enumerate(samples):
            shot = {"shot_id": f"t_s0{idx+1}", "description": text, "visual_technique": tech, "motion_profile": "slow_push"}
            brief = director.build_shot_brief(
                shot=shot,
                topic=topic,
                category=cat,
                chapter_title=topic,
                recent_treatments=[],
                has_verified_plate=False,
            )
            brief["visual_treatment"] = force_tr
            frames = [
                render_visual_brief_frame(brief=brief, width=960, height=540, progress=p)[0]
                for p in (0.1, 0.5, 0.9)
            ]
            res = inspect_shot_frames(frames)
            self.assertEqual(res["status"], "PASS", f"Rendered frame failed QA for {topic} ({force_tr}): {res}")
            self.assertNotIn("excessive_empty_space", res["defects"])


if __name__ == "__main__":
    unittest.main()
