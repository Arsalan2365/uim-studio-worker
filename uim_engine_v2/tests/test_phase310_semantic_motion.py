"""Phase 3.10 deterministic offline tests (ZERO Gemini calls, ZERO TTS calls)."""

from __future__ import annotations

import unittest

import numpy as np
from PIL import Image

from uim_engine_v2.editing.kinetic_typography import (
    check_text_clipping,
    check_text_collisions,
    contrast_ratio,
    draw_cutout_stamp,
    draw_focus_word_dim,
    draw_highlight_sweep,
    draw_mask_reveal_text,
    draw_number_counter,
    draw_tracking_compress_text,
)
from uim_engine_v2.editing.motion_primitives import (
    draw_diagram_assembly,
    draw_map_route_frame,
    draw_mechanical_cutaway,
    draw_scale_transition,
    sample_polyline_path,
)
from uim_engine_v2.editing.universal_renderers import render_editorial_shot, render_semantic_action_frame
from uim_engine_v2.qa.semantic_visual_qa import compute_frame_motion_metrics, evaluate_semantic_visual_qa
from uim_engine_v2.visual_intelligence.continuity_planner import plan_shot_continuity
from uim_engine_v2.visual_intelligence.semantic_beat_graph import build_semantic_beat_graph, extract_semantic_beat
from uim_engine_v2.visual_intelligence.visual_action_planner import plan_visual_action, validate_visual_action


class TestPhase310SemanticMotion(unittest.TestCase):
    def test_01_semantic_beat_extraction_and_fallback(self) -> None:
        evidence = [
            {
                "id": "ev1",
                "title": "Voyager 1 Trajectory",
                "url": "https://example.org/voyager",
                "excerpt": "Voyager 1 launched in 1977 and reached 24 billion km from Earth.",
            }
        ]
        chapters = [
            {
                "chapter_id": "c01",
                "title": "Voyager 1",
                "duration_sec": 20.0,
                "narration": (
                    "Voyager 1 launched in 1977 on a trajectory past Jupiter. "
                    "It drifted silently through the void."
                ),
            }
        ]
        graph = build_semantic_beat_graph(topic="Voyager", category="space", chapters=chapters, evidence=evidence)
        self.assertEqual(graph["beat_count"], 2)
        b0, b1 = graph["beats"]
        self.assertEqual(b0["action_category"], "trajectory")
        self.assertEqual(b0["time_date"], "1977")
        self.assertIn("https://example.org/voyager", b0["evidence_refs"])
        self.assertEqual(b1["action_category"], "narrative")
        self.assertIn("generic_narration_fallback", b1["uncertainty_notes"])

    def test_02_evidence_grounded_visual_action_selection(self) -> None:
        beat = extract_semantic_beat(
            beat_id="c01_b01",
            chapter_id="c01",
            beat_index=0,
            total_beats=1,
            text="The fleet sailed from Rhodes to Athens across the Aegean.",
            duration_sec=10.0,
            evidence=[{"url": "https://example.org/fleet", "title": "Aegean Fleet", "excerpt": "Fleet sailed from Rhodes to Athens."}],
            structured_hint={
                "waypoints": [
                    {"name": "Rhodes", "lat": 36.43, "lon": 28.22},
                    {"name": "Athens", "lat": 37.98, "lon": 23.72},
                ]
            },
        )
        act = plan_visual_action(beat.to_dict())
        self.assertEqual(act.action_type, "map_route_animation")
        self.assertIsNone(act.rejection_reason)
        self.assertTrue(act.reconstruction_disclosure)

    def test_03_unsupported_actions_are_rejected_honestly(self) -> None:
        # Map route without waypoints -> rejected
        beat_no_wp = {"beat_id": "b1", "chapter_id": "c01", "action_category": "movement", "duration_sec": 5.0, "metadata": {}}
        ok, reason = validate_visual_action("map_route_animation", beat_no_wp)
        self.assertFalse(ok)
        self.assertEqual(reason, "missing_verified_waypoints_min_2")
        act = plan_visual_action(beat_no_wp)
        self.assertEqual(act.action_type, "contextual_parallax_examine")
        self.assertEqual(act.rejection_reason, "missing_verified_waypoints_min_2")

        # Boundary change without polygons -> rejected
        ok2, reason2 = validate_visual_action("boundary_transition", {"metadata": {}})
        self.assertFalse(ok2)
        self.assertEqual(reason2, "missing_verified_before_after_polygons")

        # Numerical counter without numeric value+unit -> rejected
        ok3, reason3 = validate_visual_action("data_counter_scale", {"metadata": {}})
        self.assertFalse(ok3)
        self.assertEqual(reason3, "missing_numeric_value_and_unit")

        # Timeline without >= 2 dated events -> rejected
        ok4, reason4 = validate_visual_action("timeline_event_build", {"metadata": {"timeline_events": [{"date": "1901"}]}})
        self.assertFalse(ok4)
        self.assertEqual(reason4, "missing_dated_timeline_events_min_2")

    def test_04_route_following_animation_progression(self) -> None:
        pts = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)]
        d0, h0, ang0 = sample_polyline_path(pts, 0.0)
        d5, h5, ang5 = sample_polyline_path(pts, 0.5)
        d1, h1, ang1 = sample_polyline_path(pts, 1.0)
        self.assertEqual(h0, (0.0, 0.0))
        self.assertAlmostEqual(h5[0], 100.0, delta=0.5)
        self.assertAlmostEqual(h5[1], 0.0, delta=0.5)
        self.assertAlmostEqual(h1[0], 100.0, delta=0.5)
        self.assertAlmostEqual(h1[1], 100.0, delta=0.5)
        self.assertEqual(len(d1), 3)

        wps = [{"name": "A", "lat": 36.0, "lon": 22.0}, {"name": "B", "lat": 38.0, "lon": 26.0}]
        bounds = {"min_lat": 34.0, "max_lat": 40.0, "min_lon": 20.0, "max_lon": 28.0}
        f0 = np.asarray(draw_map_route_frame(640, 360, wps, bounds, 0.1).convert("RGB"))
        f1 = np.asarray(draw_map_route_frame(640, 360, wps, bounds, 0.9).convert("RGB"))
        self.assertGreater(float(np.mean(np.abs(f1.astype(np.float32) - f0.astype(np.float32)))), 0.2)

    def test_05_mechanical_component_animation(self) -> None:
        comps = [
            {"label": "Drive Gear", "teeth": 24, "cx": 0.40, "cy": 0.52, "radius_frac": 0.22, "direction": 1},
            {"label": "Driven Pinion", "teeth": 16, "cx": 0.62, "cy": 0.52, "radius_frac": 0.15, "direction": -1},
        ]
        f0 = np.asarray(draw_mechanical_cutaway(640, 360, comps, 0.25).convert("RGB"))
        f1 = np.asarray(draw_mechanical_cutaway(640, 360, comps, 0.75).convert("RGB"))
        self.assertGreater(float(np.mean(np.abs(f1.astype(np.float32) - f0.astype(np.float32)))), 1.0)

    def test_06_diagram_assembly_progressive(self) -> None:
        nodes = [
            {"id": "in", "label": "Input", "x": 0.25, "y": 0.5},
            {"id": "proc", "label": "Process", "x": 0.50, "y": 0.5},
            {"id": "out", "label": "Output", "x": 0.75, "y": 0.5},
        ]
        edges = [{"from": "in", "to": "proc"}, {"from": "proc", "to": "out"}]
        f0 = np.asarray(draw_diagram_assembly(640, 360, nodes, edges, 0.05).convert("RGB"))
        f1 = np.asarray(draw_diagram_assembly(640, 360, nodes, edges, 0.95).convert("RGB"))
        self.assertGreater(float(np.mean(np.abs(f1.astype(np.float32) - f0.astype(np.float32)))), 2.0)

    def test_07_kinetic_typography_primitives(self) -> None:
        canvas = Image.new("RGBA", (800, 450), (12, 15, 21, 255))
        b1 = draw_mask_reveal_text(canvas, "Precision Gear Train", 60, 60, 0.8)
        b2 = draw_number_counter(canvas, 30, "gears", 60, 140, 0.5)
        b3 = draw_highlight_sweep(canvas, "Verified ratio", 60, 240, 0.9)
        b4 = draw_focus_word_dim(canvas, ["Real", "motion", "from", "data"], 1, 60, 310, 0.8)
        b5 = draw_cutout_stamp(canvas, "VERIFIED", 640, 360, 0.9)
        b6 = draw_tracking_compress_text(canvas, "ENGINEERING", 60, 25, 0.9)
        for box in (b1, b2, b3, b4, b5, b6):
            self.assertEqual(len(box["bbox"]), 4)
        self.assertIn("26 gears", b2["text"])  # ease_out_cubic(0.5) = 0.875 -> 26.25
        self.assertIn("0 gears", draw_number_counter(canvas, 30, "gears", 60, 140, 0.0)["text"])
        self.assertIn("30 gears", draw_number_counter(canvas, 30, "gears", 60, 140, 1.0)["text"])

    def test_08_text_clipping_overlap_and_contrast(self) -> None:
        boxes = [
            {"text": "A", "bbox": [100, 100, 300, 150], "fg": (244, 246, 249)},
            {"text": "B", "bbox": [250, 120, 420, 170], "fg": (232, 185, 86)},
            {"text": "Clipped", "bbox": [-10, 100, 100, 140], "fg": (244, 246, 249)},
        ]
        clips = check_text_clipping(boxes, 1280, 720)
        self.assertTrue(any(c["issue"] == "clipped_outside_frame" for c in clips))
        overlaps = check_text_collisions(boxes)
        self.assertGreaterEqual(len(overlaps), 1)
        self.assertGreater(contrast_ratio((244, 246, 249), (12, 15, 21)), 12.0)
        self.assertLess(contrast_ratio((30, 30, 30), (12, 15, 21)), 2.0)

    def test_09_and_10_continuity_and_motif_preservation(self) -> None:
        actions = [
            {"beat_id": "b1", "action_type": "contextual_parallax_examine", "motion_type": "depth_parallax", "params": {"subject": "Artifact"}},
            {"beat_id": "b2", "action_type": "contextual_parallax_examine", "motion_type": "depth_parallax", "params": {"subject": "Artifact"}},
            {"beat_id": "b3", "action_type": "mechanical_cutaway_motion", "motion_type": "gear_mesh_rotation", "params": {"subject": "Drive"}},
        ]
        beats = [
            {"beat_id": "b1", "metadata": {"asset_id": "img_1", "is_recurring_motif": True, "narrative_justification": "opening motif"}},
            {"beat_id": "b2", "metadata": {"asset_id": "img_1", "is_recurring_motif": True, "narrative_justification": "closing callback"}},
            {"beat_id": "b3", "metadata": {"asset_id": "img_2"}},
        ]
        cont = plan_shot_continuity(actions, beats=beats)
        # Motion diversified without rotating asset
        self.assertNotEqual(cont[0]["motion_type"], cont[1]["motion_type"])
        self.assertTrue(cont[1]["motion_adjusted"])
        self.assertEqual(cont[1]["asset_id"], "img_1")
        self.assertFalse(cont[1]["asset_reuse_warning"])
        self.assertTrue(cont[1]["motif_justified"])

    def test_11_cpu_frame_rendering_via_unified_editorial_shot(self) -> None:
        action = {
            "action_type": "data_counter_scale",
            "reconstruction_disclosure": "VERIFIED EVIDENCE",
            "params": {
                "quantity": {"value": 300, "unit": "km"},
                "scale_items": [
                    {"label": "Baseline", "value": 100, "unit": "km"},
                    {"label": "Measured", "value": 300, "unit": "km"},
                ],
            },
        }
        spec = {"title": "Distance Comparison", "eyebrow": "TELEMETRY", "visual_action": action}
        frames = [
            render_editorial_shot(
                treatment="annotated_evidence",
                motion_profile="scale_transition",
                spec=spec,
                color_system={"mood_60": "#0C1018", "subject_30": "#E8EDF2", "hook_10": "#E8B956"},
                progress=i / 11.0,
                width=640,
                height=360,
            )
            for i in range(12)
        ]
        metrics = compute_frame_motion_metrics(frames)
        self.assertTrue(metrics["measured"])
        self.assertLessEqual(metrics["static_frame_ratio"], 0.20)

        _, meta = render_semantic_action_frame(
            visual_action=action,
            spec=spec,
            color_system={"mood_60": "#0C1018", "subject_30": "#E8EDF2", "hook_10": "#E8B956"},
            progress=0.8,
            width=640,
            height=360,
            return_metadata=True,
        )
        self.assertTrue(len(meta["text_boxes"]) >= 2)

    def test_12_qa_returns_hold_on_missing_measurements(self) -> None:
        report = evaluate_semantic_visual_qa()
        self.assertEqual(report["overall_status"], "HOLD")
        self.assertEqual(report["summary"]["pass"], 0)
        self.assertEqual(report["summary"]["hold"], report["summary"]["total"])


if __name__ == "__main__":
    unittest.main()
