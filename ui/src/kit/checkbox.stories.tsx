import type { Meta, StoryObj } from "@storybook/react-vite";
import { Checkbox } from "./controls";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Checkbox> = { title: "Kit/Checkbox", component: Checkbox, args: { label: "Ticked", defaultChecked: true },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Editable: StoryObj<typeof Checkbox> = {};
// The kit's page (/kit/states) draws this row.
export const CHECKBOX_ROWS: Sample[] = [
  ["Checkbox (native)", [
    ["normal", <><Checkbox label="Unticked" /><Checkbox label="Ticked" defaultChecked /></>],
    ["hover", <><Checkbox label="Unticked" data-demo="hover" /><Checkbox label="Ticked" defaultChecked data-demo="hover" /></>],
    ["focus", <Checkbox label="Ticked" defaultChecked data-demo="focus" />],
    ["read-only", <><Checkbox label="Unticked" readOnly checked={false} /><Checkbox label="Ticked" readOnly checked /></>],
    ["off", <><Checkbox label="Unticked" disabled /><Checkbox label="Ticked" disabled defaultChecked /></>],
    ["error", <Checkbox label="Needed" invalid />],
  ]],
];
export const AllStates: StoryObj<typeof Checkbox> = { render: drawn(CHECKBOX_ROWS) };
