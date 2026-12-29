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
) -> np.ndarray:
    """Vectorized GGX-inspired BRDF shading across (H, W, 3) float32 buffers."""
    n = normals.astype(np.float32)
    v = view_dir.astype(np.float32)
    n_dot_v = np.clip(np.sum(n * v, axis=-1, keepdims=True), 1e-4, 1.0)

    metallic = np.float32(np.clip(material.metallic, 0.0, 1.0))
    rough = (
        np.clip(roughness_map, 0.05, 1.0)[..., None].astype(np.float32)
        if roughness_map is not None
        else np.float32(np.clip(material.roughness, 0.05, 1.0))
    )
    a2 = np.square(np.square(rough))

    # Dielectric base F0 = 0.04, metallic tints F0 with albedo
    f0 = 0.04 * (1.0 - metallic) + albedo * metallic
    k_diff = (1.0 - metallic) * albedo / np.pi

    out = albedo * np.array(rig.ambient, dtype=np.float32)
    if ao is not None:
        ao_f = np.clip(ao[..., None], 0.05, 1.0).astype(np.float32)
        out *= (1.0 - material.ao_strength) + material.ao_strength * ao_f

    lights = [(rig.key, True), (rig.fill, False), (rig.rim, False)]
    for lt, use_shadow in lights:
        l_dir = _norm_vec(lt.direction)
        l_col = np.array(lt.color, dtype=np.float32) * np.float32(lt.intensity)
        n_dot_l = np.clip(np.sum(n * l_dir, axis=-1, keepdims=True), 0.0, 1.0)
        h = v + l_dir
        h = h / np.maximum(np.linalg.norm(h, axis=-1, keepdims=True), 1e-6)
        n_dot_h = np.clip(np.sum(n * h, axis=-1, keepdims=True), 0.0, 1.0)
        v_dot_h = np.clip(np.sum(v * h, axis=-1, keepdims=True), 0.0, 1.0)

        # GGX normal distribution approximation
        denom = np.square(n_dot_h) * (a2 - 1.0) + 1.0
        d_term = a2 / np.maximum(np.pi * np.square(denom), 1e-5)

        # Schlick Fresnel
        f_term = f0 + (1.0 - f0) * np.power(1.0 - v_dot_h, 5.0)
        spec = np.clip(d_term * f_term / np.maximum(4.0 * n_dot_v * n_dot_l + 0.08, 0.08), 0.0, 12.0)

        atten = n_dot_l * l_col
        if use_shadow and shadow_mask is not None:
            atten = atten * np.clip(shadow_mask[..., None], 0.12, 1.0)
        out += (k_diff + spec) * atten

    # Rim Fresnel silhouette highlight for cinematic separation
    rim_fresnel = np.power(1.0 - n_dot_v, 3.2) * (0.25 + 0.65 * metallic)
    out += rim_fresnel * np.array(rig.rim.color, dtype=np.float32) * 0.45

    if any(c > 0.0 for c in material.emissive):
        out += np.array(material.emissive, dtype=np.float32)

    return np.clip(out, 0.0, 16.0)


def apply_volumetric_shafts(
    image_lin: np.ndarray,
    origin_xy: tuple[float, float] = (0.22, -0.08),
    color: tuple[float, float, float] = (1.0, 0.86, 0.62),
    intensity: float = 0.20,
    angle_deg: float = 34.0,
) -> np.ndarray:
    """Soft volumetric light-shaft scattering overlay (linear HDR float32)."""
    h, w, _ = image_lin.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(1, w) - origin_xy[0]
    ny = yy / max(1, h) - origin_xy[1]
    rad = np.radians(angle_deg)
    along = nx * np.cos(rad) + ny * np.sin(rad)
    perp = -nx * np.sin(rad) + ny * np.cos(rad)

    cone = np.exp(-np.square(perp / (0.14 + 0.34 * np.clip(along, 0.0, 1.4))))
    streaks = 0.68 + 0.32 * np.sin(perp * 38.0) * np.cos(perp * 17.0)
    falloff = np.exp(-np.clip(along, 0.0, 2.0) * 1.45) * (along > -0.1)
    shaft = np.clip(cone * streaks * falloff, 0.0, 1.0)[..., None] * np.float32(intensity)
    return image_lin + shaft * np.array(color, dtype=np.float32)
