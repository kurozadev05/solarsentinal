"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import { ShaderMaterial, Vector3, Vector4 } from "three";

import type { ActiveRegion } from "@/lib/api-client";

import { angularRadius, heliographicDirection, SUN_RADIUS } from "../lib/geometry";
import { clock } from "../state/clock";
import { useSimulator } from "../state/store";
import { noise } from "./noise.glsl";

const MAX_REGIONS = 8;

const vertexShader = /* glsl */ `
  varying vec3 vDirection;
  varying vec3 vNormalView;
  varying vec3 vToCamera;
  void main() {
    vDirection = normalize(position);
    vNormalView = normalMatrix * normal;
    vec4 view = modelViewMatrix * vec4(position, 1.0);
    vToCamera = -view.xyz;
    gl_Position = projectionMatrix * view;
  }
`;

const fragmentShader = /* glsl */ `
  uniform float uTime;
  uniform vec4 uRegions[${MAX_REGIONS}]; // direction, angular radius (0 = unused)
  uniform vec3 uFlareDirection;
  uniform float uFlare;
  varying vec3 vDirection;
  varying vec3 vNormalView;
  varying vec3 vToCamera;
  ${noise}

  // False colour from cool to hot, in the manner of extreme-ultraviolet images.
  vec3 heat(float t) {
    vec3 c = mix(vec3(0.10, 0.008, 0.002), vec3(0.62, 0.085, 0.008), smoothstep(0.0, 0.42, t));
    c = mix(c, vec3(1.0, 0.36, 0.035), smoothstep(0.35, 0.72, t));
    c = mix(c, vec3(1.0, 0.80, 0.42), smoothstep(0.70, 1.0, t));
    return mix(c, vec3(1.0, 0.97, 0.88), smoothstep(1.0, 1.6, t));
  }

  void main() {
    vec3 p = vDirection;
    float t = uTime * 0.05;

    // Large slow structure, bent by a second noise so that it does not look like clouds.
    vec3 warp = vec3(fractalNoise(p * 2.6 + t), fractalNoise(p * 2.6 + 9.2 - t), fractalNoise(p * 2.6 + 4.7));
    float large = fractalNoise(p * 4.0 + warp * 1.7 + t * 0.6);
    // Threads: ridges of noise. Grains: fine cells that change faster.
    float threads = 1.0 - abs(gradientNoise(p * 13.0 + warp * 5.0 - t * 1.4)) * 2.6;
    float grains = gradientNoise(p * 46.0 + warp * 2.0 + vec3(0.0, t * 7.0, 0.0));
    float heatLevel = 0.47 + large * 0.62 + threads * 0.14 + grains * 0.17;

    // Active regions: bright surroundings with a pair of dark spots, wider than in reality.
    for (int i = 0; i < ${MAX_REGIONS}; i++) {
      float radius = uRegions[i].w;
      if (radius <= 0.0) continue;
      vec3 center = uRegions[i].xyz;
      vec3 west = normalize(cross(vec3(0.0, 1.0, 0.0), center));
      float ragged = 1.0 + 0.55 * gradientNoise(p * 24.0 + float(i) * 7.0 + t * 0.7);
      float d = distance(p, center) / (radius * ragged);
      heatLevel += exp(-d * d * 0.34) * (0.42 + 0.3 * threads);
      // The leading spot (west) is compact. The trailing one is broken up and further from
      // the equator, as is usual.
      vec3 poleward = normalize(cross(center, west)) * sign(center.y);
      float grain = gradientNoise(p * 34.0 + float(i) * 13.0);
      float leading = exp(-pow(distance(p, center + west * radius * 0.6) / (radius * 0.42), 2.0));
      float trailing = exp(-pow(distance(p, center - west * radius * 0.7 + poleward * radius * 0.22) / (radius * 0.6), 2.0));
      float spot = max(smoothstep(0.42, 0.62, leading + grain * 0.35),
                       smoothstep(0.62, 0.80, trailing * 0.8 + grain * 0.95));
      heatLevel = mix(heatLevel, 0.13 + 0.08 * threads, spot * 0.9);
    }

    float glow = distance(p, uFlareDirection);
    heatLevel += uFlare * (0.9 * exp(-glow * glow * 300.0) + 0.3 * exp(-glow * glow * 26.0));

    // Limb darkening: at the edge we see higher, cooler layers.
    float mu = clamp(dot(normalize(vNormalView), normalize(vToCamera)), 0.0, 1.0);
    vec3 color = heat(heatLevel) * (0.42 + 0.58 * pow(mu, 0.55));
    color += vec3(1.0, 0.30, 0.05) * pow(1.0 - mu, 4.0) * 0.55; // thin glowing layer above it
    gl_FragColor = vec4(color, 1.0);
    #include <colorspace_fragment>
  }
`;

interface SunProps {
  regions: ActiveRegion[];
}

export function Sun({ regions }: SunProps) {
  const material = useRef<ShaderMaterial>(null);
  const select = useSimulator((state) => state.select);

  const uniforms = useMemo(() => {
    const packed = Array.from({ length: MAX_REGIONS }, () => new Vector4(0, 0, 0, 0)); // w = 1 by default
    regions.slice(0, MAX_REGIONS).forEach((region, i) => {
      const { latitude_deg, longitude_deg } = region.position;
      const direction = heliographicDirection(latitude_deg, longitude_deg);
      // A region without a measured area gets a small standard size.
      const area = region.observation?.measurements.sharp_area_acr ?? 300;
      packed[i].set(direction.x, direction.y, direction.z, 2.4 * angularRadius(area));
    });
    return {
      uTime: { value: 0 },
      uRegions: { value: packed },
      uFlareDirection: { value: new Vector3(0, 1, 0) },
      uFlare: { value: 0 },
    };
  }, [regions]);

  useFrame(() => {
    if (!material.current) return;
    const current = material.current.uniforms;
    current.uTime.value = clock.time;
    const { flare } = useSimulator.getState();
    const origin = flare && regions.find((r) => r.active_region === flare.region);
    current.uFlare.value = origin ? flareBrightness(clock.flare) : 0;
    if (origin) {
      const { latitude_deg, longitude_deg } = origin.position;
      current.uFlareDirection.value.copy(heliographicDirection(latitude_deg, longitude_deg));
    }
  });

  return (
    <mesh
      onClick={(event) => {
        event.stopPropagation();
        select({ kind: "sun" });
      }}
    >
      <sphereGeometry args={[SUN_RADIUS, 96, 96]} />
      <shaderMaterial
        ref={material}
        key={regions.length}
        uniforms={uniforms}
        vertexShader={vertexShader}
        fragmentShader={fragmentShader}
      />
    </mesh>
  );
}

/** Fast rise and slow decay, the typical shape of a flare's X-ray light curve. */
export function flareBrightness(progress: number): number {
  const rise = Math.min(1, Math.max(0, (progress - 0.1) / 0.14));
  const decay = Math.exp(-Math.max(0, progress - 0.24) * 5);
  return rise * rise * decay * Math.min(1, (1 - progress) * 8);
}
