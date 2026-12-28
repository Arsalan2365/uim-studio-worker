import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export const V2_POC_FPS = 30;
export const V2_POC_SCENE_FRAMES = {
  s01: 954,
  s02: 872,
  s03: 823,
} as const;
export const V2_POC_TOTAL_FRAMES =
  V2_POC_SCENE_FRAMES.s01 + V2_POC_SCENE_FRAMES.s02 + V2_POC_SCENE_FRAMES.s03;

interface PhraseCue {
  startPct: number;
  endPct: number;
  text: string;
}

const S01_PHRASES: PhraseCue[] = [
  { startPct: 0.0, endPct: 0.16, text: "At dawn on May twenty-ninth, fourteen fifty-three," },
  { startPct: 0.16, endPct: 0.34, text: "a thousand years of Roman history had less than two hours left to live." },
  { startPct: 0.34, endPct: 0.52, text: "Behind a triple line of stone that had broken twenty-two invading armies" },
  { startPct: 0.52, endPct: 0.68, text: "stood fewer than eight thousand exhausted defenders." },
  { startPct: 0.68, endPct: 0.85, text: "Outside in the mist waited an Ottoman empire armed with the largest bronze cannon Europe had ever seen." },
  { startPct: 0.85, endPct: 1.0, text: "For the final time, the ancient city of Constantinople braced for sunrise." },
];

const S02_PHRASES: PhraseCue[] = [
  { startPct: 0.0, endPct: 0.16, text: "This is not simply the story of a medieval city falling." },
  { startPct: 0.16, endPct: 0.36, text: "It is the story of how a rejected weapon designer, an impossible overland engineering gamble," },
  { startPct: 0.36, endPct: 0.55, text: "and a single collapsing line permanently rewired the map between Europe and Asia." },
  { startPct: 0.55, endPct: 0.74, text: "Fifty-three days of siege shattered a thousand-year border," },
  { startPct: 0.74, endPct: 0.88, text: "closed old imperial crossroads, and pushed rival kingdoms westward across open oceans." },
  { startPct: 0.88, endPct: 1.0, text: "Every decision came down to geometry, bronze, and nerve." },
];

const S03_PHRASES: PhraseCue[] = [
  { startPct: 0.0, endPct: 0.16, text: "To understand why Constantinople survived a full millennium," },
  { startPct: 0.16, endPct: 0.29, text: "look closely at the shape of the ground." },
  { startPct: 0.29, endPct: 0.48, text: "Built on a jagged triangular peninsula, two entire sides were armored by deep water and fierce coastal currents —" },
  { startPct: 0.48, endPct: 0.66, text: "the Sea of Marmara to the south, and the sheltered inlet called the Golden Horn to the north." },
  { startPct: 0.66, endPct: 0.82, text: "Only one western flank touched dry land, sealed by the mighty Theodosian Walls:" },
  { startPct: 0.82, endPct: 1.0, text: "a deep moat, an outer parapet, and massive inner towers." },
];

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

const FilmVignette: React.FC = () => (
  <AbsoluteFill
    style={{
      pointerEvents: "none",
      background:
        "radial-gradient(ellipse at 50% 48%, rgba(8,12,18,0) 48%, rgba(6,9,14,0.48) 84%, rgba(4,6,10,0.78) 100%)",
    }}
  />
);

const SubtleFilmGrain: React.FC<{ frame: number }> = ({ frame }) => {
  const ox = (frame * 37) % 120;
  const oy = (frame * 53) % 120;
  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: 0.045,
        backgroundImage:
          "repeating-radial-gradient(circle at 17% 32%, rgba(255,248,230,0.9) 0, rgba(255,248,230,0) 1.6px)",
        backgroundSize: "120px 120px",
        backgroundPosition: `${ox}px ${oy}px`,
        mixBlendMode: "screen",
      }}
    />
  );
};

const DisclosureBadge: React.FC<{ label: string }> = ({ label }) => (
  <div
    style={{
      position: "absolute",
      top: 28,
      right: 32,
      padding: "7px 14px",
      borderRadius: 4,
      backgroundColor: "rgba(9, 13, 20, 0.78)",
      border: "1px solid rgba(218, 178, 108, 0.45)",
      color: "#ebd4a6",
      fontFamily: "Liberation Mono, monospace",
      fontSize: 13,
      letterSpacing: 1.5,
      fontWeight: 700,
      textTransform: "uppercase",
    }}
  >
    {label}
  </div>
);

const PhraseCaptionBar: React.FC<{ phrases: PhraseCue[]; durationInFrames: number }> = ({
  phrases,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const p = clamp01(frame / Math.max(1, durationInFrames));
  const active =
    phrases.find((c) => p >= c.startPct && p < c.endPct) ?? phrases[phrases.length - 1];
  const localSpan = Math.max(0.01, active.endPct - active.startPct);
  const localP = clamp01((p - active.startPct) / localSpan);
  const fadeIn = interpolate(localP, [0, 0.09], [0, 1], { extrapolateRight: "clamp" });
  const fadeOut = interpolate(localP, [0.91, 1], [1, 0], { extrapolateLeft: "clamp" });
  const opacity = Math.min(fadeIn, fadeOut);
  const liftY = interpolate(localP, [0, 0.12], [10, 0], { extrapolateRight: "clamp" });

  return (
    <div
      style={{
        position: "absolute",
        bottom: 42,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        padding: "0 120px",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          opacity,
          transform: `translateY(${liftY}px)`,
          maxWidth: 1260,
          padding: "12px 26px",
          borderRadius: 6,
          backgroundColor: "rgba(8, 11, 17, 0.74)",
          border: "1px solid rgba(255, 255, 255, 0.08)",
          color: "#f4efe4",
          fontFamily: "Liberation Sans, sans-serif",
          fontSize: 28,
          fontWeight: 500,
          lineHeight: 1.32,
          textAlign: "center",
          textShadow: "0 2px 10px rgba(0,0,0,0.85)",
          boxShadow: "0 10px 28px rgba(0,0,0,0.45)",
        }}
      >
        {active.text}
      </div>
    </div>
  );
};

const DriftingMistBand: React.FC<{ frame: number; speed: number; top: number; opacity: number }> = ({
  frame,
  speed,
  top,
  opacity,
}) => {
  const tx = ((frame * speed) % 640) - 320;
  return (
    <div
      style={{
        position: "absolute",
        left: -320,
        right: -320,
        top,
        height: 290,
        opacity,
        transform: `translateX(${tx}px)`,
        background:
          "radial-gradient(ellipse 40% 55% at 25% 50%, rgba(205,216,230,0.38) 0%, rgba(205,216,230,0) 70%), radial-gradient(ellipse 45% 60% at 72% 46%, rgba(218,224,234,0.34) 0%, rgba(218,224,234,0) 72%)",
        filter: "blur(26px)",
        pointerEvents: "none",
      }}
    />
  );
};

const EmberDrift: React.FC<{ frame: number; count?: number }> = ({ frame, count = 16 }) => (
  <AbsoluteFill style={{ pointerEvents: "none" }}>
    {Array.from({ length: count }).map((_, i) => {
      const seed = i * 97.3;
      const x = (seed * 19 + frame * (0.28 + (i % 5) * 0.08)) % 1920;
      const y = 1040 - ((seed * 13 + frame * (0.55 + (i % 4) * 0.16)) % 920);
      const pulse = 0.25 + 0.45 * Math.sin(frame * 0.09 + i * 1.7);
      const size = 2.5 + (i % 3) * 1.6;
      return (
        <div
          key={i}
          style={{
            position: "absolute",
            left: x,
            top: y,
            width: size,
            height: size,
            borderRadius: "50%",
            backgroundColor: i % 2 === 0 ? "#f4b968" : "#ffe0a8",
            opacity: Math.max(0.08, pulse),
            boxShadow: "0 0 8px rgba(244, 174, 78, 0.7)",
          }}
        />
      );
    })}
  </AbsoluteFill>
);

const Scene1CinematicAerial: React.FC<{ durationInFrames: number }> = ({ durationInFrames }) => {
  const frame = useCurrentFrame();
  const p = clamp01(frame / Math.max(1, durationInFrames));
  const shotBAlpha = interpolate(p, [0.44, 0.54], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const scaleA = interpolate(p, [0, 0.56], [1.04, 1.15], { extrapolateRight: "clamp" });
  const txA = interpolate(p, [0, 0.56], [0, -34], { extrapolateRight: "clamp" });
  const tyA = interpolate(p, [0, 0.56], [0, -14], { extrapolateRight: "clamp" });
  const scaleB = interpolate(p, [0.42, 1.0], [1.03, 1.14], { extrapolateLeft: "clamp" });
  const txB = interpolate(p, [0.42, 1.0], [18, -28], { extrapolateLeft: "clamp" });
  const tyB = interpolate(p, [0.42, 1.0], [8, -12], { extrapolateLeft: "clamp" });
  const dawnGlow = 0.14 + 0.05 * Math.sin(frame * 0.05);
  const titleOpacity = interpolate(frame, [16, 48, 220, 275], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const titleTrack = interpolate(frame, [16, 260], [3, 7], { extrapolateRight: "clamp" });
  const outFade = interpolate(frame, [durationInFrames - 28, durationInFrames], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#0a0e16", opacity: outFade, overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: `scale(${scaleA}) translate(${txA}px, ${tyA}px)`, transformOrigin: "44% 58%" }}>
        <Img src={staticFile("v2_poc/s01_a_aerial_dawn.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </AbsoluteFill>
      <DriftingMistBand frame={frame} speed={0.55} top={510} opacity={0.38 * (1 - shotBAlpha)} />
      <AbsoluteFill style={{ opacity: dawnGlow * (1 - shotBAlpha), background: "radial-gradient(ellipse 52% 38% at 88% 26%, rgba(255,198,118,0.62) 0%, rgba(255,198,118,0) 75%)", mixBlendMode: "screen", pointerEvents: "none" }} />
      <AbsoluteFill style={{ opacity: shotBAlpha, transform: `scale(${scaleB}) translate(${txB}px, ${tyB}px)`, transformOrigin: "54% 52%" }}>
        <Img src={staticFile("v2_poc/s01_b_walls_dawn.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </AbsoluteFill>
      <DriftingMistBand frame={frame + 140} speed={0.85} top={640} opacity={0.44 * shotBAlpha} />
      <EmberDrift frame={frame} count={16} />
      <FilmVignette />
      <SubtleFilmGrain frame={frame} />
      <div style={{ position: "absolute", top: 86, left: 74, opacity: titleOpacity, pointerEvents: "none" }}>
        <div style={{ fontFamily: "Liberation Mono, monospace", color: "#e8be75", fontSize: 16, letterSpacing: 4, fontWeight: 700, marginBottom: 10, textShadow: "0 2px 10px rgba(0,0,0,0.85)" }}>MAY 29, 1453 · PRE-DAWN</div>
        <div style={{ fontFamily: "Liberation Serif, serif", color: "#f7f1e3", fontSize: 58, fontWeight: 700, letterSpacing: titleTrack, lineHeight: 1.05, textShadow: "0 4px 24px rgba(0,0,0,0.92)" }}>CONSTANTINOPLE</div>
        <div style={{ marginTop: 12, width: interpolate(frame, [24, 72], [32, 340], { extrapolateRight: "clamp" }), height: 2, background: "linear-gradient(90deg, #e0ac58 0%, rgba(224,172,88,0) 100%)" }} />
      </div>
      <DisclosureBadge label="AI RECONSTRUCTION · CONSTANTINOPLE c. 1453" />
      <PhraseCaptionBar phrases={S01_PHRASES} durationInFrames={durationInFrames} />
    </AbsoluteFill>
  );
};

interface CalloutDef {
  id: string;
  startPct: number;
  ax: number;
  ay: number;
  lx: number;
  ly: number;
  title: string;
  detail: string;
  align?: "left" | "right";
}

const WALL_CALLOUTS: CalloutDef[] = [
  { id: "moat", startPct: 0.08, ax: 385, ay: 815, lx: 120, ly: 515, title: "FLOODED MOAT", detail: "~20 m wide · up to ~7 m deep", align: "left" },
  { id: "outer_terrace", startPct: 0.24, ax: 790, ay: 745, lx: 505, ly: 375, title: "OUTER TERRACE", detail: "Parateichion · ~20 m wide", align: "left" },
  { id: "outer_wall", startPct: 0.40, ax: 1090, ay: 550, lx: 840, ly: 265, title: "OUTER WALL", detail: "~9 m high · up to ~2 m thick", align: "left" },
  { id: "inner_terrace", startPct: 0.56, ax: 1275, ay: 650, lx: 1125, ly: 875, title: "INNER TERRACE", detail: "Peribolos · ~16–21 m wide", align: "left" },
  { id: "inner_wall", startPct: 0.70, ax: 1410, ay: 415, lx: 1150, ly: 195, title: "INNER WALL (MEGA TEICHOS)", detail: "~12 m high · ~5.25 m thick", align: "left" },
  { id: "tower", startPct: 0.80, ax: 1690, ay: 235, lx: 1635, ly: 132, title: "INNER GUARD TOWER", detail: "96 towers · ~15–20 m tall", align: "right" },
];

const Scene2WallsCutaway: React.FC<{ durationInFrames: number }> = ({ durationInFrames }) => {
  const frame = useCurrentFrame();
  const p = clamp01(frame / Math.max(1, durationInFrames));
  const scale = interpolate(p, [0, 1], [1.06, 1.13]);
  const tx = interpolate(p, [0, 1], [28, -42]);
  const ty = interpolate(p, [0, 1], [8, -14]);
  const sweepX = interpolate(p, [0, 1], [-500, 2100]);
  const day = Math.min(53, Math.max(1, Math.round(1 + p * 52)));
  const inFade = interpolate(frame, [0, 24], [0, 1], { extrapolateRight: "clamp" });
  const outFade = interpolate(frame, [durationInFrames - 26, durationInFrames], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#111822", opacity: Math.min(inFade, outFade), overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: `scale(${scale}) translate(${tx}px, ${ty}px)`, transformOrigin: "50% 54%" }}>
        <Img src={staticFile("v2_poc/s02_walls_cutaway.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        <AbsoluteFill style={{ background: "linear-gradient(108deg, rgba(255,212,140,0) 0%, rgba(255,212,140,0.09) 48%, rgba(255,212,140,0) 100%)", transform: `translateX(${sweepX - 960}px)`, mixBlendMode: "screen", pointerEvents: "none" }} />
        <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
          {WALL_CALLOUTS.map((c) => {
            const draw = interpolate(p, [c.startPct, c.startPct + 0.08], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
            if (draw <= 0.01) return null;
            const pulse = 1 + 0.25 * Math.sin(frame * 0.14);
            const ex = c.ax + (c.lx - c.ax) * draw;
            const ey = c.ay + (c.ly - c.ay) * draw;
            return (
              <g key={c.id} opacity={Math.min(1, draw * 1.4)}>
                <circle cx={c.ax} cy={c.ay} r={6 * pulse} fill="#e6b05c" opacity={0.32} />
                <circle cx={c.ax} cy={c.ay} r={4.5} fill="#f7d288" stroke="#101722" strokeWidth={1.5} />
                <line x1={c.ax} y1={c.ay} x2={ex} y2={ey} stroke="#e6b05c" strokeWidth={2} strokeDasharray="4 3" />
                {draw > 0.72 && (
                  <g opacity={interpolate(draw, [0.72, 1], [0, 1])}>
                    <rect x={c.align === "right" ? c.lx - 295 : c.lx} y={c.ly - 48} width={295} height={54} rx={4} fill="rgba(10, 15, 23, 0.84)" stroke="rgba(230, 176, 92, 0.52)" strokeWidth={1.2} />
                    <text x={c.align === "right" ? c.lx - 280 : c.lx + 14} y={c.ly - 26} fill="#f5d38f" fontFamily="Liberation Mono, monospace" fontSize={14} fontWeight={700} letterSpacing={1.4}>{c.title}</text>
                    <text x={c.align === "right" ? c.lx - 280 : c.lx + 14} y={c.ly - 6} fill="#dde4ee" fontFamily="Liberation Sans, sans-serif" fontSize={15}>{c.detail}</text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </AbsoluteFill>
      <EmberDrift frame={frame + 60} count={14} />
      <FilmVignette />
      <SubtleFilmGrain frame={frame} />
      <div style={{ position: "absolute", top: 76, left: 60, pointerEvents: "none" }}>
        <div style={{ fontFamily: "Liberation Mono, monospace", color: "#e6b05c", fontSize: 15, letterSpacing: 2.8, fontWeight: 700 }}>THEODOSIAN LAND WALLS · DAY {String(day).padStart(2, "0")} OF 53</div>
        <div style={{ marginTop: 6, fontFamily: "Liberation Serif, serif", color: "#f4efe4", fontSize: 38, fontWeight: 700, textShadow: "0 3px 16px rgba(0,0,0,0.8)" }}>Triple-Tier Defensive System</div>
        <div style={{ marginTop: 4, fontFamily: "Liberation Sans, sans-serif", color: "#aab6c8", fontSize: 15 }}>Dimensions approx. · Sources: Byzantine Legacy / archaeological surveys</div>
      </div>
      <DisclosureBadge label="ILLUSTRATIVE ENGINEERING CUTAWAY · c. 413–1453" />
      <PhraseCaptionBar phrases={S02_PHRASES} durationInFrames={durationInFrames} />
    </AbsoluteFill>
  );
};

const Scene3BosphorusMap: React.FC<{ durationInFrames: number }> = ({ durationInFrames }) => {
  const frame = useCurrentFrame();
  const p = clamp01(frame / Math.max(1, durationInFrames));
  const scale = interpolate(p, [0, 1], [1.04, 1.16]);
  const tx = interpolate(p, [0, 1], [10, -48]);
  const ty = interpolate(p, [0, 1], [12, -26]);
  const labelAlpha = (start: number) => interpolate(p, [start, start + 0.08], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const chainDraw = interpolate(p, [0.46, 0.58], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const wallDraw = interpolate(p, [0.64, 0.78], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const haulAlpha = interpolate(p, [0.80, 0.90], [0, 0.85], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const dashOffset = -(frame * 1.4) % 24;
  const currentShift = (frame * 0.9) % 120;
  const inFade = interpolate(frame, [0, 24], [0, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#0e1722", opacity: inFade, overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: `scale(${scale}) translate(${tx}px, ${ty}px)`, transformOrigin: "56% 54%" }}>
        <Img src={staticFile("v2_poc/s03_bosphorus_relief.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        <svg viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
          <g opacity={0.28} stroke="#88b8d8" strokeWidth={2} fill="none" strokeLinecap="round">
            <path d="M 1570 150 C 1515 245, 1455 320, 1345 415 C 1270 480, 1235 560, 1220 690" strokeDasharray="16 26" strokeDashoffset={currentShift} />
            <path d="M 1615 160 C 1555 255, 1495 340, 1385 435 C 1310 500, 1275 585, 1260 725" strokeDasharray="12 30" strokeDashoffset={currentShift * 0.8 + 14} />
          </g>
          <g opacity={wallDraw > 0 ? 1 : 0}>
            <path d="M 738 758 Q 768 655 812 560 T 872 470" fill="none" stroke="rgba(235, 108, 66, 0.36)" strokeWidth={18} strokeLinecap="round" pathLength={100} strokeDasharray={100} strokeDashoffset={100 * (1 - wallDraw)} />
            <path d="M 738 758 Q 768 655 812 560 T 872 470" fill="none" stroke="#f2814e" strokeWidth={6} strokeLinecap="round" pathLength={100} strokeDasharray={100} strokeDashoffset={100 * (1 - wallDraw)} />
            {wallDraw > 0.7 && (
              <g opacity={interpolate(wallDraw, [0.7, 1], [0, 1])}>
                <text x={522} y={618} fill="#ffbe98" fontFamily="Liberation Mono, monospace" fontSize={16} fontWeight={700} letterSpacing={1.4} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.92)", strokeWidth: 5 }}>THEODOSIAN WALLS</text>
                <text x={548} y={640} fill="#ead6c6" fontFamily="Liberation Sans, sans-serif" fontSize={14} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.9)", strokeWidth: 4 }}>Western Land Flank</text>
              </g>
            )}
          </g>
          <g opacity={chainDraw > 0 ? 1 : 0}>
            <line x1={1135} y1={576} x2={1135 + (1192 - 1135) * chainDraw} y2={576 + (522 - 576) * chainDraw} stroke="#f3cf80" strokeWidth={5} strokeDasharray="6 4" />
            {chainDraw > 0.7 && (
              <g opacity={interpolate(chainDraw, [0.7, 1], [0, 1])}>
                <circle cx={1135} cy={576} r={5} fill="#f7da95" />
                <circle cx={1192} cy={522} r={5} fill="#f7da95" />
                <text x={1210} y={525} fill="#fae0a0" fontFamily="Liberation Mono, monospace" fontSize={14} fontWeight={700} letterSpacing={1.2} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.94)", strokeWidth: 5 }}>IRON BOOM CHAIN</text>
              </g>
            )}
          </g>
          <g opacity={haulAlpha}>
            <path d="M 1348 408 Q 1185 385 1030 474" fill="none" stroke="#f5c06b" strokeWidth={3.5} strokeDasharray="10 8" strokeDashoffset={dashOffset} />
            <polygon points="1030,474 1044,461 1046,479" fill="#f5c06b" />
            <text x={1138} y={374} fill="#f7cf86" fontFamily="Liberation Mono, monospace" fontSize={13} fontWeight={700} letterSpacing={1.1} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.9)", strokeWidth: 4 }}>GALATA OVERLAND ROUTE</text>
          </g>
          <text x={945} y={640} opacity={labelAlpha(0.06)} fill="#f7f1e3" fontFamily="Liberation Serif, serif" fontSize={24} fontWeight={700} letterSpacing={2.2} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.88)", strokeWidth: 6 }}>CONSTANTINOPLE</text>
          <text x={992} y={666} opacity={labelAlpha(0.10)} fill="#e0cda6" fontFamily="Liberation Mono, monospace" fontSize={13} letterSpacing={1.6} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.88)", strokeWidth: 4 }}>PENINSULA</text>
          <text x={920} y={915} opacity={labelAlpha(0.32)} fill="#bcd7ec" fontFamily="Liberation Mono, monospace" fontSize={20} fontWeight={700} letterSpacing={3.2} style={{ paintOrder: "stroke", stroke: "rgba(8,14,22,0.9)", strokeWidth: 5 }}>SEA OF MARMARA</text>
          <text x={1360} y={325} opacity={labelAlpha(0.24)} fill="#bcd7ec" fontFamily="Liberation Mono, monospace" fontSize={17} fontWeight={700} letterSpacing={2.8} transform="rotate(-48 1360 325)" style={{ paintOrder: "stroke", stroke: "rgba(8,14,22,0.9)", strokeWidth: 5 }}>BOSPHORUS</text>
          <text x={930} y={505} opacity={labelAlpha(0.42)} fill="#d4e6f5" fontFamily="Liberation Mono, monospace" fontSize={16} fontWeight={700} letterSpacing={2} transform="rotate(26 930 505)" style={{ paintOrder: "stroke", stroke: "rgba(8,14,22,0.9)", strokeWidth: 5 }}>GOLDEN HORN</text>
          <text x={1070} y={426} opacity={labelAlpha(0.22)} fill="#f2e6cf" fontFamily="Liberation Mono, monospace" fontSize={16} fontWeight={700} letterSpacing={2} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.88)", strokeWidth: 5 }}>GALATA</text>
          <text x={1525} y={640} opacity={labelAlpha(0.16)} fill="#dfd2bc" fontFamily="Liberation Serif, serif" fontSize={22} fontWeight={700} letterSpacing={3} style={{ paintOrder: "stroke", stroke: "rgba(10,14,20,0.86)", strokeWidth: 5 }}>ANATOLIA</text>
        </svg>
      </AbsoluteFill>
      <FilmVignette />
      <SubtleFilmGrain frame={frame} />
      <div style={{ position: "absolute", top: 76, left: 60, pointerEvents: "none" }}>
        <div style={{ fontFamily: "Liberation Mono, monospace", color: "#e6b05c", fontSize: 15, letterSpacing: 2.8, fontWeight: 700 }}>STRATEGIC GEOGRAPHY · 1453 SIEGE</div>
        <div style={{ marginTop: 6, fontFamily: "Liberation Serif, serif", color: "#f4efe4", fontSize: 38, fontWeight: 700, textShadow: "0 3px 16px rgba(0,0,0,0.8)" }}>Peninsula, Strait &amp; Boom Chain</div>
      </div>
      <DisclosureBadge label="ILLUSTRATIVE RELIEF MAP · NOT TO SURVEY SCALE" />
      <PhraseCaptionBar phrases={S03_PHRASES} durationInFrames={durationInFrames} />
    </AbsoluteFill>
  );
};

export const ShotPlayerPoc: React.FC = () => {
  const { fps } = useVideoConfig();
  const s1 = Math.round(V2_POC_SCENE_FRAMES.s01 * (fps / 30));
  const s2 = Math.round(V2_POC_SCENE_FRAMES.s02 * (fps / 30));
  const s3 = Math.round(V2_POC_SCENE_FRAMES.s03 * (fps / 30));

  return (
    <AbsoluteFill style={{ backgroundColor: "#080b10" }}>
      <Audio src={staticFile("v2_poc/narration_mix.wav")} volume={1} />
      <Sequence from={0} durationInFrames={s1} name="s01_hook">
        <Scene1CinematicAerial durationInFrames={s1} />
      </Sequence>
      <Sequence from={s1} durationInFrames={s2} name="s02_thesis">
        <Scene2WallsCutaway durationInFrames={s2} />
      </Sequence>
      <Sequence from={s1 + s2} durationInFrames={s3} name="s03_geo_overview">
        <Scene3BosphorusMap durationInFrames={s3} />
      </Sequence>
    </AbsoluteFill>
  );
};
