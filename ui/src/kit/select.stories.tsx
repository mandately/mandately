import type { Meta, StoryObj } from "@storybook/react-vite";
import { NativeSelect } from "./controls";
import { State, States } from "./story-states";

const PICKS = [["daily", "Every day"], ["weekly", "Every week"], ["never", "Never"]] as const;
const meta: Meta<typeof NativeSelect> = { title: "Kit/Native select", component: NativeSelect,
  args: { "aria-label": "How often", options: PICKS, defaultValue: "weekly" } };
export default meta;
export const Editable: StoryObj<typeof NativeSelect> = {};
export const AllStates: StoryObj<typeof NativeSelect> = {
  render: () => (
    <States>
      <State name="normal"><NativeSelect aria-label="Normal" options={PICKS} defaultValue="weekly" /></State>
      <State name="hover"><NativeSelect aria-label="Hover" options={PICKS} defaultValue="weekly" data-demo="hover" /></State>
      <State name="focus"><NativeSelect aria-label="Focus" options={PICKS} defaultValue="weekly" data-demo="focus" /></State>
      <State name="read-only"><NativeSelect aria-label="Read-only" options={PICKS} value="weekly" readOnly /></State>
      <State name="off"><NativeSelect aria-label="Off" options={PICKS} value="weekly" disabled /></State>
      <State name="error"><NativeSelect aria-label="Error" options={PICKS} defaultValue="never" invalid /></State>
      <State name="empty"><NativeSelect aria-label="Empty" options={[["", "Nothing to choose yet"]]} value="" disabled /></State>
    </States>
  ),
};
