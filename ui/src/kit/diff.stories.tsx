import type { Meta, StoryObj } from "@storybook/react-vite";
import { Diff, Empty } from "./parts";
import { drawn, type Sample } from "./story-states";

const DIFF = ["@@ -3,3 +3,3 @@", " timeouts:", "-  review: 48", "+  review: 24", "   build: 8"];
const meta: Meta<typeof Diff> = { title: "Kit/Diff", component: Diff, args: { lines: DIFF }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws this row: a hunk; a file's whole diff, its `---` and `+++` headers and the hunk's
// `@@` drawn as headers, an empty line keeping its height; no change.
export const DIFF_ROWS: Sample[] = [
  ["Diff", [
    ["normal", <Diff lines={DIFF} />],
    ["headers and an empty line", <Diff lines={["--- a/.mandately/ship.yml", "+++ b/.mandately/ship.yml", "@@ -1,4 +1,4 @@", " timeouts:", "", "-  review: 48", "+  review: 24"]} />],
    ["empty", <Empty>No change.</Empty>],
  ]],
];
export const AllStates: StoryObj<typeof Diff> = { render: drawn(DIFF_ROWS) };
/** With `wrap`, a long line wraps in its box (a setting's change, a role's text) instead of scrolling. */
export const Wrapped: StoryObj<typeof Diff> = {
  args: { wrap: true, lines: ["@@ -1,1 +1,1 @@", "-does: Reviews each pull request against the plan and the standards, and asks for changes once.",
    "+does: Reviews each pull request against the plan, the standards and the owner's paths, and asks for changes at most twice."] },
};
