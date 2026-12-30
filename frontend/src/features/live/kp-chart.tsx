"use client";

import { SourceLink } from "@/components/evidence";
import { Freshness } from "@/components/freshness";
import { formatDateTime } from "@/lib/format";
import type { LiveData, LiveRows } from "@/lib/live-api";
import type { RequestState } from "@/lib/use-request";

import styles from "./live.module.css";

const PERIOD = 3 * 3_600_000;
const KIND = { observed: "observed", estimated: "estimated, period not finished", predicted: "NOAA forecast" };

export const latestKp = (data: LiveData<LiveRows["kp-index"]>) =>
  data.items.findLast((row) => row.kind !== "predicted");

/** Days before now are measured. The dashed bars are NOAA's forecast, not ours. */
export function KpChart({ state }: { state: RequestState<LiveData<LiveRows["kp-index"]>> }) {
  const latest = state.status === "ready" ? latestKp(state.data) : undefined;
  const cut = latest ? new Date(Date.parse(latest.time) - 4 * 86_400_000).toISOString() : "";
  const rows = state.status === "ready" ? state.data.items.filter((row) => new Date(row.time).toISOString() >= cut) : [];
  // One place for every 3-hour period, so that a missing value leaves a gap.
  const byTime = new Map(rows.map((row) => [Date.parse(row.time), row]));
  const first = rows.length ? Date.parse(rows[0].time) : 0;
  const count = rows.length ? (Date.parse(rows[rows.length - 1].time) - first) / PERIOD + 1 : 0;
  const periods = Array.from({ length: count }, (_, i) => first + i * PERIOD);
  return (
    <section className={styles.strip} aria-label="Planetary K index">
      <div className={styles.reading}>
        <h3>Planetary K index</h3>
        {state.status === "ready" && (
          <>
            <p className={styles.value}>
              <strong>{latest ? latest.kp.toFixed(2) : "no value"}</strong>
              {latest && <span>{latest.kp >= 5 ? "geomagnetic storm level" : "below storm level"}</span>}
            </p>
            <Freshness data={state.data} verb="period from" />
            <p className={styles.at}>
              3-hour periods, <SourceLink source={{ ...state.data.source, title: "NOAA" }} />
            </p>
          </>
        )}
      </div>
      {state.status !== "ready" ? (
        <p className={styles.empty} role={state.status === "failed" ? "alert" : "status"}>
          {state.status === "loading" ? "Asking for data…" : `No data, so nothing is drawn. ${state.error.message}`}
        </p>
      ) : (
        <div className={styles.kp}>
          <div className={styles.bars}>
            <span className={styles.storm}>5, storm</span>
            {periods.map((time) => {
              const row = byTime.get(time);
              const iso = new Date(time).toISOString();
              return (
                <span
                  key={time}
                  className={styles.bar}
                  data-kind={row?.kind}
                  data-day={iso.slice(11, 13) === "00" ? dayName(iso) : undefined}
                  title={`${formatDateTime(iso)}: ${row ? `Kp ${row.kp}, ${KIND[row.kind]}` : "no value"}`}
                >
                  {row && <i style={{ height: `${(100 * row.kp) / 9}%` }} />}
                </span>
              );
            })}
          </div>
          <p className={styles.legend}>
            <span data-kind="observed">Observed</span>
            <span data-kind="predicted">NOAA forecast or estimate</span>
          </p>
          <details className={styles.table}>
            <summary>All values</summary>
            <table>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.time}>
                    <th scope="row">{formatDateTime(row.time)}</th>
                    <td>
                      {row.kp} {KIND[row.kind]}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </div>
      )}
    </section>
  );
}

const dayName = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
