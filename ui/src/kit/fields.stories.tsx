import type { Meta, StoryObj } from "@storybook/react-vite";
import { Field, Input, NumberInput, Textarea } from "./controls";
import { Skeleton } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Input> = { title: "Kit/Text field", component: Input, args: { "aria-label": "Name", defaultValue: "builder" } };
export default meta;
export const Editable: StoryObj<typeof Input> = {};
export const AllStates: StoryObj<typeof Input> = {
  render: () => (
    <States>
      <State name="normal"><Input aria-label="Normal" placeholder="builder" /></State>
      <State name="hover"><Input aria-label="Hover" defaultValue="builder" data-demo="hover" /></State>
      <State name="focus"><Input aria-label="Focus" defaultValue="builder" data-demo="focus" /></State>
      <State name="read-only"><Input aria-label="Read-only" value="builder" readOnly /></State>
      <State name="off"><Input aria-label="Off" value="builder" disabled /></State>
      <State name="error"><Field label="Name" problem="A name holds letters, digits and dashes."><Input defaultValue="two words" /></Field></State>
      <State name="loading"><Skeleton className="w-full" /></State>
      <State name="number"><NumberInput aria-label="Hours" unit="hours" defaultValue="8" /></State>
      <State name="long text"><Textarea aria-label="Notes" rows={3} defaultValue={"one line\nanother line"} /></State>
    </States>
  ),
};
