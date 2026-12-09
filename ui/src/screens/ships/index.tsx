// Work > Ships (the canvas's AppShips, redrawn on the Work pages' one pattern, STK-5188): a line of numbers, then what
// needs a word on top (a train that departed, with its candidates and the ship ask; a ship that failed, with roll back
// or roll forward as a person's word; a preflight that failed), then the next departure, when it leaves and how many
// requests ride it, beside the deploys per week, then every train by the week it left, each week a group that folds.
// A train is one line: its number, its state, its preflight, deploy and live check as three segments (a failed one
// dashed, and said in words on the line), where it went, its requests and when it left; its chevron opens what failed
// and why, each step's checks with the rule it reads, who said ship, its requests and changes, its run and its issue.
// The daily departure asks once for everything merged. Everything comes from /api/ships (cli/ships.py), read from the
// ledger as of the time it says; mand admin with no stack says it is not read.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { FirstRows } from "@/kit/first-rows";
import { WeekBars } from "@/kit/figures";
import { Groups, OpenRow, Summary, type Figure, type Group } from "@/kit/groups";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Card, Chip, Hint, IssueRef, Row, RuleRef, RuleRefs, Said, type Rule, type Tone } from "@/kit/parts";
import { Word } from "@/kit/word";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { useSession } from "@/lib/session";
import { byWeek } from "@/lib/weeks";
import { andList, clockOf, clockOrDay, dayOf, isToday, orList, pluralOf, whenShort } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Step = { step: string; result: string; at?: string | null; said?: string | null; rule?: Rule;
  checks?: { check: string; result: string; detail?: string }[] };
type Place = { place: string; repo?: string; state?: string; steps: Step[]; deployed?: boolean; workflow?: string | null; why?: string | null;
  rule?: Rule; sha?: string | null; pin?: string; waits?: boolean; issue?: string | null; run?: string | null;
  candidate?: { state: string; box?: string | null; read_by?: string | null; said?: string | null; rule?: Rule } | null };
type ShipWord = { word: string; label: string; does: string; issue: string; text: string; primary?: boolean; said_at?: string | null };
type Failed = { id: string; n: number; repos: string[]; at: string; places: Place[]; why?: string | null; changes: string[];
  issue: string; words: ShipWord[]; none?: string | null };
type Departed = { id: string; state: string; when: string; at: string; pin: Record<string, string>; changes: string[];
  issues?: Record<string, string>; asks: { issue: string; text: string; said_at?: string | null }[]; places: Place[]; checked?: boolean;
  rules: Record<string, Rule | undefined>; on?: string; words?: ShipWord[]; held_out?: string | null; repin_rule?: Rule };
type Train = { id: string; n: number; state: string; at: string; changes: string[]; requests: string[]; issues: Record<string, string>;
  word: { by?: string | null; issue?: string | null; at?: string | null }; places: Place[]; pin: Record<string, string>;
  rolled: { word: string }[]; rule?: Rule; state_rule?: Rule; stopped_by?: "superseded" | "held" | "shipped_elsewhere" | null };
type Next = { changes: string[]; requests?: { key: string; class?: string | null }[];
  departure?: { at: string; every?: string | null; time?: string | null } | null; ask?: { issue: string } | null; control?: string | null;
  preflight?: string[]; preflight_runs?: string[]; deploy: { workflow?: string | null; repo: string }[]; live: string[]; rules: Record<string, Rule | undefined> };
type Data = Kept & { departed?: Departed[]; failed: Failed[]; preflight: Failed[]; next?: Next | null; trains: Train[];
  older?: number; deploys: { weeks: { week: string; n: number }[]; rule?: Rule }; rules: { issue?: Rule; train?: Rule } };

// What stopped a stopped train (core/shipper.py `superseded`, `held`, `gone`), as the list says it.
const STOPPED_BY = { superseded: "stopped: a later train took it", held: "stopped: held", shipped_elsewhere: "stopped: shipped by another deploy" } as const;
const RESULT: Record<string, [Tone, string]> = { passed: ["ok", "passed"], failed: ["bad", "failed"], waits: ["warn", "waits"], none: ["neutral", "none set"] };
const DEPARTED: Record<string, [Tone, string]> = { checking: ["warn", "Candidate checking"], passed: ["ok", "Candidate passed"], failed: ["bad", "Candidate failed"] };
const FEW = 6;
// A card's small heading, in capitals, as the Work pages draw it (STK-5188)
const LABEL = "m-0 font-text text-label font-semibold uppercase text-muted";
// Words beside a button, centred on its line (a Word that asks grows under its button; these stay on the button's line)
const BESIDE = "flex min-h-control min-w-0 flex-wrap items-center gap-x-card gap-y-inline";
// The list's column heads, laid out as a row lays out its parts: the lead after the chevron, then each part's width
const UNDER_CHEVRON = "ps-[calc(var(--spacing-control)-var(--spacing-inline)+var(--spacing-gap))]";
const SHOWN = 8;                // the next departure's requests named on its card; the rest are counted
const LISTED = 12;              // an opened train's requests named in its sentence; the rest are counted

const at = (iso?: string | null) => clockOrDay(iso, { month: "short" }, " ");
const trainName = (n: number, place?: string) => `Train ${n}${place ? ` · ${place}` : ""}`;
const keys = (xs: string[], sep = ", ") => xs.map((x, i) => <React.Fragment key={x}>{i ? sep : ""}<IssueRef issue={x} /></React.Fragment>);

export default function Ships(_: ScreenProps) {
  return (
    <ReadScreen<Data> route="/api/ships" kicker="Work" title="Ships" localLead="Each train from main to your users."
      lead="Each train from main to your users, the newest first. A failed live check offers roll back or roll forward."
      hook="ships" className="ships" again="ships-read" skeleton={6}>
      {(d) => (
        <>
          <Summary figures={figures(d)} />
          {(d.departed || []).map((t) => <DepartedCard key={t.id} t={t} />)}
          {d.failed.map((f) => <FailedCard key={f.id} f={f} />)}
          {d.preflight.map((f) => <PreflightBanner key={f.id} f={f} />)}
          <div className="sp-top grid min-w-0 gap-card roomy:grid-cols-[3fr_2fr]" data-ships-top="">
            <NextCard n={d.next} departed={(d.departed || []).length > 0} />
            <Card className="sp-deploys content-start" aria-label="Deploys per week" data-deploys="">
              <h2 className={LABEL}>Deploys per week</h2>
              <WeekBars label="Deploys per week" bars={d.deploys.weeks.map((w) => ({ key: w.week, label: w.week.replace(/^W/, "Week "),
                value: String(w.n), share: w.n / Math.max(1, ...d.deploys.weeks.map((x) => x.n)), aria: `${w.week}: ${w.n}`,
                hooks: { "data-week": w.week } }))} />
              <Row><RuleRef rule={d.deploys.rule} /></Row>
            </Card>
          </div>
          <Trains d={d} />
        </>
      )}
    </ReadScreen>
  );
}

// The line of numbers: how many requests ride the next departure, how many of the trains listed failed, and the deploys
// of this week so far.
function figures(d: Data): Figure[] {
  const riding = d.next?.requests?.length ?? 0;
  const failed = d.trains.filter((t) => t.state === "failed").length;
  const week = d.deploys.weeks[d.deploys.weeks.length - 1]?.n ?? 0;
  const out: Figure[] = [{ n: riding, words: riding === 1 ? "request rides the next departure" : "requests ride the next departure",
    hooks: { "data-figure": "next" } }];
  if (d.trains.length) {
    const of = d.older ? `of the last ${pluralOf(d.trains.length, "train", "trains")} failed` : `of ${pluralOf(d.trains.length, "train", "trains")} failed`;
    out.push({ n: failed, words: of, tone: failed ? "warn" : undefined, hooks: { "data-figure": "failed" } });
  }
  out.push({ n: week, words: week === 1 ? "deploy this week" : "deploys this week", hooks: { "data-figure": "deploys" } });
  return out;
}

// A train's changes as chips, the first few, then "Show all N" (the kit's FirstRows).
function Changes({ xs }: { xs: string[] }) {
  if (!xs.length) return null;
  return (
    <div className="sp-changes grid justify-items-start gap-gap" data-changes="">
      <FirstRows rows={xs} first={FEW}>
        {(shown, more) => (
          <>
            <span className="chips flex flex-wrap gap-inline" role="list" aria-label="Its changes">
              {shown.map((c) => <Chip key={c} role="listitem">{c}</Chip>)}
            </span>
            {more}
          </>
        )}
      </FirstRows>
    </div>
  );
}

function StepLine({ s, place }: { s: Step; place?: Place }) {
  const [tone, said] = RESULT[s.result] || RESULT.none;
  const text = s.step === "Deploy" && s.result === "waits" ? "started" : s.step === "Deploy" && s.result === "passed" ? "finished"
    : s.result === "none" && s.step !== "Preflight" && place && !place.deployed ? "not started" : said;
  const what = s.result === "failed" && s.said ? s.said : s.step === "Deploy" && place && place.workflow && s.result !== "failed" ? place.workflow : "";
  return (
    <div className={cn("sp-step flex min-w-0 flex-wrap items-center gap-gap", s.result === "failed" && "sp-bad")} data-step={s.step} data-result={s.result}>
      <span className="strong font-semibold">{s.step}</span>
      <Badge tone={tone}>{s.at ? `${text} ${at(s.at)}` : text}</Badge>
      {what ? <Hint as="span" data-step-said="">{what}</Hint> : null}
      <RuleRef rule={s.rule} />
    </div>
  );
}

const Steps = ({ p }: { p: Place }) => (
  <div className="sp-steps grid gap-gap" data-place={p.place} role="list" aria-label={`${p.place}: its steps`}>
    {p.steps.map((s) => <div key={s.step} role="listitem"><StepLine s={s} place={p} /></div>)}
  </div>
);

function ShipWords({ words, issue, train }: { words: ShipWord[]; issue: string; train: string }) {
  const rights = useRights();
  return (
    <Row className="sp-words items-start">
      {words.map((w) => <Word key={w.text} word={w.word} label={w.label} target={issue} does={w.does} issue={w.issue} text={w.text}
        primary={w.primary} right={rights.rightOf(w.word)} said={w.said_at} keep={`ships ${train}`} />)}
    </Row>
  );
}

function FailedCard({ f }: { f: Failed }) {
  const bad = f.places.filter((p) => p.state === "failed");
  return (
    <Card className="sp-card sp-failed border-danger" data-failed-train={f.id} aria-label="A ship that failed">
      <Row className="sp-h"><Badge tone="bad">Ship failed</Badge><span className="strong font-semibold">{trainName(f.n, f.repos.join(", "))}</span><Hint as="span">{at(f.at)}</Hint></Row>
      {bad.map((p) => <Steps key={p.place} p={p} />)}
      {f.why ? <Hint data-why="">{f.why}</Hint> : null}
      <p className="m-0" data-rode="">{pluralOf(f.changes.length, "change", "changes")} rode. Choose one on <IssueRef issue={f.issue} />; nothing changes until you do.</p>
      <Changes xs={f.changes} />
      <ShipWords words={f.words} issue={f.issue} train={f.id} />
      <Hint>{f.none ? `With no answer: ${f.none}` : ""}</Hint>
      <RuleRefs rules={[bad[0]?.rule, { file: "people.yml", key: "roles.ship" }]} />
    </Card>
  );
}

function PreflightBanner({ f }: { f: Failed }) {
  const run = f.places.flatMap((p) => p.steps.filter((s) => s.step === "Preflight" && s.result === "failed")
    .flatMap((s) => (s.checks || []).filter((c) => c.result === "failed").map((c) => c.check.replace(/^[a-z]+: /, ""))));
  return (
    <Banner quiet className="sp-pre" data-preflight-failed={f.id} aria-label="A preflight that failed" title={`Preflight failed: ${run.join(", ") || "its check"}.`}>
      <Hint small={false}>{trainName(f.n)} stopped before its deploy. Nothing was deployed.</Hint>
      {f.why ? <Hint small={false} data-why="">{f.why}</Hint> : null}
      <p className="m-0" data-rode="">{pluralOf(f.changes.length, "change", "changes")} waited on it. Choose one on <IssueRef issue={f.issue} />; nothing changes until you do.</p>
      <Changes xs={f.changes} />
      <ShipWords words={f.words} issue={f.issue} train={f.id} />
      <RuleRefs rules={f.places.map((p) => p.steps[0]?.rule)} />
    </Banner>
  );
}

const pins = (pin: Record<string, string>) => {
  const xs = Object.entries(pin);
  return xs.length === 1 ? xs[0][1] : andList(xs.map(([repo, sha]) => `${sha} (${repo})`));
};

function DepartedCard({ t }: { t: Departed }) {
  const rights = useRights();
  const [tone, badge] = DEPARTED[t.state] || DEPARTED.checking;
  const cands = t.places.map((p) => p.candidate).filter(Boolean) as NonNullable<Place["candidate"]>[];
  const head = `${t.when === "asked" ? "Asked" : "Departed"} ${at(t.at)}, pinned at ${pins(t.pin)}, ${pluralOf(t.changes.length, "change", "changes")}`;
  const own = [...new Set(Object.values(t.issues || {}))];
  const asked = t.asks.length ? t.asks[0].issue : null;
  let line: React.ReactNode;
  if (t.state === "checking") {
    const running = cands.filter((c) => c.state === "checking");
    const boxes = running.map((c) => c.box).filter(Boolean) as string[];
    const by = running.map((c) => c.read_by).filter(Boolean).sort().pop();
    const its = running.length > 1 ? "its candidates are" : "its candidate is";
    line = `${head}; ${boxes.length ? `${its} checking on ${andList(boxes)}${by ? `, read by ${at(by)}` : ""}`
      : `${running.length > 1 ? "its candidates wait" : "its candidate waits"} for a box`}; the ship ask comes when it passes.`;
  } else if (t.state === "passed") {
    const said = t.checked ? "Candidate passed; the ship ask" : "The ship ask";
    line = asked ? <>{head}. {said} is open on <IssueRef issue={asked} />.</> : `${head}. ${said} comes on the watch's next pass.`;
  } else {
    const bad = t.places.filter((p) => p.candidate && p.candidate.state !== "passed" && p.candidate.state !== "checking");
    line = `${head}. ${bad.map((p) => p.candidate!.state === "failed"
      ? `Its candidate failed on ${p.place}${p.candidate!.said ? `: ${p.candidate!.said.replace(/\.$/, "")}` : ""}`
      : `No box could be readied for its candidate on ${p.place}`).join(". ")}. It waits for a fix and a \`repin\`, a \`hold\`, or the next departure.`;
  }
  return (
    <Card className={cn("sp-card", t.state === "failed" && "sp-failed border-danger")} data-departed={t.id} data-departed-state={t.state} aria-label="A train that departed">
      <Row className="sp-h">
        <Badge tone={tone} data-departed-badge="">{badge}</Badge>
        {own.length ? <Hint as="span" data-train-issue="">Its issue: {keys(own)}</Hint> : null}
      </Row>
      <p className="sp-line m-0" data-departed-line="">{typeof line === "string" ? <Said text={line} /> : line}</p>
      <div className="sp-steps grid gap-gap" role="list" aria-label="Its candidates">
        {t.places.map((p) => <div key={p.place} role="listitem"><Candidate p={p} t={t} /></div>)}
      </div>
      <Fold id={`departed ${t.id} changes`} title={`Its ${pluralOf(t.changes.length, "change", "changes")}`} hooks={{ "data-departed-changes": "" }}>
        {() => <Changes xs={t.changes} />}
      </Fold>
      {t.words && t.on ? (
        <div className="grid gap-gap" data-departed-words="">
          <ShipWords words={t.words} issue={t.on} train={`departed ${t.id}`} />
          {t.held_out ? <Hint data-held-out=""><Said text={t.held_out} /></Hint> : null}
        </div>
      ) : null}
      {t.asks.length ? (
        <Row className="sp-words items-start">
          {t.asks.map((a) => <Word key={a.issue} word="ship" label="ship all" target={a.issue} issue={a.issue} text={a.text}
            does="Mandately ships this train at its pin, as its ask lists it." right={rights.rightOf("ship")} said={a.said_at}
            keep={`ships departed ${t.id} ${a.issue}`} />)}
        </Row>
      ) : null}
      <RuleRefs rules={[t.rules.pin, t.rules.departure, own.length ? t.rules.issue : null, t.words && t.on ? t.repin_rule : null,
        t.asks.length ? t.rules.ask : null, (t.words && t.on) || t.asks.length ? t.rules.ship : null]} />
    </Card>
  );
}

function Candidate({ p, t }: { p: Place; t: Departed }) {
  const c = p.candidate;
  const [tone, said]: [Tone, string] = !c ? ["neutral", "no check set"] : c.state === "passed" ? ["ok", "passed"] : c.state === "failed" ? ["bad", "failed"]
    : c.state === "no box" ? ["bad", "no box"] : ["warn", "checking"];
  const what = !c ? "" : c.state === "checking" ? (c.box ? `On ${c.box}${c.read_by ? `, read by ${at(c.read_by)}` : ""}` : "Waits for a box")
    : c.state === "failed" ? c.said || "Its check failed." : c.state === "no box" ? "No box could be readied for it." : c.box ? `On ${c.box}` : "";
  return (
    <div className={cn("sp-step flex min-w-0 flex-wrap items-center gap-gap", tone === "bad" && "sp-bad")} data-candidate={p.place} data-result={c ? c.state : "none"}>
      <span className="strong font-semibold">{p.place} at {p.pin}</span>
      <Badge tone={tone}>Candidate {said}</Badge>
      {what ? <Hint as="span" data-step-said="">{what}</Hint> : null}
      {p.issue ? <Hint as="span">Its issue: <IssueRef issue={p.issue} /></Hint> : null}
      <RuleRef rule={c ? c.rule : t.rules.candidate} />
    </div>
  );
}

// When the next departure leaves, as the browser's clock says it: "Today at 17:30", "Tomorrow at 17:30", "9 Dec at 17:30".
function leaves(iso: string): string {
  const day = new Date(iso), now = new Date();
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const on = isToday(iso) ? "Today" : day.toDateString() === tomorrow.toDateString() ? "Tomorrow" : dayOf(iso, { month: "short" });
  return `${on} at ${clockOf(iso)}`;
}

// A request's key on a chip: a board issue links to it; a change or a commit (`repo#12`, `repo@sha`) by its short name.
function RequestChip({ r }: { r: { key: string; class?: string | null } }) {
  const short = r.key.replace(/^[^/#@]+\//, "");
  return (
    <span className="sp-req inline-flex min-w-0 items-center gap-inline whitespace-nowrap rounded-button border border-solid border-border px-gap text-small"
      role="listitem" data-request={r.key}>
      {r.class ? <span className="font-semibold" title={`Class ${r.class}`}>{r.class}</span> : null}
      {/[/#@]/.test(r.key) ? <span title={r.key}>{short}</span> : <IssueRef issue={r.key} />}
    </span>
  );
}

// The next departure's three steps in plain words: what must hold before it leaves, then the preflight's runs ("path-smoke"
// as "the path smoke"); the deploy workflows by name, without ".yml"; and the live check's addresses, without their
// scheme, that must answer, and its workflows that must pass.
const isAddress = (x: string) => /^[a-z]+:\/\//i.test(x);
const bareOf = (x: string) => x.replace(/^[a-z]+:\/\//i, "").replace(/\/$/, "");
const flowOf = (x: string) => x.replace(/\.ya?ml$/, "");
const runOf = (x: string) => `the ${flowOf(x).replace(/[-_]+/g, " ")}`;
function stepsOf(n: Next): [string, string][] {
  const runs = n.preflight_runs || [];
  const holds = (n.preflight || []).filter((x) => !runs.includes(x));
  const before = [andList(holds), andList(runs.map(runOf))].filter(Boolean).join(", then ");
  const flows = n.deploy.flatMap((x) => (x.workflow ? x.workflow.split(/,\s*/).map(flowOf) : []));
  const plain = n.deploy.filter((x) => !x.workflow).map((x) => x.repo);
  const deploy = [flows.length ? `It deploys with ${andList(flows)}.` : "",
    plain.length ? `${andList(plain)} ${plain.length === 1 ? "deploys" : "deploy"} by your git connection.` : ""].filter(Boolean).join(" ");
  const answer = n.live.filter(isAddress).map(bareOf), pass = n.live.filter((x) => !isAddress(x)).map(flowOf);
  const after = [answer.length ? `${andList(answer)} must answer` : "", pass.length ? `${andList(pass)} must pass` : ""].filter(Boolean).join(", and ");
  return [["Preflight", before ? `Before it leaves: ${before}.` : "Nothing is checked before it leaves."],
    ["Deploy", deploy || "It deploys by your git connection."],
    ["Live check", after ? `After the deploy, ${after}.` : "Nothing is checked after the deploy."]];
}

// The next departure: when it leaves and how many requests ride it, the first of them by name, how many changes wait on
// main and where its ask is; its three steps in plain words; Ship all, for those who may say ship; and at its foot one
// line with every rule the card reads.
function NextCard({ n, departed }: { n?: Next | null; departed: boolean }) {
  const { session } = useSession();
  const rights = useRights();
  if (!n) {
    return (
      <Card className="sp-card sp-next content-start" data-next="none" aria-label="Next departure">
        <h2 className={LABEL}>Next departure</h2>
        <p className="m-0">{departed ? "Nothing else waits on main." : "Nothing waits on main."}</p>
        <RuleRef rule={{ file: "core/shipper.py", key: "shipper.owed" }} />
      </Card>
    );
  }
  const holders = session?.rights?.ship?.who || [];
  const dep = n.departure, on = n.ask ? n.ask.issue : n.control;
  const reqs = n.requests || [];
  const every = dep?.every ? (dep.every === "day" ? `Every day at ${clockOf(dep.at)}` : `Every ${dep.every}`) : "";
  return (
    <Card className="sp-card sp-next content-start" data-next="waits" aria-label="Next departure">
      <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-card gap-y-inline">
        <h2 className={LABEL}>Next departure</h2>
        {every ? <Hint as="span" data-departure-every="">{every}</Hint> : null}
      </div>
      <p className="sp-line m-0 text-subheading" data-next-line="">
        {dep ? leaves(dep.at) : "No departure in your schedule"}, with {pluralOf(reqs.length, "request", "requests")}
      </p>
      {reqs.length ? (
        <div className="flex min-w-0 flex-wrap gap-inline" role="list" aria-label="Its requests" data-next-requests="">
          {reqs.slice(0, SHOWN).map((r) => <RequestChip key={r.key} r={r} />)}
          {reqs.length > SHOWN ? (
            <span className="inline-flex items-center rounded-button border border-dashed border-border px-gap text-small text-muted" role="listitem"
              data-more="">{reqs.length - SHOWN} more</span>
          ) : null}
        </div>
      ) : null}
      <p className="m-0" data-next-ask="">
        {pluralOf(n.changes.length, "change waits", "changes wait")} on main.{" "}
        {n.ask ? <>Its ask is open on <IssueRef issue={n.ask.issue} />; it holds the exact list.</>
          : dep ? "One ask when it departs." : "Nothing asks for a ship until someone says it."}
      </p>
      <p className="sp-steps m-0 text-small text-muted" data-next-steps="">
        {stepsOf(n).map(([name, said], i) => <React.Fragment key={name}>{i ? " " : ""}<span className="sp-step" data-step={name}>{said}</span></React.Fragment>)}
      </p>
      <Row className="sp-words items-start">
        {on ? <Word word="ship" label="ship all" target={on} issue={on} text="ship all"
          does="Mandately ships everything that waits on main, once each check passes." right={rights.rightOf("ship")} keep="ships next" /> : null}
        <span className={BESIDE}>
          <Hint as="span" data-who-ships="">{holders.length ? `${orList(holders)} may say ship.` : "Nobody may say ship yet."}</Hint>
        </span>
      </Row>
      <RuleRefs rules={[n.rules.departure, n.rules.preflight || { file: "ship.yml", key: "preflight" }, n.rules.deploy, n.rules.live,
        { file: "people.yml", key: "roles.ship" }]} />
    </Card>
  );
}

// A train's state as its line says it, a word and its tone, then what it adds: the commit it shipped, the step that
// failed (and the preflight's check), what stopped it, or that it waits.
function stateOf(t: Train): [Tone, string, string] {
  const failedAt = t.places.flatMap((p) => p.steps).find((s) => s.result === "failed");
  if (t.rolled.length) return ["neutral", "Rolled", `${t.rolled[0].word} said`];
  if (t.state === "failed") {
    const check = failedAt?.step === "Preflight" ? (failedAt.checks || []).find((c) => c.result === "failed") : undefined;
    return ["warn", "Failed", failedAt ? `${failedAt.step} failed${check ? `: ${check.check.replace(/^[a-z]+: /, "")}` : ""}` : "Failed"];
  }
  if (t.state === "stopped") {
    return ["warn", "Stopped", t.stopped_by ? STOPPED_BY[t.stopped_by] : t.places.some((p) => p.waits) ? "stopped, waits for ship" : "stopped"];
  }
  const shas = [...new Set(t.places.map((p) => p.sha).filter(Boolean))] as string[];
  if (t.state === "shipped") return ["ok", "Shipped", shas.length ? `at ${shas.join(", ")}` : ""];
  return ["neutral", "Riding", t.places.some((p) => p.waits) ? "waits for ship" : "riding"];
}

// A step across a train's places: failed where one failed, waiting where one waits, passed where one passed.
const STEPS = ["Preflight", "Deploy", "Live check"] as const;
function stepOf(t: Train, name: string): string {
  const rs = t.places.map((p) => (p.steps.find((s) => s.step === name) || { result: "none" }).result);
  return ["failed", "waits", "passed"].find((r) => rs.includes(r)) || "none";
}
const SEGMENT: Record<string, string> = { passed: "bg-accent", failed: "border-2 border-dashed border-warning",
  waits: "bg-accent/25", none: "border border-solid border-muted/50" };
const SAID: Record<string, string> = { passed: "passed", failed: "failed", waits: "waits", none: "not run" };

// The three steps as segments: filled once passed, light while it waits, outlined when it did not run, and dashed in the
// warning's colour when it failed; their words are the line's label, and the line says a failure in words.
function Segments({ t }: { t: Train }) {
  const rs = STEPS.map((s) => [s, stepOf(t, s)] as const);
  const says = rs.map(([s, r]) => `${s} ${SAID[r]}`).join(", ");
  return (
    <span role="img" aria-label={says} title={says} className="sp-segs flex w-[calc(var(--spacing-number)*3/4)] shrink-0 gap-nudge wide:w-tile-small" data-train-steps={rs.map(([, r]) => r).join(" ")}>
      {rs.map(([s, r]) => <span key={s} className={cn("h-gap min-w-0 grow basis-0 rounded-control", SEGMENT[r])} data-seg={r} />)}
    </span>
  );
}

const whereOf = (t: Train) => [...new Set(t.places.map((p) => (p.workflow ? p.workflow.replace(/\.ya?ml$/, "") : (p.repo || p.place).split("/").pop() || p.place)))].join(", ");

// Every train, by the week it left, the newest week first, each a group that folds and says how its trains ended; under
// them how many older trains the record holds.
function Trains({ d }: { d: Data }) {
  if (!d.trains.length) {
    return (
      <section className="sp-sec grid gap-stack" aria-label="Trains">
        <Card><Hint data-no-trains="">No train yet. A train forms when someone says ship.</Hint></Card>
        {d.older ? <Hint>{pluralOf(d.older, "older train", "older trains")} on the record.</Hint> : null}
      </section>
    );
  }
  const groups: Group[] = byWeek(d.trains, (t) => t.at).map(({ week, rows }) => {
    const ended = ["shipped", "failed", "stopped", "riding"].map((s) => [s, rows.filter((t) => t.state === s).length] as const)
      .filter(([, k]) => k).map(([s, k]) => `${k} ${s}`);
    return { key: week.key, name: week.name, count: rows.length, says: ended.join(", "), hooks: { "data-week-group": week.key },
      children: rows.map((t) => <TrainRow key={t.id} t={t} d={d} />) };
  });
  return (
    <section className="sp-sec grid gap-stack" aria-label="Trains">
      <Groups scope="ships" groups={groups} label="Trains by week" head={(
        <>
          <span className={cn("min-w-0 grow basis-0", UNDER_CHEVRON)}>Train</span>
          <span className="flex shrink-0 items-center gap-x-card">
            <span className="w-number">Where</span><span className="w-tile-small">Preflight, deploy, live</span>
            <span className="w-number text-right">Requests</span><span className="w-number text-right">Left</span>
          </span>
        </>
      )} />
      {d.older ? <Hint data-older="">{pluralOf(d.older, "older train", "older trains")} on the record. <RuleRef rule={d.rules.train} /></Hint> : null}
    </section>
  );
}

// One train: a line, and what its chevron opens. The line: its number, its state and what it adds, where it went, its
// steps, its requests and when it left. Opened: each place with why it ended and each step's checks with its rule, its
// run and its issue, who said ship and its requests, and its changes, the first few.
function TrainRow({ t, d }: { t: Train; d: Data }) {
  const [tone, state, says] = stateOf(t);
  const own = [...new Set(Object.values(t.issues || {}))], on = own.length ? own : [t.word.issue].filter(Boolean) as string[];
  const n = t.requests.length;
  return (
    <OpenRow id={`train-${t.n}`} label={`Train ${t.n}'s steps`} className="sp-train" data-train={t.id} data-state={t.state}
      lead={(
        <>
          <span className="strong shrink-0 font-semibold tabular-nums" data-train-n="">#{t.n}</span>
          <Badge tone={tone} data-train-state="">{state}</Badge>
          {says ? <span className="min-w-0 truncate text-small text-muted" data-train-says="">{says}</span> : null}
        </>
      )}
      meta={(
        <>
          <span className="hidden w-number truncate text-text wide:inline" data-train-where="" title={t.places.map((p) => p.place).join(", ")}>{whereOf(t)}</span>
          <Segments t={t} />
          <span className="w-number shrink-0 tabular-nums text-text wide:text-right" data-train-count="">
            {n}<span className="max-wide:hidden sr-only"> {n === 1 ? "request" : "requests"}</span><span className="wide:hidden"> {n === 1 ? "request" : "requests"}</span>
          </span>
          <span className="tabular-nums wide:w-number wide:text-right" data-train-left="">{whenShort(t.at)}</span>
        </>
      )}>
      <TrainDetail t={t} d={d} on={on} own={own} />
    </OpenRow>
  );
}

function TrainDetail({ t, d, on, own }: { t: Train; d: Data; on: string[]; own: string[] }) {
  const reqs = t.requests;
  return (
    <div className="sp-more grid min-w-0 gap-stack" data-train-detail="">
      {t.places.map((p) => (
        <div key={p.place} className="sp-place grid min-w-0 gap-stack" data-place={p.place}>
          <p className="strong m-0 font-semibold">{p.place}{p.sha ? ` at ${p.sha}` : ""}{t.pin[p.repo || p.place] ? `, pinned at ${t.pin[p.repo || p.place]}` : ""}</p>
          {p.why ? <p className="m-0 [overflow-wrap:anywhere]" data-why=""><Said text={p.why} /></p> : null}
          <div className="sp-steps grid min-w-0 gap-card wide:grid-cols-3" role="list" aria-label={`${p.place}: its steps`}>
            {p.steps.map((s) => <StepDetail key={s.step} s={s} place={p} />)}
          </div>
          {p.run ? <a href={p.run} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-control items-center justify-self-start" data-run="">Open the deploy run</a> : null}
        </div>
      ))}
      <p className="m-0" data-train-word="">
        {t.word.by || "Someone"} said ship on {t.word.issue ? <IssueRef issue={t.word.issue} /> : "the board"} at {at(t.word.at)}.{" "}
        {reqs.length ? `${pluralOf(reqs.length, "request", "requests")} on it: ${reqs.slice(0, LISTED).join(", ")}${reqs.length > LISTED ? ` and ${reqs.length - LISTED} more` : ""}.` : "No request on it."}
      </p>
      {t.changes.length ? <Hint data-train-changes="">{pluralOf(t.changes.length, "change", "changes")} rode it:</Hint> : null}
      <Changes xs={t.changes} />
      {own.length ? <p className="m-0" data-detail="">The exact list, its ask and the deploy&apos;s proof are on {keys(own, " and ")}.</p> : null}
      {on.length ? <p className="m-0 text-small" data-train-issue="">Its ship issue: {keys(on)}</p> : null}
      <RuleRefs rules={[...t.places.map((p) => p.rule), own.length ? d.rules.issue : null, t.rule, t.state_rule]} />
    </div>
  );
}

const CHECK: Record<string, [string, string]> = { passed: ["✓", "text-accent"], failed: ["✕", "text-warning"], "not live": ["✕", "text-warning"] };

// One step of an opened train: its result in words, its time, each check with how it ended, and the rule it reads.
function StepDetail({ s, place }: { s: Step; place: Place }) {
  const [, said] = RESULT[s.result] || RESULT.none;
  const text = s.step === "Deploy" && s.result === "waits" ? "started" : s.result === "none" && s.step !== "Preflight" && !place.deployed ? "not started" : said;
  return (
    <div role="listitem" className={cn("sp-step grid min-w-0 content-start gap-inline", s.result === "failed" && "sp-bad")} data-step={s.step} data-result={s.result}>
      <p className={cn("m-0 font-semibold", s.result === "failed" ? "text-warning" : s.result === "passed" ? "text-accent" : "text-text")}>
        {s.step}: {text}{s.at ? <span className="font-normal text-muted"> {at(s.at)}</span> : null}
      </p>
      {s.checks && s.checks.length ? (
        <ul className="m-0 grid list-none gap-inline p-0 text-small">
          {s.checks.map((c, i) => {
            const [mark, look] = CHECK[c.result] || ["○", "text-muted"];
            return (
              <li key={i} className="flex min-w-0 gap-gap" data-check={c.result}>
                <span aria-hidden="true" className={cn("w-icon shrink-0", look)}>{mark}</span>
                <span className="min-w-0 [overflow-wrap:anywhere]"><span className="sr-only">{c.result}: </span>{c.check}{c.detail ? <span className="text-muted"> {c.detail}</span> : null}</span>
              </li>
            );
          })}
        </ul>
      ) : s.result === "failed" && s.said ? <Hint data-step-said="">{s.said}</Hint> : null}
      <RuleRef rule={s.rule} />
    </div>
  );
}
