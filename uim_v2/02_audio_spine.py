"""UniverseInMinute v2.1 — Module 2: Audio Spine, Gemini Charon TTS & Cinema Sound Bed.

Produces:
- Deterministic word-level timing spine for frame-accurate reveals & captions.
- Optional live Gemini Charon TTS voiceover (zero crash if key absent).
- Subtle procedural documentary ambient score + beat-synced whoosh/thud/tick foley SFX
  (100% ₹0, CPU-only, no external copyright risk).
- FFmpeg broadcast loudness normalization (-15 LUFS) and clean MP4 muxing.
"""
from __future__ import annotations

import base64
import json
import math
import os
import pathlib
import struct
import subprocess
import urllib.request
import wave
from typing import Any


def build_estimated_word_timings(cues: list[dict[str, Any]], *, wpm: float = 148.0, breath_pause_s: float = 0.40) -> dict[str, Any]:
    """Deterministic timing spine aligned with narration cadence."""
    sec_per_word = 60.0 / max(90.0, wpm)
    t = 0.35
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
        t1 = round(max(t0 + 2.4, t), 3)
        timeline.append({**c, "t0": t0, "t1": t1, "duration": round(t1 - t0, 3), "words": line_words})
        t = t1 + breath_pause_s
    return {
        "total_duration_s": round(t + 0.8, 3),
        "fps": 24,
        "total_frames": int(round((t + 0.8) * 24)),
        "voice": "Charon",
        "target_lufs": -15.0,
        "beats": timeline,
        "words": words_all,
    }


def generate_gemini_charon_tts(text: str, out_wav: pathlib.Path, *, model: str = "gemini-2.5-flash-preview-tts") -> bool:
    """Optional free-tier Gemini TTS locked to Charon voice; gracefully returns False if unavailable."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not api_key or not text.strip():
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}
            },
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = data["candidates"][0]["content"]["parts"]
        for pt in parts:
            inline = pt.get("inlineData") or {}
            b64 = inline.get("data") or ""
            if b64:
                pcm = base64.b64decode(b64)
                out_wav.parent.mkdir(parents=True, exist_ok=True)
                with wave.open(str(out_wav), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(pcm)
                return out_wav.exists() and out_wav.stat().st_size > 1024
        return False
    except Exception:
        return False


def synthesize_cinema_sound_bed(spine: dict[str, Any], out_wav: pathlib.Path, sample_rate: int = 24000) -> pathlib.Path:
    """Generate a subtle, warm dark-documentary ambient drone + beat-synced whoosh/thud SFX."""
    total_s = float(spine.get("total_duration_s") or 20.0)
    beats = spine.get("beats") or []
    n_samples = int(total_s * sample_rate)
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    # Precompute beat trigger windows
    triggers = [float(b.get("t0", 0.0)) for b in beats]
    buf = bytearray(n_samples * 2)

    for i in range(n_samples):
        t = i / sample_rate
        # Warm obsidian ambient pad (low D1 + A1 + subtle breathing fifth)
        env_master = min(1.0, t / 1.5) * min(1.0, max(0.0, (total_s - t) / 1.8))
        pad = (
            0.055 * math.sin(2.0 * math.pi * 55.0 * t)
            + 0.032 * math.sin(2.0 * math.pi * 82.41 * t + 0.4 * math.sin(0.25 * t))
            + 0.018 * math.sin(2.0 * math.pi * 110.0 * t) * (0.65 + 0.35 * math.sin(0.4 * t))
        )
        sfx = 0.0
        for bi, bt in enumerate(triggers):
            dt = t - bt
            if 0.0 <= dt < 0.65:
                # Subtle cinematic sub-thud on beat entry
                freq = 92.0 * math.exp(-dt * 5.2) + 38.0
                sfx += 0.16 * math.exp(-dt * 6.8) * math.sin(2.0 * math.pi * freq * dt)
            if -0.28 <= dt < 0.12:
                # Soft filtered breath-whoosh leading into shot cut
                wt = (dt + 0.28) / 0.40
                w_env = math.sin(math.pi * max(0.0, min(1.0, wt)))
                pseudo_noise = math.sin(i * 12.9898) * math.sin(i * 0.11 + bi)
                sfx += 0.04 * w_env * pseudo_noise

        sample = max(-0.92, min(0.92, (pad + sfx) * env_master))
        struct.pack_into("<h", buf, i * 2, int(sample * 32767.0))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(buf)
    return out_wav


def mix_and_mux_audio(video_mp4: pathlib.Path, bed_wav: pathlib.Path, out_mp4: pathlib.Path, voice_wav: pathlib.Path | None = None) -> bool:
    """Mix ambient bed (+ optional auto-ducked Charon voice) and mux into final 1080p MP4."""
    if not video_mp4.exists() or not bed_wav.exists():
        return False
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if voice_wav and voice_wav.exists():
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_mp4),
            "-i", str(voice_wav),
            "-i", str(bed_wav),
            "-filter_complex",
            "[1:a]loudnorm=I=-15:TP=-1.5:LRA=11[vo];"
            "[2:a]volume=0.42[bed];"
            "[vo][bed]amix=inputs=2:duration=longest:dropout_transition=2[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart", str(out_mp4),
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_mp4),
            "-i", str(bed_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
            "-movflags", "+faststart", str(out_mp4),
        ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and out_mp4.exists()


def normalize_broadcast_audio(src_audio: pathlib.Path, out_audio: pathlib.Path, target_lufs: float = -15.0) -> bool:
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
