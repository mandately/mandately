// A project's page, its Overview tab (STK-5188, as Linear draws a project): its progress over the weeks at the top,
// last week's three numbers read for its requests only, the list's asks, its outcome items grouped by where each
// stands (no path first) with each item's issues and phases opening in place, and what happened to it; its facts in a
// side column, never in the header: its stage on the team's path (each stage with the word that ends it and whose it
// is, the one picked saying what it turns on) and the move to the next as the person's word, its health, its progress,
// its requests, its week so far, its next named event, its asks and the rules that decide them.
import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Confirm } from "@/kit/confirm";
import { Button, Field, Input, NativeSelect } from "@/kit/controls";
import { ShowAll } from "@/kit/first-rows";
import { OpenRow } from "@/kit/groups";
import { AppLink } from "@/kit/link";
import { Banner, Card, Hint, InlineConfirm, IssueRef, Label, Row, RuleRef, RuleRefs, Skeleton, type Rule } from "@/kit/parts";
import { Word } from "@/kit/word";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { STAGE_ABOUT, stageTitle, useWhoOf, whoNames } from "@/lib/flows";
import { isObj, type Obj } from "@/lib/obj";
import { docOf, useRulesFile } from "@/lib/rules";
import { andList, clockOf, dayOf, orList, pluralOf, when } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { HealthLabel, PhaseDots, Progress, ProgressKey, Ring, StateDot, weeksSaid } from "./charts";
import { EditButton, keys, kindOf, money, NEXT_PASS, RECORDS, shapeOf, stateOf, useProjectChange, waitSaid, WaitingSays, words,
  type Data, type Item, type Move, type Phase, type Project, type Shape, type Stage } from "./model";

export function Overview({ p, d }: { p: Project; d: Data }) {
  const s = shapeOf(p);
  return (
    <>
      {p.stuck ? <Stuck p={p} d={d} /> : null}
      <ReadOnly p={p} d={d} />
      <div className="pj-over flex min-w-0 flex-wrap items-start gap-card-wide">
        <div className="grid min-w-0 grow-[999] basis-[calc(var(--spacing-section)*20)] gap-card-wide">
          {p.burnup && p.burnup.weeks.length ? <ProgressCard p={p} /> : null}
          {d.as_of ? <LastWeek p={p} asOf={d.as_of} /> : null}
          <Asks p={p} />
          <Outcomes p={p} d={d} />
          <Activity p={p} />
        </div>
        <Facts p={p} d={d} s={s} />
      </div>
    </>
  );
}

// --- the progress chart ---------------------------------------------------------------------------------------------
function ProgressCard({ p }: { p: Project }) {
  const b = p.burnup!;
  return (
    <Card className="pj-progress gap-gap" data-burnup-chart="" aria-label="Progress">
      <div className="flex flex-wrap items-baseline justify-between gap-x-card gap-y-gap">
        <Label as="p">Progress, {weeksSaid(b.weeks)}</Label>
        <ProgressKey />
      </div>
      <Progress weeks={b.weeks} size="page" />
      <Row><Hint as="span">Each Monday, from the ledger's outcome items.</Hint><RuleRef rule={b.rule} /></Row>
    </Card>
  );
}

// --- last week's three numbers, for this project's requests only -------------------------------------------------------
type Measure = { key: string; label: string; value: number | null; text: string; n: number | null; sub: string | null;
  why: string | null; last: string | null; headline: boolean; rule: Rule };
type Reports = { week: { since: string; until: string }; measures: Measure[] };

/** The ISO week a time falls in, as Reports names it: "2026-W49". */
function isoWeek(t: Date): string {
  const d = new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate()));
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
  const y = d.getUTCFullYear(), n = Math.ceil(((d.getTime() - Date.UTC(y, 0, 1)) / 86400000 + 1) / 7);
  return `${y}-W${String(n).padStart(2, "0")}`;
}

// How a number compares with the week before: each of the three is better lower.
function compared(key: string, v: number | null, before: number | null): string | null {
  if (v === null || before === null || !v || !before) return null;
  const r = v / before, time = key.endsWith("_h");
  if (r > 0.9 && r < 1.1) return "About the same as the week before.";
  const n = Math.round(r < 1 ? 1 / r : r);
  if (n < 2) return r < 1 ? `${time ? "Faster" : "Lower"} than the week before.` : `${time ? "Slower" : "Higher"} than the week before.`;
  if (n === 2) return r < 1 ? "Half the week before." : "Twice the week before.";
  return r < 1 ? `${n} times ${time ? "faster" : "lower"} than the week before.` : `${n} times the week before.`;
}
const numberIn = (text: string | null) => { const v = text ? parseFloat(text.replace(/,/g, "")) : NaN; return isNaN(v) ? null : v; };

// Reports' three numbers for last week, sliced to this project (`?week=&by=project:<name>`, kept by the stack once
// asked). Last week does not change, so it is read once while the page is open, not again on each pass.
function LastWeek({ p, asOf }: { p: Project; asOf: string }) {
  const week = isoWeek(new Date(new Date(asOf).getTime() - 7 * 86400000));
  const query = { week, by: `project:${p.name}` };
  const key = ["/api/reports", query];
  const had = useQueryClient().getQueryData(key) !== undefined;
  const read = useQuery<Reports, Error>({ queryKey: key, enabled: !had,
    queryFn: () => api<Reports>(`/api/reports?${new URLSearchParams(query)}`) });
  const reports = `/reports?${new URLSearchParams(query)}`;
  const r = read.data;
  const span = r ? `${dayOf(r.week.since, { timeZone: "UTC" })} to ${dayOf(new Date(new Date(r.week.until).getTime() - 86400000).toISOString(), { timeZone: "UTC" })}` : "";
  return (
    <section className="pj-three grid min-w-0 gap-gap" aria-label="Last week's three numbers" data-three="">
      <div className="flex flex-wrap items-baseline justify-between gap-x-card gap-y-inline">
        <Label as="p">Last week{span ? `, ${span}` : ""}</Label>
        <AppLink to={reports} className="text-small" data-reports-of={p.name}>All its numbers in Reports</AppLink>
      </div>
      {read.isError ? <Hint data-three-error="">Last week's numbers could not be read: {read.error.message}</Hint>
        : !r ? <div aria-busy="true" className="grid grid-cols-[repeat(auto-fit,minmax(min(var(--container-tile),100%),1fr))] gap-stack">
            {[0, 1, 2].map((i) => <Card key={i}><Skeleton lines={3} /></Card>)}</div>
        : (
          <div className="grid grid-cols-[repeat(auto-fit,minmax(min(var(--container-tile),100%),1fr))] gap-stack">
            {r.measures.filter((m) => m.headline).map((m) => <Tile key={m.key} m={m} />)}
          </div>
        )}
      <Hint>The three numbers Reports leads with, read for this project's requests only.</Hint>
      <RuleRefs rules={[{ file: "core/metrics.py", key: "HEADLINE" }, { file: "core/metrics.py", key: "Slice" }]} />
    </section>
  );
}

function Tile({ m }: { m: Measure }) {
  const label = m.label.replace(", median hours", ", median");
  const before = numberIn(m.last), top = Math.max(m.value || 0, before || 0) || 1;
  const [num, ...unit] = m.text.split(" ");
  const says = compared(m.key, m.value, before);
  const bar = (v: number | null, look: string) => <span className="flex h-gap min-w-0"><span style={{ "--w": `${((v || 0) / top) * 100}%` } as React.CSSProperties} className={cn("w-[var(--w)] rounded-[calc(var(--radius-control)/3)]", look)} /></span>;
  return (
    <Card className="pj-tile content-start gap-gap" data-tile={m.key} aria-label={label}>
      <h3 className="m-0 text-small font-normal text-muted">{label}</h3>
      {m.value === null ? (
        <><p className="m-0 text-subheading text-muted">Not measured</p><Hint>{m.why}</Hint></>
      ) : (
        <>
          <p className="m-0 flex flex-wrap items-baseline gap-x-gap"><span className="text-number tabular-nums">{num}</span><span className="font-semibold">{unit.join(" ")}</span>
            {m.sub ? <span className="text-small text-muted">{m.sub}</span> : null}</p>
          <div role="img" aria-label={`${label}: last week ${m.text}${m.last ? `, the week before ${m.last}` : ""}`}
            className="grid grid-cols-[max-content_minmax(0,1fr)_max-content] items-center gap-x-gap gap-y-inline text-small text-muted">
            <span>Last week</span>{bar(m.value, "bg-accent")}<span className="tabular-nums text-text">{m.text}</span>
            {m.last ? <><span>Week before</span>{bar(before, "bg-muted/50")}<span className="tabular-nums">{m.last}</span></> : null}
          </div>
          {says ? <p className="m-0 text-small" data-compared="">{says}</p> : null}
        </>
      )}
    </Card>
  );
}

// --- a stage with no exit, read only --------------------------------------------------------------------------------
// A stage with no exit: nothing moves the project on, and the stages are changed in Flows > Projects.
function Stuck({ p, d }: { p: Project; d: Data }) {
  return (
    <Banner tone="warn" data-stuck="" title="A stage with no exit: nothing moves it on.">
      <Hint small={false} data-stuck-why="">{p.stuck}.</Hint>
      <Row><AppLink to={PATHS["area:flows-projects"]} data-go="area:flows-projects">Change your stages in Flows &gt; Projects</AppLink><RuleRef rule={d.rules?.stages} /></Row>
    </Banner>
  );
}

// Read only: a person who may change neither the list nor the zoom, nor say the word that moves the project on.
function ReadOnly({ p, d }: { p: Project; d: Data }) {
  if (d.change?.may || p.move?.may) return null;
  return (
    <Hint data-read-only="">
      You may change nothing here: the outcome list and the zoom need the release right, and a move needs the word its stage names. <RuleRef rule={d.rules?.change} />
    </Hint>
  );
}

// --- the list's asks ------------------------------------------------------------------------------------------------
// The asks on the list itself (check 1): each reply a person's word on the request.
function Asks({ p }: { p: Project }) {
  if (!p.asks.length) return null;
  return (
    <div className="pj-card grid min-w-0 gap-gap" data-list-asks="" id="pj-asks">
      <Label>The list waits for your word</Label>
      <Card className="gap-0 p-0 wide:p-0">
        {p.asks.map((a) => (
          <div key={a.id} className="s-row grid min-w-0 gap-gap border-0 border-b border-solid border-border p-card last:border-b-0" data-ask={a.id}>
            <div className="s-row-l grid min-w-0 gap-inline">
              <p className="s-row-t m-0 font-semibold">{a.what}</p>
              <p className="s-row-d m-0 text-small text-muted">{a.found}</p>
              <p className="s-row-d m-0 text-small text-muted">If nobody answers: {a.if_no_answer}</p>
            </div>
            <div className="s-row-c said-c flex flex-wrap gap-gap">
              {a.options.map(([w, does]) => <Word key={w} word={w} target={a.issue} does={`${does.charAt(0).toUpperCase()}${does.slice(1)}.`} issue={a.issue} text={w} keep={`projects ask ${a.id}`} />)}
            </div>
          </div>
        ))}
      </Card>
    </div>
  );
}

// --- the outcome items ----------------------------------------------------------------------------------------------
// The groups the items fall in, no path first: what needs a path leads.
const GROUPS = ["no path", "in work", "waiting", "no request", "true", "dropped"];

function Outcomes({ p, d }: { p: Project; d: Data }) {
  const numbered = p.items.map((it, i) => ({ it, n: i + 1 }));
  const groups = GROUPS.map((g) => ({ g, rows: numbered.filter(({ it }) => stateOf(it) === g) })).filter((x) => x.rows.length);
  return (
    <div className="pj-card grid min-w-0 gap-gap" data-outcomes="">
      <Card className="pj-oc gap-0 overflow-hidden p-0 wide:p-0" aria-label="Outcome items">
        <div className="flex flex-wrap items-center justify-between gap-x-card gap-y-inline border-0 border-b border-solid border-border px-card py-stack">
          <h2 className="m-0"><Label as="span">Outcome items</Label></h2>
          <Hint as="span">Every item needs a path: done, in work, or waiting on a named event.</Hint>
        </div>
        {groups.map(({ g, rows }) => (
          <section key={g} className="grid min-w-0" data-item-group={g} aria-label={kindOf(g).words}>
            <h3 className={cn("m-0 flex items-center gap-gap border-0 border-b border-solid border-border bg-page px-card py-gap text-small font-semibold", g === "no path" ? "text-warning" : "text-text")}>
              {kindOf(g).words}<span className="font-normal text-muted tabular-nums">{rows.length}</span>
            </h3>
            {rows.map(({ it, n }) => <ItemRow key={n} it={it} n={n} d={d} />)}
          </section>
        ))}
      </Card>
      <BlockSays p={p} />
      {p.requests.length ? null : <Hint>No released request carries this list yet. A request takes it when it is released, and its plan then serves each item.</Hint>}
      <WaitingSays p={p} what="outcomes" />
      <ListEditor p={p} d={d} />
    </div>
  );
}

// Where the list and the stage come from: the project's block in its description on the board, as the watch last read
// it. A block under the heading from before projects reads the same, and the setup check names it. Where the block
// says another stage than the project, a move said why: it waits to be written in the block until the writes of the
// board are on (core/projects.py `TO_WRITE`), and after that only Mandately writes the stage there.
function BlockSays({ p }: { p: Project }) {
  const b = p.block;
  if (!b) return null;
  const moved = b.stage && p.stage && b.stage !== p.stage
    ? (p.unwritten ? ` Its block still says ${stageTitle(b.stage_name)}: the project moved to ${stageTitle(p.stage_name)} on an exit word, and Mandately writes that in the block once the writes of your board are on.`
      : ` Its block says ${stageTitle(b.stage_name)}, and the project moved to ${stageTitle(p.stage_name)} on an exit word. Once a project has started, only an exit word moves its stage.`)
    : "";
  const read = `Read from the ## Outcomes block in its description on your board: ${pluralOf(p.listed.length, "outcome item", "outcome items")}${b.stage ? `, at ${stageTitle(b.stage_name)}` : ""}.`;
  const old = b.old ? " Its block still has the heading from before projects, which reads the same." : "";
  return (
    <Row data-block="">
      <Hint as="span">{read + moved + old}</Hint>
      <RuleRef rule={b.rule} />
    </Row>
  );
}

const PLAYBOOK_OF = (pb: string) => `${words(pb, true)} playbook`;
const phasesWords = (ph: { playbook: string; phases: Phase[] }) =>
  `${PLAYBOOK_OF(ph.playbook)}: ${ph.phases.filter((x) => x.on).map((x) => `${words(x.name)} ${x.state}`).join(", ")}`;

// An item on one line (its state's dot, its words, its phases as dots, how many issues serve it or that none does), and
// what opens under it: its path in words (who serves it, what it waits on, why it has none), where its issues are in
// their playbook's phases, and the rule that decides it.
function ItemRow({ it, n, d }: { it: Item; n: number; d: Data }) {
  const st = stateOf(it), served = it.served_by.length;
  const by = served ? <>Served by {keys(it.served_by)}</> : null;
  const waits = (it.waits.length ? it.waits : ["an event"]).map((w, i) => <React.Fragment key={i}>{i ? "; " : ""}{waitSaid(w)}</React.Fragment>);
  const path: React.ReactNode = it.state === "no path" ? <>{it.no_path} A request that names this item gives it a path.</>
    : it.no_path ? <>{it.no_path}{by ? <> {by}.</> : null}</>
    : it.state === "true" || it.state === "in work" ? by
    : it.state === "waiting" ? <>{by ? <>{by}. It </> : "It "}{waits}.</>
    : it.state === "dropped" ? "A person's word let it go." : null;
  const side = st === "no path" ? (served ? pluralOf(served, "issue", "issues") : "No issue serves it")
    : st === "no request" ? "No request yet" : st === "dropped" ? "Dropped" : served ? pluralOf(served, "issue", "issues") : "";
  const rule = it.phases ? { file: "playbooks.yml", key: `playbooks.${it.phases.playbook}` } : d.rules?.item;
  return (
    <OpenRow id={`item-${n}`} label={`How "${it.text}" is served`} data-item={String(n)} data-state={st} className="pj-item"
      lead={<><StateDot state={st} /><span className="s-row-t min-w-0">{it.text}</span></>}
      meta={<>
        {it.phases && it.phases.phases.length ? <PhaseDots phases={it.phases.phases} says={phasesWords(it.phases)} /> : null}
        {side ? <span className={st === "no path" ? "text-warning" : undefined} data-side="">{side}</span> : null}
      </>}>
      {path ? <p className="m-0 text-small" data-path="">{path}</p> : null}
      {it.phases ? <p className="pev m-0 text-small [&_.off]:text-muted [&_.off]:line-through" data-phases={it.phases.playbook}>{PLAYBOOK_OF(it.phases.playbook)}: <PhasesSaid steps={it.phases.phases} /></p> : null}
      <RuleRef rule={rule} />
    </OpenRow>
  );
}

// "Epic playbook: shape done, plan done; now build; then check and ship", and the optional phases off after them.
function PhasesSaid({ steps }: { steps: Phase[] }) {
  const span = (ph: Phase) => <span key={ph.name} className={ph.on ? "" : "off"} data-phase={ph.name} data-phase-state={ph.state}
    title={ph.optional ? (ph.on ? "Optional, on at this stage" : "Optional, off at this stage") : undefined}>{words(ph.name)}</span>;
  const list = (xs: Phase[], after = "") => xs.map((ph, i) => <React.Fragment key={ph.name}>{i ? (i === xs.length - 1 ? " and " : ", ") : ""}{span(ph)}{after}</React.Fragment>);
  const of = (state: string) => steps.filter((ph) => ph.on && ph.state === state);
  const [done, now, next, off] = [of("done"), of("now"), of("next"), steps.filter((ph) => !ph.on)];
  const parts = [done.length ? list(done, " done") : null, now.length ? <>now {span(now[0])}</> : null,
    next.length ? <>{now.length ? "then " : "closed before "}{list(next)}</> : null].filter(Boolean);
  return <>{parts.map((x, i) => <React.Fragment key={i}>{i ? "; " : ""}{x}</React.Fragment>)}.{off.length ? <> Off at this stage: {list(off)}.</> : null}</>;
}

function ListEditor({ p, d }: { p: Project; d: Data }) {
  const [items, setItems] = React.useState<string[] | null>(null);
  const box = React.useRef<HTMLOListElement>(null);
  const change = useProjectChange((at) => [`You changed the outcome list at ${at}.`, NEXT_PASS], () => setItems(null));
  if (!items) return <EditButton what="outcomes" label="Change the outcome list" d={d} onOpen={() => { change.reset(); setItems(p.listed.slice()); }} />;
  const n = items.length;
  const move = (i: number, by: number) => { const next = items.slice(); const [it] = next.splice(i, 1); next.splice(i + by, 0, it); setItems(next); };
  return (
    <Card className="pj-edit gap-gap wide:p-card" data-list-edit="">
      <Label>The new outcome list</Label>
      <Hint>Add, reword, reorder or remove items. Each item says what must be true at the project's end.</Hint>
      <ol ref={box} className="pj-edit-l m-0 grid list-none gap-gap p-0">
        {items.map((it, i) => (
          <li key={i} className="pj-edit-i flex min-w-0 flex-wrap items-center gap-gap" data-edit-item={String(i + 1)}>
            <span className="oc-n text-small text-muted" aria-hidden="true">{i + 1}</span>
            <Input className="min-w-0 grow basis-0" value={it} maxLength={200} aria-label={`Outcome item ${i + 1}`}
              onChange={(e) => setItems(items.map((x, j) => (j === i ? e.target.value : x)))} />
            <Button tone="ghost" disabled={i === 0} aria-label={`Move item ${i + 1} up`} onClick={() => move(i, -1)}>Up</Button>
            <Button tone="ghost" disabled={i === n - 1} aria-label={`Move item ${i + 1} down`} onClick={() => move(i, 1)}>Down</Button>
            <Button tone="ghost" aria-label={`Remove item ${i + 1}`} onClick={() => setItems(items.filter((_, j) => j !== i))}>Remove</Button>
          </li>
        ))}
      </ol>
      <Row><Button tone="ghost" data-add-item="" onClick={() => {
        setItems([...items, ""]);
        requestAnimationFrame(() => { const ins = box.current?.querySelectorAll("input"); ins?.[ins.length - 1]?.focus(); });
      }}>Add an item</Button></Row>
      <InlineConfirm question={`Change the outcome list of ${p.name}? It is recorded as your word. ${NEXT_PASS}`} yes="Change the list"
        sending={change.isPending} onYes={() => change.mutate({ project: p.name, outcomes: items })} onNo={() => setItems(null)}
        refused={change.error?.message} />
    </Card>
  );
}

// --- what happened to it --------------------------------------------------------------------------------------------
// Its moves between stages and the changes to its list, newest first, each with the rule that recorded it; the rest on
// its Changes tab.
const SHOWN = 8;
function Activity({ p }: { p: Project }) {
  const moved = p.moves.map((m) => ({ at: m.at, rule: m.rule, hooks: m.rule === "projects.moved" ? { "data-moved": m.verdict } : {},
    says: m.rule === "projects.started" ? `Started at ${words(m.to)}, as the watch read its block.`
      : m.verdict === "proceed" ? `${m.by} moved it to ${stageTitle(m.to)}.` : `${m.by}'s move was refused: ${m.reason}` }));
  const changed = p.changes.map((c) => ({ at: c.at, rule: c.rule, hooks: { "data-changed": c.rule },
    says: <>{c.rule === "outcomes.agreed" ? (c.by ? `${c.by} agreed the list` : "The list was agreed")
      : c.rule === "projects.dropped" ? "A change from this page was not written"
      : c.by ? `${c.by} changed the list on this page` : "The list changed on the board"}{c.request ? <> on <IssueRef issue={c.request} /></> : null}.</> }));
  const rows = [...moved, ...changed].sort((a, b) => b.at.localeCompare(a.at));
  if (!rows.length) return null;
  return (
    <section className="grid min-w-0 gap-gap" aria-label="Activity" data-activity="">
      <Label as="p">Activity</Label>
      <ol className="pj-moves m-0 grid list-none p-0" data-moves="">
        {rows.slice(0, SHOWN).map((r, i) => (
          <li key={i} className="grid grid-cols-[calc(var(--spacing-section)*2)_auto_minmax(0,1fr)] items-start gap-stack py-gap text-small" {...r.hooks}>
            <span className="tabular-nums text-muted" title={when(r.at)}>{dayOf(r.at, { month: "short" })}</span>
            <span aria-hidden="true" className="mt-gap inline-block size-gap rounded-full bg-muted/50" />
            <span className="min-w-0">{r.says}</span>
          </li>
        ))}
      </ol>
      <RuleRefs rules={rows.slice(0, SHOWN).map((r) => ({ file: r.rule.startsWith("outcomes.") ? "core/outcomes.py" : "core/projects.py", key: r.rule }))} />
      {rows.length > SHOWN ? <AppLink to={`/projects/${encodeURIComponent(p.name)}?tab=changes`} className="text-small">Every change on its Changes tab</AppLink> : null}
    </section>
  );
}

// --- its facts ------------------------------------------------------------------------------------------------------
// The stages, in order (playbooks.yml `projects.stages`), as the read gives them, else as the file writes them; a file
// from before STK-3055 names the phases each turns on in a `stages` mapping. What a stage turns on is said as the file
// writes it, as today's page says it (`check`, or `epic.switch_on`); the read names each with its playbook, so the words
// wait for the file (`ready`) and never show the read's names first.
type Stages = { names: string[]; of: (s: string) => Stage; ready: boolean };
function useStages(read: Stage[]): Stages {
  const file = useRulesFile("playbooks.yml");
  const doc0 = docOf(file.data) || {};
  const doc: Stage[] = isObj(doc0.projects) && Array.isArray((doc0.projects as Obj).stages) ? ((doc0.projects as Obj).stages as unknown[]).filter(isObj) as Stage[]
    : read.map((s) => ({ ...s, turns_on: isObj(doc0.stages) ? ((doc0.stages as Obj)[s.name] as string[]) || [] : s.turns_on }));
  const names = read.length ? read.map((s) => s.name) : doc.map((s) => s.name);
  return { names, of: (s) => doc.find((x) => x.name === s) || read.find((x) => x.name === s) || { name: s }, ready: !file.isPending };
}
const onOf = (st: Stage) => (st.turns_on || []).map(String);
const exitOf = (st: Stage) => (Array.isArray(st.exit) ? st.exit : st.exit ? [st.exit] : []).map(String);
const whoOf = (st: Stage, k: string) => { const w = st.who; return isObj(w) ? String((w[k] ?? w["*"]) ?? "") || null : typeof w === "string" ? w : null; };
const onSays = (on: string[]) => (on.length ? `it turns on ${andList(on.map((x) => words(x)))} in every piece of work of a project at this stage.` : "it turns on no optional phase, so the work follows its playbook as written.");

function Fact({ name, children, ...rest }: { name: string; children: React.ReactNode; [k: `data-${string}`]: string }) {
  return (
    <div className="pj-fact grid grid-cols-[calc(var(--spacing-section)*3.25)_minmax(0,1fr)] items-start gap-x-stack gap-y-inline border-0 border-t border-solid border-border py-stack text-small" {...rest}>
      <dt className="text-muted">{name}</dt><dd className="m-0 grid min-w-0 gap-gap">{children}</dd>
    </div>
  );
}

function Facts({ p, d, s }: { p: Project; d: Data; s: Shape }) {
  const w = p.week, cur = d.week?.currency || "";
  const [all, setAll] = React.useState(false);
  const few = p.requests.length <= 3;
  const names = d.stages.map((x) => x.name), last = !!p.stage && names.indexOf(p.stage) === names.length - 1;
  const ran = !w || !w.runs ? (w && w.unpriced ? `${pluralOf(w.unpriced, "agent run", "agent runs")} with no price yet.` : "No agent run so far.")
    : `${money(w.cost, cur)} over ${pluralOf(w.runs, "agent run", "agent runs")}, ${w.outcome >= w.cost ? "all" : w.outcome ? `${Math.round((w.outcome / w.cost) * 100)}%` : "none"} on its outcome items.`;
  return (
    <aside className="pj-facts grid min-w-0 grow basis-[calc(var(--spacing-section)*10)] content-start" aria-label="Its facts">
      <dl className="m-0 grid min-w-0">
        <Fact name="Stage" data-fact="stage"><StagesPart p={p} d={d} /></Fact>
        <Fact name="Moves on" data-fact="moves-on">
          {p.move ? <EndsSays m={p.move} /> : p.stuck ? <span>Nothing moves it on: its stage has no exit.</span>
            : last ? <Hint data-move-end="">The last stage: nothing follows it.</Hint> : null}
          <MoveControl p={p} />
        </Fact>
        <Fact name="Health" data-fact="health"><span className="flex min-w-0"><HealthLabel h={s.health} /></span></Fact>
        <Fact name="Progress" data-fact="progress">
          <span className="flex items-center gap-gap"><Ring done={s.done} of={s.listed} className="size-[calc(var(--spacing-control)*0.75)]" />
            {p.listed.length ? `${s.done} of ${pluralOf(s.listed, "outcome item", "outcome items")} done` : "No outcome list"}</span>
        </Fact>
        <Fact name="Requests" data-fact="requests">
          <span>{pluralOf(p.requests.length, "request", "requests")}, {pluralOf(p.open, "open issue", "open issues")}</span>
          {p.requests.length && !few ? (
            <ShowAll n={p.requests.length} noun={p.requests.length === 1 ? "request" : "requests"} all={all} onClick={() => setAll(!all)} data-show-requests="" />
          ) : null}
          {p.requests.length && (few || all) ? <span className="flex flex-wrap gap-x-stack gap-y-inline" data-requests="">{p.requests.map((k) => <IssueRef key={k} issue={k} />)}</span> : null}
        </Fact>
        <Fact name="This week so far" data-fact="week"><span>{ran}</span></Fact>
        <Fact name="Next named event" data-fact="next">
          {s.next ? <span title={s.next.wait}>{s.next.day ? `${s.next.day}: ` : ""}{s.next.item}{s.next.day ? "" : `: ${s.next.wait}`}.</span> : <span className="text-muted">None ahead.</span>}
        </Fact>
        <Fact name="Asks" data-fact="asks">
          {p.asks.length ? <a href="#pj-asks">{pluralOf(p.asks.length, "ask waits", "asks wait")} for your word</a> : <span className="text-muted">None open</span>}
        </Fact>
        <Fact name="Rules" data-fact="rules">
          <RuleRefs rules={[d.rules?.stages, d.rules?.item, p.burnup?.rule, p.moves.some((m) => m.rule === "projects.moved") ? d.rules?.moved : null]} />
        </Fact>
      </dl>
    </aside>
  );
}

// The project's stages on the team's path, each a tab: the one it is at says "now", each says the word that ends it
// and whose it is (or "done", "the end"), and the one picked says what it turns on.
function StagesPart({ p, d }: { p: Project; d: Data }) {
  const st = useStages(d.stages);
  const who = useWhoOf();
  const [picked, setPicked] = React.useState(p.stage || st.names[0]);
  const at = st.names.indexOf(p.stage || "");
  const klass: string | null | undefined = p.move ? p.move.class : null;     // null still reads the path: today's `klass !== undefined`
  const short = (w: string | null) => {
    if (!w) return "its result";
    if (w === "alone") return "alone";
    const i = who(w);
    return i.agent ? `the ${w}` : i.people.length ? i.people.join(", ") : "nobody yet";
  };
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const steps = st.names.map((s, i) => {
    const on = onOf(st.of(s)), exit = exitOf(st.of(s));
    const sub = klass !== undefined && at >= 0 && i < at ? "done"
      : klass !== undefined && at >= 0 && i > at ? (exit.length ? `${exit.join(" or ")}: ${short(whoOf(st.of(s), String(klass)) || "owner")}` : "the end")
      : on.length ? `turns on ${on.length} ${on.length === 1 ? "phase" : "phases"}` : "turns on nothing";
    return { s, now: s === p.stage, name: stageTitle(s), sub, on: s === picked, title: STAGE_ABOUT[s] || undefined };
  });
  const key = (e: React.KeyboardEvent, i: number) => {    // arrow keys move along the path, as a tablist's do
    const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    const j = (i + by + steps.length) % steps.length;
    refs.current[j]?.focus();
    setPicked(steps[j].s);
  };
  return (
    <div className="grid min-w-0 gap-gap" data-stages="">
      <div role="tablist" aria-label="The project's stages" aria-orientation="vertical" className="path grid min-w-0 gap-px">
        {steps.map((x, i) => (
          <button key={x.s} ref={(el) => { refs.current[i] = el; }} type="button" role="tab" aria-selected={x.on} tabIndex={x.on ? 0 : -1}
            title={x.title} onClick={() => setPicked(x.s)} onKeyDown={(e) => key(e, i)}
            className={cn("pstep grid min-h-control min-w-0 cursor-pointer grid-cols-[auto_minmax(0,1fr)] items-center gap-x-gap rounded-control border-0 bg-transparent px-inline py-inline text-left font-text text-small hovered:bg-page",
              x.on && "on bg-page", x.now ? "font-semibold text-text" : "text-muted")}>
            <span aria-hidden="true" className={cn("box-border inline-block size-[calc(var(--spacing-gap)*1.25)] rounded-full", x.now ? "bg-accent" : "border border-solid border-muted")} />
            <span className="min-w-0">
              <span className="pstep-n">{x.name}</span>{x.now ? <> <span className="pstep-k font-normal text-muted">now</span></> : null}
              <span className="pstep-s block truncate font-normal text-muted" title={x.sub}>{x.sub}</span>
            </span>
          </button>
        ))}
      </div>
      {st.ready ? <Hint data-stage-says="">{stageTitle(picked)}{picked === p.stage ? ", where it is now" : ""}: {onSays(onOf(st.of(picked)))}</Hint> : null}
    </div>
  );
}

// Whose word ends the stage, for the project's class: "Build ends when Ann says release."
function EndsSays({ m }: { m: Move }) {
  const who = useWhoOf();
  const says = (w?: string | null) => {
    if (!w) return "no word: it ends on its result";
    if (w === "alone") return "nobody: it moves on alone";
    const i = who(w);
    if (w === "owner") return `the owner (${whoNames(i.people)})`;
    return i.agent ? `the ${w}` : `whoever holds ${w} (${whoNames(i.people)})`;
  };
  return <span data-ends={m.from}>{stageTitle(m.from)} ends when {m.holders && m.holders.length ? orList(m.holders) : says(m.who)} says {orList(m.words)}.</span>;
}

// A move to the next stage, as the person's word (STK-3055): its button names the stage it moves to, then the word and
// its confirmation, then the recorded state. A person whose word it is not sees it off, with whose word it is.
function MoveControl({ p }: { p: Project }) {
  const m = p.move, waits = (p.waiting || []).filter((w) => w.word);
  const [open, setOpen] = React.useState(false);
  const [word, setWord] = React.useState(m?.words[0] || "");
  const [said, setSaid] = React.useState("");
  const saidId = React.useId();
  const change = useProjectChange((at) => [`You said ${word} at ${at}.`, RECORDS], (at) => { setSaid(clockOf(at)); setOpen(false); });
  const notes = (
    <>
      {waits.map((w) => <Hint key={w.word!} data-move-waits={w.word!}>{w.name} said {w.word} at {clockOf(w.at)} to move it to {stageTitle((w.move || [])[1])}. {RECORDS}</Hint>)}
      {p.unwritten ? <Hint data-unwritten="">Mandately writes {stageTitle(p.unwritten)} in the project's block on your board once its writes are on.</Hint> : null}
    </>
  );
  if (!m) return <div className="grid gap-gap" data-move="">{notes}</div>;
  const label = `Move to ${stageTitle(m.to)}`;
  if (said && !waits.length) {          // said, until the read that says it waits comes in: the button off, as a word's
    return (
      <div className="grid gap-gap" data-move="">
        <Row>
          <Button disabled data-move-ask={m.to} data-said={said} aria-describedby={saidId}>{label}</Button>
          <span id={saidId} className="sr-only" data-move-said="">You said {word} at {said}. {RECORDS}</span>
        </Row>
        {notes}
      </div>
    );
  }
  const off = !m.may || waits.length > 0;
  return (
    <div className="grid gap-gap" data-move="">
      <Row>
        <Confirm label={label} disabled={off} aria-describedby={off && m.why ? "pj-why-move" : undefined} open={open} onOpenChange={(o) => { setOpen(o); if (o) change.reset(); }} title={label}
          buttonHooks={{ "data-move-ask": m.to }} askHooks={{ "data-move-edit": "" }} yesHooks={{ "data-say": word }}
          question={`Say ${word} to move ${p.name} from ${stageTitle(m.from)} to ${stageTitle(m.to)}? It is recorded as your word. ${RECORDS}`}
          yes={word} busy={change.isPending} onYes={() => change.mutate({ project: p.name, word })} refused={change.error?.message}>
          {m.words.length > 1 ? <Field label="The word"><NativeSelect value={word} onChange={(e) => setWord(e.target.value)} options={m.words.map((w) => [w, w] as const)} /></Field> : null}
        </Confirm>
      </Row>
      {off && m.why ? <Hint as="span" id="pj-why-move" data-no-right="">{m.why}</Hint> : null}
      {notes}
    </div>
  );
}
