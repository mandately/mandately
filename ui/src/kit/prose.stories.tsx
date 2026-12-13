import type { Meta, StoryObj } from "@storybook/react-vite";
import { Prose } from "./prose";
import { drawn, State, States, type Sample } from "./story-states";

const PROSE_SAMPLE = "## How we review\n\nEach change gets **one** review before it merges. Run `mand ready` first.\n\n- A change that touches `infra/*` waits for the owner.\n- A change of\n  two lines is still reviewed.\n\n1. Read the issue.\n2. Read the diff.\n\n| Class | Who reviews |\n|---|---|\n| C | a person |\n| D | an agent |\n\n```\nmand review WX-3\n```\n\nRead [the guide](https://mandately.dev/agents-and-automation/).";
const meta: Meta<typeof Prose> = { title: "Kit/Prose", component: Prose, args: { text: PROSE_SAMPLE }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Markdown: StoryObj<typeof Prose> = {};
// The kit's page (/kit/states) draws this row.
export const PROSE_ROWS: Sample[] = [
  ["Prose (Markdown as elements)", [
    ["markdown", <Prose text={PROSE_SAMPLE} />],
    ["one line", <Prose text="Builds what an issue asks." />],
  ]],
];
export const AllStates: StoryObj<typeof Prose> = { render: drawn(PROSE_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Prose> = {
  render: () => <States><State name="a long word"><Prose text="packs/default/roles/reviewers/security-reviewer-of-the-payments-service-and-its-migrations.md" /></State></States>,
};
