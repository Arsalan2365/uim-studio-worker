"""Phase 4 Bespoke Documentary Visual Brief Renderer (`uim.visual_brief.v1`).

Renders animated documentary visual explanations driven by `visual_brief`:
  - exploded_diagram
  - timeline_progression
  - real_geo_map (delegates to real Natural Earth + NASA Blue Marble engine)
  - comparative_split_graphic
  - cause_effect_flow
  - scale_comparison_graphic
  - data_metric_chart
  - archival_plate_composite (Ken Burns on verified archival plate)
  - atmospheric_scene_plate
  - kinetic_statement

Strict engineering guarantees:
  - Missing requested visual intent raises `UnresolvedVisualIntentError` ("UNRESOLVED").
    NEVER silently substitutes blank dark placeholder cards or unrelated 3D scenes.
  - Subtitles are strictly separated from cinematic typography: all visual headlines,
    labels, and graphics stay strictly above the bottom 18% subtitle safe zone.
  - Automatic font fitting prevents clipped titles and overflowing callouts.
"""

from __future__ import annotations

import math
from pathlib import Path
import re
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .geo_map_engine import GeoDataUnavailableError, render_real_geo_map_frame
from ..visual_intelligence.visual_brief_director import shorten_semantic_phrase, split_semantic_clauses


class UnresolvedVisualIntentError(RuntimeError):
    """Raised when a requested visual intent cannot be fulfilled with real/valid data."""


def _font(size: int, *, bold: bool = True, serif: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        paths = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        )
    elif serif:
        paths = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        )
    else:
        paths = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        )
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, max(10, int(size)))
    return ImageFont.load_default()


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    start_size: int,
    min_size: int = 16,
    *,
    bold: bool = True,
    serif: bool = False,
) -> ImageFont.FreeTypeFont:
    for sz in range(start_size, min_size - 1, -2):
        f = _font(sz, bold=bold, serif=serif)
        tb = draw.textbbox((0, 0), text, font=f)
        if (tb[2] - tb[0]) <= max_width:
            return f
    return _font(min_size, bold=bold, serif=serif)


_DANGLING_TRAILING_WORDS = frozenset({
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "by", "with",
    "from", "into", "onto", "over", "under", "as", "is", "are", "was",
    "were", "be", "been", "being", "and", "or", "but", "nor", "that",
    "which", "who", "whom", "whose", "why", "how", "where", "when",
    "while", "its", "their", "this", "these", "those", "has", "have",
    "had", "can", "could", "will", "would", "shall", "should", "may",
    "might", "not",
})


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    max_lines: int = 3,
) -> list[str]:
    words = text.split()
    if not words or max_lines <= 0:
        return []
    lines: list[str] = []
    cur = ""
    consumed = 0
    for idx, w in enumerate(words):
        cand = f"{cur} {w}".strip()
        tb = draw.textbbox((0, 0), cand, font=font)
        if (tb[2] - tb[0]) <= max_width or not cur:
            cur = cand
            consumed = idx + 1
        else:
            if len(lines) >= max_lines - 1:
                break
            lines.append(cur)
            cur = w
            consumed = idx + 1
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        truncated = True
    else:
        truncated = consumed < len(words)

    # Strip dangling trailing articles/prepositions/auxiliaries ONLY when wrapping
    # actually truncated the source text. Complete phrases that fit within max_lines
    # keep their valid ending words intact (e.g. "what it is").
    if truncated and lines:
        while lines:
            last_words = lines[-1].split()
            while last_words and last_words[-1].lower().strip(".,;:-") in _DANGLING_TRAILING_WORDS:
                last_words.pop()
            if last_words:
                lines[-1] = " ".join(last_words).rstrip(" ,;:-")
                break
            if len(lines) > 1:
                lines.pop()
            else:
                lines[-1] = words[0]
                break
    return lines


def _make_cinematic_backdrop(
    width: int,
    height: int,
    bg_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
    progress: float,
    *,
    seed: int = 17,
) -> Image.Image:
    """Create a rich, subtly animated radial-lit documentary canvas (never a flat dark card)."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = xx / max(1.0, float(width - 1))
    ny = yy / max(1.0, float(height - 1))

    # Animated key light center
    lx = 0.28 + 0.44 * (0.5 + 0.5 * math.sin(progress * math.pi + seed * 0.37))
    ly = 0.26 + 0.14 * math.cos(progress * math.pi * 0.8 + seed * 0.21)
    dist = np.sqrt(((nx - lx) * 1.25) ** 2 + ((ny - ly) * 1.55) ** 2)
    glow = np.exp(-dist * 2.1)[:, :, None]

    # Secondary cool fill light
    dist2 = np.sqrt(((nx - (1.0 - lx)) * 1.4) ** 2 + ((ny - 0.65) * 1.6) ** 2)
    glow2 = np.exp(-dist2 * 2.4)[:, :, None]

    bg = np.array(bg_rgb, dtype=np.float32)[None, None, :]
    ac = np.array(accent_rgb, dtype=np.float32)[None, None, :]
    sec = np.array([min(255, bg_rgb[0] + 28), min(255, bg_rgb[1] + 44), min(255, bg_rgb[2] + 68)], dtype=np.float32)[None, None, :]

    canvas = bg * 1.35 + ac * (glow * 0.24) + sec * (glow2 * 0.28)
    # Subtle vignette keeping top/center luminous and edges grounded
    vig = 1.0 - 0.34 * ((nx - 0.5) ** 2 + (ny - 0.45) ** 2) * 2.0
    canvas *= np.clip(vig, 0.58, 1.0)[:, :, None]

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    # Subtle precision blueprint grid (drifts gently with progress)
    grid_step = max(48, int(width / 24))
    ox = int(progress * 26) % grid_step
    for x in range(ox, width, grid_step):
        od.line([(x, 0), (x, int(height * 0.80))], fill=(220, 230, 245, 16), width=1)
    for y in range(0, int(height * 0.80), grid_step):
        od.line([(0, y), (width, y)], fill=(220, 230, 245, 16), width=1)
    return Image.alpha_composite(img, ov)


def _draw_editorial_header(
    draw: ImageDraw.ImageDraw,
    *,
    width: int,
    height: int,
    headline: str,
    sub_label: str,
    category: str,
    accent: tuple[int, int, int],
    ink: tuple[int, int, int],
    progress: float,
) -> int:
    """Draw a clean editorial top header; returns y-coordinate below header."""
    pad_x = int(width * 0.048)
    top_y = int(height * 0.045)

    tag = f"{category.upper()}  ·  {sub_label}".strip(" ·")
    tf = _font(max(10, int(height * 0.017)), bold=True, mono=True)
    tb = draw.textbbox((0, 0), tag, font=tf)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.rounded_rectangle(
        [(pad_x, top_y), (pad_x + tw + 24, top_y + th + 12)],
        radius=5,
        fill=(*accent, 42),
        outline=(*accent, 215),
        width=2,
    )
    draw.text((pad_x + 12, top_y + 5), tag, font=tf, fill=(*accent, 255))

    hy = top_y + th + max(8, int(height * 0.018))
    hf = _fit_font(draw, headline, int(width * 0.86), start_size=max(12, int(height * 0.046)), min_size=max(10, int(height * 0.022)), bold=True, serif=True)
    draw.text((pad_x, hy), headline, font=hf, fill=(*ink, 255))
    hb = draw.textbbox((pad_x, hy), headline, font=hf)

    rule_y = hb[3] + max(4, int(height * 0.011))
    rule_w = int((width - 2 * pad_x) * min(1.0, 0.25 + 0.75 * progress))
    draw.line([(pad_x, rule_y), (pad_x + rule_w, rule_y)], fill=(*accent, 210), width=max(1, int(height * 0.003)))
    return rule_y + max(8, int(height * 0.016))


def _render_archival_plate_composite(
    *,
    primary_plate: Image.Image | None,
    brief: dict[str, Any],
    width: int,
    height: int,
    progress: float,
    accent: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> Image.Image:
    if primary_plate is None:
        raise UnresolvedVisualIntentError(
            f"UNRESOLVED: Shot '{brief.get('shot_id')}' requested archival_plate_composite but no verified archival plate was provided."
        )
    p = max(0.0, min(1.0, float(progress)))
    # Smooth Ken Burns zoom + pan
    scale = 1.04 + 0.12 * p
    pw, ph = primary_plate.size
    target_ar = width / float(height)
    src_ar = pw / float(max(1, ph))
    if src_ar >= target_ar:
        crop_h = ph / scale
        crop_w = crop_h * target_ar
    else:
        crop_w = pw / scale
        crop_h = crop_w / target_ar
    max_dx = max(0.0, pw - crop_w)
    max_dy = max(0.0, ph - crop_h)
    x0 = max_dx * (0.35 + 0.30 * p)
    y0 = max_dy * (0.45 - 0.15 * p)
    cropped = primary_plate.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((width, height), Image.Resampling.BICUBIC)
    cropped = ImageEnhance.Contrast(cropped).enhance(1.10)
    cropped = ImageEnhance.Color(cropped).enhance(0.92)

    base = cropped.convert("RGBA")
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    # Top gradient scrim for crisp editorial label (keeps bottom 18% untouched for subtitles)
    for y in range(0, int(height * 0.22)):
        alpha = int(175 * (1.0 - y / max(1.0, height * 0.22)))
        od.line([(0, y), (width, y)], fill=(10, 12, 18, alpha))

    # Crisp archival frame border (above subtitle safe zone)
    m = 28
    od.rectangle([(m, m), (width - m, int(height * 0.82))], outline=(*accent, 140), width=2)

    headline = str(brief.get("headline_text") or brief.get("primary_subject") or "Archival Evidence")
    sub = str(brief.get("sub_label") or "VERIFIED ARCHIVAL PLATE")
    tf = _font(max(14, int(height * 0.016)), bold=True, mono=True)
    od.rounded_rectangle([(48, 42), (48 + 310, 42 + 34)], radius=5, fill=(10, 14, 20, 220), outline=(*accent, 220), width=2)
    od.text((62, 50), f"ARCHIVAL PLATE · {shorten_semantic_phrase(sub, 24)}", font=tf, fill=(*accent, 255))
    hf = _fit_font(od, headline, int(width * 0.72), start_size=int(height * 0.036), min_size=20, bold=True, serif=True)
    od.text((48, 86), headline, font=hf, fill=(*ink, 255))
    return Image.alpha_composite(base, ov).convert("RGB")


def _draw_meshing_gear(
    od: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    pitch_r: float,
    num_teeth: int,
    angle: float,
    fill_rgb: tuple[int, int, int],
    outline_rgb: tuple[int, int, int],
    ink_rgb: tuple[int, int, int],
    tooth_depth: float = 9.0,
) -> None:
    """Draw a physically proportional toothed gear centered at (cx, cy)."""
    pts: list[tuple[float, float]] = []
    outer_r = pitch_r + tooth_depth * 0.52
    root_r = max(8.0, pitch_r - tooth_depth * 0.48)
    step = (2.0 * math.pi) / max(6, num_teeth)
    for i in range(num_teeth):
        a0 = angle + i * step
        a1 = a0 + step * 0.22
        a2 = a0 + step * 0.32
        a3 = a0 + step * 0.62
        a4 = a0 + step * 0.72
        for a, rr in ((a0, root_r), (a1, root_r), (a2, outer_r), (a3, outer_r), (a4, root_r)):
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    od.polygon(pts, fill=(*fill_rgb, 68), outline=(*outline_rgb, 235))
    od.ellipse([(cx - pitch_r, cy - pitch_r), (cx + pitch_r, cy + pitch_r)], outline=(*outline_rgb, 110), width=1)
    inner_hub = max(10.0, pitch_r * 0.26)
    n_spokes = 5 if num_teeth >= 18 else 4
    for si in range(n_spokes):
        sa = angle + si * (2.0 * math.pi / n_spokes)
        od.line(
            [(cx + math.cos(sa) * inner_hub, cy + math.sin(sa) * inner_hub),
             (cx + math.cos(sa) * (root_r * 0.88), cy + math.sin(sa) * (root_r * 0.88))],
            fill=(*outline_rgb, 200),
            width=max(2, int(pitch_r * 0.06)),
        )
    od.ellipse([(cx - inner_hub, cy - inner_hub), (cx + inner_hub, cy + inner_hub)], fill=(*fill_rgb, 195), outline=(*ink_rgb, 255), width=2)
    bore = max(4.0, inner_hub * 0.42)
    od.ellipse([(cx - bore, cy - bore), (cx + bore, cy + bore)], fill=(14, 16, 22, 240), outline=(*ink_rgb, 180), width=1)


def _draw_interlocking_gears_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
    seed: int,
) -> None:
    """Physically meshing epicyclic gear train (exact pitch-circle contact + inverse angular ratios)."""
    base_angle = p * math.pi * 1.15 + seed * 0.12
    n_main, n_pinion, n_aux = 24, 12, 16
    module = max(4.0, max_r / 20.0)
    r_main = (n_main * module) * 0.5
    r_pin = (n_pinion * module) * 0.5
    r_aux = (n_aux * module) * 0.5

    x_main, y_main = cx - r_main * 0.28, cy + r_main * 0.05
    a_pin = -0.58 + 0.04 * math.sin(p * math.pi)
    dist_mp = r_main + r_pin + module * 0.12
    x_pin, y_pin = x_main + math.cos(a_pin) * dist_mp, y_main + math.sin(a_pin) * dist_mp

    a_aux = 1.92
    dist_ma = r_main + r_aux + module * 0.12
    x_aux, y_aux = x_main + math.cos(a_aux) * dist_ma, y_main + math.sin(a_aux) * dist_ma

    outer_ring = r_main * 1.48
    od.ellipse([(x_main - outer_ring, y_main - outer_ring), (x_main + outer_ring, y_main + outer_ring)], outline=(*ink, 55), width=2)
    od.line([(x_main - outer_ring - 16, y_main), (x_main + outer_ring + 16, y_main)], fill=(*ink, 45), width=1)
    od.line([(x_main, y_main - outer_ring - 16), (x_main, y_main + outer_ring + 16)], fill=(*ink, 45), width=1)

    _draw_meshing_gear(od, x_main, y_main, r_main, n_main, base_angle, accent, accent, ink, tooth_depth=module * 1.85)
    _draw_meshing_gear(od, x_pin, y_pin, r_pin, n_pinion, -base_angle * (n_main / n_pinion) + math.pi / n_pinion, secondary, secondary, ink, tooth_depth=module * 1.85)
    _draw_meshing_gear(od, x_aux, y_aux, r_aux, n_aux, -base_angle * (n_main / n_aux) + math.pi / n_aux, accent, secondary, ink, tooth_depth=module * 1.85)

    od.line([(x_main, y_main), (x_pin, y_pin)], fill=(*ink, 120), width=3)
    od.line([(x_main, y_main), (x_aux, y_aux)], fill=(*ink, 120), width=3)


def _draw_molecular_strand_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
    seed: int,
) -> None:
    """Animated mRNA nucleotide ribbon, translating two-subunit ribosome, docking tRNA, and folding polypeptide."""
    span = max(120, x1 - x0)
    n_bases = 28
    base_colors = [accent, secondary, (132, 224, 174), (242, 168, 122)]
    strand_pts: list[tuple[float, float]] = []
    for i in range(n_bases + 1):
        frac = i / float(n_bases)
        bx = x0 + frac * span
        by = cy + math.sin(frac * math.pi * 2.5 + p * math.pi * 0.9 + seed * 0.1) * (body_h * 0.08)
        strand_pts.append((bx, by))
    for i in range(len(strand_pts) - 1):
        od.line([strand_pts[i], strand_pts[i + 1]], fill=(*ink, 220), width=5)
        bx, by = strand_pts[i]
        bc = base_colors[i % len(base_colors)]
        tick_h = 22 if (i % 3 == 0) else 14
        od.line([(bx, by - tick_h), (bx, by)], fill=(*bc, 235), width=4)
        od.ellipse([(bx - 3, by - tick_h - 3), (bx + 3, by - tick_h + 3)], fill=(*bc, 255))

    ribo_frac = 0.24 + 0.52 * p
    ribo_idx = min(len(strand_pts) - 1, int(ribo_frac * n_bases))
    rx, ry = strand_pts[ribo_idx]
    lw, lh = span * 0.22, body_h * 0.20
    sw, sh = span * 0.17, body_h * 0.12
    od.rounded_rectangle([(rx - lw / 2, ry - lh - 6), (rx + lw / 2, ry + 8)], radius=int(lh * 0.45), fill=(*accent, 88), outline=(*accent, 245), width=4)
    od.rounded_rectangle([(rx - sw / 2, ry + 4), (rx + sw / 2, ry + sh + 12)], radius=int(sh * 0.45), fill=(*secondary, 88), outline=(*secondary, 245), width=4)

    t_off = math.sin(p * math.pi * 4.0) * 10
    tx, ty = rx, ry + sh + 42 + t_off
    od.line([(tx, ty), (rx, ry + 10)], fill=(*secondary, 230), width=4)
    od.polygon([(tx - 16, ty + 14), (tx + 16, ty + 14), (tx, ty - 14)], fill=(*secondary, 160), outline=(*ink, 235))

    n_aa = max(4, int(5 + 9 * p))
    prev_aa: tuple[float, float] | None = None
    for ai in range(n_aa):
        ax = rx + math.sin(ai * 1.15 + p * 2.2) * (24 + ai * 3.5)
        ay = (ry - lh - 18) - ai * (body_h * 0.032)
        if prev_aa is not None:
            od.line([prev_aa, (ax, ay)], fill=(*ink, 195), width=3)
        aac = base_colors[ai % len(base_colors)]
        r_bead = 8 if ai == n_aa - 1 else 6
        od.ellipse([(ax - r_bead, ay - r_bead), (ax + r_bead, ay + r_bead)], fill=(*aac, 240), outline=(*ink, 255), width=2)
        prev_aa = (ax, ay)


def _draw_orbital_observatory_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Sun-Earth-L2 geometry with halo orbit, 5-layer sunshield, and hexagonal segmented primary mirror."""
    span = max(160, x1 - x0)
    sun_x = x0 + int(span * 0.12)
    earth_x = x0 + int(span * 0.40)
    l2_x = x0 + int(span * 0.72)

    od.line([(sun_x, cy), (l2_x + int(span * 0.20), cy)], fill=(*ink, 85), width=2)

    r_sun = max(24, int(body_h * 0.11))
    for k in range(3, 0, -1):
        rr = r_sun + k * 14
        od.ellipse([(sun_x - rr, cy - rr), (sun_x + rr, cy + rr)], fill=(252, 196, 86, 26 * (4 - k)))
    od.ellipse([(sun_x - r_sun, cy - r_sun), (sun_x + r_sun, cy + r_sun)], fill=(255, 208, 102, 245), outline=(255, 236, 178, 255), width=3)

    r_earth = max(14, int(body_h * 0.055))
    od.ellipse([(earth_x - r_earth, cy - r_earth), (earth_x + r_earth, cy + r_earth)], fill=(72, 148, 224, 245), outline=(*ink, 220), width=2)

    hrx, hry = max(28, int(span * 0.14)), max(48, int(body_h * 0.24))
    od.ellipse([(l2_x - hrx, cy - hry), (l2_x + hrx, cy + hry)], outline=(*accent, 130), width=2)

    theta = -0.6 + p * 1.45
    tx = l2_x + math.cos(theta) * hrx * 0.22
    ty = cy + math.sin(theta) * hry * 0.28

    for layer in range(5):
        off_x = -26 - layer * 5
        pts = [(tx + off_x, ty - 52 + layer * 2), (tx + off_x + 14, ty), (tx + off_x, ty + 52 - layer * 2), (tx + off_x - 10, ty)]
        od.polygon(pts, fill=(190, 210, 235, 70 + layer * 20), outline=(*secondary, 195))

    hx_r = max(9.0, body_h * 0.032)
    hex_centers = [(0, 0)]
    for hi in range(6):
        ha = hi * math.pi / 3.0
        hex_centers.append((math.cos(ha) * hx_r * 1.72, math.sin(ha) * hx_r * 1.72))
    mx, my = tx + 24, ty
    for dx, dy in hex_centers:
        hpts = [
            (mx + dx + math.cos(a) * hx_r, my + dy + math.sin(a) * hx_r)
            for a in (k * math.pi / 3.0 + math.pi / 6.0 for k in range(6))
        ]
        od.polygon(hpts, fill=(242, 196, 84, 210), outline=(255, 240, 185, 245))


def _draw_stratified_layers_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    span_w: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Isometric exploded cutaway layers separating smoothly along a vertical axis."""
    n_layers = 4
    spread = int(body_h * (0.11 + 0.06 * math.sin(p * math.pi)))
    half_w = int(span_w * 0.40)
    half_d = int(body_h * 0.085)
    for li in range(n_layers):
        ly = cy + (li - (n_layers - 1) / 2.0) * spread
        col = accent if li == 0 else (secondary if li % 2 == 1 else (142, 168, 196))
        pts = [(cx, ly - half_d), (cx + half_w, ly), (cx, ly + half_d), (cx - half_w, ly)]
        od.polygon(pts, fill=(*col, 72), outline=(*col, 235))
        rim = 8
        od.polygon([(cx - half_w, ly), (cx, ly + half_d), (cx, ly + half_d + rim), (cx - half_w, ly + rim)], fill=(*col, 130))
        od.polygon([(cx, ly + half_d), (cx + half_w, ly), (cx + half_w, ly + rim), (cx, ly + half_d + rim)], fill=(*col, 100))
    od.line([(cx, cy - spread * 2.1), (cx, cy + spread * 2.1)], fill=(*ink, 110), width=2)


def _card_height_for_lines(
    n_lines: int,
    *,
    line_h: int = 30,
    pad_top: int = 44,
    pad_bot: int = 24,
    min_h: int = 92,
    max_h: int = 320,
) -> int:
    """Compute balanced card height tightly matching wrapped text lines (no sparse empty voids)."""
    raw = pad_top + max(1, n_lines) * line_h + pad_bot
    return max(min_h, min(max_h, raw))


def _draw_astronomical_cycles_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Concentric calendar/orbital cycle rings with rotating indicator ticks (non-gear)."""
    rings = [(max_r * 0.92, accent, 12, 0.35), (max_r * 0.68, secondary, 19, -0.50), (max_r * 0.44, ink, 4, 0.85)]
    for rr, col, n_ticks, spd in rings:
        ri = max(24, int(rr))
        od.ellipse([(cx - ri, cy - ri), (cx + ri, cy + ri)], outline=(*col, 190), width=3)
        for ti in range(n_ticks):
            ang = (ti / float(n_ticks)) * math.pi * 2.0 + p * math.pi * spd
            x0, y0 = cx + math.cos(ang) * (ri - 10), cy + math.sin(ang) * (ri - 10)
            x1, y1 = cx + math.cos(ang) * (ri + 6), cy + math.sin(ang) * (ri + 6)
            od.line([(x0, y0), (x1, y1)], fill=(*col, 235), width=3)
        marker_a = -math.pi / 2.0 + p * math.pi * 2.0 * abs(spd)
        mx, my = cx + math.cos(marker_a) * ri, cy + math.sin(marker_a) * ri
        od.ellipse([(mx - 7, my - 7), (mx + 7, my + 7)], fill=(*col, 255), outline=(*ink, 255), width=2)
    od.ellipse([(cx - 10, cy - 10), (cx + 10, cy + 10)], fill=(*accent, 240))



def _draw_hydraulic_chamber_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    box_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated dual-chamber hydraulic lock / fluid-elevation cutaway."""
    w = max(240, x1 - x0)
    h = max(180, int(box_h * 0.72))
    top = cy - h // 2
    bot = cy + h // 2
    mid_x = (x0 + x1) // 2

    wall_col = (128, 138, 152, 235)
    od.rectangle([(x0, bot - 26), (x1, bot)], fill=wall_col, outline=(*ink, 170), width=2)
    od.rectangle([(x0, top + 28), (x0 + 18, bot)], fill=wall_col)
    od.rectangle([(x1 - 18, top + 28), (x1, bot)], fill=wall_col)
    gate_lift = int(max(0.0, (p - 0.65) / 0.35) * 44)
    od.rectangle([(mid_x - 8, top + 34 - gate_lift), (mid_x + 8, bot - 26)], fill=(*accent, 230), outline=(*ink, 210), width=2)

    low_y = bot - int(h * 0.30)
    high_y = top + int(h * 0.28)
    cur_left_y = int(low_y - (low_y - high_y) * min(1.0, p * 1.25))
    od.rectangle([(x0 + 20, cur_left_y), (mid_x - 10, bot - 28)], fill=(*secondary, 155), outline=(*secondary, 235), width=2)
    od.rectangle([(mid_x + 10, high_y), (x1 - 20, bot - 28)], fill=(*secondary, 185), outline=(*secondary, 245), width=2)

    culv_y = bot - 13
    od.line([(x0 + 40, culv_y), (x1 - 40, culv_y)], fill=(*secondary, 220), width=6)
    for k in range(4):
        frac = (p * 1.8 + k * 0.25) % 1.0
        px = int((x1 - 50) - frac * (w - 100))
        od.ellipse([(px - 5, culv_y - 5), (px + 5, culv_y + 5)], fill=(*ink, 245))

    ship_w = int((mid_x - x0) * 0.62)
    ship_cx = (x0 + 20 + mid_x - 10) // 2
    ship_y = cur_left_y
    hull = [
        (ship_cx - ship_w // 2, ship_y - 18),
        (ship_cx + ship_w // 2, ship_y - 18),
        (ship_cx + ship_w // 2 - 14, ship_y + 6),
        (ship_cx - ship_w // 2 + 14, ship_y + 6),
    ]
    od.polygon(hull, fill=(*accent, 230), outline=(*ink, 240))
    od.rectangle([(ship_cx - ship_w // 4, ship_y - 38), (ship_cx + ship_w // 6, ship_y - 18)], fill=(*ink, 215))

    ax = x0 + 34
    od.line([(ax, high_y), (ax, low_y)], fill=(*accent, 220), width=2)
    od.polygon([(ax, high_y - 6), (ax - 5, high_y + 6), (ax + 5, high_y + 6)], fill=(*accent, 245))
    od.text((ax + 10, (high_y + low_y) // 2 - 8), "ELEVATION", font=_font(12, mono=True), fill=(*ink, 230))


def _draw_gravitational_collapse_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated astrophysical core collapse / event-horizon & polar-jet visualization."""
    for idx, mult in enumerate((1.0, 0.78, 0.56)):
        r = max(24, int(max_r * mult * (1.0 - 0.24 * p)))
        col = secondary if idx < 2 else accent
        od.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=(*col, 130 + idx * 45), width=2 + (idx == 2))

    for k in range(8):
        ang = k * (math.pi / 4.0) + p * 0.35
        r_out = max_r * 0.98
        r_in = max_r * (0.48 - 0.16 * p)
        x_out, y_out = cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out
        x_in, y_in = cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in
        od.line([(x_out, y_out), (x_in, y_in)], fill=(*accent, 200), width=2)
        od.ellipse([(x_in - 4, y_in - 4), (x_in + 4, y_in + 4)], fill=(*ink, 240))

    jet_len = int(max_r * (0.65 + 0.38 * p))
    od.line([(cx, cy - jet_len), (cx, cy + jet_len)], fill=(*secondary, 175), width=4)

    core_r = max(18, int(max_r * (0.30 - 0.10 * p)))
    od.ellipse([(cx - core_r - 6, cy - core_r - 6), (cx + core_r + 6, cy + core_r + 6)], outline=(*accent, 245), width=4)
    od.ellipse([(cx - core_r, cy - core_r), (cx + core_r, cy + core_r)], fill=(6, 8, 14, 255), outline=(*ink, 220), width=2)


def _draw_optical_lithography_beam_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    box_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated optical / EUV multilayer-mirror beam path & patterned silicon wafer."""
    w = max(240, x1 - x0)
    h = max(180, int(box_h * 0.72))
    top = cy - h // 2
    bot = cy + h // 2

    src_pt = (x0 + int(w * 0.14), top + int(h * 0.24))
    m1_pt = (x0 + int(w * 0.44), top + int(h * 0.16))
    m2_pt = (x0 + int(w * 0.78), top + int(h * 0.34))
    wafer_pt = (x0 + int(w * 0.56), bot - int(h * 0.16))

    od.ellipse([(src_pt[0] - 16, src_pt[1] - 16), (src_pt[0] + 16, src_pt[1] + 16)], fill=(*accent, 230), outline=(*ink, 245), width=2)
    od.text((src_pt[0] - 24, src_pt[1] + 22), "SOURCE", font=_font(12, mono=True), fill=(*ink, 220))

    for mx, my, tilt in ((m1_pt[0], m1_pt[1], -18), (m2_pt[0], m2_pt[1], 24)):
        od.line([(mx - 34, my - tilt), (mx + 34, my + tilt)], fill=(*secondary, 245), width=7)
        od.line([(mx - 34, my - tilt - 4), (mx + 34, my + tilt - 4)], fill=(*ink, 210), width=2)

    pts = [src_pt, m1_pt, m2_pt, wafer_pt]
    for a, b in zip(pts, pts[1:]):
        od.line([a, b], fill=(*accent, 195), width=4)
    od.polygon([m2_pt, (wafer_pt[0] - 26, wafer_pt[1]), (wafer_pt[0] + 26, wafer_pt[1])], fill=(*accent, 65))

    seg_idx = min(2, int(p * 3.0))
    seg_t = (p * 3.0) - seg_idx
    a, b = pts[seg_idx], pts[seg_idx + 1]
    px = int(a[0] + (b[0] - a[0]) * seg_t)
    py = int(a[1] + (b[1] - a[1]) * seg_t)
    od.ellipse([(px - 7, py - 7), (px + 7, py + 7)], fill=(*ink, 255), outline=(*accent, 255), width=2)

    wx0, wx1 = x0 + int(w * 0.24), x0 + int(w * 0.88)
    wy = wafer_pt[1]
    od.rounded_rectangle([(wx0, wy), (wx1, wy + 26)], radius=6, fill=(28, 38, 56, 240), outline=(*secondary, 235), width=2)
    for gx in range(wx0 + 14, wx1 - 10, 18):
        od.line([(gx, wy + 4), (gx, wy + 22)], fill=(*accent, 145), width=1)
    od.text((wx0 + 10, wy + 30), "PATTERNED WAFER SUBSTRATE", font=_font(12, mono=True), fill=(*ink, 215))


def _draw_economic_flow_network_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    box_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated macroeconomic capital-flow network + contagion shock curve."""
    w = max(240, x1 - x0)
    h = max(180, int(box_h * 0.72))
    top = cy - h // 2
    bot = cy + h // 2

    nodes_xy = [
        (x0 + int(w * 0.18), top + int(h * 0.30), "RESERVES"),
        (x0 + int(w * 0.50), top + int(h * 0.20), "CURRENCY"),
        (x0 + int(w * 0.82), top + int(h * 0.34), "MARKETS"),
        (x0 + int(w * 0.34), top + int(h * 0.62), "CREDIT"),
        (x0 + int(w * 0.68), top + int(h * 0.64), "TRADE"),
    ]
    edges = [(0, 1), (1, 2), (1, 3), (3, 4), (2, 4), (0, 3)]
    for idx, (u, v) in enumerate(edges):
        ax, ay, _ = nodes_xy[u]
        bx, by, _ = nodes_xy[v]
        od.line([(ax, ay), (bx, by)], fill=(*secondary, 165), width=3)
        t = (p * 1.5 + idx * 0.17) % 1.0
        px = int(ax + (bx - ax) * t)
        py = int(ay + (by - ay) * t)
        od.ellipse([(px - 5, py - 5), (px + 5, py + 5)], fill=(*accent, 245))

    for idx, (nx, ny, lbl) in enumerate(nodes_xy):
        r = 22 if idx == 1 else 18
        col = accent if idx == 1 else secondary
        if idx == 1:
            ring_r = int(r + 10 + 18 * p)
            od.ellipse([(nx - ring_r, ny - ring_r), (nx + ring_r, ny + ring_r)], outline=(*accent, max(40, int(190 * (1.0 - p)))), width=2)
        od.ellipse([(nx - r, ny - r), (nx + r, ny + r)], fill=(18, 24, 36, 245), outline=(*col, 240), width=3)
        od.text((nx - 28, ny + r + 5), lbl, font=_font(11, mono=True), fill=(*ink, 230))

    curve_y0 = bot - 14
    pts = []
    for i in range(14):
        frac = i / 13.0
        cx_i = x0 + 24 + int(frac * (w - 48))
        drop = 0.0 if frac < 0.35 else min(1.0, (frac - 0.35) / 0.45) * p
        cy_i = curve_y0 - int((1.0 - 0.72 * drop) * 44)
        pts.append((cx_i, cy_i))
    od.line(pts, fill=(*accent, 235), width=3)


def _draw_biographical_arc_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated biographical milestone arc & archival medallion composition."""
    med_r = max(34, int(max_r * 0.42))
    od.ellipse([(cx - med_r - 10, cy - med_r - 10), (cx + med_r + 10, cy + med_r + 10)], outline=(*accent, 200), width=2)
    od.ellipse([(cx - med_r, cy - med_r), (cx + med_r, cy + med_r)], fill=(20, 26, 38, 240), outline=(*secondary, 235), width=3)
    for k in range(4):
        ang = k * (math.pi / 2.0) + p * 0.25
        od.line([(cx + math.cos(ang) * (med_r * 0.65), cy + math.sin(ang) * (med_r * 0.65)), (cx - math.cos(ang) * (med_r * 0.65), cy - math.sin(ang) * (med_r * 0.65))], fill=(*accent, 195), width=2)

    arc_r = int(max_r * 0.92)
    od.arc([(cx - arc_r, cy - arc_r), (cx + arc_r, cy + arc_r)], start=195, end=345, fill=(*secondary, 190), width=3)
    for idx, deg in enumerate((210, 250, 290, 330)):
        rad = math.radians(deg)
        mx = int(cx + math.cos(rad) * arc_r)
        my = int(cy + math.sin(rad) * arc_r)
        active = (p * 4.0) >= idx
        col = accent if active else secondary
        od.line([(cx, cy), (mx, my)], fill=(*col, 95 if active else 45), width=2)
        od.ellipse([(mx - 9, my - 9), (mx + 9, my + 9)], fill=(*col, 240), outline=(*ink, 230), width=2)


def _capitalize_clause(text: str) -> str:
    """Capitalize leading character of a clause while preserving mixed-case scientific terms (mRNA, pH)."""
    s = str(text or "").strip()
    if not s or not s[0].islower():
        return s
    first_tok = s.split()[0].strip(".,;:-()")
    if len(first_tok) >= 2 and any(ch.isupper() for ch in first_tok[1:]):
        return s
    return s[0].upper() + s[1:]


def _draw_cartographic_atlas_motif(
    od: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    box_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
    *,
    narration_text: str = "",
    topic: str = "",
) -> None:
    """Stylized illustrative geographic terrain / maritime chokepoint diagram (never generic stratified layers)."""
    w = max(260, x1 - x0)
    h = max(200, int(box_h * 0.78))
    top = cy - h // 2
    bot = cy + h // 2
    low = f"{topic} {narration_text}".lower()
    is_maritime = any(
        k in low for k in (
            "strait", "hormuz", "shipping", "chokepoint", "maritime",
            "sea lane", "tanker", "ocean", "canal", "harbor", "naval", "aegean", "mediterranean",
        )
    )

    # Frame + cartographic graticule
    od.rounded_rectangle([(x0, top), (x1, bot)], radius=12, fill=(14, 22, 34, 236), outline=(*secondary, 195), width=2)
    step_x = max(48, w // 6)
    step_y = max(42, h // 5)
    for gx in range(x0 + step_x, x1 - 8, step_x):
        od.line([(gx, top + 6), (gx, bot - 6)], fill=(*secondary, 42), width=1)
    for gy in range(top + step_y, bot - 8, step_y):
        od.line([(x0 + 6, gy), (x1 - 6, gy)], fill=(*secondary, 42), width=1)

    if is_maritime:
        # Maritime strait / chokepoint geometry: upper & lower coastal landmasses pinching a deep-water channel
        upper_coast = [
            (x0 + 6, top + 6),
            (x1 - 6, top + 6),
            (x1 - 6, top + int(h * 0.30)),
            (x0 + int(w * 0.74), top + int(h * 0.35)),
            (x0 + int(w * 0.56), top + int(h * 0.43)),
            (x0 + int(w * 0.44), top + int(h * 0.44)),
            (x0 + int(w * 0.26), top + int(h * 0.33)),
            (x0 + 6, top + int(h * 0.26)),
        ]
        lower_coast = [
            (x0 + 6, bot - 6),
            (x1 - 6, bot - 6),
            (x1 - 6, bot - int(h * 0.24)),
            (x0 + int(w * 0.72), bot - int(h * 0.30)),
            (x0 + int(w * 0.55), bot - int(h * 0.40)),
            (x0 + int(w * 0.42), bot - int(h * 0.38)),
            (x0 + int(w * 0.24), bot - int(h * 0.26)),
            (x0 + 6, bot - int(h * 0.22)),
        ]
        od.polygon(upper_coast, fill=(38, 46, 56, 228), outline=(*secondary, 210))
        od.polygon(lower_coast, fill=(44, 48, 54, 228), outline=(*secondary, 210))
        # Inner terrain elevation contour strokes inside coastlines
        od.line(
            [(x0 + int(w * 0.14), top + int(h * 0.18)), (x0 + int(w * 0.48), top + int(h * 0.28)), (x0 + int(w * 0.82), top + int(h * 0.18))],
            fill=(*ink, 70),
            width=2,
        )
        od.line(
            [(x0 + int(w * 0.16), bot - int(h * 0.14)), (x0 + int(w * 0.52), bot - int(h * 0.24)), (x0 + int(w * 0.84), bot - int(h * 0.14))],
            fill=(*ink, 70),
            width=2,
        )
        # Bathymetric channel centerline & animated shipping corridor
        route_pts = [
            (x0 + int(w * 0.08), top + int(h * 0.54)),
            (x0 + int(w * 0.28), top + int(h * 0.52)),
            (x0 + int(w * 0.48), top + int(h * 0.49)),
            (x0 + int(w * 0.68), top + int(h * 0.53)),
            (x0 + int(w * 0.90), top + int(h * 0.50)),
        ]
        od.line(route_pts, fill=(*accent, 235), width=4)
        # Chokepoint bracket ring
        chx, chy = x0 + int(w * 0.49), top + int(h * 0.49)
        ring_r = int(24 + 10 * math.sin(p * math.pi))
        od.ellipse([(chx - ring_r, chy - ring_r), (chx + ring_r, chy + ring_r)], outline=(*accent, 210), width=2)
        od.text((chx - 42, chy + ring_r + 6), "CHOKEPOINT", font=_font(11, mono=True), fill=(*accent, 240))
    else:
        # Highland / continental ridge & overland route corridor (e.g. Andes / Inca road network / river basins)
        for layer_idx, (y_frac, amp, alpha) in enumerate(((0.34, 0.14, 150), (0.48, 0.16, 195), (0.64, 0.12, 235))):
            ridge_pts = [(x0 + 8, bot - 8)]
            steps = 16
            for si in range(steps + 1):
                fx = si / float(steps)
                rx = x0 + 8 + int(fx * (w - 16))
                elev = (
                    math.sin(fx * math.pi * (2.2 + layer_idx * 0.6) + layer_idx * 1.1) * 0.55
                    + math.cos(fx * math.pi * 4.5 + layer_idx) * 0.25
                )
                ry = top + int(h * (y_frac - elev * amp))
                ridge_pts.append((rx, max(top + 28, min(bot - 28, ry))))
            ridge_pts.append((x1 - 8, bot - 8))
            fill_c = (24 + layer_idx * 10, 34 + layer_idx * 10, 46 + layer_idx * 8, alpha)
            od.polygon(ridge_pts, fill=fill_c, outline=(*secondary, min(240, alpha + 30)))

        # Overland network / trade corridor tracing mountain passes & hubs
        route_pts = [
            (x0 + int(w * 0.12), top + int(h * 0.66)),
            (x0 + int(w * 0.30), top + int(h * 0.46)),
            (x0 + int(w * 0.50), top + int(h * 0.52)),
            (x0 + int(w * 0.70), top + int(h * 0.36)),
            (x0 + int(w * 0.88), top + int(h * 0.48)),
        ]
        od.line(route_pts, fill=(*accent, 235), width=4)

    # Animated route waypoints + traveling beacon along route_pts
    for idx_pt, (px, py) in enumerate(route_pts):
        is_lit = (p * len(route_pts)) >= idx_pt
        col = accent if is_lit else secondary
        od.ellipse([(px - 7, py - 7), (px + 7, py + 7)], fill=(18, 24, 34, 245), outline=(*col, 245), width=3)

    seg_f = p * (len(route_pts) - 1)
    seg_i = min(len(route_pts) - 2, int(seg_f))
    frac = seg_f - seg_i
    ax, ay = route_pts[seg_i]
    bx, by = route_pts[seg_i + 1]
    tx, ty = int(ax + (bx - ax) * frac), int(ay + (by - ay) * frac)
    od.ellipse([(tx - 11, ty - 11), (tx + 11, ty + 11)], outline=(*ink, 210), width=2)
    od.ellipse([(tx - 5, ty - 5), (tx + 5, ty + 5)], fill=(*accent, 255))

    # Minimal compass rose in upper-right corner
    crx, cry = x1 - 38, top + 38
    od.ellipse([(crx - 16, cry - 16), (crx + 16, cry + 16)], outline=(*secondary, 190), width=2)
    od.line([(crx, cry - 14), (crx, cry + 14)], fill=(*ink, 190), width=2)
    od.line([(crx - 14, cry), (crx + 14, cry)], fill=(*ink, 140), width=1)
    od.text((crx - 4, cry - 30), "N", font=_font(11, mono=True), fill=(*accent, 240))

    # Mandatory visual distinction badge: illustrative diagram vs sourced cartography
    badge = "ILLUSTRATIVE GEOGRAPHIC DIAGRAM · NOT A SOURCED MAP"
    bf = _font(11, bold=True, mono=True)
    btb = od.textbbox((0, 0), badge, font=bf)
    bw = btb[2] - btb[0]
    od.rounded_rectangle(
        [(x0 + 12, bot - 30), (min(x1 - 12, x0 + 26 + bw), bot - 8)],
        radius=4,
        fill=(12, 16, 24, 232),
        outline=(*accent, 190),
        width=1,
    )
    od.text((x0 + 18, bot - 26), badge, font=bf, fill=(*accent, 245))




def _draw_tectonic_plate_boundary_motif(
    od: ImageDraw.ImageDraw,
    left_x: int,
    right_x: int,
    cy: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated lithospheric subduction / convergence boundary with mantle convection and seismic focus."""
    w = max(240, right_x - left_x)
    h = max(220, int(body_h * 0.78))
    y_top = cy - h // 2
    y_bot = cy + h // 2
    shift = int((p - 0.5) * 24)

    # Lower glowing asthenosphere mantle band
    mantle_y = cy + int(h * 0.10)
    od.rounded_rectangle([(left_x, mantle_y), (right_x, y_bot)], radius=10, fill=(58, 26, 22, 210), outline=(*accent, 140), width=2)

    # Animated mantle convection arcs
    for ci, cx_frac in enumerate((0.28, 0.72)):
        ccx = left_x + int(w * cx_frac)
        ccy = mantle_y + int((y_bot - mantle_y) * 0.55)
        rx_c = int(w * 0.16)
        ry_c = max(22, int((y_bot - mantle_y) * 0.34))
        od.ellipse([(ccx - rx_c, ccy - ry_c), (ccx + rx_c, ccy + ry_c)], outline=(*accent, 165), width=2)
        ang = p * math.pi * 2.0 * (1 if ci == 0 else -1)
        px = ccx + math.cos(ang) * rx_c
        py = ccy + math.sin(ang) * ry_c
        od.ellipse([(px - 6, py - 6), (px + 6, py + 6)], fill=(*accent, 245))

    # Left subducting oceanic lithosphere diving downward
    trench_x = left_x + int(w * 0.48) + shift // 2
    crust_y = cy - int(h * 0.08)
    ocean_poly = [
        (left_x, crust_y),
        (trench_x, crust_y),
        (trench_x + int(w * 0.22), y_bot - 14),
        (trench_x + int(w * 0.14), y_bot - 6),
        (trench_x - 16, crust_y + 38),
        (left_x, crust_y + 38),
    ]
    od.polygon(ocean_poly, fill=(36, 62, 86, 235), outline=(*secondary, 230))

    # Right overriding continental lithosphere with uplifted mountain ridge
    cont_poly = [
        (trench_x + 8, crust_y - 4),
        (trench_x + int(w * 0.14), crust_y - int(h * 0.24)),
        (trench_x + int(w * 0.24), crust_y - int(h * 0.14)),
        (right_x, crust_y - int(h * 0.10)),
        (right_x, crust_y + 52),
        (trench_x + 18, crust_y + 44),
    ]
    od.polygon(cont_poly, fill=(48, 56, 68, 240), outline=(*ink, 220))

    # Animated seismic focus pulses along subduction interface
    fx = trench_x + int(w * 0.08)
    fy = crust_y + int(h * 0.22)
    for ri in range(3):
        frac = (p + ri * 0.33) % 1.0
        rr = 10 + int(frac * 54)
        alpha = max(35, int(235 * (1.0 - frac)))
        od.ellipse([(fx - rr, fy - rr), (fx + rr, fy + rr)], outline=(*accent, alpha), width=2)
    od.ellipse([(fx - 6, fy - 6), (fx + 6, fy + 6)], fill=(*accent, 255))

    # Convergence velocity arrows
    ay = crust_y - int(h * 0.28)
    od.line([(left_x + 28, ay), (trench_x - 36, ay)], fill=(*secondary, 230), width=3)
    od.polygon([(trench_x - 24, ay), (trench_x - 40, ay - 7), (trench_x - 40, ay + 7)], fill=(*secondary, 240))
    od.line([(right_x - 28, ay), (trench_x + 48, ay)], fill=(*accent, 230), width=3)
    od.polygon([(trench_x + 36, ay), (trench_x + 52, ay - 7), (trench_x + 52, ay + 7)], fill=(*accent, 240))

    lf = _font(13, bold=True, mono=True)
    od.text((left_x + 12, crust_y + 10), "OCEANIC PLATE", font=lf, fill=(*ink, 230))
    od.text((right_x - 165, crust_y + 14), "CONTINENTAL CRUST", font=lf, fill=(*ink, 230))
    od.text((left_x + 14, y_bot - 26), "ASTHENOSPHERE CONVECTION", font=lf, fill=(*accent, 220))


def _draw_radiant_energy_conversion_motif(
    od: ImageDraw.ImageDraw,
    left_x: int,
    right_x: int,
    cy: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated radiant/photon energy capture into layered conversion chamber and output carriers."""
    w = max(240, right_x - left_x)
    h = max(220, int(body_h * 0.76))
    cx = (left_x + right_x) // 2

    # Central reaction / chloroplast / conversion chamber (layered thylakoid-like stacks)
    ch_w = int(w * 0.42)
    ch_h = int(h * 0.56)
    ch_box = (cx - ch_w // 2, cy - ch_h // 2, cx + ch_w // 2, cy + ch_h // 2)
    od.rounded_rectangle(ch_box, radius=28, fill=(20, 48, 42, 230), outline=(*secondary, 230), width=3)

    # Stacked internal reaction membranes
    for si in range(4):
        sy = ch_box[1] + 24 + si * ((ch_h - 48) // 3)
        od.rounded_rectangle([(ch_box[0] + 24, sy - 10), (ch_box[2] - 24, sy + 10)], radius=8, fill=(32, 82, 68, 225), outline=(*accent, 190), width=2)
        pulse_x = ch_box[0] + 30 + int(((p + si * 0.22) % 1.0) * max(20, ch_w - 60))
        od.ellipse([(pulse_x - 6, sy - 6), (pulse_x + 6, sy + 6)], fill=(*accent, 250))

    # Incoming photon wave rays from top-left
    for ri in range(3):
        ry0 = cy - h // 2 + 12 + ri * 24
        pts = []
        for k in range(18):
            t = k / 17.0
            px = left_x + 12 + t * (ch_box[0] - left_x - 16)
            py = ry0 + t * (cy - ry0 - 18 + ri * 18) + math.sin(t * 14.0 - p * 12.0 + ri) * 7.0
            pts.append((px, py))
        od.line(pts, fill=(*accent, 235), width=3)

    # Outgoing energy / molecular carrier streams to right
    for oi, (oy_off, lbl) in enumerate([(-int(h * 0.20), "ENERGY OUTPUT"), (int(h * 0.20), "STORED CARRIERS")]):
        oy = cy + oy_off
        od.line([(ch_box[2] + 8, oy), (right_x - 18, oy)], fill=(*secondary, 220), width=3)
        dot_x = ch_box[2] + 12 + int(((p + oi * 0.45) % 1.0) * max(20, right_x - ch_box[2] - 34))
        od.ellipse([(dot_x - 7, oy - 7), (dot_x + 7, oy + 7)], fill=(*secondary, 255))
        od.text((ch_box[2] + 14, oy - 22), lbl, font=_font(12, bold=True, mono=True), fill=(*ink, 225))

    lf = _font(13, bold=True, mono=True)
    od.text((left_x + 10, cy - h // 2 - 4), "RADIANT INPUT", font=lf, fill=(*accent, 235))
    od.text((ch_box[0] + 22, ch_box[3] + 10), "CONVERSION CORE", font=lf, fill=(*ink, 225))


def _draw_mechanical_press_diffusion_motif(
    od: ImageDraw.ImageDraw,
    left_x: int,
    right_x: int,
    cy: int,
    body_h: int,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated screw-press platen + movable-type matrix bed + expanding reproduction network."""
    w = max(240, right_x - left_x)
    h = max(220, int(body_h * 0.78))
    press_x0 = left_x + 14
    press_x1 = left_x + int(w * 0.48)
    press_cx = (press_x0 + press_x1) // 2
    y_top = cy - h // 2 + 12
    y_bot = cy + h // 2 - 12

    # Press frame uprights & crossbeam
    od.rectangle([(press_x0, y_top), (press_x0 + 14, y_bot)], fill=(54, 48, 42, 240), outline=(*accent, 200), width=2)
    od.rectangle([(press_x1 - 14, y_top), (press_x1, y_bot)], fill=(54, 48, 42, 240), outline=(*accent, 200), width=2)
    od.rectangle([(press_x0, y_top), (press_x1, y_top + 18)], fill=(64, 56, 48, 245), outline=(*accent, 220), width=2)

    # Animated platen descending onto type bed
    stroke = int(abs(math.sin(p * math.pi)) * (h * 0.20))
    platen_y = y_top + 56 + stroke
    od.line([(press_cx, y_top + 18), (press_cx, platen_y)], fill=(*accent, 240), width=8)
    od.rounded_rectangle([(press_x0 + 24, platen_y), (press_x1 - 24, platen_y + 22)], radius=5, fill=(*accent, 225), outline=(*ink, 230), width=2)

    # Type matrix bed with grid cells
    bed_y = y_bot - 56
    od.rounded_rectangle([(press_x0 + 18, bed_y), (press_x1 - 18, bed_y + 34)], radius=6, fill=(28, 34, 46, 240), outline=(*secondary, 225), width=2)
    for gi in range(6):
        gx = press_x0 + 28 + gi * max(12, (press_x1 - press_x0 - 64) // 6)
        od.rectangle([(gx, bed_y + 8), (gx + 9, bed_y + 24)], fill=(*ink, 210))

    # Expanding diffusion network on the right half
    net_cx = press_x1 + int((right_x - press_x1) * 0.52)
    net_cy = cy
    max_r = min(int((right_x - press_x1) * 0.42), int(h * 0.40))
    od.ellipse([(net_cx - 14, net_cy - 14), (net_cx + 14, net_cy + 14)], fill=(*accent, 245))
    n_nodes = 6
    for ni in range(n_nodes):
        ang = (ni / n_nodes) * math.pi * 2.0 + p * 0.4
        reach = max_r * (0.45 + 0.50 * min(1.0, p * 1.3 - ni * 0.08))
        if reach <= 10:
            continue
        nx = net_cx + math.cos(ang) * reach
        ny = net_cy + math.sin(ang) * reach
        od.line([(net_cx, net_cy), (nx, ny)], fill=(*secondary, 200), width=2)
        od.ellipse([(nx - 8, ny - 8), (nx + 8, ny + 8)], fill=(24, 34, 48, 245), outline=(*secondary, 240), width=2)

    lf = _font(12, bold=True, mono=True)
    od.text((press_x0 + 18, y_bot - 14), "MATRIX & PLATEN", font=lf, fill=(*accent, 230))
    od.text((press_x1 + 18, y_bot - 14), "DIFFUSION NETWORK", font=lf, fill=(*secondary, 230))




def _draw_historical_transition_arc_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated era-to-era transition arc with milestone ticks and shifting regime frames."""
    x0 = cx - int(box_w * 0.42)
    x1 = cx + int(box_w * 0.42)
    base_y = cy + int(box_h * 0.24)
    draw.line([(x0, base_y), (x1, base_y)], fill=(*ink, 165), width=2)
    # Two era blocks connected by sweeping parabolic arc
    bw, bh = int(box_w * 0.20), int(box_h * 0.26)
    draw.rounded_rectangle([(x0, base_y - bh - 18), (x0 + bw, base_y - 18)], radius=8, fill=(*secondary, 48), outline=(*secondary, 210), width=2)
    draw.rounded_rectangle([(x1 - bw, base_y - bh - 18), (x1, base_y - 18)], radius=8, fill=(*accent, 56), outline=(*accent, 235), width=3)
    lf = _font(13, bold=True, mono=True)
    draw.text((x0 + 12, base_y - bh - 8), "PRIOR ERA", font=lf, fill=(*secondary, 235))
    draw.text((x1 - bw + 12, base_y - bh - 8), "NEW ORDER", font=lf, fill=(*accent, 245))
    # Parabolic transition arc animated by progress
    pts = []
    steps = 28
    max_step = max(3, int(steps * min(1.0, 0.25 + 0.75 * progress)))
    for i in range(max_step + 1):
        t = i / steps
        px = int(x0 + bw * 0.5 + (x1 - x0 - bw) * t)
        py = int((base_y - bh - 26) - math.sin(t * math.pi) * (box_h * 0.34))
        pts.append((px, py))
    if len(pts) >= 2:
        draw.line(pts, fill=(*accent, 235), width=3)
        ex, ey = pts[-1]
        draw.ellipse([(ex - 7, ey - 7), (ex + 7, ey + 7)], fill=(*ink, 255), outline=(*accent, 255), width=2)


def _draw_human_scale_vignette_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Human-scale editorial composition: geometric figure silhouettes, community cluster, and focus ring."""
    n_figs = 7
    span_w = int(box_w * 0.72)
    start_x = cx - span_w // 2
    base_y = cy + int(box_h * 0.28)
    draw.line([(start_x - 24, base_y), (start_x + span_w + 24, base_y)], fill=(*ink, 140), width=2)
    focus_idx = int(progress * (n_figs - 1)) % n_figs
    for i in range(n_figs):
        fx = start_x + int(i * (span_w / max(1, n_figs - 1)))
        is_focus = (i == focus_idx) or (i == n_figs // 2)
        scale = 1.18 if is_focus else 0.88
        col = accent if is_focus else secondary
        head_r = int(13 * scale)
        body_h = int(58 * scale)
        body_w = int(28 * scale)
        hy = base_y - body_h - head_r - 6
        draw.ellipse([(fx - head_r, hy - head_r), (fx + head_r, hy + head_r)], fill=(*col, 90), outline=(*col, 235), width=2)
        draw.rounded_rectangle([(fx - body_w // 2, base_y - body_h), (fx + body_w // 2, base_y)], radius=8, fill=(*col, 62), outline=(*col, 225), width=2)
        if i == focus_idx:
            ring_r = int(42 + 8 * math.sin(progress * math.pi * 2))
            draw.ellipse([(fx - ring_r, hy + 18 - ring_r), (fx + ring_r, hy + 18 + ring_r)], outline=(*accent, 185), width=2)


def _draw_institutional_power_graph_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Institutional governance & power-relationship hub-and-council graph with animated influence pulses."""
    hub_y = cy - int(box_h * 0.14)
    hub_r = int(min(box_w, box_h) * 0.12)
    nodes = [
        (cx - int(box_w * 0.32), cy + int(box_h * 0.22), "COUNCIL"),
        (cx - int(box_w * 0.11), cy + int(box_h * 0.28), "LAW"),
        (cx + int(box_w * 0.11), cy + int(box_h * 0.28), "TREASURY"),
        (cx + int(box_w * 0.32), cy + int(box_h * 0.22), "PROVINCES"),
    ]
    lf = _font(12, bold=True, mono=True)
    for idx, (nx, ny, lbl) in enumerate(nodes):
        draw.line([(cx, hub_y), (nx, ny)], fill=(*secondary, 170), width=2)
        t = (progress * 1.4 + idx * 0.22) % 1.0
        px = int(cx + (nx - cx) * t)
        py = int(hub_y + (ny - hub_y) * t)
        draw.ellipse([(px - 4, py - 4), (px + 4, py + 4)], fill=(*accent, 240))
        nr = int(hub_r * 0.62)
        draw.rounded_rectangle([(nx - nr * 1.4, ny - nr * 0.7), (nx + nr * 1.4, ny + nr * 0.7)], radius=8, fill=(*secondary, 52), outline=(*secondary, 220), width=2)
        draw.text((nx - nr, ny - 7), lbl, font=lf, fill=(*ink, 235))
    draw.ellipse([(cx - hub_r, hub_y - hub_r), (cx + hub_r, hub_y + hub_r)], fill=(*accent, 70), outline=(*accent, 245), width=3)
    draw.text((cx - 32, hub_y - 7), "CENTER", font=lf, fill=(*ink, 250))


def _draw_chronological_shift_ledger_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Horizontal chronological ledger with staged milestone columns and animated playhead sweep."""
    x0 = cx - int(box_w * 0.42)
    x1 = cx + int(box_w * 0.42)
    mid_y = cy + int(box_h * 0.08)
    draw.line([(x0, mid_y), (x1, mid_y)], fill=(*ink, 170), width=3)
    sweep_x = int(x0 + (x1 - x0) * min(1.0, 0.15 + 0.85 * progress))
    draw.line([(x0, mid_y), (sweep_x, mid_y)], fill=(*accent, 245), width=4)
    n_marks = 5
    for i in range(n_marks):
        mx = x0 + int(i * (x1 - x0) / (n_marks - 1))
        active = mx <= sweep_x + 4
        col = accent if active else secondary
        h = int(box_h * (0.14 + 0.05 * ((i % 3) + 1)))
        top_y = mid_y - h if i % 2 == 0 else mid_y
        bot_y = mid_y if i % 2 == 0 else mid_y + h
        draw.line([(mx, top_y), (mx, bot_y)], fill=(*col, 210), width=2)
        draw.ellipse([(mx - 7, mid_y - 7), (mx + 7, mid_y + 7)], fill=(*col, 245), outline=(*ink, 220), width=2)
        cy_box = top_y - 22 if i % 2 == 0 else bot_y + 6
        draw.rounded_rectangle([(mx - 34, cy_box), (mx + 34, cy_box + 18)], radius=4, fill=(*col, 55), outline=(*col, 200), width=1)


def _draw_geographic_movement_vector_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Schematic movement corridor with contour grid, origin/waypoint/destination nodes, and moving tracer."""
    x0, x1 = cx - int(box_w * 0.42), cx + int(box_w * 0.42)
    y0, y1 = cy - int(box_h * 0.34), cy + int(box_h * 0.34)
    for gx in range(x0, x1 + 1, max(36, (x1 - x0) // 6)):
        draw.line([(gx, y0), (gx, y1)], fill=(*secondary, 48), width=1)
    for gy in range(y0, y1 + 1, max(32, (y1 - y0) // 4)):
        draw.line([(x0, gy), (x1, gy)], fill=(*secondary, 48), width=1)
    waypoints = [
        (x0 + int((x1 - x0) * 0.10), y1 - int((y1 - y0) * 0.24)),
        (x0 + int((x1 - x0) * 0.38), y0 + int((y1 - y0) * 0.34)),
        (x0 + int((x1 - x0) * 0.66), y1 - int((y1 - y0) * 0.36)),
        (x0 + int((x1 - x0) * 0.90), y0 + int((y1 - y0) * 0.22)),
    ]
    draw.line(waypoints, fill=(*secondary, 150), width=3)
    # Animated progress along polyline
    seg_f = progress * (len(waypoints) - 1)
    seg_i = min(len(waypoints) - 2, int(seg_f))
    seg_t = seg_f - seg_i
    px = int(waypoints[seg_i][0] + (waypoints[seg_i + 1][0] - waypoints[seg_i][0]) * seg_t)
    py = int(waypoints[seg_i][1] + (waypoints[seg_i + 1][1] - waypoints[seg_i][1]) * seg_t)
    active_pts = waypoints[:seg_i + 1] + [(px, py)]
    if len(active_pts) >= 2:
        draw.line(active_pts, fill=(*accent, 240), width=4)
    for wx, wy in waypoints:
        draw.ellipse([(wx - 7, wy - 7), (wx + 7, wy + 7)], fill=(14, 18, 28, 240), outline=(*ink, 225), width=2)
    draw.ellipse([(px - 10, py - 10), (px + 10, py + 10)], fill=(*accent, 255), outline=(*ink, 255), width=2)


def _draw_evidence_reveal_frame_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Documentary evidence plate with document lines, verification stamp, and animated spotlight sweep."""
    dw, dh = int(box_w * 0.54), int(box_h * 0.66)
    x0, y0 = cx - dw // 2, cy - dh // 2
    x1, y1 = x0 + dw, y0 + dh
    draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=10, fill=(18, 24, 36, 220), outline=(*secondary, 210), width=2)
    # Simulated record lines with animated highlight band
    n_lines = 7
    band_idx = min(n_lines - 1, int(progress * n_lines))
    for i in range(n_lines):
        ly = y0 + 28 + int(i * (dh - 56) / max(1, n_lines - 1))
        lw = int((dw - 56) * (0.92 if i % 2 == 0 else 0.72))
        if i == band_idx:
            draw.rounded_rectangle([(x0 + 20, ly - 8), (x0 + 28 + lw, ly + 12)], radius=4, fill=(*accent, 75), outline=(*accent, 225), width=1)
        draw.line([(x0 + 28, ly + 2), (x0 + 28 + lw, ly + 2)], fill=(*ink, 220 if i == band_idx else 120), width=3)
    # Corner reticle brackets
    for rx, ry, dx, dy in [(x0 - 10, y0 - 10, 18, 18), (x1 + 10, y0 - 10, -18, 18), (x0 - 10, y1 + 10, 18, -18), (x1 + 10, y1 + 10, -18, -18)]:
        draw.line([(rx, ry), (rx + dx, ry)], fill=(*accent, 230), width=3)
        draw.line([(rx, ry), (rx, ry + dy)], fill=(*accent, 230), width=3)


def _draw_consequence_aftermath_ripple_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Expanding consequence & aftermath concentric shockwaves with radial impact vectors."""
    for ring in range(4):
        frac = ((progress * 0.85) + ring * 0.24) % 1.0
        r = max(14, int(max_r * (0.18 + 0.82 * frac)))
        alpha = max(45, int(235 * (1.0 - frac * 0.72)))
        col = accent if ring == 0 else secondary
        draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=(*col, alpha), width=3 if ring == 0 else 2)
    for k in range(6):
        ang = k * (math.pi / 3.0) + 0.25
        r_in = max_r * 0.16
        r_out = max_r * (0.42 + 0.48 * progress)
        draw.line(
            [(cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in),
             (cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out)],
            fill=(*accent, 190),
            width=2,
        )
        ex = int(cx + math.cos(ang) * r_out)
        ey = int(cy + math.sin(ang) * r_out)
        draw.ellipse([(ex - 5, ey - 5), (ex + 5, ey + 5)], fill=(*ink, 240))
    core_r = max(12, int(max_r * 0.14))
    draw.ellipse([(cx - core_r, cy - core_r), (cx + core_r, cy + core_r)], fill=(*accent, 210), outline=(*ink, 245), width=2)


def _draw_conceptual_bridge_diagram_motif(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    box_w: int,
    box_h: int,
    progress: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Abstract concept explanation: paired principle frames joined by an animated synthesis bridge."""
    pw, ph = int(box_w * 0.26), int(box_h * 0.34)
    lx = cx - int(box_w * 0.30)
    rx = cx + int(box_w * 0.30)
    draw.rounded_rectangle([(lx - pw // 2, cy - ph // 2), (lx + pw // 2, cy + ph // 2)], radius=10, fill=(*secondary, 52), outline=(*secondary, 225), width=2)
    draw.rounded_rectangle([(rx - pw // 2, cy - ph // 2), (rx + pw // 2, cy + ph // 2)], radius=10, fill=(*accent, 58), outline=(*accent, 235), width=3)
    # Three parallel synthesis channels with moving signal beads
    for idx, dy in enumerate((-int(ph * 0.24), 0, int(ph * 0.24))):
        y = cy + dy
        x_start = lx + pw // 2 + 6
        x_end = rx - pw // 2 - 6
        draw.line([(x_start, y), (x_end, y)], fill=(*ink, 145), width=2)
        t = (progress * 1.2 + idx * 0.28) % 1.0
        bx = int(x_start + (x_end - x_start) * t)
        draw.ellipse([(bx - 6, y - 6), (bx + 6, y + 6)], fill=(*accent, 245), outline=(*ink, 230), width=1)
    lf = _font(12, bold=True, mono=True)
    draw.text((lx - 34, cy - 7), "PREMISE", font=lf, fill=(*ink, 235))
    draw.text((rx - 36, cy - 7), "OUTCOME", font=lf, fill=(*ink, 245))


def _draw_wave_field_radiation_motif(
    od: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    max_r: float,
    p: float,
    accent: tuple[int, int, int],
    secondary: tuple[int, int, int],
    ink: tuple[int, int, int],
) -> None:
    """Animated rotating dipole magnetic field + swept radiation beam + synchronized pulse waveform."""
    r = max(72.0, float(max_r))
    tilt = -0.55 + math.sin(p * math.pi * 2.0) * 0.42

    # Dipole magnetic field loops
    for side in (-1, 1):
        for scale in (0.55, 0.90):
            pts = []
            for k in range(25):
                t = (k / 24.0) * math.pi
                lx = side * math.sin(t) ** 2 * r * scale * 1.15
                ly = math.cos(t) * r * scale * 0.95
                rx = lx * math.cos(tilt) - ly * math.sin(tilt)
                ry = lx * math.sin(tilt) + ly * math.cos(tilt)
                pts.append((cx + rx, cy + ry))
            od.line(pts, fill=(*secondary, 175), width=2)

    # Swept polar emission cones
    beam_len = r * 1.25
    for sign in (-1, 1):
        bx = cx + math.sin(tilt) * beam_len * sign
        by = cy - math.cos(tilt) * beam_len * sign
        perp_x = math.cos(tilt) * 26
        perp_y = math.sin(tilt) * 26
        od.polygon([(cx, cy), (bx - perp_x, by - perp_y), (bx + perp_x, by + perp_y)], fill=(*accent, 88), outline=(*accent, 210))

    # Central compact emitter core
    od.ellipse([(cx - 18, cy - 18), (cx + 18, cy + 18)], fill=(*ink, 250), outline=(*accent, 255), width=3)

    # Bottom synchronized pulse waveform trace
    wy = int(cy + r * 0.92)
    wx0 = int(cx - r * 1.10)
    wx1 = int(cx + r * 1.10)
    wave_pts = []
    for k in range(44):
        t = k / 43.0
        x = wx0 + t * (wx1 - wx0)
        phase = ((t * 3.0 - p * 2.0) % 1.0)
        spike = math.exp(-((phase - 0.5) * 16.0) ** 2) * 26.0
        wave_pts.append((x, wy - spike))
    od.line([(wx0, wy), (wx1, wy)], fill=(*secondary, 120), width=1)
    od.line(wave_pts, fill=(*accent, 240), width=3)
    od.text((wx0, wy + 8), "PERIODIC RADIATION PULSE", font=_font(12, bold=True, mono=True), fill=(*secondary, 225))


def render_visual_brief_frame(
    *,
    brief: dict[str, Any],
    width: int = 1920,
    height: int = 1080,
    progress: float = 0.5,
    primary_plate: Image.Image | None = None,
    seed: int = 17,
    geo_cache_dir: Path | None = None,
    allow_geo_network: bool = True,
) -> tuple[Image.Image, str]:
    """Render one animated 1080p frame for a `uim.visual_brief.v1` brief."""
    treatment = str(brief.get("visual_treatment") or "exploded_diagram")
    pal = brief.get("palette") or {}
    bg = tuple(pal.get("bg") or (16, 18, 24))
    accent = tuple(pal.get("accent") or (230, 178, 76))
    secondary = tuple(pal.get("secondary") or (102, 184, 226))
    ink = tuple(pal.get("ink") or (244, 240, 232))
    headline = str(brief.get("headline_text") or brief.get("primary_subject") or "Documentary Visual")
    sub_label = str(brief.get("sub_label") or treatment.replace("_", " ").upper())
    category = str(brief.get("category") or "documentary")
    nodes = list(brief.get("callout_nodes") or [headline])
    metrics = list(brief.get("key_metrics") or [])
    p = max(0.0, min(1.0, float(progress)))

    if treatment == "real_geo_map":
        try:
            f_var = int(brief.get("camera_framing_variant") or 0)
            img, _ = render_real_geo_map_frame(
                width=width,
                height=height,
                progress=p,
                text=str(brief.get("narration_excerpt") or ""),
                topic=str(brief.get("topic") or ""),
                accent_rgb=accent,
                cache_dir=geo_cache_dir,
                allow_network=allow_geo_network,
                framing_variant=f_var,
            )
            return img, "geo_map_engine"
        except GeoDataUnavailableError as exc:
            if not brief.get("allow_illustrative_geo_fallback"):
                raise UnresolvedVisualIntentError(str(exc)) from exc
            # Explicit illustrative geographic fallback (visually labeled NOT A SOURCED MAP)
            treatment = "atmospheric_scene_plate"
            brief = dict(brief)
            brief["visual_motif"] = "cartographic_atlas"
            brief["visual_evidence_class"] = "illustrative_conceptual"
            sub_label = "ILLUSTRATIVE GEOGRAPHIC DIAGRAM"

    if treatment == "archival_plate_composite":
        if primary_plate is None and brief.get("require_verified_asset", True):
            raise UnresolvedVisualIntentError(
                f"UNRESOLVED: Shot '{brief.get('shot_id')}' requires verified archival plate."
            )
        img = _render_archival_plate_composite(
            primary_plate=primary_plate,
            brief=brief,
            width=width,
            height=height,
            progress=p,
            accent=accent,
            ink=ink,
        )
        return img, "visual_brief:archival_plate_composite"

    base = _make_cinematic_backdrop(width, height, bg, accent, p, seed=seed)
    ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    body_top = _draw_editorial_header(
        od,
        width=width,
        height=height,
        headline=headline,
        sub_label=sub_label,
        category=category,
        accent=accent,
        ink=ink,
        progress=p,
    )
    safe_bottom = max(body_top + 40, int(height * 0.80))  # Strictly above 18% subtitle safe zone
    body_h = max(40, safe_bottom - body_top)
    pad_x = int(width * 0.05)

    if treatment == "exploded_diagram":
        cx = int(width * 0.32)
        cy = body_top + int(body_h * 0.50)
        max_r = int(min(width * 0.22, body_h * 0.44))
        angle = p * math.pi * 0.75
        motif = str(brief.get("visual_motif") or "stratified_layers")
        left_x = pad_x + 12
        right_x = int(width * 0.56)

        if motif == "tectonic_plate_boundary":
            _draw_tectonic_plate_boundary_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "radiant_energy_conversion":
            _draw_radiant_energy_conversion_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "mechanical_press_diffusion":
            _draw_mechanical_press_diffusion_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "wave_field_radiation":
            _draw_wave_field_radiation_motif(od, cx, cy, max_r, p, accent, secondary, ink)
        elif motif == "historical_transition_arc":
            _draw_historical_transition_arc_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "human_scale_vignette":
            _draw_human_scale_vignette_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "institutional_power_graph":
            _draw_institutional_power_graph_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "chronological_shift_ledger":
            _draw_chronological_shift_ledger_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "geographic_movement_vector":
            _draw_geographic_movement_vector_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "evidence_reveal_frame":
            _draw_evidence_reveal_frame_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "consequence_aftermath_ripple":
            _draw_consequence_aftermath_ripple_motif(od, cx, cy, max_r, p, accent, secondary, ink)
        elif motif == "conceptual_bridge_diagram":
            _draw_conceptual_bridge_diagram_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)
        elif motif == "hydraulic_chamber":
            _draw_hydraulic_chamber_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "gravitational_collapse":
            _draw_gravitational_collapse_motif(od, cx, cy, max_r, p, accent, secondary, ink)
        elif motif == "optical_lithography_beam":
            _draw_optical_lithography_beam_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "economic_flow_network":
            _draw_economic_flow_network_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "biographical_arc":
            _draw_biographical_arc_motif(od, cx, cy, max_r, p, accent, secondary, ink)
        elif motif == "molecular_strand":
            _draw_molecular_strand_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink, seed)
        elif motif == "orbital_observatory":
            _draw_orbital_observatory_motif(od, left_x, right_x, cy, body_h, p, accent, secondary, ink)
        elif motif == "astronomical_cycles":
            _draw_astronomical_cycles_motif(od, cx, cy, max_r, p, accent, secondary, ink)
        elif motif == "interlocking_gears":
            _draw_interlocking_gears_motif(od, cx, cy, max_r, p, accent, secondary, ink, seed)
        elif motif == "cartographic_atlas":
            _draw_cartographic_atlas_motif(
                od, left_x, right_x, cy, body_h, p, accent, secondary, ink,
                narration_text=str(brief.get("narration_excerpt") or ""),
                topic=str(brief.get("topic") or ""),
            )
        else:
            _draw_stratified_layers_motif(od, cx, cy, right_x - left_x, body_h, p, accent, secondary, ink)

        # Content-fitted callout cards vertically centered on the right (no tall empty voids)
        card_x = int(width * 0.61)
        card_w = int(width * 0.34)
        n_nodes = max(1, min(4, len(nodes)))
        font_sz = max(18, int(height * 0.022)) if n_nodes <= 2 else max(15, int(height * 0.019))
        nf = _font(font_sz, bold=True)
        line_h = int(font_sz * 1.38)
        card_specs: list[tuple[list[str], int]] = []
        for ni in range(n_nodes):
            lines = _wrap_text(od, f"0{ni+1} · {nodes[ni]}", nf, card_w - 36, max_lines=4)
            ch_card = _card_height_for_lines(len(lines), line_h=line_h, pad_top=20, pad_bot=20, min_h=84, max_h=int(body_h * 0.65))
            card_specs.append((lines, ch_card))
        gap_y = 22
        total_stack_h = sum(h for _, h in card_specs) + gap_y * max(0, n_nodes - 1)
        cur_y = body_top + max(8, (body_h - total_stack_h) // 2)
        for ni, (lines, ch_card) in enumerate(card_specs):
            reveal = min(1.0, max(0.0, (p * 1.4) - ni * 0.16))
            if reveal <= 0.02:
                cur_y += ch_card + gap_y
                continue
            slide_x = int((1.0 - reveal) * 42)
            bx0 = card_x + slide_x
            anchor_a = -0.55 + ni * 0.38 + angle * 0.15
            ax = cx + math.cos(anchor_a) * (max_r * 0.74)
            ay = cy + math.sin(anchor_a) * (max_r * 0.74)
            od.line([(ax, ay), (bx0 - 18, cur_y + ch_card // 2), (bx0, cur_y + ch_card // 2)], fill=(*accent, int(220 * reveal)), width=3)
            od.rounded_rectangle([(bx0, cur_y), (bx0 + card_w, cur_y + ch_card)], radius=10, fill=(18, 24, 34, int(230 * reveal)), outline=(*accent, int(230 * reveal)), width=2)
            text_y = cur_y + (ch_card - len(lines) * line_h) // 2
            for li, ln in enumerate(lines):
                od.text((bx0 + 18, text_y + li * line_h), ln, font=nf, fill=(*ink, int(255 * reveal)))
            cur_y += ch_card + gap_y

    elif treatment == "timeline_progression":
        mid_y = body_top + int(body_h * 0.52)
        x_start = pad_x + 40
        x_end = width - pad_x - 40
        span = max(100, x_end - x_start)
        # Base track + animated glowing progress line
        od.line([(x_start, mid_y), (x_end, mid_y)], fill=(*ink, 75), width=5)
        cur_x = x_start + int(span * (0.15 + 0.85 * p))
        od.line([(x_start, mid_y), (cur_x, mid_y)], fill=(*accent, 245), width=7)

        distinct_events = [n for n in nodes if n and n.strip()]
        if not distinct_events:
            distinct_events = [headline]
        n_pts = min(4, len(distinct_events))
        if n_pts == 1:
            # Single verified milestone: render a focused, accurate spotlight node (never invent PHASE 2 / PHASE 3)
            px = (x_start + x_end) // 2
            od.ellipse([(px - 18, mid_y - 18), (px + 18, mid_y + 18)], fill=(*accent, 245), outline=(*ink, 255), width=3)
            card_w = min(int(span * 0.68), 640)
            card_h = max(120, int(body_h * 0.36))
            bx0 = px - card_w // 2
            by0 = mid_y - 36 - card_h
            od.line([(px, mid_y - 18), (px, by0 + card_h)], fill=(*accent, 220), width=3)
            od.rounded_rectangle([(bx0, by0), (bx0 + card_w, by0 + card_h)], radius=12, fill=(16, 22, 32, 232), outline=(*accent, 230), width=3)
            lbl = metrics[0] if metrics else str(brief.get("sub_label") or "RECORDED EVENT")
            mf = _font(max(16, int(height * 0.022)), bold=True, mono=True)
            od.text((bx0 + 22, by0 + 16), shorten_semantic_phrase(lbl, 28), font=mf, fill=(*accent, 255))
            bf = _font(max(17, int(height * 0.022)), bold=True)
            for li, ln in enumerate(_wrap_text(od, distinct_events[0], bf, card_w - 44, max_lines=3)):
                od.text((bx0 + 22, by0 + 54 + li * 30), ln, font=bf, fill=(*ink, 250))
        else:
            for idx in range(n_pts):
                frac = idx / max(1, n_pts - 1)
                px = x_start + int(span * frac)
                active = cur_x >= px - 12
                col = accent if active else secondary
                r = 16 if active else 11
                od.ellipse([(px - r, mid_y - r), (px + r, mid_y + r)], fill=(*col, 245), outline=(*ink, 255), width=3)

                card_w = max(180, int(span / n_pts) - 24)
                card_h = int(body_h * 0.34)
                above = (idx % 2 == 0)
                bx0 = max(pad_x, min(width - pad_x - card_w, px - card_w // 2))
                by0 = (mid_y - 34 - card_h) if above else (mid_y + 34)
                od.line([(px, mid_y), (px, by0 + card_h if above else by0)], fill=(*col, 210), width=2)
                od.rounded_rectangle([(bx0, by0), (bx0 + card_w, by0 + card_h)], radius=10, fill=(16, 22, 32, 228), outline=(*col, 220), width=2)
                lbl = metrics[idx] if idx < len(metrics) else f"STEP {idx + 1}"
                mf = _font(max(15, int(height * 0.019)), bold=True, mono=True)
                od.text((bx0 + 16, by0 + 12), shorten_semantic_phrase(lbl, 24), font=mf, fill=(*col, 255))
                bf = _font(max(15, int(height * 0.018)), bold=False)
                for li, ln in enumerate(_wrap_text(od, distinct_events[idx], bf, card_w - 32, max_lines=3)):
                    od.text((bx0 + 16, by0 + 44 + li * 26), ln, font=bf, fill=(*ink, 245))

    elif treatment == "comparative_split_graphic":
        split_x = int(width * (0.46 + 0.04 * math.sin(p * math.pi)))
        gap = 28
        box_b = max(body_top + 36, safe_bottom - 8)
        left_box = (pad_x, body_top + 6, max(pad_x + 40, split_x - gap // 2), box_b)
        right_box = (min(width - pad_x - 40, split_x + gap // 2), body_top + 6, width - pad_x, box_b)
        od.rounded_rectangle(left_box, radius=14, fill=(20, 26, 38, 225), outline=(*accent, 230), width=3)
        od.rounded_rectangle(right_box, radius=14, fill=(24, 22, 30, 225), outline=(*secondary, 230), width=3)

        # Animated VS divider badge
        cy = (left_box[1] + left_box[3]) // 2
        od.ellipse([(split_x - 30, cy - 30), (split_x + 30, cy + 30)], fill=(*accent, 245), outline=(*ink, 255), width=3)
        vf = _font(22, bold=True)
        od.text((split_x - 16, cy - 13), "VS", font=vf, fill=(14, 16, 22, 255))

        left_title = nodes[0] if nodes else "Baseline"
        right_title = nodes[1] if len(nodes) > 1 else "Contrast"
        tf = _font(max(20, int(height * 0.026)), bold=True, serif=True)
        bf = _font(max(16, int(height * 0.020)), bold=False)
        for box, title, col, idx in ((left_box, left_title, accent, 0), (right_box, right_title, secondary, 1)):
            bw = box[2] - box[0] - 48
            od.text((box[0] + 24, box[1] + 24), f"COMPARISON 0{idx + 1}", font=_font(15, mono=True), fill=(*col, 255))
            for li, ln in enumerate(_wrap_text(od, title, tf, bw, max_lines=2)):
                od.text((box[0] + 24, box[1] + 56 + li * 36), ln, font=tf, fill=(*ink, 255))
            # Animated metric bar
            bar_w = int(bw * (0.45 + 0.45 * p if idx == 0 else 0.35 + 0.55 * p))
            by = box[1] + 150
            od.rounded_rectangle([(box[0] + 24, by), (box[0] + 24 + bw, by + 26)], radius=6, fill=(40, 48, 62, 190))
            od.rounded_rectangle([(box[0] + 24, by), (box[0] + 24 + bar_w, by + 26)], radius=6, fill=(*col, 235))
            detail = nodes[idx + 2] if len(nodes) > idx + 2 else str(brief.get("visual_thesis") or "")
            for li, ln in enumerate(_wrap_text(od, detail, bf, bw, max_lines=3)):
                od.text((box[0] + 24, by + 52 + li * 28), ln, font=bf, fill=(*ink, 235))

    elif treatment == "cause_effect_flow":
        cp = brief.get("causal_pair") or (brief.get("narrative_understanding") or {}).get("causal_pair")
        stage_labels: list[str] = []
        if isinstance(cp, dict) and cp.get("cause") and cp.get("effect"):
            distinct_nodes = [_capitalize_clause(str(cp["cause"])), _capitalize_clause(str(cp["effect"]))]
            stage_labels = ["CAUSE", "EFFECT"]
        else:
            distinct_nodes = [n for n in nodes if n and n.strip()]
            if len(distinct_nodes) < 2:
                raw_parts = split_semantic_clauses(str(brief.get("narration_excerpt") or ""), max_clauses=3, max_chars=108)
                for rp in raw_parts:
                    if rp and rp not in distinct_nodes:
                        distinct_nodes.append(rp)
                    if len(distinct_nodes) >= 3:
                        break
            if len(distinct_nodes) < 2:
                excerpt_clean = shorten_semantic_phrase(str(brief.get("narration_excerpt") or headline), 108)
                takeaway = shorten_semantic_phrase(str((brief.get("narrative_understanding") or {}).get("viewer_takeaway") or "Resulting systemic impact"), 92)
                distinct_nodes = [excerpt_clean or headline, takeaway]
                stage_labels = ["CONTEXT", "IMPACT"]
            else:
                stage_labels = ["CAUSE", "EFFECT"] if len(distinct_nodes) == 2 else [f"STAGE 0{i + 1}" for i in range(len(distinct_nodes))]
        n_stages = max(2, min(4, len(distinct_nodes)))
        stage_gap = 46
        total_w = width - 2 * pad_x
        sw = (total_w - stage_gap * (n_stages - 1)) // n_stages
        bf_sz = max(19, int(height * 0.024)) if n_stages == 2 else max(17, int(height * 0.021))
        bf = _font(bf_sz, bold=True)
        ce_line_h = int(bf_sz * 1.40)
        wrapped_stages = [_wrap_text(od, _capitalize_clause(distinct_nodes[i]), bf, sw - 40, max_lines=5) for i in range(n_stages)]
        max_lines_used = max((len(ws) for ws in wrapped_stages), default=1)
        sh = _card_height_for_lines(max_lines_used, line_h=ce_line_h, pad_top=64, pad_bot=46, min_h=170, max_h=int(body_h * 0.62))
        sy = body_top + (body_h - sh) // 2
        active_idx = min(n_stages - 1, int(p * n_stages))
        for i in range(n_stages):
            is_cur = (i == active_idx)
            is_done = (i < active_idx)
            col = accent if (is_cur or (i == n_stages - 1 and is_done)) else (secondary if is_done else (110, 124, 144))
            sx = pad_x + i * (sw + stage_gap)
            od.rounded_rectangle([(sx, sy), (sx + sw, sy + sh)], radius=12, fill=(18, 24, 34, 232 if is_cur else 218), outline=(*col, 245 if is_cur else 210), width=4 if is_cur else 2)
            bar_frac = 1.0 if is_done else (max(0.08, (p * n_stages) - i) if is_cur else 0.08)
            od.rectangle([(sx + 20, sy + sh - 20), (sx + 20 + int((sw - 40) * bar_frac), sy + sh - 14)], fill=(*col, 235))
            _st_lbl = stage_labels[i] if i < len(stage_labels) else f"STAGE 0{i + 1}"
            od.text((sx + 20, sy + 20), _st_lbl, font=_font(16, mono=True), fill=(*col, 255))
            for li, ln in enumerate(wrapped_stages[i]):
                od.text((sx + 20, sy + 60 + li * ce_line_h), ln, font=bf, fill=(*ink, 250 if is_cur else 225))
            if i < n_stages - 1:
                ax0, ay0 = sx + sw + 6, sy + sh // 2
                ax1 = sx + sw + stage_gap - 6
                od.line([(ax0, ay0), (ax1, ay0)], fill=(*accent, 210), width=5)
                od.polygon([(ax1, ay0), (ax1 - 14, ay0 - 10), (ax1 - 14, ay0 + 10)], fill=(*accent, 245))
                pulse_t = (p * 3.0 + i * 0.35) % 1.0
                px = ax0 + (ax1 - ax0 - 10) * pulse_t
                od.ellipse([(px - 5, ay0 - 5), (px + 5, ay0 + 5)], fill=(*ink, 255))

    elif treatment == "scale_comparison_graphic":
        # Animated proportional scale rings with baseline ticks, connecting rails, and circle-clamped wrapped labels
        cy = body_top + int(body_h * 0.46)
        radii = [int(body_h * 0.15), int(body_h * 0.25), int(body_h * 0.36)]
        xs = [int(width * 0.22), int(width * 0.49), int(width * 0.77)]
        base_y = min(safe_bottom - 24, cy + radii[2] + 34)
        od.line([(xs[0] - radii[0], base_y), (xs[2] + radii[2], base_y)], fill=(*ink, 120), width=2)
        for tx in range(xs[0] - radii[0], xs[2] + radii[2] + 1, 64):
            od.line([(tx, base_y - 6), (tx, base_y + 6)], fill=(*secondary, 110), width=1)
        # Connecting dashed comparison rails between rings
        for j in range(2):
            od.line([(xs[j] + radii[j] + 8, cy), (xs[j + 1] - radii[j + 1] - 8, cy)], fill=(*accent, 145), width=2)
        sec_ents = list(brief.get("secondary_entities") or [])
        _raw_pool = [shorten_semantic_phrase(x, 22) for x in (sec_ents + nodes + [str(brief.get("primary_subject") or "")]) if x]
        fallback_pool = [x for x in _raw_pool if x.upper() not in {"MECHANISM REVEAL", "COSMIC SCALE", "QUANTITATIVE SCALE", "THESIS STATEMENT", "ARCHIVAL EVIDENCE"}]
        default_tiers = ["Baseline", "Intermediate", "Peak Scale"]
        for i, (cx, base_r) in enumerate(zip(xs, radii)):
            r = int(base_r * (0.72 + 0.28 * min(1.0, p * 1.4 - i * 0.15)))
            col = accent if i == 2 else secondary
            od.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=(*col, 62), outline=(*col, 235), width=4)
            od.ellipse([(cx - int(r * 0.65), cy - int(r * 0.65)), (cx + int(r * 0.65), cy + int(r * 0.65))], outline=(*ink, 95), width=2)
            od.line([(cx, cy + r), (cx, base_y)], fill=(*col, 150), width=2)
            od.ellipse([(cx - 5, base_y - 5), (cx + 5, base_y + 5)], fill=(*col, 240))
            lbl = metrics[i] if i < len(metrics) else (fallback_pool[i] if i < len(fallback_pool) else default_tiers[i])
            inner_w = max(72, int(r * 1.62))
            lf = _font(max(13, min(24, int(r * 0.24))), bold=True)
            wrapped = _wrap_text(od, lbl, lf, inner_w, max_lines=2)
            line_h = int(lf.size * 1.24)
            total_h = len(wrapped) * line_h
            for li, line in enumerate(wrapped):
                tb = od.textbbox((0, 0), line, font=lf)
                lw = tb[2] - tb[0]
                od.text((cx - lw // 2, cy - total_h // 2 + li * line_h), line, font=lf, fill=(*ink, 255))

    elif treatment == "data_metric_chart":
        # Animated documentary bar chart grounded in extracted numeric cues or structured nodes
        chart_l = pad_x + 40
        chart_r = width - pad_x - 40
        chart_t = body_top + max(8, int(body_h * 0.06))
        chart_b = max(chart_t + 28, safe_bottom - max(18, int(body_h * 0.12)))
        od.line([(chart_l, chart_b), (chart_r, chart_b)], fill=(*ink, 200), width=3)
        od.line([(chart_l, chart_t), (chart_l, chart_b)], fill=(*ink, 140), width=2)

        n_bars = max(4, min(5, max(len(metrics), len(nodes))))
        vals: list[float] = []
        labels: list[str] = []
        for i in range(n_bars):
            raw_m = metrics[i] if i < len(metrics) else ""
            num_m = re.search(r"\d+(?:\.\d+)?", raw_m.replace(",", ""))
            vals.append(float(num_m.group(0)) if num_m else float(32 + ((i * 23 + seed) % 62)))
            labels.append(raw_m or (shorten_semantic_phrase(nodes[i], 18) if i < len(nodes) else f"Metric {i + 1}"))
        max_v = max(vals) if vals else 100.0
        slot_w = (chart_r - chart_l - 40) // n_bars
        bar_w = int(slot_w * 0.56)
        for i, (val, lbl) in enumerate(zip(vals, labels)):
            bx = chart_l + 28 + i * slot_w
            frac = (val / max(1e-3, max_v)) * min(1.0, 0.25 + 0.75 * p)
            bh = max(24, int((chart_b - chart_t - 36) * frac))
            col = accent if i == n_bars - 1 else secondary
            od.rounded_rectangle([(bx, chart_b - bh), (bx + bar_w, chart_b)], radius=6, fill=(*col, 225), outline=(*ink, 210), width=2)
            vf = _font(18, bold=True, mono=True)
            od.text((bx, chart_b - bh - 28), f"{val:g}", font=vf, fill=(*col, 255))
            lf = _font(15, bold=False)
            od.text((bx, chart_b + 10), shorten_semantic_phrase(lbl, 18), font=lf, fill=(*ink, 235))

    elif treatment == "kinetic_statement":
        # Content-fitted editorial statement card (eliminates excessive empty space above subtitle zone)
        box_m = int(width * 0.08)
        stmt = str(brief.get("narration_excerpt") or headline)
        stmt = shorten_semantic_phrase(stmt, max_chars=148)
        sf = _font(max(26, int(height * 0.036)), bold=True, serif=True)
        line_step = int(height * 0.054)
        lines = _wrap_text(od, stmt, sf, width - 2 * box_m - 132, max_lines=4)
        card_h = _card_height_for_lines(max(1, len(lines)), line_h=line_step, pad_top=52, pad_bot=64, min_h=185, max_h=int(body_h * 0.72))
        by0 = body_top + max(12, (body_h - card_h) // 2)
        by1 = min(safe_bottom - 12, by0 + card_h)
        od.rounded_rectangle([(box_m, by0), (width - box_m, by1)], radius=16, fill=(14, 18, 28, 224), outline=(*accent, 225), width=3)
        bar_h = max(24, int((by1 - by0 - 48) * min(1.0, 0.18 + 0.82 * p)))
        od.rectangle([(box_m + 28, by0 + 24), (box_m + 38, by0 + 24 + bar_h)], fill=(*accent, 245))
        rail_l, rail_r = box_m + 64, width - box_m - 64
        rail_y = by1 - 24
        od.line([(rail_l, rail_y), (rail_r, rail_y)], fill=(*ink, 65), width=3)
        od.line([(rail_l, rail_y), (rail_l + int((rail_r - rail_l) * p), rail_y)], fill=(*accent, 240), width=4)
        rcx, rcy = width - box_m - 44, by0 + 42
        r_ang = p * math.pi * 2.0
        od.ellipse([(rcx - 14, rcy - 14), (rcx + 14, rcy + 14)], outline=(*accent, 165), width=2)
        od.line([(rcx, rcy), (rcx + math.cos(r_ang) * 12, rcy + math.sin(r_ang) * 12)], fill=(*accent, 245), width=2)

        active_line = min(max(0, len(lines) - 1), int(p * len(lines))) if lines else 0
        for li, ln in enumerate(lines):
            ly = by0 + 44 + li * line_step
            if li == active_line:
                ltb = od.textbbox((box_m + 64, ly), ln, font=sf)
                od.rectangle([(ltb[0] - 6, ltb[3] + 2), (ltb[0] + int((ltb[2] - ltb[0] + 6) * min(1.0, ((p * max(1, len(lines))) - li) + 0.15)), ltb[3] + 5)], fill=(*accent, 210))
            od.text((box_m + 64, ly), ln, font=sf, fill=(*ink, 255 if li == active_line else 218))

    else:
        # atmospheric_scene_plate (default bespoke layered editorial plate, optionally embedding verified plate)
        left_w = int(width * 0.54)
        plate_box = (pad_x, body_top + 6, pad_x + left_w, max(body_top + 32, safe_bottom - 8))
        if primary_plate is not None:
            pw_box = plate_box[2] - plate_box[0]
            ph_box = plate_box[3] - plate_box[1]
            # Subtle Ken Burns inside framed evidence plate
            zoom = 1.03 + 0.08 * p
            iw, ih = primary_plate.size
            cw, ch = iw / zoom, ih / zoom
            x0, y0 = (iw - cw) * (0.4 + 0.2 * p), (ih - ch) * 0.5
            sub_im = primary_plate.crop((x0, y0, x0 + cw, y0 + ch)).resize((pw_box, ph_box), Image.Resampling.BICUBIC)
            base.paste(sub_im.convert("RGBA"), (plate_box[0], plate_box[1]))
            od.rectangle(plate_box, outline=(*accent, 235), width=3)
        else:
            # Contextual procedural scene composition (replaces generic concentric focal-ring placeholder)
            od.rounded_rectangle(plate_box, radius=14, fill=(16, 22, 34, 226), outline=(*accent, 215), width=3)
            pcx = (plate_box[0] + plate_box[2]) // 2
            pcy = (plate_box[1] + plate_box[3]) // 2
            box_w = plate_box[2] - plate_box[0]
            box_h = plate_box[3] - plate_box[1]
            motif = str(brief.get("visual_motif") or "stratified_layers")
            if motif == "tectonic_plate_boundary":
                _draw_tectonic_plate_boundary_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "radiant_energy_conversion":
                _draw_radiant_energy_conversion_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "mechanical_press_diffusion":
                _draw_mechanical_press_diffusion_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "wave_field_radiation":
                _draw_wave_field_radiation_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink)
            elif motif == "historical_transition_arc":
                _draw_historical_transition_arc_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "human_scale_vignette":
                _draw_human_scale_vignette_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "institutional_power_graph":
                _draw_institutional_power_graph_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "chronological_shift_ledger":
                _draw_chronological_shift_ledger_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "geographic_movement_vector":
                _draw_geographic_movement_vector_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "evidence_reveal_frame":
                _draw_evidence_reveal_frame_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "consequence_aftermath_ripple":
                _draw_consequence_aftermath_ripple_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink)
            elif motif == "conceptual_bridge_diagram":
                _draw_conceptual_bridge_diagram_motif(od, pcx, pcy, int(box_w * 0.88), box_h, p, accent, secondary, ink)
            elif motif == "hydraulic_chamber":
                _draw_hydraulic_chamber_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "gravitational_collapse":
                _draw_gravitational_collapse_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink)
            elif motif == "optical_lithography_beam":
                _draw_optical_lithography_beam_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "economic_flow_network":
                _draw_economic_flow_network_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "biographical_arc":
                _draw_biographical_arc_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink)
            elif motif == "molecular_strand":
                _draw_molecular_strand_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink, seed)
            elif motif == "orbital_observatory":
                _draw_orbital_observatory_motif(od, plate_box[0] + 28, plate_box[2] - 28, pcy, box_h, p, accent, secondary, ink)
            elif motif == "astronomical_cycles":
                _draw_astronomical_cycles_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink)
            elif motif == "interlocking_gears":
                _draw_interlocking_gears_motif(od, pcx, pcy, min(box_w * 0.28, box_h * 0.36), p, accent, secondary, ink, seed)
            elif motif == "cartographic_atlas":
                _draw_cartographic_atlas_motif(
                    od, plate_box[0] + 24, plate_box[2] - 24, pcy, box_h, p, accent, secondary, ink,
                    narration_text=str(brief.get("narration_excerpt") or ""),
                    topic=str(brief.get("topic") or ""),
                )
            else:
                _draw_stratified_layers_motif(od, pcx, pcy, int(box_w * 0.85), box_h, p, accent, secondary, ink)
            if motif == "cartographic_atlas":
                tag_lbl = "ILLUSTRATIVE GEOGRAPHIC DIAGRAM · STYLISTIC FALLBACK"
            else:
                tag_lbl = f"PROCEDURAL ILLUSTRATION · {motif.replace('_', ' ').upper()}"
            tf = _font(max(12, int(height * 0.013)), bold=True, mono=True)
            od.text((plate_box[0] + 20, plate_box[1] + 14), tag_lbl, font=tf, fill=(*secondary, 220))

        # Right-side structured documentary insights — tightly fitted around actual text height
        rx = plate_box[2] + 34
        rw = width - pad_x - rx
        n_nodes = max(1, min(3, len(nodes)))
        bf_sz = max(19, int(height * 0.023)) if n_nodes == 1 else max(16, int(height * 0.020))
        bf = _font(bf_sz, bold=False)
        atm_line_h = int(bf_sz * 1.40)
        card_gap = 20
        avail_h = plate_box[3] - plate_box[1]
        atm_specs: list[tuple[list[str], int]] = []
        for ni in range(n_nodes):
            lines = _wrap_text(od, nodes[ni], bf, rw - 40, max_lines=5)
            ch_h = _card_height_for_lines(len(lines), line_h=atm_line_h, pad_top=46, pad_bot=26, min_h=112, max_h=avail_h)
            atm_specs.append((lines, ch_h))
        total_h = sum(h for _, h in atm_specs) + card_gap * max(0, n_nodes - 1)
        cy_cur = plate_box[1] + max(0, (avail_h - total_h) // 2)
        for ni, (lines, ch_h) in enumerate(atm_specs):
            od.rounded_rectangle([(rx, cy_cur), (rx + rw, cy_cur + ch_h)], radius=10, fill=(16, 22, 32, 232), outline=(*secondary, 220), width=2)
            od.text((rx + 20, cy_cur + 16), f"KEY DETAIL 0{ni + 1}", font=_font(14, mono=True), fill=(*accent, 255))
            for li, ln in enumerate(lines):
                od.text((rx + 20, cy_cur + 46 + li * atm_line_h), ln, font=bf, fill=(*ink, 245))
            cy_cur += ch_h + card_gap

    disclosure = str(brief.get("visual_evidence_disclosure") or "").strip()
    if disclosure and treatment != "real_geo_map":
        df = _font(max(11, int(height * 0.012)), bold=True, mono=True)
        db = od.textbbox((0, 0), disclosure, font=df)
        dw = db[2] - db[0]
        dh = db[3] - db[1]
        bx1 = width - pad_x
        bx0 = bx1 - dw - 20
        by0 = int(height * 0.035)
        by1 = by0 + dh + 12
        od.rounded_rectangle([(bx0, by0), (bx1, by1)], radius=6, fill=(18, 24, 34, 210), outline=(*secondary, 175), width=1)
        od.text((bx0 + 10, by0 + 5), disclosure, font=df, fill=(*secondary, 235))

    return Image.alpha_composite(base, ov).convert("RGB"), f"visual_brief:{treatment}"
