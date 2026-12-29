"""Phase 3.11 deterministic offline tests for the Cinematic Visual Production Engine."""

from __future__ import annotations

import unittest
import numpy as np
from PIL import Image

from uim_engine_v2.cinematic.camera import CinematicCamera, apply_depth_of_field, build_camera_rays
from uim_engine_v2.cinematic.compositor import aces_tonemap, composite_cinematic_frame
from uim_engine_v2.cinematic.lighting import LIGHT_RIGS, shade_pbr_inspired
from uim_engine_v2.cinematic.materials import fbm_noise_2d, get_material, perturb_normals_from_height
from uim_engine_v2.cinematic.renderer_3d import (
    render_engineering_gear_3d,
    render_hybrid_cinematic_scene,
    render_science_wave_field_3d,
    render_space_planet_3d,
)
from uim_engine_v2.cinematic.style_director import select_cinematic_style


class TestPhase311CinematicEngine(unittest.TestCase):
    def test_distinct_category_styles(self) -> None:
        cats = ["history", "space", "engineering", "science", "mystery"]
        profiles = [select_cinematic_style(c) for c in cats]
        self.assertEqual(len({p.environment_id for p in profiles}), 5)
        self.assertEqual(len({p.light_rig_id for p in profiles}), 5)
        self.assertEqual(len({p.color_grade_id for p in profiles}), 5)

    def test_materials_noise_and_normal_perturbation(self) -> None:
        noise = fbm_noise_2d(64, 64, seed=3)
        self.assertEqual(noise.shape, (64, 64))
        self.assertGreaterEqual(float(noise.min()), 0.0)
        self.assertLessEqual(float(noise.max()), 1.0)
        normals = np.zeros((64, 64, 3), dtype=np.float32)
        normals[..., 2] = 1.0
        bumped = perturb_normals_from_height(normals, noise, strength=0.3)
        norms = np.linalg.norm(bumped, axis=-1)
        self.assertTrue(np.allclose(norms, 1.0, atol=1e-3))

    def test_camera_rays_and_dof(self) -> None:
        cam = CinematicCamera(position=(0.0, 0.0, 3.0), target=(0.0, 0.0, 0.0), fov_deg=40.0)
        pos, dirs = build_camera_rays(64, 36, cam)
        self.assertEqual(pos.shape, (3,))
        self.assertEqual(dirs.shape, (36, 64, 3))
        img = np.ones((36, 64, 3), dtype=np.float32) * 0.5
        depth = np.linspace(1.0, 8.0, 64, dtype=np.float32)[None, :].repeat(36, axis=0)
        out = apply_depth_of_field(img, depth, focus_dist=3.0, blur_strength=0.5)
        self.assertEqual(out.shape, img.shape)

    def test_lighting_and_aces_compositor(self) -> None:
        n = np.zeros((32, 32, 3), dtype=np.float32)
        n[..., 2] = 1.0
        v = n.copy()
        alb = np.full((32, 32, 3), 0.5, dtype=np.float32)
        lin = shade_pbr_inspired(n, v, alb, get_material("anodized_brass"), LIGHT_RIGS["engineering_studio_rim"])
        self.assertTrue(np.all(np.isfinite(lin)))
        mapped = aces_tonemap(lin)
        self.assertGreaterEqual(float(mapped.min()), 0.0)
        self.assertLessEqual(float(mapped.max()), 1.0)
        pil_im = composite_cinematic_frame(lin, grade_id="engineering_cool_titanium")
        self.assertEqual(pil_im.size, (32, 32))

    def test_all_cpu_3d_and_hybrid_renderers(self) -> None:
        s_im = render_space_planet_3d(width=320, height=180, progress=0.2)
        e_im = render_engineering_gear_3d(width=320, height=180, progress=0.2)
        w_im = render_science_wave_field_3d(width=320, height=180, progress=0.2)
        plate = Image.new("RGB", (320, 180), (90, 72, 54))
        h_im = render_hybrid_cinematic_scene(
            plate, category_label="History", disclosure="RECONSTRUCTION", width=320, height=180
        )
        for im in (s_im, e_im, w_im, h_im):
            self.assertEqual(im.size, (320, 180))
            self.assertGreater(float(np.std(np.asarray(im))), 1.0)


if __name__ == "__main__":
    unittest.main()
