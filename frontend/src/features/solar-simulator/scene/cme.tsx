"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { AdditiveBlending, BufferAttribute, BufferGeometry, type ShaderMaterial } from "three";

import type { ActiveRegion } from "@/lib/api-client";

import { heliographicDirection, seededRandom, SUN_RADIUS, surfaceAxes } from "../lib/geometry";
import { useDisposable } from "../lib/use-disposable";
import { clock } from "../state/clock";
import { useSimulator } from "../state/store";

const PARTICLES = 9000;
/** Used when a CME is not drawn from reported values. */
const INVENTED_HALF_WIDTH = 36;

const vertexShader = /* glsl */ `
  uniform float uProgress;
  uniform vec3 uForward;
  uniform vec3 uSide;
  uniform vec3 uUp;
  uniform float uPixelRatio;
  uniform float uHalfWidth;
  attribute vec4 aShape;    // share of the half width, angle around it, depth 0-1, part
  attribute vec4 aRandom;   // size, opacity, speed, drift
  varying float vLight;
  varying float vPart;
  void main() {
    float t = uProgress;
    float distance = 0.25 + 15.0 * t * (0.65 + 0.35 * t);        // of the front, from the surface
    float width = mix(0.6, 1.0, smoothstep(0.0, 0.25, t));        // opens up early
    float angle = aShape.x * width * uHalfWidth;
    float speed = 0.93 + 0.14 * aRandom.z;
    float r = distance * aShape.z * speed * mix(1.0, cos(angle), 0.55);
    float around = aShape.y + aRandom.w * 0.6 * t;
    vec3 heading = uForward * cos(angle) + (uSide * cos(around) + uUp * sin(around)) * sin(angle);
    vec3 p = uForward * ${(SUN_RADIUS * 0.97).toFixed(2)} + heading * r;
    vPart = aShape.w;
    float appear = smoothstep(0.0, 0.05, t);
    float fade = 1.0 - smoothstep(0.62, 1.0, t);
    vLight = aRandom.y * appear * fade * mix(1.0, 0.55, smoothstep(0.0, 0.5, t));
    vec4 view = modelViewMatrix * vec4(p, 1.0);
    gl_PointSize = min(80.0, (2.0 + 9.0 * aRandom.x) * (0.8 + 4.0 * t) * uPixelRatio * 9.0 / -view.z);
    gl_Position = projectionMatrix * view;
  }
`;

const fragmentShader = /* glsl */ `
  varying float vLight;
  varying float vPart;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float soft = exp(-d * d * 3.2) * smoothstep(1.0, 0.7, d);
    vec3 color = mix(vec3(0.72, 0.80, 0.86), vec3(1.0, 0.56, 0.28), vPart); // front, core
    gl_FragColor = vec4(color * soft * vLight, 1.0);
  }
`;

/** An illustrative cloud with the three parts often seen: bright front, dark gap, dense core. */
export function Cme({ regions }: { regions: ActiveRegion[] }) {
  const scenario = useSimulator((state) => state.cme);
  if (scenario?.reported) {
    const { id, latitude, longitude, halfWidth } = scenario.reported;
    return <Cloud key={id} latitude={latitude} longitude={longitude} halfWidth={halfWidth} />;
  }
  const origin = regions.find((r) => r.active_region === scenario?.region);
  if (!origin) return null;
  const { active_region, position } = origin;
  return (
    <Cloud
      key={active_region}
      latitude={position.latitude_deg}
      longitude={position.longitude_deg}
      halfWidth={INVENTED_HALF_WIDTH}
    />
  );
}

interface CloudProps {
  latitude: number;
  longitude: number;
  halfWidth: number; // degrees
}

function Cloud({ latitude, longitude, halfWidth }: CloudProps) {
  const material = useRef<ShaderMaterial>(null);

  // Positions are computed in the shader, so nothing is uploaded while the cloud moves.
  const geometry = useDisposable(() => {
    const random = seededRandom(41);
    const shape = new Float32Array(PARTICLES * 4);
    const variation = new Float32Array(PARTICLES * 4);
    for (let i = 0; i < PARTICLES; i++) {
      const kind = random();
      const front = kind < 0.68;
      const core = kind > 0.84;
      const spread = Math.sqrt(random());
      shape[i * 4] = (core ? 0.32 : 1) * spread;
      shape[i * 4 + 1] = random() * Math.PI * 2;
      shape[i * 4 + 2] = front ? 0.9 + 0.1 * random() : core ? 0.36 + 0.24 * random() : 0.1 + 0.75 * random();
      shape[i * 4 + 3] = core ? 1 : 0;
      variation[i * 4] = Math.pow(random(), 3);
      variation[i * 4 + 1] = (front ? 0.3 : core ? 0.42 : 0.1) * (0.3 + 0.7 * random());
      variation[i * 4 + 2] = random();
      variation[i * 4 + 3] = random() - 0.5;
    }
    const result = new BufferGeometry();
    result.setAttribute("position", new BufferAttribute(new Float32Array(PARTICLES * 3), 3));
    result.setAttribute("aShape", new BufferAttribute(shape, 4));
    result.setAttribute("aRandom", new BufferAttribute(variation, 4));
    return result;
  }, []);

  const uniforms = useMemo(() => {
    const forward = heliographicDirection(latitude, longitude);
    const { west, north } = surfaceAxes(forward);
    return {
      uProgress: { value: 0 },
      uPixelRatio: { value: 1 },
      uHalfWidth: { value: (halfWidth * Math.PI) / 180 },
      uForward: { value: forward },
      uSide: { value: west },
      uUp: { value: north },
    };
  }, [latitude, longitude, halfWidth]);

  useFrame(({ gl }) => {
    if (!material.current) return;
    material.current.uniforms.uProgress.value = clock.cme;
    material.current.uniforms.uPixelRatio.value = gl.getPixelRatio();
  });

  return (
    <points geometry={geometry} frustumCulled={false} raycast={() => null}>
      <shaderMaterial
        ref={material}
        uniforms={uniforms}
        vertexShader={vertexShader}
        fragmentShader={fragmentShader}
        blending={AdditiveBlending}
        transparent
        depthWrite={false}
      />
    </points>
  );
}
