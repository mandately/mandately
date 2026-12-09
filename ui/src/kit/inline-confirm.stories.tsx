import type { Meta, StoryObj } from "@storybook/react-vite";
import { InlineConfirm } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof InlineConfirm> = { title: "Kit/Inline confirm", component: InlineConfirm,
  args: { question: "Hold WX-3 until a later word?", yes: "Hold it" } };
export default meta;
export const Asking: StoryObj<typeof InlineConfirm> = {};
export const AllStates: StoryObj<typeof InlineConfirm> = {
  render: () => (
    <States>
      <State name="asking"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" /></State>
      <State name="loading"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" sending /></State>
      <State name="error"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" refused="The board refused the word: WX-3 is closed." /></State>
    </States>
  ),
};
