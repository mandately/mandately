# SPDX-License-Identifier: BUSL-1.1
"""Routing (STK-3006): which agent takes an item, and which seat its runs use, as data in a team's optional
`routing.yml`. Without the file, an item goes to the agent of the role its plan names (core.roles), as before.

    lane:                           # where an item's lane is read
      metadata: lane                # the item's metadata key that holds it; `lane` without it
      titles: {"shape:": planner}   # a title that starts with this text (in any case) is on that lane, whatever the key
    routes:                         # the first row whose facts all hold names the agent
      - {lane: runner, agent: Runner}
      - {kind: defect, agent: Lander}
      - {repository: acme/app, role: Builder, agent: Mobile}
      - {lane: [stack, human], agent: none}   # never an agent's: the item is reported, not given
    seats:                          # the seat each agent's runs use, by the agent's name
      build: [Lander, Runner]
    other_seat: lead                # the seat of an agent no seat lists; without it, no seat
    no_seat: [Scout]                # agents that run on no seat, whatever `other_seat` says
    lend:                           # an idle seat runs the agents of a seat at its usage limit (core.seats)
      - {from: ops, to: lead}
      - {from: ops, to: build, max_hours: 5}

The facts a row reads, each one value or a list of them (any of them holds), compared in any case:

- `role`: the role the item's plan names it for (core.plans);
- `kind`: its kind of work, as the playbooks read it from the board (core.playbooks, the row's `work_kind`);
- `lane`: a `titles` lane its title starts with, else its metadata `lane.metadata`;
- `repository`: a repository its consent's `scope:` lines name (core.consent), by short name or as owner/name.

A row names `agent` and at least one fact. Its agent is the agent of a role in the register that takes items (one that
may build or plan): the item goes to that agent within that role's capacity, which may be another role than the one
the plan names, as a control plane's lanes do. `none` gives the item to no agent: dispatch reports it each pass, as
the control plane skips a child on a lane no agent has. An item no row matches goes to its role's own agent.

A seat is a name a run carries on its `run` row (`seat`, stamped where the row opens, core.engine), so a usage limit or
a report can be read per seat. It is never a token, a key or where one is kept. An agent's seat is the first seat that
lists it by its name on the board, or by the name people.yml's aliases give its id.

A `lend` row lets the seat `from`, while it is idle, run the agents of the seat `to` while `to` sits out a usage limit
that resets within `max_hours` (5 without it), and gives them back at that reset (core.seats, STK-3036). Both are seats
the file names, under `seats` or as `other_seat`. The rows are tried in order, and a seat is lent to one seat at a time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import yaml

from mandately.core import consent as _consent
from mandately.core import schema
from mandately.core.policy import PolicyError, upgraded
from mandately.core.yamlio import yaml_load

FILE = "routing.yml"
FACTS = ("role", "kind", "lane", "repository")
NONE = "none"                       # a row's `agent` that gives the item to no agent
LANE_KEY = "lane"                   # the metadata key an item's lane is read from without `lane.metadata`
LEND_HOURS = 5                      # a lend row's `max_hours` without one: a weekly limit is never lent


@dataclass(frozen=True)
class Route:
    row: int                        # its place in `routes`, 0 for the first
    agent: str | None               # None: never an agent's
    when: tuple[str, ...]           # its facts, each `<fact> is <value>` or `<fact> in [a, b]` (FACTS), optionally `not`
    why: str = ""

    @property
    def name(self) -> str:
        """The row as a message names it: routes[0] (lane runner)."""
        return f"routing.yml routes[{self.row}] ({self.why or ', '.join(self.when)})"


@dataclass(frozen=True)
class Lend:
    row: int                        # its place in `lend`, 0 for the first
    lender: str                     # the seat lent (`from`)
    to: str                         # the seat whose agents it runs while that seat sits out its limit
    max_hours: float = LEND_HOURS   # lent only for a limit that resets within this many hours

    @property
    def name(self) -> str:
        return f"routing.yml lend[{self.row}] ({self.lender} to {self.to})"


@dataclass(frozen=True)
class Rules:
    routes: tuple[Route, ...] = ()
    lane_key: str = LANE_KEY
    titles: tuple[tuple[str, str], ...] = ()       # (a title's start, lower case; its lane)
    seats: tuple[tuple[str, tuple[str, ...]], ...] = ()     # (seat, its agents' names, lower case)
    other_seat: str | None = None
    no_seat: tuple[str, ...] = ()
    lend: tuple[Lend, ...] = ()

    def seat_of(self, *names: str) -> str | None:
        """The seat the runs of the agent known by any of `names` use; None: no seat."""
        known = {n.strip().lower() for n in names if n and n.strip()}
        if not known:
            return None
        for seat, agents in self.seats:
            if known & set(agents):
                return seat
        return None if known & set(self.no_seat) else self.other_seat


def _names(v) -> tuple[str, ...]:
    return tuple(x.strip().lower() for x in v or [])


def _mapping(v, says: str, where: str) -> dict:
    """A table the file keeps as a mapping, one row per key. The schema reads a list there as the page's rows; the
    engine reads the file's mapping, each row filled (a row left empty that is a mapping reaches here as `{}`)."""
    if v is not None and (not isinstance(v, dict) or any(x is None for x in v.values())):
        raise PolicyError(f"{where}: {says}")
    return v or {}


def parse(text: str, register: Callable[[], list] | None = None, where: str = FILE) -> Rules:
    """`routing.yml` from its text, checked: its shape against its schema (core.schema,
    `admin/schemas/routing.yml.json`), then what a schema cannot say: a row's facts, its agent and role against the
    register, and the seats it names. `register`: the team's role register (core.roles), read once the file has a row.
    Raises PolicyError naming the file and the key."""
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{where}: not valid YAML ({e})") from e
    if not isinstance(doc, dict):
        raise PolicyError(f"{where}: must be a mapping at the top")
    try:
        doc = schema.read(FILE, upgraded(FILE, doc))        # an older format reads as the newest (core.old_rules)
    except schema.Invalid as e:
        raise PolicyError(where + str(e)[len(FILE):]) from None

    lane = doc.get("lane") or {}
    key = lane.get("metadata") or LANE_KEY
    titles = _mapping(lane.get("titles"), "lane.titles maps the start of a title to the lane it puts the item on",
                      where)

    takers = None
    routes = []
    for n, r in enumerate(doc.get("routes") or []):
        at = f"{where}: routes[{n}]"
        when = tuple(str(t).strip() for t in r["when"])
        if register is not None and takers is None:
            roles = register()
            takers = {x.agent.lower(): x.name for x in roles if x.agent and x.takes_items}
            names = {x.name.lower() for x in roles}
        agent = r["then"].strip()
        if takers is not None and agent.lower() != NONE and agent.lower() not in takers:
            raise PolicyError(f"{at}.then is {agent}, which acts as no role in your register that takes items (one "
                              "that may build or plan)")
        for role in (x.strip(" '\"") for t in when if t.removeprefix("not ").startswith("role ")
                     for x in t.split(" ", 2)[2].strip("[]").split(",")):
            if takers is not None and role.lower() not in names:
                raise PolicyError(f"{at}.when: the role {role} is no role in your register")
        routes.append(Route(n, None if agent.lower() == NONE else agent, when, str(r.get("why") or "")))

    seats = _mapping(doc.get("seats"), "`seats` maps a seat's name to the agents whose runs use it", where)
    seen: dict[str, str] = {}
    for seat, names_ in seats.items():
        for a in _names(names_):
            if a in seen:
                raise PolicyError(f"{where}: seats.{seat} lists {a}, which seats.{seen[a]} lists too: an agent's runs "
                                  "use one seat")
            seen[a] = seat
    other = doc.get("other_seat")
    no_seat = _names(doc.get("no_seat"))
    both = next((a for a in no_seat if a in seen), None)
    if both:
        raise PolicyError(f"{where}: no_seat lists {both}, which seats.{seen[both]} lists: name it in one of them")
    named = {str(s).strip() for s in seats} | ({other.strip()} if other else set())
    return Rules(routes=tuple(routes), lane_key=key.strip(),
                 titles=tuple((str(k).strip().lower(), v.strip().lower()) for k, v in titles.items()),
                 seats=tuple((str(s).strip(), _names(a)) for s, a in seats.items()),
                 other_seat=other.strip() if other else None, no_seat=no_seat,
                 lend=_lend(doc.get("lend") or [], named, where))


def _lend(rows, named: set[str], where: str) -> tuple[Lend, ...]:
    """The `lend` rows: each lends one seat the file names to another."""
    out = []
    for n, r in enumerate(rows):
        at = f"{where}: lend[{n}]"
        for k in ("from", "to"):
            if r[k].strip() not in named:
                raise PolicyError(f"{at}.{k} is {r[k].strip()}, which is no seat this file names (under `seats` or as "
                                  "`other_seat`)")
        if r["from"].strip() == r["to"].strip():
            raise PolicyError(f"{at} lends {r['from'].strip()} to itself")
        hours = r.get("max_hours")
        out.append(Lend(n, r["from"].strip(), r["to"].strip(), float(LEND_HOURS if hours is None else hours)))
    return tuple(out)


def lane_of(data: dict, rules: Rules) -> str | None:
    """An item's lane from its row's data: a `titles` lane its title starts with, else its metadata key; None when it
    names none."""
    title = str(data.get("title") or "").strip().lower()
    by_title = next((lane for start, lane in rules.titles if title.startswith(start)), None)
    if by_title:
        return by_title
    v = (data.get("metadata") or {}).get(rules.lane_key)
    return str(v).strip().lower() or None if v is not None else None


def facts(data: dict, consent: dict, role: str, rules: Rules) -> dict[str, tuple[str, ...]]:
    """What the rows read of an item: its row's data and consent (core.ledger Row), and the role its plan names."""
    scope = _consent.of_row(consent or {}).scope or ()
    repos = tuple(dict.fromkeys(r.lower() for r, _ in scope))
    kind, lane = data.get("work_kind"), lane_of(data, rules)
    return {"role": (role.strip().lower(),), "kind": (str(kind).lower(),) if kind else (),
            "lane": (lane,) if lane else (), "repository": repos}


def route(rules: Rules, item: dict[str, tuple[str, ...]]) -> Route | None:
    """The first row whose facts all hold for `item` (its FACTS), read by core.selection `decide`, or None: the item
    goes to its role's own agent."""
    from mandately.core import selection
    rows = [*({"when": list(r.when), "then": r} for r in rules.routes), {"when": [], "then": None}]
    fns = {f: (lambda v=item.get(f, ()): v) for f in FACTS}
    # a repository by owner/name or its short name; one a scope names without its owner is each owner/name a row names
    # with that short name (core.consent `_same_repo`)
    named = {x.strip(" '\"") for r in rules.routes for t in r.when
             if (m := selection.operand(selection.term(t)[0])) is not None and m["fact"] == "repository"
             for x in m["value"].strip("[]").split(",")}
    fns["repository"] = lambda: tuple({x for r in item.get("repository", ()) for x in {r, r.rsplit("/", 1)[-1]}} |
                                      {w for r in item.get("repository", ()) if "/" not in r for w in named
                                       if "/" in w and w.rsplit("/", 1)[-1].lower() == r.lower()})
    return selection.decide(rows, selection.Facts(fns))[0]
