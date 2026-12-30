export type Ride = {
  id: string;
  name: string;
  status: string | null;
  wait_min: number | null;
  last_changed: string | null;
};

export type LiveResponse = {
  park_id: string;
  park_name: string;
  checked_at: string;
  checked_age_seconds: number;
  rides: Ride[];
};

const PARK_ID = "27d64dee-d85e-48dc-ad6d-8077445cd946"; // SeaWorld Orlando
const TIMEOUT_MS = 20_000; // longer than the backend's own 10 s wait on ThemeParks.wiki

export async function fetchLive(): Promise<LiveResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(`/api/parks/${PARK_ID}/live`, {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}
