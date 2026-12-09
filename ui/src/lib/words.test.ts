// lib/words.ts: today's words for a count and for a time.
import { afterEach, describe, expect, it, vi } from "vitest";
import { ago, agoInFull, clockOf, clockOrDay, dayOf, isToday, pluralOf, when, whenShort } from "./words";

const NOW = new Date("2026-11-26T14:00:00Z");
const before = (min: number) => new Date(NOW.getTime() - min * 60000).toISOString();

describe("words", () => {
  afterEach(() => vi.useRealTimers());
  it("says a count with its word", () => {
    expect([pluralOf(1, "run", "runs"), pluralOf(3, "run", "runs")]).toEqual(["1 run", "3 runs"]);
  });
  it("says how long ago, short and in full", () => {
    vi.useFakeTimers({ now: NOW });
    expect([0, 5, 59, 120].map((m) => ago(before(m)))).toEqual(["just now", "5 min ago", "59 min ago", "2 h ago"]);
    expect(ago(before(60 * 30))).toBe(`on ${when(before(60 * 30))}`);
    expect([0, 1, 6, 89, 120].map((m) => agoInFull(before(m))))
      .toEqual(["just now", "1 minute ago", "6 minutes ago", "89 minutes ago", "2 hours ago"]);
    expect([ago("not a time"), when("not a time")]).toEqual(["not a time", "not a time"]);
  });
  it("says a time of day, a day, and the clock or the day as the screens drew them", () => {
    vi.useFakeTimers({ now: new Date(2026, 10, 26, 14, 0) });        // the machine's own time zone, as the page's
    const today = new Date(2026, 10, 26, 9, 5).toISOString(), earlier = new Date(2026, 10, 20, 0, 1).toISOString();
    expect([clockOf(today), clockOf(undefined), clockOf(null)]).toEqual(["09:05", "", ""]);
    expect([isToday(today), isToday(earlier)]).toEqual([true, false]);
    expect([dayOf(earlier), dayOf(earlier, { month: "short" }), dayOf(earlier, { year: "numeric" })])
      .toEqual(["20 November", "20 Nov", "20 November 2026"]);
    expect([clockOrDay(today), clockOrDay(earlier), clockOrDay(earlier, { month: "short" }, " ")])
      .toEqual(["09:05", "20 November, 00:01", "20 Nov 00:01"]);
    expect([clockOrDay(undefined), clockOrDay("not a time"), whenShort(earlier), whenShort("not a time")])
      .toEqual(["", "not a time", "20 Nov, 00:01", "not a time"]);
  });
});
