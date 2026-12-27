// World-locked kinetic text helpers for Vintage Dossier (12 distinct reveals).
// Always render INSIDE <Cam3D> (UNDER <ThemeGrade> and <FilmLayer>) so every kinetic text
// inherits the exact paper grain, tint, flicker, dust, and vignette of the world.
import React from "react";
import { interpolate, random } from "remotion";
import { T } from "./tokens";
import { clamp, useSec } from "./kit";
import { EZ } from "./pro";
import { Theme } from "./variety";
import { HighlighterSweep, MarkerStroke, RansomReveal, slapScale } from "./collage";

export type KineticReveal =
  | "redaction_wipe"
  | "typewriter"
  | "ink_settle"
  | "slap_pop"
  | "stamp_drop"
  | "highlighter_sweep"
  | "ransom_cut"
  | "vertical_roll"
  | "ledger_slide"
  | "flicker_type"
  | "pencil_underline"
  | "boil_cutout";

export const KINETIC_MODES: KineticReveal[] = [
  "redaction_wipe",
  "typewriter",
  "ink_settle",
  "slap_pop",
  "stamp_drop",
  "highlighter_sweep",
  "ransom_cut",
  "vertical_roll",
  "ledger_slide",
  "flicker_type",
  "pencil_underline",
  "boil_cutout",
];

/** Ink-on-paper kinetic heading/callout locked strictly to T.font + T.color + active theme.accent. */
export const KineticInkText: React.FC<{
  text: string;
  t0: number;
  dur?: number;
  mode?: KineticReveal;
  variant?: "serif" | "mono";
  size?: number;
  accent?: boolean;
  theme?: Theme;
  style?: React.CSSProperties;
}> = ({ text, t0, dur = 0.55, mode = "ink_settle", variant = "serif", size = 44, accent = false, theme, style }) => {
  const { s, f } = useSec();
  if (s < t0 - 0.05) return null;
  const p = interpolate(s, [t0, t0 + Math.max(0.15, dur)], [0, 1], { ...clamp, easing: EZ.out });
  const color = accent ? (theme?.accent || T.color.red) : T.color.ink;
  const fontFamily = variant === "mono" ? T.font.mono : T.font.serif;

  if (mode === "ransom_cut") {
    return <RansomReveal text={text} t0={t0} size={Math.round(size * 0.9)} theme={theme} />;
  }
  if (mode === "highlighter_sweep") {
    return (
      <HighlighterSweep t0={t0} dur={dur} theme={theme}>
        <span style={{ fontFamily, fontWeight: 700, fontSize: size, color, ...style }}>{text}</span>
      </HighlighterSweep>
    );
  }
  if (mode === "pencil_underline") {
    return (
      <span style={{ position: "relative", display: "inline-block", fontFamily, fontWeight: 700, fontSize: size, color, ...style }}>
        <span>{text}</span>
        <MarkerStroke kind="underline" w={Math.max(120, Math.round(text.length * size * 0.56))} h={Math.round(size * 1.15)} t0={t0 + 0.08} dur={dur} theme={theme} />
      </span>
    );
  }
  if (mode === "typewriter" || mode === "flicker_type") {
    const shown = text.slice(0, Math.max(1, Math.round(text.length * p)));
    const flick = mode === "flicker_type" ? 0.85 + random(`fk${f}`) * 0.15 : 1;
    return (
      <span style={{ fontFamily, fontWeight: 700, fontSize: size, color, letterSpacing: "0.06em", opacity: flick, mixBlendMode: "multiply", ...style }}>
        {shown}
      </span>
    );
  }
  if (mode === "redaction_wipe") {
    const barRight = `${(1 - p) * 100}%`;
    return (
      <span style={{ position: "relative", display: "inline-block", fontFamily, fontWeight: 700, fontSize: size, color, ...style }}>
        <span style={{ clipPath: `inset(0 ${barRight} 0 0)` }}>{text}</span>
        {p < 0.99 ? (
          <span
            style={{
              position: "absolute",
              inset: "2px -4px",
              background: T.color.tape,
              transformOrigin: "100% 50%",
              transform: `scaleX(${1 - p})`,
            }}
          />
        ) : null}
      </span>
    );
  }
  if (mode === "slap_pop" || mode === "stamp_drop" || mode === "boil_cutout") {
    const sc = mode === "stamp_drop" ? interpolate(p, [0, 0.7, 1], [1.45, 0.96, 1], { ...clamp, easing: EZ.out }) : slapScale(s, t0, Math.min(0.28, dur));
    const bucket = Math.floor(f / 8);
    const jx = mode === "boil_cutout" ? (random(`bcx${bucket}`) - 0.5) * 2.6 : 0;
    const jy = mode === "boil_cutout" ? (random(`bcy${bucket}`) - 0.5) * 2.6 : 0;
    return (
      <span
        style={{
          display: "inline-block",
          fontFamily,
          fontWeight: 700,
          fontSize: size,
          color,
          opacity: Math.min(1, p * 1.4),
          transform: `translate(${jx}px, ${jy}px) scale(${sc}) rotate(${mode === "stamp_drop" ? -3 : 0}deg)`,
          mixBlendMode: "multiply",
          ...style,
        }}
      >
        {text}
      </span>
    );
  }
  if (mode === "ledger_slide") {
    const dx = (1 - p) * -32;
    return (
      <span style={{ display: "inline-block", fontFamily, fontWeight: 700, fontSize: size, color, opacity: p, transform: `translateX(${dx}px)`, mixBlendMode: "multiply", ...style }}>
        {text}
      </span>
    );
  }
  if (mode === "vertical_roll") {
    return (
      <span style={{ display: "inline-block", overflow: "hidden", verticalAlign: "bottom" }}>
        <span style={{ display: "inline-block", fontFamily, fontWeight: 700, fontSize: size, color, transform: `translateY(${(1 - p) * 100}%)`, mixBlendMode: "multiply", ...style }}>
          {text}
        </span>
      </span>
    );
  }

  const dy = (1 - p) * 12;
  const blur = (1 - p) * 2.2;
  return (
    <span
      style={{
        display: "inline-block",
        fontFamily,
        fontWeight: 700,
        fontSize: size,
        color,
        opacity: Math.min(1, p * 1.15),
        transform: `translateY(${dy}px)`,
        filter: blur > 0.1 ? `blur(${blur}px)` : "none",
        mixBlendMode: "multiply",
        ...style,
      }}
    >
      {text}
    </span>
  );
};

/** Physical redaction/paper tape label for kinetic callouts (never floating digital vector chrome). */
export const KineticTapeBadge: React.FC<{
  text: string;
  t0: number;
  dur?: number;
  accent?: boolean;
  theme?: Theme;
  rot?: number;
  size?: number;
}> = ({ text, t0, dur = 0.4, accent = false, theme, rot = -0.8, size = 24 }) => {
  const { s } = useSec();
  if (s < t0 - 0.05) return null;
  const p = interpolate(s, [t0, t0 + Math.max(0.12, dur)], [0, 1], { ...clamp, easing: EZ.out });
  const bg = accent ? (theme?.accent || T.color.red) : T.color.tape;
  return (
    <div
      style={{
        display: "inline-block",
        padding: "8px 16px",
        background: bg,
        color: T.color.tapeText,
        fontFamily: T.font.mono,
        fontWeight: 700,
        fontSize: size,
        letterSpacing: "0.14em",
        transform: `rotate(${rot}deg) translateY(${(1 - p) * 8}px) scale(${0.96 + p * 0.04})`,
        opacity: p,
        boxShadow: "0 4px 10px rgba(0,0,0,0.42)",
        clipPath: `inset(0 ${(1 - p) * 100}% 0 0)`,
      }}
    >
      {text.toUpperCase()}
    </div>
  );
};
