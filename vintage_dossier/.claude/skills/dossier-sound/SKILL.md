---
name: dossier-sound
description: Sound rules for Vintage Dossier videos - building a fresh premium SFX library at setup, which animation gets which sound, levels, ducking and the mix. Use whenever adding SFX to a timeline, mixing, or revising audio.
---
# Sound: every sound belongs to a visible animation
Viewer feedback history: synth SFX were harsh, then "sloppy", camera whooshes were overwhelming, muting animations was
"no SFX at all", and continuous background sounds ("tung tung" beeps, drones, beds) were annoying. Final rule set:

## 1. Only animations make sound - nothing in the background
| on screen | sound |
|---|---|
| text typing on a tape / label / document | typewriter keys (`key0-3`), bell (`carriage`) only after long lines |
| split-flap / flip calendar card | `flap0-2` |
| red string drawn between pins | `string` |
| any line drawing itself: pen circle, underline, arrow, route, border trace, blueprint line, sketch map | `pen` |
| card / print / document landing on the desk | `paper` |
| pin pushed in / marker popping in | `pin` |
| stamp | `stamp` (+ `sub` only for a verdict stamp) |
| ink highlight spreading | `ink` (soft) |
| counter / number rolling, icon array filling | `tick` |
| clock / time-lapse flipping | `clock` |
| jets, missiles, helicopters, ship horn, gulls | `jet`, `missile`, `rotor`, `horn`, `gull` (only while visible) |
| explosion / hit | `impact`, `boom`, `burst` |
- **Never:** background drones, room tones, sea/rain beds, projector loops, beeps/"tung" pings, music. `mix_studio.py` mutes
  `drone`, `sea`, `projector`, `beep` (`MUTED`).
- **Camera moves are silent:** glides, whips, crash zooms, crane reveals, burns -> no whoosh/whip/riser/flash (`CAMERA`).
- Every animation event gets its sound; one sound per event, max 2 layers on a beat. Typing <= 11 keys/s (auto-thinned).
- Check the mixer printout: `placed:` must list the animation sounds; `silent (camera/muted):` only camera/background names.

## 2. Fresh premium SFX library at setup (do this once per new chat, during Stage 0)
1. `setup.sh` builds the studio-synth library into `00-setup/engine/public/sfx/` (always available fallback).
2. **Upgrade it if the platform can:** if the chat/platform has an AI sound-effect generator (e.g. ElevenLabs Sound Effects)
   or a real SFX library is reachable, generate/download every sound listed in `00-setup/tools/sfx_prompts.json` (prompt +
   length given; make 2 versions of keys/flaps), save them in one folder with file names starting with the sound name
   (`key0.mp3`, `paper.wav`, ...), then run `python3 00-setup/tools/import_sfx.py <folder> 00-setup/engine/public/sfx`.
   It converts, trims, cleans and replaces the synth versions. Tell the viewer in one line which library is in use.
3. The viewer may also send a zip of their own SFX any time -> same `import_sfx.py`.

## 3. The mix (`tools/mix_studio.py <timeline.json> <voice.wav> <sfx_dir> <out_dir>`)
- Placement by loudness: per-name targets in `TARGET`; timeline `gain` = relative offsets (+-6 dB) around each name's median.
- Voice chain: HPF 70, -1.5 dB @190, de-esser, 2.2:1 comp, +1.2 dB @3.6 kHz.
- SFX bus (warm): +2.5 dB @110 Hz, -4 dB @3.2 kHz voice pocket, -3 dB @6.5 kHz, 8 kHz low-pass, tape saturation, glue comp.
- Ducking from the voice: SFX -7 dB, big hits -5 dB.
- `FX_UNDER_VOICE = 12` LU (viewer-calibrated: 11 = too loud, 17 = too low). Master -14 LUFS, TP -1.5 dBTP. Stems written.
- "Louder/softer" -> change `FX_UNDER_VOICE` (+-2) or one `TARGET`; re-mix + `mux.sh` (no re-render).

## 4. Report (never claim to have listened)
Master I / peak, FX LU under voice, the `placed:` / `silent:` lines, and the per-second table (pipeline skill).
