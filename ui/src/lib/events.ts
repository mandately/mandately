// The page's push (/api/events, cli/events.py): read with fetch streaming, which sends X-Mand-Token as every call does
// (EventSource cannot). A moved line says the watch's pass moved the ledger: every read shown asks again, the header's
// state with it, and the stack reads each screen at that ask, as of the new position (it reads none after a pass). A
// line names a route whose read the stack's queue kept anew (a screen too old, with nothing changed): the screens
// reading it read it again. A counts line replaces the menu's counts. A signed-out line ends the session (session.ts). The stream starts again
// with a growing wait when it ends or fails, and reads everything again then, for what it missed; with no stack (204)
// nothing streams and nothing starts again.
//
// A stream can die with no end the page sees: a laptop asleep, an SSH tunnel dropping a quiet connection, a network
// change (STK-4453: the app then never read again until reloaded). The stack beats every BEAT_MS (cli/events.py
// `BEAT`), so every chunk feeds a watchdog, and a stream quiet for QUIET_MS (about 2.5 beats) is ended and started
// again. When the page is shown again or the network is back, a stream quiet for over a beat starts again at once.
import type { QueryClient } from "@tanstack/react-query";
import { callToken, sessionStore } from "./session";

const WAITS = [1000, 2000, 5000, 10000, 30000], BEAT_MS = 15_000, QUIET_MS = 40_000;

export function startEvents(client: QueryClient): () => void {
  let stopped = false, tries = 0, last = Date.now(), controller: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const said = (data: Record<string, unknown>, first: boolean) => {
    if (data.signed_in === false) {
      sessionStore.ended(data);
      stopped = true;
      return;
    }
    if (data.counts) client.setQueryData(["/api/counts"], { counts: data.counts });
    if ((data.open && !first) || data.moved)
      void client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "/api/counts" });
    if (typeof data.route === "string") void client.invalidateQueries({ queryKey: [data.route] });
  };
  const run = async (first: boolean) => {
    const mine = new AbortController();
    controller = mine;
    let dog: ReturnType<typeof setTimeout> | undefined;
    const fed = () => { last = Date.now(); clearTimeout(dog); dog = setTimeout(() => mine.abort(), QUIET_MS); };
    fed();                                                // the answer's wait counts too
    try {
      const r = await fetch("/api/events", { headers: { "X-Mand-Token": callToken(), Accept: "text/event-stream" },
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
    if (stopped || document.hidden || Date.now() - last <= BEAT_MS) return;
    clearTimeout(timer);
    controller?.abort();
    void run(false);
  };
  const off = new AbortController();
  document.addEventListener("visibilitychange", again, off);
  addEventListener("online", again, off);
  void run(true);
  return () => { stopped = true; controller?.abort(); clearTimeout(timer); off.abort(); };
}
