"""Resumable long-form documentary orchestrator (adapted from V3 16_orchestrator_60min.py).

Adapts the proven V3 capabilities to V2 contracts:
- Atomic checkpointed EpisodeState (handoff_state.json via tmp + os.replace)
- Per-chapter state machine (pending -> narrated -> rendered -> qa_passed | failed)
- Resume without repeating already-passed chapters or re-spending TTS quota
- Failure isolation and bounded retries per chapter
- Deterministic lossless FFmpeg concat stitching command
- Clean domain-only attribution helper (no full query/path clutter)
- Final production package manifest with SHA-256 verification
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

VALID_CHAPTER_STATUSES = {"pending", "planned", "narrated", "rendered", "qa_passed", "failed"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def extract_clean_domain(url: str) -> str:
    """Return ONLY the bare domain name (e.g. 'nasa.gov'), never full path/query."""
    raw = (url or "").strip()
    if not raw:
        return "source.org"
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.netloc or parsed.path.split("/")[0]).lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host or "source.org"


@dataclass
class ChapterState:
    chapter_id: str
    chapter_index: int
    title: str
    target_duration_sec: float
    renderer: str
    status: str = "pending"
    attempts: int = 0
    wav_path: str | None = None
    mp4_path: str | None = None
    wav_sha256: str | None = None
    mp4_sha256: str | None = None
    last_error: str | None = None
    updated_at: str = field(default_factory=_utc_now_iso)


@dataclass
class EpisodeState:
    episode_id: str
    topic: str
    category: str
    target_duration_sec: float
    color_system: dict[str, str]
    chapters: list[ChapterState] = field(default_factory=list)
    final_mp4_path: str | None = None
    final_mp4_sha256: str | None = None
    schema_version: str = "3.8"
    updated_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_blueprint(cls, episode_id: str, blueprint: dict[str, Any]) -> "EpisodeState":
        ch_states = [
            ChapterState(
                chapter_id=str(ch["chapter_id"]),
                chapter_index=int(ch["chapter_index"]),
                title=str(ch["title"]),
                target_duration_sec=float(ch["target_duration_sec"]),
                renderer=str(ch["renderer"]),
            )
            for ch in blueprint.get("chapter_plans", [])
        ]
        return cls(
            episode_id=episode_id,
            topic=str(blueprint["topic"]),
            category=str(blueprint["category"]),
            target_duration_sec=float(blueprint["target_duration_sec"]),
            color_system=dict(blueprint.get("color_system", {})),
            chapters=ch_states,
        )


def save_episode_state(state: EpisodeState, state_path: Path) -> Path:
    """Atomically persist EpisodeState JSON using a temp file + os.replace."""
    state.updated_at = _utc_now_iso()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state.to_dict(), indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix=".uim_state_", suffix=".json", dir=str(state_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, state_path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return state_path


def load_episode_state(state_path: Path) -> EpisodeState:
    data = json.loads(state_path.read_text(encoding="utf-8"))
    chapters = [ChapterState(**ch) for ch in data.get("chapters", [])]
    return EpisodeState(
        episode_id=data["episode_id"],
        topic=data["topic"],
        category=data["category"],
        target_duration_sec=float(data["target_duration_sec"]),
        color_system=dict(data.get("color_system", {})),
        chapters=chapters,
        final_mp4_path=data.get("final_mp4_path"),
        final_mp4_sha256=data.get("final_mp4_sha256"),
        schema_version=data.get("schema_version", "3.8"),
        updated_at=data.get("updated_at", _utc_now_iso()),
    )


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_resumable_chapters(
    state: EpisodeState,
    state_path: Path,
    worker_fn: Callable[[ChapterState], dict[str, Any]],
    max_retries_per_chapter: int = 2,
    stop_on_failure: bool = False,
) -> dict[str, Any]:
    """Execute chapters incrementally with checkpointing, retry caps, and resume.

    Any chapter already in status 'qa_passed' is strictly skipped so successful
    chapters (and TTS API calls) are never repeated on resume.
    """
    skipped: list[str] = []
    succeeded: list[str] = []
    failed: list[str] = []

    for ch in state.chapters:
        if ch.status == "qa_passed":
            skipped.append(ch.chapter_id)
            continue

        last_err: str | None = None
        passed = False
        for _ in range(max(1, max_retries_per_chapter + 1)):
            ch.attempts += 1
            ch.updated_at = _utc_now_iso()
            save_episode_state(state, state_path)
            try:
                res = worker_fn(ch)
                ch.wav_path = res.get("wav_path", ch.wav_path)
                ch.mp4_path = res.get("mp4_path", ch.mp4_path)
                ch.wav_sha256 = res.get("wav_sha256", ch.wav_sha256)
                ch.mp4_sha256 = res.get("mp4_sha256", ch.mp4_sha256)
                ch.status = str(res.get("status", "qa_passed"))
                if ch.status not in VALID_CHAPTER_STATUSES:
                    raise ValueError(f"Invalid chapter status: {ch.status}")
                ch.last_error = None
                ch.updated_at = _utc_now_iso()
                save_episode_state(state, state_path)
                if ch.status == "qa_passed":
                    succeeded.append(ch.chapter_id)
                    passed = True
                    break
                last_err = f"Unexpected terminal status: {ch.status}"
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                ch.status = "failed"
                ch.last_error = last_err
                ch.updated_at = _utc_now_iso()
                save_episode_state(state, state_path)

        if not passed:
            ch.status = "failed"
            ch.last_error = last_err
            save_episode_state(state, state_path)
            failed.append(ch.chapter_id)
            if stop_on_failure:
                break

    return {
        "episode_id": state.episode_id,
        "total_chapters": len(state.chapters),
        "skipped_already_passed": skipped,
        "succeeded": succeeded,
        "failed": failed,
        "all_passed": len(failed) == 0 and all(c.status == "qa_passed" for c in state.chapters),
    }


def write_concat_list(chapter_mp4s: list[Path], concat_list_path: Path) -> Path:
    concat_list_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"file '{p.resolve().as_posix()}'" for p in chapter_mp4s]
    concat_list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return concat_list_path


def build_concat_stitch_command(concat_list_path: Path, output_mp4: Path) -> list[str]:
    """Build deterministic lossless FFmpeg concat demuxer command."""
    return [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list_path),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]


def build_final_package_manifest(
    state: EpisodeState,
    qa_gates: dict[str, Any],
    final_mp4: Path | None = None,
) -> dict[str, Any]:
    """Build a verifiable Phase 3.8 production package manifest."""
    mp4_sha = None
    mp4_bytes = None
    if final_mp4 is not None and final_mp4.is_file():
        mp4_sha = _sha256_file(final_mp4)
        mp4_bytes = final_mp4.stat().st_size
    return {
        "schema_version": "3.8",
        "episode_id": state.episode_id,
        "topic": state.topic,
        "category": state.category,
        "target_duration_sec": state.target_duration_sec,
        "chapter_count": len(state.chapters),
        "chapters_passed": sum(1 for c in state.chapters if c.status == "qa_passed"),
        "final_mp4": final_mp4.name if final_mp4 else None,
        "final_mp4_bytes": mp4_bytes,
        "final_mp4_sha256": mp4_sha,
        "qa_gates": qa_gates,
        "generated_at": _utc_now_iso(),
    }
