import type { Meta, StoryObj } from "@storybook/react-vite";
import { Prose } from "./prose";
import { State, States } from "./story-states";

const PROSE_SAMPLE = "## How we review\n\nEach change gets **one** review before it merges. Run `mand ready` first.\n\n- A change that touches `infra/*` waits for the owner.\n- A change of\n  two lines is still reviewed.\n\n1. Read the issue.\n2. Read the diff.\n\n| Class | Who reviews |\n|---|---|\n| C | a person |\n| D | an agent |\n\n```\nmand review WX-3\n```\n\nRead [the guide](https://mandately.dev/agents-and-automation/).";
const meta: Meta<typeof Prose> = { title: "Kit/Prose", component: Prose, args: { text: PROSE_SAMPLE } };
export default meta;
export const Markdown: StoryObj<typeof Prose> = {};
export const AllStates: StoryObj<typeof Prose> = {
  render: () => (
    <States>
      <State name="markdown"><Prose text={PROSE_SAMPLE} /></State>
      <State name="one line"><Prose text="Builds what an issue asks." /></State>
      <State name="a long word"><Prose text="packs/default/roles/reviewers/security-reviewer-of-the-payments-service-and-its-migrations.md" /></State>
    </States>
  ),
};
