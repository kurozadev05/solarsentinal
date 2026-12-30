"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo } from "react";
import { Vector3 } from "three";

import type { ActiveRegion } from "@/lib/api-client";

import {
  angularRadius,
  EARTH_POSITION,
  EARTH_RADIUS,
  heliographicDirection,
  SCALE_Y,
  SUN_RADIUS,
  surfaceAxes,
} from "../lib/geometry";
import { labelElements, regionLabel } from "../lib/labels";

interface Anchor {
  id: string;
  point: Vector3;
  /** Set for points on the Sun, to hide the label when they are on the far side. */
  direction?: Vector3;
}

const projected = new Vector3();
const toCamera = new Vector3();

/** Moves the HTML labels, which live outside the canvas, to their points in the scene. */
export function LabelProjector({ regions }: { regions: ActiveRegion[] }) {
  const anchors = useMemo(() => {
    const list: Anchor[] = [
      { id: "earth", point: EARTH_POSITION.clone().add(new Vector3(0, -EARTH_RADIUS * 1.45, 0)) },
      { id: "scale", point: new Vector3((EARTH_POSITION.x + SUN_RADIUS) / 2, SCALE_Y - 0.45, 0) },
    ];
    for (const region of regions) {
      const { latitude_deg, longitude_deg } = region.position;
      const direction = heliographicDirection(latitude_deg, longitude_deg);
      const { north } = surfaceAxes(direction);
      // Alternate above and below, because neighbouring regions would cover each other's number.
      const side = list.length % 2 ? -1 : 1;
      const point = direction
        .clone()
        .multiplyScalar(SUN_RADIUS)
        .addScaledVector(north, side * markerRadius(region) * 1.35);
      list.push({ id: regionLabel(region.active_region), point, direction });
    }
    return list;
  }, [regions]);

  useFrame(({ camera, size }) => {
    for (const { id, point, direction } of anchors) {
      const element = labelElements.get(id);
      if (!element) continue;
      projected.copy(point).project(camera);
      let visible = projected.z < 1;
      if (direction) {
        toCamera.copy(camera.position).addScaledVector(direction, -SUN_RADIUS);
        visible &&= toCamera.dot(direction) > 0;
      }
      const x = ((projected.x + 1) / 2) * size.width;
      const y = ((1 - projected.y) / 2) * size.height;
      element.style.visibility = visible ? "visible" : "hidden";
      element.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`;
    }
  });
  return null;
}

/** Radius of the ring around a region. A region without a measured area gets a standard size. */
export function markerRadius(region: ActiveRegion): number {
  const area = region.observation?.measurements.sharp_area_acr ?? 300;
  return SUN_RADIUS * 2.4 * angularRadius(area) * 1.55;
}
