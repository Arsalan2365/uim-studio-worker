"""Topic-independent universal frame & editorial shot renderers (Phase 3.8.3).

Upgrades over Phase 3.8.1/3.8.2:
  1. Replaces flat rectangular vignette bands with a smooth vertical linear
     gradient scrim (zero horizontal seam!).
  2. Adds crisp dark translucent backing & shadow behind hero titles and dark
     pill backdrops behind timeline labels for readability over bright photos.
  3. Implements render_editorial_shot() supporting all 12 distinct editorial
     treatments (full_frame_archival, detail_closeup_crop, layered_parallax,
     annotated_evidence, document_examination, map_route_overlay,
     split_screen_compare, timeline_construction, diagram_assembly,
     multi_image_evidence, subject_spotlight, contextual_wipe).
"""

from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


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


def _apply_vignette_rgba(frame: Image.Image, strength: float = 0.48) -> Image.Image:
    """Smooth vertical linear gradient scrim (zero horizontal seam)."""
    w, h = frame.size
    max_a = int(max(0.0, min(1.0, strength)) * 210)
    top_end = int(h * 0.28)
    bot_start = int(h * 0.62)

    col = Image.new("RGBA", (1, h), (0, 0, 0, 0))
    px = col.load()
    for y in range(h):
        a = 0
        if y < top_end:
            t = 1.0 - (y / max(1, top_end))
            a = int(max_a * 0.62 * (t * t))
        elif y > bot_start:
            t = (y - bot_start) / max(1, h - bot_start)
            a = int(max_a * (t ** 1.45))
        px[0, y] = (6, 8, 12, a)

    scrim = col.resize((w, h), Image.Resampling.BILINEAR)
    return Image.alpha_composite(frame.convert("RGBA"), scrim)


def _apply_radial_spotlight(frame: Image.Image, fx: float, fy: float, strength: float = 0.68) -> Image.Image:
    """Smooth radial vignette spotlight emphasizing the focal subject."""
    w, h = frame.size
    sw, sh = 160, 90
    mask_small = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    px = mask_small.load()
    cx, cy = fx * sw, fy * sh
    max_d = math.hypot(sw * 0.58, sh * 0.58)
    max_a = int(max(0.0, min(1.0, strength)) * 225)
    for y in range(sh):
        for x in range(sw):
            d = math.hypot(x - cx, y - cy) / max_d
            t = max(0.0, min(1.0, (d - 0.30) / 0.70))
            px[x, y] = (5, 7, 12, int(max_a * (t ** 1.6)))
    overlay = mask_small.resize((w, h), Image.Resampling.BILINEAR)
    return Image.alpha_composite(frame.convert("RGBA"), overlay)


def _crop_with_drift(
    img: Image.Image,
    out_w: int,
    out_h: int,
    zoom: float,
    fx: float = 0.5,
    fy: float = 0.5,
) -> Image.Image:
    """Aspect-preserving cover crop with smooth zoom and focal pan."""
    iw, ih = img.size
    target_ar = out_w / max(1, out_h)
    src_ar = iw / max(1, ih)
    if src_ar > target_ar:
        base_h = ih
        base_w = int(ih * target_ar)
    else:
        base_w = iw
        base_h = int(iw / target_ar)
    z = max(1.0, zoom)
    cw = max(1, int(base_w / z))
    ch = max(1, int(base_h / z))
    cx = int(max(0, min(iw - cw, iw * fx - cw * 0.5)))
    cy = int(max(0, min(ih - ch, ih * fy - ch * 0.5)))
    return img.crop((cx, cy, cx + cw, cy + ch)).resize((out_w, out_h), Image.Resampling.LANCZOS)


def _motion_params(motion_profile: str, p: float, focal: tuple[float, float]) -> tuple[float, float, float]:
    fx0, fy0 = focal
    if motion_profile == "pull_out":
        return 1.18 - 0.14 * p, fx0, fy0
    if motion_profile == "pan_left":
        return 1.14, min(0.75, fx0 + 0.08 - 0.16 * p), fy0
    if motion_profile == "pan_right":
        return 1.14, max(0.25, fx0 - 0.08 + 0.16 * p), fy0
    if motion_profile == "tilt_up":
        return 1.14, fx0, min(0.72, fy0 + 0.07 - 0.14 * p)
    if motion_profile == "diagonal_track":
        return 1.12 + 0.08 * p, fx0 - 0.05 + 0.10 * p, fy0 + 0.04 - 0.08 * p
    if motion_profile == "focus_rack":
        return 1.24 + 0.14 * math.sin(p * math.pi * 0.5), fx0, fy0
    if motion_profile == "parallax_drift":
        return 1.10 + 0.06 * p, fx0 + 0.04 * math.sin(p * math.pi), fy0 - 0.02 * p
    return 1.03 + 0.10 * p, fx0 + 0.02 * math.sin(p * math.pi), fy0


def _draw_caption_bar(draw: ImageDraw.ImageDraw, w: int, h: int, caption: str, subj: tuple[int, int, int]) -> None:
    if not caption:
        return
    f_cap = _load_font(27, serif=False)
    max_w = int(w * 0.86)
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
    draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(8, 10, 14, 224))
    draw.text((x0 + pad_x, y0 + pad_y - 2), text, fill=(*subj, 250), font=f_cap)


def _draw_pill_label(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    accent_rgb: tuple[int, int, int],
    text_rgb: tuple[int, int, int],
    font: Any,
    alpha: int = 230,
) -> None:
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x, pad_y = 12, 6
    draw.rounded_rectangle(
        [x - pad_x, y - pad_y, x + tw + pad_x, y + th + pad_y + 2],
        radius=6,
        fill=(8, 10, 15, min(232, alpha)),
        outline=(*accent_rgb, min(210, alpha)),
        width=1,
    )
    draw.text((x, y - 1), text, fill=(*text_rgb, min(252, alpha + 18)), font=font)


def _draw_hero_lockup(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    eyebrow: str,
    title: str,
    subtitle: str,
    hook: tuple[int, int, int],
    subj: tuple[int, int, int],
    reveal_a: int,
    title_size: int = 62,
    with_backing: bool = True,
) -> None:
    f_eyebrow = _load_font(22, serif=False)
    f_title = _load_font(title_size, serif=True)
    f_sub = _load_font(25, serif=False)

    max_right = x + 620
    if title:
        max_right = max(max_right, x + draw.textbbox((0, 0), title, font=f_title)[2])
    if subtitle:
        max_right = max(max_right, x + draw.textbbox((0, 0), subtitle, font=f_sub)[2])
    box_h = 152 if subtitle else 112
    if with_backing:
        draw.rounded_rectangle(
            [x - 24, y - 18, min(1820, max_right + 28), y + box_h],
            radius=12,
            fill=(7, 9, 14, int(reveal_a * 0.72)),
        )
    draw.line([(x, y + 32), (x + 116, y + 32)], fill=(*hook, reveal_a), width=4)
    if eyebrow:
        draw.text((x, y), eyebrow, fill=(*hook, reveal_a), font=f_eyebrow)
    if title:
        draw.text((x + 2, y + 46), title, fill=(0, 0, 0, int(reveal_a * 0.65)), font=f_title)
        draw.text((x, y + 44), title, fill=(*subj, reveal_a), font=f_title)
    if subtitle:
        draw.text((x, y + 44 + title_size + 14), subtitle, fill=(*subj, int(reveal_a * 0.90)), font=f_sub)


def _build_atmospheric_stage(
    w: int,
    h: int,
    mood: tuple[int, int, int],
    hook: tuple[int, int, int],
    progress: float,
    band_alpha: int = 18,
) -> Image.Image:
    """Subtle non-static atmospheric background using proper RGBA alpha_composite."""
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

    poly2 = [
        (int(w * 0.77) + shift, 0),
        (int(w * 0.83) + shift, 0),
        (int(w * 0.59) + shift, h),
        (int(w * 0.53) + shift, h),
    ]
    od.polygon(poly2, fill=(*hook, max(1, alpha // 2)))

    return Image.alpha_composite(base, overlay)


def _fit_panel(img: Image.Image, pw: int, ph: int, zoom: float = 1.0, fx: float = 0.5, fy: float = 0.5) -> Image.Image:
    return _crop_with_drift(img.convert("RGB"), pw, ph, zoom=zoom, fx=fx, fy=fy)


def _paste_framed_card(
    canvas: Image.Image,
    plate: Image.Image,
    box: tuple[int, int, int, int],
    accent: tuple[int, int, int],
    label: str = "",
    font: Any = None,
    zoom: float = 1.02,
    fx: float = 0.5,
    fy: float = 0.5,
) -> None:
    x0, y0, x1, y1 = box
    pw, ph = max(20, x1 - x0), max(20, y1 - y0)
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x0 + 8, y0 + 10, x1 + 8, y1 + 10], radius=10, fill=(0, 0, 0, 145))
    canvas.alpha_composite(shadow)

    fitted = _fit_panel(plate, pw, ph, zoom=zoom, fx=fx, fy=fy)
    canvas.paste(fitted, (x0, y0))
    od = ImageDraw.Draw(canvas)
    od.rectangle([x0, y0, x1, y1], outline=(*accent, 210), width=2)
    if label and font is not None:
        _draw_pill_label(od, (x0 + 16, y1 - 44), label.upper(), accent, (240, 244, 248), font)



def truncate_words(text: str, max_chars: int, *, ellipsis: str = "") -> str:
    """Truncate text strictly on word boundaries so mid-word slicing never occurs."""
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= max_chars:
        return cleaned
    limit = max(1, max_chars - len(ellipsis))
    words = cleaned.split(" ")
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if len(cand) <= limit:
            out = cand
        else:
            break
    if not out:
        # Single word longer than limit: return whole word rather than cutting mid-word
        return cleaned
    return f"{out}{ellipsis}" if ellipsis and len(out) < len(cleaned) else out


def wrap_words(text: str, max_chars_per_line: int, max_lines: int = 2) -> list[str]:
    """Wrap text on word boundaries up to max_lines."""
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        return []
    words = cleaned.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars_per_line:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    return lines
            cur = w
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines



def _build_animated_schematic_stage(
    width: int,
    height: int,
    mood: tuple[int, int, int],
    hook: tuple[int, int, int],
    subj: tuple[int, int, int],
    progress: float,
) -> Image.Image:
    """Render a clean, continuously animated procedural technical schematic for asset-free shots."""
    stage = _build_atmospheric_stage(width, height, mood, hook, progress, band_alpha=18)
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    p = max(0.0, min(1.0, float(progress)))

    # Parallax coordinate grid
    gx_shift = int(p * 72) % 120
    gy_shift = int(p * 36) % 120
    for gx in range(gx_shift, width, 120):
        d.line([(gx, 0), (gx, height)], fill=(*subj, 18), width=1)
    for gy in range(gy_shift, height, 120):
        d.line([(0, gy), (width, gy)], fill=(*subj, 18), width=1)

    # Rotating concentric precision rings & radial ticks (right-balanced for hero text clearance)
    cx, cy = int(width * 0.68), int(height * 0.50)
    base_ang = p * math.pi * 0.85
    for idx, (rad, speed, alpha) in enumerate(((165, 1.0, 95), (255, -0.65, 72), (350, 0.35, 48))):
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(*hook, alpha), width=2 if idx == 0 else 1)
        n_ticks = 12 + idx * 6
        for t in range(n_ticks):
            ang = base_ang * speed + (2.0 * math.pi * t / n_ticks)
            r0 = rad - (12 if t % 3 == 0 else 6)
            r1 = rad + (8 if t % 3 == 0 else 4)
            x0, y0 = int(cx + math.cos(ang) * r0), int(cy + math.sin(ang) * r0)
            x1, y1 = int(cx + math.cos(ang) * r1), int(cy + math.sin(ang) * r1)
            d.line([(x0, y0), (x1, y1)], fill=(*hook, alpha + 35), width=2 if t % 3 == 0 else 1)

    # Orbiting indicator dot along middle ring
    orb_a = base_ang * 1.4
    ox, oy = int(cx + math.cos(orb_a) * 255), int(cy + math.sin(orb_a) * 255)
    d.ellipse([ox - 8, oy - 8, ox + 8, oy + 8], fill=(*hook, 225), outline=(255, 255, 255, 220), width=2)

    # Sweeping vertical scan hairline across the schematic
    sx = int(width * (0.12 + 0.76 * p))
    d.line([(sx, 96), (sx, height - 120)], fill=(*hook, 42), width=2)
    return Image.alpha_composite(stage, ov)


def _safe_pill_y(base_y: int, has_top_badge: bool, badge_bottom_y: int = 86) -> int:
    """Ensure secondary section pills never collide with the top-left attribution badge."""
    return max(base_y, badge_bottom_y + 12) if has_top_badge else base_y




def render_semantic_action_frame(
    *,
    visual_action: dict[str, Any],
    spec: dict[str, Any],
    color_system: dict[str, str],
    progress: float,
    width: int = 1920,
    height: int = 1080,
    primary_plate: Image.Image | None = None,
    secondary_plates: list[Image.Image] | None = None,
    return_metadata: bool = False,
) -> Any:
    """Phase 3.10 unified semantic action frame renderer (CPU-only)."""
    from .kinetic_typography import (
        draw_cutout_stamp,
        draw_evidence_badge,
        draw_focus_word_dim,
        draw_highlight_sweep,
        draw_mask_reveal_text,
        draw_number_counter,
        draw_tracking_compress_text,
    )
    from .motion_primitives import (
        compose_layered_parallax,
        draw_before_after_wipe,
        draw_diagram_assembly,
        draw_map_route_frame,
        draw_mechanical_cutaway,
        draw_scale_transition,
        draw_spotlight_tracking,
        draw_timeline_construction,
        make_studio_canvas,
    )

    p = max(0.0, min(1.0, float(progress)))
    mood = _hex_rgb(color_system.get("mood_60", "#0C1018"), (12, 16, 24))
    subj = _hex_rgb(color_system.get("subject_30", "#E8EDF2"), (232, 237, 242))
    hook = _hex_rgb(color_system.get("hook_10", "#E8B956"), (232, 185, 86))
    teal = (86, 192, 204)

    action_type = str(visual_action.get("action_type") or "contextual_parallax_examine")
    params = dict(visual_action.get("params") or {})
    disclosure = str(visual_action.get("reconstruction_disclosure") or "VERIFIED EVIDENCE")
    eyebrow = str(spec.get("eyebrow") or params.get("subject") or "").upper()[:42]
    title = str(spec.get("title") or "").strip()[:54]
    text_boxes: list[dict[str, Any]] = []

    if action_type == "map_route_animation":
        canvas = draw_map_route_frame(
            width, height,
            waypoints=params.get("waypoints") or [],
            map_bounds=params.get("map_bounds") or {"min_lat": 30.0, "max_lat": 46.0, "min_lon": 0.0, "max_lon": 30.0},
            progress=p,
            accent_rgb=hook,
            coastline_polygons=params.get("coastline_polygons") or spec.get("coastline_polygons"),
            route_label=str(params.get("route_label") or title),
        )
    elif action_type == "mechanical_cutaway_motion":
        canvas = draw_mechanical_cutaway(
            width, height,
            components=params.get("components") or [],
            progress=p,
            accent_rgb=hook,
            teal_rgb=teal,
            base_rgb=mood,
        )
    elif action_type == "diagram_progressive_assembly":
        canvas = draw_diagram_assembly(
            width, height,
            nodes=params.get("nodes") or [],
            edges=params.get("edges") or [],
            progress=p,
            accent_rgb=hook,
            teal_rgb=teal,
        )
    elif action_type == "timeline_event_build":
        canvas = draw_timeline_construction(
            width, height,
            events=params.get("timeline_events") or [],
            progress=p,
            accent_rgb=hook,
        )
    elif action_type == "data_counter_scale":
        scale_items = params.get("scale_items") or []
        q = params.get("quantity") or {}
        if scale_items:
            canvas = draw_scale_transition(
                width, height,
                scale_items=scale_items,
                progress=p,
                accent_rgb=hook,
                secondary_rgb=teal,
                unit=str(q.get("unit") or ""),
            )
        else:
            canvas = make_studio_canvas(width, height, base_rgb=mood, accent_rgb=hook)
        if q.get("value") is not None and q.get("unit"):
            tb_num = draw_number_counter(
                canvas,
                target_value=float(q["value"]),
                unit=str(q["unit"]),
                x=int(width * 0.07),
                y=int(height * 0.16),
                progress=min(1.0, p * 1.15),
                font_size=max(42, int(height * 0.078)),
                color=hook,
                decimals=1 if (float(q["value"]) % 1.0 != 0.0) else 0,
            )
            text_boxes.append(tb_num)
    elif action_type == "split_before_after_compare" and primary_plate is not None and secondary_plates:
        before_im = _crop_with_drift(primary_plate.convert("RGB"), width, height, 1.04)
        after_im = _crop_with_drift(secondary_plates[0].convert("RGB"), width, height, 1.04)
        canvas = draw_before_after_wipe(before_im, after_im, p, accent_rgb=hook)
    elif action_type == "archival_examine_reconstruct" and primary_plate is not None:
        base_im = _crop_with_drift(primary_plate.convert("RGB"), width, height, 1.06 + 0.05 * p)
        fx = 0.35 + 0.30 * p
        fy = 0.45 + 0.08 * math.sin(p * math.pi)
        canvas = draw_spotlight_tracking(base_im.convert("RGBA"), fx, fy, ring_color=hook)
    else:
        if primary_plate is not None:
            canvas = compose_layered_parallax(width, height, primary_plate, p)
        else:
            canvas = make_studio_canvas(width, height, base_rgb=mood, accent_rgb=hook)

    # Suppress duplicate top-left title overlays when semantic plate already embeds its own title
    has_embedded_title = bool(spec.get("has_embedded_title"))
    if has_embedded_title and action_type in {"contextual_parallax_examine", "archival_examine_reconstruct"}:
        eyebrow = ""
        title = ""

    # Adaptive dark top scrim so light editorial typography stays legible over bright archival imagery
    if (eyebrow or title) and action_type != "data_counter_scale":
        _top_band = canvas.convert("L").crop((0, 0, width, max(1, int(height * 0.24))))
        from PIL import ImageStat as _ImageStat
        _top_lum = float(_ImageStat.Stat(_top_band).mean[0])
        if _top_lum > 118.0:
            _scrim_str = min(0.85, 0.35 + ((_top_lum - 118.0) / 137.0) * 0.50)
            canvas = _apply_vignette_rgba(canvas, strength=_scrim_str).convert("RGB")

    # Restrained kinetic typography strictly inside safe area
    if eyebrow and action_type != "data_counter_scale":
        text_boxes.append(
            draw_tracking_compress_text(
                canvas, eyebrow, int(width * 0.07), int(height * 0.068),
                progress=min(1.0, p * 2.2), font_size=max(14, int(height * 0.024)), color=hook,
            )
        )
    if title and action_type not in {"data_counter_scale"}:
        text_boxes.append(
            draw_mask_reveal_text(
                canvas, title, int(width * 0.07), int(height * 0.105),
                progress=min(1.0, p * 2.0), font_size=max(26, int(height * 0.048)), color=subj,
                max_width=int(width * 0.62),
            )
        )
    elif title and action_type == "data_counter_scale":
        text_boxes.append(
            draw_highlight_sweep(
                canvas, title, int(width * 0.07), int(height * 0.74),
                progress=min(1.0, p * 1.8), font_size=max(22, int(height * 0.036)),
                text_color=subj, highlight_rgb=hook,
            )
        )

    # Optional stamp when explicitly requested
    if spec.get("stamp_label"):
        text_boxes.append(
            draw_cutout_stamp(
                canvas, str(spec["stamp_label"]),
                int(width * 0.84), int(height * 0.74),
                progress=max(0.0, (p - 0.15) / 0.35),
                accent_rgb=hook, font_size=max(14, int(height * 0.024)),
            )
        )

    # Optional focus-word emphasis phrase
    if spec.get("focus_phrase"):
        words = str(spec["focus_phrase"]).split()[:6]
        if words:
            text_boxes.append(
                draw_focus_word_dim(
                    canvas, words, int(spec.get("focus_index", 0)) % len(words),
                    int(width * 0.07), int(height * 0.74),
                    progress=min(1.0, p * 1.6), font_size=max(20, int(height * 0.034)),
                    bright_rgb=subj, accent_rgb=hook,
                )
            )

    # Mandatory evidence/reconstruction disclosure badge
    text_boxes.append(draw_evidence_badge(canvas, disclosure, width, height, accent_rgb=hook))

    rgb = canvas.convert("RGB")
    if return_metadata:
        return rgb, {"text_boxes": text_boxes, "action_type": action_type, "disclosure": disclosure}
    return rgb


def render_editorial_shot(
    *,
    treatment: str,
    motion_profile: str,
    spec: dict[str, Any],
    color_system: dict[str, str],
    progress: float,
    width: int = 1920,
    height: int = 1080,
    primary_plate: Image.Image | None = None,
    secondary_plates: list[Image.Image] | None = None,
    focal_point: tuple[float, float] = (0.5, 0.5),
    caption: str = "",
) -> Image.Image:
    """Render one frame using any of the 12 distinct documentary editorial treatments."""
    if isinstance(spec.get("visual_action"), dict):
        return render_semantic_action_frame(
            visual_action=spec["visual_action"],
            spec=spec,
            color_system=color_system,
            progress=progress,
            width=width,
            height=height,
            primary_plate=primary_plate,
            secondary_plates=secondary_plates,
        )
    p = max(0.0, min(1.0, progress))
    mood = _hex_rgb(color_system.get("mood_60", "#0C1018"), (12, 16, 24))
    subj = _hex_rgb(color_system.get("subject_30", "#E8EDF2"), (232, 237, 242))
    hook = _hex_rgb(color_system.get("hook_10", "#38BDF8"), (56, 189, 248))
    sec = [im.convert("RGB") for im in (secondary_plates or []) if im is not None]

    f_small = _load_font(22, serif=False)
    f_tiny = _load_font(18, serif=False)
    f_med = _load_font(28, serif=False)

    eyebrow = str(spec.get("eyebrow", "")).upper()
    title = str(spec.get("title", "")).upper()
    subtitle = str(spec.get("subtitle", ""))
    badge = str(spec.get("source_badge", "")).upper()

    reveal_a = int(min(1.0, p / 0.16 + 0.42) * 255)
    oy = int((1.0 - min(1.0, p / 0.22)) * 18)

    # Smooth base stage
    zoom, fx, fy = _motion_params(motion_profile, p, focal_point)
    if primary_plate is not None:
        base_rgb = _crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=zoom, fx=fx, fy=fy)
        base_rgb = ImageEnhance.Contrast(base_rgb).enhance(1.06)
        canvas = _apply_vignette_rgba(base_rgb, strength=0.50)
    else:
        canvas = _build_atmospheric_stage(width, height, mood, hook, p)

    # Treatment-specific distinct visual composition
    if treatment == "detail_closeup_crop" and primary_plate is not None:
        macro_zoom = 1.38 + 0.22 * p
        base_rgb = _crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=macro_zoom, fx=fx, fy=fy)
        canvas = _apply_radial_spotlight(ImageEnhance.Contrast(base_rgb).enhance(1.10), 0.5, 0.48, strength=0.58)
        od = ImageDraw.Draw(canvas)
        rx, ry = int(width * 0.50), int(height * 0.47)
        rad = int(115 - 18 * math.sin(p * math.pi))
        od.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], outline=(*hook, 210), width=2)
        od.line([(rx - rad - 36, ry), (rx - rad + 12, ry)], fill=(*hook, 210), width=2)
        od.line([(rx + rad - 12, ry), (rx + rad + 36, ry)], fill=(*hook, 210), width=2)
        od.line([(rx + rad, ry - 48), (rx + rad + 110, ry - 92)], fill=(*hook, 220), width=2)
        _draw_pill_label(od, (max(80, rx - rad - 330), max(110, ry - rad - 54)), f"DETAIL FOCUS · {truncate_words(eyebrow, 26)}", hook, subj, f_tiny)

    elif treatment == "layered_parallax" and primary_plate is not None:
        bg_blur = _crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=1.18 + 0.04 * p, fx=0.5 - 0.05 * p, fy=0.5)
        bg_blur = bg_blur.filter(ImageFilter.GaussianBlur(radius=18))
        bg_blur = ImageEnhance.Brightness(bg_blur).enhance(0.45)
        canvas = _apply_vignette_rgba(bg_blur, strength=0.45)
        shift_x = int((p - 0.5) * 44)
        card_box = (int(width * 0.14) + shift_x, 128, int(width * 0.86) + shift_x, height - 165)
        _paste_framed_card(canvas, primary_plate, card_box, hook, truncate_words(title, 42), f_tiny, zoom=1.02 + 0.08 * p, fx=0.48 + 0.04 * p)

    elif treatment == "document_examination" and primary_plate is not None:
        canvas = _build_atmospheric_stage(width, height, mood, hook, p, band_alpha=14)
        doc_box = (int(width * 0.24), 108, int(width * 0.76), height - 150)
        _paste_framed_card(canvas, primary_plate, doc_box, hook, "ARCHIVAL RECORD", f_tiny, zoom=1.02 + 0.08 * p, fy=0.47 + 0.06 * p)
        # Moving amber/cyan optical scan bar across the document plate
        scan_y = int(doc_box[1] + 20 + (doc_box[3] - doc_box[1] - 40) * p)
        scan_ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scan_ov)
        sd.rectangle([doc_box[0] + 2, scan_y - 24, doc_box[2] - 2, scan_y + 24], fill=(*hook, 42))
        sd.line([(doc_box[0] + 2, scan_y), (doc_box[2] - 2, scan_y)], fill=(*hook, 225), width=3)
        canvas = Image.alpha_composite(canvas, scan_ov)

    elif treatment == "split_screen_compare" and primary_plate is not None and sec:
        canvas = Image.new("RGBA", (width, height), (*mood, 255))
        half_w = width // 2
        left_im = _fit_panel(primary_plate, half_w - 6, height, zoom=1.06 + 0.06 * p, fx=0.5, fy=0.48)
        right_im = _fit_panel(sec[0], half_w - 6, height, zoom=1.10 - 0.05 * p, fx=0.5, fy=0.50)
        canvas.paste(left_im, (0, 0))
        canvas.paste(right_im, (half_w + 6, 0))
        canvas = _apply_vignette_rgba(canvas, strength=0.42)
        od = ImageDraw.Draw(canvas)
        div_y = int(height * min(1.0, p * 1.4))
        od.line([(half_w, 0), (half_w, div_y)], fill=(*hook, 240), width=4)
        _draw_pill_label(od, (60, 112), "SOURCE A · PRIMARY", hook, subj, f_small)
        _draw_pill_label(od, (half_w + 48, 112), "SOURCE B · COMPARE", hook, subj, f_small)

    elif treatment == "multi_image_evidence" and primary_plate is not None and len(sec) >= 2:
        canvas = _build_atmospheric_stage(width, height, mood, hook, p, band_alpha=15)
        panels = [
            (primary_plate, (90, 165, 650, 815), "EXHIBIT 01"),
            (sec[0], (680, 130, 1240, 840), "EXHIBIT 02"),
            (sec[1], (1270, 165, 1830, 815), "EXHIBIT 03"),
        ]
        for idx, (im, box, lbl) in enumerate(panels):
            if p >= idx * 0.14:
                _paste_framed_card(canvas, im, box, hook, lbl, f_tiny, zoom=1.02 + 0.08 * p, fx=0.47 + 0.06 * p)
        od = ImageDraw.Draw(canvas)
        _draw_pill_label(od, (90, _safe_pill_y(104, bool(badge))), f"EVIDENCE BOARD · {truncate_words(eyebrow, 38)}", hook, subj, f_small)

    elif treatment == "map_route_overlay":
        if primary_plate is not None:
            dim = ImageEnhance.Brightness(_crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=1.06 + 0.05 * p)).enhance(0.42)
            canvas = _apply_vignette_rgba(dim, strength=0.52)
        else:
            canvas = _build_atmospheric_stage(width, height, mood, hook, p, band_alpha=16)
        od = ImageDraw.Draw(canvas)
        # Subtle latitude/longitude grid overlay
        for gx in range(180, width, 240):
            od.line([(gx, 120), (gx, height - 150)], fill=(*subj, 26), width=1)
        for gy in range(180, height - 120, 180):
            od.line([(100, gy), (width - 100, gy)], fill=(*subj, 26), width=1)

        route_pts = [
            (260, 700, truncate_words(eyebrow or "ORIGIN", 26)),
            (940, 480, truncate_words(title or "KEY SITE", 26)),
            (1600, 280, "EVIDENCE ARCHIVE"),
        ]
        labels = spec.get("map_labels") or []
        if len(labels) >= 2:
            route_pts = [
                (int(float(l.get("x", 0.2 + i * 0.15)) * width), int(float(l.get("y", 0.7 - i * 0.1)) * height), str(l.get("text", "")).upper())
                for i, l in enumerate(labels[:5])
            ]
        # Draw full faint route and animated bright progress arc
        for i in range(len(route_pts) - 1):
            od.line([(route_pts[i][0], route_pts[i][1]), (route_pts[i + 1][0], route_pts[i + 1][1])], fill=(*subj, 95), width=3)
        prog_f = p * (len(route_pts) - 1)
        full_segs = int(prog_f)
        for i in range(min(full_segs, len(route_pts) - 1)):
            od.line([(route_pts[i][0], route_pts[i][1]), (route_pts[i + 1][0], route_pts[i + 1][1])], fill=(*hook, 240), width=5)
        if full_segs < len(route_pts) - 1:
            t = prog_f - full_segs
            x0, y0, _ = route_pts[full_segs]
            x1, y1, _ = route_pts[full_segs + 1]
            px_m, py_m = int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t)
            od.line([(x0, y0), (px_m, py_m)], fill=(*hook, 245), width=5)
            od.ellipse([px_m - 12, py_m - 12, px_m + 12, py_m + 12], fill=(*hook, 255), outline=(255, 255, 255, 255), width=2)
        for i, (rx, ry, rlbl) in enumerate(route_pts):
            lit = prog_f >= i - 0.05
            od.ellipse([rx - 8, ry - 8, rx + 8, ry + 8], fill=(*(hook if lit else subj), 245 if lit else 135))
            _draw_pill_label(od, (rx - 60, ry + 18), rlbl, hook if lit else subj, subj, f_tiny, alpha=225 if lit else 155)
        _draw_pill_label(od, (92, _safe_pill_y(108, bool(badge))), f"TRAJECTORY · {truncate_words(eyebrow, 38)}", hook, subj, f_small)

    elif treatment == "timeline_construction":
        if primary_plate is not None:
            dim = ImageEnhance.Brightness(_crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=1.08 + 0.04 * p)).enhance(0.40)
            canvas = _apply_vignette_rgba(dim, strength=0.52)
        else:
            canvas = _build_animated_schematic_stage(width, height, mood, hook, subj, p)
        od = ImageDraw.Draw(canvas)
        _draw_hero_lockup(od, 110, _safe_pill_y(116, bool(badge)) + oy, eyebrow, title, "", hook, subj, reveal_a, title_size=56, with_backing=True)
        milestones = spec.get("milestones") or [
            {"label": "PHASE 01", "title": truncate_words(eyebrow or "CONTEXT", 24), "detail": "Primary evidence", "pos": 0.18},
            {"label": "PHASE 02", "title": truncate_words(title or "ANALYSIS", 24), "detail": "Verified source", "pos": 0.50},
            {"label": "PHASE 03", "title": "LEGACY", "detail": truncate_words(subtitle or "Historical impact", 26), "pos": 0.82},
        ]
        y_line = 520
        od.line([(120, y_line), (width - 120, y_line)], fill=(*subj, 95), width=4)
        active_x = int(120 + (width - 240) * p)
        od.line([(120, y_line), (active_x, y_line)], fill=(*hook, 245), width=6)
        for idx, m in enumerate(milestones[:4]):
            frac = float(m.get("pos", (idx + 0.5) / max(1, len(milestones))))
            mx = int(120 + (width - 240) * frac)
            lit = p >= frac * 0.82
            col = hook if lit else subj
            od.ellipse([mx - 12, y_line - 12, mx + 12, y_line + 12], fill=(*col, 250 if lit else 145))
            _draw_pill_label(od, (mx - 42, y_line - 64), str(m.get("label", "")), col, subj, f_small, alpha=230 if lit else 155)
            _draw_pill_label(od, (mx - 86, y_line + 26), str(m.get("title", "")), col, subj, f_small, alpha=225 if lit else 145)
            if m.get("detail"):
                _draw_pill_label(od, (mx - 86, y_line + 72), str(m.get("detail", "")), hook if lit else subj, subj, f_tiny, alpha=205 if lit else 125)

    elif treatment == "diagram_assembly" and primary_plate is not None:
        canvas = _build_atmospheric_stage(width, height, mood, hook, p, band_alpha=14)
        left_box = (84, 158, 1140, height - 165)
        _paste_framed_card(canvas, primary_plate, left_box, hook, "TECHNICAL PLATE", f_tiny, zoom=1.03 + 0.11 * p, fx=0.46 + 0.08 * p, fy=0.48 + 0.04 * p)
        od = ImageDraw.Draw(canvas)
        _draw_pill_label(od, (84, _safe_pill_y(104, bool(badge))), f"ANATOMY · {truncate_words(eyebrow, 36)}", hook, subj, f_small)
        excerpt_short = str(spec.get("beat_excerpt", subtitle or title)).strip()
        cards = spec.get("cards") or [
            {"heading": truncate_words(eyebrow or "PRIMARY EXHIBIT", 28), "body": truncate_words(title or "Verified archival exhibit", 48)},
            {"heading": "EVIDENCE NOTE", "body": truncate_words(subtitle or excerpt_short, 48)},
            {"heading": "SOURCE RECORD", "body": truncate_words(badge or "Verified public archive", 48)},
        ]
        for i, card in enumerate(cards[:3]):
            if p < i * 0.16:
                continue
            sx = int((1.0 - min(1.0, (p - i * 0.16) / 0.18)) * 50)
            x0, y0 = 1190 + sx, 170 + i * 224
            od.rounded_rectangle([x0, y0, 1835 + sx, y0 + 186], radius=12, fill=(11, 15, 22, 232), outline=(*hook, 195), width=2)
            od.line([(1140, y0 + 93), (x0, y0 + 93)], fill=(*hook, 190), width=2)
            od.text((x0 + 28, y0 + 30), str(card.get("heading", "")).upper(), fill=(*hook, 250), font=f_med)
            od.text((x0 + 28, y0 + 82), str(card.get("body", "")), fill=(*subj, 235), font=f_small)

    elif treatment == "annotated_evidence" and primary_plate is not None:
        base_rgb = _crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=1.08 + 0.05 * p, fx=fx, fy=fy)
        canvas = _apply_vignette_rgba(ImageEnhance.Brightness(base_rgb).enhance(0.84), strength=0.52)
        od = ImageDraw.Draw(canvas)
        callouts = spec.get("callouts") or [
            {"x": 0.12, "y": 0.24, "label": "Evidence Note", "detail": truncate_words(eyebrow, 36)},
            {"x": 0.62, "y": 0.56, "label": "Key Observation", "detail": truncate_words(title, 36)},
        ]
        for idx, c in enumerate(callouts[:4]):
            if p < idx * 0.15:
                continue
            cx = int(float(c.get("x", 0.12 + idx * 0.2)) * width)
            cy = int(float(c.get("y", 0.25 + (idx % 2) * 0.25)) * height)
            cx = max(60, min(width - 390, cx))
            cy = max(110, min(height - 230, cy))
            od.rounded_rectangle([cx, cy, cx + 340, cy + 92], radius=8, fill=(8, 11, 17, 230), outline=(*hook, 225), width=2)
            od.text((cx + 18, cy + 16), str(c.get("label", "")).upper(), fill=(*hook, 252), font=f_small)
            od.text((cx + 18, cy + 50), str(c.get("detail", "")), fill=(*subj, 238), font=f_tiny)

    elif treatment == "subject_spotlight" and primary_plate is not None:
        base_rgb = _crop_with_drift(primary_plate.convert("RGB"), width, height, zoom=zoom, fx=fx, fy=fy)
        canvas = _apply_radial_spotlight(ImageEnhance.Contrast(base_rgb).enhance(1.08), fx, fy, strength=0.72)
        od = ImageDraw.Draw(canvas)
        _draw_hero_lockup(od, 92, 146 + oy, eyebrow, title, subtitle, hook, subj, reveal_a, title_size=64, with_backing=True)

    elif treatment == "contextual_wipe" and primary_plate is not None and sec:
        prev_im = _fit_panel(sec[0], width, height, zoom=1.08)
        curr_im = _fit_panel(primary_plate, width, height, zoom=1.04 + 0.06 * p, fx=fx, fy=fy)
        wipe_x = int(width * min(1.0, max(0.05, p * 1.15)))
        comp = prev_im.copy()
        comp.paste(curr_im.crop((0, 0, wipe_x, height)), (0, 0))
        canvas = _apply_vignette_rgba(comp, strength=0.45)
        od = ImageDraw.Draw(canvas)
        od.line([(wipe_x, 0), (wipe_x, height)], fill=(*hook, 240), width=4)
        _draw_pill_label(od, (92, _safe_pill_y(116, bool(badge))), f"TRANSITION · {truncate_words(title, 40)}", hook, subj, f_small)

    else:
        # full_frame_archival default with smooth gradient scrim + backed hero lockup
        od = ImageDraw.Draw(canvas)
        _draw_hero_lockup(od, 92, 146 + oy, eyebrow, title, subtitle, hook, subj, reveal_a, title_size=66, with_backing=True)

    # Final attribution badge + caption layer strictly outside camera transform
    text_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)
    effective_badge = badge if primary_plate is not None else "SCHEMATIC RECONSTRUCTION"
    if effective_badge:
        _draw_pill_label(td, (44, 34), truncate_words(effective_badge, 72), hook, subj, f_tiny, alpha=220)
    _draw_caption_bar(td, width, height, caption, subj)
    return Image.alpha_composite(canvas, text_layer).convert("RGB")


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
    """Backward-compatible wrapper mapping legacy renderer names to editorial treatments."""
    mapping = {
        "historical_environment": "full_frame_archival",
        "cosmic_diagram": "subject_spotlight",
        "scientific_diagram": "diagram_assembly",
        "kinetic_thesis": "timeline_construction",
        "data_timeline": "timeline_construction",
        "geographic_theater": "map_route_overlay",
        "architectural_cutaway": "annotated_evidence",
    }
    return render_editorial_shot(
        treatment=mapping.get(renderer, "full_frame_archival"),
        motion_profile="push_in",
        spec=spec,
        color_system=color_system,
        progress=progress,
        width=width,
        height=height,
        primary_plate=raw_plate,
        caption=caption,
    )
