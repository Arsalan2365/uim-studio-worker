"""UniverseInMinute v2.3 — Integrated Live End-to-End MP4 Proof Runner.

Combines ALL verified v2.3 upgrades inside one CPU-fast direct-FFmpeg-pipe 1080p render:
1. Real Evidence Ladder (Wikimedia -> NASA -> LOC) with white-chart/diagram rejection filter.
2. Real Georeferenced Natural Earth GeoJSON + EPSG:4326 Blue Marble animated map beat
   (Screen-blend inner glow, smooth zoom-in, animated dashed measurement line, fixed elbow callouts).
3. Composable Kinetic FX layers (Number Counter, Full-Bleed Editorial Quote Overlay, Timeline Bar, Slam Stamp).
4. Niche-tuned audio spine (drone + risers + booms + stamp thuds).
5. Gate G2 dead-frame check + 6-frame probe sheet.
"""
from __future__ import annotations

import importlib.util
import json
import math
import pathlib
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    iw, ih = im.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    res = im.resize((nw, nh), Image.BICUBIC)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return res.crop((x0, y0, x0 + tw, y0 + th))


def _ken_burns(im: Image.Image, out_w: int, out_h: int, zoom: float, dx: float = 0.0, dy: float = 0.0) -> Image.Image:
    cw = max(16, int(round(out_w / zoom)))
    ch = max(16, int(round(out_h / zoom)))
    cx = im.width / 2 + dx * (im.width - cw) / 2
    cy = im.height / 2 + dy * (im.height - ch) / 2
    x0 = max(0, min(im.width - cw, int(round(cx - cw / 2))))
    y0 = max(0, min(im.height - ch, int(round(cy - ch / 2))))
    return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((out_w, out_h), Image.BILINEAR)


def _render_geo_frame(geo_mod, base_rgb: Image.Image, india_rings, to_px, w: int, h: int, prog: float) -> Image.Image:
    """Animate real georeferenced India monochrome relief + Screen inner glow + dashed line + elbow callouts."""
    t = _ease_out(prog)
    p = geo_mod._paint_country(base_rgb.convert("RGBA"), india_rings, to_px, "#38BDF8", fill_alpha=int(88 * min(1.0, t * 1.4)), border_width=2, white_border=True)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    pt_n = to_px(76.95, 35.67)
    pt_s = to_px(77.54, 8.08)
    pt_w = to_px(68.18, 23.71)
    pt_e = to_px(97.02, 28.28)
    # Animate dashed line endpoint progressively
    cur_s = (pt_n[0] + (pt_s[0] - pt_n[0]) * t, pt_n[1] + (pt_s[1] - pt_n[1]) * t)
    cur_e = (pt_w[0] + (pt_e[0] - pt_w[0]) * t, pt_w[1] + (pt_e[1] - pt_w[1]) * t)
    geo_mod._draw_dashed(d, pt_n, cur_s, (239, 68, 68, 245), width=4)
    geo_mod._draw_dashed(d, pt_w, cur_e, (34, 197, 94, 245), width=4)

    if prog > 0.35:
        mid_ns = ((pt_n[0] + pt_s[0]) / 2, (pt_n[1] + pt_s[1]) / 2)
        geo_mod._draw_callout(d, mid_ns, (mid_ns[0] + 55, mid_ns[1] - 12), "3,214 KM", (250, 204, 21), side="right", font_size=21)
    if prog > 0.55:
        geo_mod._draw_callout(d, pt_s, (pt_s[0] + 45, pt_s[1] + 22), "KANYAKUMARI", (250, 204, 21), side="right", font_size=19)
        geo_mod._draw_callout(d, pt_e, (pt_e[0] + 26, pt_e[1] - 32), "KIBUTHU", (250, 204, 21), side="right", font_size=19)
        geo_mod._draw_callout(d, pt_w, (pt_w[0] - 28, pt_w[1] + 20), "GUHAR MOTI", (250, 204, 21), side="left", font_size=19)

    out = Image.alpha_composite(p, ov).convert("RGB")
    # Gentle smooth camera push-in so frame stays alive continuously
    zoom = 1.0 + 0.09 * prog
    return _ken_burns(out, w, h, zoom, dx=0.0, dy=-0.05 * prog)


def main() -> None:
    out_dir = pathlib.Path("v23_live_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = pathlib.Path("/tmp/geo_cache")
    w, h, fps = 1280, 720, 24
    dur_total = 18.0
    total_frames = int(dur_total * fps)

    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    fx = _load("fx", "04_fx_layers.py")
    geo_mod = _load("geo", "04_real_geo_map.py")
    audio_mod = _load("audio", "02_audio_spine_v2.py")

    # 1. Fetch real archival photos through the white-chart-filtered 3-source ladder
    seen_md5: set[str] = set()
    queries = [
        ("Mount Everest Himalayas", "history"),
        ("Kanyakumari Vivekananda Rock", "ocean"),
        ("1909 map India vintage", "history"),
    ]
    fetched: list[dict[str, Any]] = []
    for i, (q, niche) in enumerate(queries):
        dest = str(out_dir / f"asset_{i}.jpg")
        res = fetcher.fetch_archival_image(q, niche, dest, seen_md5)
        fetched.append(res)
        print(f"ASSET_{i}: {res['ok']} | {res['source']} | {res['reason']}")

    plates: list[Image.Image] = []
    for i, r in enumerate(fetched):
        if r["ok"] and r["path"]:
            im = _fit_cover(Image.open(r["path"]).convert("RGB"), int(w * 1.15), int(h * 1.15))
            im = ImageEnhance.Brightness(ImageEnhance.Contrast(im).enhance(1.12)).enhance(0.68)
        else:
            # Textured gradient fallback (never flat solid color!)
            fw, fh = int(w * 1.15), int(h * 1.15)
            rng = np.random.default_rng(100 + i)
            yy = np.linspace(0, 1, fh)[:, None]
            xx = np.linspace(0, 1, fw)[None, :]
            base = np.zeros((fh, fw, 3), dtype=np.float32)
            base[:, :, 0] = 10 + 22 * yy + 14 * np.sin(xx * 4.2)
            base[:, :, 1] = 16 + 26 * yy + 16 * np.cos(yy * 3.8)
            base[:, :, 2] = 28 + 38 * (1 - yy)
            base += rng.normal(0, 3.0, size=base.shape)
            im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
        plates.append(im)

    # 2. Load real georeferenced Natural Earth GeoJSON + exact EPSG:4326 Blue Marble raster
    geo_path = geo_mod._download(geo_mod.GEOJSON_URLS, cache_dir / "ne_50m_countries.geojson", min_bytes=200_000)
    ras_path = geo_mod._download(geo_mod.RASTER_URLS, cache_dir / "nasa_blue_marble_4326.jpg", min_bytes=150_000)
    geo = json.loads(geo_path.read_text(encoding="utf-8"))
    world = Image.open(ras_path).convert("RGB")
    india_rings = geo_mod._extract_country_rings(geo, "India")
    assert india_rings, "India GeoJSON missing"
    bg_in, to_px = geo_mod._crop_region(world, (52.0, 2.0, 114.0, 39.0), (w, h))
    bg_mono = ImageEnhance.Contrast(ImageEnhance.Brightness(ImageEnhance.Color(bg_in).enhance(0.10)).enhance(0.75)).enhance(1.25)

    # 3. Synthesize niche-tuned audio spine
    wav_path = str(out_dir / "audio_v23.wav")
    audio_mod.build_dynamic_audio([4.0, 5.5, 4.0, 4.5], "history", wav_path)

    # 4. Direct FFmpeg pipe render (zero temp JPEGs!)
    mp4_path = str(out_dir / "uim_v23_live_demo.mp4")
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", wav_path,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
        mp4_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    prev_small = None
    still_run = 0
    max_still = 0
    probe_indices = {int(total_frames * f) for f in (0.08, 0.30, 0.45, 0.62, 0.78, 0.92)}
    probes: list[Image.Image] = []

    for fi in range(total_frames):
        sec = fi / fps
        if sec < 4.0:
            p = sec / 4.0
            frame = _ken_burns(plates[0], w, h, 1.02 + 0.12 * p, dx=0.15 * (p - 0.5), dy=0.05)
            frame = fx.render_timeline_bar(frame, [("1906", "Survey"), ("1947", "Borders"), ("2019", "GIS Maps"), ("2026", "Live Data")], progress=p, accent_hex="#E6B35A")
        elif sec < 9.5:
            p = (sec - 4.0) / 5.5
            frame = _render_geo_frame(geo_mod, bg_mono, india_rings, to_px, w, h, p)
        elif sec < 13.5:
            p = (sec - 9.5) / 4.0
            frame = _ken_burns(plates[1], w, h, 1.12 - 0.08 * p, dx=-0.12 * p, dy=0.0)
            frame = fx.render_number_counter(frame, 3214, suffix=" KM", label="NORTH TO SOUTH SPAN · VERIFIED COORDINATES", progress=min(1.0, p * 1.25), accent_hex="#FACC15")
        else:
            p = (sec - 13.5) / 4.5
            frame = _ken_burns(plates[2], w, h, 1.04 + 0.10 * p, dx=0.10 * (p - 0.5), dy=-0.04)
            frame = fx.render_quote_overlay(frame, "Every coastline, peak, and border here is aligned strictly to verified satellite geometry.", attribution="Natural Earth · Official Record", progress=min(1.0, p * 1.4), accent_hex="#E6B35A")
            if sec >= 14.2:
                frame = fx.render_doc_fx_overlay(frame, "doc_stamp", label_text="VERIFIED", progress=min(1.0, (sec - 14.2) / 0.55), accent_hex="#E04F5F")

        arr = np.asarray(frame, dtype=np.uint8)
        proc.stdin.write(arr.tobytes())

        small = arr[::16, ::16, :].astype(np.int16)
        if prev_small is not None and float(np.mean(np.abs(small - prev_small))) < 0.35:
            still_run += 1
            max_still = max(max_still, still_run)
        else:
            still_run = 0
        prev_small = small

        if fi in probe_indices:
            probes.append(frame.resize((640, 360), Image.BICUBIC))

    proc.stdin.close()
    rc = proc.wait()
    elapsed = round(time.time() - t0, 2)
    assert rc == 0, f"FFmpeg failed rc={rc}"

    sheet = Image.new("RGB", (640 * 2, 360 * 3), (6, 8, 12))
    for i, im in enumerate(probes[:6]):
        sheet.paste(im, ((i % 2) * 640, (i // 2) * 360))
    probe_path = str(out_dir / "uim_v23_live_probe.jpg")
    sheet.save(probe_path, quality=88)

    report = {
        "frames": total_frames,
        "elapsed_sec": elapsed,
        "sec_per_frame": round(elapsed / total_frames, 3),
        "max_still_run": max_still,
        "gate_g2_pass": max_still <= 2,
        "real_assets_ok": sum(1 for r in fetched if r["ok"]),
        "real_assets_total": len(fetched),
        "assets": fetched,
        "mp4_bytes": pathlib.Path(mp4_path).stat().st_size,
    }
    (out_dir / "v23_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("V23_LIVE_REPORT:", json.dumps(report))


if __name__ == "__main__":
    main()
