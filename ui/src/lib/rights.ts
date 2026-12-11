// What the signed-in person may do, from /api/session (shell.js `mayUse`, `rightOf`, `startsChange`): one answer for
// every control. `right` is a people.yml right (`release`, `go`, `ship`, `owner`, a role the team adds), or null for
// anyone people.yml names (`hold`). On mand admin with no stack nobody signs in, and every control is drawn as it is.
import * as React from "react";
import { useSession, type Session } from "./session";

/** The one line a screen says when the person may change nothing (shell.js `READ_ONLY`). */
export const READ_ONLY = "You hold no right in people.yml, so this page is read-only for you.";

export type Holders = { who: string[]; rule: string };
export type Rights = {
  /** signed in on the stack (or a laptop pointed at it): rights apply */
  team: boolean;
  /** whether the person may use `right`; `may(null)` is whether they may change anything at all */
  may: (right?: string | null) => boolean;
  /** the right a word needs (`capacity Builder 2` reads `capacity`), from /api/session `words` */
  rightOf: (word: string) => string | undefined;
  /** who may give `right`, and the rule that says so (core/names.py `holders`) */
  holders: (right?: string | null) => Holders;
  /** the props of a control that starts a change (`data-starts-change`, read by the headless check's No right
   *  scenario): switched off for a person who may change nothing, or when `off` says so */
  starts: (off?: boolean) => { "data-starts-change": ""; disabled: boolean };
};

export function rightsOf(session: Session | null): Rights {
  const team = session?.mode === "team";
  const me = session?.person;
  const may = (right?: string | null) => {
    if (!team) return true;
    if (!me) return false;
    if (me.owner) return right !== "session";
    if (right === null || right === undefined || right === "anyone") return !me.read_only;
    return (me.rights || []).includes(right);
  };
  return {
    team,
    may,
    rightOf: (word) => (team ? session?.words?.[String(word).split(" ")[0]]?.right : undefined),
    holders: (right) => session?.rights?.[right === null || right === undefined ? "anyone" : right]
      || { who: [], rule: "people.yml" },
    starts: (off = false) => ({ "data-starts-change": "", disabled: off || !may(null) }),
  };
}

/** A session the parts below it read in place of the signed-in one: the kit's states page and stories draw a person
 *  with rights, and one without, with no stack behind them. */
export const SampleSession = React.createContext<Session | null>(null);

/** The session the parts read: a sample's where one is given, else the signed-in one. */
export function useShownSession(): Session | null {
  const sample = React.useContext(SampleSession);
  const { session } = useSession();
  return sample || session;
}

export function useRights(): Rights {
  const session = useShownSession();
  return React.useMemo(() => rightsOf(session), [session]);
}
