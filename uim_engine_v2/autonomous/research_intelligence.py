"""Prompt 3/12 + 4/12 + 5/12 Autonomous Full-Text Research, Evidence Validation & Documentary Writing.

Single unified research and documentary script engine (extended in place):
  1. Persistent per-host rate limiting, HTTP response caching, exponential retry backoff
     (fixing Wikipedia burst HTTP 429), and resumable retrieval.
  2. Full-text public research ingestion (100% free, zero API keys, zero billing):
     - Wikipedia full plain-text section parsing (`#Section` anchors, boilerplate filtered)
     - Europe PMC Open Access JATS full-text XML (`<sec>`/`<p>` parsing)
     - Wikisource public-domain documents
     - Internet Archive publicly accessible full texts (`access-restricted-item:false`)
     - OpenAlex scholarly metadata + OA links & reconstructed abstracts
     - Crossref scholarly metadata (skipping missing abstracts honestly)
     - Wikimedia Commons archival media provenance & licensing metadata
  3. Strengthened Evidence Graph (`uim.evidence_graph.v1` with full v2 validation):
     - Syndication/mirror deduplication, independent cross-host corroboration
     - Primary vs. secondary distinction, authority & relevance scoring
     - Publication-date vs. event-date distinction & anachronism warnings
     - Contradiction severity (`high`/`medium`/`low`), unsupported-statistic detection
     - Honest narrative-dimension + duration-sufficiency `evidence_coverage_ratio`
  4. Professional documentary writing (30s to 60m) with zero formulaic AI transitions,
     IPA/editorial-metadata stripping, supported-duration chapter allocation (no thin
     18-word placeholder tail chapters), and automated 9-dimension quality evaluation.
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
import xml.etree.ElementTree as ET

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
    "acknowledgments",
    "acknowledgements",
    "funding",
    "conflicts of interest",
    "competing interests",
    "author contributions",
    "supplementary material",
    "supporting information",
    "data availability",
})

_PRIMARY_SOURCE_TYPES = frozenset({
    "historical_archive",
    "archival_media",
    "government_publication",
    "scientific_publication",
    "scientific_fulltext",
    "institutional_dataset",
    "primary_record",
})

_FORMULAIC_PHRASES: tuple[str, ...] = (
    "verified records anchor",
    "turning to ",
    "the documented record also clarifies",
    "in this chapter, we examine",
    "in this chapter we examine",
    "understanding this development helps explain",
    "reveals another documented dimension",
    "further evidence deepens the picture",
    "in conclusion, we can see",
    "it is worth noting that",
)

_SENSATIONAL_PHRASES: tuple[str, ...] = (
    "changed history forever",
    "shocked the entire world",
    "greatest mystery of all time",
    "mind-blowing",
    "jaw-dropping",
    "unimaginable terror",
    "nobody could have ever predicted",
    "secrets they don't want you to know",
)

_HOST_MIN_INTERVALS_SEC: dict[str, float] = {
    "en.wikipedia.org": 0.65,
    "en.wikisource.org": 0.65,
    "commons.wikimedia.org": 0.65,
    "api.crossref.org": 0.30,
    "api.openalex.org": 0.30,
    "www.ebi.ac.uk": 0.35,
    "archive.org": 0.40,
    "export.arxiv.org": 0.50,
}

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


class PerHostRateLimiter:
    """Persistent per-host rate limiter preventing burst HTTP 429 across long-form runs."""

    def __init__(self, state_path: Path | None = None, default_interval_sec: float = 0.35) -> None:
        self.state_path = Path(state_path) if state_path else None
        self.default_interval_sec = float(default_interval_sec)
        self._last_hit: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if self.state_path and self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._last_hit = {str(k): float(v) for k, v in data.items()}
            except Exception:
                pass

    def _save(self) -> None:
        if self.state_path:
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                self.state_path.write_text(json.dumps(self._last_hit), encoding="utf-8")
            except Exception:
                pass

    def wait_for_host(self, url: str) -> float:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        min_gap = _HOST_MIN_INTERVALS_SEC.get(host, self.default_interval_sec)
        now = time.time()
        prev = self._last_hit.get(host, 0.0)
        sleep_for = max(0.0, (prev + min_gap) - now)
        if sleep_for > 0.0:
            time.sleep(min(sleep_for, 3.0))
        self._last_hit[host] = time.time()
        self._save()
        return sleep_for


_GLOBAL_RATE_LIMITER = PerHostRateLimiter()


def _http_get_bytes_polite(
    url: str,
    *,
    accept: str = "application/json",
    timeout: int = 18,
    max_bytes: int = 6 * 1024 * 1024,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> bytes:
    """Fetch bytes with persistent per-host rate limiting, disk caching, and 429/503 exponential backoff."""
    cache_path: Path | None = None
    if http_cache_dir is not None:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        cache_path = Path(http_cache_dir) / f"{key}.cache"
        if cache_path.exists():
            try:
                return cache_path.read_bytes()
            except Exception:
                pass

    limiter = rate_limiter or _GLOBAL_RATE_LIMITER
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    last_exc: Exception | None = None
    for attempt in range(3):
        limiter.wait_for_host(url)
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
                raw = b"".join(chunks)
                if cache_path is not None and raw:
                    try:
                        cache_path.parent.mkdir(parents=True, exist_ok=True)
                        cache_path.write_bytes(raw)
                    except Exception:
                        pass
                return raw
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 503) and attempt < 2:
                retry_hdr = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = float(retry_hdr) if retry_hdr else (1.4 * (2 ** attempt))
                except ValueError:
                    delay = 1.4 * (2 ** attempt)
                time.sleep(min(4.0, max(0.8, delay)))
                continue
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < 1:
                time.sleep(0.5)
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("http_get_bytes_polite_exhausted")


def _http_get_json_polite(
    url: str,
    *,
    timeout: int = 18,
    max_bytes: int = 6 * 1024 * 1024,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> dict[str, Any]:
    raw = _http_get_bytes_polite(
        url,
        accept="application/json",
        timeout=timeout,
        max_bytes=max_bytes,
        rate_limiter=rate_limiter,
        http_cache_dir=http_cache_dir,
    )
    return json.loads(raw.decode("utf-8"))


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


def _split_wikipedia_sections(full_text: str, *, max_sections: int = 12, max_chars_per_sec: int = 3400) -> list[tuple[str, str]]:
    """Split Wikipedia/Wikisource plain-text extract into clean (section_title, section_body) tuples."""
    if not full_text:
        return []
    parts = re.split(r"\n(={2,3})\s*([^=\n]+?)\s*\1\n", full_text)
    sections: list[tuple[str, str]] = []
    lead = " ".join(re.sub(r"={2,6}\s*[^=\n]+?\s*={2,6}", " ", parts[0]).split()).strip()
    if len(lead.split()) >= 25:
        sections.append(("Overview", lead[:max_chars_per_sec]))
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
        sections.append((sec_title, sec_body[:max_chars_per_sec]))
        if len(sections) >= max_sections:
            break
    return sections


def _fetch_wikipedia_sources(
    topic: str,
    *,
    max_articles: int = 4,
    max_sections_per_article: int = 8,
    deep_sections: bool = True,
    timeout: int = 18,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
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
                "srlimit": str(max(1, min(10, max_articles))),
                "srsearch": clean_topic,
            })
        )
        data = _http_get_json_polite(
            search_url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
        hits = (data.get("query") or {}).get("search") or []
    except Exception as exc:
        return [], [f"wikipedia_search_unavailable: {exc}"]

    ev_counter = 1
    for hit in hits[:max_articles]:
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        excerpt = re.sub(r"<[^>]+>", "", str(hit.get("snippet", ""))).strip()
        page_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        pub_date = str(hit.get("timestamp") or "")[:10] or None

        added_sections = False
        if deep_sections and max_sections_per_article > 1:
            try:
                ext_url = (
                    "https://en.wikipedia.org/w/api.php?"
                    + urllib.parse.urlencode({
                        "action": "query",
                        "format": "json",
                        "prop": "extracts|revisions",
                        "explaintext": "1",
                        "rvprop": "timestamp",
                        "titles": title,
                    })
                )
                ext_data = _http_get_json_polite(
                    ext_url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
                )
                pages = (ext_data.get("query") or {}).get("pages") or {}
                for p_obj in pages.values():
                    revs = p_obj.get("revisions") or []
                    if revs and revs[0].get("timestamp"):
                        pub_date = str(revs[0]["timestamp"])[:10]
                    raw_full = str(p_obj.get("extract") or "").strip()[:80000]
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
                "source_provider": "wikipedia_search_api",
            })
            ev_counter += 1

    return sources, errors


def _fetch_wikisource_sources(
    topic: str,
    *,
    max_docs: int = 2,
    timeout: int = 14,
    start_index: int = 220,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Retrieve public-domain primary texts from English Wikisource."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        search_url = (
            "https://en.wikisource.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "format": "json",
                "list": "search",
                "srlimit": str(max(2, min(8, max_docs * 2))),
                "srsearch": clean_topic,
            })
        )
        data = _http_get_json_polite(
            search_url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
        hits = (data.get("query") or {}).get("search") or []
    except Exception as exc:
        return [], [f"wikisource_unavailable: {exc}"]

    for hit in hits[:max_docs]:
        title = str(hit.get("title") or "").strip()
        if not title or title.lower().startswith(("author:", "portal:", "index:")):
            continue
        pub_date = str(hit.get("timestamp") or "")[:10] or None
        page_url = f"https://en.wikisource.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
        try:
            ext_url = (
                "https://en.wikisource.org/w/api.php?"
                + urllib.parse.urlencode({
                    "action": "query",
                    "format": "json",
                    "prop": "extracts",
                    "explaintext": "1",
                    "exchars": "6000",
                    "titles": title,
                })
            )
            ext_data = _http_get_json_polite(
                ext_url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
            )
            pages = (ext_data.get("query") or {}).get("pages") or {}
            for p_obj in pages.values():
                body = " ".join(str(p_obj.get("extract") or "").split()).strip()
                if len(body.split()) < 35:
                    continue
                if _source_relevance_score(clean_topic, title, body[:1200]) < 0.25 and len(_significant_tokens(clean_topic)) >= 2:
                    continue
                sources.append({
                    "id": f"EV-{start_index + len(sources):03d}",
                    "title": f"{title} (Wikisource)",
                    "section_title": "Primary Text",
                    "url": page_url,
                    "excerpt": body[:4800],
                    "retrieval_date": today,
                    "publication_date": pub_date,
                    "claim_status": "fact",
                    "source_type": "historical_archive",
                    "source_tier": "primary",
                    "reliability": "primary_archive",
                    "source_provider": "wikisource_public_domain",
                })
        except Exception as exc:
            errors.append(f"wikisource_extract_partial({title}): {exc}")
    return sources, errors


def _parse_jats_fulltext_sections(xml_bytes: bytes, *, max_sections: int = 5) -> list[tuple[str, str]]:
    """Parse Europe PMC Open Access JATS XML into clean (section_title, section_text) tuples."""
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return []
    sections: list[tuple[str, str]] = []
    for sec in root.findall(".//body//sec"):
        title_el = sec.find("title")
        sec_title = " ".join("".join(title_el.itertext()).split()).strip() if title_el is not None else "Section"
        if sec_title.lower() in _IGNORED_WIKI_SECTIONS:
            continue
        paras = []
        for p_el in sec.findall("p"):
            txt = " ".join("".join(p_el.itertext()).split()).strip()
            if len(txt.split()) >= 12:
                paras.append(txt)
        body = " ".join(paras).strip()
        if len(body.split()) < 20:
            continue
        sections.append((sec_title, body[:2800]))
        if len(sections) >= max_sections:
            break
    return sections


def _fetch_europepmc_sources(
    topic: str,
    *,
    max_items: int = 3,
    fetch_fulltext_xml: bool = True,
    timeout: int = 14,
    start_index: int = 110,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Query free Europe PMC public repository + Open Access JATS full-text XML."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    skipped = 0
    try:
        query = f"({clean_topic}) AND OPEN_ACCESS:Y" if fetch_fulltext_xml else clean_topic
        url = (
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
            + urllib.parse.urlencode({
                "query": query,
                "resultType": "core",
                "format": "json",
                "pageSize": str(max(4, min(14, max_items * 2))),
            })
        )
        data = _http_get_json_polite(
            url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
        items = ((data.get("resultList") or {}).get("result")) or []
    except Exception as exc:
        return [], [f"europepmc_unavailable: {exc}"], 0

    ft_fetched = 0
    for item in items:
        if len(sources) >= max_items * 3:
            break
        title = str(item.get("title") or "").strip().rstrip(".")
        abstract = " ".join(re.sub(r"<[^>]+>", " ", str(item.get("abstractText") or "")).split()).strip()
        doi = str(item.get("doi") or "").strip()
        pmcid = str(item.get("pmcid") or "").strip()
        pmid = str(item.get("pmid") or "").strip()
        src_url = (
            f"https://europepmc.org/article/PMC/{pmcid}"
            if pmcid
            else (f"https://doi.org/{doi}" if doi else (f"https://europepmc.org/article/MED/{pmid}" if pmid else ""))
        )
        if not title or not src_url:
            continue
        pub_date = str(item.get("firstPublicationDate") or item.get("pubYear") or "")[:10] or None
        journal = str(item.get("journalTitle") or "").strip()

        got_fulltext = False
        if _source_relevance_score(clean_topic, title, abstract or title) < 0.30 and len(_significant_tokens(clean_topic)) >= 2:
            continue
        if fetch_fulltext_xml and pmcid and ft_fetched < 3:
            try:
                xml_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{urllib.parse.quote(pmcid)}/fullTextXML"
                xml_bytes = _http_get_bytes_polite(
                    xml_url,
                    accept="application/xml",
                    timeout=timeout,
                    max_bytes=5 * 1024 * 1024,
                    rate_limiter=rate_limiter,
                    http_cache_dir=http_cache_dir,
                )
                sec_list = _parse_jats_fulltext_sections(xml_bytes, max_sections=4)
                for sec_name, sec_body in sec_list:
                    sources.append({
                        "id": f"EV-{start_index + len(sources):03d}",
                        "title": f"{title} — {sec_name}" + (f" ({journal})" if journal else ""),
                        "section_title": sec_name,
                        "url": src_url,
                        "excerpt": sec_body,
                        "retrieval_date": today,
                        "publication_date": pub_date,
                        "claim_status": "fact",
                        "source_type": "scientific_fulltext",
                        "source_tier": "primary",
                        "reliability": "peer_reviewed",
                        "source_provider": "europepmc_oa_fulltext_xml",
                    })
                    got_fulltext = True
                if got_fulltext:
                    ft_fetched += 1
            except Exception as exc:
                errors.append(f"europepmc_fulltext_partial({pmcid}): {exc}")

        if not got_fulltext:
            if len(abstract.split()) < 18:
                skipped += 1
                continue
            sources.append({
                "id": f"EV-{start_index + len(sources):03d}",
                "title": f"{title} ({journal})" if journal else title,
                "section_title": "Abstract",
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


def _fetch_crossref_sources(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 50,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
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
                "filter": "has-abstract:true",
                "rows": str(max(3, min(16, max_items * 2))),
                "select": "DOI,title,published-print,published-online,created,container-title,abstract,URL",
            })
        )
        data = _http_get_json_polite(
            url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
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
        if _source_relevance_score(clean_topic, title, abstract) < 0.30 and len(_significant_tokens(clean_topic)) >= 2:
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
            "section_title": "Abstract",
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
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str], int]:
    """Query free OpenAlex scholarly works API including open-access full-text links."""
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
                "filter": "has_abstract:true",
                "per-page": str(max(4, min(20, max_items * 2))),
                "select": "id,doi,title,publication_date,abstract_inverted_index,primary_location,open_access,best_oa_location",
            })
        )
        data = _http_get_json_polite(
            url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
        items = data.get("results") or []
    except Exception as exc:
        return [], [f"openalex_unavailable: {exc}"], 0

    for item in items:
        if len(sources) >= max_items:
            break
        title = str(item.get("title") or "").strip()
        oa_loc = item.get("best_oa_location") or {}
        oa_url = str(oa_loc.get("landing_page_url") or oa_loc.get("pdf_url") or "").strip()
        doi = str(item.get("doi") or "").strip()
        src_url = oa_url or doi or str(item.get("id") or "").strip()
        if not title or not src_url.startswith("http"):
            continue
        abstract = _reconstruct_openalex_abstract(item.get("abstract_inverted_index"))
        if len(abstract.split()) < 18:
            skipped_missing_abstract += 1
            continue
        if _source_relevance_score(clean_topic, title, abstract) < 0.30 and len(_significant_tokens(clean_topic)) >= 2:
            continue
        venue = str((((item.get("primary_location") or {}).get("source") or {}).get("display_name")) or "").strip()
        pub_date = str(item.get("publication_date") or "")[:10] or None
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": f"{title} ({venue})" if venue else title,
            "section_title": "Open-Access Study",
            "url": src_url,
            "oa_license": str(oa_loc.get("license") or ""),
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


def _clean_ocr_fulltext(raw_text: str, topic: str, *, max_chars: int = 4400) -> str:
    """Extract clean, topic-relevant prose paragraphs from a public-domain Archive.org text file."""
    t_toks = _significant_tokens(topic)
    paras = [p.strip() for p in re.split(r"\n{2,}", raw_text or "") if len(p.strip().split()) >= 20]
    scored: list[tuple[int, str]] = []
    for p in paras[:160]:
        clean_p = " ".join(p.split())
        # Reject OCR garbage with high non-alpha ratio
        alpha_ratio = sum(ch.isalpha() or ch.isspace() for ch in clean_p) / max(1, len(clean_p))
        if alpha_ratio < 0.85:
            continue
        hits = len(t_toks & _significant_tokens(clean_p))
        if hits >= 1:
            scored.append((hits, clean_p))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = " ".join(p for _, p in scored[:7])
    return out[:max_chars]


def _fetch_internet_archive_sources(
    topic: str,
    *,
    max_items: int = 3,
    fetch_fulltext: bool = True,
    timeout: int = 14,
    start_index: int = 140,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query Internet Archive publicly accessible texts (respecting access-restricted-item:false)."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        url = (
            "https://archive.org/advancedsearch.php?"
            + urllib.parse.urlencode({
                "q": f'title:("{clean_topic}") AND mediatype:(texts) AND NOT access-restricted-item:true',
                "fl[]": ["identifier", "title", "date", "description", "creator"],
                "rows": str(max(2, min(6, max_items * 2))),
                "output": "json",
            }, doseq=True)
        )
        data = _http_get_json_polite(
            url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
        docs = ((data.get("response") or {}).get("docs")) or []
    except Exception as exc:
        return [], [f"internet_archive_unavailable: {exc}"]

    ft_fetched = 0
    for doc in docs:
        if len(sources) >= max_items:
            break
        ident = str(doc.get("identifier") or "").strip()
        title = str(doc.get("title") or "").strip()
        raw_desc = doc.get("description")
        desc = " ".join(str(x) for x in raw_desc) if isinstance(raw_desc, list) else str(raw_desc or "")
        desc = " ".join(re.sub(r"<[^>]+>", " ", desc).split()).strip()
        if not ident or not title:
            continue
        pub_date = str(doc.get("date") or "")[:10] or None
        excerpt = desc[:1400]
        prov = "internet_archive_api"

        # Try fetching public djvu.txt full text on top 2 items when permitted
        if fetch_fulltext and ft_fetched < 2:
            try:
                meta_url = f"https://archive.org/metadata/{urllib.parse.quote(ident)}/files"
                meta_data = _http_get_json_polite(
                    meta_url, timeout=min(10, timeout), rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
                )
                files = meta_data.get("result") or []
                txt_name = next(
                    (
                        str(f.get("name"))
                        for f in files
                        if isinstance(f, dict)
                        and str(f.get("name") or "").endswith("_djvu.txt")
                        and str(f.get("private") or "").lower() != "true"
                    ),
                    None,
                )
                if txt_name:
                    dl_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(txt_name)}"
                    raw_bytes = _http_get_bytes_polite(
                        dl_url,
                        accept="text/plain",
                        timeout=min(12, timeout),
                        max_bytes=512 * 1024,
                        rate_limiter=rate_limiter,
                        http_cache_dir=http_cache_dir,
                    )
                    cleaned_ft = _clean_ocr_fulltext(raw_bytes.decode("utf-8", errors="ignore"), topic)
                    if len(cleaned_ft.split()) >= 40:
                        excerpt = cleaned_ft
                        prov = "internet_archive_fulltext"
                        ft_fetched += 1
            except Exception:
                pass

        if len(excerpt.split()) < 16:
            continue
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": title,
            "section_title": "Archival Text",
            "url": f"https://archive.org/details/{urllib.parse.quote(ident)}",
            "excerpt": excerpt,
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "historical_archive",
            "source_tier": "primary",
            "reliability": "primary_archive",
            "source_provider": prov,
        })
    return sources, errors



def _fetch_arxiv_sources(
    topic: str,
    *,
    max_items: int = 4,
    timeout: int = 12,
    start_index: int = 260,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query free public arXiv Atom API (zero API key, zero billing) for scientific/technical papers."""
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    clean_topic = re.sub(r":.*$", "", topic).strip() or topic.strip()
    sources: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        url = (
            "https://export.arxiv.org/api/query?"
            + urllib.parse.urlencode({
                "search_query": f'all:"{clean_topic}"',
                "start": "0",
                "max_results": str(max(2, min(10, max_items * 2))),
                "sortBy": "relevance",
                "sortOrder": "descending",
            })
        )
        raw = _http_get_bytes_polite(
            url,
            accept="application/atom+xml",
            timeout=timeout,
            rate_limiter=rate_limiter,
            http_cache_dir=http_cache_dir,
        )
        root = ET.fromstring(raw)
    except Exception as exc:
        return [], [f"arxiv_unavailable: {exc}"]

    ns = {"a": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("a:entry", ns):
        if len(sources) >= max_items:
            break
        title = " ".join((entry.findtext("a:title", "", ns) or "").split()).strip()
        summary = " ".join((entry.findtext("a:summary", "", ns) or "").split()).strip()
        src_url = (entry.findtext("a:id", "", ns) or "").strip()
        pub_date = (entry.findtext("a:published", "", ns) or "")[:10] or None
        if not title or not src_url.startswith("http") or len(summary.split()) < 20:
            continue
        if _source_relevance_score(clean_topic, title, summary) < 0.35 and len(_significant_tokens(clean_topic)) >= 2:
            continue
        sources.append({
            "id": f"EV-{start_index + len(sources):03d}",
            "title": f"{title} (arXiv)",
            "section_title": "Research Preprint",
            "url": src_url,
            "excerpt": summary[:2200],
            "retrieval_date": today,
            "publication_date": pub_date,
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "source_tier": "primary",
            "reliability": "peer_reviewed",
            "source_provider": "arxiv_public_api",
        })
    return sources, errors


def _fetch_wikimedia_archival_hints(
    topic: str,
    *,
    max_items: int = 3,
    timeout: int = 12,
    start_index: int = 180,
    rate_limiter: PerHostRateLimiter | None = None,
    http_cache_dir: Path | None = None,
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
        data = _http_get_json_polite(
            url, timeout=timeout, rate_limiter=rate_limiter, http_cache_dir=http_cache_dir
        )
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
    include_wikisource: bool = True,
    include_internet_archive: bool = True,
    include_arxiv: bool = True,
    include_commons: bool = True,
    research_cache_dir: Path | None = None,
    timeout: int = 18,
) -> dict[str, Any]:
    """Gather verified deep public research with persistent per-host rate limiting,
    per-URL HTTP caching (resumable retrieval), and strict network-failure honesty.
    """
    today = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d")
    dur = max(30.0, float(target_duration_sec))
    cache_root = Path(research_cache_dir) if research_cache_dir is not None else None
    http_cache_dir = (cache_root / "_http_cache") if cache_root is not None else None
    limiter = PerHostRateLimiter(cache_root / "_host_rate_limits.json") if cache_root is not None else _GLOBAL_RATE_LIMITER

    if not allow_network:
        if cache_root is not None:
            cp = _cache_file_for_topic(cache_root, topic)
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

    # Adaptive retrieval budget scaled to target duration (30s to 60m) — balanced independent sources vs. Wikipedia
    if dur <= 90.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, arx_n, cm_n = 2, 3, 3, 4, 2, 1, 1, 2, 2
    elif dur <= 360.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, arx_n, cm_n = 2, 5, 4, 6, 3, 2, 2, 3, 3
    elif dur <= 900.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, arx_n, cm_n = 3, 7, 6, 8, 4, 3, 3, 4, 4
    elif dur <= 1800.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, arx_n, cm_n = 4, 8, 8, 10, 5, 4, 4, 5, 4
    else:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, arx_n, cm_n = 6, 10, 10, 12, 6, 5, 5, 6, 5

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
        rate_limiter=limiter,
        http_cache_dir=http_cache_dir,
    )
    all_sources.extend(wiki_sources)
    errors.extend(wiki_errs)

    if include_crossref:
        cr_sources, cr_errs, cr_skip = _fetch_crossref_sources(
            topic,
            max_items=cr_n,
            timeout=min(12, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(cr_sources)
        errors.extend(cr_errs)
        skipped_missing_abstract += cr_skip

    if include_openalex:
        oa_sources, oa_errs, oa_skip = _fetch_openalex_sources(
            topic,
            max_items=oa_n,
            timeout=min(12, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(oa_sources)
        errors.extend(oa_errs)
        skipped_missing_abstract += oa_skip

    cat_l = (category or "").strip().lower()
    if include_europepmc and (cat_l in ("biology", "medicine", "science", "health", "astronomy", "chemistry", "technology", "engineering") or dur >= 600.0):
        epmc_sources, epmc_errs, epmc_skip = _fetch_europepmc_sources(
            topic,
            max_items=epmc_n,
            fetch_fulltext_xml=(dur >= 300.0),
            timeout=min(14, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(epmc_sources)
        errors.extend(epmc_errs)
        skipped_missing_abstract += epmc_skip

    if include_wikisource and ws_n > 0 and dur >= 180.0:
        ws_sources, ws_errs = _fetch_wikisource_sources(
            topic,
            max_docs=ws_n,
            timeout=min(14, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(ws_sources)
        errors.extend(ws_errs)

    if include_internet_archive and dur >= 120.0:
        ia_sources, ia_errs = _fetch_internet_archive_sources(
            topic,
            max_items=ia_n,
            fetch_fulltext=(dur >= 300.0),
            timeout=min(14, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(ia_sources)
        errors.extend(ia_errs)

    if include_arxiv and arx_n > 0 and (
        cat_l in ("science", "astronomy", "space", "physics", "biology", "technology", "engineering", "economics", "math", "computing", "medicine", "climate")
        or dur >= 300.0
    ):
        arx_sources, arx_errs = _fetch_arxiv_sources(
            topic,
            max_items=arx_n,
            timeout=min(12, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(arx_sources)
        errors.extend(arx_errs)

    if include_commons:
        cm_sources, cm_errs = _fetch_wikimedia_archival_hints(
            topic,
            max_items=cm_n,
            timeout=min(12, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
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

    if cache_root is not None and all_sources:
        try:
            cache_root.mkdir(parents=True, exist_ok=True)
            cp = _cache_file_for_topic(cache_root, topic)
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
    if rel == "peer_reviewed" or stype in ("scientific_publication", "scientific_fulltext"):
        base = 0.94
    elif rel == "primary_archive" or stype in ("historical_archive", "government_publication", "institutional_dataset"):
        base = 0.90
    elif rel == "high_secondary" or host.endswith("wikipedia.org"):
        base = 0.78
    else:
        base = 0.55
    if host.endswith((".gov", ".edu", ".ac.uk", "doi.org", "archive.org", "europepmc.org", "wikisource.org")):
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


_ABBREV_PATTERN = re.compile(
    r"\b(e\.g|i\.e|vs|etc|ca|cf|al|Dr|Mr|Mrs|Ms|Prof|St|Jr|Sr|Rev|Gen|Col|Capt|Lt|Sgt|Mt|Ft|No|Vol|Fig|pp|ed|eds|Inc|Ltd|Corp|Co|Jan|Feb|Mar|Apr|Aug|Sept|Oct|Nov|Dec|U\.S|U\.K|U\.N|B\.C|A\.D)\.",
    flags=re.I,
)

_META_ABSTRACT_STARTS: tuple[str, ...] = (
    "this chapter is focused on",
    "this chapter covers",
    "this chapter reviews",
    "this chapter examines",
    "this chapter discusses",
    "this paper tracks",
    "this paper presents",
    "this paper reviews",
    "this paper examines",
    "this paper investigates",
    "this paper describes",
    "this study examines",
    "this study investigates",
    "this study explores",
    "this article reviews",
    "this article examines",
    "this book examines",
    "this book explores",
    "in this paper,",
    "in this paper ",
    "in this article,",
    "in this article ",
    "in this chapter,",
    "in this chapter ",
    "in this study,",
    "in this study ",
    "in this review,",
    "in this review ",
    "explore daily living inside",
    "a historical and ethnographic study of",
    "we calculate ",
    "we present ",
    "we review ",
    "we show ",
    "we demonstrate ",
    "we investigate ",
    "we report ",
    "here we ",
    "here, we ",
    "this essay ",
    "in this essay",
    "i argue",
    "i examine",
    "i show ",
    "our study ",
    "our results ",
    "our findings ",
)

_UNRESOLVED_PRONOUN_OPENERS = frozenset({
    "he", "she", "they", "it", "this", "these", "those", "him", "her", "them",
    "his", "their", "its",
})

_ABRUPT_CONNECTOR_OPENERS = frozenset({
    "instead", "however", "furthermore", "moreover", "additionally", "also",
    "similarly", "thus", "therefore", "meanwhile", "consequently", "nonetheless",
    "nevertheless", "conversely", "otherwise", "hence", "accordingly", "still",
    "yet", "besides", "likewise",
})

_CAUSAL_MARKERS = (
    " caused ", " led to ", " resulted in ", " because ", " triggered ",
    " forced ", " drove ", " produced ", " gave rise to ", " due to ",
)



_COPYRIGHT_BOILERPLATE_RE = re.compile(
    r"(?:©|\bcopyright\b|\ball rights reserved\b|\bjohn wiley\b|\bwiley\s*&\s*sons\b|"
    r"\belsevier\b|\bspringer\s+nature\b|\bspringer-verlag\b|\btaylor\s*&\s*francis\b|"
    r"\boxford university press\b|\bcambridge university press\b|\bsage publications\b|"
    r"\breprinted by permission\b|\bpublished by\s+[A-Z]|\blicensee\s+mdpi\b|"
    r"\bopen access article distributed under\b|\bcreative commons attribution\b|"
    r"\bdoi\s*:\s*10\.\d+|\bissn\s*[:\d]|\bisbn\s*[:\d]|\bpermissions@)",
    re.I,
)
_AUTHOR_BIO_BOILERPLATE_RE = re.compile(
    r"(?:\bcorresponding author\b|\be-?mail\s*:|\bauthor contributions?\b|"
    r"\bcompeting interests?\b|\bconflict of interest\b|\bfunding statement\b|"
    r"\breceived\s+\d{1,2}\s+[a-z]+\s+\d{4}.*\baccepted\b|"
    r"\bdepartment of [a-z\s]+,\s*university of\b|\bph\.?d\.?\s+from\s+the\s+university\b|"
    r"\bis a professor of\b.*\bat the university\b|\backnowledgments?\s*:)",
    re.I,
)
_NAVIGATION_BOILERPLATE_RE = re.compile(
    r"(?:\bclick here\b|\bsubscribe to\b|\bsign up for\b|\bcookie policy\b|\bprivacy policy\b|"
    r"\bterms of (?:use|service)\b|\btable of contents\b|\bjump to (?:navigation|search|content)\b|"
    r"\bskip to main content\b|\bshare on (?:twitter|facebook|linkedin)\b|\bdownload pdf\b|"
    r"\bback to top\b|\brelated articles?\b|\bread more\s*(?:»|->|at)\b|\ball issues\b|\bview full text\b)",
    re.I,
)
_PERSONAL_BLOG_NOISE_RE = re.compile(
    r"(?:\bI\s+(?:spent|went|enjoyed|visited|loved|woke|decided|reflected|am hoping|was hoping)\b|"
    r"\b(?:my|our)\s+(?:friends and family|family and friends|vacation|holiday|weekend|trip|blog|newsletter|podcast)\b|"
    r"\bnew year'?s\s+holiday\b|\bbackcountry hut\b|\bhappy new year\b|\bthanks for reading\b)",
    re.I,
)


def detect_snippet_contamination(text: str) -> tuple[bool, str]:
    """Detect publisher/copyright boilerplate, author bios, navigation chrome, personal blog noise, and OCR garble."""
    s = (text or "").strip()
    if not s:
        return True, "empty_snippet"
    if _COPYRIGHT_BOILERPLATE_RE.search(s):
        return True, "copyright_or_publisher_boilerplate"
    if _AUTHOR_BIO_BOILERPLATE_RE.search(s):
        return True, "author_bio_or_editorial_boilerplate"
    if _NAVIGATION_BOILERPLATE_RE.search(s):
        return True, "navigation_or_ui_boilerplate"
    if _PERSONAL_BLOG_NOISE_RE.search(s):
        return True, "personal_blog_or_diary_noise"
    # OCR garble: excessive symbol/non-prose density or long runs of isolated single characters
    alpha_cnt = sum(1 for ch in s if ch.isalpha())
    digit_cnt = sum(1 for ch in s if ch.isdigit())
    non_prose = sum(1 for ch in s if not (ch.isalnum() or ch.isspace() or ch in ".,;:!?'-()\"/%$°"))
    if len(s) >= 20 and (non_prose / len(s)) > 0.16:
        return True, "ocr_symbol_noise"
    if alpha_cnt >= 25 and sum(1 for ch in s if ch.isupper()) / max(1, alpha_cnt) > 0.72:
        return True, "all_caps_header_or_ocr_noise"
    if len(s) >= 25 and digit_cnt > 0 and (digit_cnt / max(1, alpha_cnt + digit_cnt)) > 0.48 and not _extract_numeric_stats(s):
        return True, "numeric_table_or_ocr_noise"
    toks = s.split()
    single_char_toks = sum(1 for t in toks if len(re.sub(r"[^A-Za-z]", "", t)) == 1 and t.lower() not in {"a", "i"})
    if len(toks) >= 8 and (single_char_toks / len(toks)) >= 0.35:
        return True, "ocr_fragmented_tokens"
    return False, ""


def _topic_anchor_tokens(topic: str) -> set[str]:
    """Extract significant topic tokens including short domain acronyms (e.g. RNA, mRNA, DNA, IMF, EUV)."""
    stop = {"the", "and", "for", "with", "from", "that", "this", "into", "over", "under", "of", "in", "on", "to", "by", "system", "history", "theory"}
    toks = _significant_tokens(topic)
    for w in re.findall(r"[A-Za-z][A-Za-z0-9]{1,}", topic or ""):
        wl = w.lower()
        if wl not in stop and (len(wl) >= 3 or w.isupper() or any(c.isupper() for c in w[1:])):
            toks.add(wl)
    return toks


def _build_topic_domain_vocab(topic: str, sources: list[dict[str, Any]]) -> set[str]:
    """Dynamically derive high-frequency domain vocabulary from the highest-relevance accepted sources for this topic."""
    from collections import Counter
    anchor = _topic_anchor_tokens(topic)
    counts: Counter[str] = Counter()
    # Prefer top-relevance non-duplicate sources (e.g. Wikipedia & top primary sources)
    ranked = sorted(
        [s for s in sources if not s.get("is_syndicated_duplicate") and float(s.get("relevance_score") or 0.0) >= 0.4],
        key=lambda s: (float(s.get("relevance_score") or 0.0), float(s.get("authority_score") or 0.0)),
        reverse=True,
    )[:8]
    for s in ranked:
        txt = f"{s.get('title', '')} {s.get('excerpt', '')[:2400]}"
        for tok in _significant_tokens(txt):
            counts[tok] += 1
    vocab = set(anchor)
    for tok, cnt in counts.most_common(65):
        if cnt >= 2:
            vocab.add(tok)
    return vocab


def validate_claim_topic_relevance(
    sentence: str,
    topic: str,
    *,
    domain_vocab: set[str] | None = None,
    source_title: str = "",
) -> tuple[bool, str, float]:
    """Validate that an individual claim sentence is free of contamination and substantively supports the topic."""
    contaminated, reason = detect_snippet_contamination(sentence)
    if contaminated:
        return False, reason, 0.0
    anchor = _topic_anchor_tokens(topic)
    if not anchor:
        return True, "", 0.8
    sent_toks = _significant_tokens(sentence)
    for w in re.findall(r"[A-Za-z][A-Za-z0-9]{1,}", sentence or ""):
        wl = w.lower()
        if len(wl) >= 3 or w.isupper() or any(c.isupper() for c in w[1:]):
            sent_toks.add(wl)
    anchor_hits = len(anchor & sent_toks)
    # Stem/prefix match for inflected topic words (e.g. "printing" <-> "print", "tectonics" <-> "tectonic")
    if anchor_hits == 0:
        for a in anchor:
            if len(a) >= 5 and any(t.startswith(a[:5]) or a.startswith(t[:5]) for t in sent_toks if len(t) >= 5):
                anchor_hits += 1
    vocab = domain_vocab or anchor
    vocab_hits = len(vocab & sent_toks)
    title_toks = _topic_anchor_tokens(source_title)
    title_overlap = len(anchor & title_toks)
    title_exact_topic = bool(anchor) and (title_overlap == len(anchor)) and (len(title_toks) <= len(anchor) + 2)
    title_on_topic = title_overlap >= 1 or any(
        len(a) >= 5 and any(t.startswith(a[:5]) for t in title_toks if len(t) >= 5)
        for a in anchor
    )
    if anchor_hits >= 1:
        score = min(1.0, 0.55 + 0.15 * anchor_hits + 0.05 * min(6, vocab_hits))
        return True, "", round(score, 3)
    if vocab_hits >= 2:
        score = min(0.9, 0.35 + 0.12 * min(5, vocab_hits))
        return True, "", round(score, 3)
    if title_exact_topic and len(sent_toks) >= 4:
        return True, "", 0.5
    if title_on_topic and vocab_hits >= 1 and len(sent_toks) >= 5:
        return True, "", 0.45
    return False, "off_topic_claim", 0.0


def _is_broken_fragment(sent: str) -> bool:
    """Detect broken sentence splits, unmatched delimiters, surname-led fragments, and meta-abstract blurbs."""
    s = (sent or "").strip()
    if not s:
        return True
    words = s.split()
    if len(words) < 6:
        return True
    if s.count("(") != s.count(")") or s.count("[") != s.count("]"):
        return True
    if re.search(r"\(\s*(?:e\.g|i\.e|see|cf)\.?\.?$", s, flags=re.I):
        return True
    # Dangling surname-led comma-and fragment (e.g. "Shonts, and a new chief engineer was appointed...")
    if re.match(r"^[A-Z][a-z]{2,18},\s+(?:and|but|or|yet)\s+", s):
        return True
    # Raw Python list repr, publisher formula placeholder, or debug leak
    if re.search(r"\['[^']+'\s*,", s) or "gap=" in s or "[formula:" in s.lower():
        return True
    # Reject non-English sentences (e.g. French/Spanish/German author bios from multilingual OpenAlex/Crossref records)
    low_words = set(re.findall(r"[a-zà-ÿ]+", s.lower()))
    non_en_hits = len(low_words & {"des", "les", "une", "pour", "dans", "avec", "est", "sont", "diplômé", "docteur", "droit", "über", "und", "der", "die", "das", "para", "como", "los", "las", "del"})
    en_hits = len(low_words & {"the", "and", "of", "in", "to", "was", "were", "is", "are", "that", "for", "with", "from", "by"})
    if non_en_hits >= 3 and non_en_hits > en_hits:
        return True
    low = s.lower()
    if any(low.startswith(m) for m in _META_ABSTRACT_STARTS):
        return True
    if low.startswith(("live wikipedia search unavailable", "see also:", "main article:", "further information:")):
        return True
    contaminated, _ = detect_snippet_contamination(s)
    if contaminated:
        return True
    return False


def _starts_with_unresolved_reference(sent: str) -> tuple[bool, str]:
    """Return (is_unresolved, kind) if sentence opens with a dangling pronoun or abrupt continuation connector."""
    s = (sent or "").strip()
    if not s:
        return False, ""
    first_tok = re.sub(r"^[\"'(\[]+|[,;:!?.\"'\]\)]+$", "", s.split()[0]).lower()
    if first_tok in _UNRESOLVED_PRONOUN_OPENERS:
        # Allow "It is ..." dummy-subject? Still weak at chapter opening, flag as pronoun
        return True, "pronoun"
    if first_tok in _ABRUPT_CONNECTOR_OPENERS:
        return True, "connector"
    low = s.lower()
    if low.startswith(("in addition,", "as a result,", "for this reason,", "on the other hand,", "in contrast,", "by contrast,")):
        return True, "connector"
    return False, ""


def _is_encyclopedia_definition(sent: str, topic: str = "") -> bool:
    """Detect textbook/encyclopedia definition openers such as 'A neutron star is...' or 'The Inca Empire was...'."""
    s = (sent or "").strip()
    if not s:
        return False
    # Typical Wikipedia lead sentence pattern: "(The|A|An)? <Subject> (, ...)? (is|are|was|were) (a|an|the) ..."
    if re.match(
        r"^(?:The\s+|A\s+|An\s+)?[A-Z][A-Za-z0-9\-\s\(\),']{2,85}\b(?:is|are|was|were)\s+(?:a|an|the)\s+",
        s,
    ):
        # Exclude concrete dated event sentences like "The treaty was a 1903 agreement signed..."? Still a definition!
        # Exclude active narrative sentences with "was built/constructed/discovered/formed" (no "a/an/the" right after)
        return True
    if re.match(r"^[A-Za-z][A-Za-z0-9\-\s]{1,50}\s*\([^)]{2,25}\)\s+(?:is|are|was|were)\s+(?:a|an|the)\s+", s):
        return True
    if re.match(r"^(?:The\s+)?[A-Z][A-Za-z\s\-]{2,50},\s+(?:officially|also|formerly|commonly)\s+known\s+as\b", s):
        return True
    return False


def estimate_narration_duration_sec(
    text: str,
    *,
    base_wpm: float | None = None,
    measured_duration_sec: float | None = None,
) -> tuple[float, float]:
    """Return (duration_sec, effective_wpm).

    Uses actual measured TTS duration when provided; otherwise adjusts base WPM gently
    for technical word length and numeric/punctuation pause density instead of assuming
    a flat 132 WPM is universally identical across prose styles.
    """
    words = (text or "").split()
    wc = len(words)
    if measured_duration_sec is not None and measured_duration_sec > 0:
        eff_wpm = round((wc / measured_duration_sec) * 60.0, 2) if wc > 0 else float(base_wpm or MEASURED_DEFAULT_WPM)
        return round(float(measured_duration_sec), 2), eff_wpm
    if wc == 0:
        return 0.0, float(base_wpm or MEASURED_DEFAULT_WPM)
    if base_wpm is not None and base_wpm > 0:
        eff_wpm = float(base_wpm)
        return round((wc / eff_wpm) * 60.0, 2), round(eff_wpm, 2)

    avg_word_len = sum(len(re.sub(r"[^A-Za-z0-9]", "", w)) for w in words) / max(1, wc)
    num_tokens = sum(1 for w in words if any(ch.isdigit() for ch in w))
    num_ratio = num_tokens / max(1, wc)
    # Long technical vocabulary & dense numbers slow spoken delivery slightly; crisp prose flows slightly faster
    wpm = MEASURED_DEFAULT_WPM - max(0.0, (avg_word_len - 5.2) * 4.5) - (num_ratio * 18.0)
    wpm = max(120.0, min(140.0, wpm))
    return round((wc / wpm) * 60.0, 2), round(wpm, 2)


def _split_clean_sentences(text: str) -> list[str]:
    cleaned = _clean_editorial_text(text)
    if not cleaned:
        return []
    # Protect common abbreviations and single-letter initials (e.g. "e.g.", "U.S.", "J. F.") before splitting
    protected = _ABBREV_PATTERN.sub(lambda m: m.group(0).replace(".", "\x00"), cleaned)
    protected = re.sub(r"\b([A-Z])\.(?=\s+[A-Z])", lambda m: m.group(1) + "\x00", protected)
    raw_sents = re.split(r"(?<=[.!?])\s+", protected)
    out: list[str] = []
    for s in raw_sents:
        s_clean = " ".join(s.replace("\x00", ".").split()).strip()
        if not s_clean:
            continue
        if not s_clean.endswith((".", "!", "?")):
            s_clean += "."
        if _is_broken_fragment(s_clean):
            continue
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
    max_claims: int | None = None,
) -> dict[str, Any]:
    """Build strengthened `uim.evidence_graph.v1` with syndication filtering, independent
    corroboration, primary/secondary distinction, authority×relevance balancing, pub-vs-event
    date validation, clean contradiction summaries, and honest narrative-dimension coverage.
    """
    structure = select_narrative_structure(topic, category=category)
    dur_for_cap = float(target_duration_sec) if (target_duration_sec and target_duration_sec > 0) else 180.0
    claim_cap = max_claims if max_claims is not None else max(200, int(dur_for_cap * 0.55))

    valid_sources = [
        s for s in (sources or [])
        if isinstance(s, dict)
        and str(s.get("url") or "").strip().startswith(("http://", "https://"))
        and str(s.get("claim_status") or "").lower() not in ("unknown", "error", "unsupported")
        and str(s.get("excerpt") or "").strip()
    ]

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
        for prev_id, _prev_host, prev_shingles, prev_years in seen_shingles:
            sim = _shingle_jaccard(shingles, prev_shingles)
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

    claims: list[dict[str, Any]] = []
    seen_norm: set[str] = set()
    per_src_cap_pri = 18 if dur_for_cap >= 900.0 else (14 if dur_for_cap >= 360.0 else 8)
    per_src_cap_sec = 12 if dur_for_cap >= 900.0 else (9 if dur_for_cap >= 360.0 else 6)

    # Prioritize relevant, authoritative primary/independent sources 1:1 alongside secondary sections
    # (no arbitrary host quotas — ranked by relevance × authority within each tier)
    rejected_sources_audit: list[dict[str, Any]] = []
    rejected_claims_audit: list[dict[str, Any]] = []
    rejection_reason_counts: dict[str, int] = {}

    def _record_rejection(kind: str, reason: str, text_preview: str, source_id: str = "") -> None:
        rejection_reason_counts[reason] = int(rejection_reason_counts.get(reason, 0)) + 1
        bucket = rejected_sources_audit if kind == "source" else rejected_claims_audit
        if len(bucket) < 40:
            bucket.append({"source_id": source_id, "reason": reason, "preview": text_preview[:160]})

    non_dup_all: list[dict[str, Any]] = []
    for s in enriched_sources:
        if s["is_syndicated_duplicate"]:
            continue
        doc_contam, doc_reason = detect_snippet_contamination(f"{s['title']}. {s['excerpt'][:500]}")
        # Only reject entire source if the whole excerpt is boilerplate/noise (not a single trailing copyright line)
        sents_preview = _split_clean_sentences(s["excerpt"])
        if doc_contam and not sents_preview:
            _record_rejection("source", doc_reason, s["excerpt"], s["id"])
            continue
        if len(_topic_anchor_tokens(topic)) >= 1 and float(s.get("relevance_score") or 0.0) <= 0.0:
            _record_rejection("source", "off_topic_document", f"{s['title']}: {s['excerpt']}", s["id"])
            continue
        non_dup_all.append(s)
    if not non_dup_all:
        non_dup_all = [s for s in enriched_sources if not s["is_syndicated_duplicate"]]

    topic_tok_cnt = len(_significant_tokens(topic))
    if topic_tok_cnt >= 2:
        rel_filtered = [s for s in non_dup_all if s["relevance_score"] >= 0.25]
        if rel_filtered:
            non_dup_all = rel_filtered

    domain_vocab = _build_topic_domain_vocab(topic, non_dup_all)

    _pri_srcs = sorted(
        [s for s in non_dup_all if s["source_tier"] == "primary"],
        key=lambda s: (s["relevance_score"] * 0.55 + s["authority_score"] * 0.45),
        reverse=True,
    )
    _sec_srcs = [s for s in non_dup_all if s["source_tier"] != "primary"]

    ordered_sources: list[dict[str, Any]] = []
    pi, si = 0, 0
    while pi < len(_pri_srcs) or si < len(_sec_srcs):
        if pi < len(_pri_srcs):
            ordered_sources.append(_pri_srcs[pi])
            pi += 1
        if si < len(_sec_srcs):
            ordered_sources.append(_sec_srcs[si])
            si += 1

    for src in ordered_sources:
        sents = _split_clean_sentences(src["excerpt"])
        pub_date = src["publication_date"]
        pub_year = int(pub_date[:4]) if isinstance(pub_date, str) and re.match(r"^\d{4}", pub_date) else None
        cap_here = per_src_cap_pri if src["source_tier"] == "primary" else per_src_cap_sec

        accepted_from_src = 0
        for sent_idx, sent in enumerate(sents):
            if accepted_from_src >= cap_here:
                break
            rel_ok, rej_reason, claim_rel_score = validate_claim_topic_relevance(
                sent,
                topic,
                domain_vocab=domain_vocab,
                source_title=src["title"],
            )
            if not rel_ok:
                _record_rejection("claim", rej_reason, sent, src["id"])
                continue
            norm = " ".join(sent.lower().split())
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            accepted_from_src += 1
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
                "source_sentence_index": sent_idx,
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
            if len(claims) >= claim_cap:
                break
        if len(claims) >= claim_cap:
            break

    # Cross-source corroboration & contradiction severity (bounded O(N^2) cap on first 260 claims for speed)
    pair_limit = min(len(claims), 260)
    topic_tokens = _significant_tokens(topic)
    tok_cache = [_significant_tokens(c["claim_text"]) for c in claims[:pair_limit]]
    for i in range(pair_limit):
        c1 = claims[i]
        tok1 = tok_cache[i]
        y1 = [int(y) for y in c1["event_dates"]]
        for j in range(i + 1, pair_limit):
            c2 = claims[j]
            if c1["source_url"] == c2["source_url"]:
                continue
            overlap = tok1 & tok_cache[j]
            if len(overlap) < 3:
                continue

            non_topic_overlap = overlap - topic_tokens
            union_sz = max(1, len(tok1 | tok_cache[j]))
            tok_jaccard = len(overlap) / union_sz

            y2 = [int(y) for y in c2["event_dates"]]
            date_diff = min((abs(a - b) for a in y1 for b in y2), default=0) if (y1 and y2 and set(y1) != set(y2)) else 0
            # Require genuine event overlap (not merely sharing the topic name across different centuries)
            date_conflict = bool(
                y1 and y2 and set(y1) != set(y2) and date_diff >= 1
                and (len(non_topic_overlap) >= 2 or tok_jaccard >= 0.30)
            )
            polarity_conflict = (
                any(k in c2["claim_text"].lower() for k in ("contrary to", "disputed", "refuted", "contradicts"))
                and len(non_topic_overlap) >= 3
            )

            if date_conflict or polarity_conflict:
                ctype = "date_discrepancy" if date_conflict else "interpretive_conflict"
                severity = "high" if (date_diff >= 30 or polarity_conflict) else ("medium" if date_diff >= 3 else "low")
                topic_terms_str = ", ".join(sorted(non_topic_overlap or overlap)[:3])
                summary = (
                    f"Sources cite differing event years ({', '.join(str(y) for y in y1)} versus {', '.join(str(y) for y in y2)}, a {date_diff}-year gap) regarding {topic_terms_str}."
                    if date_conflict
                    else f"Sources present competing interpretations regarding {topic_terms_str}."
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
            "source_sentence_index": 0,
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

    distinct_hosts = sorted({s["host"] for s in non_dup_sources if s.get("host")})
    distinct_providers = sorted({s["source_provider"] for s in non_dup_sources if s.get("source_provider")})

    # Host word concentration across extracted claims
    host_words: dict[str, int] = {}
    pri_words = 0
    for c in supported:
        w = len(c["claim_text"].split())
        h = c.get("source_host") or "unknown"
        host_words[h] = host_words.get(h, 0) + w
        if c.get("source_tier") == "primary":
            pri_words += w
    tot_hw = max(1, sum(host_words.values()))
    host_shares = {h: round(w / tot_hw, 4) for h, w in sorted(host_words.items(), key=lambda kv: kv[1], reverse=True)}
    graph_hhi = round(sum(sh * sh for sh in host_shares.values()), 4) if host_shares else 0.0

    return {
        "schema": EVIDENCE_GRAPH_SCHEMA,
        "topic": topic,
        "narrative_structure": structure["structure_name"],
        "sources_count": len(non_dup_sources),
        "raw_sources_count": len(enriched_sources),
        "syndicated_duplicates_filtered": syndicated_count,
        "primary_sources_count": len(primary_sources),
        "secondary_sources_count": len(non_dup_sources) - len(primary_sources),
        "distinct_hosts": distinct_hosts,
        "distinct_providers": distinct_providers,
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
            "primary_claim_word_share": round(pri_words / tot_hw, 4) if supported else 0.0,
            "host_word_shares": host_shares,
            "host_concentration_hhi": graph_hhi,
            "evidence_coverage_ratio": honest_coverage,
            "contamination_audit": {
                "rejected_sources_count": len(rejected_sources_audit),
                "rejected_claims_count": len(rejected_claims_audit),
                "rejection_reasons": rejection_reason_counts,
                "rejected_claim_samples": rejected_claims_audit[:12],
                "rejected_source_samples": rejected_sources_audit[:8],
            },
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


_UNIVERSAL_ROLE_ORDER: tuple[str, ...] = (
    "orientation",
    "origins_early",
    "structure_mechanism",
    "development_operation",
    "evidence_measurement",
    "tension_crisis_limits",
    "impact_legacy",
)

_ROLE_LABELS: dict[str, str] = {
    "orientation": "Context & Scale",
    "origins_early": "Origins & Early Development",
    "structure_mechanism": "Structure & Core Mechanism",
    "development_operation": "Development & Operations",
    "evidence_measurement": "Empirical Evidence & Records",
    "tension_crisis_limits": "Pressures, Limits & Open Questions",
    "impact_legacy": "Consequences & Enduring Legacy",
}


def _classify_claim_narrative_role(
    claim: dict[str, Any],
    *,
    min_year: int | None,
    max_year: int | None,
) -> str:
    """Infer a claim's universal narrative role from its evidence text, dates, and section metadata."""
    txt = str(claim.get("claim_text") or "").lower()
    sec = str(claim.get("section_title") or "").lower()
    cls = str(claim.get("claim_classification") or "established_fact")
    yrs = [int(y) for y in (claim.get("event_dates") or []) if str(y).isdigit()]

    # Impact / legacy / consensus / modern applications
    if any(k in sec for k in ("legacy", "impact", "aftermath", "modern", "application", "therapeutic", "vaccine", "consensus", "reception", "influence", "contemporary", "future")):
        return "impact_legacy"
    if any(k in txt for k in ("enduring legacy", "lasting impact", "modern applications", "today,", "today ", "continues to", "remains one of", "reshaped global", "clinical trial", "therapeutics", "transformed ", "long-term consequence")):
        return "impact_legacy"

    # Tension / crisis / failure / dispute / open questions
    if cls in ("disputed_interpretation", "hypothesis") or any(k in sec for k in ("crisis", "collapse", "decline", "conquest", "war", "failure", "limit", "controvers", "debate", "problem", "challenge", "risk", "open question", "hazard", "threat")):
        return "tension_crisis_limits"
    if any(k in txt for k in ("collapse", "crisis", "failure", "bottleneck", "shortage", "drought", "unsolved", "unresolved", "remains unclear", "disputed", "debated", "vulnerab", "threaten", "catastroph", "bankrupt")):
        return "tension_crisis_limits"

    # Origins / discovery / early proposals / formation
    if any(k in sec for k in ("origin", "early", "history", "discover", "background", "etymology", "proposal", "precursor", "formation", "founding", "genesis", "french")):
        if yrs and min_year is not None and max_year is not None and max_year - min_year >= 25:
            mid = min_year + (max_year - min_year) * 0.45
            if min(yrs) <= mid:
                return "origins_early"
            return "development_operation"
        return "origins_early"
    if any(k in txt for k in ("first proposed", "earliest proposal", "first observed", "first discovered", "first predicted", "originated", "dates back to", "founded in", "coined in", "proposed in")):
        return "origins_early"

    # Evidence / observation / measurements / primary records
    if any(k in sec for k in ("observation", "measurement", "evidence", "record", "archive", "detection", "instrument", "experiment", "method", "population", "statistic", "data")):
        return "evidence_measurement"
    if any(k in txt for k in ("measured at", "observed by", "detected by", "observations show", "data from", "spectroscop", "radiocarbon", "archaeological record", "chroniclers", "experiments demonstrate")):
        return "evidence_measurement"

    # Structure / mechanism / physical or biological or engineering process
    if any(k in sec for k in ("structure", "mechanism", "process", "transcription", "translation", "splicing", "design", "lock", "architecture", "crust", "core", "magnetic", "rotation", "equation", "physics", "chemistry", "anatomy", "composition", "dynamics")):
        return "structure_mechanism"
    if any(k in txt for k in ("mechanism", "process by which", "consists of", "composed of", "operates by", "converts ", "synthesiz", "compress", "gravity", "pressure", "enzyme", "catalyst", "circuit", "turbine", "chamber", "locks lift")):
        return "structure_mechanism"

    # Chronological early vs development split when dated
    if yrs and min_year is not None and max_year is not None and max_year - min_year >= 20:
        span = max_year - min_year
        if min(yrs) <= min_year + span * 0.35:
            return "origins_early"
        if min(yrs) >= min_year + span * 0.85:
            return "impact_legacy"
        return "development_operation"

    # Overview / general orientation
    if sec in ("overview", "", "introduction", "lead"):
        return "orientation"
    return "development_operation"


def _select_opening_claims(
    unique_claims: list[dict[str, Any]],
    topic: str,
) -> tuple[list[dict[str, Any]], str]:
    """Select the strongest factually grounded, non-encyclopedic opening anchor + orientation.

    Never invents facts, scenes, or drama. Picks from actual verified claims in the graph:
      - quantitative_scale_anchor: concrete scale/measurement/stake claim naming the subject
      - historical_turning_point: concrete dated milestone/discovery with named actors
      - mechanism_problem_frame: concrete physical/engineering/economic problem or mechanism
      - grounded_contextual_lead: clean non-definitional contextual claim
    """
    if not unique_claims:
        return [], "none"

    t_toks = _significant_tokens(topic)
    best_idx = -1
    best_score = -1e9
    best_strategy = "grounded_contextual_lead"

    for idx, clm in enumerate(unique_claims[:80]):
        txt = str(clm.get("claim_text") or "").strip()
        words = txt.split()
        if len(words) < 10 or len(words) > 48:
            continue
        unres, _ = _starts_with_unresolved_reference(txt)
        if unres:
            continue
        is_def = _is_encyclopedia_definition(txt, topic)
        toks = _significant_tokens(txt)
        topic_hit = len(t_toks & toks) if t_toks else 1
        if topic_hit == 0 and topic.lower() not in txt.lower():
            continue

        score = 0.0
        strategy = "grounded_contextual_lead"

        if is_def:
            score -= 6.0  # Strongly discourage dry textbook definition as sentence #1
        else:
            score += 2.5

        has_stat = bool(_extract_numeric_stats(txt))
        has_year = bool(clm.get("event_dates"))
        has_action = any(
            k in txt.lower()
            for k in (
                "requires", "connects", "cuts across", "compresses", "transforms",
                "collapsed", "built", "engineered", "discovered", "proposed",
                "carries", "drives", "generates", "produces", "controls",
                "dominated", "spanned", "triggered", "enables", "sustains",
            )
        )

        if has_stat and not is_def:
            score += 3.2
            strategy = "quantitative_scale_anchor"
        elif has_year and has_action and not is_def:
            score += 2.9
            strategy = "historical_turning_point"
        elif has_action and not is_def:
            score += 2.4
            strategy = "mechanism_problem_frame"

        if clm.get("source_tier") == "primary":
            score += 1.6
        if int(clm.get("independent_corroboration_count") or 0) >= 1:
            score += 1.0
        score += float(clm.get("relevance_score") or 0.0) * 1.2
        if clm.get("claim_classification") == "established_fact":
            score += 0.8
        # Prefer accessible, human-readable openings over dense unexplained jargon/acronyms (e.g. "mRNP", "9S", "Ma", "tmRNAs")
        jargon_toks = re.findall(r"\b(?:[a-z][A-Z]{2,}[a-z]*|\d+[A-Z]{1,2}|[A-Z]{3,5}s?)\b", txt)
        allowed_ac = {"DNA", "RNA", "USA", "NASA", "BCE", "UNESCO", "WHO", "GDP", "IMF", "COVID"}
        unfamiliar_jargon = [j for j in jargon_toks if j.upper().rstrip("S") not in allowed_ac and j.lower() not in topic.lower()]
        if unfamiliar_jargon:
            score -= min(7.0, len(unfamiliar_jargon) * 3.5)
        if re.search(r"\b\d+\s*Ma\b|∼|polyribosom|mRNP|tmRNA", txt):
            score -= 5.0
        if float(clm.get("relevance_score") or 0.0) >= 0.7:
            score += 1.2

        if score > best_score:
            best_score = score
            best_idx = idx
            best_strategy = strategy

    if best_idx < 0:
        # Fallback: first non-unresolved claim
        for idx, clm in enumerate(unique_claims):
            unres, _ = _starts_with_unresolved_reference(str(clm.get("claim_text") or ""))
            if not unres:
                best_idx = idx
                break
    if best_idx < 0:
        best_idx = 0

    opener = unique_claims[best_idx]
    selected = [opener]

    # Pair with a concise, clean orientation claim if the opener didn't already give broad context
    opener_is_def = _is_encyclopedia_definition(str(opener.get("claim_text") or ""), topic)
    if not opener_is_def:
        for idx, clm in enumerate(unique_claims[:40]):
            if idx == best_idx:
                continue
            txt = str(clm.get("claim_text") or "").strip()
            unres, _ = _starts_with_unresolved_reference(txt)
            if unres:
                continue
            if str(clm.get("section_title") or "").lower() in ("overview", "abstract", "open-access study", "primary text") and len(txt.split()) <= 36:
                if not _is_near_duplicate(txt, [_word_shingles(str(opener.get("claim_text") or ""), n=5)], threshold=0.45):
                    selected.append(clm)
                    break

    return selected, best_strategy


def _clean_chapter_title(
    *,
    chapter_index: int,
    total_chapters: int,
    topic: str,
    dominant_role: str,
    allocated_claims: list[dict[str, Any]],
    used_titles: set[str],
) -> str:
    """Derive a clean, non-redundant chapter title directly from the chapter's actual evidence."""
    role_label = _ROLE_LABELS.get(dominant_role, "Key Developments")
    generic_secs = {"overview", "abstract", "open-access study", "primary text", "archival text", "research preprint", "section", ""}
    sec_counts: dict[str, int] = {}
    for c in allocated_claims:
        st = str(c.get("section_title") or "").strip()
        if st.lower() not in generic_secs and len(st) <= 52:
            sec_counts[st] = sec_counts.get(st, 0) + 1
    top_sec = max(sec_counts.items(), key=lambda kv: kv[1])[0] if sec_counts else ""

    if chapter_index == 0:
        cand = f"{topic}: {top_sec}" if top_sec else f"{topic}: {role_label}"
    elif chapter_index == total_chapters - 1:
        cand = f"{role_label} — {top_sec}" if (top_sec and top_sec.lower() not in role_label.lower()) else role_label
    elif top_sec:
        cand = top_sec if len(top_sec.split()) >= 2 else f"{role_label} — {top_sec}"
    else:
        cand = role_label

    if cand in used_titles:
        # Differentiate by era if dated claims exist, otherwise clean numeric suffix
        yrs = sorted({int(y) for c in allocated_claims for y in (c.get("event_dates") or []) if str(y).isdigit()})
        if yrs and yrs[0] != yrs[-1]:
            era_cand = f"{cand} ({yrs[0]}–{yrs[-1]})"
            cand = era_cand if era_cand not in used_titles else f"{cand} (Part {chapter_index + 1})"
        else:
            cand = f"{cand} (Part {chapter_index + 1})"
    used_titles.add(cand)
    return cand


def build_researched_documentary_script(
    *,
    topic: str,
    chapter_specs: list[dict[str, Any]],
    evidence_graph: dict[str, Any],
    category: str = "",
    network_status: str = "live_verified",
    allocate_by_supported_duration: bool = False,
    words_per_minute: float | None = None,
    measured_tts_durations_sec: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Generate a coherent, non-encyclopedic, evidence-backed documentary script (30s to 60m).

    - Infers narrative progression dynamically from actual evidence roles and chronology (zero topic hardcoding).
    - Selects a factually grounded, non-encyclopedic opening anchor followed by clear context.
    - Enforces paragraph continuity (zero unresolved chapter/paragraph-opening pronouns or abrupt connectors).
    - Eliminates canned chapter bridges and raw conflict-debug strings.
    - Hits within ±5% of requested duration when sufficient evidence exists via cumulative sentence-boundary budgeting
      and prosody-aware / measured-TTS WPM estimation (zero truncation, zero filler padding).
    """
    structure = select_narrative_structure(topic, category=category)
    all_claims = list(evidence_graph.get("claims") or [])
    supported_claims = [c for c in all_claims if c.get("claim_classification") != "unsupported"]
    unsupported_claims = [c for c in all_claims if c.get("claim_classification") == "unsupported"]

    requested_chapters = max(1, len(chapter_specs))
    target_total_sec = sum(float(ch.get("target_duration_sec") or 30.0) for ch in chapter_specs)

    # Global deduplication across all claims before narrative planning
    unique_claims: list[dict[str, Any]] = []
    global_shingles: list[set[tuple[str, ...]]] = []
    for clm in supported_claims:
        txt = str(clm.get("claim_text") or "").strip()
        if not txt or _is_broken_fragment(txt) or _is_near_duplicate(txt, global_shingles, threshold=0.62):
            continue
        global_shingles.append(_word_shingles(txt, n=5))
        unique_claims.append(clm)

    # Compute both baseline/explicit WPM and prosody-adjusted WPM (do not assume 132 WPM is universally flat)
    sample_blob = " ".join(str(c.get("claim_text") or "") for c in unique_claims[:60])
    _, prosody_wpm = estimate_narration_duration_sec(sample_blob, base_wpm=words_per_minute)
    est_wpm = float(words_per_minute) if (words_per_minute is not None and words_per_minute > 0) else MEASURED_DEFAULT_WPM

    target_total_words = max(30, int(round((target_total_sec / 60.0) * est_wpm)))
    total_avail_words = sum(len(str(c.get("claim_text") or "").split()) for c in unique_claims)
    avail_sec = (total_avail_words / max(1.0, est_wpm)) * 60.0

    if not allocate_by_supported_duration:
        active_specs = list(chapter_specs)
    elif not unique_claims:
        active_specs = [chapter_specs[0]]
    elif avail_sec < target_total_sec * 0.80:
        supported_specs = compute_adaptive_chapter_structure(max(30.0, avail_sec))
        max_substantive_ch = max(1, min(len(supported_specs), len(unique_claims) // 3 or 1))
        if max_substantive_ch < len(supported_specs):
            per_s = max(30.0, avail_sec) / max_substantive_ch
            per_w = max(40, int(round(total_avail_words / max_substantive_ch)))
            active_specs = [
                {
                    **supported_specs[i],
                    "target_duration_sec": round(per_s, 2),
                    "target_words": per_w,
                }
                for i in range(max_substantive_ch)
            ]
        else:
            active_specs = supported_specs
    else:
        active_specs = list(chapter_specs)

    n_ch = len(active_specs)

    # Recompute per-chapter target words proportionally to effective WPM so total target matches target_total_sec
    spec_total_sec = sum(float(s.get("target_duration_sec") or 30.0) for s in active_specs) or max(1.0, target_total_sec)
    chapter_target_words = [
        max(35, int(round((float(s.get("target_duration_sec") or 30.0) / 60.0) * est_wpm)))
        for s in active_specs
    ]

    # Step 1: Select strongest factually grounded, non-encyclopedic opening anchor + orientation
    opening_claims, opening_strategy = _select_opening_claims(unique_claims, topic)
    opening_ids = {str(c.get("claim_id") or "") for c in opening_claims}

    # Step 2: Classify remaining claims into universal narrative roles inferred from actual evidence
    all_years = [int(y) for c in unique_claims for y in (c.get("event_dates") or []) if str(y).isdigit()]
    min_yr = min(all_years) if all_years else None
    max_yr = max(all_years) if all_years else None

    role_buckets: dict[str, list[dict[str, Any]]] = {r: [] for r in _UNIVERSAL_ROLE_ORDER}
    for clm in unique_claims:
        if str(clm.get("claim_id") or "") in opening_ids:
            continue
        role = _classify_claim_narrative_role(clm, min_year=min_yr, max_year=max_yr)
        role_buckets[role].append(clm)

    # Sort claims inside each bucket for natural flow:
    # - In origins_early & development_operation, respect chronological order of event_dates (keeping same-source sentences together)
    # - In other roles, prioritize high-authority / primary / corroborated claims while keeping same-source paragraphs adjacent
    def _sort_bucket(role: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not items:
            return []
        # Group by source_id to preserve intra-source sentence coherence
        by_src: dict[str, list[dict[str, Any]]] = {}
        for c in items:
            sid = str(c.get("source_id") or "EV-000")
            by_src.setdefault(sid, []).append(c)
        for sid in by_src:
            by_src[sid].sort(key=lambda c: int(c.get("source_sentence_index") or 0))

        def _group_key(grp: list[dict[str, Any]]) -> tuple[float, float]:
            if role in ("origins_early", "development_operation"):
                yrs = [int(y) for c in grp for y in (c.get("event_dates") or []) if str(y).isdigit()]
                first_yr = float(min(yrs)) if yrs else 9999.0
                pri_bonus = -0.5 if grp[0].get("source_tier") == "primary" else 0.0
                return (first_yr, pri_bonus)
            # Authority + corroboration + primary priority
            top_auth = max(float(c.get("authority_score") or 0.5) for c in grp)
            top_rel = max(float(c.get("relevance_score") or 0.5) for c in grp)
            has_pri = 1.0 if any(c.get("source_tier") == "primary" for c in grp) else 0.0
            return (-(has_pri * 0.40 + top_auth * 0.35 + top_rel * 0.25), 0.0)

        ordered_groups = sorted(by_src.values(), key=_group_key)
        if role in ("origins_early", "development_operation"):
            # Preserve chronological order across all sources while chunking long secondary runs (>3 sentences)
            # so undated primary insights weave naturally without breaking chronological progression
            dated_grps = [g for g in ordered_groups if any(c.get("event_dates") for c in g)]
            undated_pri = [g for g in ordered_groups if not any(c.get("event_dates") for c in g) and g[0].get("source_tier") == "primary"]
            undated_sec = [g for g in ordered_groups if not any(c.get("event_dates") for c in g) and g[0].get("source_tier") != "primary"]
            merged: list[dict[str, Any]] = []
            upi = 0
            for dg in dated_grps:
                merged.extend(dg[:4])
                if upi < len(undated_pri):
                    merged.extend(undated_pri[upi][:3])
                    upi += 1
                if len(dg) > 4:
                    merged.extend(dg[4:])
            while upi < len(undated_pri):
                merged.extend(undated_pri[upi])
                upi += 1
            for usg in undated_sec:
                merged.extend(usg)
            return merged

        # For non-chronological roles, interleave primary and secondary source chunks (max 3 sents per secondary chunk)
        pri_grps = [g for g in ordered_groups if g[0].get("source_tier") == "primary"]
        sec_chunks: list[list[dict[str, Any]]] = []
        for g in ordered_groups:
            if g[0].get("source_tier") != "primary":
                for k in range(0, len(g), 3):
                    sec_chunks.append(g[k:k + 3])
        merged = []
        pi, si = 0, 0
        while pi < len(pri_grps) or si < len(sec_chunks):
            if pi < len(pri_grps):
                merged.extend(pri_grps[pi])
                pi += 1
            if si < len(sec_chunks):
                merged.extend(sec_chunks[si])
                si += 1
        return merged

    for r in _UNIVERSAL_ROLE_ORDER:
        role_buckets[r] = _sort_bucket(r, role_buckets[r])

    # Build the ordered narrative queue:
    # Opening anchor -> orientation -> origins_early -> structure_mechanism -> development_operation -> evidence_measurement -> tension_crisis_limits -> impact_legacy
    # Reserve impact_legacy claims for the final chapter when n_ch >= 2 so the documentary always concludes cleanly!
    legacy_pool = list(role_buckets["impact_legacy"])
    body_roles = ("orientation", "origins_early", "structure_mechanism", "development_operation", "evidence_measurement", "tension_crisis_limits")
    non_empty_roles = [r for r in body_roles if role_buckets[r]]
    # When verified evidence substantially exceeds target duration, cap each middle role's word share
    # proportionally so the documentary spans its full natural arc (and weaves in primary sources from every role)
    body_target_words = max(80, int(round(target_total_words * (0.86 if (n_ch >= 2 and legacy_pool) else 1.0))))
    role_word_cap = max(140, int(round((body_target_words / max(1, len(non_empty_roles))) * 1.45)))

    body_queue: list[tuple[str, dict[str, Any]]] = []
    overflow_queue: list[tuple[str, dict[str, Any]]] = []
    for c in opening_claims:
        body_queue.append(("orientation", c))
    for r in body_roles:
        r_words = 0
        for c in role_buckets[r]:
            cw = len(str(c.get("claim_text") or "").split())
            if r_words < role_word_cap:
                body_queue.append((r, c))
                r_words += cw
            else:
                overflow_queue.append((r, c))
    # Append overflow at the end as reserve if any earlier bucket was sparse
    body_queue.extend(overflow_queue)

    if n_ch == 1:
        for c in legacy_pool:
            body_queue.append(("impact_legacy", c))
        legacy_pool = []

    # Step 3: Allocate chapters with tight cumulative ±5% word budgeting & paragraph continuity enforcement
    chapters_out: list[dict[str, Any]] = []
    used_claim_ids: set[str] = set()
    used_titles: set[str] = set()
    used_openings: set[str] = set()
    total_words = 0
    supported_chapters = 0
    insufficient_chapters = 0
    cum_target_w = 0
    cum_actual_w = 0
    body_idx = 0
    legacy_idx = 0

    for idx, ch in enumerate(active_specs):
        base_tw = chapter_target_words[idx]
        cum_target_w += base_tw
        # Cumulative carry-over correction keeps total episode duration tightly within ±5%
        carry = cum_target_w - (cum_actual_w + base_tw)
        eff_tw = max(40, int(round(base_tw + carry)))
        eff_tw = max(int(round(base_tw * 0.80)), min(int(round(base_tw * 1.15)), eff_tw))
        max_w = int(round(eff_tw * (1.02 if idx == n_ch - 1 else 1.04)))

        allocated: list[tuple[str, dict[str, Any]]] = []
        alloc_words = 0
        last_src_id: str | None = None
        remaining_chapters = n_ch - idx - 1

        def _can_emit(clm: dict[str, Any], prev_src: str | None, is_ch_open: bool) -> bool:
            txt = str(clm.get("claim_text") or "").strip()
            if not txt:
                return False
            # Avoid repeated topic definitions in later chapters
            if idx > 0 and _is_encyclopedia_definition(txt, topic):
                return False
            unres, _ = _starts_with_unresolved_reference(txt)
            same_src = prev_src is not None and str(clm.get("source_id") or "") == prev_src
            if unres and (is_ch_open or not same_src):
                return False
            if is_ch_open:
                op_sig = " ".join(txt.lower().split()[:4])
                if op_sig in used_openings:
                    return False
            return True

        # On the final chapter, draw first from legacy_pool (if available) to resolve the documentary cleanly
        if idx == n_ch - 1 and legacy_pool:
            # First ensure we have at least one clean legacy/conclusion claim if any exist
            while legacy_idx < len(legacy_pool):
                cand = legacy_pool[legacy_idx]
                legacy_idx += 1
                if str(cand.get("claim_id") or "") in used_claim_ids:
                    continue
                if not _can_emit(cand, last_src_id, is_ch_open=(len(allocated) == 0)):
                    continue
                cw = len(str(cand.get("claim_text") or "").split())
                if allocated and alloc_words + cw > max_w:
                    # Check if stopping now is closer to eff_tw
                    if abs(alloc_words - eff_tw) <= abs((alloc_words + cw) - eff_tw):
                        break
                allocated.append(("impact_legacy", cand))
                used_claim_ids.add(str(cand.get("claim_id") or ""))
                alloc_words += cw
                last_src_id = str(cand.get("source_id") or "")
                if alloc_words >= int(round(eff_tw * 0.96)):
                    break

        # Fill from body_queue (and overflow to legacy_pool if body_queue is exhausted)
        while body_idx < len(body_queue) and alloc_words < max_w:
            remaining_body = len(body_queue) - body_idx + (len(legacy_pool) - legacy_idx)
            if allocated and remaining_chapters > 0 and remaining_body <= remaining_chapters * 2:
                break
            role_c, cand = body_queue[body_idx]
            body_idx += 1
            cid = str(cand.get("claim_id") or "")
            if cid in used_claim_ids:
                continue
            if not _can_emit(cand, last_src_id, is_ch_open=(len(allocated) == 0)):
                continue
            cw = len(str(cand.get("claim_text") or "").split())
            if allocated and alloc_words + cw > max_w:
                # Look ahead up to 5 claims for a clean shorter sentence that lands closer to eff_tw
                if abs(alloc_words - eff_tw) <= 10:
                    body_idx -= 1
                    break
                best_j = -1
                best_diff = abs(alloc_words - eff_tw)
                for j in range(body_idx, min(len(body_queue), body_idx + 6)):
                    _, c2 = body_queue[j]
                    if str(c2.get("claim_id") or "") in used_claim_ids:
                        continue
                    if not _can_emit(c2, last_src_id, is_ch_open=False):
                        continue
                    cw2 = len(str(c2.get("claim_text") or "").split())
                    if alloc_words + cw2 <= max_w and abs((alloc_words + cw2) - eff_tw) < best_diff:
                        best_diff = abs((alloc_words + cw2) - eff_tw)
                        best_j = j
                if best_j >= 0:
                    r2, c2 = body_queue[best_j]
                    allocated.append((r2, c2))
                    used_claim_ids.add(str(c2.get("claim_id") or ""))
                    alloc_words += len(str(c2.get("claim_text") or "").split())
                    last_src_id = str(c2.get("source_id") or "")
                body_idx -= 1
                break
            allocated.append((role_c, cand))
            used_claim_ids.add(cid)
            alloc_words += cw
            last_src_id = str(cand.get("source_id") or "")
            if alloc_words >= eff_tw and (alloc_words - eff_tw) >= -8:
                break

        # If final chapter still needs words and legacy_pool has remaining items, use them
        if idx == n_ch - 1 and alloc_words < int(round(eff_tw * 0.94)):
            while legacy_idx < len(legacy_pool) and alloc_words < max_w:
                cand = legacy_pool[legacy_idx]
                legacy_idx += 1
                cid = str(cand.get("claim_id") or "")
                if cid in used_claim_ids:
                    continue
                if not _can_emit(cand, last_src_id, is_ch_open=(len(allocated) == 0)):
                    continue
                cw = len(str(cand.get("claim_text") or "").split())
                if allocated and alloc_words + cw > max_w:
                    break
                allocated.append(("impact_legacy", cand))
                used_claim_ids.add(cid)
                alloc_words += cw
                last_src_id = str(cand.get("source_id") or "")

        # Also on final chapter, if we ended on a non-legacy claim and legacy_pool still has a concise closing sentence, append if within +4%
        if idx == n_ch - 1 and allocated and allocated[-1][0] != "impact_legacy":
            for cand in legacy_pool[legacy_idx:]:
                cid = str(cand.get("claim_id") or "")
                if cid in used_claim_ids:
                    continue
                if not _can_emit(cand, last_src_id, is_ch_open=False):
                    continue
                cw = len(str(cand.get("claim_text") or "").split())
                if alloc_words + cw <= int(round(eff_tw * 1.045)):
                    allocated.append(("impact_legacy", cand))
                    used_claim_ids.add(cid)
                    alloc_words += cw
                    break

        ch_claim_ids: list[str] = []
        ch_ev_ids: list[str] = []
        ch_source_urls: list[str] = []
        ch_unsupported = 0

        if allocated:
            supported_chapters += 1
            role_counts: dict[str, int] = {}
            for r_c, _ in allocated:
                role_counts[r_c] = role_counts.get(r_c, 0) + 1
            dominant_role = max(role_counts.items(), key=lambda kv: kv[1])[0]
            if idx == n_ch - 1 and "impact_legacy" in role_counts:
                dominant_role = "impact_legacy"

            title = _clean_chapter_title(
                chapter_index=idx,
                total_chapters=n_ch,
                topic=topic,
                dominant_role=dominant_role,
                allocated_claims=[c for _, c in allocated],
                used_titles=used_titles,
            )

            # Group into clean paragraphs when switching sources/sections (preserving narrative flow)
            paragraphs: list[list[str]] = []
            cur_para: list[str] = []
            prev_sid: str | None = None
            for _r, clm in allocated:
                sent = str(clm.get("claim_text") or "").strip()
                sid = str(clm.get("source_id") or "")
                if cur_para and prev_sid is not None and sid != prev_sid and len(" ".join(cur_para).split()) >= 55:
                    paragraphs.append(cur_para)
                    cur_para = []
                cur_para.append(sent)
                prev_sid = sid
                cid = str(clm.get("claim_id") or "")
                surl = str(clm.get("source_url") or "")
                if cid:
                    ch_claim_ids.append(cid)
                if sid and sid not in ch_ev_ids:
                    ch_ev_ids.append(sid)
                if surl and surl not in ch_source_urls:
                    ch_source_urls.append(surl)
            if cur_para:
                paragraphs.append(cur_para)

            narration = "\n\n".join(" ".join(p) for p in paragraphs).strip()
            op_sig = " ".join(narration.lower().split()[:4])
            if op_sig:
                used_openings.add(op_sig)
            ch_status = "supported"
        else:
            insufficient_chapters += 1
            ch_unsupported = 1
            acts_list = structure.get("acts") or []
            act_label = acts_list[idx % len(acts_list)][1] if acts_list else _ROLE_LABELS.get(_UNIVERSAL_ROLE_ORDER[min(idx, len(_UNIVERSAL_ROLE_ORDER) - 1)], "Segment")
            dominant_role = _UNIVERSAL_ROLE_ORDER[min(idx, len(_UNIVERSAL_ROLE_ORDER) - 1)]
            title = f"{act_label} (Insufficient Evidence)"
            if title in used_titles:
                title = f"{act_label} — Part {idx + 1} (Insufficient Evidence)"
            used_titles.add(title)
            if network_status in ("offline_disabled", "network_unavailable"):
                narration = (
                    f"Offline mode ({ch['chapter_id']}): no verified external records were retrieved for {topic}. "
                    f"No facts, dates, or statistics are invented to fill the requested runtime."
                )
            else:
                narration = (
                    f"Retrieved public sources did not yield additional verified claims for {act_label.lower()} ({ch['chapter_id']}) on {topic}, "
                    f"so this segment remains unpadded."
                )
            if unsupported_claims:
                ch_claim_ids.append(str(unsupported_claims[0].get("claim_id") or "CLM-001"))
            ch_status = "insufficient_evidence"

        wc = len(narration.split())
        total_words += wc
        cum_actual_w += wc
        ch_meas = (measured_tts_durations_sec or {}).get(str(ch["chapter_id"]))
        ch_est_sec, ch_wpm = estimate_narration_duration_sec(
            narration,
            base_wpm=est_wpm if ch_meas is None else None,
            measured_duration_sec=ch_meas,
        )
        ch_prosody_sec, ch_prosody_wpm = estimate_narration_duration_sec(
            narration,
            base_wpm=words_per_minute,
            measured_duration_sec=ch_meas,
        )

        chapters_out.append({
            "chapter_id": ch["chapter_id"],
            "title": title,
            "act_key": dominant_role,
            "mood": ch["mood"],
            "status": ch_status,
            "target_duration_sec": ch["target_duration_sec"],
            "target_words": base_tw,
            "word_count": wc,
            "estimated_duration_sec": ch_est_sec,
            "prosody_estimated_duration_sec": ch_prosody_sec,
            "measured_duration_sec": round(float(ch_meas), 2) if ch_meas is not None else None,
            "effective_wpm": ch_wpm,
            "prosody_effective_wpm": ch_prosody_wpm,
            "narration": narration,
            "evidence_ids": ch_ev_ids or ["EV-000"],
            "claim_ids": ch_claim_ids,
            "source_urls": ch_source_urls,
            "unsupported_claims_count": ch_unsupported,
            "visual_queries": [
                f"{topic} {title}".strip(),
                f"{topic} archival diagram".strip(),
            ],
        })

    all_emitted_sents: list[str] = []
    for c in chapters_out:
        all_emitted_sents.extend(_split_clean_sentences(c["narration"]))
    dup_sents = len(all_emitted_sents) - len({s.lower() for s in all_emitted_sents})

    supported_words = sum(c["word_count"] for c in chapters_out if c["status"] == "supported")
    supported_est_sec = round((supported_words / max(1.0, est_wpm)) * 60.0, 2) if not measured_tts_durations_sec else round(sum(float(c["estimated_duration_sec"]) for c in chapters_out if c["status"] == "supported"), 2)
    est_total_sec = round((total_words / max(1.0, est_wpm)) * 60.0, 2) if not measured_tts_durations_sec else round(sum(float(c["estimated_duration_sec"]) for c in chapters_out), 2)
    prosody_total_sec = round(sum(float(c.get("prosody_estimated_duration_sec") or c["estimated_duration_sec"]) for c in chapters_out if c["status"] == "supported"), 2)
    meas_vals = [float(c["measured_duration_sec"]) for c in chapters_out if c.get("measured_duration_sec") is not None]
    measured_total_sec = round(sum(meas_vals), 2) if len(meas_vals) == len(chapters_out) and meas_vals else None
    effective_total_wpm = round((total_words / (est_total_sec / 60.0)), 2) if est_total_sec > 0 else est_wpm

    duration_shortfall_sec = round(max(0.0, target_total_sec - supported_est_sec), 2)
    duration_error_pct = round(((supported_est_sec - target_total_sec) / max(1.0, target_total_sec)) * 100.0, 2)
    within_5pct = bool(supported_chapters > 0 and abs(duration_error_pct) <= 5.0)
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
            f"Cached offline research supports ~{supported_est_sec:.1f}s ({supported_words} words across {len(chapters_out)} chapters), "
            f"falling {duration_shortfall_sec:.1f}s short of the {target_total_sec:.0f}s target."
        )
    else:
        duration_status = "live_source_depth_insufficient"
        shortfall_reason = (
            f"Retrieved public sources yield {supported_words} unique verified words (~{supported_est_sec:.1f}s across {len(chapters_out)} chapters at {effective_total_wpm:.1f} WPM), "
            f"short of the {target_total_sec:.0f}s target by {duration_shortfall_sec:.1f}s. "
            f"Chapters were capped to supported duration rather than emitting thin placeholder chapters."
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

    result = {
        "topic": topic,
        "category": category,
        "narrative_structure": structure["structure_name"],
        "opening_strategy": opening_strategy,
        "chapters": chapters_out,
        "metrics": {
            "word_count": total_words,
            "supported_word_count": supported_words,
            "target_words": target_total_words,
            "effective_wpm": effective_total_wpm,
            "prosody_effective_wpm": prosody_wpm,
            "estimated_duration_sec": est_total_sec,
            "prosody_estimated_duration_sec": prosody_total_sec,
            "measured_duration_sec": measured_total_sec,
            "supported_estimated_duration_sec": supported_est_sec,
            "target_duration_sec": round(target_total_sec, 2),
            "duration_error_pct": duration_error_pct,
            "within_5pct_tolerance": within_5pct,
            "requested_chapters": requested_chapters,
            "allocated_chapters": len(chapters_out),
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
    result["quality_evaluation"] = evaluate_documentary_quality(result, evidence_graph)
    return result


def evaluate_documentary_quality(
    script_result: dict[str, Any],
    evidence_graph: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic, evidence-backed documentary quality evaluation across editorial,
    coherence, source-balance, corroboration, causal grounding, readability, and duration accuracy.
    """
    topic = str(script_result.get("topic") or "")
    chapters = list(script_result.get("chapters") or [])
    metrics = dict(script_result.get("metrics") or {})
    full_text = " ".join(str(c.get("narration") or "") for c in chapters)
    full_low = full_text.lower()

    # Claim lookup for evidence-backed scoring
    claims_by_id = {str(c.get("claim_id") or ""): c for c in (evidence_graph.get("claims") or [])}
    excerpts_low = " ".join(
        str(c.get("evidence_excerpt") or "").lower()
        for c in (evidence_graph.get("claims") or [])
        if c.get("claim_classification") != "unsupported"
    )

    # 1. Formulaic transitions & canned bridges
    ch_openings_low = [str(c.get("narration") or "").lower()[:90] for c in chapters]
    formulaic_hits = [
        ph for ph in _FORMULAIC_PHRASES
        if (any(op.startswith(ph) for op in ch_openings_low) if ph == "turning to " else (ph in full_low))
    ]
    canned_bridges = [
        "those developments left consequences that outlasted the immediate moment",
        "retrieved accounts diverge here:",
    ]
    canned_bridge_hits = [cb for cb in canned_bridges if cb in full_low]

    # 2. Repeated narrative openings (first 4 words of each chapter)
    openings = [" ".join(str(c.get("narration") or "").lower().split()[:4]) for c in chapters if c.get("narration")]
    repeated_openings = len(openings) - len(set(openings))

    # 3. Unsupported dramatic claims
    sensational_hits = [ph for ph in _SENSATIONAL_PHRASES if ph in full_low and ph not in excerpts_low]

    # 4. Repeated information
    dup_sents = int(metrics.get("duplicate_sentences") or 0)

    # 5. Chapter progression & chronological continuity
    target_sec = float(metrics.get("target_duration_sec") or 0.0)
    thin_chapters = [
        c["chapter_id"]
        for c in chapters
        if c.get("status") == "supported" and target_sec >= 180.0 and int(c.get("word_count") or 0) < 55
    ]
    titles = [str(c.get("title") or "") for c in chapters]
    dup_titles = len(titles) - len(set(titles))

    # Check chronological inversions across origins/development chapters
    chron_inversions = 0
    prev_med_yr: float | None = None
    for ch in chapters:
        if ch.get("act_key") in ("origins_early", "development_operation"):
            yrs = _extract_years(str(ch.get("narration") or ""))
            if yrs:
                med_yr = sorted(yrs)[len(yrs) // 2]
                if prev_med_yr is not None and med_yr < prev_med_yr - 40:
                    chron_inversions += 1
                prev_med_yr = float(med_yr)

    # 6. Opening strength (encyclopedia-style definition check on sentence #1)
    first_ch_text = str(chapters[0].get("narration") or "") if chapters else ""
    first_sents = _split_clean_sentences(first_ch_text)
    opening_sent = first_sents[0] if first_sents else ""
    starts_with_def = _is_encyclopedia_definition(opening_sent, topic)
    unres_open, _ = _starts_with_unresolved_reference(opening_sent)
    opening_score = 1.0
    if not opening_sent:
        opening_score = 0.0
    else:
        if starts_with_def:
            opening_score -= 0.45
        if unres_open:
            opening_score -= 0.35
        if len(opening_sent.split()) < 10:
            opening_score -= 0.20
    opening_score = round(max(0.0, opening_score), 3)

    # 7. Paragraph continuity & dangling sentences
    unresolved_pronouns = 0
    abrupt_connectors = 0
    continuity_examples: list[str] = []
    dangling_examples: list[str] = []

    for ch in chapters:
        narr = str(ch.get("narration") or "").strip()
        if not narr:
            continue
        paras = [p.strip() for p in re.split(r"\n{2,}", narr) if p.strip()]
        for p_idx, para in enumerate(paras):
            prot_p = _ABBREV_PATTERN.sub(lambda m: m.group(0).replace(".", "\x00"), para)
            prot_p = re.sub(r"\b([A-Z])\.(?=\s+[A-Z])", lambda m: m.group(1) + "\x00", prot_p)
            p_sents = [s.replace("\x00", ".") for s in re.split(r"(?<=[.!?])\s+", prot_p)]
            first_p = p_sents[0].strip() if p_sents else ""
            if first_p:
                is_unres, kind = _starts_with_unresolved_reference(first_p)
                if is_unres:
                    if kind == "pronoun":
                        unresolved_pronouns += 1
                    else:
                        abrupt_connectors += 1
                    if len(continuity_examples) < 5:
                        continuity_examples.append(f"{ch.get('chapter_id')}: {first_p[:90]}")
            for raw_s in p_sents:
                rs = raw_s.strip()
                if not rs:
                    continue
                if (
                    rs.count("(") != rs.count(")")
                    or rs.count("[") != rs.count("]")
                    or bool(re.match(r"^[A-Z][a-z]{2,18},\s+(?:and|but|or|yet)\s+", rs))
                    or bool(re.search(r"\(\s*(?:e\.g|i\.e|see|cf)\.?\.?$", rs, flags=re.I))
                    or (len(rs.split()) < 5 and len(p_sents) > 1)
                ):
                    if len(dangling_examples) < 6:
                        dangling_examples.append(f"{ch.get('chapter_id')}: {rs[:90]}")

    dangling_count = len(dangling_examples)

    # 8. Encyclopedia-style overuse
    all_sents = _split_clean_sentences(full_text)
    def_sents = [s for s in all_sents if _is_encyclopedia_definition(s, topic)]
    def_ratio = round(len(def_sents) / max(1, len(all_sents)), 4)
    foreign_paren_cnt = len(re.findall(
        r"\(\s*(?:Spanish|French|German|Italian|Portuguese|Latin|Greek|Quechua|Arabic|Chinese|Japanese|Russian)\s*:",
        full_text,
        flags=re.I,
    ))
    enc_score = round(max(0.0, 1.0 - (0.35 if starts_with_def else 0.0) - min(0.45, def_ratio * 2.5) - min(0.20, foreign_paren_cnt * 0.10)), 3)

    # 9. Source diversity & actual script-level source concentration
    distinct_hosts = list(evidence_graph.get("distinct_hosts") or [])
    distinct_providers = list(evidence_graph.get("distinct_providers") or [])
    primary_cnt = int(evidence_graph.get("primary_sources_count") or 0)
    total_src = int(evidence_graph.get("sources_count") or 0)

    script_host_words: dict[str, int] = {}
    script_pri_words = 0
    script_sec_words = 0
    script_corrob_claims = 0
    script_total_claims = 0
    for ch in chapters:
        for cid in (ch.get("claim_ids") or []):
            clm = claims_by_id.get(str(cid))
            if not clm or clm.get("claim_classification") == "unsupported":
                continue
            script_total_claims += 1
            w = len(str(clm.get("claim_text") or "").split())
            h = str(clm.get("source_host") or "unknown")
            script_host_words[h] = script_host_words.get(h, 0) + w
            if clm.get("source_tier") == "primary":
                script_pri_words += w
            else:
                script_sec_words += w
            if int(clm.get("independent_corroboration_count") or 0) >= 1 or clm.get("source_tier") == "primary":
                script_corrob_claims += 1

    tot_sw = max(1, sum(script_host_words.values()))
    script_host_shares = {
        h: round(w / tot_sw, 4)
        for h, w in sorted(script_host_words.items(), key=lambda kv: kv[1], reverse=True)
    }
    top_host = next(iter(script_host_shares.keys()), "")
    top_host_share = script_host_shares.get(top_host, 0.0)
    wiki_share = script_host_shares.get("en.wikipedia.org", 0.0)
    script_hhi = round(sum(sh * sh for sh in script_host_shares.values()), 4) if script_host_shares else 0.0
    pri_word_share = round(script_pri_words / tot_sw, 4) if script_total_claims else 0.0
    sec_word_share = round(script_sec_words / tot_sw, 4) if script_total_claims else 0.0

    # 10. Unsupported causal claims check (every causal sentence in narration must be grounded in verified evidence excerpts)
    unsupported_causal: list[str] = []
    for s in all_sents:
        sl = f" {s.lower()} "
        if any(cm in sl for cm in _CAUSAL_MARKERS):
            # Check significant token overlap against verified evidence excerpts
            stoks = _significant_tokens(s)
            if stoks:
                matched = sum(1 for t in stoks if t in excerpts_low) / len(stoks)
                if matched < 0.65:
                    unsupported_causal.append(s[:100])

    # 11. Readability & clarity
    has_ipa = bool(re.search(r"\[[^\]]*[ˈˌɑɒæəɛɜɪɔʊʌθðʃʒŋɲɾɹɫ][^\]]*\]", full_text))
    has_wiki_markup = bool(re.search(r"={2,6}\s*[^=\n]+?\s*={2,6}|\[\d+\]", full_text))
    has_debug_repr = bool(re.search(r"\['[^']+'\s*,", full_text)) or ("gap=" in full_text)
    avg_sent_len = round(sum(len(s.split()) for s in all_sents) / max(1, len(all_sents)), 1) if all_sents else 0.0
    all_words = full_text.split()
    avg_word_len = round(sum(len(re.sub(r"[^A-Za-z]", "", w)) for w in all_words) / max(1, len(all_words)), 2) if all_words else 0.0
    long_sent_ratio = round(sum(1 for s in all_sents if len(s.split()) > 38) / max(1, len(all_sents)), 3) if all_sents else 0.0
    # Unexplained acronyms (3-5 uppercase letters appearing without an expansion in parentheses earlier)
    acronyms = set(re.findall(r"\b[A-Z]{3,5}\b", full_text))
    common_ok = {"USA", "DNA", "RNA", "NASA", "BBC", "UNESCO", "WHO", "GDP", "IMF", "BCE", "UTC", "FPS", "HIV", "COVID", "IEEE", "CERN"}
    unexplained_acronyms = [
        ac for ac in sorted(acronyms - common_ok)
        if f"({ac})" not in full_text and f"({ac}s)" not in full_text
    ]

    readability_score = round(
        max(
            0.0,
            1.0
            - (0.30 if has_ipa else 0.0)
            - (0.30 if has_wiki_markup else 0.0)
            - (0.30 if has_debug_repr else 0.0)
            - min(0.25, long_sent_ratio * 0.6)
            - min(0.15, max(0, len(unexplained_acronyms) - 3) * 0.03),
        ),
        3,
    )

    # Composite narrative coherence score
    continuity_pen = min(0.35, (unresolved_pronouns + abrupt_connectors) * 0.07)
    dangling_pen = min(0.30, dangling_count * 0.10)
    chron_pen = min(0.20, chron_inversions * 0.10)
    prog_pen = min(0.20, (len(thin_chapters) + dup_titles + len(canned_bridge_hits)) * 0.08)
    coherence_score = round(max(0.0, 1.0 - continuity_pen - dangling_pen - chron_pen - prog_pen), 3)

    eg_sum = evidence_graph.get("summary") or {}
    supported_claims = int(eg_sum.get("supported_claims") or 0)

    passed = (
        len(formulaic_hits) == 0
        and len(canned_bridge_hits) == 0
        and repeated_openings == 0
        and len(sensational_hits) == 0
        and dup_sents == 0
        and len(thin_chapters) == 0
        and dup_titles == 0
        and dangling_count == 0
        and len(unsupported_causal) == 0
        and not has_ipa
        and not has_wiki_markup
        and not has_debug_repr
    )

    return {
        "editorial_gate_passed": passed,
        "formulaic_transitions": {"count": len(formulaic_hits), "matches": formulaic_hits},
        "repeated_openings_count": repeated_openings,
        "unsupported_dramatic_claims": {"count": len(sensational_hits), "matches": sensational_hits},
        "repeated_information_count": dup_sents,
        "weak_chapter_progression": {
            "thin_supported_chapters": thin_chapters,
            "duplicate_titles_count": dup_titles,
        },
        "narrative_coherence": {
            "score": coherence_score,
            "chronological_inversions": chron_inversions,
            "canned_bridge_count": len(canned_bridge_hits),
        },
        "opening_strength": {
            "score": opening_score,
            "starts_with_encyclopedia_definition": starts_with_def,
            "opening_strategy": str(script_result.get("opening_strategy") or "unknown"),
            "opening_sentence": opening_sent[:180],
        },
        "chapter_progression": {
            "score": round(max(0.0, 1.0 - prog_pen - chron_pen), 3),
            "thin_supported_chapters": thin_chapters,
            "duplicate_titles_count": dup_titles,
            "canned_bridge_count": len(canned_bridge_hits),
            "chronological_order_ok": chron_inversions == 0,
        },
        "paragraph_continuity": {
            "score": round(max(0.0, 1.0 - continuity_pen), 3),
            "unresolved_pronoun_openings_count": unresolved_pronouns,
            "abrupt_connector_openings_count": abrupt_connectors,
            "examples": continuity_examples,
        },
        "dangling_sentences": {
            "count": dangling_count,
            "examples": dangling_examples,
        },
        "encyclopedia_style_overuse": {
            "score": enc_score,
            "definition_sentence_count": len(def_sents),
            "definition_sentence_ratio": def_ratio,
            "foreign_parenthetical_count": foreign_paren_cnt,
        },
        "source_diversity": {
            "distinct_hosts_count": len(distinct_hosts),
            "distinct_hosts": distinct_hosts,
            "distinct_providers": distinct_providers,
            "primary_sources_count": primary_cnt,
            "total_unique_sources": total_src,
        },
        "source_concentration": {
            "script_wikipedia_word_share": wiki_share,
            "script_top_host": top_host,
            "script_top_host_word_share": top_host_share,
            "script_primary_word_share": pri_word_share,
            "script_secondary_word_share": sec_word_share,
            "script_host_hhi": script_hhi,
            "script_host_word_shares": script_host_shares,
        },
        "independent_corroboration": {
            "corroborated_or_primary_claims_in_script": script_corrob_claims,
            "script_total_claims": script_total_claims,
            "corroborated_or_primary_ratio_in_script": round(script_corrob_claims / max(1, script_total_claims), 3) if script_total_claims else 0.0,
            "distinct_hosts_in_script": len(script_host_words),
        },
        "unsupported_causal_claims": {
            "count": len(unsupported_causal),
            "matches": unsupported_causal[:6],
        },
        "evidence_depth": {
            "supported_claims": supported_claims,
            "corroborated_or_primary_claims": int(eg_sum.get("corroborated_or_primary_claims") or 0),
            "evidence_coverage_ratio": float(eg_sum.get("evidence_coverage_ratio") or 0.0),
        },
        "narration_readability": {
            "has_ipa_artifacts": has_ipa,
            "has_wiki_markup_artifacts": has_wiki_markup,
            "has_debug_repr_artifacts": has_debug_repr,
            "average_sentence_words": avg_sent_len,
            "average_word_length": avg_word_len,
            "long_sentence_ratio": long_sent_ratio,
            "unexplained_acronym_count": len(unexplained_acronyms),
            "score": readability_score,
        },
        "duration_accuracy": {
            "target_duration_sec": float(metrics.get("target_duration_sec") or 0.0),
            "supported_estimated_duration_sec": float(metrics.get("supported_estimated_duration_sec") or 0.0),
            "measured_duration_sec": metrics.get("measured_duration_sec"),
            "effective_wpm": float(metrics.get("effective_wpm") or MEASURED_DEFAULT_WPM),
            "duration_shortfall_sec": float(metrics.get("duration_shortfall_sec") or 0.0),
            "duration_error_pct": float(metrics.get("duration_error_pct") or 0.0),
            "within_5pct_tolerance": bool(metrics.get("within_5pct_tolerance")),
            "duration_supported": bool(metrics.get("duration_supported")),
            "duration_status": str(metrics.get("duration_status") or ""),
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
    """Classify shot visual evidence into one of 4 honest provenance classes."""
    has_supported_claim = any(
        str(c.get("claim_classification") or "") != "unsupported"
        for c in (supporting_claims or [])
    )
    has_scientific_source = any(
        str(c.get("source_type") or "") in ("scientific_publication", "scientific_fulltext", "institutional_record", "institutional_dataset")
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


# --- Phase 4.8: Specialist Domain Knowledge Selection (Reusing gather_public_research Evidence Graph) ---
_DOMAIN_SOURCE_AUTHORITY: dict[str, tuple[str, ...]] = {
    "space": ("arxiv", "nasa", "wikipedia", "openalex", "crossref"),
    "science": ("arxiv", "europepmc", "openalex", "crossref", "wikipedia"),
    "biology": ("europepmc", "openalex", "crossref", "wikipedia"),
    "engineering": ("arxiv", "openalex", "crossref", "wikipedia", "internet_archive"),
    "technology": ("arxiv", "openalex", "crossref", "wikipedia"),
    "history": ("wikisource", "internet_archive", "wikipedia", "crossref", "openalex"),
    "geography": ("wikipedia", "internet_archive", "openalex", "crossref"),
    "economics": ("openalex", "crossref", "wikipedia", "internet_archive"),
}


def select_specialist_domain_knowledge(
    topic: str,
    category: str,
    research_bundle: dict[str, Any],
) -> dict[str, Any]:
    """Select authoritative specialist domain knowledge from an existing research bundle.

    Reuses `gather_public_research()` sources without creating a duplicate research engine.
    Ranks retrieved sources by domain-appropriate authority and extracts grounded entities,
    mechanisms, and visual/audio domain vocabulary for downstream directors.
    """
    cat_key = str(category or "").lower().strip()
    low_topic = str(topic or "").lower()

    # Phase 4.8 R5: Word-boundary, context-aware multi-signal domain scoring
    # (avoids brittle substring waterfalls and ambiguous single-word hijacks like "trade" or "ai").
    _STRONG_SIGNALS: dict[str, tuple[str, ...]] = {
        "space": (
            r"\bplanets?\b", r"\bstars?\b", r"\bpulsars?\b", r"\borbits?\b", r"\borbital\b",
            r"\bgalax(?:y|ies)\b", r"\bblack\s+holes?\b", r"\bnebula(?:e|s)?\b", r"\bnasa\b",
            r"\bspacecraft\b", r"\bastronomy\b", r"\bastrophysics\b", r"\bcosmology\b", r"\btelescopes?\b",
            r"\bneutron\s+stars?\b", r"\bexoplanets?\b", r"\bspace\s+science\b",
        ),
        "biology": (
            r"\bcells?\b", r"\bcellular\b", r"\bdna\b", r"\brna\b", r"\bcrispr\b", r"\bgenes?\b",
            r"\bgenetic(?:s|ally)?\b", r"\bproteins?\b", r"\benzymes?\b", r"\bvirus(?:es)?\b",
            r"\bbacteria\b", r"\bspecies\b", r"\bbiology\b", r"\bbiological\b", r"\bgenomes?\b",
            r"\bneurons?\b", r"\bmicrobes?\b", r"\bimmun(?:e|ity)\b",
        ),
        "engineering": (
            r"\bengines?\b", r"\bbridges?\b", r"\bturbines?\b", r"\breactors?\b", r"\bgears?\b",
            r"\bmechanics\b", r"\bmechanical\b", r"\bstructural\b", r"\baerodynamic(?:s)?\b",
            r"\bhydraulic(?:s)?\b", r"\btunnels?\b", r"\baqueducts?\b", r"\bcivil\s+engineers?\b",
            r"\bengineering\b", r"\bsubmarine\s+(?:fiber-optic\s+)?cables?\b", r"\bmetallurgy\b",
        ),
        "technology": (
            r"\bmicrochips?\b", r"\bchips?\b", r"\btransistors?\b", r"\bfinfet\b", r"\bsemiconductors?\b",
            r"\balgorithms?\b", r"\bsoftware\b", r"\bcomputing\b", r"\bcomputers?\b", r"\binternet\b",
            r"\bfiber[- ]optics?\b", r"\bartificial\s+intelligence\b", r"\bai\b", r"\bprocessors?\b",
            r"\bcryptography\b", r"\btelegraphs?\b", r"\blogic\s+gates?\b", r"\btechnology\b",
        ),
        "economics": (
            r"\binflation\b", r"\bgdp\b", r"\bmonetary\s+policy\b", r"\bcentral\s+banks?\b",
            r"\btariffs?\b", r"\bsupply\s+chains?\b", r"\bexchange\s+rates?\b", r"\bfiscal\s+policy\b",
            r"\bliquidity\s+swaps?\b", r"\bcurrency\s+markets?\b", r"\bmacroeconomics?\b",
            r"\beconomics?\b", r"\beconom(?:y|ies)\b", r"\brecessions?\b", r"\binterest\s+rates?\b",
            r"\binternational\s+trade\b", r"\bfree\s+trade\b",
        ),
        "geography": (
            r"\btectonic(?:s)?\b", r"\brivers?\b", r"\bgorges?\b", r"\bmountains?\b",
            r"\bcontinents?\b", r"\bislands?\b", r"\barchipelagos?\b", r"\bglaciers?\b",
            r"\bwatersheds?\b", r"\bdeserts?\b", r"\bocean\s+currents?\b", r"\bbathymetry\b",
            r"\bcartography\b", r"\bgeography\b", r"\bgeographic(?:al)?\b",
        ),
        "history": (
            r"\btreat(?:y|ies)\b", r"\bempires?\b", r"\bdynast(?:y|ies)\b", r"\bkingdoms?\b",
            r"\bmedieval\b", r"\bancient\b", r"\bcentur(?:y|ies)\b", r"\bcolonial\b",
            r"\bguilds?\b", r"\bleagues?\b", r"\bcharters?\b", r"\bsovereignty\b",
            r"\brenaissance\b", r"\bvictorian\b", r"\bfeudal\b", r"\brevolutions?\b",
            r"\bmaritime\s+(?:trade\s+)?law\b", r"\btrade\s+law\b", r"\bhistorical\b",
            r"\bhistory\b", r"\broman\b", r"\bott?oman\b", r"\bbyzantine\b",
        ),
        "mystery": (
            r"\bmyster(?:y|ies)\b", r"\bunsolved\b", r"\bdisappearance\b", r"\bvanished\b",
            r"\bconspiracy\b", r"\bcipher\b",
        ),
    }
    _SECONDARY_SIGNALS: dict[str, tuple[str, ...]] = {
        "economics": (r"\btrade\b", r"\bbanks?\b", r"\bmarkets?\b", r"\bcurrenc(?:y|ies)\b", r"\bfinanc(?:e|ed|ing)\b"),
        "geography": (r"\boceans?\b", r"\bborders?\b", r"\bmaps?\b", r"\bcoasts?\b", r"\bseas?\b"),
        "engineering": (r"\bcables?\b", r"\bbuilders?\b", r"\bconstruction\b", r"\bpressure\b"),
        "technology": (r"\bnetworks?\b", r"\bsignals?\b", r"\binvented\b", r"\bdigital\b"),
        "history": (r"\blaw\b", r"\bmaritime\b", r"\bmerchant(?:s)?\b", r"\bchronicle\b", r"\brepublic\b"),
    }
    _PROVIDER_BOOST: dict[str, str] = {
        "nasa": "space", "arxiv": "space",
        "pubmed": "biology", "ncbi": "biology",
        "loc": "history", "archive_org": "history", "europeana": "history",
        "worldbank": "economics", "imf": "economics", "fred": "economics",
        "noaa": "geography", "usgs": "geography",
        "ieee": "engineering",
    }

    scores: dict[str, float] = {d: 0.0 for d in _STRONG_SIGNALS}
    matched_signals: dict[str, list[str]] = {d: [] for d in _STRONG_SIGNALS}

    for dom, patterns in _STRONG_SIGNALS.items():
        for pat in patterns:
            m = re.search(pat, low_topic)
            if m:
                scores[dom] += 3.0
                matched_signals[dom].append(m.group(0))

    for dom, patterns in _SECONDARY_SIGNALS.items():
        for pat in patterns:
            m = re.search(pat, low_topic)
            if m:
                scores[dom] += 1.0
                matched_signals[dom].append(f"secondary:{m.group(0)}")

    # Historical year / era detector (e.g., 1489, 1648, 500 BCE -> historical context signal, weight +2.0)
    if re.search(r"\b(?:1[0-8]\d{2}|19[0-7]\d|\d{1,4}\s*(?:bce|bc|ce|ad))\b", low_topic):
        scores["history"] += 2.0
        matched_signals["history"].append("historical_era_year")

    # Caller-provided category acts as a framing prior (+1.5) without blindly overriding stronger multi-signal context
    if cat_key in scores:
        scores[cat_key] += 2.5
        matched_signals[cat_key].append(f"category_prior:{cat_key}")

    raw_sources = list(research_bundle.get("sources") or [])
    _MAX_PROVIDER_BOOST_PER_DOMAIN = 0.75
    provider_boost_applied: dict[str, float] = {d: 0.0 for d in scores}
    seen_providers: set[str] = set()
    for src in raw_sources:
        if isinstance(src, dict):
            prov = str(src.get("provider") or src.get("source_type") or "").lower().strip()
            if not prov or prov in seen_providers:
                continue
            seen_providers.add(prov)
            boosted = _PROVIDER_BOOST.get(prov)
            if boosted in scores:
                rem = _MAX_PROVIDER_BOOST_PER_DOMAIN - provider_boost_applied[boosted]
                if rem > 0.0:
                    delta = min(0.5, rem)
                    scores[boosted] += delta
                    provider_boost_applied[boosted] += delta
                    matched_signals[boosted].append(f"provider_boost:{prov}(+{delta:.2f})")

    best_domain, best_score = max(scores.items(), key=lambda kv: (kv[1], 1 if kv[0] == cat_key else 0))
    if best_score > 0.0:
        domain = best_domain
    else:
        domain = cat_key if cat_key in _DOMAIN_SOURCE_AUTHORITY else "history"

    priority = _DOMAIN_SOURCE_AUTHORITY.get(domain, ("wikipedia", "openalex", "crossref"))

    def _rank_key(src: dict[str, Any]) -> tuple[int, int]:
        prov = str(src.get("provider") or src.get("source_type") or "").lower()
        p_idx = priority.index(prov) if prov in priority else len(priority)
        text_len = len(str(src.get("text") or src.get("summary") or ""))
        return (p_idx, -text_len)

    ranked = sorted([s for s in raw_sources if isinstance(s, dict)], key=_rank_key)
    _DOMAIN_CREATIVE_PROFILES: dict[str, dict[str, Any]] = {
        "space": {
            "preferred_treatments": ["cinematic_mechanism_simulation", "scale_comparison_graphic", "cinematic_environment_scene"],
            "visual_metaphor": "orbital_scale_and_physical_field",
            "camera_posture": "slow_cosmic_drift_wide_to_telephoto",
            "accuracy_constraints": [
                "Never use Earth political maps for astronomical/orbital phenomena.",
                "Preserve physically grounded scale ratios and orbital mechanics.",
            ],
        },
        "biology": {
            "preferred_treatments": ["cinematic_mechanism_simulation", "exploded_diagram", "causal_sequence_scene"],
            "visual_metaphor": "cellular_cross_section_and_pathway",
            "camera_posture": "macro_precision_tracking",
            "accuracy_constraints": [
                "Depict biological processes as grounded causal pathways without invented anatomy.",
                "Distinguish illustrative molecular diagrams from microscopy photography.",
            ],
        },
        "engineering": {
            "preferred_treatments": ["exploded_diagram", "cinematic_mechanism_simulation", "causal_sequence_scene"],
            "visual_metaphor": "cutaway_system_and_signal_flow",
            "camera_posture": "technical_dolly_and_orbit_inspection",
            "accuracy_constraints": [
                "Show functional input-process-output mechanics rather than decorative icons.",
                "Preserve verified tolerances, materials, and physical causality.",
            ],
        },
        "technology": {
            "preferred_treatments": ["exploded_diagram", "causal_sequence_scene", "cinematic_mechanism_simulation"],
            "visual_metaphor": "layered_architecture_and_data_flow",
            "camera_posture": "clean_axial_tracking_and_reveal",
            "accuracy_constraints": [
                "Represent computing and network layers accurately without generic sci-fi filler.",
                "Ground throughput, latency, or architectural specs in retrieved sources only.",
            ],
        },
        "economics": {
            "preferred_treatments": ["data_metric_chart", "comparative_split_graphic", "cause_effect_flow"],
            "visual_metaphor": "quantitative_flow_and_incentive_comparison",
            "camera_posture": "measured_editorial_frame_and_slow_push",
            "accuracy_constraints": [
                "Never fabricate chart values or percentages absent from retrieved evidence.",
                "Use comparative or causal flows when fewer than two verified numeric metrics exist.",
            ],
        },
        "geography": {
            "preferred_treatments": ["evolving_historical_map", "real_geo_map", "cinematic_environment_scene"],
            "visual_metaphor": "spatial_corridor_and_terrain_relief",
            "camera_posture": "aerial_cartographic_survey",
            "accuracy_constraints": [
                "Anchor map focus strictly to the verified geographic region mentioned in narration.",
                "Do not fall back to an unresolved world map when a specific region is named.",
            ],
        },
        "history": {
            "preferred_treatments": ["archival_evidence_plate", "evolving_historical_map", "timeline_progression"],
            "visual_metaphor": "primary_dossier_and_chronological_context",
            "camera_posture": "contemplative_archival_inspection",
            "accuracy_constraints": [
                "Prioritize primary archival evidence and period-accurate context.",
                "Disclose any non-archival reconstruction explicitly and avoid anachronisms.",
            ],
        },
        "mystery": {
            "preferred_treatments": ["archival_evidence_plate", "causal_sequence_scene", "cinematic_environment_scene"],
            "visual_metaphor": "investigative_evidence_board_and_clue_chain",
            "camera_posture": "deliberate_investigative_push",
            "accuracy_constraints": [
                "Separate verified historical records from hypotheses or disputed claims.",
                "Preserve explicit uncertainty disclosures when evidence is incomplete.",
            ],
        },
    }
    creative_profile = _DOMAIN_CREATIVE_PROFILES.get(domain, _DOMAIN_CREATIVE_PROFILES["history"])

    selected_sources = [
        {
            "title": str(s.get("title") or ""),
            "provider": str(s.get("provider") or s.get("source_type") or "unknown"),
            "url": str(s.get("url") or ""),
            "authority_rank": idx + 1,
            "grounded_excerpt": " ".join(str(s.get("text") or s.get("summary") or "").split())[:160],
        }
        for idx, s in enumerate(ranked[:8])
    ]
    return {
        "domain": domain,
        "source_priority": list(priority),
        "total_retrieved_sources": len(raw_sources),
        "selected_sources": selected_sources,
        "live_retrieval_used": bool(research_bundle.get("allow_network") or len(raw_sources) > 0),
        "corroborated_source_count": len({s["provider"] for s in selected_sources if s["provider"] != "unknown"}),
        "visual_guidance": {
            "preferred_treatments": list(creative_profile["preferred_treatments"]),
            "visual_metaphor": str(creative_profile["visual_metaphor"]),
            "camera_posture": str(creative_profile["camera_posture"]),
        },
        "accuracy_constraints": list(creative_profile["accuracy_constraints"]),
        "classification_scores": {k: round(v, 2) for k, v in scores.items() if v > 0},
        "classification_signals": matched_signals.get(domain, []),
    }
