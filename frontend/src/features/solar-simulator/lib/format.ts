const DATE_TIME = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  hour12: false, timeZone: "UTC",
});
const TIME = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC",
});

export const formatDateTime = (iso: string) => `${DATE_TIME.format(new Date(iso))} UTC`;
export const formatTime = (iso: string) => TIME.format(new Date(iso));
export const formatPercent = (share: number) => `${Math.round(share * 100)}%`;

export function formatAge(days: number): string {
  if (days < 1) return `${Math.round(days * 24)} hours old`;
  if (days < 730) return `${Math.round(days)} days old`;
  return `${(days / 365.25).toFixed(1)} years old`;
}

/** Heliographic coordinates in the usual notation, such as S27 E05. */
export function formatPosition(latitude: number, longitude: number): string {
  const part = (value: number, positive: string, negative: string) =>
    `${value >= 0 ? positive : negative}${String(Math.abs(value)).padStart(2, "0")}`;
  return `${part(latitude, "N", "S")} ${part(longitude, "W", "E")}`;
}

/** Names a person can read. Units appear only where the data source documents them. */
export const FEATURE_NAMES: Record<string, string> = {
  hed_energy: "Free magnetic energy, core",
  hed_shear_mean: "Mean shear angle, core",
  hed_uj_mean: "Mean vertical current, core",
  hed_uhc_mean: "Mean current helicity, core",
  hed_gbh_mean: "Horizontal field gradient, core",
  hed_alp_mean: "Mean twist, core",
  sharp_totusjh: "Total current helicity",
  sharp_totpot: "Total free magnetic energy",
  sharp_totusjz: "Total vertical current",
  sharp_absnjzh: "Net current helicity",
  sharp_savncpp: "Net current per polarity",
  sharp_usflux: "Total magnetic flux",
  sharp_area_acr: "Strong-field area",
  sharp_meanpot: "Mean free magnetic energy",
  sharp_r_value: "Flux near the polarity line (log)",
  sharp_shrgt45: "Area with shear above 45°",
};
