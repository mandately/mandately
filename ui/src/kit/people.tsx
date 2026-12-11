// People and agents as every screen names them, and a control a person may not use. Today's shell.js `who`, `mayNot`
// and `readOnlySays`, their words and hooks kept (`data-is`, `data-online`, `.who-n`, `.sr`, `data-may-not`,
// `data-may-who`, `data-read-only`). An issue's key is parts.tsx `IssueRef`.
import * as React from "react";
import { cn } from "@/lib/cn";
import { READ_ONLY, useRights } from "@/lib/rights";
import { orList } from "@/lib/words";
import { Button } from "./controls";
import { Hint, Row, Said, type Hooks } from "./parts";

export { IssueRef } from "./parts";


/** "AS" for Ann Smith, "AW" for ann@wexby.test: the first letters of the first two parts (shell.js `initialsOf`). */
export const initialsOf = (name: string) => String(name || "?").split(/[\s@._-]+/).filter(Boolean).slice(0, 2)
  .map((p) => p[0].toUpperCase()).join("") || "?";

/** A person is a circle, an agent a square with its online dot: told apart by shape, never by colour. The dot of an
 *  agent online is filled, offline a ring, and each says it in words to a screen reader. `mark` draws the shape alone,
 *  its name in its label; `sub` is the line under the name; `id` the account or people.yml id the name stands for, kept
 *  as the name's title where it differs (STK-4017). */
export function Who({ name, kind = "person", sub, online = null, mark = false, id = null, className }: {
  name: string; kind?: "person" | "agent"; sub?: React.ReactNode; online?: boolean | null; mark?: boolean;
  id?: string | null; className?: string;
}) {
  const agent = kind === "agent";
  const state = agent && online !== null ? (online ? ", online" : ", offline") : "";
  const hooks = { "data-is": kind, ...(online !== null ? { "data-online": String(online) } : {}) };
  const shape = (
    <span aria-hidden="true" className={cn("avatar relative inline-grid size-control shrink-0 place-items-center border border-solid border-border bg-page text-label font-semibold text-text",
      agent ? "agent rounded-control" : "rounded-full")}>
      {initialsOf(name)}
      {agent && online !== null ? (
        <i className={cn("on-dot absolute -right-nudge -bottom-nudge size-gap rounded-full border border-solid",
          online ? "on border-card bg-accent" : "border-muted bg-card")} />
      ) : null}
    </span>
  );
  if (mark) {
    return <span role="img" aria-label={`${name}, ${agent ? "an agent" : "a person"}${state}`}
      className={cn("who-is inline-flex items-center", className)} {...hooks}>{shape}</span>;
  }
  const under = sub || state.slice(2);
  return (
    <span className={cn("who-is inline-flex min-w-0 items-center gap-gap", className)} {...hooks}>
      {shape}
      <span className="who-t grid min-w-0">
        <span className="who-n min-w-0 truncate" {...(id && id !== name ? { title: id, "data-id": id } : {})}>{name}</span>
        {under ? <Hint as="span">{under}</Hint> : null}
      </span>
      <span className="sr sr-only">{agent ? `An agent${state}.` : "A person."}</span>
    </span>
  );
}

/** A control the person may not use: drawn, switched off, naming who may and the rule that says so. `what` says the
 *  act ("say release", "open the pull request"); `says(names)`, where given, says it in a screen's own words; `who`,
 *  where given, the people a screen's own read names (a box's person and its holders) in place of the right's. */
export function MayNot({ label, right, what = "use it", says, who, tone = "quiet", className, ...rest }: Hooks & {
  label: React.ReactNode; right?: string | null; what?: string; says?: (names: string[]) => string; who?: string[];
  tone?: "quiet" | "primary"; className?: string;
}) {
  const held = useRights().holders(right);
  const r = who ? { ...held, who } : held;
  const id = `may-${React.useId().replace(/[^A-Za-z0-9_-]+/g, "")}`;
  const line = says ? says(r.who) : r.who.length ? `Only ${orList(r.who)} may ${what}, as ${r.rule} says.`
    : `Nobody may ${what} yet: ${r.rule} names nobody.`;
  return (
    <span className={cn("may-not inline-flex flex-wrap items-center gap-gap", className)}
      data-may-not={right === null || right === undefined ? "anyone" : right} {...rest}>
      <Button tone={tone} disabled aria-describedby={id}>{label}</Button>
      <span className="may-who inline-flex min-w-0 flex-wrap items-center gap-inline">
        {r.who.map((n) => <Who key={n} name={n} mark />)}
        <Hint as="span" id={id} data-may-who=""><Said text={line} /></Hint>
      </span>
    </span>
  );
}

/** The one line a screen says, once, when the person may change nothing on it; nothing for anyone else. */
export function ReadOnlySays({ className }: { className?: string }) {
  if (useRights().may(null)) return null;
  return <p className={cn("hint m-0 text-small text-muted", className)} data-read-only="">{READ_ONLY}</p>;
}

/** Whose word a rule names, on one line: each person's circle and the agent's square, then what it says (`says`, else the
 *  rule's own words). */
export const WhoLine = ({ w, says, ...rest }: Hooks & { w: { people: string[]; agent: string | null; says: string }; says?: string }) => (
  <Row className="fp-who-l gap-inline" {...rest}>
    {w.people.map((n) => <Who key={n} name={n} mark />)}{w.agent ? <Who name={w.agent} kind="agent" mark /> : null}
    <Hint as="span">{says ?? w.says}</Hint>
  </Row>
);
