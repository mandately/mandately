// Who does the work of a step (today's studio.js `rolesCol`, `mayRoles`; agents.js `agBehind`): the roles whose `may`
// holds its verb, each a card with what it does, who it acts as, its model, how many at once and its zone, its title a
// link to its page in Agents > Roles; and the agent behind each, where it runs, online or not, and whether its sign-in
// is proven, as Agents reads them (/api/agents). Flows > Issues draws them on a phase; Agents draws its own.
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { pathOf } from "@/lib/paths";
import { mayRoles, rolesIn, useStateFiles, type RoleRow } from "@/lib/rules";
import { useSession } from "@/lib/session";
import { isObj } from "@/lib/obj";
import { ago } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { AppLink } from "./link";
import { Hint, NotRead, RuleCard, Skeleton, Status } from "./parts";

/** A role's front matter in one line: who it acts as, its model, how many at once, its zone. */
function meta(f: Record<string, unknown>): string {
  const model = isObj(f.model) ? Object.values(f.model)[0] : f.model;
  return [f.identity === "mandately" ? "acts as Mandately" : isObj(f.identity) ? f.identity.agent : f.identity,
    model, f.capacity ? `${f.capacity} at once` : null, f.zone ? `zone ${f.zone}` : null].filter(Boolean).map(String).join(" · ");
}

/** The roles that may do `verb`, each a card. */
export function RoleCards({ roles, verb }: { roles: RoleRow[]; verb: string }) {
  const can = mayRoles(roles, verb);
  return (
    <>
      {can.length ? (
        <div className="rcards grid min-w-0 gap-gap">
          {can.map((r) => (
            <RuleCard key={r.path} data-role-card={r.path} code={meta(r.front)} says={r.front.does ? String(r.front.does) : null}
              name={<AppLink to={pathOf(`lib:roles:${r.path}`, PATHS) || "/agents/roles"} className="rcard-n justify-self-start font-semibold">{r.title}</AppLink>} />
          ))}
        </div>
      ) : <Hint>{`No role may ${verb} yet.`}</Hint>}
      <Hint>Any role here can take the work; the conductor chooses which.</Hint>
    </>
  );
}

/** The roles of the register that may do `verb` (`name` the step it is, for a screen reader's sake). */
export function RolesFor({ verb, name }: { verb: string; name: string }) {
  const files = useStateFiles();
  if (files.isPending) return <div aria-busy="true" aria-label={`Reading the roles that may ${name}`}><Skeleton lines={2} /></div>;
  return <RoleCards roles={rolesIn(files.data?.files)} verb={verb} />;
}

export type AgentRead = { name: string; board?: { runtime?: { provider?: string; name?: string; status?: string } | null; model?: string; tools?: boolean } | null;
  definition?: { model?: string } | null; signin?: { state: string; at: string } | null };

/** Each agent behind the roles, as `/api/agents` reads it. */
export function AgentsOf({ names, agents }: { names: string[]; agents: AgentRead[] }) {
  return (
    <div className="ag-behind-of grid min-w-0 gap-gap" data-behind-of={JSON.stringify(names)}>
      {names.map((n) => {
        const a = agents.find((x) => x.name.toLowerCase() === n.toLowerCase());
        const rt = a?.board?.runtime;
        const runs = !a || !a.board ? "Not on your board yet" : !rt ? "On your board"
          : `${rt.provider === "claude" ? "Claude Code" : rt.provider || "A runtime"} on ${rt.name}, ${rt.status === "online" ? "online" : "offline"}`;
        const model = a && (a.board?.model || a.definition?.model);
        const s = a?.signin;
        const signin = !a || (rt && rt.provider && rt.provider !== "claude") ? "" : !s ? "Sign-in not proven yet."
          : s.state === "missing" ? `Sign-in refused ${ago(s.at)}.` : `Sign-in proven ${ago(s.at)}.`;
        return (
          <div key={n} className="ag-behind grid min-w-0 gap-px" data-behind={n}>
            <span className="strong font-semibold">{n}</span>
            <Hint as="span">{runs}</Hint>
            {model || a?.board?.tools ? <Hint as="span" className="mono font-code text-label">{[model, a?.board?.tools ? "Mandately's tools" : ""].filter(Boolean).join(" · ")}</Hint> : null}
            {signin ? <Hint as="span" data-behind-signin={s ? s.state : "unread"}>{signin}</Hint> : null}
          </div>
        );
      })}
    </div>
  );
}

/** The agent behind each role on a step (board 22's "The agent behind it"); on mand admin with no stack, not read. */
export function AgentsBehind({ agents }: { agents: string[] }) {
  const team = useSession().session?.mode === "team";
  const read = useQuery<{ agents: AgentRead[] }, Error>({ queryKey: ["/api/agents", {}], queryFn: () => api("/api/agents"), enabled: team && agents.length > 0 });
  if (!agents.length) return null;
  if (!team) return <NotRead />;
  if (read.isError) return <Status tone="bad">{read.error.message}</Status>;
  if (!read.data) return <div aria-busy="true"><Skeleton lines={2} /></div>;
  return <AgentsOf names={agents} agents={read.data.agents} />;
}
