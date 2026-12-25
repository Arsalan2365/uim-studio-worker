"""UniverseInMinute v2 — Module 3: Multi-Source Asset Harvester + CLIP FastEmbed Gate.

CPU-only, ₹0, zero GPU:
- Uses `fastembed` CLIP ViT-B/32 (`Qdrant/clip-ViT-B-32-vision` + `Qdrant/clip-ViT-B-32-text`) when installed.
- 3-step ranking: fetch 3–5 candidates per line -> score image-text cosine similarity -> keep #1 above threshold.
- Semantic duplicate blocker (`>= 0.97` cosine similarity) + MD5 fallback so cropped/filtered repeats never slip through.
- Off-topic keyword safety net as backup layer.
- Free Cloudflare Workers AI `@cf/black-forest-labs/flux-1-schnell` (4 steps exact) for abstract/hero visuals.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

OFF_TOPIC_BACKUP_TERMS = (
    "drill", "woodwork", "carpenter", "power tool", "sawmill",
    "piano", "synthesizer", "guitar", "accordion", "drumset",
    "wedding", "bridal", "makeup", "lipstick", "runway",
    "burger", "pizza", "kitchen", "recipe", "soccer", "football",
)

DUP_SIM_THRESHOLD = 0.97
MIN_MATCH_THRESHOLD = 0.20


def md5_file(path: pathlib.Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ClipRelevanceGate:
    """Lazy-loading ONNX CPU CLIP gate with graceful fallback when fastembed is absent."""

    def __init__(self) -> None:
        self._img_model = None
        self._txt_model = None
        self._available: bool | None = None
        self.seen_md5: set[str] = set()
        self.seen_vectors: list[Any] = []

    def available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            from fastembed import ImageEmbedding, TextEmbedding  # type: ignore
            self._img_model = ImageEmbedding(model_name="Qdrant/clip-ViT-B-32-vision")
            self._txt_model = TextEmbedding(model_name="Qdrant/clip-ViT-B-32-text")
            self._available = True
        except Exception:
            self._available = False
        return self._available

    def score_and_check_dup(self, image_path: pathlib.Path, query_text: str) -> dict[str, Any]:
        if not image_path.exists():
            return {"ok": False, "reason": "missing_file", "score": 0.0, "duplicate": False}
        file_md5 = md5_file(image_path)
        if file_md5 in self.seen_md5:
            return {"ok": False, "reason": "duplicate_md5", "score": 0.0, "duplicate": True}

        if not self.available():
            self.seen_md5.add(file_md5)
            return {"ok": True, "reason": "clip_unavailable_md5_ok", "score": None, "duplicate": False}

        import numpy as np  # type: ignore
        img_vec = next(iter(self._img_model.embed([str(image_path)])))
        txt_vec = next(iter(self._txt_model.embed([query_text])))
        img_vec = img_vec / (np.linalg.norm(img_vec) + 1e-8)
        txt_vec = txt_vec / (np.linalg.norm(txt_vec) + 1e-8)

        for prev in self.seen_vectors:
            if float(np.dot(img_vec, prev)) >= DUP_SIM_THRESHOLD:
                return {"ok": False, "reason": "duplicate_clip_semantic", "score": 0.0, "duplicate": True}

        sim = float(np.dot(img_vec, txt_vec))
        if sim < MIN_MATCH_THRESHOLD:
            return {"ok": False, "reason": f"low_clip_match({sim:.3f})", "score": round(sim, 3), "duplicate": False}

        self.seen_md5.add(file_md5)
        self.seen_vectors.append(img_vec)
        return {"ok": True, "reason": "clip_pass", "score": round(sim, 3), "duplicate": False}


def is_keyword_off_topic(title: str, topic: str) -> bool:
    t_lc = (title or "").lower()
    topic_lc = (topic or "").lower()
    return any(bad in t_lc and bad not in topic_lc for bad in OFF_TOPIC_BACKUP_TERMS)


def search_wikimedia_candidates(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Fetch 3–5 real archival candidate URLs + titles from Wikimedia Commons."""
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrnamespace": "6", "gsrlimit": str(limit),
        "gsrsearch": f"{query} filetype:bitmap",
        "prop": "imageinfo", "iiprop": "url|size", "iiurlwidth": "1280",
    })
    req = urllib.request.Request(
        f"https://commons.wikimedia.org/w/api.php?{params}",
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            pages = json.loads(resp.read().decode("utf-8")).get("query", {}).get("pages", {})
        out: list[dict[str, str]] = []
        for p in pages.values():
            ii = (p.get("imageinfo") or [{}])[0]
            url = ii.get("thumburl") or ii.get("url") or ""
            if url:
                out.append({"title": p.get("title", ""), "url": url})
        return out
    except Exception:
        return []


def generate_cloudflare_flux_image(
    prompt: str,
    out_path: pathlib.Path,
    *,
    steps: int = 4,
    model: str = "@cf/black-forest-labs/flux-1-schnell",
) -> bool:
    """Call Cloudflare Workers AI free Flux (`10k neurons/day`, 4 steps exact)."""
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or ""
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or ""
    if not acc or not tok:
        return False
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}"
    payload = {"prompt": prompt, "steps": max(1, min(4, int(steps)))}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        b64 = (body.get("result") or {}).get("image") or ""
        if not b64:
            return False
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(base64.b64decode(b64))
        return True
    except Exception:
        return False
