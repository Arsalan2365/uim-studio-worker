// Vintage Dossier ENV layer: ready-made living ENVIRONMENTS for side-view "engraved illustration" scenes (put them in an
// <svg> inside a PaperCard). Everything moves: parallax, flicker, rain, steam, wheels. Ink-and-paper palette only.
// Crime: SkyEngraved(night) + Moon + Skyline + StreetLamp + VintageCar + Rain + Searchlights
// Raj / colonial: SkyEngraved + Hills + SteamTrain (+ Smokestack) ; War at sea: see anim.tsx WaveRow/Helo/Gull + pro.tsx ShipPro
import React from "react";
import { random } from "remotion";
import { noise2D } from "@remotion/noise";
import { INK } from "./pro";
import { Smokestack } from "./anim";

/** engraved sky: paper tone + horizontal hatch that thickens toward the top (night = darker, denser) */
export const SkyEngraved: React.FC<{ w: number; hz: number; night?: boolean }> = ({ w, hz, night }) => <g>
  <rect width={w} height={hz} fill={night ? "#b9ad93" : "#ece3cc"} />
  {Array.from({ length: Math.ceil(hz / (night ? 5 : 8)) }, (_, i) => { const y = i * (night ? 5 : 8); const k = 1 - y / hz;
    return <line key={i} x1={0} y1={y} x2={w} y2={y} stroke={`rgba(40,30,20,${(night ? 0.55 : 0.22) * k + (night ? 0.12 : 0)})`} strokeWidth={night ? 1.6 : 1.2} />; })}
</g>;
export const Moon: React.FC<{ x: number; y: number; r?: number; s: number }> = ({ x, y, r = 60, s }) => <g>
  <circle cx={x} cy={y} r={r * 2.2} fill={`rgba(250,240,215,${0.18 + 0.03 * Math.sin(s)})`} /><circle cx={x} cy={y} r={r} fill="#f4ecd6" stroke="rgba(42,32,22,0.6)" strokeWidth={2} />
  {[[-0.3, -0.2, 0.18], [0.25, 0.1, 0.12], [-0.05, 0.35, 0.1]].map(([dx, dy, rr], i) => <circle key={i} cx={x + dx * r} cy={y + dy * r} r={rr * r} fill="rgba(42,32,22,0.12)" />)}
</g>;
/** city skyline silhouettes with windows that switch on/off; parallax via speed (px/s) */
export const Skyline: React.FC<{ w: number; hz: number; s: number; seed?: string; speed?: number; scale?: number; tone?: string }> = ({ w, hz, s, seed = "sk", speed = 0, scale = 1, tone = "#2b231b" }) => {
  const off = (s * speed) % 400; const blds = Array.from({ length: Math.ceil(w / (70 * scale)) + 6 }, (_, i) => ({ x: i * 70 * scale - 140, bw: (50 + random(`${seed}w${i}`) * 40) * scale, bh: (80 + random(`${seed}h${i}`) * 220) * scale, roof: random(`${seed}r${i}`) }));
  return <g transform={`translate(${-off},0)`}>{blds.map((b, i) => <g key={i}>
    <rect x={b.x} y={hz - b.bh} width={b.bw} height={b.bh} fill={tone} />
    {b.roof > 0.7 ? <path d={`M${b.x},${hz - b.bh} L${b.x + b.bw / 2},${hz - b.bh - 30 * scale} L${b.x + b.bw},${hz - b.bh} Z`} fill={tone} /> : b.roof > 0.45 ? <rect x={b.x + b.bw * 0.4} y={hz - b.bh - 34 * scale} width={4 * scale} height={34 * scale} fill={tone} /> : null}
    {Array.from({ length: Math.floor(b.bh / (22 * scale)) * 3 }, (_, k) => { const col = k % 3, row = Math.floor(k / 3); const on = random(`${seed}${i}-${k}-${Math.floor(s / 2.5 + random(`${seed}p${i}${k}`) * 4)}`) > 0.62;
      return on ? <rect key={k} x={b.x + 8 * scale + col * (b.bw - 16 * scale) / 3} y={hz - b.bh + 12 * scale + row * 22 * scale} width={8 * scale} height={10 * scale} fill={`rgba(255,214,140,${0.75 + 0.2 * Math.sin(s * 3 + k)})`} /> : null; })}
  </g>)}</g>;
};
/** rain streaks (angled), two depths */
export const Rain: React.FC<{ w: number; h: number; s: number; n?: number; angle?: number; op?: number }> = ({ w, h, s, n = 140, angle = 12, op = 0.5 }) => {
  const dx = Math.tan(angle * Math.PI / 180);
  return <g>{Array.from({ length: n }, (_, i) => { const near = i % 3 === 0; const sp = near ? 1700 : 1100; const L = near ? 46 : 26; const x0 = random(`rx${i}`) * (w + 200) - 100; const y = ((random(`ry${i}`) * (h + L) + s * sp) % (h + L)) - L;
    return <line key={i} x1={x0 + y * dx} y1={y} x2={x0 + (y + L) * dx} y2={y + L} stroke={`rgba(235,228,212,${(near ? 0.55 : 0.3) * op})`} strokeWidth={near ? 2 : 1.2} strokeLinecap="round" />; })}</g>;
};
/** sweeping searchlight beams from the ground */
export const Searchlights: React.FC<{ xs: number[]; y: number; s: number; len?: number }> = ({ xs, y, s, len = 900 }) => <g style={{ mixBlendMode: "screen" }}>
  {xs.map((x, i) => { const a = (-90 + 28 * Math.sin(s * (0.5 + i * 0.17) + i * 2)) * Math.PI / 180; const sp = 0.06; const p1 = [x + Math.cos(a - sp) * len, y + Math.sin(a - sp) * len], p2 = [x + Math.cos(a + sp) * len, y + Math.sin(a + sp) * len];
    return <polygon key={i} points={`${x},${y} ${p1[0]},${p1[1]} ${p2[0]},${p2[1]}`} fill="rgba(255,240,200,0.18)" />; })}
</g>;
/** gas street lamp with flickering glow cone */
export const StreetLamp: React.FC<{ x: number; y: number; s: number; h?: number }> = ({ x, y, s, h = 260 }) => {
  const fl = 0.8 + 0.2 * (0.5 + 0.5 * noise2D("lamp", s * 6, x)); return <g>
    <polygon points={`${x},${y - h + 20} ${x - 150},${y} ${x + 150},${y}`} fill={`rgba(255,220,150,${0.16 * fl})`} />
    <ellipse cx={x} cy={y} rx={150} ry={18} fill={`rgba(255,220,150,${0.22 * fl})`} />
    <rect x={x - 4} y={y - h} width={8} height={h} fill={INK} /><path d={`M${x - 18},${y - h + 22} L${x - 12},${y - h - 8} L${x + 12},${y - h - 8} L${x + 18},${y - h + 22} Z`} fill={`rgba(255,226,160,${0.9 * fl})`} stroke={INK} strokeWidth={3} />
    <circle cx={x} cy={y - h + 6} r={40} fill={`rgba(255,226,160,${0.25 * fl})`} /></g>;
};
const Wheel: React.FC<{ x: number; y: number; r: number; rot: number }> = ({ x, y, r, rot }) => <g transform={`translate(${x},${y}) rotate(${rot})`}>
  <circle r={r} fill="#3b3024" stroke={INK} strokeWidth={3} />{Array.from({ length: 8 }, (_, i) => <line key={i} x1={0} y1={0} x2={Math.cos(i * Math.PI / 4) * r} y2={Math.sin(i * Math.PI / 4) * r} stroke="#8f7f62" strokeWidth={2} />)}<circle r={r * 0.22} fill="#8f7f62" /></g>;
/** 1930s-50s saloon car, side view; wheels turn with speed; optional headlight beam */
export const VintageCar: React.FC<{ x: number; y: number; s: number; sc?: number; speed?: number; lights?: boolean }> = ({ x, y, s, sc = 1, speed = 200, lights = true }) => {
  const rot = (s * speed / (2 * Math.PI * 22)) * 360; const bob = Math.sin(s * 9) * 1.2;
  return <g transform={`translate(${x},${y}) scale(${sc})`}>
    {lights ? <polygon points={`150,${-34 + bob} 520,-70 520,10`} fill="rgba(255,230,170,0.22)" /> : null}
    <ellipse cx={10} cy={4} rx={150} ry={8} fill="rgba(0,0,0,0.3)" />
    <g transform={`translate(0,${bob})`}><path d="M-140,-20 Q-150,-40 -120,-46 L-70,-50 Q-50,-92 10,-94 Q60,-94 80,-54 L130,-48 Q160,-44 156,-20 Z" fill="#2e251c" stroke={INK} strokeWidth={3} />
      <path d="M-40,-54 Q-30,-84 8,-86 L8,-54 Z M18,-86 Q55,-84 68,-54 L18,-54 Z" fill="rgba(240,230,205,0.5)" /><circle cx={150} cy={-34} r={7} fill="#f6e2a8" /></g>
    <Wheel x={-92} y={-10} r={22} rot={rot} /><Wheel x={96} y={-10} r={22} rot={rot} />
  </g>;
};
/** steam locomotive + carriages, side view: rotating drivers, connecting rod, chimney smoke, steam at the cylinders */
export const SteamTrain: React.FC<{ x: number; y: number; s: number; sc?: number; speed?: number; cars?: number }> = ({ x, y, s, sc = 1, speed = 260, cars = 2 }) => {
  const rot = (s * speed / (2 * Math.PI * 34)) * 360; const a = rot * Math.PI / 180; const rod = [Math.cos(a) * 14, Math.sin(a) * 14];
  return <g transform={`translate(${x},${y}) scale(${sc})`}>
    <Smokestack x={150} y={-170} s={s} wind={-150} n={16} sc={1.2} />
    <ellipse cx={-80 - cars * 120} cy={6} rx={260 + cars * 120} ry={8} fill="rgba(0,0,0,0.25)" />
    {Array.from({ length: cars }, (_, i) => { const cx = -230 - i * 250; return <g key={i}><rect x={cx - 110} y={-120} width={220} height={96} rx={8} fill="#3b3024" stroke={INK} strokeWidth={3} />
      {[0, 1, 2, 3, 4].map((k) => <rect key={k} x={cx - 96 + k * 42} y={-104} width={28} height={26} fill={`rgba(255,220,150,${0.45 + 0.15 * Math.sin(s * 2 + k + i)})`} />)}
      <Wheel x={cx - 70} y={-12} r={16} rot={rot * 2} /><Wheel x={cx + 70} y={-12} r={16} rot={rot * 2} /><line x1={cx + 110} y1={-40} x2={cx + 140} y2={-40} stroke={INK} strokeWidth={5} /></g>; })}
    <rect x={-110} y={-150} width={90} height={126} fill="#2e251c" stroke={INK} strokeWidth={3} /><rect x={-96} y={-136} width={34} height={30} fill="rgba(255,210,140,0.6)" />
    <path d="M-20,-112 L190,-112 Q215,-112 215,-80 L215,-30 L-20,-30 Z" fill="#2e251c" stroke={INK} strokeWidth={3} />
    <rect x={136} y={-170} width={30} height={58} fill={INK} /><rect x={128} y={-176} width={46} height={10} fill={INK} /><circle cx={70} cy={-122} r={16} fill="#5b4a36" stroke={INK} strokeWidth={3} />
    <path d="M190,-30 L250,-6 L190,-6 Z" fill={INK} />
    {[20, 100].map((wx, i) => <Wheel key={i} x={wx} y={-36 + 2} r={34} rot={rot} />)}<Wheel x={175} y={-18} r={18} rot={rot * 1.9} />
    <line x1={20 + rod[0]} y1={-34 + rod[1]} x2={100 + rod[0]} y2={-34 + rod[1]} stroke="#8f7f62" strokeWidth={6} strokeLinecap="round" />
    {Array.from({ length: 6 }, (_, i) => { const ph = (s * 2.2 + i / 6) % 1; return <circle key={i} cx={180 + ph * 60} cy={-20 - ph * 20} r={6 + ph * 22} fill={`rgba(245,240,228,${0.6 * (1 - ph)})`} />; })}
  </g>;
};
/** rolling engraved hills / ground strip with parallax */
export const Hills: React.FC<{ w: number; hz: number; s: number; speed?: number; tone?: string; amp?: number; seed?: string }> = ({ w, hz, s, speed = 20, tone = "#8f7f62", amp = 60, seed = "hl" }) => {
  const off = (s * speed) % 600; const pts: string[] = [];
  for (let x = -600; x <= w + 600; x += 40) pts.push(`${x - off},${hz - amp * (0.5 + 0.5 * noise2D(seed, x * 0.003, 0))}`);
  return <g><path d={`M${-600 - off},${hz} L${pts.join(" L")} L${w + 600 - off},${hz} Z`} fill={tone} stroke={INK} strokeWidth={2} />
    {Array.from({ length: Math.ceil(w / 30) + 40 }, (_, i) => <line key={i} x1={i * 30 - 600 - off} y1={hz - 4} x2={i * 30 - 590 - off} y2={hz - amp * 0.4} stroke="rgba(42,32,22,0.3)" strokeWidth={1.4} />)}</g>;
};
