"""A person's words on an incident (core.incidents `said`, `heard`, `people`; STK-5767): each said on the board and given
on the stack's page lands on the incident as the same word, recorded as that person's, and a page word's echo carries
it to the issue, so Ops and the board read the same. End to end on test_tools_see_releases' Multica-shaped board,
through the real Multica connection and the watch's pass."""
from __future__ import annotations

from datetime import timedelta

import pytest

import test_plan_dispatch as tpd
from mandately.core import incident_reads, incidents, watch, words
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_tools_see_releases import (ANN, DEV, MEMBERS, Board, pol, reg, request, rules, tokens)  # noqa: F401

PREFIX = next(iter(Board().issues)).split("-")[0]
SEVEN, CONTROL = (f"{PREFIX}-{n}" for n in (7, 1))
DEV_ID = next(m["email"] for m in MEMBERS if m["user_id"] == DEV[1]).lower()
PAGE = "Said on the page for {key}: `{word}`"           # core.echo's first words for a word given on the page


@pytest.fixture
def b() -> Board:
    board = Board()
    board.file("Mandately control", "Mandately's control issue.", {}, ANN, key=CONTROL, status="todo")
    request(board)
    return board


def pass_(pol, reg, b: Board, led: SQLiteLedger, first: bool = False,
          incident: incidents.Settings | None = None) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, tpd.connect(b, "mul_mand", True),
                          start=T0 - timedelta(minutes=5) if first else None, now=T0 + timedelta(minutes=b.clock),
                          roles=reg, control_issue=CONTROL, incident=incident)


def say(b: Board, led: SQLiteLedger, where: str, key: str, text: str, by=ANN, actor: str = tpd.ANN):
    """The word said on the board as a comment, or given on the page (core.words `check`, then `say`)."""
    if where == "board":
        b.say(key, text, by=by)
        return None
    words.check(pol_of[0], actor, key, text, led, CONTROL)
    b.tick()
    return words.say(led, actor, "Ann", key, text, at=T0 + timedelta(minutes=b.clock))


pol_of: list = []


def opened(pol, reg, b: Board, led: SQLiteLedger, where: str = "board", incident: incidents.Settings | None = None):
    """An incident Ann opened with `incident sev2: checkout fails` on the control issue, its issue filed on the next
    pass, with the alerts connection's settings `incident`."""
    pol_of[:] = [pol]
    pass_(pol, reg, b, led, first=True, incident=incident)
    say(b, led, where, CONTROL, "incident sev2: checkout fails")
    pass_(pol, reg, b, led, incident=incident)
    pass_(pol, reg, b, led, incident=incident)
    (row,) = incidents.incidents(led, source=incidents.PERSON)
    return row


def acts(led: SQLiteLedger, row_id: str) -> list[tuple]:
    """Each word on the incident's row as the record keeps it: rule, verdict, from and to, who."""
    return [(t.rule, t.verdict, t.from_state, t.to_state, t.actor) for t in led.transitions(row_id)
            if t.rule.startswith(incidents.WORD) and t.actor_type == "person"]


@pytest.mark.parametrize("where", ["board", "page"])
def test_incident_sev_name_on_the_control_issue_opens_an_incident_filed_for_ops_with_its_triage_note(pol, reg, b, where):
    led = SQLiteLedger()
    row = opened(pol, reg, b, led, where)
    assert (row.data["name"], row.data["severity"], row.data["by"]) == ("checkout fails", "sev2", tpd.ANN)
    assert acts(led, row.id)[0] == ("incident.word.incident", "proceed", None, "open", tpd.ANN)
    issue = row.data["issue"]
    assert issue and b.issues[issue]["title"] == "Incident: checkout fails"
    assert f"{tpd.ANN} opened this incident." in b.issues[issue]["description"]
    notes = [e["content"] for e in b.timelines[issue] if str(e.get("content", "")).startswith("Triage note:")]
    assert notes and notes[0].startswith(f"Triage note: checkout fails, opened by {tpd.ANN}.")
    found = {i["id"]: i for i in incident_reads.opened(pol, led, T0 + timedelta(minutes=b.clock))}
    assert found[row.id]["issue"] == issue and found[row.id]["severity"] == "sev2"
    if where == "page":
        assert any(str(e.get("content", "")).startswith(PAGE.format(key=CONTROL, word="incident sev2: checkout fails"))
                   for e in b.timelines[CONTROL])


# An alerts connection as a team writes one (connections.yml `alerts`): incidents go to a project, as requests of impact E.
ALERTS = incidents.Settings("grafana", project="Internal product", triage="skills/triage",
                            metadata={"impact": "E", "ledger_kind": "request"})


@pytest.mark.parametrize("conf", [ALERTS, None], ids=["alerts", "no-alerts"])
def test_a_persons_incident_is_filed_in_the_alerts_project_with_its_metadata_and_triage_guide(pol, reg, b, conf):
    """As an alert's is: in the project the alerts connection names, with its metadata, and the note names its triage
    guide; with no alerts connection, the board's own project, no metadata and no guide, as before."""
    posted, real = [], b._write

    def spy(method, parts, data, by):
        if parts == ["api", "issues"] and method == "POST":
            posted.append(data)
        return real(method, parts, data, by)
    b._write = spy
    row = opened(pol, reg, b, SQLiteLedger(), incident=conf)
    issue = row.data["issue"]
    (filed,) = [d for d in posted if d["title"] == "Incident: checkout fails"]
    notes = [e["content"] for e in b.timelines[issue] if str(e.get("content", "")).startswith("Triage note:")]
    if conf is None:
        assert b.issues[issue]["metadata"] == {}
        assert "Your rules name no triage guide." in notes[0]
        return
    assert filed["project_id"] == "p-1"                                # "Internal product", by its name
    assert b.issues[issue]["metadata"] == {"impact": "E", "ledger_kind": "request"}
    assert "Follow the triage guide in `skills/triage`." in notes[0]
    assert "reset or start the server" not in notes[0]                  # the server stays the alert's


@pytest.mark.parametrize("where", ["board", "page"])
@pytest.mark.parametrize("word, then", [("note: the cache is cold", "kept"), ("triaged", "triaging"),
                                        ("resolved - quiet since 10:00", "resolved"), ("fix {seven}", "fix"),
                                        ("closed", "closed")], ids=["note", "triaged", "resolved", "fix", "closed"])
def test_each_act_lands_on_the_incident_as_the_boards_word_would(pol, reg, b, where, word, then):
    """Said on the board or given on the page, each act is the same word on the incident's row, by Ann, and a page
    word's echo carries it to the incident's issue."""
    led = SQLiteLedger()
    row = opened(pol, reg, b, led)
    issue, text = row.data["issue"], word.format(seven=SEVEN)
    before = led.get(row.id).state
    say(b, led, where, issue, text)
    pass_(pol, reg, b, led)
    now = led.get(row.id)
    (rule, verdict, frm, to, who), = acts(led, row.id)[1:]
    assert (rule, verdict, frm, who) == (f"incident.word.{text.split()[0].rstrip(':')}", "proceed", before, tpd.ANN)
    if then == "triaging":
        assert to == now.state == "triaging" and now.data["triaged"]["by"] == tpd.ANN
        assert incidents.untriaged(led) == []
    elif then == "resolved":
        assert to == now.state == "resolved"
    elif then == "fix":
        assert now.data[incidents.FIXES] == [SEVEN]
        assert [f["key"] for f in incident_reads._fixes(led)[row.id]] == [SEVEN]
    elif then == "closed":
        assert b.issues[issue]["status"] == "done"                  # the pass closed its issue on the board
        pass_(pol, reg, b, led)
        assert led.get(row.id).state == "closed" and led.get(row.id).closed is not None
    else:
        assert to == now.state and [t.reason for t in led.transitions(row.id) if t.rule == "incident.word.note"] == \
            ["the cache is cold"]
    if where == "page":
        assert any(str(e.get("content", "")).startswith(PAGE.format(key=issue, word=text.splitlines()[0]))
                   for e in b.timelines[issue])


def test_a_word_from_someone_without_prod_an_edited_one_or_one_that_changes_nothing_is_refused(pol, reg, b):
    led = SQLiteLedger()
    row = opened(pol, reg, b, led)
    issue = row.data["issue"]
    b.say(issue, "triaged", by=DEV)                                   # Dev holds no `prod`
    pass_(pol, reg, b, led)
    refused = [t for t in led.transitions(f"board:{issue}") if t.rule == "incident.word.triaged"]
    assert [t.verdict for t in refused] == ["refuse"] and "without holding `prod`" in refused[0].reason
    assert led.get(row.id).state != "triaging" and not led.get(row.id).data.get("triaged")
    with pytest.raises(words.NoRight, match="needs `prod` in people.yml"):
        words.check(pol, DEV_ID, issue, "triaged", led, CONTROL)
    b.say(issue, "fix WX-404")
    pass_(pol, reg, b, led)
    assert [t.verdict for t in led.transitions(f"board:{issue}") if t.rule == "incident.word.fix"] == ["refuse"]
    with pytest.raises(words.Refused, match="has not read WX-404 yet"):
        words.check(pol, tpd.ANN, issue, "fix WX-404", led, CONTROL)
    b.say(issue, "triaged")
    pass_(pol, reg, b, led)
    with pytest.raises(words.Refused, match="marked triaged already"):
        words.check(pol, tpd.ANN, issue, "triaged", led, CONTROL)
    with pytest.raises(words.Refused, match="no word Mandately reads"):
        words.check(pol, tpd.ANN, SEVEN, "triaged", led, CONTROL)     # not an incident's issue: no incident word


def test_an_issue_filed_under_the_incident_playbook_takes_a_note_and_closed_alone(pol, reg, b):
    led = SQLiteLedger()
    key = b.file("Login is down", "Users cannot sign in.", {"playbook": "incident"}, ANN, status="todo")
    pass_(pol, reg, b, led, first=True)
    for text, why in (("triaged", "takes `note` and `closed`"), ("fix " + SEVEN, "takes `note` and `closed`")):
        with pytest.raises(words.Refused, match=why):
            words.check(pol, tpd.ANN, key, text, led, CONTROL)
    assert words.check(pol, tpd.ANN, key, "note: the identity provider is down", led, CONTROL) == ("note", key)
    words.check(pol, tpd.ANN, key, "closed", led, CONTROL)
    b.say(key, "closed")
    pass_(pol, reg, b, led)
    assert b.issues[key]["status"] == "done"


def test_the_grammar_reads_each_word_and_no_sentence():
    assert incidents.act("note: checked the logs\nthe cache") == ("note", "checked the logs\nthe cache")
    assert incidents.act("**triaged**") == ("triaged", "") and incidents.act("closed.") == ("closed", "")
    assert incidents.act("resolved - quiet now") == ("resolved", "quiet now")
    assert incidents.act("fix wx-5") == ("fix", "WX-5") and incidents.act("fix acme/api#12") == ("fix", "acme/api#12")
    for sentence in ("note", "Note to self", "closed the laptop", "fix", "Fixed it", "fix the cache"):
        assert incidents.act(sentence) is None, sentence
    assert incidents.opening("incident sev2: checkout fails") == ("sev2", "checkout fails")
    assert incidents.opening("incident: db down") == ("", "db down")
    assert incidents.opening("incident review today") is None and incidents.opening("incidents: x") is None
