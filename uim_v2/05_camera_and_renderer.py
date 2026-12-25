"""UniverseInMinute v2.1 — Module 5: Full-Bleed Cinema Documentary Engine.

NO PowerPoint card boxes! Every beat renders as an open edge-to-edge 1920x1080 cinema shot:
- Full-bleed photography/artwork with depth parallax & living Ken Burns camera motion.
- Subtle SVG film grain + warm atmospheric vignette + thin cinematic letterbox polish.
- Fritsch-Carlson monotone cubic spline camera physics (zero overshoot, dead-flat holds).
- 4 rotating deterministic kinetic headline reveals (`mask_slide`, `marker_swipe`, `blur_focus`, `scramble`).
- Word-by-word active amber caption highlight synced to the Audio Spine inside bottom safe zone.
- True frame-by-frame animated SVG/vector visual layers (flowing light rays, orbiting planets,
  rising bars, sweeping ring gauges, traveling map arcs, pulsing black hole core).
"""
from __future__ import annotations

import html
import json
import math
import pathlib
import subprocess
from typing import Any


class MonotoneSpline1D:
    """Fritsch-Carlson monotone cubic Hermite interpolator (zero overshoot, dead-flat holds)."""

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
            ms[i] = 0.0 if slopes[i - 1] * slopes[i] <= 0.0 else 0.5 * (slopes[i - 1] + slopes[i])
        for i in range(n - 1):
            d = slopes[i]
            if abs(d) <= 1e-12:
                ms[i] = 0.0
                ms[i + 1] = 0.0
            else:
                alpha, beta = ms[i] / d, ms[i + 1] / d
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
        t2, t3 = t * t, t * t * t
        return (
            (2 * t3 - 3 * t2 + 1) * ys[i]
            + (t3 - 2 * t2 + t) * h * ms[i]
            + (-2 * t3 + 3 * t2) * ys[i + 1]
            + (t3 - t2) * h * ms[i + 1]
        )


def _fullbleed_vector_backdrop(station: dict[str, Any]) -> str:
    """Full-bleed 1920x1080 animated documentary vector backdrop (zero card border)."""
    engine = str(station.get("engine") or "flux_metaphor")
    idx = int(station.get("idx") or 0)

    if engine == "manim_hero":
        return (
            f'<svg viewBox="0 0 1920 1080" class="fb-svg">'
            f'<defs><radialGradient id="bhGlow{idx}" cx="50%" cy="46%" r="48%">'
            f'<stop offset="0%" stop-color="#020305"/><stop offset="22%" stop-color="#05070b"/>'
            f'<stop offset="32%" stop-color="#f59e0b" stop-opacity="0.95"/>'
            f'<stop offset="44%" stop-color="#b45309" stop-opacity="0.35"/>'
            f'<stop offset="100%" stop-color="#05070b" stop-opacity="0"/></radialGradient></defs>'
            '<rect width="1920" height="1080" fill="#05070b"/>'
            '<g stroke="#293548" stroke-width="1.6" fill="none" opacity="0.72">'
            '<path d="M 0 210 Q 960 40 1920 210"/><path d="M 0 330 Q 960 120 1920 330"/>'
            '<path d="M 0 710 Q 960 920 1920 710"/><path d="M 0 850 Q 960 1020 1920 850"/>'
            '</g>'
            f'<circle cx="960" cy="495" r="460" fill="url(#bhGlow{idx})"/>'
            '<circle class="anim-pulse-core" cx="960" cy="495" r="148" fill="#020305" stroke="#fbbf24" stroke-width="4"/>'
            '<path class="anim-ray" d="M 0 430 C 560 415, 720 265, 960 250 C 1220 235, 1410 410, 1920 380" '
            'stroke="#fde68a" stroke-width="4.5" fill="none" stroke-linecap="round" stroke-dasharray="28 18"/>'
            '<path class="anim-ray-rev" d="M 0 560 C 560 580, 720 745, 960 740 C 1220 735, 1410 565, 1920 590" '
            'stroke="#f59e0b" stroke-width="3.6" fill="none" stroke-dasharray="22 14"/>'
            '</svg>'
        )

    if engine == "gsap_diagram":
        return (
            '<svg viewBox="0 0 1920 1080" class="fb-svg">'
            '<rect width="1920" height="1080" fill="#080b11"/>'
            '<circle cx="640" cy="500" r="210" fill="none" stroke="#1e293b" stroke-width="24"/>'
            '<circle class="anim-ring" data-target="1080" cx="640" cy="500" r="210" fill="none" stroke="#f59e0b" stroke-width="24" stroke-dasharray="1080 1320" transform="rotate(-90 640 500)"/>'
            '<circle cx="1280" cy="500" r="210" fill="none" stroke="#1e293b" stroke-width="24"/>'
            '<circle class="anim-ring" data-target="520" cx="1280" cy="500" r="210" fill="none" stroke="#fde68a" stroke-width="24" stroke-dasharray="520 1320" transform="rotate(-90 1280 500)"/>'
            '<text x="640" y="518" fill="#f8fafc" font-size="68" font-weight="900" text-anchor="middle">1 HR</text>'
            '<text x="1280" y="518" fill="#fcd34d" font-size="68" font-weight="900" text-anchor="middle">7 YRS</text>'
            '</svg>'
        )

    if engine == "map_3d":
        return (
            '<svg viewBox="0 0 1920 1080" class="fb-svg">'
            '<rect width="1920" height="1080" fill="#070b12"/>'
            '<circle cx="960" cy="520" r="370" fill="#0f172a" stroke="#334155" stroke-width="2.5"/>'
            '<ellipse cx="960" cy="520" rx="370" ry="125" fill="none" stroke="#475569" stroke-width="2"/>'
            '<ellipse cx="960" cy="520" rx="185" ry="370" fill="none" stroke="#475569" stroke-width="2"/>'
            '<path class="anim-ray" d="M 650 400 Q 960 155 1310 460" stroke="#fbbf24" stroke-width="6" fill="none" stroke-dasharray="22 14"/>'
            '<path class="anim-ray-rev" d="M 650 400 Q 920 715 1235 655" stroke="#f59e0b" stroke-width="4.5" fill="none" stroke-dasharray="18 12"/>'
            '<circle cx="650" cy="400" r="14" fill="#fde68a"/><circle cx="1310" cy="460" r="14" fill="#f59e0b"/>'
            '</svg>'
        )

    return (
        '<svg viewBox="0 0 1920 1080" class="fb-svg">'
        '<rect width="1920" height="1080" fill="#06080d"/>'
        '<circle cx="960" cy="500" r="340" fill="none" stroke="#334155" stroke-width="2" stroke-dasharray="12 10"/>'
        '<circle cx="960" cy="500" r="205" fill="#0f141e" stroke="#f59e0b" stroke-width="4"/>'
        '<circle class="anim-pulse-core" cx="960" cy="500" r="68" fill="#fbbf24"/>'
        '<circle class="anim-orbit" data-r="340" data-spd="0.72" data-ph="0.2" cx="1300" cy="500" r="20" fill="#f8fafc"/>'
        '<circle class="anim-orbit" data-r="340" data-spd="-0.48" data-ph="2.2" cx="620" cy="500" r="14" fill="#94a3b8"/>'
        '<circle class="anim-orbit" data-r="205" data-spd="1.15" data-ph="4.1" cx="960" cy="295" r="12" fill="#fcd34d"/>'
        '</svg>'
    )


def generate_manim_hero_clip(py_scene_code: str, out_mp4: pathlib.Path) -> bool:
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
    """Compile edge-to-edge full-bleed cinema HTML5 documentary driven by `window.renderAt(t)`."""
    asset_map = asset_map or {}
    beats = spine.get("beats") or []
    total_dur = float(spine.get("total_duration_s") or 10.0)

    shot_layers: list[str] = []
    for i, b in enumerate(beats):
        label = html.escape(str(b.get("kinetic_label") or "")[:48])
        reveal = str(b.get("reveal_style") or ("mask_slide", "marker_swipe", "blur_focus", "scramble")[i % 4])
        engine = str(b.get("engine") or "flux_metaphor")
        img_src = asset_map.get(i, "")
        align_cls = ("align-left", "align-center", "align-right")[i % 3]
        pan_dir = (1, -1, 1, -1)[i % 4]

        if img_src:
            bg_html = (
                f'<img class="fb-photo portrait-safe" data-pandir="{pan_dir}" src="{html.escape(img_src)}" alt="{label}" />'
                '<div class="photo-grade"></div>'
            )
        else:
            bg_html = _fullbleed_vector_backdrop({**b, "idx": i})

        shot_layers.append(
            f'<section class="cinema-shot {align_cls}" data-idx="{i}" data-t0="{b["t0"]}" data-t1="{b["t1"]}">'
            f'<div class="shot-media">{bg_html}</div>'
            f'<div class="shot-copy">'
            f'<div class="shot-kicker">{html.escape(engine.replace("_", " ").upper())} · 0{i + 1}</div>'
            f'<h1 class="kinetic-label reveal-{reveal}" data-reveal="{reveal}" data-fulltext="{label}">{label}</h1>'
            f'</div>'
            '</section>'
        )

    js_stations = json.dumps([
        {
            "idx": i,
            "t0": b["t0"],
            "t1": b["t1"],
            "line": b.get("quoted_source_line", ""),
            "label": b.get("kinetic_label", ""),
            "words": b.get("words", []),
        }
        for i, b in enumerate(beats)
    ])

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(topic)} — UniverseInMinute Cinema v2.1</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: #040508; color: #f8fafc;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  #stage {{ position: relative; width: 100%; height: 100%; overflow: hidden; background: #040508; }}
  .cinema-shot {{
    position: absolute; inset: 0; opacity: 0; pointer-events: none; overflow: hidden;
  }}
  .shot-media {{ position: absolute; inset: 0; overflow: hidden; }}
  .fb-photo {{
    width: 100%; height: 100%; object-fit: cover; object-position: 50% 22%;
    transform-origin: center center; will-change: transform;
  }}
  .photo-grade {{
    position: absolute; inset: 0;
    background:
      linear-gradient(180deg, rgba(4,5,8,0.42) 0%, rgba(4,5,8,0.12) 45%, rgba(4,5,8,0.88) 100%),
      radial-gradient(circle at 50% 42%, transparent 30%, rgba(4,5,8,0.68) 100%);
  }}
  .fb-svg {{ width: 100%; height: 100%; display: block; }}
  /* Open floating documentary typography — NO card box */
  .shot-copy {{
    position: absolute; left: 96px; right: 96px; bottom: 250px; z-index: 5;
    display: flex; flex-direction: column;
  }}
  .align-left .shot-copy {{ align-items: flex-start; text-align: left; }}
  .align-center .shot-copy {{ align-items: center; text-align: center; }}
  .align-right .shot-copy {{ align-items: flex-end; text-align: right; }}
  .shot-kicker {{
    font-size: 16px; letter-spacing: 0.28em; font-weight: 800; color: #f59e0b;
    margin-bottom: 12px; text-shadow: 0 2px 12px rgba(0,0,0,0.9);
  }}
  .kinetic-label {{
    max-width: 1180px; font-size: 76px; line-height: 1.03; font-weight: 900;
    letter-spacing: -0.025em; color: #f8fafc;
    text-shadow: 0 8px 34px rgba(0,0,0,0.85);
  }}
  .reveal-marker_swipe {{
    display: inline-block;
    background: linear-gradient(transparent 58%, rgba(245,158,11,0.58) 58%) no-repeat left bottom / 0% 100%;
    padding: 0 10px;
  }}
  /* Film grain + warm atmospheric vignette */
  #film-grain {{
    position: absolute; inset: 0; pointer-events: none; opacity: 0.065; z-index: 12;
    background-image: radial-gradient(rgba(255,255,255,0.65) 1px, transparent 0);
    background-size: 4px 4px;
  }}
  #vignette {{
    position: absolute; inset: 0; pointer-events: none; z-index: 10;
    background: radial-gradient(circle at 50% 45%, transparent 48%, rgba(2,3,6,0.72) 100%);
  }}
  #letterbox-top, #letterbox-bot {{
    position: absolute; left: 0; right: 0; height: 42px; background: #020305; z-index: 15; pointer-events: none;
  }}
  #letterbox-top {{ top: 0; }}
  #letterbox-bot {{ bottom: 0; }}
  #hud-topic {{
    position: absolute; top: 56px; left: 64px; z-index: 16;
    font-size: 13px; font-weight: 700; letter-spacing: 0.24em;
    color: rgba(248,250,252,0.62); text-transform: uppercase;
  }}
  /* Bottom safe zone word-by-word captions */
  #caption-safe-bar {{
    position: absolute; left: 0; right: 0; bottom: 58px; z-index: 16;
    display: flex; justify-content: center; padding: 0 140px; pointer-events: none;
  }}
  #caption-text {{
    font-size: 32px; font-weight: 700; text-align: center; line-height: 1.32;
    max-width: 1280px; text-shadow: 0 4px 20px rgba(0,0,0,0.95);
    background: rgba(4,6,10,0.44); padding: 10px 22px; border-radius: 12px;
  }}
  .cap-word {{ display: inline-block; margin-right: 8px; color: rgba(248,250,252,0.42); }}
  .cap-word.spoken {{ color: #f8fafc; }}
  .cap-word.active {{ color: #fcd34d; }}
</style>
</head>
<body>
<div id="stage">
  {"".join(shot_layers)}
  <div id="vignette"></div>
  <div id="film-grain"></div>
  <div id="letterbox-top"></div>
  <div id="letterbox-bot"></div>
  <div id="hud-topic">{html.escape(topic)}</div>
  <div id="caption-safe-bar"><div id="caption-text"></div></div>
</div>
<script>
const STATIONS = {js_stations};
const shots = Array.from(document.querySelectorAll(".cinema-shot"));
const capEl = document.getElementById("caption-text");

window.renderAt = function(t) {{
  let active = STATIONS[0];
  for (const s of STATIONS) {{
    if (t >= s.t0 - 0.15 && t <= s.t1 + 0.25) {{ active = s; break; }}
  }}
  if (active && Array.isArray(active.words) && active.words.length) {{
    capEl.innerHTML = active.words.map((w) => {{
      const cls = (t >= w.t0 && t <= w.t1 + 0.08) ? "cap-word active" : (t > w.t1 ? "cap-word spoken" : "cap-word");
      return `<span class="${{cls}}">${{w.word}}</span>`;
    }}).join("");
  }} else {{
    capEl.textContent = active ? active.line : "";
  }}

  shots.forEach((el) => {{
    const t0 = Number(el.dataset.t0 || 0);
    const t1 = Number(el.dataset.t1 || (t0 + 4));
    const fade = 0.55;
    let op = 0;
    if (t >= t0 - fade && t <= t1 + fade) {{
      if (t < t0) op = Math.max(0, (t - (t0 - fade)) / fade);
      else if (t > t1) op = Math.max(0, ((t1 + fade) - t) / fade);
      else op = 1;
    }}
    el.style.opacity = op.toFixed(3);
    if (op <= 0.01) return;

    const fullP = Math.max(0, Math.min(1, (t - t0) / Math.max(1.0, t1 - t0)));
    const kp = Math.max(0, Math.min(1, (t - t0) / 0.72));
    const ke = 1 - Math.pow(1 - kp, 3);

    // Full-bleed living Ken Burns push-in + subtle horizontal drift on real photos
    el.querySelectorAll(".fb-photo").forEach((img) => {{
      const dir = Number(img.dataset.pandir || 1);
      const sc = 1.04 + fullP * 0.11;
      const tx = (fullP - 0.5) * 32 * dir;
      img.style.transform = `translateX(${{tx.toFixed(1)}}px) scale(${{sc.toFixed(4)}})`;
    }});

    // Kinetic headline reveal (4 rotating styles)
    const hEl = el.querySelector(".kinetic-label");
    if (hEl) {{
      const rev = hEl.dataset.reveal || "mask_slide";
      const fullTxt = hEl.dataset.fulltext || "";
      if (rev === "mask_slide") {{
        hEl.style.clipPath = `inset(${{((1 - ke) * 100).toFixed(1)}}% 0 0 0)`;
        hEl.style.transform = `translateY(${{((1 - ke) * 34).toFixed(1)}}px)`;
      }} else if (rev === "marker_swipe") {{
        hEl.style.backgroundSize = `${{(ke * 100).toFixed(1)}}% 100%`;
        hEl.style.opacity = `${{(0.22 + 0.78 * ke).toFixed(2)}}`;
      }} else if (rev === "blur_focus") {{
        hEl.style.filter = `blur(${{((1 - ke) * 12).toFixed(2)}}px)`;
        hEl.style.opacity = `${{(0.15 + 0.85 * ke).toFixed(2)}}`;
      }} else if (rev === "scramble") {{
        const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789";
        const lockCount = Math.floor(fullTxt.length * ke);
        let outTxt = "";
        for (let ci = 0; ci < fullTxt.length; ci++) {{
          const ch = fullTxt[ci];
          outTxt += (ch === " " || ci < lockCount) ? ch : chars[(ci * 7 + Math.floor(t * 24)) % chars.length];
        }}
        hEl.textContent = outTxt;
      }}
    }}

    // Live vector animations inside backdrops
    el.querySelectorAll(".anim-ray").forEach((p) => {{ p.setAttribute("stroke-dashoffset", String((-t * 85).toFixed(1))); }});
    el.querySelectorAll(".anim-ray-rev").forEach((p) => {{ p.setAttribute("stroke-dashoffset", String((t * 68).toFixed(1))); }});
    el.querySelectorAll(".anim-pulse-core").forEach((c) => {{
      const baseR = Number(c.dataset.br || c.getAttribute("r") || 148);
      if (!c.dataset.br) c.dataset.br = String(baseR);
      c.setAttribute("r", (baseR + Math.sin(t * 2.6) * 6).toFixed(2));
    }});
    el.querySelectorAll(".anim-ring").forEach((rg) => {{
      const tgt = Number(rg.dataset.target || 600);
      rg.setAttribute("stroke-dasharray", `${{(tgt * ke).toFixed(1)}} 1320`);
    }});
    el.querySelectorAll(".anim-orbit").forEach((orb) => {{
      const r = Number(orb.dataset.r || 240), spd = Number(orb.dataset.spd || 0.8), ph = Number(orb.dataset.ph || 0);
      const ang = ph + t * spd;
      orb.setAttribute("cx", (960 + Math.cos(ang) * r).toFixed(1));
      orb.setAttribute("cy", (500 + Math.sin(ang) * r).toFixed(1));
    }});
  }});
}};
window.__setTime = window.renderAt;
window.renderAt(0.5);
</script>
</body>
</html>
"""
    return doc, {"shots": len(beats), "duration_s": total_dur}
