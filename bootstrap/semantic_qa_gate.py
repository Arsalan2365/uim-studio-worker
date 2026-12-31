#!/usr/bin/env python3
"""Fail-closed production checks for the canonical documentary QA manifest.

This gate validates claims already emitted by the engine. It deliberately does not
pretend to measure narration/visual semantic similarity: that requires per-shot
narration spans and visual evidence from the engine's visual critic.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def fail(message: str) -> None:
    print(f"[VISUAL-QA GATE: FAIL] {message}", file=sys.stderr)


def main(path: str) -> int:
    qa_path = Path(path)
    if not qa_path.is_file():
        fail(f"QA manifest missing: {qa_path}")
        return 2
    try:
        qa = json.loads(qa_path.read_text(encoding="utf-8"))
    except Exception as exc:
        fail(f"QA manifest is not valid JSON: {exc}")
        return 2

    errors: list[str] = []
    if qa.get("status") != "PASS":
        errors.append(f"engine QA status is {qa.get('status')!r}, not PASS")

    chapters = qa.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        errors.append("no chapter QA records found")
        chapters = []

    total_shots = 0
    inspected_shots = 0
    for chapter in chapters:
        cid = chapter.get("chapter_id", "<unknown>")
        if chapter.get("status") != "PASS":
            errors.append(f"{cid}: chapter status is {chapter.get('status')!r}")
        fulfillment = chapter.get("fulfillment_summary") or {}
        unfulfilled = int(fulfillment.get("unfulfilled_archival", 0) or 0)
        if unfulfilled:
            errors.append(f"{cid}: {unfulfilled} archival shot(s) were left unfulfilled")

        dispatch = chapter.get("dispatch_log") or []
        critic = chapter.get("visual_critic") or {}
        dispatched = len(dispatch)
        inspected = int(critic.get("shots_inspected", 0) or 0)
        total_shots += dispatched
        inspected_shots += inspected
        if not critic.get("enabled"):
            errors.append(f"{cid}: visual critic was not enabled")
        if inspected < dispatched:
            errors.append(
                f"{cid}: visual critic inspected {inspected}/{dispatched} dispatched shots"
            )

        for shot in dispatch:
            shot_id = shot.get("shot_id", "<unknown>")
            note = str(shot.get("dispatch_note", "")).lower()
            if any(term in note for term in (
                "unresolved coordinates", "coordinates unresolved",
                "location unresolved", "geocode failed",
            )):
                errors.append(f"{cid}/{shot_id}: unresolved geographic location")

        defects = critic.get("defect_records") or []
        if defects:
            errors.append(f"{cid}: visual critic recorded {len(defects)} unresolved defect(s)")

    summary = qa.get("visual_critic_summary") or {}
    if int(summary.get("shots_inspected", 0) or 0) < total_shots:
        errors.append(
            "episode visual critic summary does not cover all dispatched shots "
            f"({summary.get('shots_inspected', 0)}/{total_shots})"
        )

    if errors:
        for item in errors:
            fail(item)
        print("[VISUAL-QA GATE] refusing to publish this MP4 as a completed production.")
        return 1

    print(
        "[VISUAL-QA GATE: PASS] "
        f"{len(chapters)} chapters, {total_shots} dispatched shots, "
        f"{inspected_shots} chapter-level inspections; no unfulfilled archival shots."
    )
    print(
        "[VISUAL-QA GATE: LIMITATION] This manifest alone cannot prove semantic "
        "narration-to-visual fidelity or detect irrelevant on-screen copy."
    )
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: semantic_qa_gate.py PATH_TO_FINAL_QA_JSON")
    raise SystemExit(main(sys.argv[1]))
