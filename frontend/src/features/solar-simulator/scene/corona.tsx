"use client";

import { Billboard } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { AdditiveBlending, ShaderMaterial } from "three";

import { SUN_RADIUS } from "../lib/geometry";
import { clock } from "../state/clock";
import { noise } from "./noise.glsl";

const SIZE = SUN_RADIUS * 5;

const vertexShader = /* glsl */ `
  varying vec2 vPoint;
  void main() {
    vPoint = position.xy;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  uniform float uTime;
  varying vec2 vPoint;
  ${noise}
  void main() {
    float height = length(vPoint) / ${SUN_RADIUS.toFixed(1)} - 1.0; // in solar radii
    if (height < -0.05) discard;
    vec2 ray = normalize(vPoint);
    // Noise on the angle only, so structures run outwards like streamers.
    float streamers = fractalNoise(vec3(ray * 2.4, uTime * 0.012));
    float fine = gradientNoise(vec3(ray * 13.0, height * 0.7 - uTime * 0.03));
    float reach = 0.30 + 0.34 * smoothstep(-0.25, 0.4, streamers);
    float light = exp(-max(height, 0.0) / (reach * 0.55)) * (0.75 + 0.35 * fine);
    light *= 0.42 * smoothstep(1.5, 0.5, height);
    gl_FragColor = vec4(mix(vec3(1.0, 0.33, 0.08), vec3(0.85, 0.72, 0.6), smoothstep(0.0, 0.8, height)) * light, 1.0);
    #include <colorspace_fragment>
  }
`;

/** Glow around the Sun: a plane that always faces the camera, partly hidden by the sphere. */
export function Corona() {
  const material = useRef<ShaderMaterial>(null);
  const uniforms = useMemo(() => ({ uTime: { value: 0 } }), []);
  useFrame(() => {
    if (material.current) material.current.uniforms.uTime.value = clock.time;
  });
  return (
    <Billboard>
      <mesh raycast={() => null}>
        <planeGeometry args={[SIZE, SIZE]} />
        <shaderMaterial
          ref={material}
          uniforms={uniforms}
          vertexShader={vertexShader}
          fragmentShader={fragmentShader}
          blending={AdditiveBlending}
          transparent
          depthWrite={false}
        />
      </mesh>
    </Billboard>
  );
}
