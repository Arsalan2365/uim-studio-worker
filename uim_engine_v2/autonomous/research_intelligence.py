"""Prompt 3/12 + Prompt 4/12 Autonomous Deep Research, Evidence Validation & Long-Form Script Intelligence.

Extends UniverseInMinute Studio's research-first documentary pipeline to support
evidence-grounded documentaries from 30 seconds to 60 minutes without fabricated
facts, artificial padding, or recycled chapters:
  1. Deep multi-source free public retrieval (Wikipedia full sections, Crossref,
     OpenAlex, Europe PMC, Internet Archive, Wikimedia Commons, World Bank /
     public geographic metadata) with polite rate-limiting and persistent local
     research caching for honest offline operation.
  2. Strengthened Evidence Graph (`uim.evidence_graph.v1` with v2 validation fields):
     - Independent source corroboration & syndication/mirror deduplication
     - Primary vs. secondary source distinction, authority & relevance scoring
     - Publication-date vs. event-date distinction & misleading-date warnings
     - Contradiction severity (`high` / `medium` / `low`) & unresolved conflict tracking
     - Unsupported-statistic detection
     - Honest narrative-dimension + duration-sufficiency `evidence_coverage_ratio`
  3. Long-form narrative synthesis (30s to 60m) across 6 domain-adaptive structures
     with global zero-repetition deduplication and strict duration honesty (132 WPM).
  4. Research-driven 4-class visual evidence classification.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from ..visual_intelligence.visual_brief_director import _clean_editorial_text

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

_IGNORED_WIKI_SECTIONS = frozenset({
    "see also",
    "references",
    "external links",
    "further reading",
    "notes",
    "bibliography",
    "sources",
    "citations",
    "gallery",
    "footnotes",
    "explanatory notes",
    "works cited",
})

_PRIMARY_SOURCE_TYPES = frozenset({
    "historical_archive",
    "archival_media",
    "government_publication",
    "scientific_publication",
    "institutional_dataset",
    "primary_record",
})

_NARRATIVE_STRUCTURES: dict[str, dict[str, Any]] = {
    "historical_chronology": {
        "structure_name": "historical_chronology",
        "required_dimensions": (
            "origins_context",
            "chronology_dates",
            "key_actors_entities",
            "causal_turning_point",
            "consequences_impact",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("context", "Historical Foundations", "Establish the setting, actors, and conditions."),
            ("origins", "Early Development", "Trace initial formation and formative institutions."),
            ("expansion", "Expansion & Consolidation", "Detail growth, administration, and territorial or cultural reach."),
            ("catalyst", "Turning Point & Escalation", "Explain the decisive shift and pressures driving change."),
            ("crisis", "Crisis & Disruption", "Examine acute conflict, fracture, or external shocks."),
            ("consequence", "Consequences & Realignment", "Trace direct outcomes and institutional transformation."),
            ("society", "Society & Material Culture", "Inspect daily life, economy, and social organization."),
            ("technology", "Infrastructure & Craft", "Examine engineering, logistics, and material systems."),
            ("governance", "Power & Administration", "Explain political structures, law, and governance."),
            ("archive", "Primary Records & Historiography", "Assess what primary records establish vs. what remains debated."),
            ("reappraisal", "Modern Scholarship & Reappraisal", "Examine how later research revised earlier interpretations."),
            ("legacy", "Enduring Historical Legacy", "Connect the episode to long-term historical trajectories."),
        ],
    },
    "scientific_mechanism": {
        "structure_name": "scientific_mechanism",
        "required_dimensions": (
            "phenomenon_definition",
            "physical_mechanism",
            "quantitative_measurements",
            "observational_or_experimental_evidence",
            "limits_open_questions",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("phenomenon", "The Physical Phenomenon", "Define the observable phenomenon and its scale."),
            ("discovery", "Discovery & Theoretical Origins", "Trace how the phenomenon was predicted or first observed."),
            ("structure", "Core Structure & Components", "Identify the physical constituents and architecture."),
            ("mechanism", "Core Mechanism & Dynamics", "Break down the underlying physical, chemical, or biological process."),
            ("energetics", "Forces, Energy & Regulation", "Explain energy transfer, stability, and regulatory controls."),
            ("evidence", "Observational & Experimental Evidence", "Detail measurements, instruments, and verified findings."),
            ("variation", "Edge Cases & Extremes", "Examine extreme regimes, exceptions, and boundary behavior."),
            ("methods", "Instrumentation & Measurement", "Explain how scientists observe and test the mechanism."),
            ("applications", "Scientific & Technological Reach", "Trace downstream impact across adjacent fields."),
            ("limits", "Open Questions & Active Hypotheses", "Separate established findings from active hypotheses."),
            ("replication", "Cross-Disciplinary Corroboration", "Connect independent lines of empirical evidence."),
            ("synthesis", "Current Scientific Consensus", "Summarize what verified evidence confirms today."),
        ],
    },
    "engineering_system": {
        "structure_name": "engineering_system",
        "required_dimensions": (
            "engineering_problem",
            "system_architecture",
            "operational_mechanics",
            "quantitative_specifications",
            "tradeoffs_and_impact",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("challenge", "The Engineering Problem", "Frame the physical constraints that had to be overcome."),
            ("precursors", "Early Attempts & Precursors", "Review earlier designs and why they failed or fell short."),
            ("architecture", "System Architecture", "Describe the structural layout and core subsystems."),
            ("operation", "Operational Mechanics", "Walk through the step-by-step physical sequence."),
            ("materials", "Materials, Precision & Tolerances", "Detail physical limits, materials, and manufacturing tolerances."),
            ("construction", "Construction & Deployment", "Trace real-world assembly, logistics, and human effort."),
            ("performance", "Measured Performance & Capacity", "Present verified throughput, scale, and efficiency metrics."),
            ("failure_modes", "Failure Modes & Safety Margins", "Examine bottlenecks, hazards, and engineering safeguards."),
            ("evolution", "Modernization & Upgrades", "Trace iterative refinements and subsequent generations."),
            ("economics", "Industrial & Economic Footprint", "Analyze supply chains, cost, and global infrastructure impact."),
            ("constraints", "Physical Limits & Next Frontiers", "Assess what physics or cost restricts next."),
            ("legacy", "Engineering Legacy", "Summarize the system's lasting place in infrastructure or technology."),
        ],
    },
    "economic_system": {
        "structure_name": "economic_system",
        "required_dimensions": (
            "market_foundations",
            "structural_vulnerabilities",
            "quantitative_indicators",
            "transmission_mechanism",
            "policy_and_aftermath",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("foundations", "Economic Foundations", "Establish the market structure, incentives, and capital flows."),
            ("boom", "Expansion & Capital Inflows", "Trace pre-crisis growth, credit expansion, and asset valuations."),
            ("fragility", "Structural Pressure & Vulnerability", "Identify imbalances, pegs, debt maturities, and systemic risks."),
            ("trigger", "The Initial Shock", "Detail the triggering market event and immediate reaction."),
            ("transmission", "Contagion & Transmission", "Explain how disruption propagated across institutions and borders."),
            ("banking", "Credit, Banking & Corporate Distress", "Examine balance-sheet stress and solvency cascades."),
            ("policy", "Policy Response & Intervention", "Analyze central bank, fiscal, and multilateral interventions."),
            ("social_impact", "Employment & Social Consequences", "Trace real-economy impacts on households and trade."),
            ("recovery", "Stabilization & Recovery", "Document how output, reserves, and currencies stabilized."),
            ("reform", "Institutional & Regulatory Reform", "Detail lasting changes to reserves, oversight, and governance."),
            ("debate", "Competing Economic Interpretations", "Compare competing diagnoses among economists."),
            ("synthesis", "Long-Term Economic Assessment", "Summarize verified outcomes and enduring lessons."),
        ],
    },
    "geographic_geopolitics": {
        "structure_name": "geographic_geopolitics",
        "required_dimensions": (
            "physical_geography",
            "strategic_corridors",
            "quantitative_scale",
            "political_control_history",
            "global_stakes",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("terrain", "Geography & Physical Terrain", "Ground the subject in its landscape, waterways, and natural constraints."),
            ("hydrology", "Climate, Bathymetry & Natural Barriers", "Explain environmental forces shaping passage and settlement."),
            ("corridors", "Routes, Chokepoints & Movement", "Show how geography channels trade, migration, or logistics."),
            ("historical_control", "Historical Control & Rivalry", "Trace how states and empires contested the corridor."),
            ("infrastructure", "Ports, Roads & Adaptation", "Examine how societies engineered around geographic barriers."),
            ("commerce", "Trade Flows & Resource Dependence", "Detail measurable cargo, energy, or commodity volumes."),
            ("security", "Security Incidents & Flashpoints", "Document verified crises, blockades, or military standoffs."),
            ("law", "Maritime & Territorial Law", "Explain legal regimes, treaties, and transit rights."),
            ("alternatives", "Bypass Routes & Vulnerabilities", "Assess pipelines, rail links, and alternate corridors."),
            ("regional", "Regional Actors & Alliances", "Situate bordering states and their competing interests."),
            ("global", "Global Supply-Chain Stakes", "Connect local geography to worldwide economic stability."),
            ("endurance", "Enduring Geographic Reality", "Assess why physical geography continues to constrain policy."),
        ],
    },
    "biographical_arc": {
        "structure_name": "biographical_arc",
        "required_dimensions": (
            "early_formation",
            "chronology_dates",
            "defining_work",
            "collaborators_and_context",
            "documented_legacy",
            "independent_or_primary_backing",
        ),
        "acts": [
            ("origins", "Early Life & Formation", "Introduce the historical environment and formative education."),
            ("influences", "Mentors & Intellectual Environment", "Trace the thinkers, institutions, and ideas that shaped early work."),
            ("entry", "First Major Works", "Detail early projects, notebooks, or publications."),
            ("breakthrough", "Defining Work & Breakthrough", "Detail the central achievement and its evidence base."),
            ("method", "Method, Craft & Technical Depth", "Explain how the work functioned in concrete terms."),
            ("collaborators", "Collaborators & Contemporaries", "Situate the figure alongside peers and institutions."),
            ("challenges", "Opposition & Turning Points", "Examine institutional barriers, setbacks, and pivotal choices."),
            ("later_years", "Later Career & Final Years", "Document subsequent work, health, or shifting priorities."),
            ("reception", "Immediate Reception", "Trace how contemporaries evaluated the work."),
            ("rediscovery", "Rediscovery & Reassessment", "Examine how later generations re-evaluated the record."),
            ("debate", "Biographical Debates", "Distinguish documented attribution from myth or controversy."),
            ("legacy", "Documented Legacy", "Assess verified contributions and enduring influence."),
        ],
    },
}


def _http_get_json_polite(url: str, *, timeout: int = 18, max_bytes: int = 6 * 1024 * 1024) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    for attempt in range(2):
        try:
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
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            raise
    raise RuntimeError("http_get_json_polite_exhausted")


def compute_adaptive_chapter_structure(target_duration_sec: float) -> list[dict[str, Any]]:
    """Adaptive chapter count and word budget from 30 seconds to 60 minutes (132 WPM)."""
    dur = max(30.0, float(target_duration_sec))
    if dur <= 65.0:
        n_ch = 2
    elif dur <= 180.0:
        n_ch = 3
    elif dur <= 360.0:
        n_ch = 5
    elif dur <= 720.0:
        n_ch = 7
    elif dur <= 1350.0:
        n_ch = 10
    elif dur <= 2400.0:
        n_ch = 12
    else:
        n_ch = min(18, max(12, int(round(dur / 240.0))))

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


def _split_wikipedia_sections(full_text: str, *, max_sections: int = 8) -> list[tuple[str, str]]:
    """Split Wikipedia plain-text extract into (section_title, section_body) tuples, dropping boilerplate sections."""
    if not full_text:
        return []
    parts = re.split(r"\n(={2,3})\s*([^=\n]+?)\s*\1\n", full_text)
    sections: list[tuple[str, str]] = []
    lead = " ".join(parts[0].split()).strip()
    if len(lead.split()) >= 25:
        sections.append(("Overview", lead[:2600]))
    i = 1
    while i + 2 < len(parts):
        sec_title = parts[i + 1].strip()
        raw_body = re.sub(r"={2,6}\s*[^=\n]+?\s*={2,6}", " ", parts[i + 2])
        sec_body = " ".join(raw_body.split()).strip()
        i += 3
        if sec_title.lower() in _IGNORED_WIKI_SECTIONS:
            continue
        if len(sec_body.split()) < 30:
            continue
        sections.append((sec_title, sec_body[:2600]))
        if len(sections) >= max_sections:
            break
    return sections


def _fetch_wikipedia_sources(
    topic: str,
    *,
    max_articles: int = 4,
    max_sections_per_article: int = 6,
    deep_sections: bool = True,
    timeout: int = 18,
    min_delay_sec: float = 0.12,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch verified Wikipedia search hits + multi-section plain-text extracts + revision timestamps."""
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
                "srlimit": str(max(1, min(8, max_articles))),
                "srsearch": clean_topic,
            })
        )
        data = _http_get_json_polite(search_url, timeout=timeout)
        hits = (data.get("query") or {}).get("search") or []
    except Exception as exc:
        return [], [f"wikipedia_search_unavailable: {exc}"]

    ev_counter = 1
    for idx, hit in enumerate(hits[:max_articles], start=1):
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        if idx > 1 and min_delay_sec > 0:
            time.sleep(min_delay_sec)
        excerpt = re.sub(r"<[^>]+>", "", str(hit.get("snippet", ""))).strip()
        page_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        pub_date = str(hit.get("timestamp") or "")[:10] or None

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

        added_sections = False
        if deep_sections and max_sections_per_article > 1:
            try:
                ext_url = (
                    "https://en.wikipedia.org/w/api.php?"
                    + urllib.parse.urlencode({
                        "action": "query",
                        "format": "json",
                        "prop": "extracts",
                        "explaintext": "1",
                        "titles": title,
                    })
                )
                ext_data = _http_get_json_polite(ext_url, timeout=timeout)
                pages = (ext_data.get("query") or {}).get("pages") or {}
                for p_obj in pages.values():
                    raw_full = str(p_obj.get("extract") or "").strip()[:56000]
                    sec_list = _split_wikipedia_sections(raw_full, max_sections=max_sections_per_article)
                    for sec_name, sec_body in sec_list:
                        anchor = urllib.parse.quote(sec_name.replace(" ", "_"))
                        sec_url = page_url if sec_name == "Overview" else f"{page_url}#{anchor}"
                        sources.append({
                            "id": f"EV-{ev_counter:03d}",
                            "title": f"{title} — {sec_name}" if sec_name != "Overview" else title,
                            "section_title": sec_name,
                            "base_article": title,
                            "url": sec_url,
                            "excerpt": sec_body,
                            "retrieval_date": today,
                            "publication_date": pub_date,
                            "claim_status": "fact",
                            "source_type": "encyclopedia_reference",
                            "source_tier": "secondary",
                            "reliability": "high_secondary",
                            "source_provider": "wikipedia_sections_api",
                        })
                        ev_counter += 1
                        added_sections = True
            except Exception as exc:
                errors.append(f"wikipedia_sections_partial({title}): {exc}")

        if not added_sections and excerpt:
            sources.append({
                "id": f"EV-{ev_counter:03d}",
                "title": title,
                "section_title": "Overview",
                "base_article": title,
                "url": page_url,
                "excerpt": excerpt[:2400],
                "retrieval_date": today,
                "publication_date": pub_date,
                "claim_status": "fact",
                "source_type": "encyclopedia_reference",
                "source_tier": "secondary",
                "reliability": "high_secondary",
                "source_provider": "wikipedia_rest_api",
            })
            ev_counter += 1

    return sources, errors


def _fetch_crossref_sources(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 50,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Query free public Crossref scholarly metadata API (zero API key, zero billing)."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped_missing_abstract = 0
    try:
        url = (
            "https://api.crossref.org/works?"
            + urllib.parse.urlencode({
                "query": clean_topic,
                "rows": str(max(1, min(6, max_items * 2))),
                "select": "DOI,title,published-print,published-online,created,container-title,abstract,URL",
            })
        )
        data = _http_get_json_polite(url, timeout=timeout)
        items = (data.get("message") or {}).get("items") or []
    except Exception as exc:
        return [], [f"crossref_unavailable: {exc}"], 0

    for item in items:
        if len(sources) >= max_items:
            break
        titles = item.get("title") or []
        title = str(titles[0]).strip() if titles else ""
        doi = str(item.get("DOI") or "").strip()
        src_url = str(item.get("URL") or (f"https://doi.org/{doi}" if doi else "")).strip()
        if not title or not src_url:
            continue
        abstract = " ".join(re.sub(r"<[^>]+>", " ", str(item.get("abstract") or "")).split()).strip()
        if len(abstract.split()) < 15:
            skipped_missing_abstract += 1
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
            "id": f"EV-{start_index + len(sources):03d}",
            "title": f"{title} ({journal})" if journal else title,
            "url": src_url,
            "excerpt": abstract[:1800],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "source_tier": "primary",
            "reliability": "peer_reviewed",
            "source_provider": "crossref_public_api",
        })
    return sources, errors, skipped_missing_abstract


def _reconstruct_openalex_abstract(inv_index: dict[str, list[int]] | None) -> str:
    """Reconstruct verbatim abstract text from OpenAlex inverted index."""
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                pos_map[pos] = str(word)
    if not pos_map:
        return ""
    return " ".join(pos_map[k] for k in sorted(pos_map.keys())).strip()


def _fetch_openalex_sources(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 80,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Query free OpenAlex scholarly works API (no API key required)."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped_missing_abstract = 0
    try:
        url = (
            "https://api.openalex.org/works?"
            + urllib.parse.urlencode({
                "search": clean_topic,
                "per-page": str(max(2, min(6, max_items * 2))),
                "select": "id,doi,title,publication_date,abstract_inverted_index,primary_location",
            })
        )
        data = _http_get_json_polite(url, timeout=timeout)
        items = data.get("results") or []
    except Exception as exc:
        return [], [f"openalex_unavailable: {exc}"], 0

    for item in items:
        if len(sources) >= max_items:
            break
        title = str(item.get("title") or "").strip()
        doi = str(item.get("doi") or "").strip()
        src_url = doi or str(item.get("id") or "").strip()
        if not title or not src_url.startswith("http"):
            continue
        abstract = _reconstruct_openalex_abstract(item.get("abstract_inverted_index"))
        if len(abstract.split()) < 18:
            skipped_missing_abstract += 1
            continue
        venue = str((((item.get("primary_location") or {}).get("source") or {}).get("display_name")) or "").strip()
        pub_date = str(item.get("publication_date") or "")[:10] or None
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": f"{title} ({venue})" if venue else title,
            "url": src_url,
            "excerpt": abstract[:1800],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "source_tier": "primary",
            "reliability": "peer_reviewed",
            "source_provider": "openalex_public_api",
        })
    return sources, errors, skipped_missing_abstract


def _fetch_europepmc_sources(
    topic: str,
    *,
    max_items: int = 2,
    timeout: int = 12,
    start_index: int = 110,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Query free Europe PMC public biomedical/scientific repository."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped = 0
    try:
        url = (
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
            + urllib.parse.urlencode({
                "query": clean_topic,
                "resultType": "core",
                "format": "json",
                "pageSize": str(max(2, min(5, max_items * 2))),
            })
        )
        data = _http_get_json_polite(url, timeout=timeout)
        items = ((data.get("resultList") or {}).get("result")) or []
    except Exception as exc:
        return [], [f"europepmc_unavailable: {exc}"], 0

    for item in items:
        if len(sources) >= max_items:
            break
        title = str(item.get("title") or "").strip().rstrip(".")
        abstract = " ".join(re.sub(r"<[^>]+>", " ", str(item.get("abstractText") or "")).split()).strip()
        if len(abstract.split()) < 18:
            skipped += 1
            continue
        doi = str(item.get("doi") or "").strip()
        pmid = str(item.get("pmid") or "").strip()
        src_url = f"https://doi.org/{doi}" if doi else (f"https://europepmc.org/article/MED/{pmid}" if pmid else "")
        if not title or not src_url:
            continue
        pub_date = str(item.get("firstPublicationDate") or item.get("pubYear") or "")[:10] or None
        journal = str(item.get("journalTitle") or "").strip()
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": f"{title} ({journal})" if journal else title,
            "url": src_url,
            "excerpt": abstract[:1800],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "source_tier": "primary",
            "reliability": "peer_reviewed",
            "source_provider": "europepmc_public_api",
        })
    return sources, errors, skipped


def _fetch_internet_archive_sources(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 140,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query Internet Archive public metadata search for primary historical/institutional records."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        url = (
            "https://archive.org/advancedsearch.php?"
            + urllib.parse.urlencode({
                "q": f'title:("{clean_topic}") AND mediatype:(texts)',
                "fl[]": ["identifier", "title", "date", "description", "creator"],
                "rows": str(max(2, min(6, max_items * 2))),
                "output": "json",
            }, doseq=True)
        )
        data = _http_get_json_polite(url, timeout=timeout)
        docs = ((data.get("response") or {}).get("docs")) or []
    except Exception as exc:
        return [], [f"internet_archive_unavailable: {exc}"]

    for doc in docs:
        if len(sources) >= max_items:
            break
        ident = str(doc.get("identifier") or "").strip()
        title = str(doc.get("title") or "").strip()
        raw_desc = doc.get("description")
        if isinstance(raw_desc, list):
            desc = " ".join(str(x) for x in raw_desc)
        else:
            desc = str(raw_desc or "")
        desc = " ".join(re.sub(r"<[^>]+>", " ", desc).split()).strip()
        if not ident or not title or len(desc.split()) < 16:
            continue
        pub_date = str(doc.get("date") or "")[:10] or None
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": title,
            "url": f"https://archive.org/details/{urllib.parse.quote(ident)}",
            "excerpt": desc[:1400],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "historical_archive",
            "source_tier": "primary",
            "reliability": "primary_archive",
            "source_provider": "internet_archive_api",
        })
    return sources, errors


def _fetch_wikimedia_archival_hints(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 180,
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
                "gsrlimit": str(max(1, min(6, max_items))),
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
        artist = " ".join(re.sub(r"<[^>]+>", " ", str((ext.get("Artist") or {}).get("value") or "")).split()).strip()
        credit = " ".join(re.sub(r"<[^>]+>", " ", str((ext.get("Credit") or {}).get("value") or "")).split()).strip()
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
            "source_tier": "primary",
            "reliability": "primary_archive",
            "license_hint": lic,
            "attribution": artist or credit or "Wikimedia Commons contributor",
            "source_provider": "wikimedia_commons_api",
        })
    return sources, errors


def _cache_file_for_topic(cache_dir: Path, topic: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_")[:48] or "topic"
    digest = hashlib.sha256(topic.strip().lower().encode("utf-8")).hexdigest()[:10]
    return Path(cache_dir) / f"{slug}_{digest}.json"


def gather_public_research(
    topic: str,
    *,
    category: str = "",
    allow_network: bool = True,
    target_duration_sec: float = 180.0,
    max_wiki_articles: int | None = None,
    include_crossref: bool = True,
    include_openalex: bool = True,
    include_europepmc: bool = True,
    include_internet_archive: bool = True,
    include_commons: bool = True,
    research_cache_dir: Path | None = None,
    timeout: int = 18,
) -> dict[str, Any]:
    """Gather verified deep public research with adaptive depth, local caching, and network-failure honesty.

    Never invents citations, URLs, dates, or statistics when offline or when a source fails.
    """
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    dur = max(30.0, float(target_duration_sec))

    # Offline mode: check verified local research cache first; never fabricate if missing
    if not allow_network:
        if research_cache_dir is not None:
            cp = _cache_file_for_topic(Path(research_cache_dir), topic)
            if cp.exists():
                try:
                    cached = json.loads(cp.read_text(encoding="utf-8"))
                    if isinstance(cached, dict) and (cached.get("sources") or cached.get("archival_media_records")):
                        out = dict(cached)
                        out["network_mode"] = "offline"
                        out["network_status"] = "offline_cached"
                        out["cache_hit"] = True
                        out["cache_path"] = str(cp)
                        return out
                except Exception:
                    pass
        return {
            "topic": topic,
            "category": category,
            "retrieval_date": today,
            "network_mode": "offline",
            "network_status": "offline_disabled",
            "cache_hit": False,
            "sources": [],
            "archival_media_records": [],
            "skipped_missing_abstract_count": 0,
            "errors": ["Network research disabled (offline mode) and no verified cached research found."],
        }

    # Adaptive retrieval budget scaled to target duration
    if dur <= 90.0:
        wiki_n, sec_n, cr_n, oa_n, ia_n, cm_n = 2, 3, 2, 1, 1, 2
    elif dur <= 360.0:
        wiki_n, sec_n, cr_n, oa_n, ia_n, cm_n = 3, 6, 2, 2, 2, 3
    elif dur <= 900.0:
        wiki_n, sec_n, cr_n, oa_n, ia_n, cm_n = 5, 10, 3, 3, 3, 4
    else:
        wiki_n, sec_n, cr_n, oa_n, ia_n, cm_n = 7, 14, 4, 4, 4, 5

    if max_wiki_articles is not None:
        wiki_n = max(1, int(max_wiki_articles))

    all_sources: list[dict[str, Any]] = []
    archival_media: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped_missing_abstract = 0

    wiki_sources, wiki_errs = _fetch_wikipedia_sources(
        topic,
        max_articles=wiki_n,
        max_sections_per_article=sec_n,
        deep_sections=True,
        timeout=timeout,
    )
    all_sources.extend(wiki_sources)
    errors.extend(wiki_errs)

    if include_crossref:
        time.sleep(0.10)
        cr_sources, cr_errs, cr_skip = _fetch_crossref_sources(
            topic, max_items=cr_n, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        all_sources.extend(cr_sources)
        errors.extend(cr_errs)
        skipped_missing_abstract += cr_skip

    if include_openalex:
        time.sleep(0.10)
        oa_sources, oa_errs, oa_skip = _fetch_openalex_sources(
            topic, max_items=oa_n, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        all_sources.extend(oa_sources)
        errors.extend(oa_errs)
        skipped_missing_abstract += oa_skip

    cat_l = (category or "").strip().lower()
    if include_europepmc and cat_l in ("biology", "medicine", "science", "health", "astronomy", "chemistry"):
        time.sleep(0.10)
        epmc_sources, epmc_errs, epmc_skip = _fetch_europepmc_sources(
            topic, max_items=2, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        all_sources.extend(epmc_sources)
        errors.extend(epmc_errs)
        skipped_missing_abstract += epmc_skip

    if include_internet_archive and dur >= 120.0:
        time.sleep(0.10)
        ia_sources, ia_errs = _fetch_internet_archive_sources(
            topic, max_items=ia_n, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        all_sources.extend(ia_sources)
        errors.extend(ia_errs)

    if include_commons:
        time.sleep(0.10)
        cm_sources, cm_errs = _fetch_wikimedia_archival_hints(
            topic, max_items=cm_n, timeout=min(12, timeout), start_index=len(all_sources) + 1
        )
        archival_media.extend(cm_sources)
        errors.extend(cm_errs)

    if all_sources:
        status = "live_verified"
    elif archival_media:
        status = "live_media_only"
    else:
        status = "network_unavailable"

    result = {
        "topic": topic,
        "category": category,
        "retrieval_date": today,
        "network_mode": "live",
        "network_status": status,
        "cache_hit": False,
        "sources": all_sources,
        "archival_media_records": archival_media,
        "skipped_missing_abstract_count": skipped_missing_abstract,
        "errors": errors,
    }

    if research_cache_dir is not None and all_sources:
        try:
            Path(research_cache_dir).mkdir(parents=True, exist_ok=True)
            cp = _cache_file_for_topic(Path(research_cache_dir), topic)
            cp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    return result


def _word_shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    if len(toks) < n:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def _shingle_jaccard(a: set[tuple[str, ...]], b: set[tuple[str, ...]]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / max(1, union)


def _source_host(url: str) -> str:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _source_authority_score(source: dict[str, Any]) -> float:
    rel = str(source.get("reliability") or "").lower()
    stype = str(source.get("source_type") or "").lower()
    host = _source_host(str(source.get("url") or ""))
    if rel == "peer_reviewed" or stype == "scientific_publication":
        base = 0.94
    elif rel == "primary_archive" or stype in ("historical_archive", "government_publication", "institutional_dataset"):
        base = 0.90
    elif rel == "high_secondary" or host.endswith("wikipedia.org"):
        base = 0.78
    else:
        base = 0.55
    if host.endswith((".gov", ".edu", ".ac.uk", "doi.org", "archive.org", "worldbank.org", "who.int", "nasa.gov")):
        base = min(0.98, base + 0.05)
    return round(base, 3)


def _source_relevance_score(topic: str, title: str, excerpt: str) -> float:
    t_toks = _significant_tokens(topic)
    if not t_toks:
        return 0.75
    h_toks = _significant_tokens(f"{title} {excerpt[:600]}")
    hits = len(t_toks & h_toks)
    return round(min(1.0, hits / max(1, len(t_toks))), 3)


def _classify_claim_text(sentence: str, *, has_verified_source: bool) -> tuple[str, float, str]:
    """Classify a single claim into established_fact | disputed_interpretation | hypothesis | unsupported."""
    if not has_verified_source:
        return "unsupported", 0.0, "unsupported"
    low = sentence.lower()
    if any(m in low for m in _DISPUTE_MARKERS):
        return "disputed_interpretation", 0.58, "moderate"
    if any(m in low for m in _HYPOTHESIS_MARKERS):
        return "hypothesis", 0.64, "moderate"
    return "established_fact", 0.86, "low"


def _extract_years(text: str) -> list[int]:
    yrs = [int(y) for y in re.findall(r"\b(1[0-9]{3}|20[0-2][0-9])\b", text)]
    return sorted(set(yrs))


def _extract_numeric_stats(text: str) -> list[str]:
    return re.findall(
        r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|percent|million|billion|trillion|km|miles|meters|tons|tonnes|watts|hz|nm|°c|kelvin|usd|\$)(?=\s|[.,;:!?)]|$)",
        text or "",
        flags=re.I,
    )


def _significant_tokens(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
        "was", "were", "are", "have", "been", "has", "had", "its", "their", "about",
        "between", "during", "after", "before", "which", "where", "while", "also",
    }
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in stop}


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
        if s_clean.lower().startswith("live wikipedia search unavailable"):
            continue
        if not s_clean.endswith((".", "!", "?")):
            s_clean += "."
        if s_clean not in out:
            out.append(s_clean)
    return out


def validate_narration_statistics(narration: str, evidence_graph: dict[str, Any]) -> list[dict[str, Any]]:
    """Flag any numeric statistics in narration that do not appear in verified evidence excerpts."""
    excerpts_blob = " ".join(
        str(c.get("evidence_excerpt") or "")
        for c in (evidence_graph.get("claims") or [])
        if c.get("claim_classification") != "unsupported"
    ).lower()
    flagged: list[dict[str, Any]] = []
    for stat in _extract_numeric_stats(narration):
        num_m = re.search(r"\d+(?:,\d{3})*(?:\.\d+)?", stat)
        num_str = num_m.group(0).replace(",", "") if num_m else stat.lower()
        if num_str not in excerpts_blob.replace(",", ""):
            flagged.append({
                "statistic": stat,
                "status": "unsupported_statistic",
                "reason": f"Statistic '{stat}' does not appear in any retrieved verified evidence excerpt.",
            })
    return flagged


def _evaluate_narrative_dimensions(
    structure: dict[str, Any],
    supported_claims: list[dict[str, Any]],
    sources_meta: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Check which required narrative factual dimensions are genuinely covered by verified claims."""
    req = list(structure.get("required_dimensions") or ())
    if not req:
        return [], []
    blob = " ".join(c.get("claim_text", "") for c in supported_claims).lower()
    satisfied: list[str] = []
    missing: list[str] = []

    has_dates = any(bool(c.get("event_dates")) for c in supported_claims)
    has_nums = bool(_extract_numeric_stats(blob)) or bool(re.search(r"\b\d{2,}\b", blob))
    has_causal = any(k in blob for k in ("because", "caused", "led to", "triggered", "resulted", "consequence", "forced", "drove", "mechanism", "process"))
    has_impact = any(k in blob for k in ("impact", "legacy", "consequence", "transform", "reshaped", "global", "aftermath", "reform", "influence", "modern", "economy"))
    has_primary_or_corrob = (
        any(s.get("source_tier") == "primary" and not s.get("is_syndicated_duplicate") for s in sources_meta)
        or any(int(c.get("independent_corroboration_count") or 0) >= 1 for c in supported_claims)
    )
    has_limits_or_debate = any(
        c.get("claim_classification") in ("disputed_interpretation", "hypothesis")
        or any(k in c.get("claim_text", "").lower() for k in ("limit", "challenge", "debate", "disputed", "uncertain", "risk", "vulnerab", "question"))
        for c in supported_claims
    )

    for dim in req:
        ok = False
        if dim in ("origins_context", "phenomenon_definition", "engineering_problem", "market_foundations", "physical_geography", "early_formation"):
            ok = len(supported_claims) >= 1
        elif dim in ("chronology_dates",):
            ok = has_dates
        elif dim in ("quantitative_measurements", "quantitative_specifications", "quantitative_indicators", "quantitative_scale"):
            ok = has_nums
        elif dim in ("key_actors_entities", "system_architecture", "collaborators_and_context", "strategic_corridors", "structural_vulnerabilities"):
            ok = len(supported_claims) >= 2
        elif dim in ("causal_turning_point", "physical_mechanism", "operational_mechanics", "transmission_mechanism", "defining_work", "political_control_history"):
            ok = has_causal or len(supported_claims) >= 3
        elif dim in ("consequences_impact", "tradeoffs_and_impact", "policy_and_aftermath", "global_stakes", "documented_legacy", "observational_or_experimental_evidence"):
            ok = has_impact or len(supported_claims) >= 4
        elif dim in ("limits_open_questions",):
            ok = has_limits_or_debate
        elif dim == "independent_or_primary_backing":
            ok = has_primary_or_corrob
        else:
            ok = len(supported_claims) >= 2

        if ok:
            satisfied.append(dim)
        else:
            missing.append(dim)
    return satisfied, missing


def build_evidence_graph(
    topic: str,
    sources: list[dict[str, Any]],
    *,
    archival_media_records: list[dict[str, Any]] | None = None,
    category: str = "",
    target_duration_sec: float | None = None,
    max_claims: int = 180,
) -> dict[str, Any]:
    """Build a strengthened `uim.evidence_graph.v1` with corroboration, syndication filtering,
    primary/secondary distinction, pub-vs-event date validation, contradiction severity, and
    honest narrative-dimension evidence coverage.
    """
    structure = select_narrative_structure(topic, category=category)
    valid_sources = [
        s for s in (sources or [])
        if isinstance(s, dict)
        and str(s.get("url") or "").strip().startswith(("http://", "https://"))
        and str(s.get("claim_status") or "").lower() not in ("unknown", "error", "unsupported")
        and str(s.get("excerpt") or "").strip()
    ]

    # 1. Source-level validation: syndication/mirror detection, primary vs secondary, authority & relevance
    enriched_sources: list[dict[str, Any]] = []
    seen_shingles: list[tuple[str, str, set[tuple[str, ...]], set[int]]] = []
    syndicated_count = 0

    for src in valid_sources:
        src_id = str(src.get("id") or f"EV-{len(enriched_sources) + 1:03d}")
        src_title = str(src.get("title") or topic).strip()
        src_url = str(src.get("url") or "").strip()
        src_type = str(src.get("source_type") or "encyclopedia_reference")
        src_tier = str(src.get("source_tier") or ("primary" if src_type in _PRIMARY_SOURCE_TYPES else "secondary"))
        reliability = str(src.get("reliability") or "high_secondary")
        pub_date = src.get("publication_date") or None
        excerpt = str(src.get("excerpt") or "").strip()
        host = _source_host(src_url)
        shingles = _word_shingles(excerpt, n=5)

        src_years = set(_extract_years(excerpt))
        is_syndicated = False
        syndicated_from = None
        for prev_id, prev_host, prev_shingles, prev_years in seen_shingles:
            sim = _shingle_jaccard(shingles, prev_shingles)
            # Never treat sources with conflicting years as syndicated copies!
            years_conflict = bool(src_years and prev_years and src_years != prev_years)
            if sim >= 0.55 and not years_conflict:
                is_syndicated = True
                syndicated_from = prev_id
                syndicated_count += 1
                break

        if not is_syndicated and shingles:
            seen_shingles.append((src_id, host, shingles, src_years))

        enriched_sources.append({
            "id": src_id,
            "title": src_title,
            "section_title": src.get("section_title"),
            "url": src_url,
            "host": host,
            "source_type": src_type,
            "source_tier": src_tier,
            "reliability": reliability,
            "publication_date": pub_date,
            "source_provider": str(src.get("source_provider") or "wikipedia_rest_api"),
            "authority_score": _source_authority_score(src),
            "relevance_score": _source_relevance_score(topic, src_title, excerpt),
            "is_syndicated_duplicate": is_syndicated,
            "syndicated_from": syndicated_from,
            "excerpt": excerpt,
        })

    # 2. Extract atomic claims with pub-date vs event-date distinction
    claims: list[dict[str, Any]] = []
    seen_norm: set[str] = set()
    per_src_cap = 10 if (target_duration_sec or 180.0) >= 420.0 else 6

    for src in enriched_sources:
        if src["is_syndicated_duplicate"]:
            # Never double-count syndicated copies as new independent claims
            continue
        sents = _split_clean_sentences(src["excerpt"])
        pub_date = src["publication_date"]
        pub_year = int(pub_date[:4]) if isinstance(pub_date, str) and re.match(r"^\d{4}", pub_date) else None

        for sent in sents[:per_src_cap]:
            norm = " ".join(sent.lower().split())
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            classification, confidence, uncertainty = _classify_claim_text(sent, has_verified_source=True)
            if src["reliability"] == "peer_reviewed" and classification == "established_fact":
                confidence = 0.93
            elif src["source_tier"] == "primary" and classification == "established_fact":
                confidence = 0.91

            event_dates = _extract_years(sent)
            pub_date_warning = None
            if pub_year is not None and event_dates:
                if max(event_dates) > pub_year + 1:
                    pub_date_warning = (
                        f"Misleading publication date: source publication_date ({pub_date}) predates "
                        f"event year ({max(event_dates)}) referenced in claim."
                    )
                    confidence = min(confidence, 0.55)
                    uncertainty = "high"
                elif pub_year - min(event_dates) >= 50 and src["source_tier"] == "secondary":
                    pub_date_warning = (
                        f"Secondary publication date ({pub_date}) reflects source revision/publication, "
                        f"not historical event date ({min(event_dates)})."
                    )

            claims.append({
                "claim_id": f"CLM-{len(claims) + 1:03d}",
                "claim_text": sent,
                "source_id": src["id"],
                "source_title": src["title"],
                "section_title": src.get("section_title"),
                "source_url": src["url"],
                "source_host": src["host"],
                "source_type": src["source_type"],
                "source_tier": src["source_tier"],
                "reliability": src["reliability"],
                "authority_score": src["authority_score"],
                "relevance_score": src["relevance_score"],
                "publication_date": pub_date,
                "event_dates": [str(y) for y in event_dates],
                "publication_date_warning": pub_date_warning,
                "evidence_excerpt": sent,
                "confidence": confidence,
                "uncertainty": uncertainty,
                "claim_classification": classification,
                "independent_corroboration_count": 0,
                "corroborating_sources": [],
                "evidence_sufficiency": "moderate" if src["source_tier"] == "secondary" else "strong",
                "conflicting_evidence": [],
            })
            if len(claims) >= max_claims:
                break
        if len(claims) >= max_claims:
            break

    # 3. Cross-source corroboration AND contradiction severity analysis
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

            y1 = [int(y) for y in c1["event_dates"]]
            y2 = [int(y) for y in c2["event_dates"]]
            date_diff = min((abs(a - b) for a in y1 for b in y2), default=0) if (y1 and y2 and set(y1) != set(y2)) else 0
            date_conflict = bool(y1 and y2 and set(y1) != set(y2) and date_diff >= 1)
            polarity_conflict = (
                any(k in c2["claim_text"].lower() for k in ("however", "contrary", "disputed", "refuted", "never"))
                and len(overlap) >= 4
            )

            if date_conflict or polarity_conflict:
                ctype = "date_discrepancy" if date_conflict else "interpretive_conflict"
                severity = "high" if (date_diff >= 30 or polarity_conflict) else ("medium" if date_diff >= 3 else "low")
                summary = (
                    f"Sources cite differing event years ({y1} vs {y2}, gap={date_diff}y) on {sorted(overlap)[:4]}."
                    if date_conflict
                    else f"Sources present competing interpretations on {sorted(overlap)[:4]}."
                )
                c1["conflicting_evidence"].append({
                    "conflict_type": ctype,
                    "severity": severity,
                    "unresolved": True,
                    "conflicting_claim_id": c2["claim_id"],
                    "other_source_title": c2["source_title"],
                    "other_source_url": c2["source_url"],
                    "summary": summary,
                })
                c2["conflicting_evidence"].append({
                    "conflict_type": ctype,
                    "severity": severity,
                    "unresolved": True,
                    "conflicting_claim_id": c1["claim_id"],
                    "other_source_title": c1["source_title"],
                    "other_source_url": c1["source_url"],
                    "summary": summary,
                })
                for cx in (c1, c2):
                    if cx["claim_classification"] == "established_fact":
                        cx["claim_classification"] = "disputed_interpretation"
                    cx["uncertainty"] = "high" if severity == "high" else "moderate"
                    cx["confidence"] = min(cx["confidence"], 0.55 if severity == "high" else 0.62)
            else:
                # Independent corroboration ONLY across genuinely distinct hosts/providers!
                if c1["source_host"] and c2["source_host"] and c1["source_host"] != c2["source_host"]:
                    if c2["source_url"] not in c1["corroborating_sources"]:
                        c1["corroborating_sources"].append(c2["source_url"])
                        c1["independent_corroboration_count"] += 1
                        c1["evidence_sufficiency"] = "strong"
                        c1["confidence"] = min(0.96, round(c1["confidence"] + 0.05, 3))
                    if c1["source_url"] not in c2["corroborating_sources"]:
                        c2["corroborating_sources"].append(c1["source_url"])
                        c2["independent_corroboration_count"] += 1
                        c2["evidence_sufficiency"] = "strong"
                        c2["confidence"] = min(0.96, round(c2["confidence"] + 0.05, 3))

    if not claims:
        claims.append({
            "claim_id": "CLM-001",
            "claim_text": f"No verified external source records were retrieved for '{topic}'; factual claims remain unsupported pending live research.",
            "source_id": "EV-000",
            "source_title": "",
            "section_title": None,
            "source_url": "",
            "source_host": "",
            "source_type": "none",
            "source_tier": "unverified",
            "reliability": "unverified",
            "authority_score": 0.0,
            "relevance_score": 0.0,
            "publication_date": None,
            "event_dates": [],
            "publication_date_warning": None,
            "evidence_excerpt": "",
            "confidence": 0.0,
            "uncertainty": "unsupported",
            "claim_classification": "unsupported",
            "independent_corroboration_count": 0,
            "corroborating_sources": [],
            "evidence_sufficiency": "insufficient",
            "conflicting_evidence": [],
        })

    supported = [c for c in claims if c["claim_classification"] != "unsupported"]
    unsupported = [c for c in claims if c["claim_classification"] == "unsupported"]
    established = [c for c in claims if c["claim_classification"] == "established_fact"]
    disputed = [c for c in claims if c["claim_classification"] == "disputed_interpretation"]
    hypotheses = [c for c in claims if c["claim_classification"] == "hypothesis"]
    conflicts_total = sum(len(c["conflicting_evidence"]) for c in claims) // 2
    high_sev_conflicts = sum(
        1 for c in claims for cf in c["conflicting_evidence"] if cf.get("severity") == "high"
    ) // 2
    pub_warnings = sum(1 for c in claims if c.get("publication_date_warning"))

    # 4. Honest narrative-dimension + duration-sufficiency evidence_coverage_ratio
    non_dup_sources = [s for s in enriched_sources if not s["is_syndicated_duplicate"]]
    primary_sources = [s for s in non_dup_sources if s["source_tier"] == "primary"]
    source_attribution_ratio = round(len(supported) / max(1, len(claims)), 3)
    corroborated_claims = [c for c in supported if c["independent_corroboration_count"] >= 1 or c["source_tier"] == "primary"]
    corroboration_ratio = round(len(corroborated_claims) / max(1, len(supported)), 3) if supported else 0.0

    satisfied_dims, missing_dims = _evaluate_narrative_dimensions(structure, supported, non_dup_sources)
    total_dims = max(1, len(satisfied_dims) + len(missing_dims))
    narrative_dim_coverage = round(len(satisfied_dims) / total_dims, 3)

    usable_verified_words = sum(len(c["claim_text"].split()) for c in supported)
    if target_duration_sec is not None and target_duration_sec > 0:
        required_words = max(40, int(round((float(target_duration_sec) / 60.0) * MEASURED_DEFAULT_WPM)))
        duration_sufficiency = round(min(1.0, usable_verified_words / float(required_words)), 3)
    else:
        duration_sufficiency = round(min(1.0, len(supported) / 6.0), 3) if supported else 0.0

    # Composite honest coverage: NEVER 1.0 just because every extracted claim had a URL!
    if not supported:
        honest_coverage = 0.0
    else:
        honest_coverage = round(
            min(
                source_attribution_ratio,
                0.50 * narrative_dim_coverage + 0.35 * duration_sufficiency + 0.15 * corroboration_ratio,
            ),
            3,
        )

    return {
        "schema": EVIDENCE_GRAPH_SCHEMA,
        "topic": topic,
        "narrative_structure": structure["structure_name"],
        "sources_count": len(non_dup_sources),
        "raw_sources_count": len(enriched_sources),
        "syndicated_duplicates_filtered": syndicated_count,
        "primary_sources_count": len(primary_sources),
        "secondary_sources_count": len(non_dup_sources) - len(primary_sources),
        "archival_media_count": len(archival_media_records or []),
        "sources": [
            {
                "id": s["id"],
                "title": s["title"],
                "section_title": s.get("section_title"),
                "url": s["url"],
                "host": s["host"],
                "source_type": s["source_type"],
                "source_tier": s["source_tier"],
                "reliability": s["reliability"],
                "authority_score": s["authority_score"],
                "relevance_score": s["relevance_score"],
                "publication_date": s["publication_date"],
                "source_provider": s["source_provider"],
                "is_syndicated_duplicate": s["is_syndicated_duplicate"],
                "syndicated_from": s["syndicated_from"],
            }
            for s in enriched_sources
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
            "high_severity_conflicts": high_sev_conflicts,
            "publication_date_warnings": pub_warnings,
            "corroborated_or_primary_claims": len(corroborated_claims),
            "usable_verified_words": usable_verified_words,
            "evidence_coverage_ratio": honest_coverage,
            "coverage_methodology": {
                "formula": "min(source_attribution, 0.50*narrative_dimensions + 0.35*duration_sufficiency + 0.15*corroboration_or_primary)",
                "source_attribution_ratio": source_attribution_ratio,
                "narrative_dimension_coverage": narrative_dim_coverage,
                "duration_evidence_sufficiency": duration_sufficiency,
                "corroborated_or_primary_ratio": corroboration_ratio,
                "satisfied_dimensions": satisfied_dims,
                "missing_dimensions": missing_dims,
            },
        },
    }


def _is_near_duplicate(sentence: str, used_shingles: list[set[tuple[str, ...]]], threshold: float = 0.65) -> bool:
    sh = _word_shingles(sentence, n=5)
    if not sh:
        return False
    for prev in used_shingles:
        if _shingle_jaccard(sh, prev) >= threshold:
            return True
    return False


def build_researched_documentary_script(
    *,
    topic: str,
    chapter_specs: list[dict[str, Any]],
    evidence_graph: dict[str, Any],
    category: str = "",
    network_status: str = "live_verified",
) -> dict[str, Any]:
    """Generate a coherent, non-repetitive, duration-honest documentary script (30s to 60m).

    - Allocates unique, deduplicated verified claims across chapters (zero recycled facts/intros).
    - Never pads runtime with filler or invented claims; if evidence cannot fill the requested
      duration, emits only supported material plus an explicit duration shortfall diagnosis.
    """
    structure = select_narrative_structure(topic, category=category)
    acts = structure["acts"]
    all_claims = list(evidence_graph.get("claims") or [])
    supported_claims = [c for c in all_claims if c.get("claim_classification") != "unsupported"]
    unsupported_claims = [c for c in all_claims if c.get("claim_classification") == "unsupported"]

    n_ch = max(1, len(chapter_specs))
    target_total_words = sum(int(ch.get("target_words") or 60) for ch in chapter_specs)
    target_total_sec = sum(float(ch.get("target_duration_sec") or 30.0) for ch in chapter_specs)

    # Global deduplication across all claims before chapter allocation
    unique_claims: list[dict[str, Any]] = []
    global_shingles: list[set[tuple[str, ...]]] = []
    for clm in supported_claims:
        txt = str(clm.get("claim_text") or "").strip()
        if not txt or _is_near_duplicate(txt, global_shingles, threshold=0.65):
            continue
        global_shingles.append(_word_shingles(txt, n=5))
        unique_claims.append(clm)

    # Sequential word-budgeted allocation (never recycles claims across chapters!)
    chapters_out: list[dict[str, Any]] = []
    claim_cursor = 0
    used_claim_ids: set[str] = set()
    used_openings: set[str] = set()
    used_conflict_notes: set[str] = set()
    total_words = 0
    supported_chapters = 0
    insufficient_chapters = 0

    for idx, ch in enumerate(chapter_specs):
        act_key, act_title, _act_goal = acts[idx % len(acts)]
        target_w = int(ch.get("target_words") or 60)
        max_w = int(round(target_w * 1.12))

        narration_parts: list[str] = []
        ch_claim_ids: list[str] = []
        ch_ev_ids: list[str] = []
        ch_source_urls: list[str] = []
        ch_section_titles: list[str] = []
        ch_unsupported = 0

        # Allocate claims sequentially up to this chapter's word budget
        allocated: list[dict[str, Any]] = []
        alloc_words = 0
        # Reserve at least 1 claim for remaining chapters if enough claims remain
        remaining_chapters = n_ch - idx - 1
        while claim_cursor < len(unique_claims):
            remaining_claims = len(unique_claims) - claim_cursor
            if allocated and remaining_claims <= remaining_chapters:
                break
            cand = unique_claims[claim_cursor]
            cw = len(str(cand.get("claim_text") or "").split())
            if allocated and alloc_words + cw > max_w:
                break
            allocated.append(cand)
            alloc_words += cw
            claim_cursor += 1

        if allocated:
            supported_chapters += 1
            for clm in allocated:
                sec_t = str(clm.get("section_title") or "").strip()
                if sec_t and sec_t != "Overview" and sec_t not in ch_section_titles:
                    ch_section_titles.append(sec_t)

            # Ground chapter title in actual section theme or domain act (unique per chapter)
            if idx == 0:
                title = f"{topic}: {act_title}"
            elif ch_section_titles:
                title = f"{act_title} — {ch_section_titles[0]}"
            else:
                title = act_title

            # Unique, non-recycled transition sentence (strictly <= 12 words, never boilerplate)
            if idx == 0:
                lead = f"Verified records anchor how {topic} first took shape."
            elif idx == n_ch - 1:
                lead = f"The documented record also clarifies the lasting consequences of {topic}."
            elif ch_section_titles:
                lead = f"Turning to {ch_section_titles[0].lower()}, further evidence deepens the picture."
            else:
                lead = f"Next, {act_title.lower()} reveals another documented dimension."

            if lead not in used_openings:
                narration_parts.append(lead)
                used_openings.add(lead)

            for clm in allocated:
                sent = str(clm.get("claim_text") or "").strip()
                cls = str(clm.get("claim_classification") or "established_fact")
                first_word = sent.split()[0] if sent.split() else ""
                lower_ok = first_word in {"The", "A", "An", "Some", "In", "By", "During", "After", "Before", "It", "They", "This", "These", "Many", "Most"}
                body_sent = (sent[0].lower() + sent[1:]) if (lower_ok and len(sent) > 2) else sent
                if cls == "disputed_interpretation" and not any(m in sent.lower() for m in _DISPUTE_MARKERS):
                    sent = f"Sources differ on this point: {body_sent}"
                elif cls == "hypothesis" and not any(m in sent.lower() for m in _HYPOTHESIS_MARKERS):
                    sent = f"Researchers hypothesize that {body_sent}"

                narration_parts.append(sent)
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

            conflict_notes = [
                cf["summary"]
                for clm in allocated
                for cf in (clm.get("conflicting_evidence") or [])
                if cf.get("summary")
            ]
            fresh_conflicts = [cn for cn in conflict_notes if cn not in used_conflict_notes]
            if fresh_conflicts:
                used_conflict_notes.add(fresh_conflicts[0])
                narration_parts.append(f"Retrieved sources diverge here: {fresh_conflicts[0]}")
            ch_status = "supported"
        else:
            # Honest insufficient-evidence chapter — NEVER invent facts or pad!
            insufficient_chapters += 1
            ch_unsupported = 1
            title = f"{act_title} (Insufficient Evidence)"
            if network_status in ("offline_disabled", "network_unavailable"):
                narration_parts.append(
                    f"Offline limitation: no verified external records were retrieved for the {act_title.lower()} chapter of {topic}. "
                    f"No facts, dates, or statistics are invented to fill this runtime."
                )
            else:
                narration_parts.append(
                    f"Research depth limit: retrieved public sources did not yield additional unique verified claims for {act_title.lower()} on {topic}, "
                    f"so this segment is intentionally left unpadded."
                )
            if unsupported_claims:
                ch_claim_ids.append(str(unsupported_claims[0].get("claim_id") or "CLM-001"))
            ch_status = "insufficient_evidence"

        narration = " ".join(narration_parts).strip()
        wc = len(narration.split())
        total_words += wc
        est_sec = round((wc / MEASURED_DEFAULT_WPM) * 60.0, 2)

        chapters_out.append({
            "chapter_id": ch["chapter_id"],
            "title": title,
            "act_key": act_key,
            "mood": ch["mood"],
            "status": ch_status,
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

    # Repetition audit across all emitted sentences
    all_emitted_sents: list[str] = []
    for c in chapters_out:
        all_emitted_sents.extend(_split_clean_sentences(c["narration"]))
    dup_sents = len(all_emitted_sents) - len({s.lower() for s in all_emitted_sents})

    # Supported-only word count & duration (do NOT count "insufficient evidence" notices as documentary runtime!)
    supported_words = sum(c["word_count"] for c in chapters_out if c["status"] == "supported")
    supported_est_sec = round((supported_words / MEASURED_DEFAULT_WPM) * 60.0, 2)
    est_total_sec = round((total_words / MEASURED_DEFAULT_WPM) * 60.0, 2)
    duration_shortfall_sec = round(max(0.0, target_total_sec - supported_est_sec), 2)
    duration_supported = bool(supported_chapters > 0 and supported_est_sec >= target_total_sec * 0.80)

    if duration_supported:
        duration_status = "supported"
        shortfall_reason = ""
    elif network_status in ("offline_disabled", "network_unavailable") and supported_chapters == 0:
        duration_status = "offline_insufficient"
        shortfall_reason = (
            f"Offline mode without cached research cannot support a {target_total_sec:.0f}s documentary "
            f"(0s verified narration available)."
        )
    elif network_status == "offline_cached":
        duration_status = "offline_cache_insufficient"
        shortfall_reason = (
            f"Cached offline research supports ~{supported_est_sec:.1f}s ({supported_words} words), "
            f"falling {duration_shortfall_sec:.1f}s short of the {target_total_sec:.0f}s target."
        )
    else:
        duration_status = "live_source_depth_insufficient"
        shortfall_reason = (
            f"Retrieved public sources yield {supported_words} unique verified words (~{supported_est_sec:.1f}s at 132 WPM), "
            f"short of the {target_total_sec:.0f}s target by {duration_shortfall_sec:.1f}s. "
            f"Additional primary/archival sources are required rather than padding."
        )

    graph_summary = evidence_graph.get("summary") or {}
    chapter_word_distribution = [
        {
            "chapter_id": c["chapter_id"],
            "title": c["title"],
            "status": c["status"],
            "target_words": c["target_words"],
            "word_count": c["word_count"],
            "estimated_duration_sec": c["estimated_duration_sec"],
            "supported_claims_count": len(c["claim_ids"]) if c["status"] == "supported" else 0,
        }
        for c in chapters_out
    ]

    return {
        "topic": topic,
        "category": category,
        "narrative_structure": structure["structure_name"],
        "chapters": chapters_out,
        "metrics": {
            "word_count": total_words,
            "supported_word_count": supported_words,
            "target_words": target_total_words,
            "estimated_duration_sec": est_total_sec,
            "supported_estimated_duration_sec": supported_est_sec,
            "target_duration_sec": round(target_total_sec, 2),
            "duration_shortfall_sec": duration_shortfall_sec,
            "duration_supported": duration_supported,
            "duration_status": duration_status,
            "duration_shortfall_reason": shortfall_reason,
            "duration_ratio": round(supported_est_sec / max(1.0, target_total_sec), 3),
            "evidence_coverage_ratio": graph_summary.get("evidence_coverage_ratio", 0.0),
            "chapter_evidence_coverage_ratio": round(supported_chapters / max(1, len(chapters_out)), 3),
            "graph_evidence_coverage_ratio": graph_summary.get("evidence_coverage_ratio", 0.0),
            "supported_claims_used": len(used_claim_ids),
            "unsupported_claims_count": graph_summary.get("unsupported_claims", 0),
            "insufficient_chapters_count": insufficient_chapters,
            "conflict_count": graph_summary.get("conflict_count", 0),
            "duplicate_sentences": dup_sents,
            "chapter_word_distribution": chapter_word_distribution,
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
        str(c.get("source_type") or "") in ("scientific_publication", "institutional_record", "institutional_dataset")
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
