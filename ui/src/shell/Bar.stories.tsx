import type { Meta, StoryObj } from "@storybook/react-vite";
import { drawn, type Sample } from "@/kit/story-states";
import { SAY } from "@/kit/word.stories";
import { StatePill } from "./Bar";

const meta: Meta<typeof StatePill> = { title: "Shell/The rules' state", component: StatePill, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws this row.
export const STATE_PILL_ROWS: Sample[] = [
  ["The rules' state", [
    ["rules on", <StatePill watch={{ state: "on", badge: "Rules on", sub: "the watch read the board just now" }} states={[]} />],
    ["a hold, with Release", <StatePill watch={{ state: "hold", badge: "Hold · new work waits", control: "WX-1",
      hold: { by: "Ann Smith", at: "2026-11-26T14:05:00Z" } }} states={[]} say={SAY} />],
  ]],
];
export const AllStates: StoryObj<typeof StatePill> = { render: drawn(STATE_PILL_ROWS) };
