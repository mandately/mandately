// Agents > Skills (today's agents.js `agSkillsPage`, `agSkillRow`, `agNewSkill`, `agPackSkills`): the team's skills in
// skills/ and .claude/skills/ on main, the folder of each and the agents that hold it, or that nobody does, with the
// version the board holds beside its file's; its words a setting in place (Change its words) and its files the text
// pattern (Change its text), each opened as a pull request of the skill's files; its own Push to the board (STK-4501),
// what `mand skills push` does for that one skill; New skill; the board's own skills; and the default pack's, read-only.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Confirm } from "@/kit/confirm";
import { Button } from "@/kit/controls";
import { toasts } from "@/kit/overlays";
import { Who } from "@/kit/people";
import { Badge, Card, Chip, Hint, Label, Row, RuleRef, Said, Status, Table } from "@/kit/parts";
import type { Opened } from "@/kit/pull-request";
import { api } from "@/lib/api";
import { useRights } from "@/lib/rights";
import { pluralOf, andList, clockOf, slug } from "@/lib/words";
import { AgSetting, Naming, NewFile, OpenedLine, SkillText, Top, type AgentsRead, type Skill, type UiOf } from "./parts";

const COLS = "roomy:grid-cols-[minmax(0,2fr)_minmax(0,1.4fr)_minmax(0,1.4fr)_minmax(0,auto)]";

/** New skill: its name, then the SKILL.md it adds in skills/, opened as a pull request. */
function NewSkill({ d, ui, onCancel }: { d: AgentsRead; ui: UiOf; onCancel: () => void }) {
  return (
    <Naming kind="skill" label="The new skill's name" placeholder="such as code-review" onCancel={onCancel}
      then={(name) => {
        const n = slug(name);
        return <NewFile key={n} file={`skills/${n}/SKILL.md`} text={d.starters.skill.replace(/^name: .*$/m, `name: ${n}`)} what={`A new skill, ${n}`}
          onOpened={(pr) => ui.opened(`skills/${n}/SKILL.md`, pr)} />;
      }}
      taken={(name) => (d.skills.some((x) => x.name === slug(name)) ? `${slug(name)} is a skill already: Change its text on its row changes it.` : null)} />
  );
}

/** The version the board holds beside its file's: from the person's read of the board, else the ledger's last push. */
function versionLine(s: Skill): string {
  const held = s.board_holders;
  const others = held && [...held].sort().join() !== [...s.holders].sort().join()
    ? ` Your board gives it to ${held.length ? andList(held) : "no agent"}.` : "";
  if (held === null || held === undefined) {             // the board unread: the ledger's last push
    return !s.on_board ? `Version ${s.version}, not on your board yet.`
      : s.pushed && s.pushed !== s.version ? `Version ${s.version}; your board holds ${s.pushed}.` : `Version ${s.version}, on your board.`;
  }
  if (!s.on_board) return `Version ${s.version}, not on your board yet.`;
  return (s.board === s.version ? `Version ${s.version}, on your board.` : `Version ${s.version} in ${s.path}; your board holds ${s.board || "a version Mandately did not push"}.`) + others;
}

/** Whether a push would change the board: its text or who holds it differs from its file on main. */
const skillWaits = (s: Skill) => !s.on_board || (s.board !== undefined && s.board !== null && s.board !== s.version)
  || (!!s.board_holders && [...s.board_holders].sort().join() !== [...s.holders].sort().join());

/** Push to the board on one skill (STK-4501): what mand skills push does for that skill, behind the kit's confirm. POST
 *  /api/skills/push sends it through the watch's board connection, and the ledger keeps the push as yours. */
function SkillPush({ s }: { s: Skill }) {
  const client = useQueryClient();
  const rights = useRights();
  const [asking, setAsking] = React.useState(false);
  const [done, setDone] = React.useState<{ at: string; said: string[] } | null>(null);
  const push = useMutation({
    mutationFn: () => api<{ said?: string[]; at?: string }>("/api/skills/push", { skill: s.name }),
    meta: { inPlace: true },
    onSuccess: (r) => {
      const at = clockOf(r.at || new Date().toISOString());
      setAsking(false);
      setDone({ at, said: r.said || [] });
      toasts.add({ title: `You pushed ${s.name} to the board at ${at}.` });
      void client.invalidateQueries({ queryKey: ["/api/agents"] });           // the board as the push left it
    },
    onError: () => setAsking(false),
  });
  const gives = s.holders.length ? `gives it to ${andList(s.holders)}` : "gives it to no agent, as no agent's file names it";
  const sends = !s.on_board ? `Mandately makes it on your board from ${s.path} on main, and ${gives}`
    : s.board && s.board !== s.version ? `It sends version ${s.version} from ${s.path} on main, and ${gives}`
    : `It sends what differs from ${s.path} on main, and ${gives}`;
  return (
    <div className="word ag-push grid min-w-0 justify-items-start gap-inline roomy:justify-items-end" data-skill-push={s.name}>
      <Confirm label="Push to the board" tone={skillWaits(s) ? "primary" : "quiet"} title={`Push ${s.name} to the board`}
        question={`Push ${s.name} to the board? ${sends}. Mandately records the push as yours.`} yes="Push to the board"
        busy={push.isPending} disabled={rights.starts().disabled} open={asking} buttonHooks={{ "data-starts-change": "" }}
        onOpenChange={(o) => { setAsking(o); if (o) push.reset(); }} onYes={() => push.mutate()} />
      {done ? (
        <div className="ag-pushed-now grid gap-inline" role="status" data-skill-pushed-now={s.name}>
          <p className="posted m-0 text-small text-accent">{`You pushed ${s.name} to the board at ${done.at}.`}</p>
          {done.said.map((line, i) => <Hint key={i}>{line}</Hint>)}
        </div>
      ) : null}
      {push.isError ? <Status tone="bad" data-skill-push-refused="">{push.error.message}</Status> : null}
    </div>
  );
}

/** One skill: its name and what it is for, its folder, who holds it (or held by nobody), the version the board holds
 *  beside its file's, and Push to the board, Change its words and Change its text. */
function SkillRow({ s, ui, editing, said, onEdit }: { s: Skill; ui: UiOf; editing: boolean; said: Opened | undefined; onEdit: () => void }) {
  const k = `${s.path}/SKILL.md`, on = !!ui.ui.open[k];
  return (
    <div className={`ag-skill grid min-w-0 grid-cols-1 items-start gap-stack border-0 border-b border-solid border-border px-card py-stack ${COLS}`} data-team-skill={s.name}>
      <div className="ag-skill-n grid min-w-0 content-start gap-inline [overflow-wrap:anywhere]">
        <p className="strong mono m-0 font-code font-semibold">{s.name}</p>
        <Hint>{s.description}</Hint>
        <Hint className="mono font-code text-code" data-skill-version={s.version} data-skill-board={s.board || ""}>{versionLine(s)}</Hint>
      </div>
      <div className="ag-skill-f grid min-w-0 content-start gap-inline [overflow-wrap:anywhere]">
        <span className="mono font-code text-code" data-skill-folder={s.path}>{s.path}</span>
        {s.files.length ? <Hint as="span">{pluralOf(s.files.length, "supporting file", "supporting files")}</Hint> : null}
        <RuleRef rule={{ file: `${s.path}/SKILL.md`, key: "name" }} />
      </div>
      <div className="ag-skill-w grid min-w-0 content-start gap-inline" data-holders={String(s.holders.length)}>
        {s.holders.length ? s.holders.map((n) => <Who key={n} name={n} kind="agent" />)
          : <Hint as="span" data-held-by-nobody="">Held by nobody</Hint>}
      </div>
      <div className="ag-skill-c grid min-w-0 justify-items-start gap-inline roomy:justify-items-end">
        {said ? <OpenedLine pr={said} hooks={{ "data-skill-opened": said.pull_request || "" }} /> : null}
        <SkillPush s={s} />
        <Button tone="ghost" startsChange className="ag-ch" data-opens={k} aria-expanded={on} aria-label={`${on ? "Close" : "Change"} ${s.name}'s words`}
          onClick={() => ui.flip(k)}>{on ? "Close" : "Change its words"}</Button>
        {editing ? null : <Button startsChange data-change-skill={s.name} onClick={onEdit}>Change its text</Button>}
        <OpenedLine pr={ui.ui.opened[`skills/${s.name}/SKILL.md`]} hooks={{ "data-text-opened": `skills/${s.name}/SKILL.md` }} />
      </div>
    </div>
  );
}

/** The default pack's skills, which mand init gives each role's agent: read-only, named as the pack's, each with whether
 *  your skills/ holds it. */
function PackSkills({ d }: { d: AgentsRead }) {
  const p = d.pack_skills;
  if (!p || !p.skills.length) return null;
  return (
    <Card className="ag-pack-skills" data-pack-skills="">
      <h2 className="h3 m-0 text-subheading">The default pack's skills</h2>
      <Hint>mand init writes each of these into skills/ for the agents of the roles beside it. Read-only here: your own skills are above.</Hint>
      <Table head={["Skill", "Given to", "In your skills/"]} caption="The default pack's skills and the roles that get each">
        {p.skills.map((x) => (
          <tr key={x.name} data-pack-skill={x.name}>
            <td className="mono font-code text-code">{x.name}</td>
            <td>{andList(x.roles)}</td>
            <td><Badge tone={x.team ? "ok" : "neutral"}>{x.team ? "Yes" : "No"}</Badge></td>
          </tr>
        ))}
      </Table>
      <RuleRef rule={p.rule} />
    </Card>
  );
}

export function SkillsTab({ d, ui }: { d: AgentsRead; ui: UiOf }) {
  const [editing, setEditing] = React.useState<string | null>(null);     // the skill whose text is open, one at a time
  const [opened, setOpened] = React.useState<Record<string, Opened>>({}); // on its row until the page reads the skill again
  const edit = (name: string) => { setOpened((o) => { const n = { ...o }; delete n[name]; return n; }); setEditing(name); };
  return (
    <>
      <Top d={d} />
      <Row><Button startsChange data-new-skill="" onClick={() => ui.add("skill", true)}>New skill</Button></Row>
      {ui.ui.adding.skill ? <NewSkill d={d} ui={ui} onCancel={() => ui.add("skill", false)} /> : null}
      {d.skills.length ? (
        <Card className="ag-skills gap-0 p-0 wide:p-0" aria-label="The team's skills">
          <div className={`ag-skill-h hidden min-w-0 gap-stack border-0 border-b border-solid border-border px-card py-stack roomy:grid ${COLS}`} aria-hidden="true">
            {["Skill", "Folder", "Who holds it", ""].map((t, i) => <Label key={i} as="span">{t}</Label>)}
          </div>
          {d.skills.map((s) => (
            <React.Fragment key={s.name}>
              <SkillRow s={s} ui={ui} editing={editing === s.name} said={opened[s.name]} onEdit={() => edit(s.name)} />
              {ui.ui.open[`${s.path}/SKILL.md`] ? (
                <div className="pad ag-key-edit grid min-w-0 border-0 border-b border-solid border-border p-card" data-skill-setting={s.name}>
                  <AgSetting d={d} file={`${s.path}/SKILL.md`} at={["description"]} title="What it is for" />
                </div>
              ) : null}
              {editing === s.name ? (
                <div className="px-card pb-card">
                  <SkillText name={s.name} onClose={() => setEditing(null)}
                    onOpened={(pr) => { setOpened((o) => ({ ...o, [s.name]: pr })); setEditing(null); }} />
                </div>
              ) : null}
            </React.Fragment>
          ))}
        </Card>
      ) : (
        <Card className="empty-state" data-skills-none="">
          <p className="s-row-t m-0 font-semibold">No skill yet.</p>
          <Hint>Your repository has no skill on main yet. A skill is a folder in skills/ or .claude/skills/ with its SKILL.md.</Hint>
        </Card>
      )}
      {d.board_skills.length ? (
        <Hint data-board-skills="">Your board's own skills, not in your repository:{" "}
          <span className="chips inline-flex flex-wrap gap-inline">{d.board_skills.map((n) => <Chip key={n}>{n}</Chip>)}</span></Hint>
      ) : null}
      <Hint data-skills-push="">
        <Said text="Push to the board on a skill does what `mand skills push` does for that skill: its text from main, given to the agents whose file names it. An agent's Push to the board sends the skills its file names. Mandately pushes with its own Multica account." />
      </Hint>
      <Row><RuleRef rule={d.rules.skills} /><RuleRef rule={d.rules.holders} /><RuleRef rule={d.rules.skill_push} /></Row>
      <PackSkills d={d} />
    </>
  );
}
