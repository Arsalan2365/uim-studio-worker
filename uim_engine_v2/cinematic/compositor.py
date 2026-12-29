"""Phase 3.11 Cinematic Compositing Pipeline (CPU Vectorized + Fast Cached Filters)."""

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

_VIG_CACHE: dict[tuple[int, int, float], np.ndarray] = {}
_GRAIN_CACHE: dict[tuple[int, int], np.ndarray] = {}
_SRGB_LUT: np.ndarray = np.clip(np.power(np.linspace(0.0, 1.0, 4096, dtype=np.float32), np.float32(1.0 / 2.2)) * np.float32(255.0) + np.float32(0.5), 0, 255).astype(np.uint8)


def aces_tonemap(x: np.ndarray) -> np.ndarray:
    """Narkowicz ACES Filmic tone-mapping curve (linear HDR -> [0, 1])."""
    a, b, c, d, e = np.float32(2.51), np.float32(0.03), np.float32(2.43), np.float32(0.59), np.float32(0.14)
    num = x * (a * x + b)
    den = x * (c * x + d) + e
    np.maximum(den, np.float32(1e-6), out=den)
    np.divide(num, den, out=num)
    return np.clip(num, np.float32(0.0), np.float32(1.0), out=num)


def apply_controlled_bloom(image_lin: np.ndarray, threshold: float = 0.85, strength: float = 0.24) -> np.ndarray:
    """Extract highlights above threshold and scatter softly across frame (fast 1/4-res Gaussian)."""
    h, w, _ = image_lin.shape
    lum = np.float32(0.2126) * image_lin[..., 0] + np.float32(0.7152) * image_lin[..., 1] + np.float32(0.0722) * image_lin[..., 2]
    inv_span = np.float32(1.0 / max(0.15, threshold))
    mask = np.clip((lum - np.float32(threshold)) * inv_span, np.float32(0.0), np.float32(2.0))
    bright = image_lin * mask[..., None]
    if w >= 640 and h >= 360:
        sw, sh = max(16, w // 4), max(16, h // 4)
        small = cv2.resize(bright, (sw, sh), interpolation=cv2.INTER_AREA)
        g1 = cv2.GaussianBlur(small, (7, 7), 0)
        g2 = cv2.GaussianBlur(small, (17, 17), 0)
        glow_s = (g1 * np.float32(0.6) + g2 * np.float32(0.4)) * np.float32(strength)
        glow = cv2.resize(glow_s, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        glow1 = cv2.GaussianBlur(bright, (25, 25), 0)
        glow2 = cv2.GaussianBlur(bright, (65, 65), 0)
        glow = (glow1 * np.float32(0.6) + glow2 * np.float32(0.4)) * np.float32(strength)
    return image_lin + glow


def _get_vignette(h: int, w: int, vignette_strength: float) -> np.ndarray:
    key = (h, w, round(float(vignette_strength), 4))
    vig = _VIG_CACHE.get(key)
    if vig is None:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        rx = (xx - np.float32(w * 0.5)) / np.float32(max(1.0, w * 0.58))
        ry = (yy - np.float32(h * 0.5)) / np.float32(max(1.0, h * 0.62))
        dist = np.sqrt(rx * rx + ry * ry)
        vig = (np.float32(1.0) - np.power(np.clip((dist - np.float32(0.55)) / np.float32(0.90), np.float32(0.0), np.float32(1.0)), np.float32(1.7)) * np.float32(vignette_strength))[..., None].astype(np.float32)
        if len(_VIG_CACHE) >= 16:
            _VIG_CACHE.clear()
        _VIG_CACHE[key] = vig
    return vig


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
    work = np.maximum(np.float32(0.0), np.asarray(image_lin, dtype=np.float32)) * np.float32(exposure)
    if bloom_strength > 0.0:
        work = apply_controlled_bloom(work, threshold=0.82, strength=bloom_strength)

    mapped = aces_tonemap(work)

    grade = COLOR_GRADES.get(grade_id, COLOR_GRADES["engineering_cool_titanium"])
    lift = np.array(grade["lift"], dtype=np.float32)
    gain = np.array(grade["gain"], dtype=np.float32)
    mapped *= gain
    mapped += lift
    np.clip(mapped, np.float32(0.0), np.float32(1.0), out=mapped)

    h, w, _ = mapped.shape
    mapped *= _get_vignette(h, w, vignette_strength)

    if grain_strength > 0.0:
        gk = (h, w)
        base_g = _GRAIN_CACHE.get(gk)
        if base_g is None:
            base_g = np.random.default_rng(1337).normal(0.0, 1.0, (h, w, 1)).astype(np.float32)
            if len(_GRAIN_CACHE) >= 8:
                _GRAIN_CACHE.clear()
            _GRAIN_CACHE[gk] = base_g
        shift = (int(seed) * 97) % max(1, h)
        mapped += np.roll(base_g, shift, axis=0) * np.float32(grain_strength)
        np.clip(mapped, np.float32(0.0), np.float32(1.0), out=mapped)

    idx = np.clip((mapped * np.float32(4095.0)).astype(np.int32), 0, 4095)
    return Image.fromarray(_SRGB_LUT[idx], mode="RGB")
