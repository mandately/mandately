// A screen's read of its route, through TanStack Query, keyed by the route first so the push (/api/events) reads again
// every read of a route that changed. A read the stack serves as stored while it reads it again (`reading`, core.reads)
// waits for the push, with a slow read as a fallback, never a read each second.
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { api } from "./api";

export const SLOW = 20_000;

export function useRead<T extends { reading?: boolean }>(route: string, query: Record<string, string> = {},
  enabled = true): UseQueryResult<T, Error> {
  const q = new URLSearchParams(query).toString();
  return useQuery<T, Error>({
    queryKey: [route, query],
    queryFn: () => api<T>(q ? `${route}?${q}` : route),
    enabled,
    refetchInterval: (r) => (r.state.data?.reading ? SLOW : false),
  });
}
