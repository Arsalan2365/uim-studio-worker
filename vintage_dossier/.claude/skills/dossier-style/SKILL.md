---
name: dossier-style
description: The locked Vintage Dossier PRO look - camera language, lighting, materials, motion numbers, the editing-device bank (different editing per section), and bans. Use whenever designing, coding or reviewing any frame.
---
# PRO style (calibrated on the approved Falklands reference)
## World & light
- One desk world per chapter: `ProDesk` (desk_big.jpg) + `LampPools` (warm soft-light pools on the active objects) +
  `Blinds` (venetian-blind shadows over everything, slow drift; `sweep` = time-lapse) + props (mug with steam `Wisps`,
  ashtray with cigarette smoke, brass lamp base, ruler, pencil, paperclip, coffee ring).
- Screen layers in this order: `ForeLayer` (out-of-focus foreground objects, parallax f=1.7-1.8) -> `DepthOfField`
  (tilt-shift, amount = (tilt-4)/4.5) -> `DayNight` -> `SectionGrade` -> `Letterbox` -> `DustBeam` -> `LightGrade` ->
  `BurnFlash` -> `FilmLayer` (vignette 0.35) -> `Fade`s.
## Camera (`Cam3D` keys {t,x,y,z,tilt,roll,e})
- Always alive: handheld Perlin drift (hand=1) + 3-7 % push per beat. Tilt 0-33 deg = low angle over the desk.
- Easings into a key: `io` glide, `soft` drift, `out` arrive/settle, `in` accelerate, `crash` snap zoom, `over` overshoot.
- Moves: crane reveal (tilt 33->16, z 1.55->0.8), whip pan (0.2-0.35 s, mid key z ~0.82, roll +-1.5), crash zoom (z x1.4-2.4
  in 0.15-0.45 s, then shake), whole-desk reveal (z 0.34), follow-cam (track a moving object), rack focus (`focus` blur 9->0).
- Motion blur is automatic from velocity (directional). Shakes: {t, amp 8-34, dur 0.35-0.75}.
## Materials & objects
- Paper: `PaperCard` (fibre texture, curl shading, edge burn, tape strips, lamp-consistent lift shadow, spring drop).
- Dates: split-flap desk calendar (`FlapCell` + `flipSeq`, red dot lands with the year); time-lapse = fast flips + DayNight + Blinds sweep.
- Globe: `Globe` engraved (ocean hatch, graticule, coastal water-lines, brass meridian, limb shading); multi-scale zoom via k
  (1 -> 12); highlights with `InkHighlight` (pen trace -> glow -> ink bleed -> drifting hatch).
- Charts: Mercator `fitExtent` plate with double neat-line, compass rose (spins in), scale bar, `SeaShimmer`, `CloudShadows`,
  engraved labels (`Engrave`), `Leader` labels, `PulsePro`, `PenArrow`, `RoutePro`, `WakeTrail`.
- Documents: blueprint line-draw (PenPath per stroke), dimension lines, red pen ellipse, damage hatch spreading, smoke wisps.
- Data: rolling numbers (Libre Baskerville 150-190 px), icon arrays (staggered pops), legends typed.
- Typewriter: `SvgTape`/`TypeLabel` Courier Prime bold caps, tracking .08em, black tape or red tape for KEY FACT.
## EDITING-DEVICE BANK (rotate; neighbouring sections never share one; log them in the ledger)
1 rack-focus open · 2 crane reveal · 3 whip pan into a living illustration · 4 zoom-through / multi-scale globe zoom ·
5 follow-cam on a moving object · 6 crash zoom + shake · 7 letterbox + slow-in (missile/bullet/decisive second) ·
8 whole-desk reveal (z~0.34) · 9 time-lapse (flip fast-forward + DayNight + blinds sweep) · 10 section grade (quiet/memorial)
· 11 burn-flash chapter change · 12 split timeline (two cards racing) · 13 document line-draw · 14 stamp verdict ·
15 pull-back ending with lamp dim · 16 match cut (shape on a photo/plate becomes the map shape) · 17 counter/odometer race ·
18 searchlight sweep reveal (night scenes) · 19 strikethrough reveal ("NOT X. Y.") · 20 freeze + red-pen annotate.
## Motion numbers
Card drop spring {15,140,.9}; stamp spring {14,420,.5}; icon pop {9-10, 200-220, .6}; pen ellipse 0.45-0.5 s; trace 0.6 s;
ink bleed 0.9 s; leader 0.3 s + typing 26-36 cps; whip 0.2-0.35 s; crash 0.15-0.45 s; flap 0.13 s (fast 0.05 s).
Map tints: aggressor 168,44,40 · defender 52,98,160 · ally 64,138,84 · neutral 196,150,60.
## VARIETY - no templated videos (MUST; log the choices in `_ledger.md`)
Every video picks NEW values - never the same as the previous video, and avoid repeating within the last three:
- **THEME** (`variety.tsx` THEMES): classicSepia, noirSteel, rajTeak, coldWarGrey, navalNavy, desertKhaki, bloodLeather, ashDisaster.
  Apply: `make_textures_pro.py --seed <new> --desk-dark .. --desk-light ..` (theme colours), `<ThemeGrade theme={..}/>`,
  theme accent for stamps/pen, props that fit the story (telex for spies, ledger book for heists, railway timetable for Raj).
- **MAIN MAP STYLE** (one per video, others as support): engraved globe (pro `Globe`, max every 3rd video) · operational chart
  (example) · `SketchChart` (hand-drawn, draws itself) · `ReliefChart` (raised 2.5D relief, use tilt 20-35) · `WarTable`
  (+ `WoodBlock` units) · pin-board map with strings (kit `StringLine` + `Pin`) · newspaper map clipping · city street plan
  (crime) · railway map (Raj) · nautical chart (sea). Build new styles when a story needs one.
- **OPENER** (first 3 s): flip calendar · typed telegram · newspaper headline slamming down · case-file stamp · film-reel
  countdown leader · radio dial tuning with a date · ticking bomb clock · photograph developing in a tray · map drawing itself.
- **LIVING ILLUSTRATIONS**: new scenes per story (`dossier-illustration`), never the Falklands harbour again.
- **Editing devices**: prefer the ones least used in the ledger.
Showcase of the extra map styles: composition `MapStyles` (`node ../tools/stills.mjs MapStyles /tmp/ms 1.9 3.6 5.5`).

## Bans
Same theme / main map style / opener as the previous video · Static frames > 1 s · two identical neighbouring sections · flat full-screen photos without the print/plate treatment ·
modern UI, neon, glossy gradients · emojis · stock glitch transitions · captions/subtitles (text only as tapes/labels/
engraving) · cartoon PEOPLE faces (vehicles, objects, silhouettes only) · gore · music beds · whoosh on camera moves.
