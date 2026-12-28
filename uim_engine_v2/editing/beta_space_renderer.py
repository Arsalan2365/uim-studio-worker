"""Second-Niche End-to-End Documentary Beta Sample: Universe & Space (Voyager).

Uses:
  - Real narration: user_uploaded_files/ttl=63d/tool_generated/voyager_space_vo.wav (24.27s)
  - Shared persistent VisualMemoryLedger from the completed History episode
  - Completely distinct deep-space orbital/telemetry visual sequence (zero History plate reuse)
  - Hardened AssetRegistry + EvidenceGuard (Stage 1.1.3)
  - Real mixed audio (narration + deep-space sub-drone + telemetry ping SFX)
  - FFmpeg H.264/AAC 1920x1080 24 FPS + automated QA + 3x3 contact sheet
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
from PIL import Image, ImageDraw, ImageFont

_THIS_DIR = Path(__file__).resolve()
_PKG_PARENT = _THIS_DIR.parents[2]
if str(_PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(_PKG_PARENT))

from uim_engine_v2.acquisition import AssetRecord, AssetRegistry
from uim_engine_v2.editing.beat_planner import plan_documentary
from uim_engine_v2.editing.beta_qa import run_qa
from uim_engine_v2.editing.beta_renderer import _draw_caption_bar, _load_font, _load_serif, _measure_wav_sec
from uim_engine_v2.visual_memory import TreatmentSignature, VisualMemoryLedger

W, H = 1920, 1080
FPS = 24
SR = 48000


def _draw_space_badge(draw: ImageDraw.ImageDraw, text: str, font_small: ImageFont.ImageFont) -> None:
    bbox = draw.textbbox((0, 0), text, font=font_small)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x0, y0 = 44, 34
    draw.rounded_rectangle(
        (x0, y0, x0 + tw + 42, y0 + th + 14),
        radius=6,
        fill=(7, 11, 22, 205),
        outline=(86, 180, 233, 190),
        width=1,
    )
    draw.ellipse((x0 + 10, y0 + 10, x0 + 19, y0 + 19), fill=(86, 180, 233, 255))
    draw.text((x0 + 26, y0 + 6), text, fill=(235, 245, 252, 245), font=font_small)


def _generate_starfield_bg(path: Path) -> bytes:
    """Create a deterministic procedural deep-space plate registered through AssetRegistry."""
    rng = np.random.default_rng(1977)
    arr = np.zeros((H, W, 3), dtype=np.float32)
    y = np.linspace(0.0, 1.0, H)[:, None]
    x = np.linspace(0.0, 1.0, W)[None, :]
    # Subtle deep nebula gradient
    arr[:, :, 0] = 6 + 18 * np.exp(-((x - 0.65) ** 2 / 0.18 + (y - 0.42) ** 2 / 0.22))
    arr[:, :, 1] = 10 + 36 * np.exp(-((x - 0.55) ** 2 / 0.20 + (y - 0.48) ** 2 / 0.24))
    arr[:, :, 2] = 22 + 64 * np.exp(-((x - 0.50) ** 2 / 0.25 + (y - 0.45) ** 2 / 0.28))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    d = ImageDraw.Draw(img)
    for _ in range(900):
        sx = int(rng.integers(0, W))
        sy = int(rng.integers(0, H))
        br = int(rng.integers(110, 255))
        r = 1 if rng.random() < 0.88 else 2
        col = (br, min(255, br + 8), min(255, br + 20))
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=col)
    img.save(path, "PNG")
    return path.read_bytes()


def _build_space_audio(vo_wav: Path, out_wav: Path, work_dir: Path) -> float:
    norm = work_dir / "voyager_48k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(vo_wav), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(norm)],
        check=True,
    )
    with wave.open(str(norm), "rb") as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    narr = raw.reshape(-1, 2)
    dur = narr.shape[0] / SR
    t = np.linspace(0.0, dur, narr.shape[0], endpoint=False, dtype=np.float32)

    # Distinct deep-space sub-drone + telemetry pings (not History archival drone)
    sub = 0.032 * np.sin(2 * np.pi * 43.65 * t) + 0.016 * np.sin(2 * np.pi * 65.41 * t + 0.3)
    shimmer = 0.55 + 0.45 * np.sin(2 * np.pi * 0.14 * t)
    bed = np.stack([sub * shimmer, sub * (0.55 + 0.45 * np.sin(2 * np.pi * 0.14 * t + 0.9))], axis=1)

    pings = np.zeros_like(narr)
    for pt in (0.4, dur * 0.42, dur * 0.78):
        s0 = int(pt * SR)
        s1 = min(narr.shape[0], s0 + int(0.45 * SR))
        if s1 > s0:
            lt = np.linspace(0.0, (s1 - s0) / SR, s1 - s0, dtype=np.float32)
            env = np.exp(-lt * 7.5)
            tone = 0.055 * env * np.sin(2 * np.pi * 1046.5 * lt)
            pings[s0:s1, 0] += tone
            pings[s0:s1, 1] += tone

    mixed = narr * 0.95 + bed + pings
    peak = float(np.max(np.abs(mixed)))
    if peak > 0.89:
        mixed *= 0.89 / peak
    pcm = np.clip(mixed * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return dur


def run_space_beta() -> dict[str, Any]:
    repo_root = Path("/working_dir/c_2d0580df2d6397be")
    beta_root = repo_root / "artifacts" / "file_generation" / "ttl=63d" / "intermediate" / "uim_v2_beta"
    shared_ledger_path = beta_root / "run_constantinople_beta" / "visual_memory_ledger.json"
    work_dir = beta_root / "run_space_beta"
    work_dir.mkdir(parents=True, exist_ok=True)
    storage_dir = work_dir / "asset_storage"
    out_dir = repo_root / "artifacts" / "file_generation" / "ttl=63d" / "output"
    mp4_path = out_dir / "uim_v2_beta_space_1080p.mp4"
    sheet_path = out_dir / "uim_v2_beta_space_contact_sheet_3x3.jpg"
    manifest_path = work_dir / "space_scene_manifest.json"
    qa_path = work_dir / "space_qa_report.json"

    # 1. Register procedural starfield plate via hardened AssetRegistry + EvidenceGuard
    bg_path = work_dir / "procedural_deep_space.png"
    bg_bytes = _generate_starfield_bg(bg_path)
    registry = AssetRegistry("uim_v2_beta_space_ep02", storage_dir)
    aid = "space_starfield_proc_01"
    if aid not in registry._id_index:
        registry.register_bytes(
            AssetRecord(
                asset_id=aid,
                source_provider="uim_procedural_renderer",
                source_url="https://github.com/Arsalan2365/uim-studio-worker/tree/v2/dev",
                source_page_url="https://github.com/Arsalan2365/uim-studio-worker/tree/v2/dev",
                retrieved_at_utc="2026-12-28T10:30:00Z",
                asset_type="ai_reconstruction",
                authenticity_class="ai_reconstruction",
                license_status="proprietary_generated",
                license_evidence="Procedurally generated deep-space starfield plate for Universe & Space beta sample.",
                attribution_text="UniverseInMinute Studio (Procedural Space Visualization)",
                source_verification_status="unverified",
                mime_type="image/png",
                disclosure_required=True,
                disclosure_label="PROCEDURAL SPACE VISUALIZATION — ILLUSTRATIVE DIAGRAM",
            ),
            bg_bytes,
        )
    registry.save_manifest()
    integrity_errors = registry.verify_integrity()

    # 2. Measure real Voyager narration WAV
    vo_wav = repo_root / "user_uploaded_files" / "ttl=63d" / "tool_generated" / "voyager_space_vo.wav"
    total_dur = _measure_wav_sec(vo_wav)
    d1 = round(total_dur * 0.48, 3)
    d2 = round(total_dur - d1, 3)

    scenes_input = [
        {
            "scene_id": "sp01_orbit",
            "duration_sec": d1,
            "archetype": "scientific_diagram",
            "badge": "PROCEDURAL SPACE VISUALIZATION  ·  VOYAGER TRAJECTORY",
            "text": (
                "Launched beyond the pull of Earth, Voyager crossed the outer giant planets "
                "using precision gravity assists to accelerate toward interstellar space."
            ),
        },
        {
            "scene_id": "sp02_signal",
            "duration_sec": d2,
            "archetype": "geographic_theater",  # Intentional archetype reuse vs History map to test treatment rotation!
            "badge": "ILLUSTRATIVE TELEMETRY DIAGRAM  ·  DEEP SPACE NETWORK",
            "text": (
                "Even traveling at the speed of light, radio signals across this vast map of space "
                "take nearly a full day to cross the border back home."
            ),
        },
    ]

    # 3. Load SHARED persistent Visual Memory Ledger (already holds History ep01!)
    ledger = VisualMemoryLedger(shared_ledger_path, history_window=15)
    manifest = plan_documentary(
        video_id="uim_v2_beta_space_ep02",
        title="Voyager Beyond the Planets — V2 Beta Space Sample",
        niche_id="universe_space",
        scenes_input=scenes_input,
        ledger=ledger,
        asset_ids=[aid],
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # 4. Audio mix
    mixed_wav = work_dir / "space_mixed_48k.wav"
    audio_dur = _build_space_audio(vo_wav, mixed_wav, work_dir)
    total_frames = int(round(audio_dur * FPS))

    with Image.open(bg_path) as im:
        bg_img = im.convert("RGB")

    f_badge = _load_font(19, bold=True)
    f_cap = _load_font(31, bold=False)
    f_title = _load_serif(64, bold=True)
    f_sub = _load_font(24, bold=True)
    f_small = _load_font(19, bold=True)
    f_tiny = _load_font(16, bold=False)
    all_beats = [b for sc in manifest["scenes"] for b in sc["beats"]]

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_wav),
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for fi in range(total_frames):
            t = fi / FPS
            frac_all = t / max(0.001, audio_dur)
            # Slow parallax shift across starfield
            dx = int(round(40 * math.sin(frac_all * math.pi)))
            dy = int(round(18 * math.cos(frac_all * math.pi)))
            base = bg_img.transform((W, H), Image.Transform.AFFINE, (1.06, 0, -50 + dx, 0, 1.06, -30 + dy))
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)

            if t < d1:
                lt = t
                p = lt / max(0.001, d1)
                badge = manifest["scenes"][0]["evidence_badge"]
                # Heliocentric orbital diagram (completely distinct from History sample)
                cx, cy = 960, 520
                od.text((92, 130), "OUTER SOLAR SYSTEM  ·  ILLUSTRATIVE ORBIT", fill=(86, 180, 233, 240), font=f_sub)
                od.text((92, 170), "VOYAGER TRAJECTORY", fill=(242, 246, 250, 255), font=f_title)
                for idx, (rx, ry, lbl, col) in enumerate([
                    (170, 95, "JUPITER", (230, 162, 60, 180)),
                    (280, 155, "SATURN", (218, 198, 140, 170)),
                    (400, 220, "URANUS", (102, 210, 228, 160)),
                    (520, 285, "NEPTUNE", (86, 146, 233, 160)),
                ]):
                    od.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(72, 118, 162, 115), width=2)
                    ang = -0.7 + idx * 0.9 + p * (1.2 - idx * 0.2)
                    px = int(cx + rx * math.cos(ang))
                    py = int(cy + ry * math.sin(ang))
                    od.ellipse((px - 10, py - 10, px + 10, py + 10), fill=col)
                    lx_off = -34 if lbl == "JUPITER" else 14
                    ly_off = 16 if lbl == "JUPITER" else -10
                    od.text((px + lx_off, py + ly_off), lbl, fill=(210, 228, 242, 215), font=f_tiny)
                # Glowing Sun
                od.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=(255, 206, 92, 245))
                # Animated Voyager escape vector
                pts = [(cx + 65, cy - 55), (cx + 195, cy - 105), (cx + 335, cy - 140), (cx + 505, cy - 165), (cx + 685, cy - 198)]
                prog_pts = int(max(2, min(len(pts), 2 + p * (len(pts) - 1))))
                for i in range(prog_pts - 1):
                    od.line((pts[i], pts[i + 1]), fill=(86, 180, 233, 240), width=5)
                vx, vy = pts[prog_pts - 1]
                r_pulse = 12 + int(6 * math.sin(lt * 6.0))
                od.ellipse((vx - r_pulse, vy - r_pulse, vx + r_pulse, vy + r_pulse), outline=(86, 180, 233, 210), width=2)
                od.ellipse((vx - 6, vy - 6, vx + 6, vy + 6), fill=(255, 255, 255, 255))
            else:
                lt = t - d1
                p = lt / max(0.001, d2)
                badge = manifest["scenes"][1]["evidence_badge"]
                # Signal light-time telemetry graphic (distinct treatment from History map!)
                od.text((92, 130), "DEEP SPACE NETWORK  ·  SIGNAL PROPAGATION", fill=(230, 162, 60, 240), font=f_sub)
                od.text((92, 170), "ONE-WAY LIGHT TIME", fill=(242, 246, 250, 255), font=f_title)
                y_line = 500
                x_earth, x_probe = 280, 1640
                od.ellipse((x_earth - 38, y_line - 38, x_earth + 38, y_line + 38), fill=(52, 136, 218, 255), outline=(140, 210, 255, 220), width=3)
                od.text((x_earth - 36, y_line + 52), "EARTH", fill=(230, 240, 248, 240), font=f_small)
                od.rectangle((x_probe - 22, y_line - 12, x_probe + 22, y_line + 12), fill=(215, 222, 232, 245))
                od.ellipse((x_probe - 32, y_line - 42, x_probe + 32, y_line - 2), outline=(86, 180, 233, 220), width=3)
                od.text((x_probe - 55, y_line + 52), "SPACECRAFT", fill=(230, 240, 248, 240), font=f_small)
                od.line((x_earth + 50, y_line, x_probe - 50, y_line), fill=(72, 108, 138, 170), width=3)
                # Animated radio pulse packet
                pulse_x = int(x_probe - 50 - (x_probe - x_earth - 100) * ((p * 1.4) % 1.0))
                for k in range(3):
                    rr = 22 + k * 18
                    od.ellipse((pulse_x - rr, y_line - rr, pulse_x + rr, y_line + rr), outline=(86, 180, 233, 200 - k * 55), width=3)
                hrs = round(22.8 * min(1.0, p * 1.15), 1)
                od.rounded_rectangle((740, 620, 1180, 740), radius=12, fill=(9, 16, 30, 225), outline=(86, 180, 233, 210), width=2)
                od.text((785, 642), f"{hrs:4.1f} HOURS", fill=(86, 180, 233, 255), font=_load_serif(46, bold=True))
                od.text((785, 698), "ONE-WAY SIGNAL DELAY (ILLUSTRATIVE)", fill=(195, 215, 230, 210), font=f_tiny)

            _draw_space_badge(od, badge, f_badge)
            _draw_caption_bar(od, all_beats, t, f_cap)
            final_rgb = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
            proc.stdin.write(final_rgb.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg space encode failed with exit code {ret}")

    used_sigs = [TreatmentSignature.from_dict(sc["treatment"]) for sc in manifest["scenes"]]
    ledger.record_completed_video(
        video_id=manifest["video_id"],
        niche=manifest["niche"],
        title=manifest["title"],
        treatments=used_sigs,
        asset_ids=[aid],
        audio_patterns=["deep_sub_space_drone", "telemetry_ping_sfx"],
    )

    qa_report = run_qa(
        mp4_path,
        manifest,
        expected_duration_sec=audio_dur,
        contact_sheet_path=sheet_path,
        asset_integrity_errors=integrity_errors,
    )
    qa_path.write_text(json.dumps(qa_report, indent=2), encoding="utf-8")

    return {
        "mp4_path": str(mp4_path),
        "sheet_path": str(sheet_path),
        "qa": qa_report,
        "visual_memory": manifest["visual_memory"],
        "scenes": [
            {"scene_id": s["scene_id"], "archetype": s["archetype"], "treatment": s["treatment"]}
            for s in manifest["scenes"]
        ],
    }


if __name__ == "__main__":
    res = run_space_beta()
    print(json.dumps({"qa": res["qa"], "visual_memory": res["visual_memory"], "scenes": res["scenes"]}, indent=2))
