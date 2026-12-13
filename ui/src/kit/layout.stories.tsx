import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "./controls";
import { Badge, Hint, Label, Row, RuleCard, Says } from "./parts";
import { drawn, State, States, type Sample } from "./story-states";

const meta: Meta<typeof Label> = { title: "Kit/Label and row", component: Label, args: { children: "Jobs the runner took" },
  excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Alone: StoryObj<typeof Label> = {};
// The kit's page (/kit/states) draws this row; its hint and titled card are the banners' row's (banner.stories.tsx).
export const LAYOUT_ROWS: Sample[] = [
  ["Label and row", [
    ["label", <Label>Jobs the runner took</Label>],
    ["row", <Row><Button>Edit rules</Button><span className="hint text-small text-muted">Opens Settings, Company, Zones.</span></Row>],
    ["row, spread", <Row className="justify-between"><span className="font-semibold">build</span><Badge tone="ok">free</Badge></Row>],
  ]],
];
export const AllStates: StoryObj<typeof Label> = { render: drawn(LAYOUT_ROWS) };
// Samples the kit's page leaves out.
export const More: StoryObj<typeof Label> = {
  render: () => (
    <States>
      <State name="hint inside a line"><p className="m-0">Ships <Hint as="span">from the ship rows</Hint></p><p className="m-0">Projects <Hint as="span" small={false}>in its sentence's size</Hint></p></State>
      <State name="says"><Says>Late after 24 h: the owner is asked, and again 12 h later.</Says></State>
      <State name="rule card"><RuleCard name="GitHub Actions" codeFirst code="deploy.yml, release.yml" says="2 deploy workflows" /></State>
    </States>
  ),
};
