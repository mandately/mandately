import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { MakeControl } from "./control";
import { AS_CARA, drawn, type Sample } from "./story-states";

const made = () => new Promise((ok) => setTimeout(ok, 400));
const refused = () => new Promise((_, no) => setTimeout(() => no(new Error("Your board refused the new issue: the token may not file issues.")), 400));
const meta: Meta<typeof MakeControl> = { title: "Kit/Make the control issue", component: MakeControl, args: { make: made },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Normal: StoryObj<typeof MakeControl> = {};
// The kit's page (/kit/states) draws this row.
export const CONTROL_ROWS: Sample[] = [
  ["Make the control issue", [
    ["normal", <MakeControl make={made} />],
    ["error on yes", <MakeControl make={refused} />],
    ["may not", <SampleSession.Provider value={AS_CARA}><MakeControl /></SampleSession.Provider>],
  ]],
];
export const AllStates: StoryObj<typeof MakeControl> = { render: drawn(CONTROL_ROWS) };
