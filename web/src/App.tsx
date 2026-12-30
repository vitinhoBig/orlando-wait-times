import { useEffect, useState } from "react";
import { fetchLive, type LiveResponse } from "./api";
import { parkTime, statusLabel, waitLabel } from "./format";

const REFRESH_MS = 60_000;
const TICK_MS = 30_000;
const STALE_SECONDS = 15 * 60;

type Received = { data: LiveResponse; receivedAt: number };

function useLive() {
  const [live, setLive] = useState<Received | null>(null);
  const [failed, setFailed] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    let active = true;
    let latest = 0;

    async function refresh() {
      const request = ++latest;
      try {
        const data = await fetchLive();
        if (!active || request !== latest) return;
        setLive({ data, receivedAt: Date.now() });
        setNow(Date.now());
        setFailed(false);
      } catch {
        if (active && request === latest) setFailed(true);
      }
    }

    function onVisibilityChange() {
      if (document.visibilityState !== "visible") return;
      setNow(Date.now()); // the age may have grown by hours while hidden
      refresh();
    }

    refresh();
    const refreshTimer = setInterval(refresh, REFRESH_MS);
    const tickTimer = setInterval(() => setNow(Date.now()), TICK_MS);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      active = false;
      clearInterval(refreshTimer);
      clearInterval(tickTimer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, []);

  // Age of our last successful check: the backend's figure plus the time since it arrived.
  const age = live
    ? live.data.checked_age_seconds + Math.max(0, now - live.receivedAt) / 1000
    : 0;
  return { data: live?.data ?? null, failed, stale: age > STALE_SECONDS };
}

export default function App() {
  const { data, failed, stale } = useLive();

  return (
    <main>
      <header>
        <h1>{data?.park_name ?? "Live waits"}</h1>
        {data && <p className="detail">Checked {parkTime(data.checked_at)}</p>}
      </header>

      {stale && (
        <p className="warning" role="alert">
          These waits were checked over 15 minutes ago and may be wrong.
        </p>
      )}
      {failed && (
        <p className="warning" role="status">
          {data ? "Couldn't refresh. Showing the last waits we got." : "Live waits are unavailable."}
        </p>
      )}
      {!data && !failed && <p>Loading waits…</p>}
      {data && data.rides.length === 0 && <p>No rides reported right now.</p>}

      {data && (
        <ul>
          {data.rides.map((ride) => (
            <li key={ride.id}>
              <span className="name">{ride.name}</span>
              <span className="wait">{waitLabel(ride)}</span>
              <span className="detail">
                {statusLabel(ride.status)}
                {ride.last_changed && ` · changed ${parkTime(ride.last_changed)}`}
              </span>
            </li>
          ))}
        </ul>
      )}

      <footer>
        <a href="https://www.themeparks.wiki/">Powered by ThemeParks.wiki</a>
      </footer>
    </main>
  );
}
