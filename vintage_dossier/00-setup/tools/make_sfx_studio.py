#!/usr/bin/env python3
"""make_sfx_studio.py <outdir> : STUDIO SFX pack v3 (warm: foley low-passed 4-4.5 kHz with extra body, bass-weighted hits) for Vintage Dossier (procedural, no downloads, 48 kHz stereo float).
Design rules (why the old pack sounded harsh): no brick-wall FFT filters (they ring), no raw white noise in the
2-9 kHz 'scratch' band, real IIR filters (scipy), physical resonators for foley, time-varying STFT band sweeps for air
moves, soft saturation for weight, convolution room/hall reverb for space, stereo width + movement."""
import os, sys, numpy as np, soundfile as sf
from scipy import signal
SR = 48000; OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); rng = np.random.default_rng(1982)
T = lambda d: np.arange(int(SR * d)) / SR
def sos(kind, f, order=4): return signal.butter(order, f, btype=kind, fs=SR, output='sos')
def lp(x, f, o=4): return signal.sosfilt(sos('lowpass', f, o), x, axis=0)
def hp(x, f, o=2): return signal.sosfilt(sos('highpass', f, o), x, axis=0)
def bp(x, a, b, o=2): return signal.sosfilt(sos('bandpass', [a, b], o), x, axis=0)
def pink(n):
    w = rng.standard_normal(n); b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]; a = [1, -2.494956002, 2.017265875, -0.522189400]
    y = signal.lfilter(b, a, w); return y / (np.abs(y).max() + 1e-9)
def brown(n): y = np.cumsum(rng.standard_normal(n)); y = hp(y, 20); return y / (np.abs(y).max() + 1e-9)
def reson(n, f, decay, amp=1.0, ph=0.0):  # damped sinusoid (modal resonator)
    t = np.arange(n) / SR; return amp * np.sin(2 * np.pi * f * t + ph) * np.exp(-t / decay)
def env_ad(n, a, d, curve=2.0):
    t = np.arange(n) / SR; e = np.where(t < a, (t / max(a, 1e-6)), np.exp(-(t - a) / d)); return e ** (1 if curve == 1 else 1)
def sat(x, k=1.5): return np.tanh(k * x) / np.tanh(k)
def stft_band(x, centers, bw_oct=1.0, tilt=0.0):
    """time-varying gaussian band-pass (smooth, musical) - centers: array of Hz per STFT frame"""
    f, t, Z = signal.stft(x, SR, nperseg=2048, noverlap=1536)
    c = np.interp(np.linspace(0, 1, Z.shape[1]), np.linspace(0, 1, len(centers)), centers)
    lf = np.log2(np.maximum(f, 20))[:, None]; m = np.exp(-0.5 * ((lf - np.log2(c)[None, :]) / (bw_oct / 2)) ** 2)
    if tilt: m *= (np.maximum(f, 20)[:, None] / 1000.0) ** tilt
    _, y = signal.istft(Z * m, SR, nperseg=2048, noverlap=1536); y = y[:len(x)]; return np.pad(y, (0, len(x) - len(y)))
def make_ir(rt, pre=0.008, bright=6000, width=1.0, er=True):
    n = int(SR * (rt * 1.3 + pre)); t = np.arange(n) / SR; ir = np.zeros((n, 2))
    for ch in range(2):
        nz = rng.standard_normal(n) * np.exp(-6.9 * t / rt)
        nz = lp(nz, bright, 2) * (t > pre)
        # darker tail: blend a low-passed copy that dominates later
        dark = lp(nz, bright * 0.35, 2); w = np.clip(t / rt, 0, 1); nz = nz * (1 - w) + dark * w
        if er:
            for k in range(6): d = int(SR * (pre + 0.004 + rng.random() * 0.03)); nz[d] += (0.6 - k * 0.08) * (1 if rng.random() > 0.5 else -1)
        ir[:, ch] = nz
    ir[:, 1] = ir[:, 0] * (1 - width) + ir[:, 1] * width; return ir / np.sqrt((ir ** 2).sum(axis=0)).max()
ROOM = make_ir(0.35, bright=7000); HALL = make_ir(1.8, pre=0.02, bright=5000); OUTDOOR = make_ir(1.2, pre=0.05, bright=3500, er=False)
def verb(x, ir, wet=0.2):
    st = np.stack([x, x], 1) if x.ndim == 1 else x
    y = np.stack([signal.fftconvolve(st[:, c], ir[:, c])[:len(st)] for c in range(2)], 1)
    y *= np.sqrt((st ** 2).mean() / max(1e-12, (y ** 2).mean()))
    return st * (1 - wet) + y * wet
def pan(x, p):  # p -1..1 (array or scalar), equal-power
    x = x if x.ndim == 1 else x.mean(1); p = np.broadcast_to(p, x.shape); a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1)
def widen(x, ms=9):  # gentle stereo from mono via short decorrelation
    x = x if x.ndim == 1 else x.mean(1); d = int(SR * ms / 1000); r = np.concatenate([np.zeros(d), x[:-d]])
    return np.stack([x * 0.9 + 0.1 * r, 0.75 * x + 0.25 * lp(r, 4000)], 1)
def fade(x, a=0.002, b=0.01):
    n = len(x); fa, fb = int(a * SR), int(b * SR); e = np.ones(n); e[:fa] = np.linspace(0, 1, fa); e[n - fb:] = np.linspace(1, 0, fb)
    return x * (e[:, None] if x.ndim == 2 else e)
def save(name, x, peak_db=-3.0, tail=0.0):
    x = x if x.ndim == 2 else np.stack([x, x], 1)
    if tail: x = np.concatenate([x, np.zeros((int(tail * SR), 2))])
    x = hp(x, 28, 2); x = fade(x); x = x / (np.abs(x).max() + 1e-9) * 10 ** (peak_db / 20)
    sf.write(f'{OUT}/{name}.wav', x.astype(np.float32), SR, subtype='FLOAT')

# ---------------- FOLEY ----------------
for i in range(4):  # typewriter keys: typebar strike + platen thunk + faint metal; return click
    n = int(SR * 0.16); x = np.zeros(n); r = rng.random
    click = lp(bp(rng.standard_normal(int(SR * 0.004)), 1200, 5200), 6500) * np.hanning(int(SR * 0.004)); x[:len(click)] += click * 0.7
    x += reson(n, 170 + 40 * r(), 0.022, 0.9) + reson(n, 410 + 60 * r(), 0.014, 0.6) + reson(n, 980 + 120 * r(), 0.008, 0.35) + reson(n, 2550 + 200 * r(), 0.018, 0.16) + reson(n, 1650 + 150 * r(), 0.01, 0.3)
    d = int(SR * (0.045 + 0.015 * r())); x[d:] += 0.35 * (reson(n - d, 320 + 50 * r(), 0.010) + reson(n - d, 1300, 0.004, 0.3))
    x += reson(n, 120 + 20 * r(), 0.03, 0.8)
    save(f'key{i}', verb(lp(sat(x, 1.3), 4500), ROOM, 0.16), -3)
x = T(1.1); bell = sum(a * np.sin(2 * np.pi * 880 * k * x + 0.3 * k) * np.exp(-x / (0.55 / k ** 0.7)) for k, a in [(1, 1), (2.76, 0.35), (5.4, 0.12)]) * (1 - np.exp(-x / 0.002))
rat = np.zeros_like(x)
for j in range(7): d = int(SR * (0.32 + j * 0.028)); rat[d:d + 1200] += 0.25 * reson(1200, 700 + 30 * j, 0.006)
save('carriage', verb(lp(bell * 0.45 + rat, 4000), ROOM, 0.22), -3)
for i in range(3):  # split-flap card snap
    n = int(SR * 0.09); x = reson(n, 1050 + 150 * i, 0.007, 0.8) + reson(n, 2250 + 200 * i, 0.004, 0.3) + reson(n, 290 + 30 * i, 0.012, 0.7)
    d = int(SR * 0.012); x[d:] += 0.5 * reson(n - d, 820 + 90 * i, 0.006)
    x += reson(n, 180 + 20 * i, 0.02, 0.6)
    save(f'flap{i}', verb(lp(x, 4200), ROOM, 0.14), -3)
x = T(0.75); g = np.abs(signal.resample(rng.standard_normal(60), len(x))) ** 1.5
slide = bp(pink(len(x)), 500, 4200) * g * np.sin(np.pi * np.clip(x / 0.62, 0, 1)) ** 1.5
land = np.zeros_like(x); d = int(SR * 0.6); land[d:] = reson(len(x) - d, 130, 0.03, 1.0) + lp(rng.standard_normal(len(x) - d), 1500) * np.exp(-np.arange(len(x) - d) / SR / 0.012) * 0.5
save('paper', verb(pan(lp(slide * 1.5 + land * 0.6, 7000), np.linspace(-0.4, 0.3, len(x))), ROOM, 0.15), -3)
x = T(0.55); strokes = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 5.5 * x)) ** 0.7
save('pen', verb(lp(bp(pink(len(x)), 700, 2800) * strokes * np.sin(np.pi * x / 0.55) ** 0.8, 3800), ROOM, 0.1), -3)
x = T(0.9); f = 150 * np.exp(-x * 18) + 68; th = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 0.07)
knock = reson(len(x), 230, 0.035, 0.6) + reson(len(x), 520, 0.02, 0.35); slap = lp(rng.standard_normal(len(x)), 2500) * np.exp(-x / 0.012) * 0.5
save('stamp', verb(sat(th + knock + slap, 1.6), ROOM, 0.22), -2)
x = T(0.14); save('pin', verb(reson(len(x), 1900, 0.006, 0.6) + reson(len(x), 380, 0.015, 0.8), ROOM, 0.12), -3)
x = T(0.06); save('clock', verb(reson(len(x), 2100, 0.004, 0.5) + reson(len(x), 880, 0.009, 0.8) + reson(len(x), 310, 0.012, 0.4), ROOM, 0.15), -3)
x = T(0.05); save('tick', lp(reson(len(x), 1500, 0.004, 0.6) + reson(len(x), 520, 0.007, 0.7), 5000), -3)
x = T(0.9); save('beep', verb((np.sin(2 * np.pi * 1318.5 * x) + 0.3 * np.sin(2 * np.pi * 2637 * x) * np.exp(-x / 0.08)) * np.exp(-x / 0.22) * (1 - np.exp(-x / 0.003)), HALL, 0.3), -3)
x = T(0.7)
f0 = 520 + 120 * np.sin(2 * np.pi * 3 * x) + 30 * rng.standard_normal(len(x)).cumsum() / np.sqrt(len(x)); saw = signal.sawtooth(2 * np.pi * np.cumsum(f0) / SR)
save('string', verb(bp(saw, 350, 1600) * np.sin(np.pi * x / 0.7) ** 2 * 0.6, ROOM, 0.15), -3)

# ---------------- CINEMATIC ----------------
def whoosh(d, f0, f1, f2, panfrom, panto, bw=1.1, rumble=0.25):
    x = T(d); n = len(x); u = x / d; c = np.exp(np.interp(u, [0, 0.55, 1], np.log([f0, f1, f2])))
    air = stft_band(pink(n), c, bw); air *= np.sin(np.pi * u) ** 2.2 / (np.abs(air).max() + 1e-9)
    low = lp(brown(n), 160) * np.sin(np.pi * u) ** 2 * rumble
    return verb(pan(lp(air + low, 7500), np.linspace(panfrom, panto, n)), HALL, 0.18)
save('whoosh', whoosh(0.95, 260, 1300, 320, -0.6, 0.6))
save('whip', whoosh(0.5, 420, 2300, 520, 0.7, -0.7, bw=0.9, rumble=0.15))
x = T(2.0); f = 30 + 34 * np.exp(-x * 2.6); s1 = np.sin(2 * np.pi * np.cumsum(f) / SR); sub = sat((s1 + 0.18 * np.sin(4 * np.pi * np.cumsum(f) / SR)) * np.exp(-x / 0.75) * (1 - np.exp(-x / 0.004)), 1.4)
save('sub', widen(lp(sub, 180), 3), -1)
x = T(1.7); u = x / 1.7; air = stft_band(pink(len(x)), np.exp(np.interp(u, [0, 1], np.log([300, 5200]))), 1.4) * u ** 2.4
tones = sum(np.sin(2 * np.pi * np.cumsum(f * (1 + u)) / SR + k) for k, f in enumerate([110, 110.7, 165.2, 220.4])) / 4 * u ** 2 * (0.6 + 0.4 * np.sin(2 * np.pi * (3 + 9 * u) * x))
save('riser', verb(widen(lp(air / (np.abs(air).max() + 1e-9) + 0.5 * tones, 9000)), HALL, 0.3), -3)
imp = np.zeros(int(SR * 1.2)); imp[0] = 1; tailn = lp(rng.standard_normal(len(imp)) * np.exp(-np.arange(len(imp)) / SR / 0.05), 5000)
rev = verb(tailn, HALL, 1.0)[: int(SR * 1.0)]; rev = rev[::-1] * np.linspace(0, 1, len(rev))[:, None] ** 0.5
save('flash', lp(rev, 7000), -3)
def explosion(d, big=1.0, dist=0.0):
    x = T(d); n = len(x)
    f = 26 + 30 * np.exp(-x * 4); boom = sat(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / (1.1 * big)) * (1 - np.exp(-x / 0.003)), 1.8)
    punch = lp(rng.standard_normal(n), 1100) * np.exp(-x / 0.07) * 1.2 + reson(n, 85, 0.09, 0.9)
    crack = bp(rng.standard_normal(n), 700, 2800) * np.exp(-x / 0.018) * 0.25 * (1 - dist)
    rumble = lp(brown(n), 380) * np.exp(-x / (1.6 * big)) * (0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 2.3 * x))) * 0.9
    deb = np.zeros(n)
    for k in range(int(55 * big)):
        a = int(SR * (0.05 + rng.random() ** 1.7 * 1.6)); L = 400
        if a + L < n: deb[a:a + L] += reson(L, 1800 + 2600 * rng.random(), 0.004, rng.random() * 0.25) * np.exp(-a / SR * 1.2)
    y = boom * 1.3 + punch + crack + rumble * 1.2 + lp(deb, 3500) * 0.6 * (1 - dist)
    if dist: y = lp(y, 600 + 2000 * (1 - dist))
    return verb(widen(y, 11), HALL, 0.32 + 0.25 * dist)
save('impact', explosion(3.6, 1.0), -0.5)
save('boom', explosion(3.2, 1.1, dist=0.7), -1)
save('burst', explosion(1.3, 0.45, dist=0.2), -2)
x = T(1.3); u = x / 1.3; save('ink', verb(widen(lp(pink(len(x)), 700) * np.sin(np.pi * u) ** 2 * 0.7 + 0.35 * np.sin(2 * np.pi * 110 * x) * np.sin(np.pi * u) ** 3 + 0.2 * np.sin(2 * np.pi * 164.8 * x) * np.sin(np.pi * u) ** 4), HALL, 0.35), -3)

# ---------------- VEHICLES / WEAPONS ----------------
x = T(3.2); n = len(x); u = x / 3.2; dop = np.tanh((0.48 - u) * 5)
roar = stft_band(pink(n), 900 * 2 ** (0.9 * dop), 2.4, tilt=-0.3); roar /= np.abs(roar).max() + 1e-9
whine = 0.08 * np.sin(2 * np.pi * np.cumsum(2300 * 2 ** (0.25 * dop)) / SR)
amp = np.exp(-((u - 0.48) / 0.2) ** 2)
save('jet', verb(pan(lp((roar + 0.5 * whine + 1.0 * lp(brown(n), 200)) * amp, 5000), np.linspace(-0.85, 0.85, n)), OUTDOOR, 0.3), -2)
x = T(1.5); n = len(x); u = x / 1.5
ign = sat(np.sin(2 * np.pi * np.cumsum(90 * np.exp(-x * 10) + 45) / SR) * np.exp(-x / 0.08), 1.6) * 0.9
roar = stft_band(pink(n), np.exp(np.interp(u, [0, 1], np.log([1100, 500]))), 1.8); roar = roar / (np.abs(roar).max() + 1e-9) * (1 - np.exp(-x / 0.02)) * np.exp(-u * 1.6)
crk = np.zeros(n)
for k in range(140): a = int(SR * rng.random() * 1.2); crk[a:a + 200] += reson(200, 1200 + 2000 * rng.random(), 0.002, rng.random() * 0.3) * (1 - a / n)
save('missile', verb(pan(lp(1.4 * ign + roar + 0.5 * lp(crk, 3500), 4500), np.linspace(-0.5, 0.6, n)), OUTDOOR, 0.25), -2)
x = T(3.2); n = len(x); u = x / 3.2; chop = (0.5 + 0.5 * np.cos(2 * np.pi * 15.5 * x)) ** 6
slap = lp(rng.standard_normal(n), 650) * chop + 0.6 * np.sin(2 * np.pi * 31 * x) * chop
turb = 0.05 * bp(rng.standard_normal(n), 3000, 3600); amp = np.exp(-((u - 0.5) / 0.32) ** 2)
save('rotor', verb(pan(lp((slap + turb) * amp, 5000), np.linspace(0.8, -0.6, n)), OUTDOOR, 0.3), -3)
x = T(2.8); n = len(x); env = np.clip(x / 0.18, 0, 1) * np.clip((2.8 - x) / 0.9, 0, 1); vib = 1 + 0.004 * np.sin(2 * np.pi * 5 * x)
hn = sum(a * np.sin(2 * np.pi * 73 * k * np.cumsum(vib) / SR) for k, a in [(1, 1), (2, 0.7), (3, 0.5), (4, 0.35), (5, 0.25), (6, 0.15)])
hn = bp(hn, 120, 1100) + 0.4 * lp(hn, 300)
save('horn', verb(widen(lp(sat(hn * env, 1.3), 1600)), OUTDOOR, 0.45), -3)
x = T(1.3); g = np.zeros(len(x))
for a, L, fa, fb in [(0.05, 0.32, 1500, 950), (0.5, 0.38, 1650, 900)]:
    i0 = int(a * SR); m = np.arange(int(L * SR)) / SR; f = fb + (fa - fb) * np.exp(-m / (L * 0.35)); ph = 2 * np.pi * np.cumsum(f) / SR
    v = sum(np.sin(k * ph) * w for k, w in [(1, 1), (2, 0.5), (3, 0.3), (4, 0.12)]) * np.sin(np.pi * m / L) ** 1.2 * (1 + 0.25 * np.sin(2 * np.pi * 28 * m))
    g[i0:i0 + len(v)] += lp(bp(v, 500, 3500), 3200)
save('gull', verb(pan(g, 0.35), OUTDOOR, 0.35), -3)

# ---------------- BEDS (long, no loop seams) ----------------
x = T(32.0); n = len(x)
def drone_ch(seed):
    r = np.random.default_rng(seed); y = np.zeros(n)
    for f, a in [(55, 1), (55.25 + r.random() * 0.2, 0.8), (82.4, 0.45), (110.3, 0.3), (41.2, 0.5)]:
        y += a * signal.sawtooth(2 * np.pi * f * x + r.random() * 6) if f > 50 else a * np.sin(2 * np.pi * f * x)
    y = lp(y, 260, 4) * (0.8 + 0.2 * np.sin(2 * np.pi * x / 11 + seed))
    return y + 0.15 * lp(pink(n), 900) * (0.6 + 0.4 * np.sin(2 * np.pi * x / 7 + seed))
dr = np.stack([drone_ch(1), drone_ch(2)], 1); dr *= np.clip(x / 2.5, 0, 1)[:, None]
save('drone', dr, -6)
cl = np.zeros(n); step = int(SR / 24)
for i in range(0, n - 800, step): cl[i:i + 800] += reson(800, 1400 + 200 * rng.random(), 0.003, 0.5) + reson(800, 420, 0.006, 0.4)
pr = lp(cl, 3000) * 0.5 + 0.25 * np.sin(2 * np.pi * 100 * x) + 0.2 * lp(brown(n), 300)
save('projector', widen(pr, 7), -6)
x = T(8.0); n = len(x); sw = np.zeros(n)
for k in range(5): c = 0.8 + k * 1.6 + rng.random() * 0.6; sw += np.exp(-((x - c) / 0.7) ** 2)
sea_l = lp(pink(n), 1000) * (0.35 + sw) + 0.2 * bp(pink(n), 1200, 3500) * sw ** 2
sea_r = lp(pink(n), 1000) * (0.35 + np.roll(sw, int(SR * 0.4))) + 0.2 * bp(pink(n), 1200, 3500) * np.roll(sw, int(SR * 0.4)) ** 2
save('sea', np.stack([sea_l, sea_r], 1) + 0.3 * widen(lp(brown(n), 150)), -4)

# ---------------- BATCH 2: 32 PURE-CODE ARCHIVAL FOLEY VARIATIONS (33 -> 65) ----------------
for i in range(3):  # archival page turns
    x = T(0.55); u = x / 0.55
    g = np.abs(signal.resample(rng.standard_normal(42), len(x))) ** 1.3
    rustle = bp(pink(len(x)), 450 + i * 80, 3600) * g * np.sin(np.pi * u) ** 1.8
    save(f'page_turn{i}', verb(pan(lp(rustle * 1.4, 4600), np.linspace(-0.35 + i * 0.1, 0.35, len(x))), ROOM, 0.14), -3)
for i in range(2):  # wooden desk drawer slides
    x = T(0.85); u = x / 0.85
    rum = lp(brown(len(x)), 260 + i * 40) * np.sin(np.pi * u) ** 1.4 * 0.9
    scrape = bp(pink(len(x)), 320, 1200) * np.sin(np.pi * u) ** 2 * 0.4
    d = int(SR * 0.72); th = np.zeros_like(x); th[d:] = reson(len(x) - d, 115 + i * 18, 0.035, 0.9)
    save(f'drawer{i}', verb(lp(sat(rum + scrape + th, 1.3), 3800), ROOM, 0.18), -3)
for i in range(2):  # manila folder slap on desk
    x = T(0.32)
    sl = lp(pink(len(x)), 2400) * np.exp(-x / 0.018) * 0.85 + reson(len(x), 145 + i * 25, 0.028, 0.9) + reson(len(x), 360 + i * 40, 0.016, 0.45)
    save(f'folder{i}', verb(lp(sat(sl, 1.4), 4000), ROOM, 0.16), -2.5)
for i in range(2):  # brass paperclip / binder snap
    n = int(SR * 0.11); c = reson(n, 1750 + i * 240, 0.005, 0.7) + reson(n, 3100 + i * 180, 0.003, 0.3) + reson(n, 480 + i * 60, 0.009, 0.5)
    save(f'clip{i}', verb(lp(c, 4500), ROOM, 0.12), -3)
for i in range(2):  # wooden ruler knock on desk
    n = int(SR * 0.18); k = reson(n, 290 + i * 45, 0.018, 0.9) + reson(n, 690 + i * 80, 0.010, 0.5) + reson(n, 1280, 0.006, 0.25)
    save(f'ruler{i}', verb(lp(k, 4200), ROOM, 0.16), -3)
for i in range(2):  # heavy wax seal embossing press
    x = T(0.55); th = reson(len(x), 128 + i * 16, 0.055, 1.0) + reson(len(x), 310 + i * 30, 0.025, 0.5)
    cr = bp(pink(len(x)), 500, 2200) * np.exp(-x / 0.022) * 0.45
    save(f'seal_press{i}', verb(lp(sat(th + cr, 1.5), 3800), ROOM, 0.2), -2.5)
for i in range(3):  # vintage telegraph relay clicks
    n = int(SR * 0.09); t1 = reson(n, 1480 + i * 140, 0.004, 0.75) + reson(n, 460 + i * 45, 0.008, 0.6)
    d = int(SR * (0.032 + i * 0.008)); t1[d:] += 0.45 * reson(n - d, 1180 + i * 90, 0.004)
    save(f'telegraph{i}', verb(lp(t1, 4400), ROOM, 0.12), -3)
for i in range(3):  # mechanical film camera shutter
    n = int(SR * 0.20); s1 = lp(bp(rng.standard_normal(int(SR * 0.008)), 900, 4200), 4500) * np.hanning(int(SR * 0.008))
    y = np.zeros(n); y[:len(s1)] += s1 * 0.9; y += reson(n, 380 + i * 40, 0.012, 0.7) + reson(n, 1520 + i * 110, 0.006, 0.45)
    d = int(SR * (0.065 + i * 0.012)); y[d:] += 0.6 * reson(n - d, 290 + i * 25, 0.014) + 0.35 * reson(n - d, 1240, 0.005)
    save(f'camera_shutter{i}', verb(lp(sat(y, 1.3), 4500), ROOM, 0.15), -2.5)
for i in range(2):  # microfilm / tape reel click
    n = int(SR * 0.12); y = reson(n, 640 + i * 90, 0.008, 0.75) + reson(n, 1850 + i * 130, 0.004, 0.35)
    save(f'reel_click{i}', verb(lp(y, 4200), ROOM, 0.14), -3)
for i in range(3):  # chalkboard / war-table chalk stroke
    x = T(0.42); st = 0.5 + 0.5 * np.abs(np.sin(2 * np.pi * (4.5 + i * 1.1) * x))
    y = bp(pink(len(x)), 900 + i * 120, 3400) * st * np.sin(np.pi * x / 0.42) ** 0.9
    save(f'chalk{i}', verb(lp(y, 4100), ROOM, 0.1), -3.5)
for i in range(2):  # brass compass divider tap
    n = int(SR * 0.12); y = reson(n, 2200 + i * 280, 0.006, 0.6) + reson(n, 780 + i * 90, 0.010, 0.7)
    save(f'compass_tick{i}', verb(lp(y, 4500), ROOM, 0.14), -3)
for i in range(2):  # muted archive desk service bell
    x = T(1.1); f0 = 1046.5 if i == 0 else 1174.7
    b = (np.sin(2 * np.pi * f0 * x) + 0.28 * np.sin(2 * np.pi * f0 * 2.71 * x) * np.exp(-x / 0.12)) * np.exp(-x / 0.38) * (1 - np.exp(-x / 0.002))
    save(f'bell_desk{i}', verb(lp(b, 4200), ROOM, 0.24), -4)
for i in range(2):  # thick leather-bound book drop
    x = T(0.45); y = reson(len(x), 96 + i * 18, 0.055, 1.0) + reson(len(x), 210 + i * 28, 0.028, 0.6) + lp(pink(len(x)), 1600) * np.exp(-x / 0.02) * 0.55
    save(f'thud_book{i}', verb(lp(sat(y, 1.45), 3500), ROOM, 0.2), -2)
for i in range(2):  # rapid graphite pencil underline
    x = T(0.32); y = bp(pink(len(x)), 650, 2900) * np.sin(np.pi * x / 0.32) ** 0.75 * (0.65 + 0.35 * np.sin(2 * np.pi * (9 + i * 2) * x))
    save(f'pencil_scribble{i}', verb(lp(y, 3800), ROOM, 0.1), -3.5)
for i in range(2):  # mechanical typewriter carriage return zip
    x = T(0.48); u = x / 0.48
    zip_s = bp(pink(len(x)), 700, 3200) * np.sin(np.pi * u) ** 1.4 * 0.6
    stop = np.zeros_like(x); d = int(SR * 0.36); stop[d:] = reson(len(x) - d, 195 + i * 25, 0.025, 0.9) + reson(len(x) - d, 880, 0.009, 0.45)
    save(f'type_return{i}', verb(lp(sat(zip_s + stop, 1.3), 4200), ROOM, 0.18), -3)
for i in range(2):  # wooden match strike
    x = T(0.35); fl = bp(pink(len(x)), 800, 3800) * np.exp(-((x - 0.12) / 0.045) ** 2) * 0.85
    tail_f = lp(pink(len(x)), 1200) * (x > 0.13) * np.exp(-(x - 0.13) / 0.11) * 0.4
    save(f'match_strike{i}', verb(lp(fl + tail_f, 4400), ROOM, 0.12), -3)
x = T(0.28); save('wood_knock', verb(lp(sat(reson(len(x), 185, 0.028, 1.0) + reson(len(x), 430, 0.014, 0.55) + reson(len(x), 920, 0.007, 0.25), 1.35), 4000), ROOM, 0.18), -2.5)

print('studio sfx ok:', len(os.listdir(OUT)), 'files')
