import Link from "next/link";
import type { ReactNode } from "react";

import { Evidence, Facts } from "@/components/evidence";
import { formatDateTime, utcDay } from "@/lib/format";
import type { CmeAnalysis, NasaEvent } from "@/lib/nasa-api";

import { headline } from "./describe";
import styles from "./observations.module.css";

const time = (iso: string | null) => (iso ? formatDateTime(iso) : "not reported");
const degrees = (value: number | null) => (value === null ? "not reported" : `${value}°`);

export function analysisFacts(analysis: CmeAnalysis): [string, ReactNode][] {
  return [
    ["Speed", analysis.speed_km_s ? `${Math.round(analysis.speed_km_s).toLocaleString("en")} km/s` : "not reported"],
    ["Half width", degrees(analysis.half_width_deg)],
    [
      "Direction",
      analysis.latitude_deg === null || analysis.longitude_deg === null
        ? "not reported"
        : `latitude ${analysis.latitude_deg}°, longitude ${analysis.longitude_deg}° (0° is towards Earth)`,
    ],
    ["At 21.5 solar radii", time(analysis.time_at_21_5_solar_radii)],
  ];
}

function facts(event: NasaEvent): [string, ReactNode][] {
  switch (event.category) {
    case "flare": {
      const { details: d } = event;
      return [
        ["Class", d.flare_class ?? "not reported"],
        ["Began", time(d.begin)],
        ["Peak", time(d.peak)],
        ["Ended", time(d.end)],
        ["Location", d.location ?? "not reported"],
        ["Active region", d.active_region ?? "not reported"],
      ];
    }
    case "cme": {
      const { details: d } = event;
      return [
        ["First seen", time(event.event_time)],
        ["Active region", d.active_region ?? "not reported"],
        ...(d.analysis ? analysisFacts(d.analysis) : ([["Analysis", "none yet"]] as [string, ReactNode][])),
        ["Arrival at Earth", d.modelled_earth_arrival ? `${time(d.modelled_earth_arrival)}, predicted by NASA's ENLIL model` : "no prediction listed"],
      ];
    }
    case "cme_analysis":
      return [["CME", event.details.cme_id], ...analysisFacts(event.details), ["Method", event.details.technique ?? "not reported"]];
    case "geomagnetic_storm":
      return [
        ["Began", time(event.event_time)],
        ["Highest Kp", event.details.kp_max ?? "not reported"],
        ["Readings", event.details.kp_readings.map((k) => k.kp).join(", ") || "none"],
      ];
    case "solar_particle_event":
      return [["Began", time(event.event_time)]];
    case "interplanetary_shock":
      return [["Time", time(event.event_time)], ["Place", event.details.location ?? "not reported"]];
    case "notification":
      return [["Sent", time(event.event_time)], ["Type", event.details.message_type ?? "not reported"]];
  }
}

export function EventDetailsPanel({ event }: { event: NasaEvent }) {
  const { instruments, linked_event_ids: linked, note } = event.details;
  const inSimulator = event.category === "flare" || event.category === "cme";
  return (
    <article className={styles.details}>
      <h2>{headline(event)}</h2>
      <Evidence kind="observed">
        Recorded by NASA&rsquo;s DONKI. Fetched {formatDateTime(event.retrieved_at)}.
      </Evidence>
      <Facts
        items={[
          ...facts(event),
          ...(instruments.length ? ([["Instruments", instruments.join("; ")]] as [string, ReactNode][]) : []),
          ...(linked.length ? ([["Linked events", linked.join(", ")]] as [string, ReactNode][]) : []),
          ["NASA event ID", event.source_event_id],
        ]}
      />
      {event.issues.length > 0 && <p className={styles.quiet}>Incomplete record: {event.issues.join(", ")}.</p>}
      {note && <p>{note}</p>}
      {event.category === "notification" && event.details.message && (
        <pre className={styles.message}>{event.details.message}</pre>
      )}
      <p className={styles.links}>
        {inSimulator && <Link href={`/?day=${utcDay(event.event_time)}`}>Open this day in the simulator</Link>}
        {event.source_url && (
          <a href={event.source_url} target="_blank" rel="noreferrer">
            Original record at NASA
          </a>
        )}
      </p>
    </article>
  );
}
