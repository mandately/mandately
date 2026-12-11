# SPDX-License-Identifier: Apache-2.0
"""What the usage and cost connections (the spend sources, base.Spend) share, written once (STK-5435): `budgets`
checked, the key read beside the server it was issued for, the clock, the words a bill names a key by, a budget that
names a word two keys share refused, a limit asked of a key, the UTC months and the paged reads. Each source is a
`Source` and says what differs: its kind, what `budgets` names and the words of its own mistakes.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Callable, Collection, Iterable, Iterator, Mapping

from mandately.adapters.base import refuse
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, origin

MAX_PAGES = 100


def number(v: object) -> float | None:
    """A provider's amount as a float; None for none (or a bool, which is no amount)."""
    return None if v is None or isinstance(v, bool) else float(v)


def month_start(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month(at: datetime) -> tuple[datetime, datetime]:
    """The UTC month `at` falls in: [its first moment, the next month's)."""
    first = month_start(at)
    return first, month_start(first + timedelta(days=32))


def months(since: datetime, until: datetime, whole: bool = False) -> list[tuple[datetime, datetime]]:
    """[since, until) cut at each UTC month's start; with `whole`, only the months that start inside it, each as [its
    first moment, its end or `until`)."""
    first = month_start(since) if whole else since
    if first < since:
        first = month_start(first + timedelta(days=32))
    out = []
    while first < until:
        nxt = month_start(first + timedelta(days=32))
        out.append((first, min(nxt, until)))
        first = nxt
    return out


def words(items: Iterable[dict], tail: Callable[[dict], object],
          name: Callable[[dict], str] = lambda i: str(i.get("name") or ""),
          bare: Callable[[dict], str] | None = None) -> list[tuple[str, dict]]:
    """Each item with the word a bill names it by: its name, or `name#<tail>` when two share it or it has none
    (`bare`'s word for one with none, where given)."""
    items = list(items)
    count = Counter(name(i) for i in items)
    return [(bare(i) if bare and not n else n if n and count[n] == 1 else f"{n}#{tail(i)}", i)
            for i in items for n in (name(i),)]


class Source:
    """A spend source's shared parts. `kind` opens each mistake (its kind in connections.yml), `unit` is what
    `budgets` names and `thing` the provider's word for it."""
    name = ""
    kind = ""
    unit = "key"
    thing = "key"
    no_limit = ""                   # where `limits = False`: why the provider holds no limit Mandately may set
    most_pages = MAX_PAGES
    _token: tuple[str, float] | None = None     # a signed-in source's (access token, when it expires, epoch seconds)
    transport: Transport

    def _source(self, budgets: Mapping[str, str] | None, env: Mapping[str, str] | None,
                clock: Callable[[], datetime] | None, maps: str, ok: Callable[[str], object] = bool,
                fold: Callable[[str], str] = str, writes: object = False) -> Mapping[str, str]:
        """Sets `budgets`, `writes` and `clock` as every source keeps them and gives the environment it reads.
        NotConnected when `budgets` does not map each budget to a key `ok` takes (`maps` says what) or names one key
        (as `fold` gives it) for two budgets, or `writes` is not true or false."""
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k and ok(k)
                                                       for b, k in budgets.items()):
            raise NotConnected(f"{self.kind}: `budgets` maps each budget to {maps}")
        if len({fold(k) for k in budgets.values()}) != len(budgets):
            a = "an" if self.unit[0] in "aeiou" else "a"
            raise NotConnected(f"{self.kind}: `budgets` names one {self.unit} for two budgets. Give each budget {a} "
                               f"{self.unit} of its own, so each bill counts once")
        if not isinstance(writes, bool):
            raise NotConnected(f"{self.kind}: `writes` is true or false")
        self.budgets, self.writes = dict(budgets), writes
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        return os.environ if env is None else env

    def _key(self, given: str | None, env: Mapping[str, str], names: Iterable[str], says: str) -> str:
        """The key given, else the first of `names` the environment holds; NotConnected `says` without one."""
        key = given if given is not None else next((env[n] for n in names if env.get(n)), None)
        if not key:
            raise NotConnected(f"{self.kind}: {says}")
        return key

    def _hosted(self, url: str | None, home: str | None, token: str | None, env: Mapping[str, str], key: str, at: str,
                brand: str, says: str, transport: Transport | None,
                auth: Callable[[str], dict] = lambda t: {"Authorization": f"Bearer {t}"},
                server: str = "server") -> None:
        """`self.http` to `home`, the server the key (given, else the variable `key`) was issued for, which `auth`'s
        header carries; NotConnected `says` without key or server, and when connections.yml's `url` names another
        server: a key goes only to its own (the variable `at` beside `key`)."""
        token = token if token is not None else env.get(key)
        if not token or not home:
            raise NotConnected(f"{self.kind}: {says}")
        if url and origin(url) != origin(home):
            raise NotConnected(f"{self.kind}: connections.yml names {origin(url)}, but your {brand} key is for "
                               f"{origin(home)}. A key goes only to the {server} it was issued for: set {at} with "
                               f"{key} on this machine")
        self.http = Client(home.rstrip("/"), auth(token), transport)

    def _one_each(self, words: Collection[str], shared: Callable[[str], bool] | None = None) -> None:
        """ValueError for a budget that names a word two keys share (`shared`, else a word that is no key's own but
        starts `<it>#`): which of them it counts is not known."""
        for budget, key in self.budgets.items():
            if key not in words and (shared(key) if shared else any(w.startswith(f"{key}#") for w in words)):
                raise ValueError(f"{self.kind}: more than one {self.thing} is called {key}, which the {budget} budget "
                                 f"names. Give each {self.unit} a name of its own")

    def _limit_key(self, key: str, asked: float, says: str, least: float = 0) -> dict:
        """The key a limit is set on, by its word, once writes are on (base.refuse) and the amount is one: ValueError
        `says` for an amount under `least`, or for a key the provider does not have, before any write."""
        refuse(self, "spend")
        if isinstance(asked, bool) or not isinstance(asked, (int, float)) or asked < least:
            raise ValueError(f"{self.kind}: {says}, not {asked!r}")
        k = self._names(self._keys()).get(key)
        if k is None:
            raise ValueError(f"{self.kind}: no {self.thing} called {key}, or more than one")
        return k

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError(f"{self.kind}: {self.no_limit}")

    # --- paged reads ---------------------------------------------------------------------------------------------
    def _pages(self, what: str) -> Iterator[int]:
        """0, 1, 2 and on, the pages of a read, which returns at its last page; RuntimeError past `most_pages`."""
        yield from range(self.most_pages)
        raise RuntimeError(f"{self.kind}: {what} ran past {self.most_pages} pages")

    def _every(self, what: str, key: str, ask: Callable[[int, Mapping[str, dict]], tuple[list, bool]]) -> list[dict]:
        """Every item of a paged list, once each by its `key`: `ask(n, held)` reads page n beside the items held so far
        and gives its items and whether it was the last."""
        held: dict[str, dict] = {}
        for n in self._pages(what):
            items, last = ask(n, held)
            held.update((str(i[key]), i) for i in items if isinstance(i, dict) and i.get(key))
            if last:
                return list(held.values())

    def _read(self, path: str, params: dict, what: str, cursor: str = "next_page", into: str = "page",
              keep: Callable[[dict], object] = lambda o: True) -> list[dict]:
        """Every object `keep` takes of a paged answer (`data`, `has_more`), the answer's `cursor` passed back as
        `into`: the Anthropic and OpenAI Admin APIs' reports and lists."""
        out: list[dict] = []
        for _ in self._pages(what):
            body = self.http.get(path, params) or {}
            out += [o for o in body.get("data") or [] if isinstance(o, dict) and keep(o)]
            if not body.get("has_more"):
                return out
            if not body.get(cursor):
                raise RuntimeError(f"{self.kind}: {what} said it has more, with no {cursor.replace('_', ' ')}")
            params = {**params, into: body[cursor]}

    # --- a token from a sign-in ----------------------------------------------------------------------------------
    def _signed_in(self, url: str, form: Callable[[float], Mapping[str, str]]) -> str:
        """An access token from the sign-in at `url` with `form` (of the time now), kept in `_token` until a minute
        before it ends: Azure's service principal and Google's service account."""
        now = time.time()
        if self._token is not None and self._token[1] - 60 > now:
            return self._token[0]
        status, _, raw = self.transport("POST", url, {"Content-Type": "application/x-www-form-urlencoded",
                                                      "Accept": "application/json", "User-Agent": "mandately"},
                                        urllib.parse.urlencode(form(now)).encode())
        if not 200 <= status < 300:
            raise HttpError("POST", url, status, b"")     # the answer may echo the request: never in a message
        got = json.loads(raw)
        self._token = (str(got["access_token"]), now + float(got.get("expires_in") or 3600))
        return self._token[0]
