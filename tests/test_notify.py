"""Notices to a team chat (STK-3037): Slack and Google Chat as `Notify` connections, and core.notify, which pushes what
needs a person once, by the team's rules, outside quiet hours. Against recorded webhook answers: no test touches the
network and none holds a live address."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.adapters import base
from mandately.adapters.conformance import check_notify
from mandately.adapters.googlechat import GoogleChatNotify
from mandately.adapters.http import NotConnected, TransportError
from mandately.adapters.slack import SlackNotify
from mandately.core import control, health, notify, policy, prefs, said, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.queue import Run
from mandately.core.schedule import Job
from mandately.core import lines as core_lines

from conftest import private_pack
from test_incidents import ANN, MANDATELY, OPS, Board, FakeAlerts, alert

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
DOCS = Path(__file__).resolve().parents[1] / "docs"
T0 = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)
SLACK_URL = "https://hooks.slack.com/services/fake-team/fake-hook/not-a-secret-0000"     # never a live shape
CHAT_URL = "https://chat.googleapis.com/v1/spaces/fake-space/messages?key=fake-key-0000&token=fake-token-0000"

# What each chat answered, as recorded from its documentation's examples (Slack's "Sending messages using incoming
# webhooks" and its error table; Google Chat's spaces.messages.create): (status, headers, body).
SLACK_OK = (200, {"content-type": "text/html"}, b"ok")
SLACK_GONE = (404, {"content-type": "text/html"}, b"no_service")
CHAT_OK = (200, {"content-type": "application/json; charset=UTF-8"},
           json.dumps({"name": "spaces/fake-space/messages/x1.y1", "sender": {"type": "BOT"},
                       "createTime": "2026-11-16T14:00:01.000000Z", "text": "..."}).encode())
CHAT_REFUSED = (400, {"content-type": "application/json; charset=UTF-8"},
                json.dumps({"error": {"code": 400, "message": "Invalid JSON payload received.",
                                      "status": "INVALID_ARGUMENT"}}).encode())


class Hook:
    """A chat's webhook in memory: what it was sent, and the recorded answer it gives."""

    def __init__(self, url: str, ok: tuple, refused: tuple) -> None:
        self.url, self.ok, self.refused = url, ok, refused
        self.bodies: list[dict] = []
        self.fails = False

    def answer(self, fails: bool = False):
        def transport(method, url, headers, body):
            assert method == "POST" and url == self.url and headers["Content-Type"].startswith("application/json")
            if fails or self.fails:
                return self.refused
            self.bodies.append(json.loads(body))
            return self.ok
        return transport

    def sent(self) -> list[dict]:
        return list(self.bodies)

    def texts(self) -> list[str]:
        return [b["text"] for b in self.bodies]


def slack(hook: Hook, writes: bool = True, fails: bool = False, **kw) -> SlackNotify:
    return SlackNotify(writes=writes, transport=hook.answer(fails), environ={"SLACK_WEBHOOK_URL": hook.url}, **kw)


def chat(hook: Hook, writes: bool = True, fails: bool = False, var: str = "GOOGLE_CHAT_WEBHOOK_URL") -> GoogleChatNotify:
    return GoogleChatNotify(webhook=var, writes=writes, transport=hook.answer(fails), environ={var: hook.url})


def hooks() -> tuple[Hook, Hook]:
    return Hook(SLACK_URL, SLACK_OK, SLACK_GONE), Hook(CHAT_URL, CHAT_OK, CHAT_REFUSED)


# --- the connections ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("which", ["slack", "googlechat"])
def test_both_chats_conform(which):
    s, c = hooks()
    hook = s if which == "slack" else c
    make = (lambda w, f: slack(hook, w, f)) if which == "slack" else (lambda w, f: chat(hook, w, f))
    assert check_notify(make, hook.sent, hook.url) == []


def test_a_chat_that_shows_its_address_or_writes_while_off_does_not_conform():
    sent: list = []

    class Loud:
        name = "loud"

        def __init__(self, writes, fails):
            self.writes, self.fails = writes, fails

        def push(self, notice):
            if not self.writes:
                raise base.WritesOff("loud", "notify")
            if self.fails:
                raise RuntimeError(f"POST {SLACK_URL}: 500")
            sent.append({"text": notice.text[:base.NOTICE_MOST] + "\n" + (notice.link or "")})

    class Quiet:
        name, writes = "quiet", True

        def push(self, notice):
            pass

    assert check_notify(Loud, lambda: list(sent), SLACK_URL) == [
        "push()'s error shows the webhook's address, or a secret part of it"]
    found = check_notify(lambda w, f: Quiet(), list, SLACK_URL)
    assert found[0].startswith("build the connection with writes off for this check")


def test_the_address_is_read_from_the_named_variable_and_only_from_the_chats_own_prefix_and_host():
    with pytest.raises(NotConnected, match="SLACK_WEBHOOK_URL, or a name that starts SLACK_WEBHOOK"):
        SlackNotify(webhook="GITHUB_TOKEN", environ={"GITHUB_TOKEN": SLACK_URL})
    with pytest.raises(NotConnected, match="set SLACK_WEBHOOK_URL on this machine"):
        SlackNotify(environ={})
    with pytest.raises(NotConnected) as err:
        GoogleChatNotify(environ={"GOOGLE_CHAT_WEBHOOK_URL": "https://evil.example/v1/spaces/x?key=sekrit-key-1"})
    assert "sekrit" not in str(err.value) and "https://chat.googleapis.com/v1/spaces/" in str(err.value)
    with pytest.raises(NotConnected):
        SlackNotify(environ={"SLACK_WEBHOOK_URL": "http://hooks.slack.com/services/T/B/x"})
    s = SlackNotify(webhook="SLACK_WEBHOOK_URL_OPS", environ={"SLACK_WEBHOOK_URL_OPS": SLACK_URL})
    assert repr(s) == "<SlackNotify SLACK_WEBHOOK_URL_OPS>" and s.writes is False


def test_no_answer_and_a_refusal_name_the_chat_and_never_the_address():
    s, c = hooks()

    def dropped(method, url, headers, body):
        raise TransportError(method, url, f"URLError: timed out reaching {url}")
    for conn in (SlackNotify(writes=True, transport=dropped, environ={"SLACK_WEBHOOK_URL": SLACK_URL}),
                 GoogleChatNotify(writes=True, transport=dropped, environ={"GOOGLE_CHAT_WEBHOOK_URL": CHAT_URL})):
        with pytest.raises(RuntimeError) as err:
            conn.push(base.Notice("k", "ask", "WX-7 waits.", "WX-7"))
        assert "no answer" in str(err.value)
        assert not re.search(r"fake-hook|not-a-secret|fake-key|fake-token", str(err.value)), str(err.value)
    with pytest.raises(RuntimeError, match="HTTP 404: no_service"):
        slack(s, fails=True).push(base.Notice("k", "ask", "WX-7 waits.", "WX-7"))
    with pytest.raises(RuntimeError, match="HTTP 400: Invalid JSON payload received"):
        chat(c, fails=True).push(base.Notice("k", "ask", "WX-7 waits.", "WX-7"))


def test_slack_escapes_its_markup_and_both_link_back_to_the_board():
    s, c = hooks()
    n = base.Notice("k", "incident.opened", "Incident: p95 > 2 s & rising fired (grafana).", "WX-100",
                    "https://board.example/issues/WX-100")
    slack(s).push(n)
    chat(c).push(n)
    assert s.texts() == ["Incident: p95 &gt; 2 s &amp; rising fired (grafana).\n"
                         "<https://board.example/issues/WX-100|Open WX-100 on your board>"]
    assert c.texts() == ["Incident: p95 > 2 s & rising fired (grafana).\n"
                         "<https://board.example/issues/WX-100|Open WX-100 on your board>"]
    chat(c).push(base.Notice("k2", "ask", "WX-7 waits for a `go`.", "WX-7"))
    assert c.texts()[-1] == "WX-7 waits for a `go`.\nOn your board: WX-7."


# --- what is pushed -------------------------------------------------------------------------------------------------
@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"agents: [{MANDATELY.id}, {OPS.id}]\n")
    return policy.load(d)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def ledger() -> SQLiteLedger:
    """A ledger whose watch passes all along (its cursor later than every pass here), so it pushes no silence."""
    led = SQLiteLedger()
    led.set_cursor("watch:board", at(24 * 60))
    return led


def an_ask(led, issue: str = "WX-7", n: int = 1, needs: str = "go") -> Row:
    row = Row(id=f"board:{issue}/asks/e{n}", kind="ask", state="open", opened=at(-10), updated=at(-10), owner=needs,
              refs=[f"board:{issue}"], data={"needs": needs, "who": [ANN], "comment": f"c{n}"})
    led.put(row)
    return row


def an_incident(led, state: str = "triaging", source: str = "grafana", severity: str = "critical",
                cleared: datetime | None = None) -> Row:
    row = Row(id=f"incident:{source}:errors@1", kind="incident", state=state, opened=at(-20), updated=at(-20),
              owner="owner", data={"key": "errors", "source": source, "name": "High error rate", "severity": severity,
                                   "issue": "WX-100", "cleared": cleared.isoformat() if cleared else None})
    led.put(row)
    return row


def a_pass(chats, pol, led, minutes: float, conf=notify.Settings(link="https://board.example/i/{ref}"), on=True,
           jobs=()) -> notify.Result:
    return notify.run(chats, conf, pol, led, at(minutes), on, jobs)


def test_an_ask_an_incident_and_a_stopped_watch_each_push_one_notice_to_each_chat_and_a_second_pass_nothing(pol):
    s, c = hooks()
    led = ledger()
    an_ask(led)
    an_incident(led)
    led.set_cursor("watch:board", at(-40))             # the watch last passed 40 minutes ago
    chats = [slack(s), chat(c)]
    r = a_pass(chats, pol, led, 0)
    assert sorted(x.split(": ", 1)[1].split(":", 1)[0] for x in r.pushed) == \
        ["ask", "ask", "incident.opened", "incident.opened", "watch.silent", "watch.silent"]
    for hook in (s, c):
        texts = hook.texts()
        assert len(texts) == 3, texts
        assert texts[0].startswith("WX-7 waits for a `go`.") and "https://board.example/i/WX-7" in texts[0]
        assert texts[1].startswith("Incident: High error rate fired (critical, grafana).") and "/i/WX-100" in texts[1]
        assert "The watch last passed at 16 November 2026 13:20 UTC. Check that `mand watch` is running." in texts[2]
    assert a_pass(chats, pol, led, 1).pushed == [] and len(s.texts()) == len(c.texts()) == 3
    assert a_pass(chats, pol, led, 30).pushed == []     # a restart, later: the same facts, nothing new


def test_each_fact_is_new_when_it_happens_again(pol):
    s, _ = hooks()
    led = ledger()
    row = an_incident(led)
    a_pass([slack(s)], pol, led, 0)
    row.state = "resolved"
    led.put(row)
    a_pass([slack(s)], pol, led, 1)
    row.state, row.data["again"] = "triaging", [{"at": at(2).isoformat()}]
    led.put(row)
    a_pass([slack(s)], pol, led, 2)
    row.state = "resolved"
    led.put(row)
    a_pass([slack(s)], pol, led, 3)
    assert [t.split("\n")[0] for t in s.texts()] == [
        "Incident: High error rate fired (critical, grafana).",
        "Resolved: High error rate stopped firing (critical, grafana). Write the outcome on its issue, then close it.",
        "Incident: High error rate fired (critical, grafana).",
        "Resolved: High error rate stopped firing (critical, grafana). Write the outcome on its issue, then close it."]
    led.set_cursor("watch:board", at(3))                 # a silence, a pass, then another silence: two notices
    a_pass([slack(s)], pol, led, 30)
    led.set_cursor("watch:board", at(31))
    a_pass([slack(s)], pol, led, 32)
    led.set_cursor("watch:board", at(32))
    a_pass([slack(s)], pol, led, 60)
    assert sum("The watch last passed" in t for t in s.texts()) == 2



def test_a_notice_a_job_says_during_a_pass_is_pushed_once_and_again_only_when_said_again_past_its_every_h(pol):
    """The control plane's tools/alert_policy.py `decide` kept the moment a summary was said: said once, pushed once. A
    job on the hour says its notice a few seconds after that pass's own clock, so the push keeps the said time it pushed
    for, and a later pass reads that, never its own clock, as the last said time it pushed (STK-4464)."""
    s, _ = hooks()
    led = ledger()
    led.set_cursor("watch:board", at(4 * 24 * 60))
    conf = notify.settings({"rules": [{"id": "factory", "when": ["kind_job.said"], "then": "push",
                                       "match": "^Factory: ", "every_h": 24, "why": "the factory's own"}]})
    stuck = "Factory: stuck ACfl5MLv for 3 hours"

    def say(minutes: float, seconds: int) -> None:
        said.say(led, stuck, "", "job.said", "factory", at(minutes) + timedelta(seconds=seconds))

    def passes(first_h: int, last_h: int) -> int:
        return sum(len(a_pass([slack(s)], pol, led, h * 60, conf).pushed) for h in range(first_h, last_h + 1))
    say(0, 14)                                      # said in the pass at 0, after its clock
    assert passes(0, 0) == 1
    (mark,) = (json.loads(v) for v in led.marks("notify:").values())
    assert (mark["at"], mark["said"]) == (at(0).isoformat(), (at(0) + timedelta(seconds=14)).isoformat())
    assert passes(1, 48) == 0                       # never said again: not pushed again a day later
    say(49 * 60, 9)                                 # said again after its push and past `every_h`
    assert passes(49, 49) == 1
    say(50 * 60, 5)                                 # said again within `every_h` of that push
    assert passes(50, 72) == 0
    assert len(s.texts()) == 2


def test_a_stack_change_that_needs_a_person_pushes_once_per_commit_and_goes_with_its_mark(pol):
    """`mand up --follow` (cli/follow.py, STK-3350) leaves a `follow:` mark per piece; each is one notice per commit."""
    s, _ = hooks()
    led = ledger()
    said = {"commit": "b" * 40, "text": "The stack runs aaaaaaaa, and main is at bbbbbbbb, which needs a person: its "
                                        "ledger moves from schema 3 to schema 4. Back up ...", "at": at(0).isoformat()}
    led.set_mark("follow:stack", json.dumps(said))
    led.set_mark("follow:junk", "not json")                 # never a notice, never a failed pass
    a_pass([slack(s)], pol, led, 0)
    a_pass([slack(s)], pol, led, 1)
    assert [t.split("\n")[0] for t in s.texts()] == [said["text"]]
    led.set_mark("follow:stack", json.dumps({**said, "commit": "c" * 40}))     # a newer main, also a person's
    a_pass([slack(s)], pol, led, 2)
    led.set_mark("follow:stack", None)                      # the stack reached main
    a_pass([slack(s)], pol, led, 3)
    assert len(s.texts()) == 2 and not led.marks("notify:")


def test_an_incident_that_fires_again_pushes_each_firing_and_each_resolve_once_to_each_chat(pol):
    s, c = hooks()
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()

    def watch_pass(n: float, first: bool = False) -> None:
        board.clock = at(n)
        led.set_cursor("watch:board", at(24 * 60))     # the watch passes all along: no silence notice
        watch.run_once(pol, led, board, start=at(n - 5) if first else None, now=at(n), alerts=src,
                       chats=[slack(s), chat(c)], notice=notify.Settings(link="https://board.example/i/{ref}"))

    src.now = [alert(start=-3 + 300)]
    watch_pass(0, first=True)                           # fires
    src.now = []
    watch_pass(1)
    watch_pass(2)                                       # resolved after two quiet passes
    src.now = [alert(start=304)]
    watch_pass(5)                                       # fires again: the same incident, back to work
    src.now = []
    watch_pass(6)
    watch_pass(7)                                       # resolved again
    [inc] = led.rows(kind="incident")
    assert inc.state == "resolved" and len(inc.data["again"]) == 1
    for hook in (s, c):
        firsts = [t.split(" ")[0] for t in hook.texts()]
        assert firsts == ["Incident:", "Resolved:", "Incident:", "Resolved:"], hook.texts()
    watch_pass(8)
    watch_pass(30)                                      # a further pass, and a restart later: nothing new
    assert len(s.texts()) == len(c.texts()) == 4

def test_quiet_hours_hold_a_notice_until_they_end_and_drop_one_nobody_needs_by_then(pol):
    s, _ = hooks()
    led = ledger()
    conf = notify.settings({"quiet": {"from": "13:00", "until": "15:30"}, "rules": [
        {"id": "prod", "when": ["kind_incident.*"], "then": "push", "match": r"\(probe\)", "quiet": False,
         "why": "prod is down for users"}]})
    an_ask(led, "WX-7", 1)
    asked = an_ask(led, "WX-8", 2)
    an_incident(led, source="probe", severity="")
    r = a_pass([slack(s)], pol, led, 0, conf)            # 14:00 UTC, inside 13:00 to 15:30 (the rules give no zone)
    assert [t.split("\n")[0] for t in s.texts()] == ["Incident: High error rate fired (probe)."]   # `quiet: false`
    assert len(r.held) == 2
    marks = {k: json.loads(v) for k, v in led.marks("notify:slack:ask:").items()}
    assert {m["state"] for m in marks.values()} == {"quiet"}
    assert {m["until"] for m in marks.values()} == {"2026-11-16T15:30:00+00:00"}
    asked.state, asked.closed = "answered", at(20)      # answered in the quiet hours: nobody needs its notice now
    led.put(asked)
    assert a_pass([slack(s)], pol, led, 60, conf).pushed == []      # 15:00, still quiet
    r = a_pass([slack(s)], pol, led, 91, conf)           # 15:31: they ended
    assert r.pushed == ["slack: ask:board:WX-7/asks/e1"]
    assert s.texts()[-1].startswith("WX-7 waits for a `go`.")
    assert a_pass([slack(s)], pol, led, 92, conf).pushed == []


def test_quiet_hours_across_midnight_in_the_teams_time_zone(pol):
    conf = notify.settings({"quiet": {"from": "22:00", "until": "07:00"}})
    pol.timezone = "Europe/Amsterdam"
    late = datetime(2026, 11, 16, 21, 30, tzinfo=timezone.utc)      # 22:30 in Amsterdam
    assert notify.quiet_now(conf, pol, late) == datetime(2026, 11, 17, 6, 0, tzinfo=timezone.utc)
    assert notify.quiet_now(conf, pol, datetime(2026, 11, 17, 6, 0, tzinfo=timezone.utc)) is None
    assert notify.quiet_now(conf, pol, datetime(2026, 11, 16, 20, 59, tzinfo=timezone.utc)) is None


def an_ask_to(led, person: str | None, issue: str, n: int) -> Row:
    """An open ask given to one person (core.asks `Posted.to`), as the watch's poster records it."""
    row = an_ask(led, issue, n)
    row.data["to"] = person
    led.put(row)
    return row


def test_a_persons_own_quiet_hours_hold_the_asks_that_wait_for_them_until_they_end(pol):
    """STK-3956: Settings > You's quiet hours (core.prefs), read in the team's time zone, hold an ask whose `to` is that
    person, and the first pass after pushes it if it is still open. Every other notice pushes as before."""
    s, _ = hooks()
    led = ledger()
    pol.timezone = "Europe/Amsterdam"
    prefs.put(led, ANN, {"quiet": {"from": "14:30", "until": "16:00"}})     # 13:30 to 15:00 UTC
    an_ask_to(led, ANN, "WX-7", 1)
    answered = an_ask_to(led, ANN, "WX-8", 2)
    an_ask_to(led, "bo@wexby.example", "WX-9", 3)                           # Bo set no quiet hours
    an_ask_to(led, None, "WX-10", 4)                                        # given to nobody alone
    an_incident(led)
    r = a_pass([slack(s)], pol, led, 0)                                     # 14:00 UTC, 15:00 in Amsterdam
    assert sorted(r.pushed) == ["slack: ask:board:WX-10/asks/e4", "slack: ask:board:WX-9/asks/e3",
                                "slack: incident.opened:incident:grafana:errors@1:0"]
    assert sorted(r.held) == ["slack: ask:board:WX-7/asks/e1", "slack: ask:board:WX-8/asks/e2"] and r.failed == []
    marks = {k: json.loads(v) for k, v in led.marks("notify:slack:ask:board:WX-").items()}
    held = {k: m for k, m in marks.items() if m["state"] == "quiet"}
    assert {m["until"] for m in held.values()} == {"2026-11-16T15:00:00+00:00"}
    assert {m["to"] for m in held.values()} == {ANN}
    answered.state, answered.closed = "answered", at(20)                    # answered meanwhile: never pushed
    led.put(answered)
    assert a_pass([slack(s)], pol, led, 59).pushed == []                   # 14:59 UTC, still her hours
    r = a_pass([slack(s)], pol, led, 60)                                    # 15:00 UTC: they ended
    assert r.pushed == ["slack: ask:board:WX-7/asks/e1"] and s.texts()[-1].startswith("WX-7 waits for a `go`.")
    assert a_pass([slack(s)], pol, led, 61).pushed == []
    assert sum(t.startswith("WX-8") for t in s.texts()) == 0


def test_a_rule_with_quiet_false_pushes_an_ask_in_its_persons_own_quiet_hours(pol):
    s, _ = hooks()
    led = ledger()
    prefs.put(led, ANN, {"quiet": {"from": "13:00", "until": "15:00"}})
    an_ask_to(led, ANN, "WX-7", 1)
    conf = notify.settings({"rules": [{"id": "asks-now", "when": ["kind_ask"], "then": "push", "quiet": False,
                                       "why": "an ask is answered at once"}]})
    pol.timezone = "UTC"
    assert a_pass([slack(s)], pol, led, 0, conf).pushed == ["slack: ask:board:WX-7/asks/e1"]


def test_a_persons_row_by_their_alias_and_the_teams_hours_hold_their_ask_to_the_later_end(tmp_path):
    """A prefs row is keyed by the email the person signs in with; people.yml may name them otherwise, by `aliases`
    (core.policy `person`, as the page reads them). With the team's quiet hours too, the ask waits for the later end."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  go: [{ANN}, bo]\naliases:\n  bo@wexby.example: bo\n"
                                  "timezone: UTC\n")
    pol = policy.load(d)
    s, _ = hooks()
    led = ledger()
    prefs.put(led, "Bo@Wexby.example", {"quiet": {"from": "13:30", "until": "15:00"}})
    an_ask_to(led, "bo", "WX-7", 1)
    an_ask_to(led, ANN, "WX-8", 2)
    conf = notify.settings({"quiet": {"from": "13:00", "until": "14:30"}})
    r = a_pass([slack(s)], pol, led, 0, conf)                              # 14:00: both hours hold
    assert r.pushed == [] and len(r.held) == 2
    until = {k.rsplit(":", 1)[-1]: json.loads(v)["until"] for k, v in led.marks("notify:slack:").items()}
    assert until == {"WX-7/asks/e1": "2026-11-16T15:00:00+00:00", "WX-8/asks/e2": "2026-11-16T14:30:00+00:00"}
    assert a_pass([slack(s)], pol, led, 30, conf).pushed == ["slack: ask:board:WX-8/asks/e2"]     # the team's ended
    assert a_pass([slack(s)], pol, led, 60, conf).pushed == ["slack: ask:board:WX-7/asks/e1"]     # and Bo's


def test_a_prefs_store_that_does_not_answer_holds_no_ask_and_the_pass_says_so(pol):
    s, _ = hooks()
    led = ledger()
    an_ask_to(led, ANN, "WX-7", 1)
    led.db.execute("DROP TABLE prefs")                                      # no table: as a store that does not answer
    r = a_pass([slack(s)], pol, led, 0)
    assert r.pushed == ["slack: ask:board:WX-7/asks/e1"] and r.held == []
    assert r.failed == ["notify: people's own quiet hours were not read (OperationalError: no such table: prefs), so "
                        "the asks that wait for them pushed as without them"]
    led2 = ledger()                                                         # no ask to a person: the store is not read
    led2.db.execute("DROP TABLE prefs")
    an_incident(led2)
    assert a_pass([slack(s)], pol, led2, 0).failed == []


def test_a_held_rule_pushes_nothing_and_an_unmatched_notice_pushes_as_other(pol):
    s, _ = hooks()
    led = ledger()
    conf = notify.settings({"rules": [
        {"id": "grafana-other", "when": ["kind_incident.*"], "then": "hold", "match": r"grafana\)",
         "why": "the incident issue holds it"}]})
    an_incident(led)
    an_ask(led)
    r = a_pass([slack(s)], pol, led, 0, conf)
    assert r.held == ["slack: incident.opened:incident:grafana:errors@1:0"]
    assert [t.split("\n")[0] for t in s.texts()] == ["WX-7 waits for a `go`."]
    marks = {k: json.loads(v) for k, v in led.marks("notify:").items()}
    assert marks["notify:slack:incident.opened:incident:grafana:errors@1:0"]["rule"] == "grafana-other"
    assert marks["notify:slack:ask:board:WX-7/asks/e1"]["rule"] == "other"
    assert a_pass([slack(s)], pol, led, 1, conf).held == []           # decided once


def test_a_failed_push_shows_on_health_and_is_tried_again_until_it_goes(pol):
    s, c = hooks()
    led = ledger()
    an_ask(led)
    c.fails = True
    r = a_pass([slack(s), chat(c)], pol, led, 0)
    assert len(s.texts()) == 1 and c.texts() == []
    assert r.failed == ["notify googlechat: ask:board:WX-7/asks/e1: googlechat: the webhook answered HTTP 400: "
                        "Invalid JSON payload received."]
    a_pass([slack(s), chat(c)], pol, led, 5)
    [found] = [f for f in health.check(pol, led, at(6), at(-60)) if f.kind == "unpushed_notices"]
    assert found.count == 1 and found.at == at(0) and found.data["notices"][0]["tries"] == 2
    line = core_lines.health_line(found, at(6), 24)
    assert line.startswith("Notices your team chat did not take: 1 (WX-7 waits for a `go`. (2 tries: googlechat: ")
    assert "fake-key" not in line and "the oldest since" in line
    c.fails = False
    assert a_pass([slack(s), chat(c)], pol, led, 10).pushed == ["googlechat: ask:board:WX-7/asks/e1"]
    assert len(s.texts()) == len(c.texts()) == 1
    assert not [f for f in health.check(pol, led, at(11), at(-60)) if f.kind == "unpushed_notices"]


def test_with_writes_off_nothing_is_pushed_or_recorded_and_the_first_pass_with_them_on_pushes(pol):
    s, c = hooks()
    led = ledger()
    an_ask(led)
    assert a_pass([slack(s, writes=False), chat(c)], pol, led, 0, on=False).pushed == []
    assert led.marks("notify:") == {} and s.texts() == c.texts() == []
    r = a_pass([slack(s, writes=False), chat(c)], pol, led, 1)      # the chat's own writes off: that chat only
    assert r.pushed == ["googlechat: ask:board:WX-7/asks/e1"] and list(led.marks("notify:")) == \
        ["notify:googlechat:ask:board:WX-7/asks/e1"]
    a_pass([slack(s), chat(c)], pol, led, 2)
    assert len(s.texts()) == len(c.texts()) == 1


def test_a_budget_past_its_cap_and_a_silent_job_push_and_the_watch_job_is_the_watchs_notice(pol):
    s, _ = hooks()
    led = ledger()
    pol.caps = {"agents": {"month": 100, "warn": 0.7}}
    led.put(Row(id="spend:agents:2026-11", kind="spend", state="past_cap", opened=datetime(2026, 11, 1,
                tzinfo=timezone.utc), updated=at(-60), owner="owner",
                data={"reading": True, "budget": "agents", "month": "2026-11", "currency": "USD", "mtd": 120.0,
                      "cap": 100, "ask_issue": "WX-120"}))
    jobs = [Job("watch", "minute", run="mand watch --once"), Job("leaks", "hour", run="mand leaks"),
            Job("isolation", "10 minutes", run="mand runner check")]
    for job, due in (("watch", at(-30)), ("leaks", at(-120)), ("isolation", at(-10))):
        led.set_mark(f"schedule:{job}", Run(job, due, due, due + timedelta(seconds=5), 0).mark())
    led.set_cursor("watch:board", at(-1))
    a_pass([slack(s)], pol, led, 0, jobs=jobs)
    assert [t.split("\n")[0] for t in s.texts()] == [
        "The scheduled job `leaks` last ran for 16 November 2026 12:00 UTC, and missed 16 November 2026 13:00 UTC. "
        "Check that `mand schedule` is running.",
        "Budget past its cap. agents: USD 120.00 spent in 2026-11 of its USD 100.00 cap."]
    assert "/i/WX-120" in s.texts()[1]


def test_the_watch_pushes_at_the_end_of_its_pass_with_every_board_write_on_and_never_in_the_watch_week(pol):
    s, _ = hooks()
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    board.clock = at(0)
    res = watch.run_once(pol, led, board, start=at(-5), now=at(0), alerts=src, chats=[slack(s)],
                         notice=notify.Settings(link="https://board.example/i/{ref}"))
    assert res.notices.pushed == ["slack: incident.opened:" + list(led.rows(kind="incident"))[0].id + ":0"]
    assert s.texts()[0].startswith("Incident: High error rate fired (critical, memory).")
    assert "/i/WX-100" in s.texts()[0]               # filed in the same pass, before the push

    s2, _ = hooks()
    led2, board2 = SQLiteLedger(), Board(writes=False)
    board2.clock = at(0)
    watch.run_once(pol, led2, board2, start=at(-5), now=at(0), alerts=src, chats=[slack(s2)])
    assert s2.texts() == [] and led2.marks("notify:") == {}

    s3, _ = hooks()
    led3, board3 = SQLiteLedger(), Board()
    board3.clock = at(0)
    board3.held.append(Event("board", "issue.comment", at(-1), "WX-1", Actor(ANN, "Ann"),
                             {"text": "watch", "edited": False}, id="WX-1:c1"))
    res = watch.run_once(pol, led3, board3, start=at(-5), now=at(0), alerts=src, control_issue="WX-1",
                         chats=[slack(s3)])
    assert control.levers("WX-1", led3).watching is not None
    assert s3.texts() == [] and res.notices.pushed == []


# --- the rules ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("section, says", [
    ({"link": "http://board.example/{ref}"}, "`notify.link` is your board's address"),
    ({"link": "https://board.example/issues"}, "with {ref} where its key goes"),
    ({"quiet": {"from": "22:00"}}, "`notify.quiet` is {from"),
    ({"quiet": {"from": "25:00", "until": "07:00"}}, "`notify.quiet.from` is a time of day"),
    ({"quiet": {"from": "07:00", "until": "07:00"}}, "starts and ends at the same time"),
    ({"rules": {"id": "x"}}, "`notify.rules` is a list"),
    ({"rules": [{"id": "x", "then": "push", "why": "w", "often": 6}]}, "has `often`, which a rule does not take"),
    ({"rules": [{"id": "x", "then": "push", "why": "w", "every_h": 0}]}, "`every_h` is a number of hours above 0"),
    ({"rules": [{"id": "x", "then": "hold", "why": "w", "every_h": 6}]}, "`every_h` is for a rule that pushes"),
    ({"other_every_h": "often"}, "`notify.other_every_h` is a number of hours above 0"),
    ({"rules": [{"id": "X", "then": "push", "why": "w"}]}, "needs its own `id`"),
    ({"rules": [{"id": "other", "then": "push", "why": "w"}]}, "needs its own `id`"),
    ({"rules": [{"id": "a", "then": "page", "why": "w"}]}, "`then` is push or hold"),
    ({"rules": [{"id": "a", "route": "page", "why": "w"}]}, "`route` is push or hold"),
    ({"rules": [{"id": "a", "then": "hold"}]}, "`why` says why"),
    ({"rules": [{"id": "a", "then": "hold", "why": "w", "when": ["kind_deploy.*"]}]}, "fits no notice: a kind is one"),
    ({"rules": [{"id": "a", "then": "hold", "why": "w", "when": ["severity=critical"]}]},
     "`when` names a notice's kind, such as kind_incident.*"),
    ({"rules": [{"id": "a", "then": "hold", "why": "w", "when": "kind_ask"}]}, "`when` is a list of facts"),
    ({"rules": [{"id": "a", "route": "hold", "why": "w", "kind": "deploy.*"}]}, "`kind` is one of ask, incident"),
    ({"rules": [{"id": "a", "route": "hold", "then": "hold", "why": "w"}]}, "`route` is the first form of `then`"),
    ({"rules": [{"id": "a", "then": "hold", "kind": "ask", "when": ["kind_ask"], "why": "w"}]},
     "`kind` is the first form of `when`"),
    ({"rules": [{"id": "a", "then": "hold", "why": "w", "match": "("}]}, "`match` is a regular expression"),
    ({"rules": [{"id": "a", "then": "hold", "why": "w", "quiet": "no"}]}, "`quiet` is true or false"),
])
def test_a_mistake_in_the_rules_names_its_key(section, says):
    with pytest.raises(ValueError, match=re.escape(says)):
        notify.settings(section)


def test_the_private_pack_names_google_chat_and_carries_the_control_planes_push_and_hold_over(pol):
    section = yaml.safe_load((private_pack() / "notify.yml").read_text())["notify"]
    assert (section["kind"], section["webhook"], section["writes"]) == ("googlechat", "GOOGLE_CHAT_ALERTS_WEBHOOK", True)
    GoogleChatNotify(webhook=section["webhook"], environ={"GOOGLE_CHAT_ALERTS_WEBHOOK": CHAT_URL})
    conf = notify.settings({k: v for k, v in section.items() if k in notify.SETTINGS})
    assert conf.quiet is None                           # the control plane has none

    def route(kind: str, text: str) -> tuple[str, str]:
        r = notify.decide(base.Notice("k", kind, text), conf.rules)
        return r.route, r.id
    assert route("incident.opened", "Incident: https://wexby.example is down fired (probe).") == ("push", "prod")
    assert route("incident.resolved", "Resolved: The api is down stopped firing (probe). Write ...") == ("push", "prod")
    assert route("watch.silent", "The watch last passed at ...") == ("push", "clock")
    assert route("schedule.silent", "The scheduled job `leaks` ...") == ("push", "clock")
    assert route("budget.over_cap", "Budget past its cap. github-actions: USD 10.40 ...") == ("push", "cost-cap")
    assert route("stack.behind", "The stack runs aaaaaaaa, and main ...") == ("push", "other")    # not carried over
    assert route("incident.opened", "Incident: TypeError in build fired (error, sentry).") == ("push", "sentry-error")
    assert route("incident.opened", "Incident: Slow scan fired (warning, sentry).") == ("hold", "sentry-other")
    assert route("incident.resolved", "Resolved: TypeError stopped firing (error, sentry). ...") == \
        ("hold", "sentry-other")
    assert route("incident.opened", "Incident: API 5xx fired (critical, grafana).") == ("hold", "grafana-critical")
    assert route("incident.opened", "Incident: Disk fired (warning, grafana). It stopped again at ...") == \
        ("hold", "grafana-cleared")
    assert route("incident.opened", "Incident: Disk fired (warning, grafana).") == ("hold", "grafana-other")
    assert route("ask", "STK-12 waits for the owner's `go`.") == ("hold", "asks")
    assert all(re.search(r"alerts\.yml|alert\.sh", r.why) for r in conf.rules), [r.id for r in conf.rules]


def test_the_team_chat_page_lists_every_setting_of_the_notices_and_of_each_chat():
    text = (DOCS / "integrations" / "team-chat.md").read_text()
    part = text.split("\n## Tokens\n", 1)[0]
    rows = set(re.findall(r"^\| `([a-z_]+)` \|", part, re.M))
    from mandately.adapters import webhook
    assert rows == {"kind", *webhook.SETTINGS, *notify.SETTINGS}, rows ^ {"kind", *webhook.SETTINGS, *notify.SETTINGS}
    assert all(f"`{k}`" in part for k in base.NOTICE_KINDS)
    assert all(f"`{k}`" in part for k in notify.RULE_KEYS)
    tokens = text.split("\n## Tokens\n", 1)[1].split("\n## ", 1)[0]
    assert "`SLACK_WEBHOOK_URL`" in tokens and "`GOOGLE_CHAT_WEBHOOK_URL`" in tokens


def test_a_chat_that_gives_no_answer_costs_a_pass_one_wait(pol):
    tries: list[str] = []

    def down(method, url, headers, body):
        tries.append(json.loads(body)["text"])
        raise TransportError(method, url, "TimeoutError: timed out")
    led = ledger()
    an_ask(led, "WX-7", 1)
    an_ask(led, "WX-8", 2)
    r = a_pass([SlackNotify(writes=True, transport=down, environ={"SLACK_WEBHOOK_URL": SLACK_URL})], pol, led, 0)
    assert len(tries) == 1 and r.failed == ["notify slack: ask:board:WX-7/asks/e1: slack: the webhook gave no answer "
                                            "(TimeoutError: timed out)"]
    assert list(led.marks("notify:")) == ["notify:slack:ask:board:WX-7/asks/e1"]     # WX-8 waits for the next pass
