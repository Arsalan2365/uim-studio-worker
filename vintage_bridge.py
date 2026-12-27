#!/usr/bin/env python3
"""
vintage_bridge.py (FULL 60-Min Chapter-Parallel VintageDossier PRO Pipeline)
---------------------------------------------------------------------------
Supports 1-min to 60-min documentaries on 20 free GitHub Actions runners (Rs 0):
  - target_minutes <= 5  -> 1 chapter (full VintageDossier PRO act)
  - target_minutes >  5  -> ceil(target_minutes / 4) chapters (e.g. 60 min = 15 chapters x 4 min)
Each chapter gets its OWN unique VintageDossier PRO world:
  - Rotated theme from variety.tsx (8 themes)
  - Rotated tactical map chart (SketchChart / ReliefChart / WarTable)
  - Real Natural Earth geo.json (fetch_geo.sh + mirror guard + make_geo.py, fetched once)
  - Era-accurate Flip Calendar date (supports years 1..2099)
  - Living engraved Diorama (land or sea matched to topic/niche)
  - Evidence PaperCards + Pins + StringLines + Rolls + Stamps
  - Charon TTS + pure-code make_sfx_studio.py + mix_studio.py (-14 LUFS, zero ElevenLabs)
All chapters render simultaneously in parallel (max-parallel: 20, --crf=23 -> ~2.5-3.5 GB for 60 min),
each muxes its own stereo audio, and stitch performs a fast lossless FFmpeg concat + Drive + Flux thumbs.
"""
from __future__ import annotations

import argparse
import os
import vintage_critic as vc
import importlib.util
import json
import math
import pathlib
import re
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
    "rajTeak", "noirSteel", "navalNavy", "coldWarGrey", "desertKhaki", "bloodLeather", "ashDisaster", "classicSepia",
    "observatoryNight", "apolloGraphite", "eclipseUmber", "starAtlasBlue",
    "abyssalTrench", "arcticIce", "brassCompass", "salvageSlate",
    "terracottaRome", "papyrusNile", "marbleAthens", "bronzeMesopotamia",
    "velvetNoir", "gaslightFog", "cipherGreen", "midnightArchive",
    "blueprintCyan", "ironFoundry", "patentLinen", "copperWorkshop",
    "empireCrimson", "treatyOlive", "pressroomInk", "almanacAmber",
]
CHART_STYLES = ["sketch", "relief", "warTable", "blueprint", "nautical", "topographic", "starAtlas", "woodcut", "radar", "microfilm", "brassTable"]
OPENER_STYLES = ["calendar", "telegram", "newspaper", "casefile", "ledger", "postcard", "blueprint", "microfiche", "dossierCover", "logbook", "patent", "radioTranscript", "expeditionTag", "courtExhibit"]
ACT_ORDERS = ["classic", "map_first", "evidence_first"]
DESK_TINTS = ["teak", "slate", "olive", "mahogany", "baize", "blueprint", "obsidian", "charcoal", "parchment", "walnut"]
LEDGER_FILE = VD_ROOT / "02-videos" / "_ledger.md"


def _download_valid_landscape(url: str, out_jpg: pathlib.Path, ua: str) -> bool:
    import urllib.request
    from io import BytesIO
    try:
        req = urllib.request.Request(url, headers={"User-Agent": ua})
        with urllib.request.urlopen(req, timeout=25) as ir:
            raw = ir.read()
        if len(raw) < 20_000:
            return False
        try:
            from PIL import Image
            im = Image.open(BytesIO(raw)).convert("RGB")
            w, h = im.size
            if w < 600 or h < 360 or w < h * 1.05:
                return False
            im.save(out_jpg, format="JPEG", quality=90)
        except Exception:
            out_jpg.write_bytes(raw)
        return True
    except Exception:
        return False


def fetch_archival_photo(query: str, niche: str, out_jpg: pathlib.Path, used_urls: set[str]) -> str:
    """
    3-source public-domain archival photo chain (Rs 0, zero API keys):
      1. NASA Image API (first for universe/space topics, fallback otherwise)
      2. Wikimedia Commons API (primary for ancient/history/mystery/ocean/inventions/facts)
      3. Internet Archive image search (fallback across all niches)
    Returns winning URL (or "" -> graceful SVG diorama fallback).
    """
    import urllib.parse, urllib.request
    ua = "UniverseInMinuteStudio/2.1 (https://github.com/Arsalan2365/uim-studio-worker)"
    stop = {"how", "the", "did", "was", "were", "why", "what", "when", "where", "built", "moved", "made", "about", "into", "from", "with", "that", "this", "chapter", "part"}
    core_words = [w for w in re.sub(r"[^A-Za-z0-9 ]+", " ", query).split() if w.lower() not in stop and len(w) > 2]
    clean_q = " ".join(core_words[:5]) or query.strip()
    short_q = " ".join(core_words[:3]) or clean_q

    def try_nasa() -> str:
        for q_try in (clean_q, short_q):
            try:
                api = f"https://images-api.nasa.gov/search?q={urllib.parse.quote(q_try)}&media_type=image&page_size=6"
                data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": ua}), timeout=18).read().decode("utf-8"))
                for item in (data.get("collection", {}).get("items") or []):
                    for lnk in (item.get("links") or []):
                        url = str(lnk.get("href") or "")
                        if not url or url in used_urls or not url.lower().endswith((".jpg", ".jpeg", ".png")):
                            continue
                        if _download_valid_landscape(url, out_jpg, ua):
                            print(f"[vintage_bridge] archival OK source=nasa url={url[:90]}")
                            return url
            except Exception as exc:
                print(f"[vintage_bridge] nasa miss ({q_try}): {exc}")
        return ""

    def try_wikimedia() -> str:
        for q_try in (clean_q, short_q):
            try:
                api = (
                    "https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search"
                    f"&gsrnamespace=6&gsrsearch={urllib.parse.quote(q_try + ' filetype:bitmap')}&gsrlimit=8"
                    "&prop=imageinfo&iiprop=url|size|mime&iiurlwidth=1280"
                )
                data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": ua}), timeout=18).read().decode("utf-8"))
                pages = list((data.get("query") or {}).get("pages", {}).values())
                for pg in pages:
                    ii = (pg.get("imageinfo") or [{}])[0]
                    mime = str(ii.get("mime") or "")
                    url = str(ii.get("thumburl") or ii.get("url") or "")
                    if not url or url in used_urls or mime not in ("image/jpeg", "image/png"):
                        continue
                    if _download_valid_landscape(url, out_jpg, ua):
                        print(f"[vintage_bridge] archival OK source=wikimedia url={url[:90]}")
                        return url
            except Exception as exc:
                print(f"[vintage_bridge] wikimedia miss ({q_try}): {exc}")
        return ""

    def try_ia() -> str:
        for q_try in (clean_q, short_q):
            try:
                q_enc = urllib.parse.quote(f"{q_try} AND mediatype:image")
                api = f"https://archive.org/advancedsearch.php?q={q_enc}&fl[]=identifier&rows=6&output=json"
                data = json.loads(urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": ua}), timeout=18).read().decode("utf-8"))
                for doc in ((data.get("response") or {}).get("docs") or []):
                    ident = str(doc.get("identifier") or "").strip()
                    if not ident:
                        continue
                    url = f"https://archive.org/services/img/{ident}"
                    if url in used_urls:
                        continue
                    if _download_valid_landscape(url, out_jpg, ua):
                        print(f"[vintage_bridge] archival OK source=internet_archive url={url[:90]}")
                        return url
            except Exception as exc:
                print(f"[vintage_bridge] internet_archive miss ({q_try}): {exc}")
        return ""

    order = (try_nasa, try_wikimedia, try_ia) if (niche or "").lower() == "universe" else (try_wikimedia, try_ia, try_nasa)
    for fn in order:
        hit = fn()
        if hit:
            used_urls.add(hit)
            return hit
    print(f"[vintage_bridge] archival fallback -> SVG diorama (q={clean_q})")
    return ""


def read_ledger_text() -> str:
    try:
        return LEDGER_FILE.read_text(encoding="utf-8", errors="replace") if LEDGER_FILE.exists() else ""
    except Exception:
        return ""



def _load(name: str, rel: str):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _safe_num(val: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(val)
        if math.isfinite(v):
            return max(lo, min(hi, v))
    except Exception:
        pass
    return default


def ensure_natural_earth_maps() -> None:
    """Fetch Natural Earth GeoJSON once, with size check + jsDelivr/CloudFront mirrors."""
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    fetch_sh = VD_ROOT / "00-setup" / "tools" / "fetch_geo.sh"
    subprocess.run(["bash", str(fetch_sh), str(MAPS_DIR)], check=False)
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


def pick_theme_for_chapter(niche: str, ch_idx: int) -> str:
    niche_pref = {
        "ancient": ["terracottaRome", "papyrusNile", "marbleAthens", "bronzeMesopotamia", "rajTeak", "desertKhaki", "classicSepia", "almanacAmber"],
        "history": ["classicSepia", "empireCrimson", "treatyOlive", "pressroomInk", "coldWarGrey", "rajTeak", "bloodLeather", "desertKhaki"],
        "mystery": ["velvetNoir", "gaslightFog", "cipherGreen", "midnightArchive", "noirSteel", "bloodLeather", "coldWarGrey", "ashDisaster"],
        "ocean": ["abyssalTrench", "arcticIce", "brassCompass", "salvageSlate", "navalNavy", "ashDisaster", "noirSteel", "coldWarGrey"],
        "universe": ["observatoryNight", "apolloGraphite", "eclipseUmber", "starAtlasBlue", "noirSteel", "navalNavy", "coldWarGrey", "midnightArchive"],
        "inventions": ["blueprintCyan", "ironFoundry", "patentLinen", "copperWorkshop", "coldWarGrey", "rajTeak", "ashDisaster", "classicSepia"],
        "facts": ["almanacAmber", "pressroomInk", "patentLinen", "desertKhaki", "classicSepia", "coldWarGrey", "rajTeak", "marbleAthens"],
    }.get((niche or "history").lower(), THEMES_ORDER)
    return niche_pref[ch_idx % len(niche_pref)]


def pick_chart_style_for_chapter(ch_idx: int, niche: str = "history") -> str:
    niche_charts = {
        "history": ["sketch", "relief", "warTable", "nautical", "woodcut", "brassTable", "topographic"],
        "ancient": ["woodcut", "nautical", "topographic", "relief", "brassTable", "sketch"],
        "mystery": ["microfilm", "radar", "warTable", "sketch", "brassTable", "starAtlas"],
        "ocean": ["nautical", "relief", "topographic", "brassTable", "radar", "sketch"],
        "universe": ["starAtlas", "blueprint", "microfilm", "radar", "brassTable"],
        "inventions": ["blueprint", "woodcut", "sketch", "topographic", "microfilm", "brassTable"],
        "facts": ["sketch", "topographic", "nautical", "woodcut", "blueprint", "relief"],
    }.get((niche or "history").lower(), CHART_STYLES)
    return niche_charts[ch_idx % len(niche_charts)]


def generate_chapter_outline(router, topic: str, niche: str, n_chapters: int) -> list[dict[str, str]]:
    if n_chapters == 1:
        return [{"title": topic, "angle": "Complete self-contained documentary"}]
    prompt = (
        f"Break this {niche} documentary topic into EXACTLY {n_chapters} chronological, non-repeating chapters "
        f"for a ~{n_chapters * 4}-minute YouTube documentary.\n"
        f"Main Topic: {topic}\n"
        "Each chapter must cover a DISTINCT historical phase, location, engineering problem, figure, or turning point.\n"
        'Return strict JSON ONLY: {"chapters": [{"title": "4-7 words", "angle": "1 concise sentence focusing on concrete facts/place/date"}]}'
    )
    for role_try, wait_s in [("script_director", 3), ("workhorse", 0)]:
        parsed, used_m = router.generate_json(prompt, role=role_try, temperature=0.45, timeout=60, allow_lite_fallback=(role_try == "workhorse"))
        if isinstance(parsed, dict) and isinstance(parsed.get("chapters"), list) and len(parsed["chapters"]) >= 2:
            chs = parsed["chapters"][:n_chapters]
            while len(chs) < n_chapters:
                idx = len(chs) + 1
                chs.append({"title": f"{topic} — Part {idx}", "angle": f"Continuation part {idx} exploring verified facts and consequences."})
            print(f"[vintage_bridge] outline OK model={used_m} chapters={len(chs)}")
            return chs
        if wait_s:
            time.sleep(wait_s)
    return [{"title": f"{topic} — Chapter {i+1}", "angle": f"Distinct chronological phase {i+1} of {topic}."} for i in range(n_chapters)]


def generate_chapter_package(
    router,
    main_topic: str,
    niche: str,
    ch_idx: int,
    n_chapters: int,
    ch_title: str,
    ch_angle: str,
    ch_minutes: float,
    taste_ban_text: str = "",
) -> dict[str, Any]:
    words_target = max(135, min(680, int(round(ch_minutes * 145))))
    card_count = max(3, min(10, int(round(ch_minutes * 2.1))))
    prompt = (
        "You are producing a calm, mature Vintage Dossier documentary chapter for a USA/UK male 30-45 audience.\n"
        f"Main Topic: {main_topic} | Niche: {niche}\n"
        f"Chapter {ch_idx + 1} of {n_chapters}: {ch_title}\n"
        f"Focus: {ch_angle}\n"
        f"Target narration length: ~{words_target} words.\n"
        "STYLE RULES: Simple everyday English, short grounded sentences, concrete dates/numbers/places, "
        "NO AI filler words (delve, tapestry, testament, unravel, shrouded in mystery, buckle up).\n"
        + ("Do NOT say 'welcome back' or 'in the end'. Jump straight into a strong hook." if ch_idx == 0 else
           "Continue smoothly without repeating the intro. End with a memorable grounded takeaway." if ch_idx == n_chapters - 1 else
           "Continue smoothly without re-introducing the main topic.") + "\n"
        "Return strict JSON ONLY with ALL these keys:\n"
        "{\n"
        '  "narration": "Full spoken chapter narration",\n'
        '  "beat_order": ["globe", "photo", "map"],\n'
        '  "beat_cues": {\n'
        '    "globe": "exact 3-6 verbatim words from narration where the global location/route should appear",\n'
        '    "photo": "exact 3-6 verbatim words from narration where the archival scene/photo should appear",\n'
        '    "map": "exact 3-6 verbatim words from narration where the detailed regional map should appear"\n'
        '  },\n'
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
        f'  "cards": [ EXACTLY {card_count} objects: {{"label": "2-3 UPPERCASE WORDS", "headline": "4-8 UPPERCASE WORDS", "stat_to": 0, "stat_unit": "UNIT", "stamp": "VERIFIED or DISPUTED or empty", "spoken_cue": "exact 3-6 verbatim words from narration when this card pops"}} ]\n'
        "}\n"
        "Use REAL Natural Earth ADMIN country names (e.g. 'United Kingdom', 'United States of America', 'Italy', 'Egypt', 'India', 'France', 'Greece', 'Japan'). "
        "Keep box within [-180,-60,180,75] covering this chapter's region with padding."
        + (f"\n\n{taste_ban_text}\n" if taste_ban_text else "")
    )
    raw_m = ""
    for role_try, wait_s in [("script_director", 4), ("script_director", 5), ("workhorse", 0)]:
        parsed, used_m = router.generate_json(prompt, role=role_try, temperature=0.45, timeout=75, allow_lite_fallback=(role_try == "workhorse"))
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] ch{ch_idx:02d} package OK role={role_try} model={used_m} cards={len(parsed['cards'])}")
            return parsed
        if wait_s:
            time.sleep(wait_s)
    raw_txt, raw_m = router.generate_raw_text(prompt, role="script_director", max_output_tokens=4500, timeout=75, retries=1)
    if raw_txt and "{" in raw_txt and "}" in raw_txt:
        sub = raw_txt[raw_txt.find("{"):raw_txt.rfind("}") + 1]
        parsed = json.loads(sub)
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] ch{ch_idx:02d} package OK raw model={raw_m} cards={len(parsed['cards'])}")
            return parsed
    raise RuntimeError(f"ch{ch_idx:02d} script_director + workhorse failed (last_raw_model={raw_m!r})")


def build_real_geo_json(geo_in: dict[str, Any], out_geo_path: pathlib.Path) -> dict[str, Any]:
    make_geo = VD_ROOT / "00-setup" / "tools" / "make_geo.py"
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
    cmd = [
        "python3", str(make_geo), str(out_geo_path),
        "--globe-borders", ",".join(globe_borders),
        "--detail", ",".join(detail),
        "--box=" + ",".join(str(v) for v in box),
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



def detect_voice_pauses(vo_wav: pathlib.Path | None) -> list[float]:
    """Detect natural sentence pause midpoints in voice.wav using FFmpeg silencedetect (₹0 local CPU)."""
    if not vo_wav or not vo_wav.exists():
        return []
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(vo_wav),
             "-af", "silencedetect=noise=-36dB:d=0.22", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        )
        log = (proc.stderr or "") + "\n" + (proc.stdout or "")
        import re as _re
        pauses: list[float] = []
        s_start: float | None = None
        for line in log.splitlines():
            ms = _re.search(r"silence_start:\s*([0-9.]+)", line)
            if ms:
                s_start = float(ms.group(1))
            me = _re.search(r"silence_end:\s*([0-9.]+)", line)
            if me and s_start is not None:
                pauses.append(round((s_start + float(me.group(1))) / 2.0, 2))
                s_start = None
        return pauses
    except Exception:
        return []


def align_cue_time(narration: str, cue: str, duration: float, pauses: list[float]) -> float | None:
    """Map a verbatim spoken cue phrase in narration to its approximate spoken second, snapping to nearby pause."""
    nar = (narration or "").strip()
    c = (cue or "").strip()
    if not nar or not c or duration <= 1.0:
        return None
    import re as _re
    norm = lambda s: _re.sub(r"[^a-z0-9\s]", " ", s.lower()).split()
    nar_words = norm(nar)
    cue_words = norm(c)
    if not nar_words or not cue_words:
        return None
    # Try exact substring window first, then best token-overlap window
    pos_idx: int | None = None
    cw_len = min(len(cue_words), len(nar_words))
    for i in range(0, len(nar_words) - cw_len + 1):
        if nar_words[i:i + cw_len] == cue_words[:cw_len]:
            pos_idx = i
            break
    if pos_idx is None:
        cue_set = set(w for w in cue_words if len(w) >= 3)
        if not cue_set:
            return None
        best_score, best_i = 0, None
        win = max(3, min(8, len(cue_words) + 1))
        for i in range(0, max(1, len(nar_words) - win + 1)):
            ov = len(cue_set.intersection(nar_words[i:i + win]))
            if ov > best_score:
                best_score, best_i = ov, i
        if best_score >= max(1, min(2, len(cue_set))):
            pos_idx = best_i
    if pos_idx is None:
        return None
    est_t = (pos_idx / max(1, len(nar_words))) * duration
    # Snap gently to a nearby sentence pause (within ±0.9s) for editorial-crisp cuts
    if pauses:
        nearest = min(pauses, key=lambda pt: abs(pt - est_t))
        if abs(nearest - est_t) <= 0.9:
            est_t = nearest
    return round(max(0.0, min(duration - 1.0, est_t)), 2)


def build_spec_and_timeline(
    title: str,
    niche: str,
    theme: str,
    chart_style: str,
    duration: float,
    pkg: dict[str, Any],
    geo_clean: dict[str, Any],
    ch_idx: int,
    opener_style: str = "calendar",
    desk_tint: str = "teak",
    act_order: str = "classic",
    photo_file: str = "",
    narration: str = "",
    vo_wav: pathlib.Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    dur = max(16.0, round(float(duration), 2))
    cal_end = round(min(4.2, max(2.9, dur * 0.08)), 2)
    globe_end = round(min(cal_end + 14.0, max(cal_end + 5.0, dur * 0.24)), 2)
    dio_start = globe_end
    dio_end = round(min(dio_start + 12.0, max(dio_start + 4.5, dur * 0.38)), 2)
    chart_start = dio_end
    chart_end = round(min(chart_start + 16.0, max(chart_start + 5.5, dur * 0.56)), 2)
    cards_start = chart_end
    pullback_start = round(max(cards_start + 4.5, dur - max(4.5, min(8.0, dur * 0.09))), 2)

    cards_raw = pkg.get("cards") or []
    n_cards = max(1, len(cards_raw))
    cards_span = max(4.0, pullback_start - cards_start)
    per_card = cards_span / n_cards

    cards: list[dict[str, Any]] = []
    pins: list[dict[str, int]] = []
    strings: list[dict[str, Any]] = []
    ev: dict[str, Any] = {
        "L_open": {"kind": "type", "t": 0.25, "cps": 30, "text": f"FILE {ch_idx + 1:02d} · {niche.upper()}"},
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

    # Script-driven beat ordering: visits globe/photo/map/cards in the order chosen by the script!
    raw_order = [str(x).lower().strip() for x in (pkg.get("beat_order") or []) if str(x).lower().strip() in ("globe", "photo", "map")]
    order_seq = list(dict.fromkeys(raw_order))
    for need in ("globe", "photo", "map"):
        if need not in order_seq:
            order_seq.append(need)
    voice_pauses = detect_voice_pauses(vo_wav)
    beat_cues = pkg.get("beat_cues") if isinstance(pkg.get("beat_cues"), dict) else {}
    span_mid = max(14.0, cards_start - cal_end)
    slot_dur = span_mid / 3.0
    # Compute cue-aligned start times for globe/photo/map when available
    aligned_beats: list[tuple[float, str]] = []
    for s_idx, kind in enumerate(order_seq[:3]):
        cue_t = align_cue_time(narration, str(beat_cues.get(kind) or ""), dur, voice_pauses)
        if cue_t is not None and cal_end <= cue_t <= (cards_start - 3.0):
            aligned_beats.append((cue_t, kind))
        else:
            aligned_beats.append((round(cal_end + s_idx * slot_dur, 2), kind))
    aligned_beats.sort(key=lambda x: x[0])
    # Enforce monotonic order with >= 3.2s dwell per visual beat
    order_seq = [k for _, k in aligned_beats]
    min_dwell = min(3.5, span_mid / 3.2)
    clean_starts: list[float] = []
    prev_s = cal_end
    for idx_b, (raw_t, _) in enumerate(aligned_beats):
        max_allowed = cards_start - min_dwell * (3 - idx_b)
        st = round(max(prev_s, min(max_allowed, raw_t)), 2)
        clean_starts.append(st)
        prev_s = st + min_dwell
    slot_map: dict[str, tuple[float, float]] = {}
    for s_idx, kind in enumerate(order_seq):
        st = clean_starts[s_idx]
        en = clean_starts[s_idx + 1] if s_idx + 1 < len(clean_starts) else round(cards_start, 2)
        slot_map[kind] = (st, round(max(st + 2.5, en), 2))
    globe_start, globe_end = slot_map["globe"]
    dio_start, dio_end = slot_map["photo"]
    chart_start, chart_end = slot_map["map"]
    cam: list[dict[str, Any]] = [
        {"t": 0.0, "x": 0, "y": 24, "z": 1.02, "tilt": 26, "roll": -2.0},
        {"t": round(cal_end - 0.35, 2), "x": 0, "y": 0, "z": 1.18, "tilt": 20, "roll": -0.6, "e": "soft"},
    ]
    for kind in order_seq[:3]:
        a_t, b_t = slot_map[kind]
        if kind == "globe":
            cam.append({"t": round(a_t + 0.6, 2), "x": 1750, "y": -40, "z": 0.94, "tilt": 10, "roll": 0.0, "e": "io"})
            cam.append({"t": round(b_t - 0.4, 2), "x": 1750, "y": -40, "z": 1.12, "tilt": 6, "e": "soft"})
        elif kind == "photo":
            cam.append({"t": round(a_t + 0.55, 2), "x": 3480, "y": -40, "z": 1.15, "tilt": 0, "e": "io"})
            cam.append({"t": round(b_t - 0.35, 2), "x": 3480, "y": -40, "z": 1.24, "tilt": 0, "e": "soft"})
        else:
            cam.append({"t": round(a_t + 0.6, 2), "x": 1050, "y": 1780, "z": 0.78, "tilt": 16, "roll": -0.8, "e": "io"})
            cam.append({"t": round(b_t - 0.45, 2), "x": 1050, "y": 1780, "z": 0.94, "tilt": 10, "e": "soft"})

    # Compute cue-aligned start times for cards while preserving clean >= 2.8s dwell
    card_times: list[float] = []
    prev_ct = cards_start
    min_card_dwell = min(2.8, max(1.8, cards_span / max(1, n_cards)))
    for i, raw in enumerate(cards_raw):
        cue_t = align_cue_time(narration, str(raw.get("spoken_cue") or raw.get("headline") or ""), dur, voice_pauses)
        fallback_t = cards_start + i * per_card
        target_t = cue_t if (cue_t is not None and cards_start - 1.5 <= cue_t <= pullback_start - 2.0) else fallback_t
        max_ct = max(prev_ct, pullback_start - min_card_dwell * (n_cards - i))
        ct = round(max(prev_ct, min(max_ct, target_t)), 2)
        card_times.append(ct)
        prev_ct = ct + min_card_dwell

    prev_pin: list[int] | None = None
    for i, raw in enumerate(cards_raw):
        cx = 1050 + i * 1180
        cy = 3150 + (0 if i % 2 == 0 else (-110 if i % 4 == 1 else 110))
        t0 = card_times[i] if i < len(card_times) else round(cards_start + i * per_card, 2)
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
            "headline": str(raw.get("headline") or title).upper()[:58],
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
        "photo_file": photo_file,
    }

    spec = {
        "title": title.upper()[:56],
        "niche": niche,
        "theme": theme,
        "duration": dur,
        "opener": f"FILE {ch_idx + 1:02d} · {year:04d}/{month:02d}",
        "subtitle": str(pkg.get("subtitle") or f"{niche.upper()} INVESTIGATION").upper()[:42],
        "chart_style": chart_style,
        "opener_style": opener_style,
        "desk_tint": desk_tint,
        "act_order": act_order,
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

    target_min = max(1, min(60, int(args.target_minutes)))
    n_chapters = 1 if target_min <= 5 else min(20, math.ceil(target_min / 4))
    ch_minutes = target_min / n_chapters
    seed = int(datetime.now(timezone.utc).timestamp()) % 9999

    ensure_natural_earth_maps()
    sfx_dir = wd / "sfx"
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_sfx_studio.py"), str(sfx_dir)], check=True)
    avail_sfx = {fp.stem for fp in sfx_dir.glob("*.wav")}

    # Load Drive Taste Diary (last 50 videos) for Ban-First prompting & preset anti-repeat
    taste_ban_text = ""
    recent_bans: dict[str, set[str]] = {"themes": set(), "chart_styles": set(), "openers": set(), "desk_tints": set()}
    try:
        _dsvc = _build_drive_svc()
        if _dsvc is not None:
            _diary = vc.load_taste_diary(_dsvc)
            taste_ban_text, recent_bans = vc.build_taste_ban_context(_diary)
            print(f"[vintage_bridge] taste diary loaded entries={len(_diary.get('entries') or [])} bans={ {k: len(v) for k, v in recent_bans.items()} }")
    except Exception as _te:
        print(f"[vintage_bridge] taste diary load skipped: {_te}")

    def _pick_fresh(pool: list[str], preferred: str, ban_set: set[str], offset: int) -> str:
        if preferred not in ban_set:
            return preferred
        fresh = [x for x in pool if x not in ban_set]
        if fresh:
            return fresh[(seed + offset) % len(fresh)]
        return preferred

    outline = generate_chapter_outline(router, args.topic, args.niche, n_chapters)
    chapters_meta = []
    total_dur = 0.0

    for idx, ch in enumerate(outline):
        ch_id = f"ch{idx:02d}"
        ch_dir = wd / ch_id
        ch_dir.mkdir(parents=True, exist_ok=True)
        theme = _pick_fresh(list(THEMES_ORDER), pick_theme_for_chapter(args.niche, idx), recent_bans["themes"], idx)
        chart_style = _pick_fresh(CHART_STYLES, pick_chart_style_for_chapter(idx, args.niche), recent_bans["chart_styles"], idx)
        opener_style = _pick_fresh(OPENER_STYLES, OPENER_STYLES[(seed + idx) % len(OPENER_STYLES)], recent_bans["openers"], idx)
        base_tint = {"ancient": "olive", "ocean": "olive", "mystery": "slate", "universe": "slate"}.get(args.niche.lower(), DESK_TINTS[(seed + idx) % len(DESK_TINTS)])
        desk_tint = _pick_fresh(DESK_TINTS, base_tint, recent_bans["desk_tints"], idx)
        act_order = ACT_ORDERS[(seed + idx) % len(ACT_ORDERS)]

        pkg = generate_chapter_package(
            router, args.topic, args.niche, idx, n_chapters,
            str(ch.get("title") or args.topic), str(ch.get("angle") or ""), ch_minutes,
            taste_ban_text=taste_ban_text,
        )
        narration = str(pkg["narration"]).strip()
        (ch_dir / "script.txt").write_text(narration, encoding="utf-8")

        geo_out = ch_dir / "geo.json"
        geo_clean = build_real_geo_json(pkg.get("geo") or {}, geo_out)

        vo_wav = ch_dir / "voice.wav"
        tts_res = st.synthesize_charon_tts(narration, vo_wav, voice_name="Charon")
        if not tts_res.get("ok") or not vo_wav.exists():
            raise RuntimeError(f"{ch_id} Charon TTS failed: {tts_res}")
        dur = max(16.0, round(float(st.get_wav_duration_sec(vo_wav)), 2))
        total_dur += dur

        used_urls = set()
        archival_url = fetch_archival_photo(f"{ch.get('title') or args.topic}", args.niche, ch_dir / "archival.jpg", used_urls)
        photo_file = "archival.jpg" if archival_url else ""
        spec, timeline = build_spec_and_timeline(
            str(ch.get("title") or args.topic), args.niche, theme, chart_style, dur, pkg, geo_clean, idx,
            opener_style=opener_style, desk_tint=desk_tint, act_order=act_order, photo_file=photo_file,
            narration=narration, vo_wav=vo_wav
        )
        valid_sfx = []
        for item in timeline.get("sfx", []):
            nm = str(item.get("name", ""))
            if nm in avail_sfx:
                valid_sfx.append(item)
            elif f"{nm}0" in avail_sfx:
                item["name"] = f"{nm}0"
                valid_sfx.append(item)
        timeline["sfx"] = valid_sfx

        (ch_dir / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        (ch_dir / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")

        mix_dir = ch_dir / "mix_out"
        subprocess.run([
            "python3", str(VD_ROOT / "00-setup/tools/mix_studio.py"),
            str(ch_dir / "timeline.json"), str(vo_wav), str(sfx_dir), str(mix_dir),
        ], check=True)

        total_frames = max(360, int(round(dur * 30)))
        chapters_meta.append({
            "id": ch_id,
            "index": idx,
            "title": str(ch.get("title") or args.topic),
            "theme": theme,
            "chart_style": chart_style,
            "duration": dur,
            "total_frames": total_frames,
            "tts_model": tts_res.get("model"),
            "opener_style": opener_style,
            "desk_tint": desk_tint,
            "act_order": act_order,
            "archival_url": archival_url,
            "geo_countries": geo_clean["globe_borders"],
        })
        print(f"[vintage_bridge] {ch_id}/{n_chapters} READY theme={theme} chart={chart_style} dur={dur:.1f}s frames={total_frames}")

    job_id = str(getattr(args, "job_id", "") or "").strip()
    ntfy_topic = str(getattr(args, "ntfy_topic", "") or "").strip()
    aspect = str(getattr(args, "aspect", "16:9") or "16:9").strip()
    manifest = {
        "topic": args.topic,
        "niche": args.niche,
        "aspect": aspect,
        "job_id": job_id,
        "ntfy_topic": ntfy_topic,
        "target_minutes": target_min,
        "n_chapters": n_chapters,
        "total_duration": round(total_dur, 2),
        "seed": seed,
        "chapters": chapters_meta,
    }
    (wd / "plan_meta.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (wd / "chapters_json.txt").write_text(json.dumps([{"id": c["id"], "frames": c["total_frames"]} for c in chapters_meta]), encoding="utf-8")
    if job_id:
        try:
            svc = _build_drive_svc()
            if svc:
                jf = _ensure_job_folder(svc, job_id)
                st_p = wd / "status_plan.json"
                st_p.write_text(json.dumps({
                    "job_id": job_id,
                    "stage": "render",
                    "state": "running",
                    "runner": "github_vintage_20x",
                    "progress": 18,
                    "eta_min": max(15, n_chapters * 6),
                    "message": f"Plan ready ({n_chapters} ch, {total_dur/60:.1f} min). 20-runner VintageDossier render starting...",
                }, indent=2), encoding="utf-8")
                _upsert_drive_file(svc, jf, "status.json", st_p, "application/json")
        except Exception as e:
            print(f"[vintage_bridge] plan status.json skip: {e}")
    print(f"[vintage_bridge] FULL PLAN OK chapters={n_chapters} total_dur={total_dur/60:.2f} min job_id={job_id or 'none'}")
    return 0



def _build_drive_svc():
    raw = os.environ.get("GOOGLE_DRIVE_CREDENTIALS", "").strip()
    if not raw:
        return None
    from google.oauth2 import service_account  # type: ignore
    from googleapiclient.discovery import build  # type: ignore
    info = json.loads(raw)
    if "client_email" in info:
        creds = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/drive.file"])
    else:
        from google.oauth2.credentials import Credentials  # type: ignore
        from google.auth.transport.requests import Request  # type: ignore
        creds = Credentials.from_authorized_user_info(info)
        if not creds.valid and creds.refresh_token:
            creds.refresh(Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _ensure_job_folder(svc, job_id: str) -> str:
    def _ensure(name: str, parent_id: str | None = None) -> str:
        safe = name.replace("'", "\\'")
        q = f"mimeType='application/vnd.google-apps.folder' and name='{safe}' and trashed=false"
        if parent_id:
            q += f" and '{parent_id}' in parents"
        hits = svc.files().list(q=q, fields="files(id,name)", pageSize=5).execute().get("files", [])
        if hits:
            return hits[0]["id"]
        meta = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            meta["parents"] = [parent_id]
        return svc.files().create(body=meta, fields="id").execute()["id"]
    root_id = _ensure("UniverseInMinute_Studio")
    proj_id = _ensure("projects", root_id)
    return _ensure(job_id, proj_id)


def _upsert_drive_file(svc, folder_id: str, remote_name: str, local_path: pathlib.Path, mimetype: str) -> dict:
    from googleapiclient.http import MediaFileUpload  # type: ignore
    safe = remote_name.replace("'", "\\'")
    q = f"name='{safe}' and '{folder_id}' in parents and trashed=false"
    hits = svc.files().list(q=q, fields="files(id,webViewLink)", pageSize=5).execute().get("files", [])
    media = MediaFileUpload(str(local_path), mimetype=mimetype, resumable=(local_path.stat().st_size > 5 * 1024 * 1024))
    if hits:
        return svc.files().update(fileId=hits[0]["id"], media_body=media, fields="id,webViewLink").execute()
    return svc.files().create(body={"name": remote_name, "parents": [folder_id]}, media_body=media, fields="id,webViewLink").execute()


def _send_ntfy(topic: str, title: str, message: str) -> None:
    t = "".join(ch for ch in (topic or "") if ch.isalnum() or ch in "_-")
    if not t:
        return
    try:
        import urllib.request
        req = urllib.request.Request(
            f"https://ntfy.sh/{t}",
            data=message.encode("utf-8"),
            headers={"Title": title, "Priority": "high", "Tags": "clapper,white_check_mark"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        print(f"[vintage_bridge] ntfy skip: {e}")


def cmd_stitch(args: argparse.Namespace) -> int:
    wd = pathlib.Path(args.work_dir)
    manifest = json.loads((wd / "plan_meta.json").read_text(encoding="utf-8"))
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ch_in = pathlib.Path(args.chunks_in)
    list_txt = out_dir / "concat.txt"
    lines = []
    for ch in manifest["chapters"]:
        f = ch_in / f"{ch['id']}_final.mp4"
        if not f.exists():
            raise FileNotFoundError(f"Missing rendered chapter MP4: {f}")
        lines.append(f"file '{f.resolve()}'")
    list_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    final_mp4 = out_dir / "vintage_final.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-c", "copy", "-movflags", "+faststart", str(final_mp4),
    ], check=True)

    # Self-Critic: 100% FFmpeg defect scan + 12-frame 4x3 contact sheet + free Gemma 4 Vision
    used_styles = {
        "themes": list(dict.fromkeys(str(c.get("theme", "")) for c in manifest.get("chapters", []) if c.get("theme"))),
        "chart_styles": list(dict.fromkeys(str(c.get("chart_style", "")) for c in manifest.get("chapters", []) if c.get("chart_style"))),
        "openers": list(dict.fromkeys(str(c.get("opener_style", "")) for c in manifest.get("chapters", []) if c.get("opener_style"))),
        "desk_tints": list(dict.fromkeys(str(c.get("desk_tint", "")) for c in manifest.get("chapters", []) if c.get("desk_tint"))),
    }
    dur_total = float(manifest.get("total_duration") or 0.0)
    ffmpeg_scan = vc.run_ffmpeg_defect_scan(final_mp4, dur_total)
    sheet_jpg = out_dir / "critic_sheet_4x3.jpg"
    sheet_ok = vc.build_contact_sheet_12(final_mp4, sheet_jpg, dur_total)
    gemma_critic = vc.run_gemma_vision_critic(sheet_jpg, manifest["topic"], manifest["niche"], used_styles, ffmpeg_scan)
    auto_redo_enabled = str(getattr(args, "auto_redo", "false") or "false").strip().lower() in ("true", "1", "yes")
    critic_flag = "needs_redo" if (auto_redo_enabled and gemma_critic.get("recommend_redo")) else ("flagged_observe" if gemma_critic.get("recommend_redo") else "pass")
    critic_report = {
        "schema": "uim_self_critic_v1",
        "mode": "auto_redo" if auto_redo_enabled else "observe_and_log",
        "critic_flag": critic_flag,
        "topic": manifest["topic"],
        "niche": manifest["niche"],
        "used_styles": used_styles,
        "contact_sheet_ok": sheet_ok,
        "ffmpeg_scan": ffmpeg_scan,
        "gemma_vision": gemma_critic,
    }
    critic_json_p = out_dir / "critic_report.json"
    critic_json_p.write_text(json.dumps(critic_report, indent=2), encoding="utf-8")
    print(f"[vintage_bridge] CRITIC flag={critic_flag} model={gemma_critic.get('model_used')} score={gemma_critic.get('visual_score')} tech_pass={ffmpeg_scan.get('pass_technical')} frozen={ffmpeg_scan.get('frozen_count')} black={ffmpeg_scan.get('black_count')} silence={ffmpeg_scan.get('silence_count')}")

    ck = _load("vb_ck", "uim_v2/14_color_kit_and_blueprint.py")
    th = _load("vb_th", "uim_v2/18_thumbnails_and_seo_pack.py")
    color_sys = ck.get_niche_color_system(manifest["niche"])
    seo = th.build_ab_thumbnails_and_seo(manifest["topic"], manifest["niche"], color_sys, out_dir, dry_run=False)

    orch = _load("vb_orch", "uim_v2/16_orchestrator_60min.py")
    job_id = str(manifest.get("job_id") or "").strip()
    ntfy_topic = str(manifest.get("ntfy_topic") or "").strip()
    drive_mp4 = {"uploaded": False}
    drive_thumbs = {}
    if job_id:
        try:
            svc = _build_drive_svc()
            if svc:
                jf = _ensure_job_folder(svc, job_id)
                mp4_res = _upsert_drive_file(svc, jf, "Full_Movie_1080p.mp4", final_mp4, "video/mp4")
                drive_mp4 = {"uploaded": True, "id": mp4_res.get("id"), "webViewLink": mp4_res.get("webViewLink")}
                for tk, remote_jpg in (("thumb_a", "thumb_A.jpg"), ("thumb_b", "thumb_B.jpg")):
                    tp = pathlib.Path(seo["thumbnails"][tk]["path"])
                    if tp.exists():
                        jpg_p = out_dir / remote_jpg
                        from PIL import Image
                        Image.open(tp).convert("RGB").save(jpg_p, "JPEG", quality=92)
                        tr = _upsert_drive_file(svc, jf, remote_jpg, jpg_p, "image/jpeg")
                        drive_thumbs[tk] = {"uploaded": True, "id": tr.get("id"), "webViewLink": tr.get("webViewLink")}
                seo_p = out_dir / "seo.json"
                seo_p.write_text(json.dumps(seo, indent=2), encoding="utf-8")
                _upsert_drive_file(svc, jf, "seo.json", seo_p, "application/json")
                scripts = []
                for ch in manifest.get("chapters", []):
                    sp = wd / ch["id"] / "script.txt"
                    if sp.exists():
                        scripts.append(f"=== {ch['id'].upper()}: {ch.get('title','')} ===\n{sp.read_text(encoding='utf-8').strip()}")
                if scripts:
                    sc_p = out_dir / "script.txt"
                    sc_p.write_text("\n\n".join(scripts), encoding="utf-8")
                    _upsert_drive_file(svc, jf, "script.txt", sc_p, "text/plain")
                st_p = out_dir / "status.json"
                st_p.write_text(json.dumps({
                    "job_id": job_id,
                    "stage": "render",
                    "state": "completed",
                    "runner": "github_vintage_20x",
                    "progress": 100,
                    "eta_min": 0,
                    "video_filename": "Full_Movie_1080p.mp4",
                    "duration_sec": round(manifest.get("total_duration", 0), 2),
                    "chapters": manifest.get("n_chapters", 1),
                    "critic_flag": critic_flag,
                    "critic_score": gemma_critic.get("visual_score"),
                    "critic_tech_pass": ffmpeg_scan.get("pass_technical"),
                    "critic_note": gemma_critic.get("note", ""),
                    "message": "VintageDossier PRO render complete! Tab 4 mein MP4, SEO, thumbs & Self-Critic report ready.",
                }, indent=2), encoding="utf-8")
                _upsert_drive_file(svc, jf, "critic_report.json", critic_json_p, "application/json")
                if sheet_ok and sheet_jpg.exists():
                    _upsert_drive_file(svc, jf, "critic_sheet_4x3.jpg", sheet_jpg, "image/jpeg")
                _upsert_drive_file(svc, jf, "status.json", st_p, "application/json")
                _ntfy_title = "UIM Render Flagged (Self-Critic)" if critic_flag == "needs_redo" else "UniverseInMinute Render Complete!"
                _ntfy_msg = f"{manifest['topic']} ({manifest['total_duration']/60:.1f} min) | Critic: {gemma_critic.get('visual_score','?')}/10 ({critic_flag}) | Drive & Vercel ready."
                _send_ntfy(ntfy_topic, _ntfy_title, _ntfy_msg)
        except Exception as e:
            print(f"[vintage_bridge] job_id Drive sync failed, falling back: {e}")
    if not drive_mp4.get("uploaded"):
        drive_mp4 = orch.upload_to_drive_if_configured(final_mp4, manifest["topic"])
        for tk in ("thumb_a", "thumb_b"):
            tp = pathlib.Path(seo["thumbnails"][tk]["path"])
            if tp.exists():
                drive_thumbs[tk] = orch.upload_to_drive_if_configured(tp, manifest["topic"])

    # Update Drive Taste Diary (rolling last 50 videos)
    try:
        _tsvc = _build_drive_svc()
        if _tsvc is not None:
            _old_diary = vc.load_taste_diary(_tsvc)
            vc.append_taste_diary(
                _tsvc,
                _old_diary,
                {
                    "job_id": job_id,
                    "topic": manifest["topic"],
                    "niche": manifest["niche"],
                    "used_styles": used_styles,
                    "visual_score": gemma_critic.get("visual_score"),
                    "tech_pass": ffmpeg_scan.get("pass_technical"),
                    "ppt_feel": gemma_critic.get("ppt_feel"),
                    "weak_points": gemma_critic.get("weak_points") or [],
                    "what_worked": gemma_critic.get("what_worked") or [],
                    "avoid_next": gemma_critic.get("avoid_next") or [],
                    "critic_flag": critic_flag,
                },
                _upsert_drive_file,
                out_dir / "channel_taste_diary.json",
            )
    except Exception as _de:
        print(f"[vintage_bridge] taste diary update skipped: {_de}")

    report = {
        "schema": "uim_vintage_60min_publish_pack_3.0",
        "meta": manifest,
        "final_mp4": str(final_mp4),
        "bytes": final_mp4.stat().st_size,
        "critic_report": critic_report,
        "seo_and_thumbnails": seo,
        "drive_mp4_upload": drive_mp4,
        "drive_thumbs_upload": drive_thumbs,
    }
    (out_dir / "publish_pack.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[vintage_bridge] STITCH OK bytes={final_mp4.stat().st_size} chapters={manifest['n_chapters']} dur={manifest['total_duration']/60:.2f}m drive_mp4={drive_mp4.get('uploaded')} thumbs={ {k:v.get('source') for k,v in seo['thumbnails'].items()} }")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["plan", "stitch"], required=True)
    ap.add_argument("--work-dir", default="/tmp/uim_vintage_work")
    ap.add_argument("--topic", default="How the Romans moved 200-ton columns")
    ap.add_argument("--niche", default="ancient")
    ap.add_argument("--target-minutes", type=int, default=60)
    ap.add_argument("--aspect", default="16:9")
    ap.add_argument("--job-id", default="")
    ap.add_argument("--ntfy-topic", default="")
    ap.add_argument("--auto-redo", default="false")
    ap.add_argument("--chunks-in", default="/tmp/uim_vintage_work/chunks_in")
    ap.add_argument("--out-dir", default="/tmp/uim_vintage_work/final_out")
    args = ap.parse_args()
    if args.mode == "plan":
        return cmd_plan(args)
    return cmd_stitch(args)


if __name__ == "__main__":
    raise SystemExit(main())
