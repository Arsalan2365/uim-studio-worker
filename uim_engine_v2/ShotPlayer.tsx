import React from "react";
import { AbsoluteFill, Audio, Sequence, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { KineticInkText } from "./kinetic";

export type VisualDNAStyle = "cinematic_environment" | "bespoke_motion_graphics" | "editorial_documentary";
export type VisualArchetype =
  | "historical_environment_reconstruction" | "kinetic_thesis" | "geographic_theater"
  | "archival_hero_image" | "mechanical_cutaway" | "data_visualization"
  | "tactical_flow" | "evidence_comparison" | "animated_timeline"
  | "cinematic_montage" | "scientific_simulation";

export interface V2SceneAsset {
  kind: string; query: string; is_synthetic: boolean; presented_as_authentic_archival: boolean; source_label: string;
}
export interface V2SceneNode {
  scene_id: string; narrative_position: number; narration_segment: string;
  start_sec: number; end_sec: number; estimated_duration_sec: number;
  narrative_purpose: string; visual_concept: string;
  visual_archetype: VisualArchetype; visual_dna: VisualDNAStyle;
  asset_requirements: V2SceneAsset[];
  camera: { movement: string; framing: string; fps: number };
  transition: { type: string; duration_sec: number };
  evidence_refs: { title: string; source_type: string }[];
  continuity: { palette_anchor: string; audio_bed: string };
}
export interface V2SceneGraphSpec {
  schema: "uim_scene_graph_v2"; project_id: string; topic: string; niche: string;
  aspect_ratio: "16:9" | "9:16"; fps: number; audio_src?: string; scenes: V2SceneNode[];
}

const DisclosureBadge: React.FC<{ label: string }> = ({ label }) => (
  <div style={{ position: "absolute", top: 32, left: 36, padding: "6px 14px", borderRadius: 4, backgroundColor: "rgba(10, 14, 22, 0.78)", border: "1px solid rgba(212, 175, 110, 0.45)", color: "#e8cfa0", fontFamily: "Liberation Mono, monospace", fontSize: 16, letterSpacing: 1.8, fontWeight: 700 }}>{label}</div>
);

const HistoricalEnvironmentShot: React.FC<{ scene: V2SceneNode; durationInFrames: number }> = ({ scene, durationInFrames }) => {
  const frame = useCurrentFrame();
  const zoom = interpolate(frame, [0, durationInFrames], [1.0, 1.09], { extrapolateRight: "clamp" });
  const mistShift = interpolate(frame, [0, durationInFrames], [-40, 40]);
  return (
    <AbsoluteFill style={{ backgroundColor: "#0c1320", overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: `scale(${zoom})`, background: "radial-gradient(circle at 68% 42%, #e69d4c 0%, #7d4a2f 28%, #263145 62%, #0c1320 100%)" }} />
      <AbsoluteFill style={{ transform: `translateX(${mistShift}px)`, background: "linear-gradient(180deg, rgba(12,19,32,0) 40%, rgba(215,190,150,0.18) 72%, rgba(10,14,22,0.85) 100%)" }} />
      <DisclosureBadge label="SYNTHETIC RECONSTRUCTION · MAY 29, 1453" />
      <div style={{ position: "absolute", bottom: 68, left: 64, right: 64 }}>
        <div style={{ color: "#f4ede0", fontFamily: "Liberation Serif, serif", fontSize: 34, lineHeight: 1.35, textShadow: "0 2px 14px rgba(0,0,0,0.85)" }}>{scene.visual_concept}</div>
      </div>
    </AbsoluteFill>
  );
};

const KineticThesisShot: React.FC<{ scene: V2SceneNode; durationInFrames: number }> = ({ scene, durationInFrames }) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, durationInFrames], [0, 1], { extrapolateRight: "clamp" });
  const day = Math.min(53, Math.max(1, Math.round(1 + progress * 52)));
  return (
    <AbsoluteFill style={{ backgroundColor: "#0b0e14", padding: 90, justifyContent: "center" }}>
      <DisclosureBadge label="EDITORIAL MOTION GRAPHIC" />
      <div style={{ maxWidth: 1120 }}>
        <div style={{ fontFamily: "Liberation Mono, monospace", color: "#d4a85d", fontSize: 22, letterSpacing: 3, marginBottom: 18 }}>SIEGE DAY {String(day).padStart(2, "0")} / 53</div>
        <KineticInkText text="NOT JUST A CITY FALLING" fontSize={68} color="#f4efe6" accentColor="#d4a85d" mode="typewriter" />
        <div style={{ marginTop: 28, color: "#a7b1c2", fontFamily: "Liberation Sans, sans-serif", fontSize: 28, lineHeight: 1.4 }}>{scene.narration_segment}</div>
      </div>
    </AbsoluteFill>
  );
};

const GeographicTheaterShot: React.FC<{ scene: V2SceneNode; durationInFrames: number }> = ({ scene, durationInFrames }) => {
  const frame = useCurrentFrame();
  const scale = interpolate(frame, [0, durationInFrames], [1.0, 1.08], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ backgroundColor: "#0c1828", overflow: "hidden" }}>
      <AbsoluteFill style={{ transform: `scale(${scale})`, background: "radial-gradient(ellipse at 54% 52%, #1d3654 0%, #102136 55%, #09121e 100%)" }} />
      <DisclosureBadge label="PROCEDURAL CARTOGRAPHY · BOSPHORUS & GOLDEN HORN" />
      <div style={{ position: "absolute", bottom: 68, left: 64, right: 64 }}>
        <div style={{ color: "#e6edf7", fontFamily: "Liberation Sans, sans-serif", fontSize: 28 }}>{scene.visual_concept}</div>
      </div>
    </AbsoluteFill>
  );
};

export const ShotPlayer: React.FC<{ spec: V2SceneGraphSpec }> = ({ spec }) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: "#080b10" }}>
      {spec.audio_src ? <Audio src={spec.audio_src} /> : null}
      {spec.scenes.map((scene) => {
        const from = Math.round(scene.start_sec * fps);
        const dur = Math.max(1, Math.round((scene.end_sec - scene.start_sec) * fps));
        return (
          <Sequence key={scene.scene_id} from={from} durationInFrames={dur} name={scene.scene_id}>
            {scene.visual_archetype === "historical_environment_reconstruction" && <HistoricalEnvironmentShot scene={scene} durationInFrames={dur} />}
            {scene.visual_archetype === "kinetic_thesis" && <KineticThesisShot scene={scene} durationInFrames={dur} />}
            {scene.visual_archetype === "geographic_theater" && <GeographicTheaterShot scene={scene} durationInFrames={dur} />}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
