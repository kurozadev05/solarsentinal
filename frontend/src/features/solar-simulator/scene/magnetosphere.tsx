"use client";

import { DoubleSide } from "three";
import { AdditiveBlending, BufferAttribute, BufferGeometry, LatheGeometry, Vector2 } from "three";

import { EARTH_POSITION, EARTH_RADIUS, MAGNETOPAUSE } from "../lib/geometry";
import { useDisposable } from "../lib/use-disposable";

const TAIL = 4.6;

/** Dipole field lines, squeezed on the side of the Sun (-x) and drawn out into a tail (+x). */
function createFieldLines(): BufferGeometry {
  const points: number[] = [];
  const steps = 56;
  for (const shell of [1.75, 2.35, 3.1, 4.2]) {
    for (let m = 0; m < 12; m++) {
      const meridian = (m / 12) * Math.PI * 2;
      const limit = Math.acos(Math.sqrt(1 / shell)); // latitude where the line meets the ground
      let previous: [number, number, number] | null = null;
      for (let i = 0; i <= steps; i++) {
        const latitude = -limit + (2 * limit * i) / steps;
        const r = shell * Math.cos(latitude) ** 2 * EARTH_RADIUS;
        const across = r * Math.cos(latitude);
        let x = across * Math.cos(meridian);
        const z = across * Math.sin(meridian);
        const y = r * Math.sin(latitude);
        const away = Math.max(0, (r - EARTH_RADIUS) / EARTH_RADIUS);
        x = x < 0 ? x / (1 + 0.2 * away) : x * (1 + 0.34 * away);
        const point: [number, number, number] = [x, y, z];
        if (previous) points.push(...previous, ...point);
        previous = point;
      }
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(new Float32Array(points), 3));
  return geometry;
}

/** The magnetopause: a paraboloid around Earth, the same one that deflects the solar wind. */
function createMagnetopause(): BufferGeometry {
  const profile = Array.from({ length: 48 }, (_, i) => {
    const depth = (i / 47) ** 2 * (MAGNETOPAUSE.nose + TAIL);
    return new Vector2(MAGNETOPAUSE.flaring * Math.sqrt(depth), depth);
  });
  const geometry = new LatheGeometry(profile, 72);
  geometry.rotateZ(-Math.PI / 2); // axis from +y to +x
  geometry.translate(-MAGNETOPAUSE.nose, 0, 0);
  return geometry;
}

export function Magnetosphere() {
  const lines = useDisposable(createFieldLines, []);
  const boundary = useDisposable(createMagnetopause, []);
  return (
    <group position={EARTH_POSITION}>
      <lineSegments geometry={lines} raycast={() => null}>
        <lineBasicMaterial color="#7fa3b5" transparent opacity={0.34} depthWrite={false} />
      </lineSegments>
      <mesh geometry={boundary} raycast={() => null}>
        <shaderMaterial
          vertexShader={/* glsl */ `
            varying vec3 vNormalView;
            varying vec3 vView;
            varying float vDepth;
            void main() {
              vDepth = position.x;
              vNormalView = normalMatrix * normal;
              vec4 view = modelViewMatrix * vec4(position, 1.0);
              vView = -view.xyz;
              gl_Position = projectionMatrix * view;
            }
          `}
          fragmentShader={/* glsl */ `
            varying vec3 vNormalView;
            varying vec3 vView;
            varying float vDepth;
            void main() {
              float edge = 1.0 - abs(dot(normalize(vNormalView), normalize(vView)));
              float fade = smoothstep(${TAIL.toFixed(1)}, 0.0, vDepth);
              gl_FragColor = vec4(vec3(0.42, 0.62, 0.72) * pow(edge, 3.0) * fade * 0.42, 1.0);
            }
          `}
          blending={AdditiveBlending}
          side={DoubleSide}
          transparent
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}
