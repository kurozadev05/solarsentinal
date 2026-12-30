/** Observed NASA data, always through our backend. Nothing here is predicted or simulated. */
import { type DataQuality, get, type Source } from "@/lib/api-client";

export interface Sync {
  status: "fresh" | "stale";
  last_success_at: string | null;
  error: string | null;
}

export interface CmeAnalysis {
  speed_km_s: number | null;
  half_width_deg: number | null;
  latitude_deg: number | null;
  longitude_deg: number | null;
  time_at_21_5_solar_radii: string | null;
  most_accurate: boolean | null;
  technique: string | null;
}

interface CommonDetails {
  instruments: string[];
  linked_event_ids: string[];
  note: string | null;
}

interface PositionOnSun {
  latitude_deg: number;
  longitude_deg: number;
}

export interface EventDetails {
  flare: CommonDetails & {
    flare_class: string | null;
    begin: string | null;
    peak: string | null;
    end: string | null;
    location: string | null;
    position: PositionOnSun | null;
    active_region: number | null;
  };
  cme: CommonDetails & {
    location: string | null;
    active_region: number | null;
    keywords: string[];
    analysis: CmeAnalysis | null;
    modelled_earth_arrival: string | null;
  };
  cme_analysis: CommonDetails & CmeAnalysis & { cme_id: string };
  geomagnetic_storm: CommonDetails & {
    kp_max: number | null;
    kp_readings: { kp: number; observed_at: string; source: string }[];
  };
  solar_particle_event: CommonDetails;
  interplanetary_shock: CommonDetails & { location: string | null };
  notification: CommonDetails & { message_type: string | null; message: string | null };
}

export type Category = keyof EventDetails;

export type NasaEvent<C extends Category = Category> = {
  [K in Category]: {
    category: K;
    source_event_id: string;
    event_time: string;
    source_url: string | null;
    details: EventDetails[K];
    quality: string;
    issues: string[];
    retrieved_at: string;
  };
}[C];

export interface EventPage<C extends Category> {
  total: number;
  items: NasaEvent<C>[];
  next_cursor: string | null;
  source: Source;
  sync: Sync;
}

const PATHS: Record<Category, string> = {
  flare: "flares",
  cme: "cmes",
  cme_analysis: "cme-analysis",
  geomagnetic_storm: "geomagnetic-storms",
  solar_particle_event: "solar-particles",
  interplanetary_shock: "interplanetary-shocks",
  notification: "notifications",
};

/** start and end are UTC days such as 2021-10-28. Both are included. */
export const getEvents = <C extends Category>(category: C, start: string, end: string, signal?: AbortSignal) =>
  get<EventPage<C>>(`/api/nasa/${PATHS[category]}?start_date=${start}&end_date=${end}&limit=1000`, signal);

export interface Instrument {
  key: string;
  observatory: string;
  instrument: string;
  wavelength: string;
  shows: string;
  full_disk: boolean;
}

export interface SolarImage extends Omit<Instrument, "key"> {
  image_id: string;
  instrument_key: string;
  observed_at: string;
  geometry: {
    width_px: number;
    height_px: number;
    center_x_px: number;
    center_y_px: number;
    solar_radius_px: number | null;
  };
  file_url: string;
  source: Source;
}

export const getInstruments = (signal?: AbortSignal) =>
  get<{ items: Instrument[] }>("/api/nasa/solar-images/instruments", signal);

export const getClosestImage = (instrument: string, time: string, signal?: AbortSignal) =>
  get<SolarImage>(
    `/api/nasa/solar-images/closest?instrument=${instrument}&time=${encodeURIComponent(time)}`,
    signal,
  );

export interface LiveRegions {
  integration: "available" | "pending";
  items: {
    patch_number: number;
    active_regions: number[];
    observed_at: string;
    measurements: Record<string, number | null>;
    position: PositionOnSun | null;
    quality: DataQuality["status"] | "partial";
  }[];
  problem: string | null;
  model_compatibility: {
    compatible: boolean;
    available: string[];
    missing: string[];
    explanation: string;
  } | null;
}

export const getLiveRegions = (signal?: AbortSignal) => get<LiveRegions>("/api/nasa/active-regions", signal);

export interface Provider {
  name: string;
  supplies: string;
  status: "ok" | "failing" | "never_requested" | "pending";
  last_success_at: string | null;
  error: string | null;
  source: Source;
}

export const getProviders = (signal?: AbortSignal) => get<{ providers: Provider[] }>("/api/nasa/status", signal);
