// A setting Go to found (shell/GoTo.tsx), named in the address: `?setting=<file> <key>`, as the registry names it
// (cli/admin.py `fields`): a row of a list or a table `[]`, a named entry `*`, an item's file `agents/<agent>.md`, each
// standing for whichever one the page draws first. While it is sought, each closed Fold (kit/advanced.tsx) and each part
// not chosen now (another tab, phase or table: kit/advanced.tsx `Held`) draws what it holds, hidden, so the setting is
// drawn wherever one keeps it. What the page draws only once a person opens it (a drawer, an item's page, a table's row,
// Edit rules) is opened by its control, which names what it opens (`data-opens="<file> <key>"`, a part of the setting's
// key; "" for a list's Show all; with `data-holds`, the keys below it that it draws): the reveal presses the one that
// names most of the setting, once each, as the person
// would, and a link it follows to its address. Once `[data-setting]` is on the page (a row of a table sought, or the
// table's Add while it has none, once nothing nearer is drawn), the folds and parts that hold it
// open, it scrolls into view below the header, which stays in view (shell/Shell.tsx), its fold's heading too where both
// fit, and it is marked a moment in the accent (`animate-found`, src/theme.css; none under reduced motion). Every other
// fold and part goes back to how it was. A setting the page does not draw ends the search once its reads are in (no
// skeleton and no call out, api.ts `out`) and no control is left to press. The page says where the search is on
// <html> (`data-reveal`: seeking, found or missed; `data-reveal-key`, the setting), which the tests watch.
import * as React from "react";
import { useLocation } from "@tanstack/react-router";
import { out } from "./api";

export const PARAM = "setting";
const SETTLE_MS = 400;          // no skeleton and no call out for this long, and the setting not drawn: not on this page
const LIMIT_MS = 10000;         // a page still reading after this long: the search ends all the same

type Reveal = { key: string; done: boolean };
let now: Reveal | null = null;
let tried: { key: string; done: Set<unknown> } | null = null;   // what was pressed for a setting, across the links it followed
const subs = new Set<() => void>();
const holders = new Map<HTMLElement, () => void>();

function tell(r: Reveal | null, state: string | null): void {
  now = r;
  const at = document.documentElement.dataset;
  if (r && state) Object.assign(at, { reveal: state, revealKey: r.key });
  else { delete at.reveal; delete at.revealKey; }
  subs.forEach((f) => f());
}
const subscribe = (f: () => void) => (subs.add(f), () => subs.delete(f));

/** Whether a setting is being sought now: a closed Fold or a part not chosen then draws what it holds, hidden. */
export const useSeeking = () => React.useSyncExternalStore(subscribe, () => now !== null && !now.done);

/** A closed fold's or a part's hidden body while a setting is sought, and how it opens when it holds the setting. */
export function holdWhileSeeking(body: HTMLElement, open: () => void): () => void {
  holders.set(body, open);
  return () => holders.delete(body);
}

// a setting's words in parts, its file's and its key's; a part of the registry's `[]`, `*` or `<name>` stands for any
const parts = (k: string) => k.split(/[ /.]/);
const same = (p: string, c: string) => p === c || /^(<.+>|\[\]|\*)$/.test(p);
/** How many parts `c` has past the setting `p` where all they share agree (a row of a table 1, a part of it below 0). */
function fit(p: string[], c: string): number | null {
  const cs = parts(c);
  return cs.every((x, i) => i >= p.length || same(p[i], x)) ? cs.length - p.length : null;
}
// a setting drawn, or a table's Add where it has no row yet (kit/setting.tsx `SettingNew`)
const SET = "[data-setting],[data-setting-new]";
const keyOf = (e: HTMLElement) => e.dataset.setting ?? e.dataset.settingNew!;
const all = (q: string) => [...document.querySelectorAll<HTMLElement>(q)];
const one = (q: string) => document.querySelector(q);
const box = (e: Element) => e.getBoundingClientRect();

/** Seek `key` on the page drawn now; the function it returns ends the search (the address changed). */
function seek(key: string): () => void {
  tell({ key, done: false }, "seeking");
  if (tried?.key !== key) tried = { key, done: new Set() };
  const p = parts(key), pressed = tried.done, began = Date.now();
  let quietSince = began, ended = false;
  const stop = () => { ended = true; observer.disconnect(); clearInterval(timer); };
  const open = (e: Element) => holders.forEach((f, body) => body.contains(e) && f());
  // a setting drawn that is the one sought or, `near`, a row of it or the row that holds it, in a drawer still open
  const drawn = (near: boolean) => all(near ? SET : "[data-setting]")
    .find((e) => Math.abs(fit(p, keyOf(e)) ?? 9) <= +near && !e.closest("[data-closed]"));
  const end = (found?: HTMLElement) => {
    if (ended) return;
    stop();
    tried = null;
    if (!found) return tell({ key, done: true }, "missed");
    open(found);
    tell({ key, done: true }, "seeking");                 // what is not chosen stops drawing
    // once the folds and parts that hold it are drawn open and what they read is in (2 s at most): in view below the
    // header, its fold's heading or its tab's row too where both fit, marked, then found
    let frames = 0;
    const settle = () => requestAnimationFrame(() => {
      if (++frames < 3 || (one("[data-skeleton]") && frames < 120)) return settle();
      const e = all(SET).find((x) => keyOf(x) === keyOf(found) && x.getClientRects().length) ?? found;
      const head = e.closest(".adv")?.querySelector(".adv-h") ?? e.closest("[role=tabpanel]")?.previousElementSibling;
      const bar = e.closest("[data-drawer]") ? 0 : box(one("header")!).bottom, mark = e.classList;
      (head && box(e).bottom - box(head).top < innerHeight - bar ? head : e).scrollIntoView();
      scrollBy(0, -1.2 * bar);                            // a little room under the header
      mark.add("animate-found");
      e.onanimationend = () => mark.remove("animate-found");
      tell({ key, done: true }, "found");
    });
    settle();
  };
  // the control that opens most of the setting, not pressed yet (the first of equals): a link followed to its address with
  // the setting, else pressed, its folds and parts opened as it opens
  const press = () => {
    let best: HTMLElement | undefined, most = -1;
    for (const e of all("[data-opens]:not(:disabled,[aria-expanded=true],[aria-checked=true],[aria-current=true])")) {
      const o = e.dataset.opens!, f = o ? fit(p, o) : 0, n = o ? parts(o).length : 0, holds = e.dataset.holds?.split(" ");
      const score = n - +(f! > 0);
      if (f !== null && f <= 1 && !(f < 0 && holds && !holds.includes(p[n])) && score > most && !pressed.has(e.getAttribute("href") ?? e)) [best, most] = [e, score];
    }
    if (!best) return false;
    const href = best.getAttribute("href");
    pressed.add(href ?? best);
    if (href) {
      const u = new URL(href, location.href);
      u.searchParams.set(PARAM, key);
      u.hash = location.hash;
      history.pushState(history.state, "", u);
      dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
    } else best.click();
    open(best);
    return true;
  };
  const look = () => {
    const found = drawn(false);
    if (found) return end(found);
    const t = Date.now(), late = t - began >= LIMIT_MS;
    if (one("[data-skeleton]") || out) quietSince = t;   // a part's read out may draw it (STK-5816)
    if (t - quietSince < SETTLE_MS && !late) return;
    const near = drawn(true);
    if (near || late || !press()) end(near);
    else quietSince = t;
  };
  const observer = new MutationObserver(look);
  observer.observe(document.body, { childList: true, subtree: true });
  const timer = setInterval(look, 100);
  setTimeout(look, 0);
  return () => ended || (stop(), tell(null, null));
}

/** The shell's: seek the address's setting on each page it opens. */
export function useRevealFromAddress(): void {
  const { pathname, search } = useLocation();
  const key = (search as Record<string, string | undefined>)[PARAM] || null;    // a file and a key: never a number
  React.useEffect(() => (key ? seek(key) : undefined), [key, pathname]);
}
