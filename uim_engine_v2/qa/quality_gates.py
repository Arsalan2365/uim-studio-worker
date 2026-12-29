"""Eight independent quality gates for UniverseInMinute Studio V2 (Phase 3.8).

Clearly separates verification tiers:
  - IMPLEMENTED
  - UNIT_TESTED
  - API_VERIFIED
  - PRODUCTION_RENDERED

A passing unit test is never reported as proof of cinematic quality.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class GateResult:
    gate: str
    passed: bool
    evidence_tier: str  # IMPLEMENTED | UNIT_TESTED | API_VERIFIED | PRODUCTION_RENDERED
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class QualityReport:
    episode_id: str
    gates: list[GateResult]
    all_passed: bool
    production_ready: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_documentary_quality_gates(
    episode_id: str,
    *,
    chapter_count: int,
    has_distinct_narrative_roles: bool,
    provenance_complete: bool,
    all_sources_attributed: bool,
    visual_relevance_ratio: float,
    contact_sheet_inspected: bool,
    visual_art_director_passed: bool,
    loudness_lufs: float | None = None,
    true_peak_dbtp: float | None = None,
    av_drift_sec: float | None = None,
    black_frames: int = 0,
    freeze_segments_d1: int = 0,
    duplicate_plates: int = 0,
    mp4_exists: bool = False,
    mp4_sha256: str | None = None,
    is_live_production_render: bool = False,
) -> QualityReport:
    """Evaluate all 8 independent documentary QA gates with explicit evidence tiers."""
    tier = "PRODUCTION_RENDERED" if is_live_production_render else "UNIT_TESTED"

    audio_ok = (
        loudness_lufs is not None
        and -16.0 <= loudness_lufs <= -12.0
        and true_peak_dbtp is not None
        and true_peak_dbtp <= -1.0
    )
    sync_ok = av_drift_sec is not None and av_drift_sec <= 0.25
    visual_q_ok = contact_sheet_inspected and visual_art_director_passed
    dup_freeze_ok = black_frames == 0 and duplicate_plates == 0 and freeze_segments_d1 <= 20
    export_ok = mp4_exists and bool(mp4_sha256)

    gates = [
        GateResult(
            gate="narrative_coherence",
            passed=(chapter_count >= 1 and has_distinct_narrative_roles),
            evidence_tier=tier,
            detail="Chapters follow structured narrative progression without duplicate adjacent roles.",
            metrics={"chapter_count": chapter_count, "distinct_roles": has_distinct_narrative_roles},
        ),
        GateResult(
            gate="factual_provenance",
            passed=(provenance_complete and all_sources_attributed),
            evidence_tier=tier,
            detail="All factual plates/sources carry provenance and uncertainty disclosures.",
            metrics={"provenance_complete": provenance_complete, "all_sources_attributed": all_sources_attributed},
        ),
        GateResult(
            gate="visual_relevance",
            passed=(visual_relevance_ratio >= 0.8),
            evidence_tier=tier,
            detail="Visual renderer selection and assets align to topic category requirements.",
            metrics={"visual_relevance_ratio": round(visual_relevance_ratio, 3)},
        ),
        GateResult(
            gate="visual_quality",
            passed=visual_q_ok,
            evidence_tier="PRODUCTION_RENDERED" if visual_q_ok and is_live_production_render else "IMPLEMENTED",
            detail="Requires actual rendered frame/contact-sheet art-director inspection; unit tests alone do not pass.",
            metrics={"contact_sheet_inspected": contact_sheet_inspected, "art_director_passed": visual_art_director_passed},
        ),
        GateResult(
            gate="audio_quality",
            passed=audio_ok,
            evidence_tier=tier,
            detail="Master loudness must target -14 LUFS (-16 to -12) with true peak <= -1.0 dBTP.",
            metrics={"loudness_lufs": loudness_lufs, "true_peak_dbtp": true_peak_dbtp},
        ),
        GateResult(
            gate="synchronization",
            passed=sync_ok,
            evidence_tier=tier,
            detail="A/V duration drift must remain <= 0.25 s.",
            metrics={"av_drift_sec": av_drift_sec},
        ),
        GateResult(
            gate="duplicate_freeze",
            passed=dup_freeze_ok,
            evidence_tier=tier,
            detail="Zero black frames, zero unintended duplicate plates, <= 20 1s freeze holds.",
            metrics={
                "black_frames": black_frames,
                "duplicate_plates": duplicate_plates,
                "freeze_segments_d1": freeze_segments_d1,
            },
        ),
        GateResult(
            gate="export_integrity",
            passed=export_ok,
            evidence_tier=tier,
            detail="Final MP4 exists on disk with verified SHA-256 checksum.",
            metrics={"mp4_exists": mp4_exists, "has_sha256": bool(mp4_sha256)},
        ),
    ]

    all_passed = all(g.passed for g in gates)
    return QualityReport(
        episode_id=episode_id,
        gates=gates,
        all_passed=all_passed,
        production_ready=(all_passed and is_live_production_render),
    )
