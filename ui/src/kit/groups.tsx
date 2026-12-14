// One list per screen, its rows in groups that fold (the Work pages' and Projects' design, STK-5188): a group's heading
// says its name and how many rows it holds, folded or not, so a page read folded still says where everything is. What a
// person folds stays folded in their browser (`mand-groups`, as the menu keeps `mand-admin-closed`); a filter in the
// address (`only`, Starting's and Pull requests' `?waits=`) opens its group and folds the others for this visit only. A
// folded group's rows are still on the page, hidden until found: the browser's find in page opens the group that holds
// a match, Go to's setting (lib/reveal.ts) opens it as it opens a Fold, and a link to a row (`#<id>`) opens its group and
// its row and scrolls to it. A row is one line; its chevron opens the reason, the rule and the links under it (OpenRow),
// in a panel of the page's colour, the row's lead in bold: what opened reads apart from the line and the next row (the
// owner's look of 2026-12-07: an open row on the list's own colour read as one flat block).
// The line of numbers above the list (Summary) names the groups' filters, each number a button where it is one. A group
// that holds nothing is not drawn, as the line above already says its 0, unless the address's filter names it, where it
// says so (the owner's look of 2026-12-07: three empty groups, open, read as clutter).
import * as React from "react";
import { cn } from "@/lib/cn";
import { holdWhileSeeking, useSeeking } from "@/lib/reveal";
import { byWeek } from "@/lib/weeks";
import { Chevron } from "./controls";
import { Cut, type Hooks } from "./parts";

const STORE = "mand-groups";
type Folded = Record<string, boolean>;
function stored(): Folded {
  try { return JSON.parse(localStorage.getItem(STORE) || "{}") as Folded; } catch { return {}; }
}
function store(f: Folded) {
  try { localStorage.setItem(STORE, JSON.stringify(f)); } catch { /* storage blocked: only forgets it */ }
}

export type GroupTone = "warn" | "bad" | "ok";
export type Group = {
  /** the group's key, in the address's filter where it is one (`person`) and in the browser's memory */
  key: string;
  name: React.ReactNode;
  /** how many rows it holds, said folded or not */
  count: number;
  /** what the group says beside its count: "oldest 3 days" */
  says?: React.ReactNode;
  tone?: GroupTone;
  /** folded until a person opens it: a group that is mostly noise ("No outcome list") */
  folded?: boolean;
  hooks?: Hooks;
  children: React.ReactNode;
};

const TONE: Record<GroupTone, string> = { warn: "text-warning", bad: "text-danger", ok: "text-accent" };

/** A body hidden until found (find in page opens it), or shown; the attribute set on the element itself, since React
 *  draws `hidden` as a yes or no. */
function useUntilFound(folded: boolean, open: () => void) {
  const body = React.useRef<HTMLDivElement>(null);
  const opener = React.useRef(open);
  React.useLayoutEffect(() => { opener.current = open; });
  React.useLayoutEffect(() => {
    const el = body.current;
    if (!el) return;
    if (folded) el.setAttribute("hidden", "until-found"); else el.removeAttribute("hidden");
  }, [folded]);
  React.useEffect(() => {
    const el = body.current;
    if (!el) return;
    const found = () => opener.current();
    el.addEventListener("beforematch", found);
    return () => el.removeEventListener("beforematch", found);
  }, []);
  const seeking = useSeeking() && folded;          // Go to's setting: a folded group opens if it holds it
  React.useEffect(() => (seeking && body.current ? holdWhileSeeking(body.current, () => opener.current()) : undefined));
  return body;
}

// A group's heading: its name in sentence case, its count in a pill, what it says on the right, and the chevron that
// folds it; a band with a line above it (none over the first), so each group reads as a section of the list.
function GroupPart({ scope, group, folded, onFold }: { scope: string; group: Group; folded: boolean; onFold: (f: boolean) => void }) {
  const uid = React.useId().replace(/[^A-Za-z0-9_-]+/g, "-");
  const body = useUntilFound(folded, () => onFold(false));
  return (
    <section className="grp grid min-w-0" data-group={group.key} data-scope={scope} aria-labelledby={`grp-h-${uid}`} {...group.hooks}>
      <h2 className="m-0 [font:inherit]">
        <button type="button" id={`grp-h-${uid}`} className="grp-h box-border flex min-h-control w-full cursor-pointer items-center gap-gap border-0 border-y border-solid border-border bg-page px-card py-gap text-left font-text text-body in-[section:first-of-type]:border-t-0 text-text hovered:bg-border/40"
          aria-expanded={!folded} aria-controls={`grp-b-${uid}`} onClick={() => onFold(!folded)}>
          <span className="-ml-inline inline-grid w-control shrink-0 place-items-center">
            <Chevron className={cn("text-muted transition-transform", folded && "-rotate-90")} />
          </span>
          <span className={cn("font-semibold", group.tone && TONE[group.tone])}>{group.name}</span>
          <span className="grp-n inline-grid place-items-center rounded-full border border-solid border-border bg-card px-gap py-nudge text-small leading-none text-muted tabular-nums" data-group-count={group.count}>{group.count}</span>
          {group.says ? <Cut className="grp-s ml-auto text-small text-muted">{group.says}</Cut> : null}
        </button>
      </h2>
      <div ref={body} id={`grp-b-${uid}`} className="grp-b grid min-w-0" data-group-body={group.key}>{group.children}</div>
    </section>
  );
}

/** The groups of one list, in a card. `scope` names the list in the browser's memory (the screen: "starting");
 *  `only`, a group the address names: open, the others folded, for this visit. */
export function Groups({ scope, groups, only, label, head, className, ...rest }: Hooks & {
  scope: string; groups: readonly Group[]; only?: string | null; label: string;
  /** the list's column heads, over the groups on a wide screen only, laid out as the rows lay out their parts */
  head?: React.ReactNode;
  className?: string;
}) {
  const [kept, setKept] = React.useState<Folded>(stored);
  const [now, setNow] = React.useState<{ only: string | null | undefined; folded: Folded }>({ only, folded: {} });
  if (now.only !== only) setNow({ only, folded: {} });            // another filter: the address decides again
  const id = (k: string) => `${scope}:${k}`;
  const isFolded = (g: Group) => now.folded[g.key] ?? (only ? g.key !== only : kept[id(g.key)] ?? !!g.folded);
  const fold = (g: Group, f: boolean) => {
    setNow((n) => ({ ...n, folded: { ...n.folded, [g.key]: f } }));
    if (only) return;                                             // a filter's view is this visit's, not remembered
    const next = { ...kept, [id(g.key)]: f };
    setKept(next);
    store(next);
  };
  // a link to a row (`#STK-12`): its group opens, and the row (OpenRow) opens itself and scrolls into view
  const list = React.useRef<HTMLDivElement>(null);
  const hash = typeof location === "undefined" ? "" : decodeURIComponent(location.hash.slice(1));
  React.useEffect(() => {
    if (!hash || !list.current) return;
    const row = list.current.querySelector<HTMLElement>(`[data-row="${CSS.escape(hash)}"]`);
    const key = row?.closest<HTMLElement>("[data-group]")?.dataset.group;
    const g = groups.find((x) => x.key === key);
    if (g && isFolded(g)) setNow((n) => ({ ...n, folded: { ...n.folded, [g.key]: false } }));
  }, [hash, groups.length]);                                     // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div ref={list} className={cn("groups grid min-w-0 overflow-hidden rounded-card border border-solid border-border bg-card", className)}
      role="group" aria-label={label} {...rest}>
      {head ? (
        <div className="grp-cols hidden min-w-0 items-center gap-x-gap border-0 border-b border-solid border-border px-card py-gap text-label font-semibold uppercase text-muted wide:flex" aria-hidden="true">{head}</div>
      ) : null}
      {groups.filter((g) => g.count > 0 || g.key === only).map((g) => <GroupPart key={g.key} scope={scope} group={g} folded={isFolded(g)} onFold={(f) => fold(g, f)} />)}
    </div>
  );
}

/** One row of a group: its line (its lead, then what it says on the right), its sentence under the lead when it has
 *  one (`sub`: muted, two lines at most, never in a column of its own, so the title keeps the width), and the chevron
 *  that opens what it holds under it. A link to it (`#<id>`) opens it. On a phone what it says on the right goes under
 *  the lead and its sentence. */
export function OpenRow({ id, label, lead, sub, meta, children, defaultOpen, className, ...rest }: Hooks & {
  /** the row's own name in the address (`STK-12`, a pull request's `repo#12`) */
  id: string;
  /** what the chevron opens, for a screen reader: "STK-12's detail" */
  label: string;
  lead: React.ReactNode;
  /** the row's sentence, under its lead: why it waits, what was said of it */
  sub?: React.ReactNode;
  meta?: React.ReactNode;
  /** what opens under the line; none, and the row has no chevron */
  children?: React.ReactNode;
  /** open at first: a row that waits for this person's word */
  defaultOpen?: boolean;
  className?: string;
}) {
  const linked = () => typeof location !== "undefined" && decodeURIComponent(location.hash.slice(1)) === id;
  const [open, setOpen] = React.useState(() => !!defaultOpen || linked());
  const uid = React.useId().replace(/[^A-Za-z0-9_-]+/g, "-");
  const me = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (linked()) me.current?.scrollIntoView({ block: "center" });
  }, []);                                                       // eslint-disable-line react-hooks/exhaustive-deps
  const has = children !== undefined && children !== null && children !== false;
  return (
    <div ref={me} className={cn("orow relative grid min-w-0 border-0 border-b border-solid border-border last:border-b-0",
      open && "before:absolute before:inset-y-0 before:left-0 before:w-nudge before:bg-accent", className)}
      data-row={id} data-open={open || undefined} {...rest}>
      <div className="orow-line flex min-h-control min-w-0 flex-wrap items-start gap-x-gap gap-y-px px-card py-gap wide:flex-nowrap">
        {has ? (
          <button type="button" className="orow-chev -ml-inline inline-grid size-control shrink-0 cursor-pointer place-items-center rounded-control border-0 bg-transparent text-muted hovered:bg-page hovered:text-text"
            aria-expanded={open} aria-controls={`orow-${uid}`} aria-label={label} onClick={() => setOpen(!open)}>
            <Chevron className={cn("transition-transform", !open && "-rotate-90")} />
          </button>
        ) : null}
        <div className="orow-lead grid min-w-0 grow basis-0 gap-y-nudge">
          <div className={cn("flex min-h-control min-w-0 items-center gap-gap", open && "font-semibold")}>{lead}</div>
          {sub ? <Cut lines={2} className="orow-sub -mt-inline text-small text-muted">{sub}</Cut> : null}
        </div>
        {meta ? (
          <div className={cn("orow-meta flex min-h-control min-w-0 flex-wrap items-center gap-x-card gap-y-px text-small text-muted max-wide:basis-full wide:shrink-0",
            has && "max-wide:ps-[calc(var(--spacing-control)-var(--spacing-inline)+var(--spacing-gap))]")}>{meta}</div>
        ) : null}
      </div>
      {has && open ? (
        <div id={`orow-${uid}`} className="orow-b mb-card me-card ms-[calc(var(--spacing-card)+var(--spacing-control)-var(--spacing-inline))] grid min-w-0 gap-stack rounded-card border border-solid border-border bg-page p-card">{children}</div>
      ) : null}
    </div>
  );
}

export type Figure = {
  n: React.ReactNode;
  words: string;
  /** the group this number opens (the address's filter); none, and it is said, not pressed */
  filter?: string;
  tone?: GroupTone;
  hooks?: Hooks;
};

/** The line of numbers above a list: what the page holds in numbers, each one a group's filter where it is one, so a
 *  press opens that group and folds the others (pressed again, all of them come back). */
export function Summary({ figures, value, onFilter, className, ...rest }: Hooks & {
  figures: readonly Figure[]; value?: string | null; onFilter?: (f: string | null) => void; className?: string;
}) {
  return (
    <p className={cn("summary m-0 flex flex-wrap items-center gap-x-card gap-y-inline", className)} data-summary="" {...rest}>
      {figures.map((f, i) => {
        const body = <><span className={cn("text-subheading font-semibold tabular-nums text-text", f.tone && TONE[f.tone])}>{f.n}</span> <span className="text-muted">{f.words}</span></>;
        return f.filter && onFilter ? (
          <button key={i} type="button" className={cn("fig inline-flex min-h-control cursor-pointer items-center gap-inline rounded-control border-0 bg-transparent px-inline font-text text-body hovered:bg-card",
            value === f.filter && "bg-card ring-1 ring-border")} aria-pressed={value === f.filter} data-filter={f.filter}
            onClick={() => onFilter(value === f.filter ? null : f.filter!)} {...f.hooks}>{body}</button>
        ) : <span key={i} className="fig inline-flex min-h-control items-center gap-inline px-inline" {...f.hooks}>{body}</span>;
      })}
    </p>
  );
}

/** A list's rows by the week each is `at`, the newest week first, each week a group that says `says` of its rows. */
export const weekGroups = <T,>(list: readonly T[], at: (row: T) => string, says: (rows: T[]) => string, row: (r: T) => React.ReactNode): Group[] =>
  byWeek(list, at).map(({ week, rows }) => ({ key: week.key, name: week.name, count: rows.length, says: says(rows),
    hooks: { "data-week-group": week.key }, children: rows.map(row) }));
