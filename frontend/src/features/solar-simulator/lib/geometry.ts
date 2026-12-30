import { Vector3 } from "three";

/**
 * Scene units. Nothing is to scale: with the Sun at this size, Earth would be 430 units away
 * with a radius of 0.018 units.
 */
export const SUN_RADIUS = 2;
export const EARTH_RADIUS = 0.55;
export const EARTH_POSITION = new Vector3(13, 0, 0);
export const DISTANCE_COMPRESSION = Math.round((215 * SUN_RADIUS) / EARTH_POSITION.x);

/** Height of the line that states the distance scale. */
export const SCALE_Y = -3.1;

/** Distance from Earth to the nose of the drawn magnetopause, and its flaring. */
export const MAGNETOPAUSE = { nose: 1.45, flaring: 1.45 };

const RADIANS = Math.PI / 180;

/**
 * Heliographic Stonyhurst coordinates to a direction in the scene. Longitude 0 faces Earth,
 * which is on +x. North is +y. West, positive, is on the right as seen from Earth: -z.
 */
export function heliographicDirection(latitude: number, longitude: number): Vector3 {
  const lat = latitude * RADIANS;
  const lon = longitude * RADIANS;
  return new Vector3(
    Math.cos(lat) * Math.cos(lon),
    Math.sin(lat),
    -Math.cos(lat) * Math.sin(lon),
  );
}

/** Unit vectors pointing solar west and solar north at a surface direction. */
export function surfaceAxes(direction: Vector3): { west: Vector3; north: Vector3 } {
  const west = new Vector3().crossVectors(new Vector3(0, 1, 0), direction).normalize();
  const north = new Vector3().crossVectors(direction, west).normalize();
  return { west, north };
}

/** Angular radius of a circle covering an area given in millionths of a solar hemisphere. */
export function angularRadius(microhemispheres: number): number {
  return Math.sqrt(2e-6 * microhemispheres);
}

/** Small seeded generator (mulberry32), so particles look the same on every load. */
export function seededRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Tilt of the Sun's north pole towards Earth (B0), in radians. Up to 7.25 degrees; formula of
 * Meeus, Astronomical Algorithms, chapter 29, shortened to about 0.1 degree.
 */
export function solarTilt(time: string): number {
  const julianDay = Date.parse(time) / 86_400_000 + 2440587.5;
  const century = (julianDay - 2451545) / 36525;
  const anomaly = (357.529 + 35999.05 * century) * RADIANS;
  const longitude =
    280.466 + 36000.77 * century + 1.915 * Math.sin(anomaly) + 0.02 * Math.sin(2 * anomaly);
  const node = 73.6667 + (1.3958333 * (julianDay - 2396758)) / 36525;
  return Math.asin(Math.sin((longitude - node) * RADIANS) * Math.sin(7.25 * RADIANS));
}
