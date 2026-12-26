---
name: dossier-illustration
description: LIVING ILLUSTRATIONS - the viewer's favourite signature (the animated 2D harbour scene at 0:11 of the Falklands example). Side-view engraved scenes where everything moves with parallax. Use when planning (Stage 5) and building (Stage 7) every Vintage Dossier video; they are mandatory.
---
# Living illustrations (MUST in every video)
The viewer called the 0:11 shot of the reference ("HMS Hermes leaves Portsmouth": paper plate, engraved sky, lighthouse coast
sliding away, escorts, carrier pitching with bow spray + wake + funnel smoke, helicopter, gulls, convoy rising over the horizon,
ship counter) "absolutely amazing". Future videos must use MORE of this. Code: `src/videos/_example-falklands-1982/Diorama.tsx`.
See it: `02-videos/_example-falklands-1982/reference/clip_1080p_LIVING-ILLUSTRATION_10.6-13.5s.mp4`, `screens/05-06`,
`study/illustration_8fps_00.jpg` (frame by frame - count the moving layers).

## Quotas
- At least ONE living illustration per chapter; ~20-25 % of runtime overall (30 s video: 1 scene of 2-3 s; 10 min: 8-12 scenes).
- Each scene 2-6 s on screen; enter with a whip-pan / crane / zoom-through from the desk, leave the same way (camera SILENT).
- Never two illustrations back to back; alternate with globe/chart/document/data sections.

## Anatomy (all of these, every time)
1. **Plate**: `PaperCard` (fibre paper, tape) holding one `<svg>`; double ink frame; paper multiply overlay on top of the scene.
2. **Sky**: `SkyEngraved` (day/night hatch) + sun/`Moon` + `CloudPuff`s drifting.
3. **4+ parallax layers** moving at different speeds: far skyline/coast/`Hills` (slow) -> mid objects -> hero -> near waves/
   ground/rain (fast). Parallax direction sells travel (background moves opposite to the hero's travel).
4. **Hero moves for real**: bob/pitch, wheels turn (`SteamTrain`, `VintageCar`), rotors spin (`Helo`), bow spray (`BowWave`),
   wake, smoke (`Smokestack`), headlight beams, window flicker (`Skyline`).
5. **Life details**: gulls, rain, searchlights, lamp flicker, flags waving (`Flag`), horizon objects rising one by one.
6. **One typed tape** (date + place) and at most one leader label / one counter (`SvgTape`, `Leader`, rolling number).
7. Freeze the scene time when the camera is elsewhere (`const ss = live ? s : frozen`) so pull-backs show a still plate.

## Scene recipes by niche (combine components; invent new silhouettes freely - ink + paper palette)
- **War at sea**: harbour/sea: `WaveRow` x 10 (3 speeds), `ShipPro` escorts, carrier/battleship hero, `Helo`, `Gull`, convoy on horizon.
- **Air war**: aircraft formation over `CloudPuff` layers, flak bursts (`Explosion` small), searchlights from ground, contrails.
- **Land war**: `Hills` + column of trucks/tanks (`TankIcon` side, or draw), dust trails, artillery flashes on the horizon.
- **Crime / noir**: night `SkyEngraved` + `Moon` + two `Skyline`s + `Rain` + `StreetLamp` + `VintageCar` with headlights,
  a silhouette doorway light; police searchlights for the chase.
- **British Raj / colonial**: `Hills`, palms/temple domes silhouettes, `SteamTrain` crossing a bridge (draw arches), telegraph
  poles passing fast in the foreground, dust; monsoon `Rain`.
- **Spies / Cold War**: border checkpoint at night, searchlights, barbed-wire line passing in the foreground, a car waiting.
- **Heists**: bank facade at night, guard lamp swinging, getaway `VintageCar`, clock tower hands moving.
- **Assassinations**: motorcade (cars in a row, flags on fenders) passing buildings; crowd shown only as silhouettes of
  hats/umbrellas (no cartoon people faces).
- **Disasters**: plant/ship/building silhouette with growing smoke plume (`Smokestack` large), alarm light pulsing.
- **70s-90s**: skyline with lit billboards (plain shapes), TV antennas, jet airliner, helicopter news chopper.
Rules: no cartoon PEOPLE (silhouettes of objects/vehicles/buildings; tiny crowd silhouettes allowed), no gore, no modern UI.

## Build checklist
- Start from `Diorama.tsx` structure (constants W/H/HZ, layers in order, `ss` frozen time), not its content.
- Stills at 3 moments of the scene; the hero must read in 1 s; labels must not cover the hero.
- Sound: only for things that visibly move in the scene (horn, rotor, gulls, a passing car or train) - no background beds; see `dossier-sound`. No whoosh for the camera entering.
