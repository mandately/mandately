// One long value that never breaks on its own (an agent's account, a nested role's file), in each part that draws a
// person's or the stack's words: none may push the page sideways at a phone's width.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { ValueFrom } from "./advanced";
import { BarList, Metric, Metrics } from "./figures";
import { LinksOut } from "./links-out";
import { SAMPLE_SAID } from "./links-out.stories";
import { ItemPageSample } from "./page.stories";
import { Badge, Card, Chip, NotBuiltSays, RuleRef, Table } from "./parts";
import { IssueRef, Who } from "./people";
import { Prose } from "./prose";
import { PrOpened } from "./pull-request";
import { SaidRow } from "./said";
import { SettingField, type Where } from "./setting";
import { WHERE } from "./setting.stories";
import { drawn, type Sample } from "./story-states";

const LONG = "multica-agent:5c0a7e11-4b2d-4e8a-9f31-0d6c2b7a9e54-builder-with-a-name-longer-than-its-room";
const LONG_PATH = "packs/default/roles/reviewers/security-reviewer-of-the-payments-service-and-its-migrations.md";
const long = (file: string, at: string, title: string, control: Where["control"]) =>
  ({ ...WHERE, file, key: [at], at, title, help: "", control, value: control?.kind === "chips" ? [LONG, "builder"] : LONG, layers: [] }) as unknown as Where;

const meta: Meta = { title: "Kit/Long values", excludeStories: /^[A-Z_]+$|Sample$/ };
export default meta;
// The kit's page (/kit/states) draws these.
export const LONG_ROWS: Sample[] = [
  <p className="hint m-0 text-small text-muted">Each part that draws a person's or the stack's words, with one long value that never breaks: none may push the page sideways at a phone's width.</p>,
  ["Long values", [
    ["chips setting", <SettingField file="people.yml" at="agents" where={long("people.yml", "agents", "Accounts that are agents", { kind: "chips", options: null })} />],
    ["text setting", <SettingField file="people.yml" at="timezone" where={long("people.yml", "timezone", "Time zone", { kind: "text" })} />],
    ["pick setting", <SettingField file="classes.yml" at="default" where={long("classes.yml", "default", "The default class", { kind: "pick", options: [LONG, "C"] })} />],
    ["badge and chip", <div className="grid min-w-0 gap-inline"><Badge>{LONG}</Badge><Chip>{LONG}</Chip></div>],
    ["who", <div className="grid min-w-0 gap-inline"><Who name={LONG} id={LONG} /><Who name={LONG} kind="agent" online /></div>],
    ["issue", <IssueRef issue="PAYMENTS-104857" />],
    ["dotted rule key", <RuleRef rule={{ file: "lifecycle.yml", key: "params.filing.needs.change.request.before.its.first.review" }} as="p" />],
    ["rule and value from", <div className="grid min-w-0 gap-inline"><RuleRef rule={{ file: LONG_PATH, key: LONG }} as="p" /><ValueFrom from={{ layer: "team", file: LONG_PATH, key: LONG, set: false }} /></div>],
    ["not built", <NotBuiltSays what={LONG} issue="WX-58" />],
    ["metric", <Metrics><Metric label={LONG} value={LONG} sub={LONG} /></Metrics>],
    ["bars", <BarList label="Sample long labels" bars={[{ key: "a", label: LONG, value: "18 h", share: 1 }, { key: "b", label: "short", value: "2 h", share: 0.1 }]} />],
    ["bars in a narrow card", <Card><BarList label="Sample cost per agent" bars={[{ key: "p", label: "planner@wexby.test", value: "0.42 USD", share: 1 },
      { key: "b", label: "builder@wexby.test", value: "0.08 USD", share: 0.2 }]} /></Card>],
    ["prose", <Prose text={`${LONG_PATH} and \`${LONG}\` in one line`} />],
    ["table cell", <Table head={["Name", "Value"]} caption="Sample long cells"><tr><td>{LONG}</td><td>{LONG_PATH}</td></tr></Table>],
    ["a word on the record", <Card className="gap-0 p-0 wide:p-0"><SaidRow w={{ ...SAMPLE_SAID[0], name: LONG, issue: "PAYMENTS-104857", reason: LONG }} /></Card>],
    ["links out", <LinksOut detail={{ board: LONG, ledger: LONG }} />],
    ["an item's page", <ItemPageSample name={LONG} long={LONG} />],
    ["a pull request opened", <PrOpened r={{ pull_request: "wexby/api#57", title: LONG, url: "#", held: true }} />],
  ]],
];
export const AllStates: StoryObj = { render: drawn(LONG_ROWS) };
