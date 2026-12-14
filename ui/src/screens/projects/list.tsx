// Now > Projects, the list (STK-5188, as Linear groups its projects by status): a line of numbers, then one dense row
// per project in a group per stage, in the order playbooks.yml writes the stages, each group folding (kit `Groups`);
// the projects with no outcome list last, folded. A row is the project's ring, its name (a link to its page), done of
// listed, its health read from its outcome items, its five weeks, its items by state, its open issues, this week's run
// cost and its next named event; its chevron opens its progress drawn large, its week so far and its outcome items, the
// ones with no path first, with the way to its page and to its numbers in Reports. Last week's three numbers per project
// stay on its page and in Reports: read for every project at once they take minutes.
import * as React from "react";
import { Groups, OpenRow, type Group } from "@/kit/groups";
import { AppLink, LinkButton, OutLink } from "@/kit/link";
import { Page, Read } from "@/kit/page";
import { Card, Cut, Hint, Label, NotRead, RuleRef } from "@/kit/parts";
import { RowsSkeleton } from "@/kit/shapes";
import { stageTitle } from "@/lib/flows";
import { useRead } from "@/lib/reads";
import { useSession } from "@/lib/session";
import { cn } from "@/lib/cn";
import { pluralOf } from "@/lib/words";
import { HealthLabel, ItemsBar, Progress, ProgressKey, Ring, Trend, weeksSaid } from "./charts";
import { afterLabel, doneSays, kindOf, money, NOTCH, outcomeItems, pageOf, PLAYBOOKS_DOCS, shapeOf, shownKinds, stateOf, type BurnWeek, type Data,
  type Project, type Shape } from "./model";

const LEAD = "Each project with its outcome list. Every outcome item has a path: done, in work, or waiting on a named event. One with no path is flagged.";
const HEALTH_SAYS = "Health is read from each project's outcome items, never typed: on track while every item has a path; amber while one has none.";
const NO_LIST = "no-list", NO_STAGE = "no-stage";
// The row's columns past its name, as wide on every row and on the line naming them, so they read as columns. Narrower
// than a laptop a row keeps its health and its items (the opened row and its page hold the rest), on a phone under
// its name.
const ROOMY_ONLY = "max-roomy:hidden";
const COL = {
  health: "w-[calc(var(--spacing-section)*6)]", trend: `w-chart ${ROOMY_ONLY}`, bar: "w-[calc(var(--spacing-section)*4)]",
  open: `w-[calc(var(--spacing-section)*1.75)] text-right ${ROOMY_ONLY}`, week: `w-number text-right ${ROOMY_ONLY}`,
  next: `w-[calc(var(--spacing-section)*2)] text-right ${ROOMY_ONLY}`,
};
const HEADS: [keyof typeof COL, string][] = [["health", "Health"], ["trend", "5 weeks"], ["bar", "Items"], ["open", "Open"], ["week", "This week"], ["next", "Next"]];
const reportsOf = (p: Project) => `/reports?by=${encodeURIComponent(`project:${p.name}`)}`;
/** The shapes' items of one kind, added up: done, listed, with no path. */
const sum = (shapes: Shape[], k: "done" | "listed" | "nopath") => shapes.reduce((a, s) => a + s[k], 0);

export function ProjectList() {
  const { session } = useSession();
  const local = session?.mode !== "team";
  const read = useRead<Data>("/api/projects", undefined, !local);
  const d = local ? undefined : read.data;
  return (
    <Page kicker="Projects" title="What we are working towards" lead={d?.projects.length ? <Line d={d} /> : LEAD}
      actions={local ? undefined : <OnBoard label="Open your projects on the board" />}>
      {local ? LOCAL : (
        <Read query={read} isEmpty={() => false} empty="" shape={<Card><RowsSkeleton n={6} /></Card>}>
          {(data) => data.projects.length ? <List d={data} /> : (
            <Card className="empty-state" data-projects-none="">
              <p className="s-row-t m-0 font-semibold">No project yet.</p>
              <Hint>The watch reads each board project on its pass. Give a project an outcome list in its description, and it shows here with where each item stands.</Hint>
              <OutLink href={PLAYBOOKS_DOCS}>Read how to give a project its outcome list</OutLink>
            </Card>
          )}
        </Read>
      )}
    </Page>
  );
}

/** What mand admin with no stack says in place of a project or the list. */
export const LOCAL = <div data-projects-local=""><NotRead /></div>;

// The team's projects on the board, where the stack knows its address.
export function OnBoard({ label }: { label: string }) {
  const { session } = useSession();
  const board = session?.links?.board;
  return board ? <LinkButton tone="quiet" href={`${board.replace(/\/+$/, "")}/${encodeURIComponent(session?.workspace || "")}/projects`}
    data-out="projects">{label}</LinkButton> : null;
}

// The line of numbers: the projects and how many are in work (a list, at a stage before its last), the outcome items
// done of listed and those with no path, and every agent run's cost this week so far.
function Line({ d }: { d: Data }) {
  const shapes = d.projects.map(shapeOf);
  const working = d.projects.filter((p) => p.listed.length && p.stage !== "retire").length;
  const done = sum(shapes, "done"), listed = sum(shapes, "listed"), nopath = sum(shapes, "nopath"), w = d.week;
  return (
    <span data-line="">
      {pluralOf(d.projects.length, "project", "projects")}, <span data-in-work="">{working} in work</span>. {done} of {outcomeItems(listed)} done
      {nopath ? `, ${nopath} with no path` : ""}.
      {w ? (w.runs ? ` Agent runs this week so far: ${money(w.cost, w.currency)} over ${pluralOf(w.runs, "run", "runs")}.` : " No agent run has finished this week so far.") : null}
    </span>
  );
}

function groupsOf(d: Data): { key: string; name: string; rows: Project[] }[] {
  const order = d.stages.map((s) => s.name);
  for (const p of d.projects) if (p.listed.length && p.stage && !order.includes(p.stage)) order.push(p.stage);
  const key = (p: Project) => (!p.listed.length ? NO_LIST : p.stage || NO_STAGE);
  const out = [...order, NO_STAGE, NO_LIST].map((k) => ({ key: k, rows: d.projects.filter((p) => key(p) === k),
    name: k === NO_LIST ? "No outcome list" : k === NO_STAGE ? "No stage" : stageTitle(d.projects.find((p) => p.stage === k)?.stage_name || k) }));
  return out.filter((g) => g.rows.length);
}

function List({ d }: { d: Data }) {
  const groups: Group[] = groupsOf(d).map((g) => {
    const shapes = g.rows.map(shapeOf);
    const listed = sum(shapes, "listed");
    return { key: g.key, name: g.name, count: g.rows.length, folded: g.key === NO_LIST, says: listed ? `${sum(shapes, "done")} of ${pluralOf(listed, "item", "items")} done` : undefined,
      hooks: { "data-stage": g.key }, children: g.rows.map((p, i) => <ProjectRow key={p.name} p={p} s={shapes[i]} d={d} />) };
  });
  return (
    <div className="pj-list grid min-w-0 gap-stack">
      <Groups scope="projects" groups={groups} label="Projects by stage" head={<Columns />} />
      <p className="m-0 text-small text-muted" data-health-says="">{HEALTH_SAYS} <RuleRef rule={d.rules?.item} /></p>
    </div>
  );
}

// The row's columns named over the groups, on a wide screen (on a phone the row says what it is): "Project" over the
// name, past the chevron and the ring, and each column as wide as the row's own part under it.
function Columns() {
  return (
    <>
      <span className="min-w-0 grow basis-0 pl-[calc(var(--spacing-control)*2+var(--spacing-gap)*2-var(--spacing-inline))]">Project</span>
      <span className="pj-cols flex shrink-0 items-center gap-x-card">
        {HEADS.map(([k, head]) => <span key={k} className={COL[k]}>{head}</span>)}
      </span>
    </>
  );
}

function ProjectRow({ p, s, d }: { p: Project; s: Shape; d: Data }) {
  const weeks = p.burnup?.weeks || [];
  const w = p.week, cur = d.week?.currency || "";
  const sub = p.listed.length ? `${doneSays(s)}${s.dropped ? `, ${s.dropped} dropped` : ""}` : "No outcome list yet";
  return (
    <OpenRow id={p.name} label={`${p.name}'s numbers`} data-project={p.name} className="pj-row"
      lead={<>
        <Ring done={s.done} of={s.listed} />
        <span className="grid min-w-0">
          <AppLink to={pageOf(p.name)} ahead={[["/api/project", { name: p.name }]]} data-go-project={p.name} className="pj-n min-w-0 font-semibold text-text no-underline hovered:text-text hovered:underline"><Cut className="block">{p.name}</Cut></AppLink>
          <span className="pj-sub text-small text-muted" data-sub="">{sub}</span>
        </span>
      </>}
      meta={<span className="pj-strip flex min-w-0 flex-wrap items-center gap-x-card gap-y-gap max-wide:pl-[calc(var(--spacing-control)+var(--spacing-gap))] wide:flex-nowrap">
        <span className={cn("flex min-w-0", COL.health, "max-wide:w-auto")}><HealthLabel h={s.health} /></span>
        <Trend weeks={weeks} className={ROOMY_ONLY} />
        <ItemsBar s={s} className={cn(COL.bar, "max-wide:w-[calc(var(--spacing-section)*3)]")} />
        <span className={cn(COL.open, "text-body tabular-nums text-text")} data-open="" title={pluralOf(p.open, "open issue", "open issues")}>{p.open}</span>
        <span className={cn(COL.week, "text-body tabular-nums", w?.runs ? "text-text" : "text-muted")} data-week="">
          {w?.runs ? money(w.cost, cur) : w?.unpriced ? "No price" : "No runs"}</span>
        <span className={COL.next} data-next="" title={s.next ? `${s.next.item}: ${s.next.wait}` : "No named event ahead"}>{s.next?.day || "None"}</span>
      </span>}>
      <Opened p={p} s={s} cur={cur} weeks={weeks} />
    </OpenRow>
  );
}

const ORDER = ["no path", "waiting", "in work", "no request", "true"];
const SHOWN = 8;

// What a row opens in place: its progress drawn large, its week so far, its outcome items with no path first, and the
// ways to its page and to its numbers in Reports.
function Opened({ p, s, cur, weeks }: { p: Project; s: Shape; cur: string; weeks: BurnWeek[] }) {
  const w = p.week;
  const items = p.items.filter((it) => it.state !== "dropped").sort((a, b) => ORDER.indexOf(stateOf(a)) - ORDER.indexOf(stateOf(b)));
  const share = w?.cost ? Math.round((w.outcome / w.cost) * 100) : null;
  const stats = [
    ["Agent runs", w?.runs ? `${money(w.cost, cur)}, ${pluralOf(w.runs, "run", "runs")}` : "None"],
    ["On its outcome items", share === null ? "No runs" : `${share}% of run cost`],
    ["Open issues", String(p.open)],
    ["Asks", w ? afterLabel(w.asks, /^Asks[.:]\s*/) : "Not read"],
    ["Rework", w ? afterLabel(w.rework, /^Rework by playbook:\s*/) : "Not read"],
  ];
  return (
    <div className="pj-open grid min-w-0 gap-card-wide" data-opened={p.name}>
      <div className="flex min-w-0 flex-wrap items-start gap-x-section gap-y-card-wide">
        {weeks.length ? (
          <section aria-label="Outcome items over five weeks" className="grid min-w-0 grow-[3] basis-[calc(var(--spacing-section)*14)] gap-gap">
            <Label>Outcome items, {weeksSaid(weeks)}</Label>
            <ProgressKey />
            <Progress weeks={weeks} />
            <Hint>The solid line is the items done, the dashed line the items on the list, each Monday. From the ledger's outcome items, as the project page counts them.</Hint>
          </section>
        ) : null}
        <section aria-label="This week so far" className="grid min-w-0 grow-[2] basis-[calc(var(--spacing-section)*9)] content-start gap-stack">
          <Label>This week so far</Label>
          <dl className="m-0 grid grid-cols-[max-content_minmax(0,1fr)] gap-x-card-wide gap-y-gap text-small" data-week-stats="">
            {stats.map(([k, v]) => <React.Fragment key={k}><dt className="text-muted">{k}</dt><dd className="m-0 text-right font-medium tabular-nums" data-stat={k}>{v}</dd></React.Fragment>)}
          </dl>
          {s.next?.day ? (
            <div className="grid gap-inline border-0 border-t border-solid border-border pt-stack">
              <Label>Next named event</Label>
              <p className="m-0 text-small" data-next-event="">{s.next.day}: {s.next.item}</p>
            </div>
          ) : null}
        </section>
      </div>
      {items.length ? (
        <section aria-label="Its outcome items" className="grid min-w-0 gap-stack">
          <div className="flex flex-wrap items-center gap-x-card-wide gap-y-gap">
            <Label>Its outcome items</Label>
            {shownKinds(s).map((k) => (
              <span key={k.key} className="inline-flex items-center gap-inline text-small">
                <span aria-hidden="true" className={cn("box-border inline-block size-stack", NOTCH, k.bar)} />{s.counts[k.key]} {k.words.toLowerCase()}
              </span>
            ))}
          </div>
          <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(min(calc(var(--spacing-section)*10),100%),1fr))] gap-x-card-wide gap-y-gap p-0">
            {items.slice(0, SHOWN).map((it, i) => {
              const k = kindOf(stateOf(it));
              return (
                <li key={i} className="flex items-baseline gap-stack text-small" data-opened-item={k.key}>
                  <span className={cn("w-[calc(var(--spacing-section)*2)] shrink-0 font-semibold", k.ink)}>{k.words}</span>
                  <span className="min-w-0">{it.text}</span>
                </li>
              );
            })}
          </ul>
        </section>
      ) : <Hint>No outcome list yet. Write one in its description on your board, and the watch reads it on its next pass.</Hint>}
      <div className="flex flex-wrap items-center gap-stack">
        <LinkButton to={pageOf(p.name)} ahead={[["/api/project", { name: p.name }]]} tone="primary" data-open-project={p.name}>Open {p.name}</LinkButton>
        <AppLink to={reportsOf(p)} data-reports-of={p.name} className="text-small">Its three numbers in Reports</AppLink>
        {items.length > SHOWN ? <Hint as="span">and {items.length - SHOWN} more on its page</Hint> : null}
      </div>
    </div>
  );
}
