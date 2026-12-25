"""UniverseInMinute v2.4 — FULL Hybrid Dynamic Documentary Engine (Zero Shortcuts).

Wires EVERY real planned module together for ANY topic, ANY of the 7 niches, ANY duration:
1. Live YouTube Data API v3 Outlier Scan (RSS-first quota shield).
2. AI Director script & beats via 00_model_router.py (Helium / Hydrogen priority).
3. 5-Layer Smart Entity-First Fetcher (03_multi_source_fetcher.py) — ZERO style-word bugs,
   Wikipedia entity-first + NASA/Wikimedia/LOC relevance scoring.
4. Permanent Charon TTS (06_tts_captions_stitch.py) + duration-weighted word captions.
5. Dynamic procedural ambient score & foley SFX (02_audio_spine_v2.py) mixed UNDER Charon VO.
6. REAL 1080p MagnatesMedia Hybrid Compositor (05_hybrid_compositor.py):
   - Main 16:9 (1920x1080) documentary + 6-frame probe sheet
   - NATIVE 9:16 (1080x1920) vertical Short (INDEPENDENT layout — ZERO center-crop!)
     + 6-frame Short probe sheet + safe-margin burned-in ASS captions!
7. Outlier-grounded CTR title, golden 0%-overlap thumbnails, SEO description, tags, pinned comment.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent

VALID_LAYOUTS = [
    "newspaper_stamp",
    "hero_contrast_title",
    "evidence_board_string",
    "full_bleed_hero",
    "stat_counter_slam",
    "timeline_track",
    "cinematic_split_compare",
    "spotlight_quote_card",
]


def _compute_dhash(path: str) -> int | None:
    try:
        im = Image.open(path).convert("L").resize((9, 8), Image.BILINEAR)
        px = np.asarray(im, dtype=np.int16)
        diff = px[:, 1:] > px[:, :-1]
        bits = 0
        for v in diff.flatten():
            bits = (bits << 1) | int(v)
        return bits
    except Exception:
        return None


def _dhash_dist(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def select_anti_repeat_layouts(count: int, seed_text: str, window: int = 3) -> list[str]:
    """Selects distinct layouts per topic, banning the last `window` layouts."""
    rng = np.random.default_rng(abs(hash(seed_text)) % (2**31 - 1) or 42)
    chosen: list[str] = []
    for _ in range(max(0, count)):
        banned = set(chosen[-window:])
        candidates = [l for l in VALID_LAYOUTS if l not in banned]
        if not candidates:
            candidates = [l for l in VALID_LAYOUTS if l != (chosen[-1] if chosen else None)] or VALID_LAYOUTS
        chosen.append(str(candidates[int(rng.integers(0, len(candidates)))]))
    return chosen


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mix_vo_and_score(vo_wav: str, score_wav: str, out_wav: str) -> bool:
    """Mix Charon VO (full clarity) with procedural ambient score/SFX bed (ducked -17 dB)."""
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", vo_wav,
        "-i", score_wav,
        "-filter_complex",
        "[0:a]volume=1.0[vo];[1:a]volume=0.14[bed];[vo][bed]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[out]",
        "-map", "[out]",
        "-ar", "24000",
        "-ac", "1",
        out_wav,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000


def _burn_ass_captions(in_mp4: str, ass_path: str, out_mp4: str) -> bool:
    if not ass_path or not os.path.exists(ass_path):
        return False
    ass_esc = ass_path.replace("\\", "/").replace(":", "\\:")
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", in_mp4,
        "-vf", f"ass='{ass_esc}'",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        out_mp4,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 5000


def _make_safe_ass(
    chunks: list[dict[str, Any]],
    out_path: str,
    play_res_x: int,
    play_res_y: int,
    font_size: int,
    margin_lr: int,
    margin_v: int,
) -> str:
    """Build safe-margin ASS captions with active-word highlight so text NEVER clips off-screen."""
    def _ts(sec: float) -> str:
        s = max(0.0, float(sec))
        hh = int(s // 3600)
        mm = int((s % 3600) // 60)
        ss = int(s % 60)
        cs = int(round((s - int(s)) * 100))
        if cs >= 100:
            cs = 99
        return f"{hh}:{mm:02d}:{ss:02d}.{cs:02d}"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: UIM,DejaVu Sans,{font_size},&H00FFFFFF,&H0064C8FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,3,1,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for ch in chunks:
        words = ch.get("words") or []
        if not words:
            text = str(ch.get("text") or "").strip()
            if text:
                lines.append(f"Dialogue: 0,{_ts(ch['start'])},{_ts(ch['end'])},UIM,,0,0,0,,{text}\n")
            continue
        # Highlight active chunk word-by-word cleanly
        for i, w in enumerate(words):
            st = w["start"]
            en = w["end"]
            if en <= st:
                continue
            parts = []
            for j, w2 in enumerate(words):
                tok = str(w2["word"]).replace("{", "").replace("}", "")
                if j == i:
                    parts.append(r"{\c&H0064C8FF&}" + tok + r"{\c&H00FFFFFF&}")
                else:
                    parts.append(tok)
            lines.append(f"Dialogue: 0,{_ts(st)},{_ts(en)},UIM,,0,0,0,,{' '.join(parts)}\n")
    with open(out_path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    return out_path


def _clean_short_line(text: str, max_chars: int = 44) -> str:
    s = " ".join(str(text or "").strip().split())
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars].rsplit(" ", 1)[0]
    return cut.strip()


def _motion_check(mp4_path: str) -> dict[str, Any]:
    """Sample frames at 4 fps and measure max identical-frame streak (gate_g2)."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", mp4_path,
        "-vf", "fps=4,scale=160:90",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return {"max_still_run": -1, "gate_g2_pass": False}
    frame_sz = 160 * 90
    n = len(r.stdout) // frame_sz
    if n < 2:
        return {"max_still_run": 0, "gate_g2_pass": True}
    arr = np.frombuffer(r.stdout[: n * frame_sz], dtype=np.uint8).reshape((n, frame_sz))
    diffs = np.mean(np.abs(np.diff(arr.astype(np.float32), axis=0)), axis=1)
    still = diffs < 0.35
    max_run = 0
    cur = 0
    for s in still:
        if s:
            cur += 1
            max_run = max(max_run, cur)
        else:
            cur = 0
    return {"max_still_run": int(max_run), "gate_g2_pass": bool(max_run <= 4)}


def main() -> None:
    t_start = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--niche", default="universe")
    ap.add_argument("--duration", type=int, default=45)
    ap.add_argument("--out-dir", default="v24_out")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    topic = args.topic.strip()
    niche = args.niche.strip().lower()
    target_dur = max(18, min(180, int(args.duration)))

    router_mod = _load("router", "00_model_router.py")
    outlier_mod = _load("outlier", "00_outlier_scanner.py")
    critic_mod = _load("critic", "01_script_critic.py")
    audio_mod = _load("audio", "02_audio_spine_v2.py")
    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    comp = _load("comp", "05_hybrid_compositor.py")
    tts_mod = _load("tts", "06_tts_captions_stitch.py")
    pkg_mod = _load("pkg", "08_packaging_seo_shorts.py")

    router = router_mod.ModelRouter()
    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()

    # 1. Live YouTube Outlier Scan (RSS-first, 0 search quota!)
    outliers: list[dict[str, Any]] = []
    outlier_meta: dict[str, Any] = {"ok": False, "source": "no_key", "count": 0}
    if yt_key:
        try:
            sc = outlier_mod.scan_niche_outliers(niche=niche, api_key=yt_key, target_sec=max(600, target_dur), top_n=5)
            outliers = sc.get("outliers") or []
            outlier_meta = {"ok": True, "source": sc.get("source"), "count": len(outliers), "top": outliers[:2]}
        except Exception as e:
            outlier_meta = {"ok": False, "source": f"err:{type(e).__name__}", "count": 0}
    print(f"[1/7] OUTLIERS: ok={outlier_meta['ok']} src={outlier_meta['source']} count={outlier_meta['count']}")

    # 2. Fresh AI Director script & dynamic beat blueprint (Helium / Hydrogen priority!)
    bp = critic_mod.generate_director_blueprint(topic, niche, duration_sec=target_dur, outliers=outliers, router=router)
    raw_beats = bp.get("beats") or []
    if not raw_beats:
        raise RuntimeError("AI Director returned zero beats")
    director_model = bp.get("model_used", "unknown")
    print(f"[2/7] DIRECTOR: model={director_model} beats={len(raw_beats)}")

    # 3. 5-Layer Smart Entity-First Fetcher + 64-bit perceptual dHash duplicate guard
    seen_md5: set[str] = set()
    seen_dhash: list[int] = []
    asset_report: list[dict[str, Any]] = []
    beat_assets: list[str | None] = []
    for idx, b in enumerate(raw_beats):
        raw_q = str(b.get("search_query") or b.get("visual_query") or b.get("query") or topic)
        clean_q = fetcher.clean_subject_query(raw_q, max_words=5)
        dest = str(assets_dir / f"beat_{idx:02d}.jpg")
        res = fetcher.fetch_archival_image(
            query=clean_q,
            niche=niche,
            dest=dest,
            seen_md5=seen_md5,
            allow_docs=False,
            fallback_topic=topic,
        )
        dup_visual = False
        chosen_path = res.get("path") if res.get("ok") else None
        if chosen_path:
            dh = _compute_dhash(chosen_path)
            if dh is not None:
                if any(_dhash_dist(dh, prev) <= 6 for prev in seen_dhash):
                    dup_visual = True
                    chosen_path = None
                else:
                    seen_dhash.append(dh)
        asset_report.append({
            "beat": idx,
            "raw_query": raw_q,
            "clean_query": clean_q,
            "ok": bool(chosen_path),
            "source": res.get("source"),
            "reason": "dhash_duplicate_rejected" if dup_visual else res.get("reason"),
            "url": res.get("url"),
        })
        beat_assets.append(chosen_path)
    ok_assets = sum(1 for x in asset_report if x["ok"])
    print(f"[3/7] ASSETS: {ok_assets}/{len(raw_beats)} real relevance-verified photos fetched")

    # 4. Permanent Charon TTS narration
    full_script = " ".join(str(b.get("narration") or b.get("text") or "").strip() for b in raw_beats).strip()
    vo_wav = str(out_dir / "charon_vo.wav")
    tts_res = tts_mod.synthesize_charon_tts(full_script, vo_wav)
    if not tts_res.get("ok"):
        raise RuntimeError(f"Charon TTS failed: {tts_res}")
    total_dur = float(tts_res.get("duration_sec") or tts_mod.get_wav_duration_sec(vo_wav) or target_dur)
    print(f"[4/7] TTS: model={tts_res.get('model')} voice={tts_res.get('voice')} dur={total_dur:.2f}s")

    # Build duration-weighted word timestamps & captions
    words_all = tts_mod.build_weighted_word_timestamps(full_script, max(1.0, total_dur - 0.3))
    # Keep chunks crisp for both 16:9 and 9:16 (max 4 words per chunk so zero overflow!)
    compact_chunks: list[dict[str, Any]] = []
    for i in range(0, len(words_all), 4):
        grp = words_all[i : i + 4]
        if grp:
            compact_chunks.append({
                "start": grp[0]["start"],
                "end": grp[-1]["end"],
                "text": " ".join(w["word"] for w in grp),
                "words": grp,
            })

    # Proportional beat durations locked strictly to Charon VO length
    word_counts = [max(1, len(str(b.get("narration") or b.get("text") or "").split())) for b in raw_beats]
    w_sum = sum(word_counts)
    beat_durs = [round(max(2.6, (wc / w_sum) * total_dur), 3) for wc in word_counts]
    drift = total_dur - sum(beat_durs)
    beat_durs[-1] = round(max(2.2, beat_durs[-1] + drift), 3)

    # 5. Dynamic ambient score & foley SFX mixed UNDER Charon VO
    score_wav = str(out_dir / "score_bed.wav")
    audio_mod.build_dynamic_audio(beat_durs, niche=niche, wav_path=score_wav)
    mixed_wav = str(out_dir / "final_mix.wav")
    mixed_ok = _mix_vo_and_score(vo_wav, score_wav, mixed_wav)
    final_audio = mixed_wav if mixed_ok else vo_wav
    print(f"[5/7] AUDIO MIX: mixed_ok={mixed_ok} file={os.path.basename(final_audio)}")

    # Prepare beats for REAL MagnatesMedia Hybrid Compositor
    comp_beats_16x9: list[dict[str, Any]] = []
    planned_layouts_16x9 = select_anti_repeat_layouts(len(raw_beats), f"{niche}:{topic}:16x9", window=3)
    for idx, b in enumerate(raw_beats):
        line = str(b.get("on_screen_text") or b.get("narration") or topic).strip()
        kicker = str(b.get("kicker") or niche.upper())
        layout = planned_layouts_16x9[idx]
        comp_beats_16x9.append({
            "duration": beat_durs[idx],
            "layout": layout,
            "asset_path": beat_assets[idx],
            "line": line,
            "kicker": kicker,
        })

    # 6A. Render MAIN 16:9 (1920x1080) Hybrid Documentary
    raw_16x9 = str(out_dir / "uim_v24_16x9_raw.mp4")
    probe_16x9 = str(out_dir / "uim_v24_16x9_probe.jpg")
    r16 = comp.render_hybrid_video(
        beats=comp_beats_16x9,
        out_mp4=raw_16x9,
        probe_jpg=probe_16x9,
        audio_wav=final_audio,
        niche=niche,
        topic=topic,
        aspect="16:9",
        fps=24,
        crf=22,
    )
    ass_16x9 = _make_safe_ass(
        compact_chunks,
        str(out_dir / "captions_16x9.ass"),
        play_res_x=1920,
        play_res_y=1080,
        font_size=40,
        margin_lr=140,
        margin_v=14,
    )
    final_16x9 = str(out_dir / "uim_v24_16x9.mp4")
    burned_16 = _burn_ass_captions(raw_16x9, ass_16x9, final_16x9)
    if not burned_16:
        final_16x9 = raw_16x9
    g2_16 = _motion_check(final_16x9)
    print(f"[6A/7] MAIN 16:9 DONE: frames={r16.get('frames')} elapsed={r16.get('elapsed_sec')}s g2={g2_16}")

    # 6B. Render NATIVE 9:16 (1080x1920) Vertical Short (INDEPENDENT LAYOUT — ZERO center-crop!)
    short_dur = min(30.0, total_dur)
    short_beats: list[dict[str, Any]] = []
    acc = 0.0
    for idx, b in enumerate(comp_beats_16x9):
        if acc >= short_dur - 0.5:
            break
        take = min(b["duration"], short_dur - acc)
        if take < 1.8:
            break
        short_beats.append({
            "duration": round(take, 3),
            "layout": select_anti_repeat_layouts(4, f"{niche}:{topic}:9x16", window=3)[idx % 4],
            "asset_path": b["asset_path"],
            "line": _clean_short_line(b["line"], max_chars=42),
            "kicker": niche.upper(),
        })
        acc += take

    short_vo = str(out_dir / "short_audio.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-t", f"{acc:.2f}", "-i", final_audio, "-c:a", "pcm_s16le", short_vo],
        check=False,
    )
    raw_9x16 = str(out_dir / "uim_v24_short_raw.mp4")
    probe_9x16 = str(out_dir / "uim_v24_short_probe.jpg")
    r9 = comp.render_hybrid_video(
        beats=short_beats,
        out_mp4=raw_9x16,
        probe_jpg=probe_9x16,
        audio_wav=short_vo if os.path.exists(short_vo) else None,
        niche=niche,
        topic=topic,
        aspect="9:16",
        fps=24,
        crf=22,
    )
    short_chunks = [c for c in compact_chunks if c["start"] < acc - 0.1]
    ass_9x16 = _make_safe_ass(
        short_chunks,
        str(out_dir / "captions_9x16.ass"),
        play_res_x=1080,
        play_res_y=1920,
        font_size=54,
        margin_lr=84,
        margin_v=360,
    )
    final_9x16 = str(out_dir / "uim_v24_short_9x16.mp4")
    burned_9 = _burn_ass_captions(raw_9x16, ass_9x16, final_9x16)
    if not burned_9:
        final_9x16 = raw_9x16
    print(f"[6B/7] NATIVE 9:16 SHORT DONE: frames={r9.get('frames')} elapsed={r9.get('elapsed_sec')}s dur={acc:.2f}s")

    # Also build a final post-caption probe frame from BOTH videos so we inspect REAL burned output
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", "00:00:04", "-i", final_16x9, "-frames:v", "1", str(out_dir / "check_16x9_burned.jpg")],
        check=False,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", "00:00:04", "-i", final_9x16, "-frames:v", "1", str(out_dir / "check_9x16_burned_f1.jpg")],
        check=False,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", "00:00:14", "-i", final_9x16, "-frames:v", "1", str(out_dir / "check_9x16_burned_f2.jpg")],
        check=False,
    )

    # 7. Outlier-grounded Packaging & SEO
    chapters_meta = []
    acc_t = 0.0
    for idx, b in enumerate(raw_beats[:6]):
        nar = str(b.get("narration") or b.get("text") or "").strip()
        chapters_meta.append({"title": nar[:42], "start_sec": round(acc_t, 2)})
        acc_t += beat_durs[idx]
    packaging = pkg_mod.build_packaging_pack(topic, niche, chapters_meta, outliers=outliers, router=router)
    print(f"[7/7] PACKAGING DONE: title={packaging.get('recommended_title')}")

    report = {
        "engine": "uim_v2.4_full_hybrid_no_shortcuts",
        "topic": topic,
        "niche": niche,
        "total_duration_sec": round(total_dur, 2),
        "director_model": director_model,
        "outliers": outlier_meta,
        "tts": tts_res,
        "audio_mixed_with_score": mixed_ok,
        "assets_ok": ok_assets,
        "assets_total": len(raw_beats),
        "assets": asset_report,
        "main_16x9": {
            "resolution": "1920x1080",
            "frames": r16.get("frames"),
            "render_sec": r16.get("elapsed_sec"),
            "burned_captions": burned_16,
            "motion_gate": g2_16,
            "bytes": os.path.getsize(final_16x9) if os.path.exists(final_16x9) else 0,
        },
        "native_short_9x16": {
            "resolution": "1080x1920",
            "method": "native_independent_layout_zero_center_crop",
            "duration_sec": round(acc, 2),
            "frames": r9.get("frames"),
            "render_sec": r9.get("elapsed_sec"),
            "burned_captions": burned_9,
            "bytes": os.path.getsize(final_9x16) if os.path.exists(final_9x16) else 0,
        },
        "packaging": packaging,
        "total_wall_sec": round(time.time() - t_start, 2),
    }
    with open(out_dir / "v24_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("V24 COMPLETE:", round(time.time() - t_start, 1), "s")


if __name__ == "__main__":
    main()
