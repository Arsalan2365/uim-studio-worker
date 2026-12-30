"""Phase 3.11 CPU Physically-Inspired 3D Software Renderer & Hybrid Compositor.

Zero GPU, zero Blender/OSMesa dependency, zero paid APIs.
Uses vectorized NumPy + SciPy + OpenCV for:
  - True ray-sphere orbital planet with procedural continents, clouds, terminator & limb glow
  - True 3D extruded metallic gear assembly with beveled face normals, cast floor shadows & DoF
  - True 3D dual-source optical wave-interference surface with Fresnel specular & caustics
  - Hybrid archival / AI-reconstruction plate compositing with volumetric light shafts & ACES grade
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .camera import CinematicCamera, apply_depth_of_field, build_camera_rays
from .compositor import composite_cinematic_frame
from .lighting import LIGHT_RIGS, _shade_flat, apply_volumetric_shafts, shade_pbr_inspired
from .materials import (
    Material,
    fbm_noise_2d,
    generate_brushed_metal_map,
    get_material,
    perturb_normals_from_height,
)


def _overlay_disclosure(img: Image.Image, disclosure: str, category_label: str) -> Image.Image:
    out = img.convert("RGBA")
    d = ImageDraw.Draw(out)
    w, h = out.size
    font_sm = ImageFont.load_default()
    for fp in (
        "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ):
        try:
            font_sm = ImageFont.truetype(fp, max(12, int(h * 0.019)))
            break
        except OSError:
            continue

    cat_txt = category_label.upper()
    d.rounded_rectangle([32, 26, 32 + len(cat_txt) * 10 + 28, 56], radius=4, fill=(8, 10, 14, 185))
    d.text((46, 33), cat_txt, fill=(238, 210, 142, 240), font=font_sm)

    bb = d.textbbox((0, 0), disclosure, font=font_sm)
    tw = bb[2] - bb[0]
    # Place disclosure pill in top-right (strictly clear of bottom 18% subtitle safe zone)
    x1 = w - 32
    x0 = max(32, x1 - tw - 26)
    d.rounded_rectangle([x0, 26, x1, 56], radius=4, fill=(8, 10, 14, 185))
    d.text((x0 + 13, 33), disclosure, fill=(224, 228, 234, 225), font=font_sm)
    return out.convert("RGB")


def render_space_planet_3d(
    width: int = 1280,
    height: int = 720,
    progress: float = 0.35,
    seed: int = 17,
) -> Image.Image:
    """Pure CPU ray-sphere orbital planet with terminator shading, clouds, limb scatter & starfield."""
    rig = LIGHT_RIGS["space_solar_terminator"]
    cam = CinematicCamera(
        position=(-0.35 + 0.28 * progress, 0.22, 3.6 - 0.35 * progress),
        target=(0.18, -0.04, 0.0),
        fov_deg=34.0,
        focus_distance=3.4,
    )
    cam_pos, ray_dirs = build_camera_rays(width, height, cam)

    # Background deep cosmos + multi-magnitude starfield
    rng = np.random.default_rng(seed)
    hdr = np.zeros((height, width, 3), dtype=np.float32)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    neb = fbm_noise_2d(height, width, seed=seed + 3, octaves=4, base_scale=4.0)
    hdr += np.stack([neb * 0.014, neb * 0.024, neb * 0.055], axis=-1)

    n_stars = 650
    sy = rng.integers(0, height, n_stars)
    sx = rng.integers(0, width, n_stars)
    sb = np.power(rng.random(n_stars), 3.0) * 2.2 + 0.12
    tint = rng.choice([0, 1, 2], size=n_stars, p=[0.25, 0.55, 0.20])
    for i in range(n_stars):
        col = (1.0, 0.88, 0.72) if tint[i] == 0 else ((0.95, 0.97, 1.0) if tint[i] == 1 else (0.72, 0.85, 1.0))
        hdr[sy[i], sx[i]] += np.array(col, dtype=np.float32) * sb[i]

    # Ray-sphere intersection
    radius = np.float32(1.12)
    oc = cam_pos[None, None, :]
    b = np.sum(oc * ray_dirs, axis=-1)
    c = np.sum(oc * oc, axis=-1) - radius * radius
    disc = b * b - c
    hit = disc > 0.0

    t_hit = np.where(hit, -b - np.sqrt(np.maximum(disc, 0.0)), 999.0)
    hit_pos = cam_pos[None, None, :] + ray_dirs * t_hit[..., None]
    normals = hit_pos / np.maximum(radius, 1e-6)
    view_dir = -ray_dirs

    # Procedural continents & cloud bands mapped spherically
    u_tex = np.arctan2(normals[..., 2], normals[..., 0]) / (2.0 * np.pi) + 0.5 + progress * 0.08
    v_tex = np.arcsin(np.clip(normals[..., 1], -1.0, 1.0)) / np.pi + 0.5
    land_noise = fbm_noise_2d(height, width, seed=seed + 11, octaves=5, base_scale=6.0)
    cloud_noise = fbm_noise_2d(height, width, seed=seed + 29, octaves=5, base_scale=8.0)

    # Sample smoothly using spherical-warped coordinates
    su = ((u_tex * (width - 1)) % width).astype(np.float32)
    sv = np.clip(v_tex * (height - 1), 0, height - 1).astype(np.float32)
    land = cv2.remap(land_noise, su, sv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    clouds = cv2.remap(cloud_noise, ((su + 40.0) % width).astype(np.float32), sv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

    is_land = np.clip((land - 0.51) / 0.09, 0.0, 1.0)[..., None]
    ocean_col = np.array([0.04, 0.16, 0.36], dtype=np.float32)
    land_col = np.array([0.24, 0.34, 0.22], dtype=np.float32) * (0.7 + 0.6 * land[..., None])
    desert_mask = np.clip(1.0 - np.abs(v_tex - 0.5) * 4.2, 0.0, 1.0)[..., None] * is_land
    land_col = land_col * (1.0 - 0.45 * desert_mask) + np.array([0.52, 0.42, 0.28], dtype=np.float32) * (0.45 * desert_mask)

    albedo = ocean_col * (1.0 - is_land) + land_col * is_land
    cloud_mask = np.clip((clouds - 0.54) / 0.20, 0.0, 1.0)[..., None] * 0.72
    albedo = albedo * (1.0 - cloud_mask) + np.array([0.92, 0.94, 0.98], dtype=np.float32) * cloud_mask

    # Bump normal perturbation on landmasses
    bumped = perturb_normals_from_height(normals, land * is_land[..., 0], strength=0.14)
    mat = get_material("planet_terran")
    rough = np.where(is_land[..., 0] > 0.5, 0.86, 0.24).astype(np.float32)

    shaded = shade_pbr_inspired(bumped, view_dir, albedo, mat, rig, roughness_map=rough)

    # Night-side faint city lights on land
    key_l = np.array(rig.key.direction, dtype=np.float32)
    key_l /= np.linalg.norm(key_l)
    ndotl = np.sum(normals * key_l, axis=-1)
    night = np.clip((-ndotl - 0.05) / 0.30, 0.0, 1.0)
    city = (land > 0.56) & (clouds < 0.60)
    city_glow = np.power(fbm_noise_2d(height, width, seed=seed + 55, octaves=3, base_scale=42.0), 6.0)
    shaded += (night * city * city_glow * 2.2)[..., None] * np.array([1.0, 0.78, 0.44], dtype=np.float32)

    # Atmospheric Rayleigh limb scattering
    ndotv = np.clip(np.sum(normals * view_dir, axis=-1), 0.0, 1.0)
    rim = np.power(1.0 - ndotv, 3.6) * np.clip(ndotl + 0.35, 0.0, 1.0)
    shaded += rim[..., None] * np.array([0.28, 0.64, 1.25], dtype=np.float32) * 1.4

    # Outer atmospheric halo outside sphere
    closest = np.sqrt(np.maximum(0.0, np.sum(oc * oc, axis=-1) - b * b))
    halo_d = np.clip((closest - radius) / 0.19, 0.0, 1.0)
    halo = np.exp(-halo_d * 4.2) * (~hit) * np.clip(np.sum(ray_dirs * key_l, axis=-1) + 0.55, 0.15, 1.0)
    hdr += halo[..., None] * np.array([0.22, 0.52, 1.15], dtype=np.float32) * 0.75

    hdr = np.where(hit[..., None], shaded, hdr)
    img = composite_cinematic_frame(hdr, grade_id="space_deep_cobalt", bloom_strength=0.34, grain_strength=0.010, seed=seed)
    return _overlay_disclosure(img, "ORBITAL VISUALIZATION · PHYSICAL TERMINATOR SHADING", "Space · 3D Ray-Shaded")


def _gear_heightfield(
    xx: np.ndarray,
    yy: np.ndarray,
    cx: float,
    cy: float,
    outer_r: float,
    teeth: int,
    angle: float,
    thickness: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Signed 2.5D extruded spur-gear heightfield with beveled rim & spokes."""
    dx = xx - cx
    dy = yy - cy
    r = np.sqrt(dx * dx + dy * dy)
    theta = np.arctan2(dy, dx) - angle
    tooth_wave = np.clip(np.cos(theta * teeth) * 2.2, -1.0, 1.0)
    gear_r = outer_r * 0.90 + (outer_r * 0.10) * tooth_wave

    inside = r <= gear_r
    inner_hub = r <= outer_r * 0.30
    bore = r <= outer_r * 0.11

    # Spokes cutout ring
    spoke_ring = (r > outer_r * 0.30) & (r < outer_r * 0.72)
    spoke_bars = np.abs(np.sin(theta * 3.0)) < 0.24
    solid = inside & (~bore) & (~spoke_ring | spoke_bars | inner_hub)

    # Smooth bevel falloff near edge for real 3D specular rim catching
    dist_edge = np.clip((gear_r - r) / max(0.01, outer_r * 0.08), 0.0, 1.0)
    bevel = np.sqrt(dist_edge)
    h = np.where(solid, thickness * (0.45 + 0.55 * bevel), 0.0).astype(np.float32)
    # Raised central boss
    boss = inner_hub & (~bore)
    h = np.where(boss, h + thickness * 0.26, h)
    return h, solid


_GEAR_STATIC_CACHE: dict[tuple[int, int, int], dict] = {}


def render_engineering_gear_3d(
    width: int = 1280,
    height: int = 720,
    progress: float = 0.35,
    seed: int = 23,
) -> Image.Image:
    """Pure CPU 3D extruded machined metallic gear assembly with cast shadows, AO & DoF.

    Caches static per-(width, height, seed) geometry/material fields and shades
    each material mask strictly once (1.0x pixel shading instead of 3.0x).
    """
    rig = LIGHT_RIGS["engineering_studio_rim"]
    brass_mat = get_material("anodized_brass")
    titan_mat = get_material("machined_titanium")
    steel_mat = get_material("dark_steel")

    cache_key = (width, height, seed)
    sc = _GEAR_STATIC_CACHE.get(cache_key)
    if sc is None:
        aspect = width / max(1.0, float(height))
        u = np.linspace(-aspect, aspect, width, dtype=np.float32)
        v = np.linspace(1.0, -1.0, height, dtype=np.float32)
        xx, yy = np.meshgrid(u, v)
        yy_t = (yy * np.float32(1.18) + np.float32(0.05)).astype(np.float32)

        view_dir = np.stack([-xx * np.float32(0.25), -yy * np.float32(0.25), np.ones_like(xx)], axis=-1).astype(np.float32)
        view_dir /= np.maximum(np.linalg.norm(view_dir, axis=-1, keepdims=True), np.float32(1e-6))

        brushed = generate_brushed_metal_map(height, width, seed=seed).astype(np.float32)
        scratches = fbm_noise_2d(height, width, seed=seed + 5, octaves=4, base_scale=14.0).astype(np.float32)
        bump = (brushed * np.float32(0.6) + scratches * np.float32(0.4)).astype(np.float32)

        floor_n = np.zeros((height, width, 3), dtype=np.float32)
        floor_n[..., 2] = 1.0
        floor_n = perturb_normals_from_height(floor_n, scratches, strength=0.03).astype(np.float32)
        floor_alb = (np.array([0.055, 0.068, 0.088], dtype=np.float32) * (np.float32(0.8) + np.float32(0.35) * scratches[..., None])).astype(np.float32)

        sc = {
            "xx": xx,
            "yy_t": yy_t,
            "view_dir": view_dir,
            "brushed": brushed,
            "scratches": scratches,
            "bump": bump,
            "floor_n": floor_n,
            "floor_alb": floor_alb,
            "brass_alb": (np.array(brass_mat.albedo, dtype=np.float32) * (np.float32(0.85) + np.float32(0.30) * brushed[..., None])).astype(np.float32),
            "titan_alb": (np.array(titan_mat.albedo, dtype=np.float32) * (np.float32(0.88) + np.float32(0.24) * brushed[..., None])).astype(np.float32),
            "steel_alb": (np.array([0.46, 0.50, 0.56], dtype=np.float32) * (np.float32(0.84) + np.float32(0.28) * scratches[..., None])).astype(np.float32),
            "abs_xx_dof": (np.abs(xx) * np.float32(0.45)).astype(np.float32),
        }
        if len(_GEAR_STATIC_CACHE) >= 8:
            _GEAR_STATIC_CACHE.clear()
        _GEAR_STATIC_CACHE[cache_key] = sc

    xx = sc["xx"]
    yy_t = sc["yy_t"]
    view_dir = sc["view_dir"]

    ang1 = progress * 1.4
    ang2 = -ang1 * (32.0 / 16.0) + math.pi / 16.0
    ang3 = ang1 * (32.0 / 24.0)

    h1, m1 = _gear_heightfield(xx, yy_t, -0.64, 0.02, 0.62, 32, ang1, 0.16)
    h2, m2 = _gear_heightfield(xx, yy_t, 0.12, 0.02, 0.31, 16, ang2, 0.20)
    h3, m3 = _gear_heightfield(xx, yy_t, 0.78, 0.02, 0.48, 24, ang3, 0.14)

    total_h = np.maximum(np.maximum(h1, h2), h3)
    is_gear = total_h > 0.001

    gy, gx = np.gradient(total_h * np.float32(520.0))
    normals = np.stack([-gx, gy, np.ones_like(gx)], axis=-1).astype(np.float32)
    normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), np.float32(1e-6))
    normals = perturb_normals_from_height(normals, sc["bump"], strength=0.05)

    is_brass = (h1 >= h2) & (h1 >= h3) & m1 & is_gear
    is_titan = (h2 >= h1) & (h2 >= h3) & m2 & is_gear & (~is_brass)
    is_other_gear = is_gear & (~is_brass) & (~is_titan)
    is_floor = ~is_gear

    # Soft directional cast shadow onto anodized studio backplate (1/2 res blur for speed)
    sh_dx, sh_dy = -26, 22
    gear_alpha = is_gear.astype(np.float32)
    shifted = np.roll(np.roll(gear_alpha, sh_dy, axis=0), sh_dx, axis=1)
    if width >= 640 and height >= 360:
        hw, hh = width // 2, height // 2
        sh_s = cv2.GaussianBlur(cv2.resize(shifted, (hw, hh), interpolation=cv2.INTER_AREA), (25, 25), 0)
        ao_s = cv2.GaussianBlur(cv2.resize(gear_alpha, (hw, hh), interpolation=cv2.INTER_AREA), (11, 11), 0)
        shadow_floor = np.float32(1.0) - np.clip(cv2.resize(sh_s, (width, height), interpolation=cv2.INTER_LINEAR) * np.float32(0.85), np.float32(0.0), np.float32(0.85))
        ao = np.float32(1.0) - np.clip(cv2.resize(ao_s, (width, height), interpolation=cv2.INTER_LINEAR) * np.float32(0.65), np.float32(0.0), np.float32(0.65))
    else:
        shadow_floor = np.float32(1.0) - np.clip(cv2.GaussianBlur(shifted, (51, 51), 0) * np.float32(0.85), np.float32(0.0), np.float32(0.85))
        ao = np.float32(1.0) - np.clip(cv2.GaussianBlur(gear_alpha, (21, 21), 0) * np.float32(0.65), np.float32(0.0), np.float32(0.65))

    # Shade strictly active pixels per material (1.0x pixel shading cost, zero full-frame temp buffers)
    hdr = np.empty((height, width, 3), dtype=np.float32)
    if np.any(is_brass):
        hdr[is_brass] = _shade_flat(normals[is_brass], view_dir[is_brass], sc["brass_alb"][is_brass], brass_mat, rig, ao[is_brass], None, None)
    if np.any(is_titan):
        hdr[is_titan] = _shade_flat(normals[is_titan], view_dir[is_titan], sc["titan_alb"][is_titan], titan_mat, rig, ao[is_titan], None, None)
    if np.any(is_other_gear):
        hdr[is_other_gear] = _shade_flat(normals[is_other_gear], view_dir[is_other_gear], sc["steel_alb"][is_other_gear], titan_mat, rig, ao[is_other_gear], None, None)
    if np.any(is_floor):
        hdr[is_floor] = _shade_flat(sc["floor_n"][is_floor], view_dir[is_floor], sc["floor_alb"][is_floor], steel_mat, rig, None, shadow_floor[is_floor], None)

    hdr = apply_volumetric_shafts(hdr, origin_xy=(0.15, -0.10), color=(0.55, 0.82, 1.0), intensity=0.14, angle_deg=32.0)

    depth = np.where(is_gear, np.float32(3.0) - total_h * np.float32(2.2), np.float32(5.2)).astype(np.float32)
    depth += sc["abs_xx_dof"]
    hdr = apply_depth_of_field(hdr, depth, focus_dist=2.75, blur_strength=0.42, max_radius=9)

    img = composite_cinematic_frame(hdr, grade_id="engineering_cool_titanium", exposure=1.08, bloom_strength=0.22, grain_strength=0.014, seed=seed)
    return _overlay_disclosure(img, "3D MECHANICAL RECONSTRUCTION · PBR-INSPIRED SHADING", "Engineering · CPU 3D Extrusion")


def render_science_wave_field_3d(
    width: int = 1280,
    height: int = 720,
    progress: float = 0.35,
    seed: int = 31,
) -> Image.Image:
    """Pure CPU 3D dual-source optical interference wave surface with Fresnel highlights & caustics."""
    rig = LIGHT_RIGS["science_optical_lab"]
    u = np.linspace(-1.8, 1.8, width, dtype=np.float32)
    v = np.linspace(1.0, -1.0, height, dtype=np.float32)
    xx, yy = np.meshgrid(u, v)

    # Tilted horizon optical plane
    depth_plane = 2.6 + (yy + 1.0) * 1.6
    px = xx * (depth_plane / 2.2)
    pz = depth_plane

    phase = progress * 5.0
    d1 = np.sqrt((px + 0.85) ** 2 + (pz - 4.1) ** 2)
    d2 = np.sqrt((px - 0.85) ** 2 + (pz - 4.1) ** 2)
    w1 = np.sin(d1 * 7.8 - phase) / (1.0 + d1 * 0.55)
    w2 = np.sin(d2 * 7.8 - phase) / (1.0 + d2 * 0.55)
    field_h = (w1 + w2) * 0.16

    gy, gx = np.gradient(field_h * 42.0)
    normals = np.stack([-gx, np.ones_like(gx), gy], axis=-1).astype(np.float32)
    normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), 1e-6)
    view_dir = np.stack([-xx * 0.3, np.full_like(xx, 0.55), np.full_like(xx, -0.78)], axis=-1).astype(np.float32)
    view_dir /= np.maximum(np.linalg.norm(view_dir, axis=-1, keepdims=True), 1e-6)

    mat = get_material("optical_glass")
    crest = np.clip((w1 + w2) * 0.5 + 0.5, 0.0, 1.0)[..., None]
    albedo = np.array([0.04, 0.24, 0.38], dtype=np.float32) * (1.0 - crest) + np.array([0.24, 0.82, 0.94], dtype=np.float32) * crest
    shaded = shade_pbr_inspired(normals, view_dir, albedo, mat, rig)

    # Caustic ridge emissive glow
    caustic = np.power(np.clip(np.abs(w1 + w2) * 0.55, 0.0, 1.0), 4.0)[..., None]
    shaded += caustic * np.array([0.35, 0.95, 1.25], dtype=np.float32) * 1.1

    # Atmospheric horizon fade into dark optical lab
    horiz = np.clip((yy - 0.18) / 0.82, 0.0, 1.0)[..., None]
    lab_bg = np.array([0.02, 0.04, 0.07], dtype=np.float32)
    hdr = shaded * (1.0 - horiz * 0.88) + lab_bg * (horiz * 0.88)
    hdr = apply_volumetric_shafts(hdr, origin_xy=(0.50, 0.05), color=(0.45, 0.88, 1.0), intensity=0.16, angle_deg=90.0)
    hdr = apply_depth_of_field(hdr, depth_plane, focus_dist=4.1, blur_strength=0.45, max_radius=9)

    img = composite_cinematic_frame(hdr, grade_id="science_optical_lab", bloom_strength=0.34, grain_strength=0.012, seed=seed)
    return _overlay_disclosure(img, "PHYSICAL MODEL VISUALIZATION · WAVE INTERFERENCE FIELD", "Science · 3D Optical Field")


def render_hybrid_cinematic_scene(
    plate: Image.Image,
    *,
    category_label: str,
    disclosure: str,
    grade_id: str = "history_warm_museum",
    shaft_origin: tuple[float, float] = (0.20, -0.05),
    shaft_color: tuple[float, float, float] = (1.0, 0.84, 0.58),
    shaft_intensity: float = 0.14,
    bloom_strength: float = 0.24,
    grain_strength: float = 0.020,
    width: int = 1280,
    height: int = 720,
    seed: int = 41,
) -> Image.Image:
    """Composite a real archival or native AI reconstruction plate with linear HDR lighting & ACES grade."""
    fitted = plate.convert("RGB")
    iw, ih = fitted.size
    tar = width / max(1.0, float(height))
    sar = iw / max(1.0, float(ih))
    if sar > tar:
        nw = int(ih * tar)
        ox = (iw - nw) // 2
        fitted = fitted.crop((ox, 0, ox + nw, ih))
    else:
        nh = int(iw / tar)
        oy = (ih - nh) // 2
        fitted = fitted.crop((0, oy, iw, oy + nh))
    fitted = fitted.resize((width, height), Image.Resampling.LANCZOS)

    srgb = np.asarray(fitted, dtype=np.float32) / 255.0
    lin = np.power(np.clip(srgb, 0.0, 1.0), 2.2)
    if shaft_intensity > 0.0:
        lin = apply_volumetric_shafts(lin, origin_xy=shaft_origin, color=shaft_color, intensity=shaft_intensity)
    out = composite_cinematic_frame(
        lin,
        grade_id=grade_id,
        exposure=1.18,
        bloom_strength=bloom_strength,
        grain_strength=grain_strength,
        vignette_strength=0.38,
        seed=seed,
    )
    return _overlay_disclosure(out, disclosure, category_label)
