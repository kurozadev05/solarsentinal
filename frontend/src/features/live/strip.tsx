"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";

import { Freshness } from "@/components/freshness";
import { SourceLink } from "@/components/evidence";
import { formatDateTime, formatTime } from "@/lib/format";
import type { LiveData } from "@/lib/live-api";
import type { RequestState } from "@/lib/use-request";

import styles from "./live.module.css";

const HOUR = 3_600_000;
const HEIGHT = 104;
const GUTTER = 44;
const BOTTOM = 18;
/** A longer pause between two points is drawn as a gap, not bridged with a line. */
const GAP = 5 * 60_000;

export interface Tick {
  value: number;
  label: string;
}

interface Props<T> {
  title: string;
  unit: string;
  state: RequestState<LiveData<T>>;
  value: (row: T) => number | null;
  format: (value: number) => string;
  /** Said after the number, such as the flare class or the direction of the field. */
  note?: (row: T) => string | null;
  /** The axis always covers this range and grows when values lie outside. */
  range: [number, number];
  ticks: Tick[];
  log?: boolean;
  /** Fill from zero down where the value is negative. */
  negative?: boolean;
  instrument: (row: T) => string;
  now: number;
  hover: number | null;
  onHover: (time: number | null) => void;
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/** One quantity over the last 24 hours. All strips share the time axis and the cursor. */
export function Strip<T extends { time: string }>(props: Props<T>) {
  const { title, unit, state, value, format, note, instrument, hover } = props;
  if (state.status !== "ready") {
    return (
      <section className={styles.strip} aria-label={title}>
        <Reading title={title} />
        <p className={styles.empty} role={state.status === "failed" ? "alert" : "status"}>
          {state.status === "loading" ? "Asking for data…" : `No data, so nothing is drawn. ${state.error.message}`}
        </p>
      </section>
    );
  }
  const rows = state.data.items;
  const latest = rows.findLast((row) => value(row) !== null);
  const shown = hover === null ? latest : nearest(rows, hover);
  const number = shown ? value(shown) : null;
  return (
    <section className={styles.strip} aria-label={title}>
      <Reading title={title}>
        <p className={styles.value}>
          <strong>{number === null ? "no value" : format(number)}</strong> {number !== null && unit}
          {shown && number !== null && note?.(shown) && <span>{note(shown)}</span>}
        </p>
        {hover !== null ? (
          <p className={styles.at}>{shown ? `at ${formatTime(shown.time)} UTC` : "nothing measured at this time"}</p>
        ) : (
          <Freshness data={state.data} />
        )}
        <p className={styles.at}>
          {latest && `${instrument(latest)}, `}
          <SourceLink source={{ ...state.data.source, title: "NOAA" }} />
        </p>
      </Reading>
      <Chart {...props} rows={rows} shown={hover === null ? undefined : shown} />
    </section>
  );
}

function Reading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={styles.reading}>
      <h3>{title}</h3>
      {children}
    </div>
  );
}

function nearest<T extends { time: string }>(rows: T[], time: number): T | undefined {
  let best: T | undefined;
  let distance = GAP;
  for (const row of rows) {
    const d = Math.abs(Date.parse(row.time) - time);
    if (d < distance) [best, distance] = [row, d];
  }
  return best;
}

function Chart<T extends { time: string }>(props: Props<T> & { rows: T[]; shown: T | undefined }) {
  const { title, rows, value, format, ticks, log, negative, now, hover, onHover, shown, unit } = props;
  const [ref, width] = useWidth();
  const from = now - 24 * HOUR;
  const scale = (v: number) => (log ? Math.log10(v) : v);
  const points = rows
    .map((row) => ({ time: Date.parse(row.time), value: value(row) }))
    .filter((p): p is { time: number; value: number } => p.value !== null && p.time >= from && p.time <= now);
  const low = Math.min(scale(props.range[0]), ...points.map((p) => scale(p.value)));
  const high = Math.max(scale(props.range[1]), ...points.map((p) => scale(p.value)));
  const x = (time: number) => GUTTER + ((time - from) / (24 * HOUR)) * (width - GUTTER - 8);
  const y = (v: number) => 6 + (1 - (scale(v) - low) / (high - low)) * (HEIGHT - BOTTOM - 6);

  let line = "";
  let area = "";
  points.forEach((p, i) => {
    const joined = i > 0 && p.time - points[i - 1].time <= GAP;
    line += `${joined ? "L" : "M"}${x(p.time).toFixed(1)} ${y(p.value).toFixed(1)}`;
    if (negative && joined && p.value < 0 && points[i - 1].value < 0) {
      const [a, b] = [x(points[i - 1].time), x(p.time)];
      area += `M${a.toFixed(1)} ${y(0)}V${y(points[i - 1].value).toFixed(1)}L${b.toFixed(1)} ${y(p.value).toFixed(1)}V${y(0)}Z`;
    }
  });
  const hours: number[] = [];
  for (let t = Math.ceil(from / (3 * HOUR)) * 3 * HOUR; t < now; t += 3 * HOUR) hours.push(t);
  const shownValue = shown ? value(shown) : null;
  const values = points.map((p) => p.value);

  return (
    <div className={styles.chart} ref={ref}>
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={
            values.length
              ? `${title}, last 24 hours, from ${format(Math.min(...values))} to ${format(Math.max(...values))} ${unit}`
              : `${title}, nothing measured in the last 24 hours`
          }
          onPointerMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const share = (event.clientX - box.left - GUTTER) / (width - GUTTER - 8);
            onHover(share >= 0 && share <= 1 ? from + share * 24 * HOUR : null);
          }}
          onPointerLeave={() => onHover(null)}
        >
          {ticks.map((t) => (
            <g key={t.label} className={styles.tick}>
              <line x1={GUTTER} x2={width - 8} y1={y(t.value)} y2={y(t.value)} />
              <text x={GUTTER - 8} y={y(t.value) + 4} textAnchor="end">
                {t.label}
              </text>
            </g>
          ))}
          {hours.map((t) => {
            const time = formatTime(new Date(t).toISOString());
            const day = time === "00:00";
            return (
              <g key={t} className={styles.hour} data-day={day}>
                <line x1={x(t)} x2={x(t)} y1={6} y2={HEIGHT - BOTTOM} />
                {(width > 560 || t % (6 * HOUR) === 0) && x(t) < width - 24 && (
                  <text x={x(t)} y={HEIGHT - 4} textAnchor="middle">
                    {time}
                  </text>
                )}
              </g>
            );
          })}
          {area && <path d={area} className={styles.area} />}
          <path d={line} className={styles.line} />
          {!points.length && (
            <text x={GUTTER + 12} y={HEIGHT / 2} className={styles.none}>
              Nothing measured in the last 24 hours
            </text>
          )}
          {hover !== null && <line className={styles.cursor} x1={x(hover)} x2={x(hover)} y1={6} y2={HEIGHT - BOTTOM} />}
          {shown && shownValue !== null && (
            <circle className={styles.dot} cx={x(Date.parse(shown.time))} cy={y(shownValue)} r={4} />
          )}
        </svg>
      )}
      <details className={styles.table}>
        <summary>Hourly values</summary>
        <table>
          <tbody>
            {hourly(points).map((p) => (
              <tr key={p.time}>
                <th scope="row">{formatDateTime(new Date(p.time).toISOString())}</th>
                <td>
                  {format(p.value)} {unit}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

/** The last measured value of each hour, newest first. */
function hourly<P extends { time: number }>(points: P[]): P[] {
  return [...new Map(points.map((p) => [Math.floor(p.time / HOUR), p])).values()].reverse();
}
