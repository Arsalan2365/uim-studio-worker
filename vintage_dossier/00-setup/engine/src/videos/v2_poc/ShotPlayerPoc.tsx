import React from "react";
import { AbsoluteFill, Sequence, interpolate, useCurrentFrame } from "remotion";

const S1_FRAMES = 954; // 31.794s @ 30fps
const S2_FRAMES = 872; // 29.063s @ 30fps
const S3_FRAMES = 823; // 27.443s @ 30fps

const S1_TEXT =
  "At dawn on May twenty-ninth, fourteen fifty-three, a thousand years of Roman history had less than two hours left to live. Behind a triple line of stone that had broken twenty-two invading armies stood fewer than eight thousand exhausted defenders. Outside in the mist waited an Ottoman empire armed with the largest bronze cannon Europe had ever seen. For the final time, the ancient city of Constantinople braced for sunrise.";
const S2_TEXT =
  "This is not simply the story of a medieval city falling. It is the story of how a rejected weapon designer, an impossible overland engineering gamble, and a single collapsing line permanently rewired the map between Europe and Asia. Fifty-three days of siege shattered a thousand-year border, closed old imperial crossroads, and pushed rival kingdoms westward across open oceans. Every decision came down to geometry, bronze, and nerve.";
const S3_TEXT =
  "To understand why Constantinople survived a full millennium, look closely at the shape of the ground. Built on a jagged triangular peninsula, two entire sides were armored by deep water and fierce coastal currents — the Sea of Marmara to the south, and the sheltered inlet called the Golden Horn to the north. Only one western flank touched dry land, sealed by the mighty Theodosian Walls: a sixty-foot moat, an outer parapet, and massive forty-foot inner towers.";

const DisclosureBadge: React.FC<{ label: string }> = ({ label }) => (
  <div
    style={{
      position: "absolute",
      top: 30,
      left: 38,
      padding: "7px 15px",
      borderRadius: 5,
      backgroundColor: "rgba(10, 14, 22, 0.82)",
      border: "1px solid rgba(212, 168, 93, 0.55)",
      color: "#ebce98",
      fontFamily: "monospace",
      fontSize: 16,
      letterSpacing: 1.4,
      fontWeight: 700,
    }}
  >
    {label}
  </div>
);

const CaptionBar: React.FC<{ text: string; frame: number; durationInFrames: number }> = ({
  text,
  frame,
  durationInFrames,
}) => {
  const words = text.split(" ");
  const chunkSize = 11;
  const chunks: string[] = [];
  for (let i = 0; i < words.length; i += chunkSize) {
    chunks.push(words.slice(i, i + chunkSize).join(" "));
  }
  const idx = Math.min(
    chunks.length - 1,
    Math.max(0, Math.floor((frame / Math.max(1, durationInFrames)) * chunks.length))
  );
  return (
    <div
      style={{
        position: "absolute",
        bottom: 42,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          maxWidth: 1260,
          padding: "14px 28px",
          borderRadius: 10,
          backgroundColor: "rgba(8, 12, 18, 0.80)",
          border: "1px solid rgba(212, 168, 93, 0.35)",
          color: "#f4efe6",
          fontFamily: "sans-serif",
          fontSize: 28,
          textAlign: "center",
          lineHeight: 1.32,
        }}
      >
        {chunks[idx]}
      </div>
    </div>
  );
};

const Scene1Walls: React.FC = () => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [0, S1_FRAMES], [0, 1], { extrapolateRight: "clamp" });
  const ox1 = -p * 28;
  const ox2 = -p * 52;
  const ox3 = -p * 95;
  const titleOpacity =
    interpolate(frame, [0, 30], [0, 1], { extrapolateRight: "clamp" }) *
    interpolate(frame, [170, 215], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const sunY = 560 - p * 48;

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(180deg, #0c1222 0%, #1a243a 35%, #764842 63%, #d47c44 79%, #221c1e 100%)",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 1120 - p * 40,
          top: sunY - 210,
          width: 420,
          height: 420,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(255,222,150,0.92) 0%, rgba(242,164,74,0.45) 45%, rgba(242,164,74,0) 75%)",
        }}
      />
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <polygon
          points={`0,620 ${240 + ox1},560 ${560 + ox1},595 ${880 + ox1},538 ${1200 + ox1},578 ${1560 + ox1},534 1920,575 1920,1080 0,1080`}
          fill="rgba(32,30,42,0.88)"
        />
        <g transform={`translate(${ox2}, 0)`}>
          <ellipse cx={1180} cy={555} rx={116} ry={86} fill="#16161e" />
          <rect x={1025} y={555} width={310} height={110} fill="#16161e" />
        </g>
        <g transform={`translate(${ox3}, 0)`}>
          <rect x={-160} y={640} width={2320} height={440} fill="#131116" />
          <rect x={-160} y={555} width={2320} height={100} fill="#1c181d" />
          {[60, 320, 580, 840, 1100, 1360, 1620, 1880].map((tx, i) => {
            const flicker = 0.65 + 0.35 * Math.sin(frame * 0.24 + i * 1.4);
            return (
              <g key={tx}>
                <rect x={tx - 52} y={445} width={104} height={225} fill="#181418" />
                <rect x={tx + 44} y={445} width={8} height={225} fill="rgba(188,120,62,0.48)" />
                {[-48, -24, 0, 24].map((mx) => (
                  <rect key={mx} x={tx + mx} y={427} width={14} height={18} fill="#181418" />
                ))}
                <rect x={tx - 6} y={510} width={12} height={24} fill={`rgba(255,196,92,${flicker.toFixed(2)})`} />
              </g>
            );
          })}
        </g>
        <rect x={0} y={790} width={1920} height={290} fill="#0c121c" />
        {[0, 1, 2, 3, 4, 5, 6].map((i) => {
          const ry = 808 + i * 24;
          const shift = Math.sin(frame * 0.08 + i * 0.8) * 34;
          return <line key={i} x1={1180 + shift} x2={1460 + shift} y1={ry} y2={ry} stroke="rgba(235,160,82,0.22)" strokeWidth={3} />;
        })}
      </svg>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 520,
          height: 170,
          background: "linear-gradient(180deg, rgba(208,184,152,0) 0%, rgba(208,184,152,0.22) 50%, rgba(208,184,152,0) 100%)",
          filter: "blur(18px)",
          transform: `translateX(${((frame * 0.8) % 160) - 80}px)`,
        }}
      />
      <DisclosureBadge label="SYNTHETIC RECONSTRUCTION  ·  CONSTANTINOPLE  ·  MAY 29, 1453" />
      <div style={{ position: "absolute", left: 88, top: 148, opacity: titleOpacity }}>
        <div style={{ fontFamily: "monospace", fontSize: 20, color: "#e4b86a", letterSpacing: 3 }}>MAY 29, 1453</div>
        <div style={{ fontFamily: "serif", fontSize: 68, fontWeight: 700, color: "#f6f0e4", marginTop: 8 }}>
          THE FALL OF CONSTANTINOPLE
        </div>
        <div style={{ height: 4, width: interpolate(frame, [0, 36], [40, 440], { extrapolateRight: "clamp" }), backgroundColor: "#e4b86a", marginTop: 12 }} />
      </div>
      <CaptionBar text={S1_TEXT} frame={frame} durationInFrames={S1_FRAMES} />
    </AbsoluteFill>
  );
};

const Scene2Thesis: React.FC = () => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [0, S2_FRAMES], [0, 1], { extrapolateRight: "clamp" });
  const day = Math.min(53, Math.max(1, Math.round(1 + p * 52)));
  const r = 240;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - p);

  const beats = [
    { b0: 0, b1: 0.34, eye: "CHAPTER I  ·  THESIS", hl1: "NOT JUST A", hl2: "CITY FALLING", body: "A thousand-year empire undone by engineering, resolve, and timing." },
    { b0: 0.34, b1: 0.68, eye: "THE TURNING POINTS", hl1: "GEOMETRY.", hl2: "BRONZE. NERVE.", body: "Orban's cannon, an overland fleet, and one fractured defense line." },
    { b0: 0.68, b1: 1.01, eye: "GLOBAL AFTERSHOCK", hl1: "1453 REWIRED", hl2: "THE WORLD", body: "Old crossroads closed — pushing Europe westward across open oceans." },
  ];
  const active = beats.find((b) => p >= b.b0 && p < b.b1) || beats[2];

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0b0e14",
        backgroundImage:
          "linear-gradient(rgba(48,62,84,0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(48,62,84,0.22) 1px, transparent 1px)",
        backgroundSize: "80px 80px",
      }}
    >
      <DisclosureBadge label="EDITORIAL MOTION GRAPHIC  ·  53-DAY SIEGE THESIS" />
      <div style={{ position: "absolute", left: 104, top: 250, width: 920 }}>
        <div style={{ fontFamily: "monospace", fontSize: 20, color: "#e0b062", letterSpacing: 2.5 }}>{active.eye}</div>
        <div style={{ height: 4, width: 320, backgroundColor: "#e0b062", margin: "14px 0 28px" }} />
        <div style={{ fontFamily: "serif", fontSize: 78, fontWeight: 700, color: "#f6f0e6", lineHeight: 1.08 }}>
          <div>{active.hl1}</div>
          <div>{active.hl2}</div>
        </div>
        <div style={{ fontFamily: "sans-serif", fontSize: 30, color: "#b0bccf", marginTop: 26, lineHeight: 1.38 }}>
          {active.body}
        </div>
      </div>
      <div style={{ position: "absolute", left: 1180, top: 255, width: 520, height: 520 }}>
        <svg width={520} height={520}>
          <circle cx={260} cy={260} r={r} fill="none" stroke="rgba(58,72,92,0.55)" strokeWidth={6} />
          <circle cx={260} cy={260} r={190} fill="none" stroke="rgba(212,168,93,0.24)" strokeWidth={2} />
          <circle
            cx={260}
            cy={260}
            r={r}
            fill="none"
            stroke="#e0a448"
            strokeWidth={10}
            strokeDasharray={circ}
            strokeDashoffset={offset}
            transform="rotate(-90 260 260)"
          />
        </svg>
        <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
          <div style={{ fontFamily: "serif", fontSize: 118, fontWeight: 700, color: "#f6eee0" }}>{String(day).padStart(2, "0")}</div>
          <div style={{ fontFamily: "monospace", fontSize: 20, color: "#e0b062", letterSpacing: 2 }}>OF 53 SIEGE DAYS</div>
        </div>
      </div>
      <div style={{ position: "absolute", left: 104, top: 760, width: 916 }}>
        <div style={{ fontFamily: "monospace", fontSize: 18, color: "#a8b4c6", marginBottom: 10 }}>
          BYZANTINE RULE:  330 AD  →  1453 AD  (1,123 YEARS)
        </div>
        <div style={{ height: 10, backgroundColor: "rgba(42,54,72,0.9)", position: "relative" }}>
          <div style={{ height: 10, width: `${Math.round(p * 100)}%`, backgroundColor: "#e0a448" }} />
          <div style={{ position: "absolute", right: 0, top: -6, width: 22, height: 22, backgroundColor: "#de563e" }} />
        </div>
      </div>
      <CaptionBar text={S2_TEXT} frame={frame} durationInFrames={S2_FRAMES} />
    </AbsoluteFill>
  );
};

const Scene3Map: React.FC = () => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [0, S3_FRAMES], [0, 1], { extrapolateRight: "clamp" });
  const zoom = 1.0 + 0.08 * p;
  const tx = -24 * p;
  const ty = -12 * p;
  const pulse = 0.65 + 0.35 * Math.sin(frame * 0.16);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0b182a", overflow: "hidden" }}>
      <div style={{ position: "absolute", inset: 0, transform: `scale(${zoom}) translate(${tx}px, ${ty}px)` }}>
        <svg width={1920} height={1080}>
          <ellipse cx={960} cy={540} rx={980} ry={640} fill="#10243e" />
          <ellipse cx={960} cy={540} rx={740} ry={490} fill="#142c4a" />
          <ellipse cx={960} cy={540} rx={500} ry={340} fill="#183658" />
          <polygon points="0,320 490,340 650,390 880,468 1120,495 1235,558 1170,650 960,718 640,742 320,795 0,860" fill="#3a342a" stroke="#d0ae70" strokeWidth={3} />
          <polygon points="0,0 1240,0 1195,165 1135,290 1230,385 1165,440 980,420 805,365 620,320 450,295 0,255" fill="#3a342a" stroke="#a88e60" strokeWidth={2} />
          <polygon points="1450,0 1920,0 1920,1080 1490,1080 1530,790 1465,610 1380,470 1420,310 1490,145" fill="#3a342a" stroke="#a88e60" strokeWidth={2} />
          {p > 0.35 && (
            <g>
              <line x1={565} y1={365} x2={650} y2={740} stroke={`rgba(238,104,64,${(0.45 * pulse).toFixed(2)})`} strokeWidth={24} />
              <line x1={565} y1={365} x2={650} y2={740} stroke="#fc985c" strokeWidth={8} />
              <text x={240} y={548} fill="#ffb076" fontFamily="monospace" fontSize={20} fontWeight={700}>THEODOSIAN WALLS</text>
              <text x={240} y={576} fill="#dac8ae" fontFamily="monospace" fontSize={17}>60-ft moat · 40-ft towers</text>
            </g>
          )}
          {p > 0.18 && (
            <g>
              <line x1={1158} y1={438} x2={1186} y2={520} stroke="#f2c46c" strokeWidth={6} />
              <text x={1208} y={462} fill="#f5d080" fontFamily="monospace" fontSize={18} fontWeight={700}>IRON BOOM CHAIN</text>
            </g>
          )}
          <text x={735} y={575} fill="#f8f0de" fontFamily="serif" fontSize={30} fontWeight={700}>CONSTANTINOPLE</text>
          <text x={795} y={358} fill="#8acef5" fontFamily="monospace" fontSize={18} fontWeight={700}>GOLDEN HORN</text>
          <text x={720} y={830} fill="#7abce6" fontFamily="serif" fontSize={28} fontWeight={700}>SEA OF MARMARA</text>
          <text x={1355} y={275} fill="#8acef5" fontFamily="monospace" fontSize={18} fontWeight={700}>BOSPHORUS</text>
          <text x={1555} y={558} fill="#d6c298" fontFamily="serif" fontSize={28} fontWeight={700}>ANATOLIA</text>
          <text x={310} y={160} fill="#d6c298" fontFamily="monospace" fontSize={18} fontWeight={700}>GALATA / PERA</text>
        </svg>
      </div>
      <DisclosureBadge label="PROCEDURAL CARTOGRAPHY  ·  BOSPHORUS & GOLDEN HORN" />
      <CaptionBar text={S3_TEXT} frame={frame} durationInFrames={S3_FRAMES} />
    </AbsoluteFill>
  );
};

export const V2_POC_TOTAL_FRAMES = S1_FRAMES + S2_FRAMES + S3_FRAMES;

export const ShotPlayerPoc: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: "#080b10" }}>
    <Sequence from={0} durationInFrames={S1_FRAMES} name="s01_hook">
      <Scene1Walls />
    </Sequence>
    <Sequence from={S1_FRAMES} durationInFrames={S2_FRAMES} name="s02_thesis">
      <Scene2Thesis />
    </Sequence>
    <Sequence from={S1_FRAMES + S2_FRAMES} durationInFrames={S3_FRAMES} name="s03_geo_overview">
      <Scene3Map />
    </Sequence>
  </AbsoluteFill>
);
