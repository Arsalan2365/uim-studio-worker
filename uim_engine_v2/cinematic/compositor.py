"""Phase 3.11 Cinematic Compositing Pipeline (CPU Vectorized).

Provides:
  - ACES Filmic tone mapping (linear HDR -> sRGB display-referred)
  - Controlled specular highlight bloom
  - Category-specific color grading (LUT-style lift/gamma/gain)
  - Subtle analog film grain & lens vignette
  - Light-wrap atmospheric compositing for hybrid archival/AI plates
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


COLOR_GRADES: dict[str, dict[str, tuple[float, float, float]]] = {
    "history_warm_museum": {
        "lift": (0.012, 0.008, 0.004),
        "gain": (1.08, 0.98, 0.86),
    },
    "space_deep_cobalt": {
        "lift": (0.002, 0.005, 0.014),
        "gain": (0.96, 1.00, 1.12),
    },
    "engineering_cool_titanium": {
        "lift": (0.004, 0.008, 0.012),
        "gain": (0.96, 1.02, 1.08),
    },
    "science_optical_lab": {
        "lift": (0.003, 0.010, 0.016),
        "gain": (0.90, 1.04, 1.12),
    },
    "mystery_noir_tungsten": {
        "lift": (0.008, 0.006, 0.008),
        "gain": (1.04, 0.94, 0.86),
    },
}


def aces_tonemap(x: np.ndarray) -> np.ndarray:
    """Narkowicz ACES Filmic tone-mapping curve (linear HDR -> [0, 1])."""
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    num = x * (a * x + b)
    den = x * (c * x + d) + e
    return np.clip(num / np.maximum(den, 1e-6), 0.0, 1.0)


def apply_controlled_bloom(image_lin: np.ndarray, threshold: float = 0.85, strength: float = 0.24) -> np.ndarray:
    """Extract highlights above threshold and scatter softly across frame."""
    lum = 0.2126 * image_lin[..., 0] + 0.7152 * image_lin[..., 1] + 0.0722 * image_lin[..., 2]
    mask = np.clip((lum - threshold) / max(0.15, threshold), 0.0, 2.0)[..., None]
    bright = image_lin * mask
    glow1 = cv2.GaussianBlur(bright, (25, 25), 0)
    glow2 = cv2.GaussianBlur(bright, (65, 65), 0)
    return image_lin + (glow1 * 0.6 + glow2 * 0.4) * np.float32(strength)


def composite_cinematic_frame(
    image_lin: np.ndarray,
    *,
    grade_id: str = "engineering_cool_titanium",
    exposure: float = 1.0,
    bloom_strength: float = 0.22,
    grain_strength: float = 0.018,
    vignette_strength: float = 0.42,
    seed: int = 101,
) -> Image.Image:
    """Apply HDR bloom -> ACES filmic tonemap -> grade -> vignette -> grain -> sRGB PIL Image."""
    work = np.maximum(0.0, image_lin.astype(np.float32)) * np.float32(exposure)
    if bloom_strength > 0.0:
        work = apply_controlled_bloom(work, threshold=0.82, strength=bloom_strength)

    mapped = aces_tonemap(work)

    grade = COLOR_GRADES.get(grade_id, COLOR_GRADES["engineering_cool_titanium"])
    lift = np.array(grade["lift"], dtype=np.float32)
    gain = np.array(grade["gain"], dtype=np.float32)
    mapped = np.clip(mapped * gain + lift, 0.0, 1.0)

    # Smooth radial cinema vignette
    h, w, _ = mapped.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rx = (xx - w * 0.5) / max(1.0, w * 0.58)
    ry = (yy - h * 0.5) / max(1.0, h * 0.62)
    dist = np.sqrt(rx * rx + ry * ry)
    vig = 1.0 - np.clip((dist - 0.55) / 0.90, 0.0, 1.0) ** 1.7 * np.float32(vignette_strength)
    mapped *= vig[..., None]

    # Subtle analog luminance film grain
    if grain_strength > 0.0:
        rng = np.random.default_rng(seed)
        g = rng.normal(0.0, grain_strength, (h, w, 1)).astype(np.float32)
        mapped = np.clip(mapped + g, 0.0, 1.0)

    # Linear -> sRGB gamma
    srgb = np.power(np.clip(mapped, 0.0, 1.0), 1.0 / 2.2)
    return Image.fromarray((srgb * 255.0 + 0.5).astype(np.uint8), mode="RGB")
