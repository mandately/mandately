import type { Meta, StoryObj } from "@storybook/react-vite";
import { Advanced, ColHead, Detail, DetailFact, DetailWide, EditRules, Fold, Layer, ValueFrom } from "./advanced";
import { SampleSession } from "@/lib/rights";
import { AS_CARA, drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Advanced> = { title: "Kit/Advanced and layers", component: Advanced,
  args: { id: "story", title: "your stages", sub: "One table: stage, ends on, whose word, turns on, may stay.", children: <p className="m-0">The table.</p> },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Folded: StoryObj<typeof Advanced> = {};
// The kit's page (/kit/states) draws this row and a step's card.
export const ADVANCED_ROWS: Sample[] = [
  ["Layers, Advanced, Edit rules", [
    ["layers", <div className="flex flex-wrap gap-gap"><Layer kind="decide" /><Layer kind="connect" /><Layer kind="core" /><Layer kind="ev">How it goes</Layer></div>],
    ["where a value comes from", <>
      <ValueFrom from={{ layer: "team", file: "playbooks.yml", key: "stages.build.ends", set: true }} />
      <ValueFrom what="cap" from={{ layer: "default pack", file: "prices.yml", key: "caps.agents.month", set: false }} />
    </>],
    ["folded", <Advanced id="kit-states" title="your stages" sub="One table of every stage."><p className="m-0">The table.</p></Advanced>],
    ["a plain fold", <Fold id="kit-states-fold" title="The request template" sub="What a request of this playbook starts with."><p className="m-0">The template.</p></Fold>],
    ["a long title", <Fold id="kit-states-fold-long" title="Each kind in full: days kept, closed rows, what goes tonight and the rule of each kind"
      sub=".mandately/roles/reviewers/security-reviewer.md front.capacity"><p className="m-0">The table.</p></Fold>],
    ["edit rules", <div className="flex flex-wrap gap-gap"><EditRules editing={false} onToggle={() => {}} /><EditRules editing onToggle={() => {}} /></div>],
    ["off", <SampleSession.Provider value={AS_CARA}><EditRules editing={false} onToggle={() => {}} /></SampleSession.Provider>],
  ]],
  <Detail kind="A project's stage" name="New development" about="New work: its outcome items are built, each by its playbook." files={["playbooks.yml"]}
    cols={[<><Layer kind="decide" /><ColHead label="Ends" question="What ends it, and whose word" /><DetailFact label="Ends on"><code>live</code></DetailFact></>,
      <><Layer kind="decide" /><ColHead label="Turns on" question="What it turns on below" /><p className="hint m-0 text-small text-muted">Nothing extra.</p></>,
      <><Layer kind="connect" /><ColHead label="Board" question="Where a project's stage lives" /><p className="m-0">Multica projects</p></>]}
    wide={<DetailWide><Advanced id="kit-states-detail" title="your stages" sub="One table of every stage."><p className="m-0">The table.</p></Advanced></DetailWide>} />,
];
export const AllStates: StoryObj<typeof Advanced> = { render: drawn(ADVANCED_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Advanced> = {
  render: () => (
    <States>
      <State name="a plain fold, no line under its title"><Fold id="story-f2" title="Each kind in full"><p className="m-0">The table.</p></Fold></State>
      <State name="where a value comes from, set by default"><ValueFrom from={{ layer: "default pack", file: "playbooks.yml", key: "stages.build.stay", set: false }} /></State>
    </States>
  ),
};
