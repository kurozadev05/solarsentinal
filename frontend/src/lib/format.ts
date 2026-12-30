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

/** The UTC day of a time, such as 2021-10-28, optionally moved by whole days. */
export function utcDay(time: string | number | Date, offset = 0): string {
  return new Date(new Date(time).getTime() + offset * 86_400_000).toISOString().slice(0, 10);
}
