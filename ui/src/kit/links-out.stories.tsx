import type { Meta, StoryObj } from "@storybook/react-vite";
import { LinksOut } from "./links-out";
import { Card } from "./parts";
import { PrOpened } from "./pull-request";
import { SaidRow, type Said } from "./said";
import { drawn, KitRow, type Sample } from "./story-states";

// The record of words (kit/said.tsx): a word waiting for its pass, one recorded, one refused.
export const SAMPLE_SAID: Said[] = [
  { id: "w1", name: "Ann Smith", word: "release", issue: "WX-7", from: "ui", at: "2026-11-26T14:05:00Z", waiting: true },
  { id: "w2", name: "Bo Lind", word: "go", issue: "WX-21", from: "board", at: "2026-11-26T11:40:00Z", verdict: "proceed" },
  { id: "w3", name: "Cara Diaz", word: "ship", issue: "WX-30", from: "ui", at: "2026-11-25T09:15:00Z", verdict: "refuse",
    reason: "Only Ann Smith or Bo Lind may say ship, as people.yml roles.ship says." },
];
const meta: Meta<typeof LinksOut> = { title: "Kit/Where the detail lives, and the record of words", component: LinksOut,
  args: { detail: { board: "3 open issues", hatchet: "12 runs today", ledger: "1,204 rows" } }, excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
export const Links: StoryObj<typeof LinksOut> = {};
// The kit's page (/kit/states) draws these.
export const LINKS_OUT_ROWS: Sample[] = [
  <KitRow name="Where the detail lives" title={null}>
    <LinksOut detail={{ board: "3 open issues", hatchet: "12 jobs", grafana: "6 dashboards", ledger: "1,204 rows" }} />
  </KitRow>,
  <KitRow name="The record of words">
    <Card className="gap-0 p-0 wide:p-0">{SAMPLE_SAID.map((w) => <SaidRow key={w.id} w={w} />)}</Card>
  </KitRow>,
  ["A pull request opened", [
    ["waits for go", <PrOpened r={{ pull_request: "wexby/api#12", title: "Rules: connections.yml git.deploys", url: "#", held: true }} />],
    ["the merge check decides", <PrOpened r={{ pull_request: "wexby/api#13", title: "Rules: classes.yml C.merge" }} />],
  ]],
];
export const AllStates: StoryObj<typeof LinksOut> = { render: drawn(LINKS_OUT_ROWS) };
