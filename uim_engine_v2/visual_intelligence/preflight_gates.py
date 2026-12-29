"""Phase 3.13 — Unified Shadow-Mode Visual Intelligence Preflight Gates CLI.

Runs Slideshow Risk Scorer, Shot Variation Linter, and Plan Completeness Audit
together without blocking rendering or modifying input plan files.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any

from .shot_variation_linter import lint_shot_variation
from .slideshow_risk import assess_plan_completeness, score_slideshow_risk


def evaluate_plan_preflight(plan: Any, *, genre: str | None = None) -> dict[str, Any]:
    """Run shadow-mode preflight gates and return machine-readable report."""
    t0 = time.perf_counter()
    slideshow = score_slideshow_risk(plan, genre=genre)
    variation = lint_shot_variation(plan, genre=genre)
    completeness = assess_plan_completeness(plan)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    combined_fp = list(dict.fromkeys(
        slideshow.get("false_positive_indicators", []) + variation.get("exemptions", [])
    ))

    return {
        "schema": "uim.visual_intelligence_preflight.v1",
        "mode": "shadow",
        "blocking": False,
        "genre": slideshow.get("genre", genre or "default"),
        "shot_count": slideshow.get("shot_count", 0),
        "elapsed_ms": round(elapsed_ms, 3),
        "slideshow_risk": slideshow,
        "shot_variation": variation,
        "plan_completeness": completeness,
        "false_positive_indicators": combined_fp,
        "summary": {
            "slideshow_score": slideshow.get("average_score", 0.0),
            "slideshow_verdict": slideshow.get("verdict", "unknown"),
            "variation_score": variation.get("variation_score", 0.0),
            "variation_verdict": variation.get("verdict", "unknown"),
            "warning_count": len(variation.get("warnings", [])),
            "problem_shot_count": len(slideshow.get("problem_shots", [])),
            "granularity": completeness.get("granularity", "empty"),
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run UIM Phase 3.13 visual intelligence preflight gates (shadow mode).")
    ap.add_argument("--plan", type=Path, required=True, help="Path to episode or canonical plan JSON.")
    ap.add_argument("--genre", type=str, default=None, help="Optional genre override.")
    ap.add_argument("--out", type=Path, default=None, help="Optional output JSON report path.")
    args = ap.parse_args(argv)

    plan_data = json.loads(args.plan.read_text(encoding="utf-8"))
    report = evaluate_plan_preflight(plan_data, genre=args.genre)
    report["plan_file"] = str(args.plan)
    rendered = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
