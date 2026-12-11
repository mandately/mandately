// The issue page's cards (issue.js): what it is and its phases, what was asked, an open ask answered in place, Now,
// runs and cost per agent, the review steps, your words as buttons, and the pull request with where a go counts. Every
// row names the rule that decides it, with its file. Hooks kept as today's: `.ip-facts`, `[data-state]`,
// `[data-asked]`, `[data-wish]`, `[data-wish-from]`, `.ip-ask[data-ask]`, `[data-ask-waits]`, `[data-col=now|runs|reviews]`,
// `[data-now]`, `[data-now-line]`, `[data-runs]`, `[data-agent-cost]`, `[data-run]`, `[data-oversight]`,
// `[data-review-step][data-result]`, `.ip-words [data-word-on]`, `.ip-prs [data-change][data-names]`, `[data-build]`,
// `[data-go-counts]`; `.lit` on what a click in the tree shows.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { BarList } from "@/kit/figures";
import { AppLink, OutLink } from "@/kit/link";
import { NativeSelect } from "@/kit/controls";
import { Badge, Card, ClassBadge, Hint, Label, Row, Said, type Tone } from "@/kit/parts";
import { PathView } from "@/kit/path";
import { Allow, Word } from "@/kit/word";
import { cn } from "@/lib/cn";
import { pathOf } from "@/lib/paths";
import { useRights, useShownSession } from "@/lib/rights";
import { clockOrDay, orList, pluralOf } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { KIND_ABOUT, VIA, ipMoney, mins, state, useIssue, type Ask, type IssueRead, type Oversight } from "./data";
import { AfterLines, HostLines, LandingList, RoundsList, TypedLines } from "./known";
import { IpRule } from "./rule";

const HINT = "hint m-0 text-small text-muted";
const LIT = "lit outline-2 outline-solid outline-accent outline-offset-2";
const TONE_TEXT: Record<string, string> = { ok: "text-accent", warn: "text-warning", bad: "text-danger" };

// --- what it is ----------------------------------------------------------------------------------------------------
/** What the issue is, in a line: its kind, the issue it sits under, who filed it and when. The page's lead. */
export const aboutOf = (d: IssueRead) => `${KIND_ABOUT[d.issue.kind] || "An issue"}${d.issue.parent ? `, under ${d.issue.parent}` : ""}. Filed by ${
  d.issue.filed_by || "someone"} at ${clockOrDay(d.issue.filed_at)}.`;

/** Its state, and its class by name: the page's status. */
export function IssueStatus({ d }: { d: IssueRead }) {
  const i = d.issue;
  return <><Badge tone={i.closed ? "ok" : "neutral"} data-state="">{state(i.state)}</Badge>{i.class ? <ClassBadge name={i.class.name} letter={i.class.key} /> : null}</>;
}

// The rest of what it is: its kind and playbook with where each was read, what it waits on and what lifts it,
// host-session work and its take, and the phase it is in (its plan is the plan's card, known.tsx).
export function Facts() {
  const { d } = useIssue();
  return (
    <div className="ip-facts grid min-w-0 gap-inline" aria-label={d.key}>
      <TypedLines />
      <AfterLines />
      <HostLines />
      <Phases />
      <IpRule r={d.rules.kind_of} />
    </div>
  );
}

// The phase it is in (core.phases `where`): each phase of its playbook, done, now, next or off.
function Phases() {
  const p = useIssue().d.phase;
  if (!p) return null;
  return (
    <div className="ip-phase flex min-w-0 flex-wrap items-center gap-x-gap gap-y-inline" data-phase-now={p.now || ""}>
      <span className={HINT}>{p.playbook}:</span>
      <PathView mini label={`The phases of ${p.playbook}`} className="ip-phases" steps={p.steps.map((x) => ({
        kind: "", name: x.name.replace(/_/g, " "), sub: "", on: x.state === "now", done: x.state === "done", off: x.state === "off",
        hooks: { "data-phase-state": x.state } }))} />
      <IpRule r={p.rule} />
    </div>
  );
}

// --- what was asked ------------------------------------------------------------------------------------------------
// What was asked (board 25): who filed it and when, from the ledger; the wish, its description, read from the board with
// your own token (`wish`, null when the board shows you none of it). Drawn as text, never as markup.
export function Asked() {
  const { d } = useIssue();
  const i = d.issue, wish = typeof d.wish === "string" && d.wish.trim() ? d.wish : null;
  return (
    <Card className="ip-asked gap-gap" aria-label="What was asked" data-asked="">
      <Label>{`Asked by ${i.filed_by || "someone"}${i.filed_at ? `, ${clockOrDay(i.filed_at)}` : ""}`}</Label>
      {wish ? <p className="say ip-wish m-0 whitespace-pre-wrap [overflow-wrap:anywhere]" data-wish=""><Said text={wish} /></p>
        : <p className="say m-0"><Said text={i.title || d.key} /></p>}
      <p className={HINT} data-wish-from="">{wish
        ? "Typed as a wish on the board. No syntax: the Planner reads it and drafts the rest."
        : typeof d.wish === "string" ? "It was filed with no description, so its title is what was asked."
          : "Your board shows you no description of it."}</p>
      <IpRule r={d.rules.wish} />
    </Card>
  );
}

// --- the ask, to you -----------------------------------------------------------------------------------------------
// Its replies as buttons, each through the word pattern; who asked, when, and whom it asks.
export function AskCard({ a }: { a: Ask }) {
  const { d, names, lit, again } = useIssue();
  const me = useShownSession()?.person?.id;
  const who = a.who.length ? names(a.who) : "nobody yet";
  const box = (kids: React.ReactNode) => (
    <Card className={cn("ip-ask gap-gap border-warning", lit === `ask ${a.id}` && LIT)} data-ask={a.id} role="group" aria-label={`The ask: ${a.what}`}>
      <Label>{a.open ? "The ask, open" : "The ask"}</Label>
      <p className="say m-0"><Said text={a.what} /></p>
      <p className={HINT}><Said text={`${a.agent ? `Asked by ${a.asked_by}` : "Asked by your rules"} ${clockOrDay(a.since) ? `at ${clockOrDay(a.since)}` : ""}, to ${who}.`} /></p>
      {kids}
      {a.status ? (                         // its state, open, not posted, answered, held, asked again or moot (2.86)
        <Row className="ip-ask-state items-center" data-ask-state={a.status.state}>
          <Hint as="span"><span className="font-semibold">{a.status.label}:</span> {a.status.says}</Hint>
          <IpRule r={a.status.rule} />
        </Row>
      ) : null}
    </Card>
  );
  if (!a.open) {
    return box(a.word || !a.status   // the state line says how it closed; who answered it, when one did
      ? <p className="posted m-0 text-small text-accent">{a.word ? `${a.by} said ${a.word} at ${clockOrDay(a.said_at)}.` : `It closed as ${state(a.state)}.`}</p>
      : null);
  }
  const mine = !!me && a.may.includes(me);       // who may answer it: an owner it was not given to among them
  // An answer given here waits for the next pass: the page says so, from the ledger, after it reads the issue again.
  const waits = d.words.waiting.find((w) => a.replies.some((r) => w.word.toLowerCase() === r.toLowerCase() || w.word.toLowerCase().startsWith(`${r.toLowerCase()} `)));
  const on = a.on || d.key;
  return box(
    <>
      {waits ? <p className="posted m-0 text-small text-accent" role="status" data-ask-waits=""><Said text={`${waits.name} said ${waits.word} at ${clockOrDay(waits.at)}. Mandately records it on its next pass, and the ask closes.`} /></p> : null}
      <Row className="ip-replies items-start">
        {a.replies.map((r) => (
          <Word key={r} word={r} target={on} issue={on} text={r} keep={`ask ${a.id}`} onSaid={again}
            does={r === "hold" ? "It answers the ask with hold: the work stays where it is until your next word."
              : `It answers the ask with ${r}${r === a.recommended ? ", the reply it recommends" : ""}.`} />
        ))}
        {a.appetite ? <Allow issue={on} does={a.appetite.does} keep={`ask ${a.id} appetite`} /> : null}
      </Row>
      <p className={HINT}>{mine || !me ? "Your answer is recorded on the ledger as you, and the ask closes on Mandately's next pass."
        : `It asks ${who}. An answer from you is refused, and says who may give it.`}</p>
      <IpRule r={a.rule} />
    </>,
  );
}

// The asks on it that closed, each with how it closed and the rule that closed it (2.86): closed at rest.
export function ClosedAsks() {
  const { d } = useIssue();
  const closed = d.asks.filter((a) => !a.open);
  if (!closed.length) return null;
  return (
    <Fold id={`closed asks ${d.key}`} title={`Closed asks (${closed.length})`} hooks={{ "data-closed-asks": d.key }}>
      {() => <div className="grid min-w-0 gap-stack">{closed.map((a) => <AskCard key={a.id} a={a} />)}</div>}
    </Fold>
  );
}

// --- Now -----------------------------------------------------------------------------------------------------------
// What holds it now (cli/issue.py `now`): one line for each scenario, with the rule that decides it.
function nowLine(d: IssueRead, name: (id: string) => string, names: (ids?: string[]) => string) {
  const n = d.stands, may = d.form.may_release;
  const who = () => orList((n.who || []).map(name));
  switch (n.scenario) {
    case "shipped": return `Train ${n.train} at ${clockOrDay(n.at)}; ${n.smoke.of ? `smoke ${n.smoke.passed} of ${n.smoke.of} passed` : "no live check set in ship.yml"}.`;
    case "closed": return `At ${clockOrDay(n.at)}.${n.landed ? ` ${n.landed.said}` : ""}`;     // close on landing: the pass that closed it
    case "hold": return `${n.by || "Someone"} said hold${n.at ? ` at ${clockOrDay(n.at)}` : ""}. It waits for a release.`;
    case "ask": return `${n.asks === 1 ? "An ask waits" : `${n.asks} asks wait`} for ${names(n.who)}. Answer above.`;
    case "planner": return n.to ? `Since ${clockOrDay(n.since)}, on ${n.by}'s draft: ${n.to} proposes the playbook, class, kind and consent once.`
      : `${n.by} said draft at ${clockOrDay(n.since)}. Mandately gives it to the Planner once the Planner has a free slot.`;
    case "release": return n.drafted ? (may ? `Its draft waits for ${who()}.` : `Only ${who()} may confirm it.`)
      : `${who()} may say release.`;
    case "merge_check": return n.failed ? `${n.change}: ${n.said}`     // the check's own sentence names the path when it has one
      : `${n.change}${n.said ? `: ${n.said}` : n.owner ? " changes an owner's path." : "."} It waits for ${n.who.length ? `${names(n.who)}'s` : "a"} ${n.needs === "owner" || !n.needs ? "go" : n.needs}.`;
    case "building": return `${n.agent || "An agent"} works on ${n.issue} since ${clockOrDay(n.since)}.`;
    default: return n.assignee ? `With ${n.assignee}.` : "Nothing holds it.";
  }
}

const CARD = "ip-card content-start gap-gap";

export function NowCard() {
  const { d, name, names } = useIssue();
  const n = d.stands;
  return (
    <Card className={CARD} data-col="now" data-now-is={n.scenario} aria-label="Now">
      <Label>Now</Label>
      <p className={cn("col-h m-0 font-heading text-subheading", TONE_TEXT[n.tone || ""])} data-now=""><Said text={n.head} /></p>
      <p className={HINT} data-now-line=""><Said text={nowLine(d, name, names)} /></p>
      <IpRule r={n.rule} />
    </Card>
  );
}

// --- runs and cost -------------------------------------------------------------------------------------------------
// Runs and cost per agent (cli/issue.py `agents`), the dearest first, then people's time.
export function RunsCard() {
  const { d } = useIssue();
  const r = d.runs, cur = r.currency || "";
  const head = r.count || r.items.length ? `${r.count} ${r.count === 1 ? "run" : "runs"}, ${mins(r.minutes)}${r.cost !== null ? `, ${r.cost} ${cur}` : ""}` : "No agent run yet";
  const sum = (list: Oversight[]) => list.reduce((s, o) => s + o.minutes, 0);
  const own = sum(d.oversight.here), all = sum(d.oversight.lineage);
  const acts = (list: Oversight[]) => {
    const n = (k: string) => list.filter((o) => o.kind === k).length;
    return ([[n("ask"), "ask", "asks"], [n("step"), "step", "steps"], [n("review"), "review", "reviews"]] as [number, string, string][])
      .filter(([c]) => c).map(([c, one, many]) => `${c} ${c === 1 ? one : many}`).join(", ");
  };
  const priced = d.agents.some((a) => a.cost !== null), top = Math.max(1e-9, ...d.agents.map((a) => (priced ? a.cost || 0 : a.runs)));
  const caps = d.oversight.caps;
  return (
    <Card className={CARD} data-col="runs" aria-label="Runs and cost">
      <Label>Runs and cost</Label>
      <p className="col-h m-0 font-heading text-subheading" data-runs="">{head}</p>
      {d.agents.length ? (
        <BarList className="ip-bars" label={priced ? `Cost per agent in ${cur}` : "Runs per agent"} bars={d.agents.map((a) => ({
          key: a.agent, label: a.agent, hooks: { "data-agent-cost": a.agent }, share: (priced ? a.cost || 0 : a.runs) / top,
          value: priced ? (a.cost !== null ? ipMoney(a.cost, cur) : "no price") : pluralOf(a.runs, "run", "runs") }))} />
      ) : null}
      {r.unpriced ? <p className={HINT}>{`${r.unpriced} with no price in prices.yml, so the cost is a lower bound.`}</p> : null}
      {r.items.length ? (
        <ul className="ip-runs m-0 grid gap-inline pl-card text-small">
          {r.items.map((x) => (
            <li key={x.job} data-run={x.job} className="[overflow-wrap:anywhere]">
              <span className="mono font-code text-code">{x.job}</span>
              {` ${x.agent || "an agent"}, ${state(x.outcome || x.state)}`}
              {x.minutes !== null && x.minutes !== undefined ? `, ${mins(Number(x.minutes))}` : ""}
              {x.tokens ? `, ${x.tokens.toLocaleString("en-GB")} tokens` : ""}
              {x.seat ? <span data-run-seat={x.seat}>{`, on the seat ${x.seat}`}</span> : null}
              {x.woken_by_word ? ", woken by a word, not counted" : ""}
              {x.agent_version || Object.keys(x.skill_versions || {}).length
                ? <Hint as="span" small={false} className="ip-ver block">{` Agent ${x.agent_version || "unversioned"}${Object.keys(x.skill_versions || {}).length
                  ? `; skills ${Object.entries(x.skill_versions).map(([k, v]) => `${k} ${v}`).join(", ")}` : ""}.`}</Hint> : null}
            </li>
          ))}
        </ul>
      ) : null}
      <Label>People's time</Label>
      <p className="col-h m-0 font-heading text-subheading" data-oversight="">{own ? mins(own) : "None yet"}</p>
      <p className={HINT}>{`${own ? `${acts(d.oversight.here)} on this issue; ` : ""}${mins(all)} across the lineage. Each answer counts up to ${caps.ask} min, each step ${caps.step}, each review ${caps.review}, as oversight hours do.`}</p>
      <Row><IpRule r={d.rules.runs} /><IpRule r={d.rules.versions} /><IpRule r={d.rules.oversight} /></Row>
    </Card>
  );
}

// --- the review steps ----------------------------------------------------------------------------------------------
// The steps a change passes (cli/issue.py `steps`): the Reviewer, the merge check, the go; then each review state's
// rounds against its cap and whose review counts there, and the landing (known.tsx).
const STEP_SAYS: Record<string, string> = { passed: "passed", changes: "asked for changes", none: "not yet", merged: "merged",
  waits: "waits", failed: "failed", said: "said" };
const STEP_EDGE: Record<string, string> = { passed: "border-accent", merged: "border-accent", said: "border-accent",
  waits: "border-warning", changes: "border-warning", failed: "border-danger" };

// The reviews in a row that say the same word at the same commit, as one line with their count and their first and last
// time (STK-4079: passes at one head, one a pass of the Reviewer's, said the same line six times).
function sameReviews(items: IssueRead["reviews"]["items"]) {
  const out: IssueRead["reviews"]["items"][] = [];
  for (const r of items) {
    const run = out[out.length - 1];
    if (run && run[0].word === r.word && String(run[0].sha || "").slice(0, 7) === String(r.sha || "").slice(0, 7)) run.push(r);
    else out.push([r]);
  }
  return out;
}

export function ReviewsCard() {
  const { d, lit } = useIssue();
  const rv = d.reviews;
  return (
    <Card className={cn(CARD, lit === "reviews" && LIT)} data-col="reviews" aria-label="Reviews">
      <Label>Reviews</Label>
      <ol className="ip-steps m-0 grid list-none gap-gap p-0">
        {d.steps.map((s) => (
          <li key={s.step} data-review-step={s.step} data-result={s.state}
            className={cn("grid gap-px border-0 border-l-2 border-solid pl-gap text-small", STEP_EDGE[s.state] || "border-border")}>
            <span className="strong font-semibold">{s.step}</span>
            <Hint as="span" small={false}><Said text={`${STEP_SAYS[s.state] || state(s.state)}${s.by ? `, ${s.by}` : ""}${s.sha ? ` at ${s.sha}` : ""}${s.change ? ` on ${s.change}` : ""}`} /></Hint>
            <IpRule r={s.rule} />
          </li>
        ))}
      </ol>
      <RoundsList />
      {rv.items.length ? (
        <ul className="ip-runs m-0 grid gap-inline pl-card text-small">
          {sameReviews(rv.items).map((run, i) => {
            const [r, last] = [run[0], run[run.length - 1]];
            return (
              <li key={i} data-fold={run.length > 1 ? String(run.length) : undefined}>
                {`${run.length > 1 ? `${run.length} times, ${clockOrDay(r.at)} to ${clockOrDay(last.at)}` : clockOrDay(r.at)}: ${r.word === "pass" ? "passed" : "changes"} at `}
                <span className="mono font-code text-code">{String(r.sha || "").slice(0, 7)}</span>
              </li>
            );
          })}
        </ul>
      ) : null}
      <LandingList />
    </Card>
  );
}

// --- your words ----------------------------------------------------------------------------------------------------
// Your words on the issue, as buttons, each with its state and the right people.yml gives for it: switched off, naming
// who may, for one who lacks it.
const IP_RIGHT: Record<string, string | null> = { release: "release", go: "go", ship: "ship", hold: null };
const DOES: Record<string, string> = { release: "It starts the work.", go: "It lets a held change merge.",
  ship: "It puts changes in front of users.", hold: "It stops the work until your next word." };

export function WordsRow() {
  const { d, again } = useIssue();
  const rights = useRights();
  const i = d.issue, last = d.words.last, waiting = d.words.waiting;
  const states: Record<string, string> = {
    release: i.released ? "released" : i.start === "release" ? "the next word" : "starts without it",
    go: "counts on a held change: here or on its pull request",
    ship: "puts its changes in front of users, with the next ship",
    hold: "stops it until your next word" };
  return (
    <section className="ip-words grid min-w-0 gap-gap" aria-label={`Your words on ${d.key}`}>
      <Label>{`Your words on ${d.key}`}</Label>
      <div className="wordrow grid grid-cols-[repeat(auto-fit,minmax(var(--container-tile-small),1fr))] gap-gap">
        {["release", "go", "ship", "hold"].map((w) => {
          const said = last[w], wait = waiting.find((x) => x.word.split(":")[0].trim() === w);
          const now = wait ? `waits for the next pass, said by ${wait.name}` : said ? `said by ${said.by} at ${clockOrDay(said.at)}${said.verdict === "refuse" ? ", refused" : ""}` : states[w];
          const right = rights.rightOf(w) === undefined ? IP_RIGHT[w] : rights.rightOf(w)!;
          return (
            <div key={w} data-word-on={w} className={cn("wbox grid min-w-0 content-start gap-gap rounded-card border border-solid bg-card px-control-x py-gap",
              w === "release" && !i.released && i.start === "release" ? "wbox-next border-accent" : "border-border")}>
              <Word word={w} target={d.key} does={DOES[w]} issue={d.key} text={w} right={right} keep={`words ${d.key}`} onSaid={again} />
              <Hint as="span">{now}</Hint>
              <IpRule r={right ? { file: "people.yml", key: `roles.${right}`, rule: `command.${w}` } : { file: "lifecycle.yml", key: "hold.lifted_by", rule: `command.${w}` }} />
            </div>
          );
        })}
        {d.work_class ? <ClassWord /> : null}
      </div>
    </section>
  );
}

// `class <name>` (core/commands.py): a pick of classes.yml `work_classes`, said on the issue as the person, for one who
// holds its right (`release` while people.yml names no `class`). Admission, the WIP and a pause read the class it sets.
function ClassWord() {
  const { d, again } = useIssue();
  const rights = useRights();
  const wc = d.work_class!;
  const [pick, setPick] = React.useState("");
  const wait = d.words.waiting.find((x) => x.word.split(/[\s:]/)[0].trim() === "class");
  const now = wait ? `${wait.word} waits for the next pass, said by ${wait.name}`
    : wc.now ? `class ${wc.now}${wc.by ? `, set by ${wc.by} at ${clockOrDay(wc.at)}` : ""}` : "no class of work set";
  return (
    <div data-word-on="class" className="wbox grid min-w-0 content-start gap-gap rounded-card border border-solid border-border bg-card px-control-x py-gap">
      <NativeSelect aria-label={`The class of work of ${d.key}`} value={pick} onChange={(e) => setPick(e.target.value)}
        options={[["", "Choose a class of work"], ...wc.choices.filter((c) => c !== wc.now).map((c) => [c, c] as const)]} />
      {pick ? <Word word={`class ${pick}`} label="Set the class" target={d.key} issue={d.key} text={`class ${pick}`} right={wc.right}
        does={`Its class of work becomes ${pick}: admission, the WIP and a pause read it.`} keep={`words ${d.key}`} onSaid={again} />
        : !rights.may(wc.right) ? <Word word="class" label="Set the class" target={d.key} right={wc.right} /> : null}
      <Hint as="span" data-class-now="">{now}</Hint>
      <Row><IpRule r={wc.rule} /><IpRule r={wc.right_rule} /></Row>
    </div>
  );
}

// --- the pull request ----------------------------------------------------------------------------------------------
export function Changes() {
  const { d } = useIssue();
  const link = (ref: string) => d.pr_link && ref.includes("#")
    ? <OutLink href={d.pr_link.replace("{repo}", ref.split("#")[0]).replace("{number}", ref.split("#")[1])}
      className="mono font-code text-code text-accent">{ref}</OutLink>
    : <span className="mono font-code text-code">{ref}</span>;
  const tone = (c: IssueRead["changes"][number]): Tone => (c.verdict && c.verdict.verdict === "ask" && !c.closed ? "warn" : c.outcome === "merged" ? "ok" : "neutral");
  return (
    <section className="ip-prs grid min-w-0 gap-gap" aria-label="The pull request">
      <Label>{d.changes.length > 1 ? "The pull requests" : "The pull request"}</Label>
      {d.changes.length ? d.changes.map((c) => {
        const on = c.on || d.key;
        return <Change key={c.ref} c={c} on={on} link={link(c.ref)} tone={tone(c)} />;
      }) : <p className={HINT}>No pull request names it yet. One that starts its title with the key, or whose branch names it, links here.</p>}
    </section>
  );
}

function Change({ c, on, link, tone }: { c: IssueRead["changes"][number]; on: string; link: React.ReactNode; tone: Tone }) {
  const { d, lit } = useIssue();
  return (
    <Card className={cn("prl gap-inline", lit === `change ${c.ref}` && LIT)} data-change={c.ref} data-names={on}>
      <Row className="spread justify-between">
        <span className="min-w-0 [overflow-wrap:anywhere]">{link}{c.title ? ` ${c.title}` : ""}</span>
        <Badge tone={tone}>{state(c.outcome || c.state)}</Badge>
      </Row>
      {on !== d.key ? (
        <p className={HINT} data-build={on}>For <AppLink to={pathOf(`issue:page:${on}`, PATHS) || "/"} className="mono font-code text-code">{on}</AppLink>{`, a build under ${d.key}.`}</p>
      ) : null}
      <p className={HINT} data-go-counts="">{c.counts_here
        ? `Linked to ${on} by ${VIA[c.via || ""] || "its title"}. Where a go counts: on ${on} or on the pull request${on !== d.key ? `, not on ${d.key}` : ""}.`
        : `It names ${on} only in its description, which anyone can write. Where a go counts: on the pull request only.`}</p>
      {c.verdict ? <p className={HINT}><Said text={`What your rules said at ${clockOrDay(c.verdict.at)}: ${c.verdict.reason || state(c.verdict.verdict)}`} /></p> : null}
      <Row><IpRule r={d.rules.go_counts} /><IpRule r={c.rule} /></Row>
    </Card>
  );
}
