// Now > Projects (STK-3075, reworked to the canvas's AppProjects in STK-3716; UI6 to UI9, UI25; redrawn as Linear draws
// its projects in STK-5188): the list (list.tsx) groups the projects by stage, one dense row each that opens in place;
// a project picked opens its own page (/projects/<name>), a screen's worth of detail in four tabs: Overview (overview.tsx:
// its progress over the weeks, last week's three numbers for its requests, its outcome items by where each stands, what
// happened to it, and its facts in a side column: its stage with Move to the next and whose word ends its stage, its
// health, requests, week so far and next named event), Progress (outcome items over time, the checks on its plan, the
// matrix of each epic as a grid with its gaps, its milestones and the project graph), Changes (the changes to its list)
// and Settings (its zoom). A person who holds `release` changes the outcome list, the milestones and the zoom there, the person
// a stage names moves the project on with that word: each kept on the ledger as them (POST /api/project) and recorded
// on the watch's next pass. Every row names the rule that decides it, with its file. Everything comes from /api/projects
// (cli/projects.py), the stages from playbooks.yml and last week's three numbers from /api/reports-numbers sliced to the
// project; mand admin with no stack says it is not read.
import * as React from "react";
import { Checkbox, Field, NativeSelect } from "@/kit/controls";
import { OutLink } from "@/kit/link";
import { RowItem } from "@/kit/page";
import { AsOf, Badge, Bone, Card, Cut, Hint, IssueRef, Label, Row, RuleRef, RuleRefs, Table, InlineConfirm } from "@/kit/parts";
import { Part, sectionsAt } from "@/kit/section";
import { ChartSkeleton, FactsSkeleton, FeedSkeleton, RowsSkeleton } from "@/kit/shapes";
import { isObj, type Obj } from "@/lib/obj";
import { useRead, useRow } from "@/lib/reads";
import { docOf, useRulesFile } from "@/lib/rules";
import { useSearchParam } from "@/lib/search";
import { useTeam } from "@/lib/session";
import { andList, dayOf, pluralOf, when } from "@/lib/words";
import { stageTitle } from "@/lib/flows";
import type { ScreenProps } from "@/shell/screens";
import { LOCAL, ProjectList, OnBoard } from "./list";
import { BurnupBars } from "./charts";
import { changeTitle, doneSays, EditButton, FLUSH, keys, NO_LIST_YET, pageOf, PLAYBOOKS_DOCS, shapeOf, useProjectChange, WaitingSays, NEXT_PASS,
  type Data, type GraphNode, type GraphRequest, type Matrix, type Milestone, type Project, type ProjectRead } from "./model";
import { ListEditor, Overview } from "./overview";

const PROJECT = "area:projects:";      // a project's own page, `area:projects:<name>` at /projects/<name>

export default function Projects({ view }: ScreenProps) {
  return view.startsWith(PROJECT) ? <ProjectPage name={view.slice(PROJECT.length)} /> : <ProjectList />;
}

// A project's own page, filled from the list's row at once (kit/page.tsx `RowItem`), then from its own read
// (/api/project?name=): a line that says its stage and its outcome items by where they stand, the board as its action,
// then its sections, each an address behind its link (`?tab=`) and its own read (STK-5472): what it is and how it goes
// (Overview, the project's read), how it moves (Progress, /api/project-progress, the grid of each epic), what changed
// (Changes, /api/project-changes), and what you read of it (Settings, the project's read).
const SECTIONS = { overview: "Overview", progress: "Progress", changes: "Changes", settings: "Settings" };

function ProjectPage({ name }: { name: string }) {
  const local = !useTeam();
  const read = useRead<ProjectRead>("/api/project", { name }, !local);
  const row = useRow<Project>("/api/projects", (d: Data) => d.projects.find((x) => x.name === name));
  const [tab, links] = sectionsAt(useSearchParam("tab")[0], name, pageOf(name), SECTIONS, undefined,
    (t) => ({ ahead: t === "progress" || t === "changes" ? [[`/api/project-${t}`, { name }]] : undefined }));
  return (
    <RowItem read={read} row={row} head={(p) => ({ kicker: "Projects", title: name,
      actions: <>{read.data?.as_of ? <AsOf iso={read.data.as_of} /> : null}<OnBoard label="Open on the board" /></>,
      lead: local ? undefined : p?.items ? <About p={p} /> : read.data ? undefined : <Bone w="w-2/3" /> })}>
      {local ? LOCAL : (
        <div className="grid min-w-0 gap-card">
          {links}
          <div className="grid min-w-0" data-panel={tab}>
            {tab === "progress" ? <ProgressPart name={name} />
              : tab === "changes" ? <ChangesPart name={name} />
              : <Part name={tab} read={read} shape={<FactsSkeleton n={6} />}>
                {(p) => <Listed p={p}>{tab === "settings" ? <Zoom p={p} /> : <Overview p={p} />}</Listed>}</Part>}
          </div>
        </div>
      )}
    </RowItem>
  );
}

// A section of a project as its read drew it (`[data-shown-project]`), or with no outcome list yet, how to give it one.
function Listed({ p, children }: { p: Pick<ProjectRead, "listed" | "name" | "missing">; children: React.ReactNode }) {
  return (
    <div className="pj-detail grid min-w-0 gap-card" data-shown-project={p.name}>
      {p.missing ? <Hint small={false} data-project-missing="">{p.missing}</Hint> : p.listed.length ? children : (
        <div className="grid gap-gap" data-no-list="">
          <p className="say m-0">{NO_LIST_YET}</p>
          <OutLink href={PLAYBOOKS_DOCS}>Read how to give a project its outcome list</OutLink>
        </div>
      )}
    </div>
  );
}

// "New development. 4 of 10 outcome items done, 1 waiting on a named event, 5 with no path."
function About({ p }: { p: Project }) {
  const s = shapeOf(p), c = s.counts;
  const parts = [c["in work"] ? `${c["in work"]} in work` : "", c.waiting ? `${c.waiting} waiting on a named event` : "",
    s.nopath ? `${s.nopath} with no path` : "", c["no request"] ? `${c["no request"]} with no request yet` : ""].filter(Boolean);
  return (
    <span data-about="">{p.stage ? stageTitle(p.stage_name) : "No stage"}. {p.listed.length
      ? `${doneSays(s)}${parts.length ? `, ${parts.join(", ")}` : ""}.`
      : "No outcome list yet."}</span>
  );
}

function ChangesPart({ name }: { name: string }) {
  return <Part name="changes" read={useRead<ProjectRead>("/api/project-changes", { name })} shape={<FeedSkeleton n={2} />}>
    {(p) => <Listed p={p}><Changes p={p} /></Listed>}</Part>;
}

// Progress: outcome items over time, its milestones, the checks on its plan, the matrix of each epic as a grid with its
// gaps (the largest part of a project, so a read of its own), and the project graph.
function ProgressPart({ name }: { name: string }) {
  const read = useRead<ProjectRead>("/api/project-progress", { name });
  return (
    <Part name="progress" read={read} shape={<><ChartSkeleton /><Card className={FLUSH}><RowsSkeleton n={4} /></Card></>}>
      {(p) => (
        <Listed p={p}>
          <div className="pj-two grid min-w-0 gap-card roomy:grid-cols-2 roomy:items-start"><Burnup p={p} /><Milestones p={p} /></div>
          <Checks p={p} />
          <Matrices p={p} />
          <Graph p={p} />
        </Listed>
      )}
    </Part>
  );
}

// Outcome items over time: per week, the items done of the list, this week last.
function Burnup({ p }: { p: ProjectRead }) {
  const b = p.burnup;
  if (!b) return null;
  return (
    <Card className="pj-card" data-burnup="" aria-label="Outcome items over time">
      <Label>Outcome items over time</Label>
      <BurnupBars weeks={b.weeks} />
      <Hint>Outcome items done against the list, each week.</Hint>
      <Row><RuleRef rule={b.rule} />{p.as_of ? <AsOf iso={p.as_of} /> : null}</Row>
    </Card>
  );
}

// Milestones (UI25): named checkpoints in the outcome list as its block says them, each with its requests, where each
// stands and when it is done; reached once its requests are closed, one done. A person who holds `release` adds,
// rewords or removes them, as their word, written in the block on the next pass.
function Milestones({ p }: { p: ProjectRead }) {
  const ms = p.milestones || [];
  return (
    <Card className="pj-card" data-milestones="" aria-label="Milestones">
      <Label>Milestones</Label>
      {ms.length ? <ul className="m-0 grid list-none gap-stack p-0">{ms.map((m) => <MilestoneRow key={m.name} m={m} />)}</ul>
        : <Hint data-no-milestone="">No milestone yet. Each names the requests that reach it and when it is done.</Hint>}
      <WaitingSays p={p} what="milestones" />
      <ListEditor p={p} what="milestones" lines={ms.map((m) => `${m.name}${m.requests.length ? `: ${m.requests.map((r) => r.key).join(", ")}` : ""}; done when ${m.done_when}`)}
        more={(p.stages.find((s) => s.name === p.stage)?.milestones || []).map((o) => [`Add ${o.name}`, `${o.name}; done when ${o.done_when}`])} />
      <Row><RuleRef rule={p.rules?.milestone} />{p.as_of ? <AsOf iso={p.as_of} /> : null}</Row>
    </Card>
  );
}

const STANDS: Record<string, string> = { unknown: "not on the ledger", planned: "not filed yet" };

// "Refunds for staff · 2 of 3 requests done · done when support uses it on 10 orders", then each request.
function MilestoneRow({ m }: { m: Milestone }) {
  const n = m.requests.length;
  return (
    <li className="grid min-w-0 gap-inline" data-milestone={m.name} data-reached={m.reached ? "yes" : "no"}>
      <Row>
        <span className="font-semibold">{m.name}</span>
        {m.reached ? <Badge tone="ok">Reached {dayOf(m.reached, { month: "short" })}</Badge> : null}
      </Row>
      <Hint data-milestone-says="">{n ? `${m.done} of ${pluralOf(n, "request", "requests")} done` : "No request yet"} · done when {m.done_when}</Hint>
      <Row>{m.requests.map((r) => <span key={r.key} data-request={r.key} data-state={r.state}><IssueRef issue={r.key} /> {STANDS[r.state] || r.state}</span>)}</Row>
    </li>
  );
}

// The project graph: each request with the outcome item it serves and its plan's items, an item in the column after
// the items it waits on, each with where it stands. Read with the project, as of its time.
function Graph({ p }: { p: ProjectRead }) {
  const g = p.graph || [];
  return (
    <section className="grid min-w-0 gap-gap" data-graph="" aria-label="The project graph">
      <Label>The project graph</Label>
      <Hint>Its requests, the outcome item each serves and the items of each plan, each after what it waits on.</Hint>
      {g.length ? g.map((r) => <Lane key={r.key} r={r} />) : <Hint data-no-graph="">No request of this project is on the ledger yet.</Hint>}
      <Row><RuleRefs rules={[p.rules?.serves, p.rules?.plan, p.rules?.after]} />{p.as_of ? <AsOf iso={p.as_of} /> : null}</Row>
    </section>
  );
}

const Stands = ({ n }: { n: GraphNode }) => <Badge tone={n.state === "done" ? "ok" : n.state === "cancelled" ? "warn" : "neutral"}>{STANDS[n.state] || n.state}</Badge>;

function Lane({ r }: { r: GraphRequest }) {
  const cols: GraphNode[][] = [];
  for (const it of r.items) (cols[it.level || 0] ||= []).push(it);
  return (
    <Card className="pj-lane gap-gap" data-graph-request={r.key} data-state={r.state}>
      <Row><IssueRef issue={r.key} /><Cut className="font-semibold">{r.title}</Cut><Stands n={r} /></Row>
      <Hint data-graph-serves="">{r.outcome ? `Serves outcome item ${r.serves}: ${r.outcome}` : "Serves no item of the outcome list."}</Hint>
      {r.after.length ? <Hint>Waits on {keys(r.after)}.</Hint> : null}
      {cols.length ? (
        <ol className="pj-cols m-0 grid list-none gap-gap p-0 roomy:auto-cols-fr roomy:grid-flow-col" aria-label={`The plan of ${r.key}`}>
          {cols.map((col, i) => (
            <li key={i} className="grid min-w-0 content-start gap-gap" data-graph-col={String(i)}>
              {col.map((it) => (
                <div key={it.key} className="pj-node grid min-w-0 gap-inline rounded-control border border-solid border-border p-gap" data-graph-item={it.key} data-state={it.state}>
                  <Row><IssueRef issue={it.key} /><Stands n={it} /></Row>
                  <Cut className="text-small">{it.title}</Cut>
                  {it.after.length ? <Hint>Waits on {keys(it.after)}.</Hint> : null}
                </div>
              ))}
            </li>
          ))}
        </ol>
      ) : <Hint>No plan yet.</Hint>}
    </Card>
  );
}

const CHECKS: [string, string, string | null][] = [["serves_outcome", "Work that serves no outcome", "none"], ["live_path", "Every outcome item has a path", null],
  ["build_waits_on_building", "Building waits only on building", "yes"]];
function Checks({ p }: { p: ProjectRead }) {
  const n = p.items.length, ok = n - p.flagged;
  return (
    <div className="grid min-w-0 gap-gap" data-checks="">
      <Label>The checks on this plan</Label>
      <div className="pj-checks grid gap-gap">
        {CHECKS.map(([key, label, fine]) => {
          const ks = p.findings[key] || [];
          const said = key === "live_path" ? <>{ok === n ? `all ${n}` : `${ok} of ${n}`}{ks.length ? <>: the watch asked on {keys(ks)}</> : null}</>
            : ks.length ? <>{pluralOf(ks.length, "issue", "issues")}: {keys(ks)}</> : fine;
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
      <RuleRefs rules={CHECKS.map(([key]) => p.rules?.checks?.[key])} />
    </div>
  );
}

// The matrix of each epic as a grid (the 100% rule): rows its inventory lines, columns its definition of done, each cell
// an item's key or n/a with its reason, and what keeps it from being full.
const KEY = /^[A-Z][A-Z0-9]*-[0-9]+$/;
function Matrices({ p }: { p: ProjectRead }) {
  const ms = p.matrices || [];
  return (
    <div className="grid min-w-0 gap-gap" data-matrices="">
      <Label>The matrix of each epic</Label>
      {ms.length ? ms.map((m) => <MatrixGrid key={m.request} m={m} />)
        : <><Hint data-no-matrix="">No epic maps a matrix here: the project's block names no inventory, or no epic of it serves an item.</Hint><RuleRef rule={p.rules?.matrix} /></>}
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
  return (
    <div className="grid min-w-0 gap-gap" data-changes="">
      <Label>Changes to the list · last 90 days</Label>
      {rows.length ? (
        <Card className={FLUSH}>
          {rows.map((c, i) => (
            <div key={i} className="s-row grid min-w-0 gap-gap border-0 border-b border-solid border-border p-card last:border-b-0 roomy:grid-cols-[minmax(0,1fr)_auto]" data-change={c.rule}>
              <div className="s-row-l grid min-w-0 gap-inline">
                <p className="s-row-t m-0 font-semibold">{changeTitle(c)}</p>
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
// A zoom of one class, by its letter.
const oneClass = (z: string[]) => z.length === 1 && /^[A-Z]$/.test(z[0]);

function Zoom({ p }: { p: ProjectRead }) {
  const z = p.zoom;
  const says = !z.length ? "No zoom: you read each item at its own class."
    : `${oneClass(z) ? `Zoom at class ${z[0]}: you read every item as a class ${z[0]} item.`
      : `Zoom on ${andList(z)}: you read every item at ${z.length === 1 ? "that phase" : "those phases"}.`} A zoom never asks and never changes who decides.`;
  return (
    <div className="grid min-w-0 gap-gap" data-zoom={z.join(",")}>
      <Label>Zoom</Label>
      <p className="say m-0">{says}</p>
      <WaitingSays p={p} what="zoom" />
      <ZoomEditor p={p} />
      <RuleRef rule={p.rules?.zoom} />
    </div>
  );
}

const zoomSays = (z: string[]) => (!z.length ? "no zoom" : oneClass(z) ? `class ${z[0]}` : andList(z));

function ZoomEditor({ p }: { p: ProjectRead }) {
  const classes = (docOf(useRulesFile("classes.yml").data)?.classes || {}) as Obj;
  const playbooks = docOf(useRulesFile("playbooks.yml").data) || {};
  const phases = ["plan", "build"];
  for (const pb of Object.values(isObj(playbooks.playbooks) ? playbooks.playbooks as Obj : {}))
    for (const ph of (isObj(pb) && Array.isArray(pb.phases) ? pb.phases : []) as Obj[]) if (ph && ph.name && !phases.includes(String(ph.name))) phases.push(String(ph.name));
  const [e, setE] = React.useState<{ zoom: string[]; mode?: string } | null>(null);
  const change = useProjectChange((at) => [`You set the zoom at ${at}.`, NEXT_PASS], () => setE(null));
  if (!e) return <EditButton what="zoom" label="Set the zoom" d={p} onOpen={() => { change.reset(); setE({ zoom: p.zoom.slice() }); }} />;
  const mode = !e.zoom.length && e.mode !== "phases" ? (e.mode || "none") : oneClass(e.zoom) ? "class" : "phases";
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
