"use client";

import type { Flare } from "@/lib/api-client";

import { formatDateTime } from "../lib/format";
import { useSimulator } from "../state/store";
import styles from "./timeline.module.css";

const DAY = 86_400_000;
/** Height on a logarithmic scale, as flare classes are: C1 low, X1 high. */
const LEVEL: Record<string, number> = { C: 0, M: 1, X: 2 };

function height(flareClass: string): number {
  return 18 + 30 * (LEVEL[flareClass[0]] + Math.log10(Number(flareClass.slice(1))));
}

/** Another labelled flare follows within five hours, so this label moves aside. */
function crowded(flares: Flare[], index: number): boolean {
  const next = flares.slice(index + 1).find((flare) => flare.flare_class[0] !== "C");
  return !!next && Date.parse(next.peak) - Date.parse(flares[index].peak) < 5 * 3_600_000;
}

/** Recorded flares in time order, with the moment the scene shows. */
export function EventTimeline({ flares, snapshot }: { flares: Flare[]; snapshot: string }) {
  const selection = useSimulator((state) => state.selection);
  const select = useSimulator((state) => state.select);
  if (!flares.length) return null;
  const from = Math.floor(Date.parse(flares[0].peak) / DAY) * DAY;
  const to = Math.ceil(Date.parse(flares[flares.length - 1].peak) / DAY) * DAY;
  const left = (iso: string | number) => `${(100 * (new Date(iso).getTime() - from)) / (to - from)}%`;
  const days = Array.from({ length: Math.round((to - from) / DAY) }, (_, i) => from + i * DAY);
  return (
    <section className={styles.timeline} aria-label="Recorded flares">
      <p>
        Recorded flares <span>Height shows strength. Select one for details.</span>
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
        {flares.map((flare, i) => (
          <button
            key={flare.id}
            type="button"
            className={styles.flare}
            style={{ left: left(flare.peak), height: `${height(flare.flare_class)}%` }}
            aria-pressed={selection.kind === "flare" && selection.id === flare.id}
            aria-label={`${flare.flare_class} flare, region ${flare.active_region}, ${formatDateTime(flare.peak)}`}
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
