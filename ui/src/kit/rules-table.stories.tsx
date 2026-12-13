import type { Meta, StoryObj } from "@storybook/react-vite";
import { RuleRef } from "./parts";
import { RulesTable } from "./setting-fields";
import { drawn, State, States, type Sample } from "./story-states";

/** The merge check's rows as the page shows them (flows.js `OWN.merge`, shortened), and a trigger's rows. */
const OWN_ROWS: { when: string[]; then: string; why: string; locked: true }[] = [
  { when: ["a path outside the issue's consent"], then: "fails", why: "Checked before any word is read.", locked: true },
  { when: ["someone said hold"], then: "waits: on hold", why: "It merges after a go or a release.", locked: true },
  { when: [], then: "its class's word, under Whose word, by class", why: "A go counts only from a person, after the latest commit.", locked: true },
];
const TRIGGER_ROWS = [
  { when: ["incident", "severity=sev1"], then: "raise", why: "A sev1 incident raises the shift." },
  { when: ["not incident"], then: "none", why: "Anything else raises nothing." },
];

const meta: Meta<typeof RulesTable> = { title: "Kit/Rules, read-only", component: RulesTable,
  args: { caption: "The merge check", numbered: true, rows: OWN_ROWS }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Locked: StoryObj<typeof RulesTable> = {};
// The kit's page (/kit/states) draws this row.
export const RULES_TABLE_ROWS: Sample[] = [
  ["When / then / why, read-only", [
    ["locked, numbered", <RulesTable caption="Sample merge check" numbered rows={OWN_ROWS} />],
    ["each row's rule", <RulesTable caption="Sample trigger rows" locks={false}
      rows={TRIGGER_ROWS.map((r, i) => ({ ...r, under: <RuleRef rule={{ file: "shift.yml", key: `triggers.sev1.rows[${i}]` }} /> }))} />],
    ["stacked on a phone", <RulesTable caption="Sample trigger rows, stacked" locks={false} stack rows={TRIGGER_ROWS} />],
  ]],
];
export const AllStates: StoryObj<typeof RulesTable> = { render: drawn(RULES_TABLE_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof RulesTable> = {
  render: () => <States><State name="empty"><RulesTable caption="No rows" rows={[]} /></State></States>,
};
