import type { Meta, StoryObj } from "@storybook/react-vite";
import { Advanced, ColHead, Detail, DetailFact, DetailWide, EditRules, Fold, Layer, ValueFrom } from "./advanced";
import { SampleSession } from "@/lib/rights";
import { AS_CARA, State, States } from "./story-states";

const meta: Meta<typeof Advanced> = { title: "Kit/Advanced and layers", component: Advanced,
  args: { id: "story", title: "your stages", sub: "One table: stage, ends on, whose word, turns on, may stay.", children: <p className="m-0">The table.</p> } };
export default meta;
export const Folded: StoryObj<typeof Advanced> = {};
export const AllStates: StoryObj<typeof Advanced> = {
  render: () => (
    <States>
      <State name="layers"><div className="flex flex-wrap gap-gap"><Layer kind="decide" /><Layer kind="connect" /><Layer kind="core" /><Layer kind="ev">How this stage goes</Layer></div></State>
      <State name="folded"><Advanced id="story-a" title="your stages" sub="One table of every stage."><p className="m-0">The table.</p></Advanced></State>
      <State name="a plain fold, closed at rest"><Fold id="story-f" title="The request template" sub="What a request of this playbook starts with."><p className="m-0">The template.</p></Fold></State>
      <State name="a plain fold, no line under its title"><Fold id="story-f2" title="Each kind in full"><p className="m-0">The table.</p></Fold></State>
      <State name="edit rules"><div className="flex gap-gap"><EditRules editing={false} onToggle={() => {}} /><EditRules editing onToggle={() => {}} /><SampleSession.Provider value={AS_CARA}><EditRules editing={false} onToggle={() => {}} /></SampleSession.Provider></div></State>
      <State name="where a value comes from">
        <ValueFrom from={{ layer: "team", file: "playbooks.yml", key: "stages.build.ends", set: true }} />
        <ValueFrom from={{ layer: "default pack", file: "playbooks.yml", key: "stages.build.stay", set: false }} />
        <ValueFrom what="cap" from={{ layer: "team", file: "prices.yml", key: "caps.agents.month", set: true }} />
      </State>
      <State name="a step's card">
        <Detail kind="A project's stage" name="New development" about="New work: its outcome items are built." files={["playbooks.yml"]}
          cols={[<><Layer kind="decide" /><ColHead label="Ends" question="What ends it, and whose word" /><DetailFact label="Ends on"><code>live</code></DetailFact></>,
            <><Layer kind="connect" /><ColHead label="Board" question="Where a project's stage lives" /><p className="m-0">Multica projects</p></>]}
          wide={<DetailWide><p className="m-0">Milestones this stage offers</p></DetailWide>} />
      </State>
    </States>
  ),
};
