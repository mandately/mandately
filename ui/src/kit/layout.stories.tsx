import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./controls";
import { Badge, Hint, Label, Row, RuleCard, Says, TitledCard } from "./parts";
import { State, States } from "./story-states";

const meta: Meta<typeof Label> = { title: "Kit/Label and row", component: Label, args: { children: "Jobs the runner took" } };
export default meta;
export const Alone: StoryObj<typeof Label> = {};
export const AllStates: StoryObj<typeof Label> = {
  render: () => (
    <States>
      <State name="label"><Label>Jobs the runner took</Label></State>
      <State name="row"><Row><Button>Edit rules</Button><span className="hint text-small text-muted">Opens Settings, Company, Zones.</span></Row></State>
      <State name="hint"><p className="m-0 font-semibold">Deploys per week</p><Hint>Counted from the ship rows of the last 8 weeks.</Hint></State>
      <State name="hint inside a line"><p className="m-0">Ships <Hint as="span">from the ship rows</Hint></p><p className="m-0">Projects <Hint as="span" small={false}>in its sentence's size</Hint></p></State>
      <State name="says"><Says>Late after 24 h: the owner is asked, and again 12 h later.</Says></State>
      <State name="rule card"><RuleCard name="GitHub Actions" codeFirst code="deploy.yml, release.yml" says="2 deploy workflows" /></State>
      <State name="titled card"><TitledCard title="Deploys per week" data-part="deploys"><Hint>Counted from the ship rows.</Hint></TitledCard></State>
      <State name="row, spread"><Row className="justify-between"><span className="font-semibold">build</span><Badge tone="ok">free</Badge></Row></State>
    </States>
  ),
};
