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
  <>
    <Composition
      id="QuranReel"
      component={QuranReel}
      width={1080}
      height={1920}
      fps={FPS}
      durationInFrames={Math.ceil(sample.durationSec * FPS)}
      defaultProps={{ ...(sample as ReelProps), layout: "vertical" as const }}
      calculateMetadata={calculateMetadata}
    />
    <Composition
      id="QuranLong"
      component={QuranReel}
      width={1920}
      height={1080}
      fps={FPS}
      durationInFrames={Math.ceil(sample.durationSec * FPS)}
      defaultProps={{ ...(sample as ReelProps), layout: "horizontal" as const }}
      calculateMetadata={calculateMetadata}
    />
  </>
);
