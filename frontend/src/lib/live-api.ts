/** Current conditions from NOAA, through our backend. Monitoring only, never our forecast. */
import { get, type Source } from "@/lib/api-client";

/** How often the page asks our backend. The backend decides when NOAA is asked. */
export const LIVE_REFRESH = 30_000;

type Row<T> = T & { time: string };

export interface LiveRows {
  xray: Row<{ long_w_m2: number | null; flare_class: string | null; satellite: string }>;
  "solar-wind": Row<{ speed_km_s: number | null; density_per_cm3: number | null; spacecraft: string }>;
  "solar-wind/magnetic-field": Row<{ bt_nt: number | null; bz_gsm_nt: number | null; spacecraft: string }>;
  "kp-index": Row<{ kp: number; kind: "observed" | "estimated" | "predicted"; noaa_scale: string | null }>;
  alerts: Row<{ id: string; headline: string; message: string }>;
  "solar-regions": Row<{
    active_region: number;
    location: string | null;
    position: { latitude_deg: number; longitude_deg: number } | null;
    area_microhemispheres: number | null;
    sunspots: number | null;
    spot_class: string | null;
    magnetic_class: string | null;
    noaa_forecast_percent: Record<"c" | "m" | "x", number | null>;
  }>;
  "radio-flux": Row<{ flux_sfu: number | null }>;
  "flare-probabilities": Row<{
    c_class_1_day: number | null;
    m_class_1_day: number | null;
    x_class_1_day: number | null;
  }>;
}

export interface LiveData<T> {
  title: string;
  status: "fresh" | "stale";
  observed_at: string | null;
  retrieved_at: string;
  checked_at: string | null;
  last_error: string | null;
  source: Source;
  items: T[];
}

export const getLive = <K extends keyof LiveRows>(name: K, signal?: AbortSignal) =>
  get<LiveData<LiveRows[K]>>(`/api/live/${name}`, signal);

export interface LiveStatus {
  items: {
    dataset: string;
    title: string;
    status: "fresh" | "stale" | "unavailable";
    observed_at: string | null;
    last_success_at: string | null;
    next_update_at: string | null;
    interval_seconds: number;
    last_error: string | null;
    url: string;
  }[];
}

export const getLiveStatus = (signal?: AbortSignal) => get<LiveStatus>("/api/live/status", signal);

export interface LivePrediction {
  available: boolean;
  reasons: string[];
  missing_inputs: string[] | null;
}

export const getLivePrediction = (signal?: AbortSignal) => get<LivePrediction>("/api/live/ai-prediction", signal);
