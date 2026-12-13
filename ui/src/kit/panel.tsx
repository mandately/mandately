// The drawer as a panel beside its list (STK-5450 build 4, design/kit/ board 8), as Multica's issue peek: an item opens
// beside the list it came from, so the list keeps its place and the next row is one key away (kit/paged.tsx: J and K
// open the next or previous row in the panel). The item is in the address (`usePanel`, `?open=`); Open the full page
// goes to the item's own page; Close or Escape closes it, and focus goes back to what opened it. Under the `roomy` width
// the panel covers the list, and Back returns to the list where it was. Its header comes from the row at once, its
// sections from their own reads (kit/section.tsx). Hooks: `[data-panel=<item>]`, `[data-panel-close]`.
import * as React from "react";
import { cn } from "@/lib/cn";
import { useRead } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { Button, Chevron } from "./controls";
import { AppLink } from "./link";
import type { Kept } from "./page";
import { Card, ClassBadge, IssueRef, Said } from "./parts";
import { Section } from "./section";
import { FactsSkeleton } from "./shapes";
import { Fact, Facts } from "./waits";

/** The item open in the panel, from the address (`?open=`), and its change (null closes it). */
export const usePanel = () => useSearchParam("open");

/** The address that opens `item` in the panel beside the list shown, its other choices kept: a link's `to`. */
export const besideAt = (item: string) => {
  const q = new URLSearchParams(location.search);
  q.set("open", item);
  return `${location.pathname}?${q}`;
};

export function Beside({ list, open, onClose, back, label, full, children }: {
  list: React.ReactNode;
  /** the item open, or null */
  open: string | null;
  onClose: () => void;
  /** the list's name: Back's words where the panel covers it */
  back: string;
  /** the panel's name to a screen reader */
  label: string;
  /** the item's own page, for Open the full page */
  full?: string;
  children: React.ReactNode;
}) {
  const listBox = React.useRef<HTMLDivElement>(null);
  const from = React.useRef<{ el: Element | null; y: number } | null>(null);
  const shut = open === null;
  // the list's scroll, kept while it shows: once the panel has hidden it, the page is the panel's height and its scroll
  // already cut to that, so the place Back returns to is read before
  const listY = React.useRef(0);
  React.useEffect(() => {
    if (!shut) return;
    const keep = () => { if (listBox.current?.offsetParent !== null) listY.current = scrollY; };
    keep();
    addEventListener("scroll", keep, { passive: true });
    return () => removeEventListener("scroll", keep);
  }, [shut]);
  React.useEffect(() => {
    if (shut) {
      const was = from.current;
      from.current = null;
      if (was?.y !== undefined && was.y >= 0) scrollTo({ top: was.y });       // Back: the list where it was
      if (was?.el instanceof HTMLElement && was.el.isConnected) was.el.focus({ preventScroll: true });
      return;
    }
    if (!from.current) {
      const covered = listBox.current?.offsetParent === null;
      from.current = { el: document.activeElement, y: covered ? listY.current : -1 };
      if (covered) scrollTo({ top: 0 });
    }
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape" && !(e.target as Element)?.closest?.("[role=dialog], .confirm")) onClose(); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [shut, onClose]);
  return (
    <div className={cn("beside grid min-w-0 grid-cols-1 items-start gap-card", !shut && "roomy:grid-cols-[minmax(0,1fr)_minmax(0,var(--container-panel))]")}>
      <div ref={listBox} className={cn("min-w-0", !shut && "max-roomy:hidden")}>{list}</div>
      {shut ? null : (
        <aside aria-label={label} data-panel={open} tabIndex={-1}
          className="grid min-w-0 content-start gap-stack rounded-card border border-solid border-border bg-card p-card roomy:sticky roomy:top-[var(--shell-top,0)]">
          <div className="flex min-w-0 flex-wrap items-center justify-between gap-gap">
            <Button tone="ghost" className="-ml-control-x roomy:hidden" onClick={onClose}><Chevron className="rotate-90" />{back}</Button>
            {full ? <AppLink to={full} className="text-small">Open the full page</AppLink> : null}
            <Button tone="quiet" className="max-roomy:hidden" data-panel-close="" aria-label={`Close ${label}`} onClick={onClose}>Close</Button>
          </div>
          {children}
        </aside>
      )}
    </div>
  );
}

/** What `IssueBeside` reads of an issue (GET /api/issue, cli/issue.py): where it stands now, its state and class, and its
 *  asks. */
type Brief = Kept & { issue: { title?: string; state?: string }; stands: { head: string }; asks: { open: boolean }[];
  klass: { name: string; key: string } | null };

/** A list with an issue open beside it (the Inbox, a project's outcome items, STK-5472): Beside, open on the issue the
 *  address names (`?open=`), its key and its title from the list at once (`title`), then where it stands from its own
 *  read, the section's skeleton until it lands; Open the full page is its page. Hooks: `[data-beside=<key>]`. */
export function IssueBeside({ list, back, title }: { list: React.ReactNode; back: string; title?: (issue: string) => string | null | undefined }) {
  const [open, setOpen] = usePanel();
  const close = React.useCallback(() => setOpen(null), [setOpen]);
  return (
    <Beside open={open} onClose={close} back={back} label={open ?? ""} full={open ? `/issues/${encodeURIComponent(open)}` : undefined} list={list}>
      {open ? <Stands key={open} issue={open} title={title?.(open)} /> : null}
    </Beside>
  );
}

function Stands({ issue, title }: { issue: string; title?: string | null }) {
  const read = useRead<Brief>("/api/issue", { key: issue });
  const open = (read.data?.asks || []).filter((a) => a.open).length;
  return (
    <div className="grid min-w-0 gap-stack" data-beside={issue}>
      <h2 className="m-0 text-subheading"><IssueRef issue={issue} /> <Said text={read.data?.issue.title || title || ""} /></h2>
      <Section name="beside" title="Where it stands" read={read} shape={<FactsSkeleton label={false} />}>
        {(d) => (
          <Card><Facts>
            <Fact term="Now"><Said text={d.stands.head} /></Fact>
            <Fact term="State">{(d.issue.state || "").replace(/_/g, " ")}</Fact>
            {d.klass ? <Fact term="Class"><ClassBadge name={d.klass.name} letter={d.klass.key} /></Fact> : null}
            <Fact term="Asks open">{open ? String(open) : "None"}</Fact>
          </Facts></Card>
        )}
      </Section>
    </div>
  );
}
