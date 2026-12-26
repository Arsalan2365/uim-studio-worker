#!/usr/bin/env python3
"""mix_studio.py <timeline.json> <voice.wav> <sfx_dir> <out_dir> : studio stereo mix for Vintage Dossier.
- every SFX is placed by LOUDNESS (not peak): per-name target levels, per-event offsets from the timeline kept relative
- voice chain: HPF, de-ess, gentle compression, presence; normalised to -17 LUFS
- SFX bus: EQ pocket for the voice (-3 dB @ 3.2 kHz), soft high-shelf; beds separate
- sidechain ducking from the voice (SFX up to -5 dB, beds up to -9 dB, big hits only -2 dB)
- SFX+beds held ~12 LU under the voice; ONLY camera moves are silent (every animation has its sound); typing/flap density capped; SFX bus glue (tape sat, 2:1 comp, 11.5k top); master loudnorm -14 LUFS (YouTube) / -1.5 dBTP (two-pass, linear)
Writes: mix.wav (final), stems/voice.wav, stems/sfx.wav, stems/beds.wav"""
import json, sys, os, subprocess, numpy as np, soundfile as sf, pyloudnorm as pyln
from scipy import signal
tl, vo, sd, od = sys.argv[1:5]; os.makedirs(f'{od}/stems', exist_ok=True)
T = json.load(open(tl)); SR = 48000; DUR = T['duration']; N = int(DUR * SR)
TARGET = {'key': -36.5, 'carriage': -34, 'flap': -34.5, 'paper': -29, 'pen': -32.5, 'stamp': -27, 'pin': -36, 'clock': -33, 'tick': -38, 'beep': -37, 'string': -35,
          'whoosh': -29, 'whip': -30.5, 'sub': -27.5, 'riser': -29, 'flash': -32, 'impact': -24, 'boom': -24, 'burst': -28, 'ink': -33,
          'jet': -24, 'missile': -24, 'rotor': -30, 'horn': -26, 'gull': -33, 'sea': -29, 'drone': -34.5, 'projector': -43}
BEDS = {'sea', 'drone', 'projector'}; BIG = {'impact', 'boom', 'stamp', 'sub', 'jet', 'missile'}
CAMERA = {'whoosh', 'whip', 'riser', 'flash'}  # camera glides/zooms/cuts stay SILENT unless an event sets "diegetic": true
MUTED = {'projector', 'drone', 'sea', 'beep'}  # NO continuous/background sounds and no 'tung' beeps (viewer feedback):
# every sound must belong to a visible animation at that moment. Camera moves are silent too.
FX_UNDER_VOICE = 12.0  # LU under the narration: clearly audible, never fighting the voice (11 = too loud, 17 = too low - viewer)
meter = pyln.Meter(SR, block_size=0.1); cache = {}
def load(n):
    if n not in cache:
        x, sr = sf.read(f'{sd}/{n}.wav', always_2d=True); assert sr == SR
        x = np.repeat(x, 2, 1) if x.shape[1] == 1 else x
        pad = np.zeros((max(len(x), int(0.4 * SR)), 2)); pad[:len(x)] = x
        L = meter.integrated_loudness(pad); cache[n] = (x, L)
    return cache[n]
base = lambda n: n.rstrip('0123456789')
sfx = np.zeros((N + SR * 4, 2)); beds = np.zeros_like(sfx); big = np.zeros_like(sfx)
def put(n, t, rel=0.0, bus=None):
    x, L = load(n); b = base(n); g = 10 ** ((TARGET[b] - L + rel) / 20); a = int(max(0, t) * SR); placed[b] = placed.get(b, 0) + 1
    dst = bus if bus is not None else (beds if b in BEDS else big if b in BIG else sfx)
    m = min(len(x), len(dst) - a); dst[a:a + m] += x[:m] * g
# timeline gains -> relative offsets around each name's median (keeps the authored dynamics, new absolute levels)
med = {}
for s in T['sfx']: med.setdefault(base(s['name']), []).append(s['gain'])
med = {k: float(np.median(v)) for k, v in med.items()}
rng = np.random.default_rng(7); skipped = {}; placed = {}
for s in T['sfx']:
    b = base(s['name'])
    if b not in TARGET or b in MUTED or (b in CAMERA and not s.get('diegetic')): skipped[b] = skipped.get(b, 0) + 1; continue
    put(s['name'], s['t'], float(np.clip(s['gain'] - med[b], -6, 6)))
last_key = -1.0; last_bell = -9.0; KEY_GAP = 1 / 11  # never more than ~11 keystrokes per second
for k, e in sorted(T['ev'].items(), key=lambda kv: kv[1]['t']):
    if e['kind'] == 'type':
        for i, ch in enumerate(e['text']):
            t = e['t'] + i / e['cps'] + rng.uniform(-0.005, 0.005)
            if ch == ' ' or t - last_key < KEY_GAP: continue
            last_key = t; put(f'key{rng.integers(4)}', t, rng.uniform(-3.5, 0) - 2 * (i % 3 == 1))
        tb = e['t'] + len(e['text']) / e['cps'] + 0.06
        if tb - last_bell >= 3.0 and len(e['text']) >= 10: put('carriage', tb, -3); last_bell = tb
    if e['kind'] == 'roll':
        for i in range(12): u = i / 11; put('tick', e['t'] + (e['t2'] - e['t']) * (1 - np.sqrt(1 - u)), rng.uniform(-4, -1))
F = T['flips']; times = []
for k, q in F.items():
    if k != 'ff': times += [q['t'] - (q['spins'] - i) * q['step'] for i in range(q['spins'])] + [q['t']]
times += list(np.arange(F['ff']['t0'] + 1 / 30, F['ff']['t1'] + 1e-6, 1 / 30))
last_f = -1.0
for t in sorted(times):
    if t - last_f < 1 / 14: continue  # cap clack density (fast-forward becomes a soft whirr, not a machine gun)
    last_f = t; put(f'flap{rng.integers(3)}', t, rng.uniform(-4, -1))
# ---- voice chain
vtmp = f'{od}/stems/_v.wav'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', vo, '-af', 'highpass=f=70,equalizer=f=190:t=q:w=1.0:g=-1.5,deesser=i=0.35:m=0.5:f=0.5,'
                'acompressor=threshold=0.1:ratio=2.2:attack=12:release=160:makeup=1.6,equalizer=f=3600:t=q:w=1.3:g=1.2', '-ar', str(SR), '-ac', '1', vtmp], check=True)
v, _ = sf.read(vtmp); os.remove(vtmp); v = v[:N]; v = np.pad(v, (0, N - len(v)))
v *= 10 ** ((-17 - pyln.Meter(SR).integrated_loudness(v)) / 20); V = np.stack([v, v], 1)
# ---- bus EQ (RBJ peaking + shelf)
def peq(f0, g, q):
    A = 10 ** (g / 40); w = 2 * np.pi * f0 / SR; al = np.sin(w) / (2 * q)
    b = [1 + al * A, -2 * np.cos(w), 1 - al * A]; a = [1 + al / A, -2 * np.cos(w), 1 - al / A]; return np.array(b) / a[0], np.array(a) / a[0]
def eq(x):
    for f0, g, q in [(110, 2.5, 0.7), (3200, -4.0, 0.9), (6500, -3.0, 0.7)]: b, a = peq(f0, g, q); x = signal.lfilter(b, a, x, axis=0)  # warm: body up, presence/fizz down
    x = signal.sosfilt(signal.butter(4, 8500, 'lowpass', fs=SR, output='sos'), x, axis=0)
    return signal.sosfilt(signal.butter(2, 35, 'highpass', fs=SR, output='sos'), x, axis=0)
sfx, big, beds = eq(sfx[:N]), eq(big[:N]), eq(beds[:N])
# ---- sidechain ducking from the voice
win = int(0.03 * SR); env = np.sqrt(np.convolve(v ** 2, np.ones(win) / win, 'same')) + 1e-9; edb = 20 * np.log10(env)
def gr(max_db):
    tgt = np.clip((edb + 42) * 0.3, 0, max_db); out = np.zeros_like(tgt); g = 0.0; att = np.exp(-1 / (0.02 * SR)); rel = np.exp(-1 / (0.35 * SR))
    for i in range(len(tgt)): c = att if tgt[i] > g else rel; g = c * g + (1 - c) * tgt[i]; out[i] = g
    return 10 ** (-out / 20)[:, None]
sfx *= gr(7.0); beds *= gr(10.0); big *= gr(5.0)
def glue(x):
    pk = np.abs(x).max() + 1e-9; y = np.tanh(1.6 * x / pk) / np.tanh(1.6) * pk  # soft tape saturation
    y = signal.sosfilt(signal.butter(2, 8000, 'lowpass', fs=SR, output='sos'), y, axis=0)  # warm vintage top, no fizz
    e = np.sqrt(np.convolve((y ** 2).mean(1), np.ones(int(0.01 * SR)) / int(0.01 * SR), 'same')) + 1e-9  # 2:1 bus comp
    edb = 20 * np.log10(e); th = np.percentile(edb, 99) - 6; g = 10 ** (-np.clip((edb - th) * 0.5, 0, 8) / 20)
    g = signal.sosfiltfilt(signal.butter(1, 12, 'lowpass', fs=SR, output='sos'), g); return y * g[:, None]
sfx, big = glue(sfx), glue(big)
fx = sfx + big + beds
# ---- hold effects ~11 LU under the voice (measured), then master
Lv = pyln.Meter(SR).integrated_loudness(V); Lf = pyln.Meter(SR).integrated_loudness(fx); trim = (Lv - FX_UNDER_VOICE) - Lf
fx *= 10 ** (trim / 20); sfx *= 10 ** (trim / 20); big *= 10 ** (trim / 20); beds *= 10 ** (trim / 20)
mix = V + fx; n = len(mix); fd = int(0.6 * SR); mix[-fd:] *= (np.linspace(1, 0, fd) ** 2)[:, None]
pre = f'{od}/_pre.wav'; sf.write(pre, mix.astype(np.float32), SR, subtype='FLOAT')
sf.write(f'{od}/stems/voice.wav', V.astype(np.float32), SR, subtype='FLOAT'); sf.write(f'{od}/stems/sfx.wav', (sfx + big).astype(np.float32), SR, subtype='FLOAT'); sf.write(f'{od}/stems/beds.wav', beds.astype(np.float32), SR, subtype='FLOAT')
m = subprocess.run(['ffmpeg', '-hide_banner', '-i', pre, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'], capture_output=True, text=True).stderr
j = json.loads(m[m.rindex('{'):m.rindex('}') + 1])
af = f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true"
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', pre, '-af', af, '-ar', str(SR), '-c:a', 'pcm_s24le', f'{od}/mix.wav'], check=True); os.remove(pre)
print('placed:', dict(sorted(placed.items())), '| silent (camera/muted):', skipped)
print(f'voice {Lv:.1f} LUFS | fx before trim {Lf:.1f} -> trim {trim:+.1f} dB | fx sits {Lv - (Lf + trim):.1f} LU under voice | master -> -14 LUFS')
