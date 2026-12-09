# SPDX-License-Identifier: BUSL-1.1
"""A person's Inbox, written as text on an issue of theirs (STK-3042 B46): `mand inbox --write`, which a team's
schedule runs every few minutes. people.yml `waiting` names each person's issue; without it nothing is written.

The text is the Inbox's (cli/inbox.py `data`, read as the stack's page reads it), in the tables a team's standup reads
from that issue: a header with four counts (Needs you, Problems, Coming to you, Waiting on others), then "Needs you",
each row its move (Answer, Host session, Release, Decide or Hand-work), the issue, its title, what to do, the issues it
holds and the day it waits since. Each issue is on it once and only while it is the person's now: what the control
plane's bucket() left off its Needs you is left off here too (standing work, an issue whose ask child is open, which is
listed as the ask, work after an open issue but for host-session work, parked work, and work that waits on someone else
or a day; core.needs_you `off_needs`, STK-3435), and a step or host-session work is a row here, never an assignment; then
"Problems" (a failed ship, a run that fails on the sign-in); then "Coming to you"; then, on the owner's issue,
"Cracks": the open work no rule will move (core.cracks, STK-3306), one row per issue with why and the day it has been
quiet since, oldest first, and "Nothing." when there is none. Waiting on others counts what settles on its own. Nothing
in it reads the clock but the days, so an unchanged Inbox gives the same text, and the issue is written only when the
text changed (a mark per person keeps the text's hash): a team's previous system's rule, ported. The board's
`set_description` (its `issues` capability) writes it, with its writes on. `mand inbox --write --dry-run` prints each
text and writes nothing.
The text's format, which a standup parses, is in docs/workspace-management/people-and-rights.md `waiting`.

How it shows them is the control plane's page (cp/steps/needs_you.py:610-689 at ec376dc5 `text`, STK-3326):
- every issue key the text names, in the Issue and Holds columns and in each section, is a link, as the board's own
  `link(key)` writes it (the Multica connection's); a board without one leaves the key as text (:646);
- Needs you goes move by move, in people.yml `waiting_order` (the control plane's NEEDS, :610, in the default pack),
  then what holds the most first (:663), then in the Inbox's own order (its class, then how long it waited);
- Holds lists the issues the row holds by key, by number, every one (:649-658; the control plane cut none): those the
  Inbox reads as waiting on it (core.needs_you `waiting_on`), and for a row that is an ask issue the work it asks
  about (:654-657, `_shown`);
- an ask on its own ask issue is listed once, as that issue, with its question as its title (:648); an ask issue is
  answered (:627, "Answer"), its title its question without the `<KEY> ask: ` that core.asks `title` gives it (:648);
  an ask with no issue of its own (one posted on the work, or on the stack's Inbox alone) is its work's row;
- Coming to you (:664-672, :685-688) holds, before the word, each release whose `release` would be refused, with what
  its block lacks (core.engine `consent_gaps` and `lacking`, the check the word meets), and the Inbox's `coming`:
  work whose wait is the person's from a start date to come, on that day, which the Inbox leaves off Needs you as the
  control plane's bucket() parked it (:431-432, :447) before it read its wait (:449; core.needs_you `off_needs`);
- the first line links what waits on others where people.yml `waiting_link` gives the page's address (:77, :678).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from mandately.adapters.base import WritesOff
from mandately.cli.common import _ledger, _out, _root, _rules
from mandately.cli import inbox
from mandately.cli.local import CliError
from mandately.core import asks, needs_you, writing
from mandately.core import control as core_control
from mandately.core import cracks as core_cracks
from mandately.core import dispatch
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet, Writes
from mandately.core.roles import Role
from mandately.core import reads as core_reads
from mandately.core import roles as core_roles

MARK = "waiting:"                       # a mark per person: the hash of the text last written
PROBLEMS = ("ship_failed", "signin")
HAND = {"step": "do the step", "stray": "it is yours: finish or close it"}
WHAT_IS_WRONG = {"ship_failed": "the deploy failed: roll back or forward",
                 "signin": "every agent run there fails until the sign-in works"}


def _cell(s: object, n: int = 60) -> str:
    s = str(s or "").replace("|", "\\|").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:(") + " …"


def _day(at: str | None, year: str) -> str:
    if not at:
        return ""
    t = datetime.fromisoformat(at)
    return f"{t:%b} {t.day}" + ("" if str(t.year) == year else f", {t.year}")


def _move(item: dict) -> tuple[str, str]:
    """The row's move (one of core.policy WAITING_MOVES) and what to do."""
    kind = item["kind"]
    if kind == "release":
        return "Release", "`release`" + (f", impact {item['klass']}" if item.get("klass") else "")
    if kind == "host":
        return "Host session", "start it"
    if kind == "decide":
        return "Decide", "your decision"
    if kind == "waits":
        return "Hand-work", str(item.get("sub") or "").removeprefix("It waits on you: ")
    if kind in HAND:
        return "Hand-work", HAND[kind]
    return "Answer", "answer the ask"


def _title(item: dict) -> str:
    """The row's title: an ask issue's without the `<KEY> ask: ` its title opens with (core.asks `title`)."""
    title = str(item.get("title") or item["text"])
    return title.removeprefix(asks.title(item["parent"], "")) if item["kind"] == "ask_issue" and item.get("parent") \
        else title


def _shown(item: dict) -> tuple[str, str, list[str]]:
    """(the issue a row names, its title, the issues it holds). An ask on its own ask issue (`child`) is that issue,
    with its question, holding the work it asks about (`about`), as the control plane's row for an ask child was
    (cp/steps/needs_you.py:648, :655); an ask issue holds that work beside what waits on it; any other row is its issue,
    with what waits on it (core.needs_you `waiting_on`)."""
    about = [item["about"]] if item.get("about") else []
    if item.get("child"):
        return str(item["child"]), str(item["text"]), about
    holds = list(dict.fromkeys([*about, *(item.get("holds") or ())]))
    return item["issue"], _title(item), sorted(holds, key=needs_you.by_number)


def _linker(link):
    """An issue key as the text writes it: the board's `link(key)`, else the key."""
    if not callable(link):
        return str

    def one(key: str) -> str:
        try:
            return str(link(key))
        except Exception:  # noqa: BLE001 - a board that cannot say where the issue is leaves its key
            return key
    return one


def text(found: dict, policy: PolicySet, cracks: list[core_cracks.Crack] | None = None, link=None) -> str:
    """The Inbox `found` (cli/inbox `data`) as the text the issue holds; with `cracks` (the owner's), its Cracks
    section too; with `link`, the board's `link(key)`, each issue key a link."""
    year, key = str(found.get("at") or "")[:4], _linker(link)
    order = {m: n for n, m in enumerate(policy.waiting_order)}
    needs = [i for i in found["now"] if i["kind"] not in PROBLEMS]
    needs.sort(key=lambda i: (order.get(_move(i)[0], len(order)), -len(_shown(i)[2])))    # stable: the Inbox's order
    problems = [i for i in found["now"] if i["kind"] in PROBLEMS]
    coming = sorted([("", i, "release would be refused: " + str(i["refused"])) for i in needs if i.get("refused")] +
                    [(i["coming"]["day"], i, i["coming"]["then"]) for i in found.get("coming") or ()],
                    key=lambda c: (c[0], _shown(c[1])[0]))
    head = lambda first, detail: [f"| {first} | Issue | Title | {detail} | Holds | Idle since |",     # noqa: E731
                                  "|---|---|---|---|---|---|"]

    def row(first: str, item: dict, detail: str, n: int = 60) -> str:
        issue, title, holds = _shown(item)
        return (f"| {first} | {key(issue)} | {_cell(title, 44)} | {_cell(detail, n)} | {', '.join(map(key, holds))} | "
                f"{_day(item.get('since'), year)} |")
    cracked = "" if cracks is None else f" · Cracks {len(cracks)}"
    others = f" What waits on others: [the dashboard]({policy.waiting_link})." if policy.waiting_link else ""
    out = [f"**Needs you {len(needs)}** · Problems {len(problems)}{cracked} · Coming to you {len(coming)} · Waiting on "
           f"others {len(found['settles'])}. Mandately rewrites this every few minutes; nothing to do on this issue "
           f"itself.{others}", "", f"## Needs you ({len(needs)}), what unblocks most first"]
    out += (head("Move", "What to do") + [row(*_move(i)[:1], i, _move(i)[1]) for i in needs]) if needs else ["Nothing."]
    if problems:
        out += ["", f"## Problems ({len(problems)}): stuck, and who fixes it"] + head("Problem",
                                                                                    "What is wrong, who fixes it")
        out += [row("Stuck", i, WHAT_IS_WRONG.get(i["kind"], "")) for i in problems]
    if coming:
        out += ["", f"## Coming to you ({len(coming)}), what becomes yours later"] + head("When", "Then")
        out += [row(_day(day, year), i, then) if day else row("Before `release`", i, then, 300)
                for day, i, then in coming]
    if cracks is not None:
        out += ["", f"## Cracks ({len(cracks)}), nobody will move these"]
        out += (["| Issue | Title | Why nobody moves it | Quiet since |", "|---|---|---|---|"] +
                [f"| {key(c.issue)} | {_cell(c.title, 44)} | {_cell(c.why, 160)} | "
                 f"{_day(c.since.isoformat(), year)} |" for c in cracks]) if cracks else ["Nothing."]
    return "\n".join(out) + "\n"


def texts(board, policy: PolicySet, ledger: Ledger, now: datetime, control_issue: str | None,
          register: list[Role] | None = None) -> list[tuple[str, str, str]]:
    """(person, their issue, its text) for each person people.yml `waiting` names; the owner's text with the cracks.
    `register`: the team's roles, which the cracks read; the board's agents are read once, when it can answer. Each
    issue key is the board's link to it (`link`)."""
    try:
        agents = dispatch.agents_of(board) if board is not None else None
    except Exception:  # noqa: BLE001 - an unread board leaves whether a role's agent is on it unread
        agents = None
    found = None
    out = []
    for person, issue in sorted(policy.waiting.items()):
        if person in policy.owner and found is None:
            found = core_cracks.find(policy, ledger, now, register, agents, control_issue)
        out.append((person, issue, text(inbox.data(policy, ledger, person=person, control_issue=control_issue, now=now),
                                        policy, found if person in policy.owner else None,
                                        board.link if board is not None else None)))
    return out


def write(board, policy: PolicySet, ledger: Ledger, now: datetime, control_issue: str | None,
          register: list[Role] | None = None, writes: Writes | None = None, adopt: bool = False) -> list[str]:
    """Write each person's Inbox on the issue people.yml `waiting` names, when its text changed: the issues written.
    It writes as the watch's pass writes a person's Inbox (core.writing `outside`, step `other`): connections.yml's
    `writes` (all five when not given, so the board's own decide), outside the watch week and the wait for `adopt`."""
    gate = writing.outside(policy, writes or Writes.every(True), core_control.levers(control_issue, ledger), ledger,
                           adopt, board)
    if not policy.waiting or not gate.may("other", "issues"):
        return []
    out, kept = [], ledger.marks(MARK)
    for person, issue, txt in texts(board, policy, ledger, now, control_issue, register):
        digest = hashlib.sha256(txt.encode()).hexdigest()
        if kept.get(f"{MARK}{person}") == digest:
            continue
        try:
            board.set_description(issue, txt)
        except (WritesOff, NotImplementedError):
            return out                          # writes are off: nothing is written
        ledger.set_mark(f"{MARK}{person}", digest)
        out.append(issue)
    return out


def options(verb, rules_opts) -> None:
    p = verb("inbox")
    p.add_argument("--write", action="store_true", required=True,
                   help="write each person's Inbox on their issue, when it changed")
    p.add_argument("--dry-run", action="store_true", help="print each person's text instead, and write nothing")
    rules_opts(p)


def cmd_inbox(args) -> int:
    from mandately.cli import local
    root = _root(args)
    policy, rules = _rules(args, root)
    if not policy.waiting:
        _out("people.yml names no `waiting` issue, so nothing is written.")
        return 0
    conns = local.load_connections(rules)
    if "board" not in conns:
        raise CliError("Your connections name no board, so there is no issue to write on.")
    board, _ = local.connect({"board": conns["board"]}, watch=True)     # as the watch's: its gate decides (`write`)
    ledger, _ = _ledger(args, root)
    register, now, control = core_roles.team_roles(rules), datetime.now(timezone.utc), conns["board"].get("control")
    led = core_reads.once(ledger)         # the cracks read as the watch's pass reads them: each lookup once
    try:
        if getattr(args, "dry_run", False):
            for person, issue, txt in texts(board, policy, led, now, control, register):
                _out(f"{issue}, {person}'s Inbox (not written):\n\n{txt}")
            return 0
        written = write(board, policy, led, now, control, register, local.board_writes(conns),
                        local.board_adopt(conns))
    finally:
        getattr(ledger.db, "close", lambda: None)()
    _out(f"Wrote the Inbox on {', '.join(written)}." if written else "Nothing changed, so nothing was written.")
    return 0


COMMANDS = {"inbox": cmd_inbox}
