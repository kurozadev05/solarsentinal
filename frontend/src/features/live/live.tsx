"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Facts, SourceLink } from "@/components/evidence";
import { Freshness, Status } from "@/components/freshness";
import { SiteHeader } from "@/components/site-header";
import { headline } from "@/features/observations/describe";
import { formatDateTime, formatTime, utcDay } from "@/lib/format";
import { getLivePrediction, getLiveStatus, LIVE_REFRESH } from "@/lib/live-api";
import { getClosestImage, getEvents, getInstruments } from "@/lib/nasa-api";
import { useLive } from "@/lib/use-live";
import { useRequest } from "@/lib/use-request";

import { KpChart } from "./kp-chart";
import styles from "./live.module.css";
import { Strip } from "./strip";

const DONKI_REFRESH = 5 * 60_000;
const IMAGE_REFRESH = 10 * 60_000;
const CLASSES = ["A", "B", "C", "M", "X"].map((label, i) => ({ value: 10 ** (i - 8), label }));
const ticks = (...values: number[]) => values.map((value) => ({ value, label: String(value).replace("-", "−") }));
const signed = (value: number) => value.toFixed(1).replace("-", "−");

export function Live() {
  return (
    <div className={styles.page}>
      <SiteHeader>
        <p>Measured now, by NOAA and NASA. This page monitors the Sun. It does not forecast flares.</p>
      </SiteHeader>
      <div className={styles.columns}>
        <main className={styles.strips}>
          <Strips />
          <div className={styles.pair}>
            <Regions />
            <Updates />
          </div>
        </main>
        <aside className={styles.side} aria-label="Sun, messages and events">
          <SunNow />
          <Alerts />
          <Events />
          <AiStatus />
        </aside>
      </div>
    </div>
  );
}

function Strips() {
  const xray = useLive("xray");
  const wind = useLive("solar-wind");
  const field = useLive("solar-wind/magnetic-field");
  const kp = useLive("kp-index");
  const [hover, setHover] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), LIVE_REFRESH);
    return () => clearInterval(timer);
  }, []);
  const shared = { now, hover, onHover: setHover };
  return (
    <>
      <header className={styles.intro}>
        <h2>Last 24 hours</h2>
        <p>Point at any chart to read all of them at that time. Times are UTC. Gaps mean that nothing was measured.</p>
      </header>
      <Strip
        {...shared}
        title="Solar X-rays"
        unit="W/m²"
        state={xray}
        value={(row) => row.long_w_m2}
        format={(v) => v.toExponential(1).replace("e-", " × 10⁻").replace(/\d+$/, (n) => [...n].map((d) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[+d]).join(""))}
        note={(row) => row.flare_class && `class ${row.flare_class}`}
        range={[1e-8, 1e-3]}
        ticks={CLASSES}
        log
        instrument={(row) => `${row.satellite}, 0.1 to 0.8 nm`}
      />
      <Strip
        {...shared}
        title="Solar wind speed"
        unit="km/s"
        state={wind}
        value={(row) => row.speed_km_s}
        format={(v) => v.toFixed(0)}
        range={[250, 800]}
        ticks={ticks(300, 500, 700)}
        instrument={(row) => row.spacecraft}
      />
      <Strip
        {...shared}
        title="Solar wind density"
        unit="protons/cm³"
        state={wind}
        value={(row) => row.density_per_cm3}
        format={(v) => v.toFixed(1)}
        range={[0, 20]}
        ticks={ticks(0, 10, 20)}
        instrument={(row) => row.spacecraft}
      />
      <Strip
        {...shared}
        title="Magnetic field Bz"
        unit="nT"
        state={field}
        value={(row) => row.bz_gsm_nt}
        format={signed}
        note={(row) => (row.bz_gsm_nt! < 0 ? "south, couples to Earth’s field" : "north")}
        range={[-10, 10]}
        ticks={ticks(-10, 0, 10)}
        negative
        instrument={(row) => `${row.spacecraft}, GSM`}
      />
      <Strip
        {...shared}
        title="Magnetic field Bt"
        unit="nT"
        state={field}
        value={(row) => row.bt_nt}
        format={signed}
        range={[0, 20]}
        ticks={ticks(0, 10, 20)}
        instrument={(row) => `${row.spacecraft}, total strength`}
      />
      <header className={styles.intro}>
        <h2>Earth’s magnetic field, days</h2>
      </header>
      <KpChart state={kp} />
    </>
  );
}

function SunNow() {
  const [instrument, setInstrument] = useState("aia-193");
  const load = useCallback(
    (signal: AbortSignal) => getClosestImage(instrument, new Date().toISOString(), signal),
    [instrument],
  );
  const { state } = useRequest(load, IMAGE_REFRESH);
  const list = useRequest(getInstruments).state;
  return (
    <section>
      <h2>Latest solar image</h2>
      {state.status === "ready" ? (
        <figure className={styles.sun}>
          {/* The backend serves the file at the size that is shown. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={`${state.data.file_url}?width=1024`}
            alt={`The Sun by ${state.data.instrument} ${state.data.wavelength}`}
            width={state.data.geometry.width_px}
            height={state.data.geometry.height_px}
          />
          <figcaption>
            {state.data.observatory} {state.data.instrument} {state.data.wavelength}, taken{" "}
            {formatDateTime(state.data.observed_at)}. <SourceLink source={state.data.source} />
          </figcaption>
        </figure>
      ) : (
        <p role="status">{state.status === "loading" ? "Looking for the newest image…" : `No image. ${state.error.message}`}</p>
      )}
      {list.status === "ready" && (
        <label className={styles.choice}>
          Instrument
          <select value={instrument} onChange={(event) => setInstrument(event.target.value)}>
            {list.data.items.map((i) => (
              <option key={i.key} value={i.key}>
                {i.instrument} {i.wavelength}
              </option>
            ))}
          </select>
        </label>
      )}
    </section>
  );
}

function Alerts() {
  const state = useLive("alerts");
  return (
    <section>
      <h2>NOAA alerts</h2>
      {state.status !== "ready" ? (
        <Missing state={state} />
      ) : (
        <>
          <ul className={styles.list}>
            {state.data.items.slice(-5).reverse().map((alert) => (
              <li key={alert.id}>
                <details>
                  <summary>
                    {alert.headline} <time dateTime={alert.time}>{formatDateTime(alert.time)}</time>
                  </summary>
                  <pre>{alert.message}</pre>
                </details>
              </li>
            ))}
          </ul>
          <Freshness data={state.data} verb="newest" />
        </>
      )}
    </section>
  );
}

function Regions() {
  const regions = useLive("solar-regions");
  const flux = useLive("radio-flux");
  const chances = useLive("flare-probabilities");
  const radio = flux.status === "ready" ? flux.data.items.findLast((row) => row.flux_sfu !== null) : undefined;
  const chance = chances.status === "ready" ? chances.data.items.at(-1) : undefined;
  return (
    <section>
      <h2>Active regions</h2>
      {regions.status !== "ready" ? (
        <Missing state={regions} />
      ) : (
        <>
          <div className={styles.scroll}>
            <table>
              <thead>
                <tr>
                  <th>Region</th>
                  <th>Position</th>
                  <th>Area</th>
                  <th>Spots</th>
                  <th>Magnetic</th>
                </tr>
              </thead>
              <tbody>
                {regions.data.items.map((r) => (
                  <tr key={r.active_region}>
                    <th scope="row">{r.active_region}</th>
                    <td>{r.location ?? "none"}</td>
                    <td>{r.area_microhemispheres ?? "none"}</td>
                    <td>{r.sunspots ?? "none"}</td>
                    <td>{r.magnetic_class ?? "none"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={styles.quiet}>
            Area in millionths of the visible
            hemisphere. “None”: not reported.
          </p>
          <Freshness data={regions.data} verb="reported for" />
        </>
      )}
      <Facts
        items={[
          [
            "Radio flux, 10.7 cm",
            radio ? `${radio.flux_sfu} sfu, ${formatDateTime(radio.time)}` : "unavailable",
          ],
          [
            "NOAA forecasters’ chance of a flare",
            chance
              ? `C ${percent(chance.c_class_1_day)}, M ${percent(chance.m_class_1_day)}, X ${percent(chance.x_class_1_day)}. Issued for ${formatDateTime(chance.time).slice(0, -11)}. Made by people at NOAA, not by our AI model.`
              : "unavailable",
          ],
        ]}
      />
    </section>
  );
}

const percent = (value: number | null) => (value === null ? "unknown" : `${value}%`);

function Events() {
  const load = useCallback((signal: AbortSignal) => {
    const [start, end] = [utcDay(new Date(), -6), utcDay(new Date())];
    return Promise.all([getEvents("flare", start, end, signal), getEvents("cme", start, end, signal)]);
  }, []);
  const { state } = useRequest(load, DONKI_REFRESH);
  if (state.status !== "ready") {
    return (
      <section>
        <h2>Flares and CMEs, last 7 days</h2>
        <Missing state={state} />
      </section>
    );
  }
  return (
    <section>
      <h2>Flares and CMEs, last 7 days</h2>
      {state.data.map((page, i) => (
        <div key={i}>
          {page.items.length ? (
            <ul className={styles.list}>
              {[...page.items]
                .sort((a, b) => b.event_time.localeCompare(a.event_time))
                .slice(0, 6)
                .map((event) => (
                  <li key={event.source_event_id}>
                    {headline(event)} <time dateTime={event.event_time}>{formatDateTime(event.event_time)}</time>
                  </li>
                ))}
            </ul>
          ) : (
            <p>NASA lists no {i ? "CMEs" : "flares"} in this time.</p>
          )}
          {page.sync.last_success_at && (
            <p className={styles.quiet}>
              <Status value={page.sync.status} /> NASA DONKI, received {formatTime(page.sync.last_success_at)}
              {page.items.length > 6 && `. ${page.items.length} in total`}
              {page.sync.error && `. ${page.sync.error}`}
            </p>
          )}
        </div>
      ))}
      <Link href="/observations">All NASA events</Link>
    </section>
  );
}

function AiStatus() {
  const { state } = useRequest(getLivePrediction);
  return (
    <section>
      <h2>AI model</h2>
      <div className={styles.notice}>
        <strong>Live forecasting is unavailable</strong>
        {state.status === "ready" && state.data.reasons.map((reason) => <p key={reason}>{reason}</p>)}
        {state.status === "failed" && <p>{state.error.message}</p>}
        <p>Solar wind and X-ray values are not used in its place.</p>
      </div>
      <Link href="/">See the model on an archive day</Link>
    </section>
  );
}

function Updates() {
  const { state } = useRequest(getLiveStatus, 10_000);
  return (
    <section>
      <h2>Updates</h2>
      {state.status !== "ready" ? (
        <Missing state={state} />
      ) : (
        <div className={styles.scroll}>
          <table>
            <thead>
              <tr>
                <th>Data</th>
                <th>Status</th>
                <th>Received</th>
                <th>Next</th>
              </tr>
            </thead>
            <tbody>
              {state.data.items.map((item) => (
                <tr key={item.dataset}>
                  <td>
                    <a href={item.url} target="_blank" rel="noreferrer">
                      {item.title}
                    </a>
                  </td>
                  <td>
                    <Status value={item.last_success_at || item.last_error ? item.status : "waiting"} />
                  </td>
                  <td>{item.last_success_at ? formatTime(item.last_success_at) : "never"}</td>
                  <td>{item.next_update_at ? formatTime(item.next_update_at) : "when opened"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Link href="/observations">Status of the NASA sources</Link>
    </section>
  );
}

function Missing({ state }: { state: { status: "loading" } | { status: "failed"; error: Error } }) {
  if (state.status === "loading") return <p role="status">Asking for data…</p>;
  return <p role="alert">Unavailable. {state.error.message}</p>;
}
