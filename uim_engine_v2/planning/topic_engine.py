"""Universal topic intelligence and category-specific documentary planning.

Supports 8 distinct documentary categories with distinct narrative arcs,
60/30/10 visual color systems, specialist renderer mixes, source-imagery
requirements, and epistemic provenance policies. Zero topic-specific
hardcoding (no Constantinople or siege assumptions).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .duration_planner import DurationPlan, plan_duration_allocation


@dataclass(frozen=True)
class TopicCategoryProfile:
    category: str
    display_name: str
    color_system: dict[str, str]
    narrative_arc: tuple[str, ...]
    preferred_renderers: tuple[str, ...]
    source_requirements: tuple[str, ...]
    authoritative_domains: tuple[str, ...]
    visual_artifacts: tuple[str, ...]
    uncertainty_policy: str
    typography_style: str


TOPIC_CATEGORIES: dict[str, TopicCategoryProfile] = {
    "science": TopicCategoryProfile(
        category="science",
        display_name="Science",
        color_system={
            "mood_60": "#0A1017",
            "subject_30": "#E6EEF5",
            "hook_10": "#22D3EE",
            "note": "Deep laboratory slate, clean ice-white type, cyan data-signal accent.",
        },
        narrative_arc=("phenomenon_hook", "baseline_model", "experiment_mechanism", "measurement_data", "peer_debate", "implication"),
        preferred_renderers=("scientific_diagram", "kinetic_thesis", "archival_document", "data_timeline"),
        source_requirements=("peer-reviewed figures", "lab/instrument photography", "verified schematic diagrams"),
        authoritative_domains=("nature.com", "science.org", "pubmed.ncbi.nlm.nih.gov", "arxiv.org", "nist.gov"),
        visual_artifacts=("diagrams", "timelines", "archival_papers", "annotated_charts"),
        uncertainty_policy="Distinguish peer-reviewed consensus, active hypotheses, and replicated vs. single-study results.",
        typography_style="clean_sans_scientific",
    ),
    "space_astronomy": TopicCategoryProfile(
        category="space_astronomy",
        display_name="Space & Astronomy",
        color_system={
            "mood_60": "#07090F",
            "subject_30": "#EBF0F7",
            "hook_10": "#38BDF8",
            "note": "Deep-space obsidian, starlight off-white, telemetry sky-blue accent.",
        },
        narrative_arc=("scale_hook", "cosmic_anomaly", "orbital_mechanics", "instrumentation", "mission_timeline", "deep_horizon"),
        preferred_renderers=("cosmic_diagram", "architectural_cutaway", "kinetic_thesis", "geographic_theater"),
        source_requirements=("public-domain telescope imagery", "mission telemetry diagrams", "official agency plates"),
        authoritative_domains=("nasa.gov", "esa.int", "stsci.edu", "jpl.nasa.gov", "eso.org"),
        visual_artifacts=("diagrams", "mission_timelines", "telemetry_overlays", "annotated_space_plates"),
        uncertainty_policy="Flag model-based reconstructions, artist concepts, and measurement error bars explicitly.",
        typography_style="precision_telemetry_sans",
    ),
    "history": TopicCategoryProfile(
        category="history",
        display_name="History",
        color_system={
            "mood_60": "#0D0D0D",
            "subject_30": "#E2E2E2",
            "hook_10": "#E1251B",
            "note": "Soft obsidian stage, crisp archival off-white, vermilion conflict/turning-point accent.",
        },
        narrative_arc=("inciting_moment", "thesis_context", "geography_stakes", "turning_mechanism", "pivotal_action", "aftermath"),
        preferred_renderers=("historical_environment", "geographic_theater", "architectural_cutaway", "kinetic_thesis", "archival_document"),
        source_requirements=("archival engravings/maps", "era-accurate reconstructions", "primary chronicle excerpts"),
        authoritative_domains=("loc.gov", "britannica.com", "metmuseum.org", "commons.wikimedia.org", "archive.org"),
        visual_artifacts=("maps", "timelines", "cutaways", "archival_documents"),
        uncertainty_policy="Label artistic reconstructions separately from primary archival records and note historiographical disputes.",
        typography_style="editorial_serif_headline",
    ),
    "technology": TopicCategoryProfile(
        category="technology",
        display_name="Technology",
        color_system={
            "mood_60": "#0B0E14",
            "subject_30": "#F1F5F9",
            "hook_10": "#10B981",
            "note": "Graphite terminal stage, crisp cool-white type, emerald system-state accent.",
        },
        narrative_arc=("system_hook", "legacy_bottleneck", "architecture_breakthrough", "benchmark_evidence", "adoption_shift", "future_tradeoff"),
        preferred_renderers=("architectural_cutaway", "kinetic_thesis", "data_timeline", "archival_document"),
        source_requirements=("hardware/product archival photos", "system architecture schematics", "official release specs"),
        authoritative_domains=("ieee.org", "acm.org", "w3.org", "ietf.org", "github.com"),
        visual_artifacts=("diagrams", "timelines", "benchmark_tables", "spec_cards"),
        uncertainty_policy="Pin claims to exact release versions, benchmark conditions, and dates.",
        typography_style="geometric_sans_mono_labels",
    ),
    "geography": TopicCategoryProfile(
        category="geography",
        display_name="Geography",
        color_system={
            "mood_60": "#0C1210",
            "subject_30": "#E9ECE6",
            "hook_10": "#F59E0B",
            "note": "Cartographic slate-green base, parchment off-white, amber route/border accent.",
        },
        narrative_arc=("location_hook", "terrain_constraints", "water_and_routes", "human_corridor", "regional_shift", "modern_footprint"),
        preferred_renderers=("geographic_theater", "historical_environment", "data_timeline", "kinetic_thesis"),
        source_requirements=("relief base maps", "satellite/aerial imagery", "boundary/elevation provenance"),
        authoritative_domains=("usgs.gov", "noaa.gov", "naturalearthdata.com", "esa.int", "un.org"),
        visual_artifacts=("maps", "elevation_profiles", "route_overlays", "timelines"),
        uncertainty_policy="Attribute map data dates and projections; avoid presenting modern borders as historical truth.",
        typography_style="cartographic_serif_sans_mix",
    ),
    "mystery_investigation": TopicCategoryProfile(
        category="mystery_investigation",
        display_name="Mystery & Investigation",
        color_system={
            "mood_60": "#0A0A0D",
            "subject_30": "#E5E2DC",
            "hook_10": "#D97706",
            "note": "Noir charcoal stage, warm dossier paper white, amber evidence-pin accent.",
        },
        narrative_arc=("unexplained_hook", "known_timeline", "primary_evidence", "competing_hypotheses", "forensic_test", "open_verdict"),
        preferred_renderers=("archival_document", "geographic_theater", "evidence_board", "kinetic_thesis"),
        source_requirements=("verified incident records", "location maps", "primary witness/report citations"),
        authoritative_domains=("archives.gov", "fbi.gov", "loc.gov", "archive.org", "commons.wikimedia.org"),
        visual_artifacts=("evidence_boards", "timelines", "maps", "redacted_doc_cards"),
        uncertainty_policy="Never present speculation as fact; separate verified record, circumstantial clue, and unverified theory.",
        typography_style="dossier_serif_typewriter_labels",
    ),
    "engineering": TopicCategoryProfile(
        category="engineering",
        display_name="Engineering",
        color_system={
            "mood_60": "#0C1016",
            "subject_30": "#E8EDF2",
            "hook_10": "#F97316",
            "note": "Blueprint gunmetal stage, drafting white, industrial orange load/stress accent.",
        },
        narrative_arc=("constraint_hook", "material_limits", "structural_cutaway", "load_failure_test", "field_execution", "legacy_standard"),
        preferred_renderers=("architectural_cutaway", "scientific_diagram", "geographic_theater", "kinetic_thesis"),
        source_requirements=("cross-section blueprints", "construction/site photography", "verified dimensions/materials"),
        authoritative_domains=("asce.org", "nist.gov", "nasa.gov", "ieee.org", "loc.gov"),
        visual_artifacts=("cutaways", "load_diagrams", "timelines", "site_maps"),
        uncertainty_policy="Verify numeric specs (mass, span, pressure, tolerances) with units and primary standards.",
        typography_style="technical_sans_condensed",
    ),
    "biography": TopicCategoryProfile(
        category="biography",
        display_name="Biography",
        color_system={
            "mood_60": "#100E0C",
            "subject_30": "#EFEAE1",
            "hook_10": "#C2410C",
            "note": "Warm archival sepia-charcoal, cream monograph text, burnt-sienna milestone accent.",
        },
        narrative_arc=("defining_moment", "origin_world", "formative_conflict", "breakthrough_work", "reckoning", "lasting_impact"),
        preferred_renderers=("historical_environment", "archival_document", "kinetic_thesis", "data_timeline"),
        source_requirements=("authenticated portraits", "dated letters/publications", "place-of-life imagery"),
        authoritative_domains=("loc.gov", "nobelprize.org", "britannica.com", "archive.org", "commons.wikimedia.org"),
        visual_artifacts=("portraits", "timelines", "letters", "archival_documents"),
        uncertainty_policy="Separate documented quotes and dates from apocryphal anecdotes.",
        typography_style="monograph_serif_classic",
    ),
}

_CATEGORY_ALIASES: dict[str, str] = {
    "space": "space_astronomy",
    "astronomy": "space_astronomy",
    "mystery": "mystery_investigation",
    "investigation": "mystery_investigation",
    "tech": "technology",
    "geo": "geography",
    "eng": "engineering",
    "bio": "biography",
}


def get_category_profile(category: str) -> TopicCategoryProfile:
    key = category.strip().lower().replace("-", "_").replace(" ", "_")
    key = _CATEGORY_ALIASES.get(key, key)
    if key not in TOPIC_CATEGORIES:
        valid = ", ".join(sorted(TOPIC_CATEGORIES))
        raise ValueError(f"Unsupported topic category '{category}'. Expected one of: {valid}")
    return TOPIC_CATEGORIES[key]


@dataclass
class TopicBlueprint:
    topic: str
    category: str
    target_duration_sec: float
    color_system: dict[str, str]
    typography_style: str
    narrative_arc: list[str]
    source_requirements: list[str]
    authoritative_domains: list[str]
    visual_artifacts: list[str]
    uncertainty_policy: str
    duration_plan: dict[str, Any]
    chapter_plans: list[dict[str, Any]] = field(default_factory=list)
    provenance: str = "phase38_topic_engine_deterministic"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def plan_topic_documentary(
    topic: str,
    category: str,
    target_duration_sec: float = 240.0,
    episode_id: str | None = None,
) -> TopicBlueprint:
    """Create a topic-independent documentary blueprint driven by category & duration."""
    clean_topic = topic.strip()
    if not clean_topic:
        raise ValueError("topic must be a non-empty string")
    profile = get_category_profile(category)
    dur_plan: DurationPlan = plan_duration_allocation(
        target_duration_sec=target_duration_sec,
        category=profile.category,
    )

    arc = list(profile.narrative_arc)
    renderers = list(profile.preferred_renderers)
    chapters: list[dict[str, Any]] = []
    for ch in dur_plan.chapters:
        idx = ch.chapter_index
        beat_role = arc[idx % len(arc)]
        renderer = renderers[idx % len(renderers)]
        # Rotate renderer if identical to previous chapter on multi-chapter plans
        if chapters and renderer == chapters[-1]["renderer"] and len(renderers) > 1:
            renderer = renderers[(idx + 1) % len(renderers)]
        chapters.append(
            {
                "chapter_index": idx,
                "chapter_id": ch.chapter_id,
                "title": f"{clean_topic} — {beat_role.replace('_', ' ').title()}",
                "narrative_role": beat_role,
                "renderer": renderer,
                "target_duration_sec": ch.target_duration_sec,
                "word_budget": ch.word_budget,
                "scene_count": ch.scene_count,
                "visual_artifacts": list(profile.visual_artifacts),
                "source_domains": list(profile.authoritative_domains[:3]),
                "uncertainty_note": profile.uncertainty_policy,
            }
        )

    return TopicBlueprint(
        topic=clean_topic,
        category=profile.category,
        target_duration_sec=dur_plan.target_duration_sec,
        color_system=dict(profile.color_system),
        typography_style=profile.typography_style,
        narrative_arc=arc,
        source_requirements=list(profile.source_requirements),
        authoritative_domains=list(profile.authoritative_domains),
        visual_artifacts=list(profile.visual_artifacts),
        uncertainty_policy=profile.uncertainty_policy,
        duration_plan=dur_plan.to_dict(),
        chapter_plans=chapters,
    )
