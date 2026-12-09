"""The ship summary (core.ship_summary, STK-4844): what a ship ask names beside the requests that wait: the train, each
visual change's looks and whether a person or their deputy gave them, the changes to held paths and workflows, and the
escapes so far."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mandately.core import deputies, policy, ship_summary
from mandately.core.ledger import Row, SQLiteLedger

PACK = Path(__file__).parent.parent / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def change(led, n: int, issue: str, paths: list[str], title: str) -> Row:
    row = Row(id=f"git:wx/web#{n}", kind="land", state="merged", opened=at(n), updated=at(n), refs=[f"board:{issue}"],
              data={"repo": "wx/web", "issue": issue, "paths": paths, "title": title, "merged_sha": f"{n:040x}"})
    led.put(row)
    return row


def request(led, key: str, title: str, check: str | None = None) -> None:
    led.put(Row(id=f"board:{key}", kind="request", state="in_progress", opened=T0, updated=T0, impact="C",
                consent={"description": f"check: {check}"} if check else {}, data={"title": title}))


def look(led, n: int, key: str, word: str, by: str, reply: str, state: str = "answered") -> Row:
    row = Row(id=f"ask:look-{n}", kind="ask", state=state, opened=at(n), updated=at(n + 1), refs=[f"board:{key}"],
              closed=at(n + 1) if state != "open" else None,
              data={"needs": "test", "child": f"WX-{90 + n}", **({"word": word, "took": None, "text": word, "by": by,
                                                                 "said_at": at(n + 1).isoformat(), "reply": reply,
                                                                 "reply_base": reply}
                                                                if state != "open" else {})})
    led.put(row)
    return row


def test_the_summary_names_the_train_its_looks_by_person_or_deputy_its_held_paths_and_the_escapes():
    pol, led = policy.load(PACK), SQLiteLedger()
    request(led, "WX-1", "Checkout copy", check="visual")
    request(led, "WX-2", "Deploy settings")
    request(led, "WX-3", "Order page", check="visual")
    change(led, 11, "WX-1", ["web/checkout.tsx"], "Checkout copy")
    change(led, 12, "WX-1", ["web/cart.tsx"], "Cart copy")
    change(led, 13, "WX-2", ["infra/compose.yml", ".github/workflows/deploy.yml", "README.md"], "Deploy settings")
    change(led, 14, "WX-3", ["web/order.tsx"], "Order page")
    look(led, 20, "WX-1", "changes", "ann@wexby.example", "multica:c-20")
    look(led, 30, "WX-1", "ok", "lander", "multica:c-30")
    led.put(Row(id=f"{deputies.KIND}:multica:c-30", kind=deputies.KIND, state=deputies.COUNTED, opened=at(31),
                updated=at(31), closed=at(31), data={"person": "ann@wexby.example", "deputy": "lander", "word": "ok"}))
    look(led, 40, "WX-3", "", "", "", state="open")
    led.set_mark(deputies.BACK + "bo@wexby.example",
                 json.dumps({"at": at(5).isoformat(), "why": "a revert of wx/web#3"}))
    due = [{"key": "WX-1", "row": "board:WX-1", "class": "C", "changes": ["git:wx/web#11", "git:wx/web#12"]},
           {"key": "WX-2", "row": "board:WX-2", "class": "C", "changes": ["git:wx/web#13"]},
           {"key": "WX-3", "row": "board:WX-3", "class": "C", "changes": ["git:wx/web#14"]}]
    s = ship_summary.summary(due, pol, led, at(60))
    assert [r["key"] for r in s["requests"]] == ["WX-1", "WX-2", "WX-3"] and s["changes"] == 4
    assert s["held"] == [{"change": "wx/web#13", "request": "WX-2", "config": ["infra/compose.yml"],
                          "workflows": [".github/workflows/deploy.yml"]}]
    assert [(x["change"], [(y["word"], y["by"], y["deputy"]) for y in x["looks"]], x["open"]) for x in s["looks"]] == [
        ("wx/web#11", [("changes", "ann@wexby.example", None), ("ok", "ann@wexby.example", "lander")], 0),
        ("wx/web#12", [("changes", "ann@wexby.example", None), ("ok", "ann@wexby.example", "lander")], 0),
        ("wx/web#14", [], 1)]
    assert ship_summary.lines(s) == [
        "- The train: 3 requests and 4 changes: WX-1, class C: Checkout copy (2 changes); WX-2, class C: Deploy "
        "settings; WX-3, class C: Order page.",
        "- Looks: WX-1 (wx/web#11): `changes` by ann@wexby.example on WX-110, 4 December 09:21 UTC, then `ok` by "
        "ann@wexby.example's deputy, lander, on WX-120, 4 December 09:31 UTC; WX-1 (wx/web#12): `changes` by "
        "ann@wexby.example on WX-110, 4 December 09:21 UTC, then `ok` by ann@wexby.example's deputy, lander, on "
        "WX-120, 4 December 09:31 UTC; WX-3 (wx/web#14): no reply to its look yet, 1 open.",
        "- Config and workflow changes: wx/web#13 (WX-2) changes the held path infra/compose.yml and the workflow "
        ".github/workflows/deploy.yml.",
        "- Escapes so far: no change merged in the last 30 days came back (0 merged). bo@wexby.example's deputy was "
        "set back 4 December 09:05 UTC: a revert of wx/web#3, and people.yml names no deputy for them now."]
    assert ship_summary.text(s).startswith("What this `ship` deploys, as the ledger read at 4 December 10:00 UTC:\n"
                                           "- The train: ")


def test_a_deputys_setback_shows_while_it_stands_or_within_the_escape_days_and_says_when_it_ended():
    """Review of STK-4844 (8): every `deputy:back:` mark was listed, with no window and no check that it still held,
    so a deputy set back 90 days ago and reinstated showed beside a 30-day count."""
    import dataclasses
    pol = policy.load(PACK)
    ann, bo, cy = (deputies.Deputy(p, f"{p.split('@')[0]}-deputy", "agents", f"seat-{p[0]}") for p in (
        "ann@wexby.example", "bo@wexby.example", "cy@wexby.example"))
    pol = dataclasses.replace(pol, deputies=(ann, bo, cy))
    led = SQLiteLedger()
    old = T0 - timedelta(days=90)
    for who, d, when, row in (("ann@wexby.example", ann, old, ann.text()),         # 90 days, still set back
                              ("bo@wexby.example", bo, old, "an older row"),        # 90 days, reinstated: gone
                              ("cy@wexby.example", cy, at(-60), "an older row")):   # today, reinstated since
        led.set_mark(deputies.BACK + who, json.dumps({"at": when.isoformat(), "why": f"an escape of {who[:2]}",
                                                      "row": row}))
    s = ship_summary.summary([], pol, led, T0)
    assert [(d["person"], d["stands"]) for d in s["escapes"]["deputies"]] == [
        ("ann@wexby.example", "stands"), ("cy@wexby.example", "changed")]
    assert ship_summary.lines(s)[3].endswith(
        "ann@wexby.example's deputy was set back 5 September 09:00 UTC: an escape of an; cy@wexby.example's deputy "
        "was set back 4 December 08:00 UTC: an escape of cy, and acts again since its row in people.yml changed.")
    led = SQLiteLedger()
    assert ship_summary.lines(ship_summary.summary([], pol, led, T0))[3].endswith(
        "No deputy was set back in the last 30 days.")


def test_a_train_with_nothing_to_look_at_and_no_held_path_says_so():
    pol, led = policy.load(PACK), SQLiteLedger()
    request(led, "WX-4", "Copy fix")
    change(led, 15, "WX-4", ["web/copy.json"], "Copy fix")
    s = ship_summary.summary([{"key": "WX-4", "row": "board:WX-4", "class": "D", "changes": ["git:wx/web#15"]}], pol,
                             led, at(60))
    assert ship_summary.lines(s)[1:3] == [
        "- Looks: no change in it asked for one.",
        "- Config and workflow changes: none. No change in it touches a path sensitive.yml `go_paths` holds, nor a "
        "workflow."]
