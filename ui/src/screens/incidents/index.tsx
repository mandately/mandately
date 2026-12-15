// Work > Incidents (the canvas's AppIncidents, redrawn on the Work pages' one pattern, STK-5188): a line of numbers, the
// shift that stands (what raised it and what starts first, with End the shift as a person's word), then what is open
// now beside a table by source, then the incidents closed in the last 30 days by the week they opened, each week a group
// that folds. An incident open now is a card: its severity, issue and name, what to say of it now, who holds it and its
// source, and its path through its states. With none open, the card says so and what the watch reads; with no alerts
// source, where to connect one. The table counts each source's closed incidents, their median time open and how many had
// a fix, under it the change fail rate this week. A closed incident is one line: its severity and name, its source, its
// path as five dots, how long it was open and how it ended; its chevron opens its summary, its path with the time it
// entered each state, when it opened and closed, who held it, the rules it reads, its issue and its fix. A fix is marked
// so the change fail rate counts it. An incident that fired again says how often, at the severity it last fired at, and
// one that reopened after its close says when (STK-4502). A person who holds `prod` acts on an incident here (STK-5767):
// marks it triaged or resolved, closes it, adds a note or links its fix, and opens one; each is their word on the
// incident's issue, or on the control issue to open one, kept as a comment on the board would be, and echoed there.
// Everything comes from /api/incidents (cli/incidents.py), read from the ledger as of the time it says; mand admin with
// no stack says it is not read.
import * as React from "react";
import { Groups, OpenRow, Summary, weekGroups, type Figure } from "@/kit/groups";
import { Fold } from "@/kit/advanced";
import { AppLink } from "@/kit/link";
import { ReadScreen, type Kept } from "@/kit/page";
import { Input, NativeSelect } from "@/kit/controls";
import { Badge, Card, Cut, Hint, IssueRef, Label, Row, RuleRef, RuleRefs, type Rule, type Tone } from "@/kit/parts";
import { PathView } from "@/kit/path";
import { Who } from "@/kit/people";
import { ColumnHeads, Fact } from "@/kit/waits";
import { Word } from "@/kit/word";
import { RowsSkeleton, TilesSkeleton } from "@/kit/shapes";
import { cn } from "@/lib/cn";
import { andList, capital, clockOf, minutesShort, pluralOf, whenShort } from "@/lib/words";
import { PATHS, type ScreenProps } from "@/shell/screens";

type Now = { kind: string; min?: number; key?: string; where?: string; passes?: number; checks?: string[]; rule?: Rule };
type Holder = { name?: string | null; role?: string | null; kind?: "person" | "agent" } | null;
type PathStep = { state: string; on?: boolean; at?: string | null };
type Incident = {
  id: string; state: string; severity?: string | null; issue?: string | null; name: string; summary?: string | null; now: Now;
  latest_severity?: string | null; again?: number; reopened?: string | null; opened?: string;
  holder?: Holder; source: { kind: string; name: string };
  path: PathStep[]; state_rule?: Rule; source_rule?: Rule;
  /** the words a person may say on it now (core.incidents `offered`) */
  acts?: string[]; triaged?: { by: string; at: string } | null;
};
// what a person may do here: the right each act needs, the severities offered to open one, and the rules
type Acts = { right: string; severities: string[]; rule: Rule; right_rule: Rule };
type Closed = Incident & { closed: string; outcome: string; open_min: number; fix?: { key: string; where: string } | null };
type Shift = {
  raised: { trigger?: string; by: string; severity?: string | null; at: string; exit?: string | null; rule?: Rule; starts_rule?: Rule }[];
  word?: { by: string; at: string; rule?: Rule } | null; keeps: string[]; starts_first: string; issue?: string | null;
  said_at?: string | null; right?: string | null; rule?: Rule; keeps_rule?: Rule; end_rule?: Rule; right_rule?: Rule;
};
type Data = Kept & {
  shift?: Shift | null; incidents: Incident[]; sources: { kind: string; name: string }[]; closed?: Closed[]; closed_days?: number;
  fail_rate: { rate: number | null; open_because?: string | null; failed: number; deploys: number; rule?: Rule };
  rules: { sources?: Rule; closed?: Rule; states?: Rule; fixes?: Rule };
  control?: string | null; acts?: Acts;
};

const STATES: Record<string, string> = { open: "Open", triaging: "Triaging", waiting: "Waiting", resolved: "Resolved", closed: "Closed" };
const OUTCOMES: Record<string, string> = { cancelled: "Cancelled", green: "Green again" };
// A severity in words, and its colour where it is one that broke something: never the colour alone.
const SEVERE: Record<string, string> = { fatal: "text-danger", critical: "text-danger", error: "text-warning" };
// A card's small heading, in capitals, as the Work pages draw it
const LABEL = "m-0 font-text text-label font-semibold uppercase text-muted";

export default function Incidents(_: ScreenProps) {
  return (
    <ReadScreen<Data> route="/api/incidents" kicker="Work" title="Incidents" localLead="Each incident from its alert or its filing to closed."
      lead="Each incident from its alert or its filing to closed. A fix is marked so the change fail rate counts it."
      hook="incidents" className="incidents" again="incidents-read" shape={<><TilesSkeleton n={4} /><Card><RowsSkeleton n={4} /></Card></>}>
      {(d) => {
        const closed = d.closed || [];
        return (
          <>
            <Summary figures={figures(d)} />
            {d.shift ? <ShiftCard s={d.shift} /> : null}
            <div className={cn("in-top grid min-w-0 gap-card", !d.incidents.length && "roomy:grid-cols-[2fr_3fr]")} data-in-top="">
              <OpenNow d={d} />
              <BySource d={d} />
            </div>
            {closed.length ? <ClosedList list={closed} days={d.closed_days || 0} rules={d.rules} /> : null}
          </>
        );
      }}
    </ReadScreen>
  );
}

// The line of numbers: how many incidents are open now (not resolved, as the menu counts them, cli/incidents.py
// `counted`), how many resolved that have not closed yet when any, how many closed in the window, and how many of
// those had a fix.
function figures(d: Data): Figure[] {
  const closed = d.closed || [];
  const fixed = closed.filter((i) => i.fix).length;
  const open = d.incidents.filter((i) => i.state !== "resolved").length;
  const closing = d.incidents.length - open;
  return [
    { n: open, words: "open now", tone: open ? "warn" : undefined, hooks: { "data-figure": "open" } },
    ...(closing ? [{ n: closing, words: "resolved, not closed yet", hooks: { "data-figure": "closing" } }] : []),
    { n: closed.length, words: `closed in the last ${d.closed_days || 0} days`, hooks: { "data-figure": "closed" } },
    { n: fixed, words: "of them had a fix", hooks: { "data-figure": "fixed" } },
  ];
}

// The shift that stands: what raised it and when, what starts first, when it ends, and End the shift.
function ShiftCard({ s }: { s: Shift }) {
  const raised = s.raised.map((r) => `Raised by ${r.by}${r.severity ? ` (${r.severity})` : ""} at ${clockOf(r.at)}${r.trigger ? `, by the ${r.trigger} trigger` : ""}`);
  if (s.word) raised.push(`Started by ${s.word.by} at ${clockOf(s.word.at)}`);
  const keeps = s.keeps.length ? `, behind ${s.keeps.map((k) => `${k} work`).join(" and ")}` : "";
  const ends = s.raised.filter((r) => r.exit).map((r) => `${r.by} is ${r.exit}`);
  const until = s.word ? "someone says shift end" : ends.length ? ends.join(" and ") : "someone says shift end";
  return (
    <Card className="in-card in-shift" data-shift="" aria-label="A shift stands">
      <Row className="in-h justify-between">
        <Badge tone="warn">A shift stands</Badge>
        {s.issue ? <Word word="shift end" label="End the shift" target={s.issue} issue={s.issue} text="shift end" said={s.said_at}
          does="Admission goes back to its usual order, and what raised the shift does not raise it again." right={s.right} keep="incidents shift" /> : null}
      </Row>
      <p className="m-0" data-shift-said="">{raised.join("; ")}: {s.starts_first[0].toLowerCase()}{s.starts_first.slice(1)} first{keeps}. It ends when {until}.</p>
      <RuleRefs rules={[...s.raised.flatMap((r) => [r.rule, r.starts_rule]), s.word?.rule, s.rule, s.keeps_rule, s.end_rule, s.right_rule]} />
    </Card>
  );
}

// What is open now: each open incident's card; with none, that none is open and what the watch reads, or, with no
// alerts source in the rules, where to connect one.
function OpenNow({ d }: { d: Data }) {
  const read = [...d.sources.map((s) => s.name), "main's checks"];
  return (
    <section className={cn("in-open grid min-w-0 content-start gap-stack", !d.incidents.length && "rounded-card border border-solid border-border bg-card p-card wide:p-card-wide")}
      aria-label="Open now" data-open-now={String(d.incidents.length)}>
      <h2 className={LABEL}>Open now</h2>
      {d.incidents.length ? d.incidents.map((i) => <IncidentCard key={i.id} i={i} a={d.acts} />) : (
        <div className="grid min-w-0 gap-inline" data-none="">
          <p className="m-0 flex items-center gap-gap text-subheading">
            <svg viewBox="0 0 16 16" aria-hidden="true" className="size-icon shrink-0 text-accent"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
            No incident is open
          </p>
          {d.sources.length ? (
            <Hint data-reads="">The watch reads {andList(read)}. A new one opens here with its holder and its path. <RuleRef rule={d.rules.sources} /></Hint>
          ) : (
            <div className="grid min-w-0 gap-inline" data-no-source="">
              <Hint>Your rules name no alerts source, so incidents are filed on the board by people.</Hint>
              <Row><AppLink to={PATHS["area:integrations"]} data-connect="">Connect Grafana, Sentry or a probe</AppLink><RuleRef rule={d.rules.sources} /></Row>
            </div>
          )}
        </div>
      )}
      {d.acts ? <OpenOne d={d} a={d.acts} /> : null}
    </section>
  );
}

// Open an incident: its severity and what is wrong, said as `incident <severity>: <name>` on the control issue; the watch
// files its issue for Ops with its triage note on its next pass, as an alert's.
function OpenOne({ d, a }: { d: Data; a: Acts }) {
  const [sev, setSev] = React.useState(a.severities[1] ?? a.severities[0] ?? "");
  const [name, setName] = React.useState("");
  const t = name.trim();
  return (
    <div className="in-open-one grid min-w-0 gap-gap" data-open-one="">
      <h2 className={LABEL}>Open an incident</h2>
      {d.control ? (
        <>
          <div className="flex min-w-0 flex-wrap items-end gap-gap">
            <label className="grid gap-inline">
              <Label as="span">Severity</Label>
              <NativeSelect aria-label="Severity" data-open-severity="" value={sev} onChange={(e) => setSev(e.target.value)}
                options={a.severities.map((x) => [x, x] as const)} />
            </label>
            <label className="grid min-w-0 flex-1 gap-inline">
              <Label as="span">What is wrong</Label>
              <Input aria-label="What is wrong" data-open-name="" placeholder="Checkout fails for every card payment" value={name}
                maxLength={200} onChange={(e) => setName(e.target.value)} />
            </label>
          </div>
          {t ? <Word key={`${sev} ${t}`} word={`incident ${sev}`} label="Open the incident" target={d.control} issue={d.control}
            text={`incident ${sev}: ${t}`} right={a.right} keep="incidents open"
            does="Mandately files its issue for Ops with its triage note on its next pass, as for an alert." onSaid={() => setName("")} />
            : <Hint data-open-missing="">Say what is wrong, then open it.</Hint>}
        </>
      ) : <Hint data-open-no-control="">Opening one here needs your control issue: your board's <code>control</code> in connections.yml.</Hint>}
      <RuleRefs rules={[a.rule, a.right_rule]} />
    </div>
  );
}

// What a person may do on an incident open now, each their word on its issue (core.incidents `offered`): mark it triaged
// or resolved, close it, and, folded at rest, add a note or link its fix.
function IncidentActs({ i, a }: { i: Incident; a: Acts }) {
  if (!i.issue || !i.acts?.length) return null;
  const on = (w: string) => i.acts!.includes(w);
  const word = { target: i.issue, issue: i.issue, right: a.right, keep: `incidents ${i.id}` };
  return (
    <div className="in-acts grid min-w-0 gap-gap" data-acts={i.id}>
      {on("triaged") || on("resolved") || on("closed") ? (
        <Row>
          {on("triaged") ? <Word word="triaged" label="Mark triaged" text="triaged" {...word}
            does="It moves to triaging, marked triaged by you." /> : null}
          {on("resolved") ? <Word word="resolved" label="Mark resolved" text="resolved" {...word}
            does="It moves to resolved. Whoever holds its issue is asked to write the outcome and close it." /> : null}
          {on("closed") ? <Word word="closed" label="Close" text="closed" {...word}
            does="Its issue closes on your board as done, and the incident closes with it." /> : null}
        </Row>
      ) : null}
      {i.triaged ? <Hint data-triaged-by="">{`Triaged by ${i.triaged.by} at ${clockOf(i.triaged.at)}.`}</Hint> : null}
      {on("note") || on("fix") ? (
        <Fold id={`incident-more ${i.id}`} title={on("fix") ? "Add a note or link its fix" : "Add a note"} as="h4" hooks={{ "data-more": i.id }}>
          <div className="grid min-w-0 gap-gap">
      {on("note") ? <Typed i={i} a={a} word="note" label="Add the note" aria={`A note on ${i.issue}`} placeholder="What you found"
        valid={(t) => t.length > 0 && t.length <= 900} text={(t) => `note: ${t}`} missing="Write the note, then add it."
        does="It goes on the incident's issue as your note, where Ops reads it." /> : null}
      {on("fix") ? <Typed i={i} a={a} word="fix" label="Link the fix" aria={`The fix of ${i.issue}`} placeholder="WX-59 or acme/api#12"
        valid={(t) => FIX.test(t)} text={(t) => `fix ${t}`} missing="Name the fix's issue or change, such as WX-59."
        does="That issue or change is its fix: the change fail rate and the time to recover count it." /> : null}
          </div>
        </Fold>
      ) : null}
    </div>
  );
}

// an issue's key or a change, as core.incidents `act` reads a fix
const FIX = /^([A-Za-z][A-Za-z0-9_]*-\d+|[A-Za-z0-9][\w.-]*(\/[\w.-]+)?(#\d+|@[0-9a-f]{7,40}))$/;

// A word with its words typed first (a note, a fix): the field, then the word once what is typed reads.
function Typed({ i, a, word, label, aria, placeholder, valid, text, missing, does }: { i: Incident; a: Acts; word: string; label: string;
  aria: string; placeholder: string; valid: (t: string) => boolean; text: (t: string) => string; missing: string; does: string }) {
  const [v, setV] = React.useState("");
  const t = v.trim();
  return (
    <div className="flex min-w-0 flex-wrap items-start gap-gap" data-typed={word}>
      <Input aria-label={aria} placeholder={placeholder} value={v} onChange={(e) => setV(e.target.value)} className="min-w-0 flex-1" />
      {valid(t) ? <Word key={t} word={word} label={label} target={i.issue!} issue={i.issue} text={text(t)} right={a.right}
        keep={`incidents ${i.id} ${word}`} does={does} onSaid={() => setV("")} />
        : <Hint as="span" className="self-center" data-missing="">{missing}</Hint>}
    </div>
  );
}

const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

// Each source's incidents closed in the window: how many, their median time open and how many had a fix; a source the
// rules name that closed none says so. Under it, the change fail rate this week.
function BySource({ d }: { d: Data }) {
  const closed = d.closed || [];
  const by = new Map<string, Closed[]>();
  for (const i of closed) by.set(i.source.name, [...(by.get(i.source.name) || []), i]);
  const rows = [...by.entries()].sort((a, b) => b[1].length - a[1].length)
    .map(([name, xs]) => ({ name, n: xs.length, median: minutesShort(median(xs.map((x) => x.open_min)) ?? 0), fixed: xs.filter((x) => x.fix).length }))
    .concat(d.sources.filter((s) => !by.has(s.name)).map((s) => ({ name: s.name, n: 0, median: "none", fixed: 0 })));
  const f = d.fail_rate;
  const rate = f.rate === null && f.open_because ? `Change fail rate this week: open, ${f.open_because}.`
    : f.deploys ? `Change fail rate this week: ${f.failed} of ${pluralOf(f.deploys, "deploy", "deploys")}.` : "Change fail rate this week: no deploy yet.";
  const th = "px-0 py-inline text-right font-normal text-muted";
  return (
    <Card className="in-sources content-start" aria-label={`By source, last ${d.closed_days || 0} days`} data-by-source="">
      <h2 className={LABEL}>By source, last {d.closed_days || 0} days</h2>
      {rows.length ? (
        <table className="w-full border-collapse text-small">
          <thead><tr><th className={cn(th, "text-left")}>Source</th><th className={th}>Closed</th><th className={th}>Median time open</th><th className={th}>With a fix</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name} className="border-0 border-t border-solid border-border" data-source-row={r.name}>
                <td className="py-gap">{r.name}</td><td className="text-right tabular-nums">{r.n}</td>
                <td className="text-right tabular-nums">{r.median}</td><td className="text-right tabular-nums">{r.fixed}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <Hint>Nothing closed in the last {d.closed_days || 0} days.</Hint>}
      <Hint data-fail-rate="">{rate} <RuleRef rule={f.rule} /></Hint>
    </Card>
  );
}

// What to say of an incident now, with its tone: untriaged, its fix, the quiet passes, or its state.
function nowOf(n: Now): [Tone, string] {
  if (n.kind === "untriaged") return ["warn", `untriaged ${n.min} min`];
  if (n.kind === "fix") return [n.where === "closed" ? "neutral" : "ok", `fix ${n.key} ${n.where}`];
  if (n.kind === "quiet") return ["ok", `watched ${pluralOf(n.passes || 0, "quiet pass", "quiet passes")}`];
  if (n.kind === "red") return ["bad", n.checks && n.checks.length ? `red: ${n.checks.join(", ")}` : "main is red"];
  if (n.kind === "filed") return ["warn", `filed ${n.min} min ago`];
  if (n.kind === "waiting") return ["warn", "waits for someone to triage it"];
  return ["neutral", STATES[n.kind] ? STATES[n.kind].toLowerCase() : n.kind];
}

// Fired again after it resolved, or reopened soon after its close: said in one line, or nothing.
function againOf(i: Incident): string {
  return [i.again ? `Fired again ${pluralOf(i.again, "time", "times")} after it resolved` : "",
    i.reopened ? `reopened at ${clockOf(i.reopened)}, soon after its close` : ""].filter(Boolean).join("; ").replace(/^./, (c) => c.toUpperCase());
}

// One incident open now: severity, issue and name, what to say of it now; who holds it and its source; its path.
function IncidentCard({ i, a }: { i: Incident; a?: Acts }) {
  const [tone, said] = nowOf(i.now);
  const steps = i.path.map((p) => ({ kind: p.on ? "Now" : p.at ? "Was" : "", name: STATES[p.state] || p.state,
    sub: p.at ? clockOf(p.at) : p.on && i.holder ? i.holder.role || i.holder.name || "" : "", on: !!p.on }));
  const again = againOf(i);
  return (
    <Card className="in-card" data-incident={i.id} data-state={i.state} aria-label={`${i.issue || i.name}: ${STATES[i.state] || i.state}`}>
      <Row className="in-h justify-between">
        <Row className="in-t">
          {i.severity ? <Badge data-severity={i.severity}>{i.severity}</Badge> : null}
          {i.latest_severity ? <Badge data-latest-severity={i.latest_severity}>{`now ${i.latest_severity}`}</Badge> : null}
          <IssueRef issue={i.issue} /><span className="strong font-semibold">{i.name}</span>
        </Row>
        <Badge tone={tone} data-now={i.now.kind}>{said}</Badge>
      </Row>
      {i.summary ? <Hint>{i.summary}</Hint> : null}
      {again ? <Hint data-again={i.again || 0}>{again}.</Hint> : null}
      <Row className="in-who">
        <span data-holder={i.holder ? i.holder.kind || "agent" : "none"}>
          {i.holder ? <Who name={i.holder.name || i.holder.role || ""} kind={i.holder.kind || "agent"} sub="holds it" />
            : <Hint as="span" data-nobody="">Nobody holds it yet</Hint>}
        </span>
        <Hint as="span" data-source={i.source.kind}>{i.source.name}</Hint>
      </Row>
      <PathView steps={steps} label={`${i.issue || i.name}: its states`} mini className="in-path" />
      {a ? <IncidentActs i={i} a={a} /> : null}
      <RuleRefs rules={[i.state_rule, i.source_rule, i.now.rule]} />
    </Card>
  );
}

// How a closed incident ended, in words: by its fix, cancelled, main green again, or its issue's outcome.
const endedOf = (i: Closed) => (i.fix ? `Fixed by ${i.fix.key}` : OUTCOMES[i.outcome] || capital(i.outcome));
// The path as five dots: filled for a state it entered, outlined for one it skipped; said in words for a screen reader.
const DOT = "size-gap shrink-0 rounded-full";

function Dots({ i }: { i: Closed }) {
  const been = i.path.filter((p) => p.at).map((p) => (STATES[p.state] || p.state).toLowerCase());
  return (
    <span role="img" aria-label={`Went through ${been.join(", ")}`} title={`Went through ${been.join(", ")}`}
      className="in-dots flex items-center gap-inline wide:w-number" data-path={been.join(" ")}>
      {i.path.map((p) => <span key={p.state} className={cn(DOT, p.at ? "bg-accent" : "border-2 border-solid border-muted/60")} />)}
    </span>
  );
}

// The incidents closed in the last `days` days, by the week each opened, the newest week first, each a group that folds
// and says how many had a fix; each incident one line that opens in place; under them the rules the list reads.
function ClosedList({ list, days, rules }: { list: Closed[]; days: number; rules: Data["rules"] }) {
  const groups = weekGroups(list, (i) => i.opened || i.closed, (rows) => `${rows.filter((i) => i.fix).length} with a fix`,
    (i) => <ClosedRow key={i.id} i={i} />);
  return (
    <section className="in-closed grid min-w-0 gap-stack" aria-label={`Closed in the last ${days} days`} data-closed={String(list.length)}>
      <Groups scope="incidents" groups={groups} label={`Closed in the last ${days} days, by week`} head={<ColumnHeads lead="Closed incident"
        columns={[{ head: "Source", className: "w-number" }, { head: "Path", className: "w-number" },
          { head: "Open for", className: "w-number text-right" }, { head: "Ended", className: "w-tile-small" }]} />} />
      <Row className="text-small text-muted" data-closed-rules="">
        <span>Closed in the last {days} days.</span>
        <RuleRefs rules={[rules.closed, rules.states, list.some((i) => i.fix) ? rules.fixes : null]} />
      </Row>
    </section>
  );
}

function ClosedRow({ i }: { i: Closed }) {
  const sev = i.severity || "";
  const again = againOf(i);
  const held = i.holder ? i.holder.name || i.holder.role || "" : i.source.kind === "main" ? "The watch, from main's checks" : "Nobody held it";
  return (
    <OpenRow id={i.issue || i.id} label={`${i.issue || i.name}: its path`} className="in-line" data-closed-incident={i.id}
      lead={(
        <>
          {sev ? <Cut className={cn("w-[calc(var(--spacing-number)*2/3)] shrink-0 text-small font-semibold wide:w-number", SEVERE[sev.split(",")[0].trim().toLowerCase()] || "text-text")}
            data-severity={sev}>{capital(sev)}</Cut> : null}
          <Cut className="text-text">{i.name}</Cut>
        </>
      )}
      meta={(
        <>
          <Cut className="hidden w-number wide:inline" data-source={i.source.kind}>{i.source.name}</Cut>
          <Dots i={i} />
          <span className="w-[calc(var(--spacing-number)/2)] shrink-0 tabular-nums text-text wide:w-number wide:text-right" data-open-for={String(i.open_min)}>{minutesShort(i.open_min)}</span>
          <Cut className={cn("wide:w-tile-small", i.fix ? "text-accent" : "text-muted")} data-outcome={i.outcome}
            {...(i.fix ? { "data-fix": i.fix.key } : {})}>{endedOf(i)}</Cut>
        </>
      )}>
      <div className="in-more grid min-w-0 gap-stack text-small" data-closed-detail="">
        {i.summary ? <p className="m-0 text-body">{i.summary}</p> : null}
        {again ? <Hint data-again={i.again || 0}>{again}.</Hint> : null}
        <ol className="m-0 flex list-none flex-wrap gap-x-section gap-y-gap p-0" aria-label="Its path">
          {i.path.map((p) => (
            <li key={p.state} className={cn("flex items-center gap-gap", p.at ? "text-text" : "text-muted")} data-step-state={p.state}>
              <span aria-hidden="true" className={cn(DOT, p.at ? "bg-accent" : "border-2 border-solid border-muted/60")} />
              <span>{STATES[p.state] || p.state}</span>{p.at ? <span className="tabular-nums text-muted">{clockOf(p.at)}</span> : <span className="sr-only">skipped</span>}
            </li>
          ))}
        </ol>
        <dl className="m-0 grid grid-cols-[max-content_minmax(0,1fr)] gap-x-card gap-y-inline">
          <Fact term="Opened">{i.opened ? whenShort(i.opened) : ""}</Fact>
          <dt className="text-muted">Closed</dt><dd className="m-0" data-closed-at="">{whenShort(i.closed)}, {i.fix ? `fixed by ${i.fix.key}` : endedOf(i).toLowerCase()}</dd>
          <Fact term="Held by">{held}</Fact>
          <Fact term="Rules"><RuleRefs rules={[i.state_rule, i.source_rule, i.now.rule]} /></Fact>
        </dl>
        <Row className="gap-x-card">
          {i.issue ? <span data-closed-issue="">Its issue: <IssueRef issue={i.issue} /></span> : null}
          {i.fix ? <span data-closed-fix="">Its fix: <IssueRef issue={i.fix.key} />, {i.fix.where}</span> : null}
        </Row>
      </div>
    </OpenRow>
  );
}
