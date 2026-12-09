// What a screen keeps while the page is open, across leaving it and coming back (today's module state: flowrules.js
// `FR.change.adding`, shiprules.js `FSH.open`): a pending add, what it opened, a row's open setting. A reload starts afresh.
import * as React from "react";

const KEPT = new Map<string, unknown>();

export function useKept<T>(key: string, first: T): [T, (next: (was: T) => T) => void] {
  const [v, setV] = React.useState<T>(() => (KEPT.has(key) ? (KEPT.get(key) as T) : first));
  const set = React.useCallback((next: (was: T) => T) => setV((was) => { const now = next(was); KEPT.set(key, now); return now; }), [key]);
  return [v, set];
}
