import type { Meta, StoryObj } from "@storybook/react-vite";
import { SettingChange, SettingField, type Where } from "./setting";
import { CHANGES, KINDS } from "./samples";
import { State, States } from "./story-states";

const W: Where = {
  file: "lifecycle.yml", key: ["timeouts", "review"], at: "timeouts.review", title: "Review timeout",
  help: "How long a review may wait before the reviewer is asked again.", control: { kind: "integer", min: 1, max: null },
  value: 24, counts: "team", own_default: null, docs: null, hash: "0", in_folder: true,
  layers: [{ layer: "default pack", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 48, counts: false },
    { layer: "team", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 24, counts: true }],
};
const meta: Meta<typeof SettingField> = { title: "Kit/Setting field", component: SettingField, args: { file: "lifecycle.yml", at: "timeouts.review", where: W } };
export default meta;
export const Editable: StoryObj<typeof SettingField> = {};
export const AllStates: StoryObj<typeof SettingField> = {
  render: () => (
    <States>
      <State name="normal"><SettingField file="lifecycle.yml" at="timeouts.review" where={W} /></State>
      <State name="pick"><SettingField file="lifecycle.yml" at="merge" where={{ ...W, title: "Merge", help: "", control: { kind: "pick", options: ["alone", "review", "go"] }, value: "review" }} /></State>
      <State name="switch"><SettingField file="connections.yml" at="board.writes" where={{ ...W, title: "Writes", help: "", control: { kind: "switch" }, value: true }} /></State>
      <State name="read-only"><SettingField file="lifecycle.yml" at="timeouts.review" where={W} readOnly /></State>
      <State name="off"><SettingField file="lifecycle.yml" at="timeouts.review" where={W} off="no-stack" /></State>
      <State name="error"><SettingField file="lifecycle.yml" at="timeouts.review" where={W} value={0} problem="The review timeout is at least 1 hour." /></State>
      <State name="loading"><SettingField file="lifecycle.yml" at="timeouts.review" /></State>
      <State name="refused"><SettingField file="lifecycle.yml" at="timeouts.review" error="lifecycle.yml has no key timeouts.reviews." /></State>
      <State name="not set"><SettingField file="lifecycle.yml" at="timeouts.review" where={{ ...W, value: null, counts: null, layers: [] }} /></State>
    </States>
  ),
};

/** Each kind of field a schema can name, as the field draws it; a composite kind read-only is drawn off. */
export const EveryKind: StoryObj<typeof SettingField> = {
  render: () => (
    <States>
      {KINDS.map(([name, w]) => <State key={name} name={name}><SettingField file={w.file} at={w.at} where={w} /></State>)}
    </States>
  ),
};

/** A change under its field: the line and its words, the check's refusal, a refusal of the stack, what opened. */
export const TheChange: StoryObj<typeof SettingChange> = {
  render: () => (
    <States>
      {CHANGES.map(([name, change]) => <State key={name} name={name}><SettingChange change={change} file="lifecycle.yml" onDiscard={() => {}} /></State>)}
    </States>
  ),
};
