import type { Meta, StoryObj } from "@storybook/react-vite";
import { LinksOut } from "./links-out";
import { Card } from "./parts";
import { PrOpened } from "./pull-request";
import { SaidRow } from "./said";
import { SAMPLE_SAID } from "./samples";
import { State, States } from "./story-states";

const meta: Meta<typeof LinksOut> = { title: "Kit/Where the detail lives, and the record of words", component: LinksOut,
  args: { detail: { board: "3 open issues", hatchet: "12 runs today", ledger: "1,204 rows" } } };
export default meta;
export const Links: StoryObj<typeof LinksOut> = {};
export const AllStates: StoryObj<typeof LinksOut> = {
  render: () => (
    <States>
      <State name="the record of words"><Card className="gap-0 p-0">{SAMPLE_SAID.map((w) => <SaidRow key={w.id} w={w} />)}</Card></State>
      <State name="a pull request opened"><PrOpened r={{ pull_request: "wexby/api#12", title: "Rules: connections.yml git.deploys", url: "#", held: true }} /></State>
      <State name="the merge check decides"><PrOpened r={{ pull_request: "wexby/api#13", title: "Rules: classes.yml C.merge" }} /></State>
    </States>
  ),
};
