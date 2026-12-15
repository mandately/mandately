"""`mand admin` (STK-2991): one page on this machine over `.mandately/`, which shows every rules file and edits it on
disk after the same check every `mand` runs."""
from __future__ import annotations

import datetime
import json
import re
import shutil
import socket
import threading
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from conftest import private_pack
from mandately import cli
from mandately.adapters import github
from mandately.cli import admin, laptop, page
from mandately.cli import goto as goto_cli
from mandately.cli import ready as ready_cli
from mandately.core import lines as core_lines
from mandately.core import policy
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.schema import DIR as SCHEMAS
import stack_page
from stack_page import (CONTROL, address_of, FOUND, FRAMES, RULES, _call, _Frames, _git, _late, _lifecycle_edit, _listed,  # noqa: F401
                        _own_token, _pass, _say, _shots, _slug, _until, form_at, frame, made_weeks, open_view,
                        repo, scenario, scenario_files, server)
from screens.test_reports import reports_srv  # noqa: F401 (guard 5.9's fixture)
from test_signin import multica  # noqa: F401 (the frame's sign-in)
from test_signin import _menu, _sign_out, call, current, sh, sign_in


def test_the_page_lists_every_rules_file_and_the_packs_files_the_folder_lacks(repo):
    st = admin.Admin(repo).state()
    rows = {f["path"]: f for f in st["files"]}
    assert st["check"] is None and st["git"] and st["branch"] == "main"
    assert [p for p, f in rows.items() if f["in_folder"]] == ["people.yml", "classes.yml", "sensitive.yml",
                                                             "lifecycle.yml", "roles/planner.md"]
    order = [admin.SECTION_OF[f["section"]] for f in st["files"]]
    assert order == sorted(order) and st["sections"][0] == "Who decides"           # each section in one run, in order
    assert rows["lifecycle.yml"] == {"path": "lifecycle.yml", "title": "Lifecycle", "section": "How work moves",
                                     "capability": "lifecycle.yml", "does": None, "front": None, "in_folder": True, "in_pack": True, "new": False, "differs_from_pack": False,
                                     "uncommitted": False, "docs": "https://mandately.dev/reference/rules/lifecycle"}
    assert rows["sensitive.yml"]["title"] == "The owner's paths"
    planner = rows["roles/planner.md"]
    assert (planner["title"], planner["section"], planner["capability"]) == ("Planner", "Who does the work", "roles")
    assert planner["differs_from_pack"] is True and planner["does"].startswith("Shapes a big request")
    assert st["capabilities"]["roles"] == "Roles" and st["capabilities"]["people.yml"] == "People and rights"
    roles = [f["title"] for f in st["files"] if f["capability"] == "roles"]
    assert roles == sorted(roles, key=str.lower) and "Reviewer" in roles      # the team's and the pack's, by name
    assert [f["path"] for f in st["files"] if f["section"] == "Connections and costs"] == ["zones.yml", "keys.yml",
                                                                                          "prices.yml", "guides.yml"]
    assert [p for p, f in rows.items() if f["new"]] == ["routing.yml", "ship.yml", "zones.yml"]   # to add
    pack_only = {p for p, f in rows.items() if not f["in_folder"]}
    assert "prices.yml" in pack_only and "roles/reviewer.md" in pack_only and "README.md" not in pack_only
    assert "keys.yml" in pack_only          # the default pack's rows of the stack's own keys (STK-3321)
    (repo / ".mandately" / "lifecycle.yml").write_text(_lifecycle_edit((repo / ".mandately" / "lifecycle.yml")
                                                                      .read_text()))
    rows = {f["path"]: f for f in admin.Admin(repo).state()["files"]}
    assert rows["lifecycle.yml"]["uncommitted"] is True and rows["lifecycle.yml"]["differs_from_pack"] is True


def test_a_file_shows_its_summary_its_changes_from_the_pack_and_its_versions(repo):
    path = repo / ".mandately" / "lifecycle.yml"
    path.write_text(_lifecycle_edit(path.read_text()))
    _git(repo, "commit", "-qam", "A review is due within 2 hours")
    a = admin.Admin(repo)
    f = a.file("lifecycle.yml")
    assert f["summary"]["kind"] == "yaml" and f["summary"]["doc"]["request"]["states"]["in_review"] == {
        "owner": "reviewer", "timeout_h": 2}
    assert "-    in_review: {owner: reviewer, category: started}" in f["pack_diff"]
    assert "+    in_review: {owner: reviewer, timeout_h: 2}" in f["pack_diff"]
    assert [v["subject"] for v in f["versions"]] == ["A review is due within 2 hours", "The rules from mand init"]
    newest, first = f["versions"]
    v = a.version("lifecycle.yml", newest["sha"])
    assert "+    in_review: {owner: reviewer, timeout_h: 2}" in v["diff"] and v["to_now"] == []
    v = a.version("lifecycle.yml", first["sha"])
    assert v["diff"][:2] == ["--- lifecycle.yml before " + first["sha"][:7], "+++ lifecycle.yml at " + first["sha"][:7]]
    assert "+    in_review: {owner: reviewer, timeout_h: 2}" in v["to_now"]
    role = a.file("roles/planner.md")
    assert role["summary"]["kind"] == "markdown" and role["summary"]["front"]["does"].startswith("Shapes a big")
    with pytest.raises(admin.Refused, match="no commit"):
        a.version("lifecycle.yml", "HEAD^; rm -rf /")


def test_the_lifecycle_read_says_each_states_category_and_where_it_comes_from(repo):
    """Flows > Issues' Advanced (STK-3899): the read of lifecycle.yml carries each block's states with their category,
    categorised as the engine does: one the file sets names the file and the state's key, one it leaves out is
    Mandately's own default (core/policy.py `categorised`), and a block the file leaves out is the default pack's."""
    path = repo / ".mandately" / "lifecycle.yml"
    doc = yaml.safe_load(_lifecycle_edit(path.read_text()))          # in_review loses its category
    doc.pop("incident")
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    cats = admin.Admin(repo).file("lifecycle.yml")["categories"]
    assert cats["request"]["in_review"] == {
        "category": "started", "set": False, "rule": "request.states.in_review.category",
        "from": {"layer": "Mandately's own default", "file": "core/policy.py", "key": "categorised", "set": False}}
    assert cats["request"]["backlog"] == {
        "category": "backlog", "set": True, "rule": "request.states.backlog.category",
        "from": {"layer": "team", "file": "lifecycle.yml", "key": "request.states.backlog.category", "set": True}}
    assert {c["from"]["layer"] for c in cats["incident"].values()} == {"default pack"}
    pol = policy.load(repo / ".mandately")                           # the engine's categories, block by block
    for kind, states in (("request", pol.states), ("build", pol.build_states), ("change", pol.change_states),
                         ("run", pol.run_states), ("step", pol.step_states), ("incident", pol.incident_states),
                         ("ship", pol.ship_states), ("spend", pol.spend_states), ("main", pol.main_states)):
        assert {n: c["category"] for n, c in cats[kind].items()} == \
            {n: s["category"] for n, s in states.items()}, kind
    assert admin.Admin(repo).file("people.yml")["categories"] is None


def test_a_save_writes_only_after_the_whole_folder_passes_the_check(repo):
    a = admin.Admin(repo)
    path = repo / ".mandately" / "lifecycle.yml"
    before = path.read_text()
    opened = a.file("lifecycle.yml")
    assert a.check({"path": "lifecycle.yml", "text": _lifecycle_edit(before)}) == {"ok": True, "problem": None}
    broken = before.replace("request:", "request: [", 1)
    got = a.check({"path": "lifecycle.yml", "text": broken})
    assert not got["ok"] and "lifecycle.yml" in got["problem"] and "YAML" in got["problem"]
    with pytest.raises(admin.Refused, match="Nothing was saved") as e:
        a.save({"path": "lifecycle.yml", "text": broken, "hash": opened["hash"]})
    assert e.value.status == 422 and path.read_text() == before
    no_owner = (repo / ".mandately" / "people.yml").read_text().replace("owner: [owner]", "owner: []", 1)
    with pytest.raises(admin.Refused, match="owner"):
        a.save({"path": "people.yml", "text": no_owner, "hash": a.file("people.yml")["hash"]})
    saved = a.save({"path": "lifecycle.yml", "text": _lifecycle_edit(before), "hash": opened["hash"]})
    assert saved["saved"] == "lifecycle.yml" and path.read_text() == _lifecycle_edit(before)
    assert not list(path.parent.glob(".*.mand-admin"))
    with pytest.raises(admin.Refused, match="changed on disk") as e:        # the page still holds the first text
        a.save({"path": "lifecycle.yml", "text": before, "hash": opened["hash"]})
    assert e.value.status == 409 and path.read_text() == _lifecycle_edit(before)
    assert _git(repo, "status", "--porcelain") == " M .mandately/lifecycle.yml\n"      # written, never committed


def test_a_role_is_copied_from_the_pack_into_the_folder_and_deleted_again(repo):
    a = admin.Admin(repo)
    f = a.file("roles/reviewer.md")
    assert not f["in_folder"] and f["text"] is None and f["hash"] is None and f["pack_text"]
    a.save({"path": "roles/reviewer.md", "text": f["pack_text"], "hash": None})
    target = repo / ".mandately" / "roles" / "reviewer.md"
    assert target.read_text() == f["pack_text"]
    with pytest.raises(admin.Refused, match="changed on disk"):            # a second copy from the same page
        a.save({"path": "roles/reviewer.md", "text": f["pack_text"], "hash": None})
    a.save({"path": "roles/reviewer.md", "delete": True, "hash": admin.digest(f["pack_text"])})
    assert not target.exists()
    with pytest.raises(admin.Refused, match="not in .mandately"):
        a.save({"path": "roles/reviewer.md", "delete": True, "hash": None})


@pytest.mark.parametrize("path", ["../secrets.yml", "roles/../../x.yml", "/etc/passwd", "a/b/c.yml", "notes.txt",
                                  "skills/x.md", "roles/.hidden.md", "", "roles/", ".git/config"])
def test_a_path_outside_the_rules_files_is_refused(repo, path):
    with pytest.raises(admin.Refused, match="is no rules file"):
        admin.rel(path)


def test_a_folder_outside_git_has_no_versions(tmp_path):
    folder = tmp_path / ".mandately"
    folder.mkdir()
    for name in RULES:
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    a = admin.Admin(tmp_path)
    assert not a.git and a.state()["branch"] is None and a.file("people.yml")["versions"] == []
    assert {f["uncommitted"] for f in a.state()["files"]} == {None}


def test_the_server_answers_on_its_own_address_with_its_token_only(server):
    assert server.url.startswith("http://127.0.0.1:") and server.url.endswith("/#token=t0ken")
    status, ctype, data = _call(server, "GET", "/api/state")
    assert status == 200 and ctype.startswith("application/json") and json.loads(data)["check"] is None
    assert _call(server, "GET", "/api/state", headers={"X-Mand-Token": ""})[0] == 403
    assert _call(server, "GET", "/api/state", headers={"X-Mand-Token": "wrong"})[0] == 403
    assert _call(server, "GET", "/api/state", headers={"Host": "evil.example:80"})[0] == 403      # a rebound name
    assert _call(server, "GET", "/api/state", headers={"Host": "127.0.0.1.evil.example"})[0] == 403
    assert _call(server, "GET", "/", headers={"Host": "evil.example:80"})[0] == 403
    for host in ("localhost:9000", "LOCALHOST", "127.0.0.1:8765", "[::1]:8080"):           # a forwarded port works
        assert _call(server, "GET", "/api/state", headers={"Host": host})[0] == 200, host
    status, _, data = _call(server, "POST", "/api/save", headers={"Content-Type": "text/plain"})
    assert status == 415
    status, _, data = _call(server, "GET", "/api/file?path=../pyproject.toml")
    assert status == 400 and "is no rules file" in json.loads(data)["error"]
    assert _call(server, "GET", "/api/nothing")[0] == 404
    status, _, data = _call(server, "POST", "/api/check", {"path": "lifecycle.yml", "text": "request: ["})
    assert status == 200 and not json.loads(data)["ok"]


def test_the_server_serves_the_page_and_its_files_and_nothing_else(server):
    status, ctype, data = _call(server, "GET", "/", headers={"X-Mand-Token": ""})
    assert status == 200 and ctype.startswith("text/html") and b'<div id="root">' in data     # the app, which opens home
    for path, kind in (("/tokens.css", "text/css"), ("/favicon.svg", "image/svg+xml"),
                       ("/vendor/jsoneditor.js", "text/javascript"), ("/fonts/hanken-grotesk.woff2", "font/woff2")):
        status, ctype, _ = _call(server, "GET", path, headers={"X-Mand-Token": ""})
        assert (status, ctype.split(";")[0]) == (200, kind), path
    for path in ("/../cli/admin.py", "/fonts/../tokens.css", "/fonts/OFL-hanken-grotesk.txt", "/index.htm",
                 "/index.html", "/admin.js", "/admin.css"):                     # today's page's files: served no more
        assert _call(server, "GET", path, headers={"X-Mand-Token": ""})[0] == 404, path


def test_every_file_the_page_serves_and_every_licence_beside_them_ships_in_the_package():
    """pyproject.toml's package-data, globbed under src/mandately/ as setuptools globs it: every file the server answers
    with (`ASSETS`, the fonts, the app's page and its built files) and every licence text beside them is in the wheel
    (the app's: ui/vite.config.ts `license`), and no pattern matches nothing, so a deleted file leaves no line behind."""
    import tomllib
    pkg = Path(admin.__file__).parents[1]
    patterns = tomllib.loads((pkg.parents[1] / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    shipped = {p.relative_to(pkg).as_posix() for pattern in patterns["mandately"] for p in pkg.glob(pattern)
               if p.is_file()}
    assert [p for p in patterns["mandately"] if not any(pkg.glob(p))] == []
    static = admin.STATIC
    served = {*admin.ASSETS.values(), admin.APP_PAGE, *(f"fonts/{p.name}" for p in (static / "fonts").glob("*.woff2")),
              *(f"app/assets/{p.name}" for p in (static / "app" / "assets").iterdir())}
    licences = {p.relative_to(static).as_posix() for p in static.rglob("*") if re.search(r"LICEN[CS]E|^OFL-", p.name)}
    assert {"app/LICENSES.md", "vendor/jsoneditor.LICENSE.txt"} <= licences and len(licences) >= 5
    assert {f"admin/{n}" for n in served | licences} - shipped == set()


def _file(page, server, name: str) -> None:
    """A rules file's own page at its address in the app (Settings > Files, STK-4287), mand admin's own token kept."""
    open_view(page, server.url, f"file:{name}", token=_own_token(server.url))


def test_mand_admin_needs_a_rules_folder(tmp_path, capsys):
    assert cli.main(["-C", str(tmp_path), "admin", "--port", "0"]) == 1
    assert "No .mandately/ folder" in capsys.readouterr().err


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (390, "dark")])
def test_the_page_shows_the_lifecycle_and_checks_an_edit_at_each_width(server, browser, width, scheme):
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    try:
        _file(page, server, "lifecycle.yml")
        page.wait_for_selector(".flow")
        assert page.locator(".state .n").first.inner_text() == "backlog"
        assert page.locator("[data-banners] [data-banner]").count() == 0      # rules that pass their check: nothing
        assert page.locator("[data-team-shown]").inner_text().endswith(" · main")     # this checkout, on its branch
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.locator("[data-tab=text]").click()                      # each section a link and its own read (STK-5474)
        page.locator("textarea").fill("request: [")
        page.get_by_role("button", name="Check", exact=True).click()
        page.wait_for_selector(".status.bad")
        assert "YAML" in page.locator(".status").inner_text()
        page.locator("[data-tab=versions]", has_text="Versions (1)").click()
        page.locator(".version").first.click()
        page.wait_for_selector(".diff")
        roles = page.locator(".side .item:not(.mono-item)", has_text="Roles")
        _menu(page)                                                  # a phone's menu, behind Menu (STK-3709)
        page.locator(".side [data-menu-swap=work]").click()          # a file's page shows the settings menu: Back
        roles.click()                                                # to work; leaving with an edit not saved asks first
        dialog = page.locator("[role=dialog].modal")
        dialog.wait_for()
        assert dialog.locator("h2").inner_text() == "Discard your changes?"
        assert "Lifecycle has an edit to its text that you have not saved" in dialog.inner_text()
        page.keyboard.press("Escape")                                # Esc keeps editing: nothing is lost
        dialog.wait_for(state="detached")
        assert page.locator("[data-main][data-shown='file:lifecycle.yml']").count() == 1     # still on the file
        page.locator("[data-tab=text]").click()
        assert page.locator("textarea").input_value() == "request: ["   # the edit is still there
        _menu(page)                                                  # a phone's menu closes on a choice
        roles.click()
        page.get_by_role("button", name="Discard and leave").click()
        page.wait_for_selector("[data-main][data-shown] .studio h1:text-is('Roles')")   # Agents > Roles, its own tests'
        page.wait_for_selector("tr[data-role-row]")                 # a row per role, the pack's too
        page.locator("tr[data-role-row='Planner'] [data-open-role-file]").click()
        page.wait_for_selector("[data-main][data-shown='lib:roles:roles/planner.md'] .studio h1")   # the role's own page
        page.go_back()
        page.wait_for_selector("[data-main][data-shown] tr[data-role-row]")       # back on the list of roles
        _file(page, server, "roles/reviewer.md")       # every file has its page too (Files lists each: its own tests)
        page.wait_for_selector("[data-main][data-shown='file:roles/reviewer.md'] h1:has-text('Reviewer')")
        assert page.locator(".side .badge").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert errors == []
    finally:
        page.close()


def test_a_markdown_file_renders_and_its_text_is_never_read_as_markup(server, repo, browser):
    (repo / ".mandately" / "README.md").write_text(
        "# Our rules\n\nRead `people.yml` first, **always**.\n\n| file | holds |\n|---|---|\n| `people.yml` | the owner |\n\n"
        "1. One step\n   that wraps.\n2. Two <script>window.bad = 1</script>\n\n"
        "[The docs](https://mandately.dev) and [a page here](rules/people.md).\n")
    page = browser.new_page()
    try:
        _file(page, server, "README.md")
        page.get_by_role("tab", name="Preview").click()
        page.wait_for_selector(".prose h2")
        assert page.locator(".prose h2").inner_text() == "Our rules"
        assert page.locator(".prose strong").inner_text() == "always"
        assert page.locator(".prose td code").inner_text() == "people.yml"
        assert page.locator(".prose ol li").first.inner_text() == "One step that wraps."
        assert page.locator(".prose ol li").nth(1).inner_text() == "Two <script>window.bad = 1</script>"
        assert page.locator(".prose script").count() == 0 and page.evaluate("window.bad") is None
        assert page.locator(".prose a").get_attribute("href") == "https://mandately.dev"     # only a web link links
    finally:
        page.close()


def test_a_diff_shows_the_files_own_backticks_never_code(server, repo, browser):
    """Inline code shows as code in what the server says (STK-3178), never in a file's own text: the default pack's
    diff keeps a line's backticks as written."""
    planner = repo / ".mandately" / "roles" / "planner.md"
    planner.write_text(planner.read_text() + "Run `mand watch` first.\n")
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "roles/planner.md")
        page.locator("[data-tab=pack]").click()
        page.wait_for_selector("pre.diff")
        assert "+Run `mand watch` first." in page.locator("pre.diff span").all_inner_texts()
        assert page.locator("pre.diff code").count() == 0 and errors == []
    finally:
        page.close()


def test_a_tools_changes_are_made_on_the_text_so_its_comments_stay(repo):
    a = admin.Admin(repo)
    path = repo / ".mandately" / "lifecycle.yml"
    before = path.read_text()
    h = a.file("lifecycle.yml")["hash"]
    ops = [{"op": "set", "key": ["request", "states", "in_review"], "value": {"owner": "team", "timeout_h": 4}},
           {"op": "put", "key": ["request", "states", "checked"], "value": {"owner": "reviewer"}, "after": "in_review"}]
    got = a.edit({"path": "lifecycle.yml", "hash": h, "ops": ops})
    assert got["ok"] and not got["saved"] and path.read_text() == before                  # a review writes nothing
    assert "+    in_review: {owner: team, timeout_h: 4}" in got["diff"]
    assert "+    checked: {owner: reviewer}" in got["diff"] and sum(line[0] in "+-" for line in got["diff"][2:]) == 3
    saved = a.edit({"path": "lifecycle.yml", "hash": h, "ops": ops, "save": True})
    assert saved["saved"] and path.read_text() == got["text"]
    kept = [line for line in before.splitlines() if line.lstrip().startswith("#")]
    assert kept and all(line in path.read_text().splitlines() for line in kept)            # every comment stays
    states = list(yaml.safe_load(path.read_text())["request"]["states"])
    assert states[states.index("in_review") + 1] == "checked"


def test_a_tool_change_the_check_refuses_is_shown_and_never_saved(repo):
    a = admin.Admin(repo)
    h = a.file("lifecycle.yml")["hash"]
    gone = [{"op": "remove", "key": ["request", "states", "in_progress"]}]       # the start state, and a board status's
    got = a.edit({"path": "lifecycle.yml", "hash": h, "ops": gone})
    assert not got["ok"] and "in_progress" in got["problem"]
    with pytest.raises(admin.Refused, match="Nothing was saved"):
        a.edit({"path": "lifecycle.yml", "hash": h, "ops": gone, "save": True})
    with pytest.raises(admin.Refused, match="no change this page makes"):
        a.edit({"path": "lifecycle.yml", "hash": h, "ops": [{"op": "drop", "key": ["request"]}]})
    with pytest.raises(admin.Refused, match="names its key"):
        a.edit({"path": "lifecycle.yml", "hash": h, "ops": [{"op": "set", "key": "request.start", "value": "x"}]})
    with pytest.raises(admin.Refused, match="Nothing was changed"):
        a.edit({"path": "lifecycle.yml", "hash": h, "ops": [{"op": "remove", "key": ["request", "nothing"]}]})
    with pytest.raises(admin.Refused, match="changed on disk"):
        a.edit({"path": "lifecycle.yml", "hash": "stale", "ops": gone})
    with pytest.raises(admin.Refused, match="sends its changes"):
        a.edit({"path": "lifecycle.yml", "hash": h, "ops": []})


def test_a_whole_day_is_written_as_a_date_only_where_the_schema_takes_one(repo):
    """A whole day the page sends is a date where the node takes one (keys.yml `rotated`, `format: date`), written
    unquoted; anywhere else it stays text, quoted, so the file passes its own check (STK-3325)."""
    a = admin.Admin(repo)
    folder = repo / ".mandately"
    (folder / "ship.yml").write_text("smoke:\n  - url: https://api.example.test/health\n    json:\n      status: ok\n")
    (folder / "keys.yml").write_text("keys:\n  DEPLOY_KEY: {rotated: 2026-10-01, every: 90}\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "ship and keys")
    built = {"op": "set", "key": ["smoke", "0", "json", "built"], "value": "2026-11-15"}
    got = a.edit({"path": "ship.yml", "hash": a.file("ship.yml")["hash"], "ops": [built], "save": True})
    assert got["ok"] and got["saved"], got["problem"]
    assert yaml.safe_load((folder / "ship.yml").read_text())["smoke"][0]["json"] == {"status": "ok", "built": "2026-11-15"}
    rotated = {"op": "set", "key": ["keys", "DEPLOY_KEY"], "value": {"rotated": "2026-11-15", "every": 90}}
    got = a.edit({"path": "keys.yml", "hash": a.file("keys.yml")["hash"], "ops": [rotated], "save": True})
    assert got["ok"] and got["saved"], got["problem"]
    assert "rotated: 2026-11-15" in (folder / "keys.yml").read_text()                    # a date, unquoted
    assert yaml.safe_load((folder / "keys.yml").read_text())["keys"]["DEPLOY_KEY"]["rotated"] == datetime.date(2026, 11, 15)
    assert admin.check_folder(folder) is None


@pytest.mark.parametrize("name, text, said", [
    ("zones.yml", "zones: {agents: {}}\n", "zones.yml: zones.agents.match is one of"),
    ("keys.yml", "keys: {bad key: {}}\n", "keys.yml: a key's name is a setting's name"),
    ("schedule.yml", "jobs: 5\n", "schedule.yml, line 1: `jobs` maps each job's name"),
    ("guides.yml", "guides: 5\n", "guides.yml: `guides` is a list of guides"),
])
def test_the_pages_check_runs_the_loader_of_each_file_policy_load_leaves_out(repo, name, text, said):
    """The page saves only what `mand` loads: a file a module loads on its own is checked by that loader, and the
    mistake names the file, never the copy the check made (STK-3325)."""
    a = admin.Admin(repo)
    got = a.check({"path": name, "text": text})
    assert not got["ok"] and got["problem"].startswith(said), got["problem"]
    assert "mand-admin-" not in got["problem"]
    with pytest.raises(admin.Refused, match="Nothing was saved"):
        a.save({"path": name, "text": text, "hash": None})
    assert not (repo / ".mandately" / name).exists()


def test_a_roles_settings_and_its_instructions_change_and_its_front_matter_comments_stay(repo):
    a = admin.Admin(repo)
    path = repo / ".mandately" / "roles" / "planner.md"
    path.write_text(path.read_text().replace("model: ", "# the model it runs on\nmodel: ", 1))
    f = a.file("roles/planner.md")
    assert f["schema"] is None or f["schema"]["type"] == "object"
    got = a.edit({"path": "roles/planner.md", "hash": f["hash"], "save": True, "body": "It plans.\n",
                  "ops": [{"op": "set", "key": ["may"], "value": ["plan", "ask"]}]})
    text = path.read_text()
    assert got["saved"] and text.startswith("---\n") and "may: [plan, ask]\n" in text
    assert "# the model it runs on\nmodel: " in text and text.endswith("---\nIt plans.\n")
    with pytest.raises(admin.Refused, match="no front matter"):
        (repo / ".mandately" / "README.md").write_text("# Notes\n")
        a.edit({"path": "README.md", "hash": admin.digest("# Notes\n"), "ops": [{"op": "set", "key": ["x"], "value": 1}]})
    assert a.edit({"path": "README.md", "hash": admin.digest("# Notes\n"), "body": "# Our notes\n", "save": True})["saved"]
    assert (repo / ".mandately" / "README.md").read_text() == "# Our notes\n"


def test_the_lifecycle_tool_changes_a_state_and_saves_it_after_the_check(server, repo, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "lifecycle.yml")
        page.get_by_role("button", name="in_review").first.click()
        page.locator(".editor select").select_option("team")
        page.locator(".editor input[type='number']").fill("3")
        page.locator(".editor input[type='number']").dispatch_event("change")
        assert page.locator(".changes strong").inner_text() == "1 change not saved"
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        assert "+    in_review: {owner: team, timeout_h: 3, category: started}" in page.locator(".changes .diff").inner_text()
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/lifecycle.yml')")
        assert "    in_review: {owner: team, timeout_h: 3, category: started}\n" in (repo / ".mandately" / "lifecycle.yml").read_text()
        assert page.locator(".changes").count() == 0 and errors == []
    finally:
        page.close()


def test_a_roles_form_and_its_instructions_save_as_one_change(server, repo, browser):
    path = repo / ".mandately" / "roles" / "planner.md"
    path.write_text(path.read_text().replace("model: ", "# the model it runs on\nmodel: ", 1))
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "roles/planner.md")
        page.wait_for_selector(".form [data-schemapath]")
        assert page.locator(".changes").count() == 0                       # opening the form changes nothing
        does = page.locator("[name='root[does]']")
        does.fill("Shapes requests into plans.")
        does.dispatch_event("change")
        page.get_by_role("tab", name="Preview").click()
        assert page.locator(".preview").count() == 1 and page.locator("textarea.md").count() == 0
        page.get_by_role("tab", name="Write").click()
        page.locator("textarea.md").fill("It plans.\n")
        assert page.locator(".changes strong").inner_text() == "2 changes not saved"
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        diff = page.locator(".changes .diff").inner_text()
        assert "+does: Shapes requests into plans." in diff and "+It plans." in diff
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/roles/planner.md')")
        text = path.read_text()
        assert "does: Shapes requests into plans.\n" in text and text.endswith("---\nIt plans.\n")
        assert "# the model it runs on\nmodel: " in text and errors == []
    finally:
        page.close()


def test_a_price_changed_in_the_form_changes_its_one_line(server, repo, browser):
    shutil.copy(policy.DEFAULT_PACK / "prices.yml", repo / ".mandately" / "prices.yml")
    before = (repo / ".mandately" / "prices.yml").read_text()
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    try:
        _file(page, server, "prices.yml")
        page.wait_for_selector(".form [data-schemapath]")
        assert page.locator(".changes").count() == 0
        form_at(page, "root[models][0][output]")                      # Models opened, its first model's tab
        cell = page.locator("[name='root[models][0][output]']")
        cell.fill("99")
        cell.dispatch_event("change")
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        changed = [line for line in page.locator(".changes .diff span").all_inner_texts()
                   if line[:1] in "+-" and not line.startswith(("+++", "---"))]
        assert len(changed) == 2 and "output: 50," in changed[0]           # one line out, one line in: the same line
        assert changed[1][1:] == changed[0][1:].replace("output: 50,", "output: 99,", 1)   # with only that value changed
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/prices.yml')")
        after = (repo / ".mandately" / "prices.yml").read_text()
        assert [a for a, b in zip(before.splitlines(), after.splitlines()) if a != b] == [changed[0][1:]]
    finally:
        page.close()


# --- connections.yml's deploy workflows (STK-3091): one file per repository, or a list of workflows ------------------
FLOWS_BY_HAND = """board: {kind: multica, workspace: wexby}
git:
  kind: github
  repos: [acme/product, acme/site]
  writes: true
  deploy_workflows:
    acme/product:
      - workflow: app-release.yml
        paths: ["app/*", "packages/*"]
        environment: app-store
        inputs:
          sha: "{sha}"
          build: 3
          dry: false
      - workflow: deploy.yml
        environment: production
        inputs:
          services: {run: .mandately/scripts/services.sh}
    acme/site: site.yml
"""


def _deploy_value(sch: dict) -> dict:
    flows = sch["properties"]["git"]["properties"]["deploy_workflows"]
    return flows["items"]["properties"][flows["x-map-value"]]


def test_the_deploy_workflows_form_takes_what_the_github_connection_takes():
    one, many = _deploy_value(admin.schema("connections.yml"))["oneOf"]
    assert one["type"] == "string" and many["type"] == "array"
    assert tuple(many["items"]["properties"]) == github.FLOW_KEYS and many["items"]["required"] == ["workflow"]
    rule = many["not"]                                  # more than one workflow, and one names no environment: refused
    assert rule["minItems"] == 2 and rule["not"]["items"]["required"] == ["environment"]
    assert "contains" not in json.dumps(many)           # json-editor's `contains` breaks on the one-file branch's text
    assert many["options"]["error_messages"]["en"]["error_not"] == "With more than one workflow, each names its environment."


def test_deploy_workflows_written_by_hand_open_unchanged_in_either_form(server, repo, browser):
    (repo / ".mandately" / "connections.yml").write_text(FLOWS_BY_HAND)
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        # unchanged: the page's model is the file's value, a number and false as they are, compared as the page compares
        # them (types kept, key order not a change), so it shows no change to save
        assert page.locator(".changes").count() == 0
        shown = lambda i: page.locator(f"[data-schemapath='root.git.deploy_workflows.{i}.value'] select").first   # noqa: E731
        assert shown(0).evaluate("s => s.selectedOptions[0].text") == "Several workflows"
        assert shown(1).evaluate("s => s.selectedOptions[0].text") == "One workflow"
        assert page.locator("[name='root[git][deploy_workflows][0][value][1][inputs][0][value][run]']").input_value() \
            == ".mandately/scripts/services.sh"
        assert page.locator("[name='root[git][deploy_workflows][1][value]']").input_value() == "site.yml"
        assert errors == []
    finally:
        page.close()


def test_a_repository_with_two_workflows_is_added_in_the_form_and_saved(server, repo, browser):
    path = repo / ".mandately" / "connections.yml"
    path.write_text("board: {kind: multica, workspace: wexby}\ngit:\n  kind: github\n  repos: [acme/product, acme/site]\n"
                    "  writes: true\n  deploy_workflows: {acme/site: site.yml}\n")
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def fill(name: str, v: str) -> None:
        field = page.locator(f"[name='root[git][deploy_workflows][1]{name}']")
        field.fill(v)
        field.dispatch_event("change")

    at = lambda p: page.locator(f"[data-schemapath='root.git.deploy_workflows.{p}']")   # noqa: E731
    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        form_at(page, "root.git.deploy_workflows").get_by_role("button", name="Add Repository").last.click()   # Git opened
        fill("[repo]", "acme/product")
        at("1.value").locator("select").first.select_option(label="Several workflows")    # it starts with one workflow
        at("1.value").get_by_role("button", name="Add Workflow").last.click()
        fill("[value][0][workflow]", "app-release.yml")
        fill("[value][1][workflow]", "deploy.yml")
        fill("[value][0][environment]", "app-store")
        rule = page.get_by_text("With more than one workflow, each names its environment.")
        rule.wait_for(state="visible", timeout=3000)                           # deploy.yml names none yet
        fill("[value][1][environment]", "production")
        rule.wait_for(state="hidden", timeout=3000)
        at("1.value.0.paths").get_by_role("button", name="Add Path").click()
        fill("[value][0][paths][0]", "app/*")
        at("1.value.0.inputs").get_by_role("button", name="Add Input").click()
        fill("[value][0][inputs][0][name]", "channel")
        fill("[value][0][inputs][0][value]", "production")
        at("1.value.1.inputs").get_by_role("button", name="Add Input").click()
        fill("[value][1][inputs][0][name]", "services")
        at("1.value.1.inputs.0.value").locator("select").first.select_option(label="A command")
        fill("[value][1][inputs][0][value][run]", ".mandately/scripts/services.sh")
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/connections.yml')")
        git = yaml.safe_load(path.read_text())["git"]
        assert git["deploy_workflows"] == {"acme/site": "site.yml", "acme/product": [
            {"workflow": "app-release.yml", "paths": ["app/*"], "inputs": {"channel": "production"}, "environment": "app-store"},
            {"workflow": "deploy.yml", "inputs": {"services": {"run": ".mandately/scripts/services.sh"}}, "environment": "production"}]}
        assert [f["workflow"] for f in github._flows(git["deploy_workflows"], git["repos"])["acme/product"]] \
            == ["app-release.yml", "deploy.yml"]                                # the connection takes what the form saved
        assert errors == []
    finally:
        page.close()


# --- connections.yml's deploys (STK-3104): a workflow run counted as a ship -----------------------------------------------
WORKFLOW_BY_HAND = """board: {kind: multica, workspace: wexby}
git:
  kind: github
  repos: [acme/product]
  issue_prefix: WX
  deploys: workflow
  workflows: [deploy]
"""


def test_the_deploys_form_takes_what_the_github_connection_takes():
    git = admin.schema("connections.yml")["properties"]["git"]["properties"]
    assert tuple(git["deploys"]["enum"]) == github.DEPLOY_SOURCES
    assert len(git["deploys"]["options"]["enum_titles"]) == len(github.DEPLOY_SOURCES)
    assert git["workflows"]["type"] == "array" and git["workflows"]["items"]["type"] == "string"
    assert set(git) - {"kind"} <= set(github.SETTINGS)


def test_a_workflow_connection_opens_and_saves_unchanged_in_the_rules_form(server, repo, browser):
    path = repo / ".mandately" / "connections.yml"
    path.write_text(WORKFLOW_BY_HAND)
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        assert page.locator(".changes").count() == 0                  # unchanged: no change to save
        assert page.locator("[name='root[git][deploys]']").evaluate("s => s.selectedOptions[0].text") \
            == "GitHub Actions workflow runs"
        assert page.locator("[name='root[git][workflows][0]']").input_value() == "deploy"
        form_at(page, "root[git][issue_prefix]")                                 # Git opened
        key = page.locator("[name='root[git][issue_prefix]']")                  # another setting of the same connection
        key.fill("ACME")
        key.dispatch_event("change")
        with page.expect_request("**/api/edit") as asked:              # the page's model is the file but this one value
            page.get_by_role("button", name="Review and save").click()
        assert asked.value.post_data_json["ops"] == [{"op": "set", "key": ["git", "issue_prefix"], "value": "ACME"}]
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/connections.yml')")
        assert path.read_text() == WORKFLOW_BY_HAND.replace("issue_prefix: WX", "issue_prefix: ACME")
        git = yaml.safe_load(path.read_text())["git"]
        assert github._ship_workflows(git["workflows"], git["deploys"], {}) == ["deploy"]   # the connection reads it
        assert errors == []
    finally:
        page.close()


# --- connections.yml's alerts (STK-3495): a list of sources, each with the incident keys and its own -----------------
ALERTS_BY_HAND = """board: {kind: multica, workspace: wexby}
alerts:
  # the api and the site, with an address outside our own
  - kind: probe
    probes:
      - {url: https://api.acme.example/health, expect: healthy, name: The api is down}
      - https://acme.example/
    control: {url: https://www.cloudflare.com/cdn-cgi/trace, expect: "h="}
    tries: 1
    timeout: 10
    down_after: 3       # 3 failed passes before down
    resolve_after: 2
    reask_min: 30
    reopen_min: 30
    server: 203.0.113.7
    project: Operations
    triage: skills/triage/SKILL.md
    metadata: {impact: E, ledger_kind: request}
  - kind: sentry
    org: acme
    url: https://de.sentry.io
    environment: production
    since: 2026-11-16
    max_open: 3
    project: Operations
    metadata: {impact: E}
  - kind: grafana
    url: https://acme.grafana.net
    key_labels: [environment]
    refire_new_h: 6
    project: Operations
"""
OFF_UNLESS_SET = ("reask_min", "reopen_min", "refire_new_h", "max_open", "server")


def _sources(sch: dict) -> tuple[dict, dict]:
    """The Alerts form's two shapes: a list of sources, and one source."""
    many, one = sch["properties"]["alerts"]["oneOf"]
    return many, one


def test_the_alerts_form_takes_every_key_a_source_takes():
    from mandately.adapters import grafana, probe, sentry
    from mandately.core import incidents
    many, one = _sources(admin.schema("connections.yml"))
    assert many["type"] == "array" and one["type"] == "object"
    keys = many["items"]["properties"]
    assert one["properties"] == keys and one["required"] == many["items"]["required"] == ["kind"]
    assert set(keys) == {"kind", *incidents.SETTINGS, *probe.SETTINGS, *sentry.SETTINGS, *grafana.SETTINGS}
    for k, v in keys.items():                           # a whole number is 1 or more, as incidents._whole checks
        if v.get("type") == "integer":
            assert v["minimum"] == 1, k
    assert keys["refire_new_h"]["minimum"] == 0 and keys["refire_new_h"]["exclusiveMinimum"] is True
    for k in OFF_UNLESS_SET:
        assert "Leave it out" in keys[k]["description"], k
    _, address = keys["probes"]["items"]["oneOf"]
    assert tuple(address["properties"]) == probe.KEYS


def test_three_alerts_sources_open_unchanged_and_each_incident_key_is_set_in_the_form(server, repo, browser):
    from mandately.core import incidents
    path = repo / ".mandately" / "connections.yml"
    path.write_text(ALERTS_BY_HAND)
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def fill(name: str, v: str) -> None:
        form_at(page, f"root[alerts]{name}")                            # Alerts opened, the source's tab chosen
        field = page.locator(f"[name='root[alerts]{name}']")
        field.fill(v)
        field.dispatch_event("change")

    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        assert page.locator(".changes").count() == 0                  # unchanged: no change to save
        assert page.locator("[data-schemapath='root.alerts'] select").first.evaluate("s => s.selectedOptions[0].text") \
            == "Sources"
        shown = {n: page.locator(f"[name='root[alerts]{n}']").input_value() for n in (
            "[0][down_after]", "[0][reask_min]", "[0][reopen_min]", "[0][server]", "[0][probes][0][name]",
            "[0][probes][1]", "[0][control][expect]", "[1][max_open]", "[1][since]", "[2][refire_new_h]")}
        assert shown == {"[0][down_after]": "3", "[0][reask_min]": "30", "[0][reopen_min]": "30",
                         "[0][server]": "203.0.113.7", "[0][probes][0][name]": "The api is down",
                         "[0][probes][1]": "https://acme.example/", "[0][control][expect]": "h=",
                         "[1][max_open]": "3", "[1][since]": "2026-11-16", "[2][refire_new_h]": "6"}
        for name, v in (("[0][down_after]", "4"), ("[0][reask_min]", "45"), ("[0][reopen_min]", "20"),
                        ("[0][server]", "198.51.100.4"), ("[1][max_open]", "5"), ("[2][refire_new_h]", "1.5")):
            fill(name, v)
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/connections.yml')")
        want = yaml.safe_load(ALERTS_BY_HAND)
        want["alerts"][0].update(down_after=4, reask_min=45, reopen_min=20, server="198.51.100.4")
        want["alerts"][1]["max_open"] = 5
        want["alerts"][2]["refire_new_h"] = 1.5
        assert yaml.safe_load(path.read_text()) == want                     # the date stays a date, the rest as it was
        assert path.read_text() == ALERTS_BY_HAND.replace("down_after: 3 ", "down_after: 4 ").replace(
            "reask_min: 30", "reask_min: 45").replace("reopen_min: 30", "reopen_min: 20").replace(
            "server: 203.0.113.7", "server: 198.51.100.4").replace("max_open: 3", "max_open: 5").replace(
            "refire_new_h: 6", "refire_new_h: 1.5")                         # each key on its line, every comment kept
        got = [incidents.settings(s["kind"], s) for s in yaml.safe_load(path.read_text())["alerts"]]
        assert [(s.down_after, s.reask_min, s.reopen_min, s.server, s.max_open, s.refire_new_h) for s in got] == [
            (4, 45, 20, "198.51.100.4", None, None), (1, None, None, None, 5, None), (1, None, None, None, None, 1.5)]
        assert errors == []
    finally:
        page.close()


def test_an_alerts_source_added_in_the_form_saves_what_was_typed_and_no_filler(server, repo, browser):
    path = repo / ".mandately" / "connections.yml"
    path.write_text("board: {kind: multica, workspace: wexby}\nalerts:\n  - {kind: sentry, org: acme, since: 2026-11-16}\n")
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def fill(name: str, v: str) -> None:
        form_at(page, f"root[alerts][1]{name}")                         # Alerts opened, the new source's tab chosen
        field = page.locator(f"[name='root[alerts][1]{name}']")
        field.fill(v)
        field.dispatch_event("change")

    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        form_at(page, "root.alerts").get_by_role("button", name="Add Source", exact=True).last.click()   # Alerts opened
        fill("[kind]", "probe")
        page.locator("[data-schemapath='root.alerts.1.probes']").get_by_role("button", name="Add Probe").click()
        fill("[probes][0]", "https://api.acme.example/health")
        for name, v in (("[down_after]", "3"), ("[reask_min]", "30"), ("[reopen_min]", "30"), ("[refire_new_h]", "6"),
                        ("[max_open]", "2"), ("[server]", "12345")):
            fill(name, v)
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/connections.yml')")
        alerts = yaml.safe_load(path.read_text())["alerts"]
        assert alerts[0] == yaml.safe_load("{kind: sentry, org: acme, since: 2026-11-16}")
        assert alerts[1] == {"kind": "probe", "probes": ["https://api.acme.example/health"], "down_after": 3,
                             "reask_min": 30, "reopen_min": 30, "refire_new_h": 6, "max_open": 2, "server": "12345"}
        assert errors == []
    finally:
        page.close()


def test_one_alerts_source_opens_as_one_and_saves_as_one(server, repo, browser):
    path = repo / ".mandately" / "connections.yml"
    one = "board: {kind: multica, workspace: wexby}\nalerts:\n  kind: grafana\n  url: https://acme.grafana.net\n" \
          "  reask_min: 30\n"
    path.write_text(one)
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "connections.yml")
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        assert page.locator(".changes").count() == 0                  # unchanged: no change to save
        assert page.locator("[data-schemapath='root.alerts'] select").first.evaluate("s => s.selectedOptions[0].text") \
            == "One source"
        form_at(page, "root[alerts][reask_min]")                        # Alerts opened
        field = page.locator("[name='root[alerts][reask_min]']")
        field.fill("45")
        field.dispatch_event("change")
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/connections.yml')")
        assert path.read_text() == one.replace("reask_min: 30", "reask_min: 45")
        assert errors == []
    finally:
        page.close()


# Every key core.policy reads from people.yml, and lifecycle.yml's `asks` keys, `signature` and a word that sets a class
# (STK-3426 item 1, STK-3424 item 1, STK-3326), each written as a team writes it.
PEOPLE_KEYS = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo]
  go: [bo]
ask_to: {"*": ann@wexby.test, ship: bo}   # every right's asks go to the owner, a ship's to Bo
agents: [builder@wexby.test]
review_by: [Conductor]
release_by: [Reviewer]
aliases:
  bo@wexby.test: bo
timezone: Europe/Amsterdam
boxes:
  bo: {issue: WX-12, days: [mon, tue], start: "06:00", stop: "15:00", timezone: UTC, machine: test-bo}
waiting:
  ann@wexby.test: WX-9
waiting_order: [Answer, Host session, Release, Decide, Hand-work]
waiting_link: https://grafana.wexby.example/d/flow
"""
ASKS_KEYS = """\
asks:
  metadata: {ledger_kind: ask}
  title: '^WX-\\d+ ask:'
  reach:
    - {when: [holds_work], then: inbox, why: a hold that stops work}
    - {when: [needs_release, not waited_24h], then: page, why: a release decision}
    - {when: [], then: inbox, why: every other ask}
  quiet: [release]
  status: backlog           # filed in backlog
  extra: {host_session: false, waiting_on: '{person}'}
  closed_days: 7
  no_words: ["no", not, wait]
  also: {release: [appetite, class]}
  tell: {role: Conductor, late_days: 3, quiet: [near_miss, bounds]}
  roles: [Conductor]

signature: '- posted by Mandately'
words:
  expedite: {command: release, class: expedite}
  ok: go
"""


def test_the_rules_form_shows_every_key_people_and_asks_take_and_saves_them_as_they_were(server, repo, browser):
    """STK-3426 item 1: the editor's schemas name each key core.policy reads from people.yml (`ask_to`, `review_by`,
    `release_by`, `timezone`, `boxes`, `waiting`, `waiting_order`, `waiting_link`) and lifecycle.yml's `asks` keys (its
    `reach` rows, STK-3557, and their old form `quiet` beside them), its `signature` and a word with a class; each
    file opens with no change, its form shows them, and a save of one change through the form keeps every other key,
    line and comment as it was."""
    folder = repo / ".mandately"
    (folder / "people.yml").write_text(PEOPLE_KEYS)
    life = re.sub(r"\nsignature: .*\n", "\n", (folder / "lifecycle.yml").read_text())
    start, end = life.index("\nasks:\n") + 1, life.index("\nhold:\n") + 1
    life = life[:start] + ASKS_KEYS + "\n" + life[end:]
    (folder / "lifecycle.yml").write_text(life)
    (folder / "classes.yml").write_text((folder / "classes.yml").read_text().replace("work_classes: []",
                                                                                      "work_classes: [expedite]"))
    pol = policy.load(folder)
    assert (pol.ask_to, pol.timezone, pol.waiting, pol.waiting_link, pol.ask_status, pol.signature, pol.word_class) == (
        {"*": ("ann@wexby.test",), "ship": ("bo",)}, "Europe/Amsterdam", {"ann@wexby.test": "WX-9"},
        "https://grafana.wexby.example/d/flow", "backlog", "- posted by Mandately", {"expedite": "expedite"})
    assert (pol.ask_quiet, [r["then"] for r in pol.ask_reach]) == (("release",), ["inbox", "page", "inbox"])
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def opened(name: str) -> None:
        page.goto("about:blank")                         # a new load: after people.yml, the form of this file alone
        _file(page, server, name)                        # its page in the app, so the wait below read its form (STK-3765)
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        # unchanged: the page's model is the file's value, every key of it as the file writes it, so no change to save;
        # the one change below then edits that one key alone (`save`)
        assert page.locator(".changes").count() == 0, name

    def value(name: str) -> str:
        form_at(page, f"root{name}")                     # its key opened (lifecycle.yml's under More settings)
        return page.locator(f"[name='root{name}']").input_value()

    def save(name: str, field: str, v: str, op: dict) -> None:
        form_at(page, f"root{field}")                    # its key opened, as a person reaches it
        box = page.locator(f"[name='root{field}']")
        box.fill(v)
        box.dispatch_event("change")
        with page.expect_request("**/api/edit") as asked:
            page.get_by_role("button", name="Review and save").click()
        assert asked.value.post_data_json["ops"] == [op], name
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(f".status.ok:has-text('Saved .mandately/{name}')")

    try:
        opened("people.yml")
        assert {n: value(n) for n in ("[ask_to][0][right]", "[ask_to][0][value]", "[ask_to][1][right]",
                                      "[review_by][0]", "[release_by][0]", "[timezone]", "[boxes][0][person]",
                                      "[boxes][0][issue]", "[boxes][0][days][1]", "[boxes][0][machine]",
                                      "[waiting][0][value]", "[waiting_order][1]", "[waiting_link]")} == {
            "[ask_to][0][right]": "*", "[ask_to][0][value]": "ann@wexby.test", "[ask_to][1][right]": "ship",
            "[review_by][0]": "Conductor", "[release_by][0]": "Reviewer", "[timezone]": "Europe/Amsterdam",
            "[boxes][0][person]": "bo", "[boxes][0][issue]": "WX-12", "[boxes][0][days][1]": "tue",
            "[boxes][0][machine]": "test-bo", "[waiting][0][value]": "WX-9", "[waiting_order][1]": "Host session",
            "[waiting_link]": "https://grafana.wexby.example/d/flow"}
        save("people.yml", "[timezone]", "Europe/Berlin", {"op": "set", "key": ["timezone"], "value": "Europe/Berlin"})
        assert (folder / "people.yml").read_text() == PEOPLE_KEYS.replace("Europe/Amsterdam", "Europe/Berlin")

        opened("lifecycle.yml")
        assert {n: value(n) for n in ("[asks][reach][0][when][0]", "[asks][reach][1][when][1]",
                                      "[asks][reach][1][then]", "[asks][reach][2][why]",
                                      "[asks][quiet][0]", "[asks][status]", "[asks][extra][0][key]",
                                      "[asks][extra][1][value]", "[asks][closed_days]", "[asks][no_words][2]",
                                      "[asks][also][0][value][1]", "[asks][tell][role]", "[asks][tell][late_days]",
                                      "[asks][tell][quiet][1]", "[asks][roles][0]", "[signature]",
                                      "[words][0][value][command]", "[words][0][value][class]",
                                      "[words][1][value]")} == {
            "[asks][reach][0][when][0]": "holds_work", "[asks][reach][1][when][1]": "not waited_24h",
            "[asks][reach][1][then]": "page", "[asks][reach][2][why]": "every other ask",
            "[asks][quiet][0]": "release", "[asks][status]": "backlog", "[asks][extra][0][key]": "host_session",
            "[asks][extra][1][value]": "{person}", "[asks][closed_days]": "7", "[asks][no_words][2]": "wait",
            "[asks][also][0][value][1]": "class", "[asks][tell][role]": "Conductor", "[asks][tell][late_days]": "3",
            "[asks][tell][quiet][1]": "bounds", "[asks][roles][0]": "Conductor", "[signature]": "- posted by Mandately",
            "[words][0][value][command]": "release", "[words][0][value][class]": "expedite", "[words][1][value]": "go"}
        assert page.locator("select[name='root[asks][reach][1][then]'] option").all_inner_texts() == [
            "Posted on the board for its person", "On the stack's Inbox alone"]     # the rows' own schema (STK-3557)
        save("lifecycle.yml", "[asks][closed_days]", "5", {"op": "set", "key": ["asks", "closed_days"], "value": 5})
        assert (folder / "lifecycle.yml").read_text() == life.replace("  closed_days: 7\n", "  closed_days: 5\n")
        assert policy.load(folder).ask_closed_days == 5
        assert errors == []
    finally:
        page.close()


def test_opening_any_page_changes_nothing(server, repo, browser):
    """Every rules file's page, its form included, opens with no change to save: json-editor fills fields a file lacks
    and its shapes are not always the file's, and none of that may reach the file unasked."""
    for name in ("prices.yml", "schedule.yml", "guides.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, repo / ".mandately" / name)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        for f in admin.Admin(repo).state()["files"]:
            _file(page, server, f["path"])                               # each file's page in the app (STK-4287)
            page.wait_for_selector(f".file:has-text({json.dumps(f['path'])})")
            page.locator("[data-main] [data-skeleton]").first.wait_for(state="detached")   # its forms drawn
            page.wait_for_timeout(250)
            # no change to save: none of its model, and its text below the settings as read (the bar counts both)
            assert page.locator(".changes").count() == 0, f["path"]
        assert errors == []
    finally:
        page.close()


# --- a laptop's save to disk holds to what a pull request does -------------------------------------------------------
def test_a_change_no_request_gets_through_is_never_saved_to_disk(repo):
    """A laptop's save to disk (Settings > Files: /api/check, /api/edit, /api/save) is held to what the stack's pull
    request is (`_refusal`): rules no request gets through are refused, the class and the step it stops at named."""
    a = admin.Admin(repo)
    folder = repo / ".mandately"
    may = lambda role, what, save: a.edit({"path": f"roles/{role}.md", "hash": None, "save": save,  # noqa: E731
                                           "ops": [{"op": "set", "key": ["may"], "value": what}]})
    for role, what in (("reviewer", ["read"]), ("conductor", ["brief", "dispatch", "ask"])):
        assert may(role, what, True)["saved"]                       # another role still checks a change
    last = may("merge-check", ["read"], False)
    assert last["ok"] is False and last["problem"] == "A request of class A gets stuck at review: no role may review " \
                                                      "or check a change."
    assert a.check({"path": "roles/merge-check.md", "text": last["text"]})["problem"] == last["problem"]
    with pytest.raises(admin.Refused, match="gets stuck at review: no role may review or check a change"):
        may("merge-check", ["read"], True)
    with pytest.raises(admin.Refused, match="gets stuck at review: no role may review or check a change"):
        a.save({"path": "roles/merge-check.md", "text": last["text"], "hash": None})
    assert not (folder / "roles" / "merge-check.md").exists()


def test_a_must_have_selection_row_is_never_removed_or_jumped(repo):
    folder = repo / ".mandately"
    pack = private_pack() / "selection.yml"           # a skip where the operating team's own rules are absent
    shutil.copy(pack, folder / "selection.yml")
    a = admin.Admin(repo)
    text = (folder / "selection.yml").read_text()
    rows = yaml.safe_load(text)["auto_candidate"]
    guard = next(i for i, r in enumerate(rows) if "impact_on_word" in r["when"])   # was impact_abc (STK-3333)
    edit = lambda value, save=False: a.edit({"path": "selection.yml", "hash": admin.digest(text), "save": save,  # noqa: E731
                                             "ops": [{"op": "set", "key": ["auto_candidate"], "value": value}]})
    new = {"when": ["has_rule"], "then": "candidate", "why": "anything with a rule"}
    with pytest.raises(admin.Refused, match="keeps its must-have rows"):
        edit(rows[:guard] + rows[guard + 1:], save=True)                     # A, B and C never auto-released
    jumped = edit([new] + rows)
    assert "went above the must-have row" in jumped["problem"]        # nothing jumps a guard
    assert a.check({"path": "selection.yml", "text": jumped["text"]})["problem"] == jumped["problem"]
    with pytest.raises(admin.Refused, match="went above the must-have row"):
        a.save({"path": "selection.yml", "text": jumped["text"], "hash": admin.digest(text)})
    assert (folder / "selection.yml").read_text() == text
    assert edit(rows[:-1] + [new] + rows[-1:], save=True)["saved"]           # just above Otherwise: fine


@pytest.mark.parametrize("marked", [True, False])
def test_a_must_have_job_is_never_removed_from_the_schedule(repo, marked):
    """Flow · Schedule (STK-3180, the owner: "must-have's watches? shouldn't we show that and no option to delete?"): the jobs
    the default pack marks `must` stay, in a team's own file too, even one written before the marks, and on a laptop's
    save to disk as on a pull request (it saved a schedule.yml with seven of its eight removed, STK-4288)."""
    from mandately.core import schedule
    folder = repo / ".mandately"
    text = (policy.DEFAULT_PACK / "schedule.yml").read_text()
    if not marked:
        text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("must:")) + "\n"
    (folder / "schedule.yml").write_text(text)
    a = admin.Admin(repo)
    doc = yaml.safe_load(text)
    must = schedule.must_haves()
    assert set(must) == {"watch", "runs", "timeouts", "incidents", "spend", "rotation", "merge-check", "dispatch"}
    assert a.state()["schedule"]["must"] == must
    without = lambda name: yaml.safe_dump({**doc, "jobs": {k: v for k, v in doc["jobs"].items() if k != name}})  # noqa: E731
    for name in must:
        said = f"schedule.yml: {name} is a must-have job, so it stays"
        assert a.check({"path": "schedule.yml", "text": without(name)})["problem"].startswith(said), name
        with pytest.raises(admin.Refused, match=said):
            a.save({"path": "schedule.yml", "text": without(name), "hash": admin.digest(text)})
    assert (folder / "schedule.yml").read_text() == text
    assert a.save({"path": "schedule.yml", "text": without("leaks"), "hash": admin.digest(text)})["saved"]   # any other job may go


def test_the_header_reads_one_of_its_four_states_and_each_banner_names_its_rule(frame):
    h, _ = sign_in(frame, "tok-ann")
    bar = lambda: call(frame, "GET", "/api/watch", headers=h)[2]                     # noqa: E731
    keys = lambda w: [b["key"] for b in w["banners"]]                                  # noqa: E731
    w = bar()                                           # first run: no read yet, so late, and the writes are off
    assert (w["state"], w["badge"], w["sub"], w["late"]) == ("on", "Rules on", "the watch has not read the board yet",
                                                             True)
    assert (w["team"], w["repos"], w["control"]) == ("wexby", ["wexby/api"], CONTROL)
    assert keys(w) == ["watch", "writes"] and {"mode", "text"}.isdisjoint(w)      # the header's one answer, no other
    assert {b["key"]: b["rule"] for b in w["banners"]} == {"watch": "schedule.yml `limits.watch`",
                                                         "writes": "connections.yml `board.writes`"}
    _pass(frame)
    w = bar()                                           # rules on, read just now
    assert (w["state"], w["sub"], w["late"], keys(w)) == ("on", "the watch read the board just now", False, ["writes"])
    _late(frame, 22, board_unread=True)                 # the read is late, and Multica did not answer the check since
    w = bar()
    assert (w["sub"], w["late"], keys(w)) == ("the watch last read the board 22 minutes ago", True,
                                              ["watch", "board", "writes"])
    assert w["banners"][0]["ago"] == "22 minutes ago" and w["banners"][1]["read"] == w["at"]
    assert w["banners"][1]["rule"] == "connections.yml `board`, by the setup check (`mand ready`)"
    _say(frame, h, "watch")                             # the first run: the lever, no baseline yet, and no writes banner
    w = bar()
    assert (w["state"], w["badge"], w["sub"], w["day"], w["first"], keys(w)) == (
        "watch", "Watch week · day 1 of 7", "the first pass is reading your history", 1, True, [])
    assert w["missing"] is None                         # the check since found the board silent: nothing missing
    led = SQLiteLedger(frame.ledger)                    # its first missing piece, which every screen's first run puts on top
    try:
        ready_cli.record(led, [stack_page.FIRST_GAP], "host", datetime.datetime.now(datetime.timezone.utc))
    finally:
        led.db.close()
    assert bar()["missing"] == {"key": "protection", "says": "First missing: branch protection.",
                                "fix": stack_page.FIRST_GAP.fix, "command": "",
                                "rule": "cli/ready.py `check`, by the setup check (`mand ready`)"}
    (frame.ledger.parent / "baseline.json").write_text("{}")         # the watch week: the history pass recorded
    w = bar()
    assert (w["state"], w["badge"], w["sub"], w["day"], w["first"], keys(w)) == (
        "watch", "Watch week · day 1 of 7", "recording, changing nothing", 1, False, [])
    assert w["missing"] is None                         # the first run ended with the baseline
    _say(frame, h, "hold")                              # a hold that stands: who and when
    w = bar()
    assert (w["state"], w["badge"], w["hold"]["by"]) == ("hold", "Hold · new work waits", "Ann Smith")
    assert datetime.datetime.fromisoformat(w["hold"]["at"]) <= datetime.datetime.now(datetime.timezone.utc)
    _say(frame, h, "release")
    assert bar()["state"] == "watch"
    _say(frame, h, "rules on")
    _say(frame, h, "watch")                             # switched back after rules on: Watch only, no day (STK-4799)
    w = bar()
    assert (w["state"], w["badge"], w["sub"]) == ("watch", "Watch only", "recording, changing nothing")


def test_every_place_in_the_menu_is_in_one_of_its_areas():
    """Every view of the menu has its place in one of the menu's areas, as its test file says (`PLACES`)."""
    assert "goto" not in admin.NOT_BUILT                                                   # Go to is built (STK-3710)
    assert all(r[0] in stack_page.AREAS for r in stack_page.places().values())


def one_row(page) -> bool:
    """The header's items stand on one row, as the canvas's AppShell draws them: their middles at one height."""
    mids = page.locator("header.top .bar > *").evaluate_all(
        "els => els.filter((e) => e.getClientRects().length).map((e) => { const r = e.getBoundingClientRect(); "
        "return r.top + r.height / 2; })")
    return len(mids) > 1 and max(mids) - min(mids) < 4


def test_the_header_names_the_team_and_its_first_repository_with_a_count_on_one_row(frame, browser, monkeypatch):
    """Two repositories, as a team's stack may have: the workspace and the first repository without its owner, then how
    many more ("wexby / api +1"), every repository in full in its title and for a screen reader, on one row."""
    work, conns = frame.rules.parent, frame.rules / "connections.yml"
    conns.write_text(conns.read_text().replace("repos: [wexby/api]", "repos: [wexby-studio/api, wexby-studio/web]"))
    sh(work, "git", "commit", "--quiet", "-am", "Two repositories")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(work, "git", "fetch", "--quiet", "origin")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)               # the page copies the merged rules again
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        page.goto(frame.url)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        team = page.locator("[data-team]")
        page.locator("[data-watch-badge]").wait_for()
        _until(lambda: team.locator("[data-team-shown]").inner_text() == "wexby / api +1", "the team and a count")
        full = "Workspace wexby, repositories wexby-studio/api and wexby-studio/web"
        assert team.get_attribute("title") == full and team.locator(".sr").text_content() == full
        assert one_row(page) and page.evaluate("document.documentElement.scrollWidth") <= 1280
    finally:
        page.close()


def test_the_hold_hint_the_header_and_who_may_name_a_person_alike(frame, monkeypatch):
    """A person Multica calls by a login ("annsmith") reads by the name people.yml's `aliases` give them ("Ann"), in the
    header, in the hold's hint and in who may say a word, as on every screen (STK-3829): a login never replaces a name."""
    from test_signin import ACCOUNTS
    monkeypatch.setitem(ACCOUNTS, "tok-ann", {**ACCOUNTS["tok-ann"], "name": "annsmith"})
    people = frame.rules / "people.yml"
    people.write_text(people.read_text() + "  Ann: ann@wexby.test\n")
    sh(frame.rules.parent, "git", "commit", "--quiet", "-am", "Ann's name")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(frame.rules.parent, "git", "fetch", "--quiet", "origin")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    h, person = sign_in(frame, "tok-ann")
    _, _, me = call(frame, "GET", "/api/session", headers={"Cookie": h["Cookie"]})
    _pass(frame)
    _say(frame, h, "hold")
    watch = call(frame, "GET", "/api/watch", headers=h)[2]
    assert (person["name"], me["person"]["called"], watch["state"], watch["hold"]["by"]) == ("annsmith", "Ann", "hold", "Ann")
    assert me["rights"]["owner"]["who"] == ["Ann"]


# A releaser's rights on a team's stack beyond release, go and ship (its people.yml): 14 in all (STK-4017)
MANY_RIGHTS = ("hold", "expedite", "appetite", "pause", "stop", "resume", "accept", "decide", "class", "asks", "box")
# Whether a header item shows all it holds: its text, or an input's placeholder, inside its own box
WHOLE = """(el) => {
  if (el.tagName !== "INPUT") return el.scrollWidth <= el.clientWidth + 1;            // a pixel of rounding
  const s = getComputedStyle(el), c = document.createElement("canvas").getContext("2d");
  c.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
  return c.measureText(el.placeholder).width <= el.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
}"""


def test_a_persons_rights_are_said_short_under_their_name_and_whole_in_their_menu(tmp_path):
    """The header says up to three rights by name, then how many more; `said` keeps every one, for the menu."""
    from mandately.cli.signin import Person
    many = Person("bo", "Bo Lind", rights=("release", "go", "ship", *MANY_RIGHTS))
    assert many.summary() == "release, go, ship and 11 more"
    assert many.said() == "release, go, ship, " + ", ".join(MANY_RIGHTS) and many.json()["summary"] == many.summary()
    assert Person("bo", "Bo", rights=("release", "go", "ship")).summary() == "release, go, ship"
    assert Person("ann", "Ann", owner=True, rights=("release", "go", "ship", "hold")).summary() == "owner"
    assert Person("cara", "Cara").summary() == "read only"


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (400, "dark")])
def test_a_person_with_14_rights_sees_the_whole_header_and_every_right_in_their_menu(frame, browser, width, scheme,
                                                                                     monkeypatch):
    """A releaser's look at a team's stack (STK-4017): with 14 rights they saw each by name beside their name, which cut
    the team, the watch's line ("th…") and Go to ("Go to an issue, a sc") to a few letters each at 1280 px. The bar says
    the first three and how many more, on one row with every item whole at a real team's length; the menu, on a laptop
    and a phone, names every one and how they signed in."""
    people, conns = frame.rules / "people.yml", frame.rules / "connections.yml"
    people.write_text(people.read_text().replace("  ship: []\n", "  ship: [bo]\n" + "".join(
        f"  {r}: [bo]\n" for r in MANY_RIGHTS)))
    # a team and repository as long as a real team's (21 characters)
    conns.write_text(conns.read_text().replace("repos: [wexby/api]", "repos: [wexby-studio/wexby-platform]"))
    sh(frame.rules.parent, "git", "commit", "--quiet", "-am", "Bo holds 14 rights")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(frame.rules.parent, "git", "fetch", "--quiet", "origin")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    every = "release, go, ship, " + ", ".join(MANY_RIGHTS[:-1]) + f", {MANY_RIGHTS[-1]}"
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    try:
        page.goto(frame.url)
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.locator("[data-watch-badge]").wait_for()
        you, says = page.locator("[data-who-open]"), page.locator("[data-who-says]")
        assert you.get_attribute("aria-label") is None           # its name is the words it shows, every right its
        assert page.locator(f"#{you.get_attribute('aria-describedby')}").text_content() == \
            f"{every} · signed in with Multica"                       # description
        if width > 1000:                                 # a laptop: your name over your rights, short
            assert page.locator("[data-person]").inner_text() == "Bo Lind\nrelease, go, ship and 11 more"
            assert one_row(page) and page.locator("[data-team-shown]").inner_text() == "wexby / wexby-platform"
            for sel in ("[data-team]", "[data-watch-badge]", "[data-goto] input", "[data-person] .hint"):
                assert page.locator(sel).evaluate(WHOLE), f"{sel} is cut at {width} px"
            assert says.is_hidden()
        you.click()                                      # your menu names every right, inside the page
        says.wait_for()
        assert says.inner_text() == f"Bo Lind\n{every} · signed in with Multica"
        box = page.locator("[data-who-menu]").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        assert page.evaluate("document.documentElement.scrollWidth") <= width
    finally:
        page.close()


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (400, "dark")])
def test_the_frame_menu_header_banners_and_phone_menu(frame, browser, width, scheme):
    """The menu by the job with every view at the place its own file gives it, the header's states and banners, and the
    phone's menu behind one button, the daily part first (`daily`: the first view a phone's menu lists)."""
    places, daily = stack_page.places(), stack_page.menu(phone=True)[0]
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    h, _ = sign_in(frame, "tok-ann")
    badge = page.locator("[data-watch-badge]")
    banners = lambda: page.locator("[data-banner]").evaluate_all("els => els.map((e) => e.dataset.banner)")  # noqa: E731
    wide = lambda: page.evaluate("document.documentElement.scrollWidth") <= width            # noqa: E731
    try:
        page.goto(frame.url)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))   # signed out, a 401 is no error
        badge.wait_for()
        _until(lambda: banners() == ["watch"], "the first run's problem line")    # writes off is the pill's state
        assert badge.inner_text() == "Rules on · writes off"
        watch_b = page.locator("header [data-banners] [data-banner=watch]")
        assert watch_b.locator(".banner-h").inner_text() == "The watch has not read the board yet."
        assert "Nothing is lost: events wait on the board." in watch_b.text_content()
        assert watch_b.locator("[data-banner-rule]").text_content() == "Rule: schedule.yml limits.watch."
        page.locator("[data-watch-open]").click()                       # the pill's popover says how the stack runs
        writes = page.locator("[data-watch-says] [data-banner=writes]")
        assert "Rule: connections.yml board.writes." in writes.inner_text()
        page.keyboard.press("Escape")
        writes.wait_for(state="detached")
        side, menu = page.locator("[data-side]"), page.locator("[data-menu]")
        goto = page.locator("[data-goto] input" if width > 760 else "[data-goto-open]")    # Go to (STK-3710); a phone's
        assert goto.is_visible() and goto.is_enabled()
        team, you = page.locator("[data-team]"), page.locator("[data-who-open]")
        assert team.get_attribute("title") == "Workspace wexby, repository wexby/api"
        if width > 760:                                  # a laptop: the menu beside, the repository and Go to above
            side.wait_for()                              # drawn once /api/counts answers
            assert side.is_visible() and not menu.is_visible()
            assert team.locator("[data-team-shown]").inner_text() == "wexby / api"
            assert one_row(page)                         # the header as the canvas's AppShell draws it
            key, box = (page.locator(s).bounding_box() for s in ("[data-goto] .kbd", "[data-goto] .goto-field"))
            assert box["x"] < key["x"] and key["x"] + key["width"] <= box["x"] + box["width"]   # `/` inside the box
            assert page.locator("[data-person]").inner_text() == "Ann Smith\nowner · signed in with Multica"
        else:                                            # a phone: the menu behind one button, the daily part first
            assert not side.is_visible() and menu.is_visible() and menu.get_attribute("aria-expanded") == "false"
            assert not team.is_visible() and you.is_visible()         # your name: for a screen reader alone
            assert page.locator("[data-person]").evaluate("e => e.getBoundingClientRect().width <= 1")
            menu.click()
            side.wait_for()                              # drawn once the click is in, not the instant after it
            assert menu.get_attribute("aria-expanded") == "true" and wide()
            assert page.locator(".side .top-l").first.locator("[data-view]").evaluate_all(
                "els => els.map((e) => e.dataset.view)") == [v for v in stack_page.menu(phone=True) if places[v][0] == "Now"]
            page.locator(f".side [data-view='{daily}']").click()
            page.wait_for_selector(f"[data-main][data-shown='{daily}'] .studio h1")
            side.wait_for(state="hidden")                # a pick folds the menu again
            assert menu.get_attribute("aria-expanded") == "false"
            assert page.locator("[data-phone-note]").count() == 0                   # the daily part, read here
        sign_out = page.locator("[data-who-menu] [data-sign-out]")
        assert sign_out.is_hidden() and you.get_attribute("aria-expanded") == "false"   # Sign out is in your menu
        you.focus()
        page.keyboard.press("Enter")                     # opened from the keyboard, Sign out next in the tab order
        sign_out.wait_for()
        assert you.get_attribute("aria-expanded") == "true" and wide()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.hasAttribute('data-sign-out')")
        page.keyboard.press("Escape")                    # Esc closes it, the focus back on you
        sign_out.wait_for(state="hidden")
        assert page.evaluate("document.activeElement.hasAttribute('data-who-open')")
        you.click()
        page.locator("[data-main]").click(position={"x": 5, "y": 5})                     # a click outside closes it
        sign_out.wait_for(state="hidden")
        assert you.get_attribute("aria-expanded") == "false"
        _menu(page)                                      # the work menu: three on top, three sections; Settings and
        heads = lambda: page.locator(".side .sec-h").evaluate_all("els => els.map((e) => e.textContent)")  # noqa: E731
        assert page.locator(".side").get_attribute("data-menu-shown") == "work"    # flows at its foot swaps in the
        assert heads() == ["Work", "Agents", "Reports"]                            # settings menu (STK-5188)

        def placed(settings: bool):                      # each view at its place, as its own file gives it
            for view, (area, label, *_) in places.items():
                if (area in stack_page.SETTINGS) == settings:
                    where = ".top-l" if area in ("Now", "Settings") else f".sec-nav[data-area='{area}']"
                    assert page.locator(f".side {where} [data-view='{view}'] > .name").inner_text() == label, view
        placed(False)
        page.locator(".side [data-menu-swap=settings]").click()
        assert page.locator(".side").get_attribute("data-menu-shown") == "settings"
        assert heads() == ["Setup", "Company", "Flows"]
        placed(True)
        files = next(v for v, (_, label, *_) in places.items() if label == "Files")        # a screen (STK-3735)
        assert page.locator(f".side .sec-nav[data-area=Setup] [data-view='{files}']").count() == 1
        flows, agents, setup = ([v for v in stack_page.menu() if places[v][0] == area][-1]
                                for area in ("Flows", "Agents", "Setup"))
        record = next(v for v, (_, label, *_) in places.items() if label == "Record")
        for view in (flows, agents, setup, record):      # Record opens at its first tab
            stack_page.menu_item(page, view).click()
            page.wait_for_selector(f"[data-main][data-shown='{view}'] .studio h1, [data-main][data-shown^='{view}:'] .studio h1")
            assert page.locator(f".side [data-view='{view}']").get_attribute("aria-current") == "page" and wide()
            read_here = width <= 760 and view != agents                 # the settings menu and Record: read on a phone
            assert page.locator("[data-phone-note]").count() == int(read_here), view
        def shown(state: str):                           # the pass says the ledger moved, and on its push the page
            frame.passed()                               # asks again for the header, as a screen change does
            stack_page.menu_item(page, daily).click()
            page.wait_for_selector(f"[data-main][data-shown='{daily}'] .studio h1")
            _until(lambda: page.locator("[data-watch-line]").get_attribute("data-state") == state, state)
        _pass(frame)
        _late(frame, 22, board_unread=True)
        shown("on")
        _until(lambda: banners() == ["watch", "board"], "two problem lines")     # writes off stays the pill's state
        assert page.locator("header [data-banner=watch] .banner-h").inner_text() == \
            "The watch last read the board 22 minutes ago."
        assert page.locator("[data-watch-line] .hint").count() == 0              # said once, by its line
        board = page.locator("header [data-banner=board]")
        assert board.locator(".banner-h").inner_text().startswith("Multica did not answer the setup check at ")
        assert ("Your words are kept and recorded on the next pass. Check that Multica is up, then run mand ready."
                in board.text_content() and wide())              # what is down, what is safe, what to do
        _say(frame, h, "watch")
        shown("watch")                   # a read mid-pass has the word, not yet the pass's cursors (core/watch.py run_once)
        _until(lambda: badge.inner_text() == "Watch week · day 1 of 7" and banners() == [], "the whole pass read")
        assert wide()
        _say(frame, h, "hold")
        shown("hold")
        assert badge.inner_text() == "Hold · new work waits" and wide()
        page.locator("[data-watch-open]").click()                            # its popover: who said it, and Release
        says = page.locator("[data-watch-says]")
        assert re.fullmatch(r"Ann Smith said hold at \d\d:\d\d", says.locator("[data-watch-sub]").inner_text())
        release = says.locator("[data-word=release]")
        release.get_by_role("button", name="Release").click()                 # the word pattern: asked, then said
        assert release.locator(".confirm .q").inner_text() == "Say release on WX-1? Agents get new items again."
        release.locator(".confirm .btn.primary").click()
        assert stack_page.word_said(page, release).startswith("You said release on WX-1 at ")
        page.keyboard.press("Escape")
        _pass(frame)
        shown("watch")
        assert errors == []
    finally:
        page.close()


LIBRARY = re.compile(r"\bLibrary\b")


def _py_strings(path: Path) -> list[str]:
    """Every string a module's code holds, but its docstrings."""
    import ast
    tree = ast.parse(path.read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


def test_no_word_the_app_or_its_server_shows_names_the_library():
    """UI29 took the Library out of the menu (STK-3709): its screens are Settings > Company's, Agents > Roles and
    Agents > Runner, so no word the app draws, nor a pull request's body the stack writes, sends a person there."""
    ui = Path(__file__).resolve().parents[1] / "ui" / "src"
    found = []
    for ts in sorted(ui.rglob("*.ts*")):
        found += [f"{ts.relative_to(ui)}: {line.strip()}" for line in _ts_code(ts.read_text()).splitlines()
                  if LIBRARY.search(line)]
    for py in sorted((Path(admin.__file__).parent).glob("*.py")):
        found += [f"{py.name}: {t}" for t in _py_strings(py)
                  if LIBRARY.search(t) and not t.startswith("/Library/")]   # macOS's folder (wake.py MANAGED): no word
    assert found == []
    assert "Sign in to Mandately" in _ts_code((ui / "shell" / "SignIn.tsx").read_text())     # strings are read


# --- Stop this run on a job of schedule.yml (STK-4762): the page's POST /api/jobs/<name>/stop ---------------------------
# Run now's twin (tests/test_run_now.py), never the board's `stop` lever; core.queue `stop_run` and what the schedulers
# do with it are tests/test_stop_this_run.py's.
STOP_AT = datetime.datetime(2026, 11, 16, 9, 30, tzinfo=datetime.timezone.utc)


def _going(frame, job: str, started: datetime.datetime) -> None:
    """The frame's page reads at STOP_AT; a scheduler that keeps running holds the schedule's jobs but the stack's own,
    and `job`'s last run started at `started` and has not finished."""
    from mandately.core import queue, schedule
    frame.keeper.clock = lambda: STOP_AT
    led = SQLiteLedger(frame.ledger)
    try:
        queue.hold(led, "queue", [j for j in schedule.load(frame.rules)
                                  if not (j.runnable and schedule.is_mand(j.run) and schedule.stack_job(j.run))],
                   STOP_AT - timedelta(hours=2))
        led.set_mark(f"{queue.MARK}{job}", queue.Run(job, started, started).mark())
    finally:
        led.db.close()


def _stop_marks(frame) -> tuple[dict, dict]:
    from mandately.core import queue
    led = SQLiteLedger(frame.ledger)
    try:
        return queue.stops(led), queue.runs(led)
    finally:
        led.db.close()


def test_stop_this_run_on_the_page_is_kept_as_the_signed_in_person_for_the_scheduler_holding_it(frame):
    _going(frame, "leaks", STOP_AT - timedelta(minutes=1))
    h, _ = sign_in(frame, "tok-bo")
    status, _, data = call(frame, "POST", "/api/jobs/leaks/stop", {}, headers=h)
    assert status == 200 and data == {"job": "leaks", "by": "bo@wexby.test", "name": "Bo Lind",
                                       "at": STOP_AT.isoformat(), "closed": False}, data
    waiting, runs = _stop_marks(frame)
    assert waiting["leaks"].by == "bo@wexby.test" and runs["leaks"].state == "unfinished"
    status, _, data = call(frame, "POST", "/api/jobs/leaks/stop", {}, headers=h)
    assert (status, data) == (409, {"error": "Bo Lind asked at 09:30 UTC to stop leaks's run. It stops on the "
                                             "scheduler's next beat. Nothing more was asked."})


def test_stop_this_run_on_the_page_closes_a_run_left_half_done_as_stopped(frame):
    _going(frame, "leaks", STOP_AT - timedelta(hours=1))                # its scheduler stopped mid-run
    h, _ = sign_in(frame, "tok-ann")
    status, _, data = call(frame, "POST", "/api/jobs/leaks/stop", {}, headers=h)
    assert status == 200 and data["closed"] is True and data["by"] == "ann@wexby.test", data
    waiting, runs = _stop_marks(frame)
    assert waiting == {} and (runs["leaks"].state, runs["leaks"].stopped) == ("stopped", "ann@wexby.test")


@pytest.mark.parametrize("token, job, status, says", [
    ("tok-cara", "leaks", 403, "Stopping a job's run needs `release` in people.yml, and you hold none, so nothing was "
                               "stopped. ann@wexby.test and bo may stop it."),
    ("tok-ann", "watch", 409, "Mandately's stack runs watch in its own service. No scheduler can end that service's "
                              "runs, so nothing was stopped."),
    ("tok-ann", "no%20such", 409, "no such is no job in schedule.yml, so nothing was stopped."),
    ("tok-ann", "skills", 409, "skills is not running, so nothing was stopped."),
])
def test_stop_this_run_on_the_page_is_refused_in_words_and_keeps_nothing(frame, token, job, status, says):
    _going(frame, "leaks", STOP_AT - timedelta(minutes=1))
    h, _ = sign_in(frame, token)
    got, _, data = call(frame, "POST", f"/api/jobs/{job}/stop", {}, headers=h)
    assert (got, data) == (status, {"error": says})
    waiting, runs = _stop_marks(frame)
    assert waiting == {} and runs["leaks"].state == "unfinished"


def test_stop_this_run_needs_a_sign_in(frame):
    _going(frame, "leaks", STOP_AT - timedelta(minutes=1))
    got, _, _ = call(frame, "POST", "/api/jobs/leaks/stop", {})
    assert got in (401, 403) and _stop_marks(frame)[0] == {}


# --- mand admin on a laptop, pointed at the team's stack (STK-3976, UI35; cli/laptop.py) ------------------------------
# The same app as the stack's page: the person signs in to the stack through it, every call but the rules files' is the
# stack's, the header says it is mand admin and names the stack; the rules files and their save stay the checkout's.
@pytest.mark.parametrize("flag, env, want", [
    ("https://mandately.wexby.test/", {"MANDATELY_UI_URL": "http://other"}, "https://mandately.wexby.test"),
    (None, {"MANDATELY_UI_URL": "https://mandately.wexby.test"}, "https://mandately.wexby.test"),
    (None, {}, "http://localhost:8780"),                       # the SSH tunnel mand up prints
])
def test_mand_admin_on_a_laptop_finds_its_stack_by_flag_then_mandately_ui_url_then_the_tunnel(flag, env, want):
    assert laptop.address(flag, env) == want


@pytest.mark.parametrize("bad, says", [("mandately.wexby.test", "your stack's page address"),
                                       ("ftp://wexby.test", "your stack's page address"),
                                       ("https://wexby.test/?a=1", "your stack's page address"),
                                       ("http://mandately.wexby.test", "https for another machine")])
def test_a_stack_address_that_is_no_page_address_or_sends_the_token_in_the_clear_is_refused(bad, says):
    with pytest.raises(laptop.CliError, match=f"--stack takes {says}"):
        laptop.address(bad, {})


@pytest.fixture
def on_laptop(frame):
    """`mand admin` in the frame's rules checkout, pointed at the frame's stack."""
    srv = admin.serve(frame.rules.parent, 0, token="t0ken", announce=lambda _: None,
                      stack=laptop.Stack(frame.url.rstrip("/")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_a_laptop_signs_in_to_its_stack_and_reads_its_screens_there_and_its_rules_files_here(frame, on_laptop):
    lap, own = on_laptop, {"X-Mand-Token": "t0ken"}
    status, _, data = call(lap, "GET", "/api/session")                  # without its token: nothing of the stack
    assert (status, data["mode"], "laptop" in data) == (200, "local", False)
    status, _, data = call(lap, "GET", "/api/session", headers=own)    # the stack's sign-in, for the page to draw
    assert (status, data["mode"], data["signed_in"], data["workspace"]) == (401, "team", False, "wexby")
    assert data["laptop"] == {"stack": frame.url.rstrip("/")}
    assert call(lap, "POST", "/api/sign-in", {"token": "tok-ann"})[0] == 403
    assert call(lap, "GET", "/api/watch", headers=own)[0] == 404        # signed out: no call goes to the stack
    status, head, data = call(lap, "POST", "/api/sign-in", {"token": "tok-ann"}, headers=own)
    assert (status, data["token"], data["person"]["id"]) == (200, "t0ken", "ann@wexby.test"), data
    assert "set-cookie" not in head                                     # the stack's session stays in mand admin
    stack, _ = sign_in(frame, "tok-ann")
    status, _, here = call(lap, "GET", "/api/watch", headers=own)       # a screen's call: the stack's answer
    assert status == 200 and here["badge"] == call(frame, "GET", "/api/watch", headers=stack)[2]["badge"]
    assert call(lap, "GET", "/api/words", headers={"X-Mand-Token": "wrong"})[0] == 403
    # the rules files are the checkout's, and saved there while signed in
    path = frame.rules / "lifecycle.yml"
    before = path.read_text()
    assert call(lap, "GET", "/api/state", headers=own)[2]["folder"] == str(frame.rules)
    opened = call(lap, "GET", "/api/file?path=lifecycle.yml", headers=own)[2]
    status, _, data = call(lap, "POST", "/api/save", {"path": "lifecycle.yml", "text": _lifecycle_edit(before),
                                                      "hash": opened["hash"]}, headers=own)
    assert status == 200 and path.read_text() == _lifecycle_edit(before), data
    assert call(lap, "POST", "/api/sign-out", {}, headers=own)[0] == 200
    assert call(lap, "GET", "/api/session", headers=own)[2]["signed_in"] is False
    assert call(frame, "GET", "/api/watch", headers=stack)[0] == 200    # Ann's own session on the stack stays


# What the screens' JavaScript may say only in the bar's stack banner, on mand admin with no stack (shell.js `notRead`).
STACK_ADVICE = ("your stack's page", "mand admin on this machine")
OUTSIDE_BANNER = """(() => { const b = document.body.cloneNode(true);
  b.querySelectorAll("[data-banner=stack]").forEach((e) => e.remove()); return b.textContent; })()"""


def _stack_banners(page) -> int:
    """How many times the page says its stack did not answer, read where it says so: in the header pill's popover
    (opened, read, closed again)."""
    page.locator("[data-watch-open]").click()
    page.locator("[data-watch-says]").wait_for()
    said = page.locator("[data-watch-says] [data-banner=stack]").count()
    page.keyboard.press("Escape")
    page.locator("[data-watch-says]").wait_for(state="detached")
    return said


def test_a_laptop_whose_stack_does_not_answer_reads_its_rules_and_says_so_once_in_the_header(repo, browser):
    """The bar's stack banner says once why and what to do; every screen of the menu then draws what comes from the
    stack as its one not-read line, and no text outside the banner gives stack advice (STK-3976 review)."""
    with socket.socket() as s:                                          # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        gone = f"http://127.0.0.1:{s.getsockname()[1]}"
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None, stack=laptop.Stack(gone))
    srv.name, srv.token = "Laptop with no stack", None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    frames = None
    try:
        status, _, data = call(srv, "GET", "/api/session", headers={"X-Mand-Token": "t0ken"})
        assert (status, data["mode"], data["laptop"]["down"]) == (200, "local", f"Your stack at `{gone}` did not answer.")
        frames = _Frames(srv, browser, 1280, "light", [])
        page, views, said, not_read, banners = frames.page, stack_page.menu(), {}, set(), {}
        frames.show(views[0])
        page.locator("[data-watch-open]").click()                      # the header pill says it, once
        banner = page.locator("[data-watch-says] [data-banner=stack]")
        assert page.locator("[data-watch-says] [data-banner]").count() == 1
        assert banner.locator(".banner-h").inner_text() == f"Your stack at {gone} did not answer."
        assert banner.locator(".banner-t").inner_text().startswith("Open the SSH tunnel that mand up printed, or start "
                                                                   "mand admin with --stack")
        assert banner.locator("code").all_inner_texts()[:4] == [gone, "mand up", "mand admin", "--stack"]
        assert "MANDATELY_UI_URL" in banner.locator("[data-banner-rule]").inner_text()
        page.keyboard.press("Escape")
        assert page.locator("[data-sign-in]").count() == 0
        assert len(views) >= 25, views
        for view in views:
            frames.show(view)
            text = page.evaluate(OUTSIDE_BANNER)
            banners[view] = _stack_banners(page)                       # said once, on every screen, where it draws it
            said.update({view: [a for a in STACK_ADVICE if a in text]} if any(a in text for a in STACK_ADVICE) else {})
            if page.locator("[data-main] [data-not-read]").count():
                not_read.add(view)
                assert set(page.locator("[data-main] [data-not-read]").all_inner_texts()) <= {
                    "Not read yet: this comes from your stack."} | {
                    f"Not read yet: this comes from your stack. In a terminal, {c} does the same." for c in
                    ("mand ready", "mand export", "mand agents check", "mand skills check", "mand upgrade")}, view
        assert said == {}, said
        assert len(not_read) >= 25, not_read                           # each screen that reads the stack says so
        assert {v: n for v, n in banners.items() if n != 1} == {}
    finally:
        if frames:
            frames.page.close()
        srv.shutdown()
        srv.server_close()


def test_a_laptop_signed_in_to_its_stack_names_it_in_the_header_and_saves_rules_to_the_checkout(frame, on_laptop,
                                                                                                 browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        page.goto(on_laptop.url)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        stack_page.on_laptop(type("Lap", (), {"name": "Laptop", "stack": frame})(), page)
        assert page.locator("[data-person]").inner_text().startswith("Ann Smith")
        assert "token=t0ken" in page.url
        open_view(page, on_laptop.url, "file:lifecycle.yml", token="t0ken")      # its page in the app (STK-4287)
        page.locator("[data-tab=text]").click()
        main = page.locator("[data-main]")                           # a laptop saves to its checkout: no pull request
        main.get_by_role("button", name="Save", exact=True).wait_for()
        assert main.get_by_role("button", name="Save", exact=True).count() == 1
        assert main.get_by_role("button", name="Open as a pull request").count() == 0
    finally:
        page.close()


# --- Go to, the sign-in's scenarios and the patterns (STK-3710; the canvas's AppShell and AppSignIn) --------------------
# Go to finds an issue (the ledger's, stored by core.reads; the board's search only for a title the ledger lacks), a
# screen, a setting and a word; each sign-in scenario says its own line; a word, a setting, "Not built yet", a control
# you may not use and people and agents are each one function every screen calls.
ISSUES = {"WX-7": ("Refund a partial order", "building"), "WX-8": ("Ship the refunds page", "in_review"),
          "WX-12": ("Release notes for 0.1.0", "todo")}


def _issues(srv) -> None:
    """Three board issues on the stack's ledger, as the watch's pass records them."""
    led = SQLiteLedger(srv.ledger)
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        for n, (key, (title, state)) in enumerate(ISSUES.items()):
            led.put(Row(f"board:{key}", "request", state, now - timedelta(hours=3 - n), now, data={"title": title}))
    finally:
        led.db.close()


def _goto(srv, h: dict, q: str) -> dict:
    status, _, data = current(srv, "/api/goto?q=" + q.replace(" ", "+"), headers=h)
    assert status == 200, data
    return data


def test_go_to_finds_an_issue_a_setting_and_a_word_and_the_board_only_for_a_title_the_ledger_lacks(frame, multica):  # noqa: F811
    h, _ = sign_in(frame, "tok-ann")
    _issues(frame)
    d = _goto(frame, h, "WX-7")                         # an issue by its key, whole
    assert d["issue"][0] == {"key": "WX-7", "title": "Refund a partial order", "state": "building"}
    assert [i["key"] for i in _goto(frame, h, "wx-1")["issue"]] == ["WX-12"]     # a key it starts
    assert [i["key"] for i in _goto(frame, h, "refund")["issue"]] == ["WX-7", "WX-8"]   # by title, a word's start
    assert d["board"] is None and "/api/issues/search" not in multica.calls       # the ledger had it: no board search
    led = SQLiteLedger(frame.ledger)
    try:
        # from the page's snapshot in memory, made once a snapshot (STK-5472): no stored read written or parsed
        assert led.db.execute("SELECT count(*) FROM read_store WHERE key = 'goto'").fetchone()[0] == 0
        led.put(Row("board:WX-77", "request", "todo", datetime.datetime.now(datetime.timezone.utc),
                    datetime.datetime.now(datetime.timezone.utc),
                    data={"title": "Refund a gift card"}))
    finally:
        led.db.close()
    assert [i["key"] for i in _goto(frame, h, "gift card")["issue"]] == ["WX-77"]      # the snapshot moved on with it

    s = _goto(frame, h, "sign-in length")["setting"]   # a setting by its schema's title, with its file and key
    assert s[0]["title"] == "Sign-in length" and (s[0]["file"], s[0]["key"]) == ("people.yml", "session_hours")
    assert _goto(frame, h, "session_recheck")["setting"][0]["title"] == "Token check"     # and by its key
    w = _goto(frame, h, "rollf")["word"]               # a word, with what it does and who may say it
    assert w == [{"word": "rollforward", "does": "After a failed ship: keep it, and ship the fix next.", "own": False,
                  "right": "ship", "rule": "people.yml `roles.ship`"}]
    assert _goto(frame, h, "hold")["word"][0]["rule"] == "people.yml: anyone it names"

    multica.routes["/api/issues/search"] = {"issues": [{"identifier": "WX-44", "title": "Partial refunds by card",
                                                        "status": "todo"}]}
    d = _goto(frame, h, "by card")                     # no issue on the ledger: the board's search, as Ann
    assert d["board"] == "searched" and d["issue"] == [{"key": "WX-44", "title": "Partial refunds by card",
                                                         "state": "todo", "from": "board"}]
    multica.routes["/api/issues/search"] = (500, {})
    d = _goto(frame, h, "by card")
    assert d["issue"] == [] and d["board"].startswith("Mandately could not search your board just now")

    status, _, data = call(frame, "GET", "/api/goto?q=WX-7")        # signed out: refused, and says so
    assert status == 401 and data == {"error": "You are signed out. Sign in with Multica again.", "signed_in": False,
                                      "scenario": "signed_out"}


def test_go_to_offers_the_teams_own_words_from_lifecycle_yml():
    import dataclasses
    pol = dataclasses.replace(policy.load(policy.DEFAULT_PACK), words={"expedite": "release"},
                              word_class={"expedite": "expedite"})
    listed = goto_cli.words(pol)
    assert [w["word"] for w in listed[:11]] == [w for w, _ in goto_cli.WORDS]
    assert listed[-1] == {"word": "expedite", "does": "Your team's word for release, for class expedite work.",
                          "own": True, "stands_for": "release", "right": "release", "rule": "people.yml `roles.release`"}
    assert goto_cli.matching_words(listed, "exped")[0]["word"] == "expedite"
    assert goto_cli.issues([{"key": "WX-412", "title": "", "state": ""}], "412")[0]["key"] == "WX-412"  # a bare number


def test_each_sign_in_scenario_says_its_own_line_and_the_session_names_who_may_give_each_word(frame, multica):  # noqa: F811
    said = lambda token: call(frame, "POST", "/api/sign-in", {"token": token})       # noqa: E731
    host = urlsplit_host(multica.url)
    cases = [("tok-nobody", "wrong_token", f"Multica at {host} did not accept that token."),
             ("tok with spaces", "wrong_token", "That is no Multica token. Copy it again from Multica, with nothing "
                                                "around it."),
             ("tok-elsewhere", "not_in_workspace", f"That account is not in the workspace wexby on Multica at {host}."),
             ("tok-builder", "agent", "Builder is an agent's account in people.yml. Sign in with your own account."),
             ("", "empty", "Paste your Multica token to sign in.")]
    for token, scenario, line in cases:
        status, _, data = said(token)
        assert (status, data["scenario"], data["signed_in"]) == (401, scenario, False), token
        assert data["error"].startswith(line), token
    multica.down = True
    status, _, data = said("tok-ann")
    assert (status, data["scenario"]) == (401, "down")
    assert data["error"] == f"Multica at {host} answered 503, so your token was not checked. Try again in a minute."
    multica.down = False
    status, _, data = call(frame, "GET", "/api/session")
    assert status == 401 and data["keeps"] == "memory" and "rights" not in data       # no session key: memory only
    h, _ = sign_in(frame, "tok-ann")
    me = call(frame, "GET", "/api/session", headers=h)[2]
    assert me["rights"]["release"] == {"who": ["Ann Smith", "bo"], "rule": "people.yml `roles.release`"}
    assert me["rights"]["ship"]["who"] == ["Ann Smith"] and me["rights"]["owner"]["who"] == ["Ann Smith"]
    assert "builder@wexby.test" not in me["rights"]["anyone"]["who"]                   # agents never sign in
    assert (me["words"]["ship"], me["words"]["pause"]) == ({"right": "ship", "rule": "people.yml `roles.ship`"},
                                                          {"right": "release", "rule": "people.yml `roles.release`"})
    sign_in(frame, "tok-bo")                            # a name once Multica gave it
    assert call(frame, "GET", "/api/session", headers=h)[2]["rights"]["go"]["who"] == ["Ann Smith", "Bo Lind"]


def test_a_post_whose_length_is_negative_or_no_number_is_refused_at_once_before_any_sign_in(frame):
    # a negative length read until the client hung up, so each such request held a thread of the page for good, and
    # one that was no number dropped the connection unanswered; /api/sign-in reads its body before any session check
    for length in ("-1", "ten"):
        status, _, data = call(frame, "POST", "/api/sign-in",
                               headers={"Content-Type": "application/json", "Content-Length": length})
        assert (status, data) == (400, {"error": "Send JSON."}), length
    # a good length with the trailing space the header parser keeps still reads its body
    status, _, data = call(frame, "POST", "/api/sign-in", {}, headers={"Content-Length": "2 "})
    assert (status, data.get("scenario")) == (401, "empty")


def urlsplit_host(url: str) -> str:
    return url.split("://", 1)[1]


def _shot(page, tmp_path, name: str, width: int, scheme: str) -> None:
    stack_page.snap(page, tmp_path / f"{name}-{width}-{scheme}.png", full_page=True)


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_the_sign_in_scenarios_and_go_to_in_the_browser(frame, browser, multica, tmp_path, width,  # noqa: F811
                                                                      scheme):
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    status = page.locator("[data-sign-in-status]")
    wide = lambda: page.evaluate("document.documentElement.scrollWidth") <= width            # noqa: E731

    def sign(token: str, scenario: str) -> str:
        page.fill("#mand-token", token)
        page.click("button[type=submit]")
        page.locator(f"[data-sign-in-scenario={scenario}]").wait_for()
        return status.inner_text()
    try:
        _issues(frame)
        page.goto(frame.url)
        page.locator("[data-sign-in]").wait_for()
        assert page.locator("[data-token-goes]").inner_text() == (
            f"Mandately sends it to your team's Multica at {urlsplit_host(multica.url)} only, keeps it in memory "
            "while you are signed in, and never writes it down.")
        assert status.inner_text() == "" and page.locator("[data-goto] input").count() == 0
        _shot(page, tmp_path, "signin", width, scheme)
        assert sign("tok-nobody", "wrong_token").startswith("Multica at ") and "bad" in status.get_attribute("class")
        assert sign("tok two", "wrong_token").startswith("That is no Multica token.")
        _shot(page, tmp_path, "signin-wrong-token", width, scheme)
        assert sign("tok-elsewhere", "not_in_workspace").startswith("That account is not in the workspace wexby")
        assert sign("tok-builder", "agent") == "Builder is an agent's account in people.yml. Sign in with your own account."
        multica.down = True
        assert sign("tok-ann", "down").endswith("so your token was not checked. Try again in a minute.")
        assert "warn" in status.get_attribute("class") and wide()
        _shot(page, tmp_path, "signin-multica-down", width, scheme)
        multica.down = False
        out = []                                         # once signed out, a read still on its way is refused: no error
        page.on("console", lambda m: m.type == "error" and not (out and "status of 401" in m.text)
                and errors.append(m.text))
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")

        goto, found = page.locator("[data-goto] input"), page.locator("[data-goto-list]")
        group = lambda kind: found.locator(f"[data-goto-group={kind}] .goto-r")              # noqa: E731
        page.locator("[data-main]").focus()
        page.keyboard.press("/")                         # the slash key, from anywhere outside a field
        assert page.evaluate("document.activeElement.dataset.gotoQ") == ""
        goto.press_sequentially("ship")
        group("word").first.wait_for()
        assert group("issue").first.inner_text().startswith("WX-8 Ship the refunds page")
        assert {"Work · Ships", "Flows · Ships"} <= set(group("screen").locator(".goto-n").all_inner_texts())
        assert group("setting").count() >= 1 and group("word").first.locator(".goto-n").inner_text() == "ship"
        assert found.locator("[data-goto-group]").evaluate_all("els => els.map((e) => e.dataset.gotoGroup)") == \
            ["issue", "screen", "setting", "word"] and wide()
        _shot(page, tmp_path, "goto", width, scheme)
        goto.press("Escape")                             # Esc closes it: on a phone the field too, behind its button
        phone = width <= 760                             # (shell/GoTo.tsx `data-goto-open`)
        toggle = page.locator("[data-goto-open]") if phone else goto
        assert found.is_hidden() and toggle.get_attribute("aria-expanded") == "false"
        toggle.click()
        goto.fill("")
        goto.press_sequentially("wx-7")
        group("issue").first.wait_for()
        goto.press("Enter")                              # Enter opens the first: the issue page
        page.wait_for_selector("[data-main][data-shown$=':WX-7']")
        page.keyboard.press("/")
        goto.press_sequentially("runner")
        group("screen").first.wait_for()
        goto.press("Enter")
        runner = next(v for v, (_, label, *_) in stack_page.places().items() if label == "Runner")
        page.wait_for_selector(f"[data-main][data-shown='{runner}'] .studio h1")
        page.keyboard.press("/")
        goto.press_sequentially("sign-in length")
        group("setting").first.wait_for()
        assert group("setting").first.inner_text().startswith("Sign-in length\nsetting · people.yml · session_hours")
        goto.press("Enter")                              # a setting a screen holds opens there (/api/goto), not in Files
        page.wait_for_selector("[data-main] [data-setting='people.yml session_hours'] [data-setting-layers]")
        assert page.locator("[data-main]").get_attribute("data-shown") == next(
            f["place"] for f in admin.fields()["fields"] if (f["file"], f["key"]) == ("people.yml", "session_hours"))
        page.keyboard.press("/")
        goto.press_sequentially("rollforward")
        group("word").first.wait_for()
        assert group("word").first.locator(".hint").inner_text() == \
            "word · After a failed ship: keep it, and ship the fix next."
        goto.press("Escape")
        if not phone:                                    # a phone's field went with it
            goto.fill("")
        out.append(True)
        _sign_out(page)                                  # from your menu, at a phone's width too
        assert sign_out_line(page) == "You are signed out. Sign in with Multica again."
        assert "warn" in status.get_attribute("class") and page.locator("[data-goto] input").count() == 0
        _shot(page, tmp_path, "signin-signed-out", width, scheme)
        assert errors == []
    finally:
        page.close()


def sign_out_line(page) -> str:
    page.locator("[data-sign-in-scenario=signed_out]").wait_for()
    return page.locator("[data-sign-in-status]").inner_text()


# --- the setting everywhere (STK-4063; UI21, UI30, UI35) ---------------------------------------------------------------
TEST_SCHEMA = {"type": "object", "properties": {
    "hours": {"type": "integer", "title": "Hours", "description": "How long.", "minimum": 1, "maximum": 48},
    "share": {"type": "number", "title": "Share", "exclusiveMinimum": 0},
    "name": {"type": "string", "title": "Name", "pattern": "^[a-z]+$", "maxLength": 20},
    "on": {"type": "boolean", "title": "On"},
    "mode": {"enum": ["fast", "slow"], "title": "Mode"},
    "since": {"type": "string", "format": "date", "title": "Since"},
    "day": {"type": "string", "x-date": True, "title": "Day"},
    "tags": {"type": "array", "title": "Tags", "items": {"type": "string"}},
    "models": {"type": "array", "title": "Models", "x-map": "model", "items": {"type": "object", "properties": {
        "model": {"type": "string"}, "input": {"type": "number", "title": "Input", "minimum": 0},
        "source": {"type": "string", "title": "Source"}, "nested": {"type": "object", "properties": {}}}}},
    "block": {"type": "object", "title": "Block", "properties": {"a": {"type": "string"}}}}}


def test_a_setting_draws_its_field_by_its_schemas_type(tmp_path, monkeypatch):
    """Each control type, from a test schema: a whole number with its least and most, a number, a text with its
    pattern, a switch, a pick, a date (`format: date` or `x-date`), chips for a list of texts, a row of an `x-map`
    table as its columns, and a block whose every key a field draws as a row of them too (STK-4069: ship.yml
    `deploy.owed`, whose three go together); a table as a whole no field fits, None, and so changed in Files."""
    from mandately.core import schema as core_schema
    (tmp_path / "test.yml.json").write_text(json.dumps(TEST_SCHEMA))
    monkeypatch.setattr(core_schema, "DIR", tmp_path)
    core_schema._load.cache_clear()
    try:
        drawn = lambda *key: admin.control("test.yml", list(key), core_schema.at_path("test.yml", list(key)))  # noqa: E731
        assert drawn("hours") == {"kind": "integer", "min": 1, "max": 48}
        assert drawn("share") == {"kind": "number", "min": 0, "max": None}
        assert drawn("name") == {"kind": "text", "pattern": "^[a-z]+$", "min": None, "max": 20}
        assert drawn("on") == {"kind": "switch"}
        assert drawn("mode") == {"kind": "pick", "options": ["fast", "slow"]}
        assert drawn("since") == drawn("day") == {"kind": "date"}
        assert drawn("tags") == {"kind": "chips", "options": None, "pattern": None}
        assert drawn("models", "opus") == {"kind": "row", "columns": [
            {"key": "input", "title": "Input", "help": "", "kind": "number", "min": 0, "max": None},
            {"key": "source", "title": "Source", "help": "", "kind": "text", "pattern": None, "min": None, "max": None}]}
        assert drawn("block") == {"kind": "row", "columns": [
            {"key": "a", "title": "a", "help": "", "kind": "text", "pattern": None, "min": None, "max": None}]}
        assert drawn("models") is None
    finally:
        core_schema._load.cache_clear()


def test_a_setting_draws_a_list_of_rows_a_path_with_its_repository_a_words_command_and_a_zones_match():
    """STK-4065's kinds, from the real schemas: a list of rows as its columns (known_red), a path pattern that may name
    its repository as a repository and a path (go_paths, STK-3004) but a pattern that takes any text as chips
    (keys.reads `files`, one pattern or a list), a word as a row written as its command alone (`short`), and a zone's
    match as its own columns."""
    from mandately.core import schema as core_schema
    drawn = lambda f, *key: admin.control(f, list(key), core_schema.at_path(f, list(key)))  # noqa: E731
    red = drawn("sensitive.yml", "known_red")
    assert red["kind"] == "rows" and [c["key"] for c in red["columns"]] == ["repo", "check", "issue"]
    assert drawn("sensitive.yml", "go_paths")["kind"] == drawn("sensitive.yml", "steward", "merges")["kind"] == "paths"
    assert drawn("sensitive.yml", "keys", "names")["kind"] == "chips"
    reads = drawn("sensitive.yml", "keys", "reads")
    assert [(c["key"], c["kind"]) for c in reads["columns"]] == [("files", "chips"), ("read", "text")]
    word = drawn("lifecycle.yml", "words", "expedite")
    assert (word["kind"], word["short"], [c["key"] for c in word["columns"]]) == ("row", "command", ["command", "class"])
    zone = drawn("zones.yml", "zones", "agents")
    assert [(c["key"], c["kind"]) for c in zone["columns"]] == [("match", "row"), ("keys", "chips"), ("writes", "chips"),
                                                                ("push", "switch")]
    assert [c["key"] for c in zone["columns"][0]["columns"]] == ["label", "name"]
    assert not admin._names_repo("[^!]") and admin._names_repo(
        core_schema.at_path("sensitive.yml", ["go_paths"])["items"]["pattern"])


def test_the_layer_line_names_the_team_the_pack_a_code_constant_or_not_set(repo):
    a = admin.Admin(repo)
    owner = a.where("people.yml", "owner")
    assert owner["line"] == "team · people.yml · owner · this one counts" and owner["counts"] == "team"
    assert [(x["layer"], x["counts"]) for x in owner["layers"]] == [("default pack", False), ("company", False),
                                                                   ("team", True)]
    company = owner["layers"][1]
    assert (company["set"], company["value"], company["file"]) == (False, None, None)      # named, empty (UI30)
    assert owner["docs"] == "https://mandately.dev/reference/rules/people" and owner["rule"] == {"file": "people.yml", "key": "owner"}
    cur = a.where("prices.yml", "currency")                     # the folder has no prices.yml: the pack's counts
    assert cur["line"] == "the default pack · packs/default/prices.yml · currency" and cur["value"] == "USD"
    assert cur["missing"] == "Your folder has no prices.yml: this writes the default pack's with your change."
    rounds = a.where("classes.yml", ["review_rounds"])
    assert rounds["line"] == "Mandately's own default · core/policy.py · ROUNDS" and rounds["value"] is None
    assert rounds["own_default"] == {"layer": "Mandately's own default", "file": "core/policy.py", "key": "ROUNDS",
                                     "value": 2}                       # a change says "was 2, Mandately's own default"
    assert a.where("people.yml", "timezone")["own_default"]["value"] is None          # a function's: no one value
    wait = a.where("lifecycle.yml", "request.states.in_review.timeout_h")
    assert wait["line"] == "not set" and wait["title"] == "Hours it may wait"
    assert wait["unset"] == "Nobody is asked because of how long it waits. Its time limits may still ask once, as " \
                            "selection.yml stalled says."              # its schema's `x-unset`, said after "not set"
    assert wait["control"] == {"kind": "number", "min": 0, "max": None}
    assert wait["hash"] == admin.digest((repo / ".mandately" / "lifecycle.yml").read_text())
    (repo / ".mandately" / "routing.yml").write_text("format: 1\n")       # a file no pack holds: company, then team
    assert [x["layer"] for x in a.where("routing.yml", "format")["layers"]] == ["company", "team"]
    model = a.where("prices.yml", '["models", "claude-opus-5-5"]')        # a key given as JSON keeps its parts whole
    assert model["key"] == ["models", "claude-opus-5-5"] and model["control"]["kind"] == "row"


def _drawn_unset(f) -> bool:
    """Whether a setting can draw `f` with no value and no default of Mandately's own: neither its own default nor the
    default pack's row the loader reads in its place names one, and a key its file may leave out (one required up to
    the row it is in, or up to a file the default pack holds, always has a value)."""
    from mandately.cli import page
    from mandately.core import schema as core_schema
    key = list(f.key)
    if page.own_default(f.file, key) is not None or page.column_default(f.file, key) is not None:
        return False
    pack = None if "<" in f.file else page.doc_of(f.file, page.text_of(policy.DEFAULT_PACK, f.file))
    if pack is not None and ".".join(key) in policy.PACK_ROWS.get(f.file, ()) and page.get(pack, key)[1]:
        return False
    name, parts = admin.schema_name(f.file), ["x" if p == "*" else p for p in key]
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] in ("[]", "x"):
            return False
        above = core_schema.at_path(name, parts[:i]) if i else core_schema.schema(name)
        if parts[i] not in (above.get("required") or ()):
            return True
        if i and parts[i - 1] in ("[]", "x"):
            return False
    return pack is None or f.file in page.OWN_ONLY


def test_every_field_a_screen_holds_says_what_it_means_unset():
    """STK-4103: "not set" always says what it means. A setting says the screen's own words for an unset value
    (`says(null)`), else its schema's `x-unset`, else Mandately's own default names its file and constant on the layer
    line: so every field a screen's registry holds (`Screen.fields`, as Settings > Files reads them), and each key of a
    block Company draws key by key (`consent_fix.role`), that can be drawn with no value has an `x-unset` or a default
    of Mandately's own, whatever the screen says, and the copy lint reads the schemas."""
    from mandately.cli import company, page
    from mandately.core import schema as core_schema
    blocks = [(company.SCREEN, page.Field(name, tuple(k), "company"))       # a block Company draws key by key
              for name in company.EDITED for k in company.setting_keys(name, page.layers(policy.DEFAULT_PACK, name))
              if len(k) > 1 and not (core_schema.at_path(name, k[:1]) or {}).get("x-map")]
    lacking = []
    for s, f in [*admin.FIELDS, *blocks]:
        node = core_schema.at_path(admin.schema_name(f.file), ["x" if p == "*" else p for p in f.key])
        assert node is not None, (s.name, f.file, f.key)
        if _drawn_unset(f) and not str(node.get("x-unset") or "").strip():
            lacking.append(f"{s.name}: {f.file} {'.'.join(f.key)}")
    assert lacking == [], "a field says a bare \"not set\": give its schema node an x-unset sentence\n" + "\n".join(lacking)
    for name in core_schema.names():                    # one sentence each, as the line says it after "not set: "
        for at, node in _nodes(core_schema.schema(name)):
            said = node.get("x-unset")
            if said is not None:
                assert isinstance(said, str) and said[:1].isupper() and said.endswith("."), (name, at, said)
                assert "`" not in said and "\u2014" not in said, (name, at, said)


def _nodes(node, at=""):
    """Every mapping of a schema, with where it sits."""
    if isinstance(node, dict):
        yield at, node
        for k, v in node.items():
            yield from _nodes(v, f"{at}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _nodes(v, f"{at}/{i}")


def test_a_key_the_schema_does_not_name_is_refused_naming_the_file_and_the_path(repo):
    a = admin.Admin(repo)
    with pytest.raises(admin.Refused, match=r"^lifecycle.yml: request.nope is no key of lifecycle.yml, so there is no "
                                            r"field for it.$"):
        a.where("lifecycle.yml", "request.nope")
    with pytest.raises(admin.Refused, match="no key of people.yml"):
        a.setting({"file": "people.yml", "key": ["owners"], "value": ["ann"], "hash": None})
    with pytest.raises(admin.Refused, match="no key of people.yml"):
        a.setting({"file": "people.yml", "ops": [{"op": "set", "key": ["owners"], "value": []}], "hash": None})
    with pytest.raises(admin.Refused, match="is no rules file"):
        a.where("../secret.yml", "a")


# Each key STK-5766 put on a screen, with a value a person may give there: a screen draws it as a field, and its change
# is the setting's one change on the file, as Settings > Files would write it, which the check passes.
PLACED = [
    ("lifecycle.yml", ["asks", "closed_days"], 3),
    ("lifecycle.yml", ["asks", "no_words"], ["no", "not", "hold"]),
    ("lifecycle.yml", ["asks", "roles"], ["Conductor"]),
    ("lifecycle.yml", ["asks", "tell", "role"], "Conductor"),
    ("lifecycle.yml", ["asks", "tell", "late_days"], 5),
    ("lifecycle.yml", ["asks", "tell", "quiet"], ["bounds"]),
    ("lifecycle.yml", ["asks", "also", "release"], ["appetite"]),
    ("lifecycle.yml", ["asks", "reach"], [{"when": [], "then": "inbox", "why": "each ask reaches its person"}]),
    ("lifecycle.yml", ["step", "refuse"], [{"pattern": "rm -rf", "why": "it removes files"}]),
    ("lifecycle.yml", ["step", "conditions"], [{"pattern": "^after", "why": "it waits for something"}]),
    ("lifecycle.yml", ["change", "reruns"], 1),
    ("lifecycle.yml", ["test_command"], "python -m pytest tests -q"),
    ("lifecycle.yml", ["main", "flaky_days"], 5),
    ("lifecycle.yml", ["main", "wake", "role"], "Reviewer"),
    ("lifecycle.yml", ["landing", "quiet_min"], 30),
    ("lifecycle.yml", ["landing", "refused", "role"], "Reviewer"),
    ("lifecycle.yml", ["plans", "refuses"], ["closed"]),
    ("lifecycle.yml", ["hold", "lifted_by"], ["release"]),
    ("lifecycle.yml", ["learnings", "metadata"], "learnings"),
    ("lifecycle.yml", ["hosts", "first_line"], "(?i)^host session"),
    ("lifecycle.yml", ["holders"], [{"when": [], "then": "give", "why": "nobody holds work"}]),
    ("playbooks.yml", ["playbooks", "change", "phases", "1", "again"],
     [{"when": [], "then": "stay", "why": "it is done once"}]),
    ("lifecycle.yml", ["cracks", "after_min"], 30),
    ("lifecycle.yml", ["repeats", "times"], 3),
    ("lifecycle.yml", ["signature"], "Posted by Mandately for Wexby."),
]


@pytest.mark.parametrize("file,key,value", PLACED, ids=[".".join(k) for _, k, _ in PLACED])
def test_a_key_placed_on_its_screen_is_a_field_there_and_its_change_writes_the_file_as_files_would(repo, file, key, value):
    """STK-5766: a screen's `fields` name the key (`[]` and `*` for a row; which screen, its own test file says),
    `/api/where` draws a field for it, and its change is the ops a Files edit of that key makes, each under the key,
    with the lines it changes, which the check passes."""
    from mandately.core import schema as core_schema
    placed = {admin.canonical(f.file, f.key) for _, f in admin.FIELDS if f.file == file}
    at = admin.canonical(file, key)
    assert any(at[:len(p)] == p for p in placed) and (file, ".".join(key)) not in admin.FILES_ONLY, at
    a = admin.Admin(repo)
    w = a.where(file, key)
    assert w["control"] is not None, w["title"]
    if value is not None and w["value"] == value:
        pytest.fail(f"{'.'.join(key)}: the value given is the one it has")
    got = a.setting({"file": file, "key": key, "value": value, "hash": w["hash"]})
    assert got["changed"] and got["ok"], got["problem"]
    assert all(o["key"][:len(key)] == key or key[:len(o["key"])] == o["key"] for o in got["entry"]["ops"]), got["entry"]
    assert core_schema.at_path(file, key) is not None and got["lines"]


def test_a_settings_diff_is_the_one_line_it_sets_or_puts_and_a_missing_file_starts_from_the_pack(repo):
    a = admin.Admin(repo)
    folder = repo / ".mandately"
    w = a.where("lifecycle.yml", "request.states.in_review.timeout_h")
    put = a.setting({"file": "lifecycle.yml", "key": w["key"], "value": 24, "hash": w["hash"]})
    assert put["lines"] == ["-    in_review: {owner: reviewer, category: started}",
                            "+    in_review: {owner: reviewer, category: started, timeout_h: 24}"]
    assert (put["ok"], put["problem"], put["missing"]) == (True, None, None)
    assert put["entry"] == {"path": "lifecycle.yml", "hash": w["hash"],
                            "ops": [{"op": "put", "key": w["key"], "value": 24}]}
    w = a.where("people.yml", "owner")
    set_ = a.setting({"file": "people.yml", "key": "owner", "value": ["ann@wexby.test"], "hash": w["hash"]})
    assert set_["entry"]["ops"][0]["op"] == "set" and len(set_["lines"]) == 2
    assert set_["lines"][1].startswith("+owner: [ann@wexby.test]   # the accountable person")     # its comment stays
    w = a.where("prices.yml", ["models", "claude-opus-5-5"])
    row = a.setting({"file": "prices.yml", "key": w["key"], "value": {**w["value"], "input": 6}, "hash": w["hash"]})
    assert row["entry"] == {"path": "prices.yml", "hash": None,                   # the folder has none: hash None
                            "ops": [{"op": "set", "key": ["models", "claude-opus-5-5", "input"], "value": 6}]}
    assert row["missing"] == "Your folder has no prices.yml: this writes the default pack's with your change."
    assert [x[0] for x in row["lines"]] == ["-", "+"] and "input: 6" in row["lines"][1]
    cleared = {k: v for k, v in w["value"].items() if k != "input"}       # a column cleared: removed, and refused
    gone = a.setting({"file": "prices.yml", "key": w["key"], "value": cleared, "hash": w["hash"]})
    assert gone["entry"]["ops"] == [{"op": "remove", "key": ["models", "claude-opus-5-5", "input"]}]
    assert gone["lines"] == ["-  claude-opus-5-5:   {input: 4,    output: 20,   cache_read: 0.20, cache_write: 5,     "
                             'source: "https://platform.claude.com/docs/en/about-claude/pricing", as_of: 2026-11-03}',
                             "+  claude-opus-5-5: {output: 20, cache_read: 0.2, cache_write: 5, source: "
                             "'https://platform.claude.com/docs/en/about-claude/pricing', as_of: 2026-11-03}"]
    assert gone["ok"] is False and "input" in gone["problem"], gone["problem"]
    block = (policy.DEFAULT_PACK / "prices.yml").read_text().replace(        # a row written a column a line
        "  claude-opus-5-5:   {input: 4,    output: 20,   cache_read: 0.20, cache_write: 5,     "
        'source: "https://platform.claude.com/docs/en/about-claude/pricing", as_of: 2026-11-03}',
        "  claude-opus-5-5:\n    input: 4\n    output: 20\n    cache_read: 0.20\n    cache_write: 5\n"
        '    source: "https://platform.claude.com/docs/en/about-claude/pricing"\n    as_of: 2026-11-03')
    (folder / "prices.yml").write_text(block)
    w = a.where("prices.yml", ["models", "claude-opus-5-5"])
    one = a.setting({"file": "prices.yml", "key": w["key"], "hash": w["hash"],
                     "value": {**{k: v for k, v in w["value"].items() if k != "input"}, "output": None}})
    assert one["entry"]["ops"] == [{"op": "remove", "key": ["models", "claude-opus-5-5", k]} for k in ("input", "output")]
    assert one["lines"] == ["-    input: 4", "-    output: 20"]                  # each its one `-` line
    assert one["ok"] is False and "input" in one["problem"], one["problem"]   # every column is required: said in words
    (folder / "prices.yml").unlink()
    same = a.setting({"file": "people.yml", "key": "owner", "value": a.where("people.yml", "owner")["value"],
                      "hash": a.where("people.yml", "owner")["hash"]})
    assert (same["changed"], same["lines"]) == (False, [])
    assert not (folder / "prices.yml").exists()                                  # nothing is written


def test_a_settings_change_is_refused_in_words(repo):
    """The check on the folder with the change (the problem under the field), the file changed since the page read it
    (its hash), and a must-have row that would move: each says why, and nothing is written."""
    a = admin.Admin(repo)
    folder = repo / ".mandately"
    w = a.where("classes.yml", "review_rounds")
    bad = a.setting({"file": "classes.yml", "key": "review_rounds", "value": 0, "hash": w["hash"]})
    assert bad["ok"] is False and bad["problem"].startswith("classes.yml: `review_rounds` is a whole number")
    before = (folder / "classes.yml").read_text()
    (folder / "classes.yml").write_text(before + "# changed since\n")
    with pytest.raises(admin.Refused, match="changed on disk since this page read it") as e:
        a.setting({"file": "classes.yml", "key": "review_rounds", "value": 3, "hash": w["hash"]})
    assert e.value.status == 409
    shutil.copy(private_pack() / "selection.yml", folder / "selection.yml")       # a skip where the team's rules are absent
    text = (folder / "selection.yml").read_text()
    rows = yaml.safe_load(text)["auto_candidate"]
    guard = next(i for i, r in enumerate(rows) if "impact_on_word" in r["when"])
    moved = a.setting({"file": "selection.yml", "hash": admin.digest(text),
                       "ops": [{"op": "set", "key": ["auto_candidate"], "value": rows[:guard] + rows[guard + 1:]}]})
    assert moved["ok"] is False and "keeps its must-have rows" in moved["problem"]
    assert (folder / "selection.yml").read_text() == text


@pytest.fixture
def setting_stack(frame, multica):  # noqa: F811
    """The frame's rules served again as the stack's page, with a git connection that opens a pull request of one file
    (test_proposals' Forge): `srv.forge.opened` holds what it opened."""
    from test_proposals import REPO, Forge
    from test_signin import ENV
    forge, lock = Forge(), threading.Lock()
    state = Path(frame.ledger).parent
    people = frame.rules / "people.yml"                     # people.yml names Ann, so the page says "Ann", never her id
    people.write_text(people.read_text() + "  Ann: ann@wexby.test\n")
    _git(frame.rules.parent, "commit", "--quiet", "-am", "A name for Ann")
    _git(frame.rules.parent, "push", "--quiet", "origin", "HEAD:main")
    _git(frame.rules.parent, "fetch", "--quiet", "origin")
    srv = admin.serve_team(frame.rules.parent, state / "ui-rules-setting", "127.0.0.1:0",
                           {**ENV, "MULTICA_SERVER_URL": multica.url}, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(frame.ledger), state=state, git=lambda: (forge, REPO, lock))
    srv.forge, srv.rules, srv.ledger = forge, frame.rules, frame.ledger
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _set(srv, h, file, key, value):
    """A setting's change as the page makes it: where, then the change, then its pull request."""
    status, _, w = call(srv, "GET", f"/api/where?file={file}&key={key}", headers=h)
    assert status == 200, w
    status, _, r = call(srv, "POST", "/api/setting", {"file": file, "key": w["key"], "value": value, "hash": w["hash"]},
                        headers=h)
    assert status == 200, r
    return w, r


def test_a_setting_opens_one_pull_request_titled_by_its_file_and_key_and_writes_nothing(setting_stack):
    srv = setting_stack
    h, _ = sign_in(srv, "tok-bo")
    before = (srv.rules / "lifecycle.yml").read_text()
    w, r = _set(srv, h, "lifecycle.yml", "request.states.in_review.timeout_h", 24)
    status, _, pr = call(srv, "POST", "/api/pull-request", {"files": [r["entry"]], "title": f"lifecycle.yml {w['at']}",
                                                            "from": "setting", "notes": ["Late after 24 hours."]}, h)
    assert status == 200, pr
    assert (pr["title"], pr["held"]) == ("Rules: lifecycle.yml request.states.in_review.timeout_h", True)
    assert pr["url"] == f"https://git.example/{pr['pull_request'].split('#')[0]}/pull/1"
    opened = srv.forge.opened[0]
    assert opened["path"] == ".mandately/lifecycle.yml" and "timeout_h: 24" in opened["text"]
    assert "- Late after 24 hours." in opened["body"] and "with a setting's field" in opened["body"]
    assert opened["body"].endswith("It merges on the owner's go.")
    assert (srv.rules / "lifecycle.yml").read_text() == before                # nothing written on the server
    # a missing file: the default pack's text with the one line changed
    w, r = _set(srv, h, "prices.yml", "currency", "EUR")
    assert r["missing"] == "Your folder has no prices.yml: this writes the default pack's with your change."
    status, _, pr = call(srv, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "prices.yml currency",
                                                            "from": "setting"}, h)
    assert status == 200 and srv.forge.opened[1]["text"] == \
        (policy.DEFAULT_PACK / "prices.yml").read_text().replace("currency: USD", "currency: EUR")


def test_a_settings_pull_request_is_refused_in_words(setting_stack, frame):
    """The check refuses it, the file changed since the page read it, no git connection opens one, or the person holds
    no right: each in words, and nothing opens."""
    srv = setting_stack
    h, _ = sign_in(srv, "tok-bo")
    w, r = _set(srv, h, "classes.yml", "review_rounds", 0)
    assert r["ok"] is False
    status, _, got = call(srv, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "classes.yml review_rounds"}, h)
    assert status == 422 and got["error"].startswith("Nothing was opened. classes.yml: `review_rounds` is a whole")
    w, r = _set(srv, h, "classes.yml", "review_rounds", 3)
    stale = {**r["entry"], "hash": admin.digest("an older text")}
    status, _, got = call(srv, "POST", "/api/pull-request", {"files": [stale], "title": "classes.yml review_rounds"}, h)
    assert status == 409 and "changed on disk since this page read it" in got["error"]
    status, _, got = call(srv, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "x"},
                          sign_in(srv, "tok-cara")[0])
    assert status == 403 and "read-only for you" in got["error"]
    fh, _ = sign_in(frame, "tok-bo")                                    # the frame's stack has no git connection
    w, r = _set(frame, fh, "classes.yml", "review_rounds", 3)
    status, _, got = call(frame, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "x", "from": "setting"}, fh)
    assert status == 409 and got["error"].startswith("Nothing was opened: ")
    assert srv.forge.opened == []


def test_a_laptop_signed_in_to_its_stack_opens_a_settings_pull_request_there(setting_stack):
    """`mand admin` on a laptop (UI35): the setting's read, its change and its pull request are the stack's, as the
    signed-in person, so the hash is main's and the stack's git connection opens it."""
    srv = setting_stack
    lap = admin.serve(srv.rules.parent, 0, token="t0ken", announce=lambda _: None,
                      stack=laptop.Stack(srv.url.rstrip("/")))
    threading.Thread(target=lap.serve_forever, daemon=True).start()
    try:
        own = {"X-Mand-Token": "t0ken"}
        here = call(lap, "GET", "/api/where?file=classes.yml&key=review_rounds", headers=own)[2]     # signed out: here
        assert here["line"] == "Mandately's own default · core/policy.py · ROUNDS"
        assert call(lap, "POST", "/api/sign-in", {"token": "tok-bo"}, headers=own)[0] == 200
        stack_h, _ = sign_in(srv, "tok-bo")
        w = call(lap, "GET", "/api/where?file=classes.yml&key=review_rounds", headers=own)[2]
        assert w == call(srv, "GET", "/api/where?file=classes.yml&key=review_rounds", headers=stack_h)[2]
        _, _, r = call(lap, "POST", "/api/setting", {"file": "classes.yml", "key": "review_rounds", "value": 3,
                                                     "hash": w["hash"]}, headers=own)
        status, _, pr = call(lap, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "classes.yml review_rounds",
                                                                "from": "setting"}, headers=own)
        assert status == 200 and pr["title"] == "Rules: classes.yml review_rounds", pr
        assert "Bo" in srv.forge.opened[0]["body"] and "review_rounds: 3" in srv.forge.opened[0]["text"]
        assert "/api/where" not in laptop.LOCAL and "/api/setting" not in laptop.LOCAL
    finally:
        lap.shutdown()
        lap.server_close()


def test_the_fields_registry_lists_each_screens_settings_and_go_to_opens_them_there(frame, monkeypatch):
    from mandately.cli import page as page_
    got = admin.fields()                                    # what Go to finds a setting by (`_goto`)
    assert [(f["file"], f["key"], f["place"]) for f in got["fields"]] == [(f.file, ".".join(f.key), f.place)
                                                                          for _, f in admin.FIELDS]
    assert {"file": "lifecycle.yml", "key": "format", "why": "the file's layout, which `mand upgrade` writes"} in \
        got["files_only"]
    held = page_.Field("lifecycle.yml", ("request", "states", "in_review", "timeout_h"), "area:flows", "issues")
    made = page_.Screen("flows", views=("area:flows",), fields=(held,), module="cli/flows.py")
    monkeypatch.setattr(page_, "found", lambda: (made,))
    fields = admin._registered()
    assert fields == ((made, held),)
    monkeypatch.setattr(admin, "FIELDS", fields)
    assert admin.fields()["fields"] == [{"file": "lifecycle.yml", "key": "request.states.in_review.timeout_h",
                                        "path": ["request", "states", "in_review", "timeout_h"],
                                        "title": "Hours it may wait",
                                        "help": "How many hours work may wait here before the people the wait is on get "
                                                "an ask", "screen": "flows", "view": "area:flows",
                                        "section": "issues", "place": "area:flows:issues", "part": ""}]
    tab = page_.Field("lifecycle.yml", ("request", "states", "in_review", "owner"), "area:flows", part="tab")
    monkeypatch.setattr(admin, "FIELDS", ((made, tab),))   # what holds it beyond its folds, which Go to opens
    assert admin.fields()["fields"][0]["part"] == "tab"
    with pytest.raises(ValueError, match="lifecycle.yml request: its part 'fold' is none of tab, phase, stage, drawer, "
                                         "item, row"):
        page_.Field("lifecycle.yml", ("request",), "area:flows", part="fold")
    bad = page_.Screen("flows", fields=(page_.Field("lifecycle.yml", ("request", "nope"), "area:flows"),),
                       module="cli/flows.py")
    monkeypatch.setattr(page_, "found", lambda: (bad,))
    with pytest.raises(RuntimeError, match="cli/flows.py draws lifecycle.yml request.nope as a field, a key the file's "
                                           "schema does not name"):
        admin._registered()
    monkeypatch.setattr(admin, "FIELDS", ((made, held),))     # Go to opens a setting a screen holds there
    found = _goto(frame, sign_in(frame, "tok-bo")[0], "hours it may wait")["setting"]
    assert found[0] == {"file": "lifecycle.yml", "key": "request.states.in_review.timeout_h", "title": "Hours it may wait",
                        "help": "How many hours work may wait here before the people the wait is on get an ask",
                        "place": "area:flows:issues"}
    assert all(s.get("place") is None for s in found[1:])


def test_headless_every_declared_view_has_its_row_and_each_scenario_the_inventory_lists():
    """A view a screen declares at an address of the app (cli/page.py `Screen.views`, its screen.json) with no row in its
    test file's FRAMED, or a row that leaves out a scenario SCN_ROWS lists for its group, fails here by name: a new screen's test file gives its
    rows, and the frames below take them."""
    from mandately.cli import page as page_
    FRAMED = stack_page.framed()
    missing = [view for s in page_.found() for view in s.views if address_of(view) and view not in FRAMED]
    assert missing == [], f"views with no row in FRAMED: {missing}"
    lacking = [f"{view} lacks {s}" for view, (group, framed) in FRAMED.items() for s in _listed(group) if s not in framed]
    assert lacking == [], lacking


@pytest.mark.parametrize("scenario,width,scheme", FRAMES, indirect=["scenario"],
                         ids=[f"{_slug(s)}-{w}-{c}" for s, w, c in FRAMES])
def test_headless_every_screen_in_its_scenarios(scenario, browser, width, scheme, tmp_path):
    """Each screen of FRAMED whose row lists this scenario, framed at this width and scheme: no console error, no
    horizontal scroll, every number read from the ledger with its "as of", and on a laptop each screen equal to its own
    stack's page but the header's line (`same_as_stack`). The frames are `<screen>-<scenario>-<width>-<scheme>.png`
    under the test's tmp_path and, when MAND_SHOTS_DIR is set, under that folder."""
    into = _shots(tmp_path)
    frames = _Frames(scenario, browser, width, scheme, into)
    # Laptop: each screen beside the same screen on its own stack's page, Rules on's, where only the header line differs
    twin = _Frames(scenario.stack, browser, width, scheme, [], session=scenario.held.cookie) \
        if scenario.name == "Laptop" else None                     # the same session as the laptop's, so You agrees
    wrong: dict[str, list[str]] = {"load": frames.load} if frames.load else {}
    try:
        for view, (_, framed) in stack_page.framed().items():
            if scenario.name not in framed:
                continue
            frames.show(view)
            frames.save(_slug(view))
            found = [f for f in frames.check(view) if (view, f) not in FOUND]
            if twin:
                found += stack_page.same_as_stack(frames, twin, view)
            if found:
                wrong[_slug(view)] = found
    finally:
        frames.page.close()
        if twin:
            twin.page.close()
    assert wrong == {}, wrong


# --- The docs' figures (UI38, STK-4798): the app's own frames, by tests/test_docs.py FIGURES -----------------------------
def _web():
    """scripts/build_web.py, which reads FIGURES and the app build the figures name."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_web", Path(__file__).resolve().parents[1] / "scripts/build_web.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FIGURED = sorted({(scenario, width, scheme) for _, _, scenario, width, _ in _web().figures()
                  for scheme in stack_page.SCHEMES})
# Two runs' frames differ where a page shows its server's port or the test's folder: in the page's text each reads as on a
# team's machine, `mand admin`'s own port and the state folder `mand` keeps by default (cli/local.py `state_dir`), before
# the frame (AGENTS.md "The headless check").
SAME_TEXT = """([folders]) => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    let t = n.nodeValue.replace(/127\\.0\\.0\\.1:\\d+/g, "127.0.0.1:8765");
    for (const [from, to] of folders) t = t.split(from).join(to);
    if (t !== n.nodeValue) n.nodeValue = t; } }"""
FOLDERS = (("state", "~/.local/share/mandately/wexby-api"), ("", "~"))   # under the test's tmp_path, the first first


def _step(page, step: tuple) -> None:
    """One of a figure's steps on the screen before its frame (FIGURES)."""
    kind, where, *value = step
    at = page.locator(where).first
    if kind == "click":
        at.click()
    elif kind == "fill":
        at.fill(*value)
    elif kind == "wait":
        at.wait_for()
    elif kind == "show":
        at.evaluate("(e) => e.scrollIntoView({ block: 'center' })")
    else:
        raise ValueError(f"no such step: {kind}")


def _record_figures(web, shots: dict[str, bytes], rows: dict, scheme: str) -> None:
    """Write each frame as docs/screens/<name>-<scheme>.png and its row in docs/screens/manifest.json: its view, scenario,
    width and steps, the app build and the Mandately version it was framed from, and its digest. A frame whose name
    FIGURES no longer lists goes, with its row. xdist's workers each write their own cases', one at a time."""
    import fcntl
    import hashlib
    import json
    from mandately import __version__
    web.SCREENS.mkdir(exist_ok=True)
    names = {f"{n}-{c}.png" for n, *_ in web.figures() for c in stack_page.SCHEMES}
    with open(web.SCREENS / "manifest.json", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        manifest = json.loads(f.read() or '{"frames": {}}')
        for name, data in shots.items():
            file = f"{name}-{scheme}.png"
            (web.SCREENS / file).write_bytes(data)
            view, scenario, width, steps = rows[name]
            manifest["frames"][file] = {"view": view, "scenario": scenario, "width": width, "steps": steps,
                                        "app": web.app_build(), "version": __version__,
                                        "sha256": hashlib.sha256(data).hexdigest()}
        for file in sorted(set(manifest["frames"]) - names):
            del manifest["frames"][file]
            (web.SCREENS / file).unlink(missing_ok=True)
        f.seek(0)
        f.truncate()
        f.write(json.dumps(manifest, indent=1, sort_keys=True) + "\n")


@pytest.fixture
def still(monkeypatch) -> datetime.datetime:
    """The instant a figure is framed at, past the scenario's own passes (which run at `MADE`, ticking), set before the
    scenario is made (`scenario` after it in a test's arguments): git dates the team's rules' commits at it."""
    at = stack_page.MADE + timedelta(minutes=5)
    for name in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"):
        monkeypatch.setenv(name, at.isoformat())
    return at


@pytest.mark.parametrize("scenario,width,scheme", FIGURED, indirect=["scenario"],
                         ids=[f"{_slug(s)}-{w}-{c}" for s, w, c in FIGURED])
def test_figures_frame_each_view_the_docs_show_in_its_scenario_with_the_clock_frozen(still, scenario, browser, width,
                                                                                    scheme, tmp_path):
    """Each figure of tests/test_docs.py FIGURES in this scenario and at this width: its view opened as the headless
    check opens it, its steps done, checked as a headless frame is (`_Frames.check`), and framed in the window with
    every clock it shows held at one instant (`still`: the server's, the page's, git's and the baseline file's) and the
    port and folders read alike, so the same app on the same week frames the same bytes. With MAND_FIGURES=1 the frames
    are written into docs/screens/ with their rows in its manifest (`_record_figures`), else under the test's tmp_path
    and MAND_SHOTS_DIR where someone reads them (`stack_page.kept`): CI checks them all and frames none, and a person
    refreshes them."""
    import os
    web = _web()
    into = [folder for folder in _shots(tmp_path) if stack_page.kept(folder)]
    framed = bool(os.environ.get("MAND_FIGURES") or into)
    scenario.keeper.clock = lambda: still
    baseline = scenario.ledger.parent / "baseline.json"             # Reports reads when it was measured from the file
    if baseline.exists():
        os.utime(baseline, (still.timestamp(), still.timestamp()))
    rows = {name: (view, s, w, [list(x) for x in steps]) for name, view, s, w, steps in web.figures()
            if (s, w) == (scenario.name, width)}
    frames = _Frames(scenario, browser, width, scheme, [], frozen=True)
    wrong: dict[str, list[str]] = {"load": frames.load} if frames.load else {}
    shots: dict[str, bytes] = {}
    try:
        for name, (view, _, _, steps) in rows.items():
            frames.show(view)
            frames.page.evaluate("scrollTo(0, 0)")      # from its top: a move in the app keeps the figure before's scroll
            for step in steps:
                _step(frames.page, step)
                frames._quiet()
            found = [f for f in frames.check(view) if (view, f) not in FOUND]
            if found:
                wrong[name] = found
                continue
            frames.page.mouse.move(0, 0)                # off what it hovered: the sign-in's click left it on a row
            frames.page.evaluate(SAME_TEXT, [[[str(tmp_path / sub).rstrip("/"), to] for sub, to in FOLDERS]])
            if framed:
                shots[name] = frames.page.screenshot()
    finally:
        frames.page.close()
    assert wrong == {}, wrong
    if os.environ.get("MAND_FIGURES"):
        _record_figures(web, shots, rows, scheme)
    for folder in into:
        for name, data in shots.items():
            (folder / f"{name}-{scheme}.png").write_bytes(data)


def _patterns(node, path="", says=False):
    """Each string `pattern` of a schema with its JSON path; a `pattern` under `x-says` is a message, not a regex."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "pattern" and isinstance(value, str) and not says:
                yield f"{path}/{key}", value
            else:
                yield from _patterns(value, f"{path}/{key}", says or key == "x-says")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _patterns(value, f"{path}/{i}", says)


def test_every_schema_pattern_compiles_in_chromium_under_the_v_flag(browser):
    """Chromium compiles an input's `pattern` with the `v` flag, where `( ) [ ] { } / - \\ |` in a class must be escaped
    and a bare `-` ends no range; a refused pattern logs a console error when a field is hovered."""
    found = [(f.name, at, pattern) for f in sorted(SCHEMAS.glob("*.json"))
             for at, pattern in _patterns(json.loads(f.read_text()))]
    assert len(found) > 50
    page = browser.new_page()
    try:
        refused = page.evaluate("""(found) => found.flatMap(([file, at, pattern]) => {
            try { new RegExp(pattern, 'v'); return []; } catch (e) { return [`${file} ${at} ${pattern}`]; }
        })""", found)
    finally:
        page.close()
    assert refused == []


def test_files_form_shows_a_long_help_as_one_line_and_names_each_form_of_a_value_in_words(server, repo, browser):
    """STK-4086 (the look on STK-4079): on a phone, a reaction's `when` help listed every fact and hold above each
    row's terms, three times on the `built` reaction, and its `then` offered a picker set to "string". A help of more
    than one sentence shows its first, Show all opens the rest in place, and no picker names a JSON type."""
    folder = repo / ".mandately"
    life = (folder / "lifecycle.yml").read_text()
    at = life.index("\nreactions:\n") + len("\nreactions:\n")
    (folder / "lifecycle.yml").write_text(life[:at] + stack_page.BUSY_REACTION + life[at:])
    page = browser.new_page(viewport={"width": 400, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "lifecycle.yml")
        page.wait_for_selector(".form [data-schemapath]")
        assert page.locator(".changes").count() == 0
        form_at(page, "root.reactions")                                 # the reactions opened, then built's own tab
        page.locator("[data-schemapath='root.reactions'] .je-tab--top", has_text=re.compile(r"^built$")).first.click()
        helps = page.evaluate("""[...document.querySelectorAll('.form p')].filter((p) => p.offsetParent)
          .map((p) => [...p.childNodes].filter((n) => !(n.classList && (n.classList.contains('help-all')
            || n.classList.contains('help-rest')))).map((n) => n.textContent).join('').trim())""")
        when = "The terms that must all hold: the fact first, then the fields it reads and the holds it waits behind."
        assert helps.count(when) >= 2                                  # built's two rows: each reaction on its own tab
        assert not [x for x in helps if re.search(r"[.?!]\s+[A-Z`]", x)], "a help shows more than its first sentence"
        assert not [x for x in helps if "review_changes" in x]          # the list of every fact waits behind Show all
        line = page.locator(".form p", has_text=when).first
        line.get_by_role("button", name="Show all").click()
        assert "The fact is one of review_changes" in line.inner_text()
        assert line.get_by_role("button", name="Show less").get_attribute("aria-expanded") == "true"
        line.get_by_role("button", name="Show less").click()
        assert "review_changes" not in line.inner_text()
        picks = page.evaluate("[...document.querySelectorAll('.form select.je-switcher option')].map((o) => o.textContent)")
        assert picks and not {"string", "array", "object", "number", "integer", "boolean", "null"} & set(picks), picks
        assert {"One action", "A list of actions"} <= set(picks)
        assert page.locator(".changes").count() == 0 and errors == []  # opening and reading changed nothing
    finally:
        page.close()


def test_hovering_a_field_of_schedules_form_logs_no_console_error(server, repo, browser):
    shutil.copy(policy.DEFAULT_PACK / "schedule.yml", repo / ".mandately" / "schedule.yml")
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        _file(page, server, "schedule.yml")
        page.wait_for_selector(".form [data-schemapath]")
        form_at(page, "root.jobs")                                      # the jobs opened: the first job's fields
        fields = page.locator(".form input[pattern]:visible")
        assert fields.count() > 0
        for i in range(min(fields.count(), 12)):
            fields.nth(i).hover()
        page.wait_for_timeout(250)
        assert errors == []
    finally:
        page.close()


# --- guards 5.6, 5.9 and 5.13 of 11_ui_gaps.md section 5: the app cannot drift from the rules' lists (STK-3737) ---------
# 5.6 each finding kind has its line and its one action on Overview, 5.9 each report number and section is drawn on
# Reports, 5.13 the copy lint reads every file of the page. Each is a function that names what lacks, so a test can
# hand it a list that grew and see the name come out (the fake kinds below): a list that grows without its screen fails.
def _kinds_the_health_line_names() -> set[str]:
    """The kinds core/lines.py `_health_line` tells apart (`f.kind == "x"`, `f.kind in ("x", "y")`, or `f.kind in
    TABLE` for a table of the module keyed by kind, such as `HEALTH`)."""
    import ast
    tree = ast.parse(Path(core_lines.__file__).read_text())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_health_line")
    named: set[str] = set()
    for c in (n for n in ast.walk(fn) if isinstance(n, ast.Compare)):
        if isinstance(c.left, ast.Attribute) and c.left.attr == "kind":
            for v in c.comparators:
                named |= {e.value for e in (v.elts if isinstance(v, ast.Tuple) else [v]) if isinstance(e, ast.Constant)}
                named |= set(getattr(core_lines, v.id)) if isinstance(v, ast.Name) else set()
    return named


def _lands(where: str) -> str:
    """The view of the menu an action's `where` lands on: the view itself, without the setting it opens at
    (`?setting=`), or the view an item's own page is drawn under (a view with a part in angle brackets, its `under`),
    as each screen's screen.json says."""
    view = where.split("?", 1)[0]
    for f in sorted((Path(__file__).resolve().parents[1] / "ui" / "src" / "screens").glob("*/screen.json")):
        for v, conf in json.loads(f.read_text())["views"].items():
            if "<" in v and re.fullmatch(re.sub(r"<[a-z]+>", "[^/]+", re.escape(v)), view):
                return conf.get("under") or conf.get("drawer") or v
    return view


def _finding_kinds_that_lack(kinds) -> dict[str, str]:
    """Guard 5.6: {kind: what it lacks} for each kind core.health finds that has no line in core/lines.py
    `health_line`, or no action Overview's "What is off" draws: its row in the one table (core/overview_reads.py
    `ACTIONS`), drawn by a `how` the app's Overview has a branch for (`cleared`, in its folder of the app), going to a
    screen the menu has or a link the stack gives."""
    from mandately.core import health
    from mandately.core import overview_reads as overview
    from stack_page import menu
    screen = Path(__file__).resolve().parents[1] / "ui" / "src" / "screens" / "overview"   # the screen `ACTIONS` is drawn by
    script = "".join(f.read_text() for f in sorted(screen.glob("*.tsx")))
    drawn = set(re.findall(r'r\.how === "(\w+)"', script)) | {"out"}         # "out" is what `cleared` ends in
    drawn |= {"job"} if "view" in drawn else set()          # the read sends a job as the `view` of its loop (`off`)
    named = _kinds_the_health_line_names() | {"isolation"}                  # its last return is the isolation check's
    lacks: dict[str, str] = {}
    for kind in kinds:
        why = []
        if kind not in named:
            why.append("no line in core/lines.py health_line")
        how, where, label = overview.ACTIONS.get(kind, (None, None, None))
        if how is None:
            why.append("no action in core/overview_reads.py ACTIONS")
        elif how not in drawn or not label:
            why.append(f"an action the page's `cleared` does not draw ({how!r}, label {label!r})")
        elif how in ("view", "job") and _lands(where if how == "view" else f"{overview.LOOP}{where or 'any'}") not in menu():
            why.append(f"an action that goes to {where!r}, which the menu lacks")
        elif how == "out" and where not in ("board", "hatchet", "grafana"):
            why.append(f"an action that goes to {where!r}, which is no link of the stack's")
        if why:
            lacks[kind] = " and ".join(why)
    lacks.update({k: "a row in ACTIONS for a kind core.health never finds" for k in overview.ACTIONS if k not in kinds})
    return lacks


def test_guard_5_6_every_finding_kind_has_its_line_and_its_one_action_on_overview():
    from mandately.core import health
    assert _finding_kinds_that_lack(health.KINDS) == {}
    now = datetime.datetime(2026, 11, 20, 8, tzinfo=datetime.timezone.utc)
    assert "isolation check" in core_lines.health_line(health.Finding("isolation", 0, at=now), now, 24)
    grown = _finding_kinds_that_lack((*health.KINDS, "made_up_kind"))                   # a list that grew alone
    assert list(grown) == ["made_up_kind"] and "health_line" in grown["made_up_kind"] and "ACTIONS" in grown["made_up_kind"]
    assert list(_finding_kinds_that_lack(health.KINDS[1:])) == [health.KINDS[0]]           # a row for a kind not found


def _board_words() -> list[str]:
    """Guard 5.8's words: core/commands.py `COMMANDS`, each lever word of core/control.py, read from the rule its
    word records (`control.rules_on`: `rules on`), so a new lever's rule is a new word here, and a person's words on an
    incident (core/incidents.py `ACTS`, `OPENS`, STK-5767). A queued run's cancel and its run again are Mandately's own
    bookkeeping, which nobody says."""
    from mandately.core import commands, control, incidents
    rule = re.compile(r"control\.[a-z_]+")
    rules = {v for k, v in vars(control).items() if k.isupper() and isinstance(v, str) and rule.fullmatch(v)}
    rules |= {r for k, v in vars(control).items() if k.isupper() and isinstance(v, tuple) for r in v
              if isinstance(r, str) and rule.fullmatch(r)}
    rules -= {control.CANCEL, control.RERUN}
    return sorted({*commands.COMMANDS, *(r.removeprefix("control.").replace("_", " ") for r in rules),
                   *incidents.ACTS, incidents.OPENS})


def _screen_saying(monkeypatch, name: str, declared: str, said) -> None:
    """The screen `name` as if its `SCREEN` declared `said(what it declares)` as its `verbs` or `words`: the views
    come from its own declaration, as no shared file names a screen's."""
    import dataclasses
    from mandately.cli import page
    found = page.found()
    monkeypatch.setattr(page, "found", lambda: tuple(dataclasses.replace(s, **{declared: said(getattr(s, declared))})
                                                     if s.name == name else s for s in found))


# Guards 5.7 and 5.8 (cli/admin.py VERB_SCREENS, WORD_CONTROLS): test-only, so here, not in the product (STK-5468).
def not_placed(names: list[str], mapped: dict[str, str], declared: str, reason: str) -> list[str]:
    """Guards 5.7 and 5.8: each of `names` (the verbs, or the words) `mapped` (VERB_SCREENS, WORD_CONTROLS) gives
    neither a screen nor a `reason` (`terminal-only:`, `board-only:`) with its why; a screen it names whose `declared`
    (`verbs`, `words`) lacks it, or holds it at a view the screen has not; a reason for one a screen declares; and a
    name in either that is no verb or word, or no part of one. Each named, `[]` when every one has its place."""
    screens = {s.name: s for s in page.found()}
    holders = {n: [s for s in screens.values() if n in getattr(s, declared)] for n in mapped}
    known = lambda n: n in names or any(n.startswith(f"{w} ") for w in names)       # noqa: E731
    out = [f"{n}: neither a screen nor {reason} and why" for n in names
           if n not in mapped and not any(k.startswith(f"{n} ") for k in mapped)]
    out += [f"{n}: mapped, and it is no verb or word, nor a part of one" for n in mapped if not known(n)]
    for s in screens.values():
        for n, view in getattr(s, declared).items():
            if not known(n):
                out.append(f"{n}: {s.module} declares it, and it is no verb or word, nor a part of one")
            elif view not in (*s.views, *s.paths):
                out.append(f"{n}: {s.module} holds it at {view}, which is none of its views")
            elif n not in mapped:
                out.append(f"{n}: {s.module} declares it, and the map lacks it")
    for n, place in mapped.items():
        if place.startswith(reason):
            if not place[len(reason):].strip():
                out.append(f"{n}: {reason} with no why")
            out += [f"{n}: {reason}, and {s.module} declares it" for s in holders[n]]
        elif place not in screens:
            out.append(f"{n}: the map names the screen {place}, and there is none")
        elif n not in getattr(screens[place], declared):
            out.append(f"{n}: the map names the screen {place}, and {screens[place].module} does not declare it")
    return out


def test_guard_5_7_every_mand_verb_has_its_screen_or_is_terminal_only_with_why(monkeypatch):
    verbs = list(cli.HOMES)
    assert {"check", "admin", "runner", "upgrade"} <= set(verbs) and set(cli.VERBS) <= set(verbs)
    assert not_placed(verbs, admin.VERB_SCREENS, "verbs", admin.TERMINAL_ONLY) == []
    grown = not_placed([*verbs, "weather"], admin.VERB_SCREENS, "verbs", admin.TERMINAL_ONLY)
    assert grown == ["weather: neither a screen nor terminal-only: and why"]                # a verb added later
    monkeypatch.setattr(admin, "VERB_SCREENS", {**admin.VERB_SCREENS, "report": "terminal-only: ", "init": "settings",
                                                "verify": "vault", "fly": "terminal-only: it flies"})
    _screen_saying(monkeypatch, "record", "verbs",
                   lambda held: {**{v: at for v, at in held.items() if v != "export"}, "retention": "area:elsewhere"})
    assert not_placed(verbs, admin.VERB_SCREENS, "verbs", admin.TERMINAL_ONLY) == [
        "fly: mapped, and it is no verb or word, nor a part of one",
        "retention: cli/record.py holds it at area:elsewhere, which is none of its views",
        "init: the map names the screen settings, and cli/settings.py does not declare it",
        "report: terminal-only: with no why", "report: terminal-only:, and cli/reports.py declares it",
        "export: the map names the screen record, and cli/record.py does not declare it",
        "verify: the map names the screen vault, and there is none"]


def test_guard_5_8_every_board_word_has_its_control_or_is_board_only_with_why(monkeypatch):
    from mandately.core import control
    words = _board_words()
    assert {"release", "widen", "rules on", "shift end", "project", "debt", "pot"} <= set(words)
    assert not {"cancel", "rerun"} & set(words)
    assert not_placed(words, admin.WORD_CONTROLS, "words", admin.BOARD_ONLY) == []
    monkeypatch.setattr(control, "SNOOZE", "control.snooze", raising=False)                # a lever added later
    assert not_placed(_board_words(), admin.WORD_CONTROLS, "words", admin.BOARD_ONLY) == [
        "snooze: neither a screen nor board-only: and why"]
    monkeypatch.setattr(admin, "WORD_CONTROLS", {**admin.WORD_CONTROLS, "go": "pulls", "repin": "overview",
                                                 "widen": "board-only: said on the ask"})
    _screen_saying(monkeypatch, "pulls", "words", lambda held: {"widen": held["widen"], "weather": held["widen"]})
    assert not_placed(words, admin.WORD_CONTROLS, "words", admin.BOARD_ONLY) == [
        "weather: cli/pulls.py declares it, and it is no verb or word, nor a part of one",
        "go: the map names the screen pulls, and cli/pulls.py does not declare it",
        "repin: the map names the screen overview, and cli/overview.py does not declare it",
        "widen: board-only:, and cli/pulls.py declares it"]


def test_what_stays_in_the_terminal_and_on_the_board_reads_on_the_docs_from_the_map():
    """The app's docs page's "What stays in the terminal" and "What stays on the board" (docs/workspace-management/
    the-app.md, STK-4808) are admin/terminal.md's, with the map's reasons put in by scripts/build_web.py
    (`include_map`), every one, and its committed .html is built from them."""
    import sys
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    import build_web
    app = root / "docs" / "workspace-management" / "the-app.md"
    built = build_web.source(app)
    for title, mapped, reason, said in (
            ("What stays in the terminal", admin.VERB_SCREENS, admin.TERMINAL_ONLY, "mand "),
            ("What stays on the board", admin.WORD_CONTROLS, admin.BOARD_ONLY, "")):
        part = built.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]
        listed = re.findall(r"^- `([^`]+)`: (.+)$", part, re.M)
        assert listed == [(said + n, why.removeprefix(reason).strip() + ".") for n, why in mapped.items()
                          if why.startswith(reason)]
        assert len(listed) >= (5 if said else 1)      # on the board since STK-4494: `adopt` alone
    page = build_web.versioned(build_web.email_off(build_web.page(app)), build_web.DOCS)
    assert app.with_suffix(".html").read_text() == page, "run python3 scripts/build_web.py"


def _lacking_on_reports(drawn: dict[str, list[str]]) -> list[str]:
    """Guard 5.9: each `data-measure=<key>` of core.metrics MEASURES and `data-report=<section>` of cli/dashboards
    REPORTS (and the training records, the page's last) the screen did not draw, named."""
    from mandately.cli import dashboards
    from mandately.core import metrics
    return [f"data-measure={k}" for k, _ in metrics.MEASURES if k not in drawn["data-measure"]] + \
        [f"data-report={n}" for n in [n for n, _ in dashboards.REPORTS] + ["literacy"] if n not in drawn["data-report"]]


@pytest.mark.pages
def test_guard_5_9_every_report_number_and_section_is_drawn_on_reports(reports_srv, browser, tmp_path):
    from mandately.cli import dashboards, page
    from mandately.core import metrics
    view = next(s.views[0] for s in page.found() if s.name == "reports")
    frames = _Frames(reports_srv, browser, 1280, "light", _shots(tmp_path))
    try:
        frames.show(view)
        drawn: dict[str, list[str]] = {"data-measure": [], "data-report": []}
        for tab, value in (("Every number", "numbers"), ("More reports", "reports")):   # each of Reports' sections
            frames.page.get_by_role("navigation", name="Reports").get_by_role("link", name=tab, exact=True).click()
            frames.page.locator(f"[data-main] [data-panel={value}]").wait_for()
            frames.settle()                                     # each part its own read, the numbers built behind
            for a in drawn:
                drawn[a] += frames.page.eval_on_selector_all(f"[data-main] [{a}]", f"els => els.map(e => e.getAttribute('{a}'))")
    finally:
        frames.page.close()
    assert _lacking_on_reports(drawn) == [], "the Reports screen does not draw it"
    metrics.MEASURES.append(("made_up_measure", "Made up"))                       # a list that grew without its screen
    dashboards.REPORTS += (("made_up_section", "Made up"),)
    try:
        assert _lacking_on_reports(drawn) == ["data-measure=made_up_measure", "data-report=made_up_section"]
    finally:
        metrics.MEASURES.pop()
        dashboards.REPORTS = dashboards.REPORTS[:-1]


def _copy_lint():
    import importlib.util
    spec = importlib.util.spec_from_file_location("copy_lint_under_test", Path(__file__).resolve().parents[1] / "scripts/copy_lint.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    return lint


def test_guard_5_13_the_copy_lint_reads_every_text_file_of_the_app_and_refuses_the_dash_banned_and_glossary_words(tmp_path):
    lint = _copy_lint()
    root = Path(admin.__file__).resolve().parents[3]
    read = {p.resolve() for p in lint.files()}
    own = [p for base in (root / "src/mandately/admin", root / "ui/src") for p in base.rglob("*")
           if p.is_file() and p.suffix in lint.TEXT                         # not a library's or the built app's
           and not set(lint.BUILT) & set(p.relative_to(base).parts[:1])]
    assert {p.name for p in own} >= {"tokens.css", "inbox.md", "Shell.tsx", "SignIn.tsx"}
    assert [p.name for p in own if p.resolve() not in read] == [], "the copy lint skips a file of the app"
    banned = lint.banned()[0][0]
    tree = tmp_path / "tree"
    shutil.copytree(root / "copy", tree / "copy")
    (tree / "src/mandately/admin").mkdir(parents=True)
    (tree / "src/mandately/admin/index.html").write_text(f'<p>A — dash and {banned}</p>\n<p>fine</p>\n')
    (tree / "src/mandately/admin/x.js").write_text(f'const s = "Say {banned} — here";\nconst ok = "Say it plain";\n')
    (tree / "src/mandately/admin/y.js").write_text(f'const s = "{banned} — allowed";  // copy-lint: allow\n')
    lint.ROOT = tree
    from contextlib import redirect_stdout
    import io

    def run():
        out = io.StringIO()
        with redirect_stdout(out):
            code = lint.main()
        return code, out.getvalue()

    code, hits = run()
    assert code == 1
    for name in ("index.html", "x.js"):
        assert f"admin/{name}:1: em-dash" in hits and f"admin/{name}:1: banned word '{banned}'" in hits
    assert "y.js" not in hits and ":2:" not in hits

    # the glossary's Not words: refused by name unless the entry carries a condition in brackets
    (tree / "copy/glossary.md").write_text(
        "| Term | Meaning | Not |\n|---|---|---|\n"
        "| one | a | lead time, commit (a git commit), `YAML`, PR (when counting), status (a board status, a commit status) |\n"
        "| two | b | |\n")
    admin_dir = tree / "src/mandately/admin"
    for f in admin_dir.iterdir():
        f.unlink()
    (admin_dir / "a.js").write_text(
        'const a = "Median lead time";\n'
        'const b = `Saved ${f("commit")} in YAML`;\n'
        'const c = "Open the commit"; const d = `a ${`nested ${"status"}`} line`;\n'
        'const e = "lead time"; // copy-lint: allow\n'
        'const f = { lead_time: 1, yaml: 2 };  // lead time, YAML in a comment\n'
        'const g = x.status / 2 / "pull";\n')
    (admin_dir / "b.html").write_text('<!-- lead time -->\n<p class="commit" title="The lead time">Fine</p>\n<p>The YAML file</p>\n'
                                     '<p>Use <code>YAML</code> and <code class="k">lead\ntime</code></p>\n'
                                     '<p><code>YAML</code> and the lead time</p>\n')
    (admin_dir / "c.md").write_text(
        "Read the lead time.\n\nOpen a commit; a status.\n"
        "Use `core/yaml.py` and ``the `lead time` file`` here.\n"            # a code span is code, not copy
        "<!-- the lead time -->\n<!--\nthe YAML\n-->\n"                      # an md comment too, over lines
        "The YAML file, not `lead time`.\n")
    code, hits = run()
    assert code == 1
    assert sorted(hits.splitlines()[:-1]) == sorted([
        "src/mandately/admin/a.js:1: glossary 'Not' word 'lead time'",
        "src/mandately/admin/a.js:2: glossary 'Not' word 'YAML'",
        "src/mandately/admin/b.html:2: glossary 'Not' word 'lead time'",
        "src/mandately/admin/b.html:3: glossary 'Not' word 'YAML'",
        "src/mandately/admin/b.html:6: glossary 'Not' word 'lead time'",
        "src/mandately/admin/c.md:1: glossary 'Not' word 'lead time'",
        "src/mandately/admin/c.md:9: glossary 'Not' word 'YAML'"])
    (tree / "copy/glossary.md").write_text("| Term | Meaning | Not |\n|---|---|---|\n| one | a | lead time (DORA's), YAML (a file kind) |\n")
    assert run() == (0, "copy lint: clean\n")


# --- guards 5.1, 5.2, 5.4, 5.5, 5.10, 5.12 and 5.15: the schemas, the loaders and the screens equal (STK-4076) ------
def _loader_reads(monkeypatch, tmp_path: Path) -> set:
    """The keys the loaders read (core.schema `READS`) over the rules a team may hold: the default pack, each starter
    pack as `mand init` writes it and the operating team's own (tests/test_schema_coverage.py `folders`)."""
    from mandately.cli import init, local
    from mandately.core import schedule as core_schedule
    from mandately.core import schema as core_schema
    from mandately.core import standards as core_standards
    from mandately.evidence import rotation
    from mandately.runner import zones
    from test_schema_coverage import folders
    noted: set = set()
    monkeypatch.setattr(core_schema, "READS", noted)
    for d in folders(tmp_path):
        pol = policy.load(d)
        zones.load(d), core_schedule.load(d), rotation.load(d, pol), init.load_guides(d), core_standards.load(d)
        if (d / "connections.yml").is_file():
            local.load_connections(d)
    monkeypatch.setattr(core_schema, "READS", None)
    return noted


def _schema_changed(monkeypatch, name: str, change) -> None:
    """A seeded fault: the schema of `name` as `change(schema)` leaves a deep copy of it, for the rest of the test."""
    import copy
    from mandately.core import schema as core_schema
    was = core_schema._load
    sch = copy.deepcopy(was(name))
    change(sch)
    monkeypatch.setattr(core_schema, "_load", lambda n: sch if n == name else was(n))


def _schema_node(name: str, key) -> dict | None:
    """The schema node a key (cli/admin.py `canonical`) reaches, walked as cli/admin.py `schema_kids` walks it."""
    node = admin._expanded(name)
    for step in key:
        node = admin.schema_kids(node).get(step)
    return node


def _untitled(reads) -> list[str]:
    """Guard 5.1: each key a loader read (`canonical`) whose schema entry has no `title` or no `description` (its
    help), by file and key: the page draws each such key as a field from them."""
    out = []
    for f, k in sorted(reads):
        node = _schema_node(f, k) or {}
        lacks = [w for w, n in (("title", "title"), ("help", "description")) if not node.get(n)]
        if lacks:
            out.append(f"{f}: {'.'.join(k)} has no {' and no '.join(lacks)}")
    return out


def test_guard_5_1_every_key_a_loader_reads_has_a_schema_entry_with_a_title_and_help(monkeypatch, tmp_path):
    """The keys read: the packs' and the own rules' loads here, and every test's (src/mandately/admin/reads.json)."""
    from mandately.core import schema as core_schema
    reads = {(f, admin.canonical(f, p)) for f, p in _loader_reads(monkeypatch, tmp_path)
             if not (p and p[-1].startswith(core_schema.COPY))}
    from conftest import OWN_RULES
    assert ("lifecycle.yml", ("cracks", "after_min")) in reads
    # the own rules' loads add their files; the published copy leaves tests/own/ out (.publish-exclude), so its floor is
    # the packs' (11 files there at STK-4371, 16 or more with the own rules)
    assert len({f for f, _ in reads}) >= (16 if OWN_RULES.is_dir() else 10)
    reads |= {(f, k) for f, keys in admin.loader_keys().items() for k in keys}
    assert ("connections.yml", ("spend", "[]", "budgets", "*")) in reads          # read as `budgets.items()` is
    assert _untitled(reads) == []
    _schema_changed(monkeypatch, "lifecycle.yml",
                    lambda s: s["properties"]["cracks"]["properties"]["after_min"].pop("title"))
    assert _untitled(reads) == ["lifecycle.yml: cracks.after_min has no title"]


def _loaded_files() -> list[str]:
    """Every rules file a loader reads: core.policy's and the files cli/local.py reads when the folder holds them,
    guides.yml, a role's, an agent's and a skill's front matter, and each YAML file the default pack and the operating
    team's own rules hold."""
    from conftest import OWN_RULES
    from mandately.cli import init, local
    names = {*local.RULE_FILES, *local.OPTIONAL_FILES, init.GUIDES, "roles/<role>.md", "agents/<agent>.md",
             "skills/<name>/SKILL.md"}
    for d in (policy.DEFAULT_PACK, OWN_RULES):
        names |= {p.name for p in d.glob("*.yml")} if d.is_dir() else set()
    return sorted(names)


# The rules files with no schema in admin/schemas/, each with why (guard 5.2): every other file a loader reads has one.
NO_SCHEMA = {
    "notify.yml": "a copy of connections.yml's `notify` section kept beside the rules, to be pasted in: no loader "
                  "reads it, because the watch reads that section in connections.yml, whose schema holds it",
}


def _without_schema(names) -> list[str]:
    """Guard 5.2: each file of `names` with no schema in admin/schemas/ that `NO_SCHEMA` here does not list, and
    each row of the list with no why or for a file that has a schema."""
    from mandately.core import schema as core_schema
    has = {n: core_schema.schema(admin.schema_name(n)) is not None for n in {*names, *NO_SCHEMA}}
    return [f"{n}: no schema in admin/schemas/, and not in NO_SCHEMA" for n in names
            if not has[n] and n not in NO_SCHEMA] + \
        [f"{n}: in NO_SCHEMA with no why" for n, why in NO_SCHEMA.items() if not why.strip()] + \
        [f"{n}: in NO_SCHEMA, but it has a schema" for n in NO_SCHEMA if has[n]]


def test_guard_5_2_every_rules_file_a_loader_reads_has_a_schema_or_says_why_it_has_none(monkeypatch):
    files = _loaded_files()
    assert {"lifecycle.yml", "routing.yml", "playbooks.yml", "shift.yml", "ship.yml", "standards.yml", "guides.yml",
            "roles/<role>.md", "agents/<agent>.md"} <= set(files)
    assert _without_schema(files) == []
    assert _without_schema([*files, "weather.yml"]) == ["weather.yml: no schema in admin/schemas/, and not in NO_SCHEMA"]
    monkeypatch.setitem(globals(), "NO_SCHEMA", {**NO_SCHEMA, "weather.yml": " ", "zones.yml": "kept apart"})
    assert _without_schema(files) == ["weather.yml: in NO_SCHEMA with no why", "zones.yml: in NO_SCHEMA, but it has a schema"]


ROW, NAMED = admin.ROW, admin.ENTRY           # a row of a list or a table, a named entry (cli/page.py `Field`)
_keys_of = admin.schema_kids


def _unplaced() -> list[str]:
    """Guard 5.4: each key of each schema (`_keys_of`) that no screen's field holds (cli/admin.py `FIELDS`, at it or
    above it) and cli/admin.py `FILES_ONLY` does not name (it or a key above it), as `file: key`; a key with a field or a
    key named Files only below it is read key by key."""
    from mandately.core import schema as core_schema
    out = []
    for name in core_schema.names():
        file = admin.KIND_FILES.get(name, name)
        sch = core_schema.expanded(name)
        held = {admin.canonical(name, f.key) for _, f in admin.FIELDS if f.file == file}
        only = {admin.canonical(name, k.split(".")) for (f, k) in admin.FILES_ONLY if f == file}

        def walk(node: dict, at: tuple[str, ...]) -> None:
            for k, kid in _keys_of(node).items():
                here = (*at, k)
                above = [here[:i] for i in range(1, len(here) + 1)]
                below = any(c[:len(here)] == here and c != here for c in held | only)
                if any(a in held for a in above):
                    continue
                if below:
                    walk(kid, here)
                elif not any(a in only for a in above):
                    out.append(f"{name}: {'.'.join(here)}")
        walk(sch, ())
    return out


def test_guard_5_4_every_schema_key_has_a_place_on_a_screen_or_is_files_only_with_why(monkeypatch):
    assert _unplaced() == []
    assert all(why.strip() for why in admin.FILES_ONLY.values())
    monkeypatch.setattr(admin, "FILES_ONLY", {k: v for k, v in admin.FILES_ONLY.items() if k != ("lifecycle.yml", "verdicts")})
    assert _unplaced() == ["lifecycle.yml: verdicts"]
    _schema_changed(monkeypatch, "zones.yml", lambda s: s["properties"].update(weather={"type": "string"}))
    assert _unplaced() == ["lifecycle.yml: verdicts", "zones.yml: weather"]


def _params_drawn() -> set[tuple[str, ...]]:
    """The keys of selection.yml `params` the app draws under a table, each as its path from `params`: read from the
    kit's screen files that use its `SEL_PARAMS` (ui/src/screens/), so no list here names a screen."""
    ui = Path(__file__).resolve().parents[1] / "ui" / "src" / "screens"
    texts = [p.read_text() for p in sorted(ui.rglob("*.ts*")) if "SEL_PARAMS" in p.read_text()]
    assert texts, "no screen of the app draws selection.yml's params (SEL_PARAMS)"
    return {tuple(re.findall(r'"(\w+)"', p)) for t in texts for p in re.findall(r'\["params"((?:, "\w+")+)', t)}


def _fact_lists_that_differ(sent: dict, drawn: set) -> list[str]:
    """Guard 5.5: where the page's lists differ from the loader's (core/selection.py): the tables' facts and verdicts
    /api/state sends (`sent`) and the schema's, the order keys sent and the schema's `order`, and the `params` the page
    draws (`drawn`) and the schema's, each by name."""
    from mandately.core import schema as core_schema
    from mandately.core import selection
    out = []
    for name in sorted({*selection.TABLES, *sent["tables"]}):
        spec, got = selection.TABLES.get(name), sent["tables"].get(name)
        for part in ("facts", "verdicts"):
            if spec is None or got is None or list(spec[part]) != got[part]:
                out.append(f"selection.yml {name}: the page's {part} are not core.selection's")
    for name, spec in {**selection.TABLES, **selection.OWN}.items():
        facts = list(spec["facts"])
        when = core_schema.at_path("selection.yml", [name, "0", "when"])["items"]
        enum = when.get("enum") or next(b["enum"] for b in when["anyOf"] if "enum" in b)
        if enum != facts + [f"{selection.NOT}{f}" for f in facts]:
            out.append(f"selection.yml {name}: the schema's facts are not core.selection's")
        then = core_schema.at_path("selection.yml", [name, "0", "then"])
        if then.get("enum", list(spec["verdicts"])) != list(spec["verdicts"]):
            out.append(f"selection.yml {name}: the schema's verdicts are not core.selection's")
    order = core_schema.at_path("selection.yml", ["order"])["properties"]
    for name in sorted({*selection.ORDER_KEYS, *order, *sent["order_keys"]}):
        keys = list(selection.ORDER_KEYS.get(name, ()))
        if name not in order or order[name]["items"]["enum"] != keys:
            out.append(f"selection.yml order.{name}: the schema's keys are not core.selection's ORDER_KEYS")
        if sent["order_keys"].get(name) != keys:
            out.append(f"selection.yml order.{name}: the page's keys are not core.selection's ORDER_KEYS")
    params = core_schema.at_path("selection.yml", ["params"])["properties"]
    out += [f"selection.yml params.{k}: the page draws no value of it" for k in params if (k,) not in
            {p[:1] for p in drawn}]
    out += [f"selection.yml params.{'.'.join(p)}: the page draws it, and the schema names no such key"
            for p in sorted(drawn) if core_schema.at_path("selection.yml", ["params", *p]) is None]
    return out


def test_guard_5_5_the_pages_fact_lists_equal_the_loaders(repo, monkeypatch):
    from mandately.core import selection
    sent = admin.Admin(repo).state()["selection"]
    drawn = _params_drawn()
    assert ("windows",) in drawn and ("auto_release", "sizes") in drawn and ("filing", "needs") in drawn
    assert _fact_lists_that_differ(sent, drawn) == []
    tables = {**sent["tables"], "admission": {**sent["tables"]["admission"],
                                             "verdicts": sent["tables"]["admission"]["verdicts"][1:]}}
    assert _fact_lists_that_differ({**sent, "tables": tables}, drawn - {("wip",)}) == [
        "selection.yml admission: the page's verdicts are not core.selection's",
        "selection.yml params.wip: the page draws no value of it"]
    assert _fact_lists_that_differ(sent, drawn | {("weather",)}) == [
        "selection.yml params.weather: the page draws it, and the schema names no such key"]
    monkeypatch.setitem(selection.ORDER_KEYS, "admission", (*selection.ORDER_KEYS["admission"], "weather"))
    assert _fact_lists_that_differ(sent, drawn) == [
        "selection.yml order.admission: the schema's keys are not core.selection's ORDER_KEYS",
        "selection.yml order.admission: the page's keys are not core.selection's ORDER_KEYS"]


def _refused_text(folder: Path, name: str) -> tuple[str, str]:
    """A seeded fault in a rules file of `folder`: its path and a text its schema refuses, the file's first key (or
    its schema's) given a value of another type; a role's or an agent's front matter a key its schema lacks."""
    from mandately.core import schema as core_schema
    if name.endswith(".md"):
        sub = name.split("/", 1)[0]
        path = f"{sub}/{min(p.name for p in (folder / sub).glob('*.md'))}" if (folder / sub).is_dir() else f"{sub}/zz.md"
        text = (folder / path).read_text() if (folder / path).is_file() else "---\nname: zz\n---\nText.\n"
        return path, text.replace("---\n", "---\nweather: 1\n", 1)
    doc = yaml.safe_load((folder / name).read_text()) if (folder / name).is_file() else {}
    key = next(iter(doc or core_schema.schema(name)["properties"]))
    for wrong in ([7], {"zz": 1}, "zz", 7):
        try:
            core_schema.check(name, {**(doc or {}), key: wrong})
        except core_schema.Invalid:
            return name, yaml.safe_dump({**(doc or {}), key: wrong}, sort_keys=False)
    raise AssertionError(f"{name}: no value of another type is refused at {key}")


def _unchecked(folder: Path, names) -> list[str]:
    """Guard 5.10: each file of `names` the page's check (cli/admin.py `check_folder`) lets through with a fault its
    schema refuses, or refuses without naming it."""
    out = []
    for name in names:
        path, text = _refused_text(folder, name)
        said = admin.check_folder(folder, path, text)
        if said is None or not said.startswith(path):
            out.append(f"{name}: {said or 'the check passes it'}")
    return out


def test_guard_5_10_the_pages_check_loads_every_file_the_loaders_read(repo, tmp_path, monkeypatch):
    folder = tmp_path / "rules"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    files = [n for n in _loaded_files() if n not in NO_SCHEMA and not admin.skill_at(n.replace("<name>", "zz"))]
    assert admin.check_folder(folder) is None and len(files) >= 18
    assert _unchecked(folder, files) == []
    skill = admin.Admin(repo).setting({"file": "skills/zz/SKILL.md", "create": "---\nname: zz\ndescription: 7\n---\nText.\n"})
    assert skill["ok"] is False and skill["problem"].startswith("skills/zz/SKILL.md: ")     # core.skills `parse`
    monkeypatch.setattr(admin, "_load_problem", lambda d: None)                             # a check that loads nothing
    assert _unchecked(folder, ["zones.yml", "agents/<agent>.md"]) == ["zones.yml: the check passes it",
                                                                      "agents/<agent>.md: the check passes it"]


def _off_schema(folder: Path, pack: str) -> list[str]:
    """Each rules file of `folder` its schema refuses, and each role's, agent's and skill's front matter, as
    `pack/file: what the schema says`."""
    from mandately.core import schema as core_schema
    out = []
    for p in sorted(folder.glob("*.yml")):
        if core_schema.schema(p.name) is not None:
            try:
                core_schema.check(p.name, yaml.safe_load(p.read_text()) or {})
            except core_schema.Invalid as e:
                out.append(f"{pack}/{p.name}: {e}")
    for p in sorted([*folder.glob("roles/*.md"), *folder.glob("agents/*.md"), *folder.glob("skills/*/SKILL.md")]):
        rel = p.relative_to(folder).as_posix()
        try:
            core_schema.check(admin.schema_name(rel), yaml.safe_load(admin.split_md(p.read_text())[0] or "") or {})
        except core_schema.Invalid as e:
            out.append(f"{pack}/{rel}: {e}")
    return out


def test_guard_5_15_every_packs_files_and_the_teams_own_hold_to_their_schemas(tmp_path):
    from mandately.cli import init
    packs = Path(policy.DEFAULT_PACK).parent
    assert _off_schema(policy.DEFAULT_PACK, "default") == []
    for pack in sorted(p for p in packs.iterdir() if (p / "pack.yml").is_file()):      # as `mand init` writes it
        made = tmp_path / pack.name
        shutil.copytree(pack, made, ignore=shutil.ignore_patterns("pack.yml"))
        for name in [p.name for p in policy.DEFAULT_PACK.glob("*.yml")]:
            (made / name).write_text(init.pack_text(pack, name))
        assert _off_schema(made, pack.name) == []
    broken = tmp_path / "broken"
    shutil.copytree(policy.DEFAULT_PACK, broken)
    (broken / "classes.yml").write_text((broken / "classes.yml").read_text() + "review_rounds: 0\n")
    (broken / "roles" / "builder.md").write_text((broken / "roles" / "builder.md").read_text()
                                                 .replace("---\n", "---\ncapacity: lots\n", 1))
    assert _off_schema(broken, "broken") == [
        "broken/classes.yml: classes.yml: `review_rounds` is a whole number of rounds, 1 or more",
        "broken/roles/builder.md: role.md: capacity: must be a whole number"]
    assert _off_schema(private_pack(), "own") == []          # the operating team's own rules, where this copy has them


def _docs_text(name: str) -> str | None:
    """The code spans of the docs page cli/admin.py `RULES_DOCS` gives a rules file, as built and committed (the whole
    page, its settings table read from the file's schema at build time where it says `<!-- settings: -->`, STK-4809:
    a key a schema gains reaches the page once `python3 scripts/build_web.py` runs), each as a span; or None for a file
    it gives none."""
    import html
    url = admin.RULES_DOCS.get(name)
    if url is None:
        return None
    path = url.partition("#")[0].strip("/")
    docs = Path(__file__).resolve().parents[1] / "docs"
    page = next(p for p in (docs / f"{path}.html", docs / path / "index.html") if p.is_file()).read_text()
    return "\n".join(f"`{html.unescape(c)}`" for c in re.findall(r"<code>(.*?)</code>", page, re.S))


def _undocumented() -> list[str]:
    """Guard 5.12: each key a schema names (5.4's walk, a table's key and value columns read as its row) that lacks a
    title, a place on a screen or in Files only (`_unplaced`), or a line in its file's docs page (`_docs_text`: the
    key's name in a code span there), as `file: key: lacks ...`; a role's, an agent's and a skill's file by its schema
    (`role.md`), from its pattern's page (cli/admin.py `KIND_FILES`). A schema `RULES_DOCS` gives no page is guard
    5.11's."""
    from mandately.core import schema as core_schema, skills as core_skills
    unplaced = set(_unplaced())
    kinds = {pattern: kind for kind, pattern in admin.KIND_FILES.items()}
    out, seen = [], set()
    for file in sorted(admin.RULES_DOCS):
        name = kinds.get(file) or (admin.SKILL_SCHEMA if file.endswith(f"/{core_skills.MAIN}") else file)
        sch, text = core_schema.expanded(name), _docs_text(file)
        if sch is None or text is None or name in seen:
            continue
        seen.add(name)
        spans = "\n".join(re.findall(r"`([^`\n]+)`", text))

        def walk(node: dict, at: tuple[str, ...], columns: tuple = ()) -> None:
            for k, kid in _keys_of(node).items():
                here = (*at, k)
                if k not in (ROW, NAMED) and k not in columns:
                    lacks = [what for what, ok in (
                        ("a title", kid.get("title")),
                        ("a place", f"{name}: {'.'.join(here)}" not in unplaced),
                        ("a docs line", re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", spans))) if not ok]
                    if lacks:
                        out.append(f"{name}: {'.'.join(here)}: lacks {', '.join(lacks[:-1])}"
                                   f"{' and ' if len(lacks) > 1 else ''}{lacks[-1]}")
                walk(kid, here, (node.get("x-map"), node.get("x-map-value")) if node.get("x-map") and k == ROW else ())
        walk(sch, ())
    return out


def test_guard_5_12_a_schema_key_arrives_with_its_title_its_place_and_its_docs_line(monkeypatch):
    from conftest import ROOT, private
    assert _undocumented() == []
    _schema_changed(monkeypatch, "zones.yml", lambda s: s["properties"].update(weather={"type": "string"}))
    assert _undocumented() == ["zones.yml: weather: lacks a title, a place and a docs line"]
    _schema_changed(monkeypatch, "zones.yml", lambda s: s["properties"].update(weather={"type": "string", "title": "W"}))
    monkeypatch.setitem(admin.FILES_ONLY, ("zones.yml", "weather"), "a made-up key")
    assert _undocumented() == ["zones.yml: weather: lacks a docs line"]
    # a skill's front matter, from the page both skill folders link (row 2.118)
    _schema_changed(monkeypatch, "skill.md", lambda s: s["properties"].update(weather={"type": "string", "title": "W"}))
    monkeypatch.setitem(admin.FILES_ONLY, ("skills/<name>/SKILL.md", "weather"), "a made-up key")
    assert _undocumented() == ["skill.md: weather: lacks a docs line", "zones.yml: weather: lacks a docs line"]
    # CI's tests lane runs every test for a change to a schema (scripts/select_tests.py `WHOLE`), this one with them
    assert '"src/mandately/admin/schemas/"' in private(ROOT / "scripts" / "select_tests.py").read_text()


# --- guards 5.3 and 5.16: the keys the loaders read (STK-4076) -------------------------------------------------------
def _unread(reads: dict | None = None) -> list[str]:
    """Guard 5.3: each key a schema names (cli/admin.py `schema_kids`) that no loader reads (`loader_reads`, from
    src/mandately/admin/reads.json or `reads`), the highest of a part no loader reads, as `file: key`. None is passed
    by name: a role's, an agent's and a skill's front matter is noted as its file's (core.schema `tracked`), each file's
    `format` as core.policy `upgraded` reads it (`noted`), and a mapping's items and values as they hand keys over."""
    from mandately.core import schema as core_schema
    out = []
    for name in core_schema.names():

        def walk(node: dict, at: tuple[str, ...]) -> None:
            for k, kid in admin.schema_kids(node).items():
                here = (*at, k)
                if admin.loader_reads(name, here, reads):
                    walk(kid, here)
                else:
                    out.append(f"{name}: {'.'.join(here)}")
        walk(admin._expanded(name), ())
    return out


def test_guard_5_3_every_schema_key_is_read_by_a_loader_or_says_the_page_alone_reads_it(monkeypatch):
    """It reads src/mandately/admin/reads.json, which the whole suite writes (scripts/schema_reads.py), and never runs
    the suite itself."""
    assert _unread() == []
    assert {"role.md", "agent.md", "skill.md"} <= set(admin.loader_keys())         # front matter, noted (STK-4357)
    assert _unread({**admin.loader_keys(), "skill.md": frozenset()}) == ["skill.md: name", "skill.md: description"]
    _schema_changed(monkeypatch, "zones.yml", lambda s: s["properties"].update(          # a schema entry alone
        weather={"type": "string", "title": "Weather", "description": "A key no loader reads."}))
    assert _unread() == ["zones.yml: weather"]
    _schema_changed(monkeypatch, "zones.yml", lambda s: s["properties"]["weather"].update(
        {"x-page": "the page draws it, and no loader reads it"}))
    assert _unread() == []
    assert _unread({**admin.loader_keys(), "zones.yml": frozenset()}) == \
        ["zones.yml: zones", "zones.yml: hooks"]                                                    # a read lost


# What no other test sets, set here: each key a loader reads as its file loads, so the suite's reads hold it.
REACHED = [
    *(("lifecycle.yml", ("retention", k)) for k in ("build", "ship", "spend", "incident", "agent", "skill", "proposal",
                                                    "rotation", "canary", "seat", "export", "draft", "project", "main")),
    *(("lifecycle.yml", ("ship", "states", "[]", "limits", "[]", k)) for k in ("after_min", "when", "then", "why",
                                                                               "max", "counts")),
    *(("lifecycle.yml", ("run", "wakes", "[]", "rows", "[]", k)) for k in ("when", "then", "why")),
    ("lifecycle.yml", ("run", "events", "run.refused")), ("playbooks.yml", ("marks", "due")),
    ("connections.yml", ("alerts", "[]", "projects")), ("connections.yml", ("cloud", "network")),
    ("connections.yml", ("cloud", "size")), ("connections.yml", ("spend", "[]", "workspace")),
    ("connections.yml", ("spend", "[]", "subscription")),
]


def test_guard_5_3_the_keys_no_other_test_sets_are_read_as_their_files_load(tmp_path, monkeypatch):
    """Guard 5.3's leftovers a test can reach, in one folder: each read as the folder loads and as each connection is
    built (core.schema `READS`, a mapping's items and values among them). A connection with no token on this machine
    refuses to connect after it read them."""
    import contextlib
    from mandately.cli import local
    from mandately.core import ledger
    from mandately.core import schema as core_schema
    d = tmp_path / "rules"
    shutil.copytree(policy.DEFAULT_PACK, d)
    lc = yaml.safe_load((d / "lifecycle.yml").read_text())
    lc["retention"] = {k: 30 for k in ledger.KINDS}
    lc["ship"]["states"]["riding"]["limits"] = [{"after_min": 60, "when": ["not paused"], "then": "wake Conductor",
                                                  "why": "a ship waits", "max": 2, "counts": "work"}]
    lc["run"]["wakes"] = {"slow": {"rows": [
        {"when": ["run_ended", "state is failed", "run_since"], "then": "nobody", "why": "a run since"},
        {"when": ["run_ended", "state is failed", "not run_going"], "then": "wake Conductor", "why": "it failed"}]}}
    lc["run"]["events"]["run.refused"] = "failed"
    (d / "lifecycle.yml").write_text(yaml.safe_dump(lc, sort_keys=False))
    pb = yaml.safe_load((d / "playbooks.yml").read_text())
    pb.setdefault("marks", {})["due"] = "deadline"
    (d / "playbooks.yml").write_text(yaml.safe_dump(pb, sort_keys=False))
    policy.load(d)
    for doc in ({"alerts": [{"kind": "sentry", "org": "acme", "projects": ["api"]}],
                 "cloud": {"kind": "hetzner", "network": "12345"},
                 "spend": [{"kind": "portkey", "workspace": "w"}, {"kind": "azure_openai", "subscription": "s"}]},
                {"cloud": {"kind": "azure", "size": "Standard_B2s"}}):
        doc = core_schema.read("connections.yml", doc)
        for section in doc:
            for cfg in (doc[section] if isinstance(doc[section], list) else [doc[section]]):
                with contextlib.suppress(Exception):         # no token here: it refuses after reading its settings
                    local.build_adapter(section, cfg)
    got: dict = {}
    for f, p in list(core_schema.READS):
        got.setdefault(f, set()).add(admin.canonical(f, p))
    got = {f: frozenset(k) for f, k in got.items()}
    assert [f"{f}: {'.'.join(k)}" for f, k in REACHED if not admin.loader_reads(f, k, got)] == []


def test_guard_5_16_a_key_no_loader_reads_yet_is_refused_at_draft_time(tmp_path, monkeypatch):
    """close_after_h's row as it stood before STK-3005, a schema entry alone: a setting of it says no loader reads it
    and opens nothing (`/api/setting`, then `/api/pull-request`'s check, `Admin.proposed`); read, it passes."""
    shutil.copytree(policy.DEFAULT_PACK, tmp_path / ".mandately")
    a = admin.Admin(tmp_path)
    key = ["build", "states", "todo", "close_after_h"]
    ops = [{"op": "put", "key": key, "value": 48}, {"op": "put", "key": [*key[:-1], "close_to"], "value": "cancelled"},
           {"op": "put", "key": [*key[:-1], "timeout_h"], "value": 24}]
    body = {"file": "lifecycle.yml", "hash": a.where("lifecycle.yml", ".".join(key))["hash"], "ops": ops}
    read = a.setting(body)
    assert (read["ok"], read["problem"]) == (True, None)                    # read since STK-3005
    before = {f: frozenset(k for k in keys if "close_after_h" not in k) for f, keys in admin.loader_keys().items()}
    with monkeypatch.context() as m:                    # the read set before STK-3005, this test's own
        m.setattr(admin, "loader_keys", lambda: before)
        r = a.setting(body)
        says = ("No loader reads lifecycle.yml build.states.todo.close_after_h yet, so it would change nothing. "
                "Leave it out.")
        assert (r["ok"], r["problem"]) == (False, says) and r["lines"]
        with pytest.raises(admin.Refused) as e:
            a.proposed({"files": [r["entry"]]})
        assert str(e.value) == f"Nothing was opened. {says}"
    assert (tmp_path / ".mandately" / "lifecycle.yml").read_text() == (policy.DEFAULT_PACK / "lifecycle.yml").read_text()


# --- a new screen is its own files (STK-3927) ---------------------------------------------------------------------------
# The files every screen shares: a new screen edits none, and none names one by what only a screen has (its views, its
# calls, its folder of the app, its part of the docs). The app finds each screen by its folder (ui/src/shell/screens.ts
# `import.meta.glob`), so its registry, router, menu and shell name none either; their comments may.
SHARED = ("AGENTS.md", "tests/test_admin.py", "src/mandately/cli/admin.py", "docs/workspace-management/the-app.md",
          "tests/test_reads.py", "ui/src/shell/screens.ts", "ui/src/router.tsx", "ui/src/main.tsx", "ui/src/shell/Menu.tsx", "ui/src/shell/Shell.tsx")


def _ts_code(text: str) -> str:
    """An app source file without its comments: block comments (a JSX comment's inside too) and a line comment at a
    line's start or after a space, so `https://` in a string stays."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(^|\s)//.*", r"\1", text, flags=re.M)


def _own_calls(root: Path) -> set[str]:
    """The calls the page's own code answers (cli/admin.py `do_GET`, `do_POST`): a screen that reads one too, as Record
    reads the signed record's address, does not make it the screen's."""
    import ast
    tree = ast.parse((root / "src/mandately/cli/admin.py").read_text())
    own = (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in ("do_GET", "do_POST"))
    return {c.value for f in own for c in ast.walk(f) if isinstance(c, ast.Constant) and isinstance(c.value, str)
            and c.value.startswith("/api/")}


def _named_screens(root: Path) -> list[str]:
    """Each place a shared file of `root` names a screen the page finds there: `file:line: name`."""
    from mandately.cli import page
    names: set[str] = set()
    for s in page.found():
        names |= {*s.views, *s.paths, *s.get, *s.post, f"screens/{s.name}/", f"admin/{s.name}.md"}
    names -= _own_calls(root)
    said = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?![\w/-])")
    texts = {f: (root / f).read_text() for f in SHARED
             if f != "AGENTS.md" or (root / f).exists()}        # AGENTS.md stays private (.publish-exclude)
    texts = {f: _ts_code(t) if f.endswith((".ts", ".tsx")) else t for f, t in texts.items()}
    return [f"{f}:{n}: {m.group(1)}" for f, text in texts.items() for n, line in enumerate(text.splitlines(), 1)
            for m in said.finditer(line)]


def test_no_shared_file_names_a_screen():
    assert _ts_code('a = "https://x"; // gone\nb = <p>{/* gone */}kept</p>; /* gone\n too */ c') == \
        'a = "https://x"; \nb = <p>{}kept</p>;  c'                                     # the stripper itself
    assert _named_screens(Path(__file__).resolve().parents[1]) == []


# A screen made only of new files: its module, its folder of the app, its part of the docs and its tests, each naming it
# `@N@` until it is written (`MADE_UP_NAME`), so no shared file holds its name.
MADE_UP_NAME = "madeup"
MADE_UP = {
    "ui/src/screens/@N@/screen.json": '{\n "name": "@N@",\n "views": {\n  "area:@N@": {\n   "path": "/work/@N@",\n'
                                      '   "menu": {\n    "area": "Work",\n    "label": "Made up",\n    "at": 45\n   }\n'
                                      '  }\n }\n}\n',
    "ui/src/screens/@N@/index.tsx": '''// A made-up screen (tests/test_admin.py MADE_UP): its read, drawn on the kit.
import { ReadScreen, type Kept } from "@/kit/page";
import type { ScreenProps } from "@/shell/screens";

type Data = Kept & { n: number };

export default function MadeUp(_: ScreenProps) {
  return (
    <ReadScreen<Data> route="/api/@N@" kicker="Work" title="Made up" lead="A screen made of its own files." hook="@N@">
      {(d) => <p className="m-0" data-@N@="">{d.n} rows</p>}
    </ReadScreen>
  );
}
''',
    "src/mandately/admin/@N@.md": "<!-- area: 445 Work Made up -->\n"
                                  "<!-- in docs/workspace-management/the-app.md: app 999 -->\n## Made up\n\n"
                                  "A screen made of its own files.\n",
    "src/mandately/cli/@N@.py": '''"""A made-up screen: its read, its call and the read the page keeps, in a module of its own."""
from __future__ import annotations

from mandately.cli import page


def kept(pg, policy):
    return "@N@", lambda snap, now: {"n": sum(1 for _ in snap.rows())}


def api_@N@(call) -> dict:
    pg = call.page
    if pg.team is None:
        return {"read": False}
    policy = pg.team.rules()
    with pg.opened() as led:
        return call.served(led, kept(pg, policy), policy.version)


SCREEN = page.Screen("@N@", paths={"area:@N@": "/work/@N@"}, views=("area:@N@",), get={"/api/@N@": api_@N@},
                     kept=(page.Kept(kept, "/api/@N@"),),
                     not_built={"@N@-more": {"what": "more of it", "issue": "STK-3927"}})
''',
    "tests/screens/test_@N@.py": '''"""A made-up screen's tests: its place in the menu, its rows of the headless check, and that it is found, served,
read, kept, in the menu and in the docs."""
from __future__ import annotations

import http.client
import re
from pathlib import Path

from stack_page import _listed, frame  # noqa: F401 - fixtures
from test_signin import current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:@N@": ("Work", "Made up", 45)}
FRAMED = {"area:@N@": ("Work lists", _listed("Work lists"))}
FRAMED_AT = {"area:@N@": 85}


def test_it_is_found_served_read_kept_in_the_menu_and_in_the_docs(frame):
    import sys
    from mandately.cli import admin, page
    assert "@N@" in [s.name for s in page.found()] and admin.NOT_BUILT["@N@-more"]["issue"] == "STK-3927"
    assert page.view_at("/work/@N@") == "area:@N@" and page.app_route("/work/@N@")
    port = frame.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", "/work/@N@", headers={"Host": f"127.0.0.1:{port}"})
    r = conn.getresponse()                                  # its address is the app's page
    assert (r.status, r.getheader("Content-Type").split(";")[0]) == (200, "text/html")
    conn.close()
    h, _ = sign_in(frame, "tok-ann")
    status, _, data = current(frame, "/api/@N@", headers=h)
    assert status == 200 and data["n"] >= 0 and data["as_of"], data
    frame.passed()
    assert frame.keeper.reading("@N@") is False
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "scripts"))
    import build_web
    built = build_web.source(root / "docs" / "workspace-management" / "the-app.md")
    assert "## Made up\\n\\nA screen made of its own files." in built
    assert re.search(r"^\\| Work \\| [^|\\n]* and Made up \\|$", built, re.M), built
''',
}


def test_a_made_up_screen_of_new_files_alone_is_found_served_read_and_framed_by_its_rows(tmp_path):
    """A screen made only of new files (`MADE_UP`), added to a copy of the package, its app's source, its tests and its
    docs: its own tests find it, serve its address, read it, keep its read and put it in the docs; its module and its
    folder of the app declare the same address and the same place in the menu as its test file; its rows of the
    headless check list the scenarios of its group (cli/page.py, STK-3927); and no shared file of the copy names it, or
    any other. Its frames need the app built with it, which no browser lane does: every real screen's are framed."""
    import os
    import subprocess
    import sys
    root, copy = Path(__file__).resolve().parents[1], tmp_path / "copy"
    for part in ("src", "tests", "scripts", "docs", "design", "ui/src"):          # design/: the tokens test_ui_kit reads
        shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("pyproject.toml", "AGENTS.md"):
        if (root / name).exists():                                 # AGENTS.md stays private (.publish-exclude)
            shutil.copy(root / name, copy / name)
    for path, text in MADE_UP.items():
        path, text = path.replace("@N@", MADE_UP_NAME), text.replace("@N@", MADE_UP_NAME)
        assert not (copy / path).exists(), path                    # new files only
        (copy / path).parent.mkdir(parents=True, exist_ok=True)
        (copy / path).write_text(text)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "PYTEST_XDIST_WORKER")}
    env.update(PYTHONPATH=os.pathsep.join([str(copy / "src"), env.get("PYTHONPATH", "")]))
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist",
                           f"tests/screens/test_{MADE_UP_NAME}.py",
                           "tests/test_admin.py::test_headless_every_declared_view_has_its_row_and_each_scenario_the_inventory_lists",
                           "tests/test_admin.py::test_no_shared_file_names_a_screen",
                           "tests/test_ui_kit.py::test_each_screen_declares_the_same_addresses_in_its_module_and_its_ui_folder",
                           "tests/test_ui_kit.py::test_the_apps_menu_is_todays_places_labels_and_order"],
                          cwd=copy, env=env, capture_output=True, text=True, timeout=500)
    assert done.returncode == 0 and "5 passed" in done.stdout, done.stdout[-3000:] + done.stderr[-2000:]
