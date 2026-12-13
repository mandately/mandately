// Reports > Spend (STK-3730; the canvas's AppSpend), on the kit: each budget this month. A budget past its cap comes
// first, with the ask that went to the owner. Then each budget of prices.yml `caps` as a meter: spent so far, the warn
// line, the pace to the month's end and the cap, its state, what it counts (the spend connections that name it, the
// agents' runs) and where each value comes from (the team's prices.yml or the default pack's, the file and the key).
// Then the spend connections, one that feeds no budget "not used by your rules"; this month's bill of each key they read,
// with the budget that counts it; the tasks over their cap; the runs with no cost; and each seat at list price beside
// what is billed. A budget is first as past its cap exactly when mand health names it (core.health `over_cap`). Every
// row names the rule that decides it, with its file.
// Everything comes from /api/spend (cli/spend_page.py), read from the ledger as of the time it says; mand admin with no
// stack says it is not read.
import * as React from "react";
import { Meter } from "@/kit/figures";
import { AppLink } from "@/kit/link";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Banner, Card, Hint, IssueRef, Row, RuleRef, TitledCard, type Rule, type Tone } from "@/kit/parts";
import { ValueFrom, type From } from "@/kit/advanced";
import { FactsSkeleton } from "@/kit/shapes";
import { orList, pluralOf } from "@/lib/words";
import { PATHS, type ScreenProps } from "@/shell/screens";

type Ask = { who: string[]; issue: string; open: boolean; state?: string };
type Budget = {
  name: string; state: string; currency: string; mtd: number | null; cap: number | null; warn_at: number | null;
  pace: number | null; task_cap: number | null; needs?: string | null; unpriced?: number; pot?: boolean;
  sources: string[]; counts_runs: boolean; models: string[]; ask: Ask | null; ask_rule: Rule | null; rule: Rule; state_rule: Rule;
  over_cap?: boolean;
  from: { cap: From; warn: From; task: From; sources: From[] };
};
type Data = Kept & {
  currency: string;
  budgets: Budget[];
  sources: { kind: string; name: string; bill: string; used: boolean; budgets: string[]; rule: Rule }[];
  bills: { source: string; key: string; currency: string; cost: number; budget?: string | null; days: number; rule: Rule }[];
  tasks_over: { issue: string; cost: number; cap: number; budget: string; ask: Ask | null; rule: Rule }[];
  unpriced: { runs: number; issues: string[]; rule: Rule; models_rule: Rule };
  seats: { name: string; currency: string; list: number | null; list_month: number | null; billed: number | null;
    billed_month: number | null; covered_by?: string | null; from: From; rule: Rule }[];
  rules: { caps: Rule; spend: Rule; subscriptions: Rule; over_cap?: Rule };
};

// Each budget's state, its tone and its words (spend.js SN_STATE).
const STATE: Record<string, [Tone, string]> = { open: ["ok", "open"], warned: ["warn", "warned"], past_cap: ["bad", "past its cap"],
  unknown: ["warn", "no total"], not_read: ["neutral", "not read yet"], no_source: ["neutral", "no source"], closed: ["neutral", "closed"] };

// An issue key in a sentence stays on one line ("WX-58" never breaks at its dash), as IssueRef keeps a linked one.
const KEY = "whitespace-nowrap";
const Key = ({ k }: { k: string }) => <span className={KEY}>{k}</span>;

const money = (v: number | null | undefined, cur: string) =>
  (v === null || v === undefined ? "not known" : `${Number(v).toLocaleString("en-GB", { maximumFractionDigits: 2 })} ${cur}`);

const LEAD = "Each budget this month: what was spent, the pace, the cap, and what happens near it. Prices come from prices.yml; bills from the spend sources you connected.";

export default function Spend(_: ScreenProps) {
  return (
    <ReadScreen<Data> route="/api/spend" kicker="Reports" title="Spend" lead={LEAD} localLead="Each budget this month."
      again="spend-read" shape={<><FactsSkeleton n={3} /><FactsSkeleton n={3} /></>}>
      {(d) => (
        <div className="spend grid min-w-0 gap-card" data-spend="">
          {d.budgets.filter((b) => b.over_cap).map((b) => <Past key={b.name} b={b} health={d.rules.over_cap} />)}
          {d.budgets.length ? null : (
            <Card data-no-budget="">
              <p className="m-0">Your rules set no budget, so nothing is capped.</p>
              <Hint>A budget is a line under caps in prices.yml: what it may spend in a month and on one task.</Hint>
              <RuleRef rule={d.rules.caps} />
            </Card>
          )}
          {d.budgets.map((b) => <BudgetCard key={b.name} b={b} />)}
          <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,var(--container-dialog)),1fr))] items-start gap-stack">
            <Sources d={d} />
            <Bills d={d} />
            <Tasks d={d} />
            <Unpriced u={d.unpriced} />
            <Seats d={d} />
          </div>
        </div>
      )}
    </ReadScreen>
  );
}

// A budget past its cap, as mand health names it: what it spent of its cap, and the ask that went to the owner.
function Past({ b, health }: { b: Budget; health?: Rule }) {
  return (
    <Banner tone="bad" className="sn-past" data-past-cap={b.name} aria-label={`${b.name} is past its cap`}
      title={`${b.name} is past its cap: ${money(b.mtd, b.currency)} of ${money(b.cap, b.currency)}.`}>
      <Hint small={false}>{b.ask ? <>One ask went to {orList(b.ask.who) || "the owner"} on <Key k={b.ask.issue} />: the work goes on, or the cap changes by pull request.</>
        : "No ask has gone out yet: one goes to the owner on the watch's next pass while your board's writes are on."}</Hint>
      <Row>{b.ask ? <IssueRef issue={b.ask.issue} /> : null}<RuleRef rule={b.ask_rule} /><RuleRef rule={health} /></Row>
    </Banner>
  );
}

// Spent so far against the cap, with the warn line, the cap and the pace by the month's end marked on it.
function BudgetMeter({ b }: { b: Budget }) {
  if (b.cap === null) return null;
  const top = Math.max(b.cap, b.mtd || 0, b.pace || 0);
  const at = (v: number) => Math.min(1, v / top);
  return (
    <Meter data-meter="" value={at(b.mtd || 0)} tone={b.state === "past_cap" ? "bad" : b.state === "warned" ? "warn" : "neutral"}
      label={`${b.name}: ${money(b.mtd, b.currency)} of ${money(b.cap, b.currency)}, warn at ${money(b.warn_at, b.currency)}${b.pace !== null ? `, on pace for ${money(b.pace, b.currency)}` : ""}`}
      marks={[{ at: at(b.warn_at || 0), name: "warn", tone: "warn" }, { at: at(b.cap), name: "cap" },
        ...(b.pace !== null ? [{ at: at(b.pace), name: "pace", tone: "muted" as const }] : [])]} />
  );
}

// What a budget counts: the spend connections whose `budgets` name it, and the agents' runs unless it says `runs: false`.
function counts(b: Budget): string {
  const bills = b.sources.length ? `the bills of ${orList(b.sources).replace(/ or /, " and ")}` : null;
  if (b.pot) return "Counts the paid steps approved from it, as estimates.";
  if (!bills && !b.counts_runs) return "No spend source names it in connections.yml spend, and it counts no run, so it has no total.";
  if (!bills) return "Counts the agents' runs at prices.yml's prices. No spend source names it, so its total is the runs' priced tokens only, a lower bound.";
  return `Counts ${bills}${b.counts_runs ? `, and the agents' runs${b.models.length ? ` on ${b.models.join(", ")}` : ""} at prices.yml's prices` : ""}.`;
}

// One budget: its state, the meter, what it says in words, what it counts, the ask, and where each value comes from.
function BudgetCard({ b }: { b: Budget }) {
  const [tone, said] = STATE[b.state] || (["neutral", b.state] as [Tone, string]);
  const line = b.mtd !== null && b.mtd !== undefined
    ? [`${money(b.mtd, b.currency)} spent this month`, b.pace !== null ? `on pace for ${money(b.pace, b.currency)}` : null,
      b.cap !== null ? `cap ${money(b.cap, b.currency)}, warn at ${money(b.warn_at, b.currency)}` : null,
      b.task_cap !== null ? `${money(b.task_cap, b.currency)} a task` : null].filter(Boolean).join(" · ")
    : b.state === "unknown" ? `No total for this month. It needs ${b.needs || "the cost of its runs"}.`
      : b.state === "not_read" ? "Not read yet: the day's reading writes it on the watch's first pass of the day." : null;
  return (
    <Card data-budget={b.name} data-state={b.state} aria-label={`${b.name}: ${said}`}>
      <Row className="sn-h"><span className="strong font-semibold">{b.name}</span><Badge tone={tone} data-budget-state="">{said}</Badge></Row>
      <BudgetMeter b={b} />
      {line ? <Hint data-said="">{line}</Hint> : null}
      {b.unpriced ? <Hint>{pluralOf(b.unpriced, "run has", "runs have")} no cost, so this is a lower bound.</Hint> : null}
      <Hint data-counts="">{counts(b)}</Hint>
      {b.ask && b.state !== "past_cap" ? (
        <Hint data-ask="">One ask went to {orList(b.ask.who) || "the owner"} on <IssueRef issue={b.ask.issue} />{b.ask.open ? ", waiting" : ", answered"}.</Hint>
      ) : null}
      <div className="sn-from grid gap-px">
        {b.cap !== null ? <ValueFrom as="span" what="cap" from={b.from.cap} /> : null}
        {b.cap !== null ? <ValueFrom as="span" what="warn" from={b.from.warn} /> : null}
        {b.task_cap !== null ? <ValueFrom as="span" what="task" from={b.from.task} /> : null}
        {b.from.sources.map((f) => <ValueFrom key={f.key} as="span" what="bills" from={f} />)}
      </div>
      <Row><RuleRef rule={b.rule} /><RuleRef rule={b.state_rule} />{b.ask ? <RuleRef rule={b.ask_rule} /> : null}</Row>
    </Card>
  );
}

const LIST = "sn-list m-0 grid list-none gap-gap p-0 [&>li]:grid [&>li]:gap-px";

// The spend connections: the budgets each feeds; one that feeds none is not used by your rules.
function Sources({ d }: { d: Data }) {
  return (
    <TitledCard data-part="sources" title="Spend sources">
      {d.sources.length ? (
        <ul className={LIST}>
          {d.sources.map((s) => (
            <li key={s.kind} data-source={s.kind} data-used={String(s.used)}>
              <span>{s.used ? `${s.name}: counted by ${s.budgets.join(", ")}` : `${s.bill}: not used by your rules`}</span>
              <RuleRef rule={s.rule} />
            </li>
          ))}
        </ul>
      ) : <Hint>Your rules connect no spend source, so budgets count the agents' runs at prices.yml's prices only.</Hint>}
      <Row><RuleRef rule={d.rules.spend} /><AppLink to={PATHS["area:integrations"]} className="hint text-small">Open Integrations</AppLink></Row>
    </TitledCard>
  );
}

// This month's bill of each key a spend source read, in its own currency, and the budget that counts it. A key no budget
// names, or one billed in another currency than prices.yml, is kept on the ledger and counted by no budget.
function Bills({ d }: { d: Data }) {
  const counted = (b: Data["bills"][number]) => b.budget ? `counted by ${b.budget}`
    : b.currency !== d.currency ? `billed in ${b.currency}, and prices.yml counts in ${d.currency}, so no budget counts it`
      : "no budget names its key, so no budget counts it";
  return (
    <TitledCard data-part="bills" title="Bills by key">
      {d.bills.length ? (
        <ul className={LIST}>
          {d.bills.map((b) => (
            <li key={`${b.source}:${b.key}:${b.currency}`} data-bill={`${b.source}:${b.key}`} data-counted={String(Boolean(b.budget))}>
              <span>{`${b.key} (${b.source}): ${money(b.cost, b.currency)} this month${b.days ? `, over ${pluralOf(b.days, "day", "days")}` : ""}, ${counted(b)}.`}</span>
              <RuleRef rule={b.rule} />
            </li>
          ))}
        </ul>
      ) : <Hint data-none="">No spend source has read a bill this month.</Hint>}
    </TitledCard>
  );
}

// The tasks whose runs passed a budget's task cap this month, and the ask on each one's issue.
function Tasks({ d }: { d: Data }) {
  return (
    <TitledCard data-part="tasks" title="Tasks over their cap">
      {d.tasks_over.length ? (
        <ul className={LIST}>
          {d.tasks_over.map((t) => (
            <li key={t.issue} data-task={t.issue}>
              <span><IssueRef issue={t.issue} />{`: ${money(t.cost, d.currency)} of its ${money(t.cap, d.currency)} cap (${t.budget}). `}
                {t.ask ? (t.ask.open ? "Its ask waits for hold or go." : `Answered: ${t.ask.state}.`) : "No ask yet."}</span>
              <RuleRef rule={t.rule} />
            </li>
          ))}
        </ul>
      ) : <Hint data-none="">No task passed its cap this month.</Hint>}
    </TitledCard>
  );
}

// The runs that finished this month with no cost: a model prices.yml does not list.
function Unpriced({ u }: { u: Data["unpriced"] }) {
  return (
    <TitledCard data-part="unpriced" title="Runs without a cost">
      <p className="m-0" data-unpriced={String(u.runs)}>{u.runs
        ? <>{pluralOf(u.runs, "run", "runs")} on a model prices.yml does not list{u.issues.length
          ? <>: {u.issues.map((k, i) => <React.Fragment key={k}>{i ? ", " : ""}<IssueRef issue={k} /></React.Fragment>)}</> : null}.</>
        : "Every run this month has a cost."}</p>
      <Row><RuleRef rule={u.rule} /><RuleRef rule={u.models_rule} /></Row>
    </TitledCard>
  );
}

// Each seat this month at list price beside what is billed (prices.yml `subscriptions`).
function Seats({ d }: { d: Data }) {
  return (
    <TitledCard data-part="seats" title="Subscriptions at list price">
      {d.seats.length ? (
        <ul className={LIST}>
          {d.seats.map((s) => (
            <li key={s.name} data-seat={s.name}>
              <span>{`${s.name}: ${money(s.list ?? s.list_month, s.currency)} at list price, ${money(s.billed ?? s.billed_month, s.currency)} billed${s.covered_by ? `, covered by ${s.covered_by}` : ""}${s.list === null ? " a month" : " this month"}.`}</span>
              <ValueFrom as="span" what="price" from={s.from} />
              <RuleRef rule={s.rule} />
            </li>
          ))}
        </ul>
      ) : <Hint>No subscription in prices.yml.</Hint>}
      <Row><RuleRef rule={d.rules.subscriptions} /></Row>
    </TitledCard>
  );
}
