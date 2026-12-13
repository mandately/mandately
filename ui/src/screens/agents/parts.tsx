// What Agents > Agents, Roles and Skills share (today's agents.js `agSetting`, `agChoices`, `agNewFile`, `agNaming`,
// `agChange`, `agTextEditor`, `agSkillPr`, `agOpened`, `agDelete`, `agWhereFrom`, `agTop`): the one read's shape
// (GET /api/agents, cli/agents.py `data`), each key of an agent's, a role's, a skill's file and of routing.yml as the
// kit's one setting from the answer the read carries (`settings`, by `JSON.stringify([file, ...key])`), a new file named
// then shown with its lines, a change of several lines, a text below its front matter (or a skill's files) opened as one
// pull request, and Delete its file. Each keeps today's hooks and words.
import * as React from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Confirm, useAsk } from "@/kit/confirm";
import { Button, Textarea } from "@/kit/controls";
import { AppLink, OutLink } from "@/kit/link";
import { NameFirst } from "@/kit/name-first";
import { Dialog, toasts } from "@/kit/overlays";
import { Banner, Diff, Hint, Label, Posted, Row, Said, Status, type Rule } from "@/kit/parts";
import { FilePr, type Entry, type Opened } from "@/kit/pull-request";
import { Setting, SettingOpened, type Op, type SettingProps, type Where } from "@/kit/setting";
import type { Kept } from "@/kit/page";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { isObj } from "@/lib/obj";
import { pathOf } from "@/lib/paths";
import { useRights } from "@/lib/rights";
import { andList, clockOf } from "@/lib/words";
import { PATHS } from "@/shell/screens";

// --- the read ------------------------------------------------------------------------------------------------------
export type Runtime = { id?: string; name: string; status: string; provider?: string; version?: string };
export type Days = { runs: number; finished: number; failed: number; running: number; stopped: number; woken: number;
  issues: string[]; minutes: number; tokens: number | null; cost: number | null; unpriced: number; last?: string | null };
export type RoleOf = { name: string; does: string; may: string[]; file: string; model?: string | null; zone?: string | null;
  capacity?: number | null };
export type Agent = {
  name: string; file: string | null; path: string;
  definition: { role?: string | null; model?: string | null; zone?: string | null; skills: string[] | null; instructions: string;
    version: string } | null;
  draft: { text: string } | null;
  roles: RoleOf[];
  board: { id: string; actor: string; name: string; model: string; description: string; skills: string[]; runtime: Runtime | null;
    differs: string[]; tools: boolean | null } | null;
  pushed: { version: string; at: string; commit?: string | null } | null;
  signin: { state: string; detail?: string; at: string; where: string } | null;
  days: Days | null;
};
export type AtOnce = { n: number; file: number; from: Rule; set: boolean;
  word: { n: number; by: string; at: string; issue: string } | null };
export type RoleRow = { name: string; does: string; may: string[]; agent: string | null; model?: string | null; zone?: string | null;
  file: string; path: string; layer: string; at_once: AtOnce | null; rule: Rule; in_pack?: boolean };
export type Skill = { name: string; description: string; version: string; path: string; files: string[]; holders: string[];
  pushed: string | null; on_board: boolean;
  /** the version the board holds and the board's agents that hold it, from the person's read of the board; null unread */
  board?: string | null; board_holders?: string[] | null };
export type Routing = {
  lane: { metadata: string; titles: { starts: string; lane: string }[]; rule: Rule };
  routes: { row: number; when: string[]; agent: string; rule: Rule }[];
  seats: { name: string; agents: string[]; other: boolean; limited_until: string | null; lent_from: string | null;
    lent_to: string | null; rule: Rule }[];
  no_seat: string[];
  lend: { from: string; to: string; max_hours: number; rule: Rule }[];
  limit_rule: Rule;
};
export type AgentsRead = Kept & {
  agents: Agent[]; days: number; problems: string[]; currency: string; board: { read: boolean; error: string; failed: string | null; board: boolean };
  may: Record<string, string>; person_words: string[]; skills: Skill[]; board_skills: string[];
  runtimes: (Runtime & { agents: string[] })[];
  isolation: { at: string; findings: number; zones?: unknown } | null;
  roles: RoleRow[];
  retired: { name: string; path: string; file: string; layer: string; rule: Rule }[];
  routing: Routing | null;
  choices: { models: string[]; zones: string[] };
  pack_skills: { skills: { name: string; roles: string[]; team: boolean }[]; rule: Rule } | null;
  starters: { agent: string; roles: Record<string, string>; skill: string };
  accounts: { n: number; rule: Rule; place: string } | null;
  rules: Record<"file" | "differs" | "days" | "signin" | "pushed" | "holders" | "skills" | "routing" | "skill_push", Rule>;
  settings?: Record<string, Where | { error: string }>;
  texts: Record<string, { body: string; hash: string | null }>;
};

export const ROUTING = "routing.yml";
/** A setting's place in the read's `settings` (cli/agents.py `key_of`). */
export const agKey = (file: string, key: readonly string[]) => JSON.stringify([file, ...key]);
/** A new file's name as its front matter writes it: a text YAML reads as itself. */
export const quoted = (v: string) => JSON.stringify(v);
export const named = (text: string, name: string) => text.replace(/^name: .*$/m, `name: ${quoted(name)}`);
export const money = (d: AgentsRead, n: number) => `${d.currency ? `${d.currency} ` : ""}${n.toFixed(2)}`;
export const online = (a: Agent) => !!(a.board && a.board.runtime && a.board.runtime.status === "online");

/** What the screen holds while it is open (today's AGF): the keys whose settings are open, the new files and rows
 *  being named or added, and the pull request each change opened, by its file, until the page reads the files again. */
type Ui = { open: Record<string, boolean>; adding: Record<string, boolean>; opened: Record<string, Opened> };
export function useUi() {
  const [ui, setUi] = React.useState<Ui>({ open: {}, adding: {}, opened: {} });
  return {
    ui,
    flip: (k: string) => setUi((u) => ({ ...u, open: { ...u.open, [k]: !u.open[k] } })),
    add: (k: string, on: boolean) => setUi((u) => ({ ...u, adding: { ...u.adding, [k]: on } })),
    opened: (path: string, pr: Opened) => setUi((u) => ({ ...u, opened: { ...u.opened, [path]: pr } })),
  };
}
export type UiOf = ReturnType<typeof useUi>;

// --- small parts ---------------------------------------------------------------------------------------------------
type Hooks = { [k: `data-${string}`]: string | undefined };

/** A part of the screen with its heading and what it is beside it (today's `.s-sec`). */
export function Sec({ label, title, lead, children }: { label: string; title: string; lead: string; children: React.ReactNode }) {
  return (
    <section className="s-sec ag-sec grid min-w-0 gap-stack roomy:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]" aria-label={label}>
      <div className="s-sec-l grid content-start gap-inline">
        <h2 className="m-0 text-subheading">{title}</h2>
        <p className="m-0 text-small text-muted">{lead}</p>
      </div>
      <div className="s-sec-c grid min-w-0 gap-stack">{children}</div>
    </section>
  );
}

/** What every tab shows before its own part: a mistake in the files, and the board's agents as the watch keeps them
 *  after a pass (cli/agents.py `keep_board`) when it has no read of them: a read that failed, with its error and since
 *  when; no board in connections.yml; or not read yet. */
export function Top({ d }: { d: AgentsRead }) {
  const b = d.board, then = "The files and the ledger show below until then.";
  const [title, hint, hook] = b.error ? [`${b.error}.`, `Since ${clockOf(b.failed)}. It tries again every 5 minutes. ${b.read ? "The board's part below is from its last read." : then}`, "failed"]
    : !b.board ? ["Your stack has no board connection.", "Name your board in .mandately/connections.yml to see where each agent runs. The files and the ledger show below.", "none"]
    : b.read ? [] : ["Mandately has not read your board's agents yet.", `It reads them on its next pass. ${then}`, ""];
  return (
    <>
      {d.problems.map((p, i) => <Status key={i} tone="bad" data-problem=""><Said text={p} /></Status>)}
      {title ? <Banner tone="warn" quiet title={title} data-board-unread={hook}><Hint small={false}>{hint}</Hint></Banner> : null}
    </>
  );
}

/** Where a model and a zone are added (today's Files' New model and New zone): prices.yml's and zones.yml's sections. */
export function WhereFrom() {
  return (
    <Hint data-ag-where-from="">
      A model is one of prices.yml's and a zone one of zones.yml's: add one on{" "}
      <AppLink to={pathOf("area:company:prices", PATHS) || ""} data-ag-new-model="">Prices</AppLink>{" or "}
      <AppLink to={pathOf("area:company:zones", PATHS) || ""} data-ag-new-zone="">Zones</AppLink>, under Settings, Company.
    </Hint>
  );
}

/** The pull request a change opened, where the change was asked, until the page reads the files again. */
export function OpenedLine({ pr, hooks }: { pr: Opened | undefined; hooks: Hooks }) {
  if (!pr) return null;
  return (
    <Posted {...hooks}>
      {`Opened ${pr.pull_request || "a pull request"}. The owner's go merges it. `}
      {pr.url ? <OutLink href={pr.url}>Open the pull request</OutLink> : null}
    </Posted>
  );
}

const opening = (pr: Opened) => toasts.add({ title: `Opened ${pr.pull_request || "a pull request"}`, description: "The owner's go merges it." });

// --- a setting ------------------------------------------------------------------------------------------------------
/** The names an agent is known by on this screen: its file's, a role's or the board's. */
const agentNames = (d: AgentsRead) => [...new Set(d.agents.map((a) => a.name))];
const seatNames = (d: AgentsRead) => (d.routing ? d.routing.seats.map((x) => x.name) : []);
const skillNames = (d: AgentsRead) => [...new Set([...d.skills.map((x) => x.name), ...d.board_skills])];

/** One key of an agent's, a role's, a skill's file or of routing.yml as the kit's setting, drawn from the read's answer
 *  (`settings`); a key the read lacks (a new seat, a title, routing.yml before the team has one, any key on mand admin
 *  with no stack) asks /api/where for its own. Each field picks from what is kept beside its file (UI30): a model from
 *  prices.yml's, a zone from zones.yml's, a skill from the team's and the board's, who acts as a role from the agents
 *  or Mandately itself, a route's agent from the agents or none, a lend's seats and a seat's agents from routing.yml's. */
export function AgSetting({ d, file, at, ...opts }: { d: AgentsRead | null; file: string; at: string[] }
  & Omit<SettingProps, "file" | "at" | "where" | "error">) {
  const k = agKey(file, at);
  const given = d?.settings?.[k];
  const failed = given && "error" in given ? given.error : null;
  let where: Where | null | undefined = given && !("error" in given) ? given : given ? null : undefined;
  const last = at[at.length - 1];
  let pick: string[] | null = null, choices: SettingProps["choices"] = null;
  if (d && /^(agents|roles)\//.test(file)) {
    if (at[0] === "model" && (at.length === 2 || !(where && isObj(where.value)))) pick = d.choices.models;
    else if (last === "zone") pick = d.choices.zones;
    else if (last === "skills") choices = skillNames(d);
    else if (last === "identity") {
      pick = [...agentNames(d), "mandately"];
      if (where && isObj(where.value)) where = { ...where, value: where.value.agent };
    }
  }
  if (d && file === ROUTING) {
    const seats = seatNames(d);
    if (at[0] === "routes" || at[0] === "lend") choices = { then: [...agentNames(d), "none"], ...(seats.length ? { from: seats, to: seats } : {}) };
    else if (at[0] === "seats" || at[0] === "no_seat") choices = agentNames(d);
  }
  return <Setting file={file} at={at} where={where} error={failed} keep={`agents ${k}`} whySaid pick={pick} choices={choices} {...opts} />;
}

/** Who acts as a role: an agent, or Mandately itself, written as the file says it ({agent: Builder} or mandately). */
export const identityOps = (v: unknown): Op[] => [v === null ? { op: "remove", key: ["identity"] }
  : { op: "set", key: ["identity"], value: v === "mandately" ? "mandately" : { agent: v } }];

// --- a new file, a change of several lines --------------------------------------------------------------------------
type Line = { lines: string[]; ok: boolean; problem: string | null; missing?: string | null; entry: Entry };

/** A change the check reads first (/api/setting with `body`): the lines it makes and what the check says, then Open as a
 *  pull request as any setting does (`title` its title, `empty` while the check refuses it), and after it what opened. */
function Checked({ body, file, at, what, title, reading, empty, missing, hooks, onOpened, children }: {
  body: object; file: string; at: string; what: string; title: string; reading: string; empty: string; missing?: boolean;
  hooks: Record<`data-${string}`, string>; onOpened?: (pr: Opened) => void; children?: React.ReactNode;
}) {
  const check = useQuery<Line, Error>({ queryKey: ["/api/setting", body], gcTime: 0, queryFn: () => api<Line>("/api/setting", body) });
  const [opened, setOpened] = React.useState<Opened | null>(null);
  const r = check.data;
  return (
    <div className="setting ag-new grid min-w-0 gap-gap" {...hooks}>
      {opened ? <SettingOpened file={file} at={at} pr={opened} said={null} change={`${what}.`} />
        : check.isError ? <Status tone="bad" data-setting-refused=""><Said text={check.error.message} /></Status>
        : !r ? <Hint data-setting-reading="">{reading}</Hint> : (
          <>
            {missing && r.missing ? <p className="note m-0 text-muted" data-setting-missing=""><Said text={r.missing} /></p> : null}
            <Diff lines={r.lines} wrap />
            {r.ok ? null : <Status tone="bad" data-setting-problem=""><Said text={`The check refuses it: ${r.problem}`} /></Status>}
            <Row>
              <FilePr entry={() => r.entry} what={title} from="setting" notes={[what]} ready={r.ok} empty={empty}
                hooks={{ "data-setting-open": "" }} done={(pr) => { setOpened(pr); opening(pr); onOpened?.(pr); }} />
              {children}
            </Row>
          </>
        )}
    </div>
  );
}

/** A new file (Write its file, New agent, New role, New skill): the lines it adds and what the check says (`create`). */
export const NewFile = ({ file, text, what, onOpened }: { file: string; text: string; what: string; onOpened?: (pr: Opened) => void }) => (
  <Checked body={{ file, create: text }} file={file} at="a new file" what={what} title={what} reading="Checking the new file…"
    empty="Change the name until the check passes." missing hooks={{ "data-new-file": file }} onOpened={onOpened} />
);

/** A change of several lines (a row taken out): its lines and what the check says, or Cancel. */
export const ChangeOf = ({ k, body, what, onCancel }: { k: string; body: { file: string; hash: string; ops: Op[] }; what: string; onCancel: () => void }) => (
  <Checked body={body} file={body.file} at={what} what={what} title={`${body.file} ${what}`} reading="Checking the change…"
    empty="The check refuses it." hooks={{ "data-ag-change-of": k }}><Button tone="ghost" onClick={onCancel}>Cancel</Button></Checked>
);

/** Name a new file: the name typed, then Use this name shows the file it adds (`then(name)`), or why the name is taken. */
export function Naming({ kind, then, ...rest }: {
  kind: string; label: string; placeholder: string; then: (name: string) => React.ReactNode; taken: (name: string) => string | null;
  extra?: React.ReactNode; onCancel: () => void;
}) {
  const [name, setName] = React.useState("");
  return (
    <NameFirst id={`ag-new-${kind}`} name={name} onName={setName} className="pad ag-naming gap-gap wide:p-card" {...rest}
      hooks={{ card: { "data-ag-new": kind }, name: { "data-ag-name": kind }, cancel: { "data-ag-cancel": kind }, taken: { "data-ag-taken": kind } }}>
      {then}
    </NameFirst>
  );
}

/** Delete a file, as a pull request (today's Files' Delete): the agent's or role's file goes; a role the default pack
 *  has applies again. It destroys, so it asks in a dialog (the click rule). */
export function DeleteFile({ d, path, what, label = "Delete its file", onOpened }: {
  d: AgentsRead; path: string; what: string; label?: string; onOpened: (pr: Opened) => void;
}) {
  const t = d.texts[path];
  const [open, setOpen] = React.useState(false);
  const del = useMutation({
    mutationFn: () => api<Opened>("/api/pull-request", { files: [{ path, hash: t?.hash, delete: true }], title: `${path} deleted`,
      from: "setting", notes: [`${what} is deleted`] }),
    meta: { inPlace: true },
    onSuccess: (pr) => { setOpen(false); opening(pr); onOpened(pr); },
  });
  if (!t || t.hash === null) return null;                 // the default pack's: nothing of the team's to delete
  return (
    <>
      <Button tone="danger" startsChange data-ag-delete={path} onClick={() => { del.reset(); setOpen(true); }}>{label}</Button>
      <Dialog open={open} onOpenChange={setOpen} title={label} ok="Open the pull request" tone="danger" busy={del.isPending}
        refused={del.isError ? del.error.message : undefined} onOk={() => del.mutate()}>
        <p className="m-0">{`Open this as a pull request? It deletes .mandately/${path}. Nothing is saved here; the owner's go merges it.`}</p>
      </Dialog>
    </>
  );
}

// --- a role's, an agent's or a skill's text (STK-3122, STK-4071) ----------------------------------------------------
// The one text pattern: its files, each changed in place (a skill's files as merged on main, SKILL.md first; a role's or
// an agent's text below its front matter, whose keys are settings), then Open as a pull request, which asks first and
// names who reads it. A skill opens a pull request of the files it changed (POST /api/pull-request with `skill`); a
// role's or an agent's file opens with its new text (`body`).
type TextKind = "skill" | "agent" | "role";
type TextFile = { path: string; text: string; hash: string | null; label?: string };

/** What the text is to its readers: a skill an instruction to each agent that holds it, an agent's what it reads first,
 *  a role's what each agent acting as it reads. */
function readers(kind: TextKind, name: string, holders: string[]): string {
  if (kind === "agent") return `It is what ${name} reads before it starts.`;
  if (kind === "role") return `Every agent that acts as ${name} reads it.`;
  return holders.length ? `It is an instruction to every agent that holds it: ${andList(holders)}.` : "No agent's file names it yet, so no agent holds it.";
}

/** A role's or an agent's text below its front matter. */
export function BodyText({ d, kind, name, path, onOpened }: { d: AgentsRead; kind: "agent" | "role"; name: string; path: string;
  onOpened: (pr: Opened) => void }) {
  const t = d.texts[path] || { body: "", hash: null };
  const [gen, setGen] = React.useState(0);              // once opened, the text starts afresh from main's
  return <TextBox key={gen} kind={kind} name={name} path={path} holders={[]}
    files={[{ path: "text", label: kind === "role" ? `The text of ${name}` : `The instructions of ${name}`, text: t.body, hash: t.hash }]}
    onOpened={(pr) => { setGen((g) => g + 1); onOpened(pr); }} />;
}

/** A skill's files as merged on main (GET /api/skill), read each time it opens. */
export function SkillText({ name, onClose, onOpened }: { name: string; onClose: () => void; onOpened: (pr: Opened) => void }) {
  const read = useQuery<{ path: string; holders: string[]; files: TextFile[] }, Error>({ queryKey: ["/api/skill", { name }], gcTime: 0,
    queryFn: () => api(`/api/skill?name=${encodeURIComponent(name)}`) });
  if (!read.data) {
    return (
      <section className="pad ag-edit ag-skill-edit grid min-w-0 gap-stack border-0 border-t border-solid border-border p-card"
        data-text-editor={name} data-skill-editor={name} aria-label={`Change the text of ${name}`}>
        {read.isError ? <Status tone="bad">{read.error.message}</Status> : <Hint>Reading its files…</Hint>}
        <Row><Button tone="ghost" onClick={onClose}>Close</Button></Row>
      </section>
    );
  }
  return <TextBox kind="skill" name={name} path={read.data.path} holders={read.data.holders} files={read.data.files} onClose={onClose} onOpened={onOpened} />;
}

function TextBox({ kind, name, path, holders, files, onClose, onOpened }: {
  kind: TextKind; name: string; path: string; holders: string[]; files: TextFile[]; onClose?: () => void; onOpened: (pr: Opened) => void;
}) {
  const rights = useRights();
  const skill = kind === "skill";
  const folder = skill ? path || `skills/${name}` : path;
  const key = skill ? name : path;
  const [now, setNow] = React.useState<Record<string, string>>(() => Object.fromEntries(files.map((f) => [f.path, f.text])));
  const [cur, setCur] = React.useState(files[0]?.path ?? "");
  const area = React.useRef<HTMLTextAreaElement>(null);
  React.useEffect(() => {                               // the caret at the text's end, as today's page set its value
    const el = area.current;
    if (el) el.setSelectionRange(el.value.length, el.value.length);
  }, [cur]);
  const changed = files.filter((f) => now[f.path] !== f.text);
  const f = files.find((x) => x.path === cur) || files[0];
  const holds = readers(kind, name, holders);
  const paths = skill ? changed.map((x) => `${folder}/${x.path}`) : changed.length ? [`.mandately/${path}`] : [];
  const { m: open, ask } = useAsk(() => (skill
    ? api<Opened>("/api/pull-request", { skill: name, title: `the ${name} skill's text changes`,
      files: changed.map((x) => ({ path: x.path, hash: x.hash, text: now[x.path] })) })
    : api<Opened>("/api/pull-request", { files: [{ path, hash: changed[0].hash, body: now[changed[0].path] }],
      title: `${path} text`, from: "setting", notes: [`The text of ${name} changes.`] })), (pr) => { opening(pr); onOpened(pr); });
  const label = skill ? `The text of ${folder}/${f.path}` : f.label || "";
  const off = rights.starts(!changed.length);
  return (
    <section className="pad ag-edit ag-skill-edit grid min-w-0 gap-stack border-0 border-t border-solid border-border pt-card"
      data-text-editor={key} {...(skill ? { "data-skill-editor": name } : {})}
      aria-label={skill ? `Change the text of ${name}` : `Change the text of ${path}`}>
      <Label>{skill ? `Changing ${folder}` : `Changing the text of ${folder}`}</Label>
      <Hint>{holds}</Hint>
      {files.length > 1 ? (                                // a single file draws no switch
        <div className="chips flex flex-wrap gap-inline" role="group" aria-label={`The files of ${name}`}>
          {files.map((x) => (
            <button key={x.path} type="button" aria-pressed={x === f} data-skill-file={x.path} onClick={() => setCur(x.path)}
              className={cn("tog cursor-pointer rounded-button border border-solid px-control-x py-inline font-text text-small font-medium",
                x === f ? "on border-accent bg-accent text-on-accent" : "border-input-border bg-input text-muted hovered:text-text")}>
              {now[x.path] !== x.text ? `${x.path}, changed` : x.path}
            </button>
          ))}
        </div>
      ) : null}
      <label className="d-field grid min-w-0 gap-inline">
        <span className="d-label text-small font-medium">{skill ? f.path : "Its text"}</span>
        <Textarea ref={area} className="md resize-y" rows={12} spellCheck aria-label={label} data-skill-text={f.path} value={now[f.path] ?? ""}
          {...rights.starts()} onChange={(e) => { const v = e.target.value; setNow((n) => ({ ...n, [f.path]: v })); open.reset(); }} />
        <Hint as="span">{!skill ? "Below its front matter, in Markdown. Each key above it is a setting of its own."
          : f.path === "SKILL.md" ? "It starts with its name and description between two --- lines, then the skill in Markdown."
          : "A supporting file: it goes with the skill to every agent that holds it."}</Hint>
      </label>
      <div className="word pr grid min-w-0 justify-items-start gap-inline" data-skill-pr={key}>
        <Row>
          <Confirm label="Open as a pull request" tone="primary" title="Open the change as a pull request"
            question={`Open this as a pull request? It changes ${andList(paths)}. ${holds} Nothing is saved here; the owner's go merges it.`}
            yes="Open the pull request" disabled={off.disabled} buttonHooks={{ "data-starts-change": "" }} {...ask}
            open={ask.open && !!changed.length} />
          {rights.may(null) && !changed.length ? <Hint as="span">Change its text first: nothing differs from main yet.</Hint> : null}
        </Row>
        {open.isError ? <Status tone="bad" data-pr-refused="">{open.error.message}</Status> : null}
      </div>
      {skill || changed.length ? (
        <Row>
          <Button tone="ghost" data-stop-skill="" onClick={skill ? onClose
            : () => { setNow(Object.fromEntries(files.map((x) => [x.path, x.text]))); ask.onOpenChange(false); open.reset(); }}>
            {changed.length ? "Discard the change" : "Close"}</Button>
        </Row>
      ) : null}
    </section>
  );
}

/** Push to the board, behind the kit's confirm: what mand agents push does for one agent (STK-3122) and mand skills
 *  push for one skill (STK-4501). POST /api/<kind>s/push sends it through the watch's board connection, and the ledger
 *  keeps the push as yours; then what it did, or the stack's refusal. `sends` says what it sends. */
export function BoardPush({ kind, name, sends, waits, className }: { kind: "agent" | "skill"; name: string; sends: string; waits: boolean; className?: string }) {
  const rights = useRights();
  const [done, setDone] = React.useState<{ at: string; said: string[] } | null>(null);
  const { m, ask } = useAsk(() => api<{ said?: string[]; at?: string }>("/api/" + kind + "s/push", { [kind]: name }), (r) => {
    const at = clockOf(r.at || new Date().toISOString());
    setDone({ at, said: r.said || [] });
    toasts.add({ title: `You pushed ${name} to the board at ${at}.` });
  }, ["/api/agents"]);                                               // the board as the push left it
  const h = kind === "skill" ? "data-skill-" : "data-";
  return (
    <div className={cn("word ag-push grid min-w-0 justify-items-start gap-inline", className)} {...{ [`${h}push`]: name }}>
      <Confirm label="Push to the board" tone={waits ? "primary" : "quiet"} title={`Push ${name} to the board`}
        question={`Push ${name} to the board? ${sends}. Mandately records the push as yours.`} yes="Push to the board"
        disabled={rights.starts().disabled} buttonHooks={{ "data-starts-change": "" }} {...ask} />
      {done ? (
        <div className="ag-pushed-now grid gap-inline" role="status" {...{ [`${h}pushed-now`]: name }}>
          <p className="posted m-0 text-small text-accent">{`You pushed ${name} to the board at ${done.at}.`}</p>
          {done.said.map((line, i) => <Hint key={i}>{line}</Hint>)}
        </div>
      ) : null}
      {m.isError ? <Status tone="bad" {...{ [`${h}push-refused`]: "" }}>{m.error.message}</Status> : null}
    </div>
  );
}
