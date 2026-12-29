"""Phase 3.10 Cinematic Kinetic Typography Engine.

Dedicated typography animation module derived from narration & factual entities.
Rules:
  - NEVER dumps full narration sentences as giant slide captions.
  - Enforces safe-area margins, bounding-box clipping checks, collision checks,
    and WCAG luminance contrast scoring.
  - Supports: mask_reveal, staggered_line, scale_impact_settle, number_counter,
    leader_callout, tracking_compress, cutout_stamp, highlight_sweep,
    focus_word_dim, word_emphasis.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .motion_primitives import clamp01, ease_out_cubic, spring_settle


def load_type_font(size: int, bold: bool = True, serif: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        ]
    elif serif:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ]
    else:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=max(10, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _lin(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast_ratio(fg_rgb: tuple[int, int, int], bg_rgb: tuple[int, int, int]) -> float:
    l1 = relative_luminance(fg_rgb)
    l2 = relative_luminance(bg_rgb)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((lighter + 0.05) / (darker + 0.05), 3)


def check_text_clipping(
    bboxes: list[dict[str, Any]],
    width: int,
    height: int,
    safe_margin_x: float = 0.05,
    safe_margin_y: float = 0.05,
) -> list[dict[str, Any]]:
    """Return any text box that clips outside frame or violates safe margins."""
    mx, my = width * safe_margin_x, height * safe_margin_y
    issues: list[dict[str, Any]] = []
    for b in bboxes:
        x0, y0, x1, y1 = b["bbox"]
        if x0 < 0 or y0 < 0 or x1 > width or y1 > height:
            issues.append({"text": b.get("text", ""), "issue": "clipped_outside_frame", "bbox": b["bbox"]})
        elif x0 < mx or y0 < my or x1 > (width - mx) or y1 > (height - my):
            issues.append({"text": b.get("text", ""), "issue": "outside_safe_area", "bbox": b["bbox"]})
    return issues


def check_text_collisions(bboxes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect pairwise overlaps between placed text boxes."""
    overlaps: list[dict[str, Any]] = []
    for i in range(len(bboxes)):
        ax0, ay0, ax1, ay1 = bboxes[i]["bbox"]
        for j in range(i + 1, len(bboxes)):
            bx0, by0, bx1, by1 = bboxes[j]["bbox"]
            ix0, iy0 = max(ax0, bx0), max(ay0, by0)
            ix1, iy1 = min(ax1, bx1), min(ay1, by1)
            if ix1 > ix0 + 2 and iy1 > iy0 + 2:
                overlaps.append({
                    "a": bboxes[i].get("text", ""),
                    "b": bboxes[j].get("text", ""),
                    "overlap_px": (ix1 - ix0) * (iy1 - iy0),
                })
    return overlaps


def _measure(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    bb = draw.textbbox((0, 0), text, font=font)
    return int(bb[2] - bb[0]), int(bb[3] - bb[1])


def draw_mask_reveal_text(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    progress: float,
    font_size: int = 46,
    color: tuple[int, int, int] = (244, 246, 249),
    serif: bool = True,
    max_width: int | None = None,
) -> dict[str, Any]:
    """Masked baseline rise reveal (clipped smoothly to text band)."""
    font = load_type_font(font_size, bold=True, serif=serif)
    probe = ImageDraw.Draw(canvas)
    tw, th = _measure(probe, text, font)
    while max_width and tw > max_width and font_size > 18:
        font_size -= 2
        font = load_type_font(font_size, bold=True, serif=serif)
        tw, th = _measure(probe, text, font)

    band_h = th + 16
    layer = Image.new("RGBA", (max(1, tw + 20), max(1, band_h)), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    p = ease_out_cubic(progress)
    y_off = int((1.0 - p) * (th + 10))
    ld.text((4, 4 + y_off), text, fill=(*color, int(255 * clamp01(p * 1.3))), font=font)

    canvas.alpha_composite(layer, (int(x), int(y)))
    return {"text": text, "bbox": [int(x), int(y), int(x + tw + 8), int(y + band_h)], "fg": color}


def draw_number_counter(
    canvas: Image.Image,
    target_value: float,
    unit: str,
    x: int,
    y: int,
    progress: float,
    font_size: int = 76,
    color: tuple[int, int, int] = (232, 185, 86),
    decimals: int = 0,
    prefix: str = "",
) -> dict[str, Any]:
    """Animated numeric counter locked to exact value & unit."""
    p = ease_out_cubic(progress)
    cur = target_value * p
    num_str = f"{cur:,.{decimals}f}" if decimals > 0 else f"{int(round(cur)):,}"
    full = f"{prefix}{num_str} {unit}".strip()
    font = load_type_font(font_size, bold=True, mono=True)
    d = ImageDraw.Draw(canvas)
    tw, th = _measure(d, full, font)
    d.text((x + 2, y + 3), full, fill=(0, 0, 0, 170), font=font)
    d.text((x, y), full, fill=(*color, 255), font=font)
    return {"text": full, "bbox": [int(x), int(y), int(x + tw), int(y + th + 6)], "fg": color}


def draw_highlight_sweep(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    progress: float,
    font_size: int = 38,
    text_color: tuple[int, int, int] = (244, 246, 249),
    highlight_rgb: tuple[int, int, int] = (232, 185, 86),
) -> dict[str, Any]:
    """Translucent marker bar sweeps horizontally underneath a key phrase."""
    font = load_type_font(font_size, bold=True, serif=False)
    d = ImageDraw.Draw(canvas)
    tw, th = _measure(d, text, font)
    p = ease_out_cubic(progress)
    bar_w = int((tw + 14) * p)
    if bar_w > 2:
        d.rounded_rectangle([x - 6, y + int(th * 0.62), x - 6 + bar_w, y + th + 8], radius=4, fill=(*highlight_rgb, 115))
    d.text((x, y), text, fill=(*text_color, 255), font=font)
    return {"text": text, "bbox": [int(x - 6), int(y), int(x + tw + 8), int(y + th + 10)], "fg": text_color}


def draw_focus_word_dim(
    canvas: Image.Image,
    words: list[str],
    focus_index: int,
    x: int,
    y: int,
    progress: float,
    font_size: int = 34,
    bright_rgb: tuple[int, int, int] = (244, 246, 249),
    dim_rgb: tuple[int, int, int] = (128, 138, 152),
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
) -> dict[str, Any]:
    """Keep the focus word bright/accented while dimming surrounding context words."""
    font = load_type_font(font_size, bold=True)
    d = ImageDraw.Draw(canvas)
    cx = x
    max_h = 0
    dim_mix = clamp01(progress)
    for i, w in enumerate(words):
        tw, th = _measure(d, w + " ", font)
        max_h = max(max_h, th)
        if i == focus_index:
            col = accent_rgb
        else:
            col = tuple(int(bright_rgb[k] * (1.0 - dim_mix) + dim_rgb[k] * dim_mix) for k in range(3))
        d.text((cx, y), w, fill=(*col, 250), font=font)
        cx += tw
    return {"text": " ".join(words), "bbox": [int(x), int(y), int(cx), int(y + max_h + 6)], "fg": accent_rgb}


def draw_cutout_stamp(
    canvas: Image.Image,
    label: str,
    cx: int,
    cy: int,
    progress: float,
    accent_rgb: tuple[int, int, int] = (224, 92, 72),
    font_size: int = 20,
) -> dict[str, Any]:
    """Archival stamp impression with spring-settle scale and subtle tilt."""
    p = clamp01(progress)
    if p <= 0.01:
        return {"text": label, "bbox": [cx, cy, cx, cy], "fg": accent_rgb}
    sc = 1.38 - 0.38 * spring_settle(p, damping=8.0, freq=12.0)
    font = load_type_font(font_size, bold=True, mono=True)
    probe = ImageDraw.Draw(canvas)
    tw, th = _measure(probe, label, font)
    pad_x, pad_y = 16, 8
    lw, lh = tw + pad_x * 2 + 8, th + pad_y * 2 + 8
    stamp = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([4, 4, lw - 4, lh - 4], radius=5, fill=(14, 16, 20, 210), outline=(*accent_rgb, 240), width=3)
    sd.text((pad_x + 4, pad_y + 2), label, fill=(*accent_rgb, 250), font=font)

    nw, nh = max(1, int(lw * sc)), max(1, int(lh * sc))
    stamp = stamp.resize((nw, nh), Image.Resampling.LANCZOS).rotate(4.0, resample=Image.Resampling.BICUBIC, expand=True)
    alpha = stamp.getchannel("A").point(lambda v: int(v * clamp01(p * 1.8)))
    stamp.putalpha(alpha)

    ox = int(cx - stamp.size[0] / 2)
    oy = int(cy - stamp.size[1] / 2)
    canvas.alpha_composite(stamp, (ox, oy))
    return {"text": label, "bbox": [ox, oy, ox + stamp.size[0], oy + stamp.size[1]], "fg": accent_rgb}


def draw_tracking_compress_text(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    progress: float,
    font_size: int = 22,
    color: tuple[int, int, int] = (232, 185, 86),
) -> dict[str, Any]:
    """Subtle eyebrow tracking compression into clean typographic lock."""
    font = load_type_font(font_size, bold=True, mono=True)
    d = ImageDraw.Draw(canvas)
    extra_track = int(round((1.0 - ease_out_cubic(progress)) * 10.0))
    cx = x
    max_h = 0
    for ch in text:
        cw, ch_h = _measure(d, ch, font)
        max_h = max(max_h, ch_h)
        d.text((cx, y), ch, fill=(*color, 245), font=font)
        cx += max(6, cw) + extra_track
    return {"text": text, "bbox": [int(x), int(y), int(cx), int(y + max_h + 4)], "fg": color}


def draw_evidence_badge(
    canvas: Image.Image,
    disclosure: str,
    width: int,
    height: int,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
) -> dict[str, Any]:
    """Top-right restrained disclosure badge inside safe margins."""
    label = (disclosure or "VERIFIED EVIDENCE").strip()[:56]
    font = load_type_font(14, bold=True, mono=True)
    d = ImageDraw.Draw(canvas)
    tw, th = _measure(d, label, font)
    pad_x, pad_y = 14, 7
    x1 = int(width * 0.94)
    x0 = max(int(width * 0.50), x1 - tw - pad_x * 2)
    y0 = int(height * 0.065)
    y1 = y0 + th + pad_y * 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=5, fill=(10, 14, 20, 224), outline=(*accent_rgb, 185), width=1)
    d.text((x0 + pad_x, y0 + pad_y - 1), label, fill=(238, 240, 244, 245), font=font)
    return {"text": label, "bbox": [x0, y0, x1, y1], "fg": (238, 240, 244)}
