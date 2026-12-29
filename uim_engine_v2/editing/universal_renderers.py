"""Topic-independent universal frame renderers (Phase 3.8.1).

Zero Constantinople/siege/1453 hardcoding. All titles, eyebrows, dates,
timeline milestones, map labels, callouts, legends, and summary cards come
strictly from the episode specification and category color system.

Phase 3.8.1 fix:
  _build_atmospheric_stage() now renders the drifting diagonal light band on
  a separate transparent RGBA overlay and combines it via Image.alpha_composite()
  so ImageDraw never overwrites base alpha with an opaque stripe.
"""

from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont


def _hex_rgb(val: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    s = (val or "").strip().lstrip("#")
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def _load_font(size: int, serif: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ]
        if serif
        else [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _apply_vignette_rgba(frame: Image.Image, strength: float = 0.38) -> Image.Image:
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    edge_a = int(max(0.0, min(1.0, strength)) * 180)
    od.rectangle([0, 0, w, int(h * 0.16)], fill=(0, 0, 0, edge_a // 2))
    od.rectangle([0, int(h * 0.78), w, h], fill=(0, 0, 0, edge_a))
    return Image.alpha_composite(frame.convert("RGBA"), overlay)


def _crop_with_drift(
    img: Image.Image,
    out_w: int,
    out_h: int,
    zoom: float,
    fx: float = 0.5,
    fy: float = 0.5,
) -> Image.Image:
    iw, ih = img.size
    z = max(1.0, zoom)
    cw = max(1, int(iw / z))
    ch = max(1, int(ih / z))
    cx = int(max(0, min(iw - cw, iw * fx - cw * 0.5)))
    cy = int(max(0, min(ih - ch, ih * fy - ch * 0.5)))
    return img.crop((cx, cy, cx + cw, cy + ch)).resize((out_w, out_h), Image.Resampling.LANCZOS)


def _draw_caption_bar(draw: ImageDraw.ImageDraw, w: int, h: int, caption: str, subj: tuple[int, int, int]) -> None:
    if not caption:
        return
    f_cap = _load_font(28, serif=False)
    # Truncate gracefully if very long line exceeds 1720 px
    max_w = int(w * 0.88)
    text = caption.strip()
    while text and (draw.textbbox((0, 0), text, font=f_cap)[2] > max_w):
        parts = text.split(" ")
        if len(parts) <= 3:
            break
        text = " ".join(parts[:-1]) + "..."
    bbox = draw.textbbox((0, 0), text, font=f_cap)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x, pad_y = 26, 12
    x0 = (w - tw) // 2 - pad_x
    y0 = h - 76 - th // 2
    x1 = (w + tw) // 2 + pad_x
    y1 = y0 + th + pad_y * 2
    draw.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=(10, 12, 16, 215))
    draw.text((x0 + pad_x, y0 + pad_y - 2), text, fill=(*subj, 245), font=f_cap)


def _draw_pill_label(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    accent_rgb: tuple[int, int, int],
    text_rgb: tuple[int, int, int],
    font: Any,
) -> None:
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x, pad_y = 12, 6
    draw.rounded_rectangle(
        [x - pad_x, y - pad_y, x + tw + pad_x, y + th + pad_y + 2],
        radius=6,
        fill=(10, 12, 16, 210),
        outline=(*accent_rgb, 180),
        width=1,
    )
    draw.text((x, y - 1), text, fill=(*text_rgb, 248), font=font)


def _build_atmospheric_stage(
    w: int,
    h: int,
    mood: tuple[int, int, int],
    hook: tuple[int, int, int],
    progress: float,
    band_alpha: int = 18,
) -> Image.Image:
    """Subtle non-static atmospheric background using proper RGBA alpha_composite.

    Never draws translucent polygons directly onto the base canvas with ImageDraw,
    which overwrites alpha channels and produces harsh opaque stripes.
    """
    base = Image.new("RGBA", (w, h), (*mood, 255))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    alpha = max(0, min(64, int(band_alpha)))
    shift = int((progress - 0.5) * (w * 0.14))
    poly = [
        (int(w * 0.58) + shift, 0),
        (int(w * 0.74) + shift, 0),
        (int(w * 0.50) + shift, h),
        (int(w * 0.34) + shift, h),
    ]
    od.polygon(poly, fill=(*hook, alpha))

    # Secondary even softer parallel glow band
    poly2 = [
        (int(w * 0.77) + shift, 0),
        (int(w * 0.83) + shift, 0),
        (int(w * 0.59) + shift, h),
        (int(w * 0.53) + shift, h),
    ]
    od.polygon(poly2, fill=(*hook, max(1, alpha // 2)))

    return Image.alpha_composite(base, overlay)


def render_universal_frame(
    *,
    renderer: str,
    spec: dict[str, Any],
    color_system: dict[str, str],
    progress: float,
    width: int = 1920,
    height: int = 1080,
    raw_plate: Image.Image | None = None,
    caption: str = "",
) -> Image.Image:
    """Render any topic-independent documentary frame from structured spec."""
    p = max(0.0, min(1.0, progress))
    mood = _hex_rgb(color_system.get("mood_60", "#0D0D0D"), (13, 13, 13))
    subj = _hex_rgb(color_system.get("subject_30", "#E2E2E2"), (226, 226, 226))
    hook = _hex_rgb(color_system.get("hook_10", "#38BDF8"), (56, 189, 248))

    # 1–2. Raw un-annotated plate + continuous slow camera drift (or composited atmospheric stage)
    if raw_plate is not None:
        zoom = 1.0 + 0.07 * p
        fx = 0.48 + 0.04 * math.sin(p * math.pi)
        fy = 0.50 - 0.02 * p
        base = _crop_with_drift(raw_plate.convert("RGB"), width, height, zoom=zoom, fx=fx, fy=fy)
        base = ImageEnhance.Contrast(base).enhance(1.06)
        canvas = _apply_vignette_rgba(base, strength=0.40)
    else:
        canvas = _build_atmospheric_stage(width, height, mood, hook, p)

    # 4. Typography & topic-driven overlays composited cleanly onto an RGBA overlay layer
    text_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(text_layer)

    f_eyebrow = _load_font(26, serif=False)
    f_title = _load_font(78, serif=True)
    f_sub = _load_font(30, serif=False)
    f_small = _load_font(22, serif=False)
    f_tiny = _load_font(18, serif=False)

    eyebrow = str(spec.get("eyebrow", "")).upper()
    title = str(spec.get("title", "")).upper()
    subtitle = str(spec.get("subtitle", ""))
    badge = str(spec.get("source_badge", "")).upper()

    if badge:
        _draw_pill_label(od, (44, 34), badge, hook, subj, f_tiny)

    reveal_a = int(min(1.0, p / 0.18 + 0.35) * 255)
    oy = int((1.0 - min(1.0, p / 0.25)) * 16)

    if renderer in ("historical_environment", "cosmic_diagram", "scientific_diagram"):
        od.line([(92, 198 + oy), (220, 198 + oy)], fill=(*hook, reveal_a), width=4)
        if eyebrow:
            od.text((92, 152 + oy), eyebrow, fill=(*hook, reveal_a), font=f_eyebrow)
        if title:
            od.text((92, 214 + oy), title, fill=(*subj, reveal_a), font=f_title)
        if subtitle:
            od.text((92, 314 + oy), subtitle, fill=(*subj, int(reveal_a * 0.85)), font=f_sub)

    elif renderer in ("kinetic_thesis", "data_timeline"):
        if eyebrow:
            od.text((120, 150 + oy), eyebrow, fill=(*hook, reveal_a), font=f_eyebrow)
        if title:
            od.text((120, 200 + oy), title, fill=(*subj, reveal_a), font=_load_font(64, serif=True))
        milestones = spec.get("milestones", [])
        if milestones:
            y_line = 470
            od.line([(120, y_line), (width - 120, y_line)], fill=(*subj, 70), width=3)
            active_x = int(120 + (width - 240) * p)
            od.line([(120, y_line), (active_x, y_line)], fill=(*hook, 240), width=5)
            for idx, m in enumerate(milestones[:4]):
                frac = float(m.get("pos", (idx + 0.5) / max(1, len(milestones))))
                mx = int(120 + (width - 240) * frac)
                lit = p >= frac * 0.85
                col = hook if lit else subj
                od.ellipse([mx - 10, y_line - 10, mx + 10, y_line + 10], fill=(*col, 240 if lit else 120))
                od.text((mx - 70, y_line - 44), str(m.get("label", "")), fill=(*col, 240 if lit else 130), font=f_small)
                od.text((mx - 70, y_line + 24), str(m.get("title", "")), fill=(*subj, 245 if lit else 120), font=f_small)
                if m.get("detail"):
                    od.text((mx - 70, y_line + 56), str(m.get("detail", "")), fill=(*subj, 190 if lit else 95), font=f_tiny)

    elif renderer == "geographic_theater":
        if eyebrow:
            _draw_pill_label(od, (92, 120), eyebrow, hook, subj, f_small)
        for lbl in spec.get("map_labels", [])[:6]:
            lx = int(float(lbl.get("x", 0.5)) * width)
            ly = int(float(lbl.get("y", 0.5)) * height)
            _draw_pill_label(od, (lx, ly), str(lbl.get("text", "")), hook, subj, f_small)

    elif renderer == "architectural_cutaway":
        for idx, c in enumerate(spec.get("callouts", [])[:4]):
            show_at = 0.08 + idx * 0.18
            if p < show_at:
                continue
            cx = int(float(c.get("x", 0.2 + idx * 0.2)) * width)
            cy = int(float(c.get("y", 0.35 + (idx % 2) * 0.2)) * height)
            cw = 310
            ch = 84
            od.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=8, fill=(10, 12, 16, 220), outline=(*hook, 220), width=2)
            od.text((cx + 16, cy + 14), str(c.get("label", "")).upper(), fill=(*hook, 250), font=f_small)
            od.text((cx + 16, cy + 44), str(c.get("detail", "")), fill=(*subj, 235), font=f_tiny)

    else:
        if eyebrow:
            od.text((120, 168 + oy), eyebrow, fill=(*hook, reveal_a), font=f_eyebrow)
        if title:
            od.text((120, 220 + oy), title, fill=(*subj, reveal_a), font=_load_font(64, serif=True))
        cards = spec.get("cards", [])[:3]
        if cards:
            gap = 36
            card_w = (width - 240 - gap * (len(cards) - 1)) // len(cards)
            for i, card in enumerate(cards):
                x0 = 120 + i * (card_w + gap)
                y0 = 430
                od.rounded_rectangle([x0, y0, x0 + card_w, y0 + 210], radius=12, fill=(18, 22, 28, 225), outline=(*hook, 175), width=2)
                od.text((x0 + 24, y0 + 28), str(card.get("heading", "")).upper(), fill=(*hook, 245), font=f_small)
                od.text((x0 + 24, y0 + 76), str(card.get("body", "")), fill=(*subj, 230), font=f_tiny)

    # 5. Caption bar strictly outside camera transforms
    _draw_caption_bar(od, width, height, caption, subj)
    composited = Image.alpha_composite(canvas, text_layer)
    return composited.convert("RGB")
