import type { Meta, StoryObj } from "@storybook/react-vite";
import { JsonEditorForm } from "./json-editor";
import { drawn, KitRow, type Sample } from "./story-states";

const SCHEMA = { type: "object", title: " ", properties: { name: { type: "string", title: "Name" },
  hours: { type: "integer", title: "Hours" }, on: { type: "boolean", title: "On", format: "checkbox" } } };
const START = { name: "builder", hours: 8, on: true };
const meta: Meta<typeof JsonEditorForm> = { title: "Kit/Rules form (json-editor)", component: JsonEditorForm,
  args: { schema: SCHEMA, startval: START }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Editable: StoryObj<typeof JsonEditorForm> = {};
export const Off: StoryObj<typeof JsonEditorForm> = { args: { disabled: true } };
// The kit's page (/kit/states) draws this card.
export const JSON_EDITOR_ROWS: Sample[] = [<KitRow name="json-editor" title={null}><JsonEditorForm schema={SCHEMA} startval={START} /></KitRow>];
export const AllStates: StoryObj<typeof JsonEditorForm> = { render: drawn(JSON_EDITOR_ROWS) };
