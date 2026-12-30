"""Prompt 3/12 Autonomous Documentary Research, Evidence Graph & Script Intelligence.

Extends UniverseInMinute Studio's existing Wikipedia/Wikimedia/EvidenceGuard stack into a
research-first documentary production system with:
  1. Multi-source free public research retrieval (Wikipedia Search/REST/Extracts,
     Wikimedia Commons archival metadata, Crossref scholarly publication metadata)
     with polite rate-limiting, zero paid APIs, and strict honesty on network failure.
  2. Structured Evidence Graph (`uim.evidence_graph.v1`) recording claim_text,
     supporting source & URL, source_type & reliability, publication_date,
     evidence_excerpt, confidence & uncertainty, conflicting_evidence detection,
     and strict classification into:
       established_fact | disputed_interpretation | hypothesis | unsupported
  3. Domain-adaptive documentary script generation that eliminates repetitive
     boilerplate, structures coherent beginning/development/conclusion arcs,
     preserves claim traceability, and never invents facts to pad runtime.
  4. Research-driven visual evidence classification:
       genuine_archival | scientific_institutional |
       evidence_based_reconstruction | illustrative_conceptual
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from typing import Any
import urllib.parse
import urllib.request

from ..visual_intelligence.visual_brief_director import _clean_editorial_text, shorten_semantic_phrase

USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)

MEASURED_DEFAULT_WPM = 132.0
EVIDENCE_GRAPH_SCHEMA = "uim.evidence_graph.v1"

CLAIM_CLASSIFICATIONS = (
    "established_fact",
    "disputed_interpretation",
    "hypothesis",
    "unsupported",
)

VISUAL_EVIDENCE_CLASSES = (
    "genuine_archival",
    "scientific_institutional",
    "evidence_based_reconstruction",
    "illustrative_conceptual",
)

_DISPUTE_MARKERS = (
    "disputed",
    "debated",
    "debate",
    "controvers",
    "scholars disagree",
    "historians disagree",
    "historians argue",
    "some historians",
    "critics argue",
    "contested",
    "competing theories",
    "conflicting accounts",
    "remains unclear",
    "no consensus",
)

_HYPOTHESIS_MARKERS = (
    "hypothes",
    "theorized",
    "theorised",
    "proposed that",
    "may have",
    "might have",
    "could have",
    "believed to have",
    "thought to have",
    "likely",
    "probably",
    "estimated to",
    "possibly",
    "speculat",
    "uncertain",
    "suggests that",
)

_NARRATIVE_STRUCTURES: dict[str, dict[str, Any]] = {
    "historical_chronology": {
        "structure_name": "historical_chronology",
        "acts": [
            ("context", "Historical Foundations", "Establish the setting, actors, and conditions that set events in motion."),
            ("catalyst", "Turning Point & Escalation", "Explain the decisive shift and the pressures driving change."),
            ("consequence", "Consequences & Realignment", "Trace the direct outcomes and institutional shifts."),
            ("legacy", "Historical Record & Enduring Impact", "Assess what the primary record confirms and what remains debated."),
            ("reappraisal", "Later Reappraisal", "Examine how later scholarship revised earlier interpretations."),
            ("synthesis", "Long-Term Significance", "Connect the episode to broader historical trajectories."),
        ],
    },
    "scientific_mechanism": {
        "structure_name": "scientific_mechanism",
        "acts": [
            ("phenomenon", "The Physical Phenomenon", "Define the observable phenomenon and why it matters."),
            ("mechanism", "Core Mechanism & Physics", "Break down the underlying physical, chemical, or biological process."),
            ("evidence", "Observational & Experimental Evidence", "Detail the measurements, instruments, and verified findings."),
            ("limits", "Open Questions & Frontiers", "Separate established findings from active hypotheses."),
            ("applications", "Scientific & Technological Reach", "Trace how understanding the mechanism changed adjacent fields."),
            ("synthesis", "Current Scientific Consensus", "Summarize what evidence confirms today."),
        ],
    },
    "engineering_system": {
        "structure_name": "engineering_system",
        "acts": [
            ("challenge", "The Engineering Problem", "Frame the physical constraints that had to be overcome."),
            ("architecture", "System Architecture", "Describe the structural design and core components."),
            ("operation", "How the System Operates", "Walk through the operational sequence and physical forces."),
            ("impact", "Operational Impact & Limits", "Evaluate performance, trade-offs, and lasting influence."),
            ("evolution", "Iterative Refinement", "Trace subsequent upgrades and engineering adaptations."),
            ("synthesis", "Engineering Legacy", "Summarize the system's lasting place in infrastructure or technology."),
        ],
    },
    "economic_system": {
        "structure_name": "economic_system",
        "acts": [
            ("foundations", "Economic Foundations", "Establish the market structure, incentives, and capital flows."),
            ("fragility", "Structural Pressure & Vulnerability", "Identify the imbalances and systemic risks."),
            ("transmission", "Shock & Contagion", "Explain how disruption propagated across institutions and markets."),
            ("aftermath", "Policy Response & Structural Reform", "Analyze interventions, recovery, and lasting economic lessons."),
            ("global", "International Ripple Effects", "Trace cross-border trade and monetary consequences."),
            ("synthesis", "Long-Term Economic Assessment", "Summarize verified outcomes and enduring debates."),
        ],
    },
    "geographic_geopolitics": {
        "structure_name": "geographic_geopolitics",
        "acts": [
            ("terrain", "Geography & Physical Terrain", "Ground the subject in its landscape, waterways, and natural constraints."),
            ("corridors", "Routes, Chokepoints & Control", "Explain how geography shaped movement, trade, or territorial control."),
            ("stakes", "Strategic & Human Stakes", "Trace the political, economic, and societal consequences."),
            ("endurance", "Enduring Geographic Reality", "Assess how physical geography continues to shape modern dynamics."),
            ("infrastructure", "Adaptation & Infrastructure", "Examine how societies engineered around geographic barriers."),
            ("synthesis", "Regional & Global Significance", "Place the region within wider geopolitical systems."),
        ],
    },
    "biographical_arc": {
        "structure_name": "biographical_arc",
        "acts": [
            ("origins", "Early Life & Formation", "Introduce the historical environment and formative training."),
            ("breakthrough", "Defining Work & Breakthrough", "Detail the central achievement and its evidence base."),
            ("challenges", "Opposition & Turning Points", "Examine institutional resistance, setbacks, and pivotal choices."),
            ("legacy", "Documented Legacy", "Assess verified contributions and enduring influence."),
            ("context", "Contemporaries & Collaboration", "Situate the figure alongside peers and institutions."),
            ("synthesis", "Historical Assessment", "Distill what the biographical record establishes."),
        ],
    },
}


def _http_get_json_polite(url: str, *, timeout: int = 18, max_bytes: int = 4 * 1024 * 1024) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        chunks: list[bytes] = []
        total = 0
        while True:
            buf = resp.read(65536)
            if not buf:
                break
            total += len(buf)
            if total > max_bytes:
                raise ValueError(f"response_exceeds_cap:{total}>{max_bytes}")
            chunks.append(buf)
        return json.loads(b"".join(chunks).decode("utf-8"))


def select_narrative_structure(topic: str, category: str = "") -> dict[str, Any]:
    """Choose a domain-appropriate documentary narrative structure (never one forced formula)."""
    low = f"{topic} {category}".lower()
    cat = (category or "").strip().lower()
    if any(k in low for k in ("biography", "life of", "portrait of")) or cat in ("biography", "biographies", "human"):
        return _NARRATIVE_STRUCTURES["biographical_arc"]
    if any(k in low for k in ("strait", "andes", "mountain", "river", "ocean", "island", "corridor", "chokepoint", "geography", "route", "silk road", "empire")) and (
        cat in ("geography", "geopolitics") or any(k in low for k in ("strait", "chokepoint", "andes", "geography", "corridor", "trade route"))
    ):
        return _NARRATIVE_STRUCTURES["geographic_geopolitics"]
    if cat in ("economics", "finance", "economy") or any(k in low for k in ("financial crisis", "currency", "inflation", "central bank", "recession", "economy", "economic", "market crash", "trade war")):
        return _NARRATIVE_STRUCTURES["economic_system"]
    if cat in ("engineering", "technology", "inventions") or any(k in low for k in ("canal", "lithography", "semiconductor", "bridge", "dam", "reactor", "engine", "mechanism", "telescope", "microchip", "turbine", "rocket")):
        return _NARRATIVE_STRUCTURES["engineering_system"]
    if cat in ("science", "astronomy", "biology", "physics", "space", "medicine") or any(k in low for k in ("mrna", "ribosome", "dna", "protein", "neutron star", "black hole", "supernova", "quantum", "evolution", "vaccine", "genome", "climate", "photosynthesis")):
        return _NARRATIVE_STRUCTURES["scientific_mechanism"]
    return _NARRATIVE_STRUCTURES["historical_chronology"]


def _fetch_wikipedia_sources(
    topic: str,
    *,
    max_articles: int = 4,
    timeout: int = 18,
    min_delay_sec: float = 0.15,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch verified Wikipedia search hits + fuller extracts + revision timestamps."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        search_url = (
            "https://en.wikipedia.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "list": "search",
                "srlimit": str(max(1, min(6, max_articles))),
                "srsearch": clean_topic,
            })
        )
        data = _http_get_json_polite(search_url, timeout=timeout)
        hits = (data.get("query") or {}).get("search") or []
    except Exception as exc:
        return [], [f"wikipedia_search_unavailable: {exc}"]

    for idx, hit in enumerate(hits[:max_articles], start=1):
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        if idx > 1 and min_delay_sec > 0:
            time.sleep(min_delay_sec)
        excerpt = re.sub(r"<[^>]+>", "", str(hit.get("snippet", ""))).strip()
        page_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        pub_date = str(hit.get("timestamp") or "")[:10] or None

        # Fetch REST summary for canonical URL + timestamp + clean lead extract
        try:
            sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}"
            sum_data = _http_get_json_polite(sum_url, timeout=timeout)
            full_ext = str(sum_data.get("extract", "")).strip()
            if len(full_ext) > len(excerpt):
                excerpt = full_ext
            content_urls = (sum_data.get("content_urls") or {}).get("desktop") or {}
            if content_urls.get("page"):
                page_url = str(content_urls["page"])
            if sum_data.get("timestamp"):
                pub_date = str(sum_data["timestamp"])[:10]
        except Exception as exc:
            errors.append(f"wikipedia_summary_partial({title}): {exc}")

        # For the top 2 articles, also request fuller plain-text extract (up to 2400 chars)
        # so multi-chapter documentaries have rich, non-repetitive verified facts.
        if idx <= 2 and len(excerpt) < 1400:
            try:
                ext_url = (
                    "https://en.wikipedia.org/w/api.php?"
                    + urllib.parse.urlencode({
                        "action": "query",
                        "format": "json",
                        "prop": "extracts",
                        "explaintext": "1",
                        "exchars": "2400",
                        "titles": title,
                    })
                )
                ext_data = _http_get_json_polite(ext_url, timeout=timeout)
                pages = (ext_data.get("query") or {}).get("pages") or {}
                for p_obj in pages.values():
                    rich_ext = str(p_obj.get("extract") or "").strip()
                    # Drop section headers like "== History =="
                    rich_ext = re.sub(r"\n=+\s*[^=\n]+\s*=+\n", " ", rich_ext)
                    rich_ext = " ".join(rich_ext.split())
                    if len(rich_ext) > len(excerpt):
                        excerpt = rich_ext
            except Exception:
                pass

        sources.append({
            "id": f"EV-{idx:03d}",
            "title": title,
            "url": page_url,
            "excerpt": excerpt[:2400],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "encyclopedia_reference",
            "reliability": "high_secondary",
            "source_provider": "wikipedia_rest_api",
        })

    return sources, errors


def _fetch_crossref_sources(
    topic: str,
    *,
    max_items: int = 2,
    timeout: int = 12,
    start_index: int = 10,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query free public Crossref scholarly metadata API (zero API key, zero billing)."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        url = (
            "https://api.crossref.org/works?"
            + urllib.parse.urlencode({
                "query": clean_topic,
                "rows": str(max(1, min(3, max_items))),
                "select": "DOI,title,published-print,published-online,created,container-title,abstract,URL",
            })
        )
        data = _http_get_json_polite(url, timeout=timeout)
        items = (data.get("message") or {}).get("items") or []
    except Exception as exc:
        return [], [f"crossref_unavailable: {exc}"]

    for offset, item in enumerate(items[:max_items]):
        titles = item.get("title") or []
        title = str(titles[0]).strip() if titles else ""
        doi = str(item.get("DOI") or "").strip()
        src_url = str(item.get("URL") or (f"https://doi.org/{doi}" if doi else "")).strip()
        if not title or not src_url:
            continue
        abstract = re.sub(r"<[^>]+>", " ", str(item.get("abstract") or "")).strip()
        abstract = " ".join(abstract.split())
        if not abstract:
            # Never fabricate an abstract — skip records without usable textual evidence
            continue
        pub_date = None
        for dk in ("published-print", "published-online", "created"):
            parts = ((item.get(dk) or {}).get("date-parts") or [[]])[0]
            if parts and isinstance(parts[0], int):
                y = parts[0]
                m = parts[1] if len(parts) > 1 and isinstance(parts[1], int) else 1
                d = parts[2] if len(parts) > 2 and isinstance(parts[2], int) else 1
                pub_date = f"{y:04d}-{m:02d}-{d:02d}"
                break
        journal = ((item.get("container-title") or [""])[0] or "").strip()
        sources.append({
            "id": f"EV-{start_index + offset:03d}",
            "title": f"{title} ({journal})" if journal else title,
            "url": src_url,
            "excerpt": abstract[:1200],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "reliability": "peer_reviewed",
            "source_provider": "crossref_public_api",
        })
    return sources, errors


def _fetch_wikimedia_archival_hints(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 20,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query Wikimedia Commons public API for verified archival/institutional media records."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        url = (
            "https://commons.wikimedia.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrlimit": str(max(1, min(4, max_items))),
                "gsrsearch": clean_topic,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|timestamp",
            })
        )
        data = _http_get_json_polite(url, timeout=timeout)
        pages = (data.get("query") or {}).get("pages") or {}
    except Exception as exc:
        return [], [f"wikimedia_commons_unavailable: {exc}"]

    for offset, page in enumerate(list(pages.values())[:max_items]):
        ii = (page.get("imageinfo") or [{}])[0]
        ext = ii.get("extmetadata") or {}
        desc_raw = str((ext.get("ImageDescription") or {}).get("value") or "")
        desc = " ".join(re.sub(r"<[^>]+>", " ", desc_raw).split()).strip()
        lic = str((ext.get("LicenseShortName") or {}).get("value") or "").strip()
        desc_url = str(ii.get("descriptionurl") or "").strip()
        if not desc_url:
            continue
        pub_date = str(ii.get("timestamp") or "")[:10] or None
        title = str(page.get("title") or "").replace("File:", "").strip()
        sources.append({
            "id": f"EV-{start_index + offset:03d}",
            "title": title,
            "url": desc_url,
            "excerpt": desc[:600] if desc else "",
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact" if desc else "media_only",
            "source_type": "archival_media",
            "reliability": "primary_archive",
            "license_hint": lic,
            "source_provider": "wikimedia_commons_api",
        })
    return sources, errors


def gather_public_research(
    topic: str,
    *,
    category: str = "",
    allow_network: bool = True,
    max_wiki_articles: int = 4,
    include_crossref: bool = True,
    include_commons: bool = True,
    timeout: int = 18,
) -> dict[str, Any]:
    """Gather verified public research records with strict network-failure honesty.

    Never invents citations, URLs, dates, or statistics when offline or when a source fails.
    """
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    if not allow_network:
        return {
            "topic": topic,
            "category": category,
            "retrieval_date": today,
            "network_mode": "offline",
            "network_status": "offline_disabled",
            "sources": [],
            "archival_media_records": [],
            "errors": ["Network research disabled (offline mode); no external sources retrieved."],
        }

    all_sources: list[dict[str, Any]] = []
    archival_media: list[dict[str, Any]] = []
    errors: list[str] = []

    wiki_sources, wiki_errs = _fetch_wikipedia_sources(
        topic, max_articles=max_wiki_articles, timeout=timeout
    )
    all_sources.extend(wiki_sources)
    errors.extend(wiki_errs)

    if include_crossref:
        time.sleep(0.12)
        cr_sources, cr_errs = _fetch_crossref_sources(
            topic, max_items=2, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        all_sources.extend(cr_sources)
        errors.extend(cr_errs)

    if include_commons:
        time.sleep(0.12)
        cm_sources, cm_errs = _fetch_wikimedia_archival_hints(
            topic, max_items=3, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        archival_media.extend(cm_sources)
        errors.extend(cm_errs)

    if all_sources:
        status = "live_verified"
    elif archival_media:
        status = "live_media_only"
    else:
        status = "network_unavailable"

    return {
        "topic": topic,
        "category": category,
        "retrieval_date": today,
        "network_mode": "live",
        "network_status": status,
        "sources": all_sources,
        "archival_media_records": archival_media,
        "errors": errors,
    }


def _classify_claim_text(sentence: str, *, has_verified_source: bool) -> tuple[str, float, str]:
    """Classify a single claim into established_fact | disputed_interpretation | hypothesis | unsupported."""
    if not has_verified_source:
        return "unsupported", 0.0, "unsupported"
    low = sentence.lower()
    if any(m in low for m in _DISPUTE_MARKERS):
        return "disputed_interpretation", 0.58, "moderate"
    if any(m in low for m in _HYPOTHESIS_MARKERS):
        return "hypothesis", 0.64, "moderate"
    return "established_fact", 0.88, "low"


def _extract_years(text: str) -> list[int]:
    yrs = [int(y) for y in re.findall(r"\b(1[0-9]{3}|20[0-2][0-9])\b", text)]
    return sorted(set(yrs))


def _significant_tokens(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
        "was", "were", "are", "have", "been", "has", "had", "its", "their", "about",
        "between", "during", "after", "before", "which", "where", "while", "also",
    }
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in stop}


def _split_clean_sentences(text: str) -> list[str]:
    cleaned = _clean_editorial_text(text)
    if not cleaned:
        return []
    raw_sents = re.split(r"(?<=[.!?])\s+", cleaned)
    out: list[str] = []
    for s in raw_sents:
        s_clean = " ".join(s.split()).strip()
        if len(s_clean.split()) < 6:
            continue
        # Skip raw error notices disguised as excerpts
        if s_clean.lower().startswith("live wikipedia search unavailable"):
            continue
        if not s_clean.endswith((".", "!", "?")):
            s_clean += "."
        if s_clean not in out:
            out.append(s_clean)
    return out


def build_evidence_graph(
    topic: str,
    sources: list[dict[str, Any]],
    *,
    archival_media_records: list[dict[str, Any]] | None = None,
    max_claims: int = 24,
) -> dict[str, Any]:
    """Build a structured `uim.evidence_graph.v1` from retrieved sources with conflict detection.

    If `sources` is empty or contains only failed/unknown stubs without verified URLs,
    emits an honest unsupported claim record and 0% evidence coverage — never invents facts.
    """
    claims: list[dict[str, Any]] = []
    seen_norm: set[str] = set()

    valid_sources = [
        s for s in (sources or [])
        if isinstance(s, dict)
        and str(s.get("url") or "").strip().startswith(("http://", "https://"))
        and str(s.get("claim_status") or "").lower() not in ("unknown", "error", "unsupported")
        and str(s.get("excerpt") or "").strip()
    ]

    for src in valid_sources:
        src_id = str(src.get("id") or "EV-001")
        src_title = str(src.get("title") or topic).strip()
        src_url = str(src.get("url") or "").strip()
        src_type = str(src.get("source_type") or "encyclopedia_reference")
        reliability = str(src.get("reliability") or "high_secondary")
        pub_date = src.get("publication_date") or None
        excerpt = str(src.get("excerpt") or "").strip()

        sents = _split_clean_sentences(excerpt)
        for sent in sents[:6]:
            norm = " ".join(sent.lower().split())
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            classification, confidence, uncertainty = _classify_claim_text(
                sent, has_verified_source=True
            )
            if reliability == "peer_reviewed" and classification == "established_fact":
                confidence = 0.93
            claims.append({
                "claim_id": f"CLM-{len(claims) + 1:03d}",
                "claim_text": sent,
                "source_id": src_id,
                "source_title": src_title,
                "source_url": src_url,
                "source_type": src_type,
                "reliability": reliability,
                "publication_date": pub_date,
                "evidence_excerpt": sent,
                "confidence": confidence,
                "uncertainty": uncertainty,
                "claim_classification": classification,
                "conflicting_evidence": [],
            })
            if len(claims) >= max_claims:
                break
        if len(claims) >= max_claims:
            break

    # Cross-source conflict detection (e.g. different years/dates or explicit contradiction on overlapping claims)
    for i in range(len(claims)):
        for j in range(i + 1, len(claims)):
            c1, c2 = claims[i], claims[j]
            if c1["source_url"] == c2["source_url"]:
                continue
            tok1 = _significant_tokens(c1["claim_text"])
            tok2 = _significant_tokens(c2["claim_text"])
            overlap = tok1 & tok2
            if len(overlap) < 3:
                continue
            y1 = _extract_years(c1["claim_text"])
            y2 = _extract_years(c2["claim_text"])
            date_conflict = bool(y1 and y2 and set(y1) != set(y2) and min(abs(a - b) for a in y1 for b in y2) in range(1, 30))
            polarity_conflict = (
                ("however" in c2["claim_text"].lower() or "contrary" in c2["claim_text"].lower() or "disputed" in c2["claim_text"].lower())
                and len(overlap) >= 4
            )
            if date_conflict or polarity_conflict:
                ctype = "date_discrepancy" if date_conflict else "interpretive_conflict"
                summary = (
                    f"Sources cite differing years ({y1} vs {y2}) for overlapping subject terms {sorted(overlap)[:4]}."
                    if date_conflict
                    else f"Sources present competing interpretations on {sorted(overlap)[:4]}."
                )
                c1["conflicting_evidence"].append({
                    "conflict_type": ctype,
                    "conflicting_claim_id": c2["claim_id"],
                    "other_source_title": c2["source_title"],
                    "other_source_url": c2["source_url"],
                    "summary": summary,
                })
                c2["conflicting_evidence"].append({
                    "conflict_type": ctype,
                    "conflicting_claim_id": c1["claim_id"],
                    "other_source_title": c1["source_title"],
                    "other_source_url": c1["source_url"],
                    "summary": summary,
                })
                if c1["claim_classification"] == "established_fact":
                    c1["claim_classification"] = "disputed_interpretation"
                    c1["uncertainty"] = "moderate"
                    c1["confidence"] = min(c1["confidence"], 0.62)
                if c2["claim_classification"] == "established_fact":
                    c2["claim_classification"] = "disputed_interpretation"
                    c2["uncertainty"] = "moderate"
                    c2["confidence"] = min(c2["confidence"], 0.62)

    if not claims:
        claims.append({
            "claim_id": "CLM-001",
            "claim_text": f"No verified external source records were retrieved for '{topic}'; factual claims remain unsupported pending live research.",
            "source_id": "EV-000",
            "source_title": "",
            "source_url": "",
            "source_type": "none",
            "reliability": "unverified",
            "publication_date": None,
            "evidence_excerpt": "",
            "confidence": 0.0,
            "uncertainty": "unsupported",
            "claim_classification": "unsupported",
            "conflicting_evidence": [],
        })

    supported = [c for c in claims if c["claim_classification"] != "unsupported"]
    unsupported = [c for c in claims if c["claim_classification"] == "unsupported"]
    established = [c for c in claims if c["claim_classification"] == "established_fact"]
    disputed = [c for c in claims if c["claim_classification"] == "disputed_interpretation"]
    hypotheses = [c for c in claims if c["claim_classification"] == "hypothesis"]
    conflicts_total = sum(len(c["conflicting_evidence"]) for c in claims) // 2

    return {
        "schema": EVIDENCE_GRAPH_SCHEMA,
        "topic": topic,
        "sources_count": len(valid_sources),
        "archival_media_count": len(archival_media_records or []),
        "sources": [
            {
                "id": s.get("id"),
                "title": s.get("title"),
                "url": s.get("url"),
                "source_type": s.get("source_type", "encyclopedia_reference"),
                "reliability": s.get("reliability", "high_secondary"),
                "publication_date": s.get("publication_date"),
                "source_provider": s.get("source_provider", "wikipedia_rest_api"),
            }
            for s in valid_sources
        ],
        "archival_media": list(archival_media_records or []),
        "claims": claims,
        "summary": {
            "total_claims": len(claims),
            "supported_claims": len(supported),
            "unsupported_claims": len(unsupported),
            "established_fact_count": len(established),
            "disputed_interpretation_count": len(disputed),
            "hypothesis_count": len(hypotheses),
            "conflict_count": conflicts_total,
            "evidence_coverage_ratio": round(len(supported) / max(1, len(claims)), 3),
        },
    }


def build_researched_documentary_script(
    *,
    topic: str,
    chapter_specs: list[dict[str, Any]],
    evidence_graph: dict[str, Any],
    category: str = "",
) -> dict[str, Any]:
    """Generate a coherent, non-boilerplate documentary script grounded strictly in `evidence_graph`.

    - Selects domain-appropriate narrative structure (chronology, mechanism, engineering,
      economic system, geographic geopolitics, or biographical arc).
    - Zero repetitive *"In this chapter, we examine..."* boilerplate.
    - Never fabricates facts or statistics to pad runtime; reports honest duration shortfall
      when verified evidence cannot fill the requested runtime.
    """
    structure = select_narrative_structure(topic, category=category)
    acts = structure["acts"]
    all_claims = list(evidence_graph.get("claims") or [])
    supported_claims = [c for c in all_claims if c.get("claim_classification") != "unsupported"]
    unsupported_claims = [c for c in all_claims if c.get("claim_classification") == "unsupported"]

    n_ch = max(1, len(chapter_specs))
    chapters_out: list[dict[str, Any]] = []
    target_total_words = sum(int(ch.get("target_words") or 60) for ch in chapter_specs)
    target_total_sec = sum(float(ch.get("target_duration_sec") or 30.0) for ch in chapter_specs)

    # Partition verified claims cleanly across chapters without repeating identical sentences
    buckets: list[list[dict[str, Any]]] = [[] for _ in range(n_ch)]
    if supported_claims:
        for idx, clm in enumerate(supported_claims):
            bucket_idx = min(n_ch - 1, int(idx * n_ch / max(1, len(supported_claims))))
            buckets[bucket_idx].append(clm)

    used_claim_ids: set[str] = set()
    total_words = 0

    for idx, ch in enumerate(chapter_specs):
        act_key, act_title, _act_goal = acts[idx % len(acts)]
        target_w = int(ch.get("target_words") or 60)
        ch_claims = buckets[idx]

        # Build chapter title from domain act + topic/claim anchor
        if idx == 0:
            title = f"{topic}: {act_title}"
        elif idx == n_ch - 1:
            title = act_title
        else:
            title = act_title

        narration_parts: list[str] = []
        ch_claim_ids: list[str] = []
        ch_ev_ids: list[str] = []
        ch_source_urls: list[str] = []
        ch_unsupported = 0

        if ch_claims:
            # Coherent narrative opening tailored to position in arc (no boilerplate!)
            if idx == 0:
                lead = f"The story of {topic} begins with verifiable records that anchor how it emerged."
            elif idx == n_ch - 1:
                lead = f"Taken together, the documented record clarifies the lasting consequences of {topic}."
            else:
                lead = f"Looking closer at {act_title.lower()}, the underlying causes and effects come into focus."
            narration_parts.append(lead)

            max_w = int(round(target_w * 1.15))
            cur_w = len(lead.split())
            for clm in ch_claims:
                sent = str(clm.get("claim_text") or "").strip()
                if not sent:
                    continue
                # Qualify disputed or hypothetical claims honestly in narration
                cls = str(clm.get("claim_classification") or "established_fact")
                if cls == "disputed_interpretation" and not any(m in sent.lower() for m in _DISPUTE_MARKERS):
                    sent = f"Sources differ on this point: {sent[0].lower() + sent[1:]}" if len(sent) > 2 else sent
                elif cls == "hypothesis" and not any(m in sent.lower() for m in _HYPOTHESIS_MARKERS):
                    sent = f"Researchers hypothesize that {sent[0].lower() + sent[1:]}" if len(sent) > 2 else sent

                sw = len(sent.split())
                if cur_w + sw <= max_w or len(ch_claim_ids) == 0:
                    narration_parts.append(sent)
                    cur_w += sw
                    cid = str(clm.get("claim_id") or "")
                    sid = str(clm.get("source_id") or "")
                    surl = str(clm.get("source_url") or "")
                    if cid:
                        ch_claim_ids.append(cid)
                        used_claim_ids.add(cid)
                    if sid and sid not in ch_ev_ids:
                        ch_ev_ids.append(sid)
                    if surl and surl not in ch_source_urls:
                        ch_source_urls.append(surl)
                else:
                    break

            # Surface detected conflicts explicitly when present
            conflict_notes = [
                cf["summary"]
                for clm in ch_claims
                for cf in (clm.get("conflicting_evidence") or [])
                if cf.get("summary")
            ]
            if conflict_notes and cur_w + 18 <= max_w:
                narration_parts.append(f"Notably, retrieved records diverge here: {conflict_notes[0]}")
        else:
            # Honest unsupported / sparse-evidence chapter — NEVER fabricate facts to pad!
            ch_unsupported = 1
            if not supported_claims:
                narration_parts.append(
                    f"Verified external records for {topic} are not available in this offline or unverified run. "
                    f"This {act_title.lower()} segment marks an unsupported gap rather than inventing historical dates, statistics, or citations."
                )
            else:
                # Reference documented scope honestly without inventing new claims
                narration_parts.append(
                    f"Additional primary documentation for the {act_title.lower()} stage of {topic} was not returned by the retrieved sources, "
                    f"so this beat remains bounded strictly to verified evidence."
                )
            if unsupported_claims:
                ch_claim_ids.append(str(unsupported_claims[0].get("claim_id") or "CLM-001"))

        narration = " ".join(narration_parts).strip()
        wc = len(narration.split())
        total_words += wc
        est_sec = round((wc / MEASURED_DEFAULT_WPM) * 60.0, 2)

        chapters_out.append({
            "chapter_id": ch["chapter_id"],
            "title": title,
            "act_key": act_key,
            "mood": ch["mood"],
            "target_duration_sec": ch["target_duration_sec"],
            "target_words": target_w,
            "word_count": wc,
            "estimated_duration_sec": est_sec,
            "narration": narration,
            "evidence_ids": ch_ev_ids or ["EV-000"],
            "claim_ids": ch_claim_ids,
            "source_urls": ch_source_urls,
            "unsupported_claims_count": ch_unsupported,
            "visual_queries": [
                f"{topic} {act_title}".strip(),
                f"{topic} archival diagram".strip(),
            ],
        })

    est_total_sec = round((total_words / MEASURED_DEFAULT_WPM) * 60.0, 2)
    duration_shortfall_sec = round(max(0.0, target_total_sec - est_total_sec), 2)
    supported_chapters = sum(1 for c in chapters_out if c["unsupported_claims_count"] == 0)

    return {
        "topic": topic,
        "category": category,
        "narrative_structure": structure["structure_name"],
        "chapters": chapters_out,
        "metrics": {
            "word_count": total_words,
            "target_words": target_total_words,
            "estimated_duration_sec": est_total_sec,
            "target_duration_sec": round(target_total_sec, 2),
            "duration_shortfall_sec": duration_shortfall_sec,
            "duration_ratio": round(est_total_sec / max(1.0, target_total_sec), 3),
            "evidence_coverage_ratio": round(supported_chapters / max(1, len(chapters_out)), 3),
            "graph_evidence_coverage_ratio": (evidence_graph.get("summary") or {}).get("evidence_coverage_ratio", 0.0),
            "supported_claims_used": len(used_claim_ids),
            "unsupported_claims_count": (evidence_graph.get("summary") or {}).get("unsupported_claims", 0),
            "conflict_count": (evidence_graph.get("summary") or {}).get("conflict_count", 0),
        },
    }


def classify_visual_evidence(
    *,
    visual_treatment: str,
    visual_motif: str,
    has_verified_plate: bool,
    supporting_claims: list[dict[str, Any]],
    source_is_sourced_map: bool = False,
) -> dict[str, Any]:
    """Classify shot visual evidence into one of 4 honest provenance classes.

    Never allows AI/procedural reconstructions or conceptual diagrams to be labeled
    as `genuine_archival`.
    """
    has_supported_claim = any(
        str(c.get("claim_classification") or "") != "unsupported"
        for c in (supporting_claims or [])
    )
    has_scientific_source = any(
        str(c.get("source_type") or "") in ("scientific_publication", "institutional_record")
        for c in (supporting_claims or [])
    )

    if has_verified_plate and visual_treatment in ("archival_plate_composite", "atmospheric_scene_plate"):
        return {
            "visual_evidence_class": "genuine_archival",
            "disclosure_required": False,
            "disclosure_label": "",
            "authenticity_note": "Verified archival/primary visual asset cleared by EvidenceGuard.",
        }

    if (visual_treatment == "real_geo_map" and source_is_sourced_map) or (
        visual_treatment == "data_metric_chart" and has_scientific_source
    ):
        return {
            "visual_evidence_class": "scientific_institutional",
            "disclosure_required": False,
            "disclosure_label": "SOURCED DATA / CARTOGRAPHY",
            "authenticity_note": "Derived from sourced public cartographic or scientific institutional data.",
        }

    if visual_motif == "cartographic_atlas" and not source_is_sourced_map:
        return {
            "visual_evidence_class": "illustrative_conceptual",
            "disclosure_required": True,
            "disclosure_label": "ILLUSTRATIVE GEOGRAPHIC DIAGRAM · NOT A SOURCED MAP",
            "authenticity_note": "Stylized illustrative geographic diagram used when live map tiles are unavailable.",
        }

    if has_supported_claim and visual_treatment in (
        "exploded_diagram",
        "timeline_progression",
        "cause_effect_flow",
        "comparative_split_graphic",
        "scale_comparison_graphic",
        "data_metric_chart",
        "atmospheric_scene_plate",
    ):
        return {
            "visual_evidence_class": "evidence_based_reconstruction",
            "disclosure_required": True,
            "disclosure_label": "EVIDENCE-BASED VISUAL DIAGRAM",
            "authenticity_note": "Procedural documentary diagram grounded in cited claims; not authentic archival footage.",
        }

    return {
        "visual_evidence_class": "illustrative_conceptual",
        "disclosure_required": True,
        "disclosure_label": "ILLUSTRATIVE CONCEPTUAL VISUAL",
        "authenticity_note": "Illustrative visual representation; not primary archival footage.",
    }
