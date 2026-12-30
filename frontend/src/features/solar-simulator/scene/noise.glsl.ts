/** Gradient noise and fractal noise in 3D, used by the Sun and its corona. */
export const noise = /* glsl */ `
  vec3 hash3(vec3 p) {
    p = vec3(dot(p, vec3(127.1, 311.7, 74.7)),
             dot(p, vec3(269.5, 183.3, 246.1)),
             dot(p, vec3(113.5, 271.9, 124.6)));
    return fract(sin(p) * 43758.5453) * 2.0 - 1.0;
  }

  float gradientNoise(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    #define CORNER(o) dot(hash3(i + o), f - o)
    return mix(
      mix(mix(CORNER(vec3(0,0,0)), CORNER(vec3(1,0,0)), u.x),
          mix(CORNER(vec3(0,1,0)), CORNER(vec3(1,1,0)), u.x), u.y),
      mix(mix(CORNER(vec3(0,0,1)), CORNER(vec3(1,0,1)), u.x),
          mix(CORNER(vec3(0,1,1)), CORNER(vec3(1,1,1)), u.x), u.y), u.z);
  }

  float fractalNoise(vec3 p) {
    float sum = 0.0;
    float amplitude = 0.5;
    for (int i = 0; i < 4; i++) {
      sum += amplitude * gradientNoise(p);
      p = p * 2.03 + 17.1;
      amplitude *= 0.5;
    }
    return sum;
  }
`;
