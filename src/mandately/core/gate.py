# SPDX-License-Identifier: BUSL-1.1
"""The merge check a pull request gets in the rules-on week: the verdict for merging it now, with any person's word
already given on the change or its issue. A forge adapter posts the result as a status check (`Forge.check`); the
watch posts it on every open change, each pass (core.watch).

The check fails when a path of the change is outside the consent of the issue it names and its scope binds it: the
first line names the `scope:` line it misses. Under classes.yml `consent_scope: held` (the default, the control plane's
gate) scope binds only the paths sensitive.yml `go_paths` holds; another path outside it goes on to its class's word as
any change, and is not inside the consent for `consent_stands_for_go`. Under `all` it binds every path. A path in
sensitive.yml `free_paths` (an agent's notes) is inside every consent. It passes
again once the change leaves the path, or once a person who may release says `widen` on the issue, which writes the
lines its ask names into the consent as theirs (`_consent_ask`, `lines_of`, core.engine `_take_widen`; STK-3326),
types them in a bounds reply, or posts a consent block that covers it; a `go` alone changes nothing there. Otherwise it is pending while the change
waits for a person's word, naming the word and who can give it, and passes once it may merge.

A change whose lander holds people.yml `session` (core.engine `session_of`: the login that opened it, never an agent)
is their own session's: its issue's consent binds it neither by `scope:` nor by `keys:`, as the engine asks it for no
go, and its check says so (STK-3352; the control plane's session PR, gate/gatekeeper.py `session_verdict`: CI alone).
A `hold`, the box check and the owner's go on `go_paths` stay as for any change: a session's change to a held path
waits for the owner's own `go`, the owner's own session included, since a session pushes under its person's login
(STK-3406; the control plane's `owner_go_always`, policy/constitution.json:12).

The consent that binds a change is its issue's and, under classes.yml `consent_with_parent`, each parent's above it
(core.engine `consent_of`). Under `own_go: false` the `go` of the person who opened the change does not pass it: a
second person's does (the control plane's person PR, gate/gatekeeper.py:2491 `evaluate_person`); the owner's go on the
owner's paths is the owner's whoever opened it. Under classes.yml `consent_stands_for_owner_go`, a path of `go_paths`
named exactly in the consent the owner released, or posted or widened since, has that go already, unless
sensitive.yml `never_consent` names it (core.engine `owners_consent`, STK-3326; the control plane's policy/consent.yml
`gate: "on"`); a person's own session change is never judged by consent, so it still waits for the owner's own go.

The ask a check forms (`Check.ask`) goes to the people who give its word, and the watch posts it on the change's issue
once for each `Check.once` (core.watch `_check_asks`, STK-3313): a word's at each head commit; a consent failure's, to
the people who may release, naming the change and the exact lines it misses, once for each set of them. A word's ask
names the change's latest commit, links its diff where the forge gives one (`diff`, the forge's `files_url`) and says
who passed it there and their first line, from the ledger (`_passed`: the Reviewer's review, the Steward's, or that
none did yet): the control plane's go ask named the head, linked `<PR>/files` and quoted the Steward's verdict
(gate/gatekeeper.py:416, :435, :440). A change that names no issue is asked under the control issue, where there is one
(core.control), and its check says so (`no_issue`).

A change whose class merges on `review` (STK-2684), or on a state of lifecycle.yml (classes.yml `merge: <state>`),
waits for its review steps instead, never for a person's ask (STK-3590): lifecycle.yml's review states, in order, up to
that state (core.engine `review_steps`). It is pending at the first step that has not passed it at its head commit,
naming that step's role, never the first reviewer, until each step's latest review given after the step before it
passed (core.engine `through`, core.review). A push that changes what it adds or removes makes it pending again at the
first step, and `changes` at the head keeps it pending. A change
brought up to date with its base that adds and removes the same lines (core.engine `change_of`) keeps what
classes.yml `update_keeps` names: the review given at the earlier head, and a person's `go` given since those lines
last changed; it is asked
about once, not once per update. A person's `go` passes it too,
the owner's paths still wait for the owner's go, and the consent failure still comes first. While it waits for a
review, the check carries the request the watch posts to that step's role (`ReviewRequest`), once per head commit and
step. Once that step's rounds of changes on the issue are past its `rounds` (classes.yml `review_rounds` without them,
core.engine `over_rounds`), it carries no request: it waits for a person, until a `release` gives another round, a `go` takes it over, or a `hold`
stops it (STK-3030).

While the control issue's `autogo` stands (core.control), a change of a class it does not cover waits for a person's
`go`, whatever its row says and inside its consent too: the engine's verdict says so, and the check reads it as any
other.

With a Steward in sensitive.yml (core.steward, STK-3032), a change that waits for the owner's go on `go_paths` alone,
every path of it inside the Steward's scope, of a class `autogo` covers and with the canary not failed, passes on the
Steward's pass at its head instead: the engine's verdict says so. While it waits, the check names the Steward and
carries the request the watch posts to it (`steward.Request`), once per head commit; `changes` from the Steward at the
head keeps it waiting for a new commit or the owner's go. The rules the engine reads come from the team's checkout,
never from the change, so the change being judged cannot edit them.

The control plane's refusals (STK-2968), read from sensitive.yml (core.policy) and from what the forge read of the
change (`files`: each file's path, status, patch, added lines and size):
- a credential name the change adds that the issue's `keys:` lines do not name fails it, as a path outside its scope
  does: the first line names the `keys:` line it misses, and only a person who may release widens it;
- the box check (core.minter): when the issue asks for one, or a row of connections.yml `cloud.parts` names one for a
  path the change touches (core.policy `box_parts`, read from the same paths the Minter reads), a FAIL at the change's
  head fails it, until a new commit or a new `recheck` passes; while no verdict has come, a check that would pass
  waits for it, and so it does on the pass of a record run (`recorded`: the prices.yml `box_checks` row that prices
  its command says `record: true`), which records what the next head replays and is never the change's check
  (STK-5667);
- generated output (`generated`), a file over `max_blob_mb` or whose size the forge did not give, and, on an issue
  whose consent has a `keys:` line, a file whose added lines the forge did not give, wait for the owner's go, as a path
  in `go_paths` does; consent never covers them;
- a check main requires that is red there holds no change here: a change green in its own checks merges, and one red
  only where main is red waits for main at the merge (core.mainline, core.integrator). A check sensitive.yml lists as
  known red in the change's repository (`known_red`, with the issue that makes it green) is named in a line at the
  end of the summary while it is red on main.
A change that names no issue (its title, its branch, or the board's run its branch names: `issue_from`, STK-3065) counts
a word on the change itself, and, where there is a control issue, on the ask issue filed for it there (core.engine
`_for`); its pending check says so, and how to make a word on the issue count too.

The failures come first, then a `hold`. The watch (core.watch) passes `files`, each with its `size` from the
forge's `sizes` when `max_blob_mb` is set (`size_unread` when it gave none), and `main_red`, the checks red at main's
head. It passes the change's paths and files less those whose content equals the base branch's tip (the forge's
`same_as_base`): a change behind its base is judged on what it changes there, never on a file main already holds as
it is (STK-3403: 16 such files of one change failed its consent).
A file whose patch the forge's list left out (a diff too large to show) gets it from the forge's `patches`, read from the
change's commits, when the issue binds keys; only a file neither gave waits for the owner's go.

A held GitHub Actions workflow whose diff adds no secret, no trigger and no permission (core.workflows, STK-4843) needs
no owner's go: the engine reads it as no held path (its probe's `cleared`), and the check's summary names what the
workflow check read and why each held workflow was cleared or left to the owner's go. Its consent binds it as before.

A person's deputy (people.yml `deputy`, core.deputies) gives their `go` as theirs, and a word of its counts here as
any `go` does, but nowhere `deputy_may` keeps it out: a change of the rules' power files, a held workflow the workflow
check did not clear, or a change that deputy opened. A change a deputy opened is held to its person's standing consent
(people.yml `consent`) as well as its issue's, a failure naming what is outside it (`_standing_outside`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from mandately.core import asks, boxes, consent, control, deputies, engine, metrics, minter, review, spend, steward, \
    waits
from mandately.core import checks, workflows
from mandately.core.lines import or_list
from mandately.core.playbooks import WAIT_MARKS
from mandately.core.asks import ASKER, Ask, for_verdict, holders, wanted
from mandately.core.events import NAMES_ISSUE, Actor, Event
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import REVIEW, PolicySet

SHOWN = 140                 # what a forge shows of the summary's first line (GitHub's status description)


@dataclass(frozen=True)
class ReviewRequest:
    """What the watch asks the review state's role on the change's issue: review `ref` at its head commit `sha`."""
    ref: str
    issue: str
    sha: str
    reviewers: tuple[str, ...]  # the agents of the review state it waits at, as the register names them: the first
    #                             on the board is asked
    state: str = ""             # that review state (core.policy `ReviewState`); "" for the first or the only one

    @property
    def asked(self) -> str:
        """What the watch keeps once it asked (core.watch `_request_review`): the commit, and a later review state's
        name, so each state is asked once per head."""
        return f"{self.sha}@{self.state}" if self.state else self.sha

    def text(self) -> str:
        return (f"Review {self.ref} at `{self.sha}`: its changes against its base branch, up to this commit, and "
                f"what {self.issue} asks.\n"
                "Then call Mandately's `review` tool with this commit: `pass`, or `changes` with your findings.\n"
                "The merge check passes the change once your review passes this commit. A later push asks for a new "
                "review.")


@dataclass(frozen=True)
class Check:
    conclusion: str         # success (may merge), pending (waits for a person's word), failure (outside its consent)
    title: str
    summary: str            # its first line is what the change's page shows
    ask: Ask | None = None
    review: ReviewRequest | None = None     # pending for the Reviewer alone: the request to post
    steward: steward.Request | None = None  # pending for the owner's go, which the Steward's pass decides too
    once: str | None = None                 # what `ask` is asked once for (core.watch): the word at a head commit, or
    #                                         the consent lines the change misses
    why: str = ""                           # why it passes or waits, by name (core.policy CHANGE_WAITS): what a
    #                                         change's clock reads (core.watch `judged`, core.reactions `change.waits`)
    box: dict | None = None                 # the box check's part at the head (`box_part`), once it was read: kept in
    #                                         `judged` and at the merge (core.integrator `merged_for`), so what the
    #                                         check required when the change merged can be read after (STK-3280)
    then: str = ""                          # what it waits for once the box check passes (`_box_waits`): `look`


def merge_check(ref: str, paths: list[str], policy: PolicySet, ledger: Ledger, issue: str | None = None,
                author: Actor | None = None, issue_from: str = "title", sha: str | None = None,
                files: list[dict] | None = None, main_red: list[str] | tuple[str, ...] = (),
                diff: str | None = None, listed: int | None = None) -> Check:
    """May the change `ref` ("repo#n") merge now? Judged as if it merged this moment. A word counts only from a
    person, after the change's latest commit, on the change or on the issue it names (its title, its branch, or the
    board's run its branch names: `issue_from`). A path outside that issue's consent that its scope binds
    (classes.yml `consent_scope`: by default only a path that always needs the owner's go) fails it, before any word
    is looked at, and so does a credential name outside it. `sha` is the change's head commit, where a review and a box
    verdict must be (else the one its row keeps). `files` is what the forge read of each file (path, status, patch,
    additions, size), when it read them; `main_red` the checks main requires that are red now, read for the line
    about the known red ones alone; `diff` the address of the change's diff the forge gives (its `files_url`), which a
    word's ask names; `listed` how many files the forge listed before main's copies were taken out (core.minter
    `listed`), which says whether the box check reads a list that may be cut, as the Minter does (else `files`')."""
    repo = _repo(ref, ledger)
    read = workflows.check(files, paths) if files is not None else []
    probe = Event("git", "pr.merged", datetime.now(timezone.utc), ref, author or Actor("mandately", "Mandately", "bot"),
                  {"paths": paths, **({"issue": issue, "issue_from": issue_from} if issue else {}),
                   **({"cleared": [r.path for r in read if r.cleared]} if any(r.cleared for r in read) else {}),
                   **({"head_sha": sha} if sha else {}), **({"repo": repo} if repo else {}),
                   **({"author": author.id} if author else {})})
    issue = counted(issue, issue_from)
    own = engine.session_of(probe, policy, ledger)     # a session holder's own change: its issue's consent binds none
    missed = [] if own else engine.outside_consent(issue, repo, paths, policy, ledger)
    if missed:
        return _outside(ref, issue, repo, missed, policy)
    bounds = None if own else engine.consent_of(issue, policy, ledger)
    names = _keys_outside(bounds, files, policy)
    if names:
        return _keys(ref, issue, names, policy)
    by_deputy = deputies.of_actor(policy, author.id) if author is not None else None
    if by_deputy is not None:                   # a deputy's change: its person's standing consent binds it too
        if (outside := _standing_outside(by_deputy, repo, paths, files, policy)) is not None:
            return outside
    head = sha or _head(ref, ledger)
    box = minter.verdict_of({"ref": ref, "repo": repo, "sha": head, "issue": issue, "paths": paths,
                             "listed": len(files or ()) if listed is None else listed}, ledger,
                            policy) if issue else None
    unready = box is not None and not policy.readies(box[0].repo)    # no box readies it: nothing to wait for
    box = None if unready else box
    record = recorded(box, policy)
    part = box_part(box, record)

    def _known(check: Check, known: list[tuple[str, str]]) -> Check:
        check = _unboxed(check, ref, policy) if unready else check
        line = workflows.said([r for r in read if policy.sensitive([r.path], repo)])
        check = replace(check, summary=f"{check.summary}\n{line}") if line and check.conclusion != "failure" else check
        return replace(_known_red(check, known), box=part)
    if box is not None and box[1] is False:
        return _known(_box_failed(box[0]), [])
    known = [(n, policy.known_red(repo, n)) for n in main_red if policy.known_red(repo, n)]
    waited = _issue_waits(issue, policy, ledger, probe.at)
    if waited is not None and waited.conclusion == "failure":
        return _known(waited, known)
    v = engine.decide(probe, policy, ledger)
    owned = _owners_files(paths, files, policy, bounds, repo)
    if owned and not (v.verdict == "ask" and v.needs == "owner"):
        rule, _ = owned[0][1]
        v = engine.Verdict("ask", policy.rule(rule), f"{len(owned)} file(s) always need the owner's go: "
                           f"{', '.join(f'{p} ({why})' for p, (_, why) in owned[:3])}.", "owner")
    check = _word(ref, issue, head, v, policy, ledger, engine._lander(probe, policy, ledger), diff,
                  deputy_may(paths, read, author, policy, repo))
    rows = [f"git:{ref}"] + ([f"board:{issue}"] if issue else [])
    who_held = engine.held(rows, ledger, policy, also=("go",), for_word="go")  # a `go` merges a held change, starts nothing
    if who_held:                # Mandately's own hold asks for that `go` (STK-3931: no ask named #416); a person's
        said = f"{who_held} said `hold`; it merges after a `go` or `release`."      # stands, asking nothing more
        own_hold = who_held == ASKER.id
        ask = replace(check.ask, why=f"{said}\n{check.ask.why}") if check.ask and own_hold else None
        return _known(Check("pending", "On hold", said, ask=ask, once=check.once if ask else None, why="hold"), known)
    if waited is not None:
        return _known(waited, known)
    if check.conclusion == "pending" and v.needs == "owner" and v.rule.startswith("sensitive.go_paths") and not owned:
        check = _for_steward(check, probe, paths, issue, head, policy, ledger)
    if own:
        check = _session(check, own, issue, v)
    check = _look(check, ref, issue, head, ledger, policy, paths, repo)
    if box is not None and (box[1] is None or record):
        return _known(_box_waits(box[0], check, record), known)
    return _known(check, known)


def _standing_outside(d, repo: str | None, paths: list[str], files: list[dict] | None,
                      policy: PolicySet) -> Check | None:
    """A failure for a change deputy `d` opened that leaves its person's standing consent (core.deputies): a path its
    scope does not cover, or a credential name its keys do not name; None inside it. A person with no standing consent
    gives the deputy nothing to change."""
    bounds = deputies.standing(policy, d.person)
    whose = f"{d.person}'s standing consent (people.yml `consent`)"
    if bounds is None:
        return Check("failure", "Outside standing consent", f"{d.board} opened it for {d.person}, who has no standing "
                     f"consent, so it may change nothing. A person's own change passes as before.", why="consent")
    out = [p for p in paths if bounds.scope is not None and not bounds.covers(str(repo or ""), p)]
    if out:
        return Check("failure", "Outside standing consent", f"{d.board} opened it for {d.person}, and "
                     f"{', '.join(f'`{p}`' for p in out[:3])} {'is' if len(out) == 1 else 'are'} outside {whose}. "
                     "A person agrees to a wider line in people.yml.", why="consent")
    names = _keys_outside(bounds, files, policy)
    if names:
        return Check("failure", "Outside standing consent", f"{d.board} opened it for {d.person}, and it adds "
                     f"{', '.join(f'`{n}`' for n in names)}, which {whose} does not name.", why="consent")
    return None


def _issue_waits(issue: str | None, policy: PolicySet, ledger: Ledger, at: datetime) -> Check | None:
    """What lifecycle.yml's `waits.merge` rows hold a change of `issue` for (core.waits `merge`), or None: `cancelled`
    (its issue ended in a terminal state that is not done) fails it; `parked` (the `parked` mark or a first line
    `Parked:` that stands, as core.waits reads it) and `land_after` (the mark's day still to come) keep it pending.
    The control plane's gate/gatekeeper.py:1052 `hold_parts` and :1045 `land_after_verdict`; its PARKED was the
    board's status (backlog or cancelled, :1028), where here parked is the mark or the first line, the one reading
    every other wait uses. A person's own session change is held alike.

    `trial` (the default pack's row: the issue's `public_pr` mark names an outside pull request it tries against
    main) keeps it pending "Trial" at every head, a review's pass included, so the check never passes and nothing
    merges it by the rules; its change landed as a draft (core.lander `_land`). The import brings the outside change
    in after its public merge. New (STK-5702): the control plane had no outside change to try, and read no verdict
    on a fork's head (gate/gatekeeper.py:1879-1887 `branch_head`)."""
    row = ledger.get(f"board:{issue}") if issue else None
    got = waits.merge(row, policy, ledger, checks.instant(at)) if row is not None else None     # as dispatch (STK-5555)
    if got is None:
        return None
    verdict, said = got
    if verdict == "cancelled":
        return Check("failure", "Cancelled", f"{issue} is `{row.state}`, so its change does not merge.",
                     why="cancelled")
    if verdict == "parked":
        return Check("pending", "Parked", f"{issue} is {said}, so its change waits: it merges once the park ends.",
                     why="parked")
    marks = policy.playbooks.waits if policy.playbooks else WAIT_MARKS
    if verdict == "trial":
        pr = str((row.data.get("metadata") or {}).get(marks["public_pr"]) or "").strip() or "an outside pull request"
        return Check("pending", "Trial", f"{issue} tries {pr} against main, so it stays a draft. The import brings it "
                     f"in once {pr} merges.", why="trial")
    mark = marks["land_after"]
    return Check("pending", f"Holds the merge until {said}", f"{issue}'s `{mark}` holds the merge until {said}.",
                 why="land_after")


LOOKED = "ok"                   # the reply to a visual change's `ASK (test)` that lets it merge (STK-4012)


def visual(rid: str, ledger: Ledger, policy: PolicySet | None = None, paths: list[str] | None = None,
           repo: str | None = None) -> list[str] | None:
    """The rows where the look of a change of issue row `rid` is asked when its check is visual (its own row and its
    request's above it), else None. The check is its own, else its request's, as the control plane read it
    (tools/shipper.py:955 `check_of`): the `check:` line of its consent (core.consent KINDS), a text read, as the
    consent block is (AGENTS.md "Routing reads data, not text"). With `policy`, None too for a change in `repo` whose
    `paths` sensitive.yml `look_paths` does not hold (`drawn`). An item whose own `check` mark says `visual`
    (`own_look`) is visual whatever it touches."""
    row = ledger.get(rid)
    up = ledger.get(f"board:{row.data['parent']}") if row is not None and row.data.get("parent") else None
    rows = [r for r in (row, up) if r is not None]
    said = [_check_of(r) for r in rows]
    return [r.id for r in rows] if own_look(row) or next((c for c in said if c in ("auto", "visual")), None) == \
        "visual" and (policy is None or drawn(policy, paths, repo)) else None


def own_look(row: Row | None) -> bool:
    """Is `row` an item (an issue with a request above it) whose own board metadata `check` says
    `visual`: the planner's word that this item's look is owed whatever its change touches (the owner's `item` on
    STK-6514: STK-6496's colour corrections drew nothing and merged at 02:18Z on 2026-12-29 with the look of their sheet
    owed). Never the `check:` line of its consent: `plan` copies its request's consent, that line included, onto every
    item (STK-6496 to STK-6500), so that line keeps `drawn` (STK-4722). The control plane read the task's own check
    first and no path (tools/shipper.py:953-961 `check_of`). The key is Mandately's own, as `verify` is
    (tests/test_engine_words.py ENGINE_KEYS)."""
    md = (row.data.get("metadata") or {}) if row is not None and row.data.get("parent") else {}
    return str(md.get("check") or "").strip().lower() == "visual"


def drawn(policy: PolicySet, paths: list[str] | None, repo: str | None = None) -> bool:
    """Is a change in `repo` of `paths` one a person looks at when its check is visual: one of its paths is in
    sensitive.yml `look_paths` (core.policy `looked`)? Every change is while the file sets no `look_paths`, and so is a
    change whose paths are not known, the stricter reading. The control plane asked the look of every change of a
    visual ship task (tools/shipper.py:955 `check_of`) and read no path, so it had no answer here (STK-4722)."""
    return not paths or policy.looked(list(paths), repo) != []


def _check_of(row: Row | None) -> str:
    """The first word of the `check:` line of `row`'s consent, lower case, else ''."""
    said = next((b for k, b in consent.of_row(row.consent).other if k == "check"), "") if row is not None else ""
    return (said.split() or [""])[0].lower()


def look_of(rows: list[str], tests: list[Row], since: datetime | None = None, only: str | None = LOOKED,
            heads: set[str] | None = None, ledger: Ledger | None = None) -> Row | None:
    """The latest reply to an `ASK (test)` on one of `rows`, among the test asks `tests`, said at or after `since`, or
    asked at one of `heads` (`looked_at`, read from `ledger`): that ask's row, which keeps who said it, when, and on
    which issue (core.asks `track`). `only`: the reply it must be (`ok`, as core.asks `answer_of` reads it), None for
    any."""
    runs: list[Row] | None = None

    def counts(r: Row) -> bool:
        nonlocal runs
        if since is None or datetime.fromisoformat(str(r.data["said_at"])) >= since:
            return True
        if not heads or ledger is None:
            return False
        runs = list(ledger.rows(kind="run")) if runs is None else runs
        return bool(looked_at(r, ledger, runs) & heads)

    said = [r for r in tests if r.state == "answered" and r.data.get("said_at") and any(x in r.refs for x in rows)
            and (only is None or asks.answer_of(r) == only) and counts(r)]
    return max(said, key=lambda r: str(r.data.get("said_at")), default=None)


def look_asked(rows: list[str], row: Row | None, sha: str | None, ledger: Ledger) -> Row | None:
    """The latest open `ASK (test)` on one of `rows` (the look's, `visual`) that asks for the look of change `row` at
    its head `sha`, by the rule `look_of` counts a reply by: opened since what it draws last moved (`look_since`), or
    asked at a head that holds it (`looked_at`, `same_heads`); else None. Any other open ask, about something else or
    an older head, asks nobody to look at this one: on 2026-12-29 STK-6501's iPhone try, open since 01:04, held
    STK-6497's look wake after its box passed at `ae4f212` (core.reactions `ask_open`) and was named as where its look
    waited (STK-5570). The control plane asked the look once per ship task and read no head (tools/shipper.py:971-991
    `looked`), so it had no answer here."""
    since, heads = look_since(row, sha), same_heads(row, sha)
    mine = [a for a in ledger.rows(kind="ask") if a.state == "open" and a.data.get("needs") == "test"
            and any(x in a.refs for x in rows) and (since is None or a.opened >= since
                                                    or bool(heads and looked_at(a, ledger) & heads))]
    return max(mine, key=lambda a: a.opened, default=None)


def looked_at(ask: Row, ledger: Ledger, runs: list[Row] | None = None) -> set[str]:
    """The commits the look `ask` was asked at, full and in lower case: the heads its work was handed in at when the
    ask opened, where the frames it asks about came from (they are posted before it, core.shipper `_frames`): each
    change of that work whose head came by then (`head_sha`, `head_at`), and the heads of the latest run on it that
    ended by then with one (a runner's `head`, else the zones' clones' `heads`, core.reactions `keep_heads`). Read from
    the ledger as it stood then, so a look answered before this rule keeps its commit too (STK-4116: the looker's `ok` on
    STK-4092 at 20:09:28 was given at 10ef39f, the head mandately#485 opened at 70 seconds later)."""
    work = {x.removeprefix("board:").upper() for x in ask.refs if x.startswith("board:")}
    out = {str(c.data["head_sha"]).lower() for c in ledger.rows(kind="land")
           if c.data.get("head_sha") and c.data.get("head_at") and metrics.change_issues(c) & work
           and datetime.fromisoformat(str(c.data["head_at"])) <= ask.opened}
    ended = sorted((r for r in (ledger.rows(kind="run") if runs is None else runs)
                    if r.closed is not None and r.closed <= ask.opened and metrics.run_issue(r) in work
                    and _run_heads(r)), key=lambda r: (r.closed, r.id))
    return out | (_run_heads(ended[-1]) if ended else set())


def _run_heads(run: Row) -> set[str]:
    """The commits a run ended with: a runner's `head`, else its agent's branches in the zones' clones (`heads`)."""
    d = run.data
    if d.get("head"):
        return {str(d["head"]).lower()}
    return {str(sha).lower() for branches in (d.get("heads") or {}).values() if isinstance(branches, dict)
            for sha in branches.values() if sha}


def _drawn_run(row: Row | None) -> dict:
    """The run of heads of change `row` that its head is in and a look carries over (core.engine `note_change`): the
    run of what it draws (`same.drawn`, kept while sensitive.yml `look_paths` is set), else the run of the whole
    change (`same`), else {}."""
    same = (row.data.get("same") or {}) if row is not None else {}
    return next((r for r in (same.get("drawn"), same) if r and row.data.get("head_sha") in r.get("heads", ())), {})


def look_since(row: Row | None, head: str | None) -> datetime | None:
    """From when a look counts for change `row` at its head `head`: since what it draws last moved (`_drawn_run`:
    under sensitive.yml `look_paths`, what it adds and removes in those paths; without them, in all of it), so a head
    that holds the looked head's drawn lines keeps the `ok`, whatever classes.yml `update_keeps` says and whatever moved
    outside them (STK-6081); else since its latest commit. The control plane asked the look once per ship task and read
    no head (tools/shipper.py:971-991 `looked`), so it had no answer here."""
    run = _drawn_run(row)
    return datetime.fromisoformat(run["since"]) if run.get("since") and head in (None, row.data.get("head_sha")) \
        else engine.head_at(row)


def same_heads(row: Row | None, head: str | None) -> set[str]:
    """The commits that hold what the change `row` draws at its head `head`, in lower case: the head, and the heads
    before it in its run (`_drawn_run`, as `look_since` reads it)."""
    head = head or (str(row.data.get("head_sha") or "") if row is not None else "")
    return {str(h).lower() for h in (head, *_drawn_run(row).get("heads", ())) if h}


def _look(check: Check, ref: str, issue: str | None, sha: str | None, ledger: Ledger, policy: PolicySet,
          paths: list[str], repo: str | None) -> Check:
    """A change whose check is visual (`visual`: its issue's `check:` line, else its request's) waits until a person
    said `ok` to the look (an `ASK (test)` on its issue or its request) since what it draws last moved (`look_since`:
    its lines under sensitive.yml `look_paths`, else all of them, STK-6081), the owner's
    decision of 2026-11-22 (STK-4019, STK-4012), or to a look asked at its head, whenever the change opened
    (`looked_at`, `same_heads`): a land opened from the commit the frames came from keeps the `ok` given before it
    (STK-4116). A later reply that is not `ok` (`changes`) keeps it waiting. A check
    that waits for something else says it waits for the look too. Unchanged for a change that is not visual. A visual
    change that touches no path of sensitive.yml `look_paths` (`drawn`) waits for no look, and its check says so in
    one line (STK-4722), unless its item's own `check` mark says `visual` (`own_look`). The look waits on an open test
    ask only when it asks for this head's look (`look_asked`)."""
    seen = visual(f"board:{issue}", ledger) if issue else None
    if seen is None:
        return check
    own = own_look(ledger.get(f"board:{issue}"))
    whose = "issue" if _check_of(ledger.get(f"board:{issue}")) == "visual" else "request"
    said = "Its own `check` metadata says `visual`" if own else f"Its {whose} says `check: visual`"
    if not own and not drawn(policy, paths, repo):
        first, _, rest = check.summary.partition("\n")
        line = f"Its {whose} says `check: visual`, and it touches no path in sensitive.yml `look_paths`, so no look " \
               "is asked."
        return replace(check, summary="\n".join(x for x in (first, line, rest) if x))
    tests = [r for r in ledger.rows(kind="ask") if r.data.get("needs") == "test" and any(x in r.refs for x in seen)]
    row = ledger.get(f"git:{ref}")
    last = look_of(seen, tests, look_since(row, sha), only=None, heads=same_heads(row, sha), ledger=ledger)
    if last is not None and asks.answer_of(last) == LOOKED:
        return check
    asked = look_asked(seen, row, sha, ledger)
    where = (asked.data.get("child") or issue) if asked is not None else issue
    line = f"waits for the look: `{LOOKED}` on {where}"
    if check.conclusion != "success":
        first, _, rest = check.summary.partition("\n")
        return replace(check, summary="\n".join(x for x in (first, f"It {line} too.", rest) if x))
    head = f" at {sha[:7]}" if sha else ""
    why = (f"{last.data.get('by') or 'someone'} replied `{last.data.get('word')}` to its look{head}; it waits for a "
           "new look." if last is not None else
           f"{said}, and nobody said `{LOOKED}` to its look{head} yet.")
    ask = _host_look(ref, issue, sha, asked, policy, ledger)
    return Check("pending", f"Waits for the look: `{LOOKED}` on {where}", f"It {line}.\n{why}", ask,
                 once=f"look@{look_since(row, sha) or sha}" if ask else None, why="look")


def _host_look(ref: str, issue: str, sha: str | None, asked: Row | None, policy: PolicySet,
               ledger: Ledger) -> Ask | None:
    """The look's `ASK (test)` the merge check asks itself (core.watch `_check_asks`, once while what the change adds and
    removes stands: `look_since`) for a change of host-session work (lifecycle.yml `hosts`, as intake routed it), to the
    people whose work it is (core.asks `whose`); None for other work, whose builder asks it with its frames when
    `reactions.look` wakes it, and while an ask an agent or a session posted is open there. Its reply is read as an
    agent's look is (core.asks `track`, the row's `look`). Why: a session is no agent the board wakes, so on 2026-12-07
    mandately#720 (STK-5188) waited 53 minutes for its look with no ask in anyone's Inbox. Ported from the control plane,
    whose shipper posted the look's `ASK (test)` itself (tools/shipper.py:1203-1260 `visual_asks`, :1105-1140
    `look_ask_text`)."""
    work = ledger.get(f"board:{issue}")
    if work is None or (work.data.get("route") or {}).get("kind") != "host" or \
            asked is not None and asked.data.get("asked_by"):
        return None
    return Ask(ref=issue, needs="test", who=asks.whose(issue, "test", policy, ledger),
               what=f"Does {ref}{f' at `{sha[:7]}`' if sha else ''} look right?",
               why=f"{issue} is host-session work and its check is visual, so {ref} merges once a person says "
                   f"`{LOOKED}` to its look. Mandately asks, as the board wakes no session.",
               options=[(LOOKED, f"it looks right, and {ref} merges once nothing else holds it"),
                        ("changes: <what to fix>", "it waits, and the session fixes it")],
               recommended=LOOKED, if_no_answer=f"{ref} waits for the look.",
               details=f"Its frames are the session's: on {ref} or on {issue}.")


def _session(check: Check, who: str, issue: str | None, v: engine.Verdict) -> Check:
    """The check of `who`'s own session change: it says the consent does not bind it, and once it passes on the
    session rule, that it is theirs, as the control plane's "Session PR" did (gate/gatekeeper.py `session_verdict`)."""
    passed = check.conclusion == "success" and v.verdict == "proceed"
    alone = ": CI alone decides." if passed else "."
    line = (f"{who} holds `session`, so {issue}'s consent does not bind their own change{alone}" if issue
            else f"{who} holds `session`: CI alone decides their own change." if passed else "")
    title = f"Session change by {who}" if passed else check.title
    first, _, rest = check.summary.partition("\n")
    return replace(check, title=title, summary="\n".join(x for x in (first, line, rest) if x))


def counted(issue: str | None, issue_from: str = "title") -> str | None:
    """The issue a change names where a word counts (its title, its branch or the board's run its branch names), or
    None: the issue whose consent binds it and where its asks are posted (core.watch)."""
    return issue if issue and issue_from in NAMES_ISSUE else None


def go_from(ref: str, issue: str | None, sha: str | None, right: str, policy: PolicySet, ledger: Ledger,
            opener: str | None = None, deputy: bool | str = True) -> str | None:
    """Who gave the `go` that counts for change `ref` at its head `sha` for the right `right`, as the merge check
    counts one: a person who holds it, on the change or on the issue it names (`counted`), given since what the change
    adds and removes last moved (core.engine `word_since`, so a go kept through an update by classes.yml
    `update_keeps` counts), with no `hold` after it. Under `own_go: false` the go of `opener`, the person who opened
    it, counts for the owner's right alone. A deputy's go counts as its person's where `deputy` lets it (`deputy_may`).
    None when none counts. The merge check's word (`_word`) and the Integrator's `go_given` (core.integrator) read it."""
    rows = [f"git:{ref}"] + ([f"board:{issue}"] if issue else [])
    since = engine.word_since(ledger.get(f"git:{ref}"), policy, sha)
    return engine.given(rows, ("go",), right, policy, ledger, since=since, but=_own(opener, right, policy),
                        deputy=deputy)


def deputy_may(paths: list[str], read: list, author: Actor | None, policy: PolicySet,
               repo: str | None = None) -> bool | str:
    """Whether a deputy's `go` counts for a change of `paths` (core.deputies): never on one that touches the rules'
    power files or the reach a deputy has (core.deputies `POWER`), a path sensitive.yml `never_deputy` names, or a held
    workflow the workflow check did not clear (`read`, core.workflows), and never the go of the deputy that opened it
    (its account, which `given` passes by)."""
    if not policy.deputies:
        return True
    held = {r.path for r in read if not r.cleared and policy.sensitive([r.path], repo)}
    if deputies.power_paths(paths, policy, repo) or held:
        return False
    own = deputies.of_actor(policy, author.id) if author is not None else None
    return own.board if own is not None else True


def _own(opener: str | None, right: str, policy: PolicySet) -> str | None:
    """The person whose own go does not pass a change waiting for `right`: its opener under `own_go: false`, but for
    the owner's right."""
    return opener if not policy.own_go and right != "owner" else None


def _word(ref: str, issue: str | None, sha: str | None, v: engine.Verdict, policy: PolicySet, ledger: Ledger,
          opener: str | None = None, diff: str | None = None, deputy: bool | str = True) -> Check:
    """The check by the rules' verdict and the words given: success, or pending for the word it waits for. A word
    counts from when what the change adds and removes last moved (`go_from`). `opener` is the person who opened the
    change: under classes.yml `own_go: false` their own go passes nothing but the owner's paths. The ask names the
    latest commit and its `diff` (`_at`), and who passed it there (`_passed`)."""
    if v.verdict == "proceed":
        return Check("success", "May merge", f"{v.reason} ({v.rule})", why="passed")
    right = "go" if v.needs == REVIEW else v.needs or "go"     # a person's go passes a change that waits for a review
    row = ledger.get(f"git:{ref}")
    own = _own(opener, right, policy)
    by = go_from(ref, issue, sha, right, policy, ledger, opener, deputy)
    if by:
        gave = wanted(right).replace("a `", "the `", 1)
        return Check("success", f"Go from {by}", f"{v.reason} {by} gave {gave}. ({v.rule})", why="passed")
    if v.needs == REVIEW:
        return _for_review(ref, issue, sha, policy, ledger, engine.review_steps(issue, _class(issue, policy, ledger),
                                                                               policy, ledger))
    needs = v.needs or "go"
    who = [p for p in holders(policy, needs) if not policy.is_agent(p) and p != own]
    ask = for_verdict(ref, v, who, f"Merging {ref}")
    if ask is not None:
        ask = replace(ask, why="\n".join(x for x in (ask.why, _at(sha, diff), _passed(issue, sha, row, policy, ledger))
                                         if x))
    where = "" if issue else f"{no_issue(wanted(needs), control.at_issue(ledger))}\n"
    theirs = f"{own} opened it, so their own go does not pass it (classes.yml `own_go`).\n" if own else ""
    first = (engine.kept(row, sha, "go", policy) or (sha,))[0]     # asked once for the change, not once per update
    return Check("pending", f"Waits for {wanted(needs)}",
                 f"{_waits(needs, who, here=not issue)}\n{where}{theirs}{ask.text() if ask else v.reason}", ask,
                 once=f"{needs}@{first}" if ask and sha else None, why="go")


def no_issue(word: str, under: str | None = None) -> str:
    """Where a word counts for a change that names no issue (`word`: "a `go`", "the owner's `go`"): on the pull request,
    and, with a control issue (`under`), on the ask issue filed for it there (core.watch `_check_asks`)."""
    where = (f"is asked on an ask issue under {under}, the control issue. It counts there or on this pull request."
             if under else "counts only on this pull request.")
    return f"This change names no issue, so {word} {where} Start its title with the issue's key, and {word} on the " \
        "issue counts too."


FINDING = 120               # what an ask quotes of a review's findings: the first line, cut to this many characters


def _at(sha: str | None, diff: str | None) -> str:
    """The ask's line that names the change's latest commit and where its diff is: the control plane's "at head
    `ae51fce1`" and "review it at <PR>/files" (gate/gatekeeper.py:416, :435); '' with no known head."""
    if not sha:
        return ""
    return f"Its latest commit is `{sha[:7]}`." + (f" Read the diff at {diff}." if diff else "")


def _passed(issue: str | None, sha: str | None, row, policy: PolicySet, ledger: Ledger) -> str:
    """Who passed the change at its head `sha`, or at a head that holds the same change (core.engine `kept`), from what
    the ledger keeps on its issue: the Reviewer's review with the first line of its findings, and the Steward's pass;
    that no review passed it yet, when the rules name a Reviewer. The control plane quoted the verdict that let a
    change come this far (gate/gatekeeper.py:375-388 `been_through`, :440 `steward_quote`). '' for a change that names
    no issue or whose head is unknown."""
    if not issue or not sha:
        return ""
    also = engine.kept(row, sha, "review", policy)
    said = []
    steps = engine.review_steps(issue, _class(issue, policy, ledger), policy, ledger)
    passes, _, last = engine.through(issue, sha, steps, policy, ledger, also)
    for r in [*passes, *([last] if last is not None else [])] if len(steps) > 1 else \
            [x for x in [engine.reviewed(issue, sha, ledger, also)] if x is not None]:
        found = next((ln.strip().lstrip("-*").strip() for ln in str(r.get("findings") or "").splitlines()
                      if ln.strip().lstrip("-*").strip()), "")
        quote = found if len(found) <= FINDING else found[:FINDING - 3].rstrip() + "..."
        did = "passed it" if r["word"] == review.PASS else "asked for changes"
        said.append(f"{r['name']} {did} at {r['sha'][:7]}{engine.carried(r, sha)}" + (f': "{quote}"' if quote else "."))
    s = steward.passed(issue, sha, ledger, also)
    if s is not None and s["word"] == review.PASS:
        said.append(f"{s['name']}, the Steward, passed it at {s['sha'][:7]}{engine.carried(s, sha)}.")
    if not said and policy.reviewers:
        said.append(f"No review passed it at {sha[:7]} yet.")
    return " ".join(said)


def _class(issue: str | None, policy: PolicySet, ledger: Ledger):
    """The impact class of the work `issue` names, as its row keeps it, else the default class."""
    row = ledger.get(f"board:{issue}") if issue else None
    return policy.classes.get(row.impact if row is not None and row.impact else policy.default_class)


def _for_review(ref: str, issue: str | None, sha: str | None, policy: PolicySet, ledger: Ledger,
                steps: tuple = ()) -> Check:
    """The pending check of a change that waits for a review: why it waits, and who else may pass it. It waits at the
    first of its review states `steps` (core.engine `through`, STK-3590) that has not passed it at its head, in order,
    and names that state's role, never the first reviewer: a push asks every state again from the first. It carries
    the request for that role when one can be asked: a role may give it, the change names its issue and its head is
    known, and the role has not asked for changes at that head."""
    who = [p for p in holders(policy, "go") if not policy.is_agent(p)]
    also = f"A go from {or_list(who)} passes it too." if who else "No person in people.yml holds go yet."
    kind = engine._kind(issue, ledger)
    steps = steps or policy.review_states(kind)
    keep = engine.kept(ledger.get(f"git:{ref}"), sha, "review", policy)
    passes, step, last = engine.through(issue, sha, steps, policy, ledger, keep) if issue and sha else \
        ([], steps[0], None)
    step = step or steps[-1]
    names = policy.reviewers_of(kind, step)
    title = f"Waits for a review from {or_list(list(names))}" if names else "Waits for a review"
    if not names:
        no_one = policy.no_reviewer if len(policy.review_states(kind)) == 1 else step.no_reviewer
        return Check("pending", title, f"Waits for a review. {no_one}\n{also}", why="review")
    if not issue:
        return Check("pending", title, f"Waits for a review on its issue, and this change names none.\n"
                     f"{no_issue('a `go`')}\n{also}", why="review")
    n = engine.over_rounds(issue, policy, ledger, step=step)
    if n is not None:                                   # past the cap: a person decides, nobody reviews again
        release = [p for p in holders(policy, "release") if not policy.is_agent(p)]
        title = f"Waits for a person after {n} rounds of changes"
        return Check("pending", title,
                     f"{title}. Your rules allow {step.rounds} before a person decides.\n"
                     f"A `release` from {or_list(release) if release else 'a person who holds it'} gives it another "
                     f"round. A go takes it over, and a `hold` stops it.\n{also}", why="rounds")
    if last is not None and last["word"] != "pass":     # the latest review of this change asked for changes
        return Check("pending", f"{last['name']} asked for changes",
                     f"{last['name']} asked for changes at {last['sha'][:7]}{engine.carried(last, sha)}. It waits for "
                     f"a new commit and a new review.\n{also}", why="changes")
    head = f" at {sha[:7]}" if sha else ""
    before = "".join(f"\n{r['name']} passed it at {r['sha'][:7]}{engine.carried(r, sha)}." for r in passes)
    later = step.state if step is not steps[0] else ""
    return Check("pending", title, f"{title}{head}.{before}\n{also}",
                 review=ReviewRequest(ref, issue, sha, names, later) if sha else None, why="review")


def _for_steward(check: Check, probe: Event, paths: list[str], issue: str | None, sha: str | None,
                 policy: PolicySet, ledger: Ledger) -> Check:
    """A check that waits for the owner's go on paths the Steward may decide (engine `steward_may`): it says the
    Steward's pass decides it too, and carries the request for the Steward, unless the Steward asked for changes at the
    head. Unchanged when the Steward may not decide it, or the change names no issue or has no known head."""
    s = policy.steward
    if s is None or not issue or not sha or engine.steward_may(probe, paths, None, policy, ledger) is not None:
        return check
    last = steward.passed(issue, sha, ledger, engine.kept(ledger.get(f"git:{probe.ref}"), sha, "review", policy))
    if last is not None and last["word"] != "pass":
        return replace(check, summary=f"{check.summary}\n{last['name']}, the Steward, asked for changes at "
                       f"{last['sha'][:7]}. It waits for a new commit and a new review, or the owner's go.")
    return replace(check, summary=f"{check.summary}\nThe Steward's pass at {sha[:7]} lets it merge too: every path is "
                   f"inside the scope of {s.agent}.", steward=steward.Request(probe.ref, issue, sha, s.agent),
                   why="steward")


def _head(ref: str, ledger: Ledger) -> str | None:
    row = ledger.get(f"git:{ref}")
    return row.data.get("head_sha") if row else None


def added(patch: str | None) -> str:
    """The lines a unified diff adds, without their `+`."""
    return "\n".join(line[1:] for line in (patch or "").splitlines() if line.startswith("+")
                     and not line.startswith("+++"))


def kept(patch: str | None) -> str:
    """The lines a unified diff shows of the base: the ones it removes and its context, without their mark."""
    return "\n".join(line[1:] for line in (patch or "").splitlines() if line[:1] in ("-", " ")
                     and not line.startswith("---"))


def added_credentials(files: list[dict], policy: PolicySet) -> list[str]:
    """The credential names the change's `files` add, each read in its own file (`policy.credentials`, sensitive.yml
    `keys`), less those its removed or context lines hold already: a name a change only moves is not added
    (STK-3249, mandately#207's GIT_CONFIG_KEY_)."""
    found: list[str] = []
    for f in files:
        found += policy.credentials(added(f.get("patch")), str(f.get("path") or ""))
    base = "\n".join(kept(f.get("patch")) for f in files)
    return [n for n in dict.fromkeys(found)
            if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", base)]


def _keys_outside(bounds: consent.Consent | None, files: list[dict] | None, policy: PolicySet) -> list[str]:
    """The credential names the change adds that its issue's `keys:` lines do not name; [] without a `keys:` line
    or without the files' patches."""
    if bounds is None or bounds.keys is None or not files:
        return []
    return bounds.keys_outside(added_credentials(files, policy))


def _owners_files(paths: list[str], files: list[dict] | None, policy: PolicySet, bounds: consent.Consent | None,
                  repo: str | None = None) -> list[tuple[str, tuple[str, str]]]:
    """[(path, (rule, why))] for each file that waits for the owner's go beside `go_paths`: generated output, a file
    over the blob limit or of a size the forge did not give, and, when the issue's consent has a `keys:` line, a file
    whose added lines the forge did not give, so its credential names cannot be read. A removed file holds nothing."""
    kept = [f for f in files or [] if f.get("status") != "removed"]
    live = [str(f.get("path")) for f in kept] if files is not None else list(paths)
    out = [(p, ("sensitive.generated", "generated output")) for p in policy.generated_paths(live, repo)]
    seen = {p for p, _ in out}
    for f in kept:
        p, size = str(f.get("path")), f.get("size")
        if p in seen:
            continue
        if policy.max_blob is not None and isinstance(size, int) and size > policy.max_blob:
            out.append((p, ("sensitive.max_blob_mb", f"{size / 1048576:.1f} MB, over the "
                                                     f"{policy.max_blob / 1048576:g} MB limit")))
        elif policy.max_blob is not None and f.get("size_unread"):
            out.append((p, ("sensitive.max_blob_mb", "its size could not be read")))
        elif bounds is not None and bounds.keys is not None and f.get("patch") is None \
                and (f.get("additions") or 0) > 0:
            out.append((p, ("sensitive.keys", "its added lines could not be read for credential names")))
    return out


def _keys(ref: str, issue: str, names: list[str], policy: PolicySet) -> Check:
    lines = [f"`keys: {n}`" for n in names]
    reply = "keys " + " ".join(f"+{n}" for n in names)
    more = len(names) - 1
    first = f"Outside {issue}'s consent: needs {lines[0]}" + \
        (f", and {more} more name{'s' if more > 1 else ''}." if more else ".")
    body = "\n".join(f"- {line}" for line in lines)
    return Check("failure", f"Outside {issue}'s consent",
                 f"{first}\nThis change adds {len(names)} credential name(s) that the consent on {issue} does not "
                 f"name. The lines it needs:\n{body}\nIt passes once the change no longer adds these names, or once a "
                 f"person who may release replies `{WIDEN}` or `{reply}` on {issue}, or posts the lines in a "
                 "`## Consent` block there. A `go` changes nothing here.",
                 _consent_ask(ref, issue, lines, reply, "consent.keys", policy),
                 once=_lines(lines), why="consent")


CONSENT_RULE = "consent.ask"    # the rule a consent ask is kept under on its row (core.watch), so the Inbox tags it Ask
WIDEN = "widen"                 # the one word that writes a consent ask's lines (core.engine `_take_widen`)


def _consent_ask(ref: str, issue: str, lines: list[str], reply: str, rule: str, policy: PolicySet) -> Ask:
    """The ask a change outside its issue's consent raises (STK-3313): to the people who may release, naming the
    change and the exact lines it misses. Its answer is one word, `widen` (STK-3326, the owner 2026-11-14: "the ask's
    reply is one word ... and the system writes the lines"; core.engine `_take_widen`). The one-line bounds reply
    (`reply`, core.consent `bounds_reply`, engine `_take_bounds`) and a `## Consent` block with the lines on the issue
    give them too, for a person who types them."""
    who = [p for p in holders(policy, "release") if not policy.is_agent(p)]
    many = len(lines) > 1
    return Ask(ref=ref, needs="release", who=who, word="consent",
               what=f"Merging {ref} needs {len(lines)} line{'s' if many else ''} that {issue}'s consent does "
                    f"not hold: {', '.join(lines)}.",
               why=f"Only a person who may release widens an issue's consent. The reply `{reply}`, or a `## Consent` "
                   f"block on {issue} with the {'lines' if many else 'line'}, does it too, and a `go` changes nothing "
                   f"here. ({rule})",
               options=[(WIDEN, f"{'the lines join' if many else 'the line joins'} the consent of {issue}'s request, "
                                f"as yours, and {ref} passes this part of its merge check"),
                        ("hold", f"{ref} stays as it is until someone says otherwise")],
               recommended=WIDEN,
               if_no_answer=f"{ref} stays failed until the change drops what the lines name, or the consent holds "
                            "them.")


def _lines(lines: list[str]) -> str:
    """What a consent ask is asked once for: the lines the change misses, whatever their order."""
    return "consent:" + "\n".join(sorted(lines))


def lines_of(check: Check) -> list[str]:
    """The consent lines a failed check's ask names (`kind: bound`, as a `## Consent` block holds them), [] for any
    other check: what the watch keeps on the ask's row, for a `widen` to write (core.watch `_check_asks`)."""
    if check.conclusion != "failure" or not (check.once or "").startswith("consent:"):
        return []
    return [ln.strip().strip("`") for ln in check.once.removeprefix("consent:").splitlines() if ln.strip()]


def _box_failed(want: minter.Want) -> Check:
    return Check("failure", "The box check failed",
                 f"The box check failed at {want.at}: its verdict is on {want.issue}.\nIt passes once a new commit, or "
                 "a new `recheck` value on the issue, passes the check. A `go` changes nothing here.", why="box")


def recorded(box: tuple[minter.Want, bool | None] | None, policy: PolicySet) -> tuple[str, float] | None:
    """The pot a box pass was paid from (core.spend `box_pot`, the read the Minter prices its runs by), when the check
    ran a record command: the prices.yml `box_checks` row that prices its command says `record: true`. Such a pass
    records what the next head replays, so it is a step toward that head, never the change's own check (STK-5667:
    STK-5663's first head held a README line, its `verify` ran `replay-record.sh`, and its pass merged #2036 with no
    recording, main still red). None for a FAIL, no verdict yet, a check no row prices (a replay pays nothing), or one
    whose row does not say it records: a priced check that calls a model provider is the change's own check, and its
    pass merges as any. The control plane had no answer:
    its only paid-check rule (tools/boxminter.py:3922 `paid`, STK-1798) carried a paid pass over a docs-only head, and
    recording in a change's own pull request (STK-4784) came after it retired."""
    return spend.box_pot(box[0].command, policy, record=True) if box is not None and box[1] is True else None


def _box_waits(want: minter.Want, check: Check, record: tuple[str, float] | None = None) -> Check:
    """A check that would pass waits for the box verdict; one that waits for a word says it waits for that too. One
    that waits for the look waits for the box first (`then`): the look is asked with the box's frames, so until the
    verdict nobody can ask it, and a `look` row woke builders who could not (STK-4933: the product's #1838 at 11:09
    and 11:41 on 2026-12-03, its box held by its issue's wait, its verdict at 11:53; #1867 at 09:34 and 10:04 on
    2026-12-04, its verdict at 10:55). A pass of a record run (`recorded`, from pot `record[0]`) waits the same way,
    for the check at the head that commits its recordings, and says so."""
    line = (f"Waits for the box check at a new head: the pass at {want.at} was a record run (prices.yml "
            f"`caps.{record[0]}.box_checks`); commit its recordings and put `verify` back, and it merges once the check "
            "passes at that head." if record else
            f"Waits for the box check at {want.at}: it merges once the check passes there.")
    if check.conclusion == "success" or check.why == "look":
        return Check("pending", "Waits for the box check", f"{line}\n{check.summary}", why="box",
                     then="look" if check.why == "look" else "")
    return replace(check, summary=f"{check.summary}\n{line}") if check.conclusion == "pending" else check


def _unboxed(check: Check, ref: str, policy: PolicySet) -> Check:
    """`check`, its summary saying that its issue's box check is not waited for: the change is in a repository no box
    readies (connections.yml `cloud.repos`, STK-4628). The control plane's gate held a box verdict only in the parent
    repository (gate/gatekeeper.py:2794 and :3361-3364 `boxed`, never a `ci-only` one)."""
    line = f"{boxes.unready_line(ref, policy.boxed or ())} It waits for no box check."
    return replace(check, summary=f"{check.summary}\n{line}" if check.summary else line)


def box_part(box: tuple[minter.Want, bool | None] | None, record: tuple[str, float] | None = None) -> dict:
    """The box check's part of a merge check at a head, as kept on the change's row (`Check.box`): `asked` False when
    the issue asks for no box check there; else what it asks (`verify`, `shots`, and its `parts` by name when it has
    more than its own) and its verdict there: `pass`, `fail`
    or None while none has come, the pot that paid a record run's pass (`record`, `recorded`), and the check's own key
    (`key`, core.minter `Want.key`: a new `verify`, `recheck` or part makes a new check at the same head, which
    core.reactions `_change_waits` wakes on anew). The control plane's gate judged a box part at each head
    (gate/gatekeeper.py:2680 `needs_box_verdict`); here the part is kept, so a merge says whether a check was asked."""
    if box is None:
        return {"asked": False}
    want, verdict = box
    return {"asked": True, "verify": want.verify, "shots": want.shots, **({"parts": want.names} if want.parts else {}),
            "verdict": {True: "pass", False: "fail"}.get(verdict), **({"record": record[0]} if record else {}),
            "key": want.key}


def _known_red(check: Check, known: list[tuple[str, str]]) -> Check:
    """`check`, its summary ending with the checks red on main that sensitive.yml lists as known red."""
    if not known:
        return check
    line = "Known red on main, holding nothing: " + ", ".join(f"{n} (until {issue})" for n, issue in known) + "."
    return replace(check, summary=f"{check.summary}\n{line}")


def _repo(ref: str, ledger: Ledger) -> str | None:
    """The repository of change `ref`: the part before `#`, else the one its row keeps."""
    if "#" in ref:
        return ref.rsplit("#", 1)[0]
    row = ledger.get(f"git:{ref}")
    return row.data.get("repo") if row else None


def _outside(ref: str, issue: str, repo: str, missed: list[str], policy: PolicySet) -> Check:
    lines = [f"`scope: {repo}:{p}`" for p in missed]
    reply = "scope " + " ".join(f"+{repo}:{p}" for p in missed)
    more = len(missed) - 1
    first = f"Outside {issue}'s consent: needs {lines[0]}" + \
        (f", and {more} more path{'s' if more > 1 else ''}." if more else ".")
    body = "\n".join(f"- {line}" for line in lines)
    return Check("failure", f"Outside {issue}'s consent",
                 f"{first}\n{len(missed)} path(s) of this change are outside the consent on {issue}. The lines it "
                 f"needs:\n{body}\nIt passes once the change leaves these paths, or once a person who may release "
                 f"replies `{WIDEN}` or `{reply}` on {issue}, or posts the lines in a `## Consent` block there. A "
                 "`go` changes nothing here.", _consent_ask(ref, issue, lines, reply, "consent.scope", policy),
                 once=_lines(lines), why="consent")


def _waits(needs: str, who: list[str], here: bool = False) -> str:
    """The pending check's first line: the word, and the people who can give it, within what the forge shows. `here`:
    the change names no issue, so the line says the word counts on the pull request (STK-3065)."""
    if not who:
        return f"Waits for {wanted(needs)}, which no person in people.yml holds yet."
    end = " on this pull request, which names no issue." if here else "."
    for shown in range(len(who), 0, -1):
        rest = len(who) - shown
        names = [*who[:shown], *([f"{rest} more"] if rest else [])]
        line = f"Waits for {wanted(needs)} from " + \
            (names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}") + end
        if len(line) <= SHOWN:
            break
    return line
