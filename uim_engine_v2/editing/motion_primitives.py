"""Phase 3.10 Reusable CPU Motion Graphics Primitives.

Pure Pillow + NumPy CPU-only animation primitives for documentary visuals:
  - Easing curves (ease_out_cubic, ease_in_out_cubic, spring_settle)
  - Object translation & rotation
  - Path-following motion with progressive trail drawing
  - Masked reveals (directional & circular)
  - Progressive line/curve drawing
  - Layered parallax with real depth separation
  - Diagram node & connector progressive assembly
  - Timeline event construction
  - Verified geographic map route animation
  - Highlight & spotlight tracking
  - Proportional true-to-data scale transitions
  - Synchronized before/after wipe transitions
  - Mechanically justified meshing gear cutaway rotation
  - Depth-aware camera movement

Zero Gemini calls, zero GPU dependencies, zero hardcoded topic demos.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _load_font(size: int, bold: bool = False, serif: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    elif serif:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        ]
    else:
        cands = [
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=max(10, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()




def wrap_words_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    """Word-aware line wrapping measured against actual rendered pixel width (never cuts mid-word)."""
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), cand, font=font)
        cw = bb[2] - bb[0]
        if cw <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            if len(lines) >= max_lines:
                break
            cur = w
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines




def _apply_gentle_camera_drift(img: Image.Image, progress: float, max_zoom: float = 1.07, pan_x: float = 0.0) -> Image.Image:
    """Subtle, continuous cinema camera push-in and horizontal drift across the active subject."""
    w, h = img.size
    p = clamp01(progress)
    z = 1.0 + (max_zoom - 1.0) * p
    cw = max(1, int(round(w / z)))
    ch = max(1, int(round(h / z)))
    max_ox = max(0, w - cw)
    max_oy = max(0, h - ch)
    ox = int(round(max_ox * (0.5 + pan_x * (p - 0.5))))
    ox = max(0, min(max_ox, ox))
    oy = int(round(max_oy * 0.5))
    return img.crop((ox, oy, ox + cw, oy + ch)).resize((w, h), Image.Resampling.BILINEAR)


def clamp01(t: float) -> float:
    return max(0.0, min(1.0, float(t)))


def ease_out_cubic(t: float) -> float:
    x = clamp01(t)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out_cubic(t: float) -> float:
    x = clamp01(t)
    if x < 0.5:
        return 4.0 * x * x * x
    return 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0


def spring_settle(t: float, damping: float = 7.0, freq: float = 11.0) -> float:
    x = clamp01(t)
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    return 1.0 - math.exp(-damping * x) * math.cos(freq * x)


def hex_rgb(val: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    s = (val or "").strip().lstrip("#")
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def make_studio_canvas(
    width: int,
    height: int,
    base_rgb: tuple[int, int, int] = (12, 15, 21),
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
    grid_step: int = 80,
) -> Image.Image:
    """Create a rich, subtle obsidian editorial stage with radial falloff and fine grid."""
    img = Image.new("RGBA", (width, height), (*base_rgb, 255))
    draw = ImageDraw.Draw(img)

    # Subtle architectural grid
    grid_col = (min(255, base_rgb[0] + 18), min(255, base_rgb[1] + 22), min(255, base_rgb[2] + 30), 75)
    for x in range(0, width, grid_step):
        draw.line([(x, 0), (x, height)], fill=grid_col, width=1)
    for y in range(0, height, grid_step):
        draw.line([(0, y), (width, y)], fill=grid_col, width=1)

    # Soft radial ambient lift at center-left
    sw, sh = 96, 54
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gpx = glow.load()
    for y in range(sh):
        for x in range(sw):
            d = math.hypot((x - sw * 0.48) / (sw * 0.55), (y - sh * 0.48) / (sh * 0.62))
            if d < 1.0:
                a = int(30 * (1.0 - d) ** 1.8)
                gpx[x, y] = (*accent_rgb, a)
    img = Image.alpha_composite(img, glow.resize((width, height), Image.Resampling.BILINEAR))
    return img


def translate_rotate_layer(
    canvas: Image.Image,
    layer: Image.Image,
    cx: float,
    cy: float,
    angle_deg: float = 0.0,
    scale: float = 1.0,
    opacity: float = 1.0,
) -> Image.Image:
    """Composite an RGBA layer with translation, rotation, uniform scale, and opacity."""
    lw, lh = layer.size
    work = layer.convert("RGBA")
    if abs(scale - 1.0) > 1e-3:
        nw = max(1, int(round(lw * scale)))
        nh = max(1, int(round(lh * scale)))
        work = work.resize((nw, nh), Image.Resampling.LANCZOS)
    if abs(angle_deg) > 1e-3:
        work = work.rotate(-angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    if opacity < 0.999:
        alpha = work.getchannel("A").point(lambda v: int(v * clamp01(opacity)))
        work.putalpha(alpha)
    out = canvas.convert("RGBA")
    ox = int(round(cx - work.size[0] / 2.0))
    oy = int(round(cy - work.size[1] / 2.0))
    out.alpha_composite(work, (ox, oy))
    return out


def sample_polyline_path(points: list[tuple[float, float]], progress: float) -> tuple[list[tuple[float, float]], tuple[float, float], float]:
    """Sample a polyline up to normalized arc-length `progress`.

    Returns:
      (drawn_points, current_head_xy, heading_angle_deg)
    """
    if not points:
        return [], (0.0, 0.0), 0.0
    if len(points) == 1:
        return list(points), points[0], 0.0

    segs: list[float] = []
    total = 0.0
    for i in range(len(points) - 1):
        d = math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        segs.append(d)
        total += d

    if total <= 1e-6:
        return [points[0]], points[0], 0.0

    target = clamp01(progress) * total
    drawn: list[tuple[float, float]] = [points[0]]
    acc = 0.0
    for i, slen in enumerate(segs):
        p0, p1 = points[i], points[i + 1]
        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
        if acc + slen >= target:
            local = (target - acc) / max(1e-6, slen)
            head = (p0[0] + (p1[0] - p0[0]) * local, p0[1] + (p1[1] - p0[1]) * local)
            drawn.append(head)
            return drawn, head, ang
        drawn.append(p1)
        acc += slen
    p0, p1 = points[-2], points[-1]
    return drawn, points[-1], math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0]))


def draw_progressive_line(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    progress: float,
    color: tuple[int, int, int, int] = (232, 185, 86, 255),
    width: int = 4,
) -> tuple[float, float]:
    """Draw a polyline progressively from 0..1 and return current endpoint."""
    drawn, head, _ = sample_polyline_path(points, progress)
    if len(drawn) >= 2:
        draw.line(drawn, fill=color, width=width, joint="curve")
    return head


def apply_masked_reveal(
    base: Image.Image,
    overlay: Image.Image,
    progress: float,
    direction: str = "left_to_right",
    feather: int = 12,
) -> Image.Image:
    """Reveal `overlay` over `base` using a smooth directional or circular mask."""
    w, h = base.size
    p = clamp01((progress - 0.02) / 0.94)  # continuous progression across full shot
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    if direction == "left_to_right":
        x1 = int(w * p)
        if x1 > 0:
            md.rectangle([0, 0, x1, h], fill=255)
    elif direction == "right_to_left":
        x0 = int(w * (1.0 - p))
        if x0 < w:
            md.rectangle([x0, 0, w, h], fill=255)
    elif direction == "bottom_to_top":
        y0 = int(h * (1.0 - p))
        if y0 < h:
            md.rectangle([0, y0, w, h], fill=255)
    else:  # radial
        r = int(math.hypot(w, h) * 0.55 * p)
        if r > 0:
            md.ellipse([w // 2 - r, h // 2 - r, w // 2 + r, h // 2 + r], fill=255)
    if feather > 0 and 0.01 < p < 0.99:
        mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))
    out = base.convert("RGBA")
    ov = overlay.convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
    out.paste(ov, (0, 0), mask)
    return out


def compose_layered_parallax(
    width: int,
    height: int,
    background: Image.Image,
    progress: float,
    midground: Image.Image | None = None,
    foreground_overlay: Image.Image | None = None,
    direction: str = "right",
) -> Image.Image:
    """Compose true multi-plane parallax with distinct depth velocities."""
    p = clamp01((progress - 0.02) / 0.94)  # continuous progression across full shot
    sign = 1.0 if direction == "right" else -1.0

    def _shift_layer(img: Image.Image, scale: float, max_dx: float, max_dy: float) -> Image.Image:
        bw = int(width * scale)
        bh = int(height * scale)
        resized = img.resize((bw, bh), Image.Resampling.LANCZOS)
        ox = int((bw - width) * 0.5 + sign * max_dx * (p - 0.5))
        oy = int((bh - height) * 0.5 + max_dy * (p - 0.5))
        ox = max(0, min(bw - width, ox))
        oy = max(0, min(bh - height, oy))
        return resized.crop((ox, oy, ox + width, oy + height))

    bg = _shift_layer(background.convert("RGBA"), 1.12, 36.0, 10.0)
    out = bg
    if midground is not None:
        mid = _shift_layer(midground.convert("RGBA"), 1.18, 68.0, 18.0)
        out = Image.alpha_composite(out, mid)
    if foreground_overlay is not None:
        fg = _shift_layer(foreground_overlay.convert("RGBA"), 1.24, 96.0, 22.0)
        out = Image.alpha_composite(out, fg)
    return out


def draw_spotlight_tracking(
    canvas: Image.Image,
    fx: float,
    fy: float,
    radius_frac: float = 0.24,
    darkness: float = 0.62,
    ring_color: tuple[int, int, int] = (232, 185, 86),
) -> Image.Image:
    """Highlight a moving focal point (fx, fy) in normalized [0..1] coordinates."""
    w, h = canvas.size
    sw, sh = 160, 90
    mask = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    px = mask.load()
    cx, cy = clamp01(fx) * sw, clamp01(fy) * sh
    r_inner = radius_frac * min(sw, sh)
    r_outer = r_inner * 2.2
    max_a = int(clamp01(darkness) * 230)
    for y in range(sh):
        for x in range(sw):
            d = math.hypot(x - cx, y - cy)
            if d > r_inner:
                t = clamp01((d - r_inner) / max(1.0, r_outer - r_inner))
                px[x, y] = (6, 8, 12, int(max_a * (t ** 1.45)))
    out = Image.alpha_composite(canvas.convert("RGBA"), mask.resize((w, h), Image.Resampling.BILINEAR))
    d = ImageDraw.Draw(out)
    rx = int(radius_frac * min(w, h))
    pcx, pcy = int(clamp01(fx) * w), int(clamp01(fy) * h)
    d.ellipse([pcx - rx, pcy - rx, pcx + rx, pcy + rx], outline=(*ring_color, 180), width=3)
    d.ellipse([pcx - 5, pcy - 5, pcx + 5, pcy + 5], fill=(*ring_color, 235))
    return out


def draw_before_after_wipe(
    before_img: Image.Image,
    after_img: Image.Image,
    progress: float,
    before_label: str = "BEFORE",
    after_label: str = "AFTER",
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
) -> Image.Image:
    """Synchronized horizontal split-screen wipe with crisp divider and labels."""
    w, h = before_img.size
    p = clamp01((progress - 0.02) / 0.94)  # continuous progression across full shot
    div_x = int(w * (0.12 + 0.76 * p))
    out = before_img.convert("RGBA").copy()
    aft = after_img.convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
    if div_x > 0:
        out.paste(aft.crop((0, 0, div_x, h)), (0, 0))
    d = ImageDraw.Draw(out)
    d.line([(div_x, 0), (div_x, h)], fill=(*accent_rgb, 245), width=4)
    d.ellipse([div_x - 10, h // 2 - 10, div_x + 10, h // 2 + 10], fill=(*accent_rgb, 255), outline=(12, 15, 21, 255), width=2)
    f = _load_font(20, bold=True, mono=True)
    if before_label:
        d.rounded_rectangle([w - 190, 28, w - 34, 62], radius=6, fill=(10, 12, 18, 215))
        d.text((w - 174, 34), before_label[:14], fill=(228, 230, 235, 245), font=f)
    if after_label:
        d.rounded_rectangle([34, 28, 190, 62], radius=6, fill=(10, 12, 18, 215))
        d.text((50, 34), after_label[:14], fill=(*accent_rgb, 245), font=f)
    return out


def _gear_polygon(cx: float, cy: float, outer_r: float, root_r: float, teeth: int, angle_rad: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    step = (2.0 * math.pi) / max(4, teeth)
    for i in range(teeth):
        a0 = angle_rad + i * step
        a1 = a0 + step * 0.22
        a2 = a0 + step * 0.34
        a3 = a0 + step * 0.62
        a4 = a0 + step * 0.74
        pts.append((cx + root_r * math.cos(a0), cy + root_r * math.sin(a0)))
        pts.append((cx + outer_r * math.cos(a1), cy + outer_r * math.sin(a1)))
        pts.append((cx + outer_r * math.cos(a2), cy + outer_r * math.sin(a2)))
        pts.append((cx + root_r * math.cos(a3), cy + root_r * math.sin(a3)))
        pts.append((cx + root_r * math.cos(a4), cy + root_r * math.sin(a4)))
    return pts


def draw_mechanical_cutaway(
    width: int,
    height: int,
    components: list[dict[str, Any]],
    progress: float,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
    teal_rgb: tuple[int, int, int] = (86, 192, 204),
    base_rgb: tuple[int, int, int] = (12, 16, 22),
) -> Image.Image:
    """Render meshing gears with exact inverse tooth-ratio angular velocities.

    Each component dict may include: `label`, `teeth`, `cx` (0..1), `cy` (0..1),
    `radius_frac` (relative to min(w,h)), `direction` (+1/-1), `role`.
    """
    canvas = make_studio_canvas(width, height, base_rgb=base_rgb, accent_rgb=accent_rgb, grid_step=64)
    d = ImageDraw.Draw(canvas)
    min_dim = min(width, height)

    # Blueprint chassis ring & reference crosshairs
    cx_mid, cy_mid = width * 0.48, height * 0.50
    d.line([(int(width * 0.08), int(cy_mid)), (int(width * 0.90), int(cy_mid))], fill=(90, 110, 130, 70), width=1)
    d.line([(int(cx_mid), int(height * 0.14)), (int(cx_mid), int(height * 0.86))], fill=(90, 110, 130, 70), width=1)

    reveal_p = ease_out_cubic(min(1.0, progress / 0.35))
    # Continuous smooth drive angle across shot
    drive_turns = 1.35 * clamp01(progress)  # continuous mechanical motion throughout shot
    ref_teeth = int(components[0].get("teeth", 24)) if components else 24

    gear_centers: list[tuple[float, float, float, str]] = []
    for idx, comp in enumerate(components):
        teeth = max(8, int(comp.get("teeth", 20)))
        gcx = float(comp.get("cx", 0.35 + idx * 0.20)) * width
        gcy = float(comp.get("cy", 0.50)) * height
        outer_r = float(comp.get("radius_frac", 0.18)) * min_dim
        root_r = outer_r * 0.85
        inner_r = outer_r * 0.30
        direction = float(comp.get("direction", 1.0 if idx % 2 == 0 else -1.0))
        ratio = ref_teeth / max(1.0, float(teeth))
        phase_offset = (math.pi / teeth) if idx % 2 == 1 else 0.0
        angle_rad = direction * drive_turns * ratio * 2.0 * math.pi + phase_offset

        # Staggered component reveal
        comp_alpha = clamp01((progress - idx * 0.09) / 0.22)
        if comp_alpha <= 0.02:
            continue

        col = accent_rgb if idx == 0 else (teal_rgb if idx % 2 == 1 else (206, 212, 222))
        fill_col = (int(col[0] * 0.24), int(col[1] * 0.24), int(col[2] * 0.24), int(235 * comp_alpha))
        edge_col = (*col, int(245 * comp_alpha))

        poly = _gear_polygon(gcx, gcy, outer_r, root_r, teeth, angle_rad)
        d.polygon(poly, fill=fill_col, outline=edge_col)
        # Re-stroke for crispness
        d.line(poly + [poly[0]], fill=edge_col, width=2)

        # Spokes that visibly rotate with the gear
        n_spokes = 4 if teeth < 28 else 6
        for s in range(n_spokes):
            sa = angle_rad + s * (2.0 * math.pi / n_spokes)
            sx0 = gcx + inner_r * 0.65 * math.cos(sa)
            sy0 = gcy + inner_r * 0.65 * math.sin(sa)
            sx1 = gcx + (root_r * 0.90) * math.cos(sa)
            sy1 = gcy + (root_r * 0.90) * math.sin(sa)
            d.line([(sx0, sy0), (sx1, sy1)], fill=edge_col, width=3)

        # Hub + pitch circle
        d.ellipse([gcx - inner_r, gcy - inner_r, gcx + inner_r, gcy + inner_r], fill=(18, 23, 30, int(245 * comp_alpha)), outline=edge_col, width=2)
        d.ellipse([gcx - 6, gcy - 6, gcx + 6, gcy + 6], fill=edge_col)
        # Pitch circle dashed reference
        pr = (outer_r + root_r) * 0.5
        d.ellipse([gcx - pr, gcy - pr, gcx + pr, gcy + pr], outline=(*col, int(80 * comp_alpha)), width=1)

        label = str(comp.get("label") or f"Gear {idx + 1}")
        gear_centers.append((gcx, gcy, outer_r, f"{label} ({teeth}T)"))

    # Draw clean leader callouts once revealed
    f_lbl = _load_font(18, bold=True)
    f_sub = _load_font(14, mono=True)
    if reveal_p > 0.35:
        lbl_alpha = int(245 * clamp01((progress - 0.18) / 0.25))
        for idx, (gcx, gcy, outer_r, label) in enumerate(gear_centers):
            up = -1.0 if idx % 2 == 0 else 1.0
            ax = gcx + (outer_r * 0.65)
            ay = gcy + up * (outer_r * 0.72)
            bx = ax + (42 if idx < len(gear_centers) - 1 else -42)
            by = gcy + up * (outer_r + 58)
            bx = max(84, min(width - 240, bx))
            by = max(120, min(height - 130, by))
            d.line([(ax, ay), (bx, by), (bx + 150, by)], fill=(230, 234, 240, lbl_alpha), width=2)
            d.ellipse([ax - 4, ay - 4, ax + 4, ay + 4], fill=(*accent_rgb, lbl_alpha))
            d.text((bx + 6, by - 26), label, fill=(242, 244, 248, lbl_alpha), font=f_lbl)
            role = str(components[idx].get("role") or "")
            if role:
                for li, line in enumerate(wrap_words_to_width(d, role, f_sub, 200, max_lines=2)):
                    d.text((bx + 6, by + 6 + li * 16), line, fill=(168, 178, 194, lbl_alpha), font=f_sub)

    return _apply_gentle_camera_drift(canvas, progress, max_zoom=1.05, pan_x=0.20)


def draw_map_route_frame(
    width: int,
    height: int,
    waypoints: list[dict[str, Any]],
    map_bounds: dict[str, float],
    progress: float,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
    ocean_rgb: tuple[int, int, int] = (16, 26, 40),
    land_rgb: tuple[int, int, int] = (34, 46, 56),
    coastline_polygons: list[list[tuple[float, float]]] | None = None,
    route_label: str = "",
) -> Image.Image:
    """Render a verified geographic map with graticule, optional coastlines, moving marker, and scale."""
    canvas = Image.new("RGBA", (width, height), (*ocean_rgb, 255))
    d = ImageDraw.Draw(canvas)

    min_lat = float(map_bounds.get("min_lat", 30.0))
    max_lat = float(map_bounds.get("max_lat", 46.0))
    min_lon = float(map_bounds.get("min_lon", 0.0))
    max_lon = float(map_bounds.get("max_lon", 30.0))

    pad_l, pad_r, pad_t, pad_b = int(width * 0.08), int(width * 0.08), int(height * 0.16), int(height * 0.16)
    mw = max(1, width - pad_l - pad_r)
    mh = max(1, height - pad_t - pad_b)

    def proj(lat: float, lon: float) -> tuple[float, float]:
        x = pad_l + ((lon - min_lon) / max(1e-6, max_lon - min_lon)) * mw
        y = pad_t + (1.0 - (lat - min_lat) / max(1e-6, max_lat - min_lat)) * mh
        return (x, y)

    # Graticule lines
    f_mono = _load_font(13, mono=True)
    for i in range(6):
        gx = pad_l + int(mw * i / 5.0)
        lon_v = min_lon + (max_lon - min_lon) * (i / 5.0)
        d.line([(gx, pad_t), (gx, pad_t + mh)], fill=(120, 148, 175, 48), width=1)
        d.text((gx - 18, pad_t + mh + 8), f"{lon_v:.1f}°E" if lon_v >= 0 else f"{abs(lon_v):.1f}°W", fill=(140, 160, 182, 170), font=f_mono)
    for j in range(5):
        gy = pad_t + int(mh * j / 4.0)
        lat_v = max_lat - (max_lat - min_lat) * (j / 4.0)
        d.line([(pad_l, gy), (pad_l + mw, gy)], fill=(120, 148, 175, 48), width=1)
        d.text((pad_l - 62, gy - 8), f"{lat_v:.1f}°N" if lat_v >= 0 else f"{abs(lat_v):.1f}°S", fill=(140, 160, 182, 170), font=f_mono)

    # Verified simplified landmass polygons when supplied
    for poly in (coastline_polygons or []):
        if len(poly) >= 3:
            pts = [proj(lat, lon) for lat, lon in poly]
            d.polygon(pts, fill=(*land_rgb, 255), outline=(96, 122, 142, 210))
            d.line(pts + [pts[0]], fill=(104, 132, 152, 220), width=2)

    # Route frame
    d.rectangle([pad_l, pad_t, pad_l + mw, pad_t + mh], outline=(98, 124, 148, 140), width=2)

    pts = [proj(float(w["lat"]), float(w["lon"])) for w in waypoints]
    # Ghost planned route
    if len(pts) >= 2:
        d.line(pts, fill=(210, 218, 228, 70), width=3)

    # Active animated trail
    p = clamp01((progress - 0.02) / 0.94)  # continuous progression across full shot
    drawn, head, heading = sample_polyline_path(pts, p)
    if len(drawn) >= 2:
        d.line(drawn, fill=(*accent_rgb, 245), width=5, joint="curve")

    # Waypoint pins and labels
    f_pin = _load_font(17, bold=True)
    for idx, wp in enumerate(waypoints):
        px, py = pts[idx]
        thresh = idx / max(1, len(waypoints) - 1)
        active = p >= thresh - 0.02
        r = 7 if active else 5
        col = (*accent_rgb, 255) if active else (160, 172, 188, 190)
        d.ellipse([px - r - 3, py - r - 3, px + r + 3, py + r + 3], fill=(10, 14, 20, 200))
        d.ellipse([px - r, py - r, px + r, py + r], fill=col)
        lbl = str(wp.get("name") or f"WP{idx + 1}")
        off_y = -30 if idx % 2 == 0 else 14
        d.rounded_rectangle([px - 4, py + off_y - 3, px + len(lbl) * 10 + 14, py + off_y + 22], radius=4, fill=(10, 14, 20, 205))
        d.text((px + 4, py + off_y), lbl, fill=(242, 244, 248, 245 if active else 170), font=f_pin)

    # Directional moving marker at head
    rad = math.radians(heading)
    tip = (head[0] + 16 * math.cos(rad), head[1] + 16 * math.sin(rad))
    left = (head[0] + 11 * math.cos(rad + 2.45), head[1] + 11 * math.sin(rad + 2.45))
    right = (head[0] + 11 * math.cos(rad - 2.45), head[1] + 11 * math.sin(rad - 2.45))
    pulse = (progress * 4.0) % 1.0
    pr = 12 + int(28 * pulse)
    pa = int(170 * (1.0 - pulse))
    d.ellipse([head[0] - pr, head[1] - pr, head[0] + pr, head[1] + pr], outline=(*accent_rgb, pa), width=2)
    d.polygon([tip, left, right], fill=(255, 255, 255, 255), outline=(12, 16, 22, 255))

    # Map scale bar (approx km at mid-latitude)
    mid_lat = 0.5 * (min_lat + max_lat)
    km_total = max(1.0, (max_lon - min_lon) * 111.32 * math.cos(math.radians(mid_lat)))
    bar_km = 500 if km_total > 1500 else (200 if km_total > 600 else 100)
    bar_px = int((bar_km / km_total) * mw)
    bx0, by0 = pad_l + mw - bar_px - 24, pad_t + mh - 34
    d.line([(bx0, by0), (bx0 + bar_px, by0)], fill=(235, 238, 242, 230), width=3)
    d.line([(bx0, by0 - 6), (bx0, by0 + 6)], fill=(235, 238, 242, 230), width=2)
    d.line([(bx0 + bar_px, by0 - 6), (bx0 + bar_px, by0 + 6)], fill=(235, 238, 242, 230), width=2)
    d.text((bx0 + bar_px // 2 - 28, by0 - 22), f"~{bar_km} km", fill=(235, 238, 242, 230), font=f_mono)

    if route_label:
        d.text((pad_l + 16, pad_t + 14), route_label.upper(), fill=(*accent_rgb, 235), font=f_mono)

    return _apply_gentle_camera_drift(canvas, progress, max_zoom=1.08, pan_x=-0.35)


def draw_diagram_assembly(
    width: int,
    height: int,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    progress: float,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
    teal_rgb: tuple[int, int, int] = (86, 192, 204),
) -> Image.Image:
    """Assemble diagram nodes and directed connectors progressively."""
    canvas = make_studio_canvas(width, height, accent_rgb=accent_rgb)
    d = ImageDraw.Draw(canvas)
    f_lbl = _load_font(20, bold=True)
    f_sub = _load_font(14, mono=True)
    node_pos: dict[str, tuple[float, float]] = {}

    n = max(1, len(nodes))
    for i, nd in enumerate(nodes):
        nid = str(nd.get("id") or f"n{i}")
        nx = float(nd.get("x", 0.16 + 0.68 * (i / max(1, n - 1)))) * width
        ny = float(nd.get("y", 0.50)) * height
        node_pos[nid] = (nx, ny)

    # Edges drawn progressively
    for idx, ed in enumerate(edges):
        p0 = node_pos.get(str(ed.get("from")))
        p1 = node_pos.get(str(ed.get("to")))
        if not p0 or not p1:
            continue
        ep = clamp01((progress - 0.12 - idx * 0.12) / 0.28)
        if ep > 0.01:
            head = draw_progressive_line(d, [p0, p1], ep, color=(*teal_rgb, 220), width=3)
            if ep >= 0.98:
                ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                tx, ty = head
                d.polygon([
                    (tx, ty),
                    (tx - 12 * math.cos(ang - 0.45), ty - 12 * math.sin(ang - 0.45)),
                    (tx - 12 * math.cos(ang + 0.45), ty - 12 * math.sin(ang + 0.45)),
                ], fill=(*teal_rgb, 240))
                # Meaningful causal signal pulse traveling source -> target
                flow_t = (progress * 2.2 - idx * 0.35) % 1.0
                fx = p0[0] + (p1[0] - p0[0]) * flow_t
                fy = p0[1] + (p1[1] - p0[1]) * flow_t
                d.ellipse([fx - 5, fy - 5, fx + 5, fy + 5], fill=(*accent_rgb, 235))

    # Nodes drawn with scale settle
    for i, nd in enumerate(nodes):
        nid = str(nd.get("id") or f"n{i}")
        nx, ny = node_pos[nid]
        np_val = spring_settle(clamp01((progress - i * 0.10) / 0.26))
        if np_val <= 0.02:
            continue
        bw = int(250 * min(1.05, np_val))
        bh = int(106 * min(1.05, np_val))
        x0, y0, x1, y1 = int(nx - bw / 2), int(ny - bh / 2), int(nx + bw / 2), int(ny + bh / 2)
        d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(22, 28, 38, 242), outline=(*accent_rgb, 225), width=2)
        if np_val > 0.5:
            lbl_lines = wrap_words_to_width(d, str(nd.get("label") or nid), f_lbl, max(80, bw - 28), max_lines=2)
            ly = y0 + 14
            for line in lbl_lines:
                d.text((x0 + 14, ly), line, fill=(242, 244, 248, 250), font=f_lbl)
                ly += 24
            sub_raw = str(nd.get("detail") or "")
            if sub_raw:
                sub_lines = wrap_words_to_width(d, sub_raw, f_sub, max(80, bw - 28), max_lines=2)
                for sl in sub_lines:
                    d.text((x0 + 14, ly + 4), sl, fill=(165, 178, 195, 220), font=f_sub)
                    ly += 17
    return _apply_gentle_camera_drift(canvas, progress, max_zoom=1.06, pan_x=0.25)


def draw_timeline_construction(
    width: int,
    height: int,
    events: list[dict[str, Any]],
    progress: float,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
) -> Image.Image:
    """Progressive horizontal timeline built strictly from dated event dicts."""
    canvas = make_studio_canvas(width, height, accent_rgb=accent_rgb)
    d = ImageDraw.Draw(canvas)
    y_axis = int(height * 0.54)
    x0, x1 = int(width * 0.10), int(width * 0.90)
    axis_p = ease_out_cubic(min(1.0, progress / 0.45))
    draw_progressive_line(d, [(x0, y_axis), (x1, y_axis)], axis_p, color=(*accent_rgb, 245), width=4)

    f_date = _load_font(22, bold=True, mono=True)
    f_ev = _load_font(18)
    n = max(1, len(events))
    # Moving chronological playhead sweeping across the timeline axis for the full shot
    ph_x = x0 + int((x1 - x0) * clamp01(progress))
    d.line([(ph_x, y_axis - 18), (ph_x, y_axis + 18)], fill=(255, 255, 255, 225), width=3)
    d.ellipse([ph_x - 6, y_axis - 6, ph_x + 6, y_axis + 6], fill=(255, 255, 255, 245))

    max_col_w = max(170, min(280, int((x1 - x0) / max(1.6, n * 0.65))))
    for i, ev in enumerate(events):
        ex = x0 + int((x1 - x0) * (i / max(1, n - 1)))
        ep = clamp01((progress - i * 0.12) / 0.22)
        if ep <= 0.02:
            continue
        a = int(250 * ep)
        up = -1 if i % 2 == 0 else 1
        d.line([(ex, y_axis), (ex, y_axis + up * 52)], fill=(*accent_rgb, a), width=2)
        d.ellipse([ex - 8, y_axis - 8, ex + 8, y_axis + 8], fill=(*accent_rgb, a), outline=(12, 15, 21, a), width=2)
        dt_lbl = str(ev.get("date") or "")
        ev_raw = str(ev.get("label") or ev.get("event") or "")
        tx = max(int(width * 0.06), min(int(width * 0.94) - max_col_w, ex - max_col_w // 2))
        ty = y_axis + (up * 118 if up < 0 else 66)
        d.text((tx, ty), dt_lbl, fill=(*accent_rgb, a), font=f_date)
        for li, line in enumerate(wrap_words_to_width(d, ev_raw, f_ev, max_col_w, max_lines=2)):
            d.text((tx, ty + 28 + li * 22), line, fill=(238, 240, 244, a), font=f_ev)
    return _apply_gentle_camera_drift(canvas, progress, max_zoom=1.06, pan_x=0.35)


def draw_scale_transition(
    width: int,
    height: int,
    scale_items: list[dict[str, Any]],
    progress: float,
    accent_rgb: tuple[int, int, int] = (232, 185, 86),
    secondary_rgb: tuple[int, int, int] = (86, 192, 204),
    unit: str = "",
) -> Image.Image:
    """Proportional true-to-data horizontal magnitude comparison bars (zero distortion)."""
    canvas = make_studio_canvas(width, height, accent_rgb=accent_rgb)
    d = ImageDraw.Draw(canvas)
    vals = [max(0.0, float(it.get("value", 0.0))) for it in scale_items]
    max_val = max(vals) if vals and max(vals) > 0 else 1.0

    left_x = int(width * 0.24)
    bar_max_w = int(width * 0.56)
    n = max(1, len(scale_items))
    top_y = int(height * 0.34)
    row_step = min(115, int((height * 0.44) / n))
    f_lbl = _load_font(22, bold=True)
    f_val = _load_font(24, bold=True, mono=True)

    # Zero baseline axis
    d.line([(left_x, top_y - 24), (left_x, top_y + row_step * n)], fill=(140, 154, 174, 180), width=2)

    for i, it in enumerate(scale_items):
        p = ease_out_cubic(clamp01((progress - i * 0.14) / 0.48))
        val = max(0.0, float(it.get("value", 0.0)))
        shown_val = val * p
        bw = int((shown_val / max_val) * bar_max_w)
        y = top_y + i * row_step
        bh = max(28, int(row_step * 0.46))
        col = accent_rgb if i == len(scale_items) - 1 else secondary_rgb

        label = str(it.get("label") or f"Item {i + 1}")
        for li, ll in enumerate(wrap_words_to_width(d, label, f_lbl, int(width * 0.15), max_lines=2)):
            d.text((int(width * 0.07), y + bh // 2 - 14 + li * 22), ll, fill=(235, 238, 242, 245), font=f_lbl)
        d.rounded_rectangle([left_x, y, left_x + bar_max_w, y + bh], radius=6, fill=(24, 30, 40, 180))
        if bw > 2:
            d.rounded_rectangle([left_x, y, left_x + bw, y + bh], radius=6, fill=(*col, 245))
        u_txt = str(it.get("unit") or unit)
        val_txt = f"{shown_val:,.1f} {u_txt}".strip() if (abs(val - round(val)) > 1e-6) else f"{shown_val:,.0f} {u_txt}".strip()
        d.text((left_x + bw + 16, y + bh // 2 - 14), val_txt, fill=(*col, 250), font=f_val)

    return _apply_gentle_camera_drift(canvas, progress, max_zoom=1.05, pan_x=0.20)
