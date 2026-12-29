"""Scene-aware motion & true freeze detector (Phase 3.8.4).

Unlike FFmpeg's naive `freezedetect=n=0.003:d=1.0`, which frequently flags
intentional slow zooms over dark starfields or cleanroom vignettes as "frozen",
this analyzer inspects sampled RGB frame differences using BOTH:
  - Global mean absolute luminance difference (MAD)
  - 95th-percentile active-region difference (captures localized animated
    motion such as timeline cursors, scan bars, route dots, or subtle pans)

A run of >= 2.0 seconds (e.g., >= 4 consecutive frame pairs at 2 fps) is
classified as a TRUE FREEZE only when BOTH global MAD < mad_threshold AND
p95 active difference < p95_threshold. Genuinely static/frozen footage still
reliably triggers failure.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np


def analyze_frame_arrays(
    frames: list[np.ndarray],
    *,
    sample_fps: float = 2.0,
    min_freeze_sec: float = 2.0,
    mad_threshold: float = 0.25,
    p95_threshold: float = 1.0,
) -> dict[str, Any]:
    """Compute motion stats and true freeze segments from uint8 RGB/gray arrays."""
    if len(frames) < 2:
        return {
            "sampled_frames": len(frames),
            "sample_fps": sample_fps,
            "mean_mad": 0.0,
            "min_pair_mad": 0.0,
            "mean_p95_diff": 0.0,
            "frozen_pair_count": 0,
            "true_freeze_segments": 0,
            "true_freeze_total_sec": 0.0,
        }

    mads: list[float] = []
    p95s: list[float] = []
    frozen_flags: list[bool] = []

    for i in range(1, len(frames)):
        prev = frames[i - 1].astype(np.int16)
        curr = frames[i].astype(np.int16)
        diff = np.abs(curr - prev)
        mad = float(diff.mean())
        p95 = float(np.percentile(diff, 95))
        mads.append(mad)
        p95s.append(p95)
        frozen_flags.append(mad < mad_threshold and p95 < p95_threshold)

    min_pairs = max(1, int(round(min_freeze_sec * sample_fps)))
    segments = 0
    total_frozen_pairs = 0
    run = 0
    for is_f in frozen_flags:
        if is_f:
            run += 1
        else:
            if run >= min_pairs:
                segments += 1
                total_frozen_pairs += run
            run = 0
    if run >= min_pairs:
        segments += 1
        total_frozen_pairs += run

    return {
        "sampled_frames": len(frames),
        "sample_fps": sample_fps,
        "mean_mad": round(float(np.mean(mads)), 4),
        "min_pair_mad": round(float(np.min(mads)), 4),
        "mean_p95_diff": round(float(np.mean(p95s)), 4),
        "frozen_pair_count": int(sum(frozen_flags)),
        "true_freeze_segments": segments,
        "true_freeze_total_sec": round(total_frozen_pairs / max(0.1, sample_fps), 2),
        "thresholds": {
            "min_freeze_sec": min_freeze_sec,
            "mad_threshold": mad_threshold,
            "p95_threshold": p95_threshold,
        },
    }


def measure_motion_and_freezes(
    mp4_path: Path,
    *,
    sample_fps: float = 2.0,
    thumb_w: int = 320,
    thumb_h: int = 180,
    min_freeze_sec: float = 2.0,
    mad_threshold: float = 0.25,
    p95_threshold: float = 1.0,
) -> dict[str, Any]:
    """Decode sampled grayscale thumbnails from an MP4 and detect true freezes."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp4_path),
        "-vf", f"fps={sample_fps},scale={thumb_w}:{thumb_h},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    frame_size = thumb_w * thumb_h
    n_frames = len(raw) // frame_size
    frames = [
        np.frombuffer(raw[i * frame_size : (i + 1) * frame_size], dtype=np.uint8).reshape((thumb_h, thumb_w))
        for i in range(n_frames)
    ]
    return analyze_frame_arrays(
        frames,
        sample_fps=sample_fps,
        min_freeze_sec=min_freeze_sec,
        mad_threshold=mad_threshold,
        p95_threshold=p95_threshold,
    )
