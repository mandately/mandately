// A long list in pages of PAGE rows (STK-5450 build 4, design/kit/ board 6), as Multica's lists read 50 a page: the
// page is in the address (`usePage`, `?page=`), and a new page keeps the last one drawn, marked "Updating", until its
// own lands. Of a page, only the rows on screen are drawn; the rest keep their space, so the scroll bar stays true. The
// first row drawn gives the height of each.
//
// J and K move the keyboard's row (`data-at`, ringed in the accent), Enter opens it (`onOpen`); past a page's last row
// J opens the next page, before its first K the one before. With an item open beside the list (`open`, kit/panel.tsx),
// J and K open the next or previous row in its place. The keys go to the list last pressed or focused, else the last
// drawn, and never while a field, a question or a dialog has the keyboard.
import * as React from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { cn } from "@/lib/cn";
import { useSearchParam } from "@/lib/search";
import { Button, typing } from "./controls";
import type { Kept } from "./page";
import { Empty, ErrorState, type Hooks } from "./parts";
import { Mark, useLate } from "./section";
import { RowsSkeleton } from "./shapes";

const PAGE = 50;
const OVER = 6;
/** A page of a list as the stack reads it: its rows and how many there are in all. */
export type PageOf<R> = Kept & { rows: readonly R[]; total: number };

/** The page shown, from the address (`?page=`, the first page its plain address), and its change. */
export function usePage(): [number, (page: number) => void] {
  const [at, setAt] = useSearchParam("page");
  return [Math.max(1, Number(at) || 1), (p) => setAt(p > 1 ? String(p) : null)];
}

const keyed: symbol[] = [];             // the lists that take J and K, the one that has them last

/** J and K over `n` rows (a PagedList's, the Inbox's cards, STK-5472): the keyboard's row, J the next and K the one
 *  before, Enter or O opening it (`onOpen`), each row it moves to opened in place where `follow` (an item open beside the
 *  list), and past either end `edge` (another page). The keys go to the list last pressed or focused (`take`), else the
 *  last drawn, never while a field, a question or a dialog has the keyboard. */
export function useKeyRows(n: number, onOpen: (i: number) => void, follow = false, edge?: (by: 1 | -1) => void) {
  const [me] = React.useState(() => Symbol("rows"));
  const [at, setAt] = React.useState(-1);
  const keys = React.useRef<(e: KeyboardEvent) => void>(() => undefined);
  React.useEffect(() => {
    keys.current = (e) => {
      if (keyed.at(-1) !== me || e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || !n) return;
      const to = at + (e.key === "j" ? 1 : e.key === "k" ? -1 : 0);
      if (to !== at) {
        e.preventDefault();
        if (to < 0 || to >= n) return at < 0 ? setAt(0) : edge?.(to < 0 ? -1 : 1);
        setAt(to);
        if (follow) onOpen(to);
      } else if ((e.key === "Enter" || e.key === "o") && at >= 0 && e.target === document.body) { e.preventDefault(); onOpen(at); }
    };
  });
  React.useEffect(() => {
    keyed.push(me);
    const on = (e: KeyboardEvent) => keys.current(e);
    document.addEventListener("keydown", on);
    return () => { document.removeEventListener("keydown", on); keyed.splice(keyed.indexOf(me), 1); };
  }, [me]);
  const take = () => { keyed.splice(keyed.indexOf(me), 1); keyed.push(me); };
  return [Math.min(at, n - 1), setAt, take] as const;
}

export function PagedList<R>({ read, page, onPage, rowKey, row, label, head, empty, open, onOpen, hooks }: {
  read: UseQueryResult<PageOf<R>, Error>; page: number; onPage: (page: number) => void;
  rowKey: (r: R) => string;
  /** a row as the list draws it, `on` while the keyboard is on it */
  row: (r: R, on: boolean) => React.ReactNode;
  label: string;
  /** over the rows: the columns' names */
  head?: React.ReactNode;
  /** the list's own words for no rows */
  empty: React.ReactNode;
  /** the key of the item open beside the list, if one is */
  open?: string | null;
  onOpen?: (r: R) => void;
  hooks?: Hooks;
}) {
  const box = React.useRef<HTMLUListElement>(null);
  const [view, setView] = React.useState<[number, number]>([0, 0]);    // the row height, and the list's first row on screen
  const [next, setNext] = React.useState<"first" | "last" | null>(null);
  const rows = read.data?.rows ?? [];
  const total = read.data?.total ?? 0;
  const moving = read.isPlaceholderData;
  const late = useLate(moving);
  const pages = Math.max(1, Math.ceil(total / PAGE));

  const turn = (to: number, where: "first" | "last") => { if (to >= 1 && to <= pages && !moving) { setNext(where); onPage(to); } };
  const [at, setAt, take] = useKeyRows(rows.length, (i) => onOpen?.(rows[i]), open != null,
    (by) => turn(page + by, by < 0 ? "last" : "first"));

  // the page that landed takes the keyboard on its first row, or its last coming back with K
  const [landed, setLanded] = React.useState(read.data);
  if (!moving && read.data !== landed) {
    setLanded(read.data);
    if (next) { setAt(next === "first" ? 0 : (read.data?.rows.length ?? 1) - 1); setNext(null); }
  }

  // an item opened beside the list puts the keyboard's row on it, so J and K go on from there
  const [seen, setSeen] = React.useState<string | null | undefined>(undefined);
  const openAt = open == null ? -1 : rows.findIndex((r) => rowKey(r) === open);
  if (open !== seen && (open == null || openAt >= 0)) { setSeen(open); if (openAt >= 0) setAt(openAt); }


  // only the rows on screen are drawn: the first row's height, and where the list is in the window
  React.useLayoutEffect(() => {
    const look = () => {
      const el = box.current, h = el?.querySelector(":scope > [data-row-at]")?.getBoundingClientRect().height;  // exact, so the space kept is
      if (!el || !h) return;                                                                                // the rows' own height
      setView([h, Math.max(0, Math.floor(-el.getBoundingClientRect().top / h))]);
    };
    look();
    addEventListener("scroll", look, { passive: true });
    addEventListener("resize", look);
    return () => { removeEventListener("scroll", look); removeEventListener("resize", look); };
  }, [rows.length]);
  const [h, top] = view;
  const shown = h ? Math.ceil(innerHeight / h) + 2 * OVER : rows.length;
  const from = h ? Math.max(0, Math.min(top - OVER, rows.length - shown)) : 0, to = Math.min(rows.length, from + shown);

  React.useEffect(() => {                        // the keyboard's row kept in view, not while a panel covers the list
    const el = box.current;
    if (at < 0 || !el || el.offsetParent === null) return;
    const y = el.getBoundingClientRect().top + scrollY + at * h;
    if (h && (y < scrollY || y + h > scrollY + innerHeight)) scrollTo({ top: y - innerHeight / 3 });
    else if (!h) el.querySelector(`[data-row-at="${at}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [at, h]);

  if (read.isError) return <ErrorState error={read.error.message} onRetry={() => void read.refetch()} retry="Read again" />;
  const gap = (n: number) => (n > 0 ? <li aria-hidden="true" style={{ "--gap": `${n * h}px` } as React.CSSProperties} className="h-(--gap)" /> : null);
  const n0 = (page - 1) * PAGE;
  return (
    <div className="paged grid min-w-0 overflow-hidden rounded-card border border-solid border-border bg-card" aria-busy={read.isPending || moving || undefined}
      onPointerDown={take} onFocus={take} {...hooks}>
      {head}
      {read.isPending ? <RowsSkeleton n={8} /> : !rows.length ? <Empty className="px-card py-stack">{empty}</Empty> : (
        // every row the same height, its last line under the pager's: the space kept for rows not drawn is theirs exactly
        <ul ref={box} aria-label={label} className="m-0 -mb-px grid min-w-0 list-none p-0">
          {gap(from)}
          {rows.slice(from, to).map((r, i) => (
            <li key={rowKey(r)} data-row-at={from + i} data-at={from + i === at || undefined}
              className={cn("relative min-w-0 border-0 border-b border-solid border-border",
                (from + i === at || rowKey(r) === open) && "bg-page before:absolute before:inset-y-0 before:left-0 before:w-nudge before:bg-accent")}>
              {row(r, from + i === at)}
            </li>
          ))}
          {gap(rows.length - to)}
        </ul>
      )}
      <div className="flex flex-wrap items-center justify-between gap-gap border-0 border-t border-solid border-border px-card py-gap text-small">
        <span className="text-muted tabular-nums" data-pager="">
          {total ? `${(n0 + 1).toLocaleString("en-GB")} to ${(n0 + rows.length).toLocaleString("en-GB")} of ${total.toLocaleString("en-GB")}` : null}
        </span>
        <span className="flex flex-wrap items-center gap-gap">
          {late ? <Mark>Updating</Mark> : null}
          <Button disabled={page <= 1 || moving} onClick={() => turn(page - 1, "first")}>Previous {PAGE}</Button>
          <Button disabled={page >= pages || moving} onClick={() => turn(page + 1, "first")}>Next {PAGE}</Button>
        </span>
      </div>
    </div>
  );
}
