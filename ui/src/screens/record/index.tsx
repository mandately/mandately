// Record (STK-3732; the canvas's AppRecord): the ledger and the evidence it gives an auditor, in six sections, each its
// own address (/record/ledger, Ledger at /record) and its own read (STK-5473: /api/record, /api/record-<tab>, cli/record.py
// `TABS`), with its shaped skeleton. Ledger: the chain's last links, then the browser, found by an issue's key, a rule or
// a person and paged 50 rows at a time, newest first, on the kit's paged list (the find and the page in the address). Export: the signed export (A's
// useRecordExport, POST /api/record), off until the stack has its signing key and for anyone but the owner, each saying
// why, and the exports made before. Retention: the days each kind is kept, and tonight's removals. Keys: each key by
// name only. Training: each person's record. Standards: standards.yml's rows as its loader reads them, read-only.
// keys.yml and lifecycle.yml's retention are edited in place (STK-4073), the owner's alone. Every row names the rule
// that decides it, with its file. Today's record.js is the spec.
// STK-4500: the chain's check as of the watch's last pass, the erasures and what the watch redacted (Ledger); `mand
// verify` named for the auditor (Export); Remove now and Scan now, Run now on the schedule's job (`RunNow`, the kit's
// Word, POST /api/jobs/<name>/run); the last leak scan (Keys); and Add a record (Training, POST /api/record/training,
// the Word too), each for a person who holds `release`.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { arrowTo, Button, Field, Input, Segmented } from "@/kit/controls";
import { BarList } from "@/kit/figures";
import { NameFirst } from "@/kit/name-first";
import { useRecordExport } from "@/kit/links-out";
import { Again, Page, type Kept } from "@/kit/page";
import { PagedList, usePage } from "@/kit/paged";
import { AsOf, Badge, Card, Hint, IssueRef, Label, NotRead, Row, type Rule, RuleRef, Said, Status, Table } from "@/kit/parts";
import { Part, SectionLinks } from "@/kit/section";
import { FactsSkeleton, RowsSkeleton, TilesSkeleton } from "@/kit/shapes";
import { ReadOnlySays, Who } from "@/kit/people";
import { Setting, type Where } from "@/kit/setting";
import { JobWord, Word } from "@/kit/word";
import { api, SignedOut } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useKept } from "@/lib/kept";
import { useRead } from "@/lib/reads";
import { useRights } from "@/lib/rights";
import { useSearchParam } from "@/lib/search";
import { useTeam } from "@/lib/session";
import { clockOf, dayOf, pluralOf, whenShort } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Kind = { kind: string; title: string; noun: string; rule: Rule };
type Key = { name: string; state: string; due?: string | null; held_by: string[]; from?: string; rule: Rule; state_rule: Rule };
type Move = { seq: number; at: string; kind: string; row: string; key: string; from?: string | null; to: string; rule?: string | null;
  verdict: string; by: string; by_kind: string; by_id?: string | null; hash: string };
// One read's shape for every tab: each tab's read holds its own part of it (cli/record.py `api_record`), the ledger's
// its page of the browser too (`rows`, `total`, `q`).
type Rec = Kept & {
  chain: { seq: number; hash: string; kind: string; key: string; to: string }[]; ledger: { rows: number; transitions: number };
  rows: Move[]; total: number; q?: string | null;
  signer?: string | null; owner: boolean;
  exports: { file?: string; at: string; by: string; rows?: number; transitions?: number; signer?: string | null }[];
  retention: { kinds: { kind: string; days: number; closed: number; going: number; rule: Rule }[]; total: number;
    removals: { row: string; kind: string; closed: string; days: number }[]; job: boolean; at: string; rule: Rule; job_rule: Rule; erasure_rule: Rule };
  kinds: Kind[]; keys: { problem?: string | null; keys: Key[] };
  training: { records: { id: string; by: string; topic?: string; state: string; valid_until?: string | null; rule: Rule }[]; none: { id: string; by: string }[]; incomplete: number };
  standards?: { has: boolean; problem?: string | null; from?: string; rows: { standard: string; name: string; id: string; title: string; gap?: boolean;
    met_by: { file: string; keys: string[] }[]; to_check?: boolean; pack?: string; rule: Rule }[] };
  rules: Record<string, Rule>; settings?: Record<string, Where>;
  redacted: { total: number; by: [string, string, number][] };
  erasures: { total: number; rows: { row: string; at: string; entries: number; rule: Rule }[] };
  checked: { chain: Check | null; leaks: Scan | null }; jobs: Record<"retention" | "leaks", Job | null>;
};
type Check = { at?: string; holds: boolean; since?: number; upto?: number; checked?: number; erased?: number | null; broke?: number; why?: string };
type Scan = { at: string; files: number; again?: boolean; count: number; found: [string, string, number, string][] };
type Job = { name: string; title: string; asked?: { by: string; at: string } | null; rule: Rule;
  last?: { state: string; started: string; finished?: string | null } | null };

const TABS = [["ledger", "Ledger"], ["export", "Export"], ["retention", "Retention"], ["keys", "Keys"], ["training", "Training"], ["standards", "Standards"]] as const;
type Tab = (typeof TABS)[number][0];
const routeOf = (t: Tab) => (t === "ledger" ? "/api/record" : `/api/record-${t}`);
// each tab's skeleton, the shape of what lands in its place
const SHAPES: Record<Tab, React.ReactNode> = { ledger: <FactsSkeleton n={4} />, export: <FactsSkeleton n={4} />,
  retention: <Card><RowsSkeleton n={5} /></Card>, keys: <Card><RowsSkeleton n={4} /></Card>, training: <Card><RowsSkeleton /></Card>,
  standards: <TilesSkeleton n={4} /> };
const FINDS = [["key", "Issue"], ["rule", "Rule"], ["person", "Person"]] as const;
const KEY_STATE: Record<string, [string, string]> = { current: ["ok", "current"], due: ["warn", "due"], held: ["", "not rotated here"], retired: ["", "retired"] };
const LEAD = "Every unit of work and every decision on it, hash-chained. Export it signed for an auditor, check it, and keep it as long as your rules say.";

const day = (iso?: string | null) => (iso ? dayOf(iso, { year: "numeric", timeZone: iso.length === 10 ? "UTC" : undefined }) : "");
const When = ({ iso }: { iso: string }) => <span className="rc-time whitespace-nowrap" data-time="">{whenShort(iso)}</span>;
const short = (iso: string) => dayOf(iso, { month: "short", year: "numeric", timeZone: "UTC" });
const keyOf = (file: string, key: string[]) => JSON.stringify([file, ...key]);

export default function Record({ view }: ScreenProps) {
  const tab = ((view.split(":")[2] || "ledger") as Tab);
  const team = useTeam();
  const read = useRead<Rec>(routeOf(tab), {}, team);
  const reread = React.useCallback(() => void read.refetch(), [read]);
  return (
    <Page kicker="Record" title="Record" lead={LEAD}
      actions={team ? <>{read.data?.as_of ? <AsOf iso={read.data.as_of} /> : null}<Again hook="record-read" /></> : undefined}>
      {team ? <SectionLinks label="The ledger and its evidence" current={`/record/${tab}`}
        links={TABS.map(([t, label]) => ({ to: `/record/${t}`, label, hooks: { "data-tab": t } }))} /> : null}
      <div className="record grid min-w-0 gap-card" data-record-tab={tab}>
        {!team ? <NotRead card run="mand export" /> : (
          <Part name={tab} read={read} shape={SHAPES[tab]}>
            {(d) => tab === "ledger" ? <Ledger d={d} /> : tab === "export" ? <Export d={d} />
              : tab === "retention" ? <><Retention d={d} reread={reread} /><Kinds d={d} /></>
              : tab === "keys" ? <Keys d={d} reread={reread} /> : tab === "training" ? <Training d={d} reread={reread} /> : <Standards d={d} />}
          </Part>
        )}
      </div>
    </Page>
  );
}

// --- Ledger: the chain, then the browser ---------------------------------------------------------------------------
function Ledger({ d }: { d: Rec }) {
  const [by, setBy] = useSearchParam("by");
  const [q, setQ] = useSearchParam("q");
  const [at, setAt] = usePage();
  const [typed, setTyped] = React.useState(q || "");
  const [findBy, setFindBy] = React.useState(by || "key");
  const query: Record<string, string> = { ...(q?.trim() ? { by: by || "key", q: q.trim() } : {}), ...(at > 1 ? { page: String(at) } : {}) };
  // the find and the page read the ledger's own read again over them, keeping the page drawn under "Updating"
  const read = useRead<Rec>("/api/record", query, true, true);
  const find = (b: string, t: string) => { setBy(b === "key" ? null : b); setQ(t.trim() || null); setAt(1); };
  return (
    <>
      <Card className="rc-card" data-chain="" aria-label="The chain">
        <h2 className="h3 m-0 text-subheading">The chain</h2>
        {d.chain.length ? (
          <ol className="rc-chain m-0 grid gap-inline pl-card">{d.chain.map((l) => (
            <li key={l.seq} data-link={String(l.seq)} className="min-w-0"><code className="rc-hash font-code text-code [overflow-wrap:anywhere]">{l.hash}</code>
              <Hint as="span">{` ${l.kind} ${l.key} ${l.to}`}</Hint></li>
          ))}</ol>
        ) : <Hint data-chain-empty="">No row yet. The ledger fills from the watch's first pass.</Hint>}
        <Hint>Each row carries the hash of the one before it; a changed row breaks every link after it.</Hint>
        <Row><RuleRef rule={d.rules.chain} /><Hint as="span" data-holds="">{`${pluralOf(d.ledger.rows, "row", "rows")} and ${pluralOf(d.ledger.transitions, "transition", "transitions")}`}</Hint></Row>
      </Card>
      <Checked d={d} />
      <section className="rc-browse grid min-w-0 gap-stack" aria-label="The ledger">
        <Row className="rc-find">
          <Segmented label="Find by" value={findBy} options={FINDS} onPick={setFindBy} />
          <Input type="search" className="rc-q w-auto grow" data-record-q="" aria-label="Find an issue, a rule or a person"
            placeholder={{ key: "WX-12", rule: "classes.yml", person: "A name or an email" }[findBy]} value={typed}
            onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") find(findBy, typed); }} />
          <Button data-record-find="" onClick={() => find(findBy, typed)}>Find</Button>
          {q?.trim() ? <Button tone="ghost" className="small-btn" data-record-clear="" onClick={() => { setTyped(""); find(findBy, ""); }}>Show all</Button> : null}
        </Row>
        <PagedList read={read} page={at} onPage={setAt} rowKey={(t) => String(t.seq)} label="Each transition, newest first"
          hooks={{ "data-ledger": "" }} empty={<span data-found-none="">{q?.trim() ? `Nothing on the ledger matches ${q.trim()}.` : "The ledger holds no transition yet."}</span>}
          head={<div className={cn(MOVE, "max-wide:hidden border-0 border-b border-solid border-border")}>{["When", "Row", "Move", "Rule", "Verdict", "By", "Hash"].map((h) => <Label key={h} as="span">{h}</Label>)}</div>}
          row={(t) => (
            <div className={MOVE} data-seq={String(t.seq)}>
              <span className="rc-when truncate"><When iso={t.at} /></span>
              {/* a row's id, such as an ask's, has no space in it: it is cut at the cell's end (STK-3997) */}
              <span className="truncate"><Hint as="span" small={false}>{t.kind}</Hint>{" "}{t.kind === "row" ? t.row : <IssueRef issue={t.key} />}</span>
              <span className="rc-move truncate" data-move="">{t.from && t.from !== t.to ? `${t.from} → ${t.to}` : t.to}</span>
              <code className="rc-rule truncate font-code text-code">{t.rule || "-"}</code>
              <span className="truncate">{t.verdict}</span>
              {/* the name alone, never a mark: a mark is taller than the line, and every line of the list is as tall */}
              <span className="truncate" data-by={t.by_id || ""}>{t.by}</span>
              <code className="rc-hash truncate font-code text-code">{t.hash}</code>
            </div>
          )} />
      </section>
    </>
  );
}
// a transition's line: its seven cells across, in two columns on a phone, each cut to its cell so every line is as tall
const MOVE = "grid min-w-0 grid-cols-2 items-center gap-x-gap px-card py-inline text-small "
  + "wide:grid-cols-[var(--spacing-number)_minmax(0,3fr)_minmax(0,2fr)_minmax(0,3fr)_minmax(0,1fr)_minmax(0,2fr)_var(--spacing-number)]";

// --- Export: the signed record ---------------------------------------------------------------------------------------
function Export({ d }: { d: Rec }) {
  const exp = useRecordExport();
  const may = !!(d.signer && d.owner);
  return (
    <>
      <Card className="rc-card" data-rec-export-card="" aria-label="Export">
        <h2 className="h3 m-0 text-subheading">Export</h2>
        {!d.signer ? (
          <>
            <Status tone="warn" data-rec-why="nokey">No signing key yet</Status>
            <Hint><Said text="Your stack signs it once `MANDATELY_EXPORT_KEY` and `MANDATELY_EXPORT_SIGNER` are set in `deploy/.env`." /></Hint>
          </>
        ) : !d.owner ? <Hint data-rec-why="owner">The owner exports it, as people.yml says.</Hint>
          : <Hint data-rec-why="signed">{`Signed as ${d.signer}; holds the chain in the Microsoft Agent Governance Toolkit's format too.`}</Hint>}
        <Row><Button tone="primary" disabled={!may} busy={exp.isPending} data-rec-export="" onClick={() => exp.mutate()}>Export the signed record</Button></Row>
        {exp.isSuccess ? <Status tone="ok" data-record-status="">{`Exported ${exp.data.name || "mandately-record.zip"}. The ledger records that you exported it.`}</Status>
          : exp.isError && !(exp.error instanceof SignedOut) ? <Status tone="bad" data-record-status="">{exp.error.message}</Status>
          : <p className="status m-0" role="status" aria-live="polite" data-record-status="" />}
        <Hint data-rec-files=""><Said text="One zip of 4 files: the ledger, its manifest, the manifest's signature and `agt-audit.json`, the chain in the Microsoft Agent Governance Toolkit's format." /></Hint>
        <Hint data-rec-verify=""><Said text="Check it with `mand verify` on the auditor's machine: an export is checked where the stack is not, against your published key." /></Hint>
        <Row><RuleRef rule={d.rules.export} /></Row>
      </Card>
      <section className="rc-sec grid min-w-0 gap-gap" aria-label="Exported before">
        <Label>Exported before</Label>
        {d.exports.length ? (
          <Table head={["When", "By", "Held", "Signed as"]} caption="The exports made before, newest first">
            {d.exports.map((e) => (
              <tr key={e.file || e.at} data-export={e.file || e.at}>
                <td className="rc-when"><When iso={e.at} /></td><td><Who name={e.by} /></td>
                <td data-th="Held">{`${pluralOf(e.rows || 0, "row", "rows")}, ${pluralOf(e.transitions || 0, "transition", "transitions")}`}</td>
                <td data-th="Signed as">{e.signer || "-"}</td>
              </tr>
            ))}
          </Table>
        ) : <Hint data-exports-none="">No export has been made from this page yet.</Hint>}
        {d.exports.length ? <Row><RuleRef rule={d.rules.exported} /></Row> : null}
      </section>
    </>
  );
}

// --- Retention: days per kind, and tonight's removals ----------------------------------------------------------------
function Retention({ d, reread }: { d: Rec; reread: () => void }) {
  const r = d.retention;
  if (!r.kinds.length) {
    return (
      <Card className="rc-card" data-retention-none="">
        <p className="m-0">Your rules keep every row: lifecycle.yml sets no retention.</p>
        <Hint>A kind with a number of days loses its closed rows that much later, each removal recorded on the chain.</Hint>
        <Row><RuleRef rule={r.rule} /></Row>
      </Card>
    );
  }
  const top = Math.max(...r.kinds.map((k) => k.days), 1);
  const at = r.job ? `Tonight at ${clockOf(r.at)}` : "Now";
  return (
    <Card className="rc-card" data-retention="" aria-label="Retention">
      <h2 className="h3 m-0 text-subheading">Retention</h2>
      <BarList label="Days each kind is kept" className="fp-bars max-w-panel" bars={r.kinds.map((k) => ({
        key: k.kind, label: k.kind, value: `${k.days} d`, share: k.days / top, hooks: { "data-kind": k.kind } }))} />
      <Fold id="rc-kinds" title="Each kind in full" sub="Days kept, closed rows, what goes tonight and the rule, for each kind."
        hooks={{ "data-kinds-fold": "" }}>
        {() => (
          <Table head={["Kind", "Kept", "Closed rows", "Going tonight", "Rule"]} caption="Each kind kept">
            {r.kinds.map((k) => (
              <tr key={k.kind} data-kind-row={k.kind}><td className="strong font-semibold">{k.kind}</td><td data-th="Kept">{`${k.days} d`}</td>
                <td data-th="Closed rows">{String(k.closed)}</td><td data-th="Going tonight">{String(k.going)}</td>
                <td className="rc-rule-c"><RuleRef rule={k.rule} /></td></tr>
            ))}
          </Table>
        )}
      </Fold>
      <Fold id="rc-removals" title="Tonight's removals" sub="The closed rows past their kind's days, which the job removes tonight."
        hooks={{ "data-preview": "" }}>
        {() => (
          <>
            {r.total ? (
              <div className="rc-removals grid min-w-0 gap-gap" data-removals={String(r.total)}>
                <p className="m-0">{`${at}, ${pluralOf(r.total, "closed row goes", "closed rows go")}, each with its transitions; the chain records each removal.`}</p>
                <Table head={["Row", "Kind", "Closed", "Kept"]} caption="Tonight's removals">
                  {r.removals.map((x) => <tr key={x.row} data-removal={x.row}><td className="key font-code text-code">{x.row}</td><td>{x.kind}</td>
                    <td data-th="Closed">{day(x.closed)}</td><td data-th="Kept">{`${x.days} d`}</td></tr>)}
                </Table>
                {r.total > r.removals.length ? <Hint>{`And ${r.total - r.removals.length} more.`}</Hint> : null}
              </div>
            ) : <Hint data-removals="0">{`${at}, nothing goes: no closed row is past its kind's days.`}</Hint>}
            <Row><RuleRef rule={r.job_rule} /></Row>
          </>
        )}
      </Fold>
      <RunNow d={d} verb="retention" label="Remove now" reread={reread}
        does={`The scheduler runs the job once, on its next beat. It removes ${r.total ? `the ${pluralOf(r.total, "closed row", "closed rows")}` : "the closed rows"} past their kind's days then, and records each removal on the chain.`} />
      <Row><RuleRef rule={r.rule} /><RuleRef rule={r.erasure_rule} /></Row>
    </Card>
  );
}

// Why the tab's changes are off, once: no right at all, or a right but not the owner's.
function MaySay({ d }: { d: Rec }) {
  const rights = useRights();
  if (!rights.may(null)) return <ReadOnlySays />;
  return d.owner ? null : <Hint data-rec-owner-only="">The owner changes keys and retention, as people.yml says. Here they read only.</Hint>;
}

// A key's row leaves how the stack makes one of its own keys (`made`) to Files: its value keeps it.
const rotation = (file: string, key: string[]) => (w: Where): Where => (file === "keys.yml" && key[0] === "keys" && w.control && w.control.kind === "row"
  ? { ...w, control: { ...w.control, columns: (w.control.columns || []).filter((c) => c.key !== "made") } } : w);
/** One key as a setting, from the answer the read carries; a key it lacks (a new key's row) asks for its own. */
function RecSet({ d, file, at, title, says }: { d: Rec; file: string; at: string[]; title?: string; says?: (v: unknown) => string }) {
  const version = Object.values(d.settings || {}).find((w) => w.file === file)?.hash;
  return <Setting file={file} at={at} where={d.settings?.[keyOf(file, at)]} version={version} keep={`record ${keyOf(file, at)}`} bare
    title={title} says={says} shape={rotation(file, at)} />;
}
// A row's Change: opens its setting under the row, Close puts it away; the owner's alone. Go to opens it (`data-opens`).
function Change({ d, file, at, name, open, setOpen }: { d: Rec; file: string; at: string[]; name: string; open: Record<string, boolean>;
  setOpen: (f: (o: Record<string, boolean>) => Record<string, boolean>) => void }) {
  const k = keyOf(file, at), on = !!open[k];
  return (
    <Button tone="ghost" className="small-btn rc-ch" startsChange disabled={!d.owner} data-opens={`${file} ${at.join(".")}`} aria-expanded={on}
      aria-label={`${on ? "Close" : "Change"} ${name}`} onClick={() => setOpen((o) => ({ ...o, [k]: !on }))}>{on ? "Close" : "Change"}</Button>
  );
}
const isOpen = (d: Rec, open: Record<string, boolean>, file: string, at: string[]) => !!open[keyOf(file, at)] && d.owner;

// What a kind's days remove, in words.
const removes = (k: Kind, days: unknown) => (days === null || days === undefined ? `Closed ${k.noun} rows are kept forever.`
  : `Closed ${k.noun} rows go ${pluralOf(Number(days), "day", "days")} after they close, each with its transitions. The chain records each removal.`);

// Each kind lifecycle.yml `retention` takes, its days a setting (STK-4073).
function Kinds({ d }: { d: Rec }) {
  const [open, setOpen] = useKept<Record<string, boolean>>("record open", {});
  return (
    <Card className="rc-card" data-retention-fields="" aria-label="Days each kind is kept">
      <MaySay d={d} />
      {/* a setting for each kind, rarely changed: folded at rest (the sweep's rule 4); why it is read only says so above */}
      <Fold id="rc-days" as="h2" title="Days each kind is kept" hooks={{ "data-days-fold": "" }}
        sub="Each number is a setting of lifecycle.yml. A change opens a pull request, and closed rows past the new number go on the first run after it merges.">
        {() => (
          <>
            <ul className="rc-kinds m-0 grid list-none gap-stack p-0">{(d.kinds || []).map((k) => {
              const w = d.settings?.[keyOf("lifecycle.yml", ["retention", k.kind])];
              const days = w ? w.value : null;
              return (
                <li key={k.kind} data-retention-field={k.kind} className="grid min-w-0 gap-inline">
                  <div className="rc-key-h flex flex-wrap items-center justify-between gap-gap"><span className="strong font-semibold">{k.title}</span>
                    <span className="rc-key-s inline-flex flex-wrap items-center gap-gap">
                      <span className="rc-days" data-days={days === null || days === undefined ? "" : String(days)}>{days === null || days === undefined ? "Kept forever" : pluralOf(Number(days), "day", "days")}</span>
                      <Change d={d} file="lifecycle.yml" at={["retention", k.kind]} name={k.title} open={open} setOpen={setOpen} />
                    </span></div>
                  <Hint data-removes="">{removes(k, days)}</Hint>
                  <Row className="rc-key-r"><RuleRef rule={k.rule} /></Row>
                  {isOpen(d, open, "lifecycle.yml", ["retention", k.kind]) ? <div className="rc-setting" data-rec-open={`lifecycle.yml retention.${k.kind}`}>
                    <RecSet d={d} file="lifecycle.yml" at={["retention", k.kind]} says={(v) => removes(k, v)} /></div> : null}
                </li>
              );
            })}</ul>
            <Row><RuleRef rule={d.retention.rule} /></Row>
          </>
        )}
      </Fold>
    </Card>
  );
}

// --- Keys: names only ------------------------------------------------------------------------------------------------
function Keys({ d, reread }: { d: Rec; reread: () => void }) {
  const k = d.keys;
  const [open, setOpen] = useKept<Record<string, boolean>>("record open", {});
  const state = (x: Key) => {
    const [tone, said] = KEY_STATE[x.state] || ["", x.state];
    const due = x.due && x.state !== "held" ? `${x.state === "due" ? "due since" : x.state === "retired" ? "was due" : "due"} ${short(x.due)}` : "";
    return <Badge tone={tone === "ok" ? "ok" : tone === "warn" ? "warn" : "neutral"} className="rc-badge" data-key-state={x.state}>{due && x.state !== "current" ? due : due ? `current, ${due}` : said}</Badge>;
  };
  const holders = (x: Key) => [x.held_by.length ? `Held by ${x.held_by.join(", ")}` : "", x.from || ""].filter(Boolean).join(" · ");
  const scan = d.settings?.[keyOf("keys.yml", ["scan"])]?.value;
  return (
    <>
      <Card className="rc-card" data-keys="" aria-label="Keys">
        <h2 className="h3 m-0 text-subheading">Keys</h2>
        {k.problem ? <Status tone="bad" data-keys-problem="">{k.problem}</Status> : null}
        <MaySay d={d} />
        {k.keys.length ? (
          <ul className="rc-keys m-0 grid list-none gap-stack p-0" aria-label="Each key, by name">{k.keys.map((x) => (
            <li key={x.name} data-key={x.name} className="grid min-w-0 gap-inline">
              <div className="rc-key-h flex flex-wrap items-center justify-between gap-gap"><code className="rc-key-n font-code text-code [overflow-wrap:anywhere]">{x.name}</code>
                <span className="rc-key-s inline-flex flex-wrap items-center gap-gap">{state(x)}
                  {x.state === "retired" ? null : <Change d={d} file="keys.yml" at={["keys", x.name]} name={x.name} open={open} setOpen={setOpen} />}</span></div>
              {holders(x) ? <Hint data-key-holders="">{holders(x)}</Hint> : null}
              <Row className="rc-key-r"><RuleRef rule={x.rule} />
                {x.state_rule.file === x.rule.file && x.state_rule.key.startsWith(`${x.rule.key}.`) ? null : <RuleRef rule={x.state_rule} />}</Row>
              {x.state !== "retired" && isOpen(d, open, "keys.yml", ["keys", x.name])
                ? <div className="rc-setting" data-rec-open={`keys.yml keys.${x.name}`}><RecSet d={d} file="keys.yml" at={["keys", x.name]} title={`Key ${x.name}`} /></div> : null}
            </li>
          ))}</ul>
        ) : <Hint>Your rules name no key yet.</Hint>}
        <NewKey d={d} />
        <Hint>Names only, never a value. Rotating a key stays a person's: once it is done, change its last rotated day here.</Hint>
        <Row><RuleRef rule={d.rules.keys} /></Row>
      </Card>
      <Card className="rc-card" data-scan="" aria-label="Where leaks are looked for">
        <h2 className="h3 m-0 text-subheading">Where leaks are looked for</h2>
        <Hint><Said text="`mand leaks` reads these files and folders for a credential, such as your agents' transcripts, and names each one it finds by its place, never its value." /></Hint>
        {d.owner ? <RecSet d={d} file="keys.yml" at={["scan"]} title="Files and folders" />
          : Array.isArray(scan) && scan.length ? <p className="mono m-0 font-code text-code" data-scan-paths="">{(scan as string[]).join(", ")}</p>
          : <Hint data-scan-paths=""><Said text="None yet: `mand leaks` reads nothing until keys.yml names a path." /></Hint>}
        <Row><RuleRef rule={{ file: "keys.yml", key: "scan" }} /></Row>
      </Card>
      <LastScan d={d} reread={reread} />
    </>
  );
}

// A new key: its name first, then the setting on that new key, which opens as a pull request.
function NewKey({ d }: { d: Rec }) {
  const [adding, setAdding] = useKept<string | null>("record adding", null);
  if (adding === null) return <Row><Button startsChange disabled={!d.owner} data-rec-add="key" onClick={() => setAdding(() => "")}>Add a key</Button></Row>;
  return (
    // the name on its own line, the whole of it in view, its buttons under it (STK-4217)
    <NameFirst id="rec-new-key" label="The new key's name" placeholder="OPENROUTER_API_KEY" name={adding} className="rc-setting"
      inputClass="mono rc-new-in font-code text-code" extra={<Hint>The setting's name that holds it, never its value.</Hint>}
      onName={(n) => setAdding(() => n)} onCancel={() => setAdding(() => null)}
      taken={(n) => (d.keys.keys.some((x) => x.name === n && x.state !== "retired") ? `keys.yml names ${n} already: Change on its row changes it.` : null)}
      hooks={{ card: { "data-rec-new": "key" }, name: { "data-rec-name": "" }, cancel: { "data-rec-cancel": "" }, taken: { "data-rec-taken": "" } }}>
      {(n) => <RecSet d={d} file="keys.yml" at={["keys", n]} title={`Key ${n}`} />}
    </NameFirst>
  );
}

// --- Training: per person ------------------------------------------------------------------------------------------------
function Training({ d, reread }: { d: Rec; reread: () => void }) {
  const t = d.training;
  const line = (r: Rec["training"]["records"][number]) => `${r.topic || "training"} · ${r.state === "due" ? `due since ${day(r.valid_until)}` : r.valid_until ? `current until ${day(r.valid_until)}` : "current"}`;
  return (
    <Card className="rc-card" data-training="" aria-label="Training records">
      <h2 className="h3 m-0 text-subheading">Training records</h2>
      {t.records.length ? <ul className="rc-people m-0 grid list-none gap-gap p-0">{t.records.map((r) => (
        <li key={r.id} data-training-row={r.id} data-state={r.state} className="grid gap-px"><Who name={r.by} sub={line(r)} /><RuleRef rule={r.rule} /></li>
      ))}</ul> : <Hint data-training-none=""><Said text="No training is recorded yet. Add one below, or with `mand training` in a terminal, with its evidence and the day it is valid until." /></Hint>}
      {t.none.length ? (
        <div className="rc-sec grid gap-gap" data-no-record="">
          <Label>No record yet</Label>
          <ul className="rc-people m-0 grid list-none gap-gap p-0">{t.none.map((p) => <li key={p.id} data-no-record-row={p.id}><Who name={p.by} sub="no training recorded" /></li>)}</ul>
          <Row><RuleRef rule={d.rules.named} /></Row>
        </div>
      ) : null}
      {t.incomplete ? <Hint data-incomplete="">{`${pluralOf(t.incomplete, "record names", "records name")} no person or no readable day, so ${t.incomplete === 1 ? "it is" : "they are"} left out.`}</Hint> : null}
      <Row><RuleRef rule={d.rules.training} /></Row>
      <AddTraining d={d} reread={reread} />
    </Card>
  );
}

// --- What the terminal reads, as the watch and the commands keep it (STK-4492, STK-4500) ---------------------------
// The chain's check as of the watch's last pass, never a check in the request: holds, or its first break and why; the
// entries retention erased with their records; and what the watch redacted over its passes, by kind and field.
function Checked({ d }: { d: Rec }) {
  const c = d.checked.chain, red = d.redacted, gone = d.erasures;
  return (
    <Card className="rc-card" data-chain-check={c ? (c.holds ? "holds" : "breaks") : "none"} aria-label="The chain's check">
      <h2 className="h3 m-0 text-subheading">The chain's check</h2>
      {!c ? <Hint data-check-none="">No check yet. The watch checks the chain on each pass, from the last link it held.</Hint>
        : c.holds ? <Status tone="ok" data-check-holds="">The chain holds</Status>
        : <Status tone="bad" data-check-breaks={String(c.broke ?? "")}>{`The chain breaks at seq ${c.broke}`}</Status>}
      {c && !c.holds && c.why ? <Hint data-check-why=""><Said text={`${c.why}. It stands until it is explained.`} /></Hint> : null}
      {c ? <Hint data-check-at="">{`As of the watch's pass at ${whenShort(c.at || "")}: checked from seq ${c.since ?? 0} to seq ${c.upto ?? 0}, ${pluralOf(c.checked ?? 0, "entry", "entries")} on that pass.`}</Hint> : null}
      {c && typeof c.erased === "number" ? <Hint data-erased={String(c.erased)}>{c.erased
        ? `${pluralOf(c.erased, "entry was", "entries were")} erased by retention, each leaving its link, so the chain still holds over ${c.erased === 1 ? "it" : "them"}.`
        : "Retention has erased no entry yet."}</Hint> : null}
      {gone.total ? (
        <Table head={["Erased", "Row", "Entries", "Rule"]} caption="The erasure records, newest first" data-erasures={String(gone.total)}>
          {gone.rows.map((e) => (
            <tr key={`${e.row} ${e.at}`} data-erasure={e.row}><td className="rc-when"><When iso={e.at} /></td>
              <td><span className="[overflow-wrap:anywhere]">{e.row}</span></td><td data-th="Entries">{String(e.entries)}</td>
              <td><RuleRef rule={e.rule} /></td></tr>
          ))}
        </Table>
      ) : null}
      {gone.total > gone.rows.length ? <Hint>{`And ${gone.total - gone.rows.length} more.`}</Hint> : null}
      <Row><RuleRef rule={d.rules.check} /><RuleRef rule={d.rules.chain} /></Row>
      <div className="rc-sec grid min-w-0 gap-gap" data-redacted={String(red.total)}>
        <Label>Removed before recording</Label>
        {red.total ? (
          <Table head={["Kind", "Field", "Times"]} caption="What the watch removed before recording it, by kind and field">
            {red.by.map(([kind, field, n]) => (
              <tr key={`${kind} ${field}`} data-redaction={`${kind} ${field}`}><td><code className="font-code text-code">{kind}</code></td>
                <td><code className="font-code text-code [overflow-wrap:anywhere]">{field || "-"}</code></td><td data-th="Times">{String(n)}</td></tr>
            ))}
          </Table>
        ) : <Hint data-redacted-none="">The watch has found no credential in what it read.</Hint>}
        <Hint>The watch takes each credential out of what it reads before it records it, and keeps its kind and field, never its value. A rules change that holds a credential's shape is refused the same way, naming its kind.</Hint>
        <Row><RuleRef rule={d.rules.redacted} /><RuleRef rule={d.rules.shapes} /></Row>
      </div>
    </Card>
  );
}

// Run now on the schedule's job that runs a command (Remove now, Scan now): the kit's Word over POST /api/jobs/<name>/run
// (core.queue `ask`, STK-4491), for a person who holds `release`; the Run now that waits and the job's last run below it.
const RUN_STATE: Record<string, string> = { done: "done", failed: "failed", empty: "had nothing to do", unfinished: "started and has not finished" };
function RunNow({ d, verb, label, does, reread }: { d: Rec; verb: "retention" | "leaks"; label: string; does: string; reread: () => void }) {
  const job = d.jobs[verb];
  const cmd = verb === "retention" ? "mand retention --apply" : "mand leaks";
  if (!job) return <Hint data-run-none={verb}><Said text={`No job of your schedule runs \`${cmd}\`, so it runs from a terminal only.`} /></Hint>;
  return (
    <JobWord job={job.name} className="rc-run" hook={{ "data-run-job": job.name }} word="run now" label={label} target={job.title} does={does}
      said={job.asked?.at || null} keep={`record run ${job.name}`} after="The scheduler runs it on its next beat." onSaid={reread}
      asked={job.asked && `${job.asked.by} asked it at ${clockOf(job.asked.at)}. The scheduler runs it once, on its next beat.`}
      rules={<Row><RuleRef rule={job.rule} /></Row>}>
      {job.last ? <Hint data-run-last={job.last.state}>{`Its last run ${RUN_STATE[job.last.state] || job.last.state}, started ${whenShort(job.last.started)}.`}</Hint>
        : <Hint data-run-last="">It has not run here yet.</Hint>}
    </JobWord>
  );
}

// The last leak scan, as `mand leaks` kept it: when, the files it read, each finding by kind and place, never a value.
function LastScan({ d, reread }: { d: Rec; reread: () => void }) {
  const s = d.checked.leaks;
  return (
    <Card className="rc-card" data-last-scan={s ? String(s.count) : "none"} aria-label="The last leak check">
      <h2 className="h3 m-0 text-subheading">The last leak check</h2>
      {!s ? <Hint data-scan-none=""><Said text="No check yet. Each run of `mand leaks` is kept here: when, what it read and what it found." /></Hint> : (
        <>
          <p className="m-0" data-scan-said="">{s.count
            ? `${pluralOf(s.count, "credential", "credentials")} found in ${pluralOf(s.files, "file", "files")} read ${whenShort(s.at)}. Rotate each one, then remove it from the file.`
            : `No credential found in ${pluralOf(s.files, "file", "files")} read ${whenShort(s.at)}.`}</p>
          {s.found.length ? (
            <Table head={["Kind", "File", "Line", "Field"]} caption="What the last check found, by kind and place">
              {s.found.map(([kind, file, line, field]) => (
                <tr key={`${file} ${line} ${field} ${kind}`} data-finding={kind}><td><code className="font-code text-code">{kind}</code></td>
                  <td><code className="font-code text-code [overflow-wrap:anywhere]">{file}</code></td><td data-th="Line">{String(line)}</td>
                  <td><code className="font-code text-code [overflow-wrap:anywhere]">{field || "-"}</code></td></tr>
              ))}
            </Table>
          ) : null}
          {s.count > s.found.length ? <Hint>{`And ${s.count - s.found.length} more.`}</Hint> : null}
          <Hint>Each finding is named by its kind and place, never its value. The next check names only what is new.</Hint>
        </>
      )}
      <RunNow d={d} verb="leaks" label="Scan now" reread={reread}
        does="It reads what was added to the files and folders above since the last check, and names each credential it finds by its place." />
      <Row><RuleRef rule={d.rules.leaks} /><RuleRef rule={d.rules.scan} /></Row>
    </Card>
  );
}

// Add a record: one person's training as `mand training` records it, written as the person who adds it (the kit's Word
// over POST /api/record/training), for a person who holds `release`; the record shows at once.
type Draft = { person: string; topic: string; evidence: string; on: string; until: string };
const NO_DRAFT: Draft = { person: "", topic: "", evidence: "", on: "", until: "" };
function AddTraining({ d, reread }: { d: Rec; reread: () => void }) {
  const [f, setF] = useKept<Draft>("record training", NO_DRAFT);
  const [n, setN] = React.useState(0);
  const [said, setSaid] = React.useState("");
  const put = (k: keyof Draft) => (e: React.ChangeEvent<HTMLInputElement>) => { const v = e.target.value; setF((was) => ({ ...was, [k]: v })); };
  const target = [f.person.trim() || "a person", f.topic.trim() || "a topic"].join(", ");
  return (
    <section className="rc-sec grid min-w-0 gap-gap" data-add-training="" aria-label="Add a record">
      <Label>Add a record</Label>
      <div className="rc-train grid min-w-0 grid-cols-1 gap-gap wide:grid-cols-2">
        <Field label="Who was trained" hint="A name, an email or a people.yml id"><Input data-train="person" value={f.person} onChange={put("person")} /></Field>
        <Field label="Topic"><Input data-train="topic" placeholder="AI literacy" value={f.topic} onChange={put("topic")} /></Field>
        <Field label="Where the proof is" hint="A certificate's number or a document's path, never a secret"><Input data-train="evidence" value={f.evidence} onChange={put("evidence")} /></Field>
        <Field label="Done on" hint="Today, where it is empty"><Input type="date" data-train="on" value={f.on} onChange={put("on")} /></Field>
        <Field label="Valid until" hint="It stays current, where it is empty"><Input type="date" data-train="until" value={f.until} onChange={put("until")} /></Field>
      </div>
      <Word key={n} word="training" label="Add the record" target={target} right="release" keep={`record training ${n}`}
        does="It is written on the ledger as you, and closes the record of the same person and topic it replaces."
        after="It is on the ledger now, as you."
        say={() => api("/api/record/training", { person: f.person, topic: f.topic, evidence: f.evidence, on: f.on || null, valid_until: f.until || null })}
        onSaid={(r) => { setSaid(String((r as { says?: string }).says || "")); setF(() => NO_DRAFT); setN((x) => x + 1); reread(); }} />
      {said ? <Status tone="ok" data-training-said="">{said}</Status> : null}
      <Hint><Said text="The same record as `mand training` writes. The latest record of a person and topic counts." /></Hint>
      <Row><RuleRef rule={d.rules.train} /></Row>
    </section>
  );
}

// --- Standards: standards.yml through its loader, read-only ------------------------------------------------------------
// One standard at a time (the sweep's rule 5): a tile each, with its obligations, how many your rules support, its gaps
// and the rows to check, picks it (`?standard=`, the first standard the plain address); its table shows below.
function Standards({ d }: { d: Rec }) {
  const s = d.standards || { has: false, rows: [] };
  const [picked, setPicked] = useSearchParam("standard");
  const tiles = React.useRef<(HTMLButtonElement | null)[]>([]);
  const groups: { standard: string; name: string; rows: NonNullable<Rec["standards"]>["rows"] }[] = [];
  for (const r of s.rows) {
    const g = groups.find((x) => x.standard === r.standard);
    if (g) g.rows.push(r); else groups.push({ standard: r.standard, name: r.name, rows: [r] });
  }
  if (!s.has) return <Hint data-standards-none="">Your rules have no standards.yml, and this install has no pack's to read.</Hint>;
  if (s.problem) return <Status tone="warn" data-standards-problem="">{s.problem}</Status>;
  const at = Math.max(0, groups.findIndex((g) => g.standard === picked)), g = groups[at];
  const pick = (i: number) => setPicked(i ? groups[i].standard : null);
  const move = (e: React.KeyboardEvent, i: number) => arrowTo(e, i, groups.length, (j) => { tiles.current[j]?.focus(); pick(j); });
  return (
    <div className="rc-std grid min-w-0 gap-card" data-standards-from={s.from}>
      <Hint>Each row says how a rule supports an obligation of a standard, never that your team meets it. Mandately checks the file each time it reads it, and this tab only reads it.</Hint>
      <div role="tablist" aria-label="Standards" className="rc-std-tiles grid min-w-0 grid-cols-1 gap-gap wide:grid-cols-2 roomy:grid-cols-4">
        {groups.map((x, i) => {
          const gaps = x.rows.filter((r) => r.gap).length, check = x.rows.filter((r) => r.to_check).length;
          return (
            <button key={x.standard} ref={(el) => { tiles.current[i] = el; }} type="button" role="tab" aria-selected={i === at}
              tabIndex={i === at ? 0 : -1} data-standard-tile={x.standard} onClick={() => pick(i)} onKeyDown={(e) => move(e, i)}
              className={cn("grid min-w-0 cursor-pointer content-start gap-inline rounded-card border border-solid bg-card p-card text-left font-text text-text",
                i === at ? "on border-accent shadow-[inset_0_0_0_var(--spacing-px)_var(--color-accent)]" : "border-border hovered:border-text")}>
              <span className="font-semibold">{x.name}</span>
              <Hint as="span">{[pluralOf(x.rows.length, "obligation", "obligations"), `${x.rows.length - gaps} supported`,
                pluralOf(gaps, "gap", "gaps"), ...(check ? [`${check} to check`] : [])].join(" · ")}</Hint>
            </button>
          );
        })}
      </div>
      {g ? (
        <section className="rc-sec grid min-w-0 gap-gap" role="tabpanel" data-standard={g.standard} aria-label={g.name}>
          <Table head={["Obligation", "Supported by", "Read from"]} caption={`${g.name}: each obligation`}>
            {g.rows.map((r) => (
              <tr key={r.id} data-standard-row={`${r.standard} ${r.id}`} data-pack={r.pack}>
                <td><span className="strong font-semibold">{r.id}</span>{" "}<span>{r.title}</span>{r.to_check ? <>{" "}<Badge data-to-check="">to check</Badge></> : null}</td>
                <td className="rc-met-c">{r.gap ? <Badge data-gap="">gap</Badge> : r.met_by.map((m) => (
                  <span key={m.file} className="rc-met block" data-met={m.file}><code className="font-code text-code">{m.file}</code>{" "}<span className="mono hint font-code text-label text-muted">{m.keys.join(", ")}</span></span>
                ))}</td>
                <td data-th="Read from"><RuleRef rule={r.rule} /></td>
              </tr>
            ))}
          </Table>
        </section>
      ) : null}
    </div>
  );
}
