import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { Button } from "./controls";
import { IssueRef, MayNot, ReadOnlySays, Who } from "./people";
import { AS_BO, AS_CARA, State, States } from "./story-states";

const meta: Meta<typeof Who> = { title: "Kit/People", component: Who, args: { name: "Ann Smith" } };
export default meta;
export const Person: StoryObj<typeof Who> = {};
export const AllStates: StoryObj<typeof Who> = {
  render: () => (
    <States>
      <State name="person"><Who name="Ann Smith" /></State>
      <State name="agent online"><Who name="Builder" kind="agent" online /></State>
      <State name="agent offline"><Who name="Planner" kind="agent" online={false} sub="in builders" /></State>
      <State name="mark"><span className="inline-flex gap-inline"><Who name="Ann Smith" mark /><Who name="Builder" kind="agent" online mark /></span></State>
      <State name="name and id"><Who name="Ann Smith" id="ann@wexby.test" /></State>
      <State name="issue linked"><SampleSession.Provider value={AS_BO}><IssueRef issue="WX-3" /></SampleSession.Provider></State>
      <State name="issue plain"><IssueRef issue="WX-3" /></State>
      <State name="may not"><SampleSession.Provider value={AS_CARA}><MayNot label="Ship" right="ship" what="say ship" /></SampleSession.Provider></State>
      <State name="names its screen read"><SampleSession.Provider value={AS_CARA}><MayNot label="Stop Ann's box" right="box" who={["Ann Smith"]} says={(n) => `Only ${n.join(" or ")} may stop it, as people.yml boxes and roles.box say.`} /></SampleSession.Provider></State>
      <State name="nobody may"><SampleSession.Provider value={AS_CARA}><MayNot label="Go" right="go" what="say go" /></SampleSession.Provider></State>
      <State name="read-only"><SampleSession.Provider value={AS_CARA}><ReadOnlySays /><Button startsChange>Edit rules</Button></SampleSession.Provider></State>
      <State name="may change"><SampleSession.Provider value={AS_BO}><ReadOnlySays /><Button startsChange>Edit rules</Button></SampleSession.Provider></State>
    </States>
  ),
};
