#!/usr/bin/env python3
"""
vintage_bridge.py (FULL VintageDossier PRO Pipeline)
----------------------------------------------------
Sits Arsalan's Rs 0 APIs directly on top of the untouched VintageDossier PRO engine:
  - Research + Script + Geo: Gemini Flash pool (60 RPD) -> narration, date, Natural Earth countries,
    bounding box, route waypoints, diorama spec, chart style, evidence cards
  - Real Maps: bash 00-setup/tools/fetch_geo.sh + python3 00-setup/tools/make_geo.py -> real geo.json
  - Theme / Chart Rotation: 8 themes (variety.tsx) + 3 tactical chart styles (SketchChart/ReliefChart/WarTable)
  - Full Remotion World: Flip Calendar (FlapCell) -> Orthographic d3-geo Globe -> Living Diorama ->
    Tactical Map Chart -> Evidence Cards (Pin/StringLine/Roll/Stamp) -> Pullback Globe + Red Circle
  - Audio: Charon TTS -> pure-code make_sfx_studio.py + mix_studio.py (-14 LUFS, zero ElevenLabs!)
  - Render: parallel chunks across 20 GitHub Actions public runners -> lossless stitch + Drive + Flux thumbs
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import pathlib
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
VD_ROOT = ROOT / "vintage_dossier"
ENGINE = VD_ROOT / "00-setup" / "engine"
MAPS_DIR = VD_ROOT / "01-assets" / "maps"
DYN_DIR = ENGINE / "src" / "videos" / "dynamic"

THEMES_ORDER = [
    "rajTeak",
    "noirSteel",
    "navalNavy",
    "coldWarGrey",
    "desertKhaki",
    "bloodLeather",
    "ashDisaster",
    "classicSepia",
]
CHART_STYLES = ["sketch", "relief", "warTable"]


def _load(name: str, rel: str):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def pick_fresh_theme(niche: str, ledger_path: pathlib.Path) -> str:
    last_used = ""
    if ledger_path.exists():
        txt = ledger_path.read_text(encoding="utf-8", errors="replace").lower()
        for t in THEMES_ORDER:
            if t.lower() in txt:
                last_used = t
    niche_pref = {
        "ancient": ["rajTeak", "desertKhaki", "classicSepia"],
        "history": ["classicSepia", "coldWarGrey", "rajTeak"],
        "mystery": ["noirSteel", "bloodLeather", "coldWarGrey"],
        "ocean": ["navalNavy", "ashDisaster", "noirSteel"],
        "universe": ["noirSteel", "navalNavy", "coldWarGrey"],
        "inventions": ["coldWarGrey", "rajTeak", "ashDisaster"],
        "facts": ["desertKhaki", "classicSepia", "coldWarGrey"],
    }.get((niche or "history").lower(), THEMES_ORDER)
    for t in niche_pref:
        if t != last_used:
            return t
    return THEMES_ORDER[0]


def pick_chart_style(topic: str, niche: str) -> str:
    h = sum(ord(c) for c in f"{niche}:{topic}")
    return CHART_STYLES[h % len(CHART_STYLES)]


def generate_full_package(router, topic: str, niche: str, target_minutes: int) -> dict[str, Any]:
    words_target = max(130, min(9000, int(target_minutes * 145)))
    card_count = max(3, min(14, int(round(target_minutes * 2.2)) if target_minutes <= 4 else int(round(target_minutes * 1.2))))
    prompt = (
        "You are producing a calm, mature Vintage Dossier documentary for a USA/UK male 30-45 audience.\n"
        f"Topic: {topic} | Niche: {niche} | Target narration length: ~{words_target} words.\n"
        "STYLE RULES: Simple everyday English, short grounded sentences, concrete dates/numbers/places, "
        "NO AI filler words (delve, tapestry, testament, unravel, shrouded in mystery, buckle up), strong ending.\n"
        "Return strict JSON ONLY with ALL these keys:\n"
        "{\n"
        '  "narration": "Full spoken documentary script",\n'
        '  "subtitle": "3-5 UPPERCASE WORDS",\n'
        '  "date": {"year": <actual historical year integer, e.g. 125 for Roman Pantheon or 1912 for Titanic>, "month": <1-12>, "day": <1-31>},\n'
        '  "geo": {\n'
        '    "globe_borders": ["Exact Natural Earth country name 1", "Country 2", "Country 3"],\n'
        '    "detail": ["Primary Country 1", "Primary Country 2"],\n'
        '    "box": [lon_min, lat_min, lon_max, lat_max],\n'
        '    "center": [lon, lat],\n'
        '    "region_label": "UPPERCASE OCEAN OR REGION NAME",\n'
        '    "route": [{"name": "STOP 1", "lon": 0.0, "lat": 0.0}, {"name": "STOP 2", "lon": 1.0, "lat": 1.0}]\n'
        "  },\n"
        '  "diorama": {\n'
        '    "caption": "UPPERCASE SCENE TITLE",\n'
        '    "label": "UPPERCASE FOCAL OBJECT",\n'
        '    "count_label": "UPPERCASE METRIC",\n'
        '    "count_to": 120,\n'
        '    "mode": "land for ancient/monuments/architecture/history-on-land/inventions/space, sea ONLY for naval/ocean/shipwreck topics"\n'
        "  },\n"
        f'  "cards": [ EXACTLY {card_count} objects: {{"label": "2-3 UPPERCASE WORDS", "headline": "4-8 UPPERCASE WORDS", "stat_to": 0, "stat_unit": "UNIT", "stamp": "VERIFIED or DISPUTED or empty"}} ]\n'
        "}\n"
        "Use REAL Natural Earth ADMIN country names (e.g. 'United Kingdom', 'United States of America', 'Italy', 'Egypt', 'India', 'France', 'Greece', 'Japan'). "
        "Keep box within [-180,-60,180,75] covering the topic region with padding."
    )
    raw_m = ""
    for role_try, wait_s in [("script_director", 4), ("script_director", 6), ("workhorse", 0)]:
        parsed, used_m = router.generate_json(prompt, role=role_try, temperature=0.45, timeout=75, allow_lite_fallback=(role_try == "workhorse"))
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] full package OK role={role_try} model={used_m} cards={len(parsed['cards'])}")
            return parsed
        if wait_s:
            time.sleep(wait_s)
    raw_txt, raw_m = router.generate_raw_text(prompt, role="script_director", max_output_tokens=5000, timeout=75, retries=1)
    if raw_txt and "{" in raw_txt and "}" in raw_txt:
        sub = raw_txt[raw_txt.find("{"):raw_txt.rfind("}") + 1]
        parsed = json.loads(sub)
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] full package OK raw model={raw_m} cards={len(parsed['cards'])}")
            return parsed
    raise RuntimeError(f"script_director + workhorse failed to return valid full JSON (last_raw_model={raw_m!r})")


def _safe_num(val: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(val)
        if math.isfinite(v):
            return max(lo, min(hi, v))
    except Exception:
        pass
    return default


def build_real_geo_json(geo_in: dict[str, Any], out_geo_path: pathlib.Path) -> dict[str, Any]:
    """Runs real VintageDossier fetch_geo.sh + make_geo.py against Natural Earth 50m/10m."""
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    fetch_sh = VD_ROOT / "00-setup" / "tools" / "fetch_geo.sh"
    make_geo = VD_ROOT / "00-setup" / "tools" / "make_geo.py"
    subprocess.run(["bash", str(fetch_sh), str(MAPS_DIR)], check=False)
    # Guard against GitHub raw 468-byte rate-limit stubs by verifying size & falling back to CDN mirrors
    mirrors = {
        "ne_50m_land": [
            "https://cdn.jsdelivr.net/gh/nvkelso/natural-earth-vector@master/geojson/ne_50m_land.geojson",
            "https://d2ad6b4ur7yvpq.cloudfront.net/naturalearth-3.3.0/ne_50m_land.geojson",
            "https://cdn.jsdelivr.net/gh/martynafford/natural-earth-geojson@master/50m/physical/ne_50m_land.json",
        ],
        "ne_50m_admin_0_countries": [
            "https://cdn.jsdelivr.net/gh/nvkelso/natural-earth-vector@master/geojson/ne_50m_admin_0_countries.geojson",
            "https://d2ad6b4ur7yvpq.cloudfront.net/naturalearth-3.3.0/ne_50m_admin_0_countries.geojson",
            "https://cdn.jsdelivr.net/gh/martynafford/natural-earth-geojson@master/50m/cultural/ne_50m_admin_0_countries.json",
        ],
        "ne_10m_admin_0_countries": [
            "https://cdn.jsdelivr.net/gh/nvkelso/natural-earth-vector@master/geojson/ne_10m_admin_0_countries.geojson",
            "https://d2ad6b4ur7yvpq.cloudfront.net/naturalearth-3.3.0/ne_10m_admin_0_countries.geojson",
        ],
    }
    for name, urls in mirrors.items():
        fp = MAPS_DIR / f"{name}.geojson"
        if fp.exists() and fp.stat().st_size > 100_000:
            continue
        for url in urls:
            r = subprocess.run(["curl", "-sSL", "-m", "90", "-o", str(fp), url], check=False)
            if r.returncode == 0 and fp.exists() and fp.stat().st_size > 100_000:
                try:
                    json.loads(fp.read_text(encoding="utf-8"))
                    print(f"[vintage_bridge] mirror ok {name} ({fp.stat().st_size} B)")
                    break
                except Exception:
                    pass
    c10 = MAPS_DIR / "ne_10m_admin_0_countries.geojson"
    c50 = MAPS_DIR / "ne_50m_admin_0_countries.geojson"
    if (not c10.exists() or c10.stat().st_size < 100_000) and c50.exists() and c50.stat().st_size > 100_000:
        c10.write_bytes(c50.read_bytes())
        print("[vintage_bridge] using verified 50m countries for 10m slot")

    globe_borders = [str(x).strip() for x in (geo_in.get("globe_borders") or ["Italy", "Egypt", "Greece"]) if str(x).strip()]
    detail = [str(x).strip() for x in (geo_in.get("detail") or globe_borders[:2]) if str(x).strip()]
    raw_box = geo_in.get("box") or [8.0, 22.0, 36.0, 46.0]
    if len(raw_box) != 4:
        raw_box = [8.0, 22.0, 36.0, 46.0]
    lo0 = _safe_num(raw_box[0], -10.0, -179.0, 170.0)
    la0 = _safe_num(raw_box[1], 20.0, -68.0, 70.0)
    lo1 = _safe_num(raw_box[2], 35.0, lo0 + 4.0, 179.0)
    la1 = _safe_num(raw_box[3], 50.0, la0 + 4.0, 78.0)
    box = [round(lo0, 2), round(la0, 2), round(lo1, 2), round(la1, 2)]
    box_str = ",".join(str(v) for v in box)

    cmd = [
        "python3", str(make_geo), str(out_geo_path),
        "--globe-borders", ",".join(globe_borders),
        "--detail", ",".join(detail),
        "--box", box_str,
        "--maps", str(MAPS_DIR),
    ]
    res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    print(f"[vintage_bridge] make_geo: {res.stdout.strip()}")

    raw_center = geo_in.get("center") or [(lo0 + lo1) / 2.0, (la0 + la1) / 2.0]
    center = [
        round(_safe_num(raw_center[0], (lo0 + lo1) / 2.0, -180.0, 180.0), 2),
        round(_safe_num(raw_center[1], (la0 + la1) / 2.0, -65.0, 75.0), 2),
    ]
    route = []
    for st in (geo_in.get("route") or []):
        if isinstance(st, dict) and st.get("name"):
            route.append({
                "name": str(st["name"]).upper()[:24],
                "lon": round(_safe_num(st.get("lon"), center[0], -180.0, 180.0), 3),
                "lat": round(_safe_num(st.get("lat"), center[1], -65.0, 75.0), 3),
            })
    if len(route) < 2:
        route = [
            {"name": "ORIGIN", "lon": round(lo0 + (lo1 - lo0) * 0.25, 2), "lat": round(la0 + (la1 - la0) * 0.35, 2)},
            {"name": "TARGET", "lon": round(lo0 + (lo1 - lo0) * 0.75, 2), "lat": round(la0 + (la1 - la0) * 0.65, 2)},
        ]

    return {
        "globe_borders": globe_borders,
        "detail": detail,
        "box": box,
        "center": center,
        "region_label": str(geo_in.get("region_label") or "OPERATION AREA").upper()[:28],
        "route": route,
    }


def build_spec_and_timeline(
    topic: str,
    niche: str,
    theme: str,
    chart_style: str,
    duration: float,
    pkg: dict[str, Any],
    geo_clean: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    dur = max(16.0, round(float(duration), 2))
    # Full VintageDossier PRO Act Allocation:
    # 1. Flip Calendar Opener -> 2. Orthographic Globe -> 3. Living Diorama ->
    # 4. Tactical Map Chart (Sketch/Relief/WarTable) -> 5. Evidence Cards -> 6. Pullback Globe
    cal_end = round(min(4.2, max(2.9, dur * 0.09)), 2)
    globe_end = round(min(cal_end + 8.5, max(cal_end + 5.0, dur * 0.25)), 2)
    dio_start = globe_end
    dio_end = round(min(dio_start + 7.5, max(dio_start + 4.2, dur * 0.38)), 2)
    chart_start = dio_end
    chart_end = round(min(chart_start + 9.0, max(chart_start + 5.2, dur * 0.54)), 2)
    cards_start = chart_end
    pullback_start = round(max(cards_start + 4.5, dur - max(4.2, dur * 0.11)), 2)

    cards_raw = pkg.get("cards") or []
    n_cards = max(1, len(cards_raw))
    cards_span = max(4.0, pullback_start - cards_start)
    per_card = cards_span / n_cards

    cards: list[dict[str, Any]] = []
    pins: list[dict[str, int]] = []
    strings: list[dict[str, Any]] = []
    ev: dict[str, Any] = {
        "L_open": {"kind": "type", "t": 0.25, "cps": 30, "text": f"ARCHIVE · {niche.upper()}"},
    }
    sfx: list[dict[str, Any]] = [
        {"name": "paper", "t": 0.08, "gain": 0.52},
        {"name": "flap0", "t": 1.15, "gain": 0.45},
        {"name": "flap1", "t": 1.48, "gain": 0.45},
        {"name": "flap2", "t": 1.82, "gain": 0.48},
        {"name": "pen", "t": round(cal_end + 0.35, 2), "gain": 0.44},
        {"name": "ink", "t": round(cal_end + 0.75, 2), "gain": 0.42},
        {"name": "paper", "t": round(dio_start + 0.12, 2), "gain": 0.5},
        {"name": "paper", "t": round(chart_start + 0.08, 2), "gain": 0.55},
        {"name": "pen", "t": round(chart_start + 0.7, 2), "gain": 0.46},
    ]

    cam: list[dict[str, Any]] = [
        {"t": 0.0, "x": 0, "y": 24, "z": 1.02, "tilt": 26, "roll": -2.0},
        {"t": round(cal_end - 0.35, 2), "x": 0, "y": 0, "z": 1.18, "tilt": 20, "roll": -0.6, "e": "soft"},
        {"t": round(cal_end + 0.65, 2), "x": 1750, "y": -40, "z": 0.94, "tilt": 10, "roll": 0.0, "e": "io"},
        {"t": round(globe_end - 0.4, 2), "x": 1750, "y": -40, "z": 1.12, "tilt": 6, "e": "soft"},
        {"t": round(dio_start + 0.55, 2), "x": 3480, "y": -40, "z": 1.15, "tilt": 0, "e": "io"},
        {"t": round(dio_end - 0.35, 2), "x": 3480, "y": -40, "z": 1.24, "tilt": 0, "e": "soft"},
        {"t": round(chart_start + 0.6, 2), "x": 1050, "y": 1780, "z": 0.78, "tilt": 16, "roll": -0.8, "e": "io"},
        {"t": round(chart_end - 0.45, 2), "x": 1050, "y": 1780, "z": 0.94, "tilt": 10, "e": "soft"},
    ]

    prev_pin: list[int] | None = None
    for i, raw in enumerate(cards_raw):
        cx = 1050 + i * 1180
        cy = 3150 + (0 if i % 2 == 0 else (-110 if i % 4 == 1 else 110))
        t0 = round(cards_start + i * per_card, 2)
        rot = round((-1.8 if i % 2 == 0 else 1.7) + (i % 3) * 0.25, 2)
        stat_to = 0
        try:
            stat_to = int(float(str(raw.get("stat_to") or 0).replace(",", "")))
        except Exception:
            stat_to = 0
        card = {
            "id": f"c{i+1}",
            "x": cx,
            "y": cy,
            "w": 920,
            "h": 540,
            "rot": rot,
            "t0": t0,
            "label": str(raw.get("label") or f"EVIDENCE {i+1:02d}").upper()[:36],
            "headline": str(raw.get("headline") or topic).upper()[:58],
            "stat_from": 0,
            "stat_to": stat_to if stat_to > 0 else 0,
            "stat_unit": str(raw.get("stat_unit") or "").upper()[:14],
            "stamp": str(raw.get("stamp") or "").upper()[:14],
            "red_tape": (i % 2 == 1),
        }
        cards.append(card)
        pin_xy = [cx, cy - 242]
        pins.append({"x": pin_xy[0], "y": pin_xy[1]})
        if prev_pin is not None:
            strings.append({"a": prev_pin, "b": pin_xy, "t": round(t0 + 0.15, 2), "dur": 0.72})
            sfx.append({"name": "string", "t": round(t0 + 0.18, 2), "gain": 0.44})
        prev_pin = pin_xy

        sfx.append({"name": "paper", "t": round(t0 + 0.05, 2), "gain": 0.54})
        sfx.append({"name": "pin", "t": round(t0 + 0.28, 2), "gain": 0.42})
        sfx.append({"name": "pen", "t": round(t0 + 0.9, 2), "gain": 0.45})
        ev[f"L_c{i+1}"] = {"kind": "type", "t": round(t0 + 0.28, 2), "cps": 30, "text": card["label"]}
        if card["stamp"]:
            sfx.append({"name": "stamp", "t": round(t0 + 1.5, 2), "gain": 0.6})

        cam.append({"t": round(t0 + 0.55, 2), "x": cx, "y": cy, "z": 0.96, "tilt": 11 if i % 2 == 0 else 8, "roll": 0.7 if i % 2 == 0 else -0.7, "e": "io"})
        cam.append({"t": round(min(pullback_start - 0.35, t0 + per_card - 0.3), 2), "x": cx, "y": cy, "z": 1.07, "tilt": 6, "roll": 0.0, "e": "soft"})

    # Final pullback to the engraved Globe with red pen circle
    cam.append({"t": round(pullback_start + 0.8, 2), "x": 1750, "y": -40, "z": 0.92, "tilt": 10, "roll": 0.0, "e": "io"})
    cam.append({"t": dur, "x": 1750, "y": -40, "z": 1.04, "tilt": 7, "roll": 0.0, "e": "soft"})
    sfx.append({"name": "pen", "t": round(pullback_start + 0.45, 2), "gain": 0.46})

    raw_date = pkg.get("date") or {}
    year = int(_safe_num(raw_date.get("year"), 125 if niche.lower() == "ancient" else 1900, 1, 2099))
    month = int(_safe_num(raw_date.get("month"), 4, 1, 12))
    day = int(_safe_num(raw_date.get("day"), 2, 1, 31))

    raw_dio = pkg.get("diorama") or {}
    diorama = {
        "caption": str(raw_dio.get("caption") or f"{niche.upper()} RECONSTRUCTION").upper()[:40],
        "label": str(raw_dio.get("label") or geo_clean["region_label"]).upper()[:26],
        "count_label": str(raw_dio.get("count_label") or "RECORDED").upper()[:20],
        "count_to": int(_safe_num(raw_dio.get("count_to"), 0, 0, 999999)),
        "sky": "#ece3cc",
        "sea0": "#c9bb9b",
        "sea1": "#9f8f70",
        "mode": "land" if (str(raw_dio.get("mode", "")).lower().startswith("l") or niche.lower() in ("ancient", "inventions", "universe")) else "sea",
        "t0": dio_start,
        "t1": dio_end,
    }

    spec = {
        "title": topic.upper()[:56],
        "niche": niche,
        "theme": theme,
        "duration": dur,
        "opener": f"FILE · {year:04d}/{month:02d}",
        "subtitle": str(pkg.get("subtitle") or f"{niche.upper()} INVESTIGATION").upper()[:42],
        "chart_style": chart_style,
        "date": {"year": year, "month": month, "day": day},
        "geo": geo_clean,
        "diorama": diorama,
        "cards": cards,
        "pins": pins,
        "strings": strings,
        "burns": [round(cal_end - 0.12, 2), round(chart_start - 0.1, 2)],
        "shakes": [{"t": 2.0, "amp": 8, "dur": 0.35}, {"t": round(chart_start, 2), "amp": 16, "dur": 0.45}],
        "cam": cam,
        "timing": {
            "cal_end": cal_end,
            "globe_end": globe_end,
            "dio_start": dio_start,
            "dio_end": dio_end,
            "chart_start": chart_start,
            "chart_end": chart_end,
            "cards_start": cards_start,
            "pullback_start": pullback_start,
        },
    }
    timeline = {"duration": dur, "ev": ev, "sfx": sfx, "flips": {"ff": {"t0": 0.0, "t1": 0.0}}}
    return spec, timeline


def cmd_plan(args: argparse.Namespace) -> int:
    wd = pathlib.Path(args.work_dir)
    wd.mkdir(parents=True, exist_ok=True)
    mr = _load("vb_mr", "uim_v2/00_model_router.py")
    st = _load("vb_st", "uim_v2/06_tts_captions_stitch.py")
    router = mr.ModelRouter()

    ledger_path = VD_ROOT / "02-videos" / "_ledger.md"
    theme = pick_fresh_theme(args.niche, ledger_path)
    chart_style = pick_chart_style(args.topic, args.niche)
    pkg = generate_full_package(router, args.topic, args.niche, args.target_minutes)

    narration = str(pkg["narration"]).strip()
    (wd / "script.txt").write_text(narration, encoding="utf-8")

    # Build REAL Natural Earth geo.json via fetch_geo.sh + make_geo.py
    geo_out = wd / "geo.json"
    geo_clean = build_real_geo_json(pkg.get("geo") or {}, geo_out)

    # Synthesize Charon TTS
    vo_wav = wd / "voice.wav"
    tts_res = st.synthesize_charon_tts(narration, vo_wav, voice_name="Charon")
    if not tts_res.get("ok") or not vo_wav.exists():
        raise RuntimeError(f"Charon TTS failed: {tts_res}")
    dur = max(16.0, round(float(st.get_wav_duration_sec(vo_wav)), 2))
    print(f"[vintage_bridge] TTS OK model={tts_res.get('model')} dur={dur:.2f}s")

    spec, timeline = build_spec_and_timeline(args.topic, args.niche, theme, chart_style, dur, pkg, geo_clean)
    (wd / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    (wd / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")

    # Generate pure-code procedural textures & SFX + studio mix (-14 LUFS)
    sfx_dir = wd / "sfx"
    mix_dir = wd / "mix_out"
    seed = int(datetime.now(timezone.utc).timestamp()) % 9999
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_textures.py"), str(ENGINE / "public"), "--seed", str(seed)], check=True)
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_textures_pro.py"), str(ENGINE / "public"), "--seed", str(seed)], check=True)
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_sfx_studio.py"), str(sfx_dir)], check=True)
    # Verify every timeline SFX cue maps to an actual generated .wav file (e.g. flap -> flap0)
    avail = {fp.stem for fp in sfx_dir.glob("*.wav")}
    valid_sfx = []
    for item in timeline.get("sfx", []):
        nm = str(item.get("name", ""))
        if nm in avail:
            valid_sfx.append(item)
        elif f"{nm}0" in avail:
            item["name"] = f"{nm}0"
            valid_sfx.append(item)
        else:
            print(f"[vintage_bridge] skipping unavailable sfx={nm}")
    timeline["sfx"] = valid_sfx
    (wd / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/mix_studio.py"), str(wd / "timeline.json"), str(vo_wav), str(sfx_dir), str(mix_dir)], check=True)

    fps = 30
    total_frames = max(360, int(round(dur * fps)))
    chunk_frames = max(900, math.ceil(total_frames / 20))
    chunks = []
    s = 0
    idx = 0
    while s < total_frames:
        e = min(total_frames - 1, s + chunk_frames - 1)
        chunks.append({"id": f"p{idx:02d}", "start": s, "end": e})
        s = e + 1
        idx += 1

    meta = {
        "topic": args.topic,
        "niche": args.niche,
        "theme": theme,
        "chart_style": chart_style,
        "duration": dur,
        "total_frames": total_frames,
        "chunks": chunks,
        "tts_model": tts_res.get("model"),
        "seed": seed,
        "geo_countries": geo_clean["globe_borders"],
    }
    (wd / "plan_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (wd / "chunks_json.txt").write_text(json.dumps(chunks), encoding="utf-8")

    # Sync spec.json + geo.json into Remotion source tree
    DYN_DIR.mkdir(parents=True, exist_ok=True)
    (DYN_DIR / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    (DYN_DIR / "geo.json").write_text(geo_out.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"[vintage_bridge] FULL PLAN OK theme={theme} chart={chart_style} dur={dur:.2f}s frames={total_frames} chunks={len(chunks)}")
    return 0


def cmd_stitch(args: argparse.Namespace) -> int:
    wd = pathlib.Path(args.work_dir)
    meta = json.loads((wd / "plan_meta.json").read_text(encoding="utf-8"))
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks_dir = pathlib.Path(args.chunks_in)
    list_txt = out_dir / "concat.txt"
    lines = []
    for ch in meta["chunks"]:
        f = chunks_dir / f"chunk_{ch['id']}.mp4"
        if not f.exists():
            raise FileNotFoundError(f"Missing rendered chunk: {f}")
        lines.append(f"file '{f.resolve()}'")
    list_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    final_mp4 = out_dir / "vintage_final.mp4"
    mix_wav = wd / "mix_out" / "mix.wav"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-i", str(mix_wav),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest",
        "-movflags", "+faststart", str(final_mp4),
    ], check=True)

    # Cloudflare Flux A/B thumbnails + flash-lite SEO
    ck = _load("vb_ck", "uim_v2/14_color_kit_and_blueprint.py")
    th = _load("vb_th", "uim_v2/18_thumbnails_and_seo_pack.py")
    color_sys = ck.get_niche_color_system(meta["niche"])
    seo = th.build_ab_thumbnails_and_seo(meta["topic"], meta["niche"], color_sys, out_dir, dry_run=False)

    # Upload MP4 + thumbnails to Google Drive
    orch = _load("vb_orch", "uim_v2/16_orchestrator_60min.py")
    drive_mp4 = orch.upload_to_drive_if_configured(final_mp4, meta["topic"])
    drive_thumbs = {}
    for tk in ("thumb_a", "thumb_b"):
        tp = pathlib.Path(seo["thumbnails"][tk]["path"])
        if tp.exists():
            drive_thumbs[tk] = orch.upload_to_drive_if_configured(tp, meta["topic"])

    report = {
        "schema": "uim_vintage_full_publish_pack_2.0",
        "meta": meta,
        "final_mp4": str(final_mp4),
        "bytes": final_mp4.stat().st_size,
        "seo_and_thumbnails": seo,
        "drive_mp4_upload": drive_mp4,
        "drive_thumbs_upload": drive_thumbs,
    }
    (out_dir / "publish_pack.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[vintage_bridge] STITCH OK bytes={final_mp4.stat().st_size} drive_mp4={drive_mp4.get('uploaded')} thumbs={ {k:v.get('source') for k,v in seo['thumbnails'].items()} }")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["plan", "stitch"], required=True)
    ap.add_argument("--work-dir", default="/tmp/uim_vintage_work")
    ap.add_argument("--topic", default="How the Romans moved 200-ton columns")
    ap.add_argument("--niche", default="ancient")
    ap.add_argument("--target-minutes", type=int, default=1)
    ap.add_argument("--chunks-in", default="/tmp/uim_vintage_work/chunks_in")
    ap.add_argument("--out-dir", default="/tmp/uim_vintage_work/final_out")
    args = ap.parse_args()
    if args.mode == "plan":
        return cmd_plan(args)
    return cmd_stitch(args)


if __name__ == "__main__":
    raise SystemExit(main())
