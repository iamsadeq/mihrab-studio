import { Composition, type CalculateMetadataFunction } from "remotion";
import { QuranReel } from "./QuranReel";
import type { ReelProps } from "./types";
import sample from "./sample-props.json";

const FPS = 30;

const calculateMetadata: CalculateMetadataFunction<ReelProps> = ({ props }) => ({
  durationInFrames: Math.ceil(props.durationSec * FPS),
  defaultOutName: props.job,
});

export const RemotionRoot: React.FC = () => (
  <Composition
    id="QuranReel"
    component={QuranReel}
    width={1080}
    height={1920}
    fps={FPS}
    durationInFrames={Math.ceil(sample.durationSec * FPS)}
    defaultProps={sample as ReelProps}
    calculateMetadata={calculateMetadata}
  />
);
