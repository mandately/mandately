import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { AS_BO, AS_CARA, State, States } from "./story-states";
import { Allow, Word } from "./word";

const DOWN = { word: "down", label: "Stop Ann's box", target: "WX-90", issue: "WX-90", text: "down",
  does: "Its machine stops now and keeps its disk. Say `up` to start it again." };
const said = () => new Promise<{ at: string }>((ok) => setTimeout(() => ok({ at: new Date().toISOString() }), 400));

const meta: Meta<typeof Word> = { title: "Kit/Word", component: Word, args: { ...DOWN, say: said } };
export default meta;
export const Idle: StoryObj<typeof Word> = {};
export const AllStates: StoryObj<typeof Word> = {
  render: () => (
    <States>
      <State name="normal"><Word {...DOWN} say={said} /></State>
      <State name="primary"><Word word="release" label="Release" target="WX-1" does="Agents get new items again." primary say={said} /></State>
      <State name="asking"><Word {...DOWN} demo="asking" say={said} /></State>
      <State name="loading"><Word {...DOWN} demo="sending" say={said} /></State>
      <State name="error"><Word {...DOWN} demo={{ refused: "Only Ann Smith may stop it, as people.yml boxes and roles.box say." }} say={said} /></State>
      <State name="said"><Word {...DOWN} said="2026-11-26T14:05:00Z" say={said} /></State>
      <State name="may not"><SampleSession.Provider value={AS_CARA}><Word word="release" label="Release" target="WX-1" right="release" /></SampleSession.Provider></State>
      <State name="may"><SampleSession.Provider value={AS_BO}><Word word="release" label="Release" target="WX-1" right="release" say={said} /></SampleSession.Provider></State>
      <State name="no stack"><Word {...DOWN} /></State>
      <State name="allow"><Allow issue="WX-16" does="WX-16 gets {n} more agent runs to build from now and goes on." /></State>
    </States>
  ),
};
