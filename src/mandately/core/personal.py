# SPDX-License-Identifier: BUSL-1.1
"""A person's own test box (STK-3035): one machine in the team's cloud that one person keeps and works on, made by the
Minter on its first start, started when the person's hours start and stopped when they end, and on their word. Carried
over from the control plane (its `tools/personbox.py` and `policy/pickup.yml` `boxes.personal`).

people.yml names each, under `boxes`, by the person it belongs to:

    boxes:
      dev: {issue: STK-2243, days: [mon, tue, wed, thu, fri], start: "06:00", stop: "15:00", timezone: UTC}

- `issue`: the box's standing issue, where its words count and its notes go;
- `start` and `stop`: the hours, HH:MM, on `days` (`mon` to `sun`; Monday to Friday without it), in `timezone` (an
  IANA name; else people.yml's `timezone`, else UTC);
- `key`, optional: the person's public SSH key, let in as root when the box is made;
- `machine`, optional: a machine the person has already, made in the cloud by hand, named by its id or its name. The
  watch then starts and stops that one by the hours and the words, posts its address when the cloud gives one, and
  never makes a box for the person nor deletes one: a machine it cannot find is said on the issue, never replaced. A
  box the watch made before the person named their machine is left as it is, for a person to delete. It needs the
  cloud's optional `machine` (adapters.base Cloud), and takes no `key`.

Hours: the box is started at `start` and stopped at `stop`. Each edge acts once; after a gap (the watch was down) only
the newest acts. A box newly listed waits for its next edge or a word: the edges before it are history.

Words: the first line of a new comment on the box's issue, by the box's person, a person holding `box`, or the owner:
    up [<hours>]   start it now. It stops <hours> from now (3 without, at most 24), or at the day's `stop` when later;
                   until then the day's `stop` leaves it running. An `up` that runs out inside the hours (one said
                   in the evening that runs into the next working day) never stops the box: that day's `stop` does
    down           stop it now
Each word is one transition on the issue's row, its rule `box.up` or `box.down`, standing or refused, its event id the
comment's and `#box`, and a standing `up`'s hours after it (`#box:up=4`), its data the comment's id (`base`) and a
standing `up`'s `hours`.

The box is a `box` row, `box:personal/<person>`, its `data` marked `personal`: `planned` until it is made, then `up`
or `stopped`, a transition for each. Each pass of the watch with a cloud (`run_once`, after the Minter's) brings each
box to what its hours and words want: it makes the box on its first start, starts or stops it, and posts one note on
the issue for each pass that answered a word or changed the box. A box between states (booting when asked to stop,
stopping when asked to start) is asked again on a later pass. A stopped box keeps its disk; on AWS and Azure it then
bills only that, on Hetzner in full. The machine carries base.KEEP: the Minter's sweep never deletes it, it never
counts against `cloud.max_boxes`, and core.health never reads it as up past its time. Delete it in the cloud when the
person no longer needs it; a box taken out of people.yml is left as it is.

A team's host box (`kind: mac_host`, STK-4431): one machine the team shares that runs only on a dedicated host, a Mac,
named under `boxes` by its own name, which names nobody:

    boxes:
      mac: {issue: WX-60, kind: mac_host, image: role=mac-host, zone: eu-central-1a, type: mac2-m2.metal}

- `image`: the image the machine starts from, as the cloud names one (on AWS an AMI id, or the tags of the account's
  own image, `role=mac-host`); `zone` and `type`: where the host is allocated, and its type; `timezone` as above, for
  the times its notes give; `tags`, optional: tags the host, the machine and its disk carry besides Mandately's own,
  `key=value`, a comma between several, such as the tag a cloud login's rights are limited to. It has no hours: it acts
  on words only, from a person holding `box` or the owner.
- `up [<hours>]` allocates the host, tagged as this box's, and starts the machine from the image on it, then posts its
  address. The host costs from its allocation whether the machine runs or not, for at least WINDOW (Apple's licence
  puts 24 hours on a Mac host), so it is released at the end of that window, or at the end of the `<hours>` an `up`
  asked for (at most MAX_HOST_HOURS) when later. A second `up` while it is up allocates nothing: it says who has it and
  until when, and moves the release later when its hours reach past it. Before it allocates, the cloud checks what
  the machine needs (`check_host`: the image, the network in the zone); anything missing allocates nothing, and the
  note names it. A failure once the host is allocated is said once per kind, while a later pass asks again.
- `down` takes back what any `up` asked past the window: the machine is removed and the host released at once when the
  window is over, else at its end, and the note says when. The machine stays usable until then.
- One note an hour before the release (WARN). Each allocation, start, scheduled release and release is a note on the
  issue and a transition on the box's row (HOST_ALLOCATED, HOST_STARTED, HOST_SCHEDULED, HOST_RELEASED), the release's
  with the host's hours and the cost tag, so a month's hours read from the ledger. The host and the machine carry
  base.KEEP and the cost tag. It needs the cloud's optional `hosts`, `check_host`, `allocate_host`, `run_on_host` and
  `release_host` (adapters.base Cloud).
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mandately.adapters.base import COST, KEEP, LABEL, UNTIL, BoxLost, Missing, NotAllowed, NotReady, WritesOff, stamp
from mandately.core import boxes as core_boxes
from mandately.core import commands, minter
from mandately.core.control import clock
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition, made_from

KEY = "boxes"                   # people.yml's key
RIGHT = "box"                   # the right to say `up` and `down` on anyone's box
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WORKDAYS = DAYS[:5]
UP_HOURS, MAX_HOURS = 3, 24
UP, DOWN = "box.up", "box.down"
SUFFIX = "#box"
PLANNED, RUNNING, STOPPED = minter.PLANNED, minter.UP, "stopped"
BOT = minter.BOT
FIELDS = ("issue", "days", "start", "stop", "timezone", "key", "machine")
HOST = "mac_host"               # a box's `kind`: the team's machine on a dedicated host, on words only
HOST_FIELDS = ("issue", "kind", "image", "zone", "type", "timezone", "tags")
WINDOW = timedelta(hours=24)    # a Mac host's minimum, from its allocation: released no sooner
WARN = timedelta(hours=1)       # the note before a host is released
MAX_HOST_HOURS = 7 * 24         # an `up <hours>` on a host box
HOST_ALLOCATED, HOST_STARTED = "box.host.allocated", "box.host.started"
HOST_SCHEDULED, HOST_RELEASED = "box.host.scheduled", "box.host.released"
_HHMM = re.compile(r"(?P<h>[01]?\d|2[0-3]):(?P<m>[0-5]\d)")
_SSH = re.compile(r"(ssh-(ed25519|rsa)|ecdsa-sha2-nistp(256|384|521)|sk-(ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com)"
                  r" [A-Za-z0-9+/=]+( [^\n]*)?")


@dataclass(frozen=True)
class Box:
    """One person's own box, as people.yml `boxes` names it."""
    person: str                 # the person it belongs to; a host box's own name, which names nobody
    issue: str
    days: tuple[str, ...]
    start: time | None          # None on a host box, which has no hours
    stop: time | None
    timezone: str               # an IANA name
    key: str | None = None      # the person's public SSH key
    machine: str | None = None  # a machine the person has already, by its id or its name: never made, never deleted
    kind: str | None = None     # HOST: the team's machine on a dedicated host
    image: str | None = None    # a host box's image, as the cloud names one
    zone: str | None = None     # where its host is allocated
    type: str | None = None     # its host's type
    tags: tuple[tuple[str, str], ...] = ()  # a host box's own tags, on its host, its machine and its disk

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def host(self) -> bool:
        return self.kind == HOST

    @property
    def whose(self) -> str:
        """The box as a note names it."""
        return f"the team's box {self.person}" if self.host else f"{self.person}'s box"

    @property
    def row_id(self) -> str:
        return f"box:personal/{self.person}"


def parse(raw: object, people: set[str], agents: set[str], timezone_name: str) -> tuple[Box, ...]:
    """people.yml `boxes`, checked: each key a person people.yml names (the owner, or someone with a right), never an
    agent. Raises ValueError naming the key of the first problem."""
    if raw is None:
        return ()
    if not isinstance(raw, dict):
        raise ValueError("people.yml: `boxes` maps a person to their box: {issue, start, stop}, and optionally days, "
                         "timezone and key")
    out, issues = [], set()
    for person, b in raw.items():
        where = f"people.yml: boxes.{person}"
        if isinstance(b, dict) and b.get("kind") is not None:
            out.append(_host_box(person, b, where, people | agents, timezone_name, issues))
            continue
        if person in agents:
            raise ValueError(f"{where}: {person} is an agent; a box here is a person's own")
        if person not in people:
            raise ValueError(f"{where}: {person} is nobody people.yml names. Name them as the owner or under a right, "
                             f"such as `{RIGHT}`")
        if not isinstance(b, dict):
            raise ValueError(f"{where} is a mapping: issue, start, stop, and optionally days, timezone and key")
        extra = sorted(set(b) - set(FIELDS))
        if extra:
            raise ValueError(f"{where}: `{extra[0]}` is not a key here ({', '.join(FIELDS)})")
        issue = _issue(b, where, issues)
        start, stop = (_hhmm(b.get(k), f"{where}.{k}") for k in ("start", "stop"))
        if start == stop:
            raise ValueError(f"{where}: `start` and `stop` are the same time, so the box would never run")
        days = b.get("days", list(WORKDAYS))
        if not isinstance(days, list) or not days or not all(str(d).lower()[:3] in DAYS for d in days):
            raise ValueError(f"{where}.days lists days of the week: mon, tue, wed, thu, fri, sat, sun")
        name = b.get("timezone") or timezone_name or "UTC"
        try:
            ZoneInfo(str(name))
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"{where}.timezone: `{name}` is no time zone; name one such as Europe/Amsterdam") \
                from None
        key = b.get("key")
        if key is not None and (not isinstance(key, str) or not _SSH.fullmatch(key.strip())):
            raise ValueError(f"{where}.key is one OpenSSH public key, such as ssh-ed25519 AAAA... name@laptop")
        machine = b.get("machine")
        if machine is not None and (not isinstance(machine, str) or not machine.strip()):
            raise ValueError(f"{where}.machine names the machine by its id or its name in your cloud, such as dev-box")
        if machine is not None and key is not None:
            raise ValueError(f"{where}: `key` is let in when Mandately makes the box, and a box on `machine` is never "
                             "made: give one or the other")
        out.append(Box(str(person), issue, tuple(sorted({str(d).lower()[:3] for d in days}, key=DAYS.index)), start,
                       stop, str(name), key.strip() if key else None, machine.strip() if machine else None))
    return tuple(out)


def _issue(b: dict, where: str, issues: set[str]) -> str:
    issue = b.get("issue")
    if not isinstance(issue, str) or not re.fullmatch(commands.KEY, issue.strip().upper()):
        raise ValueError(f"{where}.issue is the box's standing issue, such as WX-12")
    issue = issue.strip().upper()
    if issue in issues:
        raise ValueError(f"{where}.issue: {issue} is another box's issue already; give each box its own")
    issues.add(issue)
    return issue


def _host_box(name: object, b: dict, where: str, named: set[str], timezone_name: str, issues: set[str]) -> Box:
    """A team's host box (`kind: mac_host`, the schema's one kind), checked."""
    if name in named:
        raise ValueError(f"{where}: a {HOST} box is the team's, so its name names nobody: call it, such as, mac")
    extra = sorted(set(b) - set(HOST_FIELDS))
    if extra:
        raise ValueError(f"{where}: `{extra[0]}` is not a key of a {HOST} box ({', '.join(HOST_FIELDS)})")
    issue = _issue(b, where, issues)
    for k, says in (("image", "the image its machine starts from, such as an image id or role=mac-host"),
                    ("zone", "the zone its host is allocated in, such as eu-central-1a"),
                    ("type", "its host's type, such as mac2-m2.metal")):
        if not isinstance(b.get(k), str) or not b[k].strip():
            raise ValueError(f"{where}.{k} is {says}")
    tz = b.get("timezone") or timezone_name or "UTC"
    try:
        ZoneInfo(str(tz))
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"{where}.timezone: `{tz}` is no time zone; name one such as Europe/Amsterdam") from None
    return Box(str(name), issue, (), None, None, str(tz), kind=HOST, image=b["image"].strip(), zone=b["zone"].strip(),
               type=b["type"].strip(), tags=_tags(b.get("tags"), f"{where}.tags"))


def _tags(raw: object, where: str) -> tuple[tuple[str, str], ...]:
    """A host box's `tags`, `key=value` with a comma between several, none of them Mandately's own labels."""
    if raw is None:
        return ()
    pairs = [t.strip().partition("=") for t in raw.split(",")] if isinstance(raw, str) else [("", "", "")]
    own = (minter.LABEL, f"{minter.LABEL}-box", COST, KEEP, UNTIL, "Name")
    for k, eq, v in pairs:
        if not eq or not LABEL.fullmatch(k.strip()) or not LABEL.fullmatch(v.strip()):
            raise ValueError(f"{where} is key=value, a comma between several, such as purpose=mac-host")
        if k.strip() in own:
            raise ValueError(f"{where}: {k.strip()} is a tag Mandately sets itself")
    return tuple((k.strip(), v.strip()) for k, _, v in pairs)


def _hhmm(v: object, where: str) -> time:
    m = _HHMM.fullmatch(str(v).strip()) if isinstance(v, str) else None
    if not m:
        raise ValueError(f"{where} is a time of day as HH:MM, in quotes, such as \"06:00\"")
    return time(int(m.group("h")), int(m.group("m")))


# --- the hours -----------------------------------------------------------------------------------------------------
def _at(box: Box, day, t: time) -> datetime:
    return datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=box.tz).astimezone(timezone.utc)


def _working(box: Box, day) -> bool:
    return DAYS[day.weekday()] in box.days


def _overnight(box: Box) -> timedelta:
    """One day when the hours run past midnight, else none."""
    return timedelta(days=1 if box.stop < box.start else 0)


def _stop(box: Box, day) -> datetime:
    """The `stop` that ends the hours starting on `day`: the next morning's when the hours run past midnight."""
    return _at(box, day + _overnight(box), box.stop)


def newest_edge(box: Box, now: datetime) -> tuple[str, datetime] | None:
    """("start" or "stop", when) of the newest hour edge at or before `now`, or None in the last 8 days."""
    today = now.astimezone(box.tz).date()
    edges = [e for n in range(8) if _working(box, d := today - timedelta(days=n))
             for e in (("start", _at(box, d, box.start)), ("stop", _stop(box, d)))]
    edges = [e for e in edges if e[1] <= now]
    return max(edges, key=lambda e: e[1]) if edges else None


def in_hours(box: Box, at: datetime) -> bool:
    """Whether `at` falls inside the box's hours: the newest hour edge at or before it is a start."""
    e = newest_edge(box, at)
    return e is not None and e[0] == "start"


def next_stop(box: Box, at: datetime) -> datetime:
    """The first `stop` edge after `at`."""
    day = at.astimezone(box.tz).date()
    for n in range(-1, 9):                  # from yesterday: hours past midnight end this morning
        d = day + timedelta(days=n)
        if _working(box, d) and _stop(box, d) > at:
            return _stop(box, d)
    return at + timedelta(days=7)


def day_stop(box: Box, at: datetime) -> datetime | None:
    """Today's `stop` when the hours it ends started on a working day (yesterday, for hours past midnight) and it is
    still ahead of `at`, else None."""
    day = at.astimezone(box.tz).date() - _overnight(box)
    s = _stop(box, day)
    return s if _working(box, day) and at < s else None


def up_until(box: Box, at: datetime, hours: int | None) -> datetime:
    """When an `up` said at `at` runs out: `hours` from then (UP_HOURS without, at most MAX_HOURS), or the day's stop
    when that is later."""
    n = min(hours or UP_HOURS, MAX_HOURS)
    return max([at + timedelta(hours=n), *[s for s in [day_stop(box, at)] if s]])


# --- the words -----------------------------------------------------------------------------------------------------
def word(text: str) -> tuple[str, int | None] | None:
    """(UP or DOWN, the hours or None) when a comment's first line is `up [<hours>]` or `down`; None otherwise."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    if not m:
        return None
    said, rest = m.group("word").lower(), commands._STRIP.sub("", m.group("rest") or "").strip().lower()
    if rest.startswith(":") or rest.startswith("- "):
        rest = ""
    n = re.fullmatch(r"(?P<n>\d{1,3})\s*(h|hours?)?\.?", rest)
    if said == "up" and (not rest or n):
        return UP, int(n.group("n")) if n else None
    if said == "down" and not rest:
        return DOWN, None
    return None


def most_hours(box: Box) -> int:
    """The most hours an `up` on the box asks for."""
    return MAX_HOST_HOURS if box.host else MAX_HOURS


def of_issue(ref: str, boxes: tuple[Box, ...]) -> Box | None:
    return next((b for b in boxes if b.issue == ref.upper()), None)


def track(event: Event, t: Transition | None, policy, ledger: Ledger) -> Transition | None:
    """Record the word a comment on a box's issue carries, once: one `box.up` or `box.down` transition on the issue's
    row, standing or refused. `t` is the comment's own transition (None when it was recorded already)."""
    box = of_issue(event.ref, getattr(policy, "boxes", ()) or ()) if event.kind == "issue.comment" else None
    if box is None or t is None:
        return None
    w = word(str(event.data.get("text", "")))
    row = ledger.get(t.row_id)
    if w is None or row is None:
        return None
    rule, hours = w
    said = "up" if rule == UP else "down"
    actor = policy.person(event.actor.id)
    end, verdict, values = SUFFIX, "refuse", {}
    if event.data.get("edited"):
        reason = f"`{said}` is in an edited comment, so it changes nothing. Say it in a new one."
    elif event.actor.type != "person" or policy.is_agent(actor):
        reason = f"{actor} is not a person; only a person may say `{said}`, so it changes nothing."
    elif actor != box.person and not policy.has_role(actor, RIGHT) and not policy.has_role(actor, "owner"):
        reason = (f"{actor} said `{said}` on {box.whose} without holding `{RIGHT}`, so it changes "
                  "nothing.")
    elif rule == UP and hours == 0:
        reason = f"Say how many hours, 1 to {most_hours(box)}, such as `up 4`. Nothing changed."
    elif box.host:
        verdict, values = "proceed", {"who": actor, **({"hours": min(hours, MAX_HOST_HOURS)} if hours else {})}
        end = f"{SUFFIX}:{said}" + (f"={values['hours']}" if "hours" in values else "")
        reason = (f"{actor} asked for {box.whose} to stop at the end of its host's window." if rule == DOWN else
                  f"{actor} asked for {box.whose} for {values['hours']} hours at least." if "hours" in values else
                  f"{actor} asked for {box.whose}.")
    elif rule == UP:
        values = {"hours": min(hours or UP_HOURS, MAX_HOURS)}
        verdict, end = "proceed", f"{SUFFIX}:up={values['hours']}"
        reason = (f"{actor} asked for {box.person}'s box until "
                  f"{clock(up_until(box, event.at, hours), box.tz)}.")
    else:
        verdict, reason = "proceed", f"{actor} asked for {box.person}'s box to stop now."
    eid, data = made_from(t, end, **values)
    out = Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                     actor_type=t.actor_type, event=eid, verdict=verdict, rule=rule, reason=reason, data=data)
    return out if ledger.record(out) else None


def words(box: Box, ledger: Ledger) -> list[tuple[datetime, str, str, int | None]]:
    """The standing words said on the box's issue, oldest first: (when, the event id, UP or DOWN, an up's hours)."""
    return [w[:4] for w in _said(box, ledger)]


def _said(box: Box, ledger: Ledger) -> list[tuple[datetime, str, str, int | None, str | None]]:
    """`words`, each with who said it, as a host box's word records it."""
    out = []
    for t in ledger.transitions(f"board:{box.issue}"):
        if t.rule in (UP, DOWN) and t.verdict == "proceed":
            out.append((t.at, t.event, t.rule, t.data.get("hours"), t.data.get("who")))
    return sorted(out, key=lambda x: (x[0], x[1]))


# --- the plan ------------------------------------------------------------------------------------------------------
def plan(box: Box, st: dict | None, said: list[tuple[datetime, str, str, int | None]],
         now: datetime) -> tuple[dict, str | None, list[tuple[bool, str]]]:
    """One pass for one box -> (state, want, notes). `want` is RUNNING, STOPPED or None (nothing to do); each note is
    (answers a word, its text). Pure: the caller acts on `want` and posts the notes. `st` holds `since` (words before it
    are history), `edge` (the newest hour edge acted on), `up_until` (when a standing `up` runs out), `want` (what a
    pass could not do yet) and `seen` (the words acted on since `since`)."""
    st = dict(st or {})
    if not st.get("since"):                 # first pass: from now on; the edges so far are history
        e = newest_edge(box, now)
        return ({"since": now.isoformat(), "edge": e[1].isoformat() if e else None, "up_until": None, "want": None,
                 "seen": []}, None, [])
    since, seen = datetime.fromisoformat(st["since"]), set(st.get("seen") or [])
    events: list[tuple[datetime, str, object]] = []
    e = newest_edge(box, now)
    if e and (not st.get("edge") or e[1] > datetime.fromisoformat(st["edge"])):
        events.append((e[1], "edge", e[0]))
        st["edge"] = e[1].isoformat()
    for at, event, rule, hours in said:
        if event in seen or at < since:
            continue
        seen.add(event)
        events.append((at, "word", (rule, hours)))
    want, notes = st.get("want"), []

    def deadline(t: datetime) -> None:
        nonlocal want
        until = datetime.fromisoformat(st["up_until"]) if st.get("up_until") else None
        if until is None or until > t:
            return
        st["up_until"] = None
        if in_hours(box, until):                # an `up` never stops a box inside its hours: the day's stop does
            return
        notes.append((False, f"The `up` ran out at {clock(until, box.tz)}"))
        want = STOPPED

    for t, kind, what in sorted(events, key=lambda x: x[0]):
        deadline(t)
        if kind == "edge" and what == "start":
            want = RUNNING
            notes.append((False, f"The working day starts at {clock(t, box.tz)}"))
        elif kind == "edge":
            if st.get("up_until") and datetime.fromisoformat(st["up_until"]) > t:
                continue                        # an `up` holds it past the day's end
            want = STOPPED
            notes.append((False, f"The working day ends at {clock(t, box.tz)}"))
        elif what[0] == UP:
            until = up_until(box, t, what[1])
            st["up_until"], want = until.isoformat(), RUNNING
            notes.append((True, f"`up`: the box runs until {clock(until, box.tz)}"))
        else:
            st["up_until"], want = None, STOPPED
            notes.append((True, "`down`: the box stops now"))
    deadline(now)
    # words older than a day are history: `since` follows, and `seen` keeps only the words still after it
    st["since"] = max(since, now - timedelta(days=1)).isoformat()
    after = datetime.fromisoformat(st["since"])
    st["seen"] = sorted(ev for at, ev, _, _ in said if ev in seen and at >= after)
    st["want"] = want
    return st, want, notes


# --- the pass ------------------------------------------------------------------------------------------------------
def run_once(boxes: tuple[Box, ...], ledger: Ledger, board, cloud, cfg: core_boxes.Settings | None = None,
             now: datetime | None = None, res: minter.BoxResult | None = None) -> minter.BoxResult:
    """One pass over the people's own boxes: each brought to what its hours and words want. Needs the board's and the
    cloud's writes on; one box's failure is a line in `res.errors`, and the others go on."""
    now, cfg, res = now or datetime.now(timezone.utc), cfg or core_boxes.Settings(), res or minter.BoxResult()
    if not boxes or not minter._writes(cloud) or board is None:    # the board only where the gate writes `other`
        return res
    for box in boxes:
        try:
            (_one_host if box.host else _one)(box, ledger, board, cloud, cfg, now, res)
        except (WritesOff, NotImplementedError):
            return res
        except Exception as err:  # noqa: BLE001 - one box's failure must not stop another's
            res.errors.append(f"{box.row_id}: {type(err).__name__}: {err}")
    return res


def _row(box: Box, ledger: Ledger, now: datetime) -> Row:
    row = ledger.get(box.row_id)
    if row is not None:
        return row
    row = Row(box.row_id, "box", PLANNED, now, now, owner=BOT.id, refs=[f"board:{box.issue}"],
              data={"personal": box.person, "issue": box.issue, **({"kind": box.kind} if box.host else {})})
    ledger.put(row)
    if box.host:
        why = (f"The team's box {box.person}: a {box.type} host in {box.zone}, allocated on `up` on {box.issue} and "
               f"released at the end of its {WINDOW.total_seconds() / 3600:g} hours, or later on an `up <hours>`.")
    else:
        why = (f"{box.person}'s own box: up from {box.start:%H:%M} to {box.stop:%H:%M} ({box.timezone}) on "
               f"{', '.join(box.days)}, and on `up` and `down` on {box.issue}. It is made on its first start.")
    ledger.record(Transition(row.id, now, PLANNED, BOT.id, BOT.type, event=f"{row.id}#planned", verdict="record",
                             rule="minter.planned", reason=why))
    return row


def _one(box: Box, ledger: Ledger, board, cloud, cfg: core_boxes.Settings, now: datetime,
         res: minter.BoxResult) -> None:
    row = _row(box, ledger, now)
    st, want, notes = plan(box, row.data.get("hours"), words(box, ledger), now)
    row.data["hours"] = st
    ledger.put(row)
    if want is None:
        return
    done, result, changed = _act(box, row, want, st, ledger, cloud, cfg, now, res)
    row = ledger.get(row.id) or row
    if done:
        row.data["hours"]["want"] = None
        ledger.put(row)
    asked = [n for n in notes if n[0]]       # a word is always answered; an hour edge only when it changed the box
    if asked or changed:
        said = ". ".join(text for _, text in (asked or notes))
        minter._post(box.issue, f"{said + '. ' if said else ''}{result}\n", {}, board, row, ledger, res)


def _act(box: Box, row: Row, want: str, st: dict, ledger: Ledger, cloud, cfg: core_boxes.Settings, now: datetime,
         res: minter.BoxResult) -> tuple[bool, str, bool]:
    """Bring the box to `want` -> (done, what the box did, whether it changed). Not done: the box is between states, or
    the cloud did not answer; a later pass asks again."""
    if box.machine:
        return _act_named(box, row, want, ledger, cloud, now, res)
    name = row.data.get("name") or minter.box_name(row.id)
    try:
        if not row.data.get("id"):
            if want == STOPPED:
                return True, "There is no box yet: `up` makes one.", False
            return True, _make(box, row, st, ledger, cloud, cfg, now, res), True
        if want == RUNNING:
            cloud.start(row.data["id"])
            if row.state == RUNNING:
                return True, f"Box {name} is running.", False
            minter._move(row, RUNNING, now, f"{row.id}#up@{now.isoformat()}", f"Started box {name} again.", ledger)
            return True, f"Box {name} is starting, with its disk as it was.", True
        cloud.stop(row.data["id"])
        if row.state == STOPPED:
            return True, f"Box {name} is stopped.", False
        minter._move(row, STOPPED, now, f"{row.id}#stopped@{now.isoformat()}", f"Stopped box {name}; its disk is "
                                                                                "kept.", ledger)
        res.stopped += 1
        return True, f"Box {name} is stopping. Its disk is kept, and `up` starts it again.", True
    except NotReady:
        doing = "starting" if want == STOPPED else "stopping"
        return False, f"Box {name} is still {doing}, so a later pass {'stops' if want == STOPPED else 'starts'} it.", \
            False
    except BoxLost as e:
        row.data.update(id=None, name=None)
        minter._move(row, PLANNED, now, f"{row.id}#lost@{now.isoformat()}",
                     f"Box {name} is gone from the cloud ({e}). The next start makes a new one.", ledger)
        if want == STOPPED:
            return True, f"Box {name} is gone from the cloud. `up` makes a new one.", True
        return True, f"Box {name} is gone from the cloud. " + _make(box, row, st, ledger, cloud, cfg, now, res), True
    except (WritesOff, NotImplementedError):
        raise
    except NotAllowed as e:
        res.errors.append(f"{box.row_id}: {e}")
        return False, f"Your cloud account refused it ({e}). A later pass asks again.", False
    except Exception as e:  # noqa: BLE001 - a cloud that did not answer: a later pass asks again
        res.errors.append(f"{box.row_id}: {type(e).__name__}: {e}")
        return False, "The cloud did not answer. A later pass asks again.", False


def _act_named(box: Box, row: Row, want: str, ledger: Ledger, cloud, now: datetime,
               res: minter.BoxResult) -> tuple[bool, str, bool]:
    """`_act` for a box on a machine the person has already (`machine`): it is found by its id or its name and taken
    once, then started and stopped; never made, never deleted. A box made before it is left as it was."""
    find = getattr(cloud, "machine", None)
    missing = (f"No machine named {box.machine} is in your cloud, and Mandately never makes one in its place: make it "
               "there, or take `machine` out of people.yml.")
    took = ""
    try:
        if row.data.get("machine") != box.machine or not row.data.get("id"):
            if not callable(find):
                return True, (f"Your cloud connection cannot find a machine by its name, so {box.machine} is never "
                              "started or stopped."), False
            found = find(box.machine)
            if found is None:
                return True, missing, False
            before, made = row.data.get("name"), row.data.get("id")
            row.data.update(id=found["id"], name=found.get("name") or box.machine, machine=box.machine)
            left = (f" The box {before} ({made}) Mandately made before is left as it is: delete it in your cloud when "
                    "nobody needs it." if made and made != found["id"] else "")
            took = f"Took {row.data['name']} ({found['id']}), {box.person}'s own machine.{left} "
            minter._move(row, STOPPED if found.get("state") in ("stopping", "stopped") else RUNNING, now,
                         f"{row.id}#took@{now.isoformat()}", took.strip() + " Mandately starts and stops it, and never "
                         "deletes it.", ledger)
        name = row.data["name"]
        if want == RUNNING:
            cloud.start(row.data["id"])
            seen = find(row.data["id"]) if callable(find) else None
            at = f" It answers at {seen['address']}." if seen and seen.get("address") else ""
            if row.state == RUNNING:
                return True, (f"{took}It is running.{at}" if took else f"Box {name} is running.{at}"), bool(took)
            minter._move(row, RUNNING, now, f"{row.id}#up@{now.isoformat()}", f"Started {name} again.", ledger)
            return True, (f"{took}It is starting, with its disk as it was.{at}" if took else
                          f"Box {name} is starting, with its disk as it was.{at}"), True
        cloud.stop(row.data["id"])
        if row.state == STOPPED:
            return True, f"{took}Box {name} is stopped.", bool(took)
        minter._move(row, STOPPED, now, f"{row.id}#stopped@{now.isoformat()}", f"Stopped {name}; its disk is kept.",
                     ledger)
        res.stopped += 1
        return True, f"{took}Box {name} is stopping. Its disk is kept, and `up` starts it again.", True
    except NotReady:
        doing = "starting" if want == STOPPED else "stopping"
        return False, f"Box {box.machine} is still {doing}, so a later pass {'stops' if want == STOPPED else 'starts'} " \
                      "it.", False
    except BoxLost:
        row.data.update(id=None)
        return True, missing, True
    except (WritesOff, NotImplementedError):
        raise
    except NotAllowed as e:
        res.errors.append(f"{box.row_id}: {e}")
        return False, f"Your cloud account refused it ({e}). A later pass asks again.", False
    except Exception as e:  # noqa: BLE001 - a cloud that did not answer: a later pass asks again
        res.errors.append(f"{box.row_id}: {type(e).__name__}: {e}")
        return False, "The cloud did not answer. A later pass asks again.", False


# --- a team's host box ---------------------------------------------------------------------------------------------
def release_at(row: Row) -> datetime | None:
    """When the host box's host is released: the end of its window, or of the hours a standing `up` asked when later;
    None without a host."""
    if not row.data.get("allocated"):
        return None
    hold = (row.data.get("window") or {}).get("hold")
    end = datetime.fromisoformat(row.data["allocated"]) + WINDOW
    return max(end, datetime.fromisoformat(hold)) if hold else end


def _one_host(box: Box, ledger: Ledger, board, cloud, cfg: core_boxes.Settings, now: datetime,
              res: minter.BoxResult) -> None:
    """One pass for a team's host box: its new words read in order, then the host and its machine brought to them."""
    row = _row(box, ledger, now)
    st = row.data.setdefault("window", {})
    if not st.get("since"):                 # first pass: from now on; the words so far are history
        st.update(since=now.isoformat(), seen=[])
        ledger.put(row)
        return
    since, seen, notes = datetime.fromisoformat(st["since"]), set(st.get("seen") or []), []
    for at, event, rule, hours, who in _said(box, ledger):
        if event in seen or at < since:
            continue
        seen.add(event)
        notes += _heard(box, row, at, rule, hours, who or "someone")
    st["since"] = max(since, now - timedelta(days=1)).isoformat()
    st["seen"] = sorted(ev for at, ev, *_ in _said(box, ledger) if ev in seen and at >= datetime.fromisoformat(
        st["since"]))
    ledger.put(row)
    answered = bool(notes)
    try:
        notes += _host_act(box, row, ledger, cloud, cfg, now, res)
    except (WritesOff, NotImplementedError):
        raise
    except NotAllowed as e:
        res.errors.append(f"{box.row_id}: {e}")
        if not row.data.get("host"):
            row.data["window"].update(want=None)
            notes.append(f"Your cloud account refused it ({e}), so nothing is allocated. Say `up` again once it may.")
        elif _new_failure(row, str(e), answered):
            notes.append(f"Your cloud account refused it ({e}). A later pass asks again.")
    except Exception as e:  # noqa: BLE001 - the cloud failed this pass: a later pass asks again
        res.errors.append(f"{box.row_id}: {type(e).__name__}: {e}")
        if _new_failure(row, f"{type(e).__name__} {getattr(e, 'status', None) or e}", answered):
            notes.append(f"The cloud did not do it ({type(e).__name__}: {e}). A later pass asks again.")
    else:
        row.data["window"].pop("failed", None)
    ledger.put(row)
    if notes:
        minter._post(box.issue, " ".join(notes) + "\n", {}, board, row, ledger, res)


def _new_failure(row: Row, kind: str, answered: bool) -> bool:
    """Whether a failure needs a note: it answers a word, or a held host bills while it fails in a new way (the same
    failure on every pass is said once)."""
    st = row.data["window"]
    new = answered or (bool(row.data.get("host")) and st.get("failed") != kind)
    st["failed"] = kind
    return new


def _heard(box: Box, row: Row, at: datetime, rule: str, hours: int | None, who: str) -> list[str]:
    """What a standing word changes on the host box's row, and the note that answers it, when it needs one now."""
    st = row.data["window"]
    held = bool(row.data.get("host")) or st.get("want") == RUNNING
    if row.data.get("releasing"):
        return [f"`{'up' if rule == UP else 'down'}`: the host is being released now. Say `up` again once the note "
                "says it is."]
    if rule == UP:
        hold = (at + timedelta(hours=hours)).isoformat() if hours else None
        if not held:
            st.update(want=RUNNING, hold=hold, by=who, again=False)
            return []                       # the allocation's note answers it
        if hold and (not st.get("hold") or hold > st["hold"]):
            st["hold"] = hold
        st["again"] = "up"
        return []                           # answered once the release time is known (`_host_act`)
    if not row.data.get("host"):
        st.update(want=None, hold=None)
        return ["`down`: no Mac is up, so nothing is allocated or released."]
    st.update(hold=None, again="down")
    return []


def _host_act(box: Box, row: Row, ledger: Ledger, cloud, cfg: core_boxes.Settings, now: datetime,
              res: minter.BoxResult) -> list[str]:
    """Bring the host and its machine to the row's words and window -> the notes for this pass."""
    st, notes = row.data["window"], []
    if not callable(getattr(cloud, "allocate_host", None)):
        if st.get("want"):
            st["want"] = None
            return [f"Your cloud connection has no dedicated hosts, so {box.whose} is never allocated."]
        return []
    mine = {**dict(box.tags), **minter.labels(ledger, row.id)}
    if st.get("want") == RUNNING and not row.data.get("host"):
        found = cloud.hosts(mine)           # one a pass allocated before it could record it
        if not found:
            try:                            # what the Mac needs, before anything is paid for
                row.data["image"] = cloud.check_host(box.image, box.zone)
            except Missing as e:
                st["want"] = None
                return [f"`up`: nothing is allocated, since the Mac could not start ({e}). Say `up` again once that "
                        "is fixed."]
        hold = datetime.fromisoformat(st["hold"]) if st.get("hold") else now
        labels = {**mine, COST: cfg.cost, KEEP: "true", UNTIL: stamp(max(now + WINDOW, hold))}
        host = found[0]["id"] if found else cloud.allocate_host(box.type, box.zone, labels)
        allocated = (found[0].get("allocated") if found else None) or now
        row.data.update(host=host, allocated=allocated.isoformat())
        st["want"] = None
        _record(row, RUNNING, now, f"{row.id}#host@{now.isoformat()}", HOST_ALLOCATED,
                f"{'Found' if found else 'Allocated'} host {host} ({box.type} in {box.zone}) for {st.get('by')}.",
                {"host": host, "type": box.type, "zone": box.zone, "by": st.get("by"), "cost": cfg.cost}, ledger)
        notes.append(f"`up`: {'found' if found else 'allocated'} host {host} ({box.type} in {box.zone}) for "
                     f"{st.get('by')}. It is released at {clock(release_at(row), box.tz)}, the end of its "
                     f"{WINDOW.total_seconds() / 3600:g} hours or of the hours asked, and costs until then.")
    end = release_at(row)
    again, st["again"] = st.get("again"), None
    if end is not None and not row.data.get("releasing"):
        row.data["release_at"] = end.isoformat()
        if again == "up":
            notes.append(f"`up`: the Mac is up already, for {st.get('by')}, until {clock(end, box.tz)}. Nothing "
                         "more is allocated.")
        elif again == "down" and end > now:
            ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=f"{row.id}#scheduled@{now.isoformat()}", verdict="record",
                                     rule=HOST_SCHEDULED, reason=f"Release scheduled for {end.isoformat()}.",
                                     data={"host": row.data["host"], "release_at": end.isoformat()}))
            notes.append(f"`down`: the host's {WINDOW.total_seconds() / 3600:g} hours run to {clock(end, box.tz)}. "
                         "The Mac stays until then; then it is removed and the host released. `up` before then keeps "
                         "it.")
    if end is not None and now >= end:
        return notes + _release(box, row, ledger, cloud, cfg, now)
    if row.data.get("host") and not row.data.get("id"):
        notes += _start(box, row, mine, ledger, cloud, cfg, now)
    if row.data.get("id") and not row.data.get("address"):
        seen = cloud.machine(row.data["id"]) if callable(getattr(cloud, "machine", None)) else None
        if seen is None and callable(getattr(cloud, "machine", None)):
            row.data.update(id=None, name=None)  # gone from the cloud: a later pass starts another on the host
        elif seen and seen.get("address"):
            row.data["address"] = seen["address"]
            notes.append(f"The Mac {row.data['name']} answers at {seen['address']}.")
    if end is not None and end - WARN <= now and st.get("warned") != end.isoformat():
        st["warned"] = end.isoformat()
        notes.append(f"The host is released at {clock(end, box.tz)}, within the hour, and the Mac with it. "
                     "`up <hours>` keeps it longer.")
    return notes


def _start(box: Box, row: Row, mine: dict, ledger: Ledger, cloud, cfg: core_boxes.Settings,
           now: datetime) -> list[str]:
    """Start the machine on the host from the image, or take the one a pass started before it could record it."""
    name = minter.box_name(row.id)
    found = cloud.boxes(mine)
    try:
        made = found[0]["id"] if found else cloud.run_on_host(
            row.data["host"], name, row.data.get("image") or box.image, box.type, box.zone,
            {**mine, COST: cfg.cost, KEEP: "true", UNTIL: stamp(release_at(row) or now + WINDOW)})
    except NotReady:
        return []                           # the host takes no machine yet: a later pass asks again
    row.data.update(id=made, name=name)
    _record(row, RUNNING, now, f"{row.id}#started@{now.isoformat()}", HOST_STARTED,
            f"Started the Mac {name} ({made}) on host {row.data['host']}.",
            {"host": row.data["host"], "machine": made}, ledger)
    return [f"The Mac {name} ({made}) starts on it now, from {box.image}; its address follows once the cloud gives it."]


def _release(box: Box, row: Row, ledger: Ledger, cloud, cfg: core_boxes.Settings, now: datetime) -> list[str]:
    """Remove the machine and release the host; a host the cloud does not release yet is asked again on a later
    pass."""
    host, name = row.data["host"], row.data.get("name")
    first = not row.data.get("releasing")
    if row.data.get("id"):
        cloud.delete(row.data["id"])
    row.data.update(id=None, address=None, releasing=True)
    try:
        cloud.release_host(host)
    except NotReady as e:
        return [f"The Mac {name} is removed. Host {host} is released once the cloud lets it go ({e})."] if first \
            else []
    allocated = datetime.fromisoformat(row.data["allocated"])
    hours = round((now - allocated).total_seconds() / 3600, 2)
    for k in ("host", "allocated", "image", "name", "releasing", "release_at"):
        row.data.pop(k, None)
    row.data["window"] = {"since": row.data["window"]["since"], "seen": row.data["window"].get("seen", [])}
    _record(row, PLANNED, now, f"{row.id}#released@{now.isoformat()}", HOST_RELEASED,
            f"Released host {host} after {hours:g} hours.",
            {"host": host, "allocated": allocated.isoformat(), "hours": hours, "cost": cfg.cost}, ledger)
    removed = f", and removed the Mac {name}" if name and first else ""    # else said when it was removed
    return [f"Released host {host} after {hours:g} hours{removed}. `up` allocates a new one."]


def _record(row: Row, to: str, at: datetime, event: str, rule: str, reason: str, data: dict, ledger: Ledger) -> None:
    before = row.state
    row.state, row.updated = to, max(row.updated, at)
    ledger.put(row)
    ledger.record(Transition(row.id, at, to, BOT.id, BOT.type, from_state=before, event=event, verdict="record",
                             rule=rule, reason=reason, data=data))


def startup(box: Box) -> str:
    """The box's startup script: Docker and Compose, as a test box has, and the person's key for root."""
    if not box.key:
        return core_boxes.STARTUP
    return (core_boxes.STARTUP + "# The person's own key, so they reach their box.\n"
            'K="${MANDATELY_HOME:-/root}/.ssh/authorized_keys"\n'
            f"grep -qxF {shlex.quote(box.key)} \"$K\" 2>/dev/null || echo {shlex.quote(box.key)} >> \"$K\"\n")


def _make(box: Box, row: Row, st: dict, ledger: Ledger, cloud, cfg: core_boxes.Settings, now: datetime,
          res: minter.BoxResult) -> str:
    """Make the box, or take the one a pass made before it could record it, and start that one if it is stopped."""
    name, mine = minter.box_name(row.id), minter.labels(ledger, row.id)
    found = cloud.boxes(mine)
    if found:
        made, how = found[0]["id"], "Found"
        cloud.start(made)
    else:
        until = datetime.fromisoformat(st["up_until"]) if st.get("up_until") else next_stop(box, now)
        made = cloud.create(name, startup(box), {**mine, COST: cfg.cost, KEEP: "true", UNTIL: stamp(until)})
        how = "Made"
        res.created += 1
    row.data.update(id=made, name=name, created=now.isoformat())
    minter._move(row, RUNNING, now, f"{row.id}#up@{now.isoformat()}", f"{how} box {name} ({made}) for "
                                                                         f"{box.person}.", ledger)
    return f"{how} box {name} ({made}). It boots now, in a few minutes."
