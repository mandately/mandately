"""OpenAI's bill as a spend connection (STK-3598): each API key's cost each UTC day, the organization costs API split by
each key's tokens, against its routes in memory. The response shapes follow OpenAI's API reference and the control
plane's fixtures (its tools/tests/test_cost_watch.py `_oa`, `_oa_use`: /organization/costs, /usage/completions,
/projects and their /api_keys); the contents are made up, and no test calls OpenAI."""
from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters import openai
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import NotConnected
from mandately.core import spend
from mandately.core.ledger import SQLiteLedger

from test_spend import NOV, day, pol  # noqa: F401 - pol is a fixture
from test_spend_gateways import OCT, SECRET, Fake, months

ORG = "/v1/organization"
MINI = "gpt-5.4-mini-2026-03-17"


def _t(on: str) -> int:
    return int(datetime.fromisoformat(on).replace(tzinfo=timezone.utc).timestamp())


class FakeOpenAI(Fake):
    """The Admin API's projects and their keys (pages of 1), its costs by line item and its completions usage by key
    and model (pages of 4 daily buckets)."""

    def __init__(self, projects: dict[str, list[tuple[str, str]]]) -> None:
        super().__init__()
        self.projects = projects                                    # project id -> [(key id, name)]
        self.costs: dict[str, list[tuple[str, float]]] = {}         # day -> [(line item, dollars)]
        self.used: dict[str, list[tuple]] = {}                      # day -> [(key id, model, input, cached, output)]
        self.keys_down = False

    @staticmethod
    def _page(objects: list[dict], q: dict) -> dict:
        ids = [o["id"] for o in objects]
        start = ids.index(q["after"]) + 1 if q.get("after") else 0
        page = objects[start:start + 1]
        return {"object": "list", "data": page, "has_more": start + 1 < len(ids),
                "first_id": page[0]["id"] if page else None, "last_id": page[-1]["id"] if page else None}

    def _buckets(self, q: dict, results) -> dict:
        lo, hi = int(q["start_time"]), int(q["end_time"])
        buckets, t = [], lo
        while t + 86400 <= hi:
            on = f"{datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d}"
            buckets.append({"object": "bucket", "start_time": t, "end_time": t + 86400, "results": results(on)})
            t += 86400
        n = int(q.get("page") or 0)
        more = 4 * n + 4 < len(buckets)
        return {"object": "page", "data": buckets[4 * n:4 * n + 4], "has_more": more,
                "next_page": f"page_{n + 1}" if more else None}

    def route(self, method, url, path, q, body):
        if method != "GET":
            return None
        if path == f"{ORG}/projects":
            assert q["include_archived"] == "true"
            return self._page([{"object": "organization.project", "id": p, "name": p, "status": "active"}
                               for p in self.projects], q)
        got = re.fullmatch(rf"{ORG}/projects/([^/]+)/api_keys", path)
        if got:
            if self.keys_down:
                return None
            return self._page([{"object": "organization.project.api_key", "id": i, "name": n,
                                "redacted_value": "sk-...made", "owner": {"type": "user"}}
                               for i, n in self.projects[got.group(1)]], q)
        if "page" in q:
            q = {**q, "page": q["page"].removeprefix("page_")}
        if path == f"{ORG}/costs":
            assert q["group_by"] == "line_item" and q["bucket_width"] == "1d"
            return self._buckets(q, lambda on: [
                {"object": "organization.costs.result", "amount": {"value": usd, "currency": "usd"},
                 "line_item": item, "project_id": None} for item, usd in self.costs.get(on, [])])
        if path == f"{ORG}/usage/completions":
            assert urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["group_by"] == ["api_key_id", "model"]
            assert q["bucket_width"] == "1d"
            return self._buckets(q, lambda on: [
                {"object": "organization.usage.completions.result", "input_tokens": inp, "output_tokens": out,
                 "input_cached_tokens": cached, "input_audio_tokens": 0, "output_audio_tokens": 0,
                 "num_model_requests": 3, "project_id": None, "user_id": None, "api_key_id": key, "model": model,
                 "batch": None} for key, model, inp, cached, out in self.used.get(on, [])])
        return None


def org() -> FakeOpenAI:
    """Two keys in two projects. On 2 November input, cached input and output of one model, and a tool's fee no key's
    tokens explain; on 3 November a model one key and the Playground used, and a key with no name read."""
    fake = FakeOpenAI({"proj_lego": [("key_lego", "Lego Prompts")], "proj_eval": [("key_eval", "eval-runner")]})
    fake.costs = {"2026-10-31": [(f"{MINI}, output", 0.75)],
                  "2026-11-02": [(f"{MINI}, input", 1.0), (f"{MINI}, cached input", 0.1), (f"{MINI}, output", 2.0),
                                 ("assistants api | file search", 0.3)],
                  "2026-11-03": [("gpt-5.6-terra, output", 1.0)],
                  "2026-11-10": [(f"{MINI}, output", 0.4)]}
    fake.used = {"2026-10-31": [("key_eval", MINI, 10, 0, 10)],
                 # the usage names the model undated: the bill's dated name is the same model
                 "2026-11-02": [("key_lego", "gpt-5.4-mini", 1000, 200, 100), ("key_eval", MINI, 1000, 0, 300)],
                 "2026-11-03": [("key_gone", "gpt-5.6-terra", 0, 0, 0), (None, "gpt-5.6-terra", 10, 0, 10),
                                ("key_x", "gpt-5.6-terra", 0, 0, 10)],
                 "2026-11-10": [("key_lego", MINI, 5, 0, 5)]}
    return fake


def bills_of(fake: FakeOpenAI, when: datetime | None = None, budgets: dict | None = None) -> openai.OpenAISpend:
    return openai.OpenAISpend(budgets={"agents": "eval-runner"} if budgets is None else budgets, transport=fake,
                              clock=lambda: when or day(10), env={"OPENAI_ADMIN_KEY": SECRET})


def test_the_openai_connection_conforms():
    assert check_spend(lambda writes: bills_of(org()), NOV, day(10), "eval-runner") == []


def test_openai_bills_a_day_s_cost_by_day_with_today_s_bucket_and_reads_every_page():
    fake = org()
    bills = bills_of(fake).usage(OCT, day(10))       # the 10th, 09:00: today's bucket so far is in
    assert len(bills) == 4 * (31 + 10) + 1           # each key, unsplit and no key each day; key_x on its one day
    got = months(bills)
    assert got[("eval-runner", "2026-10")] == 0.75 and got[("Lego Prompts", "2026-11")] == pytest.approx(1.044444 + 0.4)
    assert sum(b.cost for b in bills) == pytest.approx(0.75 + 1.0 + 0.1 + 2.0 + 0.3 + 1.0 + 0.4)   # the whole bill
    today = [(b.key, b.since, b.until, b.cost) for b in bills if b.since == day(10, 0)]
    assert ("Lego Prompts", day(10, 0), day(10), 0.4) in today and {b[0] for b in today} == {
        "Lego Prompts", "eval-runner", "unsplit", "no key"}
    for report in ("/costs", "/usage/completions"):
        asked = [q for m, p, q, _ in fake.calls if p == ORG + report]
        assert {(q["start_time"], q["end_time"]) for q in asked} == {(str(_t("2026-10-01")), str(_t("2026-11-11")))}
        assert [q.get("page") for q in asked] == [None] + [f"page_{n}" for n in range(1, 11)]     # 41 days, 4 a page
    assert all(c[0] == "GET" for c in fake.calls)
    with pytest.raises(NotConnected, match="OPENAI_ADMIN_KEY"):
        openai.OpenAISpend(env={})
    assert bills_of(fake, when=OCT).usage(OCT, day(10)) == []       # nothing before the clock's day


def test_two_keys_share_a_day_s_lines_by_their_tokens_of_its_kind_and_the_rest_is_unsplit():
    bills = {(b.key, f"{b.since:%m-%d}"): b.cost for b in bills_of(org()).usage(NOV, day(10)) if b.cost}
    # input by uncached tokens (800 : 1000), cached input all Lego Prompts', output by output tokens (100 : 300)
    assert bills[("eval-runner", "11-02")] == round(1.0 * 1000 / 1800 + 2.0 * 300 / 400, 6)
    assert bills[("Lego Prompts", "11-02")] == round(1.0 * 800 / 1800 + 0.1 + 2.0 * 100 / 400, 6)
    assert bills[("unsplit", "11-02")] == 0.3                # a tool's fee: no key's tokens explain it
    # 3 November: the Playground and a key whose name the lists did not give share the output; no tokens, no share
    assert bills[("no key", "11-03")] == bills[("key_x", "11-03")] == 0.5
    assert not any(k == "key_gone" for k, _ in bills)


def test_a_line_whose_model_no_key_used_that_day_is_unsplit_and_a_dated_name_is_never_another_model():
    lines = openai.items([{"start_time": _t("2026-11-04"), "results": [
        {"amount": {"value": 1.0, "currency": "usd"}, "line_item": "gpt-5.4, output"},
        {"amount": {"value": 0.2, "currency": "usd"}, "line_item": "gpt-5.4-mini-2026-03-17, input"}]}])
    used = openai.tokens([{"start_time": _t("2026-11-04"), "results": [
        {"api_key_id": "k", "model": "gpt-5.4-mini", "input_tokens": 50, "input_cached_tokens": 50,
         "output_tokens": 7}]}])
    # gpt-5.4 is not gpt-5.4-mini; the input line's kind has no tokens (all cached), so it goes by every kind
    assert openai.split(lines, used, {"k": "agents-key"}) == {"2026-11-04": {"unsplit": 1.0, "agents-key": 0.2}}
    fee = openai.items([{"start_time": 0, "results": [{"amount": {"value": 1}, "line_item": "web search tool calls"}]}])
    assert lines[0][2] == "output_tokens" and fee == [("1970-01-01", "web search tool calls", None, 1.0, "USD")]


def test_two_keys_of_one_name_are_told_apart_and_a_budget_naming_the_name_is_refused():
    twins = FakeOpenAI({"proj_a": [("key_AAAAAAAAAA", "shared")], "proj_b": [("key_BBBBBBBBBB", "shared")]})
    assert {b.key for b in bills_of(twins, budgets={}).usage(NOV, day(3))} == {
        "shared#AAAAAAAA", "shared#BBBBBBBB", "unsplit", "no key"}
    with pytest.raises(ValueError, match="more than one API key is called shared"):
        bills_of(twins, budgets={"agents": "shared"}).usage(NOV, day(3))
    with pytest.raises(NotConnected, match="one key for two budgets"):
        bills_of(twins, budgets={"agents": "x", "haiku": "x"})


def test_the_day_s_reading_writes_each_named_key_s_days_and_a_failed_key_read_writes_none(pol):  # noqa: F811
    fake = org()
    led = SQLiteLedger()
    src = bills_of(fake, budgets={"agents": "eval-runner", "haiku": "unsplit"})
    assert spend.run(None, pol, led, day(10), None, True, sources=[src]) == []
    row = led.get("bill:openai:eval-runner:2026-11-02")
    assert row.cost == pytest.approx(2.055556) and row.data["budget"] == "agents" and row.data["period"] == "day"
    assert led.get("bill:openai:unsplit:2026-11-02").data["budget"] == "haiku"
    assert "budget" not in led.get("bill:openai:Lego Prompts:2026-11-02").data   # a key no budget names: a row
    assert led.get("spend:agents:2026-11").data["mtd"] == pytest.approx(2.055556)
    assert led.get("spend:haiku:2026-11").data["mtd"] == pytest.approx(0.3)
    assert [c for c in fake.calls if c[0] != "GET"] == []                  # it sets no limit

    fake.costs["2026-11-10"] = [(f"{MINI}, output", 9.0)]
    fake.used["2026-11-10"] = [("key_eval", MINI, 0, 0, 10)]
    fake.keys_down = True
    said = spend.run(None, pol, led, day(11), None, True, sources=[bills_of(fake, when=day(11),
                                                                              budgets={"agents": "eval-runner"})])
    assert len(said) == 1 and said[0].startswith("spend openai: the bills were not read:") and SECRET not in said[0]
    assert led.get("bill:openai:eval-runner:2026-11-10").cost == 0.0      # the day as last read, never in part
    assert led.get("bill:openai:unsplit:2026-11-10").cost == 0.0


def test_a_read_asks_from_its_first_whole_day_to_the_midnight_after_its_last():
    fake = org()
    bills_of(fake).usage(day(3, 0) + timedelta(hours=5), day(4, 12))
    asked = [q for _, p, q, _ in fake.calls if p == ORG + "/costs"]
    assert (asked[0]["start_time"], asked[0]["end_time"]) == (str(_t("2026-11-04")), str(_t("2026-11-05")))
