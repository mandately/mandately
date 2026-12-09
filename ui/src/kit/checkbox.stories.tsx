import type { Meta, StoryObj } from "@storybook/react-vite";
import { Checkbox } from "./controls";
import { State, States } from "./story-states";

const meta: Meta<typeof Checkbox> = { title: "Kit/Checkbox", component: Checkbox, args: { label: "Ticked", defaultChecked: true } };
export default meta;
export const Editable: StoryObj<typeof Checkbox> = {};
export const AllStates: StoryObj<typeof Checkbox> = {
  render: () => (
    <States>
      <State name="normal"><Checkbox label="Unticked" /><Checkbox label="Ticked" defaultChecked /></State>
      <State name="hover"><Checkbox label="Unticked" data-demo="hover" /></State>
      <State name="focus"><Checkbox label="Ticked" defaultChecked data-demo="focus" /></State>
      <State name="read-only"><Checkbox label="Unticked" readOnly checked={false} /><Checkbox label="Ticked" readOnly checked /></State>
      <State name="off"><Checkbox label="Unticked" disabled /><Checkbox label="Ticked" disabled defaultChecked /></State>
      <State name="error"><Checkbox label="Needed" invalid /></State>
    </States>
  ),
};
