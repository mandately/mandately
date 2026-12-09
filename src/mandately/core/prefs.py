# SPDX-License-Identifier: BUSL-1.1
"""A person's own settings (UI20, UI30; STK-3904): what Settings > You keeps for each signed-in person, on the stack.

One row per person in the `prefs` table, beside the ledger in its database and outside its chain: no row, transition or
meta entry is written, so `evidence.chain.verify`, the reports and the signed export never see it. The table is the
step to schema 5 (core.migrations), in `ledger.SCHEMA` and the Postgres `SCHEMA` for a new ledger. A person is keyed by
the email Multica names them by at sign-in (cli/signin.py), lower-cased; a person with no row reads the defaults.

What a row holds:
- `theme`: light, dark or system, which the page applies on load in any browser the person signs in from;
- `asks_only`: notices for asks only, on or off;
- `quiet_from`, `quiet_until`: quiet hours of their own, `HH:MM` in the team's time zone (people.yml `timezone`), both
  or neither.

Their quiet hours hold the team-chat asks that wait for them (STK-3956): core.notify reads them each pass
(`quiet_hours`), and an ask whose person (core.asks, its row's `to`) is inside their hours waits, as the team's own
quiet hours (connections.yml `notify.quiet`) hold every notice, and is pushed on the first pass after they end if it
is still open. Every other notice goes to the team's chat as before. `asks_only` is kept and shown, and holds nothing
back: Mandately has no route to one person yet, which it would filter.

Erasure: retention (core.retention) removes a ledger row past its kind's period, never a person, so no erasure names
a person whose row could go with it.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

TABLE = "prefs"
THEMES = ("system", "light", "dark")
CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
COLUMNS = "theme, asks_only, quiet_from, quiet_until, updated"


@dataclass(frozen=True)
class Prefs:
    theme: str = "system"
    asks_only: bool = False
    quiet_from: str | None = None
    quiet_until: str | None = None
    updated: str | None = None          # when the person last changed one; None: never, the defaults

    def json(self) -> dict:
        return asdict(self)


def person_key(email: str) -> str:
    """The person a row is for: their Multica email as sign-in names them, lower-cased."""
    key = (email or "").strip().lower()
    if not key:
        raise ValueError("A person's own settings need the email they signed in with.")
    return key


def _ph(led) -> str:
    return getattr(led, "PLACEHOLDER", "?")


def get(led, email: str) -> Prefs:
    """The person's own settings, the defaults where they set none. Raises what the database raises when it does not
    answer: the caller says the store is unreachable."""
    r = led.db.execute(f"SELECT {COLUMNS} FROM {TABLE} WHERE person = {_ph(led)}", (person_key(email),)).fetchone()
    if r is None:
        return Prefs()
    return Prefs(theme=r[0], asks_only=bool(r[1]), quiet_from=r[2], quiet_until=r[3], updated=r[4])


def quiet_hours(led) -> dict[str, tuple[str, str]]:
    """Each person's own quiet hours, {their key: (from, until)}, for those who set them: what core.notify holds the
    asks that wait for them by. Raises what the database raises when it does not answer: the caller pushes as without
    them, and says so."""
    rows = led.db.execute(f"SELECT person, quiet_from, quiet_until FROM {TABLE} "
                          "WHERE quiet_from IS NOT NULL AND quiet_until IS NOT NULL").fetchall()
    return {r[0]: (r[1], r[2]) for r in rows if CLOCK.fullmatch(r[1] or "") and CLOCK.fullmatch(r[2] or "")}


def checked(change: dict, now: Prefs) -> Prefs:
    """`now` with `change` applied, after checking each value; ValueError says what is wrong in the page's words.
    `quiet` is {from, until}, both `HH:MM` or both empty."""
    if not isinstance(change, dict) or not change:
        raise ValueError("Send the setting you change.")
    unknown = set(change) - {"theme", "asks_only", "quiet"}
    if unknown:
        raise ValueError(f"{sorted(unknown)[0]} is no setting of your own: theme, asks only or quiet hours.")
    out = now
    if "theme" in change:
        if change["theme"] not in THEMES:
            raise ValueError("A theme is light, dark or as your system.")
        out = Prefs(**{**out.json(), "theme": change["theme"]})
    if "asks_only" in change:
        if not isinstance(change["asks_only"], bool):
            raise ValueError("Asks only is on or off.")
        out = Prefs(**{**out.json(), "asks_only": change["asks_only"]})
    if "quiet" in change:
        q = change["quiet"]
        if not isinstance(q, dict) or set(q) != {"from", "until"}:
            raise ValueError("Quiet hours have a start and an end.")
        start, end = (q["from"] or None), (q["until"] or None)
        if (start is None) != (end is None):
            raise ValueError("Give your quiet hours a start and an end, or clear both.")
        for v in (start, end):
            if v is not None and not (isinstance(v, str) and CLOCK.fullmatch(v)):
                raise ValueError("A quiet hour is a time of day, such as 22:00.")
        if start is not None and start == end:
            raise ValueError("Your quiet hours start and end at the same time: give them a length, or clear both.")
        out = Prefs(**{**out.json(), "quiet_from": start, "quiet_until": end})
    return out


def put(led, email: str, change: dict, at: datetime | None = None) -> Prefs:
    """Change the person's own settings by `change` (`checked`) and return them as kept. Only their own row is read or
    written."""
    key, ph = person_key(email), _ph(led)
    new = checked(change, get(led, key))
    stamp = (at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    led.db.execute(f"INSERT INTO {TABLE} (person, {COLUMNS}) VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}) "
                   "ON CONFLICT (person) DO UPDATE SET theme = excluded.theme, asks_only = excluded.asks_only, "
                   "quiet_from = excluded.quiet_from, quiet_until = excluded.quiet_until, updated = excluded.updated",
                   (key, new.theme, int(new.asks_only), new.quiet_from, new.quiet_until, stamp))
    led.db.commit()
    return Prefs(**{**new.json(), "updated": stamp})
