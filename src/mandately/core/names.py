# SPDX-License-Identifier: BUSL-1.1
"""Whose name a person reads by on every screen (STK-5028, from cli/overview.py and cli/signin.py): what reads as a
name (`is_name`), each person's name by their people.yml id, in the order that decides it (`names`, `name_of`), each
agent's account by the name the stack knows it by (`agent_names`), who may give each right, by name (`holders`), and
the words said as the page lists them, each speaker by name (`said`, STK-5394), and who may make the control
issue (`may_make_control`); and who a person signed in as is under the rules, with their rights (`rights_of`).
"""
from __future__ import annotations

import re

from mandately.core import words as core_words
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

RIGHTS = ("release", "go", "ship")      # the words an owner holds, in the order the page names them


def is_name(text: str) -> bool:
    """Whether `text` reads as a person's name, a board name, and not an id: no email, and a space or a capital
    ("Ann Smith", "Ann"), never a login ("annsmith"). `names` reads `aliases` by it too."""
    s = (text or "").strip()
    return bool(s) and "@" not in s and (" " in s or s != s.lower())


def names(policy: PolicySet, ledger: Ledger, given: dict[str, str] | None = None) -> dict[str, str]:
    """Each person's name by their id under people.yml, for `said`: an alias that is a name (a board name, with a space
    or a capital, never an email or a login), then the name the board gave a word on the page that waits for a pass,
    then `given` (a Multica email -> the name the board gives it, as at sign-in); a later one wins, but a login never
    replaces a name, so every screen names a person as the header does (cli/signin.py `called`, STK-3829). From
    cli/overview.py (STK-5028)."""
    out: dict[str, str] = {}
    for k, v in policy.aliases.items():
        if k != v and is_name(k):
            out.setdefault(v, k.strip())

    def put(who: str, name: str) -> None:
        if is_name(name) or who not in out:
            out[who] = name
    for _, s in core_words.waiting(ledger):
        if s.name and s.name != s.actor:
            put(policy.person(s.actor), s.name)
    for k, v in (given or {}).items():
        if v and v != k:
            put(policy.person(k.strip().lower()), v)
    return out


def name_of(policy, who: str, name: str) -> str:
    """How the page names the person `who` (their people.yml id) whom Multica calls `name`: that name when it reads as
    one, else a name people.yml's `aliases` give their id, else `name` as it is, their login. core.names `names`
    gives every screen the same."""
    if is_name(name):
        return name
    return next((k.strip() for k, v in policy.aliases.items() if v == who and k != v and is_name(k)), name)


def agent_names(policy, ledger) -> dict[str, str]:
    """How the page names each agent's account the stack knows a name for, by its id: the name it was last pushed to
    the board as (the ledger's `agent` row, core.agents `pushed`, as Agents > Agents names it), else a name people.yml's
    `aliases` give it (`is_name`, "Reviewer"). An account neither names keeps its id, which a screen shows beside the
    name where it has one (STK-4017: Company listed 11 accounts as `multica-agent:<uuid>`)."""
    out: dict[str, str] = {}
    for k, v in policy.aliases.items():
        if k != v and is_name(k) and policy.is_agent(v):
            out.setdefault(v, k.strip())
    for r in ledger.rows(kind="agent") if ledger is not None else ():
        name = str(r.data.get("name") or "").strip()
        if name:
            out[r.id.removeprefix("agent:")] = name
    return out


def holders(policy, names: dict[str, str] | None = None) -> dict[str, dict]:
    """Who may give each right on the page, for a control a person may not use (UI31: it names who may, and the rule):
    the owner's, `owner`, anyone people.yml names (`anyone`, for `hold`), each of people.yml `roles` and of the rights
    every team has, by name where Multica gave one at a sign-in, else by a name people.yml's `aliases` give them, else by
    their id (STK-4063: "Only ann@wexby.test may ..." for an owner people.yml calls Ann), agents left out, as they
    never sign in here."""
    named = {(p := policy.person(k.strip().lower())): name_of(policy, p, v) for k, v in (names or {}).items() if v}
    shown = lambda ids: [named.get(p) or name_of(policy, p, p)                                      # noqa: E731
                         for p in dict.fromkeys(policy.person(i) for i in ids) if not policy.is_agent(p)]
    out = {"owner": {"who": shown(policy.owner), "rule": "people.yml `owner`"},
           "anyone": {"who": shown(policy.holders(None)), "rule": "people.yml: anyone it names"}}
    for right in dict.fromkeys([*RIGHTS, *policy.roles]):
        out[right] = {"who": shown(policy.holders(right)), "rule": f"people.yml `roles.{right}`"}
    return out


def said(trail: list[dict], names: dict[str, str]) -> list[dict]:
    """The words of core.words `trail`, each said once (STK-3178; STK-5394, from cli/overview.py, read by
    Overview and the menu's words): the person by name where `names` gives one, and the
    reason without the "<who> said `<word>`" its row says already."""
    out = []
    for w in trail:
        name = w["name"] if w["waiting"] else names.get(w["who"]) or w["name"]
        out.append({**w, "name": name, "reason": _rest(w["reason"], w["who"], w["name"], name)})
    return out


def _rest(reason: str, *who: str) -> str:
    """A word's reason without the "<who> said `<word>`" it opens with: "" when nothing follows, else the rest as a
    sentence ("Without holding `release`."). `who` are the speaker's id and names."""
    alts = "|".join(re.escape(w) for w in dict.fromkeys(who) if w)
    m = re.match(rf"(?:{alts}) said `[^`]*`[.:,]?\s*", reason) if alts else None
    if m is None:
        return reason
    rest = reason[m.end():].strip()
    rest = "it " + rest[len("which "):] if rest.startswith("which ") else rest
    return rest[:1].upper() + rest[1:]


def may_make_control(policy: PolicySet, email: str) -> bool:
    """Whether the person signed in as `email` may make the control issue: an owner, or a person who holds `release` in
    people.yml (STK-5394, from cli/admin.py)."""
    return policy.person(email) in policy.owner or policy.has_role(email, "release")


def rights_of(policy: PolicySet, email: str) -> dict:
    """Who a Multica email is under the rules, and their rights (STK-5394, from cli/signin.py, which signs them in):
    `id` their people.yml id; a person's deputy (people.yml `deputy`, core.deputies) is its person, with their read
    rights alone (`deputy` its own account: it reads what they read, and says nothing here, STK-4843); an agent's
    account (`agent`) holds none here, as agents work through the board, never the page; else `owner` holds every right,
    and `rights` are each right people.yml's `roles` gives them, in the file's order."""
    from mandately.core import deputies
    who = policy.person(email.strip().lower())
    out = {"id": who, "owner": False, "rights": (), "agent": False, "deputy": None}
    if (d := deputies.of_actor(policy, email.strip().lower())) is not None:
        return {**out, "id": d.person, "deputy": d.board}
    if policy.is_agent(who):
        return {**out, "agent": True}
    owner = who in policy.owner
    return {**out, "owner": owner, "rights": tuple(dict.fromkeys([*(RIGHTS if owner else ()),
                                                                 *(r for r, people in policy.roles.items()
                                                                   if who in people)]))}
