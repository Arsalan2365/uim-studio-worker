// Vintage Dossier VARIETY layer: per-video THEMES and alternative MAP STYLES so no two videos look alike.
// Map styles here: SketchChart (a hand-drawn map that draws itself), ReliefChart (raised 2.5D relief map with contours that
// rises out of the table), WarTable (dark war-room table, chalk coastlines, sliding wooden unit blocks).
// The engraved Globe (pro.tsx) and the operational chart (example) are two more styles - rotate them (see dossier-style).
import React from "react";
import { AbsoluteFill, interpolate, random, spring } from "remotion";
import { noise2D } from "@remotion/noise";
import { geoGraticule, geoMercator, geoPath, GeoPermissibleObjects } from "d3-geo";
import { clamp, useSec } from "./kit";
import { EZ, INK, P2, along, subPath, dOf } from "./pro";

// ------------------------------------------------------------------ THEMES (pick ONE new theme per video, log it in the ledger)
export type Theme = { name: string; deskDark: string; deskLight: string; grade: string; gradeMode: "soft-light" | "multiply" | "color"; gradeOp: number; accent: string; mood: string };
export const THEMES: Record<string, Theme> = {
  classicSepia: { name: "Classic Sepia", deskDark: "14,11,9", deskLight: "58,45,34", grade: "#c89a5a", gradeMode: "soft-light", gradeOp: 0.18, accent: "#b8262b", mood: "default archive (used by the Falklands reference)" },
  noirSteel: { name: "Noir Steel", deskDark: "10,12,15", deskLight: "44,50,58", grade: "#5a7898", gradeMode: "soft-light", gradeOp: 0.28, accent: "#c23a32", mood: "crime, night, rain, interrogation" },
  rajTeak: { name: "Raj Teak", deskDark: "22,12,6", deskLight: "92,58,30", grade: "#d9a44e", gradeMode: "soft-light", gradeOp: 0.26, accent: "#9c2a1c", mood: "British Raj, colonial, heat, monsoon" },
  coldWarGrey: { name: "Cold War Grey", deskDark: "16,17,16", deskLight: "60,64,58", grade: "#8a9a86", gradeMode: "color", gradeOp: 0.14, accent: "#b03030", mood: "spies, East/West, bureaucracy" },
  navalNavy: { name: "Naval Navy", deskDark: "8,12,20", deskLight: "34,46,66", grade: "#4c6c9a", gradeMode: "soft-light", gradeOp: 0.24, accent: "#c8402c", mood: "sea battles, ships, submarines" },
  desertKhaki: { name: "Desert Khaki", deskDark: "26,20,12", deskLight: "104,86,58", grade: "#d6b27a", gradeMode: "soft-light", gradeOp: 0.24, accent: "#a8321e", mood: "desert wars, Middle East, North Africa" },
  bloodLeather: { name: "Blood Leather", deskDark: "20,8,8", deskLight: "70,30,26", grade: "#9a3a30", gradeMode: "soft-light", gradeOp: 0.2, accent: "#d9b36a", mood: "assassinations, murders, coups (accent becomes brass/gold)" },
  ashDisaster: { name: "Ash", deskDark: "14,14,14", deskLight: "52,52,50", grade: "#9a9a92", gradeMode: "color", gradeOp: 0.3, accent: "#c8622a", mood: "disasters, industrial accidents, fire" },
  // --- Batch 1: 24 curated vintage-locked themes across all 7 niches (total 32) ---
  observatoryNight: { name: "Observatory Night", deskDark: "#0b0e14", deskLight: "#1b2230", grade: "#1d2a42", gradeMode: "soft-light", gradeOp: 0.42, accent: "#c89b3c", mood: "deep space" },
  apolloGraphite:   { name: "Apollo Graphite",   deskDark: "#12151a", deskLight: "#252b34", grade: "#2d3748", gradeMode: "soft-light", gradeOp: 0.36, accent: "#d97706", mood: "lunar" },
  eclipseUmber:     { name: "Eclipse Umber",     deskDark: "#110d0b", deskLight: "#261c17", grade: "#3b2316", gradeMode: "multiply",   gradeOp: 0.24, accent: "#b84a27", mood: "cosmic" },
  starAtlasBlue:    { name: "Star Atlas Blue",   deskDark: "#0c1420", deskLight: "#1c2d45", grade: "#1e3a5f", gradeMode: "soft-light", gradeOp: 0.40, accent: "#d4b483", mood: "astronomy" },
  abyssalTrench:    { name: "Abyssal Trench",    deskDark: "#081216", deskLight: "#142a33", grade: "#0f2e3a", gradeMode: "soft-light", gradeOp: 0.42, accent: "#b55239", mood: "deep ocean" },
  arcticIce:        { name: "Arctic Ice",        deskDark: "#141d22", deskLight: "#2d3e46", grade: "#4a6572", gradeMode: "soft-light", gradeOp: 0.34, accent: "#8c2d19", mood: "polar" },
  brassCompass:     { name: "Brass Compass",     deskDark: "#17140d", deskLight: "#2f2818", grade: "#4a3d20", gradeMode: "soft-light", gradeOp: 0.30, accent: "#9e2a2b", mood: "maritime" },
  salvageSlate:     { name: "Salvage Slate",     deskDark: "#101618", deskLight: "#223033", grade: "#2c4045", gradeMode: "soft-light", gradeOp: 0.38, accent: "#c96f32", mood: "wreck" },
  terracottaRome:   { name: "Terracotta Rome",   deskDark: "#1b110c", deskLight: "#362218", grade: "#5c2e1c", gradeMode: "soft-light", gradeOp: 0.34, accent: "#8c2d19", mood: "ancient" },
  papyrusNile:      { name: "Papyrus Nile",      deskDark: "#1c160e", deskLight: "#3a2e1d", grade: "#634f2c", gradeMode: "soft-light", gradeOp: 0.30, accent: "#7c3f1d", mood: "egypt" },
  marbleAthens:     { name: "Marble Athens",     deskDark: "#181714", deskLight: "#333029", grade: "#4e493d", gradeMode: "soft-light", gradeOp: 0.28, accent: "#9b3b2e", mood: "classical" },
  bronzeMesopotamia:{ name: "Bronze Ur",         deskDark: "#1a130b", deskLight: "#352616", grade: "#593e20", gradeMode: "multiply",   gradeOp: 0.22, accent: "#a83820", mood: "bronze age" },
  velvetNoir:       { name: "Velvet Noir",       deskDark: "#0f0d10", deskLight: "#211c24", grade: "#2e2433", gradeMode: "soft-light", gradeOp: 0.36, accent: "#a62c2b", mood: "mystery" },
  gaslightFog:      { name: "Gaslight Fog",      deskDark: "#141412", deskLight: "#2c2b26", grade: "#403e34", gradeMode: "soft-light", gradeOp: 0.34, accent: "#b85c24", mood: "victorian" },
  cipherGreen:      { name: "Cipher Green",      deskDark: "#0d1410", deskLight: "#1d2b22", grade: "#274030", gradeMode: "soft-light", gradeOp: 0.38, accent: "#c2412d", mood: "espionage" },
  midnightArchive:  { name: "Midnight Archive",  deskDark: "#0e1017", deskLight: "#1e2230", grade: "#293047", gradeMode: "soft-light", gradeOp: 0.38, accent: "#b83a2d", mood: "classified" },
  blueprintCyan:    { name: "Blueprint Cyan",    deskDark: "#0c1824", deskLight: "#1b3248", grade: "#1f4060", gradeMode: "soft-light", gradeOp: 0.40, accent: "#d1603d", mood: "engineering" },
  ironFoundry:      { name: "Iron Foundry",      deskDark: "#141110", deskLight: "#2a2320", grade: "#42332c", gradeMode: "soft-light", gradeOp: 0.34, accent: "#c45129", mood: "industrial" },
  patentLinen:      { name: "Patent Linen",      deskDark: "#1c1914", deskLight: "#383228", grade: "#574d3b", gradeMode: "soft-light", gradeOp: 0.28, accent: "#8e2f23", mood: "invention" },
  copperWorkshop:   { name: "Copper Workshop",   deskDark: "#1a120d", deskLight: "#36251a", grade: "#593a26", gradeMode: "soft-light", gradeOp: 0.32, accent: "#b84524", mood: "craft" },
  empireCrimson:    { name: "Empire Crimson",    deskDark: "#190e0e", deskLight: "#331c1c", grade: "#4f2525", gradeMode: "multiply",   gradeOp: 0.22, accent: "#9c2024", mood: "conflict" },
  treatyOlive:      { name: "Treaty Olive",      deskDark: "#14160f", deskLight: "#2a2e20", grade: "#3f452e", gradeMode: "soft-light", gradeOp: 0.34, accent: "#a83328", mood: "diplomacy" },
  pressroomInk:     { name: "Pressroom Ink",     deskDark: "#121212", deskLight: "#262626", grade: "#383838", gradeMode: "soft-light", gradeOp: 0.32, accent: "#a82626", mood: "newsprint" },
  almanacAmber:     { name: "Almanac Amber",     deskDark: "#1a150e", deskLight: "#352b1c", grade: "#57452b", gradeMode: "soft-light", gradeOp: 0.30, accent: "#9e3022", mood: "facts" },
};
/** screen-space colour grade for the chosen theme (place after LightGrade, before FilmLayer) */
export const ThemeGrade: React.FC<{ theme: Theme }> = ({ theme }) =>
  <AbsoluteFill style={{ background: theme.grade, mixBlendMode: theme.gradeMode, opacity: theme.gradeOp, pointerEvents: "none" }} />;

// shared projection helper: Mercator fitted to a lon/lat box inside w x h
export const fitProj = (box: [number, number, number, number], w: number, h: number, pad = 60) =>
  geoMercator().fitExtent([[pad, pad], [w - pad, h - pad]], { type: "MultiPoint", coordinates: [[box[0], box[1]], [box[2], box[3]]] } as GeoJSON.MultiPoint);

// ------------------------------------------------------------------ MAP STYLE 1: SketchChart (hand-drawn, draws itself)
/** pencil/ink map drawn live: coastline strokes reveal over [t, t+dur], wobbly hand line, pencil-hatched sea, wash fills in after.
 *  features: GeoJSON features (fixWinding first). children get the projection to place overlays. */
export const SketchChart: React.FC<{ w: number; h: number; box: [number, number, number, number]; features: GeoPermissibleObjects[]; t: number; dur?: number; id: string; ink?: string; wash?: string; children?: (P: (ll: P2) => P2) => React.ReactNode }> =
  ({ w, h, box, features, t, dur = 1.6, id, ink = "#2b2118", wash = "rgba(196,170,120,0.35)", children }) => {
    const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj);
    const P = (ll: P2) => proj(ll) as P2; const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
    const fill = interpolate(s, [t + dur * 0.7, t + dur + 0.6], [0, 1], clamp); const grid = interpolate(s, [t - 0.4, t + 0.4], [0, 1], clamp);
    const d = features.map((f) => path(f) ?? "").join(" "); const g = path(geoGraticule().step([2, 2]).extent([[box[0] - 4, box[1] - 4], [box[2] + 4, box[3] + 4]])()) ?? "";
    return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
      <defs>
        <filter id={`wob${id}`}><feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves={2} seed={4} /><feDisplacementMap in="SourceGraphic" scale={5} /></filter>
        <pattern id={`hat${id}`} width={10} height={10} patternUnits="userSpaceOnUse" patternTransform="rotate(-35)"><line x1={0} y1={5} x2={10} y2={5} stroke="rgba(60,48,32,0.16)" strokeWidth={1.3} /></pattern>
        <clipPath id={`lc${id}`}><path d={d} /></clipPath>
      </defs>
      <rect width={w} height={h} fill={`url(#hat${id})`} opacity={grid} />
      <path d={g} fill="none" stroke="rgba(60,48,32,0.22)" strokeWidth={1} strokeDasharray="4 6" opacity={grid} />
      <rect width={w} height={h} fill={wash} clipPath={`url(#lc${id})`} opacity={fill} />
      <g filter={`url(#wob${id})`}>
        <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke={ink} strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" />
        <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - Math.max(0, draw - 0.08)} fill="none" stroke={ink} strokeWidth={1} opacity={0.45} transform="translate(2,1.5)" />
      </g>
      {children ? children(P) : null}
    </svg>;
  };

// ------------------------------------------------------------------ MAP STYLE 2: ReliefChart (raised 2.5D relief, rises from the table)
/** land is extruded as stacked layers (side walls shaded), top face with contour rings and hill-shade noise; the relief
 *  "rises" with a spring at t. Looks best with a tilted Cam3D (tilt 20-35). */
export const ReliefChart: React.FC<{ w: number; h: number; box: [number, number, number, number]; features: GeoPermissibleObjects[]; t: number; id: string; height?: number; land?: string; side?: string; sea?: string; children?: (P: (ll: P2) => P2) => React.ReactNode }> =
  ({ w, h, box, features, t, id, height = 22, land = "#cdbb8e", side = "#6e5a3a", sea = "#5f7280", children }) => {
    const { f, fr, fps, s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
    const rise = f < fr(t) ? 0 : spring({ frame: f - fr(t), fps, config: { damping: 13, stiffness: 90, mass: 1 } }); const H = height * rise;
    const d = features.map((x) => path(x) ?? "").join(" "); const N = 9;
    return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
      <defs>
        <clipPath id={`rc${id}`}><path d={d} transform={`translate(0,${-H})`} /></clipPath>
        <filter id={`hs${id}`}><feTurbulence type="fractalNoise" baseFrequency="0.012" numOctaves={4} seed={9} /><feColorMatrix type="matrix" values="0 0 0 0 0.2  0 0 0 0 0.15  0 0 0 0 0.08  0 0 0 0.55 0" /></filter>
        <pattern id={`sw${id}`} width={26} height={14} patternUnits="userSpaceOnUse" patternTransform={`translate(${(s * 8) % 26},0)`}><path d="M0,7 q6.5,-5 13,0 t13,0" fill="none" stroke="rgba(230,240,245,0.18)" strokeWidth={1.4} /></pattern>
      </defs>
      <rect width={w} height={h} fill={sea} /><rect width={w} height={h} fill={`url(#sw${id})`} />
      <path d={d} fill="rgba(0,0,0,0.35)" transform={`translate(${H * 0.6 + 6},${H * 0.4 + 8})`} style={{ filter: "blur(6px)" }} />
      {Array.from({ length: N }, (_, i) => <path key={i} d={d} fill={side} opacity={0.55 + 0.45 * (i / N)} transform={`translate(0,${-H * (i / N)})`} />)}
      <g transform={`translate(0,${-H})`}>
        <path d={d} fill={land} stroke="#3b2d18" strokeWidth={1.6} />
        <g clipPath={`url(#rc${id})`} transform={`translate(0,${H})`}>
          <rect width={w} height={h} filter={`url(#hs${id})`} transform={`translate(0,${-H})`} />
          {[46, 32, 20, 10].map((sw, i) => <path key={i} d={d} fill="none" stroke={`rgba(70,52,26,${0.22 + i * 0.05})`} strokeWidth={sw} transform={`translate(0,${-H})`} />)}
        </g>
        <path d={d} fill="none" stroke="rgba(255,248,230,0.35)" strokeWidth={1} transform="translate(-1,-1)" />
      </g>
      {children ? children(P) : null}
    </svg>;
  };

// ------------------------------------------------------------------ MAP STYLE 3: WarTable (war-room baize table, chalk, wooden blocks)
export const WarTable: React.FC<{ w: number; h: number; box: [number, number, number, number]; features: GeoPermissibleObjects[]; t: number; id: string; children?: (P: (ll: P2) => P2) => React.ReactNode }> =
  ({ w, h, box, features, t, id, children }) => {
    const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
    const d = features.map((x) => path(x) ?? "").join(" "); const chalk = interpolate(s, [t, t + 1.2], [0, 1], { ...clamp, easing: EZ.io });
    const g = path(geoGraticule().step([1, 1]).extent([[box[0] - 2, box[1] - 2], [box[2] + 2, box[3] + 2]])()) ?? "";
    return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
      <defs>
        <filter id={`ch${id}`}><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={1} seed={2} /><feDisplacementMap in="SourceGraphic" scale={2.5} /></filter>
        <radialGradient id={`lamp${id}`} cx="50%" cy="45%" r="65%"><stop offset="0%" stopColor="rgba(255,236,190,0.22)" /><stop offset="100%" stopColor="rgba(0,0,0,0.55)" /></radialGradient>
      </defs>
      <rect width={w} height={h} fill="#1d2a22" />
      <path d={g} fill="none" stroke="rgba(230,230,215,0.10)" strokeWidth={1.2} />
      <path d={d} fill="#2b3a2e" opacity={chalk} />
      <g filter={`url(#ch${id})`}><path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - chalk} fill="none" stroke="rgba(240,236,220,0.85)" strokeWidth={2.4} strokeLinejoin="round" /></g>
      {children ? children(P) : null}
      <rect width={w} height={h} fill={`url(#lamp${id})`} style={{ mixBlendMode: "multiply" }} />
    </svg>;
  };
/** wooden unit block (top + side faces, unit symbol) that is pushed along a path between t and t2 */
export const WoodBlock: React.FC<{ pts: P2[]; t: number; t2: number; color?: string; label?: string; size?: number; seed?: number }> = ({ pts, t, t2, color = "#a8321e", label = "", size = 46, seed = 0 }) => {
  const { s } = useSec(); if (s < t - 0.3) return null; const u = interpolate(s, [t, t2], [0, 1], { ...clamp, easing: EZ.io });
  const p = along(pts, u).p; const wob = noise2D(`wb${seed}`, s * 3, 0) * 1.2 * (u > 0 && u < 1 ? 1 : 0); const k = size / 46;
  const trail = subPath(pts, 0, u);
  return <g>
    {trail.length > 1 ? <path d={dOf(trail)} fill="none" stroke="rgba(240,236,220,0.35)" strokeWidth={2} strokeDasharray="6 6" /> : null}
    <g transform={`translate(${p[0]},${p[1]}) rotate(${wob}) scale(${k})`}>
      <rect x={-22} y={-14} width={50} height={36} fill="rgba(0,0,0,0.45)" transform="translate(6,8)" style={{ filter: "blur(3px)" }} />
      <rect x={-23} y={-8} width={46} height={30} fill="#5a3a1c" />
      <rect x={-23} y={-16} width={46} height={30} fill={color} stroke="#2a1a0c" strokeWidth={2} />
      <rect x={-15} y={-10} width={30} height={18} fill="none" stroke="#f3e6c8" strokeWidth={2} />
      <path d="M-15,-10 L15,8 M15,-10 L-15,8" stroke="#f3e6c8" strokeWidth={2} />
      {label ? <text x={0} y={30} textAnchor="middle" fontFamily="'Courier Prime', monospace" fontWeight={700} fontSize={12} fill="#f3e6c8">{label}</text> : null}
    </g></g>;
};

// ------------------------------------------------------------------ BATCH 2: 8 NEW VINTAGE-LOCKED MAP STYLES (11 flat + Globe = 12)
type ChartBaseProps = { w: number; h: number; box: [number, number, number, number]; features: GeoPermissibleObjects[]; t: number; dur?: number; id: string; children?: (P: (ll: P2) => P2) => React.ReactNode };

/** BlueprintChart: Prussian cyanotype engineering grid, crisp chalk-white coastline draw-in */
export const BlueprintChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.5, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const g = path(geoGraticule().step([2, 2]).extent([[box[0] - 4, box[1] - 4], [box[2] + 4, box[3] + 4]])()) ?? "";
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <defs>
      <pattern id={`bpg${id}`} width={40} height={40} patternUnits="userSpaceOnUse">
        <path d="M40,0 L0,0 0,40" fill="none" stroke="rgba(220,238,255,0.12)" strokeWidth={1} />
        <path d="M20,0 L20,40 M0,20 L40,20" fill="none" stroke="rgba(220,238,255,0.05)" strokeWidth={0.8} />
      </pattern>
    </defs>
    <rect width={w} height={h} fill="#14324d" />
    <rect width={w} height={h} fill={`url(#bpg${id})`} />
    <path d={g} fill="none" stroke="rgba(220,238,255,0.22)" strokeWidth={1} strokeDasharray="3 5" />
    <path d={d} fill="rgba(220,238,255,0.09)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="rgba(242,248,255,0.92)" strokeWidth={2.3} strokeLinejoin="round" />
    <rect x={16} y={16} width={w - 32} height={h - 32} fill="none" stroke="rgba(242,248,255,0.45)" strokeWidth={2} />
    {children ? children(P) : null}
  </svg>;
};

/** NauticalChart: Aged parchment sea chart with rhumb-line star rays and double-ruled sepia coast */
export const NauticalChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.6, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const cx = w * 0.28, cy = h * 0.62;
  const rays = Array.from({ length: 16 }, (_, i) => {
    const a = (i * Math.PI) / 8;
    return `M${cx},${cy} L${cx + Math.cos(a) * w * 1.4},${cy + Math.sin(a) * w * 1.4}`;
  }).join(" ");
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <defs>
      <radialGradient id={`ncg${id}`} cx="50%" cy="50%" r="72%"><stop offset="0%" stopColor="#d9c9a3" /><stop offset="100%" stopColor="#b8a178" /></radialGradient>
    </defs>
    <rect width={w} height={h} fill={`url(#ncg${id})`} />
    <path d={rays} fill="none" stroke="rgba(78,56,30,0.16)" strokeWidth={1} />
    <path d={d} fill="rgba(168,142,96,0.38)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="#2d2012" strokeWidth={2.8} strokeLinejoin="round" />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="rgba(45,32,18,0.45)" strokeWidth={1} transform="translate(3,3)" />
    <rect x={22} y={22} width={w - 44} height={h - 44} fill="none" stroke="#3a2916" strokeWidth={3} />
    <rect x={30} y={30} width={w - 60} height={h - 60} fill="none" stroke="#3a2916" strokeWidth={1.2} />
    {children ? children(P) : null}
  </svg>;
};

/** TopographicChart: Warm buff survey sheet with layered elevation contour strokes */
export const TopographicChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.6, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const g = path(geoGraticule().step([1.5, 1.5]).extent([[box[0] - 4, box[1] - 4], [box[2] + 4, box[3] + 4]])()) ?? "";
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <rect width={w} height={h} fill="#dfd3b6" />
    <path d={g} fill="none" stroke="rgba(85,72,48,0.18)" strokeWidth={1} />
    {[34, 22, 12].map((sw, i) => (
      <path key={i} d={d} fill="none" stroke={`rgba(128,84,42,${0.18 + i * 0.08})`} strokeWidth={sw} strokeDasharray={i === 0 ? "10 6" : "none"} opacity={draw} />
    ))}
    <path d={d} fill="rgba(182,162,118,0.32)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="#47341e" strokeWidth={2.2} strokeLinejoin="round" />
    {children ? children(P) : null}
  </svg>;
};

/** StarAtlasChart: Deep observatory slate sky, brass equatorial grid, silver-ink coastlines */
export const StarAtlasChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.5, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const g = path(geoGraticule().step([2, 2]).extent([[box[0] - 4, box[1] - 4], [box[2] + 4, box[3] + 4]])()) ?? "";
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <defs>
      <radialGradient id={`sag${id}`} cx="50%" cy="45%" r="70%"><stop offset="0%" stopColor="#1c2738" /><stop offset="100%" stopColor="#0c121b" /></radialGradient>
    </defs>
    <rect width={w} height={h} fill={`url(#sag${id})`} />
    <path d={g} fill="none" stroke="rgba(212,175,98,0.22)" strokeWidth={1.1} />
    <path d={d} fill="rgba(212,175,98,0.08)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="rgba(232,220,192,0.88)" strokeWidth={2.2} strokeLinejoin="round" />
    <rect x={20} y={20} width={w - 40} height={h - 40} fill="none" stroke="rgba(212,175,98,0.52)" strokeWidth={2} />
    {children ? children(P) : null}
  </svg>;
};

/** WoodcutChart: Cream engraving plate with bold black ink cross-hatch sea */
export const WoodcutChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.6, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <defs>
      <pattern id={`wc${id}`} width={12} height={12} patternUnits="userSpaceOnUse">
        <path d="M0,12 L12,0 M-2,2 L2,-2 M10,14 L14,10" stroke="rgba(34,26,18,0.16)" strokeWidth={1.2} />
        <path d="M0,0 L12,12" stroke="rgba(34,26,18,0.08)" strokeWidth={1} />
      </pattern>
    </defs>
    <rect width={w} height={h} fill="#e6dcc6" />
    <rect width={w} height={h} fill={`url(#wc${id})`} />
    <path d={d} fill="#efe7d5" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="#1e1710" strokeWidth={3.4} strokeLinejoin="round" />
    <rect x={18} y={18} width={w - 36} height={h - 36} fill="none" stroke="#1e1710" strokeWidth={5} />
    <rect x={28} y={28} width={w - 56} height={h - 56} fill="none" stroke="#1e1710" strokeWidth={1.5} />
    {children ? children(P) : null}
  </svg>;
};

/** ColdWarRadar: Muted dark-olive vintage CRT phosphor chart with polar range rings */
export const ColdWarRadar: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.4, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const cx = w / 2, cy = h / 2;
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <rect width={w} height={h} fill="#121c15" />
    {[0.18, 0.34, 0.50, 0.66].map((r, i) => (
      <circle key={i} cx={cx} cy={cy} r={Math.min(w, h) * r} fill="none" stroke="rgba(164,198,150,0.16)" strokeWidth={1.2} />
    ))}
    <line x1={0} y1={cy} x2={w} y2={cy} stroke="rgba(164,198,150,0.14)" strokeWidth={1} />
    <line x1={cx} y1={0} x2={cx} y2={h} stroke="rgba(164,198,150,0.14)" strokeWidth={1} />
    <path d={d} fill="rgba(130,175,120,0.14)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="rgba(196,226,180,0.88)" strokeWidth={2.0} strokeLinejoin="round" />
    {children ? children(P) : null}
  </svg>;
};

/** MicrofilmChart: Desaturated archive negative film plate with sprocket perforations */
export const MicrofilmChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.5, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const holes = Array.from({ length: Math.floor(w / 72) }, (_, i) => i * 72 + 24);
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <rect width={w} height={h} fill="#1b1a18" />
    {holes.map((x, i) => (
      <React.Fragment key={i}>
        <rect x={x} y={14} width={28} height={18} rx={4} fill="rgba(220,214,198,0.22)" />
        <rect x={x} y={h - 32} width={28} height={18} rx={4} fill="rgba(220,214,198,0.22)" />
      </React.Fragment>
    ))}
    <rect x={24} y={48} width={w - 48} height={h - 96} fill="#252320" stroke="rgba(220,214,198,0.26)" strokeWidth={1.5} />
    <path d={d} fill="rgba(232,226,210,0.12)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="rgba(238,232,216,0.9)" strokeWidth={2.3} strokeLinejoin="round" />
    {children ? children(P) : null}
  </svg>;
};

/** BrassTableChart: Burnished mahogany & brass engraved relief table with gilded coast */
export const BrassTableChart: React.FC<ChartBaseProps> = ({ w, h, box, features, t, dur = 1.6, id, children }) => {
  const { s } = useSec(); const proj = fitProj(box, w, h); const path = geoPath(proj); const P = (ll: P2) => proj(ll) as P2;
  const d = features.map((f) => path(f) ?? "").join(" ");
  const draw = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io });
  const g = path(geoGraticule().step([2, 2]).extent([[box[0] - 4, box[1] - 4], [box[2] + 4, box[3] + 4]])()) ?? "";
  return <svg width={w} height={h} style={{ position: "absolute", overflow: "hidden" }}>
    <defs>
      <radialGradient id={`btg${id}`} cx="50%" cy="48%" r="72%"><stop offset="0%" stopColor="#3a2819" /><stop offset="100%" stopColor="#1c120a" /></radialGradient>
    </defs>
    <rect width={w} height={h} fill={`url(#btg${id})`} />
    <path d={g} fill="none" stroke="rgba(204,162,84,0.18)" strokeWidth={1.1} />
    <path d={d} fill="rgba(168,128,58,0.22)" opacity={draw} />
    <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - draw} fill="none" stroke="#d9b26a" strokeWidth={2.6} strokeLinejoin="round" />
    <rect x={20} y={20} width={w - 40} height={h - 40} fill="none" stroke="rgba(217,178,106,0.58)" strokeWidth={2.4} />
    {children ? children(P) : null}
  </svg>;
};

/** small helper: a deterministic per-video choice from a list (e.g. pick(THEME_KEYS, slug)) */
export const pick = <X,>(list: X[], key: string) => list[Math.floor(random(key) * list.length)];
