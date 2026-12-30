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
                "srlimit": str(max(1, min(4, max_docs))),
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
                    "exchars": "4000",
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
                sources.append({
                    "id": f"EV-{start_index + len(sources):03d}",
                    "title": f"{title} (Wikisource)",
                    "section_title": "Primary Text",
                    "url": page_url,
                    "excerpt": body[:3200],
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
                "pageSize": str(max(2, min(6, max_items * 2))),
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
        if fetch_fulltext_xml and pmcid and ft_fetched < 2:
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
                "rows": str(max(1, min(6, max_items * 2))),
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
                "per-page": str(max(2, min(8, max_items * 2))),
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


def _clean_ocr_fulltext(raw_text: str, topic: str, *, max_chars: int = 2400) -> str:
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
    out = " ".join(p for _, p in scored[:4])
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

        # Try fetching public djvu.txt full text on top 1 item when permitted
        if fetch_fulltext and ft_fetched < 1:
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

    # Adaptive retrieval budget scaled to target duration (30s to 60m)
    if dur <= 90.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, cm_n = 2, 3, 2, 1, 1, 0, 1, 2
    elif dur <= 360.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, cm_n = 3, 6, 2, 2, 2, 1, 2, 3
    elif dur <= 900.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, cm_n = 5, 10, 3, 3, 2, 2, 2, 4
    elif dur <= 1800.0:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, cm_n = 8, 12, 4, 4, 3, 2, 3, 4
    else:
        wiki_n, sec_n, cr_n, oa_n, epmc_n, ws_n, ia_n, cm_n = 10, 14, 5, 5, 4, 3, 4, 5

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

    if include_wikisource and ws_n > 0 and (cat_l in ("history", "biography", "geography", "economics", "law") or dur >= 600.0):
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
            fetch_fulltext=(dur >= 600.0),
            timeout=min(14, timeout),
            start_index=len(all_sources) + 1,
            rate_limiter=limiter,
            http_cache_dir=http_cache_dir,
        )
        all_sources.extend(ia_sources)
        errors.extend(ia_errs)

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
        if s_clean.lower().startswith(("live wikipedia search unavailable", "see also:", "main article:")):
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
    max_claims: int | None = None,
) -> dict[str, Any]:
    """Build strengthened `uim.evidence_graph.v1` with syndication filtering, independent
    corroboration, primary/secondary distinction, pub-vs-event date validation, contradiction
    severity, and honest narrative-dimension evidence coverage.
    """
    structure = select_narrative_structure(topic, category=category)
    dur_for_cap = float(target_duration_sec) if (target_duration_sec and target_duration_sec > 0) else 180.0
    claim_cap = max_claims if max_claims is not None else max(180, int(dur_for_cap * 0.45))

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
    per_src_cap = 14 if dur_for_cap >= 900.0 else (10 if dur_for_cap >= 420.0 else 6)

    # Interleave primary sources with secondary sections so primary evidence is never starved by claim_cap
    _pri_srcs = [s for s in enriched_sources if s["source_tier"] == "primary" and not s["is_syndicated_duplicate"]]
    _sec_srcs = [s for s in enriched_sources if s["source_tier"] != "primary" and not s["is_syndicated_duplicate"]]
    ordered_sources: list[dict[str, Any]] = []
    pi, si = 0, 0
    while pi < len(_pri_srcs) or si < len(_sec_srcs):
        for _ in range(3):
            if si < len(_sec_srcs):
                ordered_sources.append(_sec_srcs[si])
                si += 1
        if pi < len(_pri_srcs):
            ordered_sources.append(_pri_srcs[pi])
            pi += 1
    for src in ordered_sources:
        if src["is_syndicated_duplicate"]:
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
            if len(claims) >= claim_cap:
                break
        if len(claims) >= claim_cap:
            break

    # Cross-source corroboration & contradiction severity (bounded O(N^2) cap on first 220 claims for speed)
    pair_limit = min(len(claims), 220)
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
                    f"Sources cite differing event years ({', '.join(str(y) for y in y1)} versus {', '.join(str(y) for y in y2)}, a {date_diff}-year gap) regarding {', '.join(sorted(overlap)[:3])}."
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


def _natural_chapter_bridge(
    *,
    chapter_index: int,
    total_chapters: int,
    act_key: str,
    section_title: str,
    used_bridges: set[str],
) -> str:
    """Return a concise, non-formulaic editorial bridge (or empty string to lead directly with fact)."""
    # Opening chapter leads directly with the strongest concrete verified fact — zero meta-opener!
    if chapter_index == 0:
        return ""
    if chapter_index == total_chapters - 1:
        cand = "Those developments left consequences that outlasted the immediate moment."
        if cand not in used_bridges:
            used_bridges.add(cand)
            return cand
        return ""
    by_act = {
        "catalyst": "Yet stability rarely held for long.",
        "crisis": "Under mounting pressure, the underlying fractures widened.",
        "mechanism": "Beneath the surface lay a concrete physical process.",
        "operation": "In practice, the system depended on precise coordination.",
        "transmission": "Once the initial shock hit, the disruption spread rapidly.",
        "policy": "Confronted with mounting losses, institutions were forced to respond.",
        "corridors": "Geography dictated where movement and leverage concentrated.",
        "challenges": "Progress met resistance at several critical junctures.",
        "evidence": "Direct measurements helped separate theory from observation.",
        "limits": "Even with decades of inquiry, key boundaries remain.",
    }
    cand = by_act.get(act_key, "")
    if cand and cand not in used_bridges:
        used_bridges.add(cand)
        return cand
    return ""


def build_researched_documentary_script(
    *,
    topic: str,
    chapter_specs: list[dict[str, Any]],
    evidence_graph: dict[str, Any],
    category: str = "",
    network_status: str = "live_verified",
    allocate_by_supported_duration: bool = False,
) -> dict[str, Any]:
    """Generate a professional, non-repetitive, duration-honest documentary script (30s to 60m).

    - Eliminates all formulaic AI transitions ("Verified records anchor...", "Turning to...", etc.).
    - Allocates chapters according to SUPPORTED duration when research depth is insufficient
      (eliminating thin 18-word placeholder trailing chapters!).
    - Never pads runtime with filler or fabricated facts.
    """
    structure = select_narrative_structure(topic, category=category)
    acts = structure["acts"]
    all_claims = list(evidence_graph.get("claims") or [])
    supported_claims = [c for c in all_claims if c.get("claim_classification") != "unsupported"]
    unsupported_claims = [c for c in all_claims if c.get("claim_classification") == "unsupported"]

    requested_chapters = max(1, len(chapter_specs))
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

    # Supported-duration chapter allocation: never emit thin 18-word placeholder tail chapters!
    total_avail_words = sum(len(str(c.get("claim_text") or "").split()) for c in unique_claims)
    avail_sec = (total_avail_words / MEASURED_DEFAULT_WPM) * 60.0

    if not allocate_by_supported_duration:
        active_specs = list(chapter_specs)
    elif not unique_claims:
        # Offline / zero-evidence case: keep 1 honest diagnostic chapter (no padded multi-chapter filler)
        active_specs = [chapter_specs[0]]
    elif avail_sec < target_total_sec * 0.80:
        # Allocate chapters strictly for the actually supported duration (min ~110 words per chapter for >=180s)
        supported_specs = compute_adaptive_chapter_structure(max(30.0, avail_sec))
        # Ensure we don't allocate more chapters than we can fill with substantive evidence (~100w+ each when possible)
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
    chapters_out: list[dict[str, Any]] = []
    claim_cursor = 0
    used_claim_ids: set[str] = set()
    used_bridges: set[str] = set()
    used_conflict_notes: set[str] = set()
    used_titles: set[str] = set()
    total_words = 0
    supported_chapters = 0
    insufficient_chapters = 0

    for idx, ch in enumerate(active_specs):
        act_key, act_title, _act_goal = acts[idx % len(acts)]
        target_w = int(ch.get("target_words") or 60)
        max_w = int(round(target_w * 1.12))

        narration_parts: list[str] = []
        ch_claim_ids: list[str] = []
        ch_ev_ids: list[str] = []
        ch_source_urls: list[str] = []
        ch_section_titles: list[str] = []
        ch_unsupported = 0

        allocated: list[dict[str, Any]] = []
        alloc_words = 0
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
                if sec_t and sec_t not in ("Overview", "Abstract", "Open-Access Study") and sec_t not in ch_section_titles:
                    ch_section_titles.append(sec_t)

            if idx == 0:
                title = f"{topic}: {act_title}"
            elif ch_section_titles:
                title = f"{act_title} — {ch_section_titles[0]}"
            else:
                title = act_title
            if title in used_titles:
                title = f"{title} ({idx + 1})"
            used_titles.add(title)

            bridge = _natural_chapter_bridge(
                chapter_index=idx,
                total_chapters=n_ch,
                act_key=act_key,
                section_title=ch_section_titles[0] if ch_section_titles else "",
                used_bridges=used_bridges,
            )
            if bridge:
                narration_parts.append(bridge)

            for clm in allocated:
                sent = str(clm.get("claim_text") or "").strip()
                cls = str(clm.get("claim_classification") or "established_fact")
                first_word = sent.split()[0] if sent.split() else ""
                lower_ok = first_word in {"The", "A", "An", "Some", "In", "By", "During", "After", "Before", "It", "They", "This", "These", "Many", "Most"}
                body_sent = (sent[0].lower() + sent[1:]) if (lower_ok and len(sent) > 2) else sent
                if cls == "disputed_interpretation" and not any(m in sent.lower() for m in _DISPUTE_MARKERS):
                    sent = f"Historians and researchers disagree on this point: {body_sent}"
                elif cls == "hypothesis" and not any(m in sent.lower() for m in _HYPOTHESIS_MARKERS):
                    sent = f"One working hypothesis holds that {body_sent}"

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
                narration_parts.append(f"Retrieved accounts diverge here: {fresh_conflicts[0]}")
            ch_status = "supported"
        else:
            insufficient_chapters += 1
            ch_unsupported = 1
            title = f"{act_title} (Insufficient Evidence)"
            if network_status in ("offline_disabled", "network_unavailable"):
                narration_parts.append(
                    f"Offline mode: no verified external records were retrieved for {topic}. "
                    f"No facts, dates, or statistics are invented to fill the requested runtime."
                )
            else:
                narration_parts.append(
                    f"Retrieved public sources did not yield additional verified claims for {act_title.lower()} on {topic}, "
                    f"so this segment remains unpadded."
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

    all_emitted_sents: list[str] = []
    for c in chapters_out:
        all_emitted_sents.extend(_split_clean_sentences(c["narration"]))
    dup_sents = len(all_emitted_sents) - len({s.lower() for s in all_emitted_sents})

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
            f"Cached offline research supports ~{supported_est_sec:.1f}s ({supported_words} words across {len(chapters_out)} chapters), "
            f"falling {duration_shortfall_sec:.1f}s short of the {target_total_sec:.0f}s target."
        )
    else:
        duration_status = "live_source_depth_insufficient"
        shortfall_reason = (
            f"Retrieved public sources yield {supported_words} unique verified words (~{supported_est_sec:.1f}s across {len(chapters_out)} chapters at 132 WPM), "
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
        "chapters": chapters_out,
        "metrics": {
            "word_count": total_words,
            "supported_word_count": supported_words,
            "target_words": target_total_words,
            "estimated_duration_sec": est_total_sec,
            "supported_estimated_duration_sec": supported_est_sec,
            "target_duration_sec": round(target_total_sec, 2),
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
    """Automated 9-dimension editorial & research quality evaluation."""
    chapters = list(script_result.get("chapters") or [])
    metrics = dict(script_result.get("metrics") or {})
    full_text = " ".join(str(c.get("narration") or "") for c in chapters)
    full_low = full_text.lower()

    # 1. Formulaic transitions
    ch_openings_low = [str(c.get("narration") or "").lower()[:90] for c in chapters]
    formulaic_hits = [
        ph for ph in _FORMULAIC_PHRASES
        if (any(op.startswith(ph) for op in ch_openings_low) if ph == "turning to " else (ph in full_low))
    ]

    # 2. Repeated narrative openings (first 4 words of each chapter)
    openings = [" ".join(str(c.get("narration") or "").lower().split()[:4]) for c in chapters if c.get("narration")]
    repeated_openings = len(openings) - len(set(openings))

    # 3. Unsupported dramatic claims
    excerpts_low = " ".join(str(c.get("evidence_excerpt") or "").lower() for c in (evidence_graph.get("claims") or []))
    sensational_hits = [ph for ph in _SENSATIONAL_PHRASES if ph in full_low and ph not in excerpts_low]

    # 4. Repeated information
    dup_sents = int(metrics.get("duplicate_sentences") or 0)

    # 5. Weak chapter progression (thin supported chapters < 55 words on >=180s runs or duplicate titles)
    target_sec = float(metrics.get("target_duration_sec") or 0.0)
    thin_chapters = [
        c["chapter_id"]
        for c in chapters
        if c.get("status") == "supported" and target_sec >= 180.0 and int(c.get("word_count") or 0) < 55
    ]
    titles = [str(c.get("title") or "") for c in chapters]
    dup_titles = len(titles) - len(set(titles))

    # 6. Source diversity
    distinct_hosts = list(evidence_graph.get("distinct_hosts") or [])
    distinct_providers = list(evidence_graph.get("distinct_providers") or [])
    primary_cnt = int(evidence_graph.get("primary_sources_count") or 0)
    total_src = int(evidence_graph.get("sources_count") or 0)

    # 7. Evidence depth
    eg_sum = evidence_graph.get("summary") or {}
    supported_claims = int(eg_sum.get("supported_claims") or 0)

    # 8. Narration readability (zero IPA, zero [1] wiki refs, zero ==== markup)
    has_ipa = bool(re.search(r"\[[^\]]*[ˈˌɑɒæəɛɜɪɔʊʌθðʃʒŋɲɾɹɫ][^\]]*\]", full_text))
    has_wiki_markup = bool(re.search(r"={2,6}\s*[^=\n]+?\s*={2,6}|\[\d+\]", full_text))
    sents = _split_clean_sentences(full_text)
    avg_sent_len = round(sum(len(s.split()) for s in sents) / max(1, len(sents)), 1) if sents else 0.0

    # 9. Duration accuracy
    passed = (
        len(formulaic_hits) == 0
        and repeated_openings == 0
        and len(sensational_hits) == 0
        and dup_sents == 0
        and len(thin_chapters) == 0
        and dup_titles == 0
        and not has_ipa
        and not has_wiki_markup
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
        "source_diversity": {
            "distinct_hosts_count": len(distinct_hosts),
            "distinct_hosts": distinct_hosts,
            "distinct_providers": distinct_providers,
            "primary_sources_count": primary_cnt,
            "total_unique_sources": total_src,
        },
        "evidence_depth": {
            "supported_claims": supported_claims,
            "corroborated_or_primary_claims": int(eg_sum.get("corroborated_or_primary_claims") or 0),
            "evidence_coverage_ratio": float(eg_sum.get("evidence_coverage_ratio") or 0.0),
        },
        "narration_readability": {
            "has_ipa_artifacts": has_ipa,
            "has_wiki_markup_artifacts": has_wiki_markup,
            "average_sentence_words": avg_sent_len,
        },
        "duration_accuracy": {
            "target_duration_sec": float(metrics.get("target_duration_sec") or 0.0),
            "supported_estimated_duration_sec": float(metrics.get("supported_estimated_duration_sec") or 0.0),
            "duration_shortfall_sec": float(metrics.get("duration_shortfall_sec") or 0.0),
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
