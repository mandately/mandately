"""A person's `release` gets one answer on the issue (STK-3326).

The control plane answered a `release` at once, in three notes: `Released STK-3191. Each starts inside a window, in
class order, within WIP (recorded).` (cp/intake.py:1838), `Consent at release (sha256 ...); this binds, later edits
to the description do not:` with each bound (release_guard take_preapproval, through cp/intake.py:1173 `preapprove`),
and, from its admission, `Admitted: class standard, type product, window open; the squad has it.` (STK-3191, 11
November 2026, 13:09Z to 13:11Z). Mandately posted nothing: STK-3302's `release` at 21:15:45Z on 12 November was
followed by nothing for 70 minutes, and only a release by delegation was said (core/delegation.py `_release`). Here
one note carries the same facts: the word was read, the class it is admitted in, and the consent it bound. It mentions
nobody, and comes once per release.

Through `watch.run_once` on test_delegation.py's board in memory (the class table reads metadata `class`)."""
from __future__ import annotations

import hashlib

from conftest import no_filing
from mandately.core import intake
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_class_word import say, with_classes
from test_delegation import ANN, BO, Board, rules, run

BLOCK = "scope: wexby/api:src/\\*\nscope: wexby/api:tests/\\*\nkeys: none\nvisual: the export page, unchanged"


def notes(b: Board, ref: str) -> list[tuple[str, list]]:
    return [(text, mention) for r, text, mention in b.posted if r == ref and text.startswith("Released ")]


def test_a_persons_release_is_answered_once_with_its_class_and_the_consent_it_bound(tmp_path):
    """STK-3302 and STK-3191: the word was read, the class it is admitted in, and each bound of the consent taken at
    the release, with its digest. Once: a later pass, or another `release` on work released already, posts nothing."""
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, "C", consent_block=BLOCK)
    say(b, 1, "release", BO)
    run(pol, led, b, 2, first=True)
    digest = hashlib.sha256(BLOCK.encode()).hexdigest()[:12]
    assert notes(b, "WX-1") == [(
        f"Released WX-1 on {BO}'s `release`. It is admitted as standard work: it starts in class order, within the "
        "WIP. `hold` stops it.\n"
        f"Consent at release (sha256 `{digest}`), which binds; later edits to the description do not:\n"
        "- scope: wexby/api:src/*\n- scope: wexby/api:tests/*\n- keys: none\n"
        "- visual: the export page, unchanged", [])]
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule == intake.RELEASED]
    assert t.reason == f"{BO}'s `release` is answered on WX-1."
    run(pol, led, b, 3)
    say(b, 4, "release", ANN)                               # released already: no second answer
    run(pol, led, b, 5)
    assert len(notes(b, "WX-1")) == 1


def test_a_release_that_names_issues_or_is_said_on_an_ask_is_answered_on_each_issue_it_released(tmp_path):
    pol = with_classes(tmp_path, "words:\n  expedite: {command: release, class: expedite}\n")
    b, led = Board(), SQLiteLedger()
    for key in ("WX-1", "WX-2", "WX-3", "WX-4"):
        b.file(key, 0, "C")
    b.file("WX-9", 0, "C", parent="WX-4", metadata={"ledger_kind": "ask"})
    say(b, 1, "release WX-2 WX-3")
    say(b, 2, "expedite", ref="WX-9", parent="WX-4", metadata={"ledger_kind": "ask"})
    run(pol, led, b, 3, first=True)
    assert notes(b, "WX-1") == [] and notes(b, "WX-9") == []
    (two,) = notes(b, "WX-2")
    assert two[0].startswith(f"Released WX-2 on {ANN}'s `release`, said on WX-1. It is admitted as standard work")
    assert two[0].endswith("It had no `## Consent` block at release: your rules alone bound its changes.")
    assert len(notes(b, "WX-3")) == 1
    (four,) = notes(b, "WX-4")
    assert four[0].startswith(f"Released WX-4 on {ANN}'s `expedite`, said on WX-9. It is admitted as expedite work")


def test_a_bare_release_on_the_control_issue_is_a_lever_and_a_release_with_writes_off_is_recorded_unposted(tmp_path):
    from datetime import timedelta
    from mandately.core import watch
    from test_delegation import T0
    pol, b, led = no_filing(rules(tmp_path)), Board(), SQLiteLedger()     # not about the filing check
    b.file("WX-1", 0, "C")
    b.file("WX-5", 0, "C")
    for minutes, said in ((1, ""), (2, "release"), (4, "release WX-1")):
        if said:
            say(b, minutes, said, ref="WX-5")
        watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=minutes + 1),
                       control_issue="WX-5")
    assert notes(b, "WX-5") == [] and len(notes(b, "WX-1")) == 1     # the lever, then a release that names WX-1
    b.file("WX-2", 5, "C")
    b.writes = False
    say(b, 6, "release", ref="WX-2")
    run(pol, led, b, 7)
    assert notes(b, "WX-2") == [] and [t.rule for t in led.transitions("board:WX-2")].count(intake.RELEASED) == 1
