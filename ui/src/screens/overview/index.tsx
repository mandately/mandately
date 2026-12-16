// Now > Overview (STK-3709; STK-5114, its design canvas, the owner's looks of 2026-12-06 and 12-07), on the kit: is
// everything all right? No lead: the header holds the question, and on its right one "As of" with Read again. One status
// card answers it: what is off, or that nothing needs you, with the Inbox one press away. The three
// numbers under it, each a tile with this week, the change from last week and the baseline (one card of rows on a
// phone). While the watch week stands, its parts sit between the two: your first week, what the rules would have asked,
// how do you ship. Then five sections, each an address (`?tab=`) behind a section link (kit/section.tsx): What is off
// (one feed card per subject, the Inbox's card, the most urgent first), Where work sits (the path and the time in each
// state, this week beside last), Controls (unfolded, in four groups, each row opening to its words), Said, 2 weeks and
// Adoption; with no section named it opens on What is off while something is off, else on Where work sits, and a link
// shows a count only above 0. Beside them, wrapping under them on a narrow screen, a short column: your words (what each
// means in its tooltip), healing in the last 7 days (only what is above 0), running without a person (outcome 8's five
// numbers, each against its target), agents today and where the detail lives (a row per link). Each control says what it changes before you change it, and is a person's word kept on the ledger
// (kit/word.tsx).
//
// Each part reads on its own (STK-5472, cli/overview.py): the page's own read /api/overview (the first week, the column,
// the header's "As of"), the status card with What is off /api/overview-off (built behind the page, the slowest: its
// shaped skeleton until it is kept, then the last one under "Updating" while it is read again), the numbers
// /api/overview-numbers, running without a person /api/overview-upkeep, Where work sits /api/overview-sits, Controls
// /api/overview-controls, Said /api/words and Adoption /api/adoption; each draws its own skeleton, and none blanks the
// page. mand admin with no stack says it is not read.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { Button, Input, NativeSelect } from "@/kit/controls";
import { MakeControl } from "@/kit/control";
import { CARD, FeedCard, FeedDue, RuleTip } from "@/kit/feed-card";
import { FirstRows } from "@/kit/first-rows";
import { Metric, Metrics, SplitBar } from "@/kit/figures";
import { AppLink, LinkButton, OutLink, useGo } from "@/kit/link";
import { LinkCard } from "@/kit/link-card";
import { LinksOut } from "@/kit/links-out";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Card, Hint, IssueRef, Label, NotRead, Row, RuleRef, Said, Table, TableState, type Hooks, type Rule, type Tone } from "@/kit/parts";
import { FilePr, PrOpened, type Opened } from "@/kit/pull-request";
import { SaidRow, useWords } from "@/kit/said";
import { Part, sectionsAt } from "@/kit/section";
import { ChartSkeleton, FactsSkeleton, FeedSkeleton, RowsSkeleton, TilesSkeleton } from "@/kit/shapes";
import { Word } from "@/kit/word";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { findingPath, minutes, STATES, subjectOf, type Finding } from "@/lib/findings";
import { isObj } from "@/lib/obj";
import { useRead } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useSession, useTeam } from "@/lib/session";
import { ago, andList, capital, clockOf, pluralOf, when, whenShort } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Joined = { kind: string; cls?: string; line: string; items?: string[]; rule?: Rule };
type OffRow = Joined & { how?: string; where?: string; label?: string; since?: string | null; issue?: string | null;
  title?: string | null; state?: string | null; subjects?: string[]; joined?: Joined[];
  normal?: string; next?: string; next_rule?: Rule | null; repeat?: string | null };
// A word whose value the person types (`pause until 18:00`, `pot agents 300/20`): offered once the value matches.
type Typed = { label: string; example: string; pattern: string; text: string; missing: string };
// A word as a control or a failed ship offers it. The types below hold only the fields this screen reads.
type Say = { word: string; label: string; does: string };
type Lever = { key: string; name: string; value: string; rule?: Rule; from?: Rule; effect: string; words: (Say & { typed?: Typed })[];
  role?: string; n?: number; most?: number; will?: string; does?: string; levels?: (Say & { level: string })[];
  pick?: { label: string; none: string } };
type PathStep = { state: string; n: number; late?: number; median_h?: number | null; median_last_h?: number | null };
type Watch = { state: string; week?: number; day?: number; at?: string | null } | null;
type Setup = { fixes?: { key: string; label: string; fix?: string; command?: string }[]; missing?: number; unread?: boolean; at: string | null; head: string } | null;
/** Overview's own read (/api/overview): the first week, what the rules would have asked, how you ship, and the column. */
type Data = Kept & {
  watch?: Watch;
  baseline: { recorded: boolean; weeks?: number };
  setup?: Setup;
  asked?: { rule?: Rule; rows: { kind: string; label: string; line: string; where: string; action: string }[] } | null;
  words: { word: string; n: number; count: string; means: string; why?: string | null }[];
  ship_question?: { says: string; now: string | null; options: { value: string; label: string; now?: boolean }[] } | null;
  links?: Record<string, string>;
  system?: { open: Finding[]; heals: number; held: number; time_to_heal: number | null; days: number; escalations: number; repeats: number;
    repeats_open: number; rules: Record<"heals" | "escalations" | "repeats", Rule> };
  idle?: { agents: { agent: string; role: string; idle: number; held: { says: string; min: number }[] }[] };
};
/** The status card and What is off (/api/overview-off), built behind the page. */
type Off = Kept & {
  headline?: { key: string; title: string; sub: string; tone?: string; by?: string; at?: string; inbox?: number | null } | null;
  watch?: Watch; setup?: Setup; control?: string | null;
  off: { rows: OffRow[]; clears?: string };
  failed: { id: string; head: string; why?: string | null; issue: string; words: (Say & { text: string; primary?: boolean })[] }[];
};
type Numbers = Kept & { numbers: { key: string; label: string; value: number | null; text: string; line?: string; last?: string | null;
  change?: string | null; base?: string | null; rule?: Rule }[] };
type Sits = Kept & { path: PathStep[]; builds?: PathStep[] | null };
/** Running without a person (/api/overview-upkeep, core.metrics `upkeep`): outcome 8's five numbers over the last 7 days. */
type Upkeep = Kept & { met: string; days_met: number; targets: Record<string, { at_most?: number; at_least?: number; met: string }>;
  week: { escapes: number; filed: number; reopened: number; heals: { held: number; back: number }; person_fixes: number; owner_answers: number } };
type Levers = Kept & { levers: { issue?: string | null; missing?: string; rows: Lever[]; own_words?: string | null } };

const FILLS = [["Inbox", "Empty all week: nothing is asked while your rules only watch."],
  ["Projects", "Each board project with an outcome list in its description."],
  ["Work", "Every request, change and ship the watch reads."],
  ["Reports", "Your baseline, then your first week beside it once the week ends."]];
const SHIP_TITLE: Record<string, string> = { deployments: "Count a GitHub deployment to production as a ship", releases: "Count a GitHub release as a ship",
  workflow: "Count a run of the deploy workflow as a ship", none: "Count no ship: we ship from somewhere else" };

const NAMES = { off: "What is off", sits: "Where work sits", controls: "Controls", said: "Said, 2 weeks", adoption: "Adoption" };

// A row's line under it, but the last's.
const LINE = "border-0 border-b border-solid border-border last:border-b-0";
// A name in bold, the first words of a line.
const STRONG = "strong font-semibold";

// A card of rows, edge to edge.
function Rows({ className, ...rest }: React.ComponentProps<typeof Card>) {
  return <Card className={cn(className, "gap-0 p-0 wide:p-0")} {...rest} />;
}
const ROWS_SHAPE = <Rows><RowsSkeleton n={4} /></Rows>;

// A part under its heading, named by it for a screen reader: a part of the column, or a control group.
function Titled({ title, className = "ov-side-sec", children, ...hooks }: Hooks & { title: string; className?: string; children: React.ReactNode }) {
  return <section className={`${className} grid min-w-0 gap-gap`} aria-label={title} {...hooks}><h2 className="m-0 text-subheading">{title}</h2>{children}</section>;
}

export default function Overview(_: ScreenProps) {
  const on = useTeam();
  const off = useRead<Off>("/api/overview-off", {}, on);            // read beside the page's own, not after it
  const numbers = useRead<Numbers>("/api/overview-numbers", {}, on);
  const upkeep = useRead<Upkeep>("/api/overview-upkeep", {}, on);
  return (
    <ReadScreen<Data> route="/api/overview" kicker="Overview" title="Is everything all right?"
      notRead={<><NotRead card /><LinksOut /></>} hook="overview" className="ov" again="ov-read" head shape={<TilesSkeleton n={4} />}>
      {(d) => (
        // two columns from the top, as the canvas's Main board: the status card, the numbers and the sections on the
        // left, the column at a glance beside them; each wraps by its own width, so a phone reads them in that order
        <div className="ov-body flex min-w-0 flex-wrap items-start gap-card">
          <div className="ov-main grid min-w-0 flex-[999_1_var(--container-dialog)] gap-card">
            <Part name="status" read={off} shape={<FeedSkeleton />}>{(o) => <StatusCard o={o} />}</Part>
            <FirstWeek d={d} />
            {d.asked ? <Asked a={d.asked} /> : null}
            {d.ship_question ? <ShipQuestion q={d.ship_question} /> : null}
            <Part name="numbers" read={numbers} shape={<TilesSkeleton />}>{(n) => <Numbers n={n} recorded={d.baseline.recorded} />}</Part>
            <Sections off={off} />
          </div>
          <aside className="ov-side grid min-w-0 flex-[1_1_var(--container-tile)] gap-card" aria-label="At a glance">
            <YourWords d={d} />
            {d.system ? <Healing s={d.system} /> : null}
            <Part name="upkeep" read={upkeep} shape={<RowsSkeleton n={5} />}>{(u) => <RunsAlone u={u} />}</Part>
            <AgentsToday idle={d.idle} />
            <LinksOut detail={d.links} />
          </aside>
        </div>
      )}
    </ReadScreen>
  );
}

// The status card: a warn mark and what is off, or a check and that nothing needs you; Open the Inbox with its count,
// left out when nothing is off and the Inbox is empty (core/overview_reads.py `headline`).
function StatusCard({ o }: { o: Off }) {
  const hl = o.headline;
  if (!hl) return null;
  const sub = hl.key === "hold" && hl.by ? `${hl.by} said hold at ${clockOf(hl.at)}. ${hl.sub}` : hl.sub;
  const tone: Tone = hl.tone === "ok" || hl.tone === "warn" || hl.tone === "bad" ? hl.tone : "neutral";
  return (
    <section className={cn("ov-hero", CARD, "flex flex-wrap items-start", hl.tone,
      tone === "bad" ? "border-danger" : tone === "warn" ? "border-warning" : tone === "ok" && "border-accent")}
      data-headline={hl.key} aria-label="Is everything all right?">
      <Mark tone={tone} />
      <div className="ov-hero-t grid min-w-0 flex-[1_1_var(--container-tile)] gap-inline">
        <h2 className="ov-hero-h m-0 text-heading" data-headline-title=""><Said text={hl.title} /></h2>
        {sub ? <Hint small={false} data-headline-sub=""><Said text={sub} /></Hint> : null}
      </div>
      {"inbox" in hl ? (
        <LinkButton to="/inbox" tone="primary" ahead={["/api/inbox"]} data-headline-inbox={String(hl.inbox ?? "")}>
          Open the Inbox{hl.inbox ? <span className="count" data-inbox-n="">{` ${hl.inbox}`}</span> : null}
        </LinkButton>
      ) : null}
    </section>
  );
}

// The status card's mark: a warning for something off or a hold, a check for nothing off, a dot for the rest; one line
// of the heading high, as tall as its title. The kit has no warning or check icon of this size (kit/feed-card.tsx's
// clock and info marks are other shapes); the two share one svg, its stroke set once.
function Mark({ tone }: { tone: Tone }) {
  const warn = tone === "warn" || tone === "bad";
  const cls = cn("ov-mark size-[1lh] shrink-0 text-heading", tone === "bad" ? "text-danger" : warn ? "text-warning" : "text-accent");
  if (!warn && tone !== "ok") return <span aria-hidden="true" className={cn(cls, "rounded-full bg-accent")} data-mark="" />;
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={cn(cls, "fill-none stroke-current")} data-mark={warn ? "warn" : "check"}
      strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
      {warn ? <><path d="M8 1.8 15 14H1z" /><path d="M8 6.2v3.6" /><circle cx="8" cy="11.9" r=".7" className="fill-current" strokeWidth="0" /></>
        : <><circle cx="8" cy="8" r="6.6" /><path d="m5 8.2 2 2 4-4.4" /></>}
    </svg>
  );
}

// The three numbers, a tile each: this week, the change from last week and the baseline; on a phone one card of rows.
// Their "as of" is the page's, in the header.
function Numbers({ n, recorded }: { n: Numbers; recorded: boolean }) {
  return (
    <section className="ov-sec grid min-w-0 gap-gap" aria-label="The three numbers">
      <Metrics className="max-wide:gap-0 max-wide:rounded-card max-wide:border max-wide:border-solid max-wide:border-border max-wide:bg-card">
        {n.numbers.map((t) => (
          <Metric key={t.key} data-number={t.key} label={<>{t.label} <RuleTip rule={t.rule} /></>} value={t.text} none={t.value === null} sub={t.line ? <Said text={t.line} /> : undefined}
            className="max-wide:rounded-none max-wide:border-x-0 max-wide:border-t-0 max-wide:bg-transparent max-wide:last:border-b-0">
            <span className="mvs text-small text-muted" data-number-change="">
              {t.change || (t.last ? `Last week ${t.last}` : "Last week not measured")}
            </span>
            {t.base ? <span className="mvs text-small text-muted" data-number-base="">Baseline {t.base}</span> : null}
          </Metric>
        ))}
      </Metrics>
      {recorded ? null : <Hint data-baseline=""><Said text="No baseline yet. The schedule measures your history on its next run, or run `mand baseline` now." /></Hint>}
    </section>
  );
}

// The five sections, each an address behind its link (`?tab=`); with none named, What is off while something is off,
// else Where work sits. Each reads on its own, the links' counts from the reads in hand.
const AHEAD: Record<string, string[]> = { sits: ["/api/overview-sits"], controls: ["/api/overview-controls"], said: ["/api/words"] };

function Sections({ off }: { off: ReturnType<typeof useRead<Off>> }) {
  const [param] = useSearchParam("tab");
  const said = useWords();
  const n = off.data?.off ? offCount(off.data) : undefined;
  const counts: Record<string, number | undefined> = { off: n, said: said.data?.words?.length };
  const [tab, links] = sectionsAt(param, "Overview", "/overview", NAMES, n === 0 ? "sits" : "off", (t) => ({ count: counts[t] || undefined, ahead: AHEAD[t] }));
  return (
    <section className="ov-tabs grid min-w-0 gap-card" aria-label="Overview's sections">
      {links}
      <div className="grid min-w-0" data-panel={tab}>
        {tab === "off" ? <Part name="off" read={off} shape={<FeedSkeleton n={2} />}>{(o) => <WhatIsOff o={o} />}</Part>
          : tab === "sits" ? <WhereWorkSits />
          : tab === "controls" ? <Controls />
          : tab === "said" ? <WordsTrail read={said} />
          : <Adoption />}
      </div>
    </section>
  );
}

// How many cards What is off draws: the ships that failed, the setup check's line and one card per subject.
function offCount(o: Off) {
  return o.failed.length + (setupShown(o) ? 1 : 0) + o.off.rows.length;
}
function setupShown(o: Off) {
  const s = o.setup;
  return !!(s && (s.missing || s.unread || (s.at === null && o.headline?.key === "first")));
}

// What is off: a ship that failed, the setup check when it needs a look, then one card per subject, the most urgent first
// (core/overview_reads.py `joined`); with nothing off, one card saying so and when the last pass ran.
function WhatIsOff({ o }: { o: Off }) {
  if (!offCount(o)) {
    const at = o.watch?.at;
    return (
      <Card className="ov-clear" data-clear="">
        <h2 className="m-0 text-subheading" data-clear-title="">Nothing is off</h2>
        <Hint small={false} data-clear-line="">
          {`Each pass checks how work moves${at ? `; the last one ran at ${clockOf(at)}` : ""}. A card shows here when something needs a look, with what clears it.`}
        </Hint>
      </Card>
    );
  }
  return (
    <div className="ov-off grid min-w-0 gap-card" data-off-list="">
      {o.failed.map((f) => <ShipCard key={f.id} f={f} />)}
      {setupShown(o) && o.setup ? <SetupCard s={o.setup} /> : null}
      {o.off.rows.map((r) => <OffCard key={`${r.kind} ${(r.subjects || []).join(" ")}`} r={r} o={o} />)}
    </div>
  );
}

// A state's name in words: `in_review` as "in review".
const spaced = (state: string) => state.replace(/_/g, " ");

// A finding's line, split at its label: the kind in words, then what it says.
const split = (line: string, kind: string) => {
  const i = line.indexOf(": ");
  return i > 0 ? [line.slice(0, i), line.slice(i + 2)] : [kind, line];
};

// What a finding says after its label, as a card's parts: its count left out (the box lists what it names), the one
// unit it names in brackets as the box's line, then its first sentence for the title and the rest under it.
function sayings(says: string) {
  let t = says, unit: string | null = null;
  const n = /^\d[\d,]*\s*/.exec(t);
  if (n) {
    t = t.slice(n[0].length);
    if (t.startsWith("(")) {
      let depth = 0, end = -1;
      for (let i = 0; i < t.length && end < 0; i++) {
        if (t[i] === "(") depth++;
        else if (t[i] === ")" && --depth === 0) end = i;
      }
      if (end > 0) { unit = t.slice(1, end); t = t.slice(end + 1); }
    }
    t = t.replace(/^[.,]?\s*/, "");
  }
  const dot = t.search(/\.\s/);
  return dot < 0 ? { lead: t, rest: "", unit } : { lead: t.slice(0, dot + 1), rest: t.slice(dot + 2), unit };
}

// Amber for late work and a seat at its limit, red only for what broke.
const toneOf = (cls?: string) => (cls === "bad" ? "bad" : "warn");
const ITEMS = "off-items m-0 grid gap-px pl-card text-small";

// The units a box names, a line each; none, nothing.
function Items({ list, ...hooks }: Hooks & { list?: string[] }) {
  return list?.length ? <ul className={ITEMS} {...hooks}>{list.map((x, k) => <li key={k}><Said text={x} /></li>)}</ul> : null;
}

// One subject, one card: the Inbox's feed card (kit/feed-card.tsx) with the canvas's slots. Its kind and key, its state
// and age; its title (the issue's, where it is about one issue); what is happening and what comes next; the detail box,
// each unit it names and each finding that joined it; what clears it; its action; why, its normal time, with its rule
// behind the info mark. Amber for late work and a seat at its limit, red only for what broke.
function OffCard({ r, o }: { r: OffRow; o: Off }) {
  const [kind, says] = split(r.line, r.kind);
  const said = sayings(says);
  const items = r.items?.length ? r.items : said.unit ? [said.unit] : [], joined = r.joined || [];
  const title = r.title || said.lead || kind;
  const body = [r.title ? said.lead : "", said.rest].filter(Boolean).join(" ");
  return (
    <FeedCard tag={kind} tone={toneOf(r.cls)} label={`${kind}${r.issue ? ` ${r.issue}` : ""}`}
      hooks={{ "data-off": r.kind, "data-tone": toneOf(r.cls), "data-joined": joined.length ? joined.map((j) => j.kind).join(" ") : undefined }}
      head={<IssueRef issue={r.issue} className="text-small font-semibold" />}
      aside={<>
        {r.state ? <Hint as="span" data-off-state="">{spaced(r.state)}</Hint> : null}
        {r.since ? <Hint as="span" data-age="">{`since ${ago(r.since).replace(/ ago$/, "")}`}</Hint> : null}
      </>}
      title={<Said text={title} />}
      box={items.length || joined.length ? (
        <>
          <Items list={items} data-off-items="" />
          {joined.map((j) => {
            const [jk, js] = split(j.line, j.kind);
            return (
              <div key={j.kind} className="off-joined grid min-w-0 gap-inline" data-off-join={j.kind}>
                <p className="m-0 min-w-0 text-small"><Badge tone={toneOf(j.cls)}>{jk}</Badge> <Said text={js} /> <RuleTip rule={j.rule} /></p>
                <Items list={j.items} />
              </div>
            );
          })}
        </>
      ) : null}
      due={<FeedDue data-off-clears="">{o.off.clears || ""}</FeedDue>}
      acts={<Cleared r={r} o={o} />}
      why={<span className="need-rules flex min-w-0 items-center gap-inline">
        {r.normal ? <Hint as="span" className="need-r min-w-0 text-right" data-off-normal=""><Said text={r.normal} /></Hint> : null}
        <RuleTip rule={r.rule} />
      </span>}>
      {body ? <p className="need-x m-0"><Said text={body} /></p> : null}
      {/* what comes next (STK-5011): core/overview_reads.py `history` */}
      {r.next ? <p className="need-s m-0 text-small text-muted" data-off-next=""><Said text={r.next} /> <RuleTip rule={r.next_rule} /></p> : null}
      {r.repeat ? <p className="need-s m-0 text-small text-muted" data-off-repeat="">Its repeat request is open: <IssueRef issue={r.repeat} /></p> : null}
    </FeedCard>
  );
}

// The setup check, when it needs a look: what it could not read, as a card of What is off.
function SetupCard({ s }: { s: NonNullable<Setup> }) {
  const go = useGo();
  const [named, line] = split(s.head, "");
  const said = named ? `${line}, checked ${ago(s.at || "")}` : "run it on Integrations, or `mand ready` on your server";
  const state = s.at === null ? "none" : s.missing ? "fix" : s.unread ? "unread" : "ok";
  return (
    <FeedCard tag="The setup check" tone={state === "fix" ? "bad" : "warn"} label="The setup check" hooks={{ "data-off": "setup_check", "data-state": state }}
      title={<Said text={capital(said)} />} acts={<Button tone="ghost" onClick={() => go("area:integrations")}>Integrations</Button>} />
  );
}

function ShipCard({ f }: { f: Off["failed"][number] }) {
  return (
    <FeedCard tag="Ship failed" tone="bad" label="A ship that failed" hooks={{ "data-failed-ship": f.id }} className="shipcard border-danger"
      head={<IssueRef issue={f.issue} className="text-small font-semibold" />} title={<Said text={f.head} />}
      acts={f.words.map((w) => <Word key={w.text} word={w.word} label={w.label} target={f.issue} does={w.does} issue={f.issue} text={w.text}
        primary={w.primary} keep={`overview ship ${f.id}`} />)}>
      {f.why ? <p className="need-x m-0"><Said text={f.why} /></p> : null}
      <Hint>Choose one on {f.issue}; nothing changes until you do.</Hint>
    </FeedCard>
  );
}

// Where work sits: open work in each state as one bar, each state's part as wide as its count and its late ones in
// amber, a state with none left out; then each state's open, late and median time there this week beside last week, a
// row with nothing open and nothing measured in either week left out, and Issues.
function WhereWorkSits() {
  const read = useRead<Sits>("/api/overview-sits");
  return (
    <Part name="sits" read={read} shape={<><ChartSkeleton /><Table head={HEAD}><TableState columns={HEAD.length} state="loading" /></Table></>}>
      {(d) => {
        const rows = d.path.filter((s) => s.n || s.late || (s.median_h ?? null) !== null || (s.median_last_h ?? null) !== null);
        return (
          <div className="ov-sits grid min-w-0 gap-card" data-sits="">
            <SplitBar label="Where open work sits" empty="Nothing is open." parts={parts(d.path, "request")} />
            {d.builds ? <><Label>Builds</Label><SplitBar label="Where open builds sit" empty="No build is open." parts={parts(d.builds, "build")} /></> : null}
            {rows.length ? (
              <Table caption="Each state's open work and time there" head={HEAD}>
                {rows.map((s) => (
                  <tr key={s.state} data-sits-state={s.state}>
                    <td>{spaced(s.state)}</td><td data-sits-n="">{String(s.n)}</td>
                    <td className={s.late ? "text-warning" : undefined} data-sits-late="">{String(s.late || 0)}</td>
                    <td data-sits-week="">{hours(s.median_h)}</td><td data-sits-last="">{hours(s.median_last_h)}</td>
                  </tr>
                ))}
              </Table>
            ) : null}
            <Row className="justify-between">
              {rows.length ? <Hint as="span">Median: the hours an issue spent in the state, over the times it left it that week.</Hint> : <span />}
              <AppLink to="/flows/issues" data-open-issues="">Open the Issues screen</AppLink>
            </Row>
          </div>
        );
      }}
    </Part>
  );
}

const HEAD = ["State", "Open now", "Late", "Median, this week", "Median, last week"];
const hours = (h?: number | null) => (h ?? null) === null ? "Not measured" : `${h} h`;
// The bar's parts: a state each, its late ones its warning part.
const parts = (list: PathStep[], kind: string) => list.map((s) => ({ key: s.state, label: spaced(s.state), n: s.n,
  warn: s.late || 0, warns: "late", hooks: { "data-path-state": s.state, "data-late": String(s.late || 0), "data-path": kind } }));

// What a row of What is off offers: its issue's page, a screen, the word that clears it, the controls here, or a link out.
function Cleared({ r, o }: { r: OffRow; o: Off }) {
  const go = useGo();
  const rights = useRights();
  const links = useSession().session?.links || {};
  const where = r.where || "";
  if (r.how === "issue") return <Button tone="ghost" data-issue={r.where} onClick={() => go(`/issues/${encodeURIComponent(where)}`)}>{r.label}</Button>;
  if (r.how === "view") return <Button tone="ghost" onClick={() => go(where)}>{r.label}</Button>;
  if (r.how === "word") {
    const issue = o.control || undefined;
    return <Word word={where} label={r.label} target={issue} issue={issue} text={r.where} primary right={rights.rightOf(where)}
      does="Agents get new items again." keep="overview off" />;
  }
  if (r.how === "here") return <AppLink className="hint text-small" to="/overview?tab=controls">{r.label}</AppLink>;
  const href = links[where];
  return href ? <OutLink className="hint text-small" href={href}>{r.label}</OutLink> : <Hint as="span">{r.label}</Hint>;
}

// The first run: your first week, while the watch week stands.
function FirstWeek({ d }: { d: Data }) {
  const go = useGo();
  const w = d.watch;
  if (w?.state !== "watch") return null;
  const week = w.week || 7, day = w.day || 1, base = d.baseline;
  const steps = [["Rules merged", "your rules on main"],
    ["Baseline", base.recorded ? `measured${base.weeks ? ` from ${pluralOf(base.weeks, "week", "weeks")} of history` : ""}` : "measuring on the schedule's next run"],
    ["Watch week", `day ${day} of ${week}`], ["Rules on", `your word, after day ${week}`]];
  const at = !base.recorded ? 1 : day <= week ? 2 : 3;
  const fix = d.setup?.fixes?.[0];
  return (
    <section className="ov-sec first-week grid min-w-0 gap-stack" data-first-week="" aria-label="Your first week">
      <h2 className="m-0 text-subheading">Your first week has started</h2>
      <Hint>Mandately reads your history and records what your rules would decide. It changes nothing on your board or in git this week.</Hint>
      <ol className="fw-steps m-0 grid list-none gap-gap p-0 wide:grid-cols-4">
        {steps.map(([t, sub], i) => (
          <li key={t} className={cn("fw-step grid gap-px rounded-card border border-solid p-card", i < at ? "done border-accent" : i === at ? "now border-accent bg-card" : "border-border")}
            data-first-step={t} aria-current={i === at ? "step" : undefined}>
            <span className={STRONG}>{t}</span><Hint as="span">{sub}</Hint>
          </li>
        ))}
      </ol>
      <Card className="fw-fills">
        <Fold id="overview-fills" title="What fills each area" sub="What Inbox, Projects, Work and Reports show in your first week.">
          {() => FILLS.map(([a, t]) => <div key={a} className="hrow flex flex-wrap gap-gap" data-fills={a}><span className={STRONG}>{a}</span><Hint as="span" small={false}>{t}</Hint></div>)}
        </Fold>
      </Card>
      {fix ? (
        <Banner tone="warn" data-first-missing={fix.key} title={`First missing: ${fix.label.charAt(0).toLowerCase()}${fix.label.slice(1)}.`}>
          {fix.fix ? <p className="banner-t m-0"><Said text={fix.fix} /></p> : null}
          {fix.command ? <p className="banner-t m-0"><code className="ic font-code text-code" data-command="">{fix.command}</code></p> : null}
          <Row><Button onClick={() => go("area:integrations")}>Open Integrations</Button></Row>
        </Banner>
      ) : null}
    </section>
  );
}

// The watch week: what the rules would have asked.
function Asked({ a }: { a: NonNullable<Data["asked"]> }) {
  const go = useGo();
  return (
    <section className="ov-sec grid min-w-0 gap-stack" aria-label="What the rules would have asked" data-asked="">
      <Row className="justify-between"><h2 className="m-0 text-subheading">What the rules would have asked</h2><RuleRef rule={a.rule} /></Row>
      <Rows className="health">
        {a.rows.map((r) => (
          <div key={r.kind} className={`hrow flex min-w-0 flex-wrap items-center justify-between gap-gap p-card ${LINE}`} data-asked-row={r.kind}>
            <p className="m-0 min-w-0 flex-1 basis-tile"><Badge>{r.label}</Badge> <Said text={r.line} /></p>
            <Button tone="ghost" onClick={() => go(r.where)}>{r.action}</Button>
          </div>
        ))}
      </Rows>
    </section>
  );
}

// How do you ship: each answer opens a one-line pull request to connections.yml (git `deploys`); the owner's go merges
// it. The answer the rules give now is off.
async function shipEntry(value: string) {
  const f = await api<{ hash: string | null; summary?: { doc?: Record<string, unknown> } }>("/api/file?path=connections.yml");
  const inFile = f.summary?.doc?.git, git = isObj(inFile) ? inFile : {};
  const ops: Record<string, unknown>[] = [{ op: "deploys" in git ? "set" : "put", key: ["git", "deploys"], value }];
  if (value !== "workflow" && "workflows" in git) ops.push({ op: "remove", key: ["git", "workflows"] });     // read with workflow only
  return { path: "connections.yml", hash: f.hash, ops };
}

function ShipQuestion({ q }: { q: NonNullable<Data["ship_question"]> }) {
  const [opened, setOpened] = React.useState<Opened | null>(null);
  return (
    <section className="qcard grid min-w-0 gap-gap rounded-card border border-solid border-accent bg-card p-card" data-ship-question="" aria-label="A question, so a number can be measured">
      <p className="m-0"><span className={STRONG}>How do you ship? </span>
        <Hint as="span">Asked here because ships per week, on Work &gt; Ships, needs it. Your answer becomes a one-line pull request to your rules; your go merges it.</Hint></p>
      <Hint data-says=""><Said text={q.says} /></Hint>
      {opened ? <PrOpened r={opened} /> : (
        <div className="opts grid min-w-0 gap-gap">
          {q.options.map((o) => (
            <div key={o.value} className={cn("opt flex min-w-0 flex-wrap items-center gap-gap", o.now && "opt-on")}>
              <FilePr label={o.label} tone="quiet" entry={() => shipEntry(o.value)} what={SHIP_TITLE[o.value] || o.label}
                ready={!o.now && q.now !== null} done={setOpened} hooks={{ "data-option": o.value }} />
              {o.now ? <Hint as="span"> · your rules say this now</Hint> : null}
            </div>
          ))}
        </div>
      )}
      {q.now === null ? <Hint>Your rules name no git connection, so there is nothing to change yet.</Hint> : null}
    </section>
  );
}

// --- the controls: each word kept on the ledger as you, and recorded on your control issue on the next pass -----------
// The canvas's four groups, each control by its key; a row opens to its words.
const GROUPS: [string, (key: string) => boolean][] = [
  ["Work", (k) => ["work", "rules", "shift", "runs"].includes(k)],
  ["What starts and merges without you", (k) => ["autogo", "autoship", "autorelease", "split"].includes(k)],
  ["Items at once", (k) => k.startsWith("capacity:")],
  ["Budgets", (k) => k.startsWith("pot:")]];

function Controls() {
  const read = useRead<Levers>("/api/overview-controls");
  return (
    <Part name="controls" read={read} shape={ROWS_SHAPE}>
      {({ levers: lv }) => {
        const issue = lv.issue;
        if (!issue) {
          return <Card id="controls" data-controls=""><Hint data-no-control="">{lv.missing ? <Said text={lv.missing} /> : null}</Hint><MakeControl onMade={() => void read.refetch()} /></Card>;
        }
        const card = (rows: Lever[]) => <Rows className="ctls">{rows.map((c) => <ControlRow key={c.key} c={c} issue={issue} />)}</Rows>;
        const rest = lv.rows.filter((c) => !GROUPS.some(([, holds]) => holds(c.key)));     // a control no group holds
        return (
          <div className="words-sec grid min-w-0 gap-card" id="controls" data-controls="">
            <Hint>Each word is kept on the ledger as you, and Mandately records it on your control issue, {issue}, on its next pass. Nothing is posted on your board.</Hint>
            {GROUPS.map(([name, holds]) => {
              const rows = lv.rows.filter((c) => holds(c.key));
              return rows.length ? <Titled key={name} title={name} className="ctl-group" data-control-group={name}>{card(rows)}</Titled> : null;
            })}
            {rest.length ? card(rest) : null}
            {lv.own_words ? <Hint><Said text={lv.own_words} /></Hint> : null}
          </div>
        );
      }}
    </Part>
  );
}

function ControlRow({ c, issue }: { c: Lever; issue: string }) {
  const [k, setK] = React.useState(c.n ?? 0);
  const [level, setLevel] = React.useState("");
  const [typed, setTyped] = React.useState<Record<string, string>>({});
  const say = (w: Partial<Say> & { word: string }, text?: string, does?: string, label?: string) => (
    <Word key={text || w.word} word={text || w.word} label={label || w.label} target={issue} does={does || w.does} issue={issue} text={text || w.word} keep={`overview ${c.key}`} />
  );
  const its = pluralOf(k, "item", "items"), most = c.most ?? 0;
  const effect = c.role !== undefined && k !== c.n ? (c.will || "").replace("{items}", its) : c.effect;
  const pick = c.levels?.find((l) => l.level === level);
  return (
    <div className={`ctl grid min-w-0 p-card ${LINE}`} data-control={c.key}>
      <Fold id={`overview control ${c.key}`} title={c.name} sub={<span className="ctl-v" data-value=""><Said text={c.value} /></span>}
        aside={<span className="ctl-r inline-flex items-center gap-inline"><RuleTip rule={c.rule} />{c.from ? <RuleTip rule={c.from} /> : null}</span>}>
        {() => (
          <div className="ctl-b grid min-w-0 gap-gap">
            <span className="ctl-e text-small text-muted"><Said text={effect} /></span>
            <div className="row ctl-a flex min-w-0 flex-wrap items-start gap-gap">
              {c.role !== undefined ? (
                <Row>
                  <span className="stepper inline-flex items-center gap-gap">
                    <Button tone="quiet" aria-label={`One fewer for ${c.role}`} disabled={k <= 0} onClick={() => setK(Math.max(0, k - 1))}>−</Button>
                    <span data-n="" aria-live="polite" className="min-w-card text-center font-semibold">{String(k)}</span>
                    <Button tone="quiet" aria-label={`One more for ${c.role}`} disabled={k >= most} onClick={() => setK(Math.min(most, k + 1))}>+</Button>
                  </span>
                  {k === c.n ? null : say({ word: "capacity" }, `capacity ${c.role} ${k}`, (c.does || "").replace("{items}", its), "Save")}
                </Row>
              ) : c.levels ? (
                <Row>
                  <NativeSelect aria-label={c.pick?.label || `${c.name}: the level`} value={level} onChange={(e) => setLevel(e.target.value)}
                    options={[["", c.pick?.none || "Choose a level"], ...c.levels.map((l) => [l.level, l.label] as const)]} />
                  {pick ? say(pick, pick.word, pick.does, "Set") : null}
                </Row>
              ) : null}
              {c.words.map((w) => {
                const key = `${w.word} ${w.label}`, t = w.typed, raw = typed[w.word] || "", v = raw.trim();
                if (!t) return <React.Fragment key={key}>{say(w)}</React.Fragment>;
                return (
                  <Row key={key}>
                    <Input aria-label={t.label} placeholder={t.example} className="w-number" value={raw}
                      onChange={(e) => setTyped({ ...typed, [w.word]: e.target.value })} />
                    <div>{new RegExp(t.pattern).test(v) ? say(w, t.text.replace("{}", v))
                      : <Hint as="span" data-missing=""><Said text={t.missing} /></Hint>}</div>
                  </Row>
                );
              })}
            </div>
          </div>
        )}
      </Fold>
    </div>
  );
}

// --- the adoption preview: the watch's own pass on a copy of your ledger, read once the fold is open --------------------
type Pass = { asks: { total: number; by_rule: Record<string, { count: number; issues: string[] }> }; acts: Record<string, { rows: string[] }>;
  writes: Record<string, { refs: string[] }> } & Record<string, unknown>;
type AdoptionData = Kept & { at?: string; adopted_at?: string | null; waits?: boolean; control_issue?: string | null; now: Pass; adopted: Pass; shown: number; not_shown: string };
const KINDS = [["holds", "hold", "holds", ["command.hold"], []],
  ["lifts", "hold lifted", "holds lifted", ["command.lift"], []],
  ["closes", "close", "closes", ["timeout.close"], ["board.close_issue", "board.close_step"]],
  ["runs_ended", "run ended", "runs ended", ["timeout.end"], []],
  ["dispatches", "item given", "items given", [], ["board.assign"]],
  ["merges", "merge", "merges", [], ["git.merge"]],
  ["ships", "deploy", "deploys", [], ["git.deploy"]]] as const;
const keysOf = (ks: string[], shown: number) => { const once = [...new Set(ks)]; return once.slice(0, shown).join(", ") + (once.length > shown ? ` and ${once.length - shown} more` : ""); };

function standing(d: AdoptionData) {
  const on = `\`adopt\` on ${d.control_issue || "your control issue"}`;
  if (d.adopted_at) return `Adopted on ${when(d.adopted_at)}. Counts and time limits start there, so there is no first pass to preview.`;
  if (d.waits) return `Not adopted yet. Your connections.yml sets \`board.adopt\`, so the board's writes stay off until a person who holds \`release\` says ${on}.`;
  return `Not adopted. Your writes go on as connections.yml says. To adopt a ledger with history, set \`board.adopt: true\` there, then say ${on}.`;
}

// The adoption preview runs the watch's pass on a copy of the ledger (`/api/adoption`, never kept): its own read, its
// skeleton while the pass runs, then what it found, with its own Read again.
function Adoption() {
  const read = useRead<AdoptionData>("/api/adoption", {}, true);
  return (
    <Part name="adoption" read={read} hooks={{ "data-adoption": "" }} className="words-sec"
      shape={<div className="grid gap-stack roomy:grid-cols-2"><FactsSkeleton n={4} /><FactsSkeleton n={4} /></div>}>
      {(d) => {
        const said = <p className="m-0" data-adoption-standing=""><Said text={standing(d)} /></p>;
        const again = (
          <Row className="justify-end">
            <Button tone="ghost" data-adoption-read="" disabled={read.isFetching} onClick={() => void read.refetch()}>Read again</Button>
            {d.at ? <Hint as="span" data-as-of="">As of {clockOf(d.at)}.</Hint> : null}
          </Row>
        );
        if (d.adopted_at) return <>{said}{again}</>;
        return (
          <>
            {said}
            <Hint>The watch's own pass on your ledger, with every write to your board and your repositories kept, not sent. Nothing is recorded.</Hint>
            <div className="ad-passes grid min-w-0 gap-stack roomy:grid-cols-2">
              <AdPass k="now" title="As it would run now" sub="Judged on everything your ledger holds." p={d.now} shown={d.shown} />
              <AdPass k="adopted" title="Once adopted" sub="Counts and time limits start at the adoption." p={d.adopted} shown={d.shown} />
            </div>
            <Hint><Said text={d.not_shown} /></Hint>
            <Hint><Said text={`This page only shows the preview. To adopt, a person who holds \`release\` says \`adopt\` on ${d.control_issue || "your control issue"}.`} /></Hint>
            {again}
          </>
        );
      }}
    </Part>
  );
}

function AdPass({ k, title, sub, p, shown }: { k: string; title: string; sub: string; p: Pass; shown: number }) {
  const of = (rules: readonly string[], writes: readonly string[]) => [...rules.flatMap((r) => p.acts[r]?.rows || []), ...writes.flatMap((w) => p.writes[w]?.refs || [])];
  // a count, muted at 0, and what follows it
  const count = (c: number, one: string, many: string, after = "") => (
    <p className={cn("m-0", !c && "hint text-muted")}><span className={c ? STRONG : undefined}>{pluralOf(c, one, many)}</span>{after}</p>
  );
  const rules = Object.entries(p.asks.by_rule);
  return (
    <div className="ad-pass grid min-w-0 gap-gap" data-adoption-pass={k}>
      <div><p className="strong m-0 font-semibold">{title}</p><Hint>{sub}</Hint></div>
      <Rows className="health">
        <div className={`hrow p-card ${LINE}`} data-adoption-kind="asks" data-n={String(p.asks.total)}>
          <div className="off-t grid gap-inline">
            {count(p.asks.total, "ask", "asks")}
            {rules.length ? <ul className={ITEMS}>{rules.map(([rule, a]) => (
              <li key={rule} data-adoption-rule={rule}><Said text={`${rule ? `\`${rule}\`` : "Without a rule"}: ${a.count} (${keysOf(a.issues, shown)})`} /></li>))}</ul> : null}
          </div>
        </div>
        {KINDS.map(([kind, one, many, r, w]) => {
          const c = Number(p[kind] || 0), ks = of(r, w);
          return (
            <div key={kind} className={`hrow p-card ${LINE}`} data-adoption-kind={kind} data-n={String(c)}>
              {count(c, one, many, ks.length ? ` (${keysOf(ks, shown)})` : "")}
            </div>
          );
        })}
      </Rows>
    </div>
  );
}

// --- the words of the last two weeks, from this page and the board, newest first --------------------------------------
function WordsTrail({ read }: { read: ReturnType<typeof useWords> }) {
  return (
    <Part name="said" read={read} hooks={{ "data-words": "" }} className="words-sec" shape={ROWS_SHAPE}>
      {(d) => (
        <>
          <Row className="words-h justify-between"><Hint>From this page and from the board, newest first.</Hint>
            <Button tone="ghost" data-words-read="" onClick={() => void read.refetch()}>Read again</Button></Row>
          <div className="words-sec grid min-w-0 gap-gap" data-words-list="">
            {d.words.length ? <Rows className="words-list">{d.words.map((w) => <SaidRow key={w.id} w={w} />)}</Rows>
              : <Hint>No words in the last 2 weeks.</Hint>}
          </div>
        </>
      )}
    </Part>
  );
}

// --- the column beside the sections -------------------------------------------------------------------------------------
const ROW = `hrow flex min-w-0 flex-wrap items-baseline justify-between gap-x-gap gap-y-inline px-card py-gap ${LINE}`;

// Your words: go, ship, hold and release, each with what waits for it ("Nothing held" at 0) and what it means in its
// tooltip, not a line under it; each opens the Inbox.
function YourWords({ d }: { d: Data }) {
  const rights = useRights();
  const { session } = useSession();
  const mine = (w: { word: string }) => rights.may(rights.rightOf(w.word));
  const order = ["go", "ship", "hold", "release"];
  const words = [...d.words].sort((a, b) => order.indexOf(a.word) - order.indexOf(b.word));
  const readOnly = session?.person && !d.words.some(mine) ? (() => {
    const by = new Map<string, string[]>();
    for (const w of d.words) {
      const right = rights.rightOf(w.word), r = right ? session.rights?.[right] : null;
      const key = andList(r?.who || []);
      if (key) by.set(key, [...(by.get(key) || []), w.word]);
    }
    const named = [...by].map(([people, ws]) => `${people} may say ${andList(ws)}`);
    return `You hold no right in people.yml, so your words are read only.${named.length ? ` ${named.join("; ")}.` : ""}`;
  })() : null;
  return (
    <Titled title="Your words">
      <Rows className="ov-words">
        {words.map((w) => (
          <LinkCard key={w.word} to="/inbox" className={cn("wordb rounded-none px-card py-gap", LINE, !mine(w) && "wordb-off")}
            quiet={!mine(w)} data-word-card={w.word} data-may={String(mine(w))} title={[w.means, w.why?.replace(/`/g, "")].filter(Boolean).join(". ")}>
            <span className="wordb-h flex items-baseline justify-between gap-gap">
              <span className="wordb-w font-code text-code font-semibold">{w.word}</span>
              <span className={cn("wordb-n text-small", !w.n && "text-muted")} data-n={String(w.n)}><Said text={w.count} /></span>
            </span>
          </LinkCard>
        ))}
      </Rows>
      {readOnly ? <Hint data-words-read-only="">{readOnly}</Hint> : null}
      {d.watch?.state === "watch" ? <Hint data-words-watch="">In the watch week your words are recorded; nothing is posted.</Hint> : null}
    </Titled>
  );
}

// Healing, last 7 days (STK-4545): only what is above 0, the heals and how many held, the time to heal (once a heal
// held), what went on and the repeats filed, then each finding a heal is working on or that went on, opening its own
// page; with nothing of these, one line says nothing needed healing. What is open and not healing is a card of What is
// off.
function Healing({ s }: { s: NonNullable<Data["system"]> }) {
  const acting = s.open.filter((f) => f.state !== "open");
  const line = (key: string, label: string, value: string, rule?: Rule) => (
    <div className={ROW} data-system-n={key}><span className="text-small">{label}</span>
      <span className="inline-flex items-center gap-inline text-small font-semibold">{value}<RuleTip rule={rule} /></span></div>
  );
  const quiet = !s.heals && !s.escalations && !s.repeats && !acting.length;
  return (
    <Titled title={`Healing, last ${s.days} days`} data-system="">
      <Rows className="health">
        {quiet ? <div className={ROW} data-system-n="none"><Hint as="span">{`Nothing needed healing in the last ${s.days} days.`}</Hint></div> : null}
        {s.heals ? line("heals", "Heals", `${s.heals}${s.held ? `, ${s.held} held` : ""}`, s.rules.heals) : null}
        {s.heals && s.time_to_heal !== null ? line("time", "Time to heal", minutes(s.time_to_heal)) : null}
        {s.escalations ? line("went-on", "Went on", String(s.escalations), s.rules.escalations) : null}
        {s.repeats ? line("repeats", "Repeats filed", `${s.repeats}${s.repeats_open ? `, ${s.repeats_open} open` : ""}`, s.rules.repeats) : null}
        {acting.length ? (
          <FirstRows rows={acting} first={3} noun="findings">
            {(shown, more) => (
              <>
                {shown.map((f) => {
                  const [words, tone] = STATES[f.state] || [f.state, "neutral" as Tone];
                  return (
                    <div key={f.key} className={ROW} data-finding={f.key}>
                      <AppLink to={findingPath(f.key)} className="min-w-0 text-small"><code className="font-code text-code">{f.kind}</code>{f.subject ? ` on ${subjectOf(f.subject)}` : ""}</AppLink>
                      <span className="inline-flex items-center gap-inline"><Badge tone={tone}>{words}</Badge><Hint as="span">since {whenShort(f.since)}</Hint></span>
                    </div>
                  );
                })}
                {more ? <div className="px-card py-gap">{more}</div> : null}
              </>
            )}
          </FirstRows>
        ) : null}
      </Rows>
    </Titled>
  );
}

// Running without a person, last 7 days (STK-5768, outcome 8): the five numbers as `mand report` names them, each with
// its target in lifecycle.yml `repeats.targets` and whether the 7 days met it (a share as how many of how many, as the
// report says it), then the days in a row every target was met. Flows > Heals has each heal's own.
const UPKEEP = [["escapes", "Escape lines a day"], ["reopened", "Repeat requests opened again"], ["heals_held", "Heals that hold"],
  ["person_fixes", "Fixes by hand by a person"], ["owner_answers", "The owner's answers a day"]] as const;
function RunsAlone({ u }: { u: Upkeep }) {
  const w = u.week;
  const value: Record<string, string> = { escapes: String(w.escapes), reopened: `${w.reopened} of ${w.filed}`,
    heals_held: `${w.heals.held} of ${w.heals.held + w.heals.back}`, person_fixes: String(w.person_fixes), owner_answers: String(w.owner_answers) };
  const bound = (k: string, t: Upkeep["targets"][string]) => {
    const v = t.at_most ?? t.at_least ?? 0;
    return `${t.at_most !== undefined ? "at most" : "at least"} ${k === "reopened" || k === "heals_held" ? `${Math.round(v * 100)}%` : v}`;
  };
  return (
    <Titled title="Running without a person, last 7 days" data-upkeep="">
      <Rows className="health">
        {UPKEEP.map(([k, label]) => {
          const t = u.targets[k];
          return (
            <div key={k} className={ROW} data-upkeep-n={k}>
              <span className="grid min-w-0 flex-1 text-small">{label}
                <Hint as="span" data-upkeep-target="">{t ? `Target ${bound(k, t)}${k === "heals_held" ? " for each heal" : ""}, ${t.met}` : "No target"}</Hint></span>
              <span className={cn("shrink-0 whitespace-nowrap text-small font-semibold", t && t.met !== "met" && "text-warning")}>{value[k]}</span>
            </div>
          );
        })}
      </Rows>
      <Hint data-upkeep-met="">{u.met === "met" ? `Every target met ${pluralOf(u.days_met, "day", "days")} in a row.` : "Not every target is met over the last 7 days."}</Hint>
      <AppLink to="/flows/heals" className="text-small" data-upkeep-heals="">Each heal and how often it held</AppLink>
    </Titled>
  );
}

// Idle while work waited, today: each agent's minutes idle while work waited for it, an agent with none left out (the
// owner's look of 2026-12-07: "Agents today" read as all the idle time, and Planner's 0 min as a count), and what a
// person set that held one (core/idle.py).
function AgentsToday({ idle }: { idle: Data["idle"] }) {
  const all = idle?.agents || [];
  const agents = all.filter((a) => a.idle > 0);
  const held = all.flatMap((a) => a.held.map((h) => `${a.role} ${minutes(h.min)} by ${h.says}`));
  return (
    <Titled title="Idle while work waited, today" data-agents-today="">
      <Rows>
        {agents.length ? agents.map((a) => (
          <div key={a.agent} className={ROW} data-idle-agent={a.role}>
            <span className="text-small">{a.role}</span>
            <span className="text-small font-semibold text-warning">{minutes(a.idle)}</span>
          </div>
        )) : <div className={ROW}><Hint as="span">No agent sat idle while work waited.</Hint></div>}
      </Rows>
      {held.length ? <Hint data-idle-held=""><Said text={`Held by what a person set, today: ${held.join("; ")}.`} /></Hint> : null}
    </Titled>
  );
}
