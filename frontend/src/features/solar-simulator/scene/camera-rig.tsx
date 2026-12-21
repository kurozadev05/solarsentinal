"use client";

import { OrbitControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import { type PerspectiveCamera, Vector3 } from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

import type { ActiveRegion } from "@/lib/api-client";

import { EARTH_POSITION, heliographicDirection } from "../lib/geometry";
import { type Selection, selectedRegion, useSimulator } from "../state/store";

interface View {
  position: Vector3;
  target: Vector3;
}

const OVERVIEW_DIRECTION = new Vector3(0.3, 0.24, 1).normalize();

/** The whole scene, as far away as the shape of the window requires. */
function overview(aspect: number, fov: number): View {
  const target = new Vector3(7, -0.4, 0);
  const halfHeight = Math.max(4.3, 10.4 / aspect);
  const distance = halfHeight / Math.tan((fov * Math.PI) / 360);
  return { target, position: target.clone().addScaledVector(OVERVIEW_DIRECTION, distance) };
}

function viewOf(selection: Selection, regions: ActiveRegion[], aspect: number, fov: number): View {
  const closer = Math.max(1, 1.25 / aspect); // step back in narrow windows
  const number = selectedRegion(selection);
  const region = regions.find((r) => r.active_region === number);
  if (region) {
    // From the side, so that loops stand out against the dark background.
    const direction = heliographicDirection(region.position.latitude_deg, region.position.longitude_deg);
    const position = direction
      .clone()
      .add(new Vector3(0.1, 0.28, 0.85))
      .setLength(5.4 * closer);
    return { target: direction.multiplyScalar(1.75), position };
  }
  if (selection.kind === "earth") {
    const target = EARTH_POSITION.clone().add(new Vector3(0.7, 0, 0));
    return { target, position: target.clone().add(new Vector3(-2.6, 1.7, 7.4).multiplyScalar(closer)) };
  }
  if (selection.kind === "sun") {
    return { target: new Vector3(), position: new Vector3(3.2, 1.5, 8.4).multiplyScalar(closer) };
  }
  return overview(aspect, fov);
}

/** Orbit controls, plus a short move to whatever is selected. Dragging cancels the move. */
export function CameraRig({ regions }: { regions: ActiveRegion[] }) {
  const controls = useRef<OrbitControlsImpl>(null);
  const move = useRef<View | null>(null);
  const camera = useThree((state) => state.camera) as PerspectiveCamera;
  const aspect = useThree((state) => state.size.width / state.size.height);
  const invalidate = useThree((state) => state.invalidate);
  const latest = useRef({ regions, aspect });
  const atOverview = useRef(true);

  useEffect(() => {
    latest.current = { regions, aspect };
  }, [regions, aspect]);

  // Show the whole scene, and fit it again when the window changes shape. Once the person
  // has moved the camera or selected something, leave their view alone.
  useEffect(() => {
    if (!atOverview.current) return;
    const view = overview(aspect, camera.fov);
    camera.position.copy(view.position);
    controls.current?.target.copy(view.target);
    controls.current?.update();
    move.current = null;
  }, [camera, aspect]);

  useEffect(
    () =>
      useSimulator.subscribe((state, previous) => {
        const { regions, aspect } = latest.current;
        if (state.cameraResets !== previous.cameraResets) {
          move.current = overview(aspect, camera.fov);
          atOverview.current = true;
        } else if (state.selection !== previous.selection) {
          move.current = viewOf(state.selection, regions, aspect, camera.fov);
          atOverview.current = state.selection.kind === "cme";
        }
        invalidate();
      }),
    [camera, invalidate],
  );

  useFrame((_, delta) => {
    if (!move.current || !controls.current) return;
    const step = 1 - Math.exp(-Math.min(delta, 0.1) * 4);
    camera.position.lerp(move.current.position, step);
    controls.current.target.lerp(move.current.target, step);
    controls.current.update();
    if (camera.position.distanceTo(move.current.position) < 0.01) move.current = null;
    invalidate();
  });

  return (
    <OrbitControls
      ref={controls}
      enablePan={false}
      minDistance={3.2}
      maxDistance={60}
      onStart={() => {
        atOverview.current = false;
        move.current = null;
      }}
    />
  );
}
