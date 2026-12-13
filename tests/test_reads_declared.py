# SPDX-License-Identifier: BUSL-1.1
"""Each read of the page names what of the ledger it reads (cli/page.py `Kept.reads` and `Screen.reads`, cli/admin.py
`SHELL_READS`, STK-5469), and the page's push names a read only when a move touched that (core.reads `touches`): a read that names too
little shows old data until something it names moves. This holds each to what it touches on the fixture ledger (the
Busy scenario, as tests/test_speed.py reads it), on the snapshot and on the ledger alike:

- each kind of row it reads (`rows(kind)`), and every kind (`*`) where it reads all rows or every transition;
- the kind of each row it gets by id, or the kind its id names where the ledger holds none (`seat:...`);
- each prefix of the marks it reads, under a `mark:` prefix it names; a mark that only says a clock moved (core.reads
  `BEATS`) moves no read, so it needs none."""
from __future__ import annotations

import threading
import time

import pytest

from mandately.cli import admin, page
from mandately.core import reads
from mandately.core.ledger import SQLiteLedger
from stack_page import kept_routes, made_weeks, scenario, scenario_files  # noqa: F401 - fixtures
from test_signin import call, multica, sign_in  # noqa: F401 - fixtures

SHELL = ("/api/watch", "/api/words", "/api/state", "/api/files", "/api/you")


def _traced(monkeypatch) -> set:
    """What every read on the snapshot or the ledger touches from now on: ("rows", kind), ("get", kind), ("marks",
    prefix), with ("rows", None) for a read of every row or transition."""
    seen: set = set()
    lock = threading.Lock()

    def note(*x):
        with lock:
            seen.add(x)
    for cls in (reads.Snapshot, SQLiteLedger):
        rows, get, marks, trans = cls.rows, cls.get, cls.marks, cls.transitions

        def rows_(self, kind=None, since=None, open_only=False, _rows=rows):
            note("rows", kind)
            return _rows(self, kind, since, open_only)

        def get_(self, row_id, _get=get):
            found = _get(self, row_id)
            note("get", found.kind if found is not None else row_id.split(":")[0])
            return found

        def marks_(self, prefix, _marks=marks):
            note("marks", prefix)
            return _marks(self, prefix)

        def trans_(self, row_id=None, since=None, _trans=trans):
            if row_id is None:
                note("rows", None)
            return _trans(self, row_id, since)
        for name, f in (("rows", rows_), ("get", get_), ("marks", marks_), ("transitions", trans_)):
            monkeypatch.setattr(cls, name, f)
    return seen


def lacks(declared: tuple[str, ...], seen: set) -> list[str]:
    """What a read touched that its declaration does not name."""
    out = []
    for what, x in sorted(seen, key=str):
        if what == "marks":
            if not x.startswith(reads.BEATS) and not any(d.startswith("mark:") and x.startswith(d[5:]) for d in declared):
                out.append(f"marks {x!r}")
        elif x is None and "*" not in declared or x is not None and not {x, "*"} & set(declared):
            out.append(f"{what} {x or 'every kind'}")
    return out


@pytest.mark.parametrize("scenario", ["Busy"], indirect=True)
def test_each_read_names_what_it_reads_on_the_fixture_ledger(scenario, monkeypatch):
    srv = scenario
    declared = {**{k.route: k.reads for s in page.found() for k in s.kept},
                **{r: d for s in page.found() for r, d in s.reads.items()}, **admin.SHELL_READS}
    assert [r for r, d in declared.items() if d is None] == []           # every kept read names what it reads
    h = sign_in(srv, "tok-ann")[0]
    seen = _traced(monkeypatch)
    wrong = {}
    for route in [*kept_routes(), *SHELL]:
        led = SQLiteLedger(srv.ledger)
        try:
            led.set_mark("declared:round", str(time.perf_counter_ns()))   # every stored read behind: each is read
        finally:
            led.db.close()
        seen.clear()
        status, _, data = call(srv, "GET", route, headers=h)
        srv.keeper.settle()
        assert status == 200, (route, data)
        if lacks(declared[route], seen):
            wrong[route] = lacks(declared[route], seen)
    assert wrong == {}


def test_what_a_declaration_lacks_is_named():
    seen = {("rows", "ask"), ("rows", None), ("get", "seat"), ("marks", "ui:word:"), ("marks", "beat:scheduler"),
            ("marks", "")}
    assert lacks(("ask",), seen) == ["get seat", "marks ''", "marks 'ui:word:'", "rows every kind"]
    assert lacks(("*", "mark:"), seen) == []
    assert lacks(("*", "mark:ui:"), {("marks", "ui:step:later:"), ("get", "seat")}) == []
