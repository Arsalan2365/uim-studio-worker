"""Phase 3.11 Cinematic Camera System (Perspective + Z-Buffer Depth of Field)."""

from __future__ import annotations

from dataclasses import dataclass
import math
import cv2
import numpy as np


@dataclass(frozen=True)
class CinematicCamera:
    position: tuple[float, float, float] = (0.0, 1.2, 4.2)
    target: tuple[float, float, float] = (0.0, 0.0, 0.0)
    fov_deg: float = 38.0
    focal_length_mm: float = 50.0
    focus_distance: float = 4.2
    aperture_f: float = 2.8
    dof_strength: float = 0.55


def build_camera_rays(width: int, height: int, cam: CinematicCamera) -> tuple[np.ndarray, np.ndarray]:
    """Generate normalized perspective view rays for every pixel (H, W, 3)."""
    pos = np.array(cam.position, dtype=np.float32)
    tgt = np.array(cam.target, dtype=np.float32)
    forward = tgt - pos
    forward /= max(1e-6, float(np.linalg.norm(forward)))
    up_ref = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    right = np.cross(forward, up_ref)
    if np.linalg.norm(right) < 1e-4:
        right = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    else:
        right /= float(np.linalg.norm(right))
    up = np.cross(right, forward)

    aspect = width / max(1.0, float(height))
    half_h = math.tan(math.radians(cam.fov_deg) * 0.5)
    half_w = half_h * aspect

    u = np.linspace(-half_w, half_w, width, dtype=np.float32)
    v = np.linspace(half_h, -half_h, height, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    dirs = (
        forward[None, None, :]
        + uu[..., None] * right[None, None, :]
        + vv[..., None] * up[None, None, :]
    )
    dirs /= np.maximum(np.linalg.norm(dirs, axis=-1, keepdims=True), 1e-6)
    return pos, dirs


def apply_depth_of_field(
    image_lin: np.ndarray,
    depth: np.ndarray,
    focus_dist: float,
    blur_strength: float = 0.65,
    max_radius: int = 11,
) -> np.ndarray:
    """Fast 3-band physically-motivated bokeh depth-of-field blend from Z-buffer."""
    if blur_strength <= 0.01:
        return image_lin
    h, w, _ = image_lin.shape
    coc = np.clip(np.abs(depth - np.float32(focus_dist)) / np.float32(max(0.5, focus_dist * 0.72)), np.float32(0.0), np.float32(1.0))
    coc = np.power(coc, np.float32(1.35)) * np.float32(blur_strength)

    k1 = max(3, int(max_radius * 0.45) | 1)
    k2 = max(5, int(max_radius) | 1)
    if w >= 640 and h >= 360:
        hw, hh = max(16, w // 2), max(16, h // 2)
        small = cv2.resize(image_lin, (hw, hh), interpolation=cv2.INTER_AREA)
        blur_mid_s = cv2.GaussianBlur(small, (max(3, (k1 // 2) | 1), max(3, (k1 // 2) | 1)), 0)
        blur_far_s = cv2.GaussianBlur(small, (max(5, (k2 // 2) | 1), max(5, (k2 // 2) | 1)), 0)
        blur_mid = cv2.resize(blur_mid_s, (w, h), interpolation=cv2.INTER_LINEAR)
        blur_far = cv2.resize(blur_far_s, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        blur_mid = cv2.GaussianBlur(image_lin, (k1, k1), 0)
        blur_far = cv2.GaussianBlur(image_lin, (k2, k2), 0)

    w1 = np.clip(coc * np.float32(2.0), np.float32(0.0), np.float32(1.0))[..., None]
    w2 = np.clip((coc - np.float32(0.45)) * np.float32(1.85), np.float32(0.0), np.float32(1.0))[..., None]
    out = image_lin * (np.float32(1.0) - w1) + blur_mid * w1
    out = out * (np.float32(1.0) - w2) + blur_far * w2
    return out
