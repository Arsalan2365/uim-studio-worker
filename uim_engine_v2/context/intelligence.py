"""Deterministic Universal Temporal & Context Intelligence Engine (CPU-only, zero API cost)."""

from __future__ import annotations

import re
from typing import Any

from .contracts import (
    EpochCategory,
    EvidenceRequirement,
    EvidenceTier,
    GeoBasis,
    RendererType,
    SceneContext,
    TemporalScope,
    UncertaintyDisclosure,
)

# Truthful registry of renderer implementation maturity in this unified workspace.
IMPLEMENTED_RENDERERS: frozenset[RendererType] = frozenset(
    {
        RendererType.GEO_TERRAIN_MAP,          # Phase 3.1 fixed physical terrain renderer
        RendererType.HISTORICAL_ENVIRONMENT,   # Phase 3.1 2.5D plate parallax + embers
        RendererType.DATA_KINETIC_TYPOGRAPHY,  # Phase 3.1 editorial obsidian/ivory typography
        RendererType.MECHANICAL_CUTAWAY,       # Phase 3.1 cutaway plate + callouts + pressure curve
        RendererType.SCIENTIFIC_DIAGRAM,       # Phase 3.1 procedural elevation/force simulation
        RendererType.ARCHIVAL_EVIDENCE,        # Phase 3.1 museum-vellum folio & trade timeline
        RendererType.SPACE_COSMIC,             # Reused uim_v2_beta/beta_space_renderer.py
    }
)

_KNOWN_LOCATIONS: dict[str, str] = {
    "constantinople": "Constantinople (modern Istanbul)",
    "istanbul": "Istanbul",
    "bosphorus": "Bosphorus Strait",
    "bosporus": "Bosphorus Strait",
    "golden horn": "Golden Horn",
    "marmara": "Sea of Marmara",
    "black sea": "Black Sea",
    "london": "London",
    "tokyo": "Tokyo",
    "mumbai": "Mumbai",
    "new york": "New York",
    "paris": "Paris",
    "rome": "Rome",
    "athens": "Athens",
    "egypt": "Egypt",
    "alexandria": "Alexandria",
    "england": "England",
    "britain": "Britain",
}

# Explicit spatial/topographic intent required to trigger GEO_TERRAIN_MAP.
# A place name alone NEVER triggers the geographic renderer.
_SPATIAL_VISUAL_TRIGGERS: tuple[str, ...] = (
    "strait", "corridor", "coastline", "shoreline", "peninsula", "harbor", "harbour",
    "waterway", "sea route", "trade route", "land route", "maritime", "inlet",
    "map", "terrain", "geography", "elevation", "channel", "border", "valley",
    "delta", "archipelago", "navigation", "passage", "bosphorus", "golden horn",
    "marmara", "sea of ", "surrounded by water", "three sides", "connected the",
)

_SPACE_EARLY_TRIGGERS: tuple[str, ...] = (
    "protoplanetary", "accretion disk", "planetary formation", "early solar system",
    "solar nebula", "planetesimal", "young sun", "4.6 billion", "4.5 billion",
    "forming earth", "molten earth", "late heavy bombardment",
)
_SPACE_MODERN_TRIGGERS: tuple[str, ...] = (
    "solar system", "orbit", "orbital", "voyager", "jupiter", "saturn", "mars",
    "neptune", "uranus", "asteroid belt", "galaxy", "nebula", "exoplanet", "planet",
)
_MECHANICAL_TRIGGERS: tuple[str, ...] = (
    "aircraft", "airplane", "spitfire", "biplane", "jet", "turbine", "piston",
    "engine", "propeller", "cockpit", "mechanical", "machine", "locomotive",
    "cannon", "bombard", "catapult", "avionics", "radar", "gearbox", "valve",
    "steam engine", "electric motor", "computer", "processor", "chip", "rocket",
)
_ARCHIVAL_TRIGGERS: tuple[str, ...] = (
    "letter", "decree", "treaty", "manuscript", "ledger", "chronicle", "diary",
    "witness", "archive", "telegram", "newspaper", "blueprint", "patent",
    "photograph", "report", "logbook", "charter",
)
_HISTORICAL_ENV_TRIGGERS: tuple[str, ...] = (
    "walls of", "theodosian", "streets of", "market", "citadel", "palace",
    "cathedral", "hagia sophia", "harbor chain", "siege camp", "ecosystem",
    "forest", "fern", "jungle", "dinosaur", "jurassic", "cretaceous",
)
_SCIENTIFIC_THEORY_TRIGGERS: tuple[str, ...] = (
    "theory", "hypothesis", "model of", "luminiferous", "aether", "phlogiston",
    "geocentric", "heliocentric", "caloric", "plum pudding", "molar", "atom",
    "radiation", "gravity", "spectrum", "evolution", "tectonic",
)
_DATA_KINETIC_TRIGGERS: tuple[str, ...] = (
    "percent", "%", "times larger", "compared to", "versus", "vs.", "timeline",
    "turning point", "not simply", "this is the story", "question is", "fifty-three",
)


def _extract_temporal_scope(text: str) -> TemporalScope:
    low = text.lower()

    # Deep cosmic / billions of years ago
    m_ga = re.search(r"(\d+(?:\.\d+)?)\s*billion\s*years?\s*ago", low)
    if m_ga or any(k in low for k in _SPACE_EARLY_TRIGGERS):
        ga = float(m_ga.group(1)) if m_ga else 4.6
        return TemporalScope(
            label=f"Early Solar System (~{ga:g} Ga)",
            epoch=EpochCategory.DEEP_COSMIC,
            years_ago_approx=ga * 1e9,
            is_pre_modern=True,
            is_astronomical_deep_time=True,
            prohibits_modern_assets=True,
            disallowed_anachronisms=(
                "modern solar system planet lineup",
                "modern blue-marble Earth with current continents",
                "present-day rings/moons configuration",
                "modern spacecraft or Earth satellites",
            ),
        )

    # Geological / prehistoric eras
    if "jurassic" in low:
        return TemporalScope(
            label="Jurassic Period (~201–145 Ma)",
            epoch=EpochCategory.PREHISTORIC,
            years_ago_approx=170e6,
            is_pre_modern=True,
            is_astronomical_deep_time=True,
            prohibits_modern_assets=True,
            disallowed_anachronisms=(
                "flowering plants (angiosperms) / modern grasses",
                "Cretaceous-only species (e.g., T. rex, Triceratops)",
                "modern continental coastlines",
                "modern mammals or birds",
            ),
        )
    if "cretaceous" in low:
        return TemporalScope(
            label="Cretaceous Period (~145–66 Ma)",
            epoch=EpochCategory.PREHISTORIC,
            years_ago_approx=100e6,
            is_pre_modern=True,
            is_astronomical_deep_time=True,
            prohibits_modern_assets=True,
            disallowed_anachronisms=("modern coastlines", "modern mammals", "human structures"),
        )

    # Explicit BCE / BC year
    m_bce = re.search(r"\b(\d{2,4})\s*(?:bce|bc)\b", low)
    if m_bce:
        yr = -int(m_bce.group(1))
        return TemporalScope(
            label=f"{abs(yr)} BCE",
            epoch=EpochCategory.ANCIENT,
            year_start=yr,
            year_end=yr,
            is_pre_modern=True,
            prohibits_modern_assets=True,
            disallowed_anachronisms=("modern skyline", "modern bridges/highways", "modern electrical infrastructure"),
        )

    # Explicit 4-digit CE year
    m_yr = re.search(r"\b(1[0-9]{3}|20[0-2][0-9]|[4-9][0-9]{2})\b", low)
    if m_yr:
        yr = int(m_yr.group(1))
        if yr < 500:
            epoch, pre, anach = EpochCategory.ANCIENT, True, ("modern buildings", "modern bridges", "industrial shipping")
        elif yr < 1500:
            epoch, pre, anach = EpochCategory.MEDIEVAL, True, (
                "modern Istanbul skyline / skyscrapers",
                "modern Bosphorus suspension bridges",
                "modern reinforced-concrete docks or cranes",
                "exact unverified modern shoreline presented as medieval truth",
            )
        elif yr < 1800:
            epoch, pre, anach = EpochCategory.EARLY_MODERN, True, ("modern skyscrapers", "jet aircraft", "modern digital displays")
        elif yr < 1914:
            epoch, pre, anach = EpochCategory.INDUSTRIAL, True, ("modern jet airliners", "digital glass cockpits", "modern skyscrapers")
        elif yr < 1990:
            epoch, pre, anach = EpochCategory.MODERN_HISTORICAL, True, (
                "modern jet turbofans (for piston/propeller eras)",
                "digital glass cockpits / HUDs",
                "post-era stealth composites or modern avionics",
            )
        else:
            epoch, pre, anach = EpochCategory.CONTEMPORARY, False, ()
        return TemporalScope(
            label=f"{yr} CE ({epoch.value.replace('_', ' ').title()})",
            epoch=epoch,
            year_start=yr,
            year_end=yr,
            is_pre_modern=pre,
            prohibits_modern_assets=pre,
            disallowed_anachronisms=anach,
        )

    # Spelled-out historical years & medieval cues (e.g., narration written for TTS)
    if any(k in low for k in ("fourteen fifty-three", "medieval", "ottoman", "byzantine", "byzantium", "constantinople", "emperor constantine")):
        return TemporalScope(
            label="1453 CE / Medieval Era",
            epoch=EpochCategory.MEDIEVAL,
            year_start=1453,
            year_end=1453,
            is_pre_modern=True,
            prohibits_modern_assets=True,
            disallowed_anachronisms=(
                "modern Istanbul skyline / skyscrapers",
                "modern Bosphorus suspension bridges",
                "modern reinforced-concrete docks or cranes",
                "exact unverified modern shoreline presented as medieval truth",
            ),
        )

    # Present-day / contemporary cues
    if any(k in low for k in ("present-day", "present day", "today", "modern ", "currently", "21st century")):
        return TemporalScope(
            label="Contemporary (Present-Day)",
            epoch=EpochCategory.CONTEMPORARY,
            year_start=2026,
            year_end=2026,
            is_pre_modern=False,
            prohibits_modern_assets=False,
            disallowed_anachronisms=(),
        )

    return TemporalScope(
        label="Timeless / Unspecified Era",
        epoch=EpochCategory.TIMELESS_CONCEPT,
        is_pre_modern=False,
        prohibits_modern_assets=False,
        disallowed_anachronisms=(),
    )


def _extract_location(text: str) -> tuple[str | None, bool]:
    low = text.lower()
    found = None
    for key, canonical in _KNOWN_LOCATIONS.items():
        if key in low:
            found = canonical
            break
    is_spatial = any(trig in low for trig in _SPATIAL_VISUAL_TRIGGERS)
    # Only consider location primary visual if explicit spatial/geographic cues exist.
    return found, bool(found and is_spatial)


def _extract_entities(text: str) -> tuple[str, ...]:
    # Lightweight deterministic proper-noun + domain-entity extraction
    raw = re.findall(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b", text)
    stop = {"The", "In", "On", "At", "This", "That", "When", "While", "By", "For", "From", "And", "But", "As", "It", "Unlike"}
    seen: list[str] = []
    for item in raw:
        first = item.split()[0]
        if first in stop and len(item.split()) == 1:
            continue
        if item not in seen:
            seen.append(item)
    return tuple(seen[:8])


def _infer_geo_basis(scope: TemporalScope, is_spatial: bool, text: str) -> GeoBasis:
    if not is_spatial:
        return GeoBasis.NOT_APPLICABLE
    low = text.lower()
    if scope.epoch in (EpochCategory.GEOLOGICAL, EpochCategory.PREHISTORIC):
        return GeoBasis.GEOLOGICAL_RECONSTRUCTION
    if scope.epoch == EpochCategory.CONTEMPORARY:
        return GeoBasis.MODERN_SURVEY
    if scope.is_pre_modern and any(k in low for k in ("coastline", "shoreline", "harbor", "strait", "bosphorus", "golden horn")):
        # We explicitly do NOT claim exact 1453 coastline accuracy from modern OSM data.
        return GeoBasis.MODERN_SURVEY
    return GeoBasis.UNKNOWN_HISTORICAL


def _infer_tech_and_env(scope: TemporalScope, text: str) -> tuple[str, str]:
    low = text.lower()
    if scope.epoch == EpochCategory.DEEP_COSMIC:
        return (
            "No civilization/technology (pre-biological cosmic physics)",
            "Dense dusty protoplanetary accretion disk, incandescent young star, high-energy collisions",
        )
    if scope.epoch == EpochCategory.PREHISTORIC:
        return (
            "No human technology (paleo-ecosystem)",
            "Pre-modern tectonic basin, conifer/fern flora appropriate to era, humid mesozoic climate",
        )
    if scope.epoch == EpochCategory.MEDIEVAL:
        return (
            "Medieval masonry, timber-and-iron siegecraft, oared galleys and lateen-rigged ships",
            "Pre-industrial coastal terrain, timber/stone settlements, woodsmoke atmosphere, natural shoreline",
        )
    if scope.epoch == EpochCategory.MODERN_HISTORICAL and any(k in low for k in _MECHANICAL_TRIGGERS):
        return (
            "Mid-20th-century aluminum airframe, piston/propeller propulsion, analog mechanical gauges",
            "Period airfield or high-altitude daylight sky with overcast/atmospheric haze",
        )
    if scope.epoch == EpochCategory.CONTEMPORARY and any(k in low for k in _MECHANICAL_TRIGGERS):
        return (
            "Modern composite/turbofan propulsion, fly-by-wire avionics, digital glass cockpit",
            "Contemporary aviation/industrial environment",
        )
    if scope.epoch == EpochCategory.CONTEMPORARY:
        return (
            "Contemporary urban infrastructure, steel/glass architecture, modern shipping and transit",
            "Present-day atmospheric city/coastal environment",
        )
    return (
        "Era-neutral analytical visualization",
        "Controlled documentary lighting matching subject domain",
    )


def analyze_narration_context(scene_id: str, narration_text: str) -> SceneContext:
    """Extract a complete 10-dimension typed SceneContext from any narration beat."""
    text = (narration_text or "").strip()
    low = text.lower()
    scope = _extract_temporal_scope(text)
    loc_name, loc_is_primary = _extract_location(text)
    entities = _extract_entities(text)
    geo_basis = _infer_geo_basis(scope, loc_is_primary, text)
    tech_civ, env_ctx = _infer_tech_and_env(scope, text)

    evidence_reqs: list[EvidenceRequirement] = []
    disclosures: list[UncertaintyDisclosure] = []
    recon_rules: list[str] = []
    excluded_claims: list[str] = []
    reconstruction_required = False
    overall_tier = EvidenceTier.VERIFIED_PRIMARY
    confidence = "High (modern/documented)"

    # Historical geography vs modern survey safeguards
    if loc_is_primary and scope.is_pre_modern:
        reconstruction_required = True
        overall_tier = EvidenceTier.PARTIAL_EVIDENCE
        confidence = "Medium (modern base geometry; historical shoreline unverified)"
        evidence_reqs.append(
            EvidenceRequirement(
                kind="base_geography",
                description=f"Validated land/water mask for {loc_name}",
                required_tier=EvidenceTier.VERIFIED_PRIMARY,
                geo_basis=GeoBasis.MODERN_SURVEY,
                source_hint="OSM ODbL-1.0 / Natural Earth 1:10m",
                fail_closed_if_missing=True,
            )
        )
        evidence_reqs.append(
            EvidenceRequirement(
                kind="historical_gazetteer",
                description=f"Period-attested coordinates with uncertainty radius for {scope.label}",
                required_tier=EvidenceTier.PARTIAL_EVIDENCE,
                geo_basis=GeoBasis.HISTORICAL_ATTESTED,
                source_hint="Pleiades CC-BY-3.0 (±500m)",
                fail_closed_if_missing=False,
            )
        )
        disclosures.append(
            UncertaintyDisclosure(
                field_name="coastline_epoch",
                note=f"Modern OSM coastline displayed for context; NOT an exact {scope.label} shoreline survey.",
                evidence_tier=EvidenceTier.PARTIAL_EVIDENCE,
                confidence_label="Medium",
                must_disclose_on_screen=True,
            )
        )
        recon_rules.append("Do not invent historical shoreline changes or reclaimed land deltas.")
        recon_rules.append("Display explicit modern-base disclosure badge on screen.")

    if "golden horn" in low and "chain" in low:
        excluded_claims.append("Unvalidated Golden Horn harbor chain geometry (opposite-bank crossing indeterminate)")
        disclosures.append(
            UncertaintyDisclosure(
                field_name="golden_horn_chain",
                note="Harbor chain crossing omitted from map geometry: opposite-bank anchor validation indeterminate.",
                evidence_tier=EvidenceTier.UNKNOWN_OR_SPECULATIVE,
                confidence_label="Unverified / Excluded",
                must_disclose_on_screen=True,
            )
        )
        overall_tier = EvidenceTier.PARTIAL_EVIDENCE

    # Early cosmic / deep-time reconstruction safeguards
    if scope.epoch == EpochCategory.DEEP_COSMIC:
        reconstruction_required = True
        overall_tier = EvidenceTier.EVIDENCE_BASED_RECONSTRUCTION
        confidence = "High (astrophysical model; artistic dust density)"
        evidence_reqs.append(
            EvidenceRequirement(
                kind="scientific_model",
                description="Peer-reviewed protoplanetary accretion model & visual reference parameters",
                required_tier=EvidenceTier.VERIFIED_PRIMARY,
                source_hint="NASA Exoplanet Archive / ALMA disk imagery",
                fail_closed_if_missing=False,
            )
        )
        disclosures.append(
            UncertaintyDisclosure(
                field_name="cosmic_visualization",
                note="Evidence-based astrophysical reconstruction; not direct photography of the early Solar System.",
                evidence_tier=EvidenceTier.EVIDENCE_BASED_RECONSTRUCTION,
                confidence_label="Model-based",
                must_disclose_on_screen=True,
            )
        )
        recon_rules.append("Exclude fully formed modern planets, Earth continents, and modern orbital rings.")

    # Mechanical / historical tech era accuracy
    if any(k in low for k in _MECHANICAL_TRIGGERS) and scope.is_pre_modern:
        reconstruction_required = True
        overall_tier = EvidenceTier.VERIFIED_PRIMARY
        confidence = "High (archival schematics / period specifications)"
        evidence_reqs.append(
            EvidenceRequirement(
                kind="archival_schematic",
                description=f"Period-accurate technical specifications and silhouettes for {scope.label}",
                required_tier=EvidenceTier.VERIFIED_PRIMARY,
                source_hint="Museum archive / public-domain patent or flight manual",
                fail_closed_if_missing=True,
            )
        )
        disclosures.append(
            UncertaintyDisclosure(
                field_name="machine_era",
                note=f"Visualized to {scope.label} period specifications; modern equivalents explicitly separated.",
                evidence_tier=EvidenceTier.VERIFIED_PRIMARY,
                confidence_label="High",
                must_disclose_on_screen=True,
            )
        )
        recon_rules.append("Do not blend modern cockpit/propulsion features into historical machinery.")

    # Historical scientific theory vs modern knowledge
    if any(k in low for k in _SCIENTIFIC_THEORY_TRIGGERS) and scope.is_pre_modern:
        disclosures.append(
            UncertaintyDisclosure(
                field_name="epistemic_status",
                note="Historical scientific model shown separately from contemporary verified physics.",
                evidence_tier=EvidenceTier.PARTIAL_EVIDENCE,
                confidence_label="Superseded historical theory",
                must_disclose_on_screen=True,
            )
        )

    # Contemporary city
    if loc_name and scope.epoch == EpochCategory.CONTEMPORARY:
        evidence_reqs.append(
            EvidenceRequirement(
                kind="contemporary_reference",
                description=f"Current verified geographic or street-level reference for {loc_name}",
                required_tier=EvidenceTier.VERIFIED_PRIMARY,
                geo_basis=GeoBasis.MODERN_SURVEY if loc_is_primary else GeoBasis.NOT_APPLICABLE,
                source_hint="Current OSM / licensed contemporary imagery",
                fail_closed_if_missing=False,
            )
        )

    # Concise action & visual explanation
    event_action = text.split(".")[0][:120].strip() if text else "Visual exposition"
    if loc_is_primary:
        visual_expl = f"Show {loc_name} spatial layout, terrain elevation, and validated routes for {scope.label}."
    elif scope.epoch == EpochCategory.DEEP_COSMIC:
        visual_expl = "Contrast early protoplanetary accretion environment against modern planetary order."
    elif any(k in low for k in _MECHANICAL_TRIGGERS):
        visual_expl = f"Illustrate period-accurate mechanical structure and operating principle ({scope.label})."
    else:
        visual_expl = f"Present era-faithful visual narrative for {scope.label}."

    return SceneContext(
        scene_id=scene_id,
        narration_text=text,
        temporal_scope=scope,
        location_name=loc_name,
        location_is_primary_visual=loc_is_primary,
        subject_entities=entities,
        event_or_action=event_action,
        technology_and_civilization=tech_civ,
        environmental_context=env_ctx,
        geo_basis=geo_basis,
        overall_evidence_tier=overall_tier,
        confidence_label=confidence,
        reconstruction_required=reconstruction_required,
        reconstruction_rules=tuple(recon_rules),
        intended_visual_explanation=visual_expl,
        evidence_requirements=tuple(evidence_reqs),
        uncertainty_disclosures=tuple(disclosures),
        excluded_claims=tuple(excluded_claims),
    )


def select_renderer(context: SceneContext) -> tuple[RendererType, RendererType | None, str]:
    """Select the best specialist renderer from SceneContext (never triggers map on bare place name)."""
    low = context.narration_text.lower()

    # 1. Explicit spatial geography beats generic place mentions
    if context.location_is_primary_visual:
        return (
            RendererType.GEO_TERRAIN_MAP,
            RendererType.ARCHIVAL_EVIDENCE,
            "Explicit spatial/topographic cues present; using validated geographic terrain renderer.",
        )

    # 2. Deep cosmic or orbital space scenes
    if context.temporal_scope.epoch == EpochCategory.DEEP_COSMIC or any(k in low for k in _SPACE_MODERN_TRIGGERS):
        return (
            RendererType.SPACE_COSMIC,
            RendererType.DATA_KINETIC_TYPOGRAPHY,
            "Astronomical/orbital subject routed to space renderer with epoch separation.",
        )

    # 3. Mechanical cutaway / historical machine comparison
    if any(k in low for k in _MECHANICAL_TRIGGERS):
        return (
            RendererType.MECHANICAL_CUTAWAY,
            RendererType.ARCHIVAL_EVIDENCE,
            "Mechanical/engineering subject routed to cutaway renderer (currently planned; fallback to archival plate).",
        )

    # 4. Archival document / decree / primary witness
    if any(k in low for k in _ARCHIVAL_TRIGGERS):
        return (
            RendererType.ARCHIVAL_EVIDENCE,
            RendererType.DATA_KINETIC_TYPOGRAPHY,
            "Primary-source document cue routed to archival evidence renderer.",
        )

    # 5. Historical scientific theory / conceptual model
    if any(k in low for k in _SCIENTIFIC_THEORY_TRIGGERS):
        return (
            RendererType.SCIENTIFIC_DIAGRAM,
            RendererType.DATA_KINETIC_TYPOGRAPHY,
            "Conceptual scientific model routed to diagram renderer (currently planned; fallback to kinetic typography).",
        )

    # 6. Historical environment / architecture / paleo-ecosystem
    if any(k in low for k in _HISTORICAL_ENV_TRIGGERS):
        return (
            RendererType.HISTORICAL_ENVIRONMENT,
            RendererType.ARCHIVAL_EVIDENCE,
            "Period environment/architecture cue routed to environment renderer (currently planned; fallback to archival plate).",
        )

    # 7. Quantitative comparison / kinetic thesis
    if any(k in low for k in _DATA_KINETIC_TRIGGERS):
        return (
            RendererType.DATA_KINETIC_TYPOGRAPHY,
            None,
            "Quantitative/comparative beat routed to kinetic typography renderer.",
        )

    # Default non-geographic fallback (even if a place name is mentioned in passing!)
    return (
        RendererType.ARCHIVAL_EVIDENCE,
        RendererType.DATA_KINETIC_TYPOGRAPHY,
        "No spatial/map cue detected; bare place name does not trigger geographic renderer.",
    )
