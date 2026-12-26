# Reference: "Falklands 1982" (30 s) - approved by the viewer as "top class"
Watch the contact sheet (`contact_sheet.jpg`). Code: `00-setup/engine/src/videos/_example-falklands-1982/` (World.tsx = desk
world + camera + globe + chart + blueprint + calendar + data card; Diorama.tsx = the living illustration).
Render it yourself to study it: `cd 00-setup/engine && npx remotion render ExampleFalklands1982 /tmp/ex.mp4 --muted`
then `bash ../tools/mux.sh /tmp/ex.mp4 public/_example-falklands-1982/mix.mp3 /tmp/ex_final.mp4`.

**The viewer's favourite moment: 0:11 - the living illustration** (HMS Hermes leaving Portsmouth: everything moves, 4+ parallax
layers, whip-pan in and out). Future videos need MORE of these -> skill `dossier-illustration`.

Section map (devices from `dossier-style`): see `02-videos/_ledger.md` rows `_example-falklands-1982`.
Voice: the demo uses a test narration that was re-timed onto the original timeline with `warp_to_timeline.py` (key words +-3
frames). Real videos use the VIEWER's own voiceover (Stage 6).
Sound: warm studio pack + `mix_studio.py` (FX 12 LU under voice, every animation has its sound, ONLY camera moves silent, master -14 LUFS).
Files here: `script.txt` (narration), `script_spoken.txt`, `spoken.json`, `words.json` (timeline clock), `words_demo_voice.json`,
`credits.txt`. Lessons learned while making it are baked into the skills (sound feedback history in `dossier-sound`).
Do NOT copy its layout or topic. Beat it.
