"""Phase 3.9 Autonomous Documentary Brain & Canonical Episode Planner.

Turns a bare `(topic, category, target_duration_sec)` input into a complete,
self-contained, verifiable production directory containing:
- `evidence.json`: Live Wikipedia/archive evidence records (`EV-001`, ...).
- `canonical_episode_plan.json`: SINGLE source of truth for all chapters,
  shots, narration, evidence refs, assets, SHA-256s, licenses, moods, and budgets.
- `assets/chapter_<id>/`: Autonomously acquired Wikimedia/NASA assets with
  content-addressed cache, SHA-256 dedup, dimension check, and strict chapter isolation.
- `audio/chapter_<id>.wav`: Gemini Charon TTS narration with bounded duration feedback.
- `router_snapshot.json`: Honest model lifecycle and circuit-breaker state.

Render workers NEVER call Gemini or download assets — they read only this
canonical manifest and verify SHA-256 hashes before rendering.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
import subprocess
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

from ..acquisition.connectors.nasa_noaa import search_nasa_images
from ..acquisition.connectors.wikimedia import search_wikimedia_commons
from ..editing.gemini_tts import GEMINI_TTS_FALLBACK_MODEL, TTSConfig, synthesize_with_gemini_tts
from ..planning.topic_engine import get_category_profile
from ..routing.resilient_router import ResilientModelRouter
from dataclasses import asdict
from ..visual_intelligence.semantic_plates import generate_evidence_grounded_plates
from .research_intelligence import (
    build_evidence_graph,
    compute_adaptive_chapter_structure,
    build_researched_documentary_script,
    classify_visual_evidence,
    gather_public_research,
)
from ..visual_intelligence.editorial_engine import (
    AssetReuseLedger,
    build_chapter_shot_manifest,
    check_chapter_asset_isolation,
)

USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)

ALLOWED_AUTO_LICENSES = frozenset({"cc0", "public_domain", "government_pd", "cc_by", "cc_by_sa"})
MEASURED_DEFAULT_WPM = 132.0  # Updated from Phase 3.8.4 (115 WPM) + Phase 3.9 Run 52519434066 (136 WPM)
MIN_IMAGE_DIM = 400
MAX_DOWNLOAD_BYTES = 18 * 1024 * 1024

NASA_ALLOWED_CATEGORIES = frozenset({"space", "science", "earth", "astronomy", "planetary"})
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
    "how", "why", "what", "when", "where", "who", "was", "were", "are", "is",
    "of", "in", "on", "at", "to", "by", "an", "a", "its", "their", "his", "her",
    "ancient", "modern", "world", "story", "machine", "chapter", "history",
    "archive", "photo", "image", "file", "jpg", "jpeg", "png", "svg", "pdf",
})


def _topic_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9]{3,}", (text or "").lower())
    return {w for w in words if w not in _STOPWORDS}


def is_nasa_allowed_for_category(category: str) -> bool:
    return (category or "").strip().lower() in NASA_ALLOWED_CATEGORIES


def compute_asset_relevance_score(
    *,
    topic: str,
    query: str,
    asset_title: str,
    asset_attribution: str = "",
) -> float:
    """Score asset relevance via topic token overlap (0.0..1.0). Rejects generic false positives."""
    core_tokens = _topic_tokens(re.sub(r":.*$", "", topic))
    if not core_tokens:
        core_tokens = _topic_tokens(topic)
    query_tokens = _topic_tokens(query)
    haystack = _topic_tokens(f"{asset_title} {asset_attribution}")
    if not haystack or not core_tokens:
        return 0.0
    core_hits = len(core_tokens & haystack)
    if core_hits == 0:
        return 0.0
    core_ratio = core_hits / max(1, len(core_tokens))
    q_ratio = (len(query_tokens & haystack) / max(1, len(query_tokens))) if query_tokens else core_ratio
    return round(min(1.0, 0.70 * core_ratio + 0.30 * q_ratio), 3)


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract first valid JSON object even if wrapped in Markdown fences or prose."""
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    # Strip markdown code fences if present
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    # Balanced brace scan
    start = cleaned.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(cleaned)):
            ch = cleaned[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    cand = cleaned[start:i + 1]
                    try:
                        obj = json.loads(cand)
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        break
        start = cleaned.find("{", start + 1)
    return None



def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def _http_get_bytes(url: str, timeout: int = 25, max_bytes: int = MAX_DOWNLOAD_BYTES) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        chunks: list[bytes] = []
        total = 0
        while True:
            buf = resp.read(65536)
            if not buf:
                break
            total += len(buf)
            if total > max_bytes:
                raise ValueError(f"download_exceeds_cap:{total}>{max_bytes}")
            chunks.append(buf)
        return b"".join(chunks)


def _http_get_json(url: str, timeout: int = 20) -> dict[str, Any]:
    raw = _http_get_bytes(url, timeout=timeout, max_bytes=4 * 1024 * 1024)
    return json.loads(raw.decode("utf-8"))


def compute_chapter_structure(target_duration_sec: float) -> list[dict[str, Any]]:
    """Compute balanced chapter count, moods, and word budgets from target duration."""
    dur = max(30.0, float(target_duration_sec))
    if dur <= 65.0:
        n_ch = 2
    elif dur <= 180.0:
        n_ch = 3
    elif dur <= 420.0:
        n_ch = 5
    elif dur <= 900.0:
        n_ch = 6
    else:
        n_ch = max(6, min(12, int(round(dur / 300.0))))

    mood_cycle = ["mystery", "discovery", "engineering", "tension", "legacy", "investigation"]
    act_labels = [
        ("origins", "Origins & Context"),
        ("breakthrough", "The Breakthrough"),
        ("mechanism", "How It Works"),
        ("impact", "Turning Point & Impact"),
        ("legacy", "Enduring Legacy"),
        ("frontier", "Open Questions"),
    ]
    per_ch_sec = dur / n_ch
    per_ch_words = max(25, int(round((per_ch_sec / 60.0) * MEASURED_DEFAULT_WPM)))

    chapters: list[dict[str, Any]] = []
    for i in range(n_ch):
        act_key, act_title = act_labels[i % len(act_labels)]
        chapters.append({
            "chapter_id": f"c{i + 1:02d}",
            "index": i + 1,
            "act_key": act_key,
            "default_title": act_title,
            "mood": mood_cycle[i % len(mood_cycle)],
            "target_duration_sec": round(per_ch_sec, 2),
            "target_words": per_ch_words,
        })
    return chapters


def fetch_wikipedia_evidence(topic: str, *, max_articles: int = 5, timeout: int = 20) -> list[dict[str, Any]]:
    """Retrieve live Wikipedia primary summary evidence records (`EV-001`, ...)."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    evidence: list[dict[str, Any]] = []
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()

    try:
        search_url = (
            "https://en.wikipedia.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "list": "search",
                "srlimit": str(max(1, min(8, max_articles))),
                "srsearch": clean_topic,
            })
        )
        data = _http_get_json(search_url, timeout=timeout)
        hits = (data.get("query") or {}).get("search") or []
    except Exception as exc:
        return [{
            "id": "EV-000",
            "title": topic,
            "url": "",
            "excerpt": f"Live Wikipedia search unavailable: {exc}",
            "retrieval_date": today,
            "claim_status": "unknown",
            "source_provider": "wikipedia_api",
        }]

    for idx, hit in enumerate(hits[:max_articles], start=1):
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        excerpt = re.sub(r"<[^>]+>", "", str(hit.get("snippet", ""))).strip()
        page_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"

        # Try fetching richer lead extract via summary endpoint
        try:
            sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}"
            sum_data = _http_get_json(sum_url, timeout=timeout)
            full_ext = str(sum_data.get("extract", "")).strip()
            if len(full_ext) > len(excerpt):
                excerpt = full_ext
            content_urls = (sum_data.get("content_urls") or {}).get("desktop") or {}
            if content_urls.get("page"):
                page_url = str(content_urls["page"])
        except Exception:
            pass

        evidence.append({
            "id": f"EV-{idx:03d}",
            "title": title,
            "url": page_url,
            "excerpt": excerpt[:1200],
            "retrieval_date": today,
            "claim_status": "fact",
            "source_provider": "wikipedia_rest_api",
        })

    return evidence


def _trim_or_pad_words(text: str, target_words: int, *, min_ratio: float = 0.85, max_ratio: float = 1.15) -> str:
    """Keep chapter narration cleanly within word budget on sentence boundaries."""
    cleaned = " ".join((text or "").split())
    words = cleaned.split()
    max_w = int(round(target_words * max_ratio))
    if len(words) <= max_w:
        return cleaned
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    out: list[str] = []
    wc = 0
    for s in sentences:
        sw = len(s.split())
        if wc + sw <= max_w or wc == 0:
            out.append(s)
            wc += sw
        else:
            break
    return " ".join(out)


def _deterministic_evidence_script(
    topic: str,
    chapter_specs: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    *,
    category: str = "",
) -> list[dict[str, Any]]:
    """Domain-adaptive, evidence-grounded documentary script (eliminates repetitive boilerplate)."""
    ev_list = evidence if isinstance(evidence, list) else []
    graph = build_evidence_graph(topic, ev_list)
    researched = build_researched_documentary_script(
        topic=topic,
        chapter_specs=chapter_specs,
        evidence_graph=graph,
        category=category,
    )
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    caller_ev_ids = [str(e.get("id")) for e in ev_list if isinstance(e, dict) and e.get("id") and e.get("id") != "EV-000"]
    chapters_out: list[dict[str, Any]] = []
    for ch_res in researched["chapters"]:
        title = str(ch_res["title"])
        ev_refs = list(ch_res["evidence_ids"])
        if ev_refs == ["EV-000"] and caller_ev_ids:
            ev_refs = caller_ev_ids[:1]
        chapters_out.append({
            "chapter_id": ch_res["chapter_id"],
            "title": title[:56] if len(title) <= 56 else " ".join(title.split()[:6]),
            "eyebrow": str(ch_res.get("act_key") or "CHAPTER").replace("_", " ").upper(),
            "subtitle": f"Evidence-grounded narrative · {title}",
            "mood": ch_res["mood"],
            "target_duration_sec": ch_res["target_duration_sec"],
            "target_words": ch_res["target_words"],
            "word_count": ch_res["word_count"],
            "estimated_duration_sec": ch_res["estimated_duration_sec"],
            "narration": ch_res["narration"],
            "evidence_refs": ev_refs,
            "claim_ids": ch_res["claim_ids"],
            "source_urls": ch_res["source_urls"],
            "unsupported_claims_count": ch_res["unsupported_claims_count"],
            "asset_queries": [
                title,
                clean_topic,
                f"{clean_topic} archive",
                f"{clean_topic} diagram",
            ],
            "script_source": "evidence_grounded_fallback",
        })
    return chapters_out


def generate_chapters_script(
    *,
    topic: str,
    category: str,
    chapter_specs: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    router: ResilientModelRouter,
    api_key: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate chapter scripts via free-tier Gemini router, with honest fallback on HTTP 503."""
    ev_block = "\n".join(
        f"[{e['id']}] {e['title']} ({e['url']}): {e['excerpt'][:420]}"
        for e in evidence[:6]
    )
    ch_block = "\n".join(
        f"- {c['chapter_id']}: {c['default_title']} (mood={c['mood']}, target_words={c['target_words']}, target_sec={c['target_duration_sec']})"
        for c in chapter_specs
    )
    prompt = (
        f"Write a documentary script JSON for topic: \"{topic}\" (category: {category}).\n"
        f"Use ONLY facts grounded in the evidence below. Do NOT invent dates or quotes.\n\n"
        f"EVIDENCE:\n{ev_block}\n\n"
        f"CHAPTERS & WORD BUDGETS:\n{ch_block}\n\n"
        "Return STRICT JSON ONLY with schema:\n"
        '{"chapters": [{"chapter_id": "c01", "title": "Short Punchy Title", "eyebrow": "SHORT LABEL", '
        '"subtitle": "Short context line", "narration": "Exact narration matching target_words", '
        '"evidence_refs": ["EV-001"], "asset_queries": ["specific archival image query 1", "specific archival image query 2"]}]}\n'
    )
    outcome = router.generate_text(
        role="workhorse",
        prompt=prompt,
        system_instruction="You are a precise documentary scriptwriter. Output valid JSON only. No markdown fences.",
        max_output_tokens=3072,
        temperature=0.35,
        api_key=api_key,
    )
    fallback_reason = outcome.error or "model_unavailable"
    if outcome.ok and outcome.text:
        parsed = extract_json_object(outcome.text)
        if parsed is None:
            fallback_reason = "malformed_json_response"
        else:
            try:
                gen_chs = parsed.get("chapters") or []
                if len(gen_chs) != len(chapter_specs):
                    fallback_reason = f"chapter_count_mismatch:{len(gen_chs)}!={len(chapter_specs)}"
                else:
                    merged: list[dict[str, Any]] = []
                    for spec, gc in zip(chapter_specs, gen_chs):
                        narr = _trim_or_pad_words(str(gc.get("narration", "")), spec["target_words"])
                        if len(narr.split()) < 15:
                            raise ValueError("generated_narration_too_short")
                        merged.append({
                            "chapter_id": spec["chapter_id"],
                            "title": str(gc.get("title") or spec["default_title"]).strip(),
                            "eyebrow": str(gc.get("eyebrow") or spec["default_title"]).upper().strip(),
                            "subtitle": str(gc.get("subtitle") or topic).strip(),
                            "mood": spec["mood"],
                            "target_duration_sec": spec["target_duration_sec"],
                            "target_words": spec["target_words"],
                            "narration": narr,
                            "evidence_refs": list(gc.get("evidence_refs") or ([evidence[0]["id"]] if evidence else [])),
                            "asset_queries": list(gc.get("asset_queries") or [f"{topic} {spec['default_title']}"]),
                            "script_source": f"gemini:{outcome.model_id}",
                        })
                    return merged, {
                        "script_mode": "gemini_free_tier",
                        "model_id": outcome.model_id,
                        "ok": True,
                        "attempts": outcome.attempts,
                    }
            except Exception as exc:
                outcome.error = f"json_parse_failed:{exc}"

    # Honest fallback grounded strictly in live Wikipedia evidence
    fallback = _deterministic_evidence_script(topic, chapter_specs, evidence)
    return fallback, {
        "script_mode": "evidence_grounded_fallback",
        "model_id": outcome.model_id,
        "ok": False,
        "error": outcome.error,
        "fallback_reason": fallback_reason,
        "attempts": outcome.attempts,
    }


def _download_and_verify_image(url: str, dest: Path, *, timeout: int = 25) -> tuple[bool, dict[str, Any]]:
    """Download image, verify readable format & dimensions, and compute SHA-256."""
    try:
        raw = _http_get_bytes(url, timeout=timeout)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        with Image.open(dest) as im:
            im.verify()
        with Image.open(dest) as im:
            w, h = im.size
            fmt = (im.format or "").upper()
        if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
            dest.unlink(missing_ok=True)
            return False, {"reason": f"image_too_small:{w}x{h}"}
        if fmt not in ("JPEG", "PNG", "WEBP"):
            dest.unlink(missing_ok=True)
            return False, {"reason": f"unsupported_format:{fmt}"}
        return True, {
            "width": w,
            "height": h,
            "format": fmt,
            "bytes": len(raw),
            "sha256": _sha256_file(dest),
        }
    except Exception as exc:
        dest.unlink(missing_ok=True)
        return False, {"reason": str(exc)[:180]}



def _title_token_set(title: str) -> set[str]:
    clean = re.sub(r"^file:", "", (title or "").lower())
    clean = re.sub(r"\.(jpg|jpeg|png|webp|svg|tif|tiff)$", "", clean)
    toks = {t for t in re.findall(r"[a-z0-9]+", clean) if len(t) >= 3 and not t.isdigit()}
    return toks - {"the", "and", "for", "from", "with", "into", "over", "view", "photo", "image", "jpg", "png"}


def _title_token_jaccard(a: str, b: str) -> float:
    sa, sb = _title_token_set(a), _title_token_set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


def generate_procedural_chapter_plates(
    *,
    topic: str,
    chapter_id: str,
    chapter_title: str,
    category: str,
    ch_dir: Path,
    needed_count: int,
    existing_count: int = 0,
) -> list[dict[str, Any]]:
    """Synthesize topic-grounded, clearly labeled procedural plates when real assets < min_per_chapter."""
    from PIL import ImageDraw
    ch_dir.mkdir(parents=True, exist_ok=True)
    generated: list[dict[str, Any]] = []
    variants = ("technical_diagram", "chronology_timeline", "comparative_grid")

    for i in range(needed_count):
        slot = existing_count + i + 1
        variant = variants[(slot - 1) % len(variants)]
        out_path = ch_dir / f"{chapter_id}_proc_{slot:02d}.png"
        w, h = 1920, 1080
        im = Image.new("RGB", (w, h), (14, 18, 26))
        draw = ImageDraw.Draw(im)

        # Subtle engineering/editorial grid
        grid_col = (28, 36, 52)
        for gx in range(0, w, 96):
            draw.line([(gx, 0), (gx, h)], fill=grid_col, width=1)
        for gy in range(0, h, 96):
            draw.line([(0, gy), (w, gy)], fill=grid_col, width=1)

        accent = (232, 178, 72) if category in ("engineering", "history", "technology") else (96, 188, 240)
        muted = (148, 162, 184)

        if variant == "technical_diagram":
            cx, cy = 960, 540
            for r in (130, 220, 310, 390):
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=accent if r == 220 else (62, 78, 106), width=3 if r == 220 else 2)
            draw.line([(cx - 460, cy), (cx + 460, cy)], fill=(70, 86, 115), width=2)
            draw.line([(cx, cy - 420), (cx, cy + 420)], fill=(70, 86, 115), width=2)
            for deg in range(0, 360, 30):
                import math
                rad = math.radians(deg)
                x1, y1 = cx + int(math.cos(rad) * 205), cy + int(math.sin(rad) * 205)
                x2, y2 = cx + int(math.cos(rad) * 238), cy + int(math.sin(rad) * 238)
                draw.line([(x1, y1), (x2, y2)], fill=accent, width=2)
            label = f"SCHEMATIC PLATE {slot:02d}"
        elif variant == "chronology_timeline":
            y_axis = 560
            draw.line([(180, y_axis), (1740, y_axis)], fill=accent, width=4)
            for idx, px in enumerate(range(260, 1700, 340)):
                draw.ellipse([px - 18, y_axis - 18, px + 18, y_axis + 18], fill=accent, outline=(255, 255, 255), width=2)
                draw.rectangle([px - 110, y_axis - 150 - (idx % 2) * 50, px + 110, y_axis - 50 - (idx % 2) * 50], outline=(86, 104, 136), width=2)
                draw.line([(px, y_axis - 50 - (idx % 2) * 50), (px, y_axis - 18)], fill=muted, width=2)
            label = f"TIMELINE SCHEMATIC {slot:02d}"
        else:
            for col in range(3):
                x0 = 180 + col * 530
                draw.rectangle([x0, 260, x0 + 470, 820], outline=accent if col == 1 else (70, 86, 115), width=3 if col == 1 else 2)
                draw.line([(x0 + 36, 360), (x0 + 434, 360)], fill=(64, 78, 102), width=2)
                for row in range(4):
                    ry = 430 + row * 78
                    draw.rectangle([x0 + 36, ry, x0 + 340 + (row % 2) * 60, ry + 26], fill=(38, 49, 68))
            label = f"COMPARATIVE DIAGRAM {slot:02d}"

        # Explicit reconstruction label (honest provenance)
        draw.rectangle([72, 64, 720, 116], fill=(10, 14, 20), outline=accent, width=2)
        draw.text((92, 82), "PROCEDURAL ILLUSTRATION - SCHEMATIC RECONSTRUCTION", fill=accent)
        draw.text((72, 956), f"{label}  |  {chapter_title[:56]}  |  {topic[:48]}", fill=muted)

        im.save(out_path, format="PNG")
        generated.append({
            "asset_id": f"{chapter_id}_proc_{slot:02d}",
            "chapter_id": chapter_id,
            "title": f"Procedural {variant.replace('_', ' ')}: {chapter_title}",
            "path": str(out_path),
            "rel_path": f"assets/{chapter_id}/{out_path.name}",
            "source_provider": "procedural_illustration",
            "source_url": f"procedural://{chapter_id}/{variant}/{slot:02d}",
            "source_page_url": "",
            "license_status": "ORIGINAL_GENERATED",
            "license_verification": "ORIGINAL_SYNTHETIC_PLATE",
            "attribution": "UniverseInMinute Studio procedural schematic illustration",
            "is_reconstruction": True,
            "relevance_score": 0.75,
            "retrieved_at_utc": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
            "sha256": _sha256_file(out_path),
            "width": w,
            "height": h,
            "bytes": out_path.stat().st_size,
        })
    return generated



def _tokenize_rel(text: str) -> set[str]:
    toks = {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) >= 3}
    return toks - {"the", "and", "for", "from", "with", "into", "over", "that", "this", "was", "were", "file", "jpg", "png"}


def compute_narration_asset_relevance(narration_excerpt: str, asset: dict[str, Any]) -> float:
    """Compute token-overlap relevance score (0.0..1.0) between a shot's narration and an asset."""
    n_toks = _tokenize_rel(narration_excerpt)
    a_text = " ".join([
        str(asset.get("title") or ""),
        str(asset.get("semantic_terms") or ""),
        str(asset.get("attribution") or ""),
    ])
    a_toks = _tokenize_rel(a_text)
    if not n_toks or not a_toks:
        return 0.0
    overlap = len(n_toks & a_toks)
    return round(min(1.0, overlap / max(1.0, min(len(a_toks), 6.0))), 3)


def _reassign_chapter_shots_by_relevance(
    ch_shots: list[dict[str, Any]],
    ch_assets: list[dict[str, Any]],
    chapter_narration: str,
    episode_asset_counts: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Select replacement assets by narration-to-asset relevance while avoiding unjustified repeats.

    Never swaps an irrelevant asset for another arbitrary asset solely to avoid repetition.
    Tracks both adjacent and episode-wide reuse counts and records selection_reason.
    """
    if not ch_assets or not ch_shots:
        return ch_shots
    ep_counts = episode_asset_counts if episode_asset_counts is not None else {}
    words = (chapter_narration or "").split()
    n_shots = len(ch_shots)
    seg_len = max(1, len(words) // max(1, n_shots))
    prev_sha: str | None = None

    for idx, sh in enumerate(ch_shots):
        excerpt = " ".join(words[idx * seg_len : min(len(words), (idx + 2) * seg_len)]) or chapter_narration
        if bool(sh.get("is_recurring_motif")) and sh.get("narrative_justification"):
            cur_rel = str(sh.get("asset_file") or "")
            matched = next((a for a in ch_assets if a["rel_path"] == cur_rel), None)
            if matched:
                sha = matched["sha256"]
                sh["asset_id"] = sha
                sh["narration_relevance_score"] = compute_narration_asset_relevance(excerpt, matched)
                sh["selection_reason"] = "justified_recurring_motif"
                ep_counts[sha] = ep_counts.get(sha, 0) + 1
                prev_sha = sha
                continue

        # Score all chapter assets against this shot's narration excerpt
        scored = []
        for a in ch_assets:
            rel_score = compute_narration_asset_relevance(excerpt, a)
            sha = a["sha256"]
            is_adj = (sha == prev_sha)
            ep_used = ep_counts.get(sha, 0)
            # Strongly prefer non-adjacent + lower episode reuse, ranked by semantic relevance
            priority = (0 if is_adj else 1, round(rel_score - (0.08 * ep_used), 3), -ep_used)
            scored.append((priority, rel_score, a))
        scored.sort(key=lambda t: t[0], reverse=True)

        best_prio, best_rel, best_asset = scored[0]
        cur_rel_path = str(sh.get("asset_file") or "")
        cur_asset = next((a for a in ch_assets if a["rel_path"] == cur_rel_path), None)

        # Do not swap solely to avoid repetition if replacement has zero relevance & current was already relevant
        if (
            cur_asset is not None
            and cur_asset["sha256"] == prev_sha
            and best_rel == 0.0
            and compute_narration_asset_relevance(excerpt, cur_asset) > 0.0
        ):
            chosen = cur_asset
            chosen_rel = compute_narration_asset_relevance(excerpt, cur_asset)
            reason = "kept_relevant_no_relevant_alternative"
        else:
            chosen = best_asset
            chosen_rel = best_rel
            reason = (
                "highest_narration_relevance_non_adjacent"
                if chosen["sha256"] != prev_sha
                else "single_best_or_exhausted_chapter_pool"
            )

        sh["asset_file"] = chosen["rel_path"]
        sh["asset_id"] = chosen["sha256"]
        sh["narration_relevance_score"] = chosen_rel
        sh["selection_reason"] = reason
        ep_counts[chosen["sha256"]] = ep_counts.get(chosen["sha256"], 0) + 1
        prev_sha = chosen["sha256"]

    return ch_shots


def _de_repeat_chapter_shots(ch_shots: list[dict[str, Any]], ch_assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Eliminate unjustified adjacent duplicate asset assignments when >= 2 unique assets exist."""
    if len(ch_assets) < 2 or len(ch_shots) < 2:
        return ch_shots
    pool = [a["rel_path"] for a in ch_assets]
    sha_by_rel = {a["rel_path"]: a["sha256"] for a in ch_assets}
    prev_key = None
    rr = 0
    for sh in ch_shots:
        cur = str(sh.get("asset_file") or sh.get("asset_id") or "")
        if not cur or cur == prev_key:
            for offset in range(len(pool)):
                cand = pool[(rr + offset) % len(pool)]
                if cand != prev_key:
                    sh["asset_file"] = cand
                    sh["asset_id"] = sha_by_rel.get(cand, cand)
                    rr = (rr + offset + 1) % len(pool)
                    prev_key = cand
                    break
        else:
            if cur in sha_by_rel:
                sh["asset_id"] = sha_by_rel[cur]
            prev_key = cur
    return ch_shots


def acquire_chapter_assets(
    *,
    topic: str,
    chapters: list[dict[str, Any]],
    assets_dir: Path,
    cache_dir: Path | None = None,
    min_per_chapter: int = 3,
    max_per_chapter: int = 5,
    allow_nasa: bool = False,
    allow_procedural_fallback: bool = True,
    category: str = "engineering",
    evidence: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Autonomously fetch, verify, deduplicate, and chapter-isolate archival images."""
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(cache_dir) if cache_dir else (assets_dir / "_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    by_chapter: dict[str, list[dict[str, Any]]] = {}
    audit_failures: list[dict[str, Any]] = []
    uncertain_licenses: list[dict[str, Any]] = []

    for ch in chapters:
        cid = ch["chapter_id"]
        ch_dir = assets_dir / cid
        ch_dir.mkdir(parents=True, exist_ok=True)
        base_t = re.sub(r":.*$", "", topic).strip()
        ch_t = re.sub(r"[^a-zA-Z0-9 ]+", " ", str(ch.get("title") or "")).strip()
        queries = list(ch.get("asset_queries") or []) + [
            q for q in (
                ch_t,
                base_t,
                f"{base_t} diagram",
                f"{base_t} museum",
                f"{base_t} reconstruction",
                f"{base_t} archive",
                f"{base_t} blueprint",
            ) if q
        ]
        collected: list[dict[str, Any]] = []

        for q in queries:
            if len(collected) >= max_per_chapter:
                break
            candidates = []
            wm_items, wm_fail = search_wikimedia_commons(q, limit=5, timeout=20)
            audit_failures.extend(wm_fail)
            candidates.extend(wm_items)

            if allow_nasa and len(candidates) < 3:
                ns_items, ns_fail = search_nasa_images(q, limit=3, timeout=20)
                audit_failures.extend(ns_fail)
                candidates.extend(ns_items)

            for item in candidates:
                if len(collected) >= max_per_chapter:
                    break
                mime = (item.mime_type or "").lower()
                if mime not in ("image/jpeg", "image/png", "image/webp", ""):
                    continue
                rel_score = compute_asset_relevance_score(
                    topic=topic,
                    query=q,
                    asset_title=item.title,
                    asset_attribution=item.attribution_text,
                )
                if rel_score < 0.25:
                    audit_failures.append({
                        "chapter_id": cid,
                        "source_url": item.source_url,
                        "title": item.title,
                        "reason": f"low_relevance_score:{rel_score}",
                    })
                    continue
                if item.license_status not in ALLOWED_AUTO_LICENSES:
                    uncertain_licenses.append({
                        "chapter_id": cid,
                        "title": item.title,
                        "source_url": item.source_url,
                        "license_status": item.license_status,
                        "verification_status": "HOLD_UNCERTAIN_LICENSE",
                    })
                    continue

                ext = ".png" if "png" in mime or item.source_url.lower().endswith(".png") else ".jpg"
                url_hash = hashlib.sha256(item.source_url.encode("utf-8")).hexdigest()[:16]
                cached_path = cache_dir / f"{url_hash}{ext}"

                if cached_path.exists():
                    try:
                        with Image.open(cached_path) as im:
                            w, h = im.size
                            fmt = (im.format or "").upper()
                        meta = {
                            "width": w, "height": h, "format": fmt,
                            "bytes": cached_path.stat().st_size,
                            "sha256": _sha256_file(cached_path),
                        }
                        ok = True
                    except Exception:
                        ok, meta = _download_and_verify_image(item.source_url, cached_path)
                else:
                    ok, meta = _download_and_verify_image(item.source_url, cached_path)

                if not ok:
                    audit_failures.append({"chapter_id": cid, "source_url": item.source_url, "reason": meta.get("reason")})
                    continue
                if meta["sha256"] in seen_hashes:
                    continue
                # Semantic title deduplication within the same chapter
                if any(_title_token_jaccard(item.title, ex["title"]) >= 0.85 for ex in collected):
                    continue
                seen_hashes.add(meta["sha256"])

                final_path = ch_dir / f"{cid}_plate_{len(collected) + 1:02d}{ext}"
                final_path.write_bytes(cached_path.read_bytes())

                collected.append({
                    "asset_id": f"{cid}_p{len(collected) + 1:02d}",
                    "chapter_id": cid,
                    "title": item.title,
                    "path": str(final_path),
                    "rel_path": f"assets/{cid}/{final_path.name}",
                    "source_provider": item.source_provider,
                    "source_url": item.source_url,
                    "source_page_url": item.source_page_url,
                    "license_status": item.license_status,
                    "license_verification": "PARTIAL_AUTOMATED" if item.source_verification_status == "partial" else "HOLD_UNCERTAIN",
                    "attribution": item.attribution_text,
                    "relevance_score": rel_score,
                    "retrieved_at_utc": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
                    "sha256": meta["sha256"],
                    "width": meta["width"],
                    "height": meta["height"],
                    "bytes": meta["bytes"],
                })

        if allow_procedural_fallback and len(collected) < min_per_chapter and evidence:
            needed = min_per_chapter - len(collected)
            sem_plates = generate_evidence_grounded_plates(
                topic=topic,
                chapter_id=cid,
                chapter_title=str(ch.get("title") or cid),
                category=category,
                evidence=evidence,
                chapter_evidence_refs=list(ch.get("evidence_refs") or []),
                ch_dir=ch_dir,
                needed_count=needed,
                existing_count=len(collected),
            )
            collected.extend(sem_plates)
        by_chapter[cid] = collected

    report = {
        "total_assets": sum(len(v) for v in by_chapter.values()),
        "per_chapter_counts": {k: len(v) for k, v in by_chapter.items()},
        "chapters_below_min": [k for k, v in by_chapter.items() if len(v) < min_per_chapter],
        "uncertain_licenses_skipped": len(uncertain_licenses),
        "download_or_api_failures": len(audit_failures),
        "uncertain_samples": uncertain_licenses[:8],
        "failure_samples": audit_failures[:8],
    }
    return by_chapter, report


def build_autonomous_episode(
    *,
    topic: str,
    category: str,
    target_duration_sec: float,
    out_dir: Path,
    api_key: str | None = None,
    voice_name: str = "Charon",
    synthesize_tts: bool = True,
    max_tts_revisions: int = 1,
    allow_network_assets: bool = True,
    allow_model_fallback: bool = False,
) -> dict[str, Any]:
    """End-to-end Phase 3.9 autonomous planning job producing one canonical manifest."""
    category = get_category_profile(category).category

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    router = ResilientModelRouter(state_path=out_dir / "router_state.json", allow_network_calls=True)
    chapter_specs = compute_chapter_structure(target_duration_sec)
    tts_checkpoint_path_pre = out_dir / "tts_checkpoint.json"
    draft_chapters_path = out_dir / "draft_chapters.json"
    evidence_path = out_dir / "evidence.json"

    resuming_from_pause = False
    if tts_checkpoint_path_pre.exists() and draft_chapters_path.exists() and evidence_path.exists():
        try:
            ck = json.loads(tts_checkpoint_path_pre.read_text(encoding="utf-8"))
            if str(ck.get("status", "")).startswith("paused_"):
                resuming_from_pause = True
        except Exception:
            resuming_from_pause = False

    if resuming_from_pause:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        saved = json.loads(draft_chapters_path.read_text(encoding="utf-8"))
        chapters = saved["chapters"]
        script_meta = dict(saved.get("script_meta") or {})
        script_meta["resumed_from_checkpoint"] = True
    else:
        evidence = fetch_wikipedia_evidence(topic, max_articles=max(4, len(chapter_specs)))
        evidence_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        chapters, script_meta = generate_chapters_script(
            topic=topic,
            category=category,
            chapter_specs=chapter_specs,
            evidence=evidence,
            router=router,
            api_key=api_key,
        )
        draft_chapters_path.write_text(
            json.dumps({"chapters": chapters, "script_meta": script_meta}, indent=2),
            encoding="utf-8",
        )

    if allow_network_assets:
        assets_by_ch, asset_report = acquire_chapter_assets(
            topic=topic,
            chapters=chapters,
            assets_dir=out_dir / "assets",
            cache_dir=out_dir / "assets_cache",
            allow_nasa=is_nasa_allowed_for_category(category),
            category=category,
            evidence=evidence,
        )
    else:
        assets_by_ch, asset_report = {c["chapter_id"]: [] for c in chapters}, {"total_assets": 0, "skipped": True}

    # TTS synthesis with stable hash caching, resumable checkpoint & bounded duration loop
    tts_history: list[dict[str, Any]] = []
    tts_checkpoint_path = out_dir / "tts_checkpoint.json"
    tts_cache_dir = out_dir / "audio_cache"
    if synthesize_tts:
        if not (api_key or "").strip():
            raise ValueError("GEMINI_API_KEY is required when synthesize_tts=True")
        tts_cfg = TTSConfig(
            voice_name=voice_name,
            style="Calm, authoritative documentary narration, measured natural pace",
            fallback_model=GEMINI_TTS_FALLBACK_MODEL if allow_model_fallback else None,
            allow_free_tier_fallback=allow_model_fallback,
            max_retries=3,
            retry_base_delay_sec=3.0,
        )
        checkpoint_chapters: dict[str, Any] = {}
        if tts_checkpoint_path.exists():
            try:
                checkpoint_chapters = (json.loads(tts_checkpoint_path.read_text(encoding="utf-8"))).get("chapters") or {}
            except Exception:
                checkpoint_chapters = {}

        def _write_checkpoint(status: str, resume_from: str | None = None, cooldown_sec: float | None = None) -> None:
            tts_checkpoint_path.write_text(
                json.dumps({
                    "status": status,
                    "voice": voice_name,
                    "model": tts_cfg.primary_model,
                    "resume_from_chapter": resume_from,
                    "cooldown_sec": cooldown_sec,
                    "chapters": checkpoint_chapters,
                }, indent=2),
                encoding="utf-8",
            )

        for rev in range(max_tts_revisions + 1):
            total_actual = 0.0
            for ch_idx, ch in enumerate(chapters):
                cid = ch["chapter_id"]
                wav_path = audio_dir / f"{cid}.wav"
                try:
                    receipt = synthesize_with_gemini_tts(
                        ch["narration"],
                        wav_path,
                        api_key=api_key,
                        config=tts_cfg,
                        cache_dir=tts_cache_dir,
                    )
                except Exception as exc:
                    q_status = getattr(exc, "quota_status", "error")
                    ra_sec = getattr(exc, "retry_after_sec", None)
                    checkpoint_chapters[cid] = {
                        "chapter_id": cid,
                        "model": tts_cfg.primary_model,
                        "voice": voice_name,
                        "status": "failed",
                        "quota_status": q_status,
                        "fallback_status": "blocked_no_silent_fallback" if not allow_model_fallback else "attempted",
                        "error": str(exc)[:240],
                    }
                    _write_checkpoint(
                        f"paused_{q_status}",
                        resume_from=cid,
                        cooldown_sec=ra_sec,
                    )
                    raise
                if not receipt.get("cache_hit") and (ch_idx < len(chapters) - 1):
                    # Respect free-tier 3 RPM spacing only after a live API synthesis
                    time.sleep(21.0)
                dur = float(receipt.get("duration_sec") or _probe_audio_duration(wav_path))
                ch["audio_rel_path"] = f"audio/{cid}.wav"
                ch["audio_sha256"] = receipt.get("audio_sha256") or _sha256_file(wav_path)
                ch["actual_duration_sec"] = round(dur, 3)
                ch["word_count"] = len(ch["narration"].split())
                ch["measured_wpm"] = round(ch["word_count"] / max(0.01, dur / 60.0), 1)
                ch["tts_receipt"] = {
                    "model": receipt.get("model"),
                    "voice": receipt.get("voice"),
                    "duration_sec": round(dur, 3),
                    "audio_sha256": ch["audio_sha256"],
                    "attempts": receipt.get("attempts"),
                    "quota_status": receipt.get("quota_status"),
                    "fallback_status": receipt.get("fallback_status"),
                    "cache_hit": receipt.get("cache_hit"),
                }
                checkpoint_chapters[cid] = ch["tts_receipt"] | {"chapter_id": cid, "status": "completed"}
                _write_checkpoint("in_progress")
                print("[TTS] %s: %.2fs (%.1f wpm, %d words, cache_hit=%s)" % (
                    cid, dur, ch["measured_wpm"], ch["word_count"], receipt.get("cache_hit")
                ), flush=True)
                total_actual += dur
            _write_checkpoint("completed")

            drift_pct = ((total_actual - target_duration_sec) / target_duration_sec) * 100.0
            tts_history.append({
                "revision": rev,
                "total_actual_sec": round(total_actual, 3),
                "target_sec": round(target_duration_sec, 3),
                "drift_pct": round(drift_pct, 2),
                "within_10pct": abs(drift_pct) <= 10.0,
            })
            if abs(drift_pct) <= 5.0 or rev >= max_tts_revisions:
                break

            # Bounded word-count correction toward target duration (only on overshoot)
            if abs(drift_pct) > 5.0:
                scale = target_duration_sec / max(1.0, total_actual)
                if total_actual > target_duration_sec * 1.05:
                    for ch in chapters:
                        new_target = max(25, int(round(ch["word_count"] * scale * 0.98)))
                        ch["narration"] = _trim_or_pad_words(ch["narration"], new_target, max_ratio=1.02)
                elif total_actual < target_duration_sec * 0.95:
                    extra_pool = [str(e.get("excerpt", "")).strip() for e in evidence if e.get("excerpt")]
                    for idx_c, ch in enumerate(chapters):
                        needed_w = max(ch["word_count"], int(round(ch["word_count"] * scale)))
                        if extra_pool and ch["word_count"] < needed_w:
                            ch["narration"] = _trim_or_pad_words(
                                f"{ch['narration']} {extra_pool[idx_c % len(extra_pool)]}",
                                needed_w,
                                max_ratio=1.05,
                            )
                else:
                    break
            else:
                break
    else:
        for ch in chapters:
            wc = len(ch["narration"].split())
            ch["word_count"] = wc
            ch["actual_duration_sec"] = round((wc / MEASURED_DEFAULT_WPM) * 60.0, 2)
            ch["audio_rel_path"] = None
            ch["audio_sha256"] = None

    # Build deterministic shot list strictly isolated per chapter
    ledger = AssetReuseLedger()
    all_shot_objs = []
    allowed_by_ch: dict[str, set[str]] = {}
    episode_asset_counts: dict[str, int] = {}
    for ch in chapters:
        cid = ch["chapter_id"]
        ch_assets = assets_by_ch.get(cid) or []
        rel_files = [a["rel_path"] for a in ch_assets]
        allowed_by_ch[cid] = set(rel_files)
        prov_map = {
            a["rel_path"]: {
                "file": a["rel_path"],
                "title": a["title"],
                "source_provider": a["source_provider"],
                "source_url": a["source_url"],
                "source_page_url": a["source_page_url"],
                "license": a["license_status"],
                "attribution": a["attribution"],
                "sha256": a["sha256"],
            }
            for a in ch_assets
        }
        ch_spec = {
            "eyebrow": ch["eyebrow"],
            "title": ch["title"],
            "subtitle": ch["subtitle"],
            "narration": ch["narration"],
            "asset_file": rel_files[0] if rel_files else None,
            "secondary_assets": rel_files[1:],
        }
        shot_objs = build_chapter_shot_manifest(
            chapter_id=cid,
            chapter_spec=ch_spec,
            category=category,
            duration_sec=float(ch["actual_duration_sec"]),
            provenance_by_file=prov_map,
            ledger=ledger,
        )
        ch_shots_dicts = []
        for sh in shot_objs:
            d = asdict(sh)
            d["evidence_refs"] = list(ch.get("evidence_refs") or [])
            d["mood"] = ch["mood"]
            d["eyebrow"] = ch["eyebrow"]
            d["title"] = ch["title"]
            d["subtitle"] = ch["subtitle"]
            dur_s = float(d.get("duration_sec", 0.0))
            if dur_s > 14.0:
                n_parts = int((dur_s + 11.999) // 12.0)
                part_d = round(dur_s / n_parts, 3)
                for pi in range(n_parts):
                    sd = dict(d)
                    sd["shot_id"] = f"{d.get('shot_id', cid)}_p{pi + 1}"
                    sd["duration_sec"] = part_d if pi < n_parts - 1 else round(dur_s - part_d * (n_parts - 1), 3)
                    if pi % 2 == 1 and sd.get("treatment") == "hero_title_archival":
                        sd["treatment"] = "timeline_construction"
                    ch_shots_dicts.append(sd)
            else:
                ch_shots_dicts.append(d)
        ch["shots"] = _reassign_chapter_shots_by_relevance(ch_shots_dicts, ch_assets, ch["narration"], episode_asset_counts=episode_asset_counts)
        ch["assets"] = ch_assets
        all_shot_objs.extend(shot_objs)

    isolation = check_chapter_asset_isolation(
        shots=all_shot_objs,
        allowed_by_chapter=allowed_by_ch,
    )

    total_actual_sec = round(sum(float(c["actual_duration_sec"]) for c in chapters), 3)
    drift_pct = round(((total_actual_sec - target_duration_sec) / target_duration_sec) * 100.0, 2)

    canonical_plan: dict[str, Any] = {
        "schema_version": "phase3.9.canonical.v1",
        "generated_at_utc": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
        "topic": topic,
        "category": category,
        "target_duration_sec": round(float(target_duration_sec), 2),
        "actual_narration_duration_sec": total_actual_sec,
        "duration_drift_pct": drift_pct,
        "within_preferred_5pct": abs(drift_pct) <= 5.0,
        "within_max_10pct": abs(drift_pct) <= 10.0,
        "voice_name": voice_name,
        "script_generation": script_meta,
        "evidence_count": len(evidence),
        "asset_acquisition_report": asset_report,
        "asset_isolation": isolation,
        "tts_feedback_history": tts_history,
        "chapters": chapters,
        "total_shots": len(all_shot_objs),
    }

    (out_dir / "canonical_episode_plan.json").write_text(
        json.dumps(canonical_plan, indent=2), encoding="utf-8"
    )
    (out_dir / "router_snapshot.json").write_text(
        json.dumps(router.snapshot_registry(), indent=2), encoding="utf-8"
    )
    return canonical_plan
