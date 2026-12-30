"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useCallback, useEffect } from "react";

import { SiteHeader } from "@/components/site-header";
import type { ActiveRegion } from "@/lib/api-client";
import { ErrorBoundary } from "@/lib/error-boundary";
import { utcDay } from "@/lib/format";
import { getEvents } from "@/lib/nasa-api";
import { useRequest } from "@/lib/use-request";

import { AI_DAY, loadDay } from "./lib/load-day";
import styles from "./simulator.module.css";
import { type Selection, useSimulator } from "./state/store";
import { Controls } from "./ui/controls";
import { EventTimeline } from "./ui/event-timeline";
import { ObjectPanel } from "./ui/object-panel";
import panel from "./ui/panel.module.css";
import { SceneLabels } from "./ui/scene-labels";
import { SurfaceImage } from "./ui/surface-image";
import { WindFeed } from "./ui/earth-now";

const REFRESH = 5 * 60_000;

const SolarScene = dynamic(() => import("./scene/solar-scene"), {
  ssr: false,
  loading: () => <p className={styles.message}>Loading the 3D scene…</p>,
});

const NO_REGIONS: ActiveRegion[] = [];

/** day is a UTC day such as 2021-10-28. Use it as key as well: another day starts afresh. */
export function SolarSimulator({ day, today }: { day: string; today: string }) {
  const load = useCallback((signal: AbortSignal) => loadDay(day, signal), [day]);
  const loadCmes = useCallback(
    (signal: AbortSignal) => {
      const next = utcDay(day, 1);
      return getEvents("cme", utcDay(day, -1), next < today ? next : today, signal);
    },
    [day, today],
  );
  const { state, retry } = useRequest(load, day === today ? REFRESH : undefined);
  const cmes = useRequest(loadCmes, day === today ? REFRESH : undefined);
  const flareActive = useSimulator((s) => s.flare !== null);
  const cme = useSimulator((s) => s.cme);
  const surface = useSimulator((s) => s.surface);
  const selection = useSimulator((s) => s.selection);
  const data = state.status === "ready" ? state.data : null;
  const regions = data?.regions ?? NO_REGIONS;
  const flares = data?.flares ?? [];
  const selectedFlare = selection.kind === "flare" ? flares.find((f) => f.id === selection.id) : undefined;

  // Respect the system setting for less motion: start still, the person can press Resume.
  useEffect(() => {
    useSimulator.getState().startDay();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) useSimulator.getState().setPaused(true);
  }, []);

  return (
    <div className={styles.layout}>
      <SiteHeader>
        <DayPicker day={day} today={today} />
      </SiteHeader>

      <div className={styles.scene}>
        {day === today && <WindFeed />}
        <ErrorBoundary
          fallback={<p className={styles.message}>The 3D scene could not start. Check that WebGL is enabled, then reload.</p>}
        >
          <SolarScene regions={regions} />
          <SceneLabels regions={regions} />
        </ErrorBoundary>
        {surface !== "generated" && data && <SurfaceImage instrument={surface} time={selectedFlare?.peak ?? data.time} />}
        {(flareActive || cme) && (
          <p className={styles.banner} role="status">
            {flareActive && "Illustrative flare: not observed, not predicted. "}
            {cme && !cme.reported && "Illustrative CME: not observed, not predicted."}
            {cme?.reported && "CME with NASA's reported direction and width. Shape and path are simplified."}
          </p>
        )}
      </div>

      <div className={styles.console}>
        {data && (
          <EventTimeline
            flares={flares}
            cmes={cmes.state.status === "ready" ? cmes.state.data.items : []}
            snapshot={data.time}
            today={day === today}
          />
        )}
        <Controls regions={regions} />
      </div>

      <aside className={`${styles.panel} ${panel.panel}`} aria-label="Selected object">
        <ObjectPicker regions={regions} />
        {state.status === "loading" && <p role="status">Loading observations…</p>}
        {data?.warning && (
          <p className={panel.warning} role="alert">
            {data.warning}
          </p>
        )}
        {state.status === "failed" && (
          <div className={panel.unavailable} role="alert">
            <strong>Observations unavailable</strong>
            <p>{state.error.message} The Sun is shown without active regions.</p>
            <button type="button" onClick={retry}>
              Try again
            </button>
          </div>
        )}
        <ObjectPanel regions={regions} flares={flares} cmes={cmes.state} today={day === today} />
      </aside>
    </div>
  );
}

function DayPicker({ day, today }: { day: string; today: string }) {
  const router = useRouter();
  const open = (next: string) => router.push(next === AI_DAY ? "/" : `/?day=${next}`);
  return (
    <>
      <label className={styles.day}>
        Day
        <input
          type="date"
          value={day}
          min="2010-05-01"
          max={today}
          onChange={(event) => event.target.value >= "2010-05-01" && event.target.value <= today && open(event.target.value)}
        />
      </label>
      {day === AI_DAY ? (
        <p>From the archive, with AI results. No live data.</p>
      ) : (
        <>
          <p>{day === today ? "Latest NASA and NOAA records." : "NASA records from the archive."} No AI results.</p>
          <button type="button" onClick={() => open(AI_DAY)}>
            Day with AI results
          </button>
        </>
      )}
      {day !== today && (
        <button type="button" onClick={() => open(today)}>
          Today
        </button>
      )}
    </>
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
