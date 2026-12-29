# SPDX-License-Identifier: BUSL-1.1
"""An ask: what reaches a person when a verdict needs their word. Rare and complete, in one fixed shape:
what, the options with a recommendation, what happens with no answer, and the exact reply.

An ask reaches one person (`to`): the one people.yml `ask_to` names for its right (or `*`), when they may give the
word, else the owner, else the first who may; everyone who holds the right may still answer. Its row keeps both: `to`,
whose the ask is, which every reader that decides a person reads (`whom`: the Inbox, Needs you and its mark, a
reminder, a post again), and `who`, those it may go to, which says who may answer (`may_reply`, `_may`, core.words
`check`, core.deputies `judge`, and a `hold` that ends a late wait, core.timeouts `hold`). `ask_to` may name `filer`
for a right: the person who filed the root issue of the ask's lineage, or who released it when an agent filed it, or
before any person's release the one person who filed all of the work it cites (`filer`); or `answered`: the person who
answered the latest ask needing the same right on the same work (`answerer`); each only when they hold the right and,
where people.yml lists the role `asks`, that too (the control plane's tools/people.py `route` and `requester`). A right
may name a list of these and people, tried in order. Where it names `filer`, what else is about the work goes to the
same person (`for_work`, STK-5344): a host session's ask (core.reactions), the Inbox's host and Release rows
(core.needs_you, core.intake `waiting_release`) and a step filed with no person (core.tools). On a board that files
issues, with rules that mark an ask issue by metadata (`files`), it is posted on its own sub-issue of the work,
`<KEY> ask: <what>` (`title`), assigned to that person, marked as lifecycle.yml `asks.metadata` says and filed with its
`asks.extra` (`filed_with`) in the status `asks.status` names, its description naming them as the board does and saying
where to reply, with ONE comment in the shape and no mention (`on_child`, core.watch `_post`; the control plane's README
"Inbox = asks only", STK-190); when the board refuses that assignment for the login's rights (`refused`: an HTTP 403
for a deputy on STK-5294, STK-5303), it is filed unassigned, says so, and its comment mentions the person or wakes the
deputy (`unassigned`, on the row too). A word said there counts for the work (core.engine `_for`), and so does a
`## Consent` block a person who may release posts there (core.engine `_take_consent`). The watch posts the ask with
each issue key and change in its sentences a link where the board and the forge offer one (`linked`; `repeat` and the
row's `head` read the text before it); the board's own connection ends the post with lifecycle.yml `signature`, which
`from_tool` and `raised` read past. On work the person holds already, the ask is a
comment on it. An ask whose replies are words only its own issue reads (`own_replies`), one on an issue filed for the
ask alone (`on_issue`, or `alone` for a row that keeps its ask's issue), and any ask where no ask issue is filed, is a
comment on its issue mentioning that one person. Its sub-issue is never work (`is_issue`): nothing reads it as an open
sub-issue that holds its parent. Which asks reach a person this way is a rule (STK-3557, the owner 2026-11-15):
lifecycle.yml `asks.reach`, rows read by the selection rows' evaluator (core.selection `decide`: first match wins, the
last row catches all) over the facts this module supplies (`facts`). `inbox` posts it as above; `page` posts it nowhere
(`quiet`): it waits on the stack's Inbox (cli/inbox.py) and the person's Inbox text (cli/waiting.py). The facts are
`needs_<right>` (the ask's right, `needs` or `policy.right(needs)`), `expedite` (its work, or work above it, is of the
class expedite, or it is the expedite ask, `Ask.urgent`), `holds_work` (it is the ask of a hold that stops its work
now, `Ask.holds`: the hold's event, the latest hold word on its lineage, core.engine `held`'s reading),
`holds_approved_work` (that, and a person's `release` or `go` on its work or a row above it, or a person's `go` on an
open change of it, said while the hold stands; never an agent's word, a release by delegation or the Reviewer's
agree), `blocks_merge` (it names an open change that cannot merge until it is answered, `Ask.merges`: the merge check's
asks, a review past its rounds), `agent_ask` (an agent asked it, through the `ask` tool), `proposed` (its work was put
to the Reviewer for a release by delegation, core.delegation, and so was not released by it), `deputy` (the person it
goes to has a deputy that holds it on the board, core.deputies `routed`: its word on it can count, so a row can send
it there, where core.watch `_deliver` gives it to the deputy; never an ask of a role or one on an issue filed for it
alone) and `waited_<n>h` (it has been open n hours). The old `asks.quiet: [r, ...]` reads as the rows `{when: [needs_r, not expedite], then: page}`
before them (`rows`). An ask kept on the page is read again each pass (`on_page`, core.watch `_reread`): once a row
says `inbox`, it is posted then, once, and its row says so (`reached`); one in the inbox never goes back. How it was
delivered stays on its row (`Posted`: `to`, `child`, `quiet`, the row that kept it on the page, `reach`, and the
board account of the person's deputy it went to, `deputy`, core.deputies `routed`, STK-4985), and its sub-issue is one
of its refs. An equal ask open for the same person, the same first line, posts
nothing (`repeat`): it waits unposted until that one closes; an incident's re-ask, which takes the place of the open
one (`replaces`), is none. The merge check's ask for a change's word, asked again on a new diff, goes on the ask issue
its last asking filed (`Ask.again_on`, `again`; core.watch `_check_asks`): reopened, given back to the person, one
more comment, and one more row. An open ask whose work issue closed or was cancelled after
it was raised closes as `moved` (`closed_with_work`), and core.inboxes closes its sub-issue with it, as it does once the
ask is answered.

On the ledger an ask is a row of kind `ask` (`board:<issue>/asks/<the event that raised it>`), refs its issue, opened
when it is posted (`ask.opened`) and closed by the first reply that answers it (`ask.<word>`): the role's word (a
team's own word for it included, `expedite` for `release`), `hold`, or `go` where the ask asks for a `go` or offers
one (`takes_go`: a `go` on a release or a ship ask answers nothing, STK-3557), said on the issue or on its ask issue
(core.engine `_for` records it on both) as a command after the work started waiting, by a person who holds the role. `hold`
closes it as held, any other answer as answered; the row keeps the word, who said it and when, and from STK-2764 on
the reply the ask recommended (`recommended`), so a report can tell a word given unchanged (core.outcomes); from STK-2971 on
the ask as it was asked (`shape`: what, why, the replies with what each does, what happens with no answer), which the
stack's Inbox shows (cli/inbox.py); from STK-3326 on the word it asks for (`asks_for`: `Ask.word`, else `word(needs)`)
and its option words (`offers`), which the reply rules read (`_go`, `_takes_own`, `_why`). An ask the board did
not take (a refused post, or no member to notify) waits as `unposted` (`ask.unposted`) with its text, and each later
pass tries it again: it moves to `open` once posted, or closes as `withdrawn` (`ask.withdrawn`) when the word came or
the work closed first. An ask about something that changed before anyone answered (a key rotated before its ask
was answered: evidence.rotation) closes as `moved` (`ask.moved`), or `withdrawn` if it was never posted (`moot`). Every
transition is Mandately's own bookkeeping (a bot's), so the person's word counts once, where they said it.

An ask with replies of its own (`own_replies`: the quiet period's `project` or `debt`, core.shift) heads `decide`,
keeps those replies on its row (`data.replies`), and closes only on one of them, said as a word its issue reads
(`control.<reply>`, core.control) by a person who holds the role: `ask.<reply>`, with who said it and when. `go` and
`hold` leave it open, and it holds back no ask for the role's own word.

A timeout ask (core.timeouts) is the same row, marked with the wait and round it is for (`data.timeout`), and has its
own endings: the work leaving the state (`moved`, `ask.moved`), the wait's next round asking in its place (`repeated`,
`ask.repeated`), or a `hold`. `waiting` and `unposted` leave it out.

An agent's ask (STK-2675) is the same row too, marked with who raised it (`data.asked_by`). The agent posts it on its
issue through Mandately's `ask` tool (core.tools), in the same shape, refused unless it is clear (`problems`), and the
tool alone ends it with the line `TOOL_MARK`. The tool posts nothing while an equal ask of the agent's is open on its
issue; one a person answered (closed with `by`), asked again, opens its question with that answer (`answered_before`:
who, the reply and when, as the shipper's re-ask does), found by `asking` whole, never parsed, so core.health
`_asked_again` passes by it (STK-5712). `track` knows the ask by that line, whoever's login posted it: a daemon
agent's, or a person's in a session they started by hand; Mandately's own asks never carry it, so they are never tracked
twice. It opens the row when the comment is recorded, and closes it on the first reply that answers it, the control
plane's rule (cp/intake.py:173-175, STK-3436): a `release`, `go` or `ship` ask on its word (`took`: one of its replies,
the word alone, or a team's own word for it, `expedite` for `release`), a `decide` or `test` ask on any reply, one of
its replies or the person's own words (a `## Consent` block); `hold` closes either as held (`ask.hold`), any other
answer as answered (`ask.answered`). The row keeps the reply it took (`took`, None for own words), the reply's line
(`text`), who said it and when. A question back (`_asks_back`), a `/note` or an edited comment answers nothing, and a
reply in an ask's thread (the board's `reply_to`) answers that ask alone. It counts from a person it asks, or anyone
else who holds its kind's right (`ANSWERS`, `may_reply`), the owner always among them. It asks the people whose work it
is, when they hold that right (`whose`), one of them as above (`to`). On a board that files ask issues the tool posts it
on the ask's own sub-issue, with the line `For <KEY>.` (`FOR_LINE`) naming the work, so `track` opens the row on the
work with the sub-issue among its refs; a reply there closes it (a `## Consent` block in it binds the work, core.engine
`_take_consent`), and the watch wakes the agent on its work (`woken`); a sub-issue the board would not assign is
filed unassigned and named so on the row (`unassigned`, read from the sub-issue's own row),
since a comment on the sub-issue starts no run of the agent that holds the work, as it does for an answer given on the
stack's page, which the board never sees; the wake names the person as the board does. Its words are its own, so
`waiting` leaves it out. An ask the rows keep on the page (lifecycle.yml `asks.reach`, read with the board's replay
as its ledger), the tool opens on the watch's ledger quiet and posts nowhere, as the watch does (core.tools `_ask`).
The merge check's own look for host-session work (core.gate `_host_look`, core.watch `_check_asks`) keeps its replies
and the mark `LOOK` on its row, and `track` answers it as it answers an agent's look (`_replied`).

An agent may ask a role instead of a person, where lifecycle.yml `asks.roles` names it (the control plane's ask
`to: conductor`, cp/asks.py:29): the tool posts it on the issue through the board's `wake`, which starts that role's
agent's run, with the line `To <Role>.` (`TO_LINE`). It is agent work: asked of nobody (`who` is empty), so no person's
Inbox shows it and no work waits on it (core.selection `row_wait`); a person's reply answers nothing. It closes, as
answered, on that agent's next comment on its issue (`agent`), any other agent's run starting there, the asker's or
another worker's (`re-dispatched`), or a new plan naming its work (`re-planned`, `replanned`): cp/intake.py:1767-1801
and :2238-2251. A comment one of Mandately's tools posted under the agent's login (`TOOLS_MARKS`: an ask, a plan, a
matrix, a draft) is the tool's, never the agent's answer: a plan closes it as `re-planned` (STK-5303). An answering
comment that takes one of the ask's replies is that ask's word alone: no other reader of the pass takes it as a command
(`relayed`, STK-5274).

What a reply does beside answering is the control plane's one rule for a comment on an ask's issue (cp/intake.py:
1550-1752), in lifecycle.yml `asks` rows. An ask whose own issue a person closes or cancels on the board is answered as
closed, by whoever the board says closed it, moving nothing and waking nobody (`closed_on_board`, `closed_days`). On an
ask for a `go` that offers `go` (`_go`), a word `no_words` lists declines it (`held`, outcome `declined`,
`ask.declined`); a release ask is also answered by `appetite` or `class` (`also`). A reply that takes one of the ask's
own option words (`_takes_own`: `done` or `keep` on an ask for `done`) is left to what reads that word. A reply on an
ask's own issue (`own_issue`) that answers nothing (a question back, a near miss, no `go`, none of its replies), or
comes within `tell.late_days` after the answer, is kept once on its row (`data.heard`, `ask.reply`) and tells the agent
that asked, or for Mandately's own ask the agent of `tell.role`, once, on the work (`untold`, `tell_text`, core.watch
`_tell`), unless `tell.quiet` names it. A time limit's ask (core.timeouts) keeps its own rules. A host session's
(core.reactions' `host.blocks` row) is answered by `go` or `hold`; with lifecycle.yml `hosts.dismiss` on, any other
reply closes it as dismissed and wakes nobody (`_dismissed`), and a `go` writes `hosts.go_metadata` on its item
(`mark_go`): the control plane's host ask (cp/intake.py:1578-1582, :2558-2560).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from mandately.adapters.base import NotAllowed, PartlyFiled, WritesOff, offers
from mandately.core import commands, deputies, engine, plans, selection, steps
from mandately.core.engine import Verdict
from mandately.core.events import Actor, Event
from mandately.core.ledger import BASE, Ledger, Row, Transition, base_of, carried, given_in
from mandately.core.policy import ANSWERED as ANSWERER, CATCH_ALL, FILER, NEEDS_FACT, WAITED_FACT, PolicySet
from mandately.core.reads import mine, peek

ASKER = Actor("mandately", "Mandately", "bot")
TOOL_MARK = "Asked through Mandately's `ask` tool."   # the last line of an ask the `ask` tool posts, and only of those
LOOK = "look"   # the mark of the merge check's own look (core.gate `_host_look`), and of an ask of Mandately's own in a
#                 replay of the board (`track` with `own`): its replies are read as an agent's


@dataclass(frozen=True)
class Ask:
    ref: str                    # the unit it is about
    needs: str                  # the role whose word it waits for
    who: list[str]              # the people who hold that role
    what: str                   # one sentence: what is asked
    why: str                    # the verdict's reason and rule
    options: list[tuple[str, str]]     # (reply, what it does)
    recommended: str            # one of the replies
    if_no_answer: str           # what happens when nobody answers
    move: tuple[str, str] | None = None     # (what on the board answers it besides a word, what it does), offered first
    none_because: str | None = None     # an agent's ask that recommends no reply: why (`recommended` is then "none")
    details: str | None = None          # an agent's ask: anything else, after the shape
    tool: bool = False                  # posted by the `ask` tool: the text ends with TOOL_MARK
    word: str | None = None             # the word it asks for when that is not `needs` (the owner's `go`, STK-2756)
    own_replies: bool = False           # its options are words its issue reads (core.control), not `needs`, `go` or
    #                                     `hold`: it heads `decide` and closes on one of them alone
    urgent: bool = False                # the ask selection.yml's `expedite_ask` rows decided (core.delegation
    #                                     `expedite`): the fact `expedite` (lifecycle.yml `asks.reach`)
    on_issue: bool = False              # its issue was filed for this ask alone (a budget's, a stay's; a key's is
    #                                     known by its row, `alone`): asked on it, never on a sub-issue of it
    about: str | None = None            # an agent's ask posted on its own sub-issue: the work it is about (`FOR_LINE`)
    replaces: str | None = None         # the open ask row it takes the place of (an incident's re-ask): no `repeat`
    to_role: str | None = None          # an agent's ask to a role lifecycle.yml `asks.roles` names (`TO_LINE`): agent
    #                                     work, asked of that role's agent and never of a person
    again_on: str | None = None         # the ask issue an earlier asking of the same word filed: asked again on it
    #                                     (`again`), the merge check's ask on a new diff (core.watch `_check_asks`)
    holds: str | None = None            # the hold it is the ask of: that hold's event on its work (core.appetite),
    #                                     the fact `holds_work` while it stands
    merges: str | None = None           # the change (`owner/repo#N`) that cannot merge until it is answered (the
    #                                     merge check's asks, core.watch `_check_asks`): the fact `blocks_merge`
    same: bool = False                  # a look that asks that nothing changed (`SAME_LINE`, a `test` ask alone): the
    #                                     look kit compares its frames with the frames before (core.look_kit, STK-4844)

    @property
    def replies(self) -> list[str]:
        return [r for r, _ in self.options]

    def text(self) -> str:
        shown = ([(self.move[0], *self.move)] if self.move else []) + [(f"`{r}`", r, d) for r, d in self.options]
        opts = "\n".join(f"- {s}: {d}" + (" (recommended)" if r == self.recommended else "") for s, r, d in shown)
        none = f"\nRecommended: none ({self.none_because})" if self.none_because else ""
        # a fenced block starts a line of its own, or Markdown reads its commands as sentences (STK-4183)
        gap = "\n" if self.details and FENCE.match(self.details) else ""
        details = f"\n\nDetails: {gap}{self.details}" if self.details else ""
        head = "decide" if self.own_replies else self.word or self.needs
        return (f"ASK ({head}): {self.what}\n{self.why}\n\nOptions:\n{opts}{none}\n\n"
                f"If no answer: {self.if_no_answer}\nReply: "
                + " or ".join(s for s, r, _ in sorted(shown, key=lambda o: o[1] != self.recommended)) + "."
                + (f"\n\n{SAME_LINE}" if self.same else "") + details + (f"\n\nTo {self.to_role}." if self.to_role else "")
                + (f"\n\nFor {self.about}." if self.about else "")
                + (f"\n\n{TOOL_MARK}" if self.tool else ""))


@dataclass(frozen=True)
class Posted:
    """How an ask was delivered, as the watch's poster returns it in place of a bare comment id (core.watch `_post`)."""
    comment: str | None                 # the ask's comment
    child: str | None = None            # the sub-issue it was posted on ("WX-31"); None: on the work issue itself
    to: str | None = None               # the one person it was given to
    quiet: bool = False                 # posted nowhere: the rows keep it on the page (`reach`)
    why: str | None = None              # what kept it there: the deciding row (`note`)
    deputy: str | None = None           # the board account of the person's deputy it went to (core.deputies `routed`)
    unassigned: bool = False            # its sub-issue is nobody's: the board refused the assignment (`refused`)


ASKS_RIGHT = "asks"     # the people.yml role a `filer` must hold too, where the team lists it (the control plane's `asks`)


def to(policy: PolicySet, needs: str | None, who: list[str], filer: str | None = None,
       answered: str | None = None) -> str | None:
    """The one person of `who` (those an ask may go to, never an agent) an ask for `needs` goes to: the first person
    people.yml `ask_to` names for its right, else for `*`, who is among `who`, each key's values tried in order; else
    the owner; else the first of `who`. A value `filer` names the argument `filer` (`filer` below) and `answered` the
    argument `answered` (`answerer`), each None where the caller knows no issue, and each only when they hold the
    ask's right and, where people.yml lists the role `asks`, that too; else the next value decides. None when `who` is
    empty."""
    people = [p for p in who if not policy.is_agent(p)]
    right = policy.right(ANSWERS.get(needs or "", needs)) if needs else None
    given = {FILER: filer, ANSWERER: answered}

    def one(value: str) -> str | None:
        if value not in given:
            return value
        p = given[value]
        may = p is not None and policy.has_role(p, right) and (
            ASKS_RIGHT not in policy.roles or policy.has_role(p, ASKS_RIGHT))
        return p if may else None

    named = (one(v) for k in (right, needs, "*") if k for v in policy.ask_to.get(k, ()))
    return next((p for p in named if p in people), None) \
        or next((p for p in policy.owner if p in people), None) or (people[0] if people else None)


def person_for(policy: PolicySet, needs: str | None, who: list[str], ref: str | None,
               ledger: Ledger | None) -> str | None:
    """The one person an ask for `needs` about issue `ref` goes to (`to`), with the root issue's filer (`filer`) and
    who answered the last such ask on it (`answerer`) read from the ledger."""
    return to(policy, needs, who, filer(ref, policy, ledger), answerer(ref, needs, policy, ledger))


def filer(ref: str | None, policy: PolicySet, ledger: Ledger | None, cites: bool = True) -> str | None:
    """The person who filed the root issue of `ref`'s lineage: the `creator` of its topmost row the ledger holds
    (core.engine `lineage`, as `whose` walks it), as people.yml names them. When an agent filed it, the person whose
    `release` released it: the root's first release or start, as core.engine `started_at` reads it, when that is a
    person's `release` (a deputy's counts as its person's, core.deputies records it so); with none, the one person who
    filed all of the work it cites (`_cited`, unless `cites` is False); else None (released by delegation or started otherwise, or citing no
    one person's work), so the owner is asked as before. None when the ledger does not say. Ported from
    the control plane's tools/people.py `requester` (:146), which walked the board's `parent_issue_id` to the root
    instead; it had no answer for an agent-filed root (STK-5012, K14: STK-4157, filed by the Conductor from a person's
    `release`, had its look asked of the owner)."""
    row = ledger.get(f"board:{ref}") if ledger is not None and ref else None
    if row is None:
        return None
    top = ledger.get(engine.lineage(row.id, row.data.get("parent"), ledger)[-1])
    creator = top.data.get("creator") if top is not None else None
    who = policy.person(str(creator)) if creator else None
    if who is None or not policy.is_agent(who):
        return who
    at = engine.started_at(top.id, policy, ledger)
    by = next((t for t in engine.history(top.id, ledger) if t.at == at and t.rule == "command.release"
               and t.verdict == "proceed" and engine._person(t, policy)), None) if at is not None else None
    return policy.person(by.actor) if by is not None else _cited(top, policy, ledger) if cites else None


def _cited(top: Row, policy: PolicySet, ledger: Ledger) -> str | None:
    """The one person who filed all of the work the agent-filed root `top` cites (`cites` on its row, the keys of its
    first line, core.twins `heard`): each cited issue's own filer (`filer`, its cites not followed again); None when
    they are several, or any has none. New: the control plane had no answer for an agent's follow-up (STK-5344:
    STK-5293, filed by the Conductor from STK-5214 and STK-5216, an issue a person filed and the Conductor's item under
    it, had its asks put to the owner)."""
    who = {filer(k, policy, ledger, cites=False) for k in top.data.get("cites") or ()}
    return who.pop() if len(who) == 1 else None


def for_work(policy: PolicySet, needs: str | None, ref: str | None, ledger: Ledger | None,
             who: list[str] | None = None) -> str | None:
    """The one person an ask for `needs` about issue `ref` goes to (`person_for`), of `who` (else the people who hold
    its right), where people.yml `ask_to` names `filer` for that right or `*`: so an Inbox row, a host session's ask
    and a step with no person go to the work's person as its asks do (STK-5344). None where it names no `filer`, so the
    caller keeps its own rule (the owner's ask, a row for each holder) and such a team sees no change."""
    right = policy.right(ANSWERS.get(needs or "", needs)) if needs else None
    named = any(FILER in policy.ask_to.get(k, ()) for k in (right, needs, "*") if k)
    return person_for(policy, needs, holders(policy, needs) if who is None else who, ref, ledger) if named else None


def answerer(ref: str | None, needs: str | None, policy: PolicySet, ledger: Ledger | None) -> str | None:
    """The person who answered the latest ask about issue `ref` needing the same right as `needs` (people.yml `ask_to`
    value `answered`): a re-look goes to who answered the first look. None with no such ask answered by a person.
    New: the control plane had no answer for a re-look (STK-5012, K14: in STK-4065 to STK-4070, the first look went to
    the person who filed the work and the re-look, after their `changes`, to the owner)."""
    if ledger is None or not ref or not needs:
        return None
    right, rid = policy.right(ANSWERS.get(needs, needs)), f"board:{ref}".upper()
    done = [r for r in ledger.rows(kind="ask") if r.state == "answered" and r.data.get("by")
            and rid in (x.upper() for x in r.refs)
            and policy.right(ANSWERS.get(str(r.data.get("needs") or ""), r.data.get("needs"))) == right]
    last = max(done, key=lambda r: (r.closed or r.updated, r.id), default=None)
    who = policy.person(str(last.data["by"])) if last is not None else None
    return None if who is None or policy.is_agent(who) else who


# --- which asks reach a person: lifecycle.yml `asks.reach` (STK-3557) ------------------------------------------------
OLD = "old"                     # the mark of a row the old `asks.quiet` reads as (`rows`)
OLD_NOTE = "lifecycle.yml asks.quiet"
OLD_WHY = "`{right}` asks wait on the stack's Inbox"
EXPEDITE = "expedite"           # the class of work (core.selection CLASSES) whose asks the fact `expedite` reads
REACHED = "ask.reached"         # an ask the rows kept on the page, posted once a row said `inbox`


def old_rows(quiet) -> list[dict]:
    """The rows the old lifecycle.yml `asks.quiet: [r, ...]` reads as: an ask for each right r, unless it is
    expedite, waits on the page, as `quiet` kept it before the rows (STK-3354)."""
    return [{"when": [f"{NEEDS_FACT}{r}", f"{selection.NOT}{EXPEDITE}"], "then": "page",
             "why": OLD_WHY.format(right=r), OLD: True} for r in quiet]


def rows(policy: PolicySet) -> list[dict]:
    """The rows that say whether an ask reaches its person: the old `asks.quiet`'s first, then lifecycle.yml
    `asks.reach` (the default pack's one row without it), and a row that posts every ask when none catches all."""
    out = old_rows(policy.ask_quiet) + [dict(r) for r in policy.ask_reach]
    return out if out and not out[-1]["when"] else out + [dict(CATCH_ALL)]


def note(row: dict) -> str:
    """The deciding row as an ask's reason names it: `lifecycle.yml asks.reach: <why>`, or for the old key's
    `lifecycle.yml asks.quiet`."""
    return OLD_NOTE if row.get(OLD) else f"lifecycle.yml asks.reach: {row['why']}"


def facts(policy: PolicySet, ask: Ask, ledger: Ledger | None = None, names=(), now: datetime | None = None,
          since: datetime | None = None) -> selection.Facts:
    """The facts `names` of `ask` the rows read (module docstring), each read once and only when a row needs it: from
    the ask itself, and with `ledger` from its work's row, the rows above it (core.engine `lineage`) and its open
    changes. `since`: when it was opened, so it has waited until `now`; a new ask has waited 0 hours."""
    work = ledger.get(f"board:{ask.ref}") if ledger is not None and ask.ref else None
    up = engine.lineage(work.id, work.data.get("parent"), ledger) if work is not None else []
    rights = {ask.needs, policy.right(ask.needs)} - {None}
    kept: dict[str, object] = {}

    def standing() -> Transition | bool | None:
        """The hold the ask is for, while it is the latest hold word on its work and the rows above it (True with no
        work row to read: the raiser's word); else None."""
        if "hold" not in kept:
            last = engine.standing(up, ledger, policy) if ask.holds else None
            kept["hold"] = (bool(ask.holds) or None) if work is None else \
                last if last is not None and last.event == ask.holds else None
        return kept["hold"]

    def approved() -> bool:
        if not standing() or work is None:
            return False
        mine = set(up)
        changes = [r.id for r in ledger.rows(kind="land", open_only=True) if r.closed is None
                   and (mine & set(r.refs) or f"board:{r.data.get('issue')}" in mine)]
        return any(t.verdict == "proceed" and engine._person(t, policy)
                   and (t.rule == "command.go" or rid in mine and t.rule == "command.release")
                   for rid in [*up, *changes] for t in engine.history(rid, ledger))

    def blocks() -> bool:
        if not ask.merges:
            return False
        change = ledger.get(f"git:{ask.merges}") if ledger is not None else None
        return ledger is None or change is not None and change.closed is None

    def waited(hours: int) -> bool:
        age = now - since if now is not None and since is not None else timedelta(0)
        return age >= timedelta(hours=hours)

    fixed = {
        # its class: a word's metadata, or the admission's (selection.yml `class`, such as a red main's fix, STK-3765)
        EXPEDITE: lambda: ask.urgent or any(EXPEDITE in ((r.data.get("metadata") or {}).get(selection.CLASS_KEY),
                                                         (r.data.get("admission") or {}).get("class"))
                                            for r in (ledger.get(rid) for rid in up) if r is not None),
        "holds_work": lambda: bool(standing()),
        "holds_approved_work": approved,
        "blocks_merge": blocks,
        "agent_ask": lambda: ask.tool,
        "proposed": lambda: work is not None and any(t.rule == selection.PROPOSED_HERE
                                                     for t in engine.history(work.id, ledger)),
        # the person it goes to (`to`, as the watch's `_deliver` picks them) has a deputy that holds it on the board
        # (core.deputies `routed`); never an ask of a role, nor one on an issue filed for it alone (a budget's, a key's)
        "deputy": lambda: not (ask.to_role or ask.on_issue) and deputies.routed(
            policy, ledger, person_for(policy, ask.needs, list(ask.who), ask.ref, ledger), ask.needs,
            work.impact if work is not None else None, ask.ref) is not None,
    }
    fns = {}
    for name in names:
        m = WAITED_FACT.match(name)
        fns[name] = fixed.get(name) or (
            (lambda n=int(m.group(1)): waited(n)) if m else
            (lambda r=name[len(NEEDS_FACT):]: r in rights) if name.startswith(NEEDS_FACT) else (lambda: False))
    return selection.Facts(fns)


def reach(policy: PolicySet, ask: Ask, ledger: Ledger | None = None, now: datetime | None = None,
          since: datetime | None = None) -> tuple[str, dict]:
    """(`inbox` or `page`, the deciding row) for `ask`: the first of `rows` whose facts all hold (core.selection
    `decide`). `since`: when it was opened, for an ask read again (core.watch `_reread`)."""
    table = rows(policy)
    names = {selection.term(t)[0] for r in table for t in r["when"]}
    got, row, _ = selection.decide(table, facts(policy, ask, ledger, names, now, since))
    return str(got), row


def quiet(policy: PolicySet, ask: Ask, ledger: Ledger | None = None, now: datetime | None = None,
          since: datetime | None = None) -> bool:
    """Does `ask` stay off the board: the rows keep it on the page (`reach`)?"""
    return reach(policy, ask, ledger, now, since)[0] == "page"


def on_page(ledger: Ledger) -> list[Row]:
    """The open asks the rows kept on the page, posted nowhere, that a pass reads again (core.watch `_reread`); never
    one asked of a role, which no person is asked."""
    return [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "open" and r.data.get("quiet")
            and not r.data.get("to_role")]


def reached(row: Row, posted: Posted, why: str, at: datetime, ledger: Ledger) -> None:
    """Record that the ask `row`, kept on the page, was posted at `at` as `posted` once a row said `inbox` (`why`, its
    `note`): its row is quiet no more, keeps the row that posted it, and gets one transition naming it."""
    row.data.pop("quiet", None)
    row.data["reach"] = why
    row.updated = max(row.updated, at)
    _delivered(row, posted)
    ledger.put(row)
    replies = row.data.get("replies") if not row.data.get("asked_by") else None
    ledger.record(Transition(row.id, at, row.state, ASKER.id, ASKER.type, from_state=row.state,
                             event=f"{row.data['event']}#reached", verdict="record", rule=REACHED,
                             reason=f"{_asked(row, wanted(row.data['needs'], replies))[:-1]} now ({why})."))


TITLE_MAX = 200                 # an ask issue's title is cut to this many characters


def title(ref: str, what: str) -> str:
    """An ask issue's title: `<KEY> ask: <what>`, as the control plane titled its ask children."""
    line = f"{ref} ask: {' '.join(what.split())}"
    return line if len(line) <= TITLE_MAX else line[:TITLE_MAX - 3].rstrip() + "..."


def marks(policy: PolicySet) -> dict[str, str]:
    """The metadata an ask issue is filed with, so the engine reads a word on it as one (lifecycle.yml
    `asks.metadata`; a `*` value is written `ask`). Empty when the rules mark no ask issue: then no ask is filed as
    one (`files`)."""
    md = policy.ask_metadata
    return {k: "ask" if v == "*" else str(v[0] if isinstance(v, list) else v) for k, v in md.items()}


def _text(v) -> str:
    """A rule's value as board metadata text: a YAML `false` is `false`, as the control plane wrote it."""
    return str(v).lower() if isinstance(v, bool) else str(v)


def filed_with(policy: PolicySet, person: str) -> dict[str, str]:
    """All the metadata an ask issue is filed with: `marks`, and lifecycle.yml `asks.extra` (`{person}` is `person`, who
    it waits on, as people.yml names them). Its wait mark is written by the one writer of a wait (core.waits `text`,
    STK-6056): the ask issue waits on its own answer, `answered: <person>`, which ends when it is answered or closed."""
    from mandately.core import waits            # it reads core.checks, which reads this module
    on = waits._marks(policy)["waits_on"]
    return {**marks(policy), **{k: waits.text(waits.Ref("answered", "", w)) if k == on else w for k, v in
                                policy.ask_extra.items() for w in [_text(v).replace("{person}", person)]}}


def files(board, policy: PolicySet) -> bool:
    """Does an ask go on its own sub-issue: the board files issues and the rules mark an ask issue by metadata, so a
    word said on it counts for the work (core.engine `_for`)?"""
    return offers(board, "issues") and bool(policy.ask_metadata)


def issue_for(board, kept: dict, key: str, title: str, text: str, failed: list[str], what: str) -> str | None:
    """The issue of its own an ask goes on (core.spend's, core.projects' and evidence.rotation's), kept as `kept[key]`:
    filed once, and never again once it exists, metadata the board did not take included (PartlyFiled). None when the
    board files no issue, or refused it this pass: tried again on the next. What the board did not take goes into
    `failed` as "<what>: <why>"."""
    if not kept.get(key):
        try:
            kept[key] = board.file_issue(title, text)
        except PartlyFiled as err:              # the issue exists: keep its key, never file it again
            kept[key] = err.key
            failed.append(f"{what}: {err}")
        except NotImplementedError:
            return None
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            failed.append(f"{what}: {err}")
            return None
    return kept[key]


def on_child(board, policy: PolicySet, ref: str, person: str, board_id: str, what: str, text: str,
             wake: bool = False) -> Posted:
    """Ask `person` (`board_id`, the board's id for them) on the ask's own sub-issue of `ref`: file it (`title`,
    `filed_with`, in the status lifecycle.yml `asks.status` names, else the board's own), assigned to them, and post
    `text` as its one comment, mentioning nobody. Its description names the person by the name the board gives them and
    says where to reply, as the control plane's did ("Waits on: <who>. The ask on STK-N; reply here"). Once the
    sub-issue is filed it is never filed again: a comment the board refused leaves `comment` None, and the assignment
    still reaches them. With `wake` (`board_id` is a person's deputy, an agent: `_comment`), the comment wakes it.
    When the board refuses the assignment for the login's rights (`refused`), it files the same sub-issue unassigned,
    its description says so, and the comment mentions them or wakes their deputy (`unassigned`): STK-5303, the `ask`
    tool on STK-5294 got HTTP 403 for a deputy twice on 9 December 2026 and asked nobody. Raises any other refusal of
    the board's `file_issue` before it filed one."""
    name = next((a.name for a in board.people() if a.id == board_id and a.name), person)
    about = f"Waits on: {name}. The ask on {ref} is the comment below: reply here or on {ref}."
    with_ = {"metadata": filed_with(policy, person), "parent": ref,
             **({"status": policy.ask_status} if policy.ask_status else {})}
    unassigned = False
    try:
        try:
            child = board.file_issue(title(ref, what), linked(about, board.link), assignee=board_id, **with_)
        except Exception as err:
            if not refused(err):
                raise
            unassigned = True                   # filed anyway: the comment below names them
            child = board.file_issue(title(ref, what), linked(f"{about} {UNASSIGNED}", board.link), **with_)
    except PartlyFiled as err:                  # the issue exists: its key must not be lost
        child = err.key
    return Posted(_comment(board, child, board_id, text, wake, unassigned), child, person, unassigned=unassigned)


UNASSIGNED = "The board did not let Mandately assign it to them, so the comment below mentions them."


def refused(err: Exception) -> bool:
    """Did the board refuse a write for the rights of the login that made it: NotAllowed, or an HTTP 403 that is no
    rate limit (an adapter's error with `status` and `limited`, adapters/http.py `HttpError`)? Read here, so no adapter
    changes for it."""
    return isinstance(err, NotAllowed) or getattr(err, "status", None) == 403 and not getattr(err, "limited", False)


def _comment(board, issue: str, board_id: str, text: str, wake: bool, unassigned: bool = False) -> str | None:
    """The ask's one comment on its own issue. For a person's deputy (`wake`) that is an agent on the board, it is the
    board's `wake`, mentioning the deputy alone, as a board starts no agent's run on an issue filed in the ask status:
    core.starts expects the run (`heard`), and retries the wake once none started. Else a plain comment, mentioning
    nobody, or only them on an issue that is nobody's (`unassigned`). None when the board refused it: the issue is filed
    or reopened and given to them, so the ask reaches them, and it is never filed twice."""
    try:
        agent = wake and offers(board, "runs") and any(a.id == board_id and a.type == "agent" for a in board.people())
        return board.wake(issue, board_id, text) if agent else \
            board.comment(issue, text, mention=[board_id]) if unassigned else board.comment(issue, text)
    except (WritesOff, NotImplementedError):
        raise
    except Exception:  # noqa: BLE001 - filed and assigned: it reaches them
        return None


def again(board, policy: PolicySet, child: str, person: str, board_id: str, text: str, wake: bool = False) -> Posted:
    """Ask `person` (`board_id`, the board's id for them) again on the ask issue `child` an earlier asking of the same
    word filed: the board's `reopen` moves it out of done or cancelled into the status lifecycle.yml `asks.status`
    names (else the board's own first open one) and gives it to them again, then `text` is one more comment on it,
    mentioning nobody. The control plane's `open_child` for a child its ask names (cp/asks.py:221-222 and :242-243)
    and its gate's `ask_target`, one ask child per pull request reopened (gate/gatekeeper.py:455-463). A comment the
    board refused leaves `comment` None, as `on_child` does, and `wake` wakes a deputy as there. Raises what the
    board's `reopen` raises: nothing is posted, and the next pass tries again. When the board refuses to give it to
    them for the login's rights (`refused`), it opens it as it is (`move_issue`) and the comment mentions them or wakes
    their deputy, as `on_child` does."""
    try:
        board.reopen(child, board_id, status=policy.ask_status or None)
    except Exception as err:
        if not refused(err):
            raise
        board.move_issue(child, policy.ask_status or next(s["key"] for s in board.statuses() if s["category"] == "todo"))
        return Posted(_comment(board, child, board_id, text, wake, True), child, person, unassigned=True)
    return Posted(_comment(board, child, board_id, text, wake), child, person)


# What an ask's sentences name: an issue key as a board writes it, and a change as `owner/repo#N`. Never part of a path
# or a longer word, and never where a key already is code (backticks) or a link (markdown, or a bare address).
KEY = re.compile(r"(?<![\w./#@-])[A-Z][A-Z0-9]*-[0-9]+(?![\w-])")
CHANGE = re.compile(r"(?<![\w./-])[A-Za-z0-9][\w.-]*/[\w.-]+#[0-9]+(?![\w-])")
UNLINKED = re.compile(r"`[^`\n]*`|\[[^\]\n]*\]\([^)\n]*\)|https?://\S+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")       # a fenced block's opening or closing line, as CommonMark reads it
BARE_LINES = re.compile(r"^(?:Reply: |For [A-Za-z][A-Za-z0-9]*-[0-9]+\.$)")


def linked(text: str, link=None, change=None) -> str:
    """`text` with each issue key and change in its sentences a link, as the board's `link(key)` and the forge's
    `link(ref)` write one (a connection with none, or one that does not know the key, leaves it as text). Never inside
    backticks, a fenced block (the commands a person pastes: STK-4183's `gh pr create` got a title of links), an existing
    link or an address, and never in the `Reply:` line, the `For <KEY>.` line or the tool's own last line, which parsers
    read (`REPLY_LINE`, `FOR_LINE`, `TOOL_MARK`). The first line keeps its `ASK (<kind>): ` and still reads as `HEAD`;
    `repeat` compares the head as the row stored it, before this."""
    if not callable(link) and not callable(change):
        return text

    def turn(part: str) -> str:
        if callable(change):
            part = CHANGE.sub(lambda m: str(change(m.group(0))), part)
        if callable(link):
            part = KEY.sub(lambda m: str(link(m.group(0))), part)
        return part

    def line(raw: str) -> str:
        if BARE_LINES.match(raw) or raw.strip() == TOOL_MARK:
            return raw
        out, at = [], 0
        for m in UNLINKED.finditer(raw):
            out.append(turn(raw[at:m.start()]) + m.group(0))
            at = m.end()
        return "".join(out) + turn(raw[at:])
    out, fence = [], ""
    for raw in text.split("\n"):
        m = FENCE.match(raw)
        if fence:                               # inside a fenced block, its closing line included: as written
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not raw[m.end():].strip():
                fence = ""
            out.append(raw)
        elif m and not (m.group(1)[0] == "`" and "`" in raw[m.end():]):
            fence = m.group(1)
            out.append(raw)
        else:
            out.append(line(raw))
    return "\n".join(out)


ALONE = ("rotation",)           # the row kinds that file an issue for their ask alone, its key kept as `data.ask.issue`


def alone(ref: str, ledger: Ledger) -> bool:
    """Was issue `ref` filed for an ask alone, by a row that keeps its key as `data.ask.issue` (`ALONE`: a key's
    rotation, evidence.rotation)? Its ask is asked on it, never on a sub-issue of it, as `on_issue` says for the asks
    the core files an issue for."""
    key = ref.upper()
    return any(str((r.data.get("ask") or {}).get("issue") or "").upper() == key
               for kind in ALONE for r in ledger.rows(kind=kind))


def is_issue(row: Row, policy: PolicySet | None = None) -> bool:
    """Is the board row an ask's own issue: core.intake routed it `ask`, or the rules' ask marks find it? It is never
    work: no reader counts it as its parent's open sub-issue, a moving child or a build."""
    return (row.data.get("route") or {}).get("kind") == "ask" or (policy is not None and policy.is_ask(row.data))


def repeat(person: str, text: str, ledger: Ledger, replaces: str | None = None) -> Row | None:
    """An open ask posted to `person` whose first line is the first line of `text`: a second one posts nothing. The
    ask a new one takes the place of (`replaces`, an incident's re-ask, which closes it as `repeated`) is none."""
    head = text.strip().split("\n", 1)[0]
    for r in ledger.rows(kind="ask", open_only=True):
        if r.closed is None and r.state == "open" and r.data.get("to") == person and not r.data.get("quiet") \
                and str(r.data.get("head") or "") == head and r.id != replaces:
            return r
    return None


def for_verdict(ref: str, v: Verdict, holders: list[str], action: str) -> Ask | None:
    """The ask a verdict raises, or None when it needs nobody. `action` names what waits, in a few words
    ("start WX-12", "merge api#41")."""
    if v.verdict != "ask" or not v.needs:
        return None
    return Ask(ref=ref, needs=v.needs, who=holders, what=f"{action} waits for {wanted(v.needs)}.",
               why=f"{v.reason} ({v.rule})",
               options=[(word(v.needs), f"{action} goes ahead"),
                        ("hold", "it stays where it is until someone says otherwise")],
               recommended=word(v.needs), if_no_answer="it waits; nothing goes ahead without the word.",
               word=word(v.needs) if word(v.needs) != v.needs else None)


def word(needs: str) -> str:
    """The word a person answers `needs` with. `owner` is a right, not a word: the owner answers it with `go` (a path
    that always needs the owner's go asked for `owner`, a reply no command reads, STK-2756)."""
    return "go" if needs == "owner" else needs


def counted(option) -> dict | None:
    """An option that takes a number (`appetite <n>`: the person chooses n) as a page offers it: {word, does}, `does`
    its sentence up to its example, with `{n}` where the number goes ("WX-16 gets {n} more agent runs to build from now
    and goes on."); None for any other option. The Inbox and the issue page both read it here, so their Allow says the
    same (cli/inbox.py `_replies`, core/issues.py `_ask`)."""
    reply, does = str(option[0]), str(option[1])
    if not reply.endswith("<n>"):
        return None
    does = does.split(", such as", 1)[0].replace(" n more", " {n} more")
    return {"word": reply.split()[0], "does": does[:1].upper() + does[1:] + "."}


def wanted(needs: str, replies: list[str] | None = None) -> str:
    """What waits for `needs`, as a person reads it: "a `go`", or "the owner's `go`"; with `replies` of its own,
    "`project` or `debt`"."""
    if replies:
        return " or ".join(f"`{r}`" for r in replies)
    return "the owner's `go`" if needs == "owner" else f"a `{needs}`"


def board_ids(board, policy: PolicySet, people: list[str]) -> list[str]:
    """The board's ids for those of `people` (as people.yml names them) who are members of the board, so the board
    can notify them: the member's id when people.yml names them by an alias, else the name itself. Raises when the
    member list cannot be read."""
    ids = {policy.person(a.id): a.id for a in board.people() if a.type == "person"}
    return [ids[p] for p in people if p in ids]


def holders(policy: PolicySet, needs: str) -> list[str]:
    """Who may give the word `needs`: the owner and the people the role names (only the owner for `owner`), as
    core.policy `holders` reads it."""
    return sorted(policy.holders(needs))


# --- an ask on the ledger --------------------------------------------------------------------------------------------
def row_id(ref: str, event: Event) -> str:
    return f"board:{ref}/asks/{event.id}"


def waiting(ref: str, ledger: Ledger) -> list[Row]:
    """The asks on issue `ref` that nobody has answered yet, posted or still to post; not a timeout's or an agent's."""
    return [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and f"board:{ref}" in r.refs
            and not r.data.get("timeout") and not r.data.get("asked_by")]


def unposted(ledger: Ledger) -> list[Row]:
    """The asks the board did not take on an earlier pass, still to post; not a timeout's."""
    return [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "unposted"
            and not r.data.get("timeout")]


def opened(ask: Ask, event: Event, rule: str, comment: str | None, at: datetime, ledger: Ledger,
           data: dict | None = None) -> Row:
    """Record the ask posted at `at` as comment `comment`, raised by `event` under `rule`; `data`, more for its row."""
    row = _row(ask, event, rule, "open", at, ledger, data)
    _delivered(row, comment)
    ledger.put(row)
    ledger.record(Transition(row.id, at, "open", ASKER.id, ASKER.type, event=f"{event.id}#ask", verdict="record",
                             rule="ask.opened",
                             reason=_asked(row, wanted(ask.needs, ask.replies if ask.own_replies else None))))
    return row


def _delivered(row: Row, comment) -> None:
    """Keep on `row` how its ask was delivered: a bare comment id (a poster that predates `Posted`), or a `Posted`,
    whose sub-issue joins the row's refs."""
    if not isinstance(comment, Posted):
        row.data["comment"] = comment
        return
    row.data.update({"comment": comment.comment, "to": comment.to, "child": comment.child})
    if comment.deputy:
        row.data["deputy"] = comment.deputy     # the ledger lists the asks a deputy held (core.deputies `went_to`)
    if comment.unassigned:
        row.data["unassigned"] = True           # its sub-issue is nobody's: the comment named them
    if comment.quiet:
        row.data["quiet"] = True
        row.data["reach"] = comment.why or OLD_NOTE
    if comment.child and f"board:{comment.child}" not in row.refs:
        row.refs = [*row.refs, f"board:{comment.child}"]


def _asked(row: Row, what: str) -> str:
    """The `ask.opened` reason: whom it asked, and where."""
    if row.data.get("quiet"):
        return (f"Waits for {what} from {', '.join(row.data.get('who') or []) or 'nobody'} on the stack's Inbox, not "
                f"posted on the board ({row.data.get('reach') or OLD_NOTE}).")
    if row.data.get("to"):
        where = f" on {row.data['child']}" if row.data.get("child") else ""
        nobody = ", filed unassigned as the board refused the assignment" if row.data.get("unassigned") else ""
        return f"Asked {row.data['to']} for {what}{where}{nobody}."
    return f"Asked {', '.join(row.data.get('who') or []) or 'nobody'} for {what}."


NOT_POSTED = "not_posted"       # an unposted ask's row: why the board did not take it, in the board's words


def not_posted(why: str) -> str:
    """Why the board did not take an ask, as its row keeps it: the first line, at most 300 characters."""
    line = str(why).strip().split("\n", 1)[0].strip()
    return line if len(line) <= 300 else f"{line[:297]}..."


def turned_away(ask: Ask, event: Event, rule: str, why: str, at: datetime, ledger: Ledger,
                data: dict | None = None) -> Row:
    """Record the ask the board did not take at `at`, with its text, so a later pass posts it, and why, in the board's
    words (`why`, as `not_posted` keeps it), on its row (NOT_POSTED) and in its record, which the Doctor's wake for
    `unposted_asks` names (core.health `_unposted`). Until STK-5570 both kept the words before its first colon alone,
    "the board refused it", and STK-6238's three asks could not say the board had found no member for a deputy."""
    row = _row(ask, event, rule, "unposted", at, ledger, data)
    row.data["text"], row.data[NOT_POSTED] = ask.text(), not_posted(why)
    ledger.put(row)
    ledger.record(Transition(row.id, at, "unposted", ASKER.id, ASKER.type, event=f"{event.id}#ask",
                             verdict="record", rule="ask.unposted",
                             reason=f"Not posted: {row.data[NOT_POSTED].rstrip('.')}. The next pass tries again."))
    return row


def still_unposted(row: Row, why: str, ledger: Ledger) -> None:
    """A later pass did not post the unposted ask `row` either, for `why`: its row keeps the board's newest words,
    written only when they changed, with no record of its own."""
    if row.data.get(NOT_POSTED) != (said := not_posted(why)):
        row.data[NOT_POSTED] = said
        ledger.put(row)


def posted(row: Row, comment: str | None, at: datetime, ledger: Ledger) -> None:
    """Record the unposted ask `row` posted at `at` as comment `comment`."""
    row.state, row.updated = "open", at
    _delivered(row, comment)
    ledger.put(row)
    ledger.record(Transition(row.id, at, "open", ASKER.id, ASKER.type, from_state="unposted",
                             event=f"{row.data['event']}#ask", verdict="record", rule="ask.opened",
                             reason=_asked(row, wanted(row.data['needs'], row.data.get('replies')))))


def withdrawn(row: Row, why: str, at: datetime, event: str, ledger: Ledger) -> None:
    """Close the unposted ask `row` at `at`: nobody needs asking any more (`why`, a sentence), as `event` showed. Its
    record has an id of its own, `event` and `#withdrawn`, with `event` as its `base` (ledger `made_from`), so the
    chain's check reads it as recorded: under `event` itself with no data, a word's own id read as given on the stack's
    page (a bare `ui:<id>`, core.migrations `fill`), and the check refused it (STK-5810: ten such records)."""
    row.state, row.closed, row.outcome, row.updated = "withdrawn", at, "withdrawn", max(row.updated, at)
    ledger.put(row)
    ledger.record(Transition(row.id, at, "withdrawn", ASKER.id, ASKER.type, from_state="unposted",
                             event=f"{event}#withdrawn", data={BASE: event}, verdict="record", rule="ask.withdrawn",
                             reason=f"Not posted: {why}"))


def post(ask: Ask, event: Event, rule: str, at: datetime, poster, ledger: Ledger,
         data: dict | None = None) -> tuple[Row | None, str | None]:
    """Post `ask`, raised by `event` under `rule`, through `poster(ref, text, who, ask)` (the watch's, which returns
    (how it was delivered, a `Posted`, None) or (None, why it was not posted)), and open it on the ledger, or keep it
    there unposted for the watch's next pass; `data` is more for its row (the merge check's: the change it is about).
    Returns (its row, why it was not posted); (None, None) when the board does not write."""
    try:
        comment, why = poster(ask.ref, ask.text(), ask.who, ask)
    except NotImplementedError:
        return None, None
    if why is None:
        return opened(ask, event, rule, comment, at, ledger, data), None
    return turned_away(ask, event, rule, why, at, ledger, data), why


def tried(ask: Ask, event: Event, rule: str, at: datetime, poster, ledger: Ledger, failed: list[str],
          data: dict | None = None) -> Row | None:
    """`post`, with why the board did not take it in `failed`, as "<ref>: <why>": its row, posted or kept unposted;
    None when the board does not write."""
    made, why = post(ask, event, rule, at, poster, ledger, data)
    if why is not None:
        failed.append(f"{ask.ref}: {why}")
    return made


def moot(row: Row, why: str, at: datetime, event: str, ledger: Ledger) -> None:
    """Close the ask `row` at `at`, posted or not: what it asked about changed first (`why`, a sentence), as `event`
    showed. A posted one closes as `moved`, an unposted one as `withdrawn`."""
    if row.state == "unposted":
        withdrawn(row, why, at, event, ledger)
        return
    frm = row.state
    row.state, row.closed, row.outcome, row.updated = "moved", at, "moved", max(row.updated, at)
    ledger.put(row)
    ledger.record(Transition(row.id, at, "moved", ASKER.id, ASKER.type, from_state=frm, event=event,
                             verdict="record", rule="ask.moved", reason=why))


def answered_by(row: Row, by: Transition, why: str, at: datetime, ledger: Ledger) -> None:
    """Close the ask `row` at `at` as answered by the word `by`, said on another issue, once the work that word started
    did what the ask asks for (core.shipper `_shipped_asks`: a train shipped what it asks a `ship` for), with `why`,
    one sentence, as its reason. The row keeps the word, who said it and when, as `answered` keeps a reply; an
    unposted one is withdrawn (`moot`). A helper beside the reply rules: none of them reads it."""
    if row.state == "unposted":
        withdrawn(row, why, at, by.event, ledger)
        return
    word, frm = by.rule.split(".", 1)[1], row.state
    row.state, row.closed, row.outcome, row.updated = "answered", at, word, max(row.updated, at)
    row.data.update({"word": word, "by": by.actor, "said_at": by.at.isoformat(), "reply": by.event,
                     "reply_base": base_of(by)})
    ledger.put(row)
    ledger.record(Transition(row.id, at, "answered", ASKER.id, ASKER.type, from_state=frm, event=by.event,
                             data=carried(by), verdict="record", rule=f"ask.{word}", reason=why))


def closed_with_work(ledger: Ledger) -> list[Row]:
    """Close each open ask, posted or not, whose work issue (its first ref) closed or was cancelled after it was
    raised (`moot`): the control plane's "an ask closes when its issue closes". An ask raised about work closed already
    (a `ship` said on a done request) stays. The asks it closed."""
    out = []
    for r in list(ledger.rows(kind="ask", open_only=True)):
        work = ledger.get(r.refs[0]) if r.closed is None and r.refs else None
        if work is not None and work.closed is not None and work.closed >= r.opened:
            moot(r, "the work closed first." if r.state == "unposted" else
                 f"{r.refs[0].removeprefix('board:')} closed or was cancelled first.", max(work.closed, r.updated),
                 f"{r.id}#closed", ledger)
            out.append(r)
    return out


def from_row(row: Row) -> Ask:
    """An ask rebuilt from its row, as a poster delivers it again and the rows read it: its issue, right, people, its
    shape (`shape`, so its text reads as it was asked, the word in its head as the row kept it), and what the facts
    read (`holds`; `merges`, else the merge check's `change` of a row from before asks kept it; `urgent`; an agent's,
    `tool`)."""
    d = row.data
    shape, needs, agent = d.get("shape") or {}, str(d.get("needs") or ""), bool(d.get("asked_by"))
    head = HEAD.match(str(d.get("head") or ""))
    said = head["kind"] if head else None
    own = bool(d.get("replies")) and not agent
    return Ask(ref=row.refs[0].removeprefix("board:"), needs=needs, who=list(d.get("who") or []),
               what=str(shape.get("what") or d.get("what") or ""), why=str(shape.get("why") or ""),
               options=[(str(r), str(w)) for r, w in shape.get("options") or []],
               recommended=str(shape.get("recommended") or ""), if_no_answer=str(shape.get("if_no_answer") or ""),
               move=tuple(shape["move"]) if shape.get("move") else None, none_because=shape.get("none_because"),
               word=said if said and said != needs and not own and not agent else None, own_replies=own,
               on_issue=bool(d.get("on_issue")), again_on=d.get("again_on") or None, tool=agent,
               urgent=bool(d.get("urgent")), holds=d.get("holds") or None,
               merges=d.get("merges") or d.get("change") or None, same=bool(d.get("same")),
               details=shape.get("details") or None)


def kept(ask: Ask, rule: str) -> dict:
    """What the row of `ask`, raised under `rule`, keeps that the reply rules read (`also`, `takes_go`): its right, its
    rule, the word it asks for (`asks_for`: `Ask.word`, else `word(needs)`) and the replies it offers (`offers`). `_row`
    writes them; a reader of an ask not posted yet reads them here (core.watch `_ask`)."""
    return {"needs": ask.needs, "rule": rule, "asks_for": ask.word or word(ask.needs), "offers": ask.replies}


def _row(ask: Ask, event: Event, rule: str, state: str, at: datetime, ledger: Ledger, data: dict | None = None) -> Row:
    req, k = ledger.get(f"board:{ask.ref}"), kept(ask, rule)
    return Row(id=row_id(ask.ref, event), kind="ask", state=state, opened=at, updated=at, owner=ask.needs,
               impact=req.impact if req else None, refs=[f"board:{ask.ref}"],
               data={"comment": None, "needs": ask.needs, "who": list(ask.who), "rule": rule, "event": event.id,
                     "waiting_since": event.at.isoformat(), "head": ask.text().split("\n", 1)[0],
                     "asks_for": k["asks_for"], "offers": k["offers"],
                     **({"recommended": ask.recommended} if ask.recommended and ask.recommended != "none" else {}),
                     **({"replies": ask.replies, "what": ask.what} if ask.own_replies else {}),
                     **({"on_issue": True} if ask.on_issue else {}),
                     **({"holds": ask.holds} if ask.holds else {}), **({"merges": ask.merges} if ask.merges else {}),
                     **({"urgent": True} if ask.urgent else {}),
                     "shape": shape(ask), **(data or {})})


def shape(ask: Ask) -> dict:
    """The ask as it was asked, kept on its row (`data.shape`) so a page shows it whole without the board: what, why,
    each reply with what it does (the move on the board first, when there is one), the recommended reply, what
    happens with no answer, and its details when it has any (`from_row` posts them with it, as a ship ask's summary).
    Read only: nothing decides by it (the reply rules read the row's `asks_for` and `offers`)."""
    return {"what": ask.what, "why": ask.why, "options": [list(o) for o in ask.options],
            "move": list(ask.move) if ask.move else None, "recommended": ask.recommended,
            "none_because": ask.none_because, "if_no_answer": ask.if_no_answer,
            **({"details": ask.details} if ask.details else {})}


RENAMED_REPLIES = {"initiative": "project"}     # a reply's old word -> its word now (STK-3055)


def replied(word: str) -> str:
    """A reply as it reads now: an ask posted before STK-3055 offers `initiative`, which is `project`."""
    return RENAMED_REPLIES.get(word, word)


def reply(issue: str, needs: str, since: datetime, policy: PolicySet, ledger: Ledger,
          replies: list[str] | None = None, more: tuple[str, ...] | None = None,
          raised: str | None = None) -> Transition | None:
    """The first word on issue `issue` since `since` that answers an ask for `needs`: the command `needs` (a team's own
    word for it is that command: `expedite` is a `release`, core.commands) or `hold`, recorded as allowed (so never an
    edited comment or an agent's), from a person who holds `needs`. An ask
    with `replies` of its own takes one of those alone, as a word its issue reads (`control.<reply>`), each as it reads
    now (`replied`). `more`: the words beside `needs` that answer the ask row it is read for (`also`: `go` and `hold`
    where the ask takes them, lifecycle.yml `asks.also`); without it, `hold`, and `go` where `needs` asks for one
    (`_word_answers`). `raised`: what raised the ask (`raised_by` its row), whose word never answers it, though its
    `waiting_since` is that word's time (`own`)."""
    replies = [replied(r) for r in replies] if replies else replies
    for t in ledger.transitions(f"board:{issue}", since=since):
        if t.verdict != "proceed" or own(t, raised):
            continue
        kind, _, word = t.rule.partition(".")
        if replies:
            if word in replies and kind == "control" and t.actor_type == "person" and not policy.is_agent(t.actor) \
                    and policy.has_role(t.actor, needs):
                return t
        elif _word_answers(t, needs, policy, more):
            return t
    return None


def own(t: Transition, raised: str | None) -> bool:
    """Is `t` the word that raised an ask, the one `raised` names (`raised_by`): the same comment, said there or for
    another issue (ledger.FORWARDED), or a record made of it? A `ship` that raised the ask for the `ship` it still
    misses opens it at the word's own time (`waiting_since`), so read from then it answered its own ask on the next
    pass (STK-3868)."""
    return raised is not None and base_of(t) == raised


def raised_from(event_id: str, row_id: str, ledger: Ledger) -> dict:
    """What the row of an ask raised under an id made from `event_id` keeps of it: `base`, the `base_of` of the
    transition on `row_id` that event id records (a wait's ask is raised by `<its entering event>#timeout`, the event
    that moved the late row); nothing when the row has none."""
    t = next((t for t in ledger.transitions(row_id) if t.event == event_id), None)
    return {"base": base_of(t)} if t is not None else {}


def raised_by(row: Row) -> str | None:
    """The id of what raised the ask `row`: the word or record its raising event was made from (`base`, which the
    raiser keeps when it suffixes that id, `b:8#ship:wx/api:ship` from `b:8`, core.shipper), else that event's own
    id."""
    return row.data.get("base") or row.data.get("event")


def readable(row: Row) -> bool:
    """Does the ask `row` carry what a reply is read against (`needs`, `waiting_since`)? Every opener's does (`_row`);
    a row without them answers to no word, and a reader passes it by."""
    return "needs" in row.data and bool(row.data.get("waiting_since"))


def answered(row: Row, by: Transition, ledger: Ledger) -> None:
    """Close the ask `row` with the reply `by` (a transition `reply` found)."""
    word = by.rule.split(".", 1)[1]
    state = "held" if word == "hold" else "answered"
    row.state, row.closed, row.outcome, row.updated = state, by.at, word, max(row.updated, by.at)
    row.data.update({"word": word, "by": by.actor, "said_at": by.at.isoformat(), "reply": by.event,
                     "reply_base": base_of(by)})
    ledger.put(row)
    ledger.record(Transition(row.id, by.at, state, ASKER.id, ASKER.type, from_state="open", event=by.event,
                             data=carried(by), verdict="record", rule=f"ask.{word}",
                             reason=f"{by.actor} said `{word}`."))
    bind(row, base_of(by), ledger)


BINDS = ("go", "ship")          # the asks whose `hold` reply holds what they asked alone (`bind`)


def bind(row: Row, hold: str, ledger: Ledger) -> None:
    """A `hold` given as the reply to the ask `row`, closed as held (`hold`: that word's base, core.ledger `base_of`),
    holds what the ask asked, never the whole work, when it asks for a `go` (that merge) or a `ship` (that deploy): a
    record (core.engine ANSWERS) beside each copy of the word on the rows the ask is about (its refs) names the ask and
    its word, which lifts that hold (core.engine `standing`). The ask is read by its row, never by the comment's words. A `hold` said on
    the work itself, or the reply to any other ask (a release ask's: `release` lifts it anyway), binds nothing and holds
    the work until a word lifecycle.yml `hold.lifted_by` names. Ported (STK-5335): the control plane's `hold` on the
    gate's go ask's child flagged that child alone, never its request, and declined that go (cp/intake.py:1853-1856
    `word`, :1935-1946 `decline_go`); a ship ask's is new, as its ship ask took no `hold` (cp/intake.py:1596-1597)."""
    asked = str(row.data.get("asks_for") or word(str(row.data.get("needs") or "")))
    if row.state != "held" or asked not in BINDS:
        return
    for rid in dict.fromkeys(row.refs):
        work = ledger.get(rid)
        for t in list(ledger.transitions(rid)) if work is not None else ():
            if t.rule == engine.HOLD and t.verdict != "refuse" and base_of(t) == hold:
                ledger.record(Transition(rid, t.at, work.state, ASKER.id, ASKER.type, from_state=work.state,
                                         event=f"{t.event}#answers", verdict="record", rule=engine.ANSWERS,
                                         data={"hold": t.event, engine.ASKED: asked, "ask": row.id},
                                         reason=f"The `hold` answered the ask for `{asked}`: it holds that alone, "
                                                f"and a `{asked}` lifts it."))


# --- an agent's ask (STK-2675) -----------------------------------------------------------------------------------------
# The kinds an agent asks, as the control plane's `request.py ask` takes them: a word kind promises a reply that begins
# with that word. Each kind's right (`ANSWERS`) is a people.yml role: `accept` for `test`, `decide` for `decide`, the
# owner's while no row names them.
AGENT_KINDS = ("decide", "go", "ship", "release", "test")
# The right whose holders may answer an agent's ask of each kind, the people it was put to aside: the control plane's
# ASK_CAP (tools/people.py:34; its intake.py:1562 lets anyone holding it answer). `accept` and `decide` are the owner's
# while people.yml names no such role (core.policy `RIGHTS`).
ANSWERS = {"decide": "decide", "test": "accept", "go": "go", "ship": "ship", "release": "release"}
WORD_KINDS = ("go", "ship", "release")
ASK_WORDS = 150                 # at most this many words before `Details:`
HEAD = re.compile(r"^ASK \((?P<kind>[a-z]+)\): (?P<what>.+)$")
REPLY_LINE = re.compile(r"^Reply: (?P<opts>.+)$", re.M)
# the line the `ask` tool writes before TOOL_MARK when it posted the ask on the ask's own sub-issue: Mandately's own
# text, the one way the watch learns which work the ask is about (core.tools `_ask`)
FOR_LINE = re.compile(r"^For (?P<about>[A-Za-z][A-Za-z0-9]*-[0-9]+)\.$", re.M)
# the line the `ask` tool writes before TOOL_MARK when the ask goes to a role lifecycle.yml `asks.roles` names:
# Mandately's own text, the one way the watch learns the ask is agent work (core.tools `_ask`)
TO_LINE = re.compile(r"^To (?P<role>[A-Za-z][\w .-]*)\.$", re.M)
# the line the `ask` tool writes after the replies when a look asks that nothing changed (`Ask.same`, its `same`): the
# one way the watch learns it, kept on the row as `same` (core.look_kit compares the frames, STK-4844)
SAME_LINE = "Nothing should change: the look kit compares each frame with the frame before."
MENTION = re.compile(r"^(?:\[@[^\]]*\]\([^)]*\)|@\S+)\s*")


def whose(ref: str, kind: str, policy: PolicySet, ledger: Ledger) -> list[str]:
    """Who an agent's ask of `kind` on issue `ref` goes to: the people who hold its right (`ANSWERS`) and filed or
    released the issue or one of its ancestors (core.engine `lineage`: who filed each, its `creator`, and each release
    on the ledger), when there are any; else everyone who holds it, the owner always among them (`holders`). Never an
    agent. Ported from the control plane's tools/people.py `route` (:116) and `requester` (:146), which asked the root
    request's filer when they held the right, else the owner; here every level of the lineage and its releases count
    (STK-3315). The person people.yml `ask_to` names for its right or `*` (not `filer`) stays among them when they hold
    it, so `to` can give it to them: STK-4147, a `decide` ask went to the releaser past `*`, the owner."""
    held = [p for p in holders(policy, ANSWERS.get(kind, kind)) if not policy.is_agent(p)]
    named = {v for k in (policy.right(ANSWERS.get(kind, kind)), kind, "*") for v in policy.ask_to.get(k, ())} - \
        {FILER, ANSWERER}
    row = ledger.get(f"board:{ref}")
    theirs = set()
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger) if row else []:
        up = ledger.get(rid)
        if up is not None and up.data.get("creator"):
            theirs.add(policy.person(str(up.data["creator"])))
        theirs |= {policy.person(t.actor) for t in engine.history(rid, ledger)
                   if engine._release_word(t) and engine._person(t, policy)}
    return [p for p in held if p in theirs or p in named] if theirs & set(held) else held


def whom(d: dict) -> list[str]:
    """Whose the ask with row data `d` is: its `to`, the one person it was given to (`to`, people.yml `ask_to`), when
    it has one; else each of `who`. An ask to a role is agent work, nobody's (its `to` is the agent, its `who` empty).
    Who may answer it stays `who` (`may_reply`), so an owner may answer an ask given to someone else (STK-5443)."""
    return [str(d["to"])] if d.get("to") and not d.get("to_role") else list(d.get("who") or [])


def may_reply(policy: PolicySet, row: Row, person: str) -> bool:
    """May `person` answer the agent's ask on `row`: one it was put to, or one who holds the right of its kind
    (`ANSWERS`)? A person never answers for an agent."""
    right = ANSWERS.get(str(row.data.get("needs") or ""))
    return not policy.is_agent(person) and (person in (row.data.get("who") or [])
                                            or right is not None and policy.has_role(person, right))


def problems(ask: Ask) -> list[str]:
    """Why an agent's ask is refused before it is posted, each in a few words; [] when it is clear. The rules of the
    control plane's `request.py ask`: exact replies, one of them recommended (or none, with why), a word kind offers a
    reply that begins with its word, one decision, at most ASK_WORDS words before `Details:`."""
    out = []
    replies = [r for r, _ in ask.options]
    if ask.needs not in AGENT_KINDS:
        out.append(f"the kind is one of {', '.join(AGENT_KINDS)}, not {ask.needs!r}")
    if not ask.what.strip() or "\n" in ask.what.strip():
        out.append("the question is one line")
    if not replies:
        out.append("no reply to choose")
    if any(not r.strip() or "`" in r or "\n" in r for r in replies):
        out.append("a reply is a few words on one line, without backticks")
    if len({norm(r) for r in replies}) < len(replies):
        out.append("two replies are the same")
    if ask.recommended == "none":
        if not (ask.none_because or "").strip():
            out.append("no recommendation needs its reason")
    elif ask.recommended not in replies:
        out.append("the recommended reply is not one of the replies")
    if ask.needs in WORD_KINDS and replies and not any(norm(r).split()[:1] == [ask.needs] for r in replies):
        out.append(f"a `{ask.needs}` ask offers a reply that begins with `{ask.needs}` (else the kind is decide)")
    text = replace(ask, tool=False, about=None).text()
    if re.search(r"\bD1\b[\s\S]*\bD2\b", text) or any(re.search(r"\b1[a-z]?\b.*\b2[a-z]?\b", r) for r in replies):
        out.append("several decisions in one ask (one ask each)")
    head = text.split("\n\nDetails: ", 1)[0]
    if len(head.split()) > ASK_WORDS:
        out.append(f"{len(head.split())} words before Details (at most {ASK_WORDS})")
    if not ask.if_no_answer.strip():
        out.append("it says what happens with no answer")
    if ask.same and ask.needs != "test":
        out.append("only a `test` ask says nothing should change")
    return out


def norm(reply: str) -> str:
    """A reply as compared: lower case, one space between words, without the editor's markup (core.steps `plain`:
    backticks, bold, italic, its escapes) or a full stop at the end."""
    return " ".join(steps.plain(reply).split()).lower().rstrip(".")


def takes(answer: str, option: str) -> bool:
    """A person's answer takes this reply: the same words, the reply followed by more words, or the reply ended by a
    full stop and followed by more ("ok. Three small follow-ups ..." takes `ok`, STK-4093). The reply followed by a
    comma or by `but` takes none: "ok, but change the colour" qualifies it (the owner's call, 2026-11-23, STK-4116).
    The rest of the line stays on the row as the reply's text. Only spaces after it ("ok ..." is `ok ` once `norm`
    drops its stops) take it too. A reply that ends in what the person fills in (`changes: <what to fix>`, `PLACEHOLDER`)
    takes its head followed by their words, or alone, as a deputy's `changes: ...` must (STK-4844: 185 of the 228
    looks on the operating team's ledger from 12 November to 4 December 2026 offered one, and a deputy's word that
    takes no reply is none)."""
    a, o = norm(answer), norm(option)
    if (blank := PLACEHOLDER.fullmatch(o)) and blank["head"]:  # `changes: <what to fix>`: the head, then their words
        head = blank["head"].rstrip()
        if a.rstrip(":").rstrip() == head.rstrip(":").rstrip():
            return True                         # the head alone: their points on the lines after it
        rest = a[len(head):] if a.startswith(head) else None
        return rest is not None and (head.endswith(":") or rest[0] in " :.")
    rest = a[len(o):] if o and a.startswith(o) else None
    return rest is not None and (not rest.strip() or rest.startswith(".")
                                 or rest.startswith(" ") and rest.split()[0] != "but")


PLACEHOLDER = re.compile(r"(?P<head>.*?)\s*<[^<>]+>")   # a reply that ends in what the person fills in


def answer_of(row: Row) -> str | None:
    """The reply the answered agent's ask `row` took (`took`), read again from its reply's line (`text`) against its
    replies (`takes`) where the row keeps none: a row closed before `takes` read a reply ended by a full stop keeps
    `took: None` ("ok. Three small follow-ups ..." on STK-4093), and what waits on it is read on every pass (AGENTS.md
    "Keeping the engine general and lean" item 9). None for own words."""
    took = row.data.get("took")
    if took is not None or row.state != "answered" or not row.data.get("asked_by"):
        return took
    text = str(row.data.get("text") or "")
    return next((str(r) for r in row.data.get("replies") or [] if takes(text, str(r))), None)


def said_word(row: Row) -> str:
    """The reply an answered agent's ask took as a person reads it: `answer_of`, a reply that ends in what the person
    fills in by its head (`changes` for `changes: <what to fix>`), else the words it keeps."""
    took = answer_of(row)
    blank = PLACEHOLDER.fullmatch(norm(took)) if took else None
    return blank["head"].rstrip(": ") if blank else str(took or row.data.get("word") or "")


def _unmentioned(line: str) -> str:
    """A line without the mentions it starts with; "" when it holds nothing else."""
    rest = line.strip()
    while (m := MENTION.match(rest)) and m.end():
        rest = rest[m.end():]
    return rest


def raised(text: str | None) -> dict | None:
    """The ask an agent's comment raises (`kind`, `what`, `replies`, `recommended`, and `about`, the work it is about
    when it was posted on the ask's own sub-issue, else None), or None when it is none: a first line `ASK (<kind>): ...`, after any mentions, and a
    `Reply:` line of replies in backticks."""
    lines = (text or "").strip().splitlines()
    while lines and not _unmentioned(lines[0]):
        lines.pop(0)
    head = HEAD.match(_unmentioned(lines[0])) if lines else None
    body = "\n".join(lines)
    reply = REPLY_LINE.search(body)
    if not head or head["kind"] not in AGENT_KINDS or not reply:
        return None
    replies = re.findall(r"`([^`]+)`", reply["opts"])
    if not replies:
        return None
    marked = re.search(r"^- `([^`]+)`: .* \(recommended\)$", body, re.M)
    rec = marked.group(1) if marked else ("none" if re.search(r"^Recommended: none\b", body, re.M) else None)
    same = re.search(rf"^{re.escape(SAME_LINE)}$", body, re.M) is not None
    about = FOR_LINE.search(body)
    tail = [p.strip() for p in body.split("\n\n") if p.strip() not in (TOOL_MARK, "")]
    tail = tail[:-1] if tail and FOR_LINE.fullmatch(tail[-1]) else tail
    to = TO_LINE.fullmatch(tail[-1]) if len(tail) > 1 else None     # its own paragraph, after the shape and Details
    return {"kind": head["kind"], "what": head["what"].strip(), "replies": replies, "recommended": rec,
            "about": about["about"].upper() if about else None, "to": to["role"].strip() if to else None,
            "same": same}


def from_tool(text: str | None, marks: tuple[str, ...] = (TOOL_MARK,)) -> bool:
    """Did the `ask` tool post this comment? Its last line is TOOL_MARK, whoever's login posted it. With `marks`, did
    the tool that ends its posts with one of them (`TOOLS_MARKS`)?"""
    lines = (text or "").strip().splitlines()
    return bool(lines) and lines[-1].strip() in marks


# The last lines Mandately's tools end an agent's comment with: an ask, and a plan, a matrix or a draft (core.plans).
# Such a comment is the tool's, never the agent's reply to an ask of its role (`_to_role`, STK-5303).
TOOLS_MARKS = (TOOL_MARK, plans.MARK, plans.MATRIX_MARK, plans.DRAFT_MARK)


def track(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, own: bool = False) -> Row | None:
    """Keep asks on the ledger as the events that raise and answer them are recorded (`t`, the event's own transition):
    a comment the `ask` tool posted (`from_tool`) opens its row, an agent's or a person's in a session started by hand;
    a person's reply that answers an open agent's ask closes it, and one that answers nothing, or comes after the
    answer, is heard (`_heard`); the asked agent's comment, or the asker's next run, answers an ask to a role
    (`_agent_work`). The row it opened or closed; None when the event does neither. An edited comment does nothing.
    With `own` (a replay of the board, core.brief `replay`, which holds no row the watch opened), Mandately's own ask
    for a `go` or a `ship` (BINDS), posted by the account the watch posts as, opens its row too, on the issue its ask
    issue is under: so a `hold` that answers it holds that alone there as on the watch's ledger (`bind`), and a later
    `go` lifts it (STK-6293: the agents' `brief` read the deputy's `hold` on a merge ask as one on the whole work for
    15 hours after the owner's `go`, and its builder left a failed box check alone)."""
    if t is None:
        return None
    if event.kind == "run.started":
        return _agent_work(event, policy, ledger)
    if event.kind != "issue.comment" or event.data.get("edited"):
        return None
    text = str(event.data.get("text") or "")
    if from_tool(text) or own and event.actor.type == "person" and policy.is_agent(event.actor.id) \
            and (raised(text) or {}).get("kind") in BINDS:
        found = raised(text)
        work = (found or {}).get("about") or not from_tool(text) and ledger.get(t.row_id).data.get("parent") \
            or event.ref                        # on its own sub-issue: the work it is about
        if found is None or ledger.get(row_id(work, event)) is not None:
            return None
        role = next((r for r in policy.ask_roles if found["to"] and r.lower() == found["to"].lower()), None)
        who = [] if role else whose(work, found["kind"], policy, ledger)
        asker = policy.person(event.actor.id)
        ask = Ask(ref=work, needs=found["kind"], who=who, what=found["what"], why="", options=[],
                  recommended=found["recommended"] or "", if_no_answer="")
        row = _row(ask, event, "ask.agent", "open", event.at, ledger)
        row.data.update({"comment": event.id, **({"asked_by": asker} if from_tool(text) else {LOOK: True}),
                         "what": found["what"], "replies": found["replies"],
                         "offers": found["replies"], "recommended": found["recommended"],
                         "asker_id": event.actor.id, **({"same": True} if found["same"] else {})})
        if role:                                # agent work: the agent the tool woke answers it (core.tools `_ask`)
            named = [m.get("id") for m in event.data.get("mentions") or [] if m.get("id")]
            row.data.update({"to_role": role, "to": policy.person(str(named[0])) if named else None})
        else:                                   # to one person, or the deputy that holds it for them (core.tools `_ask`)
            person = person_for(policy, found["kind"], who, work, ledger)
            unit = ledger.get(f"board:{work}")
            d = deputies.routed(policy, ledger, person, found["kind"], unit.impact if unit is not None else None, work)
            if work != event.ref:               # on a sub-issue assigned to them, or to nobody (`on_child`)
                child = ledger.get(f"board:{event.ref}")
                _delivered(row, Posted(event.id, event.ref, person, deputy=d.board if d is not None else None,
                                       unassigned=child is not None and not child.data.get("assignee")))
            elif d is not None:
                row.data["deputy"] = d.board
        ledger.put(row)
        asked_whom = role or row.data.get("to") or ", ".join(who) or "nobody"
        nobody = f" ({event.ref} is unassigned: its comment named them)" if row.data.get("unassigned") else ""
        ledger.record(Transition(row.id, event.at, "open", ASKER.id, ASKER.type, event=f"{event.id}#ask",
                                 verdict="record", rule="ask.opened",
                                 reason=f"{event.actor.name} asked {asked_whom}{nobody}: {found['what']}"))
        return row
    if event.actor.type != "person" or policy.is_agent(event.actor.id):
        return _agent_work(event, policy, ledger)
    by = policy.person(event.actor.id)
    answer = _line(event)
    if not answer or answer.lstrip().startswith("/note"):
        return None                             # a note asks and answers nothing (cp/intake.py `answer_asks`)
    every = list(ledger.rows(kind="ask"))
    limit = _limit_reply(event, answer, by, policy, every, ledger)
    if limit is not None:
        return limit
    open_ = sorted((r for r in every if r.closed is None and r.state == "open" and _replied(r)
                    and not r.data.get("to_role") and f"board:{event.ref}" in r.refs and event.at >= r.opened
                    and may_reply(policy, r, by)), key=lambda r: r.opened)
    under = event.data.get("reply_to")
    if under and any(r.data.get("comment") == under for r in every if _replied(r)):
        open_ = [r for r in open_ if r.data.get("comment") == under]    # a reply in an ask's thread is for it alone
    found = next(((r, w) for r in open_ if (w := took(r, answer, policy)) is not None), None)
    if found is None:                           # a decide or test ask: any reply, but a question back, or a word
        cmd = commands.parse(answer, policy.words)  # another reader reads that none of its replies says (`repin`
        found = next(((r, None) for r in open_ if r.data.get("needs") not in WORD_KINDS    # answers `repin WX-9`)
                      and (cmd is None or cmd.word in {c.word for o in offered(r)
                                                       if (c := commands.parse(o, policy.words))})
                      and not _asks_back(answer, r.data.get("replies") or [])), None)
    if found is None:
        return _heard(event, t, answer, by, policy, every, ledger)
    row, word = found
    state = "held" if word == "hold" else "answered"
    said = word if word and not PLACEHOLDER.fullmatch(norm(word)) else None     # `changes: <what>` keeps their words
    row.state, row.closed, row.outcome, row.updated = state, event.at, state, max(row.updated, event.at)
    row.data.update({"word": said or answer[:REPLY_MAX], "took": word, "text": answer[:REPLY_MAX], "by": by,
                     "by_name": event.actor.name or by, "said_at": event.at.isoformat(), "reply": event.id,
                     "reply_base": event.id})
    if word is not None and commands.more(_rest(event, word), policy):
        row.data[commands.MORE] = True          # more than its reply: the agent's to read (core.engine `word_said`)
    ledger.put(row)
    ledger.record(Transition(row.id, event.at, state, ASKER.id, ASKER.type, from_state="open", event=event.id,
                             data=given_in(event), verdict="record",
                             rule="ask.hold" if word == "hold" else "ask.answered",
                             reason=f"{by} replied `{said}`." if said else f"{by} replied: {answer[:REPLY_MAX]}"))
    bind(row, event.id, ledger)
    return row


REPLY_MAX = 200                 # a reply's line is kept on its ask's row cut to this many characters


def _replied(row: Row) -> bool:
    """Is `row` an ask a person's reply answers as `track` reads an agent's: an agent's (`asked_by`), or the merge
    check's own look (`LOOK`, core.gate `_host_look`), which no agent asked."""
    return bool(row.data.get("asked_by") or row.data.get(LOOK))


def _limit_reply(event: Event, answer: str, by: str, policy: PolicySet, rows: list[Row], ledger: Ledger) -> Row | None:
    """A person's reply that takes one of a time limit's ask's own replies (its state's `ask_replies`, kept on the row,
    core.timeouts `mark`), said where it was asked (`own_issue`) after it was asked, by one it asks or who holds its
    right: it closes the ask, answered with that reply (`took`), and the watch acts on it once (core.timeouts
    `replied`, core.watch `_limit_replies`). The control plane's `continue`, `park` and `cancel` (cp/steps/timeouts.py
    :550-558); `hold` on the ask of a kind nothing on the board moves (core.timeouts `UNMOVED`). The row, or None when
    the reply takes none."""
    for r in sorted(rows, key=lambda r: r.opened):
        replies = (r.data.get("timeout") or {}).get("replies") or []
        if not replies or r.closed is not None or r.state != "open" or own_issue(r) != event.ref or \
                event.at < r.opened or not _may(policy, r, by):
            continue
        word = next((o for o in replies if takes(answer, o)), None)
        if word is None:
            continue
        r.state, r.closed, r.outcome, r.updated = "answered", event.at, word, max(r.updated, event.at)
        r.data.update({"word": word, "took": word, "text": answer[:REPLY_MAX], "by": by,
                       "by_name": event.actor.name or by, "said_at": event.at.isoformat(), "reply": event.id,
                     "reply_base": event.id})
        ledger.put(r)
        ledger.record(Transition(r.id, event.at, "answered", ASKER.id, ASKER.type, from_state="open", event=event.id,
                                 data=given_in(event), verdict="record", rule=f"ask.{word}",
                                 reason=f"{by} replied `{word}`."))
        return r
    return None
URL = re.compile(r"https?://\S+|\]\([^)]*\)")     # a link's target, where a `?` asks nothing


def took(row: Row, answer: str, policy: PolicySet) -> str | None:
    """The reply the answer `answer` (a comment's first line, without mentions) takes on the agent's ask `row`: `hold`,
    one of its replies (`takes`), or for a word ask (`WORD_KINDS`) its kind's word, as a command reads it (core.commands,
    a team's own word included), or a word lifecycle.yml `asks.also` gives its kind (`appetite` or `class` on a release
    ask, cp/intake.py:1589). `hold` on any ask, as a command reads it: with its reason after it (`hold: CI is red`, a
    hold to the engine too, STK-6293), never one said for other issues. None when it takes none."""
    cmd, needs = commands.parse(answer, policy.words), str(row.data.get("needs") or "")
    if cmd is not None and cmd.word == "hold" and not cmd.targets:
        return "hold"
    option = next((r for r in row.data.get("replies") or [] if takes(answer, r)), None)
    if option is not None or cmd is None or needs not in WORD_KINDS:
        return option
    # its kind's word, or `appetite` or `class` on a release ask (lifecycle.yml `asks.also`)
    return cmd.word if cmd.word in (needs, *policy.ask_also.get(needs, ())) else None


def _asks_back(answer: str, replies: list[str]) -> bool:
    """Does the reply ask a question back instead of deciding: a `?` outside links, and its first word is none of the
    ask's replies' first words? The control plane's `asks_back` (tools/inbox_keeper.py:221, STK-796: a question closed
    an ask and fired the work after it before the person had decided). With no replies, any such question."""
    text = URL.sub("", answer)
    if "?" not in text:
        return False
    first = norm(text).split()[:1]
    return not (first and any(norm(r).split()[:1] == first for r in replies))


def woken(row: Row | None, event: Event) -> tuple[str, str, str] | None:
    """When `row` is an agent's ask that the reply `event` closed where the board starts no run of the agent (on the
    ask's own sub-issue, or a word given on the stack's page, core.words, which the board never sees): (the work issue,
    the agent's board id, the comment that wakes it there, naming the person as the board does); for an ask to a role,
    `_relayed`; else None."""
    if row is not None and row.data.get("to_role"):
        return _relayed(row, event)
    if row is None or row.closed is None or not row.data.get("asker_id") or not row.refs \
            or (row.refs[0] == f"board:{event.ref}" and event.data.get("said_in") != "ui"):
        return None
    work = row.refs[0].removeprefix("board:")
    where = "on the stack's page" if event.data.get("said_in") == "ui" else f"on {event.ref}"
    return (work, str(row.data["asker_id"]),
            f"{row.data.get('by_name') or row.data.get('by') or 'A person'} replied `{row.data.get('word')}` {where} "
            f"to your ask about {work}: {row.data.get('what') or ''}".rstrip(": "))


def _relayed(row: Row, event: Event) -> tuple[str, str, str] | None:
    """When `row` is an agent's ask to a role that the asked agent's comment `event` answered (`_agent_work`, outcome
    `agent`) without mentioning the asker: (the work issue, the asker's board id, the comment that wakes it with the
    answer, in a person's reply's words, which the agents' files act on); else None. A mention starts the asker's run
    on the board itself, and a run that answered the ask (`re-dispatched`) or a plan (`re-planned`) needs no wake. New:
    the control plane recorded such an answer and woke nobody (cp/intake.py:1767-1790 `agent_replies`). Of the 66 such
    answers in the 30 days to 2026-12-06, 1 mentioned the asker, and 6 of the 16 that needed it to act waited 8 to 237
    minutes for a person or a later mention: STK-3733, STK-4081, STK-4155, STK-4233, STK-4076 and STK-4817, whose
    Lander sat 79 minutes on the Conductor's `look` until a person woke it."""
    asker = str(row.data.get("asker_id") or "")
    if row.closed is None or row.outcome != "agent" or row.data.get("reply") != event.id or not asker or not row.refs \
            or event.kind != "issue.comment" or any(isinstance(m, dict) and m.get("id") == asker
                                                     for m in event.data.get("mentions") or []):
        return None
    work, said = row.refs[0].removeprefix("board:"), _line(event)[:REPLY_MAX].replace("`", "'")
    return (work, asker, f"{event.actor.name} replied `{said}` on {event.ref} to your ask about {work}: "
                         f"{row.data.get('what') or ''}".rstrip(": "))


# --- what a reply does beside answering (STK-3326): the control plane's one rule, cp/intake.py:1550-1752 ------------
REPLY_RULE = "ask.reply"        # a person's reply on an ask's issue that answers nothing, or comes after its answer
DECLINED = "ask.declined"       # a no to an ask for a `go` (lifecycle.yml `asks.no_words`): held, outcome `declined`
CLOSED_RULE = "ask.closed"      # its own issue closed or cancelled on the board (`closed_on_board`)
HOST_RULE = "hosts.asked"       # core.reactions' host ask (RULES["host.blocks"]; it reads this module): `_dismissed`


def host_person(policy: PolicySet, ref: str, ledger: Ledger | None) -> str | None:
    """Who the host session's ask about host work `ref` goes to in the owner's place: the work's person for a `go`
    (`for_work`), asked for a `go` they may give, so their `go`, `hold` or dismissing reply answers it; core.needs_you
    lists the work to them; where they do not hold `go`, the next `ask_to` match. None for the owner's ask, as before:
    a team whose `ask_to` names no `filer`, or an ask for `go` that goes to the owner. New: the control plane asked the owner (STK-5344: STK-5290, the ask for
    host work under STK-5168, went to the owner, and the person who filed that work could not answer it)."""
    who = for_work(policy, "go", ref, ledger)
    return None if who is None or who in policy.owner else who
CHECKS = "checks."              # core.checks' asks, whose words its own reader acts on (core.checks `answers`)
ANSWERED = ("answered", "held")     # an ask a reply, a word or its issue's close answered
WHY = {                         # a heard reply, and what the agent told of it reads (`tell_text`)
    "question": "It asks a question, so the ask stays open: answer it, and ask again if a decision is still open.",
    "off_reply": "It is none of the ask's replies, so the ask stays open: read what they meant, act on it if it is "
                 "clear, else ask again with replies they can give as written.",
    "near_miss": "It starts with a word Mandately reads but is a sentence, so it decided nothing and the ask stays "
                 "open: read what they meant.",
    "not_a_go": "It is no `go`, so the ask stays open: read what they meant and act on it.",
    "bounds": "It names consent lines, which the merge check reads itself.",
    "late": "It came after the ask was answered: read it and act on it.",
    "declined": "It says no, so the ask is closed as declined and the work stays where it is: read what they meant.",
}


def own_issue(row: Row) -> str | None:
    """The issue an ask was asked on, where a reply to it is read: its own sub-issue, else its work when it was posted
    there; None for one posted nowhere (`quiet`) or not yet."""
    if row.data.get("child"):
        return str(row.data["child"])
    if row.data.get("quiet") or row.state == "unposted" or not row.refs:
        return None
    return row.refs[0].removeprefix("board:")


def works_of(ref: str, ledger: Ledger) -> list[Row]:
    """The work issues whose asks were posted on `ref`, their own sub-issue (`child`): a word such an ask offers that
    its reader keeps on an issue's row counts there for the work it is about, as core.engine `_for` carries a command
    (core.checks `_heard`, STK-4116)."""
    keys = {r.refs[0] for r in ledger.rows(kind="ask")
            if r.refs and str(r.data.get("child") or "").upper() == ref.upper()}
    return [w for k in sorted(keys) if k != f"board:{ref}" and (w := ledger.get(k)) is not None]


def _reads(row: Row) -> bool:
    """Is `row` an ask whose replies are read here: not a time limit's (core.timeouts), a host session's
    (core.reactions' `host.blocks` row, recorded `hosts.asked`: `_dismissed` reads those) or one with replies of its
    own that only its issue's words answer (core.control, core.zoom), nor agent work. Every other ask core.reactions
    posts is answered by its word, `hold` or a `go` it takes (core.watch `_close`, `takes_go`), or by what reads one
    of its own option words (`_takes_own`: a step's reply, core.steps `on_ask`): its other replies are read here."""
    d = row.data
    return not d.get("timeout") and str(d.get("rule") or "") != HOST_RULE and not d.get("to_role") \
        and not (d.get("replies") and not _replied(row))


def _may(policy: PolicySet, row: Row, person: str) -> bool:
    """May `person` reply to the ask `row`: an agent's ask as `may_reply` says; Mandately's own, one it asks or one who
    holds its right. Never an agent."""
    if row.data.get("asked_by"):
        return may_reply(policy, row, person)
    needs = str(row.data.get("needs") or "")
    return not policy.is_agent(person) and (person in (row.data.get("who") or []) or bool(needs)
                                            and policy.has_role(person, needs))


def also(row: Row, policy: PolicySet) -> tuple[str, ...]:
    """The words beside its own that answer Mandately's own ask `row`: `go` where it asks for a `go` or offers one
    (`takes_go`), `hold` unless it is an ask for a `ship` that does not offer it (`takes_hold`), and lifecycle.yml
    `asks.also` for its right, as the control plane's release ask took `appetite` and `class` (cp/intake.py:1589); a
    check's finding takes no `asks.also` word, since its own reader acts on its words (core.checks `answers`)."""
    return _also(row.data, policy)


def _also(d: dict, policy: PolicySet) -> tuple[str, ...]:
    """`also` from the fields an ask's row keeps (`kept`): read alike for a row and for an ask not posted yet."""
    words = (("go",) if takes_go(d) else ()) + (("hold",) if takes_hold(d) else ())
    return words if str(d.get("rule") or "").startswith(CHECKS) else \
        words + policy.ask_also.get(str(d.get("needs") or ""), ())


def also_asked(ask: Ask, rule: str, policy: PolicySet) -> tuple[str, ...]:
    """`also` for `ask`, raised under `rule` and not posted yet, read as its row will be (`kept`): what core.watch `_ask`
    reads a word said before the post by, so a `go` stops only an ask that takes one."""
    return _also(kept(ask, rule), policy)


def takes_go(d: dict) -> bool:
    """Does a `go` answer Mandately's ask whose row's data is `d`: it asks for a `go` or offers one, by the word its row keeps
    (`asks_for`) and its option words (`offers`), as `_go` reads them? A row opened before it kept them reads by its
    right: `owner` and `go` ask for a `go`. The control plane's rule (cp/intake.py:1586-1592 `verdict`): a release ask
    takes `release`, `hold`, `appetite` or `class`, a ship ask `ship`, and a `go` on any ask but a go ask answers
    nothing (`off_reply`), so it is a reply `_heard` keeps (STK-3557: a `go` closed an appetite hold's release ask
    while the hold stood)."""
    if "asks_for" not in d:
        return word(str(d.get("needs") or "")) == "go"
    return d["asks_for"] == "go" or "go" in (d.get("offers") or [])


def takes_hold(d: dict) -> bool:
    """Does a `hold` answer Mandately's ask whose row's data is `d`? An ask for a `ship` (`asks_for`) takes it only when it offers it
    (`offers`, as `takes_go` reads them): the control plane's ship ask took `ship` alone (cp/intake.py:1592), so a
    `hold` on the departure's ship ask, which offers `ship all` alone, is a reply that answers nothing, kept by
    `_heard`; the per-repository ship ask and the shipper's other asks offer `hold` and close on it as held. Every other
    ask, and a row kept before `offers`, takes it as before: the control plane let `hold` answer a release ask, its
    gate's go ask and a decide ask (cp/intake.py:1575, :1589, :1601-1609), and Mandately asks of those kinds that offer
    no `hold` (the agents ask, a step's) keep it until a person decides otherwise (STK-3557)."""
    return d.get("asks_for") != "ship" or "offers" not in d or "hold" in (d.get("offers") or [])


def _word_answers(t: Transition, needs: str, policy: PolicySet, more: tuple[str, ...] | None = None) -> bool:
    """Is `t` a word that answers an ask for `needs`: the command `needs` or one of `more`, the words beside it that
    answer the ask (`also`: `go` and `hold` where the ask takes them), that stood, from a person who holds `needs`
    (`reply`). Without `more`, read for a reader that holds no ask row, `hold` answers, and a `go` where `needs` asks
    for one (`word`: `owner` or `go`), as `takes_go` and `takes_hold` read a row kept before `asks_for`."""
    more = (word(needs), "hold") if more is None else more
    kind, _, said = t.rule.partition(".")
    return t.verdict == "proceed" and kind == "command" and said in (needs, *more) \
        and t.actor_type == "person" and not policy.is_agent(t.actor) and policy.has_role(t.actor, needs)


def _go(row: Row) -> bool:
    """Does Mandately's ask `row` ask for a `go` and offer it, by the word its row keeps (`asks_for`, `Ask.word` else
    `word(needs)`) and its option words (`offers`)? An ask to the owner whose word is `done` is none (core.reactions'
    step and agents asks). A row opened before it kept them reads by its right: `owner` asks for a `go`."""
    d = row.data
    if "asks_for" not in d:
        return word(str(d.get("needs") or "")) == "go"
    return d["asks_for"] == "go" and "go" in (d.get("offers") or [])


def offered(row: Row) -> list[str]:
    """The replies the ask `row` offers, as its row keeps them (`offers`); a row opened before it kept them: its
    shape's, else its own replies (`data.replies`)."""
    d = row.data
    if "offers" in d:
        return [str(o) for o in d["offers"] or []]
    return [str(o[0]) for o in (d.get("shape") or {}).get("options") or []] or list(d.get("replies") or [])


def _takes_own(row: Row, answer: str, text: str, policy: PolicySet) -> bool:
    """Does the reply `answer` (its first line; `text`, the whole comment) take one of the ask's own option words
    (`offers`): the word, alone or followed by more after a space or a `,`, `:`, `;` or `.`, as `takes` and core.steps
    `result` read a reply? Then what reads that word acts on it (a command's reader, a step's, core.steps `on_ask`),
    and it is no reply that answers nothing. A command word made a sentence (`release it after the review`) is a near
    miss, which no reader takes: it takes none. A row opened before it kept them takes none (it reads as it did)."""
    if "offers" not in row.data or commands.near_miss(text, policy.words) is not None:
        return False
    a = norm(answer)
    return any(o and re.match(re.escape(o) + r"(?:$|[\s:,.;])", a) for o in (norm(x) for x in offered(row)))


def _words(line: str) -> list[str]:
    """A line as words: lower case, split on spaces and commas, markup and a closing `.` or `!` off each, as the control
    plane read a reply's first line (tools/asks.py:60 `command_words`), the editor's escapes too (core.steps `plain`)."""
    return [w for w in (w.rstrip(".!") for w in re.split(r"[\s,]+", steps.plain(line).lower())) if w]


def says_no(line: str, policy: PolicySet) -> bool:
    """Does the line hold a word lifecycle.yml `asks.no_words` lists (tools/asks.py:76 `says_no`)?"""
    return bool(set(_words(line)) & set(policy.ask_no))


def _why(row: Row, answer: str, text: str, t: Transition, policy: PolicySet) -> str | None:
    """What a reply that answers nothing is, for the ask `row` (cp/intake.py:1550-1609 `verdict`), by its row's own
    fields (`_go`, `offered`; never its `shape`, which is for display): consent lines on an ask for a `go` or for
    consent lines, a bounds reply or a `## Consent` block, which the engine takes itself (core.
    consent `bounds_reply` and `section`, core.engine `_take_bounds` and `_take_consent`; none on any other ask), a
    near miss, a question back, else no `go` on an ask for one, or none of the ask's replies."""
    from mandately.core import consent         # consent reads nothing of this module; kept here beside its one use
    replies = offered(row)
    if consent.bounds_reply(text) is not None or consent.section(text):
        return "bounds" if (_go(row) or row.data.get("lines")) and not row.data.get("asked_by") else None
    near = commands.near_miss(text, policy.words) is not None
    if _go(row) and not row.data.get("asked_by"):
        return "near_miss" if near else "question" if _asks_back(answer, replies) else "not_a_go"
    return "question" if _asks_back(answer, replies) else "near_miss" if near else "off_reply"


def _heard(event: Event, t: Transition, answer: str, by: str, policy: PolicySet, rows: list[Row],
           ledger: Ledger) -> Row | None:
    """A person's reply that answered no agent's ask, read against every ask asked on its issue (`own_issue`; in an
    ask's thread, that ask alone) that `_reads` and `_may` let it reply to, said after the ask, as the control plane's
    `answer_asks` read it (cp/intake.py:1611-1652):
      - a reply that takes one of the ask's own option words (`_takes_own`: `done` or `keep` on an ask for `done`) is
        left to what reads that word: not recorded, nobody told.
      - Mandately's own ask the comment's word answers (`_word_answers`, `also`), or a word refused, is its word
        reader's (core.watch `_close`): left alone.
      - an ask for a `go` that offers `go` (`_go`), and a word `asks.no_words` lists in the reply's first line: closed
        as declined (`held`, outcome `declined`), and the work stays where it is (cp/intake.py:1575, the gate's go ask
        alone); told as the control plane's answer told.
      - else, what `_why` says it is, recorded once on the ask's row (`data.heard`), the ask staying open (:1699-1707).
    With no open ask on its issue, a reply within `asks.tell.late_days` after an ask there was answered, and after the
    reply that answered it, is recorded on that ask once, as late (:1654-1672).

    A host session's ask (core.reactions' `host.blocks` row) is read here only where lifecycle.yml `hosts.dismiss` is
    on: any reply but its `go` or `hold`, which its word reader takes, closes it as dismissed and wakes nobody
    (`_dismissed`, cp/intake.py:1578-1582 and :1521, the control plane's `dismiss`). The declined or dismissed row;
    else None."""
    under = event.data.get("reply_to")
    declined = _dismissed(event, t, answer, by, policy, rows, ledger) if policy.host_dismiss else None
    mine = [r for r in rows if _reads(r)]
    threaded = [r for r in mine if under and _is(event, r.data.get("comment"))]
    asked_here = threaded or [r for r in mine if own_issue(r) == event.ref]
    standing = [r for r in asked_here if r.closed is None and r.state == "open"]
    for r in sorted(standing, key=lambda r: r.opened):
        if event.at < r.opened or not _may(policy, r, by):
            continue
        if _takes_own(r, answer, str(event.data.get("text") or ""), policy):
            continue                            # one of its own words: what reads that word acts on it
        if not r.data.get("asked_by"):
            needs = str(r.data.get("needs") or "")
            if t.rule.startswith("command.") and (t.verdict != "proceed" or
                                                   _word_answers(t, needs, policy, also(r, policy))):
                continue                        # its word reader settles it, or the word was refused
            if _go(r) and not r.data.get("lines") and says_no(answer, policy):
                declined = declined or _decline(r, event, answer, by, t, policy, ledger)
                continue
        why = _why(r, answer, str(event.data.get("text") or ""), t, policy)
        if why is not None:
            _record(r, event, why, answer, by, t, policy, ledger)
    if standing or policy.ask_late_days <= 0:
        return declined
    late = timedelta(days=policy.ask_late_days)
    for r in sorted((r for r in asked_here if r.state in ANSWERED and r.closed is not None), key=lambda r: r.closed,
                    reverse=True):
        if r.closed < event.at <= r.closed + late and r.data.get("reply") != event.id:
            _record(r, event, "late", answer, by, t, policy, ledger)
            break
    return declined


def _is(event: Event, comment) -> bool:
    """Is the comment a reply is under (its `reply_to`, as the board names a comment's event, and `reply_to_comment`,
    the board's own id of it) the comment `comment` an ask keeps (its event id, or the board's own id a post
    returned)?"""
    return bool(comment) and str(comment) in (event.data.get("reply_to"), event.data.get("reply_to_comment"))


def _decline(row: Row, event: Event, answer: str, by: str, t: Transition, policy: PolicySet,
             ledger: Ledger) -> Row:
    """Close the ask for a `go` as declined by `by`'s no: `held`, outcome `declined`, no hold on the work."""
    row.state, row.closed, row.outcome, row.updated = "held", event.at, "declined", max(row.updated, event.at)
    row.data.update({"word": "declined", "took": None, "text": answer[:REPLY_MAX], "by": by,
                     "by_name": event.actor.name or by, "said_at": event.at.isoformat(), "reply": event.id,
                     "reply_base": event.id})
    _record(row, event, "declined", answer, by, t, policy, ledger, record=False)
    ledger.record(Transition(row.id, event.at, "held", ASKER.id, ASKER.type, from_state="open", event=event.id,
                             data=given_in(event), verdict="record", rule=DECLINED,
                             reason=f"{by} said no: {answer[:REPLY_MAX]}. The ask is closed as declined, and "
                                    f"{row.refs[0].removeprefix('board:')} stays where it is."))
    return row


DISMISSED = "ask.dismissed"      # any reply but `go` or `hold` on a host session's ask (lifecycle.yml `hosts.dismiss`)
GO_MARKED = "hosts.go_marked"   # a `go` on a host session's ask written on its item (lifecycle.yml `hosts.go_metadata`)


def _dismissed(event: Event, t: Transition, answer: str, by: str, policy: PolicySet, rows: list[Row],
               ledger: Ledger) -> Row | None:
    """Close each open host session's ask (rule HOST_RULE) asked on the reply's issue (`own_issue`; in its thread, that
    one alone) before it, that `by` may answer, as dismissed, unless the reply is a word its reader takes (`go` or
    `hold`, core.watch `_close`) or one refused. The last row it closed, else None."""
    under = event.data.get("reply_to")
    hosts = [r for r in rows if str(r.data.get("rule") or "") == HOST_RULE and r.closed is None and r.state == "open"]
    threaded = [r for r in hosts if under and _is(event, r.data.get("comment"))]
    out = None
    for r in threaded or [r for r in hosts if own_issue(r) == event.ref]:
        if event.at < r.opened or not _may(policy, r, by):
            continue
        if t.rule.startswith("command.") and (t.verdict != "proceed" or
                                               _word_answers(t, str(r.data.get("needs") or ""), policy)):
            continue                            # `go` or `hold`: its word reader's, or a word refused
        out = _dismiss(r, event, answer, by, ledger)
    return out


def _dismiss(row: Row, event: Event, answer: str, by: str, ledger: Ledger) -> Row:
    """Close the host session's ask `row` as dismissed by `by`'s reply: answered, outcome `dismissed`, nobody woken (the
    control plane's waker woke nobody for an ask any reply dismisses, cp/intake.py:1521)."""
    row.state, row.closed, row.outcome, row.updated = "answered", event.at, "dismissed", max(row.updated, event.at)
    row.data.update({"word": "dismissed", "took": None, "text": answer[:REPLY_MAX], "by": by,
                     "by_name": event.actor.name or by, "said_at": event.at.isoformat(), "reply": event.id,
                     "reply_base": event.id})
    ledger.put(row)
    ledger.record(Transition(row.id, event.at, "answered", ASKER.id, ASKER.type, from_state="open", event=event.id,
                             data=given_in(event), verdict="record", rule=DISMISSED,
                             reason=f"{by} replied: {answer[:REPLY_MAX]}. Any reply but `go` or `hold` closes the "
                                    "host-session ask (lifecycle.yml hosts.dismiss), and nobody is woken."))
    return row


def mark_go(board, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Write lifecycle.yml `hosts.go_metadata` on the item of each host session's ask a `go` answered, while the item is
    open, once: each value with `{time}` as the time of the `go` (ISO 8601), what a session's start brief reads to take
    the item next. The control plane stamped metadata `host_go` with that time on the host item (cp/intake.py:2558-2560
    `mirror_asks`, its session_brief.sh the reader). Kept on the ask's row (`data.marked`) with one `hosts.go_marked`
    transition. A write the board refused is said in the list it returns and tried again on the next pass; with writes
    off, or a board that keeps no metadata, nothing is written."""
    if not policy.host_go_metadata or not offers(board, "issues"):
        return []
    out = []
    for r in list(ledger.rows(kind="ask")):
        if str(r.data.get("rule") or "") != HOST_RULE or r.state != "answered" or r.data.get("word") != "go" \
                or r.data.get("marked") or not r.refs:
            continue
        item = ledger.get(r.refs[0])
        if item is None or item.closed is not None:
            continue
        key = r.refs[0].removeprefix("board:")
        at = str(r.data.get("said_at") or "")
        values = {k: str(v).replace("{time}", at) for k, v in policy.host_go_metadata.items()}
        try:
            board.set_metadata(key, values)
        except NotImplementedError:
            return out
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            out.append(f"{key}: the host-session ask's `go` as {', '.join(values)}: {err}")
            continue
        r.data["marked"] = values
        ledger.put(r)
        written = ", ".join(f"{k}: {v}" for k, v in values.items())
        ledger.record(Transition(r.id, now, r.state, ASKER.id, ASKER.type, from_state=r.state,
                                 event=f"{r.id}#go_marked", verdict="record", rule=GO_MARKED,
                                 reason=f"Wrote {written} on {key}, where a session's start brief reads it "
                                        "(lifecycle.yml hosts.go_metadata)."))
    return out


def _record(row: Row, event: Event, why: str, answer: str, by: str, t: Transition, policy: PolicySet,
            ledger: Ledger, record: bool = True) -> None:
    """Keep a heard reply on the ask's row once (`data.heard`), with whom it tells (`_teller`) or why it tells nobody
    (lifecycle.yml `asks.tell.quiet`), and one `ask.reply` transition."""
    heard = list(row.data.get("heard") or [])
    if any(h.get("comment") == event.id for h in heard):
        return
    tell = _teller(row, policy)
    named = [str(m.get("id")) for m in event.data.get("mentions") or [] if m.get("id")]
    q = set(policy.ask_tell_quiet)
    quiet = ("bounds" if why == "bounds" and "bounds" in q else
             "near_miss" if why == "near_miss" and not row.data.get("asked_by") and "near_miss" in q else
             "late_word" if why in ("late", "declined") and t.rule.startswith("command.") and "late_word" in q else
             "mentioned" if tell and tell.get("agent") in named and "mentioned" in q else None)
    heard.append({"comment": event.id, "at": event.at.isoformat(), "by": by,
                  "name": event.actor.name or by, "on": event.ref, "why": why, "text": answer[:REPLY_MAX],
                  "mentions": named, "tell": None if quiet else tell, "quiet": quiet, "told": None})
    row.data["heard"] = heard
    ledger.put(row)
    if record:
        said = "after it was answered" if why == "late" else f"which answers nothing ({why.replace('_', ' ')})"
        ledger.record(Transition(row.id, event.at, row.state, ASKER.id, ASKER.type, from_state=row.state,
                                 event=event.id, data=given_in(event), verdict="record", rule=REPLY_RULE,
                                 reason=f"{by} replied on {event.ref}, {said}: {answer[:REPLY_MAX]}"))


def _teller(row: Row, policy: PolicySet) -> dict | None:
    """Whom a reply to the ask `row` tells (cp/intake.py:1516-1529 `waker`): the agent that asked, by its board id; for
    Mandately's own ask, the agent of the role lifecycle.yml `asks.tell` names; None without one."""
    if row.data.get("asked_by"):
        return {"agent": str(row.data.get("asker_id") or row.data["asked_by"])}
    return {"role": policy.ask_tell} if policy.ask_tell else None


def untold(ledger: Ledger, since: datetime) -> list[tuple[Row, dict]]:
    """(the ask, the heard reply) for each reply said since `since` that tells an agent and has not: a tell the board
    refused is tried again on later passes until then, and one heard while nothing was posted (the watch week) is
    never told late."""
    def untold_of(r: Row) -> list[dict]:
        return [h for h in r.data.get("heard") or []
                if h.get("tell") and not h.get("told") and datetime.fromisoformat(h["at"]) >= since]
    rows = [mine(ledger, r) for r in peek(ledger, "ask") if untold_of(r)]     # one copy a row, for each of its replies
    return [(r, h) for r in rows for h in untold_of(r)]


def told(row: Row, comment: str, how: str, ledger: Ledger) -> None:
    """Keep on the ask's row that the heard reply `comment` was told (`how`: the time, or why nobody was woken)."""
    for h in row.data.get("heard") or []:
        if h.get("comment") == comment:
            h["told"] = how
    ledger.put(row)


def tell_text(row: Row, h: dict) -> str:
    """What the agent told of a heard reply reads: who replied, as the board names them, where, on which ask, the
    replies it takes when the reply took none of them (`off_reply`: a word another reader reads, such as `go` or
    `widen` on a look), and what to do (`WHY`). The control plane's wake (cp/asks.py:266 `wake_text`)."""
    work = row.refs[0].removeprefix("board:")
    asker = "your" if row.data.get("asked_by") else "Mandately's"
    what = str((row.data.get("shape") or {}).get("what") or row.data.get("what") or "")
    who, offers = h.get("name") or h.get("by"), " or ".join(f"`{o}`" for o in offered(row) if h["why"] == "off_reply")
    return f"{who} replied on {h.get('on')} to {asker} ask about {work}: {what}" + \
        (f" It takes {offers}." if offers else "") + f" {WHY[h['why']]}"


# --- an agent's ask to a role (cp/asks.py:29 AGENTS; cp/intake.py:1767-1801, :2238-2251) ----------------------------
def _agent_work(event: Event, policy: PolicySet, ledger: Ledger) -> Row | None:
    """An agent's event that answers an open ask to a role (lifecycle.yml `asks.roles`) on its issue, after the ask:
    a comment of the agent it was asked of (`agent`, the control plane's `agent_replies`), or a run starting there of
    any other agent, the asker given it again or another worker given it (`re-dispatched`: its `run_started`, D6,
    cleared the ask on any worker's run, cp/intake.py:2238-2251). A comment a Mandately tool posted answers nothing here
    (`_to_role`): a plan's is `replanned`'s. The row it closed; None."""
    issue = str(event.data.get("request") or event.ref.split("/runs/", 1)[0]) if event.kind == "run.started" \
        else event.ref
    who = policy.person(event.actor.id)
    if event.kind == "issue.comment":
        r = _to_role(event, who, ledger)
        return r and _agent_answered(r, event.at, "agent", event.id, f"{event.actor.name} answered: "
                                     f"{_line(event)[:REPLY_MAX]}", ledger, who)
    r = next((r for r in _role_asks(issue, event.at, ledger) if who != r.data.get("to")), None)
    return r and _agent_answered(r, event.at, "re-dispatched", event.id, f"{event.actor.name}'s run started on {issue}.",
                                 ledger)


def _role_asks(issue: str, at: datetime, ledger: Ledger) -> list[Row]:
    """The asks to a role open on `issue` before `at`, oldest first."""
    return sorted((r for r in ledger.rows(kind="ask") if r.closed is None and r.state == "open"
                   and r.data.get("to_role") and at > r.opened and f"board:{issue}" in r.refs), key=lambda r: r.opened)


def _to_role(event: Event, who: str, ledger: Ledger) -> Row | None:
    """The open ask to a role that the comment `event` by `who` answers (`_agent_work`): the oldest one asked of them,
    or of no agent by name and `who` an agent other than its asker. None for a comment one of Mandately's tools posted
    (`TOOLS_MARKS`): a plan answers the ask as `re-planned` (`replanned`), never as the agent's reply. STK-5303: on
    8 December 2026 the Conductor's plan on STK-4677 was relayed to the Lander as its reply, "Plan for STK-4677, in
    order:"."""
    if from_tool(str(event.data.get("text") or ""), TOOLS_MARKS):
        return None
    return next((r for r in _role_asks(event.ref, event.at, ledger) if who == r.data.get("to") or not r.data.get("to")
                 and event.actor.type == "agent" and who != r.data.get("asked_by")), None)


def _rest(event: Event, word: str) -> str:
    """What the reply `event` says after the reply it took (`word`): the rest of its line (`_line`) past the reply,
    the head of one that ends in their words (`changes:`), or past its first word (a team's own word, `expedite`),
    then the lines below it. What core.commands `more` reads."""
    lines = [ln for ln in (_unmentioned(ln) for ln in str(event.data.get("text") or "").strip().splitlines()) if ln]
    head, a = (m["head"] if (m := PLACEHOLDER.fullmatch(norm(word))) else norm(word)).rstrip(" :"), norm(lines[0])
    return " ".join([a[len(head):] if a.startswith(head) else a.partition(" ")[2], *lines[1:]])


def _line(event: Event) -> str:
    """A comment's first line without the mentions it starts with: the line a reply is read from."""
    return next((_unmentioned(ln) for ln in str(event.data.get("text") or "").strip().splitlines()
                 if _unmentioned(ln)), "")


def relayed(event: Event, policy: PolicySet, ledger: Ledger) -> Event:
    """`event` as the pass's word readers take it (core.watch `run_once`: the engine, a deputy's escape, the levers,
    a box's and an incident's words, an echo, a `ship`): an agent's comment that answers an open ask to its role
    (`_agent_work`) with one of the replies the ask offers (`takes`) is that ask's word alone, relayed to the asker
    (`woken`), so it reaches them without its text and none reads it again as a command, a lever or a box word. Every
    other reader reads all its lines (an escape line, a learning, a plan, a tool call). New in this shape, the control
    plane's rule: it parsed a person's comment alone as a word (cp/intake.py:1401-1403) and read the agent's reply as
    the ask's answer (:1780-1787). STK-5274: the Conductor's `widen` on STK-5255, an answer to the Lander's ask
    offering `widen` and `split`, was also refused as a command an agent may not say, a `refused` finding nothing
    clears. A person's answer stays a word as well (`repin`, `release`,
    `hold`), and an agent's reply that takes none of the replies (a review's pass), or a comment a Mandately tool posted
    (a plan, which `_to_role` never takes as a reply), is read by every reader."""
    row = _to_role(event, policy.person(event.actor.id), ledger) \
        if event.kind == "issue.comment" and not event.data.get("edited") else None     # as `track` reads it
    return replace(event, data={**event.data, "text": ""}) \
        if row is not None and any(takes(_line(event), o) for o in row.data.get("replies") or []) else event


def replanned(planned: Row | None, event: Event, ledger: Ledger) -> list[Row]:
    """The open asks to a role that a new plan answers (`re-planned`, cp/intake.py:1787-1801): a plan the comment
    `event` added (core.plans `track`) on the ask's own work, or on another issue naming that work as an item. The rows
    it closed."""
    if planned is None:
        return []
    keys = {str(i.get("key") or "").upper() for i in planned.data.get("plan") or [] if i.get("comment") == event.id}
    keys.add(planned.id.removeprefix("board:").upper())
    out = []
    for r in sorted(ledger.rows(kind="ask"), key=lambda r: r.opened):
        if r.closed is None and r.state == "open" and r.data.get("to_role") and event.at > r.opened \
                and r.refs[0].removeprefix("board:").upper() in keys:
            out.append(_agent_answered(r, event.at, "re-planned", event.id,
                                       f"Planned again on {planned.id.removeprefix('board:')}.", ledger))
    return out


def _agent_answered(row: Row, at: datetime, outcome: str, event: str, text: str, ledger: Ledger,
                    by: str | None = None) -> Row:
    """Close the ask to a role as answered by agent work: `outcome` is `agent`, `re-dispatched` or `re-planned`. No
    person said it, so it is no person's answer (core.outcomes, core.metrics count a person's)."""
    row.state, row.closed, row.outcome, row.updated = "answered", at, outcome, max(row.updated, at)
    row.data.update({"word": outcome, "took": None, "text": text, "by": by, "reply": event, "reply_base": event})
    ledger.put(row)
    ledger.record(Transition(row.id, at, "answered", ASKER.id, ASKER.type, from_state="open", event=event,
                             verdict="record", rule="ask.answered", reason=f"{outcome.capitalize()}: {text}"))
    return row


# --- an ask's own issue closed on the board (cp/intake.py:1709-1752 `closed_children`) ------------------------------
def closed_on_board(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Row]:
    """Answer each open ask whose own issue (its sub-issue, `child`) was closed or cancelled on the board after the ask,
    within lifecycle.yml `asks.closed_days` of `now`: answered, outcome `closed`, by whoever the board says closed it,
    the text `<issue> <state> on the board`. The close is no word: nothing moves on the work and nobody is woken (the
    control plane's `wake: None`). Mandately closes an ask's issue only once the ask is over (core.inboxes), so that
    close answers nothing again. Left to their own readers: a time limit's ask, a host session's, and the merge check's,
    which waits for its word whatever its issue's state (cp/intake.py:1720-1723; core.watch `_check_asks`). The asks it
    closed."""
    if policy.ask_closed_days <= 0:
        return []
    since, out = now - timedelta(days=policy.ask_closed_days), []
    for r in list(ledger.rows(kind="ask", open_only=True)):
        child = str(r.data.get("child") or "")
        if r.closed is not None or r.state != "open" or not child or not _reads(r) or r.data.get("change"):
            continue
        issue = ledger.get(f"board:{child}")
        if issue is None or issue.closed is None or issue.closed < r.opened or issue.closed < since:
            continue
        close = next((x for x in ledger.transitions(issue.id) if x.at == issue.closed and x.to_state == issue.state),
                     None)
        by = close.actor if close is not None else "board"
        work = r.refs[0].removeprefix("board:")
        r.state, r.closed, r.outcome, r.updated = "answered", issue.closed, "closed", max(r.updated, issue.closed)
        r.data.update({"word": "closed", "took": None, "text": f"{child} {issue.state} on the board", "by": by,
                       "said_at": issue.closed.isoformat(), "reply": close.event if close is not None else None,
                       "reply_base": base_of(close) if close is not None else None})
        ledger.put(r)
        ledger.record(Transition(r.id, issue.closed, "answered", ASKER.id, ASKER.type, from_state="open",
                                 event=f"{r.id}#closed", verdict="record", rule=CLOSED_RULE,
                                 reason=f"{by} closed {child} on the board ({issue.state}), which answers the ask as "
                                        f"closed. Nothing moves on {work}."))
        out.append(r)
    return out


def asked(ref: str, ledger: Ledger) -> list[Row]:
    """The asks agents raised on issue `ref`, oldest first, open or closed."""
    return sorted((mine(ledger, r) for r in peek(ledger, "ask") if r.data.get("asked_by") and f"board:{ref}" in r.refs),
                  key=lambda r: r.opened)


AGAIN_WORDS = 80                # a person's own words a re-ask names (`answered_before`), cut to this length


def answered_before(row: Row) -> str:
    """What an agent's ask opens with when a person answered the same ask on its issue before (`row`, closed with `by`,
    found by `asking`): whose answer, the reply and when, as the shipper's re-ask says it (core.shipper
    `_asked_before`). Its question then differs from the one answered, so core.health `_asked_again` passes by a second
    ask the answer needed (an answer that was no verdict, STK-5301) and still finds an ask posted again with no answer
    between (STK-5712). The reply it took (`said_word`), else the person's own words, on one line and cut."""
    if answer_of(row) is not None or row.state == "held":
        said = f"said `{said_word(row)}`"
    else:
        words = " ".join(str(row.data.get("text") or row.data.get("word") or "").replace("`", "'").split())
        said = f'answered "{words if len(words) <= AGAIN_WORDS else words[:AGAIN_WORDS - 3].rstrip() + "..."}"'
    at = row.closed.astimezone(timezone.utc)
    return f"Asked again: {row.data['by']} {said} to the same ask at {at.day} {at:%B %H:%M} UTC. "


def asking(rows: list[Row], what: str) -> list[Row]:
    """The agents' asks among `rows` (`asked`, one issue's) that ask `what`: as it was asked, or opening with
    `answered_before` for an answer among them, built whole and compared (`norm`), never parsed, so a third asking
    finds the second."""
    done = [r for r in rows if r.closed is not None and r.data.get("by")]
    forms = {norm(what), *(norm(answered_before(b) + what) for b in done)}
    return [r for r in rows if norm(str(r.data.get("what") or "")) in forms]
