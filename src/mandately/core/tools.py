# SPDX-License-Identifier: BUSL-1.1
"""The twelve tools of Mandately's MCP server (core.mcp), for what only the agent can do (STK-2675, STK-2733, STK-2686,
STK-2684, STK-2685, STK-3053, STK-4543, STK-4843).

    brief    the issue's bounds and the team's rules for it; again after a compaction
    bounds   whether each of some paths may change: inside the issue's consent, outside it, or the owner's go
    ask      a person's decision, asked on the issue in the one ask shape, refused unless it is clear (core.asks); one
             the rows of lifecycle.yml `asks.reach` keep on the page waits on the stack's Inbox, where the server
             holds the stack's ledger; `to` asks a role `asks.roles` names instead, agent work that no person is asked;
             an ask filed as the work's own sub-issue goes into the work's `after` in the same call (STK-5801)
    step     a piece only a person can do, filed as a step for them (core.steps), never with a secret in it: an
             unassigned sub-issue that names its person, so it shows on their Inbox and runner and never in their
             board Inbox, which holds asks only (STK-3435); with `blocks`, what waits on it, a rule may ask them at
             once (core.reactions `step.blocks`)
    note     the agent's end note on its issue: what it did, what it checked, what is still unchecked; and, with
             `waits_on`, what the work waits on, in its waits_on mark as the doctor's `wait` records it (core.heals
             `_wait`, core.waits `write`): the answer to a time limit's wake, which the `stalled` table reads
             (core.timeouts, STK-5309)
    propose  a change to a skill or a doc (a file under skills/ or docs/), as a pull request naming the issue
    inbox    what waits on a person (the owner unless one is named): their open asks, each exception's marked with
             its kind (core.zoom), their open steps, the issues waiting for their release, and the issues in their
             inbox that are neither an ask nor a step (core.intake); then, apart, the reads of the last days
    review   the Reviewer's review of a change at one commit, on its issue: pass, or changes with the findings;
             the Steward's too, when sensitive.yml names one (core.steward)
    plan     a released request split into items, each a sub-issue for one role of the register (core.plans); only
             the agent of a role that may plan files one, and the watch gives the items to agents (core.dispatch);
             before its release, the Planner's draft of the request's playbook, class, kind and consent instead, which
             binds once a person who may release confirms it (STK-3073); and new work the run found (a follow-up, a
             defect, a new request), filed with the `## Consent` block the call's values make, refused while a line
             its class needs is missing, so a person's release agrees to it as filed (`request`, STK-3326); and the
             matrix of a breakdown, each cell of the rows its outcome item owns an item's key or `n/a: <reason>`, in
             its project's columns (`matrix`, STK-3605). In a phase whose own rows read the matrix (an epic's
             `shape`), the items are filed before its release, and wait for it
    explain  why the rows and the control plane differed on the issue, recorded on the watch's ledger beside the
             comparison: the record the widening on evidence counts (core.proposals `explain`)
    heal     the doctor's hand: a finding that went on to a role sorted by that role's agent, on the watch's ledger and
             the board (core.heals `sort`): a real wait recorded, an act its heals.yml row lets a role do by hand, or
             a person's piece or a defect said for the digest. Only the agent of a role that may `heal` calls it, from
             its run on the finding's issue; the tool refuses what the row does not let it do, a person's step, a hold
             a person set and a person's word (STK-4543)
    rerun    the failed jobs of the agent's change, red at its head, run again by the Integrator, while that commit has
             re-runs left (lifecycle.yml `change.reruns`, core.integrator `asked_rerun`): kept on the watch's ledger as
             the mark `rerun-ask:<ref>`, taken on its next pass, so a flaky red needs no person's step (STK-4843)

They are the second of three layers that bind an agent to the team's rules. The first is the system's: the issue in
every run, the board's assignment and run records, and the rules enforced at release, dispatch and the merge check.
The last is the agent's short instructions (core.agents). An agent decides whether to call a tool, so nothing that
matters depends on one: the merge check decides the merge.

Each tool reads the issue live from the board (`Board.history`) and replays it through the engine (core.brief), with
the rules merged on main. They speak once the rules are on (the board connection's `writes: true`); in the watch week
each says the rules are not on and does nothing. The writing tools (ask, step, note, review, plan) post as the account the run
holds (Multica's daemon gives each run its agent's token) and only on the issue of that run, when a board runtime
started it.

`inbox` reads the ledger alone, the one `mand watch` keeps (`Context.ledger`; `mand mcp` opens the state folder's
ledger.db only when it is already there), and never the board: the Chief of staff's read of what waits on a person, as
the watch's last pass recorded it. The reads a depth or a zoom made (core.zoom) follow for anyone who holds `release`,
under `Reads:`, never counted as asks: what waits stays "nothing" when only reads are there. `explain` writes to that
ledger alone, and posts nothing.

The tools whose record is that ledger alone (KEPT: `explain`, `heal`, `rerun`) write it directly only where the server
holds it. An agent's run never does: its container reaches the board, never the stack's database (STK-4971: the
doctor's three `heal` calls were each refused for want of a ledger). There each makes the checks it can from the board
alone, then posts the call on its issue in one fixed shape (`_send`), the way `ask`, `review` and `plan` post what the
watch then records (core.asks `track`, the review core.engine reads, core.plans `track`). The watch's pass keeps the
call as it records the comment, from an agent's login alone (`heard`), and runs it as that agent on the issue the
comment is on, with its own ledger and board, once every board write is on (`answer`): the same tool, so the same
checks, and its answer said on the issue. A session a person started has no run to answer for, so there the tool
refuses as before.

Knowledge comes in through one door: `propose` opens a pull request through the git connection (`Forge.propose`), and
the merge check decides it like any other change; nothing writes a skill or a doc on main directly. The agent of a role
that may `heal` also proposes the team's heals.yml through it (HEALS): the rule row a request asks for, such as one
core.repeats files for a class that keeps coming back (lifecycle.yml `repeats`).
"""
from __future__ import annotations

import hashlib
import inspect
import json
import posixpath
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Mapping

from mandately.adapters.base import PartlyFiled, WritesOff, offers
from mandately.core import asks, brief, checks, closing, commands, consent, deputies, engine, heals, intake, metrics
from mandately.core import permits, plans, proposals, repeats, review
from mandately.core import selection, spend, steward, zoom
from mandately.core import playbooks as core_playbooks
from mandately.core import roles as core_roles
from mandately.core import steps as core_steps
from mandately.core import waits as core_waits
from mandately.core.events import Actor, Event
from mandately.core.ledger import Transition
from mandately.core.lines import and_list, or_list
from mandately.core.mcp import Result, Tool
from mandately.core.policy import ALONE, RULES, PolicySet, lifts_hold
from mandately.evidence import redact

KEY = r"^[A-Za-z][A-Za-z0-9]*-[0-9]+$"
OFF = ("Mandately's rules are not on in this repository yet: it is the watch week, and Mandately only records. Work "
       "as your team does.")
AGAIN = "If your conversation is compacted, call brief again."
TITLE = "Start your pull request's title with {key}, so a `go` on {key} counts for it."   # STK-3065


@dataclass
class Context:
    """What the tools need: the rules merged on main, the board, and this process's environment."""
    policy: PolicySet
    board: object                       # adapters.base.Board: comment (ask, note, plan); the `issues` capability's
                                        # file_step (step) and file_issue (plan)
    env: Mapping[str, str] = field(default_factory=dict)
    repo: str | None = None             # the repository the rules are in (owner/name), for `bounds`
    branch_issue: str | None = None     # the issue the checkout's branch names, when a call names none
    on: bool = False                    # the rules are on: the board connection's `writes: true`
    forge: object | None = None         # adapters.base.Forge, with propose (propose); None without a git connection
    no_forge: str | None = None         # why there is none, for propose's refusal
    ledger: object | None = None        # core.ledger.Ledger the watch keeps, for inbox; None: inbox has nothing to read
    no_ledger: str | None = None        # why there is none, for inbox's refusal
    roles: list | None = None           # core.roles.Role: the team's register, for plan; None: the default pack's
    keys: list[str] | None = None       # the key names keys.yml lists, for plan's draft; None or []: nothing to check
    now: datetime | None = None         # the time inbox reads its reads at; None: the clock's
    control: str | None = None          # the control issue (connections.yml `control`): words said there for an issue
                                        # count for it, as on the watch (core.brief `said_for`)
    actor: Actor | None = None          # whose call the watch runs (`answer`): the agent that sent it, in place of the
                                        # board's run
    folders: tuple = ()                 # the repositories `review` reads a commit in (core.review `engine_lines`)

    def register(self) -> list:
        """The role register `plan` reads: who may plan, and the roles that take items."""
        return core_roles.pack() if self.roles is None else self.roles

    def issue(self, args: dict) -> str:
        key = (args.get("issue") or self.branch_issue or "").upper()
        if not key:
            raise Refused("Name your issue, like WX-12: the issue your board gave you.")
        return key

    def read(self, key: str):
        """(the issue's row, its replayed ledger); Refused when the board has no such issue. A run reaches the board and
        never the watch's ledger, so this replays the board as the watch reads it (core.brief `read`, STK-3219): the
        issue with its ancestors, so a release of a request counts for its items; the words said on the control issue
        for any of them (`said_for`); a word said for them on any other issue, through the echo the watch posted on
        each issue it names (core.echo `replayed`); the Reviewer's answer to the proposal the watch posted
        (core.delegation `replayed`); and the words people gave on the stack's page, which the board never sees: through
        the echo the watch posted on the issue each was given on (core.echo `unfolded`, STK-4058), and, where the
        watch's ledger is at hand, from that ledger too (`page_words`), each counted once."""
        row, ledger = brief.read(self.board, key, self.policy, self.register(), ledger=self.ledger,
                                 control=self.control)
        if row is None:
            raise Refused(f"Your board has no issue {key}. Name the issue your board gave you.")
        return row, ledger

    def who(self, key: str) -> Actor | None:
        """The agent whose run this is, when a board runtime started it on `key`; Refused when it started it on another
        issue. None in a session a person started. The agent that sent a call, where the watch runs it (`actor`)."""
        if self.actor is not None:
            return self.actor
        actor = self.board.current_run(key, self.env)
        if actor is not None and actor.id.startswith("multica-task:"):
            raise Refused(f"This run is not on {key}. Post only on the issue your board gave you.")
        return actor

    def members(self, people: list[str]) -> list[str]:
        """The board's ids for those of `people` (as the rules name them) who are members of the board."""
        ids = {self.policy.person(a.id): a.id for a in self.board.people() if a.type == "person"}
        return [ids[p] for p in people if p in ids]


class Refused(Exception):
    """A call the tool turns down: the message says why and what to do; nothing was posted."""


class Again(Refused):
    """A write the board refused, with nothing recorded: the call can be made again as it is (`answer` keeps it)."""


def _guard(run):
    def wrapped(ctx: Context, args: dict) -> Result:
        if not ctx.on:
            return Result(OFF, {"on": False})
        try:
            return run(ctx, args)
        except Refused as e:
            return Result(str(e), {"refused": str(e), **({"again": True} if isinstance(e, Again) else {})}, error=True)
    return wrapped


def _secret(*texts: str | None) -> list[str]:
    return sorted({k for t in texts if t for k in redact.text(t)[1]})


# --- brief ------------------------------------------------------------------------------------------------------------
def _brief(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    data = {**brief.facts(key, row, ctx.policy, ledger), "title_starts_with": key}     # the issue page draws the same
    return Result(brief.brief_text(key, None, row, ctx.policy, ledger) + " " + TITLE.format(key=key) + " " + AGAIN,
                  data)


# A path outside the consent that its scope does not bind (classes.yml `consent_scope: held`, policy `scope_binds`)
UNBOUND = ("Your rules bind scope only on the paths that need the owner's go, so the merge check does not fail on it. "
           "Name it in your note.")
# A path outside the consent that its scope binds: the merge check asks for the line itself (core.gate), once, naming
# it; an agent never asks a person to post or widen a consent block (STK-3326)
OUTSIDE = ("If the change needs it, the merge check fails on it and asks a person who may release for that line "
           "itself: do not ask for it, say in your note why the change needs it.")


# --- bounds -----------------------------------------------------------------------------------------------------------
def _bounds(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    c = engine.consent_of(key, ctx.policy, ledger) or consent.Consent()      # as the merge check reads it
    repo = args.get("repo") or ctx.repo
    if repo is None and c.scope:
        named = {r for r, _ in c.scope}
        if len(named) > 1:
            raise Refused(f"{key}'s consent names {len(named)} repositories. Name the one these paths are in.")
        repo = next(iter(named))
    out, lines = [], []
    for path in dict.fromkeys(p.strip().removeprefix("./") for p in args["paths"]):
        inside = c.covers(repo or "", path) or bool(ctx.policy.free([path], repo))   # sensitive.yml `free_paths`
        go = bool(ctx.policy.sensitive([path], repo))
        verdict = "owner_go" if go else "inside" if inside else "outside"
        out.append({"path": path, "verdict": verdict, "in_consent": inside, "owner_go": go})
        lines.append(f"{path}: " + {
            "inside": "inside the consent, you may change it.",
            "outside": f"outside {key}'s consent. " + (UNBOUND if not ctx.policy.scope_binds([path], repo) else
                                                         OUTSIDE),
            "owner_go": "always needs the owner's go" + ("" if inside else f", and it is outside {key}'s consent") +
                        ". A change to it waits for that go at the merge." + ("" if inside else " " + OUTSIDE)}[verdict])
    if c.scope is None:
        lines.append(f"{key} has no scope line, so only your rules' sensitive paths bound it.")
    lines.append("The merge check on the pull request checks the change against these and decides the merge.")
    return Result("\n".join(lines), {"issue": key, "repo": repo, "paths": out})


# --- ask --------------------------------------------------------------------------------------------------------------
def _ask(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    rec = args.get("recommended") or "none"
    role = (args.get("to") or "").strip() or None
    ask = asks.Ask(ref=key, needs=args["kind"], who=[], what=args["question"].strip(), why=args["why"].strip(),
                   options=[(o["reply"].strip(), o["does"].strip()) for o in args["options"]],
                   recommended=rec.strip(), if_no_answer=args["if_no_answer"].strip(),
                   none_because=(args.get("why_no_recommendation") or "").strip() or None if rec == "none" else None,
                   details=(args.get("details") or "").strip() or None, tool=True, same=bool(args.get("same")))
    wrong = asks.problems(ask)
    if wrong:
        raise Refused(f"Refused, nothing posted: {'; '.join(wrong)}. Fix it and call ask again.")
    leak = _secret(ask.text())
    if leak:
        raise Refused(f"Refused, nothing posted: the ask holds what looks like a credential ({', '.join(leak)}). "
                      "Never write a secret on the board: name it instead.")
    kept = asks.asked(key, ctx.ledger) if ctx.ledger is not None else []     # a quiet ask is on the watch's alone
    alike = asks.asking([*asks.asked(key, ledger), *kept], ask.what)
    same = [r for r in alike if r.closed is None]
    if same:
        return Result(f"An equal ask is open on {key} since {same[0].opened:%d %B %H:%M} UTC. Nothing was posted: it "
                      "waits for the reply.", {"issue": key, "posted": None, "open": same[0].id})
    # a person answered it before (an answer that was no verdict needs a second ask, STK-5301): it opens by naming that
    # answer, so its question is not the one answered (core.asks `answered_before`, health `_asked_again`, STK-5712)
    done = max((r for r in alike if r.closed is not None and r.data.get("by")), key=lambda r: (r.closed, r.id),
               default=None)
    if done is None:
        return _ask_posted(ctx, key, row, ledger, ask, role)
    said = asks.answered_before(done)
    res = _ask_posted(ctx, key, row, ledger, replace(ask, what=said + ask.what), role, ask.what)
    return Result(f"{res.text} A person answered the same question before, so your ask opens with that answer: "
                  f"{said.strip()}", {**(res.data or {}), "asked_again": {
                      "row": done.id, "by": done.data["by"], "reply": asks.said_word(done) or None,
                      "at": done.closed.isoformat()}})


def _ask_posted(ctx: Context, key: str, row, ledger, ask: asks.Ask, role: str | None, title: str | None = None
                ) -> Result:
    """Post `ask` as `_ask` checked it: to a role (`_ask_role`), quiet on the watch's ledger (`_ask_quiet`), on the
    issue, or on its own ask issue titled with the question as the agent asked it (`title`, else `ask.what`)."""
    if role:
        return _ask_role(ctx, key, ask, role)
    who = asks.whose(key, ask.needs, ctx.policy, ledger)
    # one person: people.yml `ask_to` (its `filer`: who filed or released the root issue; `answered`: who answered the
    # last such ask on it), else the owner
    person = asks.person_for(ctx.policy, ask.needs, who, key, ledger)
    got, decided = asks.reach(ctx.policy, ask, ledger)     # the board's replay: its class, its proposal (STK-3557)
    unkept = got == "page"
    if unkept and ctx.ledger is not None:
        return _ask_quiet(ctx, key, ask, who, person, asks.note(decided))
    ids = ctx.members([person] if person else [])
    deputy = deputies.routed(ctx.policy, ledger, person, ask.needs, row.impact if row is not None else None, key)
    if deputy is not None and ctx.ledger is not None and deputies.back(ctx.ledger, deputy) is not None:
        deputy = None                           # set back after an escape, on the watch's ledger
    if deputy is not None:                      # its person's deputy holds it on the board (core.deputies)
        ids = deputies.board_ids(ctx.board, ctx.policy, deputy) or ids
    if not ids:
        raise Refused(f"Refused, nothing posted: nobody who decides this is on the board ({', '.join(who) or 'nobody'}"
                      f" holds `{ask.needs}`). Tell the person you work with.")
    ctx.who(key)
    holder = row.data.get("assignee") if row is not None and row.data.get("assignee_type") == "person" and \
        deputy is None else None
    if holder is not None and ctx.policy.person(str(holder)) == person:
        comment, on = ctx.board.comment(key, ask.text()), key       # their own work: asked on it
    elif not asks.files(ctx.board, ctx.policy):
        comment, on = ctx.board.comment(key, ask.text(), mention=ids), key
    else:                                               # its own sub-issue, assigned to them (core.asks `on_child`)
        posted = asks.on_child(ctx.board, ctx.policy, key, person, ids[0], title or ask.what,
                               replace(ask, about=key).text(), deputy is not None)
        comment, on, nobody = posted.comment, posted.child, posted.unassigned
        # the ask in the work's `after` in the same call (core.heals `after_with`), so the work waits for its answer
        # (STK-5801: before, a heal put it there after a finding, 11 times in the 14 days to 2026-12-14). A write the board
        # refused is said in the answer and the ask stays posted, never lost or posted twice; the heal is its net
        try:
            ctx.board.set_metadata(key, {(mark := core_waits._marks(ctx.policy)["after"]):
                                         (value := heals.after_with(row, ctx.policy, [on]))})
            after = Result(f" {on} is in {key}'s `{mark}` now ({value}): {key} waits for its answer.", {"after": value})
        except Exception as err:  # noqa: BLE001 - NotImplementedError included: a board that cannot set metadata
            after = Result(f" The board did not take {on} into {key}'s `{mark}` ("
                           f"{(why := str(err) or 'this board cannot set metadata')}); name it in your note's "
                           f"`waits_on` (answered {on}), so {key} waits for its answer.", {"after_unset": why})
        if comment is None:
            raise Refused(f"Filed {on} for {person}, but the board did not take the ask on it"
                          f"{' or the assignment' if nobody else ''}. Tell the person you work with; do not call ask "
                          "again." + after.text)
    posted = (f" Your rules keep this ask off the board ({asks.note(decided)}), but this server holds no stack's "
              "ledger to keep it on, so it was posted on the board.") if unkept else ""
    given = "unassigned, as the board refused to assign it to them, so its comment names them" \
        if on != key and nobody else "assigned to them"
    return Result(f"Asked {person} on {on}, a sub-issue of {key} {given}. The reply comes as a comment "
                  f"there, and brief shows it; Mandately wakes you on {key} when it comes. End your run, or go on "
                  "with work that does not depend on the answer." + after.text + posted if on != key else
                  f"Asked {person} on {key}. The reply comes as a comment on the issue, and brief shows it. "
                  "End your run, or go on with work that does not depend on the answer." + posted,
                  {"issue": key, "posted": comment, "who": [person], "on": on,
                   **({"unassigned": True} if on != key and nobody else {}), "replies": [r for r, _ in ask.options],
                   **(after.data if on != key else {})})


def _ask_quiet(ctx: Context, key: str, ask: asks.Ask, who: list[str], person: str | None, why: str) -> Result:
    """An ask the rows of lifecycle.yml `asks.reach` keep on the page (`why`, the deciding row, core.asks `note`):
    opened on the watch's ledger (`ctx.ledger`) quiet and posted nowhere, as the watch opens one (core.watch `_post`,
    core.asks `Posted` quiet), so the person who decides sees it on the stack's Inbox and answers it there, and the
    watch posts it once a row says `inbox` (core.watch `_reread`). The control plane posted an agent's ask of any kind
    (agents/_ask.md:25-27, cp/asks.py:203-247 `open_child`): the rows' `agent_ask` says so. Where this server holds no
    such ledger, `_ask` posts it on the board as any other ask and says so: an ask on the board is better than none."""
    agent = ctx.who(key)
    now = ctx.now or datetime.now(timezone.utc)
    raised = Event("board", "ask.tool", now, key, agent or asks.ASKER,
                   id=f"tool:{key}:{hashlib.sha256(asks.norm(ask.what).encode()).hexdigest()[:12]}")
    quiet = replace(ask, who=list(who))
    row = asks.opened(quiet, raised, "ask.agent", asks.Posted(None, quiet=True, why=why), now, ctx.ledger,
                      data={"asked_by": ctx.policy.person(agent.id) if agent else "a session", "what": ask.what,
                            "replies": ask.replies, "recommended": ask.recommended,
                            "asker_id": agent.id if agent else None, **({"same": True} if ask.same else {})})
    return Result(f"Asked {person or ', '.join(who) or 'nobody'} on the stack's Inbox, not on the board: your rules "
                  f"keep this ask off it ({why}). The person who decides answers it "
                  f"there, and Mandately wakes you on {key} when they do. Do not ask again: end your run, or go on "
                  "with work that does not depend on the answer.",
                  {"issue": key, "posted": None, "who": list(who), "on": None, "quiet": True, "open": row.id,
                   "replies": ask.replies})


def _ask_role(ctx: Context, key: str, ask: asks.Ask, role: str) -> Result:
    """An ask to a role lifecycle.yml `asks.roles` names (the control plane's ask `to: conductor`, cp/asks.py:29): agent
    work, never a person's. It is posted on the issue through the board's `wake`, which starts that role's agent's run
    (the way core.intake wakes classes.yml `consent_fix`'s), and files no ask issue. Refused for a role the rules do not
    name, one no agent on the board acts as, or a board that cannot wake one."""
    named = list(ctx.policy.ask_roles)
    found = next((r for r in named if r.lower() == role.lower()), None)
    if found is None:
        let = f"only {or_list(named)}" if named else "no role"
        raise Refused(f"Refused, nothing posted: your rules let an agent ask {let} (lifecycle.yml `asks.roles`), so "
                      f"{role} cannot be asked. A decision only a person takes: leave `to` out.")
    agent = core_roles.agent_id(ctx.board, ctx.register(), found)
    if agent is None or not offers(ctx.board, "runs"):
        why = f"no agent on your board acts as {found}" if agent is None else "this board cannot wake an agent"
        raise Refused(f"Refused, nothing posted: {why}. Tell the person you work with.")
    ctx.who(key)
    comment = ctx.board.wake(key, agent, replace(ask, to_role=found).text())
    return Result(f"Asked {found} on {key}: agent work, so no person is asked. {found}'s next comment on {key} answers "
                  f"it, and so do a new run on {key}, yours or another worker's, and a new plan for it. End your run.",
                  {"issue": key, "posted": comment, "to": found, "on": key, "replies": ask.replies})


# --- step -------------------------------------------------------------------------------------------------------------
def _step(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    _, ledger = ctx.read(key)
    leak = _secret(args["do"], args.get("run"), args.get("expect"), args.get("returns"))
    if leak:
        raise Refused(f"Refused, nothing filed: the step holds what looks like a credential ({', '.join(leak)}). The "
                      "command reads its secret on the person's machine: name it, never write it.")
    if not offers(ctx.board, "issues"):
        raise Refused("Refused, nothing filed: this board cannot file a step. Tell the person you work with.")
    filer = ctx.board.file_step
    blocks = _blocks(args.get("blocks"))
    # none named: where its asks go where `ask_to` names `filer` (core.asks `for_work`, STK-5344), else the owner
    person = ctx.policy.person(args["person"]) if args.get("person") else asks.for_work(ctx.policy, None, key, ledger)
    people = [person] if person else [p for p in ctx.policy.owner if not ctx.policy.is_agent(p)]
    named = {*ctx.policy.owner, *(p for held in ctx.policy.roles.values() for p in held)}
    if person and (ctx.policy.is_agent(person) or person not in named):
        raise Refused(f"Refused, nothing filed: {args['person']} is not a person your rules name.")
    ids = ctx.members(people)
    if not ids:
        raise Refused(f"Refused, nothing filed: {', '.join(people) or 'nobody'} is not on the board.")
    ctx.who(key)
    marks = _step_marks(ctx, args)
    reply = (args.get("reply") or "done").strip()
    run = (args.get("run") or "").strip()
    lines = ["## Step", f"do: {args['do'].strip()}"]
    if run:
        # one line the shell reads, as the runner reads it back (core.steps `parse`, `unreadable`): a command of
        # several lines was filed in backticks and read back as its first line with a stray backtick (STK-4837)
        if len(run.splitlines()) > 1:
            raise Refused(f"Refused, nothing filed: `run` is one line, and this one has {len(run.splitlines())}. Join "
                          "the commands with `&&`, and put any note for the person in `do`.")
        lines.append(f"run: `{run}`" if "`" not in run else f"run: {run}")
        command = core_steps.parse("\n".join(lines)).command
        given = run[1:-1].strip() if len(run) >= 2 and run[0] == run[-1] == "`" else run
        if command != given:            # a command with a backtick in it is filed bare, and loses its backslashes
            raise Refused(f"Refused, nothing filed: the runner would read `run` back as {command!r}, not as given. "
                          "Write it without backticks in it (`$(...)` for a command's output) and file the step again.")
        wrong = core_steps.unreadable(command)
        if wrong:
            raise Refused(f"Refused, nothing filed: the shell cannot read `run` ({wrong}), so the person's runner "
                          "would refuse it. Fix the command and file the step again.")
        why = core_steps.refused(command, ctx.policy.step_refuse)      # lifecycle.yml `step.refuse` (STK-4984)
        if why:
            raise Refused(f"Refused, nothing filed: in `run`, {why} Then file the step again.")
    expect = (args.get("expect") or "").strip()
    if expect:
        lines.append(f"expect: {expect}")
    files = _returns(args.get("returns"), run)
    if files:
        lines.append(f"returns: `{', '.join(files)}`")
    # with `expect`, the reply word alone leaves the step open (core.steps `lacks`), so the footer asks for the output
    shows = f" with the output that shows {f'`{expect}`' if '`' not in expect else expect}" if expect else ""
    if args.get("action"):
        lines.append("action: yes")             # it does the work's action (core.steps `does_action`, core.closing)
    lines += [f"reply: {reply}", "", f"For {key}. Reply `{reply}`{shows} when it is done, or `failed` with what "
              "happened."]
    if files:
        lines.append(core_steps.sends_back(", ".join(files), key, key))     # read by its person, as the reply line
    # filed unassigned, naming its person (Board `file_step`): it is a row of their Inbox, never an assignment
    ref = filer(key, ids[0], args["do"].strip()[:120], "\n".join(lines), **({"blocks": blocks} if blocks else {}),
                **({"metadata": marks} if marks else {}))
    back = f" After a run that worked, their runner attaches {', '.join(files)} to {key}." if files else ""
    names = selection.marks_of(ctx.policy)
    after, day = marks.get(names["after"]), marks.get(names["until"])
    waits = [*([f"after {after}" + ("'s code is live" if marks.get(names["after_kind"]) else "")] if after else []),
             *([f"from {day}"] if day else [])]
    shows = f"It shows in their Inbox and on their runner {' and '.join(waits)}" if waits else \
        "It shows in their Inbox"
    return Result(f"Filed {ref} for {people[0]}: {args['do'].strip()} {shows}, and closes on their "
                  f"`{reply}`.{back}",
                  {"issue": key, "step": ref, "person": people[0], "reply": reply,
                   **({"returns": files} if files else {}), **({"action": True} if args.get("action") else {}),
                   **({"after": after} if after else {}), **({"after_kind": "code"} if marks.get(names["after_kind"])
                                                             else {}), **({"day": day} if day else {})})


def _step_marks(ctx: Context, args: dict) -> dict[str, str]:
    """The marks a step waits on, as work's (core.steps `waiting`): `after`, its issue keys; `after_kind`, `code`; and
    `day`, the pack's `until` mark. Refused: an `after` that names no issue, an `after_kind` with no `after`, a day no
    calendar has, and a `do` that opens with a condition (lifecycle.yml `step.conditions`) with neither mark."""
    names = selection.marks_of(ctx.policy)
    after = (args.get("after") or "").strip()
    keys = list(dict.fromkeys(checks.ISSUE.findall(after.upper())))
    if after and not keys:
        raise Refused(f"Refused, nothing filed: `after` names no issue ({after}). Name the issues the step waits for "
                      "by their keys, like WX-12, WX-13.")
    if args.get("after_kind") and not keys:
        raise Refused("Refused, nothing filed: the step waits for the code of no issue. Give it `after` with the "
                      "issues whose code it waits for, or leave `after_kind` out.")
    day = (args.get("day") or "").strip()
    try:
        day = date.fromisoformat(day).isoformat() if day else ""
    except ValueError:
        raise Refused(f"Refused, nothing filed: `day` is {day}, which is no day on the calendar. Write it as "
                      "YYYY-MM-DD, like 2026-12-20.") from None
    if not keys and not day:
        why = core_steps.conditioned(args["do"].strip(), ctx.policy.step_conditions)   # lifecycle.yml `step.conditions`
        if why:
            raise Refused(f"Refused, nothing filed: {why} Then file the step again.")
    return {**({names["after"]: ", ".join(keys)} if keys else {}),
            **({names["after_kind"]: str(args["after_kind"])} if keys and args.get("after_kind") else {}),
            **({names["until"]: day} if day else {})}


def _returns(raw: str | None, run: str) -> list[str]:
    """The files a step sends back (core.steps `returned`), checked as the runner reads them: only with a command, at
    most MAX_RETURNS, each a file's path, never a folder or a pattern, as the person's card names each one."""
    files = core_steps.returned(raw)
    if not files:
        return []
    if not run:
        raise Refused("Refused, nothing filed: `returns` names files a command makes, and this step has no `run`.")
    if len(files) > core_steps.MAX_RETURNS:
        raise Refused(f"Refused, nothing filed: `returns` names {len(files)} files, and a step sends back at most "
                      f"{core_steps.MAX_RETURNS}. Make the command pack them into one, such as `tar -czf out.tgz ...`.")
    for f in files:
        if f.endswith("/") or any(c in f for c in "*?[]`\n") or f in (".", "..", "~"):
            raise Refused(f"Refused, nothing filed: `returns` takes files by their path, and `{f}` is a folder or a "
                          "pattern. Name each file, or make the command pack them into one.")
    return files


def _blocks(raw: str | None) -> str | None:
    """A step's `blocks`, as its board metadata holds it: `live`, or the issue keys that wait on it ("WX-8, WX-9")."""
    words = [w.upper() for w in str(raw or "").replace(",", " ").split()]
    if not words:
        return None
    if words == ["LIVE"]:
        return "live"
    if not all(checks.ISSUE.fullmatch(w) for w in words):
        raise Refused("Refused, nothing filed: `blocks` takes the keys of the issues that wait on the step, such as "
                      "WX-12, or `live` when the running system needs it.")
    return ", ".join(dict.fromkeys(words))


# --- note -------------------------------------------------------------------------------------------------------------
def _note(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    waits_on = " ".join(str(args.get("waits_on") or "").split())
    fix = " ".join(str(args.get("class_fix") or "").split())
    if fix and review.fix_of(f"Class fix: {fix}") is None:
        raise Refused(f"Refused, nothing posted: `class_fix` opens with one of {', '.join(review.FIXES)}, then what it "
                      "covers beyond the times its request listed.")
    texts = [args["summary"], waits_on, fix, *args.get("changed", []), *args.get("checked", []),
             *args.get("unchecked", [])]
    leak = _secret(*texts)
    if leak:
        raise Refused(f"Refused, nothing posted: the note holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    agent = ctx.who(key)
    parts = [f"Note from {agent.name if agent else 'a session'}: {args['summary'].strip()}"]
    try:                                        # the doctor's `wait`, on the issue itself (core.heals `_wait`)
        parts += [heals._wait(SimpleNamespace(data={"issue": row}), SimpleNamespace(
            board=ctx.board, policy=ctx.policy, ledger=ledger, now=ctx.now or datetime.now(timezone.utc)),
            waits_on)] if waits_on else []
    except heals.Refusal as e:
        raise Refused(f"Refused, nothing posted: {e}") from e
    except heals.Failed as e:
        raise Again(f"Your board refused the write ({e}). Nothing was posted: call note again.") from e
    parts += [f"Class fix: {fix}"] if fix else []      # its own line, which core.review `fix_of` reads
    for title, items in (("Changed", args.get("changed")), ("Checked", args.get("checked")),
                         ("Not checked", args.get("unchecked"))):
        if items:
            parts.append(f"{title}:\n" + "\n".join(f"- {i.strip()}" for i in items))
    comment = ctx.board.comment(key, "\n\n".join(parts))
    return Result(f"Your note is on {key}." + (f" {parts[1]}" if waits_on else ""),
                  {"issue": key, "posted": comment, **({"waits_on": parts[1]} if waits_on else {})})


# --- propose ----------------------------------------------------------------------------------------------------------
DOORS = ("skills", "docs")          # the folders knowledge comes in through
HEALS = f"{RULES}heals.yml"         # the rules file a role that may heal proposes too: a heal row (core.heals `sort`)


def _door(path: str) -> str:
    """`path` normalised, when it names a file under one of DOORS, or HEALS (`_propose` checks who may); else
    Refused."""
    raw = path.strip()
    if raw.startswith("/") or "\\" in raw or ".." in raw.split("/") or any(ord(ch) < 32 for ch in raw):
        raise Refused(f"Refused, nothing proposed: {raw} leaves your repository's folders. Name a file under "
                      "skills/ or docs/, like skills/review/SKILL.md.")
    p = posixpath.normpath(raw)
    if p == HEALS:
        return p
    top = p.split("/", 1)[0]
    if top not in DOORS:
        raise Refused(f"Refused, nothing proposed: {p} is outside skills/ and docs/. A proposal changes a skill or a "
                      "doc; change other files in your issue's own pull request.")
    if p == top or raw.endswith("/"):
        raise Refused(f"Refused, nothing proposed: {raw} names a folder. Name the file to change, like "
                      "skills/review/SKILL.md.")
    return p


def _propose(ctx: Context, args: dict) -> Result:
    path = _door(args["path"])
    leak = _secret(args["text"], args["why"])
    if leak:
        raise Refused(f"Refused, nothing proposed: the text or the why holds what looks like a credential "
                      f"({', '.join(leak)}). Name a secret, never write it.")
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    if not offers(ctx.forge, "propose"):
        raise Refused(f"Refused, nothing proposed: {ctx.no_forge or 'your git connection cannot open a pull request'}"
                      ". Tell the person you work with.")
    if not ctx.repo:
        raise Refused("Refused, nothing proposed: this repository's origin is on no git provider Mandately knows. "
                      "Tell the person you work with.")
    agent = ctx.who(key)
    if path == HEALS and _healer(ctx, agent) is None:
        raise Refused(f"Refused, nothing proposed: only the agent of a role that may `heal` proposes {HEALS}, from its "
                      "own run. Change other rules in your issue's own pull request.")
    why = args["why"].strip()
    title = f"{key}: propose {path}"
    body = (f"{why}\n\nProposed for {key} by {agent.name if agent else 'a session'}, through Mandately's `propose` "
            "tool. The merge check decides the merge.")
    digest = hashlib.sha256(path.encode() + b"\0" + args["text"].encode()).hexdigest()[:10]
    branch = f"mandately/{key.lower()}-{digest}"            # an equal proposal gets the same branch, so it opens once
    try:
        pr = ctx.forge.propose(ctx.repo, path, args["text"], title=title, body=body, branch=branch)
    except (WritesOff, ValueError) as e:
        raise Refused(f"Refused, nothing proposed: {str(e).rstrip('.')}.") from e
    inside = (engine.consent_of(key, ctx.policy, ledger) or consent.Consent()).covers(ctx.repo, path) or \
        bool(ctx.policy.free([path], ctx.repo))
    go = (" It always needs the owner's go, so it waits for that at the merge."
          if ctx.policy.sensitive([path], ctx.repo) else "")
    out = ("" if inside else f" The file is outside {key}'s consent. {UNBOUND}"
           if not ctx.policy.scope_binds([path], ctx.repo) else f" The file is outside {key}'s consent, so the merge "
           f"check fails until a person adds its scope line to {key}'s consent.")
    return Result(f"Opened {pr['ref']} for {key}: {pr.get('url') or pr['ref']}. It sets {path} to your text. The merge "
                  f"check decides the merge.{out}{go}",
                  {"issue": key, "path": path, "pull_request": pr["ref"], "url": pr.get("url"),
                   "branch": pr.get("branch", branch), "in_consent": inside, "owner_go": bool(go)})


# --- inbox ------------------------------------------------------------------------------------------------------------
def _inbox(ctx: Context, args: dict) -> Result:
    if ctx.ledger is None:
        raise Refused(f"The inbox reads the ledger `mand watch` keeps, and "
                      f"{ctx.no_ledger or 'this server was started without it'}. It works where the watch keeps its "
                      "ledger, or with `mand mcp --state` set to that folder. Nothing was read.")
    pol, led = ctx.policy, ctx.ledger
    person = pol.person(args["person"]) if args.get("person") else (pol.owner[0] if pol.owner else "")
    named = {*pol.owner, *(p for held in pol.roles.values() for p in held)}
    if pol.is_agent(person) or person not in named:
        raise Refused(f"{args.get('person') or person} is not a person your rules name.")
    owner = person in pol.owner
    asked = []
    for r in sorted(led.rows(kind="ask"), key=lambda r: (r.opened, r.id)):
        if r.closed is None and person in asks.whom(r.data):
            replies = r.data.get("replies") or [asks.word(r.data.get("needs") or ""), "hold"]
            what = r.data.get("what") or f"waits for {asks.wanted(r.data.get('needs') or '')}."
            asked.append({"issue": r.refs[0].removeprefix("board:") if r.refs else r.id, "what": what,
                          "replies": replies, "since": r.opened,
                          "exception": zoom.kind_of(str(r.data.get("rule") or ""))})
    for r in sorted(led.rows(kind="request"), key=lambda r: (r.opened, r.id)):
        ask_issue = r.closed is None and (r.data.get("route") or {}).get("kind") == "ask"
        who = pol.person(str(r.data["assignee"])) if r.data.get("assignee") else None
        if ask_issue and (who == person or (who is None and owner)):
            asked.append({"issue": r.id.removeprefix("board:"), "what": "an ask on the board.", "replies": None,
                          "since": r.opened, "exception": None})
    today = checks.instant(ctx.now or datetime.now(timezone.utc))      # a step that waits is not offered yet (STK-5655)
    steps = [{"step": r.id.removeprefix("board:"), "issue": r.data.get("request"), "what": r.data.get("what"),
              "reply": r.data.get("reply") or "done", "since": since}
             for r in sorted(led.rows(kind="step"), key=lambda r: (r.opened, r.id))
             if r.closed is None and r.data.get("person") and pol.person(str(r.data["person"])) == person
             and (since := core_steps.offered(r, pol, led, today)) is not None]
    releases = [{"issue": r.id.removeprefix("board:"), "class": r.impact, "since": r.opened}
                for r in intake.waiting_release(pol, led, person)]
    strays = [{"issue": r.id.removeprefix("board:"), "since": datetime.fromisoformat(r.data["stray"]["at"])}
              for r in intake.open_strays(pol, led, person)]
    now = ctx.now or datetime.now(timezone.utc)
    reads = [{k: r[k] for k in ("issue", "point", "by", "what", "at")} for r in zoom.inbox_reads(led, now)] \
        if pol.has_role(person, zoom.NEEDS) else []
    data = {"person": person, "asks": asked, "steps": steps, "releases": releases, "strays": strays, "reads": reads}
    read = ["Reads:", *(f"- {r['what']}" for r in reads)] if reads else []
    if not any((asked, steps, releases, strays)):
        return Result("\n".join([f"Nothing waits on {person}.", *read]), _dated(data))
    lines = [f"What waits on {person}: " + ", ".join(
        _count(n, one, many) for n, one, many in ((len(asked), "ask", "asks"), (len(steps), "step", "steps"),
                                                  (len(releases), "release", "releases"),
                                                  (len(strays), "stray", "strays")) if n) + "."]
    if asked:
        lines.append("Asks:")
        lines += [f"- {a['issue']}" + (f" ({a['exception']})" if a["exception"] else "") + f": {a['what']}"
                  + (f" Replies: {', '.join(f'`{r}`' for r in a['replies'])}."
                                                     if a["replies"] else " Its replies are on the issue.")
                  for a in asked]
    if steps:
        lines.append("Steps:")
        lines += [f"- {s['step']}" + (f" for {s['issue']}" if s["issue"] else "") + f": {s['what']} "
                  f"Reply `{s['reply']}`." for s in steps]
    if releases:
        lines.append("Waiting for a release:")
        lines += [f"- {r['issue']}, class {r['class']}." for r in releases]
    if strays:
        lines.append("In the inbox, neither an ask nor a step:")
        lines += [f"- {s['issue']}, since {s['since']:%d %B %H:%M} UTC." for s in strays]
    return Result("\n".join(lines + read), _dated(data))


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _dated(data: dict) -> dict:
    """`data` with each time as ISO text, so it travels as JSON."""
    return {k: [{f: (v.isoformat() if isinstance(v, datetime) else v) for f, v in item.items()} for item in val]
            if isinstance(val, list) else val for k, val in data.items()}
# --- plan -------------------------------------------------------------------------------------------------------------
def _unplannable(ctx: Context, key: str, row, ledger, agent) -> str | None:
    """Why no plan is filed on `key` as it stands, each a name of lifecycle.yml `plans.refuses`; None when one may be.
    Ported from the control plane's plan check (its cp/request.py:408 `not_plannable`: "is closed: a plan starts
    nothing on it", "is building with a live run: its `done` comes first; a plan is for a row no run is live on";
    :473 `plan_check`: an ancestor's park holds its family). The planner's own run refuses nothing: it is the run
    that plans. STK-3326's plans of 13:25Z and 13:38Z on 2026-11-13 were filed on a closed request, and their items
    sat under it with nobody to give them out (STK-3449)."""
    refuses = ctx.policy.plan_refuses
    if "closed" in refuses and row.closed is not None:
        return (f"{key} is closed (`{row.state}`), and a plan starts nothing on closed work. If more of it is to be "
                "done, ask a person to reopen it, then plan it.")
    if "closed" in refuses and intake.kind_of(row) == "item" and _landed(ctx, key, row, ledger):
        up = next((r.id.removeprefix("board:") for rid in engine.lineage(row.id, row.data.get("parent"), ledger)[1:]
                   if (r := ledger.get(rid)) is not None and intake.kind_of(r) == "request"), None)
        where = f"Plan it on {up}, which takes new items" if up else "Plan it on the request above it, which takes " \
            "new items"
        return (f"{key} is an item whose own change merged, and nothing is given out under merged work. {where} for "
                "work that must land with a merged one.")
    if "parked" in refuses:
        for rid in engine.lineage(row.id, row.data.get("parent"), ledger):
            up = ledger.get(rid)
            # the mark or the first line, answered or not: the board replays its marks as they read now, so a replay
            # cannot tell a park written after the release from one it answered (core.waits reads that on the watch)
            if up is not None and up.closed is None and checks.is_parked(up, ctx.policy):
                at = rid.removeprefix("board:")
                where = f"{key} is parked" if at.upper() == key.upper() else f"{at}, above {key}, is parked"
                return f"{where}, and nothing under parked work starts. Plan it once a person unparks it."
    if "run" in refuses:
        mine = ctx.policy.person(agent.id) if agent is not None else None
        for r in ledger.rows(kind="run"):
            who = ctx.policy.person(str(r.data.get("agent") or ""))
            if r.closed is None and metrics.run_issue(r) == key.upper() and who != mine:
                return (f"a run of {who or 'another agent'} is live on {key}, and a plan is for work no other run is "
                        "live on. Plan it once that run has ended.")
    return None


def _landed(ctx: Context, key: str, row, ledger) -> bool:
    """Did the issue's own change merge: its row in the state lifecycle.yml `merged` moves work to, or a merged change
    that names it (core.intake `_merged`, a reverted one not counted), on the replayed ledger or on the watch's where
    this server holds it (`ctx.ledger`), whose rows a replay of the board lacks; or, in a run, which holds no ledger,
    the board mark the watch keeps on it while such a merge counts (core.closing `MERGED_MARK`, STK-5747). Ported from
    the control plane's
    `not_plannable` (cp/request.py:309 PAST "merged": "part of it merged: a plan does not start a second land"),
    which only a request past its land escaped, for new children (:311-313 AFTER_LAND). On 2026-12-08 STK-5227 was
    planned on STK-4677, an item whose change #1858 had merged on 12-03, and no admission could give it out."""
    merged = set(ctx.policy.merged_to.values())
    own = ctx.ledger.get(row.id) if ctx.ledger is not None else None
    return row.state in merged or (own is not None and own.state in merged) or \
        bool(str((row.data.get("metadata") or {}).get(closing.MERGED_MARK) or "").strip()) or \
        any(intake._merged(key, ctx.policy, led) for led in (ledger, ctx.ledger) if led is not None)


def _plan(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    register = ctx.register()
    agent = ctx.who(key)
    by = plans.planner(agent, register, ctx.policy) if agent is not None else None
    if by is None:
        whose = f"{agent.name}'s run" if agent else "a person's session"
        raise Refused(f"Refused, nothing filed: only the agent of a role that may plan files a plan, from its own run "
                      f"on {key}. This is {whose}. Your register gives `plan` to "
                      f"{', '.join(plans.planners(register)) or 'no agent'}.")
    if args.get("request") and (args.get("items") or args.get("draft")):
        raise Refused("Refused, nothing filed: give `request` alone to file new work, apart from `items` and "
                      "`draft`.")
    if args.get("matrix") and any(args.get(k) for k in ("items", "draft", "request")):
        raise Refused("Refused, nothing posted: give `matrix` alone, once its items are filed, so each cell names "
                      "one by its key.")
    if args.get("request"):
        return _file(ctx, key, by, args["request"])
    if args.get("matrix"):
        return _matrix(ctx, key, row, ledger, by, args["matrix"])
    if bool(args.get("items")) == bool(args.get("draft")):
        raise Refused("Refused, nothing filed: give `items` to plan a released request, or `draft` to draft one "
                      "before its release, and one of them only.")
    if args.get("draft"):
        return _draft(ctx, key, row, ledger, by, args["draft"])
    hold = engine.held(engine.lineage(row.id, row.data.get("parent"), ledger), ledger, ctx.policy)
    if hold:
        lift = " or ".join(f"`{w}`" for w in lifts_hold(ctx.policy))
        raise Refused(f"Refused, nothing filed: {key} is on hold since {hold} said `hold`. Plan it once a person says "
                      f"{lift}.")
    unplannable = _unplannable(ctx, key, row, ledger, agent)
    if unplannable:
        raise Refused(f"Refused, nothing filed: {unplannable}")
    if not intake.released(row, ctx.policy, ledger) and not _breaks_down(row, ctx.policy, ledger):
        k = ctx.policy.classes[row.impact or ctx.policy.default_class]
        if (row.data.get("route") or {}).get("start") == "review":
            raise Refused(f"Refused, nothing filed: {key} is not released yet. Its class {k.key} starts once the "
                          "Reviewer agrees to its release, or on a `release` from a person who holds it, so plan it "
                          "once it is released.")
        raise Refused(f"Refused, nothing filed: {key} is not released yet. Its class {k.key} starts on a `{k.start}` "
                      "from a person who holds it, so plan it once they say it.")
    wanted = args["items"]
    takers = ", ".join(r.name for r in register if r.takes_items and r.agent) or "none"
    for n, item in enumerate(wanted, 1):
        r = plans.role(item["role"], register)
        if r is None:
            raise Refused(f"Refused, nothing filed: item {n} goes to {item['role']}, which is no role in your "
                          f"register. The roles that take items: {takers}.")
        if not r.takes_items or not r.agent:
            raise Refused(f"Refused, nothing filed: item {n} goes to {r.name}, which takes no items. A role takes "
                          f"items when an agent acts as it and it may build or plan: {takers}.")
        for m in item.get("after") or []:          # a number: an item above it; a key: an issue outside the plan
            if not (re.match(KEY, m) if isinstance(m, str) else type(m) is int and 1 <= m < n):
                raise Refused(f"Refused, nothing filed: item {n} waits on {f'item {m}' if type(m) is int else m}, "
                              "which is neither an item before it in the plan nor an issue's key. An item waits on "
                              "items listed above it, by their number, and on issues outside the plan, by their key.")
        if named := checks.ISSUE.findall(item.get("waits_on") or ""):
            raise Refused(f"Refused, nothing filed: item {n}'s `waits_on` names {and_list(named)}. Give an issue it "
                          "waits on in `after`, by its key, so its close ends the wait. `waits_on` takes a day or a "
                          "time; a wait on a person is an ask, raised once the item is filed.")
        try:                                    # the one writer of a wait (core.waits `write`, STK-6056)
            if item.get("waits_on"):
                item["waits_on"] = core_waits.write(item["waits_on"], ledger.get(f"board:{item.get('key')}"),
                                                    ctx.policy, ledger,
                                                    checks.instant(ctx.now or datetime.now(timezone.utc)))
        except core_waits.Unwritable as e:
            raise Refused(f"Refused, nothing filed: item {n}'s `waits_on` is no wait: {e}") from e
        if item.get("after_kind") and not item.get("after"):
            raise Refused(f"Refused, nothing filed: item {n} waits for the code of no item. Give it `after` with "
                          "the items whose code it waits for, or leave `after_kind` out.")
        if not item.get("key") and not (item.get("title") and item.get("brief")):
            raise Refused(f"Refused, nothing filed: item {n} has no `title` and `brief` to file it from, and no `key` "
                          f"of a sub-issue of {key} to plan as it is.")
    filed_as = _named(ctx, key, wanted, register)          # the items that name a sub-issue filed already, by key
    cells = _cells(ctx, key, row, ledger, wanted)          # each item's matrix cell, as its `cell` mark, by number
    wanted = [{**i, "title": filed_as[n][1], "brief": i.get("brief") or ""} if n in filed_as else i
              for n, i in enumerate(wanted, 1)]
    titles = [plans.norm(i["title"]) for i in wanted]
    if len(set(titles)) < len(titles):
        raise Refused("Refused, nothing filed: 2 items have the same title. Give each its own, so a second call "
                      "knows which are filed.")
    _waits_back(ctx, row, ledger, wanted, filed_as)
    step = None
    if args.get("spend"):                       # the paid step the plan needs: its items wait for its approval
        sp = args["spend"]
        named = sorted(b for b, c in ctx.policy.caps.items() if spend.is_pot(c))
        if spend.pot_of(sp["pot"], ctx.policy) is None:
            raise Refused(f"Refused, nothing filed: no pot pays for `{sp['pot']}`. Your prices.yml has "
                          + (f"the pots {', '.join(named)}" if named else "no pot, so a paid step needs the owner's "
                             "word, asked as any decision")
                          + ". Without a spend, the plan is filed as before.")
        step = spend.Step(sp["pot"], round(float(sp["usd"]), 2), " ".join(str(sp["what"]).split()))
    leak = _secret(*(t for i in wanted for t in (i["title"], i["brief"], i.get("waits_on"))),
                   step.what if step else None)
    if leak:
        raise Refused(f"Refused, nothing filed: the plan holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    for n, item in enumerate(wanted, 1):         # consent.section reads the first heading: an item's is its request's
        for field in ("title", "brief"):
            heading = next((line.strip() for line in item[field].splitlines() if consent.HEADING.match(line)), None)
            if heading:
                raise Refused(f"Refused, nothing filed: item {n}'s {field} has its own consent heading (`{heading}`). "
                              f"An item carries {key}'s consent, which only a person sets. Write the {field} "
                              "without it.")
    if not offers(ctx.board, "issues"):
        raise Refused("Refused, nothing filed: this board cannot file items. Tell the person you work with.")
    filer = ctx.board.file_issue
    have = plans.items(row)
    keys = {plans.norm(i.title): i.key for i in have if i.role}     # an item is filed when the plan holds its title
    roleless = {i.key for i in have if not i.role}          # adopted for no agent: a plan naming it gives it its role
    earlier = _earlier(ctx, key, args.get("filed") or [], titles, set(keys.values()), register)
    blocks = [row.consent.get("description"), *[c.get("text") for c in row.consent.get("comments") or []]]
    block = "\n".join(b.strip() for b in blocks if b and b.strip()) or None    # every block that binds: they add up
    meta = {"impact": row.impact} if row.impact else {}
    made: list[plans.Item] = []
    unset: list[str] = []
    loose: list[str] = []
    order = max((i.order for i in have), default=0)
    unwritten: dict[str, str] = {}              # a keyed item's brief the board did not write: on the plan instead

    def post(stopped: str = "") -> str | None:
        """The plan comment; Refused, naming every item on no plan, when the board does not take it."""
        try:
            listed = [i for i in have if i.key not in {m.key for m in made}]
            return ctx.board.comment(key, plans.text(key, [*listed, *made],
                                                     spend.line(step, ctx.policy.currency) if step else None,
                                                     unwritten))
        except Exception as e:  # noqa: BLE001 - the items exist: the refusal names them, so none is filed twice
            listed = ", ".join(i.key for i in made)
            are = "is" if len(made) == 1 else "are"
            rest = " files the rest," if stopped else ""
            raise Refused(f"Refused after {len(made)} filed: the board did not {stopped}take the plan comment on "
                          f"{key} ({str(e).rstrip('.')}). {listed} {are} under {key} but on no plan, so no agent "
                          f"gets {'it' if len(made) == 1 else 'them'}. Call `plan` again with the same items and "
                          f"`filed` as [{listed}]. It files none of them twice,{rest} then posts the plan.") from e

    for n, item in enumerate(wanted, 1):
        if titles[n - 1] in keys:
            continue
        r = plans.role(item["role"], register)
        after = _after(item, titles, keys)
        description = item["brief"].strip() + (f"\n\n## Consent\n{block.strip()}\n" if block else "\n")
        if n in filed_as:                       # a sub-issue filed already: planned as it is, none filed
            new = filed_as[n][0]
        elif titles[n - 1] in earlier:            # filed by a call the board refused the plan comment of
            new = earlier[titles[n - 1]]
        else:
            try:
                new = filer(item["title"].strip(), description, parent=key,
                            metadata={**meta, "role": r.name, intake.PLAN_MARK: key,     # its item from the filing
                                      **({selection.marks_of(ctx.policy)["after"]: ", ".join(after)} if after else {}),
                                      **({plans.CELL_MARK: cells[n]} if n in cells else {}),
                                      **({selection.marks_of(ctx.policy)["after_kind"]: item["after_kind"]}
                                         if after and item.get("after_kind") else {}),     # what of them it waits for
                                      **({selection.marks_of(ctx.policy)["waits_on"]: item["waits_on"]}   # what holds it
                                         if item.get("waits_on") else {})})
            except PartlyFiled as e:            # the item exists: it goes on the plan, and its metadata is set again
                new = e.key
                unset.append(_set_again(ctx.board, e))
            except Exception as e:  # noqa: BLE001 - what was filed so far goes on the plan, then the call is refused
                why = str(e).rstrip(".")
                if not made:
                    raise Refused(f"Refused, nothing filed: the board did not file item {n} ({why}).") from e
                post(f"file item {n} ({why}), nor ")
                raise Refused(f"Refused after {len(made)} filed: the board did not file item {n} ({why}). The plan "
                              f"on {key} lists the {len(made)} filed. Call `plan` again with the same items to file "
                              "the rest.") from e
        if n in cells and n not in filed_as and titles[n - 1] in earlier:  # filed already: its cell is set on it
            unset.append(_set_marks(ctx.board, new, {plans.CELL_MARK: cells[n]}))
        place = next((i.order for i in have if i.key in roleless and i.key == new), None)    # adopted: its place
        if place is None:
            order += 1
            place = order
        keys[titles[n - 1]] = new
        serves = str(item["serves"]).upper() if item.get("serves") else None
        made.append(plans.Item(new, item["title"].strip(), r.name, place, after, serves))
        if row.data.get("matrix") and n not in cells and n not in filed_as:
            loose.append(new)                   # under a mapped request, with no cell: asked about (core.checks)
    afters = {n: _after(wanted[n - 1], titles, keys) for n in filed_as}         # a keyed item's `after`, as its mark
    wrote, failed, marked = _keyed(ctx, wanted, filed_as, cells, afters)
    unwritten.update({k: b for k, (b, _) in failed.items()} if made else {})
    said = "".join(f" {u}" for u in marked if u)
    if wrote:
        said += (f" It wrote the brief of {and_list(wrote)} into {'its' if len(wrote) == 1 else 'their'} "
                 "description, above the consent block, which it left as it was.")
    for k, (_, why) in failed.items():
        said += (f" The board did not write {k}'s description ({why}), so its brief is under it in the plan comment."
                 if made else f" The board did not write {k}'s description ({why}), and no plan comment was posted: "
                 "its brief is not on the board. Write it into its description by hand.")
    if not made:
        unheld = " Its spend holds no item, so it was not named." if step else ""
        return Result(f"Nothing filed: every item is on {key}'s plan already ({', '.join(i.key for i in have)})."
                      f"{unheld}{said}", {"issue": key, "filed": [], "plan": [i.key for i in have],
                                          **({"described": wrote} if wrote else {}),
                                          **({"brief_unwritten": list(failed)} if failed else {})})
    comment = post()
    keyed = {k for k, _ in filed_as.values()}
    fresh = [i for i in made if i.key not in earlier.values() and i.key not in keyed]
    found = [i.key for i in made if i.key in earlier.values()]
    kept = [i for i in made if i.key in keyed]
    head = f"Filed {', '.join(f'{i.key} for {i.role}' for i in fresh)} under {key}, and the plan is on {key}." \
        if fresh else f"The plan is on {key}."
    if kept:
        head += f" It plans {', '.join(f'{i.key} for {i.role}' for i in kept)} as filed already."
    k = len(wanted) - len(made)
    again = f" {k} {'was' if k == 1 else 'were'} on the plan already." if k else ""
    before = f" {', '.join(found)} {'was' if len(found) == 1 else 'were'} filed by an earlier call." if found else ""
    left = "".join(f" {u}" for u in unset if u)
    left += (f" {', '.join(loose)} {'names' if len(loose) == 1 else 'name'} no cell of {key}'s matrix: the watch asks "
             f"about each on the item itself, never on {key}, until a cell names it. Map it with `matrix`, or file the "
             "item with its `cell`.") if loose else ""
    paid = (f" Its paid step of {spend._money(step.usd, ctx.policy.currency)} ({step.kind}) is checked against its "
            "pot: the Reviewer agrees to it inside the pot's caps, the owner past them, and these items wait for "
            "that.") if step else ""
    shared = _same_files(wanted, [keys.get(t) for t in titles], filed_as, ledger)
    notes = "".join(f"\n{a} and {b} both change `{p}`, with no `after` between them, so they may run at once and "
                    f"conflict: give one an `after` on the other, or make the shared piece its own item first."
                    for a, b, p in shared)
    return Result(f"{head}{before}{again}{left}{said} The watch gives each item to its role's agent when it is "
                  f"released, what it waits on is closed and a slot is free.{paid}{notes}",
                  {"issue": key, "filed": [i.key for i in fresh], "found": found, "named": [i.key for i in kept],
                   "plan": [i.key for i in [*have, *made]], "posted": comment, "as": by.name,
                   **({"described": wrote} if wrote else {}),
                   **({"brief_in_plan": list(unwritten)} if unwritten else {}),
                   **({"spend": {"pot": step.kind, "usd": step.usd, "what": step.what}} if step else {}),
                   **({"same_files": [list(x) for x in shared]} if shared else {})})


def _after(item: dict, titles: list[str], keys: dict[str, str]) -> tuple[str, ...]:
    """The keys an item's `after` names, in its order and once: an item above it by its number, as filed (one not filed
    yet is left out), and an issue outside the plan by its key (STK-6039)."""
    return tuple(dict.fromkeys(m.upper() if isinstance(m, str) else keys[titles[m - 1]]
                               for m in item.get("after") or [] if isinstance(m, str) or titles[m - 1] in keys))


def _waits_back(ctx: Context, row, ledger, wanted: list[dict], filed_as: dict[int, tuple[str, str]]) -> None:
    """Refused, nothing filed, naming the item and the key, for an issue an item's `after` names by its key (STK-6039):
    one of its own lineage, the request and the issues above it (core.waits `on_itself`), or the item itself; one that
    is no issue on the board; and one whose wait comes back to it (`_chain`). Each stays open while the item is, so the
    wait never ends: STK-6016's `after` on the epic STK-6004 waited on STK-6004's item, which waited on STK-6016. Ported
    from the control plane's `after_reaches` (cp/request.py:457-492, STK-1877), which refused a plan whose request
    waited on one of its own items; its `plan --children` (cp/request.py:8) took no `after` for an item."""
    for n, item in enumerate(wanted, 1):
        given = [m.upper() for m in item.get("after") or [] if isinstance(m, str)]
        me = filed_as[n][0].upper() if n in filed_as else f"item {n}"
        if own := [*core_waits.on_itself(row, ctx.policy, ledger, " ".join(given)), *(k for k in given if k == me)]:
            raise Refused(f"Refused, nothing filed: item {n} waits on {and_list(own)}, which stays open while the item "
                          "is open, so the wait never ends. Leave it out of `after`.")
        for k in given:
            if chain := _chain(ctx, n, [k], core_waits.lineage(row, ledger) | {me}, set()):
                raise Refused(f"Refused, nothing filed: item {n} waits on {k}, which waits back on it: "
                              f"{' -> '.join([me, *chain])}. Name in `after` the item it waits on, never work that "
                              "waits on it.")


def _chain(ctx: Context, n: int, path: list[str], home: set[str], seen: set[str]) -> list[str] | None:
    """`path` on to one of `home`, by key, through each open issue's `after` mark and a request's planned items (a
    request closes only once they do), up to 60 issues read (`seen`); None when none reaches it. Refused when the first
    is no issue on the board."""
    if path[-1] in home:
        return path
    if path[-1] in seen or len(seen) >= 60:
        return None
    seen.add(path[-1])
    r = brief.replay(ctx.board.history(path[-1]), ctx.policy, ctx.register()).get(f"board:{path[-1]}")
    if r is None and len(path) == 1:
        raise Refused(f"Refused, nothing filed: item {n} waits on {path[0]}, which is no issue on your board. Name an "
                      "issue by its key, like WX-12.")
    waits = [*checks.ISSUE.findall(checks.after_of(r, ctx.policy).upper()), *(i.key for i in plans.items(r))] \
        if r is not None and r.closed is None else []
    return next((c for k in waits if (c := _chain(ctx, n, [*path, k], home, seen))), None)


def _same_files(wanted: list[dict], keys: list[str | None], filed_as: dict, ledger) -> list[tuple[str, str, str]]:
    """The items of this plan that name a file in common with no `after` between them (core.plans `same_files`), by
    their keys: each item's own brief `scope:` lines (a sub-issue filed already, as its row holds them, core.intake
    `BRIEF`), else the paths its title and brief name in backticks (core.plans `paths_in`). Never its `## Consent`
    block, which this tool copies from its request into each item it files: every pair would share the request's
    paths (STK-5228, as core.intake `_covered` reads an item's paths). A note in the tool's answer, never a refusal, as
    the control plane's `host_only_note` put a brief's text match before the Conductor (cp/request.py:525-535)."""
    given = []
    for n, (item, k) in enumerate(zip(wanted, keys), 1):
        if not k:
            continue
        row = ledger.get(f"board:{k}") if n in filed_as and ledger is not None else None
        scope = consent.parse(row.data.get(intake.BRIEF)).scope if row is not None else None
        paths = [f"{r}:{p}" for r, p in scope] if scope else \
            plans.paths_in(f"{item.get('title') or ''}\n{item.get('brief') or ''}")
        given.append((k, paths, {m - 1 for m in item.get("after") or [] if type(m) is int}, n - 1))
    at = {n: i for i, (_, _, _, n) in enumerate(given)}
    return plans.same_files([(k, paths, {at[m] for m in waits if m in at}) for k, paths, waits, _ in given])


def _breaks_down(row, policy: PolicySet, ledger) -> bool:
    """Is the issue in a phase whose own rows read its matrix (playbooks.yml `exit_check` naming `matrix_full`,
    `matrix_cells_full` or `matrix_named`, an epic's `shape`, STK-3605)? Its breakdown is that phase's, so its items are
    filed before its release, which they wait for: nothing is given out before it (core.dispatch admits only released
    work)."""
    from mandately.core import phases           # it reads core.intake, which reads the engine
    book = zoom.playbook_of(row, policy, ledger)
    w = phases.where(row, policy, ledger) if book is not None else None
    ph = book.phase(w.now) if w is not None and w.now else None
    return ph is not None and any(selection.term(t)[0] in ("matrix_full", "matrix_cells_full", "matrix_named")
                                  for r in ph.exit_check for t in r.get("when") or ())


def _block_matrix(ctx: Context, project: str, ledger) -> dict | None:
    """The project's inventory and columns as its block says them: read from the board where it reads a project's block
    (`project_block`), else as the watch's replay kept it (core.checks `matrix_of`); None when neither reads it."""
    if offers(ctx.board, "projects"):
        try:
            found = core_playbooks.block(ctx.board.project_block(project) or "", project)
        except core_playbooks.BlockError as e:
            raise Refused(f"Refused, nothing posted: the `## Outcomes` block of {project} has a mistake ({e}). Ask a "
                          "person to fix it.") from e
        except Exception:  # noqa: BLE001 - a board that could not read it: the replay's copy below
            found = False
        if found is not False:
            return {"inventory": [{"row": e.name, "serves": e.serves, "from": e.source}
                                  for e in (found.inventory if found else ())],
                    "done": [{"id": k, "text": v} for k, v in (found.done if found else ())],
                    "dropped": [{"id": k, "why": w} for k, w in (found.dropped if found else ())]}
    return checks.matrix_of(project, ledger)


def _matrix(ctx: Context, key: str, row, ledger, by, given: dict) -> Result:
    """The matrix of a breakdown, posted as one comment on the issue (core.plans `matrix_text`): the rows of the outcome
    item it serves from its project's inventory, in the columns of its playbook's definition of done with its project's
    own (core.phases `columns`), each cell an item's key or `n/a: <reason>`. Refused, nothing posted, for a row or a
    column the project does not name, a cell that is neither, or a blank cell, each named; the watch reads it back
    (core.plans `mapped`) and checks it on every pass (core.phases `matrix_gaps`)."""
    from mandately.core import phases           # it reads core.intake, which reads the engine
    project = str(row.data.get("project") or "").strip()
    m = _block_matrix(ctx, project, ledger) if project else None
    cols, _ = phases.columns(row, ctx.policy, ledger, m) if m is not None else ([], [])
    if m is None or not m["inventory"] or not cols:
        raise Refused(f"Refused, nothing posted: {project or 'its project'} names no matrix for {key}: its `## "
                      "Outcomes` block lists no `inventory:`, or no column is left from its playbook's and its own "
                      "`done:`.")
    n = phases.outcome_number(row, ctx.policy, ledger)
    if n is None:
        raise Refused(f"Refused, nothing posted: {key} names no outcome item it serves, so no row of the inventory is "
                      "its. Its filing names it first.")
    rows = [e["row"] for e in m["inventory"] if e.get("serves") == n]
    if not rows:
        raise Refused(f"Refused, nothing posted: no inventory line of {project} serves outcome {n}.")
    cells: dict[str, dict[str, str]] = {}
    problems: list[str] = []
    for r in given.get("rows") or []:
        name = str(r["row"]).strip()
        if name not in rows:
            problems.append(f"`{name}` is no inventory line of outcome {n}")
            continue
        for c, v in (r.get("cells") or {}).items():
            v = " ".join(str(v).split())
            if c not in cols:
                problems.append(f"`{name}`: `{c}` is no column (the columns are {', '.join(cols)})")
            elif "|" in v or not (plans.CELL.match(v) or plans.NA.match(v)):
                problems.append(f"`{name}`: {c} holds `{v}`, which is neither an item's key nor `n/a: <reason>` "
                                "without a `|`")
            else:
                cells.setdefault(name, {})[c] = v.upper() if plans.CELL.match(v) else v
    blank = [f"`{r}`: {c}" for r in rows for c in cols if not cells.get(r, {}).get(c)]
    if blank:
        problems.append(f"{len(blank)} blank cell{'s' * (len(blank) != 1)}: " + "; ".join(blank[:5]) +
                        (f"; and {len(blank) - 5} more" if len(blank) > 5 else ""))
    leak = _secret(*(v for c in cells.values() for v in c.values()))
    if leak:
        problems.append(f"it holds what looks like a credential ({', '.join(leak)})")
    if problems:
        raise Refused("Refused, nothing posted: " + "; ".join(problems[:8]) + ". Each row of the outcome item's "
                      "inventory lines has every column: an item's key, or `n/a: <reason>`.")
    try:
        comment = ctx.board.comment(key, plans.matrix_text(key, n, cols, [(r, cells[r]) for r in rows]))
    except Exception as e:  # noqa: BLE001 - nothing was posted: the call may be made again
        raise Refused(f"Refused, nothing posted: the board did not take the matrix on {key} ({e}).") from e
    sourceless = [e["row"] for e in m["inventory"] if e.get("serves") == n and not e.get("from")]
    note = (f" {len(sourceless)} of its inventory lines name no source (`, from <file>#<heading>`), so the watch reads "
            "it as not full until the block names each.") if sourceless else ""
    return Result(f"The matrix of {key} is on it: {len(rows)} rows of outcome {n} in {len(cols)} columns. The watch "
                  f"checks it on every pass.{note}",
                  {"issue": key, "outcome": n, "rows": rows, "columns": cols, "posted": comment, "as": by.name})


def _draft(ctx: Context, key: str, row, ledger, by, d: dict) -> Result:
    """The Planner's draft of a request before its release: its playbook, class, kind and consent, each with what it
    was proposed from, posted as one comment for a person who may release to confirm or edit (core.plans)."""
    if intake.released(row, ctx.policy, ledger):
        raise Refused(f"Refused, nothing posted: {key} is released already, so its consent is the one it was released "
                      "with. Plan it with `items`.")
    done = plans.confirmed(row)
    if done:
        raise Refused(f"Refused, nothing posted: {done['by']} confirmed {key}'s draft already, and their values bind. "
                      "A new draft changes nothing.")
    if (row.data.get("route") or {}).get("kind", "request") != "request":
        raise Refused(f"Refused, nothing posted: {key} is no request. A draft is for a request a person releases.")
    book = str(d.get("playbook") or "")
    plain = plans.plain_kind(book)
    kind = d.get("kind") or plain or ""
    if not kind:
        raise Refused(f"Refused, nothing posted: the playbook {book} leaves the kind open, so the draft proposes one: "
                      f"{', '.join(core_playbooks.KINDS)}. The person who confirms it is asked.")
    if not plain and not str(d.get("kind_from") or "").strip():
        raise Refused("Refused, nothing posted: say why you propose that kind, in `kind_from`. The person is asked, "
                      "and reads your reason.")
    texts = [str(d.get(f) or "") for f in ("playbook_from", "class_from", "kind_from", "done")]
    leak = _secret(*texts, *(str(x) for x in d.get("scope") or []), *(b for _, b in _lines(d)))
    if leak:
        raise Refused(f"Refused, nothing posted: the draft holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    try:
        book, klass, kind, text = plans.check(ctx.policy, book, str(d.get("class") or ""), kind,
                                              list(d.get("scope") or []), list(d.get("keys") or []), _lines(d),
                                              ctx.keys, plain=True)
    except plans.Invalid as e:
        raise Refused(f"Refused, nothing posted: {e}") from e

    def one(field: str) -> str:
        return " ".join(str(d.get(field) or "").split()).rstrip(".")
    fills = _fills(ctx, row, ledger, by, book)
    project = _project(ctx, key, one("project"), "project" in fills)
    draft = plans.Draft(book, klass, kind, text, one("playbook_from"), one("class_from"),
                        "the playbook" if plain else one("kind_from"), asked=not plain, done=one("done") or None,
                        project=project or None)
    lands = permits.at_filing([str(x) for x in d.get("scope") or []])     # a workflow file: a person lands it
    comment = ctx.board.comment(key, plans.draft_text(key, draft, ctx.policy.classes[klass].name)
                                + (f"\n\n{lands}" if lands else ""))
    filled, said = _fill(ctx, key, fills, book, klass, project)
    name = ctx.policy.classes[klass].name
    return Result(f"The draft is on {key}: playbook {book}, class {klass} ({name}), kind {kind}"
                  f"{', asked of the person' if not plain else ''}. It binds once a person who may release confirms "
                  f"it, as drafted or edited, with their release. Plan the items once it is released."
                  f"{(' ' + lands) if lands else ''}{said}",
                  {"issue": key, "draft": draft.data(), "posted": comment, "as": by.name, "filled": filled})


FILLS = ("project", "playbook", "class")    # the parts of a request's filing its Planner's draft fills (STK-5446)


def _fills(ctx: Context, row, ledger, by, book: str) -> list[str]:
    """The parts of a request's filing (`FILLS`) the Planner's draft sets on the board (STK-5446): on the wake
    classes.yml `consent_fix` gives its role, never after a person's `draft` (core.engine DRAFT, core.dispatch
    `drafts`), each part the playbook `book`'s template names for a request (selection.yml `params.filing.needs`) that
    the board does not hold yet, so a value set already is never overwritten. Read from the row, not from core.intake
    `filing`: a run's replay of the board holds no mark of when the filing check first ran, so `filing` reads every
    issue there as filed before it (`before_rule`) and names its consent alone. Before STK-5446 the Planner's run set
    them by hand, and two of four hosted rehearsals (STK-5444, STK-5448) failed when it did not."""
    rows, templates = ctx.policy.filing
    if not rows or not ctx.policy.consent_fix or by.name != ctx.policy.consent_fix or row.data.get("drafting") or any(
            t.rule == engine.DRAFT and t.verdict == "proceed" for t in ledger.transitions(row.id)):
        return []
    needs = (templates.get(book) or {}).get("request") or ()
    unset = {"project": not str(row.data.get("project") or "").strip(),
             "playbook": not intake._has_playbook(row, ctx.policy),
             "class": (row.data.get("route") or {}).get("read") in (None, "default")}
    return [part for part in FILLS if part in needs and unset[part]]


def _project(ctx: Context, key: str, said: str, needed: bool) -> str:
    """The board project a draft names (`said`), as the board lists it; Refused, nothing posted, while the request
    needs one (`needed`, `_fills`) and the draft names none, or names one the board does not list."""
    listed: list[str] = []
    if offers(ctx.board, "projects"):
        try:
            listed = list(ctx.board.project_blocks())
        except Exception:  # noqa: BLE001 - a failed read checks nothing: the board refuses a name it lacks
            listed = []
    names = f": {', '.join(f'`{p}`' for p in listed)}" if listed else ""
    if needed and not said:
        raise Refused(f"Refused, nothing posted: {key} is in no board project, and Mandately puts it in the one your "
                      f"draft names. Name the project whose work it is in `project`, one your board lists{names}.")
    if said and listed:
        found = next((p for p in listed if p.lower() == said.lower()), None)
        if found is None:
            raise Refused(f"Refused, nothing posted: `{said}` is no project on your board. It lists{names}.")
        return found
    return said


def _fill(ctx: Context, key: str, fills: list[str], book: str, klass: str, project: str) -> tuple[list[str], str]:
    """Set each part in `fills` on the board from the draft (`_fills`): the playbook and the class as metadata (the
    playbooks.yml `marks.playbook` key and `impact`, capability `issues`), the project through capability
    `set_project`. (the parts set, a sentence for the result); a part the board cannot write or refused stays unset,
    named with why, and the next pass reads the filing as before."""
    if not fills:
        return [], ""
    books = ctx.policy.playbooks
    marks = {**({books.marks.get("playbook", "playbook") if books else "playbook": book} if "playbook" in fills
                else {}), **({"impact": klass} if "class" in fills else {})}
    done, why = [], []
    if marks and not offers(ctx.board, "issues"):
        why.append("your board takes no writes of an issue's fields")
    elif marks:
        try:
            ctx.board.set_metadata(key, marks)
            done += [p for p in ("playbook", "class") if p in fills]
        except Exception as e:  # noqa: BLE001 - a refused write leaves the part unset, and says why
            why.append(str(e))
    if "project" in fills and not offers(ctx.board, "set_project"):
        why.append("your board does not let Mandately put an issue in a project")
    elif "project" in fills:
        try:
            ctx.board.set_project(key, project)
            done.insert(0, "project")
        except Exception as e:  # noqa: BLE001 - as above
            why.append(str(e))
    unset = [p for p in fills if p not in done]
    out = f" Mandately set its {and_list(done)} on the board from it, which its filing lacked." if done else ""
    if unset:
        out += f" Its {and_list(unset)} {'is' if len(unset) == 1 else 'are'} not set: {'; '.join(why)}."
    return done, out


MARK_KEY = r"^[a-z][a-z0-9_]{0,39}$"     # a board metadata key a filing may set


def _file(ctx: Context, key: str, by, d: dict) -> Result:
    """New work an issue's run found (a follow-up, a defect, a new request), filed through the board's `file_issue`
    with its `## Consent` block written from the call's values, never without one (STK-3326, the owner 2026-11-14:
    "an agent that files work writes the consent block itself ... it is recorded at filing"): the paths it will change,
    the keys it will use, and every other line its class needs (classes.yml `consent`) or it will need, a spend, a go
    path or an action, each checked as a draft's are (core.plans `consent_block`). Refused, nothing filed, while a line
    its class needs is missing. Filed at the top of the board, in the status the request's first state has (where the
    board takes a status), with metadata `impact` its class and any marks the call sets."""
    title, body = " ".join(str(d.get("title") or "").split()), str(d.get("brief") or "").strip()
    klass = str(d.get("class") or "").strip()
    if klass not in ctx.policy.classes:
        raise Refused(f"Refused, nothing filed: `{klass}` is no class in classes.yml. It names "
                      f"{', '.join(sorted(ctx.policy.classes))}.")
    heading = next((line.strip() for line in body.splitlines() if consent.HEADING.match(line)), None)
    if heading:
        raise Refused(f"Refused, nothing filed: the brief has its own consent heading (`{heading}`). Give its lines in "
                      "`scope`, `keys` and `lines`, and the tool writes the block.")
    marks = {str(k): str(v) for k, v in (d.get("metadata") or {}).items()}
    bad = [k for k, v in marks.items() if not re.fullmatch(MARK_KEY, k) or "\n" in v or len(v) > 200
           or k in ("impact", intake.PLAN_MARK)]
    if bad:
        raise Refused(f"Refused, nothing filed: `{bad[0]}` is no metadata a filing sets. A key is lower case words "
                      "joined by `_`, its value one line; `impact` is the class, and `plan` only the plan's items "
                      "carry.")
    books = ctx.policy.playbooks
    for part, mark in (("playbook", books.marks.get("playbook", "playbook") if books else "playbook"),
                       ("serves", intake._serves_mark(ctx.policy))):    # the parts a release reads (STK-4739)
        if said := " ".join(str(d.get(part) or "").split()):
            marks[mark] = said
    if books and d.get("playbook") and marks[books.marks.get("playbook", "playbook")] not in books.playbooks:
        raise Refused(f"Refused, nothing filed: `{d['playbook']}` is no playbook in playbooks.yml. It names "
                      f"{', '.join(f'`{b}`' for b in books.playbooks)}.")
    leak = _secret(title, body, *(str(x) for x in d.get("scope") or []), *(b for _, b in _lines(d)), *marks.values())
    if leak:
        raise Refused(f"Refused, nothing filed: the request holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    try:
        block = plans.consent_block(ctx.policy, klass, list(d.get("scope") or []), list(d.get("keys") or []),
                                    _lines(d), ctx.keys)
    except plans.Invalid as e:
        need = ctx.policy.consent_of(klass) or ()
        what = f" Class {klass} work lists {', '.join(f'`{k}`' for k in need)} there before it starts." if need else ""
        raise Refused(f"Refused, nothing filed: {e}{what} Give them in `scope`, `keys` (`[]` for none) and `lines`."
                      ) from e
    if found := intake.wide(consent.parse(block).scope, consent.brief(body), ctx.policy):  # as the filing check reads it
        raise Refused("Refused, nothing filed: " + " ".join(intake.wide_text(w, h, consent.brief(body)) for w, h in found))
    if not offers(ctx.board, "issues"):
        raise Refused("Refused, nothing filed: this board cannot file issues. Tell the person you work with.")
    filer = ctx.board.file_issue
    first = ctx.policy.first_state
    status = next((s for s, st in ctx.policy.board_status.items() if st == first), None)
    kw = {"status": status} if status and "status" in inspect.signature(filer).parameters else {}
    project = str(d.get("project") or "").strip() or None
    lands = permits.at_filing([str(x) for x in d.get("scope") or []])     # a workflow file: a person lands it
    said = f"{lands}\n\n" if lands else ""
    try:
        new = filer(title, f"{body}\n\n{said}## Consent\n{block}\n", project=project,
                    metadata={**marks, "impact": klass}, **kw)
    except PartlyFiled as e:                    # the issue exists: its metadata is set again
        new, left = e.key, _set_again(ctx.board, e)
    except Exception as e:  # noqa: BLE001 - nothing was filed
        raise Refused(f"Refused, nothing filed: the board did not file it ({str(e).rstrip('.')}).") from e
    else:
        left = ""
    person = ctx.policy.for_person(consent.parse(block))
    k = ctx.policy.classes[klass]
    if k.start != ALONE:
        waits = " It waits for a person's `release`, which agrees to its block."
    elif not selection.delegates(ctx.policy):
        waits = " Its class starts without a release."
    elif person:
        waits = (f" Its block holds what only a person agrees to ({'; '.join(person)}), so it is not released by "
                 "delegation: a person who may release is asked once, with those lines, and their `release` agrees "
                 "to the whole block.")
    else:
        waits = " Nothing in its block needs a person, so it may be released by delegation."
    return Result(f"Filed {new}, class {klass} ({k.name}), from {key}, with its `## Consent` block in its "
                  f"description.{waits}{(' ' + lands) if lands else ''}{(' ' + left) if left else ''}",
                  {"issue": key, "filed": new, "class": klass, "consent": block, "for_person": person,
                   "as": by.name})


def _lines(d: dict) -> list[tuple[str, str]]:
    return [(str(x.get("kind") or "").strip().lower(), str(x.get("bound") or "")) for x in d.get("lines") or []]


def _named(ctx: Context, key: str, wanted: list[dict], register: list) -> dict[int, tuple[str, str]]:
    """{an item's number: (its key, its title)} for each item that names a sub-issue of `key` filed already (`key`),
    to plan as it is, as the control plane's plan named its children by key (cp/request.py:8 `plan --children
    STK-a:<lane>`), or `key` itself: planned onto itself, its own worker builds it (core.plans `names_itself`), until a
    review passed its own build. Refused, nothing filed, for a key that is no open sub-issue of `key`, or is a person's (a step,
    host-session work or an ask), as its plan check refused a child closed or a step (:473 `plan_check`, :408
    `not_plannable`), or is named twice."""
    out: dict[int, tuple[str, str]] = {}
    for n, item in enumerate(wanted, 1):
        k = str(item.get("key") or "").upper()
        if not k:
            continue
        if k in {x for x, _ in out.values()}:
            raise Refused(f"Refused, nothing filed: {k} is named by two items. Name each sub-issue once.")
        if k == key.upper():                    # the request itself: its own build is that item's work (STK-3460)
            req = ctx.ledger.get(f"board:{k}") if ctx.ledger is not None else None
            if req is not None and any(r.get("word") == review.PASS for r in req.data.get("reviews") or []):
                raise Refused(f"Refused, nothing filed: item {n} names {k} itself, whose own build passed review "
                              "already. From then on a plan names new items only.")     # cp/request.py:478-483
            out[n] = (k, str(item.get("title") or (req.data.get("title") if req else None) or k).strip())
            continue
        got = brief.replay(ctx.board.history(k), ctx.policy, register).get(f"board:{k}")
        if got is None or str(got.data.get("parent") or "").upper() != key.upper():
            raise Refused(f"Refused, nothing filed: item {n} names {k}, which is no sub-issue of {key}. Name only the "
                          f"issues filed under {key}.")
        if got.closed is not None:
            raise Refused(f"Refused, nothing filed: item {n} names {k}, which is closed (`{got.state}`), and a plan "
                          "starts nothing on closed work.")
        kind = intake.kind_of(got)
        if kind in ("step", "host", "ask"):
            whose = {"step": "a step, its person's", "host": "host-session work, a session's",
                     "ask": "an ask, its person's"}[kind]
            raise Refused(f"Refused, nothing filed: item {n} names {k}, which is {whose}, never an agent's.")
        out[n] = (k, str(item.get("title") or got.data.get("title") or k).strip())
    return out


def _earlier(ctx: Context, key: str, filed: list[str], titles: list[str], planned: set[str],
             register: list) -> dict[str, str]:
    """{an item's title, as plans.norm reads it: its key} for each key in `filed`: the items a call filed under `key`
    when the board then refused its plan comment. Refused, nothing filed, for a key that is no sub-issue of `key` or
    whose title is none of this call's items. A key already on the plan is left out."""
    out: dict[str, str] = {}
    for k in dict.fromkeys(f.upper() for f in filed):
        if k in planned:
            continue
        got = brief.replay(ctx.board.history(k), ctx.policy, register).get(f"board:{k}")
        title = plans.norm(str(got.data.get("title") or "")) if got else ""
        if got is None or str(got.data.get("parent") or "").upper() != key or title not in titles:
            raise Refused(f"Refused, nothing filed: {k} is no sub-issue of {key} with the title of one of these "
                          "items. Name in `filed` only the keys a refused `plan` call gave you.")
        out[title] = k
    return out


def _set_again(board, err: PartlyFiled) -> str:
    """Set the metadata the board did not take when it filed an item, on that same item: "" once set, else a sentence
    naming what is still unset. The plan comment, not the metadata, is what the watch reads."""
    try:
        if offers(board, "issues"):
            board.set_metadata(err.key, err.unset)
            return ""
    except Exception:  # noqa: BLE001 - the item exists and is on the plan; its marks wait for a person
        pass
    return f"{err.key} is filed without its {', '.join(err.unset)} metadata: set it on the board."


def _cells(ctx: Context, key: str, row, ledger, wanted: list[dict]) -> dict[int, str]:
    """{an item's number: its `cell` mark (core.plans `cell_text`)} for each item that names the matrix cell it fills
    (`cell`: an inventory line of the outcome item `key` serves, and a column of its matrix, as `_matrix` reads them), so
    the matrix needs no new comment for an item filed after it (STK-4159). Refused, nothing filed, for a cell its
    project's matrix does not hold, each named."""
    given = {n: i["cell"] for n, i in enumerate(wanted, 1) if i.get("cell")}
    if not given:
        return {}
    from mandately.core import phases           # it reads core.intake, which reads the engine
    project = str(row.data.get("project") or "").strip()
    m = _block_matrix(ctx, project, ledger) if project else None
    cols = phases.columns(row, ctx.policy, ledger, m)[0] if m is not None else []
    n = phases.outcome_number(row, ctx.policy, ledger)
    rows = [e["row"] for e in (m or {}).get("inventory") or () if n is not None and e.get("serves") == n]
    if not rows or not cols:
        raise Refused(f"Refused, nothing filed: an item names a `cell`, and {project or 'its project'} names no matrix "
                      f"for {key}: no inventory line of the outcome item it serves, or no column. File it without one.")
    problems, out = [], {}
    for k, c in given.items():
        line, col = " ".join(str(c["row"]).split()), str(c["column"]).strip()
        if line not in rows:
            problems.append(f"item {k}'s cell names `{line}`, which is no inventory line of outcome {n}")
        elif col not in cols:
            problems.append(f"item {k}'s cell names the column `{col}` (the columns are {', '.join(cols)})")
        else:
            out[k] = plans.cell_text(col, line)
    if problems:
        raise Refused("Refused, nothing filed: " + "; ".join(problems[:8]) + ". A cell is an inventory line of the "
                      f"outcome item {key} serves, by its words, and a column of its matrix.")
    return out


BRIEF_HEADING = re.compile(r"^\s{0,3}##\s*brief\s*$", re.I)     # the section `_with_brief` writes, and replaces
BRIEF_END = "<!-- mandately: end of brief -->"                   # the line that ends it, past the brief's own headings
SECTION_END = re.compile(r"^\s{0,3}#{1,2}\s")                    # what ends a `## Brief` without that line (a person's)


def _keyed(ctx: Context, wanted: list[dict], filed_as: dict[int, tuple[str, str]], cells: dict[int, str],
           afters: dict[int, tuple[str, ...]]) -> tuple[list[str], dict[str, tuple[str, str]], list[str]]:
    """Apply what an item named by its `key` gives beyond its place on the plan, as a filing does (STK-5737: a brief
    given with a key went nowhere): its brief into its description (`_with_brief`), and its `after` (`afters`, by its
    number: `_after`), `after_kind`, `waits_on` and `cell` marks, which the watch reads from the issue's metadata alone
    (core.waits `after_left`, `for_code` and `_words`, core.plans `CELL_MARK`), each only where it differs (STK-6039:
    its `after` was on its plan line alone, which dispatch reads, while the slots and the box read the mark). Its
    `title`, `role`, `after` and `serves` are the plan comment's too (core.dispatch `gate`), as a filed item's. Returns
    (the keys whose description it wrote, {key: (its brief, why not)} for each the board did not write, which the plan
    comment carries under its item, a sentence for each whose marks it could not set). New: the control plane's `plan --children STK-a:<lane>`
    (cp/request.py:8) took no brief."""
    names = selection.marks_of(ctx.policy)
    wrote: list[str] = []
    failed: dict[str, tuple[str, str]] = {}
    unset: list[str] = []
    for n, (k, _) in sorted(filed_as.items()):
        item = wanted[n - 1]
        brief_text = item["brief"].strip()
        marks = {**({names["after"]: ", ".join(afters[n])} if afters.get(n) else {}),
                 **({names["after_kind"]: item["after_kind"]} if item.get("after") and item.get("after_kind") else {}),
                 **({names["waits_on"]: item["waits_on"]} if item.get("waits_on") else {}),
                 **({plans.CELL_MARK: cells[n]} if n in cells else {})}
        if not brief_text and not marks:
            continue
        try:
            text, meta = _issue_now(ctx.board, k)
        except Exception as e:  # noqa: BLE001 - nothing was written: the brief goes on the plan, the marks are named
            text, meta, unread = None, {}, str(e).rstrip(".") or type(e).__name__
        else:
            unread = "the board gave no description to keep around it"
        marks = {m: v for m, v in marks.items() if str(meta.get(m) or "") != v}
        if marks:
            unset.append(_set_marks(ctx.board, k, marks))
        new = _with_brief(text, brief_text) if brief_text and text is not None else None
        if brief_text and text is None:
            failed[k] = (brief_text, unread)
        elif new is not None:
            try:
                ctx.board.set_description(k, new)
                wrote.append(k)
            except Exception as e:  # noqa: BLE001 - NotImplementedError, WritesOff or the board's refusal: on the plan
                failed[k] = (brief_text, str(e).rstrip(".") or type(e).__name__)
    return wrote, failed, unset


def _issue_now(board, key: str) -> tuple[str | None, dict]:
    """(issue `key`'s description as it reads now, its metadata) from its history: its `issue.created` carries the
    description as the board holds it now (the Multica connection's), every event the whole metadata; None for a
    description no event carries."""
    events = list(board.history(key))
    text = next((str(e.data.get("description") or "") for e in events
                 if e.kind == "issue.created" and "description" in e.data), None)
    meta = next((e.data["metadata"] for e in reversed(events) if isinstance(e.data.get("metadata"), dict)), {})
    return text, meta


def _with_brief(text: str, brief_text: str) -> str | None:
    """`text` with `brief_text` as its `## Brief` section, in place of the one there or else just above its consent
    heading (consent.HEADING), the rest kept; from that heading on, byte for byte, as the consent bound at a release
    is hashed (core.intake `digest`). The section it writes ends with the line `BRIEF_END`, so a later brief replaces
    exactly it, its own `##` headings included; a `## Brief` without that line (a person's) ends at its next heading,
    as nothing tells its own headings from the sections after it. None when its brief, or the text above that
    heading where it has none, holds the brief already."""
    lines = text.splitlines(keepends=True)
    cut = next((i for i, ln in enumerate(lines) if consent.HEADING.match(ln)), len(lines))
    head, tail = lines[:cut], "".join(lines[cut:])
    start = next((i for i, ln in enumerate(head) if BRIEF_HEADING.match(ln)), None)
    if start is None and brief_text in "".join(head):
        return None
    marked = None if start is None else \
        next((i + 1 for i in range(start + 1, len(head)) if head[i].strip() == BRIEF_END), None)
    end = len(head) if start is None else marked or \
        next((i for i in range(start + 1, len(head)) if SECTION_END.match(head[i])), len(head))
    if start is not None and "".join(head[start + 1:end]).replace(BRIEF_END, "").strip() == brief_text:
        return None
    before = "".join(head if start is None else head[:start]).strip("\n")
    after = "".join(head[end:]).strip("\n") if start is not None else ""
    body = "\n\n".join(p for p in (before, f"## Brief\n\n{brief_text}\n\n{BRIEF_END}", after) if p)
    return body + ("\n\n" if tail else "\n") + tail


def _set_marks(board, key: str, marks: dict[str, str]) -> str:
    """Set the marks `marks` on an item filed already (its `cell`: a `matrix` maps it too): "" once set, else a
    sentence naming those left unset."""
    try:
        if offers(board, "issues"):
            board.set_metadata(key, marks)
            return ""
    except Exception:  # noqa: BLE001 - the item is on the plan; its marks wait for a person
        pass
    one = len(marks) == 1
    return (f"{key}'s {and_list(f'`{m}`' for m in marks)} {'mark is' if one else 'marks are'} not set: set "
            f"{'it' if one else 'them'} as metadata on the board.")


# --- review -----------------------------------------------------------------------------------------------------------
def _builder(ctx: Context, actor: Actor | None, row, me: Actor | None) -> bool:
    """Is `actor` the builder of `row`'s work, whose end note's `Class fix:` line `_review` reads: its assignee, or the
    agent of a role that writes a change (core.roles WRITES); never `me`, the agent calling `review`, nor a Reviewer,
    so the review never passes on a line its own side wrote (STK-5624)."""
    if actor is None or actor.type == "bot" or (me is not None and actor.id == me.id) or \
            review.by_reviewer(actor, ctx.policy):
        return False
    return actor.id == row.data.get("assignee") or any(
        set(r.may) & set(core_roles.WRITES) and plans.acts_as(actor, r, ctx.policy) for r in ctx.register())


def _review(ctx: Context, args: dict) -> Result:
    """Post the Reviewer's or the Steward's review on `key`. A closed issue takes none: the Lander lands nothing on
    closed work (core.lander), so its pass would stand unlanded. Ported from the control plane's command table
    (policy/requests.yml:112-127: `approve` only in built, gated or merged, `request-changes` only in built, approved,
    gated or merged), whose cp/request.py:369-371 refused either on a closed row. The Conductor's pass on closed
    STK-5240 at 10:03Z on 2026-12-10 was taken and never landed."""
    key = ctx.issue(args)
    row, ledger = ctx.read(key)
    if row.closed is not None:
        raise Refused(f"Refused, nothing posted: {key} is closed (`{row.state}`), and the Lander lands nothing on "
                      "closed work, so a review of it counts for nothing. If more of it is to be done, file it as a new "
                      "request with plan's `request`, or ask a person to reopen it.")
    sha, word = str(args.get("sha") or "").strip().lower(), args["verdict"]
    findings = [f.strip() for f in args.get("findings") or [] if f.strip()]
    if word == review.CHANGES and not findings:
        raise Refused("Refused, nothing posted: `changes` needs your findings, one per item. Add them and call review "
                      "again.")
    none = args.get("lands") == "none"          # a pass with nothing to land (core.review NONE)
    if none and word != review.PASS:
        raise Refused("Refused, nothing posted: `lands: none` passes work with nothing to land. To send it back, call "
                      "review with `changes` and no `lands`.")
    if not none and not sha:
        raise Refused("Refused, nothing posted: a review names the commit it reviewed, its full `sha`. Work with no "
                      "commit to land is passed with `lands: none`.")
    if none and ctx.ledger is not None and (why := review.pending(key, ctx.policy, ctx.ledger)):
        raise Refused(f"Refused, nothing posted: something on {key} lands: {'; '.join(why)}. Review it at its head.")
    if word == review.PASS and not none and (request := review.repeat_of(row, ctx.policy, ledger)):
        mine = sorted(ctx.board.history(key), key=lambda e: e.at)
        said = [str(e.data.get("text") or "") for e in mine
                if e.kind == "issue.comment" and _builder(ctx, e.actor, row, ctx.who(key))]
        lines = review.engine_lines(ctx.folders, sha, list(ctx.policy.repeats.get("engine") or ()))
        if why := review.class_fix(key, request, sha, lines, review.fix_of("\n".join(said))):
            raise Refused(why)
        theirs = mine if request == key else sorted(ctx.board.history(request), key=lambda e: e.at)
        if why := repeats.unplanned(key, request, theirs, ctx.policy, ledger):     # its plan named its class
            raise Refused(why)
    leak = _secret(*findings)
    if leak:
        raise Refused(f"Refused, nothing posted: the findings hold what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    agent = ctx.who(key)
    if agent is not None and steward.is_steward(agent, ctx.policy):
        pass                                    # the Steward's review (core.steward): never the Reviewer's too
    elif not ctx.policy.reviewers:
        raise Refused(f"Refused, nothing posted: {ctx.policy.no_reviewer} A review counts only from the agent of a "
                      "role that may review.")
    elif agent is None or not review.by_reviewer(agent, ctx.policy):
        this = f"this run is {agent.name}'s" if agent else "this is a person's session"
        raise Refused(f"Refused, nothing posted: a review counts only from {' or '.join(ctx.policy.reviewers)}, and "
                      f"{this}.")
    if none:
        comment = ctx.board.comment(key, review.text(review.NONE, sha, findings))
        return Result(f"Your review is on {key}. It passes it with nothing to land: {key} closes once nothing on it is "
                      "open. A later hand-in or review takes this pass away.",
                      {"issue": key, "posted": comment, "sha": sha or None, "verdict": word, "lands": "none"})
    comment = ctx.board.comment(key, review.text(word, sha, findings))
    said = "It passes" if word == review.PASS else "It asks for changes at"
    return Result(f"Your review is on {key}. {said} {sha[:7]}. The merge check counts it while {sha[:7]} is the "
                  "change's latest commit.", {"issue": key, "posted": comment, "sha": sha, "verdict": word})


# --- explain ----------------------------------------------------------------------------------------------------------
def _explain(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    leak = _secret(args["reason"])
    if leak:
        raise Refused(f"Refused, nothing recorded: the reason holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    if ctx.ledger is None:
        return _send(ctx, key, "explain", args)
    agent = ctx.who(key)
    if agent is None:
        agent = ctx.board.account
    if agent is None:
        raise Refused("Refused, nothing recorded: your board does not say whose account this is, so the explanation "
                      "would name nobody.")
    by = ctx.policy.person(agent.id)
    try:
        done = proposals.explain(ctx.ledger, key, args.get("event"), by,
                                 "agent" if agent.type == "agent" or ctx.policy.is_agent(by) else "person",
                                 args["reason"], datetime.now(timezone.utc))
    except ValueError as e:
        raise Refused(str(e)) from e
    d = done.difference
    data = {"issue": d.issue, "event": d.event, "table": d.table, "recorded": done.recorded, "by": d.by,
            "reason": d.why, "waiting": done.waiting}
    said = (f"Your explanation of the difference on {d.issue} ({d.event}) is on the ledger. The widening on evidence "
            "counts it as explained." if done.recorded else
            f"The difference on {d.issue} ({d.event}) is explained already, by {d.by}. Nothing was recorded.")
    more = (f" {done.waiting} more on {d.issue} {'waits' if done.waiting == 1 else 'wait'} for an explanation."
            if done.waiting else "")
    return Result(said + more, data)


# --- heal -------------------------------------------------------------------------------------------------------------
def _healer(ctx: Context, agent: Actor | None):
    """The role that may `heal` whose agent `agent` is (core.plans `acts_as`), or None."""
    return next((r for r in ctx.register() if "heal" in r.may and agent is not None
                 and plans.acts_as(agent, r, ctx.policy)), None)


def _heal(ctx: Context, args: dict) -> Result:
    key = ctx.issue(args)
    agent = ctx.who(key)
    role = _healer(ctx, agent)
    if role is None:
        may = [r.agent for r in ctx.register() if "heal" in r.may and r.agent]
        raise Refused(f"Refused, nothing changed: only the agent of a role that may `heal` sorts a finding, from its "
                      f"own run on the finding's issue. Your register gives that to "
                      f"{or_list(may) if may else 'no agent'}.")
    says = " ".join(str(args["says"]).split())
    leak = _secret(says)
    if leak:
        raise Refused(f"Refused, nothing changed: what you say holds what looks like a credential ({', '.join(leak)}). "
                      "Name a secret, never write it.")
    word = commands.parse(says, ctx.policy.words)
    if word is not None:
        raise Refused(f"Refused, nothing changed: `{word.word}` is a word your board reads as a command, and the "
                      "doctor says none: `release`, `go` and `ship` are a person's. Say what you found in other words.")
    if ctx.ledger is None:                      # the findings are on the watch's ledger: it sorts it (`_send`)
        return _send(ctx, key, "heal", args)
    try:                                        # the finding the wake named, never another (STK-5340)
        found = heals.to_sort(key, ctx.ledger, args.get("finding"), role.name, ctx.control)
    except heals.Refusal as e:
        raise Refused(f"Refused, nothing changed: {e}") from e
    try:
        did = heals.sort(found, args["sort"], args.get("act") or "", says, agent, role, ctx.policy, ctx.ledger,
                         ctx.register(), ctx.board, ctx.now or datetime.now(timezone.utc), ctx.control)
    except heals.Refusal as e:
        raise Refused(f"Refused, nothing changed: {e}") from e
    except heals.Failed as e:
        raise Again(f"Your board refused the write ({e}). Nothing was recorded: call heal again.") from e
    return Result(did, {"issue": key, "finding": found.id, "kind": found.data.get("kind"), "sort": args["sort"],
                        "act": args.get("act") or ""})


# --- rerun ------------------------------------------------------------------------------------------------------------
def _rerun(ctx: Context, args: dict) -> Result:
    from mandately.core import integrator
    key = ctx.issue(args)
    if ctx.ledger is None:                      # the Integrator reads its ask from the watch's ledger (`_send`)
        return _send(ctx, key, "rerun", args)
    agent = ctx.who(key)
    want = (args.get("change") or "").strip()
    open_ = [r for r in ctx.ledger.rows(kind="land", open_only=True) if str(r.data.get("issue") or "").upper() == key
             and (not want or r.id.removeprefix("git:") == want)]
    if len(open_) != 1:
        refs = sorted(r.id.removeprefix("git:") for r in ctx.ledger.rows(kind="land", open_only=True)
                      if str(r.data.get("issue") or "").upper() == key)
        raise Refused(f"Refused, nothing asked: {key} has " + ("no open change" if not refs else
                      f"{len(refs)} open changes ({', '.join(refs)}): name one in `change`") + ".")
    row = open_[0]
    ref, sha = row.id.removeprefix("git:"), str(row.data.get("head_sha") or "")
    if not sha:
        raise Refused(f"Refused, nothing asked: the ledger holds no commit of {ref} yet. Try again after the next pass.")
    mark = json.loads(ctx.ledger.marks(integrator.FRESH).get(integrator.FRESH + ref) or "{}")
    done, cap = integrator.reruns_at(mark, sha), ctx.policy.reruns
    # a required check its builder was told is red at this head (core.integrator `_red`), with re-runs left: the
    # Integrator honours an ask only then, so a box FAIL beside it asks for both
    red = ctx.ledger.marks(integrator.RED).get(integrator.RED + ref) == sha and done < cap
    box = _box_again(ctx, key, agent, row, ref, sha, red)
    if box is not None and not red:
        return box
    if done >= cap:
        raise Refused(f"Refused, nothing asked: {ref}'s failed jobs at {sha[:7]} ran again {done} time(s), and your "
                      f"rules allow {cap} a commit (lifecycle.yml `change.reruns`). Fix the red, or push a new commit, "
                      "which runs its checks afresh.")
    by = ctx.policy.person(agent.id) if agent else "a session"
    now = ctx.now or datetime.now(timezone.utc)
    ctx.ledger.set_mark(integrator.RERUN_ASK + ref, json.dumps({"sha": sha, "by": by, "at": now.isoformat()}))
    if box is not None:
        return Result(f"Asked: the box check of {ref} failed at {sha[:7]}, so its test box runs it again once on the "
                      "next pass, as a new `recheck`, and the Integrator runs the failed jobs of its red required "
                      f"checks there again ({done + 1} of {cap} for this commit). Both verdicts come on your issue as "
                      "before. End your run, or go on with other work.",
                      {**box.data, "rerun": done + 1, "of": cap})
    return Result(f"Asked: the Integrator runs the failed jobs of {ref} at {sha[:7]} again on its next pass, if a "
                  f"required check is red there ({done + 1} of {cap} for this commit). The land row records it, and a "
                  "red that comes back goes to you as before. End your run, or go on with other work.",
                  {"issue": key, "change": ref, "sha": sha, "rerun": done + 1, "of": cap})


def _box_again(ctx: Context, key: str, agent: Actor | None, row, ref: str, sha: str, red: bool) -> Result | None:
    """`rerun` on a change whose box check failed at its head (core.minter `verdict_for`), or whose box check runs again
    there already: the check runs again once at that head, as the Minter's own run after a fix does (core.minter `again`,
    its mark AGAIN, a `recheck` of Mandately's own that `wanted` reads). None for any other change: the Integrator's
    failed jobs, as before. `red`: a required GitHub check is red there too, with re-runs left, so `_rerun` asks the
    Integrator as well, and once the box ran again its later calls go to the Integrator alone. A box FAIL holds no red job at the head, so the Integrator's re-run ran nothing: STK-5165's
    #1936 on 2026-12-07, STK-5390 on 12-12 and STK-5403's #2045 on 12-14 each waited until the Conductor set `recheck`
    by hand. The control plane re-ran a box check only on its own reasons (tools/boxminter.py:1237 `rerun_owed`) and an
    agent asked a person for a `recheck`; it had no agent's re-run of a box check."""
    from mandately.core import minter
    want = minter.wanted(minter.at_row(row), ctx.ledger, ctx.policy)
    mark = json.loads(ctx.ledger.marks(minter.AGAIN).get(minter.AGAIN + ref) or "{}")
    got = minter.verdict_for(want, ctx.ledger) if want is not None else None
    again = mark.get("sha") == sha and bool(mark.get("fix"))
    if want is None or got is True or got is None and not again:
        return None
    if again and red:
        return None
    if again:
        raise Refused(f"Refused, nothing asked: the box check of {ref} at {sha[:7]} ran again once already, or runs "
                      "again now. Its verdict comes on your issue. A FAIL there is your change's to fix, or push a new "
                      "commit.")
    by = ctx.policy.person(agent.id) if agent else "a session"
    now = ctx.now or datetime.now(timezone.utc)
    ctx.ledger.set_mark(minter.AGAIN + ref, json.dumps({"sha": sha, "fix": "rerun", "by": by, "at": now.isoformat()}))
    ctx.ledger.record(Transition(row.id, now, row.state, agent.id if agent else by, "agent" if agent else "person",
                                 from_state=row.state, event=f"box:{want.key}#again", verdict="record",
                                 rule="minter.again", reason=f"{by} asked through `rerun`: the box check of {ref} at "
                                 f"{sha[:7]} runs again once.", data={"sha": sha, "fix": "rerun", "tests": []}))
    return Result(f"Asked: the box check of {ref} failed at {sha[:7]}, so its test box runs it again once on the next "
                  "pass, as a new `recheck`. No GitHub job is red there to run again. Its verdict comes on your issue "
                  "as before. End your run, or go on with other work.",
                  {"issue": key, "change": ref, "sha": sha, "box": "again"})


# --- sent: a call the watch records, from a run with no ledger ---------------------------------------------------------
KEPT = ("explain", "heal", "rerun")     # the tools whose record is the watch's ledger alone
SENT = ("Sent to Mandately's watch through the `{tool}` tool: it records the call below on its next pass and answers "
        "here.")
_SENT = re.compile(r"^Sent to Mandately's watch through the `(?P<tool>[a-z]+)` tool: ")    # read as text: the one shape
_CALL = re.compile(r"^```json\r?\n(?P<call>\{.*\})\r?\n```\s*$", re.M)         # `_send` writes, as core.review's
SENT_MARK = "sent:"                     # a call the pass heard and has not run yet, by its comment's event id


def _send(ctx: Context, key: str, tool: str, args: dict) -> Result:
    """A call of a KEPT tool where this server holds no ledger, after every check the tool makes from the board alone:
    posted on `key` as the run's own login, for the watch to run (`heard`, `answer`). Refused, as before, in a session a
    person started, which has no run to answer for."""
    if ctx.board is None or ctx.who(key) is None:
        raise Refused(f"`{tool}` records on the ledger `mand watch` keeps, and "
                      f"{ctx.no_ledger or 'this server was started without it'}. It works where the watch keeps its "
                      "ledger, or with `mand mcp --state` set to that folder. Nothing was recorded.")
    call = json.dumps({k: v for k, v in args.items() if k != "issue"}, ensure_ascii=False, sort_keys=True)
    posted = ctx.board.comment(key, f"{SENT.format(tool=tool)}\n\n```json\n{call}\n```")
    return Result(f"Sent to Mandately's watch on {key}: this server holds no ledger, so the watch runs your `{tool}` "
                  f"on its next pass, as you, and says on {key} what it did or why it did not. Do not call {tool} "
                  "again for this: end your run, or go on with other work.",
                  {"issue": key, "posted": posted, "sent": tool})


def heard(event: Event, t: object, policy: PolicySet, ledger) -> bool:
    """Keep the call an agent's run posted (`_send`) as the pass records its comment (`t`, its transition), writes on
    or off: a mark a comment, which `answer` takes on this pass or a later one. It counts only from an agent's login,
    unedited and with no credential in it (the tool refuses one): the same text from a person counts for nothing."""
    if t is None or event.kind != "issue.comment" or event.data.get("edited") or not event.id:
        return False
    if event.actor.type != "agent" and not policy.is_agent(event.actor.id):
        return False
    text = str(event.data.get("text") or "").strip()
    head, call = _SENT.match(text), _CALL.search(text)
    if head is None or call is None or head["tool"] not in KEPT or _secret(text):
        return False
    ledger.set_mark(SENT_MARK + event.id, json.dumps({"tool": head["tool"], "issue": event.ref, "call": call["call"],
                                                      "actor": [event.actor.id, event.actor.name, event.actor.type],
                                                      "at": event.at.isoformat()}))
    return True


def answer(board, policy: PolicySet, ledger, register: list | None, control: str | None, now: datetime) -> list[str]:
    """Each call that waits (SENT_MARK), checked against its tool's schema and run as the agent that sent it, on the
    issue its comment is on, with the watch's ledger and board; its answer said on that issue, mentioning nobody, and
    its mark dropped. A write the board refused (`Again`) leaves the mark for the next pass. What the board did not
    take, one line each."""
    from mandately.core.mcp import check
    failed: list[str] = []
    waiting = [(name, json.loads(raw)) for name, raw in ledger.marks(SENT_MARK).items() if raw]
    for name, sent in sorted(waiting, key=lambda w: (str(w[1].get("at")), w[0])):     # in the order they were said
        tool = next((t for t in TOOLS if t.name == sent.get("tool") and t.name in KEPT), None)
        if tool is None:
            ledger.set_mark(name, None)
            continue
        who = Actor(*sent["actor"])
        try:
            args = {**json.loads(sent["call"]), "issue": sent["issue"]}
            wrong = check(tool.schema, args)
            r = Result(f"Nothing was done: {'; '.join(wrong)}.", error=True) if wrong else tool.run(Context(
                policy=policy, board=board, on=True, ledger=ledger, roles=register, control=control, now=now,
                actor=who), args)
        except Exception as e:  # noqa: BLE001 - as the server answers a failure (core.mcp `call`): said, never the pass
            r = Result(f"Mandately could not do this: {str(e).rstrip('.') or type(e).__name__}. Nothing was done.",
                       error=True)
        if (r.data or {}).get("again"):
            continue
        ledger.set_mark(name, None)
        try:
            board.comment(sent["issue"], f"Mandately's watch ran {who.name}'s `{tool.name}` from the comment above. "
                                         f"{r.text}")
        except Exception as e:  # noqa: BLE001 - one refused note never stops the pass; the record stands
            failed.append(f"{sent['issue']}: the answer to {who.name}'s `{tool.name}`: {e}")
    return failed


# --- the list ---------------------------------------------------------------------------------------------------------
def _issue_arg(required: bool = False) -> dict:
    return {"type": "string", "pattern": KEY, "maxLength": 40,
            "description": "your issue's key, like WX-12" + ("" if required else
                                                             "; else the one your branch names")}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


LINE = {"type": "string", "minLength": 1, "maxLength": 500}
FROM = {"type": "string", "minLength": 1, "maxLength": plans.FROM_MAX, "pattern": r"^[^\n]+$",
        "description": "what you proposed it from, in one line"}
ITEMS = {"type": "array", "items": LINE, "maxItems": 30}

TOOLS = [
    Tool("brief", "Your issue and its rules",
         "Your issue's state, its impact class and whose word it needs, whether it waits for a release or is on hold, "
         "its consent (the paths and keys it may use), the paths that always need the owner's go, and the asks on it "
         "with their replies. Call it first, and again after a compaction.",
         _obj({"issue": _issue_arg()}, []), _guard(_brief)),
    Tool("bounds", "May these paths change",
         "For each path: inside your issue's consent, outside it, or always needing the owner's go. Call it before you "
         "change a path the brief's scope does not name.",
         _obj({"issue": _issue_arg(), "paths": {"type": "array", "items": {"type": "string", "minLength": 1,
                                                                            "maxLength": 300},
                                                "minItems": 1, "maxItems": 100},
               "repo": {"type": "string", "maxLength": 140, "description": "owner/name, when the consent names "
                                                                           "several repositories"}}, ["paths"]),
         _guard(_bounds)),
    Tool("ask", "Ask a person to decide",
         "Ask the person who decides, about your issue, in the one ask shape: one question, the replies with what "
         "each does, the one you recommend, and what happens with no answer. Refused unless it is clear; it goes to "
         "one person, on an ask issue under yours where your board files one, and brief shows the reply.",
         _obj({"issue": _issue_arg(),
               "kind": {"type": "string", "enum": list(asks.AGENT_KINDS),
                        "description": "decide, or test when they must look or try; go, ship or release only when a "
                                       "reply begins with that word"},
               "question": {"type": "string", "minLength": 1, "maxLength": 200,
                            "description": "one line: what they must decide"},
               "why": {"type": "string", "minLength": 1, "maxLength": 600, "description": "why it is theirs"},
               "options": {"type": "array", "minItems": 1, "maxItems": 4,
                           "items": _obj({"reply": {"type": "string", "minLength": 1, "maxLength": 60,
                                                    "description": "the exact words they reply"},
                                          "does": {"type": "string", "minLength": 1, "maxLength": 200}},
                                         ["reply", "does"])},
               "recommended": {"type": "string", "minLength": 1, "maxLength": 60,
                               "description": "one of the replies, or none"},
               "why_no_recommendation": {"type": "string", "maxLength": 200},
               "if_no_answer": {"type": "string", "minLength": 1, "maxLength": 300,
                                "description": "what happens meanwhile"},
               "details": {"type": "string", "maxLength": 2000, "description": "anything else, after the shape"},
               "same": {"type": "boolean", "description": "test only: true when nothing should change, so the look "
                                                          "kit compares each frame with the frame before"},
               "to": {"type": "string", "minLength": 1, "maxLength": 60,
                      "description": "a role your rules let you ask instead of a person (lifecycle.yml `asks.roles`), "
                                     "such as Conductor: agent work, which no person is asked"}},
              ["kind", "question", "why", "options", "recommended", "if_no_answer"]),
         _guard(_ask)),
    Tool("step", "File a step for a person",
         "File one thing only a person can do (a secret, a grant, a machine you cannot reach) as a step for them, "
         "under your issue: what to do, the command that does it on their machine, the exact text its output holds "
         "when it worked, and the word they reply. Never put a secret in it: the command reads it on their machine. "
         "Set `blocks` only when other work or the running system cannot go on until the step is done: then the "
         "person may be asked at once. Set `action` only on the step that carries out the act an `action:` line of "
         "the work's consent names (a publish, a release run), never on a rehearsal or a setup step before it: work "
         "whose consent names an action closes after its merge only once such a step is done.",
         _obj({"issue": _issue_arg(), "do": {"type": "string", "minLength": 1, "maxLength": 300},
               "run": {"type": "string", "maxLength": 1000,
                       "description": "one line the person's shell runs, in a fresh checkout of the repository's "
                                      "main branch, and that ends: join commands with `&&`, so a failure stops it, "
                                      "write any file it reads in that folder, and never start a server that keeps "
                                      "running"},
               "expect": {"type": "string", "maxLength": 200,
                          "description": "the exact text the output holds when it worked, matched as written: "
                                         "`README.md`, not a sentence about it"},
               "returns": {"type": "string", "maxLength": 500,
                           "description": "the files the command makes that you need back, comma separated, each "
                                          "relative to the folder it runs in or starting with `/` or `~`, at most 8 "
                                          "of 10 MB: the person sees them named before they run it, and after a run "
                                          "that worked their runner attaches those files, and only those, to your "
                                          "issue. The command never attaches or posts anything itself"},
               "reply": {"type": "string", "pattern": r"^[A-Za-z][\w-]{0,30}$", "description": "one word"},
               "person": {"type": "string", "maxLength": 200, "description": "as your rules name them; else the "
                                                                              "person the work's asks go to, or the "
                                                                              "owner"},
               "blocks": {"type": "string", "maxLength": 200,
                          "description": "what cannot go on until the step is done: the keys of the issues that wait "
                                         "on it (WX-12, WX-13), or `live` when the running system needs it. Leave it "
                                         "out when nothing waits on it"},
               "action": {"type": "boolean",
                          "description": "true when this step carries out the action the consent of the work it is "
                                         "on, or that `blocks` names, gives in an `action:` line"},
               "after": {"type": "string", "maxLength": 200,
                         "description": "the issues it can only be done after, by key (WX-12, WX-13): its person sees "
                                        "it once each is done, or, for your own issue or one above it, once its "
                                        "change has merged. Leave it out when it can be done now"},
               "after_kind": {"type": "string", "enum": ["code"],
                              "description": "code when it waits for the code of the issues in `after`, merged and "
                                             "live where it runs, at a deploy where your rules read one (production, "
                                             "for a product repository). Leave it out when the merge is enough"},
               "day": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$",
                       "description": "the day it can be done from, YYYY-MM-DD: its person sees it that day"}},
              ["do"]),
         _guard(_step)),
    Tool("note", "Leave your end note",
         "Post your end note on your issue: what you did, what you changed, what you checked, and what is still "
         "unchecked. A run that found nothing for it to do, such as a wake on work that waits for its merge or for a "
         "person, leaves no note. When a time limit woke you on work that waits, name what it waits on in `waits_on`. "
         "It goes into the work's waits_on mark, and nobody is asked about the work while it stands. Once it ends, the "
         "time limit wakes you again. Open it with what ends it: an ask answered (answered WX-9), an issue released, "
         "closed or merged (released WX-7, merged WX-7), its code live (live WX-7), a day still to come, or a time "
         "in UTC still to come (such as 2026-12-14T07:30Z, for a wakeup later today). A wait on a person is the ask "
         "to them: ask them first, with `ask`, then name its issue. It refuses a wait that names none of them, one "
         "that only the work or an issue above it closing ends, and one whose end came already.",
         _obj({"issue": _issue_arg(), "summary": {"type": "string", "minLength": 1, "maxLength": 1000},
               "changed": ITEMS, "checked": ITEMS, "unchecked": ITEMS,
               "waits_on": {"type": "string", "minLength": 1, "maxLength": 300, "pattern": r"^[^\n]+$",
                            "description": "what the work waits on, opening with what ends it, like answered "
                                           "WX-9, merged WX-7, 2026-12-14 or 2026-12-14T07:30Z, then its words"},
               "class_fix": {"type": "string", "minLength": 1, "maxLength": 300, "pattern": r"^[^\n]+$",
                             "description": "work for a repeat request: which class fix it is (rule row, new kind, "
                                            "adapter, reply binding or verifier), then what it covers beyond the "
                                            "times listed, like verifier: every escape line on a code file. The "
                                            "review of one that adds engine code needs it"}}, ["summary"]),
         _guard(_note)),
    Tool("propose", "Propose a change to a skill or a doc",
         "Propose new text for one file under skills/ or docs/: Mandately opens a pull request with it on a new "
         "branch, names your issue in its title and puts your why in its description. The merge check decides it like "
         "any other change: the file must be inside your issue's consent, and a skill waits for the owner's go when "
         "your rules say so. Returns the pull request and its "
         "address. A path outside skills/ and docs/, or a text with a credential in it, is refused.",
         _obj({"issue": _issue_arg(),
               "path": {"type": "string", "minLength": 1, "maxLength": 300,
                        "description": "the file, from the repository's root, like skills/review/SKILL.md"},
               "text": {"type": "string", "minLength": 1, "maxLength": 200_000,
                        "description": "the whole new file, exactly as it should read"},
               "why": {"type": "string", "minLength": 1, "maxLength": 2000,
                       "description": "why it should change: what you learned, and where"}}, ["path", "text", "why"]),
         _guard(_propose)),
    Tool("inbox", "What waits on a person",
         "What waits on a person, the owner unless you name one: their open asks with the replies each takes, each "
         "exception marked with its kind, their open steps, the issues waiting for their release, and the issues "
         "assigned to them that are neither an ask nor a step. Then, apart and never counted as asks, the reads their "
         "zoom made in the last 7 days. Read from the ledger the watch keeps; it changes nothing.",
         _obj({"person": {"type": "string", "minLength": 1, "maxLength": 200,
                          "description": "as your rules name them; else the owner"}}, []),
         _guard(_inbox)),
    Tool("review", "Review a change",
         "For the Reviewer's or the Steward's run: post your review of a change on its issue, at the commit you "
         "reviewed: `pass`, or `changes` with your findings. The merge check counts it only from your team's Reviewer "
         "or Steward, and only while that commit is the change's latest. A later push needs a new review. Work with "
         "nothing to land (a read: no commit, no change) is passed with `lands: none`, `sha` left out or the head the "
         "read was made at: it closes once nothing on it is open, and it is refused while a change names the issue or "
         "an agent's branch of it has a commit main lacks. A closed issue takes no review: file more work as a new "
         "request with plan's `request`, or ask a person to reopen it. A pass of work for a repeat request that adds "
         "engine code is refused until its builder's end note names its class fix, in a line `Class fix:`. Only the "
         "builder's comments count: its assignee's, or a building role's, never yours. Any pass of such work is "
         "refused until the request's plan has filled its two sections, its class and its done-when, with a check "
         "that names more than the issues the request lists.",
         _obj({"issue": _issue_arg(),
               "sha": {"type": "string", "pattern": "^[0-9a-fA-F]{40}$",
                       "description": "the commit you reviewed, the change's latest: its full 40-character hash, as "
                                      "the review request names it; with `lands: none`, optional"},
               "verdict": {"type": "string", "enum": list(review.WORDS),
                           "description": "pass, or changes when something must change first"},
               "lands": {"type": "string", "enum": ["none"],
                         "description": "none: pass work with nothing to land (no commit, no change), which closes it"},
               "findings": {**ITEMS, "description": "what you found, one item each; needed with changes"}},
              ["verdict"]),
         _guard(_review)),
    Tool("plan", "Draft a request, split a released one into items, map its matrix, or file new work",
         "File new work your issue found (a follow-up, a defect, a new request) with `request`: its title, its brief "
         "(the first line your team routes by, the goal, the change, done when), its class, its playbook and the "
         "outcome item it serves, so a person's release finds its filing complete, and its consent: the "
         "paths it will change, the keys it will use (`[]` for none), and every other line its class needs or the "
         "work will need, a spend, a go path or an action. The tool writes the `## Consent` block into its "
         "description, so a person's release agrees to it as filed; it is refused, nothing filed, while a line its "
         "class needs is missing. "
         "Before a request is released, post your draft of it with `draft`: its playbook, its class, its kind of work "
         "and its consent (the paths it may change, the keys of keys.yml it may use, and any other line its class "
         "needs), each with what you proposed it from. The kind is plain for an incident (defect) and an epic "
         "(feature); for the other playbooks propose one and say why, and the person is asked. Nobody picks these by "
         "hand: a person who may release confirms your draft or edits it, and then it binds. "
         "Once released, file the plan with `items`. Each item becomes a sub-issue under it, with a title, the brief it is "
         "built from, the role it goes to, the items and issues it waits on and what it serves. An item with a `key` "
         "names a "
         "sub-issue filed under the request already: it is planned as it is, and nothing is filed for it. Each item "
         "carries the request's "
         "consent, never more: a title or brief with its own consent heading is refused, as only a person sets "
         "consent. An item without `serves` is filed; when the request's project lists outcomes, the watch asks a "
         "person about it. One "
         "comment on the request then lists the plan in order. The watch gives each item to its role's agent when it "
         "is released, what it waits on is closed and a slot is free. Only the agent of a role that may plan calls "
         "it, from its run on the request. A second call files only the items whose titles the plan lacks, and none "
         "it names in `filed`. A plan that needs a paid step names it in `spend` (the pot, the estimate and what it "
         "buys): its items wait until it is approved, by the Reviewer inside the pot's caps or by the owner past "
         "them, and a step approved for another plan starts none of them. "
         "Where your project's `## Outcomes` block lists an `inventory:`, map the breakdown with `matrix`, alone, once "
         "its items are filed: each row of the inventory lines of the outcome item it serves, each column of its "
         "playbook's definition of done and its project's own, holds an item's key, or `n/a: <reason>`. A blank cell "
         "is refused. While its phase reads the matrix (an epic's shape), the items are filed before its release, "
         "and wait for it. An item filed once the matrix is on the request names the cell it fills in `cell`, or the "
         "watch asks about it on the item, never on the request, until a cell names it.",
         _obj({"issue": _issue_arg(),
               "items": {"type": "array", "minItems": 1, "maxItems": 30, "description": "the items of a released "
                                                                                        "request, in the order they "
                                                                                        "are built",
                         "items": _obj({"key": {"type": "string", "pattern": KEY, "maxLength": 40,
                                                "description": "a sub-issue filed under the request already, to plan "
                                                               "as it is instead of filing one, or the request "
                                                               "itself, for a request one worker builds alone: its "
                                                               "title and brief may then be left out. A brief given "
                                                               "with it is written into that issue's description, "
                                                               "above its consent block, which stays as it is, and "
                                                               "its after_kind, waits_on and cell are set on it"},
                                        "title": {"type": "string", "minLength": 1, "maxLength": 200,
                                                  "pattern": r"^[^\n]+$", "description": "one line"},
                                        "brief": {"type": "string", "minLength": 1, "maxLength": 20_000,
                                                  "description": "what the item is built from: what to change, "
                                                                 "how to check it, what is out of scope"},
                                        "role": {"type": "string", "minLength": 1, "maxLength": 80,
                                                 "description": "the role it goes to, as your register names it, "
                                                                "like Builder"},
                                        "after": {"type": "array", "maxItems": 30,
                                                  "items": {"anyOf": [{"type": "integer", "minimum": 1},
                                                                      {"type": "string", "pattern": KEY,
                                                                       "maxLength": 40}]},
                                                  "description": "what it waits on: an item of this list by its "
                                                                 "number, 1 for the first, and an issue outside the "
                                                                 "plan by its key, like WX-12. An item is met at its "
                                                                 "merge, the request itself at its own land, not its "
                                                                 "close, another issue at its close. A key of the "
                                                                 "request or above it, or of work that waits back on "
                                                                 "the item, is refused"},
                                        "after_kind": {"type": "string", "enum": ["code"],
                                                       "description": "code when it waits for the code of the items "
                                                                      "in `after`, merged and live where it runs (at "
                                                                      "a deploy where your rules read one: production "
                                                                      "for a product repository), not for them to "
                                                                      "close. Leave it out when the merge is enough"},
                                        "waits_on": {"type": "string", "minLength": 1, "maxLength": 300,
                                                     "pattern": r"^[^\n]+$",
                                                     "description": "the day or the time in UTC it "
                                                                    "waits until, like 2026-11-19: its waits_on "
                                                                    "mark, which holds it until then. An issue goes "
                                                                    "in `after`, and a person is asked once the item "
                                                                    "is filed. A brief's first line holds nothing"},
                                        "serves": {"type": "string", "pattern": rf"^(?:{plans.SERVES})$",
                                                   "maxLength": 40,
                                                   "description": "what it serves: the outcome item of the "
                                                                  "request's project by its number in the list, "
                                                                  "like 2, or the key of a standing issue, like "
                                                                  "WX-3"},
                                        "cell": {**_obj({"row": {"type": "string", "minLength": 1, "maxLength": 300,
                                                                 "pattern": r"^[^\n|]+$",
                                                                 "description": "the inventory line's words, before "
                                                                                "`, serves`"},
                                                         "column": {"type": "string", "pattern": "^[a-z][a-z_]*$",
                                                                    "maxLength": 40,
                                                                    "description": "the column, like tests"}},
                                                        ["row", "column"]),
                                                 "description": "the matrix cell it fills, where the request's "
                                                                "project lists an inventory: a row of the outcome "
                                                                "item the request serves and a column of its "
                                                                "matrix. An item under a mapped request that no "
                                                                "cell names is asked about on the item"}},
                                       ["role"])},
               "spend": _obj({"pot": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]*$", "maxLength": 40,
                                      "description": "the pot it draws on, as prices.yml names it, like cash, or a "
                                                     "kind of paid step that draws on one, like aws"},
                              "usd": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000,
                                      "description": "the estimate, in prices.yml's currency"},
                              "what": {"type": "string", "minLength": 1, "maxLength": 200, "pattern": r"^[^\n]+$",
                                       "description": "what it buys, in one line"}},
                             ["pot", "usd", "what"]),
               "filed": {"type": "array", "maxItems": 30, "items": {"type": "string", "pattern": KEY,
                                                                    "maxLength": 40},
                         "description": "only after a refusal that names items on no plan: those keys, so a "
                                        "second call files none of them twice"},
               "matrix": _obj({"rows": {"type": "array", "minItems": 1, "maxItems": 500,
                                        "description": "each row of the inventory lines of the outcome item it "
                                                       "serves, by the line's words",
                                        "items": _obj({"row": {"type": "string", "minLength": 1, "maxLength": 300,
                                                               "description": "the inventory line's words, before "
                                                                              "`, serves`"},
                                                       "cells": {"type": "object", "additionalProperties": {
                                                           "type": "string", "minLength": 1, "maxLength": 300},
                                                                 "description": "each column by its word: an item's "
                                                                                "key, like WX-31, or `n/a: <reason>`"}},
                                                      ["row", "cells"])}},
                             ["rows"]),
               "draft": _obj({"project": {"type": "string", "minLength": 1, "maxLength": 100,
                                          "description": "the board project whose work it is, as your board lists "
                                                         "it; Mandately puts the request there when it is in none"},
                              "playbook": {"type": "string", "minLength": 1, "maxLength": 40,
                                           "description": "how it runs: change, epic, measurement, incident, "
                                                          "rollout, or one your rules add"},
                              "playbook_from": FROM, "class": {"type": "string", "minLength": 1, "maxLength": 20,
                                                               "description": "its impact class, as classes.yml names "
                                                                              "it, like C"},
                              "class_from": FROM,
                              "kind": {"type": "string", "enum": list(core_playbooks.KINDS),
                                       "description": "what it counts as in reports; for an incident or an epic, "
                                                      "leave it out"},
                              "kind_from": {**FROM, "description": "why you propose that kind, in one line"},
                              "scope": {"type": "array", "minItems": 1, "maxItems": plans.SCOPE_MAX,
                                        "items": {"type": "string", "minLength": 3, "maxLength": 300},
                                        "description": "the paths it may change, each <repository>:<path>, like "
                                                       "acme/shop:src/orders/*"},
                              "keys": {"type": "array", "maxItems": plans.KEYS_MAX,
                                       "items": {"type": "string", "minLength": 1, "maxLength": 100},
                                       "description": "the keys it may use, by the names keys.yml lists; [] for "
                                                      "none"},
                              "lines": {"type": "array", "maxItems": plans.LINES_MAX,
                                        "items": _obj({"kind": {"type": "string", "minLength": 1, "maxLength": 20},
                                                       "bound": {"type": "string", "minLength": 1,
                                                                 "maxLength": 300}}, ["kind", "bound"]),
                                        "description": "the other consent lines its class needs, such as spend or "
                                                       "visual"},
                              "done": {**FROM, "description": "done when, in one line"}},
                             ["playbook", "playbook_from", "class", "class_from", "scope", "keys"]),
               "request": _obj({"title": {"type": "string", "minLength": 1, "maxLength": 200, "pattern": r"^[^\n]+$",
                                          "description": "one line"},
                                "brief": {"type": "string", "minLength": 1, "maxLength": 20_000,
                                          "description": "its description without a consent heading: the first "
                                                         "line your team routes by, the goal, the change, done when"},
                                "class": {"type": "string", "minLength": 1, "maxLength": 20,
                                          "description": "its impact class, as classes.yml names it, like D"},
                                "scope": {"type": "array", "minItems": 1, "maxItems": plans.SCOPE_MAX,
                                          "items": {"type": "string", "minLength": 3, "maxLength": 300},
                                          "description": "every path it will change, each <repository>:<path>, a "
                                                         "path that always needs the owner's go named as a path"},
                                "keys": {"type": "array", "maxItems": plans.KEYS_MAX,
                                         "items": {"type": "string", "minLength": 1, "maxLength": 100},
                                         "description": "the keys it will use, by the names keys.yml lists; [] for "
                                                        "none"},
                                "lines": {"type": "array", "maxItems": plans.LINES_MAX,
                                          "items": _obj({"kind": {"type": "string", "minLength": 1, "maxLength": 20},
                                                         "bound": {"type": "string", "minLength": 1,
                                                                   "maxLength": 300}}, ["kind", "bound"]),
                                          "description": "every other line its class needs or it will need, such "
                                                         "as spend, action or visual"},
                                "project": {"type": "string", "maxLength": 200,
                                            "description": "the board project it goes in; else the board's own"},
                                "playbook": {"type": "string", "maxLength": 40,
                                             "description": "the playbook it runs, as playbooks.yml names it, like "
                                                            "change: a person's `release` waits for it"},
                                "serves": {"type": "string", "maxLength": 40,
                                           "description": "the outcome item it serves: its number in its project's "
                                                          "outcome list, or a standing issue's key: a person's "
                                                          "`release` waits for it"},
                                "metadata": {"type": "object", "description": "board marks your team routes by, "
                                                                              "such as size or kind, each a word"}},
                               ["title", "brief", "class", "scope", "keys"])}, []),
         _guard(_plan)),
    Tool("explain", "Explain a difference the watch judged",
         "Record why your rows and your control plane differed on your issue's admission or class, when the "
         "difference is no fault of the rows: a release from before the board kept its stamp, a fact the rows cannot "
         "read. It goes on the watch's ledger beside the comparison, and the widening on evidence counts that "
         "difference as explained; a comment never does. Name the comparison by its event when the issue holds more "
         "than one without an explanation. A difference is explained once: a second call changes nothing and says "
         "who explained it.",
         _obj({"issue": _issue_arg(),
               "reason": {"type": "string", "minLength": 1, "maxLength": 1000,
                          "description": "why the rows and the control plane differed"},
               "event": {"type": "string", "minLength": 1, "maxLength": 200,
                         "description": "the comparison's event, which a refusal lists; else the issue's one "
                                        "difference without an explanation"}}, ["reason"]),
         _guard(_explain)),
    Tool("heal", "Sort a finding no heal fixed",
         "Sort a finding that went on to your role, from your run on its issue: `wait` records what the work waits on, "
         "in its waits_on mark, a wait on a day with the day first; `upkeep` does one act its heals.yml row lets a role do by hand (`act`); `person` says "
         "what a person must do; `defect` gives its escape class: one-off, repeated with its two real instances, or "
         "design, then its class after `->`, the part that failed, such as `-> .mandately/lifecycle.yml: "
         "reactions.red`. A person's piece and a defect go into the next daily digest with your words. Only the agent of a "
         "role that may heal calls it. `run <command>` asks the stack to run a heals.yml command as you, under a grant "
         "of your standing consent that names it and the finding's kind. Name the finding your wake named in "
         "`finding`. It refuses a finding that cleared or is not escalated now, never sorting another in its place, "
         "an act the row does not name, a "
         "wait or an act its row's clears_by says does not clear the kind (it names those that do), a wait that names "
         "nothing that ends it (an ask, an issue's release, close or merge, or a day), a run no grant names or past "
         "its cap, a person's step, any upkeep while a hold a person set stands, and a word only a person says. A "
         "wait or an upkeep counts as a time the finding's class came back, unless the wait is on a day, an ask or "
         "open work: when a class keeps coming "
         "back, Mandately files one request for its cause (lifecycle.yml `repeats`).",
         _obj({"issue": _issue_arg(),
               "sort": {"type": "string", "enum": list(heals.SORTS), "description": "how you sort it"},
               "says": {"type": "string", "minLength": 1, "maxLength": 1000,
                        "description": "what you found, in a sentence: what it waits on, why the act, what the "
                                       "person must do, or the escape class first; its class after `->`"},
               "act": {"type": "string", "minLength": 1, "maxLength": 80,
                       "description": "for upkeep: the act, as its row names it, like set date or wake Conductor; "
                                      "or run <command>, a heals.yml command a grant of yours names"},
               "finding": {"type": "string", "minLength": 1, "maxLength": 300,
                           "description": "the finding your wake named, by its id as the wake gives it, or its kind; "
                                          "without it, the one your last wake on the issue was about"}},
              ["sort", "says"]),
         _guard(_heal)),
    Tool("rerun", "Run a red change's failed jobs again",
         "Ask the Integrator to run the failed jobs of your change's red checks again at its head, when you read the "
         "red as flaky, not your code's: it does so on its next pass, while that commit has re-runs left (your rules' "
         "change.reruns, 2 by default; the Integrator's own re-runs count). Refused once they are spent: fix the red or "
         "push a new commit. When its box check failed at that head, the box check runs again too, once a head. "
         "Never file a step for a person to re-run CI.",
         _obj({"issue": _issue_arg(),
               "change": {"type": "string", "minLength": 3, "maxLength": 200, "pattern": r"^[^\s#]+#[0-9]+$",
                          "description": "the pull request, like owner/repo#12, when your issue has more than one"}},
              []),
         _guard(_rerun)),
]

INSTRUCTIONS = ("Mandately's tools tell you your team's rules for the issue you work on. Call brief first, naming your "
                "issue, and again after a compaction. Call bounds before you change a path the brief's scope does not "
                "name, ask when a decision is not yours, step when only a person can do something, propose when a "
                "skill or a doc should change, inbox to see what waits on a person, review when you are the Reviewer, "
                "plan when your role drafts a request before its release, splits a released one into items or files "
                "new work with its consent, explain "
                "when your rows and your control plane differed on your issue for a reason the rows cannot see, heal "
                "when you sort a finding as the doctor, rerun when your change's red reads as flaky, and note at the end. "
                "The merge check "
                "on each pull request decides the merge; these tools only remind you of the rules.")
