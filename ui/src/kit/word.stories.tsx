import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { AS_BO, AS_CARA, drawn, State, States, type Sample } from "./story-states";
import { Allow, Word } from "./word";

const DOWN = { word: "down", label: "Stop Ann's box", target: "WX-90", issue: "WX-90", text: "down",
  does: "Its machine stops now and keeps its disk. Say `up` to start it again." };
/** A word said: the stack takes it after 400 ms. */
export const SAY = () => new Promise<{ at: string }>((ok) => setTimeout(() => ok({ at: new Date().toISOString() }), 400));

const meta: Meta<typeof Word> = { title: "Kit/Word", component: Word, args: { ...DOWN, say: SAY }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Idle: StoryObj<typeof Word> = {};
// The kit's page (/kit/states) draws this row.
export const WORD_ROWS: Sample[] = [
  ["A person's word", [
    ["normal", <Word {...DOWN} say={SAY} />],
    ["asking", <Word {...DOWN} demo="asking" say={SAY} />],
    ["loading", <Word {...DOWN} demo="sending" say={SAY} />],
    ["error", <Word {...DOWN} demo={{ refused: "Only Ann Smith may stop it, as people.yml boxes and roles.box say." }} say={SAY} />],
    ["said", <Word {...DOWN} said="2026-11-26T14:05:00Z" say={SAY} />],
    ["primary", <Word word="release" label="Release" target="WX-1" does="Agents get new items again." primary say={SAY} />],
    ["may not", <SampleSession.Provider value={AS_CARA}><Word word="release" label="Release" target="WX-1" right="release" /></SampleSession.Provider>],
    ["off", <Word {...DOWN} />],
  ]],
];
export const AllStates: StoryObj<typeof Word> = { render: drawn(WORD_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Word> = {
  render: () => (
    <States>
      <State name="may"><SampleSession.Provider value={AS_BO}><Word word="release" label="Release" target="WX-1" right="release" say={SAY} /></SampleSession.Provider></State>
      <State name="allow"><Allow issue="WX-16" does="WX-16 gets {n} more agent runs to build from now and goes on." /></State>
    </States>
  ),
};
