// A long list's first rows, then "Show all N <noun>", and "Show less" once every row shows (the sweep's rule 4,
// STK-4287): a list at rest stays within about three screens. The rows keep their order; the rest are drawn only when
// shown. The list keeps its own markup: FirstRows gives it the rows to draw and the button, to place after the list.
// Go to presses Show all last of all, where nothing nearer opens what it seeks (`data-opens`, lib/reveal.ts).
import * as React from "react";
import { cn } from "@/lib/cn";
import { Button } from "./controls";
import type { Hooks } from "./parts";

/** The one button that shows the rest of a list, and hides it again: "Show all 12 loops", then "Show less"; a real
 *  button (the quiet one), under what it opens, for every list that shows its first rows (the owner's look of
 *  2026-12-07: a bare "Show all 9" read as a line of text). */
export function ShowAll({ n, noun, all, onClick, className, ...rest }: Hooks & {
  /** how many there are in all */
  n: number;
  noun?: string;
  /** whether all of them show now */
  all: boolean;
  onClick: () => void;
  className?: string;
}) {
  return (
    <Button tone="quiet" className={cn("justify-self-start", className)} data-show-all={noun || ""} data-opens="" aria-expanded={all}
      onClick={onClick} {...rest}>
      {all ? "Show less" : `Show all ${n}${noun ? ` ${noun}` : ""}`}
    </Button>
  );
}

export function FirstRows<T>({ rows, first, noun, children }: {
  rows: readonly T[];
  /** how many show at rest */
  first: number;
  /** what the rows are, in the plural, where one word names them all: "loops" for "Show all 30 loops"; none for "Show
   *  all 15" (Inbox's rows are asks and problems, and an ask is only a request for a word) */
  noun?: string;
  /** the rows to draw, and the button that shows the rest (null when every row fits) */
  children: (shown: readonly T[], more: React.ReactNode) => React.ReactNode;
}) {
  const [all, setAll] = React.useState(false);
  const many = rows.length > first;
  const more = many ? <ShowAll n={rows.length} noun={noun} all={all} onClick={() => setAll(!all)} /> : null;
  return <>{children(all || !many ? rows : rows.slice(0, first), more)}</>;
}
