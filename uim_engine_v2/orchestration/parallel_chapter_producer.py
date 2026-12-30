"""Phase 3.16 — Distributed Chapter-Level Documentary Production & Assembly.

Splits a Phase 3.14 `uim.executable_scene_plan.v1` plan into independent
chapter jobs suitable for GitHub Actions matrix CPU workers, with:
  - Real narration WAV locking (never substitutes ambient audio unless opted in)
  - Checkpoint/resume tracking with SHA-256 artifact integrity verification
  - Bounded retry and failure recovery per chapter
  - Deterministic concatenation into one final 1080p24 H.264/AAC MP4
  - Merged episode-wide SRT subtitles, loudness probe, and full QA report
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import resource
import subprocess
import time
from typing import Any
import wave

import numpy as np
from PIL import Image, ImageDraw

from ..acquisition.asset_fulfillment import fulfill_plan_assets, sha256_file
from ..planning.scene_planner import build_executable_scene_plan
from ..planning.topic_engine import get_category_profile
from .produce_executable import _fmt_srt_time
from .render_chapter_worker import _probe_stream_durations, dispatch_executable_shot_frame


def _wav_duration_sec(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(max(1, wf.getframerate()))


def _probe_loudness(mp4_path: Path) -> dict[str, Any]:
    """Measure mean/max volume via FFmpeg volumedetect (CPU-only, fast)."""
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=False,
        )
        out = res.stderr
        mean_db = None
        max_db = None
        for line in out.splitlines():
            if "mean_volume:" in line:
                mean_db = float(line.split("mean_volume:")[1].split("dB")[0].strip())
            elif "max_volume:" in line:
                max_db = float(line.split("max_volume:")[1].split("dB")[0].strip())
        return {"mean_volume_db": mean_db, "max_volume_db": max_db}
    except Exception as exc:
        return {"error": str(exc)}


def _find_chapter_wav(audio_dir: Path, chapter_id: str, chapter_index: int) -> Path | None:
    short_id = f"c{chapter_index + 1:02d}"
    candidates = [
        audio_dir / f"{chapter_id}.wav",
        audio_dir / f"{short_id}.wav",
        audio_dir / f"uim_p310_{short_id}_charon.wav",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def _scale_shots_to_duration(shots: list[dict[str, Any]], target_sec: float) -> list[dict[str, Any]]:
    """Scale shot durations proportionally to lock cleanly to the real chapter WAV length."""
    scaled = [dict(s) for s in shots]
    total_raw = sum(max(0.5, float(s.get("duration_sec") or 2.0)) for s in scaled)
    if total_raw <= 0.0:
        return scaled
    ratio = target_sec / total_raw
    running = 0.0
    for i, s in enumerate(scaled):
        if i == len(scaled) - 1:
            s["duration_sec"] = max(0.5, round(target_sec - running, 3))
        else:
            d = max(0.5, round(float(s.get("duration_sec") or 2.0) * ratio, 3))
            s["duration_sec"] = d
            running += d
    return scaled



def available_ram_mb() -> float:
    """Read MemAvailable from /proc/meminfo (Linux); fallback conservatively."""
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                return float(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 2048.0


def detect_optimal_workers(
    requested: int = 0,
    *,
    per_worker_ram_mb: float = 650.0,
    ffmpeg_reserve_mb: float = 512.0,
) -> int:
    """Adapt worker count to actual CPU cores and available RAM without OOM risk."""
    cpus = max(1, os.cpu_count() or 1)
    avail = max(0.0, available_ram_mb() - ffmpeg_reserve_mb)
    mem_cap = max(1, int(avail // max(256.0, per_worker_ram_mb)))
    safe_max = max(1, min(cpus, mem_cap))
    if requested and requested > 0:
        return max(1, min(requested, safe_max))
    return safe_max


def _render_frame_worker(args: tuple[Any, ...]) -> tuple[int, bytes, str, str, float, Image.Image | None]:
    """Top-level picklable worker rendering one deterministic shot frame."""
    fi, prog, shot, color_system, width, height, plate_path, seed, capture_keyframe, geo_cache_dir, allow_geo_network, internal_3d_scale = args
    prim_img = None
    if plate_path and Path(plate_path).exists():
        prim_img = Image.open(plate_path).convert("RGB")
    img, backend_used, dispatch_note = dispatch_executable_shot_frame(
        shot=shot,
        color_system=color_system,
        progress=prog,
        width=width,
        height=height,
        primary_plate=prim_img,
        seed=seed,
        geo_cache_dir=Path(geo_cache_dir) if geo_cache_dir else None,
        allow_geo_network=bool(allow_geo_network),
        internal_3d_scale=float(internal_3d_scale),
    )
    arr = np.asarray(img, dtype=np.uint8)
    kf = img.copy() if capture_keyframe else None
    return fi, arr.tobytes(), backend_used, dispatch_note, float(arr.mean()), kf


def render_chapter_job(
    *,
    plan: dict[str, Any],
    chapter_id: str,
    chapter_index: int,
    audio_wav: Path,
    bundle_dirs: list[Path],
    out_dir: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    max_retries: int = 2,
    workers: int = 0,
    incoming_tail_frame_path: Path | None = None,
    geo_cache_dir: Path | None = None,
    allow_geo_network: bool = True,
    internal_3d_scale: float = 1.0,
    enable_transitions: bool = True,
) -> dict[str, Any]:
    """Render one independent chapter locked to its real narration WAV with checkpointing."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = out_dir / f"{chapter_id}_checkpoint.json"
    out_mp4 = out_dir / f"{chapter_id}.mp4"
    part_mp4 = out_dir / f"{chapter_id}.part.mp4"

    if not audio_wav.exists():
        raise FileNotFoundError(f"Missing real narration WAV for {chapter_id}: {audio_wav}")
    wav_sha = sha256_file(audio_wav)
    wav_dur = _wav_duration_sec(audio_wav)

    # Checkpoint hit: skip re-render when completed artifact passes SHA-256 verification
    if ckpt_path.exists() and out_mp4.exists():
        ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
        if (
            ckpt.get("status") == "PASS"
            and ckpt.get("audio_sha256") == wav_sha
            and ckpt.get("mp4_sha256") == sha256_file(out_mp4)
        ):
            ckpt["cache_hit"] = True
            return ckpt

    chapter = next((c for c in plan["chapters"] if c["chapter_id"] == chapter_id), None)
    if chapter is None:
        raise ValueError(f"Chapter '{chapter_id}' not found in plan.")

    raw_shots = list(chapter.get("shots") or [])
    if not raw_shots:
        raise ValueError(f"Chapter '{chapter_id}' has zero shots.")
    shots = _scale_shots_to_duration(raw_shots, wav_dur)

    # Asset fulfillment deduplicated strictly over THIS chapter's actual shots
    scoped_plan = {
        "episode_id": plan.get("episode_id"),
        "topic": plan.get("topic"),
        "category": plan.get("category"),
        "chapters": [{"chapter_id": chapter_id, "shots": shots}],
    }
    fulfillment = fulfill_plan_assets(scoped_plan, local_bundle_dirs=bundle_dirs, allow_network=False)
    (out_dir / f"{chapter_id}_provenance.json").write_text(json.dumps(fulfillment, indent=2) + "\n", encoding="utf-8")

    # Timed SRT for this chapter
    srt_path = out_dir / f"{chapter_id}.srt"
    srt_lines: list[str] = []
    cur_t = 0.0
    for idx, sh in enumerate(shots, start=1):
        d = max(0.5, float(sh.get("duration_sec") or 2.0))
        srt_lines.extend([str(idx), f"{_fmt_srt_time(cur_t)} --> {_fmt_srt_time(cur_t + d)}", str(sh.get("description") or "").strip(), ""])
        cur_t += d
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    eff_workers = detect_optimal_workers(workers)
    profile = get_category_profile(str(plan.get("category") or "history"))
    color_system = profile.color_system
    last_err: Exception | None = None

    for attempt in range(1, max_retries + 2):
        t0 = time.perf_counter()
        try:
            if part_mp4.exists():
                part_mp4.unlink()
            ffmpeg_cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-s", f"{width}x{height}", "-pix_fmt", "rgb24", "-r", str(fps),
                "-i", "-",
                "-i", str(audio_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-shortest", "-movflags", "+faststart",
                str(part_mp4),
            ]
            proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
            assert proc.stdin is not None

            from ..cinematic.transition_director import render_transition_frame

            loaded_plates: dict[str, Image.Image] = {}
            keyframes: list[tuple[str, Image.Image]] = []
            dispatch_log: list[dict[str, Any]] = []
            total_frames = 0
            black_frames = 0
            deltas: list[float] = []
            prev_shot_tail_img: Image.Image | None = None
            if incoming_tail_frame_path and Path(incoming_tail_frame_path).exists():
                prev_shot_tail_img = Image.open(incoming_tail_frame_path).convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            last_rendered_img: Image.Image | None = None
            transitions_rendered: list[dict[str, Any]] = []

            target_total_frames = max(2, int(round(wav_dur * fps)))
            frames_budget_left = target_total_frames

            pool = ProcessPoolExecutor(max_workers=eff_workers) if eff_workers > 1 else None
            try:
                for si, sh in enumerate(shots):
                    sid = str(sh["shot_id"])
                    dur = max(0.5, float(sh.get("duration_sec") or 2.0))
                    if si == len(shots) - 1:
                        n_frames = max(2, frames_budget_left)
                    else:
                        n_frames = max(2, min(frames_budget_left - 2 * (len(shots) - 1 - si), int(round(dur * fps))))
                    frames_budget_left -= n_frames

                    f_entry = (fulfillment.get("shots") or {}).get(sid) or {}
                    lp = f_entry.get("local_path")
                    prim_img = None
                    if lp and Path(lp).exists():
                        if lp not in loaded_plates:
                            loaded_plates[lp] = Image.open(lp).convert("RGB")
                        prim_img = loaded_plates[lp]

                    prev_arr: np.ndarray | None = None
                    backend_used = ""
                    dispatch_note = ""
                    shot_seed = 101 + chapter_index * 31 + si * 7
                    mid_fi = n_frames // 2

                    trans_meta = sh.get("transition") or {}
                    trans_type = str(trans_meta.get("type") or "cross_dissolve")
                    trans_dir = str(trans_meta.get("direction") or "left_to_right")
                    trans_dur = float(trans_meta.get("duration_sec") or 0.0)
                    trans_frames = int(round(trans_dur * fps)) if (enable_transitions and prev_shot_tail_img is not None and trans_type != "hard_cut") else 0
                    trans_frames = min(trans_frames, max(0, n_frames // 3))
                    if trans_frames > 0:
                        transitions_rendered.append({"shot_id": sid, "type": trans_type, "frames": trans_frames})

                    # Use parallel worker pool for heavy CPU 3D/sim shots (fast 2D shots stay in-process to avoid IPC overhead)
                    is_heavy = sh.get("visual_technique") in ("scene_3d", "physical_simulation")
                    if pool is not None and is_heavy and n_frames >= 4:
                        chunk_size = eff_workers * 4
                        for start_fi in range(0, n_frames, chunk_size):
                            end_fi = min(n_frames, start_fi + chunk_size)
                            tasks = [
                                (
                                    fi,
                                    fi / max(1, n_frames - 1),
                                    sh,
                                    color_system,
                                    width,
                                    height,
                                    lp,
                                    shot_seed,
                                    fi == mid_fi or fi == n_frames - 1 or fi < trans_frames,
                                    str(geo_cache_dir) if geo_cache_dir else "",
                                    allow_geo_network,
                                    internal_3d_scale,
                                )
                                for fi in range(start_fi, end_fi)
                            ]
                            for fi, raw_bytes, b_used, d_note, f_mean, kf in pool.map(_render_frame_worker, tasks):
                                backend_used, dispatch_note = b_used, d_note
                                if trans_frames > 0 and fi < trans_frames and prev_shot_tail_img is not None and kf is not None:
                                    blended = render_transition_frame(
                                        prev_shot_tail_img,
                                        kf,
                                        transition_type=trans_type,
                                        progress=(fi + 1) / float(trans_frames + 1),
                                        direction=trans_dir,
                                    )
                                    arr = np.asarray(blended, dtype=np.uint8)
                                    raw_bytes = arr.tobytes()
                                    f_mean = float(arr.mean())
                                else:
                                    arr = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((height, width, 3))
                                if f_mean < 4.0:
                                    black_frames += 1
                                if prev_arr is not None:
                                    deltas.append(float(np.abs(arr.astype(np.int16) - prev_arr.astype(np.int16)).mean()))
                                prev_arr = arr.copy()
                                if fi == mid_fi and kf is not None:
                                    keyframes.append((f"{sid} ({backend_used})", kf))
                                if fi == n_frames - 1 and kf is not None:
                                    last_rendered_img = kf
                                proc.stdin.write(raw_bytes)
                                total_frames += 1
                    else:
                        for fi in range(n_frames):
                            prog = fi / max(1, n_frames - 1)
                            img, backend_used, dispatch_note = dispatch_executable_shot_frame(
                                shot=sh,
                                color_system=color_system,
                                progress=prog,
                                width=width,
                                height=height,
                                primary_plate=prim_img,
                                seed=shot_seed,
                                geo_cache_dir=geo_cache_dir,
                                allow_geo_network=allow_geo_network,
                                internal_3d_scale=internal_3d_scale,
                            )
                            if trans_frames > 0 and fi < trans_frames and prev_shot_tail_img is not None:
                                img = render_transition_frame(
                                    prev_shot_tail_img,
                                    img,
                                    transition_type=trans_type,
                                    progress=(fi + 1) / float(trans_frames + 1),
                                    direction=trans_dir,
                                )
                            arr = np.asarray(img, dtype=np.uint8)
                            if float(arr.mean()) < 4.0:
                                black_frames += 1
                            if prev_arr is not None:
                                deltas.append(float(np.abs(arr.astype(np.int16) - prev_arr.astype(np.int16)).mean()))
                            prev_arr = arr
                            if fi == mid_fi:
                                keyframes.append((f"{sid} ({backend_used})", img.copy()))
                            if fi == n_frames - 1:
                                last_rendered_img = img.copy()
                            proc.stdin.write(arr.tobytes())
                            total_frames += 1
                    prev_shot_tail_img = last_rendered_img

                    dispatch_log.append({
                        "shot_id": sid,
                        "visual_technique": sh.get("visual_technique"),
                        "backend_used": backend_used,
                        "dispatch_note": dispatch_note,
                        "frames": n_frames,
                        "asset_status": f_entry.get("status"),
                        "sha256_verified": bool(f_entry.get("sha256_verified")),
                    })
            except BaseException:
                if proc.poll() is None:
                    try:
                        proc.kill()
                        proc.wait(timeout=5)
                    except Exception:
                        pass
                if part_mp4.exists():
                    try:
                        part_mp4.unlink()
                    except Exception:
                        pass
                raise
            finally:
                if pool is not None:
                    pool.shutdown(wait=True)

            proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                if part_mp4.exists():
                    part_mp4.unlink()
                raise RuntimeError(f"FFmpeg exited with code {rc}")
            probe_part = _probe_stream_durations(part_mp4)
            if not (probe_part.get("has_video") and float(probe_part.get("video_dur") or 0.0) > 0.0):
                if part_mp4.exists():
                    part_mp4.unlink()
                raise RuntimeError(f"Atomic encode validation failed for {chapter_id}.part.mp4")
            part_mp4.replace(out_mp4)

            tail_path = out_dir / f"{chapter_id}_tail.png"
            if last_rendered_img is not None:
                last_rendered_img.save(tail_path)

            # Contact sheet per chapter
            cs_path = out_dir / f"{chapter_id}_contact_sheet.png"
            tw, th = 480, 270
            cols = 3
            rows = max(1, (len(keyframes) + cols - 1) // cols)
            sheet = Image.new("RGB", (cols * tw, rows * th), (12, 14, 18))
            draw = ImageDraw.Draw(sheet)
            for idx, (label, kimg) in enumerate(keyframes):
                r, c = divmod(idx, cols)
                sheet.paste(kimg.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
                draw.rectangle([c * tw + 4, r * th + 4, c * tw + 340, r * th + 24], fill=(0, 0, 0))
                draw.text((c * tw + 8, r * th + 8), label[:44], fill=(245, 245, 245))
            sheet.save(cs_path)

            elapsed = time.perf_counter() - t0
            streams = _probe_stream_durations(out_mp4)
            v_dur = float(streams.get("video_dur") or 0.0)
            a_dur = float(streams.get("audio_dur") or 0.0)
            drift = abs(v_dur - a_dur)
            loudness = _probe_loudness(out_mp4)
            mp4_sha = sha256_file(out_mp4)

            qa = {
                "chapter_id": chapter_id,
                "chapter_index": chapter_index,
                "status": "PASS" if (streams.get("has_video") and streams.get("has_audio") and black_frames == 0 and drift < 0.35) else "FAIL",
                "attempt": attempt,
                "cache_hit": False,
                "mp4_path": str(out_mp4),
                "mp4_bytes": out_mp4.stat().st_size,
                "mp4_sha256": mp4_sha,
                "audio_wav": str(audio_wav),
                "audio_sha256": wav_sha,
                "audio_duration_sec": round(wav_dur, 3),
                "srt_path": str(srt_path),
                "contact_sheet_path": str(cs_path),
                "tail_frame_path": str(tail_path) if last_rendered_img is not None else None,
                "transitions_rendered": transitions_rendered,
                "frames_written": total_frames,
                "black_frames": black_frames,
                "mean_frame_delta": round(sum(deltas) / max(1, len(deltas)), 3),
                "av_drift_sec": round(drift, 3),
                "loudness": loudness,
                "streams": streams,
                "render_time_sec": round(elapsed, 2),
                "workers_used": eff_workers,
                "render_fps": round(total_frames / max(0.01, elapsed), 2),
                "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1),
                "fulfillment_summary": fulfillment.get("summary"),
                "dispatch_log": dispatch_log,
                "gemini_tts_calls_made": 0,
            }
            ckpt_path.write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
            return qa
        except Exception as exc:
            last_err = exc
            if attempt <= max_retries:
                time.sleep(min(2.0, 0.5 * attempt))
            continue

    raise RuntimeError(f"Chapter '{chapter_id}' failed after {max_retries + 1} attempts: {last_err}")


def assemble_chapters(
    *,
    chapter_qas: list[dict[str, Any]],
    out_dir: Path,
    episode_id: str,
) -> dict[str, Any]:
    """Verify SHA-256 integrity of chapter MP4s and assemble deterministically into one final MP4."""
    t0 = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(chapter_qas, key=lambda q: int(q["chapter_index"]))

    concat_list = out_dir / "concat_list.txt"
    lines: list[str] = []
    for q in ordered:
        mp4 = Path(q["mp4_path"])
        if not mp4.exists():
            raise FileNotFoundError(f"Missing chapter MP4 for assembly: {mp4}")
        if sha256_file(mp4) != q["mp4_sha256"]:
            raise RuntimeError(f"Chapter MP4 SHA-256 mismatch: {mp4}")
        lines.append(f"file '{mp4.resolve()}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    final_mp4 = out_dir / f"{episode_id}_final.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c", "copy", "-movflags", "+faststart",
            str(final_mp4),
        ],
        check=True,
    )

    streams = _probe_stream_durations(final_mp4)
    v_dur = float(streams.get("video_dur") or 0.0)
    a_dur = float(streams.get("audio_dur") or 0.0)
    drift = abs(v_dur - a_dur)
    loudness = _probe_loudness(final_mp4)

    # Merge episode-wide SRT subtitles with cumulative chapter offsets
    merged_srt = out_dir / f"{episode_id}_final.srt"
    merged_lines: list[str] = []
    cue_num = 1
    offset_sec = 0.0
    for q in ordered:
        ch_srt = Path(q.get("srt_path") or "")
        if ch_srt.exists():
            blocks = [b.strip() for b in ch_srt.read_text(encoding="utf-8").split("\n\n") if b.strip()]
            for blk in blocks:
                blines = blk.splitlines()
                if len(blines) >= 3 and "-->" in blines[1]:
                    parts = blines[1].split("-->")
                    def _parse_ts(ts: str) -> float:
                        hms, ms = ts.strip().replace(".", ",").split(",")
                        hh, mm, ss = [int(x) for x in hms.split(":")]
                        return hh * 3600.0 + mm * 60.0 + ss + int(ms) / 1000.0
                    t0_s = _parse_ts(parts[0]) + offset_sec
                    t1_s = _parse_ts(parts[1]) + offset_sec
                    merged_lines.extend([str(cue_num), f"{_fmt_srt_time(t0_s)} --> {_fmt_srt_time(t1_s)}", *blines[2:], ""])
                    cue_num += 1
        offset_sec += float(q.get("audio_duration_sec") or (q.get("streams") or {}).get("video_dur") or 0.0)
    merged_srt.write_text("\n".join(merged_lines), encoding="utf-8")

    qa = {
        "schema": "uim.phase316_final_assembly_qa.v1",
        "merged_srt_path": str(merged_srt),
        "episode_id": episode_id,
        "status": "PASS" if (streams.get("has_video") and streams.get("has_audio") and drift < 0.5) else "FAIL",
        "final_mp4_path": str(final_mp4),
        "final_mp4_bytes": final_mp4.stat().st_size,
        "final_mp4_sha256": sha256_file(final_mp4),
        "chapter_count": len(ordered),
        "total_frames": sum(int(q.get("frames_written", 0)) for q in ordered),
        "total_black_frames": sum(int(q.get("black_frames", 0)) for q in ordered),
        "total_runner_time_sec": round(sum(float(q.get("render_time_sec", 0.0)) for q in ordered), 2),
        "assembly_time_sec": round(time.perf_counter() - t0, 2),
        "peak_rss_mb": max((float(q.get("peak_rss_mb", 0.0)) for q in ordered), default=0.0),
        "av_drift_sec": round(drift, 3),
        "loudness": loudness,
        "streams": streams,
        "gemini_tts_calls_made": 0,
        "chapters": ordered,
    }
    (out_dir / f"{episode_id}_final_qa.json").write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
    return qa


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 3.16 parallel chapter-level documentary producer.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("export-plan")
    p_plan.add_argument("--episode", type=Path, required=True)
    p_plan.add_argument("--out", type=Path, required=True)

    p_ren = sub.add_parser("render-chapter")
    p_ren.add_argument("--plan", type=Path, required=True)
    p_ren.add_argument("--chapter-id", required=True)
    p_ren.add_argument("--chapter-index", type=int, required=True)
    p_ren.add_argument("--audio-dir", type=Path, required=True)
    p_ren.add_argument("--bundle-dir", type=Path, action="append", default=[])
    p_ren.add_argument("--out-dir", type=Path, required=True)
    p_ren.add_argument("--width", type=int, default=1920)
    p_ren.add_argument("--height", type=int, default=1080)
    p_ren.add_argument("--fps", type=int, default=24)
    p_ren.add_argument("--workers", type=int, default=0, help="0 = auto-detect from CPU & available RAM")

    p_asm = sub.add_parser("assemble")
    p_asm.add_argument("--chapters-dir", type=Path, required=True)
    p_asm.add_argument("--episode-id", required=True)
    p_asm.add_argument("--out-dir", type=Path, required=True)

    args = ap.parse_args(argv)
    if args.cmd == "export-plan":
        ep = json.loads(args.episode.read_text(encoding="utf-8"))
        plan = build_executable_scene_plan(ep, run_preflight=True)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        print(json.dumps([{"chapter_id": c["chapter_id"], "chapter_index": i} for i, c in enumerate(plan["chapters"])]))
        return 0

    if args.cmd == "render-chapter":
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        wav = _find_chapter_wav(args.audio_dir, args.chapter_id, args.chapter_index)
        if wav is None:
            raise FileNotFoundError(f"Real narration WAV not found for {args.chapter_id} in {args.audio_dir}")
        qa = render_chapter_job(
            plan=plan,
            chapter_id=args.chapter_id,
            chapter_index=args.chapter_index,
            audio_wav=wav,
            bundle_dirs=args.bundle_dir,
            out_dir=args.out_dir,
            width=args.width,
            height=args.height,
            fps=args.fps,
            workers=args.workers,
        )
        print(json.dumps(qa, indent=2))
        return 0 if qa["status"] == "PASS" else 2

    if args.cmd == "assemble":
        qas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.chapters_dir.rglob("*_checkpoint.json"))]
        qa = assemble_chapters(chapter_qas=qas, out_dir=args.out_dir, episode_id=args.episode_id)
        print(json.dumps(qa, indent=2))
        return 0 if qa["status"] == "PASS" else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
