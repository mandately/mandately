import type { Meta, StoryObj } from "@storybook/react-vite";
import { Segmented } from "./controls";
import { State, States } from "./story-states";

const OPTIONS = [["one", "One"], ["two", "Two"], ["three", "Three"]] as const;
const meta: Meta<typeof Segmented> = { title: "Kit/Radio group", component: Segmented,
  args: { label: "Count", options: OPTIONS, value: "two" } };
export default meta;
export const Chosen: StoryObj<typeof Segmented> = {};
export const AllStates: StoryObj<typeof Segmented> = {
  render: () => (
    <States>
      <State name="normal"><Segmented label="Normal" options={OPTIONS} value="two" /></State>
      <State name="hover"><Segmented label="Hover" options={OPTIONS} value="two" demo="hover" /></State>
      <State name="focus"><Segmented label="Focus" options={OPTIONS} value="two" demo="focus" /></State>
      <State name="read-only"><Segmented label="Read-only" options={OPTIONS} value="two" readOnly /></State>
      <State name="off"><Segmented label="Off" options={OPTIONS} value="two" disabled /></State>
      <State name="empty"><Segmented label="Empty" options={OPTIONS} value={null} /></State>
      <State name="one option off"><Segmented label="One off" value="two"
        options={[{ value: "one", label: "One" }, { value: "two", label: "Two" }, { value: "three", label: "Three", disabled: true, title: "Not for this state" }]} /></State>
    </States>
  ),
};
