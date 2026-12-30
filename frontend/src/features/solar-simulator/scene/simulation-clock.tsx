"use client";

import { useFrame } from "@react-three/fiber";

import { clock, DURATION } from "../state/clock";
import { useSimulator } from "../state/store";

/** Advances the shared time once per frame, before any other component reads it. */
export function SimulationClock() {
  useFrame((_, delta) => {
    const { paused, speed, flare, cme, setScenario } = useSimulator.getState();
    if (paused) return;
    const step = Math.min(delta, 0.1) * speed; // no jump after the tab was in the background
    clock.time += step;
    for (const [kind, scenario] of [["flare", flare], ["cme", cme]] as const) {
      if (!scenario?.playing) continue;
      clock[kind] = Math.min(1, clock[kind] + step / DURATION[kind]);
      if (clock[kind] === 1) setScenario(kind, { ...scenario, playing: false });
    }
  }, -1);
  return null;
}
