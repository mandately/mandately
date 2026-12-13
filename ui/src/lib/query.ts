import { MutationCache, QueryClient, useMutation, useQueryClient } from "@tanstack/react-query";
import { toasts } from "@/kit/overlays";
import { SignedOut } from "./api";
import { flushNow } from "./events";

// Reads stay fresh until the stack says one changed (/api/events): no refetch on focus or on an interval. A change the
// stack refuses says so once, in its own words: as a toast, or in place where the change marks itself so; a session
// that ended shows the sign-in instead (api.ts). A change it takes reads at once what the push marked (events.ts).
export const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: Infinity, refetchOnWindowFocus: false, retry: false } },
  mutationCache: new MutationCache({
    onSuccess: () => flushNow(),
    // a change that says its refusal where it was asked (a word: kit/word.tsx) marks itself `meta.inPlace`
    onError: (e, _v, _r, mutation) => {
      if (!(e instanceof SignedOut) && !mutation.meta?.inPlace) toasts.add({ title: e.message, type: "error" });
    },
  }),
});

/** A change that says its refusal where it was asked (`meta.inPlace`): its call, what follows the stack's answer, then
 *  the reads it reads again, by their routes; and what follows a refusal. */
export function useInPlace<T, V = void>(call: (v: V) => Promise<T>, done?: (r: T) => void, reads: readonly string[] = [],
  failed?: (e: Error) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call, meta: { inPlace: true }, onError: failed,
    onSuccess: (r: T) => { done?.(r); for (const k of reads) void client.invalidateQueries({ queryKey: [k] }); },
  });
}
