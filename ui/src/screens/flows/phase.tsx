// The chosen phase of Flows · Issues (flows.js `phaseDetail` and its parts): its head and the rule changes forming at it,
// its last 14 days, what the rules would have decided in the watch week, its budget, what ends it and whose word, who does
// the work, the request template, the loops on it, and Advanced; then the playbook's own settings and every playbook's.
import * as React from "react";
import { Advanced, Cols, Detail, DetailWide, Fold, Layer } from "@/kit/advanced";
import { AgentsBehind, RolesFor } from "@/kit/agents";
import { Button } from "@/kit/controls";
import { EvidenceRow, WeekBars } from "@/kit/figures";
import { FormingPanel } from "@/kit/forming";
import { AppLink } from "@/kit/link";
import { AsOf, Bone, Breaks, Card, Chip, Cut, Hint, Label, NotRead, Row, RuleRef, Says, Status, WIDE } from "@/kit/parts";
import { Part } from "@/kit/section";
import { ChartSkeleton } from "@/kit/shapes";
import { useWheres, type Where } from "@/kit/setting";
import { useRights } from "@/lib/rights";
import { WHO_EACH, whoPick } from "@/lib/flows";
import { mayRoles } from "@/lib/rules";
import { andList, dayOf, orList, pluralOf } from "@/lib/words";
import { FlSet, More, useCtx, useRoles, type FlowsRead } from "./ctx";
import { PhaseSet } from "./core";
import { books, classesOf, filingAsk, FILING_KINDS, FL_MARKS, gateOf, isObj, loopsOf, phaseName, RUN_PHASES, SEL, stageSays,
  WHAT, whoOf, whoSays, type Obj, type Phase } from "./data";

const formingRight = (gate: string | null) => (gate === "start" || gate === "merge" || gate === "ship" ? gate : null);
const phaseKey = (pb: Obj | null, b: string, ph: Phase) => ["playbooks", b, "phases", String(((books(pb)[b]?.phases as unknown[]) || []).indexOf(ph))];
const flDay = (d: Date) => dayOf(d.toISOString(), { month: "short" });
const flDays = (z: string) => `Week to ${flDay(new Date(z))}`;       // the window's weeks run back from now, not by the calendar
/** A part's shape while the files it reads are read: its heading's line and `n` lines. */
const lines = (n: number) => <><Bone type="subheading" w="w-2/5" />{Array.from({ length: n }, (_, i) => <Bone key={i} w={WIDE[i % 3]} />)}</>;
/** Where a value comes from: your rules or the default pack, its file and its key. */
function FlFrom({ file, k }: { file: string; k: string }) {
  const ctx = useCtx();
  return <p className="from m-0 font-code text-label text-muted" data-from={`${file} ${k}`}>
    {`${ctx.files[file]?.in_folder ? "your rules" : "the default pack"} · `}<Breaks text={file} />{" · "}<Breaks text={k} /></p>;
}

export function PhaseDetail({ ph }: { ph: Phase }) {
  const ctx = useCtx(), b = ctx.book;
  const gate = gateOf(ctx.pb, b, ph);
  const klassName = (classesOf(ctx.cls)[ctx.klass]?.name as string) || ctx.klass;
  return (
    <div className="fl-phase grid min-w-0 gap-card" role="group" aria-label={`The chosen phase: ${phaseName(ph.name)}`} data-phase={ph.name}>
      <div className="fl-two grid min-w-0 grid-cols-1 gap-card roomy:grid-cols-2">
        <Detail kind={`${b} · a phase`} name={phaseName(ph.name)} files={["playbooks.yml"]} cols={[]}
          about={(ph.produces || []).length ? `Produces ${andList(ph.produces!)}.` : undefined}
          wide={(
            <DetailWide className="border-t-0">
              {formingRight(gate) ? <FormingPanel right={formingRight(gate)} klass={ctx.klass} klassName={klassName} />
                : (ph.exit || []).length ? <FormingPanel playbook={b} phase={ph.name} klass={ctx.klass} klassName={klassName} />
                : <section className="forming-sec grid gap-gap" data-forming=""><Label>Rules forming</Label>
                  <Hint data-forming-none="">Nothing forms here: no word ends this phase, so nobody answers at it.</Hint></section>}
            </DetailWide>
          )} />
        <Card className="fl-card content-start"><Evidence ph={ph} /></Card>
      </div>
      <Would ph={ph} />
      <Card className="detail gap-0 p-0 wide:p-0">
        <Cols cols={[<><Layer kind="decide" /><BudgetSet ph={ph} /></>, <><Layer kind="decide" /><WordSet ph={ph} /></>, <><Layer kind="connect" /><Doer ph={ph} /></>]} />
      </Card>
      <More shape={<Card className="fl-card">{lines(4)}</Card>}>{() => <><Loops ph={ph} />
        <Card className="detail gap-0 p-0 wide:p-0"><DetailWide className="fl-core border-t-0"><PhaseSet ph={ph} /></DetailWide></Card></>}</More>
    </div>
  );
}

// Each phase's last 14 days, from the ledger (core.phases `evidence`), each week as a bar: built behind the page, so
// its shape until kept.
function Evidence({ ph }: { ph: Phase }) {
  const ctx = useCtx(), b = ctx.book;
  const none = (d?: FlowsRead) => !!d?.as_of && (!d.playbooks?.[b]?.[ph.name]?.length || d.recorded?.[b]?.[ph.name] === false);
  const facts = (d: FlowsRead) => {
    const counts = d.by_week?.[b]?.[ph.name], top = Math.max(1, ...(counts || []));
    const untyped = d.untyped ? <Hint data-untyped="">{`${pluralOf(d.untyped, "item", "items")} of the last 14 days ${d.untyped === 1 ? "carries" : "carry"} no playbook, so no phase counts ${d.untyped === 1 ? "it" : "them"}.`}</Hint> : null;
    const foot = <Row><RuleRef rule={{ file: "core/phases.py", key: "evidence" }} />{d.as_of ? <AsOf iso={d.as_of} /> : null}</Row>;
    if (none(d)) return <><Hint data-evidence-none="">Nothing recorded for this phase in the last 14 days.</Hint>{untyped}{foot}</>;
    return (
      <>
        {counts && d.weeks && d.weeks.length ? (
          <WeekBars className="fl-weeks" label="Items that ended this phase, per week" bars={d.weeks.map(([, z], i) => ({
            key: z, label: flDays(z), value: String(counts[i]), share: counts[i] / top, title: `${flDays(z)}: ${pluralOf(counts[i], "item", "items")} ended it`,
            hooks: { "data-week": flDays(z) } }))} />
        ) : null}
        <EvidenceRow facts={d.playbooks![b][ph.name]} />
        {untyped}{foot}
      </>
    );
  };
  return (
    <div className="ev-panel grid gap-gap" data-evidence={none(ctx.flows.data) ? "none" : ""}>
      <Layer kind="ev">How this performs · last 14 days</Layer>
      {ctx.team ? <Part name="evidence" read={ctx.flows} shape={<><ChartSkeleton /><Bone w="w-3/5" /></>}>{facts}</Part> : <NotRead />}
    </div>
  );
}

// The watch week: what the rules would have decided at this phase since the watch was said, beside what the team did.
// Drawn only while the control issue's `watch` stands; kept in place, hidden, otherwise.
function Would({ ph }: { ph: Phase }) {
  const ctx = useCtx(), d = ctx.flows.data, on = !!(ctx.team && d && d.watching);
  const w = on ? d!.would?.[ctx.book]?.[ph.name] || null : null;
  const head = <Layer kind="ev">What the rules would have decided · watch week</Layer>;
  if (!on) return <Card className="fl-card ev-would" data-would="none" hidden>{head}</Card>;
  const since = new Date(d!.watching!);
  const fileOf = (rule: string) => { const h = rule.split(".")[0]; return h === "answer" ? "playbooks.yml"
    : ["classes", "lifecycle", "selection", "sensitive", "people"].includes(h) ? `${h}.yml` : "core/engine.py"; };
  return (
    <Card className="fl-card ev-would gap-gap" data-would={w ? "" : "none"}>
      {head}
      {!w ? <Hint data-would-none="">{`Nothing was decided at ${phaseName(ph.name)} since the watch week began on ${flDay(since)}.`}</Hint> : (
        <>
          <p className="fl-would m-0" data-would-says="">{`${pluralOf(w.judged, "decision", "decisions")} at ${phaseName(ph.name)}: ${w.alone} would have gone ahead alone, ${w.asked} would have asked. Your team did the same ${pluralOf(w.same, "time", "times")}.`}</p>
          <Hint>{`Since the watch week began on ${flDay(since)}. Nothing was posted or changed: the rules recorded what they would have done.`}</Hint>
        </>
      )}
      <Row>{(w ? w.rules : ["decide"]).map((r) => <RuleRef key={r} rule={{ file: w ? fileOf(r) : "core/engine.py", key: r }} />)}{d!.as_of ? <AsOf iso={d!.as_of} /> : null}</Row>
    </Card>
  );
}

const flEditing = (edit: { rules: boolean; who: string | null }, b: string, ph: Phase) => edit.rules || edit.who === `${b}.${ph.name}`;

// Decide: the run budget, always a field; what the phase produces and what turns it on, in place once Change whose word
// or Edit rules opens them.
function BudgetSet({ ph }: { ph: Phase }) {
  const ctx = useCtx(), b = ctx.book, at = phaseKey(ctx.pb, b, ph), name = phaseName(ph.name), editing = flEditing(ctx.edit, b, ph);
  const keys = [...(RUN_PHASES.includes(ph.name) ? [[...at, "appetite"]] : []),
    ...(editing ? [[...at, "produces"], [...at, "optional"], [...at, "exit_check"], [...at, "again"]] : [])];
  const w = useWheres("playbooks.yml", keys);
  return (
    <>
      <p className="col-h m-0 font-semibold">Its budget</p>
      {RUN_PHASES.includes(ph.name) ? <FlSet file="playbooks.yml" at={[...at, "appetite"]} title="Run budget" where={w.of([...at, "appetite"])} error={w.error}
        says={(v) => (v ? `The ${b} playbook's ${name} budget is ${pluralOf(Number(v), "run", "runs")}: past it, the work is held and whoever holds release is asked.`
          : `The ${b} playbook's ${name} has no run budget: nobody is asked about its runs.`)} />
        : <Hint>No run budget: Mandately counts agent runs to plan and to build only.</Hint>}
      {editing ? (
        <>
          <FlSet file="playbooks.yml" at={[...at, "produces"]} title="What it produces" where={w.of([...at, "produces"])} error={w.error}
            says={(v) => (Array.isArray(v) && v.length ? `${name} produces ${andList(v as string[])}.` : `${name} names nothing it produces.`)} />
          <FlSet file="playbooks.yml" at={[...at, "optional"]} title="Turned on by" where={w.of([...at, "optional"])} error={w.error}
            says={(v) => (v ? `${name} runs only when ${v}. ${stageSays(ctx.pb, b, ph)}` : `Every piece of work of the ${b} playbook runs ${name}.`)} />
          <FlSet file="playbooks.yml" at={[...at, "exit_check"]} where={w.of([...at, "exit_check"])} error={w.error} />
          <FlSet file="playbooks.yml" at={[...at, "again"]} where={w.of([...at, "again"])} error={w.error} />
        </>
      ) : ph.optional ? <p className="linkback m-0" data-optional="">{`Optional: ${ph.optional}. ${stageSays(ctx.pb, b, ph)}`}</p> : null}
    </>
  );
}

// Decide: what ends the phase and whose word for each class, read-only until Change whose word (or Edit rules) opens
// each in place: the exit words, and whose word for every other class (`*`) and for each class.
function WordSet({ ph }: { ph: Phase }) {
  const ctx = useCtx(), b = ctx.book, exit = ph.exit || [], cls = classesOf(ctx.cls), editing = flEditing(ctx.edit, b, ph);
  const at = phaseKey(ctx.pb, b, ph), name = phaseName(ph.name);
  const className = (k: string) => (cls[k]?.name as string) || k;
  const whoKeys = isObj(ph.who) ? ["*", ...Object.keys(cls)].map((k) => [...at, "who", k]) : [[...at, "who"]];
  const w = useWheres("playbooks.yml", editing ? [[...at, "exit"], ...(exit.length ? whoKeys : [])] : []);
  const pick = whoPick(ctx.people.doc, useRoles().roleNames);
  const said = (k: string) => (v: unknown) => (v ? `For ${k === "*" ? "every other class" : `${className(k)} work`}, ${whoSays(ctx.people, String(v))} ${v === "alone" ? "" : `says ${exit.join(" or ")} `}to end ${name}.`.replace(/\s+/g, " ")
    : k === "*" ? WHO_EACH : `${className(k)} work reads every other class's line: ${whoSays(ctx.people, whoOf(ph, "*"))}.`);
  return (
    <>
      <p className="col-h m-0 font-semibold">What ends it, and whose word</p>
      {editing ? <FlSet file="playbooks.yml" at={[...at, "exit"]} title="Exit words" where={w.of([...at, "exit"])} error={w.error}
        says={(v) => (Array.isArray(v) && v.length ? `${name} ends on ${orList(v as string[])}.` : `No word ends ${name}: the next phase starts on its result.`)} />
        : <div className="chips flex min-w-0 flex-wrap gap-inline" data-exit={ph.name}>{(exit.length ? exit : ["its result"]).map((t) => <Chip key={t}>{t}</Chip>)}</div>}
      {!exit.length ? <><Says>No word ends it: the next phase starts when this one has its result.</Says>
        {editing ? null : <FlFrom file="playbooks.yml" k={`playbooks.${b}.phases.${ph.name}.exit`} />}</>
        : editing ? (isObj(ph.who) ? ["*", ...Object.keys(cls)] : ["*"]).map((k) => {
          const key = isObj(ph.who) ? [...at, "who", k] : [...at, "who"];
          return <FlSet key={k} file="playbooks.yml" at={key} title={!isObj(ph.who) ? "Every class" : k === "*" ? "Every other class" : className(k)}
            pick={pick} says={said(k)} where={w.of(key)} error={w.error} />;
        }) : (
          <>
            <div className="crows grid gap-gap">{Object.keys(cls).map((k) => (
              <div key={k} className={`crow2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-gap text-small${k === ctx.klass ? " on font-semibold" : ""}`} data-class={k}>
                <Cut className="cname">{className(k)}</Cut><span>{whoSays(ctx.people, whoOf(ph, k))}</span>
              </div>
            ))}</div>
            <Says data-says="">{`For ${className(ctx.klass)} work: ${name} ends when ${whoSays(ctx.people, whoOf(ph, ctx.klass))} says ${exit.join(" or ")}.`
              .replace(/ends when nobody: it moves on alone says .*\.$/, "it moves on alone, with no word.")}</Says>
            <FlFrom file="playbooks.yml" k={`playbooks.${b}.phases.${ph.name}.who`} />
          </>
        )}
      {!ctx.edit.rules && exit.length ? (
        <Button tone={editing ? "primary" : "quiet"} startsChange data-who-edit="" data-opens={`playbooks.yml ${at.join(".")}`}
          onClick={() => ctx.setEdit((e) => ({ ...e, who: editing ? null : `${b}.${ph.name}` }))}>{editing ? "Done changing" : "Change whose word"}</Button>
      ) : null}
    </>
  );
}

// Connect: who does the work, as the register has it, and the agent behind each role as Agents reads it.
function Doer({ ph }: { ph: Phase }) {
  const verb = WHAT.verbs[ph.name], { roles } = useRoles();
  const agents = verb ? [...new Set(mayRoles(roles, verb).map((r) => (isObj(r.front.identity) ? String(r.front.identity.agent) : null)).filter((x): x is string => !!x))] : [];
  return (
    <>
      <p className="col-h m-0 font-semibold">Who does the work</p>
      {verb ? <><RolesFor verb={verb} name={phaseName(ph.name)} /><RuleRef as="p" rule={{ file: "roles/*.md", key: `may: ${verb}` }} /></>
        : <Hint>{(ph.exit || []).length ? `No agent: the phase ends on ${andList(ph.exit!)}, a person's word or Mandately's.` : "Mandately moves it on its result."}</Hint>}
      <AgentsBehind agents={agents} />
      <Hint>Each agent's definition, runtime and skills are on <AppLink to="/agents">Agents</AppLink>.</Hint>
    </>
  );
}

// The request template (UI30): what a request of this playbook starts with, each line with where its value comes from.
// The playbook's, not a phase's: one fold under the chosen phase, closed at rest, open across the playbook's switch.
export function TemplateCard() {
  return (
    <Card className="fl-card">
      <Fold id="fl-template" as="h2" title="The request template" hooks={{ "data-template-fold": "" }}
        sub="What a request of this playbook starts with. A person still types a wish; the Planner fills the rest from here.">
        {() => <More shape={lines(4)}>{() => <Template />}</More>}
      </Fold>
    </Card>
  );
}
function Template() {
  const ctx = useCtx(), b = ctx.book, sel = ctx.sel || ctx.selPack;
  const needs = ((isObj(sel?.params) ? (sel!.params as Obj).filing : null) as Obj | null)?.needs as Obj | undefined;
  const mine = isObj(needs) ? (needs[b] as Obj | undefined) : undefined;
  const cls = classesOf(ctx.cls);
  const marks = (isObj(ctx.pb?.marks) ? ctx.pb!.marks : {}) as Record<string, string>, kinds = (ctx.pb?.kinds as string[]) || [];
  const row = (label: string, from: React.ReactNode, value: React.ReactNode, hooks: Record<string, string> = {}) => (
    <div className="fl-tpl-row grid min-w-0 gap-gap wide:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]" {...hooks}>
      <div className="fl-tpl-l grid gap-px"><span className="strong font-semibold">{label}</span>{from}</div><div className="fl-tpl-v min-w-0">{value}</div>
    </div>
  );
  const mark = (k: string, v: string) => (marks[k] ? <Chip key={k} data-mark={k}>{`${marks[k]}: ${v}`}</Chip> : null);
  return (
    <div className="fl-tpl grid min-w-0 content-start gap-stack" data-template={b}>
      {!sel ? <Hint data-tpl-none="">Your rules have no selection.yml, so a filing is not checked and names no parts.</Hint>
        : !isObj(mine) || !Object.keys(mine).length ? row("What a filing names", <FlFrom file={SEL} k={`params.filing.needs.${b}`} />,
          <Hint data-tpl-none="">{`Nothing: work of the ${b} playbook is filed by Mandately or an alert, so its filing names no part.`}</Hint>)
        : FILING_KINDS.filter(([kind]) => Array.isArray(mine[kind])).map(([kind, label]) => {
          const parts = mine[kind] as string[];
          return <React.Fragment key={kind}>{row(label, <FlFrom file={SEL} k={`params.filing.needs.${b}.${kind}`} />, parts.length
            ? <ul className="fl-asks m-0 grid gap-px pl-card">{parts.map((x) => <li key={x} data-part={x}>{filingAsk(x) || x}</li>)}</ul>
            : <Hint as="span">No part.</Hint>, { "data-filing": kind })}</React.Fragment>;
        })}
      {row("Consent lines, by class", <FlFrom file="classes.yml" k="classes.<class>.consent" />, (
        <div className="crows grid gap-gap">{Object.keys(cls).map((k) => {
          const lines = Array.isArray(cls[k]?.consent) ? (cls[k].consent as string[]) : [];
          return (
            <div key={k} className={`crow2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-gap text-small${k === ctx.klass ? " on font-semibold" : ""}`} data-consent={k}>
              <Cut className="cname">{(cls[k]?.name as string) || k}</Cut>
              {lines.length ? <span className="chips flex min-w-0 flex-wrap gap-inline">{lines.map((l) => <Chip key={l}>{`${l}:`}</Chip>)}</span>
                : <Hint as="span" small={false}>none: a release agrees to the work as filed</Hint>}
            </div>
          );
        })}</div>
      ))}
      {row("Routing", <FlFrom file="playbooks.yml" k="marks" />, <span className="chips flex min-w-0 flex-wrap gap-inline">
        {mark("playbook", b)}{mark("kind", kinds.length ? kinds.join(" | ") : "its kind")}{mark("serves", "the outcome item's number")}</span>)}
      <Hint data-consent-home="">Each class's consent lines are set on <AppLink to="/settings/company/classes">Settings · Company, Impact classes</AppLink>.</Hint>
      <MarksCore />
    </div>
  );
}

// The loops that act in this phase, each a link into Flows > Loops (a lifecycle.yml row's own loop chosen).
function Loops({ ph }: { ph: Phase }) {
  const ctx = useCtx();
  const [here, every] = loopsOf(ctx.lc!, ctx.pb, ctx.book, ph);
  const item = (l: { name: string; says: string; file: string; key: string }) => (
    <li key={`${l.file} ${l.key}`} className="fl-loop grid gap-px" data-loop={l.name}>
      <AppLink to={l.file === "lifecycle.yml" ? `/flows/loops/${encodeURIComponent(`event:${l.key}`)}` : "/flows/loops"} className="strong justify-self-start font-semibold">{l.name}</AppLink>
      <Hint as="span">{l.says}</Hint><RuleRef rule={{ file: l.file, key: l.key }} />
    </li>
  );
  return (
    <Card className="fl-card fl-loops content-start" data-loops={ph.name}>
      <h2 className="m-0 text-subheading">Loops on this phase</h2>
      {here.length ? <ul className="fl-loop-list m-0 grid list-none gap-gap p-0">{here.map(item)}</ul>
        : <Hint data-loops-none="">No loop acts in this phase alone: it moves on its exit word or its result.</Hint>}
      {every.length ? <><Label>On every phase</Label><ul className="fl-loop-list m-0 grid list-none gap-gap p-0">{every.map(item)}</ul></> : null}
      <AppLink to="/flows/loops" data-all-loops="" className="justify-self-start">All loops</AppLink>
    </Card>
  );
}

// The board marks (playbooks.yml `marks`): each metadata key a setting; what marks a ship or a host-session item, the
// map's own layer line (`/api/where` `line`, "no fields" where it holds none), then its fields, each with its values, and
// a field added for a new one.
function MarksCore() {
  const ctx = useCtx(), rights = useRights();
  const marks = (isObj(ctx.pb?.marks) ? ctx.pb!.marks : {}) as Record<string, unknown>;
  const fields = (which: string) => [...new Set([...Object.keys(isObj(marks[which]) ? (marks[which] as Obj) : {}), ...(ctx.edit.marks[which] || [])])];
  const keys = [...FL_MARKS.map((m) => ["marks", m]),
  ...["ship", "host"].flatMap((w) => fields(w).map((f) => ["marks", w, f]))];
  return (
    <Advanced id="fl-marks" title="the board marks" sub="The board metadata keys Mandately reads from each item, and what marks a ship or a host-session item.">
      {() => <Marks keys={keys} fields={fields} add={(which, f) => ctx.setEdit((e) => ({ ...e, marks: { ...e.marks, [which]: [...(e.marks[which] || []), f] } }))} off={!rights.may(null) || !ctx.team} />}
    </Advanced>
  );
}
const MARK_MAPS = [["marks", "ship"], ["marks", "host"]];
function Marks({ keys, fields, add, off }: { keys: string[][]; fields: (w: string) => string[]; add: (which: string, f: string) => void; off: boolean }) {
  const w = useWheres("playbooks.yml", [...keys, ...MARK_MAPS]);
  const [typed, setTyped] = React.useState<Record<string, string>>({});
  const mapLine = (which: string) => {
    const m = w.of(["marks", which]) as (Where & { line?: string }) | null;
    if (!m) return w.error && !fields(which).length ? <Status tone="bad" data-marks-refused={which}>{w.error}</Status> : null;
    const none = isObj(m.value) && !Object.keys(m.value).length;
    return <p className="from m-0 font-code text-label text-muted" data-marks-from={which}
      data-counts={m.counts || "none"}>{`${m.line || ""}${none ? " · no fields" : ""}`}</p>;
  };
  const matched = (which: string, label: string) => (
    <>
      <p className="col-h m-0 font-semibold">{label}</p>
      {mapLine(which)}
      {fields(which).map((f) => <FlSet key={f} file="playbooks.yml" at={["marks", which, f]} title={f} chips where={w.of(["marks", which, f])} error={w.error} />)}
      <Row>
        <input className="s-in mono min-h-control rounded-control border border-solid border-input-border bg-input px-control-x font-code text-code disabled:bg-disabled"
          aria-label={`Add a field that marks a ${which === "ship" ? "ship" : "host-session item"}`} placeholder="a metadata key, such as ledger_kind"
          value={typed[which] || ""} disabled={off} data-starts-change="" onChange={(e) => setTyped((t) => ({ ...t, [which]: e.target.value }))} />
        <Button startsChange disabled={off} onClick={() => { const f = (typed[which] || "").trim(); if (f) { add(which, f); setTyped((t) => ({ ...t, [which]: "" })); } }}>Add</Button>
      </Row>
    </>
  );
  return (
    <>
      {keys.filter((k) => k.length === 2).map((k) => <FlSet key={k[1]} file="playbooks.yml" at={k} where={w.of(k)} error={w.error} />)}
      {matched("ship", "What marks a ship")}{matched("host", "What marks a host-session item")}
      <RuleRef as="p" rule={{ file: "playbooks.yml", key: "marks" }} />
    </>
  );
}

// The playbook's own settings, and every playbook's (playbooks.yml).
export function BookCard() {
  const ctx = useCtx(), b = ctx.book;
  return (
    <Card className="fl-card" data-book={b}>
      <Advanced id={`book-${b}`} as="h2" title={`the ${b} playbook`} sub="When it runs, whether it starts without a release and its definition of done.">
        {() => <Book />}
      </Advanced>
      <Advanced id="book-every" as="h2" title="every playbook" sub="The default playbook, the zoom lines and the mix of work.">
        {() => <EveryBook />}
      </Advanced>
      <Advanced id="book-work" as="h2" title="what holds work and who takes it" sub="What each wait holds back, who holds work, what a plan adopts and how host-session work is marked.">
        {() => <WorkRules />}
      </Advanced>
    </Card>
  );
}
function Book() {
  const b = useCtx().book, keys = [["playbooks", b, "when"], ["playbooks", b, "standing"], ["playbooks", b, "done"]];
  const w = useWheres("playbooks.yml", keys);
  return <>{keys.map((k) => <FlSet key={k.join(".")} file="playbooks.yml" at={k} where={w.of(k)} error={w.error} />)}</>;
}
// lifecycle.yml's keys that hold work back or give it out, whatever its playbook (STK-5766): `hosts.metadata` is written
// in Files, as a mark's value may be a list.
const WORK = [["waits", "holds"], ["waits", "box"], ["waits", "merge"], ["holders"], ["adoption"], ["plans", "refuses"],
  ["hold", "lifted_by"], ["learnings", "metadata"], ...["first_line", "note", "ask", "dismiss", "go_metadata", "how"].map((k) => ["hosts", k])];
function WorkRules() {
  const w = useWheres("lifecycle.yml", WORK);
  return (
    <>
      {WORK.map((k) => <FlSet key={k.join(".")} file="lifecycle.yml" at={k} where={w.of(k)} error={w.error} />)}
      <Hint data-files-only="hosts.metadata">The marks of host-session work are written in Files: a mark may name a list of values.</Hint>
    </>
  );
}
function EveryBook() {
  const ctx = useCtx(), all = Object.keys(books(ctx.pb));
  const kinds = (ctx.pb?.kinds as string[]) || [], mix = kinds.length ? kinds : ["feature", "defect", "risk", "debt"];
  const keys = [["default"], ["zoom", "sensitive_d"], ["zoom", "rework", "window"], ...all.map((x) => ["zoom", "rework", x]), ...mix.map((k) => ["mix", "intent", k])];
  const w = useWheres("playbooks.yml", keys);
  const set = (k: string[], o: { title?: string; pick?: string[] } = {}) => <FlSet key={k.join(".")} file="playbooks.yml" at={k} where={w.of(k)} error={w.error} {...o} />;
  return (
    <>
      {set(["default"], { pick: all })}{set(["zoom", "sensitive_d"])}{set(["zoom", "rework", "window"])}
      {all.map((x) => set(["zoom", "rework", x], { title: `Rework line, ${x}` }))}
      {mix.map((k) => set(["mix", "intent", k], { title: `Share of ${k}` }))}
      <Hint data-files-only="kinds">{`Kinds of work: ${andList(mix)}. They are Mandately's own: a pack names all four or none, so they change in Files only.`}</Hint>
      <RuleRef as="p" rule={{ file: "playbooks.yml", key: "playbooks" }} />
    </>
  );
}

