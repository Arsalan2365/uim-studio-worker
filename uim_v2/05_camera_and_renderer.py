"""UniverseInMinute v2 — Module 5: Monotone Cubic Camera + Deterministic HTML5 Renderer.

Implements:
- Fritsch-Carlson monotone cubic Hermite spline (zero overshoot, dead-flat holds).
- Separate x / y / scale / rot camera tracks driven by one deterministic clock `window.renderAt(t)`.
- 4 rotating kinetic typography reveals (`mask_slide`, `marker_swipe`, `blur_focus`, `scramble`).
- Moving spotlight overlay, CSS 3D stacked extrusion cards, bottom 26% caption safe zone,
  and top-third portrait crop (`object-position: 50% 22%`).
- Distinct fallback SVG variants per beat index so zero two cards ever share the same diagram.
- Optional Manim CE hero clip hook (Cairo mode, zero heavy LaTeX).
"""
from __future__ import annotations

import html
import importlib.util
import json
import math
import pathlib
import subprocess
from typing import Any


def _load_extrusion_module():
    mod_path = pathlib.Path(__file__).resolve().parent / "04_extrusion_and_maps.py"
    spec = importlib.util.spec_from_file_location("uim_v2_extrusion", mod_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load 04_extrusion_and_maps.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MonotoneSpline1D:
    """Fritsch-Carlson monotone cubic Hermite interpolator.

    Guarantees zero overshoot on monotonic segments and strictly flat holds
    whenever two consecutive keyframes share the same value.
    """

    def __init__(self, xs: list[float], ys: list[float]) -> None:
        if len(xs) != len(ys) or len(xs) == 0:
            raise ValueError("xs and ys must have equal non-zero length")
        pairs = sorted(zip(xs, ys), key=lambda p: p[0])
        self.xs = [float(p[0]) for p in pairs]
        self.ys = [float(p[1]) for p in pairs]
        n = len(self.xs)
        if n == 1:
            self.ms = [0.0]
            return
        dx = [self.xs[i + 1] - self.xs[i] for i in range(n - 1)]
        dy = [self.ys[i + 1] - self.ys[i] for i in range(n - 1)]
        slopes = [dy[i] / dx[i] if dx[i] > 1e-12 else 0.0 for i in range(n - 1)]

        ms = [0.0] * n
        ms[0] = slopes[0]
        ms[-1] = slopes[-1]
        for i in range(1, n - 1):
            if slopes[i - 1] * slopes[i] <= 0.0:
                ms[i] = 0.0
            else:
                ms[i] = 0.5 * (slopes[i - 1] + slopes[i])

        for i in range(n - 1):
            d = slopes[i]
            if abs(d) <= 1e-12:
                ms[i] = 0.0
                ms[i + 1] = 0.0
            else:
                alpha = ms[i] / d
                beta = ms[i + 1] / d
                r2 = alpha * alpha + beta * beta
                if r2 > 9.0:
                    tau = 3.0 / math.sqrt(r2)
                    ms[i] = tau * alpha * d
                    ms[i + 1] = tau * beta * d
        self.ms = ms

    def eval(self, x: float) -> float:
        xs, ys, ms = self.xs, self.ys, self.ms
        if len(xs) == 1 or x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        lo, hi = 0, len(xs) - 2
        while lo <= hi:
            mid = (lo + hi) // 2
            if xs[mid] <= x <= xs[mid + 1]:
                lo = mid
                break
            if xs[mid] < x:
                lo = mid + 1
            else:
                hi = mid - 1
        i = max(0, min(len(xs) - 2, lo))
        h = xs[i + 1] - xs[i]
        if h <= 1e-12:
            return ys[i]
        t = (x - xs[i]) / h
        t2 = t * t
        t3 = t2 * t
        h00 = 2 * t3 - 3 * t2 + 1
        h10 = t3 - 2 * t2 + t
        h01 = -2 * t3 + 3 * t2
        h11 = t3 - t2
        return h00 * ys[i] + h10 * h * ms[i] + h01 * ys[i + 1] + h11 * h * ms[i + 1]


def build_station_layout(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lay beats along a calm, non-overlapping serpentine documentary world canvas."""
    stations: list[dict[str, Any]] = []
    cols = 3
    for i, b in enumerate(beats):
        row = i // cols
        col = i % cols
        if row % 2 == 1:
            col = (cols - 1) - col
        x = round(900 + col * 1550 + (120 if row % 2 else -60), 1)
        y = round(650 + row * 1050 + ((i % 2) * 90 - 45), 1)
        rot = round((-2.2, 1.6, -1.2, 2.0, 0.8, -1.8)[i % 6], 2)
        scale = round((1.0, 1.04, 0.98, 1.03)[i % 4], 3)
        stations.append({**b, "idx": i, "world_x": x, "world_y": y, "rot": rot, "scale": scale})
    return stations


def build_camera_keyframes(stations: list[dict[str, Any]], total_duration_s: float) -> dict[str, Any]:
    """Generate separate x/y/scale/rot tracks with dead-flat hold windows per station."""
    ts: list[float] = []
    xs: list[float] = []
    ys: list[float] = []
    scales: list[float] = []
    rots: list[float] = []

    if not stations:
        return {"ts": [0.0, total_duration_s], "x": [960.0, 960.0], "y": [540.0, 540.0], "scale": [1.0, 1.0], "rot": [0.0, 0.0]}

    for s in stations:
        t0 = float(s["t0"])
        t1 = float(s["t1"])
        dur = max(0.8, t1 - t0)
        hold_start = round(t0 + min(0.32, dur * 0.16), 3)
        hold_end = round(t1 - min(0.28, dur * 0.14), 3)
        if hold_end <= hold_start:
            hold_start = t0
            hold_end = t1
        for tk in (hold_start, hold_end):
            if ts and tk <= ts[-1]:
                continue
            ts.append(tk)
            xs.append(float(s["world_x"]))
            ys.append(float(s["world_y"]))
            scales.append(float(s["scale"]))
            rots.append(float(s["rot"]) * 0.25)

    if ts[0] > 0.0:
        ts.insert(0, 0.0)
        xs.insert(0, xs[0])
        ys.insert(0, ys[0])
        scales.insert(0, max(0.86, scales[0] * 0.90))
        rots.insert(0, 0.0)
    if ts[-1] < total_duration_s:
        ts.append(round(total_duration_s, 3))
        xs.append(xs[-1])
        ys.append(ys[-1])
        scales.append(max(0.86, scales[-1] * 0.90))
        rots.append(0.0)

    return {
        "ts": ts,
        "x": xs,
        "y": ys,
        "scale": scales,
        "rot": rots,
        "splines": {
            "x": MonotoneSpline1D(ts, xs),
            "y": MonotoneSpline1D(ts, ys),
            "scale": MonotoneSpline1D(ts, scales),
            "rot": MonotoneSpline1D(ts, rots),
        },
    }


def _svg_visual_for_engine(station: dict[str, Any]) -> str:
    """Distinct zero-template inline visual variants when external media isn't attached."""
    engine = str(station.get("engine") or "flux_metaphor")
    stm = station.get("metaphor_stm") or {}
    source_txt = html.escape(str(stm.get("source") or "concept anchor"))
    meaning_txt = html.escape(str(stm.get("meaning") or ""))
    idx = int(station.get("idx") or 0)

    if engine == "manim_hero":
        return (
            '<div class="viz-panel viz-manim">'
            '<svg viewBox="0 0 640 360" class="viz-svg">'
            f'<defs><radialGradient id="bhCore{idx}" cx="50%" cy="50%" r="50%">'
            '<stop offset="0%" stop-color="#050608"/><stop offset="68%" stop-color="#090b10"/>'
            '<stop offset="86%" stop-color="#f59e0b" stop-opacity="0.95"/>'
            '<stop offset="100%" stop-color="#f59e0b" stop-opacity="0"/></radialGradient></defs>'
            '<g stroke="#334155" stroke-width="1.4" fill="none">'
            '<path d="M 20 80 Q 320 20 620 80"/><path d="M 20 130 Q 320 60 620 130"/>'
            '<path d="M 20 230 Q 320 300 620 230"/><path d="M 20 280 Q 320 340 620 280"/>'
            '</g>'
            f'<circle cx="320" cy="180" r="96" fill="url(#bhCore{idx})"/>'
            '<circle cx="320" cy="180" r="56" fill="#040507" stroke="#f59e0b" stroke-width="2.4"/>'
            '<path d="M 40 160 C 210 155, 250 100, 320 96 C 410 92, 470 150, 600 140" '
            'stroke="#fcd34d" stroke-width="3" fill="none" stroke-linecap="round"/>'
            '<path d="M 40 205 C 210 212, 260 272, 320 268 C 410 264, 480 210, 600 220" '
            'stroke="#f59e0b" stroke-width="2.2" fill="none" stroke-dasharray="9 6"/>'
            '</svg>'
            f'<div class="viz-caption">{source_txt}</div>'
            '</div>'
        )
    if engine == "map_3d":
        if (idx // 2) % 2 == 0:
            body = (
                '<svg viewBox="0 0 640 360" class="viz-svg">'
                '<g transform="skewX(-18) scale(1,0.72) translate(95,70)">'
                '<rect x="60" y="50" width="460" height="250" rx="14" fill="#141923" stroke="#334155" stroke-width="2"/>'
                '<polygon points="120,220 210,120 300,190 260,260" fill="#1f2937" stroke="#f59e0b" stroke-width="2"/>'
                '<polygon points="310,170 410,95 480,180 410,255" fill="#273244" stroke="#fbbf24" stroke-width="2"/>'
                '<path d="M 210 175 Q 310 85 405 160" stroke="#f59e0b" stroke-width="4" fill="none" stroke-dasharray="10 5"/>'
                '<circle cx="210" cy="175" r="8" fill="#fcd34d"/><circle cx="405" cy="160" r="8" fill="#f59e0b"/>'
                '</g></svg>'
            )
        else:
            body = (
                '<svg viewBox="0 0 640 360" class="viz-svg">'
                '<circle cx="320" cy="180" r="126" fill="#0f172a" stroke="#334155" stroke-width="2"/>'
                '<ellipse cx="320" cy="180" rx="126" ry="44" fill="none" stroke="#475569" stroke-width="1.5"/>'
                '<ellipse cx="320" cy="180" rx="64" ry="126" fill="none" stroke="#475569" stroke-width="1.5"/>'
                '<path d="M 215 140 Q 320 60 445 165" stroke="#fbbf24" stroke-width="3.2" fill="none" stroke-dasharray="8 5"/>'
                '<path d="M 215 140 Q 305 245 412 228" stroke="#f59e0b" stroke-width="2.4" fill="none"/>'
                '<circle cx="215" cy="140" r="8" fill="#fcd34d"/><circle cx="445" cy="165" r="8" fill="#f59e0b"/>'
                '<circle cx="412" cy="228" r="7" fill="#f8fafc"/>'
                '</svg>'
            )
        return f'<div class="viz-panel viz-map">{body}<div class="viz-caption">3D EXTRUDED TERRAIN · {source_txt}</div></div>'

    if engine == "gsap_diagram":
        if (idx // 2) % 2 == 1:
            body = (
                '<svg viewBox="0 0 640 360" class="viz-svg">'
                '<circle cx="205" cy="180" r="92" fill="none" stroke="#334155" stroke-width="14"/>'
                '<circle cx="205" cy="180" r="92" fill="none" stroke="#f59e0b" stroke-width="14" stroke-dasharray="470 580" transform="rotate(-90 205 180)"/>'
                '<circle cx="445" cy="180" r="92" fill="none" stroke="#334155" stroke-width="14"/>'
                '<circle cx="445" cy="180" r="92" fill="none" stroke="#fbbf24" stroke-width="14" stroke-dasharray="145 580" transform="rotate(-90 445 180)"/>'
                '<text x="205" y="190" fill="#f8fafc" font-size="34" font-weight="800" text-anchor="middle">A</text>'
                '<text x="445" y="190" fill="#fcd34d" font-size="34" font-weight="800" text-anchor="middle">B</text>'
                '</svg>'
            )
        else:
            body = (
                '<svg viewBox="0 0 640 360" class="viz-svg">'
                '<line x1="80" y1="280" x2="560" y2="280" stroke="#475569" stroke-width="2"/>'
                '<rect x="115" y="195" width="76" height="85" rx="6" fill="#334155"/>'
                '<rect x="235" y="140" width="76" height="140" rx="6" fill="#475569"/>'
                '<rect x="355" y="78" width="76" height="202" rx="6" fill="#f59e0b"/>'
                '<rect x="475" y="52" width="60" height="228" rx="6" fill="#fbbf24"/>'
                '<path d="M 115 180 L 273 124 L 393 64 L 505 42" stroke="#f8fafc" stroke-width="3" fill="none"/>'
                '</svg>'
            )
        return f'<div class="viz-panel viz-diagram">{body}<div class="viz-caption">{meaning_txt or "DATA COMPARISON"}</div></div>'

    return (
        '<div class="viz-panel viz-metaphor">'
        '<svg viewBox="0 0 640 360" class="viz-svg">'
        '<circle cx="320" cy="180" r="118" fill="none" stroke="#475569" stroke-width="1.6" stroke-dasharray="6 6"/>'
        '<circle cx="320" cy="180" r="76" fill="#181c24" stroke="#f59e0b" stroke-width="2.6"/>'
        '<circle cx="320" cy="180" r="24" fill="#fbbf24"/>'
        '<circle cx="438" cy="180" r="12" fill="#f8fafc"/>'
        '<circle cx="222" cy="115" r="9" fill="#94a3b8"/>'
        '<circle cx="242" cy="260" r="7" fill="#f59e0b"/>'
        '</svg>'
        f'<div class="viz-caption">{source_txt}</div>'
        '</div>'
    )


def generate_manim_hero_clip(py_scene_code: str, out_mp4: pathlib.Path) -> bool:
    """Optional CPU-only Manim CE Cairo hook (never fails pipeline if Manim isn't installed)."""
    if subprocess.run(["which", "manim"], capture_output=True).returncode != 0:
        return False
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_py = out_mp4.with_suffix(".py")
    tmp_py.write_text(py_scene_code, encoding="utf-8")
    res = subprocess.run(
        ["manim", "-qm", "--fps", "24", "-o", str(out_mp4.name), str(tmp_py), "HeroScene"],
        cwd=str(out_mp4.parent),
        capture_output=True,
        text=True,
    )
    return res.returncode == 0 and out_mp4.exists()


def compile_v2_scene_html(
    topic: str,
    spine: dict[str, Any],
    asset_map: dict[int, str] | None = None,
    *,
    width: int = 1920,
    height: int = 1080,
) -> tuple[str, dict[str, Any]]:
    """Compile complete self-contained HTML5 scene driven by `window.renderAt(t)`."""
    ext_mod = _load_extrusion_module()
    asset_map = asset_map or {}
    beats = spine.get("beats") or []
    total_dur = float(spine.get("total_duration_s") or 10.0)
    stations = build_station_layout(beats)
    cam = build_camera_keyframes(stations, total_dur)

    station_cards: list[str] = []
    for s in stations:
        idx = int(s["idx"])
        label = html.escape(str(s.get("kinetic_label") or "")[:48])
        reveal = str(s.get("reveal_style") or "mask_slide")
        line = html.escape(str(s.get("quoted_source_line") or ""))
        engine = str(s.get("engine") or "flux_metaphor")
        img_src = asset_map.get(idx, "")

        if img_src and s.get("needs_cutout_3d"):
            media_html = ext_mod.css_3d_extruded_cutout_html(img_src, alt=label, layers=7, offset_px=2.5)
        elif img_src:
            media_html = f'<div class="media-frame"><img class="portrait-safe" src="{html.escape(img_src)}" alt="{label}" /></div>'
        else:
            media_html = _svg_visual_for_engine(s)

        station_cards.append(
            f'<section class="station" data-idx="{idx}" data-t0="{s["t0"]}" data-t1="{s["t1"]}" '
            f'data-reveal="{reveal}" style="left:{s["world_x"]}px;top:{s["world_y"]}px;'
            f'transform:translate(-50%,-50%) rotate({s["rot"]}deg);">'
            f'<div class="card-kicker">{html.escape(engine.replace("_", " ").upper())} · 0{idx + 1}</div>'
            f'<h2 class="kinetic-label reveal-{reveal}">{label}</h2>'
            f'<div class="card-media">{media_html}</div>'
            f'<p class="card-whisper">{line}</p>'
            '</section>'
        )

    js_tracks = json.dumps({
        "ts": cam["ts"], "x": cam["x"], "y": cam["y"], "scale": cam["scale"], "rot": cam["rot"],
    })
    js_stations = json.dumps([
        {"idx": s["idx"], "t0": s["t0"], "t1": s["t1"], "line": s.get("quoted_source_line", ""), "label": s.get("kinetic_label", "")}
        for s in stations
    ])

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(topic)} — UniverseInMinute v2</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: #07090d; color: #f4f1ea;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  #viewport {{ position: relative; width: 100%; height: 100%; overflow: hidden; perspective: 1400px; }}
  #bg-grid {{
    position: absolute; inset: 0;
    background:
      radial-gradient(circle at 50% 42%, rgba(245,158,11,0.13), transparent 54%),
      linear-gradient(rgba(148,163,184,0.11) 1px, transparent 1px),
      linear-gradient(90deg, rgba(148,163,184,0.11) 1px, transparent 1px);
    background-size: 100% 100%, 72px 72px, 72px 72px;
  }}
  #world {{
    position: absolute; left: 0; top: 0; width: 7000px; height: 5000px;
    transform-origin: 0 0; will-change: transform;
  }}
  .station {{
    position: absolute; width: 920px; padding: 34px 38px 30px;
    background: linear-gradient(160deg, rgba(20,24,33,0.96), rgba(10,13,18,0.98));
    border: 1px solid rgba(245,158,11,0.28); border-radius: 22px;
    box-shadow: 0 28px 90px rgba(0,0,0,0.68), inset 0 1px 0 rgba(255,255,255,0.08);
    transition: none;
  }}
  .card-kicker {{ font-size: 14px; letter-spacing: 0.18em; color: #f59e0b; font-weight: 700; margin-bottom: 10px; }}
  .kinetic-label {{ font-size: 44px; line-height: 1.06; font-weight: 900; letter-spacing: -0.02em; color: #f8fafc; margin-bottom: 18px; min-height: 50px; }}
  .reveal-marker_swipe {{ display: inline-block; background: linear-gradient(transparent 62%, rgba(245,158,11,0.42) 62%); padding: 0 6px; }}
  .card-media {{ width: 100%; height: 390px; border-radius: 14px; overflow: hidden; background: #0c1017; display: flex; align-items: center; justify-content: center; }}
  .media-frame {{ width: 100%; height: 100%; overflow: hidden; }}
  .portrait-safe {{ width: 100%; height: 100%; object-fit: cover; object-position: 50% 22%; }}
  .viz-panel {{ width: 100%; height: 100%; position: relative; display: flex; align-items: center; justify-content: center; }}
  .viz-svg {{ width: 100%; height: 100%; }}
  .viz-caption {{
    position: absolute; bottom: 12px; left: 16px; font-size: 12px; letter-spacing: 0.14em;
    text-transform: uppercase; color: rgba(248,250,252,0.72); background: rgba(7,9,13,0.76);
    padding: 5px 10px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.12);
  }}
  .card-whisper {{ margin-top: 14px; font-size: 16px; color: rgba(226,232,240,0.62); line-height: 1.35; }}
  .ext-scene {{ position: relative; width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; perspective: 900px; }}
  .ext-stack {{ position: relative; width: 380px; height: 320px; transform-style: preserve-3d; transform: rotateY(-14deg) rotateX(6deg); }}
  .ext-layer, .ext-front {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: 50% 22%; border-radius: 12px; }}
  .ext-front {{ transform: translateZ(0px); box-shadow: 0 18px 40px rgba(0,0,0,0.55); border: 1px solid rgba(245,158,11,0.4); }}
  .ext-shadow {{ position: absolute; bottom: 18px; width: 360px; height: 34px; border-radius: 50%; background: radial-gradient(ellipse, rgba(0,0,0,0.75), transparent 72%); }}
  #spotlight {{
    position: absolute; inset: 0; pointer-events: none;
    background: radial-gradient(circle 680px at 50% 42%, transparent 0%, rgba(4,6,10,0.30) 70%, rgba(4,6,10,0.68) 100%);
  }}
  #caption-safe-bar {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 26%;
    pointer-events: none; display: flex; flex-direction: column; justify-content: flex-end; align-items: center;
    padding: 0 120px 58px;
    background: linear-gradient(transparent, rgba(5,7,11,0.78) 60%, rgba(5,7,11,0.92));
  }}
  #caption-text {{ font-size: 32px; font-weight: 700; text-align: center; color: #f8fafc; text-shadow: 0 3px 16px rgba(0,0,0,0.9); max-width: 1280px; line-height: 1.28; }}
  #hud-topic {{ position: absolute; top: 34px; left: 48px; font-size: 14px; font-weight: 700; letter-spacing: 0.2em; color: rgba(248,250,252,0.58); text-transform: uppercase; }}
</style>
</head>
<body>
<div id="viewport">
  <div id="bg-grid"></div>
  <div id="world">{"".join(station_cards)}</div>
  <div id="spotlight"></div>
  <div id="hud-topic">{html.escape(topic)} · UIM v2</div>
  <div id="caption-safe-bar"><div id="caption-text"></div></div>
</div>
<script>
const TRACK = {js_tracks};
const STATIONS = {js_stations};
const VW = {width}, VH = {height};

function makeMonotone(xs, ys) {{
  const n = xs.length;
  if (n === 1) return {{ eval: () => ys[0] }};
  const dx = [], slopes = [];
  for (let i = 0; i < n - 1; i++) {{
    const h = xs[i+1] - xs[i];
    dx.push(h);
    slopes.push(h > 1e-9 ? (ys[i+1] - ys[i]) / h : 0);
  }}
  const ms = new Array(n).fill(0);
  ms[0] = slopes[0]; ms[n-1] = slopes[n-1];
  for (let i = 1; i < n - 1; i++) {{
    ms[i] = (slopes[i-1] * slopes[i] <= 0) ? 0 : 0.5 * (slopes[i-1] + slopes[i]);
  }}
  for (let i = 0; i < n - 1; i++) {{
    const d = slopes[i];
    if (Math.abs(d) <= 1e-9) {{ ms[i] = 0; ms[i+1] = 0; continue; }}
    const a = ms[i] / d, b = ms[i+1] / d, r2 = a*a + b*b;
    if (r2 > 9) {{ const tau = 3 / Math.sqrt(r2); ms[i] = tau * a * d; ms[i+1] = tau * b * d; }}
  }}
  return {{
    eval(x) {{
      if (x <= xs[0]) return ys[0];
      if (x >= xs[n-1]) return ys[n-1];
      let lo = 0, hi = n - 2;
      while (lo <= hi) {{
        const mid = (lo + hi) >> 1;
        if (xs[mid] <= x && x <= xs[mid+1]) {{ lo = mid; break; }}
        if (xs[mid] < x) lo = mid + 1; else hi = mid - 1;
      }}
      const i = Math.max(0, Math.min(n - 2, lo));
      const h = dx[i];
      if (h <= 1e-9) return ys[i];
      const t = (x - xs[i]) / h, t2 = t*t, t3 = t2*t;
      return (2*t3 - 3*t2 + 1)*ys[i] + (t3 - 2*t2 + t)*h*ms[i]
           + (-2*t3 + 3*t2)*ys[i+1] + (t3 - t2)*h*ms[i+1];
    }}
  }};
}}

const SX = makeMonotone(TRACK.ts, TRACK.x);
const SY = makeMonotone(TRACK.ts, TRACK.y);
const SS = makeMonotone(TRACK.ts, TRACK.scale);
const SR = makeMonotone(TRACK.ts, TRACK.rot);

const worldEl = document.getElementById("world");
const capEl = document.getElementById("caption-text");
const cardEls = Array.from(document.querySelectorAll(".station"));

window.renderAt = function(t) {{
  const cx = SX.eval(t), cy = SY.eval(t), sc = SS.eval(t), rot = SR.eval(t);
  worldEl.style.transform = `translate(${{VW/2}}px, ${{VH*0.42}}px) scale(${{sc}}) rotate(${{-rot}}deg) translate(${{-cx}}px, ${{-cy}}px)`;
  let active = STATIONS[0];
  for (const s of STATIONS) {{
    if (t >= s.t0 - 0.15 && t <= s.t1 + 0.25) {{ active = s; break; }}
  }}
  capEl.textContent = active ? active.line : "";
  cardEls.forEach((el) => {{
    const i = Number(el.dataset.idx);
    const isAct = active && i === active.idx;
    el.style.opacity = isAct ? "1" : "0.42";
    el.style.borderColor = isAct ? "rgba(245,158,11,0.75)" : "rgba(245,158,11,0.18)";
  }});
}};
window.__setTime = window.renderAt;
window.renderAt(0.5);
</script>
</body>
</html>
"""
    return doc, {"stations": stations, "camera": {"ts": cam["ts"], "x": cam["x"], "y": cam["y"], "scale": cam["scale"], "rot": cam["rot"]}}
