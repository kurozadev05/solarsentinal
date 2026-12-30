"use client";

import { useTexture } from "@react-three/drei";
import { useEffect, useMemo } from "react";
import { type Texture, Vector2, Vector3 } from "three";

import type { SolarImage } from "@/lib/nasa-api";

import { SUN_RADIUS, solarTilt } from "../lib/geometry";
import { useSimulator } from "../state/store";

const vertexShader = /* glsl */ `
  varying vec3 vDirection;
  void main() {
    vDirection = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

// Each point takes the colour of the image pixel in front of it, as seen from Earth. This is
// only a projection: height, depth and the far side are not in the image.
const fragmentShader = /* glsl */ `
  uniform sampler2D uImage;
  uniform vec2 uCenter;
  uniform vec2 uRadius;
  uniform vec3 uTowardsEarth;
  uniform vec3 uNorth;
  uniform vec3 uWest;
  varying vec3 vDirection;
  void main() {
    vec3 p = normalize(vDirection);
    if (dot(p, uTowardsEarth) < 0.0) {
      float stripe = step(0.5, fract((gl_FragCoord.x + gl_FragCoord.y) / 14.0));
      gl_FragColor = vec4(vec3(0.030 + 0.022 * stripe), 1.0);
    } else {
      vec2 onDisk = vec2(dot(p, uWest), dot(p, uNorth));
      gl_FragColor = vec4(texture2D(uImage, uCenter + onDisk * uRadius).rgb, 1.0);
    }
    #include <colorspace_fragment>
  }
`;

const prepare = (loaded: Texture | Texture[]) => {
  for (const texture of [loaded].flat()) {
    texture.colorSpace = "srgb";
    texture.anisotropy = 8;
  }
};

export function ObservedSun({ image }: { image: SolarImage }) {
  const select = useSimulator((state) => state.select);
  const texture = useTexture(`${image.file_url}?width=2048`, prepare);
  const uniforms = useMemo(() => {
    const { width_px, height_px, center_x_px, center_y_px, solar_radius_px } = image.geometry;
    const radius = solar_radius_px ?? 0;
    const tilt = solarTilt(image.observed_at);
    return {
      uImage: { value: texture },
      uCenter: { value: new Vector2(center_x_px / width_px, center_y_px / height_px) },
      uRadius: { value: new Vector2(radius / width_px, radius / height_px) },
      // Earth is on +x. Seen from there, the solar axis (+y) leans by the tilt.
      uTowardsEarth: { value: new Vector3(Math.cos(tilt), Math.sin(tilt), 0) },
      uNorth: { value: new Vector3(-Math.sin(tilt), Math.cos(tilt), 0) },
      uWest: { value: new Vector3(0, 0, -1) },
    };
  }, [image, texture]);
  return (
    <mesh
      onClick={(event) => {
        event.stopPropagation();
        select({ kind: "sun" });
      }}
    >
      <sphereGeometry args={[SUN_RADIUS, 96, 96]} />
      <shaderMaterial
        key={image.image_id}
        uniforms={uniforms}
        vertexShader={vertexShader}
        fragmentShader={fragmentShader}
      />
    </mesh>
  );
}

/** Tells the page that the image file could not be loaded, which brings back the drawing. */
export function ObservedSunFailed() {
  useEffect(() => useSimulator.setState({ surfaceImageFailed: true }), []);
  return null;
}
