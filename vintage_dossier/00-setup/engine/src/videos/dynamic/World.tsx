import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { geoMercator, geoPath } from "d3-geo";
import { T } from "../../styles/dossier/tokens";
import { BurnFlash, clamp, FilmLayer, PenPath, Pin, Roll, Stamp, StringLine, useSec, wobblyEllipse } from "../../styles/dossier/kit";
import {
  along, Blinds, camAt, Cam3D, CK, DepthOfField, DustBeam, Engrave, EZ, Fade, FlapCell, Flip, flipSeq,
  fixWinding, geoDense, Globe, GlobeCtx, INK, InkHighlight, LampPools, Leader, LightGrade, P2, PaperCard,
  PenArrow, ProDesk, PulsePro, RGB, RoutePro, Shake, SvgTape,
} from "../../styles/dossier/pro";
import { DayNight, FG, ForeLayer, Letterbox, rackFocus, SectionGrade, Wisps } from "../../styles/dossier/anim";
import { BlueprintChart, BrassTableChart, ColdWarRadar, MicrofilmChart, NauticalChart, ReliefChart, SketchChart, StarAtlasChart, ThemeGrade, THEMES, TopographicChart, WarTable, WoodcutChart } from "../../styles/dossier/variety";
import { Diorama, DIO, DioramaSpec } from "./Diorama";
import { HighlighterSweep, SlapBoil } from "../../styles/dossier/collage";
import { KineticInkText, KineticReveal } from "../../styles/dossier/kinetic";
import DEFAULT_SPEC from "./spec.json";
import GEO_DATA from "./geo.json";

export interface RouteStop {
  name: string;
  lon: number;
  lat: number;
}

export interface EvidenceCardSpec {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  rot: number;
  t0: number;
  label: string;
  headline: string;
  stat_from: number;
  stat_to: number;
  stat_unit: string;
  stamp: string;
  red_tape: boolean;
}

export interface FullVintageSpec {
  title: string;
  niche: string;
  theme: string;
  duration: number;
  opener: string;
  subtitle: string;
  chart_style: "sketch" | "relief" | "warTable" | "blueprint" | "nautical" | "topographic" | "starAtlas" | "woodcut" | "radar" | "microfilm" | "brassTable";
  opener_style?: "calendar" | "telegram" | "newspaper" | "casefile" | "ledger" | "postcard" | "blueprint" | "microfiche" | "dossierCover" | "logbook" | "patent" | "radioTranscript" | "expeditionTag" | "courtExhibit";
  desk_tint?: string;
  kinetic_mode?: KineticReveal;
  opener_variant?: string;
  chart_variant?: string;
  date: { year: number; month: number; day: number };
  geo: {
    globe_borders: string[];
    detail: string[];
    box: [number, number, number, number];
    center: [number, number];
    region_label: string;
    route: RouteStop[];
  };
  diorama: DioramaSpec;
  cards: EvidenceCardSpec[];
  pins: { x: number; y: number }[];
  strings: { a: [number, number]; b: [number, number]; t: number; dur: number }[];
  burns: number[];
  shakes: Shake[];
  cam: CK[];
  timing: {
    cal_end: number;
    globe_end: number;
    dio_start: number;
    dio_end: number;
    chart_start: number;
    chart_end: number;
    cards_start: number;
    pullback_start: number;
  };
}

const G = GEO_DATA as any;
const safeFix = (geom: any) => {
  try { return fixWinding(geom); } catch { return geom; }
};

const LAND = {
  type: "FeatureCollection",
  features: (G?.land?.features || []).map((f: any) => ({ ...f, geometry: safeFix(f.geometry) })),
} as any;

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const DIG = "0123456789".split("");
const DAYS = Array.from({ length: 31 }, (_, i) => String(i + 1).padStart(2, "0"));

// World layout coordinates (consistent with _example-falklands-1982 desk world)
const CAL = { x: 0, y: 0 };
const GLB = { x: 1750, y: -40, R: 440 };
const MAPW = 2400;
const MAPH = 1360;
const MAPC = { x: 1050, y: 1780 };
const MX0 = MAPC.x - MAPW / 2;
const MY0 = MAPC.y - MAPH / 2;

const CompassRose: React.FC<{ x: number; y: number; t: number }> = ({ x, y, t }) => {
  const { s } = useSec();
  const p = interpolate(s, [t, t + 0.9], [0, 1], { ...clamp, easing: EZ.over });
  if (p <= 0) return null;
  const pts = Array.from({ length: 16 }, (_, i) => {
    const a = (i / 16) * Math.PI * 2 - Math.PI / 2;
    const r = i % 4 === 0 ? 102 : i % 2 === 0 ? 56 : 36;
    return `${(Math.cos(a) * r).toFixed(1)},${(Math.sin(a) * r).toFixed(1)}`;
  });
  return (
    <g transform={`translate(${x},${y}) rotate(${(1 - p) * -120}) scale(${p})`} opacity={0.85}>
      <circle r={78} fill="none" stroke={INK} strokeWidth={2} />
      <circle r={86} fill="none" stroke={INK} strokeWidth={1} strokeDasharray="2 6" />
      <polygon points={pts.join(" ")} fill="rgba(42,33,24,0.18)" stroke={INK} strokeWidth={2} />
      <polygon points="0,-102 11,-11 0,0 -11,-11" fill={T.color.red} />
      <text y={-114} textAnchor="middle" fontFamily={T.font.serif} fontWeight={700} fontSize={28} fill={INK}>N</text>
    </g>
  );
};

const DeskProps: React.FC = () => (
  <svg width={10} height={10} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
    {/* Coffee mug + rising Wisps */}
    <g transform="translate(-760,-300)">
      <circle r={118} fill="rgba(0,0,0,0.5)" transform="translate(26,34)" />
      <circle r={112} fill="#d8cdb4" stroke="#8e826a" strokeWidth={6} />
      <circle r={88} fill="#2a1a0f" />
      <ellipse cx={-28} cy={-30} rx={26} ry={12} fill="rgba(255,240,210,0.25)" transform="rotate(-30)" />
      <path d="M108,-20 Q170,-24 170,10 Q170,40 108,34" fill="none" stroke="#d8cdb4" strokeWidth={22} />
      <Wisps x={0} y={-20} n={3} height={300} width={12} drift={70} seed="vmug" />
    </g>
    {/* Brass compass */}
    <g transform="translate(-860,420)">
      <circle r={148} fill="rgba(0,0,0,0.5)" transform="translate(30,40)" />
      <circle r={138} fill="#8a6a35" stroke="#3d2b10" strokeWidth={6} />
      <circle r={98} fill="#a8854a" />
      <circle r={34} fill="#3d2b10" />
    </g>
    {/* Coffee ring stain */}
    <g opacity={0.32}>
      <circle cx={-640} cy={-420} r={110} fill="none" stroke="rgba(70,40,15,0.9)" strokeWidth={9} strokeDasharray="420 60 200 30" />
      <circle cx={-630} cy={-412} r={98} fill="none" stroke="rgba(70,40,15,0.5)" strokeWidth={3} />
    </g>
    {/* Red grease pencil */}
    <g transform="translate(2560,1020) rotate(-18)">
      <rect x={0} y={0} width={600} height={26} rx={4} fill="#5a1f1a" />
      <polygon points="600,0 680,13 600,26" fill="#d8c29a" />
      <polygon points="660,9 680,13 660,17" fill="#222" />
      <rect x={-50} y={0} width={50} height={26} fill="#a89260" />
    </g>
    {/* Brass ruler */}
    <g transform="translate(-300,1150) rotate(4)">
      <rect x={10} y={16} width={1100} height={70} fill="rgba(0,0,0,0.45)" style={{ filter: "blur(8px)" }} />
      <rect x={0} y={0} width={1100} height={70} rx={4} fill="#a07f43" />
      {Array.from({ length: 56 }, (_, i) => (
        <line key={i} x1={i * 20} y1={0} x2={i * 20} y2={i % 5 === 0 ? 30 : 16} stroke="#3b2b12" strokeWidth={2} />
      ))}
    </g>
    {/* Paperclip */}
    <g transform="translate(3680,1640) rotate(30)" fill="none" stroke="#9a9a94" strokeWidth={5}>
      <path d="M0,0 L0,90 Q0,110 20,110 Q40,110 40,90 L40,20 Q40,6 28,6 Q16,6 16,20 L16,80" />
    </g>
  </svg>
);

const FlipCalendar: React.FC<{ date: { year: number; month: number; day: number }; opener: string }> = ({ date, opener }) => {
  const { s } = useSec();
  const yrStr = String(Math.max(1, Math.min(2099, date.year || 1900))).padStart(4, "0");
  const mTarget = MONTHS[Math.max(0, Math.min(11, (date.month || 1) - 1))];
  const dTarget = String(Math.max(1, Math.min(31, date.day || 1))).padStart(2, "0");
  const mSeq: Flip[] = React.useMemo(() => flipSeq("JAN", mTarget, 1.35, 10, 0.08, MONTHS, "vm"), [mTarget]);
  const dSeq: Flip[] = React.useMemo(() => flipSeq("01", dTarget, 1.65, 14, 0.07, DAYS, "vd"), [dTarget]);
  const ySeqs: Flip[][] = React.useMemo(
    () => yrStr.split("").map((ch, idx) => flipSeq("0", ch, 1.05 + idx * 0.22, 8 + idx * 2, 0.07, DIG, `vy${idx}`)),
    [yrStr]
  );
  const dot = interpolate(s, [1.95, 2.1], [0, 1], clamp);

  return (
    <div style={{ position: "absolute", left: CAL.x - 470, top: CAL.y - 330, width: 940, height: 640 }}>
      <div style={{ position: "absolute", inset: 0, borderRadius: 34, background: "linear-gradient(160deg,#3a3129 0%,#1c1712 55%,#120e0b 100%)", boxShadow: "40px 60px 70px rgba(0,0,0,0.75), 8px 12px 18px rgba(0,0,0,0.6), inset 0 2px 0 rgba(255,235,200,0.18), inset 0 -4px 10px rgba(0,0,0,0.6)" }} />
      <div style={{ position: "absolute", left: 22, top: 22, right: 22, bottom: 22, borderRadius: 22, background: "#0e0b09", boxShadow: "inset 0 6px 16px rgba(0,0,0,0.9)" }} />
      <div style={{ position: "absolute", left: 50, top: 48, display: "flex", gap: 22 }}>
        <FlapCell seq={mSeq} w={470} h={250} size={170} dur={0.12} />
        <FlapCell seq={dSeq} w={320} h={250} size={170} dur={0.12} />
      </div>
      <div style={{ position: "absolute", left: 50, top: 330, display: "flex", gap: 14 }}>
        {ySeqs.map((q, i) => <FlapCell key={i} seq={q} w={186} h={250} size={170} />)}
        <div style={{ width: 60, height: 250, position: "relative" }}>
          <div style={{ position: "absolute", left: 10, bottom: 24, width: 34, height: 34, borderRadius: "50%", background: T.color.red, transform: `scale(${dot})`, boxShadow: "0 0 18px rgba(184,38,43,0.6)" }} />
        </div>
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 300, borderRadius: "34px 34px 0 0", background: "linear-gradient(180deg, rgba(255,240,210,0.08), rgba(0,0,0,0))", pointerEvents: "none" }} />
      <svg width={940} height={60} style={{ position: "absolute", left: 0, top: -68, overflow: "visible" }}>
        <SvgTape x={0} y={24} text={opener} t={0.25} cps={30} size={28} />
      </svg>
    </div>
  );
};


const AltOpener: React.FC<{ styleName: string; title: string; subtitle: string; opener: string; date: { year: number; month: number; day: number } }> = ({ styleName, title, subtitle, opener, date }) => {
  const { s } = useSec();
  const mName = MONTHS[Math.max(0, Math.min(11, (date.month || 1) - 1))];
  const dStr = String(Math.max(1, Math.min(31, date.day || 1))).padStart(2, "0");
  const yStr = String(Math.max(1, Math.min(2099, date.year || 1900))).padStart(4, "0");
  const dateLine = `${dStr} ${mName} ${yStr}`;

  if (styleName === "telegram") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={980} h={600} rot={-1.4} t0={0.05} tape>
        <svg width={980} height={600} style={{ position: "absolute", inset: 0 }}>
          <rect x={28} y={28} width={924} height={544} fill="none" stroke={INK} strokeWidth={3} strokeDasharray="10 6" />
          <SvgTape x={58} y={78} text={`WESTERN DISPATCH · ${dateLine}`} t={0.2} cps={32} size={26} />
          <SvgTape x={58} y={132} text={opener} t={0.55} cps={34} size={24} red />
          <PenPath d="M58,200 L922,200" t={0.75} dur={0.35} width={3} color={INK} />
          <PenPath d="M58,470 L922,470" t={1.15} dur={0.35} width={2.5} color={INK} />
        </svg>
        <div style={{ position: "absolute", left: 62, top: 232, right: 62, fontFamily: T.font.mono, fontWeight: 700, fontSize: 44, lineHeight: 1.24, letterSpacing: "0.04em", color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 62, bottom: 52, fontFamily: T.font.mono, fontWeight: 700, fontSize: 24, letterSpacing: "0.18em", color: "rgba(42,33,24,0.72)" }}>
          {subtitle} · STOP
        </div>
        <Stamp text="URGENT" t={1.55} x={675} y={425} rot={-9} size={56} />
      </PaperCard>
    );
  }
  if (styleName === "newspaper") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1040} h={640} rot={1.1} t0={0.05} tape>
        <div style={{ position: "absolute", left: 56, top: 44, right: 56, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 34, letterSpacing: "0.24em", color: INK }}>
          THE ARCHIVE CHRONICLE
        </div>
        <div style={{ position: "absolute", left: 56, top: 102, right: 56, borderTop: `4px solid ${INK}`, borderBottom: `2px solid ${INK}`, padding: "8px 0", display: "flex", justifyContent: "space-between", fontFamily: T.font.mono, fontWeight: 700, fontSize: 20, color: INK }}>
          <span>{opener}</span>
          <span>{dateLine}</span>
          <span>EDITION I</span>
        </div>
        <div style={{ position: "absolute", left: 56, top: 185, right: 56, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 58, lineHeight: 1.12, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 90, bottom: 86, right: 90, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 24, letterSpacing: "0.14em", color: "rgba(42,33,24,0.76)" }}>
          {subtitle}
        </div>
        <svg width={1040} height={640} style={{ position: "absolute", inset: 0 }}>
          <PenPath d="M120,492 Q520,480 920,492" t={1.1} dur={0.4} width={5} />
        </svg>
        <Stamp text="REPORTED" t={1.65} x={700} y={470} rot={-7} size={48} />
      </PaperCard>
    );
  }
  if (styleName === "casefile") {
    const lineOp = interpolate(s, [0.4, 1.0], [0, 1], clamp);
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={980} h={620} rot={-0.8} t0={0.05} bg="#d8c8a2" tape>
        <div style={{ position: "absolute", left: 48, top: -44, width: 320, height: 52, background: "#d8c8a2", borderRadius: "10px 10px 0 0", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: INK }}>
          {opener}
        </div>
        <svg width={980} height={620} style={{ position: "absolute", inset: 0 }}>
          <SvgTape x={58} y={84} text={`CASE RECORD · ${dateLine}`} t={0.25} cps={30} size={26} />
          <PenPath d="M58,136 L920,136" t={0.7} dur={0.35} width={3} color={INK} />
          <PenPath d="M58,476 Q490,466 916,478" t={1.2} dur={0.35} width={4} />
        </svg>
        <div style={{ position: "absolute", left: 60, top: 186, right: 60, fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.15, color: INK, opacity: lineOp }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 60, bottom: 56, fontFamily: T.font.mono, fontWeight: 700, fontSize: 24, letterSpacing: "0.16em", color: "rgba(42,33,24,0.75)" }}>
          {subtitle}
        </div>
        <Stamp text="DECLASSIFIED" t={1.45} x={560} y={405} rot={-10} size={50} />
      </PaperCard>
    );
  }
  if (styleName === "ledger") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1000} h={620} rot={-0.6} t0={0.05} bg="#e4d9be" tape>
        <svg width={1000} height={620} style={{ position: "absolute", inset: 0 }}>
          <line x1={120} y1={32} x2={120} y2={588} stroke="rgba(168,48,40,0.45)" strokeWidth={2.5} />
          {[140, 220, 300, 380, 460, 540].map((y) => (
            <line key={y} x1={40} y1={y} x2={960} y2={y} stroke="rgba(68,86,110,0.28)" strokeWidth={1.3} />
          ))}
          <SvgTape x={144} y={76} text={`LEDGER ENTRY · ${dateLine}`} t={0.22} cps={32} size={24} />
        </svg>
        <div style={{ position: "absolute", left: 146, top: 158, right: 60, fontFamily: T.font.serif, fontWeight: 700, fontSize: 52, lineHeight: 1.18, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 146, bottom: 86, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.75)" }}>
          {opener} · {subtitle}
        </div>
        <Stamp text="RECORDED" t={1.5} x={660} y={420} rot={-8} size={50} />
      </PaperCard>
    );
  }
  if (styleName === "postcard") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1020} h={620} rot={1.3} t0={0.05} bg="#eadec4" tape>
        <svg width={1020} height={620} style={{ position: "absolute", inset: 0 }}>
          <line x1={620} y1={70} x2={620} y2={560} stroke={INK} strokeWidth={2} opacity={0.4} />
          <rect x={830} y={46} width={132} height={152} fill="none" stroke={INK} strokeWidth={2.5} strokeDasharray="6 4" />
          <circle cx={785} cy={120} r={46} fill="none" stroke="rgba(168,48,40,0.65)" strokeWidth={2.5} />
          <SvgTape x={58} y={74} text={`AIRMAIL · ${dateLine}`} t={0.2} cps={32} size={24} red />
        </svg>
        <div style={{ position: "absolute", left: 58, top: 165, width: 520, fontFamily: T.font.serif, fontWeight: 700, fontSize: 48, lineHeight: 1.18, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 58, bottom: 64, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.12em", color: "rgba(42,33,24,0.72)" }}>
          {subtitle}
        </div>
        <div style={{ position: "absolute", left: 656, top: 270, right: 54, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, lineHeight: 1.8, color: INK }}>
          <div>TO: ARCHIVE DESK</div>
          <div style={{ borderBottom: `2px solid rgba(42,33,24,0.35)`, marginTop: 12 }}>{opener}</div>
        </div>
        <Stamp text="POSTMARKED" t={1.55} x={650} y={438} rot={-6} size={46} />
      </PaperCard>
    );
  }
  if (styleName === "blueprint") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1020} h={620} rot={-0.7} t0={0.05} bg="#163552" tape>
        <svg width={1020} height={620} style={{ position: "absolute", inset: 0 }}>
          <rect x={28} y={28} width={964} height={564} fill="none" stroke="rgba(235,245,255,0.55)" strokeWidth={2.5} />
          <rect x={28} y={470} width={964} height={122} fill="none" stroke="rgba(235,245,255,0.45)" strokeWidth={2} />
          <line x1={650} y1={470} x2={650} y2={592} stroke="rgba(235,245,255,0.45)" strokeWidth={2} />
        </svg>
        <div style={{ position: "absolute", left: 60, top: 68, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.2em", color: "rgba(220,238,255,0.8)" }}>
          SPECIFICATION · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 60, top: 152, right: 60, fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.15, color: "#eef6ff" }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 60, bottom: 56, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, color: "rgba(220,238,255,0.82)" }}>
          {subtitle}
        </div>
        <div style={{ position: "absolute", left: 678, bottom: 56, fontFamily: T.font.mono, fontWeight: 700, fontSize: 20, color: "#d9b26a" }}>
          {opener}
        </div>
        <Stamp text="APPROVED" t={1.55} x={680} y={365} rot={-9} size={50} />
      </PaperCard>
    );
  }
  if (styleName === "microfiche") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1020} h={600} rot={0.4} t0={0.05} bg="#1d1c19" tape>
        <svg width={1020} height={600} style={{ position: "absolute", inset: 0 }}>
          {Array.from({ length: 12 }, (_, i) => (
            <React.Fragment key={i}>
              <rect x={36 + i * 80} y={18} width={34} height={20} rx={4} fill="rgba(228,220,198,0.28)" />
              <rect x={36 + i * 80} y={562} width={34} height={20} rx={4} fill="rgba(228,220,198,0.28)" />
            </React.Fragment>
          ))}
          <rect x={40} y={62} width={940} height={476} fill="none" stroke="rgba(228,220,198,0.38)" strokeWidth={2} />
        </svg>
        <div style={{ position: "absolute", left: 74, top: 96, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.2em", color: "rgba(228,220,198,0.75)" }}>
          MICROFICHE FRAME · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 74, top: 185, right: 74, fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.16, color: "#efe8d6" }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 74, bottom: 86, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(228,220,198,0.7)" }}>
          {opener} · {subtitle}
        </div>
        <Stamp text="ARCHIVED" t={1.55} x={675} y={405} rot={-8} size={48} />
      </PaperCard>
    );
  }
  if (styleName === "dossierCover") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={980} h={640} rot={-1.0} t0={0.05} bg="#cbb68c" tape>
        <svg width={980} height={640} style={{ position: "absolute", inset: 0 }}>
          <rect x={36} y={36} width={908} height={568} fill="none" stroke={INK} strokeWidth={3} />
          <circle cx={490} cy={92} r={14} fill="#5e3a20" stroke={INK} strokeWidth={2} />
          <circle cx={490} cy={548} r={14} fill="#5e3a20" stroke={INK} strokeWidth={2} />
          <line x1={490} y1={106} x2={490} y2={138} stroke={INK} strokeWidth={2.5} strokeDasharray="5 4" />
        </svg>
        <div style={{ position: "absolute", left: 68, top: 148, right: 68, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 24, letterSpacing: "0.24em", color: INK }}>
          {opener} · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 68, top: 222, right: 68, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 56, lineHeight: 1.14, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 68, bottom: 118, right: 68, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.78)" }}>
          {subtitle}
        </div>
        <Stamp text="TOP SECRET" t={1.5} x={600} y={445} rot={-11} size={50} />
      </PaperCard>
    );
  }
  if (styleName === "logbook") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1000} h={620} rot={0.7} t0={0.05} bg="#e0d3b4" tape>
        <svg width={1000} height={620} style={{ position: "absolute", inset: 0 }}>
          <rect x={30} y={30} width={940} height={560} fill="none" stroke={INK} strokeWidth={3.5} />
          <rect x={42} y={42} width={916} height={536} fill="none" stroke={INK} strokeWidth={1.2} />
          <SvgTape x={68} y={84} text={`EXPEDITION LOG · ${dateLine}`} t={0.22} cps={32} size={24} />
        </svg>
        <div style={{ position: "absolute", left: 68, top: 175, right: 68, fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.16, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 68, bottom: 68, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.75)" }}>
          {opener} · {subtitle}
        </div>
        <Stamp text="LOGGED" t={1.55} x={680} y={425} rot={-7} size={52} />
      </PaperCard>
    );
  }
  if (styleName === "patent") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1020} h={640} rot={-0.5} t0={0.05} bg="#ece2cb" tape>
        <svg width={1020} height={640} style={{ position: "absolute", inset: 0 }}>
          <rect x={32} y={32} width={956} height={576} fill="none" stroke={INK} strokeWidth={4} />
          <rect x={46} y={46} width={928} height={548} fill="none" stroke={INK} strokeWidth={1.4} />
        </svg>
        <div style={{ position: "absolute", left: 70, top: 76, right: 70, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 30, letterSpacing: "0.26em", color: INK }}>
          LETTERS PATENT
        </div>
        <div style={{ position: "absolute", left: 70, top: 132, right: 70, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 20, letterSpacing: "0.18em", color: "rgba(42,33,24,0.72)" }}>
          {opener} · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 76, top: 210, right: 76, textAlign: "center", fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.15, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 76, bottom: 78, right: 76, textAlign: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.74)" }}>
          {subtitle}
        </div>
        <Stamp text="PATENTED" t={1.55} x={685} y={445} rot={-8} size={48} />
      </PaperCard>
    );
  }
  if (styleName === "radioTranscript") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1000} h={610} rot={0.9} t0={0.05} bg="#dfd6c0" tape>
        <div style={{ position: "absolute", left: 0, top: 0, right: 0, height: 64, background: INK, color: "#efe6d0", display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 48px", fontFamily: T.font.mono, fontWeight: 700, fontSize: 20, letterSpacing: "0.18em" }}>
          <span>INTERCEPT TRANSCRIPT</span>
          <span>{dateLine}</span>
        </div>
        <div style={{ position: "absolute", left: 58, top: 108, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, color: "rgba(150,36,28,0.9)" }}>
          {opener}
        </div>
        <div style={{ position: "absolute", left: 58, top: 168, right: 58, fontFamily: T.font.mono, fontWeight: 700, fontSize: 44, lineHeight: 1.25, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 58, bottom: 56, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.12em", color: "rgba(42,33,24,0.75)" }}>
          {subtitle} · END TRANSMISSION
        </div>
        <Stamp text="BROADCAST" t={1.5} x={655} y={415} rot={-9} size={46} />
      </PaperCard>
    );
  }
  if (styleName === "expeditionTag") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={960} h={600} rot={-1.6} t0={0.05} bg="#cfb992" tape>
        <svg width={960} height={600} style={{ position: "absolute", inset: 0 }}>
          <circle cx={90} cy={300} r={24} fill="#1d1814" stroke="#6c4d2e" strokeWidth={8} />
          <rect x={150} y={36} width={774} height={528} fill="none" stroke={INK} strokeWidth={2.5} strokeDasharray="8 6" />
        </svg>
        <div style={{ position: "absolute", left: 186, top: 88, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.2em", color: INK }}>
          SPECIMEN TAG · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 186, top: 168, right: 70, fontFamily: T.font.serif, fontWeight: 700, fontSize: 52, lineHeight: 1.15, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 186, bottom: 72, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.78)" }}>
          {opener} · {subtitle}
        </div>
        <Stamp text="CATALOGUED" t={1.55} x={615} y={418} rot={-8} size={44} />
      </PaperCard>
    );
  }
  if (styleName === "courtExhibit") {
    return (
      <PaperCard x={CAL.x} y={CAL.y} w={1000} h={620} rot={0.5} t0={0.05} bg="#e6dcc3" tape>
        <div style={{ position: "absolute", left: 48, top: -48, width: 280, height: 56, background: "#8e2420", color: "#f6eedc", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: T.font.mono, fontWeight: 700, fontSize: 24, letterSpacing: "0.16em", borderRadius: "6px 6px 0 0" }}>
          EXHIBIT A
        </div>
        <div style={{ position: "absolute", left: 60, top: 68, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.18em", color: INK }}>
          EVIDENCE FILE · {dateLine}
        </div>
        <div style={{ position: "absolute", left: 60, top: 158, right: 60, fontFamily: T.font.serif, fontWeight: 700, fontSize: 54, lineHeight: 1.16, color: INK }}>
          {title}
        </div>
        <div style={{ position: "absolute", left: 60, bottom: 62, fontFamily: T.font.mono, fontWeight: 700, fontSize: 22, letterSpacing: "0.14em", color: "rgba(42,33,24,0.75)" }}>
          {opener} · {subtitle}
        </div>
        <Stamp text="ADMITTED" t={1.5} x={665} y={425} rot={-9} size={50} />
      </PaperCard>
    );
  }
  return <FlipCalendar date={date} opener={opener} />;
};

export const VintageDossierFull: React.FC<{ spec?: FullVintageSpec }> = ({ spec }) => {
  const sp = (spec || (DEFAULT_SPEC as unknown as FullVintageSpec));
  const { s } = useSec();
  const theme = THEMES[sp.theme] || THEMES.classicSepia;
  const tm = sp.timing;
  const dur = Math.max(12, Number(sp.duration) || 30);

  const countryNames = Object.keys(G?.countries || {});
  const borderFeatures = React.useMemo(
    () => countryNames.map((n) => ({ ...G.countries[n], geometry: safeFix(G.countries[n].geometry) })),
    [countryNames.join("|")]
  );
  const detailFeatures = React.useMemo(
    () => Object.keys(G?.detail || {}).map((n) => ({ ...G.detail[n], geometry: safeFix(G.detail[n].geometry) })),
    [Object.keys(G?.detail || {}).join("|")]
  );

  const routeRaw: P2[] = React.useMemo(() => {
    const r = (sp.geo?.route || []).map((st) => [Number(st.lon), Number(st.lat)] as P2);
    if (r.length >= 2) return geoDense(r, 0.015);
    const c = sp.geo?.center || [12.5, 41.9];
    return geoDense([[c[0] - 8, c[1] + 5], [c[0], c[1]]], 0.02);
  }, [sp.geo]);

  const gCenter: P2 = sp.geo?.center || [12.5, 41.9];
  const gBox: [number, number, number, number] = sp.geo?.box || [gCenter[0] - 12, gCenter[1] - 8, gCenter[0] + 12, gCenter[1] + 8];
  const cKeys: CK[] = (sp.cam && sp.cam.length >= 2 ? sp.cam : [{ t: 0, x: 0, y: 0, z: 1.0, tilt: 18 }]) as CK[];
  const c = camAt(cKeys, s);

  // Globe camera motion
  const gLon = interpolate(s, [0, tm.cal_end, tm.globe_end, dur], [gCenter[0] - 25, gCenter[0] - 10, gCenter[0], gCenter[0] + 6], { ...clamp, easing: EZ.io });
  const gLat = interpolate(s, [0, tm.cal_end, tm.globe_end, dur], [Math.max(-60, Math.min(60, gCenter[1] + 14)), gCenter[1] + 6, gCenter[1], gCenter[1] - 4], { ...clamp, easing: EZ.io });
  const gK = s < tm.pullback_start
    ? interpolate(s, [tm.cal_end, tm.cal_end + 1.2, tm.globe_end], [1.0, 1.45, 2.25], { ...clamp, easing: EZ.io })
    : interpolate(s, [tm.pullback_start, dur], [1.3, 1.02], { ...clamp, easing: EZ.soft });

  const routeU = interpolate(s, [tm.cal_end + 1.1, tm.globe_end - 0.6], [0, 1], { ...clamp, easing: EZ.io });
  const chartRouteU = interpolate(s, [tm.chart_start + 0.5, Math.max(tm.chart_start + 1.2, tm.chart_end - 0.8)], [0, 1], { ...clamp, easing: EZ.io });

  // Tactical chart static projection for PenArrow/labels
  const chartFeatures = detailFeatures.length > 0 ? detailFeatures : borderFeatures.slice(0, 6);
  const flatProj = React.useMemo(
    () => geoMercator().fitExtent([[70, 70], [MAPW - 70, MAPH - 70]], {
      type: "MultiPoint",
      coordinates: [[gBox[0], gBox[1]], [gBox[2], gBox[3]]],
    } as any),
    [gBox.join(",")]
  );
  const flatPath = React.useMemo(() => geoPath(flatProj), [flatProj]);
  const chartOverlays = (P: (ll: P2) => P2) => {
    const pts = routeRaw.map(P);
    const first = (sp.geo?.route || [])[0];
    const last = (sp.geo?.route || [])[(sp.geo?.route || []).length - 1];
    return (
      <g>
        {detailFeatures.slice(0, 2).map((f: any, idx: number) => (
          <InkHighlight
            key={idx}
            id={`ch_hl_${idx}`}
            d={flatPath(f) ?? ""}
            t={tm.chart_start + 0.2 + idx * 0.45}
            rgb={idx === 0 ? RGB.red : RGB.blue}
            seed={P(gCenter)}
            reach={460}
            width={3}
            fill={0.28}
          />
        ))}
        <Engrave x={MAPW * 0.14} y={MAPH * 0.18} text={(sp.geo?.region_label || sp.niche).toUpperCase()} t={tm.chart_start + 0.35} size={46} />
        <RoutePro pts={pts} u={chartRouteU} color={`rgb(${RGB.red})`} width={6} />
        {s >= tm.chart_start + 0.65 && pts.length >= 2 ? (
          <PenArrow pts={pts} t={tm.chart_start + 0.65} dur={1.4} width={7} />
        ) : null}
        {first ? <PulsePro x={P([first.lon, first.lat])[0]} y={P([first.lon, first.lat])[1]} t={tm.chart_start + 0.4} r={10} /> : null}
        {last ? <Leader a={P([last.lon, last.lat])} b={[P([last.lon, last.lat])[0] + 150, P([last.lon, last.lat])[1] - 110]} t={tm.chart_start + 1.1} text={last.name.toUpperCase()} size={26} /> : null}
        <CompassRose x={MAPW - 180} y={190} t={tm.chart_start + 0.3} />
        <SvgTape x={70} y={MAPH - 80} text={sp.title.slice(0, 44).toUpperCase()} t={tm.chart_start + 0.5} cps={36} size={28} />
      </g>
    );
  };

  const foreItems: FG[] = [
    { x: -430, y: 170, r: 240, f: 1.7, kind: "disc" },
    { x: 960, y: 310, r: 165, f: 1.8, kind: "ring" },
    { x: MAPC.x + 880, y: MAPC.y + 520, r: 150, f: 1.7, kind: "bar", rot: -22 },
  ];

  const deskW = Math.max(9600, 4200 + (sp.cards?.length || 1) * 1400);
  const pools = [
    { x: CAL.x, y: CAL.y, r: 1100 },
    { x: GLB.x, y: GLB.y, r: 1300 },
    { x: DIO.x, y: DIO.y, r: 1300 },
    { x: MAPC.x, y: MAPC.y, r: 1950, a: 0.18 },
    ...(sp.cards || []).map((cd) => ({ x: cd.x, y: cd.y, r: 950, a: 0.16 })),
  ];

  return (
    <AbsoluteFill style={{ background: "#0c0a08" }}>
      <Cam3D keys={cKeys} shakes={sp.shakes || []} hand={1} focus={rackFocus(s, 0.05, 0.95, 8)}>
        <ProDesk x0={-3200} y0={-2400} w={deskW} h={7600} />
        {(() => {
          const tints: Record<string, string> = { teak: "rgba(92,52,24,0.16)", slate: "rgba(38,54,70,0.18)", olive: "rgba(54,66,42,0.16)", mahogany: "rgba(84,30,22,0.18)", baize: "rgba(28,62,48,0.18)", blueprint: "rgba(22,52,86,0.20)", obsidian: "rgba(18,20,24,0.22)", charcoal: "rgba(42,42,40,0.18)", parchment: "rgba(116,96,62,0.14)", walnut: "rgba(68,42,26,0.18)", cedar: "rgba(98,56,30,0.16)", rosewood: "rgba(82,28,32,0.18)", chestnut: "rgba(90,46,24,0.17)", ashwood: "rgba(72,66,54,0.15)", ebony: "rgba(20,18,18,0.22)", ironbark: "rgba(64,34,26,0.18)", spruce: "rgba(76,58,36,0.15)", oak: "rgba(88,60,30,0.16)", driftwood: "rgba(78,70,58,0.16)", peat: "rgba(48,40,28,0.19)", graphite: "rgba(36,40,46,0.20)", cobalt: "rgba(20,40,68,0.20)", indigo: "rgba(24,32,62,0.20)", teal: "rgba(18,56,62,0.19)", sage: "rgba(48,64,52,0.17)", moss: "rgba(38,54,36,0.18)", ochre: "rgba(104,74,30,0.16)", umber: "rgba(74,48,28,0.18)", sienna: "rgba(96,46,26,0.17)", rust: "rgba(92,38,24,0.18)", crimson: "rgba(78,24,26,0.19)", plum: "rgba(56,30,44,0.19)", brass: "rgba(98,78,34,0.16)", copper: "rgba(98,50,28,0.17)", bronze: "rgba(84,60,30,0.17)", limestone: "rgba(92,82,66,0.14)", basalt: "rgba(34,36,38,0.20)", sand: "rgba(112,92,58,0.14)", vellum: "rgba(108,92,66,0.15)", soot: "rgba(28,26,24,0.21)" };
          const c = sp.desk_tint ? tints[sp.desk_tint] : "";
          return c ? <div style={{ position: "absolute", left: -3200, top: -2400, width: deskW, height: 7600, background: c, mixBlendMode: "color", pointerEvents: "none" }} /> : null;
        })()}
        <LampPools pools={pools} />
        <DeskProps />

        {/* Real d3-geo Tactical Chart rotated via variety.tsx */}
        <div style={{ position: "absolute", left: MX0, top: MY0, width: MAPW, height: MAPH, transform: "rotate(-0.8deg)", boxShadow:String(sp.chart_variant || "").includes("redline") ? "0 0 0 6px rgba(180,35,24,0.45), 30px 44px 60px rgba(0,0,0,0.6)" :  "30px 44px 60px rgba(0,0,0,0.6), filter: String(sp.chart_variant || "").includes("aged") ? "sepia(0.28) contrast(1.06)" : String(sp.chart_variant || "").includes("ink") ? "contrast(1.16) saturate(0.82)" : "none"" }}>
          {sp.chart_style === "relief" ? (
            <ReliefChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_rel">{chartOverlays}</ReliefChart>
          ) : sp.chart_style === "warTable" ? (
            <WarTable w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_war">{chartOverlays}</WarTable>
          ) : sp.chart_style === "blueprint" ? (
            <BlueprintChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_bp">{chartOverlays}</BlueprintChart>
          ) : sp.chart_style === "nautical" ? (
            <NauticalChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_nc">{chartOverlays}</NauticalChart>
          ) : sp.chart_style === "topographic" ? (
            <TopographicChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_tp">{chartOverlays}</TopographicChart>
          ) : sp.chart_style === "starAtlas" ? (
            <StarAtlasChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_sa">{chartOverlays}</StarAtlasChart>
          ) : sp.chart_style === "woodcut" ? (
            <WoodcutChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_wc">{chartOverlays}</WoodcutChart>
          ) : sp.chart_style === "radar" ? (
            <ColdWarRadar w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_rd">{chartOverlays}</ColdWarRadar>
          ) : sp.chart_style === "microfilm" ? (
            <MicrofilmChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_mf">{chartOverlays}</MicrofilmChart>
          ) : sp.chart_style === "brassTable" ? (
            <BrassTableChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_bt">{chartOverlays}</BrassTableChart>
          ) : (
            <SketchChart w={MAPW} h={MAPH} box={gBox} features={chartFeatures} t={tm.chart_start} id="vchart_sk">{chartOverlays}</SketchChart>
          )}
        </div>

        {/* Mechanical Flip Calendar Opener */}
      <div style={{ position: "relative", filter: String(sp.opener_variant || "").includes("aged") ? "sepia(0.28) contrast(1.06)" : String(sp.opener_variant || "").includes("ink") ? "contrast(1.16) saturate(0.82)" : "none" }}>
        <AltOpener styleName={sp.opener_style || "calendar"} title={sp.title} subtitle={sp.subtitle} opener={sp.opener} date={sp.date} />
        {String(sp.opener_variant || "").includes("redline") ? (<div style={{ position: "absolute", left: -460, top: 210, width: 920, height: 8, background: theme.accent || T.color.red, opacity: 0.72, transform: "rotate(-1.2deg)", pointerEvents: "none" }} />) : null}
{String(sp.opener_variant || "").includes("stamp") ? (<div style={{ position: "absolute", left: 160, top: -210, pointerEvents: "none" }}><Stamp text="ARCHIVED" t={0.45} x={0} y={0} rot={-11} size={46} /></div>) : null}</div>
        {/* Living Engraved Diorama */}
        <Diorama spec={sp.diorama} />

        {/* Real d3-geo Orthographic Engraved Globe */}
        <Globe cx={GLB.x} cy={GLB.y} R={GLB.R} lon={gLon} lat={gLat} k={gK} land={LAND} borders={borderFeatures} id="vg1" dim={interpolate(s, [tm.pullback_start, dur], [0, 0.16], clamp)}>
          {(g: GlobeCtx) => {
            const rp = routeRaw.map(g.P);
            const focusCountry = borderFeatures[0];
            const firstStop = (sp.geo?.route || [])[0];
            const lastStop = (sp.geo?.route || [])[(sp.geo?.route || []).length - 1];
            return (
              <g>
                {focusCountry ? (
                  <InkHighlight id="vg_hl0" d={g.path(focusCountry) ?? ""} t={tm.cal_end + 0.25} rgb={RGB.red} seed={g.P(gCenter)} reach={g.R * g.k * 0.52} />
                ) : null}
                {borderFeatures[1] ? (
                  <InkHighlight id="vg_hl1" d={g.path(borderFeatures[1]) ?? ""} t={tm.cal_end + 0.85} rgb={RGB.blue} seed={g.P(gCenter)} reach={g.R * g.k * 0.35} />
                ) : null}
                <RoutePro pts={rp} u={routeU} color={`rgb(${RGB.red})`} width={5} />
                {firstStop && g.vis([firstStop.lon, firstStop.lat]) ? (
                  <PulsePro x={g.P([firstStop.lon, firstStop.lat])[0]} y={g.P([firstStop.lon, firstStop.lat])[1]} t={tm.cal_end + 0.55} r={9} />
                ) : null}
                {lastStop && g.vis([lastStop.lon, lastStop.lat]) ? (
                  <Leader
                    a={g.P([lastStop.lon, lastStop.lat])}
                    b={[g.P([lastStop.lon, lastStop.lat])[0] + 150, g.P([lastStop.lon, lastStop.lat])[1] - 120]}
                    t={tm.cal_end + 1.0}
                    text={lastStop.name.toUpperCase()}
                    size={26}
                  />
                ) : null}
                <Engrave x={g.P(gCenter)[0]} y={g.P(gCenter)[1] + 90} text={(sp.geo?.region_label || sp.niche).toUpperCase()} t={tm.cal_end + 0.6} size={42} italic />
                {s >= tm.pullback_start && g.vis(gCenter) ? (
                  <PenPath d={wobblyEllipse(g.P(gCenter)[0], g.P(gCenter)[1], 56, 40, 3)} t={tm.pullback_start + 0.4} dur={0.55} width={4.5} />
                ) : null}
              </g>
            );
          }}
        </Globe>

        {/* Evidence Paper Cards + Strings + Pins + Rolling Stats + Stamps */}
        {(sp.strings || []).map((st, idx) => (
          <StringLine key={idx} a={st.a} b={st.b} t={st.t} dur={st.dur} />
        ))}
        {(sp.cards || []).map((cd) => (
          <React.Fragment key={cd.id}>
            <PaperCard x={cd.x} y={cd.y} w={cd.w} h={cd.h} rot={cd.rot} t0={cd.t0}>
              <div style={{ position: "absolute", left: 56, top: 76, right: 56, fontFamily: T.font.serif, fontWeight: 700, fontSize: 48, lineHeight: 1.16, color: INK }}>
                <KineticInkText text={cd.headline} t0={cd.t0 + 0.12} dur={0.55} mode={(sp.kinetic_mode as KineticReveal) || "ink_settle"} variant="serif" size={48} theme={theme} />
              </div>
              <SlapBoil t0={cd.t0 + 0.4} seedKey={cd.id} amp={1.2}>
                {cd.stat_to > 0 ? (
                <div style={{ position: "absolute", left: 56, bottom: 72, display: "flex", alignItems: "baseline", gap: 18 }}>
                  <div style={{ fontFamily: T.font.serif, fontWeight: 700, fontSize: 112, lineHeight: 1, color: T.color.red }}>
                    <Roll from={cd.stat_from} to={cd.stat_to} t={cd.t0 + 0.45} t2={cd.t0 + 1.55} />
                  </div>
                  <div style={{ fontFamily: T.font.mono, fontWeight: 700, fontSize: 28, letterSpacing: "0.14em", color: INK }}>
                    <HighlighterSweep t0={cd.t0 + 0.75} dur={0.4} theme={theme}>{cd.stat_unit}</HighlighterSweep>
                  </div>
                </div>
              ) : null}
              </SlapBoil>
              <svg width={cd.w} height={cd.h} style={{ position: "absolute", inset: 0, overflow: "visible" }}>
                <SvgTape x={52} y={42} text={cd.label} t={cd.t0 + 0.25} cps={30} size={26} red={cd.red_tape} />
                <PenPath d={`M54,${cd.h - 46} Q${cd.w * 0.5},${cd.h - 56} ${cd.w - 58},${cd.h - 44}`} t={cd.t0 + 0.85} dur={0.4} width={4} />
              </svg>
              {cd.stamp ? (
                <SlapBoil t0={cd.t0 + 1.48} seedKey={`${cd.id}-st`} amp={1.0}>
                  <Stamp text={cd.stamp} t={cd.t0 + 1.5} x={cd.w - 250} y={cd.h - 135} rot={-8} size={52} />
                </SlapBoil>
              ) : null}
            </PaperCard>
            <Pin x={cd.x} y={cd.y - cd.h / 2 + 28} />
          </React.Fragment>
        ))}

        <Blinds x0={-3200} y0={-2400} w={deskW} h={7600} op={0.15} sweep={{ a: tm.chart_start, b: tm.chart_start + 1.1, dist: 1400, rot: -22 }} />
      </Cam3D>

      <ForeLayer cam={cKeys} items={foreItems} />
      <DepthOfField amt={Math.max(0, c.tilt - 4) / 4.5} />
      <DayNight a={tm.dio_start} b={tm.dio_end} cycles={2} depth={0.32} />
      <SectionGrade a={tm.cards_start} b={tm.pullback_start} sat={0.62} bright={0.94} />
      <Letterbox a={tm.chart_start + 0.4} b={tm.chart_end - 0.3} h={108} />
      <DustBeam />
      <LightGrade />
      <ThemeGrade theme={theme} />
      {(sp.burns || []).map((bt, idx) => (
        <BurnFlash key={idx} t={bt} dur={0.4} />
      ))}
      <FilmLayer vignette={0.36} />
      <Fade a={0} b={0.35} from={1} to={0} />
      <Fade a={Math.max(0.5, dur - 0.65)} b={dur} from={0} to={1} />
    </AbsoluteFill>
  );
};
