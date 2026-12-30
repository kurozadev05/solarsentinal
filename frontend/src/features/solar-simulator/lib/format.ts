export * from "@/lib/format";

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
