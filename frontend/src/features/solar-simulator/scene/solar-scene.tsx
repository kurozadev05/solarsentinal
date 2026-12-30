"use client";

import { Line, PerformanceMonitor } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Suspense, useState } from "react";

import { ErrorBoundary } from "@/lib/error-boundary";
import type { ActiveRegion } from "@/lib/api-client";

import { EARTH_POSITION, SCALE_Y } from "../lib/geometry";
import { useSimulator } from "../state/store";
import { ActiveRegions } from "./active-regions";
import { CameraRig } from "./camera-rig";
import { Cme } from "./cme";
import { Corona } from "./corona";
import { Earth, PlainEarth } from "./earth";
import { Flare } from "./flare";
import { LabelProjector } from "./label-projector";
import { ObservedSun, ObservedSunFailed } from "./observed-sun";
import { Magnetosphere } from "./magnetosphere";
import { SimulationClock } from "./simulation-clock";
import { SolarWind } from "./solar-wind";
import { Sun } from "./sun";

const SCALE_END = EARTH_POSITION.x;

export default function SolarScene({ regions }: { regions: ActiveRegion[] }) {
  const paused = useSimulator((state) => state.paused);
  const image = useSimulator((state) => state.surfaceImage);
  const imageFailed = useSimulator((state) => state.surfaceImageFailed);
  const [quality, setQuality] = useState(1);
  const generated = !image || imageFailed;
  return (
    <Canvas
      flat
      camera={{ fov: 34, near: 0.1, far: 200, position: [10, 5, 18] }}
      dpr={[1, 1 + quality]}
      // While paused, draw only when the camera or the selection changes.
      frameloop={paused ? "demand" : "always"}
      gl={{ antialias: true, powerPreference: "high-performance" }}
      fallback={<p>This browser cannot show 3D graphics (WebGL). The panels still work.</p>}
    >
      <PerformanceMonitor onDecline={() => setQuality(0)} onIncline={() => setQuality(1)} flipflops={2} />
      <SimulationClock />
      {generated ? (
        <>
          <Sun regions={regions} />
          <Corona />
        </>
      ) : (
        <ErrorBoundary key={image.image_id} fallback={<ObservedSunFailed />}>
          <Suspense fallback={<Sun regions={regions} />}>
            <ObservedSun image={image} />
          </Suspense>
        </ErrorBoundary>
      )}
      <ActiveRegions regions={regions} drawLoops={generated} />
      <Flare regions={regions} />
      <Cme regions={regions} />
      <SolarWind />
      <Magnetosphere />
      <ErrorBoundary fallback={<PlainEarth failed />}>
        <Suspense fallback={<PlainEarth />}>
          <Earth />
        </Suspense>
      </ErrorBoundary>
      <DistanceScale />
      <CameraRig regions={regions} />
      <LabelProjector regions={regions} />
    </Canvas>
  );
}

/** States the distortion of the drawing where it is visible. */
function DistanceScale() {
  const line = { color: "#7d8688", lineWidth: 1 };
  return (
    <group>
      <Line points={[[0, SCALE_Y, 0], [SCALE_END, SCALE_Y, 0]]} {...line} dashed dashSize={0.16} gapSize={0.12} />
      <Line points={[[0, SCALE_Y - 0.12, 0], [0, SCALE_Y + 0.12, 0]]} {...line} />
      <Line points={[[SCALE_END, SCALE_Y - 0.12, 0], [SCALE_END, SCALE_Y + 0.12, 0]]} {...line} />
    </group>
  );
}
