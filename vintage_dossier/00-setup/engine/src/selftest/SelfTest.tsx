// Self-test (4 s): proves the PRO stack renders - perspective camera, lamp/blinds/dust, split-flap, paper card,
// living environment (night city + rain + steam train), waving flag, ship, explosion, typewriter tape, grain.
import React from "react";
import { AbsoluteFill } from "remotion";
import { FilmLayer, useSec } from "../styles/dossier/kit";
import { Blinds, Cam3D, CK, DustBeam, Explosion, FlapCell, flipSeq, LampPools, LightGrade, PaperCard, ProDesk, ShipPro, SvgTape } from "../styles/dossier/pro";
import { Flag, WaveRow } from "../styles/dossier/anim";
import { Moon, Rain, SkyEngraved, Skyline, SteamTrain, StreetLamp, VintageCar } from "../styles/dossier/env";

const CAM: CK[] = [{ t: 0, x: 0, y: 0, z: 1.05, tilt: 24, roll: -2 }, { t: 1.3, x: 0, y: 0, z: 1.15, tilt: 20, e: "soft" }, { t: 2.0, x: 1500, y: 60, z: 0.95, tilt: 6, roll: 1, e: "io" }, { t: 4, x: 1520, y: 60, z: 1.02, tilt: 4, e: "soft" }];
const D = "0123456789".split("");
const Y = [flipSeq("1", "2", 0.6, 6, 0.06, D, "a"), flipSeq("9", "0", 0.75, 7, 0.06, D, "b"), flipSeq("8", "2", 0.9, 8, 0.06, D, "c"), flipSeq("1", "6", 1.05, 9, 0.06, D, "d")];
const Scene: React.FC = () => { const { s } = useSec(); const W = 1500, H = 860, HZ = 560;
  return <svg width={W} height={H} style={{ position: "absolute" }}>
    <SkyEngraved w={W} hz={HZ} night /><Moon x={1220} y={150} s={s} />
    <Skyline w={W} hz={HZ} s={s} speed={20} scale={0.7} tone="#4a3e30" seed="far" /><Skyline w={W} hz={HZ} s={s} speed={45} seed="near" />
    <rect y={HZ} width={W} height={H - HZ} fill="#9c8d70" />{[0, 1, 2].map((i) => <WaveRow key={i} y={HZ + 60 + i * 60} x0={0} x1={W} amp={4} wl={120} speed={60} op={0.3} />)}
    <SteamTrain x={1050} y={HZ + 10} s={s} sc={0.75} /><StreetLamp x={260} y={H - 60} s={s} /><VintageCar x={620 + s * 60} y={H - 50} s={s} sc={0.9} />
    <ShipPro x={1300} y={HZ - 4} t={0} size={70} /><Flag x={120} y={H - 70} kind="uk" size={70} raise={[2.2, 2.8]} appear={2.1} id="st" />
    <Explosion x={980} y={HZ - 120} t={2.9} size={0.6} /><Rain w={W} h={H} s={s} />
    <SvgTape x={40} y={60} text="ENGINE OK · PRO STACK" t={2.2} cps={30} size={30} />
  </svg>; };
export const SelfTest: React.FC = () => <AbsoluteFill>
  <Cam3D keys={CAM} shakes={[{ t: 2.9, amp: 14 }]}>
    <ProDesk x0={-2000} y0={-1600} w={6000} h={4000} />
    <LampPools pools={[{ x: 0, y: 0, r: 900 }, { x: 1500, y: 60, r: 1100 }]} />
    <div style={{ position: "absolute", left: -380, top: -170, display: "flex", gap: 12, padding: 24, background: "#120e0b", borderRadius: 24, boxShadow: "30px 40px 60px rgba(0,0,0,0.7)" }}>
      {Y.map((q, i) => <FlapCell key={i} seq={q} w={170} h={250} size={170} />)}</div>
    <PaperCard x={1500} y={60} w={1500} h={860} rot={-1.2} t0={1.6}><Scene /></PaperCard>
    <Blinds x0={-2000} y0={-1600} w={6000} h={4000} />
  </Cam3D>
  <DustBeam /><LightGrade /><FilmLayer vignette={0.35} />
</AbsoluteFill>;
