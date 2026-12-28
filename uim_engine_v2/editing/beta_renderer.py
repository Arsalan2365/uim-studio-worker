"""End-to-end UIM V2 Beta Documentary Pipeline Runner.

Connects:
  1. Subsystem A (AssetRegistry + EvidenceGuard, Stage 1.1.3 hardened)
  2. Persistent Visual Memory / Motif Ledger
  3. Narration-first Beat Analyzer & 7-niche Scene Planner
  4. Real Audio Mix (Charon narration WAVs + ambience bed + transition SFX)
  5. 1920x1080 24 FPS Documentary Compositor (6 distinct visual treatments)
  6. FFmpeg H.264/AAC encoding
  7. Automated Technical QA + 3x3 Contact Sheet
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Ensure uim_engine_v2 is importable when run as a script
_THIS_DIR = Path(__file__).resolve()
_PKG_PARENT = _THIS_DIR.parents[2]
if str(_PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(_PKG_PARENT))

from uim_engine_v2.acquisition import AssetRecord, AssetRegistry
from uim_engine_v2.editing.beat_planner import plan_documentary
from uim_engine_v2.editing.beta_qa import run_qa
from uim_engine_v2.visual_memory import TreatmentSignature, VisualMemoryLedger

W, H = 1920, 1080
FPS = 24
SR = 48000


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for c in candidates:
        if Path(c).is_file():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def _load_serif(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        ]
    )
    for c in candidates:
        if Path(c).is_file():
            return ImageFont.truetype(c, size=size)
    return _load_font(size, bold=bold)


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _measure_wav_sec(wav_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(proc.stdout.strip())


def _crop_ken_burns(
    img: Image.Image,
    zoom: float,
    fx: float = 0.5,
    fy: float = 0.5,
) -> Image.Image:
    """Focal-point-aware crop & scale to 1920x1080 without distortion."""
    iw, ih = img.size
    target_ar = W / H
    if iw / ih > target_ar:
        base_h = ih
        base_w = ih * target_ar
    else:
        base_w = iw
        base_h = iw / target_ar
    crop_w = base_w / max(1.0, zoom)
    crop_h = base_h / max(1.0, zoom)
    cx = iw * max(0.0, min(1.0, fx))
    cy = ih * max(0.0, min(1.0, fy))
    x0 = max(0.0, min(iw - crop_w, cx - crop_w / 2.0))
    y0 = max(0.0, min(ih - crop_h, cy - crop_h / 2.0))
    return img.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((W, H), Image.Resampling.LANCZOS)


def _project_point(
    px: float,
    py: float,
    img_size: tuple[int, int],
    zoom: float,
    fx: float = 0.5,
    fy: float = 0.5,
) -> tuple[int, int]:
    """Project a canonical 1920x1080 plate coordinate through the exact _crop_ken_burns transform."""
    iw, ih = img_size
    target_ar = W / H
    if iw / ih > target_ar:
        base_h = ih
        base_w = ih * target_ar
    else:
        base_w = iw
        base_h = iw / target_ar
    # Map canonical (px, py) in [0..W, 0..H] onto the source plate's centered 16:9 base crop
    src_x = (iw - base_w) / 2.0 + (px / W) * base_w
    src_y = (ih - base_h) / 2.0 + (py / H) * base_h
    crop_w = base_w / max(1.0, zoom)
    crop_h = base_h / max(1.0, zoom)
    cx = iw * max(0.0, min(1.0, fx))
    cy = ih * max(0.0, min(1.0, fy))
    x0 = max(0.0, min(iw - crop_w, cx - crop_w / 2.0))
    y0 = max(0.0, min(ih - crop_h, cy - crop_h / 2.0))
    ox = (src_x - x0) / crop_w * W
    oy = (src_y - y0) / crop_h * H
    return int(round(ox)), int(round(oy))


def _draw_animated_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[int, int]],
    progress: float,
    color: tuple[int, int, int, int],
    width: int = 5,
) -> None:
    if len(pts) < 2 or progress <= 0.0:
        return
    segs = len(pts) - 1
    total_f = progress * segs
    full = int(total_f)
    rem = total_f - full
    for i in range(min(full, segs)):
        draw.line((pts[i], pts[i + 1]), fill=color, width=width)
    if full < segs and rem > 0.0:
        x0, y0 = pts[full]
        x1, y1 = pts[full + 1]
        draw.line(((x0, y0), (int(x0 + (x1 - x0) * rem), int(y0 + (y1 - y0) * rem))), fill=color, width=width)


def _add_vignette_mask(strength: float = 0.45) -> Image.Image:
    y, x = np.ogrid[:H, :W]
    nx = (x - W / 2.0) / (W / 2.0)
    ny = (y - H / 2.0) / (H / 2.0)
    r = np.sqrt(nx * nx + ny * ny)
    alpha = np.clip((r - 0.55) / 0.85, 0.0, 1.0) ** 1.7 * (255.0 * strength)
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 3] = alpha.astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def _draw_evidence_badge(draw: ImageDraw.ImageDraw, text: str, font_small: ImageFont.ImageFont) -> None:
    bbox = draw.textbbox((0, 0), text, font=font_small)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 14, 7
    x0, y0 = 44, 34
    draw.rounded_rectangle(
        (x0, y0, x0 + tw + pad_x * 2 + 14, y0 + th + pad_y * 2),
        radius=6,
        fill=(14, 14, 18, 195),
        outline=(212, 163, 89, 170),
        width=1,
    )
    draw.ellipse((x0 + 10, y0 + pad_y + 3, x0 + 19, y0 + pad_y + 12), fill=(212, 163, 89, 255))
    draw.text((x0 + 26, y0 + pad_y - 1), text, fill=(242, 236, 224, 245), font=font_small)


def _wrap_caption(text: str, font: ImageFont.ImageFont, max_width: int = 1460) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for w in words:
        trial = " ".join(cur + [w])
        if dummy.textlength(trial, font=font) <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines[:2]


def _draw_caption_bar(
    overlay: ImageDraw.ImageDraw,
    beats: list[dict[str, Any]],
    global_t: float,
    font_cap: ImageFont.ImageFont,
) -> None:
    active = None
    for b in beats:
        if b["start_sec"] <= global_t <= b["end_sec"]:
            active = b
            break
    if active is None or not active["text"].strip():
        return
    lines = _wrap_caption(active["text"], font_cap, max_width=1520)
    line_h = 44
    block_h = len(lines) * line_h + 24
    y_top = H - block_h - 48
    max_w = max(overlay.textlength(ln, font=font_cap) for ln in lines)
    x_pad = 32
    x0 = int((W - max_w) / 2 - x_pad)
    x1 = int((W + max_w) / 2 + x_pad)
    overlay.rounded_rectangle(
        (x0, y_top, x1, y_top + block_h),
        radius=10,
        fill=(10, 10, 14, 195),
        outline=(212, 163, 89, 100),
        width=1,
    )
    for idx, ln in enumerate(lines):
        lw = overlay.textlength(ln, font=font_cap)
        lx = int((W - lw) / 2)
        ly = y_top + 12 + idx * line_h
        overlay.text((lx + 2, ly + 2), ln, fill=(0, 0, 0, 210), font=font_cap)
        overlay.text((lx, ly), ln, fill=(248, 244, 236, 255), font=font_cap)


def _build_mixed_audio(
    wav_paths: list[Path],
    scene_durs: list[float],
    out_wav: Path,
    *,
    work_dir: Path,
) -> float:
    """Concatenate real Charon narration WAVs + subtle ambience bed + transition SFX cues."""
    norm_wavs: list[Path] = []
    for idx, wp in enumerate(wav_paths):
        dst = work_dir / f"narr_{idx:02d}_48k.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(wp),
                "-ar",
                str(SR),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(dst),
            ],
            check=True,
        )
        norm_wavs.append(dst)

    list_file = work_dir / "concat_list.txt"
    list_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_wavs), encoding="utf-8")
    narr_full = work_dir / "narration_full.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(narr_full),
        ],
        check=True,
    )

    with wave.open(str(narr_full), "rb") as wf:
        n_frames = wf.getnframes()
        raw = np.frombuffer(wf.readframes(n_frames), dtype=np.int16).astype(np.float32) / 32768.0
    narration = raw.reshape(-1, 2)
    dur_sec = narration.shape[0] / SR
    t = np.linspace(0.0, dur_sec, narration.shape[0], endpoint=False, dtype=np.float32)

    # Gentle warm archival drone + soft filtered room tone
    rng = np.random.default_rng(1453)
    drone = (
        0.028 * np.sin(2 * np.pi * 55.0 * t)
        + 0.018 * np.sin(2 * np.pi * 82.4 * t + 0.4)
        + 0.012 * np.sin(2 * np.pi * 110.0 * t + 1.1)
    )
    swell = 0.65 + 0.35 * np.sin(2 * np.pi * 0.07 * t)
    bed_l = drone * swell
    bed_r = drone * (0.65 + 0.35 * np.sin(2 * np.pi * 0.07 * t + 0.6))

    # Subtle noise floor
    noise = rng.normal(0.0, 0.0022, size=t.shape[0]).astype(np.float32)
    bed = np.stack([bed_l + noise, bed_r + noise], axis=1)

    # Soft transition hits at scene boundaries + mid-scene shift
    sfx_times = [0.05]
    acc = 0.0
    for d in scene_durs:
        sfx_times.append(acc + d * 0.5)
        acc += d
        if acc < dur_sec - 0.5:
            sfx_times.append(acc)
    sfx = np.zeros_like(narration)
    for st in sfx_times:
        s0 = int(st * SR)
        slen = int(0.85 * SR)
        s1 = min(narration.shape[0], s0 + slen)
        if s1 <= s0:
            continue
        lt = np.linspace(0.0, (s1 - s0) / SR, s1 - s0, dtype=np.float32)
        env = np.exp(-lt * 4.5) * np.sin(np.pi * np.minimum(1.0, lt / 0.08))
        boom = 0.095 * env * np.sin(2 * np.pi * (68.0 - 26.0 * lt) * lt)
        sfx[s0:s1, 0] += boom
        sfx[s0:s1, 1] += boom

    # Sidechain-style ducking of bed under active speech
    env_speech = np.abs(narration).mean(axis=1)
    win = int(0.15 * SR)
    kernel = np.ones(win, dtype=np.float32) / win
    smooth = np.convolve(env_speech, kernel, mode="same")
    duck = np.clip(1.0 - 2.6 * smooth, 0.32, 1.0)[:, None]

    mixed = narration * 0.94 + bed * duck + sfx
    peak = float(np.max(np.abs(mixed)))
    if peak > 0.89:
        mixed = mixed * (0.89 / peak)
    pcm = np.clip(mixed * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return dur_sec


def run_beta_pipeline() -> dict[str, Any]:
    repo_root = Path("/working_dir/c_2d0580df2d6397be")
    beta_root = repo_root / "artifacts" / "file_generation" / "ttl=63d" / "intermediate" / "uim_v2_beta"
    work_dir = beta_root / "run_constantinople_beta"
    work_dir.mkdir(parents=True, exist_ok=True)
    storage_dir = work_dir / "asset_storage"
    ledger_path = work_dir / "visual_memory_ledger.json"
    out_dir = repo_root / "artifacts" / "file_generation" / "ttl=63d" / "output"
    mp4_path = out_dir / "uim_v2_beta_constantinople_1080p.mp4"
    sheet_path = out_dir / "uim_v2_beta_contact_sheet_3x3.jpg"
    manifest_path = work_dir / "beta_scene_manifest.json"
    qa_path = work_dir / "beta_qa_report.json"

    # 1. Register real visual plates through Subsystem A (Stage 1.1.3 hardened AssetRegistry + EvidenceGuard)
    plates_dir = out_dir / "v2_poc_m23"
    plate_specs = [
        ("plate_s01_aerial", "s01_a_aerial_dawn.jpg", "Aerial Dawn Reconstruction of Constantinople"),
        ("plate_s01_walls", "s01_b_walls_dawn.jpg", "Theodosian Walls at Dawn Reconstruction"),
        ("plate_s02_cutaway", "s02_walls_cutaway.jpg", "Theodosian Triple Wall Cutaway Illustration"),
        ("plate_s03_relief", "s03_bosphorus_relief.jpg", "Bosphorus & Golden Horn Relief Map Base"),
    ]
    registry = AssetRegistry("uim_v2_beta_c1453", storage_dir)
    loaded_plates: dict[str, Image.Image] = {}
    asset_ids: list[str] = []
    for aid, fname, title in plate_specs:
        src = plates_dir / fname
        raw = src.read_bytes()
        rec = AssetRecord(
            asset_id=aid,
            source_provider="uim_m23_local_plate",
            source_url=f"https://github.com/Arsalan2365/uim-studio-worker/blob/v2/dev/v2_poc_m23/{fname}",
            source_page_url="https://github.com/Arsalan2365/uim-studio-worker/tree/v2/dev",
            retrieved_at_utc="2026-12-28T10:00:00Z",
            asset_type="ai_reconstruction",
            authenticity_class="ai_reconstruction",
            license_status="proprietary_generated",
            license_evidence="Project-generated M2.3 synthetic visual plate (non-archival).",
            attribution_text=f"{title} — UniverseInMinute Studio × VintageDossier PRO (Synthetic Reconstruction)",
            source_verification_status="unverified",
            mime_type="image/jpeg",
            disclosure_required=True,
            disclosure_label="SYNTHETIC RECONSTRUCTION — NOT PRIMARY ARCHIVAL EVIDENCE",
        )
        if aid not in registry._id_index:
            registry.register_bytes(rec, raw)
        asset_ids.append(aid)
        with Image.open(src) as im:
            loaded_plates[aid] = im.convert("RGB")
    registry.save_manifest()
    integrity_errors = registry.verify_integrity()

    # 2. Measure real Charon TTS narration WAVs
    vo_dir = repo_root / "user_uploaded_files" / "ttl=63d" / "tool_generated"
    scenes_script = [
        {
            "scene_id": "s01_hook",
            "wav": vo_dir / "poc_s01_hook.wav",
            "archetype": "historical_environment",
            "badge": "SYNTHETIC RECONSTRUCTION  ·  CONSTANTINOPLE  ·  MAY 29, 1453",
            "text": (
                "At dawn on May twenty-ninth, fourteen fifty-three, a thousand years of Roman history "
                "had less than two hours left to live. Behind a triple line of stone that had broken "
                "twenty-two invading armies stood fewer than eight thousand exhausted defenders. "
                "Outside in the mist waited an Ottoman empire armed with the largest bronze cannon "
                "Europe had ever seen. For the final time, the ancient city of Constantinople braced for sunrise."
            ),
        },
        {
            "scene_id": "s02_thesis",
            "wav": vo_dir / "poc_s02_thesis.wav",
            "archetype": "kinetic_thesis",
            "badge": "EDITORIAL GRAPHIC & SYNTHETIC CUTAWAY  ·  53-DAY SIEGE",
            "text": (
                "This is not simply the story of a medieval city falling. It is the story of how a "
                "rejected weapon designer, an impossible overland engineering gamble, and a single "
                "collapsing line permanently rewired the map between Europe and Asia. Fifty-three days "
                "of siege shattered a thousand-year border, closed old imperial crossroads, and pushed "
                "rival kingdoms westward across open oceans. Every decision came down to geometry, bronze, and nerve."
            ),
        },
        {
            "scene_id": "s03_geo_overview",
            "wav": vo_dir / "poc_s03_geo_overview.wav",
            "archetype": "geographic_theater",
            "badge": "SYNTHETIC RELIEF CARTOGRAPHY  ·  BOSPHORUS & GOLDEN HORN",
            "text": (
                "To understand why Constantinople survived a full millennium, look closely at the shape "
                "of the ground. Built on a jagged triangular peninsula, two entire sides were armored by "
                "deep water and fierce coastal currents — the Sea of Marmara to the south, and the "
                "sheltered inlet called the Golden Horn to the north. Only one western flank touched dry "
                "land, sealed by the mighty Theodosian Walls: a sixty-foot moat, an outer parapet, and "
                "massive forty-foot inner towers."
            ),
        },
    ]

    scene_durs: list[float] = []
    for sc in scenes_script:
        dur = _measure_wav_sec(sc["wav"])
        sc["duration_sec"] = dur
        scene_durs.append(dur)

    # 3. Persistent Visual Memory & Narration-first Scene Plan
    ledger = VisualMemoryLedger(ledger_path, history_window=15)
    manifest = plan_documentary(
        video_id="uim_v2_beta_c1453_ep01",
        title="The Fall of Constantinople (1453) — V2 Beta Sample",
        niche_id="history",
        scenes_input=scenes_script,
        ledger=ledger,
        asset_ids=asset_ids,
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # 4. Real mixed audio bed
    mixed_wav = work_dir / "mixed_audio_48k.wav"
    total_dur = _build_mixed_audio([sc["wav"] for sc in scenes_script], scene_durs, mixed_wav, work_dir=work_dir)
    total_frames = int(round(total_dur * FPS))

    # 5. Pre-allocate fonts & vignette
    f_badge = _load_font(19, bold=True)
    f_cap = _load_font(31, bold=False)
    f_title = _load_serif(74, bold=True)
    f_sub = _load_font(26, bold=True)
    f_kpi = _load_serif(66, bold=True)
    f_small = _load_font(20, bold=True)
    f_tiny = _load_font(17, bold=False)
    vignette = _add_vignette_mask(0.48)

    s1_end = scene_durs[0]
    s2_end = s1_end + scene_durs[1]
    all_beats = [b for sc in manifest["scenes"] for b in sc["beats"]]

    p_aerial = loaded_plates["plate_s01_aerial"]
    p_walls = loaded_plates["plate_s01_walls"]
    p_cut = loaded_plates["plate_s02_cutaway"]
    p_relief = loaded_plates["plate_s03_relief"]

    # 6. Render frames directly into FFmpeg H.264/AAC pipe
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(mixed_wav),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        str(SR),
        "-shortest",
        "-movflags",
        "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for fi in range(total_frames):
            t = fi / FPS
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)

            if t < s1_end:
                lt = t
                dur = scene_durs[0]
                frac = lt / dur
                badge = manifest["scenes"][0]["evidence_badge"]
                if frac < 0.52:
                    # Treatment 1: Focal-point aerial parallax + opening date stamp
                    p = frac / 0.52
                    base = _crop_ken_burns(p_aerial, zoom=1.02 + 0.14 * _ease_in_out(p), fx=0.48 + 0.04 * p, fy=0.46)
                    alpha_in = _ease_out_cubic(min(1.0, lt / 1.4)) * (1.0 - max(0.0, (p - 0.84) / 0.16))
                    if alpha_in > 0.02:
                        a255 = int(245 * alpha_in)
                        od.text((92, 160), "MAY 29, 1453", fill=(212, 163, 89, a255), font=f_sub)
                        od.line((92, 200, 92 + int(220 * alpha_in), 200), fill=(212, 163, 89, a255), width=3)
                        od.text((92, 218), "CONSTANTINOPLE", fill=(248, 243, 233, a255), font=f_title)
                        od.text((96, 306), "1,000 YEARS OF ROMAN HISTORY  ·  FINAL DAWN", fill=(224, 216, 202, int(220 * alpha_in)), font=f_small)
                else:
                    # Treatment 2: Walls bastion push-in + animated numeric telemetry
                    p = (frac - 0.52) / 0.48
                    base = _crop_ken_burns(p_walls, zoom=1.03 + 0.15 * _ease_in_out(p), fx=0.52 - 0.04 * p, fy=0.50)
                    # Cross-dissolve blend on entry
                    if p < 0.10:
                        a_prev = _crop_ken_burns(p_aerial, zoom=1.16, fx=0.52, fy=0.46)
                        base = Image.blend(a_prev, base, p / 0.10)
                    panel_a = int(225 * _ease_out_cubic(min(1.0, p / 0.18)))
                    od.rounded_rectangle((1240, 140, 1840, 390), radius=12, fill=(14, 14, 18, int(panel_a * 0.85)), outline=(212, 163, 89, panel_a), width=2)
                    c_armies = int(round(22 * _ease_out_cubic(min(1.0, p / 0.40))))
                    c_def = int(round(8000 * _ease_out_cubic(min(1.0, max(0.0, (p - 0.15) / 0.45)))))
                    od.text((1280, 168), f"{c_armies}", fill=(212, 163, 89, panel_a), font=f_kpi)
                    od.text((1388, 198), "ARMIES BROKEN", fill=(235, 228, 214, panel_a), font=f_small)
                    od.line((1280, 260, 1800, 260), fill=(212, 163, 89, int(panel_a * 0.5)), width=1)
                    od.text((1280, 282), f"<{c_def:,}", fill=(244, 118, 92, panel_a), font=f_kpi)
                    od.text((1565, 312), "DEFENDERS", fill=(235, 228, 214, panel_a), font=f_small)

            elif t < s2_end:
                lt = t - s1_end
                dur = scene_durs[1]
                frac = lt / dur
                badge = manifest["scenes"][1]["evidence_badge"]
                if frac < 0.58:
                    # Treatment 3: Bespoke kinetic dark editorial motion graphic & 53-day animated timeline
                    # Continuous parallax grid, sweeping light band, live day counter & pulsing nodes prevent static holds.
                    base = Image.new("RGB", (W, H), (17, 16, 14))
                    bd = ImageDraw.Draw(base)
                    gx_shift = int((lt * 38) % 80)
                    gy_shift = int((lt * 16) % 80)
                    for gx in range(-80 + gx_shift, W + 80, 80):
                        bd.line((gx, 0, gx, H), fill=(44, 38, 31), width=1)
                    for gy in range(-80 + gy_shift, H + 80, 80):
                        bd.line((0, gy, W, gy), fill=(36, 32, 26), width=1)
                    # Moving warm diagonal light sweep
                    sweep_x = int(((lt * 220) % (W + 600)) - 300)
                    od.polygon(
                        [(sweep_x, 0), (sweep_x + 260, 0), (sweep_x + 60, H), (sweep_x - 200, H)],
                        fill=(212, 163, 89, 22),
                    )
                    # Faint drifting ghost numeral
                    day_num = min(53, max(1, int(round(1 + 52 * (frac / 0.56)))))
                    od.text((1490, 138), f"DAY {day_num:02d}", fill=(212, 163, 89, 210), font=f_kpi)
                    od.text((1496, 220), "OF 53-DAY SIEGE", fill=(205, 196, 180, 185), font=f_small)

                    rev = _ease_out_cubic(min(1.0, lt / 1.5))
                    od.text((120, 150), "53-DAY SIEGE THESIS", fill=(212, 163, 89, int(255 * rev)), font=f_sub)
                    od.text((120, 208), "GEOMETRY, BRONZE & NERVE", fill=(246, 240, 230, int(255 * rev)), font=_load_serif(58, bold=True))

                    # Animated timeline bar with traveling glow head
                    tx0, tx1, ty = 140, 1780, 490
                    od.line((tx0, ty, tx1, ty), fill=(95, 86, 74, 220), width=4)
                    prog = _ease_in_out(min(1.0, lt / (dur * 0.52)))
                    head_x = int(tx0 + (tx1 - tx0) * prog)
                    od.line((tx0, ty, head_x, ty), fill=(212, 163, 89, 255), width=6)
                    # Continuous traveling beacon ring
                    glow_r = 18 + int(10 * (0.5 + 0.5 * math.sin(lt * 5.0)))
                    od.ellipse((head_x - glow_r, ty - glow_r, head_x + glow_r, ty + glow_r), outline=(244, 178, 92, 190), width=3)

                    nodes = [
                        (0.10, "DAY 1 · APR 6", "REJECTED DESIGNER", "Urban's bronze cannon"),
                        (0.45, "DAY 17 · APR 22", "OVERLAND FLEET", "Ships hauled uphill"),
                        (0.84, "DAY 53 · MAY 29", "SINGLE BREACH", "Trade map rewired"),
                    ]
                    for nf, ndate, ntitle, nsub in nodes:
                        nx = int(tx0 + (tx1 - tx0) * nf)
                        active = prog >= nf - 0.04
                        col = (212, 163, 89, 255) if active else (110, 102, 92, 180)
                        r = 15 + (int(4 * math.sin(lt * 3.8 + nf * 10)) if active else 0)
                        od.ellipse((nx - r, ty - r, nx + r, ty + r), fill=col, outline=(17, 16, 14, 255), width=3)
                        od.text((nx - 105, ty - 56), ndate, fill=col, font=f_small)
                        od.text((nx - 115, ty + 34), ntitle, fill=(248, 244, 236, 245 if active else 120), font=f_sub)
                        od.text((nx - 105, ty + 72), nsub, fill=(195, 188, 175, 220 if active else 100), font=f_tiny)

                    # Animated bottom thesis meter bar (adds continuous low-amplitude motion)
                    od.rectangle((140, 680, 1780, 688), fill=(52, 46, 39, 180))
                    od.rectangle((140, 680, int(140 + 1640 * (frac / 0.58)), 688), fill=(212, 163, 89, 220))
                    od.text((140, 702), "APRIL 6, 1453", fill=(185, 176, 160, 190), font=f_tiny)
                    od.text((1655, 702), "MAY 29, 1453", fill=(212, 163, 89, 220), font=f_tiny)

                    if lt < 0.7:
                        prev = _crop_ken_burns(p_walls, zoom=1.18, fx=0.48, fy=0.50)
                        base = Image.blend(prev, base, lt / 0.7)
                else:
                    # Treatment 4: Architectural cutaway + camera-locked leader pins verified on grid_s02_walls_cutaway.jpg
                    p = (frac - 0.58) / 0.42
                    zoom_c = 1.02 + 0.12 * _ease_in_out(p)
                    fx_c, fy_c = 0.50, 0.52 - 0.03 * p
                    base = _crop_ken_burns(p_cut, zoom=zoom_c, fx=fx_c, fy=fy_c)
                    if p < 0.10:
                        prev_bg = Image.new("RGB", (W, H), (17, 16, 14))
                        base = Image.blend(prev_bg, base, p / 0.10)
                    # Canonical 1920x1080 coordinates verified directly against grid_s02_walls_cutaway.jpg:
                    #   moat water surface: (460, 870)
                    #   outer parapet wall: (665, 715)
                    #   inner bastion tower: (1595, 340)
                    pins = [
                        (0.06, (460, 870), (140, 420), "60-FT MOAT", "First water barrier"),
                        (0.24, (665, 715), (600, 260), "OUTER PARAPET", "Layered stone wall"),
                        (0.46, (1595, 340), (1100, 145), "40-FT INNER TOWERS", "Final defensive line"),
                    ]
                    for pf, (cpx, cpy), (lx, ly), ltitle, lsub in pins:
                        if p >= pf:
                            px, py = _project_point(cpx, cpy, p_cut.size, zoom_c, fx_c, fy_c)
                            pa = int(245 * _ease_out_cubic(min(1.0, (p - pf) / 0.16)))
                            od.line((px, py, lx + 150, ly + 74), fill=(212, 163, 89, pa), width=3)
                            od.ellipse((px - 11, py - 11, px + 11, py + 11), fill=(244, 118, 92, pa), outline=(255, 255, 255, pa), width=2)
                            od.rounded_rectangle((lx, ly, lx + 305, ly + 74), radius=8, fill=(14, 14, 18, int(pa * 0.90)), outline=(212, 163, 89, pa), width=2)
                            od.text((lx + 16, ly + 12), ltitle, fill=(248, 244, 236, pa), font=f_small)
                            od.text((lx + 16, ly + 40), lsub, fill=(212, 163, 89, pa), font=f_tiny)

            else:
                lt = t - s2_end
                dur = scene_durs[2]
                frac = lt / dur
                badge = manifest["scenes"][2]["evidence_badge"]
                # Treatment 5: Animated Strategic Relief Map with camera-locked WATER-CHANNEL splines verified on grid_s03_bosphorus_relief.jpg
                zoom_m = 1.02 + 0.14 * _ease_in_out(frac)
                fx_m = 0.50 + 0.02 * math.sin(frac * math.pi)
                fy_m = 0.50
                base = _crop_ken_burns(p_relief, zoom=zoom_m, fx=fx_m, fy=fy_m)
                if lt < 0.7:
                    prev_cut = _crop_ken_burns(p_cut, zoom=1.14, fx=0.50, fy=0.49)
                    base = Image.blend(prev_cut, base, lt / 0.7)

                pulse = 0.65 + 0.35 * math.sin(lt * 2.4)
                arc_a = int(225 * _ease_out_cubic(min(1.0, lt / 1.2)))
                if frac < 0.86:
                    # Exact water-channel centerlines in canonical 1920x1080 space:
                    gh_canon = [(820, 325), (845, 395), (905, 455), (975, 488), (1055, 535), (1120, 565), (1185, 535), (1245, 485)]
                    bo_canon = [(1660, 40), (1615, 130), (1565, 225), (1530, 310), (1460, 385), (1380, 435), (1300, 495), (1245, 575), (1225, 675), (1195, 795)]
                    ma_canon = [(590, 945), (720, 885), (860, 825), (1020, 820), (1180, 825), (1330, 875), (1440, 955)]
                    flank_canon = [(735, 785), (735, 695), (755, 605), (815, 515)]

                    proj = lambda pts: [_project_point(x, y, p_relief.size, zoom_m, fx_m, fy_m) for x, y in pts]
                    water_col = (102, 214, 240, int(arc_a * pulse))
                    _draw_animated_polyline(od, proj(gh_canon), min(1.0, lt / 3.5), water_col, width=5)
                    _draw_animated_polyline(od, proj(bo_canon), min(1.0, lt / 4.2), water_col, width=5)
                    _draw_animated_polyline(od, proj(ma_canon), min(1.0, lt / 4.0), water_col, width=5)

                    # Camera-locked channel labels
                    gx_l, gy_l = _project_point(920, 405, p_relief.size, zoom_m, fx_m, fy_m)
                    bx_l, by_l = _project_point(1390, 355, p_relief.size, zoom_m, fx_m, fy_m)
                    mx_l, my_l = _project_point(865, 868, p_relief.size, zoom_m, fx_m, fy_m)
                    od.text((gx_l, gy_l), "GOLDEN HORN", fill=(186, 236, 248, arc_a), font=f_small)
                    od.text((bx_l, by_l), "BOSPHORUS", fill=(214, 236, 244, arc_a), font=f_small)
                    od.text((mx_l, my_l), "SEA OF MARMARA", fill=(186, 236, 248, arc_a), font=f_small)

                    # Western flank highlight (activates in second half of scene 3)
                    if frac > 0.45:
                        wa = int(245 * _ease_out_cubic(min(1.0, (frac - 0.45) / 0.16)))
                        fp = proj(flank_canon)
                        _draw_animated_polyline(od, fp, min(1.0, (frac - 0.45) / 0.18), (244, 118, 92, wa), width=7)
                        # Leader box pointing to mid-wall
                        lx, ly = max(60, fp[1][0] - 430), max(160, fp[1][1] - 50)
                        od.line((fp[1][0], fp[1][1], lx + 370, ly + 52), fill=(244, 118, 92, wa), width=3)
                        od.rounded_rectangle((lx, ly, lx + 370, ly + 104), radius=10, fill=(14, 14, 18, int(wa * 0.90)), outline=(244, 118, 92, wa), width=2)
                        od.text((lx + 20, ly + 18), "EXPOSED LAND FLANK", fill=(244, 118, 92, wa), font=f_small)
                        od.text((lx + 20, ly + 54), "Theodosian Walls · 60ft Moat", fill=(244, 238, 226, wa), font=f_tiny)

                    # Compass rose (top right)
                    cx, cy = 1790, 128
                    od.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), fill=(12, 14, 18, 175), outline=(212, 163, 89, 180), width=2)
                    od.polygon([(cx, cy - 30), (cx - 8, cy), (cx + 8, cy)], fill=(212, 163, 89, 230))
                    od.polygon([(cx, cy + 30), (cx - 8, cy), (cx + 8, cy)], fill=(120, 112, 98, 200))
                    od.text((cx - 6, cy - 58), "N", fill=(242, 234, 214, 230), font=f_tiny)
                else:
                    # Treatment 6: Clean closing editorial summary card (avoids hard cut / black end)
                    oa = _ease_out_cubic(min(1.0, (frac - 0.86) / 0.08))
                    bg_dark = Image.new("RGB", (W, H), (14, 13, 12))
                    base = Image.blend(base, bg_dark, oa * 0.86)
                    ca = int(255 * oa)
                    od.text((610, 390), "CONSTANTINOPLE  ·  1453", fill=(212, 163, 89, ca), font=f_sub)
                    od.text((480, 450), "ONE LINE FELL. AN ERA SHIFTED.", fill=(248, 244, 236, ca), font=_load_serif(52, bold=True))
                    od.text((645, 535), "UniverseInMinute Studio × VintageDossier PRO  ·  V2 Beta", fill=(195, 188, 175, int(ca * 0.85)), font=f_tiny)

            # Composite vignette + evidence badge + synchronized caption
            frame_rgba = Image.alpha_composite(base.convert("RGBA"), vignette)
            _draw_evidence_badge(od, badge, f_badge)
            _draw_caption_bar(od, all_beats, t, f_cap)
            final_rgb = Image.alpha_composite(frame_rgba, overlay).convert("RGB")
            proc.stdin.write(final_rgb.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg encode failed with exit code {ret}")

    # 7. Record completed video in persistent Visual Memory Ledger
    used_sigs = [TreatmentSignature.from_dict(sc["treatment"]) for sc in manifest["scenes"]]
    ledger.record_completed_video(
        video_id=manifest["video_id"],
        niche=manifest["niche"],
        title=manifest["title"],
        treatments=used_sigs,
        asset_ids=asset_ids,
        audio_patterns=["warm_archival_drone", "ducked_narration_48k", "transition_boom_sfx"],
    )

    # 8. Automated Technical QA + 3x3 Contact Sheet
    qa_report = run_qa(
        mp4_path,
        manifest,
        expected_duration_sec=total_dur,
        contact_sheet_path=sheet_path,
        asset_integrity_errors=integrity_errors,
    )
    qa_path.write_text(json.dumps(qa_report, indent=2), encoding="utf-8")

    return {
        "mp4_path": str(mp4_path),
        "sheet_path": str(sheet_path),
        "manifest_path": str(manifest_path),
        "ledger_path": str(ledger_path),
        "qa_path": str(qa_path),
        "qa": qa_report,
        "visual_memory": manifest["visual_memory"],
        "asset_count": len(registry.manifest.acquired_assets),
        "asset_integrity_errors": integrity_errors,
    }


if __name__ == "__main__":
    result = run_beta_pipeline()
    print(json.dumps(result["qa"], indent=2))
