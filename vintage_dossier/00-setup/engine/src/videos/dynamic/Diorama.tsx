import React from "react";
import { interpolate, staticFile } from "remotion";
import { clamp, useSec } from "../../styles/dossier/kit";
import { EZ, INK, Leader, PaperCard, ShipPro, SvgTape } from "../../styles/dossier/pro";
import { CloudPuff, Gull, Smokestack, WaveRow } from "../../styles/dossier/anim";
import { THEMES } from "../../styles/dossier/variety";
import DEFAULT_SPEC from "./spec.json";

export interface DioramaSpec {
  caption: string;
  label: string;
  count_label: string;
  count_to: number;
  sky: string;
  sea0: string;
  sea1: string;
  mode: "sea" | "land";
  t0: number;
  t1: number;
  photo_file?: string;
  cutout_file?: string;
  focal_x?: number;
  focal_y?: number;
  theme?: string;
  photo_treatment?: string;
}

export const DIO = { x: 3480, y: -40, w: 1620, h: 920 };
const W = DIO.w;
const H = DIO.h;
const HZ = 500;

/** Theme-matched non-raw archival photo grade (keeps every photo inside the video's exact world). */
function getThemePhotoFilter(themeKey?: string, treatment?: string): string {
  const tr = (treatment || "").toLowerCase();
  if (tr === "daguerreotype") return "grayscale(1) contrast(1.28) brightness(0.84) sepia(0.18)";
  if (tr === "cyanotype") return "grayscale(1) sepia(0.45) hue-rotate(178deg) saturate(1.5) contrast(1.18) brightness(0.86)";
  if (tr === "albumen_print") return "sepia(0.82) contrast(1.06) brightness(0.92)";
  if (tr === "microfilm_plate") return "grayscale(0.96) contrast(1.32) brightness(0.82)";
  if (tr === "pressroom_screen") return "grayscale(0.85) sepia(0.22) contrast(1.24) brightness(0.9)";
  if (tr === "charcoal_litho") return "grayscale(1) contrast(1.36) brightness(0.86)";
  if (tr === "silver_gelatin") return "grayscale(0.98) contrast(1.16) brightness(0.9)";
  if (tr === "tintype_plate") return "sepia(0.54) grayscale(0.45) contrast(1.22) brightness(0.82)";
  if (tr === "deckle_polaroid") return "sepia(0.48) contrast(1.08) brightness(0.94)";
  const k = (themeKey || "").toLowerCase();
  if (k.includes("noir") || k.includes("graphite") || k.includes("pressroom") || k.includes("ash") || k.includes("soot") || k.includes("lead")) {
    return "grayscale(0.92) contrast(1.18) brightness(0.88)";
  }
  if (k.includes("coldwar") || k.includes("cipher") || k.includes("treaty") || k.includes("fog") || k.includes("slate") || k.includes("pine")) {
    return "grayscale(0.68) sepia(0.28) contrast(1.12) brightness(0.9)";
  }
  if (k.includes("naval") || k.includes("abyssal") || k.includes("arctic") || k.includes("blueprint") || k.includes("staratlas") || k.includes("observatory") || k.includes("midnight") || k.includes("salvage") || k.includes("cobalt") || k.includes("indigo") || k.includes("pelagic") || k.includes("trench") || k.includes("cyan") || k.includes("hubble") || k.includes("zenith")) {
    return "grayscale(0.55) sepia(0.22) hue-rotate(175deg) contrast(1.14) brightness(0.86)";
  }
  if (k.includes("blood") || k.includes("empire") || k.includes("terracotta") || k.includes("cinnabar") || k.includes("mahogany") || k.includes("pompeii")) {
    return "sepia(0.62) hue-rotate(-14deg) contrast(1.12) brightness(0.86)";
  }
  if (k.includes("raj") || k.includes("papyrus") || k.includes("desert") || k.includes("bronze") || k.includes("almanac") || k.includes("copper") || k.includes("amber") || k.includes("ochre") || k.includes("brass")) {
    return "sepia(0.76) contrast(1.08) brightness(0.91)";
  }
  return "sepia(0.68) contrast(1.1) brightness(0.9)";
}

export const Diorama: React.FC<{ spec?: Partial<DioramaSpec> }> = ({ spec }) => {
  const { s } = useSec();
  const defDio = (DEFAULT_SPEC as any).diorama || {};
  const themeKey = spec?.theme || defDio.theme || (DEFAULT_SPEC as any).theme || "classicSepia";
  const themeObj = THEMES[themeKey] || THEMES.classicSepia;

  const d: DioramaSpec = {
    caption: spec?.caption || defDio.caption || "FIELD RECONSTRUCTION",
    label: spec?.label || defDio.label || "PRIMARY SITE",
    count_label: spec?.count_label || defDio.count_label || "RECORDED",
    count_to: Number(spec?.count_to ?? defDio.count_to ?? 0),
    sky: spec?.sky || "#ece3cc",
    sea0: spec?.sea0 || "#c9bb9b",
    sea1: spec?.sea1 || "#9f8f70",
    mode: spec?.mode === "land" ? "land" : "sea",
    t0: Number(spec?.t0 ?? 10.0),
    t1: Number(spec?.t1 ?? 14.0),
    photo_file: spec?.photo_file || defDio.photo_file || "",
    cutout_file: spec?.cutout_file || defDio.cutout_file || "",
    focal_x: Number(spec?.focal_x ?? defDio.focal_x ?? 50),
    focal_y: Number(spec?.focal_y ?? defDio.focal_y ?? 42),
    theme: themeKey,
    photo_treatment: spec?.photo_treatment || defDio.photo_treatment || "",
  };

  const live = s >= d.t0 - 0.6 && s <= d.t1 + 0.8;
  const ss = live ? s : (d.t0 + d.t1) / 2;
  const u = Math.max(0, ss - d.t0);
  const countVal = d.count_to > 0
    ? Math.round(interpolate(s, [d.t0 + 0.8, Math.max(d.t0 + 1.2, d.t1 - 0.5)], [0, d.count_to], { ...clamp, easing: EZ.out }))
    : 0;
  const kbScale = interpolate(s, [d.t0, Math.max(d.t0 + 1.0, d.t1)], [1.02, 1.09], { ...clamp, easing: EZ.soft });
  const cutoutShift = interpolate(s, [d.t0, Math.max(d.t0 + 1.0, d.t1)], [-8, 10], { ...clamp, easing: EZ.soft });
  const photoFilter = getThemePhotoFilter(d.theme, d.photo_treatment);
  const focalPos = `${Math.max(15, Math.min(85, d.focal_x ?? 50))}% ${Math.max(15, Math.min(80, d.focal_y ?? 42))}%`;

  return (
    <PaperCard x={DIO.x} y={DIO.y} w={W} h={H} rot={1.2} t0={0} tape>
      {d.cutout_file ? (
        /* 2.5D treated paper-cutout stage (never a raw photo rectangle) */
        <div style={{ position: "absolute", inset: 0, overflow: "hidden", background: "#dfd3b8" }}>
          <div style={{ position: "absolute", inset: 0, backgroundImage: `url(${staticFile("paper_fiber.jpg")})`, backgroundSize: "cover", opacity: 0.72 }} />
          <div
            style={{
              position: "absolute",
              inset: 0,
              backgroundImage: "radial-gradient(rgba(29,25,20,0.22) 1.25px, transparent 1.25px)",
              backgroundSize: "7px 7px",
              opacity: 0.38,
              mixBlendMode: "multiply",
            }}
          />
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 50% 48%, rgba(255,248,228,0.18) 0%, rgba(20,14,9,0.48) 100%)" }} />
          <img
            src={staticFile(d.cutout_file)}
            alt=""
            style={{
              position: "absolute",
              left: "50%",
              bottom: 0,
              height: "92%",
              width: "auto",
              maxWidth: "88%",
              objectFit: "contain",
              transform: `translateX(calc(-50% + ${cutoutShift}px)) scale(${kbScale * 0.98})`,
              transformOrigin: "50% 90%",
              filter: `${photoFilter} drop-shadow(0 0 5px #e6dcc6) drop-shadow(0 18px 26px rgba(15,10,6,0.58))`,
            }}
          />
        </div>
      ) : d.photo_file ? (
        /* Non-raw archival plate: smart focal crop + theme grade + halftone dots + paper fiber + vignette */
        <div style={{ position: "absolute", inset: 0, overflow: "hidden", background: "#231c14" }}>
          <img
            src={staticFile(d.photo_file)}
            alt=""
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              objectPosition: focalPos,
              transform: `scale(${kbScale})`,
              filter: photoFilter,
            }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              backgroundImage: "radial-gradient(rgba(20,15,10,0.34) 1px, transparent 1px)",
              backgroundSize: "6px 6px",
              opacity: 0.32,
              mixBlendMode: "multiply",
            }}
          />
          <div style={{ position: "absolute", inset: 0, backgroundImage: `url(${staticFile("paper_fiber.jpg")})`, backgroundSize: "cover", opacity: 0.38, mixBlendMode: "multiply" }} />
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at center, rgba(0,0,0,0) 40%, rgba(16,12,8,0.58) 100%)" }} />
        </div>
      ) : (
        <svg width={W} height={H} style={{ position: "absolute", overflow: "hidden" }}>
          <defs>
            <linearGradient id="vdio_ground" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={d.mode === "land" ? "#d3c39e" : d.sea0} />
              <stop offset="100%" stopColor={d.mode === "land" ? "#9d8966" : d.sea1} />
            </linearGradient>
            <pattern id="vdio_pap" width={1400} height={1400} patternUnits="userSpaceOnUse">
              <image href={staticFile("paper_fiber.jpg")} width={1400} height={1400} />
            </pattern>
          </defs>

          <rect width={W} height={HZ} fill={d.sky} />
          {Array.from({ length: 36 }, (_, i) => (
            <line key={i} x1={0} y1={i * 9} x2={W} y2={i * 9} stroke={`rgba(52,40,26,${0.2 * (1 - i / 36)})`} strokeWidth={1.2} />
          ))}
          <circle cx={1290} cy={170} r={68} fill="#f6efdc" stroke="rgba(42,32,22,0.5)" strokeWidth={2} />
          {Array.from({ length: 16 }, (_, i) => {
            const a = (i / 16) * Math.PI * 2 + ss * 0.08;
            return <line key={i} x1={1290 + Math.cos(a) * 84} y1={170 + Math.sin(a) * 84} x2={1290 + Math.cos(a) * 122} y2={170 + Math.sin(a) * 122} stroke="rgba(42,32,22,0.28)" strokeWidth={2} />;
          })}

          <CloudPuff x={240 + u * 16} y={165} sc={1.05} seed="vc1" />
          <CloudPuff x={880 + u * 10} y={115} sc={0.8} seed="vc2" />
          <CloudPuff x={1440 + u * 14} y={280} sc={0.72} seed="vc3" />

          <g transform={`translate(${-u * 26},0)`}>
            <path
              d={`M-160,${HZ} L-160,${HZ - 64} Q40,${HZ - 130} 220,${HZ - 78} Q400,${HZ - 142} 590,${HZ - 68} Q780,${HZ - 120} 980,${HZ - 54} Q1180,${HZ - 105} 1420,${HZ - 42} L1820,${HZ - 56} L1820,${HZ} Z`}
              fill="#8f7f62"
              stroke={INK}
              strokeWidth={2}
            />
            {Array.from({ length: 28 }, (_, i) => (
              <line key={i} x1={-120 + i * 62} y1={HZ - 8} x2={-110 + i * 62} y2={HZ - 52 + Math.sin(i) * 14} stroke="rgba(42,32,22,0.32)" strokeWidth={1.5} />
            ))}
          </g>

          <rect y={HZ} width={W} height={H - HZ} fill="url(#vdio_ground)" />
          {d.mode === "sea" ? (
            <>
              {[0, 1, 2, 3].map((i) => (
                <WaveRow key={i} y={HZ + 18 + i * 24} x0={0} x1={W} amp={3 + i} wl={64 + i * 14} speed={18 + i * 10} width={1.4} op={0.45} />
              ))}
              <g transform={`translate(${380 + u * 28},0)`}>
                <ShipPro x={0} y={625} t={-1} size={150} seed={1} />
                <Smokestack x={12} y={584} s={ss} wind={-70} n={9} sc={0.68} />
              </g>
              <g transform={`translate(${980 + u * 38},0)`}>
                <ShipPro x={0} y={690} t={-1} size={240} seed={2} />
                <Smokestack x={18} y={626} s={ss} wind={-100} n={12} sc={0.92} />
              </g>
              {[0, 1, 2, 3].map((i) => (
                <WaveRow key={`n${i}`} y={740 + i * 44} x0={0} x1={W} amp={9 + i * 3} wl={160 + i * 28} speed={110 + i * 42} width={2.2 + i * 0.4} op={0.58} phase={i * 38} />
              ))}
            </>
          ) : (
            <>
              {Array.from({ length: 14 }, (_, i) => (
                <line key={i} x1={0} y1={HZ + 28 + i * 32} x2={W} y2={HZ + 28 + i * 32} stroke="rgba(42,32,22,0.16)" strokeWidth={1.3} />
              ))}
              <g transform={`translate(${760 - u * 18}, ${HZ + 190})`}>
                {[-240, -120, 0, 120, 240].map((cx, i) => (
                  <g key={i} transform={`translate(${cx},0)`}>
                    <rect x={-26} y={-280} width={52} height={280} fill="#e8dec6" stroke={INK} strokeWidth={2.5} />
                    <line x1={-12} y1={-276} x2={-12} y2={-6} stroke="rgba(42,32,22,0.3)" strokeWidth={1.4} />
                    <line x1={12} y1={-276} x2={12} y2={-6} stroke="rgba(42,32,22,0.3)" strokeWidth={1.4} />
                    <rect x={-36} y={-298} width={72} height={20} fill="#d6c7a7" stroke={INK} strokeWidth={2.5} />
                    <rect x={-38} y={-4} width={76} height={18} fill="#cbb996" stroke={INK} strokeWidth={2.5} />
                  </g>
                ))}
                <rect x={-300} y={-330} width={600} height={32} fill="#cfc09f" stroke={INK} strokeWidth={3} />
                <rect x={-320} y={14} width={640} height={28} fill="#b8a581" stroke={INK} strokeWidth={3} />
              </g>
            </>
          )}

          {[0, 1, 2, 3].map((i) => (
            <Gull key={i} x={180 + i * 135 + u * (48 + i * 10)} y={230 + Math.sin(ss + i) * 18 + i * 26} s={ss} ph={i} sc={1.15 - i * 0.12} />
          ))}

          <rect width={W} height={H} fill="url(#vdio_pap)" opacity={0.44} style={{ mixBlendMode: "multiply" }} />
        </svg>
      )}

      {/* Shared VintageDossier frame, corner registration marks, tape & counter overlay */}
      <svg width={W} height={H} style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
        <rect x={18} y={18} width={W - 36} height={H - 36} fill="none" stroke={INK} strokeWidth={3} />
        <rect x={28} y={28} width={W - 56} height={H - 56} fill="none" stroke={INK} strokeWidth={1.2} />
        {(d.photo_file || d.cutout_file) ? (
          <g stroke={themeObj.accent} strokeWidth={3.2} fill="none" opacity={0.82}>
            <path d="M40,78 L40,40 L78,40" />
            <path d={`M${W - 78},40 L${W - 40},40 L${W - 40},78`} />
            <path d={`M40,${H - 78} L40,${H - 40} L78,${H - 40}`} />
            <path d={`M${W - 78},${H - 40} L${W - 40},${H - 40} L${W - 40},${H - 78}`} />
          </g>
        ) : null}
        <SvgTape x={58} y={76} text={d.caption.toUpperCase()} t={d.t0} cps={34} size={28} />
        {!(d.photo_file || d.cutout_file) && s > d.t0 + 0.35 ? (
          <Leader
            a={[d.mode === "sea" ? 980 + u * 38 : 760 - u * 18, d.mode === "sea" ? 640 : HZ - 40]}
            b={[d.mode === "sea" ? 1130 + u * 30 : 980 - u * 14, d.mode === "sea" ? 450 : HZ - 160]}
            t={d.t0 + 0.35}
            text={d.label.toUpperCase()}
            size={24}
          />
        ) : null}
        {(d.photo_file || d.cutout_file) && s > d.t0 + 0.4 ? (
          <SvgTape x={58} y={H - 108} text={`${d.cutout_file ? "DOSSIER CUTOUT" : "ARCHIVAL PLATE"} · ${d.label.toUpperCase()}`} t={d.t0 + 0.4} cps={36} size={22} />
        ) : null}
        {d.count_to > 0 && s > d.t0 + 0.7 ? (
          <SvgTape x={W - 96} y={H - 108} text={`${d.count_label.toUpperCase()} · ${countVal.toLocaleString("en-US")}`} t={d.t0 + 0.7} cps={54} size={30} red anchor="end" />
        ) : null}
      </svg>
    </PaperCard>
  );
};
