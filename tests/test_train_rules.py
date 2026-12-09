"""A train's facts as rule rows (STK-4960): the Shipper records what happens at each place of a train on the train's
record (core.trains), core.reactions reads each as a fact (`train_<fact>`), and a lifecycle.yml row says who is asked or
woken. The default pack's first row asks the holders of `ship` for a `repin` once a fix merges on a pinned train whose
release candidate FAILED: the scenario of draft mandately#646 (STK-4901 on 2026-12-04 waited on its failed pin after
STK-4907's fix merged, asked of nobody), there in the Shipper's code (`_fixed`), here a row. A second row, added by a
rules change alone, wakes the Conductor when a train's deploy fails. Through `watch.run_once` with the stand-ins of
tests/test_integrator_shipper.py and tests/test_ship_waits.py; no test touches the network."""
from __future__ import annotations

import json

from mandately import cli
from mandately.core import policy, replay, shipper, trains
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import export
from test_candidate import verdict
from test_departure import depart, run as on_control
from test_integrator_shipper import M, Forge, merged_c, pol, run, with_ship  # noqa: F401 - pol, with_ship: fixtures
from test_replay import checkout_at_head
from test_ship_waits import CONDUCTOR, N, PIN, ROW, UNIT, Crew, asks_on, at, place, word_failed


def fix_filed(board, key: str, names: str, minute: float) -> None:
    """An issue filed as a fix of main (metadata `fixes_main`), naming the repositories it fixes."""
    board.said.append(Event("board", "issue.created", at(minute), key, CONDUCTOR,
                            {"status": "todo", "title": f"Main red: {key}", "metadata": {"fixes_main": names}},
                            id=f"b:{key}"))


def test_a_fix_that_merges_after_the_failed_candidate_asks_the_holders_for_a_repin_once(with_ship):
    """mandately#646's scenario on the default pack's `repin` row: the woken role lands a fix filed with metadata
    `fixes_main`; once it merges, the holders of `ship` are asked for the `repin` on the train's issue, once. A merge
    that fixes another repository asks nothing. The `repin` answers the ask and re-pins the train."""
    pol, board, forge, led = word_failed(with_ship)
    assert [r.key for r in pol.reactions if r.on == "train.fixed"] == ["reactions.repin"]
    for key, names, minute in (("WX-24", "web", 10.2), ("WX-25", "api", 10.4)):
        fix_filed(board, key, names, minute)
    forge.pr(24, 10.6, "4" * 40, issue="WX-24")
    forge.landed(24, 10.8, N, "WX-24")
    run(pol, led, board, forge, 11)
    assert asks_on(board) == []                              # it fixes another repository
    forge.pr(25, 11.2, "5" * 40, issue="WX-25")
    forge.landed(25, 11.4, N, "WX-25")
    run(pol, led, board, forge, 12)
    run(pol, led, board, forge, 13)
    [text] = asks_on(board)
    assert text.startswith("ASK (ship): The release candidate of wx/api at 1111111 FAILED its box check, and its fix "
                           "WX-25 has merged since.")
    assert "`repin`" in text and place(led)["why"].startswith("Waiting for the release candidate: it FAILED")
    [record] = led.rows(kind="train")
    [act] = [t for t in led.transitions(record.id) if t.rule == "train.fixed"]
    assert act.data["reaction"] == "repin" and act.data["place"] == "wx/api"
    board.say(14, "repin")
    run(pol, led, board, forge, 15)
    assert place(led)["why"] == "Re-pinned to 2222222 by ann: a new `ship` ships it."
    run(pol, led, board, forge, 16)                          # the row's next pass: its fact is over, so is its ask
    [ask] = [r for r in led.rows(kind="ask") if r.data.get("rule") == "train.fixed"]
    assert (ask.state, ask.closed) == ("moved", at(16)) and len(asks_on(board)) == 1     # asked once


DEPLOY_ROW = ("  deploy: {when: [train_deploy_failed], then: wake Conductor, why: its deploy failed, title: Failed deploy,\n"
              "           does: \"Wakes the Conductor on a train whose deploy failed.\"}\n")


def test_a_second_row_added_by_a_rules_change_alone_wakes_the_conductor_on_a_failed_deploy(pol, tmp_path):
    """A rules change alone, no engine change: a row on `train_deploy_failed` wakes the Conductor on the train's issue,
    once, with the Shipper's own line; the holders are still asked to roll back or forward, as before."""
    lifecycle = tmp_path / ".mandately" / "lifecycle.yml"
    lifecycle.write_text(lifecycle.read_text().replace("\nreactions:\n", "\nreactions:\n" + DEPLOY_ROW, 1))
    pol = policy.load(tmp_path / ".mandately")
    assert [r.key for r in pol.reactions if r.on == "train.deploy_failed"] == ["reactions.deploy"]
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, state="failure", began=11)
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    run(pol, led, board, forge, 17)
    assert board.woken == [("WX-21", CONDUCTOR.id, "The deploy of wx/api at 1111111 failed.")]
    assert [t for _, t, _ in board.comments if t.startswith("ASK (ship): The deploy of wx/api at 1111111 failed.")]
    [record] = led.rows(kind="train")
    [fact] = [t for t in led.transitions(record.id) if t.rule == trains.FACT and t.data["fact"] == "deploy_failed"]
    assert (fact.data["place"], fact.data["issue"]) == ("wx/api", "WX-21")
    [act] = [t for t in led.transitions(record.id) if t.rule == "train.deploy_failed"]
    assert act.data["reaction"] == "deploy" and act.reason == ("Woke Conductor: The deploy of wx/api at 1111111 "
                                                               "failed.")


def test_a_departure_that_ends_keeps_its_record_and_how_it_ended_and_the_export_carries_them(with_ship, tmp_path):
    """The departure's record (its `asking:` mark, deleted when it ends) is a row of its own from its first pass, closed
    with how it ended (`asked`, once every release candidate passed and its ask is posted) and the facts it read; the
    mark goes as before. The signed export carries the row and its entries."""
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    on_control(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    rid = trains.DEPARTURE + f"{shipper.DEPARTURE}{at(7).isoformat()}"
    row = led.get(rid)
    assert (row.kind, row.state, row.closed, row.data["via"]) == ("train", "waiting", None, "departure")
    assert row.data["record"]["pins"] == {"wx/api": M} and row.data["record"]["named"] == ["WX-21"]
    verdict(led, UNIT, True, 10)
    on_control(pol, led, board, forge, 11)
    assert [t for t in asks_on(board) if t.startswith("ASK (ship): Merged work waits")] and led.marks(shipper.ASKING) == {}
    row = led.get(rid)
    assert (row.state, row.outcome, row.closed) == ("asked", "asked", at(11))
    assert row.data["ended"] == {"outcome": "asked", "at": at(11).isoformat(), "why": shipper.POSTED}
    assert [t.data["fact"] for t in trains.facts(row, led)] == ["passed"]
    assert [t.rule for t in led.transitions(rid)] == [trains.DECIDED, trains.FACT, trains.ENDED]
    export.write(led, tmp_path / "export", "wexby-labs", now=at(12))
    body = json.loads((tmp_path / "export" / export.BODY).read_text())
    [kept] = [r for r in body["rows"] if r["id"] == rid]
    assert kept["outcome"] == "asked" and kept["data"]["record"]["pins"] == {"wx/api": M}
    assert [e["rule"] for e in body["chain"] if e.get("row_id") == rid] == [trains.DECIDED, trains.FACT, trains.ENDED]


def recorded_trains(with_ship):
    """A pinned train whose release candidate FAILED, fixed and re-pinned by ann: its record, closed `re-pinned`."""
    pol, board, forge, led = word_failed(with_ship)
    fix_filed(board, "WX-25", "api", 10.4)
    forge.pr(25, 11.2, "5" * 40, issue="WX-25")
    forge.landed(25, 11.4, N, "WX-25")
    run(pol, led, board, forge, 12)
    board.say(14, "repin")
    for minute in (15, 16):
        run(pol, led, board, forge, minute)
    return pol, led


def test_a_train_keeps_its_decisions_the_facts_they_read_and_its_outcome_by_whose_word(with_ship):
    """Each decision once, when it changes (the wait on the check, then on its FAIL, is one), with the facts it read;
    the outcome on the train's record, closed with it. The `repin` keeps a record of its own while its check runs."""
    pol, led = recorded_trains(with_ship)
    record, repin = sorted(led.rows(kind="train"), key=lambda r: r.opened)
    assert (record.id, record.data["train"]) == ("mandately:record/b:6", "mandately:train/b:6")
    assert (repin.id, repin.state, repin.data["record"]["kind"]) == ("mandately:departure/b:14#repin:wx/api", "waiting",
                                                                     "repin")
    decided = [(t.at, t.data["decision"], t.data["on"], t.data["facts"]) for t in led.transitions(record.id)
               if t.rule == trains.DECIDED]
    assert decided == [(at(7), "waited", "candidate", {"state": "riding", "facts": ["ship"]}),
                       (at(9), "woke", "failed", {"state": "stopped", "waits": True,
                                                  "checks": {"candidate: box check": "failed"},
                                                  "facts": ["ship", "failed"]}),
                       (at(15), "re-pinned", "", {"state": "stopped", "checks": {"candidate: box check": "failed"},
                                                  "facts": ["ship", "failed", "repin"]})]
    assert (record.state, record.outcome) == ("re-pinned", "re-pinned")
    ended = record.data["ended"]
    assert (ended["outcome"], ended["by"], ended["word"], ended["checks"]) == (
        "re-pinned", "ann", "b:6", {"wx/api": [{"check": "candidate: box check", "result": "failed",
                                                "detail": "the release candidate failed on a test box at 1111111"}]})


FAILED_ROW = ("  failed: {when: [train_failed], then: wake Conductor, why: its candidate failed, title: Failed candidate,\n"
              "           does: \"Wakes the Conductor on a train whose release candidate failed.\"}\n")


def test_the_replay_s_train_reader_gives_the_same_decisions_old_against_new_on_recorded_trains(with_ship, tmp_path,
                                                                                                capsys):
    """`mand replay --table trains` on a signed export holding a recorded train: each decision read again by each
    side's `decision` from the move it records, each fact with each row that reads it, and the outcome, the same on
    both sides at the same code."""
    pol, led = recorded_trains(with_ship)
    rules = tmp_path / ".mandately"
    lifecycle = rules / "lifecycle.yml"
    lifecycle.write_text(lifecycle.read_text().replace("\nreactions:\n", "\nreactions:\n" + FAILED_ROW, 1))
    export.write(led, tmp_path / "export", "wexby-labs", now=at(20))
    copy, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    got = {d["record"]: d for d in replay.TABLES["trains"](policy.load(rules), copy)}
    verdicts = [d["verdict"] for d in got.values()]
    assert {"waited candidate", "woke failed", "re-pinned", "fact failed", "fact repin", "fact ship"} <= set(verdicts)
    assert [d for d in got.values() if d["row"] == "reactions.failed"][0]["verdict"].startswith("failed WX-21: ")
    assert got["mandately:record/b:6 mandately:record/b:6#ended"]["verdict"] == "re-pinned"
    assert got["mandately:record/b:6 mandately:record/b:6#ended"]["holds"]["by"] == "ann"
    repo, sha = checkout_at_head(tmp_path)
    code = cli.main(["replay", str(tmp_path / "export"), "--table", "trains", "--at", sha, "--code", str(repo),
                     "--rules", str(rules), "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["differences"] == [] and out["records"] == len(got) == 9, out


def before_trains(pkg) -> None:
    """The copy as a commit before STK-4960 that reads a table with its own replay.py: its engine has no `train` kind,
    so its Row refuses one, and its own `load` keeps every row of the export."""
    for name, was, now in (("ledger.py", ', "doctor", "train")', ', "doctor")'),
                           ("replay.py", 'known = set(getattr(side_ledger, "KINDS", ()))', "known = set()")):
        f = pkg / "core" / name
        assert was in f.read_text(), (name, was)
        f.write_text(f.read_text().replace(was, now, 1))


def test_stk_4971_a_side_before_trains_loads_an_export_holding_train_records_and_reads_its_own_tables(
        with_ship, tmp_path, capsys):
    """A team's export of 6 December 2026 held its first train records; `mand replay --table ship` at 118a53d17 (just
    before STK-4960) stopped on them, "row kind 'train' is not one of ...", as did every table that
    commit reads with its own replay.py. The recorded trains are left out of such a side, their entries kept: its own
    tables read the same, and `trains` reads each record on the new side alone."""
    _, led = recorded_trains(with_ship)
    export.write(led, tmp_path / "export", "wexby-labs", now=at(20))
    repo, sha = checkout_at_head(tmp_path, before_trains)

    def replayed(table: str) -> tuple[int, dict]:
        code = cli.main(["replay", str(tmp_path / "export"), "--table", table, "--at", sha, "--code", str(repo),
                         "--rules", str(tmp_path / ".mandately"), "--json"])
        got = capsys.readouterr()
        assert got.out.strip(), got.err                     # before: "could not read the ship table: ValueError"
        return code, json.loads(got.out)

    code, ship = replayed("ship")
    assert code == 0 and ship["differences"] == [] and ship["records"] > 0, ship    # the train's own `ship` row
    code, loop = replayed("loop")
    assert code == 0 and loop["differences"] == [], loop
    code, kept = replayed("trains")
    assert code == 1 and kept["same"] == 0 and len(kept["differences"]) == kept["records"] > 0, kept
    assert all(d["old"] is None and d["new"] for d in kept["differences"]), kept
