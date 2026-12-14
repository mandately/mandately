# SPDX-License-Identifier: BUSL-1.1
"""A plan: a released request split into items, each a sub-issue for one role of the register (core.roles), in order
(STK-2685). The agent of a role that may `plan` files it through Mandately's `plan` tool (core.tools), which posts one
comment on the request in this shape:

    Plan for WX-7, in order:
    1. WX-31 for Builder, serves 1: Mirror the login form
    2. WX-32 for Builder, after WX-31, serves 1: Wire the form to the api
    3. WX-33 for Reviewer: Read both changes against the brief

    Each item goes to its role's agent when it is released, what it waits on is closed and a slot is free.

    Planned through Mandately's `plan` tool.

A plan may name one paid step it needs (STK-3343, the control plane's plan `--cost`), on its own line after the items:
`SPEND (cash): USD 3.50: one eval pass` (core.spend `line`). `track` keeps it as its own row (core.spend `named`), and
core.dispatch gives none of the items that comment lists until that step is approved: by the Reviewer inside its pot,
or by the owner (core.delegation `spends`). Another plan comment's step, approved or not, holds or starts none of them.

An item may name what it serves (`, serves <n>`, STK-2761): the outcome item of its project's list by its number in
the list as agreed (core.checks), or the key of an issue a classes.yml `standing` row names. An item without it, as in
every plan before STK-2761, still reads.

`track` reads the comment back as the watch records it and keeps the plan on the request's row (`data.plan`: each
item's key, title, role, order, the keys it waits on and what it serves), with one `plan.filed` transition. A plan counts only when its
comment's actor is the agent of a role that may plan (`planner`): a person or a builder typing the same shape counts
for nothing. A later plan comment on the same request adds the items it lists that the row lacks; an item keeps its
first order. The register (core.roles) is the watch's; the watch's dispatch (core.dispatch) reads only the plans kept
here, and gives only the items that are sub-issues of the request: a key listed from another issue is never given.

Before a request is released, the same tool posts the Planner's draft (STK-3073, decisions UI10 and UI11 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, board 25): the playbook, the class, the kind and the consent block,
each with what it was proposed from. Nobody picks them by hand:

    Draft for WX-7, for a person who may release to confirm:
    Playbook: change. From: one piece of work in one lane
    Class: C (what users see). From: the orders page changes
    Kind: feature, asked. From: it adds what shop owners asked for
    Done when: a shop owner downloads last month's orders as a CSV file

    Nobody picks these by hand: ...

    ## Consent
    scope: acme/shop:src/orders/*
    keys: none

    Drafted through Mandately's `plan` tool.

The kind is plain from the playbook for an incident (a defect) and an epic (a feature), and asked of the person for
the rest (`PLAIN`). A draft may name the request's board project too, on a `Project:` line first. On the wake
classes.yml `consent_fix` gives the Planner, Mandately sets the project, playbook and class the request lacks from its
draft, never over a value set already (core.tools `_draft`, STK-5446); a draft a person asked for with `draft` sets
nothing. `heard` keeps the draft on the request's row (`data.draft`, one `plan.drafted` transition) when the
agent of a role that may plan posted it; an agent's `## Consent` block binds nothing (core.engine takes a block only from
a person who may release). A draft binds once a person who may release confirms it: their comment (the issue page
gives it as their word, core.words) says `release`, then the `## Consent` block as they confirmed or edited it, then the
values under `## Draft confirmed` (`confirm_text`). The engine records the release and takes the block; `heard` then
sets the row's class, playbook and kind to the person's values (`data.confirmed`, one `plan.confirmed` transition by
them). From then the confirmed value is the one read (`kept`) while the board still marks what it marked when they
confirmed; a mark changed on the board since is the board's again.

The same `consent_block` writes the block of new work the tool files with `request` (core.tools `_file`, STK-3326):
a follow-up or a defect is filed with its consent from the start, never without the lines its class needs.

The Planner is given a request to draft on a person's word, `draft` (decision UI16, STK-3118), never on its own: the
watch's dispatch assigns it to the Planner once (core.dispatch `drafts`, kept as `data.drafting`), and `undraftable`
says why a `draft` gives it no more.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import asdict, dataclass
from datetime import datetime

from mandately.core import agents, consent, playbooks
from mandately.core.commands import _KEY_LINK
from mandately.core.consent import unescape
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.lines import and_list, or_list
from mandately.core.policy import PolicySet
from mandately.core.reads import mine, peek
from mandately.core.roles import Role
from mandately.evidence import redact

MARK = "Planned through Mandately's `plan` tool."     # the last line of a plan the `plan` tool posts
KEY = r"[A-Za-z][A-Za-z0-9]*-[0-9]+"
HEAD = re.compile(rf"^Plan for (?P<request>{KEY}), in order:$")
SERVES = rf"[1-9][0-9]*|{KEY}"         # an outcome item's number, or the key of a standing issue
LINE = re.compile(rf"^(?P<n>[0-9]+)\. (?P<key>{KEY}) for (?P<role>[^,:\n]+?)"
                  rf"(?:, after (?P<after>{KEY}(?:, {KEY})*))?(?:, serves (?P<serves>{SERVES}))?: (?P<title>.+)$")
FOOT = "Each item goes to its role's agent when it is released, what it waits on is closed and a slot is free."


@dataclass(frozen=True)
class Item:
    key: str
    title: str
    role: str                       # the role's name, as the register names it
    order: int                      # its place in the plan, 1 for the first
    after: tuple[str, ...] = ()     # the keys of the items it waits on
    serves: str | None = None       # the outcome item's number, or a standing issue's key; None when it names none
    adopted: str | None = None      # why adoption mapped it (`adopt`): an issue filed before its plan, None for any other


def text(request: str, items: list[Item], spend_line: str | None = None, briefs: dict[str, str] | None = None) -> str:
    """The plan comment for `request`, its items in order, and the paid step it names (core.spend `line`), if any.
    `briefs`: {an item's key: its brief}, quoted under its line, for an item named by key whose description the board
    did not write (core.tools `_keyed`); `parse` reads no quoted line."""
    lines = [f"Plan for {request}, in order:"]
    for i in sorted(items, key=lambda i: i.order):
        after = f", after {', '.join(i.after)}" if i.after else ""
        serves = f", serves {i.serves}" if i.serves else ""
        lines.append(f"{i.order}. {i.key} for {i.role}{after}{serves}: {i.title}")
        lines += [f"   > {ln}".rstrip() for ln in (briefs or {}).get(i.key, "").strip().splitlines()]
    spent = f"\n\n{spend_line}" if spend_line else ""
    return "\n".join(lines) + f"{spent}\n\n{FOOT}\n\n{MARK}"


def parse(body: str | None) -> tuple[str, list[Item]] | None:
    """(the request it plans, its items) from a plan comment, or None when the comment is no plan: a first line `Plan
    for <key>, in order:`, at least one item line, and MARK as its last line. A key the board stored as a link reads as
    the key."""
    lines = [ln.strip() for ln in _KEY_LINK.sub(r"\g<key>", body or "").strip().splitlines()]
    if len(lines) < 3 or lines[-1] != MARK:
        return None
    head = HEAD.match(lines[0])
    if not head:
        return None
    items = []
    for ln in lines[1:]:
        m = LINE.match(ln)
        if m:
            after = tuple(k.strip().upper() for k in m["after"].split(",")) if m["after"] else ()
            items.append(Item(m["key"].upper(), m["title"].strip(), m["role"].strip(), int(m["n"]), after,
                              m["serves"].upper() if m["serves"] else None))
    return (head["request"].upper(), items) if items else None


def norm(title: str) -> str:
    """A title as two calls of the tool compare it: lower case, one space between words."""
    return " ".join(title.split()).lower()


# --- the register --------------------------------------------------------------------------------------------------
# A path an item's text names in backticks (`core/tools.py:589`): one with a folder, or a file with a known suffix
_TICKED = re.compile(r"`([^`\s]+)`")
_FILE = re.compile(r"^[\w.-]+\.(py|md|ts|tsx|js|jsx|json|ya?ml|sh|toml|css|html|txt|sql|go|rs)$")


def paths_in(text: str) -> list[str]:
    """The paths an item's text names in backticks, as a person writes them in a brief: one with a folder, or a file
    with a known suffix, each less a line number after it (`core/tools.py:589`, `intake.py:1520-1528`), in order and
    once. A text read, as the control plane's `host_only_note` read a brief's host paths (cp/request.py:525-535): it
    gives a note, never a refusal."""
    out = []
    for m in _TICKED.finditer(text or ""):
        p = re.sub(r":[0-9]+(-[0-9]+)?$", "", m.group(1)).removeprefix("./").rstrip(".,;")
        if p and not p.startswith(("-", "/", "$", "~")) and ("/" in p or _FILE.match(p)) and ":" not in p.split("/")[0]:
            out.append(p)
    return list(dict.fromkeys(out))


def same_files(items: list[tuple[str, list[str], set[int]]]) -> list[tuple[str, str, str]]:
    """The pairs of a plan's items that name a path in common with no `after` between them, either way and through
    other items (`after` read through): (the first's key, the second's, the path), one for each pair, in plan order.
    `items`: each item's key, its paths (its own `scope:` lines, else the paths its text names, `paths_in`) and the
    places (from 0) of the items it waits on by `after`. Two such items run at once and conflict: STK-3668's plan gave
    STK-4064, STK-4065 and STK-4069 the same files with no `after`, and two of them conflicted on 2026-11-24. New: the
    control plane's `plan_check` (cp/request.py:473) compared no files either."""
    waits = [set(w) for _, _, w in items]
    for _ in items:                             # read `after` through: an item waits on what its waits wait on
        for w in waits:
            w |= {k for j in list(w) if 0 <= j < len(waits) for k in waits[j]}
    out = []
    for i, (a, mine, _) in enumerate(items):
        for j in range(i + 1, len(items)):
            b, theirs, _ = items[j]
            if i in waits[j] or j in waits[i]:
                continue
            hit = next((p for p in mine for q in theirs if _same(p, q)), None)
            if hit is not None:
                out.append((a, b, hit))
    return out


def _same(p: str, q: str) -> bool:
    """Do two paths an item names reach the same file: equal, either as `<repo>:<path>` or the path alone, or one a
    pattern the other matches (a `scope:` line's `src/*`)?"""
    a, b = p.split(":", 1)[-1], q.split(":", 1)[-1]
    if ":" in p and ":" in q and p.split(":", 1)[0] != q.split(":", 1)[0]:
        return False
    return a == b or ("*" in a and fnmatch.fnmatchcase(b, a)) or ("*" in b and fnmatch.fnmatchcase(a, b))


def role(name: str, register: list[Role]) -> Role | None:
    """The register's role named `name`, in any case."""
    return next((r for r in register if r.name.lower() == name.strip().lower()), None)


def acts_as(actor: Actor, r: Role, policy: PolicySet) -> bool:
    """Is `actor` the agent that acts as the role `r`? An agent on the board whose name, that name without a note in
    brackets (core.agents `bare`, STK-3765), or the name people.yml's aliases give its id, is the role's agent. A person
    never is, whatever their name."""
    if actor.type != "agent" or not r.agent:
        return False
    return r.agent.lower() in (actor.name.strip().lower(), agents.bare(actor.name), policy.person(actor.id).lower())


def planner(actor: Actor, register: list[Role], policy: PolicySet) -> Role | None:
    """The role that may plan whose agent `actor` is, or None."""
    return next((r for r in register if "plan" in r.may and acts_as(actor, r, policy)), None)


def planners(register: list[Role]) -> list[str]:
    """The agents of the roles that may plan, as the register names them."""
    return list(dict.fromkeys(r.agent for r in register if "plan" in r.may and r.agent))


# --- on the ledger -------------------------------------------------------------------------------------------------
def items(row: Row) -> list[Item]:
    """The plan kept on a request's row, in order."""
    return [Item(i["key"], i["title"], i["role"], i["order"], tuple(i.get("after") or ()), i.get("serves"),
                 i.get("adopted")) for i in sorted(row.data.get("plan") or [], key=lambda i: i["order"])]


def names_itself(req: Row) -> bool:
    """Does the request's plan name the request itself among its items: planned onto itself, its own build the work
    of that item (STK-3460, ported from the control plane's `planned_onto_itself`, cp/closing.py:136-141, which 93% of
    its plans were: 715 plans on 654 requests)? Dispatch gives it like any item (core.dispatch `gate`)."""
    key = req.id.removeprefix("board:").upper()
    return any(i["key"].upper() == key for i in req.data.get("plan") or [])


def self_planned_at(req: Row, ledger: Ledger) -> datetime | None:
    """When the plan that named the request itself was recorded (core.plans `track`'s `plan.filed`); its own build
    counts from then, never a change that merged before it (`own_landed`)."""
    key = req.id.removeprefix("board:").upper()
    said = next((i.get("comment") for i in req.data.get("plan") or [] if i["key"].upper() == key), None)
    return next((t.at for t in ledger.transitions(req.id) if said and t.event == f"{said}#plan"), None)


def own_landed(req: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Has the request's own build landed since the plan named it: a change naming it merged after that plan? The
    control plane's `own_work` (cp/closing.py:144-155): planned onto itself, its own build is part of its wait, so an
    item `after` it waits for that land, not for its close (core.dispatch `gate`), and it closes only once that landed
    (core.closing)."""
    at = self_planned_at(req, ledger)
    merged = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    key = req.id.removeprefix("board:").upper()
    # every land row is read on each call: only plans that name their request reach here, once per item a pass
    return at is not None and any(str(r.data.get("issue") or "").upper() == key and r.state in merged and
                                  (merged_at(r, merged, ledger) or at) > at for r in ledger.rows(kind="land"))


def merged_at(land: Row, merged: set, ledger: Ledger) -> datetime | None:
    """When the change on `land` merged: its transition into a merged state, never its `updated`, which the shipper's
    and the Integrator's later records move (a change merged before a plan, touched after it, merged before it)."""
    return next((t.at for t in ledger.transitions(land.id) if t.to_state in merged), None)


def onto_itself(req: Row, gone=frozenset()) -> bool:
    """Is the request planned onto itself alone: its plan's one item is the request, besides those of `gone` (the
    upper-case keys of items that closed other than done, which left the plan)? It then closes by its own change, as an
    item does (core.closing `LEAVES`), not by its items. STK-5143's plan was itself and STK-5153, cancelled as its
    duplicate: it stood merged a day after it shipped, until a person closed it (STK-5240)."""
    left = [i for i in req.data.get("plan") or [] if i["key"].upper() not in gone]
    return bool(left) and names_itself(req) and len(left) == 1


def planned(ledger: Ledger) -> list[Row]:
    """The requests with a plan, oldest first."""
    return sorted((mine(ledger, r) for r in peek(ledger, "request") if r.data.get("plan")), key=lambda r: (r.opened, r.id))


def track(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, register: list[Role],
          routes=None) -> Row | None:
    """Keep the plan an agent's comment holds on its request's row, as the comment is recorded (`t`, its transition).
    The row; None when the comment is no plan, is edited, was not posted by a role that may plan, plans another issue,
    or adds no item. `routes`: intake's result of the pass (core.intake `Result`), where the filing of an item the plan
    routes again is read again (core.intake `named`)."""
    if t is None or event.kind != "issue.comment" or event.data.get("edited"):
        return None
    found = parse(str(event.data.get("text") or ""))
    if found is None or found[0] != event.ref.upper():
        return None
    by = planner(event.actor, register, policy)
    row = ledger.get(f"board:{event.ref}")
    if by is None or row is None:
        return None
    have = {i["key"]: i for i in row.data.get("plan") or []}
    roled = [i for i in found[1] if i.key in have and not have[i.key].get("role")]
    for i in roled:                             # an adopted item no role took: the plan's entry, in the same place
        have[i.key].update(title=i.title, role=i.role, after=list(i.after), serves=i.serves, comment=event.id)
    new = [i for i in found[1] if i.key not in have]
    if not new and not roled:
        return None
    row.data["plan"] = [*(row.data.get("plan") or []),
                        *({"key": i.key, "title": i.title, "role": i.role, "order": i.order, "after": list(i.after),
                           "serves": i.serves, "comment": event.id} for i in new)]
    ledger.put(row)
    listed = ", ".join(f"{i.key} ({i.role})" for i in [*new, *roled])
    ledger.record(Transition(row.id, event.at, row.state, policy.person(event.actor.id), event.actor.type,
                             from_state=row.state, event=f"{event.id}#plan", verdict="record", rule="plan.filed",
                             reason=f"{event.actor.name}, as {by.name}, planned {len(new) + len(roled)} "
                                    f"item{'s' * (len(new) + len(roled) != 1)}: {listed}."))
    from mandately.core import spend            # spend reads the asks, which read the engine, which reads this module
    step = spend.parse(str(event.data.get("text") or ""))
    if step is not None:                        # the paid step it names holds these items until it is approved
        spend.named(event, row, step, policy, ledger)
    from mandately.core import intake           # intake reads the engine, which reads `kept` here
    intake.named(event, [i.key for i in new], policy, ledger, routes)  # a sub-issue filed before it is its item now
    return row


# --- adoption: a running plan taken over (STK-3230) ------------------------------------------------------------------
ADOPTED = "plan.adopted"        # a released request's open sub-issues recorded as its plan (core.reactions `adopt`)
_KEYS = re.compile(KEY)


class _Adopt(dict):
    """The facts lifecycle.yml `adoption` reads, and `<key>=<value>` for any metadata key."""

    def __init__(self, metadata: dict, facts: dict[str, bool]) -> None:
        super().__init__(facts)
        self.metadata = {str(k).lower(): str(v).strip().lower() for k, v in (metadata or {}).items()}

    def __missing__(self, name: str) -> bool:
        key, _, value = name.partition("=")
        return bool(value) and self.metadata.get(key.strip().lower()) == value.strip().lower()


def adopt_facts(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role]) -> dict[str, bool]:
    """What lifecycle.yml `adoption` reads of an open sub-issue: how intake routed it (`item`, `host`, `ask`, `step`,
    `request`), whether its metadata `role` names a role of the register that takes items (`role`), whether
    routing.yml reads a lane on it that a row gives to an agent (`lane`) or to none (`lane_none`), whether lifecycle.yml
    `holders` keeps it with whoever holds it (`held`, core.dispatch `givable`) and whether its work `started`, and
    `<key>=<value>` for its metadata."""
    from mandately.core import dispatch, intake      # both read this module
    kind = intake.kind_of(row)
    lane = _lane(row, policy)
    return _Adopt(row.data.get("metadata") or {}, {
        **{k: kind == k for k in ("item", "host", "ask", "step", "request")},
        "role": _role_named(row, register) is not None,
        "lane": lane is not None and lane[1] is not None, "lane_none": lane is not None and lane[1] is None,
        "held": not dispatch.givable(row, policy, ledger),
        "started": dispatch.holder_facts(row, policy, ledger)["started"]})


def _role_named(row: Row, register: list[Role]) -> Role | None:
    r = role(str((row.data.get("metadata") or {}).get("role") or ""), register)
    return r if r is not None and r.takes_items and r.agent else None


def _lane(row: Row, policy: PolicySet) -> tuple[str, str | None] | None:
    """(the lane routing.yml reads on the row, the agent its first row names there, None for none); None when the team
    has no routing.yml, the row names no lane, or no row is about that lane."""
    from mandately.core import routing
    if policy.routing is None:
        return None
    lane = routing.lane_of(row.data, policy.routing)
    r = routing.route(policy.routing, {"lane": (lane,)}) if lane else None
    return (lane, r.agent) if r is not None else None


def adopted_role(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role]) -> tuple[str, str, bool]:
    """(the role the sub-issue on `row` takes on its adopted plan, "" for none; why, in the words of the `adoption` row
    that decided; whether a person is told it could not be mapped). The row's `then`: `role` its metadata's, `lane` the
    role whose agent routing.yml gives its lane, `none` no role and nobody told (its route carries it: a host session's,
    an ask's person), `unmapped` no role, told, or a role's name."""
    rows = list(policy.adoption) or [{"when": [], "then": "unmapped", "why": "no row of `adoption` reads it"}]
    from mandately.core import selection
    then, got, _ = selection.decide(rows, adopt_facts(row, policy, ledger, register))
    why = got["why"]
    if then == "none":
        return "", why, False
    if then == "unmapped":
        return "", why, True
    if then == "role":
        r = _role_named(row, register)
    elif then == "lane":
        lane = _lane(row, policy)
        r = next((x for x in register if lane and lane[1] and x.agent and x.takes_items
                  and x.agent.lower() == lane[1].lower()), None)
    else:
        r = role(then, register)
        r = r if r is not None and r.takes_items and r.agent else None
    if r is None:
        return "", f"{why}, but no role of your register that takes items is named so", True
    return r.name, why, False


def _order(row: Row) -> tuple:
    """Stage, then board order: an issue in no stage after those in one, then by its place on the board."""
    stage, pos = row.data.get("stage"), row.data.get("position")
    key = row.id.removeprefix("board:")
    num = int(key.rsplit("-", 1)[-1]) if key.rsplit("-", 1)[-1].isdigit() else 0
    return (stage is None, stage if stage is not None else 0, pos is None, pos if pos is not None else 0, num)


def adopt(req: Row, children: list[Row], under: set[str], policy: PolicySet, ledger: Ledger, register: list[Role], at,
          event: str, data: dict | None = None) -> Row:
    """Record the open sub-issues `children` of the released request `req` as its plan (`data.plan`, in plan.filed's
    shape, so dispatch and `track` read it as any plan), once, with one ADOPTED transition: each in stage then board
    order, its role as lifecycle.yml `adoption` says (`adopted_role`), and its `after` mark's keys where they name
    issues under `req` (`under`, every sub-issue's key in upper case). What a person is told it could not map (a row's `unmapped`, a role no register role takes, or
    an `after` on work outside the request) is kept on the row (`data.adopted.unmapped`), which core.cracks lists for
    a person once, across requests. `data`: what the transition carries (core.reactions `_carried`)."""
    from mandately.core import checks              # checks reads this module
    key = req.id.removeprefix("board:")
    items, unmapped, said = [], [], []
    for n, row in enumerate(sorted(children, key=_order), 1):
        k = row.id.removeprefix("board:")
        name, why, tell = adopted_role(row, policy, ledger, register)
        after = [a.upper() for a in _KEYS.findall(checks.after_of(row, policy).upper())]
        outside = [a for a in dict.fromkeys(after) if a not in under]
        items.append({"key": k, "title": str(row.data.get("title") or k), "role": name, "order": n,
                      "after": [a for a in dict.fromkeys(after) if a in under], "serves": None, "comment": None,
                      "adopted": why})
        said.append(f"{k} ({name or 'no agent'})")
        if tell:
            unmapped.append({"key": k, "why": why})
        if outside:
            unmapped.append({"key": k, "after": outside,
                             "why": f"its `after` names {', '.join(outside)}, outside {key}: the plan keeps only the "
                                    "issues under it, and the work waits until those close"})
    req.data["plan"] = items
    req.data["adopted"] = {"at": at.isoformat(), "event": event, "unmapped": unmapped}
    ledger.put(req)
    told = f" Listed for a person: {', '.join(u['key'] for u in unmapped)}." if unmapped else ""
    ledger.record(Transition(req.id, at, req.state, "mandately", "bot", from_state=req.state, event=event,
                             verdict="record", rule=ADOPTED,
                             reason=f"Adopted {len(items)} open sub-issue{'s' * (len(items) != 1)} as {key}'s plan, "
                                    f"in stage and board order: {', '.join(said)}.{told}", data=dict(data or {})))
    return req


def unmapped(ledger: Ledger) -> list[tuple[Row, Row, str]]:
    """(the request, the open sub-issue, why) for each sub-issue an adoption could not map, while both are open: one
    with no role while it has none on the request's plan (a plan comment naming it by key gives it one, `track`), one
    whose `after` named work outside the request while some of that work is open."""
    out = []
    for req in ledger.rows(kind="request", open_only=True):
        if req.closed is not None or not (req.data.get("adopted") or {}).get("unmapped"):
            continue
        roles = {i["key"].upper(): i.get("role") for i in req.data.get("plan") or []}
        for u in req.data["adopted"]["unmapped"]:
            row = ledger.get(f"board:{u['key']}")
            if row is None or row.closed is not None:
                continue
            stands = any((a := ledger.get(f"board:{k}")) is None or a.closed is None for k in u["after"]) \
                if u.get("after") else not roles.get(u["key"].upper())
            if stands:
                out.append((req, row, u["why"]))
    return out


# --- the matrix: the breakdown against the project's inventory (STK-3605) ------------------------------------------
MATRIX_MARK = "Mapped through Mandately's `plan` tool."    # the last line of a matrix the `plan` tool posts
MATRIX_HEAD = re.compile(rf"^Matrix for (?P<request>{KEY}), outcome (?P<n>[1-9][0-9]*):$")
MATRIX_FOOT = "Each cell names the item that does it, or why no item does."
NA = re.compile(r"^n/a:\s*\S")                # a cell no item fills, with its reason: `n/a: <reason>`
CELL = re.compile(rf"^(?:{KEY})$")
CELL_MARK = "cell"      # metadata on an item the `plan` tool filed with its cell (STK-4159): `<column>: <inventory line>`


def cell_text(column: str, line: str) -> str:
    """The `cell` mark of an item that fills the cell of the inventory line `line` in the column `column`."""
    return f"{column}: {' '.join(line.split())}"


def cell_of(row: Row) -> tuple[str, str] | None:
    """(the inventory line, the column) of the matrix cell the item's filing names (its `cell` mark, `cell_text`); None
    when it names none. A column is one word, so the first `: ` ends it."""
    column, sep, line = " ".join(str((row.data.get("metadata") or {}).get(CELL_MARK) or "").split()).partition(": ")
    return (line, column) if sep and column and line else None


def matrix_text(request: str, outcome: int, columns: list[str], rows: list[tuple[str, dict[str, str]]]) -> str:
    """The matrix comment for `request`: the rows of its outcome item `outcome`, in the inventory's order, each cell an
    item's key or `n/a: <reason>` under the project's columns of done."""
    lines = [f"Matrix for {request}, outcome {outcome}:", "",
             "| Row | " + " | ".join(columns) + " |", "| --- |" + " --- |" * len(columns)]
    lines += ["| " + " | ".join([name, *(cells.get(c, "") for c in columns)]) + " |" for name, cells in rows]
    return "\n".join(lines) + f"\n\n{MATRIX_FOOT}\n\n{MATRIX_MARK}"


def parse_matrix(body: str | None) -> tuple[str, int, list[str], dict[str, dict[str, str]]] | None:
    """(the request it maps, the outcome item, its columns, each row's cells by column) from a matrix comment, or None
    when the comment is none: a first line `Matrix for <key>, outcome <n>:`, a table, and MATRIX_MARK as its last
    line. A key the board stored as a link reads as the key."""
    lines = [ln.strip() for ln in _KEY_LINK.sub(r"\g<key>", unescape(body or "")).strip().splitlines()]
    if len(lines) < 3 or lines[-1] != MATRIX_MARK:
        return None
    head = MATRIX_HEAD.match(lines[0])
    table = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[1:] if ln.startswith("|")]
    if not head or len(table) < 2:
        return None
    columns = table[0][1:]
    cells = {r[0]: dict(zip(columns, r[1:])) for r in table[2:] if r and r[0]}
    return head["request"].upper(), int(head["n"]), columns, cells


def mapped(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, register: list[Role]) -> Row | None:
    """Keep the matrix an agent's comment holds on its issue's row (`data.matrix`: the outcome item, the columns, each
    row's cells, the comment), as the comment is recorded, with one `plan.matrix` transition; a later matrix replaces
    it. The row; None when the comment is no matrix, is edited, was not posted by a role that may plan, or maps another
    issue. The fact `matrix_full` reads it (core.phases `matrix_gaps`)."""
    if t is None or event.kind != "issue.comment" or event.data.get("edited"):
        return None
    found = parse_matrix(str(event.data.get("text") or ""))
    if found is None or found[0] != event.ref.upper():
        return None
    by = planner(event.actor, register, policy)
    row = ledger.get(f"board:{event.ref}")
    if by is None or row is None:
        return None
    _, outcome, columns, cells = found
    row.data["matrix"] = {"outcome": outcome, "columns": columns, "cells": cells, "comment": event.id,
                          "at": event.at.isoformat(), "by": policy.person(event.actor.id)}
    ledger.put(row)
    ledger.record(Transition(row.id, event.at, row.state, policy.person(event.actor.id), event.actor.type,
                             from_state=row.state, event=f"{event.id}#matrix", verdict="record", rule="plan.matrix",
                             reason=f"{event.actor.name}, as {by.name}, mapped {len(cells)} "
                                    f"row{'s' * (len(cells) != 1)} of outcome {outcome}."))
    return row


# --- the Planner's draft and a person's confirmation (STK-3073, UI10 and UI11) ------------------------------------
DRAFT_MARK = "Drafted through Mandately's `plan` tool."     # the last line of a draft the `plan` tool posts
DRAFT_HEAD = re.compile(rf"^Draft for (?P<request>{KEY}), for a person who may release to confirm:$")
DRAFT_FOOT = ("Nobody picks these by hand: a person who may release confirms them or edits them, on the issue page or "
              "in a comment, and then they bind.")
CONFIRMED = "Draft confirmed"                       # the heading of a person's values, after their `## Consent` block
PLAIN = {"incident": "defect", playbooks.EPIC: "feature"}     # the kind a playbook makes plain; the rest are asked
FIELDS = ("playbook", "class", "kind")
FROM_MAX = 300                                      # a `from` line, and done when, in characters
SCOPE_MAX, KEYS_MAX, LINES_MAX = 50, 30, 10
_PLAYBOOK = re.compile(r"^Playbook: (?P<v>[A-Za-z][\w-]*)\. From: (?P<from>.+)$")
_CLASS = re.compile(r"^Class: (?P<v>[A-Za-z0-9][\w-]*)(?: \([^\n]*\))?\. From: (?P<from>.+)$")
_KIND = re.compile(r"^Kind: (?P<v>[a-z]+)(?P<asked>, asked)?\. From: (?P<from>.+)$")
_DONE = re.compile(r"^Done when: (?P<v>.+)$")
_PROJECT = re.compile(r"^Project: (?P<v>.+)$")
_CONFIRMED = re.compile(rf"^\s{{0,3}}#{{2,3}}\s*{CONFIRMED}\s*$", re.I)
_VALUE = re.compile(r"^\s*(?P<k>playbook|class|kind)\s*:\s*(?P<v>[\w-]+)\s*$", re.I)
_BOUND = re.compile(r"^[^\n]{1,300}$")


@dataclass(frozen=True)
class Draft:
    playbook: str
    klass: str
    kind: str
    consent: str                    # the block's lines, as a `## Consent` section holds them
    playbook_from: str              # what each was proposed from, in one line
    class_from: str
    kind_from: str                  # `the playbook` where the playbook makes the kind plain
    asked: bool = False             # the kind is asked of the person: the playbook leaves it open
    done: str | None = None         # done when, in one line; None when the draft names none
    project: str | None = None      # the board project it names, which Mandately sets where the request has none

    def data(self) -> dict:
        d = asdict(self)
        d["class"] = d.pop("klass")
        return d


def plain_kind(playbook: str | None) -> str | None:
    """The kind of work `playbook` makes plain (an incident is a defect, an epic a feature); None when it is asked."""
    return PLAIN.get(playbooks.named(playbook))


def block(scope: list[str], keys: list[str], lines: list[tuple[str, str]] | None = None) -> str:
    """A `## Consent` section's lines: one `scope:` line per entry, the keys (`none` for none), then the other kinds."""
    out = [f"scope: {s}" for s in scope] + [f"keys: {', '.join(keys) if keys else 'none'}"]
    return "\n".join(out + [f"{k}: {b}" for k, b in lines or []])


class Invalid(ValueError):
    """Values a draft or a confirmation cannot hold, with the words that say why."""


def check(policy: PolicySet, playbook: str, klass: str, kind: str, scope: list[str], keys: list[str],
          lines: list[tuple[str, str]] | None = None, known_keys: list[str] | None = None,
          plain: bool = False) -> tuple[str, str, str, str]:
    """(the playbook under its name now, the class, the kind, the `## Consent` block) for what a draft or a
    confirmation holds; Invalid naming the first problem. The playbook is one the rules name, the class one of
    classes.yml, the kind one of the four; each scope entry is `<repo>:<path>`; a key is a name keys.yml lists, when it
    lists any (`known_keys`); the block holds every kind of line the class needs (classes.yml `consent`); nothing in it
    looks like a credential. With `plain`, a playbook that makes the kind plain holds only that kind (the Planner's
    draft); a person's confirmation may say any of the four."""
    book = playbooks.named(playbook)
    names = sorted(policy.playbooks.playbooks) if policy.playbooks else []
    if not book or names and book not in names:
        raise Invalid(f"`{playbook}` is no playbook in your rules. They name {', '.join(names)}.")
    if klass not in policy.classes:
        raise Invalid(f"`{klass}` is no class in classes.yml. It names {', '.join(sorted(policy.classes))}.")
    kind = (kind or "").strip().lower()
    if kind not in playbooks.KINDS:
        raise Invalid(f"`{kind}` is no kind of work. A piece of work is a {or_list(playbooks.KINDS)}.")
    if plain and plain_kind(book) and kind != plain_kind(book):
        raise Invalid(f"The playbook {book} makes the kind plain: it counts as a {plain_kind(book)}.")
    return book, klass, kind, consent_block(policy, klass, scope, keys, lines, known_keys)


def consent_block(policy: PolicySet, klass: str, scope: list[str], keys: list[str],
                  lines: list[tuple[str, str]] | None = None, known_keys: list[str] | None = None) -> str:
    """The `## Consent` block a draft, a confirmation or a filing (core.tools `plan`'s `request`) writes from its
    values; Invalid naming the first problem: each scope entry is `<repo>:<path>`, a key is a name keys.yml lists when
    it lists any (`known_keys`), each other line is of a kind classes.yml may need, the block holds every kind of line
    class `klass` needs (classes.yml `consent`), and nothing in it looks like a credential."""
    if not 0 < len(scope) <= SCOPE_MAX or len(keys) > KEYS_MAX or len(lines or []) > LINES_MAX:
        raise Invalid(f"Name 1 to {SCOPE_MAX} paths, up to {KEYS_MAX} keys and up to {LINES_MAX} other lines.")
    for s in scope:
        e = consent.ENTRY.match(s.strip())
        if not e or ".." in e.group("path").split("/") or e.group("path").startswith("/"):
            raise Invalid(f"`{s}` is no path a consent names. Write it as <repository>:<path>, such as "
                          "acme/api:src/orders/*.")
    for k in keys:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", k):
            raise Invalid(f"`{k}` is no key's name. Name a key as keys.yml does, such as STRIPE_KEY.")
    unknown = [k for k in keys if known_keys and k not in known_keys]
    if unknown:
        raise Invalid(f"keys.yml names no key {', '.join(unknown)}. Name only the keys it lists: "
                      f"{', '.join(known_keys or [])}.")
    for kind_, bound in lines or []:
        if kind_ not in consent.KINDS or kind_ in ("scope", "keys") or not _BOUND.fullmatch(bound.strip()):
            raise Invalid(f"`{kind_}: {bound}` is no consent line. Each is one line of a kind your classes may need: "
                          f"{', '.join(k for k in consent.KINDS if k not in ('scope', 'keys'))}.")
    text = block([s.strip() for s in scope], keys, [(k, b.strip()) for k, b in lines or []])
    if redact.text(text)[1]:
        raise Invalid("The consent holds what looks like a credential. Name a key, never write it.")
    missing = consent.missing(text, policy.consent_of(klass) or ())
    if missing:
        raise Invalid(f"Class {klass} needs {and_list(missing)} lines in its consent, and these values lack them.")
    return text


def draft_text(request: str, d: Draft, class_name: str) -> str:
    """The draft comment for `request`."""
    lines = [f"Draft for {request}, for a person who may release to confirm:",
             *([f"Project: {d.project}"] if d.project else []),
             f"Playbook: {d.playbook}. From: {d.playbook_from}",
             f"Class: {d.klass} ({class_name}). From: {d.class_from}",
             f"Kind: {d.kind}{', asked' if d.asked else ''}. From: {d.kind_from}"]
    if d.done:
        lines.append(f"Done when: {d.done}")
    return "\n".join(lines) + f"\n\n{DRAFT_FOOT}\n\n## Consent\n{d.consent.strip()}\n\n{DRAFT_MARK}"


def parse_draft(body: str | None) -> tuple[str, Draft] | None:
    """(the request it drafts for, the draft) from a draft comment, or None when the comment is no draft: a first line
    `Draft for <key>, ...`, the playbook, class and kind lines, a `## Consent` block, and DRAFT_MARK as its last line."""
    lines = [ln.strip() for ln in _KEY_LINK.sub(r"\g<key>", body or "").strip().splitlines()]
    if len(lines) < 5 or lines[-1] != DRAFT_MARK:
        return None
    head = DRAFT_HEAD.match(lines[0])
    at = next((i for i, ln in enumerate(lines) if consent.HEADING.match(ln)), None)
    if not head or at is None:
        return None
    found: dict[str, re.Match] = {}
    for ln in lines[1:at]:
        for name, rx in (("playbook", _PLAYBOOK), ("class", _CLASS), ("kind", _KIND), ("done", _DONE),
                         ("project", _PROJECT)):
            m = rx.match(ln)
            if m and name not in found:
                found[name] = m
    if not all(f in found for f in FIELDS):
        return None
    kind = found["kind"]
    return head["request"].upper(), Draft(
        playbooks.named(found["playbook"]["v"]), found["class"]["v"], kind["v"],
        "\n".join(lines[at + 1:-1]).strip(), found["playbook"]["from"].strip(), found["class"]["from"].strip(),
        kind["from"].strip(), bool(kind["asked"]), found["done"]["v"].strip() if "done" in found else None,
        found["project"]["v"].strip() if "project" in found else None)


def confirm_text(playbook: str, klass: str, kind: str, block_text: str, release: bool = True) -> str:
    """A person's confirmation of a draft, as they would type it on the board: `release`, the `## Consent` block as they
    confirmed it, then their values."""
    head = "release\n\n" if release else ""
    return (f"{head}## Consent\n{block_text.strip()}\n\n## {CONFIRMED}\nplaybook: {playbook}\nclass: {klass}\n"
            f"kind: {kind}")


def confirmed_values(text: str | None) -> dict[str, str] | None:
    """The values under a comment's `## Draft confirmed` heading ({`playbook`, `class`, `kind`}: each it names), or None
    when it has no such heading or names none."""
    lines = (text or "").splitlines()
    at = next((i for i, ln in enumerate(lines) if _CONFIRMED.match(ln)), None)
    if at is None:
        return None
    out: dict[str, str] = {}
    for ln in lines[at + 1:]:
        if consent.NEXT_HEADING.match(ln):
            break
        m = _VALUE.match(ln)
        if m:
            out.setdefault(m["k"].lower(), m["v"])
    return out or None


def draft(row: Row | None) -> dict | None:
    """The Planner's draft kept on a request's row, or None."""
    return (row.data.get("draft") if row is not None else None) or None


def confirmed(row: Row | None) -> dict | None:
    """A person's confirmation kept on a request's row, or None."""
    return (row.data.get("confirmed") if row is not None else None) or None


def kept(row: Row | None, field: str, board: str | None) -> str | None:
    """What a board unit's `field` (`class`, `playbook` or `kind`) reads as, when the board's marks say `board`: the
    value a person confirmed while the board still marks what it marked when they confirmed it; else the board's own,
    as a mark changed on the board since then is the latest word."""
    c = confirmed(row) or {}
    if field in c and (c.get("board") or {}).get(field) == board:
        return c[field]
    return board


def drafting(row: Row | None) -> dict | None:
    """Who the request went to on a person's `draft`, and when (core.dispatch `drafts`), or None."""
    return (row.data.get("drafting") if row is not None else None) or None


def undraftable(row: Row, policy: PolicySet, ledger: Ledger) -> str | None:
    """Why a person's `draft` gives the request `row` to the Planner no more, in the words a refusal shows; None while
    it does: an open request, not released, with no draft, no confirmation and nobody assigned, and not given to draft
    already. The engine
    reads it when the word is said, the stack's page before it keeps the word, and dispatch again before it gives."""
    from mandately.core import intake           # intake reads the engine, which reads this module
    key = row.id.removeprefix("board:")
    if intake.kind_of(row) != "request":     # a request under work that plans nothing is drafted too
        return f"{key} is no request. The Planner drafts a request, and its builds carry its consent."
    if row.closed is not None:
        return f"{key} is closed, so nothing is drafted."
    if confirmed(row):
        return f"{confirmed(row)['by']} confirmed {key}'s draft already, and their values bind."
    if draft(row):
        return f"The Planner drafted {key} already. A person who may release confirms the draft or edits it."
    if intake.released(row, policy, ledger):
        return f"{key} is released already, so its consent is the one it was released with."
    if drafting(row):
        return f"{key} went to {drafting(row)['name']} to draft already, and a request goes once. Its draft shows " \
               "on the request when it is posted."
    if row.data.get("assignee"):
        return f"{key} is assigned on your board already, so the Planner is given it to draft only once nobody is."
    return None


def heard(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, register: list[Role]) -> Row | None:
    """Keep the Planner's draft, or a person's confirmation of it, on its request's row, as the comment is recorded
    (`t`, its transition). The row; None when the comment is neither, is edited, or the draft is no planner's, or the
    confirmation no person's who may release."""
    if t is None or event.kind != "issue.comment" or event.data.get("edited"):
        return None
    row = ledger.get(f"board:{event.ref}")
    text = str(event.data.get("text") or "")
    if row is None:
        return None
    found = parse_draft(text)
    if found is not None:
        return _drafted(event, found, row, policy, ledger, register)
    values = confirmed_values(text)
    return _confirmed(event, values, row, policy, ledger) if values else None


def _drafted(event: Event, found: tuple[str, Draft], row: Row, policy: PolicySet, ledger: Ledger,
             register: list[Role]) -> Row | None:
    request, d = found
    by = planner(event.actor, register, policy)
    if request != event.ref.upper() or by is None or confirmed(row):
        return None
    who = policy.person(event.actor.id)
    row.data["draft"] = {**d.data(), "by": who, "name": event.actor.name, "at": event.at.isoformat(),
                         "comment": event.id}
    ledger.put(row)
    ledger.record(Transition(row.id, event.at, row.state, who, event.actor.type, from_state=row.state,
                             event=f"{event.id}#draft", verdict="record", rule="plan.drafted",
                             reason=f"{event.actor.name}, as {by.name}, drafted the playbook {d.playbook}, class "
                                    f"{d.klass}, kind {d.kind} and the consent, for a person who may release to "
                                    "confirm."))
    return row


def _confirmed(event: Event, values: dict[str, str], row: Row, policy: PolicySet, ledger: Ledger) -> Row | None:
    who = policy.person(event.actor.id)
    if event.actor.type != "person" or policy.is_agent(who) or not policy.has_role(who, "release"):
        return None
    names = set(policy.playbooks.playbooks) if policy.playbooks else None
    got: dict[str, str] = {}
    for f, v in values.items():
        v = playbooks.named(v) if f == "playbook" else v.lower() if f == "kind" else v
        if (f == "playbook" and (names is None or v in names)) or (f == "class" and v in policy.classes) or \
                (f == "kind" and v in playbooks.KINDS):
            got[f] = v
    if not got:
        return None
    was = confirmed(row)
    board = (was or {}).get("board") or {"class": row.impact, "playbook": row.data.get("playbook"),
                                         "kind": row.data.get("work_kind")}
    d = draft(row) or {}
    edited = [f for f in FIELDS if f in got and d.get(f) not in (None, got[f])]
    row.data["confirmed"] = {**got, "by": who, "at": event.at.isoformat(), "event": event.id, "edited": edited,
                             "board": board}
    if "playbook" in got:
        row.data["playbook"] = got["playbook"]
    if "kind" in got:
        row.data["work_kind"] = got["kind"]
    if "class" in got and got["class"] != row.impact:
        row.impact = got["class"]
        _reroute(row, policy, ledger)
    ledger.put(row)
    k = got.get("class")
    said = ", ".join(f"{f} {got[f]}" + (f" ({policy.classes[k].name})" if f == "class" else "")
                     for f in FIELDS if f in got)
    changed = f" Changed from the draft: {and_list([f'{f} (was {d[f]})' for f in edited])}." if edited else ""
    ledger.record(Transition(row.id, event.at, row.state, who, "person", from_state=row.state,
                             event=f"{event.id}#confirmed", verdict="record", rule="plan.confirmed",
                             reason=f"{who} confirmed the Planner's draft: {said}.{changed}"))
    return row


def _reroute(row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """The route intake kept on the row, under the class a person confirmed: how it starts and who holds the word."""
    from mandately.core import intake         # intake reads the engine, which reads `kept` here
    route = row.data.get("route")
    if not route:
        return
    start, holders = intake._start(route["kind"], row.impact, route.get("start") == "standing", row,
                                   row.data.get("parent"), policy, ledger)
    row.data["route"] = {**route, "klass": row.impact, "read": "confirmed", "start": start, "holders": list(holders)}


class NoRight(Invalid):
    """A confirmation from someone who holds no `release`: the refusal names who does."""


def confirmation(policy: PolicySet, actor: str, ref: str, values: dict, ledger: Ledger,
                 known_keys: list[str] | None = None) -> tuple[str, str]:
    """(the issue's key, the confirmation's text, `confirm_text`) for a person's confirmation of a request's draft on
    the stack's page, as drafted or as they edited it (`values`: playbook, class, kind, scope, keys and the other
    lines). Invalid in the words the page shows; NoRight when they hold no `release`. Nothing is kept here: the page
    keeps the text as their word (core.words `say`), and the watch's next pass records it."""
    from mandately.core import intake, words           # both read the engine, which reads `kept` here
    ref = (ref or "").strip().upper()
    if not re.fullmatch(KEY, ref):
        raise Invalid(f"{ref or 'That'} is no issue key. Name the issue as your board does, such as WX-7.")
    row = ledger.get(f"board:{ref}")
    if row is None:
        raise Invalid(f"Mandately has not read {ref} on your board yet. Confirm it after the next pass.")
    if intake.kind_of(row) != "request":
        raise Invalid(f"{ref} is no request. The Planner drafts a request, and its builds carry its consent.")
    if draft(row) is None:
        raise Invalid(f"The Planner has not drafted {ref} yet. Say draft on it to have it drafted, or release to start "
                      "it with the consent its description holds.")
    if confirmed(row):
        raise Invalid(f"{confirmed(row)['by']} confirmed {ref}'s draft already, and their values bind.")
    if intake.released(row, policy, ledger):
        raise Invalid(f"{ref} is released already, so its consent is the one it was released with.")
    if any(s.ref == ref and confirmed_values(s.text) for _, s in words.waiting(ledger)):
        raise Invalid(f"A confirmation of {ref} waits for the next pass already. Mandately records it then.")
    who = policy.person(actor)
    if policy.is_agent(who):
        raise Invalid(f"{who} is an agent's account. Only a person confirms a draft.")
    if not policy.has_role(who, "release"):
        held = words.holders(policy, "release")
        raise NoRight(f"Confirming the draft says release, which needs `release` in people.yml, and you hold none, so "
                      f"nothing was recorded. {and_list(held) + ' may say it' if held else 'Nobody may say it yet'}.")
    lines = [(str(k), str(b)) for k, b in values.get("lines") or []]
    book, klass, kind, text = check(policy, str(values.get("playbook") or ""), str(values.get("class") or ""),
                                    str(values.get("kind") or ""), [str(s) for s in values.get("scope") or []],
                                    [str(k) for k in values.get("keys") or []], lines, known_keys)
    return ref, confirm_text(book, klass, kind, text)
