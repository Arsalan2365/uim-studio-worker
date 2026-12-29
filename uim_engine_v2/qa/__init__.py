"""Phase 3.8 independent 8-gate documentary quality validation."""

from .quality_gates import (
    GateResult,
    QualityReport,
    evaluate_documentary_quality_gates,
)

__all__ = [
    "GateResult",
    "QualityReport",
    "evaluate_documentary_quality_gates",
]
