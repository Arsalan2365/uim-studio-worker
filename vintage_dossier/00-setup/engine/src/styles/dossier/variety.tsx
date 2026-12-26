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
/** small helper: a deterministic per-video choice from a list (e.g. pick(THEME_KEYS, slug)) */
export const pick = <X,>(list: X[], key: string) => list[Math.floor(random(key) * list.length)];
