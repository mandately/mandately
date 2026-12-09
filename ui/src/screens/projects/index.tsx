// Now > Projects (STK-3075, reworked to the canvas's AppProjects in STK-3716; UI6 to UI9, UI25; redrawn as Linear draws
// its projects in STK-5188): the list (list.tsx) groups the projects by stage, one dense row each that opens in place;
// a project picked opens its own page (/projects/<name>), a screen's worth of detail in four tabs: Overview (overview.tsx:
// its progress over the weeks, last week's three numbers for its requests, its outcome items by where each stands, what
// happened to it, and its facts in a side column: its stage with Move to the next and whose word ends its stage, its
// health, requests, week so far and next named event), Progress (outcome items over time, the checks on its plan, the
// matrix of each epic as a grid with its gaps, and milestones and the project graph drawn off), Changes (the changes to
// its list) and Settings (its zoom). A person who holds `release` changes the outcome list and the zoom there, the person
// a stage names moves the project on with that word: each kept on the ledger as them (POST /api/project) and recorded
// on the watch's next pass. Every row names the rule that decides it, with its file. Everything comes from /api/projects
// (cli/projects.py), the stages from playbooks.yml and last week's three numbers from /api/reports sliced to the
// project; mand admin with no stack says it is not read.
import * as React from "react";
import { Checkbox, Field, NativeSelect } from "@/kit/controls";
import { WeekBars } from "@/kit/figures";
import { ItemPage, type ItemTab } from "@/kit/page";
import { Badge, Card, Hint, IssueRef, Label, NotBuilt, NotBuiltSays, NotRead, Row, RuleRef, RuleRefs, Table, InlineConfirm } from "@/kit/parts";
import { isObj, type Obj } from "@/lib/obj";
import { docOf, useRulesFile } from "@/lib/rules";
import { useSession } from "@/lib/session";
import { andList, clockOf, pluralOf, when } from "@/lib/words";
import { stageTitle } from "@/lib/flows";
import type { ScreenProps } from "@/shell/screens";
import { ProjectList, OnBoard } from "./list";
import { EditButton, keys, NO_LIST_YET, PLAYBOOKS_DOCS, shapeOf, useProjectChange, WaitingSays, NEXT_PASS,
  type Data, type Matrix, type Project } from "./model";
import { Overview } from "./overview";

const PROJECT = "area:projects:";      // a project's own page, `area:projects:<name>` at /projects/<name>

export default function Projects({ view }: ScreenProps) {
  return view.startsWith(PROJECT) ? <ProjectPage name={view.slice(PROJECT.length)} /> : <ProjectList />;
}

// A project's own page, from the list's read: a line that says its stage and its outcome items by where they stand, the
// board as its action, then its detail divided by tabs (`?tab=`): what it is and how it goes (Overview), how it moves
// (Progress), what changed (Changes), and what you read of it (Settings).
const TABS: readonly ItemTab<Data>[] = [["overview", "Overview"], ["progress", "Progress"], ["changes", "Changes"], ["settings", "Settings"]]
  .map(([value, label]) => ({ value, label, hooks: { "data-tab": value } }));

function ProjectPage({ name }: { name: string }) {
  const of = (d: Data) => d.projects.find((x) => x.name === name);
  return (
    <ItemPage<Data> route="/api/projects" kicker="Projects" name={name} tabs={TABS} localLead="" skeleton={6}
      notRead={<div data-projects-local=""><NotRead /></div>}
      meta={(d) => { const p = of(d); return p ? <About p={p} /> : null; }} actions={() => <OnBoard label="Open on the board" />}>
      {(tab, d) => { const p = of(d); return p ? <Detail key={p.name} p={p} d={d} tab={tab} /> : null; }}
    </ItemPage>
  );
}

// "New development. 4 of 10 outcome items done, 1 waiting on a named event, 5 with no path."
function About({ p }: { p: Project }) {
  const s = shapeOf(p), c = s.counts;
  const parts = [c["in work"] ? `${c["in work"]} in work` : "", c.waiting ? `${c.waiting} waiting on a named event` : "",
    s.nopath ? `${s.nopath} with no path` : "", c["no request"] ? `${c["no request"]} with no request yet` : ""].filter(Boolean);
  return (
    <span data-about="">{p.stage ? stageTitle(p.stage_name) : "No stage"}. {p.listed.length
      ? `${s.done} of ${pluralOf(s.listed, "outcome item", "outcome items")} done${parts.length ? `, ${parts.join(", ")}` : ""}.`
      : "No outcome list yet."}</span>
  );
}

function Detail({ p, d, tab }: { p: Project; d: Data; tab: string }) {
  return (
    <div className="pj-detail grid min-w-0 gap-card" data-shown-project={p.name}>
      {!p.listed.length ? null : tab === "progress" ? (
        <>
          <div className="pj-two grid min-w-0 gap-card roomy:grid-cols-2 roomy:items-start"><Burnup p={p} asOf={d.as_of} /><Milestones /></div>
          <Checks p={p} d={d} />
          <Matrices p={p} d={d} />
          <Graph />
        </>
      ) : tab === "changes" ? <Changes p={p} /> : tab === "settings" ? <Zoom p={p} d={d} /> : <Overview p={p} d={d} />}
      {p.listed.length ? null : (
        <div className="grid gap-gap" data-no-list="">
          <p className="say m-0">{NO_LIST_YET}</p>
          <a href={PLAYBOOKS_DOCS} target="_blank" rel="noopener noreferrer">Read how to give a project its outcome list</a>
        </div>
      )}
    </div>
  );
}

// Outcome items over time: per week, the items done of the list, this week last.
function Burnup({ p, asOf }: { p: Project; asOf?: string }) {
  const b = p.burnup;
  if (!b) return null;
  const top = Math.max(1, ...b.weeks.map((w) => w.scope));
  return (
    <Card className="pj-card" data-burnup="" aria-label="Outcome items over time">
      <Label>Outcome items over time</Label>
      <WeekBars label="Outcome items over time" bars={b.weeks.map((w) => ({ key: w.week, label: w.week, value: `${w.done}/${w.scope}`,
        share: w.scope / top, done: w.scope ? w.done / w.scope : 0, aria: `${w.week}: ${w.done} of ${w.scope} done`, hooks: { "data-week": w.week } }))} />
      <Hint>Outcome items done against the list, each week.</Hint>
      <Row><RuleRef rule={b.rule} />{asOf ? <Hint as="span" data-as-of="">As of {clockOf(asOf)}.</Hint> : null}</Row>
    </Card>
  );
}

// Milestones (UI25): named checkpoints in a project, drawn off until an engine holds them.
function Milestones() {
  return (
    <Card className="pj-card" data-milestones="" aria-label="Milestones">
      <Label>Milestones</Label>
      <Hint>Named checkpoints in the outcome list, each done when its own test passes.</Hint>
      <NotBuilt label="Add a milestone" keyName="milestones" tone="quiet" />
    </Card>
  );
}

function Graph() {
  const nb = useSession().session?.not_built?.["project-graph"];
  return (
    <div className="grid gap-gap" data-graph="">
      <Label>The project graph</Label>
      <Hint>Projects and their requests as one picture, with what waits on what.</Hint>
      <Row><NotBuiltSays what={nb?.what} issue={nb?.issue} /></Row>
    </div>
  );
}

const CHECKS: [string, string, string | null][] = [["serves_outcome", "Work that serves no outcome", "none"], ["live_path", "Every outcome item has a path", null],
  ["build_waits_on_building", "Building waits only on building", "yes"]];
function Checks({ p, d }: { p: Project; d: Data }) {
  const n = p.items.length, ok = n - p.flagged;
  return (
    <div className="grid min-w-0 gap-gap" data-checks="">
      <Label>The checks on this plan</Label>
      <div className="pj-checks grid gap-gap">
        {CHECKS.map(([key, label, fine]) => {
          const ks = p.findings[key] || [];
          const said = key === "live_path" ? <>{ok === n ? `all ${n}` : `${ok} of ${n}`}{ks.length ? <>: the watch asked on {keys(ks)}</> : null}</>
            : ks.length ? <>{ks.length} {ks.length === 1 ? "issue" : "issues"}: {keys(ks)}</> : fine;
          const holds = key === "live_path" ? ok === n : !ks.length;
          return (
            <div key={key} className="pj-check-r flex min-w-0 flex-wrap items-center gap-gap">
              <Badge tone={holds ? "ok" : "warn"}>{holds ? "holds" : "found"}</Badge>
              <p className="pj-check m-0" data-plan-check={key}>{label}: <b>{said}</b></p>
            </div>
          );
        })}
      </div>
      <Hint>The watch runs these checks on every plan change, and asks the people who hold release when one fails.</Hint>
      <RuleRefs rules={CHECKS.map(([key]) => d.rules?.checks?.[key])} />
    </div>
  );
}

// The matrix of each epic as a grid (the 100% rule): rows its inventory lines, columns its definition of done, each cell
// an item's key or n/a with its reason, and what keeps it from being full.
const KEY = /^[A-Z][A-Z0-9]*-[0-9]+$/;
function Matrices({ p, d }: { p: Project; d: Data }) {
  const ms = p.matrices || [];
  return (
    <div className="grid min-w-0 gap-gap" data-matrices="">
      <Label>The matrix of each epic</Label>
      {ms.length ? ms.map((m) => <MatrixGrid key={m.request} m={m} />)
        : <><Hint data-no-matrix="">No epic maps a matrix here: the project's block names no inventory, or no epic of it serves an item.</Hint><RuleRef rule={d.rules?.matrix} /></>}
    </div>
  );
}

function MatrixGrid({ m }: { m: Matrix }) {
  const cell = (v?: string | null) => !v ? <Badge tone="warn" data-cell="blank">blank</Badge>
    : /^n\/a:/i.test(v) ? <Hint as="span" small={false} data-cell="n/a" title={v.replace(/^n\/a:\s*/i, "")}>{v}</Hint>
    : KEY.test(v.toUpperCase()) ? <span data-cell="key"><IssueRef issue={v.toUpperCase()} /></span> : <span data-cell="other">{v}</span>;
  return (
    <div className="pj-matrix grid min-w-0 gap-gap" data-matrix={m.request} data-full={String(m.full)}>
      <Row>
        <IssueRef issue={m.request} /><span className="strong font-semibold">{m.title.replace(new RegExp(`^${m.request}:\\s*`), "")}</span>
        {m.outcome ? <Hint as="span">outcome {m.outcome}</Hint> : null}
        {m.full ? <Badge tone="ok" data-matrix-says="">Full</Badge> : <span className="pj-says text-small" data-matrix-says="">Not full: {m.gaps[0]}</span>}
      </Row>
      {m.rows.length && m.columns.length ? (
        <Table head={["Row", ...m.columns]} className="pj-grid-m">
          {m.rows.map((r) => (
            <tr key={r.row} data-row={r.row}>
              <td className="key"><span className="grid gap-px"><span>{r.row}</span>{r.from ? <span className="from font-code text-label text-muted">{r.from}</span> : null}</span></td>
              {m.columns.map((c) => <td key={c} data-col={c}>{cell(r.cells[c])}</td>)}
            </tr>
          ))}
        </Table>
      ) : null}
      {m.gaps.length > 1 ? <ul className="pj-gaps m-0 grid gap-px pl-card" data-gaps="">{m.gaps.map((g, i) => <li key={i} className="hint text-small text-muted">{g}</li>)}</ul> : null}
      <Row><RuleRef rule={m.rule} />{m.by ? <Hint as="span">Mapped by {m.by}{m.at ? ` on ${when(m.at)}` : ""}.</Hint> : null}</Row>
    </div>
  );
}

function Changes({ p }: { p: Project }) {
  const rows = p.changes.slice().reverse();
  const title = (c: Project["changes"][number]) => c.rule === "outcomes.agreed" ? (c.by ? `${c.by} agreed the list` : "The list was agreed")
    : c.rule === "projects.dropped" ? "A change from this page was not written"
    : c.by ? `${c.by} changed the list on this page` : "The list changed on the board";
  return (
    <div className="grid min-w-0 gap-gap" data-changes="">
      <Label>Changes to the list · last 90 days</Label>
      {rows.length ? (
        <Card className="gap-0 p-0 wide:p-0">
          {rows.map((c, i) => (
            <div key={i} className="s-row grid min-w-0 gap-gap border-0 border-b border-solid border-border p-card last:border-b-0 roomy:grid-cols-[minmax(0,1fr)_auto]" data-change={c.rule}>
              <div className="s-row-l grid min-w-0 gap-inline">
                <p className="s-row-t m-0 font-semibold">{title(c)}</p>
                <p className="s-row-d m-0 text-small text-muted">{c.reason || ""}</p>
              </div>
              <div className="s-row-c said-c flex flex-wrap items-center gap-gap"><IssueRef issue={c.request} /><Hint as="span">{when(c.at)}</Hint></div>
            </div>
          ))}
        </Card>
      ) : <Hint>No change to the list in the last 90 days.</Hint>}
      <RuleRefs rules={rows.map((c) => ({ file: "core/projects.py", key: c.rule }))} />
    </div>
  );
}

// The zoom: none, one class of classes.yml, or phases: plan, build, and the phases of the playbooks.
function Zoom({ p, d }: { p: Project; d: Data }) {
  const z = p.zoom;
  const says = !z.length ? "No zoom: you read each item at its own class." : z.length === 1 && /^[A-Z]$/.test(z[0])
    ? `Zoom at class ${z[0]}: you read every item as a class ${z[0]} item. A zoom never asks and never changes who decides.`
    : `Zoom on ${andList(z)}: you read every item at ${z.length === 1 ? "that phase" : "those phases"}. A zoom never asks and never changes who decides.`;
  return (
    <div className="grid min-w-0 gap-gap" data-zoom={z.join(",")}>
      <Label>Zoom</Label>
      <p className="say m-0">{says}</p>
      <WaitingSays p={p} what="zoom" />
      <ZoomEditor p={p} d={d} />
      <RuleRef rule={d.rules?.zoom} />
    </div>
  );
}

const zoomSays = (z: string[]) => (!z.length ? "no zoom" : z.length === 1 && /^[A-Z]$/.test(z[0]) ? `class ${z[0]}` : andList(z));

function ZoomEditor({ p, d }: { p: Project; d: Data }) {
  const classes = (docOf(useRulesFile("classes.yml").data)?.classes || {}) as Obj;
  const playbooks = docOf(useRulesFile("playbooks.yml").data) || {};
  const phases = ["plan", "build"];
  for (const pb of Object.values(isObj(playbooks.playbooks) ? playbooks.playbooks as Obj : {}))
    for (const ph of (isObj(pb) && Array.isArray(pb.phases) ? pb.phases : []) as Obj[]) if (ph && ph.name && !phases.includes(String(ph.name))) phases.push(String(ph.name));
  const [e, setE] = React.useState<{ zoom: string[]; mode?: string } | null>(null);
  const change = useProjectChange((at) => [`You set the zoom at ${at}.`, NEXT_PASS], () => setE(null));
  if (!e) return <EditButton what="zoom" label="Set the zoom" d={d} onOpen={() => { change.reset(); setE({ zoom: p.zoom.slice() }); }} />;
  const isClass = e.zoom.length === 1 && /^[A-Z]$/.test(e.zoom[0]);
  const mode = !e.zoom.length && e.mode !== "phases" ? (e.mode || "none") : isClass ? "class" : "phases";
  const pick = (v: string) => setE({ mode: v, zoom: v === "class" ? [Object.keys(classes)[0] || "C"] : v === "phases" ? ["plan"] : [] });
  return (
    <Card className="pj-edit gap-gap wide:p-card" data-zoom-edit="">
      <Field label="Zoom"><NativeSelect value={mode} onChange={(ev) => pick(ev.target.value)} options={[["none", "No zoom"], ["class", "One class"], ["phases", "Phases"]]} /></Field>
      {mode === "class" ? (
        <Field label="Class"><NativeSelect value={e.zoom[0]} onChange={(ev) => setE({ ...e, zoom: [ev.target.value] })}
          options={Object.entries(classes).map(([c, v]) => [c, `${c}, ${(isObj(v) && v.name) || ""}`] as const)} /></Field>
      ) : mode === "phases" ? (
        <div className="pj-zoom-ph flex flex-wrap gap-stack" role="group" aria-label="Phases">
          {phases.map((ph) => (
            <span key={ph} data-zoom-phase={ph}>
              <Checkbox label={ph} checked={e.zoom.includes(ph)}
                onChange={(ev) => setE({ ...e, zoom: ev.target.checked ? phases.filter((x) => x === ph || e.zoom.includes(x)) : e.zoom.filter((x) => x !== ph) })} />
            </span>
          ))}
        </div>
      ) : null}
      <InlineConfirm question={`Set the zoom of ${p.name} to ${zoomSays(e.zoom)}? It is recorded as your word. ${NEXT_PASS}`} yes="Set the zoom"
        sending={change.isPending} onYes={() => { if (!(mode === "phases" && !e.zoom.length)) change.mutate({ project: p.name, zoom: e.zoom }); }}
        onNo={() => setE(null)} refused={change.error?.message} />
    </Card>
  );
}
