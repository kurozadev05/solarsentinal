import { type ActiveRegion, type Flare, getActiveRegions, getFlares } from "@/lib/api-client";
import { utcDay } from "@/lib/format";
import { getLive, type LiveData, type LiveRows } from "@/lib/live-api";
import { getEvents, type NasaEvent } from "@/lib/nasa-api";

/** The one day with checked measurements, for which the AI model has results. */
export const AI_DAY = "2021-10-28";

export interface DayData {
  /** The moment the scene stands for. */
  time: string;
  regions: ActiveRegion[];
  flares: Flare[];
  /** Set when the data is real but older than it should be. */
  warning: string | null;
}

const DONKI = "NASA DONKI";

function toFlare(event: NasaEvent<"flare">): Flare {
  const { flare_class, begin, peak, end, active_region } = event.details;
  return {
    id: event.source_event_id,
    active_region,
    flare_class: flare_class ?? "unclassified",
    start: begin ?? event.event_time,
    peak: peak ?? event.event_time,
    end,
    source: { title: DONKI, url: event.source_url ?? "https://ccmc.gsfc.nasa.gov/tools/DONKI/" },
    cme: null,
  };
}

const NO_MEASUREMENTS = { status: "no_measurements", missing_inputs: [], age_days: null, stale: true } as const;

/** Regions that NOAA reports today, with NOAA's positions. */
function toReportedRegions(data: LiveData<LiveRows["solar-regions"]>): ActiveRegion[] {
  return data.items.flatMap((report) =>
    report.position
      ? {
          active_region: report.active_region,
          position: { ...report.position, valid_at: report.time, source: data.source },
          observation: null,
          data_quality: { ...NO_MEASUREMENTS, missing_inputs: [] },
          report,
        }
      : [],
  );
}

/** Regions are known only through their flares: take the flare nearest to the scene's time. */
function toRegions(events: NasaEvent<"flare">[], time: string): ActiveRegion[] {
  const distance = (event: NasaEvent) => Math.abs(Date.parse(event.event_time) - Date.parse(time));
  const regions = new Map<number, ActiveRegion>();
  for (const event of [...events].sort((a, b) => distance(a) - distance(b))) {
    const { active_region, position } = event.details;
    if (!active_region || !position || regions.has(active_region)) continue;
    regions.set(active_region, {
      active_region,
      position: { ...position, valid_at: event.event_time, source: toFlare(event).source },
      observation: null,
      data_quality: { ...NO_MEASUREMENTS, missing_inputs: [] },
    });
  }
  return [...regions.values()];
}

export async function loadDay(day: string, signal: AbortSignal): Promise<DayData> {
  if (day === AI_DAY) {
    const [regions, flares] = await Promise.all([getActiveRegions(signal), getFlares(signal)]);
    return { time: regions.snapshot_time, regions: regions.items, flares: flares.items, warning: null };
  }
  const now = new Date().toISOString();
  const noon = `${day}T12:00:00Z`;
  const isToday = day === utcDay(now);
  const time = isToday || noon > now ? now : noon;
  // Without NOAA's report the regions known from flares are still shown.
  const reported = isToday ? getLive("solar-regions", signal).catch(() => null) : null;
  const page = await getEvents("flare", utcDay(noon, -1), utcDay(noon, 1), signal);
  const report = await reported;
  const regions = report ? toReportedRegions(report) : [];
  const known = new Set(regions.map((region) => region.active_region));
  regions.push(...toRegions(page.items, time).filter((region) => !known.has(region.active_region)));
  const warnings = [];
  if (page.sync.status === "stale") warnings.push(`NASA did not answer. Showing stored data. ${page.sync.error}`);
  if (isToday && !report) warnings.push("NOAA\u2019s list of active regions is unavailable, so regions may be missing.");
  if (report?.status === "stale") warnings.push("NOAA\u2019s list of active regions is out of date.");
  return {
    time,
    regions,
    flares: page.items.map(toFlare).sort((a, b) => a.peak.localeCompare(b.peak)),
    warning: warnings.join(" ") || null,
  };
}
