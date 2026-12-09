# SPDX-License-Identifier: BUSL-1.1
"""Key rotation (STK-2973) and the keys' registry (STK-3321): the keys a team holds, by name only, who holds each, the
day each is due to be rotated, and one ask when that day comes. Rotating the key itself stays a person's.

The team's `.mandately/keys.yml`, optional:

    keys:
      OPENROUTER_API_KEY: {rotated: 2026-10-14, every: 90}    # due 90 days after the day it was last rotated
      DEPLOY_KEY: {due: 2027-01-31}                           # due on a day of its own
      SENTRY_AUTH_TOKEN: {held_by: stack:mandately}           # who holds it: a service of the stack, or a zone
      CLAUDE_CODE_OAUTH_TOKEN: {held_by: [runner:worker, runner:lead]}
      STRIPE_SECRET_KEY: {held_by: outside:product}           # where Mandately carries nothing: named for consent
    scan: [~/.claude/projects]          # where `mand leaks` looks for a credential (evidence.leaks)

A name, days, a number of days and holders: never a value. A file that holds anything with a credential's shape or
place (evidence.redact) is refused without repeating it, and so is a name that is not a setting's name.

The registry: `held_by` names who holds a key, `stack:<service>` (a service of the stack, as deploy/compose.yml names
it, which `mand up` carries the key into, cli/up.py `carry`), `runner:<zone>` (a zone of zones.yml, whose `keys` must
list it) or `outside:<holder>` (held outside the stack and the zones, such as by the team's product or its CI: carried
by nothing and checked against nothing, so a consent's `keys:` line may name it, core.plans), one or a list. The
default pack's keys.yml holds the rows of the stack's own keys (its GitHub token or App, its Multica token); a team's
row of the same name is laid over it, setting by setting (`load`). Once the team's file names a stack or zone holder of
its own, beyond those rows (`Keys.registered`; an `outside:` holder is none), the registry is the team's and is checked
whole (`check`): each variable or file a connection the rules turn on declares (adapters/needs.py) needs a row. Before
that, `mand up` carries what the connections declare, as it did before the registry.

The keys the stack makes itself (STK-3860) are the default pack's rows with `made`: how `mand up` makes each, once, into
the stack's .env (cli/up.py `settings`), read there by the services `held_by` names (deploy/compose.yml), and never
carried from the tokens file. `made` is Mandately's own: a team's row of the same name may say who else holds the name,
never how it is made (`load`). New since the control plane, whose policy/keys.yml named POSTGRES_PASSWORD (:14) and
GF_SECURITY_ADMIN_PASSWORD (:53) under their holders and made none of them.

On the ledger each key with a due day is a row of kind `rotation` (`rotation:<name>`), in lifecycle.yml's
`rotation.states` (the default pack's when the team's file has none): `current` while its due day is ahead, `due` from
that day, `retired` once keys.yml no longer names it with a due day. Each pass reads keys.yml again, so a key rotated and
given a new `rotated` day goes back to `current` with a transition, and a key named again after it retired opens again.
A key with a holder and no due day has no rotation row.

With the board's writes on, a key that is due gets one ask per due day, on an issue filed for it, to the people the
`due` state's `owner` names (core.asks), never an agent. The ask closes on a reply (`go`), or as `moved` once the key's
due day moves on. An ask that exists is never posted again. With writes off, the rows are recorded and nothing is
posted.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Collection, Mapping

import yaml

from mandately.adapters.base import PartlyFiled, offers
from mandately.core import asks, schema
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import DEFAULT_PACK, PolicyError, PolicySet
from mandately.core.yamlio import yaml_load
from mandately.evidence import redact

FILE = "keys.yml"
STATES = ("current", "due", "retired")
SETTINGS = ("rotated", "every", "due", "held_by", "made")
HOLDER = re.compile(r"(?P<side>stack|runner|outside):(?P<name>[A-Za-z0-9_.-]+)")   # stack:mandately, runner:worker
CARRIED = ("stack", "runner")      # the sides Mandately carries a key to; `outside` is held where it carries nothing

Post = Callable[[str, str, list], tuple]


@dataclass(frozen=True)
class Key:
    name: str
    due: date | None = None         # the day it is due to be rotated; None for a key held and never rotated here
    rotated: date | None = None     # the day it was last rotated, when keys.yml says
    every: int | None = None        # the days between rotations, when keys.yml says
    held_by: tuple[str, ...] = ()   # who holds it: stack:<service>, runner:<zone> or outside:<holder>
    made: Made | None = None        # the stack makes it into its .env: the default pack's rows only


@dataclass(frozen=True)
class Made:
    """How `mand up` makes a key of the stack's own: `bytes` random bytes as `as` (hex or base64url), after `prefix`."""
    as_: str
    bytes: int
    prefix: str = ""


@dataclass(frozen=True)
class Keys:
    keys: tuple[Key, ...] = ()
    scan: tuple[str, ...] = ()      # the files and folders `mand leaks` reads
    owner: str = "owner"            # who is asked when a key is due: lifecycle.yml rotation.states.due.owner
    version: str = ""               # the first characters of keys.yml's hash, as a rule cites it
    states: dict = field(default_factory=dict)
    registered: bool = False        # the team's file names stack or zone holders of its own: checked whole
    listed: tuple[str, ...] = ()    # the names the team's own file lists, for a consent's `keys:` (core.plans)

    def rule(self, name: str) -> str:
        return f"{FILE}: keys.{name}@{self.version}"

    def row(self, name: str) -> Key | None:
        return next((k for k in self.keys if k.name == name), None)

    def held(self, holder: str) -> list[Key]:
        """The keys `holder` (stack:<service>, runner:<zone> or outside:<holder>) holds."""
        return [k for k in self.keys if holder in k.held_by]


def row_id(name: str) -> str:
    return f"rotation:{name}"


# --- reading keys.yml -----------------------------------------------------------------------------------------------
def load(directory: str | Path, policy: PolicySet | None = None) -> Keys:
    """The keys in `directory/keys.yml` (none when there is no file) laid over the default pack's rows, with the
    rotation states of `policy`'s lifecycle.yml. Raises PolicyError naming the file and key of the first problem, never
    a value."""
    p = Path(directory) / FILE
    keys = parse(p.read_text()) if p.is_file() else Keys()
    block = _states(policy)
    owner = str((block.get("due") or {}).get("owner") or "owner")
    if policy is not None and owner not in ("owner", *policy.roles):
        raise PolicyError(f"lifecycle.yml: rotation.states.due.owner `{owner}` is neither `owner` nor a role in "
                          "people.yml")
    base = {k.name: k for k in defaults().keys}
    # `made` is the default pack's (a copy of its row, as a test's pack has, is the same row)
    own = next((k.name for k in keys.keys
                if k.made is not None and (k.name not in base or base[k.name].made != k.made)), None)
    if own is not None:
        raise PolicyError(f"{FILE}: keys.{own}.made is Mandately's own: the stack makes only the keys its own rows "
                          "name. Take `made` off, and give the key's holders alone")
    # a team's own stack or zone holders, beyond the default pack's rows (a copy of those, as a test's pack has,
    # registers nothing; nor does a key held only outside, which carries nothing, so listing one changes no carry)
    mine = any(carried(k) and (k.name not in base or carried(base[k.name]) != carried(k)) for k in keys.keys)
    return Keys(over(tuple(base.values()), keys.keys), keys.scan, owner, keys.version, block, registered=mine,
                listed=tuple(k.name for k in keys.keys))


def defaults() -> Keys:
    """The default pack's keys.yml: the rows of the stack's own keys."""
    p = DEFAULT_PACK / FILE
    return parse(p.read_text()) if p.is_file() else Keys()


def over(base: tuple[Key, ...], team: tuple[Key, ...]) -> tuple[Key, ...]:
    """The team's rows laid over `base`, setting by setting: a team row that names only a rotation keeps the default's
    holders, and one that names only holders keeps no rotation of the default's (it has none)."""
    mine = {k.name: k for k in team}
    out = []
    for k in base:
        t = mine.pop(k.name, None)
        out.append(k if t is None else Key(k.name, t.due if t.due or t.every else k.due,
                                            t.rotated if t.due or t.every else k.rotated,
                                            t.every if t.due or t.every else k.every, t.held_by or k.held_by,
                                            k.made))
    return tuple(out) + tuple(mine.values())


def made() -> tuple[Key, ...]:
    """The default pack's rows of the keys the stack makes itself (`made`), as `mand up` makes them."""
    return tuple(k for k in defaults().keys if k.made is not None)


def carried(k: Key) -> tuple[str, ...]:
    """Its holders Mandately carries it to: stack:<service> and runner:<zone>, not outside:<holder>."""
    return tuple(h for h in k.held_by if h.split(":", 1)[0] in CARRIED)


def parse(text: str) -> Keys:
    """keys.yml's text, checked."""
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{FILE}: not valid YAML ({_where(e)})") from None    # the message would quote the line
    if not isinstance(doc, dict):
        raise PolicyError(f"{FILE}: must be a mapping at the top")
    # First what could repeat a value pasted where a name goes, which the schema's words would name: a key at the top,
    # a key's name, a setting's name, a path to scan. Then the schema (admin/schemas/keys.yml.json).
    if set(doc) - {"keys", "scan"}:
        raise PolicyError(f"{FILE}: at the top it takes `keys` and `scan`, and nothing else")
    named = doc.get("keys") or {}
    if not isinstance(named, dict):         # the schema reads a list there as the page's rows
        raise PolicyError(f"{FILE}: `keys` maps each key's name to its rotation")
    for name, spec in named.items():
        if redact.text(str(name))[1]:
            raise PolicyError(f"{FILE}: a key's name is a setting's name, such as OPENROUTER_API_KEY, never its value")
        extra = [str(k) for k in (spec if isinstance(spec, dict) else ()) if k not in SETTINGS]
        if extra:
            raise PolicyError(f"{FILE}: keys.{name}.{_shown(extra[0])} is not a setting. A key takes `rotated` and "
                              "`every`, or `due`, and `held_by`")
    scan = doc.get("scan") or []
    for i, s in enumerate(scan if isinstance(scan, list) else ()):
        if isinstance(s, str) and redact.text(s)[1]:
            raise PolicyError(f"{FILE}: scan[{i}] holds a credential. The file names keys, never their values")
    try:
        doc = schema.read(FILE, doc)
    except schema.Invalid as e:
        raise PolicyError(str(e)) from None
    out = [_key(str(name), spec) for name, spec in (doc.get("keys") or {}).items()]
    return Keys(tuple(out), tuple(doc.get("scan") or ()), version=hashlib.sha256(text.encode()).hexdigest()[:8])


def _key(name: str, spec: dict) -> Key:
    """A key's due day and holders from its settings, each of their shapes checked already: `rotated` and `every`, or
    `due`, and `held_by`; a key with a holder may have no due day."""
    where = f"{FILE}: keys.{name}"
    rotated, due = _day(spec, "rotated", where), _day(spec, "due", where)
    every = spec.get("every")
    held = _holders(spec.get("held_by"))
    if due is not None and every is not None:
        raise PolicyError(f"{where} takes `due`, or `rotated` and `every`, not both")
    if due is None and (rotated is None or every is None) and not (held and rotated is None and every is None):
        raise PolicyError(f"{where} needs `rotated` and `every`, or `due`" + ("" if held else ", or `held_by` alone"))
    m = spec.get("made")
    return Key(name, due or (rotated + timedelta(days=every) if every else None), rotated, every, held,
               Made(m["as"], m["bytes"], m.get("prefix") or "") if m else None)


def _holders(v: object) -> tuple[str, ...]:
    """`held_by`: one holder or a list of them, each stack:<service>, runner:<zone> or outside:<holder> (the schema's
    shape, checked already)."""
    if v is None:
        return ()
    return tuple(dict.fromkeys(v if isinstance(v, list) else [v]))


def check(keys: Keys, declared: Mapping[str, str], services: Collection[str],
          zones: Mapping[str, Collection[str]] | None) -> None:
    """keys.yml held against the rest of the rules; raises PolicyError naming both files. Each `stack:<service>` is one
    of `services` (the stack's services that `mand up` carries keys into: those deploy/compose.yml gives an env file),
    and each `runner:<zone>` a zone of zones.yml (`zones`: {zone: the keys it lists}; None without the file) whose
    `keys` list the key; an `outside:<holder>` is checked against nothing. Once the team's own file names a stack or
    zone holder (`registered`), each variable or file of `declared` ({its name: the connection that reads it}) has a
    row. A key the stack makes (`made`) is held through its .env, by any service of compose.yml, so its holders there
    are not held to `services`."""
    for k in keys.keys:
        for h in k.held_by:
            side, name = HOLDER.fullmatch(h).group("side", "name")
            where = f"{FILE}: keys.{k.name}.held_by {h}"
            if side == "stack" and name not in services and k.made is None:
                raise PolicyError(f"{where} is no service the stack carries keys into. Those are "
                                  f"{', '.join(sorted(services))}")
            if side == "runner" and (zones is None or name not in zones):
                raise PolicyError(f"{where} is no zone of zones.yml. Name one of its zones, or add the zone there")
            if side == "runner" and k.name not in zones[name]:
                raise PolicyError(f"{where}, and zones.yml: zones.{name}.keys lacks {k.name}. List it there, or take "
                                  "the holder off")
    if keys.registered:
        for name, by in declared.items():
            if keys.row(name) is None:
                raise PolicyError(f"{FILE}: keys has no row for {name}, which {by} in connections.yml reads. Add "
                                  f"`{name}: {{held_by: stack:mandately}}`, or the holder that has it")


def _day(spec: dict, key: str, where: str) -> date | None:
    v = spec.get(key)
    if v is None or (isinstance(v, date) and not isinstance(v, datetime)):
        return v
    raise PolicyError(f"{where}.{key} is a day, such as 2026-11-16")


def _shown(s: str) -> str:
    """A name as a mistake shows it: never a credential, which a person may have typed where a name goes."""
    return "<a value>" if redact.text(s)[1] else s


def _where(e: yaml.YAMLError) -> str:
    mark = getattr(e, "problem_mark", None)
    return f"line {mark.line + 1}" if mark is not None else "it does not parse"


def _states(policy: PolicySet | None) -> dict[str, dict]:
    """lifecycle.yml `rotation.states`, the team's or else the default pack's, checked: the three states, by name."""
    from mandately.core import policy as core_policy       # the file as core.policy reads it, its schema checked
    team = core_policy.document("lifecycle.yml", policy.source["lifecycle.yml"]) \
        if policy is not None and policy.source.get("lifecycle.yml") else {}
    block = team.get("rotation") or core_policy.default_document("lifecycle.yml").get("rotation") or {}
    where = "lifecycle.yml: rotation"
    if not isinstance(block, dict) or set(block) - {"states"} or not isinstance(block.get("states"), dict):
        raise PolicyError(f"{where} takes `states`, a key's states: {', '.join(STATES)}")
    states = {str(k): (v or {}) for k, v in block["states"].items()}
    if sorted(states) != sorted(STATES):
        extra = [n for n in states if n not in STATES]
        missing = [n for n in STATES if n not in states]
        raise PolicyError(f"{where}.states: " + (f"`{extra[0]}` is not one of a key's states" if extra else
                                                 f"`{missing[0]}` is missing"))
    for name, spec in states.items():
        if not isinstance(spec, dict) or set(spec) - {"owner", "terminal", "category"}:
            raise PolicyError(f"{where}.states.{name} takes `owner` and `category`, and `terminal` for `retired`")
        if bool(spec.get("terminal")) != (name == "retired"):
            raise PolicyError(f"{where}.states: `retired` is the one terminal state")
    return core_policy.categorised(states, closes=False)


# --- a pass ---------------------------------------------------------------------------------------------------------
def run(board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post, writes: bool, keys: Keys) -> list[str]:
    """Read keys.yml against the ledger, then ask about each key that is due. What the board did not take, as
    "<what>: <why>"."""
    rows = read(keys, ledger, now)
    failed: list[str] = []
    for row in rows:
        _settle(row, ledger, now)
        if writes and board is not None and row.state == "due":
            _ask(row, keys, board, policy, ledger, now, post, failed)
    return failed


def read(keys: Keys, ledger: Ledger, now: datetime) -> list[Row]:
    """Each key's row as keys.yml says today, with a transition when its state or due day changed; a key keys.yml no
    longer names retires. The rows of the keys it names."""
    today = now.astimezone(timezone.utc).date()
    out = []
    rotated = [k for k in keys.keys if k.due is not None]       # a key held and never rotated here has no row
    for k in rotated:
        state = "due" if today >= k.due else "current"
        row = ledger.get(row_id(k.name))
        if row is None:
            row = Row(id=row_id(k.name), kind="rotation", state=state, opened=now, updated=now)
            frm = None
        else:
            frm = row.state
        again = f"#reopened@{now.isoformat()}" if row.closed is not None else ""    # named again after it retired
        moved = frm != state or bool(again) or row.data.get("due") != k.due.isoformat()
        data = {**row.data, "name": k.name, "due": k.due.isoformat(),
                "rotated": k.rotated.isoformat() if k.rotated else None, "every": k.every}
        owner = str(keys.states.get(state, {}).get("owner") or "owner")
        if moved or data != row.data or owner != row.owner:
            row.state, row.closed, row.outcome, row.owner, row.data = state, None, None, owner, data
            row.updated = now if moved else row.updated
            ledger.put(row)
        if moved:
            ledger.record(Transition(row.id, now, state, asks.ASKER.id, asks.ASKER.type, from_state=frm,
                                     event=f"{row.id}@{k.due.isoformat()}{again}", verdict="record",
                                     rule=keys.rule(k.name),
                                     reason=reading(k, state)))
        out.append(row)
    named = {row_id(k.name) for k in rotated}
    for row in ledger.rows(kind="rotation", open_only=True):
        if row.closed is None and row.id not in named:
            frm = row.state
            row.state, row.closed, row.outcome, row.updated, row.owner = "retired", now, "retired", now, None
            ledger.put(row)
            ledger.record(Transition(row.id, now, "retired", asks.ASKER.id, asks.ASKER.type, from_state=frm,
                                     event=f"{row.id}#retired@{now.isoformat()}", verdict="record",
                                     rule=f"{FILE}: keys@{keys.version}",
                                     reason=f"{FILE} no longer names {row.data.get('name')}."))
            _settle(row, ledger, now)
    return out


def _date(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def reading(k: Key, state: str) -> str:
    """A key's due day as one line a person reads."""
    since = f", {k.every} days after it was last rotated on {_date(k.rotated)}" if k.every else ""
    return f"{k.name} is {'due' if state == 'due' else 'next due'} to be rotated on {_date(k.due)}{since}."


def _settle(row: Row, ledger: Ledger, now: datetime) -> None:
    """Close the ask about an earlier due day, or about a key that retired: nobody needs asking about it any more."""
    asked = row.data.get("ask") or {}
    if not asked.get("row") or (row.closed is None and asked.get("due") == row.data.get("due")):
        return
    ask = ledger.get(asked["row"])
    if ask is not None and ask.closed is None:
        why = (f"{row.data['name']} retired." if row.closed is not None else
               f"{row.data['name']} is now due on {_date(date.fromisoformat(row.data['due']))}.")
        asks.moot(ask, f"{why} Nobody needs asking about it any more.", now, f"{row.id}@{row.data['due']}#moved",
                  ledger)


def _ask(row: Row, keys: Keys, board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
         failed: list[str]) -> None:
    """One ask per key and due day, on an issue filed for it."""
    d, due = row.data, row.data["due"]
    asked = d.get("ask") or {}
    if asked.get("due") != due:
        asked = {"due": due}
    if asked.get("row") or not offers(board, "issues"):
        return                                  # asked already, or a board that cannot file an issue
    k = next(k for k in keys.keys if k.name == d["name"])
    who = [p for p in asks.holders(policy, keys.owner) if not policy.is_agent(p)]
    if not asked.get("issue"):
        try:
            try:
                asked["issue"] = board.file_issue(
                    f"Rotate {k.name}: due on {_date(k.due)}",
                    f"{reading(k, 'due')}\n\nFiled by Mandately from {FILE}. The ask below waits for "
                    f"{', '.join(who) or 'nobody'}.")
            except PartlyFiled as err:          # the issue exists: keep its key, never file it again
                asked["issue"] = err.key
                failed.append(f"rotation {k.name}: {err}")
        except NotImplementedError:
            return
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            failed.append(f"rotation {k.name}: {err}")
            return
        d["ask"] = asked
        ledger.put(row)
    rule = keys.rule(k.name)
    since = f"every {k.every} days, and it was last rotated on {_date(k.rotated)}" if k.every else \
        f"by {_date(k.due)}"
    ask = asks.Ask(ref=asked["issue"], needs=keys.owner, who=who,
                   what=f"The key {k.name} is due to be rotated. Its due day is {_date(k.due)}.",
                   why=f"Your rules rotate it {since} ({rule}).",
                   move=(f"rotate it, then change `keys.{k.name}` in {FILE} by pull request",
                         "this ask closes once it merges"),
                   options=[("go", "the key stays in use as it is, and this ask closes")],
                   recommended=f"rotate it, then change `keys.{k.name}` in {FILE} by pull request",
                   if_no_answer=f"the key stays in use. Nobody is asked again about {k.name} until its due day "
                                "changes.",
                   word="go")
    made, why = asks.post(ask, Event("board", "rotation", now, asked["issue"], asks.ASKER, id=f"{row.id}@{due}#ask"),
                          rule, now, post, ledger, asks.raised_from(f"{row.id}@{due}", row.id, ledger))
    if why is not None:
        failed.append(f"{ask.ref}: {why}")
    if made is not None:
        asked["row"] = made.id
        d["ask"] = asked
        ledger.put(row)
