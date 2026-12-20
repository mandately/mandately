"""STK-5801: an ask the `ask` tool files as the work's own sub-issue goes into the work's `after` in the same call
(core.tools `_ask_posted`, core.heals `after_with`). A wait written through the tools that names the ask is written as
that ask (core.waits `write`, STK-6056), which its answer ends; one written on the board in words alone holds nothing,
and the holder is told so once. Before, the tool filed the ask, the agent wrote a wait naming it, and only the heal
`after own` moved it into `after` after an `own_item_waits` finding: 11 times in the 14 days to 2026-12-14, each the
next ask in a chain.

Through `watch.run_once` on test_afterlift.py's board in memory, with the default pack's rules and register, and the
real `ask` and `note` tools on the same board. Every key here is generated from a seed: a project prefix and numbers no
listed time used; every name and time is made up."""
from __future__ import annotations

import random
from datetime import timedelta

import pytest

from mandately.core import tools, waits as core_waits
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_afterlift import LINE, Wakes, a_pass, lifts, pol  # noqa: F401 - `pol` is the fixture
from test_intake import AGENT, ANN, T0, ev, filed, mins

ASK = {"kind": "decide", "question": "Mould the roof in one piece?", "why": "The roof decides the box size.",
       "options": [{"reply": "one", "does": "one piece, the bigger box"},
                   {"reply": "two", "does": "two pieces, the smaller box"}],
       "recommended": "one", "if_no_answer": "the build waits for the roof."}


def keys(seed: int) -> tuple[str, str, str, int]:
    """A made-up project prefix, its request and item keys, and the number its board files the next issue at."""
    rnd = random.Random(seed)
    prefix = "".join(rnd.choice("BCDFGHJKLMNPQRTVWXZ") for _ in range(rnd.randint(2, 4)))
    n = rnd.randint(10, 9000)
    return prefix, f"{prefix}-{n}", f"{prefix}-{n + rnd.randint(1, 9)}", n + rnd.randint(20, 90)


class Asking(Wakes):
    """test_afterlift.py's board that also files an issue (its key the next of `nxt`), sets an issue's metadata and
    lists an issue's sub-issues, each as the board then shows it in its events, as a board connection sends them: an
    edit carries the issue's whole metadata. `refuse_meta`: its metadata writes fail, as a board's can."""
    capabilities = Wakes.capabilities | frozenset({"issues", "inbox"})

    def __init__(self, events, prefix: str, nxt: int, refuse_meta: bool = False) -> None:
        super().__init__(events)
        self.prefix, self.nxt, self.refuse_meta, self.now = prefix, nxt, refuse_meta, T0
        self.filed: list[dict] = []
        self.meta: list[tuple[str, dict]] = []
        self.md: dict[str, dict] = {e.ref: dict(e.data.get("metadata") or {}) for e in events
                                    if e.kind == "issue.created"}
        self.parent: dict[str, str] = {e.ref: e.data["parent"] for e in events if e.data.get("parent")}

    def _at(self):
        """A write's time: a second after the board's last event, and never before the tool's call (`now`)."""
        return max([e.at + timedelta(seconds=1) for e in self.held] + [self.now])

    def history(self, ref):
        return [e for e in self.held if e.ref.upper() == ref.upper()]

    def children(self, ref):
        return [{"key": k, "metadata": dict(self.md.get(k) or {})} for k, p in self.parent.items() if p == ref]

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        key = f"{self.prefix}-{self.nxt + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "assignee": assignee, "parent": parent})
        self.md[key], self.parent[key] = dict(metadata or {}), parent
        self.held.append(Event("board", "issue.created", self._at(), key, Actor("mandately", "Mandately", "bot"),
                               {"title": title, "status": "todo", "metadata": dict(metadata or {}), "labels": [],
                                "parent": parent, "assignee": assignee, "assignee_type": "person"},
                               id=f"{key}:created"))
        return key

    def comment(self, ref, text, mention=()):
        cid = super().comment(ref, text, mention)
        self.held.append(Event("board", "issue.comment", self._at(), ref, AGENT, {"text": text}, id=f"{ref}:{cid}"))
        return cid

    def set_metadata(self, ref, metadata):
        if self.refuse_meta:
            raise RuntimeError("503 from the board")
        self.meta.append((ref, dict(metadata)))
        self.md[ref] = {**self.md.get(ref, {}), **metadata}
        self.held.append(Event("board", "issue.edited", self._at(), ref, AGENT,
                               {"metadata": dict(self.md[ref]), **({"parent": self.parent[ref]}
                                                                   if ref in self.parent else {})},
                               id=f"{ref}:meta{len(self.meta)}"))

    def close_issue(self, ref, status=None):
        self.held.append(Event("board", "issue.status", self._at(), ref, Actor("mandately", "Mandately", "bot"),
                               {"from": "todo", "to": "done"}, id=f"{ref}:closed"))
        return True


def work(pol, seed: int, after: str = "", refuse_meta: bool = False):
    """Request R and its item I, held by the agent and released by Bo; I's `after` holds `after` (with `{R}` and
    `{prefix}` filled in; `{R}9` an open issue of its own). (board, ledger after a first pass, prefix, R, I)."""
    prefix, req, it, nxt = keys(seed)
    other, after = "{R}9" in after, after.format(R=req, prefix=prefix)
    board = Asking([*([filed(f"{req}9", 0.5, "a0", LINE)] if other else []), filed(req, 0, "a1", LINE),
                    filed(it, 1, "a2", LINE, parent=req, assignee=AGENT.id, assignee_type="agent",
                          metadata={"after": after} if after else {}),
                    ev("issue.comment", 2, it, "a3", text="release")], prefix, nxt, refuse_meta)
    led = SQLiteLedger()
    a_pass(pol, led, board, 5, first=True)
    return board, led, prefix, req, it


def ctx(pol, board, n: float) -> tools.Context:
    """The tools as an agent's run on the board reaches them at minute `n`: no watch's ledger, writes on."""
    board.now = mins(n)
    return tools.Context(policy=pol, board=board, on=True, now=mins(n))


def wait(board, ref: str, words: str, n: float) -> None:
    """A raw mark write of `waiting_on` on `ref`, as `multica issue metadata set` makes it: no tool reads it."""
    board.md[ref] = {**board.md.get(ref, {}), "waiting_on": words}
    board.said(ev("issue.edited", n, ref, f"w{n}", AGENT, metadata=dict(board.md[ref]),
                  **({"parent": board.parent[ref]} if ref in board.parent else {})))


def step(pol, led, board, n: float):
    """A pass at minute `n`; the board's own writes in it (an ask issue closed) are timed at `n`."""
    board.now = mins(n)
    return a_pass(pol, led, board, n)


def ask(pol, board, it: str, n: float, part: int = 1) -> tools.Result:
    r = tools._ask(ctx(pol, board, n), {"issue": it, **ASK, "question": f"Mould part {part} in one piece?"})
    assert not r.error, r.text
    return r


def waits(pol, board, it: str, said: str, how: str, n: float) -> tools.Result | None:
    """`said` as `it`'s wait at minute `n`: a raw mark write (12 of the 13 times wrote it so), or the end note's
    `waits_on`."""
    if how == "raw":
        return wait(board, it, said, n)
    r = tools._note(ctx(pol, board, n), {"issue": it, "summary": "Asked Ann about the mould.", "waits_on": said})
    assert not r.error, r.text
    return r


SEEDS = [(3, ""), (17, "{R}"), (2026, "{prefix}-1, 2027-01-04")]     # what its `after` held: nothing, its request
WAITS = ["{ask}", "{ask} (Ann)", "Ann's answer on {ask}, then the roof's mould", "{ask}, then Bo's new key"]
CASES = [*[("chain", seed, held, words, how) for seed, held in SEEDS for words in WAITS for how in ("raw", "note")],
         *[("refused", 7, "", "Ann's answer on {ask}, then {part}", how) for how in ("raw", "note")],
         ("on the work", 11, "", "", ""), ("cancelled", 19, "", "", ""), ("closes after", 23, "{R}9", "", ""),
         ("words", 29, "", "Ann's pick of the covers", "raw")]
CAME = "This item came after {keys}, which {have} closed. It waits on nothing now: pick it up."
WORDS = ("This item waited on \"{words}\", which names nothing that ends it, so it holds nothing: Mandately ends a "
         "wait when what it opens with happens (answered WX-9, released WX-7, closed WX-7, merged WX-7, live WX-7, or a "
         "day). It "
         "waits on nothing now: pick it up, or write what it waits on now.")


@pytest.mark.parametrize("case, seed, held, words, how", CASES)
def test_an_ask_the_tool_files_is_in_its_works_after_so_no_wait_naming_it_is_a_finding_and_its_close_wakes_once(
        pol, case, seed, held, words, how):
    """`chain`, the 13 comebacks' shape: each the next ask in a chain, with a wait naming it (12 of 13 with a person
    beside it, the mark left standing). The tool puts each ask in its work's `after` in the same call, behind what it
    held (its own request, which it drops; or an issue the ledger does not hold and a day, which `set date` moves), and
    `note`'s wait is written as that ask (`answered <key>: <words>`), which its answer ends, with no `after` again. Each
    answer wakes the asker once: before, the reply (core.asks `woken`), the lift of the ask's `after` and of the wait
    naming it (core.reactions `_after`, `_wait_answered`) woke it three times for one answer. A raw wait in words is
    written so on the next pass (core.waits `rewrite`), as each names the ask, and holds as `note`'s does (STK-6056).
    `refused`: the board refuses the `after` write. The ask stays posted, once, and the answer says to name it in the
    note's wait; that wait, `note`'s or a raw one the next pass writes so, holds the work on the ask until it is
    answered.
    `words`: a raw wait that names nothing that ends it stays words, holds nothing and is said once to its holder.
    `on the work`: a person's own work is asked on it, so there is no ask issue and its `after` stays.
    `cancelled`: a person closed the ask's issue with no reply (core.asks `closed_on_board`), which woke nobody, so its
    close lifts the work as any issue's, once. `closes after`: an issue its `after` held closes after the answer; that
    close is the last, so it wakes the holder once more."""
    if case == "on the work":
        prefix, req, it, nxt = keys(seed)
        board = Asking([filed(req, 0, "a1", LINE), filed(it, 1, "a2", LINE, parent=req, assignee=ANN,
                                                         assignee_type="person"),
                        ev("issue.comment", 2, it, "a3", text="release")], prefix, nxt)
        a_pass(pol, SQLiteLedger(), board, 5, first=True)
        r = ask(pol, board, it, 6)
        assert r.data["on"] == it and board.filed == [] and board.meta == [] and "after" not in r.data
        return
    board, led, prefix, req, it = work(pol, seed, after=held, refuse_meta=case == "refused")
    if case == "words":
        waits(pol, board, it, words, how, 6)
        for m in (8, 20, 35):
            step(pol, led, board, m)
        assert [w for w in board.woken if w[:2] == (it, AGENT.id)] == [(it, AGENT.id, WORDS.format(words=words))]
        assert led.get(f"board:{it}").data["metadata"]["waiting_on"] == words
        assert core_waits.held(led.get(f"board:{it}"), pol, led, "2026-11-16") is None
        return
    n, asked, woken = 6.0, [], []
    for i in range(2 if case == "chain" else 1):
        held = board.md[it].get("after", "").strip(", ")       # as the board holds it now: `set date` moves a day
        r = ask(pol, board, it, n, i + 1)
        child = r.data["on"]
        assert child.startswith(f"{prefix}-") and board.filed[i]["parent"] == it
        if case == "refused":
            assert len(board.filed) == 1 and [ref for ref, *_ in board.posted if ref == child] == [child]
            assert r.data["after_unset"] == "503 from the board" and board.meta == []
            assert (f"The board did not take {child} into {it}'s `after` (503 from the board); name it in your "
                    f"note's `waits_on` (answered {child}), so {it} waits for its answer.") in r.text
            board.refuse_meta = False
            part = board.file_issue("A part of it", "", parent=it)        # an item under the work, no ask
            step(pol, led, board, n + 2)
            said = words.format(ask=child, part=part)
            waits(pol, board, it, said, how, n + 3)
            if how == "note":
                assert board.meta == [(it, {"waiting_on": f"answered {child}: {said}"})]
            step(pol, led, board, n + 4)
            held = core_waits.held(led.get(f"board:{it}"), pol, led, "2026-11-16", ("person",))
            assert held == f"waits on answered {child}: {said}", held
            return
        asked.append(child)
        after = ", ".join([*([held] if held else []), child])
        assert board.meta[-1] == (it, {"after": after}) and r.data["after"] == after          # in the same call
        assert f"{child} is in {it}'s `after` now ({after}): {it} waits for its answer." in r.text
        said = words.format(ask=child)
        kept = f"answered {child}: {said}" if words else ""     # `note`, or the next pass, writes the ask it names
        if words:
            waits(pol, board, it, said, how, n + 1)
            assert how == "raw" or board.meta[-1] == (it, {"waiting_on": kept})
        step(pol, led, board, n + 4)
        md = led.get(f"board:{it}").data["metadata"]
        assert md["after"] == after and md.get("waiting_on", "") == kept, (i, words)
        if case == "cancelled":
            board.said(ev("issue.status", n + 5, child, f"x{i}", Actor(ANN, "Ann", "person"),
                          **{"from": "todo", "to": "cancelled"}))
            woken.append(CAME.format(keys=child, have="has"))
        else:
            board.said(ev("issue.comment", n + 5, child, f"r{i}", Actor(ANN, "Ann", "person"), text="one"))
            woken.append(f"Ann replied `one` on {child} to your ask about {it}: Mould part {i + 1} in one piece?")
        for m in (8, 20, 35, 50, 60):
            step(pol, led, board, n + m)
        assert [w for w in board.woken if w[:2] == (it, AGENT.id)] == [(it, AGENT.id, w) for w in woken], (i, words)
        assert led.get(f"board:{child}").closed is not None
        n += 65
    if case == "closes after":
        board.said(ev("issue.status", n, f"{req}9", "x9", **{"from": "todo", "to": "done"}))
        for m in (8, 20):
            step(pol, led, board, n + m)
        woken.append(CAME.format(keys=f"{req}9, {asked[0]}", have="have"))
        assert [w for w in board.woken if w[:2] == (it, AGENT.id)] == [(it, AGENT.id, w) for w in woken]
    elif case == "chain":                       # the answer woke it, and no lift again
        assert len(lifts(led, it)) == 0
