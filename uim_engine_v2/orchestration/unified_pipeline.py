"""Phase 4 Unified Topic-to-Documentary Production Orchestrator.

Connects all existing Phase 3.8–3.16 modules with recovered Phase 4 visual
intelligence into one coherent, topic-agnostic pipeline:
  topic -> documentary_brain -> scene_planner (continuity + visual briefs +
  story-aware transitions + creative memory) -> asset_fulfillment (topic-isolated)
  -> parallel_chapter_producer (checkpointed, bounded-memory, cross-chapter tail
  continuity) -> VisualCriticRepairEngine -> assemble_chapters -> final 1080p24 MP4.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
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
from ..editing.gemini_tts import (
    GEMINI_TTS_FALLBACK_MODEL,
    TTSConfig,
    synthesize_with_gemini_tts,
)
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


def synthesize_plan_narration(
    plan: dict[str, Any],
    out_dir: Path,
    *,
    api_key: str,
    voice_name: str = "Charon",
    allow_model_fallback: bool = False,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Synthesize real Gemini TTS narration WAVs for every chapter in a Phase 4.0 plan.

    Never fabricates audio or substitutes unrelated fixtures when credentials or quota fail.
    """
    clean_key = (api_key or "").strip()
    if not clean_key:
        raise ValueError("GEMINI_API_KEY is required for Phase 4.0 narration synthesis; refusing fixture substitution.")

    out_dir = Path(out_dir)
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    effective_cache = cache_dir if cache_dir is not None else (out_dir / "audio_cache")
    effective_cache.mkdir(parents=True, exist_ok=True)

    tts_cfg = TTSConfig(
        voice_name=voice_name,
        style="Calm, authoritative documentary narration, measured natural pace",
        fallback_model=GEMINI_TTS_FALLBACK_MODEL if allow_model_fallback else None,
        allow_free_tier_fallback=allow_model_fallback,
        max_retries=3,
        retry_base_delay_sec=3.0,
    )

    audio_map: dict[str, Path] = {}
    receipts: dict[str, dict[str, Any]] = {}
    measured_durations: dict[str, float] = {}

    for ch in plan.get("chapters") or []:
        cid = str(ch["chapter_id"])
        narration = str(ch.get("narration") or "").strip()
        if not narration:
            # Reconstruct from shot descriptions if chapter-level narration field was omitted
            narration = " ".join(
                str(sh.get("description") or "").strip()
                for sh in (ch.get("shots") or [])
                if str(sh.get("description") or "").strip()
            ).strip()
        if not narration:
            raise ValueError(f"Chapter '{cid}' has empty narration text; cannot synthesize TTS.")

        wav_path = audio_dir / f"{cid}.wav"
        meta = synthesize_with_gemini_tts(
            narration,
            wav_path,
            api_key=clean_key,
            config=tts_cfg,
            cache_dir=effective_cache,
        )
        dur = round(float(meta.get("duration_sec") or _probe_audio_duration(wav_path)), 3)
        audio_map[cid] = wav_path
        measured_durations[cid] = dur
        receipts[cid] = {
            "chapter_id": cid,
            "wav_path": str(wav_path),
            "duration_sec": dur,
            "audio_sha256": meta.get("audio_sha256"),
            "model_used": meta.get("model_used") or tts_cfg.primary_model,
            "voice_name": voice_name,
            "cache_hit": bool(meta.get("cache_hit")),
            "attempts": int(meta.get("attempts") or 0),
            "quota_status": meta.get("quota_status") or "ok",
            "word_count": len(narration.split()),
        }

    total_dur = round(sum(measured_durations.values()), 3)
    return {
        "audio_map": {k: str(v) for k, v in audio_map.items()},
        "measured_durations_sec": measured_durations,
        "total_duration_sec": total_dur,
        "voice_name": voice_name,
        "primary_model": tts_cfg.primary_model,
        "chapters": receipts,
    }


def _relocate_chapter_qa_paths(qa: dict[str, Any], ckpt_path: Path) -> dict[str, Any]:
    """Resolve chapter MP4/SRT/tail paths relative to the downloaded artifact directory when needed."""
    updated = dict(qa)
    base_dir = ckpt_path.parent
    cid = str(updated.get("chapter_id") or "")
    for key, fallback_name in (
        ("mp4_path", f"{cid}.mp4"),
        ("srt_path", f"{cid}.srt"),
        ("tail_frame_path", f"{cid}_tail.png"),
    ):
        raw = updated.get(key)
        if raw and Path(str(raw)).exists():
            continue
        candidate = base_dir / (Path(str(raw)).name if raw else fallback_name)
        if candidate.exists():
            updated[key] = str(candidate)
    return updated


def extract_qa_frames(mp4_path: Path, out_dir: Path, *, count: int = 8) -> list[str]:
    """Extract evenly spaced 1080p PNG frames from a rendered documentary for visual inspection."""
    mp4_path = Path(mp4_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        dur = max(1.0, float((probe.stdout or "").strip()))
    except Exception:
        dur = 10.0

    # Sample opening (1.5s), interior evenly spaced timestamps, and closing (dur - 1.5s)
    n = max(2, int(count))
    timestamps = [round(1.5 + (max(0.5, dur - 3.0) * i / float(n - 1)), 2) for i in range(n)]
    extracted: list[str] = []
    for idx, ts in enumerate(timestamps, start=1):
        out_png = out_dir / f"frame_{idx:02d}_{int(ts):03d}s.png"
        res = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", str(ts), "-i", str(mp4_path),
                "-frames:v", "1", str(out_png),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and out_png.exists():
            extracted.append(str(out_png))
    return extracted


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


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Phase 4.0 parallel documentary production (plan / render-chapter / assemble)."""
    ap = argparse.ArgumentParser(
        description="Phase 4.0 Unified Topic-to-Documentary Production Pipeline."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Research, script, plan visuals, and synthesize Gemini TTS.")
    p_plan.add_argument("--topic", required=True)
    p_plan.add_argument("--category", default="history")
    p_plan.add_argument("--duration", type=float, default=180.0)
    p_plan.add_argument("--out-dir", type=Path, required=True)
    p_plan.add_argument("--voice", default="Charon")
    p_plan.add_argument("--allow-model-fallback", action="store_true")
    p_plan.add_argument("--no-network-research", action="store_true")

    p_ren = sub.add_parser("render-chapter", help="Render one chapter on CPU with zero Gemini calls.")
    p_ren.add_argument("--plan-dir", type=Path, required=True)
    p_ren.add_argument("--chapter-id", required=True)
    p_ren.add_argument("--chapter-index", type=int, default=None)
    p_ren.add_argument("--out-dir", type=Path, required=True)
    p_ren.add_argument("--width", type=int, default=1920)
    p_ren.add_argument("--height", type=int, default=1080)
    p_ren.add_argument("--fps", type=int, default=24)
    p_ren.add_argument("--workers", type=int, default=0)

    p_asm = sub.add_parser("assemble", help="Assemble chapters with bookends, mix, subtitles, and validation.")
    p_asm.add_argument("--plan-dir", type=Path, required=True)
    p_asm.add_argument("--chapters-dir", type=Path, required=True)
    p_asm.add_argument("--out-dir", type=Path, required=True)
    p_asm.add_argument("--no-music-mix", action="store_true")
    p_asm.add_argument("--no-bookends", action="store_true")
    p_asm.add_argument("--no-subtitles", action="store_true")
    p_asm.add_argument("--qa-frames", type=int, default=8)

    args = ap.parse_args(argv)

    if args.cmd == "plan":
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        plan = build_autonomous_topic_plan(
            topic=args.topic,
            category=args.category,
            target_duration_sec=args.duration,
            allow_network_research=not args.no_network_research,
            creative_memory_path=out_dir / "creative_memory.json",
            research_cache_dir=out_dir / "research_cache",
        )
        # Always persist plan before TTS so diagnostics are available if TTS quota fails
        (out_dir / "executable_plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        tts_summary = synthesize_plan_narration(
            plan,
            out_dir,
            api_key=api_key,
            voice_name=args.voice,
            allow_model_fallback=bool(args.allow_model_fallback),
        )
        (out_dir / "tts_receipts.json").write_text(json.dumps(tts_summary, indent=2) + "\n", encoding="utf-8")

        summary = {
            "pipeline": "phase40_unified_pipeline",
            "episode_id": plan.get("episode_id"),
            "topic": plan.get("topic"),
            "category": plan.get("category"),
            "target_duration_sec": args.duration,
            "measured_tts_duration_sec": tts_summary["total_duration_sec"],
            "chapters": [c["chapter_id"] for c in (plan.get("chapters") or [])],
            "total_shots": sum(len(c.get("shots") or []) for c in (plan.get("chapters") or [])),
            "evidence_count": len((plan.get("evidence_graph") or {}).get("claims") or []),
            "contamination_audit": (plan.get("evidence_graph") or {}).get("contamination_audit") or {},
            "tts_voice": args.voice,
            "tts_primary_model": tts_summary["primary_model"],
        }
        (out_dir / "plan_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return 0

    if args.cmd == "render-chapter":
        plan_dir = Path(args.plan_dir)
        plan = json.loads((plan_dir / "executable_plan.json").read_text(encoding="utf-8"))
        chapters = plan.get("chapters") or []
        ch_idx = args.chapter_index
        if ch_idx is None:
            ch_idx = next(
                (i for i, c in enumerate(chapters) if str(c.get("chapter_id")) == args.chapter_id),
                None,
            )
            if ch_idx is None:
                raise ValueError(f"Chapter '{args.chapter_id}' not found in executable_plan.json.")
        wav_path = plan_dir / "audio" / f"{args.chapter_id}.wav"
        if not wav_path.exists():
            raise FileNotFoundError(f"Missing real Gemini TTS WAV for chapter '{args.chapter_id}': {wav_path}")

        qa = render_chapter_job(
            plan=plan,
            chapter_id=args.chapter_id,
            chapter_index=int(ch_idx),
            audio_wav=wav_path,
            bundle_dirs=[],
            out_dir=Path(args.out_dir),
            width=args.width,
            height=args.height,
            fps=args.fps,
            workers=args.workers,
            geo_cache_dir=plan_dir / "geo_cache",
            allow_geo_network=True,
        )
        print(json.dumps(qa, indent=2))
        return 0 if qa.get("status") == "PASS" else 2

    if args.cmd == "assemble":
        plan_dir = Path(args.plan_dir)
        chapters_dir = Path(args.chapters_dir)
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        plan = json.loads((plan_dir / "executable_plan.json").read_text(encoding="utf-8"))

        ckpt_files = sorted(chapters_dir.rglob("*_checkpoint.json"))
        if not ckpt_files:
            raise FileNotFoundError(f"No chapter checkpoint files found under {chapters_dir}")
        chapter_qas = [
            _relocate_chapter_qa_paths(json.loads(p.read_text(encoding="utf-8")), p)
            for p in ckpt_files
        ]

        ev_sources = (plan.get("evidence_graph") or {}).get("sources") or []
        src_domains = sorted({str(s.get("host") or "") for s in ev_sources if s.get("host")})
        ep_id = str(plan.get("episode_id") or "uim_documentary")
        final_qa = assemble_chapters(
            chapter_qas=chapter_qas,
            out_dir=out_dir,
            episode_id=ep_id,
            topic=str(plan.get("topic") or ""),
            category=str(plan.get("category") or ""),
            source_domains=src_domains,
            enable_music_mix=not args.no_music_mix,
            include_bookends=not args.no_bookends,
            embed_subtitles=not args.no_subtitles,
            run_full_validation=True,
        )

        # Extract representative frames and gather chapter contact sheets for visual QA
        final_mp4 = Path(final_qa["final_mp4_path"])
        if final_mp4.exists() and args.qa_frames > 0:
            final_qa["qa_frames"] = extract_qa_frames(final_mp4, out_dir / "qa_frames", count=args.qa_frames)

        cs_dest = out_dir / "contact_sheets"
        cs_dest.mkdir(parents=True, exist_ok=True)
        for cs in sorted(chapters_dir.rglob("*_contact_sheet.png")):
            shutil.copy2(cs, cs_dest / cs.name)

        (out_dir / f"{ep_id}_final_qa.json").write_text(json.dumps(final_qa, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(final_qa, indent=2))
        val = final_qa.get("full_validation") or {}
        passed = (final_qa.get("status") == "PASS") and bool(val.get("passed"))
        return 0 if passed else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
