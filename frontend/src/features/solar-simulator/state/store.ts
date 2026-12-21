import { create } from "zustand";

export type Selection =
  | { kind: "sun" }
  | { kind: "earth" }
  | { kind: "cme" }
  | { kind: "region"; region: number }
  | { kind: "flare"; id: string; region: number };

/** An animation the user started. It is never derived from data or from a prediction. */
interface Scenario {
  region: number;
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
  select: (selection: Selection) => void;
  togglePaused: () => void;
  setPaused: (paused: boolean) => void;
  setSpeed: (speed: number) => void;
  setScenario: (kind: "flare" | "cme", scenario: Scenario | null) => void;
  resetCamera: () => void;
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
  select: (selection) => set({ selection }),
  togglePaused: () => set((state) => ({ paused: !state.paused })),
  setPaused: (paused) => set({ paused }),
  setSpeed: (speed) => set({ speed }),
  setScenario: (kind, scenario) => set({ [kind]: scenario }),
  resetCamera: () => set((state) => ({ cameraResets: state.cameraResets + 1 })),
}));

/** The region a new flare or CME starts from. */
export function selectedRegion(selection: Selection): number | null {
  return selection.kind === "region" || selection.kind === "flare" ? selection.region : null;
}
