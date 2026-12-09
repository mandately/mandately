// The Planner's form (board 25; UI10, UI11, UI16, STK-3073, STK-3118; issue.js `binds`, `draftForm`, `noDraft`): the
// playbook (the five), the class by name with how it starts and merges, the kind (the four), the files it may change,
// the credentials by name, the spend line as written beside each budget's caps as core.spend reads them, and done when,
// each with what it was proposed from and the rule it reads. A person who may release confirms it as drafted, or edits
// it first: Confirm and release keeps their confirmation on the ledger as their word (POST /api/confirm, core.plans),
// and the watch's next pass records the release, takes the consent and sets the values. Edits stay on the form, as the
// person left them, until they confirm. For one who may not release, Confirm and release and Edit are switched off,
// naming who may. Without a draft, or once released or confirmed, it shows what binds now; before a draft, a person who
// may release says draft there.
//
// Inbox's Edit opens it at `?edit=form`: once the read is in, the form opens editing and is scrolled into view, and
// the address drops the parameter (issue.js `editIssue`). Hooks kept: `[data-binds]`, `[data-form-state]`,
// `[data-form-note]`, `[data-drafted]`, `.frow[data-field]`, `[data-books]`, `[data-kinds]`, `[data-class-pick]`,
// `[data-scope] [data-path]`, `[data-add-path]`, `[data-keys]`, `[data-spend-*]`, `[data-lacks]`, `[data-form-acts]`,
// `[data-confirm]`, `[data-confirm-q]`, `[data-edit]`, `[data-confirm-waits]`, `[data-confirm-error]`, `[data-draft-word]`,
// `[data-draft-refused]`.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Confirm } from "@/kit/confirm";
import { Button, Checkbox, Input, NativeSelect, Segmented } from "@/kit/controls";
import { Meter } from "@/kit/figures";
import { Card, Chip, Hint, Label, Row, Said, Status } from "@/kit/parts";
import { MayNot } from "@/kit/people";
import { Word } from "@/kit/word";
import { api } from "@/lib/api";
import { useSearchParam } from "@/lib/search";
import { andList, clockOrDay, pluralOf } from "@/lib/words";
import { READ, START, classSays, ipClassName, ipMoney, ipPct, useIssue, type Draft, type IssueRead, type RuleAt } from "./data";
import { IpRule } from "./rule";

const HINT = "hint m-0 text-small text-muted";
const BLOCK = "hint ip-block block text-small text-muted";

/** One row of the form (issue.js `frow`): its label, then its value in bold, a hint after it, what else it holds, and
 *  its rule on its own line. The value's children stay direct children of `.frow-v`, as tests read them. */
function Frow({ label, value, hint, extra, field, rule }: {
  label: string; value: string | null; hint?: string; extra?: React.ReactNode; field: string; rule?: RuleAt;
}) {
  return (
    <div className="frow grid grid-cols-1 gap-px border-0 border-t border-solid border-border py-gap text-small [overflow-wrap:anywhere] roomy:grid-cols-[var(--container-tile-small)_minmax(0,1fr)] roomy:gap-stack"
      data-field={field}>
      <span className="frow-l text-muted">{label}</span>
      <span className="frow-v min-w-0">
        {value === null ? null : <b className="font-semibold"><Said text={value} /></b>}
        {hint ? <Hint as="span" small={false}><Said text={` ${hint}`} /></Hint> : null}
        {extra}
        <IpRule r={rule} className="block" />
      </span>
    </div>
  );
}

// Spend as core.spend keeps it (cli/issue.py `spend`): for each budget, its task cap and whether this issue's own runs
// passed it, then the month to date against the month's cap, a meter with the warn share marked, which is the month's.
function spendNow(d: IssueRead): React.ReactNode[] {
  const s = d.spend, cur = s.currency;
  if (!s.budgets.length) return [<span key="none" className={BLOCK} data-spend-none="">prices.yml sets no cap, so no budget counts this work.</span>,
    <IpRule key="rule" r={s.rule} className="block" />];
  return s.budgets.flatMap((b) => {
    const at = b.read ? ` at the reading of ${b.day}` : "";
    const task = b.over ? `${b.budget}: this issue's runs passed its task cap, ${ipMoney(b.over.cost, cur)} of ${ipMoney(b.task_cap || 0, cur)} over ${pluralOf(b.over.runs, "run", "runs")}${at}.`
      : b.task_cap !== null && b.task_cap !== undefined ? `${b.budget}: not over its task cap of ${ipMoney(b.task_cap, cur)}${b.read ? at : ", with no reading this month yet"}.`
        : `${b.budget}: no task cap.`;
    const warns = b.warn ? `Your rules warn at ${ipPct(b.warn)} of the month's cap.` : "";
    const meter = b.read && b.cap && b.mtd !== null ? (
      <Meter key={`${b.budget} meter`} className="ip-meter my-gap max-w-panel" value={Math.min(1, b.mtd / b.cap)} now={b.mtd} max={b.cap}
        label={`${b.budget} this month against its ${b.cap} ${cur}`} marks={b.warn ? [{ at: b.warn, name: warns, tone: "warn" }] : []} />
    ) : null;
    const month = !b.cap ? null : `This month: ${b.read ? (b.mtd !== null ? ipMoney(b.mtd, cur) : "no total yet") : "no reading yet"} of ${ipMoney(b.cap, cur)}${b.pace !== null && b.pace !== undefined
      ? `, on pace for ${ipMoney(b.pace, cur)}` : ""}.${warns ? ` ${warns}` : ""}`;
    return [<span key={`${b.budget} task`} className={BLOCK} data-spend-task={b.budget}>{task}</span>,
      <IpRule key={`${b.budget} task rule`} r={b.task_rule} className="block" />, meter,
      month ? <span key={`${b.budget} month`} className={BLOCK} data-spend-month={b.budget}>{month}</span> : null,
      month ? <IpRule key={`${b.budget} month rule`} r={b.month_rule} className="block" /> : null].filter(Boolean);
  });
}

// The spend row's lines: the consent's own rule on its line under the value it binds, then what core.spend keeps.
const spendRows = (d: IssueRead, said: boolean) => [said ? <IpRule key="said" r={d.spend.said_rule} className="block" /> : null, ...spendNow(d)].filter(Boolean);

function Head({ head, note }: { head: string; note?: string }) {
  return (
    <>
      <Row className="spread justify-between">
        <Label>The Planner's draft</Label>
        <Hint as="span" data-form-state="">{head}</Hint>
      </Row>
      {note ? <p className={HINT} data-form-note=""><Said text={note} /></p> : null}
    </>
  );
}

// What binds now: the consent as the ledger holds it, the class, playbook and kind as the rows read them.
function BindsNow({ head, note }: { head: string; note?: string }) {
  const { d, names } = useIssue();
  const i = d.issue, c = i.consent, cls = i.class, other = c.other.filter(([k]) => k !== "scope" && k !== "keys" && k !== "spend");
  const spend = c.other.find(([k]) => k === "spend");
  const done = i.confirmed, r = d.rules;
  const by = (f: "playbook" | "class" | "kind") => done && done[f] !== undefined
    ? (done.edited.includes(f) ? `changed by ${done.by} from the draft's ${i.draft?.[f]}` : `confirmed by ${done.by}`) : "";
  return (
    <>
      <Head head={head} note={note} />
      <Frow label="Playbook" value={i.playbook || "none yet"} hint={by("playbook") || (i.playbook ? "from the board's metadata" : "")} field="playbook" rule={r.playbook} />
      <Frow label="Class" value={cls ? ipClassName(cls) : "not read yet"} field="class" rule={d.klass ? d.klass.rule : r.class}
        hint={cls ? `${d.klass ? `${classSays(d.klass)}, ` : ""}${by("class") || `from ${READ[cls.read || ""] || "the issue"}`}` : ""} />
      <Frow label="Kind" value={i.work_kind || ""} hint={by("kind") || "Kind is what this counts as in Reports."} field="kind" rule={r.kind} />
      <Frow label="Files it may change" value={c.scope === null ? "not bound" : c.scope.join(", ") || "none"}
        hint={c.scope === null ? "No scope line: nothing is bound." : ""} field="scope" rule={r.scope} />
      <Frow label="Credentials" value={c.keys === null ? "not named" : c.keys.length ? c.keys.join(", ") : "None"} field="keys" rule={r.keys} />
      <Frow label="Spend" value={spend ? spend[1] : "not bound"} hint={spend ? "as the consent says it" : ""} extra={spendRows(d, !!spend)} field="spend" />
      {other.map(([k, b]) => <Frow key={k} label={k[0].toUpperCase() + k.slice(1)} value={b} field={k} rule={r.consent} />)}
      {c.missing.length ? <Status tone="bad">{`The consent lacks ${andList(c.missing)}, which its class needs.`}</Status> : null}
      {i.start && !i.released ? <p className={HINT}>{`${START[i.start] || ""}${i.start === "release" && i.holders.length ? ` from ${names(i.holders)}` : ""}.`}</p> : null}
    </>
  );
}

export function Binds() {
  const { d } = useIssue();
  const [edit, setEdit] = useSearchParam("edit");
  const i = d.issue, dr = i.draft, wait = i.confirming;
  const form = !i.confirmed && !wait && i.kind === "request" && !!dr && !i.released;
  // Inbox's Edit: the form opens editing once the read is in; an issue with no form to edit drops the ask too
  React.useEffect(() => { if (edit && !form) setEdit(null); }, [edit, form, setEdit]);
  const body = i.confirmed ? <BindsNow head={`confirmed by ${i.confirmed.by} at ${clockOrDay(i.confirmed.at)}`} />
    : wait ? (
      <>
        <BindsNow head="waits for the next pass" />
        <p className="posted m-0 text-small text-accent" role="status" data-confirm-waits="">{`${wait.name} confirmed the draft and said release at ${clockOrDay(wait.at)}: playbook ${wait.playbook}, class ${wait.class}, kind ${wait.kind}. Mandately records it on its next pass.`}</p>
      </>
    ) : i.kind !== "request" ? <BindsNow head="as it binds now" note={i.kind === "item"
      ? "A build carries its request's consent. The Planner drafts the request, never its builds." : ""} />
      : !dr && i.released ? <BindsNow head="as it binds now" note="It was released without a draft: the consent is the one its description held." />
        : !dr ? <NoDraft />
          : i.released ? <BindsNow head="as it binds now" note="It was released without confirming the draft: the consent is the one it was released with." />
            : <DraftForm dr={dr} editAsked={edit === "form"} done={() => setEdit(null)} />;
  return <Card className="ip-binds gap-gap" aria-label="The Planner's draft" data-binds="">{body}</Card>;
}

// Before a draft (UI16, STK-3118): a person who may release says draft, and Mandately gives the request to the Planner
// once, on its next pass with a free slot (core.dispatch `drafts`). The box says where that stands: given, said and
// waiting for the Planner, or nothing yet, with the word.
const UNTIL = "Until then, a release starts it with the consent its description holds.";

function NoDraft() {
  const { d, again } = useIssue();
  const i = d.issue, f = d.form, g = i.drafting, w = i.draft_word;
  if (g) return <BindsNow head={`with the Planner since ${clockOrDay(g.at)}`} note={`${g.by} said draft, and ${g.role || g.name} was given it to draft. Its draft shows here once it is posted. ${UNTIL}`} />;
  if (w && w.waiting) return <BindsNow head="waits for the next pass" note={`${w.by} said draft at ${clockOrDay(w.at)}. Mandately gives it to the Planner on its next pass. ${UNTIL}`} />;
  if (w && w.verdict === "proceed") return <BindsNow head="waits for the Planner" note={`${w.by} said draft at ${clockOrDay(w.at)}. Mandately gives it to the Planner once the Planner has a free slot. ${UNTIL}`} />;
  return (
    <>
      <BindsNow head="nothing drafted yet" note={`Say draft and Mandately gives it to the Planner once, to propose its playbook, class, kind and consent. ${UNTIL}`} />
      {w && w.verdict === "refuse" ? <Status tone="bad" data-draft-refused=""><Said text={`The draft ${w.by} said at ${clockOrDay(w.at)} was refused. ${w.reason}`} /></Status> : null}
      <Row data-draft-word="">
        <Word word="draft" target={d.key} issue={d.key} text="draft" right="release" keep={`draft ${d.key}`} onSaid={again}
          does="Mandately gives it to the Planner once, to draft it. Nothing starts until a release." />
      </Row>
      {f.may_release ? <p className={HINT}>Your draft is recorded on the ledger as you.</p> : null}
      <IpRule r={d.rules.draft} />
    </>
  );
}

// The values a person edits, kept by issue while the page is open (issue.js `I.forms`), until they confirm.
type Values = { playbook: string; class: string; kind: string; scope: string[]; keys: string[]; lines: [string, string][] };
type FormState = { editing: boolean; v: Values; add: string };
const FORMS = new Map<string, FormState>();
const KIND_Q = "Is it a feature, a defect, a risk or debt?";

function DraftForm({ dr, editAsked, done }: { dr: Draft; editAsked: boolean; done: () => void }) {
  const { d, again } = useIssue();
  const client = useQueryClient();
  const i = d.issue, f = d.form, r = d.rules, may = f.may_release;
  const [st, setSt] = React.useState<FormState>(() => {
    const kept = FORMS.get(d.key) || { editing: false, add: "", v: { playbook: dr.playbook, class: dr.class, kind: dr.kind,
      scope: dr.scope.slice(), keys: dr.keys.slice(), lines: dr.lines.map((l) => l.slice() as [string, string]) } };
    return editAsked ? { ...kept, editing: true } : kept;
  });
  const [asking, setAsking] = React.useState(false);
  const top = React.useRef<HTMLParagraphElement>(null);
  const v = st.v;
  const plain = (book: string) => (f.playbooks.find((b) => b.name === book) || {}).kind || null;
  const cls = f.classes.find((c) => c.key === v.class) || { key: v.class, name: v.class, needs: [] };
  const kindNow = plain(v.playbook) || v.kind;      // a plain kind shows; the one picked stays for a later playbook
  const confirm = useMutation({
    mutationFn: () => api("/api/confirm", { issue: d.key, playbook: v.playbook, class: v.class, kind: kindNow, scope: v.scope, keys: v.keys, lines: v.lines }),
    meta: { inPlace: true },
    onSuccess: () => {
      FORMS.delete(d.key);
      setAsking(false);
      void client.invalidateQueries({ queryKey: ["/api/words"] });
      again();
    },
    onError: () => setAsking(false),
  });
  const keep = (next: FormState) => { FORMS.set(d.key, next); setSt(next); };
  const set = (k: keyof Values, x: Values[keyof Values], editing = st.editing) => { keep({ ...st, editing, v: { ...st.v, [k]: x } }); confirm.reset(); };
  // Inbox's Edit: editing, then the form scrolled into view, and the address no longer asks for it
  React.useEffect(() => {
    if (!editAsked) return;
    top.current?.closest("[data-binds]")?.scrollIntoView({ block: "start" });
    done();
  }, [editAsked, done]);
  const changed = (k: "playbook" | "class", from: string) => (v[k] === dr[k] ? from : `changed by you from ${dr[k]}`);
  const addPath = () => {
    const p = (st.add || "").trim();
    keep({ ...st, add: "", v: { ...v, scope: p && !v.scope.includes(p) ? [...v.scope, p] : v.scope } });
    confirm.reset();
  };
  const known = Array.from(new Set([...(f.keys || []), ...dr.keys]));
  const t = f.typical[`${v.playbook}/${v.class}`] || { n: 0 };
  const typ = t.low !== null && t.low !== undefined ? `typical for this size: ${t.low} to ${t.high} ${t.currency}, the middle half of ${t.n} closed requests of this playbook and class`
    : `typical for this size: known once ${f.typical_min} requests of this playbook and class have closed, ${t.n} so far`;
  const spend = v.lines.find(([k]) => k === "spend");
  const have = new Set([...(v.scope.length ? ["scope"] : []), "keys", ...v.lines.map(([k]) => k)]);
  const lacks = (cls.needs || []).filter((k) => !have.has(k));
  const askedKind = !plain(v.playbook);
  return (
    <>
      <Head head={st.editing ? "editing" : "waits for a person who may release"} />
      <p ref={top} className="drafted m-0 rounded-control bg-accent/10 px-control-x py-gap text-small text-text" data-drafted="">
        {`Drafted by ${dr.name || dr.by} at ${clockOrDay(dr.at)} from the request, the repository and your rules. Nobody picks these by hand: a person who may release confirms them or edits them, and then they bind.`}
      </p>
      {/* the playbook: how it runs; another playbook edits the draft */}
      <Frow label="Playbook" value={v.playbook} hint={changed("playbook", `proposed from ${dr.playbook_from}`)} field="playbook" rule={r.playbook}
        extra={<div className="mt-gap" data-books=""><Segmented label="Playbook" options={f.playbooks.map((b) => [b.name, b.name, b.when] as const)}
          value={v.playbook} disabled={!may} onPick={(x) => set("playbook", x, true)} /></div>} />
      {/* the class, by name, with how it starts and merges */}
      <Frow label="Class" value={ipClassName(cls)} hint={`${classSays(cls)}, ${changed("class", `proposed from ${dr.class_from}`)}`} field="class"
        rule={{ file: "classes.yml", key: `classes.${cls.key}` }}
        extra={st.editing ? <div className="mt-gap" data-class-pick=""><NativeSelect aria-label="Class" value={v.class}
          options={f.classes.map((c) => [c.key, ipClassName(c)] as const)} onChange={(e) => set("class", e.target.value)} /></div> : null} />
      {/* the kind: plain from the playbook, else asked */}
      <Frow label="Kind" value={askedKind ? null : kindNow} hint={askedKind ? undefined : "from the playbook"} field="kind" rule={r.kind}
        extra={<>
          {askedKind ? <span className={BLOCK}><Said text={`Asked, because a ${v.playbook} can be any kind. ${KIND_Q} The Planner proposes ${dr.kind}: ${dr.kind_from}.`} /></span> : null}
          <div className="mt-gap" data-kinds=""><Segmented label="Kind" options={f.kinds.map((k) => [k, k] as const)} value={kindNow}
            disabled={!askedKind || !may} onPick={(x) => set("kind", x)} /></div>
          <span className={BLOCK}>Kind is what this counts as in Reports.</span>
        </>} />
      {/* the consent: files, credentials, the other lines */}
      <Frow label="Files it may change" value={null} field="scope" rule={r.scope} extra={
        <div className="chips-edit mt-gap grid gap-gap">
          <span className="chips flex min-w-0 flex-wrap gap-inline" data-scope="">
            {v.scope.map((p) => <Chip key={p} data-path={p} removeLabel={`Remove ${p}`}
              onRemove={st.editing ? () => set("scope", v.scope.filter((x) => x !== p)) : undefined}>{p}</Chip>)}
          </span>
          {st.editing ? (
            <Row>
              <Input aria-label="A path it may change" placeholder="acme/shop:src/orders/*" className="font-code wide:max-w-panel" value={st.add}
                onChange={(e) => keep({ ...st, add: e.target.value })}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addPath(); } }} />
              <Button data-add-path="" onClick={addPath}>Add a path</Button>
            </Row>
          ) : null}
        </div>} />
      <Frow label="Credentials" value={st.editing ? null : v.keys.length ? v.keys.join(", ") : "None."} field="keys" rule={r.keys}
        hint={st.editing ? "" : `Your rules name ${known.length}; this work needs ${v.keys.length ? `${v.keys.length} of them` : "none of them"}.`}
        extra={st.editing ? (known.length ? (
          <div className="opts mt-gap flex flex-wrap gap-x-stack gap-y-inline" data-keys="">
            {known.map((k) => <Checkbox key={k} label={<span className="mono font-code text-code">{k}</span>} checked={v.keys.includes(k)}
              onChange={(e) => set("keys", e.target.checked ? [...v.keys, k] : v.keys.filter((x) => x !== k))} />)}
          </div>
        ) : <span className={HINT}>keys.yml names no key, so this work uses none.</span>) : null} />
      <Frow label="Spend" value={spend ? spend[1] : "not bound"} hint={`${spend ? "as the consent says it; " : ""}${typ}`} extra={spendRows(d, !!spend)} field="spend" />
      {v.lines.filter(([k]) => k !== "spend").map(([k, b]) => <Frow key={k} label={k[0].toUpperCase() + k.slice(1)} value={b} field={k} rule={r.consent} />)}
      {dr.done ? <Frow label="Done when" value={dr.done} field="done" rule={r.done} /> : null}
      {lacks.length ? <Status tone="bad" data-lacks="">{`Class ${cls.key} needs ${andList(lacks)} lines in its consent, and these values lack them.`}</Status> : null}
      {/* Confirm and release, with its question; Edit. Switched off, naming who may, for one who may not release. */}
      {!may ? (
        <Row data-form-acts="">
          <MayNot label="Confirm and release" right="release" what="confirm it" tone="primary" />
          <MayNot label="Edit" right="release" what="edit it" />
        </Row>
      ) : (
        <Row data-form-acts="">
          <Confirm label="Confirm and release" tone="primary" yes="Confirm and release" title="Confirm and release"
            question={`Confirm the draft as ${d.key}'s consent and say release? Both are recorded on the ledger as you, and work starts within it on Mandately's next pass.`}
            open={asking} onOpenChange={(o) => { setAsking(o); if (o) confirm.reset(); }} onYes={() => confirm.mutate()} busy={confirm.isPending}
            buttonHooks={{ "data-confirm": "" }} askHooks={{ "data-confirm-q": "" }} />
          <Button data-edit="" aria-pressed={st.editing} onClick={() => keep({ ...st, editing: !st.editing })}>{st.editing ? "Done editing" : "Edit"}</Button>
        </Row>
      )}
      {confirm.isError ? <Status tone="bad" data-confirm-error=""><Said text={confirm.error.message} /></Status> : null}
      {may ? <p className={HINT}>{`Your confirmation is recorded on the ledger as you. ${START[i.start || ""] ? `${START[i.start || ""]}.` : ""}`}</p> : null}
      <IpRule r={r.release} />
    </>
  );
}

