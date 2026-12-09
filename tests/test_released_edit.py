"""STK-4147: an edit to a released request's description outside its `## Consent` block runs no filing check again,
and `brief` still names the consent its release bound.

On STK-3237 (released 2026-11-17, consent sha256 `29803238ced1`), the Conductor edited only the description's first
line, twice, on 2026-11-24: each edit posted a fresh "is filed without what the `change` playbook's template names"
note asking for box checks, and `brief` named no consent from the first edit on, though the block was byte for byte the
one bound. The control plane read a request's filing only while its row was `filed` (cp/intake.py:1015
`consent_route`); the release note's digest says the block is the one bound (core.brief `dated`).

The notes came on a person's comment after the edit (07:19:24 and 07:28:45, by the releaser): any event read the whole filing
of the released work again, and the version had changed. Through the real Multica connection on a board in memory, on
the team's `filing` rows (no `before_rule` row): WX-7, class C, filed whole, released by Ann, started by the agent;
then the agent edits its first line and its metadata loses the playbook a full check names, and Ann comments."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from fake_http import MEMBERS, T0, WS, Fake, entry, issue, multica_routes
from mandately.adapters import multica
from mandately.core import brief, engine, intake, policy, tools, watch
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = "ann@wexby.example"
BLOCK = "\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n"
FIRST = "Ready to release (impact C)" + BLOCK
EDITED = "Waits on: Ann: the running cost. Released (impact C)" + BLOCK
FILED = [entry("g1", 0, "member", "u-ann", "created"), entry("g2", 2, "member", "u-ann", content="release")]
STARTED = [entry("g4", 5, "member", "u-ann", "assignee_changed", details={"to_id": "a-claude", "to_type": "agent"}),
           entry("g5", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]
EDIT = [entry("g6", 20, "agent", "a-claude", "description_updated"),
        entry("g7", 30, "member", "u-ann", content="Thanks, the eval reads right.")]
PLAYBOOK = {"playbook": "change"}


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-claude, mandately@wexby.example]\n")
    rows = (d / "selection.yml").read_text()
    old = rows[rows.index("  - {when: [before_rule, item"):rows.index("  - {when: [item, released_with_parent]")]
    (d / "selection.yml").write_text(rows.replace(old, ""))         # the team's rows: no `before_rule`
    return policy.load(d)


def connect(tl: list[dict], description: str, metadata: dict | None = None) -> tuple[multica.MulticaBoard, Fake]:
    last = max((multica._ts(e["created_at"]) - T0).total_seconds() / 60 for e in tl)
    one = issue("WX-7", last, created=0, labels=[{"name": "impact-c"}], description=description,
                metadata=PLAYBOOK if metadata is None else metadata)
    fake = Fake({**multica_routes(), "/api/issues": lambda q: {"issues": [one] if q.get("offset") == "0" else []},
                 f"/api/workspaces/{WS}/members": [*MEMBERS, {"user_id": "u-mand", "email": "Mandately@Wexby.example",
                                                              "name": "Mandately"}],
                 "/api/issues/WX-7": one, "/api/issues/WX-7/timeline": tl, "/api/issues/WX-7/task-runs": []})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=True,
                                transport=fake), fake


def notes(fake: Fake) -> list[str]:
    return [body["content"] for method, p, _, body in fake.sent
            if method == "POST" and p == "/api/issues/WX-7/comments"]


def test_a_released_requests_first_line_edit_posts_no_filing_note_and_brief_keeps_its_consent(pol):
    led = SQLiteLedger()
    b, fake = connect(FILED, FIRST)
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=3))
    (released,) = [n for n in notes(fake) if n.startswith("Released WX-7")]
    assert intake.BOUND_LINE.search(released) and led.get("board:WX-7").data[intake.CHECKED]["parts"] == []
    note = entry("g3", 3, "member", "u-mand", content=released)         # the watch's note, as the board shows it
    tl = [*FILED, note, *STARTED, *EDIT]
    b, fake = connect(tl, EDITED, {})
    watch.run_once(pol, led, b, now=T0 + timedelta(minutes=60))
    row = led.get("board:WX-7")
    assert engine.started(row.id, pol, led) and row.data[intake.FIRST_LINE] == EDITED.split("\n")[0]
    assert not [n for n in notes(fake) if "is filed without" in n]
    assert not [t for t in led.transitions(row.id) if t.rule == intake.INCOMPLETE]
    assert intake.filing(row, pol, led) is None
    assert row.consent["description"] == "scope: wexby/api:src/*\nkeys: none"     # what the merge check reads
    for ledger in (led, None):              # with the watch's ledger, and from the board alone (an agent's run)
        now, _ = connect(tl, EDITED)
        _, replayed = brief.read(now, "WX-7", pol, ledger=ledger)
        assert engine.consent_of("WX-7", pol, replayed).scope == (("wexby/api", "src/*"),)
        ctx = tools.Context(policy=pol, board=now, repo="wexby/api", on=True, ledger=ledger)
        assert tools._brief(ctx, {"issue": "WX-7"}).data["consent"]["scope"] == ["wexby/api:src/*"]


def test_a_block_changed_after_the_release_still_binds_nothing_from_the_board_alone(pol):
    """The digest is the bound block's: a block edited after the release is not it, so the board alone names none, as
    STK-3854 reads it, while the watch's ledger keeps the one bound."""
    led = SQLiteLedger()
    b, fake = connect(FILED, FIRST)
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=3))
    (released,) = [n for n in notes(fake) if n.startswith("Released WX-7")]
    tl = [*FILED, entry("g3", 3, "member", "u-mand", content=released), *STARTED, *EDIT]
    wider = EDITED.replace("src/*", "*")
    watch.run_once(pol, led, connect(tl, wider)[0], now=T0 + timedelta(minutes=60))
    for ledger, scope in ((led, ["wexby/api:src/*"]), (None, None)):
        ctx = tools.Context(policy=pol, board=connect(tl, wider)[0], repo="wexby/api", on=True, ledger=ledger)
        assert tools._brief(ctx, {"issue": "WX-7"}).data["consent"]["scope"] == scope
    # a note by anyone but the watch's account binds nothing
    forged = [*FILED, entry("g3", 3, "member", "u-dev", content=released), *STARTED, *EDIT]
    ctx = tools.Context(policy=pol, board=connect(forged, EDITED)[0], repo="wexby/api", on=True, ledger=None)
    assert tools._brief(ctx, {"issue": "WX-7"}).data["consent"]["scope"] is None
