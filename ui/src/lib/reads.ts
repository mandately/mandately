// A screen's read of its route, through TanStack Query, keyed by the route first so the push (/api/events) reads again
// every read of a route that changed. A read the stack serves as stored while it reads it again (`reading`, core.reads)
// waits for the push, with a slow read as a fallback, never a read each second. With `keep`, a new query (another week,
// a search) keeps drawing the last answer while its own is read, marked as a placeholder (kit/page.tsx `Read` says
// "Updating…"), never the skeleton again (STK-5468). An answer that carries a `version` older than the one drawn is
// dropped, so a late answer never draws over a newer one (as Multica's `revision` guard).
//
// A link reads ahead what it opens (`useReadAhead`): on focus at once, under the pointer once it rests REST_MS, as
// Multica's route prefetch does (857 ms to 155 ms). A read held already is not read again. An item's page draws its
// header from its list's row at once (`useRow`), from what is held, while its own read comes.
import * as React from "react";
import { keepPreviousData, QueryClientContext, replaceEqualDeep, useQuery, useQueryClient, type QueryClient, type UseQueryResult } from "@tanstack/react-query";
import { api } from "./api";

const SLOW = 20_000, REST_MS = 40;

type Query = Record<string, string>;
export const readKey = (route: string, query: Query = {}) => [route, query];
const fetchOf = <T>(route: string, query: Query) => () => {
  const q = new URLSearchParams(query).toString();
  return api<T>(q ? `${route}?${q}` : route);
};
// a number only: a `version` that is words (Settings' Mandately version, a loop's rules) is the read's data, never its order
const versionOf = (d: unknown) => { const v = (d as { version?: unknown } | undefined)?.version; return typeof v === "number" ? v : undefined; };
/** The answer to keep: the last one where the new one is older by its version, else the new one. */
const newer = (was: unknown, now: unknown) =>
  (versionOf(now) ?? Infinity) < (versionOf(was) ?? -Infinity) ? was : replaceEqualDeep(was, now);

export function useRead<T extends { reading?: boolean }>(route: string, query: Query = {},
  enabled = true, keep = false): UseQueryResult<T, Error> {
  return useQuery<T, Error>({
    queryKey: readKey(route, query),
    queryFn: fetchOf<T>(route, query),
    enabled,
    placeholderData: keep ? keepPreviousData : undefined,
    structuralSharing: newer,
    refetchInterval: (r) => (r.state.data?.reading ? SLOW : false),
  });
}

/** A read to read ahead: its route, with its query where it has one. */
export type Ahead = string | readonly [string, Query];
export const readAhead = (client: QueryClient, a: Ahead) => {
  const [route, query = {}] = typeof a === "string" ? [a] : a;
  return client.prefetchQuery({ queryKey: readKey(route, query), queryFn: fetchOf(route, query) });
};

/** What a link spreads to read ahead the reads it opens: on focus, and under the pointer once it rests. */
export function useReadAhead(ahead?: readonly Ahead[]) {
  const client = React.useContext(QueryClientContext);          // a link drawn with no reads (a story) reads nothing ahead
  const rest = React.useRef<ReturnType<typeof setTimeout>>(undefined);
  if (!ahead?.length || !client) return {};
  const go = () => { for (const a of ahead) void readAhead(client, a); };
  return {
    onPointerEnter: () => { rest.current = setTimeout(go, REST_MS); },
    onPointerLeave: () => clearTimeout(rest.current),
    onFocus: go,
  };
}

/** A list read with one issue's items read again (`part`, the list's route with `?issue=`, STK-5472): each list in it
 *  keeps its order, that issue's old items replaced where they stood by its new ones, or dropped; the rest of the answer
 *  (its counts, its "as of") the new one's. Undefined where the issue has items a list did not hold: it is read whole,
 *  so they land in their place. */
export function patched(was: Record<string, unknown>, part: Record<string, unknown>, issue: string): Record<string, unknown> | undefined {
  const out = { ...was };
  for (const [k, v] of Object.entries(part)) {
    const old = was[k];
    if (!Array.isArray(v) || !Array.isArray(old)) { out[k] = v; continue; }
    const of = (i: unknown) => (i as { issue?: string } | null)?.issue === issue;
    const at = old.findIndex(of);
    if (at < 0 && v.length) return undefined;
    out[k] = at < 0 ? old : [...old.slice(0, at), ...v, ...old.slice(at).filter((i) => !of(i))];
  }
  return out;
}

/** The row a held list read has for an item, or undefined: an item's page draws its header from it at once. */
export function useRow<R>(route: string, find: (list: never) => R | undefined, query: Query = {}): R | undefined {
  const list = useQueryClient().getQueryData(readKey(route, query));
  return list === undefined ? undefined : find(list as never);
}
