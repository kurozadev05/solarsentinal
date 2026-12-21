"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect } from "react";

import { getActiveRegions, getFlares, type ActiveRegion } from "@/lib/api-client";
import { ErrorBoundary } from "@/lib/error-boundary";
import { useRequest } from "@/lib/use-request";

import { formatDateTime } from "./lib/format";
import styles from "./simulator.module.css";
import { type Selection, useSimulator } from "./state/store";
import { Controls } from "./ui/controls";
import { EventTimeline } from "./ui/event-timeline";
import { ObjectPanel } from "./ui/object-panel";
import panel from "./ui/panel.module.css";
import { SceneLabels } from "./ui/scene-labels";

const SolarScene = dynamic(() => import("./scene/solar-scene"), {
  ssr: false,
  loading: () => <p className={styles.message}>Loading the 3D scene…</p>,
});

const loadObservations = (signal: AbortSignal) => Promise.all([getActiveRegions(signal), getFlares(signal)]);
const NO_REGIONS: ActiveRegion[] = [];

export function SolarSimulator() {
  const { state, retry } = useRequest(loadObservations);
  const flareActive = useSimulator((s) => s.flare !== null);
  const cmeActive = useSimulator((s) => s.cme !== null);
  const [regionList, flareList] = state.status === "ready" ? state.data : [null, null];
  const regions = regionList?.items ?? NO_REGIONS;

  // Respect the system setting for less motion: start still, the person can press Resume.
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) useSimulator.getState().setPaused(true);
  }, []);

  return (
    <div className={styles.layout}>
      <header className={styles.header}>
        <h1>Solar Sentinel</h1>
        {regionList && <p>The Sun on {formatDateTime(regionList.snapshot_time)}, from the archive. No live data.</p>}
        <Link href="/status">Service status</Link>
      </header>

      <div className={styles.scene}>
        <ErrorBoundary
          fallback={<p className={styles.message}>The 3D scene could not start. Check that WebGL is enabled, then reload.</p>}
        >
          <SolarScene regions={regions} />
          <SceneLabels regions={regions} />
        </ErrorBoundary>
        {(flareActive || cmeActive) && (
          <p className={styles.banner} role="status">
            Illustrative {[flareActive && "flare", cmeActive && "CME"].filter(Boolean).join(" and ")}: not observed,
            not predicted
          </p>
        )}
      </div>

      <div className={styles.console}>
        {flareList && regionList && <EventTimeline flares={flareList.items} snapshot={regionList.snapshot_time} />}
        <Controls regions={regions} />
      </div>

      <aside className={`${styles.panel} ${panel.panel}`} aria-label="Selected object">
        <ObjectPicker regions={regions} />
        {state.status === "loading" && <p role="status">Loading observations…</p>}
        {state.status === "failed" && (
          <div className={panel.unavailable} role="alert">
            <strong>Observations unavailable</strong>
            <p>
              {state.error.message} The Sun is shown without active regions. Start the backend on port 8000, then try
              again.
            </p>
            <button type="button" onClick={retry}>
              Try again
            </button>
          </div>
        )}
        <ObjectPanel regions={regions} flares={flareList?.items ?? []} />
      </aside>
    </div>
  );
}

function ObjectPicker({ regions }: { regions: ActiveRegion[] }) {
  const selection = useSimulator((state) => state.selection);
  const select = useSimulator((state) => state.select);
  const objects: [string, Selection][] = [
    ["Sun", { kind: "sun" }],
    ...regions.map((r): [string, Selection] => [
      String(r.active_region),
      { kind: "region", region: r.active_region },
    ]),
    ["CME", { kind: "cme" }],
    ["Earth", { kind: "earth" }],
  ];
  const current = (item: Selection) =>
    item.kind === "region"
      ? selection.kind === "region" && selection.region === item.region
      : selection.kind === item.kind;
  return (
    <nav className={panel.picker} aria-label="Objects">
      {objects.map(([name, item]) => (
        <button key={name} type="button" aria-pressed={current(item)} onClick={() => select(item)}>
          {name}
        </button>
      ))}
    </nav>
  );
}
