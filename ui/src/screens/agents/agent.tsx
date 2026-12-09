// Agents > Agents (today's agents.js `agPage`, `agButton`, `agDetail` and the parts under it): every agent of the team,
// once, by name, each a card (online and where, a failed run, differs from its file, its runs a day and its runs and
// cost in 14 days) that links to the agent's own page (/agents/<file>), then the accounts agents act through, the
// runtimes and the runner's isolation check. An agent's page holds today's detail in its tabs: Overview (its definition
// and where it runs), Work (the last 14 days), Capabilities (its roles and the skills its file names) and Settings
// (Change its definition: each key of its file a setting in place, its instructions as the text pattern, Delete its
// file; or Write its file); its header says where it runs and holds Push to the board and Open its file.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ColHead, Layer } from "@/kit/advanced";
import { Confirm } from "@/kit/confirm";
import { Button } from "@/kit/controls";
import { FirstRows } from "@/kit/first-rows";
import { AppLink, LinkButton, fileAddress, useGo } from "@/kit/link";
import { LinkCard } from "@/kit/link-card";
import { toasts } from "@/kit/overlays";
import { Who } from "@/kit/people";
import { Badge, Card, Chip, Hint, Label, Row, RuleRef, Status } from "@/kit/parts";
import { Prose } from "@/kit/prose";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { pathOf } from "@/lib/paths";
import { useRights } from "@/lib/rights";
import { ago, andList, clockOf, pluralOf, slug } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import {
  AgSetting, BodyText, DeleteFile, Naming, NewFile, OpenedLine, Sec, Top, WhereFrom, money, named, online,
  type Agent, type AgentsRead, type UiOf,
} from "./parts";

const FEW = 5;                       // the issues an agent shows before Show all: its latest (STK-3180)
/** An agent's page (`lib:agents:agents/<file>`), with a tab of it (`?tab=settings`). */
export const agentPage = (a: Pick<Agent, "path">, tab?: string) =>
  `${pathOf(`lib:agents:${a.path}`, PATHS) || ""}${tab ? `?tab=${tab}` : ""}`;

// --- the list ------------------------------------------------------------------------------------------------------
function NewAgentButton({ primary, onClick }: { primary?: boolean; onClick: () => void }) {
  return <Button tone={primary ? "primary" : "quiet"} startsChange data-new-agent="" onClick={onClick}>New agent</Button>;
}

/** New agent: its name, then the file `mand init` writes for it, opened as a pull request. */
function NewAgent({ d, ui, onCancel }: { d: AgentsRead; ui: UiOf; onCancel: () => void }) {
  return (
    <Naming kind="agent" label="The new agent's name" placeholder="such as Builder" onCancel={onCancel}
      then={(name) => <NewFile key={name} file={`agents/${slug(name)}.md`} text={named(d.starters.agent, name)} what={`A file for ${name}`}
        onOpened={(pr) => ui.opened(`agents/${slug(name)}.md`, pr)} />}
      taken={(name) => {
        const path = `agents/${slug(name)}.md`;
        return d.agents.some((a) => a.file && a.path === path) ? `${path} is a file already: Change its definition on ${name} changes it.` : null;
      }} />
  );
}

/** Where it runs, in the card's words: online or offline on its runtime, on your board, or not. */
const runsOn = (a: Agent) => {
  const rt = a.board && a.board.runtime;
  return !a.board ? "Not on your board" : !rt ? "On your board" : `${online(a) ? "Online" : "Offline"} on ${rt.name}`;
};

/** What the card and the page's header mark: no file yet, differs from its file, its failed runs. */
function Marks({ a }: { a: Agent }) {
  const failed = a.days && a.days.failed;
  return (
    <>
      {a.file ? null : <Badge tone="warn" data-no-file="">No file yet</Badge>}
      {a.board && a.board.differs.length ? <Badge tone="warn" data-differs="">Differs from its file</Badge> : null}
      {failed ? <Badge tone="bad" data-failed="">{pluralOf(failed, "failed run", "failed runs")}</Badge> : null}
    </>
  );
}

/** An agent's card: its mark, online and where, a failed run and what differs from its file, its runs a day and its runs
 *  and cost in the last 14 days. It links to the agent's page. */
function AgentCard({ a, d }: { a: Agent; d: AgentsRead }) {
  const x = a.days, rt = a.board && a.board.runtime;
  return (
    <LinkCard to={agentPage(a)} data-agent={a.name} data-opens={a.file ? a.path : undefined} className="ag-i gap-gap">
      <span className="row ag-i-h flex min-w-0 items-center gap-gap">
        <Who name={a.name} kind="agent" online={rt ? online(a) : null} mark />
        <span className="ag-i-t grid min-w-0 gap-px">
          <span className="ag-n font-semibold [overflow-wrap:anywhere]">{a.name}</span>
          <Hint as="span">{runsOn(a)}</Hint>
        </span>
      </span>
      <span className="row ag-badges flex flex-wrap gap-inline empty:hidden"><Marks a={a} /></span>
      <span className="row ag-i-n flex flex-wrap gap-x-stack gap-y-inline" data-card-days={x ? String(x.runs) : "0"}>
        {x && x.runs ? (
          <>
            <Hint as="span">{`${(x.runs / d.days).toFixed(1)} runs a day`}</Hint>
            <Hint as="span">{`${pluralOf(x.runs, "run", "runs")}${x.cost === null ? "" : `, ${money(d, x.cost)}`} in ${d.days} days`}</Hint>
          </>
        ) : <Hint as="span">{`No run in ${d.days} days`}</Hint>}
      </span>
    </LinkCard>
  );
}

/** people.yml `agents`, the accounts your agents act through: how many it names, its rule, and where it is changed. */
function Accounts({ d }: { d: AgentsRead }) {
  const a = d.accounts;
  if (!a) return null;
  return (
    <Hint data-ag-accounts={String(a.n)}>
      {a.n ? `people.yml names ${pluralOf(a.n, "account", "accounts")} your agents act through: what they do never counts as a person's word. `
        : "people.yml names no account your agents act through yet. "}
      <AppLink to={pathOf(a.place, PATHS) || ""} data-ag-people="">Change them on Settings, Company, People</AppLink>
      {". "}<RuleRef rule={a.rule} />
    </Hint>
  );
}

function Runtimes({ d }: { d: AgentsRead }) {
  if (!d.board.read) return null;
  return (
    <Sec label="Where your agents run" title="Where your agents run" lead="Each runtime of your workspace, as its daemon reports it.">
      {d.runtimes.length ? (
        <Card className="gap-0 p-0 wide:p-0">
          {d.runtimes.map((r) => (
            <div key={r.name} className="s-row flex min-w-0 items-start justify-between gap-stack border-0 border-t border-solid border-border p-card first:border-t-0" data-runtime-row={r.name}>
              <div className="s-row-l grid min-w-0 gap-inline">
                <p className="s-row-t m-0 font-semibold">{r.name}</p>
                <p className="s-row-d m-0 text-small text-muted">{[r.provider === "claude" ? "Claude Code" : r.provider, r.version].filter(Boolean).join(", ") || "Your board did not say what it runs"}</p>
                <Hint>{r.agents.length ? `Runs ${andList(r.agents)}` : "Runs no agent"}</Hint>
              </div>
              <div className="s-row-c"><Badge tone={r.status === "online" ? "ok" : "warn"}>{r.status === "online" ? "Online" : "Offline"}</Badge></div>
            </div>
          ))}
        </Card>
      ) : <Hint>Your workspace has no runtime yet. Start the daemon on your server with multica daemon start.</Hint>}
    </Sec>
  );
}

function RunnerSec({ d }: { d: AgentsRead }) {
  const iso = d.isolation;
  return (
    <Sec label="The runner" title="The runner" lead="Where your agents run on your machine, each zone holding only its own keys.">
      <Card data-isolation={iso ? String(iso.findings) : "none"}>
        {!iso ? <Hint>The runner's isolation check has not run yet. mand runner check runs it, and the schedule runs it every 10 minutes.</Hint> : (
          <>
            {iso.findings
              ? <Status tone="bad">{`The isolation check found ${pluralOf(iso.findings, "problem", "problems")} ${ago(iso.at)}. Run mand runner check on your server to see each one.`}</Status>
              : <Status tone="ok">{`The isolation check was clean ${ago(iso.at)}.`}</Status>}
            {Array.isArray(iso.zones) && iso.zones.length ? <Hint>{`Zones checked: ${andList(iso.zones.map(String))}.`}</Hint> : null}
          </>
        )}
      </Card>
    </Sec>
  );
}

/** Agents > Agents: every agent a card, linking to its page; then the accounts, the runtimes and the runner. */
export function AgentsTab({ d, ui }: { d: AgentsRead; ui: UiOf }) {
  const none = !d.agents.some((a) => a.file || a.board);        // no file and no board agent: only roles name them
  const start = () => ui.add("agent", true);
  return (
    <>
      <Top d={d} />
      {none ? (
        <Card className="empty-state" data-agents-none="">
          <p className="s-row-t m-0 font-semibold">No agent yet.</p>
          <Hint>Write an agent's file, then open it as a pull request. Once it merges, push it to your board from here.</Hint>
          <Row><NewAgentButton primary onClick={start} /></Row>
        </Card>
      ) : null}
      {ui.ui.adding.agent ? <NewAgent d={d} ui={ui} onCancel={() => ui.add("agent", false)} /> : null}
      {d.agents.length ? (
        <section className="ag-list grid min-w-0 gap-gap" aria-label="Agents">
          <Row className="ag-list-h justify-between">
            <h2 className="h3 m-0 text-subheading">{none ? "The agents your roles name" : "Agents"}</h2>
            <Row>
              <Hint as="span" data-online="">{`${d.agents.filter(online).length} online`}</Hint>
              {none ? null : <NewAgentButton onClick={start} />}
            </Row>
          </Row>
          <div className="ag-items grid min-w-0 grid-cols-[repeat(auto-fill,minmax(min(100%,var(--container-tile)),1fr))] gap-gap">
            {d.agents.map((a) => <AgentCard key={a.name} a={a} d={d} />)}
          </div>
        </section>
      ) : null}
      <Accounts d={d} />
      <Runtimes d={d} />
      <RunnerSec d={d} />
    </>
  );
}

// --- an agent's page: its header ------------------------------------------------------------------------------------
/** Where it runs, by its mark with the online dot, and what the card marks. */
export function AgentStatus({ a }: { a: Agent }) {
  const rt = a.board && a.board.runtime;
  return (
    <>
      <Who name={a.name} kind="agent" online={rt ? online(a) : null} mark />
      <Hint as="span" data-runs-on="">{runsOn(a)}</Hint>
      <Marks a={a} />
    </>
  );
}

/** Its model, its runtime and its zone, as one line of facts; null where none is known. */
export function agentMeta(a: Agent): string | null {
  const parts = [(a.definition && a.definition.model) || (a.board && a.board.model) || "", a.board?.runtime?.name || "",
    (a.definition && a.definition.zone) || ""].filter(Boolean);
  return parts.length ? parts.join(" · ") : null;
}

/** Push to the board (STK-3122): what mand agents push does for this one agent, behind the kit's confirm. POST
 *  /api/agents/push sends it through the watch's board connection, and the ledger keeps the push as yours. */
function Push({ a }: { a: Agent }) {
  const client = useQueryClient();
  const rights = useRights();
  const [asking, setAsking] = React.useState(false);
  const [done, setDone] = React.useState<{ at: string; said: string[] } | null>(null);
  const push = useMutation({
    mutationFn: () => api<{ said?: string[]; at?: string }>("/api/agents/push", { agent: a.name }),
    meta: { inPlace: true },
    onSuccess: (r) => {
      const at = clockOf(r.at || new Date().toISOString());
      setAsking(false);
      setDone({ at, said: r.said || [] });
      toasts.add({ title: `You pushed ${a.name} to the board at ${at}.` });
      void client.invalidateQueries({ queryKey: ["/api/agents"] });           // the board as the push left it
    },
    onError: () => setAsking(false),
  });
  if (!a.definition) return null;
  const sends = !a.board ? "Mandately makes it on your Claude Code runtime from its file on main"
    : a.board.differs.length ? `It sends its ${andList(a.board.differs)} from its file on main`
    : "It sends what differs from its file on main, with the skills its file names";
  const waits = !a.board || a.board.differs.length || a.board.tools === false || !a.pushed || a.pushed.version !== a.definition.version;
  return (
    <div className="word ag-push grid min-w-0 justify-items-start gap-inline" data-push={a.name}>
      <Confirm label="Push to the board" tone={waits ? "primary" : "quiet"} title={`Push ${a.name} to the board`}
        question={`Push ${a.name} to the board? ${sends}. Mandately records the push as yours.`} yes="Push to the board"
        busy={push.isPending} disabled={rights.starts().disabled} open={asking} buttonHooks={{ "data-starts-change": "" }}
        onOpenChange={(o) => { setAsking(o); if (o) push.reset(); }} onYes={() => push.mutate()} />
      {done ? (
        <div className="ag-pushed-now grid gap-inline" role="status" data-pushed-now={a.name}>
          <p className="posted m-0 text-small text-accent">{`You pushed ${a.name} to the board at ${done.at}.`}</p>
          {done.said.map((line, i) => <Hint key={i}>{line}</Hint>)}
        </div>
      ) : null}
      {push.isError ? <Status tone="bad" data-push-refused="">{push.error.message}</Status> : null}
    </div>
  );
}

/** The header's actions: Push to the board, and Open its file in Settings > Files. */
export function AgentActions({ a }: { a: Agent }) {
  return (
    <>
      <Push a={a} />
      {a.file ? <LinkButton to={fileAddress(a.path)} data-open-file={a.path}>Open its file</LinkButton> : null}
    </>
  );
}

// --- an agent's page: its tabs --------------------------------------------------------------------------------------
function Col({ kind, label, question, children, hook }: { kind: "decide" | "connect"; label: string; question: string; children: React.ReactNode; hook: string }) {
  return (
    <section className="col grid min-w-0 content-start gap-stack" data-col={hook} aria-label={label}>
      <Layer kind={kind} />
      <ColHead label={label} question={question} />
      {children}
    </section>
  );
}
const Say = ({ children, ...rest }: { children: React.ReactNode; [k: `data-${string}`]: string }) => <p className="say m-0" {...rest}>{children}</p>;
const Kv = ({ children }: { children: React.ReactNode }) => (
  <dl className="ag-kv m-0 grid grid-cols-[max-content_minmax(0,1fr)] gap-x-gap gap-y-inline text-small [&_dd]:m-0 [&_dd]:[overflow-wrap:anywhere] [&_dt]:text-muted">{children}</dl>
);
/** The tab's content, its agent named for the tests and a screen reader. */
const Shown = ({ a, children }: { a: Agent; children: React.ReactNode }) => (
  <section className="detail ag-detail grid min-w-0 gap-card-wide" aria-label={`The chosen agent: ${a.name}`} data-shown-agent={a.name}>{children}</section>
);

/** Its definition: what it is for, its model and zone, its instructions (the first lines, Show all), its version and
 *  the rule; Change its definition (or Write its file) opens its Settings. */
function Definition({ a }: { a: Agent }) {
  const go = useGo();
  const head = { kind: "decide" as const, label: "Its definition", question: a.file ? `In ${a.file}` : "No file names it yet", hook: "definition" };
  const settings = () => go(agentPage(a, "settings"));
  if (!a.definition) {
    return (
      <Col {...head}>
        <Say>{a.board ? "Your board has this agent, and no file in .mandately/agents/ names it. Write its file to keep it with your rules."
          : "A role of your register names this agent, and no file defines it yet."}</Say>
        <Row><Button tone="primary" startsChange data-write-file={a.path} onClick={settings}>Write its file</Button></Row>
      </Col>
    );
  }
  const def = a.definition;
  const lines = def.instructions.trim().split("\n");
  return (
    <Col {...head}>
      <Kv>
        <dt>What it is for</dt><dd>{def.role || "Not said"}</dd>
        <dt>Model</dt><dd className="mono font-code text-code">{def.model || "The board's default"}</dd>
        <dt>Zone</dt><dd className="mono font-code text-code">{def.zone || "None"}</dd>
      </Kv>
      <Label>Instructions</Label>
      <FirstRows rows={lines} first={6} noun="lines">
        {(shown, more) => (
          <>
            <div className="prose-box ag-ins rounded-control border border-solid border-border bg-page p-stack" data-instructions="">
              <Prose text={shown.length === lines.length ? def.instructions : shown.join("\n")} />
            </div>
            {more}
          </>
        )}
      </FirstRows>
      <Hint className="mono font-code text-code" data-version={def.version}>{`Version ${def.version}`}</Hint>
      <RuleRef rule={{ file: a.file || "", key: "role, model, zone, skills" }} />
      <Row><Button startsChange data-change-agent={a.name} onClick={settings}>Change its definition</Button></Row>
    </Col>
  );
}

/** Claude Code's sign-in, as the newest setup check that read it says: the stack cannot see the daemon. */
function Signin({ a }: { a: Agent }) {
  const rt = a.board && a.board.runtime;
  if (rt && rt.provider && rt.provider !== "claude") return null;
  const s = a.signin;
  const box = "ig-proof grid gap-inline rounded-card border border-solid p-card";
  if (!s) {
    return (
      <div className={cn(box, "border-border")} data-signin="unread">
        <b>Sign-in not proven yet</b>
        <span className="text-small">Run mand ready on the daemon's machine: it proves Claude Code's sign-in with one short turn.</span>
      </div>
    );
  }
  const ok = s.state !== "missing";
  return (
    <div className={cn(box, ok ? "border-border" : "bad border-danger")} data-signin={s.state}>
      <b className={cn(!ok && "text-danger")}>{ok ? `Sign-in proven ${ago(s.at)}` : `Sign-in refused ${ago(s.at)}`}</b>
      <span className="text-small">{`${s.detail ? `${s.detail}. ` : ""}Read by mand ready on ${s.where}.`}</span>
    </div>
  );
}

/** Where it runs, as the board has it: its runtime and version, its model and skills there, Mandately's tools, Claude
 *  Code's sign-in, what differs from its file and the version last pushed. */
function RunsOn({ a, d }: { a: Agent; d: AgentsRead }) {
  const head = { kind: "connect" as const, label: "Where it runs", question: "As your board has it", hook: "runs-on" };
  const b = a.board;
  if (!b) {
    return (
      <Col {...head}>
        <Say data-not-on-board="">{a.file ? "Not on your board yet. Push to the board makes it on your Claude Code runtime from its file on main."
          : "Not on your board, and no file defines it yet."}</Say>
      </Col>
    );
  }
  const rt = b.runtime;
  const tools = b.tools === null ? "Your sign-in cannot read the board's MCP library, so whether it has Mandately's tools is unread."
    : b.tools ? "It has Mandately's tools." : "It lacks Mandately's tools: a push gives them.";
  const differs = b.differs, p = a.pushed;
  return (
    <Col {...head}>
      <Kv>
        <dt>Runtime</dt>
        <dd data-runtime={rt ? rt.status : ""}>{rt
          ? <><Badge tone={rt.status === "online" ? "ok" : "warn"}>{rt.status === "online" ? "Online" : "Offline"}</Badge>{` ${rt.name}`}</>
          : "Your board did not say"}</dd>
        {rt && rt.version ? <><dt>Version</dt><dd>{rt.version}</dd></> : null}
        <dt>Model</dt><dd className="mono font-code text-code">{b.model || "The runtime's default"}</dd>
        {b.skills.length ? <><dt>Skills</dt><dd><span className="chips flex min-w-0 flex-wrap gap-inline">{b.skills.map((s) => <Chip key={s}>{s}</Chip>)}</span></dd></> : null}
      </Kv>
      <Hint data-tools={String(b.tools)}>{tools}</Hint>
      <Signin a={a} />
      {a.definition ? (differs.length
        ? <Status tone="bad" data-differs-line={differs.join(",")}>{`Its ${andList(differs)} on the board differ from its file. A push sends them.`}</Status>
        : <Status tone="ok" data-differs-line="">The board matches its file.</Status>) : null}
      {a.definition ? (p
        ? <Hint data-pushed={p.version}>
          {`Version ${p.version} pushed ${ago(p.at)}${p.commit ? `, from ${p.commit.slice(0, 7)}` : ""}.`}
          {p.version === a.definition.version ? "" : ` Its file is version ${a.definition.version} now, which waits for a push.`}</Hint>
        : <Hint data-pushed="">Mandately has no push of its file on record.</Hint>) : null}
      <Row>
        <RuleRef rule={d.rules.differs} /><RuleRef rule={d.rules.pushed} />
        {a.signin || !(rt && rt.provider && rt.provider !== "claude") ? <RuleRef rule={d.rules.signin} /> : null}
      </Row>
    </Col>
  );
}

/** Overview: its definition, and where it runs. */
export function AgentOverview({ a, d, ui }: { a: Agent; d: AgentsRead; ui: UiOf }) {
  return (
    <Shown a={a}>
      <OpenedLine pr={ui.ui.opened[a.path]} hooks={{ "data-text-opened": a.path }} />
      <div className="cols grid min-w-0 gap-card-wide roomy:grid-cols-2">
        <Definition a={a} />
        <RunsOn a={a} d={d} />
      </div>
    </Shown>
  );
}

function Stat({ label, value, sub, extra }: { label: string; value: string; sub?: string | null; extra?: React.ReactNode }) {
  return (
    <div className="ag-stat grid min-w-0 content-start gap-px rounded-control border border-solid border-border px-control-x py-control-y" data-stat={label}>
      <Label as="span">{label}</Label>
      <span className="ag-v text-subheading font-semibold">{value}</span>
      {sub ? <Hint as="span">{sub}</Hint> : null}
      {extra || null}
    </div>
  );
}

/** Work: what it did in the last 14 days, its runs and how each ended, the issues it worked on (the latest few, the rest
 *  behind Show all), its minutes, tokens and cost. */
export function AgentWork({ a, d }: { a: Agent; d: AgentsRead }) {
  const x = a.days;
  const box = "wide ag-days grid min-w-0 gap-gap";
  const head = <Label>{`Last ${d.days} days`}</Label>;
  if (!x || (!x.runs && !x.woken)) {
    return (
      <Shown a={a}>
        <div className={box} data-days="0">
          {head}
          <Hint>{a.board ? `No run of ${a.name} started in the last ${d.days} days.` : "It has run nowhere yet."}</Hint>
          <RuleRef rule={d.rules.days} />
        </div>
      </Shown>
    );
  }
  const ended = [`${x.finished} finished`, `${x.failed} failed`, x.running ? `${x.running} running` : "",
    x.stopped ? `${x.stopped} stopped by a usage limit` : ""].filter(Boolean).join(", ");
  const keys = x.issues;
  const issues = keys.length ? (
    <FirstRows rows={keys} first={FEW} noun="issues">
      {(shown, more) => (
        <span className="row ag-keys flex flex-wrap items-center gap-x-gap gap-y-inline" data-issues-shown={String(shown.length)}>
          {shown.map((k) => (
            <AppLink key={k} to={pathOf(`issue:page:${k.trim().toUpperCase()}`, PATHS) || ""} className="mono font-code text-code" data-open-issue={k}>{k}</AppLink>
          ))}
          {more}
        </span>
      )}
    </FirstRows>
  ) : null;
  return (
    <Shown a={a}>
      <div className={box} data-days={String(x.runs)}>
        {head}
        <div className="ag-stats grid min-w-0 grid-cols-[repeat(auto-fill,minmax(min(100%,var(--spacing-number)*1.6),1fr))] gap-gap">
          <Stat label="Runs" value={String(x.runs)} sub={ended} />
          <Stat label="Issues" value={String(x.issues.length)} extra={issues} />
          <Stat label="Minutes" value={String(x.minutes)} />
          <Stat label="Tokens" value={x.tokens === null ? "Not reported" : x.tokens.toLocaleString("en-GB")} />
          <Stat label="Cost" value={x.cost === null ? "Not priced" : money(d, x.cost)}
            sub={x.unpriced ? `${pluralOf(x.unpriced, "run has", "runs have")} no price, so this is a lower bound` : null} />
          {x.woken ? <Stat label="Woken by a word" value={String(x.woken)} sub="Left out of the runs, as in every count of runs" /> : null}
        </div>
        {x.last ? <Hint>{`Its newest run started ${ago(x.last)}.`}</Hint> : null}
        <RuleRef rule={d.rules.days} />
      </div>
    </Shown>
  );
}

/** Capabilities: its roles, each in one line as the canvas says it with the capacity word's number where one stands,
 *  its words and Open <role> in Roles, which marks its row there; then the skills its file names. */
export function AgentCapabilities({ a, d }: { a: Agent; d: AgentsRead }) {
  const go = useGo();
  const head = { kind: "decide" as const, label: "Its roles", question: "What your rules let it do", hook: "roles" };
  const def = a.definition;
  return (
    <Shown a={a}>
      {!a.roles.length ? (
        <Col {...head}>
          <Say>No role in your register names it, so it takes no work by a role. Name it as a role's agent under Roles.</Say>
          <Row><Button data-open-roles="" onClick={() => go("area:roles")}>Open Roles</Button></Row>
        </Col>
      ) : (
        <Col {...head}>
          {a.roles.map((r) => {
            const reg = d.roles.find((x) => x.name === r.name), n = reg && reg.at_once ? reg.at_once.n : r.capacity;
            return (
              <div key={r.name} className="ag-role grid min-w-0 justify-items-start gap-inline border-0 border-b border-solid border-border pb-gap last:border-b-0" data-role={r.name}>
                <p className="m-0" data-role-says=""><span className="strong font-semibold">{r.name}</span>
                  {`: ${r.does.replace(/\.$/, "")}; may ${andList(r.may)}${n === null || n === undefined ? "" : `; takes ${n} at once`}.`}</p>
                <span className="chips flex min-w-0 flex-wrap gap-inline">{r.may.map((w) => <Chip key={w} title={d.may[w] || undefined}>{w}</Chip>)}</span>
                {r.model || r.zone ? <Hint>{[r.model ? `Model ${r.model}` : "", r.zone ? `zone ${r.zone}` : ""].filter(Boolean).join(", ")}</Hint> : null}
                <AppLink to={`${pathOf("area:roles", PATHS) || ""}?role=${encodeURIComponent(r.name)}`} className="text-small" data-open-role={r.name}>{`Open ${r.name} in Roles`}</AppLink>
                <RuleRef rule={{ file: r.file, key: "identity" }} />
              </div>
            );
          })}
        </Col>
      )}
      {def ? (
        <Kv>
          <dt>Skills</dt>
          <dd>{def.skills === null ? <Hint as="span" small={false}>Its file names none, so it keeps the board's.</Hint>
            : def.skills.length ? <span className="chips flex min-w-0 flex-wrap gap-inline" data-skills="">{def.skills.map((s) => <Chip key={s}>{s}</Chip>)}</span> : "None"}</dd>
        </Kv>
      ) : null}
    </Shown>
  );
}

const AGENT_SAYS: Record<string, (v: unknown) => string | null> = {
  role: (v) => (v === null ? "The board shows no description." : `Its description on the board reads: ${v}`),
  model: (v) => (v === null ? "The board's default model." : null),
  zone: (v) => (v === null ? "Wherever its runtime starts it." : null),
  skills: (v) => (v === null ? "It keeps the skills the board gives it." : null),
};
const AGENT_TITLES: Record<string, string> = { role: "What it is for", model: "Model", zone: "Zone", skills: "Skills" };

/** Settings: Change its definition, each key of its file a setting in place (what it is for, its model, zone and
 *  skills), its instructions as the text pattern, and Delete its file as a pull request; for an agent the board or a
 *  role names and no file does, Write its file (the board's copy, else `mand init`'s), as a new file. Close goes back
 *  to its Overview. */
export function AgentSettings({ a, d, ui }: { a: Agent; d: AgentsRead; ui: UiOf }) {
  const go = useGo();
  const close = <Button tone="ghost" data-stop-editing="" onClick={() => go(agentPage(a))}>Close</Button>;
  if (!a.definition) {
    return (
      <Shown a={a}>
        <section className="wide ag-edit grid min-w-0 gap-stack" data-agent-editor={a.name} aria-label={`Write ${a.name}'s file`}>
          <Label>{`Its new file, ${a.path}`}</Label>
          <Hint>{a.board ? "From your board's copy of it. Once it merges, each key is a setting here." : "As mand init writes one. Once it merges, each key is a setting here."}</Hint>
          <NewFile file={a.path} text={a.draft?.text || ""} what={`A file for ${a.name}`} onOpened={(pr) => ui.opened(a.path, pr)} />
          <Row>{close}</Row>
        </section>
      </Shown>
    );
  }
  const path = a.path;
  return (
    <Shown a={a}>
      <section className="wide ag-edit grid min-w-0 gap-stack" data-agent-editor={a.name} aria-label={`Change ${a.name}'s definition`}>
        <Label>{`Changing ${path}`}</Label>
        <div className="ag-fields grid min-w-0 gap-stack wide:grid-cols-2">
          {["role", "model", "zone", "skills"].map((k) => (
            <div key={k} className="ag-set grid min-w-0 content-start" data-ag-key={k}>
              <AgSetting d={d} file={path} at={[k]} title={AGENT_TITLES[k]} says={AGENT_SAYS[k]} />
            </div>
          ))}
        </div>
        <WhereFrom />
        <BodyText d={d} kind="agent" name={a.name} path={path} onOpened={(pr) => ui.opened(path, pr)} />
        <OpenedLine pr={ui.ui.opened[path]} hooks={{ "data-text-opened": path }} />
        <Row>
          <DeleteFile d={d} path={path} what={`${a.name}'s file`} onOpened={(pr) => ui.opened(path, pr)} />
          {close}
        </Row>
      </section>
    </Shown>
  );
}
