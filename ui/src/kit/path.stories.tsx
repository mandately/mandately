import type { Meta, StoryObj } from "@storybook/react-vite";
import { PathView } from "./path";
import { STEPS } from "./samples";
import { State, States } from "./story-states";

const meta: Meta<typeof PathView> = { title: "Kit/Path", component: PathView,
  args: { label: "A project's stages", steps: STEPS.map((s) => ({ ...s, pick: () => {} })) } };
export default meta;
export const Chosen: StoryObj<typeof PathView> = {};
export const AllStates: StoryObj<typeof PathView> = {
  render: () => (
    <States>
      <State name="normal"><PathView label="Normal" steps={STEPS.map((s) => ({ ...s, pick: () => {} }))} /></State>
      <State name="hover"><PathView label="Hover" steps={STEPS.map((s, i) => ({ ...s, on: false, pick: () => {}, demo: i === 0 ? "hover" : undefined }))} /></State>
      <State name="focus"><PathView label="Focus" steps={STEPS.map((s, i) => ({ ...s, pick: () => {}, demo: i === 1 ? "focus" : undefined }))} /></State>
      <State name="read-only"><PathView label="Read-only" steps={STEPS} /></State>
      <State name="asks and changed"><PathView label="Asks" steps={STEPS.map((s, i) => ({ ...s, asks: i === 0, changed: i === 2, opt: i === 1 && !s.on, pick: () => {} }))} /></State>
      <State name="mini, a strip"><PathView label="Mini" mini steps={STEPS.map((s) => ({ ...s, kind: "", pick: () => {} }))} /></State>
      <State name="mini, read-only"><PathView label="Mini read-only" mini steps={STEPS.map((s, i) => ({ ...s, kind: i === 1 ? "Now" : "Was", ev: `${i + 2} h` }))} /></State>
      <State name="mini, done and off"><PathView label="Mini phases" mini steps={STEPS.map((s, i) => ({ kind: "", name: s.name, sub: "",
        on: i === 1, done: i === 0, off: i === STEPS.length - 1 }))} /></State>
    </States>
  ),
};
