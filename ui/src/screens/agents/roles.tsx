// Agents > Roles (today's agents.js `agRolesPage`, `agRegister`, `agRoleEditor`, `agRetired`, `agRouting`, `agCore`,
// `agRolesLocal`): the register as a table (role, does, may, acts as, at once, each with where it comes from and the
// rule that decides it), the default pack's roles your rules retire, routing.yml's lanes, routes, seats and lends, each
// value a setting in place under its row, and Advanced: what each word a role may hold lets its agent do. A role's name
// links to its own page (/agents/roles/<file>), whose Overview says what it does, what each word it may hold lets its
// agent do, how many items it takes at once and its rule, and whose Settings hold each key of its front matter as a
// setting in place (what it may do among them: a verb given or taken away, as a pull request), its text and Delete its
// file; Change on a row opens those Settings. On mand admin with no stack the register comes from the rules files.
import * as React from "react";
import { Advanced } from "@/kit/advanced";
import { Button, NativeSelect } from "@/kit/controls";
import { AppLink, LinkButton, fileAddress, useGo } from "@/kit/link";
import { Who } from "@/kit/people";
import { RowsSkeleton } from "@/kit/shapes";
import { Badge, Breaks, Card, Chip, Hint, Label, NotRead, Row, RuleRef, Table, TitledCard, type Tone } from "@/kit/parts";
import type { Opened } from "@/kit/pull-request";
import type { Op } from "@/kit/setting";
import { cn } from "@/lib/cn";
import { isObj } from "@/lib/obj";
import { pathOf } from "@/lib/paths";
import { useStateFiles, rolesIn } from "@/lib/rules";
import { useSearchParam } from "@/lib/search";
import { andList, clockOf, slug } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import {
  AgSetting, BodyText, ChangeOf, DeleteFile, Naming, NewFile, OpenedLine, ROUTING, Top, WhereFrom, agKey,
  identityOps, named, quoted, type AgentsRead, type RoleRow, type Routing, type UiOf,
} from "./parts";

/** A role's page (`lib:roles:roles/<file>`), with a tab of it (`?tab=settings`). */
const rolePage = (path: string, tab?: string) => `${pathOf(`lib:roles:${path}`, PATHS) || ""}${tab ? `?tab=${tab}` : ""}`;
// a file or a rule in a cell keeps its words whole on a phone, and wraps after each "/" on a wide screen (STK-3977,
// STK-3997): Chromium breaks at a <wbr> even in nowrap, so the phone hides them
const WHOLE = "[overflow-wrap:normal] max-wide:whitespace-nowrap max-wide:[&_wbr]:hidden";
// an agent's name in a cell is never cut: a table column squeezes the kit's person or agent to its mark otherwise
const NAMED = "[&_.who-t]:min-w-max";

// --- the register ---------------------------------------------------------------------------------------------------
/** How many items a role takes at once, and where the number comes from: the capacity word on the control issue, its
 *  file's `capacity`, or 1 where neither says. A role that takes no items has none. */
function AtOnce({ r }: { r: RoleRow }) {
  const a = r.at_once;
  if (!a) return <Hint as="span" className="block">Takes no items</Hint>;
  const w = a.word;
  return (
    <>
      <span className="strong block font-semibold">{String(a.n)}</span>
      <Hint as="span" className="block" data-at-once-from={w ? "word" : a.set ? "file" : "none"}>
        {w ? `capacity ${a.n}, said by ${w.by} on ${w.issue} at ${clockOf(w.at)}; its file says ${a.file}` : a.set ? "its file's capacity" : "1: its file sets none"}
      </Hint>
      <RuleRef rule={a.from} className={cn("block", WHOLE)} />
    </>
  );
}

/** A role as its file says it (today's Files' rows, studio.js `roleRows`), in the register's shape: on a laptop, whose
 *  register is the rules files'. */
function fileRole(r: { path: string; title: string; front: Record<string, unknown> }, inFolder: boolean): RoleRow {
  const f = r.front, may = Array.isArray(f.may) ? f.may.map(String) : [], takes = may.some((w) => w === "build" || w === "plan");
  const file = inFolder ? r.path : `packs/default/${r.path}`;
  const capacity = typeof f.capacity === "number" ? f.capacity : 0;
  return { name: r.title, does: typeof f.does === "string" ? f.does : "", may, agent: isObj(f.identity) ? String(f.identity.agent) : null,
    model: typeof f.model === "string" ? f.model : "", zone: typeof f.zone === "string" ? f.zone : "", file, path: r.path,
    layer: inFolder ? "team" : "default pack",
    at_once: takes ? { n: capacity || 1, file: capacity || 1, set: !!capacity, word: null, from: { file, key: "capacity" } } : null,
    rule: { file, key: "identity" } };
}

function Register({ roles, d, ui, marked }: { roles: RoleRow[]; d: AgentsRead | null; ui: UiOf; marked: string | null }) {
  const go = useGo();
  return (
    <section className="ag-reg grid min-w-0 gap-gap" aria-label="The role register">
      <Row className="justify-between">
        <h2 className="h3 m-0 text-subheading">The register</h2>
        {d ? <Button startsChange data-new-role="" onClick={() => ui.add("role", true)}>New role</Button> : null}
      </Row>
      {d && ui.ui.adding.role ? <NewRole d={d} ui={ui} onCancel={() => ui.add("role", false)} /> : null}
      <Table head={["Role", "Does", "May", "Acts as", "At once", "Rule", ...(d ? [""] : [])]} caption="Each role, what it may do and who acts as it">
        {roles.map((r) => (
          <tr key={r.path} data-role-row={r.name} aria-current={r.name === marked ? "true" : undefined} className="aria-[current=true]:bg-page">
            <td>
              <AppLink to={rolePage(r.path)} data-open-role-file={r.path} data-opens={r.path} className="linklike strong block font-semibold">{r.name}</AppLink>
              <span className={cn("from block font-code text-label text-muted", WHOLE)} data-from={r.file}><Breaks text={`${r.layer} · ${r.file}`} /></span>
            </td>
            <td className="min-w-[calc(var(--container-tile)*0.9)]">
              <span className="block">{r.does}</span>
              {r.model || r.zone ? <Hint as="span" className="block">{[r.model ? `Model ${r.model}` : "", r.zone ? `zone ${r.zone}` : ""].filter(Boolean).join(", ")}</Hint> : null}
            </td>
            <td><span className="chips flex flex-wrap gap-inline">{r.may.map((w) => <Chip key={w} title={(d?.may || {})[w] || undefined}>{w}</Chip>)}</span></td>
            <td className={NAMED}>{r.agent ? <Who name={r.agent} kind="agent" /> : <Hint as="span" data-mandately-role={r.name}>Mandately itself</Hint>}</td>
            <td data-at-once={r.at_once ? String(r.at_once.n) : ""}><AtOnce r={r} /></td>
            <td><RuleRef rule={r.rule} className={WHOLE} /></td>
            {d ? <td><Button tone="ghost" startsChange data-ag-change={r.path} aria-label={`Change ${r.name}`} onClick={() => go(rolePage(r.path, "settings"))}>Change</Button></td> : null}
          </tr>
        ))}
      </Table>
    </section>
  );
}

/** New role: its name, the default pack's role it starts from and who acts as it (an agent a file names, else one of its
 *  own, or Mandately itself), then the file it adds, opened as a pull request. */
function NewRole({ d, ui, onCancel }: { d: AgentsRead; ui: UiOf; onCancel: () => void }) {
  const files = Object.keys(d.starters.roles), filed = d.agents.filter((x) => x.file).map((x) => x.name);
  const [like, setLike] = React.useState(files.includes("builder.md") ? "builder.md" : files[0]);
  const acts = [...filed, "mandately"];
  const [as, setAs] = React.useState(acts[0]);
  const extra = (
    <Row className="ag-new-role">
      <label className="row flex items-center gap-gap"><Hint as="span">It starts from the default pack's</Hint>
        <NativeSelect className="w-auto" aria-label="The role it starts from" options={files.map((f) => [f, f] as const)} value={like}
          onChange={(e) => setLike(e.target.value)} /></label>
      {filed.length ? (
        <label className="row flex items-center gap-gap"><Hint as="span">Who acts as it</Hint>
          <NativeSelect className="w-auto" aria-label="Who acts as it" options={acts.map((x) => [x, x === "mandately" ? "Mandately itself" : x] as const)}
            value={as} onChange={(e) => setAs(e.target.value)} /></label>
      ) : null}
    </Row>
  );
  return (
    <Naming kind="role" label="The new role's name" placeholder="such as Front-end builder" extra={extra} onCancel={onCancel}
      then={(name) => {
        const who = !filed.length ? `{agent: ${quoted(name)}}` : as === "mandately" ? "mandately" : `{agent: ${quoted(as)}}`;
        const text = named(d.starters.roles[like] || "", name).replace(/^identity: .*$/m, `identity: ${who}`);
        return <NewFile key={`${name} ${like} ${as}`} file={`roles/${slug(name)}.md`} text={text} what={`A new role, ${name}, from the default pack's ${like}`}
          onOpened={(pr) => ui.opened(`roles/${slug(name)}.md`, pr)} />;
      }}
      taken={(name) => (d.roles.some((r) => r.path === `roles/${slug(name)}.md` && r.layer === "team")
        ? `roles/${slug(name)}.md is a file already: Change on ${name} changes it.` : null)} />
  );
}

/** The default pack's roles the team's files retire, each with Put it back: its file deleted, as a pull request. */
function Retired({ d, ui }: { d: AgentsRead; ui: UiOf }) {
  if (!d.retired.length) return null;
  return (
    <TitledCard title="Retired" className="ag-retired" data-retired="">
      <Hint>The default pack's roles your rules turn off. Deleting the file puts the pack's role back.</Hint>
      {d.retired.map((r) => (
        <Row key={r.path} className="justify-between" data-retired-role={r.name}>
          <span className="strong font-semibold">{r.name}</span>
          <span className="from font-code text-label text-muted">{`${r.layer} · ${r.file}`}</span>
          <RuleRef rule={r.rule} />
          <DeleteFile d={d} path={r.path} what={`${r.name} comes back`} onOpened={(pr) => ui.opened(r.path, pr)} />
          <OpenedLine pr={ui.ui.opened[r.path]} hooks={{ "data-text-opened": r.path }} />
        </Row>
      ))}
    </TitledCard>
  );
}

// --- a role's Settings, on its page ------------------------------------------------------------------------------------
const ROLE_SAYS: Record<string, ((v: unknown) => string | null) | null> = {
  model: (v) => (v === null ? "Its agent's own model, else the board's default." : null),
  zone: (v) => (v === null ? "Wherever its runtime starts it." : null), identity: () => null,
  does: (v) => (v === null ? null : `What it does reads: ${v}`),
};
const ROLE_TITLES: Record<string, string> = { does: "What it does", may: "What it may do", identity: "Who acts as it", model: "Model", zone: "Zone",
  capacity: "Items at once", retired: "Retired" };

/** Retired turns the default pack's role off: the file keeps its name and `retired: true`, every other key goes. */
const retireOps = (d: AgentsRead, path: string) => (v: unknown): Op[] => (v ? [...["does", "may", "identity", "model", "zone", "capacity"].filter((k) => {
  const w = d.settings?.[agKey(path, [k])];
  return w && !("error" in w) && w.counts;
}).map((k) => ({ op: "remove", key: [k] })), { op: "set", key: ["retired"], value: true }] : [{ op: "remove", key: ["retired"] }]);

/** A role's Settings (STK-4071): each key of its file, what it may do among them, a per-lane model a lane at a time, its
 *  text as the text pattern, and Delete its file. A role whose file is the default pack's says that a change makes the
 *  team's own. */
export function RoleSettings({ r, d, ui }: { r: RoleRow; d: AgentsRead; ui: UiOf }) {
  const [texting, setTexting] = React.useState(false);
  const path = r.path;
  const model = d?.settings?.[agKey(path, ["model"])];
  const lanes = model && !("error" in model) && isObj(model.value) ? Object.keys(model.value) : null;
  const set = (k: string, opts: { ops?: (v: unknown) => Op[] } = {}) => (
    <div className="ag-set grid min-w-0" data-ag-key={k}>
      <AgSetting d={d} file={path} at={[k]} title={ROLE_TITLES[k]} says={ROLE_SAYS[k] || null} {...opts} />
    </div>
  );
  const opened = (pr: Opened) => ui.opened(path, pr);
  return (
    <div className="ag-role-edit grid min-w-0 gap-stack" data-role-editor={path}>
      {r.layer === "default pack" ? <p className="note m-0 text-muted" data-pack-role="">{`The default pack's: a change writes your own ${path}, with the change, in place of the pack's.`}</p> : null}
      <div className="ag-fields grid min-w-0 gap-stack">
        {set("does")}{set("may")}{set("identity", { ops: identityOps })}
        {lanes ? lanes.map((l) => (
          <div key={l} className="ag-set grid min-w-0" data-ag-key={`model.${l}`}><AgSetting d={d} file={path} at={["model", l]} title={`Model on ${l}`} /></div>
        )) : set("model")}
        {set("zone")}
        {r.at_once ? set("capacity") : null}
        {r.in_pack ? set("retired", { ops: retireOps(d, path) }) : null}
      </div>
      {lanes ? <Hint>A model per lane: a new lane is added in its file.</Hint> : null}
      <WhereFrom />
      {texting ? <BodyText d={d} kind="role" name={r.name} path={path} onOpened={(pr) => { setTexting(false); opened(pr); }} />
        : <Row><Button startsChange data-role-text={path} onClick={() => setTexting(true)}>Change its text</Button></Row>}
      <OpenedLine pr={ui.ui.opened[path]} hooks={{ "data-text-opened": path }} />
      <Row><DeleteFile d={d} path={path} what={`${r.name}'s file`} onOpened={opened} /></Row>
    </div>
  );
}

// --- routing.yml ----------------------------------------------------------------------------------------------------
// Where a lane is read, which agent takes an item by its facts, the seat each agent's runs use and its state now, and
// the lends. Without the file, each item goes to the agent of the role its plan names. Each value is a setting
// (STK-4071): a row's Change opens it under its table, Add a route, a seat, a title or a lend sets a new one (a new row
// sets the whole list), and Remove takes a row out. A team without the file adds it with its first change.
type R = { d: AgentsRead; ui: UiOf };

/** A key's Change: its settings open in a card under it, Close puts them away (what is typed stays until Discard). */
function OpenKey({ ui, at, name, label = "Change" }: { ui: UiOf; at: string[]; name: string; label?: string }) {
  const k = routingKey(at), on = !!ui.ui.open[k];
  return <Button tone="ghost" startsChange className="ag-ch" data-opens={`${ROUTING} ${at.join(".")}`} aria-expanded={on} aria-label={`${on ? "Close" : "Change"} ${name}`}
    onClick={() => ui.flip(k)}>{on ? "Close" : label}</Button>;
}
const routingKey = (key: string[]) => agKey(ROUTING, key);
function OpenedKey({ ui, at, children }: { ui: UiOf; at: string[]; children: () => React.ReactNode }) {
  return ui.ui.open[routingKey(at)] ? <Card className="pad ag-key-edit" data-ag-open={at.join(".")}>{children()}</Card> : null;
}

/** The rows of a list of routing.yml as the read has them, each its setting's value. */
function rowsOf(d: AgentsRead, at: string): unknown[] {
  const rows: unknown[] = [];
  for (let i = 0; ; i++) {
    const w = d.settings?.[routingKey([at, String(i)])];
    if (!w || "error" in w || w.value === null || w.value === undefined) return rows;
    rows.push(w.value);
  }
}

/** A new row: the setting of the row after the list's last, whose change sets the whole list with it at its end, or
 *  puts the list where the file has none. */
function RowAdd({ d, ui, at, rows, label, title }: R & { at: string; rows: unknown[]; label: string; title: string }) {
  const k = routingKey([at, "new"]);
  if (!ui.ui.adding[k]) return <Row><Button startsChange data-ag-add={at} onClick={() => ui.add(k, true)}>{label}</Button></Row>;
  const ops = (v: unknown): Op[] => (v === null ? [] : rows.length ? [{ op: "set", key: [at], value: [...rows, v] }] : [{ op: "put", key: [at], value: [v] }]);
  return (
    <Card className="pad ag-key-edit" data-ag-new-row={at}>
      <AgSetting d={d} file={ROUTING} at={[at, String(rows.length)]} ops={ops} title={title} />
      <Row><Button tone="ghost" data-ag-cancel={at} onClick={() => ui.add(k, false)}>Cancel</Button></Row>
    </Card>
  );
}

/** Remove a row: the whole list without it (the list itself where it was the last), its lines and the check, then Open
 *  as a pull request. */
function RowRemove({ d, ui, at, rows, i, what }: R & { at: string; rows: unknown[]; i: number; what: string }) {
  const k = routingKey([at, String(i), "remove"]);
  if (!ui.ui.adding[k]) {
    return <Row><Button tone="danger" startsChange data-ag-remove={`${at}.${i}`} onClick={() => ui.add(k, true)}>Remove this row</Button></Row>;
  }
  const rest = rows.filter((_, j) => j !== i), w = d.settings?.[routingKey([at, String(i)])];
  const hash = w && !("error" in w) ? w.hash : "";
  return <ChangeOf k={k} body={{ file: ROUTING, hash, ops: rest.length ? [{ op: "set", key: [at], value: rest }] : [{ op: "remove", key: [at] }] }}
    what={what} onCancel={() => ui.add(k, false)} />;
}

/** A new key: its name first, then the setting on that new key (a seat, a title's lane). */
function NewKey({ d, ui, kind, at, label, placeholder, title, have }: R & { kind: "seat" | "title"; at: string[]; label: string; placeholder: string;
  title: (n: string) => string; have: string[] }) {
  const k = `routing-${kind}`;
  if (!ui.ui.adding[k]) {
    return <Row><Button startsChange data-ag-add={kind} onClick={() => ui.add(k, true)}>{kind === "seat" ? "Add a seat" : "Add a title"}</Button></Row>;
  }
  return (
    <Naming kind={k} label={label} placeholder={placeholder} onCancel={() => ui.add(k, false)}
      then={(name) => <AgSetting key={name} d={d} file={ROUTING} at={[...at, name]} title={title(name)} />}
      taken={(name) => (have.includes(name) ? `${name} is in routing.yml already: Change on its row changes it.` : null)} />
  );
}
const NewSeat = ({ d, ui }: R) => <NewKey d={d} ui={ui} kind="seat" at={["seats"]} label="The new seat's name" placeholder="such as build"
  title={(n) => `The agents on ${n}`} have={d.routing ? d.routing.seats.map((x) => x.name) : []} />;

const seatNow = (st: Routing["seats"][number]): [Tone, string] => (st.limited_until ? ["warn", `at its usage limit until ${clockOf(st.limited_until)}`]
  : st.lent_from ? ["neutral", `runs on ${st.lent_from}, lent while it waits`] : st.lent_to ? ["neutral", `lent to ${st.lent_to}`] : ["ok", "free"]);

function RoutingSec({ d, ui }: R) {
  const rt = d.routing;
  const box = "ag-routing mt-card";
  if (!rt) {
    return (
      <TitledCard title="Routing and seats" className={box} data-routing="none">
        <Hint>Your rules have no routing.yml, so each item goes to the agent of the role its plan names, and a run uses no seat. A first route or seat adds the file.</Hint>
        <RuleRef rule={d.rules.routing} />
        <RowAdd d={d} ui={ui} at="routes" rows={[]} label="Add a route" title="A new route" />
        <NewSeat d={d} ui={ui} />
      </TitledCard>
    );
  }
  const routes = rowsOf(d, "routes"), lends = rowsOf(d, "lend");
  return (
    <TitledCard title="Routing and seats" className={box} data-routing="">
      <p className="m-0" data-lane="">
        {"An item's lane is read from its metadata key "}<code className="ic font-code text-code">{rt.lane.metadata}</code>
        {rt.lane.titles.length ? `, or from a title that starts with ${andList(rt.lane.titles.map((t) => `"${t.starts}" (${t.lane})`))}.` : "."}
        {" "}<RuleRef rule={rt.lane.rule} />{" "}<OpenKey ui={ui} at={["lane"]} name="the lane" />
      </p>
      <OpenedKey ui={ui} at={["lane"]}>{() => (
        <>
          <AgSetting d={d} file={ROUTING} at={["lane", "metadata"]} title="Metadata key" says={(v) => (v === null ? "lane, Mandately's own." : null)} />
          {rt.lane.titles.map((t) => <AgSetting key={t.starts} d={d} file={ROUTING} at={["lane", "titles", t.starts]} title={`A title that starts with ${t.starts}`} />)}
          <NewKey d={d} ui={ui} kind="title" at={["lane", "titles"]} label="A title that starts with" placeholder="such as shape:"
            title={(n) => `A title that starts with ${n}`} have={rt.lane.titles.map((t) => t.starts)} />
        </>
      )}</OpenedKey>
      {rt.routes.length ? (
        <Table head={["When", "Goes to", "Rule", ""]} caption="Which agent takes an item">
          {rt.routes.map((r) => (
            <tr key={r.row} data-route={String(r.row)}>
              <td>{r.when.join(", ")}</td>
              <td className={NAMED}>{r.agent.toLowerCase() === "none" ? <Hint as="span">No agent: reported each pass</Hint> : <Who name={r.agent} kind="agent" />}</td>
              <td><RuleRef rule={r.rule} className={WHOLE} /></td>
              <td><OpenKey ui={ui} at={["routes", String(r.row)]} name={`route ${r.row + 1}`} /></td>
            </tr>
          ))}
        </Table>
      ) : <Hint>No route: each item goes to the agent of the role its plan names.</Hint>}
      {rt.routes.map((r) => (
        <OpenedKey key={r.row} ui={ui} at={["routes", String(r.row)]}>{() => (
          <>
            <AgSetting d={d} file={ROUTING} at={["routes", String(r.row)]} title={`Route ${r.row + 1}`} />
            <RowRemove d={d} ui={ui} at="routes" rows={routes} i={r.row} what={`Route ${r.row + 1} is removed`} />
          </>
        )}</OpenedKey>
      ))}
      <RowAdd d={d} ui={ui} at="routes" rows={routes} label="Add a route" title="A new route" />
      {rt.seats.length ? (
        <Table head={["Seat", "Agents", "Now", "Rule", ""]} caption="The seat each agent's runs use">
          {rt.seats.map((st) => {
            const [tone, now] = seatNow(st);
            return (
              <tr key={st.name} data-seat={st.name}>
                <td className="mono font-code text-code">{st.name}</td>
                <td>{st.other ? "Every agent no seat lists" : andList(st.agents)}</td>
                <td><Badge tone={tone}>{now}</Badge></td>
                <td><RuleRef rule={st.rule} className={WHOLE} /></td>
                <td>{st.other ? <OpenKey ui={ui} at={["other_seat"]} name="the other seat" /> : <OpenKey ui={ui} at={["seats", st.name]} name={`seat ${st.name}`} />}</td>
              </tr>
            );
          })}
        </Table>
      ) : null}
      {rt.seats.map((st) => (st.other ? null : (
        <OpenedKey key={st.name} ui={ui} at={["seats", st.name]}>{() => <AgSetting d={d} file={ROUTING} at={["seats", st.name]} title={`The agents on ${st.name}`} />}</OpenedKey>
      )))}
      <OpenedKey ui={ui} at={["other_seat"]}>{() => (
        <AgSetting d={d} file={ROUTING} at={["other_seat"]} title="Other seat" says={(v) => (v === null ? "An agent no seat lists runs on no seat." : null)} />
      )}</OpenedKey>
      <NewSeat d={d} ui={ui} />
      <Hint data-no-seat="">
        {rt.no_seat.length ? `On no seat: ${andList(rt.no_seat)}. ` : "Every agent runs on a seat. "}
        <RuleRef rule={{ file: "routing.yml", key: "no_seat" }} />{" "}<OpenKey ui={ui} at={["no_seat"]} name="no seat" />
      </Hint>
      <OpenedKey ui={ui} at={["no_seat"]}>{() => <AgSetting d={d} file={ROUTING} at={["no_seat"]} title="Agents on no seat" />}</OpenedKey>
      {rt.lend.map((l, i) => (
        <React.Fragment key={i}>
          <Hint data-lend={`${l.from}>${l.to}`}>
            {`${l.from} runs ${l.to}'s agents while ${l.to} waits out a limit that resets within ${l.max_hours} hours. `}
            <RuleRef rule={l.rule} />{" "}<OpenKey ui={ui} at={["lend", String(i)]} name={`lend ${i + 1}`} />
          </Hint>
          <OpenedKey ui={ui} at={["lend", String(i)]}>{() => (
            <>
              <AgSetting d={d} file={ROUTING} at={["lend", String(i)]} title={`Lend ${i + 1}`} />
              <RowRemove d={d} ui={ui} at="lend" rows={lends} i={i} what={`Lend ${i + 1} is removed`} />
            </>
          )}</OpenedKey>
        </React.Fragment>
      ))}
      <RowAdd d={d} ui={ui} at="lend" rows={lends} label="Add a lend" title="A new lend" />
      <RuleRef rule={rt.limit_rule} />
    </TitledCard>
  );
}

/** Core (UI4): the rules every agent runs under, which are Mandately's own and no file changes: read-only, under
 *  Advanced. */
function Core({ d }: { d: AgentsRead }) {
  return (
    <div className="ag-core mt-card">
      <Advanced id="agents" title="the rules every agent runs under" sub="Mandately's own: no rules file changes them">
        {() => (
          <>
            <Hint>{`An agent's role never says ${andList(d.person_words)}: those are a person's words, and people.yml says who may say them.`}</Hint>
            <Hint>No one agent both writes a change and reviews one: a register that gives one agent both does not load.</Hint>
            <Table className="ag-may" head={["A role may", "So its agent may"]} caption="What each word a role may hold lets its agent do">
              {Object.entries(d.may).map(([w, says]) => (
                <tr key={w} data-may={w}><td className="mono font-code text-code">{w}</td><td>{says}</td></tr>
              ))}
            </Table>
          </>
        )}
      </Advanced>
    </div>
  );
}

// --- the list ------------------------------------------------------------------------------------------------------
export function RolesTab({ d, ui }: { d: AgentsRead; ui: UiOf }) {
  const [marked] = useSearchParam("role");               // marked as Open <role> in Roles asked
  return (
    <>
      <Top d={d} />
      <Register roles={d.roles} d={d} ui={ui} marked={marked} />
      <Retired d={d} ui={ui} />
      <RoutingSec d={d} ui={ui} />
      <Core d={d} />
    </>
  );
}

/** The roles as the rules files say them, on mand admin with no stack (studio.js `roleRows`). */
function useFileRoles(): { roles: RoleRow[]; pending: boolean } {
  const state = useStateFiles();
  const files = state.data?.files || [];
  return { roles: rolesIn(files).map((r) => fileRole(r, !!files.find((f) => f.path === r.path)?.in_folder)), pending: state.isPending };
}

/** With no stack the register comes from the files alone; the stack adds the capacity word and routing's seats. */
export function RolesLocal({ ui }: { ui: UiOf }) {
  const { roles, pending } = useFileRoles();
  if (pending) return <div aria-busy="true" data-skeleton=""><Card><RowsSkeleton n={6} /></Card></div>;
  return (
    <>
      <Register roles={roles} d={null} ui={ui} marked={null} />
      <NotRead />
    </>
  );
}

// --- a role's page --------------------------------------------------------------------------------------------------
/** Who acts as it: an agent, or Mandately itself. */
export function RoleStatus({ r }: { r: RoleRow }) {
  return r.agent ? <Who name={r.agent} kind="agent" /> : <Hint as="span" data-mandately-role={r.name}>Mandately itself</Hint>;
}
/** Where its file comes from: the team's or the default pack's, and the file. */
export const roleMeta = (r: RoleRow) => `${r.layer} · ${r.file}`;
/** Open its file, in Settings > Files. */
export const RoleActions = ({ r }: { r: RoleRow }) => <LinkButton to={fileAddress(r.path)} data-open-role-file={r.path}>Open its file</LinkButton>;

/** Overview: what it does, what each word it may hold lets its agent do, how many items it takes at once and where the
 *  number comes from, its model and zone, and the rule that decides who acts as it. */
export function RoleOverview({ r, d }: { r: RoleRow; d: AgentsRead | null }) {
  const unset = (k: string) => ROLE_SAYS[k]?.(null) || "";
  return (
    <section className="ag-role-page grid min-w-0 gap-card-wide" data-role-overview={r.path} aria-label={r.name}>
      <dl className="ag-kv m-0 grid grid-cols-[max-content_minmax(0,1fr)] gap-x-stack gap-y-gap [&_dd]:m-0 [&_dd]:[overflow-wrap:anywhere] [&_dt]:text-small [&_dt]:text-muted">
        <dt>{ROLE_TITLES.does}</dt><dd>{r.does}</dd>
        <dt>{ROLE_TITLES.model}</dt><dd className={cn(r.model && "mono font-code text-code")}>{r.model || unset("model")}</dd>
        <dt>{ROLE_TITLES.zone}</dt><dd className={cn(r.zone && "mono font-code text-code")}>{r.zone || unset("zone")}</dd>
        <dt>{ROLE_TITLES.capacity}</dt><dd data-at-once={r.at_once ? String(r.at_once.n) : ""}><AtOnce r={r} /></dd>
      </dl>
      <div className="ag-may-of grid min-w-0 gap-gap">
        <Label>{ROLE_TITLES.may}</Label>
        <ul className="m-0 grid list-none gap-gap p-0">
          {r.may.map((w) => (
            <li key={w} className="flex min-w-0 flex-wrap items-baseline gap-gap" data-may-word={w}>
              <Chip>{w}</Chip>{d?.may[w] ? <span className="text-small">{d.may[w]}</span> : null}
            </li>
          ))}
        </ul>
      </div>
      <RuleRef rule={r.rule} />
    </section>
  );
}

/** A role's page on mand admin with no stack: its Overview from its file, and Open its file. */
export function RoleLocal({ path }: { path: string }) {
  const { roles, pending } = useFileRoles();
  const r = roles.find((x) => x.path === path);
  if (pending) return <div aria-busy="true" data-skeleton=""><Card><RowsSkeleton n={6} /></Card></div>;
  return (
    <>
      {r ? <><RoleOverview r={r} d={null} /><Row><RoleActions r={r} /></Row></> : null}
      <NotRead />
    </>
  );
}

/** A role's name before the read is in: from the rules files on mand admin, else its file's. */
export function useRoleName(path: string): string | null {
  return useFileRoles().roles.find((x) => x.path === path)?.name || null;
}
