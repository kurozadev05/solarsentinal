"use client";

import { invalidate } from "@react-three/fiber";
import { useEffect, useRef } from "react";

import type { ActiveRegion } from "@/lib/api-client";

import { clock, FLARE_PHASES } from "../state/clock";
import { selectedRegion, useSimulator } from "../state/store";
import styles from "./controls.module.css";

const SPEEDS = [0.25, 0.5, 1, 2, 4];

export function Controls({ regions }: { regions: ActiveRegion[] }) {
  const paused = useSimulator((state) => state.paused);
  const speed = useSimulator((state) => state.speed);
  const { togglePaused, setSpeed, resetCamera } = useSimulator.getState();
  return (
    <div className={styles.controls}>
      <div className={styles.playback}>
        <button type="button" onClick={togglePaused}>
          {paused ? "Resume" : "Pause"}
        </button>
        <label>
          Speed
          <select value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
            {SPEEDS.map((value) => (
              <option key={value} value={value}>
                {value}×
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={resetCamera}>
          Reset camera
        </button>
      </div>
      <Scenario kind="flare" regions={regions} />
      <Scenario kind="cme" regions={regions} />
    </div>
  );
}

const NAMES = { flare: "flare", cme: "CME" } as const;

/** Start, pause and scrub one illustrative animation. */
function Scenario({ kind, regions }: { kind: "flare" | "cme"; regions: ActiveRegion[] }) {
  const scenario = useSimulator((state) => state[kind]);
  const region = useSimulator((state) => selectedRegion(state.selection));
  const { setScenario, setPaused, select } = useSimulator.getState();
  const slider = useRef<HTMLInputElement>(null);
  const phase = useRef<HTMLSpanElement>(null);
  const origin = region ?? scenario?.region ?? regions[0]?.active_region ?? null;
  const name = NAMES[kind];

  // Follow the animation by writing to the elements, so React does not render every frame.
  useEffect(() => {
    if (!scenario) return;
    let frame = 0;
    const update = () => {
      const progress = clock[kind];
      if (slider.current) slider.current.value = String(progress);
      if (phase.current) {
        phase.current.textContent =
          kind === "flare" ? (FLARE_PHASES.find((p) => progress <= p.until)?.name ?? "") : "Moving outwards";
      }
      frame = requestAnimationFrame(update);
    };
    update();
    return () => cancelAnimationFrame(frame);
  }, [scenario, kind]);

  const start = () => {
    clock[kind] = 0;
    const reported = scenario?.reported; // restarting keeps the CME that was chosen
    setScenario(kind, { region: reported ? null : origin, reported, playing: true });
    setPaused(false);
    if (reported) return;
    select(kind === "flare" && origin ? { kind: "region", region: origin } : { kind: "cme" });
  };

  return (
    <div className={styles.scenario} role="group" aria-label={`${name} animation`}>
      <button type="button" onClick={start} disabled={origin === null && !scenario}>
        {scenario ? `Restart ${name}` : `Animate a ${name}`}
      </button>
      {scenario ? (
        <>
          <button
            type="button"
            onClick={() => {
              if (!scenario.playing && clock[kind] === 1) return start();
              if (!scenario.playing) setPaused(false);
              setScenario(kind, { ...scenario, playing: !scenario.playing });
            }}
          >
            {scenario.playing ? `Pause ${name}` : `Play ${name}`}
          </button>
          <button type="button" onClick={() => setScenario(kind, null)}>
            Remove
          </button>
          <label className={styles.scrub}>
            <span ref={phase} />
            <input
              ref={slider}
              type="range"
              min={0}
              max={1}
              step={0.005}
              defaultValue={0}
              aria-label={`Position in the ${name} animation`}
              onChange={(event) => {
                clock[kind] = Number(event.target.value);
                if (scenario.playing) setScenario(kind, { ...scenario, playing: false });
                invalidate();
              }}
            />
          </label>
        </>
      ) : (
        <span className={styles.hint}>{origin ? `from region ${origin}` : "needs an active region"}</span>
      )}
    </div>
  );
}
