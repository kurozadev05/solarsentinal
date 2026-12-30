"use client";

import { Line } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { Matrix4, Quaternion, Vector3 } from "three";

import type { ActiveRegion } from "@/lib/api-client";

import {
  heliographicDirection,
  seededRandom,
  SUN_RADIUS,
  surfaceAxes,
} from "../lib/geometry";
import { useDisposable } from "../lib/use-disposable";
import { clock } from "../state/clock";
import { selectedRegion, useSimulator } from "../state/store";
import { createLoop, createPlasmaMaterial, type LoopShape } from "./loops";
import { markerRadius } from "./label-projector";

interface ActiveRegionsProps {
  regions: ActiveRegion[];
  /** Off while a real image covers the Sun, so that nothing invented is mixed with it. */
  drawLoops: boolean;
}

export function ActiveRegions({ regions, drawLoops }: ActiveRegionsProps) {
  return regions.map((region) => (
    <RegionMarker key={region.active_region} region={region} drawLoops={drawLoops} />
  ));
}

function RegionMarker({ region, drawLoops }: { region: ActiveRegion; drawLoops: boolean }) {
  const select = useSimulator((state) => state.select);
  const selected = useSimulator((s) => selectedRegion(s.selection) === region.active_region);
  const { latitude_deg, longitude_deg } = region.position;
  const radius = markerRadius(region);

  const { direction, orientation, ring } = useMemo(() => {
    const direction = heliographicDirection(latitude_deg, longitude_deg);
    const ring = Array.from({ length: 65 }, (_, i) => {
      const angle = (i / 64) * Math.PI * 2;
      return [Math.cos(angle) * radius, Math.sin(angle) * radius, 0] as [number, number, number];
    });
    // Local axes: x to solar west, y to solar north, z outwards.
    const { west, north } = surfaceAxes(direction);
    const axes = new Matrix4().makeBasis(west, north, direction);
    return { direction, orientation: new Quaternion().setFromRotationMatrix(axes), ring };
  }, [latitude_deg, longitude_deg, radius]);

  const choose = () => select({ kind: "region", region: region.active_region });
  return (
    <group>
      <group position={direction.clone().multiplyScalar(SUN_RADIUS * 1.012)} quaternion={orientation}>
        <mesh
          onClick={(event) => {
            event.stopPropagation();
            choose();
          }}
          onPointerOver={() => (document.body.style.cursor = "pointer")}
          onPointerOut={() => (document.body.style.cursor = "auto")}
        >
          <circleGeometry args={[radius * 1.2, 32]} />
          <meshBasicMaterial transparent opacity={0} depthWrite={false} />
        </mesh>
        {/* Solid line: this position was observed. */}
        <Line points={ring} color={selected ? "#ffffff" : "#b9c4c4"} lineWidth={selected ? 2.4 : 1.2} />
      </group>
      {drawLoops && <QuietLoops direction={direction} size={radius} seed={region.active_region} />}
    </group>
  );
}

/** Faint loops above a region, for orientation. Their shape is invented. */
function QuietLoops({ direction, size, seed }: { direction: Vector3; size: number; seed: number }) {
  const material = useDisposable(createPlasmaMaterial, []);
  const loops = useDisposable(() => {
    const random = seededRandom(seed);
    const items = Array.from({ length: 5 }, (_, i) => {
      const shape: LoopShape = {
        offset: (i - 2) * size * 0.2,
        twist: (random() - 0.5) * 0.9,
        lean: (random() - 0.5) * 0.7,
        halfWidth: size * (0.45 + random() * 0.3),
        height: size * (0.5 + random() * 0.75),
        thickness: 0.005,
      };
      return createLoop(direction, shape);
    });
    return { items, dispose: () => items.forEach((item) => item.dispose()) };
  }, [direction, size, seed]);
  const timeRef = useRef(material);
  useFrame(() => {
    timeRef.current.uniforms.uTime.value = clock.time * 0.4 + seed;
  });
  return loops.items.map((geometry) => (
    <mesh key={geometry.uuid} geometry={geometry} material={material} raycast={() => null} />
  ));
}
