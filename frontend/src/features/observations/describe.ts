import type { Category, NasaEvent } from "@/lib/nasa-api";

export const CATEGORY_NAMES: Record<Category, string> = {
  flare: "Solar flares",
  cme: "CMEs",
  cme_analysis: "CME analyses",
  geomagnetic_storm: "Geomagnetic storms",
  solar_particle_event: "Particle events",
  interplanetary_shock: "Shocks",
  notification: "Notifications",
};

/** One line for the list. Values that NASA did not report are left out, not guessed. */
export function headline(event: NasaEvent): string {
  switch (event.category) {
    case "flare": {
      const { flare_class, active_region } = event.details;
      return `${flare_class ?? "Unclassified"} flare${active_region ? `, region ${active_region}` : ""}`;
    }
    case "cme": {
      const speed = event.details.analysis?.speed_km_s;
      return `CME${speed ? `, ${Math.round(speed)} km/s` : ", not analysed"}`;
    }
    case "cme_analysis": {
      const speed = event.details.speed_km_s;
      return `CME analysis${speed ? `, ${Math.round(speed)} km/s` : ""}`;
    }
    case "geomagnetic_storm":
      return `Geomagnetic storm${event.details.kp_max !== null ? `, Kp up to ${event.details.kp_max}` : ""}`;
    case "solar_particle_event":
      return `Energetic particles at ${event.details.instruments[0]?.split(":")[0] ?? "an unnamed instrument"}`;
    case "interplanetary_shock":
      return `Shock at ${event.details.location ?? "an unnamed place"}`;
    case "notification":
      return `Notification ${event.source_event_id}`;
  }
}
