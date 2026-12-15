// Flows > Pull requests and Flows > Incidents on the kit (STK-3723; edited in place, STK-4068): today's flowrules.js
// is the spec, its words, hooks and rules kept. One file: what the two share, then Pull requests, then Incidents.
import * as React from "react";
import { Advanced, ColHead, Fold, ValueFrom, type From, Layer } from "@/kit/advanced";
import { Button, NativeSelect, Input } from "@/kit/controls";
import { BarList } from "@/kit/figures";
import { AppLink, OutLink, useGo } from "@/kit/link";
import { type Kept, ReadScreen } from "@/kit/page";
import { AsOf, Badge, Card, Hint, IssueRef, Label, NotRead, Row, RuleRef, Said, Says, Status, Table, type Tone } from "@/kit/parts";
import { type Step, PathView } from "@/kit/path";
import { WhoLine } from "@/kit/people";
import type { Opened } from "@/kit/pull-request";
import { Setting, type SettingProps, type Where } from "@/kit/setting";
import { RulesTable } from "@/kit/setting-fields";
import { Stages, type Stage, type StageCard } from "@/kit/stages";
import { holderText, useWhoOf, waitSays, klassName, OWN, stageTitle } from "@/lib/flows";
import { useKept } from "@/lib/kept";
import { useRead } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { andList, clockOrDay } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

export default function FlowRules({ view }: ScreenProps) {
  return view === "area:flows-incidents" ? <Incidents /> : <Pulls />;
}

// --- what they share -------------------------------------------------------------------------------------------------
// What Flows > Pull requests and Flows > Incidents share (today's flowrules.js `frSet`, `frHolder`, `frWhoIs`,
// `frWaits`, `frHeld`, `frEnds`, `frStateMore`, `frOpened`): each value one setting in place, with the stack's answer
// its tab reads as it opens (`/api/flows-<screen>-settings?part=<tab>`, `d.part`, the screen's by whether `d` has its
// events), so a redraw asks nothing; who holds a
// state and who that is; when nobody answers; whether a state ends the work; and the rest of a state's keys under
// Advanced.
const LC = "lifecycle.yml", SHIFT = "shift.yml";
type Rule = { file: string; key: string };
type St = {
  name: string; terminal: boolean; owner?: string | null; timeout_h?: number | null; repeat_h?: number | null;
  escalate_to?: string | null; events?: string[]; now?: number;
  from: Record<"owner" | "timeout_h" | "repeat_h" | "escalate_to" | "terminal", From> & { held_by: From | null; escalated: From | null };
};
type Read = Kept & { read: boolean; states: St[]; rules: Record<string, Rule>; part?: string };   // the tab it is drawn on

/** A state's name as a title: `in_review` reads "In review". */

/** One setting in place: the stack's answer from its tab's read (drawn reading until it is in), else the setting
 *  asks for its own (a key the read has none for: an event or a service being added). */
function FrSet({ d, file, at, ...opts }: { d: Read; file: string; at: string[] } & Omit<SettingProps, "file" | "at">) {
  const k = JSON.stringify([file, ...at]), route = "/api/flows-" + ("events" in d ? "pull-requests" : "incidents") + "-settings";
  const sets = useRead<Kept & { settings: Record<string, Where> }>(route, { part: d.part || "" }).data?.settings;
  const version = Object.values(sets || {}).find((w) => w.file === file)?.hash;    // the file as the read saw it
  return <Setting file={file} at={at} where={sets ? sets[k] : null} version={version} keep={`fr ${k}${opts.start !== undefined ? " add" : ""}`} {...opts} />;
}


/** Who holds work in a state, said as core.timeouts reads `owner`: the owner, the assignee, or whoever holds a right. */
function useHolder() {
  const whoOf = useWhoOf();
  return (o?: string | null) => (!o || o === "owner" ? whoOf("owner") : o === "assignee"
    ? { says: "whoever it is assigned to", people: [], agent: null } : whoOf(o));
}

const Holder = ({ o }: { o?: string | null }) => <WhoLine w={useHolder()(o)} data-holder={o || "owner"} />;

/** One value the rules give and nobody changes here: its label, what it is, where it comes from. */
function FrField({ k, label, children, froms = [] }: { k: string; label: string; children: React.ReactNode; froms?: (From | null | undefined)[] }) {
  return (
    <div className="fr-field grid min-w-0 gap-inline" data-field={k}>
      <span className="d-label text-small font-medium">{label}</span>
      {children}
      {froms.filter((f): f is From => !!f).map((f) => <ValueFrom key={f.key} from={f} />)}
    </div>
  );
}

/** Who a holder is, under its setting: the people it names and where they come from (people.yml, STK-3975). */
const WhoIs = ({ k, o, from }: { k: string; o?: string | null; from?: From | null }) =>
  <FrField k={k} label="That is" froms={[from]}><Holder o={o} /></FrField>;

/** Decide: when nobody answers. `timeout_h` asks the holder, `repeat_h` asks again, `escalate_to` asks a role third. */
function Waits({ d, kind, st, what }: { d: Read; kind: string; st: St; what: string }) {
  const key = (k: string) => [kind, "states", st.name, k];
  return (
    <>
      <ColHead label="When nobody answers" question={`How long ${what} may wait here, then whom it asks`} />
      <div data-due={st.name}>
        <FrSet d={d} file={LC} at={key("timeout_h")} title="Due within, hours"
          says={(v) => (v === null ? `No due time: ${what} waits in ${st.name} and nobody is asked.` : `${stageTitle(st.name)} is due within ${v} hours.`)} />
      </div>
      <FrSet d={d} file={LC} at={key("repeat_h")} title="Ask again after, hours"
        says={(v) => (v === null ? "Asked once." : `Asked again ${v} hours after the first ask.`)} />
      <FrSet d={d} file={LC} at={key("escalate_to")} title="Then ask"
        says={(v) => (v === null ? "Nobody else is asked." : `On the third round, ${holderText(String(v))} is asked.`)} />
      {st.escalate_to ? <WhoIs k="escalate_to" o={st.escalate_to} from={st.from.escalated} /> : null}
      <Says data-wait-says={st.name}>{waitSays(st)}</Says>
    </>
  );
}

/** Who holds work in a state, as a setting, with who that is. */
const Held = ({ d, kind, st }: { d: Read; kind: string; st: St }) => (
  <>
    <FrSet d={d} file={LC} at={[kind, "states", st.name, "owner"]} title="Held by"
      says={(v) => (v === null ? "Held by the owner." : `Held by ${holderText(String(v))}.`)} />
    <WhoIs k="owner" o={st.owner} from={st.from.held_by} />
  </>
);

/** Whether a state ends the work, as a switch. */
const Ends = ({ d, kind, st, what }: { d: Read; kind: string; st: St; what: string }) => (
  <div data-ends={st.name} data-ends-now={String(st.terminal)}>
    <FrSet d={d} file={LC} at={[kind, "states", st.name, "terminal"]} title={`Ends the ${what}`}
      says={(v) => (v ? `${stageTitle(st.name)} ends the ${what}: nothing moves it on.` : `${stageTitle(st.name)} does not end the ${what}: it can move on.`)} />
  </div>
);

/** The rest of a state's keys, under Advanced: its category, the holds its waits wait behind, the ask it posts, and for
 *  a change the routes and holds that ask reads, its replies and its own review step. */
function StateMore({ d, kind, st }: { d: Read; kind: string; st: St }) {
  const more = kind === "change" ? [["ask_routes"], ["ask_held"], ["ask_replies"], ["review", "by"], ["review", "rounds"]] : [];
  return (
    <Card>
      <Advanced id={`fr-${kind}-${st.name}`} title={`the rest of ${st.name}`} sub="Its category, what its waits wait behind, the ask it posts.">
        {() => (
          <>
            <Grid>{[["category"], ["unless"], ["ask"], ...more].map((k) => <FrSet key={k.join(".")} d={d} file={LC} at={[kind, "states", st.name, ...k]} />)}</Grid>
            <Hint>Its time limits and its close change in Files: each is a row of its own.</Hint>
          </>
        )}
      </Advanced>
    </Card>
  );
}

/** Settings side by side, one under the other on a phone. */
const Grid = ({ children, ...rest }: { children: React.ReactNode } & { [k: `data-${string}`]: string | undefined }) =>
  <div className="fr-grid grid min-w-0 grid-cols-1 gap-card roomy:grid-cols-2" {...rest}>{children}</div>;

/** What a pending add opened: the pull request, and what it does once it merges. */
function FrOpened({ pr, does, hooks }: { pr: Opened; does: string; hooks: Record<`data-${string}`, string> }) {
  const said = `Opened ${pr.pull_request || "the pull request"}`;
  return (
    <p className="posted m-0 text-accent" role="status" {...hooks}>
      {pr.url ? <OutLink href={pr.url}>{said}</OutLink> : said}{`: ${does}`}
    </p>
  );
}

/** A section card: its heading, then its parts. */
function Section({ heading, children, ...rest }: { heading: string; children: React.ReactNode } & { [k: `data-${string}`]: string | undefined }) {
  return <Card className="fr-holds" {...rest}><h2 className="m-0 text-subheading">{heading}</h2>{children}</Card>;
}

// --- Flows > Pull requests ------------------------------------------------------------------------------------------
// Flows > Pull requests (STK-3723, the canvas's AppFlowsPRs; UI4, UI30; edited in place, STK-4068): a change's states
// as a path, the chosen one's settings underneath. Connect: the events that move a change there, each a setting of the
// state it moves to, and Add an event, which moves an event here from the state it moves to now; Decide: when nobody
// answers and this state (its name, renamed with every event that moves a change there, who holds it, whether it ends
// the change), the rest of its keys under Advanced. Then what the merge check holds, what happens when a change's checks
// stall or fail, the wait for a first review per week beside the baseline, and Core under Advanced: the merge check's
// own rows, locked, and whose word each class needs. All from /api/flows-pull-requests (cli/flowrules.py). On the kit's
// Stages (STK-4287): the arrows show the states and how many changes are in each; a tab per state chooses it, and the
// last two tabs hold what belongs to no one state: Merge check, and Checks and reviews.
type Event = { event: string; title: string; to: string | null };
type Week = { week: string; median_h: number | null; n: number | null };
type Canary = { on: boolean; issue: string | null; every_days: number | null; off: string | null; rule: Rule;
  last: { result: string; at: string; issue: string | null; says: string } | null };
type Change = Read & {
  events: Event[];
  holds: { steward: { agent: string | null; values: string[]; from: From; canary?: Canary } } & Record<string, unknown>;
  classes: { key: string; name: string; start: string; merge: string; ship: string; reach?: string | null }[];
  refused: { when: string[]; then: string; why: string; locked: boolean }[];
  review?: { weeks: Week[]; baseline: number | null; recorded: boolean };
};

const PULLS_LEAD = "Each pull request, or push to main, from opened to merged. Choose a state; its settings open underneath.";
// the last two tabs' values; no pack names a state so, and a team's state of either name would take its tab
const CHECK = "merge-check", CHECKS = "checks-and-reviews";

function Pulls() {
  return (
    <ReadScreen<Change> route="/api/flows-pull-requests" everywhere kicker="Flows" title="Pull requests" lead={PULLS_LEAD}
      empty="Your rules have no change states." isEmpty={(d) => !d.states.length}>{(d) => <PullsRead d={d} />}</ReadScreen>
  );
}

function PullsRead({ d }: { d: Change }) {
  const [adding, setAdding] = useKept<Record<string, string[]>>("change adding", {});
  const [opened, setOpened] = useKept<Record<string, Opened>>("change opened", {});
  const starts = useRights().starts();
  const end = d.states.findIndex((s) => s.terminal);
  const main = end < 0 ? d.states : d.states.slice(0, end + 1), others = d.states.filter((s) => !main.includes(s));
  const step = (s: St): Step => ({ kind: s.terminal ? "An end" : "State", name: stageTitle(s.name), sub: (s.events || []).join(", ") || "No event",
    ev: d.read ? `${s.now} now` : null });
  const add = (state: string, e: string, on: boolean) => setAdding((a) => ({ ...a, [state]: [...(a[state] || []).filter((x) => x !== e), ...(on ? [e] : [])] }));
  const open = (k: string, pr: Opened) => setOpened((o) => ({ ...o, [k]: pr }));
  const stages: Stage[] = [...main, ...others].map((st) => ({ value: st.name, label: stageTitle(st.name),
    card: changeCard({ d: { ...d, part: st.name }, st, starts, add, opened, open, adding: (adding[st.name] || []).filter((e) => (d.events.find((x) => x.event === e) || {}).to !== st.name) }),
    more: <StateMore d={{ ...d, part: st.name }} kind="change" st={st} /> }));
  return (
    <Stages label="The states of a change" notRead={d.read ? undefined : { "data-fr-local": "" }}
      paths={[{ label: "The states of a change", steps: main.map(step) }, ...(others.length ? [{ label: "The other states", mini: true, steps: others.map(step) }] : [])]}
      stages={[...stages, { value: CHECK, label: "Merge check", more: <><Holds d={{ ...d, part: CHECK }} /><ChangeCore d={d} /></> },
        { value: CHECKS, label: "Checks and reviews", more: <><Stalls d={{ ...d, part: CHECKS }} /><MainRules d={{ ...d, part: CHECKS }} />
          <Landing d={{ ...d, part: CHECKS }} /><Review d={d} /></> }]} />
  );
}

// A state's card: Connect, the events that move a change there; Decide, when nobody answers and this state.
function changeCard({ d, st, adding, add, opened, open, starts }: {
  d: Change; st: St; adding: string[]; add: (state: string, e: string, on: boolean) => void;
  opened: Record<string, Opened>; open: (k: string, pr: Opened) => void; starts: ReturnType<ReturnType<typeof useRights>["starts"]>;
}): StageCard {
  const names = d.states.map((s) => s.name);
  const moves = (e: string) => d.events.find((x) => x.event === e) || { event: e, title: e, to: null };
  const evSet = (e: string, start?: string) => (
    <FrSet d={d} file={LC} at={["change", "events", e]} title={`${moves(e).title} (${e})`} choices={names}
      none="No state: it moves no change" start={start}
      discarded={start === undefined ? undefined : () => add(st.name, e, false)}
      opened={start === undefined ? undefined : (pr) => { add(st.name, e, false); open(`${st.name} ${e}`, pr); }}
      says={(v) => (v === null ? `${e} no longer moves a change.` : v === st.name && moves(e).to && moves(e).to !== st.name
        ? `${e} moves a change to ${v}, no longer to ${moves(e).to}.` : `${e} moves a change to ${v}.`)} />
  );
  const done = d.events.filter((e) => e.to !== st.name && opened[`${st.name} ${e.event}`]);
  const left = d.events.filter((e) => e.to !== st.name && !adding.includes(e.event) && !done.includes(e));
  const events = (
    <>
      <ColHead label="Events" question="What moves a change here" />
      <div className="stack-s grid gap-stack" data-events={st.name}>
        {(st.events || []).length ? (st.events || []).map((e) => <div key={e} data-event={e}>{evSet(e)}</div>)
          : <Hint>No event moves a change here.</Hint>}
      </div>
      {adding.map((e) => <div key={e} data-event-add={e}>{evSet(e, st.name)}</div>)}
      {done.map((e) => <FrOpened key={e.event} pr={opened[`${st.name} ${e.event}`]} does={`${e.event} moves a change to ${st.name} once it merges.`} hooks={{ "data-event-opened": e.event }} />)}
      {left.length ? (
        <Row>
          <NativeSelect aria-label="Add an event" value="" {...starts}
            options={[["", "Add an event…"], ...left.map((e) => [e.event, e.to ? `${e.event}, now moves it to ${e.to}` : `${e.event}, moves no change now`] as const)]}
            onChange={(e) => { if (e.target.value) add(st.name, e.target.value, true); }} />
        </Row>
      ) : null}
      <Hint>Events from your git provider. An event moves a change to one state; adding it here takes it from the state it moves to now.</Hint>
      <RuleRef as="p" rule={d.rules.events} />
    </>
  );
  const self = (
    <>
      <ColHead label="This state" question="Its name, who holds a change here, and whether it ends" />
      <FrSet d={d} file={LC} at={["change", "states", st.name]} title="Name" name required="A state needs a name."
        ops={(v) => [{ op: "rename", key: ["change", "states", st.name], to: v },
          ...d.events.filter((e) => e.to === st.name).map((e) => ({ op: "set", key: ["change", "events", e.event], value: v }))]}
        says={(v) => `The state ${st.name} is called ${v}, with every event that moves a change there.`} />
      <Hint>Renaming a state renames its events with it. A rule elsewhere that names it changes in Files.</Hint>
      <Held d={d} kind="change" st={st} />
      <Ends d={d} kind="change" st={st} what="change" />
      <Hint data-merge-word="">Whose go a change needs is set on <AppLink to="/flows/issues?phase=merge">the Merge step of Issues</AppLink>.</Hint>
      <RuleRef as="p" rule={d.rules.states} />
    </>
  );
  return { kind: st.terminal ? "An end" : "A change's state", name: stageTitle(st.name), files: [LC],
    cols: [<><Layer kind="connect" />{events}</>,
      <><Layer kind="decide" /><Waits d={d} kind="change" st={st} what="a change" /><RuleRef as="p" rule={d.rules.waits} /></>,
      <><Layer kind="decide" />{self}</>] };
}

// What the merge check holds (core.gate), beside whatever a change's class asks: sensitive.yml's keys, each one setting,
// and classes.yml `review_rounds`.
function Holds({ d }: { d: Change }) {
  const s = (...key: string[]) => <FrSet d={d} file="sensitive.yml" at={key} />;
  const steward = d.holds.steward;
  return (
    <Section heading="What the merge check holds" data-holds="">
      <Hint>The owner's paths always wait for the owner's go, whatever the class. The rest is held beside them.</Hint>
      <Grid>
        <div data-field="go_paths">{s("go_paths")}</div>
        <div data-field="keys">{s("keys", "names")}</div>
        <div data-field="generated">{s("generated")}</div>
        <div data-field="max_blob">{s("max_blob_mb")}</div>
        <div data-field="rounds">
          <FrSet d={d} file="classes.yml" at={["review_rounds"]}
            says={(v) => (v === null ? "Without it, 2 rounds." : `A review may ask for ${v} ${v === 1 ? "round" : "rounds"} of changes before a person decides.`)} />
        </div>
      </Grid>
      <div data-field="known_red" className="grid gap-gap">
        {s("known_red")}
        <Hint>Each with the issue that makes it green. Take a check out in the change that makes it green.</Hint>
      </div>
      {/* set once and rarely changed, so folded at rest (STK-4287); the words are sensitive.yml's schema's */}
      <Advanced id="fr-steward" title="the Steward" sub={canarySub(steward.canary)}>
        {() => (
          <>
            {steward.agent ? <WhoIs k="steward" o={steward.agent} /> : null}
            <Grid data-field="steward">
              {s("steward", "agent")}{s("steward", "merges")}{s("steward", "canary", "issue")}{s("steward", "canary", "every_days")}{s("steward", "canary", "timeout_min")}
            </Grid>
            {steward.canary ? <CanaryLine c={steward.canary} /> : null}
          </>
        )}
      </Advanced>
      <Row><RuleRef rule={d.rules.check} /><RuleRef rule={d.rules.rounds} /><RuleRef rule={d.rules.steward} /></Row>
    </Section>
  );
}

// The Steward's weekly canary (core/steward.py): its last result as the ledger keeps it, in the words `mand health` says
// it, and whether a failed one keeps the Steward path off until the owner's go. Its result also heads the fold.
const CANARY: Record<string, [Tone, string]> = { pass: ["ok", "Passed"], weak: ["warn", "Missed the plant"], FAIL: ["bad", "Failed"],
  silent: ["warn", "No review"], "not run": ["neutral", "Did not start"] };

function canarySub(c?: Canary): string {
  const what = "The agent whose pass decides some of the owner's paths alone, and its weekly canary.";
  if (!c || !c.on || !c.last) return what;
  return `${what} Last canary: ${(CANARY[c.last.result] || ["neutral", c.last.result])[1].toLowerCase()}, ${clockOrDay(c.last.at, { month: "short" }, " ")}.`;
}

function CanaryLine({ c }: { c: Canary }) {
  const [tone, name]: [Tone, string] = c.last ? CANARY[c.last.result] || ["neutral", c.last.result] : ["neutral", ""];
  return (
    <div className="grid min-w-0 gap-inline" data-canary={c.last ? c.last.result : "none"}>
      <Label>The weekly canary</Label>
      {!c.on ? <Hint>Without a Steward, no canary runs.</Hint> : c.last ? (
        <Row className="items-start">
          <Badge tone={tone}>{name}</Badge>
          <p className="m-0 min-w-0 text-small"><Said text={c.last.says} /> {c.last.issue ? <>On <IssueRef issue={c.last.issue} />, </> : null}{clockOrDay(c.last.at, { month: "short" }, " ")}.</p>
        </Row>
      ) : <Hint>No canary has a result yet. The first runs on the watch's next pass{c.issue ? <>, on <IssueRef issue={c.issue} /></> : null}.</Hint>}
      {c.off ? <Status tone="bad" data-canary-off="">The Steward path is off: changes in its scope wait for the owner's go until the owner says go on {c.off}.</Status> : null}
      <Row><RuleRef rule={c.rule} /></Row>
    </div>
  );
}

// When a change's checks stall or fail (core/integrator.py): how long a passed change waits with no check started, and
// one fresh run before a red is told to its agent.
function Stalls({ d }: { d: Change }) {
  return (
    <Section heading="When its checks stall or fail" data-stalls="">
      <Grid>
        <FrSet d={d} file={LC} at={["change", "unstarted_after_min"]} says={(v) => (v === null ? "Never moved." : `Moved after ${v} minutes with no check started.`)} />
        <FrSet d={d} file={LC} at={["change", "red_retry"]} />
        <FrSet d={d} file={LC} at={["change", "reruns"]} />
        <FrSet d={d} file={LC} at={["test_command"]} />
      </Grid>
      <Row><RuleRef rule={{ file: "core/integrator.py", key: "change.unstarted_after_min" }} /><RuleRef rule={{ file: "core/integrator.py", key: "change.red_retry" }} /></Row>
    </Section>
  );
}

// How the default branch's checks are read, and when work closes once its change merged (STK-5766): lifecycle.yml
// `main` and `landing`, each value a setting; a red main's own states are written in Files.
const MAIN = [["red"], ["rerun"], ["holds"], ["wake", "role"], ["incident"], ["flaky"], ["flaky_days"], ["test_line"]];
const LANDING = [["holds"], ["leaves"], ["keeps_open"], ["refused", "role"], ["quiet_min"]];
function MainRules({ d }: { d: Change }) {
  return (
    <Section heading="When main is red" data-main-rules="">
      <Hint>How the checks on your default branch are read as they end, what a red main holds, and who is told.</Hint>
      <Fold id="fr-main" title="Its settings" sub="Each a setting, read from lifecycle.yml main." hooks={{ "data-fr-fold": "main" }}>
        {() => <div className="grid min-w-0 gap-card">{MAIN.map((k) => <FrSet key={k.join(".")} d={d} file={LC} at={["main", ...k]} />)}</div>}
      </Fold>
    </Section>
  );
}
function Landing({ d }: { d: Change }) {
  return (
    <Section heading="When work closes on landing" data-landing="">
      <Hint>Once a change for an item merged, the item moves to done when nothing these rows name is open under it.</Hint>
      <Fold id="fr-landing" title="Its settings" sub="Each a setting, read from lifecycle.yml landing." hooks={{ "data-fr-fold": "landing" }}>
        {() => <div className="grid min-w-0 gap-card">{LANDING.map((k) => <FrSet key={k.join(".")} d={d} file={LC} at={["landing", ...k]} />)}</div>}
      </Fold>
    </Section>
  );
}

// One week's wait, as Reports says a measure: Not measured where no change had a first review, else the median and how
// many changes had one that week; the baseline's median alone.
const waitOf = (w: Week & { base?: boolean }) => (w.median_h === null ? "Not measured"
  : w.n ? `${w.median_h} h, ${w.n} ${w.n === 1 ? "change" : "changes"} reviewed` : `${w.median_h} h`);

// The wait for a first review, median hours per week, beside the baseline (core.metrics `review_wait_median_h`).
function Review({ d }: { d: Change }) {
  const head = <Layer kind="ev">Wait for a first review · median hours</Layer>;
  if (!d.read || !d.review) return <Card className="ev-panel" data-review="">{head}<NotRead /></Card>;
  const v = d.review;
  const rows: (Week & { base?: boolean })[] = [...(v.baseline !== null && v.baseline !== undefined ? [{ week: "Baseline", median_h: v.baseline, n: null, base: true }] : []), ...v.weeks];
  const top = Math.max(1, ...rows.map((w) => w.median_h || 0));
  return (
    <Card className="ev-panel" data-review="">
      {head}
      <BarList label="Median hours to a first review, per week" bars={rows.map((w) => ({
        key: w.week, label: w.week, value: <span data-wait={w.week}>{waitOf(w)}</span>,
        share: w.median_h === null ? null : w.median_h / top, quiet: !!w.base, className: w.base ? undefined : "on", hooks: { "data-week": w.week } }))} />
      {v.recorded ? null : <Hint data-no-baseline="">The baseline is not measured yet. mand baseline measures it once, from your history.</Hint>}
      <Row><RuleRef rule={d.rules.review} />{d.as_of ? <AsOf iso={d.as_of} /> : null}</Row>
    </Card>
  );
}

// Core: the merge check's own rows, locked, and whose word each class needs to start, merge and ship.
const WORD: Record<string, string> = { alone: "alone", review: "after its review steps" };
function ChangeCore({ d }: { d: Change }) {
  const go = useGo();
  return (
    <Card>
      <Advanced id="fr-merge" title="the merge check's rows" sub="Mandately's own rules, in order; the must-have rows are locked.">
        {() => (
          <>
            <RulesTable caption={OWN.merge[0]} numbered rows={OWN.merge[2]} />
            <RuleRef as="p" rule={d.rules.check} />
            <Table head={["Class", "Starts", "Merges", "Ships"]} caption="Whose word each class needs">
              {d.classes.map((c) => (
                <tr key={c.key} data-class={c.key}>
                  <td>{klassName(c)}</td>
                  {[c.start, c.merge, c.ship].map((w, i) => <td key={i}>{i === 1 && c.reach ? `after its review steps, up to ${c.reach}` : WORD[w] || w}</td>)}
                </tr>
              ))}
            </Table>
            <RuleRef as="p" rule={d.rules.classes} />
            <RulesTable data-refused="" caption="When the forge refuses a merge" head={["When the forge refuses a merge", "Then", "Why"]}
              rows={d.refused.map((r) => ({ ...r, locked: r.locked }))} />
            <RuleRef as="p" rule={d.rules.refused} />
            <Row>
              <Button startsChange data-edit-file="classes.yml" onClick={() => go("file:classes.yml")}>Edit rules</Button>
              <Hint as="span">Opens classes.yml in Files. The merge check's own rows change only with Mandately.</Hint>
            </Row>
          </>
        )}
      </Advanced>
    </Card>
  );
}

// --- Flows > Incidents ----------------------------------------------------------------------------------------------
// Flows > Incidents (STK-3723, the canvas's AppFlowsIncidents; UI4, UI30; edited in place, STK-4068): the five states,
// the chosen one's holder and wait, where incidents come from, how a fix and an ask are marked, and shift.yml: each
// trigger an incident raises as one path (the trigger, what starts first, what ends it) with its rows, the other
// triggers, the classes it keeps, the quiet period and the services. All from /api/flows-incidents (cli/flowrules.py).
// On the kit's Stages (STK-4287): the arrows show the states and how many incidents are in each; a tab per state
// chooses it, and the last two tabs hold what belongs to no one state: Fixes and asks, and Shift and services.
type Row_ = { when: string[]; then: string; why: string; from: From };
type Trigger = { name: string; incident: boolean; raises: string[]; starts_first: string[]; exit: string | null; until: string;
  rows: Row_[]; from: { rows: From; starts_first: From } };
type Quiet = { below: number | null; passes: number | null; from: From; watch?: { seconds: number; every: string; from: From } | null };
type Shift = { rules: false; from: From } | { rules: true; triggers: Trigger[]; keeps: { values: string[]; from: From }; quiet: Quiet;
  services: Service[]; from: { triggers: From; services: From } };
type Service = { name: string; measures: string; target: string; window: string; owner: string; alert?: string | null; raised_by: string[]; rule: Rule };
type Incident = Read & {
  sources: { alerts: { kind: string; from: From }[]; from: From };
  fixes: { mark: string; mark_from: From; trailer: string };
  shift: Shift;
};

const INCIDENTS_LEAD = "An alert or a filed incident, from open to closed. Choose a state to see who holds it and how long it may wait before they are asked.";
const ABOUT: Record<string, string> = { open: "An alert fired, or someone filed an incident.", triaging: "Someone is finding the cause.",
  waiting: "A fix is on its way.", resolved: "Fixed; watched before it closes.", closed: "Done, with its record." };
const SOURCE: Record<string, string> = { grafana: "Grafana", sentry: "Sentry", probe: "Uptime probes" };
// the last two tabs' values; no pack names a state so, and a team's state of either name would take its tab
const MARKS = "fixes-and-asks", SHIFTS = "shift-and-services";

function Incidents() {
  return (
    <ReadScreen<Incident> route="/api/flows-incidents" everywhere kicker="Flows" title="Incidents" lead={INCIDENTS_LEAD}
      empty="Your rules have no incident states." isEmpty={(d) => !d.states.length}>{(d) => <IncidentsRead d={d} />}</ReadScreen>
  );
}

function IncidentsRead({ d }: { d: Incident }) {
  const holder = useHolder();
  return (
    <Stages label="The states of an incident" notRead={d.read ? undefined : { "data-fr-local": "" }}
      paths={[{ label: "The states of an incident", steps: d.states.map((s) => ({
        kind: s.terminal ? "An end" : "State", name: stageTitle(s.name), title: ABOUT[s.name] || null,
        sub: s.terminal ? "the end" : [holder(s.owner).says, s.timeout_h ? `${s.timeout_h} h` : null].filter(Boolean).join(" · "),
        ev: d.read ? `${s.now} now` : null })) }]}
      stages={[...d.states.map((st) => ({ value: st.name, label: stageTitle(st.name), card: incidentCard({ ...d, part: st.name }, st), more: <StateMore d={{ ...d, part: st.name }} kind="incident" st={st} /> })),
        { value: MARKS, label: "Fixes and asks", more: <><Fix d={{ ...d, part: MARKS }} /><Asks d={{ ...d, part: MARKS }} /></> },
        { value: SHIFTS, label: "Shift and services", more: <ShiftCard d={{ ...d, part: SHIFTS }} /> }]} />
  );
}

// A state's card: Decide, who holds an incident here and when nobody answers; Connect, where incidents come from.
function incidentCard(d: Incident, st: St): StageCard {
  const src = d.sources;
  const who = (
    <>
      <ColHead label="Who" question="Who holds an incident here" />
      <Held d={d} kind="incident" st={st} />
      <Ends d={d} kind="incident" st={st} what="incident" />
      {st.terminal ? <Says data-ends-says={st.name}>The end: a closed incident keeps its record, and nobody holds it.</Says>
        : <Hint>Whoever holds it is asked first when it is late.</Hint>}
      <RuleRef as="p" rule={d.rules.states} />
    </>
  );
  const waits = st.terminal ? (
    <><ColHead label="When nobody answers" question="Nothing waits at the end" /><Hint>A closed incident asks nobody.</Hint></>
  ) : <><Waits d={d} kind="incident" st={st} what="an incident" /><RuleRef as="p" rule={d.rules.waits} /></>;
  const from = (
    <>
      <ColHead label="Sources" question="Where incidents come from" />
      {src.alerts.length ? (
        <div className="stack-s grid gap-gap" data-sources="">
          {src.alerts.map((a) => (
            <div key={a.from.key} className="fr-src grid gap-px" data-source={a.kind}>
              <span className="strong font-semibold">{SOURCE[a.kind] || a.kind}</span><ValueFrom from={a.from} />
            </div>
          ))}
        </div>
      ) : <Hint data-sources="">Your rules name no alerts source, so people file incidents on your board.</Hint>}
      {src.alerts.length ? null : <ValueFrom from={src.from} />}
      <Says>Connect a source in <AppLink to="/settings/integrations">Integrations</AppLink>.</Says>
      <RuleRef as="p" rule={d.rules.opens} />
    </>
  );
  return { kind: st.terminal ? "An end" : "An incident's state", name: stageTitle(st.name), about: ABOUT[st.name] || undefined, files: [LC],
    cols: [<><Layer kind="decide" />{who}</>, <><Layer kind="decide" />{waits}</>, <><Layer kind="connect" />{from}</>] };
}

// How a fix is marked, so the change fail rate and the time to recover count it (core.metrics `dora`).
function Fix({ d }: { d: Incident }) {
  const x = d.fixes;
  return (
    <Section heading="How a fix is marked" data-fix="">
      <Hint>A fix for what a deploy broke, so the change fail rate and the time to recover count it. Any one match counts.</Hint>
      <Grid>
        <div data-field="labels"><FrSet d={d} file={LC} at={["fixes", "labels"]} /></div>
        <div data-field="projects"><FrSet d={d} file={LC} at={["fixes", "projects"]} /></div>
        <div data-field="metadata"><FrSet d={d} file={LC} at={["fixes", "metadata"]} /></div>
        <FrField k="mark" label="On the fix's own issue" froms={[x.mark_from]}>
          <Hint as="span">Metadata <code>{x.mark}</code> names the incident it fixes</Hint>
        </FrField>
        <FrField k="trailer" label="Commit trailer">
          <Hint as="span">A merged commit&apos;s line <code>{x.trailer}</code> names the incident it fixes</Hint>
        </FrField>
      </Grid>
      <Row><RuleRef rule={d.rules.marks} /><RuleRef rule={d.rules.fix} /><RuleRef rule={d.rules.trailer} /><RuleRef rule={d.rules.counts} /></Row>
    </Section>
  );
}

// How an ask is marked: the issue Mandately files when it asks a person for a word, and how the board knows one.
function Asks({ d }: { d: Incident }) {
  return (
    <Section heading="How an ask is marked" data-asks="">
      <Hint>The issue Mandately files when it asks a person for their word, and how your board tells it apart.</Hint>
      <Grid>{[["title"], ["metadata"], ["status"], ["extra"]].map((k) => <FrSet key={k[0]} d={d} file={LC} at={["asks", ...k]} />)}</Grid>
      <Row><RuleRef rule={{ file: LC, key: "asks" }} /></Row>
    </Section>
  );
}

// A trigger's why as the engine says it: each {field} it fills from the incident drawn as a marked part, in words.
const SLOT: Record<string, string> = { name: "its name", ref: "its issue", due: "its due date", again: "again, if it fired before" };
const Why = ({ text }: { text: string }) => (
  <span>{String(text || "").split(/\{([A-Za-z_]+)\}/).map((part, i) => (i % 2
    ? <React.Fragment key={i}>{part === "again" ? " " : null}<span className="fr-slot rounded-control bg-page px-inline font-medium text-text" data-slot={part}>{SLOT[part] || `its ${part.replace(/_/g, " ")}`}</span></React.Fragment>
    : part))}</span>
);
// How long a run of the watch's passes lasts, from its cadence: minutes, hours or days.
function span(secs: number) {
  const m = Math.round(secs / 60), hrs = Math.round(secs / 3600), days = Math.round(secs / 86400);
  return m < 120 ? `${m} minutes` : hrs < 48 ? `${hrs} hours` : `${days} days`;
}
// The quiet period in two sentences: when it starts, with the watch's passes as a time, then what happens.
function quietSays(q: Quiet) {
  if (q.below === null || q.passes === null) return "Not measured.";
  const n = q.passes.toLocaleString("en-GB");
  const time = q.watch ? `, about ${span(q.passes * q.watch.seconds)} at one pass ${q.watch.every}` : "";
  return `Released work holds under ${Math.round(q.below * 100)}% of capacity for ${n} of the watch's passes in a row${time}. `
    + "Then the owner is asked what starts next: the next project or a push on debt.";
}

// A trigger's rows as they read, and its rows and what starts first as settings.
function TriggerRows({ d, t }: { d: Incident; t: Trigger }) {
  return (
    <>
      <div className="fr-froms grid gap-px"><ValueFrom from={t.from.rows} /><ValueFrom from={t.from.starts_first} /></div>
      <RulesTable data-trigger-rows={t.name} caption={`The rows of ${t.name}`} locks={false} stack
        rows={t.rows.map((r) => ({ when: r.when, then: r.then, why: <Why text={r.why} />, under: <ValueFrom from={r.from} /> }))} />
      <Hint>A marked part is filled in from the incident when the shift is raised. The last row catches all.</Hint>
      <div className="stack-s grid gap-stack" data-trigger-edit={t.name}>
        <FrSet d={d} file={SHIFT} at={["triggers", t.name, "rows"]} title={`The rows of ${t.name}`} />
        <FrSet d={d} file={SHIFT} at={["triggers", t.name, "starts_first"]} title={`What starts first while ${t.name} stands`}
          says={(v) => (v === null ? "The shift's own: what starts first for every trigger."
            : Array.isArray(v) && v.length ? `${andList(v as string[])} start first while ${t.name} stands.` : `Nothing starts first while ${t.name} stands.`)} />
      </div>
    </>
  );
}

// The shift: each trigger an incident raises as one path (the incident, the shift raised and what starts first, its
// exit), the other triggers, then what keeps its place, what starts first, the quiet period and the services.
function ShiftCard({ d }: { d: Incident }) {
  const x = d.shift;
  const top = (
    <>
      <Grid>
        <div data-field="keeps"><FrSet d={d} file={SHIFT} at={["keeps"]} /></div>
        <div data-field="starts_first"><FrSet d={d} file={SHIFT} at={["starts_first"]} /></div>
      </Grid>
      {/* rarely changed, so folded at rest (STK-4287); the words are shift.yml's schema's */}
      <Advanced id="fr-quiet" title="the quiet period" sub="When a quiet spell asks what starts next.">
        {() => (
          <div data-field="quiet" className="grid gap-stack">
            <FrSet d={d} file={SHIFT} at={["quiet", "below"]} />
            <FrSet d={d} file={SHIFT} at={["quiet", "passes"]} />
            {x.rules ? <Says data-quiet="">{quietSays(x.quiet)}</Says> : null}
            {x.rules && x.quiet.watch ? <ValueFrom from={x.quiet.watch.from} /> : null}
          </div>
        )}
      </Advanced>
    </>
  );
  if (!x.rules) {
    return (
      <Section heading="Shift and services" data-shift="">
        <Hint data-no-shift="">Your rules have no shift.yml, so no incident raises a shift. A person can still say shift on your control issue. A change here writes the default pack's shift.yml into your folder with it.</Hint>
        <ValueFrom from={x.from} />
        {top}
      </Section>
    );
  }
  const mine = x.triggers.filter((t) => t.incident), others = x.triggers.filter((t) => !t.incident);
  return (
    <Section heading="Shift and services" data-shift="">
      {mine.length ? mine.map((t) => (
        <div key={t.name} className="fr-trigger grid min-w-0 gap-stack" data-trigger={t.name}>
          <PathView label={`The shift ${t.name}`} steps={[
            { kind: "When", name: "Incident", sub: t.raises.join(" or ") || "any incident" },
            { kind: "Then", name: "Shift raised", sub: `${andList(t.starts_first)} start first` },
            { kind: "Until", name: stageTitle(t.exit || "its end"), sub: t.until }]} />
          <TriggerRows d={d} t={t} />
        </div>
      )) : <><Hint data-no-trigger="">No trigger of yours raises a shift on an incident.</Hint><ValueFrom from={x.from.triggers} /></>}
      {others.length ? (
        <Card>
          <Advanced id="fr-triggers" title="the other triggers" sub="A budget spent, a finding or a due date raises these, with no incident.">
            {() => others.map((t) => (
              <div key={t.name} className="fr-trigger grid min-w-0 gap-stack" data-trigger={t.name}>
                <h3 className="h3 mono m-0 font-code text-body">{t.name}</h3><TriggerRows d={d} t={t} />
              </div>
            ))}
          </Advanced>
        </Card>
      ) : null}
      {top}
      <Services d={d} />
      <ValueFrom from={x.from.services} />
      <Row><RuleRef rule={d.rules.shift} /><RuleRef rule={d.rules.quiet} /></Row>
    </Section>
  );
}

// The services: each one a row (what it measures, its target, its window, its owner and its alert), Remove taking it
// out; Add a service names a new one, its row opened as a change.
// What a service's spent budget raises (core/shift.py `budget_<service>`): the triggers that read it, or nothing.
function spentSays(s: Service): string {
  if (!s.alert) return "It names no alert, so nothing says its budget is spent.";
  if (!s.raised_by.length) return `When ${s.alert} fires its budget is spent, and no trigger reads that: it raises no shift.`;
  return `When ${s.alert} fires its budget is spent, which raises the shift: ${andList(s.raised_by)}.`;
}

function Services({ d }: { d: Incident }) {
  const x = d.shift as Extract<Shift, { rules: true }>;
  const starts = useRights().starts();
  const [naming, setNaming] = React.useState("");
  const [adding, setAdding] = useKept<string[]>("services adding", []);
  const [opened, setOpened] = useKept<Record<string, Opened>>("services opened", {});
  const has = (n: string) => x.services.some((s) => s.name === n);
  const add = () => {
    const n = naming.trim();
    if (!/^[A-Za-z0-9_-]+$/.test(n) || has(n) || adding.includes(n) || opened[n]) return;
    setAdding((a) => [...a, n]); setNaming("");
  };
  const pending = adding.filter((n) => !has(n)), done = Object.keys(opened).filter((n) => !has(n));
  return (
    <div className="stack-s grid gap-stack" data-services="">
      <Label>Services</Label>
      {x.services.length || pending.length ? null : <Hint>No services yet: name what you measure, its target and its owner.</Hint>}
      {x.services.map((s) => (
        <div key={s.name} className="grid gap-inline" data-service={s.name}>
          <FrSet d={d} file={SHIFT} at={["services", s.name]} title={`Service ${s.name}`} />
          <Row className="items-start" data-service-raises={s.raised_by.join(" ")}>
            <Hint as="span">{spentSays(s)}</Hint>
            <RuleRef rule={s.rule} />
          </Row>
        </div>
      ))}
      {pending.map((n) => (
        <div key={n} data-service-add={n}>
          <FrSet d={d} file={SHIFT} at={["services", n]} title={`Service ${n}`} start={{}} discarded={() => setAdding((a) => a.filter((s) => s !== n))}
            opened={(pr) => { setAdding((a) => a.filter((s) => s !== n)); setOpened((o) => ({ ...o, [n]: pr })); }} />
        </div>
      ))}
      {done.map((n) => <FrOpened key={n} pr={opened[n]} does={`the service ${n} counts once it merges.`} hooks={{ "data-service-opened": n }} />)}
      <Row>
        <Input className="mono w-auto font-code text-code" aria-label="The new service's name" placeholder="such as api" pattern="^[A-Za-z0-9_-]+$"
          value={naming} {...starts} onChange={(e) => setNaming(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        <Button startsChange data-fr-add-service="" onClick={add}>Add a service</Button>
      </Row>
    </div>
  );
}
