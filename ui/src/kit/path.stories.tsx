import * as React from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { PathView, type Step } from "./path";
import { drawn, KitRow, State, States, type Sample } from "./story-states";

const STEPS: Step[] = [
  { kind: "Stage", name: "New development", sub: "ends on live", ev: "2 now" },
  { kind: "Stage", name: "Business as usual", sub: "ends on retire", ev: "5 now", on: true },
  { kind: "End", name: "Retire", sub: "the end", ev: "0 now" },
];
const meta: Meta<typeof PathView> = { title: "Kit/Path", component: PathView,
  args: { label: "A project's stages", steps: STEPS.map((s) => ({ ...s, pick: () => {} })) }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Chosen: StoryObj<typeof PathView> = {};

function PathSample() {
  const [step, setStep] = React.useState(1);
  return (
    <KitRow name="Path">
      <PathView label="Sample stages" steps={STEPS.map((x, i) => ({ ...x, on: i === step, pick: () => setStep(i) }))} />
      <div className="grid grid-cols-1 gap-card roomy:grid-cols-2">
        <State name="hover"><PathView label="Sample stages hover" steps={STEPS.map((x, i) => ({ ...x, pick: () => {}, demo: i === 0 ? "hover" : undefined }))} /></State>
        <State name="focus"><PathView label="Sample stages focus" steps={STEPS.map((x, i) => ({ ...x, pick: () => {}, demo: i === 1 ? "focus" : undefined }))} /></State>
        <State name="read-only"><PathView label="Sample stages read-only" steps={STEPS} /></State>
        <State name="asks, changed, optional"><PathView label="Sample stages marked" steps={STEPS.map((x, i) => ({ ...x, on: false, asks: i === 0, changed: i === 2, opt: i === 1, pick: () => {} }))} /></State>
        <State name="mini: a strip, one line a step"><PathView label="Sample incident states" mini steps={["Open", "Triaging", "Waiting", "Resolved", "Closed"].map((n, i) => ({
          kind: i < 2 ? "Was" : i === 2 ? "Now" : "", name: n, sub: i < 3 ? "Ann Smith" : "", ev: i < 3 ? `${3 - i} h` : null, on: i === 2 }))} /></State>
      </div>
    </KitRow>
  );
}
// The kit's page (/kit/states) draws this card.
export const PATH_ROWS: Sample[] = [<PathSample />];
export const AllStates: StoryObj<typeof PathView> = { render: drawn(PATH_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof PathView> = {
  render: () => (
    <States>
      <State name="mini, a strip"><PathView label="Mini" mini steps={STEPS.map((s) => ({ ...s, kind: "", pick: () => {} }))} /></State>
      <State name="mini, read-only"><PathView label="Mini read-only" mini steps={STEPS.map((s, i) => ({ ...s, kind: i === 1 ? "Now" : "Was", ev: `${i + 2} h` }))} /></State>
      <State name="mini, done and off"><PathView label="Mini phases" mini steps={STEPS.map((s, i) => ({ kind: "", name: s.name, sub: "",
        on: i === 1, done: i === 0, off: i === STEPS.length - 1 }))} /></State>
    </States>
  ),
};
