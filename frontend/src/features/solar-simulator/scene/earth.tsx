"use client";

import { useTexture } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { AdditiveBlending, type Mesh, SRGBColorSpace, type Texture } from "three";

import { EARTH_POSITION, EARTH_RADIUS } from "../lib/geometry";
import { clock } from "../state/clock";
import { useSimulator } from "../state/store";

const TILT = (23.4 * Math.PI) / 180;

const vertexShader = /* glsl */ `
  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vToCamera;
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vNormalWorld = normalize(mat3(modelMatrix) * normal);
    vToCamera = normalize(cameraPosition - world.xyz);
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

// The Sun is on -x, so sunlight arrives along +x.
const surfaceShader = /* glsl */ `
  uniform sampler2D uDay;
  uniform sampler2D uNight;
  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vToCamera;
  void main() {
    vec3 toSun = vec3(-1.0, 0.0, 0.0);
    vec3 normal = normalize(vNormalWorld);
    float sunHeight = dot(normal, toSun);
    float day = smoothstep(-0.12, 0.22, sunHeight);
    vec3 ground = texture2D(uDay, vUv).rgb;
    float ocean = smoothstep(0.02, 0.12, ground.b - ground.r);
    float glint = pow(max(dot(normalize(toSun + vToCamera), normal), 0.0), 60.0) * ocean;
    vec3 lit = ground * (0.12 + 1.35 * max(sunHeight, 0.0)) + vec3(1.0, 0.9, 0.75) * glint * 0.5;
    vec3 dark = ground * 0.015 + texture2D(uNight, vUv).rgb * vec3(1.0, 0.82, 0.55) * 0.9;
    vec3 color = mix(dark, lit, day);
    float rim = pow(1.0 - max(dot(normal, vToCamera), 0.0), 3.0);
    color += vec3(0.16, 0.36, 0.72) * rim * smoothstep(-0.2, 0.5, sunHeight) * 0.7;
    gl_FragColor = vec4(color, 1.0);
    #include <colorspace_fragment>
  }
`;

// Approximates scattering: blue where the path through the air is long and sunlit, and
// orange near the day-night line.
const airShader = /* glsl */ `
  varying vec3 vNormalWorld;
  varying vec3 vToCamera;
  void main() {
    vec3 normal = normalize(vNormalWorld);
    float edge = 1.0 - max(dot(normal, normalize(vToCamera)), 0.0);
    float air = pow(edge, 2.6) * smoothstep(1.0, 0.72, edge);
    float sunHeight = dot(normal, vec3(-1.0, 0.0, 0.0));
    float day = smoothstep(-0.28, 0.45, sunHeight);
    float dusk = exp(-pow((sunHeight + 0.04) / 0.13, 2.0));
    vec3 color = mix(vec3(0.24, 0.52, 1.0), vec3(1.0, 0.45, 0.2), dusk * 0.6);
    gl_FragColor = vec4(color * air * day * 2.4, 1.0);
    #include <colorspace_fragment>
  }
`;

function useSelectEarth() {
  const select = useSimulator((state) => state.select);
  return {
    onClick: (event: { stopPropagation: () => void }) => {
      event.stopPropagation();
      select({ kind: "earth" });
    },
    onPointerOver: () => void (document.body.style.cursor = "pointer"),
    onPointerOut: () => void (document.body.style.cursor = "auto"),
  };
}

const prepare = (loaded: Texture | Texture[]) => {
  for (const texture of [loaded].flat()) {
    texture.colorSpace = SRGBColorSpace;
    texture.anisotropy = 8;
  }
};

/** Suspends while its textures load, and throws if they cannot be loaded. */
export function Earth() {
  const globe = useRef<Mesh>(null);
  const [day, night] = useTexture(["/textures/earth-day.jpg", "/textures/earth-night.jpg"], prepare);
  const uniforms = useMemo(() => ({ uDay: { value: day }, uNight: { value: night } }), [day, night]);
  useFrame(() => {
    if (globe.current) globe.current.rotation.y = 1.2 + clock.time * 0.05;
  });
  return (
    <group position={EARTH_POSITION}>
      <group rotation={[0, 0, -TILT]}>
        <mesh ref={globe} {...useSelectEarth()}>
          <sphereGeometry args={[EARTH_RADIUS, 64, 64]} />
          <shaderMaterial uniforms={uniforms} vertexShader={vertexShader} fragmentShader={surfaceShader} />
        </mesh>
      </group>
      <mesh raycast={() => null}>
        <sphereGeometry args={[EARTH_RADIUS * 1.045, 64, 64]} />
        <shaderMaterial
          vertexShader={vertexShader}
          fragmentShader={airShader}
          blending={AdditiveBlending}
          transparent
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}

/** Shown while the textures load, and in their place if they fail. */
export function PlainEarth({ failed = false }: { failed?: boolean }) {
  useEffect(() => useSimulator.setState({ earthImageFailed: failed }), [failed]);
  return (
    <group position={EARTH_POSITION}>
      <mesh {...useSelectEarth()}>
        <sphereGeometry args={[EARTH_RADIUS, 48, 48]} />
        <meshBasicMaterial color="#29425c" />
      </mesh>
    </group>
  );
}
