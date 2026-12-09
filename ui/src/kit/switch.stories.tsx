import type { Meta, StoryObj } from "@storybook/react-vite";
import { Switch } from "./controls";
import { State, States } from "./story-states";

const meta: Meta<typeof Switch> = { title: "Kit/Switch", component: Switch, args: { on: true, label: "On" } };
export default meta;
export const On: StoryObj<typeof Switch> = {};
export const AllStates: StoryObj<typeof Switch> = {
  render: () => (
    <States>
      <State name="normal"><div className="flex gap-gap"><Switch on={false} label="Off" /><Switch on label="On" /></div></State>
      <State name="hover"><div className="flex gap-gap"><Switch on={false} label="Off hover" data-demo="hover" /><Switch on label="On hover" data-demo="hover" /></div></State>
      <State name="focus"><Switch on label="On focus" data-demo="focus" /></State>
      <State name="read-only"><div className="flex gap-gap"><Switch on={false} label="Off read-only" readOnly /><Switch on label="On read-only" readOnly /></div></State>
      <State name="off"><div className="flex gap-gap"><Switch on={false} label="Off off" disabled /><Switch on label="On off" disabled /></div></State>
    </States>
  ),
};
