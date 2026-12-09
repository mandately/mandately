// A tab or a filter of a screen, kept in its address's query string (`?stage=retire&class=C`, the UI kit's plan,
// STK-4284: "A tab or filter goes in a query string"): a reload or a link opens the same, and a change replaces the
// address, so Back still leaves the screen. mand admin's own token stays in the fragment.
import { useLocation, useNavigate } from "@tanstack/react-router";
import { tokenHash } from "./paths";
import { useSession } from "./session";

export function useSearchParam(name: string): [string | null, (v: string | null) => void] {
  const { search, pathname } = useLocation();
  const navigate = useNavigate();
  const keep = tokenHash(useSession().own);
  const raw = (search as Record<string, unknown>)[name];
  const value = raw === undefined || raw === null || raw === "" ? null : String(raw);
  const set = (v: string | null) => {
    // built on the address as it is when it runs, so two changes in one click (a playbook, then its phase) both hold
    const next = (prev: Record<string, unknown>) => {
      const out: Record<string, unknown> = { ...prev };
      if (v === null) delete out[name]; else out[name] = v;
      return out;
    };
    void navigate({ to: pathname, search: next as never, hash: keep || undefined, replace: true });
  };
  return [value, set];
}
