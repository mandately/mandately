import type { Meta, StoryObj } from "@storybook/react-vite";
import { drawn, type Sample } from "@/kit/story-states";
import { FirstRunNote } from "./FirstRun";

const meta: Meta<typeof FirstRunNote> = { title: "Shell/The first run's note", component: FirstRunNote, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
const RULE = "cli/ready.py `check`, by the setup check (`mand ready`)";
// The kit's page (/kit/states) draws this row.
export const FIRST_RUN_ROWS: Sample[] = [
  ["The first run's note (the shell's)", [
    ["a piece missing", <FirstRunNote view="area:upgrade" home="Integrations" onOpen={() => {}}
      fills="Read from your ledger and your rules now. A new version shows here what it changes once you install it."
      missing={{ key: "protection", says: "First missing: branch protection.", fix: "On your stack's page, an owner opens Integrations, Merge check, and requires it on main.", command: null, rule: RULE }} />],
    ["a command to run", <FirstRunNote view="area:files" home="Integrations" onOpen={() => {}}
      fills="Every rules file shows now, as merged on main. Each file's versions fill as you merge changes to it."
      missing={{ key: "wake", says: "First missing: the wake hook.", fix: "To add it now, run mand wake install as the user that runs the daemon.", command: "mand wake install", rule: RULE }} />],
    ["nothing missing", <FirstRunNote view="area:you" fills="Your settings are yours from your first sign-in. Asks reach you once your rules are on, after the watch week." />],
  ]],
];
export const AllStates: StoryObj<typeof FirstRunNote> = { render: drawn(FIRST_RUN_ROWS) };
