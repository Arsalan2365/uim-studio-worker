"""Phase 3.9.2 Audio Experience Pipeline (₹0, Zero Copyright Risk, AAC-Aware Peak Control).

Generates:
1. Subtle procedural ambient documentary music bed (NumPy/WAV, deterministic,
   mapped to chapter mood/act — zero paid APIs, zero third-party licensing risk).
2. Narration-first FFmpeg mix using `sidechaincompress` ducking + 2-pass `loudnorm`
   into PCM, followed by AAC encoding with an automatic peak-safety correction loop.
3. Independent decoded EBU R128 (`ebur128=peak=true`) verification of the final
   encoded AAC output (never trusting loudnorm's predicted `output_tp` alone).
4. Explicit, non-contradictory Audio QA report separating normalization targets
   from final delivery acceptance limits.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import subprocess
from typing import Any
import wave

import numpy as np

# Mood -> (root Hz, harmonic intervals in ratios, LFO Hz, brightness 0..1)
MOOD_PROFILES: dict[str, tuple[float, tuple[float, ...], float, float]] = {
    "mystery": (65.41, (1.0, 1.5, 1.189, 2.0), 0.055, 0.35),       # C2 minor-ish drone
    "discovery": (73.42, (1.0, 1.5, 1.26, 2.0), 0.065, 0.45),      # D2 warm major
    "investigation": (55.00, (1.0, 1.5, 1.189, 1.782), 0.05, 0.32), # A1 focused
    "engineering": (82.41, (1.0, 1.5, 2.0, 2.5), 0.07, 0.40),      # E2 crisp fifths
    "tension": (61.74, (1.0, 1.414, 1.5, 2.0), 0.08, 0.30),        # B1 subtle tension
    "legacy": (65.41, (1.0, 1.26, 1.5, 2.0), 0.045, 0.50),         # C2 resolved
}

# Normalization targets (intentionally tighter than delivery limit for AAC overshoot headroom)
DEFAULT_NORMALIZATION_TARGET_LUFS = -14.0
DEFAULT_NORMALIZATION_CEILING_DBTP = -2.2

# Strict final delivery acceptance limits (NEVER weaken)
DELIVERY_LUFS_MIN = -15.5
DELIVERY_LUFS_MAX = -12.5
DELIVERY_TRUE_PEAK_LIMIT_DBTP = -1.0


def generate_ambient_bed_wav(
    out_path: Path,
    *,
    duration_sec: float,
    chapter_moods: list[tuple[float, float, str]] | None = None,
    sample_rate: int = 48000,
    seed: int = 39,
    rms_target: float = 0.045,
) -> Path:
    """Synthesize a warm, non-intrusive ambient documentary bed with subtle chapter transitions."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.0, float(duration_sec))
    n_samples = int(round(dur * sample_rate))
    rng = np.random.default_rng(seed)

    if not chapter_moods:
        chapter_moods = [(0.0, dur, "investigation")]

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        block_sec = 4.0
        block_size = int(block_sec * sample_rate)
        fade_in_n = int(min(dur * 0.15, 2.0) * sample_rate)
        fade_out_n = int(min(dur * 0.15, 3.0) * sample_rate)

        for start in range(0, n_samples, block_size):
            end = min(n_samples, start + block_size)
            t = np.arange(start, end, dtype=np.float64) / sample_rate
            mid_t = float(t[len(t) // 2])

            mood = "investigation"
            is_transition_near = False
            for cs, ce, m in chapter_moods:
                if cs <= mid_t <= ce:
                    mood = m if m in MOOD_PROFILES else "investigation"
                    if abs(mid_t - cs) < 2.2 and cs > 0.5:
                        is_transition_near = True
                    break

            root_hz, ratios, lfo_hz, brightness = MOOD_PROFILES[mood]
            lfo_l = 0.72 + 0.28 * np.sin(2.0 * math.pi * lfo_hz * t)
            lfo_r = 0.72 + 0.28 * np.sin(2.0 * math.pi * (lfo_hz * 1.07) * t + 0.9)

            sig_l = np.zeros_like(t)
            sig_r = np.zeros_like(t)
            for idx, r in enumerate(ratios):
                freq = root_hz * r
                weight = (0.55 / (idx + 1)) * (1.0 if idx < 2 else brightness)
                detune = 1.0 + (0.0018 * (idx + 1))
                phase_l = 2.0 * math.pi * freq * t
                phase_r = 2.0 * math.pi * (freq * detune) * t + 0.35 * idx
                sig_l += weight * np.sin(phase_l)
                sig_r += weight * np.sin(phase_r)

            sig_l *= lfo_l
            sig_r *= lfo_r

            noise = rng.standard_normal(len(t)) * 0.015
            kernel = np.ones(48, dtype=np.float64) / 48.0
            smooth_noise = np.convolve(noise, kernel, mode="same")
            sig_l += smooth_noise * 0.5
            sig_r += smooth_noise * 0.5

            if is_transition_near:
                for cs, _, _ in chapter_moods:
                    if cs > 0.5:
                        env = np.exp(-0.5 * ((t - cs) / 0.65) ** 2)
                        pulse = 0.22 * env * np.sin(2.0 * math.pi * (root_hz * 1.5) * t)
                        sig_l += pulse
                        sig_r += pulse

            env_global = np.ones_like(t)
            idx_arr = np.arange(start, end)
            if fade_in_n > 0:
                m_in = idx_arr < fade_in_n
                env_global[m_in] *= idx_arr[m_in] / float(fade_in_n)
            if fade_out_n > 0:
                m_out = idx_arr >= (n_samples - fade_out_n)
                env_global[m_out] *= np.clip((n_samples - 1 - idx_arr[m_out]) / float(fade_out_n), 0.0, 1.0)

            sig_l *= env_global
            sig_r *= env_global

            cur_rms = float(np.sqrt(0.5 * (np.mean(sig_l ** 2) + np.mean(sig_r ** 2))) + 1e-9)
            gain = min(rms_target / cur_rms, 0.22)
            stereo = np.stack([sig_l * gain, sig_r * gain], axis=1)
            stereo = np.clip(stereo, -0.35, 0.35)
            pcm = (stereo * 32767.0).astype("<i2")
            wf.writeframes(pcm.tobytes())

    return out_path


def measure_loudness(
    media_path: Path,
    *,
    target_i: float = DEFAULT_NORMALIZATION_TARGET_LUFS,
    target_tp: float = DEFAULT_NORMALIZATION_CEILING_DBTP,
    target_lra: float = 11.0,
) -> dict[str, Any]:
    """Run FFmpeg loudnorm pass-1 measurement and return parsed JSON stats."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(media_path),
        "-vn",
        "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, flags=re.S)
    if not matches:
        return {"ok": False, "error": "loudnorm_json_missing"}
    try:
        data = json.loads(matches[-1])
        data["ok"] = True
        return data
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"loudnorm_parse_failed:{exc}"}


def measure_ebur128(media_path: Path) -> dict[str, Any]:
    """Independently measure decoded integrated loudness (LUFS) and true peak (dBTP) via FFmpeg ebur128."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(media_path),
        "-vn",
        "-af", "ebur128=peak=true",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr = proc.stderr or ""
    summary_idx = stderr.rfind("Summary:")
    tail = stderr[summary_idx:] if summary_idx != -1 else stderr

    m_i = re.search(r"\bI:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS", tail)
    m_lra = re.search(r"\bLRA:\s*([+-]?\d+(?:\.\d+)?)\s*LU", tail)
    m_tp = re.search(r"\bPeak:\s*([+-]?\d+(?:\.\d+)?)\s*dBFS", tail)

    if not m_i or not m_tp:
        return {"ok": False, "error": "ebur128_summary_missing"}

    return {
        "ok": True,
        "integrated_lufs": float(m_i.group(1)),
        "true_peak_dbtp": float(m_tp.group(1)),
        "lra_lu": float(m_lra.group(1)) if m_lra else None,
        "method": "ffmpeg_ebur128_peak_true",
    }


def _db_to_linear(db: float) -> float:
    return min(1.0, max(0.05, 10.0 ** (float(db) / 20.0)))


def _evaluate_delivery_audio(
    measured_i: float | None,
    measured_tp: float | None,
    *,
    lufs_min: float = DELIVERY_LUFS_MIN,
    lufs_max: float = DELIVERY_LUFS_MAX,
    tp_limit: float = DELIVERY_TRUE_PEAK_LIMIT_DBTP,
) -> bool:
    if measured_i is None or measured_tp is None:
        return False
    return (lufs_min <= measured_i <= lufs_max) and (measured_tp <= tp_limit)


def mix_narration_and_music(
    *,
    video_in: Path,
    music_wav: Path,
    video_out: Path,
    music_gain_db: float = -16.0,
    target_i: float = DEFAULT_NORMALIZATION_TARGET_LUFS,
    target_tp: float = DEFAULT_NORMALIZATION_CEILING_DBTP,
    target_lra: float = 11.0,
    delivery_tp_limit: float = DELIVERY_TRUE_PEAK_LIMIT_DBTP,
    max_correction_attempts: int = 4,
) -> dict[str, Any]:
    """Mix narration with ambient bed using sidechain ducking, 2-pass loudnorm, and AAC-aware peak correction."""
    video_in = Path(video_in)
    music_wav = Path(music_wav)
    video_out = Path(video_out)
    video_out.parent.mkdir(parents=True, exist_ok=True)

    # Step 1: Duck music under narration into intermediate PCM WAV
    ducked_wav = video_out.with_suffix(".ducked_mix.wav")
    norm_wav = video_out.with_suffix(".norm_pre_encode.wav")
    fc = (
        f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[vox_sc][vox_mix];"
        f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={music_gain_db}dB[mus];"
        f"[mus][vox_sc]sidechaincompress=threshold=0.03:ratio=6:attack=35:release=350[mus_duck];"
        f"[vox_mix][mus_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[out]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_in),
            "-i", str(music_wav),
            "-filter_complex", fc,
            "-map", "[out]",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            str(ducked_wav),
        ],
        check=True,
    )

    # Step 2: Pre-norm measurement + AAC-aware correction loop
    pre_mix_stats = measure_loudness(ducked_wav, target_i=target_i, target_tp=target_tp, target_lra=target_lra)
    ceiling_dbtp = float(target_tp)
    correction_attempts: list[dict[str, Any]] = []
    pre_encode_tp: float | None = None
    post_ebu: dict[str, Any] = {}
    post_ln: dict[str, Any] = {}
    final_audio_pass = False

    try:
        for attempt in range(1, max(1, max_correction_attempts) + 1):
            if pre_mix_stats.get("ok"):
                af_parts = [
                    (
                        f"loudnorm=I={target_i}:TP={ceiling_dbtp:.2f}:LRA={target_lra}"
                        f":measured_I={pre_mix_stats['input_i']}"
                        f":measured_TP={pre_mix_stats['input_tp']}"
                        f":measured_LRA={pre_mix_stats['input_lra']}"
                        f":measured_thresh={pre_mix_stats['input_thresh']}"
                        f":offset={pre_mix_stats['target_offset']}:linear=true:print_format=summary"
                    )
                ]
            else:
                af_parts = [f"loudnorm=I={target_i}:TP={ceiling_dbtp:.2f}:LRA={target_lra}"]

            limiter_applied = attempt >= 2
            if limiter_applied:
                lim_lin = _db_to_linear(ceiling_dbtp)
                af_parts.append(f"alimiter=limit={lim_lin:.4f}:attack=5:release=50:level=false")

            # Normalize into intermediate PCM WAV so we measure exact pre-encode peak
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(ducked_wav),
                    "-af", ",".join(af_parts),
                    "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
                    str(norm_wav),
                ],
                check=True,
            )

            pre_ebu = measure_ebur128(norm_wav)
            pre_encode_tp = pre_ebu.get("true_peak_dbtp") if pre_ebu.get("ok") else None

            # Encode final AAC + copy video with strict -shortest A/V lock
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(video_in),
                    "-i", str(norm_wav),
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-shortest", "-movflags", "+faststart",
                    str(video_out),
                ],
                check=True,
            )

            # Independently measure the ACTUAL decoded AAC output
            post_ebu = measure_ebur128(video_out)
            post_ln = measure_loudness(video_out, target_i=target_i, target_tp=ceiling_dbtp, target_lra=target_lra)

            measured_i = post_ebu.get("integrated_lufs") if post_ebu.get("ok") else (
                float(post_ln["input_i"]) if post_ln.get("ok") else None
            )
            measured_tp = post_ebu.get("true_peak_dbtp") if post_ebu.get("ok") else (
                float(post_ln["input_tp"]) if post_ln.get("ok") else None
            )

            passed = _evaluate_delivery_audio(
                measured_i,
                measured_tp,
                lufs_min=DELIVERY_LUFS_MIN,
                lufs_max=DELIVERY_LUFS_MAX,
                tp_limit=delivery_tp_limit,
            )
            overshoot_vs_pre = (
                round(measured_tp - pre_encode_tp, 3)
                if (measured_tp is not None and pre_encode_tp is not None)
                else None
            )
            correction_attempts.append({
                "attempt": attempt,
                "ceiling_dbtp": round(ceiling_dbtp, 2),
                "limiter_applied": limiter_applied,
                "pre_encode_true_peak_dbtp": pre_encode_tp,
                "post_encode_integrated_lufs": measured_i,
                "post_encode_true_peak_dbtp": measured_tp,
                "aac_overshoot_db": overshoot_vs_pre,
                "passed": passed,
            })

            final_audio_pass = passed
            if passed:
                break

            # Lower ceiling based on measured overshoot + 0.5 dB safety margin
            if measured_tp is not None and measured_tp > delivery_tp_limit:
                delta = max(0.5, (measured_tp - delivery_tp_limit) + 0.5)
                ceiling_dbtp = max(-5.0, ceiling_dbtp - delta)
            else:
                break
    finally:
        ducked_wav.unlink(missing_ok=True)
        norm_wav.unlink(missing_ok=True)

    final_i = post_ebu.get("integrated_lufs") if post_ebu.get("ok") else (
        float(post_ln["input_i"]) if post_ln.get("ok") else None
    )
    final_tp = post_ebu.get("true_peak_dbtp") if post_ebu.get("ok") else (
        float(post_ln["input_tp"]) if post_ln.get("ok") else None
    )
    final_overshoot = (
        round(final_tp - pre_encode_tp, 3)
        if (final_tp is not None and pre_encode_tp is not None)
        else None
    )

    return {
        "ok": final_audio_pass,
        "final_audio_pass": final_audio_pass,
        "measured_integrated_lufs": final_i,
        "measured_true_peak_dbtp": final_tp,
        "pre_encode_true_peak_dbtp": pre_encode_tp,
        "aac_overshoot_db": final_overshoot,
        "normalization_target_lufs": float(target_i),
        "normalization_ceiling_dbtp": float(target_tp),
        "final_ceiling_dbtp": round(ceiling_dbtp, 2),
        "delivery_lufs_min": DELIVERY_LUFS_MIN,
        "delivery_lufs_max": DELIVERY_LUFS_MAX,
        "delivery_true_peak_limit_dbtp": float(delivery_tp_limit),
        # Compatibility aliases (always consistent with explicit fields above)
        "loudness_i_lufs": final_i,
        "true_peak_dbtp": final_tp,
        "target_i_lufs": float(target_i),
        "target_tp_dbtp": float(target_tp),
        "music_source": "procedural_ambient_numpy_cc0_equivalent",
        "music_gain_db": music_gain_db,
        "ducking": "sidechaincompress(threshold=0.03,ratio=6,attack=35,release=350)",
        "measurement_method": "ffmpeg_ebur128_peak_true_post_aac",
        "pre_mix": pre_mix_stats,
        "post_mix": post_ln,
        "ebur128_post": post_ebu,
        "correction_attempts": correction_attempts,
    }
