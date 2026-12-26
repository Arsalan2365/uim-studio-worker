"""UniverseInMinute v2 — Module 0: 7-Niche YouTube Data API v3 Outlier Scanner.

Zero paid APIs, zero OAuth required (uses public YOUTUBE_API_KEY only):
- Quota Shield: scans documentary channel Atom RSS feeds FIRST (0 search.list quota),
  falls back to 14-day search.list ONLY if fewer than `min_candidates` valid videos found.
- Computes 3 normalized outlier metrics per video against its OWN channel baseline:
    1. VPH (Views Per Hour): total views / hours since upload
    2. Outlier Multiplier: video views / channel trailing same-format median views
       (Shorts <120s never skew long-form >=120s medians)
    3. VSR (View-to-Subscriber Ratio): video views / channel subscriber count
- Outputs ranked outlier JSON ready for script/hook blueprints.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import pathlib
import re
import statistics
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

NICHE_SEED_HANDLES: dict[str, dict[str, Any]] = {
    "universe": {
        "query": "space universe astronomy documentary",
        "handles": ["Astrum", "Kurzgesagt", "SEA", "CoolWorldsLab", "PBSspacetime"],
    },
    "history": {
        "query": "history documentary full explained",
        "handles": ["HistoryMatters", "KingsandGenerals", "Oversimplified", "FallofCivilizations"],
    },
    "mystery": {
        "query": "unsolved mystery documentary explained",
        "handles": ["LEMMiNO", "BarelySociable", "Nexpo", "FascinatingHorror"],
    },
    "ocean": {
        "query": "deep ocean sea mystery documentary",
        "handles": ["RealScience", "NaturalWorldFacts", "DeepseaOddities", "EVNautilus"],
    },
    "ancient": {
        "query": "ancient civilization archaeology documentary",
        "handles": ["FallofCivilizations", "HistoryTime", "Invicta", "Toldinstone"],
    },
    "inventions": {
        "query": "engineering invention history documentary",
        "handles": ["RealEngineering", "MustardChannel", "PracticalEngineeringChannel", "BranchEducation"],
    },
    "general_facts": {
        "query": "science documentary explained",
        "handles": ["Veritasium", "Vox", "JohnnyHarris", "HalfasInteresting"],
    },
}

_ISO_DUR_RE = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def parse_iso_seconds(iso: str | None) -> int:
    m = _ISO_DUR_RE.match(str(iso or ""))
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def compute_outlier_tier(mult: float | None, vsr: float | None) -> str:
    if mult is not None and mult >= 10.0:
        return "10x+ Breakout"
    if mult is not None and mult >= 5.0:
        return "5x-9x Major"
    if mult is not None and mult >= 2.0:
        return "2x-4x Strong"
    if vsr is not None and vsr >= 3.0:
        return "High VSR"
    return "Normal"


def compute_composite_score(
    views: int,
    vph: float,
    vpd: float,
    like_ratio: float,
    mult: float | None,
    vsr: float | None,
) -> int:
    base = min(65.0, math.log10(max(10, views)) * 7.5 + min(15.0, math.log10(max(10, vpd)) * 3.0) + min(10.0, like_ratio * 200.0))
    if mult is not None:
        if mult >= 10.0:
            base += 22.0
        elif mult >= 5.0:
            base += 15.0
        elif mult >= 2.0:
            base += 8.0
    if vsr is not None:
        if vsr >= 3.0:
            base += 10.0
        elif vsr >= 1.5:
            base += 5.0
    if vph >= 5000:
        base += 6.0
    elif vph >= 1000:
        base += 3.0
    return max(1, min(99, round(base)))


def _http_json(url: str, timeout: int = 20) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _age_hours(published_at: str, now: dt.datetime) -> float:
    try:
        pub = dt.datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        return max(1.0, (now - pub).total_seconds() / 3600.0)
    except Exception:
        return 336.0


def fetch_rss_video_ids(handles: list[str], api_key: str, per_channel: int = 6) -> list[str]:
    vid_ids: list[str] = []
    for handle in handles:
        try:
            u = f"https://www.googleapis.com/youtube/v3/channels?part=id&forHandle={urllib.parse.quote(handle)}&key={urllib.parse.quote(api_key)}"
            cid = ((_http_json(u).get("items") or [{}])[0]).get("id", "")
            if not cid:
                continue
            xml_text = _http_text(f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(cid)}")
            root = ET.fromstring(xml_text)
            ns = {"yt": "http://www.youtube.com/xml/schemas/2015"}
            for el in root.findall(".//yt:videoId", ns)[:per_channel]:
                if el.text:
                    vid_ids.append(el.text.strip())
        except Exception:
            continue
    return list(dict.fromkeys(vid_ids))


def fetch_video_details(video_ids: list[str], api_key: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        if not batch:
            continue
        url = (
            "https://www.googleapis.com/youtube/v3/videos"
            f"?part=snippet,contentDetails,statistics&id={','.join(batch)}&key={urllib.parse.quote(api_key)}"
        )
        items.extend(_http_json(url).get("items") or [])
    return items


def enrich_and_rank_outliers(
    video_items: list[dict[str, Any]],
    api_key: str,
    target_sec: int = 900,
    min_views: int = 5000,
    channel_limit: int = 15,
    fetch_fn=_http_json,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    """Enrich candidate YouTube video items with VPH, Outlier Multiplier, VSR & rank."""
    now = now or dt.datetime.now(dt.timezone.utc)
    is_short_target = 0 < target_sec < 120

    uniq_ch_ids: list[str] = []
    for v in video_items:
        cid = (v.get("snippet") or {}).get("channelId", "")
        if cid and cid not in uniq_ch_ids:
            uniq_ch_ids.append(cid)
        if len(uniq_ch_ids) >= channel_limit:
            break

    baselines: dict[str, dict[str, Any]] = {}
    if uniq_ch_ids and api_key:
        c_url = (
            "https://www.googleapis.com/youtube/v3/channels"
            f"?part=statistics,contentDetails&id={','.join(uniq_ch_ids)}&key={urllib.parse.quote(api_key)}"
        )
        c_data = fetch_fn(c_url)
        ch_map: dict[str, dict[str, Any]] = {}
        for ch in c_data.get("items") or []:
            cid = ch.get("id", "")
            if not cid:
                continue
            ch_map[cid] = {
                "subs": int((ch.get("statistics") or {}).get("subscriberCount") or 0),
                "uploads": ((ch.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads", ""),
                "recent_ids": [],
            }

        all_recent_ids: list[str] = []
        for cid, info in ch_map.items():
            if not info["uploads"]:
                continue
            p_url = (
                "https://www.googleapis.com/youtube/v3/playlistItems"
                f"?part=contentDetails&playlistId={urllib.parse.quote(info['uploads'])}&maxResults=15&key={urllib.parse.quote(api_key)}"
            )
            p_data = fetch_fn(p_url)
            ids = [
                (it.get("contentDetails") or {}).get("videoId", "")
                for it in (p_data.get("items") or [])
            ]
            ids = [x for x in ids if x]
            info["recent_ids"] = ids
            all_recent_ids.extend(ids)

        vid_stats: dict[str, tuple[int, int]] = {}
        uniq_recent = list(dict.fromkeys(all_recent_ids))
        for i in range(0, len(uniq_recent), 50):
            batch = uniq_recent[i : i + 50]
            v_url = (
                "https://www.googleapis.com/youtube/v3/videos"
                f"?part=contentDetails,statistics&id={','.join(batch)}&key={urllib.parse.quote(api_key)}"
            )
            v_data = fetch_fn(v_url)
            for it in v_data.get("items") or []:
                vid_stats[it["id"]] = (
                    int((it.get("statistics") or {}).get("viewCount") or 0),
                    parse_iso_seconds((it.get("contentDetails") or {}).get("duration")),
                )

        for cid, info in ch_map.items():
            long_v, short_v, all_v = [], [], []
            for vid in info["recent_ids"]:
                if vid not in vid_stats:
                    continue
                views_x, dur_x = vid_stats[vid]
                if views_x <= 0:
                    continue
                all_v.append(views_x)
                if 0 < dur_x < 120:
                    short_v.append(views_x)
                elif dur_x >= 120:
                    long_v.append(views_x)
            baselines[cid] = {
                "subs": info["subs"],
                "median_long": int(statistics.median(long_v)) if long_v else 0,
                "median_short": int(statistics.median(short_v)) if short_v else 0,
                "median_all": int(statistics.median(all_v)) if all_v else 0,
            }

    ranked: list[dict[str, Any]] = []
    for v in video_items:
        sn = v.get("snippet") or {}
        st = v.get("statistics") or {}
        cd = v.get("contentDetails") or {}
        views = int(st.get("viewCount") or 0)
        if views < min_views:
            continue
        likes = int(st.get("likeCount") or 0)
        dur = parse_iso_seconds(cd.get("duration"))
        age_h = _age_hours(sn.get("publishedAt", ""), now)
        vph = round(views / age_h)
        vpd = round(views / max(0.5, age_h / 24.0))
        base = baselines.get(sn.get("channelId", ""), {})
        subs = int(base.get("subs") or 0)
        is_short = is_short_target or (0 < dur < 120)
        median = int((base.get("median_short") if is_short else base.get("median_long")) or base.get("median_all") or 0)
        vsr = round(views / subs, 2) if subs > 0 else None
        mult = round(views / median, 2) if median > 0 else None
        like_ratio = (likes / views) if views > 0 else 0.0
        score = compute_composite_score(views, vph, vpd, like_ratio, mult, vsr)
        ranked.append({
            "id": v.get("id", ""),
            "title": sn.get("title", ""),
            "channel": sn.get("channelTitle", ""),
            "duration_sec": dur,
            "views": views,
            "vph": vph,
            "views_per_day": vpd,
            "channel_median": median,
            "subs": subs,
            "outlier_mult": mult,
            "vsr": vsr,
            "outlier_tier": compute_outlier_tier(mult, vsr),
            "outlier_score": score,
            "published_at": sn.get("publishedAt", ""),
        })

    ranked.sort(
        key=lambda x: (
            x["outlier_score"],
            x["outlier_mult"] or 0.0,
            x["vph"],
            x["views"],
        ),
        reverse=True,
    )
    return ranked



EVERGREEN_SEEDS: dict[str, list[str]] = {
    "universe": [
        "Why Voyager 1 Still Works Billions of Miles Away",
        "What Happens If Earth Lost Its Magnetic Field",
        "How Scientists Actually Weighed the Entire Earth",
    ],
    "history": [
        "How One Forgotten Map Redrew Modern Europe",
        "Why the Roman Supply Chain Collapsed Overnight",
        "The Paper Crisis That Nearly Halted World War II",
    ],
    "mystery": [
        "The Unsolved Signal That Still Puzzles Astronomers",
        "Why an Entire Crew Abandoned the Mary Celeste",
        "The Missing Submarine Tracked by Sound Alone",
    ],
    "ocean": [
        "What Actually Survives Inside the Mariana Trench",
        "Why Deep-Sea Cables Keep Breaking Every Year",
        "How Submarines Navigate Without Any GPS Underwater",
    ],
    "ancient": [
        "How Roman Concrete Lasts Longer Than Modern Steel",
        "Why the Bronze Age Collapsed in Just One Lifetime",
        "How Ancient Builders Moved 80-Ton Stone Blocks",
    ],
    "inventions": [
        "How the Transistor Secretly Built the Modern World",
        "Why the Shipping Container Changed Every Economy",
        "How GPS Computes Your Exact Spot From Orbit",
    ],
    "general_facts": [
        "Why Airplanes Still Avoid Flying Over Tibet",
        "How One Time Zone Error Cost Millions in Trade",
        "Why Undersea Fiber Beats Satellites for Speed",
    ],
}

def _split_three_buckets(
    ranked: list[dict[str, Any]],
    rss_id_set: set[str],
    niche: str,
    top_n: int = 10,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split ranked results into exact 3 Vercel UI dropdown buckets: outliers, rss_feed, evergreen."""
    outliers_bucket: list[dict[str, Any]] = []
    rss_bucket: list[dict[str, Any]] = []
    for item in ranked:
        vid = str(item.get("video_id") or "")
        url = str(item.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else ""))
        mult = item.get("outlier_mult")
        vsr = item.get("vsr")
        is_breakout = (mult is not None and mult >= 2.0) or (vsr is not None and vsr >= 3.0)
        enriched = {**item, "url": url}
        if is_breakout:
            outliers_bucket.append({**enriched, "bucket": "outliers", "origin": enriched.get("outlier_tier") or "Outlier"})
        if vid in rss_id_set:
            rss_bucket.append({**enriched, "bucket": "rss", "origin": "Creator RSS"})

    rss_bucket.sort(key=lambda x: (x.get("published_at") or "", x.get("vph") or 0.0), reverse=True)
    evergreen_titles = EVERGREEN_SEEDS.get(niche, EVERGREEN_SEEDS["general_facts"])
    evergreen_bucket = [
        {"title": t, "bucket": "evergreen", "origin": "Evergreen", "score": 90, "hook": "Timeless"}
        for t in evergreen_titles
    ]
    return outliers_bucket[:top_n], rss_bucket[:top_n], evergreen_bucket


def scan_niche_outliers(
    niche: str,
    api_key: str,
    query: str = "",
    target_sec: int = 900,
    min_candidates: int = 10,
    top_n: int = 10,
    always_discover: bool = True,
) -> dict[str, Any]:
    """Scan RSS feeds PLUS always-on 14-day fresh YouTube search for rising/small breakout channels."""
    seed = NICHE_SEED_HANDLES.get(niche, NICHE_SEED_HANDLES["general_facts"])
    source = "rss_only"
    rss_ids = fetch_rss_video_ids(seed["handles"], api_key)
    rss_id_set = set(rss_ids)
    ids = list(rss_ids)

    # Always-on 14-day discovery search so small/rising breakout channels are caught daily!
    if always_discover or len(ids) < min_candidates:
        pub_after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = query.strip() or seed["query"]
        s_url = (
            "https://www.googleapis.com/youtube/v3/search"
            f"?part=id&type=video&order=viewCount&maxResults=30&relevanceLanguage=en&regionCode=US"
            f"&publishedAfter={urllib.parse.quote(pub_after)}&q={urllib.parse.quote(q)}&key={urllib.parse.quote(api_key)}"
        )
        try:
            s_data = _http_json(s_url)
            search_ids = [(it.get("id") or {}).get("videoId", "") for it in (s_data.get("items") or [])]
        except Exception:
            search_ids = []
        ids = list(dict.fromkeys(ids + [x for x in search_ids if x]))
        source = "rss_plus_14d_discovery" if search_ids else source

    details = fetch_video_details(ids[:40], api_key)
    ranked = enrich_and_rank_outliers(details, api_key, target_sec=target_sec)
    outliers_b, rss_b, evergreen_b = _split_three_buckets(ranked, rss_id_set, niche=niche, top_n=top_n)
    return {
        "niche": niche,
        "source": source,
        "target_sec": target_sec,
        "scanned": len(details),
        "outliers": outliers_b,
        "rss_feed": rss_b,
        "evergreen": evergreen_b,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="UniverseInMinute 7-Niche Outlier Scanner")
    ap.add_argument("--niche", default="universe", choices=sorted(NICHE_SEED_HANDLES.keys()))
    ap.add_argument("--query", default="")
    ap.add_argument("--target-sec", type=int, default=900)
    ap.add_argument("--top-n", type=int, default=10)
    ap.add_argument("--out", default="outliers.json")
    args = ap.parse_args()

    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("YOUTUBE_API_KEY missing in environment.")
    result = scan_niche_outliers(
        niche=args.niche,
        api_key=api_key,
        query=args.query,
        target_sec=args.target_sec,
        top_n=args.top_n,
    )
    out_path = pathlib.Path(args.out)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(result['outliers'])} outliers ({result['source']}) to {out_path}")


if __name__ == "__main__":
    main()
