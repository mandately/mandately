import type { Meta, StoryObj } from "@storybook/react-vite";
import type * as React from "react";
import { SampleSession } from "@/lib/rights";
import { LinkCard } from "./link-card";
import { FileLink } from "./link";
import { RuleRef } from "./parts";
import { AS_BO, drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof RuleRef> = { title: "Kit/The rule that decides it", component: RuleRef,
  args: { rule: { file: "classes.yml", key: "classes.C.merge" } }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Rule: StoryObj<typeof RuleRef> = {};
// A part as Bo, who may release and ship, sees it.
const asBo = (part: React.ReactNode) => <SampleSession.Provider value={AS_BO}>{part}</SampleSession.Provider>;
// The kit's page (/kit/states) draws this row. A rules file links its docs page after its name (DocsLink, row 2.118):
// the sample session's `rules_docs`.
export const RULE_REF_ROWS: Sample[] = [
  ["The rule that decides it", ([
    ["normal", <RuleRef rule={{ file: "classes.yml", key: "classes.C.merge" }} />],
    ["with its definition", <RuleRef rule={{ file: "core/metrics.py", key: "release_to_done_median_h" }} said="median hours from release to done" />],
    ["with a why", <RuleRef rule={{ file: "roles/builder.md", key: "capacity" }} sep=": " said="2 of 2 slots taken" />],
    ["with its name", <RuleRef rule={{ file: "people.yml", key: "roles.release" }} name="command.release" />],
    ["a long path", <RuleRef as="p" rule={{ file: ".mandately/roles/reviewers/security-reviewer.md", key: "front.capacity" }} />],
    ["a skill", <RuleRef rule={{ file: "skills/review/SKILL.md", key: "name" }} />],
    ["no docs page", <RuleRef rule={{ file: "standards.yml", key: "rows" }} />],
    ["inside a link", <LinkCard to="/inbox" data-kit-docs-inside=""><RuleRef rule={{ file: "people.yml", key: "roles.release" }} /></LinkCard>],
    ["inside a button", <button type="button" data-kit-docs-button=""><RuleRef rule={{ file: "lifecycle.yml", key: "asks" }} /></button>],
    ["a file in Files", <FileLink path="people.yml">people.yml</FileLink>],
  ] as const).map(([state, part]) => [state, asBo(part)])],
];
export const AllStates: StoryObj<typeof RuleRef> = { render: drawn(RULE_REF_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof RuleRef> = { render: () => <States><State name="no rule"><RuleRef rule={null} /></State></States> };
