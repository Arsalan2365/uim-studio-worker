---
name: dossier-pipeline
description: Stage 8-9 build of a Vintage Dossier PRO video (only after the Stage 7 material check is complete) - folders, geo data, world/camera plan, coding from the kit, QA stills, muted render, studio mix, mux, contact-sheet QA, delivery, revisions. Use after the viewer says "start" (or in AUTO mode).
---
# Build (run from the pack root unless noted)
## 0. Folders
`02-videos/<slug>/` (research, script, storyboard, voice/, words.json, STATUS.md) · code `00-setup/engine/src/videos/<slug>/`
(World.tsx + extra scene files + timeline.json + geo.json) · assets `00-setup/engine/public/<slug>/` · register in `src/Root.tsx`
(id = PascalCase slug, `durationInFrames = Math.round(TL.duration * 30)`).
## 1. Viewer's voiceover ready (dossier-voice): trimmed wav + words.json; duration = last word end + ~1 s tail.
## 2. Geo data
- Modern borders: `python3 00-setup/tools/make_geo.py 00-setup/engine/src/videos/<slug>/geo.json --globe-borders "A,B,C" --detail "A,B" --box lon0,lat0,lon1,lat1`
- Historical: `bash 00-setup/tools/fetch_basemap.sh <year>` then add `--hist 01-assets/maps/world_<year>.geojson` (countries by NAME).
- In code: pass every shape through `fixWinding`; globe land = `geo.land`; charts = `geoMercator().fitExtent([[70,70],[W-70,H-70]], box)`.
## 3. Plan the world (write it at the top of World.tsx)
- Fixed world positions for every object (desk objects >= 600 px apart so glides travel); one `CAM: CK[]` list keyed to word
  times; separate state keys for the globe (lon/lat/k); `timeline.json` = labels (type/roll events), flips, sfx list.
- Each section = one environment + one device from the bank; at least one living illustration per chapter.
## 4. Code
Start from the reference structure (`_example-falklands-1982/World.tsx`, `Diorama.tsx`) - never its layout/content.
Components from `dossier-creative-toolkit`. Rules: only frame-driven animation; hooks before any early `return null`;
frozen time for scenes off camera; `npx tsc -p .` must pass (run in `00-setup/engine`).
## 5. QA stills (mandatory, look at them)
`cd 00-setup/engine && node ../tools/stills.mjs <CompId> /tmp/qa <t1> <t2> ...` (one per section + transitions). Tile them
into a sheet (PIL) and LOOK, next to `02-videos/_example-falklands-1982/reference/screens/` (match or beat that polish): composition, clipping, overlaps, readability, "does everything move" (compare t and t+0.5),
section variety. Fix, re-check.
## 6. Sound + mix (dossier-sound)
- Add a sound for EVERY animation event to `timeline.json` `sfx` (typing/flaps/rolls are automatic from `ev`/`flips`);
  camera moves stay silent (the mixer drops whoosh/whip/riser/flash). Then:
  `python3 00-setup/tools/mix_studio.py <timeline.json> <voice.wav> 00-setup/engine/public/sfx 02-videos/<slug>/mix`
- Per-second check (paste and run):
  ```
  python3 - <<'P'
  import soundfile as sf, numpy as np, pyloudnorm as pyln; d='02-videos/<slug>/mix/stems/'
  v,sr=sf.read(d+'voice.wav'); fx=sf.read(d+'sfx.wav')[0]+sf.read(d+'beds.wav')[0]; m=pyln.Meter(sr,block_size=0.4)
  L=lambda x,a: m.integrated_loudness(x[int(a*sr):int((a+1)*sr)])
  print(' '.join(f'{t:.0f}s:{L(v,t)-L(fx,t):.0f}' for t in np.arange(0,len(v)/sr-1,1.0)))
  P
  ```
## 7. Render (muted) + mux
- Short (< 2 min): `cd 00-setup/engine && npx remotion render <CompId> ../../99-exports/<slug>_muted.mp4 --muted --concurrency=$(nproc) --crf=17`
- Long: `bash ../tools/render_long.sh <CompId> ../../99-exports/<slug>_muted.mp4 <mix.wav>` (chunked, resumable).
- `bash 00-setup/tools/mux.sh 99-exports/<slug>_muted.mp4 02-videos/<slug>/mix/mix.wav 99-exports/<slug>.mp4`
  -> `<slug>.mp4` (master) + `<slug>_share.mp4` (smaller) + loudness readout (-14 LUFS, peak <= -1.5).
## 8. Final QA + delivery
`python3 00-setup/tools/contact_sheets.py 99-exports/<slug>.mp4 /tmp/cs --fps 0.5 --cols 5 --rows 3` and LOOK.
Deliver: share MP4 (send the file), master path, voice mp3 (`stems/voice.wav` -> mp3), stems, credits (Natural Earth, voice
source, research sources). One-line milestones while working; final message short: what was made, measured audio levels,
honest limitations, "changes? mm:ss + what". Update `_ledger.md` (one row per section: device, environment, camera, sounds).
## Revisions
Audio-only -> re-mix + mux (no render). Visual -> edit, stills, re-render (or only affected chunks with render_long.sh).
Re-voice -> dossier-voice section 4.
