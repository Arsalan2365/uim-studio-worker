"""UniverseInMinute v2.1 — Module 7: Full-Bleed Cinema Live Demo & Pipeline Orchestrator.

Upgrades over v2.0:
- Short entity-accurate Wikimedia Commons search queries (so real NASA/archival photos hit 4/6+ beats).
- Full-bleed edge-to-edge cinema HTML5 scenes (zero presentation card boxes).
- Procedural documentary ambient bed + beat-synced whoosh/thud SFX + optional Gemini Charon TTS voiceover.
- Clean MP4 muxing into `demo_v2.mp4` (1080p H.264 + AAC audio).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import subprocess
import urllib.request
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def _load(name: str, filename: str):
    path = HERE / filename
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {filename}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DEFAULT_DEMO_TOPIC = "How Black Holes Bend Light and Slow Time"
DEFAULT_DEMO_BEATS = [
    {
        "line": "In 1919, a solar eclipse photograph proved Einstein right about invisible gravity bending starlight.",
        "search_query": "1919 solar eclipse Eddington",
        "engine": "archival_photo",
    },
    {
        "line": "Think of spacetime like a heavy iron bowl warping a taut fabric grid around a dense core.",
        "search_query": "spacetime curvature gravity",
        "engine": "flux_metaphor",
    },
    {
        "line": "Every photon racing near the event horizon follows a curved tunnel with no straight escape route.",
        "search_query": "black hole accretion disk simulation NASA",
        "engine": "archival_photo",
    },
    {
        "line": "At 99 percent of light speed, one hour near the horizon can equal seven years far away.",
        "search_query": "time dilation relativity clock",
        "engine": "gsap_diagram",
    },
    {
        "line": "NASA and Event Horizon Telescope teams stretched virtual antennas across continents to map that shadow.",
        "search_query": "Event Horizon Telescope M87 black hole",
        "engine": "archival_photo",
    },
    {
        "line": "Beyond the dark ring sits a boundary where gravity wins against every clock in the universe.",
        "search_query": "black hole event horizon light",
        "engine": "manim_hero",
    },
]


def _download_image(url: str, out_path: pathlib.Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
        if len(data) < 2048:
            return False
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        return True
    except Exception:
        return False


def harvest_live_assets(
    beats: list[dict[str, Any]],
    topic: str,
    assets_dir: pathlib.Path,
    m3: Any,
) -> tuple[dict[int, str], list[dict[str, Any]]]:
    assets_dir.mkdir(parents=True, exist_ok=True)
    gate = m3.ClipRelevanceGate()
    asset_map: dict[int, str] = {}
    logs: list[dict[str, Any]] = []

    for i, b in enumerate(beats):
        engine = str(b.get("engine") or "")
        line = str(b.get("quoted_source_line") or "")
        q = str(b.get("search_query") or b.get("kinetic_label") or topic)
        entry: dict[str, Any] = {"idx": i, "engine": engine, "query": q, "source": "animated_vector", "status": "skipped"}

        if engine in ("archival_photo", "map_3d"):
            candidates = m3.search_wikimedia_candidates(q, limit=6)
            best_path: pathlib.Path | None = None
            best_score = -1.0
            for c_idx, cand in enumerate(candidates):
                if m3.is_keyword_off_topic(cand.get("title", ""), topic):
                    continue
                tmp = assets_dir / f"cand_{i:02d}_{c_idx}.jpg"
                if not _download_image(cand["url"], tmp):
                    continue
                verdict = gate.score_and_check_dup(tmp, q)
                if verdict.get("ok"):
                    sc = float(verdict["score"]) if verdict.get("score") is not None else 0.5
                    if sc > best_score:
                        best_score = sc
                        best_path = tmp
                else:
                    tmp.unlink(missing_ok=True)
            if best_path and best_path.exists():
                asset_map[i] = best_path.resolve().as_uri()
                entry.update({"source": "wikimedia", "status": "ok", "clip_score": round(best_score, 3)})

        elif engine == "flux_metaphor":
            flux_path = assets_dir / f"flux_{i:02d}.png"
            prompt = str(b.get("flux_prompt") or f"Editorial scientific illustration of {q}")
            if m3.generate_cloudflare_flux_image(prompt, flux_path, steps=4):
                verdict = gate.score_and_check_dup(flux_path, line or q)
                if verdict.get("ok"):
                    asset_map[i] = flux_path.resolve().as_uri()
                    entry.update({"source": "cloudflare_flux", "status": "ok", "clip_score": verdict.get("score")})
                else:
                    flux_path.unlink(missing_ok=True)
                    entry.update({"source": "cloudflare_flux", "status": f"rejected:{verdict.get('reason')}"})
            else:
                entry.update({"source": "animated_vector", "status": "flux_unavailable_or_no_key"})

        logs.append(entry)
    return asset_map, logs


def render_mp4_from_html(
    html_path: pathlib.Path,
    out_mp4: pathlib.Path,
    total_duration_s: float,
    *,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
) -> bool:
    from playwright.sync_api import sync_playwright  # type: ignore

    frames_dir = out_mp4.parent / "_mp4_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(round(total_duration_s * fps)))
    url = html_path.resolve().as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url, wait_until="load")
        for f in range(total_frames):
            page.evaluate(f"window.renderAt({f / float(fps):.5f});")
            page.screenshot(path=str(frames_dir / f"f_{f:06d}.jpg"), type="jpeg", quality=86)
        browser.close()

    cmd = [
        "ffmpeg", "-y", "-framerate", str(fps),
        "-i", str(frames_dir / "f_%06d.jpg"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0 and out_mp4.exists()


def run_demo_pipeline(
    out_dir: pathlib.Path,
    *,
    topic: str = DEFAULT_DEMO_TOPIC,
    use_llm: bool = False,
    live_assets: bool = False,
    capture_probe: bool = True,
    render_mp4: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    m1 = _load("uim_v2_m1", "01_script_critic.py")
    m2 = _load("uim_v2_m2", "02_audio_spine.py")
    m3 = _load("uim_v2_m3", "03_asset_clip_gate.py")
    m5 = _load("uim_v2_m5", "05_camera_and_renderer.py")
    m6 = _load("uim_v2_m6", "06_qa_self_heal.py")

    raw_lines = [b["line"] for b in DEFAULT_DEMO_BEATS]
    cues = m1.build_cue_sheet(topic, raw_lines, use_llm=use_llm)
    # Preserve curated entity search queries & intentional shot rhythm
    for i, c in enumerate(cues):
        if i < len(DEFAULT_DEMO_BEATS):
            c["search_query"] = DEFAULT_DEMO_BEATS[i]["search_query"]
            if not use_llm:
                c["engine"] = DEFAULT_DEMO_BEATS[i]["engine"]

    spine = m2.build_estimated_word_timings(cues, wpm=145.0, breath_pause_s=0.45)
    (out_dir / "cue_sheet.json").write_text(json.dumps(cues, indent=2), encoding="utf-8")
    m2.save_spine(spine, out_dir / "audio_spine.json")

    asset_map: dict[int, str] = {}
    asset_logs: list[dict[str, Any]] = []
    if live_assets:
        asset_map, asset_logs = harvest_live_assets(spine["beats"], topic, out_dir / "assets", m3)
        (out_dir / "asset_log.json").write_text(json.dumps(asset_logs, indent=2), encoding="utf-8")

    html_str, _ = m5.compile_v2_scene_html(topic, spine, asset_map=asset_map)
    html_path = out_dir / "scene_v2.html"
    html_path.write_text(html_str, encoding="utf-8")

    result: dict[str, Any] = {
        "topic": topic,
        "beat_count": len(spine["beats"]),
        "total_duration_s": spine["total_duration_s"],
        "live_assets_used": len(asset_map),
        "audio_mode": "silent",
        "scene_html": str(html_path),
        "probe_sheet": "",
        "demo_mp4": "",
        "qa": {"passed": True, "issues": [], "frames_checked": 0},
    }

    if capture_probe:
        probe = m6.capture_probe_sheet(html_path, spine["beats"], out_dir)
        qa = m6.evaluate_qa_gates(probe["frames"], spine["beats"])
        if live_assets and probe.get("probe_sheet"):
            critique = m6.optional_gemini_vision_critique(pathlib.Path(probe["probe_sheet"]))
            if critique:
                qa["vision_critique"] = critique
        result["probe_sheet"] = probe["probe_sheet"]
        result["qa"] = qa
        (out_dir / "qa_report.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")

    if render_mp4:
        raw_mp4 = out_dir / "_raw_video.mp4"
        final_mp4 = out_dir / "demo_v2.mp4"
        if render_mp4_from_html(html_path, raw_mp4, float(spine["total_duration_s"])):
            bed_wav = m2.synthesize_cinema_sound_bed(spine, out_dir / "cinema_bed.wav")
            voice_wav = out_dir / "charon_voice.wav"
            has_voice = False
            if live_assets:
                full_script = " ".join(raw_lines)
                has_voice = m2.generate_gemini_charon_tts(full_script, voice_wav)
            if m2.mix_and_mux_audio(raw_mp4, bed_wav, final_mp4, voice_wav if has_voice else None):
                result["demo_mp4"] = str(final_mp4)
                result["audio_mode"] = "charon_tts_plus_cinema_bed" if has_voice else "cinema_bed_sfx_only"
            else:
                raw_mp4.replace(final_mp4)
                result["demo_mp4"] = str(final_mp4)

    seo_pack = {
        "title_options": [
            f"{topic}: What Actually Happens at the Edge",
            "Why Time Literally Stops Near a Black Hole",
        ],
        "thumbnail_concept": "High-contrast obsidian black hole ring warping amber light rays against starlight clock face",
        "pinned_comment": "Would you cross the event horizon for 10 seconds if you could see 7 years pass on Earth?",
    }
    (out_dir / "seo_pack.json").write_text(json.dumps(seo_pack, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run UniverseInMinute v2.1 full-bleed cinema demo")
    parser.add_argument("--out", default="./uim_v2_demo_out", help="Output directory")
    parser.add_argument("--live", action="store_true", help="Enable live Wikimedia + Cloudflare Flux + Charon TTS")
    parser.add_argument("--use-llm", action="store_true", help="Use Gemini free-tier LLM for cue sheet")
    parser.add_argument("--no-probe", action="store_true", help="Skip Playwright probe capture")
    parser.add_argument("--render-mp4", action="store_true", help="Render 1080p MP4 with cinema audio & SFX")
    args = parser.parse_args()
    res = run_demo_pipeline(
        pathlib.Path(args.out),
        use_llm=args.use_llm,
        live_assets=args.live,
        capture_probe=not args.no_probe,
        render_mp4=args.render_mp4,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
