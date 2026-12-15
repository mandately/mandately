// Projects' small pictures, each read from the projects read alone: a project's ring (done of listed), its health
// label, its trend over five weeks and its items by state on a row, and its progress over the weeks drawn large on the
// opened row and on its page. Each says in words what it draws, for a screen reader.
import * as React from "react";
import { cn } from "@/lib/cn";
import { dayOf } from "@/lib/words";
import { WeekBars } from "@/kit/figures";
import { Cut } from "@/kit/parts";
import { kindOf, NOTCH, shownKinds, type BurnWeek as Week, type Health, type Phase, type Shape } from "./model";

const CIRCLE = 87.96;           // the ring's length: 2 pi 14

/** Done of listed as a ring; its words are the row's. */
export function Ring({ done, of, className }: { done: number; of: number; className?: string }) {
  const dash = `${of ? (done / of) * CIRCLE : 0} ${CIRCLE}`;
  const ring = { cx: "20", cy: "20", r: "14", fill: "none", strokeWidth: "3" };
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true" className={cn("pj-ring size-control shrink-0", className)}>
      <circle {...ring} className="stroke-border" />
      <circle {...ring} strokeLinecap="round" strokeDasharray={dash} transform="rotate(-90 20 20)" className="stroke-accent" />
    </svg>
  );
}

// The health label's mark: a warning's triangle, on track's tick.
const mark = (d: string, width: string) => (
  <svg viewBox="0 0 16 16" aria-hidden="true" className="size-[calc(var(--spacing-icon)*0.75)] shrink-0 fill-none stroke-current"><path d={d} strokeWidth={width} strokeLinejoin="round" strokeLinecap="round" /></svg>
);

/** The health label: on track while every item has a path, amber with the count while one has none, plain while
 *  nothing serves the list yet (playbooks.yml `checks.live_path`). */
export function HealthLabel({ h, className }: { h: Health; className?: string }) {
  return (
    <span data-health={h.tone} data-flag={h.tone === "warn" ? "" : undefined} title={h.words}
      className={cn("pj-health inline-flex min-w-0 max-w-full items-center gap-inline rounded-button border px-gap py-px text-small",
        h.tone === "warn" ? "border-solid border-warning text-warning" : h.tone === "ok" ? "border-solid border-muted text-accent" : "border-dashed border-muted text-muted", className)}>
      {h.tone === "warn" ? mark("M8 2.5l6 11H2z M8 7v3", "1.6") : h.tone === "ok" ? mark("M3 8.5l3 3 7-7", "2") : null}
      <Cut>{h.words}</Cut>
    </span>
  );
}

const weekDay = (w: Week) => (w.since ? dayOf(w.since, { month: "short", timeZone: "UTC" }) : w.week);
const weekSays = (w: Week) => `${weekDay(w)}: ${w.done} of ${w.scope} done`;
/** The weeks a chart draws, one empty week where the read gives none. */
const drawn = (weeks: readonly Week[]) => (weeks.length ? weeks : [{ week: "", done: 0, scope: 0 }]);
/** The most items on the list in any week, the top of a chart (at least 1). */
export const topOf = (weeks: readonly Week[]) => Math.max(1, ...weeks.map((w) => w.scope));
/** Outcome items over time as bars, a week each, this week last: the items on the list, the part done filled. A
 *  project's (Projects' Progress) and the sum across projects (Reports), one picture (STK-5767). */
export function BurnupBars({ weeks }: { weeks: readonly Week[] }) {
  const top = topOf(weeks);
  return (
    <WeekBars label="Outcome items over time" bars={weeks.map((w) => ({ key: w.week, label: w.week, value: `${w.done}/${w.scope}`,
      share: w.scope / top, done: w.scope ? w.done / w.scope : 0, aria: `${w.week}: ${w.done} of ${w.scope} done`, hooks: { "data-week": w.week } }))} />
  );
}

/** A line through each week's done or listed, at the chart's `x` and `y`. */
const line = (wk: readonly Week[], x: (i: number) => number, y: (v: number) => number, k: "done" | "scope") =>
  wk.map((w, i) => `${x(i)},${y(w[k])}`).join(" ");

/** Five weeks small: the items on the list dashed, the items done solid, this week's dot last. */
export function Trend({ weeks, className }: { weeks: readonly Week[]; className?: string }) {
  const wk = drawn(weeks), top = topOf(wk);
  const x = (i: number) => 6 + i * (88 / Math.max(1, wk.length - 1)), y = (v: number) => 24 - (v / top) * 20;
  const last = wk[wk.length - 1];
  return (
    <svg viewBox="0 0 104 28" role="img" aria-label={`Done ${wk.map((w) => w.done).join(", ")} of ${last.scope} over ${wk.length} weeks`} className={cn("pj-trend h-[calc(var(--spacing-control)*0.8)] w-chart shrink-0", className)}>
      <polyline points={line(wk, x, y, "scope")} fill="none" strokeWidth="1.5" strokeDasharray="3 3" className="stroke-muted" />
      <polyline points={line(wk, x, y, "done")} fill="none" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" className="stroke-accent" />
      <circle cx={x(wk.length - 1)} cy={y(last.done)} r="3" className="fill-accent" />
    </svg>
  );
}

/** The list by state as one bar: done, in work, waiting, no path, no request yet; a dropped item is off the list. */
export function ItemsBar({ s, className }: { s: Shape; className?: string }) {
  const shown = shownKinds(s);
  return (
    <span role="img" aria-label={shown.map((k) => `${s.counts[k.key]} ${k.words.toLowerCase()}`).join(", ") || "No items"}
      className={cn("pj-bar flex h-gap shrink-0 gap-px", className)}>
      {shown.map((k) => <span key={k.key} data-bar={k.key} style={{ "--n": s.counts[k.key] } as React.CSSProperties}
        className={cn("box-border min-w-nudge grow-[var(--n)] basis-0", NOTCH, k.bar)} />)}
      {shown.length ? null : <span className={cn("box-border grow border border-solid border-muted", NOTCH)} />}
    </span>
  );
}

/** A dot of an item's state, as the page's groups mark it. */
export function StateDot({ state, className }: { state: string; className?: string }) {
  return <span aria-hidden="true" className={cn("box-border inline-block size-[calc(var(--spacing-icon)*0.875)] shrink-0 rounded-full", kindOf(state).dot ?? kindOf(state).bar, className)} />;
}

/** The phases of an item's playbook as dots: done filled, now ringed, next and off quiet; their words in its label. */
export function PhaseDots({ phases, says }: { phases: readonly Phase[]; says: string }) {
  return (
    <span role="img" aria-label={says} title={says} className="pj-dots inline-flex shrink-0 gap-inline">
      {phases.filter((ph) => ph.on).map((ph) => <span key={ph.name} className={cn("box-border inline-block size-gap rounded-full",
        ph.state === "done" ? "bg-accent" : ph.state === "now" ? "border-2 border-solid border-accent" : "border border-solid border-muted")} />)}
    </span>
  );
}

// The progress chart's two sizes: the opened row's and the project page's. Its numbers are the chart's own coordinates
// (its viewBox), never sizes on the page.
const SIZES = { row: { w: 560, h: 200, x0: 48, dx: 116, y0: 168, top: 144 }, page: { w: 720, h: 220, x0: 56, dx: 148, y0: 188, top: 160 } };
const pct = (v: number, of: number) => `${((v / of) * 100).toFixed(2)}%`;

/** Outcome items over the weeks: the items on the list dashed, the items done solid over a light area, a dot each
 *  Monday that says its week's numbers when pointed at or focused, the last week's two numbers at the end. */
export function Progress({ weeks, size = "row", className }: { weeks: readonly Week[]; size?: "row" | "page"; className?: string }) {
  const S = SIZES[size];
  const wk = drawn(weeks), top = topOf(wk), mid = Math.round(top / 2);
  const dx = wk.length > 1 ? (S.dx * 4) / (wk.length - 1) : 0;
  const x = (i: number) => S.x0 + i * dx, y = (v: number) => S.y0 - (v / top) * S.top;
  const last = wk[wk.length - 1], end = x(wk.length - 1);
  const close = Math.abs(y(last.done) - y(last.scope)) < 16;     // the two end labels apart where the lines meet
  const at = (left: number, topAt: number) => ({ "--x": pct(left, S.w), "--y": pct(topAt, S.h) }) as React.CSSProperties;
  const tick = (left: number, topAt: number, look: string, words: React.ReactNode) => (
    <span aria-hidden="true" style={at(left, topAt)} className={cn("pointer-events-none absolute left-[var(--x)] top-[var(--y)] whitespace-nowrap text-label tabular-nums text-muted", look)}>{words}</span>
  );
  const rule = { x1: "40", x2: S.w - 36, strokeWidth: "1", className: "stroke-border" };     // the chart's 0 and its middle
  const axis = "-translate-x-full -translate-y-1/2 pr-inline", ends = "pj-end -translate-y-1/2 max-wide:-translate-x-full max-wide:-translate-y-[140%]";
  return (
    <div className={cn("pj-chart relative min-w-0", className)} data-chart={size}>
      <svg viewBox={`0 0 ${S.w} ${S.h}`} role="img" aria-label={`Outcome items done by week: ${wk.map(weekSays).join("; ")}`} className="block h-auto w-full">
        <line {...rule} y1={S.y0} y2={S.y0} />
        <line {...rule} y1={y(mid)} y2={y(mid)} strokeDasharray="2 4" />
        <polyline points={line(wk, x, y, "scope")} fill="none" strokeWidth="2" strokeDasharray="5 4" className="stroke-muted" />
        <path d={`M${x(0)},${S.y0} ${wk.map((w, i) => `L${x(i)},${y(w.done)}`).join(" ")} L${end},${S.y0} Z`} className="fill-accent/12" />
        <polyline points={line(wk, x, y, "done")} fill="none" strokeWidth="2" strokeLinejoin="round" className="stroke-accent" />
        {wk.map((w, i) => <circle key={i} cx={x(i)} cy={y(w.done)} r="4.5" strokeWidth="2" className="fill-accent stroke-card" />)}
      </svg>
      {tick(40, S.y0, axis, 0)}
      {tick(40, y(mid), axis, mid)}
      {tick(end + 10, y(last.scope), ends, `${last.scope} listed`)}
      {tick(end + 10, y(last.done) + (close ? 16 : 0), cn(ends, "font-semibold text-accent"), `${last.done} done`)}
      {wk.map((w, i) => (
        <React.Fragment key={i}>
          {tick(x(i), S.h - 10, "-translate-x-1/2 -translate-y-1/2", weekDay(w))}
          <span tabIndex={0} aria-label={weekSays(w)} style={at(x(i), y(w.done))}
            className="group absolute left-[var(--x)] top-[var(--y)] size-[calc(var(--spacing-control)*0.75)] -translate-x-1/2 -translate-y-1/2 rounded-full keyed:outline-2 keyed:outline-focus-ring">
            <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 mb-inline hidden -translate-x-1/2 whitespace-nowrap rounded-control bg-text px-gap py-inline text-small text-page group-hover:block group-focus-visible:block">{weekSays(w)}</span>
          </span>
        </React.Fragment>
      ))}
    </div>
  );
}

/** The chart's key: done solid, on the list dashed. */
export function ProgressKey() {
  const key = (words: string, line: React.SVGProps<SVGLineElement>) => (
    <span className="inline-flex items-center gap-gap"><svg viewBox="0 0 22 8" aria-hidden="true" className="h-gap w-[calc(var(--spacing-card)*1.4)]"><line x1="1" y1="4" x2="21" y2="4" strokeWidth="2" {...line} /></svg>{words}</span>
  );
  return (
    <div className="flex flex-wrap gap-x-card-wide gap-y-inline text-small text-muted">
      {key("Done", { className: "stroke-accent" })}{key("On the list", { strokeDasharray: "5 4", className: "stroke-muted" })}
    </div>
  );
}

/** "Weeks 46 to 50": the weeks a chart draws, by the week numbers the read gives them. */
export const weeksSaid = (weeks: readonly Week[]) => {
  const n = weeks.map((w) => w.week.replace(/^W/, "")).filter(Boolean);
  return n.length > 1 ? `weeks ${n[0]} to ${n[n.length - 1]}` : n.length ? `week ${n[0]}` : "this week";
};
