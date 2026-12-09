import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { byWeek, weekOf } from "./weeks";

// Times at noon, so the week is the same in any zone the tests run in.
describe("the week a time falls in (Ships' trains, Incidents' closed ones)", () => {
  beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-07T12:00:00Z")); });
  afterEach(() => { vi.useRealTimers(); });

  it("names a week Monday to Sunday, its month once when both ends share it", () => {
    expect(weekOf("2026-11-25T12:00:00Z")).toEqual({ key: "2026-11-23", name: "23 to 29 Nov" });
    expect(weekOf("2026-12-06T12:00:00Z")).toEqual({ key: "2026-11-30", name: "30 Nov to 6 Dec" });
    expect(weekOf("2026-11-30T12:00:00Z").key).toBe("2026-11-30");          // a Monday starts its own week
  });

  it("adds the year to a week that ends in another year, and names both months across a year's end", () => {
    expect(weekOf("2025-11-26T12:00:00Z").name).toBe("24 to 30 Nov 2025");
    expect(weekOf("2025-12-31T12:00:00Z").name).toBe("29 Dec to 4 Jan");
  });

  it("groups rows by week, the newest week first, each week's rows in the order given", () => {
    const rows = [{ n: 3, at: "2026-12-02T12:00:00Z" }, { n: 2, at: "2026-11-24T12:00:00Z" }, { n: 1, at: "2026-12-01T12:00:00Z" }];
    expect(byWeek(rows, (r) => r.at).map((g) => [g.week.name, g.rows.map((r) => r.n)])).toEqual([
      ["30 Nov to 6 Dec", [3, 1]], ["23 to 29 Nov", [2]]]);
  });
});
