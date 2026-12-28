"""Phase 3.6.2 pixel-level proof tests that blueprint fields alter actual rendered frames."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
import unittest

from uim_engine_v2.editing import episode_pipeline
from uim_engine_v2.visual_intelligence.world_blueprint import (
    compute_camera_transform,
    compute_kinetic_text_state,
    parse_hex_rgb,
    render_blueprint_styled_frame,
)


def _make_test_plate(size: tuple[int, int] = (640, 360)) -> Image.Image:
    w, h = size
    img = Image.new("RGB", (w, h), (28, 36, 52))
    d = ImageDraw.Draw(img)
    for x in range(0, w, 40):
        d.line((x, 0, x, h), fill=(52, 68, 92), width=2)
    for y in range(0, h, 40):
        d.line((0, y, w, y), fill=(44, 58, 80), width=2)
    d.rectangle([120, 70, 300, 230], fill=(180, 140, 70))
    d.ellipse([360, 110, 560, 290], fill=(90, 165, 210))
    return img


def _mad(a: Image.Image, b: Image.Image) -> float:
    aa = np.asarray(a, dtype=np.float32)
    bb = np.asarray(b, dtype=np.float32)
    return float(np.mean(np.abs(aa - bb)))


class TestPhase362BlueprintToFramePixels(unittest.TestCase):
    def test_episode_pipeline_consumes_blueprint_in_draw_loop(self) -> None:
        src = open(episode_pipeline.__file__, encoding="utf-8").read()
        self.assertIn("bp_scenes_by_id", src)
        self.assertIn("compute_camera_transform", src)
        self.assertIn("compute_kinetic_text_state", src)
        self.assertIn("parse_hex_rgb", src)
        self.assertIn("bp_hook_rgb", src)

    def test_color_system_changes_rendered_pixels(self) -> None:
        plate = _make_test_plate()
        s_red = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#E1251B"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "kinetic_mask_rise"}}
        s_gold = {"color_system": {"mood_60": "#1A120B", "subject_30": "#FFD400", "hook_10": "#00B140"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "kinetic_mask_rise"}}
        f1 = render_blueprint_styled_frame(plate, scene_spec=s_red, frac=0.5, local_time_sec=0.7, label_text="CONSTANTINOPLE 1453")
        f2 = render_blueprint_styled_frame(plate, scene_spec=s_gold, frac=0.5, local_time_sec=0.7, label_text="CONSTANTINOPLE 1453")
        diff = _mad(f1, f2)
        self.assertGreater(diff, 1.0, f"Expected real pixel change from color_system, got MAD={diff}")

    def test_camera_move_changes_rendered_pixels(self) -> None:
        plate = _make_test_plate()
        s_push = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#FFD400"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "kinetic_mask_rise"}}
        s_pan = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#FFD400"}, "style_bundle": {"camera_move": "pan_across_corridor", "text_animation": "kinetic_mask_rise"}}
        f1 = render_blueprint_styled_frame(plate, scene_spec=s_push, frac=0.8, local_time_sec=0.8, label_text="BOSPHORUS STRAIT")
        f2 = render_blueprint_styled_frame(plate, scene_spec=s_pan, frac=0.8, local_time_sec=0.8, label_text="BOSPHORUS STRAIT")
        diff = _mad(f1, f2)
        self.assertGreater(diff, 3.0, f"Expected real pixel change from camera_move, got MAD={diff}")

    def test_text_animation_changes_rendered_pixels_and_motion_over_time(self) -> None:
        plate = _make_test_plate()
        s_rise = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#FFD400"}, "style_bundle": {"camera_move": "micro_zoom_hold", "text_animation": "kinetic_mask_rise"}}
        s_slide = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#FFD400"}, "style_bundle": {"camera_move": "micro_zoom_hold", "text_animation": "edge_slide_snap"}}
        f_rise = render_blueprint_styled_frame(plate, scene_spec=s_rise, frac=0.1, local_time_sec=0.25, label_text="SIEGE DAY 01")
        f_slide = render_blueprint_styled_frame(plate, scene_spec=s_slide, frac=0.1, local_time_sec=0.25, label_text="SIEGE DAY 01")
        self.assertGreater(_mad(f_rise, f_slide), 0.3)

    def test_missing_or_invalid_blueprint_falls_back_gracefully(self) -> None:
        plate = _make_test_plate()
        f_none = render_blueprint_styled_frame(plate, scene_spec=None, frac=0.3, local_time_sec=0.5, label_text="FALLBACK")
        f_bad = render_blueprint_styled_frame(
            plate,
            scene_spec={"color_system": {"hook_10": "not-a-hex"}, "style_bundle": {"camera_move": "unknown_move"}},
            frac=0.3,
            local_time_sec=0.5,
            label_text="FALLBACK",
        )
        self.assertEqual(f_none.size, (640, 360))
        self.assertEqual(f_bad.size, (640, 360))
        self.assertEqual(parse_hex_rgb("invalid", (1, 2, 3)), (1, 2, 3))
        z, fx, fy = compute_camera_transform("unknown_move", 0.5)
        self.assertGreater(z, 1.0)
        self.assertTrue(0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0)
        a, ox, oy, bp = compute_kinetic_text_state("unknown_anim", 0.5)
        self.assertTrue(0.0 <= a <= 1.0 and 0.0 <= bp <= 1.0)


if __name__ == "__main__":
    unittest.main()
