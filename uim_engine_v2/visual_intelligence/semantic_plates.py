"""Phase 3.9.4 Evidence-Grounded Semantic Visual Intelligence Plates.

Rules:
- NEVER count generic decorative geometry (blank boxes, empty rings, placeholder bars)
  as a meaningful topic-specific visual.
- Timelines require >= 2 REAL sourced date + event pairs extracted from verified evidence.
- Technical entity-relationship diagrams require >= 2 REAL sourced entities & relationships
  extracted from verified evidence.
- Comparative attribute plates require >= 2 REAL documented facts/excerpts from evidence.
- Every generated plate records `evidence_refs`, `source_provider`, `is_reconstruction`,
  `is_semantic_visual=True`, explicit on-screen labeling, and SHA-256 provenance.
- When required verified facts are unavailable, returns `[]` so the chapter honestly uses
  an editorial text/archival treatment rather than inventing diagram content.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path
import re
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# Matches years like "1901", "150 BC", "100 BCE", "1453 CE", "150-100 BC"
_DATE_RE = re.compile(
    r"\b(\d{1,4}(?:\s*[–-]\s*\d{1,4})?\s*(?:BCE|BC|CE|AD)|\b(?:1[0-9]{3}|20[0-2][0-9])\b)",
    flags=re.I,
)

_STOPWORDS = frozenset({
    "the", "and", "for", "from", "with", "into", "over", "that", "this", "were", "was",
    "have", "has", "had", "been", "being", "about", "after", "before", "their", "there",
    "which", "while", "where", "when", "through", "between", "under", "during", "used",
    "also", "most", "more", "some", "many", "such", "than", "then", "them", "they",
})


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_text(text: str, max_chars: int, max_lines: int = 3) -> list[str]:
    words = (text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    return lines
            cur = w
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def _evidence_text_entries(evidence: list[dict[str, Any]], chapter_refs: list[str] | None = None) -> list[dict[str, Any]]:
    """Filter evidence records preferring those explicitly referenced by the chapter."""
    if not evidence:
        return []
    ref_set = set(chapter_refs or [])
    matched = [
        e for e in evidence
        if (str(e.get("id") or e.get("title") or e.get("url") or "") in ref_set)
        or (str(e.get("title") or "").lower() in {r.lower() for r in ref_set})
    ]
    return matched if matched else list(evidence)


def extract_evidence_dates(evidence: list[dict[str, Any]], *, max_items: int = 4) -> list[dict[str, str]]:
    """Extract real sourced date+event pairs from evidence excerpts (zero invented dates)."""
    events: list[dict[str, str]] = []
    seen_dates: set[str] = set()
    for ev in evidence:
        ref = str(ev.get("url") or ev.get("id") or ev.get("title") or "evidence")
        excerpt = str(ev.get("excerpt") or ev.get("summary") or "")
        for sent in re.split(r"(?<=[.!?])\s+", excerpt):
            sent = sent.strip()
            if len(sent) < 20:
                continue
            m = _DATE_RE.search(sent)
            if not m:
                continue
            date_lbl = re.sub(r"\s+", " ", m.group(1)).strip()
            key = date_lbl.lower()
            if key in seen_dates:
                continue
            seen_dates.add(key)
            events.append({"date": date_lbl, "event": sent, "evidence_ref": ref})
            if len(events) >= max_items:
                return events
    return events


def extract_evidence_entities(
    evidence: list[dict[str, Any]],
    *,
    topic: str = "",
    max_items: int = 4,
) -> list[dict[str, str]]:
    """Extract real sourced entity labels + relationship snippets from evidence excerpts."""
    topic_toks = {t.lower() for t in re.findall(r"[A-Za-z0-9]+", topic) if len(t) >= 3}
    entities: list[dict[str, str]] = []
    seen: set[str] = set()

    for ev in evidence:
        ref = str(ev.get("url") or ev.get("id") or ev.get("title") or "evidence")
        title = str(ev.get("title") or "").strip()
        excerpt = str(ev.get("excerpt") or ev.get("summary") or "").strip()
        if title and title.lower() not in seen and excerpt:
            seen.add(title.lower())
            first_sent = re.split(r"(?<=[.!?])\s+", excerpt)[0].strip()
            entities.append({"label": title[:44], "relation": first_sent[:140], "evidence_ref": ref})
            if len(entities) >= max_items:
                return entities

    # Secondary pass: proper noun phrases from excerpts
    if len(entities) < max_items:
        for ev in evidence:
            ref = str(ev.get("url") or ev.get("id") or ev.get("title") or "evidence")
            excerpt = str(ev.get("excerpt") or ev.get("summary") or "")
            for sent in re.split(r"(?<=[.!?])\s+", excerpt):
                for m in re.finditer(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){0,2})\b", sent):
                    lbl = m.group(1).strip()
                    low = lbl.lower()
                    if low in seen or low in _STOPWORDS or low in topic_toks:
                        continue
                    seen.add(low)
                    entities.append({"label": lbl[:40], "relation": sent.strip()[:140], "evidence_ref": ref})
                    if len(entities) >= max_items:
                        return entities
    return entities


def _render_timeline_png(
    out_path: Path,
    *,
    topic: str,
    chapter_title: str,
    events: list[dict[str, str]],
    accent: tuple[int, int, int],
) -> None:
    w, h = 1920, 1080
    im = Image.new("RGB", (w, h), (12, 16, 24))
    draw = ImageDraw.Draw(im)
    f_badge = _load_font(22, bold=True)
    f_head = _load_font(40, bold=True)
    f_date = _load_font(34, bold=True)
    f_body = _load_font(22, bold=False)
    f_foot = _load_font(18, bold=False)

    draw.rectangle([72, 54, 610, 102], fill=(18, 24, 34), outline=accent, width=2)
    draw.text((92, 66), "EVIDENCE-GROUNDED TIMELINE", fill=accent, font=f_badge)
    draw.text((72, 124), f"{chapter_title[:62]}", fill=(242, 246, 252), font=f_head)

    y_axis = 560
    draw.line([(160, y_axis), (1760, y_axis)], fill=accent, width=5)

    n = len(events)
    xs = [int(220 + (i * (1480 / max(1, n - 1)))) for i in range(n)] if n > 1 else [960]
    card_w = min(380, int(1520 / max(1, n)) - 24)

    for idx, (ev, px) in enumerate(zip(events, xs)):
        above = idx % 2 == 0
        draw.ellipse([px - 16, y_axis - 16, px + 16, y_axis + 16], fill=accent, outline=(255, 255, 255), width=2)
        cy0 = y_axis - 280 if above else y_axis + 60
        cx0 = max(72, min(w - 72 - card_w, px - card_w // 2))
        draw.line([(px, y_axis - 16 if above else y_axis + 16), (px, cy0 + 220 if above else cy0)], fill=(110, 130, 160), width=2)
        draw.rectangle([cx0, cy0, cx0 + card_w, cy0 + 220], fill=(20, 27, 40), outline=(74, 94, 126), width=2)
        draw.text((cx0 + 18, cy0 + 18), ev["date"], fill=accent, font=f_date)
        for li, line in enumerate(_wrap_text(ev["event"], max(20, card_w // 12), max_lines=4)):
            draw.text((cx0 + 18, cy0 + 70 + li * 30), line, fill=(224, 232, 244), font=f_body)

    draw.text((72, 998), f"Sources: {', '.join(sorted({e['evidence_ref'] for e in events}))[:120]}  |  Topic: {topic[:42]}", fill=(142, 158, 182), font=f_foot)
    im.save(out_path, format="PNG")


def _render_entity_diagram_png(
    out_path: Path,
    *,
    topic: str,
    chapter_title: str,
    entities: list[dict[str, str]],
    accent: tuple[int, int, int],
) -> None:
    w, h = 1920, 1080
    im = Image.new("RGB", (w, h), (12, 16, 24))
    draw = ImageDraw.Draw(im)
    f_badge = _load_font(22, bold=True)
    f_head = _load_font(38, bold=True)
    f_node = _load_font(26, bold=True)
    f_body = _load_font(20, bold=False)
    f_foot = _load_font(18, bold=False)

    draw.rectangle([72, 54, 790, 102], fill=(18, 24, 34), outline=accent, width=2)
    draw.text((92, 66), "CONCEPTUAL SCHEMATIC - EVIDENCE-GROUNDED ENTITIES", fill=accent, font=f_badge)
    draw.text((72, 122), f"{chapter_title[:62]}", fill=(242, 246, 252), font=f_head)

    cx, cy = 960, 545
    anchors = [(300, 320), (1620, 320), (300, 770), (1620, 770)]
    for ent, (nx, ny) in zip(entities, anchors):
        draw.line([(cx, cy), (nx, ny)], fill=(96, 122, 160), width=3)
        bw, bh = 440, 190
        x0 = max(72, min(w - 72 - bw, nx - bw // 2))
        y0 = max(190, min(h - 110 - bh, ny - bh // 2))
        draw.rectangle([x0, y0, x0 + bw, y0 + bh], fill=(20, 27, 40), outline=(88, 112, 148), width=2)
        draw.text((x0 + 18, y0 + 16), ent["label"][:28], fill=accent, font=f_node)
        for li, line in enumerate(_wrap_text(ent["relation"], 34, max_lines=4)):
            draw.text((x0 + 18, y0 + 58 + li * 28), line, fill=(224, 232, 244), font=f_body)

    # Center node
    draw.ellipse([cx - 190, cy - 110, cx + 190, cy + 110], fill=(24, 34, 52), outline=accent, width=4)
    for li, line in enumerate(_wrap_text(topic.split(":")[0].strip(), 20, max_lines=2)):
        draw.text((cx - 140, cy - 32 + li * 36), line, fill=(248, 250, 252), font=f_node)

    draw.text((72, 998), f"Sources: {', '.join(sorted({e['evidence_ref'] for e in entities}))[:120]}", fill=(142, 158, 182), font=f_foot)
    im.save(out_path, format="PNG")


def _render_comparison_png(
    out_path: Path,
    *,
    topic: str,
    chapter_title: str,
    facts: list[dict[str, str]],
    accent: tuple[int, int, int],
) -> None:
    w, h = 1920, 1080
    im = Image.new("RGB", (w, h), (12, 16, 24))
    draw = ImageDraw.Draw(im)
    f_badge = _load_font(22, bold=True)
    f_head = _load_font(38, bold=True)
    f_node = _load_font(26, bold=True)
    f_body = _load_font(22, bold=False)
    f_foot = _load_font(18, bold=False)

    draw.rectangle([72, 54, 650, 102], fill=(18, 24, 34), outline=accent, width=2)
    draw.text((92, 66), "EVIDENCE-GROUNDED FACT COMPARISON", fill=accent, font=f_badge)
    draw.text((72, 122), f"{chapter_title[:62]}", fill=(242, 246, 252), font=f_head)

    n = min(3, len(facts))
    col_w = int((1776 - (n - 1) * 36) / n)
    for i, fc in enumerate(facts[:n]):
        x0 = 72 + i * (col_w + 36)
        draw.rectangle([x0, 230, x0 + col_w, 890], fill=(20, 27, 40), outline=accent if i == 0 else (76, 96, 128), width=3 if i == 0 else 2)
        draw.text((x0 + 24, 260), fc["label"][:28], fill=accent, font=f_node)
        draw.line([(x0 + 24, 310), (x0 + col_w - 24, 310)], fill=(64, 82, 112), width=2)
        for li, line in enumerate(_wrap_text(fc["relation"], max(20, col_w // 13), max_lines=10)):
            draw.text((x0 + 24, 340 + li * 38), line, fill=(228, 234, 244), font=f_body)

    draw.text((72, 998), f"Sources: {', '.join(sorted({e['evidence_ref'] for e in facts[:n]}))[:120]}  |  Topic: {topic[:42]}", fill=(142, 158, 182), font=f_foot)
    im.save(out_path, format="PNG")


def generate_evidence_grounded_plates(
    *,
    topic: str,
    chapter_id: str,
    chapter_title: str,
    category: str,
    evidence: list[dict[str, Any]],
    chapter_evidence_refs: list[str] | None,
    ch_dir: Path,
    needed_count: int,
    existing_count: int = 0,
) -> list[dict[str, Any]]:
    """Build semantic plates strictly from real verified evidence facts.

    Returns fewer than `needed_count` (or `[]`) when evidence lacks real dates,
    entities, or attributes — never invents decorative placeholder geometry.
    """
    if needed_count <= 0 or not evidence:
        return []
    scoped = _evidence_text_entries(evidence, chapter_evidence_refs)
    if not scoped:
        return []

    ch_dir.mkdir(parents=True, exist_ok=True)
    accent = (232, 178, 72) if category in ("engineering", "history", "technology") else (96, 188, 240)
    results: list[dict[str, Any]] = []

    dates = extract_evidence_dates(scoped, max_items=4)
    entities = extract_evidence_entities(scoped, topic=topic, max_items=4)

    builders: list[tuple[str, bool, list[str], Any]] = []
    if len(dates) >= 2:
        builders.append((
            "evidence_timeline",
            False,
            sorted({d["evidence_ref"] for d in dates}),
            lambda out_p: _render_timeline_png(out_p, topic=topic, chapter_title=chapter_title, events=dates, accent=accent),
        ))
    if len(entities) >= 2:
        builders.append((
            "evidence_entity_diagram",
            True,
            sorted({e["evidence_ref"] for e in entities}),
            lambda out_p: _render_entity_diagram_png(out_p, topic=topic, chapter_title=chapter_title, entities=entities, accent=accent),
        ))
        builders.append((
            "evidence_comparison",
            False,
            sorted({e["evidence_ref"] for e in entities[:3]}),
            lambda out_p: _render_comparison_png(out_p, topic=topic, chapter_title=chapter_title, facts=entities[:3], accent=accent),
        ))

    for kind, is_recon, refs, render_fn in builders:
        if len(results) >= needed_count:
            break
        slot = existing_count + len(results) + 1
        out_path = ch_dir / f"{chapter_id}_{kind}_{slot:02d}.png"
        render_fn(out_path)
        semantic_terms = " ".join(
            [chapter_title] + [e["label"] for e in entities] + [d["date"] for d in dates]
        )
        results.append({
            "asset_id": f"{chapter_id}_sem_{slot:02d}",
            "chapter_id": chapter_id,
            "title": f"{kind.replace('_', ' ').title()}: {chapter_title}",
            "path": str(out_path),
            "rel_path": f"assets/{chapter_id}/{out_path.name}",
            "source_provider": kind,
            "source_url": f"evidence://{chapter_id}/{kind}/{slot:02d}",
            "source_page_url": refs[0] if refs else "",
            "evidence_refs": refs,
            "license_status": "ORIGINAL_EVIDENCE_DERIVED",
            "license_verification": "EVIDENCE_GROUNDED_PLATE",
            "attribution": "UniverseInMinute Studio evidence-grounded visual synthesis",
            "is_reconstruction": is_recon,
            "is_semantic_visual": True,
            "semantic_terms": semantic_terms[:240],
            "relevance_score": 0.85,
            "retrieved_at_utc": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
            "sha256": _sha256_file(out_path),
            "width": 1920,
            "height": 1080,
            "bytes": out_path.stat().st_size,
        })

    return results
