"use client";

import type { Flare } from "@/lib/api-client";
import type { LiveRows } from "@/lib/live-api";
import type { NasaEvent } from "@/lib/nasa-api";
import { useLive } from "@/lib/use-live";

import { formatDateTime } from "../lib/format";
import { useSimulator } from "../state/store";
import styles from "./timeline.module.css";

const DAY = 86_400_000;
/** Height on a logarithmic scale, as flare classes are: C1 low, X1 high. */
const LEVEL: Record<string, number> = { A: -2, B: -1, C: 0, M: 1, X: 2 };

function height(flareClass: string): number {
  const level = (LEVEL[flareClass[0]] ?? 0) + Math.log10(Number(flareClass.slice(1)) || 1);
  return Math.min(100, Math.max(10, 18 + 30 * level));
}

/** Another labelled flare follows within five hours, so this label moves aside. */
function crowded(flares: Flare[], index: number): boolean {
  const next = flares.slice(index + 1).find((flare) => flare.flare_class[0] !== "C");
  return !!next && Date.parse(next.peak) - Date.parse(flares[index].peak) < 5 * 3_600_000;
}

type Alert = LiveRows["alerts"];

interface Props {
  flares: Flare[];
  cmes: NasaEvent<"cme">[];
  snapshot: string;
  today: boolean;
}

/** On today's scene, NOAA's messages join the timeline as they arrive. */
export function EventTimeline({ today, ...props }: Props) {
  return today ? <LiveTimeline {...props} /> : <Timeline {...props} alerts={[]} />;
}

function LiveTimeline(props: Omit<Props, "today">) {
  const state = useLive("alerts");
  const since = Date.parse(props.snapshot) - 3 * DAY;
  const alerts = state.status === "ready" ? state.data.items.filter((a) => Date.parse(a.time) > since) : [];
  return <Timeline {...props} alerts={alerts} />;
}

/** Recorded events in time order, with the moment the scene shows. */
function Timeline({ flares, cmes, alerts, snapshot }: Omit<Props, "today"> & { alerts: Alert[] }) {
  const selection = useSimulator((state) => state.selection);
  const select = useSimulator((state) => state.select);
  if (!flares.length && !cmes.length && !alerts.length) {
    return (
      <section className={styles.timeline}>
        <p>NASA lists no flares or CMEs from the day before to the day after.</p>
      </section>
    );
  }
  const times = [
    ...flares.map((flare) => flare.peak),
    ...cmes.map((cme) => cme.event_time),
    ...alerts.map((alert) => alert.time),
    snapshot,
  ].map((time) => Date.parse(time));
  const from = Math.floor(Math.min(...times) / DAY) * DAY;
  const to = Math.floor(Math.max(...times) / DAY) * DAY + DAY;
  const left = (iso: string | number) => `${(100 * (new Date(iso).getTime() - from)) / (to - from)}%`;
  const days = Array.from({ length: Math.round((to - from) / DAY) }, (_, i) => from + i * DAY);
  return (
    <section className={styles.timeline} aria-label="Recorded events">
      <p>
        {flares.length ? "Recorded flares" : "No recorded flares"}
        <span>
          {flares.length > 0 && "Height shows strength. "}
          {cmes.length > 0 && "Diamonds are CMEs. "}
          {alerts.length > 0 && "Flags are NOAA messages. "}
          Select one for details.
        </span>
      </p>
      <div className={styles.track}>
        {days.map((day) => (
          <span key={day} className={styles.day} style={{ left: left(day) }}>
            {new Date(day).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })}
          </span>
        ))}
        <span className={styles.now} style={{ left: left(snapshot) }}>
          Scene
        </span>
        {cmes.map((cme) => (
          <button
            key={cme.source_event_id}
            type="button"
            className={styles.cme}
            style={{ left: left(cme.event_time) }}
            aria-pressed={selection.kind === "cme" && selection.id === cme.source_event_id}
            aria-label={`CME, ${formatDateTime(cme.event_time)}`}
            title={`CME, ${formatDateTime(cme.event_time)}`}
            onClick={() => select({ kind: "cme", id: cme.source_event_id })}
          />
        ))}
        {alerts.map((alert) => (
          <button
            key={alert.id}
            type="button"
            className={styles.alert}
            style={{ left: left(alert.time) }}
            aria-label={`${alert.headline}, ${formatDateTime(alert.time)}`}
            title={`${alert.headline}, ${formatDateTime(alert.time)}`}
            onClick={() => select({ kind: "earth" })}
          />
        ))}
        {flares.map((flare, i) => (
          <button
            key={flare.id}
            type="button"
            className={styles.flare}
            style={{ left: left(flare.peak), height: `${height(flare.flare_class)}%` }}
            aria-pressed={selection.kind === "flare" && selection.id === flare.id}
            aria-label={`${flare.flare_class} flare, region ${flare.active_region ?? "unknown"}, ${formatDateTime(flare.peak)}`}
            onClick={() => select({ kind: "flare", id: flare.id, region: flare.active_region })}
          >
            {flare.flare_class[0] !== "C" && (
              <span data-crowded={crowded(flares, i)}>{flare.flare_class}</span>
            )}
          </button>
        ))}
      </div>
    </section>
  );
}
