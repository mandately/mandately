// Settings > Integrations (STK-3076, reworked to the canvas's AppIntegrations by STK-3733; UI2, UI28, UI30, UI31, UI34), on
// the kit: what Mandately connects to, in a gallery by what each connection does, one status per card proven by a real
// check, and "Not used by your rules" for one your rules leave out. The setup check is the banner: nothing is missing, or
// the first missing piece and its fix, from Run the check or `mand ready` on any machine. A card opens its connection in a
// drawer at its own address (/settings/integrations/<key>, the click rule): what it reads, the last error in words, its
// secrets by name and where their values are set, Test, a team chat's notices with the rule that decided each and its
// notice rules in the order they are read (STK-4503), and its settings in place (STK-4072), each key of its
// connections.yml entry a setting whose change opens as a pull request; a card your rules leave out connects the same
// way. The list comes from /api/integrations (cli/integrations.py), with its "as of", and a card's panel from its own
// read as its drawer opens, /api/connection?key= (STK-5474); no secret's value reaches the page. Use its own token (STK-3116) and Require it on main are an owner's choices behind a confirm. Today's
// admin/integrations.js is the spec: its words and hooks are kept.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Advanced, Fold } from "@/kit/advanced";
import { Confirm, useAsk } from "@/kit/confirm";
import { MakeControl } from "@/kit/control";
import { Button, Input } from "@/kit/controls";
import { DetailDrawer, useDrawer } from "@/kit/drawer";
import { LinkButton, useGo } from "@/kit/link";
import { LinkCard } from "@/kit/link-card";
import { ReadScreen } from "@/kit/page";
import { ReadOnlySays } from "@/kit/people";
import { FirstRows } from "@/kit/first-rows";
import { Badge, Card, Hint, IssueRef, Label, Row, RuleRef, Said, Status, type Rule, type Tone } from "@/kit/parts";
import { Setting, SettingNew, type Control, type Op, type Where } from "@/kit/setting";
import { Part } from "@/kit/section";
import { FactsSkeleton, RowsSkeleton } from "@/kit/shapes";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { Obj } from "@/lib/obj";
import { useInPlace } from "@/lib/query";
import { useRead } from "@/lib/reads";
import { useRights, useShownSession } from "@/lib/rights";
import { settingSaid } from "@/lib/setting-words";
import { pieceState, readAt, type Piece } from "@/lib/setup";
import { ago, capital, clockOrDay, pluralOf } from "@/lib/words";
import { PATHS, type ScreenProps } from "@/shell/screens";

type Item = {
  key: string; name: string; status: string; tone?: Tone | null; sub?: string; used: boolean; panel?: string; cat: string; about: string;
  rules: Rule[]; pieces: Piece[]; secrets: { name: string; found: boolean; held: string[] }[]; test?: boolean; section?: string;
  named?: boolean; where?: string; error?: { by: string; why: string; unread?: boolean; passed?: string; since?: string } | null;
  notice_rules?: { rows: NoticeRule[]; error?: string | null };
  poster?: Poster; at?: string[] | null;
};
type NoticeRule = { id: string; when: string[]; match?: string | null; then: string; why: string; quiet: boolean; every_h?: number | null; rule: Rule };
type Notice = { key: string; kind: string; text?: string | null; state: string; rule?: string | null; why?: string | null;
  at?: string | null; last?: string | null; tries?: number | null; error?: string | null; until?: string | null };
/** Who may post the merge check (cli/integrations.py `poster`): its name, who posts it, and whom main requires it from
 *  (core/integration_reads.py `required`). */
type Poster = { context: string; posts: "app" | "token"; required: "app" | "any" | "none" | null };
type Shape = { one?: string[]; set?: boolean; writes?: string[]; each?: string[][]; title?: string; map?: string[]; entries?: string[][];
  add?: string; rows?: string[]; next?: string[]; list?: boolean };
type IG = {
  reading?: boolean; as_of?: string; count?: string | null; first?: string; problem?: string | null; can_run: boolean;
  cats: { name: string; items: Item[] }[];
  setup: { at: string | null; where: string; missing: number; says: string; first?: Piece | null; pieces: Piece[] };
  control?: string | null; control_how?: string; secret_home: string; source?: string; next_check?: string;
  permissions: { key: string; name: string; needs: string }[];
  own: { waiting: boolean; may: boolean; why?: string; finish: string; chosen?: { state: string; name: string; at: string; why?: string } | null };
  protect: { may: boolean; why?: string };
  links: { hatchet?: string | null };
} & Partial<Omit<Opened, "item">>;
/** A card's panel, read as its drawer opens (/api/connection?key=): the card, what the watch keeps, what it changes. */
type Opened = { reading?: boolean; as_of?: string; item: Item;
  facts: { beat?: { beat: string } | null; spend: Record<string, { ok?: string }>; alerts?: Record<string, string>; notices?: Record<string, Notice[]> };
  edits: { settings: Record<string, Where>; kinds: Record<string, string[]>; secrets: string[]; connect: Record<string, Where>;
    cards: Record<string, { at: string[] | null; own: Shape[]; core: Shape[]; connect?: { at: string[]; kind: string; replaces?: string; drops: string[]; rows: Obj[] } }> };
};
type Token = { error?: string; rows: { key: string; state: string; text: string }[]; login?: string; text?: string; found?: boolean; waiting?: boolean };

const LEAD = "What Mandately connects to, by what it does. Each card says whether it works: proven by a real check where Mandately has one, else what your rules name.";
const sentence = (t?: string) => (t ? capital(t).replace(/[.\s]*$/, ".") : "");
const FILE = "connections.yml";
const igKey = (key: readonly string[]) => JSON.stringify([FILE, ...key]);
const CORE: Record<string, string> = { board: "Its control issue, and whether its writes wait for the owner's adopt.",
  alerts: "How its incidents are filed on your board, asked about and closed.", notify: "Which notices are pushed, where they link and when they wait.",
  cloud: "How test boxes start and how long they stay, a person's own box included." };
const NAMED: Record<string, string> = { deploy_workflows: "owner/name", steps: "Field", metadata: "Field" };
const OWN_CHANGES = "Mandately's posts and reads move to the new token. Your agents' pushes stay on your sign-in.";
const protectChanges = (p?: Poster) => `Mandately adds one rule to your repository: a change merges to main only when ${p ? p.context : "mandately/merge-check"} passes${
  p && p.posts === "app" ? ", posted by Mandately's GitHub App" : ""}. Nothing else in main's protection changes.`;
const ON_DAEMON = "Run mand ready on the daemon's machine: it proves the sign-in with one short Claude Code turn. Your stack cannot see the daemon.";

/** What the screen holds while it is open: Test's answers, the token's test, the cards being connected. */
type Ui = { tests: Record<string, { state: string; text: string }>; token: Token | null; adding: Record<string, boolean>; connecting: Record<string, boolean> };
const Ctx = React.createContext<{ d: IG; ui: Ui; set: (f: (u: Ui) => Ui) => void } | null>(null);
const useIg = () => React.useContext(Ctx)!;

/** A change the stack answers with the whole read again (Run the check, Require it on main, Use its own token). */
function useAgain() {
  const client = useQueryClient();
  return (d: IG) => { client.setQueryData(["/api/integrations", {}], d); void client.invalidateQueries({ queryKey: ["/api/connection"] }); };
}

// --- the setup check, as the banner ------------------------------------------------------------------------------------
function RunCheck({ label, className }: { label: string; className?: string }) {
  const { d } = useIg();
  const again = useAgain();
  const run = useMutation({ mutationFn: () => api<IG>("/api/ready", {}), onSuccess: again });
  return <Button startsChange data-run-check={label} disabled={run.isPending || !d.can_run} onClick={() => run.mutate()} className={className}>
    {run.isPending ? "Running the check…" : label}</Button>;
}

function Copy({ text, words, failed, hooks }: { text: string; words: string; failed: string; hooks?: Record<`data-${string}`, string> }) {
  const [said, setSaid] = React.useState("");
  return (
    <>
      <Button tone="ghost" {...hooks} onClick={async () => {
        try { await navigator.clipboard.writeText(text); setSaid("Copied."); } catch { setSaid(failed); }
      }}>{words}</Button>
      <Hint as="span" role="status">{said}</Hint>
    </>
  );
}

/** A missing piece as a sentence, its fix in mand ready's words, and the one command the fix runs with Copy the fix. */
function FixRow({ p }: { p: Piece }) {
  return (
    <li className="ig-fix grid gap-inline" data-fix={p.key}>
      {p.detail ? <p className="m-0" data-fix-says="">{`${p.label}: ${p.detail}.`}</p> : null}
      {p.fix ? <p className="ig-fix-t m-0 text-small text-muted">{p.fix}</p> : null}
      {p.command ? (
        <Row className="ig-fix-c">
          <code className="ic font-code text-code" data-command="">{p.command}</code>
          <Copy text={p.command} words="Copy the fix" failed="Copy it from the line beside it." hooks={{ "data-copy-fix": p.key }} />
        </Row>
      ) : null}
    </li>
  );
}

function PieceRows({ pieces }: { pieces: Piece[] }) {
  return (
    <>{pieces.map((p) => {
      const [tone, word] = pieceState(p.state);
      return (
        <div key={p.key} className="hrow ig-piece grid min-w-0 gap-inline border-0 border-t border-solid border-border p-card first:border-t-0" data-piece={p.key} data-state={p.state}>
          <p className="m-0"><Badge tone={tone}>{word}</Badge> <span className="strong font-semibold">{p.label}</span>{p.detail ? `: ${p.detail}.` : "."}
            {["missing", "unread", "note"].includes(p.state) && p.fix ? <span className="ig-piece-f">{` ${p.fix}`}</span> : null}</p>
          <Hint as="span">{readAt(p.at, p.where)}</Hint>
          {p.rule ? <RuleRef rule={p.rule} as="p" /> : null}
        </div>
      );
    })}</>
  );
}

function Banner() {
  const { d } = useIg();
  const s = d.setup;
  const tone = s.at === null ? "" : s.missing ? "bad" : "ok";
  const read = s.at ? `Read ${readAt(s.at, s.where)}.` : "Run it here, or run mand ready on your server. Each machine that runs it keeps its result here.";
  return (
    <section className={cn("ig-banner grid min-w-0 gap-stack rounded-card border border-solid bg-card p-card", tone || "",
      tone === "bad" ? "border-danger" : tone === "ok" ? "border-accent" : "border-border")}
      data-setup={s.at === null ? "none" : s.missing ? "fix" : "ok"} aria-label="The setup check">
      <Row className="ig-banner-h gap-x-stack">
        <span aria-hidden="true" className={cn("ig-dot inline-block size-gap rounded-full", tone === "bad" ? "bg-danger" : tone === "ok" ? "bg-accent" : "bg-muted")} />
        <p className="strong m-0 font-semibold" data-setup-head="">{s.says}</p>
        <Hint as="span" data-setup-read="">{read}</Hint>
        <span className="ig-grow grow" />
        <RunCheck label="Run the check" />
      </Row>
      {s.first ? <ul className="ig-fixes m-0 grid list-none gap-gap p-0"><FixRow p={s.first} /></ul> : null}
      {s.missing > 1 ? <Hint data-more-missing="">{`${s.missing - 1} more ${s.missing === 2 ? "piece is" : "pieces are"} missing after it: Show every piece lists each with its fix.`}</Hint> : null}
      {s.pieces.length ? (                                // the kit's Fold (STK-4287's sweep), the count its line
        <Fold id="ig every piece" title="Every piece" sub={String(s.pieces.length)} hooks={{ "data-every": "" }}>
          {() => <Card className="gap-0 p-0 wide:p-0"><PieceRows pieces={s.pieces} /></Card>}
        </Fold>
      ) : null}
      <Row><RuleRef rule={{ file: "cli/ready.py", key: "check" }} as="p" /></Row>
    </section>
  );
}

// --- what proves a card ------------------------------------------------------------------------------------------------
function Proof({ head, text, bad, hooks }: { head: React.ReactNode; text?: React.ReactNode; bad?: boolean; hooks?: Record<`data-${string}`, string> }) {
  return (
    <div className={cn("ig-proof grid gap-inline rounded-card border border-solid p-card", bad ? "bad border-danger" : "border-border")} data-proof="" {...hooks}>
      <b className={cn(bad && "text-danger")}>{head}</b>{text ? <span className="text-small">{text}</span> : null}
    </div>
  );
}
function watchError(i: Item) {
  const e = i.error;
  if (!e || e.by !== "watch") return null;
  if (e.unread) return <Proof bad head={sentence(e.why)} text={`Its last pass was ${ago(e.passed || "")}, and it reads ${i.name} on each pass.`} hooks={{ "data-error": i.key, "data-unread": "" }} />;
  return <Proof bad head={sentence(e.why)} text={`The watch found it ${ago(e.since || "")}. It tries again on each pass.`} hooks={{ "data-error": i.key }} />;
}
/** What proves a card. In the drawer the banner's Run the check is under it, at the top of the page; a card that has its
 *  own Run the check below its proof (the board's) says so. */
function proofOf(i: Item, runBelow = false) {
  const p = i.pieces[0];
  if (!p) return watchError(i) || <Proof head={i.status} text={`The setup check proves it. Run the check ${runBelow ? "below" : "at the top of this page"}.`} />;
  return <Proof head={`${i.status}, read ${ago(p.at)}`} bad={i.tone === "bad"}
    text={[p.detail ? `${p.detail}.` : "", ["missing", "unread", "note"].includes(p.state) ? p.fix : ""].filter(Boolean).join(" ") || undefined} />;
}
function claudeProof(i: Item) {
  const p = i.pieces[0];
  if (p && !["unread", "skipped"].includes(p.state)) return proofOf(i);
  return <Proof head={p ? `${i.status}, read ${readAt(p.at, p.where)}` : i.status} text={[p && p.detail ? `${p.detail}.` : "", ON_DAEMON].filter(Boolean).join(" ")} />;
}
function connectedBy(i: Item, d: IG) {
  const f = d.facts!, then = "Test builds it now as the watch does.";
  const bills = i.section === "spend" && (f.spend[i.key] || (i.where ? f.spend[i.where] : undefined));
  if (bills && bills.ok) return `Bills read ${ago(bills.ok)}. ${then}`;
  const read = i.section === "alerts" && f.alerts && f.alerts[i.key];
  if (i.status === "Connected" && read) return `The watch read it ${ago(read)}, in its last pass. ${then}`;
  if (["notify", "cloud"].includes(i.section || "")) return `The setup check proves it: run the check at the top of this page. ${then}`;
  return `The watch proves it once it reads it. ${then}`;
}

/** Each secret by its name, never its value, with where its value is set. */
function Secrets({ i }: { i: Item }) {
  const { d } = useIg();
  if (!i.secrets.length) return null;
  return (
    <div className="ig-secrets grid gap-inline" data-secrets="">
      {i.secrets.map((x) => (
        <Hint key={x.name} data-secret={x.name} data-found={String(x.found)}>
          Secret: <span className="mono font-code text-code">{x.name}</span>{x.found ? ", found where Mandately runs" : ", not found where Mandately runs yet"}
          {x.held.length ? `, held by ${x.held.join(" and ")} in keys.yml.` : "."}
        </Hint>
      ))}
      <Hint data-secret-home="">{`Its value is set on your server, in ${d.secret_home}. mand up carries it into your stack's connections.env. You never enter it here.`}</Hint>
    </div>
  );
}

function SubPieces({ i }: { i: Item }) {
  return i.pieces.length > 1 ? <Card className="gap-0 p-0 wide:p-0"><PieceRows pieces={i.pieces.slice(1)} /></Card> : null;
}

// --- each card's panel -------------------------------------------------------------------------------------------------
function TestButton({ i }: { i: Item }) {
  const { set, ui } = useIg();
  const test = useMutation({
    mutationFn: () => api<{ state: string; text: string }>("/api/integrations/test", { key: i.key }), meta: { inPlace: true },
    onSuccess: (r) => set((u) => ({ ...u, tests: { ...u.tests, [i.key]: r } })),
    onError: (e: Error) => set((u) => ({ ...u, tests: { ...u.tests, [i.key]: { state: "missing", text: e.message } } })),
  });
  const said = ui.tests[i.key];
  return (
    <>
      <Row><Button startsChange data-test={i.key} disabled={test.isPending} onClick={() => test.mutate()}>{test.isPending ? "Testing…" : "Test"}</Button></Row>
      {said ? <p role="status" className={cn("status m-0", said.state === "ok" ? "ok text-accent" : "bad text-danger")} data-tested={i.key}>{said.text}</p> : null}
    </>
  );
}

function Permissions() {
  const { d, ui } = useIg();
  const got: Record<string, Token["rows"][number]> = ui.token && !ui.token.error ? Object.fromEntries(ui.token.rows.map((r) => [r.key, r])) : {};
  return (
    <div className="ig-perm grid gap-inline" data-permissions="">
      {d.permissions.map((p) => {
        const r = got[p.key];
        const [tone, word] = r ? pieceState(r.state) : ["neutral", ""] as const;
        return (
          <div key={p.key} className="ig-perm-r grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto] items-center gap-gap" data-permission={p.key}>
            <span>{p.name}</span><Hint as="span">{p.needs}</Hint>
            {r ? <Badge tone={tone as Tone} title={r.text}>{word}</Badge> : <span />}
          </div>
        );
      })}
    </div>
  );
}

function GitHub({ i }: { i: Item }) {
  const { d, ui, set } = useIg();
  const rights = useRights();
  const again = useAgain();
  const named = d.edits?.settings[igKey(["git", "repos"])];
  const repos = named && Array.isArray(named.value) ? (named.value as string[]).join(", ") : "";
  const test = useInPlace(() => api<Token>("/api/integrations/token", {}), (r) => set((u) => ({ ...u, token: r })), [],
    (e) => set((u) => ({ ...u, token: { error: e.message, rows: [] } })));
  const { m: own, ask } = useAsk(() => api<IG>("/api/integrations/own", {}), again);     // a refusal: said, closed
  const t = ui.token;
  const clean = !!(t && !t.error && t.waiting && t.rows.length && t.rows.every((r) => r.state === "ok"));
  const waits = !!(d.own.chosen && d.own.chosen.state === "chosen" && d.own.waiting);
  const why = !d.own.may ? d.own.why || "" : !d.own.waiting
    ? `No token of its own waits on your stack yet. Put it in ${d.secret_home} as GITHUB_TOKEN, run ${d.own.finish} on your server, then test it.`
    : !clean ? "Test the token first: this opens once every permission reads." : "";
  const c = d.own.chosen;
  return (
    <>
      {proofOf(i)}<SubPieces i={i} />
      {/* set once and rarely changed, so folded at rest (STK-4287's final sweep); its heading the fold's title */}
      <Fold id="ig github own token" title="Give Mandately a token of its own" hooks={{ "data-own-token": "" }}>{() => <>
        <Hint>{`When you want Mandately's posts apart from your agents' pushes, or a rate limit of its own. A fine-grained token${repos ? ` on ${repos}` : ""} with:`}</Hint>
        <Permissions />
        <label className="ig-field grid gap-inline"><span className="text-small">Secret name</span>
          <Input className="mono font-code" readOnly disabled={!rights.may(null)} aria-label="Secret name" value="GITHUB_TOKEN" /></label>
        <Hint>{`Held on your server in ${d.secret_home}. You never enter it here.`}</Hint>
        <Row>
          <Button startsChange data-test-token="" disabled={test.isPending} onClick={() => test.mutate()}>{test.isPending ? "Testing…" : "Test"}</Button>
          {d.source === "token" && !d.own.waiting ? <Hint as="span" data-own-now="">Mandately uses its own token now.</Hint>
            : waits ? null : (
              <span className="not-built inline-flex flex-wrap items-center gap-gap" data-use-own={why ? "off" : "on"}>
                <Confirm label="Use its own token" tone="primary" question={OWN_CHANGES} yes="Use its own token" title="Use its own token"
                  disabled={!!why} aria-describedby={why ? "own-why" : undefined} {...ask}
                  askHooks={{ "data-use-own-confirm": "" }} yesHooks={{ "data-use-own-yes": "" }} />
                {why ? <Hint as="span" id="own-why">{why}</Hint> : null}
              </span>
            )}
        </Row>
        {t ? <p role="status" data-token-said="" className={cn("status m-0", t.error || t.rows.some((r) => r.state !== "ok") || !t.found ? "bad text-danger" : "ok text-accent")}>
          {t.error || [t.login ? `Signed in as ${t.login}.` : "", t.text].filter(Boolean).join(" ")}</p> : null}
        {own.isError ? <Status tone="bad" data-own-said="">{own.error.message}</Status>
          : waits && c ? (
            <div className="ig-fix grid gap-inline" data-own-said="chosen">
              <p className="m-0">{`${c.name} chose Use its own token ${ago(c.at)}, kept on the ledger. To finish, run this on your server: it moves the stack to the token and restarts the watch on it.`}</p>
              <p className="ig-fix-t m-0 text-small text-muted">{d.own.finish}</p>
              <Row><Copy text={d.own.finish} words="Copy the command" failed="Copy it from the line above." hooks={{ "data-copy-own": "" }} /></Row>
            </div>
          ) : c && c.state === "dropped" && d.own.waiting && c.why ? <Hint data-own-said="dropped">{c.why}</Hint> : null}
      </>}</Fold>
      <Settings i={i} />
    </>
  );
}

// Who may post the merge check (section 2's row 2.101): Mandately posts it with its GitHub App or the GitHub token, and
// main requires it from that App alone, from any account that may write, or not at all, as the setup check read it.
function PosterLine({ p }: { p: Poster }) {
  const by = p.posts === "app" ? "Mandately's GitHub App" : "the GitHub token's account";
  const from = p.required === "app" ? "Main requires it from Mandately's GitHub App, so no other account can post it."
    : p.required === "any" ? "Main requires it from any account that may write to the repository, an agent's push account too."
      : p.required === "none" ? "Main merges without it." : "Whom main requires it from is read by the setup check.";
  return (
    <div className="grid gap-inline" data-poster={p.required || "unread"} data-posts={p.posts}>
      <p className="m-0"><Said text={`Mandately posts \`${p.context}\` on every pull request as ${by}.`} /> {from}</p>
    </div>
  );
}

function Protect({ poster }: { poster?: Poster }) {
  const { d } = useIg();
  const again = useAgain();
  const run = useMutation({ mutationFn: () => api<IG>("/api/ready", {}), onSuccess: again });
  const { m: protect, ask } = useAsk(() => api<IG>("/api/integrations/protect", {}), (r) => { again(r); run.mutate(); });   // said, closed
  const why = d.protect.may ? "" : d.protect.why || "";
  return (
    <>
      <Row>
        <span className="not-built inline-flex flex-wrap items-center gap-gap" data-protect={why ? "off" : "on"}>
          <Confirm label="Require it on main" tone="primary" question={protectChanges(poster)} title="Require it on main"
            yes={protect.isPending ? "Requiring it…" : "Require it on main"} disabled={!!why}
            aria-describedby={why ? "protect-why" : undefined} {...ask} askHooks={{ "data-protect-confirm": "" }} yesHooks={{ "data-protect-yes": "" }} />
          {why ? <Hint as="span" id="protect-why">{why}</Hint> : null}
        </span>
      </Row>
      {protect.isError ? <Status tone="bad" data-protect-said="">{protect.error.message}</Status> : null}
    </>
  );
}

function Panel({ i }: { i: Item }) {
  const { d } = useIg();
  const session = useShownSession();
  const body = (() => {
    if (!i.used) return <Unused i={i} />;
    switch (i.panel) {
      case "board": return <>{proofOf(i, true)}<SubPieces i={i} /><Secrets i={i} /><Row><RunCheck label="Run the check" /></Row><Settings i={i} /></>;
      case "control": return d.control ? (
        <>
          <Proof head={`Recorded on ${d.control}`} text="Hold, pause, capacity and shifts from Overview are kept on the ledger as your words, and the watch records them on this issue on its next pass." />
          <Row>{session?.issue_link ? <LinkButton href={session.issue_link.replace("{ref}", encodeURIComponent(d.control))} data-open-control="">Open on the board</LinkButton>
            : <IssueRef issue={d.control} />}</Row>
          {d.control_how === "tag" ? <Hint data-control-how=""><Said text="Found by its tag, so connections.yml needs no `control:`." /></Hint> : null}
        </>
      ) : (
        <>
          <Proof bad head="No control issue yet" text="The first mand agents push with the rules on makes one. Or make it here. Until then, no control on Overview works." />
          <MakeControl />
        </>
      );
      case "github": return <GitHub i={i} />;
      case "check": return (
        <>
          {proofOf(i)}{i.poster ? <PosterLine p={i.poster} /> : null}<SubPieces i={i} />
          {i.status === "Required on main" ? <Hint>A change merges only when Mandately's check passes. Nothing else in main's protection was changed.</Hint> : <Protect poster={i.poster} />}
        </>
      );
      case "claude": return (
        <>
          {claudeProof(i)}
          <Hint>The check runs one short Claude Code turn as your server's agents do, with their sign-in. A token that is set but refused shows here, not in a failed run.</Hint>
          <SubPieces i={i} />
          <Hint data-next-check="">{d.next_check}</Hint>
          <Row><RunCheck label="Check again" /></Row>
        </>
      );
      case "stack": return (
        <>
          {watchError(i) || <Proof head={i.status} text={d.facts?.beat ? `The last job of your schedule started ${ago(d.facts.beat.beat)}.`
            : "Mandately reads the scheduler's beat from its jobs' runs on your ledger: none has run yet."} />}
          {i.sub ? <Hint>{sentence(i.sub)}</Hint> : null}
          {d.links.hatchet ? <Row><LinkButton href={d.links.hatchet} data-open-hatchet="">Open the runs</LinkButton></Row>
            : <Hint>The stack links Hatchet once it has its address in HATCHET_URL.</Hint>}
        </>
      );
      default: return (
        <>
          {watchError(i) || (i.pieces.length ? proofOf(i) : <Proof head={i.status} text={connectedBy(i, d)} />)}
          <Secrets i={i} />
          {i.test ? <TestButton i={i} /> : null}
          {i.notice_rules ? <Notices i={i} /> : null}
          <Settings i={i} />
        </>
      );
    }
  })();
  return (
    <div className="ig-panel grid min-w-0 gap-stack" data-panel={i.key} aria-label={`${i.name}: the chosen connection`}>
      {body}
      <div className="ig-rules grid gap-inline" data-rules="">{i.rules.map((r, n) => <RuleRef key={n} rule={r} as="p" />)}</div>
      <Hint className="ig-foot">Secrets stay on your server; you never enter one here. A change here is a pull request to your rules.</Hint>
    </div>
  );
}

// A team chat's notices as the watch keeps them (core.notify's marks), each with the rule that decided it, and the notice
// rules in the order the engine reads them, `other` last. A notice the chat did not take is what mand health names.
// Each state's words say what core.notify `_one` does with it: pushed once, or again after its rule's `every_h`; held,
// decided once and never pushed; quiet, pushed on the first pass after the hours end if its fact still holds; failed,
// tried again on each pass.
const NOTICE_STATE: Record<string, [Tone, string]> = { pushed: ["ok", "pushed"], held: ["neutral", "held"],
  quiet: ["neutral", "waiting"], failed: ["bad", "not taken"] };
function noticeSaid(n: Notice, chat: string): string {
  const by = n.rule ? `the rule ${n.rule}${n.why ? `: ${n.why}` : ""}` : "its rule";
  if (n.state === "pushed") return `Pushed ${ago(n.last || n.at || "")} by ${by}.`;
  if (n.state === "held") return `Held by ${by}. A held notice is never pushed.`;
  if (n.state === "quiet") return `Waits for quiet hours to end${n.until ? ` at ${clockOrDay(n.until)}` : ""}, then it is pushed if it still holds.`;
  if (n.state === "failed") return `${chat} did not take it: ${n.error || "no reason given"}. Tried ${pluralOf(n.tries || 1, "time", "times")} since ${ago(n.at || "")}. Each pass tries again.`;
  return n.state;
}
const ruleSaid = (r: NoticeRule) => `${r.id}: ${r.then} ${r.when.length ? `when ${r.when.join(", ")}` : "every notice"}${r.match ? `, its text matching ${r.match}` : ""}. ${sentence(r.why)}`;
function Notices({ i }: { i: Item }) {
  const { d } = useIg();
  const list = (d.facts?.notices || {})[i.key] || [];
  const rules = i.notice_rules?.rows || [];
  const refOf = (id?: string | null) => rules.find((r) => r.id === id)?.rule || { file: FILE, key: "notify.rules" };
  const counts = Object.keys(NOTICE_STATE).map((st) => [st, list.filter((n) => n.state === st).length] as const).filter(([, n]) => n);
  return (
    <div className="grid min-w-0 gap-gap" data-notices={i.key}>
      <Label>Notices</Label>
      <Hint data-notice-counts="">{counts.length ? `${counts.map(([st, n]) => `${n} ${NOTICE_STATE[st][1]}`).join(", ")}.`
        : "No notice holds now. A notice stays here while its fact holds, so this lists what still needs a person."}</Hint>
      {list.length ? (
        <FirstRows rows={list} first={8} noun="notices">
          {(shown, more) => (
            <>
              <ul className="m-0 grid list-none gap-gap p-0">
                {shown.map((n) => (
                  <li key={n.key} className="grid min-w-0 gap-px" data-notice={n.key} data-notice-state={n.state}>
                    <Row><Badge tone={NOTICE_STATE[n.state]?.[0] || "neutral"}>{NOTICE_STATE[n.state]?.[1] || n.state}</Badge>
                      <span className="min-w-0 [overflow-wrap:anywhere]">{(n.text || n.kind).split("\n")[0]}</span></Row>
                    <Hint data-notice-said="">{noticeSaid(n, i.name)}</Hint>
                    <RuleRef rule={refOf(n.rule)} />
                  </li>
                ))}
              </ul>
              {more}
            </>
          )}
        </FirstRows>
      ) : null}
      <Label>Notice rules, read in order</Label>
      {i.notice_rules?.error ? <Hint data-notice-rules-error="">{sentence(i.notice_rules.error)}</Hint> : (
        <ol className="m-0 grid gap-gap pl-card" data-notice-rules="">
          {rules.map((r) => <li key={r.id} className="grid min-w-0 gap-px" data-notice-rule={r.id}><span className="text-small">{ruleSaid(r)}</span><RuleRef rule={r.rule} /></li>)}
        </ol>
      )}
      <Hint>The first rule that holds for a notice decides. A held notice is never pushed. Change a rule in the settings below.</Hint>
    </div>
  );
}

/** Not used by your rules (UI28): the connection your rules leave out, and Connect (Add a source for an alerts or a spend
 *  source), the setting of its new entry, which opens as a pull request. */
function Unused({ i }: { i: Item }) {
  const how = i.section && ["alerts", "spend"].includes(i.section) ? "Add a source" : "Connect";
  const text = i.section ? `Your rules leave ${i.name} out: connections.yml has no ${i.section} ${["alerts", "spend"].includes(i.section) ? "source" : "section"} for it. ${how} adds it by pull request.`
    : i.sub ? sentence(i.sub) : "";
  return <><Proof head="Not used by your rules" text={text || undefined} /><Secrets i={i} />{i.section ? <Connect i={i} how={how} /> : null}</>;
}

// --- connections.yml edited in a card's panel (STK-4072) ---------------------------------------------------------------
/** One key of connections.yml as the one setting, from the answer /api/integrations carries (`edits.settings`): a kind
 *  picked from its section's, a webhook's variable from the credential names, a list written as one text drawn as its
 *  one row (`text_is`). */
function IgSetting({ at, where: given, ...opts }: { at: string[]; where?: Where; title?: string; ops?: (v: unknown, key: string[]) => Op[] }) {
  const { d } = useIg();
  const w = given || d.edits?.settings[igKey(at)];
  if (!w) return null;
  const c = w.control as (Control & { text_is?: string; kind: string }) | null;
  const last = w.key[w.key.length - 1];
  let shaped: Where = w, pick: string[] | null = null;
  if (c && last === "kind" && c.kind === "text") pick = d.edits?.kinds[w.key[0]] || [];
  if (c && last === "webhook" && c.kind === "text") pick = d.edits?.secrets || [];
  const textIs = c?.text_is;
  if (textIs && typeof w.value === "string") shaped = { ...w, value: [{ [textIs]: w.value }] };
  const ops = textIs ? (v: unknown, key: string[]): Op[] => {
    if (v === null || (Array.isArray(v) && !v.length)) return [{ op: "remove", key }];
    const one = Array.isArray(v) && v.length === 1 && v[0] && Object.keys(v[0]).length === 1 && typeof (v[0] as Obj)[textIs] === "string";
    return [{ op: "set", key, value: one ? (v[0] as Obj)[textIs] : v }];
  } : undefined;
  return <Setting file={FILE} at={at} where={shaped} keep={`integrations ${igKey(at)}`} whySaid pick={pick} {...(ops ? { ops } : {})} {...opts} />;
}

function Shaped({ s }: { s: Shape }) {
  const { d, ui, set } = useIg();
  const rights = useRights();
  if (s.one) {
    const w = d.edits?.settings[igKey(s.one)];
    return !w || (!w.control && !s.set) ? null : <IgSetting at={s.one} />;
  }
  if (s.writes) {        // the board's writes, a switch each; where the file turns them all at once, a change writes each
    const whole = d.edits?.settings[igKey(s.writes)], v = whole ? whole.value : null, each = !!v && typeof v === "object";
    return (
      <div className="ig-group grid gap-gap" data-ig-writes="">
        <p className="strong m-0 font-semibold">{s.title}</p>
        {whole ? (     // every write at once, as today's Files' one Writes switch (the lib:connections parity row)
          <IgSetting at={s.writes} title="Writes" where={{ ...whole, title: "Writes", help: "Off: Mandately records and changes nothing on the board.",
            control: { kind: "switch" } as Control, value: each ? Object.values(v as Obj).every(Boolean) : !!v } as Where}
            ops={(x) => [{ op: "set", key: s.writes!, value: !!x }]} />
        ) : null}
        {(s.each || []).map((key) => {
          const w = d.edits?.settings[igKey(key)], name = key[key.length - 1];
          if (!w || !whole) return null;
          const ops = (x: unknown): Op[] => (each ? [{ op: "set", key, value: x }]
            : [{ op: "set", key: s.writes!, value: Object.fromEntries((s.each || []).map((k) => [k[k.length - 1], k === key ? x : !!v])) }]);
          const from = each ? {} : { counts: whole.counts, own_default: whole.own_default, layers: whole.layers };
          return <IgSetting key={name} at={key} where={{ ...w, ...from, value: each ? !!(v as Obj)[name] : !!v } as Where} ops={ops} />;
        })}
      </div>
    );
  }
  if (s.map) {
    return (
      <div className="ig-group grid gap-gap" data-ig-map={s.map.join(".")}>
        <p className="strong m-0 font-semibold">{s.title}</p>
        {(s.entries || []).map((key) => <IgSetting key={key.join(".")} at={key} title={key[key.length - 1]} />)}
        <SettingNew file={FILE} at={s.map} label={s.add || "Add"} placeholder={NAMED[s.map[s.map.length - 1]] || ""} titled={(n) => n} whySaid />
      </div>
    );
  }
  const rowsKey = igKey(s.rows || []);
  const rows = (s.entries || []).map((key) => d.edits?.settings[igKey(key)]?.value).filter((v) => v);
  const ops = (v: unknown): Op[] => (v === null ? [] : [{ op: "set", key: s.rows!, value: s.list ? [...rows, v] : [v] }]);
  return (
    <div className="ig-group grid gap-gap" data-ig-rows={(s.rows || []).join(".")}>
      <p className="strong m-0 font-semibold">{s.title}</p>
      {(s.entries || []).map((key, n) => <IgSetting key={key.join(".")} at={key} title={`${s.title}: ${n + 1}`} />)}
      {ui.adding[rowsKey] ? (
        <Card className="ig-new" data-ig-new={(s.rows || []).join(".")}>
          {s.next ? <IgSetting at={s.next} title={`${s.title}: ${rows.length + 1}`} ops={ops} /> : null}
          <Row><Button tone="ghost" data-ig-cancel="" onClick={() => set((u) => { const adding = { ...u.adding }; delete adding[rowsKey]; return { ...u, adding }; })}>Cancel</Button></Row>
        </Card>
      ) : <Button {...rights.starts()} data-ig-add={(s.rows || []).join(".")} onClick={() => set((u) => ({ ...u, adding: { ...u.adding, [rowsKey]: true } }))}>{s.add}</Button>}
    </div>
  );
}

/** A used card's settings: its own, then Advanced, the keys Mandately itself reads of its section, and Edit rules. */
function Settings({ i }: { i: Item }) {
  const { d } = useIg();
  const go = useGo();
  const p = d.edits?.cards[i.key];
  if (!p || !p.at) return null;
  return (
    <>
      <div className="ig-set grid gap-stack" data-ig-settings={i.key}>
        <p className="col-h m-0 font-semibold">Its settings</p>
        {p.own.map((s, n) => <Shaped key={n} s={s} />)}
      </div>
      <Advanced id={`ig-${i.key}`} title="what Mandately reads" sub={CORE[p.at[0]] || "What else Mandately reads for this connection, beyond its settings above."}>
        {() => (
          <>
            {p.core.map((s, n) => <Shaped key={n} s={s} />)}
            <Row data-change-in={i.key}>
              <Button startsChange onClick={() => go(`file:${FILE}`)}>Edit rules</Button>
              <Hint as="span">Opens connections.yml under Settings · Files.</Hint>
            </Row>
          </>
        )}
      </Advanced>
    </>
  );
}

/** Connect, for a card your rules leave out (UI28): the setting of its new entry, one row of the keys its connection
 *  takes, which starts from its kind alone, so its line shows at once. */
function Connect({ i, how }: { i: Item; how: string }) {
  const { d, ui, set } = useIg();
  const rights = useRights();
  const p = d.edits?.cards[i.key], c = p?.connect, w = d.edits?.connect[i.key];
  if (!c || !w) return null;
  if (!ui.connecting[i.key]) {
    return (
      <Row>
        <Button tone="primary" {...rights.starts()} data-ig-connect={i.key} onClick={() => set((u) => ({ ...u, connecting: { ...u.connecting, [i.key]: true } }))}>{how}</Button>
        {c.replaces ? <Hint as="span" data-ig-replaces="">{`Your rules name ${c.replaces} here now. This replaces it.`}</Hint> : null}
      </Row>
    );
  }
  const entry = (v: unknown) => ({ kind: c.kind, ...((v as Obj) || {}) }), sec = c.at[0];
  const ops = (v: unknown): Op[] => (c.replaces
    ? [{ op: "set", key: [sec, "kind"], value: c.kind }, ...c.drops.map((k) => ({ op: "remove", key: [sec, k] })),
      ...Object.entries((v as Obj) || {}).map(([k, x]) => ({ op: "set", key: [sec, k], value: x }))]
    : [{ op: "set", key: [sec], value: c.at.length === 2 && c.rows.length ? [...c.rows, entry(v)] : entry(v) }]);
  const says = (v: unknown) => (v === null ? "" : `${i.name} is added to your rules${v && Object.keys(v as Obj).length ? `: ${settingSaid(w.control, v)}` : ""}.`);
  const control = w.control as Control & { columns: Obj[] };
  const columns = (control.columns || []).map((col) => (col.key === "webhook" && col.kind === "text" ? { ...col, kind: "pick", options: d.edits?.secrets || [] } : col));
  return (
    <Card className="ig-new" data-ig-new={i.key}>
      <Setting file={FILE} at={c.at} where={{ ...w, title: `${how}: ${i.name}`, control: { ...control, columns } as Control }} start={{}} ops={ops} says={says} whySaid
        keep={`integrations connect ${i.key}`} />
      <Row><Button tone="ghost" data-ig-cancel="" onClick={() => set((u) => { const connecting = { ...u.connecting }; delete connecting[i.key]; return { ...u, connecting }; })}>Cancel</Button></Row>
    </Card>
  );
}

/** A card's panel, its own read as its drawer opens (/api/connection?key=), drawn in the screen's read with the card's
 *  facts and edits; its skeleton says it reads, so Go to waits for its settings (lib/reveal.ts). */
function PanelRead({ k }: { k: string }) {
  const ig = useIg();
  const read = useRead<Opened>("/api/connection", { key: k });
  return (
    <Part name="connection" read={read} shape={<FactsSkeleton n={4} label={false} />}>
      {(p) => <Ctx.Provider value={{ ...ig, d: { ...ig.d, facts: p.facts, edits: p.edits } }}><Panel i={p.item} /></Ctx.Provider>}
    </Part>
  );
}

// --- the gallery --------------------------------------------------------------------------------------------------------
function Gallery({ drawer }: { drawer: ReturnType<typeof useDrawer> }) {
  const { d } = useIg();
  return (
    <div className="ig-cats grid min-w-0 gap-card">
      {d.cats.map((c) => (
        <section key={c.name} className="ig-cat grid min-w-0 gap-gap" aria-label={c.name}>
          <h2 className="m-0 text-subheading">{c.name}</h2>
          <div className="ig-cards grid min-w-0 grid-cols-1 gap-gap wide:grid-cols-2 roomy:grid-cols-3">
            {c.items.map((i) => (
              <LinkCard key={i.key} drawer={drawer} item={i.key} on={drawer.item === i.key} quiet={!i.used} className="ig-card"
                data-card={i.key} data-tone={i.tone || "none"} data-opens={i.at ? `${FILE} ${i.at.join(".")}` : undefined}>
                <span className="ig-card-n font-semibold">{i.name}</span>
                <Badge tone={i.tone || "neutral"} data-status="" className="justify-self-start">{i.status}</Badge>
                <span className="ig-card-s text-small text-muted">{i.sub || " "}</span>
              </LinkCard>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

export default function Integrations(_: ScreenProps) {
  const drawer = useDrawer(PATHS["area:integrations:<key>"]);
  const [ui, set] = React.useState<Ui>({ tests: {}, token: null, adding: {}, connecting: {} });
  return (
    <ReadScreen<IG> route="/api/integrations" kicker="Settings" title="Integrations" lead={LEAD} run="mand ready" shape={<Card><RowsSkeleton n={6} /></Card>}
      localLead="What Mandately connects to, by what it does.">
      {(d) => {
        const items = d.cats.flatMap((c) => c.items);
        return (
          <Ctx.Provider value={{ d, ui, set }}>
            <div className="ig grid min-w-0 gap-card" data-integrations="">
              <ReadOnlySays />
              <Banner />
              {d.problem ? <Status tone="bad" data-problem="">{d.problem}</Status> : null}
              <Gallery drawer={drawer} />
            </div>
            <DetailDrawer drawer={drawer} name="connection" wide
              kicker={(k) => items.find((x) => x.key === k)?.cat || ""}
              title={(k) => items.find((x) => x.key === k)?.name || k}
              about={(k) => items.find((x) => x.key === k)?.about || ""}>
              {(k) => <PanelRead k={k} />}
            </DetailDrawer>
          </Ctx.Provider>
        );
      }}
    </ReadScreen>
  );
}
