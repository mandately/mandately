// The menu (shell.js `renderSide`, redrawn by STK-5188's Shell board): two menus in one column. The work menu: the top
// links with an icon and no heading (Overview, Inbox, Projects), then Work, Agents and Reports, each a section whose
// heading folds it, and at its foot Settings and flows, which swaps in the settings menu: Back to work and You, then
// Setup, Company and Flows. A page of the settings menu opens it by itself; a person's swap holds on this screen only.
// A section's links sit on a guide line that runs down from its heading's arrow; the page you are on marks the line in
// the accent. Each item is a link to its screen's address with today's hooks (`data-view`, `aria-current`, `.count`).
// A section closes and stays closed in this browser (`mand-admin-closed`; a blocked storage only forgets it). The
// counts are /api/counts' (cli/page.py `Screen.counted`), there at first paint and kept live by the push; a zero is
// not drawn.
import * as React from "react";
import { cn } from "@/lib/cn";
import { countSays, itemOf, menu, menuOf, PATHS, SETTINGS, VIEWS, type Which } from "./screens";

function remembered(): Set<string> {
  try { return new Set(JSON.parse(localStorage.getItem("mand-admin-closed") || "[]")); } catch { return new Set(); }
}
function remember(closed: Set<string>) {
  try { localStorage.setItem("mand-admin-closed", JSON.stringify([...closed])); } catch { /* storage blocked */ }
}

export function Chevron({ open }: { open: boolean }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={cn("chev size-icon shrink-0 fill-none stroke-current transition-transform", open && "rotate-90")}>
      <path d="M6 4l4 4-4 4" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// Each icon a 16 by 16 stroke drawing (the Shell board's): the ones a top link names (its screen.json `menu.icon`), and
// the two swaps'.
const ICONS: Record<string, React.ReactNode> = {
  grid: <path d="M2.5 2.5h4.5v4.5h-4.5zM9 2.5h4.5v4.5h-4.5zM2.5 9h4.5v4.5h-4.5zM9 9h4.5v4.5h-4.5z" />,
  tray: <path d="M2 9.5l1.6-6h8.8l1.6 6v4h-12zM2 9.5h3.5l1 1.8h3l1-1.8h3.5" />,
  folder: <path d="M2 4.5h4.2l1.3 1.5h6.5v7.5h-12z" />,
  person: <path d="M8 8.2a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6zM2.8 14c.6-2.6 2.7-4 5.2-4s4.6 1.4 5.2 4" />,
  settings: <><circle cx="8" cy="8" r="2.4" /><path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4" /></>,
  work: <path d="M13 8H3M7 4L3 8l4 4" />,
};
function Icon({ of }: { of?: string }) {
  return of && ICONS[of] ? (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="ico size-icon shrink-0 fill-none stroke-current text-muted group-aria-[current=page]:text-accent"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">{ICONS[of]}</svg>
  ) : null;
}

// a line of the menu: 32 px with a mouse, a finger's 44 px on touch (design/tokens.json `menu-line`, `tap`)
const LINE = "item group relative box-border flex min-h-menu-line w-full items-center gap-gap rounded-control px-control-x py-0 "
  + "text-left font-text text-small text-text no-underline pointer-coarse:min-h-tap hovered:bg-card hovered:text-text";

export function Menu({ view, counts, phone, go }: { view: string | null; counts: Record<string, number | string | null> | null;
  phone: boolean; go: (path: string) => void }) {
  const [closed, setClosed] = React.useState(remembered);
  const toggle = (key: string) => {
    const next = new Set(closed);
    if (next.has(key)) next.delete(key); else next.add(key);
    setClosed(next);
    remember(next);
  };
  const here = itemOf(view);
  const current = (v: string) => !!here && (here === v || here.startsWith(v + ":"));
  // the menu the page is in, unless a person swapped it on this screen: a new screen forgets the swap, coming back too
  const [swapped, setSwapped] = React.useState<{ at: string | null; to: Which } | null>(null);
  if (swapped && swapped.at !== here) setSwapped(null);
  const which: Which = swapped && swapped.at === here ? swapped.to : menuOf(here ? VIEWS[here]?.menu?.area : undefined);
  const swapTo = React.useRef<Which | null>(null);
  const toWork = React.useRef<HTMLButtonElement>(null), toSettings = React.useRef<HTMLButtonElement>(null);
  React.useEffect(() => {                          // the focus on the swap that goes back, once the other menu is drawn
    if (swapTo.current !== which) return;
    swapTo.current = null;
    (which === "settings" ? toWork : toSettings).current?.focus();
  }, [which]);
  const swap = (to: Which) => { swapTo.current = to; setSwapped({ at: here, to }); };

  const count = (v: string) => {
    const n = counts?.[v];
    if (n === null || n === undefined || n === 0) return null;
    const says = typeof n === "number" ? countSays(v, n) : n;
    if (VIEWS[v]?.count?.badge && says.startsWith(String(n))) {     // the number in the accent, its words read aloud
      return (
        <span className="count badge-n inline-flex min-w-icon shrink-0 justify-center rounded-button bg-accent px-inline text-label font-semibold text-on-accent">
          {n}<span className="sr-only">{says.slice(String(n).length)}</span>
        </span>
      );
    }
    return <span className="count shrink-0 text-small tabular-nums text-muted">{says}</span>;
  };
  const link = (v: string, label: string, top: boolean) => (
    <a href={PATHS[v]} data-view={v} aria-current={current(v) ? "page" : "false"}
      onClick={(e) => { if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); go(PATHS[v]); }}
      className={cn(LINE, current(v) && "bg-card font-semibold ring-1 ring-border ring-inset",
        top && "border-0 border-l-2 border-solid border-transparent", top && current(v) && "border-accent")}>
      {top ? <Icon of={VIEWS[v]?.menu?.icon} /> : null}
      <span className="name min-w-0 grow truncate">{label}</span>
      {count(v)}
    </a>
  );
  // a swap: a top link's line, its left edge as theirs, so its icon and words line up with Overview's and You's
  const swapButton = (to: Which, label: string, className?: string) => (
    <button type="button" ref={to === "settings" ? toSettings : toWork} data-menu-swap={to} onClick={() => swap(to)}
      className={cn(LINE, "cursor-pointer border-0 border-l-2 border-solid border-transparent bg-transparent", className)}>
      <Icon of={to} /><span className="name min-w-0 grow truncate">{label}</span>
    </button>
  );

  return (
    <nav id="side" className="side flex min-h-full flex-col" aria-label={which === "settings" ? "Settings and flows" : "Mandately"} data-side="" data-menu-shown={which}>
      <div className="grid content-start gap-card px-gap py-stack">
        {menu(phone, which).map(([title, items, area]) => {
          if (!title) {
            return (
              <ul key={area} className="sec-l top-l m-0 grid list-none gap-px p-0">
                {area === SETTINGS ? <li>{swapButton("work", "Back to work")}</li> : null}
                {items.map((i) => <li key={i.view}>{link(i.view, i.label, true)}</li>)}
              </ul>
            );
          }
          const open = !closed.has(title);
          return (
            <div key={area} className="sec-nav grid gap-px" data-area={area}>
              <button type="button" aria-expanded={open} onClick={() => toggle(title)}
                className="sec-h flex min-h-menu-head cursor-pointer items-center gap-inline rounded-control border-0 bg-transparent px-gap text-left font-text text-label font-semibold uppercase text-muted pointer-coarse:min-h-tap hovered:text-text">
                <Chevron open={open} /><span>{title}</span>
              </button>
              {/* the guide line: each link's own left edge, under the heading's arrow, the accent beside the page you are on */}
              <ul className="sec-l m-0 ml-[calc(var(--spacing-gap)+var(--spacing-icon)/2-var(--spacing-px))] grid list-none p-0" hidden={!open}>
                {items.map((i) => (
                  <li key={i.view} className={cn("border-0 border-l-2 border-solid py-px pl-gap", current(i.view) ? "border-accent" : "border-border")}>
                    {link(i.view, i.label, false)}
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
      {which === "work" ? (
        <div className="foot mt-auto grid border-0 border-t border-solid border-border px-gap py-stack">
          {swapButton("settings", "Settings and flows", "min-h-tap")}
        </div>
      ) : null}
    </nav>
  );
}
