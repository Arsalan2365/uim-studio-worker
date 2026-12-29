#!/usr/bin/env python3
"""Phase 3.12 — Isolated Direct Three.js + Playwright + SwiftShader Benchmark.

Zero HyperFrames, zero React bundler, zero Node >= 22 requirement.
Captures lossless raw RGBA frames from WebGL2 via gl.readPixels() and pipes
directly into FFmpeg (-vf vflip to convert WebGL bottom-up origin).
"""

from __future__ import annotations

import argparse
import base64
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

SCENES = ["history", "space", "engineering", "science", "mystery"]

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu-sandbox",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
]


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def _start_static_server(root: Path) -> tuple[ThreadingHTTPServer, int]:
    handler = partial(_QuietHandler, directory=str(root))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def _get_descendant_pids(root_pid: int) -> list[int]:
    children: dict[int, list[int]] = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as f:
                data = f.read()
            rparen = data.rfind(")")
            fields = data[rparen + 2 :].split()
            ppid = int(fields[1])
            children.setdefault(ppid, []).append(pid)
        except OSError:
            continue
    seen: list[int] = []
    stack = [root_pid]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.append(cur)
        stack.extend(children.get(cur, []))
    return seen


def _sample_tree_rss_and_cpu(root_pid: int) -> tuple[float, float]:
    """Return (total_rss_mb, total_cpu_sec) across Chromium process tree."""
    total_kb = 0
    total_ticks = 0
    clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
    for pid in _get_descendant_pids(root_pid):
        try:
            with open(f"/proc/{pid}/status", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        total_kb += int(line.split()[1])
                        break
            with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as f:
                data = f.read()
            rparen = data.rfind(")")
            fields = data[rparen + 2 :].split()
            utime = int(fields[11])
            stime = int(fields[12])
            total_ticks += utime + stime
        except (OSError, IndexError, ValueError):
            continue
    return total_kb / 1024.0, total_ticks / float(clk_tck)


class _ResourceMonitor:
    def __init__(self, root_pid: int, interval_sec: float = 0.25) -> None:
        self.root_pid = root_pid
        self.interval = interval_sec
        self.peak_rss_mb = 0.0
        self.rss_samples: list[float] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            rss, _ = _sample_tree_rss_and_cpu(self.root_pid)
            self.rss_samples.append(rss)
            if rss > self.peak_rss_mb:
                self.peak_rss_mb = rss
            self._stop.wait(self.interval)


def _find_chromium_root_pids() -> set[int]:
    pids: set[int] = set()
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().decode("utf-8", errors="ignore")
            if ("chrome" in cmd or "chromium" in cmd) and "--type=" not in cmd and "playwright" not in cmd:
                pids.add(pid)
        except OSError:
            continue
    return pids


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def _rgba_b64_to_bytes(b64: str) -> bytes:
    return base64.b64decode(b64)


def _rgba_bytes_to_rgb_array(raw: bytes, width: int, height: int) -> np.ndarray:
    arr = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 4))
    # WebGL readPixels is bottom-up
    return np.flipud(arr[:, :, :3]).copy()


def _probe_video(mp4_path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames,duration,pix_fmt",
            "-show_entries", "format=size,duration",
            "-of", "json", str(mp4_path),
        ],
        text=True,
    )
    return json.loads(out)


def _open_ffmpeg_pipe(out_mp4: Path, width: int, height: int, fps: int) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgba",
        "-s", f"{width}x{height}", "-r", str(fps),
        "-i", "-",
        "-vf", "vflip",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _run_benchmark(
    out_dir: Path,
    *,
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
    sec_per_scene: float = 6.0,
    run_1080p: bool = True,
    eng_1080p_sec: float = 2.0,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        log_lines.append(line)

    poc_root = Path(__file__).resolve().parent
    srv, port = _start_static_server(poc_root)
    url = f"http://127.0.0.1:{port}/index.html"
    log(f"Started local static server at {url}")

    console_errors: list[str] = []
    page_errors: list[str] = []
    report: dict[str, Any] = {
        "phase": "3.12",
        "engine": "direct_threejs_playwright_swiftshader",
        "three_version": "0.170.0",
        "chromium_args": CHROMIUM_ARGS,
        "resolution_main": f"{width}x{height}",
        "fps": fps,
        "sec_per_scene": sec_per_scene,
        "scenes": {},
        "console_errors": console_errors,
        "page_errors": page_errors,
    }

    before_pids = _find_chromium_root_pids()
    t_all0 = time.perf_counter()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        try:
            after_pids = _find_chromium_root_pids() - before_pids
            chrome_pid = min(after_pids) if after_pids else os.getpid()
            log(f"Launched persistent Chromium (root PID={chrome_pid})")

            monitor = _ResourceMonitor(chrome_pid, interval_sec=0.25)
            monitor.start()
            _, cpu_start = _sample_tree_rss_and_cpu(chrome_pid)

            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_function("() => window.__renderReady === true", timeout=30000)

            init_info = page.evaluate(f"() => window.__initEngine({width}, {height})")
            report["webgl_info"] = init_info["webglInfo"]
            report["scene_init_ms"] = round(init_info["sceneInitMs"], 2)
            report["shader_compile_ms"] = round(init_info["shaderCompileMs"], 2)
            report["total_init_ms"] = round(init_info["totalInitMs"], 2)
            log(
                f"WebGL OK: {init_info['webglInfo']['renderer']} | "
                f"scene_init={init_info['sceneInitMs']:.1f}ms | "
                f"shader_compile={init_info['shaderCompileMs']:.1f}ms"
            )

            # Determinism verification (out-of-order seek check)
            d1_raw = _rgba_b64_to_bytes(page.evaluate("() => window.__renderAt('engineering', 1.25)"))
            _ = page.evaluate("() => window.__renderAt('history', 2.50)")
            d2_raw = _rgba_b64_to_bytes(page.evaluate("() => window.__renderAt('engineering', 1.25)"))
            d1_sha = hashlib.sha256(d1_raw).hexdigest()
            d2_sha = hashlib.sha256(d2_raw).hexdigest()
            d1_arr = np.frombuffer(d1_raw, dtype=np.uint8)
            d2_arr = np.frombuffer(d2_raw, dtype=np.uint8)
            max_diff = int(np.max(np.abs(d1_arr.astype(np.int16) - d2_arr.astype(np.int16))))
            det_ok = (d1_sha == d2_sha) or (max_diff <= 1)
            report["determinism"] = {
                "passed": det_ok,
                "sha256_run1": d1_sha,
                "sha256_run2": d2_sha,
                "exact_match": d1_sha == d2_sha,
                "max_pixel_diff_lsb": max_diff,
            }
            log(f"Determinism check: exact={d1_sha == d2_sha}, max_lsb_diff={max_diff}, passed={det_ok}")

            # ---------------------------------------------------------------
            # Main 30-second 720p24 render (5 scenes × 6s = 720 frames)
            # ---------------------------------------------------------------
            out_mp4 = out_dir / "threejs_poc_30s_720p24.mp4"
            ff_proc = _open_ffmpeg_pipe(out_mp4, width, height, fps)
            assert ff_proc.stdin is not None

            frames_per_scene = int(round(sec_per_scene * fps))
            all_frame_times_ms: list[float] = []
            sheet_tiles: list[tuple[str, Image.Image]] = []
            black_frames = 0
            transparent_frames = 0
            scene_color_means: dict[str, list[float]] = {}

            t_main_render0 = time.perf_counter()
            ff_write_time_sec = 0.0

            for s_idx, scene_name in enumerate(SCENES):
                s_frame_times: list[float] = []
                start_rgb: np.ndarray | None = None
                mid_rgb: np.ndarray | None = None
                end_rgb: np.ndarray | None = None
                prev_rgb: np.ndarray | None = None
                pair_mads: list[float] = []
                lumas: list[float] = []

                t_scene0 = time.perf_counter()
                for fi in range(frames_per_scene):
                    local_t = fi / float(fps)
                    tf0 = time.perf_counter()
                    b64 = page.evaluate(f"() => window.__renderAt('{scene_name}', {local_t:.6f})")
                    raw = _rgba_b64_to_bytes(b64)
                    tf_cap = time.perf_counter()
                    s_frame_times.append((tf_cap - tf0) * 1000.0)
                    all_frame_times_ms.append((tf_cap - tf0) * 1000.0)

                    tw0 = time.perf_counter()
                    ff_proc.stdin.write(raw)
                    ff_write_time_sec += time.perf_counter() - tw0

                    # Inspect sampled frames + black/alpha checks
                    if fi % 6 == 0 or fi in (0, frames_per_scene // 2, frames_per_scene - 1):
                        rgba = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 4))
                        alpha_min = int(rgba[:, :, 3].min())
                        if alpha_min < 250:
                            transparent_frames += 1
                        rgb = np.flipud(rgba[:, :, :3])
                        mean_luma = float(rgb.mean() / 255.0)
                        lumas.append(mean_luma)
                        if mean_luma < 0.015:
                            black_frames += 1
                        if prev_rgb is not None:
                            mad = float(np.mean(np.abs(rgb.astype(np.float32) - prev_rgb.astype(np.float32))))
                            pair_mads.append(mad)
                        prev_rgb = rgb.copy()

                        if fi == 0:
                            start_rgb = rgb.copy()
                        elif fi == frames_per_scene // 2:
                            mid_rgb = rgb.copy()
                            Image.fromarray(mid_rgb).save(out_dir / f"preview_0{s_idx+1}_{scene_name}.png")
                            scene_color_means[scene_name] = [round(float(x), 3) for x in mid_rgb.mean(axis=(0, 1)) / 255.0]
                        elif fi == frames_per_scene - 1:
                            end_rgb = rgb.copy()

                scene_wall = time.perf_counter() - t_scene0
                assert start_rgb is not None and mid_rgb is not None and end_rgb is not None
                span_mad = float(np.mean(np.abs(end_rgb.astype(np.float32) - start_rgb.astype(np.float32))))

                # Central ROI motion check (excludes outer border/vignette/corners)
                ch0, ch1 = int(height * 0.2), int(height * 0.8)
                cw0, cw1 = int(width * 0.2), int(width * 0.8)
                roi_mad = float(
                    np.mean(np.abs(end_rgb[ch0:ch1, cw0:cw1].astype(np.float32) - start_rgb[ch0:ch1, cw0:cw1].astype(np.float32)))
                )

                sheet_tiles.append((f"{scene_name} 0.0s", Image.fromarray(start_rgb)))
                sheet_tiles.append((f"{scene_name} 3.0s", Image.fromarray(mid_rgb)))
                sheet_tiles.append((f"{scene_name} 6.0s", Image.fromarray(end_rgb)))

                s_stat = {
                    "frames": frames_per_scene,
                    "wall_sec": round(scene_wall, 3),
                    "avg_fps": round(frames_per_scene / max(1e-6, scene_wall), 2),
                    "p50_ms": round(_percentile(s_frame_times, 0.50), 1),
                    "p95_ms": round(_percentile(s_frame_times, 0.95), 1),
                    "max_ms": round(max(s_frame_times), 1),
                    "mean_luma": round(statistics.mean(lumas), 3),
                    "mean_step_mad_6f": round(statistics.mean(pair_mads), 2) if pair_mads else 0.0,
                    "span_mad_0_to_6s": round(span_mad, 2),
                    "central_roi_mad_0_to_6s": round(roi_mad, 2),
                    "mean_rgb": scene_color_means.get(scene_name, []),
                }
                report["scenes"][scene_name] = s_stat
                log(
                    f"Scene [{scene_name:11s}] {frames_per_scene}f in {scene_wall:.2f}s "
                    f"({s_stat['avg_fps']:.2f} fps, p50={s_stat['p50_ms']:.0f}ms, p95={s_stat['p95_ms']:.0f}ms) "
                    f"span_MAD={span_mad:.2f} roi_MAD={roi_mad:.2f}"
                )

            t_ff_flush0 = time.perf_counter()
            ff_proc.stdin.close()
            ff_stderr = ff_proc.stderr.read().decode("utf-8", errors="ignore")
            rc = ff_proc.wait()
            ff_flush_sec = time.perf_counter() - t_ff_flush0
            if rc != 0:
                raise RuntimeError(f"FFmpeg 720p failed (rc={rc}): {ff_stderr}")

            main_wall = time.perf_counter() - t_main_render0
            total_frames = frames_per_scene * len(SCENES)
            report["main_720p_benchmark"] = {
                "output_mp4": out_mp4.name,
                "total_frames": total_frames,
                "total_render_sec": round(main_wall, 3),
                "avg_fps": round(total_frames / max(1e-6, main_wall), 2),
                "frame_p50_ms": round(_percentile(all_frame_times_ms, 0.50), 1),
                "frame_p95_ms": round(_percentile(all_frame_times_ms, 0.95), 1),
                "frame_max_ms": round(max(all_frame_times_ms), 1),
                "ffmpeg_write_sec": round(ff_write_time_sec, 3),
                "ffmpeg_flush_sec": round(ff_flush_sec, 3),
                "ffmpeg_total_io_sec": round(ff_write_time_sec + ff_flush_sec, 3),
                "black_sampled_frames": black_frames,
                "transparent_sampled_frames": transparent_frames,
                "ffprobe": _probe_video(out_mp4),
            }
            log(
                f"MAIN 720p24 DONE: {total_frames} frames in {main_wall:.2f}s "
                f"({total_frames/main_wall:.2f} fps) | ffmpeg_io={ff_write_time_sec + ff_flush_sec:.2f}s"
            )

            # Build 5×3 contact sheet
            tw, th = 426, 240
            pad = 8
            cols, rows = 3, 5
            sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (12, 14, 18))
            draw = ImageDraw.Draw(sheet)
            for idx, (label, img) in enumerate(sheet_tiles):
                r, c = divmod(idx, cols)
                x = pad + c * (tw + pad)
                y = pad + r * (th + pad)
                tile = img.resize((tw, th), Image.Resampling.LANCZOS)
                sheet.paste(tile, (x, y))
                draw.rectangle([x, y, x + 190, y + 24], fill=(0, 0, 0))
                draw.text((x + 8, y + 5), label, fill=(240, 245, 255))
            sheet_path = out_dir / "phase312_contact_sheet.jpg"
            sheet.save(sheet_path, quality=90)
            log(f"Saved contact sheet: {sheet_path.name}")

            # ---------------------------------------------------------------
            # 2-second 1920×1080 engineering benchmark (48 frames)
            # ---------------------------------------------------------------
            if run_1080p:
                w1080, h1080 = 1920, 1080
                page.set_viewport_size({"width": w1080, "height": h1080})
                init_1080 = page.evaluate(f"() => window.__initEngine({w1080}, {h1080})")
                out_1080 = out_dir / "threejs_poc_eng_2s_1080p24.mp4"
                ff2 = _open_ffmpeg_pipe(out_1080, w1080, h1080, fps)
                assert ff2.stdin is not None
                n1080 = int(round(eng_1080p_sec * fps))
                times_1080: list[float] = []
                t1080_0 = time.perf_counter()
                for fi in range(n1080):
                    lt = fi / float(fps)
                    tf0 = time.perf_counter()
                    raw = _rgba_b64_to_bytes(page.evaluate(f"() => window.__renderAt('engineering', {lt:.6f})"))
                    times_1080.append((time.perf_counter() - tf0) * 1000.0)
                    ff2.stdin.write(raw)
                ff2.stdin.close()
                rc2 = ff2.wait()
                if rc2 != 0:
                    raise RuntimeError(f"FFmpeg 1080p failed (rc={rc2})")
                wall_1080 = time.perf_counter() - t1080_0
                report["engineering_1080p_benchmark"] = {
                    "output_mp4": out_1080.name,
                    "resolution": "1920x1080",
                    "total_frames": n1080,
                    "reinit_ms": round(init_1080["totalInitMs"], 2),
                    "total_render_sec": round(wall_1080, 3),
                    "avg_fps": round(n1080 / max(1e-6, wall_1080), 2),
                    "frame_p50_ms": round(_percentile(times_1080, 0.50), 1),
                    "frame_p95_ms": round(_percentile(times_1080, 0.95), 1),
                    "frame_max_ms": round(max(times_1080), 1),
                    "ffprobe": _probe_video(out_1080),
                }
                log(
                    f"1080p24 ENG DONE: {n1080} frames in {wall_1080:.2f}s "
                    f"({n1080/wall_1080:.2f} fps, p50={_percentile(times_1080, 0.5):.0f}ms)"
                )

            _, cpu_end = _sample_tree_rss_and_cpu(chrome_pid)
            monitor.stop()
            total_wall = time.perf_counter() - t_all0
            cpu_sec = max(0.0, cpu_end - cpu_start)
            report["resources"] = {
                "peak_chromium_tree_rss_mb": round(monitor.peak_rss_mb, 1),
                "mean_chromium_tree_rss_mb": round(statistics.mean(monitor.rss_samples), 1) if monitor.rss_samples else 0.0,
                "chromium_cpu_sec": round(cpu_sec, 2),
                "total_wall_sec": round(total_wall, 2),
                "avg_cpu_cores_used": round(cpu_sec / max(1e-6, total_wall), 2),
                "cpu_utilization_pct_of_2cores": round((cpu_sec / max(1e-6, total_wall * 2.0)) * 100.0, 1),
            }
            log(
                f"Resources: peak_RSS={report['resources']['peak_chromium_tree_rss_mb']:.1f}MB | "
                f"cpu={cpu_sec:.1f}s ({report['resources']['avg_cpu_cores_used']:.2f} cores)"
            )
        finally:
            browser.close()
            srv.shutdown()

    (out_dir / "phase312_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out_dir / "phase312_render.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--sec-per-scene", type=float, default=6.0)
    ap.add_argument("--no-1080p", action="store_true")
    args = ap.parse_args()
    _run_benchmark(
        args.out_dir,
        width=args.width,
        height=args.height,
        fps=args.fps,
        sec_per_scene=args.sec_per_scene,
        run_1080p=not args.no_1080p,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
