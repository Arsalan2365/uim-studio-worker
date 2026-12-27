// World-locked Collage Motion Primitives ported from map-story-collage into Vintage Dossier.
// Every primitive uses ONLY T.font (Libre Baskerville / Courier Prime), T.color (paper/ink/tape),
// and the active theme.accent — render strictly INSIDE <Cam3D> (UNDER <ThemeGrade> & <FilmLayer>).
import React from "react";
import { interpolate, random } from "remotion";
import { T } from "./tokens";
import { clamp, useSec } from "./kit";
import { EZ } from "./pro";
import { Theme } from "./variety";

/** map-story-collage slap(t) curve: 1.10 -> 0.98 -> 1.00 physical paper impact */
export function slapScale(s: number, t0: number, dur = 0.24): number {
  if (s < t0) return 0;
  const p = Math.min(1, Math.max(0, (s - t0) / Math.max(0.08, dur)));
  if (p < 0.55) return interpolate(p, [0, 0.55], [1.14, 0.97], { ...clamp, easing: EZ.out });
  return interpolate(p, [0.55, 1.0], [0.97, 1.0], { ...clamp, easing: EZ.soft });
}

/** Stop-motion paper boil (twos: updates every ~8 frames, subtle ±1.5px / ±0.4°) */
export const SlapBoil: React.FC<{
  t0: number;
  seedKey: string;
  amp?: number;
  rot?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ t0, seedKey, amp = 1.4, rot = 0, children, style }) => {
  const { f, s } = useSec();
  if (s < t0 - 0.02) return null;
  const bucket = Math.floor(f / 8);
  const dx = (random(`${seedKey}x${bucket}`) - 0.5) * 2 * amp;
  const dy = (random(`${seedKey}y${bucket}`) - 0.5) * 2 * amp;
  const dr = (random(`${seedKey}r${bucket}`) - 0.5) * 0.8;
  const sc = slapScale(s, t0, 0.24);
  return (
    <div style={{ transform: `translate(${dx}px, ${dy}px) rotate(${rot + dr}deg) scale(${sc})`, transformOrigin: "50% 50%", ...style }}>
      {children}
    </div>
  );
};

/** Ransom-note letter reveal locked to Vintage Dossier fonts & paper/tape/accent palette */
export const RansomReveal: React.FC<{
  text: string;
  t0: number;
  everySec?: number;
  size?: number;
  seed?: string;
  theme?: Theme;
}> = ({ text, t0, everySec = 0.075, size = 56, seed = "rm", theme }) => {
  const { s, f } = useSec();
  const accent = theme?.accent || T.color.red;
  const bucket = Math.floor(f / 8);
  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
      {Array.from(text).map((ch, i) => {
        if (ch === " ") return <span key={i} style={{ width: Math.round(size * 0.35) }} />;
        const lt = t0 + i * everySec;
        if (s < lt) return null;
        const sc = slapScale(s, lt, 0.18);
        const mode = Math.floor(random(`${seed}m${i}`) * 3);
        const bg = mode === 0 ? T.color.paper : mode === 1 ? T.color.tape : accent;
        const fg = mode === 0 ? T.color.ink : T.color.tapeText;
        const ff = i % 2 === 0 ? T.font.serif : T.font.mono;
        const ang = (random(`${seed}a${i}`) - 0.5) * 8 + (random(`${seed}b${i}${bucket}`) - 0.5) * 0.9;
        return (
          <span
            key={i}
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              minWidth: Math.round(size * 0.78),
              padding: `${Math.round(size * 0.08)}px ${Math.round(size * 0.16)}px`,
              background: bg,
              color: fg,
              fontFamily: ff,
              fontWeight: 700,
              fontSize: size,
              lineHeight: 1.0,
              transform: `rotate(${ang}deg) scale(${sc})`,
              boxShadow: "0 4px 10px rgba(0,0,0,0.42)",
              border: `1.5px solid rgba(29,25,20,0.35)`,
            }}
          >
            {ch}
          </span>
        );
      })}
    </div>
  );
};

/** Physical highlighter paint sweep behind a key phrase (multiply blend, theme accent) */
export const HighlighterSweep: React.FC<{
  t0: number;
  dur?: number;
  theme?: Theme;
  children: React.ReactNode;
}> = ({ t0, dur = 0.45, theme, children }) => {
  const { s } = useSec();
  const p = interpolate(s, [t0, t0 + Math.max(0.12, dur)], [0, 1], { ...clamp, easing: EZ.out });
  const accent = theme?.accent || T.color.red;
  return (
    <span style={{ position: "relative", display: "inline-block", padding: "0 6px" }}>
      <span
        style={{
          position: "absolute",
          left: -2,
          right: -2,
          bottom: 2,
          top: "18%",
          background: accent,
          opacity: 0.34,
          mixBlendMode: "multiply",
          transformOrigin: "0% 50%",
          transform: `scaleX(${p}) skewX(-6deg)`,
          borderRadius: 2,
        }}
      />
      <span style={{ position: "relative" }}>{children}</span>
    </span>
  );
};

/** Hand-drawn SVG marker stroke (circle | cross | underline) with 3-frame jitter boil */
export const MarkerStroke: React.FC<{
  kind: "circle" | "cross" | "underline";
  w: number;
  h: number;
  t0: number;
  dur?: number;
  theme?: Theme;
  strokeWidth?: number;
}> = ({ kind, w, h, t0, dur = 0.42, theme, strokeWidth = 4.5 }) => {
  const { s, f } = useSec();
  if (s < t0) return null;
  const p = interpolate(s, [t0, t0 + Math.max(0.15, dur)], [0, 1], { ...clamp, easing: EZ.out });
  const j = (random(`mk${Math.floor(f / 8)}`) - 0.5) * 2.4;
  const accent = theme?.accent || T.color.red;
  const dash = 1200;
  let d = "";
  if (kind === "circle") {
    d = `M${w * 0.14 + j},${h * 0.5} C${w * 0.1},${h * 0.1} ${w * 0.9},${h * 0.08} ${w * 0.88 - j},${h * 0.52} C${w * 0.88},${h * 0.92} ${w * 0.12},${h * 0.92} ${w * 0.18 + j},${h * 0.45}`;
  } else if (kind === "cross") {
    d = `M${w * 0.18 + j},${h * 0.18} L${w * 0.82 - j},${h * 0.82} M${w * 0.82},${h * 0.18 + j} L${w * 0.18},${h * 0.82 - j}`;
  } else {
    d = `M${w * 0.06},${h * 0.82 + j} Q${w * 0.5},${h * 0.72 - j} ${w * 0.94},${h * 0.84 + j}`;
  }
  return (
    <svg width={w} height={h} style={{ position: "absolute", inset: 0, pointerEvents: "none", overflow: "visible" }}>
      <path
        d={d}
        fill="none"
        stroke={accent}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray={dash}
        strokeDashoffset={dash * (1 - p)}
        opacity={0.86}
      />
    </svg>
  );
};

/** Deckle-edge newspaper clipping card rendered inside the Vintage Dossier desk world */
export const DeckleClipping: React.FC<{
  headline: string;
  sourceLabel?: string;
  body?: string;
  t0: number;
  rot?: number;
  w?: number;
  theme?: Theme;
}> = ({ headline, sourceLabel = "ARCHIVAL DISPATCH", body = "", t0, rot = -2.2, w = 420, theme }) => {
  const { s } = useSec();
  if (s < t0 - 0.04) return null;
  const accent = theme?.accent || T.color.red;
  return (
    <SlapBoil t0={t0} seedKey={`dc_${headline.slice(0, 8)}`} rot={rot} amp={1.2}>
      <div
        style={{
          width: w,
          padding: "20px 24px",
          background: T.color.paper,
          color: T.color.ink,
          border: `1.5px solid rgba(29,25,20,0.45)`,
          boxShadow: "0 14px 28px rgba(0,0,0,0.48), 0 2px 6px rgba(0,0,0,0.4)",
          clipPath: "polygon(0% 1%, 4% 0%, 16% 1.5%, 32% 0%, 54% 1%, 76% 0%, 92% 1.5%, 100% 0.5%, 99% 28%, 100% 62%, 99% 98%, 88% 100%, 64% 98.5%, 42% 100%, 18% 98.5%, 2% 100%, 0.5% 74%, 0% 38%)",
        }}
      >
        <div style={{ fontFamily: T.font.mono, fontSize: 13, letterSpacing: "0.16em", borderBottom: `2px solid ${accent}`, paddingBottom: 6, marginBottom: 10 }}>
          {sourceLabel.toUpperCase()}
        </div>
        <div style={{ fontFamily: T.font.serif, fontWeight: 700, fontSize: 28, lineHeight: 1.18, marginBottom: body ? 10 : 0 }}>
          {headline}
        </div>
        {body ? (
          <div style={{ fontFamily: T.font.mono, fontSize: 15, lineHeight: 1.45, opacity: 0.86 }}>
            {body}
          </div>
        ) : null}
      </div>
    </SlapBoil>
  );
};
