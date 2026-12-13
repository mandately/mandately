import type { Meta, StoryObj } from "@storybook/react-vite";
import { InlineConfirm } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof InlineConfirm> = { title: "Kit/Inline confirm", component: InlineConfirm,
  args: { question: "Hold WX-3 until a later word?", yes: "Hold it" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Asking: StoryObj<typeof InlineConfirm> = {};
// The kit's page (/kit/states) draws this row.
export const INLINE_CONFIRM_ROWS: Sample[] = [
  ["Inline confirm", [
    ["asking", <InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" />],
    ["loading", <InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" sending />],
    ["error", <InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" refused="The board refused the word: WX-3 is closed." />],
  ]],
];
export const AllStates: StoryObj<typeof InlineConfirm> = { render: drawn(INLINE_CONFIRM_ROWS) };
