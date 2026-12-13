import type { Meta, StoryObj } from "@storybook/react-vite";
import { FilePr } from "./pull-request";
import { drawn, type Sample } from "./story-states";

const E = { path: "lifecycle.yml", hash: "0" };
const meta: Meta<typeof FilePr> = { title: "Kit/Open as a pull request", component: FilePr,
  args: { entry: () => E, what: "lifecycle.yml timeouts.review", ready: true, done: () => {} }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Ready: StoryObj<typeof FilePr> = {};
// The kit's page (/kit/states) draws this row.
export const FILE_PR_ROWS: Sample[] = [
  ["Open as a pull request", [
    ["normal", <FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready done={() => {}} />],
    ["empty", <FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready={false} empty="Change the value until the check passes." done={() => {}} />],
    ["asking", <FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready asked={E} done={() => {}} />],
  ]],
];
export const AllStates: StoryObj<typeof FilePr> = { render: drawn(FILE_PR_ROWS) };
