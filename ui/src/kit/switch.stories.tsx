import type { Meta, StoryObj } from "@storybook/react-vite";
import { Switch } from "./controls";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Switch> = { title: "Kit/Switch", component: Switch, args: { on: true, label: "On" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const On: StoryObj<typeof Switch> = {};
// The kit's page (/kit/states) draws this row.
export const SWITCH_ROWS: Sample[] = [
  ["Switch", [
    ["normal", <div className="flex gap-gap"><Switch on={false} label="Off sample" /><Switch on label="On sample" /></div>],
    ["hover", <div className="flex gap-gap"><Switch on={false} label="Off hover" data-demo="hover" /><Switch on label="On hover" data-demo="hover" /></div>],
    ["focus", <Switch on label="On focus" data-demo="focus" />],
    ["read-only", <div className="flex gap-gap"><Switch on={false} label="Off read-only" readOnly /><Switch on label="On read-only" readOnly /></div>],
    ["off", <div className="flex gap-gap"><Switch on={false} label="Off off" disabled /><Switch on label="On off" disabled /></div>],
  ]],
];
export const AllStates: StoryObj<typeof Switch> = { render: drawn(SWITCH_ROWS) };
