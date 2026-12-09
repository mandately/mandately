// Now > Overview (STK-3709; STK-5114, its design canvas, the owner's looks of 2026-12-06 and 12-07), on the kit: is
// everything all right? No lead: the header holds the question, and on its right one "As of" with Read again. One status
// card answers it: what is off, or that nothing needs you, with the Inbox one press away. The three
// numbers under it, each a tile with this week, the change from last week and the baseline (one card of rows on a
// phone). While the watch week stands, its parts sit between the two: your first week, what the rules would have asked,
// how do you ship. Then five tabs of cards, kept in the address (`?tab=`): What is off (one feed card per subject, the
// Inbox's card, the most urgent first), Where work sits (the path and the time in each state, this week beside last),
// Controls (unfolded, in four groups, each row opening to its words), Said, 2 weeks and Adoption; with no tab named it
// opens on What is off while something is off, else on Where work sits, and a tab shows a count only above 0. Beside
// the tabs, wrapping under them on a narrow screen, a short column: your words (what each means in its tooltip),
// healing in the last 7 days (only what is above 0), agents today and where the detail lives (a row per link). Each control says what it changes before you change it, and is a person's word kept on the
// ledger (kit/word.tsx). Everything comes from /api/overview (cli/overview.py, core/overview_reads.py), /api/adoption
// and /api/words, read as of the time each says; mand admin with no stack says it is not read.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { Button, Input, NativeSelect } from "@/kit/controls";
import { MakeControl } from "@/kit/control";
import { FeedCard, FeedDue, RuleTip } from "@/kit/feed-card";
import { FirstRows } from "@/kit/first-rows";
import { Metric, Metrics, SplitBar } from "@/kit/figures";
import { AppLink, LinkButton, useGo } from "@/kit/link";
import { LinkCard } from "@/kit/link-card";
import { LinksOut } from "@/kit/links-out";
import { PageTabsOf, ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Card, Hint, IssueRef, Label, NotRead, Row, RuleRef, Said, Status, Table, type Rule, type Tone } from "@/kit/parts";
import { FilePr, PrOpened, type Opened } from "@/kit/pull-request";
import { SaidRow, useWords } from "@/kit/said";
import { Word } from "@/kit/word";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { findingPath, minutes, STATES, subjectOf, type Finding } from "@/lib/findings";
import { useRead } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { ago, clockOf, orList, pluralOf, when, whenShort } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Joined = { kind: string; cls?: string; line: string; items?: string[]; rule?: Rule };
type OffRow = Joined & { how?: string; where?: string; label?: string; since?: string | null; issue?: string | null;
  title?: string | null; state?: string | null; subjects?: string[]; joined?: Joined[];
  normal?: string; next?: string; next_rule?: Rule | null; repeat?: string | null };
// A word whose value the person types (`pause until 18:00`, `pot agents 300/20`): offered once the value matches.
type Typed = { label: string; example: string; pattern: string; text: string; missing: string };
type Lever = { key: string; name: string; value: string; rule?: Rule; from?: Rule; effect: string; words: { word: string; label: string; does: string; typed?: Typed }[];
  role?: string; n?: number; most?: number; will?: string; does?: string; levels?: { level: string; label: string; word: string; does: string }[];
  pick?: { label: string; none: string } };
type PathStep = { state: string; n: number; late?: number; rule: Rule; median_h?: number | null; median_last_h?: number | null };
type Data = Kept & {
  at?: string;
  headline?: { key: string; title: string; sub: string; tone?: string; by?: string; at?: string; n?: number; inbox?: number | null } | null;
  inbox?: number | null;
  watch?: { state: string; week?: number; day?: number; at?: string | null } | null;
  baseline: { recorded: boolean; weeks?: number };
  setup?: { fixes?: { key: string; label: string; fix?: string; command?: string }[]; missing?: number; unread?: boolean; at: string | null; head: string } | null;
  asked?: { rule?: Rule; rows: { kind: string; label: string; line: string; where: string; action: string }[] } | null;
  off: { rows: OffRow[]; clear?: string | null; moving: string; clears?: string };
  failed: { id: string; head: string; why?: string | null; issue: string; words: { word: string; label: string; does: string; text: string; primary?: boolean }[] }[];
  words: { word: string; n: number; says: string; count: string; means: string; why?: string | null; rule?: Rule }[];
  path: PathStep[]; builds?: PathStep[] | null;
  numbers: { key: string; label: string; value: number | null; text: string; sub: string; line?: string; last?: string | null;
    change?: string | null; base?: string | null; rule?: Rule }[];
  ship_question?: { says: string; now: string | null; options: { value: string; label: string; now?: boolean }[] } | null;
  levers: { issue?: string | null; missing?: string; summary?: string; rows: Lever[]; own_words?: string | null };
  links?: Record<string, string>;
  system?: { states: Record<string, number>; open: Finding[]; more: number; heals: number; held: number; time_to_heal: number | null;
    days: number; escalations: number; repeats: number; repeats_open: number; rules: Record<"states" | "heals" | "escalations" | "repeats", Rule> };
  idle?: { day: string; agents: { agent: string; role: string; idle: number; held: { reason: string; says: string; min: number }[] }[] };
};

const FILLS = [["Inbox", "Empty all week: nothing is asked while your rules only watch."],
  ["Projects", "Each board project with an outcome list in its description."],
  ["Work", "Every request, change and ship the watch reads."],
  ["Reports", "Your baseline, then your first week beside it once the week ends."]];
const SHIP_TITLE: Record<string, string> = { deployments: "Count a GitHub deployment to production as a ship", releases: "Count a GitHub release as a ship",
  workflow: "Count a run of the deploy workflow as a ship", none: "Count no ship: we ship from somewhere else" };

const TABS = ["off", "sits", "controls", "said", "adoption"] as const;
type Tab = typeof TABS[number];
const NAMES: Record<Tab, string> = { off: "What is off", sits: "Where work sits", controls: "Controls", said: "Said, 2 weeks", adoption: "Adoption" };

export default function Overview(_: ScreenProps) {
  return (
    <ReadScreen<Data> route="/api/overview" kicker="Overview" title="Is everything all right?"
      notRead={<><NotRead card /><LinksOut /></>} hook="overview" className="ov" again="ov-read" head skeleton={8}>
      {(d, read) => (
        // two columns from the top, as the canvas's Main board: the status card, the numbers and the tabs on the left,
        // the column at a glance beside them; each wraps by its own width, so a phone reads them in that order
        <div className="ov-body flex min-w-0 flex-wrap items-start gap-card">
          <div className="ov-main grid min-w-0 flex-[999_1_var(--container-dialog)] gap-card">
            <StatusCard d={d} />
            <FirstWeek d={d} />
            {d.asked ? <Asked a={d.asked} /> : null}
            {d.ship_question ? <ShipQuestion q={d.ship_question} /> : null}
            <Numbers d={d} />
            <OverviewTabs d={d} onMade={() => void read.refetch()} />
          </div>
          <aside className="ov-side grid min-w-0 flex-[1_1_var(--container-tile)] gap-card" aria-label="At a glance">
            <YourWords d={d} />
            {d.system ? <Healing s={d.system} /> : null}
            <AgentsToday idle={d.idle} />
            <LinksOut detail={d.links} />
          </aside>
        </div>
      )}
    </ReadScreen>
  );
}

const TONE_OF: Record<string, Tone> = { ok: "ok", warn: "warn", bad: "bad" };

// The status card: a warn mark and what is off, or a check and that nothing needs you; Open the Inbox with its count,
// left out when nothing is off and the Inbox is empty (core/overview_reads.py `headline`).
function StatusCard({ d }: { d: Data }) {
  const hl = d.headline;
  if (!hl) return null;
  const sub = hl.key === "hold" && hl.by ? `${hl.by} said hold at ${clockOf(hl.at || "")}. ${hl.sub}` : hl.sub;
  const tone = TONE_OF[hl.tone || ""] || "neutral";
  const inbox = "inbox" in hl;
  return (
    <section className={cn("ov-hero flex min-w-0 flex-wrap items-start gap-stack rounded-card border border-solid bg-card p-card wide:p-card-wide",
      hl.tone, tone === "bad" ? "border-danger" : tone === "warn" ? "border-warning" : tone === "ok" ? "border-accent" : "border-border")}
      data-headline={hl.key} aria-label="Is everything all right?">
      <Mark tone={tone} />
      <div className="ov-hero-t grid min-w-0 flex-[1_1_var(--container-tile)] gap-inline">
        <h2 className="ov-hero-h m-0 text-heading" data-headline-title=""><Said text={hl.title} /></h2>
        {sub ? <Hint small={false} data-headline-sub=""><Said text={sub} /></Hint> : null}
      </div>
      {inbox ? (
        <LinkButton to="/inbox" tone="primary" data-headline-inbox={hl.inbox === null || hl.inbox === undefined ? "" : String(hl.inbox)}>
          Open the Inbox{hl.inbox ? <span className="count" data-inbox-n="">{` ${hl.inbox}`}</span> : null}
        </LinkButton>
      ) : null}
    </section>
  );
}

// The status card's mark: a warning for something off or a hold, a check for nothing off, a dot for the rest; one line
// of the heading high, as tall as its title.
function Mark({ tone }: { tone: Tone }) {
  const cls = cn("ov-mark size-[1lh] shrink-0 text-heading", tone === "bad" ? "text-danger" : tone === "warn" ? "text-warning" : "text-accent");
  if (tone === "warn" || tone === "bad") {
    return (
      <svg viewBox="0 0 16 16" aria-hidden="true" className={cn(cls, "fill-none stroke-current")} data-mark="warn">
        <path d="M8 1.8 15 14H1z" strokeWidth="1.4" strokeLinejoin="round" /><path d="M8 6.2v3.6" strokeWidth="1.4" strokeLinecap="round" />
        <circle cx="8" cy="11.9" r=".7" className="fill-current" strokeWidth="0" />
      </svg>
    );
  }
  if (tone === "ok") {
    return (
      <svg viewBox="0 0 16 16" aria-hidden="true" className={cn(cls, "fill-none stroke-current")} data-mark="check">
        <circle cx="8" cy="8" r="6.6" strokeWidth="1.4" /><path d="m5 8.2 2 2 4-4.4" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  return <span aria-hidden="true" className={cn(cls, "rounded-full bg-accent")} data-mark="" />;
}

// The three numbers, a tile each: this week, the change from last week and the baseline; on a phone one card of rows.
// Their "as of" is the page's, in the header.
function Numbers({ d }: { d: Data }) {
  return (
    <section className="ov-sec grid min-w-0 gap-gap" aria-label="The three numbers">
      <Metrics className="max-wide:gap-0 max-wide:rounded-card max-wide:border max-wide:border-solid max-wide:border-border max-wide:bg-card">
        {d.numbers.map((n) => (
          <Metric key={n.key} data-number={n.key} label={<>{n.label} <RuleTip rule={n.rule} /></>} value={n.text} none={n.value === null} sub={n.line ? <Said text={n.line} /> : undefined}
            className="max-wide:rounded-none max-wide:border-x-0 max-wide:border-t-0 max-wide:bg-transparent max-wide:last:border-b-0">
            <span className="mvs text-small text-muted" data-number-change="">
              {n.change || (n.last ? `Last week ${n.last}` : "Last week not measured")}
            </span>
            {n.base ? <span className="mvs text-small text-muted" data-number-base="">Baseline {n.base}</span> : null}
          </Metric>
        ))}
      </Metrics>
      {d.baseline.recorded ? null : <Hint data-baseline=""><Said text="No baseline yet. The schedule measures your history on its next run, or run `mand baseline` now." /></Hint>}
    </section>
  );
}

// The five tabs, kept in the address; with none named, What is off while something is off, else Where work sits.
function OverviewTabs({ d, onMade }: { d: Data; onMade: () => void }) {
  const [param, setParam] = useSearchParam("tab");
  const said = useWords();
  const off = offCount(d);
  const first: Tab = off ? "off" : "sits";
  const tab: Tab = (TABS as readonly string[]).includes(param || "") ? param as Tab : first;
  const ws = said.data?.words;
  const counts: Partial<Record<Tab, number>> = { off, said: ws?.length };
  const tabs = TABS.map((t) => ({ value: t, label: NAMES[t], count: counts[t] ? counts[t] : undefined }));
  return (
    <section className="ov-tabs grid min-w-0" aria-label="Overview's tabs">
      <PageTabsOf label="Overview" tabs={tabs} tab={tab} onTab={(v) => setParam(v === first ? null : v)} wrap>
        {(t) => t === "off" ? <WhatIsOff d={d} openControls={() => setParam("controls")} />
          : t === "sits" ? <WhereWorkSits d={d} />
          : t === "controls" ? <Controls lv={d.levers} onMade={onMade} />
          : t === "said" ? <WordsTrail read={said} />
          : <Adoption />}
      </PageTabsOf>
    </section>
  );
}

// How many cards What is off draws: the ships that failed, the setup check's line and one card per subject.
function offCount(d: Data) {
  return d.failed.length + (setupShown(d) ? 1 : 0) + d.off.rows.length;
}
function setupShown(d: Data) {
  const s = d.setup, hl = d.headline || { key: "" };
  return !!(s && (s.missing || s.unread || (s.at === null && hl.key === "first")));
}

// What is off: a ship that failed, the setup check when it needs a look, then one card per subject, the most urgent first
// (core/overview_reads.py `joined`); with nothing off, one card saying so and when the last pass ran.
function WhatIsOff({ d, openControls }: { d: Data; openControls: () => void }) {
  const setup = setupShown(d) && d.setup ? <SetupCard s={d.setup} /> : null;
  if (!offCount(d)) {
    const at = d.watch?.at;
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
      {d.failed.map((f) => <ShipCard key={f.id} f={f} />)}
      {setup}
      {d.off.rows.map((r) => <OffCard key={`${r.kind} ${(r.subjects || []).join(" ")}`} r={r} d={d} openControls={openControls} />)}
    </div>
  );
}

// A finding's line, split at its label: the kind in words, then what it says.
const split = (line: string, kind: string) => {
  const i = line.indexOf(": ");
  return i > 0 ? [line.slice(0, i), line.slice(i + 2)] : [kind, line];
};

// What a finding says after its label, as a card's parts: its count left out (the box lists what it names), the one
// unit it names in brackets as the box's line, then its first sentence for the title and the rest under it.
function sayings(says: string): { lead: string; rest: string; unit: string | null } {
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

// One subject, one card: the Inbox's feed card (kit/feed-card.tsx) with the canvas's slots. Its kind and key, its state
// and age; its title (the issue's, where it is about one issue); what is happening and what comes next; the detail box,
// each unit it names and each finding that joined it; what clears it; its action; why, its normal time, with its rule
// behind the info mark. Amber for late work and a seat at its limit, red only for what broke.
function OffCard({ r, d, openControls }: { r: OffRow; d: Data; openControls: () => void }) {
  const [kind, says] = split(r.line, r.kind);
  const said = sayings(says);
  const items = r.items?.length ? r.items : said.unit ? [said.unit] : [], joined = r.joined || [];
  const title = r.title || said.lead || kind;
  const body = [r.title ? said.lead : "", said.rest].filter(Boolean).join(" ");
  return (
    <FeedCard tag={kind} tone={r.cls === "bad" ? "bad" : "warn"} label={`${kind}${r.issue ? ` ${r.issue}` : ""}`}
      hooks={{ "data-off": r.kind, "data-tone": r.cls === "bad" ? "bad" : "warn", "data-joined": joined.length ? joined.map((j) => j.kind).join(" ") : undefined }}
      head={r.issue ? <IssueRef issue={r.issue} className="text-small font-semibold" /> : null}
      aside={<>
        {r.state ? <Hint as="span" data-off-state="">{r.state.replace(/_/g, " ")}</Hint> : null}
        {r.since ? <Hint as="span" data-age="">{`since ${ago(r.since).replace(/ ago$/, "")}`}</Hint> : null}
      </>}
      title={<Said text={title} />}
      box={items.length || joined.length ? (
        <>
          {items.length ? <ul className="off-items m-0 grid gap-px pl-card text-small" data-off-items="">{items.map((x, k) => <li key={k}><Said text={x} /></li>)}</ul> : null}
          {joined.map((j) => {
            const [jk, js] = split(j.line, j.kind);
            return (
              <div key={j.kind} className="off-joined grid min-w-0 gap-inline" data-off-join={j.kind}>
                <p className="m-0 min-w-0 text-small"><Badge tone={j.cls === "bad" ? "bad" : "warn"}>{jk}</Badge> <Said text={js} /> <RuleTip rule={j.rule} /></p>
                {(j.items || []).length ? <ul className="off-items m-0 grid gap-px pl-card text-small">{j.items!.map((x, k) => <li key={k}><Said text={x} /></li>)}</ul> : null}
              </div>
            );
          })}
        </>
      ) : null}
      due={<FeedDue data-off-clears="">{d.off.clears || ""}</FeedDue>}
      acts={<Cleared r={r} d={d} openControls={openControls} />}
      why={<span className="need-rules flex min-w-0 items-center gap-inline">
        {r.normal ? <Hint as="span" className="need-r min-w-0 text-right" data-off-normal=""><Said text={r.normal} /></Hint> : null}
        <RuleTip rule={r.rule} />
      </span>}>
      {body ? <p className="need-x m-0"><Said text={body} /></p> : null}
      {/* what comes next (STK-5011): cli/overview.py `history` */}
      {r.next ? <p className="need-s m-0 text-small text-muted" data-off-next=""><Said text={r.next} /> <RuleTip rule={r.next_rule} /></p> : null}
      {r.repeat ? <p className="need-s m-0 text-small text-muted" data-off-repeat="">Its repeat request is open: <IssueRef issue={r.repeat} /></p> : null}
    </FeedCard>
  );
}

// The setup check, when it needs a look: what it could not read, as a card of What is off.
function SetupCard({ s }: { s: NonNullable<Data["setup"]> }) {
  const go = useGo();
  const i = s.head.indexOf(": ");
  const said = i > 0 ? `${s.head.slice(i + 2)}, checked ${ago(s.at || "")}` : "run it on Integrations, or `mand ready` on your server";
  const state = s.at === null ? "none" : s.missing ? "fix" : s.unread ? "unread" : "ok";
  return (
    <FeedCard tag="The setup check" tone={state === "fix" ? "bad" : "warn"} label="The setup check" hooks={{ "data-off": "setup_check", "data-state": state }}
      title={<Said text={`${said.charAt(0).toUpperCase()}${said.slice(1)}`} />} acts={<Button tone="ghost" onClick={() => go("area:integrations")}>Integrations</Button>} />
  );
}

function ShipCard({ f }: { f: Data["failed"][number] }) {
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
function WhereWorkSits({ d }: { d: Data }) {
  const hours = (h?: number | null) => (h === null || h === undefined ? "Not measured" : `${h} h`);
  const parts = (list: PathStep[], kind: string) => list.map((s) => ({ key: s.state, label: s.state.replace(/_/g, " "), n: s.n,
    warn: s.late || 0, warns: "late", hooks: { "data-path-state": s.state, "data-late": String(s.late || 0), "data-path": kind } }));
  const rows = d.path.filter((s) => s.n || s.late || (s.median_h ?? null) !== null || (s.median_last_h ?? null) !== null);
  return (
    <div className="ov-sits grid min-w-0 gap-card" data-sits="">
      <SplitBar label="Where open work sits" empty="Nothing is open." parts={parts(d.path, "request")} />
      {d.builds ? <><Label>Builds</Label><SplitBar label="Where open builds sit" empty="No build is open." parts={parts(d.builds, "build")} /></> : null}
      {rows.length ? (
        <Table caption="Each state's open work and time there" head={["State", "Open now", "Late", "Median, this week", "Median, last week"]}>
          {rows.map((s) => (
            <tr key={s.state} data-sits-state={s.state}>
              <td>{s.state.replace(/_/g, " ")}</td><td data-sits-n="">{String(s.n)}</td>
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
}

// What a row of What is off offers: its issue's page, a screen, the word that clears it, the controls here, or a link out.
function Cleared({ r, d, openControls }: { r: OffRow; d: Data; openControls: () => void }) {
  const go = useGo();
  const rights = useRights();
  const links = useSession().session?.links || {};
  if (r.how === "issue") return <Button tone="ghost" data-issue={r.where} onClick={() => go(`/issues/${encodeURIComponent(r.where || "")}`)}>{r.label}</Button>;
  if (r.how === "view") return <Button tone="ghost" onClick={() => go(r.where || "")}>{r.label}</Button>;
  if (r.how === "word") {
    const issue = d.levers.issue || undefined;
    return <Word word={r.where || ""} label={r.label} target={issue} issue={issue} text={r.where} primary right={rights.rightOf(r.where || "")}
      does="Agents get new items again." keep="overview off" />;
  }
  if (r.how === "here") return <a className="hint text-small" href="#controls" onClick={(e) => { e.preventDefault(); openControls(); }}>{r.label}</a>;
  const href = links[r.where || ""];
  return href ? <a className="hint text-small" href={href} target="_blank" rel="noopener noreferrer">{r.label}</a> : <Hint as="span">{r.label}</Hint>;
}

// The first run: your first week, while the watch week stands.
function FirstWeek({ d }: { d: Data }) {
  const go = useGo();
  const w = d.watch || { state: "" };
  if (w.state !== "watch") return null;
  const week = w.week || 7, day = w.day || 1, base = d.baseline || { recorded: false };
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
            <span className="strong font-semibold">{t}</span><Hint as="span">{sub}</Hint>
          </li>
        ))}
      </ol>
      <Card className="fw-fills">
        <Fold id="overview-fills" title="What fills each area" sub="What Inbox, Projects, Work and Reports show in your first week.">
          {() => FILLS.map(([a, t]) => <div key={a} className="hrow flex flex-wrap gap-gap" data-fills={a}><span className="strong font-semibold">{a}</span><Hint as="span" small={false}>{t}</Hint></div>)}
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
      <Card className="health gap-0 p-0 wide:p-0">
        {a.rows.map((r) => (
          <div key={r.kind} className="hrow flex min-w-0 flex-wrap items-center justify-between gap-gap border-0 border-b border-solid border-border p-card last:border-b-0" data-asked-row={r.kind}>
            <p className="m-0 min-w-0 flex-1 basis-tile"><Badge>{r.label}</Badge> <Said text={r.line} /></p>
            <Button tone="ghost" onClick={() => go(r.where)}>{r.action}</Button>
          </div>
        ))}
      </Card>
    </section>
  );
}

// How do you ship: each answer opens a one-line pull request to connections.yml (git `deploys`); the owner's go merges
// it. The answer the rules give now is off.
async function shipEntry(value: string) {
  const f = await api<{ hash: string | null; summary?: { doc?: Record<string, unknown> } }>("/api/file?path=connections.yml");
  const git = (f.summary?.doc && typeof f.summary.doc.git === "object" ? f.summary.doc.git : {}) as Record<string, unknown>;
  const ops: Record<string, unknown>[] = [{ op: "deploys" in git ? "set" : "put", key: ["git", "deploys"], value }];
  if (value !== "workflow" && "workflows" in git) ops.push({ op: "remove", key: ["git", "workflows"] });     // read with workflow only
  return { path: "connections.yml", hash: f.hash, ops };
}

function ShipQuestion({ q }: { q: NonNullable<Data["ship_question"]> }) {
  const [opened, setOpened] = React.useState<Opened | null>(null);
  return (
    <section className="qcard grid min-w-0 gap-gap rounded-card border border-solid border-accent bg-card p-card" data-ship-question="" aria-label="A question, so a number can be measured">
      <p className="m-0"><span className="strong font-semibold">How do you ship? </span>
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

function Controls({ lv, onMade }: { lv: Data["levers"]; onMade: () => void }) {
  if (!lv.issue) {
    return <Card id="controls" data-controls=""><Hint data-no-control="">{lv.missing ? <Said text={lv.missing} /> : null}</Hint><MakeControl onMade={onMade} /></Card>;
  }
  const placed = new Set<string>();
  return (
    <div className="words-sec grid min-w-0 gap-card" id="controls" data-controls="">
      <Hint>Each word is kept on the ledger as you, and Mandately records it on your control issue, {lv.issue}, on its next pass. Nothing is posted on your board.</Hint>
      {GROUPS.map(([name, holds]) => {
        const rows = lv.rows.filter((c) => holds(c.key));
        rows.forEach((c) => placed.add(c.key));
        return rows.length ? (
          <section key={name} className="ctl-group grid min-w-0 gap-gap" aria-label={name} data-control-group={name}>
            <h2 className="m-0 text-subheading">{name}</h2>
            <Card className="ctls gap-0 p-0 wide:p-0">{rows.map((c) => <ControlRow key={c.key} c={c} issue={lv.issue!} />)}</Card>
          </section>
        ) : null;
      })}
      {lv.rows.some((c) => !placed.has(c.key)) ? (
        <Card className="ctls gap-0 p-0 wide:p-0">{lv.rows.filter((c) => !placed.has(c.key)).map((c) => <ControlRow key={c.key} c={c} issue={lv.issue!} />)}</Card>
      ) : null}
      {lv.own_words ? <Hint><Said text={lv.own_words} /></Hint> : null}
    </div>
  );
}

const items = (n: number) => `${n} ${n === 1 ? "item" : "items"}`;

function ControlRow({ c, issue }: { c: Lever; issue: string }) {
  const [k, setK] = React.useState(c.n ?? 0);
  const [level, setLevel] = React.useState("");
  const [typed, setTyped] = React.useState<Record<string, string>>({});
  const say = (w: { word: string; label?: string; does?: string }, text?: string, does?: string, label?: string) => (
    <Word key={text || w.word} word={text || w.word} label={label || w.label} target={issue} does={does || w.does} issue={issue} text={text || w.word} keep={`overview ${c.key}`} />
  );
  const effect = c.role !== undefined && k !== c.n ? (c.will || "").replace("{items}", items(k)) : c.effect;
  const pick = c.levels?.find((l) => l.level === level);
  return (
    <div className="ctl grid min-w-0 border-0 border-b border-solid border-border p-card last:border-b-0" data-control={c.key}>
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
                    <Button tone="quiet" aria-label={`One more for ${c.role}`} disabled={k >= (c.most ?? 0)} onClick={() => setK(Math.min(c.most ?? 0, k + 1))}>+</Button>
                  </span>
                  {k === c.n ? null : say({ word: "capacity" }, `capacity ${c.role} ${k}`, (c.does || "").replace("{items}", items(k)), "Save")}
                </Row>
              ) : c.levels ? (
                <Row>
                  <NativeSelect aria-label={c.pick?.label || `${c.name}: the level`} value={level} onChange={(e) => setLevel(e.target.value)}
                    options={[["", c.pick?.none || "Choose a level"], ...c.levels.map((l) => [l.level, l.label] as const)]} />
                  {pick ? say(pick, pick.word, pick.does, "Set") : null}
                </Row>
              ) : null}
              {c.words.map((w) => {
                if (!w.typed) return <React.Fragment key={`${w.word} ${w.label}`}>{say(w)}</React.Fragment>;
                const t = w.typed, v = (typed[w.word] || "").trim();
                return (
                  <Row key={`${w.word} ${w.label}`}>
                    <Input aria-label={t.label} placeholder={t.example} className="w-number" value={typed[w.word] || ""}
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
type AdoptionData = { at?: string; adopted_at?: string | null; waits?: boolean; control_issue?: string | null; now: Pass; adopted: Pass; shown: number; not_shown: string; reading?: boolean };
const KINDS: [string, string, string, string[], string[]][] = [["holds", "hold", "holds", ["command.hold"], []],
  ["lifts", "hold lifted", "holds lifted", ["command.lift"], []],
  ["closes", "close", "closes", ["timeout.close"], ["board.close_issue", "board.close_step"]],
  ["runs_ended", "run ended", "runs ended", ["timeout.end"], []],
  ["dispatches", "item given", "items given", [], ["board.assign"]],
  ["merges", "merge", "merges", [], ["git.merge"]],
  ["ships", "deploy", "deploys", [], ["git.deploy"]]];
const keysOf = (ks: string[], shown: number) => { const once = [...new Set(ks)]; return once.slice(0, shown).join(", ") + (once.length > shown ? ` and ${once.length - shown} more` : ""); };

function standing(d: AdoptionData) {
  const on = `\`adopt\` on ${d.control_issue || "your control issue"}`;
  if (d.adopted_at) return { line: `Adopted on ${when(d.adopted_at)}`, says: `Adopted on ${when(d.adopted_at)}. Counts and time limits start there, so there is no first pass to preview.` };
  if (d.waits) return { line: "Not adopted yet: the board's writes wait for `adopt`",
    says: `Not adopted yet. Your connections.yml sets \`board.adopt\`, so the board's writes stay off until a person who holds \`release\` says ${on}.` };
  return { line: "Not adopted: your writes go on as connections.yml says",
    says: `Not adopted. Your writes go on as connections.yml says. To adopt a ledger with history, set \`board.adopt: true\` there, then say ${on}.` };
}

function Adoption() {
  const read = useRead<AdoptionData>("/api/adoption", {}, true);
  return <div className="words-sec grid min-w-0 gap-stack" data-adoption=""><AdoptionBody read={read} /></div>;
}

function AdoptionBody({ read }: { read: ReturnType<typeof useRead<AdoptionData>> }) {
  const d = read.data;
  const again = (
    <Row className="justify-end">
      <Button tone="ghost" data-adoption-read="" disabled={read.isFetching} onClick={() => void read.refetch()}>Read again</Button>
      {d && !read.isFetching && d.at ? <Hint as="span" data-as-of="">As of {clockOf(d.at)}.</Hint> : null}
    </Row>
  );
  if (read.isFetching || (!d && !read.isError)) return <><Hint data-adoption-reading="">Running the pass on a copy of your ledger…</Hint>{again}</>;
  const error = read.isError ? <Status tone="bad">{read.error.message}</Status> : null;
  if (!d) return <>{error}{again}</>;
  const said = <p className="m-0" data-adoption-standing=""><Said text={standing(d).says} /></p>;
  if (d.adopted_at) return <>{error}{said}{again}</>;
  return (
    <>
      {error}{said}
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
}

function AdPass({ k, title, sub, p, shown }: { k: string; title: string; sub: string; p: Pass; shown: number }) {
  const n = (c: number, one: string, many: string) => `${c} ${c === 1 ? one : many}`;
  const of = (rules: string[], writes: string[]) => [...rules.flatMap((r) => (p.acts[r] || { rows: [] }).rows), ...writes.flatMap((w) => (p.writes[w] || { refs: [] }).refs)];
  const rules = Object.entries(p.asks.by_rule);
  return (
    <div className="ad-pass grid min-w-0 gap-gap" data-adoption-pass={k}>
      <div><p className="strong m-0 font-semibold">{title}</p><Hint>{sub}</Hint></div>
      <Card className="health gap-0 p-0 wide:p-0">
        <div className="hrow border-0 border-b border-solid border-border p-card" data-adoption-kind="asks" data-n={String(p.asks.total)}>
          <div className="off-t grid gap-inline">
            <p className={cn("m-0", !p.asks.total && "hint text-muted")}><span className={p.asks.total ? "strong font-semibold" : undefined}>{n(p.asks.total, "ask", "asks")}</span></p>
            {rules.length ? <ul className="off-items m-0 grid gap-px pl-card text-small">{rules.map(([rule, a]) => (
              <li key={rule} data-adoption-rule={rule || ""}><Said text={`${rule ? `\`${rule}\`` : "Without a rule"}: ${a.count} (${keysOf(a.issues, shown)})`} /></li>))}</ul> : null}
          </div>
        </div>
        {KINDS.map(([kind, one, many, r, w]) => {
          const c = Number(p[kind] || 0), ks = of(r, w);
          return (
            <div key={kind} className="hrow border-0 border-b border-solid border-border p-card last:border-b-0" data-adoption-kind={kind} data-n={String(c)}>
              <p className={cn("m-0", !c && "hint text-muted")}><span className={c ? "strong font-semibold" : undefined}>{n(c, one, many)}</span>{ks.length ? ` (${keysOf(ks, shown)})` : ""}</p>
            </div>
          );
        })}
      </Card>
    </div>
  );
}

// --- the words of the last two weeks, from this page and the board, newest first --------------------------------------
function WordsTrail({ read }: { read: ReturnType<typeof useWords> }) {
  const ws = read.data?.words;
  return (
    <div className="words-sec grid min-w-0 gap-stack" data-words="">
      <Row className="words-h justify-between"><Hint>From this page and from the board, newest first.</Hint>
        <Button tone="ghost" data-words-read="" onClick={() => void read.refetch()}>Read again</Button></Row>
      <div className="words-sec grid min-w-0 gap-gap" data-words-list="">
        {read.isError && ws ? <Status tone="bad">{read.error.message}</Status> : null}
        {!ws ? <Hint>{read.isError ? read.error.message : "Reading your words…"}</Hint>
          : ws.length ? <Card className="words-list gap-0 p-0 wide:p-0">{ws.map((w) => <SaidRow key={w.id} w={w} />)}</Card>
            : <Hint>No words in the last 2 weeks.</Hint>}
      </div>
    </div>
  );
}

// --- the column beside the tabs ----------------------------------------------------------------------------------------
// A server's sentence as a tooltip's plain words: its code spans' marks left out.
const plain = (text: string) => text.replace(/`/g, "");

const ROW = "hrow flex min-w-0 flex-wrap items-baseline justify-between gap-x-gap gap-y-inline border-0 border-b border-solid border-border px-card py-gap last:border-b-0";

// Your words: go, ship, hold and release, each with what waits for it ("Nothing held" at 0) and what it means in its
// tooltip, not a line under it; each opens the Inbox.
function YourWords({ d }: { d: Data }) {
  const rights = useRights();
  const { session } = useSession();
  const mine = (w: { word: string }) => rights.may(rights.rightOf(w.word));
  const watching = d.watch?.state === "watch";
  const order = ["go", "ship", "hold", "release"];
  const words = [...d.words].sort((a, b) => order.indexOf(a.word) - order.indexOf(b.word));
  const readOnly = session?.person && !d.words.some(mine) ? (() => {
    const by = new Map<string, string[]>();
    for (const w of d.words) {
      const right = rights.rightOf(w.word), r = right ? session.rights?.[right] : null;
      const key = r && r.who.length ? orList(r.who).replace(/ or ([^,]+)$/, " and $1") : "";
      if (key) by.set(key, [...(by.get(key) || []), w.word]);
    }
    const named = [...by].map(([people, ws]) => `${people} may say ${orList(ws).replace(/ or ([^,]+)$/, " and $1")}`);
    return `You hold no right in people.yml, so your words are read only.${named.length ? ` ${named.join("; ")}.` : ""}`;
  })() : null;
  return (
    <section className="ov-side-sec grid min-w-0 gap-gap" aria-label="Your words">
      <h2 className="m-0 text-subheading">Your words</h2>
      <Card className="ov-words gap-0 p-0 wide:p-0">
        {words.map((w) => (
          <LinkCard key={w.word} to="/inbox" className={cn("wordb rounded-none border-0 border-b border-solid border-border px-card py-gap last:border-b-0", !mine(w) && "wordb-off")}
            quiet={!mine(w)} data-word-card={w.word} data-may={String(mine(w))} title={[w.means, w.why ? plain(w.why) : ""].filter(Boolean).join(". ")}>
            <span className="wordb-h flex items-baseline justify-between gap-gap">
              <span className="wordb-w font-code text-code font-semibold">{w.word}</span>
              <span className={cn("wordb-n text-small", !w.n && "text-muted")} data-n={String(w.n)}><Said text={w.count} /></span>
            </span>
          </LinkCard>
        ))}
      </Card>
      {readOnly ? <Hint data-words-read-only="">{readOnly}</Hint> : null}
      {watching ? <Hint data-words-watch="">In the watch week your words are recorded; nothing is posted.</Hint> : null}
    </section>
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
    <section className="ov-side-sec grid min-w-0 gap-gap" aria-label={`Healing, last ${s.days} days`} data-system="">
      <h2 className="m-0 text-subheading">{`Healing, last ${s.days} days`}</h2>
      <Card className="health gap-0 p-0 wide:p-0">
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
                      <AppLink to={findingPath(f.key)} className="min-w-0 break-words text-small"><code className="font-code text-code">{f.kind}</code>{f.subject ? ` on ${subjectOf(f.subject)}` : ""}</AppLink>
                      <span className="inline-flex items-center gap-inline"><Badge tone={tone}>{words}</Badge><Hint as="span">since {whenShort(f.since)}</Hint></span>
                    </div>
                  );
                })}
                {more ? <div className="px-card py-gap">{more}</div> : null}
              </>
            )}
          </FirstRows>
        ) : null}
      </Card>
    </section>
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
    <section className="ov-side-sec grid min-w-0 gap-gap" aria-label="Idle while work waited, today" data-agents-today="">
      <h2 className="m-0 text-subheading">Idle while work waited, today</h2>
      <Card className="gap-0 p-0 wide:p-0">
        {agents.length ? agents.map((a) => (
          <div key={a.agent} className={ROW} data-idle-agent={a.role}>
            <span className="text-small">{a.role}</span>
            <span className="text-small font-semibold text-warning">{minutes(a.idle)}</span>
          </div>
        )) : <div className={ROW}><Hint as="span">No agent sat idle while work waited.</Hint></div>}
      </Card>
      {held.length ? <Hint data-idle-held=""><Said text={`Held by what a person set, today: ${held.join("; ")}.`} /></Hint> : null}
    </section>
  );
}
