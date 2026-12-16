// Flows > Loops (STK-3726; UI22 and UI32, the canvas's AppLoops; edited in place, STK-4070): every automation the rules
// run, in one list. A loop on an event is a row of lifecycle.yml that core.reactions executes; a loop on a schedule is a
// job of schedule.yml. The counts are tabs over one table: the loop, what starts it, what it does, and its last runs as
// marks (done a filled dot, skipped a ring, failed a square, stopped an open square: told apart by shape), each tab an
// address (`?tab=`), the list one read of each loop's row (/api/loops). A loop picked opens its own page
// (/flows/loops/<loop>), its header filled from the list's row at once, then from its own read (/api/loop?loop=), then
// its sections, each an address (`?tab=`) and its own read (STK-5474, cli/loops.py): what starts it, what it checks and
// does, who acts and its rule (Overview, the loop's read); its runs from the ledger, 50 a page (/api/loop-runs), or a
// job's last and next run, what runs it, Run it now, Stop this run on a run going and, on the watch's job, its last pass
// (Runs, the loop's read); its versions from git, Edit the rule and Turn it off (Rule, /api/loop-rule). A loop whose last
// run failed comes first on the list, with what it printed last. Edit the rule draws its rule as settings on the Rule
// tab, and Turn it off is the change that removes its row or job; each opens as a pull request. Under the list, what
// every loop shares, each under Advanced. Today's loops.js is the spec: its words and hooks kept.
import * as React from "react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { Advanced } from "@/kit/advanced";
import { Button, Input } from "@/kit/controls";
import { FirstRows } from "@/kit/first-rows";
import { AppLink, LinkButton, useGo } from "@/kit/link";
import { Again, Page, Read, type Kept } from "@/kit/page";
import { PagedList, usePage, type PageOf } from "@/kit/paged";
import { AsOf, Badge, Card, Cut, Hint, IssueRef, NOT_READ, NotRead, Row, type Rule, RuleRef, Status, Tabs } from "@/kit/parts";
import { PathView, type Step } from "@/kit/path";
import { ReadOnlySays, Who } from "@/kit/people";
import { dropKept, Setting, SettingChange, useSettingChange, useWheres, type Control, type Op, type Where } from "@/kit/setting";
import { Part, sectionsAt } from "@/kit/section";
import { Fact } from "@/kit/setting-fields";
import { FactsSkeleton } from "@/kit/shapes";
import { JobWord } from "@/kit/word";
import { lowerFirst } from "@/lib/setting-words";
import { loopDoes, loopFact } from "@/lib/flows";
import { useKept } from "@/lib/kept";
import { useRead, useRow } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { ruleWords, useTeam } from "@/lib/session";
import { andList, capital, clockOf, clockOrDay } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";
import Heals from "./heals";

type Words = { title: { text: string; rule: Rule }; does?: { text: string; rule: Rule } | null };
type Edit = { file: string; key: string[]; fields: string[]; locked: Record<string, string>; kept?: string[]; off: { may: boolean; why?: string }; pack?: unknown };
type Last = { state: string; finished?: string; started?: string; due?: string; seconds: number; exit?: number | null; streak?: number; said?: string;
  asked?: string | null; stopped?: string | null };
// The watch's last pass, on its job (core.passes `pass:last`, STK-4492): what it read and recorded, refused and redacted.
type Pass = { at: string; seconds?: number | null; read?: number | null; recorded?: number | null; transitions?: number | null;
  rows?: number | null; refused?: number | null; redactions?: number | null; redacted: [string, string, number][];
  chain?: { holds: boolean; checked?: number; erased?: number | null; broke?: number; why?: string } | null; rule: Rule };
type Loop = {
  id: string; kind: "event" | "schedule"; name: string; rule: Rule; from: string; words?: Words | null; off?: { why: string } | null;
  must?: string | null; failed?: boolean; edit?: Edit | null; acts_as: { name: string; kind: "person" | "agent"; rule: Rule };
  on?: string; states: string[]; kinds: string[]; after_min?: number; max?: number; within_h?: number; unless: string[];
  does: Record<string, unknown>; writes?: { now: string; why?: string; rule: Rule } | null;
  marks?: string[];
  versions?: { short: string; changed?: string[] | null; subject: string; author: string; at: string }[];
  every?: string; day?: string | number; at?: string; with?: string; paced?: boolean; run?: string; later?: string; outside?: boolean;
  last?: Last | null; next?: string; runs_on?: { kind: string; url?: string; rule: Rule } | null;
  asked?: { by: string; name: string; at: string } | null; stopping?: { by: string; name: string; at: string } | null;
  pass?: Pass | null;
};
type Shared = {
  writes: { rule: Rule; table: Control };
  limits: { rule: Rule; keys: string[] };
  quiet?: { rule: Rule; keys: string[][] };
  states: Record<string, { rule: Rule; names: string[]; keys: string[] }>;
};
// What each of the screen's reads holds (cli/loops.py `_part`): the list's each loop's row; a loop's own and its Rule's,
// the loop; its runs a page of them.
type Top = Kept & { read: boolean; problem?: string | null; rules: Record<string, Rule>; window: number; version?: string; run_right?: string };
type Loops = Top & { loops: Loop[]; counts: Record<"all" | "event" | "schedule", number>; shared?: Shared | null };
type Item = Top & { loop: Loop | null };
type Run = { mark: string; issue: string; said: string; by: string; at: string };

const LEAD = "Every automation your rules run: what starts it, what it checks, and what happens. A loop decides by its rule row, not by a model; an agent does the work it hands out.";
const TABS = [["all", "All"], ["event", "On an event"], ["schedule", "On a schedule"]] as const;
const RUNS_ON: Record<string, string> = { stack: "Mandately's stack", hatchet: "Hatchet", queue: "The queue, mand schedule", watch: "The watch's pass" };
// Each hold a row's `unless` may name (lifecycle.yml's schema, `holds`; core.reactions HOLDS), in words: what stands
// while the loop waits.
const holdWords = (k: string) => ruleWords("lifecycle.yml", "holds.[]")[k];
const hold = (k: string) => holdWords(k) || k;
// A term of a reaction's `when` in words, as STK-4067 says a fact: a hold's, else its fact's (`after_closed` is the fact
// `after.closed`); a term over a state or a kind has none.
const termWords = (t: string) => {
  const f = t.replace(/^not /, "").trim();
  const said = holdWords(f) || loopFact(f.replace("_", "."));
  return said && cap(said);
};
const MARK: Record<string, string> = { done: "done", skipped: "skipped", failed: "failed", empty: "had nothing to do", unfinished: "did not finish", stopped: "stopped" };
const SCHEDULE = "schedule.yml";

// A text's first letter in capitals; a text that opens with a file name or a code word keeps its case.
const cap = (t?: string | null) => {
  const first = String(t || "").split(/\s/)[0];
  return !t || /[._/\u0060]/.test(first) || first === "mand" ? t || "" : capital(t);
};
const day = (iso: string) => clockOrDay(iso, { weekday: "long" });
const FIRST = 20;                        // the loops shown at rest, in the list's order (the sweep's rule 4)
const secs = (s: number) => (s >= 90 ? `${Math.round(s / 60)} min` : `${s} s`);
const title = (lp: Loop) => (lp.words ? lp.words.title.text : lp.name);

function starts(lp: Loop): string {
  if (lp.kind === "event") {
    const fact = lp.on === "state.entered" && lp.states.length ? `it enters ${andList(lp.states)}` : loopFact(lp.on || "") || lp.on || "";
    return cap(`${fact}${lp.after_min ? `, after ${lp.after_min} min` : ""}`);
  }
  if (lp.with && !lp.paced) return `With each ${lp.with} pass`;
  const on = lp.day ? (/^\d+$/.test(String(lp.day)) ? ` on day ${lp.day}` : ` on ${cap(String(lp.day))}`) : "";
  const every = `Every ${lp.every}${on}${lp.at ? ` at ${lp.at}` : ""}`;
  return lp.with ? `${every}, with the ${lp.with} pass` : every;
}

// What a loop does, in a line: its `does` line, else its action or the command it runs.
function Then({ lp }: { lp: Loop }) {
  const line = lp.words?.does ? <span data-does-line="">{lp.words.does.text}</span> : null;
  if (lp.kind === "event") return line || <>{cap(loopDoes(lp.does))}</>;
  if (lp.later) return null;
  const must = lp.must ? <Hint as="span" className="lp-must block" data-must-line="">{lp.must}</Hint> : null;
  if (!lp.run && !line) return must || <>{`A step of the ${lp.with} pass`}</>;
  const what = line || <code>{lp.run}</code>;
  return must ? <span className="lp-then grid gap-px">{what}{must}</span> : what;
}

// A loop's last runs as marks, oldest first, told apart by shape: done a filled dot, skipped a ring, failed a square,
// stopped (a person's Stop this run, never a failed run) an open square.
const SHAPE: Record<string, string> = { done: "rounded-full bg-accent", skipped: "rounded-full border border-solid border-muted", failed: "bg-danger",
  stopped: "border border-solid border-muted" };
function Marks({ lp, read }: { lp: Loop; read: boolean }) {
  if (!read) return <NotRead />;
  let marks: string[] = [];
  if (lp.kind === "event") marks = (lp.marks || []).slice(0, 5).reverse();
  else if (lp.last) {                   // a failed run's streak counts itself; a stopped run's counts only those before it
    const before = lp.last.state === "stopped" ? lp.last.streak || 0 : (lp.last.streak || 1) - 1;
    marks = [...Array(Math.min(Math.max(before, 0), 4)).fill("failed"),
      ["failed", "empty", "unfinished"].includes(lp.last.state) ? "failed" : lp.last.state];
  }
  const stack = lp.runs_on && lp.runs_on.kind === "stack";
  if (!marks.length) return <Hint as="span" data-no-runs="">{lp.with && !lp.paced ? "Each pass" : stack ? "By the stack" : "None yet"}</Hint>;
  return (
    <span className="lp-marks inline-flex items-center gap-inline" role="img" aria-label={marks.map((m, i) => `run ${i + 1}: ${m}`).join(", ")}>
      {marks.map((m, i) => <i key={i} className={`lp-mark ${m} inline-block size-gap ${SHAPE[m] || SHAPE.failed}`} data-mark={m} title={m} />)}
    </span>
  );
}

const LOOP = "area:loops:";      // a loop's own page, `area:loops:<loop>` at /flows/loops/<loop>
const loopPath = (id: string) => `/flows/loops/${encodeURIComponent(id)}`;

export default function LoopsScreen({ view }: ScreenProps) {
  if (view === "area:heals") return <Heals />;                 // Flows > Heals (heals.tsx, STK-5768)
  return view.startsWith(LOOP) ? <LoopPage id={view.slice(LOOP.length)} /> : <LoopsList />;
}

function LoopsList() {
  const q = useRead<Loops>("/api/loops");
  return (
    <Page kicker="Flows" title="Loops" lead={LEAD}>
      <div className="loops grid min-w-0 gap-card" data-loops-screen="">
        <Read query={q} empty="" isEmpty={() => false}
          again={<Button tone="ghost" className="small-btn" data-loops-read="" onClick={() => void q.refetch()}>Read again</Button>}>
          {(d) => <LoopsRead d={d} />}
        </Read>
      </div>
    </Page>
  );
}

// What a person has open on the loops, kept while the rules stay at this version: on the list and on each loop's page.
function useKeep(d: Top): Keep {
  const [editing, setEditing] = useKept<Record<string, boolean>>(`loops editing ${d.version}`, {});
  const [offing, setOffing] = useKept<Record<string, boolean>>(`loops offing ${d.version}`, {});
  const [dropped, setDropped] = useKept<Record<string, boolean>>(`loops dropped ${d.version}`, {});
  return { editing, setEditing, offing, setOffing, dropped, setDropped };
}

type Keep = { editing: Record<string, boolean>; setEditing: (f: (e: Record<string, boolean>) => Record<string, boolean>) => void;
  offing: Record<string, boolean>; setOffing: (f: (e: Record<string, boolean>) => Record<string, boolean>) => void;
  dropped: Record<string, boolean>; setDropped: (f: (e: Record<string, boolean>) => Record<string, boolean>) => void };

function LoopsRead({ d }: { d: Loops }) {
  const [tab, setTab] = useSearchParam("tab");
  const keep = useKeep(d);
  const at = (TABS.find(([id]) => id === tab) || TABS[0])[0];
  const shown = d.loops.filter((lp) => at === "all" || lp.kind === at);
  return (
    <>
      <ReadOnlySays />
      {d.problem ? <Status tone="warn" data-problem="">{d.problem}</Status> : null}
      {d.loops.filter((lp) => lp.failed).map((lp) => <Failed key={lp.id} d={d} lp={lp} keep={keep} />)}
      <Card className="lp-sec p-0 wide:p-0" aria-label="Every loop">
        <Tabs label="Loops" value={at} onValueChange={(v) => setTab(v === "all" ? null : v)}
          tabs={TABS.map(([id, name]) => ({ value: id, label: name, count: d.counts[id] }))} />
        <div className="lp-panel grid min-w-0" role="tabpanel" aria-label={(TABS.find(([id]) => id === at) || TABS[0])[1]}>
          <FirstRows key={at} rows={shown} first={FIRST} noun="loops">
            {(rows, more) => (
              <>
                <div className="lp-list grid min-w-0">
                  <div className="lp-row lp-head hidden gap-gap border-0 border-b border-solid border-border px-card py-gap text-label font-semibold uppercase text-muted roomy:grid roomy:grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,3fr)_minmax(0,1fr)]" aria-hidden="true">
                    {["Loop", "Starts when", "Then", "Last runs"].map((t) => <span key={t}>{t}</span>)}
                  </div>
                  {rows.map((lp) => (
                    <AppLink key={lp.id} to={loopPath(lp.id)} data-loop-row={lp.id} data-kind={lp.kind} data-opens={opens(lp)} data-holds={lp.edit?.fields.join(" ")}
                      className="lp-row grid min-w-0 gap-x-gap gap-y-inline border-0 border-b border-solid border-border px-card py-gap text-text no-underline hovered:bg-page hovered:text-text roomy:grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,3fr)_minmax(0,1fr)]">
                      <span className="lp-n grid min-w-0 gap-px">
                        <span className="flex flex-wrap items-center gap-inline">
                          <span className="strong font-semibold" data-loop-title="">{title(lp)}</span>
                          {lp.off ? <Badge data-off="">Off</Badge> : null}
                          {lp.must ? <Badge data-must="" title={lp.must}>Must-have</Badge> : null}
                        </span>
                        <RuleRef rule={lp.rule} />
                      </span>
                      <span className="lp-s text-small">{starts(lp)}</span>
                      <span className="lp-t text-small">{lp.later ? <Badge tone="warn" className="nb" data-later={lp.later}>{`Not built yet, ${lp.later}`}</Badge> : <Then lp={lp} />}</span>
                      <span className="lp-m">{lp.off ? null : <Marks lp={lp} read={d.read} />}</span>
                    </AppLink>
                  ))}
                </div>
                {more ? <div className="px-card py-gap">{more}</div> : null}
              </>
            )}
          </FirstRows>
          {at === "event" ? null : <AddJob d={d} />}
        </div>
      </Card>
      {d.shared ? <SharedRules s={d.shared} /> : null}
    </>
  );
}

// A job whose last run failed, first on the screen: when, its exit code and what it printed last.
function Failed({ d, lp, keep }: { d: Top; lp: Loop; keep: Keep }) {
  const go = useGo();
  const l = lp.last!;
  const when = l.finished ? `${cap(MARK[l.state] || l.state)} ${day(l.finished)}` : `Started ${day(l.started || "")}`;
  const streak = (l.streak || 0) > 1 ? `, ${l.streak} runs in a row` : "";
  return (
    <Card className="lp-failed" data-loop-failed={lp.name} aria-label={`${title(lp)}: its last run failed`}>
      <Row><Badge tone="warn">Last run failed</Badge><span className="strong font-semibold">{title(lp)}</span></Row>
      <p className="m-0" data-failed-when="">{`${when}${l.exit !== null && l.exit !== undefined ? `, exit ${l.exit}` : ""}${streak}.`}</p>
      {l.said ? <pre className="lp-tail m-0 overflow-x-auto rounded-control border border-solid border-border bg-page p-gap font-code text-code" data-tail="">{l.said}</pre>
        : <Hint>It printed nothing.</Hint>}
      <Row>
        {lp.runs_on && lp.runs_on.kind === "hatchet" ? <Hatchet url={lp.runs_on.url || ""} /> : null}
        <EditButton lp={lp} keep={keep} onOpen={() => go(`${loopPath(lp.id)}?tab=rule`)} />
        <RuleRef rule={lp.rule} /><RuleRef rule={d.rules.jobs} />
      </Row>
    </Card>
  );
}

const Hatchet = ({ url }: { url: string }) => <LinkButton href={url} data-open-hatchet="">Open in Hatchet</LinkButton>;

// What a loop's row and its Edit the rule open, for Go to (lib/reveal.ts): its rule's row, whose fields it draws.
const opens = (lp: Loop) => lp.edit && `${lp.edit.file} ${lp.edit.key.join(".")}`;

// Edit the rule: the loop's rule as fields in its drawer, or, for a rule Loops holds no row of, its file in Files.
function EditButton({ lp, keep, onOpen }: { lp: Loop; keep: Keep; onOpen?: () => void }) {
  const go = useGo();
  if (!lp.edit) return <Button startsChange data-loop-edit={lp.rule.file} onClick={() => go(`file:${lp.rule.file}`)}>Edit the rule</Button>;
  const on = !!keep.editing[lp.id];
  return (
    <Button tone={on ? "primary" : "quiet"} startsChange data-loop-edit={lp.rule.file} data-opens={opens(lp)} aria-expanded={on}
      onClick={() => { onOpen?.(); keep.setEditing((e) => ({ ...e, [lp.id]: !on })); if (!on) keep.setOffing((o) => ({ ...o, [lp.id]: false })); }}>
      {on ? "Done editing" : "Edit the rule"}
    </Button>
  );
}

// What an unset value means, in a field's words, and the change in words for the few a sentence says better.
const SAYS: Record<string, (v: unknown) => string> = {
  title: (v) => (v === null ? "Loops shows its own name." : `Loops names it ${v}.`),
  does: (v) => (v === null ? "Loops shows what it does in Mandately's words." : `Loops says it ${lowerFirst(String(v))}`),
  at: (v) => (v === null ? "It runs at 00:00, in the machine's time." : `It runs at ${v}, in the machine's time.`),
  day: (v) => (v === null ? "Monday for a week, the first for a month." : `It runs on ${/^\d+$/.test(String(v)) ? `day ${v} of the month` : cap(String(v))}.`),
  max: (v) => (v === null ? "It acts once." : `It acts at most ${v} times.`),
  after_min: (v) => (v === null ? "It acts as soon as its fact holds." : `It acts ${v} minutes after its fact holds.`),
  within_h: (v) => (v === null ? "It acts however long after its fact." : `It acts only within ${v} hours of its fact.`),
};
const keepOf = (file: string, key: string[]) => `loops ${file} ${key.join(".")}`;
// On which day, as a pick of the schema's values its cadence takes: a weekday for a weekly job, 1 to 28 for a monthly one.
const dayOf = (lp: Loop) => (w: Where): Where => {
  const weekly = /\bweeks?$/.test(String(lp.every || "").trim());
  const c = w.control;
  return c && c.options ? { ...w, control: { ...c, options: c.options.filter((o) => (typeof o === "string") === weekly) } } : w;
};

// A loop's rule as fields: each key its drawer draws, one setting each (read in one call), a locked one read only with why
// (the setting Go to lands on, `data-setting`).
function Fields({ lp }: { lp: Loop }) {
  const e = lp.edit!;
  const keys = e.fields.filter((k) => !(e.locked[k] && k !== "when")).map((k) => [...e.key, k]);
  const wheres = useWheres(e.file, keys);
  return (
    <div className="lp-fields grid min-w-0 gap-card" data-loop-fields={lp.id}>
      {e.fields.map((k) => {
        const lock = e.locked[k];
        if (lock && k !== "when") {
          return (
            <div key={k} className="lp-locked grid gap-inline" data-locked={k} data-setting={`${e.file} ${e.key.join(".")}.${k}`}>
              <Row><Badge>Must-have</Badge><span className="strong font-semibold">{k === "run" ? "Command" : k === "with" ? "Done by job" : "Built by issue"}</span>
                <code>{String((lp as unknown as Record<string, unknown>)[k] || "")}</code><RuleRef rule={{ file: e.file, key: [...e.key, k].join(".") }} /></Row>
              <Hint>{`It stays as it is. ${lock}`}</Hint>
            </div>
          );
        }
        return (
          <div key={k} className="lp-field grid gap-inline">
            <Setting file={e.file} at={[...e.key, k]} keep={keepOf(e.file, [...e.key, k])} whySaid says={SAYS[k] || null}
              where={wheres.of([...e.key, k])} error={wheres.error} shape={k === "day" ? dayOf(lp) : undefined} />
            {lock ? (
              <Hint className="lp-lock" data-locked={k}>{lock}{e.kept?.length ? <>{" It keeps "}
                {e.kept.map((t) => <Fact key={t} term={t} title={termWords(t)} />)}</> : null}</Hint>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

// Turn it off, or on: the one change that removes the loop's row or job, or puts the default pack's back, read from the
// stack as a setting's change, shown as its lines with what the check says, then opened as a pull request.
function OffButton({ lp, keep }: { lp: Loop; keep: Keep }) {
  const go = useGo();
  const e = lp.edit;
  if (!e) return <Button tone="ghost" data-loop-off={lp.rule.file} onClick={() => go(`file:${lp.rule.file}`)}>Turn it off</Button>;
  if (!lp.off && !e.off.may) return <Button tone="ghost" disabled title={e.off.why} data-loop-off="must">Turn it off</Button>;
  return (
    <Button tone="ghost" startsChange data-loop-off={lp.off ? "on" : "off"} aria-expanded={!!keep.offing[lp.id]}
      onClick={() => {
        if (keep.offing[lp.id]) return;
        const was = dropKept(`loops ${e.file} ${e.key.join(".")}.`);
        keep.setDropped((x) => ({ ...x, [lp.id]: was }));
        keep.setEditing((x) => ({ ...x, [lp.id]: false }));
        keep.setOffing((x) => ({ ...x, [lp.id]: true }));
      }}>{lp.off ? "Turn it on" : "Turn it off"}</Button>
  );
}

function OffBox({ lp, keep }: { lp: Loop; keep: Keep }) {
  const e = lp.edit!, on = !!lp.off;
  const said = on ? `${title(lp)} runs again, as the default pack has it.` : `${title(lp)} no longer runs.`;
  const w = useWheres(e.file, [e.key]);
  const where: Where | null = w.of(e.key);
  const change = useSettingChange({ file: e.file, hash: where?.hash || "", at: e.key.join(".") });
  const ask = change.ask;
  React.useEffect(() => {
    if (!where) return;
    const ops: Op[] = on ? [{ op: "put", key: e.key, value: e.pack }] : [{ op: "remove", key: e.key }];
    ask({ ops }, said, true);
  }, [where?.hash]);                                       // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="lp-off grid min-w-0 gap-gap" data-loop-off-box={lp.id}>
      {w.error ? <Status tone="bad" data-setting-refused="">{w.error}</Status>
        : change.asked.kind === "none" ? <Hint data-setting-reading="">Reading the change…</Hint> : null}
      {keep.dropped[lp.id] ? <p className="note m-0 text-muted" data-off-replaces="">Your change to its fields is dropped: turning it off replaces it.</p> : null}
      <SettingChange change={change} file={e.file} onDiscard={() => keep.setOffing((x) => ({ ...x, [lp.id]: false }))} />
    </div>
  );
}

// Add a job: its name, then its row as one setting of schedule.yml (`jobs.<name>`), each of its keys a column.
function AddJob({ d }: { d: Loops }) {
  const team = useTeam();
  const starts = useRights().starts();
  const [adding, setAdding] = useKept<string | null>("loops adding", null);
  if (!d.read && !team) return null;
  if (adding === null) return <div className="pad lp-add p-card"><Button tone="ghost" startsChange data-loop-add="" onClick={() => setAdding(() => "")}>Add a job</Button></div>;
  const taken = d.loops.some((lp) => lp.kind === "schedule" && lp.name === adding);
  const ready = /^[a-z][a-z0-9-]*$/.test(adding) && !taken;
  return (
    <div className="pad lp-add grid min-w-0 gap-gap p-card" data-loop-adding="">
      <label className="setting-f grid gap-px" htmlFor="lp-add-name">
        <span className="strong font-semibold">The new job's name</span>
        <Hint as="span">Lower case letters, digits and hyphens, such as nightly-report.</Hint>
      </label>
      <Input id="lp-add-name" className="mono w-auto font-code text-code" data-loop-add-name="" pattern="[a-z][a-z0-9\-]*" value={adding} {...starts}
        onChange={(e) => { const v = e.target.value.trim(); setAdding(() => v); }} />
      {taken ? <Hint data-loop-add-taken="">{`Your schedule has a job ${adding} already: choose it in the list to change it.`}</Hint> : null}
      {ready ? <Setting file={SCHEDULE} at={["jobs", adding]} keep={keepOf(SCHEDULE, ["jobs", adding])} whySaid title={`The job ${adding}`} /> : null}
      <Row><Button tone="ghost" data-loop-add-cancel="" onClick={() => setAdding(() => null)}>Cancel</Button></Row>
    </div>
  );
}

// What every loop shares, each under Advanced: when a pass writes to the board, when a job is late, and who holds a
// budget's and a key's states. Each value is one setting; a must-have row of `writes` is read only, with why.
function SharedRules({ s }: { s: Shared }) {
  return (
    <div className="lp-shared grid min-w-0 gap-card" data-loops-shared="">
      <Card><Advanced id="loops-writes" title="when a pass writes to the board" sub="The first row whose facts all hold decides each write; the last catches all.">
        {() => <Writes w={s.writes} />}
      </Advanced></Card>
      <Card><Advanced id="loops-limits" title="when a job is late" sub="How late, failing or slow a job or the watch is before Mandately tells you.">
        {() => <SharedFields file={s.limits.rule.file} keys={s.limits.keys.map((k) => ["limits", k])} rule={s.limits.rule} />}
      </Advanced></Card>
      {s.quiet ? <Card><Advanced id="loops-quiet" title="when work is quiet and a finding comes back" sub="When work no rule moves is a crack, when a finding that keeps coming back files its request, and the line under what Mandately posts.">
        {() => <SharedFields file={s.quiet!.rule.file} keys={s.quiet!.keys} rule={s.quiet!.rule} />}
      </Advanced></Card> : null}
      <Card><Advanced id="loops-states" title="who holds a budget and a key" sub="Who each state waits on, and how long a budget may wait before they are asked.">
        {() => Object.entries(s.states).map(([b, x]) => (
          <div key={b} className="lp-states grid gap-stack" data-states={b}>
            <h3 className="m-0 text-subheading">{b === "spend" ? "A budget's month" : "A key's rotation"}</h3>
            <Row><RuleRef rule={x.rule} /></Row>
            {x.names.map((n) => (
              <Card key={n} data-state={`${b}.${n}`}>
                <p className="strong m-0 font-semibold">{cap(n.replace(/_/g, " "))}</p>
                <SharedFields file={x.rule.file} keys={x.keys.map((k) => [b, "states", n, k])} />
              </Card>
            ))}
          </div>
        ))}
      </Advanced></Card>
    </div>
  );
}

function SharedFields({ file, keys, rule }: { file: string; keys: string[][]; rule?: Rule }) {
  const wheres = useWheres(file, keys);
  return (
    <>
      {rule ? <Row><RuleRef rule={rule} /></Row> : null}
      <div className="lp-fields grid min-w-0 gap-card">
        {keys.map((k) => <Setting key={k.join(".")} file={file} at={k} keep={keepOf(file, k)} whySaid where={wheres.of(k)} error={wheres.error} />)}
      </div>
    </>
  );
}

// The `writes` rows as the kit's rule table, as selection.yml's on Flows > Issues (STK-4156): one row open at a time,
// moved, added and removed, each fact in words; a must-have row locked, its sentence once under its why. The whole
// table is one setting, so a change across it is one pull request.
function Writes({ w }: { w: Shared["writes"] }) {
  return <Setting file={w.rule.file} at={["writes"]} keep={keepOf(w.rule.file, ["writes"])} whySaid
    shape={(x) => (x.control ? { ...x, control: w.table } : x)} />;
}

// A loop's own page: its kind as its kicker, its name, Off and Must-have as its status, what it does (or why it is off)
// as its line, drawn from the list's row at once, then from its own read; then its sections, each an address and its own
// read: what starts it, what it checks and does and who acts (Overview), its runs (Runs), and its rule's versions, Edit
// the rule and Turn it off (Rule). Each section's box keeps the drawer's hook, `[data-loop-panel=<id>]`; the Rule link
// names the row it opens, for Go to.
const SECTIONS = { overview: "Overview", runs: "Runs", rule: "Rule" };

function LoopPage({ id }: { id: string }) {
  const query = { loop: id };
  const read = useRead<Item>("/api/loop", query);
  const row = useRow<Loop>("/api/loops", (d: Loops) => d.loops.find((x) => x.id === id));
  const lp = read.data ? read.data.loop : row, event = lp?.kind === "event";
  const [tab, links] = sectionsAt(useSearchParam("tab")[0], id, loopPath(id), SECTIONS, undefined, (t) => ({
    ahead: t === "rule" ? [["/api/loop-rule", query]] : t === "runs" && event ? [["/api/loop-runs", query]] : undefined,
    hooks: t === "rule" && lp?.edit ? { "data-opens": opens(lp)!, "data-holds": lp.edit.fields.join(" ") } : undefined }));
  const at = read.data?.as_of;
  return (
    <Page kicker={lp ? (event ? "On an event" : "On a schedule") : null} title={lp ? title(lp) : id}
      status={lp ? <>{lp.off ? <Badge>Off</Badge> : null}{lp.must ? <Badge title={lp.must}>Must-have</Badge> : null}</> : undefined}
      lead={lp ? <LoopSays lp={lp} /> : undefined} actions={<>{at ? <AsOf iso={at} /> : null}<Again hook="loops-read" /></>}>
      <div className="grid min-w-0 gap-card">
        {links}
        <div className="grid min-w-0" data-panel={tab}>
          {tab === "runs" && event ? <div className="lp-panel-page grid min-w-0 gap-card" data-loop-panel={id}><Runs id={id} /></div>
            : tab === "rule" ? <LoopPart id={id} tab={tab} route="/api/loop-rule" />
            : <LoopPart id={id} tab={tab} route="/api/loop" />}
        </div>
      </div>
    </Page>
  );
}

// A section drawn from a read of the loop: the loop's own (Overview, a job's Runs), or its Rule's.
function LoopPart({ id, tab, route }: { id: string; tab: string; route: string }) {
  const read = useRead<Item>(route, { loop: id });
  return (
    <Part name={tab} read={read} shape={<FactsSkeleton n={5} />}>
      {(d) => (d.loop ? <LoopPanel d={d} lp={d.loop} tab={tab} /> : <Hint small={false}>No such loop in your rules.</Hint>)}
    </Part>
  );
}

// What a loop does, in its own words with their rule, and why it is off.
function LoopSays({ lp }: { lp: Loop }) {
  const does = lp.words?.does;
  return (
    <>
      {does ? <span data-loop-does="">{does.text} <RuleRef rule={does.rule} /></span> : null}
      {lp.off ? <span data-off-why="">{does ? " " : ""}{lp.off.why}</span> : null}
    </>
  );
}

function LoopPanel({ d, lp, tab }: { d: Top; lp: Loop; tab: string }) {
  const keep = useKeep(d);
  const rights = useRights();
  const event = lp.kind === "event";
  const often = event ? [(lp.max || 0) > 1 ? `at most ${lp.max} times` : "once", lp.within_h ? `within ${lp.within_h} h` : null].filter(Boolean).join(", ") : "";
  const steps: Step[] = event ? [
    { kind: "Starts when", name: starts(lp), sub: lp.kinds.length ? andList(lp.kinds) : "" },
    { kind: "Checks", name: !lp.unless.length ? "Nothing holds it" : lp.unless.length === 1 ? cap(hold(lp.unless[0])) : `Waits behind ${lp.unless.length} holds`,
      sub: cap(often), title: `It acts ${often}.` },
    { kind: "Then", name: cap(loopDoes(lp.does)), sub: "" }]
    : [{ kind: "Starts when", name: starts(lp), sub: lp.outside ? "and a timer of its own" : "" },
      { kind: "Then", name: lp.later ? "Not built yet" : lp.run || `A step of the ${lp.with} pass`, sub: "" }];
  const kv = "grid gap-x-card gap-y-gap wide:grid-cols-[var(--spacing-number)_minmax(0,1fr)]";
  if (tab === "runs") {
    return (
      <div className="lp-panel-page grid min-w-0 gap-card" data-loop-panel={lp.id}>
        <dl className={`lp-kv m-0 ${kv}`}><Job d={d} lp={lp} /></dl>
        {!event && lp.run && !lp.off ? <RunNow d={d} lp={lp} /> : null}
        {!event && lp.run && !lp.off && (lp.stopping || lp.last?.state === "unfinished") ? <StopRun d={d} lp={lp} /> : null}
        {lp.pass !== undefined ? <LastPass d={d} p={lp.pass} /> : null}
      </div>
    );
  }
  if (tab === "rule") {
    return (
      <div className="lp-panel-page grid min-w-0 gap-card" data-loop-panel={lp.id}>
        <Versions d={d} lp={lp} />
        {lp.edit && keep.editing[lp.id] ? <Fields lp={lp} /> : null}
        <Row>
          <EditButton lp={lp} keep={keep} /><OffButton lp={lp} keep={keep} />
        </Row>
        {keep.offing[lp.id] && lp.edit ? <OffBox lp={lp} keep={keep} /> : null}
        {rights.may(null) ? <Hint data-loop-edit-says="">{!lp.edit ? "This rule is no row Loops holds: Edit the rule and Turn it off open its file in Files, where a change opens as a pull request."
          : lp.must ? `A must-have stays on: ${lowerFirst(lp.must)} Each change opens as a pull request, and counts once it merges.`
          : "Each change opens as a pull request, and counts once it merges."}</Hint> : null}
      </div>
    );
  }
  return (
    <div className="lp-panel-page grid min-w-0 gap-card" data-loop-panel={lp.id}>
      <PathView label={`${title(lp)}: what starts it and what it does`} mini className="lp-path" steps={steps} />
      <dl className={`lp-kv m-0 ${kv}`}>
        {lp.words ? <><dt className="text-small font-medium">Name</dt><dd className="m-0" data-loop-name=""><Row><span>{title(lp)}</span><RuleRef rule={lp.words.title.rule} /></Row></dd></> : null}
        <dt className="text-small font-medium">Acts as</dt>
        <dd className="m-0"><Row><Who name={lp.acts_as.name} kind={lp.acts_as.kind} /><RuleRef rule={lp.acts_as.rule} /></Row></dd>
        {event && lp.unless.length ? <><dt className="text-small font-medium">Waits while</dt><dd className="m-0" data-holds="">
          <ul className="lp-holds m-0 grid list-none gap-inline p-0">{lp.unless.map((k) => (
            <li key={k} data-hold={k} className="grid gap-px"><span>{cap(hold(k))}</span><RuleRef rule={{ file: "core/reactions.py", key: `HOLDS.${k}` }} /></li>
          ))}</ul></dd></> : null}
        {lp.must ? <><dt className="text-small font-medium">Must-have</dt><dd className="m-0" data-must=""><Row><span>{lp.must}</span>
          <RuleRef rule={{ file: lp.rule.file, key: `${lp.rule.key}.must` }} /></Row></dd></> : null}
        <dt className="text-small font-medium">Rule</dt>
        <dd className="m-0"><Row><RuleRef rule={lp.rule} /><Hint as="span" data-from="">{lp.from === "team" ? "your rules" : "the default pack"}</Hint></Row></dd>
        {event && lp.writes ? <><dt className="text-small font-medium">Now</dt><dd className="m-0" data-writes={lp.writes.now}><Row>
          <span>{lp.writes.now === "write" ? "It acts on the board on its next pass." : `It records only: ${lp.writes.why}.`}</span><RuleRef rule={lp.writes.rule} /></Row></dd></> : null}
      </dl>
    </div>
  );
}

// A job's last run, next run and what runs it.
function Job({ d, lp }: { d: Top; lp: Loop }) {
  if (lp.later) return <><dt className="text-small font-medium">Built by</dt><dd className="m-0"><IssueRef issue={lp.later} /></dd></>;
  const l = lp.last;
  const last = !d.read ? NOT_READ
    : !l ? (lp.with && !lp.paced ? `With each ${lp.with} pass: the header says the last.`
      : lp.runs_on && lp.runs_on.kind === "stack" ? (lp.pass !== undefined ? "Mandately's stack runs it: its last pass is below."
        : "Mandately's stack runs it: the header says the watch's last pass.") : "Not run yet.")
    : l.finished ? `${day(l.finished)}, ${secs(l.seconds)}${l.state === "done" ? "" : `, ${MARK[l.state] || l.state}`}`
    : l.started ? `Started ${day(l.started)}, not finished yet` : day(l.due || "");
  const asked = l && l.asked ? <Hint as="span" className="block" data-last-asked="">{`Asked to run now by ${l.asked}, outside its time.`}</Hint> : null;
  const stopped = l && l.stopped && l.finished
    ? <Hint as="span" className="block" data-last-stopped="">{`${l.stopped} stopped it at ${clockOf(l.finished)}, with Stop this run.`}</Hint> : null;
  const on = lp.runs_on;
  return (
    <>
      <dt className="text-small font-medium">Last run</dt><dd className="m-0" data-last={l ? l.state : "none"}>{last}{asked}{stopped}</dd>
      {lp.next ? <><dt className="text-small font-medium">Next run</dt><dd className="m-0" data-next="">{day(lp.next)}</dd></> : null}
      {on?.kind ? <><dt className="text-small font-medium">Runs on</dt><dd className="m-0"><Row><span data-runs-on={on.kind}>{RUNS_ON[on.kind]}</span>
        {on.kind === "hatchet" ? <Hatchet url={on.url || ""} /> : null}<RuleRef rule={on.rule} /></Row></dd></> : null}
    </>
  );
}

// A word said reads the list and the loop's reads again: its row's marks, its page's last run, its Run now's or Stop's.
const reread = (client: QueryClient) => void client.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("/api/loop") });

// Run it now (STK-4491, STK-4499): the person's word that the job runs once, outside its time, kept on the ledger as them
// (POST /api/jobs/<name>/run, core.queue `ask`) and taken by its scheduler on its next beat; the run is then its last run,
// with who asked. A person without the right sees it off, naming who may; the stack refuses in words a job no scheduler
// can take now; a Run now that waits is said, so nobody asks twice. With no stack, words go through it.
function RunNow({ d, lp }: { d: Top; lp: Loop }) {
  const client = useQueryClient();
  const a = lp.asked;
  return (
    <JobWord job={lp.name} className="lp-run-now" hook={{ "data-run-now": lp.name }} word="run now" label="Run it now" target={title(lp)}
      right={d.run_right || "release"} said={a ? a.at : null} keep={`loops run-now ${lp.id}`} team={useRights().team}
      does="Its scheduler runs it once on its next beat, outside its time." after="Its scheduler runs it on its next beat, then it is its last run."
      onSaid={() => reread(client)} rules={<Row><RuleRef rule={d.rules.run_now} /></Row>}
      asked={a && `${a.name} asked it to run now at ${clockOf(a.at)}. Its scheduler runs it once, on its next beat.`}>
      {a ? null : <Hint>Run it now starts the job once, outside its schedule. Its next run stays as it is.</Hint>}
    </JobWord>
  );
}

// Stop this run (STK-4762, STK-4763), Run it now's twin, on a job whose last run has not finished: the person's word that
// the scheduler holding that run ends it (POST /api/jobs/<name>/stop, core.queue `stop_run`), kept on the ledger as them
// and taken once on the scheduler's next beat; a run left half-done, which no scheduler holds, reads stopped at once. The
// run is then the job's last run, stopped, with who asked, never a failed one. It ends this one run, never the board's
// `stop` lever, which stops all work. The same right as Run it now, off and naming who may without it; a refusal in the
// stack's words; a Stop that waits is said, so nobody asks twice. With no stack, words go through it.
function StopRun({ d, lp }: { d: Top; lp: Loop }) {
  const client = useQueryClient();
  const a = lp.stopping;
  return (
    <JobWord job={lp.name} act="stop" className="lp-stop-run" hook={{ "data-stop-run": lp.name }} word="stop this run" label="Stop this run"
      target={title(lp)} right={d.run_right || "release"} said={a ? a.at : null} keep={`loops stop-run ${lp.id}`} team={useRights().team}
      does="Its scheduler ends the run going now. Other work goes on, and its next run stays as it is."
      after="Its scheduler ends the run on its next beat. A run that nothing holds any more reads stopped at once."
      onSaid={() => reread(client)} rules={<Row><RuleRef rule={d.rules.stop_run} /></Row>}
      asked={a && `${a.name} asked to stop this run at ${clockOf(a.at)}. Its scheduler ends it on its next beat.`}>
      {a ? null : <Hint>Stop this run ends this job's run only. Other work goes on.</Hint>}
    </JobWord>
  );
}

// The watch's last pass, on the watch's own job (core.passes `pass:last`, STK-4492): when and how long, the events it
// read and what it recorded on how many rows, the units the rules refused, each credential removed by kind and field
// (never its value), and the chain's check over what it recorded.
function LastPass({ d, p }: { d: Top; p: Pass | null }) {
  const n = (v: number | null | undefined, one: string, many = `${one}s`) => `${v ?? 0} ${v === 1 ? one : many}`;
  const kv = "grid gap-x-card gap-y-gap wide:grid-cols-[var(--spacing-number)_minmax(0,1fr)]";
  return (
    <div className="lp-pass grid min-w-0 gap-gap" data-last-pass="">
      <h3 className="m-0 text-subheading">The watch's last pass</h3>
      {!d.read ? <NotRead /> : !p ? <Hint data-no-pass="">No pass kept yet: the watch keeps each pass once it runs.</Hint> : (
        <dl className={`lp-kv m-0 ${kv}`}>
          <dt className="text-small font-medium">When</dt>
          <dd className="m-0" data-pass-at="">{`${day(p.at)}${p.seconds !== null && p.seconds !== undefined ? `, ${secs(Math.round(p.seconds))}` : ""}`}</dd>
          <dt className="text-small font-medium">Read</dt>
          <dd className="m-0" data-pass-read="">{`${n(p.read, "event")}, ${n(p.recorded, "new transition")}`}</dd>
          {p.transitions !== null && p.transitions !== undefined ? <>
            <dt className="text-small font-medium">Recorded</dt>
            <dd className="m-0" data-pass-recorded="">{`${n(p.transitions, "entry", "entries")} on ${n(p.rows, "row")}`}</dd>
            <dt className="text-small font-medium">Refused</dt>
            <dd className="m-0" data-pass-refused="">{p.refused ? `${n(p.refused, "unit")} of work the rules refused` : "Nothing"}</dd>
            <dt className="text-small font-medium">Redacted</dt>
            <dd className="m-0" data-pass-redacted="">{!p.redactions ? "Nothing" : (
              <span className="grid gap-px">{`${n(p.redactions, "credential")} taken out before recording`}
                {p.redacted.map(([kind, field, c]) => <Hint as="span" key={`${kind} ${field}`} data-redacted={kind}>
                  {`${c} ${kind}${field ? ` in ${field}` : ""}`}</Hint>)}</span>)}</dd>
          </> : null}
          {p.chain ? <>
            <dt className="text-small font-medium">The chain</dt>
            <dd className="m-0" data-pass-chain={p.chain.holds ? "holds" : "breaks"}>
              {p.chain.holds ? `It holds over the ${n(p.chain.checked, "entry", "entries")} checked`
                : <Status tone="warn" className="m-0" data-chain-breaks="">{p.chain.why || `It breaks at seq ${p.chain.broke}`}</Status>}
            </dd>
          </> : null}
        </dl>
      )}
      <Row><RuleRef rule={p ? p.rule : { file: "core/passes.py", key: "pass:last" }} /></Row>
    </div>
  );
}

// An event loop's runs, from the ledger's records, newest first, 50 a page (`?page=`): the issue, what it did, and when;
// each on two lines, what it did cut at the line's end, whole under the pointer.
function Runs({ id }: { id: string }) {
  const [at, setAt] = usePage();
  const read = useRead<PageOf<Run> & { read: boolean; rule: Rule }>("/api/loop-runs", { loop: id, ...(at > 1 ? { page: String(at) } : {}) }, true, true);
  return (
    <div className="lp-runs grid gap-gap">
      <h3 className="m-0 text-subheading">Runs, from the ledger</h3>
      {read.data && !read.data.read ? <NotRead /> : (
        <PagedList read={read} page={at} onPage={setAt} rowKey={(r) => `${r.at} ${r.issue} ${r.said}`} label="Runs, newest first"
          hooks={{ "data-loop-runs": "" }} empty={<span data-no-runs="">No run on the ledger yet: it acts once its fact holds.</span>}
          row={(r) => (
            <div data-run={r.mark} className="grid min-w-0 gap-px px-card py-inline">
              <div className="flex min-w-0 items-center gap-gap"><i aria-hidden="true" className={`lp-mark ${r.mark} inline-block size-gap shrink-0 ${SHAPE[r.mark] || SHAPE.failed}`} />
                <IssueRef issue={r.issue} /><Cut>{r.said}</Cut></div>
              <Row className="hint text-small text-muted"><Who name={r.by} kind="agent" mark />{`${r.by} · ${day(r.at)}`}</Row>
            </div>
          )} />
      )}
      <Row><RuleRef rule={read.data?.rule ?? { file: "core/reactions.py", key: "RULES" }} /></Row>
    </div>
  );
}

// A loop's versions from git: the commits that changed its row, what changed and when.
function Versions({ d, lp }: { d: Top; lp: Loop }) {
  const vs = lp.versions || [];
  const said = (v: NonNullable<Loop["versions"]>[number]) => (!v.changed ? v.subject : v.changed[0] === "added" ? "the row added"
    : v.changed[0] === "removed" ? "the row removed" : `${andList(v.changed)} changed`);
  return (
    <div className="lp-versions grid gap-gap" data-loop-versions="">
      <h3 className="m-0 text-subheading">Versions</h3>
      {lp.from !== "team" ? <Hint>The default pack's: it changes with Mandately, and your own file would replace it.</Hint>
        : vs.length ? (
          <ul className="lp-list-runs m-0 grid list-none gap-gap p-0">{vs.map((v) => (
            <li key={v.short} data-version={v.short} className="grid gap-px">
              <Row><code>{v.short}</code><span>{said(v)}</span></Row>
              <Hint as="span">{`${v.subject}, ${v.author}, ${day(v.at)}`}</Hint>
            </li>
          ))}</ul>
        ) : <Hint data-no-versions="">{`No change to it in the last ${d.window} commits of its file.`}</Hint>}
    </div>
  );
}

