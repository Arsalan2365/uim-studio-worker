"""UniverseInMinute v2.2 — Generalized Hybrid Documentary Pipeline Runner.

Runs cleanly on CPU-only free GitHub Actions runners (no GPU, no Playwright needed):
1. Loads dynamic beats JSON (or generates neutral niche-matched beat slots for any duration).
2. Fetches real archival photos via Wikimedia Commons -> NASA Image Library fallback with explicit logs.
3. Synthesizes niche-tuned tension drone + risers + bass booms + stamp thuds synced to exact beat times.
4. Renders 1080p MP4 via direct-FFmpeg-piped 3-layer MagnatesMedia hybrid compositor + 6-frame probe sheet.
5. Writes structured `hybrid_report.json` with Gate G2 dead-frame check & exact asset diagnostics.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    path = HERE / filename
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {filename}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NICHE_SAMPLE_QUERIES: dict[str, list[tuple[str, str]]] = {
    "universe": [
        ("1919 solar eclipse Eddington", "Early telescopic proof showed distant starlight bending sharply near the Sun."),
        ("Hubble deep field galaxy", "Across billions of light years, gravity shapes every galaxy and bends time."),
        ("black hole accretion disk", "Near an event horizon, clocks slow dramatically compared to distant observers."),
        ("James Webb nebula", "Modern infrared observatories now capture light that traveled over 13 billion years."),
    ],
    "history": [
        ("Library of Alexandria engraving", "Centuries ago, entire archives disappeared before anyone could duplicate the records."),
        ("old world map 1700", "Trade empires reshaped global borders using secret routes and maritime charts."),
        ("industrial revolution factory 1900", "Steam engines compressed months of travel into days and rewrote human labor."),
        ("newspaper archive 1929", "Within hours, front-page headlines triggered panic across continents."),
    ],
    "mystery": [
        ("foggy lighthouse night", "Investigators found the station abandoned with clocks stopped and logbooks unfinished."),
        ("ancient manuscript cipher", "No cryptographer has cracked the repeating symbols hidden across 240 pages."),
        ("abandoned ship ocean", "Drifting silently for weeks, the vessel showed zero signs of struggle or storm damage."),
        ("radar station dark", "One brief anomaly flashed across screens at 3:14 AM and vanished forever."),
    ],
    "ocean": [
        ("deep sea hydrothermal vent", "Thousands of meters beneath sunlight, boiling mineral vents sustain alien ecosystems."),
        ("Mariana Trench sonar map", "At nearly 11 kilometers deep, water pressure crushes steel hulls within seconds."),
        ("bioluminescent jellyfish deep sea", "Living light flickers through total darkness where solar photons never arrive."),
        ("ocean floor submarine", "More than 80 percent of the seafloor remains unmapped in high resolution."),
    ],
    "ancient": [
        ("Great Pyramid Giza", "Over two million limestone blocks align within fractions of a degree to true north."),
        ("Antikythera mechanism", "Bronze gears recovered from a shipwreck calculated eclipses 2,000 years ago."),
        ("Pompeii ruins", "Volcanic ash sealed an entire Roman city mid-sentence for nearly two millennia."),
        ("Mesopotamian cuneiform tablet", "Pressed into wet clay, the earliest records tracked debts, stars, and laws."),
    ],
    "inventions": [
        ("Nikola Tesla coil laboratory", "Alternating current transformed isolated towns into illuminated electrical grids."),
        ("first airplane Wright brothers", "Twelve seconds over sand in 1903 turned myth into powered aviation."),
        ("vintage telegraph machine", "Dots and dashes over copper wire erased distance across entire oceans."),
        ("early transistor silicon", "A speck of doped silicon shrank room-sized computers into pocket glass."),
    ],
    "general_facts": [
        ("Earth night lights space", "Over 80 percent of the global population now lives under light-polluted skies."),
        ("antarctica ice shelf", "Antarctica holds roughly 60 percent of Earth's fresh water locked inside ice."),
        ("lightning storm clouds", "A single lightning bolt heats surrounding air hotter than the Sun's surface."),
        ("human brain MRI scan", "Roughly 86 billion neurons fire continuously even while you sleep."),
    ],
}


def build_default_beats(niche: str, duration_s: float) -> list[dict[str, Any]]:
    key = (niche or "general_facts").lower().strip().replace(" ", "_")
    if key not in NICHE_SAMPLE_QUERIES:
        for k in NICHE_SAMPLE_QUERIES:
            if k in key or key in k:
                key = k
                break
        else:
            key = "general_facts"
    bank = NICHE_SAMPLE_QUERIES[key]
    beat_dur = 3.5 if duration_s >= 14 else max(2.5, duration_s / max(1, min(4, int(round(duration_s / 3.0)))))
    count = max(2, int(round(duration_s / beat_dur)))
    per_beat = duration_s / count
    beats = []
    for i in range(count):
        q, line = bank[i % len(bank)]
        beats.append({"search_query": q, "line": line, "duration": round(per_beat, 2), "kicker": key.replace("_", " ").upper()})
    return beats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--niche", default="universe")
    ap.add_argument("--topic", default="UniverseInMinute Documentary")
    ap.add_argument("--duration", type=float, default=16.0)
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--beats-json", default="")
    ap.add_argument("--out-dir", default="uim_v2_hybrid_out")
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--crf", type=int, default=23)
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out_dir)
    assets_dir = os.path.join(out_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)

    if args.beats_json and os.path.exists(args.beats_json):
        with open(args.beats_json, "r", encoding="utf-8") as f:
            beats = json.load(f)
    else:
        beats = build_default_beats(args.niche, args.duration)

    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    audio_mod = _load("audio_v2", "02_audio_spine_v2.py")
    comp = _load("hybrid_comp", "05_hybrid_compositor.py")

    seen_md5: set[str] = set()
    fetch_logs: list[dict[str, Any]] = []
    for idx, b in enumerate(beats):
        if args.skip_fetch or b.get("asset_path"):
            fetch_logs.append({"beat": idx, "ok": bool(b.get("asset_path")), "source": "provided_or_skipped", "reason": "skip_fetch"})
            continue
        q = (b.get("search_query") or args.topic).strip()
        dest = os.path.join(assets_dir, f"beat_{idx:03d}.jpg")
        res = fetcher.fetch_archival_image(q, args.niche, dest, seen_md5)
        b["asset_path"] = res["path"]
        fetch_logs.append({"beat": idx, "query": q, "ok": res["ok"], "source": res["source"], "reason": res["reason"]})
        print(f"[ASSET {idx}] ok={res['ok']} src={res['source']} query='{q}' :: {res['reason']}", flush=True)

    wav_path = os.path.join(out_dir, "hybrid_audio.wav")
    beat_durs = [float(b.get("duration", 3.5)) for b in beats]
    audio_info = audio_mod.build_dynamic_audio(beat_durs, args.niche, wav_path)

    out_mp4 = os.path.join(out_dir, "demo_hybrid.mp4")
    probe_jpg = os.path.join(out_dir, "probe_sheet_hybrid.jpg")
    render_stats = comp.render_hybrid_video(
        beats=beats,
        out_mp4=out_mp4,
        probe_jpg=probe_jpg,
        audio_wav=wav_path,
        niche=args.niche,
        topic=args.topic,
        aspect=args.aspect,
        fps=args.fps,
        crf=args.crf,
    )

    report = {
        "engine": "uim_v2_hybrid_magnates",
        "render": render_stats,
        "audio": audio_info,
        "assets": fetch_logs,
    }
    report_path = os.path.join(out_dir, "hybrid_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
