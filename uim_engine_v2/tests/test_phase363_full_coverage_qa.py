"""Phase 3.6.3 full renderer coverage, region-specific pixel QA & continuity tests."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
import unittest

from uim_engine_v2.editing import episode_pipeline
from uim_engine_v2.visual_intelligence.world_blueprint import (
    CAMERA_MOVES,
    TEXT_ANIMATIONS,
    compute_camera_transform,
    compute_kinetic_text_state,
    parse_hex_rgb,
    render_blueprint_styled_frame,
)


def _make_plate(size: tuple[int, int] = (640, 360)) -> Image.Image:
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


def _roi_mad(a: Image.Image, b: Image.Image, box: tuple[int, int, int, int]) -> float:
    aa = np.asarray(a.crop(box), dtype=np.float32)
    bb = np.asarray(b.crop(box), dtype=np.float32)
    return float(np.mean(np.abs(aa - bb)))


def _wcag_contrast_ratio(rgb1: tuple[int, int, int], rgb2: tuple[int, int, int]) -> float:
    def _lum(rgb: tuple[int, int, int]) -> float:
        vals = []
        for c in rgb:
            s = c / 255.0
            vals.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = _lum(rgb1), _lum(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class TestPhase363FullRendererCoverageAndQA(unittest.TestCase):
    def test_all_episode_pipeline_branches_consume_blueprint_fields(self) -> None:
        src = open(episode_pipeline.__file__, encoding="utf-8").read()
        self.assertIn("bp_mood_rgb", src)
        # Ensure kinetic_thesis, fleet geographic_theater, and archival/else all read blueprint state
        for marker in (
            'base = Image.new("RGB", (W, H), bp_mood_rgb)',
            "zoom_f, fx_f, fy_f = bp_zoom, bp_fx, bp_fy",
            '"POST-1453 GLOBAL TRADE SHIFT", fill=(*bp_hook_rgb',
            '"53-DAY SIEGE THESIS", fill=(*bp_hook_rgb',
        ):
            self.assertIn(marker, src, f"Missing blueprint wiring marker: {marker}")

    def test_region_specific_pixel_diff_thresholds(self) -> None:
        plate = _make_plate()
        s_base = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#E1251B"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "kinetic_mask_rise"}}
        s_col = {"color_system": {"mood_60": "#1A120B", "subject_30": "#FFD400", "hook_10": "#00B140"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "kinetic_mask_rise"}}
        s_cam = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#E1251B"}, "style_bundle": {"camera_move": "pan_across_corridor", "text_animation": "kinetic_mask_rise"}}
        s_txt = {"color_system": {"mood_60": "#0D0D0D", "subject_30": "#E2E2E2", "hook_10": "#E1251B"}, "style_bundle": {"camera_move": "slow_dolly_push", "text_animation": "edge_slide_snap"}}

        f0 = render_blueprint_styled_frame(plate, scene_spec=s_base, frac=0.75, local_time_sec=0.25, label_text="CONSTANTINOPLE 1453")
        fc = render_blueprint_styled_frame(plate, scene_spec=s_col, frac=0.75, local_time_sec=0.25, label_text="CONSTANTINOPLE 1453")
        fm = render_blueprint_styled_frame(plate, scene_spec=s_cam, frac=0.75, local_time_sec=0.25, label_text="CONSTANTINOPLE 1453")
        ft = render_blueprint_styled_frame(plate, scene_spec=s_txt, frac=0.75, local_time_sec=0.25, label_text="CONSTANTINOPLE 1453")

        # Title/accent ROI sees strong color & text animation change
        title_roi = (20, 235, 520, 355)
        bg_roi = (300, 120, 620, 340)
        self.assertGreater(_roi_mad(f0, fc, title_roi), 5.0)
        self.assertGreater(_roi_mad(f0, ft, title_roi), 4.0)
        # Camera move strongly affects background plate ROI
        self.assertGreater(_roi_mad(f0, fm, bg_roi), 8.0)

    def test_camera_continuity_and_no_abrupt_jump(self) -> None:
        for mv in CAMERA_MOVES:
            prev = compute_camera_transform(mv, 0.0)
            for step in range(1, 21):
                cur = compute_camera_transform(mv, step / 20.0)
                self.assertLess(abs(cur[0] - prev[0]), 0.05, f"Zoom jump in {mv}")
                self.assertLess(abs(cur[1] - prev[1]), 0.05, f"Pan-X jump in {mv}")
                self.assertLess(abs(cur[2] - prev[2]), 0.05, f"Pan-Y jump in {mv}")
                prev = cur

    def test_wcag_contrast_and_text_animation_monotonic_reveal(self) -> None:
        mood = parse_hex_rgb("#0D0D0D")
        subj = parse_hex_rgb("#E2E2E2")
        self.assertGreaterEqual(_wcag_contrast_ratio(subj, mood), 7.0)  # AAA contrast
        for anim in TEXT_ANIMATIONS:
            a0, _, _, b0 = compute_kinetic_text_state(anim, 0.0)
            a1, _, _, b1 = compute_kinetic_text_state(anim, 0.9)
            self.assertGreaterEqual(a1, a0, f"Flicker regression in {anim}")
            self.assertGreaterEqual(b1, b0, f"Bar flicker regression in {anim}")
            self.assertGreaterEqual(a1, 0.95)


if __name__ == "__main__":
    unittest.main()
