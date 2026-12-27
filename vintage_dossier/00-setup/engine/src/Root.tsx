import React from "react";
import { Composition } from "remotion";
import { SelfTest } from "./selftest/SelfTest";
import { MapStyles } from "./selftest/MapStyles";
import { Falklands1982, DURATION as FALK_DUR } from "./videos/_example-falklands-1982/World";
import { VintageDossierFull, FullVintageSpec } from "./videos/dynamic/World";
import DEFAULT_SPEC from "./videos/dynamic/spec.json";
import { ShotPlayerPoc, V2_POC_TOTAL_FRAMES } from "./videos/v2_poc/ShotPlayerPoc";

export const Root: React.FC = () => <>
  <Composition id="SelfTest" component={SelfTest} width={1920} height={1080} fps={30} durationInFrames={120} />
  <Composition id="MapStyles" component={MapStyles} width={1920} height={1080} fps={30} durationInFrames={180} />
  <Composition id="ExampleFalklands1982" component={Falklands1982} width={1920} height={1080} fps={30} durationInFrames={FALK_DUR} />
  <Composition
    id="VintageDossierFull"
    component={VintageDossierFull}
    width={1920}
    height={1080}
    fps={30}
    defaultProps={{ spec: DEFAULT_SPEC as unknown as FullVintageSpec }}
    durationInFrames={Math.max(360, Math.round((DEFAULT_SPEC as unknown as FullVintageSpec).duration * 30))}
    calculateMetadata={({ props }) => {
      const sp = (props as { spec?: FullVintageSpec }).spec || (DEFAULT_SPEC as unknown as FullVintageSpec);
      return {
        durationInFrames: Math.max(360, Math.round((Number(sp.duration) || 30) * 30)),
      };
    }}
  />
  <Composition id="UimV2ConstantinoplePoc" component={ShotPlayerPoc} width={1920} height={1080} fps={30} durationInFrames={V2_POC_TOTAL_FRAMES} />
</>;
