import type { LiveData } from "@/lib/live-api";
import { formatDateTime, formatTime, utcDay } from "@/lib/format";

import styles from "./freshness.module.css";

const NAMES = { fresh: "Fresh", stale: "Stale", unavailable: "Unavailable", waiting: "Not asked yet" } as const;

export function Status({ value }: { value: keyof typeof NAMES }) {
  return (
    <span className={styles.status} data-status={value}>
      {NAMES[value]}
    </span>
  );
}

/** When the newest value was measured, when we received it, and whether it is too old. */
export function Freshness({ data, verb = "measured" }: { data: LiveData<unknown>; verb?: string }) {
  const checked = data.checked_at ?? data.retrieved_at;
  const sameDay = data.observed_at && utcDay(data.observed_at) === utcDay(checked);
  return (
    <p className={styles.freshness}>
      <Status value={data.status} />{" "}
      {data.observed_at && (
        <>{verb} {sameDay ? formatTime(data.observed_at) : formatDateTime(data.observed_at)}, </>
      )}
      received {formatTime(data.retrieved_at)}
      {checked !== data.retrieved_at && `, checked ${formatTime(checked)}`}
      {data.last_error && <span className={styles.error}>Last request failed. {data.last_error}</span>}
    </p>
  );
}
