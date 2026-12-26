#!/usr/bin/env bash
# Vintage Dossier PRO - one-command setup. Run from the pack root:  bash 00-setup/setup.sh
# Idempotent: safe to run again. CPU-only Linux/macOS is fine. Prints "SETUP OK" at the end.
set -u; ROOT="$(cd "$(dirname "$0")/.." && pwd)"; S="$ROOT/00-setup"; E="$S/engine"; cd "$ROOT"
say() { printf "\n== %s\n" "$*"; }; fail=0; need() { command -v "$1" >/dev/null 2>&1; }
SUDO=""; [ "$(id -u)" != "0" ] && need sudo && SUDO="sudo"
say "1/8 system tools (ffmpeg, rubberband)"
if need apt-get; then { need ffmpeg && need rubberband; } || { $SUDO apt-get update -qq >/dev/null 2>&1; $SUDO apt-get install -y -qq ffmpeg rubberband-cli >/dev/null 2>&1; }; fi
if need brew; then need ffmpeg || brew install ffmpeg; need rubberband || brew install rubberband; fi
for c in node npm python3 ffmpeg ffprobe; do need $c && echo "ok $c" || { echo "MISSING $c"; fail=1; }; done
need rubberband && echo "ok rubberband" || echo "WARN rubberband missing -> warp_to_timeline.py (re-voicing an existing video) unavailable"
NODEV=$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0); [ "$NODEV" -ge 18 ] || { echo "Node >= 18 required (found $NODEV)"; fail=1; }
say "2/8 python libs"
PIPF=""; python3 -m pip install --help 2>/dev/null | grep -q break-system-packages && PIPF="--break-system-packages"
python3 -c "import numpy, PIL, scipy, soundfile, pyloudnorm" 2>/dev/null || python3 -m pip install -q $PIPF numpy pillow scipy soundfile pyloudnorm
python3 -c "import pocketsphinx" 2>/dev/null || python3 -m pip install -q $PIPF pocketsphinx || echo "WARN pocketsphinx failed -> word alignment falls back to silence-map estimate"
python3 -c "import numpy, PIL, scipy, soundfile, pyloudnorm; print('ok numpy/pillow/scipy/soundfile/pyloudnorm')" || fail=1
say "3/8 engine (Remotion 4.0.250 + noise + d3-geo, pinned)"
( cd "$E" && npm install --no-audit --no-fund --loglevel=error ) || fail=1
say "4/8 textures (desk, fibre paper, map plate, grain) + STUDIO SFX pack"
python3 "$S/tools/make_textures.py" "$E/public" --seed 7 && python3 "$S/tools/make_textures_pro.py" "$E/public" --seed 7
python3 "$S/tools/make_sfx_studio.py" "$E/public/sfx" | tail -1
say "5/8 map data (Natural Earth, public domain) + historical basemap smoke test"
bash "$S/tools/fetch_geo.sh" "$ROOT/01-assets/maps" >/dev/null && echo "ok Natural Earth 50m/10m" || echo "WARN Natural Earth download failed -> globe/charts need another source"
bash "$S/tools/fetch_basemap.sh" 1938 "$ROOT/01-assets/maps" || echo "WARN historical basemap host unreachable"
say "6/8 environment report"
bash "$S/tools/env_report.sh" "$ROOT/ENV-REPORT.md" >/dev/null && sed -n '1,8p' "$ROOT/ENV-REPORT.md"
say "7/8 typecheck + self-test still"
cd "$E"; npx tsc -p . || fail=1
mkdir -p "$ROOT/99-exports"; npx remotion still SelfTest "$ROOT/99-exports/selftest.jpg" --frame=100 --log=error && echo "still -> 99-exports/selftest.jpg" || fail=1
say "8/8 render speed (2 s of the PRO self-test)"
t0=$(date +%s); npx remotion render SelfTest "$ROOT/99-exports/selftest.mp4" --frames=0-59 --concurrency=$(nproc 2>/dev/null || echo 2) --muted --log=error || fail=1; t1=$(date +%s)
SPF=$(python3 -c "print(round(($t1-$t0)/60,3))"); echo "render speed ~${SPF}s/frame (incl. bundling) -> 10-min video ~ $(python3 -c "print(round($SPF*18000/60*2.0))") min (full PRO scenes ~2x the self-test)"
echo "render_s_per_frame=$SPF" >> "$ROOT/ENV-REPORT.md"
[ $fail = 0 ] && { echo "SETUP OK" | tee "$S/SETUP-OK"; } || echo "SETUP FINISHED WITH ERRORS (see above)"
