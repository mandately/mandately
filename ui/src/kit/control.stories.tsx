import type { Meta, StoryObj } from "@storybook/react-vite";
import { MakeControl } from "./control";
import { State, States } from "./story-states";

const made = () => new Promise((ok) => setTimeout(ok, 400));
const refused = () => new Promise((_, no) => setTimeout(() => no(new Error("Your board refused the new issue: the token may not file issues.")), 400));
const meta: Meta<typeof MakeControl> = { title: "Kit/Make the control issue", component: MakeControl, args: { make: made } };
export default meta;
export const Normal: StoryObj<typeof MakeControl> = {};
export const AllStates: StoryObj<typeof MakeControl> = {
  render: () => (
    <States>
      <State name="normal"><MakeControl make={made} /></State>
      <State name="refused on yes"><MakeControl make={refused} /></State>
    </States>
  ),
};
