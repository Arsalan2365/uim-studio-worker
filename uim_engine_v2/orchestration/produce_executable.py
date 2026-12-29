"""Phase 3.15 — Executable Documentary Production Assembler (CPU-only, Zero Paid APIs).

Turns a Phase 3.14 `uim.executable_scene_plan.v1` plan into a real rendered
1080p24 MP4 with:
  - Asset fulfillment & SHA-256 provenance manifest (`asset_fulfillment.py`)
  - Renderer dispatch via `render_chapter_worker.dispatch_executable_shot_frame`
  - Procedural ambient audio bed (zero Gemini TTS quota consumed)
  - Timed SRT subtitles synced to exact shot durations
  - Contact sheet PNG + comprehensive QA JSON (render time, FPS, peak RSS, streams, provenance)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import resource
import struct
import subprocess
import sys
import time
from typing import Any
import wave

import numpy as np
from PIL import Image, ImageDraw

from ..acquisition.asset_fulfillment import fulfill_plan_assets, sha256_file
from ..planning.scene_planner import build_executable_scene_plan
from ..planning.topic_engine import get_category_profile
from .render_chapter_worker import _probe_stream_durations, dispatch_executable_shot_frame


def _fmt_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000.0)))
    h = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    m = rem // 60_000
    rem %= 60_000
    s = rem // 1000
    ms = rem % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _write_ambient_bed_wav(out_wav: Path, duration_sec: float, sample_rate: int = 48000, freq_hz: float = 110.0) -> None:
    """Generate a subtle stereo documentary ambient bed WAV (zero TTS/API calls)."""
    n_samples = max(1, int(round(duration_sec * sample_rate)))
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    fade_n = min(n_samples // 4, int(0.4 * sample_rate))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        chunk = 4096
        for start in range(0, n_samples, chunk):
            end = min(n_samples, start + chunk)
            idx = np.arange(start, end, dtype=np.float32)
            t = idx / float(sample_rate)
            # Subtle harmonic drone with gentle movement
            sig = (
                0.045 * np.sin(2.0 * math.pi * freq_hz * t)
                + 0.022 * np.sin(2.0 * math.pi * (freq_hz * 1.5) * t + 0.3)
                + 0.012 * np.sin(2.0 * math.pi * (freq_hz * 2.0) * t)
            )
            env = np.ones_like(sig)
            if start < fade_n:
                env = np.where(idx < fade_n, idx / max(1.0, float(fade_n)), env)
            tail_start = n_samples - fade_n
            if end > tail_start:
                env = np.where(idx >= tail_start, (n_samples - idx) / max(1.0, float(fade_n)), env)
            left = np.clip(sig * env, -0.95, 0.95)
            right = np.clip(sig * env * (0.96 + 0.04 * np.sin(0.25 * t)), -0.95, 0.95)
            interleaved = np.empty(left.size * 2, dtype=np.int16)
            interleaved[0::2] = (left * 32767.0).astype(np.int16)
            interleaved[1::2] = (right * 32767.0).astype(np.int16)
            wf.writeframes(interleaved.tobytes())


def _select_shots_for_render(
    plan: dict[str, Any],
    *,
    max_shots: int | None = None,
    shot_duration_cap_sec: float | None = None,
    ensure_technique_diversity: bool = True,
) -> list[dict[str, Any]]:
    all_shots: list[dict[str, Any]] = []
    for ch in plan.get("chapters") or []:
        for sh in ch.get("shots") or []:
            all_shots.append(sh)

    if max_shots is None or len(all_shots) <= max_shots:
        selected = [dict(s) for s in all_shots]
    elif ensure_technique_diversity:
        # Pick one shot per distinct visual technique first (in plan order), then fill remaining
        picked_ids: set[str] = set()
        picked: list[dict[str, Any]] = []
        seen_tech: set[str] = set()
        for s in all_shots:
            t = str(s.get("visual_technique") or "")
            if t not in seen_tech and len(picked) < max_shots:
                seen_tech.add(t)
                picked.append(dict(s))
                picked_ids.add(str(s["shot_id"]))
        for s in all_shots:
            if len(picked) >= max_shots:
                break
            if str(s["shot_id"]) not in picked_ids:
                picked.append(dict(s))
                picked_ids.add(str(s["shot_id"]))
        # Preserve original scene order
        order = {str(s["shot_id"]): i for i, s in enumerate(all_shots)}
        selected = sorted(picked, key=lambda s: order[str(s["shot_id"])])
    else:
        selected = [dict(s) for s in all_shots[:max_shots]]

    if shot_duration_cap_sec is not None:
        for s in selected:
            s["duration_sec"] = min(float(s.get("duration_sec") or 2.0), float(shot_duration_cap_sec))
    return selected


def produce_executable_video(
    plan: dict[str, Any],
    *,
    out_dir: Path,
    local_bundle_dirs: list[Path] | None = None,
    allow_network: bool = False,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    max_shots: int | None = None,
    shot_duration_cap_sec: float | None = None,
) -> dict[str, Any]:
    """Render a real MP4 from a Phase 3.14 executable scene plan with full QA."""
    t0 = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    episode_id = str(plan.get("episode_id") or "documentary")

    # 1. Select shots preserving order & timing BEFORE asset deduplication
    shots = _select_shots_for_render(
        plan,
        max_shots=max_shots,
        shot_duration_cap_sec=shot_duration_cap_sec,
        ensure_technique_diversity=True,
    )
    if not shots:
        raise ValueError("Plan contains zero shots to render.")

    # 2. Asset fulfillment & SHA-256 deduplication scoped to the actual selected shot subset
    scoped_plan = {
        "episode_id": episode_id,
        "topic": plan.get("topic"),
        "category": plan.get("category"),
        "chapters": [{"chapter_id": "selected", "shots": shots}],
    }
    fulfillment = fulfill_plan_assets(
        scoped_plan,
        local_bundle_dirs=local_bundle_dirs,
        allow_network=allow_network,
    )
    (out_dir / f"{episode_id}_provenance.json").write_text(
        json.dumps(fulfillment, indent=2) + "\n", encoding="utf-8"
    )

    total_planned_sec = sum(max(0.5, float(s.get("duration_sec") or 2.0)) for s in shots)

    # 3. Synthesize offline ambient audio bed (zero Gemini TTS quota)
    wav_path = out_dir / f"{episode_id}_ambient.wav"
    base_freq = 98.0 if "space" in str(plan.get("category") or "").lower() else 110.0
    _write_ambient_bed_wav(wav_path, duration_sec=total_planned_sec, freq_hz=base_freq)

    # 4. Generate synchronized SRT subtitles
    srt_path = out_dir / f"{episode_id}.srt"
    srt_lines: list[str] = []
    cur_t = 0.0
    for idx, sh in enumerate(shots, start=1):
        dur = max(0.5, float(sh.get("duration_sec") or 2.0))
        srt_lines.append(str(idx))
        srt_lines.append(f"{_fmt_srt_time(cur_t)} --> {_fmt_srt_time(cur_t + dur)}")
        srt_lines.append(str(sh.get("description") or sh.get("narrative_purpose") or "").strip())
        srt_lines.append("")
        cur_t += dur
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    # 5. Load color system & FFmpeg encoder
    profile = get_category_profile(str(plan.get("category") or "history"))
    color_system = profile.color_system
    out_mp4 = out_dir / f"{episode_id}.mp4"

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
        "-i", str(wav_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    loaded_plates: dict[str, Image.Image] = {}
    keyframes: list[tuple[str, Image.Image]] = []
    dispatch_log: list[dict[str, Any]] = []
    total_frames = 0
    black_frames = 0
    motion_deltas: list[float] = []

    for si, sh in enumerate(shots):
        sid = str(sh["shot_id"])
        dur = max(0.5, float(sh.get("duration_sec") or 2.0))
        n_frames = max(2, int(round(dur * fps)))

        f_entry = (fulfillment.get("shots") or {}).get(sid) or {}
        local_p = f_entry.get("local_path")
        prim_img = None
        if local_p:
            if local_p not in loaded_plates and Path(local_p).exists():
                loaded_plates[local_p] = Image.open(local_p).convert("RGB")
            prim_img = loaded_plates.get(local_p)

        prev_arr: np.ndarray | None = None
        backend_used = ""
        dispatch_note = ""
        shot_deltas: list[float] = []
        for fi in range(n_frames):
            prog = fi / max(1, n_frames - 1)
            frame_img, backend_used, dispatch_note = dispatch_executable_shot_frame(
                shot=sh,
                color_system=color_system,
                progress=prog,
                width=width,
                height=height,
                primary_plate=prim_img,
                seed=17 + si * 7,
            )
            arr = np.asarray(frame_img, dtype=np.uint8)
            if float(arr.mean()) < 4.0:
                black_frames += 1
            if prev_arr is not None:
                d = float(np.abs(arr.astype(np.int16) - prev_arr.astype(np.int16)).mean())
                shot_deltas.append(d)
                motion_deltas.append(d)
            prev_arr = arr
            if fi == n_frames // 2:
                keyframes.append((f"{sid} ({backend_used})", frame_img.copy()))
            proc.stdin.write(arr.tobytes())
            total_frames += 1

        dispatch_log.append({
            "shot_id": sid,
            "visual_technique": sh.get("visual_technique"),
            "backend_used": backend_used,
            "dispatch_note": dispatch_note,
            "duration_sec": round(dur, 3),
            "frames": n_frames,
            "mean_frame_delta": round(sum(shot_deltas) / max(1, len(shot_deltas)), 3),
            "asset_status": f_entry.get("status"),
            "source_type": f_entry.get("source_type"),
            "sha256_verified": bool(f_entry.get("sha256_verified")),
        })

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed with exit code {rc}")

    # 6. Contact sheet PNG (2-column grid of shot midpoints)
    cs_path = out_dir / f"{episode_id}_contact_sheet.png"
    tw, th = 640, 360
    cols = 2
    rows = max(1, math.ceil(len(keyframes) / cols))
    sheet = Image.new("RGB", (cols * tw, rows * th), (14, 16, 20))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, kimg) in enumerate(keyframes):
        r, c = divmod(idx, cols)
        tile = kimg.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(tile, (c * tw, r * th))
        draw.rectangle([c * tw + 8, r * th + 8, c * tw + 420, r * th + 34], fill=(0, 0, 0))
        draw.text((c * tw + 14, r * th + 15), label[:52], fill=(245, 245, 245))
    sheet.save(cs_path)

    elapsed = time.perf_counter() - t0
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    streams = _probe_stream_durations(out_mp4)
    vid_dur = float(streams.get("video_dur") or 0.0)
    aud_dur = float(streams.get("audio_dur") or 0.0)
    av_drift = abs(vid_dur - aud_dur)
    mp4_bytes = out_mp4.stat().st_size

    qa = {
        "schema": "uim.phase315_production_qa.v1",
        "episode_id": episode_id,
        "status": "PASS" if (
            streams.get("has_video")
            and streams.get("has_audio")
            and streams.get("width") == width
            and streams.get("height") == height
            and black_frames == 0
            and av_drift < 0.25
        ) else "FAIL",
        "mp4_path": str(out_mp4),
        "mp4_bytes": mp4_bytes,
        "mp4_sha256": sha256_file(out_mp4),
        "srt_path": str(srt_path),
        "wav_path": str(wav_path),
        "contact_sheet_path": str(cs_path),
        "provenance_manifest_path": str(out_dir / f"{episode_id}_provenance.json"),
        "width": streams.get("width"),
        "height": streams.get("height"),
        "fps": streams.get("fps"),
        "frames_written": total_frames,
        "black_frames": black_frames,
        "mean_frame_delta": round(sum(motion_deltas) / max(1, len(motion_deltas)), 3),
        "render_time_sec": round(elapsed, 2),
        "render_fps": round(total_frames / max(0.01, elapsed), 2),
        "peak_rss_mb": round(peak_rss_mb, 1),
        "av_drift_sec": round(av_drift, 3),
        "streams": streams,
        "fulfillment_summary": fulfillment.get("summary"),
        "dispatch_log": dispatch_log,
        "gemini_tts_calls_made": 0,
        "audio_note": "Procedural offline ambient bed WAV (zero Gemini TTS quota consumed).",
    }
    (out_dir / f"{episode_id}_qa.json").write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
    return qa


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 3.15 executable documentary production renderer (CPU-only).")
    ap.add_argument("--episode", type=Path, required=True, help="Episode JSON or Phase 3.14 executable plan JSON.")
    ap.add_argument("--bundle-dir", type=Path, action="append", default=[], help="Verified local asset bundle dir.")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--max-shots", type=int, default=None)
    ap.add_argument("--shot-duration-cap", type=float, default=None)
    ap.add_argument("--allow-network", action="store_true")
    args = ap.parse_args(argv)

    raw = json.loads(args.episode.read_text(encoding="utf-8"))
    plan = raw if raw.get("schema") == "uim.executable_scene_plan.v1" else build_executable_scene_plan(raw, run_preflight=True)
    qa = produce_executable_video(
        plan,
        out_dir=args.out_dir,
        local_bundle_dirs=args.bundle_dir,
        allow_network=args.allow_network,
        width=args.width,
        height=args.height,
        fps=args.fps,
        max_shots=args.max_shots,
        shot_duration_cap_sec=args.shot_duration_cap,
    )
    print(json.dumps(qa, indent=2))
    return 0 if qa["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
