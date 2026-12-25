"""UniverseInMinute v2.2 — Locked MagnatesMedia Hybrid Compositor.

Direct-FFmpeg-piped (rawvideo rgb24) 3-layer cinematic compositor.
ZERO hardcoding: supports all 7 niches, any topic, any beat count,
any duration (10s Shorts -> 60+ min documentaries), and both 16:9 & 9:16.
"""
from __future__ import annotations

import math
import os
import re
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

# === Dynamic Niche Mood Palettes (Zero single-palette hardcoding) ===
NICHE_PALETTES: dict[str, dict[str, Any]] = {
    "universe": {
        "bg_tint": (6, 6, 12),
        "accent_a": (238, 174, 82),   # Amber gold
        "accent_b": (222, 54, 44),    # Crimson
        "paper_bg": (218, 202, 170),
        "paper_ink": (20, 16, 12),
        "text_main": (246, 240, 228),
        "text_sub": (214, 206, 194),
        "embers": [(255, 214, 130), (242, 142, 52), (222, 68, 52)],
        "stamp": "VERIFIED",
        "font_pref": "serif",
    },
    "history": {
        "bg_tint": (12, 9, 7),
        "accent_a": (218, 168, 86),   # Antique brass
        "accent_b": (196, 46, 38),    # Archival crimson
        "paper_bg": (216, 196, 158),
        "paper_ink": (26, 20, 14),
        "text_main": (245, 236, 220),
        "text_sub": (210, 198, 180),
        "embers": [(244, 196, 118), (206, 124, 52), (186, 62, 46)],
        "stamp": "DECLASSIFIED",
        "font_pref": "serif",
    },
    "mystery": {
        "bg_tint": (6, 10, 12),
        "accent_a": (98, 204, 198),   # Cold eerie teal
        "accent_b": (216, 48, 56),    # Blood red
        "paper_bg": (202, 198, 186),
        "paper_ink": (18, 20, 22),
        "text_main": (238, 244, 244),
        "text_sub": (186, 198, 202),
        "embers": [(140, 224, 220), (88, 160, 166), (222, 56, 64)],
        "stamp": "UNSOLVED",
        "font_pref": "serif",
    },
    "ocean": {
        "bg_tint": (4, 11, 18),
        "accent_a": (72, 212, 228),   # Bioluminescent cyan
        "accent_b": (242, 158, 62),   # Abyssal amber
        "paper_bg": (196, 208, 214),
        "paper_ink": (12, 22, 30),
        "text_main": (234, 246, 250),
        "text_sub": (176, 202, 214),
        "embers": [(118, 232, 245), (56, 158, 192), (240, 168, 72)],
        "stamp": "DEPTH LOG",
        "font_pref": "sans",
    },
    "ancient": {
        "bg_tint": (14, 10, 6),
        "accent_a": (232, 178, 74),   # Burnished gold
        "accent_b": (194, 86, 42),    # Terracotta ember
        "paper_bg": (218, 194, 148),
        "paper_ink": (32, 22, 12),
        "text_main": (248, 236, 214),
        "text_sub": (214, 194, 168),
        "embers": [(255, 208, 104), (222, 132, 54), (192, 78, 38)],
        "stamp": "ARTIFACT",
        "font_pref": "serif",
    },
    "inventions": {
        "bg_tint": (8, 10, 14),
        "accent_a": (96, 178, 248),   # Blueprint cobalt-cyan
        "accent_b": (244, 166, 56),   # Copper spark
        "paper_bg": (212, 214, 210),
        "paper_ink": (16, 22, 30),
        "text_main": (242, 246, 252),
        "text_sub": (192, 204, 218),
        "embers": [(142, 204, 255), (255, 192, 92), (226, 118, 44)],
        "stamp": "PATENTED",
        "font_pref": "sans",
    },
    "general_facts": {
        "bg_tint": (8, 8, 11),
        "accent_a": (246, 198, 68),   # Warm editorial gold
        "accent_b": (224, 62, 52),    # Punch crimson
        "paper_bg": (220, 212, 196),
        "paper_ink": (20, 18, 16),
        "text_main": (248, 244, 236),
        "text_sub": (206, 204, 198),
        "embers": [(255, 220, 110), (235, 148, 62), (224, 68, 56)],
        "stamp": "CONFIRMED",
        "font_pref": "sans",
    },
}

LAYOUT_CYCLE = [
    "newspaper_stamp",
    "hero_contrast_title",
    "evidence_board_string",
    "full_bleed_hero",
    "stat_counter_slam",
    "timeline_track",
    "cinematic_split_compare",
    "spotlight_quote_card",
]

CAMERA_MOTIONS = [
    "push_in",
    "pull_out",
    "pan_left",
    "pan_right",
    "diag_up",
    "diag_down",
]

TRANSITION_STYLES = [
    "accent_flash",
    "dip_black",
    "wipe_bar",
    "soft_bloom",
]

STAMP_POOL = [
    "VERIFIED",
    "ARCHIVED",
    "DECLASSIFIED",
    "FIELD LOG",
    "CONFIRMED",
    "RECORDED",
    "EXHIBIT A",
    "DISPATCH",
]


def _pick_non_repeating(pool: list[str], recent: list[str], rng, window: int = 3) -> str:
    banned = set(recent[-window:])
    cands = [x for x in pool if x not in banned]
    if not cands:
        cands = [x for x in pool if x != (recent[-1] if recent else None)] or list(pool)
    return str(cands[int(rng.integers(0, len(cands)))])


def _camera_params(mode: str, p: float, portrait: bool) -> tuple[float, float, float]:
    sp = _smooth(p)
    dx_amp = 24 if portrait else 40
    dy_amp = 28 if portrait else 20
    if mode == "pull_out":
        return _lerp(1.18, 1.02, sp), _lerp(12, -12, sp), _lerp(-8, 8, sp)
    if mode == "pan_left":
        return _lerp(1.10, 1.14, sp), _lerp(dx_amp, -dx_amp, sp), 0.0
    if mode == "pan_right":
        return _lerp(1.10, 1.14, sp), _lerp(-dx_amp, dx_amp, sp), 0.0
    if mode == "diag_up":
        return _lerp(1.04, 1.16, sp), _lerp(-dx_amp * 0.6, dx_amp * 0.6, sp), _lerp(dy_amp, -dy_amp, sp)
    if mode == "diag_down":
        return _lerp(1.04, 1.16, sp), _lerp(dx_amp * 0.6, -dx_amp * 0.6, sp), _lerp(-dy_amp, dy_amp, sp)
    return _lerp(1.01, 1.17, sp), _lerp(-14, 14, sp), _lerp(8, -8, sp)

FONT_SERIF_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
]
FONT_SANS_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _pick_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, x))


def _smooth(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _ease_out_expo(t: float) -> float:
    t = _clamp(t)
    return 1.0 if t >= 1.0 else 1.0 - math.pow(2.0, -10.0 * t)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _normalize_niche(niche: str) -> str:
    k = re.sub(r"[^a-z]+", "_", (niche or "general_facts").lower()).strip("_")
    for key in NICHE_PALETTES:
        if key in k or k in key:
            return key
    if "space" in k or "cosmos" in k:
        return "universe"
    if "deep" in k or "sea" in k:
        return "ocean"
    if "tech" in k or "science" in k:
        return "inventions"
    if "fact" in k:
        return "general_facts"
    return "general_facts"


def _fit_font(draw: ImageDraw.ImageDraw, text: str, candidates: list[str], start_sz: int, max_w: int, min_sz: int = 34) -> ImageFont.FreeTypeFont:
    sz = start_sz
    while sz >= min_sz:
        f = _pick_font(candidates, sz)
        if draw.textbbox((0, 0), text, font=f)[2] <= max_w:
            return f
        sz -= 4
    return _pick_font(candidates, min_sz)


def _extract_kicker_and_hero(line: str, fallback_kicker: str) -> tuple[str, str, str, str]:
    """Derive short MagnatesMedia-style kicker, whole-word 2-line headline, and highlight stat dynamically."""
    clean = re.sub(r"\s+", " ", (line or "").strip())
    words = clean.split()
    stat_match = re.search(r"\b(\d{4}|\d+(?:\.\d+)?%|\$?\d+(?:,\d{3})*(?:\.\d+)?\s?(?:B|M|K|YRS|YEARS|KM|MI|HRS|SEC)?)\b", clean, re.I)
    stat = stat_match.group(1).upper() if stat_match else "KEY FACT"
    kicker = (fallback_kicker or "ARCHIVAL RECORD").upper()[:32]
    # Filter short filler words, keep up to 4 strong whole words (2 per line max)
    stop = {"the", "and", "for", "with", "that", "this", "from", "into", "over", "near", "than", "more", "have", "has", "was", "were", "are", "been", "could", "their", "while", "even"}
    strong = [re.sub(r"[^\w'$-]", "", w) for w in words if len(w) > 2 and re.sub(r"[^\w]", "", w).lower() not in stop]
    core = strong[:4] or [re.sub(r"[^\w'$-]", "", w) for w in words[:4]] or ["UNTOLD", "TRUTH"]
    h1 = " ".join(core[:2]).upper()
    h2 = " ".join(core[2:4]).upper() or stat
    return kicker, h1, h2, stat


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        bw = draw.textbbox((0, 0), test, font=font)[2]
        if bw <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _load_or_make_plate(path: str | None, tw: int, th: int, palette: dict[str, Any], seed: int = 1, crop_corner_wm: bool = False) -> Image.Image:
    if path and os.path.exists(path):
        im = Image.open(path).convert("RGB")
        if crop_corner_wm:
            iw, ih = im.size
            im = im.crop((0, 0, int(iw * 0.92), int(ih * 0.90)))
        cw, ch = im.size
        target_ar, cur_ar = tw / th, cw / ch
        if cur_ar > target_ar:
            nw = int(ch * target_ar)
            x0 = (cw - nw) // 2
            im = im.crop((x0, 0, x0 + nw, ch))
        else:
            nh = int(cw / target_ar)
            y0 = (ch - nh) // 2
            im = im.crop((0, y0, cw, y0 + nh))
        return im.resize((tw, th), Image.LANCZOS)

    # Procedural moody atmospheric texture plate (used only if asset unavailable)
    rng = np.random.default_rng(seed)
    bg = np.array(palette["bg_tint"], dtype=np.float32)
    ac = np.array(palette["accent_a"], dtype=np.float32)
    ac2 = np.array(palette["accent_b"], dtype=np.float32)
    yy, xx = np.mgrid[0:th, 0:tw]
    nx = (xx - tw * (0.35 + 0.3 * (seed % 2))) / max(1, tw * 0.65)
    ny = (yy - th * 0.45) / max(1, th * 0.65)
    glow = np.exp(-(nx * nx + ny * ny) * 2.2)
    glow2 = np.exp(-(((xx - tw * 0.72) / (tw * 0.55)) ** 2 + ((yy - th * 0.7) / (th * 0.55)) ** 2) * 2.0)
    arr = bg[None, None, :] + ac[None, None, :] * (glow[..., None] * 0.28) + ac2[None, None, :] * (glow2[..., None] * 0.16)
    arr += rng.normal(0, 4.5, (th, tw, 1))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _ken_burns(big_im: Image.Image, out_w: int, out_h: int, zoom: float, dx: float = 0.0, dy: float = 0.0) -> Image.Image:
    bw, bh = big_im.size
    cw = out_w / max(1.0, zoom)
    ch = out_h / max(1.0, zoom)
    cx = bw * 0.5 + dx
    cy = bh * 0.5 + dy
    x0 = _clamp(cx - cw * 0.5, 0.0, max(0.0, bw - cw))
    y0 = _clamp(cy - ch * 0.5, 0.0, max(0.0, bh - ch))
    return big_im.crop((x0, y0, x0 + cw, y0 + ch)).resize((out_w, out_h), Image.BILINEAR)


def _paste_shadowed(canvas: Image.Image, card: Image.Image, cx: float, cy: float, angle: float = 0.0, shadow_off: tuple[int, int] = (16, 20)) -> None:
    rot = card.rotate(angle, resample=Image.BICUBIC, expand=True)
    alpha = rot.split()[3]
    sh = Image.new("RGBA", (rot.width + 54, rot.height + 54), (0, 0, 0, 0))
    sh_fill = Image.new("RGBA", rot.size, (0, 0, 0, 255))
    sh_fill.putalpha(alpha.point(lambda p: int(p * 0.62)))
    sh.paste(sh_fill, (27, 27))
    sh = sh.filter(ImageFilter.GaussianBlur(16))
    canvas.alpha_composite(sh, (int(cx - sh.width // 2 + shadow_off[0]), int(cy - sh.height // 2 + shadow_off[1])))
    canvas.alpha_composite(rot, (int(cx - rot.width // 2), int(cy - rot.height // 2)))


def _draw_tracked(draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, font: ImageFont.FreeTypeFont, fill: tuple[int, int, int, int], tracking: int = 8) -> None:
    if not text:
        return
    widths = [draw.textbbox((0, 0), ch, font=font)[2] for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    x = cx - total_w / 2.0
    for ch, w in zip(text, widths):
        draw.text((x + w / 2.0, cy), ch, font=font, fill=fill, anchor="mm")
        x += w + tracking


def _draw_glow_text(canvas: Image.Image, pos: tuple[float, float], text: str, font: ImageFont.FreeTypeFont, fill: tuple[int, int, int, int], glow_col: tuple[int, int, int, int], blur: int = 12, anchor: str = "mm") -> None:
    txt = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(txt).text(pos, text, font=font, fill=glow_col, anchor=anchor)
    canvas.alpha_composite(txt.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(canvas).text(pos, text, font=font, fill=fill, anchor=anchor)


def render_hybrid_video(
    beats: list[dict[str, Any]],
    out_mp4: str,
    probe_jpg: str,
    audio_wav: str | None = None,
    niche: str = "general_facts",
    topic: str = "UniverseInMinute Documentary",
    aspect: str = "16:9",
    fps: int = 24,
    crf: int = 23,
) -> dict[str, Any]:
    """Render arbitrary list of beats into a 1080p MagnatesMedia-style MP4 via direct FFmpeg pipe."""
    t0 = time.time()
    nkey = _normalize_niche(niche)
    pal = NICHE_PALETTES[nkey]
    portrait = aspect.strip() == "9:16"
    W, H = (1080, 1920) if portrait else (1920, 1080)
    bar_h = 0 if portrait else 58

    hero_fonts = FONT_SERIF_CANDIDATES if pal["font_pref"] == "serif" else FONT_SANS_CANDIDATES
    f_hero_lg = _pick_font(hero_fonts, 92 if portrait else 108)
    f_hero_md = _pick_font(hero_fonts, 66 if portrait else 88)
    f_news_h = _pick_font(FONT_SERIF_CANDIDATES, 52 if portrait else 62)
    f_body = _pick_font(FONT_SERIF_CANDIDATES, 22 if portrait else 23)
    f_sans_k = _pick_font(FONT_SANS_CANDIDATES, 22 if portrait else 24)
    f_sans_s = _pick_font(FONT_SANS_CANDIDATES, 18 if portrait else 19)
    f_stamp = _pick_font(FONT_SANS_CANDIDATES, 40)
    f_stat = _pick_font(hero_fonts, 112 if portrait else 128)

    # Precompute vignette + 6-tile cycling grain + bottom/right dark scrims
    yy, xx = np.mgrid[0:H, 0:W]
    nx = (xx - W * 0.5) / (W * 0.52)
    ny = (yy - H * 0.5) / (H * 0.52)
    rad = np.sqrt(nx * nx + ny * ny)
    VIG = np.clip(1.0 - np.power(np.clip((rad - 0.35) / 0.95, 0, 1), 1.65) * 0.84, 0.16, 1.0).astype(np.float32)

    rng_g = np.random.default_rng(7)
    GRAINS = [np.repeat(np.repeat(rng_g.normal(0, 4.8, (H // 2, W // 2, 1)).astype(np.float32), 2, axis=0), 2, axis=1) for _ in range(6)]

    scrim_b = np.zeros((H, W, 4), dtype=np.uint8)
    scrim_b[..., 3] = (np.clip((yy - H * 0.68) / (H * 0.28), 0, 1) * 218).astype(np.uint8)
    SCRIM_BOT = Image.fromarray(scrim_b, "RGBA")

    scrim_r = np.zeros((H, W, 4), dtype=np.uint8)
    scrim_r[..., 3] = (np.clip((xx - W * 0.15) / (W * 0.58), 0, 1) * 215).astype(np.uint8) if not portrait else (np.clip((yy - H * 0.22) / (H * 0.52), 0, 1) * 210).astype(np.uint8)
    SCRIM_TEXT = Image.fromarray(scrim_r, "RGBA")

    rng_p = np.random.default_rng(abs(hash(topic)) % (2**31 - 1) or 42)
    EMBERS = [(rng_p.uniform(0, W), rng_p.uniform(0, H), rng_p.uniform(18, 66), rng_p.uniform(1.6, 4.8), rng_p.uniform(0, 6.28), int(rng_p.integers(0, 3))) for _ in range(56)]

    # Build stamp image once using niche label
    st_w, st_h = 330, 96
    STAMP_IMG = Image.new("RGBA", (st_w, st_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(STAMP_IMG)
    ac_b = pal["accent_b"]
    sd.rectangle([6, 6, st_w - 6, st_h - 6], outline=(*ac_b, 238), width=7)
    sd.rectangle([15, 15, st_w - 15, st_h - 15], outline=(*ac_b, 175), width=2)
    sd.text((st_w // 2, st_h // 2), pal["stamp"], fill=(*ac_b, 240), font=f_stamp, anchor="mm")
    STAMP_IMG = STAMP_IMG.rotate(13, resample=Image.BICUBIC, expand=True)

    # Pre-load beat assets & strict anti-repeat layout plan (bans last 3 layouts + topic-seeded variety)
    prepared: list[dict[str, Any]] = []
    cur_t = 0.0
    valid_layouts = list(LAYOUT_CYCLE)
    recent_layouts: list[str] = []
    layout_rng = np.random.default_rng(abs(hash(f"{niche}:{topic}")) % (2**31 - 1) or 101)
    for idx, b in enumerate(beats):
        dur = max(1.8, float(b.get("duration", 4.0)))
        requested = b.get("layout")
        banned = set(recent_layouts[-3:])
        if requested in valid_layouts and requested not in banned:
            layout = requested
        else:
            candidates = [l for l in valid_layouts if l not in banned]
            if not candidates:
                candidates = [l for l in valid_layouts if l != (recent_layouts[-1] if recent_layouts else None)] or valid_layouts
            layout = str(candidates[int(layout_rng.integers(0, len(candidates)))])
        recent_layouts.append(layout)
        img_path = b.get("asset_path")
        plate = _load_or_make_plate(img_path, int(W * 1.18), int(H * 1.18), pal, seed=101 + idx * 17, crop_corner_wm=bool(b.get("crop_wm", False)))
        plate_dark = ImageEnhance.Brightness(plate.filter(ImageFilter.GaussianBlur(10))).enhance(0.36)
        plate_mid = ImageEnhance.Brightness(plate.filter(ImageFilter.GaussianBlur(2))).enhance(0.56)
        kicker, h1, h2, stat = _extract_kicker_and_hero(b.get("line", ""), b.get("kicker") or topic)
        next_img = beats[min(len(beats) - 1, idx + 1)].get("asset_path") if len(beats) > 1 else img_path
        small_l = _load_or_make_plate(img_path, 520, 325, pal, seed=200 + idx, crop_corner_wm=bool(b.get("crop_wm", False)))
        small_r = _load_or_make_plate(next_img, 520, 325, pal, seed=300 + idx, crop_corner_wm=bool(b.get("crop_wm", False)))
        cam_mode = _pick_non_repeating(CAMERA_MOTIONS, [x["cam_mode"] for x in prepared], layout_rng, window=3)
        trans_mode = _pick_non_repeating(TRANSITION_STYLES, [x["trans_mode"] for x in prepared], layout_rng, window=2)
        beat_stamp = _pick_non_repeating([pal["stamp"]] + STAMP_POOL, [x["stamp"] for x in prepared], layout_rng, window=3)
        prepared.append({
            "idx": idx, "start": cur_t, "end": cur_t + dur, "dur": dur,
            "layout": layout, "cam_mode": cam_mode, "trans_mode": trans_mode, "stamp": beat_stamp,
            "line": b.get("line", ""),
            "kicker": kicker, "h1": h1, "h2": h2, "stat": stat,
            "plate": plate, "plate_dark": plate_dark, "plate_mid": plate_mid,
            "small_l": small_l, "small_r": small_r,
            "has_real_asset": bool(img_path and os.path.exists(img_path)),
        })
        cur_t += dur

    total_frames = max(1, int(round(cur_t * FPS if False else cur_t * fps)))
    os.makedirs(os.path.dirname(out_mp4) or ".", exist_ok=True)
    os.makedirs(os.path.dirname(probe_jpg) or ".", exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "-",
    ]
    if audio_wav and os.path.exists(audio_wav):
        cmd += ["-i", audio_wav, "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def draw_embers(layer: Image.Image, t: float, alpha_mul: float = 0.85) -> None:
        ed = ImageDraw.Draw(layer)
        cols = pal["embers"]
        for x0, y0, spd, r, ph, ci in EMBERS:
            x = (x0 + math.sin(t * 0.85 + ph) * 24) % W
            y = (y0 - t * spd) % H
            pulse = 0.55 + 0.45 * math.sin(t * 2.5 + ph)
            a = int(_clamp(pulse * alpha_mul) * 180)
            c = cols[ci]
            ed.ellipse([x - r * 2.0, y - r * 2.0, x + r * 2.0, y + r * 2.0], fill=(c[0], c[1], c[2], a // 4))
            ed.ellipse([x - r * 0.7, y - r * 0.7, x + r * 0.7, y + r * 0.7], fill=(255, 244, 215, a))

    # Sample up to 6 probe frames evenly across full video
    probe_slots = [cur_t * (k + 0.5) / 6.0 for k in range(6)]
    probe_imgs: list[tuple[float, Image.Image]] = []
    next_probe_idx = 0

    prev_gray = None
    still_run = 0
    max_still = 0

    bi = 0
    for fi in range(total_frames):
        t = fi / fps
        while bi < len(prepared) - 1 and t >= prepared[bi]["end"]:
            bi += 1
        pb = prepared[bi]
        lt = t - pb["start"]
        p = _clamp(lt / pb["dur"])
        layout = pb["layout"]
        ac_a, ac_b = pal["accent_a"], pal["accent_b"]
        tx_main, tx_sub = pal["text_main"], pal["text_sub"]

        if layout == "newspaper_stamp":
            bg = _ken_burns(pb["plate_dark"], W, H, _lerp(1.02, 1.13, p), _lerp(-20, 20, p), _lerp(8, -8, p)).convert("RGBA")
            cw, ch = (920, 1120) if portrait else (1020, 660)
            card = Image.new("RGBA", (cw, ch), (*pal["paper_bg"], 255))
            cd = ImageDraw.Draw(card)
            ink = (*pal["paper_ink"], 255)
            cd.rectangle([20, 20, cw - 20, ch - 20], outline=ink, width=4)
            cd.text((cw // 2, 66), "ARCHIVAL DISPATCH", fill=ink, font=_pick_font(FONT_SERIF_CANDIDATES, 38), anchor="mm")
            cd.line([40, 96, cw - 40, 96], fill=ink, width=3)
            cd.text((cw // 2, 118), pb["kicker"][:32], fill=(*pal["paper_ink"], 220), font=f_sans_s, anchor="mm")
            cd.line([40, 138, cw - 40, 138], fill=ink, width=2)

            # Exact-fit whole-word headlines + measured highlight swipe
            f_n1 = _fit_font(cd, pb["h1"], FONT_SERIF_CANDIDATES, 50 if portrait else 58, cw - 120)
            f_n2 = _fit_font(cd, pb["h2"], FONT_SERIF_CANDIDATES, 50 if portrait else 58, cw - 120)
            h1_bbox = cd.textbbox((56, 162), pb["h1"], font=f_n1)
            sw_p = _ease_out_expo(_clamp((lt - 0.30) / 0.45))
            if sw_p > 0.01:
                sw_w = int((h1_bbox[2] - h1_bbox[0] + 22) * sw_p)
                cd.rectangle([h1_bbox[0] - 8, h1_bbox[1] - 4, h1_bbox[0] - 8 + sw_w, h1_bbox[3] + 8], fill=(*ac_b, 238))
            cd.text((56, 162), pb["h1"], fill=(248, 240, 226, 255) if sw_p > 0.35 else ink, font=f_n1)
            cd.text((56, 234), pb["h2"], fill=ink, font=f_n2)

            # Photo plate + wrapped body
            if portrait:
                pic = pb["small_l"].resize((cw - 96, 440), Image.LANCZOS)
                card.paste(pic, (48, 326))
                cd.rectangle([46, 324, cw - 46, 768], outline=ink, width=3)
                lines = _wrap_text(cd, pb["line"], f_body, cw - 110)[:6]
                for li, ln in enumerate(lines):
                    cd.text((55, 800 + li * 34), ln, fill=ink, font=f_body)
            else:
                pic = pb["small_l"].resize((400, 290), Image.LANCZOS)
                card.paste(pic, (48, 322))
                cd.rectangle([46, 320, 450, 614], outline=ink, width=3)
                lines = _wrap_text(cd, pb["line"], f_body, 480)[:8]
                for li, ln in enumerate(lines):
                    cd.text((480, 326 + li * 32), ln, fill=ink, font=f_body)

            sx = sy = 0.0
            stamp_t = min(1.2, pb["dur"] * 0.38)
            if lt >= stamp_t:
                sp = _clamp((lt - stamp_t) / 0.14)
                sc = _lerp(1.9, 1.0, _ease_out_expo(sp))
                st = STAMP_IMG.resize((max(12, int(STAMP_IMG.width * sc)), max(12, int(STAMP_IMG.height * sc))), Image.BICUBIC)
                st.putalpha(st.split()[3].point(lambda a: int(a * _clamp(sp * 2.2))))
                card.alpha_composite(st, (int(cw * 0.77 - st.width // 2), int(ch * 0.80 - st.height // 2)))
                if lt < stamp_t + 0.25:
                    dec = math.exp(-(lt - stamp_t) * 15.0)
                    sx = math.sin((lt - stamp_t) * 90) * 10 * dec
                    sy = math.cos((lt - stamp_t) * 110) * 6 * dec

            fly = _ease_out_expo(_clamp(lt / 0.5))
            csc = _lerp(0.86, 1.01, p) * _lerp(0.92, 1.0, fly)
            scaled = card.resize((int(cw * csc), int(ch * csc)), Image.BILINEAR)
            _paste_shadowed(bg, scaled, W * 0.5 + sx, H * 0.48 + _lerp(80, 0, fly) + sy, angle=_lerp(-3.8, -1.0, p))
            bg.alpha_composite(SCRIM_BOT)
            _draw_tracked(ImageDraw.Draw(bg), W // 2, H - (180 if portrait else 108), pb["kicker"], f_sans_k, (*ac_a, 240), tracking=7)
            frame = bg

        elif layout == "hero_contrast_title":
            bg = _ken_burns(pb["plate_mid"], W, H, _lerp(1.0, 1.15, p), _lerp(-30, 30, p), _lerp(14, -12, p)).convert("RGBA")
            bg.alpha_composite(SCRIM_TEXT)
            emb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_embers(emb, t, 0.9)
            bg.alpha_composite(emb)
            tx_x = W * (0.5 if portrait else 0.60)
            ty_mid = H * (0.55 if portrait else 0.47)
            ko = _ease_out_expo(_clamp((lt - 0.06) / 0.32))
            _draw_tracked(ImageDraw.Draw(bg), tx_x, ty_mid - 110, pb["kicker"], f_sans_k, (*ac_a, int(255 * ko)), tracking=8)
            tmp_d = ImageDraw.Draw(bg)
            max_tw = int(W * (0.84 if portrait else 0.66))
            f1 = _fit_font(tmp_d, pb["h1"], hero_fonts, 86 if portrait else 104, max_tw)
            f2 = _fit_font(tmp_d, pb["h2"], hero_fonts, 68 if portrait else 88, max_tw)
            o1 = _ease_out_expo(_clamp((lt - 0.16) / 0.32))
            _draw_glow_text(bg, (tx_x, ty_mid - 12 + _lerp(36, 0, o1)), pb["h1"], f1, (*tx_main, int(255 * o1)), (0, 0, 0, int(210 * o1)), blur=10)
            o2 = _ease_out_expo(_clamp((lt - 0.38) / 0.34))
            _draw_glow_text(bg, (tx_x, ty_mid + 104 + _lerp(42, 0, o2)), pb["h2"], f2, (*ac_b, int(255 * o2)), (*ac_b, int(190 * o2)), blur=18)
            up = _ease_out_expo(_clamp((lt - 0.62) / 0.42))
            if up > 0.01:
                uw = int((560 if portrait else 680) * up)
                ImageDraw.Draw(bg).rectangle([tx_x - uw // 2, ty_mid + 170, tx_x + uw // 2, ty_mid + 177], fill=(*ac_b, 245))
            frame = bg

        elif layout == "evidence_board_string":
            bg = _ken_burns(pb["plate_dark"], W, H, _lerp(1.04, 1.15, p), _lerp(24, -24, p), 0).convert("RGBA")
            bg.alpha_composite(Image.new("RGBA", (W, H), (*pal["bg_tint"], 185)))
            emb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_embers(emb, t, 0.7)
            bg.alpha_composite(emb)

            cw, ch = 540, 410
            left_c = Image.new("RGBA", (cw, ch), (18, 17, 19, 255))
            ld = ImageDraw.Draw(left_c)
            ld.rectangle([0, 0, cw - 1, ch - 1], outline=(*ac_a, 185), width=4)
            left_c.paste(pb["small_l"].resize((cw - 40, 290), Image.LANCZOS), (20, 20))
            ld.text((32, 348), pb["kicker"][:26], fill=(*ac_a, 255), font=f_sans_s, anchor="lm")
            ld.ellipse([cw - 50, 16, cw - 16, 50], fill=(*ac_b, 255))

            right_c = Image.new("RGBA", (cw, ch), (18, 17, 19, 255))
            rd = ImageDraw.Draw(right_c)
            rd.rectangle([0, 0, cw - 1, ch - 1], outline=(*ac_b, 195), width=4)
            rd.rectangle([34, 34, 270, 80], outline=(*ac_b, 235), width=3)
            rd.text((152, 57), pal["stamp"], fill=(*ac_b, 255), font=f_sans_s, anchor="mm")
            f_st = _fit_font(rd, pb["stat"], hero_fonts, 108, cw - 72, min_sz=48)
            f_es = _fit_font(rd, pb["h2"], FONT_SANS_CANDIDATES, 24, cw - 72, min_sz=16)
            rd.text((36, 206), pb["stat"], fill=(*tx_main, 255), font=f_st, anchor="lm")
            rd.text((36, 326), pb["h2"], fill=(*ac_a, 255), font=f_es, anchor="lm")
            rd.ellipse([16, 16, 50, 50], fill=(*ac_b, 255))

            pan = _lerp(28, -28, p)
            if portrait:
                lx, ly, rx, ry = W * 0.5 + pan * 0.4, H * 0.30, W * 0.5 - pan * 0.4, H * 0.68
            else:
                lx, ly, rx, ry = 560 + pan, 515 + math.sin(lt * 1.4) * 6, 1360 + pan, 530 - math.sin(lt * 1.2) * 6
            lin = _ease_out_expo(_clamp(lt / 0.4))
            rin = _ease_out_expo(_clamp((lt - 0.22) / 0.4))
            _paste_shadowed(bg, left_c, lx, ly + _lerp(50, 0, lin), angle=-3.4)
            _paste_shadowed(bg, right_c, rx, ry + _lerp(50, 0, rin), angle=3.0)

            sp = _ease_out_expo(_clamp((lt - 0.48) / 0.6))
            if sp > 0.01:
                p1 = (lx + (0 if portrait else 225), ly + (170 if portrait else -155))
                p2 = (rx - (0 if portrait else 225), ry - (170 if portrait else 155))
                steps = 32
                pts = [(_lerp(p1[0], p2[0], k / steps), _lerp(p1[1], p2[1], k / steps) + math.sin(k / steps * math.pi) * (20 if portrait else 62)) for k in range(max(2, int(steps * sp)))]
                gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(gl).line(pts, fill=(*ac_b, 150), width=13)
                bg.alpha_composite(gl.filter(ImageFilter.GaussianBlur(7)))
                ImageDraw.Draw(bg).line(pts, fill=(*ac_b, 255), width=5)

            bg.alpha_composite(SCRIM_BOT)
            _draw_tracked(ImageDraw.Draw(bg), W // 2, H - (170 if portrait else 104), pb["h1"], f_sans_k, (*ac_a, 235), tracking=8)
            frame = bg

        elif layout == "stat_counter_slam":
            sc_z, dx_c, dy_c = _camera_params(pb["cam_mode"], p, portrait)
            bg = _ken_burns(pb["plate_dark"], W, H, sc_z, dx_c, dy_c).convert("RGBA")
            gd = ImageDraw.Draw(bg)
            grid_step = 80 if not portrait else 72
            for gx in range(0, W, grid_step):
                gd.line([gx, 0, gx, H], fill=(*ac_a, 24), width=1)
            for gy in range(0, H, grid_step):
                gd.line([0, gy, W, gy], fill=(*ac_a, 24), width=1)
            emb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_embers(emb, t, 0.75)
            bg.alpha_composite(emb)
            in_p = _ease_out_expo(_clamp(lt / 0.45))
            cy_s = H * (0.46 if portrait else 0.47)
            _draw_tracked(gd, W // 2, cy_s - (170 if portrait else 160), pb["stamp"], f_sans_k, (*ac_b, int(245 * in_p)), tracking=10)
            f_big = _fit_font(gd, pb["stat"], hero_fonts, 180 if portrait else 210, int(W * 0.86), min_sz=72)
            _draw_glow_text(bg, (W // 2, cy_s - 20 + _lerp(42, 0, in_p)), pb["stat"], f_big, (*tx_main, int(255 * in_p)), (*ac_b, int(200 * in_p)), blur=22)
            bar_w = int((W * 0.62 if portrait else W * 0.46) * _ease_out_expo(_clamp((lt - 0.25) / 0.55)))
            if bar_w > 4:
                ImageDraw.Draw(bg).rectangle([W // 2 - bar_w // 2, cy_s + 86, W // 2 + bar_w // 2, cy_s + 94], fill=(*ac_a, 245))
            f_ctx = _fit_font(ImageDraw.Draw(bg), pb["h1"], FONT_SANS_CANDIDATES, 42 if portrait else 48, int(W * 0.82), min_sz=22)
            _draw_glow_text(bg, (W // 2, cy_s + 148), pb["h1"], f_ctx, (*ac_a, int(245 * in_p)), (0, 0, 0, int(190 * in_p)), blur=8)
            frame = bg

        elif layout == "timeline_track":
            sc_z, dx_c, dy_c = _camera_params(pb["cam_mode"], p, portrait)
            bg = _ken_burns(pb["plate_dark"], W, H, sc_z, dx_c, dy_c).convert("RGBA")
            bg.alpha_composite(Image.new("RGBA", (W, H), (*pal["bg_tint"], 165)))
            rail_y = int(H * (0.63 if portrait else 0.72))
            x0, x1 = int(W * 0.10), int(W * 0.90)
            td = ImageDraw.Draw(bg)
            td.line([x0, rail_y, x1, rail_y], fill=(*tx_sub, 120), width=4)
            for tk in range(9):
                tx = int(_lerp(x0, x1, tk / 8.0))
                th_tk = 22 if tk % 2 == 0 else 12
                td.line([tx, rail_y - th_tk, tx, rail_y + th_tk], fill=(*ac_a, 170), width=3)
            px = int(_lerp(x0, x1, _ease_out_expo(_clamp(p * 1.15))))
            td.line([x0, rail_y, px, rail_y], fill=(*ac_b, 255), width=7)
            td.ellipse([px - 18, rail_y - 18, px + 18, rail_y + 18], fill=(*ac_b, 255), outline=(*tx_main, 255), width=4)
            # Floating archival thumbnail above the rail
            tw_c, th_c = (780, 480) if portrait else (740, 420)
            thumb_card = Image.new("RGBA", (tw_c, th_c), (14, 15, 20, 255))
            thumb_card.paste(pb["small_l"].resize((tw_c - 24, th_c - 24), Image.LANCZOS), (12, 12))
            ImageDraw.Draw(thumb_card).rectangle([0, 0, tw_c - 1, th_c - 1], outline=(*ac_a, 215), width=4)
            fly_t = _ease_out_expo(_clamp(lt / 0.42))
            _paste_shadowed(bg, thumb_card, W * 0.5 + _lerp(-30, 30, p), H * (0.35 if portrait else 0.40) + _lerp(50, 0, fly_t), angle=_lerp(-1.4, 1.0, p))
            _draw_tracked(ImageDraw.Draw(bg), W // 2, rail_y - (95 if portrait else 74), pb["kicker"], f_sans_k, (*ac_a, 250), tracking=8)
            f_tl = _fit_font(ImageDraw.Draw(bg), pb["h2"], hero_fonts, 44 if portrait else 50, int(W * 0.80), min_sz=22)
            _draw_glow_text(bg, (W // 2, rail_y + 62), pb["h2"], f_tl, (*tx_main, 255), (*ac_b, 150), blur=10)
            frame = bg

        elif layout == "cinematic_split_compare":
            sc_z, dx_c, dy_c = _camera_params(pb["cam_mode"], p, portrait)
            left_full = _ken_burns(pb["plate_mid"], W, H, sc_z, -24, dy_c).convert("RGBA")
            right_src = pb["small_r"].resize((int(W * 1.12), int(H * 1.12)), Image.LANCZOS)
            right_full = _ken_burns(right_src, W, H, _lerp(1.02, 1.12, p), 24, -dy_c).convert("RGBA")
            bg = left_full.copy()
            wipe = _ease_out_expo(_clamp((lt - 0.10) / 0.55))
            if portrait:
                split_y = int(H * _lerp(0.18, 0.50, wipe))
                bg.paste(right_full.crop((0, split_y, W, H)), (0, split_y))
                sd_c = ImageDraw.Draw(bg)
                sd_c.line([0, split_y, W, split_y], fill=(*ac_b, 255), width=8)
            else:
                split_x = int(W * _lerp(0.16, 0.50, wipe))
                bg.paste(right_full.crop((split_x, 0, W, H)), (split_x, 0))
                sd_c = ImageDraw.Draw(bg)
                sd_c.line([split_x, 0, split_x, H], fill=(*ac_b, 255), width=8)
            bg.alpha_composite(SCRIM_BOT)
            op_c = _ease_out_expo(_clamp((lt - 0.25) / 0.4))
            _draw_tracked(ImageDraw.Draw(bg), W // 2, H - (220 if portrait else 136), pb["kicker"], f_sans_k, (*ac_a, int(245 * op_c)), tracking=8)
            f_sc = _fit_font(ImageDraw.Draw(bg), pb["h1"], hero_fonts, 60 if portrait else 66, int(W * 0.86), min_sz=26)
            _draw_glow_text(bg, (W // 2, H - (140 if portrait else 78)), pb["h1"], f_sc, (*tx_main, int(255 * op_c)), (0, 0, 0, int(210 * op_c)), blur=10)
            frame = bg

        elif layout == "spotlight_quote_card":
            sc_z, dx_c, dy_c = _camera_params(pb["cam_mode"], p, portrait)
            bg = _ken_burns(pb["plate_dark"], W, H, sc_z, dx_c, dy_c).convert("RGBA")
            spot = Image.new("RGBA", (W, H), (4, 5, 8, 210))
            spd = ImageDraw.Draw(spot)
            r_x, r_y = int(W * (0.46 if portrait else 0.40)), int(H * (0.30 if portrait else 0.36))
            spd.ellipse([W // 2 - r_x, H // 2 - r_y, W // 2 + r_x, H // 2 + r_y], fill=(24, 26, 36, 70))
            bg.alpha_composite(spot.filter(ImageFilter.GaussianBlur(42)))
            emb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_embers(emb, t, 0.85)
            bg.alpha_composite(emb)
            in_q = _ease_out_expo(_clamp(lt / 0.45))
            cy_q = H * 0.48
            qw = int((W * 0.72 if portrait else W * 0.54) * in_q)
            qd = ImageDraw.Draw(bg)
            if qw > 8:
                qd.rectangle([W // 2 - qw // 2, cy_q - 150, W // 2 + qw // 2, cy_q - 144], fill=(*ac_b, 240))
                qd.rectangle([W // 2 - qw // 2, cy_q + 150, W // 2 + qw // 2, cy_q + 156], fill=(*ac_a, 240))
            _draw_tracked(qd, W // 2, cy_q - 188, pb["stamp"], f_sans_k, (*ac_a, int(245 * in_q)), tracking=10)
            q_lines = _wrap_text(qd, pb["line"], _pick_font(hero_fonts, 54 if portrait else 58), int(W * (0.80 if portrait else 0.68)))[:4]
            q_font = _pick_font(hero_fonts, 54 if portrait else 58)
            start_qy = cy_q - (len(q_lines) - 1) * 34
            for li, ln in enumerate(q_lines):
                _draw_glow_text(bg, (W // 2, start_qy + li * 68 + _lerp(24, 0, in_q)), ln, q_font, (*tx_main, int(255 * in_q)), (*ac_b, int(130 * in_q)), blur=10)
            frame = bg

        else:  # full_bleed_hero
            sc_z, dx_c, dy_c = _camera_params(pb["cam_mode"], p, portrait)
            bg = _ken_burns(pb["plate"], W, H, sc_z, dx_c, dy_c).convert("RGBA")
            emb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_embers(emb, t, 0.95)
            bg.alpha_composite(emb)
            bg.alpha_composite(SCRIM_BOT)
            op = _ease_out_expo(_clamp((lt - 0.14) / 0.44))
            ty = _lerp(30, 0, op)
            cy_base = H - (250 if portrait else 148)
            _draw_tracked(ImageDraw.Draw(bg), W // 2, cy_base - 66 + ty, pb["kicker"], f_sans_k, (*ac_a, int(255 * op)), tracking=9)
            fb_txt = f"{pb['h1']} {pb['h2']}".strip()
            f_fb = _fit_font(ImageDraw.Draw(bg), fb_txt, hero_fonts, 72 if portrait else 86, int(W * 0.86))
            _draw_glow_text(bg, (W // 2, cy_base + ty), fb_txt, f_fb, (*tx_main, int(255 * op)), (*ac_b, int(170 * op)), blur=14)
            frame = bg

        # Dynamic rotating beat transition (never repeats adjacent style)
        if lt < 0.22 and bi > 0:
            tp = lt / 0.22
            tmode = pb.get("trans_mode", "accent_flash")
            if tmode == "dip_black":
                frame.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int((1 - tp) ** 2 * 225))))
            elif tmode == "wipe_bar":
                wx = int(W * tp)
                ImageDraw.Draw(frame).rectangle([max(0, wx - 160), 0, wx, H], fill=(*ac_b, int((1 - tp) * 195)))
            elif tmode == "soft_bloom":
                frame.alpha_composite(Image.new("RGBA", (W, H), (*ac_b, int((1 - tp) ** 2 * 85))))
            else:
                frame.alpha_composite(Image.new("RGBA", (W, H), (*ac_a, int((1 - tp) ** 2 * 95))))

        if bar_h > 0:
            fd = ImageDraw.Draw(frame)
            fd.rectangle([0, 0, W, bar_h], fill=(2, 2, 4, 255))
            fd.rectangle([0, H - bar_h, W, H], fill=(2, 2, 4, 255))

        arr = np.asarray(frame.convert("RGB"), dtype=np.float32)
        arr = np.clip(arr * VIG[..., None] + GRAINS[fi % 6], 0, 255).astype(np.uint8)
        proc.stdin.write(arr.tobytes())

        gray = arr[::14, ::14].mean(axis=2)
        if prev_gray is not None:
            if float(np.mean(np.abs(gray - prev_gray))) < 0.35:
                still_run += 1
                max_still = max(max_still, still_run)
            else:
                still_run = 0
        prev_gray = gray

        if next_probe_idx < len(probe_slots) and t >= probe_slots[next_probe_idx]:
            probe_imgs.append((t, Image.fromarray(arr)))
            next_probe_idx += 1

    proc.stdin.close()
    rc = proc.wait()
    elapsed = time.time() - t0
    if rc != 0:
        raise RuntimeError(f"FFmpeg mux failed with exit code {rc}")

    # Save 6-frame probe sheet
    tw, th = (360, 640) if portrait else (960, 540)
    cols, rows = (3, 2) if portrait else (2, 3)
    sheet = Image.new("RGB", (tw * cols, th * rows), (8, 8, 10))
    sd = ImageDraw.Draw(sheet)
    for idx, (ts, im) in enumerate(probe_imgs[:6]):
        x, y = (idx % cols) * tw, (idx // cols) * th
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        sd.rectangle([x + 10, y + 10, x + 135, y + 40], fill=(0, 0, 0))
        sd.text((x + 18, y + 17), f"t={ts:.1f}s", fill=pal["accent_a"], font=f_sans_s)
    sheet.save(probe_jpg, quality=92)

    return {
        "niche": nkey,
        "topic": topic,
        "aspect": aspect,
        "duration_s": round(cur_t, 2),
        "frames": total_frames,
        "elapsed_s": round(elapsed, 2),
        "sec_per_frame": round(elapsed / total_frames, 3),
        "max_still_run": max_still,
        "gate_g2_pass": max_still <= 3,
        "mp4_bytes": os.path.getsize(out_mp4),
        "probe_bytes": os.path.getsize(probe_jpg),
        "real_assets_used": sum(1 for p in prepared if p["has_real_asset"]),
        "total_beats": len(prepared),
    }
