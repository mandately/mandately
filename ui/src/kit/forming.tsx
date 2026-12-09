// Rules forming (STK-3074; shell.js `formingPanel` and its helpers): the answers people give the same way, counted toward
// the rule change Mandately proposes at 3 (core.proposals `forming`, GET /api/forming). Propose opens the pull request
// the watch's own pass would open (POST /api/propose): the person only approves it, and nobody edits YAML. Not now holds
// a ready change from the watch's own pass until the next same answer; Never propose this stops counting the pattern;
// Undo ends either. Each is kept on the ledger as the person, with the time, and the watch reads it (POST /api/forming,
// core.proposals `decide`, STK-3102). The panel sits on Inbox's Rules forming tab and on the release and merge phases of
// Flows > Issues, where it lists the rules of that step's right (and of the chosen class). Today's hooks are kept:
// `[data-forming]`, `[data-forming-rule]` with `data-state`, `.s-row-t`, `.s-row-d`, `.forming[data-count]`,
// `[data-propose]`, `[data-proposed]` (the proposed pull request: Propose's line, or the open row's link where nobody
// proposed it on this page), `[data-decide]`, `[data-never]`, `[data-forming-none]`.
import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useRead } from "@/lib/reads";
import { READ_ONLY } from "@/lib/rights";
import { useSession } from "@/lib/session";
import { pluralOf, when } from "@/lib/words";
import { Confirm } from "./confirm";
import { Button } from "./controls";
import { Badge, Card, Hint, Label, NotRead, Status } from "./parts";

export type Forming = {
  rule: string; title: string; word: string; klass: string; right?: string | null; playbook?: string | null;
  phase?: string | null; evidence?: boolean; state: "forming" | "ready" | "deferred" | "open" | "never";
  count: number; of: number; issues: string[]; by?: string | null; at?: string | null; path?: string | null;
  can_propose: boolean; can_decide: boolean; why?: string | null; url?: string | null; pull_request?: string | null;
};
export type FormingRead = { forming: Forming[]; repo?: string | null; reading?: boolean; as_of?: string };

/** The rules forming, read once for every part of the page that shows them (a kept read, renewed by the push). */
export function useForming() {
  const team = useSession().session?.mode === "team";
  return useRead<FormingRead>("/api/forming", {}, team);
}

/** How many rules are forming, for a count beside a name: a pattern never proposed is left out; null before the read. */
export const formingN = (data: FormingRead | undefined) => (data ? data.forming.filter((f) => f.state !== "never").length : null);

export function formingText(f: Forming): string {
  const issues = f.issues.join(", ");
  const who = `${f.by || "A person"} said`, on = f.at ? ` on ${when(f.at)}` : "";
  const next = f.evidence ? "the next comparison" : "the next same answer";
  if (f.state === "never") return `${f.evidence ? `Mandately compared its decisions for class ${f.klass} work with your rows on ${issues}.`
    : `You answered ${f.word} on ${issues}.`} ${who} never propose this${on}, so Mandately stopped counting it.`;
  if (f.evidence) return `Mandately compared its decisions for class ${f.klass} work with your rows on ${issues}. They agree often enough to widen the rule.`
    + (f.state === "deferred" ? ` ${who} not now${on}. Mandately opens the pull request after ${next}, or you can propose it now.` : "");
  const said = `You answered ${f.word} on ${issues}.`;
  if (f.state === "deferred") return `${said} ${who} not now${on}. Mandately opens the pull request after ${next}, or you can propose it now.`;
  if (f.state === "open") return `${said} Mandately proposed the change. Its pull request waits for the owner's go.`;
  if (f.state === "ready") return `${said} Mandately opens the pull request on its next pass, or you can propose it now.`;
  return `${said} ${pluralOf(f.of - f.count, "more same answer", "more same answers")} and Mandately proposes this rule change.`;
}

/** The count toward the rule: a dot for each answer it takes (up to 6), and its words; `words={false}` the dots alone,
 *  where a sentence beside it says the count. */
export function FormingCount({ f, words = true }: { f: Forming; words?: boolean }) {
  const said = f.state === "open" ? `${f.count} of ${f.of}: proposed` : f.state === "ready" ? `${f.count} of ${f.of}: ready to propose`
    : f.state === "deferred" ? `${f.count} of ${f.of}: not now` : `${f.count} of ${f.of}`;
  return (
    <span className="forming inline-flex items-center gap-gap text-small text-muted" data-count={`${f.count} of ${f.of}`}>
      {f.of <= 6 ? (
        <span className="fdots inline-flex gap-inline" aria-hidden="true">
          {Array.from({ length: f.of }, (_, i) => (
            <i key={i} className={cn("fdot block size-gap rounded-full border border-solid border-accent", i < f.count ? "fdot-on bg-accent" : "bg-transparent")} />
          ))}
        </span>
      ) : null}
      {words ? <span>{said}</span> : null}
    </span>
  );
}

const forming = (client: ReturnType<typeof useQueryClient>) => client.invalidateQueries({ queryKey: ["/api/forming"] });

type Opened = { pull_request?: string; url?: string };

// What Propose opened, said on its row. The row keeps it, not Propose: the stack's re-read of the count may land before
// or after Propose's answer and draw the row open, which has no Propose (CI run 46131171910), so the line stays drawn
// whichever lands first, until the person leaves the page.
function Proposed({ f, opened }: { f: Forming; opened: Opened }) {
  const pr = opened.pull_request || f.pull_request || "", url = opened.url || f.url;
  return (
    <div className="word" data-propose={f.rule}>
      <p className="posted m-0 text-small text-accent" role="status" data-proposed={pr}>
        Proposed: {pr || "the pull request"} is open. {url ? <a href={url} target="_blank" rel="noopener noreferrer">Open the pull request</a> : null}
      </p>
    </div>
  );
}

// Propose: the same confirmation as a word; the pull request it opened goes to the row (`onOpened`), whose `Proposed`
// says it. useMutation's own onSuccess runs even when the row drew open before the answer and Propose is gone. A refusal
// says why, and nothing was opened.
function Propose({ f, onOpened }: { f: Forming; onOpened: (r: Opened) => void }) {
  const client = useQueryClient();
  const [open, setOpen] = React.useState(false);
  const [error, setError] = React.useState("");
  const m = useMutation({
    mutationFn: () => api<Opened>("/api/propose", { rule: f.rule }),
    meta: { inPlace: true },
    // the count reads open when the stack says it changed, or on the next look
    onSuccess: (r) => { onOpened(r); setOpen(false); void client.invalidateQueries({ queryKey: ["/api/forming"], refetchType: "none" }); },
    onError: (e: Error) => { setError(e.message); setOpen(false); },
  });
  return (
    <div className="word grid justify-items-start gap-inline" data-propose={f.rule}>
      <Confirm label="Propose" tone="primary" disabled={!f.can_propose} open={open}
        onOpenChange={(o) => { setOpen(o); if (o) setError(""); }} busy={m.isPending} onYes={() => m.mutate()}
        yes="Open the pull request" title={`Propose ${f.title}`}
        question={`Propose "${f.title}"? It changes one line of ${f.path || ".mandately/classes.yml"}, as a pull request. It merges when the owner says go.`}
        refused={error || undefined} />
      {f.can_propose ? null : <Hint as="span">{f.why ? `Nothing can open it yet: ${f.why}.` : READ_ONLY}</Hint>}
    </div>
  );
}

// Not now, Never propose this and Undo: one click each, kept on the ledger as you, then the count is read again. Undo is
// the way back, so none asks first. A refusal says why, and nothing was recorded.
function Decide({ f, say, label, hint }: { f: Forming; say: "not_now" | "never" | "undo"; label: string; hint?: boolean }) {
  const client = useQueryClient();
  const m = useMutation({
    mutationFn: () => api("/api/forming", { rule: f.rule, word: f.word, say }),
    meta: { inPlace: true },
    onSuccess: () => forming(client),
  });
  return (
    <span className="word inline-grid justify-items-start gap-inline" data-decide={say}>
      <Button tone="ghost" disabled={!f.can_decide} busy={m.isPending} onClick={() => m.mutate()}>{label}</Button>
      {hint && !f.can_decide ? <Hint as="span">{READ_ONLY}</Hint> : null}
      {m.error ? <Status tone="bad">{m.error.message}</Status> : null}
    </span>
  );
}

function FormingRow({ f }: { f: Forming }) {
  const [opened, setOpened] = React.useState<Opened | null>(null);
  const propose = opened ? <Proposed f={f} opened={opened} /> : <Propose f={f} onOpened={setOpened} />;
  return (
    <div className="s-row forming-row grid min-w-0 gap-gap border-0 border-b border-solid border-border p-card last:border-b-0 roomy:grid-cols-[minmax(0,1fr)_auto] roomy:items-start"
      data-forming-rule={f.rule} data-state={f.state}>
      <div className="s-row-l grid min-w-0 gap-inline">
        <p className="s-row-t m-0 font-semibold">{f.title}</p>
        <p className="s-row-d m-0 text-small text-muted">{formingText(f)}</p>
        <FormingCount f={f} />
      </div>
      <div className="s-row-c said-c flex flex-wrap items-start gap-gap">
        {f.state === "open" ? (opened ? propose : f.url
          ? <a className="btn inline-flex min-h-control items-center rounded-button border border-solid border-input-border bg-card px-card text-small font-medium text-text no-underline hovered:border-text"
            href={f.url} target="_blank" rel="noopener noreferrer" data-proposed={f.pull_request || ""}>Open the pull request</a>
          : <span className="mono font-code text-code" data-proposed={f.pull_request || ""}>{f.pull_request || ""}</span>) : null}
        {f.state === "ready" ? <>{propose}<Decide f={f} say="not_now" label="Not now" /></> : null}
        {f.state === "deferred" ? <>{propose}<Decide f={f} say="undo" label="Undo" /></> : null}
        {f.state === "forming" || f.state === "ready" || f.state === "deferred"
          ? <Decide f={f} say="never" label="Never propose this" hint={f.state === "forming"} /> : null}
        {f.state === "never" ? <><Badge data-never="">Never proposed</Badge><Decide f={f} say="undo" label="Undo" hint /></> : null}
      </div>
    </div>
  );
}

/** The rules forming, filtered: a classes.yml right counts its asks (`right`); any other phase the answers that end it
 *  (`playbook`, `phase`); `klass` and its name narrow it to one class. */
export function FormingPanel({ right = null, klass = null, klassName, playbook = null, phase = null }: {
  right?: string | null; klass?: string | null; klassName?: string; playbook?: string | null; phase?: string | null;
}) {
  const team = useSession().session?.mode === "team";
  const read = useForming();
  const rows = (read.data?.forming || []).filter((f) => (!right || (f.right === right && !f.playbook))
    && (!phase || (f.playbook === playbook && f.phase === phase)) && (!klass || f.klass === klass));
  const none = right || phase ? `Nothing is forming at this step${klass ? ` for ${klassName || `class ${klass}`} work` : ""}: no answer was given 3 times.`
    : "Nothing is forming: no answer was given 3 times.";
  return <FormingList rows={rows} none={none} state={!team ? "local" : read.isError ? { error: read.error.message } : read.isPending ? "reading" : "read"} />;
}

/** The panel as it draws: its rows, or what it says while it reads, when the read failed, on mand admin with no stack,
 *  and when nothing is forming (`none`). */
export function FormingList({ rows, none, state }: {
  rows: readonly Forming[]; none: string; state: "read" | "reading" | "local" | { error: string };
}) {
  return (
    <section className="forming-sec grid min-w-0 gap-gap" data-forming="" aria-label="Rules forming">
      <Label>Rules forming</Label>
      <Hint>When you give the same answer 3 times, Mandately writes the rule change as a pull request. The owner's go merges it.</Hint>
      {state === "local" ? <NotRead />
        : typeof state === "object" ? <Status tone="bad">{state.error}</Status>
        : state === "reading" ? <Hint>Counting your answers…</Hint>
        : rows.length ? <Card className="forming-list gap-0 p-0 wide:p-0">{rows.map((f) => <FormingRow key={`${f.rule} ${f.word}`} f={f} />)}</Card>
        : <Hint data-forming-none="">{none}</Hint>}
    </section>
  );
}
