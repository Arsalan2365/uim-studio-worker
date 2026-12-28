"""Automated Technical QA Gate & Contact Sheet Generator for UIM V2 Beta."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def probe_mp4(mp4_path: Path) -> dict[str, Any]:
    proc = _run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp4_path),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    v_dur = float(v_stream.get("duration") or fmt.get("duration") or 0.0)
    a_dur = float(a_stream.get("duration") or fmt.get("duration") or 0.0)
    return {
        "duration_sec": round(float(fmt.get("duration") or 0.0), 3),
        "size_bytes": int(fmt.get("size") or 0),
        "bit_rate": int(fmt.get("bit_rate") or 0),
        "video_codec": v_stream.get("codec_name"),
        "pix_fmt": v_stream.get("pix_fmt"),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "r_frame_rate": v_stream.get("r_frame_rate"),
        "video_duration_sec": round(v_dur, 3),
        "audio_codec": a_stream.get("codec_name"),
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0),
        "audio_channels": int(a_stream.get("channels") or 0),
        "audio_duration_sec": round(a_dur, 3),
        "av_drift_sec": round(abs(v_dur - a_dur), 3),
    }


def detect_black_frames(mp4_path: Path, *, min_dur: float = 0.25) -> list[dict[str, float]]:
    proc = _run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(mp4_path),
            "-vf",
            f"blackdetect=d={min_dur}:pix_th=0.05",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    events: list[dict[str, float]] = []
    for m in re.finditer(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)", proc.stderr):
        events.append(
            {"start": float(m.group(1)), "end": float(m.group(2)), "duration": float(m.group(3))}
        )
    return events


def detect_frozen_frames(mp4_path: Path, *, min_dur: float = 2.0) -> list[dict[str, float]]:
    proc = _run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(mp4_path),
            "-vf",
            f"freezedetect=n=0.002:d={min_dur}",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    events: list[dict[str, float]] = []
    cur_start: float | None = None
    for line in proc.stderr.splitlines():
        ms = re.search(r"freeze_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        md = re.search(r"freeze_duration:\s*([0-9.]+)", line)
        if md and cur_start is not None:
            dur = float(md.group(1))
            events.append({"start": cur_start, "end": round(cur_start + dur, 3), "duration": dur})
            cur_start = None
    return events


def detect_silence(mp4_path: Path, *, noise_db: float = -45.0, min_dur: float = 2.0) -> list[dict[str, float]]:
    proc = _run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(mp4_path),
            "-af",
            f"silencedetect=noise={noise_db}dB:d={min_dur}",
            "-vn",
            "-f",
            "null",
            "-",
        ]
    )
    events: list[dict[str, float]] = []
    cur_start: float | None = None
    for line in proc.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        md = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
        if md and cur_start is not None:
            events.append({"start": cur_start, "end": float(md.group(1)), "duration": float(md.group(2))})
            cur_start = None
    return events


def measure_audio_loudness(mp4_path: Path) -> dict[str, Any]:
    proc = _run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(mp4_path),
            "-af",
            "ebur128=peak=true",
            "-vn",
            "-f",
            "null",
            "-",
        ]
    )
    i_match = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", proc.stderr)
    p_match = re.findall(r"Peak:\s*(-?[0-9.]+)\s*dBFS", proc.stderr)
    lufs = float(i_match[-1]) if i_match else None
    peak = float(p_match[-1]) if p_match else None
    return {"integrated_lufs": lufs, "true_peak_dbfs": peak}


def generate_contact_sheet(mp4_path: Path, output_jpg: Path, duration_sec: float, *, grid: tuple[int, int] = (3, 3)) -> Path:
    cols, rows = grid
    total = cols * rows
    tile_w, tile_h = 640, 360
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (12, 12, 14))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    tmp_dir = output_jpg.parent / "_qa_frames_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        for i in range(total):
            t = max(0.5, min(duration_sec - 0.5, duration_sec * (i + 0.5) / total))
            frame_p = tmp_dir / f"f_{i:02d}.jpg"
            _run_cmd(
                [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    f"{t:.2f}",
                    "-i",
                    str(mp4_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "2",
                    str(frame_p),
                ]
            )
            if frame_p.is_file():
                with Image.open(frame_p) as im:
                    tile = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
                x = (i % cols) * tile_w
                y = (i // cols) * tile_h
                sheet.paste(tile, (x, y))
                tx = x + tile_w - 98
                draw.rectangle((tx, y + 8, tx + 90, y + 30), fill=(0, 0, 0))
                draw.text((tx + 8, y + 13), f"t={t:5.1f}s", fill=(255, 220, 120), font=font)
        output_jpg.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(output_jpg, "JPEG", quality=92)
    finally:
        for p in tmp_dir.glob("*.jpg"):
            p.unlink(missing_ok=True)
        if tmp_dir.exists():
            try:
                tmp_dir.rmdir()
            except OSError:
                pass
    return output_jpg


def run_qa(
    mp4_path: Path,
    manifest: dict[str, Any],
    *,
    expected_duration_sec: float,
    contact_sheet_path: Path,
    asset_integrity_errors: list[str] | None = None,
) -> dict[str, Any]:
    meta = probe_mp4(mp4_path)
    black_events = detect_black_frames(mp4_path)
    freeze_events = detect_frozen_frames(mp4_path)
    silence_events = detect_silence(mp4_path)
    loudness = measure_audio_loudness(mp4_path)
    generate_contact_sheet(mp4_path, contact_sheet_path, meta["duration_sec"])

    warnings: list[str] = []
    blockers: list[str] = []

    if meta["width"] != 1920 or meta["height"] != 1080:
        blockers.append(f"unexpected_resolution:{meta['width']}x{meta['height']}")
    if not meta["audio_codec"]:
        blockers.append("missing_audio_stream")
    if meta["av_drift_sec"] > 0.25:
        blockers.append(f"excessive_av_drift:{meta['av_drift_sec']}s")
    if abs(meta["duration_sec"] - expected_duration_sec) > 0.5:
        warnings.append(f"duration_delta:{round(meta['duration_sec'] - expected_duration_sec, 3)}s")
    if black_events:
        warnings.append(f"black_frame_segments:{len(black_events)}")
    if freeze_events:
        warnings.append(f"frozen_segments_gt_2s:{len(freeze_events)}")
    if silence_events:
        warnings.append(f"silence_segments_gt_2s:{len(silence_events)}")
    if asset_integrity_errors:
        blockers.extend(f"asset_integrity:{e}" for e in asset_integrity_errors)

    missing_badges = [
        sc["scene_id"]
        for sc in manifest.get("scenes", [])
        if not str(sc.get("evidence_badge", "")).strip()
    ]
    if missing_badges:
        blockers.append(f"missing_evidence_badge:{missing_badges}")

    if loudness["true_peak_dbfs"] is not None and loudness["true_peak_dbfs"] > -0.2:
        warnings.append(f"audio_peak_hot:{loudness['true_peak_dbfs']}dBFS")

    if blockers:
        verdict = "FAIL"
    elif warnings:
        verdict = "PASS_WITH_WARNINGS"
    else:
        verdict = "PASS"

    return {
        "verdict": verdict,
        "mp4_path": str(mp4_path),
        "contact_sheet_path": str(contact_sheet_path),
        "metadata": meta,
        "expected_duration_sec": round(expected_duration_sec, 3),
        "black_frame_events": black_events,
        "frozen_frame_events": freeze_events,
        "silence_events": silence_events,
        "audio_loudness": loudness,
        "evidence_badges_complete": len(missing_badges) == 0,
        "asset_integrity_errors": list(asset_integrity_errors or []),
        "warnings": warnings,
        "blockers": blockers,
    }
