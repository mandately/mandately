// Each screen's time to content (STK-5468): from a view's opening (the page's start, or a move to another screen) to
// the first read drawn on it (kit/page.tsx `Read`), sent to the stack (POST /api/seen, cli/reports.py), which keeps it
// by the hour for Reports. After the page's first content, the reads of the views opened most are read ahead (GET
// /api/seen's `warm`), one at a time, so those views open from memory.
import type { QueryClient } from "@tanstack/react-query";
import { api } from "./api";
import { readAhead } from "./reads";
import { sessionStore } from "./session";

let open: { view: string; at: number } | null = null, last: string | null = null, warmed = false;

/** A screen opens: `view` its view as screen.json declares it, `at` when (the page's start is 0). */
export function opening(view: string | null, at = performance.now()): void {
  if (view === last) return;                         // a tab, a filter or a drawer on the same screen
  last = view;
  open = view ? { view, at } : null;
}

/** A read was drawn: the open screen's time to content, once, and the first time the reads to read ahead. */
export function drawn(client: QueryClient): void {
  if (!open || sessionStore.get().session?.mode !== "team") return;
  const { view, at } = open;
  open = null;
  void api("/api/seen", { view, ms: Math.round(performance.now() - at) }).catch(() => undefined);
  if (warmed) return;
  warmed = true;
  void (async () => {
    const { warm = [] } = await api<{ warm?: string[] }>("/api/seen").catch(() => ({ warm: [] }));
    for (const route of warm) await readAhead(client, route);  // one in memory: not read
  })();
}
