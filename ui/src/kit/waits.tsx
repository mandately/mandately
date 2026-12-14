// What Work > Starting and Work > Pull requests draw alike (STK-5188): each list in groups by what its rows wait on
// (kit/groups.tsx), the address keeping a group's key (`?waits=person`, replaced, as every filter is), which opens that
// group and folds the others for the visit; the line of numbers over the list sets the same key. A key the page draws
// no group for, and `all` (the first of the tabs these pages had before), read as none, so a link from before the
// groups still opens the page whole. Then a row's class by its letter, how long it has waited, and the heads of the
// list's columns, which the kit's Groups draws over its groups on a wide screen (`head`).
import * as React from "react";
import { cn } from "@/lib/cn";
import { useSearchParam } from "@/lib/search";
import type { Figure } from "./groups";
import { Hint } from "./parts";
import { minutesShort } from "@/lib/words";

/** The group the address names (`?waits=`), null when it names none the page draws; and its setter (null: none). */
export function useWaits(keys: readonly string[]): [string | null, (f: string | null) => void] {
  const [waits, setWaits] = useSearchParam("waits");
  return [waits && keys.includes(waits) ? waits : null, setWaits];
}

/** An impact class by its letter in a ring (the Class column), its name in its title and read whole by a screen
 *  reader: "Class D, internal and reversible". Hooks: `.klass`, `data-klass` (the letter). */
export function ClassLetter({ letter, name, className }: { letter?: string | null; name?: string | null; className?: string }) {
  if (!letter) return <span className={className} />;
  const words = name && name !== letter ? `Class ${letter}, ${name}` : `Class ${letter}`;
  return (
    <span className={cn("klass inline-grid size-control shrink-0 place-items-center", className)} data-klass={letter} title={words}>
      <span aria-hidden="true" className="inline-grid size-[calc(var(--spacing-icon)+var(--spacing-inline)*1.5)] place-items-center rounded-full border border-solid border-muted text-label font-medium leading-none text-text">{letter}</span>
      <span className="sr-only">{words}</span>
    </span>
  );
}

/** How long since `iso`, as a list's column says it: "40 min", "2 h", "3 d"; "" for none. */
export function since(iso?: string | null): string {
  if (!iso) return "";
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return isNaN(min) ? "" : minutesShort(min);
}

/** A column of the list: its head, and the classes that size it on the head and on every row's line alike. */
type Column = { head: string; className: string };

/** The heads of a list's columns, for the kit's Groups `head`: over the chevron nothing, over the rows' leads the
 *  list's own head, and each column's over its column of the rows' meta, sized by the same classes. */
export function ColumnHeads({ lead, columns }: { lead: string; columns: readonly Column[] }) {
  return (
    <>
      <span className="-ml-inline w-control shrink-0" />
      <span className="min-w-0 grow basis-0">{lead}</span>
      <span className="flex shrink-0 items-center gap-x-card">
        {columns.map((c) => <span key={c.head} className={cn("whitespace-nowrap", c.className)}>{c.head}</span>)}
      </span>
    </>
  );
}

/** The words of a group's rows when it holds none: a row's place in the group's body. */
export function NoneHere({ children, ...rest }: { children: React.ReactNode } & { [k: `data-${string}`]: string | undefined }) {
  return <Hint className="border-0 border-b border-solid border-border px-card py-stack" {...rest}>{children}</Hint>;
}

/** The figure of the rows that wait on a person, its group's filter, in the line of numbers over the list. */
export const personFigure = (n: number): Figure => ({ n, words: n === 1 ? "waits on a person" : "wait on a person", filter: "person",
  tone: n ? "warn" : undefined, hooks: { "data-fig": "person" } });

/** What an open row holds: why it waits, then its facts (Fact) beside it, under it on a phone. */
export function Opened({ why, whyClass, children }: { why: React.ReactNode; whyClass?: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap gap-x-section gap-y-stack">
      <div className={cn(whyClass, "grid min-w-0 grow basis-panel content-start gap-gap")}>{why}</div>
      <Facts className="grow basis-tile">{children}</Facts>
    </div>
  );
}

/** Facts, each a term and its value (`Fact`) on a line: an open row's, a detail section's (kit/shapes.tsx has its
 *  skeleton). */
export const Facts = ({ className, children }: { className?: string; children: React.ReactNode }) => (
  <dl className={cn("m-0 grid min-w-0 grid-cols-[max-content_minmax(0,1fr)] content-start gap-x-card gap-y-inline text-small", className)}>{children}</dl>
);

/** One fact of an open row: its term, then its value. */
export const Fact = ({ term, termClass = "text-muted", children }: { term: React.ReactNode; termClass?: string; children: React.ReactNode }) => (
  <><dt className={termClass}>{term}</dt><dd className="m-0">{children}</dd></>
);
