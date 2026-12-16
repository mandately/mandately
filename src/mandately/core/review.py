# SPDX-License-Identifier: BUSL-1.1
"""The Reviewer's review of a change (STK-2684): one comment on the change's issue, in a fixed shape that the engine
reads back, the way core.commands reads a person's word.

    Review passed at `<sha>`.
    Review asks for changes at `<sha>`.

The first line says what the review found and at which commit, by its full 40-character hash: a shorter prefix could
be matched by a new commit made to borrow the review. The findings follow on the lines below. Mandately's `review` tool
writes it (core.tools). The engine records it on the issue's row with the rule `reviewer.pass` or `reviewer.changes`,
and it counts only from the Reviewer (`by_reviewer`): the agent of a role that may review, as people.yml lists it under
`agents` (policy `reviewers`, `is_reviewer`). A person, or another agent, writing the same line counts for nothing.

Who reviews, and in what order, is lifecycle.yml's (STK-3590): a request's or a build's state may name a `review`, the
roles whose agents give it there (`review.by`; people.yml `review_by` for one that names none, else every role that
may review), and the review states run in the order the file lists them (core.policy `ReviewState`). A review counts
for the review state the work is in when its reviewer gives that state's review, else for the first state its reviewer
gives (core.engine `step_at`, kept on the review as `state`). Its pass there moves the work to the next review state,
after the last to the kind's `passed` state (core.engine `_passed_on`), so a state's clocks stop on work that passed
it; its `changes` sends the work back where the kind's `changes` says (core.reactions `review.changes`). Adding,
removing or reordering a review is one row. Two rows give the control plane's order: the Conductor's review against
the brief, then the Reviewer's code review at the same head (its policy/lifecycle.yml:61-63, :374,
gate/gatekeeper.py:2972 `request_review`).

On a class that merges on `review`, or on a state (classes.yml `merge: <state>`: the review states before it), the
merge check (core.gate) passes a change once each review state passed it at its head commit, in order, each pass after
the one before it (core.engine `through`): a push after a review asks every state again from the first, and `changes`
at the head keeps it waiting. Such a push moves the work back to the state the check waits at (core.engine
`back_to`), and each state's role is woken once per head, by its entry row or the merge check's request, whichever
comes first (core.watch `_request_review`).

Rounds are capped per review state (its `review.rounds`, else classes.yml `review_rounds`, 2 when unset; core.engine
`over_rounds`), each state counting its own reviews, as the control plane's Conductor allowed at most two review
round-trips per worker and issue, then asked the owner (control-plane agents/conductor.md:113). A round is one
send-back: the `changes` given until the work acts on them, however many commits they name, so an issue whose changes
land together (two repos, a submodule and its parent) spends one round when they go back at once. A `changes` starts
the next round when, since the round began, a run on the issue that is no reviewer's began or an agent that reviews
nothing moved the issue (a hand-in), its change got that commit, or the round already sent that change back
(core.engine `rounds` and `acted`, which read the issue's runs and moves and the change each kept review names; a
review on work the Lander lands names none, since its change opens only at a passed commit). The round past the cap is
recorded with the rule `classes.review_rounds` and the verdict `ask`, and the watch asks the people who hold `release`
(`rounds_ask`): `release` for another round, a `go` to take the change over, or `hold` to stop. A `release` answers
every round past the cap that began before it was said, and hands that round's findings to the builder once, as a
counted round's are (core.reactions `review.changes`, STK-4197); a later review, a pass included, answers none. Until
one of them answers, the merge check asks nobody to review again.

Work with nothing to land (a read, a replay: no commit, no change) is passed so (STK-5124):

    Review passed with nothing to land.
    Review passed with nothing to land at `<sha>`.

the second naming the head the read was made at: a pass before it at that commit is answered by it, so nothing waits
for that commit to land (core.closing `owed`, STK-5010). The engine records it with the rule
`reviewer.pass_none` (`NONE`), from the Reviewer only, as a pass, and keeps it on the issue's row apart from its
`reviews` (`NOTHING`), so no change, land or merge check reads it as a commit. It is refused while a change that names
the issue is open, or while an agent's branch of the issue ended its latest run with a commit no review or change has
(`pending`, from the heads the watch keeps when a run ends, core.reactions `keep_heads`): those are reviewed at their
head. It stands (`standing`) while the work is still in review where it was handed in: a later hand-in, or any later
review, takes it away. core.closing closes work that no change names on it once nothing holds it, the close naming the
review. Ported from the control plane's `approve --why` with no repository and no commit, "nothing to land: no branch,
no commit; it closes the build" (its cp/request.py:26, :885-886, and cp/closing.py:12-14 `unfinished`, read for "an
approve with nothing to land"). Before, nothing closed such work: STK-5010 and STK-5121 stood in review until the
watch's `machine_held` found them, and STK-4075, STK-3725 and STK-3720 closed only on a person's answer to an ask.

A change for a repeat request (core.repeats: its work, or an ancestor's, carries the `signature` mark `repeat:<class>`,
`repeat_of`) fixes its class, not the times its request listed. A repeated class becomes a rule row, and engine code
is only for a new kind, an adapter, a reply binding or a verifier (AGENTS.md, "Keeping the engine general and lean",
item 2). So a pass of one that adds lines to the files lifecycle.yml `repeats.engine` names, net of the lines it
deletes there (`engine_lines`, read with git where the commit is), is refused until its builder's end note says which
in one line, `Class fix: <rule row | new kind | adapter | reply binding | verifier>`, with what it covers beyond the
times listed (`fix_of`, the `note` tool's `class_fix`); a line that says `rule row` is refused beside engine code, and
a change of tests, docs and rules alone, or one that leaves the engine as long or shorter, needs none (`class_fix`;
net since STK-5854: STK-5800 took 37 engine lines out and edited 10 around them, and was refused for its 10). Any
pass of such work is refused, too, until the request's plan has filled its two sections, its class and a done-when
that names more than the issues it lists (core.repeats `unplanned`, STK-5744). Where the commit is in no repository
the server reads, a line that names a fix other than `rule row` stands. STK-5622: of the 39 repeat requests not
cancelled from 3 to 12 December 2026, 29 were fixed with engine code (2,068 lines), 5 with rule rows alone, and nothing
checked which a fix was. FIXES is the control plane's list of what stays code, beside the rule rows a repeated escape
becomes (its docs/clean-sweep/review-2026-10-29/design.md:539-547, "What a repeated escape becomes"); it triaged
each fix by hand and had no check of one, so the check is new.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from mandately.core.events import Actor
from mandately.core.ledger import Row

PASS, CHANGES = "pass", "changes"
WORDS = (PASS, CHANGES)
NONE = "pass_none"          # a pass with nothing to land: its rule is reviewer.pass_none
NOTHING = "nothing_lands"   # on an issue's row: the latest pass with nothing to land the engine kept (`standing`)
SHA = re.compile(r"^[0-9a-f]{40}$")
_FIRST = re.compile(r"^[\s*_>]*review\s+(?P<word>passed|asks\s+for\s+changes)\s+at\s+`?(?P<sha>[0-9a-f]{40})`?"
                    r"[*_]*\.?[\s*_]*$", re.I)
_NONE = re.compile(r"^[\s*_>]*review\s+passed\s+with\s+nothing\s+to\s+land(?:\s+at\s+`?(?P<sha>[0-9a-f]{40})`?)?"
                   r"[*_]*\.?[\s*_]*$", re.I)
RULE = "reviewer"           # the rule prefix: reviewer.pass, reviewer.changes
FIXES = ("rule row", "new kind", "adapter", "reply binding", "verifier")    # a class fix (`class_fix`)
_FIX = re.compile(r"^[ \t*_-]*class fix\s*:[*_]*[ \t]*(?P<says>[^\n]*)$", re.I | re.M)
MAINS = ("refs/heads/main", "refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/heads/master")
ROUNDS = "classes.review_rounds"    # the rule of a `changes` round past the cap: it asks a holder of `release`


@dataclass(frozen=True)
class Review:
    word: str               # pass or changes
    sha: str                # the commit it reviewed: its full hash, in lower case


def parse(text: str) -> Review | None:
    """The review a comment carries on its first line, or None."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    if lines and (n := _NONE.match(lines[0])):
        return Review(NONE, (n["sha"] or "").lower())
    m = _FIRST.match(lines[0]) if lines else None
    if not m:
        return None
    return Review(PASS if m["word"].lower() == "passed" else CHANGES, m["sha"].lower())


def text(word: str, sha: str, findings: list[str]) -> str:
    """The comment for a review: its first line, then the findings, one per line."""
    if word == NONE:
        first = "Review passed with nothing to land" + (f" at `{sha}`." if sha else ".")
    else:
        first = f"Review passed at `{sha}`." if word == PASS else f"Review asks for changes at `{sha}`."
    return "\n".join([first, *([""] + [f"- {f}" for f in findings] if findings else [])])


def at(sha: str, head: str | None) -> bool:
    """Is the commit a review names the change's head? Only its full hash names it: a prefix never does."""
    return bool(head) and SHA.match(sha) is not None and str(head).lower() == sha


def by_reviewer(actor: Actor, policy, among: tuple[str, ...] | None = None) -> bool:
    """Is `actor` the Reviewer: an agent whose id is the entry people.yml lists under `agents` for one of the policy's
    `reviewers` (or of `among`, one review state's), itself or through an alias (policy `is_reviewer`)? The policy,
    this and the watch's request share that one answer; a name on the board never makes an agent the Reviewer."""
    return actor.type == "agent" and policy.is_reviewer(actor.id, among)


def by_release_reviewer(actor: Actor, policy) -> bool:
    """Is `actor` a Reviewer whose `reviewed: agree` releases work by delegation (core.delegation, core.selection)?
    The agent of a role people.yml `release_by` names, as `by_reviewer` reads it; without the key, of every role that
    may review, whatever `review_by` names."""
    return actor.type == "agent" and policy.is_release_reviewer(actor.id)


def fix_of(text: str) -> tuple[str, str] | None:
    """The class fix the last line of `text` that opens `Class fix:` names, as (one of FIXES, what it covers beyond
    the times its request listed); None when no line opens so, or the line names none of FIXES."""
    lines = list(_FIX.finditer(text or ""))
    says = lines[-1]["says"].strip(" *_`") if lines else ""
    kind = next((f for f in FIXES if says.lower().startswith(f)), None)
    return (kind, says[len(kind):].strip(" \t:-,.;`*_")) if kind is not None else None


def repeat_of(row: Row, policy, ledger) -> str | None:
    """The key of the repeat request (core.repeats) `row`'s work is for: itself or an ancestor whose `signature` mark
    opens `repeat:` (core.repeats `signature`); None for any other work."""
    from mandately.core import engine, selection        # each reads the engine, which reads this module
    mark = selection.marks_of(policy)["signature"]
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger):
        r = ledger.get(rid)
        if r is not None and str((r.data.get("metadata") or {}).get(mark) or "").startswith("repeat:"):
            return rid.removeprefix("board:").upper()
    return None


def engine_lines(folders, sha: str, engine: list[str]) -> int | None:
    """The net lines commit `sha` adds to the files `engine` names (lifecycle.yml `repeats.engine`) against its base,
    the newest commit it shares with a main branch (MAINS): the lines it adds there less those it deletes, below 0 when
    it leaves the engine shorter, read with git in the first of `folders` that holds it; None when none does, or none
    has a main branch. Net (STK-5854): a rule-row fix that takes engine code out still edits a line or two around it
    (STK-5800 at f2546065, +10 and -37), and the control plane's code ceiling counted its engine the same way, a change
    that adds code naming what it deletes (its README.md:3021-3024)."""
    for f in folders:
        def git(*args: str) -> str | None:
            try:
                p = subprocess.run(["git", "-C", str(f), *args], capture_output=True, text=True, timeout=60,
                                   stdin=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired):
                return None
            return p.stdout if p.returncode == 0 else None
        if not Path(f).is_dir() or git("cat-file", "-e", f"{sha}^{{commit}}") is None:
            continue
        mains = [m for m in MAINS if git("rev-parse", "--verify", "--quiet", m) is not None]
        base = git("merge-base", sha, *mains) if mains else None
        stat = git("diff", "--numstat", "--no-renames", base.strip(), sha) if base else None
        if stat is None:
            return None
        return sum(int(n) - int(d) for n, d, path in (ln.split("\t", 2) for ln in stat.splitlines()
                                                      if ln.count("\t") >= 2)
                   if n.isdigit() and d.isdigit() and any(fnmatchcase(path, p) for p in engine))
    return None


def class_fix(key: str, request: str, sha: str, lines: int | None, fix: tuple[str, str] | None) -> str:
    """Why a pass of `key`, work for the repeat request `request`, is refused at `sha`, in words; "" when it stands. A
    repeated class becomes a rule row; engine code only for a new kind, an adapter, a reply binding or a verifier
    (AGENTS.md, "Keeping the engine general and lean", item 2), so a change that adds `lines` of engine code, net
    (`engine_lines`; None: unread), names which in its builder's line `Class fix:` (`fix`, `fix_of`), and what it
    covers beyond the times listed (STK-5622: 29 of 39 such fixes added engine code, and nothing checked which one
    each was). One that leaves the engine as long or shorter needs no line (STK-5854)."""
    kind, covers = fix or ("", "")
    why = "" if lines is not None and lines <= 0 else "no line of its builder names its class fix" if not kind else \
        "its line says `rule row`, and a rule row adds no engine code" if kind == "rule row" else \
        f"its line says `{kind}` and not what it covers beyond the times {request} listed" if not covers else ""
    how = (f"its engine code is unread here: {sha[:7]} is in no repository this server reads, so fetch it into one"
           if lines is None else f"it adds {lines} {'line' if lines == 1 else 'lines'} of engine code, net of what it "
           "deletes there")
    return why and (f"Refused, nothing posted: {key} is work for the repeat request {request}, {how}, and {why}. Its "
                    "builder adds one line to its end note: `Class fix: <new kind | adapter | reply binding | "
                    "verifier>: <what it covers beyond the times listed>` (`note`'s `class_fix`), or makes it a rule "
                    "row that adds no engine code, net. Then call review again.")


def rounds_ask(ref: str, v, who: list[str]):
    """The ask a `changes` round past the cap raises on issue `ref` (a verdict `v` with the rule ROUNDS): another
    round, take it over, or stop. Only a person can weigh the findings against the brief, so none is recommended."""
    from mandately.core.asks import Ask         # core.asks reads core.engine, which reads this module
    return Ask(ref=ref, needs="release", who=who, what=f"The review of {ref} is past its rounds of changes.",
               why=f"{v.reason} ({v.rule})",
               options=[("release", "another round: the builder answers the findings and the review reads its next "
                                    "commit"),
                        ("go", "you take it over: the change merges at its latest commit on your word"),
                        ("hold", "it stops where it is until a later word")],
               recommended="none", none_because="the findings are in the review; only you can weigh them against the "
                                                "brief",
               if_no_answer="the change waits for your word. Nobody is asked to review it again.")


def pending(issue: str, policy, ledger) -> list[str]:
    """Why a pass with nothing to land is refused on `issue`, in words: each open change that names it, and each head an
    agent's branch of it had when that agent's latest run on it ended (core.reactions HEADS, kept only where a
    `run.committed` row reads them) that no review and no change of the issue has. Empty when nothing lands."""
    from mandately.core import lander, metrics, reactions     # each reads the engine, which reads this module
    key, out = issue.upper(), []
    ends = {policy.change_state(k) for k in ("pr.merged", "push.main", "change.reverted")} - {None}
    lands = [c for c in ledger.rows(kind="land") if key in metrics.change_issues(c)]
    out += [f"{c.id.split(':', 1)[1]} is open" for c in lands if c.closed is None and c.state not in ends]
    row = ledger.get(f"board:{key}")
    seen = {str(r.get("sha") or "").lower() for r in ((row.data.get("reviews") if row is not None else None) or [])}
    seen |= {h for c in lands for h in lander.heads_of(c)}
    latest: dict[str, Row] = {}                         # each agent's latest run on the issue that ended
    for run in ledger.rows(kind="run"):
        if run.closed is None or metrics.run_issue(run) != key:
            continue
        o = latest.get(who := str(run.data.get("agent") or ""))
        if o is None or (run.closed, run.id) > (o.closed, o.id):
            latest[who] = run
    for run in latest.values():
        for repo, branches in sorted((run.data.get(reactions.HEADS) or {}).items()):
            out += [f"`{b}` in {repo} has {str(sha)[:7]}, which main lacks" for b, sha in sorted(branches.items())
                    if str(sha).lower() not in seen]
    return out


def standing(row, policy, ledger) -> dict | None:
    """The pass with nothing to land kept on `row` (NOTHING) that still stands: the work is in review (the state the
    board's `in_review` means, or a review state of its kind), it entered that state before the pass, and no review came
    after it. None otherwise: a later hand-in, a `changes` or a review at a commit takes it away."""
    from mandately.core import timeouts                 # it reads the engine, which reads this module
    p = row.data.get(NOTHING) if row is not None else None
    if not p or row.closed is not None:
        return None
    states = {policy.state_for("in_review"), *(s.state for s in policy.review_states(row.kind))} - {None, ""}
    entered = timeouts.entering(row, ledger)
    if row.state not in states or (entered is not None and entered.at.isoformat() > p["at"]):
        return None
    if any(str(r.get("at") or "") > p["at"] for r in row.data.get("reviews") or []):
        return None
    return p


def unpassed(row, policy, ledger) -> bool | None:
    """Is the open work on `row`, in review with no change naming it, a read its review left standing: a run of a
    reviewer on it began after it was handed in (it entered its state) and ended, no review since sent it back, nothing
    of it lands (`pending`) and no pass with nothing to land stands? Work whose review is still to come is not, None
    (core.health REVIEW): its reviewer is woken on the hand-in (STK-5010 passed at a commit main had, STK-5121 called no
    review)."""
    from mandately.core import metrics, timeouts        # each reads the engine, which reads this module
    entered = timeouts.entering(row, ledger)
    since = entered.at if entered is not None else row.opened
    key = row.id.removeprefix("board:").upper()
    later = [r for r in row.data.get("reviews") or [] if str(r.get("at") or "") >= since.isoformat()]
    if later and max(later, key=lambda r: str(r.get("at")))["word"] == CHANGES or standing(row, policy, ledger):
        return False
    if not any(r.closed is not None and r.opened >= since and metrics.run_issue(r) == key and
               policy.is_reviewer(str(r.data.get("agent") or "")) for r in ledger.rows(kind="run")):
        return None
    return not pending(key, policy, ledger)
