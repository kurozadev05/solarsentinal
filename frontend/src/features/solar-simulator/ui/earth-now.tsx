"use client";

import Link from "next/link";
import { useEffect, type ReactNode } from "react";

import { Evidence, Facts } from "@/components/evidence";
import { Freshness } from "@/components/freshness";
import { latestKp } from "@/features/live/kp-chart";
import { formatDateTime } from "@/lib/format";
import type { LiveData } from "@/lib/live-api";
import { type RequestState } from "@/lib/use-request";
import { useLive } from "@/lib/use-live";

import { useSimulator } from "../state/store";
import styles from "./panel.module.css";

/** Hands the measured solar wind speed to the 3D scene. Old values are not used. */
export function WindFeed() {
  const wind = useLive("solar-wind");
  const speed =
    wind.status === "ready" && wind.data.status === "fresh"
      ? (wind.data.items.findLast((row) => row.speed_km_s !== null)?.speed_km_s ?? null)
      : null;
  useEffect(() => {
    useSimulator.setState({ windSpeed: speed });
    return () => useSimulator.setState({ windSpeed: null });
  }, [speed]);
  return null;
}

/** Earth and its surroundings as measured now. Shown only on today's scene. */
export function EarthNow() {
  const wind = useLive("solar-wind");
  const field = useLive("solar-wind/magnetic-field");
  const kp = useLive("kp-index");
  const alerts = useLive("alerts");
  const windSpeed = useSimulator((s) => s.windSpeed);
  const newest = <T,>(state: RequestState<LiveData<T>>, has: (row: T) => boolean) =>
    state.status === "ready" ? state.data.items.findLast(has) : undefined;
  const w = newest(wind, (row) => row.speed_km_s !== null);
  const f = newest(field, (row) => row.bz_gsm_nt !== null);
  const k = kp.status === "ready" ? latestKp(kp.data) : undefined;
  const alert = alerts.status === "ready" ? alerts.data.items.at(-1) : undefined;
  return (
    <>
      <h2>Earth now</h2>
      <Evidence kind="observed">
        Solar wind and its magnetic field, measured by a spacecraft about 1.5 million km sunward of Earth.
      </Evidence>
      <Group title="Solar wind" state={wind}>
        <Facts
          items={[
            ["Speed", w ? `${w.speed_km_s!.toFixed(0)} km/s` : "no value"],
            ["Density", w?.density_per_cm3 != null ? `${w.density_per_cm3.toFixed(1)} protons/cm³` : "no value"],
          ]}
        />
      </Group>
      <Group title="Interplanetary magnetic field" state={field}>
        <Facts
          items={[
            ["Bz (GSM)", f ? `${f.bz_gsm_nt!.toFixed(1).replace("-", "−")} nT, ${f.bz_gsm_nt! < 0 ? "south" : "north"}` : "no value"],
            ["Bt", f?.bt_nt != null ? `${f.bt_nt.toFixed(1)} nT` : "no value"],
          ]}
        />
      </Group>
      <Group title="Geomagnetic conditions" state={kp} verb="period from">
        <Facts
          items={[["Kp", k ? `${k.kp.toFixed(2)}, ${k.kp >= 5 ? "storm level" : "below storm level"}` : "no value"]]}
        />
      </Group>
      {alert && (
        <p className={styles.small}>
          Last NOAA message, {formatDateTime(alert.time)}: {alert.headline}
        </p>
      )}
      <Link href="/live">Charts of the last 24 hours</Link>
      <Evidence kind="illustrative">
        The drawn field, its boundary and the particles.{" "}
        {windSpeed === null
          ? "No current speed is available, so the particles move at an assumed pace."
          : "The particles move in proportion to the measured speed, far faster than in reality."}{" "}
        Their paths, number and distance are not measured. The drawn field does not react to Bz or Kp.
      </Evidence>
    </>
  );
}

interface GroupProps {
  title: string;
  state: RequestState<LiveData<unknown>>;
  verb?: string;
  children: ReactNode;
}

function Group({ title, state, verb, children }: GroupProps) {
  return (
    <section>
      <h3>{title}</h3>
      {state.status === "ready" ? (
        <>
          {children}
          <Freshness data={state.data} verb={verb} />
        </>
      ) : (
        <p role="status">{state.status === "loading" ? "Asking for data…" : `Unavailable. ${state.error.message}`}</p>
      )}
    </section>
  );
}
