// Advanced on a phase of Flows · Issues (flows.js `phaseSet`, `tablesOf`, `selBody`, `checksTable`, `lifecycleEditor`):
// the rule tables that decide the phase, one chosen at a time, and the engine's states it covers (the lifecycle editor
// for a request, a build, a run or a step), read-only until Edit rules opens each field in place, each change a pull
// request of its own file. Today's draft (another file's table changed into the one draft) is today's editor's; here
// those values are settings too: whose word by class, the owner's paths.
import * as React from "react";
import { Advanced, EditRules, Held } from "@/kit/advanced";
import { linkLook, Segmented } from "@/kit/controls";
import { AppLink, fileAddress, LinkButton } from "@/kit/link";
import { AsOf, Badge, Chip, Hint, Label, Row, RuleRef, Table } from "@/kit/parts";
import { Setting, useWheres, type Where } from "@/kit/setting";
import { OWN_LOCK, RulesTable } from "@/kit/setting-fields";
import { OWN } from "@/lib/flows";
import { pathOf } from "@/lib/paths";
import { rightsIn } from "@/lib/rules";
import { andList, pluralOf } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { FlSet, useCtx, useRoles, type Ctx } from "./ctx";
import { CHECK_OF, CHECK_SAYS, CHECK_THEN, classesOf, GATES, gateOf, gateWord, holderText, isObj, lcBlock, LC_EVENTS, LC_KINDS,
  lifecycleWords, phaseName, SEL, SEL_AT, tableWords, SEL_PARAMS, SEL_SHUT, statesOf, type Obj, type Phase } from "./data";

type Table_ = { id: string; label: string; file: string; about: string; body: () => React.ReactNode };
const selHas = (ctx: Ctx, n: string) => [ctx.sel, ctx.selPack].some((d) => isObj(d) && Array.isArray(d[n]));

function tablesOf(ctx: Ctx, b: string, ph: Phase): Table_[] {
  const out: Table_[] = [], gate = gateOf(ctx.pb, b, ph);
  const own = (k: "build" | "merge") => out.push({ id: `own-${k}`, label: OWN[k][0], file: "Mandately's own", about: OWN[k][1],
    body: () => <RulesTable caption={OWN[k][0]} numbered rows={OWN[k][2]} /> });
  const sels = (at: string) => { for (const n of SEL_AT[at]) if (selHas(ctx, n)) out.push({ id: n, label: tableWords(n).title || n, file: SEL, about: tableWords(n).about || "", body: () => <SelBody n={n} /> }); };
  if (gate) out.push({ id: `gate-${gate}`, label: "Whose word, by class", file: "classes.yml",
    about: `${GATES[gate].q}, for each impact class: what the engine asks before work moves on.`, body: () => <GateTable gate={gate} /> });
  if (gate === "start") sels("start");
  if (ph.name === "plan") { sels("plan"); out.push({ id: "checks", label: OWN.plan[0], file: "playbooks.yml", about: OWN.plan[1], body: () => <Checks /> }); }
  if (ph.name === "build") { sels("build"); own("build"); }
  if (gate === "merge") {
    own("merge");
    out.push({ id: "paths", label: "The owner's paths", file: "sensitive.yml", about: "A change that touches any of these always waits for the owner's go, whatever its class.", body: () => <OwnerPaths /> });
    sels("merge");
  }
  if (gate === "ship") {
    sels("ship");
    out.push({ id: "lc-ship", label: lifecycleWords("ship").title || "ship", file: "lifecycle.yml", about: lifecycleWords("ship").about || "",
      body: () => <StatesView states={(lcBlock(ctx.lc!, "ship").states as Record<string, Obj>) || {}} /> });
  }
  return out;
}

export function PhaseSet({ ph }: { ph: Phase }) {
  const ctx = useCtx(), b = ctx.book, key = `ph-${b}-${ph.name}`;
  const T = tablesOf(ctx, b, ph);
  const title = T.length ? T.map((t) => t.label.toLowerCase()).join(", ") : "the engine's states";
  return (
    <Advanced id={key} title={title} sub={`${T.length ? `${pluralOf(T.length, "table decides", "tables decide")} this phase. ` : ""}Read-only; most teams never change these.`}>
      {() => <Body ph={ph} T={T} k={key} />}
    </Advanced>
  );
}

function Body({ ph, T, k }: { ph: Phase; T: Table_[]; k: string }) {
  const ctx = useCtx();
  const cur = T.find((t) => t.id === ctx.edit.dec[k]) || T[0];
  const [kind, states] = statesOf(ctx.lc!, ctx.pb, ctx.book, ph), editing = ctx.edit.rules;
  const mine = LC_KINDS.some(([x]) => x === kind);
  const edit = <EditRules editing={editing} onToggle={() => ctx.setEdit((e) => ({ ...e, rules: !e.rules }))} opens="" />;
  const pick = (v: string) => ctx.setEdit((e) => ({ ...e, dec: { ...e.dec, [k]: v } }));
  return (
    <>
      {T.length ? <Row className="spread justify-between">
        <Segmented label={`${phaseName(ph.name)}: which table`} value={cur.id} options={T.map((t) => [t.id, t.label] as const)}
          onPick={pick} />{edit}</Row>
        : <Row className="end justify-end">{edit}</Row>}
      {cur ? <Row><Hint as="span">{cur.about}</Hint>{cur.file === "Mandately's own"
        ? <Badge title={OWN_LOCK}>{cur.file}</Badge> : <span className="okey mono rounded-control border border-solid border-border bg-page px-gap font-code text-code">{`.mandately/${cur.file}`}</span>}</Row> : null}
      <p className={`say m-0 rounded-control bg-page px-control-x py-control-y text-small${editing ? " editing border border-solid border-warning" : ""}`} data-guard="">{editing
        ? "Editing. Each field opens as a pull request of its own file once the check passes. Rows marked Must-have stay as they are."
        : "Read-only. These rows decide this phase for every piece of work, so a wrong row can stall all of it. Edit rules opens each field in place; its change opens as a pull request, and your go merges it."}</p>
      {cur ? <div data-table={cur.id} className="grid min-w-0 gap-stack">{cur.body()}</div> : null}
      {T.map((t) => (t === cur ? null : <Held key={t.id} open={() => pick(t.id)}>{t.body()}</Held>))}
      {mine ? <LifecycleEditor k={k} first={kind} mine={Object.keys(states)} /> : (
        <>
          <div className="lc grid min-w-0 gap-gap" data-states={kind}>
            <Label>{`The engine's states this phase covers · .mandately/lifecycle.yml ${kind} · read-only`}</Label>
            {!Object.keys(states).length ? <Hint>This phase is not a state of its own on your board.</Hint> : <StatesView states={states} />}
          </div>
          {Object.keys(states).length ? <Categories kind={kind} names={Object.keys(states)} /> : null}
          <Row><OpenLifecycle /><RuleRef rule={{ file: "lifecycle.yml", key: kind }} /></Row>
        </>
      )}
    </>
  );
}

const OpenLifecycle = () => <LinkButton to={fileAddress("lifecycle.yml")} data-open-files="lifecycle.yml">Open lifecycle.yml in Files</LinkButton>;

// Whose word each class needs at a gate (classes.yml): read-only rows, or each class's word a setting while editing.
function GateTable({ gate }: { gate: "start" | "merge" | "ship" }) {
  const ctx = useCtx(), cls = classesOf(ctx.cls), g = GATES[gate];
  const keys = ctx.edit.rules ? Object.keys(cls).map((k) => ["classes", k, gate]) : [];
  const w = useWheres("classes.yml", keys);
  const inUse = new Set(Object.values(cls).map((c) => gateWord(c, gate)));
  const pick = [...Object.keys(g.words), ...rightsIn(ctx.people.doc).filter((r) => !["release", "go", "ship"].includes(r) && inUse.has(r))];
  if (ctx.edit.rules) return <>{keys.map((k) => <FlSet key={k[1]} file="classes.yml" at={k} title={`Class ${k[1]}: ${g.q.toLowerCase()}`} pick={pick} where={w.of(k)} error={w.error} />)}</>;
  return (
    <Table head={["Class", "Then"]} caption={g.q}>
      {Object.entries(cls).map(([k, c]) => (
        <tr key={k}><td><strong>{(c?.name as string) || k}</strong><span className="muted small text-small text-muted">{` class ${k}`}</span></td>
          <td><span className="verdict inline-block rounded-control bg-accent px-gap font-code text-code text-on-accent">{g.words[gateWord(c, gate)] || `needs the ${gateWord(c, gate)} right`}</span></td></tr>
      ))}
    </Table>
  );
}

// The owner's paths (sensitive.yml `go_paths`): chips, or the setting while editing.
function OwnerPaths() {
  const ctx = useCtx();
  const list = (Array.isArray(ctx.sens?.go_paths) ? ctx.sens!.go_paths : []) as string[];
  if (ctx.edit.rules) return <FlSet file="sensitive.yml" at={["go_paths"]} />;
  return <div className="chips flex min-w-0 flex-wrap gap-inline">{list.map((p) => <Chip key={p}>{p}</Chip>)}</div>;
}

// selection.yml's table and the values it reads, each a setting read-only until Edit rules.
function SelBody({ n }: { n: string }) {
  const ctx = useCtx(), shut = ctx.edit.rules ? null : SEL_SHUT, { selMeta } = useRoles(), compared = !!selMeta?.compared.includes(n);
  const keys = [[n], ...(SEL_PARAMS[n] || []), ...(n === "filing" ? [["params", "filing", "needs", ctx.book]] : [])];
  const w = useWheres(SEL, keys);
  const orderOf = (x: Where | null): Where | null => (x && x.control && x.control.options ? { ...x, control: { kind: "order", options: x.control.options } } : x);
  return (
    <div className="fl-sel grid min-w-0 gap-stack" data-sel={n}>
      {selMeta && n in selMeta.tables ? <Row><Badge tone={compared ? "ok" : "neutral"}>{compared ? "The watch compares it with your control plane" : "Loaded, not compared yet"}</Badge></Row> : null}
      <Setting file={SEL} at={[n]} shut={shut} keep={`sel:${n}`} where={w.of([n])} error={w.error} />
      {keys.length > 1 ? <Label>The values it reads</Label> : null}
      {keys.slice(1).map((k) => <Setting key={k.join(".")} file={SEL} at={k} shut={shut} keep={`sel:${k.join(".")}`}
        where={k[0] === "order" ? orderOf(w.of(k)) : w.of(k)} error={w.error} />)}
      <SelFacts n={n} />
    </div>
  );
}
// What the facts that read classes.yml read: each class by whether it starts alone, with the rule.
function SelFacts({ n }: { n: string }) {
  const ctx = useCtx(), facts = tableWords(n).facts && Object.entries(tableWords(n).facts!);
  if (!facts) return null;
  const cls = classesOf(ctx.cls), alone = Object.keys(cls).filter((k) => cls[k]?.start === "alone");
  const name = (k: string) => (cls[k]?.name as string) || k;
  return (
    <div className="fl-sel-facts grid gap-gap" data-sel-facts={n}>
      <Label>Facts it reads from your other rules</Label>
      <ul className="fl-loop-list m-0 grid list-none gap-inline p-0">{facts.map(([f, says]) => <li key={f} data-sel-fact={f}><span className="mono font-code text-code">{f}</span><Hint as="span">{` ${says}.`}</Hint></li>)}</ul>
      <Hint data-sel-alone="">{alone.length ? `Starting alone now: ${andList(alone.map((k) => `${name(k)} (${k})`))}.` : "No class starts alone now."}</Hint>
      <Row>{Object.keys(cls).map((k) => <RuleRef key={k} rule={{ file: "classes.yml", key: `classes.${k}.start` }} />)}
        <AppLink to={pathOf("area:company:classes", PATHS) || "/settings"} className="text-small font-medium">Change a class's start on Settings · Company</AppLink></Row>
    </div>
  );
}

// The plan checks (playbooks.yml `checks`): every row a must-have; their order one pick, and each row's why a setting
// while Edit rules is on. A file that names the three checks, or has none, runs Mandately's own rows.
function Checks() {
  const ctx = useCtx(), rows = ctx.pb?.checks;
  const written = Array.isArray(rows) && rows.length > 0 && rows.every(isObj);
  if (!written) {
    return (
      <>
        <RulesTable caption={OWN.plan[0]} numbered rows={OWN.plan[2]} />
        <Hint data-checks-own="">{Array.isArray(rows)
          ? "Your playbooks.yml names the three checks, so Mandately's own rows run, in their order. Write them as rows in Files to order them."
          : "Your playbooks.yml has no checks, so Mandately's own rows run."}</Hint>
        <RuleRef as="p" rule={{ file: "core/playbooks.py", key: "PLAN_CHECKS" }} />
      </>
    );
  }
  const list = rows as Obj[];
  return (
    <>
      <RulesTable caption={OWN.plan[0]} numbered rows={list.map((r, i) => ({ when: ((r.when as string[]) || []).map((t) => CHECK_SAYS[t] || t),
        then: CHECK_THEN[String(r.then)] || String(r.then), why: String(r.why || ""), locked: "A pack orders the three checks and never removes one.",
        hooks: { "data-check-row": String(i) } }))} />
      {ctx.edit.rules ? <CheckFields rows={list} /> : null}
      <RuleRef as="p" rule={{ file: "playbooks.yml", key: "checks" }} />
    </>
  );
}
function CheckFields({ rows }: { rows: Obj[] }) {
  const w = useWheres("playbooks.yml", [["checks"], ...rows.map((_, i) => ["checks", String(i), "why"])]);
  const first = (r: Obj) => ((r.when as string[]) || [])[0];
  const order = (rs: unknown) => (Array.isArray(rs) ? rs : []).filter((r) => isObj(r) && ((r.when as string[]) || []).length)
    .map((r) => CHECK_OF[first(r as Obj)] || first(r as Obj)).join(", ");
  const three = rows.slice(0, -1).map((r) => CHECK_OF[first(r)] || first(r));
  const orders = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]].map((o) => o.map((i) => three[i]).join(", "));
  const ops = (v: unknown) => {
    const next = [...String(v).split(", ").map((n) => rows.find((r) => (CHECK_OF[first(r)] || first(r)) === n)), rows[rows.length - 1]];
    return next.map((r, i) => (r === rows[i] ? null : { op: "set", key: ["checks", String(i)], value: r })).filter((x): x is { op: string; key: string[]; value: Obj | undefined } => !!x);
  };
  const raw = w.of(["checks"]);
  const where = raw ? { ...raw, control: { kind: "pick", options: orders }, value: order(raw.value),
    layers: raw.layers.map((l) => ({ ...l, value: l.set ? order(l.value) : l.value })) } : raw;
  return (
    <>
      <div className="fl-set" data-checks-order="">
        <FlSet file="playbooks.yml" at={["checks"]} title="The order the checks ask in" ops={ops} where={where} error={w.error}
          says={(v) => (v ? `Where two checks find something on one issue, the first of ${v} asks; the last row asks nothing.` : "")} />
      </div>
      {rows.map((_, i) => <FlSet key={i} file="playbooks.yml" at={["checks", String(i), "why"]} title={`Why, row ${i + 1}`} where={w.of(["checks", String(i), "why"])} error={w.error} />)}
    </>
  );
}

// A block's states read-only: who holds each, how long it may wait, who is asked next, in words.
function StatesView({ states }: { states: Record<string, Obj> }) {
  const wait = (st: Obj) => (st.timeout_h === undefined || st.timeout_h === null ? "No due time"
    : `${st.timeout_h} h${st.repeat_h !== undefined && st.repeat_h !== null ? `, again every ${st.repeat_h} h` : ""}${st.escalate_to ? `, then ${holderText(String(st.escalate_to))}` : ""}`);
  return (
    <Table head={["State", "Held by", "Wait"]} caption="Its states">
      {Object.entries(states).map(([n, raw]) => { const st = raw || {}; return (
        <tr key={n}><td><strong>{n}</strong>{st.terminal ? <span className="muted small text-small text-muted"> an end</span> : null}</td>
          <td>{st.terminal ? "" : holderText(st.owner as string)}</td><td className="muted text-muted">{st.terminal ? "" : wait(st)}</td></tr>
      ); })}
    </Table>
  );
}

const CAT_FROM: Record<string, string> = { team: "Set in your rules", "default pack": "Set in the default pack" };
function inState(ctx: Ctx, kind: string, st: string) {
  if (!ctx.team) return "read on your stack";
  if (!ctx.flows.data?.as_of) return "reading…";
  return String(ctx.flows.data.states?.[kind]?.[st] || 0);
}
// Each state's category (UI30, STK-3899), read-only, as the server categorises it; in the lifecycle editor each state is
// a choice, with how many sit in it now.
function Categories({ kind, names, chosen = null, pick }: { kind: string; names: string[]; chosen?: string | null; pick?: (n: string) => void }) {
  const ctx = useCtx(), cats = ctx.lc!.categories[kind] || {};
  return (
    <div className="lc grid min-w-0 gap-gap" data-category={kind}>
      <Label>{pick ? "Each state, its category and how many sit in it now" : "Each state's category · read-only"}</Label>
      <Hint>What each state means whatever its name: backlog, unstarted, started, completed or cancelled.</Hint>
      <Table head={["State", "Category", ...(pick ? ["In it now"] : []), "Where it comes from"]} caption="Each state's category">
        {names.map((n) => {
          const c = cats[n], key = `${kind}.states.${n}.category`;
          return (
            <tr key={n} data-state-category={n} data-set={c ? String(c.set) : ""} className={n === chosen ? "on bg-page" : undefined}>
              <td>{pick ? <button type="button" className={linkLook("strong font-semibold")}
                aria-pressed={n === chosen} data-pick-state={n} onClick={() => pick(n)}>{n}</button> : <strong>{n}</strong>}</td>
              <td>{c ? c.category : "Known once your rules hold this state"}</td>
              {pick ? <td className="mono font-code text-code" data-in-state={n} data-kind={kind}>{inState(ctx, kind, n)}</td> : null}
              <td className="fl-cat-where"><div className="grid gap-px"><span data-cat-from="">{c ? (c.set ? CAT_FROM[c.from.layer] || "Set in your rules" : `Mandately's own default · ${c.from.file} · ${c.from.key}`) : ""}</span>
                <RuleRef rule={{ file: "lifecycle.yml", key }} /></div></td>
            </tr>
          );
        })}
      </Table>
    </div>
  );
}

// The lifecycle editor (STK-2976, STK-4066): any state of the request, build, run and step blocks, with how many sit in
// it now, its category; the chosen state's fields, and its block's own keys and events, each a setting while Edit rules
// is on.
function LifecycleEditor({ k, first, mine }: { k: string; first: string; mine: string[] }) {
  const ctx = useCtx();
  const kind = ctx.edit.lcKind[k] || first, block = lcBlock(ctx.lc!, kind);
  const states = (isObj(block.states) ? block.states : {}) as Record<string, Obj>, names = Object.keys(states);
  const at = `${k}.${kind}`, want = ctx.edit.lcState[at];
  const chosen = want && names.includes(want) ? want : (kind === first && mine.find((n) => names.includes(n))) || names[0];
  return (
    <div className="lc grid min-w-0 gap-stack" data-lifecycle={kind}>
      <Label>{`The lifecycle editor · .mandately/lifecycle.yml ${kind}`}</Label>
      <Hint>Every state of requests, builds, agent runs and steps, with how many sit in it now. Choose a state to see what holds it and how long it may wait.</Hint>
      <Segmented label="Which kind of work" value={kind} options={LC_KINDS} opens={(v) => `lifecycle.yml ${v}`} onPick={(v) => ctx.setEdit((e) => ({ ...e, lcKind: { ...e.lcKind, [k]: v } }))} />
      {names.length ? <Categories kind={kind} names={names} chosen={chosen} pick={(n) => ctx.setEdit((e) => ({ ...e, lcState: { ...e.lcState, [at]: n } }))} />
        : <Hint>Neither your lifecycle nor the default pack's has these states.</Hint>}
      {chosen ? <StateCard kind={kind} n={chosen} st={states[chosen] || {}} names={names} states={states} /> : null}
      {ctx.edit.rules ? <BlockFields kind={kind} block={block} names={names} states={states} /> : null}
      <Row><OpenLifecycle /><RuleRef rule={{ file: "lifecycle.yml", key: `${kind}.states` }} />{ctx.team && ctx.flows.data?.as_of ? <AsOf iso={ctx.flows.data.as_of} /> : null}</Row>
    </div>
  );
}

// The chosen state: read-only in words, or each of its keys a setting while Edit rules is on.
function StateCard({ kind, n, st, names, states }: { kind: string; n: string; st: Obj; names: string[]; states: Record<string, Obj> }) {
  const ctx = useCtx(), { roleNames } = useRoles();
  const key = (...x: string[]) => [kind, "states", n, ...x], ends = names.filter((x) => states[x]?.terminal);
  const more = ["ask", "ask_routes", "ask_held", "ask_replies", "unless"].map((x) => key(x)).concat([key("review", "by"), key("review", "rounds")]);
  const main = ["terminal", "category", ...(st.terminal ? [] : ["owner", "timeout_h", "repeat_h", "escalate_to", "close_after_h", "close_to"])].map((x) => key(x));
  const w = useWheres("lifecycle.yml", ctx.edit.rules ? [...main, ...(st.terminal ? [] : more)] : []);
  const head = <p className="col-h m-0 font-semibold">{ctx.team && ctx.flows.data?.as_of ? `${n} · ${inState(ctx, kind, n)} in it now` : n}</p>;
  if (!ctx.edit.rules) return <div className="lc-state grid gap-gap" data-state={n}>{head}<StatesView states={{ [n]: st }} /></div>;
  const rights = rightsIn(ctx.people.doc);
  const holders = [...new Set(["owner", "assignee", "team", "reviewer", ...rights, ...roleNames])];
  const picks: Record<string, string[]> = { owner: holders, escalate_to: ["owner", ...rights], close_to: ends, ask: ["owner", ...rights] };
  const set = (k: string[]) => <FlSet key={k.join(".")} file="lifecycle.yml" at={k} pick={picks[k[k.length - 1]]} where={w.of(k)} error={w.error} />;
  return (
    <div className="lc-state grid gap-stack" data-state={n}>
      {head}{main.map(set)}
      {st.terminal ? null : (
        <Advanced id={`lc-${kind}-${n}-more`} title="its asks, holds and review" sub="Whom its ask goes to, about which work, the holds it waits behind, and its review step.">
          {() => <>{more.map(set)}<Hint data-files-only={`${kind}.states.[].limits`}>Its time limits are rows of their own: change them in Files.</Hint></>}
        </Advanced>
      )}
    </div>
  );
}

// A block's own keys and its events, each a pick of the block's states.
function BlockFields({ kind, block, names, states }: { kind: string; block: Obj; names: string[]; states: Record<string, Obj> }) {
  const ends = names.filter((x) => states[x]?.terminal);
  const sets: { key: string[]; title?: string; pick?: string[] }[] = [];
  if (kind === "request") sets.push({ key: ["request", "start"], pick: names }, { key: ["request", "done"], pick: ends });
  if (kind === "request" || kind === "build") {
    for (const st of Object.keys(isObj(block.board_status) ? (block.board_status as Obj) : {})) sets.push({ key: [kind, "board_status", st], title: `Board status ${st}`, pick: names });
    sets.push({ key: [kind, "changes"], pick: names }, { key: [kind, "passed"], pick: names });
  }
  if (kind === "run") for (const x of ["within_min", "retries", "every_min"]) sets.push({ key: ["run", "starts", x] });
  const evs = (isObj(block.events) ? block.events : {}) as Obj;
  for (const [ev, outs] of LC_EVENTS[kind] || []) {
    if (outs && typeof evs[ev] !== "string") for (const o of outs) sets.push({ key: [kind, "events", ev, o], title: `${ev}, ${o.replace(/_/g, " ")}`, pick: names });
    else sets.push({ key: [kind, "events", ev], title: ev, pick: names });
  }
  const w = useWheres("lifecycle.yml", sets.map((s) => s.key));
  return (
    <div className="lc-block grid gap-stack" data-block={kind}>
      <p className="col-h m-0 font-semibold">{kind === "run" || kind === "step" ? "Its starts and events" : "Its board statuses and where a review moves it"}</p>
      {sets.map((s) => <FlSet key={s.key.join(".")} file="lifecycle.yml" at={s.key} title={s.title} pick={s.pick} where={w.of(s.key)} error={w.error} />)}
      {kind === "request" || kind === "build" ? <Hint data-files-only={`${kind}.merged`}>Where a merged change moves the work, and from which states, changes in Files.</Hint> : null}
    </div>
  );
}

