"use client";

import { Billboard } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  type Group,
  type Mesh,
  type ShaderMaterial,
  Vector3,
} from "three";

import type { ActiveRegion } from "@/lib/api-client";

import { heliographicDirection, seededRandom, SUN_RADIUS, surfaceAxes } from "../lib/geometry";
import { useDisposable } from "../lib/use-disposable";
import { clock } from "../state/clock";
import { useSimulator } from "../state/store";
import { createLoop, createPlasmaMaterial } from "./loops";
import { flareBrightness } from "./sun";

const LOOPS = 46;
const STRANDS = 7;
const SPARKS = 700;

/**
 * An illustrative flare in the order seen in real ones: a strand rises and breaks away, light
 * flashes at the feet, then loops form one after another, each higher, and cool.
 */
export function Flare({ regions }: { regions: ActiveRegion[] }) {
  const region = useSimulator((state) => state.flare?.region);
  const origin = regions.find((r) => r.active_region === region);
  if (!origin) return null;
  const { latitude_deg, longitude_deg } = origin.position;
  return <FlareAnimation key={region} latitude={latitude_deg} longitude={longitude_deg} />;
}

const smooth = (from: number, to: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - from) / (to - from)));
  return t * t * (3 - 2 * t);
};

function FlareAnimation({ latitude, longitude }: { latitude: number; longitude: number }) {
  const direction = useMemo(() => heliographicDirection(latitude, longitude), [latitude, longitude]);

  const arcade = useDisposable(() => {
    const random = seededRandom(7);
    const loops = Array.from({ length: LOOPS }, (_, i) => {
      const position = i / (LOOPS - 1) - 0.5;
      const layer = random();
      const geometry = createLoop(direction, {
        offset: position * 0.66 + (random() - 0.5) * 0.03,
        twist: 0.2 + (random() - 0.5) * 0.14,
        lean: (random() - 0.5) * 0.12,
        halfWidth: 0.13 + layer * 0.17,
        height: 0.16 + layer * 0.46 * (1 - position * position * 1.6),
        thickness: 0.0035 + random() * 0.0025,
      });
      // Low loops first, high loops later.
      return { geometry, material: createPlasmaMaterial(), appears: 0.17 + layer * 0.3 };
    });
    return {
      loops,
      dispose: () =>
        loops.forEach((loop) => {
          loop.geometry.dispose();
          loop.material.dispose();
        }),
    };
  }, [direction]);

  // The escaping strand is a loose bundle of threads.
  const strand = useDisposable(() => {
    const random = seededRandom(11);
    const threads = Array.from({ length: STRANDS }, () =>
      createLoop(direction, {
        offset: (random() - 0.5) * 0.07,
        twist: 1.35 + (random() - 0.5) * 0.12,
        lean: (random() - 0.5) * 0.3,
        halfWidth: 0.27 + random() * 0.05,
        height: 0.2 + random() * 0.07,
        thickness: 0.006,
      }),
    );
    return { threads, dispose: () => threads.forEach((thread) => thread.dispose()) };
  }, [direction]);
  const strandMaterial = useDisposable(createPlasmaMaterial, []);
  const strandGroup = useRef<Group>(null);
  const flash = useRef<Mesh>(null);
  const flashMaterial = useRef<ShaderMaterial>(null);
  const parts = useRef({ arcade, strandMaterial });

  const flashUniforms = useMemo(() => ({ uLight: { value: 0 } }), []);

  useFrame(() => {
    const t = clock.flare;
    const light = flareBrightness(t);
    for (const { material, appears } of parts.current.arcade.loops) {
      const age = t - appears;
      material.uniforms.uTime.value = clock.time;
      material.uniforms.uFilled.value = smooth(0, 0.1, age);
      material.uniforms.uHeat.value = Math.exp(-Math.max(0, age) * 5);
      material.uniforms.uBrightness.value =
        age < 0 ? 0 : 0.62 * Math.exp(-Math.max(0, age - 0.05) * 2.6) * (1 - smooth(0.88, 1, t));
    }
    // The strand lifts slowly, then escapes.
    const lift = smooth(0, 0.14, t) * 0.12 + Math.pow(Math.max(0, t - 0.1), 1.6) * 9;
    strandGroup.current?.position.copy(direction).multiplyScalar(lift);
    strandGroup.current?.scale.setScalar(1 + lift * 0.25); // it swells as it rises
    const uniforms = parts.current.strandMaterial.uniforms;
    uniforms.uTime.value = clock.time;
    uniforms.uHeat.value = 0.15 + light * 0.45;
    uniforms.uTaper.value = smooth(0.08, 0.2, t);
    uniforms.uBrightness.value = 0.55 * smooth(0, 0.05, t) * (1 - smooth(0.24, 0.42, t));
    if (flash.current && flashMaterial.current) {
      flashMaterial.current.uniforms.uLight.value = light;
      flash.current.scale.setScalar(0.3 + light * 0.55);
    }
  });

  return (
    <group>
      {arcade.loops.map((loop) => (
        <mesh key={loop.geometry.uuid} geometry={loop.geometry} material={loop.material} raycast={() => null} />
      ))}
      <group ref={strandGroup}>
        {strand.threads.map((thread) => (
          <mesh key={thread.uuid} geometry={thread} material={strandMaterial} raycast={() => null} />
        ))}
      </group>
      <Billboard position={direction.clone().multiplyScalar(SUN_RADIUS * 1.08)}>
        <mesh ref={flash} raycast={() => null}>
          <planeGeometry args={[2, 2]} />
          <shaderMaterial
            ref={flashMaterial}
            uniforms={flashUniforms}
            vertexShader={`varying vec2 vUv; void main() { vUv = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`}
            fragmentShader={`uniform float uLight; varying vec2 vUv; void main() { float d = length(vUv); float g = exp(-d * d * 9.0) * smoothstep(1.0, 0.6, d); gl_FragColor = vec4(vec3(1.0, 0.86, 0.68) * g * uLight, 1.0); }`}
            blending={AdditiveBlending}
            transparent
            depthWrite={false}
          />
        </mesh>
      </Billboard>
      <Sparks direction={direction} />
    </group>
  );
}

/** Plasma thrown up from the feet. Some of it falls back along curved paths. */
function Sparks({ direction }: { direction: Vector3 }) {
  const material = useRef<ShaderMaterial>(null);
  const geometry = useDisposable(() => {
    const random = seededRandom(23);
    const { west, north } = surfaceAxes(direction);
    const start = new Float32Array(SPARKS * 3);
    const velocity = new Float32Array(SPARKS * 3);
    const seed = new Float32Array(SPARKS * 2);
    const v = new Vector3();
    for (let i = 0; i < SPARKS; i++) {
      v.copy(direction).multiplyScalar(SUN_RADIUS);
      v.addScaledVector(north, (random() - 0.5) * 0.55).addScaledVector(west, (random() - 0.5) * 0.34);
      v.toArray(start, i * 3);
      v.copy(direction).multiplyScalar(0.8 + random() * 2);
      v.addScaledVector(north, (random() - 0.5) * 1.2).addScaledVector(west, (random() - 0.5) * 1.2);
      v.toArray(velocity, i * 3);
      seed[i * 2] = random() * 0.35;
      seed[i * 2 + 1] = random();
    }
    const result = new BufferGeometry();
    result.setAttribute("position", new BufferAttribute(start, 3));
    result.setAttribute("aVelocity", new BufferAttribute(velocity, 3));
    result.setAttribute("aSeed", new BufferAttribute(seed, 2));
    return result;
  }, [direction]);
  const uniforms = useMemo(
    () => ({ uProgress: { value: 0 }, uUp: { value: direction.clone() } }),
    [direction],
  );
  useFrame(() => {
    if (material.current) material.current.uniforms.uProgress.value = clock.flare;
  });
  return (
    <points geometry={geometry} frustumCulled={false} raycast={() => null}>
      <shaderMaterial
        ref={material}
        uniforms={uniforms}
        vertexShader={/* glsl */ `
          uniform float uProgress;
          uniform vec3 uUp;
          attribute vec3 aVelocity;
          attribute vec2 aSeed;
          varying float vLight;
          void main() {
            float age = (uProgress - 0.14 - aSeed.x) / 0.38;
            float alive = step(0.0, age) * step(age, 1.0);
            vec3 p = position + aVelocity * age * 0.9 - uUp * age * age * 1.35;
            if (length(p) < ${SUN_RADIUS.toFixed(1)}) alive = 0.0;
            vLight = alive * (1.0 - age) * (0.35 + 0.65 * aSeed.y);
            vec4 view = modelViewMatrix * vec4(p, 1.0);
            gl_PointSize = (6.0 + 12.0 * aSeed.y) * (1.0 - 0.5 * age) * 5.0 / -view.z * alive;
            gl_Position = projectionMatrix * view;
          }
        `}
        fragmentShader={/* glsl */ `
          varying float vLight;
          void main() {
            float d = length(gl_PointCoord - 0.5) * 2.0;
            gl_FragColor = vec4(vec3(1.0, 0.55, 0.2) * vLight * smoothstep(1.0, 0.1, d) * 0.8, 1.0);
          }
        `}
        blending={AdditiveBlending}
        transparent
        depthWrite={false}
      />
    </points>
  );
}
