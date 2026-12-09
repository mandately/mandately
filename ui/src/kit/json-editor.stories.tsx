import type { Meta, StoryObj } from "@storybook/react-vite";
import { JsonEditorForm } from "./json-editor";

const SCHEMA = { type: "object", title: " ", properties: { name: { type: "string", title: "Name" },
  hours: { type: "integer", title: "Hours" }, on: { type: "boolean", title: "On", format: "checkbox" } } };
const meta: Meta<typeof JsonEditorForm> = { title: "Kit/Rules form (json-editor)", component: JsonEditorForm,
  args: { schema: SCHEMA, startval: { name: "builder", hours: 8, on: true } } };
export default meta;
export const Editable: StoryObj<typeof JsonEditorForm> = {};
export const Off: StoryObj<typeof JsonEditorForm> = { args: { disabled: true } };
