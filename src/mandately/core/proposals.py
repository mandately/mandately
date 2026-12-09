# SPDX-License-Identifier: BUSL-1.1
"""Rule proposals: the same ask, answered the same way on three issues, becomes a pull request that changes the rule.

An ask the rules raised (core.asks `for_verdict`) names the rule line it was raised under (`data.rule`,
`classes.C.merge@<version>`). When people answered the same ask the same way on as many different issues as the
`answers` row of lifecycle.yml `repeats.sources` says (`bar`: the default pack's 3; REPEATS without the row), the rule
asks for a word they always give, and the watch proposes the one-line change: that class's right set to `alone` in
`.mandately/classes.yml`, every other line and comment kept, as a pull request through the git connection
(`Forge.propose`). The same ask is the same rule line, its version stripped, for the same right (`data.needs`),
answered with the same word (`data.word`). Each issue counts once, and so does a word said once for several issues (a
forwarded copy, ledger.FORWARDED). Counted are asks closed `answered` by a person; never a `hold`, a withdrawn or moved
ask, a timeout's ask (`data.timeout`) or an agent's (`data.asked_by`), whose words are its own.

Never proposed: a path in sensitive.yml (`sensitive.go_paths`: "always" is the point of that file), a class listed
above classes.yml `default` (the file lists the classes highest first, so the default pack keeps A and B with a
person), and a right that reads `alone` already or no longer asks for the word the people gave. The rights are
`start` (a release at the first phase), `merge` (a go) and `ship` (a ship ask, core.shipper).

The answers that end a phase (STK-3113). Every other phase a person's word ends, the same way: an issue's phase that
ended on one of its exit words (core.phases `where`: an answer such as `ok`, `on`, `park` or `adopt`, or `release` in
`follow_ups`), said by a person, is one answer of the pattern (the phase's `who` line for the issue's class, the word);
`go` and `ship` are classes.yml's, above, and `changes` sends a phase back and ends nothing. At `bar` issues, the
change is that class's `who` set to `alone` on the phase's line of `.mandately/playbooks.yml`
(`playbooks.<playbook>.<phase>.who.<class>`, `edit_who`); where the rules have no playbooks.yml of their own, the
pull request adds the default pack's with that one line changed. The same classes are kept with a person, and a
pattern carries Not now, Never propose this and Undo as the asks' does.

Widening on evidence (STK-3002). With a selection.yml, the watch compares the control plane's decisions with the
rows (core.selection). When one decision agreed often enough for one class, the watch proposes the same one-line
change: the right that decision rests on (DECISIONS: an admission rests on `start`) set to `alone` for that class. The
bar is data, selection.yml `params.widen`: `compared`, how many comparisons of the decision for issues of that class,
agreeing or not, after the last proposal of that rule closed; `unexplained`, how many of their differences may go
without an explanation (0 when left out). A difference is explained by a `selection.<table>.explained` transition
beside it (core.selection `explain`), never by a comment's text; a person writes one with `mand explain` and an agent
with its `explain` tool, both through `explain` below (STK-3053). A comparison that was not compared counts as neither.
Without `params.widen` nothing is proposed this way. The class is the issue row's impact class; the highest class (the
first in classes.yml, A in the packs) never widens, nor does a class above `default`, as above. The pull request names
the counts, each explained difference and the issues compared. It shares its row with the ask's proposal of the same
rule line, so a rule has one open proposal, whichever made it.

On the ledger a proposal is a row of kind `proposal` (`policy:<rule>/<round>`), its round 1 for the first proposal of
a rule and one more after each that closed. Its states:
- `shadow`: the git connection cannot open it (writes off, no `propose`, the rules' repository is on no
  connection, or the rules are read unmerged), recorded once (`policy.would_propose`); the pass that can opens it.
- `open`: its pull request is open (`policy.proposed`, with the pull request's ref). The rule is not proposed again.
- `merged` (`policy.merged`): its pull request merged, or the rules read `alone` already. No new asks come.
- `declined` (`policy.declined`): its pull request closed without a merge, or, still a shadow, the rule no longer
  asks for the word. The rule is proposed again only after `bar` new answers, said after the close, or the bar's
  comparisons made after it.

The pull request changes a file in `.mandately/`, which the default pack's sensitive.yml holds for the owner's go:
Mandately proposes, and the owner decides (a team whose sensitive.yml does not hold it leaves the merge to its merge
check, and the pull request says so). The branch is derived from the rule, the round and the new text, so an
equal proposal opens once; a branch that is there already (a pass stopped between opening it and recording it) counts
as proposed, and its pull request is found by that branch (the change row's `branch`, from pr.opened).

A person's word on a pattern, from the page (STK-3102): one `proposal` row per pattern (`policy:<rule>/<word>`, the word
`evidence` for a widening), never closed, its transitions kept as the person with the time (`decide`).
- Not now (`policy.not_now`, state `deferred`) on a ready proposal: the watch's pass opens nothing for it until a same
  answer said after the Not now (for a widening, a comparison made after it) comes in, or a person presses Propose. It
  goes on counting.
- Never propose this (`policy.never`, state `never`): the pattern is no longer counted, proposed or listed as forming; an
  answer said (a comparison made) while it stands never counts. The page shows it as never proposed, with its count when
  it was said.
- Undo (`policy.undo`, state `counting`) ends either: a pattern counts again from the answers outside its never spans,
  and a ready proposal opens on the next pass.
"""
from __future__ import annotations

import copy
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import yaml

from mandately.adapters.base import Forge, WritesOff, offers
from mandately.core import phases, selection
from mandately.core.asks import ASKER, wanted
from mandately.core.ledger import Ledger, Row, Transition, base_of
from mandately.core.policy import ALONE, PolicySet
from mandately.core.yamlio import yaml_load

REPEATS = 3                             # answers, on as many issues, that make an ask a proposal, where the rules
#                                         have no `answers` row (`bar`)
FILE = "classes.yml"
PATH = f".mandately/{FILE}"             # where the rules file is in the team's repository
RULE = re.compile(r"^classes\.(?P<klass>[^.]+)\.(?P<right>start|merge|ship)$")
BOOKS = "playbooks.yml"
BOOKS_PATH = f".mandately/{BOOKS}"     # where a phase's `who` line is (STK-3113)
PHASE_RULE = re.compile(r"^playbooks\.(?P<book>[^.]+)\.(?P<phase>[^.]+)\.who\.(?P<klass>[^.]+)$")
GATES = ("go", "ship")                  # exit words a classes.yml right keeps: their asks count, not the phase's line
OPEN, SHADOW, MERGED, DECLINED = "open", "shadow", "merged", "declined"
DEFERRED, NEVER, COUNTING = "deferred", "never", "counting"     # a pattern's row (STK-3102): Not now, Never, Undo
SAYS = {"not_now": DEFERRED, "never": NEVER, "undo": COUNTING}  # what the page sends, and the state it keeps
# The decisions the watch compares whose agreement widens a right (STK-3002): the right, and the selection tables an
# `Admitted:` comment's comparison is recorded under (core.selection `judge`: `admission`, or `class` once the
# admission agreed). Agreed is the last table's agree: the whole decision agreed (`class.agree`).
DECISIONS = {"admission": ("start", ("admission", "class"))}
# The tables the widening counts, each with its decision. A difference under any other selection table (auto_rule,
# auto_candidate, expedite_ask) widens nothing, so `differences` and `explain` take only these.
WIDENED = {t: d for d, (_, ts) in DECISIONS.items() for t in ts}


@dataclass(frozen=True)
class Evidence:
    """What a widening counted: one decision for one class, since the rule's last proposal closed."""
    decision: str
    compared: int               # agreed, plus the differences
    agreed: int
    explained: list[tuple[str, str, str]]       # each explained difference: (issue, who, why)
    unexplained: list[str]      # the issues of the differences nobody explained
    not_compared: int
    rows: list[str]             # the issue rows compared, in order
    bar: int                    # params.widen.compared
    allowed: int = 0            # params.widen.unexplained


@dataclass(frozen=True)
class Proposal:
    rule: str                   # the rule line, without its version: "classes.C.merge"
    klass: str
    right: str                  # start or merge
    needs: str                  # the right the asks were for
    word: str                   # the word given each time
    round: int
    asks: list[Row]             # the `bar` asks it counts, oldest answer first
    before: str                 # the file's line as it is
    after: str                  # the same line, changed
    text: str                   # the whole file, changed
    held: bool = True           # sensitive.yml holds the file for the owner's go
    evidence: Evidence | None = None    # a widening on evidence; None for the asks' proposal
    last: datetime | None = None        # when the newest answer it counts was said (comparison made)
    deferred: "Mark | None" = None      # a person's Not now that still stands: the pass opens nothing for it
    path: str = PATH                    # the file it changes
    answers: tuple["Answer", ...] = ()  # a phase's pattern: the `bar` answers it counts, oldest first
    playbook: str = ""                  # and its playbook and phase; "" for a classes.yml rule
    phase: str = ""
    new_file: bool = False              # the rules have no playbooks.yml of their own: it adds the default pack's
    bar: int = REPEATS                  # the answers that propose it, again after a close (`bar`)

    @property
    def row_id(self) -> str:
        return f"policy:{self.rule}/{self.round}"

    @property
    def title(self) -> str:
        if self.playbook:
            return _phase_title(self.klass, self.playbook, self.phase, self.needs)
        return _title(self.klass, self.right, self.needs)

    @property
    def branch(self) -> str:
        digest = hashlib.sha256(f"{self.rule}\0{self.round}\0{self.text}".encode()).hexdigest()[:10]
        return f"mandately/policy-{self.rule.lower().replace('.', '-')}-{digest}"

    @property
    def refs(self) -> list[str]:
        if self.answers:
            return sorted({f"board:{a.issue}" for a in self.answers})
        return sorted(set(self.evidence.rows) if self.evidence else {str(r.refs[0]) for r in self.asks if r.refs})

    def body(self) -> str:
        if self.evidence is not None:
            return self._widening()
        if self.playbook:
            return self._phase()
        said = "\n".join(f"- {_issue(r)}: `{r.data.get('word')}` from {r.data.get('by')}, {_when(r)}"
                         for r in self.asks)
        return (f"Your rules ask for {wanted(self.needs)} before {_before(self.right, self.klass)}. On "
                f"{len(self.asks)} issues, the answer was `{self.word}`:\n\n{said}\n\n"
                f"This pull request changes one line of `{PATH}`.\n\n"
                f"Before: `{self.before.strip()}`\nAfter: `{self.after.strip()}`\n\n"
                f"Once it merges, class {self.klass} {_doing(self.right)} without a person's word. {self.merges()} "
                f"To keep the rule as it is, close this pull request: Mandately proposes it again only after "
                f"{self.bar} more answers like these.")

    def _phase(self) -> str:
        said = "\n".join(f"- {a.issue}: `{self.word}` from {a.by}, {_at(a.at)}" for a in self.answers)
        name = self.phase.replace("_", " ")
        added = (f" Your rules have no {BOOKS} of their own, so it adds the default pack's, with that one line changed."
                 if self.new_file else "")
        return (f"Your rules ask for {_whose(self.needs)} to end {name} in the {self.playbook} playbook for class "
                f"{self.klass} work. On {len(self.answers)} issues, the answer was `{self.word}`:\n\n{said}\n\n"
                f"This pull request changes one line of `{self.path}`.{added}\n\n"
                f"Before: `{self.before.strip()}`\nAfter: `{self.after.strip()}`\n\n"
                f"Once it merges, {name} of class {self.klass} work in the {self.playbook} playbook moves on without "
                f"a person's word. {self.merges()} To keep the rule as it is, close this pull request: Mandately "
                f"proposes it again only after {self.bar} more answers like these.")

    def _widening(self) -> str:
        e = self.evidence
        diffs = len(e.explained) + len(e.unexplained)
        if not diffs:
            differed = "They never differed."
        elif not e.unexplained:
            differed = f"They differed {_times(diffs)}, and each difference is explained:"
        else:
            n = len(e.unexplained)
            differed = (f"They differed {_times(diffs)}. {n} of the differences {'has' if n == 1 else 'have'} no "
                        f"explanation ({', '.join(_bare(r) for r in e.unexplained)}), and your bar allows {e.allowed}."
                        + (" The others are explained:" if e.explained else ""))
        why = "".join(f"\n- {issue}: {reason} ({who})" for issue, who, reason in e.explained)
        skipped = f" {e.not_compared} more could not be compared, so they count for neither." if e.not_compared else ""
        return (f"Your rules ask for {wanted(self.needs)} before {_before(self.right, self.klass)}. The watch compared "
                f"{e.compared} {e.decision}s of class {self.klass} work by your control plane with your rows, and "
                f"they agreed on {e.agreed}. {differed}{why}\n\nCompared on: "
                f"{', '.join(_bare(r) for r in e.rows)}.{skipped}\n\n"
                f"This pull request changes one line of `{PATH}`.\n\n"
                f"Before: `{self.before.strip()}`\nAfter: `{self.after.strip()}`\n\n"
                f"Once it merges, class {self.klass} {_doing(self.right)} without a person's word. {self.merges()} "
                f"To keep the rule as it is, close this pull request: Mandately proposes it again only after "
                f"{e.bar} more comparisons like these.")

    def merges(self) -> str:
        return ("Your sensitive.yml holds this file for the owner's go, so this merges when the owner says `go`."
                if self.held else "Your merge check decides the merge.")


@dataclass
class Result:
    proposed: int = 0           # pull requests opened
    shadow: int = 0             # proposals recorded that could not be opened
    closed: int = 0             # proposals merged or declined
    failed: list[str] = field(default_factory=list)     # proposals the forge refused, tried again: "<rule>: <why>"


def run(policy: PolicySet, ledger: Ledger, forge: Forge | None, repo: str | None, now: datetime) -> Result:
    """Close the proposals whose pull requests merged or closed, then propose each rule an ask has repeated on
    `bar` issues: opened through `forge` in `repo` when it can, else recorded as `shadow`."""
    res = Result()
    for row in ledger.rows(kind="proposal", open_only=True):
        if row.closed is None and row.state in (OPEN, SHADOW):
            res.closed += _settle(row, policy, ledger, now)
    why = _cannot(forge, repo)
    for p in due(policy, ledger):
        row = ledger.get(p.row_id)
        if row is not None and row.state != SHADOW:
            continue                            # open, or closed: a closed one starts the next round
        if p.deferred is not None:
            continue                            # a person said Not now: the next same answer, or Propose, opens it
        status, detail = _open(p, row, forge, repo, now, ledger, why)
        if status == "opened":
            res.proposed += 1
            continue
        if status == "refused":
            res.failed.append(f"{p.rule}: {detail}")
            continue
        why = detail
        if row is None:
            _record(p, None, SHADOW, None, now, ledger, f"Would propose: {p.title}. Nothing was opened: {why}.")
            res.shadow += 1
    return res


# What decides an opened proposal's merge, the sentence its `policy.proposed` reason ends with (`_open`), read back by
# Work > Pull requests where the row keeps no `held` (core.open_changes `_merges`, rows recorded before STK-4495).
OWNERS_GO = "It merges on the owner's go."
MERGE_CHECK = "The merge check decides the merge."


def _open(p: Proposal, row: Row | None, forge: Forge | None, repo: str | None, now: datetime, ledger: Ledger,
          why: str | None, by: str | None = None) -> tuple[str, dict | str]:
    """Open the pull request of `p` and record it as open: ("opened", what the forge answered), ("refused", the
    forge's words: tried again) or ("cannot", why no pull request can be opened now). The watch's pass and a person's
    Propose on the page (`propose_one`) both come through here, so they open the same pull request."""
    if why is not None:
        return "cannot", why
    try:
        pr = forge.propose(repo, p.path, p.text, title=p.title, body=p.body(), branch=p.branch)
    except WritesOff:
        return "cannot", "the git connection's writes are off"
    except ValueError as err:
        if "there already" not in str(err):
            return "refused", str(err)
        pr = {"ref": None, "branch": p.branch}          # opened on an earlier pass that stopped before it recorded
    except Exception as err:  # noqa: BLE001 - a proposal the forge refused is tried again on the next pass
        return "refused", str(err)
    _record(p, row, OPEN, pr.get("ref"), now, ledger,
            f"Proposed {pr.get('ref') or pr.get('branch')}: {p.title}. "
            + (OWNERS_GO if p.held else MERGE_CHECK) + (f" {by} asked for it on the page." if by else ""))
    return "opened", pr


def _cannot(forge: Forge | None, repo: str | None) -> str | None:
    """Why no proposal can be opened now, or None when one can."""
    if not offers(forge, "propose"):
        return "the git connection cannot open a pull request"
    if forge.writes is False:
        return "the git connection's writes are off"
    if not repo:
        return "the rules' repository is on no git connection"
    return None


def _groups(ledger: Ledger, closed: dict[str, tuple[datetime, int]], marks: dict | None = None
            ) -> dict[tuple[str, str, str], list[Row]]:
    """The answered asks that count toward a proposal, by (rule line without its version, the right asked, the word
    given): those a person answered, after the last proposal of that rule closed, and outside the times a person's
    Never propose this stood on the pattern (`marks`)."""
    groups: dict[tuple[str, str, str], list[Row]] = {}
    marks = marks or {}
    for r in ledger.rows(kind="ask"):
        if r.state != "answered" or r.data.get("timeout") or r.data.get("asked_by") or not r.data.get("said_at"):
            continue
        rule = str(r.data.get("rule") or "").split("@", 1)[0]
        if not RULE.match(rule):
            continue
        if rule in closed and datetime.fromisoformat(r.data["said_at"]) <= closed[rule][0]:
            continue                            # answered before the last proposal of this rule closed
        mark = marks.get((rule, str(r.data.get("word") or "")))
        if mark is not None and mark.silenced(datetime.fromisoformat(r.data["said_at"])):
            continue                            # said while Never propose this stood
        groups.setdefault((rule, str(r.data.get("needs") or ""), str(r.data.get("word") or "")), []).append(r)
    return groups


def bar(policy: PolicySet) -> int:
    """How many issues answered the same way propose a rule change: the `times` of lifecycle.yml `repeats.sources`'
    `answers` row, the one counter of every source (core.repeats, STK-5011); REPEATS where the rules have none. 0:
    answers propose nothing (`times: 0` turns a source off)."""
    row = (getattr(policy, "repeat_sources", None) or {}).get("answers")
    return row.times if row is not None else REPEATS


def due(policy: PolicySet, ledger: Ledger) -> list[Proposal]:
    """The proposals the answered asks make now, one per rule line, by rule. A pattern a person marked Never propose
    this makes none; one they said Not now on carries it (`deferred`) until a same answer said after it."""
    return _due(policy, ledger, _last_closed(ledger), marks(ledger))


def _due(policy: PolicySet, ledger: Ledger, closed: dict[str, tuple[datetime, int]], said: dict) -> list[Proposal]:
    groups = _groups(ledger, closed, said)
    out: dict[str, Proposal] = {}
    n = bar(policy)
    for (rule, needs, word), rows in sorted(groups.items()):
        counted = _distinct(rows)
        if n < 1 or len(counted) < n or rule in out or _never(said, rule, word):
            continue
        m = RULE.match(rule)
        klass, right = m["klass"], m["right"]
        if not _may_propose(policy, klass, right, needs):
            continue
        edited = edit(policy.source.get(FILE, ""), klass, right, needs, ALONE)
        if edited is None:
            continue                            # no one-line change does it: the file is written some other way
        text, before, after = edited
        last = max(datetime.fromisoformat(r.data["said_at"]) for r in counted)
        out[rule] = Proposal(rule, klass, right, needs, word, closed.get(rule, (None, 0))[1] + 1, counted[:n],
                             before, after, text, held=bool(policy.sensitive([PATH])), last=last,
                             deferred=_deferred(said, rule, word, last), bar=n)
    for (rule, needs, word), found in sorted(_answers(policy, ledger, closed, said).items()):
        if n < 1 or len(found) < n or rule in out or _never(said, rule, word):
            continue
        m = PHASE_RULE.match(rule)
        book, phase, klass = m["book"], m["phase"], m["klass"]
        own = policy.source.get(BOOKS)
        edited = edit_who(own or _pack_books(), book, phase, klass, ALONE) if _may_phase(policy, klass, needs) else None
        if edited is None:
            continue
        text, before, after = edited
        counted = tuple(found[:n])
        last = max(a.at for a in found)
        out[rule] = Proposal(rule, klass, phase, needs, word, closed.get(rule, (None, 0))[1] + 1, [], before, after,
                             text, held=bool(policy.sensitive([BOOKS_PATH])), last=last,
                             deferred=_deferred(said, rule, word, last), path=BOOKS_PATH, answers=counted,
                             playbook=book, phase=phase, new_file=own is None, bar=n)
    for p in widenings(policy, ledger, closed, said):
        out.setdefault(p.rule, p)           # one proposal per rule line: the asks' comes first
    return list(out.values())


@dataclass(frozen=True)
class Answer:
    """One person's word that ended a phase of one issue (core.phases `where`)."""
    issue: str
    at: datetime
    by: str


def _answers(policy: PolicySet, ledger: Ledger, closed: dict[str, tuple[datetime, int]], marks: dict | None = None
             ) -> dict[tuple[str, str, str], list[Answer]]:
    """The answers that ended a phase, by (the phase's `who` line for the issue's class, who it names, the word),
    oldest first: each issue's phase that ended on one of its exit words said by a person, other than a `release` at
    the playbook's first phase and GATES (classes.yml's), after the last proposal of that line closed and outside a
    Never propose this. One per issue and phase, as `where` reads one end."""
    if policy.playbooks is None:
        return {}
    marks = marks or {}
    s = phases.seen(ledger)
    out: dict[tuple[str, str, str], list[Answer]] = {}
    for row in s.boards.values():
        w = phases.where(row, policy, ledger, None, s)
        book = policy.playbooks.playbooks.get(w.playbook) if w else None
        if book is None:
            continue
        klass = row.impact or policy.default_class
        for st in w.steps:
            ph = book.phase(st.name)
            if st.at is None or not st.said_by or st.by not in ph.exit or st.by in GATES or \
                    (ph is book.phases[0] and st.by == "release") or policy.is_agent(st.said_by):
                continue
            rule = f"playbooks.{w.playbook}.{st.name}.who.{klass}"
            mark = marks.get((rule, st.by))
            if rule in closed and st.at <= closed[rule][0] or mark is not None and mark.silenced(st.at):
                continue
            needs = policy.playbooks.who(w.playbook, st.name, klass) or ""
            out.setdefault((rule, needs, st.by), []).append(Answer(w.issue, st.at, st.said_by))
    return {k: sorted(v, key=lambda a: (a.at, a.issue)) for k, v in out.items()}


def _pack_books() -> str:
    """The default pack's playbooks.yml, which stands in for rules that have none of their own."""
    from mandately.core import policy as pol
    return (pol.DEFAULT_PACK / BOOKS).read_text()


def _may_phase(policy: PolicySet, klass: str, needs: str) -> bool:
    """A class at or below the default, whose phase still asks for someone's word."""
    order = list(policy.classes)
    return klass in policy.classes and order.index(klass) >= order.index(policy.default_class) and \
        needs not in ("", ALONE)


def widenings(policy: PolicySet, ledger: Ledger, closed: dict[str, tuple[datetime, int]] | None = None,
              said: dict | None = None) -> list[Proposal]:
    """The widenings on evidence (module docstring) the watch's comparisons make now, one per rule line, by rule. A
    person's Never propose this on a rule's widening (`said`, from `marks`) leaves out the comparisons made while it
    stood, and the widening while it stands."""
    bar = ((getattr(policy, "selection", None) or {}).get("params") or {}).get("widen")
    if not bar:
        return []
    closed = _last_closed(ledger) if closed is None else closed
    said = marks(ledger) if said is None else said
    judged, why = [], {}
    for t in ledger.transitions():
        parts = t.rule.split(".")
        if len(parts) != 3 or parts[0] != selection.RULE or parts[1] not in WIDENED:
            continue
        if parts[2] == selection.EXPLAINED:
            why[(t.row_id, base_of(t))] = (t.actor, t.reason)       # the comparison it explains (selection `explain`)
        else:
            judged.append(t)
    groups: dict[tuple[str, str], list] = {}
    for t in judged:
        row = ledger.get(t.row_id)
        if row is None or not row.impact:
            continue
        decision = WIDENED[t.rule.split(".")[1]]
        rule = f"classes.{row.impact}.{DECISIONS[decision][0]}"
        if rule in closed and t.at <= closed[rule][0]:
            continue                            # compared before the last proposal of this rule closed
        mark = said.get((rule, ""))
        if mark is not None and mark.silenced(t.at):
            continue                            # compared while Never propose this stood
        groups.setdefault((decision, row.impact), []).append(t)
    out: dict[str, Proposal] = {}
    order = list(policy.classes)
    for (decision, klass), ts in sorted(groups.items()):
        right = DECISIONS[decision][0]
        rule = f"classes.{klass}.{right}"
        agreed = [t for t in ts if t.rule == f"{selection.RULE}.{DECISIONS[decision][1][-1]}.agree"]
        differ = [t for t in ts if t.rule.endswith(".disagree")]
        explained = [(_bare(t.row_id), *why[(t.row_id, t.event)]) for t in differ if (t.row_id, t.event) in why]
        unexplained = [t.row_id for t in differ if (t.row_id, t.event) not in why]
        compared = len(agreed) + len(differ)
        facts = {"compared_enough": compared >= bar["compared"],
                 "unexplained_over": len(unexplained) > bar.get("unexplained", 0)}
        if selection.decide(policy.tables["widen"], facts)[0] != "propose" or rule in out or _never(said, rule, ""):
            continue
        needs = getattr(policy.classes.get(klass), right, None)
        if needs is None or order.index(klass) == 0 or not _may_propose(policy, klass, right, needs):
            continue                            # the highest class never widens (the operating company's ADR 001: A stays a person's)
        edited = edit(policy.source.get(FILE, ""), klass, right, needs, ALONE)
        if edited is None:
            continue
        text, before, after = edited
        rows = list(dict.fromkeys(t.row_id for t in sorted(agreed + differ, key=lambda t: (t.at, t.row_id))))
        ev = Evidence(decision, compared, len(agreed), explained, unexplained, len(ts) - compared, rows,
                      bar["compared"], bar.get("unexplained", 0))
        last = max(t.at for t in agreed + differ)
        out[rule] = Proposal(rule, klass, right, needs, "", closed.get(rule, (None, 0))[1] + 1, [], before, after,
                             text, held=bool(policy.sensitive([PATH])), evidence=ev, last=last,
                             deferred=_deferred(said, rule, "", last))
    return list(out.values())


@dataclass(frozen=True)
class Forming:
    """A rule change the answers are forming (STK-3074): how many of the `bar` same answers it has, and where it
    stands. `state`: `forming` (fewer than `of` so far), `ready` (the bar is reached and nothing is open: the next
    pass opens it, or a person's Propose does), `deferred` (ready, and a person said Not now: the next same answer or
    a Propose opens it), `open` (its pull request waits for the owner's go), `never` (a person said Never propose this:
    not counted, its count as it was then; STK-3102)."""
    rule: str                   # classes.C.merge, or a phase's playbooks.change.design.who.C
    klass: str
    right: str                  # start, merge or ship; a phase's pattern: the phase
    needs: str                  # the right the asks were for; "" for a widening on evidence
    word: str                   # the word given each time; "" for a widening on evidence
    title: str                  # what the pull request would be called
    count: int                  # the answers that count (the comparisons, for a widening on evidence)
    of: int                     # the bar: `bar` (params.widen.compared)
    issues: list[str]           # the issues those answers were on (WX-12), oldest answer first
    state: str
    evidence: bool = False      # a widening on evidence, not the asks' pattern
    pull_request: str | None = None     # the open proposal's pull request, once it has a ref
    why: str | None = None      # why a ready proposal is not open: the git connection's reason
    by: str | None = None       # deferred or never: who said it
    at: datetime | None = None  # and when
    playbook: str = ""          # a phase's pattern (STK-3113): its playbook and phase; "" for a classes.yml rule
    phase: str = ""
    path: str = PATH            # the file its pull request changes


def forming(policy: PolicySet, ledger: Ledger, forge: Forge | None = None, repo: str | None = None,
            judge: bool = False) -> list[Forming]:
    """The rule changes the answers are forming now, by rule: each pattern of answered asks (the same rule line and
    right, answered with the same word) that a one-line change of `classes.yml` could follow, with its count, each
    pattern of answers that ended a phase (`_answers`) that a one-line change of `playbooks.yml` could follow, and each
    widening on evidence that has reached its bar. A pattern the watch would never propose (a class above the default,
    a right that reads `alone` already, a path sensitive.yml keeps) is not listed. With `judge`, a ready proposal
    also says why the git connection could not open it (`why`)."""
    closed, said = _last_closed(ledger), marks(ledger)
    picked = {p.rule: p for p in _due(policy, ledger, closed, said)}
    cannot = _cannot(forge, repo) if judge else None
    out: list[Forming] = []

    def state(p: Proposal) -> tuple[str, str | None, str | None, Mark | None]:
        row = ledger.get(p.row_id)
        if row is not None and row.state == OPEN:
            return OPEN, row.data.get("pull_request"), None, None
        if p.deferred is not None:
            return DEFERRED, None, cannot, p.deferred
        return "ready", None, cannot, None

    def may(klass: str, right: str, needs: str) -> bool:
        return _may_propose(policy, klass, right, needs) and \
            edit(policy.source.get(FILE, ""), klass, right, needs, ALONE) is not None

    seen = set()
    for (rule, needs, word), rows in sorted(_groups(ledger, closed, said).items()):
        m = RULE.match(rule)
        klass, right = m["klass"], m["right"]
        if _never(said, rule, word) or not may(klass, right, needs) or bar(policy) < 1:
            continue                            # never: listed below, as it was when it was said; or answers are off
        counted = _distinct(rows)
        p = picked.get(rule)
        if p is not None and p.evidence is None and p.word == word:
            st, ref, why, mark = state(p)
            seen.add(rule)
        else:
            st, ref, why, mark = "forming", None, None, None
        out.append(Forming(rule, klass, right, needs, word, _title(klass, right, needs), len(counted), bar(policy),
                           [_issue(r) for r in counted], st, False, ref, why, *_who(mark)))
    for (rule, needs, word), found in sorted(_answers(policy, ledger, closed, said).items()):
        m = PHASE_RULE.match(rule)
        book, phase, klass = m["book"], m["phase"], m["klass"]
        if _never(said, rule, word) or not _may_phase(policy, klass, needs) or bar(policy) < 1 or \
                edit_who(policy.source.get(BOOKS) or _pack_books(), book, phase, klass, ALONE) is None:
            continue
        p = picked.get(rule)
        if p is not None and p.playbook and p.word == word:
            st, ref, why, mark = state(p)
            seen.add(rule)
        else:
            st, ref, why, mark = "forming", None, None, None
        out.append(Forming(rule, klass, phase, needs, word, _phase_title(klass, book, phase, needs), len(found),
                           bar(policy), [a.issue for a in found], st, False, ref, why, *_who(mark), book, phase,
                           BOOKS_PATH))
    for rule, p in sorted(picked.items()):
        if p.evidence is None or rule in seen:
            continue
        st, ref, why, mark = state(p)
        out.append(Forming(rule, p.klass, p.right, p.needs, "", p.title, p.evidence.compared, p.evidence.bar,
                           [_bare(r) for r in p.evidence.rows], st, True, ref, why, *_who(mark)))
    for (rule, word), mark in sorted(said.items()):
        d = mark.row.data
        book, phase = d.get("playbook") or "", d.get("phase") or ""
        if mark.state != NEVER or not (_may_phase(policy, d["klass"], d["needs"]) if book else
                                       may(d["klass"], d["right"], d["needs"])):
            continue
        out.append(Forming(rule, d["klass"], d["right"], d["needs"], word, d["title"], int(d["count"]), int(d["of"]),
                           list(d["issues"]), NEVER, bool(d["widening"]), None, None, *_who(mark), book, phase,
                           BOOKS_PATH if book else PATH))
    return out


def said_on(found: list[dict], ledger: Ledger, since: datetime) -> list[dict]:
    """The forming list as a stored screen holds it (`forming`'s fields, by name), with what a person said on it since
    `since` read on top from its rows, by their ids (core.reads `named`), so it shows at once: a Not now, a Never propose
    this or an Undo on a pattern (its row's state, who and when), and a Propose (the proposal open, with its pull
    request). The counts and the order stay as stored until the screen is read again; an Undo shows the pattern
    forming, or ready at its bar."""
    from mandately.core import reads
    said = [r for r in reads.named(ledger, "policy:") if r.updated >= since]
    if not said:
        return found
    words = {(r.data.get("rule"), r.data.get("word") or ""): r for r in said if r.data.get("pattern")}
    opened = {(r.data.get("rule"), r.data.get("word") or ""): r for r in said
              if not r.data.get("pattern") and r.state == OPEN}
    out = []
    for f in found:
        f, key = dict(f), (f["rule"], f["word"] or "")
        mark, row = words.get(key), opened.get(key)
        if row is not None and f["state"] in ("ready", DEFERRED, OPEN):
            f.update(state=OPEN, pull_request=row.data.get("pull_request"), why=None, by=None, at=None)
        elif mark is not None and mark.state == NEVER:
            f.update(state=NEVER, pull_request=None, why=None, by=mark.data.get("by") or "",
                     at=mark.updated.isoformat())
        elif mark is not None and mark.state == DEFERRED and f["state"] in ("ready", DEFERRED):
            f.update(state=DEFERRED, by=mark.data.get("by") or "", at=mark.updated.isoformat())
        elif mark is not None and mark.state == COUNTING and f["state"] in (DEFERRED, NEVER):
            f.update(state="ready" if f["count"] >= f["of"] else "forming", by=None, at=None)
        out.append(f)
    return out


# --- a person's Not now, Never propose this and Undo (STK-3102) ------------------------------------------------------
@dataclass(frozen=True)
class Mark:
    """A person's last word on one pattern, from its row: `state` deferred, never or counting (undone), who said it
    (their name) and when, and the times Never propose this stood (the last one open while it stands)."""
    rule: str
    word: str                   # "" for a widening on evidence
    state: str
    by: str
    at: datetime
    spans: tuple[tuple[datetime, datetime | None], ...]
    row: Row

    def silenced(self, at: datetime) -> bool:
        """An answer said (a comparison made) at `at` fell while Never propose this stood."""
        return any(start <= at and (end is None or at < end) for start, end in self.spans)


def pattern_id(rule: str, word: str) -> str:
    """The row of a person's word on a pattern: `policy:classes.C.start/release`, or `/evidence` for a widening."""
    return f"policy:{rule}/{word or 'evidence'}"


def marks(ledger: Ledger) -> dict[tuple[str, str], Mark]:
    """Each pattern a person said Not now, Never propose this or Undo on, by (rule line, word), read from its row and
    its transitions."""
    out: dict[tuple[str, str], Mark] = {}
    for row in ledger.rows(kind="proposal"):
        if not row.data.get("pattern"):
            continue
        spans, start = [], None
        for t in ledger.transitions(row.id):
            if t.to_state == NEVER and start is None:
                start = t.at
            elif t.to_state != NEVER and start is not None:
                spans.append((start, t.at))
                start = None
        if start is not None:
            spans.append((start, None))
        key = (row.data["rule"], row.data["word"])
        out[key] = Mark(*key, row.state, row.data.get("by") or "", row.updated, tuple(spans), row)
    return out


def _never(said: dict, rule: str, word: str) -> bool:
    mark = said.get((rule, word))
    return mark is not None and mark.state == NEVER


def _deferred(said: dict, rule: str, word: str, last: datetime) -> Mark | None:
    """The Not now that still stands on a pattern whose newest answer was said at `last`: none came after it."""
    mark = said.get((rule, word))
    return mark if mark is not None and mark.state == DEFERRED and last <= mark.at else None


def _who(mark: Mark | None) -> tuple[str | None, datetime | None]:
    return (mark.by, mark.at) if mark is not None else (None, None)


def decide(policy: PolicySet, ledger: Ledger, rule: str, word: str, say: str, by: str, name: str, now: datetime
           ) -> Mark:
    """A person's Not now (`say` not_now), Never propose this (never) or Undo (undo) on the pattern of `rule` answered
    with `word` ("" for a widening on evidence), kept on the ledger as `by` (the board's id for them; `name` in the
    reason) at `now`. Not now takes a ready proposal; Never propose this a pattern forming, ready or deferred; Undo
    either one while it stands. ValueError, in words a person reads, otherwise; nothing is recorded then."""
    if say not in SAYS:
        raise ValueError("Say not now, never propose this or undo.")
    word = word or ""
    f = next((f for f in forming(policy, ledger) if (f.rule, f.word) == (rule, word)), None)
    if f is None:
        raise ValueError(f"Nothing is forming for {rule}{f' with the answer {word}' if word else ''}. Nothing was "
                         "recorded.")
    if say == "not_now" and f.state != "ready":
        raise ValueError(f"Not now is for a rule change that is ready to propose, and {f.title} is {_reads(f)}. "
                         "Nothing was recorded.")
    if say == "never" and f.state not in ("forming", "ready", DEFERRED):
        raise ValueError(f"{f.title} is {_reads(f)}. Nothing was recorded.")
    if say == "undo" and f.state not in (DEFERRED, NEVER):
        raise ValueError(f"There is nothing to undo on {f.title}: it is {_reads(f)}. Nothing was recorded.")
    state, rid = SAYS[say], pattern_id(rule, word)
    row = ledger.get(rid) or Row(id=rid, kind="proposal", state=state, opened=now, updated=now)
    frm = row.state if row.state != state else None
    if say == "never":                          # its count as it is now, which the page shows while it stands
        row.data.update({"count": f.count, "of": f.of, "issues": f.issues})
    row.data.update({"pattern": True, "rule": rule, "word": word, "klass": f.klass, "right": f.right,
                     "needs": f.needs, "title": f.title, "widening": f.evidence, "by": name, "by_id": by,
                     "playbook": f.playbook, "phase": f.phase})
    row.state, row.updated, row.refs = state, now, [f"board:{i}" for i in f.issues]
    ledger.put(row)
    ledger.record(Transition(rid, now, state, by, "person", from_state=frm, event=f"{rid}#{state}@{now.isoformat()}",
                             verdict="record", rule=f"policy.{say}", reason=_said(say, f, name)))
    return marks(ledger)[(rule, word)]


def _reads(f: Forming) -> str:
    return {"forming": f"at {f.count} of {f.of}", "ready": "ready to propose", DEFERRED: "set to not now",
            OPEN: "proposed already", NEVER: "set to never propose"}[f.state]


def _said(say: str, f: Forming, name: str) -> str:
    """The reason on the ledger: who said what on the page, and what Mandately does now."""
    nxt = "comparison" if f.evidence else "same answer"
    if say == "not_now":
        return (f"{name} said not now on the page: {f.title}. Mandately opens it after the next {nxt}, or when a "
                "person proposes it.")
    if say == "never":
        what = "its comparisons" if f.evidence else f"the answer {f.word} to this ask"
        return f"{name} said never propose this on the page: {f.title}. Mandately stops counting {what}."
    if f.state == NEVER:
        return f"{name} undid never propose this on the page: {f.title}. Mandately counts it again."
    return f"{name} undid not now on the page: {f.title}. The next pass opens it."


@dataclass(frozen=True)
class Opened:
    """What `propose_one` opened: the pull request, as the forge answered."""
    rule: str
    title: str
    ref: str | None
    url: str | None
    branch: str
    held: bool                  # the owner's go merges it


def propose_one(policy: PolicySet, ledger: Ledger, forge: Forge | None, repo: str | None, rule: str, now: datetime,
                by: str | None = None) -> Opened:
    """Open the pull request of `rule` now, a person's Propose on the page: the same pull request the watch's pass
    opens for it (`_open`: the same branch, title, body and record), once its pattern has `bar` answers. ValueError,
    in words a person reads, when the rule has not reached the bar, its proposal is open already, or the git
    connection cannot open it; nothing is opened then. `by` names who asked, in the ledger's reason."""
    p = next((p for p in due(policy, ledger) if p.rule == rule), None)
    if p is None:
        mine = [f for f in forming(policy, ledger) if f.rule == rule]
        if not mine:
            raise ValueError(f"Nothing is forming for {rule}. Mandately counts the same answer to the same ask, and "
                             f"proposes the change at {bar(policy)}.")
        f = max(mine, key=lambda f: f.count)
        if f.state == NEVER:
            raise ValueError(f"{f.by or 'A person'} said never propose this on {f.title}. Undo it first, and "
                             "Mandately counts it again. Nothing was opened.")
        raise ValueError(f"Mandately proposes this rule change at {f.of} same answers, and it has {f.count} so far. "
                         "Nothing was opened.")
    row = ledger.get(p.row_id)
    if row is not None and row.state == OPEN:
        ref = row.data.get("pull_request") or row.data.get("branch")
        raise ValueError(f"This change is proposed already: {ref} waits for the owner's go. Nothing new was opened.")
    why = _cannot(forge, repo)
    if why is not None:
        raise ValueError(f"Nothing was opened: {why}. The change stays ready, and the watch opens it once it can.")
    status, detail = _open(p, row, forge, repo, now, ledger, None, by)
    if status == "cannot":
        raise ValueError(f"Nothing was opened: {detail}. The change stays ready, and the watch opens it once it can.")
    if status == "refused":
        raise ValueError(f"The git connection refused it: {detail} Nothing was opened, and the watch tries again.")
    return Opened(p.rule, p.title, detail.get("ref"), detail.get("url"), detail.get("branch") or p.branch, p.held)


@dataclass(frozen=True)
class Difference:
    """A comparison the watch judged on an issue where the rows and the control plane differed, and its explanation."""
    issue: str                  # WX-12
    event: str                  # the comparison's event, which an explanation names
    table: str                  # the selection table it was judged under: admission, class
    at: datetime
    said: str                   # the comparison's reason: what the control plane said and what the rows say
    by: str | None = None       # who explained it; None while it waits for an explanation
    why: str | None = None


@dataclass(frozen=True)
class Explained:
    """What `explain` did: `recorded` False when the difference was explained already, by `difference.by`."""
    difference: Difference
    recorded: bool
    waiting: int                # the issue's differences still without an explanation, after this one


def differences(ledger: Ledger, issue: str) -> list[Difference]:
    """The differences the watch judged on `issue` (WX-12) under a table the widening counts (WIDENED), oldest first,
    each with its explanation when it has one."""
    from mandately.core import engine
    rid = f"board:{issue}"
    hist = [t for t in engine.history(rid, ledger) if _table(t.rule) in WIDENED]
    why = {base_of(t): t for t in hist if t.rule.endswith(f".{selection.EXPLAINED}")}
    return [Difference(issue, t.event, _table(t.rule), t.at, t.reason,
                       why[t.event].actor if t.event in why else None, why[t.event].reason if t.event in why else None)
            for t in hist if t.rule.endswith(".disagree")]


def _table(rule: str) -> str | None:
    """The selection table of a `selection.<table>.<result>` rule, else None."""
    parts = rule.split(".")
    return parts[1] if len(parts) == 3 and parts[0] == selection.RULE else None


def explain(ledger: Ledger, issue: str, event: str | None, by: str, by_type: str, reason: str, at: datetime
            ) -> Explained:
    """Record why one difference the watch judged on `issue` is no fault of the rows, through core.selection `explain`:
    the record the widening on evidence counts. Only a difference under a table the widening counts (WIDENED:
    admission, class) is taken. `event` names the comparison; None takes the issue's one difference without an
    explanation. Recorded once: a second explanation of the same difference changes nothing. ValueError, in
    words a person reads, when the reason is empty, the issue holds no difference, the event is none of them, or
    several wait and none is named. `mand explain` and the agents' `explain` tool call it."""
    if not str(reason or "").strip():
        raise ValueError("Say why the rows and your control plane differed. Nothing was recorded.")
    issue = issue.upper()
    diffs = differences(ledger, issue)
    if not diffs:
        raise ValueError(f"The watch judged no {' or '.join(WIDENED)} difference on {issue}, and only those count "
                         "for the widening on evidence. Nothing was recorded.")
    waiting = [d for d in diffs if d.by is None]
    if event:
        picked = next((d for d in diffs if d.event == event), None)
        if picked is None:
            raise ValueError(f"{event} is none of the differences the watch judged on {issue}. Name one of these: "
                             f"{_events(diffs)}. Nothing was recorded.")
    elif len(waiting) > 1:
        raise ValueError(f"{issue} holds {len(waiting)} differences without an explanation. Name the one you explain "
                         f"by its event: {_events(waiting)}. Nothing was recorded.")
    else:
        picked = (waiting or diffs)[-1]
    if picked.by is not None:
        return Explained(picked, False, len(waiting))
    selection.explain(ledger, f"board:{issue}", picked.event, by, by_type, reason, at)
    (done,) = [d for d in differences(ledger, issue) if d.event == picked.event]
    return Explained(done, True, len(waiting) - 1)


def _events(diffs: list[Difference]) -> str:
    return "; ".join(f"{d.event} ({d.table}, {d.at:%d %B %H:%M} UTC)" for d in diffs)


def _may_propose(policy: PolicySet, klass: str, right: str, needs: str) -> bool:
    """A class at or below the default, whose right still asks for `needs`."""
    order = list(policy.classes)
    if klass not in policy.classes or order.index(klass) < order.index(policy.default_class):
        return False
    return getattr(policy.classes[klass], right) == needs != ALONE


def _distinct(rows: list[Row]) -> list[Row]:
    """The asks that count, oldest answer first: one per issue, and one per word said (a word said for several
    issues is forwarded to each, ledger.FORWARDED, and counts once, where it was said)."""
    issues, words, out = set(), set(), []
    for r in sorted(rows, key=lambda r: (r.data["said_at"], r.id)):
        said = str(r.data.get("reply_base") or r.id)
        if _issue(r) in issues or said in words:
            continue
        issues.add(_issue(r))
        words.add(said)
        out.append(r)
    return out


def _last_closed(ledger: Ledger) -> dict[str, tuple[datetime, int]]:
    """For each rule with a closed proposal: when the last one closed, and its round."""
    out: dict[str, tuple[datetime, int]] = {}
    for row in ledger.rows(kind="proposal"):
        if row.closed is None:
            continue
        rule, n = row.data["rule"], int(row.data["round"])
        if rule not in out or n > out[rule][1]:
            out[rule] = (row.closed, n)
    return out


def edit(text: str, klass: str, right: str, old: str, new: str) -> tuple[str, str, str] | None:
    """`text`, the classes.yml as it is, with `classes.<klass>.<right>` changed from `old` to `new` on its one line,
    every other line and comment kept: (the new text, the line before, the line after). It reads the line wherever the
    file writes it, a class on one line or as a block. None when no change of one line gives exactly that file."""
    try:
        want = yaml_load(text) or {}
        want = copy.deepcopy(want)
        want["classes"][klass][right] = new
    except (yaml.YAMLError, KeyError, TypeError):
        return None
    word = re.compile(rf"(?<![\w-])({re.escape(right)}\s*:\s*)(['\"]?){re.escape(old)}\2(?![\w-])")
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        for m in word.finditer(line):
            changed = line[:m.start()] + m.group(1) + m.group(2) + new + m.group(2) + line[m.end():]
            out = "".join(lines[:i] + [changed] + lines[i + 1:])
            try:
                if yaml_load(out) == want:
                    return out, line.rstrip("\n"), changed.rstrip("\n")
            except yaml.YAMLError:
                continue
    return None


def _settle(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> int:
    """Close the proposal `row` when its pull request merged or closed, or the rules read `alone` already; a shadow
    one also when its rule no longer asks for the word. 1 when it closed. An open one recorded without its pull
    request's ref (its branch was there already) learns it from the change row of its branch."""
    frm, ref = row.state, row.data.get("pull_request")
    change = None
    if frm == OPEN:
        change = ledger.get(f"git:{ref}") if ref else _by_branch(ledger, row.data.get("branch"))
        if change is not None and not ref:
            ref = row.data["pull_request"] = change.id.removeprefix("git:")
            ledger.put(row)
    m, pm = RULE.match(row.data["rule"]), PHASE_RULE.match(row.data["rule"])
    klass = policy.classes.get(m["klass"]) if m else policy.classes.get(pm["klass"]) if pm else None
    now_needs = getattr(klass, m["right"]) if m and klass is not None else \
        (policy.playbooks.who(pm["book"], pm["phase"], pm["klass"]) if policy.playbooks else None) if pm else None
    if change is not None and change.closed is not None:
        merged = change.state == policy.change_state("pr.merged")
        state, at = (MERGED if merged else DECLINED), change.closed
        again = (f"{row.data['evidence']['bar']} more comparisons" if row.data.get("evidence") else
                 f"{bar(policy)} more answers")
        later = ("The next reading of your ledger (`mand defaults --propose`) proposes again."
                 if row.data.get("defaults") else f"The rule is proposed again after {again} like these.")
        reason = f"{ref} merged: {row.data['title']}." if merged else f"{ref} closed without a merge. {later}"
    elif now_needs == ALONE:
        state, at, reason = MERGED, now, f"Your rules read `{ALONE}` already: {row.data['title']}."
    elif frm == SHADOW and klass is not None and now_needs != row.data.get("needs"):
        state, at = DECLINED, now
        say = _whose if pm else wanted
        reason = (f"Not proposed: {row.data['title']}. Your rules ask for {say(now_needs or '')} now, not "
                  f"{say(row.data['needs'])}.")
    else:
        return 0
    row.state, row.closed, row.outcome, row.updated = state, at, state, max(row.updated, at)
    ledger.put(row)
    ledger.record(Transition(row.id, at, state, ASKER.id, ASKER.type, from_state=frm, event=f"{row.id}#{state}",
                             verdict="record", rule=f"policy.{state}", reason=reason))
    return 1


def _by_branch(ledger: Ledger, branch: str | None) -> Row | None:
    """The change row of the pull request on `branch`, the latest when there are several."""
    if not branch:
        return None
    found = [r for r in ledger.rows(kind="land") if r.data.get("branch") == branch]
    return max(found, key=lambda r: (r.opened, r.id)) if found else None


def _record(p: Proposal, row: Row | None, state: str, ref: str | None, now: datetime, ledger: Ledger,
            reason: str) -> None:
    """Record the proposal `p` in `state`: a new row, or its shadow row moved on. The row keeps whether the owner's go
    merges it (`held`: sensitive.yml holds its file), which Work > Pull requests says (core.open_changes `_merges`)."""
    if row is None:
        row = Row(id=p.row_id, kind="proposal", state=state, opened=now, updated=now, owner="owner")
    frm = row.state if row.state != state else None
    row.state, row.updated, row.refs = state, now, p.refs
    row.data.update({"rule": p.rule, "round": p.round, "needs": p.needs, "word": p.word, "title": p.title,
                     "path": p.path, "before": p.before, "after": p.after, "branch": p.branch,
                     "asks": [r.id for r in p.asks], "pull_request": ref, "held": p.held})
    if p.playbook:
        row.data.update({"playbook": p.playbook, "phase": p.phase, "klass": p.klass,
                         "answers": [{"issue": a.issue, "at": a.at.isoformat(), "by": a.by} for a in p.answers]})
    if p.evidence is not None:
        e = p.evidence
        row.data["evidence"] = {"decision": e.decision, "compared": e.compared, "agreed": e.agreed,
                                "explained": len(e.explained), "unexplained": len(e.unexplained),
                                "not_compared": e.not_compared, "bar": e.bar}
    ledger.put(row)
    rule = "policy.proposed" if state == OPEN else "policy.would_propose"
    ledger.record(Transition(row.id, now, state, ASKER.id, ASKER.type, from_state=frm, event=f"{row.id}#{state}",
                             verdict="record", rule=rule, reason=reason))


def open_proposals(ledger: Ledger) -> list[Row]:
    """The proposals whose pull requests wait for the owner's go, oldest first."""
    return sorted((r for r in ledger.rows(kind="proposal", open_only=True) if r.closed is None and r.state == OPEN),
                  key=lambda r: (r.opened, r.id))


def _title(klass: str, right: str, needs: str) -> str:
    return f"Class {klass} {_doing(right)} without {wanted(needs).replace('`', '')}"


def _doing(right: str) -> str:
    return {"merge": "changes merge", "ship": "work ships"}.get(right, "work starts")


def _before(right: str, klass: str) -> str:
    return {"merge": f"a class {klass} change merges", "ship": f"class {klass} work ships"}.get(
        right, f"class {klass} work starts")


def _whose(needs: str) -> str:
    """Whose word a phase's `who` asks for, as a person reads it."""
    if needs == "owner":
        return "the owner's word"
    return f"a word from whoever holds `{needs}`" if needs in ("release", "go", "ship") else f"the {needs}'s word"


def _phase_title(klass: str, book: str, phase: str, needs: str) -> str:
    return f"Class {klass} {book} work moves past {phase.replace('_', ' ')} without {_whose(needs).replace('`', '')}"


def _at(at: datetime) -> str:
    at = at.astimezone(timezone.utc)
    return f"{at:%H:%M} UTC on {at.day} {at:%B %Y}"


_WHO = re.compile(r"(?P<pre>(?<![\w-])who\s*:\s*)(?P<val>\{[^{}\n]*\}|\"[^\"\n]*\"|'[^'\n]*'|[\w*-]+)")


def edit_who(text: str, book: str, phase: str, klass: str, new: str) -> tuple[str, str, str] | None:
    """`text`, a playbooks.yml as it is, with the `who` of `phase` in `book` set to `new` for `klass`, on its one line,
    every other line and comment kept: (the new text, the line before, the line after). A `who` written as a mapping
    on one line takes the class (`{"*": owner, D: alone}`), one written as a word becomes such a mapping, and one
    written as a block takes the class's own line, changed or added. None when no change of one line gives exactly
    that file."""
    try:
        want = copy.deepcopy(yaml_load(text) or {})
        ph = next(p for p in want["playbooks"][book]["phases"] if isinstance(p, dict) and p.get("name") == phase)
        who = ph.get("who")
        ph["who"] = {**({"*": who} if isinstance(who, str) else dict(who or {})), klass: new}
        if want == yaml_load(text):
            return None                         # it reads so already
    except (yaml.YAMLError, KeyError, TypeError, StopIteration, AttributeError):
        return None
    lines = text.splitlines(keepends=True)
    own = re.compile(rf"^(?P<pre>\s*['\"]?{re.escape(klass)}['\"]?\s*:\s*)(?P<val>\S.*?)(?P<post>\s*(?:#.*)?)$")

    def candidates(i: int, line: str) -> list[list[str]]:
        body, end = line.rstrip("\n"), line[len(line.rstrip("\n")):]
        out = []
        for m in _WHO.finditer(body):
            val = m["val"]
            if val.startswith("{"):
                inner = val[1:-1].strip()
                key = re.compile(rf"((?:^|,)\s*['\"]?{re.escape(klass)}['\"]?\s*:\s*)([^,]+?)(\s*(?:,|$))")
                if key.search(inner):
                    inner = key.sub(lambda k: f"{k[1]}{new}{k[3]}", inner, count=1)
                else:
                    inner = f"{inner}, {klass}: {new}" if inner else f"{klass}: {new}"
                val = "{" + inner + "}"
            else:
                val = "{" + f'"*": {val}, {klass}: {new}' + "}"
            out.append([body[:m.start("val")] + val + body[m.end("val"):] + end])
        if re.match(r"^\s*(?:-\s+)?who\s*:\s*(?:#.*)?$", body) and i + 1 < len(lines):
            indent = re.match(r"^\s*", lines[i + 1])[0]
            out.append([line, f"{indent}{klass}: {new}\n"])
        if (m := own.match(body)):
            out.append([f"{m['pre']}{new}{m['post']}{end}"])
        return out

    for i, line in enumerate(lines):
        for changed in candidates(i, line):
            out = "".join(lines[:i] + changed + lines[i + 1:])
            try:
                if yaml_load(out) == want:
                    return out, line.rstrip("\n"), "".join(changed).rstrip("\n")
            except yaml.YAMLError:
                continue
    return None


def _bare(row_id: str) -> str:
    return row_id.removeprefix("board:")


def _times(n: int) -> str:
    return "once" if n == 1 else f"{n} times"


def _issue(r: Row) -> str:
    return (r.refs[0] if r.refs else r.id).removeprefix("board:")


def _when(r: Row) -> str:
    at = datetime.fromisoformat(r.data["said_at"]).astimezone(timezone.utc)
    return f"{at:%H:%M} UTC on {at.day} {at:%B %Y}"
