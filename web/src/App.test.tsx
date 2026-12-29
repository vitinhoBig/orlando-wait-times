import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";
import type { LiveResponse, Ride } from "./api";

const STALE = /checked over 15 minutes ago/;
const NO_REFRESH = "Couldn't refresh. Showing the last waits we got.";

function ride(over: Partial<Ride> = {}): Ride {
  return {
    id: "a", name: "Mako", status: "OPERATING", wait_min: 25,
    last_changed: "2026-12-29T14:00:00Z", ...over,
  };
}

function body(over: Partial<LiveResponse> = {}): LiveResponse {
  return {
    park_id: "p", park_name: "SeaWorld Orlando", checked_at: "2026-12-29T15:00:00Z",
    checked_age_seconds: 0, rides: [ride()], ...over,
  };
}

const ok = (data: LiveResponse) =>
  Promise.resolve({ ok: true, json: () => Promise.resolve(data) } as Response);
const down = () => Promise.resolve({ ok: false, status: 503 } as Response);
const never = () => new Promise<Response>(() => {});

let fetchMock = vi.fn<typeof fetch>();
let visibility: DocumentVisibilityState = "visible";
Object.defineProperty(document, "visibilityState", { get: () => visibility });

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-29T15:00:00Z"));
  visibility = "visible";
  fetchMock = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const wait = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

async function show(data: LiveResponse = body()) {
  fetchMock.mockImplementation(() => ok(data));
  render(<App />);
  await wait();
}

async function changeVisibility(state: DocumentVisibilityState) {
  visibility = state;
  await act(async () => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

const text = () => document.body.textContent!.replace(/\s+/g, " ");
const rows = () =>
  screen.getAllByRole("listitem").map((li) => li.textContent!.replace(/\s+/g, " "));
const attribution = () =>
  screen.getByRole("link", { name: "Powered by ThemeParks.wiki" }).getAttribute("href");

test("lists each ride with wait, status and changed time in New York time", async () => {
  await show(body({
    rides: [ride(), ride({ id: "b", name: "Kraken", status: "CLOSED", wait_min: null,
                           last_changed: "2026-12-28T15:02:58Z" })],
  }));
  expect(screen.getByRole("heading").textContent).toBe("SeaWorld Orlando");
  expect(text()).toContain("Checked 10:00 AM ET");
  expect(rows()[0]).toContain("Mako");
  expect(rows()[0]).toContain("25 min");
  expect(rows()[0]).toContain("Open · changed 9:00 AM ET");
  expect(rows()[1]).toContain("Closed · changed Dec 28, 10:02 AM ET");
});

test('a missing wait shows "No wait posted" and never 0', async () => {
  await show(body({ rides: [ride({ wait_min: null })] }));
  expect(rows()[0]).toContain("No wait posted");
  expect(text()).not.toContain("0 min");
});

test('a real zero shows "0 min"', async () => {
  await show(body({ rides: [ride({ wait_min: 0 })] }));
  expect(rows()[0]).toContain("0 min");
});

test.each([
  ["CLOSED", "Closed"],
  ["DOWN", "Temporarily down"],
  ["REFURBISHMENT", "Refurbishment"],
  ["SOMETHING_NEW", "Status unknown"],
  [null, "Status unknown"],
])("status %s shows %s and no wait", async (status, label) => {
  await show(body({ rides: [ride({ status })] }));
  expect(rows()[0]).toContain(label);
  expect(rows()[0]).not.toContain("min");
});

test("attribution link is there while loading", () => {
  fetchMock.mockImplementation(never);
  render(<App />);
  expect(text()).toContain("Loading waits…");
  expect(attribution()).toBe("https://www.themeparks.wiki/");
});

test("attribution link is there when the first fetch fails", async () => {
  fetchMock.mockImplementation(down);
  render(<App />);
  await wait();
  expect(text()).toContain("Live waits are unavailable.");
  expect(attribution()).toBe("https://www.themeparks.wiki/");
});

test("attribution link is there with data", async () => {
  await show();
  expect(attribution()).toBe("https://www.themeparks.wiki/");
});

test("says so when no rides are reported", async () => {
  await show(body({ rides: [] }));
  expect(text()).toContain("No rides reported right now.");
});

test.each([[900, false], [901, true]])("a check %i seconds old warns: %s", async (age, warns) => {
  await show(body({ checked_age_seconds: age }));
  expect(STALE.test(text())).toBe(warns);
});

test("a ride unchanged for hours with a recent check does not warn", async () => {
  await show(body({ rides: [ride({ last_changed: "2026-12-29T03:00:00Z" })] }));
  expect(STALE.test(text())).toBe(false);
});

test("a failed refresh keeps the list and says so", async () => {
  await show();
  fetchMock.mockImplementation(down);
  await wait(60_000);
  expect(rows()).toHaveLength(1);
  expect(text()).toContain(NO_REFRESH);
  expect(STALE.test(text())).toBe(false);
});

test("after 15 minutes of failed refreshes the warning appears", async () => {
  await show();
  fetchMock.mockImplementation(down);
  await wait(16 * 60_000);
  expect(rows()).toHaveLength(1);
  expect(STALE.test(text())).toBe(true);
});

test("a tab reopened hours later fetches at once and warns until it has an answer", async () => {
  await show();
  await changeVisibility("hidden");
  expect(fetchMock).toHaveBeenCalledTimes(1);
  vi.setSystemTime(new Date("2026-12-29T18:00:00Z"));
  fetchMock.mockImplementation(never);
  await changeVisibility("visible");
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(STALE.test(text())).toBe(true);
});

test("an older answer that arrives late does not replace a newer one", async () => {
  let answerFirst!: (response: Response) => void;
  fetchMock.mockImplementationOnce(() => new Promise((resolve) => (answerFirst = resolve)));
  fetchMock.mockImplementation(() => ok(body({ rides: [ride({ wait_min: 40 })] })));
  render(<App />);
  await changeVisibility("visible");
  await act(async () => answerFirst(await ok(body({ rides: [ride({ wait_min: 5 })] }))));
  expect(rows()[0]).toContain("40 min");
});

test("gives up on a request that hangs", async () => {
  fetchMock.mockImplementation((_url, init) => new Promise((_resolve, reject) => {
    init!.signal!.addEventListener("abort", () => reject(new Error("aborted")));
  }));
  render(<App />);
  await wait(20_000);
  expect(text()).toContain("Live waits are unavailable.");
});
