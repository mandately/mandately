// Flows > Heals (STK-5768, gap M10 of the operating company's runbook 19): what Mandately fixes by itself when the watch
// finds something wrong, one row a heals.yml row (cli/loops.py, core.loops_reads `heals`): the finding it reads, what it
// does, when it checks and who it goes to next, its heals by day and how many held over the last 7 days (core.metrics
// `upkeep`, the read Overview's Running without a person draws), and its Off, a setting whose change opens as a pull
// request as Settings > Files writes it. Each row's whole rule is a setting under its fold; under the rows, the daily
// digest's time, the commands a heal may run and the standing consents. mand admin with no stack draws the rows alone.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { Metric, Metrics } from "@/kit/figures";
import { ReadScreen, type Kept } from "@/kit/page";
import { Badge, Card, Hint, Row, RuleRef, TitledCard, type Rule } from "@/kit/parts";
import { ReadOnlySays } from "@/kit/people";
import { Setting, useWheres } from "@/kit/setting";
import { cn } from "@/lib/cn";
import { andList, capital, dayOf } from "@/lib/words";

type Heal = { name: string; from: string; title?: string; does?: string; why?: string; when?: string[]; then?: string;
  after_min?: number | string; verify_min?: number; max?: number; escalate?: string[]; off?: boolean };
type Count = { held: number; back: number; pending: number };
type Held = Count & { share: number | null };
type Upkeep = { hold_h: number; days: { day: string; heals: Record<string, Count> }[];
  week: { heals: Held & { rows: Record<string, Held> } }; targets: Record<string, { at_least?: number; met: string }> };
type Data = Kept & { rows: Heal[]; rule: Rule; commands: string[]; upkeep: Upkeep | null };

const FILE = "heals.yml";
const LEAD = "What Mandately fixes by itself when the watch finds something wrong, and how often each fix holds.";
const pct = (share: number) => `${Math.round(share * 100)}%`;
const minutes = (n: number) => `${n} min`;
// The kinds of finding a row reads, from its `when`: `finding is <kind>` or `finding in [<kinds>]`.
const kinds = (when: string[] = []) => when.flatMap((t) => /^finding (?:is|in) \[?([^\]]+?)\]?$/.exec(t)?.[1].split(/,\s*/) || []);

export default function Heals() {
  return (
    <ReadScreen<Data> route="/api/heals" everywhere kicker="Flows" title="Heals" lead={LEAD} hook="heals-screen" again="heals-read"
      className="grid min-w-0 gap-card">
      {(d) => <HealsRead d={d} />}
    </ReadScreen>
  );
}

function HealsRead({ d }: { d: Data }) {
  const at = React.useMemo(() => d.rows.map((r) => ["heals", r.name, "off"]), [d.rows]);
  const w = useWheres(FILE, at);
  const u = d.upkeep;
  return (
    <>
      {u ? <Week u={u} /> : null}
      <section className="grid min-w-0 gap-stack" aria-label="Each heal">
        <h2 className="m-0 text-heading">Each heal</h2>
        <ReadOnlySays />
        <Card className="gap-0 p-0 wide:p-0">
          {d.rows.map((r, i) => <HealRow key={r.name} r={r} u={u} where={w.of(at[i])} error={w.error} />)}
        </Card>
      </section>
      <TitledCard title="The daily digest" data-heals-digest="">
        <Hint>A finding no heal fixed goes on to the people its row names, in one digest a day.</Hint>
        <Setting file={FILE} at={["digest_at"]} keep="heals digest_at" whySaid />
      </TitledCard>
      <Fold id="heals commands" title="Commands a heal may run" count={d.commands.length}
        sub="Your own commands, each with what it acts on and whether it can be undone." hooks={{ "data-heals-commands": "" }}>
        {() => <Card>{d.commands.map((c) => <Setting key={c} file={FILE} at={["commands", c]} keep={`heals commands ${c}`} whySaid name />)}</Card>}
      </Fold>
      <Fold id="heals consents" title="Standing consents" sub="The commands a person agreed may run unasked, each on one kind of finding."
        hooks={{ "data-heals-consents": "" }}>
        {() => <Card><Setting file={FILE} at={["consents"]} keep="heals consents" whySaid /></Card>}
      </Fold>
    </>
  );
}

// The last 7 days in all: the heals that held of those that held or came back, against the target each row is held to.
function Week({ u }: { u: Upkeep }) {
  const h = u.week.heals, t = u.targets.heals_held;
  return (
    <Metrics data-heals-week="">
      <Metric label="Heals, last 7 days" value={String(h.held + h.back + h.pending)}
        sub={h.pending ? `${h.pending} still inside their ${u.hold_h} hours` : undefined} />
      <Metric label="Heals that hold" value={h.share === null ? "None yet" : pct(h.share)} none={h.share === null}
        sub={`${h.held} of ${h.held + h.back}${t?.at_least !== undefined ? `, target at least ${pct(t.at_least)} for each heal` : ""}`} />
    </Metrics>
  );
}

// One heal on two lines: its name, Off when it is off and its last 7 days; then the finding it reads, what it does, when it
// checks and who it goes to next. Its Off and its whole rule are settings under its fold.
function HealRow({ r, u, where, error }: { r: Heal; u: Upkeep | null; where: ReturnType<ReturnType<typeof useWheres>["of"]>; error: string | null }) {
  const read = kinds(r.when);
  const week = u?.week.heals.rows[r.name];
  const last = u ? [...u.days].reverse().find((x) => x.heals[r.name]) : undefined;
  const target = u?.targets.heals_held?.at_least;
  const low = week && week.share !== null && target !== undefined && week.share < target;
  const waits = r.after_min === "normal" ? "its kind's normal time" : r.after_min ? minutes(Number(r.after_min)) : null;
  const max = r.max || 1;
  const checks = [waits ? `Acts after ${waits}` : "Acts at once", r.verify_min ? `checks ${minutes(r.verify_min)} after` : null,
    `${max} ${max === 1 ? "heal" : "heals"} at most`].filter(Boolean).join(", ");
  return (
    <div className="grid min-w-0 gap-inline border-0 border-t border-solid border-border p-card first:border-t-0 wide:p-card-wide"
      data-heal={r.name} aria-label={r.title || r.name}>
      <Row className="justify-between">
        <span className="min-w-0"><span className="font-semibold">{r.title || r.name}</span>
          {r.off ? <>{" "}<Badge tone="warn" data-heal-off="">Off</Badge></> : null}</span>
        {u ? (
          <span className={cn("text-small", low ? "text-warning" : "text-muted")} data-heal-week="">
            {week ? `${week.held + week.back + week.pending} heals, ${week.held} held${week.share === null ? "" : `, ${pct(week.share)}`}` : "No heal in 7 days"}
            {last ? `, last on ${dayOf(`${last.day}T12:00:00Z`)}` : ""}
          </span>
        ) : null}
      </Row>
      <Hint data-heal-line="">
        {read.includes("other") ? "Reads each finding no other heal reads" : read.length ? <>Reads <code className="font-code text-code">{read.join(", ")}</code></> : "Reads no finding"}
        {`. ${capital(r.does || r.then || "")}${/[.]$/.test(r.does || r.then || "") ? "" : "."} ${checks}. ${r.escalate?.length ? `Then it goes to ${andList(r.escalate)}` : "It goes to nobody after"}.`}
      </Hint>
      <Fold id={`heals row ${r.name}`} title="Turn off or change" as="h3" hooks={{ "data-heal-change": r.name }}>
        {() => (
          <div className="grid min-w-0 gap-stack">
            <Hint><RuleRef rule={{ file: FILE, key: `heals.${r.name}` }} name={r.from === "team" ? "Your rules" : "The default pack"} /></Hint>
            <Setting file={FILE} at={["heals", r.name, "off"]} where={where} error={error} keep={`heals off ${r.name}`} whySaid title="Off"
              says={(v) => (v === true ? "Mandately stops this heal. A finding it read goes on as the heal for other findings says." : null)} />
            <Setting file={FILE} at={["heals", r.name]} keep={`heals row ${r.name}`} whySaid />
          </div>
        )}
      </Fold>
    </div>
  );
}
