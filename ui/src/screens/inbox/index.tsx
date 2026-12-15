// Inbox (STK-2971; reworked to the canvas's AppInbox by STK-3714; UI2, UI5, UI12, UI31), on the kit: what waits for you,
// ranked, with the reason for each place, as a feed of one card per issue (the owner's look at the canvas, 2026-12-05):
// every card has the same parts in the same order, its kind, key, asker, class and age, its title, what it asks, the
// one box its kind needs, "If no answer: ...", and its replies with the reason for its place, its rule behind an info
// mark and whom it waits on; the releases ready together are one more card on top, and the watch week, a hold, an ask
// your board did not take and a person with no right each say so above the feed. Its sections, each an address (`?tab=`)
// behind a section link and its own read (STK-5472): blocked until you answer (/api/inbox, which counts every
// section), what settles on its own and when (/api/inbox-settles), the rules your answers are forming (/api/forming,
// built behind the page), and what your runner did with each Run whose step has closed since, kept a day
// (/api/inbox-ran); a fifth, Your deputy, for a person people.yml gives a deputy (/api/inbox-deputy): each ask that went
// to it over the last 7 days, what it said or why it left it for you, the feed's card each (STK-4985). An issue opens
// beside the list (`?open=`, kit/panel.tsx), from its title; J and K move the keyboard's card, Enter opens it beside, and
// a reply's number key opens its question on that card. A move of an issue's rows reads its items alone and patches
// them into the list (lib/events.ts). Each reply is a person's word (kit/word.tsx), kept on the
// ledger as you; several releases are one word; a step is handed to `mand runner steps` on your own machine, where its
// secret stays, and while that runner watches, Run asks it to run the step's command as your yes (POST /api/step-run),
// its reply shown on the step when it lands; Not now takes a step out of the Inbox until a time you choose (POST
// /api/step); a run that failed on the
// model's sign-in says what broke and how to fix it, and Rerun starts it again once the sign-in is proven (POST
// /api/rerun); an ask your board did not take can be posted again at once (POST /api/ask-retry). What the system cannot
// do yet is drawn off with the issue that builds it.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Fold } from "@/kit/advanced";
import { Confirm, useAsk } from "@/kit/confirm";
import { FeedCard, FeedDue, RuleTip } from "@/kit/feed-card";
import { Button, NativeSelect } from "@/kit/controls";
import { FirstRows } from "@/kit/first-rows";
import { FormingCount, FormingPanel, formingN, useForming, type Forming } from "@/kit/forming";
import { AppLink, FileLink, LinkButton } from "@/kit/link";
import { toasts } from "@/kit/overlays";
import { ReadScreen, type Kept } from "@/kit/page";
import { useKeyRows } from "@/kit/paged";
import { besideAt, IssueBeside, usePanel } from "@/kit/panel";
import { Banner, Card, ClassBadge, Hint, IssueRef, NotRead, Posted, Row, Said, Status, type Hooks, type Rule } from "@/kit/parts";
import { ReadOnlySays, Who } from "@/kit/people";
import { Part, sectionsAt } from "@/kit/section";
import { Setting, useWheres } from "@/kit/setting";
import { FeedSkeleton } from "@/kit/shapes";
import { Allow, Word, Words } from "@/kit/word";
import { api } from "@/lib/api";
import { useInPlace } from "@/lib/query";
import { useRead } from "@/lib/reads";
import { useRights, useShownSession } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { clockOf, orList } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Reply = { word: string; text: string; label: string; does?: string; issue: string; primary?: boolean; said_at?: string | null };
// an item's controls: each but its label and Not now's choices a line or a key, there when it offers the control
type Act = { [k in "open" | "rerun" | "does" | "form" | "retry" | "off" | "show" | "run" | "asked_at" | "said"
  | "withdraw" | "look" | "answer"]?: string } & { label: string; later?: { hours: number; label: string; until_text: string }[] };
// an item's lines, each there when it has something to say
type Lines = { [k in "title" | "klass" | "klass_name" | "age" | "text" | "sub" | "none" | "code" | "command" | "fix" | "summary_at"
  | "decided" | "checked" | "also" | "sends" | "rank" | "when_text"]?: string | null };
type Need = Lines & {
  id: string; kind: string; tag: string; tone: string; issue: string; by?: { name: string } | null; waits_on?: { name: string }[];
  notes?: string[]; words: Reply[]; appetite?: { issue: string; does: string } | null; acts: Act[]; rule?: Rule | null;
  forming?: { word: string; klass: string } | null;
  state?: { state: string; label: string; says: string; rule: Rule } | null;
  deadline?: { text: string; rule: Rule; none?: boolean } | null; repeated?: { says: string; rule: Rule } | null;
  summary?: string[] | null; failed?: { title: string; says: string; see: string } | null;
};
type Ran = Need & { result: string };
/** What waits for you (/api/inbox), with the counts of every section. */
type Data = Kept & {
  counts: { now: number; settles: number; ran: number };
  now: Need[]; clear?: string | null; settles_line: string;
  watch?: { line: string } | null; hold?: { by: string; at: string } | null;
  batch?: { head?: string; hint: string; label: string; does: string; on: string; text: string; issues: string[];
    drafted?: boolean; rule?: Rule } | null;
  team?: { person: string; name: string; now: Need[] } | null;
  deputy?: { count: number } | null;
  asks: { file: string; shape?: string; marked?: string; kept?: string; unposted?: string };
  rules?: { watch?: Rule; hold?: Rule; rank?: Rule };
};
type Retried = { outcome: string; text: string };
// what an item's controls hand back: the sentence said over the list, and what Try again now did
type Back = { onNote?: (says: string) => void; onRetried?: (id: string, r: Retried) => void };
type ActProps = Back & { a: Act; n: Need };

const FIRST = 5;                         // the asks and problems shown at rest, the most urgent first (the sweep's rule 4)
const NAMES = { now: "Blocked until you answer", settles: "Settles on its own", forming: "Rules forming",
  ran: "Ran from the page", deputy: "Your deputy" };
const LEAD = "Ranked, so the top blocks work first. Each reply is a button: your word is kept on the ledger as you, and Mandately records it on its next pass. Nothing is posted on your board.";
const ITEMS = "in-items grid min-w-0 gap-card";
const SAID = "word grid justify-items-start gap-inline";   // a control said: its button, off, and the sentence under it
type Tab = keyof typeof NAMES;
const routeOf = (t: Tab) => (t === "forming" ? "/api/forming" : t === "now" ? "/api/inbox" : `/api/inbox-${t}`);

export default function Inbox(_: ScreenProps) {
  const forming = useForming();
  const [tabParam] = useSearchParam("tab");
  const [askParam] = useSearchParam("ask");
  const [note, setNote] = React.useState("");
  const [retried, setRetried] = React.useState<Record<string, Retried>>({});
  return (
    // the read and its Read again in one box, as today's `[data-inbox]` held them
    <ReadScreen<Data> route="/api/inbox" kicker="Inbox" title="What waits for you" lead={LEAD}
      localLead="Ranked, so the top blocks work first. Each reply is a button." notRead={<><NotRead card /><FormingPanel /></>}
      hook="inbox" className="inbox" again="in-read" shape={<FeedSkeleton n={3} />}>
      {(d, read) => {
        // the deputy's count only while one it left waits on you (the owner, 2026-12-06)
        const counts = { ...d.counts, forming: formingN(forming.data), deputy: d.deputy?.count || null };
        const [tab, links] = sectionsAt<Tab>(tabParam, "Your inbox", "/inbox", d.deputy ? NAMES : { ...NAMES, deputy: "" }, "now",
          (t) => ({ count: counts[t] ?? undefined, ahead: [routeOf(t)] }));
        return (
          <div className="grid min-w-0 gap-card">
            {note ? <Posted data-in-note="">{note}</Posted> : null}
            {d.watch ? (
              <Card className="in-state" data-in-watch="">
                <h2 className="m-0 text-subheading">It is your watch week, so Mandately posts nothing.</h2>
                <Hint>{d.watch.line} <RuleTip rule={d.rules?.watch} /></Hint>
              </Card>
            ) : null}
            {d.hold ? (
              <Banner tone="warn" data-in-hold="" aria-label="A hold stands"
                title={`A hold stands, said by ${d.hold.by} at ${clockOf(d.hold.at)}: no agent gets new work.`}>
                <Hint small={false}>Your answers here are still kept. Work goes on after a later word. <RuleTip rule={d.rules?.hold} /></Hint>
              </Banner>
            ) : null}
            <Unposted items={d.now} />
            <section className="in-sec grid min-w-0 gap-stack" aria-label="Your inbox">
              {links}
              <div className="in-panel grid min-w-0 gap-stack" aria-label={NAMES[tab]} data-panel={tab}>
                {tab === "settles" ? <Settles />
                  : tab === "forming" ? <div className="in-forming-tab"><FormingPanel /></div>
                  : tab === "ran" ? <Ran />
                  : tab === "deputy" ? <Deputy onNote={setNote} />
                  : <Now d={d} retried={retried} forming={forming.data?.forming} onNote={setNote} ask={askParam}
                      onRetried={(id, r) => void read.refetch().then(() => setRetried((x) => ({ ...x, [id]: r })))} />}
              </div>
            </section>
            {d.team ? <TeamList t={d.team} /> : null}
            <AsksSetup a={d.asks} />
          </div>
        );
      }}
    </ReadScreen>
  );
}

// --- blocked until you answer: the ranked list, and one release for several ----------------------------------------------
// An issue opens beside the list from its card's title (`?open=`); J and K move the keyboard's card, Enter opens it
// beside, and with the panel open J and K open the next one there.
function Now({ d, retried, forming, onNote, onRetried, ask }: Back & { d: Data; retried: Record<string, Retried>; forming?: Forming[];
  ask?: string | null }) {
  const [open, setOpen] = usePanel();
  const at = ask ? d.now.findIndex((n) => n.id === ask) : -1;      // Answer it on Your deputy: its card, shown and in view
  const [keyed] = useKeyRows(d.now.length, (i) => setOpen(d.now[i].issue), open !== null);
  React.useEffect(() => {
    if (at >= 0) document.querySelector(`[data-need="${CSS.escape(ask!)}"]`)?.scrollIntoView({ block: "start" });
  }, [ask, at]);
  React.useEffect(() => {                                           // the keyboard's card kept in view
    if (keyed >= 0) document.querySelector(`[data-need][data-place="${keyed + 1}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [keyed]);
  const gone = Object.keys(retried).filter((id) => !d.now.some((n) => n.id === id))
    .map((id) => <RetriedLine key={id} r={retried[id]} />);                     // its ask closed since
  if (!d.now.length) {
    return (
      <>
        {gone}
        <div className="in-clear grid gap-inline">
          <h2 className="m-0 text-subheading" data-in-clear="">{d.clear || "Nothing waits for you."}</h2>
          <Hint data-in-clear-line="">{d.settles_line}</Hint>
        </div>
      </>
    );
  }
  return (
    <IssueBeside back="Your inbox" title={(k) => d.now.find((n) => n.issue === k)?.title} list={<div className="grid min-w-0 gap-stack">
        {gone}
        {d.batch ? <Batch b={d.batch} /> : null}
        <Hint className="in-order" data-in-order="">
          Ranked: problems first, then what blocks the most work, then the impact class and the longest wait. <RuleTip rule={d.rules?.rank} />
          {" "}Keys: J and K move between cards. Enter opens a card's issue beside the list, and a reply's number opens that reply.
        </Hint>
        <FirstRows rows={d.now} first={Math.max(FIRST, at + 1, keyed + 1)}>
          {(shown, more) => (
            <>
              <div className={ITEMS} data-in-list="">
                {shown.map((n, i) => <NeedRow key={n.id} n={n} place={i + 1} retried={retried[n.id]} forming={forming}
                  onNote={onNote} onRetried={onRetried} keyed={i === keyed} />)}
              </div>
              {more}
            </>
          )}
        </FirstRows>
      </div>} />
  );
}

function RetriedLine({ r }: { r: Retried }) {
  return r.outcome === "refused" || r.outcome === "error" ? <Status tone="bad" data-retried={r.outcome}>{r.text}</Status>
    : <Posted data-retried={r.outcome}>{r.text}</Posted>;
}

// An ask your board did not take: posted again on each pass, or now.
function Unposted({ items }: { items: Need[] }) {
  const keys = items.filter((n) => n.acts.some((a) => a.retry)).map((n) => n.issue), one = keys.length === 1;
  if (!keys.length) return null;
  return (
    <Banner tone="warn" data-in-unposted="" aria-label="Asks your board did not take"
      title={one ? "Your board did not take this ask, so it is only here." : `Your board did not take ${keys.length} asks, so they are only here.`}>
      <Hint small={false}>Mandately posts {one ? "it" : "each"} again on each pass, or press Try again now on {orList(keys)}.</Hint>
    </Banner>
  );
}

// One issue, one card (the owner's look at the canvas, 2026-12-05): every kind has the same parts in the same order,
// each left out when it has nothing to say, so the eye learns where each thing is. Its head: the kind, the key, who
// asked, the class and the age. Its title. What it asks and why, with the lines its state adds. A step's last run that
// did not work, in a banner of its own (the owner's decision of 2026-12-06: its output stays on the person's machine,
// so the failure must stand out and say to run the command there). The one box its kind needs: a command to copy, a
// fix's steps, a ship's changes or a rule forming from your answers. What happens with no answer. Its foot: the
// replies on the left, the main one first, each a person's word (switched off, naming who may, for one who lacks its
// right); on the right the reason for its place (left out where it is only the age the head shows), its rule behind an
// info mark and whom it waits on. A reply switched off says why in the box, or under what it asks. `settles`: the time
// or the event it settles by stands for the reason. `ro`: read only, every reply off.
function NeedRow({ n, place, settles, ro, retried, forming, onNote, onRetried, keyed }: Back & {
  n: Need; place?: number; settles?: boolean; ro?: boolean; retried?: Retried; forming?: Forming[];
  /** the card the keyboard is on (J and K): ringed, and its replies' number keys open them */
  keyed?: boolean;
}) {
  const rights = useRights();
  const notes = n.notes || [];
  const state = n.state && n.state.state !== "open" && !notes.includes(n.state.says) ? n.state : null;
  const why = settles ? n.when_text : n.rank === `waiting ${n.age}` ? "" : n.rank;
  const title = n.title || n.text || "", named = title !== n.issue && title;   // a title other than the key
  const ask = n.title && n.text !== n.title ? n.text || "" : "";
  const sub = n.sub && !(n.by && n.sub === `Asked by ${n.by.name}.`) ? n.sub : "";   // an agent's ask: its asker, in the head
  const f = formingOf(n, forming);
  const due = n.deadline && !n.deadline.none ? n.deadline : null;
  const acts = ro ? [] : n.acts, offs = acts.filter((a) => a.off);
  const offWhy = offs.map((a) => <Hint key={a.label} id={offId(n, a)} data-off-why=""><Said text={a.off!} /></Hint>);
  const act = (a: Act, i: number) => <Action key={i} a={a} n={n} onNote={onNote} onRetried={onRetried} />;
  const line = "need-s m-0 text-small text-muted";
  return (
    <FeedCard tag={n.tag} tone={n.tone === "prob" ? "bad" : "accent"} className={keyed ? "ring-2 ring-accent" : ""}
      hooks={{ "data-need": n.id, "data-kind": n.kind, "data-place": place, "data-at": keyed ? "" : undefined }}
      label={`${n.tag} ${n.issue}${named ? `: ${title}` : ""}`}
      head={<><IssueRef issue={n.issue} className="text-small font-semibold" />{n.also ? <IssueRef issue={n.also} className="text-small" /> : null}</>}
      aside={<>
        {n.by ? <Hint as="span" data-by="">from {n.by.name}</Hint> : null}
        {n.klass_name ? <ClassBadge name={n.klass_name} letter={n.klass} /> : null}
        {n.age ? <Hint as="span" data-age="">{n.age}</Hint> : null}
      </>}
      title={named ? (place && !ro ? <AppLink to={besideAt(n.issue)}
        className="text-text no-underline" data-beside-open={n.issue}><Said text={title} /></AppLink> : <Said text={title} />) : null}
      banner={n.failed ? (                   // a step's last run that did not work: it stands out, over the command to run
        <Banner quiet tone="bad" className="need-failed max-w-reading" data-failed={n.issue} title={n.failed.title}>
          {[n.failed.says, n.failed.see].map((t, i) => <p key={i} className="m-0"><Said text={t} /></p>)}
        </Banner>
      ) : null}
      box={n.code || n.fix || n.summary?.length || f || n.decided || n.checked ? (   // the one box its kind needs
        <>
          {n.decided ? <p className="need-s m-0 text-small" data-decided=""><Said text={n.decided} /></p> : null}
          {n.checked ? (                     // what a deputy checked: the kit's Fold, closed at rest
            <Fold id={`inbox checked ${n.id}`} title="What it checked" hooks={{ "data-checked": n.issue }}>
              {() => <p className="m-0 whitespace-pre-wrap text-small"><Said text={n.checked!} /></p>}
            </Fold>
          ) : null}
          {n.code ? <><RunnerLine n={n} />{n.sends ? (   // the files a step sends back: named before you press Run
            <p className="need-s m-0 text-small" data-sends={n.issue}><Said text={n.sends} /></p>
          ) : null}{offWhy}</> : null}
          {n.summary?.length ? <ShipSummary lines={n.summary} at={n.summary_at} /> : null}
          {f ? <FormingNote f={f} /> : null}
          {n.fix ? (                         // a problem's fix: the kit's Fold, closed at rest
            <Fold id={`inbox steps ${n.id}`} title="The steps" hooks={{ "data-steps": n.issue }}>
              {() => <p className="fix m-0 whitespace-pre-wrap text-small" data-fix=""><Said text={n.fix!} /></p>}
            </Fold>
          ) : null}
        </>
      ) : null}
      due={n.none || due ? (                 // what happens with no answer, and by when it stops waiting quietly
        <>
          {n.none ? <FeedDue data-none="">{n.none}</FeedDue> : null}
          {due ? <FeedDue data-deadline="" blank={!!n.none}>{due.text} <RuleTip rule={due.rule} /></FeedDue> : null}
        </>
      ) : null}
      acts={<>
        {acts.filter((a) => a.run).map(act)}
        {ro ? n.words.map((w) => <div key={w.text} className="word" data-word={w.word}><Button disabled>{w.label}</Button></div>)
          : n.words.length ? (
            // the reply's label, does, issue, text and primary as they are; the word the confirm names its text
            <Words keys={keyed}>{n.words.map((w, i) => <Word key={w.text} {...w} word={w.text} target={n.issue}
              right={rights.rightOf(w.word)} said={w.said_at} keep={`inbox ${n.id}`} n={i + 1} />)}</Words>
          ) : null}
        {n.appetite && !ro ? <Allow {...n.appetite} target={n.issue} keep="inbox appetite" /> : null}
        {offs.map((a) => <Button key={a.label} disabled aria-describedby={offId(n, a)} data-off="">{a.label}</Button>)}
        {acts.filter((a) => !a.off && !a.run).map(act)}
      </>}
      why={<>
        <span className="need-rules flex min-w-0 items-center gap-inline">
          {why ? <Hint as="span" className="need-r min-w-0 text-right" data-rank="">{why}</Hint> : null}
          <RuleTip rule={n.rule} />
        </span>
        <WaitsOn n={n} />
      </>}>
      {ask ? <p className="need-x m-0"><Said text={ask} /></p> : null}
      {sub ? <p className={ask ? line : "need-x m-0"}><Said text={sub} /></p> : null}
      {notes.map((t, i) => (
        <p key={i} className={`${line} need-note`} data-note="">
          <Said text={t} />{n.state && t === n.state.says ? <> <RuleTip rule={n.state.rule} /></> : null}
        </p>
      ))}
      {state ? <p className={line} data-ask-state={state.state}>{state.label}: {state.says} <RuleTip rule={state.rule} /></p> : null}
      {n.repeated ? <p className={line} data-repeated=""><Said text={n.repeated.says} /> <RuleTip rule={n.repeated.rule} /></p> : null}
      {!ro && retried ? <RetriedLine r={retried} /> : null}
      {n.code ? null : offWhy}
    </FeedCard>
  );
}

// A switched-off reply's sentence, by its id: the reply names it as its description.
const offId = (n: Need, a: Act) => `off-${n.id}-${a.label}`.replace(/[^A-Za-z0-9_-]/g, "-");

// A ship ask's summary (STK-4844): what the `ship` deploys, each change's looks and who gave them, the config and
// workflow changes and the escapes so far, one line each, as the ask's own text holds them, worked out again while the
// ask stands (core.shipper `summary_now`), and when the ledger was read. Drawn in its card's box.
function ShipSummary({ lines, at }: { lines: string[]; at?: string | null }) {
  return (
    <div className="need-s grid gap-inline" data-ship-summary="">
      <span className="strong text-small font-semibold" data-summary-at={at || ""}>
        What this ship deploys{at ? `, as the ledger read at ${clockOf(at)}` : ""}
      </span>
      <ul className="m-0 grid gap-inline pl-card text-small">
        {lines.map((t, i) => <li key={i} data-summary-line=""><Said text={t.replace(/^- /, "")} /></li>)}
      </ul>
    </div>
  );
}

// Whom it waits on: their marks, at the card's foot, the sentence for a screen reader and on hover.
function WaitsOn({ n }: { n: Need }) {
  const names = (n.waits_on || []).map((p) => p.name), says = `Waits on ${orList(names)}.`;
  if (!names.length) return null;
  return (
    <span className="need-on may-who inline-flex shrink-0 gap-inline" data-waits-on={names.join(", ")} title={says}>
      <span className="sr-only">{says}</span>
      {names.map((name) => <Who key={name} name={name} mark />)}
    </span>
  );
}

// The rule forming from your answers that the item's word would count toward, or none: one never proposed counts
// nothing.
function formingOf(n: Need, forming?: Forming[]) {
  const f = n.forming && forming?.find((x) => !x.evidence && !x.playbook && x.word === n.forming!.word && x.klass === n.forming!.klass);
  return f && f.state !== "never" ? f : null;
}

// A rule forming from your answers, in the box of the item whose word would count toward it.
function FormingNote({ f }: { f: Forming }) {
  const left = f.of - f.count;
  const text = f.state === "open" ? `Proposed: ${f.title}. Its pull request waits for the owner's go.`
    : f.state === "ready" ? `Mandately proposes this on its next pass: ${f.title}.`
    : f.state === "deferred" ? `You said not now on ${f.title}. Your next same answer proposes it.`
    : `${f.count} of ${f.of} same answers: ${left === 1 ? "one more" : `${left} more`} and Mandately proposes the rule.`;
  return (
    <div className="need-s in-forming flex flex-wrap items-center gap-gap text-small text-muted" data-forming-note={f.rule}>
      <FormingCount f={f} words={f.state !== "forming"} /><span>{text}</span>
    </div>
  );
}

// A step: its command, as a shell line with Copy, to run on your own machine. The row's Run is the runner's way, which
// shows the same command and runs it on your yes.
function RunnerLine({ n }: { n: Need }) {
  const [copied, setCopied] = React.useState<"" | "yes" | "fail">("");
  const text = n.command || n.code || "";
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setCopied("yes"); } catch { setCopied("fail"); }
  };
  return (
    <div className="in-run grid gap-inline" data-runner="">
      <div className="code-line flex min-w-0 items-start gap-gap rounded-control border border-solid border-border bg-page py-inline pl-gap pr-inline">
        <code className="min-w-0 flex-1 self-center whitespace-pre-wrap font-code text-code" data-command="">
          <span aria-hidden="true" className="select-none text-muted">$ </span>{text}
        </code>
        <Button tone="ghost" data-copy="" onClick={() => void copy()}>{copied === "yes" ? "Copied" : "Copy"}</Button>
      </div>
      {copied === "fail" ? <Hint role="status">This browser kept the clipboard closed. Select the command and copy it.</Hint> : null}
    </div>
  );
}

// The other things an item offers: open it on the board, show its fix, rerun it, edit the Planner's draft on the issue
// page, Not now on a step, or a control the page leaves to another place.
function Action(p: ActProps) {
  const { a } = p, { session } = useSession();
  if (a.rerun) return <Rerun a={a} />;
  // the issue page opens its Planner's form ready to edit (`?edit=form`, today's `editIssue`), then drops the word
  if (a.form) return <LinkButton to={`/issues/${encodeURIComponent(a.form)}?edit=form`} data-edit-form={a.form}>{a.label}</LinkButton>;
  if (a.later) return <Later {...p} />;
  if (a.look) return <LinkButton to={`/looks/${encodeURIComponent(a.look)}`} data-look={a.look}>{a.label}</LinkButton>;
  if (a.run) return <RunStep {...p} />;
  if (a.retry) return <Retry {...p} />;
  if (a.answer) return <Answer a={a} />;
  if (a.show) return null;                // its steps are the row's Fold, The steps
  const link = session?.issue_link;
  return link
    ? <LinkButton href={link.replace("{ref}", encodeURIComponent(a.open || ""))} data-open={a.open}>{a.label}</LinkButton>
    : <Hint as="span" data-open={a.open}>{a.label}: {a.open}</Hint>;
}

// Rerun: a confirmation that says the sign-in is checked first, then the ask, kept on the ledger as you (POST
// /api/rerun). A refusal says why, and nothing was recorded. Once asked, a toast says so and the button stays, off,
// with `data-said` and the sentence as its description, as a word's does (kit/word.tsx), until the stack's next read
// draws the ask as the problem's note in the same sentence.
function Rerun({ a }: { a: Act }) {
  const saidId = React.useId();
  const { m, ask } = useAsk(() => api<{ said: string; at: string }>("/api/rerun", { issue: a.rerun }), (r) => {
    const i = r.said.indexOf(". ") + 1;               // its first sentence the title, the rest under it
    toasts.add(i > 1 ? { title: r.said.slice(0, i), description: r.said.slice(i + 1) } : { title: r.said });
  });
  if (m.data) {
    return (
      <div className={SAID} data-rerun={a.rerun}>
        <Button disabled data-said={clockOf(m.data.at)} aria-describedby={saidId}>{a.label}</Button>
        <span id={saidId} className="sr-only" data-rerun-said="">{m.data.said}</span>
      </div>
    );
  }
  return (
    <div className="word" data-rerun={a.rerun}>
      <Confirm label={a.label} question={a.does || ""} yes={a.label} title={`Rerun ${a.rerun}`} {...ask}
        refused={m.error?.message} />
    </div>
  );
}

// Try again now on an ask your board did not take: posted at once through the watch's own board connection (POST
// /api/ask-retry), then the Inbox is read again. What it did stays on the item, or above the list when the ask closed.
function Retry({ a, n, onRetried }: ActProps) {
  const m = useInPlace(() => api<Retried>("/api/ask-retry", { ask: a.retry }),
    (r) => onRetried?.(n.id, r), [], (e) => onRetried?.(n.id, { outcome: "error", text: e.message }));
  return <Button data-retry={a.retry} disabled={m.isPending} onClick={() => m.mutate()}>{a.label}</Button>;
}

// Run on a step, while your runner watches: a confirmation that names the command and the machine, then the ask, kept
// on the ledger as you (POST /api/step-run). Your runner takes it as your yes on its next look; this page runs nothing.
// Once asked, the button stays, off, with the sentence beside it, until your runner's reply lands on the step or the
// Run lapses; Take back withdraws it before your runner takes it (POST /api/step-run {withdraw}).
function RunStep({ a, n, onNote }: ActProps) {
  const client = useQueryClient();
  const [open, setOpen] = React.useState(false);
  const saidId = React.useId();
  const m = useMutation({
    mutationFn: () => api<{ says: string; at: string }>("/api/step-run", { step: n.issue }),
    meta: { inPlace: true },
    onSuccess: (r) => { w.reset(); onNote?.(r.says); setOpen(false); void client.invalidateQueries({ queryKey: ["/api/inbox"] }); },
  });
  const w = useInPlace(() => api<{ says: string }>("/api/step-run", { step: n.issue, withdraw: true }),
    (r) => { m.reset(); onNote?.(r.says); }, ["/api/inbox"]);
  const asked = w.isSuccess ? undefined : a.asked_at || m.data?.at;
  if (asked) {
    return (
      <div className={SAID} data-run={n.issue}>
        <Row>
          <Button disabled data-said={clockOf(asked)} aria-describedby={saidId}>{a.label}</Button>
          <Button data-run-withdraw={n.issue} disabled={w.isPending} onClick={() => w.mutate()}>{a.withdraw}</Button>
        </Row>
        <Hint as="span" id={saidId} data-run-said="">{w.error ? w.error.message : a.said || m.data?.says}</Hint>
      </div>
    );
  }
  return (
    <div className="word" data-run={n.issue}>
      <Confirm label={a.label} tone="primary" yes={a.label} title={`Run ${n.issue}`} open={open}
        onOpenChange={(o) => { setOpen(o); if (o) m.reset(); }} busy={m.isPending} onYes={() => m.mutate()}
        question={a.does || ""} refused={m.error?.message}>
        {n.command ? <code className="font-code text-code" data-run-command="">{n.command}</code> : null}
      </Confirm>
    </div>
  );
}

// What your runner did with each Run whose step has closed since, kept a day: one card each, the feed's own (`NeedRow`),
// its tag (Ran, Did not work, Not run), the step, its class, where and when it ran, the step's title, what the run did,
// the command that ran and Open on the board. A tab of the Inbox, so it never stands above what waits for you.
function Ran() {
  return (
    <Feed tab="ran">
      {({ ran }: { ran: Ran[] }) => (
        <Cards name="ran" items={ran}
          hooksOf={(r) => ({ "data-ran": r.issue, "data-result": r.result })}>
          {ran.length ? "Runs whose step has closed. Each stays here for a day after it ran."
            : "No Run from the page has closed a step in the last day."}
        </Cards>
      )}
    </Feed>
  );
}

// A section's own read (/api/inbox-<tab>), its skeleton the feed's.
function Feed<T>({ tab, children }: { tab: Tab; children: (d: T) => React.ReactNode }) {
  return <Part name={tab} read={useRead<Kept & T>(routeOf(tab))} shape={<FeedSkeleton n={2} />}>{children}</Part>;
}

// Ran from the page's cards and your deputy's: the line that says what the section keeps, then a card each, the feed's
// own (`NeedRow`) in its own hooks. Hooks: `[data-in-ran]` and `[data-ran-keep]`, `[data-in-deputy]` and
// `[data-deputy-keep]`.
function Cards<T extends Need>({ name, items, hooksOf, onNote, children }: Back & { name: "ran" | "deputy"; items: T[];
  hooksOf: (n: T) => Hooks; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 gap-stack" {...{ [`data-in-${name}`]: "" }}>
      <Hint {...{ [`data-${name}-keep`]: "" }}>{children}</Hint>
      {items.length ? (
        <div className={ITEMS}>
          {items.map((n) => <div key={n.id} className="contents" {...hooksOf(n)}><NeedRow n={n} onNote={onNote} /></div>)}
        </div>
      ) : null}
    </div>
  );
}

// Answer it, on an ask your deputy left for you: its own card in Blocked until you answer, shown and in view.
function Answer({ a }: { a: Act }) {
  const [, setTab] = useSearchParam("tab");
  const [, setAsk] = useSearchParam("ask");
  return <Button data-answer={a.answer} onClick={() => { setTab(null); setAsk(a.answer!); }}>{a.label}</Button>;
}

// What your deputy did for you in the last 7 days, and each older ask that still waits (STK-4985): one card per ask
// that went to it, newest first, the feed's own (`NeedRow`): its tag (Said <word>, Did not count, Left for you, With your deputy, Set back), the work and
// the ask's own issue, when and the class, the ask's head line, the line that decided it and what it checked, folded,
// then Open on the board, `hold` on a counted word while the work is open, and Answer it on an ask it left for you. The
// line over them says what Hold does and links the Record, which keeps the older acts (the owner's look of 2026-12-07).
function Deputy({ onNote }: Back) {
  return (
    <Feed tab="deputy">
      {({ deputy }: { deputy: { items: Need[] } | null }) => {
        const items = deputy?.items || [];
        return (
          <Cards name="deputy" items={items} onNote={onNote}
            hooksOf={(n) => ({ "data-deputy": n.issue, "data-state": n.tag })}>
            {items.length ? "Each ask that went to your deputy in the last 7 days, and any older one that still waits, newest first. "
              + "Hold, on a word it said, holds that work and sets your deputy back until its row in people.yml changes. It shows "
              + "while the work is open. "
              : "No ask went to your deputy in the last 7 days. "}
            Older acts are on the <AppLink to="/record/ledger?by=rule&q=deputy." data-deputy-record="">Record</AppLink>.
          </Cards>
        );
      }}
    </Feed>
  );
}

// Not now on a step: choose when it comes back, confirm, and it leaves the Inbox until then. Kept on the ledger as you;
// its due time still counts, so a late step is still asked about.
function Later({ a, n, onNote }: ActProps) {
  const choices = a.later || [];
  const [hours, setHours] = React.useState(choices[0]?.hours ?? 0);
  const pick = choices.find((c) => c.hours === hours) || choices[0];
  const { m, ask } = useAsk(() => api<{ says: string }>("/api/step", { step: n.issue, hours: pick.hours }),
    (r) => onNote?.(r.says), ["/api/inbox", "/api/words"]);
  return (
    <div className="word" data-later={n.issue}>
      <Confirm label={a.label} yes={a.label} title={`Not now on ${n.issue}`} {...ask}
        question={`Take ${n.issue} out of your Inbox until ${pick?.until_text}? Its due time still counts.`}
        refused={m.error?.message}>
        <NativeSelect aria-label={`How long ${n.issue} stays out of your Inbox`} value={String(hours)}
          onChange={(e) => setHours(Number(e.target.value))} options={choices.map((c) => [String(c.hours), `For ${c.label}`] as const)} />
      </Confirm>
    </div>
  );
}

// One word for several items: a release naming each one whose consent has every line its class needs, in the same card
// as every item (its head, its title, what it asks, its foot), so it reads as one more card.
function Batch({ b }: { b: NonNullable<Data["batch"]> }) {
  const rights = useRights();
  const head = b.head || `Release ${b.issues.length} ready`;
  return (
    <FeedCard className="batch" tag="Release" hooks={{ "data-batch": "" }} label={head}
      head={b.issues.map((k) => <IssueRef key={k} issue={k} className="text-small font-semibold" />)}
      aside={b.drafted ? <Hint as="span" data-by="">from Planner</Hint> : null} title={head}
      // its label, does and text as they are
      acts={<Word {...b} word="release" target={`${b.issues.length} issues`} issue={b.on}
        primary right={rights.rightOf("release")} keep={`inbox batch ${b.text}`} />}
      why={<RuleTip rule={b.rule} />}>
      <Hint small={false} className="need-x max-w-reading text-text"><Said text={b.hint} /></Hint>
    </FeedCard>
  );
}

// --- settles on its own ------------------------------------------------------------------------------------------------
function Settles() {
  return (
    <Feed tab="settles">
      {(d: { settles: Need[]; settles_line: string }) => (
        <>
          <Hint data-settles-line="">{d.settles_line}</Hint>
          {d.settles.length ? <div className={ITEMS}>{d.settles.map((n) => <NeedRow key={n.id} n={n} settles />)}</div> : null}
        </>
      )}
    </Feed>
  );
}

// A person who holds no right reads what waits for the owner, every reply switched off, each row naming whom it asks.
function TeamList({ t }: { t: NonNullable<Data["team"]> }) {
  const head = `What waits for ${t.name}`;
  return (
    <section className="in-sec grid min-w-0 gap-stack" data-in-team={t.person} aria-label={head}>
      <div className="in-team-h grid gap-inline">
        <h2 className="m-0 text-subheading">{head}</h2>
        <Hint data-in-read-only="">
          You hold no right in people.yml, so every reply is read only. Each item names whom it asks. <RuleTip rule={{ file: "people.yml", key: "roles" }} />
        </Hint>
      </div>
      {t.now.length ? (
        <FirstRows rows={t.now} first={FIRST}>
          {(shown, more) => <><div className={ITEMS}>{shown.map((n, i) => <NeedRow key={n.id} n={n} place={i + 1} ro />)}</div>{more}</>}
        </FirstRows>
      ) : <Hint>Nothing waits for {t.name}.</Hint>}
    </section>
  );
}

// How asks reach you: read from your rules, then the Inbox's rules as settings (STK-5766), each folded at rest.
function AsksSetup({ a }: { a: Data["asks"] }) {
  return (
    <section className="grid gap-stack" aria-label="How asks reach you" data-asks-setup="">
      <div className="flex flex-wrap items-center justify-between gap-gap">
        <h2 className="m-0 text-subheading">How asks reach you</h2>
        <FileLink path={a.file} data-open-file={a.file} className="text-small">Open {a.file}</FileLink>
      </div>
      <Card className="stack-s">
        {[a.shape, a.marked, a.kept, a.unposted].filter(Boolean).map((t, i) => <Hint key={i}><Said text={t!} /></Hint>)}
      </Card>
      <InboxRules file={a.file} />
    </section>
  );
}

// The Inbox's rules, each key of lifecycle.yml `asks` a setting (`asks.quiet`, the old form `reach` replaced, stays in
// Files): which asks reach a person and what a reply does to one, and the steps an agent's step tool refuses to file.
// A right's other words that answer its ask are a setting each, for every right your team names.
const ASKS = [["asks", "reach"], ["asks", "no_words"], ["asks", "closed_days"], ["asks", "roles"], ["asks", "tell", "role"],
  ["asks", "tell", "late_days"], ["asks", "tell", "quiet"]];
const STEPS = [["step", "refuse"], ["step", "conditions"]];
function InboxRules({ file }: { file: string }) {
  const named = Object.keys(useShownSession()?.rights || {}).filter((r) => r !== "owner" && r !== "anyone");   // rights alone
  const also = [...new Set(["release", "go", "ship", ...named])].map((r) => ["asks", "also", r]);
  const fold = (id: string, title: string, sub: string, keys: string[][]) => (
    <Fold id={`inbox ${id}`} title={title} sub={sub} hooks={{ "data-inbox-rules": id }}>
      {() => <Rules file={file} keys={keys} />}
    </Fold>
  );
  return (
    <>
      {fold("asks", "Change how asks reach you", "Which asks reach a person, and what a reply does to one.", [...ASKS, ...also])}
      {fold("steps", "Change what the step tool refuses", "The commands and the waits an agent's step for a person may not hold.", STEPS)}
    </>
  );
}
function Rules({ file, keys }: { file: string; keys: string[][] }) {
  const w = useWheres(file, keys);
  return (
    <Card className="gap-0 p-0 wide:p-0">
      <ReadOnlySays className="p-card wide:p-card-wide" />
      {keys.map((k) => (
        <div key={k.join(".")} className="min-w-0 border-0 border-t border-solid border-border p-card first:border-t-0 wide:p-card-wide">
          <Setting file={file} at={k} where={w.of(k)} error={w.error} keep={`inbox ${k.join(".")}`} whySaid
            title={k[1] === "also" ? `Other words that answer a ${k[2]} ask` : undefined} />
        </div>
      ))}
    </Card>
  );
}
