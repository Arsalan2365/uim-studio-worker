"""UniverseInMinute v2.2 — Dynamic Beat-Synced Tension Audio Spine.

Generates niche-tuned dark documentary sub-bass bed, tension risers leading into
every beat transition, low bass-drop booms, stamp impact thuds, transition whooshes,
and subtle clock-tick pulses aligned to actual beat durations.
"""
from __future__ import annotations

import os
import wave
import numpy as np

NICHE_ROOT_HZ = {
    "universe": 52.0,
    "history": 58.0,
    "mystery": 46.0,
    "ocean": 49.0,
    "ancient": 55.0,
    "inventions": 62.0,
    "general_facts": 54.0,
}


def build_dynamic_audio(beat_durations: list[float], niche: str, wav_path: str, sr: int = 24000) -> dict:
    total_dur = max(2.0, float(sum(beat_durations)))
    n = int(sr * total_dur)
    t = np.linspace(0, total_dur, n, endpoint=False)
    rng = np.random.default_rng(108)

    root = 54.0
    nl = (niche or "").lower()
    for k, hz in NICHE_ROOT_HZ.items():
        if k in nl:
            root = hz
            break

    # Dark breathing tension drone tuned to niche root
    drone = (
        0.20 * np.sin(2 * np.pi * root * t)
        + 0.11 * np.sin(2 * np.pi * (root * 1.5) * t)
        + 0.06 * np.sin(2 * np.pi * (root * 2.0) * t + 0.5)
    ) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.15 * t))

    riser = np.zeros_like(t)
    hits = np.zeros_like(t)
    sfx = np.zeros_like(t)
    noise = rng.normal(0, 1, n)

    cur = 0.0
    for idx, bd in enumerate(beat_durations):
        # Opening / beat drop boom
        i = int(cur * sr)
        ln = min(int(1.35 * sr), n - i)
        if ln > 0:
            u = np.arange(ln) / sr
            f = 32.0 + 62.0 * np.exp(-5.0 * u)
            ph = 2 * np.pi * np.cumsum(f) / sr
            amp = 0.42 if idx == 0 else 0.64
            hits[i:i + ln] += amp * np.exp(-3.1 * u) * np.sin(ph)

        # Transition riser leading into NEXT beat
        nxt = cur + bd
        if idx < len(beat_durations) - 1 and bd >= 1.6:
            r_len = min(1.3, bd * 0.48)
            mask = (t >= nxt - r_len) & (t < nxt)
            if np.any(mask):
                u = (t[mask] - (nxt - r_len)) / r_len
                freq = (root * 2.4) + (root * 8.0) * (u ** 2.1)
                ph = 2 * np.pi * np.cumsum(freq) / sr
                riser[mask] += 0.12 * (u ** 1.8) * np.sin(ph)

            # Whoosh across cut
            wi = max(0, int((nxt - 0.16) * sr))
            wl = min(int(0.32 * sr), n - wi)
            if wl > 0:
                env = np.sin(np.pi * np.linspace(0, 1, wl)) ** 2
                sfx[wi:wi + wl] += 0.10 * noise[wi:wi + wl] * env

        # Stamp thud on every 4th beat (matches newspaper_stamp default layout)
        if idx % 4 == 0 and bd >= 2.2:
            st_t = cur + min(1.2, bd * 0.38)
            si = int(st_t * sr)
            sl = min(int(0.45 * sr), n - si)
            if sl > 0:
                u = np.arange(sl) / sr
                f = 42.0 + 88.0 * np.exp(-8.0 * u)
                ph = 2 * np.pi * np.cumsum(f) / sr
                hits[si:si + sl] += 0.56 * np.exp(-9.0 * u) * np.sin(ph)

        # Subtle clock ticks on every 3rd beat (matches evidence board)
        if idx % 4 == 2:
            tk = cur + 0.25
            while tk < nxt - 0.15:
                ti = int(tk * sr)
                tl = min(int(0.018 * sr), n - ti)
                if tl > 0:
                    sfx[ti:ti + tl] += 0.065 * noise[ti:ti + tl] * np.linspace(1, 0, tl)
                tk += 0.45

        cur = nxt

    mix = drone + riser + hits + sfx
    peak = float(np.max(np.abs(mix))) + 1e-6
    pcm = (np.clip(mix / peak * 0.88, -1.0, 1.0) * 32767).astype(np.int16)
    os.makedirs(os.path.dirname(wav_path) or ".", exist_ok=True)
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    return {"wav_path": wav_path, "duration_s": round(total_dur, 2), "root_hz": root, "beats": len(beat_durations)}
