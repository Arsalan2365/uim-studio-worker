"""Shared typed temporal, provenance, and renderer contracts for ALL documentary topics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class EpochCategory(str, Enum):
    DEEP_COSMIC = "deep_cosmic"
    GEOLOGICAL = "geological"
    PREHISTORIC = "prehistoric"
    ANCIENT = "ancient"
    MEDIEVAL = "medieval"
    EARLY_MODERN = "early_modern"
    INDUSTRIAL = "industrial"
    MODERN_HISTORICAL = "modern_historical"
    CONTEMPORARY = "contemporary"
    TIMELESS_CONCEPT = "timeless_concept"


class EvidenceTier(str, Enum):
    VERIFIED_PRIMARY = "verified_primary"
    PARTIAL_EVIDENCE = "partial_evidence"
    EVIDENCE_BASED_RECONSTRUCTION = "evidence_based_reconstruction"
    UNKNOWN_OR_SPECULATIVE = "unknown_or_speculative"


class GeoBasis(str, Enum):
    MODERN_SURVEY = "modern_survey"
    HISTORICAL_ATTESTED = "historical_attested"
    GEOLOGICAL_RECONSTRUCTION = "geological_reconstruction"
    EVIDENCE_BASED_RECONSTRUCTION = "evidence_based_reconstruction"
    UNKNOWN_HISTORICAL = "unknown_historical"
    NOT_APPLICABLE = "not_applicable"


class RendererType(str, Enum):
    GEO_TERRAIN_MAP = "geo_terrain_map"
    HISTORICAL_ENVIRONMENT = "historical_environment"
    SCIENTIFIC_DIAGRAM = "scientific_diagram"
    SPACE_COSMIC = "space_cosmic"
    MECHANICAL_CUTAWAY = "mechanical_cutaway"
    ARCHIVAL_EVIDENCE = "archival_evidence"
    DATA_KINETIC_TYPOGRAPHY = "data_kinetic_typography"


@dataclass(frozen=True)
class TemporalScope:
    label: str
    epoch: EpochCategory
    year_start: float | None = None
    year_end: float | None = None
    years_ago_approx: float | None = None
    is_pre_modern: bool = False
    is_astronomical_deep_time: bool = False
    prohibits_modern_assets: bool = False
    disallowed_anachronisms: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["epoch"] = self.epoch.value
        d["disallowed_anachronisms"] = list(self.disallowed_anachronisms)
        return d


@dataclass(frozen=True)
class UncertaintyDisclosure:
    field_name: str
    note: str
    evidence_tier: EvidenceTier
    confidence_label: str
    must_disclose_on_screen: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["evidence_tier"] = self.evidence_tier.value
        return d


@dataclass(frozen=True)
class EvidenceRequirement:
    kind: str
    description: str
    required_tier: EvidenceTier
    geo_basis: GeoBasis = GeoBasis.NOT_APPLICABLE
    source_hint: str = ""
    fail_closed_if_missing: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["required_tier"] = self.required_tier.value
        d["geo_basis"] = self.geo_basis.value
        return d


@dataclass(frozen=True)
class SceneContext:
    """Universal 10-dimension context contract shared across all specialist renderers."""

    scene_id: str
    narration_text: str
    temporal_scope: TemporalScope
    location_name: str | None
    location_is_primary_visual: bool
    subject_entities: tuple[str, ...]
    event_or_action: str
    technology_and_civilization: str
    environmental_context: str
    geo_basis: GeoBasis
    overall_evidence_tier: EvidenceTier
    confidence_label: str
    reconstruction_required: bool
    reconstruction_rules: tuple[str, ...]
    intended_visual_explanation: str
    evidence_requirements: tuple[EvidenceRequirement, ...] = ()
    uncertainty_disclosures: tuple[UncertaintyDisclosure, ...] = ()
    excluded_claims: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "narration_text": self.narration_text,
            "temporal_scope": self.temporal_scope.to_dict(),
            "location_name": self.location_name,
            "location_is_primary_visual": self.location_is_primary_visual,
            "subject_entities": list(self.subject_entities),
            "event_or_action": self.event_or_action,
            "technology_and_civilization": self.technology_and_civilization,
            "environmental_context": self.environmental_context,
            "geo_basis": self.geo_basis.value,
            "overall_evidence_tier": self.overall_evidence_tier.value,
            "confidence_label": self.confidence_label,
            "reconstruction_required": self.reconstruction_required,
            "reconstruction_rules": list(self.reconstruction_rules),
            "intended_visual_explanation": self.intended_visual_explanation,
            "evidence_requirements": [r.to_dict() for r in self.evidence_requirements],
            "uncertainty_disclosures": [u.to_dict() for u in self.uncertainty_disclosures],
            "excluded_claims": list(self.excluded_claims),
        }


@dataclass(frozen=True)
class SpecialistRenderRequest:
    """Typed handoff packet consumed by any specialist renderer."""

    scene_id: str
    renderer_type: RendererType
    is_implemented: bool
    scene_context: SceneContext
    duration_sec: float
    visual_treatment: str
    camera_directive: str
    disclosure_banner: str
    sync_cues: tuple[dict[str, Any], ...] = ()
    fallback_renderer: RendererType | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "renderer_type": self.renderer_type.value,
            "is_implemented": self.is_implemented,
            "duration_sec": round(self.duration_sec, 3),
            "visual_treatment": self.visual_treatment,
            "camera_directive": self.camera_directive,
            "disclosure_banner": self.disclosure_banner,
            "sync_cues": list(self.sync_cues),
            "fallback_renderer": self.fallback_renderer.value if self.fallback_renderer else None,
            "notes": self.notes,
            "scene_context": self.scene_context.to_dict(),
        }
