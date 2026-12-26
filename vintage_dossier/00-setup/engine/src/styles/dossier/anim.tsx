// Vintage Dossier ANIM layer: things that MOVE and LIVE - waving flags, wakes, steam & cigarette smoke,
// cloud shadows, shimmering sea, foreground parallax, letterbox, time-lapse light, side-view sea environment parts.
import React from "react";
import { AbsoluteFill, interpolate, random } from "remotion";
import { noise2D } from "@remotion/noise";
import { T } from "./tokens";
import { clamp, useSec } from "./kit";
import { EZ, INK, P2, subPath, dOf, CK, camAt } from "./pro";

// ------------------------------------------------------------------ flags (waving, raise / lower on a pole)
const FlagArt: React.FC<{ kind: "ar" | "uk"; w: number; h: number }> = ({ kind, w, h }) => kind === "ar" ? <g>
  <rect width={w} height={h} fill="#7fb0d8" /><rect y={h / 3} width={w} height={h / 3} fill="#f4efe2" /><circle cx={w / 2} cy={h / 2} r={h * 0.11} fill="#e0a92a" stroke="#9a6d12" strokeWidth={1} /></g> : <g>
  <rect width={w} height={h} fill="#1f3a78" />
  <path d={`M0,0 L${w},${h} M${w},0 L0,${h}`} stroke="#f4efe2" strokeWidth={h * 0.2} />
  <path d={`M0,0 L${w},${h} M${w},0 L0,${h}`} stroke="#b8262b" strokeWidth={h * 0.067} />
  <path d={`M${w / 2},0 L${w / 2},${h} M0,${h / 2} L${w},${h / 2}`} stroke="#f4efe2" strokeWidth={h / 3} />
  <path d={`M${w / 2},0 L${w / 2},${h} M0,${h / 2} L${w},${h / 2}`} stroke="#b8262b" strokeWidth={h / 5} /></g>;
/** flag on a pole at (x,y = pole foot). up(s) in 0..1 = height on the pole; waves in slices. */
export const Flag: React.FC<{ x: number; y: number; kind: "ar" | "uk"; size?: number; raise?: [number, number]; lower?: [number, number]; id: string; appear?: number }> = ({ x, y, kind, size = 70, raise, lower, id, appear = -1 }) => {
  const { s } = useSec(); if (s < appear) return null;
  const pop = interpolate(s, [appear, appear + 0.3], [0, 1], { ...clamp, easing: EZ.over });
  let up = 1; if (raise) up = interpolate(s, raise, [0, 1], { ...clamp, easing: EZ.io }); if (lower) up = Math.min(up, interpolate(s, lower, [1, 0], { ...clamp, easing: EZ.io }));
  if (lower && s > lower[1] + 0.05) return null;
  const w = size, h = kind === "ar" ? size * 0.62 : size * 0.5, H = size * 1.7; const fy = -H + (1 - up) * (H - h - 6); const N = 10;
  return <g transform={`translate(${x},${y}) scale(${pop})`}>
    <defs>{Array.from({ length: N }, (_, i) => <clipPath key={i} id={`fl${id}${i}`}><rect x={(i * w) / N - 0.5} y={-2} width={w / N + 1} height={h + 4} /></clipPath>)}</defs>
    <line x1={4} y1={6} x2={4 + H * 0.35} y2={8} stroke="rgba(0,0,0,0.3)" strokeWidth={4} />
    <line x1={0} y1={0} x2={0} y2={-H} stroke={INK} strokeWidth={3.5} strokeLinecap="round" /><circle cx={0} cy={-H - 3} r={4.5} fill="#c9a35a" stroke={INK} strokeWidth={1.5} />
    <g transform={`translate(2,${fy})`}>{Array.from({ length: N }, (_, i) => { const u = i / N; const dy = Math.sin(s * 7 - i * 0.75) * h * 0.09 * u; const sh = 0.5 + 0.5 * Math.sin(s * 7 - i * 0.75 + 1.2);
      return <g key={i} clipPath={`url(#fl${id}${i})`} transform={`translate(0,${dy})`}><FlagArt kind={kind} w={w} h={h} /><rect x={(i * w) / N} width={w / N + 1} height={h} fill={`rgba(0,0,0,${0.16 * sh * u})`} /></g>; })}
      <rect width={w} height={h} fill="none" stroke="rgba(30,20,10,0.5)" strokeWidth={1} /></g>
  </g>;
};

// ------------------------------------------------------------------ wakes (behind a moving icon on a path)
export const WakeTrail: React.FC<{ pts: P2[]; u: number; len?: number; width?: number }> = ({ pts, u, len = 0.04, width = 10 }) => {
  const seg = subPath(pts, Math.max(0, u - len), u); if (seg.length < 2) return null; const n = seg.length;
  return <g>{seg.slice(1).map((q, i) => { const a = seg[i]; const k = (i + 1) / n; return <line key={i} x1={a[0]} y1={a[1]} x2={q[0]} y2={q[1]} stroke={`rgba(250,244,228,${0.75 * k})`} strokeWidth={width * (0.3 + 0.7 * k)} strokeLinecap="round" />; })}</g>;
};

// ------------------------------------------------------------------ steam / cigarette smoke (world space, rising wisps)
export const Wisps: React.FC<{ x: number; y: number; n?: number; height?: number; color?: string; width?: number; drift?: number; seed?: string }> = ({ x, y, n = 3, height = 260, color = "235,228,214", width = 10, drift = 60, seed = "w" }) => {
  const { s } = useSec();
  return <g>{Array.from({ length: n }, (_, j) => { const pts: P2[] = []; const ph = (s * 0.35 + j / n) % 1;
    for (let i = 0; i <= 14; i++) { const v = i / 14; const yy = y - v * height - ph * 40; const xx = x + (j - (n - 1) / 2) * 14 + noise2D(`${seed}${j}`, v * 2 - s * 0.5, j) * drift * v + v * drift * 0.4; pts.push([xx, yy]); }
    return <g key={j}><path d={dOf(pts)} fill="none" stroke={`rgba(${color},0.10)`} strokeWidth={width * 2.4} strokeLinecap="round" />
      <path d={dOf(pts)} fill="none" stroke={`rgba(${color},0.22)`} strokeWidth={width} strokeLinecap="round" strokeDasharray={`${height * 0.5} ${height * 0.2}`} strokeDashoffset={-s * 60} /></g>; })}</g>;
};

// ------------------------------------------------------------------ living map: cloud shadows + sea shimmer
export const CloudShadows: React.FC<{ w: number; h: number; n?: number; speed?: number; seed?: string }> = ({ w, h, n = 5, speed = 40, seed = "cs" }) => {
  const { s } = useSec();
  return <g style={{ mixBlendMode: "multiply" }}>
    <defs><radialGradient id={`cg${seed}`}><stop offset="0%" stopColor="rgba(40,30,20,0.28)" /><stop offset="55%" stopColor="rgba(40,30,20,0.14)" /><stop offset="100%" stopColor="rgba(40,30,20,0)" /></radialGradient></defs>
    {Array.from({ length: n }, (_, i) => { const r = 220 + random(`${seed}r${i}`) * 260; const x = ((random(`${seed}x${i}`) * (w + 2 * r) + s * speed) % (w + 2 * r)) - r; const y = random(`${seed}y${i}`) * h;
      return <ellipse key={i} cx={x} cy={y} rx={r * 1.5} ry={r * 0.8} fill={`url(#cg${seed})`} />; })}
  </g>;
};
export const SeaShimmer: React.FC<{ pts: P2[]; size?: number }> = ({ pts, size = 22 }) => {
  const { s } = useSec();
  return <g>{pts.map((p, i) => { const o = 0.15 + 0.35 * (0.5 + 0.5 * Math.sin(s * 2.2 + i * 1.7)); const dx = Math.sin(s * 0.8 + i) * 6;
    return <path key={i} d={`M${p[0] - size + dx},${p[1]} q${size / 2},${-size / 3} ${size},0 t${size},0`} fill="none" stroke={`rgba(52,38,22,${o})`} strokeWidth={2} strokeLinecap="round" />; })}</g>;
};

// ------------------------------------------------------------------ foreground parallax (screen space, out of focus)
export type FG = { x: number; y: number; r: number; f: number; kind: "disc" | "ring" | "bar"; rot?: number; op?: number };
/** objects "nearer the lens": projected with an exaggerated parallax factor f and drawn soft (radial gradients, no blur cost) */
export const ForeLayer: React.FC<{ cam: CK[]; items: FG[] }> = ({ cam, items }) => {
  const { s } = useSec(); const c = camAt(cam, s); const ct = Math.cos(c.tilt * Math.PI / 180);
  return <AbsoluteFill style={{ pointerEvents: "none" }}>{items.map((o, i) => {
    const k = c.z * o.f; const sx = 960 + (o.x - c.x) * k, sy = 540 + (o.y - c.y) * k * ct; const R = o.r * k;
    if (sx + R < -200 || sx - R > 2120 || sy + R < -200 || sy - R > 1280) return null;
    const bg = o.kind === "disc" ? "radial-gradient(circle, rgba(12,9,6,0.92) 0%, rgba(14,10,7,0.85) 45%, rgba(14,10,7,0) 70%)"
      : o.kind === "ring" ? "radial-gradient(circle, rgba(0,0,0,0) 38%, rgba(70,52,34,0.55) 46%, rgba(20,14,9,0.75) 54%, rgba(0,0,0,0) 66%)"
      : "linear-gradient(90deg, rgba(0,0,0,0), rgba(70,22,16,0.85) 30%, rgba(40,12,10,0.9) 70%, rgba(0,0,0,0))";
    const W = o.kind === "bar" ? R * 3 : R * 2, H = o.kind === "bar" ? R * 0.35 : R * 2;
    return <div key={i} style={{ position: "absolute", left: sx - W / 2, top: sy - H / 2, width: W, height: H, borderRadius: o.kind === "bar" ? H : "50%", background: bg, opacity: o.op ?? 1, transform: `rotate(${o.rot ?? 0}deg)`, filter: "blur(6px)" }} />;
  })}</AbsoluteFill>;
};

// ------------------------------------------------------------------ editing devices
export const Letterbox: React.FC<{ a: number; b: number; h?: number }> = ({ a, b, h = 120 }) => {
  const { s } = useSec(); const p = interpolate(s, [a, a + 0.25, b - 0.3, b], [0, 1, 1, 0], { ...clamp, easing: EZ.io }); if (p <= 0) return null;
  return <AbsoluteFill style={{ pointerEvents: "none" }}><div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: h * p, background: "#050403" }} /><div style={{ position: "absolute", left: 0, bottom: 0, width: 1920, height: h * p, background: "#050403" }} /></AbsoluteFill>;
};
/** time-lapse light: days passing = brightness cycles */
export const DayNight: React.FC<{ a: number; b: number; cycles?: number; depth?: number }> = ({ a, b, cycles = 3, depth = 0.42 }) => {
  const { s } = useSec(); if (s < a || s > b) return null; const u = (s - a) / (b - a); const env = Math.sin(Math.PI * u);
  const d = depth * env * (0.5 - 0.5 * Math.cos(2 * Math.PI * cycles * u)); return <AbsoluteFill style={{ background: `rgba(6,8,18,${d})`, pointerEvents: "none" }} />;
};
/** grade shift for a section (quiet / memorial): desaturate + dim, ramped */
export const SectionGrade: React.FC<{ a: number; b: number; sat?: number; bright?: number }> = ({ a, b, sat = 0.55, bright = 0.9 }) => {
  const { s } = useSec(); const p = interpolate(s, [a, a + 0.5, b - 0.5, b], [0, 1, 1, 0], clamp); if (p <= 0.01) return null;
  return <AbsoluteFill style={{ backdropFilter: `saturate(${1 - (1 - sat) * p}) brightness(${1 - (1 - bright) * p})`, pointerEvents: "none" }} />;
};
/** rack focus: returns an isotropic blur amount for the world */
export const rackFocus = (s: number, a: number, b: number, from = 10) => interpolate(s, [a, b], [from, 0], { ...clamp, easing: EZ.io });

// ------------------------------------------------------------------ side-view sea environment parts (engraved illustration)
/** engraved wave rows: scalloped crests moving left at a speed (parallax) */
export const WaveRow: React.FC<{ y: number; x0: number; x1: number; amp: number; wl: number; speed: number; width?: number; op?: number; phase?: number }> = ({ y, x0, x1, amp, wl, speed, width = 2, op = 0.6, phase = 0 }) => {
  const { s } = useSec(); const off = (s * speed + phase) % wl; const pts: string[] = [];
  for (let x = x0 - wl - off; x <= x1 + wl; x += wl / 8) { const v = ((x + off) / wl) * Math.PI * 2; pts.push(`${x.toFixed(1)},${(y - Math.abs(Math.sin(v)) * amp + noise2D("wr" + y, x * 0.01, s * 0.3) * amp * 0.25).toFixed(1)}`); }
  return <path d={"M" + pts.join("L")} fill="none" stroke={`rgba(42,32,22,${op})`} strokeWidth={width} strokeLinejoin="round" />;
};
export const CloudPuff: React.FC<{ x: number; y: number; sc?: number; seed: string }> = ({ x, y, sc = 1, seed }) => {
  const c = Array.from({ length: 7 }, (_, i) => ({ cx: (i - 3) * 38 + (random(`${seed}a${i}`) - 0.5) * 20, cy: -Math.sin((i / 6) * Math.PI) * 40 + (random(`${seed}b${i}`) - 0.5) * 14, r: 34 + random(`${seed}c${i}`) * 26 }));
  return <g transform={`translate(${x},${y}) scale(${sc})`}>{c.map((q, i) => <circle key={`s${i}`} cx={q.cx} cy={q.cy} r={q.r + 2.5} fill={INK} opacity={0.75} />)}{c.map((q, i) => <circle key={`f${i}`} cx={q.cx} cy={q.cy} r={q.r} fill="#efe6cf" />)}
    {c.map((q, i) => <path key={`h${i}`} d={`M${q.cx - q.r * 0.6},${q.cy + q.r * 0.5} q${q.r * 0.6},${q.r * 0.25} ${q.r * 1.2},0`} stroke="rgba(42,32,22,0.25)" strokeWidth={2} fill="none" />)}</g>;
};
export const Gull: React.FC<{ x: number; y: number; s: number; sc?: number; ph?: number }> = ({ x, y, s, sc = 1, ph = 0 }) => {
  const f = Math.sin(s * 9 + ph); return <path transform={`translate(${x},${y}) scale(${sc})`} d={`M-16,${f * 4} Q-8,${-9 * f - 2} 0,0 Q8,${-9 * f - 2} 16,${f * 4}`} fill="none" stroke={INK} strokeWidth={2.6} strokeLinecap="round" />;
};
/** Sea King-style helicopter, side view, spinning rotor */
export const Helo: React.FC<{ x: number; y: number; s: number; sc?: number }> = ({ x, y, s, sc = 1 }) => {
  const bl = Math.abs(Math.sin(s * 40)); return <g transform={`translate(${x},${y + Math.sin(s * 3) * 4}) scale(${-sc},${sc}) rotate(-4)`}>
    <path d="M-60,0 Q-62,-22 -36,-26 L30,-26 Q46,-24 50,-12 L110,-14 L118,-30 L126,-30 L122,-8 L50,4 Q30,14 -40,12 Q-58,10 -60,0 Z" fill={INK} />
    <rect x={-30} y={-20} width={14} height={9} fill="#d9cfb8" /><rect x={-10} y={-20} width={14} height={9} fill="#d9cfb8" />
    <line x1={-6} y1={-26} x2={-6} y2={-36} stroke={INK} strokeWidth={4} />
    <ellipse cx={-6} cy={-38} rx={95} ry={4 + bl * 3} fill={`rgba(42,32,22,${0.25 + 0.3 * bl})`} />
    <circle cx={122} cy={-20} r={13} fill={`rgba(42,32,22,${0.2 + 0.25 * bl})`} />
    <path d="M-34,12 L-34,20 M20,12 L20,20 M-44,20 L30,20" stroke={INK} strokeWidth={2.5} />
  </g>;
};
/** small side-view jet parked on a deck */
export const DeckJet: React.FC<{ x: number; y: number; sc?: number }> = ({ x, y, sc = 1 }) =>
  <path transform={`translate(${x},${y}) scale(${sc})`} d="M-30,0 L22,0 Q32,-3 36,-6 L22,-9 L0,-9 L-6,-22 L-14,-22 L-12,-9 L-26,-8 Z" fill={INK} />;
/** funnel smoke puffs streaming back */
export const Smokestack: React.FC<{ x: number; y: number; s: number; wind?: number; n?: number; sc?: number }> = ({ x, y, s, wind = -90, n = 14, sc = 1 }) =>
  <g>{Array.from({ length: n }, (_, i) => { const age = ((s * 0.7 + i / n) % 1); const r = (10 + age * 34) * sc; return <circle key={i} cx={x + age * wind * 3 * sc + noise2D("ss" + i, age * 3, 0) * 10} cy={y - age * 70 * sc} r={r} fill={`rgba(70,60,50,${0.42 * (1 - age)})`} />; })}</g>;
/** bow spray + foam (world-agnostic, at the bow point) */
export const BowWave: React.FC<{ x: number; y: number; s: number; sc?: number }> = ({ x, y, s, sc = 1 }) =>
  <g transform={`translate(${x},${y}) scale(${sc})`}>{Array.from({ length: 5 }, (_, i) => { const ph = (s * 1.6 + i / 5) % 1; return <path key={i} d={`M0,0 q${18 + ph * 30},${-20 - ph * 22} ${40 + ph * 50},${-6 + ph * 10}`} fill="none" stroke={`rgba(250,245,232,${0.9 * (1 - ph)})`} strokeWidth={4 - ph * 2} strokeLinecap="round" />; })}
    {Array.from({ length: 10 }, (_, i) => { const ph = (s * 2 + i / 10) % 1; return <circle key={`d${i}`} cx={10 + ph * 70 + random(`bw${i}`) * 20} cy={-10 - Math.sin(ph * Math.PI) * 40} r={2.5} fill={`rgba(250,245,232,${0.8 * (1 - ph)})`} />; })}</g>;
export const MonoText: React.FC<{ x: number; y: number; text: string; size?: number; color?: string; anchor?: "start" | "middle" | "end" }> = ({ x, y, text, size = 20, color = INK, anchor = "start" }) =>
  <text x={x} y={y} textAnchor={anchor} fontFamily={T.font.mono} fontWeight={700} fontSize={size} letterSpacing="0.08em" fill={color}>{text}</text>;
