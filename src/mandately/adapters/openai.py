# SPDX-License-Identifier: Apache-2.0
"""OpenAI's bill: what each API key of the organization cost each UTC day, from the organization costs API, split by
each key's tokens (STK-3598).

Connection (`.mandately/connections.yml`, section `spend`, kind `openai`; these keys):
    budgets     each budget and the name of the OpenAI API key whose cost it counts, such as {agents:
                mandately-agents}; `unsplit` is the cost no key's tokens explain, `no key` the tokens of calls made with
                no key (the Playground). A budget not in prices.yml `caps` is read and recorded, counted by no cap
The token is OPENAI_ADMIN_KEY, an Admin API key (sk-admin-..., which reads the organization's costs and usage and calls
no model), on the machine and never in the repository, sent only to https://api.openai.com.

What it reads:
    usage       GET /v1/organization/costs, daily buckets by line item (`group_by=line_item`), page by page: each
                line's cost on each day, in dollars (`amount.value`). A line names its model and the kind of token it
                bills ("gpt-5.4-mini-2026-03-17, output"). GET /v1/organization/usage/completions, daily buckets by key
                and model: each key's tokens. Each day's lines are shared out among the keys by that day's tokens of
                the line's model, of the line's own kind where it names one, else of every kind; the bill's own
                prices are kept, so the shares add up to the day's bill. A line no key's tokens explain (another
                endpoint, a tool's fee) bills `unsplit`. The keys are named from GET /v1/organization/projects
                (archived ones too) and each project's GET .../api_keys, so a key that cost nothing bills 0
    set_limit   none: a project's budget is set in the OpenAI dashboard, and the Admin API cannot change it
                (`limits = False`). A budget past its cap shows on `mand health` and asks the owner

Mined from the control plane's cost watch (its `tools/cost_watch.py` at its retirement: `read_openai_bill` :1464,
`openai_items` :639, `_buckets` :1419, `daily_bill` :1459, `read_openai_keys` :1447, `openai_usage` :661,
`split_by_key` :687, `_logged` :784, and `with_keys` :720 with its facts' `bill_key_usd{openai:<key>}` and
`openai:unsplit`): the same two reports, their pages, and the split by day. Two differences. A failed read of the keys
fails the whole read here, where the control plane kept the whole account's bill (`keys_error`): a spend read that
fails is tried again the next day and never written in part, so no day bills `unsplit` what belongs to a key. And two
keys of one name are told apart by the end of their id (`name#<last 8>`), as the Anthropic connection tells its
workspaces apart, where the control plane added them together; a budget that names such a name is refused until each
has a name of its own.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, Transport
from mandately.adapters.usage import Source, words
from mandately.adapters import needs

ADAPTER = "OpenAISpend"
SETTINGS = ("budgets",)                         # connections.yml's keys for the source; never a key
NEEDS = (needs.Variable("OPENAI_ADMIN_KEY"),)   # adapters/needs.py
API = "https://api.openai.com/v1/organization"
UNSPLIT = "unsplit"                             # the cost no key's tokens explain
NO_KEY = "no key"                               # tokens with no api_key_id: the Playground and the dashboard
# The kind of token a cost line bills -> the usage field that counts it. A line ends in the kind
# ("gpt-5.4-mini-2026-03-17, input"); the usage counts cached input inside input_tokens, so "input" is the rest.
KINDS = {"input": "uncached", "cached input": "input_cached_tokens", "output": "output_tokens"}
DATED = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8})")      # a dated version's suffix: -2026-03-17, -20250929


def _day(ts) -> str:
    return f"{datetime.fromtimestamp(int(ts), timezone.utc):%Y-%m-%d}"


def _same_model(billed: str, used: str) -> bool:
    """Is a billed model the model the usage names, or a dated version of it either way (gpt-5.4-mini-2026-03-17 and
    gpt-5.4-mini)? Only a date counts as the suffix: gpt-5.4-mini is not gpt-5.4."""
    def dated(a: str, b: str) -> bool:
        return a == b or (a.startswith(b) and DATED.fullmatch(a[len(b):]) is not None)
    return dated(billed, used) or dated(used, billed)


def items(buckets: list[dict]) -> list[tuple[str, str | None, str | None, float, str]]:
    """The costs API's daily buckets -> [(day, model or None, kind or None, amount, currency)]: kind is the usage field
    the line bills (KINDS), None for a line that names no kind of token."""
    out = []
    for b in buckets:
        for r in b.get("results") or []:
            model, _, kind = str(r.get("line_item") or "").partition(",")
            amount = r.get("amount") or {}
            out.append((_day(b["start_time"]), model.strip() or None, KINDS.get(kind.strip().lower()),
                        float(amount.get("value") or 0), str(amount.get("currency") or "usd").upper()))
    return out


def tokens(buckets: list[dict]) -> list[tuple[str, str | None, str | None, dict[str, int]]]:
    """The completions usage API's daily buckets -> [(day, api_key_id, model, {kind: tokens})], the kinds KINDS
    names."""
    out = []
    for b in buckets:
        for r in b.get("results") or []:
            inp, cached = r.get("input_tokens") or 0, r.get("input_cached_tokens") or 0
            out.append((_day(b["start_time"]), r.get("api_key_id"), r.get("model"),
                        {"uncached": max(inp - cached, 0), "input_cached_tokens": cached,
                         "output_tokens": r.get("output_tokens") or 0}))
    return out


def split(lines: list[tuple], usage: list[tuple], names: Mapping[str, str]) -> dict[str, dict[str, float]]:
    """Each day's cost lines shared out by key: {day: {key's name: amount}}. A line goes to the keys in proportion to
    their tokens of its model that day, of its own kind when it names one (else all kinds); a line no key's tokens
    explain goes to UNSPLIT. A key with no name read is named by its id; tokens with no key, NO_KEY."""
    tok: dict[str, dict[str, dict[str | None, dict[str, int]]]] = {}
    for on, key, model, kinds in usage:
        per = tok.setdefault(on, {}).setdefault(model or "?", {}).setdefault(key, {})
        for k, n in kinds.items():
            per[k] = per.get(k, 0) + n
    out: dict[str, dict[str, float]] = {}
    for on, model, kind, usd, _ in lines:
        by_key: dict[str | None, dict[str, int]] = {}
        for used, keys in (tok.get(on) or {}).items():
            if model and _same_model(model, used):
                for key, ks in keys.items():
                    acc = by_key.setdefault(key, {})
                    for k, n in ks.items():
                        acc[k] = acc.get(k, 0) + n
        weights = {key: ks.get(kind, 0) for key, ks in by_key.items()} if kind else {}
        if not sum(weights.values()):
            weights = {key: sum(ks.values()) for key, ks in by_key.items()}
        total, day = sum(weights.values()), out.setdefault(on, {})
        if not total:
            day[UNSPLIT] = day.get(UNSPLIT, 0.0) + usd
            continue
        for key, w in weights.items():
            if w:
                word = NO_KEY if key is None else names.get(key) or key
                day[word] = day.get(word, 0.0) + usd * w / total
    return out


class OpenAISpend(Source):
    name = kind = "openai"
    thing = "API key"
    limits = False                              # the Admin API sets no spend limit
    no_limit = "the Admin API cannot set a project's budget. Set it in the OpenAI dashboard"
    period = "day"                              # a bill per UTC day: the costs API's daily buckets

    def __init__(self, budgets: Mapping[str, str] | None = None, token: str | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = self._source(budgets, env, clock, "the name of its API key, like {agents: mandately-agents}")
        token = self._key(token, env, ("OPENAI_ADMIN_KEY",), "no key. Set OPENAI_ADMIN_KEY, an Admin API key, which "
                          "may read your organization's costs and usage")
        self.http = Client(API, {"Authorization": f"Bearer {token}"}, transport)

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        window = {"start_time": int(days[0][0].timestamp()),
                  "end_time": int((days[-1][0] + timedelta(days=1)).timestamp()), "bucket_width": "1d"}
        lines = items(self._read("/costs", {**window, "limit": 180, "group_by": "line_item"}, "the costs API"))
        used = tokens(self._read("/usage/completions?group_by=api_key_id&group_by=model", {**window, "limit": 31},
                                 "the usage API"))
        names = self._names(self._keys())
        self._one_each(set(names.values()))
        currencies = {c for *_, c in lines}
        if len(currencies) > 1:
            raise RuntimeError(f"openai: the costs API answered in {', '.join(sorted(currencies))}: one currency only")
        unit = currencies.pop() if currencies else "USD"
        shares = split(lines, used, names)
        out = []
        for lo, hi in days:
            cost = {**dict.fromkeys([*names.values(), UNSPLIT, NO_KEY], 0.0), **shares.get(f"{lo:%Y-%m-%d}", {})}
            out += [Bill(key=word, since=lo, until=hi, cost=round(max(c, 0.0), 6), currency=unit)
                    for word, c in cost.items()]
        return sorted(out, key=lambda b: (b.since, b.key))

    # --- the parts -----------------------------------------------------------------------------------------------
    def _listed(self, path: str, params: dict, what: str) -> list[dict]:
        """Every object of a paged list (`has_more`, `last_id` passed back as `after`)."""
        return self._read(path, params, what, "last_id", "after", lambda o: o.get("id"))

    def _keys(self) -> list[dict]:
        """Every API key of every project, archived projects too."""
        out: dict[str, dict] = {}
        for project in self._listed("/projects", {"limit": 100, "include_archived": "true"}, "the project list"):
            out.update((k["id"], k) for k in self._listed(f"/projects/{project['id']}/api_keys", {"limit": 100},
                                                          "the key list"))
        return list(out.values())

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, str]:
        """Each key's word by its id: its name, or `name#<id end>` when two share it; its id when it has none."""
        return {k["id"]: word for word, k in words(keys, lambda k: str(k["id"])[-8:], bare=lambda k: k["id"])}
