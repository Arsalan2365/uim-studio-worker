"""Phase 3.11 Physically-Inspired Lighting & Atmosphere System (CPU Vectorized).

Supports:
  - 3-point key / fill / rim directional rigs with color temperature tint
  - GGX-inspired specular microfacet lobe + Schlick Fresnel reflectance
  - Soft shadow attenuation & ambient occlusion modulation
  - Volumetric god-ray / atmospheric scattering approximation
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from .materials import Material


@dataclass(frozen=True)
class DirectionalLight:
    direction: tuple[float, float, float]  # unit vector pointing TOWARD the light
    color: tuple[float, float, float]
    intensity: float


@dataclass(frozen=True)
class LightRig:
    name: str
    key: DirectionalLight
    fill: DirectionalLight
    rim: DirectionalLight
    ambient: tuple[float, float, float]
    haze_color: tuple[float, float, float]
    haze_density: float = 0.18


def _norm_vec(v: tuple[float, float, float]) -> np.ndarray:
    arr = np.array(v, dtype=np.float32)
    return arr / max(1e-6, float(np.linalg.norm(arr)))


LIGHT_RIGS: dict[str, LightRig] = {
    "history_warm_museum": LightRig(
        name="history_warm_museum",
        key=DirectionalLight((0.55, 0.65, 0.52), (1.00, 0.86, 0.66), 2.4),
        fill=DirectionalLight((-0.65, 0.25, 0.72), (0.48, 0.58, 0.72), 0.75),
        rim=DirectionalLight((-0.30, 0.72, -0.62), (1.00, 0.78, 0.48), 1.35),
        ambient=(0.08, 0.065, 0.05),
        haze_color=(0.30, 0.23, 0.15),
        haze_density=0.22,
    ),
    "space_solar_terminator": LightRig(
        name="space_solar_terminator",
        key=DirectionalLight((0.78, 0.28, 0.55), (1.00, 0.96, 0.90), 3.2),
        fill=DirectionalLight((-0.70, -0.20, 0.68), (0.14, 0.24, 0.45), 0.22),
        rim=DirectionalLight((-0.45, 0.55, -0.70), (0.45, 0.72, 1.00), 1.8),
        ambient=(0.015, 0.02, 0.035),
        haze_color=(0.08, 0.14, 0.28),
        haze_density=0.06,
    ),
    "engineering_studio_rim": LightRig(
        name="engineering_studio_rim",
        key=DirectionalLight((0.48, 0.72, 0.50), (0.98, 0.92, 0.82), 2.8),
        fill=DirectionalLight((-0.75, 0.20, 0.63), (0.36, 0.62, 0.82), 1.1),
        rim=DirectionalLight((-0.20, 0.68, -0.70), (0.32, 0.82, 0.96), 2.3),
        ambient=(0.05, 0.06, 0.08),
        haze_color=(0.09, 0.13, 0.18),
        haze_density=0.14,
    ),
    "science_optical_lab": LightRig(
        name="science_optical_lab",
        key=DirectionalLight((0.35, 0.80, 0.48), (0.72, 0.94, 1.00), 2.5),
        fill=DirectionalLight((-0.70, 0.30, 0.64), (0.28, 0.50, 0.85), 0.95),
        rim=DirectionalLight((0.05, 0.62, -0.78), (0.95, 0.72, 0.36), 1.9),
        ambient=(0.04, 0.06, 0.09),
        haze_color=(0.07, 0.15, 0.24),
        haze_density=0.20,
    ),
    "mystery_noir_tungsten": LightRig(
        name="mystery_noir_tungsten",
        key=DirectionalLight((0.68, 0.58, 0.45), (1.00, 0.78, 0.52), 2.6),
        fill=DirectionalLight((-0.80, 0.15, 0.58), (0.22, 0.28, 0.38), 0.38),
        rim=DirectionalLight((-0.40, 0.70, -0.58), (0.85, 0.68, 0.48), 1.15),
        ambient=(0.03, 0.03, 0.04),
        haze_color=(0.14, 0.12, 0.10),
        haze_density=0.24,
    ),
}


def shade_pbr_inspired(
    normals: np.ndarray,
    view_dir: np.ndarray,
    albedo: np.ndarray,
    material: Material,
    rig: LightRig,
    ao: np.ndarray | None = None,
    shadow_mask: np.ndarray | None = None,
    roughness_map: np.ndarray | None = None,
    mask: np.ndarray | None = None,
) -> np.ndarray:
    """Fast vectorized GGX-inspired BRDF shading across (H, W, 3) float32 buffers.

    When `mask` (H, W bool) is supplied, shading runs strictly on active pixels
    so multi-material scenes pay 1.0x instead of Nx pixel shading cost.
    """
    if mask is not None:
        out_full = np.zeros(albedo.shape, dtype=np.float32)
        if not np.any(mask):
            return out_full
        sub_n = normals[mask]
        sub_v = view_dir[mask]
        sub_a = albedo[mask]
        sub_ao = ao[mask] if ao is not None else None
        sub_sh = shadow_mask[mask] if shadow_mask is not None else None
        sub_rm = roughness_map[mask] if roughness_map is not None else None
        out_full[mask] = _shade_flat(sub_n, sub_v, sub_a, material, rig, sub_ao, sub_sh, sub_rm)
        return out_full

    n = np.ascontiguousarray(normals, dtype=np.float32)
    v = np.ascontiguousarray(view_dir, dtype=np.float32)
    a = np.ascontiguousarray(albedo, dtype=np.float32)
    shape = a.shape
    res = _shade_flat(
        n.reshape(-1, 3),
        v.reshape(-1, 3),
        a.reshape(-1, 3),
        material,
        rig,
        np.ascontiguousarray(ao, dtype=np.float32).reshape(-1) if ao is not None else None,
        np.ascontiguousarray(shadow_mask, dtype=np.float32).reshape(-1) if shadow_mask is not None else None,
        np.ascontiguousarray(roughness_map, dtype=np.float32).reshape(-1) if roughness_map is not None else None,
    )
    return res.reshape(shape)


def _shade_flat(
    n: np.ndarray,
    v: np.ndarray,
    albedo: np.ndarray,
    material: Material,
    rig: LightRig,
    ao: np.ndarray | None,
    shadow_mask: np.ndarray | None,
    roughness_map: np.ndarray | None,
) -> np.ndarray:
    """Flat (N, 3) float32 BRDF evaluation with minimal intermediate allocations."""
    n = np.asarray(n, dtype=np.float32)
    v = np.asarray(v, dtype=np.float32)
    albedo = np.asarray(albedo, dtype=np.float32)

    nx, ny, nz = n[:, 0], n[:, 1], n[:, 2]
    vx, vy, vz = v[:, 0], v[:, 1], v[:, 2]

    n_dot_v = nx * vx + ny * vy + nz * vz
    np.clip(n_dot_v, np.float32(1e-4), np.float32(1.0), out=n_dot_v)

    metallic = np.float32(np.clip(material.metallic, 0.0, 1.0))
    inv_m = np.float32(1.0) - metallic
    if roughness_map is not None:
        rough = np.clip(np.asarray(roughness_map, dtype=np.float32), np.float32(0.05), np.float32(1.0))
        a2 = rough * rough
        a2 *= a2
        a2 = a2[:, None]
        a2_1 = a2 - np.float32(1.0)
        a2_f = a2[:, 0]
        a2_1_f = a2_1[:, 0]
    else:
        r_s = np.float32(np.clip(material.roughness, 0.05, 1.0))
        a2_f = r_s * r_s * r_s * r_s
        a2_1_f = a2_f - np.float32(1.0)

    inv_pi = np.float32(1.0 / np.pi)
    f0 = np.float32(0.04) * inv_m + albedo * metallic
    k_diff = albedo * (inv_m * inv_pi)

    out = albedo * np.array(rig.ambient, dtype=np.float32)
    if ao is not None:
        ao_f = np.clip(np.asarray(ao, dtype=np.float32), np.float32(0.05), np.float32(1.0))
        ao_s = np.float32(material.ao_strength)
        ao_mul = (np.float32(1.0) - ao_s) + ao_s * ao_f
        out *= ao_mul[:, None]

    f0_r, f0_g, f0_b = f0[:, 0], f0[:, 1], f0[:, 2]
    kd_r, kd_g, kd_b = k_diff[:, 0], k_diff[:, 1], k_diff[:, 2]
    out_r, out_g, out_b = out[:, 0], out[:, 1], out[:, 2]
    sh_clamped = np.clip(np.asarray(shadow_mask, dtype=np.float32), np.float32(0.12), np.float32(1.0)) if shadow_mask is not None else None

    for lt, use_shadow in ((rig.key, True), (rig.fill, False), (rig.rim, False)):
        l_dir = _norm_vec(lt.direction)
        lx, ly, lz = l_dir[0], l_dir[1], l_dir[2]
        lc_r = np.float32(lt.color[0] * lt.intensity)
        lc_g = np.float32(lt.color[1] * lt.intensity)
        lc_b = np.float32(lt.color[2] * lt.intensity)

        n_dot_l = nx * lx + ny * ly + nz * lz
        np.clip(n_dot_l, np.float32(0.0), np.float32(1.0), out=n_dot_l)

        hx = vx + lx
        hy = vy + ly
        hz = vz + lz
        inv_hlen = np.float32(1.0) / np.maximum(np.sqrt(hx * hx + hy * hy + hz * hz), np.float32(1e-6))
        hx *= inv_hlen
        hy *= inv_hlen
        hz *= inv_hlen

        n_dot_h = nx * hx + ny * hy + nz * hz
        np.clip(n_dot_h, np.float32(0.0), np.float32(1.0), out=n_dot_h)
        v_dot_h = vx * hx + vy * hy + vz * hz
        np.clip(v_dot_h, np.float32(0.0), np.float32(1.0), out=v_dot_h)

        denom = (n_dot_h * n_dot_h) * a2_1_f + np.float32(1.0)
        d_term = a2_f / np.maximum(np.float32(np.pi) * (denom * denom), np.float32(1e-5))

        t = np.float32(1.0) - v_dot_h
        t2 = t * t
        t5 = t2 * t2 * t
        inv_4 = np.float32(1.0) / np.maximum(np.float32(4.0) * n_dot_v * n_dot_l + np.float32(0.08), np.float32(0.08))
        dg = d_term * inv_4

        sr = np.clip(dg * (f0_r + (np.float32(1.0) - f0_r) * t5), np.float32(0.0), np.float32(12.0))
        sg = np.clip(dg * (f0_g + (np.float32(1.0) - f0_g) * t5), np.float32(0.0), np.float32(12.0))
        sb = np.clip(dg * (f0_b + (np.float32(1.0) - f0_b) * t5), np.float32(0.0), np.float32(12.0))

        att = n_dot_l
        if use_shadow and sh_clamped is not None:
            att = att * sh_clamped

        out_r += (kd_r + sr) * (att * lc_r)
        out_g += (kd_g + sg) * (att * lc_g)
        out_b += (kd_b + sb) * (att * lc_b)

    # Rim Fresnel silhouette highlight for cinematic separation
    one_m_nv = np.float32(1.0) - n_dot_v
    rim_f = np.power(one_m_nv, np.float32(3.2)) * np.float32((0.25 + 0.65 * float(metallic)) * 0.45)
    out_r += rim_f * np.float32(rig.rim.color[0])
    out_g += rim_f * np.float32(rig.rim.color[1])
    out_b += rim_f * np.float32(rig.rim.color[2])

    if any(c > 0.0 for c in material.emissive):
        out_r += np.float32(material.emissive[0])
        out_g += np.float32(material.emissive[1])
        out_b += np.float32(material.emissive[2])

    np.clip(out, np.float32(0.0), np.float32(16.0), out=out)
    return out


_SHAFT_CACHE: dict[tuple[int, int, tuple[float, float], float], np.ndarray] = {}


def apply_volumetric_shafts(
    image_lin: np.ndarray,
    origin_xy: tuple[float, float] = (0.22, -0.08),
    color: tuple[float, float, float] = (1.0, 0.86, 0.62),
    intensity: float = 0.20,
    angle_deg: float = 34.0,
) -> np.ndarray:
    """Soft volumetric light-shaft scattering overlay (linear HDR float32, cached field)."""
    h, w, _ = image_lin.shape
    key = (h, w, (round(origin_xy[0], 4), round(origin_xy[1], 4)), round(angle_deg, 2))
    shaft_base = _SHAFT_CACHE.get(key)
    if shaft_base is None:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = xx / max(1, w) - np.float32(origin_xy[0])
        ny = yy / max(1, h) - np.float32(origin_xy[1])
        rad = np.float32(np.radians(angle_deg))
        ca, sa = np.cos(rad), np.sin(rad)
        along = nx * ca + ny * sa
        perp = -nx * sa + ny * ca
        cone = np.exp(-np.square(perp / (np.float32(0.14) + np.float32(0.34) * np.clip(along, np.float32(0.0), np.float32(1.4)))))
        streaks = np.float32(0.68) + np.float32(0.32) * np.sin(perp * np.float32(38.0)) * np.cos(perp * np.float32(17.0))
        falloff = np.exp(-np.clip(along, np.float32(0.0), np.float32(2.0)) * np.float32(1.45)) * (along > np.float32(-0.1))
        shaft_base = np.clip(cone * streaks * falloff, np.float32(0.0), np.float32(1.0)).astype(np.float32)
        if len(_SHAFT_CACHE) >= 16:
            _SHAFT_CACHE.clear()
        _SHAFT_CACHE[key] = shaft_base
    col = np.array(color, dtype=np.float32) * np.float32(intensity)
    return image_lin + shaft_base[..., None] * col
