"""UniverseInMinute v2.3 — Composable Lego FX Layers (CPU-Fast PIL/NumPy).

Strictly separated documentary visual primitives:
- `map_extrude`     : Real GeoJSON polygon 3D territory extrusion + glowing border draw-in + fill + verified lat/lon pin (zero fake coordinates).
- `timeline_bar`    : Chronology / years ONLY.
- `number_counter`  : Statistics / quantities ONLY.
- `quote_overlay`   : Full-bleed darkened photo + floating editorial serif quote (NEVER ugly flat Source Quote Cards).
- `doc_*`           : Distinct archival document FX (`doc_highlight`, `doc_stamp`, `doc_redact`, `doc_magnifying`, `doc_typewriter`, `doc_scroll`).
- `cutout_glow`     : Foreground subject card with crisp rim glow & soft shadow lift.
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


def _clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else (b if x > b else x)


def _ease_out_cubic(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_out_back(t: float, overshoot: float = 1.45) -> float:
    t = _clamp(t)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + overshoot * ((t - 1.0) ** 2)


# Distinct high-contrast color cycle so multiple territories/maps in ONE script never look identical
TERRITORY_COLOR_CYCLE: tuple[str, ...] = (
    "#4FD1FF",  # Cyan
    "#F59E0B",  # Amber Gold
    "#F43F5E",  # Crimson Rose
    "#34D399",  # Emerald
    "#A78BFA",  # Violet
    "#38BDF8",  # Sky Blue
    "#FB923C",  # Burnt Orange
    "#FACC15",  # Editorial Yellow
)


def pick_territory_color(index: int = 0, seed: int = 0, explicit_hex: str | None = None) -> str:
    if explicit_hex and explicit_hex.strip().startswith("#") and len(explicit_hex.strip()) == 7:
        return explicit_hex.strip()
    return TERRITORY_COLOR_CYCLE[(abs(int(index)) + abs(int(seed))) % len(TERRITORY_COLOR_CYCLE)]


def _hex_to_rgb(h: str, fallback: tuple[int, int, int] = (230, 179, 90)) -> tuple[int, int, int]:
    s = (h or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except Exception:
            pass
    return fallback


def _font(size: int, serif: bool = False, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ]
        if serif
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
    )
    for p in candidates:
        if pathlib.Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _project_lonlat(
    lon: float,
    lat: float,
    bbox: tuple[float, float, float, float],
    rect: tuple[int, int, int, int],
) -> tuple[float, float]:
    min_lon, min_lat, max_lon, max_lat = bbox
    rx, ry, rw, rh = rect
    span_lon = max(1e-4, max_lon - min_lon)
    span_lat = max(1e-4, max_lat - min_lat)
    nx = (lon - min_lon) / span_lon
    ny = 1.0 - (lat - min_lat) / span_lat
    return rx + nx * rw, ry + ny * rh


def _extract_polygons(geojson_obj: dict[str, Any], target_name: str = "") -> list[list[tuple[float, float]]]:
    """Extract exterior polygon rings from a real GeoJSON Feature/FeatureCollection."""
    features = geojson_obj.get("features") if geojson_obj.get("type") == "FeatureCollection" else [geojson_obj]
    low_target = (target_name or "").strip().lower()
    rings: list[list[tuple[float, float]]] = []
    for feat in features or []:
        props = feat.get("properties") or {}
        if low_target:
            names = " ".join(str(props.get(k) or "") for k in ("NAME", "name", "ADMIN", "admin", "ISO_A3")).lower()
            if low_target not in names:
                continue
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "Polygon" and coords:
            rings.append([(float(p[0]), float(p[1])) for p in coords[0]])
        elif gtype == "MultiPolygon":
            for poly in coords:
                if poly and poly[0]:
                    rings.append([(float(p[0]), float(p[1])) for p in poly[0]])
    return rings


def render_map_extrude_layer(
    canvas: Image.Image,
    geojson_data: dict[str, Any] | str | None,
    *,
    progress: float = 1.0,
    target_name: str = "",
    accent_hex: str | None = None,
    territory_index: int = 0,
    variant_seed: int = 0,
    pin_lonlat: tuple[float, float] | None = None,
    pin_label: str = "",
    extrude_depth: int = 14,
) -> Image.Image:
    """Real GeoJSON 3D territory extrusion + translucent fill + glowing border draw-in + verified pin."""
    if not geojson_data:
        return canvas
    if isinstance(geojson_data, str):
        p = pathlib.Path(geojson_data)
        if not p.exists():
            return canvas
        geojson_data = json.loads(p.read_text(encoding="utf-8"))

    rings = _extract_polygons(geojson_data, target_name=target_name)
    if not rings:
        return canvas

    w, h = canvas.size
    chosen_hex = pick_territory_color(territory_index, variant_seed, explicit_hex=accent_hex)
    accent = _hex_to_rgb(chosen_hex, (79, 209, 255))
    all_pts = [pt for ring in rings for pt in ring]
    lons = [p[0] for p in all_pts]
    lats = [p[1] for p in all_pts]
    pad_lon = max(2.0, (max(lons) - min(lons)) * 0.14)
    pad_lat = max(2.0, (max(lats) - min(lats)) * 0.14)
    bbox = (min(lons) - pad_lon, min(lats) - pad_lat, max(lons) + pad_lon, max(lats) + pad_lat)
    rect = (int(w * 0.10), int(h * 0.14), int(w * 0.80), int(h * 0.72))

    base = canvas.convert("RGBA")
    t = _ease_out_cubic(progress)
    t_rise = _ease_out_back(min(1.0, progress * 1.15), overshoot=1.15)
    depth = max(2, int(round(extrude_depth * _clamp(t_rise, 0.1, 1.25))))

    # Subtle dark map grid backdrop
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for i in range(1, 8):
        gx = int(rect[0] + rect[2] * i / 8)
        gy = int(rect[1] + rect[3] * i / 8)
        gd.line([(gx, rect[1]), (gx, rect[1] + rect[3])], fill=(255, 255, 255, 16), width=1)
        gd.line([(rect[0], gy), (rect[0] + rect[2], gy)], fill=(255, 255, 255, 16), width=1)
    base = Image.alpha_composite(base, grid)

    # 3D stepped extrusion stack + translucent color fill
    ext_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ed = ImageDraw.Draw(ext_layer)
    for ring in rings:
        scr = [_project_lonlat(lon, lat, bbox, rect) for lon, lat in ring]
        if len(scr) < 3:
            continue
        for step in range(depth, 0, -2):
            shifted = [(x + step * 0.6, y + step) for (x, y) in scr]
            falloff = max(0.18, 0.48 - (step / max(1, depth)) * 0.28)
            ed.polygon(shifted, fill=(int(accent[0] * falloff), int(accent[1] * falloff), int(accent[2] * falloff), 195))
        ed.polygon(scr, fill=(accent[0], accent[1], accent[2], int(88 * t)))
    base = Image.alpha_composite(base, ext_layer)

    # True SCREEN-BLEND inner glow radiating INSIDE the extruded territory (clipped strictly to polygon mask)
    poly_mask = Image.new("L", (w, h), 0)
    pmd = ImageDraw.Draw(poly_mask)
    inner_edge = Image.new("RGB", (w, h), (0, 0, 0))
    ied = ImageDraw.Draw(inner_edge)
    for ring in rings:
        scr = [_project_lonlat(lon, lat, bbox, rect) for lon, lat in ring]
        if len(scr) < 3:
            continue
        pmd.polygon(scr, fill=255)
        # Bright inner rim stroke that blurs inward
        ied.line(scr, fill=accent, width=18, joint="curve")
        # Soft radial core bloom from polygon centroid
        cx = sum(pt[0] for pt in scr) / len(scr)
        cy = sum(pt[1] for pt in scr) / len(scr)
        rr = max(24, int(max(max(pt[0] for pt in scr) - min(pt[0] for pt in scr), max(pt[1] for pt in scr) - min(pt[1] for pt in scr)) * 0.42))
        ied.ellipse([(cx - rr, cy - rr), (cx + rr, cy + rr)], fill=(int(accent[0] * 0.45), int(accent[1] * 0.45), int(accent[2] * 0.45)))
    inner_blur = inner_edge.filter(ImageFilter.GaussianBlur(radius=18))
    # Screen-blend inner glow clipped strictly inside polygon mask
    base_rgb = base.convert("RGB")
    screened = ImageChops.screen(base_rgb, inner_blur)
    # Scale mask opacity by animation progress so inner glow blooms alive as territory extrudes
    glow_strength = _clamp(t * 0.88)
    scaled_mask = poly_mask.point(lambda px: int(px * glow_strength))
    base_rgb = Image.composite(screened, base_rgb, scaled_mask)
    base = base_rgb.convert("RGBA")

    # Animated glowing border draw-in (screen-blended outer aura)
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gld = ImageDraw.Draw(glow)
    for ring in rings:
        scr = [_project_lonlat(lon, lat, bbox, rect) for lon, lat in ring]
        count = max(2, int(len(scr) * t))
        seg = scr[:count]
        gld.line(seg, fill=(accent[0], accent[1], accent[2], 220), width=7, joint="curve")
    glow_blur = glow.filter(ImageFilter.GaussianBlur(radius=6))
    base = Image.alpha_composite(base, glow_blur)

    crisp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(crisp)
    for ring in rings:
        scr = [_project_lonlat(lon, lat, bbox, rect) for lon, lat in ring]
        count = max(2, int(len(scr) * t))
        cd.line(scr[:count], fill=(245, 250, 255, 240), width=2, joint="curve")
    base = Image.alpha_composite(base, crisp)

    # Optional verified lat/lon coordinate pin ONLY when real coordinates passed
    if pin_lonlat is not None and t > 0.35:
        px, py = _project_lonlat(pin_lonlat[0], pin_lonlat[1], bbox, rect)
        pin_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pin_layer)
        pulse_r = int(14 + 12 * math.sin(progress * math.pi * 4))
        pd.ellipse([(px - pulse_r, py - pulse_r), (px + pulse_r, py + pulse_r)], outline=(accent[0], accent[1], accent[2], 180), width=2)
        pd.ellipse([(px - 6, py - 6), (px + 6, py + 6)], fill=(255, 255, 255, 255), outline=(accent[0], accent[1], accent[2], 255), width=2)
        if pin_label:
            f = _font(max(18, int(h * 0.028)), serif=False, bold=True)
            tb = pd.textbbox((0, 0), pin_label, font=f)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            lx = int(px + 16)
            if lx + tw + 16 > w - 16:
                lx = int(px - tw - 24)
            ly = int(py - th // 2 - 4)
            pd.rounded_rectangle([(lx - 8, ly - 4), (lx + tw + 8, ly + th + 6)], radius=6, fill=(8, 12, 20, 210), outline=(accent[0], accent[1], accent[2], 140), width=1)
            pd.text((lx, ly), pin_label, font=f, fill=(255, 255, 255, 250))
        base = Image.alpha_composite(base, pin_layer)

    return base.convert("RGB")


def render_timeline_bar(
    canvas: Image.Image,
    items: list[tuple[str, str]],
    *,
    progress: float = 1.0,
    accent_hex: str = "#E6B35A",
) -> Image.Image:
    """Chronology / years ONLY — clean horizontal progress track with animated milestone nodes."""
    if not items:
        return canvas
    w, h = canvas.size
    accent = _hex_to_rgb(accent_hex)
    base = canvas.convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    x0, x1 = int(w * 0.10), int(w * 0.90)
    y = int(h * 0.78)
    d.line([(x0, y), (x1, y)], fill=(255, 255, 255, 85), width=4)
    fill_x = int(x0 + (x1 - x0) * _ease_out_cubic(progress))
    d.line([(x0, y), (fill_x, y)], fill=(accent[0], accent[1], accent[2], 245), width=5)

    n = len(items)
    fy = _font(max(20, int(h * 0.036)), serif=False, bold=True)
    fl = _font(max(15, int(h * 0.024)), serif=False, bold=False)
    for idx, (year, label) in enumerate(items):
        frac = 0.0 if n == 1 else idx / (n - 1)
        nx = int(x0 + (x1 - x0) * frac)
        lit = _clamp(progress) >= frac * 0.92
        local_pop = _ease_out_back(_clamp((progress - frac * 0.85) / 0.18), overshoot=1.6) if lit else 0.0
        r = int(7 + 5 * _clamp(local_pop, 0.0, 1.35)) if lit else 7
        col = (accent[0], accent[1], accent[2], 255) if lit else (160, 170, 185, 190)
        d.ellipse([(nx - r, y - r), (nx + r, y + r)], fill=col, outline=(12, 16, 24, 255), width=2)
        yb = d.textbbox((0, 0), year, font=fy)
        yw = yb[2] - yb[0]
        d.text((nx - yw // 2, y - 46), year, font=fy, fill=(255, 255, 255, 245 if lit else 140))
        short_lbl = label[:22]
        lb = d.textbbox((0, 0), short_lbl, font=fl)
        lw = lb[2] - lb[0]
        d.text((nx - lw // 2, y + 18), short_lbl, font=fl, fill=(226, 232, 240, 225 if lit else 120))

    return Image.alpha_composite(base, ov).convert("RGB")


def render_number_counter(
    canvas: Image.Image,
    target_value: float,
    *,
    prefix: str = "",
    suffix: str = "",
    label: str = "",
    progress: float = 1.0,
    accent_hex: str = "#F59E0B",
) -> Image.Image:
    """Statistics / quantities ONLY — smooth eased count-up hero metric."""
    w, h = canvas.size
    accent = _hex_to_rgb(accent_hex)
    t = _ease_out_cubic(progress)
    val = target_value * t
    num_str = f"{int(round(val)):,}" if abs(target_value) >= 10 and float(target_value).is_integer() else f"{val:,.1f}"
    hero_txt = f"{prefix}{num_str}{suffix}"

    base = canvas.convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    fh = _font(max(44, int(h * 0.14)), serif=False, bold=True)
    fl = _font(max(18, int(h * 0.032)), serif=False, bold=False)
    hb = d.textbbox((0, 0), hero_txt, font=fh)
    hw, hh = hb[2] - hb[0], hb[3] - hb[1]
    hx, hy = (w - hw) // 2, int(h * 0.36)

    # Subtle glow backing
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.text((hx, hy), hero_txt, font=fh, fill=(accent[0], accent[1], accent[2], 150))
    base = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=12)))

    d.text((hx, hy), hero_txt, font=fh, fill=(255, 255, 255, 255))
    d.rectangle([(hx, hy + hh + 14), (hx + int(hw * t), hy + hh + 20)], fill=(accent[0], accent[1], accent[2], 240))
    if label:
        lb = d.textbbox((0, 0), label, font=fl)
        lw = lb[2] - lb[0]
        d.text(((w - lw) // 2, hy + hh + 34), label, font=fl, fill=(226, 232, 240, 235))

    return Image.alpha_composite(base, ov).convert("RGB")


def render_quote_overlay(
    canvas: Image.Image,
    quote_text: str,
    *,
    attribution: str = "",
    progress: float = 1.0,
    accent_hex: str = "#E6B35A",
) -> Image.Image:
    """Full-bleed darkened backdrop + floating editorial serif quote (NO ugly flat quote box)."""
    w, h = canvas.size
    accent = _hex_to_rgb(accent_hex)
    t = _ease_out_cubic(progress)
    alpha = int(255 * t)

    base = canvas.convert("RGBA")
    shade = Image.new("RGBA", (w, h), (6, 9, 14, int(155 * t)))
    base = Image.alpha_composite(base, shade)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    fq = _font(max(24, int(h * 0.052)), serif=True, bold=False)
    fa = _font(max(16, int(h * 0.026)), serif=False, bold=True)

    max_w = int(w * 0.72)
    words = (quote_text or "").strip().split()
    lines: list[str] = []
    cur = ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if d.textbbox((0, 0), cand, font=fq)[2] <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)

    line_h = int(h * 0.072)
    total_h = len(lines) * line_h
    x = int(w * 0.14)
    y0 = (h - total_h) // 2 - 12

    d.rectangle([(x - 24, y0), (x - 16, y0 + int(total_h * t))], fill=(accent[0], accent[1], accent[2], alpha))
    for i, ln in enumerate(lines[:5]):
        lt = _ease_out_cubic(_clamp((progress - i * 0.12) / 0.55))
        slide_y = int((1.0 - lt) * 18)
        d.text((x, y0 + i * line_h + slide_y), ln, font=fq, fill=(248, 250, 252, int(255 * lt)))
    if attribution:
        d.text((x, y0 + len(lines[:5]) * line_h + 18), f"— {attribution}", font=fa, fill=(accent[0], accent[1], accent[2], alpha))

    return Image.alpha_composite(base, ov).convert("RGB")


def render_doc_fx_overlay(
    canvas: Image.Image,
    fx_mode: str,
    *,
    label_text: str = "ARCHIVE RECORD",
    progress: float = 1.0,
    accent_hex: str = "#FACC15",
) -> Image.Image:
    """Distinct archival document FX (`doc_highlight`, `doc_stamp`, `doc_redact`, `doc_magnifying`, `doc_typewriter`, `doc_scroll`)."""
    w, h = canvas.size
    accent = _hex_to_rgb(accent_hex, (250, 204, 21))
    t = _ease_out_cubic(progress)
    base = canvas.convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if fx_mode == "doc_stamp":
        stamp_w, stamp_h = int(w * 0.28), int(h * 0.11)
        box = Image.new("RGBA", (stamp_w, stamp_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        s_alpha = int(240 * _clamp(progress * 2.2))
        bd.rectangle([(4, 4), (stamp_w - 4, stamp_h - 4)], outline=(220, 52, 52, s_alpha), width=6)
        fs = _font(max(20, int(h * 0.044)), serif=False, bold=True)
        txt = (label_text or "VERIFIED").upper()[:16]
        tb = bd.textbbox((0, 0), txt, font=fs)
        bd.text(((stamp_w - (tb[2] - tb[0])) // 2, (stamp_h - (tb[3] - tb[1])) // 2 - 4), txt, font=fs, fill=(220, 52, 52, s_alpha))
        # Real kinetic slam: 2.1x scale -> 1.0x settle with elastic bounce
        slam_scale = 1.0 + 1.1 * (1.0 - _clamp(_ease_out_back(progress, overshoot=0.95), 0.0, 1.08))
        sw, sh = max(20, int(stamp_w * slam_scale)), max(12, int(stamp_h * slam_scale))
        scaled = box.resize((sw, sh), resample=Image.BICUBIC)
        angle = 9 + (abs(hash(txt)) % 9)  # varies subtly across stamps
        rot = scaled.rotate(angle, resample=Image.BICUBIC, expand=True)
        px = w - rot.width - int(w * 0.08) + int((1.0 - t) * 18)
        py = int(h * 0.12) - int((1.0 - t) * 20)
        ov.paste(rot, (max(8, px), max(8, py)), rot)
    elif fx_mode == "doc_redact":
        bx0, by0 = int(w * 0.16), int(h * 0.44)
        bw, bh = int(w * 0.68), int(h * 0.065)
        bar_w = int(bw * (1.0 - t * 0.55))  # partially slides away to reveal evidence
        d.rectangle([(bx0, by0), (bx0 + bar_w, by0 + bh)], fill=(12, 12, 14, 240))
    elif fx_mode == "doc_magnifying":
        # Smooth curved sweep + subtle glass tint (never a rigid linear slide)
        cx = int(w * (0.28 + 0.44 * _ease_out_cubic(progress)))
        cy = int(h * (0.48 + 0.07 * math.sin(progress * math.pi * 2.0)))
        r = int(min(w, h) * 0.15)
        d.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=(255, 255, 255, 24), outline=(accent[0], accent[1], accent[2], 240), width=5)
        d.line([(cx + int(r * 0.72), cy + int(r * 0.72)), (cx + int(r * 1.28), cy + int(r * 1.28))], fill=(accent[0], accent[1], accent[2], 240), width=10)
    elif fx_mode == "doc_typewriter":
        ft = _font(max(18, int(h * 0.036)), serif=True, bold=False)
        shown = label_text[: max(1, int(len(label_text) * t))]
        cursor = "_" if int(progress * 10) % 2 == 0 else ""
        d.rectangle([(int(w * 0.08), int(h * 0.78)), (int(w * 0.92), int(h * 0.89))], fill=(8, 12, 18, 210))
        d.text((int(w * 0.11), int(h * 0.805)), shown + cursor, font=ft, fill=(248, 250, 252, 245))
    else:
        # doc_highlight / doc_scroll / doc_fold default: crisp horizontal marker sweep
        bx0, by0 = int(w * 0.16), int(h * 0.48)
        bw, bh = int(w * 0.68 * t), int(h * 0.068)
        d.rectangle([(bx0, by0), (bx0 + bw, by0 + bh)], fill=(accent[0], accent[1], accent[2], 125))
        d.rectangle([(bx0, by0 + bh - 4), (bx0 + bw, by0 + bh)], fill=(accent[0], accent[1], accent[2], 240))

    return Image.alpha_composite(base, ov).convert("RGB")


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    fill: tuple[int, int, int, int],
    width: int = 5,
    dash_len: float = 16.0,
    gap_len: float = 10.0,
    progress: float = 1.0,
) -> tuple[float, float]:
    """Draw animated dashed line from p0 toward p1; returns current endpoint."""
    t = _clamp(progress)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return p0
    max_d = dist * t
    ux, uy = dx / dist, dy / dist
    cur = 0.0
    while cur < max_d:
        seg_end = min(max_d, cur + dash_len)
        sx, sy = p0[0] + ux * cur, p0[1] + uy * cur
        ex, ey = p0[0] + ux * seg_end, p0[1] + uy * seg_end
        draw.line([(sx, sy), (ex, ey)], fill=fill, width=width)
        cur += dash_len + gap_len
    return (p0[0] + ux * max_d, p0[1] + uy * max_d)


def _draw_elbow_callout(
    draw: ImageDraw.ImageDraw,
    anchor: tuple[float, float],
    elbow: tuple[float, float],
    end_x: float,
    label: str,
    accent: tuple[int, int, int],
    *,
    font_size: int = 22,
    progress: float = 1.0,
) -> None:
    """Crisp angled elbow leader callout pointing directly at a verified coordinate."""
    t = _ease_out_cubic(progress)
    if t <= 0.05:
        return
    alpha = int(250 * t)
    ax, ay = anchor
    ex, ey = elbow
    draw.ellipse([(ax - 7, ay - 7), (ax + 7, ay + 7)], fill=(255, 255, 255, alpha), outline=(accent[0], accent[1], accent[2], alpha), width=3)
    draw.line([(ax, ay), (ex, ey), (end_x, ey)], fill=(255, 255, 255, alpha), width=3)
    f = _font(font_size, serif=False, bold=True)
    tb = draw.textbbox((0, 0), label, font=f)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    tx = min(ex, end_x) + 6 if end_x >= ex else end_x
    ty = ey - th - 10
    draw.rounded_rectangle([(tx - 8, ty - 5), (tx + tw + 8, ty + th + 6)], radius=5, fill=(10, 12, 16, int(225 * t)), outline=(accent[0], accent[1], accent[2], int(220 * t)), width=2)
    draw.text((tx, ty), label, font=f, fill=(accent[0], accent[1], accent[2], alpha))


def render_terrain_map_mode(
    terrain_bg: Image.Image,
    polygons_px: list[dict[str, Any]],
    *,
    style_mode: str = "satellite_glow",
    dashed_routes: list[dict[str, Any]] | None = None,
    callouts: list[dict[str, Any]] | None = None,
    frontline_markers: list[dict[str, Any]] | None = None,
    progress: float = 1.0,
) -> Image.Image:
    """Shorts-inspired real-terrain map engine (3 distinct anti-template styles).

    style_mode:
      - `satellite_glow`     : Warm satellite relief + Screen-blend inner glow + neon border (Short 1 look)
      - `monochrome_measure` : Desaturated grey relief + multi-color translucent regions + dashed lines + elbow callouts (Short 2 look)
      - `rival_frontline`    : Natural satellite relief + bold rival multi-color fills + moving frontline badges (Short 3 look)
    polygons_px items: { "pts": [(x, y), ...], "color": "#F59E0B", "fill_alpha": 105, "border_width": 4, "label": "" }
    """
    from PIL import ImageEnhance

    w, h = terrain_bg.size
    t = _ease_out_cubic(progress)
    base_rgb = terrain_bg.convert("RGB")
    if style_mode == "monochrome_measure":
        base_rgb = ImageEnhance.Color(base_rgb).enhance(0.08)
        base_rgb = ImageEnhance.Brightness(base_rgb).enhance(0.72)
        base_rgb = ImageEnhance.Contrast(base_rgb).enhance(1.22)
    elif style_mode == "satellite_glow":
        base_rgb = ImageEnhance.Brightness(base_rgb).enhance(0.78)
        base_rgb = ImageEnhance.Contrast(base_rgb).enhance(1.12)
    else:
        base_rgb = ImageEnhance.Brightness(base_rgb).enhance(0.88)

    base = base_rgb.convert("RGBA")

    # Render each polygon region with translucent fill (terrain shows through!) + Screen-blend inner glow
    for idx, poly in enumerate(polygons_px):
        pts = poly.get("pts") or []
        if len(pts) < 3:
            continue
        col_hex = poly.get("color") or pick_territory_color(idx)
        accent = _hex_to_rgb(col_hex)
        fill_a = int(poly.get("fill_alpha", 98) * t)
        bw = int(poly.get("border_width", 5))

        # Translucent color tint over real terrain so mountains/texture remain visible
        fill_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fill_ov)
        fd.polygon(pts, fill=(accent[0], accent[1], accent[2], fill_a))
        base = Image.alpha_composite(base, fill_ov)

        # True Screen-blend inner glow clipped inside polygon
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        inner = Image.new("RGB", (w, h), (0, 0, 0))
        ImageDraw.Draw(inner).line(pts + [pts[0]], fill=accent, width=22, joint="curve")
        inner_b = inner.filter(ImageFilter.GaussianBlur(radius=16))
        cur_rgb = base.convert("RGB")
        scr = ImageChops.screen(cur_rgb, inner_b)
        scaled_m = mask.point(lambda px: int(px * _clamp(t * 0.85)))
        base = Image.composite(scr, cur_rgb, scaled_m).convert("RGBA")

        # Glowing outer neon border draw-in
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gld = ImageDraw.Draw(glow)
        closed = pts + [pts[0]]
        count = max(2, int(len(closed) * t))
        seg = closed[:count]
        gld.line(seg, fill=(accent[0], accent[1], accent[2], 235), width=bw + 6, joint="curve")
        base = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=6)))

        crisp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(crisp).line(seg, fill=(255, 255, 255, 245) if style_mode == "monochrome_measure" else (accent[0], accent[1], accent[2], 255), width=max(2, bw - 1), joint="curve")
        base = Image.alpha_composite(base, crisp)

        lbl = str(poly.get("label") or "").strip()
        if lbl and t > 0.35:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            fl = _font(max(22, int(h * 0.052)), serif=False, bold=True)
            td = ImageDraw.Draw(base)
            tb = td.textbbox((0, 0), lbl, font=fl)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            td.text((cx - tw / 2 + 2, cy - th / 2 + 2), lbl, font=fl, fill=(0, 0, 0, 200))
            td.text((cx - tw / 2, cy - th / 2), lbl, font=fl, fill=(255, 255, 255, int(250 * t)))

    # Dashed route / measurement lines (Short 2 style)
    if dashed_routes:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ov)
        for rt in dashed_routes:
            col = _hex_to_rgb(rt.get("color", "#EF4444"))
            _draw_dashed_line(
                rd,
                rt["p0"],
                rt["p1"],
                fill=(col[0], col[1], col[2], 245),
                width=int(rt.get("width", 5)),
                progress=progress,
            )
        base = Image.alpha_composite(base, ov)

    # Angled elbow callout leaders pointing to exact points (Short 2 style)
    if callouts:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(ov)
        for co in callouts:
            col = _hex_to_rgb(co.get("color", "#FACC15"))
            _draw_elbow_callout(
                cd,
                co["anchor"],
                co["elbow"],
                co["end_x"],
                co["label"],
                col,
                font_size=int(co.get("font_size", 22)),
                progress=progress,
            )
        base = Image.alpha_composite(base, ov)

    # Moving frontline markers / badges (Short 3 style)
    if frontline_markers:
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        md = ImageDraw.Draw(ov)
        for mk in frontline_markers:
            p0, p1 = mk["start"], mk["end"]
            mx = p0[0] + (p1[0] - p0[0]) * t
            my = p0[1] + (p1[1] - p0[1]) * t
            col = _hex_to_rgb(mk.get("color", "#F43F5E"))
            bw_m, bh_m = int(mk.get("w", 46)), int(mk.get("h", 30))
            x0, y0 = int(mx - bw_m / 2), int(my - bh_m / 2)
            md.rounded_rectangle([(x0 + 2, y0 + 3), (x0 + bw_m + 2, y0 + bh_m + 3)], radius=4, fill=(0, 0, 0, 170))
            md.rounded_rectangle([(x0, y0), (x0 + bw_m, y0 + bh_m)], radius=4, fill=(col[0], col[1], col[2], 250), outline=(255, 255, 255, 245), width=2)
            tag = str(mk.get("tag") or "").upper()[:4]
            if tag:
                ft = _font(14, serif=False, bold=True)
                tb = md.textbbox((0, 0), tag, font=ft)
                md.text((mx - (tb[2] - tb[0]) / 2, my - (tb[3] - tb[1]) / 2 - 1), tag, font=ft, fill=(255, 255, 255, 250))
        base = Image.alpha_composite(base, ov)

    return base.convert("RGB")
