// REFERENCE: FALKLANDS 1982 (30 s) - the approved Vintage Dossier PRO calibration. Study it; never copy its layout.
// One desk world, perspective camera. Calendar -> animated globe (multi-scale zoom, ink-bleed highlights, task-force route)
// -> crash-zoom + burn -> tactical chart (jets, sea-skimming missile, impact) -> blueprint -> calendar fast-forward
// -> surrender stamp -> casualty icon-array -> pull back to the globe, red pen circle.
import React from "react";
import { AbsoluteFill, Audio, interpolate, staticFile } from "remotion";
import { geoMercator, geoPath, geoGraticule } from "d3-geo";
import { T } from "../../styles/dossier/tokens";
import { BurnFlash, clamp, FilmLayer, PenPath, Roll, Stamp, useSec, wobblyEllipse } from "../../styles/dossier/kit";
import {
  along, Blinds, camAt, Cam3D, CK, DepthOfField, dOf, DustBeam, EZ, Engrave, Explosion, Fade, FirePro, FlapCell, Flip, flipSeq, fixWinding, geoDense,
  Globe, GlobeCtx, INK, InkHighlight, JetPro, LampPools, Leader, LightGrade, MissilePro, P2, PaperCard, PAPER, PenArrow, PulsePro, ProDesk, qPts, RGB, RoutePro, ShipPro, subPath, SvgTape,
} from "../../styles/dossier/pro";
import { CloudShadows, DayNight, Flag, ForeLayer, FG, Letterbox, rackFocus, SeaShimmer, SectionGrade, WakeTrail, Wisps } from "../../styles/dossier/anim";
import { Diorama, DIO } from "./Diorama";
import TL from "./timeline.json";
import GEO from "./geo.json";

const E = TL.ev; const FL = TL.flips;
const HAS_AUDIO = false; // render muted, then mux public/_example-falklands-1982/mix.mp3 (see pipeline)
const G = GEO as any;
// ---------- geodata (winding fixed once) ----------
const LAND = { type: "FeatureCollection", features: G.land.features.map((f: any) => ({ ...f, geometry: fixWinding(f.geometry) })) } as any;
const C = (n: string) => ({ ...G.countries[n], geometry: fixWinding(G.countries[n].geometry) });
const ARG = C("Argentina"), UK = C("United Kingdom"), FALK = C("Falkland Islands");
const BORDERS = ["Argentina", "Chile", "Uruguay", "Brazil", "Paraguay", "Bolivia", "Peru", "Ecuador", "Colombia", "Venezuela", "Guyana", "Suriname", "Ireland", "United Kingdom", "France"].map(C);
const D = (n: string) => ({ ...G.detail[n], geometry: fixWinding(G.detail[n].geometry) });

// ---------- places ----------
const LL = { stanley: [-57.85, -51.69] as P2, belgrano: [-62.1, -38.9] as P2, portsmouth: [-1.1, 50.8] as P2, ascension: [-14.36, -7.95] as P2, falk: [-59.3, -51.75] as P2,
  rio: [-67.75, -53.78] as P2, sheff: [-56.93, -53.07] as P2, rel: [-57.85, -53.22] as P2, ba: [-64.5, -35.5] as P2, ukc: [-2.2, 53.2] as P2 };
const TF_ROUTE = geoDense([LL.portsmouth, [-6, 48.3], [-12.5, 40], [-19, 22], [-17, 6], LL.ascension, [-26, -26], [-43, -43], [-55, -50.2], [-57.6, -51.5]], 0.008);
const MEASURE = geoDense([LL.portsmouth, LL.stanley], 0.008);
const INVADE = geoDense([LL.belgrano, [-58.5, -44.5], LL.stanley], 0.006);

// ---------- world layout (world px) ----------
const CAL = { x: 0, y: 0 };
const GLB = { x: 1750, y: -60, R: 440 };
const MAPW = 2600, MAPH = 1462; const MAPC = { x: 1050, y: 1850 }; const MX0 = MAPC.x - MAPW / 2, MY0 = MAPC.y - MAPH / 2;
const BP = { x: 3080, y: 2240, w: 1400, h: 660 };
const CAS = { x: -1000, y: 2050, w: 1240, h: 880 };
const TAG = { x: 640, y: 60 };

// ---------- tactical chart projection (static) ----------
const MPROJ = geoMercator().fitExtent([[70, 70], [MAPW - 70, MAPH - 70]], { type: "MultiPoint", coordinates: [[-70.4, -50.2], [-53.6, -55.9]] } as any);
const MPATH = geoPath(MPROJ);
const mp = (ll: P2) => MPROJ(ll) as P2; // plate px
const MW = (ll: P2): P2 => { const p = mp(ll); return [MX0 + p[0], MY0 + p[1]]; }; // world px
const M_ARG = MPATH(D("Argentina")) ?? "", M_CHL = MPATH(D("Chile")) ?? "", M_FALK = MPATH(D("Falkland Islands")) ?? "";
const M_LAND = [M_ARG, M_CHL, M_FALK].join(" ");
const M_GRAT = MPATH(geoGraticule().step([2, 1]).extent([[-76, -60], [-50, -46]])()) ?? "";
const RWY0 = mp([-67.86, -53.80]), RWY1 = mp([-67.62, -53.76]);
const JET_IN = [RWY0, ...qPts(RWY1, mp([-62.8, -55.2]), mp(LL.rel), 50)] as P2[];
const ADV_N = qPts(mp([-59.05, -51.5]), mp([-58.45, -51.45]), mp([-57.95, -51.66]), 30);
const ADV_S = [...qPts(mp([-59.05, -51.52]), mp([-59.2, -51.75]), mp([-58.95, -51.82]), 12), ...qPts(mp([-58.95, -51.82]), mp([-58.5, -51.86]), mp([-58.0, -51.74]), 18)] as P2[];
const SHIMMER: P2[] = Array.from({ length: 46 }, (_, i) => [200 + ((i * 397) % 2300), 160 + ((i * 251) % 1180)] as P2).filter((p) => { const ll = MPROJ.invert!(p)!; return ll[0] > -66.8 && !(ll[0] > -61.6 && ll[0] < -57.5 && ll[1] > -52.5 && ll[1] < -51); });
const JET_OUT = qPts(mp(LL.rel), mp([-58.5, -55.6]), mp([-63.5, -55.7]), 40);
const MISSILE = qPts(mp(LL.rel), [(mp(LL.rel)[0] + mp(LL.sheff)[0]) / 2, (mp(LL.rel)[1] + mp(LL.sheff)[1]) / 2 + 12], mp(LL.sheff), 30);

// ---------- camera ----------
const SH = MW(LL.sheff), RG = MW(LL.rio), REL = MW(LL.rel), FK = MW(LL.falk);
const CAM: CK[] = [
  { t: 0, x: CAL.x, y: CAL.y + 40, z: 1.02, tilt: 28, roll: -2.5 },
  { t: 2.35, x: CAL.x, y: CAL.y + 10, z: 1.2, tilt: 22, roll: -1, e: "soft" },
  { t: 2.75, x: 850, y: -40, z: 0.74, tilt: 14, roll: 1.2, e: "io" },
  { t: 3.25, x: GLB.x, y: GLB.y, z: 0.93, tilt: 9, roll: 0, e: "out" },
  { t: 5.35, x: GLB.x, y: GLB.y, z: 1.0, tilt: 7, e: "soft" },
  { t: 6.3, x: GLB.x, y: GLB.y, z: 1.12, tilt: 4, e: "io" },
  { t: 7.65, x: GLB.x, y: GLB.y, z: 1.16, tilt: 4, e: "soft" },
  { t: 8.45, x: GLB.x, y: GLB.y + 10, z: 0.9, tilt: 11, roll: -1, e: "io" },
  { t: 10.78, x: GLB.x - 20, y: GLB.y, z: 0.95, tilt: 9, roll: 0, e: "soft" },
  { t: 10.98, x: (GLB.x + DIO.x) / 2, y: DIO.y, z: 0.82, tilt: 3, roll: 1.5, e: "in" },
  { t: 11.2, x: DIO.x, y: DIO.y, z: 1.17, tilt: 0, roll: 0, e: "out" },
  { t: 12.95, x: DIO.x + 30, y: DIO.y + 10, z: 1.26, tilt: 0, e: "soft" },
  { t: 13.12, x: (GLB.x + DIO.x) / 2, y: GLB.y, z: 0.82, tilt: 3, roll: -1.5, e: "in" },
  { t: 13.34, x: GLB.x, y: GLB.y + 30, z: 1.0, tilt: 6, roll: 0, e: "out" },
  { t: 14.0, x: GLB.x, y: GLB.y, z: 1.1, tilt: 5, e: "soft" },
  { t: 14.44, x: GLB.x, y: GLB.y, z: 2.6, tilt: 0, e: "in" },
  { t: 14.45, x: MAPC.x, y: MAPC.y, z: 1.55, tilt: 33, roll: -3, e: "lin" },
  { t: 15.35, x: MAPC.x, y: MAPC.y + 20, z: 0.8, tilt: 16, roll: -1, e: "out" },
  { t: 16.0, x: RG[0] + 380, y: RG[1] - 60, z: 1.02, tilt: 17, roll: 0, e: "io" },
  { t: 16.75, x: REL[0] - 180, y: REL[1] - 20, z: 1.05, tilt: 14, e: "soft" },
  { t: 17.15, x: SH[0] - 30, y: SH[1], z: 1.35, tilt: 10, e: "soft" },
  { t: 17.3, x: SH[0], y: SH[1] - 10, z: 1.9, tilt: 6, e: "crash" },
  { t: 17.95, x: SH[0] + 40, y: SH[1] - 40, z: 1.62, tilt: 6, e: "out" },
  { t: 18.45, x: BP.x, y: BP.y, z: 0.98, tilt: 9, roll: 1, e: "io" },
  { t: 19.6, x: BP.x + 30, y: BP.y, z: 1.1, tilt: 6, roll: 0, e: "soft" },
  { t: 20.05, x: 1300, y: 1050, z: 0.34, tilt: 0, roll: 2, e: "io" },
  { t: 20.55, x: CAL.x + 300, y: CAL.y + 20, z: 0.98, tilt: 20, roll: -1, e: "out" },
  { t: 21.3, x: CAL.x + 320, y: CAL.y + 30, z: 1.05, tilt: 18, e: "soft" },
  { t: 21.55, x: 700, y: 900, z: 0.62, tilt: 10, roll: 1, e: "io" },
  { t: 21.85, x: FK[0] - 60, y: FK[1] + 60, z: 1.0, tilt: 12, roll: 0, e: "out" },
  { t: 22.9, x: FK[0] - 40, y: FK[1] + 60, z: 1.1, tilt: 10, e: "soft" },
  { t: 23.15, x: 200, y: 1900, z: 0.6, tilt: 8, e: "io" },
  { t: 23.5, x: CAS.x, y: CAS.y, z: 1.0, tilt: 10, e: "out" },
  { t: 25.5, x: CAS.x + 20, y: CAS.y, z: 1.1, tilt: 8, e: "soft" },
  { t: 26.25, x: 500, y: 950, z: 0.4, tilt: 4, roll: 1.5, e: "io" },
  { t: 27.0, x: GLB.x, y: GLB.y, z: 0.92, tilt: 10, roll: 0, e: "out" },
  { t: 30.0, x: GLB.x, y: GLB.y, z: 1.12, tilt: 6, e: "soft" },
];
const SHAKES = [{ t: 2.0, amp: 8, dur: 0.35 }, { t: 14.45, amp: 18, dur: 0.5 }, { t: 17.25, amp: 34, dur: 0.75 }, { t: 22.26, amp: 16, dur: 0.45 }];

// ---------- globe state: x=lon, y=lat, z=zoom ----------
const GK: CK[] = [
  { t: 0, x: 8, y: 20, z: 1 }, { t: 2.6, x: -4, y: 14, z: 1, e: "soft" },
  { t: 3.35, x: -63, y: -37, z: 1.35, e: "io" }, { t: 5.35, x: -62, y: -40, z: 1.5, e: "soft" },
  { t: 6.35, x: -59.3, y: -51.8, z: 11, e: "io" }, { t: 7.65, x: -59.3, y: -51.8, z: 12.5, e: "soft" },
  { t: 8.6, x: -28, y: 3, z: 1.05, e: "io" }, { t: 13.3, x: -30, y: 0, z: 1.1, e: "soft" },
];
const GK_END: CK[] = [{ t: 14.5, x: -34, y: -26, z: 0.95 }, { t: 26.0, x: -40, y: -30, z: 0.95, e: "lin" }, { t: 30, x: -52, y: -36, z: 1.0, e: "soft" }];
const tfU = (s: number) => interpolate(s, [13.25, 14.3], [0, 1], { ...clamp, easing: EZ.soft });
const globeState = (s: number) => {
  if (s >= 14.47) { const c = camAt(GK_END, s); return { lon: c.x, lat: c.y, k: c.z }; }
  if (s <= 13.3) { const c = camAt(GK, s); return { lon: c.x, lat: c.y, k: c.z }; }
  const head = along(TF_ROUTE, tfU(Math.min(s, 14.0))).p; const base = camAt(GK, 13.3);
  const f = interpolate(s, [13.3, 14.0], [0, 0.55], { ...clamp, easing: EZ.io });
  const lon = base.x + (head[0] - base.x) * f, lat = base.y + (head[1] - base.y) * f, k = Math.exp(Math.log(1.1) + Math.log(1.7 / 1.1) * f / 0.55);
  if (s <= 14.0) return { lon, lat, k };
  const u = EZ.in(interpolate(s, [14.0, 14.45], [0, 1], clamp));
  return { lon: lon + (LL.falk[0] - lon) * u, lat: lat + (LL.falk[1] - lat) * u, k: Math.exp(Math.log(1.7) + (Math.log(12) - Math.log(1.7)) * u) };
};

// ---------- flip calendar ----------
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const DIG = "0123456789".split(""); const DAYS = Array.from({ length: 31 }, (_, i) => String(i + 1).padStart(2, "0"));
const fs = (k: keyof typeof FL, set: string[]) => { const q = FL[k] as any; return flipSeq(q.init, q.land, q.t, q.spins, q.step, set, k); };
const ffDates = (() => { // fast-forward APR 02 -> JUN 14 (73 days), one step per frame
  const out: { t: number; m: string; d: string }[] = []; const n = Math.round((FL.ff.t1 - FL.ff.t0) * 30);
  for (let j = 1; j <= n; j++) { const day = Math.round(73 * EZ.io(j / n)); const dt = new Date(Date.UTC(1982, 3, 2 + day)); out.push({ t: FL.ff.t0 + j / 30, m: MONTHS[dt.getUTCMonth()], d: String(dt.getUTCDate()).padStart(2, "0") }); }
  return out;
})();
const withFF = (q: Flip[], key: "m" | "d"): Flip[] => { const out = [...q]; for (const x of ffDates) if (x[key] !== out[out.length - 1].ch) out.push({ t: x.t, ch: x[key] }); return out; };
const SEQ = { month: withFF(fs("month", MONTHS), "m"), day: withFF(fs("day", DAYS), "d"), y: [fs("y1", DIG), fs("y2", DIG), fs("y3", DIG), fs("y4", DIG)] };

const Calendar: React.FC = () => {
  const { s } = useSec(); const dot = interpolate(s, [2.0, 2.12], [0, 1], clamp);
  const fast = s > FL.ff.t0 - 0.05 && s < FL.ff.t1 + 0.1;
  return <div style={{ position: "absolute", left: CAL.x - 470, top: CAL.y - 330, width: 940, height: 640 }}>
    <div style={{ position: "absolute", inset: 0, borderRadius: 34, background: "linear-gradient(160deg,#3a3129 0%,#1c1712 55%,#120e0b 100%)", boxShadow: "40px 60px 70px rgba(0,0,0,0.75), 8px 12px 18px rgba(0,0,0,0.6), inset 0 2px 0 rgba(255,235,200,0.18), inset 0 -4px 10px rgba(0,0,0,0.6)" }} />
    <div style={{ position: "absolute", left: 22, top: 22, right: 22, bottom: 22, borderRadius: 22, background: "#0e0b09", boxShadow: "inset 0 6px 16px rgba(0,0,0,0.9)" }} />
    <div style={{ position: "absolute", left: 50, top: 48, display: "flex", gap: 22 }}>
      <FlapCell seq={SEQ.month} w={470} h={250} size={170} dur={fast ? 0.05 : 0.13} />
      <FlapCell seq={SEQ.day} w={320} h={250} size={170} dur={fast ? 0.05 : 0.13} />
    </div>
    <div style={{ position: "absolute", left: 50, top: 330, display: "flex", gap: 14 }}>
      {SEQ.y.map((q, i) => <FlapCell key={i} seq={q} w={186} h={250} size={170} />)}
      <div style={{ width: 60, height: 250, position: "relative" }}><div style={{ position: "absolute", left: 10, bottom: 24, width: 34, height: 34, borderRadius: "50%", background: T.color.red, transform: `scale(${dot})`, boxShadow: "0 0 18px rgba(184,38,43,0.6)" }} /></div>
    </div>
    <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 300, borderRadius: "34px 34px 0 0", background: "linear-gradient(180deg, rgba(255,240,210,0.08), rgba(0,0,0,0))", pointerEvents: "none" }} />
  </div>;
};
const DayTag: React.FC = () => {
  const { s } = useSec(); if (s < 20.45) return null;
  return <PaperCard x={TAG.x} y={TAG.y} w={420} h={330} rot={5} t0={20.45} from={[60, -90, 12]} tape={false}>
    <svg width={420} height={330} style={{ position: "absolute" }}>
      <SvgTape x={34} y={60} text={E.L_day.text} t={E.L_day.t} cps={E.L_day.cps} size={30} />
      <PenPath d="M40,268 Q200,255 380,262" t={21.3} dur={0.3} width={6} />
    </svg>
    <div style={{ position: "absolute", left: 30, top: 80, width: 360, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 168, color: INK }}><Roll from={E.R_days.from} to={E.R_days.to} t={E.R_days.t} t2={E.R_days.t2} /></div>
  </PaperCard>;
};

// ---------- globe overlays ----------
const GlobeLayers: React.FC<{ g: GlobeCtx; s: number }> = ({ g, s }) => {
  const P = g.P; const R = g.R * g.k; const vis = (ll: P2) => g.vis(ll);
  const tf = tfU(s); const RP = TF_ROUTE.map(P);
  const inv = INVADE.map(P); const meas = MEASURE.map(P);
  const mOp = interpolate(s, [7.9, 8.1, 10.7, 11.0], [0, 1, 1, 0], clamp);
  const mu = interpolate(s, [7.95, 9.05], [0, 1], { ...clamp, easing: EZ.io });
  const mMid = along(meas, 0.5).p; const miles = Math.round(interpolate(s, [E.R_miles.t, E.R_miles.t2], [0, 8000], { ...clamp, easing: EZ.out }) / 50) * 50;
  const early = s < 14.47; const late = s > 25.5;
  return <g>
    {early && s < 8.4 ? <InkHighlight id="garg" d={g.path(ARG) ?? ""} t={2.83} rgb={RGB.red} seed={P(LL.ba)} reach={R * 0.55} out={8.0} /> : null}
    {early && s >= 3.77 && s < 7.9 ? <PenArrow pts={inv} t={3.77} dur={0.9} width={7} /> : null}
    {early && s >= 3.9 && s < 7.9 ? [0, 1, 2].map((i) => { const u = interpolate(s, [3.9 + i * 0.1, 5.5], [0.05, 0.88 - i * 0.06], { ...clamp, easing: EZ.io }); const q = along(inv, u).p;
      return <g key={i}><WakeTrail pts={inv} u={u} len={0.12} width={3 + g.k * 0.6} /><ShipPro x={q[0] + (i - 1) * 16} y={q[1] - 8} t={3.9 + i * 0.1} size={30 + g.k * 4} seed={i} /></g>; }) : null}
    {early && s >= 4.5 && s < 7.9 ? <Flag x={P(LL.stanley)[0] + 6} y={P(LL.stanley)[1] - 4} kind="ar" size={48 + g.k * 3} raise={[4.6, 5.2]} appear={4.5} id="gfl" /> : null}
    {early && s < 7.9 ? <InkHighlight id="gfk" d={g.path(FALK) ?? ""} t={5.73} rgb={RGB.red} seed={P(LL.falk)} reach={R * 0.06} width={3} out={7.8} /> : null}
    {early && s >= 5.73 && s < 8 && vis(LL.stanley) ? <PulsePro x={P(LL.stanley)[0]} y={P(LL.stanley)[1]} t={5.73} r={9} /> : null}
    {early && s < 5.4 ? <Leader a={P([-66, -33])} b={[P([-66, -33])[0] - 300, P([-66, -33])[1] - 150]} t={E.L_arg.t - 0.25} text={E.L_arg.text} anchor="end" out={5.2} /> : null}
    {early && s < 5.4 ? <SvgTape x={along(inv, 0.45).p[0] + 40} y={along(inv, 0.45).p[1] - 20} text={E.L_ros.text} t={E.L_ros.t} cps={E.L_ros.cps} size={22} red out={5.2} /> : null}
    {early && s > 6 && s < 7.9 ? <><Leader a={P([-59.0, -51.4])} b={[P([-59.0, -51.4])[0] + 250, P([-59.0, -51.4])[1] - 230]} t={E.L_falk.t - 0.25} text={E.L_falk.text} out={7.6} />
      <SvgTape x={P([-59.0, -51.4])[0] + 256} y={P([-59.0, -51.4])[1] - 182} text={E.L_malv.text} t={E.L_malv.t} size={20} out={7.6} />
      <Engrave x={P([-57.6, -53.3])[0]} y={P([-57.6, -53.3])[1]} text="SOUTH ATLANTIC OCEAN" t={6.6} size={44} italic out={7.6} /></> : null}
    {early && mOp > 0 ? <g opacity={mOp}><path d={dOf(subPath(meas, 0, mu))} fill="none" stroke={INK} strokeWidth={2.5} strokeDasharray="3 7" strokeLinecap="round" />
      <circle cx={meas[0][0]} cy={meas[0][1]} r={6} fill={INK} /><circle cx={along(meas, mu).p[0]} cy={along(meas, mu).p[1]} r={6} fill={INK} />
      {s > 8.1 ? <g transform={`translate(${mMid[0] + 30},${mMid[1]})`}><rect x={0} y={-26} width={300} height={52} fill={T.color.tape} /><text x={18} y={11} fontFamily={T.font.mono} fontWeight={700} fontSize={30} letterSpacing="0.08em" fill={T.color.tapeText}>{miles.toLocaleString("en-US")} MILES</text></g> : null}</g> : null}
    {early && s > 9.6 ? <InkHighlight id="guk" d={g.path(UK) ?? ""} t={9.71} rgb={RGB.blue} seed={P(LL.ukc)} reach={R * 0.09} width={3} /> : null}
    {early && s > 9.8 ? <Leader a={P([-1.5, 52.5])} b={[P([-1.5, 52.5])[0] + 120, P([-1.5, 52.5])[1] - 110]} t={E.L_uk.t - 0.25} text={E.L_uk.text} out={13.25} /> : null}
    {early && s > 13.25 ? <RoutePro pts={RP} u={tf} color={`rgb(${RGB.blue})`} width={4} /> : null}
    {early && s > 13.6 && vis(LL.ascension) ? <PulsePro x={P(LL.ascension)[0]} y={P(LL.ascension)[1]} t={13.6} r={7} color={`rgb(${RGB.blue})`} /> : null}
    {early && s > 13.25 ? <WakeTrail pts={RP} u={Math.max(0, tf - 0.012)} len={0.1} width={5} /> : null}
    {early && s > 13.25 ? [0, 1, 2, 3, 4].map((i) => { const u = tf - 0.012 - i * 0.014; if (u <= 0.005) return null; const q = along(RP, u); return <ShipPro key={i} x={q.p[0] + (i % 2 ? 14 : -14)} y={q.p[1] - 8} t={13.25 + i * 0.08} size={30 + g.k * 6} flip={Math.abs(q.ang) > 90} seed={i * 1.7} />; }) : null}
    {late && vis(LL.falk) ? <><PenPath d={wobblyEllipse(P(LL.falk)[0], P(LL.falk)[1], 46, 34, 3)} t={27.92} dur={0.5} width={4.5} />
      <PenPath d={`M${P(LL.falk)[0] + 40},${P(LL.falk)[1] - 30} Q${P(LL.falk)[0] + 120},${P(LL.falk)[1] - 120} ${P(LL.falk)[0] + 210},${P(LL.falk)[1] - 130}`} t={28.35} dur={0.35} width={4} /></> : null}
  </g>;
};
const GlobeObj: React.FC = () => {
  const { s } = useSec(); const st = globeState(s);
  const dim = interpolate(s, [27.9, 28.4], [0, 0.18], clamp);
  return <Globe cx={GLB.x} cy={GLB.y} R={GLB.R} lon={st.lon} lat={st.lat} k={st.k} land={LAND} borders={BORDERS} id="g1" dim={dim}>{(g) => <GlobeLayers g={g} s={s} />}</Globe>;
};

// ---------- tactical chart ----------
const Compass: React.FC<{ x: number; y: number; t: number }> = ({ x, y, t }) => {
  const { s } = useSec(); const p = interpolate(s, [t, t + 0.9], [0, 1], { ...clamp, easing: EZ.over }); if (p <= 0) return null;
  const pts = Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2 - Math.PI / 2; const r = i % 4 === 0 ? 110 : i % 2 === 0 ? 60 : 40; return `${(Math.cos(a) * r).toFixed(1)},${(Math.sin(a) * r).toFixed(1)}`; });
  return <g transform={`translate(${x},${y}) rotate(${(1 - p) * -120}) scale(${p})`} opacity={0.85}>
    <circle r={84} fill="none" stroke={INK} strokeWidth={2} /><circle r={92} fill="none" stroke={INK} strokeWidth={1} strokeDasharray="2 6" />
    <polygon points={pts.join(" ")} fill="rgba(42,33,24,0.18)" stroke={INK} strokeWidth={2} /><polygon points="0,-110 12,-12 0,0 -12,-12" fill={T.color.red} />
    <text y={-122} textAnchor="middle" fontFamily={T.font.serif} fontWeight={700} fontSize={30} fill={INK}>N</text>
  </g>;
};
const ScaleBar: React.FC<{ x: number; y: number; t: number }> = ({ x, y, t }) => {
  const { s } = useSec(); const p = interpolate(s, [t, t + 0.6], [0, 1], { ...clamp, easing: EZ.io }); if (p <= 0) return null;
  const kmPx = (mp([-58, -53])[0] - mp([-59, -53])[0]) / (111.32 * Math.cos(53 * Math.PI / 180)); const L = 200 * kmPx;
  return <g transform={`translate(${x},${y})`} opacity={0.85}>{[0, 1, 2, 3].map((i) => <rect key={i} x={(i * L / 4) * p} y={0} width={(L / 4) * p} height={12} fill={i % 2 ? "rgba(0,0,0,0)" : INK} stroke={INK} strokeWidth={2} />)}
    {p > 0.95 ? <>{[0, 100, 200].map((v, i) => <text key={v} x={i * L / 2} y={42} textAnchor="middle" fontFamily={T.font.mono} fontWeight={700} fontSize={22} fill={INK}>{v}</text>)}<text x={L + 18} y={12} fontFamily={T.font.mono} fontWeight={700} fontSize={22} fill={INK}>KM</text></> : null}</g>;
};
const ChartLayers: React.FC = () => {
  const { s } = useSec();
  const jet = (lag: number, off: number) => {
    const uIn = interpolate(s, [15.66 + lag, 16.7 + lag], [0, 1], { ...clamp, easing: EZ.in }); const uOut = interpolate(s, [16.7 + lag, 17.7 + lag], [0, 1], { ...clamp, easing: EZ.in });
    if (s < 15.66 + lag || s > 17.75 + lag) return null; const path = uOut > 0 ? JET_OUT : JET_IN; const u = uOut > 0 ? uOut : uIn; const h = along(path, u);
    const trail = uOut > 0 ? [...subPath(JET_IN, 0.75, 1), ...subPath(JET_OUT, 0, u)] : subPath(JET_IN, Math.max(0, u - 0.28), u);
    const nrm = (h.ang + 90) * Math.PI / 180; const sh = (p: P2): P2 => [p[0] + Math.cos(nrm) * off, p[1] + Math.sin(nrm) * off];
    const op = interpolate(s, [17.4 + lag, 17.75 + lag], [1, 0], clamp) * interpolate(s, [15.66 + lag, 15.8 + lag], [0, 1], clamp);
    const alt = uOut > 0 ? 40 : interpolate(u, [0.03, 0.2], [0, 40], clamp); const sz = uOut > 0 ? 74 : interpolate(u, [0.03, 0.2], [56, 74], clamp);
    const off2 = uOut > 0 ? off : off * interpolate(u, [0.02, 0.25], [0.15, 1], clamp);
    const sh2 = (p: P2): P2 => [p[0] + Math.cos(nrm) * off2, p[1] + Math.sin(nrm) * off2];
    return <JetPro p={sh2(h.p)} ang={h.ang} trail={trail.map(sh2)} size={sz} alt={alt} op={op} />;
  };
  const sheff0 = mp(LL.sheff); const hit = s >= 17.23; const sheff: P2 = [sheff0[0], sheff0[1]];
  const blueFK = s >= 22.26;
  return <g>
    <path d={M_ARG} fill={`rgba(${RGB.red},0.1)`} />
    {!blueFK || s < 22.9 ? <InkHighlight id="mfk" d={M_FALK} t={14.3} rgb={RGB.red} seed={mp(LL.falk)} reach={300} width={3} fill={0.3} out={22.4} /> : null}
    {blueFK ? <InkHighlight id="mfkb" d={M_FALK} t={22.26} rgb={RGB.blue} seed={mp(LL.stanley)} reach={320} width={4} fill={0.42} /> : null}
    <Engrave x={mp([-68.6, -50.9])[0]} y={mp([-68.6, -50.9])[1]} text="ARGENTINA" t={14.5} size={54} />
    <Engrave x={mp([-68.3, -54.15])[0]} y={mp([-68.3, -54.15])[1]} text="TIERRA DEL FUEGO" t={14.6} size={26} italic />
    <Engrave x={mp([-59.6, -50.75])[0]} y={mp([-59.6, -50.75])[1]} text="FALKLAND ISLANDS" t={14.7} size={36} />
    <Engrave x={mp([-61.0, -55.3])[0]} y={mp([-61.0, -55.3])[1]} text="SOUTH  ATLANTIC  OCEAN" t={14.8} size={40} italic op={0.5} />
    <Compass x={MAPW - 230} y={MAPH - 230} t={14.75} />
    <ScaleBar x={120} y={MAPH - 110} t={15.0} />
    <SvgTape x={110} y={120} text={E.L_date2.text} t={E.L_date2.t} cps={E.L_date2.cps} size={46} />
    {[[0, 0], [70, -55], [150, 40]].map(([dx, dy], i) => { const mv = i === 0 ? interpolate(s, [15, 17.23], [0, 30], clamp) : (s - 15) * 14; const lst = i === 0 ? interpolate(s, [17.3, 19.0], [0, 9], { ...clamp, easing: EZ.out }) : 0;
      const pts: P2[] = [[sheff[0] + dx + 200, sheff[1] + dy + 4], [sheff[0] + dx - mv, sheff[1] + dy + 4]];
      return <g key={i}>{s > 15.05 ? <WakeTrail pts={pts} u={1} len={0.5} width={i ? 4 : 5} /> : null}<ShipPro x={sheff[0] + dx - mv} y={sheff[1] + dy} t={15.05 + i * 0.12} size={i ? 60 : 70} seed={i * 2} flip dark={i === 0 && hit} list={lst} /></g>; })}
    <Leader a={sheff} b={[sheff[0] + 140, sheff[1] - 200]} t={E.L_sheff.t - 0.25} text={E.L_sheff.text} size={26} out={17.15} />
    <PulsePro x={mp(LL.rio)[0]} y={mp(LL.rio)[1]} t={15.66} r={10} />
    <Leader a={mp(LL.rio)} b={[mp(LL.rio)[0] - 40, mp(LL.rio)[1] + 170]} t={E.L_rg.t - 0.25} text={E.L_rg.text} size={26} out={17.6} />
    <g transform={`translate(${RWY0[0]},${RWY0[1]}) rotate(${Math.atan2(RWY1[1] - RWY0[1], RWY1[0] - RWY0[0]) * 180 / Math.PI})`}><rect x={-10} y={-9} width={Math.hypot(RWY1[0] - RWY0[0], RWY1[1] - RWY0[1]) + 20} height={18} fill="#6b5d48" stroke={INK} strokeWidth={2} />
      {Array.from({ length: 6 }, (_, i) => <line key={i} x1={i * 14} y1={0} x2={i * 14 + 7} y2={0} stroke="#efe6cf" strokeWidth={2} />)}</g>
    {jet(0.07, -60)}{jet(0, 55)}
    {s > 16.68 && s < 17.2 ? <circle cx={mp(LL.rel)[0]} cy={mp(LL.rel)[1]} r={interpolate(s, [16.68, 17.1], [8, 60], clamp)} fill={`rgba(245,236,214,${interpolate(s, [16.68, 17.15], [0.9, 0], clamp)})`} /> : null}
    <MissilePro pts={MISSILE} t={16.72} t2={17.23} />
    {s >= 16.45 && s < 17.4 ? <SvgTape x={mp(LL.rel)[0] - 30} y={mp(LL.rel)[1] - 90} text={E.L_exo.text} t={E.L_exo.t} cps={E.L_exo.cps} size={26} red anchor="end" out={17.25} /> : null}
    <Explosion x={sheff[0]} y={sheff[1] - 8} t={17.23} size={1.1} />
    <FirePro x={sheff[0] + 6} y={sheff[1] - 12} t={17.4} size={0.9} />
    <PenArrow pts={ADV_N} t={21.6} dur={0.55} width={8} color={`rgb(${RGB.blue})`} />
    <PenArrow pts={ADV_S} t={21.7} dur={0.55} width={8} color={`rgb(${RGB.blue})`} />
    <Flag x={mp(LL.stanley)[0] + 14} y={mp(LL.stanley)[1] - 6} kind="ar" size={74} appear={14.6} lower={[21.75, 22.05]} id="cfa" />
    <Flag x={mp(LL.stanley)[0] + 14} y={mp(LL.stanley)[1] - 6} kind="uk" size={74} appear={22.05} raise={[22.07, 22.45]} id="cfu" />
    {s > 21.6 ? <><PulsePro x={mp(LL.stanley)[0]} y={mp(LL.stanley)[1]} t={21.6} r={10} color={`rgb(${RGB.blue})`} />
      <Leader a={mp(LL.stanley)} b={[mp(LL.stanley)[0] + 110, mp(LL.stanley)[1] - 150]} t={E.L_stan.t - 0.25} text={E.L_stan.text} size={26} /></> : null}
  </g>;
};
const Chart: React.FC = () => {
  const pad = 80;
  return <div style={{ position: "absolute", left: MX0, top: MY0, width: MAPW, height: MAPH }}>
    <div style={{ position: "absolute", left: -pad, top: -pad, width: MAPW + 2 * pad, height: MAPH + 2 * pad, background: T.color.paper, transform: "rotate(-0.7deg)", boxShadow: "30px 50px 80px rgba(0,0,0,0.7), 4px 8px 14px rgba(0,0,0,0.5)", overflow: "hidden" }}>
      <div style={{ position: "absolute", inset: 0, backgroundImage: `url(${staticFile("paper_fiber.jpg")})`, backgroundSize: "1400px 1400px", mixBlendMode: "multiply" }} />
      <div style={{ position: "absolute", inset: 0, background: "linear-gradient(100deg, rgba(255,250,236,0.2), rgba(0,0,0,0) 35%, rgba(0,0,0,0) 65%, rgba(40,25,10,0.22))" }} />
      <div style={{ position: "absolute", left: MAPW / 3 + pad, top: 0, width: 3, height: "100%", background: "linear-gradient(90deg, rgba(0,0,0,0.12), rgba(255,255,255,0.15))" }} />
      <div style={{ position: "absolute", left: 0, top: MAPH / 2 + pad, width: "100%", height: 3, background: "linear-gradient(180deg, rgba(0,0,0,0.12), rgba(255,255,255,0.15))" }} />
      <div style={{ position: "absolute", inset: 0, boxShadow: "inset 0 0 90px rgba(90,60,25,0.4)" }} />
    </div>
    <svg width={MAPW} height={MAPH} style={{ position: "absolute", overflow: "hidden" }}>
      <defs><pattern id="mEng" width={9} height={9} patternUnits="userSpaceOnUse"><line x1={0} y1={4.5} x2={9} y2={4.5} stroke="rgba(60,45,28,0.15)" strokeWidth={1.2} /></pattern>
        <pattern id="mHach" width={16} height={16} patternUnits="userSpaceOnUse" patternTransform="rotate(-30)"><line x1={0} y1={8} x2={7} y2={8} stroke="rgba(60,45,28,0.18)" strokeWidth={1.4} /></pattern></defs>
      <rect width={MAPW} height={MAPH} fill={PAPER.ocean} opacity={0.92} /><rect width={MAPW} height={MAPH} fill="url(#mEng)" />
      <path d={M_GRAT} fill="none" stroke="rgba(50,38,24,0.3)" strokeWidth={1.4} />
      {[24, 16, 9].map((o) => <g key={o}><path d={M_LAND} fill="none" stroke="rgba(52,38,22,0.3)" strokeWidth={o * 2 + 1.6} strokeLinejoin="round" /><path d={M_LAND} fill="none" stroke="#c6b897" strokeWidth={o * 2 - 1.6} strokeLinejoin="round" /></g>)}
      <path d={M_LAND} fill={PAPER.land} /><path d={M_LAND} fill="url(#mHach)" />
      <path d={M_LAND} fill="none" stroke="rgba(40,28,16,0.9)" strokeWidth={2.4} strokeLinejoin="round" />
      <SeaShimmer pts={SHIMMER} />
      <CloudShadows w={MAPW} h={MAPH} n={5} speed={55} seed="ch" />
      <ChartLayers />
      <rect x={20} y={20} width={MAPW - 40} height={MAPH - 40} fill="none" stroke={INK} strokeWidth={4} /><rect x={32} y={32} width={MAPW - 64} height={MAPH - 64} fill="none" stroke={INK} strokeWidth={1.5} />
    </svg>
  </div>;
};
const SurrenderStamp: React.FC = () => { const fk = MW(LL.stanley); return <Stamp text="SURRENDER · 14 JUNE 1982" t={22.26} x={fk[0] - 120} y={fk[1] + 250} rot={-7} size={58} />; };

// ---------- blueprint (HMS Sheffield profile) ----------
const HULL = ["M0,110 L1000,92 L930,150 L28,150 L0,110", "M40,150 L930,150"];
const SUPER = ["M180,110 L180,72 L300,72 L300,110", "M300,110 L300,80 L420,80 L420,110", "M420,110 L432,34 L506,34 L512,110 M428,52 L508,52", "M560,110 L560,66 L700,66 L716,110", "M592,66 L600,42 L690,42 L700,66 M610,54 L680,54", "M645,42 L645,-12 M612,-24 L678,-24 L678,-6 L612,-6 Z", "M372,80 L372,14 M356,26 L388,26"];
const DETAIL = ["M260,72 m-18,0 a18,18 0 1,1 36,0", "M650,-6 m0,0", "M784,104 L796,86 L830,86 L840,104 M800,86 L818,70", "M872,100 Q880,78 906,78 L914,100 M906,86 L968,82", "M640,42 m-16,0 a16,16 0 1,1 32,0"];
const Blueprint: React.FC = () => {
  const { s } = useSec(); if (s < 17.95) return null;
  const draw = (arr: string[], t: number, dur: number) => arr.map((d, i) => <PenPath key={d + i} d={d} t={t + i * (dur / arr.length) * 0.6} dur={dur / arr.length * 1.4} width={3} color={INK} />);
  const dimP = interpolate(s, [18.75, 19.2], [0, 1], { ...clamp, easing: EZ.io });
  return <PaperCard x={BP.x} y={BP.y} w={BP.w} h={BP.h} rot={-2.2} t0={18.0} from={[120, -140, -8]}>
    <div style={{ position: "absolute", inset: 0, backgroundImage: "repeating-linear-gradient(0deg, rgba(40,60,90,0.10) 0 1.5px, rgba(0,0,0,0) 1.5px 40px), repeating-linear-gradient(90deg, rgba(40,60,90,0.10) 0 1.5px, rgba(0,0,0,0) 1.5px 40px)" }} />
    <svg width={BP.w} height={BP.h} style={{ position: "absolute" }}>
      <g transform="translate(110,250) scale(1.17)">
        {draw(HULL, 18.05, 0.45)}{draw(SUPER, 18.25, 0.6)}{draw(DETAIL, 18.55, 0.4)}
        {dimP > 0 ? <g opacity={0.85}><line x1={0} y1={185} x2={1000 * dimP} y2={185} stroke={INK} strokeWidth={2} /><line x1={0} y1={172} x2={0} y2={198} stroke={INK} strokeWidth={2} />
          {dimP > 0.98 ? <><line x1={1000} y1={172} x2={1000} y2={198} stroke={INK} strokeWidth={2} /><rect x={440} y={170} width={120} height={30} fill={T.color.paper} /><text x={500} y={194} textAnchor="middle" fontFamily={T.font.mono} fontWeight={700} fontSize={26} fill={INK}>125 M</text></> : null}</g> : null}
        <defs><clipPath id="bpHull"><path d="M0,110 L1000,92 L930,150 L28,150 Z" /><path d="M180,110 L180,72 L300,72 L300,80 L420,80 L432,34 L506,34 L512,80 L560,80 L560,66 L700,66 L716,110 Z" /></clipPath>
          <pattern id="bpDmg" width={10} height={10} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1={0} y1={0} x2={0} y2={10} stroke={T.color.red} strokeWidth={3} /></pattern></defs>
        {s > 19.05 ? <g clipPath="url(#bpHull)"><circle cx={470} cy={118} r={interpolate(s, [19.05, 19.9], [0, 300], { ...clamp, easing: EZ.out })} fill="url(#bpDmg)" opacity={0.55} />
          <circle cx={470} cy={118} r={interpolate(s, [19.05, 19.9], [0, 160], { ...clamp, easing: EZ.out })} fill="rgba(184,38,43,0.25)" /></g> : null}
        {s > 19.1 ? <Wisps x={480} y={60} n={3} height={200} color="60,50,42" width={14} drift={90} seed="bpw" /> : null}
        <PenPath d={wobblyEllipse(470, 118, 96, 58, 5)} t={19.0} dur={0.45} width={5} />
        <PenArrow pts={qPts([300, 260], [360, 230], [440, 160], 20)} t={19.3} dur={0.3} width={5} />
      </g>
      <SvgTape x={40} y={60} text={E.L_bp1.text} t={E.L_bp1.t} cps={E.L_bp1.cps} size={30} />
      <SvgTape x={40} y={112} text={E.L_bp2.text} t={E.L_bp2.t} cps={E.L_bp2.cps} size={24} />
      <SvgTape x={BP.w - 60} y={BP.h - 70} text={E.L_bp3.text} t={E.L_bp3.t} cps={E.L_bp3.cps} size={30} red anchor="end" />
      <g opacity={0.7}><rect x={BP.w - 420} y={36} width={380} height={86} fill="none" stroke={INK} strokeWidth={2} /><line x1={BP.w - 420} y1={72} x2={BP.w - 40} y2={72} stroke={INK} strokeWidth={1.5} />
        <text x={BP.w - 404} y={62} fontFamily={T.font.mono} fontWeight={700} fontSize={20} fill={INK}>GENERAL ARRANGEMENT</text><text x={BP.w - 404} y={104} fontFamily={T.font.mono} fontSize={18} fill={INK}>PROFILE · STARBOARD</text></g>
    </svg>
  </PaperCard>;
};

// ---------- casualties card (icon array) ----------
const CasCard: React.FC = () => {
  const { s } = useSec(); if (s < 22.95) return null;
  const cols = 37, cell = 17, total = 907; const t0 = 23.3, t1 = 24.9;
  const col = (i: number) => i < 649 ? `rgb(${RGB.red})` : i < 904 ? `rgb(${RGB.blue})` : `rgb(${RGB.ochre})`;
  const shown = Math.floor(interpolate(s, [t0, t1], [0, total], { ...clamp, easing: EZ.soft }));
  return <PaperCard x={CAS.x} y={CAS.y} w={CAS.w} h={CAS.h} rot={1.8} t0={23.0} from={[-140, -100, 9]}>
    <svg width={CAS.w} height={CAS.h} style={{ position: "absolute" }}>
      <SvgTape x={50} y={70} text={E.L_cas.text} t={E.L_cas.t} cps={E.L_cas.cps} size={30} />
      <g transform={`translate(${CAS.w - 50 - cols * cell},120)`}>{Array.from({ length: shown }, (_, i) => { const age = (shown - i) / 40; const pop = Math.min(1, age); return <rect key={i} x={(i % cols) * cell + (1 - pop) * 6} y={Math.floor(i / cols) * cell + (1 - pop) * 6} width={12 * pop} height={12 * pop} rx={2} fill={col(i)} opacity={0.9} />; })}</g>
      {[[E.L_lg1, RGB.red, 0], [E.L_lg2, RGB.blue, 1], [E.L_lg3, RGB.ochre, 2]].map(([ev, rgb, i]: any) => s >= ev.t ? <g key={i}><rect x={60} y={560 + i * 72} width={30} height={30} rx={3} fill={`rgb(${rgb})`} /><SvgTape x={106} y={575 + i * 72} text={ev.text} t={ev.t} cps={ev.cps} size={26} /></g> : null)}
    </svg>
    <div style={{ position: "absolute", left: 40, top: 170, width: 470, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 190, color: INK, lineHeight: 1 }}><Roll from={0} to={907} t={E.R_lives.t} t2={E.R_lives.t2} /></div>
    <div style={{ position: "absolute", left: 40, top: 380, width: 470, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 30, letterSpacing: "0.3em", color: INK, opacity: interpolate(s, [24.77, 25.0], [0, 1], clamp) }}>LIVES</div>
  </PaperCard>;
};

// ---------- desk props ----------
const Props: React.FC = () => <svg width={10} height={10} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
  <g transform="translate(-760,-300)"><circle r={118} fill="rgba(0,0,0,0.5)" transform="translate(26,34)" /><circle r={112} fill="#d8cdb4" stroke="#8e826a" strokeWidth={6} /><circle r={88} fill="#2a1a0f" /><ellipse cx={-28} cy={-30} rx={26} ry={12} fill="rgba(255,240,210,0.25)" transform="rotate(-30)" />
    <path d="M108,-20 Q170,-24 170,10 Q170,40 108,34" fill="none" stroke="#d8cdb4" strokeWidth={22} /><Wisps x={0} y={-20} n={3} height={300} width={12} drift={70} seed="mug" /></g>
  <g transform="translate(1100,470)"><circle r={92} fill="rgba(0,0,0,0.45)" transform="translate(18,26)" /><circle r={88} fill="#4a3f33" stroke="#2a2118" strokeWidth={5} /><circle r={62} fill="#2b241d" />
    <rect x={-10} y={-6} width={120} height={14} rx={6} fill="#efe6d4" transform="rotate(-24)" /><rect x={96} y={-6} width={20} height={14} rx={4} fill="#c1683a" transform="rotate(-24)" />
    <circle cx={100} cy={-46} r={5} fill="#ffb060" opacity={0.8} /><Wisps x={100} y={-50} n={2} height={420} width={7} drift={120} seed="cig" color="215,210,200" /></g>
  <g transform="translate(-880,420)"><circle r={150} fill="rgba(0,0,0,0.5)" transform="translate(30,40)" /><circle r={140} fill="#8a6a35" stroke="#3d2b10" strokeWidth={6} /><circle r={100} fill="#a8854a" /><circle r={36} fill="#3d2b10" /></g>
  <g opacity={0.35}><circle cx={-640} cy={-420} r={110} fill="none" stroke="rgba(70,40,15,0.9)" strokeWidth={9} strokeDasharray="420 60 200 30" /><circle cx={-630} cy={-412} r={98} fill="none" stroke="rgba(70,40,15,0.5)" strokeWidth={3} /></g>
  <g transform="translate(2600,1050) rotate(-18)"><rect x={0} y={0} width={620} height={26} rx={4} fill="#5a1f1a" /><polygon points="620,0 700,13 620,26" fill="#d8c29a" /><polygon points="680,9 700,13 680,17" fill="#222" /><rect x={-50} y={0} width={50} height={26} fill="#a89260" /><rect x={8} y={20} width={600} height={10} fill="rgba(0,0,0,0.35)" style={{ filter: "blur(4px)" }} transform="translate(10,18)" /></g>
  <g transform="translate(-300,1180) rotate(4)"><rect x={10} y={16} width={1100} height={70} fill="rgba(0,0,0,0.45)" style={{ filter: "blur(8px)" }} /><rect x={0} y={0} width={1100} height={70} rx={4} fill="#a07f43" />
    {Array.from({ length: 56 }, (_, i) => <line key={i} x1={i * 20} y1={0} x2={i * 20} y2={i % 5 === 0 ? 30 : 16} stroke="#3b2b12" strokeWidth={2} />)}</g>
  <g transform="translate(3780,1700) rotate(30)" fill="none" stroke="#9a9a94" strokeWidth={5}><path d="M0,0 L0,90 Q0,110 20,110 Q40,110 40,90 L40,20 Q40,6 28,6 Q16,6 16,20 L16,80" /></g>
</svg>;

// ---------- foreground (out-of-focus objects nearer the lens) ----------
const FORE: FG[] = [
  { x: -430, y: 170, r: 260, f: 1.7, kind: "disc" },
  { x: 930, y: 330, r: 170, f: 1.8, kind: "ring" },
  { x: BP.x + 430, y: BP.y + 330, r: 150, f: 1.7, kind: "bar", rot: -25 },
  { x: CAS.x - 470, y: CAS.y + 340, r: 170, f: 1.7, kind: "disc", op: 0.9 },
];
// ---------- composition ----------
export const Falklands1982: React.FC = () => {
  const { s } = useSec(); const c = camAt(CAM, s);
  return <AbsoluteFill style={{ background: "#0c0a08" }}>
    <Cam3D keys={CAM} shakes={SHAKES} hand={1} focus={rackFocus(s, 0.05, 1.0, 9)}>
      <ProDesk x0={-3200} y0={-2400} w={9600} h={7200} />
      <LampPools pools={[{ x: CAL.x, y: CAL.y, r: 1100 }, { x: GLB.x, y: GLB.y, r: 1300 }, { x: MAPC.x, y: MAPC.y, r: 1900, a: 0.18 }, { x: BP.x, y: BP.y, r: 1100 }, { x: CAS.x, y: CAS.y, r: 1100 }]} />
      <Props />
      <Chart />
      <SurrenderStamp />
      <Blueprint />
      <CasCard />
      <Calendar />
      <DayTag />
      <svg width={10} height={10} style={{ position: "absolute", left: CAL.x - 470, top: CAL.y - 400, overflow: "visible" }}><SvgTape x={0} y={0} text={E.L_file.text} t={E.L_file.t} cps={E.L_file.cps} size={28} /></svg>
      <Diorama />
      <GlobeObj />
      <Blinds x0={-3200} y0={-2400} w={9600} h={7200} op={0.15} sweep={{ a: 20.6, b: 21.3, dist: 1400, rot: -22 }} />
    </Cam3D>
    <ForeLayer cam={CAM} items={FORE} />
    <DepthOfField amt={Math.max(0, c.tilt - 4) / 4.5} />
    <DayNight a={20.55} b={21.3} cycles={3} />
    <SectionGrade a={23.0} b={25.7} sat={0.5} bright={0.9} />
    <Letterbox a={16.5} b={18.0} h={118} />
    <Fade a={27.6} b={29.3} from={0} to={0.25} />
    <DustBeam />
    <LightGrade />
    <BurnFlash t={14.45} dur={0.45} />
    <BurnFlash t={17.26} dur={0.3} color="255,200,140" />
    <FilmLayer vignette={0.35} />
    <Fade a={0} b={0.35} from={1} to={0} />
    <Fade a={29.35} b={30} from={0} to={1} />
    {HAS_AUDIO ? <Audio src={staticFile("_example-falklands-1982/mix.mp3")} /> : null}
  </AbsoluteFill>;
};
export const DURATION = Math.round(TL.duration * 30);
