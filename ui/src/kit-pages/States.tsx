// /kit/states: every part and control of the kit in every state it has (normal, hover, focus, read-only, off, error,
// loading, empty), in light or dark (the UI kit's plan, STK-4284, "The states page first"). Hover and focus are drawn on demand
// (`data-demo`, src/theme.css). The words here are sample labels; it reads nothing from the stack and needs no sign-in.
import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Checkbox, Field, Input, NativeSelect, NumberInput, Segmented, Switch, Textarea } from "@/kit/controls";
import { AsOf, Badge, Banner, Card, Chip, Diff, Empty, ErrorState, InlineConfirm, NotBuilt, NotBuiltSays, NotRead, RuleRef,
  Hint, Label, Row as KitRow, TitledCard, Skeleton, Status, Table, TableState, Tabs } from "@/kit/parts";
import { BarList, Meter, Metric, Metrics, SplitBar, WeekBars } from "@/kit/figures";
import { DetailDrawer, DrawerLink, useDrawer } from "@/kit/drawer";
import { LinksOut } from "@/kit/links-out";
import { FileLink, LinkButton } from "@/kit/link";
import { LinkCard } from "@/kit/link-card";
import { FramePair } from "@/kit/frames";
import { SaidRow } from "@/kit/said";
import { PrOpened } from "@/kit/pull-request";
import { SAMPLE_SAID } from "@/kit/samples";
import { Confirm } from "@/kit/confirm";
import { MakeControl } from "@/kit/control";
import { FirstRunNote } from "@/shell/FirstRun";
import { Prose } from "@/kit/prose";
import { ColumnHeads, NoneHere } from "@/kit/waits";
import { Groups, Summary } from "@/kit/groups";
import { StatePill } from "@/shell/Bar";
import { FormingList } from "@/kit/forming";
import { Dialog, Drawer, toasts } from "@/kit/overlays";
import { ItemOf, Page, Read, ScreenOf } from "@/kit/page";
import { SettingChange, SettingField, type Where } from "@/kit/setting";
import { FilePr } from "@/kit/pull-request";
import { PathView } from "@/kit/path";
import { FeedCard, FeedDue, RuleTip } from "@/kit/feed-card";
import { Advanced, ColHead, Detail, DetailFact, DetailWide, EditRules, Fold, Layer, ValueFrom } from "@/kit/advanced";
import { AGENTS, CHANGES, KINDS, OWN_ROWS, ROLES, SAMPLE_FORMING, SAMPLE_FRAME_BEFORE, SAMPLE_FRAME_NOW, STEPS, TRIGGER_ROWS } from "@/kit/samples";
import { AgentsOf, RoleCards } from "@/kit/agents";
import { RulesTable } from "@/kit/setting-fields";
import { JsonEditorForm } from "@/kit/json-editor";
import { IssueRef, MayNot, ReadOnlySays, Who } from "@/kit/people";
import { AS_BO, AS_CARA } from "@/kit/story-states";
import { Word } from "@/kit/word";
import { SampleSession } from "@/lib/rights";
import { applyTheme, type Theme } from "@/lib/theme";

const STATES = ["normal", "hover", "focus", "read-only", "off", "error", "loading", "empty"] as const;

function Cell({ state, children }: { state: string; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 content-start gap-inline" data-state-cell={state}>
      <Label>{state}</Label>
      {children}
    </div>
  );
}

function Row({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <Card data-kit-row={name}>
      <h3 className="m-0 text-subheading">{name}</h3>
      <div className="grid grid-cols-1 gap-card wide:grid-cols-4">{children}</div>
    </Card>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-stack" aria-label={title}>
      <h2 className="m-0 text-heading">{title}</h2>
      {children}
    </section>
  );
}

const SAMPLE_ITEMS = [["mobile-app", "Mobile app"], ["billing", "Billing"]] as const;
const PICKS = [["daily", "Every day"], ["weekly", "Every week"], ["never", "Never"]] as const;
const SAMPLE_WHERE: Where = {
  file: "lifecycle.yml", key: ["timeouts", "review"], at: "timeouts.review", title: "Review timeout",
  help: "How long a review may wait before the reviewer is asked again.",
  control: { kind: "integer", min: 1, max: null }, value: 24, counts: "team", own_default: null,
  layers: [
    { layer: "default pack", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 48, counts: false },
    { layer: "company", file: null, key: "timeouts.review", set: false, value: null, counts: false },
    { layer: "team", file: "lifecycle.yml", key: "timeouts.review", set: true, value: 24, counts: true },
  ],
  docs: null, hash: "0", in_folder: true,
};
const PROSE_SAMPLE = "## How we review\n\nEach change gets **one** review before it merges. Run `mand ready` first.\n\n- A change that touches `infra/*` waits for the owner.\n- A change of\n  two lines is still reviewed.\n\n1. Read the issue.\n2. Read the diff.\n\n| Class | Who reviews |\n|---|---|\n| C | a person |\n| D | an agent |\n\n```\nmand review WX-3\n```\n\nRead [the guide](https://mandately.dev/agents-and-automation/).";
// one long value that never breaks on its own (an agent's account, a nested role's file): the "Long values" row
const WRAPPED_TABS = [{ value: "off", label: "What is off", count: 3 }, { value: "sits", label: "Where work sits" },
  { value: "controls", label: "Controls" }, { value: "said", label: "Said, 2 weeks", count: 12 }, { value: "adoption", label: "Adoption" }];
const LONG = "multica-agent:5c0a7e11-4b2d-4e8a-9f31-0d6c2b7a9e54-builder-with-a-name-longer-than-its-room";
const LONG_PATH = "packs/default/roles/reviewers/security-reviewer-of-the-payments-service-and-its-migrations.md";
const LONG_CHIPS = { ...SAMPLE_WHERE, file: "people.yml", key: ["agents"], at: "agents", title: "Accounts that are agents", help: "",
  control: { kind: "chips", options: null }, value: [LONG, "builder"], layers: [] } as unknown as Where;
const LONG_TEXT = { ...SAMPLE_WHERE, file: "people.yml", key: ["timezone"], at: "timezone", title: "Time zone", help: "",
  control: { kind: "text" }, value: LONG, layers: [] } as unknown as Where;
const LONG_PICK = { ...SAMPLE_WHERE, file: "classes.yml", key: ["default"], at: "default", title: "The default class", help: "",
  control: { kind: "pick", options: [LONG, "C"] }, value: LONG, layers: [] } as unknown as Where;
const PICK_WHERE: Where = { ...SAMPLE_WHERE, key: ["merge"], at: "merge", title: "Merge", help: "",
  control: { kind: "pick", options: ["alone", "review", "go"] }, value: "review" };
const DOWN = { word: "down", label: "Stop Ann's box", target: "WX-90", issue: "WX-90", text: "down",
  does: "Its machine stops now and keeps its disk. Say `up` to start it again." };
const said = () => new Promise<{ at: string }>((ok) => setTimeout(() => ok({ at: new Date().toISOString() }), 400));
const DIFF = ["@@ -3,3 +3,3 @@", " timeouts:", "-  review: 48", "+  review: 24", "   build: 8"];
// a file's whole diff: its headers, a hunk, and an empty line that keeps its height
const DIFF_FILE = ["--- a/.mandately/ship.yml", "+++ b/.mandately/ship.yml", "@@ -1,4 +1,4 @@", " timeouts:", "", "-  review: 48", "+  review: 24"];
const SCHEMA = { type: "object", title: " ", properties: {
  name: { type: "string", title: "Name" }, hours: { type: "integer", title: "Hours" },
  on: { type: "boolean", title: "On", format: "checkbox" } } };
const START = { name: "builder", hours: 8, on: true };

type Sample = { reading?: boolean; as_of?: string; rows: string[] };
// ItemPage with a sample read (kit/page.tsx `ItemOf`): the header with its status, facts and actions, then the tabs.
function SampleItem({ name, local = false, long }: { name: string; local?: boolean; long?: string }) {
  const [tab, setTab] = React.useState("work");
  const read = useQuery<Sample, Error>({ queryKey: ["kit-item"], retry: false,
    queryFn: () => Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] }) });
  return (
    <ItemOf read={read} local={local} tab={tab} onTab={setTab} kicker="Projects" name={name} tabsLabel={`Sample ${name}`}
      tabs={[{ value: "overview", label: "Overview" }, { value: "work", label: "Work", count: (d) => d.rows.length }, { value: "settings", label: "Settings" }]}
      status={() => <><Badge tone="ok">{long || "Build stage"}</Badge><Badge tone="warn">1 item has no path</Badge></>}
      meta={(d) => long || `${d.rows.length} open issues on the ledger.`} actions={() => <LinkButton tone="quiet" href="#">Open on the board</LinkButton>}
      again="sample-item-read" localLead="Read from your stack." notRead={<NotRead card />}>
      {(t, d) => <p className="m-0">{t === "work" ? d.rows.join(", ") : `The ${t} tab.`}</p>}
    </ItemOf>
  );
}
// ReadScreen's frame with a sample read (kit/page.tsx `ScreenOf`): the page, the read in its box, Read again.
function SampleScreen({ local }: { local: boolean }) {
  const read = useQuery<Sample, Error>({ queryKey: ["kit-screen"], retry: false,
    queryFn: () => Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: ["WX-3", "WX-7"] }) });
  return (
    <ScreenOf read={read} local={local} kicker="Work" title="Sample screen" lead="Each open change." hook="sample-screen"
      again="sample-read" notRead={<NotRead card run="mand pulls" />}>
      {(d) => <ul className="m-0 grid gap-inline pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}
    </ScreenOf>
  );
}
function SampleRead({ mode, again }: { mode: "loading" | "empty" | "error" | "shown" | "local"; again?: boolean }) {
  const query = useQuery<Sample, Error>({
    queryKey: ["kit-sample", mode],
    queryFn: () => (mode === "loading" ? new Promise<Sample>(() => {})
      : mode === "error" ? Promise.reject(new Error("The stack refused this read: its ledger is busy."))
      : Promise.resolve({ as_of: "2026-11-26T14:05:00Z", rows: mode === "empty" ? [] : ["WX-3", "WX-7"] })),
    retry: false,
  });
  return (
    <Read query={query} local={mode === "local"} isEmpty={(d) => d.rows.length === 0} empty="Nothing waits here."
      again={again ? <Button tone="ghost" onClick={() => void query.refetch()}>Read again</Button> : undefined}>
      {(d) => <ul className="m-0 grid gap-inline pl-card">{d.rows.map((r) => <li key={r}>{r}</li>)}</ul>}
    </Read>
  );
}

export function States() {
  const [theme, setTheme] = React.useState<Theme>(() => (document.documentElement.dataset.theme as Theme) || "system");
  const [text, setText] = React.useState("Sample text");
  const [pick, setPick] = React.useState<string>("weekly");
  const [seg, setSeg] = React.useState<"one" | "two" | "three">("two");
  const [tab, setTab] = React.useState("open");
  const [waits, setWaits] = React.useState<string | null>("person");
  const [dialog, setDialog] = React.useState(false);
  const [drawer, setDrawer] = React.useState(false);
  const [step, setStep] = React.useState(1);
  const detail = useDrawer("/kit/states/<item>");
  React.useEffect(() => applyTheme(theme), [theme]);
  const segs = [["one", "One"], ["two", "Two"], ["three", "Three"]] as const;
  return (
    <main className="grid min-w-0 gap-section px-card py-card-wide wide:px-card-wide" data-main="" data-shown="kit:states">
      <Page kicker="Kit" title="Every control in every state" lead="Each part of the kit in each of its states, in light and dark. Every screen is built from these parts.">
        <div className="flex flex-wrap items-center gap-gap">
          <Segmented label="Theme" options={[["light", "Light"], ["dark", "Dark"], ["system", "System"]]} value={theme} onPick={setTheme} />
        </div>

        <Section title="Buttons">
          {(["quiet", "primary", "ghost", "danger"] as const).map((tone) => (
            <Row key={tone} name={`Button: ${tone}`}>
              <Cell state="normal"><Button tone={tone}>Save</Button></Cell>
              <Cell state="hover"><Button tone={tone} data-demo="hover">Save</Button></Cell>
              <Cell state="focus"><Button tone={tone} data-demo="focus">Save</Button></Cell>
              <Cell state="off"><Button tone={tone} disabled>Save</Button></Cell>
              <Cell state="loading"><Button tone={tone} busy>Saving</Button></Cell>
            </Row>
          ))}
          <Row name="A link with the look">
            <Cell state="normal"><LinkButton href="https://example.com">Open on the board</LinkButton></Cell>
            <Cell state="hover"><LinkButton href="https://example.com" data-demo="hover">Open on the board</LinkButton></Cell>
            <Cell state="focus"><LinkButton href="https://example.com" data-demo="focus">Open on the board</LinkButton></Cell>
          </Row>
        </Section>

        <Section title="Fields">
          <Row name="Text">
            <Cell state="normal"><Input aria-label="Normal" placeholder="builder" /></Cell>
            <Cell state="filled"><Input aria-label="Filled" value={text} onChange={(e) => setText(e.target.value)} /></Cell>
            <Cell state="hover"><Input aria-label="Hover" defaultValue="Sample text" data-demo="hover" /></Cell>
            <Cell state="focus"><Input aria-label="Focus" defaultValue="Sample text" data-demo="focus" /></Cell>
            <Cell state="read-only"><Input aria-label="Read-only" value="Sample text" readOnly /></Cell>
            <Cell state="off"><Input aria-label="Off" value="Sample text" disabled /></Cell>
            <Cell state="error"><Field label="Name" problem="A name holds letters, digits and dashes."><Input defaultValue="two words" /></Field></Cell>
            <Cell state="loading"><Skeleton className="w-full" /></Cell>
          </Row>
          <Row name="Number">
            <Cell state="normal"><NumberInput aria-label="Hours" unit="hours" defaultValue="8" /></Cell>
            <Cell state="focus"><NumberInput aria-label="Hours focus" unit="hours" defaultValue="8" data-demo="focus" /></Cell>
            <Cell state="read-only"><NumberInput aria-label="Hours read-only" unit="hours" value="8" readOnly /></Cell>
            <Cell state="off"><NumberInput aria-label="Hours off" unit="hours" value="8" disabled /></Cell>
            <Cell state="error"><NumberInput aria-label="Hours error" unit="hours" defaultValue="-1" invalid /></Cell>
            <Cell state="empty"><NumberInput aria-label="Hours empty" unit="hours" placeholder="24" /></Cell>
          </Row>
          <Row name="Long text">
            <Cell state="normal"><Textarea aria-label="Notes" rows={3} defaultValue={"one line\nanother line"} /></Cell>
            <Cell state="focus"><Textarea aria-label="Notes focus" rows={3} defaultValue="one line" data-demo="focus" /></Cell>
            <Cell state="read-only"><Textarea aria-label="Notes read-only" rows={3} value="one line" readOnly /></Cell>
            <Cell state="off"><Textarea aria-label="Notes off" rows={3} value="one line" disabled /></Cell>
          </Row>
          <Row name="Select (native)">
            <Cell state="normal"><NativeSelect aria-label="How often" options={PICKS} value={pick} onChange={(e) => setPick(e.target.value)} /></Cell>
            <Cell state="hover"><NativeSelect aria-label="How often hover" options={PICKS} defaultValue="weekly" data-demo="hover" /></Cell>
            <Cell state="focus"><NativeSelect aria-label="How often focus" options={PICKS} defaultValue="weekly" data-demo="focus" /></Cell>
            <Cell state="read-only"><NativeSelect aria-label="How often read-only" options={PICKS} value="weekly" readOnly /></Cell>
            <Cell state="off"><NativeSelect aria-label="How often off" options={PICKS} value="weekly" disabled /></Cell>
            <Cell state="error"><NativeSelect aria-label="How often error" options={PICKS} defaultValue="never" invalid /></Cell>
            <Cell state="empty"><NativeSelect aria-label="How often empty" options={[["", "Nothing to choose yet"]]} value="" disabled /></Cell>
          </Row>
          <Row name="Checkbox (native)">
            <Cell state="normal"><Checkbox label="Unticked" /><Checkbox label="Ticked" defaultChecked /></Cell>
            <Cell state="hover"><Checkbox label="Unticked" data-demo="hover" /><Checkbox label="Ticked" defaultChecked data-demo="hover" /></Cell>
            <Cell state="focus"><Checkbox label="Ticked" defaultChecked data-demo="focus" /></Cell>
            <Cell state="read-only"><Checkbox label="Unticked" readOnly checked={false} /><Checkbox label="Ticked" readOnly checked /></Cell>
            <Cell state="off"><Checkbox label="Unticked" disabled /><Checkbox label="Ticked" disabled defaultChecked /></Cell>
            <Cell state="error"><Checkbox label="Needed" invalid /></Cell>
          </Row>
          <Row name="Switch">
            <Cell state="normal"><div className="flex gap-gap"><Switch on={false} label="Off sample" /><Switch on label="On sample" /></div></Cell>
            <Cell state="hover"><div className="flex gap-gap"><Switch on={false} label="Off hover" data-demo="hover" /><Switch on label="On hover" data-demo="hover" /></div></Cell>
            <Cell state="focus"><Switch on label="On focus" data-demo="focus" /></Cell>
            <Cell state="read-only"><div className="flex gap-gap"><Switch on={false} label="Off read-only" readOnly /><Switch on label="On read-only" readOnly /></div></Cell>
            <Cell state="off"><div className="flex gap-gap"><Switch on={false} label="Off off" disabled /><Switch on label="On off" disabled /></div></Cell>
          </Row>
          <Row name="One of a few">
            <Cell state="normal"><Segmented label="Count" options={segs} value={seg} onPick={setSeg} /></Cell>
            <Cell state="hover"><Segmented label="Count hover" options={segs} value="two" demo="hover" /></Cell>
            <Cell state="focus"><Segmented label="Count focus" options={segs} value="two" demo="focus" /></Cell>
            <Cell state="read-only"><Segmented label="Count read-only" options={segs} value="two" readOnly /></Cell>
            <Cell state="off"><Segmented label="Count off" options={segs} value="two" disabled /></Cell>
            <Cell state="one option off"><Segmented label="Count, one off" value={seg} onPick={setSeg}
              options={segs.map(([v, t]) => ({ value: v, label: t, disabled: v === "three" }))} /></Cell>
          </Row>
          <Row name="A labelled field">
            <Cell state="hint"><Field label="Name" hint="Letters, digits and dashes."><Input defaultValue="builder" /></Field></Cell>
            <Cell state="error"><Field label="Name" problem="A name holds letters, digits and dashes."><Input defaultValue="two words" /></Field></Cell>
            <Cell state="off"><Field label="Name" hint="Only the owner changes it."><Input value="builder" disabled /></Field></Cell>
          </Row>
        </Section>

        <Section title="A setting">
          <Row name="Setting field (from /api/where)">
            <Cell state="normal"><SettingField file="lifecycle.yml" at="timeouts.review" where={SAMPLE_WHERE} /></Cell>
            <Cell state="pick"><SettingField file="lifecycle.yml" at="merge" where={PICK_WHERE} /></Cell>
            <Cell state="read-only"><SettingField file="lifecycle.yml" at="timeouts.review" where={SAMPLE_WHERE} readOnly /></Cell>
            <Cell state="off"><SettingField file="lifecycle.yml" at="timeouts.review" where={SAMPLE_WHERE} off="no-stack" /></Cell>
            <Cell state="error"><SettingField file="lifecycle.yml" at="timeouts.review" where={SAMPLE_WHERE} value={0} problem="The review timeout is at least 1 hour." /></Cell>
            <Cell state="loading"><SettingField file="lifecycle.yml" at="timeouts.review" /></Cell>
            <Cell state="refused"><SettingField file="lifecycle.yml" at="timeouts.review" error="lifecycle.yml has no key timeouts.reviews." /></Cell>
            <Cell state="not set"><SettingField file="lifecycle.yml" at="timeouts.review" where={{ ...SAMPLE_WHERE, value: null, counts: null, layers: [] }} /></Cell>
          </Row>
        </Section>

        <Section title="A setting's kinds">
          <Row name="Every kind a schema names">
            {KINDS.map(([name, w]) => <Cell key={name} state={name}><SettingField file={w.file} at={w.at} where={w} /></Cell>)}
          </Row>
          <Row name="When / then / why, read-only">
            <Cell state="locked, numbered"><RulesTable caption="Sample merge check" numbered rows={OWN_ROWS} /></Cell>
            <Cell state="each row's rule"><RulesTable caption="Sample trigger rows" locks={false}
              rows={TRIGGER_ROWS.map((r, i) => ({ ...r, under: <RuleRef rule={{ file: "shift.yml", key: `triggers.sev1.rows[${i}]` }} /> }))} /></Cell>
            <Cell state="stacked on a phone"><RulesTable caption="Sample trigger rows, stacked" locks={false} stack rows={TRIGGER_ROWS} /></Cell>
          </Row>
          <Row name="Every kind, off">
            {KINDS.map(([name, w]) => <Cell key={name} state={`${name}, off`}><SettingField file={w.file} at={w.at} where={w} off="no-stack" /></Cell>)}
          </Row>
        </Section>

        <Section title="A setting's change">
          <Row name="The change under its field">
            {CHANGES.map(([name, change]) => <Cell key={name} state={name}><SettingChange change={change} file="lifecycle.yml" onDiscard={() => {}} /></Cell>)}
          </Row>
          <Row name="Open as a pull request">
            <Cell state="normal"><FilePr entry={() => ({ path: "lifecycle.yml", hash: "0" })} what="lifecycle.yml timeouts.review" ready done={() => {}} /></Cell>
            <Cell state="empty"><FilePr entry={() => ({ path: "lifecycle.yml", hash: "0" })} what="lifecycle.yml timeouts.review" ready={false} empty="Change the value until the check passes." done={() => {}} /></Cell>
            <Cell state="asking"><FilePr entry={() => ({ path: "lifecycle.yml", hash: "0" })} what="lifecycle.yml timeouts.review" ready asked={{ path: "lifecycle.yml", hash: "0" }} done={() => {}} /></Cell>
          </Row>
        </Section>

        <Section title="Who does the work">
          <Row name="Roles and the agent behind each">
            <Cell state="roles that may build"><RoleCards roles={ROLES} verb="build" /></Cell>
            <Cell state="no role may"><RoleCards roles={ROLES} verb="ship" /></Cell>
            <Cell state="the agent behind each"><AgentsOf names={["Builder", "Reviewer", "Planner"]} agents={AGENTS} /></Cell>
          </Row>
        </Section>

        <Section title="A path, its layers and the chosen step">
          <Card data-kit-row="Path">
            <h3 className="m-0 text-subheading">Path</h3>
            <PathView label="Sample stages" steps={STEPS.map((x, i) => ({ ...x, on: i === step, pick: () => setStep(i) }))} />
            <div className="grid grid-cols-1 gap-card roomy:grid-cols-2">
              <Cell state="hover"><PathView label="Sample stages hover" steps={STEPS.map((x, i) => ({ ...x, pick: () => {}, demo: i === 0 ? "hover" : undefined }))} /></Cell>
              <Cell state="focus"><PathView label="Sample stages focus" steps={STEPS.map((x, i) => ({ ...x, pick: () => {}, demo: i === 1 ? "focus" : undefined }))} /></Cell>
              <Cell state="read-only"><PathView label="Sample stages read-only" steps={STEPS} /></Cell>
              <Cell state="asks, changed, optional"><PathView label="Sample stages marked" steps={STEPS.map((x, i) => ({ ...x, on: false, asks: i === 0, changed: i === 2, opt: i === 1, pick: () => {} }))} /></Cell>
              <Cell state="mini: a strip, one line a step"><PathView label="Sample incident states" mini steps={["Open", "Triaging", "Waiting", "Resolved", "Closed"].map((n, i) => ({
                kind: i < 2 ? "Was" : i === 2 ? "Now" : "", name: n, sub: i < 3 ? "Ann Smith" : "", ev: i < 3 ? `${3 - i} h` : null, on: i === 2 }))} /></Cell>
            </div>
          </Card>
          <Row name="Layers, Advanced, Edit rules">
            <Cell state="layers"><div className="flex flex-wrap gap-gap"><Layer kind="decide" /><Layer kind="connect" /><Layer kind="core" /><Layer kind="ev">How it goes</Layer></div></Cell>
            <Cell state="where a value comes from">
              <ValueFrom from={{ layer: "team", file: "playbooks.yml", key: "stages.build.ends", set: true }} />
              <ValueFrom what="cap" from={{ layer: "default pack", file: "prices.yml", key: "caps.agents.month", set: false }} />
            </Cell>
            <Cell state="folded"><Advanced id="kit-states" title="your stages" sub="One table of every stage."><p className="m-0">The table.</p></Advanced></Cell>
            <Cell state="a plain fold"><Fold id="kit-states-fold" title="The request template" sub="What a request of this playbook starts with."><p className="m-0">The template.</p></Fold></Cell>
            <Cell state="a long title"><Fold id="kit-states-fold-long" title="Each kind in full: days kept, closed rows, what goes tonight and the rule of each kind"
              sub=".mandately/roles/reviewers/security-reviewer.md front.capacity"><p className="m-0">The table.</p></Fold></Cell>
            <Cell state="edit rules"><div className="flex flex-wrap gap-gap"><EditRules editing={false} onToggle={() => {}} /><EditRules editing onToggle={() => {}} /></div></Cell>
            <Cell state="off"><SampleSession.Provider value={AS_CARA}><EditRules editing={false} onToggle={() => {}} /></SampleSession.Provider></Cell>
          </Row>
          <Detail kind="A project's stage" name="New development" about="New work: its outcome items are built, each by its playbook." files={["playbooks.yml"]}
            cols={[<><Layer kind="decide" /><ColHead label="Ends" question="What ends it, and whose word" /><DetailFact label="Ends on"><code>live</code></DetailFact></>,
              <><Layer kind="decide" /><ColHead label="Turns on" question="What it turns on below" /><p className="hint m-0 text-small text-muted">Nothing extra.</p></>,
              <><Layer kind="connect" /><ColHead label="Board" question="Where a project's stage lives" /><p className="m-0">Multica projects</p></>]}
            wide={<DetailWide><Advanced id="kit-states-detail" title="your stages" sub="One table of every stage."><p className="m-0">The table.</p></Advanced></DetailWide>} />
        </Section>

        <Section title="Parts">
          <Row name="Tabs">
            <Cell state="normal"><Tabs label="Sample tabs" value={tab} onValueChange={setTab} tabs={[{ value: "open", label: "Open", count: 3 }, { value: "closed", label: "Closed" }]} /></Cell>
            <Cell state="hover"><Tabs label="Sample tabs hover" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", demo: "hover" }]} /></Cell>
            <Cell state="focus"><Tabs label="Sample tabs focus" value="open" tabs={[{ value: "open", label: "Open", demo: "focus" }, { value: "closed", label: "Closed" }]} /></Cell>
            <Cell state="off"><Tabs label="Sample tabs off" value="open" tabs={[{ value: "open", label: "Open" }, { value: "closed", label: "Closed", disabled: true }]} /></Cell>
            <Cell state="wrapped"><Tabs label="Sample tabs wrapped" value="off" wrap tabs={WRAPPED_TABS} /></Cell>
            <Cell state="whom it waits on"><Summary value={waits} onFilter={setWaits} figures={[{ n: 4, words: "released items" },
              { n: 2, words: "wait on a person", filter: "person", tone: "warn" }, { n: 1, words: "waits on an agent", filter: "agent" }]} />
              <Groups label="Sample released work" scope="kit-states" only={waits} head={<ColumnHeads lead="Item" columns={[{ head: "Waiting", className: "w-control" }]} />}
                groups={[{ key: "person", name: "Waits on a person", count: 2, children: <NoneHere>The 2 rows that wait on a person.</NoneHere> },
                  { key: "agent", name: "Waits on an agent", count: 1, children: <NoneHere>The row that waits on an agent.</NoneHere> },
                  { key: "rule", name: "Held by a rule", count: 0, folded: true, children: <NoneHere>Nothing is held by a rule.</NoneHere> }]} /></Cell>
          </Row>
          <Row name="Badges and chips">
            <Cell state="tones"><div className="flex flex-wrap gap-gap"><Badge>Neutral</Badge><Badge tone="ok">Passed</Badge><Badge tone="warn">Near its cap</Badge><Badge tone="bad">Refused</Badge></div></Cell>
            <Cell state="chips"><div className="chips flex flex-wrap gap-inline"><Chip>roles/builder.md</Chip><Chip onRemove={() => {}} removeLabel="Take reviewer off">reviewer</Chip></div></Cell>
            <Cell state="empty"><Empty>No chips yet.</Empty></Cell>
          </Row>
          <Row name="Banners and status lines">
            <Cell state="quiet"><Banner quiet title="The watch read the board">2 minutes ago.</Banner></Cell>
            <Cell state="warning"><Banner tone="warn" title="Writes are off">Nothing is written to the board.</Banner></Cell>
            <Cell state="error"><Banner tone="bad" title="The stack does not answer">The page reads again in a minute.</Banner></Cell>
            <Cell state="titled card"><TitledCard title="Deploys per week" data-part="sample"><Hint>Counted from the ship rows.</Hint></TitledCard></Cell>
            <Cell state="hint"><p className="m-0 font-semibold">Deploys per week</p><Hint>Counted from the ship rows of the last 8 weeks.</Hint></Cell>
            <Cell state="status"><Status tone="ok">Saved.</Status><Status tone="warn">Near its cap.</Status><Status tone="bad">Refused: no right.</Status></Cell>
          </Row>
          <Row name="Inline confirm">
            <Cell state="asking"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" /></Cell>
            <Cell state="loading"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" sending /></Cell>
            <Cell state="error"><InlineConfirm question="Hold WX-3 until a later word?" yes="Hold it" refused="The board refused the word: WX-3 is closed." /></Cell>
          </Row>
          <Row name="Not built, not read">
            <Cell state="not built"><NotBuilt label="Add a milestone" keyName="milestones" what="milestones on a project" issue="STK-3822" /></Cell>
            <Cell state="not built, alone"><NotBuiltSays what="issue age and burn-up" issue="STK-3667" /></Cell>
            <Cell state="not read"><NotRead run="mand inbox" /></Cell>
            <Cell state="as of"><AsOf iso="2026-11-26T14:05:00Z" /></Cell>
          </Row>
          <Row name="The rule that decides it">
            {/* a rules file links its docs page (DocsLink, row 2.118), from the sample session's `rules_docs` */}
            <Cell state="normal"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "classes.yml", key: "classes.C.merge" }} /></SampleSession.Provider></Cell>
            <Cell state="with its definition"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "core/metrics.py", key: "release_to_done_median_h" }} said="median hours from release to done" /></SampleSession.Provider></Cell>
            <Cell state="with a why"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "roles/builder.md", key: "capacity" }} sep=": " said="2 of 2 slots taken" /></SampleSession.Provider></Cell>
            <Cell state="with its name"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "people.yml", key: "roles.release" }} name="command.release" /></SampleSession.Provider></Cell>
            <Cell state="a long path"><SampleSession.Provider value={AS_BO}><RuleRef as="p" rule={{ file: ".mandately/roles/reviewers/security-reviewer.md", key: "front.capacity" }} /></SampleSession.Provider></Cell>
            <Cell state="a skill"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "skills/review/SKILL.md", key: "name" }} /></SampleSession.Provider></Cell>
            <Cell state="no docs page"><SampleSession.Provider value={AS_BO}><RuleRef rule={{ file: "standards.yml", key: "rows" }} /></SampleSession.Provider></Cell>
            <Cell state="inside a link"><SampleSession.Provider value={AS_BO}><LinkCard to="/inbox" data-kit-docs-inside=""><RuleRef rule={{ file: "people.yml", key: "roles.release" }} /></LinkCard></SampleSession.Provider></Cell>
            <Cell state="inside a button"><SampleSession.Provider value={AS_BO}><button type="button" data-kit-docs-button=""><RuleRef rule={{ file: "lifecycle.yml", key: "asks" }} /></button></SampleSession.Provider></Cell>
            <Cell state="a file in Files"><SampleSession.Provider value={AS_BO}><FileLink path="people.yml">people.yml</FileLink></SampleSession.Provider></Cell>
          </Row>
          <Row name="Prose (Markdown as elements)">
            <Cell state="markdown"><Prose text={PROSE_SAMPLE} /></Cell>
            <Cell state="one line"><Prose text="Builds what an issue asks." /></Cell>
          </Row>
          <Row name="Diff">
            <Cell state="normal"><Diff lines={DIFF} /></Cell>
            <Cell state="headers and an empty line"><Diff lines={DIFF_FILE} /></Cell>
            <Cell state="empty"><Empty>No change.</Empty></Cell>
          </Row>
        </Section>

        <Section title="Frames">
          <Row name="A frame beside its frame before">
            <Cell state="normal"><FramePair name="s-now.png" title="/ at 390 px" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
              before={{ caption: "Before", src: SAMPLE_FRAME_BEFORE }}><Hint>1 of 384 pixels changed, in row 9.</Hint></FramePair></Cell>
            <Cell state="loading"><FramePair name="s-loading.png" title="Loading" now={{ caption: "Now", loading: true }}
              before={{ caption: "Before", loading: true }} /></Cell>
            <Cell state="error"><FramePair name="s-missing.png" title="Not given" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
              before={{ caption: "Before", missing: "Your board did not give this frame." }} /></Cell>
            <Cell state="empty"><FramePair name="s-none.png" title="No frame before" now={{ caption: "Now", src: SAMPLE_FRAME_NOW }}
              before={null} none="No frame before: no look on this work was answered before." /></Cell>
          </Row>
        </Section>

        <Section title="Numbers and bars">
          <Card data-kit-row="Number tiles">
            <h3 className="m-0 text-subheading">Number tiles</h3>
            <Metrics>
              <Metric label="Held for a word" value="2" sub="oldest 40 min" />
              <Metric label="Release to done" value="Not measured" none sub="Nothing in this period counts toward it yet" />
              <Metric label="Merges today" value="0" sub="0 alone, 0 on a go" />
            </Metrics>
          </Card>
          <Row name="Bars per week">
            <Cell state="a baseline">
              <WeekBars label="Sample weeks with a baseline" baseline={{ share: 0.6, label: "baseline 6" }}
                bars={[["W44", 4], ["W45", 10], ["W46", 0], ["W47", 7]].map(([w, n]) => ({ key: String(w), label: w, value: n, share: Number(n) / 10 }))} />
            </Cell>
            <Cell state="done of each">
              <WeekBars label="Sample weeks, done of each list"
                bars={[["W45", 1, 4], ["W46", 3, 5], ["W47", 5, 5]].map(([w, d, s]) => ({ key: String(w), label: w, value: `${d}/${s}`,
                  share: Number(s) / 5, done: Number(d) / Number(s), aria: `${w}: ${d} of ${s} done` }))} />
            </Cell>
            <Cell state="all zero">
              <WeekBars label="Sample weeks, all zero" bars={["W46", "W47"].map((w) => ({ key: w, label: w, value: 0, share: 0 }))} />
            </Cell>
            <Cell state="loading"><Skeleton lines={3} /></Cell>
          </Row>
          <Row name="A list of bars">
            <Cell state="normal">
              <BarList label="Sample hours in each state" bars={[["in progress", 18], ["in review", 6], ["waiting for a go", 0]].map(([s, h]) => ({
                key: String(s), label: s, value: `${h} h`, share: Number(h) / 18 }))} />
            </Cell>
            <Cell state="quiet">
              <BarList label="Sample hours, a baseline beside this week" bars={[["baseline", 9, true], ["W47", 4, false]].map(([w, h, q]) => ({
                key: String(w), label: w, value: `${h} h`, share: Number(h) / 9, quiet: Boolean(q) }))} />
            </Cell>
            <Cell state="not measured">
              <BarList label="Sample hours, one week not measured" bars={[["baseline", 9, 9], ["W46", null, null], ["W47", 4, 4]].map(([w, h, n]) => ({
                key: String(w), label: w, value: h === null ? "Not measured" : `${h} h`, share: n === null ? null : Number(n) / 9 }))} />
            </Cell>
            <Cell state="empty"><Empty>No spell in a state ended this week.</Empty></Cell>
          </Row>
          <Row name="Meter">
            <Cell state="normal">
              <Meter label="Sample budget: 120 of 400 USD, warn at 320" value={0.3}
                marks={[{ at: 0.8, name: "warn", tone: "warn" }, { at: 1, name: "cap" }]} />
            </Cell>
            <Cell state="warning">
              <Meter label="Sample budget: 340 of 400 USD, on pace for 520" value={340 / 520} tone="warn"
                marks={[{ at: 320 / 520, name: "warn", tone: "warn" }, { at: 400 / 520, name: "cap" }, { at: 1, name: "pace", tone: "muted" }]} />
            </Cell>
            <Cell state="past its cap">
              <Meter label="Sample budget this month against its 400 USD" value={1} tone="bad" now={460} max={400}
                marks={[{ at: 0.8, name: "warn", tone: "warn" }]} />
            </Cell>
          </Row>
          <Row name="One bar split in parts">
            <Cell state="normal">
              <SplitBar label="Sample open work in each state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 12 }, { key: "admitted", label: "admitted", n: 3, warn: 1, warns: "late" }, { key: "building", label: "building", n: 7, warn: 2, warns: "late" }, { key: "built", label: "built", n: 0 }, { key: "merged", label: "merged", n: 1 }]} />
            </Cell>
            <Cell state="one part">
              <SplitBar label="Sample open work, one state" empty="Nothing is open." parts={[{ key: "filed", label: "filed", n: 4, warn: 4, warns: "late" }]} />
            </Cell>
            <Cell state="empty">
              <SplitBar label="Sample open work, none" empty="Nothing is open." parts={[]} />
            </Cell>
          </Row>
        </Section>

        <Section title="People and words">
          <Row name="A person's word">
            <Cell state="normal"><Word {...DOWN} say={said} /></Cell>
            <Cell state="asking"><Word {...DOWN} demo="asking" say={said} /></Cell>
            <Cell state="loading"><Word {...DOWN} demo="sending" say={said} /></Cell>
            <Cell state="error"><Word {...DOWN} demo={{ refused: "Only Ann Smith may stop it, as people.yml boxes and roles.box say." }} say={said} /></Cell>
            <Cell state="said"><Word {...DOWN} said="2026-11-26T14:05:00Z" say={said} /></Cell>
            <Cell state="primary"><Word word="release" label="Release" target="WX-1" does="Agents get new items again." primary say={said} /></Cell>
            <Cell state="may not"><SampleSession.Provider value={AS_CARA}><Word word="release" label="Release" target="WX-1" right="release" /></SampleSession.Provider></Cell>
            <Cell state="off"><Word {...DOWN} /></Cell>
          </Row>
          <Row name="A feed card (the Inbox's, Overview's What is off)">
            <Cell state="an ask"><FeedCard tag="Your go" label="Your go WX-3" head={<IssueRef issue="WX-3" />} aside={<span className="hint text-small text-muted">2 h</span>}
              title="Merge the export change" due={<FeedDue>If no answer: it waits.</FeedDue>} acts={<Button tone="primary">Go</Button>}
              why={<RuleTip rule={{ file: "classes.yml", key: "go" }} />}><p className="m-0">A held path changed.</p></FeedCard></Cell>
            <Cell state="late: amber"><FeedCard tag="Work past its time limit" tone="warn" label="Late WX-4" head={<IssueRef issue="WX-4" />}
              title="Fix the sign-in" due={<FeedDue>Clears when a pass of the watch no longer finds it.</FeedDue>} acts={<Button tone="ghost">Open WX-4</Button>} /></Cell>
            <Cell state="broke: red"><FeedCard tag="Main is red" tone="bad" label="Main is red" title="`ci` in api, failure since 18:40"
              box={<p className="m-0 text-small">Flaky on main: `ci` in web, 2 times.</p>} acts={<Button tone="ghost">Pull requests</Button>} /></Cell>
          </Row>
          <Row name="Label and row">
            <Cell state="label"><Label>Jobs the runner took</Label></Cell>
            <Cell state="row"><KitRow><Button>Edit rules</Button><span className="hint text-small text-muted">Opens Settings, Company, Zones.</span></KitRow></Cell>
            <Cell state="row, spread"><KitRow className="justify-between"><span className="font-semibold">build</span><Badge tone="ok">free</Badge></KitRow></Cell>
          </Row>
          <Row name="People and agents">
            <Cell state="person"><Who name="Ann Smith" /></Cell>
            <Cell state="agent online"><Who name="Builder" kind="agent" online /></Cell>
            <Cell state="agent offline"><Who name="Planner" kind="agent" online={false} sub="in builders" /></Cell>
            <Cell state="marks"><span className="inline-flex gap-inline"><Who name="Ann Smith" mark /><Who name="Builder" kind="agent" online mark /></span></Cell>
          </Row>
          <Row name="The first run's note (the shell's)">
            <Cell state="a piece missing"><FirstRunNote view="area:upgrade" home="Integrations" onOpen={() => {}}
              fills="Read from your ledger and your rules now. A new version shows here what it changes once you install it."
              missing={{ key: "protection", says: "First missing: branch protection.", fix: "On your stack's page, an owner opens Integrations, Merge check, and requires it on main.", command: null, rule: "cli/ready.py `check`, by the setup check (`mand ready`)" }} /></Cell>
            <Cell state="a command to run"><FirstRunNote view="area:files" home="Integrations" onOpen={() => {}}
              fills="Every rules file shows now, as merged on main. Each file's versions fill as you merge changes to it."
              missing={{ key: "wake", says: "First missing: the wake hook.", fix: "To add it now, run mand wake install as the user that runs the daemon.", command: "mand wake install", rule: "cli/ready.py `check`, by the setup check (`mand ready`)" }} /></Cell>
            <Cell state="nothing missing"><FirstRunNote view="area:you" fills="Your settings are yours from your first sign-in. Asks reach you once your rules are on, after the watch week." /></Cell>
          </Row>
          <Row name="Make the control issue">
            <Cell state="normal"><MakeControl make={() => new Promise((ok) => setTimeout(ok, 400))} /></Cell>
            <Cell state="error on yes"><MakeControl make={() => new Promise((_, no) => setTimeout(() => no(new Error("Your board refused the new issue: the token may not file issues.")), 400))} /></Cell>
            <Cell state="may not"><SampleSession.Provider value={AS_CARA}><MakeControl /></SampleSession.Provider></Cell>
          </Row>
          <Row name="Issues, rights and read-only">
            <Cell state="issue linked"><SampleSession.Provider value={AS_BO}><IssueRef issue="WX-3" /></SampleSession.Provider></Cell>
            <Cell state="issue plain"><IssueRef issue="WX-3" /></Cell>
            <Cell state="may not"><SampleSession.Provider value={AS_CARA}><MayNot label="Ship" right="ship" what="say ship" /></SampleSession.Provider></Cell>
            <Cell state="nobody may"><SampleSession.Provider value={AS_CARA}><MayNot label="Go" right="go" what="say go" /></SampleSession.Provider></Cell>
            <Cell state="read-only"><SampleSession.Provider value={AS_CARA}><ReadOnlySays /><Button startsChange>Edit rules</Button></SampleSession.Provider></Cell>
            <Cell state="may change"><SampleSession.Provider value={AS_BO}><Button startsChange>Edit rules</Button></SampleSession.Provider></Cell>
          </Row>
        </Section>

        <Section title="Long values">
          <p className="hint m-0 text-small text-muted">Each part that draws a person's or the stack's words, with one long value that never breaks: none may push the page sideways at a phone's width.</p>
          <Row name="Long values">
            <Cell state="chips setting"><SettingField file="people.yml" at="agents" where={LONG_CHIPS} /></Cell>
            <Cell state="text setting"><SettingField file="people.yml" at="timezone" where={LONG_TEXT} /></Cell>
            <Cell state="pick setting"><SettingField file="classes.yml" at="default" where={LONG_PICK} /></Cell>
            <Cell state="badge and chip"><div className="grid min-w-0 gap-inline"><Badge>{LONG}</Badge><Chip>{LONG}</Chip></div></Cell>
            <Cell state="who"><div className="grid min-w-0 gap-inline"><Who name={LONG} id={LONG} /><Who name={LONG} kind="agent" online /></div></Cell>
            <Cell state="issue"><IssueRef issue="PAYMENTS-104857" /></Cell>
            <Cell state="dotted rule key"><RuleRef rule={{ file: "lifecycle.yml", key: "params.filing.needs.change.request.before.its.first.review" }} as="p" /></Cell>
            <Cell state="rule and value from"><div className="grid min-w-0 gap-inline"><RuleRef rule={{ file: LONG_PATH, key: LONG }} as="p" /><ValueFrom from={{ layer: "team", file: LONG_PATH, key: LONG, set: false }} /></div></Cell>
            <Cell state="not built"><NotBuiltSays what={LONG} issue="WX-58" /></Cell>
            <Cell state="metric"><Metrics><Metric label={LONG} value={LONG} sub={LONG} /></Metrics></Cell>
            <Cell state="bars"><BarList label="Sample long labels" bars={[{ key: "a", label: LONG, value: "18 h", share: 1 }, { key: "b", label: "short", value: "2 h", share: 0.1 }]} /></Cell>
            <Cell state="bars in a narrow card"><Card><BarList label="Sample cost per agent" bars={[{ key: "p", label: "planner@wexby.test", value: "0.42 USD", share: 1 },
              { key: "b", label: "builder@wexby.test", value: "0.08 USD", share: 0.2 }]} /></Card></Cell>
            <Cell state="prose"><Prose text={`${LONG_PATH} and \`${LONG}\` in one line`} /></Cell>
            <Cell state="table cell"><Table head={["Name", "Value"]} caption="Sample long cells"><tr><td>{LONG}</td><td>{LONG_PATH}</td></tr></Table></Cell>
            <Cell state="a word on the record"><Card className="gap-0 p-0 wide:p-0"><SaidRow w={{ ...SAMPLE_SAID[0], name: LONG, issue: "PAYMENTS-104857", reason: LONG }} /></Card></Cell>
            <Cell state="links out"><LinksOut detail={{ board: LONG, ledger: LONG }} /></Cell>
            <Cell state="an item's page"><SampleItem name={LONG} long={LONG} /></Cell>
            <Cell state="a pull request opened"><PrOpened r={{ pull_request: "wexby/api#57", title: LONG, url: "#", held: true }} /></Cell>
          </Row>
        </Section>

        <Section title="Where the detail lives, and the record of words">
          <Card data-kit-row="Where the detail lives">
            <LinksOut detail={{ board: "3 open issues", hatchet: "12 jobs", grafana: "6 dashboards", ledger: "1,204 rows" }} />
          </Card>
          <Card data-kit-row="The record of words">
            <h3 className="m-0 text-subheading">The record of words</h3>
            <Card className="gap-0 p-0 wide:p-0">{SAMPLE_SAID.map((w) => <SaidRow key={w.id} w={w} />)}</Card>
          </Card>
          <Row name="A pull request opened">
            <Cell state="waits for go"><PrOpened r={{ pull_request: "wexby/api#12", title: "Rules: connections.yml git.deploys", url: "#", held: true }} /></Cell>
            <Cell state="the merge check decides"><PrOpened r={{ pull_request: "wexby/api#13", title: "Rules: classes.yml C.merge" }} /></Cell>
          </Row>
        </Section>

        <Section title="A screen's read">
          <Row name="Read (the states a screen cannot leave out)">
            <Cell state="loading"><SampleRead mode="loading" /></Cell>
            <Cell state="shown"><SampleRead mode="shown" /></Cell>
            <Cell state="read again"><SampleRead mode="shown" again /></Cell>
            <Cell state="empty"><SampleRead mode="empty" /></Cell>
            <Cell state="error"><SampleRead mode="error" /></Cell>
            <Cell state="not read"><SampleRead mode="local" /></Cell>
          </Row>
          <Row name="An item's own page (ItemPage)">
            <Cell state="shown, its second tab"><SampleItem name="Growth" /></Cell>
            <Cell state="not read"><SampleItem name="Growth" local /></Cell>
          </Row>
          <Row name="A screen of one read (ReadScreen)">
            <Cell state="shown, with Read again"><SampleScreen local={false} /></Cell>
            <Cell state="not read, its own words"><SampleScreen local /></Cell>
          </Row>
          <Card data-kit-row="Table">
            <h3 className="m-0 text-subheading">Table</h3>
            <Table head={["Issue", "State", "Waits on"]} caption="Sample rows">
              <tr><td>WX-3</td><td><Badge tone="warn">Held</Badge></td><td>Ann Kim</td></tr>
              <tr><td>WX-7</td><td><Badge tone="ok">Merged</Badge></td><td>Nobody</td></tr>
            </Table>
            <Cell state="wide: it scrolls inside its own box">
              <Table data-kit-wide="" head={["Issue", "State", "Waits on", "Playbook", "Phase", "Class", "Opened", "Last word"]} caption="Sample wide rows">
                <tr><td>WX-3</td><td><Badge tone="warn">Held</Badge></td><td>Ann Kim</td><td>change</td><td>in_review</td><td>C</td><td>2026-11-19</td><td>release, by Ann Kim</td></tr>
                <tr><td>WX-7</td><td><Badge tone="ok">Merged</Badge></td><td>Nobody</td><td>defect</td><td>done</td><td>D</td><td>2026-11-20</td><td>go, by Bo Lind</td></tr>
              </Table>
            </Cell>
            <div className="grid grid-cols-1 gap-card wide:grid-cols-3">
              <Cell state="loading"><Table head={["Issue", "State"]}><TableState columns={2} state="loading" /></Table></Cell>
              <Cell state="empty"><Table head={["Issue", "State"]}><TableState columns={2} state="empty"><Empty>Nothing waits here.</Empty></TableState></Table></Cell>
              <Cell state="error"><Table head={["Issue", "State"]}><TableState columns={2} state="error"><ErrorState error="The stack refused this read." /></TableState></Table></Cell>
            </div>
          </Card>
        </Section>

        <Section title="Over the page">
          <Row name="Dialog, drawer, toast">
            <Cell state="dialog"><Button onClick={() => setDialog(true)} data-open-dialog="">Open the dialog</Button></Cell>
            <Cell state="drawer"><Button onClick={() => setDrawer(true)} data-open-drawer="">Open the drawer</Button></Cell>
            <Cell state="toast"><Button data-open-toast="" onClick={() => {
              toasts.add({ title: "Saved", description: "The draft is kept." });
              toasts.add({ title: "Refused", description: "The board refused the word.", type: "error" });
            }}>Show 2 toasts</Button></Cell>
          </Row>
          <Row name="A press that asks first">
            <Cell state="closed"><Confirm label="Propose" tone="primary" open={false} onOpenChange={() => {}} onYes={() => {}} yes="Open the pull request" question="Propose it?" /></Cell>
            <Cell state="refused"><Confirm label="Rerun" open={false} onOpenChange={() => {}} onYes={() => {}} yes="Rerun" question="Rerun it?" refused="The sign-in is not proven yet." /></Cell>
            <Cell state="off"><Confirm label="Propose" tone="primary" disabled open={false} onOpenChange={() => {}} onYes={() => {}} yes="Open the pull request" question="Propose it?" /></Cell>
          </Row>
          <Row name="The rules' state">
            <Cell state="rules on"><StatePill watch={{ state: "on", badge: "Rules on", sub: "the watch read the board just now" }} states={[]} /></Cell>
            <Cell state="a hold, with Release"><StatePill watch={{ state: "hold", badge: "Hold · new work waits", control: "WX-1",
              hold: { by: "Ann Smith", at: "2026-11-26T14:05:00Z" } }} states={[]} say={said} /></Cell>
          </Row>
          <Card data-kit-row="Rules forming">
            <h3 className="m-0 text-subheading">Rules forming</h3>
            <FormingList rows={SAMPLE_FORMING} none="" state="read" />
            <div className="grid grid-cols-1 gap-card wide:grid-cols-3">
              <Cell state="reading"><FormingList rows={[]} none="" state="reading" /></Cell>
              <Cell state="nothing forming"><FormingList rows={[]} none="Nothing is forming: no answer was given 3 times." state="read" /></Cell>
              <Cell state="failed"><FormingList rows={[]} none="" state={{ error: "The stack refused this read: its ledger is busy." }} /></Cell>
            </div>
          </Card>
          <Row name="A drawer with its own address">
            {SAMPLE_ITEMS.map(([item, words]) => (
              <Cell key={item} state={item}>
                <DrawerLink drawer={detail} item={item} data-sample-item={item}
                  className="text-accent underline underline-offset-2 hovered:text-accent-hover">{words}</DrawerLink>
              </Cell>
            ))}
          </Row>
          <DetailDrawer drawer={detail} name="sample" kicker="Project" title={(item) => SAMPLE_ITEMS.find(([i]) => i === item)?.[1] || item}
            about="A sample item: its address is this page's and its name.">
            {() => (
              <>
                <Metrics>
                  <Metric label="Outcome items" value="3/5" sub="2 left" />
                  <Metric label="Stage" value="Build" sub="since Monday" />
                </Metrics>
                <p className="m-0 text-muted">Back closes it; a link to its address opens it.</p>
              </>
            )}
          </DetailDrawer>
          <Dialog open={dialog} onOpenChange={setDialog} title="Discard the draft?" ok="Discard" tone="danger" onOk={() => setDialog(false)}>
            <p className="m-0">Its 2 changes are lost.</p>
          </Dialog>
          <Drawer open={drawer} onOpenChange={setDrawer} kicker="New" title="A new role" about="It is added to the draft." ok="Add the role" onOk={() => setDrawer(false)}>
            <Field label="Name" hint="Letters, digits and dashes."><Input defaultValue="reviewer" /></Field>
            <Field label="Model"><NativeSelect options={[["sonnet", "Sonnet"], ["opus", "Opus"]]} defaultValue="sonnet" /></Field>
          </Drawer>
        </Section>

        <Section title="A rules form (json-editor)">
          <Card data-kit-row="json-editor"><JsonEditorForm schema={SCHEMA} startval={START} /></Card>
        </Section>
      </Page>
      <p className="m-0 text-small text-muted">States: {STATES.join(", ")}.</p>
    </main>
  );
}
