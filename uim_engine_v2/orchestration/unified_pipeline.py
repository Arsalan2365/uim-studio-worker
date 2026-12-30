"""Phase 4 Unified Topic-to-Documentary Production Orchestrator.

Connects all existing Phase 3.8–3.16 modules with recovered Phase 4 visual
intelligence into one coherent, topic-agnostic pipeline:
  topic -> documentary_brain -> scene_planner (continuity + visual briefs +
  story-aware transitions + creative memory) -> asset_fulfillment (topic-isolated)
  -> parallel_chapter_producer (checkpointed, bounded-memory, cross-chapter tail
  continuity) -> VisualCriticRepairEngine -> assemble_chapters -> final 1080p24 MP4.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..autonomous.documentary_brain import (
    _deterministic_evidence_script,
    _probe_audio_duration,
    build_evidence_graph,
    build_researched_documentary_script,
    compute_adaptive_chapter_structure,
    compute_chapter_structure,
    fetch_wikipedia_evidence,
    gather_public_research,
)
from ..cinematic.transition_director import audit_episode_transitions
from ..planning.scene_planner import build_executable_scene_plan
from ..visual_intelligence.creative_memory import CreativeMemoryStore
from .parallel_chapter_producer import assemble_chapters, render_chapter_job


def build_autonomous_topic_plan(
    *,
    topic: str,
    category: str = "history",
    target_duration_sec: float = 180.0,
    episode_id: str | None = None,
    allow_network_research: bool = False,
    creative_memory_path: Path | None = None,
    research_cache_dir: Path | None = None,
    words_per_minute: float | None = None,
    measured_tts_durations_sec: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Generate a complete executable documentary plan from ONLY a topic string."""
    ep_id = episode_id or f"uim_{topic.lower().replace(' ', '_')[:28]}"
    chapter_specs = compute_adaptive_chapter_structure(target_duration_sec)
    research = gather_public_research(
        topic,
        category=category,
        allow_network=allow_network_research,
        target_duration_sec=target_duration_sec,
        research_cache_dir=research_cache_dir,
    )
    evidence_graph = build_evidence_graph(
        topic,
        research.get("sources") or [],
        archival_media_records=research.get("archival_media_records") or [],
        category=category,
        target_duration_sec=target_duration_sec,
    )
    researched_script = build_researched_documentary_script(
        topic=topic,
        chapter_specs=chapter_specs,
        evidence_graph=evidence_graph,
        category=category,
        network_status=str(research.get("network_status") or "live_verified"),
        allocate_by_supported_duration=bool(allow_network_research or research.get("cache_hit")),
        words_per_minute=words_per_minute,
        measured_tts_durations_sec=measured_tts_durations_sec,
    )
    chapters_raw = researched_script.get("chapters") or []
    episode_payload = {
        "episode_id": ep_id,
        "topic": topic,
        "category": category,
        "evidence_graph": evidence_graph,
        "chapters": [
            {
                "chapter_id": str(c.get("chapter_id") or f"c{i + 1:02d}"),
                "title": str(c.get("title") or f"Chapter {i + 1}"),
                "narration": str(c.get("narration") or c.get("text") or ""),
                "target_duration_sec": float(c.get("target_duration_sec") or (target_duration_sec / max(1, len(chapters_raw)))),
                "claim_ids": list(c.get("claim_ids") or []),
                "evidence_ids": list(c.get("evidence_ids") or []),
                "source_urls": list(c.get("source_urls") or []),
            }
            for i, c in enumerate(chapters_raw)
        ],
    }
    memory = CreativeMemoryStore(creative_memory_path) if creative_memory_path else None
    plan = build_executable_scene_plan(episode_payload, run_preflight=True, creative_memory=memory)
    plan["research_metadata"] = {
        "network_mode": research.get("network_mode"),
        "network_status": research.get("network_status"),
        "cache_hit": bool(research.get("cache_hit")),
        "retrieval_date": research.get("retrieval_date"),
        "skipped_missing_abstract_count": int(research.get("skipped_missing_abstract_count") or 0),
        "errors": research.get("errors") or [],
    }
    plan["evidence_graph"] = evidence_graph
    plan["narrative_structure"] = researched_script.get("narrative_structure")
    plan["opening_strategy"] = researched_script.get("opening_strategy")
    plan["script_metrics"] = researched_script.get("metrics") or {}
    plan["quality_evaluation"] = researched_script.get("quality_evaluation") or {}
    plan["transition_audit"] = audit_episode_transitions(plan)
    if memory is not None:
        memory.record_episode_plan(plan)
    return plan


def run_topic_to_documentary(
    *,
    plan: dict[str, Any],
    audio_map: dict[str, Path],
    out_dir: Path,
    bundle_dirs_by_chapter: dict[str, list[Path]] | None = None,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    workers: int = 0,
    geo_cache_dir: Path | None = None,
    allow_geo_network: bool = True,
    internal_3d_scale: float = 1.0,
    creative_memory_path: Path | None = None,
    enable_music_mix: bool = False,
    include_bookends: bool = False,
    embed_subtitles: bool = False,
    run_full_validation: bool = False,
) -> dict[str, Any]:
    """Execute checkpointed chapter rendering with cross-chapter tail-frame continuity and final assembly."""
    out_dir = Path(out_dir)
    chapters_dir = out_dir / "chapters"
    final_dir = out_dir / "final"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    final_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "executable_plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    chapter_qas: list[dict[str, Any]] = []
    measured_chapter_durations: dict[str, float] = {}
    prev_tail_frame: Path | None = None
    for idx, ch in enumerate(plan.get("chapters") or []):
        cid = str(ch["chapter_id"])
        wav = audio_map.get(cid)
        if wav is None or not Path(wav).exists():
            raise FileNotFoundError(f"Missing real narration WAV for chapter '{cid}': {wav}")
        try:
            measured_chapter_durations[cid] = round(float(_probe_audio_duration(Path(wav))), 2)
        except Exception:
            pass
        bdirs = (bundle_dirs_by_chapter or {}).get(cid) or []
        qa = render_chapter_job(
            plan=plan,
            chapter_id=cid,
            chapter_index=idx,
            audio_wav=Path(wav),
            bundle_dirs=bdirs,
            out_dir=chapters_dir / cid,
            width=width,
            height=height,
            fps=fps,
            workers=workers,
            incoming_tail_frame_path=prev_tail_frame,
            geo_cache_dir=geo_cache_dir,
            allow_geo_network=allow_geo_network,
            internal_3d_scale=internal_3d_scale,
        )
        chapter_qas.append(qa)
        tail_p = qa.get("tail_frame_path")
        prev_tail_frame = Path(tail_p) if tail_p and Path(tail_p).exists() else None

    # Persist episode-level checkpoint after all chapters succeed
    ep_ckpt_path = out_dir / "episode_checkpoint.json"
    ep_ckpt_path.write_text(
        json.dumps(
            {
                "episode_id": str(plan.get("episode_id") or "uim_documentary"),
                "topic": str(plan.get("topic") or ""),
                "chapters_completed": [q["chapter_id"] for q in chapter_qas],
                "chapter_sha256s": {q["chapter_id"]: q.get("mp4_sha256") for q in chapter_qas},
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    ev_sources = (plan.get("evidence_graph") or {}).get("sources") or []
    src_domains = sorted({str(s.get("host") or "") for s in ev_sources if s.get("host")})
    final_qa = assemble_chapters(
        chapter_qas=chapter_qas,
        out_dir=final_dir,
        episode_id=str(plan.get("episode_id") or "uim_documentary"),
        topic=str(plan.get("topic") or ""),
        category=str(plan.get("category") or ""),
        source_domains=src_domains,
        enable_music_mix=enable_music_mix,
        include_bookends=include_bookends,
        embed_subtitles=embed_subtitles,
        run_full_validation=run_full_validation,
    )
    if measured_chapter_durations:
        total_meas = round(sum(measured_chapter_durations.values()), 2)
        final_qa["measured_tts_durations_sec"] = measured_chapter_durations
        final_qa["measured_total_duration_sec"] = total_meas
        wc = int((plan.get("script_metrics") or {}).get("word_count") or 0)
        if total_meas > 0 and wc > 0:
            final_qa["measured_effective_wpm"] = round((wc / total_meas) * 60.0, 2)
    if creative_memory_path is not None:
        CreativeMemoryStore(creative_memory_path).record_episode_plan(plan)
    return final_qa
