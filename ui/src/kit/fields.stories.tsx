import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Field, Input, NumberInput, Textarea } from "./controls";
import { Skeleton } from "./parts";
import { drawn, type Sample } from "./story-states";

const meta: Meta<typeof Input> = { title: "Kit/Text field", component: Input, args: { "aria-label": "Name", defaultValue: "builder" },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Editable: StoryObj<typeof Input> = {};

function Filled() {
  const [text, setText] = React.useState("Sample text");
  return <Input aria-label="Filled" value={text} onChange={(e) => setText(e.target.value)} />;
}
const PROBLEM = <Field label="Name" problem="A name holds letters, digits and dashes."><Input defaultValue="two words" /></Field>;
// The kit's page (/kit/states) draws these rows: TEXT_ROWS first among its fields, LABELLED_ROWS last.
export const TEXT_ROWS: Sample[] = [
  ["Text", [
    ["normal", <Input aria-label="Normal" placeholder="builder" />],
    ["filled", <Filled />],
    ["hover", <Input aria-label="Hover" defaultValue="Sample text" data-demo="hover" />],
    ["focus", <Input aria-label="Focus" defaultValue="Sample text" data-demo="focus" />],
    ["read-only", <Input aria-label="Read-only" value="Sample text" readOnly />],
    ["off", <Input aria-label="Off" value="Sample text" disabled />],
    ["error", PROBLEM],
    ["loading", <Skeleton className="w-full" />],
  ]],
  ["Number", [
    ["normal", <NumberInput aria-label="Hours" unit="hours" defaultValue="8" />],
    ["focus", <NumberInput aria-label="Hours focus" unit="hours" defaultValue="8" data-demo="focus" />],
    ["read-only", <NumberInput aria-label="Hours read-only" unit="hours" value="8" readOnly />],
    ["off", <NumberInput aria-label="Hours off" unit="hours" value="8" disabled />],
    ["error", <NumberInput aria-label="Hours error" unit="hours" defaultValue="-1" invalid />],
    ["empty", <NumberInput aria-label="Hours empty" unit="hours" placeholder="24" />],
  ]],
  ["Long text", [
    ["normal", <Textarea aria-label="Notes" rows={3} defaultValue={"one line\nanother line"} />],
    ["focus", <Textarea aria-label="Notes focus" rows={3} defaultValue="one line" data-demo="focus" />],
    ["read-only", <Textarea aria-label="Notes read-only" rows={3} value="one line" readOnly />],
    ["off", <Textarea aria-label="Notes off" rows={3} value="one line" disabled />],
  ]],
];
export const LABELLED_ROWS: Sample[] = [
  ["A labelled field", [
    ["hint", <Field label="Name" hint="Letters, digits and dashes."><Input defaultValue="builder" /></Field>],
    ["error", PROBLEM],
    ["off", <Field label="Name" hint="Only the owner changes it."><Input value="builder" disabled /></Field>],
  ]],
];
export const AllStates: StoryObj<typeof Input> = { render: drawn(TEXT_ROWS, LABELLED_ROWS) };
