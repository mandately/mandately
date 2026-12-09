import type { Meta, StoryObj } from "@storybook/react-vite";
import { Diff } from "./parts";

const meta: Meta<typeof Diff> = { title: "Kit/Diff", component: Diff,
  args: { lines: ["@@ -3,3 +3,3 @@", " timeouts:", "-  review: 48", "+  review: 24", "   build: 8"] } };
export default meta;
export const AllStates: StoryObj<typeof Diff> = {};
/** A file's whole diff: its `---` and `+++` headers and the hunk's `@@` are headers, an empty line keeps its height. */
export const HeadersAndAnEmptyLine: StoryObj<typeof Diff> = {
  args: { lines: ["--- a/.mandately/ship.yml", "+++ b/.mandately/ship.yml", "@@ -1,4 +1,4 @@", " timeouts:", "", "-  review: 48", "+  review: 24"] },
};
/** With `wrap`, a long line wraps in its box (a setting's change, a role's text) instead of scrolling. */
export const Wrapped: StoryObj<typeof Diff> = {
  args: { wrap: true, lines: ["@@ -1,1 +1,1 @@", "-does: Reviews each pull request against the plan and the standards, and asks for changes once.",
    "+does: Reviews each pull request against the plan, the standards and the owner's paths, and asks for changes at most twice."] },
};
