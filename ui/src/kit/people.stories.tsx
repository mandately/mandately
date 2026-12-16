import type { Meta, StoryObj } from "@storybook/react-vite";
import { SampleSession } from "@/lib/rights";
import { Button } from "./controls";
import { IssueRef } from "./parts";
import { MayNot, ReadOnlySays, Who } from "./people";
import { AS_BO, AS_CARA, drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Who> = { title: "Kit/People", component: Who, args: { name: "Ann Smith" }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Person: StoryObj<typeof Who> = {};
// The kit's page (/kit/states) draws these rows: WHO_ROWS among people and words, RIGHTS_ROWS last there.
export const WHO_ROWS: Sample[] = [
  ["People and agents", [
    ["person", <Who name="Ann Smith" />],
    ["agent online", <Who name="Builder" kind="agent" online />],
    ["agent offline", <Who name="Planner" kind="agent" online={false} sub="in builders" />],
    ["marks", <span className="inline-flex gap-inline"><Who name="Ann Smith" mark /><Who name="Builder" kind="agent" online mark /></span>],
  ]],
];
export const RIGHTS_ROWS: Sample[] = [
  ["Issues, rights and read-only", [
    ["issue linked", <SampleSession.Provider value={AS_BO}><IssueRef issue="WX-3" /></SampleSession.Provider>],
    ["issue plain", <IssueRef issue="WX-3" />],
    ["may not", <SampleSession.Provider value={AS_CARA}><MayNot label="Ship" right="ship" what="say ship" /></SampleSession.Provider>],
    ["nobody may", <SampleSession.Provider value={AS_CARA}><MayNot label="Go" right="go" what="say go" /></SampleSession.Provider>],
    ["read-only", <SampleSession.Provider value={AS_CARA}><ReadOnlySays /><Button startsChange>Edit rules</Button></SampleSession.Provider>],
    ["may change", <SampleSession.Provider value={AS_BO}><Button startsChange>Edit rules</Button></SampleSession.Provider>],
  ]],
];
export const AllStates: StoryObj<typeof Who> = { render: drawn(WHO_ROWS, RIGHTS_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Who> = {
  render: () => (
    <States>
      <State name="name and id"><Who name="Ann Smith" id="ann@wexby.test" /></State>
      <State name="names its screen read"><SampleSession.Provider value={AS_CARA}><MayNot label="Stop Ann's box" right="box" who={["Ann Smith"]} says={(n) => `Only ${n.join(" or ")} may stop it, as people.yml boxes and roles.box say.`} /></SampleSession.Provider></State>
    </States>
  ),
};
