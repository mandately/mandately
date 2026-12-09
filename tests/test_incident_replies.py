"""A server's incident ask (STK-3347): with `server` on an alerts entry, the ask on each incident offers `reset` (or
`start` when Hetzner reads the server off) and `wait`, to the people who hold `prod`, and the reply goes to Hetzner
once. Against an alerts source, a board and Hetzner in memory, through the watch's pass (core.incidents `run`): no test
touches the network. Ported from the control plane's tools/prod_watch.py and cp/watch/prod.py."""
from __future__ import annotations

import json
import shutil
import urllib.parse
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from mandately.adapters import hetzner, needs
from mandately.adapters.base import RUNNING, STOPPED
from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core import incidents, policy, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

from test_incidents import ANN, GUIDE, MANDATELY, OPS, PACKS, Board, FakeAlerts, alert, mins, retired, rows, run

BOB = "bob@wexby.example"           # holds `prod`
CAL = "cal@wexby.example"           # a person who does not


class Hetzner:
    """What the incident pass acts through (adapters/hetzner.py HetznerMachines' `find`, `reset`, `start`)."""

    def __init__(self, state: str = RUNNING) -> None:
        self.state, self.calls, self.fail, self.crash, self.unread = state, [], None, False, False

    def find(self, ref):
        if self.unread:
            raise RuntimeError("503 from Hetzner")
        return SimpleNamespace(id="42", state=self.state) if ref == "203.0.113.7" else None

    def _act(self, what, sid):
        self.calls.append((what, sid))
        if self.crash:
            raise KeyboardInterrupt     # the pass stops between the call and keeping its answer
        if self.fail:
            raise RuntimeError(self.fail)

    def reset(self, sid):
        self._act("reset", sid)

    def start(self, sid):
        self._act("start", sid)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"  prod: [{BOB}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    return policy.load(d)


def served(hz: Hetzner, **kw) -> incidents.Settings:
    return incidents.Settings("memory", project="Operations", triage=GUIDE, server="203.0.113.7", servers=hz, **kw)


def say(board: Board, text: str, at: float, who: str = ANN, kind: str = "person", n: int = 1, **data) -> str:
    cid = f"WX-100:comment:{n}"
    board.held.append(Event("board", "issue.comment", mins(at), "WX-100", Actor(who, who.split("@")[0], kind),
                            {"text": text, **data}, id=cid))
    return cid


def asked(board: Board) -> list[str]:
    return [text for _, text, _ in board.posted if text.startswith("ASK")]


def notes(board: Board) -> list[str]:
    return [text for _, text, _ in board.posted if text.startswith("`")]


def incident_moves(led, word: str):
    return [t for t in led.transitions(rows(led)[0].id) if t.rule == f"incident.{word}"]


def test_the_ask_offers_reset_and_wait_to_the_people_who_hold_prod_whether_or_not_ops_triages_it(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    [inc] = rows(led)
    assert inc.state == "triaging" and board.filed[0]["assignee"] == OPS.id     # Ops triages it, and it is asked
    [ask] = [p for p in board.posted if p[1].startswith("ASK")]
    assert ask[0] == "WX-100" and ask[2] == [ANN]                    # mentioned: the holders the board has
    assert ask[1].startswith("ASK (decide): The incident High error rate on WX-100 fires. Hetzner shows the server "
                             "203.0.113.7 running.")
    assert "- `reset`: Mandately asks Hetzner to reset the server" in ask[1] and "(recommended)" in ask[1]
    assert "- `wait`: nothing is done" in ask[1] and "`start`" not in ask[1] and "`hold`" not in ask[1]
    assert "Reply: `reset` or `wait`." in ask[1]
    row = led.get(inc.data["ask"])
    assert row.data["rule"] == incidents.SERVER and row.data["replies"] == ["reset", "wait"] and row.owner == "prod"
    assert row.data["who"] == [ANN, BOB]
    assert inc.data["server"]["id"] == "42" and inc.data["server"]["status"] == RUNNING
    note = board.posted[0][1]
    assert "whether to reset or start the server 203.0.113.7, or wait" in note and "leave the server to them" in note
    run(pol, led, board, src, 1, conf=served(hz))
    assert len(asked(board)) == 1 and hz.calls == []                             # no reply sends nothing


def test_reset_from_the_owner_is_sent_once_recorded_first_and_noted_once(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    cid = say(board, "reset: it answers nothing", 1.5)
    run(pol, led, board, src, 2, conf=served(hz))
    run(pol, led, board, src, 3, conf=served(hz))                     # the same comment, read again in the overlap
    assert hz.calls == [("reset", "42")]
    [inc] = rows(led)
    ask = led.get(inc.data["ask"])
    assert (ask.state, ask.outcome, ask.data["by"], ask.data["reply"]) == ("answered", "reset", ANN, cid)
    assert [t.rule for t in led.transitions(ask.id)][-1] == "ask.reset"
    [moved] = incident_moves(led, "reset")
    assert moved.reason == f"{ANN} said `reset`: sent to Hetzner (reset): accepted."
    assert inc.data["replies"][cid]["answer"] == "accepted" and inc.data["replies"][cid]["sending"]
    assert notes(board) == ["`reset` sent to Hetzner (reset): accepted. Mandately notes here when the alert stops "
                            "firing."]


def test_start_is_offered_when_hetzner_reads_the_server_off_and_sends_poweron(pol):
    hz, board, led, src = Hetzner(STOPPED), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    [ask] = asked(board)
    assert "Hetzner shows the server 203.0.113.7 off." in ask and "Reply: `start` or `wait`." in ask
    assert "`reset`" not in ask
    say(board, "reset", 1, who=BOB, n=1)                              # not a reply this ask offers
    run(pol, led, board, src, 2, conf=served(hz))
    assert hz.calls == []
    [refused] = [t for t in led.transitions("board:WX-100") if t.verdict == "refuse"]
    assert refused.rule == "incident.reset" and "not a reply this ask offers" in refused.reason
    say(board, "**start**", 3, who=BOB, n=2)                          # a holder of `prod` who is not the owner
    run(pol, led, board, src, 4, conf=served(hz))
    assert hz.calls == [("start", "42")]
    assert notes(board) == ["`start` sent to Hetzner (poweron): accepted. Mandately notes here when the alert stops "
                            "firing."]


def test_wait_sends_nothing_notes_it_and_asks_again_reask_min_after_the_reply_while_it_fires(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    conf = served(hz, reask_min=30)
    run(pol, led, board, src, 0, first=True, conf=conf)
    assert "you are asked again in 30 minutes while it fires" in asked(board)[0]
    say(board, "wait", 5)
    run(pol, led, board, src, 6, conf=conf)
    assert hz.calls == [] and notes(board) == ["`wait` noted: nothing done, asked again in 30 min if it still fires."]
    [moved] = incident_moves(led, "wait")
    assert moved.reason == f"{ANN} said `wait`: nothing done."
    run(pol, led, board, src, 34, conf=conf)
    assert len(asked(board)) == 1                                     # 30 minutes from the reply, not the ask
    run(pol, led, board, src, 35, conf=conf)
    assert len(asked(board)) == 2 and "Still firing at" in asked(board)[1]


def test_a_reply_said_before_the_latest_ask_is_no_reply(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    conf = served(hz, reask_min=30)
    say(board, "reset", -1, n=1)                                      # before any ask
    run(pol, led, board, src, 0, first=True, conf=conf)
    run(pol, led, board, src, 30, conf=conf)                          # asked again: the first ask is repeated
    first, again = sorted((r for r in led.rows(kind="ask")), key=lambda r: r.opened)
    assert first.state == "repeated" and again.state == "open"
    say(board, "reset", 29.5, n=2)                                    # said under the first ask, read after the second
    run(pol, led, board, src, 31, conf=conf)
    assert hz.calls == [] and led.get(again.id).state == "open"
    assert not [t for t in led.transitions("board:WX-100") if t.verdict == "refuse"]


def test_a_word_from_someone_without_prod_an_agent_or_an_edit_is_refused_and_sends_nothing(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    say(board, "reset", 1, who=CAL, n=1)
    say(board, "reset", 1.2, who=OPS.id, kind="agent", n=2)
    say(board, "reset", 1.4, n=3, edited=True)
    run(pol, led, board, src, 2, conf=served(hz))
    run(pol, led, board, src, 3, conf=served(hz))
    assert hz.calls == [] and notes(board) == []
    refused = [t for t in led.transitions("board:WX-100") if t.verdict == "refuse"]
    assert [t.rule for t in refused] == ["incident.reset"] * 3
    assert f"{CAL} said `reset` without holding `prod`" in refused[0].reason
    assert "not a person" in refused[1].reason and "edited comment" in refused[2].reason
    assert led.get(rows(led)[0].data["ask"]).state == "open"


def test_a_failed_hetzner_call_gives_the_failed_note_and_is_not_sent_again(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    hz.fail = "hetzner: servers (locked: server is locked)"
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    say(board, "reset", 1)
    run(pol, led, board, src, 2, conf=served(hz))
    run(pol, led, board, src, 3, conf=served(hz))
    assert hz.calls == [("reset", "42")]
    assert notes(board) == ["`reset` sent to Hetzner (reset): FAILED: hetzner: servers (locked: server is locked). "
                            "Mandately notes here when the alert stops firing."]
    assert "FAILED" in incident_moves(led, "reset")[0].reason


def test_a_pass_that_stops_after_the_call_never_sends_it_again(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    say(board, "reset", 1)
    hz.crash = True
    with pytest.raises(KeyboardInterrupt):
        run(pol, led, board, src, 2, conf=served(hz))
    hz.crash = False
    run(pol, led, board, src, 3, conf=served(hz))
    assert hz.calls == [("reset", "42")]
    assert notes(board) == ["`reset` sent to Hetzner (reset) at 16 November 2026, 09:02 UTC, and its answer was not "
                            "kept. Mandately notes here when the alert stops firing."]


def test_with_writes_off_the_reply_is_recorded_and_nothing_is_sent(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    board.writes = False
    say(board, "reset", 1)
    run(pol, led, board, src, 2, conf=served(hz))
    assert hz.calls == []
    assert led.get(rows(led)[0].data["ask"]).outcome == "reset"
    assert "nothing sent: Mandately's writes are off" in incident_moves(led, "reset")[0].reason
    board.writes = True
    run(pol, led, board, src, 3, conf=served(hz))
    assert hz.calls == [] and notes(board) == ["`reset` nothing sent: Mandately's writes are off. Mandately notes here "
                                               "when the alert stops firing."]


def test_the_ask_closes_when_it_stops_firing_and_a_reply_after_it_changes_nothing(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    first = rows(led)[0].data["ask"]
    src.now = []
    run(pol, led, board, src, 1, conf=served(hz)), run(pol, led, board, src, 2, conf=served(hz))
    assert rows(led)[0].state == "resolved" and led.get(first).state == "moved" and rows(led)[0].data["ask"] is None
    say(board, "reset", 3)
    run(pol, led, board, src, 4, conf=served(hz))
    assert hz.calls == [] and len(asked(board)) == 1
    src.now = [alert(start=4.5)]                                      # it fires again: asked again
    run(pol, led, board, src, 5, conf=served(hz))
    assert len(asked(board)) == 2


def test_a_hetzner_read_that_fails_asks_reset_and_wait_and_says_so(pol, tmp_path):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    hz.unread = True
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, reg=retired(tmp_path), conf=served(hz))
    [ask] = asked(board)
    assert "Hetzner could not say how the server 203.0.113.7 is: 503 from Hetzner." in ask
    assert "So WX-100 has nobody to triage it." in ask and "Reply: `reset` or `wait`." in ask
    assert "assign WX-100" not in ask                                 # the server's ask replaces the no-Ops ask


def test_without_server_the_ask_is_todays_and_the_words_mean_nothing(pol, tmp_path):
    board, led, src = Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    conf, reg = incidents.Settings("memory", project="Operations", triage=GUIDE), retired(tmp_path)
    run(pol, led, board, src, 0, first=True, reg=reg, conf=conf)
    [ask] = asked(board)
    assert ask.startswith("ASK (owner): The incident High error rate on WX-100 has nobody to triage it.")
    assert "- `hold`: it stays unassigned, and this ask closes" in ask and "reset" not in ask
    assert "`prod`" not in board.posted[0][1]
    say(board, "reset", 1)
    run(pol, led, board, src, 2, reg=reg, conf=conf)
    assert not [t for t in led.transitions("board:WX-100") if t.rule.startswith("incident.")]
    assert led.get(rows(led)[0].data["ask"]).state == "open"


def test_the_stacks_page_takes_the_reply_from_a_person_the_ask_asks(pol):
    hz, board, led, src = Hetzner(), Board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=served(hz))
    run(pol, led, board, src, 1, conf=served(hz))                     # the issue's row is read
    assert words.check(pol, BOB, "WX-100", "reset", led, None) == ("reset", "WX-100")
    with pytest.raises(words.NoRight):
        words.check(pol, CAL, "WX-100", "reset", led, None)
    with pytest.raises(words.Refused):
        words.check(pol, BOB, "WX-100", "start", led, None)            # not offered while the server runs


def test_the_server_setting_is_checked():
    assert incidents.settings("probe", {}).server is None and "server" in incidents.SETTINGS
    assert incidents.settings("probe", {"server": " 203.0.113.7 "}).server == "203.0.113.7"
    assert incidents.settings("probe", {"server": 12345}).server == "12345"
    for bad in ({"server": ""}, {"server": True}, {"server": 0}, {"server": ["1.2.3.4"]}):
        with pytest.raises(ValueError, match="`alerts.server`"):
            incidents.settings("probe", bad)


# --- the connection: one Hetzner client, its token carried -----------------------------------------------------------
def test_connect_alerts_gives_a_server_entry_its_hetzner_connection_and_up_carries_its_token(monkeypatch):
    conns = {"board": {"kind": "multica"},
             "alerts": [{"kind": "probe", "probes": ["https://acme.example/health"], "server": "203.0.113.7"},
                        {"kind": "grafana", "url": "https://acme.grafana.net"}]}
    built = lambda where, cfg: (where, cfg)                           # noqa: E731 - the sources themselves are not read
    monkeypatch.setenv("HCLOUD_TOKEN", "hc_token")
    (probe, conf), (_, plain) = local.connect_alerts(conns, build=built)
    assert "server" not in probe[1] and conf.server == "203.0.113.7"
    assert isinstance(conf.servers, hetzner.HetznerMachines) and plain.servers is None
    assert ("hetzner", {"kind": "hetzner", "server": "203.0.113.7"}) in local.connection_sections(conns)
    values, lacking = needs.carried({"HCLOUD_TOKEN": "hc_token"}, local.connection_sections(conns))
    assert values.get("MANDATELY_HETZNER_HCLOUD_TOKEN") == "hc_token" and "HCLOUD_TOKEN" not in lacking
    monkeypatch.delenv("HCLOUD_TOKEN")
    with pytest.raises(CliError, match="`alerts\\[0\\].server` is reset and started through Hetzner"):
        local.connect_alerts(conns, build=built)


class HetznerServers:
    """Hetzner Cloud's /v1/servers and its actions, in memory, for `find`, `reset` and `start`."""

    def __init__(self) -> None:
        self.calls = []
        self.servers = {42: {"id": 42, "name": "prod", "status": "running", "created": "2026-08-01T09:00:00+00:00",
                             "labels": {}, "private_net": [],
                             "public_net": {"ipv4": {"ip": "203.0.113.7"}, "ipv6": None}}}

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        assert u.netloc == "api.hetzner.cloud" and headers["Authorization"] == "Bearer hc_token"
        path = u.path.removeprefix("/v1")
        self.calls.append((method, path))
        if path == "/servers":
            return 200, {}, json.dumps({"servers": list(self.servers.values()),
                                        "meta": {"pagination": {"next_page": None}}}).encode()
        if "/actions/" in path:
            if path.endswith("/reset") and self.servers[42]["status"] == "locked":
                return 423, {}, json.dumps({"error": {"code": "locked", "message": "server is locked"}}).encode()
            return 201, {}, json.dumps({"action": {"id": 1, "status": "running"}}).encode()
        sid = int(path.rsplit("/", 1)[-1])
        if sid not in self.servers:
            return 404, {}, json.dumps({"error": {"code": "not_found", "message": "not found"}}).encode()
        return 200, {}, json.dumps({"server": self.servers[sid]}).encode()


def test_hetzner_finds_the_server_by_its_address_or_id_and_resets_and_starts_it():
    api = HetznerServers()
    hz = hetzner.HetznerMachines(writes=True, transport=api, env={"HCLOUD_TOKEN": "hc_token"})
    by_ip, by_id = hz.find("203.0.113.7"), hz.find("42")
    assert (by_ip.id, by_ip.state, by_id.id) == ("42", RUNNING, "42")
    assert hz.find("198.51.100.1") is None and hz.find("7") is None
    hz.reset("42"), hz.start("42")
    assert ("POST", "/servers/42/actions/reset") in api.calls and ("POST", "/servers/42/actions/poweron") in api.calls
    api.servers[42]["status"] = "locked"
    with pytest.raises(Exception, match="locked"):
        hz.reset("42")
    off = hetzner.HetznerMachines(writes=False, transport=api, env={"HCLOUD_TOKEN": "hc_token"})
    with pytest.raises(Exception, match="writes"):
        off.reset("42")


def test_the_docs_name_the_server_key_its_replies_and_the_prod_right():
    root = Path(__file__).resolve().parents[1]
    page = (root / "docs" / "integrations" / "alerts.md").read_text()
    assert "| `server` |" in page and "\n## Reset, start or wait\n" in page
    assert all(f"`{w}`" in page for w in incidents.REPLIES)
    assert "| `prod` |" in (root / "docs" / "workspace-management" / "people-and-rights.md").read_text()


def test_a_settings_copy_keeps_its_hetzner_connection_out_of_equality():
    hz = Hetzner()
    assert served(hz) == replace(served(hz), servers=None)
