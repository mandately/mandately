import type { Meta, StoryObj } from "@storybook/react-vite";
import { FilePr } from "./pull-request";
import { State, States } from "./story-states";

const E = { path: "lifecycle.yml", hash: "0" };
const meta: Meta<typeof FilePr> = { title: "Kit/Open as a pull request", component: FilePr,
  args: { entry: () => E, what: "lifecycle.yml timeouts.review", ready: true, done: () => {} } };
export default meta;
export const Ready: StoryObj<typeof FilePr> = {};
export const AllStates: StoryObj<typeof FilePr> = {
  render: () => (
    <States>
      <State name="normal"><FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready done={() => {}} /></State>
      <State name="empty"><FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready={false} empty="Change the value until the check passes." done={() => {}} /></State>
      <State name="asking"><FilePr entry={() => E} what="lifecycle.yml timeouts.review" ready asked={E} done={() => {}} /></State>
    </States>
  ),
};
