// Numbers and bars. A number tile (today's `.metric`, drawn by hand on Pull requests, Overview and Reports), and the
// three charts the screens drew by hand, each bar's length a CSS variable (inventory section 6): bars per week (Reports'
// merged changes with the baseline's line, Ships' deploys, Flows' items per week, Projects' outcome items done of the
// list), a list of bars (time in each state, what the rules said, cost per agent, days in each stage, days kept), a
// meter (a budget's month against its cap, with its marks), and one bar split in parts (Overview's open work in each
// state). A bar is as long as its share of the longest, which the
// screen gives from 0 to 1; a share is the one inline style the kit allows (a CSS variable).
import * as React from "react";
import { cn } from "@/lib/cn";
import { Hint, Label, type Hooks, type Tone } from "./parts";

type Vars = React.CSSProperties & Record<`--${string}`, number>;

/** A share from 0 to 1, whatever the screen's sum gave (a 0 of 0 is 0, never NaN). */
const share = (n: number) => (Number.isFinite(n) ? Math.max(0, Math.min(1, n)) : 0);

// --- a number tile -------------------------------------------------------------------------------------------------
/** One number: its label, the number (or why it is not measured, smaller and muted), the line under it, and what
 *  follows (its rule). Today's hooks stay: `.metric`, `.lbl`, `.mv` (`.none` when not measured) and `.mvs`. */
/** A number tile's box, which its skeleton (kit/shapes.tsx) shares. */
export const TILE = "grid min-w-0 content-start gap-inline rounded-card border border-solid border-border bg-card px-card py-stack";

export function Metric({ label, value, sub, none, children, className, ...rest }: Hooks & {
  label: React.ReactNode; value: React.ReactNode; sub?: React.ReactNode; none?: boolean; children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("metric", TILE, className)} {...rest}>
      <Label as="span">{label}</Label>
      <span className={cn("mv font-heading font-medium", none ? "none text-subheading text-muted" : "text-number")}>{value}</span>
      {sub ? <span className="mvs text-small text-muted">{sub}</span> : null}
      {children}
    </div>
  );
}

/** Number tiles side by side, as many to a row as fit, one to a row on a phone. */
/** A rule's evidence on one line (`.ev-row`): each fact's words and its value in bold, `data-ev` its words (a stage's
 *  projects and median stay, the trains in each state, a phase's last 14 days). */
export function EvidenceRow({ facts }: { facts: readonly (readonly [string, React.ReactNode])[] }) {
  return (
    <div className="ev-row flex flex-wrap gap-x-card-wide gap-y-gap text-small text-muted">
      {facts.map(([key, v]) => <span key={key} data-ev={key}>{`${key} `}<b className="font-semibold text-text">{v}</b></span>)}
    </div>
  );
}

export function Metrics({ children, className, ...rest }: React.HTMLAttributes<HTMLDivElement> & Hooks) {
  return <div className={cn("metrics grid grid-cols-[repeat(auto-fit,minmax(min(100%,var(--container-tile)),1fr))] gap-stack", className)} {...rest}>{children}</div>;
}

// --- bars per week -------------------------------------------------------------------------------------------------
type WeekBar = {
  key: string;
  /** under the bar (`.hint`): the week's name */
  label: React.ReactNode;
  /** over the bar (`.strong`): the number as the screen says it */
  value: React.ReactNode;
  share: number;
  /** of the bar, the share done (Projects' outcome items done of the list): drawn full, the rest lighter */
  done?: number;
  /** what a screen reader says for the week, where the words above do not say it whole */
  aria?: string;
  title?: string;
  hooks?: Hooks;
};

/** A bar per week, side by side, each with its number over it and its week under it; with `baseline`, a dashed line
 *  across them at the baseline's share, named under the chart, where no bar hides its words. */
export function WeekBars({ bars, label, baseline, className, ...rest }: Hooks & {
  bars: readonly WeekBar[]; label: string; className?: string;
  baseline?: { share: number; label: React.ReactNode; hooks?: Hooks } | null;
}) {
  const style: Vars = { "--w": Math.max(1, bars.length) };
  if (baseline) style["--b"] = share(baseline.share);
  return (
    <div className={cn("bars-w grid min-w-0 gap-gap", className)}>
      <ul aria-label={label} style={style} className={cn("relative m-0 grid list-none gap-x-gap p-0 grid-cols-[repeat(var(--w),minmax(0,1fr))]",
        "[--row:calc(var(--text-small)*var(--text-small--line-height))]")} {...rest}>
        {bars.map((b) => (
          <li key={b.key} aria-label={b.aria} title={b.title} {...b.hooks}
            className="grid min-w-0 grid-rows-[var(--row)_var(--spacing-chart)_auto] justify-items-center gap-y-inline text-center">
            <span className="strong truncate text-small font-semibold">{b.value}</span>
            <span className="flex w-full items-end justify-center">
              <span style={{ "--n": share(b.share), "--d": share(b.done ?? 1) } as Vars}
                className={cn("bar flex w-2/3 max-w-control flex-col justify-end overflow-hidden rounded-t-control min-h-px h-[calc(100%*var(--n))]",
                  b.done === undefined ? "bg-accent" : "bg-accent/25")}>
                {b.done !== undefined ? <i className="block w-full bg-accent h-[calc(100%*var(--d))]" /> : null}
              </span>
            </span>
            <Hint as="span" className="min-w-0 [overflow-wrap:anywhere]">{b.label}</Hint>
          </li>
        ))}
        {baseline ? (
          <li aria-hidden="true" className="baseline pointer-events-none absolute inset-x-0 border-0 border-t-2 border-dashed border-warning top-[calc(var(--row)_+_var(--spacing-inline)_+_var(--spacing-chart)_*_(1_-_var(--b)))]" />
        ) : null}
      </ul>
      {baseline ? (
        <p className="m-0 flex items-center gap-gap text-small text-warning" {...baseline.hooks}>
          <span aria-hidden="true" className="w-card border-0 border-t-2 border-dashed border-warning" />{baseline.label}
        </p>
      ) : null}
    </div>
  );
}

// --- a list of bars ------------------------------------------------------------------------------------------------
type ListBar = {
  key: string;
  label: React.ReactNode;
  /** after the bar, the number as the screen says it */
  value: React.ReactNode;
  /** its share of the longest; null where nothing was measured: the row and its value stay, with no bar */
  share: number | null;
  /** a bar drawn quieter than the rest (a baseline week beside this week's) */
  quiet?: boolean;
  title?: string;
  hooks?: Hooks;
  className?: string;
};

/** A bar per row: its label, the bar as long as its share of the longest, and its number, each in a column the rows
 *  share, so every bar starts at one place. Where the list itself is narrower than a dialog (a phone, a card a third
 *  of the page) the bar takes its own line under the label and the number: it lays out by its own width, not the
 *  page's (`@container`, `@bars:` in theme.css), as today's narrow `.ip-bars` stacked. */
export function BarList({ bars, label, className, ...rest }: Hooks & { bars: readonly ListBar[]; label: string; className?: string }) {
  return (
    <div className="bar-box @container min-w-0">
      <ul aria-label={label} className={cn("bar-list m-0 grid list-none gap-gap p-0 grid-cols-[minmax(0,1fr)_auto] @bars:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto]", className)} {...rest}>
        {bars.map((b) => (
          <li key={b.key} title={b.title} {...b.hooks}
            className={cn("col-span-full grid min-w-0 grid-cols-subgrid items-center gap-y-inline", b.className)}>
            <span className="bar-l min-w-0 text-small [overflow-wrap:anywhere]">{b.label}</span>
            <span className="col-span-full row-start-2 @bars:col-span-1 @bars:row-start-auto">
              {b.share === null ? null : <span style={{ "--n": share(b.share) } as Vars}
                className={cn("bar block h-gap min-w-px rounded-button w-[calc(100%*var(--n))]", b.quiet ? "bg-muted/40" : "bg-accent")} />}
            </span>
            <span className="strong col-start-2 row-start-1 whitespace-nowrap text-small font-semibold @bars:col-start-3">{b.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// --- a meter -------------------------------------------------------------------------------------------------------
type Mark = { at: number; name: string; tone?: "text" | "warn" | "muted"; hooks?: Hooks };
const MARK: Record<NonNullable<Mark["tone"]>, string> = { text: "bg-text", warn: "bg-warning", muted: "bg-muted" };
const FILL: Record<Tone, string> = { neutral: "bg-accent", ok: "bg-accent", warn: "bg-warning", bad: "bg-danger" };

/** How full something is (a budget's month against its cap): a filled bar at `share`, toned when it warns or passed,
 *  and its marks (warn, cap, pace) as thin lines across it, each named by its title. With `now` and `max` it is a
 *  meter to a screen reader (`role=meter`), else one image with its label. */
export function Meter({ value, tone = "neutral", marks = [], label, now, max, className, ...rest }: Hooks & {
  value: number; tone?: Tone; marks?: readonly Mark[]; label: string; now?: number; max?: number; className?: string;
}) {
  const meter = now !== undefined && max !== undefined;
  return (
    <span role={meter ? "meter" : "img"} aria-label={label} aria-valuemin={meter ? 0 : undefined}
      aria-valuemax={meter ? max : undefined} aria-valuenow={meter ? now : undefined}
      className={cn("meter relative block h-gap w-full overflow-visible rounded-button bg-border", className)} {...rest}>
      <span style={{ "--v": share(value) } as Vars} className={cn("fill block h-full rounded-button w-[calc(100%*var(--v))]", tone !== "neutral" && tone, FILL[tone])} />
      {marks.map((m) => (
        <span key={m.name} title={m.name} style={{ "--at": share(m.at) } as Vars} {...m.hooks}
          className={cn("tick absolute -top-inline -bottom-inline w-px left-[calc(100%*var(--at))]", MARK[m.tone || "text"])} />
      ))}
    </span>
  );
}

// --- one bar split in parts ------------------------------------------------------------------------------------------
type SplitPart = {
  key: string;
  label: React.ReactNode;
  /** how many it holds: its part of the bar is as wide as its share of the whole; a part of 0 is left out */
  n: number;
  /** of those, how many warn (late): drawn in the warning tone at the part's end, and said after its count */
  warn?: number;
  /** the words after its count for the ones that warn ("late") */
  warns?: string;
  hooks?: Hooks;
};
// Each part a shade of the accent, in order, so the key under the bar names it.
const SHADE = ["bg-accent", "bg-accent/60", "bg-accent/35", "bg-accent/20", "bg-accent/10"];

/** One bar split in parts (the open work in each state, the canvas's "Where work sits"), each as wide as its share of
 *  the whole, a part of 0 left out; the ones that warn in a part at its end, in the warning tone. Under the bar, its key:
 *  each part's shade, its label and its count, in a row that wraps. The key is the list a screen reader reads; the bar
 *  is its picture. With nothing in any part, `empty` says so. */
export function SplitBar({ parts, label, empty, className, ...rest }: Hooks & {
  parts: readonly SplitPart[]; label: string; empty: React.ReactNode; className?: string;
}) {
  const shown = parts.filter((p) => p.n > 0);
  const all = shown.reduce((t, p) => t + p.n, 0);
  if (!all) return <Hint className={cn("split", className)} {...rest}>{empty}</Hint>;
  return (
    <div className={cn("split grid min-w-0 gap-gap", className)} {...rest}>
      <span aria-hidden="true" className="split-bar flex h-stack min-w-0 gap-nudge overflow-hidden rounded-button">
        {shown.map((p, i) => {
          const warn = Math.min(p.n, p.warn || 0);
          const style: Vars = { "--n": share(p.n / all), "--ok": share((p.n - warn) / p.n), "--w": share(warn / p.n) };
          return (
            <span key={p.key} style={style} className="flex min-w-gap basis-0 grow-[var(--n)]">
              {warn < p.n ? <span className={cn("h-full basis-0 grow-[var(--ok)]", SHADE[i % SHADE.length])} /> : null}
              {warn ? <span className="h-full basis-0 grow-[var(--w)] bg-warning" /> : null}
            </span>
          );
        })}
      </span>
      <ul aria-label={label} className="split-key m-0 flex min-w-0 list-none flex-wrap gap-x-card gap-y-inline p-0">
        {shown.map((p, i) => (
          <li key={p.key} className="inline-flex min-w-0 items-center gap-inline text-small" {...p.hooks}>
            <span aria-hidden="true" className={cn("size-gap shrink-0 rounded-full", SHADE[i % SHADE.length])} />
            <span className="min-w-0">{p.label} <span className="font-semibold">{p.n}</span>
              {p.warn ? <span className="text-warning">{` · ${p.warn} ${p.warns || ""}`.trimEnd()}</span> : null}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
