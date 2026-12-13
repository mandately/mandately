// Settings > You, Setup check, Upgrade and Files (STK-3735; the canvas's AppSetup and AppSettings' You line), and a rules
// file's own page under Files (file.tsx), on the kit. Setup check: each piece of the setup in mand ready's order, "N of M
// pieces", the first one missing with its fix and Copy, and Run the check as Integrations runs it; then each service of
// mand up with its beat, mand up and mand up --stop to copy, and where the ledger is (STK-4498). Upgrade: what this
// version changes in your ledger and your rules, each file's diff, and the step that applies it on your server. Files:
// every rules file with whose it is, its schema, its versions and its docs page, each opening its own page. You: your
// sessions with sign out, what reaches you and from which rule, and your own settings, theme included, kept on your
// stack for you alone. Every row names its rule and file, each value where it comes from. Today's admin/settings.js is
// the spec: its words and hooks are kept.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ValueFrom, type From } from "@/kit/advanced";
import { Button, Input, linkLook, Segmented, Switch } from "@/kit/controls";
import { Page, ReadScreen } from "@/kit/page";
import { ReadOnlySays } from "@/kit/people";
import { AppLink, FileLink, OutLink, useGo } from "@/kit/link";
import { Badge, Card, Diff, Hint, NotRead, Row, RuleRef, Status, Table, TitledCard, type Rule, type Tone } from "@/kit/parts";
import { Part, sectionsAt } from "@/kit/section";
import { RowsSkeleton } from "@/kit/shapes";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { sessionStore } from "@/lib/session";
import { useRead } from "@/lib/reads";
import { useSearchParam } from "@/lib/search";
import { pieceState, readAt, type Piece } from "@/lib/setup";
import { applyTheme, keepLocalTheme, localTheme, type Theme } from "@/lib/theme";
import { agoInFull, when, whenShort } from "@/lib/words";
import { AREAS, SETTINGS, UNDER_SETTINGS, VIEWS, type ScreenProps } from "@/shell/screens";
import { FilePage } from "./file";

const Sec = ({ label, title, children, ...rest }: { label: string; title?: string; children: React.ReactNode } & { [k: `data-${string}`]: string }) => (
  <section className="fsh-sec grid min-w-0 gap-stack" aria-label={label} {...rest}>
    {title ? <h2 className="m-0 text-subheading">{title}</h2> : null}{children}
  </section>
);

/** A command to copy, drawn as a command, with Copy beside it copying the command alone. */
function CopyCommand({ id, command, label = "Copy" }: { id: string; command: string; label?: string }) {
  const [said, setSaid] = React.useState("");
  return (
    <Row className="set-copy">
      <code className="ic set-cmd font-code text-code [overflow-wrap:anywhere]" data-copy-text={id} data-command="">{command}</code>
      <Button tone="ghost" data-copy={id} onClick={async () => {
        try { await navigator.clipboard.writeText(command); setSaid("Copied."); } catch { setSaid("Copy it from the line beside it."); }
      }}>{label}</Button>
      {said ? <Hint as="span" role="status">{said}</Hint> : null}
    </Row>
  );
}

// --- Setup check -------------------------------------------------------------------------------------------------------
type RunsOn = { on: "daemon" | "runtime"; command: string; runs?: string };
type Service = { key: string; name: string; state: string; says: string; beat: string; at: string | null; since?: string | null;
  address?: string | null; rule: Rule };
type Stack = { services: Service[]; up: number; stopped: string[]; start: string; stop: string; rules: { services: Rule; start: Rule; stop: Rule } };
type Ledger = { store: string | null; file?: string; host?: string; port?: number | null; database?: string | null;
  rows: number | null; transitions: number | null; last: string | null; rule: Rule; from: Rule };
type Check = { reading?: boolean; as_of?: string; at: string | null; where: string; have: number; of: number; says: string;
  first?: Piece | null; unread?: Piece | null; pieces: (Piece & { runs_on?: RunsOn | null })[]; can_run: boolean; problem?: string;
  stack?: Stack; ledger?: Ledger; rules: { order: Rule; kept: Rule } };
const lowerLabel = (label: string) => (/^(mand |Multica|Mandately)/.test(label) ? label : label.charAt(0).toLowerCase() + label.slice(1));

/** Where a piece runs when that is not your stack, with the command that puts it in place there (core/setup_check.py
 *  `RUNS_ON`): the wake hook on the daemon's machine, Mandately's tools through your agents' runtime. */
function RunsOnLine({ r }: { r: RunsOn }) {
  const code = (c: string) => <code className="font-code text-code">{c}</code>;
  return (
    <p className="set-runs m-0 text-small" data-runs-on={r.on}>
      {r.on === "daemon" ? <>It runs on the machine that runs your agents' daemon. There, as the daemon's user, run {code(r.command)}.</>
        : <>Your agents' runtime starts {code(r.runs || "mand mcp")} for each run. To give each agent the server, run {code(r.command)}.</>}
    </p>
  );
}

const SERVICE: Record<string, [Tone, string]> = { up: ["ok", "up"], stopped: ["bad", "stopped"], waiting: ["neutral", "waiting"],
  "not used": ["neutral", "not used"], address: ["neutral", "linked"], "not named": ["warn", "not named"] };

/** Your stack: each service mand up starts, up or stopped by its last beat, and the commands that start and stop it on
 *  the server, since the page is served by the stack it would stop. */
function StackCard({ s }: { s: Stack }) {
  return (
    <TitledCard title="Your stack" className="set-part self-start" data-stack={s.stopped.length ? "stopped" : "up"}>
      <Hint data-stack-count="">{`${s.up} of ${s.services.length} services up, read from the beats your stack keeps.`}</Hint>
      <div className="set-services grid min-w-0">
        {s.services.map((x) => {
          const [tone, said] = SERVICE[x.state] || ["neutral", x.state];
          return (
            <div key={x.key} className="set-service grid min-w-0 gap-inline border-0 border-t border-solid border-border py-stack first:border-t-0 first:pt-0"
              data-service={x.key} data-state={x.state}>
              <p className="m-0"><Badge tone={tone}>{said}</Badge> <span className="strong font-semibold">{x.name}</span>{`: ${x.says}`}</p>
              {x.at && x.beat ? <Hint data-beat="">{`${x.beat} ${agoInFull(x.at)}.`}</Hint> : null}
              {x.address ? <p className="m-0 text-small"><OutLink href={x.address} data-address={x.key}>{`Open ${x.name}`}</OutLink></p> : null}
              <RuleRef rule={x.rule} as="p" />
            </div>
          );
        })}
      </div>
      <p className="m-0" data-stack-commands="">This page is served by your stack, so it starts and stops nothing. On your server, the first starts it and the second stops it, its data kept.</p>
      <CopyCommand id="start" command={s.start} label="Copy the command" />
      <CopyCommand id="stop" command={s.stop} label="Copy the command" />
      <RuleRef rule={s.rules.start} as="p" /><RuleRef rule={s.rules.stop} as="p" />
    </TitledCard>
  );
}

/** Your ledger: where it is and how much it holds, as mand ledger says it, never a password. */
function LedgerCard({ l }: { l: Ledger }) {
  const code = (c: string) => <code className="font-code text-code [overflow-wrap:anywhere]">{c}</code>;
  const n = (k: number) => k.toLocaleString("en-GB");
  return (
    <TitledCard title="Your ledger" className="set-part self-start" data-ledger={l.store || "unnamed"}>
      <p className="m-0" data-ledger-where="">
        {l.store === "postgres" ? <>It is the Postgres ledger on {code(`${l.host}${l.port ? `:${l.port}` : ""}`)}{l.database ? <>, database {code(l.database)}</> : null}.</>
          : l.store === "sqlite" && l.file ? <>It is the SQLite file {code(l.file)}.</>
            : <>Your stack keeps it, and names no place for it here.</>}
      </p>
      <p className="m-0" data-ledger-holds="">
        {l.rows === null || l.transitions === null ? "How much it holds is read with the next read of this screen."
          : `It holds ${n(l.rows)} ${l.rows === 1 ? "row" : "rows"} and ${n(l.transitions)} ${l.transitions === 1 ? "transition" : "transitions"}${l.last ? `, the last recorded ${when(l.last)}` : ""}.`}
      </p>
      <p className="m-0"><AppLink to="/record/ledger" data-open-record="">Open Record</AppLink> to read its rows by kind.</p>
      <RuleRef rule={l.rule} as="p" /><RuleRef rule={l.from} as="p" />
    </TitledCard>
  );
}

function SetupCheck() {
  const go = useGo();
  const client = useQueryClient();
  const run = useMutation({ mutationFn: () => api<Check>("/api/ready", { screen: "setup-check" }),
    onSuccess: (r) => { client.setQueryData(["/api/setup-check", {}], r); void client.invalidateQueries({ queryKey: ["/api/integrations"] }); } });
  return (
    <ReadScreen<Check> route="/api/setup-check" kicker="Settings" title="Setup check"
      lead="Each piece your setup needs, in the order you set it up, with its fix."
      notRead={<Card className="nb-area" data-setup-local=""><NotRead run="mand ready" /></Card>}>
      {(d) => {
        const ran = d.at !== null;
        const tone = !ran ? "" : d.first ? "bad" : d.unread ? "warn" : "ok";
        return (
          <>
            {d.problem ? <Status tone="warn" data-setup-problem="">{d.problem}</Status> : null}
            <Card className={cn("set-head", tone, tone === "bad" ? "border-danger" : tone === "warn" ? "border-warning" : tone === "ok" ? "border-accent" : "")}
              aria-label="The setup check" data-setup={!ran ? "none" : d.first ? "fix" : d.unread ? "unread" : "ok"}>
              <Row className="set-head-r gap-x-stack">
                <p className="strong m-0 font-semibold" data-setup-count="">{ran ? `${d.have} of ${d.of} pieces` : "The setup check has not run yet"}</p>
                <Hint as="span" data-setup-read="">{ran ? `Read ${readAt(d.at!, d.where)}.` : "Run it here, or run mand ready on your server. Each machine that runs it keeps its result here."}</Hint>
                <span className="set-grow grow" />
                {d.can_run ? <Button data-run-check="Run the check" disabled={run.isPending} onClick={() => run.mutate()}>{run.isPending ? "Running the check…" : "Run the check"}</Button>
                  : <span className="not-built inline-flex flex-wrap items-center gap-gap"><Button disabled>Run the check</Button>
                    <Hint as="span">You hold no right in people.yml, so someone who does runs the check.</Hint></span>}
              </Row>
              {d.first ? (
                <div className="set-first grid gap-inline" data-first-missing={d.first.key}>
                  <p className="strong m-0 font-semibold">{`First missing: ${lowerLabel(d.first.label)}.`}</p>
                  {d.first.detail ? <p className="m-0" data-fix-says="">{`${d.first.label}: ${d.first.detail}.`}</p> : null}
                  {d.first.fix ? <p className="set-fix m-0 text-small">{d.first.fix}</p> : null}
                  {d.first.command ? <CopyCommand id={`fix-${d.first.key}`} command={d.first.command} label="Copy the fix" /> : null}
                  <RuleRef rule={d.first.rule} as="p" />
                </div>
              ) : d.unread ? (
                <div className="set-first grid gap-inline" data-first-unread={d.unread.key}>
                  <p className="strong m-0 font-semibold">{d.says}</p>
                  {d.unread.detail ? <p className="m-0" data-fix-says="">{`${d.unread.label}: ${d.unread.detail}.`}</p> : null}
                  {d.unread.fix ? <p className="set-fix m-0 text-small">{d.unread.fix}</p> : null}
                  <RuleRef rule={d.unread.rule} as="p" />
                </div>
              ) : ran ? <Hint data-nothing-missing="">Nothing is missing.</Hint> : null}
            </Card>
            {d.pieces.length ? (
              <Card className="set-pieces gap-0 p-0 wide:p-0" aria-label="Each piece in order">
                {d.pieces.map((p, i) => {
                  const [ptone, said] = pieceState(p.state);
                  const fixing = ["missing", "unread", "note"].includes(p.state);
                  return (
                    <div key={p.key} className="hrow set-piece grid grid-cols-[auto_minmax(0,1fr)] gap-x-stack border-0 border-t border-solid border-border p-card first:border-t-0"
                      data-piece={p.key} data-state={p.state}>
                      <span className="set-n font-semibold text-muted">{String(i + 1)}</span>
                      <div className="set-piece-b grid min-w-0 gap-inline">
                        <p className="m-0"><Badge tone={ptone}>{said}</Badge> <span className="strong font-semibold">{p.label}</span>{p.detail ? `: ${p.detail}.` : "."}</p>
                        {fixing && p.fix ? <p className="set-fix m-0 text-small">{p.fix}</p> : null}
                        {fixing && p.command ? <p className="set-fix m-0"><code className="ic set-cmd font-code text-code" data-command="">{p.command}</code></p> : null}
                        {p.runs_on ? <RunsOnLine r={p.runs_on} /> : null}
                        <Hint>{readAt(p.at, p.where)}</Hint>
                        <RuleRef rule={p.rule} as="p" />
                      </div>
                    </div>
                  );
                })}
              </Card>
            ) : null}
            {d.stack || d.ledger ? (
              <div className="set-grid grid min-w-0 gap-card wide:grid-cols-2">
                {d.stack ? <StackCard s={d.stack} /> : null}
                {d.ledger ? <LedgerCard l={d.ledger} /> : null}
              </div>
            ) : null}
            <div className="set-rules grid gap-inline"><RuleRef rule={d.rules.order} as="p" /><RuleRef rule={d.rules.kept} as="p" /></div>
            <p className="say m-0">Each connection's status, proven by this check, is on{" "}
              <button type="button" className={linkLook("font-text text-body")} data-go="area:integrations"
                onClick={() => go("area:integrations")}>Integrations</button>.</p>
          </>
        );
      }}
    </ReadScreen>
  );
}

// --- Upgrade -----------------------------------------------------------------------------------------------------------
type Upgrade = { reading?: boolean; as_of?: string; version: string; format: string; problem?: string | null; apply: string;
  ledger: { to: number; steps: number; schema: number | null; newer?: boolean; rule: Rule };
  rewrites: { file: string; what: string[]; diff: string[]; rules: Rule[] }[]; notes: { text: string; rule: Rule }[];
  rules: { version: Rule; schema: Rule; format: Rule; apply: Rule } };
function upgradeHead(d: Upgrade) {
  const moves = d.ledger.steps > 0, n = d.rewrites.length;
  const files = n === 1 ? "one rules file" : `${n} rules files`;
  const parts = [moves ? `moves the ledger to schema ${d.ledger.to}` : null, n ? `rewrites ${files}` : null].filter(Boolean);
  return parts.length ? `Mandately ${d.version} runs here. It ${parts.join(" and ")}.` : `Mandately ${d.version} runs here. It changes nothing in your ledger or your rules.`;
}
function UpgradeView() {
  return (
    <ReadScreen<Upgrade> route="/api/upgrade" kicker="Settings" title="Upgrade" everywhere
      lead="What this version of Mandately changes in your ledger and your rules, and how to apply it.">
      {(d) => {
        const l = d.ledger, n = d.rewrites.length;
        const says = l.schema === null ? "Not read yet: this comes from your stack. In a terminal, `mand upgrade` does the same."
          : l.newer ? `Schema ${l.schema}, newer than this version's ${l.to}. Install the newer Mandately.`
            : l.steps ? `Schema ${l.schema} to ${l.to}, in ${l.steps} ${l.steps === 1 ? "step" : "steps"}. A step that changes any entry is undone.`
              : `Schema ${l.schema}, this version's. Nothing to migrate.`;
        return (
          <>
            <ReadOnlySays />
            <Card className="set-head" aria-label="This version">
              <p className="strong m-0 font-semibold" data-upgrade-head="">{upgradeHead(d)}</p>
              <RuleRef rule={d.rules.version} as="p" />
              <Hint>{`It writes ledger schema ${l.to} and reads rules format ${d.format}.`}</Hint>
              <RuleRef rule={d.rules.schema} as="p" /><RuleRef rule={d.rules.format} as="p" />
            </Card>
            {d.problem ? <Status tone="warn" data-upgrade-problem="">{d.problem}</Status> : null}
            <div className="set-grid grid min-w-0 gap-card wide:grid-cols-2">
              <Card className="set-part" aria-label="The ledger" data-upgrade-ledger={l.steps ? "moves" : "same"}>
                <h2 className="m-0 text-subheading">Ledger</h2><p className="m-0" data-ledger-says="">{l.schema === null ? <NotReadText /> : says}</p><RuleRef rule={l.rule} as="p" />
              </Card>
              <Card className="set-part" aria-label="Your rules" data-upgrade-rules={n ? "rewrites" : "same"}>
                <h2 className="m-0 text-subheading">Your rules</h2>
                {n ? null : <p className="m-0" data-rules-says="">Every rules file is in this version's format. Nothing to rewrite.</p>}
                {d.rewrites.map((r) => (
                  <div key={r.file} className="set-file grid min-w-0 gap-inline" data-rewrite={r.file}>
                    <p className="m-0"><code className="font-code text-code">{r.file}</code>{`: ${r.what.join("; ")}.`}</p>
                    <Diff lines={r.diff} />
                    {r.rules.map((x, i) => <RuleRef key={i} rule={x} as="p" />)}
                  </div>
                ))}
              </Card>
            </div>
            {d.notes.length ? (
              <Sec label="What it says without a change" title="What it says without a change" data-upgrade-notes="">
                {d.notes.map((x) => <Card key={x.rule.key} data-note={x.rule.key}><p className="m-0">{x.text}</p><RuleRef rule={x.rule} as="p" /></Card>)}
              </Sec>
            ) : null}
            <Card className="set-apply" aria-label="Apply on your server" data-upgrade-apply="">
              <p className="strong m-0 font-semibold">Apply on your server</p>
              <Hint>Back up your state folder, stop mand watch, then run it. The ledger moves on there. A rules change waits in your folder: open a pull request with it, and your go merges it.</Hint>
              <CopyCommand id="apply" command={d.apply} label="Copy the command" />
              <RuleRef rule={d.rules.apply} as="p" />
            </Card>
          </>
        );
      }}
    </ReadScreen>
  );
}
/** The ledger's line with no stack: the one "not read" sentence, its command as code. */
function NotReadText() {
  return <>Not read yet: this comes from your stack. In a terminal, <code className="font-code text-code">mand upgrade</code> does the same.</>;
}

// --- Files -------------------------------------------------------------------------------------------------------------
export type FileRow = { path: string; title: string; in_folder: boolean; in_pack: boolean; differs: boolean | null; new: boolean; schema?: string | null;
  versions: { count: number; last?: { at: string; author: string } }; screens: { place: string }[]; files_only: number; uncommitted?: boolean | null;
  from: From; docs?: string | null; section: string; capability: string | null };
/** Files' read (/api/files?tab=, cli/settings.py `files`): one section's files, and the sections that hold one. */
export type Files = { reading?: boolean; as_of?: string; sections: string[]; section: string | null; files: FileRow[]; git: boolean; cut?: boolean;
  max?: number; capabilities: Record<string, string>; rules: { list: Rule; schema: Rule; docs: Rule; held: Rule; files_only: Rule } };

/** A place of the menu in words, by the view a field names (`area:company:people`: Settings > Company > People and rights,
 *  the settings menu's areas under Settings, `UNDER_SETTINGS`); a view with no menu item of its own, by the item it is
 *  drawn under (`area:record:keys`, a tab of Record's). */
export function placeOf(place: string): string {
  const v = VIEWS[place];
  const m = v?.menu || (v?.under ? VIEWS[v.under]?.menu : undefined);
  if (!m) return place;
  const parts = [UNDER_SETTINGS.includes(m.area) ? SETTINGS : "", Object.fromEntries(AREAS)[m.area] || m.area, m.label];
  return parts.filter((p, i) => p && p !== parts[i - 1]).join(" > ");
}
export function PlaceLink({ place, hooks }: { place: string; hooks?: { [k: `data-${string}`]: string } }) {
  const go = useGo();
  return <button type="button" className={linkLook("font-text text-small")} {...hooks}
    onClick={() => go(place)}>{placeOf(place)}</button>;
}

function FileListRow({ f }: { f: FileRow }) {
  const whose = f.in_folder ? (f.differs === null ? "your file" : f.differs ? "yours, changed from the default pack" : "yours, the same as the default pack")
    : f.new ? "not set up: Mandately runs without it" : "the default pack's applies";
  const v = f.versions, last = v.last;
  const versions = !v.count || !last ? "no versions yet" : `${v.count} ${v.count === 1 ? "version" : "versions"}, last ${when(last.at)} by ${last.author}`;
  return (
    <div className="hrow set-file-r flex min-w-0 flex-wrap items-start justify-between gap-stack border-0 border-t border-solid border-border p-card first:border-t-0"
      data-file={f.path} data-in-folder={String(f.in_folder)}>
      <div className="set-file-b grid min-w-0 grow gap-inline">
        <p className="m-0"><FileLink path={f.path} docs={false} className="linklike mono font-code text-code" data-open-file={f.path}>{f.path}</FileLink>{" "}
          <Hint as="span">{f.title}</Hint></p>
        <p className="chips m-0 flex flex-wrap gap-inline">
          <Badge tone={f.in_folder ? "ok" : "neutral"} data-whose="">{whose}</Badge>
          <Badge tone={f.schema ? "neutral" : "warn"} data-schema="">{f.schema ? "schema" : "no schema yet"}</Badge>
          {f.schema ? <Badge data-files-only={String(f.files_only)}>{`Files only: ${f.files_only}`}</Badge> : null}
          {f.uncommitted ? <Badge tone="warn">changed, not committed</Badge> : null}
        </p>
        {f.schema ? (
          <Hint className="set-held" data-held-on={f.screens.map((x) => x.place).join(" ")}>
            {f.screens.length ? <>Its keys on {f.screens.map((x, i) => <React.Fragment key={x.place}>{i ? ", " : ""}<PlaceLink place={x.place} hooks={{ "data-held": x.place }} /></React.Fragment>)}
              {f.files_only ? `; ${f.files_only} ${f.files_only === 1 ? "key" : "keys"} here only.` : "."}</>
              : "No screen holds its keys yet: its form here changes each of them."}
          </Hint>
        ) : null}
        <Hint data-versions="">{versions}</Hint>
        {f.docs ? null : <Hint data-no-docs={f.path}>{`No docs page for ${f.path} yet.`}</Hint>}
        <ValueFrom from={f.from} />
        <p className="from m-0 font-code text-label text-muted" data-rule={f.schema || "core/schema.py schema"}>{f.schema ? `Held to ${f.schema}` : "No schema yet: core/schema.py schema"}</p>
      </div>
      {f.docs ? <OutLink className="btn ghost inline-flex min-h-control items-center rounded-button border border-solid border-transparent px-card text-small font-medium text-muted"
        href={f.docs} data-docs={f.path}>Read its docs</OutLink> : null}
    </div>
  );
}

/** A file's row in a read of the Files list held now, with that read: its page draws its header from it at once. */
export function useFileRow(path: string): [Files, FileRow] | undefined {
  const client = useQueryClient();
  for (const [, d] of client.getQueriesData<Files>({ queryKey: ["/api/files"] })) {
    const f = d?.files.find((x) => x.path === path);
    if (f) return [d!, f];
  }
}

/** A section of Files as its address names it (cli/settings.py `tab_of`): "How work moves" is how-work-moves. */
const tabOf = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

/** Files, one section at a time (STK-4287's final sweep): each section an address (`?tab=`, the first the plain one) and
 *  its own read (/api/files?tab=, STK-5474), its links from the sections the read names, kept while the next one reads. */
function FilesView() {
  const [at] = useSearchParam("tab");
  const read = useRead<Files>("/api/files", at ? { tab: at } : {}, true, true);
  const names = Object.fromEntries((read.data?.sections ?? []).map((s) => [tabOf(s), s]));
  const first = Object.keys(names)[0];
  const [, links] = sectionsAt(at, "Files", "/settings/files", names, first,
    (t) => ({ ahead: [["/api/files", t === first ? {} : { tab: t }] as [string, Record<string, string>]], hooks: { "data-file-tab": names[t] } }));
  return (
    <Page kicker="Settings" title="Files" lead="Each rules file with its form, its text, its versions and the default pack beside it.">
      <Hint>Open a file for its form: each key says where its value comes from and which screen holds it. A key no screen holds is changed here only. Its text, versions and the default pack's file are the advanced view. A change opens as a pull request.</Hint>
      {read.data?.git === false ? <Hint data-no-git="">This folder is not in a git repository, so its files have no versions.</Hint> : null}
      <div className="grid min-w-0 gap-card">
        {links}
        <Part name="files" read={read} shape={<Card className="gap-0 p-0 wide:p-0"><RowsSkeleton n={6} /></Card>}>
          {(d) => (
            <>
              {d.section ? (
                <Sec label={d.section} data-file-section={d.section}>
                  <Card className="set-files gap-0 p-0 wide:p-0">{d.files.map((f) => <FileListRow key={f.path} f={f} />)}</Card>
                </Sec>
              ) : null}
              {d.cut ? <Hint>{`Counted over the last ${d.max} commits of your rules.`}</Hint> : null}
              <div className="set-rules grid gap-inline">
                {[d.rules.list, d.rules.schema, d.rules.docs, d.rules.held, d.rules.files_only].map((r, i) => <RuleRef key={i} rule={r} as="p" />)}
              </div>
            </>
          )}
        </Part>
      </div>
    </Page>
  );
}

// --- You ---------------------------------------------------------------------------------------------------------------
type You = {
  reading?: boolean; as_of?: string; signed_in: boolean; asks: { says: string; rule: Rule }[];
  chat: { problem?: string | null; quiet?: [string, string] | null; rules: { id: string; when: string[]; then: string; why: string }[] } | null;
  rules: Record<"quiet" | "chat" | "tz" | "holds" | "own" | "sessions", Rule>; from: Record<"chat" | "hours" | "recheck", From>;
  own: { kept: "stack" | "browser"; problem?: string | null; prefs?: { asks_only: boolean; quiet_from: string | null; quiet_until: string | null; theme: Theme } | null;
    tz?: string | null; from: Record<"asks_only" | "quiet" | "theme", From>; holds?: { asks_only?: string; quiet?: string } };
  hours: number; recheck_min: number; keeps: string;
  sessions: { id: string; here: boolean; started: string; checked: string; ends: string }[];
};
const THEMES = [["system", "As your system"], ["light", "Light"], ["dark", "Dark"]] as const;

function YouView() {
  const client = useQueryClient();
  const [quietHalf, setQuietHalf] = React.useState<{ from: string; until: string } | null>(null);
  const [ending, setEnding] = React.useState<string | null>(null);
  const [, redraw] = React.useState(0);
  const own = useMutation({ mutationFn: (change: Record<string, unknown>) => api<You>("/api/you/own", change), meta: { inPlace: true },
    onSuccess: (r) => { client.setQueryData(["/api/you", {}], r); setQuietHalf(null); applyTheme(r.own.prefs ? r.own.prefs.theme : localTheme()); },
    onError: () => { const d = client.getQueryData<You>(["/api/you", {}]); applyTheme(d?.own.prefs ? d.own.prefs.theme : localTheme()); } });
  const end = useMutation({ mutationFn: (id: string) => api<You>("/api/you/sign-out", { session: id }), meta: { inPlace: true },
    onSuccess: (r) => client.setQueryData(["/api/you", {}], r), onSettled: () => setEnding(null) });
  return (
    <ReadScreen<You> route="/api/you" kicker="Settings" title="You" everywhere
      lead="Your sessions, what reaches you, and how this page looks for you.">
      {(d) => {
        const o = d.own, stack = o.kept === "stack";
        const ownOn = stack && !o.problem && !!o.prefs;
        const off = !ownOn || own.isPending;
        const p = o.prefs || { asks_only: false, quiet_from: null, quiet_until: null, theme: "system" as Theme };
        const q = quietHalf || { from: p.quiet_from || "", until: p.quiet_until || "" };
        const quiet = (endName: "from" | "until", value: string) => {
          const next = { ...q, [endName]: value };
          if (!!next.from === !!next.until) own.mutate({ quiet: next }); else setQuietHalf(next);
        };
        const theme = stack ? p.theme || "system" : localTheme();
        const look = (t: Theme) => {
          if (stack && off) return;
          applyTheme(t);
          if (stack) own.mutate({ theme: t }); else { keepLocalTheme(t); redraw((n) => n + 1); }
        };
        const signOutHere = async () => {
          await fetch("/api/sign-out", { method: "POST", credentials: "same-origin", headers: { "X-Mand-Token": sessionStore.get().own } }).catch(() => null);
          sessionStore.ended();
        };
        return (
          <>
            {own.isError ? <Status tone="bad">{own.error.message}</Status> : end.isError ? <Status tone="bad">{end.error.message}</Status> : null}
            <Sec label="Your notices" title="Your notices" data-you-notices="">
              {d.signed_in ? (
                <Card className="set-part" data-you-asks=""><h2 className="m-0 text-subheading">Asks to you</h2>
                  {d.asks.map((a, i) => <div key={i} className="grid gap-inline"><p className="m-0">{a.says}</p><RuleRef rule={a.rule} as="p" /></div>)}
                </Card>
              ) : <Card><NotRead /></Card>}
              <Card className="set-part" data-you-chat={d.chat ? "on" : "off"}><h2 className="m-0 text-subheading">Your team's chat</h2>
                {d.chat ? (
                  <>
                    {d.chat.problem ? <Status tone="warn">{d.chat.problem}</Status> : null}
                    <p className="m-0" data-chat-quiet="">{d.chat.quiet ? `Quiet from ${d.chat.quiet[0]} to ${d.chat.quiet[1]}: what waits is pushed after.` : "No quiet hours: a notice is pushed when it comes."}</p>
                    <RuleRef rule={d.rules.quiet} as="p" />
                    {d.chat.rules.length ? (
                      <Table head={["Rule", "When", "Then", "Why"]} caption="Your team's chat rules">
                        {d.chat.rules.map((r) => <tr key={r.id} data-chat-rule={r.id}><td className="key">{r.id}</td><td>{r.when.join(", ") || "always"}</td>
                          <td><code className="font-code text-code">{r.then}</code></td><td>{r.why}</td></tr>)}
                      </Table>
                    ) : <Hint>No rules of your own: what needs a person is pushed once.</Hint>}
                    <RuleRef rule={d.rules.chat} as="p" />
                  </>
                ) : <Hint>Your rules push nothing to a team chat.</Hint>}
                <ValueFrom from={d.from.chat} />
              </Card>
              {stack ? (
                <Card className="set-part" data-you-own="" data-you-kept="stack"><h2 className="m-0 text-subheading">Your own</h2>
                  {o.problem ? <Status tone="warn" data-you-own-problem="">{o.problem}</Status> : null}
                  <Row><Switch on={!!p.asks_only} label="Asks only" disabled={off} onChange={(v) => own.mutate({ asks_only: v })} /><span>Asks only</span></Row>
                  <ValueFrom from={o.from.asks_only} />
                  <Hint data-you-asks-only={String(o.holds?.asks_only || "nothing")}>Kept on your stack for you. Asks only holds nothing back until Mandately can send a notice to you alone.</Hint>
                  <Row className="set-quiet">
                    <span>Quiet from</span>
                    <Input type="time" className="w-auto" aria-label="Quiet from" data-quiet="from" value={q.from} disabled={off} onChange={(e) => quiet("from", e.target.value)} />
                    <span>to</span>
                    <Input type="time" className="w-auto" aria-label="Quiet until" data-quiet="until" value={q.until} disabled={off} onChange={(e) => quiet("until", e.target.value)} />
                  </Row>
                  {quietHalf ? <Hint data-quiet-half="">Give your quiet hours a start and an end, or clear both.</Hint> : null}
                  <Hint data-quiet-zone="">{o.tz ? `In your team's time zone, ${o.tz}.` : "In your stack's time zone: your rules name none."}</Hint>
                  <RuleRef rule={d.rules.tz} as="p" /><ValueFrom from={o.from.quiet} />
                  <Hint data-you-holds={String(o.holds?.quiet || "nothing")}>An ask that waits for you goes to your team's chat when your quiet hours end, if it is still open. Other notices follow your team's rules.</Hint>
                  <RuleRef rule={d.rules.holds} as="p" /><RuleRef rule={d.rules.own} as="p" />
                </Card>
              ) : <Card className="set-part" data-you-own="" data-you-kept="browser"><h2 className="m-0 text-subheading">Your own</h2><NotRead /></Card>}
            </Sec>
            <Sec label="Your sessions" title="Your sessions" data-you-sessions="">
              <Hint>{`A session lasts ${d.hours} hours. Multica is asked about your token again every ${d.recheck_min} minutes.`}</Hint>
              <ValueFrom from={d.from.hours} /><ValueFrom from={d.from.recheck} />
              {!d.signed_in ? <Card><NotRead /></Card> : (
                <>
                  <Table head={["Started", "Multica said yes", "Ends", ""]} caption="Your sessions" className="set-sessions">
                    {d.sessions.map((s) => (
                      <tr key={s.id} data-session={s.id} data-here={String(s.here)}>
                        <td data-label="Started"><span className="set-at whitespace-nowrap" data-at="started">{whenShort(s.started)}</span>
                          {s.here ? <> <Badge tone="ok" className="set-here">this page</Badge></> : null}</td>
                        <td data-label="Multica said yes"><span className="set-at whitespace-nowrap" data-at="checked">{whenShort(s.checked)}</span></td>
                        <td data-label="Ends"><span className="set-at whitespace-nowrap" data-at="ends">{whenShort(s.ends)}</span></td>
                        <td className="set-end"><Button tone="ghost" data-end-session={s.id} disabled={ending === s.id}
                          onClick={() => { if (s.here) void signOutHere(); else { setEnding(s.id); end.mutate(s.id); } }}>{s.here ? "Sign out here" : "Sign out"}</Button></td>
                      </tr>
                    ))}
                  </Table>
                  <Hint>{d.keeps === "sealed" ? "Your stack keeps sessions sealed in its state folder, so a restart keeps you signed in."
                    : "Your stack keeps sessions in memory only, so a restart signs everyone out."}</Hint>
                  <RuleRef rule={d.rules.sessions} as="p" />
                </>
              )}
            </Sec>
            <Sec label="Your theme" title="Your theme" data-you-theme={theme}>
              <Card className="set-part">
                <Segmented label="Theme" options={THEMES} value={theme} onPick={look} disabled={stack && off} />
                {stack ? <><ValueFrom from={o.from.theme} /><Hint>Kept on your stack, so it follows you to any browser you sign in from.</Hint></>
                  : <Hint data-you-browser="">Kept in this browser.</Hint>}
              </Card>
            </Sec>
          </>
        );
      }}
    </ReadScreen>
  );
}

export default function Settings({ view }: ScreenProps) {
  if (view.startsWith("file:")) return <FilePage path={view.slice(5)} />;
  if (view === "area:setup-check") return <SetupCheck />;
  if (view === "area:upgrade") return <UpgradeView />;
  if (view === "area:files") return <FilesView />;
  return <YouView />;
}

