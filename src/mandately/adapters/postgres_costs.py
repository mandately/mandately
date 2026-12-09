# SPDX-License-Identifier: Apache-2.0
"""What your own database says things cost: a query of your rules, run on each Postgres database you name, gives an
estimate per key and UTC day, never a bill (STK-3601). The first use is a product's log of its AI calls, each stored
with the price the product gave it, read from the product's database and from the dev stack's.

Connection (`.mandately/connections.yml`, section `spend`, kind `postgres_costs`; these keys):
    databases   each database by a name of your own and the variable on the machine that holds its address, a
                postgresql:// URL: DATABASE_URL, or a name that starts DATABASE_URL_, such as
                {product: DATABASE_URL_ANALYTICS, dev: DATABASE_URL_DEV}
    query       one SELECT, run on each database with %(since)s and %(until)s, the start and the end of the read
                (timestamps, UTC). It gives a row per key and UTC day: `day` (a date, or text as 2026-11-14), `key`
                (text) and `cost` (a number, or NULL when nothing priced it: that row is left out), and any other
                column as a measure beside the cost, a number, such as `calls`
    leave_out   optional: the keys never estimated, as patterns (`*` any text), such as [own-model:*] for a model of
                your own that costs nothing by design
    currency    optional: the currency `cost` is in, such as EUR; USD unless you say
Each row is an estimate of the key `<database>:<key>` for its day: no budget counts it, and it is never spend
(core.spend `estimate`). The addresses stay on the machine, never in the repository. Give a login that may only read:
the query runs in a read-only transaction that stops after STATEMENT_TIMEOUT, so it can change nothing, and a query
of more than one statement is refused.

What it reads:
    usage       the query on each database, for the UTC days that start inside [since, until), today's so far: one
                estimate per database, key and day. The next read of a day gives its amount again, never a second one
    set_limit   none: an estimate has no limit (`limits = False`)

Mined from the control plane's cost watch (its `tools/cost_watch.py` at its retirement: `read_llm_product` :1382 on
the analytics copy, `read_llm_dev` :1387 on the dev stack's Postgres read-only, `llm_sql` :555 the query, `llm_days`
:601 the sum per provider and day that leaves out a NULL cost, and `NO_COST_PROVIDERS` :598). The control plane's
query and its left-out provider were code; here they are your rules. Its "calls with no cost" count was a report line,
not a fact: a query that wants it gives it as a measure.
"""
from __future__ import annotations

import fnmatch
import os
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable, Mapping, Sequence

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import NotConnected
from mandately.adapters import needs

ADAPTER = "PostgresCostsSpend"
SETTINGS = ("databases", "query", "leave_out", "currency")     # connections.yml's keys for the source; never an address
NEEDS = (needs.Variable("DATABASE_URL", setting="databases", prefix="DATABASE_URL_"),)     # adapters/needs.py
VARIABLE = re.compile(r"^DATABASE_URL(_[A-Z0-9_]+)?$")     # only these variables give a database's address
SCHEME = re.compile(r"^postgres(ql)?://")
STATEMENT_TIMEOUT = "60s"       # the control plane's read_llm_dev: `statement_timeout=60s`
COLUMNS = ("day", "key", "cost")


def _connect(dsn: str):
    from mandately.adapters.postgres import _connect as connect    # psycopg, imported only when a database is read
    return connect(dsn)


def _day(value: object) -> datetime:
    if isinstance(value, datetime):
        value = value.astimezone(timezone.utc).date() if value.tzinfo else value.date()
    if not isinstance(value, date):
        value = date.fromisoformat(str(value)[:10])
    return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    return float(str(value))


class PostgresCostsSpend:
    name = "postgres-costs"
    estimates = True                            # what the team's own database says, never a bill a budget counts
    limits = False                              # no limit to set
    period = "day"                              # an estimate per UTC day
    budgets: Mapping[str, str] = {}

    def __init__(self, databases: Mapping[str, str] | None = None, query: str | None = None,
                 leave_out: Sequence[str] | None = None, currency: str = "USD", env: Mapping[str, str] | None = None,
                 connect: Callable | None = None, clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(databases, Mapping) or not databases or not all(
                isinstance(n, str) and n and ":" not in n and isinstance(v, str) and VARIABLE.match(v)
                for n, v in databases.items()):
            raise NotConnected("postgres_costs: `databases` maps each database, by a name of your own, to the "
                               "variable that holds its address, DATABASE_URL or a name that starts DATABASE_URL_, "
                               "like {product: DATABASE_URL_PRODUCT}")
        if not isinstance(query, str) or not re.match(r"^\s*(select|with)\b", query, re.I) \
                or "%(since)s" not in query or "%(until)s" not in query:
            raise NotConnected("postgres_costs: `query` is one SELECT that reads %(since)s and %(until)s and gives "
                               "`day`, `key` and `cost` for each key and UTC day")
        if leave_out is not None and (not isinstance(leave_out, (list, tuple))
                                      or not all(isinstance(g, str) and g for g in leave_out)):
            raise NotConnected("postgres_costs: `leave_out` lists the keys never estimated, like [own-model:*]")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise NotConnected(f"postgres_costs: `currency` is a code such as USD or EUR, not {currency!r}")
        self.dsns = {}
        for db, var in sorted(databases.items()):
            dsn = env.get(var)
            if not dsn:
                raise NotConnected(f"postgres_costs: no address for {db}. Set {var}, a postgresql:// URL of a login "
                                   "that may only read")
            if not SCHEME.match(dsn):
                raise NotConnected(f"postgres_costs: {var} is not a postgresql:// URL")
            self.dsns[db] = dsn
        self.query, self.leave_out, self.currency = query, list(leave_out or []), currency
        self.connect = connect or _connect
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """Each database's estimate per key and UTC day that starts inside [since, until), up to now."""
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        lo, hi = days[0][0], days[-1][1]
        ends = dict(days)
        sums: dict[tuple[str, datetime], tuple[float, dict[str, float]]] = {}
        for db, dsn in self.dsns.items():
            for row in self._rows(db, dsn, lo, hi):
                key, cost = str(row["key"] if row["key"] is not None else "?"), _number(row["cost"])
                day = _day(row["day"])
                if cost is None or day not in ends or any(fnmatch.fnmatchcase(key, g) for g in self.leave_out):
                    continue                    # never priced, outside the read, or left out by the rules
                was, parts = sums.get((f"{db}:{key}", day), (0.0, {}))
                for name, value in row.items():
                    try:
                        n = None if name in COLUMNS else _number(value)
                    except ValueError:
                        raise RuntimeError(f"postgres_costs: the query on {db} gives `{name}`, which is not a number: "
                                           "each column beside `day`, `key` and `cost` is a measure") from None
                    if n is not None:
                        parts[name] = parts.get(name, 0.0) + n
                sums[(f"{db}:{key}", day)] = (was + cost, parts)
        return sorted((Bill(key=k, since=d, until=ends[d], cost=round(c, 6), currency=self.currency,
                            parts={n: round(v, 6) for n, v in parts.items()} or None)
                       for (k, d), (c, parts) in sums.items()), key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("postgres_costs: an estimate has no limit")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _rows(self, db: str, dsn: str, since: datetime, until: datetime) -> list[dict]:
        """The query's rows on one database, in a read-only transaction: one statement, its parameters bound."""
        try:
            with self.connect(dsn) as conn, conn.transaction():
                conn.execute("SET TRANSACTION READ ONLY")
                conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
                cur = conn.execute(self.query, {"since": since, "until": until})
                names = [c.name for c in cur.description or []]
                got = [dict(zip(names, r)) for r in cur.fetchall()]
        except ImportError:
            raise
        except Exception as err:  # noqa: BLE001 - said with the database's name, never its address
            raise RuntimeError(f"postgres_costs: the query on {db} failed: {type(err).__name__}: "
                               f"{str(err).splitlines()[0][:200] if str(err) else ''}") from None
        missing = [c for c in COLUMNS if c not in names]
        if missing:
            raise RuntimeError(f"postgres_costs: the query on {db} gives no `{missing[0]}` column. Give `day`, `key` "
                               "and `cost`")
        return got


__all__ = ["ADAPTER", "NEEDS", "SETTINGS", "PostgresCostsSpend"]
