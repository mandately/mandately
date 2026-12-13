// Agents > Runner (STK-3728; UI31, the canvas's AppRunner), on the kit: where your agents run and what each place may
// hold, by name. The isolation check first: clean, what it found by kind and zone (the ledger keeps counts, so `mand
// runner check` on the server names each), late, or never run, with the schedule's job that runs it. Then each zone of
// zones.yml as a card (its match, its containers at the last check, its keys by name and never a value, where it may
// write, whether it may push), the jobs the runner took, the seats routing.yml names and the test boxes, a person's own
// box with Stop said as a word on the box's issue (switched off for a person who may not say it, naming who may).
// The isolation check's Run it now is the schedule job's Run now (STK-4491, STK-4501), said through the word pattern
// and taken once on the scheduler's next beat. The jobs that wait for the runner are listed beside why `mand runner
// start` and `mand runner queue` stay in a terminal: the page starts and queues nothing. Test boxes are wanted, up (over
// their time once past it) or deleted. Advanced holds zones.yml read-only, and Edit rules opens Settings > Company >
// Zones, where each zone is edited in place (STK-4065). Every row names the rule that decides it, with its file, and each card says which file its values
// come from (UI30). The check and the zones come from /api/runner (cli/runner_page.py), and the jobs with the queue, the
// seats and the boxes each from its own read (STK-5473: /api/runner-<part>, `PARTS`), each filling in its place with its
// shaped skeleton, read from the ledger as of the time it says.
// Today's admin/runner.js is the spec: its words and hooks are kept.
import { Advanced } from "@/kit/advanced";
import { Button } from "@/kit/controls";
import { ReadScreen } from "@/kit/page";
import { Part } from "@/kit/section";
import { RowsSkeleton } from "@/kit/shapes";
import { useRead } from "@/lib/reads";
import { MayNot, ReadOnlySays, Who } from "@/kit/people";
import { useGo } from "@/kit/link";
import { Badge, Card, Chip, Hint, IssueRef, Label, Row, RuleRef, Said, Status, type Rule } from "@/kit/parts";
import { JobWord, Word } from "@/kit/word";
import { cn } from "@/lib/cn";
import { useRights } from "@/lib/rights";
import { agoInFull, capital, clockOf, orList, pluralOf } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

// a box's row
const BOX = "rn-box grid min-w-0 gap-inline border-0 border-t border-solid border-border pt-gap";

type Origin = { file: string; from: string };
type Job = { id?: string; job?: string; issue?: string; agent?: string; zone?: string; state: string; why?: string; at?: string; rule: Rule };
type Lend = { from: string; to: string; max_hours: number; rule: Rule };
type Seat = {
  name: string; state: string; resets?: string; lent_to?: { seat: string }; borrowed_from?: { seat: string }; agents: string[];
  other?: boolean; runs: number; waiting?: number; price?: { list: number; currency: string; billed: string } | null; lend: Lend[];
  rule: Rule; state_rule?: Rule | null; price_rule?: Rule | null;
};
type TestBox = { name: string; issue?: string; hours: number; cap: number; over?: boolean; rule: Rule };
type Wanted = { id: string; issue?: string; since: string; rule: Rule };
type Gone = { id: string; name: string; issue?: string; state: string; at: string; why?: string | null; rule: Rule };
type Queued = { job: string; issue: string; agent: string; zone?: string | null; keys: string[]; scope: string[]; at: string; rule: Rule };
type Terminal = { verb: string; why: string; rule: Rule };
type OwnBox = {
  person: string; person_name?: string; name?: string; issue: string; state: "up" | "stopped" | string; until?: string;
  mine: boolean; may?: string[]; may_names?: string[]; said_at?: string | null; rule: Rule;
};
type Zone = { name: string; match: { label?: string; name?: string }; containers?: number | null; keys: string[]; writes: string[];
  push: boolean; rule: Rule };
type Isolation = { state: "clean" | "found" | "late" | "never" | "unreadable"; at?: string; findings?: number; after_min?: number;
  kinds?: { kind: string; zone: string; n: number }[]; rule: Rule;
  job?: { name: string; run: string; every: string; from: string; rule: Rule; asked?: { by: string; name: string; at: string } | null } | null };
type RunnerRead = {
  reading?: boolean; as_of?: string; isolation: Isolation; zones: Zone[]; zones_error?: string | null; zones_text?: string | null;
  jobs: Job[]; queue: Queued[]; terminal: Terminal[]; seats: Seat[];
  boxes: { test: TestBox[]; wanted: Wanted[]; gone: Gone[]; own: OwnBox[]; max_boxes: number };
  origins: Record<string, Origin | undefined>;
  rules: Record<"zones" | "jobs" | "queue" | "run_now" | "seats" | "boxes" | "stop", Rule>;
};

// What the isolation check found, by kind (runner/isolation.py), as a person reads it.
const KINDS: Record<string, string> = {
  "docker-socket": "the Docker socket", "credentials-folder": "a credentials folder", privileged: "a privileged container",
  push: "a push credential", secret: "a credential it does not list", write: "a place it may not write",
  hook: "a git hook", "hooks-path": "a git hooks path",
};
const STATES: Record<string, ["" | "ok" | "bad", string]> = {
  running: ["", "running"], ok: ["ok", "done"], failed: ["bad", "failed"], timed_out: ["bad", "timed out"], refused: ["bad", "refused"],
};
const TONE = { "": "neutral", ok: "ok", warn: "warn", bad: "bad" } as const;
const EDIT_SAYS = "Opens Settings, Company, Zones, where a change is a pull request.";

/** Where a card's values come from (UI30): the team's file, or the default pack's. */
function From({ o }: { o?: Origin }) {
  return o && o.from !== "none" ? <Hint as="span" data-from={o.file}>{`From ${o.file}, ${o.from}`}</Hint> : null;
}

// a rule beside its file, a name beside its badge
const Line = ({ children }: { children: React.ReactNode }) => <Row className="gap-x-stack gap-y-inline">{children}</Row>;
const Head = ({ children }: { children: React.ReactNode }) => <Row className="rn-h justify-between">{children}</Row>;

// --- the isolation check: clean, what it found by kind and zone, late, never run, or no zones to check -------------
function Check({ c, zoned, run }: { c: Isolation; zoned: boolean; run: Rule }) {
  const job = c.job ? `Your schedule runs \`${c.job.run}\` every ${c.job.every}.` : "Your schedule has no job that runs `mand runner check`.";
  const kinds = c.kinds?.length ? c.kinds.map((k) => `${KINDS[k.kind] || k.kind}${k.n > 1 ? ` (${k.n})` : ""} in ${k.zone}`).join("; ") : "";
  const found = kinds ? `${capital(kinds)}. ` : "";
  const ago = c.at ? agoInFull(c.at) : "";
  const says: Record<Isolation["state"], ["ok" | "warn" | "bad" | "", string, string]> = {
    clean: ["ok", `The isolation check was clean ${ago}.`, job],
    found: ["bad", `The isolation check found ${pluralOf(c.findings || 0, "problem", "problems")} ${ago}.`,
      `${found}Run \`mand runner check\` on your server to see each.`],
    late: ["warn", `The isolation check last ran ${ago}, more than ${c.after_min} minutes ago.`,
      `${job} Check that the schedule runs on your server.`],
    never: zoned ? ["warn", "The isolation check has not run yet.", `${job} To check now, ${c.job ? "press Run it now, or " : ""}run \`mand runner check\` on your server.`]
      : ["", "Your rules name no zones yet, so there is nothing to check.", "Add `zones.yml` to name each place your agents run and what it may hold."],
    unreadable: ["warn", "The isolation check's last mark cannot be read.", `Run \`mand runner check\` on your server to keep a new one. ${job}`],
  };
  const [tone, head, more] = says[c.state];
  return (
    <Card className={cn("banner rn-check", tone === "bad" ? "border-danger" : tone === "warn" ? "border-warning" : tone === "ok" ? "border-accent" : "")}
      data-isolation={c.state} aria-label="The isolation check">
      {tone ? <Status tone={tone} data-isolation-says="" className="font-semibold">{head}</Status>
        : <p className="status m-0 font-semibold" data-isolation-says="">{head}</p>}
      <Hint data-isolation-more=""><Said text={more} /></Hint>
      {c.job && zoned ? <RunNow job={c.job} rule={run} /> : null}
      <Line><RuleRef rule={c.rule} />{c.job ? <><RuleRef rule={c.job.rule} /><From o={{ file: "schedule.yml", from: c.job.from }} /></> : null}</Line>
    </Card>
  );
}

/** Run it now on the schedule's job that runs the check (STK-4491): a word kept on the ledger as the person, which the
 *  scheduler takes once on its next beat; who asked shows until it runs. Those who may say `release` may ask it. */
function RunNow({ job, rule }: { job: NonNullable<Isolation["job"]>; rule: Rule }) {
  return (
    <JobWord job={job.name} className="rn-run justify-items-start" hook={{ "data-run-now": job.name }} word="run" label="Run it now"
      target="the isolation check" said={job.asked?.at} keep="runner" does={`Your scheduler runs \`${job.run}\` once, on its next beat, outside its schedule.`}
      after="Your scheduler runs it on its next beat." rules={<RuleRef rule={rule} />}
      asked={job.asked && `${job.asked.name} asked it to run at ${clockOf(job.asked.at)}. It runs once, on your scheduler's next beat.`} />
  );
}

// --- each zone of zones.yml: its match, its containers at the last check, its keys by name, where it writes, push ---
function Zones({ d }: { d: RunnerRead }) {
  const go = useGo();
  if (d.zones_error) {
    return (
      <Card data-zones="error">
        <Status tone="bad"><Said text={`Your zones.yml has a mistake: ${d.zones_error}`} /></Status>
        <RuleRef rule={d.rules.zones} />
      </Card>
    );
  }
  if (!d.zones.length) {
    return (
      <Card className="empty-state" data-zones="none">
        <p className="m-0">No zones yet: your agents run wherever their runtime starts them.</p>
        <Line>
          <Button startsChange data-edit-zones="" onClick={() => go("area:company:zones")}>Add a zone</Button>
          <Hint as="span">{EDIT_SAYS}</Hint>
          <RuleRef rule={d.rules.zones} />
        </Line>
      </Card>
    );
  }
  return (
    <div className="rn-zones grid min-w-0 grid-cols-1 gap-stack wide:grid-cols-2 roomy:grid-cols-3" data-zones={String(d.zones.length)}>
      {d.zones.map((z) => <ZoneCard key={z.name} z={z} from={d.origins["zones.yml"]} />)}
    </div>
  );
}

function ZoneCard({ z, from }: { z: Zone; from?: Origin }) {
  const match = z.match.label ? `label ${z.match.label}` : `name ${z.match.name}`;
  const seen = z.containers === null || z.containers === undefined ? "Not checked yet"
    : z.containers ? `${pluralOf(z.containers, "container", "containers")} at the last check` : "No running container at the last check";
  return (
    <Card className="rn-zone content-start gap-gap" data-zone={z.name} aria-label={`Zone ${z.name}`}>
      <Head><span className="strong font-semibold [overflow-wrap:anywhere]">{z.name}</span><Chip data-match="">{match}</Chip></Head>
      <Hint data-containers="">{seen}</Hint>
      <div className="rn-kv grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-stack gap-y-inline">
        <Label as="span">Keys</Label>
        {z.keys.length
          ? <span className="chips flex min-w-0 flex-wrap gap-inline" data-keys="">{z.keys.map((k) => <Chip key={k}>{k}</Chip>)}</span>
          : <Hint as="span" data-keys="">no credentials</Hint>}
        <Label as="span">Writes</Label>
        <span className="rn-writes font-code text-code [overflow-wrap:anywhere]" data-writes="">{z.writes.length ? z.writes.join(", ") : "nothing"}</span>
        <Label as="span">Push</Label>
        <span data-push={String(z.push)}>{z.push ? "yes" : "no"}</span>
      </div>
      <Line><RuleRef rule={z.rule} /><From o={from} /></Line>
    </Card>
  );
}

// --- the jobs the runner took: job, issue, agent, zone and state, a refusal with its why and the rule behind it ------
function Jobs({ jobs, rule }: { jobs: Job[]; rule: Rule }) {
  return (
    <Card className="rn-sec gap-0 p-0 wide:p-0" aria-label="Jobs the runner took">
      <div className="px-card pt-card wide:px-card-wide"><Label>Jobs the runner took</Label></div>
      {jobs.length ? (
        <ul className="rn-list m-0 list-none p-0">
          {jobs.map((j) => {
            const [tone, said] = STATES[j.state] || ["", j.state];
            return (
              <li key={j.id || j.job} data-job={j.job || j.id} data-state={j.state}
                className={cn("rn-job grid min-w-0 items-center gap-x-stack gap-y-gap border-0 border-t border-solid border-border px-card py-stack first:border-t-0 wide:px-card-wide",
                  "grid-cols-[minmax(0,1fr)_auto] roomy:grid-cols-[minmax(0,1.4fr)_minmax(0,1.6fr)_minmax(0,3fr)_auto_minmax(0,1.6fr)]")}>
                <span className="rn-job-t flex min-w-0 flex-wrap items-baseline gap-x-gap"><IssueRef issue={j.issue} /><Hint as="span" className="font-code text-code">{j.job || ""}</Hint></span>
                <Who name={j.agent || "an agent"} kind="agent" sub={j.zone ? `in ${j.zone}` : ""} />
                <span className="rn-job-s col-span-full grid min-w-0 justify-items-start gap-inline [overflow-wrap:anywhere] roomy:col-span-1">
                  <Badge tone={TONE[tone]} data-job-state="">{said}</Badge>
                  {j.why ? <Hint as="span" data-why=""><Said text={j.why} /></Hint> : null}
                </span>
                <Hint as="span">{clockOf(j.at)}</Hint>
                <RuleRef rule={j.rule} className="col-span-full roomy:col-span-1" />
              </li>
            );
          })}
        </ul>
      ) : (
        <>
          <Hint className="rn-none px-card py-stack wide:px-card-wide" data-jobs="none">
            <Said text="The runner took no job in the last 14 days. On your server, `mand runner start` takes each job that waits." />
          </Hint>
          <div className="px-card pb-card wide:px-card-wide"><RuleRef rule={rule} /></div>
        </>
      )}
      {jobs.length ? <div className="pb-card" /> : null}
    </Card>
  );
}

// --- the jobs that wait for the runner, and why start and queue stay in a terminal ------------------------------------
function Queue({ d }: { d: RunnerRead }) {
  return (
    <Card className="rn-card content-start gap-gap" aria-label="Jobs that wait for the runner" data-queue={String(d.queue.length)}>
      <Label>Jobs that wait for the runner</Label>
      {d.queue.length ? d.queue.map((q) => (
        <div key={q.job} className="rn-queued grid min-w-0 gap-inline border-0 border-t border-solid border-border pt-gap" data-queued={q.job}>
          <Head>
            <span className="flex min-w-0 flex-wrap items-baseline gap-x-gap"><IssueRef issue={q.issue} /><Hint as="span" className="font-code text-code">{q.job}</Hint></span>
            <Hint as="span">{`queued ${clockOf(q.at)}`}</Hint>
          </Head>
          <Who name={q.agent} kind="agent" sub={q.zone ? `in ${q.zone}` : "in no zone"} />
          {q.keys.length ? <span className="chips flex min-w-0 flex-wrap gap-inline" data-queued-keys="">{q.keys.map((k) => <Chip key={k}>{k}</Chip>)}</span> : null}
          <RuleRef rule={q.rule} />
        </div>
      )) : <Hint data-queue="none">No job waits for the runner.</Hint>}
      {d.terminal.map((t) => (
        <Hint key={t.verb} data-terminal={t.verb}><Said text={`\`${t.verb}\` stays in a terminal: ${t.why}.`} /></Hint>
      ))}
      <Line><RuleRef rule={d.rules.queue} />{d.terminal.length ? <RuleRef rule={d.terminal[0].rule} /> : null}</Line>
    </Card>
  );
}

// --- each seat routing.yml names: free, at its limit until its reset, or lent; its runs; its price; whether it lends ---
function Seats({ d }: { d: RunnerRead }) {
  return (
    <Card className="rn-card content-start gap-gap" aria-label="Seats">
      <Label>Seats</Label>
      {d.seats.length ? d.seats.map((s) => {
        const [tone, said] = s.state === "limited" ? ["warn", `at its limit, resets ${clockOf(s.resets)}`] as const
          : s.lent_to ? ["neutral", `lent to ${s.lent_to.seat}`] as const : s.borrowed_from ? ["neutral", `runs on ${s.borrowed_from.seat}`] as const
          : ["ok", "free"] as const;
        const lend = s.lend.length ? s.lend.map((l) => `${l.from === s.name ? `lends to ${l.to}` : `borrows from ${l.from}`} within ${l.max_hours} h`).join(", ") : "off";
        const price = s.price ? `${s.price.list} ${s.price.currency} a month at list price, ${s.price.billed} billed` : null;
        return (
          <div key={s.name} className="rn-seat grid min-w-0 gap-inline border-0 border-t border-solid border-border pt-gap" data-seat={s.name}>
            <Head><span className="strong font-semibold [overflow-wrap:anywhere]">{s.name}</span><Badge tone={tone} data-seat-state={s.state}>{said}</Badge></Head>
            <Hint data-seat-agents="">{s.agents.length ? `Its agents: ${s.agents.join(", ")}.` : s.other ? "Every agent no seat lists." : "No agent listed."}</Hint>
            <Hint data-seat-runs="">{`${pluralOf(s.runs, "run", "runs")} this month${s.waiting ? `, ${s.waiting} stopped by its limit, waiting for the reset` : ""}.`}</Hint>
            {price ? <Hint data-seat-price="">{price}</Hint> : null}
            <Hint data-lend={s.lend.length ? "on" : "off"}>{`Lend an idle seat: ${lend}.`}</Hint>
            <Line><RuleRef rule={s.rule} /><RuleRef rule={s.state_rule} />{s.lend.map((l, i) => <RuleRef key={i} rule={l.rule} />)}<RuleRef rule={s.price_rule} /></Line>
          </div>
        );
      }) : (
        <>
          <Hint data-seats="none">Your rules name no seats, so a usage limit holds no agent.</Hint>
          <RuleRef rule={d.rules.seats} />
        </>
      )}
      <From o={d.origins["routing.yml"]} />
    </Card>
  );
}

// --- the test boxes up now, with their hours of their cap, and each person's own box with Stop ------------------------
function Boxes({ d }: { d: RunnerRead }) {
  const b = d.boxes;
  return (
    <Card className="rn-card content-start gap-gap" aria-label="Test boxes">
      <Label>Test boxes</Label>
      {b.test.length ? b.test.map((x) => (
        <div key={x.name} className={BOX} data-box={x.name}>
          <Head><span className="strong font-semibold">{x.name}</span>{x.issue ? <IssueRef issue={x.issue} /> : null}</Head>
          {x.over ? <Badge tone="warn" data-box-hours="">{`${x.hours} h of ${x.cap}, past its time`}</Badge>
            : <Hint as="span" data-box-hours="">{`${x.hours} h of ${x.cap}`}</Hint>}
          <RuleRef rule={x.rule} />
        </div>
      )) : <Hint data-boxes="none">No test box is up.</Hint>}
      {b.wanted.map((x) => (
        <div key={x.id} className={BOX} data-box-wanted={x.id}>
          <Head><span className="strong font-semibold">Wanted</span>{x.issue ? <IssueRef issue={x.issue} /> : null}</Head>
          <Hint as="span">{`Its check waits for a box since ${clockOf(x.since)}: at most ${b.max_boxes} run at once.`}</Hint>
          <RuleRef rule={x.rule} />
        </div>
      ))}
      {b.gone.map((x) => (
        <div key={x.id} className={BOX} data-box-gone={x.name}>
          <Head><span className="strong font-semibold [overflow-wrap:anywhere]">{x.name}</span>{x.issue ? <IssueRef issue={x.issue} /> : null}</Head>
          <Hint as="span" data-box-gone-state={x.state}>{`${x.state === "deleted" ? "Deleted" : x.state === "lost" ? "Lost" : "Dropped"} at ${clockOf(x.at)}.`}</Hint>
          {x.why ? <Hint as="span" data-box-why=""><Said text={x.why} /></Hint> : null}
          <RuleRef rule={x.rule} />
        </div>
      ))}
      {b.own.map((x) => <OwnBoxRow key={x.person} x={x} stop={d.rules.stop} />)}
      <Line><RuleRef rule={d.rules.boxes} />{b.own.length ? <From o={d.origins["people.yml"]} /> : null}</Line>
    </Card>
  );
}

function OwnBoxRow({ x, stop }: { x: OwnBox; stop: Rule }) {
  const rights = useRights();
  const name = x.person_name || x.person;
  const said = x.state === "up" ? `${name}'s own, until ${clockOf(x.until)}` : x.state === "stopped" ? `${name}'s own, stopped`
    : `${name}'s own, made on its first start`;
  const label = `Stop ${x.name || `${name}'s box`}`;
  const may = x.may_names || x.may || [];
  return (
    <div className={BOX} data-own-box={x.person}>
      <Head><span className="strong font-semibold">{x.name || `${name}'s box`}</span><IssueRef issue={x.issue} /></Head>
      <Hint as="span" data-own-state={x.state}>{said}</Hint>
      {x.state !== "up" ? null : rights.team && !x.mine && !rights.may("box")
        // Stop: `down` on the box's issue; its person, the owner and whoever holds `box` may say it
        ? <MayNot label={label} right="box" who={may} className="justify-self-start"
          says={(n) => `Only ${orList(n)} may stop it, as people.yml boxes and roles.box say.`} />
        : <Word word="down" label={label} target={x.issue} issue={x.issue} text="down" said={x.said_at} keep="runner"
          does="Its machine stops now and keeps its disk. Say `up` to start it again." />}
      <Line><RuleRef rule={x.rule} /><RuleRef rule={stop} /></Line>
    </div>
  );
}

// --- Advanced: zones.yml as merged on main; Edit rules opens Settings > Company > Zones --------------------------------
function ZonesFile({ d }: { d: RunnerRead }) {
  const rights = useRights();
  const go = useGo();
  return (
    <Advanced id="rn-zones" title="zones.yml" sub={`${rights.may(null) ? "" : "Read-only for you. "}Each zone, what it may hold, by name.`}>
        {() => (
          <>
            {d.zones_text
              ? <pre className="rn-file m-0 max-w-full overflow-x-auto rounded-control border border-solid border-border p-stack font-code text-code" data-zones-file="">{d.zones_text}</pre>
              : <Hint>Your rules have no zones.yml.</Hint>}
            <From o={d.origins["zones.yml"]} />
            <Line>
              <Button startsChange data-edit-zones="" onClick={() => go("area:company:zones")}>Edit rules</Button>
              <Hint as="span">{EDIT_SAYS}</Hint>
            </Line>
          </>
        )}
      </Advanced>
  );
}

/** A section of Runner with its own read, `/api/runner-<part>`: it holds its own part of RunnerRead, with the rules and
 *  where each file's values come from. */
function Of({ part, n, children }: { part: string; n: number; children: (d: RunnerRead) => React.ReactNode }) {
  return <Part name={part} read={useRead<RunnerRead>("/api/runner-" + part)} shape={<Card><RowsSkeleton n={n} /></Card>}>{children}</Part>;
}

export default function Runner(_: ScreenProps) {
  return (
    <ReadScreen<RunnerRead> route="/api/runner" kicker="Agents" title="Runner" again="runner-read" shape={<Card><RowsSkeleton n={6} /></Card>}
      lead="Where your agents run and what each place may hold, by name: its credentials, where it may write, whether it may push."
      localLead="Where your agents run and what each place may hold, by name.">
      {(d) => (
        <div className="runner grid min-w-0 gap-card" data-runner="">
          <ReadOnlySays />
          <Check c={d.isolation} zoned={!!(d.zones.length || d.zones_error)} run={d.rules.run_now} />
          <Zones d={d} />
          <Of part="jobs" n={6}>{(j) => <><Jobs jobs={j.jobs} rule={j.rules.jobs} /><Queue d={j} /></>}</Of>
          <div className="rn-two grid min-w-0 grid-cols-1 gap-stack wide:grid-cols-2">
            <Of part="seats" n={3}>{(x) => <Seats d={x} />}</Of>
            <Of part="boxes" n={3}>{(x) => <Boxes d={x} />}</Of>
          </div>
          <ZonesFile d={d} />
        </div>
      )}
    </ReadScreen>
  );
}
