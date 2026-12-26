---
name: dossier-creative-toolkit
description: Catalogue of the Vintage Dossier PRO Remotion components (kit.tsx, pro.tsx, anim.tsx, env.tsx) with their props, plus layout recipes per story type. Use while planning the storyboard (Stage 5) and coding (Stage 7).
---
# Components (import from "../../styles/dossier/<file>")
## kit.tsx (base)
`useSec()` -> {f,s,fps,fr} · `clamp` · `PenPath d t dur width color` · `wobblyEllipse(cx,cy,rx,ry,seed)` · `Roll from to t t2`
· `Stamp text t x y rot size` · `TypeLabel text t cps size bar style` · `BurnFlash t dur color` · `FilmLayer vignette` · `PulseMarker`.
## pro.tsx (camera, light, materials, maps, premium icons)
- `Cam3D keys:CK[] shakes:{t,amp,dur}[] hand focus maxBlur` · `camAt(keys,s)` · `EZ` easings · `CK={t,x,y,z,tilt,roll,e}`.
- `ProDesk x0 y0 w h` · `LampPools pools:{x,y,r,a}[]` · `Blinds x0 y0 w h angle op sweep:{a,b,dist,rot}` · `DustBeam` ·
  `DepthOfField amt` · `LightGrade v` · `Fade a b from to`.
- `PaperCard x y w h rot t0 from:[dx,dy,drot] tape exit bg` (children = card content, absolute).
- `FlapCell seq w h size dur font` · `flipSeq(init, final, tLand, spins, step, charset, key)` · `flipTimes(seqs)`.
- Geometry: `fixWinding(geom)` (ALWAYS for d3) · `geoDense(lonlat[], step)` · `along(pts,u)->{p,ang,i}` · `subPath(pts,u0,u1)` ·
  `dOf(pts)` · `qPts(a,c,b,n)`.
- `Globe cx cy R lon lat k land borders id dim` + render-prop children `(g)=>...` with `g.P(lonlat)`, `g.path(feature)`, `g.vis(ll)`, `g.k`, `g.R`.
- `InkHighlight d t rgb seed reach id out hatch width fill` (globe or chart) · `RGB.red/blue/ochre`.
- `SvgTape x y text t cps size red anchor out` · `Leader a b t text size red anchor out` · `Engrave x y text t size italic op out`.
- Icons: `ShipPro x y t size flip seed dark list` · `JetPro p ang trail size alt op` · `MissilePro pts t t2 size` ·
  `Explosion x y t size plumeUntil` · `FirePro x y t size` · `RoutePro pts u color width` · `PulsePro x y t r color` ·
  `PenArrow pts t dur width color`.
## anim.tsx (things that move and live)
`Flag x y kind:"ar"|"uk" size raise:[t0,t1] lower:[t0,t1] appear id` (add more FlagArt kinds as needed: draw real flags) ·
`WakeTrail pts u len width` · `Wisps x y n height color width drift seed` (steam/smoke) · `CloudShadows w h n speed seed` ·
`SeaShimmer pts size` · `ForeLayer cam items:FG[] {x,y,r,f,kind:disc|ring|bar,rot,op}` · `Letterbox a b h` · `DayNight a b cycles depth`
· `SectionGrade a b sat bright` · `rackFocus(s,a,b,from)` · `WaveRow y x0 x1 amp wl speed width op phase` · `CloudPuff x y sc seed`
· `Gull x y s sc ph` · `Helo x y s sc` · `DeckJet x y sc` · `Smokestack x y s wind n sc` · `BowWave x y s sc` · `MonoText`.
## env.tsx (living-illustration environments)
`SkyEngraved w hz night` · `Moon x y r s` · `Skyline w hz s seed speed scale tone` (window flicker) · `Rain w h s n angle op` ·
`Searchlights xs y s len` · `StreetLamp x y s h` · `VintageCar x y s sc speed lights` · `SteamTrain x y s sc speed cars` · `Hills w hz s speed tone amp seed`.
## variety.tsx (themes + alternative map styles)
`THEMES` (8 presets) · `ThemeGrade theme` · `fitProj(box,w,h)` · `SketchChart w h box features t dur id ink wash children(P)` ·
`ReliefChart w h box features t id height land side sea children(P)` · `WarTable w h box features t id children(P)` ·
`WoodBlock pts t t2 color label size seed` · `pick(list, key)`. Features = geo shapes passed through `fixWinding`.
New silhouettes: draw them as ink paths in the same style (fill #2e251c / INK, cream highlights, one accent red), animate every part.

# Recipes (sections; mix devices from dossier-style; living illustration in every chapter)
- **War origin**: flap date -> globe zoom to the region (aggressor ink-bleed, leader label) -> fleet/columns moving with wakes
  -> living illustration of the mobilisation -> burn -> operational chart (vehicles, routes, strikes) -> document/blueprint ->
  time-lapse to the outcome -> stamp -> casualty data card -> pull-back to the globe.
- **Crime case**: rack-focus on a case-file card (CASE NO / DATE / CITY tapes) -> night-city living illustration (rain, lamp,
  car) -> city chart with route + pulses -> evidence card with red-pen circles -> timeline strip of cards -> verdict stamp
  (GUILTY / UNSOLVED / CASE CLOSED).
- **British Raj**: 1880-1930 basemap (fetch_basemap.sh + make_geo --hist) -> province ink-bleed -> steam-train living
  illustration -> telegram document line-draw -> data card -> stamp.
- **Heist**: blueprint floor plan drawing itself + a dot moving through rooms with a clock counter -> night bank living
  illustration (getaway car) -> route chart -> money counter race -> stamp.
- **Spies**: network board (cards + strings) -> checkpoint living illustration (searchlights) -> cipher text typed and decoded
  (letters scramble then settle) -> map dead-drop route -> stamp.
- **Disaster / incident**: big number card -> chart pulse + fire -> plant/ship living illustration with growing plume ->
  time-lapse -> strikethrough myth reveal.
Map framing: story region in the middle 50 % of a chart plate; globe for distance/scale moments; flat chart for action.
