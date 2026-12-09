"""What follows a close on landing (STK-3042 B48): one note on the issue saying what closed it, and the board comments
its metadata names as learnings resolved, as lifecycle.yml's `learnings` row says. Through `watch.run_once` on
test_closing.py's board and forge in memory, with the comments and resolves recorded."""
from __future__ import annotations

import shutil

import pytest

from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import PolicyError, load
from test_closing import ANN, PACKS, Board, Forge, change, ev, filed, run


class Noting(Board):
    capabilities = Board.capabilities | frozenset({"issues"})
    def __init__(self, events, refuse_note=0, refuse_resolve=()) -> None:
        super().__init__(events)
        self.notes: list[tuple[str, str]] = []
        self.resolved: list[str] = []
        self.refuse_note, self.refuse_resolve = refuse_note, set(refuse_resolve)

    def comment(self, ref, text, mention=()):
        if self.refuse_note:
            self.refuse_note -= 1
            raise RuntimeError("503 from the board")
        self.notes.append((ref, text))
        return f"c{len(self.notes)}"

    def resolve_comment(self, comment):
        if comment in self.refuse_resolve:
            raise RuntimeError("404 from the board")
        self.resolved.append(comment)


def pol_with(tmp_path, learnings: str | None = "  metadata: learnings\n"):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, mandately@wexby.example]\n")
    if learnings is not None:
        (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "learnings:\n" + learnings)
    return load(d)


def test_a_close_on_landing_says_what_closed_it_once(tmp_path):
    """The control plane's notes: "Landed: <repo>#N as <sha> on main." on an item, "Closed: finished work." on a
    request whose items all closed."""
    pol, led = pol_with(tmp_path, None), SQLiteLedger()
    board, forge = Noting(filed("WX-7")), Forge(change(41, "WX-7", 10, 60))
    run(pol, led, board, forge, 70, first=True)
    run(pol, led, board, forge, 80)
    run(pol, led, board, forge, 190)                     # the quiet time after its last item closed (STK-3449)
    run(pol, led, board, forge, 200)
    assert sorted(board.notes) == [("WX-1", "Closed: finished work. Every item under it is closed, its work landed, "
                                            "and nothing on it is open."),
                                   ("WX-7", "Landed: wexby/api#41 as 0000041 on main.")]


def test_a_note_the_board_refused_is_posted_on_the_next_pass(tmp_path):
    pol, led = pol_with(tmp_path, None), SQLiteLedger()
    board, forge = Noting(filed("WX-7", "WX-8"), refuse_note=1), Forge(change(41, "WX-7", 10, 60))
    r = run(pol, led, board, forge, 70, first=True)
    assert board.moved == ["WX-7"] and board.notes == [] and any("WX-7" in f for f in r.unfiled)
    run(pol, led, board, forge, 80)
    assert board.notes == [("WX-7", "Landed: wexby/api#41 as 0000041 on main.")]


def test_a_close_resolves_the_comments_its_learnings_name_once(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    events = filed("WX-7", "WX-8")
    events.append(ev("issue.edited", 2.5, "m1", "WX-7", metadata={"learnings": "c-11, c-12"}, action="metadata"))
    board, forge = Noting(events, refuse_resolve={"c-12"}), Forge(change(41, "WX-7", 10, 60))
    run(pol, led, board, forge, 70, first=True)
    run(pol, led, board, forge, 80)
    assert board.resolved == ["c-11"]
    assert board.notes == [("WX-7", "Landed: wexby/api#41 as 0000041 on main. Resolved the comments its learnings "
                                    "name: c-11. Could not resolve: c-12.")]       # one note, as the close's


def test_without_the_row_no_comment_is_resolved(tmp_path):
    pol, led = pol_with(tmp_path, None), SQLiteLedger()
    events = filed("WX-7", "WX-8")
    events.append(ev("issue.edited", 2.5, "m1", "WX-7", metadata={"learnings": "c-11"}, action="metadata"))
    board, forge = Noting(events), Forge(change(41, "WX-7", 10, 60))
    run(pol, led, board, forge, 70, first=True)
    assert board.resolved == [] and pol.learnings_key is None


def test_a_mistake_in_the_row_names_its_key(tmp_path):
    with pytest.raises(PolicyError, match="lifecycle.yml: `learnings` takes `metadata`, the metadata key that names "
                                          "the comments a close resolves"):
        pol_with(tmp_path, "  metadata: 3\n")


def test_multica_resolves_a_comment_by_its_id():
    from mandately.adapters.base import WritesOff
    from fake_http import WS, board as multica_board
    b, fake = multica_board(writes=True)
    b.resolve_comment("c-11")
    assert fake.sent == [("POST", "/api/comments/c-11/resolve", {"workspace_id": WS}, {})]
    with pytest.raises(WritesOff):
        multica_board()[0].resolve_comment("c-11")
