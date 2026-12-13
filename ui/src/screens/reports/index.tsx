// Reports > Reports (STK-3730; UI26, the canvas's AppReports), on the kit: one week beside the week before it and your
// baseline, every line `mand report` and `mand headline` print (STK-4497): the baseline with when it was measured and over
// what window, and Measure again, a Run now on the schedule's baseline job that replaces it (STK-4550); Flow beside last week and the baseline; where your team and the rules
// differed; what lies behind Delivery; each training record; the outcome layer's lines on By outcome; and the stack's
// six Grafana pages, each beside the part of the app that draws the same numbers. The week picker reads another week and the five filters (project, kind, class, playbook, agent) one slice
// of the work, both in the address (`?week=&by=`), so Back, a reload and a link keep them; each filter offers the values
// the week holds (core.metrics `sliced`), All and None, one slice at a time. With one on, every number counts the slice
// only, and what core.metrics does not slice (the baseline, the report sections) says "whole team, not sliced". Then the
// three numbers, merged changes per week beside the baseline's, time in each state, what the rules said, delivery,
// every number core.metrics counts (`data-measure`) and each report section (`data-report`), each with its Grafana
// dashboard; every number names its definition as its rule, and oversight hours their caps' source, Mandately's own
// default core/metrics.py OVERSIGHT_CAPS, with the caps in words (`data-own-default`, read-only). The head comes from
// /api/reports (cli/reports.py), and each card or table from its own read (STK-5473: /api/reports-<part>, `PARTS`),
// so the head draws at once and each part fills in its place with its shaped skeleton; the numbers and the outcome
// lines are built behind the page. Each tab is an address (`?tab=`) that keeps the week and the slice; mand admin with
// no stack says it is not read.
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ValueFrom, type From } from "@/kit/advanced";
import { Button, NativeSelect } from "@/kit/controls";
import { BarList, Metric, Metrics, WeekBars } from "@/kit/figures";
import { ReadScreen, type Kept } from "@/kit/page";
import { AppLink, OutLink } from "@/kit/link";
import { Badge, Banner, Card, Hint, Label, NotBuiltSays, Row, RuleRef, Said, Table, TitledCard, type Rule } from "@/kit/parts";
import { Part, sectionsAt } from "@/kit/section";
import { ChartSkeleton, FeedSkeleton, RowsSkeleton, TilesSkeleton } from "@/kit/shapes";
import { Word } from "@/kit/word";
import { api } from "@/lib/api";
import { useRead } from "@/lib/reads";
import { minutes } from "@/lib/findings";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { clockOf, clockOrDay, pluralOf } from "@/lib/words";
import { VIEWS, type ScreenProps } from "@/shell/screens";

// a section's head: its title, and what it is beside it
const HEAD_ROW = "flex flex-wrap items-center justify-between gap-gap";

type Measure = { key: string; label: string; value: number | null; text: string; sub: string | null; why: string | null;
  last: string | null; baseline: string | null; headline: boolean; definition: string; rule: Rule;
  own_default: { from: From; caps: Record<string, number>; says: string } | null };
type Row = { key: string; label: string; text: string | null; last: string | null; baseline: string | null; who?: string[] };
type NotSliced = { says: string; rule: Rule } | null;
type Section = { name: string; title: string; rule: Rule; not_sliced: NotSliced; rows: Row[]; notes: string[];
  records?: { who: string; topic: string; state: string }[] };
type OutcomeLine = { key: string; label: string; said: string; measured: boolean; behind: { text: string; deep: boolean }[];
  window: string; rule: Rule };
type Scope = { name: string; project: string | null; outcome_list: boolean; lines: OutcomeLine[] };
type Dashboard = { name: string; uid: string; title: string; screen: string; tab: string | null; part: string };
type Option = { value: string; key: string; label: string };
type Fact = { fact: string; label: string; options: Option[]; none: string };
type Grafana = { uid: string; title: string };
// Measure again: the schedule's baseline job (null: the schedule has none), the right and rule its Run now needs, and
// from marks the Run now that waits, the run going and the last run a Run now made
type Again = { key: string; job: string | null; right: string; rule: Rule; run_now: Rule;
  asked: { name: string; at: string } | null; running: string | null;
  last: { name: string; at: string; state: string; said: string } | null };
type IdleDay = { day: string; agents: { agent: string; role: string; idle: number; held: { reason: string; says: string; min: number }[] }[] };
// the head (/api/reports), then each part's read, `/api/reports-<part>` (cli/reports.py `PARTS`)
type Data = Kept & {
  week: { iso: string; label: string; so_far: boolean; recorded: boolean; last_recorded: boolean };
  weeks: { iso: string; label: string }[];
  baseline: { recorded: boolean; says: string | null; rule: Rule; again: Again };
  dashboards: { rows: Dashboard[]; rule: Rule };
  watch: { decisions: number; asks: number; agreed: number; rule: Rule; watch_rule: Rule } | null;
  grafana: Record<string, Grafana>;
  slicing: { facts: Fact[]; by: { fact: string; key: string; label: string; says: string } | null; rule: Rule;
    baseline: { says: string; rule: Rule } | null };
  issue_age: { key: string };
  rules: { baseline: Rule; recorded: Rule };
};
type Parts = {
  numbers: { measures: Measure[]; idle?: { days: IdleDay[]; rule: Rule };
    seen?: { rows: { view: string; opens: number; within: number; p95: number | null }[]; within_ms: number; rule: Rule } };
  merged: { merged: { weeks: { week: string; label: string; n: number | null }[]; baseline: number | null; rule: Rule } };
  flow: { flow: { states: { state: string; median_h: number | null; n: number }[]; wip: number; rows: Row[]; rule: Rule; states_rule: Rule } };
  verdicts: { verdicts: { rows: { verdict: string; label: string; n: number }[]; asks: number; agreed: number; rule: Rule;
    differed: { rule: string; times: string; units: string[]; more: boolean }[] } };
  delivery: { delivery: { rows: Row[]; notes: string[] } | null };
  sections: { sections: Section[] };
  outcomes: { outcomes: { title: string; scopes: Scope[]; rule: Rule; not_sliced: NotSliced } };
};
type Q = Record<string, string>;
/** A part of Reports with its own read over the week and slice shown, each keeping its last data under "Updating" while
 *  another week or slice is read. */
function Of<P extends keyof Parts>({ part, q, n = 6, shape = <Card><RowsSkeleton n={n} /></Card>, children }: {
  part: P; q: Q; n?: number; shape?: React.ReactNode; children: (p: Parts[P] & Kept) => React.ReactNode;
}) {
  return <Part name={part} read={useRead<Parts[P] & Kept>(`/api/reports-${part}`, q, true, true)} shape={shape}>{children}</Part>;
}

const LEAD = "The week beside last week and your baseline. Every number is read from the ledger with one definition; nothing is typed by hand.";

// The page in four sections under the week, the slice and what is said about them (the sweep's Reports row), each an
// address: the week's three numbers and four cards (the plain address), every number with Flow, the report sections with
// where your team and the rules differed and the Grafana pages, and the outcome layer's lines.
const TABS = { week: "The week", numbers: "Every number", reports: "More reports", outcomes: "By outcome" };

export default function Reports(_: ScreenProps) {
  const { session } = useSession();
  const [week, setWeek] = useSearchParam("week");
  const [by, setBy] = useSearchParam("by");
  const [at] = useSearchParam("tab");
  const q: Q = { ...(week ? { week } : {}), ...(by ? { by } : {}) }, g = session?.links?.grafana;
  const [tab, links] = sectionsAt<keyof typeof TABS>(at, "Reports", `/reports${week || by ? `?${new URLSearchParams(q)}` : ""}`, TABS);
  return (
    <ReadScreen<Data> route="/api/reports" query={q} keep kicker="Reports" title="Reports"
      lead={LEAD} localLead="The week beside last week and your baseline." again="reports-read" shape={<TilesSkeleton n={4} />}>
      {(d) => (
        <div className="reports grid min-w-0 gap-card" data-reports="">
          <Filters d={d} grafana={session?.links?.grafana}
            onWeek={(w) => setWeek(w === d.weeks[0]?.iso ? null : w)} onSlice={setBy} />
          {d.slicing.by ? <Sliced d={d} onOff={() => setBy(null)} /> : null}
          {d.baseline.recorded ? <Baseline d={d} /> : (
            <Card data-baseline="none">
              <p className="m-0" data-baseline-said=""><Said text="No baseline yet: the schedule measures your history on its next run, or run `mand baseline` now." /></p>
              <Hint>Every number shows this week and last week until then.</Hint>
              <RuleRef rule={d.rules.baseline} />
            </Card>
          )}
          {d.watch ? <Watching w={d.watch} /> : null}
          {d.week.recorded ? null : (
            <Banner quiet title={`Nothing is on the ledger for ${d.week.label.replace(/ \(so far\)$/, "")}.`} data-empty="">
              <Hint small={false}>The ledger cannot tell a quiet week from one nobody watched, so this week is not measured. Choose another week.</Hint>
              <RuleRef rule={d.rules.recorded} />
            </Banner>
          )}
          {links}
          {/* a section's parts each its own: another section's last data is never drawn in a part's place */}
          <div key={tab} className="grid min-w-0 gap-card" data-panel={tab}>
            {tab === "numbers" ? (
              <>
                <Of part="numbers" q={q} n={8}>{(n) => (
                  <>
                    <Measures d={d} n={n} grafana={g} />
                    {n.idle ? <IdleMinutes idle={n.idle} /> : null}
                    {n.seen ? <TimeToContent seen={n.seen} /> : null}
                  </>
                )}</Of>
                <Of part="flow" q={q}>{(f) => <FlowNumbers d={d} f={f.flow} grafana={g} />}</Of>
              </>
            ) : tab === "outcomes" ? <Of part="outcomes" q={q} shape={<FeedSkeleton n={2} />}>{(o) => <Outcomes o={o.outcomes} />}</Of>
            : tab === "reports" ? (
              <>
                <Of part="sections" q={q}>{(r) => r.sections.map((s) => <ReportSection key={s.name} s={s} d={d} grafana={g} />)}</Of>
                <Of part="verdicts" q={q} n={3}>{(v) => <Differed d={d} v={v.verdicts} grafana={g} />}</Of>
                <Dashboards d={d} grafana={g} />
                <Card data-issue-age="">
                  <h2 className="m-0 text-subheading">Issue age and burn-up</h2>
                  <Hint>How long open work has waited, and a project's outcome items over time.</Hint>
                  <NotBuiltSays className="justify-self-start" {...session?.not_built?.[d.issue_age.key]} />
                </Card>
              </>
            ) : (
              <>
                <Of part="numbers" q={q} shape={<TilesSkeleton />}>{(n) => <Headline d={d} n={n} />}</Of>
                <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,var(--container-dialog)),1fr))] items-start gap-stack">
                  <TitledCard data-part="merged" title="Merged changes per week">
                    <Of part="merged" q={q} shape={<ChartSkeleton />}>{(m) => <Merged d={d} m={m.merged} />}</Of>
                  </TitledCard>
                  <TitledCard data-part="flow" title="Time in each state · median hours" label="Time in each state">
                    <Of part="flow" q={q} shape={<RowsSkeleton n={5} />}>{(f) => <Flow d={d} f={f.flow} grafana={g} />}</Of>
                  </TitledCard>
                  <TitledCard data-part="verdicts" title="What the rules said">
                    <Of part="verdicts" q={q} shape={<RowsSkeleton n={4} />}>{(v) => <Verdicts d={d} v={v.verdicts} grafana={g} />}</Of>
                  </TitledCard>
                  <TitledCard data-part="delivery" title="Delivery">
                    <Of part="delivery" q={q} shape={<RowsSkeleton n={5} />}>{(x) => <Delivery d={d} x={x.delivery} grafana={g} />}</Of>
                  </TitledCard>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </ReadScreen>
  );
}

// Grafana's dashboard for a part, where the stack knows Grafana's address (GRAFANA_URL).
function GrafanaLink({ base, g, label = "Open in Grafana" }: { base?: string; g?: Grafana; label?: string }) {
  if (!base || !g) return null;
  return (
    <OutLink className="text-small text-accent underline underline-offset-2 hovered:text-accent-hover" href={`${base.replace(/\/$/, "")}/d/${g.uid}`}
      data-grafana={g.uid} title={g.title}>{label}</OutLink>
  );
}

// The week picker, then the five filters: each All (the whole team), the values the week holds, and None (the work with
// no value for it). One slice at a time, so choosing one sets the others back to All.
function Filters({ d, grafana, onWeek, onSlice }: { d: Data; grafana?: string; onWeek: (w: string) => void;
  onSlice: (by: string | null) => void }) {
  const on = d.slicing.by;
  return (
    <section className="rp-filters flex min-w-0 flex-wrap items-end gap-x-card gap-y-gap" aria-label="Which week, and which slice">
      <label className="rp-f grid gap-inline">
        <Label as="span">Week</Label>
        <NativeSelect aria-label="Week" data-week-pick="" value={d.week.iso} onChange={(e) => onWeek(e.target.value)}
          options={d.weeks.map((w) => [w.iso, w.label] as const)} />
      </label>
      <div className="rp-slices flex min-w-0 flex-wrap items-end gap-gap" data-slicing="">
        {d.slicing.facts.map((f) => {
          const mine = on && on.fact === f.fact ? on : null;
          const options: [string, string][] = [["", "All"], ...f.options.map((o) => [o.key, o.label] as [string, string]), [f.none, "None"]];
          if (mine && !options.some(([k]) => k === mine.key)) options.push([mine.key, mine.says]);   // a value the week no longer holds
          return (
            <label key={f.fact} className="rp-f grid gap-inline">
              <Label as="span">{f.label}</Label>
              <NativeSelect aria-label={f.label} data-slice={f.fact} data-rule={`${d.slicing.rule.file} ${d.slicing.rule.key}`}
                value={mine ? mine.key : ""} options={options} onChange={(e) => onSlice(e.target.value || null)} />
            </label>
          );
        })}
        <RuleRef rule={d.slicing.rule} className="self-center" />
      </div>
      <div className="rp-week flex flex-wrap items-center gap-gap wide:ml-auto">
        <Hint as="span" data-week-label="">{d.week.label}</Hint>
        <GrafanaLink base={grafana} g={d.grafana.headline} />
      </div>
    </section>
  );
}

// A slice is on: what every number counts, what it does not cover, and the way back to the whole team.
function Sliced({ d, onOff }: { d: Data; onOff: () => void }) {
  const s = d.slicing, by = s.by!;
  return (
    <Banner quiet className="rp-sliced" data-sliced={by.key} title={`${by.label}: ${by.says}. Each number below counts this slice only.`}>
      <Hint small={false}>The baseline and the report sections count the whole team, not sliced.</Hint>
      <Row>
        <Button tone="ghost" data-slice-off="" onClick={onOff}>Show the whole team</Button>
        <RuleRef rule={s.rule} /><RuleRef rule={s.baseline?.rule} />
      </Row>
    </Banner>
  );
}

// The watch week: what the rules would have said beside what the team did, since `watch` was said. With no ask there is
// nothing to agree with, so the line says so, as What the rules said does.
function Watching({ w }: { w: NonNullable<Data["watch"]> }) {
  const decisions = pluralOf(w.decisions, "decision", "decisions");
  return (
    <Card data-watch="">
      <Label>Watch week</Label>
      <p className="m-0">The week shows what the rules would have said beside what your team did: {w.asks
        ? `${decisions}, ${w.asks} would have asked, ${w.agreed} agreed.` : `${decisions} and no ask, so there is nothing to compare.`}</p>
      <Row><RuleRef rule={w.rule} /><RuleRef rule={w.watch_rule} /></Row>
    </Card>
  );
}

// The three numbers (core.metrics HEADLINE), each with its count, last week, the baseline and its definition.
function Headline({ d, n }: { d: Data; n: Parts["numbers"] }) {
  return (
    <section className="grid gap-stack" aria-label="The three numbers">
      <Metrics>
        {n.measures.filter((m) => m.headline).map((m) => (
          <Metric key={m.key} data-headline={m.key} label={m.label.replace(", median hours", "")}
            value={m.value === null ? "Not measured" : m.text} none={m.value === null}
            sub={[m.value === null ? m.why : m.sub, m.last !== null ? `last week ${m.last}` : null,
              m.baseline !== null ? `baseline ${m.baseline}` : d.slicing.baseline ? `baseline: ${d.slicing.baseline.says}` : null]
              .filter(Boolean).join(" · ")}>
            <RuleRef rule={m.rule} said={m.definition} />
            <OwnDefault o={m.own_default} />
          </Metric>
        ))}
      </Metrics>
    </section>
  );
}

// Merged changes per week, the last four up to the one shown, beside the baseline's line.
function Merged({ d, m }: { d: Data; m: Parts["merged"]["merged"] }) {
  const ws = m.weeks, base = m.baseline;
  const top = Math.max(1, base || 0, ...ws.map((w) => w.n || 0));
  return (
    <>
      <WeekBars label="Merged changes per week"
        baseline={base !== null ? { share: base / top, label: `baseline ${base}`, hooks: { "data-baseline-line": "" } } : null}
        bars={ws.map((w) => ({ key: w.week, label: w.label, value: w.n === null ? "-" : String(w.n), share: (w.n || 0) / top,
          aria: `${w.label}: ${w.n === null ? "not measured" : w.n}`, hooks: { "data-week": w.week } }))} />
      {d.slicing.baseline ? <Hint data-not-sliced="baseline">Baseline: {d.slicing.baseline.says}.</Hint> : null}
      <Row><RuleRef rule={m.rule} said="merged change" /><RuleRef rule={d.slicing.baseline?.rule} /></Row>
    </>
  );
}

// Time in each state: the median hours of the spells that ended this week, in lifecycle.yml's order.
function Flow({ d, f, grafana }: { d: Data; f: Parts["flow"]["flow"]; grafana?: string }) {
  const top = Math.max(0, ...f.states.map((s) => s.median_h || 0));
  return (
    <>
      {f.states.length ? (
        <BarList label="Median hours in each state" bars={f.states.map((s) => ({ key: s.state, label: s.state.replace(/_/g, " "),
          value: `${s.median_h} h`, share: top ? (s.median_h || 0) / top : 0, title: pluralOf(s.n, "spell", "spells"),
          hooks: { "data-state": s.state } }))} />
      ) : <Hint>No spell in a state ended this week.</Hint>}
      <Hint data-wip="">Work in progress at the end of the week: {f.wip}.</Hint>
      <Row><RuleRef rule={f.rule} /><RuleRef rule={f.states_rule} /><GrafanaLink base={grafana} g={d.grafana.flow} /></Row>
    </>
  );
}

// What the rules said: each verdict's count, and how many asks agreed with what happened.
function Verdicts({ d, v, grafana }: { d: Data; v: Parts["verdicts"]["verdicts"]; grafana?: string }) {
  const top = Math.max(0, ...v.rows.map((r) => r.n));
  return (
    <>
      <BarList label="Each verdict's count" bars={v.rows.map((r) => ({ key: r.verdict, label: r.label, value: r.n.toLocaleString("en-GB"),
        share: top ? r.n / top : 0, hooks: { "data-verdict": r.verdict } }))} />
      <Hint data-agreed="">{v.asks ? `${v.agreed} of the ${pluralOf(v.asks, "ask", "asks")} agreed with what happened.`
        : "No ask this week, so there is nothing to compare."}</Hint>
      <Row><RuleRef rule={v.rule} /><GrafanaLink base={grafana} g={d.grafana.verdicts} /></Row>
    </>
  );
}

// Delivery: DORA's keys this week beside last week and the baseline, once the ledger holds a deploy.
function Delivery({ d, x, grafana }: { d: Data; x: Parts["delivery"]["delivery"]; grafana?: string }) {
  return (
    <>
      {x ? <Numbers rows={x.rows} d={d} attr="data-dora" />
        : <Hint data-no-deploy="">Delivery is measured once your ledger holds a deploy. Work &gt; Ships says how your team ships.</Hint>}
      {x?.notes.length ? <Notes notes={x.notes} hook="data-delivery-notes" /> : null}
      <Row><RuleRef rule={{ file: "core/metrics.py", key: "dora" }} /><GrafanaLink base={grafana} g={d.grafana.delivery} /></Row>
    </>
  );
}

// A table of numbers: each row's label, this week, last week and the baseline; `attr` marks each row with its key. While
// a slice is on, a number's baseline cell says the baseline is the whole team's (a section's rows have none).
type Numbered = Row & { rule?: Rule; definition?: string; own_default?: Measure["own_default"] };
function Numbers({ rows, d, attr, rule }: { rows: Numbered[]; d: Data; attr: string; rule?: (r: Numbered) => React.ReactNode }) {
  const last = d.week.last_recorded, base = d.baseline.recorded, whole = d.slicing.baseline;
  const cell = "border-0 border-t border-solid border-border px-0 py-gap pr-stack align-baseline";
  return (
    <div className="rp-table min-w-0">
      <table className="w-full border-collapse text-small">
        <thead>
          <tr>
            <td className="pb-gap wide:w-1/2" />
            {[d.week.so_far ? "This week" : "The week", "Last week", "Baseline"].map((h) => (
              <th key={h} scope="col" className="pb-gap pr-stack text-left text-label font-semibold uppercase text-muted">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} {...{ [attr]: r.key }}>
              <th scope="row" className={`rp-l ${cell} text-left font-normal [overflow-wrap:anywhere]`}>
                <span className="grid gap-px">
                  <span>{r.label}</span>
                  {r.who?.length ? <Hint as="span" small={false}>{r.who.join(", ")}</Hint> : null}
                  {rule ? rule(r) : null}
                </span>
              </th>
              <td className={`${cell} font-semibold break-words`} data-this="">{r.text ?? "not measured"}</td>
              <td className={`${cell} break-words`} aria-label={`last week: ${r.last ?? "not measured"}`}>{r.last ?? (last ? "" : "not measured")}</td>
              {whole && attr !== "data-key"
                ? <td className={`${cell} text-muted break-words`} data-not-sliced="baseline">{whole.says}</td>
                : <td className={`${cell} break-words`} aria-label={`baseline: ${r.baseline ?? "no baseline"}`}>{r.baseline ?? (base ? "" : "no baseline")}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Every number core.metrics counts (MEASURES), each with its definition as its rule.
function Measures({ d, n, grafana }: { d: Data; n: Parts["numbers"]; grafana?: string }) {
  return (
    <Card data-part="measures" aria-label="Every number">
      <div className={HEAD_ROW}>
        <h2 className="m-0 text-subheading">Every number</h2><GrafanaLink base={grafana} g={d.grafana.headline} />
      </div>
      <Numbers d={d} attr="data-measure" rows={n.measures.map((m) => ({ ...m, text: m.value === null ? "not measured" : m.text }))}
        rule={(m) => <><RuleRef rule={m.rule} said={m.definition} /><OwnDefault o={m.own_default} /></>} />
    </Card>
  );
}

// The constant a number's count is bounded by, where no rules key sets it (oversight hours: core.metrics OVERSIGHT_CAPS):
// Mandately's own default, read-only, as a setting's layer line names it, and the caps in words as cli/reports.py says them.
function OwnDefault({ o }: { o?: Measure["own_default"] }) {
  if (!o) return null;
  return (
    <span className="grid gap-px" data-own-default={o.from.key}>
      <ValueFrom as="span" from={o.from} />
      <Hint as="span" data-caps="">{o.says}</Hint>
    </span>
  );
}

// A report section (cli/dashboards REPORTS, then the training records): its numbers, what lies behind them, its rule.
function ReportSection({ s, d, grafana }: { s: Section; d: Data; grafana?: string }) {
  return (
    <Card data-report={s.name} aria-label={s.title}>
      <div className={HEAD_ROW}>
        <h2 className="m-0 text-subheading">{s.title}</h2>
        {s.not_sliced ? <Badge data-not-sliced={s.name}>{s.not_sliced.says}</Badge> : null}
        <GrafanaLink base={grafana} g={d.grafana[s.name]} />
      </div>
      <Numbers rows={s.rows} d={d} attr="data-key" />
      {s.records?.length ? (
        <ul className="m-0 grid gap-px pl-card" data-records="">
          {s.records.map((r, i) => <li key={i} className="text-small">{r.who} · {r.topic} · {r.state}</li>)}
        </ul>
      ) : null}
      {s.notes.length ? <Notes notes={s.notes} /> : null}
      <Row><RuleRef rule={s.rule} />{s.not_sliced ? <RuleRef rule={{ file: "cli/dashboards.py", key: "reports_data" }} /> : null}</Row>
    </Card>
  );
}

// The lines behind a part, as `mand report` prints them under it.
function Notes({ notes, hook }: { notes: string[]; hook?: string }) {
  return (
    <ul className="m-0 grid gap-px pl-card" {...(hook ? { [hook]: "" } : {})}>
      {notes.map((n, i) => <li key={i} className="hint text-small text-muted"><Said text={n} /></li>)}
    </ul>
  );
}

// The baseline once recorded: when it was measured and over what window (baseline.json, `mand baseline`), and Measure
// again (STK-4550): the person's Run now on the schedule's baseline job (POST /api/jobs/<name>/run, core.queue `ask`),
// whose scheduler measures again on its next beat and replaces this baseline, as `mand baseline --replace` does; the
// job's timed runs still measure only while none is recorded. A Run now that waits and a run going are said, so nobody
// asks twice, and the last one says who asked and how it ended (a new one draws the button anew); the card then reads
// the new time and window. A person without `release` sees it off, naming who may; the stack refuses in words what no
// scheduler can take.
function Baseline({ d }: { d: Data }) {
  const client = useQueryClient();
  const team = useRights().team;
  const b = d.baseline;
  const g = b.again;
  const last = g.last;
  return (
    <Card data-baseline="recorded">
      <p className="m-0" data-baseline-said="">{b.says}</p>
      <div className="grid min-w-0 gap-inline" data-measure-again={g.job || ""}>
        {g.job ? (
          <Word key={last ? last.at : ""} word="measure again" label="Measure again" target="your baseline" right={g.right}
            said={g.asked ? g.asked.at : g.running} keep="reports measure-again"
            does="Its scheduler measures your history again on its next beat, and that baseline replaces this one."
            after="Its scheduler measures on its next beat. This card then says when and over what window."
            say={team ? () => api(`/api/jobs/${encodeURIComponent(g.job!)}/run`, {}) : undefined}
            onSaid={() => void client.invalidateQueries({ queryKey: ["/api/reports"] })} />
        ) : null}
        {!g.job ? <Hint data-no-baseline-job="">Your schedule.yml has no baseline job, so nothing measures it again here. <code>mand baseline --replace</code> measures it again in a terminal.</Hint>
          : g.running ? <Hint data-measuring="">{`Measuring again since ${clockOf(g.running)}. This card shows the new baseline once it ends.`}</Hint>
          : g.asked ? <Hint data-run-asked="">{`${g.asked.name} asked to measure again at ${clockOf(g.asked.at)}. Its scheduler measures on its next beat.`}</Hint>
          : <Hint>Measure again measures your history once, now, and replaces this baseline. The job&apos;s own runs stay as they are.</Hint>}
        {last ? <Hint data-measured-again={last.state}>{last.state === "done"
          ? `Measured again at ${clockOrDay(last.at)}, as ${last.name} asked.`
          : `${last.name}'s Measure again at ${clockOrDay(last.at)} failed${last.said ? `: ${last.said}` : ". Flows > Loops shows its run."}`}</Hint> : null}
      </div>
      <Row><RuleRef rule={b.rule} /><RuleRef rule={g.run_now} /><RuleRef rule={g.rule} /></Row>
    </Card>
  );
}

// Flow, as `mand report` prints it: the work in progress and each state's median hours with the times measured, this
// week beside last week and the baseline.
function FlowNumbers({ d, f, grafana }: { d: Data; f: Parts["flow"]["flow"]; grafana?: string }) {
  return (
    <Card data-part="flow-numbers" aria-label="Flow">
      <div className={HEAD_ROW}>
        <h2 className="m-0 text-subheading">Flow</h2><GrafanaLink base={grafana} g={d.grafana.flow} />
      </div>
      <Numbers d={d} attr="data-flow" rows={f.rows} />
      <Row><RuleRef rule={f.rule} /><RuleRef rule={f.states_rule} /></Row>
    </Card>
  );
}

// The minutes idle with work waiting, per day and per agent, beside the minutes each reason a person set held it
// (core.idle, STK-4545): whole team, never sliced.
function IdleMinutes({ idle }: { idle: NonNullable<Parts["numbers"]["idle"]> }) {
  const rows = idle.days.flatMap((day) => day.agents.map((a) => ({ day: day.day, ...a })));
  return (
    <Card data-part="idle" aria-label="Idle with work waiting">
      <h2 className="m-0 text-subheading">Idle with work waiting</h2>
      <Hint>Minutes an agent had a free slot and no run while work it could take waited, beside the minutes a reason a person set held it. Days in UTC, whole team.</Hint>
      {rows.length ? (
        <Table head={["Day", "Agent", "Idle with work", "Held by what a person set"]} caption="Idle minutes by day and agent">
          {rows.map((r) => (
            <tr key={`${r.day} ${r.agent}`} data-idle-day={r.day} data-idle-agent={r.role}>
              <td>{r.day}</td><td>{r.role}</td><td data-idle-min="">{minutes(r.idle)}</td>
              <td>{r.held.length ? <Said text={r.held.map((h) => `${minutes(h.min)} by ${h.says}`).join("; ")} /> : <span className="text-muted">None</span>}</td>
            </tr>
          ))}
        </Table>
      ) : <Hint data-idle-none="">No agent sat idle while work waited in the week shown.</Hint>}
      <RuleRef rule={idle.rule} />
    </Card>
  );
}

// Each screen's time to content in the week shown, as the browsers that opened it measured it (lib/speed.ts, STK-5468):
// how often it opened, the share within the aim's time, and the time 95 opens in 100 kept under.
function TimeToContent({ seen }: { seen: NonNullable<Parts["numbers"]["seen"]> }) {
  return (
    <Card data-part="seen" aria-label="Time to content">
      <h2 className="m-0 text-subheading">Time to content</h2>
      <Hint>How long each screen took to show its content after it opened, in the browsers that opened it in the week shown.</Hint>
      {seen.rows.length ? (
        <Table head={["Screen", "Opens", `Within ${seen.within_ms} ms`, "95 in 100 within"]} caption="Time to content by screen">
          {seen.rows.map((r) => (
            <tr key={r.view} data-seen={r.view}>
              <td>{VIEWS[r.view]?.menu?.label || <code className="font-code text-code">{r.view}</code>}</td>
              <td>{r.opens}</td><td data-seen-within="">{`${Math.round(r.within * 100)}%`}</td>
              <td>{r.p95 === null ? "over 5 s" : `${r.p95} ms`}</td>
            </tr>
          ))}
        </Table>
      ) : <Hint data-seen-none="">No times yet for the week shown. Each screen's time is kept as people open it.</Hint>}
      <RuleRef rule={seen.rule} />
    </Card>
  );
}

// Where your team and the rules differed: each rule, how many times on how many units, and the first five units.
function Differed({ d, v, grafana }: { d: Data; v: Parts["verdicts"]["verdicts"]; grafana?: string }) {
  return (
    <Card data-differed="" aria-label="Where your team and the rules differed">
      <div className={HEAD_ROW}>
        <h2 className="m-0 text-subheading">Where your team and the rules differed</h2>
        <GrafanaLink base={grafana} g={d.grafana.verdicts} />
      </div>
      {v.differed.length ? (
        <ul className="m-0 grid gap-gap pl-0 [list-style:none]">
          {v.differed.map((r) => (
            <li key={r.rule} className="grid gap-px" data-differed-rule={r.rule}>
              <span className="font-code text-small [overflow-wrap:anywhere]">{r.rule}</span>
              <Hint as="span" small={false}>{r.times}: {r.units.join(", ")}{r.more ? " and more" : ""}</Hint>
            </li>
          ))}
        </ul>
      ) : <Hint>Your team and the rules agreed on everything this week.</Hint>}
      <RuleRef rule={v.rule} />
    </Card>
  );
}

// The stack's six Grafana pages, each beside the part of this app that draws the same numbers, with Open in Grafana where
// the stack has Grafana's address. They are links: nothing here replaces them.
function Dashboards({ d, grafana }: { d: Data; grafana?: string }) {
  return (
    <Card data-dashboards="" aria-label="Grafana pages">
      <h2 className="m-0 text-subheading">Grafana pages</h2>
      <Hint><Said text={`Each page draws the same numbers as a part of this app.${grafana ? "" : " Open in Grafana shows once your stack sets `GRAFANA_URL`."}`} /></Hint>
      <ul className="m-0 grid gap-gap pl-0 [list-style:none]">
        {d.dashboards.rows.map((g) => (
          <li key={g.uid} className="flex flex-wrap items-baseline justify-between gap-x-stack gap-y-px" data-dashboard={g.uid}>
            <span className="grid gap-px">
              <span className="font-semibold">{g.title}</span>
              <AppLink className="text-small" to={g.screen === "reports" ? `/reports${g.tab && g.tab !== "week" ? `?tab=${g.tab}` : ""}` : "/overview"}
                data-dashboard-part={g.screen}>{g.part}</AppLink>
            </span>
            <GrafanaLink base={grafana} g={g} />
          </li>
        ))}
      </ul>
      <RuleRef rule={d.dashboards.rule} />
    </Card>
  );
}

// By the outcome layer's rules (core.outcomes), as `mand headline` and `mand report` print them: the shifts for every
// project, then each project's lines, each with what lies behind it, its window and source, and its rule.
function Outcomes({ o }: { o: Parts["outcomes"]["outcomes"] }) {
  return (
    <>
      <Card data-outcomes="">
        <div className={HEAD_ROW}>
          <h2 className="m-0 text-subheading">{o.title}</h2>
          {o.not_sliced ? <Badge data-not-sliced="outcomes">{o.not_sliced.says}</Badge> : null}
        </div>
        <Hint><Said text="Each line is read from the ledger by the outcome layer's rules, as `mand headline` prints it." /></Hint>
        <RuleRef rule={o.rule} />
      </Card>
      {o.scopes.map((sc) => (
        <Card key={sc.name} data-scope={sc.project ?? (sc.name === "Every project" ? "every" : "none")} aria-label={sc.name}>
          <h2 className="m-0 text-subheading">{sc.name}</h2>
          {sc.outcome_list ? <Hint>With an outcome list.</Hint> : null}
          <ul className="m-0 grid gap-card pl-0 [list-style:none]">
            {sc.lines.map((l) => (
              <li key={l.key} className="grid gap-px" data-outcome={l.key}>
                <p className={`m-0 ${l.measured ? "" : "text-muted"}`} data-said=""><Said text={l.said} /></p>
                {l.behind.map((b, i) => (
                  <Hint key={i} className={b.deep ? "pl-card" : undefined} small={false}><Said text={b.text} /></Hint>
                ))}
                <Hint data-window=""><Said text={l.window} /></Hint>
                <RuleRef rule={l.rule} />
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </>
  );
}
