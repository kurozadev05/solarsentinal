"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { AdditiveBlending, BufferAttribute, BufferGeometry, type ShaderMaterial } from "three";

import { EARTH_POSITION, MAGNETOPAUSE, seededRandom, SUN_RADIUS } from "../lib/geometry";
import { useDisposable } from "../lib/use-disposable";
import { clock } from "../state/clock";
import { useSimulator } from "../state/store";

const PARTICLES = 2600;
const END = EARTH_POSITION.x + 4;

const vertexShader = /* glsl */ `
  uniform float uTime;
  uniform float uPixelRatio;
  attribute vec4 aSeed; // start, angle from the Sun-Earth line, angle around it, size
  varying float vLight;
  void main() {
    float travel = fract(aSeed.x + uTime * (0.045 + 0.02 * aSeed.w));
    float r = mix(${(SUN_RADIUS * 1.15).toFixed(2)}, ${END.toFixed(1)}, travel);
    float spread = r * tan(aSeed.y);
    // The wind flows around the magnetopause instead of through it.
    float depth = max(0.0, r - ${(EARTH_POSITION.x - MAGNETOPAUSE.nose).toFixed(2)});
    float edge = ${MAGNETOPAUSE.flaring.toFixed(2)};
    spread = sqrt(spread * spread + edge * edge * depth * 1.12);
    vec3 p = vec3(r, spread * cos(aSeed.z), spread * sin(aSeed.z));
    vLight = smoothstep(0.0, 0.08, travel) * smoothstep(1.0, 0.86, travel) * (0.25 + 0.75 * aSeed.w);
    vec4 view = modelViewMatrix * vec4(p, 1.0);
    gl_PointSize = (1.4 + 1.8 * aSeed.w) * uPixelRatio * 12.0 / -view.z;
    gl_Position = projectionMatrix * view;
  }
`;

/** Speed that is drawn when no measurement is at hand. */
const USUAL_SPEED = 400; // km/s

/** A cone of particles towards Earth. Today they move in proportion to the measured speed. The real wind leaves the Sun in every direction. */
export function SolarWind() {
  const material = useRef<ShaderMaterial>(null);
  const geometry = useDisposable(() => {
    const random = seededRandom(5);
    const seed = new Float32Array(PARTICLES * 4);
    for (let i = 0; i < PARTICLES; i++) {
      seed[i * 4] = random();
      seed[i * 4 + 1] = Math.sqrt(random()) * 0.2;
      seed[i * 4 + 2] = random() * Math.PI * 2;
      seed[i * 4 + 3] = random();
    }
    const result = new BufferGeometry();
    result.setAttribute("position", new BufferAttribute(new Float32Array(PARTICLES * 3), 3));
    result.setAttribute("aSeed", new BufferAttribute(seed, 4));
    return result;
  }, []);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uPixelRatio: { value: 1 } }), []);
  const last = useRef(0);
  useFrame(({ gl }) => {
    if (!material.current) return;
    // Added up step by step, so that a new measurement changes the pace without a jump.
    const pace = (useSimulator.getState().windSpeed ?? USUAL_SPEED) / USUAL_SPEED;
    material.current.uniforms.uTime.value += (clock.time - last.current) * pace;
    last.current = clock.time;
    material.current.uniforms.uPixelRatio.value = gl.getPixelRatio();
  });
  return (
    <points geometry={geometry} frustumCulled={false} raycast={() => null}>
      <shaderMaterial
        ref={material}
        uniforms={uniforms}
        vertexShader={vertexShader}
        fragmentShader={/* glsl */ `
          varying float vLight;
          void main() {
            float d = length(gl_PointCoord - 0.5) * 2.0;
            gl_FragColor = vec4(vec3(0.80, 0.76, 0.68) * vLight * smoothstep(1.0, 0.2, d) * 0.55, 1.0);
          }
        `}
        blending={AdditiveBlending}
        transparent
        depthWrite={false}
      />
    </points>
  );
}
