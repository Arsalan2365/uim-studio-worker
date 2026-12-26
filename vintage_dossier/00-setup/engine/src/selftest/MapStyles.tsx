// Map-style showcase (6 s): proves the VARIETY map styles render - SketchChart, ReliefChart, WarTable + WoodBlock, ThemeGrade.
// Uses the example's geo data (Falklands region). New videos must pick a style that differs from the previous video.
import React from "react";
import { AbsoluteFill } from "remotion";
import { FilmLayer } from "../styles/dossier/kit";
import { Cam3D, CK, fixWinding, LightGrade, PaperCard, ProDesk, P2, SvgTape } from "../styles/dossier/pro";
import { ReliefChart, SketchChart, THEMES, ThemeGrade, WarTable, WoodBlock } from "../styles/dossier/variety";
import GEO from "../videos/_example-falklands-1982/geo.json";
const G = GEO as any; const D = (n: string) => ({ ...G.detail[n], geometry: fixWinding(G.detail[n].geometry) });
const F = [D("Argentina"), D("Chile"), D("Falkland Islands")]; const BOX: [number, number, number, number] = [-70.5, -55.8, -55, -49.8];
const CAM: CK[] = [{ t: 0, x: 0, y: 0, z: 0.82, tilt: 18 }, { t: 1.8, x: 0, y: 0, z: 0.86, tilt: 16, e: "soft" }, { t: 2.3, x: 1900, y: 0, z: 0.82, tilt: 30, e: "io" }, { t: 4.0, x: 1900, y: 0, z: 0.86, tilt: 28, e: "soft" }, { t: 4.5, x: 3800, y: 0, z: 0.82, tilt: 10, e: "io" }, { t: 6, x: 3800, y: 0, z: 0.86, tilt: 8, e: "soft" }];
const W = 1800, H = 1000;
export const MapStyles: React.FC = () => <AbsoluteFill>
  <Cam3D keys={CAM}>
    <ProDesk x0={-2000} y0={-1600} w={8000} h={3600} />
    <PaperCard x={0} y={0} w={W} h={H} t0={0} tape><SketchChart w={W} h={H} box={BOX} features={F} t={0.2} id="sk">{(P) => <SvgTape x={60} y={70} text="SKETCH CHART" t={0.3} size={30} />}</SketchChart></PaperCard>
    <div style={{ position: "absolute", left: 1900 - W / 2, top: -H / 2, width: W, height: H, boxShadow: "30px 50px 80px rgba(0,0,0,0.7)" }}><ReliefChart w={W} h={H} box={BOX} features={F} t={2.3} id="rl">{(P) => <SvgTape x={60} y={70} text="RELIEF CHART" t={2.4} size={30} />}</ReliefChart></div>
    <div style={{ position: "absolute", left: 3800 - W / 2, top: -H / 2, width: W, height: H, boxShadow: "30px 50px 80px rgba(0,0,0,0.7)" }}><WarTable w={W} h={H} box={BOX} features={F} t={4.4} id="wt">{(P) => { const a = P([-66, -52.5]), b = P([-61, -53.6]), c = P([-58.3, -51.9]); return <><WoodBlock pts={[a, b, c] as P2[]} t={4.8} t2={5.8} label="TF-1" /><SvgTape x={60} y={70} text="WAR TABLE" t={4.5} size={30} /></>; }}</WarTable></div>
  </Cam3D>
  <LightGrade /><ThemeGrade theme={THEMES.navalNavy} /><FilmLayer vignette={0.35} />
</AbsoluteFill>;
