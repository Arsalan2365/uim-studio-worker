"""UniverseInMinute v2 — Module 2: Audio Spine First (Charon TTS + Word Timings + Beat Map).

Produces a single deterministic timing spine so every visual cut & kinetic word reveal
lands on the exact spoken word and music downbeat.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
from typing import Any


def build_estimated_word_timings(cues: list[dict[str, Any]], *, wpm: float = 148.0, breath_pause_s: float = 0.35) -> dict[str, Any]:
    """Deterministic fallback timing spine before/alongside faster-whisper alignment."""
    sec_per_word = 60.0 / max(90.0, wpm)
    t = 0.25
    timeline: list[dict[str, Any]] = []
    words_all: list[dict[str, Any]] = []
    for c in cues:
        line = str(c.get("quoted_source_line") or "").strip()
        toks = line.split()
        t0 = round(t, 3)
        line_words = []
        for w in toks:
            dur = round(sec_per_word * max(0.7, min(1.5, len(w) / 5.0)), 3)
            rec = {"word": w, "t0": round(t, 3), "t1": round(t + dur, 3)}
            line_words.append(rec)
            words_all.append(rec)
            t += dur
        t1 = round(max(t0 + 1.4, t), 3)
        timeline.append({**c, "t0": t0, "t1": t1, "duration": round(t1 - t0, 3), "words": line_words})
        t = t1 + breath_pause_s
    return {
        "total_duration_s": round(t + 0.5, 3),
        "fps": 24,
        "total_frames": int(round((t + 0.5) * 24)),
        "voice": "Charon",
        "target_lufs": -15.0,
        "beats": timeline,
        "words": words_all,
    }


def normalize_broadcast_audio(src_audio: pathlib.Path, out_audio: pathlib.Path, target_lufs: float = -15.0) -> bool:
    """Normalize narration to YouTube broadcast loudness (-15 LUFS) via FFmpeg."""
    if not src_audio.exists():
        return False
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(src_audio),
        "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", str(out_audio),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and out_audio.exists()


def save_spine(spine: dict[str, Any], path: pathlib.Path) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(spine, indent=2), encoding="utf-8")
    return path
