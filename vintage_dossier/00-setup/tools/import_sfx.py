#!/usr/bin/env python3
"""import_sfx.py <in_dir> <engine/public/sfx> : bring ANY sound files (AI-generated or a real library) into the pack format.
File names must start with a pack sound name: key0..key3, carriage, flap0..flap2, paper, pen, string, stamp, pin, tick, clock,
ink, burst, sub, impact, boom, jet, missile, rotor, horn, gull, whoosh, whip, riser, flash (e.g. 'paper_v2.mp3' -> paper.wav).
Each file: decoded, 48 kHz stereo float, leading/trailing silence trimmed, 28 Hz high-pass, gentle 11 kHz low-pass
(no fizz), short fades, peak -3 dBFS. Existing files with the same name are replaced (keep a backup if you like)."""
import sys, os, re, subprocess, numpy as np, soundfile as sf
from scipy import signal
src, dst = sys.argv[1:3]; os.makedirs(dst, exist_ok=True); SR = 48000
NAMES = ['key0', 'key1', 'key2', 'key3', 'carriage', 'flap0', 'flap1', 'flap2', 'paper', 'pen', 'string', 'stamp', 'pin', 'tick',
         'clock', 'ink', 'burst', 'sub', 'impact', 'boom', 'jet', 'missile', 'rotor', 'horn', 'gull', 'whoosh', 'whip', 'riser', 'flash']
done = []
for f in sorted(os.listdir(src)):
    stem = os.path.splitext(f)[0].lower(); name = next((n for n in sorted(NAMES, key=len, reverse=True) if stem.startswith(n)), None)
    if not name: print('skip (unknown name):', f); continue
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(src, f), '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    if len(x) < 200: print('skip (empty):', f); continue
    e = np.abs(x).max(1); th = e.max() * 10 ** (-50 / 20); idx = np.where(e > th)[0]; x = x[max(0, idx[0] - 240): idx[-1] + 2400]
    x = signal.sosfilt(signal.butter(2, 28, 'highpass', fs=SR, output='sos'), x, axis=0)
    x = signal.sosfilt(signal.butter(2, 11000, 'lowpass', fs=SR, output='sos'), x, axis=0)
    n = len(x); fa, fb = min(96, n // 4), min(960, n // 4); x[:fa] *= np.linspace(0, 1, fa)[:, None]; x[n - fb:] *= np.linspace(1, 0, fb)[:, None]
    x = x / (np.abs(x).max() + 1e-9) * 10 ** (-3 / 20); sf.write(os.path.join(dst, name + '.wav'), x.astype(np.float32), SR, subtype='FLOAT'); done.append(name)
print('imported:', done); missing = [n for n in NAMES if n not in done]; print('not replaced (synth version stays):', missing)
