# UniverseInMinute Studio — Isolated Three.js + SwiftShader 3D Prototype (Phase 3.12.1)

Standalone CPU-only WebGL 2.0 cinematic 3D rendering prototype using:
- **Three.js `0.170.0`** (MIT, vendored locally in `vendor/three.module.min.js`)
- **Playwright + Headless Chromium** with explicit SwiftShader WebGL 2 flags
- **Raw RGBA pipe** (`gl.readPixels()` → `ffmpeg -vf vflip` H.264 `yuv420p`)

Zero HyperFrames dependency, zero React bundler, zero Node.js ≥ 22 requirement, zero production pipeline integration.

## Usage

```bash
python3 threejs_poc/render_poc.py \
  --out-dir threejs_poc/artifacts/phase312_1 \
  --width 1280 --height 720 --fps 24 --sec-per-scene 6.0
```

## Five Genuinely Animated 3D Scenes (`scenes.js`)
- `history`: Travertine colonnade, cast shadows, twilight sky dome gradient, flickering altar flame, radial-alpha soft dust sprites.
- `space`: True 3D spherical FBM terrain/biomes (zero seams/stripes), ocean shelf roughness, rotating clouds, Rayleigh Fresnel atmosphere, stars, orbiting satellite.
- `engineering`: Interlocking brass master (24T), titanium pinion (12T), and bronze idler (16T) gears with exact pitch-circle ratios, steel shafts, brushed textures, cast shadows, unclipped 0–6s framing.
- `science`: Real-time 3D dual-source wave interference mesh with vertex-normal recomputation and orbital camera.
- `mystery`: Chiaroscuro archive desk, articulated brass gooseneck banker lamp with curved glass `LatheGeometry` bell shade, aligned volumetric light cone, soft radial-alpha dust motes.

## Verified Phase 3.12.1 Artifacts (`artifacts/phase312_1/`)
- `threejs_poc_30s_720p24.mp4` (`1280×720`, `24 FPS`, `720` frames, `30.000s`, H.264 `yuv420p`)
- `threejs_poc_eng_2s_1080p24.mp4` (`1920×1080`, `24 FPS`, `48` frames, `2.000s`, H.264 `yuv420p`)
- `phase312_contact_sheet.jpg` (`5×3` start/mid/end grid)
- `before_after_phase312_vs_312_1.jpg` (side-by-side Phase 3.12 vs 3.12.1 comparison)
- `preview_01_history.png` .. `preview_05_mystery.png`
- `phase312_benchmark.json` & `phase312_render.log`

## Production Boundary
This prototype is intentionally **not** wired into `render_chapter_worker.py`, `canonical_episode_plan.json`, `universal_renderers.py`, or the Phase 3.9.4 autonomous pipeline.
