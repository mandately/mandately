// A finding's page (STK-4545), on the kit's ItemPage: one finding the watch keeps on the ledger, at /findings/<key> under
// Overview, which lists each open finding. Its kind and subject the heading, its state its status, since when and its
// heals its line, the action that clears it and its issue its actions; then its tabs (`?tab=`): Overview (where its
// spell stands: the heal that acted, when it is checked, a heal that did not hold, whom it went on to; what a heal reads
// of it, folded; its latest moves) and History (every move of the row across its spells, newest first). Everything
// comes from /api/finding (cli/finding.py), read as of the time it says.
//
// Hooks kept: `[data-finding-page=<key>]` holds the read, `[data-finding-error]`, `[data-finding-read]`,
// `[data-spell]` each fact of the spell, `[data-move]` each move with `data-to` its state, `[data-clears]`.
import { Fold } from "@/kit/advanced";
import { EvidenceRow } from "@/kit/figures";
import { FirstRows } from "@/kit/first-rows";
import { LinkButton } from "@/kit/link";
import { ItemPage, type ItemTab, type Kept } from "@/kit/page";
import { Badge, Card, Hint, Label, RuleRef, Said, TitledCard, type Rule, type Tone } from "@/kit/parts";
import { STATES, subjectOf, type Finding } from "@/lib/findings";
import { pluralOf, whenShort } from "@/lib/words";
import type { ScreenProps } from "@/shell/screens";

type Move = { at: string; from?: string | null; to: string; by: string; rule: string; said: string };
type Gone = { at: string; by?: string; roles?: string[]; rights?: string[]; people_at?: string | null };
type FindingRead = Kept & {
  finding: Finding & { facts: Record<string, unknown>; issue?: string | null; last_seen: string; closed?: string | null; heal?: string;
    tries?: Record<string, number>; verify_at?: string; healed_at?: string; failing_since?: string; streak?: number; escalated?: Gone;
    owner?: string };
  clears: { how: string; where: string; label: string; rule: Rule };
  history: Move[];
};

const TABS: readonly ItemTab<FindingRead>[] = [
  { value: "overview", label: "Overview", hooks: { "data-tab": "overview" } },
  { value: "history", label: "History", count: (d) => d.history.length, hooks: { "data-tab": "history" } }];
const LATEST = 5;              // the moves Overview shows; History has them all

const stateOf = (s: string): [string, Tone] => STATES[s] || [s, "neutral"];

export default function FindingScreen({ view }: ScreenProps) {
  // the key its address names; none while the shell moves on to another screen's view, so nothing is read then
  const key = view.startsWith("finding:page:") ? view.slice("finding:page:".length) : "";
  if (!key) return null;
  return (
    <ItemPage<FindingRead> route="/api/finding" query={{ key }} kicker="Overview · Finding" name={key} tabs={TABS} tabsLabel="Finding"
      nameOf={(d) => <><code className="font-code">{d.finding.kind}</code>{d.finding.subject ? ` on ${subjectOf(d.finding.subject)}` : ""}</>}
      status={(d) => { const [words, tone] = stateOf(d.finding.state); return <Badge tone={tone} data-state={d.finding.state}>{words}</Badge>; }}
      meta={(d) => <Line f={d.finding} />} actions={(d) => <Clears d={d} />}
      hook="finding-page" hookValue={key} errorHook="finding-error" again="finding-read">
      {(tab, d) => (tab === "history" ? <Moves moves={d.history} first={20} /> : <Spell d={d} />)}
    </ItemPage>
  );
}

// Its line: since when this spell stands (or when it cleared), how many heals it had, and which spell it is.
function Line({ f }: { f: FindingRead["finding"] }) {
  const spell = f.spell > 1 ? ` It came back: spell ${f.spell}.` : "";
  const seen = f.closed ? `Found ${whenShort(f.since)}, cleared ${whenShort(f.closed)}.` : `Found ${whenShort(f.since)}, last seen ${whenShort(f.last_seen)}.`;
  return <Hint small={false} data-finding-line="">{seen} {f.attempts ? `${pluralOf(f.attempts, "heal", "heals")} so far.` : "No heal yet."}{spell}</Hint>;
}

// What clears it: the screen that holds its row, or its issue, as Overview's What is off opens it.
function Clears({ d }: { d: FindingRead }) {
  const c = d.clears;
  const to = c.how === "issue" ? `/issues/${encodeURIComponent(c.where)}` : c.how === "view" ? c.where : "";
  return to ? <LinkButton to={to} tone="ghost" data-clears={c.how}>{c.label}</LinkButton> : null;
}

// Where its spell stands, what a heal reads of it, and its latest moves.
function Spell({ d }: { d: FindingRead }) {
  const f = d.finding;
  const gone = f.escalated;
  const to = gone ? [...(gone.roles || []).map((r) => `the ${r} role`), ...(gone.rights || []).map((r) => `the people who hold \`${r}\``)] : [];
  const facts: [string, string][] = [
    ...(f.heal ? [["Heal", `\`${f.heal}\`${f.tries?.[f.heal] ? `, ${pluralOf(f.tries[f.heal], "time", "times")}` : ""}`] as [string, string]] : []),
    ...(f.verify_at && f.state === "verifying" ? [["Checked again from", whenShort(f.verify_at)] as [string, string]] : []),
    ...(f.failing_since ? [["Did not hold since", `${whenShort(f.failing_since)}${f.streak ? `, ${pluralOf(f.streak, "heal", "heals")} in a row` : ""}`] as [string, string]] : []),
    ...(gone ? [["Went on", `${whenShort(gone.at)}${to.length ? `, to ${to.join(" and ")}` : ""}`] as [string, string]] : []),
    ...(f.owner === "ops" ? [["Owner", "Ops, through the incidents connection"] as [string, string]] : []),
  ];
  const read = Object.entries(f.facts || {});
  return (
    <>
      <TitledCard title="Where it stands" data-spell-card="">
        {facts.length ? facts.map(([k, v]) => (
          <p key={k} className="m-0" data-spell={k}><Label as="span">{k}</Label> <Said text={v} /></p>
        )) : <Hint data-spell="none">{f.closed ? "It cleared before any heal acted on it." : "No heal row acts on it yet: it shows on Overview until it clears."}</Hint>}
        <RuleRef rule={d.clears.rule} />
      </TitledCard>
      {read.length ? (
        <Card>
          <Fold id="finding facts" title="What a heal reads of it" sub="The facts the watch keeps on the finding for its heal.">
            {() => <EvidenceRow facts={read.map(([k, v]) => [k, typeof v === "string" ? v : JSON.stringify(v)] as const)} />}
          </Fold>
        </Card>
      ) : null}
      <TitledCard title="Latest moves"><Moves moves={d.history} first={LATEST} /></TitledCard>
    </>
  );
}

// Moves of the row, newest first: when, the state it went to, what was said and the rule it was recorded under.
function Moves({ moves, first }: { moves: Move[]; first: number }) {
  if (!moves.length) return <Hint>Nothing recorded on it yet.</Hint>;
  return (
    <FirstRows rows={moves} first={first} noun="moves">
      {(shown, more) => (
        <>
          <ol className="m-0 grid list-none p-0" aria-label="Moves, newest first">
            {shown.map((m, i) => {
              const [words, tone] = stateOf(m.to);
              return (
                <li key={`${m.at} ${m.rule} ${i}`} className="grid min-w-0 gap-inline border-0 border-t border-solid border-border py-stack first:border-t-0 roomy:grid-cols-[auto_auto_minmax(0,1fr)] roomy:items-baseline roomy:gap-x-stack"
                  data-move={m.rule} data-to={m.to}>
                  <Hint as="span">{whenShort(m.at)}</Hint>
                  <Badge tone={tone} className="justify-self-start">{words}</Badge>
                  <span className="grid min-w-0 gap-px">
                    {m.said ? <span className="min-w-0 break-words"><Said text={m.said} /></span> : null}
                    <code className="font-code text-small text-muted">{m.rule}</code>
                  </span>
                </li>
              );
            })}
          </ol>
          {more}
        </>
      )}
    </FirstRows>
  );
}
