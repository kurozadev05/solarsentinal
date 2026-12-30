import type { LiveRows } from "@/lib/live-api";

/** The only place in the frontend that knows how to reach the backend. */
const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface Readiness {
  status: "ok" | "degraded" | "unavailable";
  checks: Record<string, string>;
}

export interface Source {
  title: string;
  url: string;
}

export interface DataQuality {
  status: "complete" | "incomplete" | "no_measurements";
  missing_inputs: string[];
  age_days: number | null;
  stale: boolean;
}

export interface ActiveRegion {
  active_region: number;
  position: { latitude_deg: number; longitude_deg: number; valid_at: string; source: Source };
  observation: {
    observed_at: string;
    measurements: Record<string, number | null>;
    source: Source;
  } | null;
  data_quality: DataQuality;
  /** NOAA's daily report on this region, only for today. */
  report?: LiveRows["solar-regions"];
}

export interface Flare {
  id: string;
  /** null when the source names no region */
  active_region: number | null;
  flare_class: string;
  start: string;
  peak: string;
  end: string | null;
  source: Source;
  cme: {
    first_seen: string;
    instrument: string;
    width_deg: number;
    plane_of_sky_speed_km_s: number;
    source: Source;
  } | null;
}

export interface ModelInfo {
  model_version: string;
  algorithm: string;
  target_description: string;
  is_24_hour_forecast: boolean;
  training: { train: { regions: number }; test: { regions: number; from: string; to: string } };
  evaluation: {
    test: { precision: number; recall: number; roc_auc: number | null };
    test_95_percent_interval_by_region?: { roc_auc: [number, number] };
  } | null;
}

export interface RegionPrediction {
  active_region: number;
  observed_at: string;
  data_quality: DataQuality;
  in_unseen_test_period: boolean;
  prediction: {
    predicted_class: 0 | 1;
    predicted_label: string;
    positive_class_probability: number;
    positive_class_label: string;
    decision_threshold: number;
    target_description: string;
    model_version: string;
    input_validation: { status: string; outside_training_range: string[] };
  };
  explanation: {
    contributions: { feature: string; value: number; contribution: number }[];
  } | null;
}

export class ApiError extends Error {
  /** status is null when the backend itself could not be reached. */
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
  }
}

export async function get<T>(path: string, signal?: AbortSignal, accept: number[] = []): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, { signal, cache: "no-store" });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("The backend cannot be reached.", null);
  }
  if (response.ok || accept.includes(response.status)) return response.json();
  const problem = await response.json().catch(() => null);
  throw new ApiError(problem?.detail ?? `The backend answered HTTP ${response.status}.`, response.status);
}

// 503 is an expected answer here: its body says which dependency is down.
export const getReadiness = (signal?: AbortSignal) => get<Readiness>("/health/ready", signal, [503]);

export const getActiveRegions = (signal?: AbortSignal) =>
  get<{ snapshot_time: string; items: ActiveRegion[] }>("/api/v1/active-regions", signal);

export const getFlares = (signal?: AbortSignal) => get<{ items: Flare[] }>("/api/v1/flares", signal);

export const getModel = (signal?: AbortSignal) => get<ModelInfo>("/api/v1/model", signal);

export const getPrediction = (region: number, signal?: AbortSignal) =>
  get<RegionPrediction>(`/api/v1/active-regions/${region}/prediction`, signal);
