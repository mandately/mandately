# SPDX-License-Identifier: BUSL-1.1
"""The brief: one issue and a team's rules for it, as an agent or a session hears them (STK-2673, STK-2675).

`replay` reads an issue's history from the board into a ledger in memory, through the engine, so the brief says what
the watch would record: its state, its class and whose word it needs, whether it waits for a `release` or is on hold,
its consent, the asks agents raised on it, and a plan's paid step that is not approved yet (`spent`). `brief_text`
writes that as a few sentences, and `facts` gives what it tells as values. Three callers: `mand brief`, which Claude
Code's one hook runs after a compaction (cli/check.py), the `brief` tool of Mandately's MCP server (core.tools), and the
issue page's What an agent hears, over the watch's ledger (cli/issue.py `_hears`, STK-4496). It reminds; the merge
check on each pull request decides. The runner (runner/jobs.py) reads the same brief, with the issue's ancestors
(`read`) and the page's words from its own ledger, and refuses a job while `stops` names anything.

A word a person gave on the stack's page (core.words, UI12) is on the watch's ledger and never on the board. `page_words`
reads those back from that ledger as the comments they stand for, with the consent block and the confirmed draft each
carried (core.plans), so a replay that adds them hears a release or a confirmation given on the page (STK-3073). An
agent's run has no ledger, so the watch echoes each page word on the issue it was given on, and the replay reads the
echo as the word itself, under its own event id, once (core.echo `unfolded`, STK-4058).

What the watch decides for an issue from elsewhere, the replay reads from the board too (STK-3219), so the agents' tools,
whose runs never reach the watch's ledger, read a release as the watch does: the release by delegation, the Reviewer's
answer to the proposal the watch posted (core.delegation `replayed`); a release of the request, for its items (`read`
replays the lineage); a word said on the control issue for the issue or an ancestor (`said_for`, `release WX-2
WX-3`); and a word that names issues said on any other issue, which the board offers no way to find: the watch echoes it
on each issue it names, and the replay reads the echo as the watch's copy of the word (core.echo `replayed`, STK-3235).

The consent it tells is the one the merge check binds (STK-3854): the board gives every event its description as it is
now, so a block written after the start is taken off the replayed row (`dated`), and the consent the watch's ledger
recorded stands where there is one (`kept`).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable

from mandately.core import (asks, commands, consent, control, delegation, deputies, echo, engine, intake, phases,
                            plans, spend)
from mandately.core import roles as core_roles
from mandately.core.events import Actor, Event
from mandately.core.ledger import VIA, Row, SQLiteLedger, base_of
from mandately.core.policy import ALONE, REVIEW, ImpactClass, PolicySet

KEY = r"(?<![A-Za-z0-9])({prefix}-[0-9]+)(?![A-Za-z0-9])"


def issue_key(branch: str, prefix: str | None) -> str | None:
    """The issue a branch names: `wx-12-mirror` and `ann/WX-12` both name WX-12 when the board's prefix is WX."""
    rx = re.compile(KEY.format(prefix=re.escape(prefix) if prefix else "[A-Za-z][A-Za-z0-9]*"), re.I)
    m = rx.search(branch or "")
    return m.group(1).upper() if m else None


def replay(events: Iterable[Event], policy: PolicySet, register: list | None = None,
           control_issue: str | None = None, first: datetime | None = None) -> SQLiteLedger:
    """An issue's history (`Board.history`) recorded into a ledger in memory, agents' asks, its route (core.intake)
    and the plans of the roles in `register` (the default pack's when not given), the proposals the watch
    posted for a release by delegation (core.delegation `replayed`), the words the watch echoed from other issues
    (core.echo `replayed`), the words given on the stack's page that the watch echoed on their issue (core.echo
    `unfolded`), and, when it is the control issue `control_issue`, its lever words (core.control). `first`:
    when the filing check first ran on the watch's ledger (core.reactions `table_first`), so the replay holds back a
    filing as the watch does; without it, nothing filed before is held (core.intake `filing`, `before_rule`). Last, an
    ask whose own issue was closed or cancelled is answered as closed, as the watch's pass answers it
    (core.asks `closed_on_board`), as of the last event: STK-4147, `brief` listed a cancelled ask issue's ask as open."""
    from mandately.core import reactions            # it reads core.dispatch, which reads core.intake
    ledger = SQLiteLedger()
    if first is not None:
        reactions.table_first("filing", ledger, first)
    register = core_roles.pack() if register is None else register
    routes, last = intake.Result(), None
    for e in echo.unfolded(events, policy):
        last = e.at if last is None else max(last, e.at)
        e = deputies.stand_in(e, policy, ledger, record=False)
        t = engine.apply(e, policy, ledger, register)
        delegation.replayed(e, t, policy, ledger)
        delegation.spend_replayed(e, t, policy, ledger)
        echo.replayed(e, t, policy, ledger)
        asks.track(e, t, policy, ledger, own=True)
        intake.record(e, t, policy, ledger, routes, register)
        plans.track(e, t, policy, ledger, register, routes)
        plans.heard(e, t, policy, ledger, register)
        plans.mapped(e, t, policy, ledger, register)
        control.track(e, t, policy, ledger, register, control_issue)
    if last is not None:
        asks.closed_on_board(policy, ledger, last)
    return ledger


def page_words(key: str, ledger) -> list[Event]:
    """The words people gave on the stack's page on issue `key` that the watch's `ledger` recorded (`release`, `go`,
    `ship`, `hold`), each as the comment it stands for: the word, then the consent block and the confirmed values it
    carried, when the ledger kept them. Oldest first; none without a ledger or a row."""
    from mandately.core import words                # it reads asks and control, which read the engine
    row = ledger.get(f"board:{key}") if ledger is not None else None
    if row is None:
        return []
    blocks = {c.get("event"): c.get("text") for c in row.consent.get("comments") or []}
    done = plans.confirmed(row) or {}
    out: dict[str, Event] = {}
    for t in ledger.transitions(row.id):
        if t.data.get(VIA) != words.SAID_IN or not t.rule.startswith("command.") or t.actor_type != "person":
            continue
        eid = base_of(t)
        if eid in out:
            continue
        text = t.rule.split(".", 1)[1].replace("_", " ")
        if blocks.get(eid):
            text += f"\n\n## Consent\n{blocks[eid]}"
        if done.get("event") == eid:
            text += f"\n\n## {plans.CONFIRMED}\n" + "".join(f"{f}: {done[f]}\n" for f in plans.FIELDS if f in done)
        out[eid] = Event("board", "issue.comment", t.at, key, Actor(t.actor, t.actor, "person"),
                         {"text": text, "edited": False, "said_in": words.SAID_IN}, id=eid)
    return sorted(out.values(), key=lambda e: e.at)


def read(board, key: str, policy: PolicySet, register: list | None = None, depth: int = 10,
         ledger=None, control: str | None = None) -> tuple[Row | None, SQLiteLedger]:
    """(the issue's row, the ledger) with the histories of the issue and of its ancestors, up to `depth` levels,
    replayed together in time order, so a `release` or a `hold` on a parent counts as the watch counts it. Given the
    watch's `ledger`, the words people gave on the stack's page for each of those issues (`page_words`) are replayed
    with them; given the control issue `control` (connections.yml `control`), the words said there for any of them
    (`said_for`); and the histories of the issue's ask sub-issues (`ask_issues`), those the watch's `ledger` knows and
    those the board lists that the rules mark as one, so an ask posted on one, and its reply, count for the issue (a
    `release` there releases it, as the watch's ledger reads it: core.engine `_for`); and the consent of each of them
    as the merge check binds it: the description's block only when the board's history dates it before the start
    (`dated`), and, given the watch's `ledger`, the consent it recorded (`kept`). A word said for them on any other
    issue counts through the echo the watch posted on each issue it names (core.echo). The row is None when the board
    has no such issue."""
    events, seen, k = [], set(), key
    while k and k.upper() not in seen and len(seen) <= depth:
        seen.add(k.upper())
        got = list(board.history(k))
        events += [*got, *page_words(k.upper(), ledger)]
        k = next((str(e.data["parent"] or "") for e in reversed(got) if "parent" in e.data), None)   # "": removed
    for child in ask_issues(key, ledger, board, policy):
        events += list(board.history(child))
    bound: list[Event] = []
    events += said_for(board, control, seen, policy, bound)
    from mandately.core import reactions            # it reads core.dispatch, which reads core.intake
    first = reactions.table_first("filing", ledger) if ledger is not None else None
    replayed = replay(sorted(events, key=lambda e: e.at), policy, register, first=first)
    dated(seen, [*events, *bound], policy, replayed)
    kept(seen, ledger, replayed)
    return replayed.get(f"board:{key}"), replayed


def dated(keys: set[str], events: list[Event], policy: PolicySet, replayed: SQLiteLedger) -> None:
    """The description's block of each issue of `keys` taken off its row in `replayed` when the board's history cannot
    date it before the work started. Every event of the history carries the description as it is now, so the replay
    took the block at the filing; the watch took it only if the description held it at the release or start (core.engine
    `_take_consent`). When the description last changed (`described`, the Multica connection's) at or after the start,
    the block may have come later and binds nothing the session can know; an edit to other text loses a block that
    binds too, which the watch's ledger gives back (`kept`). A board that does not date its description is read as
    before. STK-3442's block, written by an agent 4 minutes after its release by delegation, bound nothing at the merge
    while the brief listed its five `scope:` lines (STK-3854). A block the watch's own release note binds stays: the
    note's digest (core.intake `BOUND_LINE`) is that of this block and the comments' blocks posted by then, so the
    edit was to other text. STK-4147: STK-3237's routing line, edited a week after its release, emptied its brief's
    consent though its block was byte for byte the one bound (sha256 `29803238ced1`). Every release says it: a
    person's on the board, the release by delegation (core.delegation, STK-4351) and a word given on the stack's page,
    in its echo, on its issue or on the control issue (core.echo, STK-4144)."""
    for k in keys:
        row = replayed.get(f"board:{k}")
        last = max((str(e.data["described"]) for e in events if e.ref.upper() == k and e.data.get("described")),
                   default=None)
        begun = engine.started_at(row.id, policy, replayed) if row is not None and last else None
        if begun is not None and datetime.fromisoformat(last.replace("Z", "+00:00")) >= begun \
                and not _bound(row, k, events, policy):
            row.consent.pop("description", None)
            replayed.put(row)


def _bound(row: Row, key: str, events: list[Event], policy: PolicySet) -> bool:
    """Is the description's block on `row` (issue `key`) one a release bound, as the watch's answer to that release
    says (core.intake `bound_text`): a comment by the account the watch posts as (a board member people.yml lists under
    `agents`, as core.delegation `posted` reads it), not edited, on the issue, or naming it on another (a page word's
    echo on the control issue, core.echo), whose digest is that of the block and the comments' blocks posted by
    then?"""
    block = row.consent.get("description")
    if not block:
        return False
    for e in events:
        if e.kind != "issue.comment" or e.data.get("edited") or e.actor.type != "person" \
                or not policy.is_agent(e.actor.id):
            continue
        given = [c.get("text") for c in row.consent.get("comments") or []
                 if c.get("text") and datetime.fromisoformat(c["at"]) <= e.at]
        for m in intake.BOUND_LINE.finditer(str(e.data.get("text") or "")):
            named = (m.group("key") or (e.ref if e.ref.upper() == key.upper() else "")).upper()
            if named == key.upper() and m.group("digest") == intake.digest([block, *given]):
                return True
    return False


def kept(keys: set[str], ledger, replayed: SQLiteLedger) -> None:
    """The consent the watch's `ledger` recorded on the issues `keys`, put on their rows in `replayed`, which the merge
    check reads (core.engine `consent_of`): its description's block, set or absent as the watch took it, and the blocks
    of comments and the bounds replies it holds (core.engine `_take_bounds`) that the replay lacks. A bounds reply
    answers the merge check's consent ask, which only the watch's ledger holds, and only the watch read the description
    as it stood at the start. Nothing without a ledger, or for an issue it does not hold."""
    for k in keys if ledger is not None else ():
        was, row = ledger.get(f"board:{k}"), replayed.get(f"board:{k}")
        if was is None or row is None:
            continue
        if "description" in was.consent:
            row.consent["description"] = was.consent["description"]
        else:
            row.consent.pop("description", None)
        for part in ("comments", "replies"):
            have = {c.get("event") for c in row.consent.get(part) or []}
            more = [c for c in was.consent.get(part) or [] if c.get("event") not in have]
            if more:
                row.consent.setdefault(part, []).extend(more)
        replayed.put(row)


def ask_issues(key: str, ledger, board=None, policy: PolicySet | None = None) -> list[str]:
    """The ask sub-issues of issue `key`: those the watch's `ledger` holds (core.asks `on_child`), oldest first, then
    those a `board` lists as its sub-issues (`children`) that the rules mark as an ask issue
    (`policy.is_ask`). An agent's run has no ledger: from the board alone, a word said on an ask sub-issue reaches its
    work there too (STK-3436: a `release` on STK-3434 and on STK-3445 closed their asks, and `brief` and `plan` still
    read STK-3432 as not released)."""
    rows = [] if ledger is None else sorted(
        (r for r in ledger.rows(kind="ask") if r.data.get("child") and r.refs
         and r.refs[0].upper() == f"board:{key}".upper()), key=lambda r: r.opened)
    kids = [c["key"] for c in board.children(key) if policy.is_ask(c)] if board is not None and policy is not None \
        else []
    return list(dict.fromkeys([*(str(r.data["child"]) for r in rows), *kids]))


def said_for(board, control: str | None, keys: set[str], policy: PolicySet,
             bound: list[Event] | None = None) -> list[Event]:
    """The comments on the control issue `control` whose word is said for one of the issues `keys` (`release WX-2 WX-3`,
    core.commands `targets`): replayed with their histories, the engine copies each word to the issues it names, as the
    watch does (core.engine `_for`), refused there when it was refused here; a word given on the page on the control
    issue, through its echo there (core.echo `unfolded`). None without a control issue, or when it is one of `keys`,
    whose history is replayed whole already. Into `bound`, the echoes there that say what a page word's `release`
    bound on one of `keys` (core.intake `BOUND_LINE` naming it), which `dated` reads and the replay does not."""
    if not control or control.upper() in keys:
        return []
    out = []
    for e in echo.unfolded(board.history(control), policy):
        cmd = commands.parse(str(e.data.get("text", "")), policy.words) if e.kind == "issue.comment" else None
        if cmd is not None and keys & {t.upper() for t in cmd.targets}:
            out.append(e)
        elif bound is not None and e.kind == "issue.comment" and keys & {
                str(m.group("key") or "").upper() for m in intake.BOUND_LINE.finditer(str(e.data.get("text") or ""))}:
            bound.append(e)
    return out


def waits(row: Row, policy: PolicySet, ledger) -> str | None:
    """The word the work on the issue waits for before it starts (`release`, its class's start word, or `take` for
    host-session work), or None when it may start: whether it may is core.intake `released`, the one reading dispatch,
    the Inbox and the plan tool use, so standing work and work that starts alone wait for no word whatever their
    class (STK-5599: a class C main-red issue was dispatched and its brief told the agent to wait). A row intake has
    not routed reads its class's start."""
    k = policy.classes[row.impact or policy.default_class]
    start = (row.data.get("route") or {}).get("start")
    if intake.released(row, policy, ledger) or start is None and (
            k.start == ALONE or engine.released(row.id, row.data.get("parent"), policy, ledger)):
        return None
    return "take" if start == "take" else k.start if k.start != ALONE else "release"


def stops(row: Row, policy: PolicySet, ledger) -> list[tuple[str, str]]:
    """What keeps work on the issue from starting now, as (the rule, a sentence): its class waits for a person's word
    nobody said, on it or on an ancestor whose release covers it, or a `hold` is the latest word on it or an ancestor:
    a send-back's (core.phases `again`) says the role that plans shapes it under it. Empty when it may start."""
    k = policy.classes[row.impact or policy.default_class]
    parent = row.data.get("parent")
    out = []
    start = (row.data.get("route") or {}).get("start")
    if (word := waits(row, policy, ledger)) is not None:
        out.append((policy.rule(f"classes.{k.key}.start"),
                    "It waits for the Reviewer to agree to its release, or a `release`, before work starts."
                    if start == "review" else       # the release by delegation (core.delegation)
                    "It waits for a host session to take it before work starts." if start == "take" else
                    f"It waits for a `{word}` before work starts."))
    t = engine.standing(list(dict.fromkeys([*engine.lineage(row.id, parent, ledger), *row.refs])), ledger, policy)
    if t is not None and t.data.get(engine.HELD_BY) == phases.AGAIN_HOLDER:     # a send-back's: held to be shaped
        held = ledger.get(t.row_id)
        back = (held.data.get("again") or {}) if held is not None else {}
        why = f" ({back['why']})" if back.get("why") else ""
        out.append(("command.hold", f"{t.row_id.removeprefix('board:')} is held while it is shaped again: it was sent "
                                    f"back to {str(back.get('phase') or 'shape').replace('_', ' ')}{why}. Only the role "
                                    "that plans changes it now, with the `plan` tool: its plan, and its matrix where its "
                                    "project lists an inventory. Nothing is built or dispatched."))
    elif t is not None:
        out.append(("command.hold", f"It is on hold: {t.actor} said `hold`. Wait for a later word before changing "
                                    "anything."))
    return out


def _rights(k: ImpactClass, steps: tuple = (), route: str | None = None) -> str:
    """The class's rights in words; `steps`, the review states its change passes (core.engine `review_steps`), named in
    order when there are more than one (STK-3590); `route`, how intake routed the work to start (core.intake `_start`):
    standing work and work that starts alone start without a person's release, whatever the class's start."""
    start = "it starts without a person's release" if k.start == ALONE or route in ("standing", "alone") else \
        f"it starts on a `{k.start}`"
    who = " and then ".join(f"the review in `{s.state}`" for s in steps) + " pass" if len(steps) > 1 else \
        "the Reviewer passes"
    merge = "its change merges without a person's go" if k.merge == ALONE else \
        f"its change merges once {who} its latest commit, or on a `go`" if k.merge == REVIEW else \
        f"its change merges on a `{k.merge}`"
    return f"{start}, and {merge}"


def bounds(key: str, row: Row, ledger, policy: PolicySet) -> str:
    """The issue's consent, as the session should hear it and the merge check reads it (core.engine `consent_of`): its
    description's block, the blocks posted since, each parent's under classes.yml `consent_with_parent`, and the
    `widen` and bounds replies on it and the rows above it."""
    c = engine.consent_of(row.id.removeprefix("board:"), policy, ledger) or consent.Consent()
    parts = [] if c.scope is None else ["scope: " + ", ".join(f"{r}:{p}" for r, p in c.scope)]
    if c.keys is not None:
        parts.append("keys: " + (", ".join(c.keys) or "none"))
    parts += [f"{kind}: {bound}" for kind, bound in c.other]
    if not parts:
        return f"{key} has no consent block, so your rules' classes and sensitive paths set the bounds."
    return "Its consent: " + "; ".join(parts) + "."


def asked(key: str, ledger) -> list[str]:
    """A sentence for each ask an agent raised on the issue: open, or answered with the reply."""
    out = []
    for r in asks.asked(key, ledger):
        what = r.data.get("what") or "a decision"
        if r.closed is None:
            out.append(f"An ask is open: {what} It waits for {', '.join(r.data.get('who') or []) or 'nobody'}.")
        else:
            out.append(f"{r.data.get('by')} replied `{r.data.get('word')}` to the ask: {what}")
    return out


def spent(key: str, ledger) -> list[str]:
    """A sentence for each paid step a plan on the issue names that is not approved (core.spend, STK-3343): the items
    that plan lists wait for it."""
    out = []
    for r in spend.steps(ledger):
        d = r.data
        if d.get("request") != key or r.state == "approved":
            continue
        money = spend._money(d["usd"], d.get("currency") or "")
        out.append(f"Its plan's paid step of {money} ({d['kind']}) for {d['what']} is not approved"
                   + (", and was declined: only a new plan starts its items." if r.closed is not None else
                      ": the items that plan lists wait until the Reviewer agrees to it inside its pot, or the owner "
                      "says `go`."))
    return out


def _go_path(entry: str) -> str:
    """A go path as a sentence names it: `api:alembic/*` is "alembic/* in api"; a bare one is itself."""
    m = consent.ENTRY.match(entry)
    return f"{m['path']} in {m['repo']}" if m else entry


def facts(key: str, row: Row, policy: PolicySet, ledger) -> dict:
    """The brief's facts, as the `brief` tool gives them beside its words (core.tools) and the issue page draws them
    (cli/issue.py): its state, its class and the word it waits for, a `hold` that stands, the consent as the merge
    check reads it (core.engine `consent_of`), the paths that always need the owner's go, the asks agents raised on
    it with their replies, and its plan's paid steps."""
    k = policy.classes[row.impact or policy.default_class]
    c = engine.consent_of(key, policy, ledger) or consent.Consent()
    return {"issue": key, "title": row.data.get("title"), "state": row.state, "class": k.key,
            "start": k.start, "merge": k.merge,
            "waits_for": waits(row, policy, ledger),
            "hold_by": engine.held(list(dict.fromkeys([*engine.lineage(row.id, row.data.get("parent"), ledger),
                                                       *row.refs])), ledger, policy),
            "consent": {"scope": None if c.scope is None else [f"{r}:{p}" for r, p in c.scope],
                        "keys": None if c.keys is None else list(c.keys),
                        "other": [f"{kind}: {b}" for kind, b in c.other]},
            "go_paths": list(policy.go_paths),
            "asks": [{"what": r.data.get("what"), "state": r.state, "reply": r.data.get("word"), "by": r.data.get("by")}
                     for r in asks.asked(key, ledger)],
            "spends": [{"pot": r.data.get("pot"), "kind": r.data["kind"], "usd": r.data["usd"], "what": r.data["what"],
                        "approved": r.state == "approved"} for r in spend.steps(ledger) if r.data.get("request") == key]}


def brief_text(key: str | None, prefix: str | None, row: Row | None, policy: PolicySet, ledger) -> str:
    like = f"like {prefix or 'WX'}-12-short-name"
    if key is None:
        return ("Mandately: this branch names no issue. Ask the person which issue this work is for, then work on a "
                f"branch with its key in the name, {like}. The merge check on the pull request decides the merge.")
    if row is None:
        return (f"Mandately: this branch names {key}, which your board does not have. Ask the person which issue this "
                f"work is for, then work on a branch with its key in the name, {like}.")
    title = row.data.get("title")
    k = policy.classes[row.impact or policy.default_class]
    lines = [f"Mandately: this session works on {key}" + (f" ({title})." if title else "."),
             f"On the board it is {row.state.replace('_', ' ')}.",
             f"It is class {k.key}, {k.name}: "
             f"{_rights(k, engine.review_steps(key, k, policy, ledger), (row.data.get('route') or {}).get('start'))}."]
    lines += [said for _, said in stops(row, policy, ledger)]
    lines.append(bounds(key, row, ledger, policy))
    if policy.go_paths:
        lines.append("These paths always need the owner's go: " + ", ".join(map(_go_path, policy.go_paths)) + ".")
    lines += asked(key, ledger)
    lines += spent(key, ledger)
    lines.append("Keep to these: the merge check on the pull request checks the change against them and decides the "
                 "merge.")
    return " ".join(lines)
