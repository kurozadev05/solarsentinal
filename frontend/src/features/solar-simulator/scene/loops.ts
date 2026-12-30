import {
  AdditiveBlending,
  BufferGeometry,
  Curve,
  ShaderMaterial,
  TubeGeometry,
  Vector3,
} from "three";

import { surfaceAxes, SUN_RADIUS } from "../lib/geometry";

/** A magnetic loop: half an ellipse standing on the surface, leaning by a small angle. */
class LoopCurve extends Curve<Vector3> {
  constructor(
    private readonly center: Vector3,
    private readonly along: Vector3,
    private readonly up: Vector3,
    private readonly halfWidth: number,
    private readonly height: number,
  ) {
    super();
  }

  getPoint(t: number, target = new Vector3()): Vector3 {
    const angle = Math.PI * t;
    return target
      .copy(this.center)
      .addScaledVector(this.along, -Math.cos(angle) * this.halfWidth)
      .addScaledVector(this.up, Math.sin(angle) * this.height);
  }
}

export interface LoopShape {
  /** Position along the row of loops, twist of the feet, lean, and size, in scene units. */
  offset: number;
  twist: number;
  lean: number;
  halfWidth: number;
  height: number;
  thickness: number;
}

export function createLoop(direction: Vector3, shape: LoopShape): BufferGeometry {
  const { west, north } = surfaceAxes(direction);
  const along = west.clone().applyAxisAngle(direction, shape.twist);
  const row = north.clone().applyAxisAngle(direction, shape.twist);
  const up = direction.clone().addScaledVector(row, Math.tan(shape.lean)).normalize();
  const center = direction
    .clone()
    .multiplyScalar(SUN_RADIUS)
    .addScaledVector(row, shape.offset)
    .setLength(SUN_RADIUS * 0.995);
  const curve = new LoopCurve(center, along, up, shape.halfWidth, shape.height);
  return new TubeGeometry(curve, 48, shape.thickness, 6);
}

/** uv.x runs along a loop, so plasma can be drawn as bright knots moving along it. */
export function createPlasmaMaterial(): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uFilled: { value: 1 }, // share of the loop that is lit, growing from both feet
      uBrightness: { value: 0.22 },
      uTaper: { value: 0 }, // 1 fades the ends, for a strand that has left the surface
      uHeat: { value: 0 }, // 0 cool orange, 1 white
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying float vFacing;
      void main() {
        vUv = uv;
        vec4 view = modelViewMatrix * vec4(position, 1.0);
        vFacing = abs(dot(normalize(normalMatrix * normal), normalize(-view.xyz)));
        gl_Position = projectionMatrix * view;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uFilled;
      uniform float uBrightness;
      uniform float uHeat;
      uniform float uTaper;
      varying vec2 vUv;
      varying float vFacing;
      void main() {
        float fromFoot = min(vUv.x, 1.0 - vUv.x) * 2.0;
        if (fromFoot > uFilled) discard;
        float knots = 0.65 + 0.35 * sin(vUv.x * 26.0 - uTime * 3.2) * sin(vUv.x * 9.0 + uTime * 1.3);
        float front = smoothstep(0.12, 0.0, uFilled - fromFoot) * step(uFilled, 0.99);
        vec3 color = mix(vec3(1.0, 0.27, 0.04), vec3(1.0, 0.78, 0.48), uHeat);
        float light = uBrightness * (knots + front) * vFacing * (1.25 - 0.45 * fromFoot);
        light *= mix(1.0, smoothstep(0.0, 0.7, fromFoot), uTaper);
        gl_FragColor = vec4(color * light, 1.0);
        #include <colorspace_fragment>
      }
    `,
    blending: AdditiveBlending,
    transparent: true,
    depthWrite: false,
  });
}
