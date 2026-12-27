// World-locked kinetic text helpers for Vintage Dossier.
// Always render INSIDE <Cam3D> (UNDER <ThemeGrade> and <FilmLayer>) so every kinetic text
// inherits the exact paper grain, tint, flicker, dust, and vignette of the world.
import React from "react";
import { interpolate } from "remotion";
import { T } from "./tokens";
import { clamp, useSec } from "./kit";
import { EZ } from "./pro";
import { Theme } from "./variety";

export type KineticReveal = "redaction_wipe" | "typewriter" | "ink_settle";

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
  const { s } = useSec();
  if (s < t0 - 0.05) return null;
  const p = interpolate(s, [t0, t0 + Math.max(0.15, dur)], [0, 1], { ...clamp, easing: EZ.out });
  const color = accent ? (theme?.accent || T.color.red) : T.color.ink;
  const fontFamily = variant === "mono" ? T.font.mono : T.font.serif;

  if (mode === "typewriter") {
    const shown = text.slice(0, Math.max(1, Math.round(text.length * p)));
    return (
      <span style={{ fontFamily, fontWeight: 700, fontSize: size, color, letterSpacing: "0.06em", mixBlendMode: "multiply", ...style }}>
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
