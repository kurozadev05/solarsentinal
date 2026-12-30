"use client";

import type { ReactNode } from "react";

import type { ActiveRegion, Flare } from "@/lib/api-client";
import { type EventPage, getInstruments } from "@/lib/nasa-api";
import { type RequestState, useRequest } from "@/lib/use-request";

import { formatDateTime, formatPosition, formatTime } from "../lib/format";
import { useSimulator } from "../state/store";
import { Evidence, Facts, SourceLink } from "@/components/evidence";
import styles from "./panel.module.css";
import { CmePanel, ObservedCme } from "./cme-panel";
import { EarthNow } from "./earth-now";
import { PredictionPanel } from "./prediction-panel";

interface Props {
  regions: ActiveRegion[];
  flares: Flare[];
  cmes: RequestState<EventPage<"cme">>;
  /** The scene shows today, so current conditions belong to it. */
  today: boolean;
}

export function ObjectPanel({ regions, flares, cmes, today }: Props) {
  const selection = useSimulator((state) => state.selection);
  switch (selection.kind) {
    case "sun":
      return <SunPanel count={regions.length} />;
    case "earth":
      return today ? <EarthNow /> : <EarthPanel />;
    case "cme":
      return <CmePanel cmes={cmes} observed={flares.find((flare) => flare.cme)} />;
    case "region": {
      const region = regions.find((r) => r.active_region === selection.region);
      return region ? <RegionPanel key={region.active_region} region={region} /> : null;
    }
    case "flare": {
      const flare = flares.find((f) => f.id === selection.id);
      return flare ? <FlarePanel flare={flare} /> : null;
    }
  }
}

function SunPanel({ count }: { count: number }) {
  return (
    <>
      <h2>Sun</h2>
      <p>
        A ball of hot, magnetised gas, 109 times as wide as Earth. Where strong magnetic fields break through the
        surface they form active regions, the source of most flares.
      </p>
      {count > 0 && (
        <Evidence kind="observed">
          Positions of the {count} marked regions. Other regions may have been on the disk.
        </Evidence>
      )}
      <SurfaceChoice />
      <Evidence kind="illustrative">
        The drawn Sun: its moving surface, spots, loops and corona come from a formula. Colours are false. This is
        not a physical (MHD) simulation.
      </Evidence>
    </>
  );
}

/** Switch between the drawn Sun and a real image of it. */
function SurfaceChoice() {
  const surface = useSimulator((state) => state.surface);
  const setSurface = useSimulator((state) => state.setSurface);
  const { state } = useRequest(getInstruments);
  const instruments = state.status === "ready" ? state.data.items.filter((i) => i.full_disk) : [];
  return (
    <label className={styles.field}>
      Surface
      <select value={surface} onChange={(event) => setSurface(event.target.value)}>
        <option value="generated">Drawn (illustrative)</option>
        {instruments.map((i) => (
          <option key={i.key} value={i.key}>
            Real image: {i.instrument} {i.wavelength}
          </option>
        ))}
      </select>
    </label>
  );
}

function EarthPanel() {
  return (
    <>
      <h2>Earth</h2>
      <p>
        Earth&rsquo;s magnetic field holds off the solar wind, a steady stream of charged particles. The Sun&rsquo;s
        side is squeezed and the far side is drawn into a long tail.
      </p>
      <Evidence kind="observed">Surface images: NASA Blue Marble and Black Marble.</Evidence>
      <Evidence kind="illustrative">
        The magnetic field, its boundary and the particles. No solar wind measurement is used. Only wind heading
        towards Earth is drawn, and size, distance and speed are not to scale.
      </Evidence>
    </>
  );
}

function RegionPanel({ region }: { region: ActiveRegion }) {
  const { position, observation, report } = region;
  const measured = observation?.measurements;
  return (
    <>
      <h2>Active region {region.active_region}</h2>
      <Evidence kind="observed">
        Position{measured ? " and magnetic measurements" : report ? ", spots and size, reported by NOAA" : ", taken from a recorded flare"}. Drawn loops and spots are
        illustrative.
      </Evidence>
      <PredictionPanel region={region} />
      <section>
        <h3>Measurements</h3>
        <Facts
          items={[
            ["Position", `${formatPosition(position.latitude_deg, position.longitude_deg)} ${report ? `in the report of ${formatDateTime(position.valid_at).slice(0, -11)}` : `at ${formatDateTime(position.valid_at)}`}`],
            ["Position source", <SourceLink key="p" source={position.source} />],
            ...(observation && measured
              ? ([
                  ["Measured", formatDateTime(observation.observed_at)],
                  ["Magnetic flux", scientific(measured.sharp_usflux, "Mx")],
                  ["Free magnetic energy", scientific(measured.sharp_totpot, "erg/cm")],
                  ["Measurement source", <SourceLink key="m" source={observation.source} />],
                ] as [string, ReactNode][])
              : []),
            ...(report
              ? ([
                  ["Sunspots", report.sunspots ?? "not reported"],
                  ["Area", report.area_microhemispheres === null ? "not reported" : `${report.area_microhemispheres} millionths of the visible hemisphere`],
                  ["Magnetic class", report.magnetic_class ?? "not reported"],
                ] as [string, ReactNode][])
              : []),
          ]}
        />
      </section>
      {report && (
        <section>
          <h3>Forecast by NOAA&rsquo;s forecasters</h3>
          <Facts
            items={(["c", "m", "x"] as const).map((letter) => [
              `Chance of a class ${letter.toUpperCase()} flare`,
              report.noaa_forecast_percent[letter] === null ? "not reported" : `${report.noaa_forecast_percent[letter]}%`,
            ])}
          />
          <p className={styles.small}>Made by people at NOAA for this region. It is not a result of our AI model.</p>
        </section>
      )}
    </>
  );
}

function scientific(value: number | null, unit: string) {
  if (value === null) return "missing";
  const [mantissa, exponent] = value.toExponential(2).split("e");
  return (
    <>
      {mantissa} × 10<sup>{Number(exponent)}</sup> {unit}
    </>
  );
}

function FlarePanel({ flare }: { flare: Flare }) {
  const select = useSimulator((state) => state.select);
  const surface = useSimulator((state) => state.surface);
  const setSurface = useSimulator((state) => state.setSurface);
  const region = flare.active_region;
  return (
    <>
      <h2>{flare.flare_class} flare</h2>
      <Evidence kind="observed">Recorded by GOES X-ray sensors. This event really happened.</Evidence>
      <Facts
        items={[
          ["Region", flare.active_region ?? "not reported"],
          ["Began", formatDateTime(flare.start)],
          ["Peak", `${formatTime(flare.peak)} UTC`],
          ["Ended", flare.end ? `${formatTime(flare.end)} UTC` : "not reported"],
          ["Source", <SourceLink key="s" source={flare.source} />],
        ]}
      />
      {flare.cme && <ObservedCme flare={flare} />}
      <p className={styles.small}>
        The flare animation below does not reproduce this event, and this record is not an AI result.
      </p>
      {surface === "generated" ? (
        <button type="button" onClick={() => setSurface("aia-193")}>
          Show the real image nearest to the peak
        </button>
      ) : (
        <p className={styles.small}>The Sun shows the real image nearest to the peak.</p>
      )}
      {region !== null && (
        <button type="button" onClick={() => select({ kind: "region", region })}>
          Show region {region} and its AI result
        </button>
      )}
    </>
  );
}
