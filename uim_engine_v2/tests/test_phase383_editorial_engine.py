"""Phase 3.8.3 unit & regression tests for Editorial Intelligence & Anti-Slideshow QA."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from uim_engine_v2.editing.universal_renderers import _apply_vignette_rgba, render_editorial_shot
from uim_engine_v2.visual_intelligence.editorial_engine import (
    EDITORIAL_STRATEGIES,
    EDITORIAL_TREATMENTS,
    AssetReuseLedger,
    EditorialShot,
    build_chapter_shot_manifest,
    evaluate_anti_slideshow_qa,
    resolve_editorial_strategy,
)


def _mean_abs_diff(a: Image.Image, b: Image.Image) -> float:
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    hist = diff.histogram()
    total = 0.0
    count = a.width * a.height * 3
    for ch in range(3):
        sl = hist[ch * 256 : (ch + 1) * 256]
        total += sum(val * cnt for val, cnt in enumerate(sl))
    return total / max(1, count)


class TestPhase383EditorialEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[2]
        self.plate_a = Image.new("RGB", (640, 480), (210, 210, 215))  # bright cleanroom proxy
        self.plate_b = Image.new("RGB", (640, 480), (35, 70, 120))
        self.plate_c = Image.new("RGB", (640, 480), (160, 110, 50))
        self.colors = {"mood_60": "#0C1018", "subject_30": "#E8EDF2", "hook_10": "#38BDF8"}

    def test_all_eight_editorial_strategies_exist(self) -> None:
        self.assertEqual(len(EDITORIAL_STRATEGIES), 8)
        for key in (
            "space_astronomy",
            "ancient_medieval_history",
            "modern_history",
            "science",
            "engineering_tech",
            "geography_env",
            "mystery_investigation",
            "biography",
        ):
            st = resolve_editorial_strategy(key)
            self.assertEqual(st["strategy_key"], key)
            self.assertGreaterEqual(len(st["preferred_treatments"]), 5)

    def test_smooth_vertical_gradient_scrim_has_no_flat_seam(self) -> None:
        bright = Image.new("RGB", (320, 180), (240, 240, 240))
        out = _apply_vignette_rgba(bright, strength=0.50).convert("RGB")
        # In Phase 3.8.2, y=0.78*h jumped suddenly from 240 to ~135 (diff > 50).
        # With smooth vertical gradient scrim, every row-to-row delta must stay small.
        max_step = 0
        for y in range(1, out.height):
            prev_l = out.getpixel((160, y - 1))[0]
            curr_l = out.getpixel((160, y))[0]
            max_step = max(max_step, abs(curr_l - prev_l))
        self.assertLessEqual(max_step, 8, f"Found harsh horizontal vignette seam (step={max_step})")

    def test_all_12_treatments_render_valid_rgb_frames(self) -> None:
        self.assertEqual(len(EDITORIAL_TREATMENTS), 12)
        rendered: dict[str, Image.Image] = {}
        for tr in EDITORIAL_TREATMENTS:
            img = render_editorial_shot(
                treatment=tr,
                motion_profile="push_in",
                spec={"eyebrow": "VOYAGER", "title": "Golden Record", "subtitle": "1977", "source_badge": "JPL"},
                color_system=self.colors,
                progress=0.55,
                width=640,
                height=360,
                primary_plate=self.plate_a,
                secondary_plates=[self.plate_b, self.plate_c],
                caption="Test caption line",
            )
            self.assertEqual(img.size, (640, 360))
            self.assertEqual(img.mode, "RGB")
            rendered[tr] = img

        # Distinct editorial treatments must produce genuinely different compositions
        mad_split_vs_full = _mean_abs_diff(rendered["split_screen_compare"], rendered["full_frame_archival"])
        mad_multi_vs_full = _mean_abs_diff(rendered["multi_image_evidence"], rendered["full_frame_archival"])
        mad_map_vs_doc = _mean_abs_diff(rendered["map_route_overlay"], rendered["document_examination"])
        self.assertGreater(mad_split_vs_full, 15.0)
        self.assertGreater(mad_multi_vs_full, 15.0)
        self.assertGreater(mad_map_vs_doc, 15.0)

    def test_voyager_episode_manifest_passes_automated_anti_slideshow_checks(self) -> None:
        spec_path = self.root / "episodes" / "voyager_golden_record_5min.json"
        prov_path = self.root / "assets" / "voyager_verified" / "asset_provenance.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        prov_data = json.loads(prov_path.read_text(encoding="utf-8"))
        prov_by_file = {a["file"]: a for a in prov_data["assets"]}

        ledger = AssetReuseLedger()
        all_shots: list[EditorialShot] = []
        prev_asset: str | None = None
        for ch in spec["chapters"]:
            shots = build_chapter_shot_manifest(
                chapter_id=ch["chapter_id"],
                chapter_spec=ch,
                category=spec["category"],
                duration_sec=float(ch["target_duration_sec"]),
                provenance_by_file=prov_by_file,
                ledger=ledger,
                previous_asset=prev_asset,
            )
            all_shots.extend(shots)
            prev_asset = shots[-1].primary_asset

        qa = evaluate_anti_slideshow_qa(
            episode_id=spec["episode_id"],
            shots=all_shots,
            is_live_production_render=False,
        )
        # Automated gates must PASS; unrendered/uninspected gates must be HOLD (never auto-PASS!)
        self.assertEqual(qa["fail_count"], 0, f"Unexpected fails: {[g for g in qa['gates'] if g['status'] == 'FAIL']}")
        self.assertGreaterEqual(qa["hold_count"], 3)
        self.assertEqual(qa["overall_status"], "HOLD")
        self.assertGreaterEqual(len(qa["unique_treatments"]), 8)

    def test_anti_slideshow_qa_fails_on_repetitive_slideshow(self) -> None:
        bad_shots = [
            EditorialShot(
                shot_id=f"s{i}",
                chapter_id="c1",
                beat_index=i,
                start_sec=float(i * 10),
                end_sec=float((i + 1) * 10),
                duration_sec=10.0,
                narration_excerpt="Same static zoom slide.",
                visual_intent="evidence",
                treatment="full_frame_archival",
                motion_profile="push_in",
                transition="",
                primary_asset="same.jpg",
                provenance_verified=False,
                disclosure="",
                composition_key="full_frame_archival|same.jpg|push_in",
                is_static=True,
            )
            for i in range(5)
        ]
        qa = evaluate_anti_slideshow_qa(episode_id="bad_slideshow", shots=bad_shots, is_live_production_render=True)
        self.assertEqual(qa["overall_status"], "FAIL")
        self.assertGreaterEqual(qa["fail_count"], 8)


if __name__ == "__main__":
    unittest.main()
