// Inbox (STK-2971; reworked to the canvas's AppInbox by STK-3714; UI2, UI5, UI12, UI31), on the kit: what waits for you,
// ranked, with the reason for each place, as a feed of one card per issue (the owner's look at the canvas, 2026-12-05):
// every card has the same parts in the same order, its kind, key, asker, class and age, its title, what it asks, the
// one box its kind needs, "If no answer: ...", and its replies with the reason for its place, its rule behind an info
// mark and whom it waits on; the releases ready together are one more card on top, and the watch week, a hold, an ask
// your board did not take and a person with no right each say so above the feed. Four tabs, kept in the address (`?tab=`): blocked until you answer, what settles on
// its own and when, the rules your answers are forming, and what your runner did with each Run whose step has closed
// since, kept a day; a fifth, Your deputy, for a person people.yml gives a deputy: each ask that went to it over the
// last 7 days, what it said or why it left it for you, the feed's card each (STK-4985). Each reply is a person's word (kit/word.tsx), kept on the
// ledger as you; several releases are one word; a step is handed to `mand runner steps` on your own machine, where its
// secret stays, and while that runner watches, Run asks it to run the step's command as your yes (POST /api/step-run),
// its reply shown on the step when it lands; Not now takes a step out of the Inbox until a time you choose (POST
// /api/step); a run that failed on the
// model's sign-in says what broke and how to fix it, and Rerun starts it again once the sign-in is proven (POST
// /api/rerun); an ask your board did not take can be posted again at once (POST /api/ask-retry). Everything comes from
// /api/inbox (cli/inbox.py) and /api/forming; what the system cannot do yet is drawn off with the issue that builds it.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Fold } from "@/kit/advanced";
import { Confirm } from "@/kit/confirm";
import { FeedCard, FeedDue, RuleTip } from "@/kit/feed-card";
import { Button, NativeSelect } from "@/kit/controls";
import { FirstRows } from "@/kit/first-rows";
import { FormingCount, FormingPanel, formingN, useForming, type Forming } from "@/kit/forming";
import { AppLink, FileLink, LinkButton } from "@/kit/link";
import { toasts } from "@/kit/overlays";
import { ReadScreen, type Kept } from "@/kit/page";
import { Banner, Card, ClassBadge, Hint, IssueRef, NotBuilt, NotRead, Row, Said, Status, Tabs, type Rule } from "@/kit/parts";
import { Who } from "@/kit/people";
import { Allow, Word } from "@/kit/word";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useSession } from "@/lib/session";
import { clockOf, orList } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Reply = { word: string; text: string; label: string; does?: string; issue: string; primary?: boolean; said_at?: string | null };
type Act = { label: string; open?: string; not_built?: string; rerun?: string; does?: string; form?: string;
  later?: { hours: number; label: string; until_text: string }[]; retry?: string; off?: string; show?: string;
  run?: string; runner?: string; asked_at?: string; said?: string; withdraw?: string; look?: string; answer?: string };
type Need = {
  id: string; kind: string; tag: string; tone: string; issue: string; title?: string | null; klass?: string | null;
  klass_name?: string | null; age?: string | null; text?: string | null; sub?: string | null;
  by?: { name: string; kind?: "person" | "agent" } | null; none?: string | null; waits_on?: { name: string }[];
  notes?: string[]; code?: string | null; command?: string | null; fix?: string | null; words: Reply[];
  appetite?: { issue: string; does: string } | null; acts: Act[]; rank?: string; when_text?: string; rule?: Rule | null;
  forming?: { word: string; klass: string } | null;
  state?: { state: string; label: string; says: string; rule: Rule } | null;
  deadline?: { text: string; rule: Rule; none?: boolean } | null; repeated?: { says: string; rule: Rule } | null;
  summary?: string[] | null; summary_at?: string | null;
  decided?: string | null; checked?: string | null; also?: string | null;
  failed?: { title: string; says: string; see: string } | null;
  sends?: string | null;
};
type Data = Kept & {
  counts: { now: number; settles: number };
  now: Need[]; settles: Need[]; clear?: string | null; settles_line: string;
  watch?: { line: string } | null; hold?: { by: string; at: string } | null;
  batch?: { head?: string; hint: string; label: string; does: string; on: string; text: string; issues: string[];
    drafted?: boolean; rule?: Rule } | null;
  team?: { person: string; name: string; now: Need[] } | null;
  ran?: (Need & { result: string; at: string; says: string })[];
  deputy?: { items: Need[]; count: number } | null;
  asks: { file: string; shape?: string; marked?: string; kept?: string; unposted?: string };
  rules?: { watch?: Rule; hold?: Rule; rank?: Rule };
};
type Retried = { outcome: string; text: string };

const TAB = ["now", "settles", "forming", "ran", "deputy"] as const;
type Tab = typeof TAB[number];
const FIRST = 5;                         // the asks and problems shown at rest, the most urgent first (the sweep's rule 4)
const NAMES: Record<Tab, string> = { now: "Blocked until you answer", settles: "Settles on its own", forming: "Rules forming",
  ran: "Ran from the page", deputy: "Your deputy" };
const LEAD = "Ranked, so the top blocks work first. Each reply is a button: your word is kept on the ledger as you, and Mandately records it on its next pass. Nothing is posted on your board.";

export default function Inbox(_: ScreenProps) {
  const forming = useForming();
  const [tabParam, setTab] = useSearchParam("tab");
  const [askParam, setAsk] = useSearchParam("ask");
  const picked: Tab = (TAB as readonly string[]).includes(tabParam || "") ? tabParam as Tab : "now";
  const [note, setNote] = React.useState("");
  const [retried, setRetried] = React.useState<Record<string, Retried>>({});
  return (
    // the read and its Read again in one box, as today's `[data-inbox]` held them
    <ReadScreen<Data> route="/api/inbox" kicker="Inbox" title="What waits for you" lead={LEAD}
      localLead="Ranked, so the top blocks work first. Each reply is a button." notRead={<><NotRead card /><FormingPanel /></>}
      hook="inbox" className="inbox" again="in-read" skeleton={8}>
      {(d, read) => {
        const tab: Tab = picked === "deputy" && !d.deputy ? "now" : picked;
        const n = formingN(forming.data);
        const tabs = [
          { value: "now" as const, label: NAMES.now, count: d.counts.now },
          { value: "settles" as const, label: NAMES.settles, count: d.counts.settles },
          { value: "forming" as const, label: <>{NAMES.forming}<span className="count text-muted" data-forming-n="">{n === null ? "" : ` ${n}`}</span></> },
          { value: "ran" as const, label: NAMES.ran, count: d.ran?.length ?? 0 },
          ...(d.deputy ? [{ value: "deputy" as const, label: NAMES.deputy, count: d.deputy.count || undefined }] : []),   // a count only while one it left waits on you (the owner, 2026-12-06)
        ];
        return (
          <div className="grid min-w-0 gap-card">
            {note ? <p className="posted m-0 text-small text-accent" role="status" data-in-note="">{note}</p> : null}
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
              <Tabs label="Your inbox" value={tab} onValueChange={(v) => { setAsk(null); setTab(v === "now" ? null : v); }} tabs={tabs}>
                <div className="in-panel grid min-w-0 gap-stack" role="tabpanel" aria-label={NAMES[tab]} data-panel={tab}>
                  {tab === "settles" ? <Settles d={d} />
                    : tab === "forming" ? <div className="in-forming-tab"><FormingPanel /></div>
                    : tab === "ran" ? <Ran ran={d.ran ?? []} />
                    : tab === "deputy" && d.deputy ? <Deputy items={d.deputy.items} onNote={setNote} />
                    : <Now d={d} retried={retried} forming={forming.data?.forming} onNote={setNote} ask={askParam}
                        onRetried={(id, r) => void read.refetch().then(() => setRetried((x) => ({ ...x, [id]: r })))} />}
                </div>
              </Tabs>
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
function Now({ d, retried, forming, onNote, onRetried, ask }: { d: Data; retried: Record<string, Retried>; forming?: Forming[];
  onNote: (says: string) => void; onRetried: (id: string, r: Retried) => void; ask?: string | null }) {
  const at = ask ? d.now.findIndex((n) => n.id === ask) : -1;      // Answer it on Your deputy: its card, shown and in view
  React.useEffect(() => {
    if (at >= 0) document.querySelector(`[data-need="${CSS.escape(ask!)}"]`)?.scrollIntoView({ block: "start" });
  }, [ask, at]);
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
    <>
      {gone}
      {d.batch ? <Batch b={d.batch} /> : null}
      <Hint className="in-order" data-in-order="">
        Ranked: problems first, then what blocks the most work, then the impact class and the longest wait. <RuleTip rule={d.rules?.rank} />
      </Hint>
      <FirstRows rows={d.now} first={Math.max(FIRST, at + 1)}>
        {(shown, more) => (
          <>
            <div className="in-items grid min-w-0 gap-card" data-in-list="">
              {shown.map((n, i) => <NeedRow key={n.id} n={n} place={i + 1} retried={retried[n.id]} forming={forming}
                onNote={onNote} onRetried={onRetried} />)}
            </div>
            {more}
          </>
        )}
      </FirstRows>
    </>
  );
}

function RetriedLine({ r }: { r: Retried }) {
  const bad = r.outcome === "refused" || r.outcome === "error";
  return bad ? <Status tone="bad" data-retried={r.outcome}>{r.text}</Status>
    : <p className="posted m-0 text-small text-accent" role="status" data-retried={r.outcome}>{r.text}</p>;
}

// An ask your board did not take: posted again on each pass, or now.
function Unposted({ items }: { items: Need[] }) {
  const keys = items.filter((n) => n.acts.some((a) => a.retry)).map((n) => n.issue);
  if (!keys.length) return null;
  return (
    <Banner tone="warn" data-in-unposted="" aria-label="Asks your board did not take"
      title={keys.length === 1 ? "Your board did not take this ask, so it is only here." : `Your board did not take ${keys.length} asks, so they are only here.`}>
      <Hint small={false}>Mandately posts {keys.length === 1 ? "it" : "each"} again on each pass, or press Try again now on {orList(keys)}.</Hint>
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
function NeedRow({ n, place, settles, ro, retried, forming, onNote, onRetried }: {
  n: Need; place?: number; settles?: boolean; ro?: boolean; retried?: Retried; forming?: Forming[];
  onNote?: (says: string) => void; onRetried?: (id: string, r: Retried) => void;
}) {
  const rights = useRights();
  const notes = n.notes || [];
  const state = n.state && n.state.state !== "open" && !notes.includes(n.state.says) ? n.state : null;
  const why = settles ? n.when_text : n.rank === `waiting ${n.age}` ? "" : n.rank;
  const title = n.title || n.text || "";
  const ask = n.title && n.text !== n.title ? n.text || "" : "";
  const sub = n.sub && !(n.by && n.sub === `Asked by ${n.by.name}.`) ? n.sub : "";   // an agent's ask: its asker, in the head
  const f = formingOf(n, forming);
  const due = n.deadline && !n.deadline.none ? n.deadline : null;
  const offs = ro ? [] : n.acts.filter((a) => a.off);
  const offWhy = offs.map((a) => <Hint key={a.label} id={offId(n, a)} data-off-why=""><Said text={a.off!} /></Hint>);
  const act = (a: Act, i: number) => <Action key={i} a={a} n={n} onNote={onNote} onRetried={onRetried} />;
  const line = "need-s m-0 text-small text-muted";
  return (
    <FeedCard tag={n.tag} tone={n.tone === "prob" ? "bad" : "accent"}
      hooks={{ "data-need": n.id, "data-kind": n.kind, "data-place": place ? String(place) : undefined }}
      label={`${n.tag} ${n.issue}${title && title !== n.issue ? `: ${title}` : ""}`}
      head={<><IssueRef issue={n.issue} className="text-small font-semibold" />{n.also ? <IssueRef issue={n.also} className="text-small" /> : null}</>}
      aside={<>
        {n.by ? <Hint as="span" data-by="">from {n.by.name}</Hint> : null}
        {n.klass_name ? <ClassBadge name={n.klass_name} letter={n.klass} /> : null}
        {n.age ? <Hint as="span" data-age="">{n.age}</Hint> : null}
      </>}
      title={title && title !== n.issue ? <Said text={title} /> : null}
      banner={n.failed ? (                   // a step's last run that did not work: it stands out, over the command to run
        <Banner quiet tone="bad" className="need-failed max-w-reading" data-failed={n.issue} title={n.failed.title}>
          <p className="m-0"><Said text={n.failed.says} /></p>
          <p className="m-0"><Said text={n.failed.see} /></p>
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
        {ro ? null : n.acts.filter((a) => a.run).map(act)}
        {n.words.map((w) => (ro
          ? <div key={w.text} className="word" data-word={w.word}><Button disabled>{w.label}</Button></div>
          : <Word key={w.text} word={w.text} label={w.label} target={n.issue} does={w.does} issue={w.issue} text={w.text}
            primary={w.primary} right={rights.rightOf(w.word)} said={w.said_at} keep={`inbox ${n.id}`} />))}
        {n.appetite && !ro ? <Allow issue={n.appetite.issue} does={n.appetite.does} target={n.issue} keep="inbox appetite" /> : null}
        {offs.map((a) => <Button key={a.label} disabled aria-describedby={offId(n, a)} data-off="">{a.label}</Button>)}
        {ro ? null : n.acts.filter((a) => !a.off && !a.run).map(act)}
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
        {at ? `What this ship deploys, as the ledger read at ${clockOf(at)}` : "What this ship deploys"}
      </span>
      <ul className="m-0 grid gap-inline pl-card text-small">
        {lines.map((t, i) => <li key={i} data-summary-line=""><Said text={t.replace(/^- /, "")} /></li>)}
      </ul>
    </div>
  );
}

// Whom it waits on: their marks, at the card's foot, the sentence for a screen reader and on hover.
function WaitsOn({ n }: { n: Need }) {
  const names = (n.waits_on || []).map((p) => p.name);
  if (!names.length) return null;
  return (
    <span className="need-on may-who inline-flex shrink-0 gap-inline" data-waits-on={names.join(", ")} title={`Waits on ${orList(names)}.`}>
      <span className="sr-only">Waits on {orList(names)}.</span>
      {names.map((name) => <Who key={name} name={name} mark />)}
    </span>
  );
}

// The rule forming from your answers that the item's word would count toward, or none: one never proposed counts
// nothing.
function formingOf(n: Need, forming?: Forming[]): Forming | null {
  if (!n.forming || !forming) return null;
  const f = forming.find((x) => !x.evidence && !x.playbook && x.word === n.forming!.word && x.klass === n.forming!.klass);
  return f && f.state !== "never" ? f : null;
}

// A rule forming from your answers, in the box of the item whose word would count toward it.
function FormingNote({ f }: { f: Forming }) {
  const text = f.state === "open" ? `Proposed: ${f.title}. Its pull request waits for the owner's go.`
    : f.state === "ready" ? `Mandately proposes this on its next pass: ${f.title}.`
    : f.state === "deferred" ? `You said not now on ${f.title}. Your next same answer proposes it.`
    : `${f.count} of ${f.of} same answers: ${f.of - f.count === 1 ? "one more" : `${f.of - f.count} more`} and Mandately proposes the rule.`;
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
        <code className="min-w-0 flex-1 self-center whitespace-pre-wrap font-code text-code [overflow-wrap:anywhere]" data-command="">
          <span aria-hidden="true" className="select-none text-muted">$ </span>{text}
        </code>
        <Button tone="ghost" data-copy="" onClick={() => void copy()}>{copied === "yes" ? "Copied" : "Copy"}</Button>
      </div>
      {copied === "fail" ? <Hint role="status">This browser kept the clipboard closed. Select the command and copy it.</Hint> : null}
    </div>
  );
}

// The other things an item offers: open it on the board, show its fix, rerun it, edit the Planner's draft on the issue
// page, Not now on a step, a control the page leaves to another place, or a control not built yet with its issue.
function Action({ a, n, onNote, onRetried }: { a: Act; n: Need;
  onNote?: (says: string) => void; onRetried?: (id: string, r: Retried) => void }) {
  const { session } = useSession();
  if (a.not_built) return <NotBuilt label={a.label} keyName={a.not_built} tone="quiet" />;
  if (a.rerun) return <Rerun a={a} />;
  if (a.form) {
    // the issue page opens its Planner's form ready to edit (`?edit=form`, today's `editIssue`), then drops the word
    return <AppLink to={`/issues/${encodeURIComponent(a.form)}?edit=form`} data-edit-form={a.form}
      className="btn inline-flex min-h-control items-center rounded-button border border-solid border-input-border bg-card px-card text-small font-medium text-text no-underline hovered:border-text">{a.label}</AppLink>;
  }
  if (a.later) return <Later a={a} n={n} onNote={onNote} />;
  if (a.look) return <LinkButton to={`/looks/${encodeURIComponent(a.look)}`} data-look={a.look}>{a.label}</LinkButton>;
  if (a.run) return <RunStep a={a} n={n} onNote={onNote} />;
  if (a.retry) return <Retry a={a} n={n} onRetried={onRetried} />;
  if (a.answer) return <Answer a={a} />;
  if (a.show) return null;                // its steps are the row's Fold, The steps
  const link = session?.issue_link;
  return link
    ? <a className="btn inline-flex min-h-control items-center rounded-button border border-solid border-input-border bg-card px-card text-small font-medium text-text no-underline hovered:border-text"
      href={link.replace("{ref}", encodeURIComponent(a.open || ""))} target="_blank" rel="noopener noreferrer" data-open={a.open}>{a.label}</a>
    : <Hint as="span" data-open={a.open}>{a.label}: {a.open}</Hint>;
}

// Rerun: a confirmation that says the sign-in is checked first, then the ask, kept on the ledger as you (POST
// /api/rerun). A refusal says why, and nothing was recorded. Once asked, a toast says so and the button stays, off,
// with `data-said` and the sentence as its description, as a word's does (kit/word.tsx), until the stack's next read
// draws the ask as the problem's note in the same sentence.
function Rerun({ a }: { a: Act }) {
  const [open, setOpen] = React.useState(false);
  const saidId = React.useId();
  const m = useMutation({
    mutationFn: () => api<{ said: string; at: string }>("/api/rerun", { issue: a.rerun }),
    meta: { inPlace: true },
    onSuccess: (r) => {
      const i = r.said.indexOf(". ");                 // its first sentence the title, the rest under it
      toasts.add({ title: i > 0 ? r.said.slice(0, i + 1) : r.said, description: i > 0 ? r.said.slice(i + 2) : undefined });
    },
    onSettled: () => setOpen(false),
  });
  if (m.data) {
    return (
      <div className="word grid justify-items-start gap-inline" data-rerun={a.rerun}>
        <Button disabled data-said={clockOf(m.data.at)} aria-describedby={saidId}>{a.label}</Button>
        <span id={saidId} className="sr-only" data-rerun-said="">{m.data.said}</span>
      </div>
    );
  }
  return (
    <div className="word" data-rerun={a.rerun}>
      <Confirm label={a.label} question={a.does || ""} yes={a.label} title={`Rerun ${a.rerun}`} open={open}
        onOpenChange={(o) => { setOpen(o); if (o) m.reset(); }} busy={m.isPending} onYes={() => m.mutate()}
        refused={m.error?.message} />
    </div>
  );
}

// Try again now on an ask your board did not take: posted at once through the watch's own board connection (POST
// /api/ask-retry), then the Inbox is read again. What it did stays on the item, or above the list when the ask closed.
function Retry({ a, n, onRetried }: { a: Act; n: Need; onRetried?: (id: string, r: Retried) => void }) {
  const m = useMutation({
    mutationFn: () => api<{ outcome: string; text: string }>("/api/ask-retry", { ask: a.retry }),
    meta: { inPlace: true },
    onSuccess: (r) => onRetried?.(n.id, { outcome: r.outcome, text: r.text }),
    onError: (e: Error) => onRetried?.(n.id, { outcome: "error", text: e.message }),
  });
  return <Button data-retry={a.retry} disabled={m.isPending} onClick={() => m.mutate()}>{a.label}</Button>;
}

// Run on a step, while your runner watches: a confirmation that names the command and the machine, then the ask, kept
// on the ledger as you (POST /api/step-run). Your runner takes it as your yes on its next look; this page runs nothing.
// Once asked, the button stays, off, with the sentence beside it, until your runner's reply lands on the step or the
// Run lapses; Take back withdraws it before your runner takes it (POST /api/step-run {withdraw}).
function RunStep({ a, n, onNote }: { a: Act; n: Need; onNote?: (says: string) => void }) {
  const client = useQueryClient();
  const [open, setOpen] = React.useState(false);
  const saidId = React.useId();
  const m = useMutation({
    mutationFn: () => api<{ says: string; at: string }>("/api/step-run", { step: n.issue }),
    meta: { inPlace: true },
    onSuccess: (r) => { w.reset(); onNote?.(r.says); setOpen(false); void client.invalidateQueries({ queryKey: ["/api/inbox"] }); },
  });
  const w = useMutation({
    mutationFn: () => api<{ says: string }>("/api/step-run", { step: n.issue, withdraw: true }),
    meta: { inPlace: true },
    onSuccess: (r) => { m.reset(); onNote?.(r.says); void client.invalidateQueries({ queryKey: ["/api/inbox"] }); },
  });
  const asked = w.isSuccess ? undefined : a.asked_at || m.data?.at;
  if (asked) {
    return (
      <div className="word grid justify-items-start gap-inline" data-run={n.issue}>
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
        {n.command ? <code className="font-code text-code break-all" data-run-command="">{n.command}</code> : null}
      </Confirm>
    </div>
  );
}

// What your runner did with each Run whose step has closed since, kept a day: one card each, the feed's own (`NeedRow`),
// its tag (Ran, Did not work, Not run), the step, its class, where and when it ran, the step's title, what the run did,
// the command that ran and Open on the board. A tab of the Inbox, so it never stands above what waits for you.
function Ran({ ran }: { ran: NonNullable<Data["ran"]> }) {
  return (
    <div className="grid min-w-0 gap-stack" data-in-ran="">
      <Hint as="p" className="m-0" data-ran-keep="">
        {ran.length ? "Runs whose step has closed. Each stays here for a day after it ran."
          : "No Run from the page has closed a step in the last day."}
      </Hint>
      {ran.length ? (
        <div className="in-items grid min-w-0 gap-card">
          {ran.map((r) => <div key={r.id} className="contents" data-ran={r.issue} data-result={r.result}><NeedRow n={r} /></div>)}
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
function Deputy({ items, onNote }: { items: Need[]; onNote: (says: string) => void }) {
  return (
    <div className="grid min-w-0 gap-stack" data-in-deputy="">
      <Hint as="p" className="m-0" data-deputy-keep="">
        {items.length ? "Each ask that went to your deputy in the last 7 days, and any older one that still waits, newest first. "
          + "Hold, on a word it said, holds that work and sets your deputy back until its row in people.yml changes. It shows "
          + "while the work is open. "
          : "No ask went to your deputy in the last 7 days. "}
        Older acts are on the <AppLink to="/record/ledger?by=rule&q=deputy." data-deputy-record="">Record</AppLink>.
      </Hint>
      {items.length ? (
        <div className="in-items grid min-w-0 gap-card">
          {items.map((n) => <div key={n.id} className="contents" data-deputy={n.issue} data-state={n.tag}><NeedRow n={n} onNote={onNote} /></div>)}
        </div>
      ) : null}
    </div>
  );
}

// Not now on a step: choose when it comes back, confirm, and it leaves the Inbox until then. Kept on the ledger as you;
// its due time still counts, so a late step is still asked about.
function Later({ a, n, onNote }: { a: Act; n: Need; onNote?: (says: string) => void }) {
  const client = useQueryClient();
  const choices = a.later || [];
  const [open, setOpen] = React.useState(false);
  const [hours, setHours] = React.useState(choices[0]?.hours ?? 0);
  const pick = choices.find((c) => c.hours === hours) || choices[0];
  const m = useMutation({
    mutationFn: () => api<{ says: string }>("/api/step", { step: n.issue, hours: pick.hours }),
    meta: { inPlace: true },
    onSuccess: (r) => { onNote?.(r.says); setOpen(false); void client.invalidateQueries({ queryKey: ["/api/inbox"] });
      void client.invalidateQueries({ queryKey: ["/api/words"] }); },
    onError: () => setOpen(false),
  });
  return (
    <div className="word" data-later={n.issue}>
      <Confirm label={a.label} yes={a.label} title={`Not now on ${n.issue}`} open={open}
        onOpenChange={(o) => { setOpen(o); if (o) m.reset(); }} busy={m.isPending} onYes={() => m.mutate()}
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
      acts={<Word word="release" label={b.label} target={`${b.issues.length} issues`} does={b.does} issue={b.on} text={b.text}
        primary right={rights.rightOf("release")} keep={`inbox batch ${b.text}`} />}
      why={<RuleTip rule={b.rule} />}>
      <Hint small={false} className="need-x max-w-reading text-text"><Said text={b.hint} /></Hint>
    </FeedCard>
  );
}

// --- settles on its own ------------------------------------------------------------------------------------------------
function Settles({ d }: { d: Data }) {
  return (
    <>
      <Hint data-settles-line="">{d.settles_line}</Hint>
      {d.settles.length ? <div className="in-items grid min-w-0 gap-card">{d.settles.map((n) => <NeedRow key={n.id} n={n} settles />)}</div> : null}
    </>
  );
}

// A person who holds no right reads what waits for the owner, every reply switched off, each row naming whom it asks.
function TeamList({ t }: { t: NonNullable<Data["team"]> }) {
  return (
    <section className="in-sec grid min-w-0 gap-stack" data-in-team={t.person} aria-label={`What waits for ${t.name}`}>
      <div className="in-team-h grid gap-inline">
        <h2 className="m-0 text-subheading">What waits for {t.name}</h2>
        <Hint data-in-read-only="">
          You hold no right in people.yml, so every reply is read only. Each item names whom it asks. <RuleTip rule={{ file: "people.yml", key: "roles" }} />
        </Hint>
      </div>
      {t.now.length ? (
        <FirstRows rows={t.now} first={FIRST}>
          {(shown, more) => <><div className="in-items grid min-w-0 gap-card">{shown.map((n, i) => <NeedRow key={n.id} n={n} place={i + 1} ro />)}</div>{more}</>}
        </FirstRows>
      ) : <Hint>Nothing waits for {t.name}.</Hint>}
    </section>
  );
}

// How asks reach you: read from your rules; changed in the file's own page.
function AsksSetup({ a }: { a: Data["asks"] }) {
  return (
    <section className="grid gap-stack" aria-label="How asks reach you" data-asks-setup="">
      <div className="flex flex-wrap items-center justify-between gap-gap">
        <h2 className="m-0 text-subheading">How asks reach you</h2>
        <FileLink path={a.file} data-open-file={a.file} className="text-small">Open {a.file}</FileLink>
      </div>
      <Card className={cn("stack-s")}>
        {[a.shape, a.marked, a.kept, a.unposted].filter(Boolean).map((t, i) => <Hint key={i}><Said text={t!} /></Hint>)}
      </Card>
    </section>
  );
}
