// The stories' frame: each state of a part under its name, wrapping to one column at a phone's width.
import * as React from "react";
import type { Session } from "@/lib/session";
import { Label } from "./parts";

export function States({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-1 gap-card wide:grid-cols-3">{children}</div>;
}

export function State({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 content-start gap-inline" data-state-cell={name}>
      <Label>{name}</Label>
      {children}
    </div>
  );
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
