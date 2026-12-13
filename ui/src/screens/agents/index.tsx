// Agents > Agents, Roles and Skills (STK-3077, STK-3727; decisions UI2, UI4, UI19 and UI31 in the operating company's
// docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppAgents), on the kit: three menu items beside Runner, each
// a list at its own address (/agents, /agents/roles, /agents/skills) with its own read (STK-5473: /api/agents,
// /api/roles, /api/skills, cli/agents.py `VIEWS`), then an item's page, then its sections, each an address (`?tab=`) and
// its own read, the item's header filled from its list's row at once; the board part is what the watch last read with
// its own sign-in (`keep_board`). Agents: every agent of the team,
// once, by name, a card each, which opens the agent's own page (/agents/<file>: Overview, Work, Capabilities and
// Settings). Roles: the register, the control issue's capacity word where one stands, routing.yml, and what each word a
// role may hold lets its agent do; a role's name opens its own page (/agents/roles/<file>: Overview and Settings).
// Skills: the team's skills, the folder of each, who holds it or that nobody does, each changed in place. Every row
// names its rule with its file. Each key of an agent's, a role's, a skill's front matter and of routing.yml is the one
// setting (STK-4071), each opening its own pull request; Open its file opens it in Settings > Files. On mand admin with
// no stack, Agents and Skills are not read, and Roles draws the register from the rules files. Today's admin/agents.js
// is the spec: its words and hooks are kept.
import { Button } from "@/kit/controls";
import { OutLink, useGo } from "@/kit/link";
import { Again, Page } from "@/kit/page";
import { ReadOnlySays } from "@/kit/people";
import { AsOf, Card, Hint, NotRead, Row } from "@/kit/parts";
import { Part, SectionLinks, sectionsAt } from "@/kit/section";
import { FactsSkeleton, RowsSkeleton, TilesSkeleton } from "@/kit/shapes";
import { useRead, useRow } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useStateFiles } from "@/lib/rules";
import { useSearchParam } from "@/lib/search";
import { capital } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";
import { AgentActions, AgentCapabilities, AgentOverview, AgentSettings, AgentStatus, AgentWork, AgentsTab, agentMeta } from "./agent";
import { useUi, type Agent, type AgentsRead, type RoleRow } from "./parts";
import { RoleActions, RoleLocal, RoleOverview, RoleSettings, RoleStatus, RolesLocal, RolesTab, roleMeta, useRoleName } from "./roles";
import { SkillsTab } from "./skills";

type Tab = "area:agents" | "area:roles" | "area:skills" | "area:runner";
// The area's lists (the canvas's AppAgents), each a link to its address: the three drawn here, then Runner; each list
// reads /api/<its last part>.
const TABS: { value: Tab; label: string; to: string }[] = [{ value: "area:agents", label: "Agents", to: "/agents" },
  { value: "area:roles", label: "Roles", to: "/agents/roles" }, { value: "area:skills", label: "Skills", to: "/agents/skills" },
  { value: "area:runner", label: "Runner", to: "/agents/runner" }];
const DOCS = "https://mandately.dev/agents-and-automation/agents-as-files";
const LEAD: Record<string, string> = {
  "area:agents": "Each agent your board runs: its definition, the roles it acts in, where it runs and what it did in the last 14 days. A change to an agent is a pull request.",
  "area:roles": "The work each role does, what it may do, who acts as it and how many items it takes at once. Your file for a role replaces the default pack's; a change is a pull request.",
  "area:skills": "The skills in skills/ and .claude/skills/ on main, and the agents that hold each. An agent holds one when its file names it. A skill's text changes as a pull request.",
};
const LOCAL_LEAD = "Each agent your board runs: its definition, the roles it acts in, where it runs and its skills.";
/** A file's name as a name, before the read says the agent's or the role's own (`chief-of-staff.md`: "Chief of staff"). */
const fromFile = (path: string) => capital(path.split("/").pop()!.replace(/\.md$/, "").replace(/-/g, " "));

/** mand admin on a laptop with no stack: the board and the ledger are on the stack; the agent files are here. */
function AgentsLocal() {
  const go = useGo();
  const state = useStateFiles();
  const files = (state.data?.files || []).filter((f) => f.capability === "agents");
  return (
    <>
      <Card className="nb-area">
        <NotRead run="mand agents check" />
        <Row><OutLink href={DOCS}>Read how agents are kept as files</OutLink></Row>
      </Card>
      {files.length ? (
        <Card className="ag-local-files gap-0 p-0 wide:p-0" aria-label="Your agent files">
          {files.map((f) => (
            <div key={f.path} className="s-row flex min-w-0 items-start justify-between gap-stack border-0 border-t border-solid border-border p-card first:border-t-0">
              <div className="s-row-l grid min-w-0 gap-inline">
                <p className="s-row-t m-0 font-semibold">{f.title}</p>
                <Hint className="s-row-d">{typeof f.front?.role === "string" ? f.front.role : ""}</Hint>
              </div>
              <div className="s-row-c"><Button data-open-file={f.path} onClick={() => go(`file:${f.path}`)}>Open its file</Button></div>
            </div>
          ))}
        </Card>
      ) : null}
    </>
  );
}

/** A read's "As of" and the page's Read again, on the right of its heading. */
const Head = ({ as_of }: { as_of?: string }) => <>{as_of ? <AsOf iso={as_of} /> : null}<Again hook="agents-read" /></>;

/** The area's lists: Agents, Roles or Skills, each its own read, under the area's links. */
function Lists({ tab }: { tab: Tab }) {
  const rights = useRights();
  const ui = useUi();
  const at = TABS.find((t) => t.value === tab) || TABS[0];
  const read = useRead<AgentsRead>(`/api/${at.to.split("/").pop()}`, {}, rights.team);
  const lead = !rights.team && tab === "area:agents" ? LOCAL_LEAD : LEAD[tab];
  return (
    <Page kicker="Agents" title={at.label} lead={lead} actions={rights.team ? <Head as_of={read.data?.as_of} /> : undefined}>
      <SectionLinks label="Agents, roles, skills and the runner" current={at.to}
        links={TABS.map((t) => ({ ...t, hooks: { "data-tab": t.value } }))} />
      {!rights.team ? (
        tab === "area:agents" ? <AgentsLocal /> : tab === "area:roles" ? <RolesLocal ui={ui} /> : <NotRead card run="mand skills check" />
      ) : (
        <Part name={tab} read={read} className="agents gap-card" hooks={{ "data-agents": "" }}
          shape={tab === "area:agents" ? <TilesSkeleton n={6} /> : <Card><RowsSkeleton n={6} /></Card>}>
          {(d) => (
            <>
              <ReadOnlySays />
              {tab === "area:roles" ? <RolesTab d={d} ui={ui} /> : tab === "area:skills" ? <SkillsTab d={d} ui={ui} /> : <AgentsTab d={d} ui={ui} />}
            </>
          )}
        </Part>
      )}
    </Page>
  );
}

const AGENT_TABS = { overview: "Overview", work: "Work", capabilities: "Capabilities", settings: "Settings" };
const ROLE_TABS = { overview: "Overview", settings: "Settings" };
const SHAPES: Record<string, React.ReactNode> = { overview: <FactsSkeleton n={6} />, work: <TilesSkeleton n={5} />,
  capabilities: <Card><RowsSkeleton /></Card>, settings: <FactsSkeleton n={4} /> };

/** An item's page (an agent's, a role's): its header from its list's row at once, then from its own read (`kind`'s route,
 *  `?path=`), then its sections, each an address (`?tab=`, the plain address its first) and each its own read
 *  (`/api/<kind>-<tab>`, its first the item's own); Settings names its file, so Go to opens it (`data-opens`). */
function ItemOf<T extends string, I extends Agent | RoleRow>({ kind, path, tabs, list, head, name, lead, local, children }: {
  kind: "agent" | "role"; path: string; tabs: Record<T, string>; list: (d: AgentsRead) => I[]; name?: string | null; lead: string;
  head: (x: I) => Omit<React.ComponentProps<typeof Page>, "children" | "kicker">; local: React.ReactNode; children: (tab: T, d: AgentsRead, x: I) => React.ReactNode;
}) {
  const team = useRights().team, query = { path };
  const route = (t: string) => (t === "overview" ? `/api/${kind}` : `/api/${kind}-${t}`), on = (d?: AgentsRead) => d && list(d).find((x) => x.path === path);
  const [tab, links] = sectionsAt(useSearchParam("tab")[0], capital(kind), location.pathname, tabs, undefined,
    (t) => ({ ahead: [[route(t), query]], hooks: { "data-opens": t === "settings" ? path : undefined } }));
  const read = useRead<AgentsRead>(route("overview"), query, team), part = useRead<AgentsRead>(route(tab), query, team);
  const row = useRow<I>(`/api/${kind}s`, (d: AgentsRead) => on(d)), x = on(read.data) ?? row;
  const h = { kicker: "Agents", ...(x ? head(x) : { title: name || fromFile(path), lead }) };
  return (
    <Page {...h} actions={team ? <>{h.actions}<Head as_of={read.data?.as_of} /></> : undefined}>
      {!team ? local : (
        <div className="grid min-w-0 gap-card">
          {links}
          <Part name={tab} read={part} className="gap-card" shape={SHAPES[tab]}>{(d) => { const y = on(d); return y ? <><ReadOnlySays />{children(tab, d, y)}</> : null; }}</Part>
        </div>
      )}
    </Page>
  );
}

/** An agent's own page (/agents/<file>, today's agents.js `agDetail`): Overview, Work, Capabilities and Settings. */
function AgentPage({ path }: { path: string }) {
  const ui = useUi();
  return (
    <ItemOf kind="agent" path={path} tabs={AGENT_TABS} list={(d) => d.agents} local={<NotRead card run="mand agents check" />} lead={LOCAL_LEAD}
      head={(a) => ({ title: a.name, status: <AgentStatus a={a} />, lead: agentMeta(a), actions: <AgentActions a={a} /> })}>
      {(tab, d, a) => tab === "work" ? <AgentWork a={a} d={d} /> : tab === "capabilities" ? <AgentCapabilities a={a} d={d} />
        : tab === "settings" ? <AgentSettings a={a} d={d} ui={ui} /> : <AgentOverview a={a} d={d} ui={ui} />}
    </ItemOf>
  );
}

/** A role's own page (/agents/roles/<file>, today's agents.js `agRoleEditor`): Overview and Settings. */
function RolePage({ path }: { path: string }) {
  const ui = useUi();
  return (
    <ItemOf kind="role" path={path} tabs={ROLE_TABS} list={(d) => d.roles} local={<RoleLocal path={path} />} name={useRoleName(path)}
      lead={LEAD["area:roles"]} head={(r) => ({ title: r.name, status: <RoleStatus r={r} />, lead: roleMeta(r), actions: <RoleActions r={r} /> })}>
      {(tab, d, r) => tab === "settings" ? <RoleSettings r={r} d={d} ui={ui} /> : <RoleOverview r={r} d={d} />}
    </ItemOf>
  );
}

export default function Agents({ view }: ScreenProps) {
  if (view.startsWith("lib:agents:")) return <AgentPage key={view} path={view.slice("lib:agents:".length)} />;
  if (view.startsWith("lib:roles:")) return <RolePage key={view} path={view.slice("lib:roles:".length)} />;
  return <Lists tab={(view || "area:agents") as Tab} />;
}
