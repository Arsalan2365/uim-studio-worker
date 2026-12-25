"""UniverseInMinute v2.2 — Multi-Source Archival Media Fetcher with Explicit Diagnostics.

Supports all 7 niches:
- Wikimedia Commons API (primary for History, Ancient, Mystery, Inventions, General Facts, Ocean, Universe)
- NASA Image Library API (automatic fallback for Universe, Space, Science, Ocean/Earth)
- Returns explicit (ok, reason, source_url, md5) so zero silent "skipped" failures occur.
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def _get_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _download_checked(url: str, dest: str, seen_md5: set[str], min_bytes: int = 12000) -> tuple[bool, str, str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            status = getattr(r, "status", 200)
            if status >= 400:
                return False, f"http_{status}", ""
            data = r.read()
    except Exception as e:
        return False, f"dl_error:{type(e).__name__}:{str(e)[:60]}", ""
    if len(data) < min_bytes:
        return False, f"too_small:{len(data)}B", ""
    digest = hashlib.md5(data).hexdigest()
    if digest in seen_md5:
        return False, f"duplicate_md5:{digest[:8]}", ""
    seen_md5.add(digest)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    with open(dest, "wb") as f:
        f.write(data)
    return True, f"ok:{len(data)}B", digest


def _try_wikimedia(query: str, dest: str, seen_md5: set[str]) -> tuple[bool, str, str, str]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "6",
        "prop": "imageinfo",
        "iiprop": "url|mime|size",
        "iiurlwidth": "1280",
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    try:
        data = _get_json(url)
    except Exception as e:
        return False, f"wiki_api_err:{type(e).__name__}:{str(e)[:60]}", "", ""
    pages = list(data.get("query", {}).get("pages", {}).values())
    if not pages:
        return False, "wiki_no_results", "", ""
    reasons = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if mime not in ("image/jpeg", "image/png"):
            reasons.append(f"bad_mime:{mime}")
            continue
        if int(ii.get("width", 0)) < 600:
            reasons.append(f"low_res:{ii.get('width', 0)}")
            continue
        img_url = ii.get("thumburl") or ii.get("url")
        if not img_url:
            continue
        ok, msg, md5 = _download_checked(img_url, dest, seen_md5)
        if ok:
            return True, f"wikimedia_{msg}", img_url, md5
        reasons.append(msg)
    return False, "wiki_exhausted:" + ",".join(reasons[:3]), "", ""


def _try_nasa(query: str, dest: str, seen_md5: set[str]) -> tuple[bool, str, str, str]:
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": query, "media_type": "image"})
    try:
        data = _get_json(url)
    except Exception as e:
        return False, f"nasa_api_err:{type(e).__name__}:{str(e)[:60]}", "", ""
    items = data.get("collection", {}).get("items", [])
    if not items:
        return False, "nasa_no_results", "", ""
    reasons = []
    for it in items[:8]:
        for lk in it.get("links", []):
            href = lk.get("href", "")
            if lk.get("rel") == "preview" and href.lower().endswith((".jpg", ".jpeg", ".png")):
                ok, msg, md5 = _download_checked(href, dest, seen_md5)
                if ok:
                    return True, f"nasa_{msg}", href, md5
                reasons.append(msg)
                break
    return False, "nasa_exhausted:" + ",".join(reasons[:3]), "", ""


def fetch_archival_image(query: str, niche: str, dest: str, seen_md5: set[str]) -> dict[str, Any]:
    """Try Wikimedia Commons first, then NASA Image Library fallback; return full diagnostic dict."""
    ok, reason, src, md5 = _try_wikimedia(query, dest, seen_md5)
    if ok:
        return {"ok": True, "source": "wikimedia", "reason": reason, "url": src, "md5": md5, "path": dest}
    # Try NASA fallback for space/science/ocean/general
    ok2, reason2, src2, md5_2 = _try_nasa(query, dest, seen_md5)
    if ok2:
        return {"ok": True, "source": "nasa", "reason": reason2, "url": src2, "md5": md5_2, "path": dest}
    return {
        "ok": False,
        "source": "none",
        "reason": f"{reason} | {reason2}",
        "url": "",
        "md5": "",
        "path": None,
    }
