import { create } from "zustand";

import type { SolarImage } from "@/lib/nasa-api";

export type Selection =
  | { kind: "sun" }
  | { kind: "earth" }
  | { kind: "cme"; id?: string }
  | { kind: "region"; region: number }
  | { kind: "flare"; id: string; region: number | null };

/** Direction, width and speed of a CME as NASA's analysts reported them. */
export interface ReportedCone {
  id: string;
  latitude: number;
  longitude: number;
  halfWidth: number;
}

/** An animation the user started. It never starts from data or a prediction by itself. */
export interface Scenario {
  /** Region it starts from, or null for a CME drawn from reported values. */
  region: number | null;
  reported?: ReportedCone;
  playing: boolean;
}

interface SimulatorState {
  selection: Selection;
  paused: boolean;
  speed: number;
  flare: Scenario | null;
  cme: Scenario | null;
  cameraResets: number;
  earthImageFailed: boolean;
  /** "generated", or the key of the instrument whose image covers the Sun. */
  surface: string;
  surfaceImage: SolarImage | null;
  surfaceImageFailed: boolean;
  /** Measured now, in km/s. null: not today, stale or unavailable. */
  windSpeed: number | null;
  select: (selection: Selection) => void;
  togglePaused: () => void;
  setPaused: (paused: boolean) => void;
  setSpeed: (speed: number) => void;
  setScenario: (kind: "flare" | "cme", scenario: Scenario | null) => void;
  resetCamera: () => void;
  setSurface: (surface: string) => void;
  /** Forget everything that belongs to the day shown before. */
  startDay: () => void;
}

/** Only what changes on user input. Per-frame values live in clock.ts, outside React. */
export const useSimulator = create<SimulatorState>((set) => ({
  selection: { kind: "sun" },
  paused: false,
  speed: 1,
  flare: null,
  cme: null,
  cameraResets: 0,
  earthImageFailed: false,
  surface: "generated",
  surfaceImage: null,
  surfaceImageFailed: false,
  windSpeed: null,
  select: (selection) => set({ selection }),
  togglePaused: () => set((state) => ({ paused: !state.paused })),
  setPaused: (paused) => set({ paused }),
  setSpeed: (speed) => set({ speed }),
  setScenario: (kind, scenario) => set({ [kind]: scenario }),
  setSurface: (surface) => set({ surface, surfaceImage: null, surfaceImageFailed: false }),
  startDay: () => set({ selection: { kind: "sun" }, flare: null, cme: null, surfaceImage: null }),
  resetCamera: () => set((state) => ({ cameraResets: state.cameraResets + 1 })),
}));

/** The region a new flare or CME starts from. */
export function selectedRegion(selection: Selection): number | null {
  return selection.kind === "region" || selection.kind === "flare" ? selection.region : null;
}
