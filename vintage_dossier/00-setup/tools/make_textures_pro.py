#!/usr/bin/env python3
"""make_textures_pro.py <public_dir> [--seed N] [--desk-dark R,G,B --desk-light R,G,B] : large desk (theme colours) (for big worlds) + fibrous paper. Procedural, no downloads."""
import os, argparse, numpy as np
from PIL import Image, ImageFilter
ap = argparse.ArgumentParser(); ap.add_argument('pub'); ap.add_argument('--seed', type=int, default=7)
ap.add_argument('--desk-dark', default='13,10,8'); ap.add_argument('--desk-light', default='58,45,34')  # theme colours (variety.tsx THEMES)
a = ap.parse_args()
rng = np.random.default_rng(a.seed); os.makedirs(a.pub, exist_ok=True)
def fbm(w, h, octaves=6, base=4, gain=0.55):
    out = np.zeros((h, w), np.float32); amp = 1; tot = 0
    for o in range(octaves):
        n = base * 2 ** o; g = rng.random((n + 1, int(n * w / h) + 2)).astype(np.float32)
        out += amp * np.asarray(Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255; tot += amp; amp *= gain
    out /= tot; return (out - out.min()) / (out.max() - out.min())
# desk: dark walnut-ish mottled with long grain streaks and fine scratches
W, H = 3600, 2700
m = fbm(W, H, 7, 3) ** 1.25
grain = np.asarray(Image.fromarray((rng.random((H // 6, 40)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), np.float32) / 255
v = 0.72 * m + 0.28 * grain
dark, light = np.array([int(v) for v in a.desk_dark.split(',')]), np.array([int(v) for v in a.desk_light.split(',')])
img = (dark * (1 - v[..., None]) + light * v[..., None])
sc = Image.new('L', (W, H), 0); px = sc.load()
from PIL import ImageDraw
d = ImageDraw.Draw(sc)
for i in range(260):
    x, y = rng.random() * W, rng.random() * H; ang = rng.normal(0.1, 0.5); ln = rng.random() * 220 + 30
    d.line([x, y, x + np.cos(ang) * ln, y + np.sin(ang) * ln], fill=int(rng.random() * 40 + 15), width=1)
s = np.asarray(sc.filter(ImageFilter.GaussianBlur(0.6)), np.float32)[..., None] / 255
img = np.clip(img + s * 30, 0, 255).astype(np.uint8)
Image.fromarray(img).save(f'{a.pub}/desk_big.jpg', quality=90)
# paper with fibres and foxing
P = 1400; base = fbm(P, P, 6, 5)
fib = Image.new('L', (P, P), 0); d = ImageDraw.Draw(fib)
for i in range(1800):
    x, y = rng.random() * P, rng.random() * P; ang = rng.random() * np.pi; ln = rng.random() * 18 + 4
    d.line([x, y, x + np.cos(ang) * ln, y + np.sin(ang) * ln], fill=int(rng.random() * 60 + 30), width=1)
fib = np.asarray(fib.filter(ImageFilter.GaussianBlur(0.5)), np.float32) / 255
fox = (fbm(P, P, 4, 8) > 0.78).astype(np.float32) * fbm(P, P, 3, 20)
v = base * 0.8 + 0.2
col = np.array([200, 186, 156]) * (1 - v[..., None]) + np.array([240, 231, 210]) * v[..., None]
col -= fib[..., None] * np.array([28, 30, 34]); col -= fox[..., None] * np.array([30, 52, 80])
Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).save(f'{a.pub}/paper_fiber.jpg', quality=92)
print('pro textures ok')
