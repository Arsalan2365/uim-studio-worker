import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { T } from "../../styles/dossier/tokens";
import { BurnFlash, clamp, FilmLayer, PenPath, Pin, Roll, Stamp, StringLine, useSec, wobblyEllipse } from "../../styles/dossier/kit";
import { Blinds, Cam3D, CK, DepthOfField, DustBeam, Fade, LampPools, LightGrade, PaperCard, ProDesk, SvgTape } from "../../styles/dossier/pro";
import { THEMES, ThemeGrade } from "../../styles/dossier/variety";
import DEFAULT_SPEC from "./spec.json";

export type CardSpec = {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  rot: number;
  t0: number;
  label: string;
  headline: string;
  stat_from?: number;
  stat_to?: number;
  stat_unit?: string;
  stamp?: string;
  red_tape?: boolean;
};

export type DynamicSpec = {
  title: string;
  niche: string;
  theme: string;
  duration: number;
  opener: string;
  subtitle: string;
  cards: CardSpec[];
  pins: { x: number; y: number }[];
  strings: { a: [number, number]; b: [number, number]; t: number; dur: number }[];
  burns: number[];
  cam: CK[];
};

export const DossierDynamic: React.FC<{ spec?: DynamicSpec }> = ({ spec }) => {
  const S: DynamicSpec = (spec && Array.isArray(spec.cards) ? spec : (DEFAULT_SPEC as unknown as DynamicSpec));
  const { s } = useSec();
  const theme = THEMES[S.theme] || THEMES.classicSepia;
  const dur = Math.max(5, Number(S.duration || 30));

  const pools = [
    { x: 0, y: 0, r: 950, a: 0.34 },
    ...S.cards.map((c) => ({ x: c.x, y: c.y, r: 860, a: 0.30 })),
  ];

  // Subtle tilt-based depth of field
  const dofAmt = interpolate(s, [0, 3, dur - 3, dur], [4.5, 1.8, 1.8, 4.0], clamp);

  return (
    <AbsoluteFill style={{ backgroundColor: `rgb(${theme.deskDark})`, overflow: "hidden" }}>
      <Cam3D keys={S.cam} hand={1} maxBlur={6} focus={0}>
        <ProDesk x0={-2200} y0={-1600} w={Math.max(7600, S.cards.length * 1450 + 4800)} h={4200} />
        <LampPools pools={pools} />
        <Blinds x0={-2200} y0={-1600} w={Math.max(7600, S.cards.length * 1450 + 4800)} h={4200} angle={-22} op={0.18} />

        {/* Opener dossier card at origin */}
        <PaperCard x={-480} y={-270} w={960} h={540} rot={-1.8} t0={0.05} tape bg="#e8dfd0">
          <div style={{ padding: "54px 58px", height: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", justifyContent: "center" }}>
            <div style={{ fontFamily: T.font.mono, fontSize: 22, letterSpacing: "0.14em", color: theme.accent, fontWeight: 700, marginBottom: 18 }}>
              {S.opener}
            </div>
            <div style={{ fontFamily: T.font.serif, fontSize: 58, lineHeight: 1.08, color: "#1d1814", fontWeight: 700 }}>
              {S.title}
            </div>
            <div style={{ width: 120, height: 5, backgroundColor: theme.accent, marginTop: 26, marginBottom: 22 }} />
            <div style={{ fontFamily: T.font.mono, fontSize: 24, letterSpacing: "0.08em", color: "#3d332a", fontWeight: 700 }}>
              {S.subtitle}
            </div>
          </div>
          <svg width={960} height={540} style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none" }}>
            <SvgTape x={58} y={456} text={`ARCHIVE · ${S.niche.toUpperCase()}`} t={0.4} cps={32} size={20} red anchor="start" />
          </svg>
        </PaperCard>

        {/* Red strings linking evidence cards */}
        {S.strings.map((st, idx) => (
          <StringLine key={`str-${idx}`} a={st.a} b={st.b} t={st.t} dur={st.dur} sag={65} />
        ))}

        {/* Dynamic evidence cards across the continuous desk */}
        {S.cards.map((c, idx) => {
          const hasStat = typeof c.stat_to === "number" && c.stat_to > 0;
          return (
            <PaperCard key={c.id || `card-${idx}`} x={c.x - c.w / 2} y={c.y - c.h / 2} w={c.w} h={c.h} rot={c.rot} t0={c.t0} tape bg="#ebe3d3">
              <div style={{ padding: "48px 54px", height: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
                <div>
                  <div style={{ fontFamily: T.font.mono, fontSize: 21, letterSpacing: "0.12em", color: theme.accent, fontWeight: 700, marginBottom: 14 }}>
                    {c.label}
                  </div>
                  <div style={{ fontFamily: T.font.serif, fontSize: 44, lineHeight: 1.14, color: "#1c1612", fontWeight: 700, maxWidth: "92%" }}>
                    {c.headline}
                  </div>
                </div>
                {hasStat ? (
                  <div style={{ display: "flex", alignItems: "baseline", gap: 18 }}>
                    <div style={{ fontFamily: T.font.serif, fontSize: 124, lineHeight: 1, color: "#1b1410", fontWeight: 700 }}>
                      <Roll from={c.stat_from || 0} to={c.stat_to || 0} t={c.t0 + 0.6} t2={c.t0 + 2.1} />
                    </div>
                    <div style={{ fontFamily: T.font.mono, fontSize: 28, letterSpacing: "0.1em", color: theme.accent, fontWeight: 700 }}>
                      {c.stat_unit || ""}
                    </div>
                  </div>
                ) : (
                  <div style={{ height: 6, width: 180, backgroundColor: theme.accent, opacity: 0.85 }} />
                )}
              </div>

              <svg width={c.w} height={c.h} style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none" }}>
                <PenPath d={wobblyEllipse(c.w - 170, c.h - 110, 120, 48)} t={c.t0 + 1.4} dur={0.55} color={theme.accent} width={4} />
                <SvgTape x={54} y={c.h - 36} text={c.label.slice(0, 34)} t={c.t0 + 0.35} cps={30} size={18} red={!!c.red_tape} anchor="start" />
              </svg>

              {c.stamp ? (
                <Stamp text={c.stamp} t={c.t0 + 1.9} x={c.w - 250} y={76} rot={-9} size={46} />
              ) : null}
            </PaperCard>
          );
        })}

        {/* Brass/red map pins */}
        {S.pins.map((p, i) => (
          <Pin key={`pin-${i}`} x={p.x} y={p.y} />
        ))}
      </Cam3D>

      <DepthOfField amt={dofAmt} />
      <DustBeam n={24} op={0.7} />
      <LightGrade v={0.82} />
      <ThemeGrade theme={theme} />
      {S.burns.map((bt, idx) => (
        <BurnFlash key={`burn-${idx}`} t={bt} dur={0.35} />
      ))}
      <FilmLayer vignette={0.42} />
      <Fade a={0} b={0.45} from={1} to={0} />
      <Fade a={dur - 0.8} b={dur} from={0} to={1} />
    </AbsoluteFill>
  );
};
