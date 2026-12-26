// Vintage Dossier PRO layer: 3D camera, lighting, split-flap, globe, animated highlights, premium icons & FX.
// Same rule as kit.tsx: everything is driven by the current frame (no CSS animation, no timers).
import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, random, spring, staticFile } from "remotion";
import { noise2D } from "@remotion/noise";
import { geoArea, geoDistance, geoGraticule, geoInterpolate, geoOrthographic, geoPath, GeoProjection, GeoPermissibleObjects } from "d3-geo";
import { T } from "./tokens";
import { clamp, useSec } from "./kit";

export const INK = "#2a2118";
export const PAPER = { ocean: "#a89676", land: "#f0e7d1", landDark: "#d9cba7", ink: INK };
export const RGB = { red: "168,44,40", blue: "52,98,160", ochre: "196,150,60" };

// ------------------------------------------------------------------ easing + camera
export type EaseName = "io" | "soft" | "crash" | "over" | "out" | "in" | "lin";
export const EZ: Record<EaseName, (u: number) => number> = {
  io: Easing.bezier(0.65, 0, 0.35, 1), soft: Easing.bezier(0.45, 0, 0.55, 1), crash: Easing.bezier(0.9, 0, 0.12, 1),
  over: Easing.out(Easing.back(1.5)), out: Easing.bezier(0.16, 1, 0.3, 1), in: Easing.bezier(0.7, 0, 0.84, 0), lin: (u) => u,
};
/** camera key: world target x,y; z = screen px per world px; tilt = rotateX (deg, low angle); roll; e = easing INTO this key */
export type CK = { t: number; x: number; y: number; z: number; tilt?: number; roll?: number; e?: EaseName };
export const camAt = (keys: CK[], s: number) => {
  const pick = (a: CK) => ({ x: a.x, y: a.y, z: a.z, tilt: a.tilt ?? 0, roll: a.roll ?? 0 });
  if (s <= keys[0].t) return pick(keys[0]);
  if (s >= keys[keys.length - 1].t) return pick(keys[keys.length - 1]);
  let i = 0; while (i < keys.length - 2 && s >= keys[i + 1].t) i++;
  const a = keys[i], b = keys[i + 1]; const u = EZ[b.e ?? "io"]((s - a.t) / Math.max(1e-6, b.t - a.t));
  const L = (p: number, q: number) => p + (q - p) * u;
  return { x: L(a.x, b.x), y: L(a.y, b.y), z: Math.exp(L(Math.log(a.z), Math.log(b.z))), tilt: L(a.tilt ?? 0, b.tilt ?? 0), roll: L(a.roll ?? 0, b.roll ?? 0) };
};
export type Shake = { t: number; amp: number; dur?: number };
/** perspective camera over a flat world: tilt (rotateX) gives a real low-angle desk, handheld Perlin drift,
 *  impact shakes, and directional motion blur from screen-space velocity. */
export const Cam3D: React.FC<{ keys: CK[]; shakes?: Shake[]; hand?: number; maxBlur?: number; focus?: number; children: React.ReactNode }> = ({ keys, shakes = [], hand = 1, maxBlur = 7, focus = 0, children }) => {
  const { s, fps } = useSec();
  const c = camAt(keys, s), p = camAt(keys, s - 1 / fps);
  const nx = noise2D("hx", s * 0.45, 0) * 16 * hand, ny = noise2D("hy", 0, s * 0.42) * 11 * hand, nr = noise2D("hr", s * 0.3, 4) * 0.4 * hand;
  let sx = 0, sy = 0, sr = 0;
  for (const sh of shakes) {
    const d = sh.dur ?? 0.55; if (s < sh.t || s > sh.t + d) continue; const k = (1 - (s - sh.t) / d) ** 2;
    sx += noise2D(`sx${sh.t}`, s * 22, 0) * sh.amp * k; sy += noise2D(`sy${sh.t}`, 0, s * 22) * sh.amp * 0.75 * k; sr += noise2D(`sr${sh.t}`, s * 18, 2) * sh.amp * 0.025 * k;
  }
  const vx = (c.x - p.x) * c.z, vy = (c.y - p.y) * c.z, vz = Math.abs(Math.log(c.z / p.z)) * 700;
  const bx = Math.max(focus, Math.min(maxBlur, Math.abs(vx) / 20 + vz / 25)), by = Math.max(focus, Math.min(maxBlur, Math.abs(vy) / 20 + vz / 25));
  const blur = bx > 0.35 || by > 0.35;
  return <AbsoluteFill style={{ overflow: "hidden", background: "#0c0a08" }}>
    <svg width={0} height={0} style={{ position: "absolute" }}><filter id="camblur" x="-2%" y="-2%" width="104%" height="104%"><feGaussianBlur stdDeviation={`${bx.toFixed(2)} ${by.toFixed(2)}`} /></filter></svg>
    <AbsoluteFill style={{ perspective: 1500, perspectiveOrigin: "50% 50%", filter: blur ? "url(#camblur)" : undefined }}>
      <div style={{ position: "absolute", left: 0, top: 0, transformOrigin: "0 0", transform: `translate(${960 + sx + nx}px, ${540 + sy + ny}px) rotateX(${c.tilt}deg) rotateZ(${c.roll + sr + nr}deg) scale(${c.z}) translate(${-c.x}px, ${-c.y}px)` }}>{children}</div>
    </AbsoluteFill>
  </AbsoluteFill>;
};

// ------------------------------------------------------------------ desk, light, atmosphere
/** big desk surface (world space) + warm lamp pools + venetian-blind shadows that also fall across documents */
export const ProDesk: React.FC<{ x0: number; y0: number; w: number; h: number }> = ({ x0, y0, w, h }) =>
  <div style={{ position: "absolute", left: x0, top: y0, width: w, height: h, backgroundImage: `url(${staticFile("desk_big.jpg")})`, backgroundSize: "3600px 2700px", backgroundColor: T.color.desk }} />;
export const LampPools: React.FC<{ pools: { x: number; y: number; r: number; a?: number }[] }> = ({ pools }) => {
  const { s } = useSec(); const fl = 1 + noise2D("lamp", s * 2, 0) * 0.03;
  return <>{pools.map((p, i) => <div key={i} style={{ position: "absolute", left: p.x - p.r, top: p.y - p.r, width: p.r * 2, height: p.r * 2, borderRadius: "50%", background: `radial-gradient(circle, rgba(255,206,150,${(p.a ?? 0.22) * fl}) 0%, rgba(255,190,130,${(p.a ?? 0.22) * 0.45 * fl}) 40%, rgba(0,0,0,0) 70%)`, mixBlendMode: "soft-light", pointerEvents: "none" }} />)}</>;
};
export const Blinds: React.FC<{ x0: number; y0: number; w: number; h: number; angle?: number; op?: number; sweep?: { a: number; b: number; dist: number; rot: number } }> = ({ x0, y0, w, h, angle = -24, op = 0.2, sweep }) => {
  const { s } = useSec(); const sw = sweep ? interpolate(s, [sweep.a, sweep.b], [0, 1], { ...clamp, easing: EZ.io }) : 0;
  const drift = s * 6 + sw * (sweep?.dist ?? 0); angle = angle + sw * (sweep?.rot ?? 0);
  return <div style={{ position: "absolute", left: x0, top: y0, width: w, height: h, overflow: "hidden", pointerEvents: "none", mixBlendMode: "multiply", opacity: op }}>
    <div style={{ position: "absolute", left: -w * 0.5, top: -h * 0.5, width: w * 2, height: h * 2, transform: `rotate(${angle}deg) translateY(${drift}px)`,
      background: "repeating-linear-gradient(0deg, rgba(255,255,255,1) 0px, rgba(255,255,255,1) 80px, rgba(40,30,22,1) 112px, rgba(40,30,22,1) 128px, rgba(255,255,255,1) 160px)" }} />
  </div>;
};
/** screen-space: dust motes floating in the lamp beam + a faint light shaft */
export const DustBeam: React.FC<{ n?: number; op?: number }> = ({ n = 26, op = 1 }) => {
  const { s } = useSec();
  return <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "screen", opacity: op }}>
    <AbsoluteFill style={{ background: "linear-gradient(118deg, rgba(255,214,160,0.10) 0%, rgba(255,214,160,0.05) 22%, rgba(0,0,0,0) 46%)" }} />
    <svg width={1920} height={1080} style={{ position: "absolute" }}>
      {Array.from({ length: n }, (_, i) => {
        const bx = random(`mx${i}`) * 1500, by = random(`my${i}`) * 900, r = 1.5 + random(`mr${i}`) * 4.5;
        const x = bx + noise2D(`nx${i}`, s * 0.08, i) * 160 + s * 9, y = by + noise2D(`ny${i}`, i, s * 0.08) * 120 - s * 4;
        const tw = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(s * (0.8 + random(`mt${i}`)) + i));
        const inBeam = Math.max(0, 1 - Math.abs((x * 0.55 - y) / 700));
        return <circle key={i} cx={x} cy={y} r={r} fill={`rgba(255,232,200,${0.22 * tw * inBeam})`} style={{ filter: r > 4 ? "blur(2px)" : undefined }} />;
      })}
    </svg>
  </AbsoluteFill>;
};
/** tilt-shift depth of field: top & bottom bands blurred (backdrop), sells the low-angle lens */
export const DepthOfField: React.FC<{ amt?: number }> = ({ amt = 5 }) => amt < 0.3 ? null : <AbsoluteFill style={{ pointerEvents: "none" }}>
  <div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: 360, backdropFilter: `blur(${amt}px)`, WebkitMaskImage: "linear-gradient(180deg, #000 0%, rgba(0,0,0,0.6) 45%, rgba(0,0,0,0) 100%)", maskImage: "linear-gradient(180deg, #000 0%, rgba(0,0,0,0.6) 45%, rgba(0,0,0,0) 100%)" }} />
  <div style={{ position: "absolute", left: 0, top: 800, width: 1920, height: 280, backdropFilter: `blur(${amt * 0.8}px)`, WebkitMaskImage: "linear-gradient(0deg, #000 0%, rgba(0,0,0,0) 100%)", maskImage: "linear-gradient(0deg, #000 0%, rgba(0,0,0,0) 100%)" }} />
</AbsoluteFill>;
/** warm vignette + lamp key from upper-left (screen space) */
export const LightGrade: React.FC<{ v?: number }> = ({ v = 0.82 }) => <AbsoluteFill style={{ pointerEvents: "none" }}>
  <AbsoluteFill style={{ background: "radial-gradient(ellipse 60% 55% at 38% 36%, rgba(255,210,150,0.13) 0%, rgba(0,0,0,0) 70%)", mixBlendMode: "screen" }} />
  <AbsoluteFill style={{ background: `radial-gradient(ellipse 75% 70% at 48% 46%, rgba(0,0,0,0) 40%, rgba(8,5,3,${v}) 100%)` }} />
</AbsoluteFill>;
/** fade to/from black */
export const Fade: React.FC<{ a: number; b: number; from: number; to: number }> = ({ a, b, from, to }) => {
  const { s } = useSec(); const o = interpolate(s, [a, b], [from, to], clamp); return o > 0.001 ? <AbsoluteFill style={{ background: `rgba(0,0,0,${o})` }} /> : null;
};

// ------------------------------------------------------------------ paper card (premium print/document)
/** physical document: fibre paper, curl shading, edge burn, tape strips; drops with a lamp-consistent lift shadow */
export const PaperCard: React.FC<{ x: number; y: number; w: number; h: number; rot?: number; t0: number; from?: [number, number, number]; tape?: boolean; exit?: { t: number; dx: number; dy: number; rot: number; s: number }; children?: React.ReactNode; bg?: string }> =
  ({ x, y, w, h, rot = 0, t0, from = [0, -60, 6], tape = true, exit, children, bg }) => {
    const { f, s, fr, fps } = useSec(); if (f < fr(t0)) return null;
    const p = spring({ frame: f - fr(t0), fps, config: { damping: 15, stiffness: 140, mass: 0.9 } }); const lift = 1 - p;
    const ex = exit ? interpolate(s, [exit.t, exit.t + 0.7], [0, 1], { ...clamp, easing: EZ.io }) : 0;
    const tx = (1 - p) * from[0] + ex * (exit?.dx ?? 0), ty = (1 - p) * from[1] + ex * (exit?.dy ?? 0);
    const r = rot + (1 - p) * from[2] + ex * ((exit?.rot ?? 0) - rot), sc = (1 + 0.22 * lift) * (1 + ex * ((exit?.s ?? 1) - 1));
    return <div style={{ position: "absolute", left: x - w / 2, top: y - h / 2, width: w, height: h, transform: `translate(${tx}px,${ty}px) rotate(${r}deg) scale(${sc})`, opacity: Math.min(1, p * 3) }}>
      <div style={{ position: "absolute", inset: 0, boxShadow: `${14 + 40 * lift}px ${22 + 70 * lift}px ${26 + 70 * lift}px rgba(0,0,0,${0.62 - 0.22 * lift}), 2px 3px 6px rgba(0,0,0,0.5)` }} />
      <div style={{ position: "absolute", inset: 0, background: bg ?? T.color.paper, overflow: "hidden" }}>
        <Img src={staticFile("paper_fiber.jpg")} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", mixBlendMode: "multiply", opacity: 0.9 }} />
        <div style={{ position: "absolute", inset: 0, background: "linear-gradient(112deg, rgba(255,250,236,0.22) 0%, rgba(0,0,0,0) 38%, rgba(0,0,0,0) 70%, rgba(40,25,10,0.18) 100%)" }} />
        <div style={{ position: "absolute", inset: 0, boxShadow: "inset 0 0 60px rgba(90,60,25,0.38), inset 0 0 6px rgba(70,45,20,0.5)" }} />
        {children}
      </div>
      {tape ? <>
        <div style={{ position: "absolute", left: -34, top: -16, width: 130, height: 40, transform: "rotate(-38deg)", background: "rgba(226,214,178,0.62)", boxShadow: "0 1px 3px rgba(0,0,0,0.25)", borderLeft: "2px dashed rgba(255,255,255,0.25)", borderRight: "2px dashed rgba(255,255,255,0.25)" }} />
        <div style={{ position: "absolute", right: -34, top: -16, width: 130, height: 40, transform: "rotate(38deg)", background: "rgba(226,214,178,0.62)", boxShadow: "0 1px 3px rgba(0,0,0,0.25)" }} />
      </> : null}
    </div>;
  };

// ------------------------------------------------------------------ split-flap (desk flip calendar)
export type Flip = { t: number; ch: string };
/** random spin then land: returns a flip sequence */
export const flipSeq = (init: string, final: string, tLand: number, spins: number, step: number, set: string[], key: string): Flip[] => {
  const out: Flip[] = [{ t: -10, ch: init }];
  for (let i = 0; i < spins; i++) out.push({ t: tLand - (spins - i) * step, ch: set[Math.floor(random(`${key}${i}`) * set.length)] });
  out.push({ t: tLand, ch: final }); return out;
};
export const FlapCell: React.FC<{ seq: Flip[]; w: number; h: number; size: number; dur?: number; font?: string }> = ({ seq, w, h, size, dur = 0.13, font = T.font.serif }) => {
  const { s } = useSec(); let i = 0; for (let k = 0; k < seq.length; k++) if (seq[k].t <= s) i = k;
  const cur = seq[i].ch, prev = i > 0 ? seq[i - 1].ch : cur; const p = i > 0 ? Math.min(1, (s - seq[i].t) / dur) : 1;
  const half = (ch: string, top: boolean, extra?: React.CSSProperties, shade = 0) => <div style={{ position: "absolute", left: 0, top: top ? 0 : h / 2, width: w, height: h / 2, overflow: "hidden", borderRadius: top ? "8px 8px 0 0" : "0 0 8px 8px", background: top ? "linear-gradient(180deg,#2c2620,#1d1915)" : "linear-gradient(180deg,#191511,#231e19)", backfaceVisibility: "hidden", ...extra }}>
    <div style={{ position: "absolute", left: 0, top: top ? 0 : -h / 2, width: w, height: h, lineHeight: `${h}px`, textAlign: "center", fontFamily: font, fontWeight: 700, fontSize: size, color: "#efe4cc", letterSpacing: "0.02em" }}>{ch}</div>
    {shade > 0 ? <div style={{ position: "absolute", inset: 0, background: `rgba(0,0,0,${shade})` }} /> : null}
  </div>;
  return <div style={{ position: "relative", width: w, height: h, perspective: 600 }}>
    {half(cur, true)}
    {half(p < 1 ? prev : cur, false, undefined, p < 0.5 ? 0 : 0.35 * (1 - p))}
    {p < 0.5 ? half(prev, true, { transformOrigin: "50% 100%", transform: `rotateX(${-180 * p}deg)` }, p * 0.9) : null}
    {p >= 0.5 && p < 1 ? half(cur, false, { transformOrigin: "50% 0%", transform: `rotateX(${180 * (1 - p)}deg)` }, (1 - p) * 0.9) : null}
    <div style={{ position: "absolute", left: 0, top: h / 2 - 1.5, width: w, height: 3, background: "#0b0908" }} />
    <div style={{ position: "absolute", left: -3, top: h / 2 - 7, width: 6, height: 14, background: "#6d5a3c", borderRadius: 2 }} />
    <div style={{ position: "absolute", right: -3, top: h / 2 - 7, width: 6, height: 14, background: "#6d5a3c", borderRadius: 2 }} />
  </div>;
};
/** all flip times of a set of sequences (for SFX) */
export const flipTimes = (seqs: Flip[][]) => seqs.flatMap((q) => q.slice(1).map((x) => x.t)).filter((t) => t >= 0).sort((a, b) => a - b);

// ------------------------------------------------------------------ geometry helpers
export type P2 = [number, number];
/** fix ring winding for d3 (spherical polygons must be clockwise) */
export const fixWinding = <G extends GeoJSON.Geometry>(g: G): G => {
  const fixPoly = (rings: number[][][]) => geoArea({ type: "Polygon", coordinates: rings } as GeoJSON.Polygon) > 2 * Math.PI ? rings.map((r) => r.slice().reverse()) : rings;
  if (g.type === "Polygon") return { ...g, coordinates: fixPoly((g as GeoJSON.Polygon).coordinates) };
  if (g.type === "MultiPolygon") return { ...g, coordinates: (g as GeoJSON.MultiPolygon).coordinates.map(fixPoly) };
  return g;
};
/** densify a lon/lat polyline along great circles (points spaced by angle) */
export const geoDense = (pts: P2[], step = 0.01): P2[] => {
  const out: P2[] = [];
  for (let i = 0; i < pts.length - 1; i++) { const d = geoDistance(pts[i], pts[i + 1]); const n = Math.max(2, Math.ceil(d / step)); const ip = geoInterpolate(pts[i], pts[i + 1]); for (let k = 0; k < n; k++) out.push(ip(k / n) as P2); }
  out.push(pts[pts.length - 1]); return out;
};
/** point + heading at fraction u along a planar polyline (by length) */
export const along = (pts: P2[], u: number): { p: P2; ang: number; i: number } => {
  const L: number[] = [0]; for (let i = 1; i < pts.length; i++) L.push(L[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const tot = L[L.length - 1]; const d = Math.max(0, Math.min(1, u)) * tot; let i = 1; while (i < pts.length - 1 && L[i] < d) i++;
  const a = pts[i - 1], b = pts[i]; const k = (d - L[i - 1]) / Math.max(1e-6, L[i] - L[i - 1]);
  return { p: [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k], ang: Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, i };
};
export const subPath = (pts: P2[], u0: number, u1: number): P2[] => {
  if (u1 <= u0) return []; const a = along(pts, u0), b = along(pts, u1); return [a.p, ...pts.slice(a.i, b.i), b.p];
};
export const dOf = (pts: P2[]) => pts.length < 2 ? "" : "M" + pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("L");
/** quadratic bezier sampled to a polyline */
export const qPts = (a: P2, c: P2, b: P2, n = 40): P2[] => Array.from({ length: n + 1 }, (_, i) => { const u = i / n; return [(1 - u) ** 2 * a[0] + 2 * (1 - u) * u * c[0] + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * (1 - u) * u * c[1] + u * u * b[1]] as P2; });

// ------------------------------------------------------------------ globe
export type GlobeCtx = { proj: GeoProjection; path: ReturnType<typeof geoPath>; vis: (ll: P2) => boolean; P: (ll: P2) => P2; k: number; R: number };
const GRAT = geoGraticule().step([15, 15])(); const GRAT_FINE = geoGraticule().step([5, 5])();
/** vintage engraved globe in world space centred at (cx,cy). k = zoom (1 = whole globe of radius R).
 *  Draws: shadow on desk, ocean with engraving lines, graticule, coastal water-lines, land, borders, limb shading. */
export const Globe: React.FC<{ cx: number; cy: number; R: number; lon: number; lat: number; k: number; land: GeoPermissibleObjects; borders?: GeoPermissibleObjects[]; id: string; dim?: number; children?: (g: GlobeCtx) => React.ReactNode }> =
  ({ cx, cy, R, lon, lat, k, land, borders = [], id, dim = 0, children }) => {
    const ext = 1900;
    const proj = geoOrthographic().scale(R * k).translate([0, 0]).rotate([-lon, -lat, 0]).clipAngle(90).clipExtent([[-ext, -ext], [ext, ext]]).precision(0.6);
    const path = geoPath(proj);
    const sphere = path({ type: "Sphere" }) ?? ""; const landD = path(land) ?? "";
    const g: GlobeCtx = { proj, path, k, R, vis: (ll) => geoDistance(ll, [lon, lat]) < Math.PI / 2 - 0.02, P: (ll) => proj(ll) as P2 };
    const rr = R * k; const shade = interpolate(k, [1, 3.2], [1, 0], clamp); const fine = interpolate(k, [2, 4], [0, 1], clamp);
    return <svg width={10} height={10} style={{ position: "absolute", left: cx, top: cy, overflow: "visible" }}>
      <defs>
        <clipPath id={`sph${id}`}><path d={sphere} /></clipPath>
        <pattern id={`eng${id}`} width={9} height={9} patternUnits="userSpaceOnUse"><line x1={0} y1={4.5} x2={9} y2={4.5} stroke="rgba(60,45,28,0.16)" strokeWidth={1.2} /></pattern>
        <pattern id={`pap${id}`} width={1400} height={1400} patternUnits="userSpaceOnUse"><image href={staticFile("paper_fiber.jpg")} width={1400} height={1400} /></pattern>
        <radialGradient id={`limb${id}`} cx="38%" cy="34%" r="70%"><stop offset="0%" stopColor="rgba(255,244,215,0.34)" /><stop offset="38%" stopColor="rgba(255,244,215,0)" /><stop offset="78%" stopColor="rgba(25,14,6,0.32)" /><stop offset="100%" stopColor="rgba(15,8,3,0.78)" /></radialGradient>
        <radialGradient id={`gsh${id}`}><stop offset="0%" stopColor="rgba(0,0,0,0.7)" /><stop offset="60%" stopColor="rgba(0,0,0,0.35)" /><stop offset="100%" stopColor="rgba(0,0,0,0)" /></radialGradient>
      </defs>
      {shade > 0 ? <ellipse cx={rr * 0.22} cy={rr * 0.98} rx={rr * 1.05} ry={rr * 0.3} fill={`url(#gsh${id})`} opacity={shade} /> : null}
      <path d={sphere} fill={PAPER.ocean} />
      <g clipPath={`url(#sph${id})`}>
        <rect x={-ext} y={-ext} width={ext * 2} height={ext * 2} fill={`url(#pap${id})`} opacity={0.55} style={{ mixBlendMode: "multiply" }} />
        <rect x={-ext} y={-ext} width={ext * 2} height={ext * 2} fill={`url(#eng${id})`} />
      </g>
      <path d={path(GRAT) ?? ""} fill="none" stroke="rgba(50,38,24,0.28)" strokeWidth={1.3} />
      {fine > 0 ? <path d={path(GRAT_FINE) ?? ""} fill="none" stroke="rgba(50,38,24,0.16)" strokeWidth={1} opacity={fine} /> : null}
      {[11, 5].map((o) => <g key={o}><path d={landD} fill="none" stroke="rgba(52,38,22,0.26)" strokeWidth={o * 2 + 1.4} strokeLinejoin="round" /><path d={landD} fill="none" stroke={PAPER.ocean} strokeWidth={o * 2 - 1.4} strokeLinejoin="round" /></g>)}
      <path d={landD} fill={PAPER.land} />
      <path d={landD} fill={`url(#pap${id})`} opacity={0.6} style={{ mixBlendMode: "multiply" }} />
      {borders.map((b, i) => <path key={i} d={path(b) ?? ""} fill="none" stroke="rgba(52,38,22,0.55)" strokeWidth={1.4} strokeDasharray="5 3" />)}
      <path d={landD} fill="none" stroke="rgba(40,28,16,0.85)" strokeWidth={1.8} strokeLinejoin="round" />
      {dim > 0 ? <path d={sphere} fill={`rgba(20,14,8,${dim})`} /> : null}
      {children ? children(g) : null}
      {shade > 0 ? <><path d={sphere} fill={`url(#limb${id})`} opacity={shade} /><path d={sphere} fill="none" stroke="rgba(30,20,10,0.9)" strokeWidth={3} opacity={shade} />
        <g opacity={shade}><defs><linearGradient id={`brass${id}`} x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="#e8c983" /><stop offset="45%" stopColor="#a47b3a" /><stop offset="100%" stopColor="#4a3215" /></linearGradient></defs>
          <path d={`M${-rr * 1.07},0 A${rr * 1.07},${rr * 1.07} 0 1,1 ${rr * 1.07},0`} fill="none" stroke="rgba(0,0,0,0.45)" strokeWidth={22} transform="translate(10,14)" />
          <path d={`M${-rr * 1.07},0 A${rr * 1.07},${rr * 1.07} 0 1,1 ${rr * 1.07},0`} fill="none" stroke={`url(#brass${id})`} strokeWidth={20} />
          {Array.from({ length: 37 }, (_, i) => { const a = Math.PI + (i / 36) * Math.PI; return <line key={i} x1={Math.cos(a) * rr * 1.045} y1={Math.sin(a) * rr * 1.045} x2={Math.cos(a) * rr * (i % 3 === 0 ? 1.09 : 1.075)} y2={Math.sin(a) * rr * (i % 3 === 0 ? 1.09 : 1.075)} stroke="#3a2610" strokeWidth={2} />; })}
          <circle cx={-rr * 1.07} cy={0} r={14} fill="#c9a35a" stroke="#3a2610" strokeWidth={3} /><circle cx={rr * 1.07} cy={0} r={14} fill="#c9a35a" stroke="#3a2610" strokeWidth={3} /></g></> : null}
    </svg>;
  };

// ------------------------------------------------------------------ animated country highlight (globe or flat map)
/** border trace (pen) -> glow pulse -> ink-bleed fill from a seed point -> drifting engraved hatch. */
export const InkHighlight: React.FC<{ d: string; t: number; rgb: string; seed: P2; reach: number; id: string; out?: number; hatch?: boolean; width?: number; fill?: number }> =
  ({ d, t, rgb, seed, reach, id, out, hatch = true, width = 4, fill = 0.42 }) => {
    const { s } = useSec(); if (s < t || !d) return null;
    const trace = interpolate(s, [t, t + 0.6], [0, 1], { ...clamp, easing: EZ.io });
    const bleed = interpolate(s, [t + 0.15, t + 1.05], [0, 1], { ...clamp, easing: EZ.out });
    const glow = interpolate(s, [t + 0.3, t + 0.6, t + 1.6], [0, 1, 0.45], clamp) * (1 + 0.12 * Math.sin(s * 5));
    const fade = out !== undefined ? interpolate(s, [out, out + 0.6], [1, 0], clamp) : 1; if (fade <= 0) return null;
    const growing = bleed < 1;
    return <g opacity={fade}>
      <defs>
        <clipPath id={`hc${id}`}><path d={d} /></clipPath>
        {growing ? <filter id={`hb${id}`} x="-30%" y="-30%" width="160%" height="160%"><feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves={2} seed={7} /><feDisplacementMap in="SourceGraphic" scale={reach * 0.35} xChannelSelector="R" yChannelSelector="G" /></filter> : null}
        <filter id={`hg${id}`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation={9} /></filter>
        {hatch ? <pattern id={`hh${id}`} width={12} height={12} patternUnits="userSpaceOnUse" patternTransform={`rotate(38) translate(${(s * 10) % 12},0)`}><line x1={0} y1={0} x2={0} y2={12} stroke={`rgba(${rgb},0.55)`} strokeWidth={2.4} /></pattern> : null}
      </defs>
      <g clipPath={`url(#hc${id})`}>
        <circle cx={seed[0]} cy={seed[1]} r={reach * (growing ? bleed * 1.15 : 3)} fill={`rgba(${rgb},${fill})`} filter={growing ? `url(#hb${id})` : undefined} />
        {hatch ? <circle cx={seed[0]} cy={seed[1]} r={reach * (growing ? bleed * 1.05 : 3)} fill={`url(#hh${id})`} opacity={0.7} /> : null}
      </g>
      <path d={d} fill="none" stroke={`rgba(${rgb},${0.9 * glow})`} strokeWidth={width * 5} filter={`url(#hg${id})`} />
      <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - trace} fill="none" stroke={`rgb(${rgb})`} strokeWidth={width} strokeLinejoin="round" strokeLinecap="round" />
    </g>;
  };

// ------------------------------------------------------------------ SVG typewriter tape + leader label
const CW = 0.66; // Courier Prime advance incl. tracking (em)
export const SvgTape: React.FC<{ x: number; y: number; text: string; t: number; cps?: number; size?: number; red?: boolean; anchor?: "start" | "end" | "middle"; out?: number }> = ({ x, y, text, t, cps = 26, size = 26, red = false, anchor = "start", out }) => {
  const { s } = useSec(); if (s < t) return null; const fade = out !== undefined ? interpolate(s, [out, out + 0.35], [1, 0], clamp) : 1; if (fade <= 0) return null;
  const n = Math.min(text.length, Math.floor((s - t) * cps) + 1); const done = n >= text.length; const cur = !done || Math.floor(s * 4) % 2 === 0 ? "_" : " ";
  const w = (text.length + 1) * size * CW + size * 0.9, h = size * 1.45; const x0 = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
  const open = interpolate(s, [t - 0.02, t + 0.12], [0, 1], { ...clamp, easing: EZ.out });
  return <g opacity={fade}>
    <rect x={x0 + 3} y={y - h / 2 + 4} width={w * open} height={h} fill="rgba(0,0,0,0.35)" />
    <rect x={x0} y={y - h / 2} width={w * open} height={h} fill={red ? T.color.red : T.color.tape} />
    <text x={x0 + size * 0.45} y={y + size * 0.34} fontFamily={T.font.mono} fontWeight={700} fontSize={size} letterSpacing="0.08em" fill={red ? "#f6eee0" : T.color.tapeText} style={{ whiteSpace: "pre" }}>{text.slice(0, n) + cur}</text>
  </g>;
};
export const Leader: React.FC<{ a: P2; b: P2; t: number; text: string; size?: number; red?: boolean; anchor?: "start" | "end"; out?: number; cps?: number }> = ({ a, b, t, text, size = 24, red, anchor = "start", out, cps = 28 }) => {
  const { s } = useSec(); if (s < t) return null; const fade = out !== undefined ? interpolate(s, [out, out + 0.35], [1, 0], clamp) : 1; if (fade <= 0) return null;
  const p = interpolate(s, [t, t + 0.3], [0, 1], { ...clamp, easing: EZ.io }); const elbow: P2 = [b[0], a[1] + (b[1] - a[1])];
  const ring = interpolate(s, [t, t + 0.25], [0, 1], { ...clamp, easing: EZ.over });
  return <g opacity={fade}>
    <circle cx={a[0]} cy={a[1]} r={9 * ring} fill="none" stroke={INK} strokeWidth={2.5} /><circle cx={a[0]} cy={a[1]} r={3.5 * ring} fill={INK} />
    <path d={`M${a[0]},${a[1]} L${elbow[0]},${elbow[1]}`} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - p} stroke={INK} strokeWidth={2.2} fill="none" />
    <SvgTape x={b[0] + (anchor === "start" ? 6 : -6)} y={b[1]} text={text} t={t + 0.25} size={size} red={red} anchor={anchor} cps={cps} />
  </g>;
};
/** engraved map label that letter-spaces open */
export const Engrave: React.FC<{ x: number; y: number; text: string; t: number; size?: number; italic?: boolean; op?: number; out?: number }> = ({ x, y, text, t, size = 30, italic = false, op = 0.62, out }) => {
  const { s } = useSec(); const p = interpolate(s, [t, t + 0.9], [0, 1], { ...clamp, easing: EZ.out }); if (p <= 0) return null;
  const fade = out !== undefined ? interpolate(s, [out, out + 0.4], [1, 0], clamp) : 1;
  return <text x={x} y={y} textAnchor="middle" fontFamily={T.font.serif} fontStyle={italic ? "italic" : undefined} fontSize={size} letterSpacing={`${0.15 + 0.35 * p}em`} fill={`rgba(40,28,16,${op * p * fade})`}>{text}</text>;
};

// ------------------------------------------------------------------ premium icons
/** destroyer silhouette (side view), bobbing + rolling, foam at bow/stern */
export const ShipPro: React.FC<{ x: number; y: number; t: number; size?: number; flip?: boolean; seed?: number; dark?: boolean; list?: number }> = ({ x, y, t, size = 100, flip = false, seed = 0, dark, list = 0 }) => {
  const { s, f, fr, fps } = useSec(); if (f < fr(t)) return null;
  const pop = spring({ frame: f - fr(t), fps, config: { damping: 10, stiffness: 200, mass: 0.6 } });
  const bob = Math.sin(s * 2.2 + seed) * 2.2, roll = Math.sin(s * 1.7 + seed * 2) * 2; const k = (size / 120) * pop; const c = dark ? "#1a1410" : INK;
  return <g transform={`translate(${x},${y + bob + list * 0.6}) rotate(${roll + list}) scale(${(flip ? -1 : 1) * k},${k})`}>
    <ellipse cx={4} cy={16} rx={70} ry={7} fill="rgba(20,12,6,0.3)" />
    <path d="M-64,0 L66,0 Q70,-2 74,-6 L58,14 L-56,14 Q-62,8 -64,0 Z" fill={c} />
    <path d="M-40,0 L-40,-12 L-12,-12 L-12,-22 L14,-22 L14,-12 L34,-12 L34,0 Z" fill="#5b4a36" stroke={c} strokeWidth={2.5} strokeLinejoin="round" />
    <rect x={-4} y={-38} width={4} height={16} fill={c} /><path d="M-10,-34 L8,-34" stroke={c} strokeWidth={2.5} />
    <path d="M18,-12 L22,-24 L30,-24 L30,-12 Z" fill={c} /><path d="M44,-3 L60,-8" stroke={c} strokeWidth={4} strokeLinecap="round" /><rect x={38} y={-6} width={10} height={6} rx={2} fill={c} />
    <path d={`M-62,6 q-10,${3 + Math.sin(s * 6) * 2} -22,2`} stroke="rgba(245,236,214,0.75)" strokeWidth={3} fill="none" strokeLinecap="round" />
    <path d={`M72,-2 q8,${4 + Math.sin(s * 7 + 1) * 2} 14,10`} stroke="rgba(245,236,214,0.75)" strokeWidth={3} fill="none" strokeLinecap="round" />
  </g>;
};
/** swept-wing jet (top view) rotated by heading, altitude shadow, contrail polyline (pass the trail) */
export const JetPro: React.FC<{ p: P2; ang: number; trail: P2[]; size?: number; alt?: number; op?: number }> = ({ p, ang, trail, size = 80, alt = 38, op = 1 }) => {
  const k = size / 100;
  const body = <g><path d="M52,0 L20,-6 L-4,-46 L-14,-46 L0,-8 L-30,-8 L-42,-24 L-50,-24 L-44,-4 L-48,0 L-44,4 L-50,24 L-42,24 L-30,8 L0,8 L-14,46 L-4,46 L20,6 Z" /></g>;
  return <g opacity={op}>
    {trail.length > 1 ? trail.slice(1).map((q, i) => { const a = trail[i]; const u = i / trail.length; return <line key={i} x1={a[0]} y1={a[1]} x2={q[0]} y2={q[1]} stroke={`rgba(248,242,226,${0.65 * u})`} strokeWidth={2 + 4 * (1 - u)} strokeLinecap="round" />; }) : null}
    <g transform={`translate(${p[0] + alt * 0.55},${p[1] + alt}) rotate(${ang}) scale(${k})`} fill="rgba(15,10,5,0.28)" style={{ filter: "blur(3px)" }}>{body}</g>
    <g transform={`translate(${p[0]},${p[1]}) rotate(${ang}) scale(${k})`} fill={INK} stroke="rgba(235,224,200,0.5)" strokeWidth={1.5}>{body}<circle cx={-48} cy={0} r={5} fill="#f0a24a" stroke="none" /></g>
  </g>;
};
/** sea-skimming missile (top view) with growing, drifting smoke trail */
export const MissilePro: React.FC<{ pts: P2[]; t: number; t2: number; size?: number }> = ({ pts, t, t2, size = 46 }) => {
  const { s } = useSec(); if (s < t) return null; const u = interpolate(s, [t, t2], [0, 1], { ...clamp, easing: EZ.in });
  const N = 26; const smoke = Array.from({ length: N }, (_, i) => { const uu = u - i * 0.018; if (uu < 0) return null; const q = along(pts, uu).p; const age = i / N; const r = 5 + age * 26; const dx = noise2D(`ms${i}`, s * 0.6, 0) * 10 * age;
    return <circle key={i} cx={q[0] + dx} cy={q[1] - age * 8} r={r} fill={`rgba(210,200,182,${0.5 * (1 - age)})`} />; });
  const head = along(pts, u); const k = size / 100;
  return <g>{smoke}{s <= t2 ? <g transform={`translate(${head.p[0]},${head.p[1]}) rotate(${head.ang}) scale(${k})`}>
    <ellipse cx={10} cy={10} rx={50} ry={6} fill="rgba(0,0,0,0.25)" />
    <path d="M50,0 L36,-7 L-40,-7 L-40,7 L36,7 Z" fill="#e8ddc4" stroke={INK} strokeWidth={4} /><path d="M-30,-7 L-44,-20 L-40,-7 Z M-30,7 L-44,20 L-40,7 Z" fill={T.color.red} stroke={INK} strokeWidth={3} />
    <path d={`M-42,-6 L${-72 - Math.sin(s * 40) * 8},0 L-42,6 Z`} fill="#f5b04f" /></g> : null}</g>;
};
/** layered explosion: flash, shock ring, fireball blobs, debris streaks, then a persistent drifting smoke plume */
export const Explosion: React.FC<{ x: number; y: number; t: number; size?: number; plumeUntil?: number }> = ({ x, y, t, size = 1, plumeUntil = 999 }) => {
  const { s } = useSec(); if (s < t) return null; const e = s - t; const k = size;
  const flash = interpolate(e, [0, 0.05, 0.35], [0, 1, 0], clamp); const ring = interpolate(e, [0, 0.6], [0, 1], { ...clamp, easing: EZ.out });
  const plume = Array.from({ length: 34 }, (_, i) => { const born = i * 0.09; const age = e - born; if (age < 0 || age > 3 || s > plumeUntil + 1) return null; const lu = age / 3;
    const px = x + (age * 70 + noise2D(`pl${i}`, age, 0) * 25) * k, py = y - (age * 55 + 10) * k, r = (14 + age * 38) * k; const o = 0.55 * (1 - lu) * Math.min(1, age * 6) * interpolate(s, [plumeUntil, plumeUntil + 1], [1, 0], clamp);
    return <circle key={i} cx={px} cy={py} r={r} fill="url(#exSmoke)" opacity={o * 1.3} />; });
  const blobs = Array.from({ length: 11 }, (_, i) => { const a = random(`eb${i}`) * Math.PI * 2, d = (14 + random(`ed${i}`) * 70) * k * Math.min(1, e * 4); const r = (34 + random(`er${i}`) * 46) * k * interpolate(e, [0, 0.12, 1.3], [0.15, 1, 0.55], clamp);
    const o = interpolate(e, [0, 0.04, 0.9, 1.5], [0, 1, 0.8, 0], clamp); const hot = interpolate(e, [0, 0.5, 1.1], [1, 0.4, 0], clamp);
    return <g key={i}><circle cx={x + Math.cos(a) * d} cy={y + Math.sin(a) * d - e * 40 * k} r={r * 1.25} fill="url(#exSmoke)" opacity={o * (1 - hot * 0.5)} />
      <circle cx={x + Math.cos(a) * d} cy={y + Math.sin(a) * d - e * 40 * k} r={r} fill="url(#exHot)" opacity={o * hot} /></g>; });
  const debris = Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2 + random(`da${i}`) * 0.4; const d0 = 30 * k + e * (500 + random(`dv${i}`) * 400) * k; const L = 26 * k * (1 - Math.min(1, e / 0.7));
    if (e > 0.7) return null; return <line key={i} x1={x + Math.cos(a) * d0} y1={y + Math.sin(a) * d0} x2={x + Math.cos(a) * (d0 + L)} y2={y + Math.sin(a) * (d0 + L)} stroke={`rgba(40,28,18,${1 - e / 0.7})`} strokeWidth={4 * k} strokeLinecap="round" />; });
  return <g>
    <defs><radialGradient id="exHot"><stop offset="0%" stopColor="#fff7d6" /><stop offset="30%" stopColor="#ffc35a" /><stop offset="65%" stopColor="#d9541f" /><stop offset="100%" stopColor="rgba(120,30,10,0)" /></radialGradient>
      <radialGradient id="exSmoke"><stop offset="0%" stopColor="rgba(30,22,16,0.95)" /><stop offset="60%" stopColor="rgba(40,30,22,0.6)" /><stop offset="100%" stopColor="rgba(40,30,22,0)" /></radialGradient></defs>
    {plume}
    <circle cx={x} cy={y} r={300 * k * ring} fill="none" stroke={`rgba(250,236,205,${0.8 * (1 - ring)})`} strokeWidth={10 * k * (1 - ring) + 1} />
    {blobs}{debris}
    {flash > 0 ? <circle cx={x} cy={y} r={170 * k} fill={`rgba(255,242,200,${flash})`} style={{ filter: "blur(18px)" }} /> : null}
  </g>;
};
/** flickering fire on a target after a hit */
export const FirePro: React.FC<{ x: number; y: number; t: number; size?: number }> = ({ x, y, t, size = 1 }) => {
  const { s } = useSec(); if (s < t) return null; const pop = interpolate(s, [t, t + 0.25], [0, 1], { ...clamp, easing: EZ.over });
  return <g transform={`translate(${x},${y}) scale(${size * pop})`}>{[0, 1, 2].map((i) => { const fl = 1 + noise2D(`ff${i}`, s * 6, i) * 0.25; return <path key={i} transform={`translate(${(i - 1) * 16},0) scale(${(i === 1 ? 1 : 0.7) * fl})`} d="M0,0 C-26,0 -24,-30 -6,-48 C-8,-30 2,-28 4,-42 C22,-24 26,-2 0,0 Z" fill={i === 1 ? T.color.red : "#d9772f"} stroke={INK} strokeWidth={2.5} />; })}<path d="M0,-2 C-10,-2 -10,-14 -2,-22 C2,-14 10,-10 0,-2 Z" fill="#f6c766" /></g>;
};
/** dashed great-circle / planar route that reveals over u, with travelling head */
export const RoutePro: React.FC<{ pts: P2[]; u: number; color?: string; width?: number; dash?: string; op?: number }> = ({ pts, u, color = T.color.red, width = 5, dash = "14 9", op = 1 }) => {
  if (u <= 0) return null; const part = subPath(pts, 0, u); const head = along(pts, u).p;
  return <g opacity={op}><path d={dOf(part)} fill="none" stroke="rgba(0,0,0,0.25)" strokeWidth={width + 3} strokeDasharray={dash} transform="translate(2,3)" />
    <path d={dOf(part)} fill="none" stroke={color} strokeWidth={width} strokeDasharray={dash} strokeLinecap="round" />
    <circle cx={head[0]} cy={head[1]} r={width * 1.6} fill={color} stroke={INK} strokeWidth={2} /></g>;
};
/** springy pulse marker */
export const PulsePro: React.FC<{ x: number; y: number; t: number; r?: number; color?: string }> = ({ x, y, t, r = 10, color = T.color.red }) => {
  const { s } = useSec(); if (s < t) return null; const pop = interpolate(s, [t, t + 0.3], [0, 1], { ...clamp, easing: EZ.over });
  const rings = [0, 0.6].map((o, i) => { const ph = ((s - t + o) % 1.2) / 1.2; return <circle key={i} r={r * (1 + ph * 3.2)} fill="none" stroke={color} strokeWidth={3} opacity={(1 - ph) * pop} />; });
  return <g transform={`translate(${x},${y})`}>{rings}<circle r={r * pop} fill={color} stroke={INK} strokeWidth={2.5} /><circle r={r * 0.35 * pop} fill="#f3e9d2" /></g>;
};
/** pen-drawn curved arrow with hand-made head (planar) */
export const PenArrow: React.FC<{ pts: P2[]; t: number; dur: number; width?: number; color?: string }> = ({ pts, t, dur, width = 9, color = T.color.red }) => {
  const { s } = useSec(); const p = interpolate(s, [t, t + dur], [0, 1], { ...clamp, easing: EZ.io }); if (p <= 0) return null;
  const part = subPath(pts, 0, p); const h = along(pts, p); const hs = width * 2.4;
  return <g><path d={dOf(part)} fill="none" stroke="rgba(0,0,0,0.3)" strokeWidth={width} strokeLinecap="round" transform="translate(3,4)" />
    <path d={dOf(part)} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
    <path d={`M${-hs},${-hs * 0.8} L0,0 L${-hs},${hs * 0.8}`} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" transform={`translate(${h.p[0]},${h.p[1]}) rotate(${h.ang})`} /></g>;
};
