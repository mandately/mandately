"""classes.yml `standing`'s `own_agent` (STK-4395), as core.policy `_standing` reads it: a row that finds work by who
filed it and its title may say the work has an agent of its own, as a row by key's work has (core.dispatch
`own_agent`). The field is a boolean, false unless set, and a row by key takes none. The loader's other `standing`
tests are tests/test_reading.py's section 9."""
from __future__ import annotations

import pytest

from mandately.core import policy
from test_reading import rules

ROWS = [{"title": "^Weekly report", "creator": "ann", "class": "E", "own_agent": True},
        {"title": "^Main red", "creator": "ann", "class": "C"},
        {"issue": "WX-9", "class": "E"}]


def test_a_row_by_creator_and_title_carries_own_agent_and_its_class_stands(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {"standing": ROWS}})
    assert [s.own_agent for s in pol.standing] == [True, False, False]
    report, red = {"key": "WX-1", "title": "Weekly report: week 48", "project": None, "creator": "ann"}, \
        {"key": "WX-2", "title": "Main red: lint", "project": None, "creator": "ann"}
    assert pol.impact_of(**report) == "E" and pol.impact_of(**red) == "C"         # the class is read as before
    assert pol.standing_class(*report.values(), own=True) == "E"
    assert pol.standing_class(*red.values(), own=True) is None                     # without it: no agent of its own
    assert pol.standing_class("WX-9", None, None, None, own=True) == "E"           # a row by key always has one
    assert pol.standing_class("WX-1", "Weekly report: week 48", None, "bob", own=True) is None   # another creator


def test_own_agent_false_is_the_same_as_none(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {"standing": [{**ROWS[0], "own_agent": False}]}})
    assert not pol.standing[0].own_agent
    assert pol.standing_class("WX-1", "Weekly report: week 48", None, "ann", own=True) is None


@pytest.mark.parametrize("value", ["yes", "true", 1])
def test_own_agent_that_is_not_a_boolean_is_refused(tmp_path, value):
    with pytest.raises(policy.PolicyError, match="standing.*own_agent.* is true or false"):
        rules(tmp_path, **{"classes.yml": {"standing": [{**ROWS[0], "own_agent": value}]}})


def test_own_agent_beside_issue_is_refused(tmp_path):
    with pytest.raises(policy.PolicyError, match=r"standing\[0\]: a row by `issue` takes only `class` and `name`"):
        rules(tmp_path, **{"classes.yml": {"standing": [{"issue": "WX-9", "class": "E", "own_agent": True}]}})


# --- classes.yml `built` (STK-4594): the files a change's fingerprint leaves out -------------------------------------
APP = {"name": "app", "paths": ["mandately:src/mandately/admin/app/*"], "from": ["mandately:ui/*"],
       "build": "cd ui && npm run build", "check": "python3 scripts/ui_build.py --check"}
WEB = {"name": "web", "paths": ["mandately:docs/*.html", "mandately:docs/fonts/*"],
       "from": ["mandately:docs/*.md", "site/fonts/*"], "build": "python3 scripts/build_web.py",
       "check": "python3 scripts/build_web.py --check"}


def test_built_rows_load_with_their_paths_sources_and_commands(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {"built": [APP, WEB]}})
    assert pol.built == (policy.Built("app", ("mandately:src/mandately/admin/app/*",), ("mandately:ui/*",),
                                      "cd ui && npm run build", "python3 scripts/ui_build.py --check"),
                         policy.Built("web", ("mandately:docs/*.html", "mandately:docs/fonts/*"),
                                      ("mandately:docs/*.md", "site/fonts/*"), "python3 scripts/build_web.py",
                                      "python3 scripts/build_web.py --check"))
    assert rules(tmp_path / "none").built == ()
    change = {"repo": "acme/mandately", "paths": ["ui/a.ts", "src/mandately/admin/app/a.js", "docs/x.html"],
              "files": [{"path": p} for p in ("ui/a.ts", "src/mandately/admin/app/a.js", "docs/x.html")]}
    left = pol.unbuilt(change)
    assert left["paths"] == ["ui/a.ts"] and left["files"] == [{"path": "ui/a.ts"}]
    assert pol.unbuilt({**change, "repo": "acme/web"}) == {**change, "repo": "acme/web"}


@pytest.mark.parametrize("paths", [[], None])
def test_a_built_row_with_no_built_path_is_refused_naming_the_row(tmp_path, paths):
    row = {k: v for k, v in APP.items() if k != "paths" or paths is not None}
    if paths is not None:
        row["paths"] = paths
    with pytest.raises(policy.PolicyError, match=r"classes\.yml: built\[0\]( names no built path|: missing `paths`)"):
        rules(tmp_path, **{"classes.yml": {"built": [row]}})


@pytest.mark.parametrize("web_from, other", [
    (["mandately:src/mandately/admin/*"], "app"),       # a source of another row holds the app's built files
    (["src/mandately/admin/app/index.html"], "app"),    # a bare path is in every repository
    (["mandately:docs/fonts/*"], "web")])               # its own row's
def test_a_path_both_built_and_a_source_is_refused_naming_the_row(tmp_path, web_from, other):
    with pytest.raises(policy.PolicyError, match=rf"classes\.yml: built row {other}: .* is built and also a source of "
                                                 r"row web"):
        rules(tmp_path, **{"classes.yml": {"built": [APP, {**WEB, "from": web_from}]}})


def test_a_source_in_another_repository_is_no_built_path(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {"built": [APP, {**WEB, "from": ["web:docs/*.html"]}]}})
    assert [b.name for b in pol.built] == ["app", "web"]
