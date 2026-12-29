"""CLI entrypoint for Phase 3.9 centralized autonomous planning job."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from .documentary_brain import build_autonomous_episode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 3.9 Autonomous Documentary Planner (Topic + Duration -> Canonical Plan).")
    ap.add_argument("--topic", required=True)
    ap.add_argument("--category", default="technology")
    ap.add_argument("--duration", type=float, default=300.0)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--voice", default="Charon")
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--no-assets", action="store_true")
    ap.add_argument("--max-tts-revisions", type=int, default=1)
    args = ap.parse_args(argv)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip() or None
    plan = build_autonomous_episode(
        topic=args.topic,
        category=args.category,
        target_duration_sec=args.duration,
        out_dir=Path(args.out_dir),
        api_key=api_key,
        voice_name=args.voice,
        synthesize_tts=not args.no_tts,
        max_tts_revisions=args.max_tts_revisions,
        allow_network_assets=not args.no_assets,
    )
    print(json.dumps({
        "topic": plan["topic"],
        "category": plan["category"],
        "target_duration_sec": plan["target_duration_sec"],
        "actual_narration_duration_sec": plan["actual_narration_duration_sec"],
        "duration_drift_pct": plan["duration_drift_pct"],
        "chapters": [c["chapter_id"] for c in plan["chapters"]],
        "total_shots": plan["total_shots"],
        "evidence_count": plan["evidence_count"],
        "script_mode": plan["script_generation"].get("script_mode"),
        "asset_total": plan["asset_acquisition_report"].get("total_assets"),
        "isolated": plan["asset_isolation"].get("isolated"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
