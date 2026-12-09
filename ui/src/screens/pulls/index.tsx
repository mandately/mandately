// Work > Pull requests (STK-5188's design, after STK-3718 and the canvas's AppPullRequests): each open change, what the
// merge check said of it at its head and why, and whose word or which check clears it. On top, a line of numbers (the
// open changes, those merged today, and those that wait on a person, a filter), then four tiles: held for a word with
// the oldest's age, checking, changes asked with the round, and merged today, on the check alone or on a go, with its
// rule. Then a line for each check on the known-red list and each change whose checks never started, and one list of
// the open changes in groups by whom each waits on: a person, an agent, a rule (a test box where each waits on one) and
// its checks; the address's `?waits=` opens its group and folds the others. A row is one line: its pull request, its
// issue and title, its class, the merge check as three marks (CI, Review, Go, each a dot and its name, its state said in
// words to a screen reader and in its title), since when, and who clears it. Its chevron opens why in one sentence with
// the rule that decides it and its file, a rule proposal Mandately opened for it, the word a person may give here, who
// clears it (a person's circle, an agent's square), and its links. A `go` here is a person's word on the change's issue
// (kit/word.tsx), which the merge check counts as one on the pull request; it is off for a person who may not say it,
// naming who may. Under the list, the record, latest first (STK-4502): each merge, update to its base, refusal in the
// forge's words, red, fresh run and land set the Integrator recorded in the last days, a line each, opened for its
// words in full and its rule; then the whole record on Record. Everything comes from /api/pull-requests
// (cli/pulls.py), read from the ledger as of the time it says; mand admin with no stack says it is not read.
// A rule proposal the watch has not read as a change is listed below the list.
import { Metric, Metrics } from "@/kit/figures";
import { FirstRows } from "@/kit/first-rows";
import { Groups, OpenRow, Summary, type Figure, type Group, type GroupTone } from "@/kit/groups";
import { AppLink } from "@/kit/link";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Chip, Hint, IssueRef, Label, Row, RuleRef, Said, type Rule } from "@/kit/parts";
import { Who } from "@/kit/people";
import { ClassLetter, ColumnHeads, NoneHere, since, useWaits } from "@/kit/waits";
import { Word } from "@/kit/word";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { clockOf, clockOrDay, pluralOf } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Mark = "ok" | "wait" | "no" | "none";
type Change = {
  ref: string; repo?: string; number: number; issue?: string | null; title: string; issue_title?: string | null;
  class?: string | null; class_name?: string | null; verdict?: string | null; why?: string | null; since?: string | null;
  marks: { ci: Mark; review: Mark; go: Mark }; ci_how?: string | null; says: string; rule: Rule;
  waits_on: "person" | "agent" | "rule" | null; clears: { name: string; kind: "person" | "agent" }[];
  word?: { word: string; issue: string; text: string; right?: string | null; said_at?: string | null } | null;
  proposal?: Proposal | null;
};
type Proposal = { id: string; title: string; pull_request?: string | null; says: string; merges?: string | null;
  issues: string[]; rule: Rule };
type Data = Kept & {
  counts: { held: { n: number; oldest?: string | null }; checking: { n: number; unstarted?: number };
    asked: { n: number; round?: { n: number; of: number } | null }; merges: { n: number; alone: number; on_go: number; steward?: number } };
  rules: { merges?: Rule; records?: Rule };
  known_red: { check: string; changes: string[]; issue: string; rule: Rule }[];
  unstarted: { ref: string; number: number; sha: string; passed_at?: string | null; updated_at?: string | null;
    woken_at?: string | null; rule: Rule }[];
  changes: Change[]; proposals?: Proposal[];
  records?: { rows: Rec[]; more: number; days: number };
  pr_link?: string | null;
};
type Rec = { ref: string; number?: number | null; issue?: string | null; at: string; sha: string; kind: string; says: string;
  by?: "alone" | "go" | "steward" | null; rule: Rule };

// Each record of the Integrator's (core/integrator.py, its rule `integrator.<kind>`): its name and its tone, never colour
// alone; a merge by how it merged, said when it is opened.
const RECORDS: Record<string, [string, GroupTone | null]> = {
  merged: ["Merged", "ok"], refused: ["Merge refused", "bad"], updated: ["Updated", null], recovery: ["Recovery", "warn"],
  red: ["Red", "warn"], fresh: ["Re-run", null], again: ["Run again", null], no_run: ["No run started", "warn"],
  main_red: ["Waits for main", "warn"], land_with: ["Lands together", null],
};
const TONE: Record<GroupTone, string> = { ok: "text-accent", warn: "text-warning", bad: "text-danger" };
const MERGED_BY = { alone: "on its merge check alone", go: "on a go", steward: "on the Steward's pass" } as const;
const FEW = 10;

// Each mark of the merge check, by its state: its name on the line, a dot drawn by its state, and its state in words.
const MARKS: Record<"ci" | "review" | "go", [string, Record<Mark, string>]> = {
  ci: ["CI", { ok: "CI green", wait: "CI running", no: "CI red", none: "CI not read yet" }],
  review: ["Review", { ok: "Review passed", wait: "Review waits", no: "Changes asked", none: "No review" }],
  go: ["Go", { ok: "Go given", wait: "Go waits", no: "On hold", none: "No go needed" }],
};
const DOT: Record<Mark, string> = { ok: "border-accent bg-accent", wait: "border-muted", no: "border-2 border-warning",
  none: "border-dashed border-muted" };
const VERDICT: Record<string, string> = { success: "Passed", failure: "Failed", pending: "Pending" };
// The columns of a row's line on a wide screen; on a phone the class, the marks and since when show, under the title.
const COLS = { klass: "w-control", marks: "wide:w-tile", age: "wide:w-[calc(var(--spacing-control)*1.5)] wide:text-right",
  clears: "w-tile-small truncate" };
const KEYS = ["person", "agent", "rule", "none"];
// A link out of the app (the pull request on the forge), drawn as the app's own links are (AppLink).
const OUT = "text-accent underline underline-offset-2 hovered:text-accent-hover";

// The repository's own name and the number: `api#96` for `wexby/api#96`.
const short = (ref: string) => ref.replace(/^.*\//, "");
const ofRef = (link: string | null | undefined, ref: string) => {
  const [repo, n] = ref.split("#");
  return link && n ? link.replace("{repo}", repo).replace("{number}", n) : null;
};

export default function Pulls(_: ScreenProps) {
  const [filter, setFilter] = useWaits(KEYS);
  return (
    <ReadScreen<Data> route="/api/pull-requests" kicker="Work" title="Pull requests"
      lead="Each open change, what the merge check said and why, and whose word or which check clears it. A go here or on the pull request counts the same."
      localLead="Each open change and what the merge check said of it." hook="pulls" className="pulls" again="pulls-read" skeleton={8}>
      {(d) => (
        <>
          <Numbers d={d} filter={filter} onFilter={setFilter} />
          {d.known_red.map((k) => (
            <Banner key={k.check} quiet data-known-red={k.check} aria-label="A check on the known-red list"
              title={`A required check is on the known-red list: ${k.check}.`}>
              <Hint small={false}>The verdict says so and does not hold {k.changes.join(", ")} on it. {k.issue} makes it green.</Hint>
              <RuleRef rule={k.rule} />
            </Banner>
          ))}
          {d.unstarted.map((u) => <Unstarted key={u.ref} u={u} />)}
          <List d={d} filter={filter} />
          <Proposals items={d.proposals || []} />
          <Records d={d} />
        </>
      )}
    </ReadScreen>
  );
}

// The line of numbers (those that wait on a person, its group's filter), then the four tiles; Merged today names its
// rule under its line.
function Numbers({ d, filter, onFilter }: { d: Data; filter: string | null; onFilter: (f: string | null) => void }) {
  const c = d.counts, r = c.asked.round, m = c.merges, n = d.changes.length;
  const person = d.changes.filter((x) => x.waits_on === "person").length;
  const figures: Figure[] = [
    { n, words: n === 1 ? "open change" : "open changes", hooks: { "data-fig": "open" } },
    { n: m.n, words: "merged today", hooks: { "data-fig": "merged" } },
    { n: person, words: person === 1 ? "waits on a person" : "wait on a person", filter: "person", tone: person ? "warn" : undefined,
      hooks: { "data-fig": "person" } },
  ];
  const unstarted = c.checking.unstarted || 0;
  return (
    <>
      <Summary figures={figures} value={filter} onFilter={onFilter} className="pl-numbers" aria-label="Open changes in numbers" />
      <section className="pl-sec" aria-label="Pull requests in numbers">
        <Metrics>
          <Metric data-count="held" label="Held for a word" value={String(c.held.n)} sub={c.held.oldest ? `oldest ${since(c.held.oldest)}` : "none waits for a person"} />
          <Metric data-count="checking" label="Checking" value={String(c.checking.n)}
            sub={unstarted ? `${unstarted} not started at ${unstarted === 1 ? "its head" : "their heads"}` : c.checking.n ? "CI running" : "none waits for its checks"} />
          <Metric data-count="asked" label="Changes asked" value={String(c.asked.n)} sub={r ? `round ${r.n} of ${r.of}` : "none sent back"} />
          <Metric data-count="merges" label="Merged today" value={String(m.n)}
            sub={`${m.alone} on the check alone, ${m.on_go} on a go${m.steward ? `, ${m.steward} of them on the Steward's pass` : ""}`}>
            <RuleRef rule={d.rules.merges} />
          </Metric>
        </Metrics>
      </section>
    </>
  );
}

// A change whose required checks never started: when its merge check passed, and what was done once.
function Unstarted({ u }: { u: Data["unstarted"][number] }) {
  const done = [u.passed_at ? `Its merge check passed at ${clockOf(u.passed_at)}` : null,
    u.updated_at ? `brought up to date at ${clockOf(u.updated_at)}` : null,
    u.woken_at ? `its builder was woken at ${clockOf(u.woken_at)} for a conflict` : null].filter(Boolean);
  const said = done.length ? done.join("; ") : "Asked once whether it is behind its base or in conflict: neither, so it waits";
  return (
    <Banner tone="warn" quiet data-unstarted={u.ref} aria-label="Checks that never started" title={`Checks never started on #${u.number} at ${u.sha}.`}>
      <Hint small={false}>{said.charAt(0).toUpperCase()}{said.slice(1)}.</Hint>
      <RuleRef rule={u.rule} />
    </Banner>
  );
}

// Each group: its words, which may read its rows (a rule's wait that is a test box's for every row says so), and what
// it says while it holds none, which shows only where the address names it: the kit draws a group while it holds a
// change (kit/groups.tsx).
function groupOf(key: string, rows: Change[]): [string, string] {
  if (key === "person") return ["Waits on a person", "No open change waits on a person."];
  if (key === "agent") return ["Waits on an agent", "No open change waits on an agent."];
  if (key === "rule") return [rows.length && rows.every((c) => c.why === "box") ? "Waits on a test box" : "Held by a rule",
    "No open change is held by a rule."];
  return [rows.length && rows.every((c) => c.ci_how === "unstarted") ? "Waits on its checks to start" : "Waits on its checks",
    "No open change waits on its checks."];
}

// The list, one row per open change, in groups by whom it waits on.
function List({ d, filter }: { d: Data; filter: string | null }) {
  if (!d.changes.length) return <Hint className="pl-sec" data-no-changes="">No pull request is open.</Hint>;
  const groups: Group[] = KEYS.map((k) => [k, d.changes.filter((c) => (c.waits_on || "none") === k)] as const).map(([k, rows]) => {
      const [name, none] = groupOf(k, rows);
      return { key: k, name, count: rows.length, folded: !rows.length, hooks: { "data-waits-group": k },
        children: rows.length ? rows.map((c) => <ChangeRow key={c.ref} c={c} link={d.pr_link} />) : <NoneHere data-none={k}>{none}</NoneHere> };
    });
  return (
    <Groups label="Each open change" scope="pulls" groups={groups} only={filter} className="pl-sec pl-list"
      head={<ColumnHeads lead="Pull request" columns={[{ head: "Class", className: COLS.klass }, { head: "Checks", className: COLS.marks },
        { head: "Since", className: COLS.age }, { head: "Clears it", className: COLS.clears }]} />} />
  );
}

// The change's title as its issue names it, without the key the row shows beside it ("WX-21: Show the saved card").
function titleOf(c: Change): string {
  const t = c.issue_title || c.title;
  return c.issue && t.toUpperCase().startsWith(`${c.issue.toUpperCase()}: `) ? t.slice(c.issue.length + 2) : t;
}

// The merge check's three marks: each a dot drawn by its state and its name; its state in words in its title and to a
// screen reader. A change the forge would not merge marks its CI so, and one whose checks never started says so.
function Marks({ c }: { c: Change }) {
  return (
    <span className={cn("pl-marks flex items-center gap-x-stack", COLS.marks)} data-marks="">
      {(["ci", "review", "go"] as const).map((k) => {
        const [name, words] = MARKS[k], state = c.marks[k];
        const says = k === "ci" && c.ci_how === "unstarted" && state === "wait" ? "CI not started"
          : k === "ci" && c.ci_how === "refused" ? "Merge refused" : words[state];
        return (
          <span key={k} className={cn("pl-mark inline-flex items-center gap-inline whitespace-nowrap", state === "ok" ? "text-text" : state === "no" ? "text-warning" : "text-muted")}
            data-mark={k} data-state={state} title={says}>
            <i aria-hidden="true" className={cn("block size-gap shrink-0 rounded-full border border-solid", DOT[state])} />
            <span aria-hidden="true">{name}</span><span className="sr-only">{says}</span>
          </span>
        );
      })}
    </span>
  );
}

// Who clears it, as the line says it: the names, else its builder, a test box, the rule or its checks.
function clearsSays(c: Change): string {
  if (c.clears.length) return c.clears.map((x) => x.name).join(", ");
  if (c.waits_on === "agent") return "Its builder";
  if (c.waits_on === "rule") return c.why === "box" ? "A test box" : "The rule";
  return "Its checks";
}

// A change that waits for this person's word (a go or a widen they may say and have not said) starts open, its word one
// click away as on the page before the groups.
function ChangeRow({ c, link }: { c: Change; link?: string | null }) {
  const rights = useRights();
  const pr = ofRef(link, c.ref);
  const mine = !!c.word && !c.word.said_at && (c.word.right === undefined || rights.may(c.word.right));
  return (
    <OpenRow id={c.ref} label={`${short(c.ref)}'s merge check`} className="pl-row" defaultOpen={mine} data-change={c.ref} data-waits={c.waits_on || "none"}
      lead={<>
        <span className="hidden shrink-0 text-small tabular-nums text-muted wide:inline" data-pr="">{short(c.ref)}</span>
        {c.issue ? <IssueRef issue={c.issue} className="shrink-0 font-medium" /> : <Hint as="span" className="shrink-0">#{c.number}</Hint>}
        <span className="pl-t min-w-0 truncate">{titleOf(c)}</span>
      </>}
      meta={<>
        <ClassLetter letter={c.class} name={c.class_name} className={COLS.klass} />
        <Marks c={c} />
        <span className={cn("tabular-nums", COLS.age)} data-age="">{since(c.since)}</span>
        <span className={cn("hidden text-text wide:block", COLS.clears)} data-clears-says="">{clearsSays(c)}</span>
      </>}>
      <div className="flex min-w-0 flex-wrap gap-x-section gap-y-stack">
        <div className="pl-why grid min-w-0 grow basis-panel content-start gap-gap">
          <p className="m-0 text-small" data-says=""><Said text={c.says} /></p>
          <RuleRef rule={c.rule} />
          {c.proposal ? <ProposalLine p={c.proposal} /> : null}
        </div>
        <dl className="m-0 grid min-w-0 grow basis-tile grid-cols-[max-content_minmax(0,1fr)] content-start gap-x-card gap-y-inline text-small">
          <dt className="text-muted">Merge check</dt><dd className="m-0">{VERDICT[c.verdict || ""] || "Not judged yet"}</dd>
          <dt className="text-muted">CI</dt><dd className="m-0">{MARKS.ci[1][c.marks.ci]}{c.ci_how === "unstarted" ? ", not started at this head" : c.ci_how === "refused" ? ", merge refused" : ""}</dd>
          {c.class_name ? <><dt className="text-muted">Class</dt><dd className="m-0">{c.class && c.class !== c.class_name ? `${c.class}, ${c.class_name}` : c.class_name}</dd></> : null}
          <dt className={cn("text-muted", c.clears.length && "flex min-h-control items-center self-start")}>Clears it</dt>
          <dd className="pl-clear m-0 grid min-w-0 justify-items-start gap-gap" data-clears="">
            {c.clears.length ? c.clears.map((x) => <Who key={x.name} name={x.name} kind={x.kind} />) : <span>{clearsSays(c)}</span>}
          </dd>
        </dl>
      </div>
      {c.word ? (
        <Word word={c.word.word} label={c.word.word} target={c.word.issue} issue={c.word.issue} text={c.word.text} primary
          right={c.word.right} said={c.word.said_at} keep={`pulls ${c.ref}`}
          does={c.word.word === "widen" ? "It writes the lines the change misses into the issue's consent, as yours."
            : "It counts the same as a go on the pull request. The merge check reads it on the watch's next pass."} />
      ) : null}
      <Row className="gap-x-card">
        {pr ? <a href={pr} target="_blank" rel="noopener noreferrer" className={OUT} data-open-pr={c.ref}>Open the pull request</a> : null}
        {c.issue ? <AppLink to={`/issues/${encodeURIComponent(c.issue)}`} data-open-issue={c.issue}>Open {c.issue}</AppLink> : null}
      </Row>
    </OpenRow>
  );
}

// A rule proposal Mandately opened (core.proposals): what it changes, the answers or comparisons behind it, and its rule.
function ProposalLine({ p }: { p: Proposal }) {
  return (
    <div className="pl-proposal grid min-w-0 gap-inline" data-proposal={p.id}>
      <Hint as="span"><Badge>Rule proposal</Badge> {p.title}</Hint>
      <Hint>{p.says}</Hint>
      <RuleRef rule={p.rule} />
    </div>
  );
}

// The rule proposals whose pull request is open and not on the list above: the watch has not read it as a change.
function Proposals({ items }: { items: Proposal[] }) {
  if (!items.length) return null;
  return (
    <section className="pl-sec grid min-w-0 gap-gap" aria-label="Rule proposals" data-proposals="">
      <h2 className="m-0 text-subheading">Rule proposals</h2>
      <Hint>The watch has not read these pull requests as changes yet, so the merge check has not judged them here.</Hint>
      <ul className="m-0 grid list-none gap-stack p-0">
        {items.map((p) => (
          <li key={p.id} className="grid min-w-0 gap-inline border-0 border-t border-solid border-border pt-stack" data-proposal-pr={p.pull_request || ""}>
            <span className="strong font-semibold">{p.title}</span>
            {p.pull_request ? <span className="mono font-code text-code">{p.pull_request}</span> : null}
            <Hint>{p.says}</Hint>
            {p.merges ? <Hint data-merges="">{p.merges}</Hint> : null}
            <RuleRef rule={p.rule} />
          </li>
        ))}
      </ul>
    </section>
  );
}

// The record, latest first: what the Integrator did in the last days, a line each (its time, what it was, its change and
// its words), the first few, then Show all; each opens for its words in full, how a merge merged, and its rule. Then
// the whole record on Record, found by the Integrator's rules.
function Records({ d }: { d: Data }) {
  const r = d.records;
  if (!r) return null;
  const counted: Record<string, number> = {};
  r.rows.forEach((x) => { counted[x.kind] = (counted[x.kind] || 0) + 1; });
  const kinds = [...Object.keys(RECORDS).filter((k) => counted[k]), ...Object.keys(counted).filter((k) => !RECORDS[k])];
  const all = r.rows.length + r.more;
  return (
    <section className="pl-records grid min-w-0 gap-stack" aria-label="The record" data-records="">
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-card gap-y-inline">
        <h2 className="m-0 [font:inherit]"><Label as="span">The record, latest first</Label></h2>
        {kinds.length ? (
          <span className="chips flex min-w-0 flex-wrap gap-inline" data-record-kinds="">
            {kinds.map((k) => <Chip key={k} className="font-text text-small" data-record-kind={k}>{`${counted[k]} ${(RECORDS[k]?.[0] || k).toLowerCase()}`}</Chip>)}
          </span>
        ) : null}
      </div>
      {r.rows.length ? (
        <FirstRows rows={r.rows} first={FEW} noun="records">
          {(shown, more) => (
            <>
              <div className="grid min-w-0 overflow-hidden rounded-card border border-solid border-border bg-card">
                {shown.map((x) => <RecordRow key={`${x.ref} ${x.at} ${x.kind}`} x={x} link={d.pr_link} />)}
              </div>
              {more}
            </>
          )}
        </FirstRows>
      ) : <Hint data-no-records="">The Integrator recorded nothing in the last {pluralOf(r.days, "day", "days")}.</Hint>}
      <Row className="gap-x-card">
        {all ? <AppLink to="/record/ledger?by=rule&q=integrator." className="text-small" data-whole-record="">
          {`The whole record: ${pluralOf(all, "entry", "entries")} in the last ${pluralOf(r.days, "day", "days")}`}</AppLink> : null}
        <RuleRef rule={d.rules.records} />
      </Row>
    </section>
  );
}

function RecordRow({ x, link }: { x: Rec; link?: string | null }) {
  const [name, tone] = RECORDS[x.kind] || [x.kind, null];
  const pr = ofRef(link, x.ref);
  return (
    <OpenRow id={`${x.ref}@${x.at}`} label={`${name} on ${short(x.ref)}`} className="pl-rec" data-record={x.kind} data-ref={x.ref} data-by={x.by || undefined}
      lead={<>
        <span className="shrink-0 text-small tabular-nums text-muted wide:w-number">{clockOrDay(x.at, { month: "short" }, " ")}</span>
        <span className={cn("shrink-0 truncate text-small font-semibold wide:w-number", tone ? TONE[tone] : "text-text")}>{name}</span>
        <span className="hidden w-tile-small shrink-0 truncate text-small tabular-nums text-muted wide:inline">{short(x.ref)}</span>
        <span className="min-w-0 truncate text-small"><Said text={x.says} /></span>
      </>}>
      <p className="m-0 min-w-0 text-small [overflow-wrap:anywhere]" data-says=""><Said text={x.says} /></p>
      {x.by ? <Hint data-merged-by={x.by}>Merged {MERGED_BY[x.by]}.</Hint> : null}
      <RuleRef rule={x.rule} />
      <Row className="gap-x-card">
        {pr ? <a href={pr} target="_blank" rel="noopener noreferrer" className={OUT}>Open the pull request</a> : null}
        {x.issue ? <AppLink to={`/issues/${encodeURIComponent(x.issue)}`}>Open {x.issue}</AppLink> : null}
      </Row>
    </OpenRow>
  );
}

