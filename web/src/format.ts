import type { Ride } from "./api";

const PARK_TZ = "America/New_York";
const clock = new Intl.DateTimeFormat("en-US", {
  timeZone: PARK_TZ, hour: "numeric", minute: "2-digit",
});
const day = new Intl.DateTimeFormat("en-US", {
  timeZone: PARK_TZ, month: "short", day: "numeric",
});

const STATUS_LABELS: Record<string, string> = {
  OPERATING: "Open",
  DOWN: "Temporarily down",
  CLOSED: "Closed",
  REFURBISHMENT: "Refurbishment",
};

export function statusLabel(status: string | null): string {
  return STATUS_LABELS[status ?? ""] ?? "Status unknown";
}

export function waitLabel(ride: Ride): string {
  if (ride.status !== "OPERATING") return "";
  // null is "no value"; 0 is a wait the park really reported.
  return ride.wait_min === null ? "No wait posted" : `${ride.wait_min} min`;
}

/** Park time, with the date when it is not today at the park. */
export function parkTime(iso: string): string {
  const at = new Date(iso);
  const time = `${clock.format(at)} ET`;
  return day.format(at) === day.format(new Date()) ? time : `${day.format(at)}, ${time}`;
}
