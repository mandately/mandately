// The stories' frame: each state of a part under its name, wrapping to one column at a phone's width. A part's samples
// are written once, in its story, as `Sample`s: its story draws them, and so does the kit's page (/kit/states,
// kit-pages/States.tsx), each row a card of that page.
import * as React from "react";
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import type { Session } from "@/lib/session";
import { Card, Label } from "./parts";

export function States({ children, four = false }: { children: React.ReactNode; four?: boolean }) {
  return <div className={`grid grid-cols-1 gap-card ${four ? "wide:grid-cols-4" : "wide:grid-cols-3"}`}>{children}</div>;
}

export function State({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 content-start gap-inline" data-state-cell={name}>
      <Label>{name}</Label>
      {children}
    </div>
  );
}

/** A card of the kit's page, `data-kit-row` its name for the tests, its title over what it draws. */
export function KitRow({ name, title = name, children }: { name: string; title?: string | null; children: React.ReactNode }) {
  return <Card data-kit-row={name}>{title === null ? null : <h3 className="m-0 text-subheading">{title}</h3>}{children}</Card>;
}

/** A part's sample: a row, its name and its states (each a state's name and what it draws), or a card drawn as it is. */
export type Sample = [name: string, states: [state: string, drawn: React.ReactNode][]] | React.ReactElement;

/** Samples as the kit's page and the stories draw them: each row a card of its states, each card as it is. */
export function Samples({ of }: { of: Sample[] }) {
  return of.map((s, i) => Array.isArray(s)
    ? <KitRow key={s[0]} name={s[0]}><States four>{s[1].map(([n, d]) => <State key={n} name={n}>{d}</State>)}</States></KitRow>
    : <React.Fragment key={i}>{s}</React.Fragment>);
}

/** A story's render of samples, in a router of its own. */
export const drawn = (...of: Sample[][]) => () => <InRouter><div className="grid gap-stack"><Samples of={of.flat()} /></div></InRouter>;

// --- a router, for the parts that link to an address of the app (AppLink, SectionLinks) -------------------------
const Kids = React.createContext<React.ReactNode>(null);
const Drawn = () => <>{React.useContext(Kids)}</>;
/** A story's own router, its address in memory: the kit's links move it as the app's router does. */
export function InRouter({ children }: { children: React.ReactNode }) {
  const [router] = React.useState(() => createRouter({ routeTree: createRootRoute({ component: Drawn }),
    history: createMemoryHistory({ initialEntries: ["/kit/states"] }) }));
  return <Kids.Provider value={children}><RouterProvider router={router as never} /></Kids.Provider>;
}

// --- sample people, for the parts that read who is signed in (lib/rights.ts `SampleSession`) -----------------------
const HOLDERS = {
  owner: { who: ["Ann Smith"], rule: "people.yml `owner`" },
  anyone: { who: ["Ann Smith", "Bo Lind", "Cara Diaz"], rule: "people.yml: anyone it names" },
  release: { who: ["Ann Smith", "Bo Lind"], rule: "people.yml `roles.release`" },
  ship: { who: ["Bo Lind"], rule: "people.yml `roles.ship`" },
  go: { who: [], rule: "people.yml `roles.go`" },
};
/** Bo, who may release and ship, on a stack whose board links each issue. */
export const AS_BO: Session = {
  mode: "team", signed_in: true, workspace: "wexby", issue_link: "https://board.wexby.test/issues/{ref}",
  person: { id: "bo@wexby.test", name: "Bo Lind", owner: false, rights: ["release", "ship"], read_only: false,
    said: "release, ship", summary: "release, ship" },
  rights: HOLDERS, words: { release: { right: "release", rule: "people.yml `roles.release`" } },
  rules_docs: { "people.yml": "https://mandately.dev/reference/rules/people",
    "classes.yml": "https://mandately.dev/reference/rules/classes",
    "lifecycle.yml": "https://mandately.dev/reference/rules/lifecycle",
    "roles/<role>.md": "https://mandately.dev/agents-and-automation/roles/#a-role-s-file",
    "skills/<name>/SKILL.md": "https://mandately.dev/agents-and-automation/skills#your-team-s-skills" },
};
/** Cara, whom people.yml names with no right: the page is read-only for her. */
export const AS_CARA: Session = {
  ...AS_BO, issue_link: null,
  person: { id: "cara@wexby.test", name: "Cara Diaz", owner: false, rights: [], read_only: true, said: "no right",
    summary: "no right" },
};
