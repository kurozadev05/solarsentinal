/**
 * Animation time, shared by every scene component. It changes 60 times a second, so it is a
 * plain object that is read inside useFrame and never causes a React render.
 */
export const clock = {
  time: 0,
  /** Progress of the scenarios, from 0 to 1. */
  flare: 0,
  cme: 0,
};

export const DURATION = { flare: 16, cme: 18 } as const; // seconds at normal speed

export const FLARE_PHASES = [
  { until: 0.12, name: "Before the flare" },
  { until: 0.3, name: "Rapid energy release" },
  { until: 1, name: "Cooling loops" },
];
