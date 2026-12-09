// What the commands and the engine know of the issue (cli/issue.py `_readings`, STK-4496; rows 2.11, 2.94, 2.96, 2.98,
// 2.100 and 2.107 to 2.112 of 11_ui_gaps.md section 2), each read from the ledger, read only, with its rule and file:
// what an agent hears (the brief as `mand brief` and the brief tool give it; the hook that gives it to a person's
// session stays in the terminal), the consent as read, the plan, kind and playbook, checked starts, host-session work,
// `after`, close on landing, the landing and the review rounds. Hooks: `[data-hears]`, `[data-brief-words]`,
// `[data-hears-fact]`, `[data-consent-read]`, `[data-consent-block]`, `[data-consent-binds]`, `[data-consent-filing]`,
// `[data-plan]`, `[data-plan-of]`, `[data-plan-item]`, `[data-planners]`, `[data-plan-check]`, `[data-typed]`,
// `[data-typed-history]`, `[data-host]`, `[data-after]`, `[data-after-lifted]`, `[data-after-date]`, `[data-starts]`,
// `[data-start-waits]`, `[data-start-missed]`, `[data-twins]`, `[data-environment]`, `[data-close-held]`,
// `[data-landing]`, `[data-land]`, `[data-land-refused]`, `[data-rounds]`.
import * as React from "react";
import { Fold } from "@/kit/advanced";
import { AppLink } from "@/kit/link";
import { Card, Diff, Hint, Label, Row, Said, Status } from "@/kit/parts";
import { pathOf } from "@/lib/paths";
import { andList, clockOrDay, orList, pluralOf } from "@/lib/words";
import { PATHS } from "@/shell/screens";
import { classSays, state, useIssue, type Said as Line, type Typed } from "./data";
import { IpRule } from "./rule";

const HINT = "hint m-0 text-small text-muted";
const LIST = "m-0 grid list-none gap-inline p-0 text-small [overflow-wrap:anywhere]";
const CARD = "ip-card content-start gap-gap";

const Issue = ({ k }: { k: string }) => <AppLink to={pathOf(`issue:page:${k}`, PATHS) || "/"} className="mono font-code text-code">{k}</AppLink>;

/** Lines of the ledger, each with when, what the engine said and its rule. */
function Lines({ lines, hook }: { lines: Line[]; hook: string }) {
  return (
    <ul className={LIST}>
      {lines.map((l, i) => (
        <li key={`${l.at} ${i}`} {...{ [hook]: "" }} className="grid gap-px">
          <span><Said text={`${clockOrDay(l.at)}: ${l.said}`} /></span>
          <IpRule r={l.rule} />
        </li>
      ))}
    </ul>
  );
}

// --- what an agent hears (2.11) ---------------------------------------------------------------------------------------
// The brief, word for word as `mand brief` prints it and the brief tool says it, then what it tells, fact by fact.
export function HearsFold() {
  const { d } = useIssue();
  const h = d.hears;
  const bound = (v: string[] | null) => (v === null ? "not bound" : v.join(", ") || "none");
  const facts: [string, string, string][] = [
    ["state", "On the board", state(h.state)],
    ["class", "Class", `${h.class}, ${classSays({ name: h.class, key: h.class, start: h.start, merge: h.merge })}`],
    ["waits", "Waits for", h.waits_for ? `a \`${h.waits_for}\`` : "no word: it may start"],
    ["hold", "Hold", h.hold_by ? `${h.hold_by} said \`hold\`` : "none stands"],
    ["scope", "Files it may change", bound(h.consent.scope)],
    ["keys", "Keys", bound(h.consent.keys)],
    ...h.consent.other.map((o, i): [string, string, string] => [`other ${i}`, "Also in its consent", o]),
    ["go", "Always the owner's go", h.go_paths.join(", ") || "no path"],
    ...h.asks.map((a, i): [string, string, string] => [`ask ${i}`, "Ask", `${a.what || "a decision"} ${a.reply
      ? `${a.by || "Someone"} replied \`${a.reply}\`.` : "It is open."}`]),
    ...h.spends.map((s, i): [string, string, string] => [`spend ${i}`, "Paid step", `${s.usd} USD (${s.kind}) for ${s.what}, ${s.approved
      ? "approved" : "not approved"}`]),
  ];
  return (
    <Fold id={`hears ${d.key}`} title="What an agent hears" hooks={{ "data-hears": d.key }}
      sub={<Said text="Its brief, as `mand brief` and Mandately's brief tool give it, read from your ledger." />}>
      <p className="say m-0 rounded-control bg-page px-control-x py-control-y text-small [overflow-wrap:anywhere]" data-brief-words="">
        <Said text={h.words} />
      </p>
      <IpRule r={h.words_rule} />
      <ul className={LIST}>
        {facts.map(([k, label, v]) => (
          <li key={k} data-hears-fact={k}><span className="text-muted">{`${label}: `}</span><Said text={v} /></li>
        ))}
      </ul>
      <Hint>Claude Code's hook gives a person's session the same words after a compaction. That stays in the terminal.</Hint>
      <IpRule r={h.rule} />
    </Fold>
  );
}

// --- the consent as read (2.94) ---------------------------------------------------------------------------------------
// The description's block as the watch read it, the blocks posted since, what it binds now, and what its filing lacked.
export function ConsentRead() {
  const { d } = useIssue();
  const c = d.consent_read, now = d.issue.consent;
  const binds = now.scope === null && now.keys === null && !now.other.length ? "nothing: no line binds it"
    : [now.scope === null ? null : `files ${now.scope.join(", ") || "none"}`, now.keys === null ? null : `keys ${now.keys.join(", ") || "none"}`,
      ...now.other.map(([k, b]) => `${k} ${b}`)].filter(Boolean).join("; ");
  return (
    <Card className="ip-consent-read gap-gap" aria-label="The consent as read" data-consent-read="">
      <Label>The consent as read</Label>
      {c.block ? (
        <>
          <Diff lines={c.block.split("\n")} wrap data-consent-block="" />
          <p className={HINT}>{c.fixed ? `Read from its description. It stands as read at its start, ${clockOrDay(c.fixed)}.`
            : "Read from its description. It follows the description until the work is released."}</p>
        </>
      ) : <p className={HINT}>{c.parent ? <>{"It has no block of its own, so "}<Issue k={c.parent} />{"'s binds it."}</> : "Its description holds no consent block."}</p>}
      {c.comments.map((x, i) => (
        <React.Fragment key={`${x.at} ${i}`}>
          <p className={HINT}>{`${x.by || "Someone"} added a block at ${clockOrDay(x.at)}:`}</p>
          <Diff lines={String(x.text || "").split("\n")} wrap />
        </React.Fragment>
      ))}
      <p className="m-0 text-small [overflow-wrap:anywhere]" data-consent-binds=""><Said text={`It binds ${binds}.`} /></p>
      {c.parent ? <IpRule r={c.parent_rule} /> : null}
      <IpRule r={c.rule} />
      {c.filing.length ? <Lines lines={c.filing} hook="data-consent-filing" />
        : <p className={HINT} data-consent-filing="">{c.checked ? "Its filing lacked nothing its class and playbook name." : "No filing check read it."}</p>}
      {c.lacks.length ? <Status tone="warn">{`It still lacks ${andList(c.lacks)}.`}</Status> : null}
      <Row><IpRule r={c.filing_rule} /><IpRule r={c.needs_rule} /></Row>
    </Card>
  );
}

// --- the plan (2.96) --------------------------------------------------------------------------------------------------
export function PlanCard() {
  const { d } = useIssue();
  const p = d.plan;
  const who = andList(p.planners.map((x) => x.role));
  return (
    <Card className={CARD} aria-label="The plan" data-plan="">
      <Label>The plan</Label>
      {p.of ? <p className={HINT} data-plan-of="">{`Item ${p.of.order ?? "?"} of ${p.of.items} in `}<Issue k={p.of.request} />{"'s plan."}</p> : null}
      {p.items.length ? (
        <ol className="m-0 grid gap-inline pl-card text-small [overflow-wrap:anywhere]">
          {p.items.map((i) => (
            <li key={i.key} data-plan-item={i.key}>
              <Issue k={i.key} />
              <Said text={` ${i.title || ""}, ${i.role || "no role"}, ${i.closed ? "closed" : state(i.state) || "not filed yet"}${i.after ? `, after ${i.after}` : ""}`} />
            </li>
          ))}
        </ol>
      ) : <p className={HINT}>{p.of ? "It is an item: it has no plan of its own." : `No plan yet. ${who || "No role"} may split it into items once it is released.`}</p>}
      <IpRule r={p.rule} />
      <p className="m-0 text-small" data-planners="">{who ? `Who may plan: ${who}.` : "No role of yours may plan."}</p>
      <IpRule r={p.planners_rule} />
      <p className="m-0 text-small">The three checks on every plan change:</p>
      <ul className={LIST}>
        {p.checks.map((c) => (
          <li key={c.check} data-plan-check={c.check} data-found={c.found.length}>
            <Said text={`${c.why[0]?.toUpperCase() || ""}${c.why.slice(1)}: ${c.found.length ? c.found.join(" ") : "nothing found here."}`} />
          </li>
        ))}
      </ul>
      <IpRule r={p.checks_rule} />
    </Card>
  );
}

// --- kind and playbook, host-session work, after (2.98, 2.108, 2.109): the lines of Facts ---------------------------
const FROM: Record<string, (t: Typed) => string> = {
  confirmed: () => "from a person's confirmation of the Planner's draft", board: (t) => `from the board's \`${t.mark || "kind"}\` mark`,
  default: () => "your rules' default playbook", none: () => "no mark on the board says it" };

export function TypedLines() {
  const { d } = useIssue();
  const t = d.typed;
  return (
    <div className="grid min-w-0 gap-inline" data-typed="">
      {([["kind", "Kind of work", t.kind], ["playbook", "Playbook", t.playbook]] as const).map(([k, label, v]) => (
        <div key={k} className="grid gap-px" data-typed-of={k}>
          <p className={HINT}><Said text={`${label}: ${v.value || "not typed"}, ${(FROM[v.from] || FROM.none)(v)}.`} /></p>
          <IpRule r={v.rule} />
        </div>
      ))}
      {t.history.length ? <Lines lines={t.history} hook="data-typed-history" /> : null}
    </div>
  );
}

export function HostLines() {
  const { d, name } = useIssue();
  const h = d.host;
  if (!h.host && !h.covered_by) return null;
  return (
    <div className="grid min-w-0 gap-inline" data-host="">
      {h.host ? <p className={HINT}><Said text={h.take ? `It is host-session work. ${name(h.take.by)} took it at ${clockOrDay(h.take.at)}, which started it.`
        : "It is host-session work: it starts when a person's session takes it."} /></p> : null}
      {h.host && h.covers.length ? <p className={HINT} data-host-covers="">{"The take covers "}{h.covers.map((k, i) => (
        <React.Fragment key={k}>{i ? (i === h.covers.length - 1 ? " and " : ", ") : null}<Issue k={k} /></React.Fragment>))}{"."}</p> : null}
      {h.covered_by ? <p className={HINT} data-host-covered="">{`${name(h.covered_by.by)}'s take of `}<Issue k={h.covered_by.issue} />{` at ${clockOrDay(h.covered_by.at)} covers it.`}</p> : null}
      <Row><IpRule r={h.rule} />{h.covers.length || h.covered_by ? <IpRule r={h.covers_rule} /> : null}</Row>
    </div>
  );
}

export function AfterLines() {
  const { d } = useIssue();
  const a = d.after;
  if (!a.said) return null;
  const open = a.names.filter((n) => !n.closed);
  return (
    <div className="grid min-w-0 gap-inline" data-after={open.map((n) => n.key).join(" ")}>
      {a.names.length ? <p className={HINT}><Said text={open.length
        ? `It waits on ${andList(open.map((n) => `${n.key} (${n.read ? state(n.state) : "not read yet"})`))} to close first. It goes once each closes, and Mandately wakes whoever holds it.`
        : `Each issue its \`after\` names closed: ${andList(a.names.map((n) => n.key))}. It waits on none of them.`} /></p> : null}
      <IpRule r={a.rule} />
      {a.lifted.length ? <Lines lines={a.lifted} hook="data-after-lifted" /> : null}
      {a.names.length ? <IpRule r={a.lift_rule} /> : null}
      {a.dates.length ? (
        <>
          <p className={HINT} data-after-date={a.dates.join(" ")}><Said text={`Its \`after\` names ${andList(a.dates)}. A date holds nothing there, so Overview names it until a person takes it out.`} /></p>
          <IpRule r={a.dates_rule} />
        </>
      ) : null}
    </div>
  );
}

// --- checked starts (2.107), under Now ----------------------------------------------------------------------------------
const VIA: Record<string, string> = { mention: "mentioned by an agent", dispatch: "given it" };

export function StartsCard() {
  const { d, name } = useIssue();
  const s = d.starts, held = d.closing.held;
  const empty = !s.waiting.length && !s.missed.length && !s.twins && !s.environment.length && !s.notes.length;
  return (
    <Card className={CARD} aria-label="Checked starts" data-starts="">
      <Label>Checked starts</Label>
      {s.waiting.map((w) => (
        <p key={w.agent} className={HINT} data-start-waits={w.missed ? "missed" : "waits"}>
          <Said text={w.missed ? `${w.name || name(w.agent)}, ${VIA[w.via || ""] || w.via} at ${clockOrDay(w.since)}, started no run${w.tries
            ? `. Woken once more ${pluralOf(w.tries, "time", "times")}` : ""}.` : `It waits for ${w.name || name(w.agent)}'s run, ${VIA[w.via || ""] || w.via} at ${clockOrDay(w.since)}.`} />
        </p>
      ))}
      {s.missed.length ? <Lines lines={s.missed} hook="data-start-missed" /> : null}
      {s.waiting.length || s.missed.length ? <IpRule r={s.rule} /> : null}
      {s.twins ? (
        <p className={HINT} data-twins={s.twins.keys.join(" ")}>{"At its admission it read like "}{s.twins.keys.map((k, i) => (
          <React.Fragment key={k}>{i ? (i === s.twins!.keys.length - 1 ? " and " : ", ") : null}<Issue k={k} /></React.Fragment>))}
          {". A person decides whether they are one piece of work."}</p>
      ) : null}
      {s.twins ? <IpRule r={s.twins_rule} /> : null}
      {[...s.notes, ...s.environment].map((e, i) => <p key={i} className={HINT} data-environment=""><Said text={e} /></p>)}
      {s.notes.length || s.environment.length ? <IpRule r={s.environment_rule} /> : null}
      {empty ? <p className={HINT}>Every run it waited for started. Nothing reads like it, and its plan's checks say nothing of its tests.</p> : null}
      {held ? <><p className={HINT} data-close-held=""><Said text={held.said} /></p><IpRule r={d.closing.holds_rule} /></> : null}
    </Card>
  );
}

// --- the landing and the review rounds (2.111, 2.112), in Reviews ------------------------------------------------------
export function RoundsList() {
  const { d } = useIssue();
  return (
    <ul className={LIST} data-rounds="">
      {d.rounds.map((r) => (
        <li key={r.state} className="grid gap-px" data-round-state={r.state} data-over={r.over ?? ""}>
          <span><Said text={`${r.state ? `The review at \`${r.state}\`` : "The review"}: ${r.rounds} of ${pluralOf(r.cap, "round", "rounds")} of changes. The review that counts there is ${orList(r.by.map((x) => `the ${x}'s`)) || "nobody's"}.${r.over
            ? ` Round ${r.over} is past the cap: it waits for a person's release.` : ""}`} /></span>
          <Row><IpRule r={r.rule} /><IpRule r={r.by_rule} /></Row>
        </li>
      ))}
    </ul>
  );
}

export function LandingList() {
  const { d } = useIssue();
  const l = d.landing;
  return (
    <div className="grid min-w-0 gap-inline" data-landing="">
      <Label>The landing</Label>
      {l.lands.map((x) => (
        <div key={x.change} className="grid gap-px text-small [overflow-wrap:anywhere]" data-land={x.change}>
          <span><Said text={`${x.said || `Landed ${x.change}.`} Pushed unchanged to \`${x.branch || "its land branch"}\`${x.from ? ` from \`${x.from}\`` : ""}${x.at ? ` at ${clockOrDay(x.at)}` : ""}.`} /></span>
          <IpRule r={x.rule} />
        </div>
      ))}
      {l.refused.length ? <Lines lines={l.refused} hook="data-land-refused" /> : null}
      {!l.lands.length && !l.refused.length ? <p className={HINT}>The Lander landed no commit of it. It lands a commit the review passed for an agent that may not push.</p> : null}
      <IpRule r={l.zone_rule} />
    </div>
  );
}
