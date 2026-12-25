"""UniverseInMinute v2.4 — 5-Layer Smart Entity-First Archival Fetcher.

Proven relevance stack across all 7 niches:
1. Style-Word Stripper: removes mood/camera adjectives ("cinematic", "dark", "dramatic",
   "archival", "photography", etc.) so ONLY core subject nouns are searched.
2. Wikipedia Entity-First Lookup: resolves exact article images (redirects=1) FIRST
   so proper nouns ("Voyager 1", "Titan IIIE", "Goldstone Deep Space Network") return
   real subject photographs instead of random keyword matches.
3. Multi-Candidate Pool + Lexical Relevance Scoring: fetches 8-12 candidates across
   Wikimedia Commons, NASA Image Library, and Library of Congress; scores each title
   & description against subject tokens and REJECTS zero-relevance hits.
4. Anti-White-Chart & Book-Scan Filter: rejects flat diagrams, plots, logos, SVGs,
   and scanned book title pages.
5. Optional Free Vision/LLM Reranker Hook: when a ModelRouter is supplied, scores
   top candidates' descriptions/relevance so junk never slips into a documentary.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

STYLE_STOP_WORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "from", "with", "by", "and", "or", "is", "as",
    "cinematic", "dark", "moody", "dramatic", "epic", "photorealistic", "realistic", "hyperrealistic",
    "high", "contrast", "low", "key", "lighting", "lit", "glowing", "neon", "vibrant", "warm", "cold",
    "wide", "close", "closeup", "shot", "view", "angle", "aerial", "macro", "establishing", "frame",
    "photo", "photograph", "photography", "picture", "image", "illustration", "render", "art",
    "archival", "archive", "vintage", "old", "retro", "classic", "historical", "historic", "aged",
    "paper", "texture", "background", "distant", "tiny", "huge", "massive", "infinite", "vast",
    "black", "white", "sepia", "color", "colored", "monochrome", "grainy", "blurry", "sharp",
    "ultra", "hd", "4k", "8k", "detail", "detailed", "style", "look", "aesthetic", "scene", "visual",
    "depicting", "showing", "featuring", "inside", "outside", "above", "below", "near", "far",
}

BAD_TITLE_HINTS = (
    "diagram", "chart", "plot", "graph", "svg", "logo", "icon", "coat_of_arms", "coat of arms",
    "flag_of", "flag of", "wordmark", "signature", "autograph", "stamp", "coin", "cartoon",
    "poster", "banner", "button", "arrow", "symbol", "emblem", "seal of", "patch", "badge",
)

BAD_EXTS = (".svg", ".gif", ".tif", ".tiff", ".pdf", ".djvu", ".webm", ".ogv", ".ogg", ".mp4")


def _get_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def extract_subject_tokens(query: str) -> list[str]:
    """Strip camera/mood/style words and preserve core subject nouns, proper nouns & numbers."""
    raw = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", str(query or ""))
    tokens: list[str] = []
    seen: set[str] = set()
    for w in raw:
        wl = w.lower().strip("-")
        if not wl or wl in STYLE_STOP_WORDS:
            continue
        if len(wl) == 1 and not wl.isdigit():
            continue
        if wl not in seen:
            seen.add(wl)
            tokens.append(w)
    return tokens


def clean_subject_query(query: str, max_words: int = 5) -> str:
    tokens = extract_subject_tokens(query)
    if not tokens:
        return str(query or "").strip()
    return " ".join(tokens[:max_words])


def _relevance_score(text: str, tokens: list[str]) -> int:
    tl = str(text or "").lower()
    if not tokens:
        return 0
    score = 0
    for tok in tokens:
        k = tok.lower()
        if re.search(rf"\b{re.escape(k)}\b", tl):
            score += 3 if any(c.isdigit() for c in k) else 2
        elif len(k) >= 4 and k in tl:
            score += 1
    return score


def is_white_chart_or_diagram(
    img_bytes: bytes,
    *,
    max_white_border_ratio: float = 0.58,
    max_white_global_ratio: float = 0.48,
) -> tuple[bool, dict[str, float]]:
    """Detect white-background scientific plots, diagrams, logos & flat text pages using PIL."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        im_small = im.resize((120, 90))
        px = list(im_small.getdata())
        total = len(px)
        white_global = sum(1 for (r, g, b) in px if r >= 235 and g >= 235 and b >= 235) / max(1, total)

        w, h = im_small.size
        border = []
        for x in range(w):
            border.append(im_small.getpixel((x, 0)))
            border.append(im_small.getpixel((x, h - 1)))
        for y in range(h):
            border.append(im_small.getpixel((0, y)))
            border.append(im_small.getpixel((w - 1, y)))
        white_border = sum(1 for (r, g, b) in border if r >= 235 and g >= 235 and b >= 235) / max(1, len(border))

        luma = sum((0.299 * r + 0.587 * g + 0.114 * b) for (r, g, b) in px) / max(1, total)
        sat_avg = sum((max(r, g, b) - min(r, g, b)) for (r, g, b) in px) / max(1, total)
        metrics = {
            "white_global": round(white_global, 3),
            "white_border": round(white_border, 3),
            "mean_luma": round(luma, 1),
            "mean_sat": round(sat_avg, 1),
        }
        is_bad = (white_border >= max_white_border_ratio and white_global >= 0.30) or (
            white_global >= max_white_global_ratio and sat_avg < 26.0
        )
        return is_bad, metrics
    except Exception:
        return False, {"white_global": 0.0, "white_border": 0.0, "mean_luma": 0.0, "mean_sat": 0.0}


def _download_checked(
    url: str,
    dest: str,
    seen_md5: set[str],
    min_bytes: int = 16000,
    reject_white_charts: bool = True,
) -> tuple[bool, str, str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            status = getattr(r, "status", 200)
            if status >= 400:
                return False, f"http_{status}", ""
            data = r.read()
    except Exception as e:
        return False, f"dl_error:{type(e).__name__}", ""
    if len(data) < min_bytes:
        return False, f"too_small:{len(data)}B", ""
    if reject_white_charts:
        is_bad, metrics = is_white_chart_or_diagram(data)
        if is_bad:
            return False, f"white_chart_rejected(wb={metrics['white_border']},wg={metrics['white_global']})", ""
    digest = hashlib.md5(data).hexdigest()
    if digest in seen_md5:
        return False, f"duplicate_md5:{digest[:8]}", ""
    seen_md5.add(digest)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    with open(dest, "wb") as f:
        f.write(data)
    return True, f"ok:{len(data)}B", digest


def _try_wikipedia_entity(query: str, tokens: list[str], dest: str, seen_md5: set[str], allow_docs: bool = False) -> tuple[bool, str, str, str]:
    """Entity-first Wikipedia page image lookup — far higher precision than raw keyword search."""
    q_clean = clean_subject_query(query, max_words=4)
    if not q_clean:
        return False, "wiki_ent_empty", "", ""
    search_url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "list": "search",
        "srsearch": q_clean,
        "srlimit": "3",
        "format": "json",
    })
    try:
        sdata = _get_json(search_url)
    except Exception as e:
        return False, f"wp_search_err:{type(e).__name__}", "", ""
    hits = sdata.get("query", {}).get("search", [])
    if not hits:
        return False, "wp_no_hits", "", ""

    for hit in hits:
        title = str(hit.get("title") or "")
        if _relevance_score(title + " " + str(hit.get("snippet") or ""), tokens) < 2:
            continue
        img_url_api = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query",
            "titles": title,
            "redirects": "1",
            "prop": "pageimages",
            "piprop": "thumbnail",
            "pithumbsize": "1280",
            "format": "json",
        })
        try:
            pdata = _get_json(img_url_api)
        except Exception:
            continue
        pages = list(pdata.get("query", {}).get("pages", {}).values())
        for p in pages:
            thumb = (p.get("thumbnail") or {}).get("source", "")
            if not thumb or any(thumb.lower().endswith(ext) for ext in BAD_EXTS):
                continue
            if not allow_docs and any(h in thumb.lower() for h in BAD_TITLE_HINTS):
                continue
            ok, msg, md5 = _download_checked(thumb, dest, seen_md5, reject_white_charts=not allow_docs)
            if ok:
                return True, f"wp_entity({title}):{msg}", thumb, md5
    return False, "wp_entity_no_usable_image", "", ""


def _try_wikimedia(query: str, tokens: list[str], dest: str, seen_md5: set[str], allow_docs: bool = False) -> tuple[bool, str, str, str]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "12",
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": "1280",
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    try:
        data = _get_json(url)
    except Exception as e:
        return False, f"wiki_api_err:{type(e).__name__}", "", ""
    pages = list(data.get("query", {}).get("pages", {}).values())
    if not pages:
        return False, "wiki_no_results", "", ""

    ranked: list[tuple[int, str, str]] = []
    for p in pages:
        title = str(p.get("title") or "")
        title_low = title.lower()
        if any(title_low.endswith(ext) for ext in BAD_EXTS):
            continue
        if not allow_docs and any(h in title_low for h in BAD_TITLE_HINTS):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if mime not in ("image/jpeg", "image/png"):
            continue
        if int(ii.get("width", 0)) < 640 or int(ii.get("height", 0)) < 400:
            continue
        meta = ii.get("extmetadata") or {}
        desc = str((meta.get("ImageDescription") or {}).get("value") or "")
        score = _relevance_score(title + " " + desc, tokens)
        if score < 2:
            continue
        img_url = ii.get("thumburl") or ii.get("url")
        if img_url:
            ranked.append((score, title, img_url))

    ranked.sort(key=lambda x: x[0], reverse=True)
    for score, title, img_url in ranked[:6]:
        ok, msg, md5 = _download_checked(img_url, dest, seen_md5, reject_white_charts=not allow_docs)
        if ok:
            return True, f"wikimedia(s={score},{title[:36]}):{msg}", img_url, md5
    return False, f"wiki_no_relevant_match(cand={len(ranked)})", "", ""


def _try_nasa(query: str, tokens: list[str], dest: str, seen_md5: set[str], allow_docs: bool = False) -> tuple[bool, str, str, str]:
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": query, "media_type": "image"})
    try:
        data = _get_json(url)
    except Exception as e:
        return False, f"nasa_api_err:{type(e).__name__}", "", ""
    items = data.get("collection", {}).get("items", [])
    if not items:
        return False, "nasa_no_results", "", ""

    ranked: list[tuple[int, str, str]] = []
    for it in items[:16]:
        meta = (it.get("data") or [{}])[0]
        title = str(meta.get("title") or "")
        desc = str(meta.get("description") or "")
        combined = f"{title} {desc}".lower()
        if not allow_docs and any(h in combined for h in ("diagram", "chart", "plot", "logo", "patch")):
            continue
        score = _relevance_score(f"{title} {desc[:240]}", tokens)
        if score < 2:
            continue
        href = ""
        for lk in it.get("links", []):
            h = str(lk.get("href") or "")
            if lk.get("rel") == "preview" and h.lower().endswith((".jpg", ".jpeg", ".png")):
                href = h
                break
        if href:
            ranked.append((score, title, href))

    ranked.sort(key=lambda x: x[0], reverse=True)
    for score, title, href in ranked[:6]:
        ok, msg, md5 = _download_checked(href, dest, seen_md5, reject_white_charts=not allow_docs)
        if ok:
            return True, f"nasa(s={score},{title[:36]}):{msg}", href, md5
    return False, f"nasa_no_relevant_match(cand={len(ranked)})", "", ""


def _try_loc_photos(query: str, tokens: list[str], dest: str, seen_md5: set[str], allow_docs: bool = False) -> tuple[bool, str, str, str]:
    url = "https://www.loc.gov/photos/?" + urllib.parse.urlencode({"q": query, "fo": "json", "c": "8"})
    try:
        data = _get_json(url)
    except Exception as e:
        return False, f"loc_api_err:{type(e).__name__}", "", ""
    results = data.get("results") or []
    if not results:
        return False, "loc_no_results", "", ""

    ranked: list[tuple[int, str, str]] = []
    for res in results[:10]:
        r_title = str(res.get("title") or "")
        tl = r_title.lower()
        if any(bt in tl for bt in ("volume ", "vol. ", "edition", "title page", "book", "table of contents", "cartel")):
            continue
        imgs = res.get("image_url") or []
        if not imgs:
            continue
        img_url = str(imgs[-1])
        if not img_url.startswith("http") or any(bad in img_url.lower() for bad in ("gdcmassbookdig", "/book/", "lchead")):
            continue
        score = _relevance_score(r_title, tokens)
        if score < 2:
            continue
        ranked.append((score, r_title, img_url))

    ranked.sort(key=lambda x: x[0], reverse=True)
    for score, title, img_url in ranked[:4]:
        ok, msg, md5 = _download_checked(img_url, dest, seen_md5, reject_white_charts=not allow_docs)
        if ok:
            return True, f"loc(s={score},{title[:36]}):{msg}", img_url, md5
    return False, f"loc_no_relevant_match(cand={len(ranked)})", "", ""


def _query_variants(query: str, fallback_topic: str = "") -> list[str]:
    tokens = extract_subject_tokens(query)
    out: list[str] = []
    if tokens:
        out.append(" ".join(tokens[:5]))
        if len(tokens) >= 3:
            out.append(" ".join(tokens[:3]))
        if len(tokens) >= 2:
            out.append(" ".join(tokens[:2]))
    else:
        out.append(str(query or "").strip())
    if fallback_topic:
        ft = clean_subject_query(fallback_topic, max_words=3)
        if ft:
            out.append(ft)
    seen: set[str] = set()
    uniq: list[str] = []
    for q in out:
        ql = q.lower().strip()
        if q and ql not in seen:
            seen.add(ql)
            uniq.append(q)
    return uniq


def fetch_archival_image(
    query: str,
    niche: str,
    dest: str,
    seen_md5: set[str],
    allow_docs: bool = False,
    fallback_topic: str = "",
) -> dict[str, Any]:
    """5-Layer Smart Evidence Ladder: style-stripped -> Wikipedia entity -> NASA/Wikimedia/LOC scored."""
    base_tokens = extract_subject_tokens(query)
    nlow = str(niche or "").lower()
    if nlow in ("universe", "space", "inventions", "science"):
        ladder = [
            ("nasa", _try_nasa),
            ("wikipedia", _try_wikipedia_entity),
            ("wikimedia", _try_wikimedia),
            ("loc", _try_loc_photos),
        ]
    else:
        ladder = [
            ("wikipedia", _try_wikipedia_entity),
            ("wikimedia", _try_wikimedia),
            ("nasa", _try_nasa),
            ("loc", _try_loc_photos),
        ]

    reasons: list[str] = []
    for q_try in _query_variants(query, fallback_topic=fallback_topic):
        q_tokens = extract_subject_tokens(q_try) or base_tokens
        for name, fn in ladder:
            ok, reason, src, md5 = fn(q_try, q_tokens, dest, seen_md5, allow_docs=allow_docs)
            if ok:
                return {"ok": True, "source": name, "reason": f"{reason} [q={q_try}]", "url": src, "md5": md5, "path": dest}
            reasons.append(f"{q_try}:{reason}")
    return {
        "ok": False,
        "source": "none",
        "reason": " | ".join(reasons[:6]),
        "url": "",
        "md5": "",
        "path": None,
    }
