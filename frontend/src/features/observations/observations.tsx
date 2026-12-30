"use client";

import { useCallback, useMemo, useState } from "react";

import { SiteHeader } from "@/components/site-header";
import { formatDateTime, formatTime, utcDay } from "@/lib/format";
import { type Category, getEvents, getInstruments, type NasaEvent } from "@/lib/nasa-api";
import { type RequestState, useRequest } from "@/lib/use-request";

import { CATEGORY_NAMES, headline } from "./describe";
import { EventDetailsPanel } from "./event-details";
import { ImageViewer } from "./image-viewer";
import { RegionMonitor, SourceMonitor } from "./monitors";
import styles from "./observations.module.css";

const REFRESH = 10 * 60_000;
const EXAMPLE = { start: "2021-10-26", end: "2021-11-02" };
const FIRST_DAY = "2010-04-01";
/** The backend accepts at most 120 days at once. */
const LONGEST = 119;
const CATEGORIES = Object.keys(CATEGORY_NAMES) as Category[];
/** Analyses and messages repeat other events, so they are shown only on request. */
const SHOWN_AT_FIRST = CATEGORIES.filter((c) => c !== "cme_analysis" && c !== "notification");

interface Answer {
  category: Category;
  events: NasaEvent[];
  problem: string | null;
  lastSuccess: string | null;
}

/** Each category is requested on its own, so one failure does not hide the others. */
async function loadAll(start: string, end: string, signal: AbortSignal): Promise<Answer[]> {
  return Promise.all(
    CATEGORIES.map(async (category): Promise<Answer> => {
      try {
        const page = await getEvents(category, start, end, signal);
        return {
          category,
          events: page.items as NasaEvent[],
          problem: page.sync.status === "stale" ? `showing stored data (${page.sync.error})` : null,
          lastSuccess: page.sync.last_success_at,
        };
      } catch (error) {
        if (signal.aborted) throw error;
        return { category, events: [], problem: (error as Error).message, lastSuccess: null };
      }
    }),
  );
}

export function Observations() {
  const today = utcDay(new Date());
  const lastWeek = { start: utcDay(today, -7), end: today };
  const [range, setRange] = useState(lastWeek);
  const { start, end } = range;
  const load = useCallback((signal: AbortSignal) => loadAll(start, end, signal), [start, end]);
  const live = end === today;
  const { state } = useRequest(load, live ? REFRESH : undefined);

  return (
    <div className={styles.page}>
      <SiteHeader>
        <p>Observed events and images. Nothing on this page is simulated or predicted by our AI.</p>
      </SiteHeader>
      <form className={styles.range} onSubmit={(event) => event.preventDefault()}>
        <DayInput label="From" value={start} max={today} onChange={(day) => setRange({ start: day, end: clamp(end, day, utcDay(day, LONGEST)) })} />
        <DayInput label="To" value={end} max={today} onChange={(day) => setRange({ start: clamp(start, utcDay(day, -LONGEST), day), end: day })} />
        <button type="button" aria-pressed={start === lastWeek.start && live} onClick={() => setRange(lastWeek)}>
          Last 7 days
        </button>
        <button type="button" aria-pressed={start === EXAMPLE.start && end === EXAMPLE.end} onClick={() => setRange(EXAMPLE)}>
          Storm of October 2021
        </button>
        <Freshness state={state} live={live} />
      </form>
      <Browser key={`${start}/${end}`} state={state} end={end} live={live} onExample={() => setRange(EXAMPLE)} />
    </div>
  );
}

/** While a year is being typed, the field briefly holds dates such as 0002-01-01. */
const isUsable = (day: string, max: string) => day >= FIRST_DAY && day <= max;
const clamp = (day: string, low: string, high: string) => (day < low ? low : day > high ? high : day);

function DayInput(props: { label: string; value: string; max: string; onChange: (day: string) => void }) {
  return (
    <label>
      {props.label}
      <input
        type="date"
        value={props.value}
        min={FIRST_DAY}
        max={props.max}
        onChange={(event) => isUsable(event.target.value, props.max) && props.onChange(event.target.value)}
      />
    </label>
  );
}

function Freshness({ state, live }: { state: RequestState<Answer[]>; live: boolean }) {
  if (state.status !== "ready") return <p role="status">{state.status === "loading" ? "Asking NASA…" : ""}</p>;
  const times = state.data.map((a) => a.lastSuccess).filter((t) => t !== null);
  if (!times.length) return <p role="alert">NASA event data is unavailable</p>;
  return (
    <p>
      {live ? "Current" : "Archive"}, synchronized {formatDateTime(times.sort()[0])}
    </p>
  );
}

interface BrowserProps {
  state: RequestState<Answer[]>;
  end: string;
  live: boolean;
  onExample: () => void;
}

function Browser({ state, end, live, onExample }: BrowserProps) {
  const instruments = useRequest(getInstruments);
  const [visible, setVisible] = useState<Category[]>(SHOWN_AT_FIRST);
  const [chosen, setChosen] = useState<string | null>(null);
  const [instrument, setInstrument] = useState("aia-193");
  // Fixed while the page is open, so that the image does not reload on every render.
  const [now] = useState(() => new Date().toISOString());

  const answers = useMemo(() => (state.status === "ready" ? state.data : []), [state]);
  const events = useMemo(
    () =>
      answers
        .filter((a) => visible.includes(a.category))
        .flatMap((a) => a.events)
        .sort((a, b) => b.event_time.localeCompare(a.event_time)),
    [answers, visible],
  );
  // One message per cause, naming all categories it affects.
  const problems = CATEGORIES.reduce<[string, string[]][]>((list, category) => {
    const problem = answers.find((a) => a.category === category)?.problem;
    if (!problem) return list;
    const same = list.find(([text]) => text === problem);
    if (same) same[1].push(CATEGORY_NAMES[category]);
    else list.push([problem, [CATEGORY_NAMES[category]]]);
    return list;
  }, []);
  const event = answers.flatMap((a) => a.events).find((e) => e.source_event_id === chosen);
  const time = event?.event_time ?? (live ? now : `${end}T12:00:00Z`);

  const choose = (next: NasaEvent) => {
    setChosen(next.source_event_id);
    // A CME is seen beside the Sun, by a coronagraph. Everything else is seen on it.
    if (next.category === "cme" && !instrument.startsWith("lasco")) setInstrument("lasco-c2");
    if (next.category === "flare" && instrument.startsWith("lasco")) setInstrument("aia-193");
  };

  return (
    <main className={styles.columns}>
      <section className={styles.events} aria-label="Events">
        <fieldset className={styles.filters}>
          <legend>Show</legend>
          {CATEGORIES.map((category) => {
            const answer = answers.find((a) => a.category === category);
            return (
              <label key={category}>
                <input
                  type="checkbox"
                  checked={visible.includes(category)}
                  onChange={() =>
                    setVisible((v) => (v.includes(category) ? v.filter((c) => c !== category) : [...v, category]))
                  }
                />
                {CATEGORY_NAMES[category]} {answer && !answer.problem && <span>{answer.events.length}</span>}
              </label>
            );
          })}
        </fieldset>
        {problems.map(([problem, categories]) => (
          <p key={problem} className={styles.notice} role="alert">
            <strong>{categories.length === CATEGORIES.length ? "All events" : categories.join(", ")}:</strong> {problem}
          </p>
        ))}
        {state.status === "loading" && <p role="status">Asking NASA for events…</p>}
        {state.status === "ready" && events.length === 0 && !answers.every((a) => a.problem) && (
          <div className={styles.notice}>
            <p>NASA lists no such events in these days.</p>
            <button type="button" onClick={onExample}>
              Show the storm of October 2021
            </button>
          </div>
        )}
        <EventList events={events} chosen={chosen} onChoose={choose} />
      </section>

      <div className={styles.center}>
        {instruments.state.status === "ready" && (
          <ImageViewer
            instruments={instruments.state.data.items}
            instrument={instrument}
            onInstrument={setInstrument}
            time={time}
          />
        )}
        {instruments.state.status === "failed" && (
          <div className={styles.frame} role="alert">
            <p>No image. {instruments.state.error.message}</p>
          </div>
        )}
      </div>

      <aside className={styles.side}>
        {event ? <EventDetailsPanel event={event} /> : <p>Select an event for its details and the image from that time.</p>}
        {state.status !== "loading" && (
          <>
            <SourceMonitor revision={answers.length} />
            <RegionMonitor />
          </>
        )}
      </aside>
    </main>
  );
}

function EventList(props: { events: NasaEvent[]; chosen: string | null; onChoose: (event: NasaEvent) => void }) {
  const days = new Map<string, NasaEvent[]>();
  for (const event of props.events) {
    const day = utcDay(event.event_time);
    days.set(day, [...(days.get(day) ?? []), event]);
  }
  return [...days].map(([day, events]) => (
    <section key={day} className={styles.day}>
      <h2>{new Date(day).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}</h2>
      <ul>
        {events.map((event) => (
          <li key={`${event.category}/${event.source_event_id}`}>
            <button
              type="button"
              aria-pressed={event.source_event_id === props.chosen}
              onClick={() => props.onChoose(event)}
            >
              <time dateTime={event.event_time}>{formatTime(event.event_time)}</time>
              {headline(event)}
            </button>
          </li>
        ))}
      </ul>
    </section>
  ));
}
