// A page as its header and its sections (STK-5450 build 4, design/kit/ boards 1, 2 and 5): each section its own address
// and its own read, so the header and the fast sections draw at once and a slow one fills in by itself. A read on its way
// draws nothing new under LATE.skeleton (its place kept at its skeleton's height, so a fast read never flashes one),
// then the section's own shaped skeleton (kit/shapes.tsx), and past LATE.slow "Still working" beside its heading. A new
// query keeps the last data drawn, marked "Updating", never the skeleton again; a read that failed says so in the
// section alone, with Read again. The answer's version is checked where it is read (lib/reads.ts `newer`).
//
// Its skeleton carries `data-skeleton`, so Go to (lib/reveal.ts) waits for a section's read before it seeks a setting.
//
// A slow part built behind the page (cli/page.py `Kept.behind`, STK-5472) answers with no "as of" while nothing is kept:
// it draws its skeleton as a read on its way does, and once kept, the last answer under "Updating" while the stack reads
// it again (`reading`), until the push names it. `Part` is a section with no heading of its own: a part of a page under
// another's heading or a section link (Overview's status card, its numbers, a tab's section). With no heading to hold
// the mark, a part read again draws its `Edge` over its top edge, so nothing on the page moves while it reads.
//
// `SectionLinks` are the sections' links, each an address (a new tab, Back and Forward, a link sent on): in the menu's
// look for an area's sections, in a tab's for an item's. Tab reaches the row, the arrow keys move along it, Enter opens
// one; on a phone the row scrolls sideways with the current link in view. `ReadFold` is a fold whose content is read
// only when it opens; its count comes with the page, so its skeleton draws that many rows, up to 5.
import * as React from "react";
import { useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { cn } from "@/lib/cn";
import { useRead, type Ahead } from "@/lib/reads";
import { drawn } from "@/lib/speed";
import { Fold } from "./advanced";
import { arrowTo, MENU_LINE } from "./controls";
import { useInApp } from "./link";
import type { Kept } from "./page";
import { AsOf, Bone, Cut, Empty, ErrorState, WIDE, type Hooks } from "./parts";

const LATE = { skeleton: 300, slow: 4000 };

/** How late a read on its way is: 0 under LATE.skeleton, 1 past it, 2 past LATE.slow. */
export function useLate(busy: boolean): 0 | 1 | 2 {
  const [late, setLate] = React.useState<0 | 1 | 2>(0);
  React.useEffect(() => {
    if (!busy) return;
    const t = [setTimeout(() => setLate(1), LATE.skeleton), setTimeout(() => setLate(2), LATE.slow)];
    return () => { t.forEach(clearTimeout); setLate(0); };
  }, [busy]);
  return busy ? late : 0;
}

/** A loading mark beside a heading: "Updating" over the last data, "Still working" past LATE.slow. */
export function Mark({ children }: { children: React.ReactNode }) {
  return (
    <span role="status" data-mark="" className="inline-flex items-center gap-inline text-small text-muted">
      <span aria-hidden="true" className="size-icon shrink-0 rounded-full border-2 border-solid border-border border-t-accent animate-spin" />
      {children}
    </span>
  );
}

/** A part's mark, over its top edge and out of the flow, so nothing moves: a line running along the edge while the last
 *  data is read again ("Updating" for a screen reader), and past LATE.slow "Still working" just above it. Its part is
 *  `relative`. */
function Edge({ slow }: { slow?: boolean }) {
  return (
    <span role="status" data-mark="" data-edge="" className="pointer-events-none absolute inset-x-0 top-0 z-[1]">
      <span aria-hidden="true" className="absolute inset-x-card -top-px block h-nudge overflow-hidden rounded-full bg-accent/20">
        <span className="block h-full w-1/3 rounded-full bg-accent animate-edge motion-reduce:w-full" />
      </span>
      {slow ? <span className="absolute right-0 bottom-nudge whitespace-nowrap text-small leading-none text-muted">Still working</span>
        : <span className="sr-only">Updating</span>}
    </span>
  );
}

type Body<T> = {
  read: UseQueryResult<T, Error>;
  /** its skeleton, the shape of what lands in its place */
  shape: React.ReactNode;
  children: (data: T) => React.ReactNode;
  isEmpty?: (data: T) => boolean; empty?: React.ReactNode;
  /** the states page's: the read drawn as this late */
  late?: 0 | 1 | 2;
};

/** Whether a read is on its way, a part built behind with nothing kept yet included, and whether the last answer drawn
 *  is read again (a new query's, or one the stack reads again behind the page). */
function busyOf(read: UseQueryResult<Kept, Error>): [boolean, boolean] {
  const none = read.isSuccess && read.data?.as_of === null;
  return [read.isPending || none, read.isPlaceholderData || (!none && !!read.data?.reading)];
}

/** A read's states in its place, the mark its heading shows (null for none), whether it reads, and the mark a part with
 *  no heading shows over its edge instead. */
function useBody<T extends Kept>({ read, shape, children, isEmpty, empty, late: fixed }: Body<T>): [React.ReactNode, React.ReactNode, boolean, React.ReactNode] {
  const client = useQueryClient();
  const [pending, again] = busyOf(read);
  const timed = useLate(pending || again), late = fixed ?? timed;
  const shown = read.isSuccess && !pending && !read.isPlaceholderData;
  React.useEffect(() => { if (shown) drawn(client); }, [shown, client]);   // the screen's time to content (lib/speed.ts)
  const mark = late === 2 ? <Mark>Still working</Mark> : late && again ? <Mark>Updating</Mark> : null;
  const edge = late === 2 ? <Edge slow /> : late && again ? <Edge /> : null;
  const body = read.isError ? <ErrorState error={read.error.message} onRetry={() => void read.refetch()} retry="Read again" />
    : pending || !read.isSuccess ? <div aria-hidden="true" data-skeleton="" className={cn("grid min-w-0 gap-stack", !late && "invisible")}>{shape}</div>
    : isEmpty?.(read.data) ? <Empty>{empty}</Empty> : children(read.data);
  return [body, mark, pending || again, edge];
}

/** A section of a page with its own read: its heading, its "As of" or its mark on the heading's right, then its read's
 *  states. Hooks: `[data-section=<name>]`, `aria-busy` while it reads. */
export function Section<T extends Kept>({ name, title, aside, hooks, ...body }: Body<T> & {
  name: string; title: React.ReactNode;
  /** beside the heading, before its mark: the section's own controls */
  aside?: React.ReactNode; hooks?: Hooks;
}) {
  const [drawnBody, mark, busy] = useBody(body);
  const { data } = body.read;
  const id = `sec-${React.useId().replace(/[^\w-]+/g, "")}`;
  return (
    <section className="grid min-w-0 gap-stack" aria-labelledby={id} aria-busy={busy || undefined}
      data-section={name} {...hooks}>
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-gap">
        <h2 id={id} className="m-0 text-subheading">{title}</h2>
        <span className="flex flex-wrap items-center gap-gap">{aside}{mark ?? (data?.as_of ? <AsOf iso={data.as_of} /> : null)}</span>
      </div>
      {drawnBody}
    </section>
  );
}

/** A part of a page with its own read and no heading of its own: its read's states in its place, its `Edge` over its top
 *  edge while it reads. Hooks: `[data-section=<name>]`, `aria-busy` while it reads. */
export function Part<T extends Kept>({ name, hooks, className, ...body }: Body<T> & { name: string; hooks?: Hooks; className?: string }) {
  const [drawnBody, , busy, edge] = useBody(body);
  return (
    <div className={cn("relative grid min-w-0 gap-stack", className)} aria-busy={busy || undefined} data-section={name} {...hooks}>
      {drawnBody}{edge}
    </div>
  );
}

/** A fold whose content is read only when it opens (`route`, `query`): closed, nothing is read; opened again, it draws
 *  what it read at once and reads again behind it. Its head says its `count`, and its skeleton draws that many lines. */
type FoldReads<T> = Omit<Body<T>, "read" | "shape"> & {
  route: string; query?: Record<string, string>;
  /** the states page's: its read in place of the stack's */
  reader?: (route: string, query?: Record<string, string>) => UseQueryResult<T, Error>;
};

export function ReadFold<T extends Kept>({ id, title, count, hooks, open, onOpenChange, ...reads }: FoldReads<T> & {
  id: string; title: string; count: number; hooks?: { [k: `data-${string}`]: string | undefined };
  open?: boolean; onOpenChange?: (open: boolean) => void;
}) {
  return <Fold id={id} title={title} count={count} hooks={hooks} open={open} onOpenChange={onOpenChange}>{() => <FoldRead n={count} {...reads} />}</Fold>;
}

function FoldRead<T extends Kept>({ route, query, reader = useRead, n, ...body }: FoldReads<T> & { n: number }) {
  const read = reader(route, query);
  const held = React.useRef(read.data !== undefined);
  React.useEffect(() => { if (held.current) void read.refetch(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const shape = Array.from({ length: Math.min(Math.max(n, 1), 5) }, (_, i) => <Bone key={i} w={WIDE[i % 3]} />);
  const [drawnBody, , , edge] = useBody({ ...body, read, shape });
  return <div aria-busy={busyOf(read)[0] || undefined} className="relative grid min-w-0 gap-stack">{drawnBody}{edge}</div>;
}

// --- the sections' links ----------------------------------------------------------------------------------------
const TAB = "tab -mb-px inline-flex items-center gap-inline whitespace-nowrap border-0 border-b-2 border-solid border-transparent px-control-x "
  + "py-control-y text-small font-medium text-muted no-underline hovered:border-border hovered:text-text keyed:-outline-offset-2 "
  + "aria-[current=page]:border-accent aria-[current=page]:text-text";

export type SectionLink = { to: string; label: string; count?: number; ahead?: readonly Ahead[]; hooks?: Hooks };

/** The sections' links, each an address: `look` "tabs" for an item's sections, "menu" for an area's. `current` is the
 *  `to` of the section shown. Hooks: `[data-sections]`, each link's `data-section-link` and `aria-current`. */
export function SectionLinks({ label, links, current, look = "tabs" }: {
  label: string; links: readonly SectionLink[]; current: string; look?: "tabs" | "menu";
}) {
  const at = Math.max(0, links.findIndex((l) => l.to === current));
  const refs = React.useRef<(HTMLAnchorElement | null)[]>([]);
  React.useEffect(() => { refs.current[at]?.scrollIntoView?.({ block: "nearest", inline: "nearest" }); }, [at]);
  const menu = look === "menu";
  return (
    <nav aria-label={label} data-sections={look} className="min-w-0">
      <ul className={cn("m-0 flex min-w-0 list-none p-0", menu ? "flex-col ml-[calc(var(--spacing-gap)+var(--spacing-icon)/2-var(--spacing-px))]"
        : "gap-inline overflow-x-auto overflow-y-hidden border-0 border-b border-solid border-border")}>
        {links.map((l, i) => (
          <li key={l.to} className={cn(menu && "border-0 border-l-2 border-solid py-px pl-gap", menu && (i === at ? "border-accent" : "border-border"))}>
            <SectionA link={l} current={i === at} menu={menu} refOf={(el) => { refs.current[i] = el; }}
              onKeyDown={(e) => arrowTo(e, i, links.length, (j) => refs.current[j]?.focus())} />
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** A page's sections, each an address: `base` with `tab=<key>` after its own query, and `first`'s the plain `base` (by default the first
 *  of `names`, their words in order; a key with no words is left out). Returns the section the address's `tab` names,
 *  `first` for one `names` lacks, and their links under `label` in a tab's look, each with what `of` gives it: its
 *  `count`, what it reads `ahead`, its hooks. Hooks: each link's `data-tab` (Overview, the Inbox, a project, an issue;
 *  STK-5472). */
export function sectionsAt<T extends string>(tab: string | null, label: string, base: string, names: Partial<Record<T, string>>,
  first = Object.keys(names)[0] as T, of?: (t: T) => Partial<SectionLink>,
): [T, React.ReactNode] {
  const keys = (Object.keys(names) as T[]).filter((t) => names[t]), to = (t: T) => (t === first ? base : `${base}${base.includes("?") ? "&" : "?"}tab=${t}`);
  const at = keys.find((t) => t === tab) ?? first;
  return [at, <SectionLinks label={label} current={to(at)} links={keys.map((t) => {
    const o = of?.(t);
    return { ...o, to: to(t), label: names[t]!, hooks: { "data-tab": t, ...o?.hooks } };
  })} />];
}

function SectionA({ link, current, menu, refOf, onKeyDown }: {
  link: SectionLink; current: boolean; menu: boolean; refOf: (el: HTMLAnchorElement | null) => void; onKeyDown: (e: React.KeyboardEvent) => void;
}) {
  const go = useInApp(link.to, link.ahead);
  return (
    <a ref={refOf} {...go} {...link.hooks} data-section-link={link.to} aria-current={current ? "page" : undefined} tabIndex={current ? 0 : -1}
      onKeyDown={onKeyDown} className={menu ? cn(MENU_LINE, current && "bg-card font-semibold ring-1 ring-border ring-inset") : TAB}>
      {menu ? <Cut className="grow">{link.label}</Cut> : <span>{link.label}</span>}
      {link.count !== undefined ? <span className="count font-normal text-muted tabular-nums">{link.count}</span> : null}
    </a>
  );
}
