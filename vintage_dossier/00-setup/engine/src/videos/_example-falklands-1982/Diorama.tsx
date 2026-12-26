// "Britain answers": a living engraved illustration on a paper plate - HMS Hermes leaving Portsmouth with escorts,
// parallax sea, funnel smoke, bow spray, wake, Sea King, gulls, and the task force rising over the horizon.
import React from "react";
import { interpolate, staticFile } from "remotion";
import { T } from "../../styles/dossier/tokens";
import { clamp, useSec } from "../../styles/dossier/kit";
import { EZ, INK, Leader, PaperCard, ShipPro, SvgTape } from "../../styles/dossier/pro";
import { BowWave, CloudPuff, DeckJet, Gull, Helo, Smokestack, WaveRow } from "../../styles/dossier/anim";

export const DIO = { x: 3560, y: -60, w: 1700, h: 960 };
const W = DIO.w, H = DIO.h, HZ = 520;

const Carrier: React.FC<{ s: number }> = ({ s }) => {
  const x = 600 + (s - 11) * 22, y = 742 + Math.sin(s * 1.9) * 4, rot = Math.sin(s * 1.3) * 1.1, sc = 0.92;
  return <g>
    <Smokestack x={x + 112 * sc} y={y - 190 * sc} s={s} wind={-110} sc={1.1} />
    <g transform={`translate(${x},${y}) rotate(${rot}) scale(${sc})`}>
      <path d="M-455,-70 L330,-70 Q400,-72 458,-100 L428,28 L-446,28 Z" fill="#2e251c" />
      <path d="M-455,-70 L330,-70 Q400,-72 458,-100" fill="none" stroke="#7a6a52" strokeWidth={3} />
      {Array.from({ length: 26 }, (_, i) => <circle key={i} cx={-400 + i * 30} cy={-38} r={3} fill="#9c8c70" />)}
      <path d="M40,-70 L40,-130 L80,-130 L80,-162 L150,-162 L150,-130 L172,-130 L172,-70 Z" fill="#3b3024" stroke="#1d1712" strokeWidth={3} />
      <path d="M92,-162 L96,-192 L136,-192 L132,-162 Z" fill="#241d16" />
      <line x1={120} y1={-192} x2={120} y2={-252} stroke="#1d1712" strokeWidth={5} /><line x1={96} y1={-236} x2={144} y2={-236} stroke="#1d1712" strokeWidth={4} />
      <rect x={108 + Math.sin(s * 4) * 10} y={-226} width={26} height={8} fill="#1d1712" />
      {[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={56 + i * 18} y={-150} width={10} height={8} fill="#cbbf9f" />)}
      {[-390, -300, -210, 230, 300].map((dx, i) => <DeckJet key={i} x={dx} y={-71} sc={1.1} />)}
      <text x={360} y={-18} fontFamily={T.font.mono} fontWeight={700} fontSize={34} fill="#d8ccb0">R12</text>
    </g>
    <BowWave x={x + 440 * sc} y={y + 6} s={s} sc={1.3} />
    {Array.from({ length: 9 }, (_, i) => { const ph = ((s * 1.4 + i / 9) % 1); const wx = x - 430 * sc - ph * 520; const spread = 8 + ph * 40;
      return <g key={i} opacity={1 - ph}><path d={`M${wx},${y + 12 - spread * 0.3} q-40,${-spread * 0.2} -90,0`} stroke="rgba(250,244,228,0.9)" strokeWidth={4} fill="none" strokeLinecap="round" />
        <path d={`M${wx - 20},${y + 22 + spread * 0.5} q-40,${spread * 0.2} -90,0`} stroke="rgba(250,244,228,0.7)" strokeWidth={3} fill="none" strokeLinecap="round" /></g>; })}
  </g>;
};
const Coast: React.FC<{ s: number }> = ({ s }) => {
  const dx = -(s - 11) * 40;
  return <g transform={`translate(${dx},0)`}>
    <path d={`M-200,${HZ} L-200,${HZ - 60} Q-60,${HZ - 110} 80,${HZ - 70} Q200,${HZ - 40} 330,${HZ - 58} Q440,${HZ - 75} 560,${HZ - 28} L620,${HZ} Z`} fill="#8f7f62" stroke={INK} strokeWidth={2} />
    {Array.from({ length: 22 }, (_, i) => <line key={i} x1={-180 + i * 34} y1={HZ - 8} x2={-170 + i * 34} y2={HZ - 50 + Math.sin(i) * 10} stroke="rgba(42,32,22,0.35)" strokeWidth={1.5} />)}
    {[[40, 26, 30], [80, 34, 22], [118, 22, 40], [150, 30, 26], [190, 40, 18]].map(([bx, bh, bw], i) => <rect key={i} x={bx} y={HZ - 60 - bh} width={bw} height={bh} fill="#5d4f3b" stroke={INK} strokeWidth={1.5} />)}
    <path d={`M470,${HZ - 30} L478,${HZ - 130} L494,${HZ - 130} L502,${HZ - 30} Z`} fill="#efe6cf" stroke={INK} strokeWidth={2} />
    <rect x={474} y={HZ - 146} width={24} height={16} fill="#3b3024" /><path d={`M486,${HZ - 138} L${486 + Math.cos(s * 2.4) * 160},${HZ - 160 + Math.sin(s * 2.4) * 20} L${486 + Math.cos(s * 2.4) * 160},${HZ - 120 + Math.sin(s * 2.4) * 20} Z`} fill="rgba(255,236,190,0.35)" />
  </g>;
};
const Horizon: React.FC<{ s: number }> = ({ s }) => <g>
  <defs><clipPath id="hzc"><rect x={0} y={0} width={W} height={HZ + 1} /></clipPath></defs>
  <g clipPath="url(#hzc)">{Array.from({ length: 30 }, (_, i) => { const t = 11.55 + i * 0.045; const rise = interpolate(s, [t, t + 0.35], [22, 0], { ...clamp, easing: EZ.out }); const x = 700 + i * 31 + Math.sin(i * 7.3) * 8 - (s - 11) * 6;
    return <path key={i} transform={`translate(${x},${HZ + rise}) scale(${0.22 + (i % 3) * 0.04})`} d="M-60,0 L60,0 L48,-10 L20,-10 L18,-30 L4,-30 L2,-16 L-20,-16 L-24,-10 L-56,-10 Z" fill="#3d3226" />; })}</g>
</g>;

export const Diorama: React.FC = () => {
  const { s } = useSec(); const ships = Math.round(interpolate(s, [12.5, 13.05], [0, 127], { ...clamp, easing: EZ.out }));
  const live = s > 10.6 && s < 13.6; const ss = live ? s : 12.2; // frozen frame when the camera is elsewhere
  return <PaperCard x={DIO.x} y={DIO.y} w={W} h={H} rot={1.2} t0={0} tape>
    <svg width={W} height={H} style={{ position: "absolute", overflow: "hidden" }}>
      <defs>
        <linearGradient id="dsea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#c9bb9b" /><stop offset="100%" stopColor="#a8987a" /></linearGradient>
        <pattern id="dpap" width={1400} height={1400} patternUnits="userSpaceOnUse"><image href={staticFile("paper_fiber.jpg")} width={1400} height={1400} /></pattern>
      </defs>
      <rect width={W} height={HZ} fill="#ece3cc" />
      {Array.from({ length: 40 }, (_, i) => <line key={i} x1={0} y1={i * 8} x2={W} y2={i * 8} stroke={`rgba(52,40,26,${0.22 * (1 - i / 40)})`} strokeWidth={1.2} />)}
      <circle cx={1360} cy={180} r={74} fill="#f6efdc" stroke="rgba(42,32,22,0.5)" strokeWidth={2} />
      {Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2 + ss * 0.1; return <line key={i} x1={1360 + Math.cos(a) * 90} y1={180 + Math.sin(a) * 90} x2={1360 + Math.cos(a) * 130} y2={180 + Math.sin(a) * 130} stroke="rgba(42,32,22,0.3)" strokeWidth={2} />; })}
      <CloudPuff x={300 + ss * 10} y={170} sc={1.1} seed="c1" /><CloudPuff x={980 + ss * 7} y={110} sc={0.8} seed="c2" /><CloudPuff x={1550 + ss * 12} y={300} sc={0.7} seed="c3" />
      <Coast s={ss} />
      <Horizon s={ss} />
      <rect y={HZ} width={W} height={H - HZ} fill="url(#dsea)" />
      {[0, 1, 2, 3].map((i) => <WaveRow key={i} y={HZ + 14 + i * 18} x0={0} x1={W} amp={3 + i} wl={60 + i * 12} speed={18 + i * 10} width={1.4} op={0.45} />)}
      <g transform={`translate(${260 + (ss - 11) * 26},0)`}><ShipPro x={0} y={612} t={-1} size={120} seed={1} /></g>
      <g transform={`translate(${1180 + (ss - 11) * 30},0)`}><ShipPro x={0} y={650} t={-1} size={190} seed={2} /><Smokestack x={10} y={612} s={ss} wind={-60} n={8} sc={0.6} /></g>
      {[0, 1].map((i) => <WaveRow key={`m${i}`} y={HZ + 110 + i * 34} x0={0} x1={W} amp={6 + i * 2} wl={110 + i * 20} speed={60 + i * 25} width={1.8} op={0.5} />)}
      <Carrier s={ss} />
      {[0, 1, 2, 3, 4].map((i) => <WaveRow key={`n${i}`} y={770 + i * 42} x0={0} x1={W} amp={10 + i * 4} wl={170 + i * 30} speed={150 + i * 55} width={2.4 + i * 0.4} op={0.6} phase={i * 40} />)}
      <Helo x={1900 - (ss - 10.8) * 330} y={330} s={ss} sc={0.75} />
      {[0, 1, 2, 3].map((i) => <Gull key={i} x={200 + i * 120 + (ss - 11) * (60 + i * 12)} y={250 + Math.sin(ss + i) * 20 + i * 30} s={ss} ph={i} sc={1.2 - i * 0.12} />)}
      <rect width={W} height={H} fill="url(#dpap)" opacity={0.45} style={{ mixBlendMode: "multiply" }} />
      <rect x={18} y={18} width={W - 36} height={H - 36} fill="none" stroke={INK} strokeWidth={3} /><rect x={28} y={28} width={W - 56} height={H - 56} fill="none" stroke={INK} strokeWidth={1.2} />
      <SvgTape x={60} y={78} text="05 APRIL 1982 · PORTSMOUTH" t={11.2} cps={36} size={30} />
      {s > 11.5 ? <Leader a={[600 + (ss - 11) * 22 + 105, 742 - 165]} b={[600 + (ss - 11) * 22 + 230, 742 - 300]} t={11.6} text="HMS HERMES" size={26} /> : null}
      {s > 12.4 ? <SvgTape x={W - 110} y={H - 120} text={`TASK FORCE · ${ships} SHIPS`} t={12.4} cps={60} size={32} red anchor="end" /> : null}
    </svg>
  </PaperCard>;
};
