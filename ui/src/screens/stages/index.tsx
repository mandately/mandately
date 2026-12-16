// Flows · Projects (STK-3721; board 21, the canvas's AppFlowsProjects; UI7, UI8, UI9, UI25, UI30): the stages every
// project moves through, from its own read (GET /api/flows-projects, cli/stages.py): the class switch, the path with
// each stage's exit words, and the chosen stage underneath. Decide: what ends it and whose word for each class, what
// it turns on below and how long a project may stay; Connect: where a project's stage lives (the `## Outcomes` block on
// the board); the milestones a stage offers a project (UI25); how the stage went over the last 90 days; and Core
// under Advanced, the stages as one table. Each value says where it comes from (UI30) and each row the rule that
// decides it (UI31). Edit rules draws the Decide columns' values as settings in place, each change a pull request of
// playbooks.yml (STK-4066); a stage's name and order change in Files. The chosen stage and class are in the address.
import * as React from "react";
import { Advanced, ColHead, Detail, DetailFact, DetailWide, EditRules, Layer, ValueFrom, type From } from "@/kit/advanced";
import { Segmented } from "@/kit/controls";
import { BarList, EvidenceRow } from "@/kit/figures";
import { AppLink, fileAddress, LinkButton } from "@/kit/link";
import { type Kept, ReadScreen } from "@/kit/page";
import { Hint, Label, NotRead, Row, RuleCard, RuleRef, Says, Status, Table } from "@/kit/parts";
import { ReadOnlySays, WhoLine } from "@/kit/people";
import { PathView } from "@/kit/path";
import { Setting, useWheres } from "@/kit/setting";
import { klassName, stageAbout, stageTitle, useWhoOf, WHO_EACH, whoPick } from "@/lib/flows";
import { isObj, type Obj } from "@/lib/obj";
import { docOf, holdersIn, rightsIn, roleNamesIn, useRulesFile, useStateFiles } from "@/lib/rules";
import { useSearchParam } from "@/lib/search";
import { useRights } from "@/lib/rights";
import { andList, orList, pluralOf } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Rule = { file: string; key: string };
type Stage = {
  name: string; exit: string[]; who: Record<string, string>; turns_on: string[]; stay: number | null;
  milestones: { name: string; done_when: string }[];
  from: { exit: From; who_by: Record<string, From>; turns_on: From; stay: From; milestones: From };
  now?: number; evidence?: { projects: number; median_days: number | null } | null;
};
type Klass = { key: string; name: string };
type FP = Kept & {
  read: boolean; classes: Klass[]; stages: Stage[]; rules: Record<string, Rule>;
  connect?: { projects: number; listed: number; elsewhere: number; elsewhere_at: string[] };
};

const FILE = "playbooks.yml";
const LEAD = "The stages every project moves through. Each stage turns on phases in every piece of work under it.";
const days = (n: number) => `${n} ${n === 1 ? "day" : "days"}`;

export default function Stages(_: ScreenProps) {
  return (
    <ReadScreen<FP> route="/api/flows-projects" everywhere kicker="Flows" title="Projects" lead={LEAD}
      empty="Your playbooks.yml names no stages." isEmpty={(d) => !d.stages.length}>
      {(d) => <StagesRead d={d} />}
    </ReadScreen>
  );
}

function StagesRead({ d }: { d: FP }) {
  const [stageAt, setStage] = useSearchParam("stage");
  const [klassAt, setKlass] = useSearchParam("class");
  const [edit, setEdit] = React.useState(false);
  const whoOf = useWhoOf();
  const rights = useRights();
  const st = d.stages.find((s) => s.name === stageAt) || d.stages[0];
  const k = d.classes.some((c) => c.key === klassAt) ? klassAt : null;
  const last = d.stages[d.stages.length - 1];
  const editing = edit && rights.may(null);
  const editRules = (hooks: Record<`data-${string}`, string>) => <EditRules editing={editing} onToggle={() => setEdit(!edit)} hooks={hooks} opens="playbooks.yml projects.stages" />;
  const says = (() => {
    if (!k) return "Choose a class to see whose word ends each stage.";
    const c = d.classes.find((x) => x.key === k)!;
    return st.exit.length ? `${klassName(c)}: ${stageTitle(st.name)} ends when ${whoOf(st.who[k]).says} says ${st.exit.join(" or ")}.`
      : `${klassName(c)}: nothing ends ${stageTitle(st.name)}, a project ends there.`;
  })();
  return (
    <>
      <ReadOnlySays />
      <div className="csw-row flex flex-wrap items-center gap-x-stack gap-y-gap">
        <div className="csw inline-flex flex-wrap items-center gap-gap">
          <Label as="span">Impact class</Label>
          <Segmented label="Show the flow for an impact class" value={k || "all"}
            options={[["all", "All classes"], ...d.classes.map((c) => [c.key, klassName(c)] as const)]}
            onPick={(v) => setKlass(v === "all" ? null : v)} />
        </div>
        <Hint as="span" data-class-says="">{says}</Hint>
        {editRules({ "data-fp-edit": "" })}
      </div>
      <PathView label="A project's stages" steps={d.stages.map((s) => ({
        kind: s === last ? "End" : "Stage", name: stageTitle(s.name), sub: s.exit.length ? `ends on ${s.exit.join(" or ")}` : "the end",
        on: s === st, title: stageAbout(s.name) || null, ev: d.read ? `${s.now} now` : null, pick: () => setStage(s.name),
      }))} />
      <StageDetail d={d} st={st} k={k} last={st === last} edit={editing} whoOf={whoOf} editRules={editRules} />
      {d.read ? null : <Row className="end justify-end"><span data-fp-local=""><NotRead /></span></Row>}
    </>
  );
}

type WhoOf = ReturnType<typeof useWhoOf>;

// Whose word ends a stage, one line for the classes that read it from the same key: all of them where `who` has one
// line for every class, else each class; the chosen class alone once one is chosen.
function whose(d: FP, st: Stage, k: string | null) {
  const out: { keys: string[]; w: string; from: From }[] = [];
  for (const c of d.classes.filter((x) => !k || x.key === k)) {
    const from = st.from.who_by[c.key], w = st.who[c.key];
    const same = out.find((r) => r.w === w && r.from.key === from.key);
    if (same) same.keys.push(c.key); else out.push({ keys: [c.key], w, from });
  }
  return out;
}


function StageDetail({ d, st, k, last, edit, whoOf, editRules }: {
  d: FP; st: Stage; k: string | null; last: boolean; edit: boolean; whoOf: WhoOf;
  editRules: (hooks: Record<`data-${string}`, string>) => React.ReactNode;
}) {
  const f = st.from;
  const ended = <Says data-ends="">The last stage: a project ends here, so no word ends it.</Says>;
  const phases = (
    <Says>
      See the phases in place on <AppLink to="/flows/issues" data-go="flow:request">Flows · Issues</AppLink>.
    </Says>
  );
  const ends = edit ? <StageFields d={d} st={st} last={last} which="ends" /> : last ? <>{ended}<ValueFrom from={f.exit} /></>
    : st.exit.length ? (
      <>
        <DetailFact label="Ends on"><span data-exit={st.name}>{st.exit.map((w, i) => <React.Fragment key={w}>{i ? " or " : ""}<code>{w}</code></React.Fragment>)}</span></DetailFact>
        <ValueFrom from={f.exit} />
        <div className="crows grid gap-gap" data-whose="">
          {whose(d, st, k).map(({ keys, w, from }) => {
            const o = whoOf(w);
            return (
              <div key={keys.join(" ")} className="fp-who grid min-w-0 gap-px" data-class={keys.join(" ")}>
                <WhoLine w={o} says={`${keys.length === d.classes.length ? "Every class"
                  : `${keys.length === 1 ? klassName(d.classes.find((c) => c.key === keys[0])!) : andList(keys)} work`}: ${o.says}`} />
                <ValueFrom from={from} />
              </div>
            );
          })}
        </div>
      </>
    ) : <><Status tone="warn" data-no-exit="">{`No word ends ${stageTitle(st.name)}, so a project here stays here.`}</Status><ValueFrom from={f.exit} /></>;
  const on = st.turns_on;
  const turns = edit ? <><StageFields d={d} st={st} last={last} which="turns" />{phases}</> : (
    <>
      <Hint data-turns-on={st.name}>{on.length ? `${andList(on)}, in every piece of work of a project at this stage.`
        : "Nothing extra: the work follows its playbook as written."}</Hint>
      <ValueFrom from={f.turns_on} />
      {last ? null : <DetailFact label="May stay"><span data-stay={st.name}>{st.stay ? `${days(st.stay)}, then ${st.exit.length ? "whoever ends it is asked" : "the owner is asked"}` : "No limit"}</span></DetailFact>}
      {last ? null : <ValueFrom from={f.stay} />}
      {phases}
    </>
  );
  const c = d.connect;
  const connect = (
    <>
      <RuleCard data-connect="" name="Multica projects" codeFirst code={`## Outcomes · stage: ${st.name.replace(/_/g, " ")}`}
        says={!d.read ? "Read by the watch on your stack" : c && c.projects
          ? `${c.listed} of ${c.projects} ${c.projects === 1 ? "project has" : "projects have"} an outcome list` : "The watch has read no project's block yet"} />
      {d.read && c && c.elsewhere ? <Hint data-elsewhere={(c.elsewhere_at || []).join(" ")}>{elsewhere(c)}</Hint> : null}
      <Hint>The block in the project's description on your board gives the stage it starts at. The watch reads it on each pass, and writes the stage there after each move.</Hint>
      <RuleRef as="p" rule={d.rules.block} />
      <RuleRef as="p" rule={d.rules.moved} />
    </>
  );
  return (
    <Detail kind="A project's stage" name={stageTitle(st.name)} about={stageAbout(st.name) || ""} files={[FILE]}
      cols={[
        <><Layer kind="decide" /><ColHead label="Ends" question="What ends it, and whose word" />{ends}</>,
        <><Layer kind="decide" /><ColHead label="Turns on" question="What it turns on below" />{turns}</>,
        <><Layer kind="connect" /><ColHead label="Board" question="Where a project's stage lives" />{connect}</>,
      ]}
      wide={<>
        <DetailWide data-milestones={st.name}><Milestones d={d} st={st} edit={edit} /></DetailWide>
        <Evidence d={d} st={st} last={last} />
        <DetailWide><Core d={d} editRules={editRules} /></DetailWide>
      </>} />
  );
}

// The projects at a stage the path does not name, with those stages as their blocks write them (STK-3975).
function elsewhere(c: NonNullable<FP["connect"]>) {
  const at = (c.elsewhere_at || []).map((s) => `\`${s.replace(/_/g, " ")}\``);
  return `${c.elsewhere} ${c.elsewhere === 1 ? "project is" : "projects are"} at ${andList(at).replace(/`/g, "")}, ${at.length === 1 ? "a stage" : "stages"} your playbooks.yml does not name. Projects names each.`;
}

// The milestones a stage offers a project (UI25, playbooks.yml `projects.stages[].milestones`): each a name and when it
// is done, which Now > Projects offers when a person adds one. Edit rules draws them as one setting.
function Milestones({ d, st, edit }: { d: FP; st: Stage; edit: boolean }) {
  return (
    <>
      <Label>Milestones this stage offers</Label>
      <Hint>A project at {stageTitle(st.name)} can start from these. A milestone never moves the stage.</Hint>
      {edit ? <StageFields d={d} st={st} last={false} which="milestones" /> : <>
        {st.milestones.map((m) => <p key={m.name} className="m-0" data-offered={m.name}><b>{m.name}</b> <Hint as="span">done when {m.done_when}</Hint></p>)}
        {st.milestones.length ? null : <Hint data-offers-none="">None: a person names each milestone on Projects.</Hint>}
        <ValueFrom from={st.from.milestones} />
      </>}
      <RuleRef as="p" rule={d.rules.milestones} />
    </>
  );
}

// How this stage goes over the last 90 days (core.metrics `stages`): the projects at it and the median days of the
// stays that ended, beside each stage's median.
function Evidence({ d, st, last }: { d: FP; st: Stage; last: boolean }) {
  const head = <Layer kind="ev">How this stage goes · last 90 days</Layer>;
  if (!d.read) return <DetailWide className="ev-panel" data-stage-evidence={st.name}>{head}<NotRead /></DetailWide>;
  const e = st.evidence || { projects: 0, median_days: null };
  const shown = d.stages.filter((s) => s.exit.length);                 // a project stays at the last stage
  const top = Math.max(1, ...shown.map((s) => (s.evidence && s.evidence.median_days) || 0));
  return (
    <DetailWide className="ev-panel" data-stage-evidence={st.name}>
      {head}
      <EvidenceRow facts={[["Projects", String(e.projects)], ["Median in stage", e.median_days === null ? "no stay ended yet" : days(e.median_days)]]} />
      {last ? null : (
        <BarList label="Median days in each stage" className="fp-bars max-w-panel" bars={shown.map((s) => {
          const n = s.evidence ? s.evidence.median_days : null;
          return { key: s.name, label: stageTitle(s.name), value: n === null ? "none yet" : `${n} d`, share: (n || 0) / top,
            quiet: s !== st, className: s === st ? "on" : undefined, hooks: { "data-bar": s.name } };
        })} />
      )}
      <RuleRef as="p" rule={d.rules.evidence} />
    </DetailWide>
  );
}

// Core: the stages as one table. Edit rules opens each stage's fields in place above; a stage's name and order change
// in Files.
function Core({ d, editRules }: { d: FP; editRules: (hooks: Record<`data-${string}`, string>) => React.ReactNode }) {
  return (
    <Advanced id="fp-stages" title="your stages" sub="One table: stage, ends on, whose word, turns on, may stay.">
      {() => (
        <>
          <Table head={["Stage", "Ends on", "Whose word", "Turns on", "May stay"]} caption="Your stages">
            {d.stages.map((s) => (
              <tr key={s.name}>
                <td className="key font-code text-code">{s.name}</td><td>{s.exit.join(", ") || "the end"}</td>
                <td>{s.exit.length ? [...new Set(Object.values(s.who))].join(", ") : "-"}</td>
                <td>{s.turns_on.join(", ") || "nothing"}</td><td>{s.stay ? `${s.stay} d` : "-"}</td>
              </tr>
            ))}
          </Table>
          <RuleRef as="p" rule={d.rules.stages} />
          <Hint data-project-row="">Each project has a row on the ledger at the stage it is at. Each move between stages is one transition on it, with the person whose word moved it.</Hint>
          <Row>
            {editRules({ "data-fp-edit": "" })}
            <LinkButton to={fileAddress(FILE)} data-edit-file={FILE}>Open playbooks.yml in Files</LinkButton>
            <Hint as="span">Edit rules opens each stage's fields above, each change a pull request. A stage's name and order change in Files.</Hint>
          </Row>
        </>
      )}
    </Advanced>
  );
}

// The stage's fields, each a setting (flows.js `flSet`): its exit words and whose word for every other class and each
// class, a pick of `alone`, the owner, people.yml's rights and the register's roles; what it turns on and how long a
// project may stay. The last stage has neither exit words nor a stay. Every field of the stage is read in one call.
function StageFields({ d, st, last, which }: { d: FP; st: Stage; last: boolean; which: "ends" | "turns" | "milestones" }) {
  const play = docOf(useRulesFile(FILE).data);
  const people = docOf(useRulesFile("people.yml").data);
  const roles = roleNamesIn(useStateFiles().data?.files);
  const raw = isObj(play?.projects) ? (play!.projects as Obj).stages : undefined;
  const i = Array.isArray(raw) ? raw.findIndex((x) => isObj(x) && x.name === st.name) : -1;
  const spec = (i >= 0 ? (raw as Obj[])[i] : {}) as Obj;
  const at = ["projects", "stages", String(i)], name = stageTitle(st.name);
  const classes = ["*", ...d.classes.map((c) => c.key)];
  const whoKeys = isObj(spec.who) ? classes.map((c) => [...at, "who", c]) : [[...at, "who"]];
  const keys = which === "milestones" ? [[...at, "milestones"]] : which === "turns" ? [[...at, "turns_on"], ...(last ? [] : [[...at, "stay"]])]
    : last ? [] : [[...at, "exit"], ...whoKeys];
  const wheres = useWheres(FILE, keys, i >= 0 && !!play);
  if (!play) return null;
  if (i < 0) return <Hint data-fp-no-list="">Your playbooks.yml has no list of stages, so these are Mandately's own: write `projects.stages` in Files to change one.</Hint>;
  const set = (key: string[], o: { title: string; says: (v: unknown) => string | null; pick?: string[] }) => (
    <Setting key={key.join(".")} file={FILE} at={key} title={o.title} says={o.says} pick={o.pick} whySaid where={wheres.of(key)} error={wheres.error} />
  );
  if (which === "milestones") {
    return set([...at, "milestones"], { title: "Milestones it offers", says: (v) => (Array.isArray(v) && v.length
      ? `A project at ${name} can start from ${pluralOf(v.length, "milestone", "milestones")}.` : `${name} offers no milestone.`) });
  }
  if (which === "turns") {
    return (
      <>
        {set([...at, "turns_on"], { title: "Turns on", says: (v) => (Array.isArray(v) && v.length ? `${name} turns on ${andList(v as string[])} in every piece of work under it.` : `${name} turns on nothing extra.`) })}
        {last ? null : set([...at, "stay"], { title: "Days it may stay", says: (v) => (v ? `After ${days(Number(v))} at ${name}, whoever ends it is asked to move the project on.` : `A project may stay at ${name} as long as it needs.`) })}
      </>
    );
  }
  if (last) return <Says data-ends="">The last stage: a project ends here, so no word ends it.</Says>;
  const klass = (c: string) => klassName(d.classes.find((x) => x.key === c)!);
  const said = (c: string) => (v: unknown) => (v ? `${c === "*" ? "For every other class" : `For ${klass(c)} work`}, ${whoSays(String(v), people)} ${v === "alone" ? "moves it on" : `says ${st.exit.join(" or ")}`} to end ${name}.`
    : c === "*" ? WHO_EACH : `${klass(c)} work reads every other class's line.`);
  const pick = whoPick(people, roles);
  return (
    <>
      {set([...at, "exit"], { title: "Ends on", says: (v) => (Array.isArray(v) && v.length ? `${name} ends on ${orList(v as string[])}.` : `No word ends ${name}, so a project here stays here.`) })}
      {isObj(spec.who) ? classes.map((c) => set([...at, "who", c], { title: c === "*" ? "Every other class" : klass(c), pick, says: said(c) }))
        : set([...at, "who"], { title: "Every class", pick, says: said("*") })}
    </>
  );
}

// Whose word a value names, in the words the stage's line says it (fpWho's `says`, from the rules alone while editing).
function whoSays(w: string, people: Obj | null): string {
  if (w === "alone") return "nobody: it moves on alone";
  if (w === "owner" || rightsIn(people).includes(w)) { const p = holdersIn(people, w); return p.length ? orList(p) : `nobody holds ${w} yet`; }
  return `the ${w}`;
}
