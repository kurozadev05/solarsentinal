"use client";

import { Evidence, Facts, SourceLink } from "@/components/evidence";
import { analysisFacts } from "@/features/observations/event-details";
import type { Flare } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import type { EventPage, NasaEvent } from "@/lib/nasa-api";
import type { RequestState } from "@/lib/use-request";

import { clock } from "../state/clock";
import { type ReportedCone, useSimulator } from "../state/store";
import styles from "./panel.module.css";

const AU_KM = 149_597_871;

interface Props {
  cmes: RequestState<EventPage<"cme">>;
  observed?: Flare;
}

export function CmePanel({ cmes, observed }: Props) {
  const selection = useSimulator((state) => state.selection);
  const select = useSimulator((state) => state.select);
  const events = cmes.status === "ready" ? cmes.data.items : [];
  const chosen = selection.kind === "cme" ? events.find((e) => e.source_event_id === selection.id) : undefined;
  return (
    <>
      <h2>Coronal mass ejection</h2>
      <p>
        A cloud of magnetised plasma thrown off the Sun. They take from about 15 hours to several days to reach
        Earth, if they are aimed at it.
      </p>
      <Evidence kind="illustrative">
        &ldquo;Animate a CME&rdquo; draws an invented cloud. For a CME below, direction and width are NASA&rsquo;s
        reported values, while its shape, brightness and straight path stay simplified. The AI model says nothing
        about CMEs.
      </Evidence>
      <section>
        <h3>Recorded CMEs of these days</h3>
        {cmes.status === "loading" && <p role="status">Asking NASA…</p>}
        {cmes.status === "failed" && <p role="alert">NASA&rsquo;s list is unavailable. {cmes.error.message}</p>}
        {cmes.status === "ready" && !events.length && <p>NASA lists none.</p>}
        {events.length > 0 && (
          <div className={styles.choices}>
            {events.map((event) => (
              <button
                key={event.source_event_id}
                type="button"
                aria-pressed={event === chosen}
                onClick={() => select({ kind: "cme", id: event.source_event_id })}
              >
                {formatDateTime(event.event_time).replace(/ \d{4},/, ",")}
              </button>
            ))}
          </div>
        )}
        {chosen && <ReportedCme event={chosen} />}
      </section>
      {observed && <ObservedCme flare={observed} />}
    </>
  );
}

function ReportedCme({ event }: { event: NasaEvent<"cme"> }) {
  const { analysis, active_region, modelled_earth_arrival: arrival } = event.details;
  const { setScenario, setPaused } = useSimulator.getState();
  const cone = reportedCone(event);
  const speed = analysis?.speed_km_s;
  return (
    <>
      <Facts
        items={[
          ["First seen", formatDateTime(event.event_time)],
          ["Active region", active_region ?? "not reported"],
          ...(analysis ? analysisFacts(analysis) : []),
          ...(speed
            ? ([["1 au at that speed", `${Math.round(AU_KM / speed / 3600)} hours, if it never changed`]] as [string, string][])
            : []),
          ["Arrival at Earth", arrival ? `${formatDateTime(arrival)}, predicted by NASA's ENLIL model` : "no prediction listed"],
          [
            "Source",
            <SourceLink key="s" source={{ title: "NASA DONKI", url: event.source_url ?? "https://ccmc.gsfc.nasa.gov/tools/DONKI/" }} />,
          ],
        ]}
      />
      {cone ? (
        <button
          type="button"
          onClick={() => {
            clock.cme = 0;
            setScenario("cme", { region: null, reported: cone, playing: true });
            setPaused(false);
          }}
        >
          Show in 3D with NASA&rsquo;s direction and width
        </button>
      ) : (
        <p className={styles.small}>NASA reports no direction or width, so it cannot be drawn.</p>
      )}
    </>
  );
}

/** Only if every value was reported. A missing one is never replaced. */
function reportedCone(event: NasaEvent<"cme">): ReportedCone | null {
  const { latitude_deg, longitude_deg, half_width_deg } = event.details.analysis ?? {};
  if (latitude_deg == null || longitude_deg == null || half_width_deg == null) return null;
  return {
    id: event.source_event_id,
    latitude: latitude_deg,
    longitude: longitude_deg,
    halfWidth: half_width_deg,
  };
}

/** A CME from the checked records of the AI day. */
export function ObservedCme({ flare }: { flare: Flare }) {
  const cme = flare.cme;
  if (!cme) return null;
  return (
    <section>
      <h3>Coronagraph report after the {flare.flare_class} flare</h3>
      <Facts
        items={[
          ["First seen", formatDateTime(cme.first_seen)],
          ["Instrument", cme.instrument],
          ["Apparent width", `${cme.width_deg}° (full halo)`],
          ["Speed across the sky", `${cme.plane_of_sky_speed_km_s.toLocaleString("en")} km/s`],
          ["Source", <SourceLink key="s" source={cme.source} />],
        ]}
      />
      <p className={styles.small}>
        This speed is a projection on the sky. It differs from the speed NASA derived in three dimensions.
      </p>
    </section>
  );
}
