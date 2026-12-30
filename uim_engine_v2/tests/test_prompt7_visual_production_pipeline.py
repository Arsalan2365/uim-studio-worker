from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
from uim_engine_v2.qa.visual_critic_repair import evaluate_visual_scene_quality
from uim_engine_v2.visual_intelligence.creative_memory import (
    CreativeMemoryStore,
    audit_episode_repetition,
)
from uim_engine_v2.visual_intelligence.visual_brief_director import (
    VisualBriefDirector,
    analyze_narrative_beat,
    classify_visual_motif,
)


class TestPrompt7VisualProductionPipeline(unittest.TestCase):
    def test_narrative_beat_understanding_extracts_full_dimensions(self) -> None:
        beat = analyze_narrative_beat(
            "In 1914, gravity-fed lock chambers at Gatun Lake lift ships 26 meters above sea level "
            "between the Atlantic and Pacific oceans, because water flows from the freshwater reservoir into each chamber.",
            category="engineering",
            topic="Panama Canal",
            previously_established=["Panama Isthmus"],
        )
        self.assertIn("1914", beat["dates"])
        self.assertEqual(beat["process_kind"], "physical_process")
        self.assertTrue(beat["spatial_relationships"])
        self.assertTrue(beat["quantitative_data"])
        self.assertIsNotNone(beat["causal_pair"])
        self.assertEqual(beat["previously_established_visuals"], ["Panama Isthmus"])
        self.assertTrue(bool(beat["communicative_purpose"]))

    def test_beat_driven_motif_selection_avoids_topic_hardcoding_and_substring_bugs(self) -> None:
        # Word-boundary guard: "International Monetary Fund" must NOT trigger "rna" -> molecular_strand
        self.assertEqual(
            classify_visual_motif(
                "The International Monetary Fund established fixed exchange rates under the gold standard.",
                category="economics",
            ),
            "economic_flow_network",
        )
        # Same topic (Neutron star), different beats -> different motifs
        self.assertEqual(
            classify_visual_motif(
                "When nuclear fuel is exhausted, gravitational collapse crushes the stellar core.",
                category="astronomy",
            ),
            "gravitational_collapse",
        )
        self.assertEqual(
            classify_visual_motif(
                "A rapidly spinning pulsar sweeps electromagnetic radiation beams across space.",
                category="astronomy",
            ),
            "wave_field_radiation",
        )
        # Printing press gets mechanical_press_diffusion, never optical_lithography_beam
        self.assertEqual(
            classify_visual_motif(
                "Movable type and ink rollers allowed Gutenberg print shops to multiply broadsheets across Europe.",
                category="technology",
            ),
            "mechanical_press_diffusion",
        )
        # Panama Canal / Roman aqueduct hydraulic beats
        self.assertEqual(
            classify_visual_motif(
                "A third, wider lane of locks lowers ships at the other end of the canal.",
                category="engineering",
            ),
            "hydraulic_chamber",
        )
        self.assertEqual(
            classify_visual_motif(
                "Roman engineers built gravity-fed aqueduct channels across valleys.",
                category="engineering",
            ),
            "hydraulic_chamber",
        )
        # Geology & photosynthesis universal motifs
        self.assertEqual(
            classify_visual_motif(
                "Oceanic lithosphere dives beneath continental crust along a subduction plate boundary.",
                category="geology",
            ),
            "tectonic_plate_boundary",
        )
        self.assertEqual(
            classify_visual_motif(
                "Chlorophyll inside chloroplasts absorbs sunlight photons to convert carbon dioxide into glucose.",
                category="science",
            ),
            "radiant_energy_conversion",
        )

    def test_creative_memory_tracks_nine_dimensions_and_purposeful_continuity(self) -> None:
        shots = [
            {
                "shot_id": "s1",
                "visual_treatment": "exploded_diagram",
                "visual_brief": {
                    "visual_treatment": "exploded_diagram",
                    "visual_motif": "tectonic_plate_boundary",
                    "layout_archetype": "annotated_diagram_split",
                    "camera_motion": "push_in",
                    "transition_style": "dissolve",
                    "palette": {"bg": [14, 18, 28], "accent": [224, 178, 92]},
                    "text_density_words": 18,
                    "primary_subject": "Subduction Zone",
                },
            },
            {
                "shot_id": "s2",
                "visual_treatment": "atmospheric_scene_plate",
                "visual_brief": {
                    "visual_treatment": "atmospheric_scene_plate",
                    "visual_motif": "tectonic_plate_boundary",
                    "motif_continuity_reason": "multi_stage_mechanism_continuity",
                    "layout_archetype": "wide_stage_callout",
                    "camera_motion": "pan_right",
                    "transition_style": "wipe",
                    "palette": {"bg": [14, 18, 28], "accent": [224, 178, 92]},
                    "text_density_words": 22,
                    "primary_subject": "Mantle Convection",
                },
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            mem = CreativeMemoryStore(Path(td) / "creative_memory.json")
            mem.record_episode_plan({"episode_id": "ep_p7_test", "topic": "Plate tectonics", "chapters": [{"shots": shots}]})
            self.assertEqual(mem.data["color_lighting_counts"].get("bg:[14, 18, 28]|acc:[224, 178, 92]"), 2)
            self.assertEqual(len(mem.data["text_density_history"]), 2)
            self.assertIn("Subduction Zone", mem.data["established_visuals"])

        audit = audit_episode_repetition({"chapters": [{"shots": shots}]})
        self.assertTrue(audit["passed"])
        self.assertEqual(audit["metrics"]["purposeful_continuity_shots"], 1)
        self.assertEqual(audit["metrics"]["distinct_treatments"], 2)

    def test_four_new_motifs_and_scale_comparison_render_1080p_with_motion(self) -> None:
        director = VisualBriefDirector()
        cases = [
            ("Plate tectonics", "geology", "Oceanic lithosphere subducts beneath continental crust driven by mantle convection.", "exploded_diagram", "tectonic_plate_boundary"),
            ("Photosynthesis", "science", "Chlorophyll absorbs sunlight photons and converts carbon dioxide into glucose.", "atmospheric_scene_plate", "radiant_energy_conversion"),
            ("Printing press", "technology", "Ink rollers and movable type matrices press broadsheets across a European diffusion network.", "atmospheric_scene_plate", "mechanical_press_diffusion"),
            ("Neutron star", "astronomy", "A rapidly spinning pulsar emits twin electromagnetic radiation beams.", "exploded_diagram", "wave_field_radiation"),
            ("Neutron star", "astronomy", "Neutron star radii lie in the range 7-9 km compared to solar mass progenitors.", "scale_comparison_graphic", "gravitational_collapse"),
        ]
        for topic, cat, text, treatment, expected_motif in cases:
            shot = {"shot_id": "c01_s01", "description": text, "narration_text": text, "duration_sec": 4.0}
            brief = director.build_shot_brief(
                shot=shot,
                topic=topic,
                category=cat,
                chapter_title=f"{topic}: Mechanism",
                recent_treatments=[],
            )
            brief["visual_treatment"] = treatment
            brief["visual_motif"] = expected_motif
            f_start, _ = render_visual_brief_frame(brief=brief, width=1920, height=1080, progress=0.1, allow_geo_network=False)
            f_end, _ = render_visual_brief_frame(brief=brief, width=1920, height=1080, progress=0.9, allow_geo_network=False)
            self.assertEqual(f_start.size, (1920, 1080))
            self.assertEqual(f_end.size, (1920, 1080))
            a0 = np.asarray(f_start, dtype=np.float32)
            a1 = np.asarray(f_end, dtype=np.float32)
            delta = float(np.mean(np.abs(a1 - a0)))
            self.assertGreater(delta, 0.2, f"Expected purposeful motion delta for {expected_motif}/{treatment}")
            self.assertGreater(float(np.std(a0)), 12.0, f"Expected non-blank frame for {expected_motif}/{treatment}")

    def test_ten_criterion_visual_quality_gate_passes_good_and_catches_defective(self) -> None:
        director = VisualBriefDirector()
        narration = "Oceanic lithosphere subducts beneath continental crust along an active plate boundary in the asthenosphere."
        shot = {"shot_id": "c01_s01", "description": narration, "narration_text": narration, "duration_sec": 4.0}
        brief = director.build_shot_brief(
            shot=shot,
            topic="Plate tectonics",
            category="geology",
            chapter_title="Subduction",
            recent_treatments=[],
        )
        brief["visual_treatment"] = "exploded_diagram"
        brief["visual_motif"] = "tectonic_plate_boundary"
        frames = [
            render_visual_brief_frame(brief=brief, width=1920, height=1080, progress=p, allow_geo_network=False)[0]
            for p in (0.15, 0.5, 0.85)
        ]
        shot["visual_treatment"] = "exploded_diagram"
        shot["visual_brief"] = brief
        good_eval = evaluate_visual_scene_quality(shot, frames)
        self.assertEqual(len(good_eval["checks"]), 10)
        self.assertGreaterEqual(good_eval["score"], 0.9)
        self.assertEqual(good_eval["status"], "PASS")

        # Blank static frames must fail visually_complete & purposeful_motion
        blank = Image.new("RGB", (960, 540), (0, 0, 0))
        bad_eval = evaluate_visual_scene_quality(shot, [blank, blank, blank])
        self.assertEqual(bad_eval["status"], "FAIL")
        self.assertFalse(bad_eval["checks"]["visually_complete"])
        self.assertFalse(bad_eval["checks"]["purposeful_motion"])


if __name__ == "__main__":
    unittest.main()
