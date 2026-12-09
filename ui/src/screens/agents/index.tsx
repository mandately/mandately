// Agents > Agents, Roles and Skills (STK-3077, STK-3727; decisions UI2, UI4, UI19 and UI31 in the operating company's
// docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppAgents), on the kit: three tabs beside Runner, each at
// its own address (/agents, /agents/roles, /agents/skills), all drawn from one read, GET /api/agents (cli/agents.py
// `data`), whose board part is read with the signed-in person's own Multica sign-in. Agents: every agent of the team,
// once, by name, a card each, which opens the agent's own page (/agents/<file>: Overview, Work, Capabilities and
// Settings). Roles: the register, the control issue's capacity word where one stands, routing.yml, and what each word a
// role may hold lets its agent do; a role's name opens its own page (/agents/roles/<file>: Overview and Settings).
// Skills: the team's skills, the folder of each, who holds it or that nobody does, each changed in place. Every row
// names its rule with its file. Each key of an agent's, a role's, a skill's front matter and of routing.yml is the one
// setting (STK-4071), each opening its own pull request; Open its file opens it in Settings > Files. On mand admin with
// no stack, Agents and Skills are not read, and Roles draws the register from the rules files. Today's admin/agents.js
// is the spec: its words and hooks are kept.
import { Button } from "@/kit/controls";
import { useGo } from "@/kit/link";
import { ItemPage, Page, Read } from "@/kit/page";
import { ReadOnlySays } from "@/kit/people";
import { Card, Hint, NotRead, Row, Tabs } from "@/kit/parts";
import { useRead } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useStateFiles } from "@/lib/rules";
import type { ScreenProps } from "@/shell/screens";
import { AgentActions, AgentCapabilities, AgentOverview, AgentSettings, AgentStatus, AgentWork, AgentsTab, agentMeta } from "./agent";
import { useUi, type AgentsRead } from "./parts";
import { RoleActions, RoleLocal, RoleOverview, RoleSettings, RoleStatus, RolesLocal, RolesTab, roleMeta, useRoleName } from "./roles";
import { SkillsTab } from "./skills";

type Tab = "area:agents" | "area:roles" | "area:skills" | "area:runner";
// The tabs of the area (the canvas's AppAgents): the three drawn here, then Runner.
const TABS: { value: Tab; label: string }[] = [{ value: "area:agents", label: "Agents" }, { value: "area:roles", label: "Roles" },
  { value: "area:skills", label: "Skills" }, { value: "area:runner", label: "Runner" }];
const DOCS = "https://mandately.dev/agents-and-automation/agents-as-files";
const LEAD: Record<string, string> = {
  "area:agents": "Each agent your board runs: its definition, the roles it acts in, where it runs and what it did in the last 14 days. A change to an agent is a pull request.",
  "area:roles": "The work each role does, what it may do, who acts as it and how many items it takes at once. Your file for a role replaces the default pack's; a change is a pull request.",
  "area:skills": "The skills in skills/ and .claude/skills/ on main, and the agents that hold each. An agent holds one when its file names it. A skill's text changes as a pull request.",
};
const LOCAL_LEAD = "Each agent your board runs: its definition, the roles it acts in, where it runs and its skills.";
/** A file's name as a name, before the read says the agent's or the role's own (`chief-of-staff.md`: "Chief of staff"). */
const fromFile = (path: string) => { const s = path.split("/").pop()!.replace(/\.md$/, "").replace(/-/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };

/** mand admin on a laptop with no stack: the board and the ledger are on the stack; the agent files are here. */
function AgentsLocal() {
  const go = useGo();
  const state = useStateFiles();
  const files = (state.data?.files || []).filter((f) => f.capability === "agents");
  return (
    <>
      <Card className="nb-area">
        <NotRead run="mand agents check" />
        <Row><a href={DOCS} target="_blank" rel="noopener noreferrer">Read how agents are kept as files</a></Row>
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

/** The area's lists: Agents, Roles or Skills, under today's tab row. */
function Lists({ tab }: { tab: Tab }) {
  const rights = useRights();
  const go = useGo();
  const ui = useUi();
  const read = useRead<AgentsRead>("/api/agents", {}, rights.team);
  const title = TABS.find((t) => t.value === tab)?.label || "Agents";
  const lead = !rights.team && tab === "area:agents" ? LOCAL_LEAD : LEAD[tab];
  return (
    <Page kicker="Agents" title={title} lead={lead}>
      <Tabs tabs={TABS} value={tab} onValueChange={(v) => { if (v !== tab) go(v); }} label="Agents, roles, skills and the runner" className="ag-tabs" />
      {!rights.team ? (
        tab === "area:agents" ? <AgentsLocal /> : tab === "area:roles" ? <RolesLocal ui={ui} /> : <NotRead card run="mand skills check" />
      ) : (
        <Read query={read} empty={null} isEmpty={() => false} skeleton={8}>
          {(d) => (
            <div className="agents grid min-w-0 gap-card" data-agents="">
              <ReadOnlySays />
              {tab === "area:roles" ? <RolesTab d={d} ui={ui} /> : tab === "area:skills" ? <SkillsTab d={d} ui={ui} /> : <AgentsTab d={d} ui={ui} />}
            </div>
          )}
        </Read>
      )}
    </Page>
  );
}

const AGENT_TABS = [{ value: "overview", label: "Overview" }, { value: "work", label: "Work" },
  { value: "capabilities", label: "Capabilities" }, { value: "settings", label: "Settings" }] as const;
const ROLE_TABS = [{ value: "overview", label: "Overview" }, { value: "settings", label: "Settings" }] as const;

/** An agent's own page (/agents/<file>, today's agents.js `agDetail`), divided by tabs. */
function AgentPage({ path }: { path: string }) {
  const ui = useUi();
  const of = (d: AgentsRead) => d.agents.find((x) => x.path === path);
  return (
    <ItemPage<AgentsRead> route="/api/agents" kicker="Agents" name={fromFile(path)} nameOf={(d) => of(d)?.name || fromFile(path)}
      tabs={AGENT_TABS} skeleton={8}
      status={(d) => { const a = of(d); return a ? <AgentStatus a={a} /> : null; }}
      meta={(d) => { const a = of(d); return a ? agentMeta(a) : null; }}
      actions={(d) => { const a = of(d); return a ? <AgentActions a={a} /> : null; }}
      localLead={LOCAL_LEAD} notRead={<NotRead card run="mand agents check" />}>
      {(tab, d) => {
        const a = of(d);
        if (!a) return null;
        return (
          <>
            <ReadOnlySays />
            {tab === "work" ? <AgentWork a={a} d={d} /> : tab === "capabilities" ? <AgentCapabilities a={a} d={d} />
              : tab === "settings" ? <AgentSettings a={a} d={d} ui={ui} /> : <AgentOverview a={a} d={d} ui={ui} />}
          </>
        );
      }}
    </ItemPage>
  );
}

/** A role's own page (/agents/roles/<file>, today's agents.js `agRoleEditor`), divided by tabs. */
function RolePage({ path }: { path: string }) {
  const ui = useUi();
  const local = useRoleName(path);
  const of = (d: AgentsRead) => d.roles.find((x) => x.path === path);
  return (
    <ItemPage<AgentsRead> route="/api/agents" kicker="Agents" name={local || fromFile(path)}
      nameOf={(d) => of(d)?.name || local || fromFile(path)} tabs={ROLE_TABS} skeleton={8}
      status={(d) => { const r = of(d); return r ? <RoleStatus r={r} /> : null; }}
      meta={(d) => { const r = of(d); return r ? roleMeta(r) : null; }}
      actions={(d) => { const r = of(d); return r ? <RoleActions r={r} /> : null; }}
      localLead={LEAD["area:roles"]} notRead={<RoleLocal path={path} />}>
      {(tab, d) => {
        const r = of(d);
        if (!r) return null;
        return (
          <>
            <ReadOnlySays />
            {tab === "settings" ? <RoleSettings r={r} d={d} ui={ui} /> : <RoleOverview r={r} d={d} />}
          </>
        );
      }}
    </ItemPage>
  );
}

export default function Agents({ view }: ScreenProps) {
  if (view.startsWith("lib:agents:")) return <AgentPage key={view} path={view.slice("lib:agents:".length)} />;
  if (view.startsWith("lib:roles:")) return <RolePage key={view} path={view.slice("lib:roles:".length)} />;
  return <Lists tab={(view || "area:agents") as Tab} />;
}
