// Who is signed in, and the one place a session ends (the UI kit's plan, STK-4284, "Shell"): /api/session at start, the sign-in, the
// sign-out, and a 401 from any call, a background read's or the push's included, which shows the sign-in in place, the
// address kept, so the screen asked for opens once the person signs in again.
import { useSyncExternalStore } from "react";

export type Person = { id: string; name: string; called?: string; owner: boolean; rights: string[]; read_only: boolean;
  said: string; summary: string };
export type Session = {
  mode: "team" | "local";
  signed_in?: boolean;
  workspace?: string;
  person?: Person;
  token?: string;
  theme?: "light" | "dark" | null;
  not_built?: Record<string, { what?: string; issue?: string }>;
  /** each rules file's docs page by its path or pattern (cli/admin.py `rules_docs`), for the kit's DocsLink */
  rules_docs?: Record<string, string>;
  /** the words each rules file's schema gives its values, by the file and the place (cli/admin.py `rule_words`) */
  rule_words?: Record<string, Record<string, Record<string, unknown>>>;
  issue_link?: string | null;
  tokens_link?: string | null;
  multica?: string | null;
  keeps?: string;
  links?: Record<string, string>;
  laptop?: { stack: string; down?: string; do?: string; rule?: string } | null;
  paths?: Record<string, string>;
  /** who may give each right, and the rule that says so (core/names.py `holders`) */
  rights?: Record<string, { who: string[]; rule: string }>;
  words?: Record<string, { right: string; rule: string }>;
  /** the ledger's moves the page's first reads come after: the push starts from it (lib/events.ts) */
  version?: string;
};
/** Why the sign-in shows: its words and its scenario (cli/signin.py SCENARIOS), or none on a first visit. */
type Ended = { error: string; scenario: string };

type State = { session: Session | null; ended: Ended | null; own: string };
let state: State = { session: null, ended: null, own: "" };
const listeners = new Set<() => void>();
const set = (next: Partial<State>) => { state = { ...state, ...next }; listeners.forEach((l) => l()); };

export const sessionStore = {
  get: () => state,
  subscribe: (l: () => void) => { listeners.add(l); return () => listeners.delete(l); },
  /** mand admin's own token, from the address it printed (`#token=`): kept in memory and in the address only. */
  setOwn: (own: string) => set({ own }),
  started: (session: Session) => set({ session, ended: null }),
  signedIn: (session: Session) => set({ session: { ...state.session, ...session, signed_in: true }, ended: null }),
  /** The session ended (a 401, the push's signed-out line, a sign-out): the sign-in shows with the stack's words and
   *  scenario (`said`), or a sign-out's, over whatever was on the page. Gives the words. */
  ended: (said: Record<string, unknown> = {}) => {
    const error = String(said.error || "You are signed out. Sign in with Multica again.");
    set({ session: state.session ? { ...state.session, signed_in: false, person: undefined, token: undefined } : state.session,
      ended: { error, scenario: String(said.scenario || "signed_out") } });
    return error;
  },
};

export function useSession(): State {
  return useSyncExternalStore(sessionStore.subscribe, sessionStore.get, sessionStore.get);
}

/** The token every call sends as X-Mand-Token: the session's own on the stack, mand admin's own on this machine. */
export function callToken(): string {
  const { session, own } = state;
  return session?.mode === "team" ? session.token || "" : own;
}

/** The words a rules file's schema gives the values at a place in it (its `x-words` in /api/session, cli/admin.py
 *  `rule_words`): a hold's (`holds.[]`), a fact's, a selection table's title and what it decides. {} before the session. */
export const ruleWords = <T = string>(file: string, at: string) => (state.session?.rule_words?.[file]?.[at] || {}) as Record<string, T>;

/** Whether the page is the stack's (a team's), not `mand admin` on this machine. */
export const useTeam = () => useSession().session?.mode === "team";

export const signedIn = (s: State) => s.session?.mode === "local" || !!s.session?.signed_in;
