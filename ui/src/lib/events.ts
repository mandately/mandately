// The page's push (/api/events, cli/events.py): read with fetch streaming, which sends X-Mand-Token as every call does
// (EventSource cannot). A line names what a move of the ledger changed (STK-5469): the reads it touched (`reads`, each
// read naming what of the ledger it reads on the stack: cli/page.py `Kept.reads`; `<route>?<key>` the page of an issue
// whose rows changed), whether the ledger moved (`moved`: a read the open line does not name in `declared` reads again)
// or everything may have (`all`). So a screen whose reads nothing touched reads nothing, however often the watch passes.
// A counts line replaces the menu's counts. A signed-out line ends the session (session.ts). Each line carries the
// version it reaches; the stream starts again with a growing wait when it ends or fails, from that version (`?since=`),
// and its open line says what was missed meanwhile, or all when the stack no longer holds that far back; with no stack
// (204) nothing streams and nothing starts again. The first stream starts from the version the session gave
// (/api/session `version`), read before the page's first reads: so a move between those reads and the stream's open
// line is named on that line, and read again (STK-5472).
//
// A stream can die with no end the page sees: a laptop asleep, an SSH tunnel dropping a quiet connection, a network
// change (STK-4453: the app then never read again until reloaded). The stack beats every BEAT_MS (cli/events.py
// `BEAT`), so every chunk feeds a watchdog, and a stream quiet for QUIET_MS (about 2.5 beats) is ended and started
// again. When the page is shown again or the network is back, a stream quiet for over a beat starts again at once.
//
// A list that reads one issue's items alone (the open line's `rows`, cli/events.py `_rows`) is named `<route>?<key>` for
// a move of that issue's rows only: its items are read and patched in place (lib/reads.ts `patched`), so the list
// keeps its place and reads no more than they; one the issue joins is read whole (STK-5472).
//
// What a line asks to read again is batched (STK-5468, as Multica's core/realtime/coalesced-refresh.ts does): it is
// marked, and what is marked is read again at once when nothing was read in the last WINDOW_MS, else WINDOW_MS after the
// last read, never twice at once, so a change shows within a second and a burst costs one read. A hidden page reads
// nothing: what was marked is read again as it is shown. A change the page made itself reads what is marked at once
// (`flushNow`, query.ts), so a person's own write never waits on the window.
import type { QueryClient } from "@tanstack/react-query";
import { api } from "./api";
import { patched } from "./reads";
import { callToken, sessionStore } from "./session";

const WAITS = [1000, 2000, 5000, 10000, 30000], BEAT_MS = 15_000, QUIET_MS = 40_000, WINDOW_MS = 1000;

let flush: (() => void) | undefined;
/** The page changed something: what the push marked is read again now. */
export const flushNow = () => flush?.();

export function startEvents(client: QueryClient): () => void {
  let stopped = false, tries = 0, last = Date.now(), controller: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined, wait: ReturnType<typeof setTimeout> | undefined;
  // the routes to read again: "*" every one, "moved" those the stack does not name, `<route>?<key>` an issue's own page
  let marked = new Set<string>(), reading = false, read = 0, version = sessionStore.get().session?.version || "";
  let declared = new Set<string>(), rows = new Set<string>();
  const rereads = (these: Set<string>, route: string, key: unknown) => route !== "/api/counts" && (these.has("*")
    || these.has(route) || these.has(`${route}?${String(key)}`) || (these.has("moved") && !declared.has(route)));
  const readMarked = async () => {                       // what is marked, read again once
    clearTimeout(wait);
    wait = undefined;
    if (!marked.size || reading || document.hidden) return;   // a read in hand marks the next; a hidden page, when shown
    const these = marked;
    marked = new Set();
    reading = true;
    read = Date.now();
    await Promise.all([...these].map((m) => m.split("?")).filter(([r, k]) => k && rows.has(r))
      .map(([r, k]) => patch(r, k))).catch(() => undefined);
    await client.invalidateQueries({ predicate: (q) => rereads(these, String(q.queryKey[0]),
      (q.queryKey[1] as { key?: string } | undefined)?.key) }).finally(() => { reading = false; });
    if (marked.size) wait = setTimeout(() => void readMarked(), WINDOW_MS);
  };
  // an issue's items read alone and patched into each list of `route` held; read whole where that does not hold
  const patch = (route: string, issue: string) => Promise.all(client.getQueryCache().findAll({ queryKey: [route] }).map(async (q) => {
    const query = (q.queryKey[1] || {}) as Record<string, string>, whole = () => client.invalidateQueries({ queryKey: q.queryKey, exact: true });
    if (query.issue || !q.state.data) return;
    if (!q.isActive()) return whole();
    const part = await api<Record<string, unknown>>(route + "?" + new URLSearchParams({ ...query, issue })).catch(() => undefined);
    const next = part && patched(q.state.data as Record<string, unknown>, part, issue);
    return next ? client.setQueryData(q.queryKey, next) : whole();
  }));
  const mark = (route = "*") => {
    marked.add(route);
    wait ??= setTimeout(() => void readMarked(), Math.max(0, read + WINDOW_MS - Date.now()));
    // never below 0: setTimeout takes its wait as a 32-bit long, and one far below 0 wraps to days
  };
  flush = () => void readMarked();
  const said = (data: Record<string, unknown>, first: boolean) => {
    if (data.signed_in === false) {
      sessionStore.ended(data);
      stopped = true;
      return;
    }
    if (data.counts) client.setQueryData(["/api/counts"], { counts: data.counts });
    if (data.all || (data.open && !first && !data.version)) mark();   // started again, and it says no version: all
    if (data.open) { declared = new Set(data.declared as string[]); rows = new Set((data.rows || []) as string[]); }
    if (typeof data.version === "string") version = data.version;
    if (data.moved) mark("moved");
    for (const r of (data.reads || []) as string[]) mark(r);
    if (data.open) void readMarked();                           // what it missed since its version, at once
  };
  const run = async (first: boolean) => {
    const mine = new AbortController();
    controller = mine;
    let dog: ReturnType<typeof setTimeout> | undefined;
    const fed = () => { last = Date.now(); clearTimeout(dog); dog = setTimeout(() => mine.abort(), QUIET_MS); };
    fed();                                                // the answer's wait counts too
    try {
      const r = await fetch("/api/events" + (version && "?since=" + version), { headers: { "X-Mand-Token": callToken(), Accept: "text/event-stream" },
        credentials: "same-origin", signal: mine.signal });
      if (r.status === 204) { stopped = true; return; }   // no stack: nothing streams, nor starts again
      if (r.status === 401) {
        const data = await r.json().catch(() => ({}));
        return said({ signed_in: false, ...data }, first);
      }
      if (!r.ok || !r.body) throw new Error(String(r.status));
      const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        fed();                                            // a beat feeds it as a line does
        buffer += value;
        let at: number;
        while ((at = buffer.indexOf("\n\n")) >= 0) {
          const block = buffer.slice(0, at);
          buffer = buffer.slice(at + 2);
          for (const line of block.split("\n")) {
            if (!line.startsWith("data: ")) continue;    // `: beat` keeps the line open
            const data = JSON.parse(line.slice(6)) as Record<string, unknown>;
            if (data.open) tries = 0;                     // a stream that opened starts its waits over
            said(data, first);
          }
        }
      }
    } catch {
      if (stopped) return;
    } finally {
      clearTimeout(dog);
    }
    if (stopped || controller !== mine) return;           // ended, or started again already
    const wait = WAITS[Math.min(tries++, WAITS.length - 1)];
    timer = setTimeout(() => void run(false), wait);
  };
  // shown again, or the network back: a stream quiet for over a beat (or waiting to start again) starts again now
  const again = () => {
    if (!document.hidden) void readMarked();                  // what was marked while it was hidden
    if (stopped || document.hidden || Date.now() - last <= BEAT_MS) return;
    clearTimeout(timer);
    controller?.abort();
    void run(false);
  };
  const off = new AbortController();
  document.addEventListener("visibilitychange", again, off);
  addEventListener("online", again, off);
  void run(true);
  return () => { stopped = true; controller?.abort(); clearTimeout(timer); clearTimeout(wait); flush = undefined; off.abort(); };
}
