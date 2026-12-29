"""Phase 3.11 PBR-Inspired Material System (CPU Vectorized).

Honesty note:
  Provides physically-inspired material properties (albedo, metallic, roughness,
  ambient occlusion, procedural normal/bump perturbation, specular tint, emissive)
  for real-time/CPU software shading in NumPy. Does NOT claim offline path-traced
  film photorealism.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Material:
    name: str
    albedo: tuple[float, float, float]
    metallic: float = 0.0
    roughness: float = 0.5
    bump_strength: float = 0.15
    ao_strength: float = 0.45
    emissive: tuple[float, float, float] = (0.0, 0.0, 0.0)
    texture_type: str = "matte"


MATERIAL_LIBRARY: dict[str, Material] = {
    "aged_bronze": Material("aged_bronze", (0.58, 0.43, 0.24), metallic=0.82, roughness=0.38, bump_strength=0.28, ao_strength=0.60, texture_type="verdigris_metal"),
    "machined_titanium": Material("machined_titanium", (0.68, 0.72, 0.77), metallic=0.92, roughness=0.22, bump_strength=0.14, ao_strength=0.55, texture_type="brushed_metal"),
    "anodized_brass": Material("anodized_brass", (0.82, 0.62, 0.25), metallic=0.90, roughness=0.26, bump_strength=0.12, ao_strength=0.55, texture_type="brushed_metal"),
    "dark_steel": Material("dark_steel", (0.18, 0.21, 0.25), metallic=0.88, roughness=0.34, bump_strength=0.16, ao_strength=0.65, texture_type="brushed_metal"),
    "travertine_stone": Material("travertine_stone", (0.66, 0.59, 0.49), metallic=0.0, roughness=0.84, bump_strength=0.40, ao_strength=0.70, texture_type="stone"),
    "basalt_regolith": Material("basalt_regolith", (0.28, 0.30, 0.33), metallic=0.04, roughness=0.92, bump_strength=0.48, ao_strength=0.75, texture_type="regolith"),
    "archival_parchment": Material("archival_parchment", (0.78, 0.70, 0.55), metallic=0.0, roughness=0.88, bump_strength=0.22, ao_strength=0.45, texture_type="paper"),
    "optical_glass": Material("optical_glass", (0.18, 0.62, 0.78), metallic=0.18, roughness=0.08, bump_strength=0.05, ao_strength=0.20, emissive=(0.04, 0.22, 0.30), texture_type="wave_glass"),
    "obsidian_floor": Material("obsidian_floor", (0.05, 0.06, 0.08), metallic=0.35, roughness=0.28, bump_strength=0.08, ao_strength=0.50, texture_type="matte"),
    "planet_terran": Material("planet_terran", (0.22, 0.44, 0.68), metallic=0.0, roughness=0.55, bump_strength=0.25, ao_strength=0.35, texture_type="planet"),
}


def get_material(name: str) -> Material:
    return MATERIAL_LIBRARY.get(name, MATERIAL_LIBRARY["dark_steel"])


def fbm_noise_2d(h: int, w: int, seed: int = 42, octaves: int = 4, base_scale: float = 8.0) -> np.ndarray:
    """Fast multi-octave smooth value noise in [0, 1] using bilinearly upsampled grids."""
    import cv2

    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    for o in range(octaves):
        freq = max(2, int(round(base_scale * (2 ** o))))
        gh = max(2, min(h, freq))
        gw = max(2, min(w, int(round(freq * (w / max(1, h))))))
        grid = rng.random((gh, gw), dtype=np.float32)
        up = cv2.resize(grid, (w, h), interpolation=cv2.INTER_CUBIC)
        acc += amp * up
        norm += amp
        amp *= 0.5
    acc /= max(1e-6, norm)
    return np.clip(acc, 0.0, 1.0)


def perturb_normals_from_height(normals: np.ndarray, height_map: np.ndarray, strength: float = 0.25) -> np.ndarray:
    """Apply procedural bump-map gradient perturbation to a (H, W, 3) normal buffer."""
    gy, gx = np.gradient(height_map.astype(np.float32))
    out = normals.copy().astype(np.float32)
    out[..., 0] -= gx * strength * 12.0
    out[..., 1] -= gy * strength * 12.0
    n_len = np.linalg.norm(out, axis=-1, keepdims=True)
    return out / np.maximum(n_len, 1e-6)


def generate_brushed_metal_map(h: int, w: int, seed: int = 7) -> np.ndarray:
    """Anisotropic radial/linear brushed metal micro-texture."""
    rng = np.random.default_rng(seed)
    row_noise = rng.random((h, 1), dtype=np.float32)
    fine = rng.random((h, w), dtype=np.float32) * 0.18
    return np.clip(0.82 * row_noise + fine, 0.0, 1.0)
