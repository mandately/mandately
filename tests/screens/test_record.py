"""Record (ui/src/screens/record/, cli/record.py): its tests, its place in the menu and its rows of the headless check
(cli/page.py)."""
from __future__ import annotations

import datetime
import json
import re
import shutil
import threading
from pathlib import Path

import pytest

from mandately import cli
from mandately.cli import admin, page, record
from mandately.core import policy
from mandately.core import schema as core_schema
from mandately.core.ledger import SQLiteLedger
from stack_page import (BARE_AGENT, HISTORY_CONTROL, MADE, NAMED_AGENT, OWNER, PUSHED_AT, SCHEMES, WIDTHS,  # noqa: F401
                        _Frames, _listed, _shots, _slug, _team_rules, _until, frame, made_weeks, named_team, on_laptop, pinned,
                        scenario, scenario_files)
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:record": ("Reports", "Record", 30)}                # after Spend, under Reports (STK-5188)
FRAMED = {"area:record": ("Record", _listed("Record")),
          "area:record:export": ("Record", _listed("Record"))}
FRAMED_AT = {"area:record": 230, "area:record:export": 235}


# --- Record (STK-3732, the canvas's AppRecord) -------------------------------------------------------------------------
# The screen over a made week with its record (tests/test_reads.py `make_record`: lifecycle.yml's retention, keys.yml
# with a key due, Ann's and Bo's training, an export made before), in each of the board's three scenarios: the owner
# with the stack's signing key, a stack with none, and a person who is not the owner. Each tab is its own address; every
# row names its rule and file, said "as of". A key's value set where the page runs never reaches it.
RECORD_SCENARIOS = ("Owner", "No signing key", "Not the owner")


RECORD_TABS = ("ledger", "export", "retention", "keys", "training", "standards")


RECORD_SECRET = "sk_live_wexby_never_shown"


def _record_server(tmp_path, monkeypatch, multica, made_weeks, name: str, key: Path | None = None,  # noqa: F811
                   files: dict[str, str] | None = None):
    from test_reads import RECORD_SIGNER, make_record, record_files
    now = MADE                                          # the made week's clock
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": (
        f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"),
        **record_files(now), **(files or {})})
    state = tmp_path / "state"
    state.mkdir()
    shutil.copy(made_weeks("week"), state / "ledger.db")
    led = SQLiteLedger(state / "ledger.db")
    try:
        make_record(led, now)
    finally:
        led.db.close()
    env = {**ENV, "MULTICA_SERVER_URL": multica.url, "STRIPE_SECRET_KEY": RECORD_SECRET}
    if name != "No signing key":
        env |= {"MANDATELY_EXPORT_KEY": str(key or tmp_path / "the-teams-key"), "MANDATELY_EXPORT_SIGNER": RECORD_SIGNER}
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", env, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name = state / "ledger.db", work / ".mandately", name
    srv.token = "tok-bo" if name == "Not the owner" else "tok-ann"
    pinned(srv, now)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def record_srv(request, tmp_path, monkeypatch, multica, made_weeks):  # noqa: F811
    """The stack's page over a made week with its record, in the board scenario `request.param`, signed in as Ann (the
    owner) or, for Not the owner, Bo (release, go and ship)."""
    srv = _record_server(tmp_path, monkeypatch, multica, made_weeks, getattr(request, "param", RECORD_SCENARIOS[0]))
    yield srv
    srv.shutdown()
    srv.server_close()


def _record(srv, query: str = "", token: str | None = None) -> dict:
    """Record's six tabs read as one (cli/record.py `TABS`, STK-5473), `query` the ledger's (a find, a page), each tab's
    settings beside the others'."""
    h, out = sign_in(srv, token or srv.token)[0], {"settings": {}}
    for tab, route in record.TABS.items():
        status, _, data = current(srv, route + (query if tab == "ledger" else ""), headers=h)
        assert status == 200, data
        out.update({**data, "settings": {**out["settings"], **data.get("settings", {})}})
    return out


def _record_rules(d: dict) -> list[dict]:
    """Every rule the read names: the screen's own, each kind kept, each key, each training record and each export."""
    r = d["retention"]
    return [*d["rules"].values(), r["rule"], r["erasure_rule"], *([r["job_rule"]] if r["job_rule"] else []),
            *(k["rule"] for k in r["kinds"]), *(x for k in d["keys"]["keys"] for x in (k["rule"], k["state_rule"])),
            *(t["rule"] for t in d["training"]["records"]), *(e["rule"] for e in d["exports"])]


@pytest.mark.parametrize("record_srv", RECORD_SCENARIOS, indirect=True)
def test_record_reads_each_board_scenario_with_the_rule_and_file_on_every_row(record_srv):
    from test_reads import RECORD_SIGNER
    d = _record(record_srv)
    assert datetime.datetime.fromisoformat(d["as_of"])
    assert all(r["file"] and r["key"] for r in _record_rules(d)), _record_rules(d)
    assert (d["signer"], d["owner"]) == {"Owner": (RECORD_SIGNER, True), "No signing key": (None, True),
                                         "Not the owner": (RECORD_SIGNER, False)}[record_srv.name]
    assert d["rules"]["export"] == {"file": "people.yml", "key": "owner"}
    # named as Multica named her at her sign-in; where nobody signed in as Ann, by her people.yml id (AGENTS.md)
    assert [e["by"] for e in d["exports"]] == [OWNER if record_srv.name == "Not the owner" else "Ann Smith"]
    assert len(d["rows"]) == record.PAGE < d["total"] and d["page"] == 1 and len(d["chain"]) == 4
    assert [r["seq"] for r in d["rows"]] == sorted((r["seq"] for r in d["rows"]), reverse=True)
    assert d["chain"][-1]["seq"] == d["rows"][0]["seq"]                   # the chain ends at the newest row
    older = _record(record_srv, "?page=2")
    assert older["rows"][0]["seq"] < d["rows"][-1]["seq"] and older["total"] == d["total"] and older["page"] == 2
    found = _record(record_srv, "?by=key&q=wx-3")
    assert found["rows"] and {r["row"] for r in found["rows"]} == {"board:WX-3"}
    sign_in(record_srv, "tok-bo")                       # the page knows Bo by the name Multica gave at his sign-in
    assert {r["by"] for r in _record(record_srv, "?by=person&q=Bo%20Lind")["rows"]} == {"Bo Lind"}
    h = sign_in(record_srv, record_srv.token)[0]
    assert call(record_srv, "GET", "/api/record?by=title&q=x", headers=h)[0] == 400
    assert call(record_srv, "GET", "/api/record?page=abc", headers=h)[2]["page"] == 1     # a page that is no number: the first


@pytest.mark.parametrize("record_srv", ["Not the owner"], indirect=True)
def test_record_refuses_the_export_to_one_without_the_right_and_says_who_has_it(record_srv, browser):
    """Bo may release, go and ship but is not the owner: the export is refused by the stack, and Record's Export tab
    draws it switched off with why, naming people.yml's owner."""
    status, _, refused = call(record_srv, "POST", "/api/record", {}, headers=sign_in(record_srv, "tok-bo")[0])
    assert (status, refused["error"]) == (403, f"Only the owner exports the signed record: people.yml names {OWNER}.")
    frames = _Frames(record_srv, browser, 1280, "light", [])
    try:
        frames.show("area:record:export")
        card = frames.page.locator("[data-rec-export-card]")
        assert card.get_by_role("button", name="Export the signed record").is_disabled()
        assert card.locator("[data-rec-why=owner]").inner_text() == "The owner exports it, as people.yml says."
        assert card.locator("[data-rule='people.yml owner']").count() == 1
        assert frames.check("area:record:export") == []
    finally:
        frames.page.close()
    led = SQLiteLedger(record_srv.ledger)
    try:
        assert [r.data["by"] for r in led.rows(kind="export")] == [OWNER]           # nothing recorded for a refusal
    finally:
        led.db.close()


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_record_shows_each_key_by_name_only_never_its_value(record_srv, browser):
    """keys.yml names STRIPE_SECRET_KEY, held outside the stack, and the stack's own environment holds its value: the
    read and the Keys tab give its name, state, holders and rule, and the value nowhere."""
    status, _, raw = call(record_srv, "GET", "/api/record-keys", headers=sign_in(record_srv, "tok-ann")[0])
    assert status == 200 and RECORD_SECRET not in json.dumps(raw)
    (key,) = [k for k in _record(record_srv)["keys"]["keys"] if k["name"] == "STRIPE_SECRET_KEY"]
    assert (key["state"], key["held_by"], key["rule"]) == ("held", ["outside:product"],
                                                           {"file": "keys.yml", "key": "keys.STRIPE_SECRET_KEY"})
    frames = _Frames(record_srv, browser, 400, "dark", [])
    try:
        frames.show("area:record:keys")
        p = frames.page
        assert p.locator("[data-key=STRIPE_SECRET_KEY] [data-key-state=held]").inner_text() == "not rotated here"
        assert p.locator("[data-key=OPENROUTER_API_KEY] [data-key-state=due]").inner_text().startswith("due since ")
        assert p.locator("[data-key=OLD_DEPLOY_KEY] [data-key-state=retired]").count() == 1
        # a retired key names its own row's rule, as every key does, and the state that retired it (the look on STK-4217)
        assert p.locator("[data-key=OLD_DEPLOY_KEY] [data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)") == [
            "keys.yml keys.OLD_DEPLOY_KEY", "lifecycle.yml rotation.states.retired"]
        assert RECORD_SECRET not in p.content()
        assert frames.check("area:record:keys") == []
    finally:
        frames.page.close()


# What each board scenario's Export tab says, by its element and its words.
RECORD_SEEN = {"Owner": ("signed", "Signed as wexby-labs; holds the chain in the Microsoft Agent Governance Toolkit's "
                                   "format too."),
               "No signing key": ("nokey", "No signing key yet"),
               "Not the owner": ("owner", "The owner exports it, as people.yml says.")}


@pytest.mark.parametrize("record_srv", RECORD_SCENARIOS, indirect=True)
def test_record_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(record_srv, browser, tmp_path):
    """Each scenario of AppRecord framed as the headless check frames a screen, at 400 px dark and 1280 px light (each
    width and each scheme once: a scheme moves no cell): every tab for the owner, and Export for the other two, each with
    its words, a rule with its file, its "as of", no console error and no sideways scroll. The frames are `area-record-<tab>-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set
    in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    tabs = RECORD_TABS if record_srv.name == "Owner" else ("export",)
    for width, scheme in ((400, "dark"), (1280, "light")):
        frames = _Frames(record_srv, browser, width, scheme, into)
        try:
            for tab in tabs:
                view = "area:record" if tab == "ledger" else f"area:record:{tab}"
                frames.show(view)
                p, main = frames.page, frames.page.locator("[data-main]")
                assert p.get_by_role("navigation", name="The ledger and its evidence").locator(
                    "[aria-current=page]").get_attribute("data-tab") == tab
                assert main.locator("[data-as-of]").count() >= (tab != "standards")      # the rules alone: no "as of"
                if tab != "standards":
                    assert main.locator("[data-rule]").count() >= 1, tab
                if tab == "ledger":
                    assert main.locator("[data-chain] [data-link]").count() == 4
                    assert main.locator("[data-pager]").inner_text().startswith(f"1 to {record.PAGE} of ")
                elif tab == "export":
                    why, says = RECORD_SEEN[record_srv.name]
                    assert main.locator(f"[data-rec-why={why}]").inner_text() == says
                    assert main.get_by_role("button", name="Export the signed record").is_enabled() is \
                        (record_srv.name == "Owner")
                    assert main.locator("tr[data-export]").count() == 1
                elif tab == "retention":
                    assert main.locator("[data-kind]").count() == 2
                    assert main.locator("[data-removals]").count() == 0                # folded at rest
                    main.locator("[data-preview]").get_by_role("button", name="Tonight's removals").click()
                    assert int(main.locator("[data-removals]").get_attribute("data-removals")) > 0
                elif tab == "training":
                    assert main.locator("[data-training-row]").count() == 2
                    assert "due since " in main.locator("[data-training-row='bo@wexby.test']").inner_text()
                elif tab == "standards":          # read through its loader: its rows, or the words for none
                    assert main.locator("[data-not-built]").count() == 0
                    assert main.locator("[data-standards-from], [data-standards-none]").count() == 1
                found = frames.check(view) + _record_fits(p, width, tab)
                frames.save(f"area-record-{tab}")
                if found:
                    wrong[f"{tab}-{width}-{scheme}"] = found
        finally:
            frames.page.close()
    assert wrong == {}, wrong


# A row of a Record table, or a key, is a few lines at most at any width (STK-3906's frames: a key's row ran 375 to 800 px
# at 400 px, When wrapped onto four lines); every time is one short line; a key's state badge is whole; the open tab is
# in view (at 400 px the row of tabs scrolled, and Standards showed no marked tab).
ROW_MOST = 170                      # px: five short lines (a key's longest name, its badge and Change, its holders,
                                    # its rule); Change, a button, is the line's height (STK-4073)


def _record_fits(p, width: int, tab: str) -> list[str]:
    wrong = []
    sel = p.get_by_role("navigation", name="The ledger and its evidence").locator("[aria-current=page]").bounding_box()
    if sel is None or sel["x"] < 0 or sel["x"] + sel["width"] > width:
        wrong.append(f"the open tab is out of view: {sel}")
    rows = {"ledger": "[data-seq]", "export": "tr[data-export]", "retention": "tr[data-kind-row], tr[data-removal]",
            "keys": "li[data-key]"}.get(tab)
    if rows:
        tall = p.locator(f"[data-main] {rows}").evaluate_all(
            f"els => els.map((e) => Math.round(e.getBoundingClientRect().height)).filter((h) => h > {ROW_MOST})")
        if tall:
            wrong.append(f"{len(tall)} rows taller than {ROW_MOST} px: {tall[:5]}")
    times = p.locator("[data-main] [data-time]").evaluate_all(       # in one read: a re-read may redraw the rows
        "els => els.map((e) => [e.textContent, Math.round(e.getBoundingClientRect().height)])")
    long = [t for t, h in times if not re.fullmatch(r"\d{1,2} [A-Z][a-z]{2}, \d\d:\d\d", t) or h > 30]
    if long:
        wrong.append(f"a time on more than one short line: {long[:3]}")
    clipped = p.locator("[data-main] [data-key-state]").evaluate_all(
        "els => els.filter((e) => { const b = e.getBoundingClientRect(), li = e.closest('li').getBoundingClientRect();"
        " return e.scrollWidth > e.clientWidth + 1 || b.right > li.right + 1 || b.right > window.innerWidth; })"
        ".map((e) => e.textContent)")
    if clipped:
        wrong.append(f"key states clipped: {clipped}")
    return wrong


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_record_finds_by_key_rule_and_person_and_pages_older_and_newer(record_srv, browser):
    sign_in(record_srv, "tok-bo")                       # the page knows Bo by the name Multica gave at his sign-in
    frames = _Frames(record_srv, browser, 1280, "light", [])
    try:
        frames.show("area:record")
        p, main = frames.page, frames.page.locator("[data-main]")
        newest = main.locator("[data-seq]").first.get_attribute("data-seq")
        main.get_by_role("button", name=f"Next {record.PAGE}").click()            # the kit's paged list, 50 a page
        _until(lambda: main.locator("[data-seq]").first.get_attribute("data-seq") != newest, "older")
        assert int(main.locator("[data-seq]").first.get_attribute("data-seq")) < int(newest)
        assert "page=" in p.evaluate("location.search")                            # the page in the address
        main.get_by_role("button", name=f"Previous {record.PAGE}").click()
        _until(lambda: main.locator("[data-seq]").first.get_attribute("data-seq") == newest, "newer")
        box = main.locator("[data-record-q]")
        box.fill("WX-3")
        main.locator("[data-record-find]").click()
        main.locator("[data-record-clear]").wait_for()
        _until(lambda: {t.strip() for t in main.locator("[data-seq] [data-issue]").all_inner_texts()}
               == {"WX-3"}, "found WX-3")
        main.get_by_role("radio", name="Person").click()
        main.locator("[data-record-q]").fill("Bo Lind")
        main.locator("[data-record-q]").press("Enter")
        _until(lambda: main.locator("[data-seq]").count() > 0 and {t.strip() for t in main.locator(
            "[data-seq] [data-by]").all_inner_texts()} == {"Bo Lind"}, "found Bo")
        main.get_by_role("radio", name="Rule").click()
        main.locator("[data-record-q]").fill("no.such.rule")
        main.locator("[data-record-find]").click()
        main.locator("[data-found-none]").wait_for()
        assert main.locator("[data-found-none]").inner_text() == "Nothing on the ledger matches no.such.rule."
        main.locator("[data-record-clear]").click()
        _until(lambda: main.locator("[data-seq]").first.get_attribute("data-seq") == newest, "all again")
        assert frames.check("area:record") == []
    finally:
        frames.page.close()


def test_record_exports_the_signed_record_in_one_click_and_mand_verify_checks_the_download(tmp_path, monkeypatch,
                                                                                         multica, made_weeks,  # noqa: F811
                                                                                         browser, capsys):
    """The owner's Export on Record's Export tab does what Overview's card does (STK-3103): one download of the 4
    files, signed with the stack's key, that `mand verify` checks, and one `export` row more, shown under Exported
    before once read again. Without ssh-keygen it skips, and fails in CI."""
    from test_reads import RECORD_SIGNER
    from test_retention_export import keypair, need_ssh_keygen
    need_ssh_keygen()
    key, allowed = keypair(tmp_path / "keys", RECORD_SIGNER)
    srv = _record_server(tmp_path, monkeypatch, multica, made_weeks, "Owner", key=key)
    frames = _Frames(srv, browser, 400, "light", [])
    try:
        frames.show("area:record:export")
        card = frames.page.locator("[data-rec-export-card]")
        with frames.page.expect_download() as got:
            card.get_by_role("button", name="Export the signed record").click()
        path = tmp_path / got.value.suggested_filename
        got.value.save_as(path)
        status = card.locator("[data-record-status]")
        status.locator("text=Exported ").wait_for()
        assert status.inner_text() == f"Exported {path.name}. The ledger records that you exported it."
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
            z.extractall(tmp_path / "download")
            assert sorted(n.split("/", 1)[1] for n in z.namelist()) == ["agt-audit.json", "ledger.json",
                                                                        "manifest.json", "manifest.json.sig"]
        assert cli.main(["verify", str(tmp_path / "download" / path.stem), "--allowed-signers", str(allowed)]) == 0
        assert f"signed by {RECORD_SIGNER}" in capsys.readouterr().out
        assert [e["file"] for e in _record(srv)["exports"]][0] == path.name
        assert frames.check("area:record:export") == []
    finally:
        frames.page.close()
        srv.shutdown()
        srv.server_close()


# The inventory's Record scenarios where its tabs draw differently: an empty ledger, a large one, no right, a laptop and a
# phone. The headless check frames its Ledger and Export in all nine (FRAMED); Watch week, Rules on and Reading · as of
# draw its tabs as Busy does, so each tab is drawn there by the headless check's Ledger and Export alone.
RECORD_SEEN_IN = ["First run", "Busy", "No right", "Laptop", "Phone"]


assert set(RECORD_SEEN_IN) <= set(_listed("Record"))


@pytest.mark.parametrize("scenario", RECORD_SEEN_IN, indirect=True, ids=[_slug(s) for s in RECORD_SEEN_IN])
def test_record_tabs_in_each_inventory_scenario(scenario, browser, tmp_path):
    """map.py SCN_ROWS' "Record" scenarios on the made week: each tab draws at its own address with its tab marked and
    its "as of", Standards reads its rows through the loader, the first run says the ledger is empty, a person with no
    right sees the export switched off naming the owner, and a laptop draws the stack's tabs."""
    width = 400 if scenario.name == "Phone" else 1280
    frames = _Frames(scenario, browser, width, "light", [tmp_path])
    p, main = frames.page, frames.page.locator("[data-main]")
    try:
        for tab in RECORD_TABS:
            view = "area:record" if tab == "ledger" else f"area:record:{tab}"
            frames.show(view)
            assert frames.check(view) == [], view
            assert _record_fits(p, width, tab) == [], (view, width)
            on_laptop(scenario, p)
            assert p.get_by_role("navigation", name="The ledger and its evidence").locator(
                "[aria-current=page]").get_attribute("data-tab") == tab
            if tab == "ledger" and scenario.name == "First run":        # day 1: the `watch` word and little else
                links = main.locator("[data-chain] [data-link]").count()
                assert 0 < links <= 4 and main.locator("[data-seq]").count() < record.PAGE, links
            elif tab == "ledger":
                assert main.locator("[data-chain] [data-link]").count() == 4 and \
                    main.locator("[data-pager]").inner_text().startswith(f"1 to {record.PAGE} of ")
            if tab == "export":                                            # the scenario's stack has a signing key
                button = main.get_by_role("button", name="Export the signed record")   # after its first run
                assert button.is_disabled() is (scenario.name in ("First run", "No right"))
                if scenario.name == "First run":
                    assert main.locator("[data-rec-why=nokey]").inner_text() == "No signing key yet"
                elif scenario.name == "No right":
                    assert main.locator("[data-rec-why=owner]").inner_text() == \
                        "The owner exports it, as people.yml says."
            if tab == "retention":
                assert main.locator("[data-retention-none]").count() == 1   # the default pack keeps every row
            if tab == "standards":
                assert main.locator("[data-not-built]").count() == 0
                assert main.locator("[data-standards-from], [data-standards-none]").count() == 1
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()


def test_record_names_an_agents_account_as_agents_does_and_finds_it_by_that_name(frame, monkeypatch):
    """Record's By said an agent's account by its id (STK-4017): it says the name the stack knows it by (the ledger's
    push), finds it by that name, and keeps the id beside it (`by_id`, the name's title); an account with no name
    anywhere reads by its id, and a person by the header's rule ("Ann", never her email)."""
    from mandately.core.ledger import Row, Transition
    named_team(frame, monkeypatch)
    led = SQLiteLedger(frame.ledger)
    try:
        at = PUSHED_AT + datetime.timedelta(hours=1)
        led.put(Row(id="board:WX-5", kind="request", state="building", opened=at, updated=at))
        for n, actor in enumerate((NAMED_AGENT, BARE_AGENT)):
            led.record(Transition("board:WX-5", at + datetime.timedelta(minutes=n), "building", actor, "agent",
                                  event=f"names:{n}", rule="classes.C.start", reason="It started work on WX-5."))
    finally:
        led.db.close()
    h, _ = sign_in(frame, "tok-bo")
    rows = current(frame, "/api/record", headers=h)[2]["rows"]
    assert [(r["by"], r["by_id"], r["by_kind"]) for r in rows] == [
        (BARE_AGENT, BARE_AGENT, "agent"), ("Builder", NAMED_AGENT, "agent"), ("Ann", OWNER, "person")]
    found = call(frame, "GET", "/api/record?by=person&q=Builder", headers=h)[2]["rows"]
    assert [(r["by"], r["key"]) for r in found] == [("Builder", "WX-5")]



# --- keys.yml and lifecycle.yml's retention edited in place, standards.yml drawn from its file (STK-4073) ---------------
# Each setting's one line from test files, through the stack's own calls (cli/admin.py `Admin`: /api/where and
# /api/setting), the refusals the check names, and the registry: every key of keys.yml and of lifecycle.yml's retention
# block a field here or Files only. Then the edit states framed, a person who is not the owner reading only, and the
# standards rows from a test standards.yml.
RECORD_STANDARDS = """format: 2
rows:
  eu_ai_act:
    - id: Art. 4
      title: AI literacy for staff
      source: microsoft
      rules: gap
      note: Teaching people about AI is the team's own work.
    - id: Art. 12(1)
      title: Automatic event logging
      source: microsoft
      rules: {schedule.yml: [jobs.watch], lifecycle.yml: [change.events, run.events]}
      note: The watch records every board and git event on the ledger.
  soc2:
    - id: CC1.3
      title: Structures, reporting lines, authorities and responsibilities
      source: draft
      to_check: true
      rules: {people.yml: [owner, roles]}
      note: One accountable owner, and each right given by name.
"""


def _rec_team(tmp_path, files: dict[str, str] | None = None) -> admin.Admin:
    from test_reads import record_files
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    for name, text in (record_files(MADE) if files is None else files).items():
        (folder / name).write_text(text)
    return admin.Admin(tmp_path)


def _rec_line(team: admin.Admin, file: str, key: list, value) -> dict:
    w = team.where(file, json.dumps(key))
    return team.setting({"file": file, "key": key, "value": value, "hash": w["hash"]})


def test_every_key_of_keys_yml_and_retention_is_a_field_here_or_named_files_only():
    """keys.yml's every key (a key's row as `keys.[]`, its columns each) and each kind of lifecycle.yml `retention` is a
    field on Record or named Files only, with why; each field opens Record's tab that holds it."""
    keys = {"scan", *(f"keys.[].{c}" for c in core_schema.schema("keys.yml")["properties"]["keys"]["items"]["properties"])}
    kinds = {f"retention.{k}" for k in core_schema.schema("lifecycle.yml")["properties"]["retention"]["properties"]}
    fields = {(f.file, ".".join(f.key)): f.place for s, f in admin.FIELDS if s.name == "record"}
    only = {k for (f, k) in admin.FILES_ONLY if f == "keys.yml"}
    assert keys - {k for f, k in fields if f == "keys.yml"} - only == set() and only <= keys
    assert {k for f, k in fields if f == "lifecycle.yml"} == kinds
    assert {f.file for s, f in admin.FIELDS if s.name != "record" and f.key[0] in ("keys", "scan", "retention")} <= {
        "zones.yml", "connections.yml", "selection.yml", "routing.yml", "playbooks.yml", "sensitive.yml"}   # another file's keys
    assert {p for (f, _), p in fields.items()} == {"area:record:keys", "area:record:retention"}
    assert all(admin.FILES_ONLY[("keys.yml", k)] for k in only)
    assert [k["kind"] for k in record.retention_kinds()] == list(
        core_schema.schema("lifecycle.yml")["properties"]["retention"]["properties"])
    assert {k["kind"]: k["noun"] for k in record.retention_kinds()}["run"] == "agent run"


RECORD_EACH = [  # (file, key, value, the one line it makes)
    ("keys.yml", ["keys", "OPENROUTER_API_KEY"], {"rotated": "{rotated}", "every": 60},
     ["-  OPENROUTER_API_KEY: {{rotated: {rotated}, every: 90}}", "+  OPENROUTER_API_KEY: {{rotated: {rotated}, every: 60}}"]),
    ("keys.yml", ["keys", "OPENROUTER_API_KEY"], {"rotated": "2026-11-18", "every": 90},
     ["-  OPENROUTER_API_KEY: {{rotated: {rotated}, every: 90}}", "+  OPENROUTER_API_KEY: {{rotated: 2026-11-18, every: 90}}"]),
    ("keys.yml", ["keys", "DEPLOY_KEY"], {"due": "2027-03-01"},
     ["-  DEPLOY_KEY: {{due: {later}}}", "+  DEPLOY_KEY: {{due: 2027-03-01}}"]),
    ("keys.yml", ["keys", "STRIPE_SECRET_KEY"], {"held_by": ["outside:product", "runner:worker"]},
     ["-  STRIPE_SECRET_KEY: {{held_by: outside:product}}",
      "+  STRIPE_SECRET_KEY: {{held_by: ['outside:product', 'runner:worker']}}"]),
    ("keys.yml", ["keys", "SENTRY_AUTH_TOKEN"], {"rotated": "2026-11-01", "every": 180},
     ["+  SENTRY_AUTH_TOKEN: {{rotated: 2026-11-01, every: 180}}"]),
    ("keys.yml", ["keys", "MULTICA_TOKEN"], {"held_by": ["stack:mandately"], "rotated": "2026-11-01", "every": 30},
     ["+  MULTICA_TOKEN: {{held_by: ['stack:mandately'], rotated: 2026-11-01, every: 30}}"]),
    ("keys.yml", ["scan"], ["~/.claude/projects"], ["+scan: [~/.claude/projects]"]),
    ("lifecycle.yml", ["retention", "run"], 30, ["-  run: 2", "+  run: 30"]),
    ("lifecycle.yml", ["retention", "box"], 14, ["+  box: 14"]),
    ("lifecycle.yml", ["retention", "ask"], None, ["-  ask: 400"]),
]


@pytest.mark.parametrize("file,key,value,lines", RECORD_EACH, ids=[
    "every", "rotated", "due", "held_by", "new-key", "pack-key", "scan", "run", "new-kind", "kept-forever"])
def test_each_field_of_keys_yml_and_retention_makes_its_one_line(tmp_path, file, key, value, lines):
    rotated, later = (MADE - datetime.timedelta(days=100)).date(), (MADE + datetime.timedelta(days=30)).date()
    value = {k: v.format(rotated=rotated) if isinstance(v, str) else v for k, v in value.items()} \
        if isinstance(value, dict) else value
    r = _rec_line(_rec_team(tmp_path), file, key, value)
    assert (r["ok"], r["problem"]) == (True, None)
    assert r["lines"] == [ln.format(rotated=rotated, later=later) for ln in lines]


@pytest.mark.parametrize("file,key,value,says", [
    ("keys.yml", ["keys", "NEW_DEPLOY_KEY"], {"rotated": "2026-11-10", "due": "2026-11-01"},
     "keys.yml: keys.NEW_DEPLOY_KEY: Due on (1 Nov 2026) is before Last rotated (10 Nov 2026). Pick a later day, or set "
     "Days between rotations instead."),
    ("keys.yml", ["keys", "NEW_DEPLOY_KEY"], {"due": "2027-01-31", "every": 90},
     "keys.yml: keys.NEW_DEPLOY_KEY takes `due`, or `rotated` and `every`, not both"),
    ("keys.yml", ["keys", "NEW_DEPLOY_KEY"], {"rotated": "2026-11-10"},
     "keys.yml: keys.NEW_DEPLOY_KEY needs `rotated` and `every`, or `due`, or `held_by` alone"),
    ("lifecycle.yml", ["retention", "run"], 0, "lifecycle.yml: retention.run is a whole number of days above 0"),
], ids=["due-before-rotated", "due-and-every", "rotated-alone", "below-a-day"])
def test_the_check_refuses_a_record_change_it_names(tmp_path, file, key, value, says):
    r = _rec_line(_rec_team(tmp_path), file, key, value)
    assert (r["ok"], r["problem"]) == (False, says)


def test_record_reads_every_setting_it_draws_in_one_call(tmp_path):
    team = _rec_team(tmp_path)
    pol = policy.load(team.folder)
    got = record.settings(team, team.folder, pol)
    keys = [json.loads(k) for k in got]
    assert ["keys.yml", "keys", "OPENROUTER_API_KEY"] in keys and ["keys.yml", "keys", "GITHUB_TOKEN"] in keys
    assert ["keys.yml", "scan"] in keys and ["lifecycle.yml", "retention", "run"] in keys
    assert len([k for k in keys if k[0] == "lifecycle.yml"]) == len(record.retention_kinds())
    assert all(w["file"] == k[0] and w["key"] == k[1:] for w, k in zip(got.values(), keys))
    assert got[page.key_of("lifecycle.yml", ["retention", "run"])]["value"] == 2
    assert record.settings(team, team.folder, pol) is got                   # kept while the files say the same
    (team.folder / "keys.yml").write_text("keys: {A_KEY: {due: 2027-01-01}}\n")
    assert page.key_of("keys.yml", ["keys", "A_KEY"]) in record.settings(team, team.folder, policy.load(team.folder))


def test_standards_draws_the_files_rows_with_the_pack_each_is_read_from(tmp_path):
    """standards.yml as core.standards `load` reads it: each obligation with its rules file and keys or its gap, read
    from the team's file; a mistake its schema or the loader refuses, in words (STK-4216)."""
    team = _rec_team(tmp_path, {"standards.yml": RECORD_STANDARDS})
    s = record.standards(team.folder)
    assert (s["has"], s["problem"], s["from"]) == (True, None, "standards.yml")
    assert [(r["name"], r["id"], r["gap"], r["to_check"], r["pack"]) for r in s["rows"]] == [
        ("EU AI Act", "Art. 4", True, False, "team"), ("EU AI Act", "Art. 12(1)", False, False, "team"),
        ("SOC 2", "CC1.3", False, True, "team")]
    assert s["rows"][1]["met_by"] == [{"file": "schedule.yml", "keys": ["jobs.watch"]},
                                      {"file": "lifecycle.yml", "keys": ["change.events", "run.events"]}]
    assert s["rows"][2]["rule"] == {"file": "standards.yml", "key": "rows.soc2"}
    (team.folder / "standards.yml").write_text("rows: [Art. 4]\n")
    assert record.standards(team.folder)["problem"] == "standards.yml: `rows` maps each standard to its list of obligations"
    (team.folder / "standards.yml").write_text("rows: {soc2: [{id: CC1.3, title: Structures, source: draft, rules: gap}]}\n")
    assert record.standards(team.folder) == {"has": True, "rows": [], "problem": "standards.yml: rows.soc2[0]: missing "
                                             "`note`", "from": "standards.yml"}
    (team.folder / "standards.yml").write_text("over: default\nrows: {soc2: [{id: CC9.9, title: Made up, source: draft, "
                                               "rules: gap, note: How}]}\n")
    assert record.standards(team.folder)["problem"] in (
        "standards.yml: soc2 CC9.9 is not a row of the default pack's mapping. A file written over a pack holds only "
        "rows that take the place of its rows",       # where the default pack's mapping is (it is private, STK-3020)
        "standards.yml: `over` names default, a pack with no standards.yml in this install. Name a pack that has one, "
        "or leave `over` out and list every row")
    (team.folder / "standards.yml").write_text("rows: {eu_ai_act: [\n")
    assert record.standards(team.folder)["problem"].startswith("standards.yml: not valid YAML (")


def test_standards_says_none_where_a_published_install_has_no_packs_mapping(tmp_path, monkeypatch):
    from mandately.core import standards as core_standards
    monkeypatch.setattr(core_standards, "PACKS", tmp_path / "packs")
    assert record.standards(tmp_path) == {"has": False, "rows": [], "problem": None, "from": None}


def test_standards_reads_a_starter_packs_rows_over_the_default_packs(tmp_path):
    """The private packs' mappings (.publish-exclude): absent from a published copy, where this skips."""
    from conftest import private
    pack = private(policy.DEFAULT_PACK.parent / "team" / "standards.yml")
    team = _rec_team(tmp_path, {"standards.yml": pack.read_text()})
    s = record.standards(team.folder)
    own = [r for r in s["rows"] if r["pack"] == "team"]
    assert [(r["standard"], r["id"]) for r in own] == [("iso_42001", "A.6.2.5"), ("soc2", "CC1.3")]
    assert {r["pack"] for r in s["rows"]} == {"team", "default"} and len(s["rows"]) > 100
    (team.folder / "standards.yml").unlink()                    # none of the team's: the default pack's own rows
    s = record.standards(team.folder)
    assert s["from"] == "packs/default/standards.yml" and {r["pack"] for r in s["rows"]} == {"default"}


# What the check finds on today's editor of keys.yml, at main before this change too (its json-editor table of keys is
# 1000 px wide in its 922 px box at 1280 px): Settings > Files' own, keys.yml's page since today's page went (STK-4288).
PARITY_FOUND = 'table.je-table "NAME LAST ROTATED DAYS BETWEEN ROTATIONS" is '


@pytest.mark.parametrize("width,scheme", [(w, c) for w in WIDTHS for c in SCHEMES], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_record_frames_its_edit_states(tmp_path, monkeypatch, multica, made_weeks, browser, width, scheme):  # noqa: F811
    """The owner's edit states at 400 and 1280 px, light and dark: a key's Change open with a new number of days, its one
    line and Open as a pull request; a new key due before it was last rotated, refused in words; a kind's days with what
    they remove; standards.yml's rows from a test file. Then the same keys in their file's own page, keys.yml in
    Settings > Files, framed beside them."""
    srv = _record_server(tmp_path, monkeypatch, multica, made_weeks, "Owner", files={"standards.yml": RECORD_STANDARDS})
    frames = _Frames(srv, browser, width, scheme, _shots(tmp_path))
    p, main = frames.page, frames.page.locator("[data-main]")
    try:
        frames.show("area:record:keys")
        main.locator("[data-opens='keys.yml keys.OPENROUTER_API_KEY']").click()
        key = main.locator("[data-rec-open='keys.yml keys.OPENROUTER_API_KEY'] [data-setting='keys.yml keys.OPENROUTER_API_KEY']")
        key.locator("[data-setting-layers]").wait_for()
        assert key.locator(".setting-c > .hint").all_text_contents() == ["Last rotated", "Days between rotations",
                                                                         "Due on", "Held by"]
        key.locator("input[type=number]").fill("60")
        key.locator("[data-setting-open]").wait_for()
        assert key.locator("[data-setting-says]").inner_text() == "Days between rotations: 60, was 90."
        assert key.locator(".diff").inner_text().count("every: 60") == 1
        frames.save("area-record-keys-edit")
        assert frames.check("area:record:keys") == []
        # a new key, due before the day it was last rotated: the check refuses it in words
        main.locator("[data-rec-add=key]").click()
        name = main.locator("#rec-new-key")
        name.fill("NEW_DEPLOY_KEYS_2026")             # 20 characters: the whole name in view, its buttons under it
        cut = name.evaluate("e => [e.scrollWidth, e.clientWidth]")    # (STK-4217's look: "NEW_DE" at 400 px)
        assert cut[0] <= cut[1], cut
        below = main.locator("[data-rec-name]").bounding_box()["y"] - (lambda b: b["y"] + b["height"])(name.bounding_box())
        assert below >= 0, below
        main.locator("[data-rec-name]").click()
        new = main.locator("[data-rec-new=key] [data-setting='keys.yml keys.NEW_DEPLOY_KEYS_2026']")
        new.locator("[data-setting-layers]").wait_for()
        new.locator("input[type=date]").nth(0).fill("2026-11-10")
        new.locator("input[type=date]").nth(1).fill("2026-11-01")
        new.locator("[data-setting-problem]").wait_for()
        # in the fields' own words and the page's days; its own setting names the key already (shell.js settingOwnProblem)
        assert new.locator("[data-setting-problem]").inner_text() == (
            "The check refuses it: Due on (1 Nov 2026) is before Last rotated (10 Nov 2026). Pick a later day, or set "
            "Days between rotations instead.")
        assert new.locator("[data-setting-open]").is_disabled()
        frames.save("area-record-keys-refused")
        # a kind's days: what they remove, in words
        frames.show("area:record:retention")
        assert main.locator("tr[data-kind-row]").count() == 0                       # each kind's table folds at rest
        main.get_by_role("button", name="Each kind in full").click()
        assert main.locator("tr[data-kind-row]").count() >= 2
        main.get_by_role("button", name="Days each kind is kept").click()           # a setting a kind, folded at rest
        run = main.locator("[data-retention-field=run]")
        assert run.locator("[data-removes]").inner_text() == (
            "Closed agent run rows go 2 days after they close, each with its transitions. The chain records each removal.")
        assert main.locator("[data-retention-field=box] [data-removes]").inner_text() == "Closed test box rows are kept forever."
        run.locator("[data-opens]").click()
        days = run.locator("[data-setting='lifecycle.yml retention.run']")
        days.locator("[data-setting-layers]").wait_for()
        days.locator("input").fill("30")
        days.locator("[data-setting-open]").wait_for()
        assert days.locator("[data-setting-says]").inner_text() == (
            "Closed agent run rows go 30 days after they close, each with its transitions. The chain records each removal.")
        frames.save("area-record-retention-edit")
        assert frames.check("area:record:retention") == []
        # standards.yml's rows, read from the team's file through its loader (core.standards)
        frames.show("area:record:standards")
        # one standard at a time: a tile each with its counts picks it (`?standard=`), the first at the plain address
        tiles = main.get_by_role("tablist", name="Standards").get_by_role("tab")
        assert [(t.get_attribute("data-standard-tile"), t.inner_text()) for t in tiles.all()] == [
            ("eu_ai_act", "EU AI Act\n2 obligations · 1 supported · 1 gap"),
            ("soc2", "SOC 2\n1 obligation · 1 supported · 0 gaps · 1 to check")]
        assert tiles.first.get_attribute("aria-selected") == "true" and main.locator("[data-standard]").count() == 1
        assert main.locator("tr[data-standard-row]").count() == 2
        assert main.locator("[data-standard=eu_ai_act] [data-gap]").count() == 1
        main.locator("[data-standard-tile=soc2]").click()
        main.locator("[data-standard=soc2]").wait_for()
        assert "standard=soc2" in frames.page.url and main.locator("tr[data-standard-row]").count() == 1
        assert main.locator("[data-standard-row='soc2 CC1.3'] [data-to-check]").count() == 1
        assert main.locator("[data-standard-row='soc2 CC1.3'] [data-rule]").get_attribute("data-rule") == "standards.yml rows.soc2"
        assert main.locator("[data-standards-from]").get_attribute("data-standards-from") == "standards.yml"
        assert main.locator("[data-not-built]").count() == 0
        frames.save("area-record-standards-file")
        assert frames.check("area:record:standards") == []
        # parity: today's editor of the same keys, keys.yml's form in Settings > Files, on the same files
        frames.show("file:keys.yml")
        frames.save("file-keys-yml-today")
        assert [f for f in frames.check("file:keys.yml") if not f.startswith(PARITY_FOUND)] == []
    finally:
        p.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize("record_srv", ["Not the owner"], indirect=True)
def test_record_reads_only_for_a_person_who_is_not_the_owner(record_srv, browser):
    """Bo holds release, go and ship but is not the owner: each Change, Add a key and the leak scan's paths are drawn read
    only, and the tab says why once, naming people.yml."""
    frames = _Frames(record_srv, browser, 400, "light", [])
    p, main = frames.page, frames.page.locator("[data-main]")
    try:
        for tab in ("keys", "retention"):
            frames.show(f"area:record:{tab}")
            assert main.locator("[data-rec-owner-only]").inner_text() == (
                "The owner changes keys and retention, as people.yml says. Here they read only.")
            if tab == "retention":                                               # a setting a kind, folded at rest
                main.get_by_role("button", name="Days each kind is kept").click()
            changes = main.locator("[data-opens]")
            assert changes.count() > 0 and all(changes.nth(i).is_disabled() for i in range(changes.count()))
            assert main.locator("[data-setting]").count() == 0
            assert frames.check(f"area:record:{tab}") == []
        frames.show("area:record:keys")
        assert main.locator("[data-rec-add=key]").is_disabled()
        assert main.locator("[data-scan-paths]").inner_text() == (
            "None yet: mand leaks reads nothing until keys.yml names a path.")
    finally:
        p.close()


# --- what the commands did, done or read on Record (STK-4500) ----------------------------------------------------------
# Add a record writes the rows `mand training` writes, as the person; the chain's check and the last leak check are read
# as the watch and `mand leaks` kept them, in each state; Remove now and Scan now are Run now on the schedule's job; a
# rules change that holds a credential's shape is refused; Keys reads as `mand ledger --kind rotation` and Standards as
# its file; and the export holds `mand export`'s four files and the AGT form.
def _ledger_of(srv) -> SQLiteLedger:
    return SQLiteLedger(srv.ledger)


def _literacy(led) -> tuple[list, list]:
    rows = sorted((r.id, r.state, r.opened, r.closed, r.outcome, json.dumps(r.data, sort_keys=True))
                  for r in led.rows(kind="literacy"))
    ids = {r[0] for r in rows}
    moves = sorted((t.row_id, t.at, t.from_state, t.to_state, t.rule, t.reason, t.event, t.actor, t.actor_type)
                   for t in led.transitions() if t.row_id in ids)
    return rows, moves


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_add_a_record_writes_the_rows_mand_training_writes_as_the_person_and_shows_at_once(record_srv, tmp_path,
                                                                                         capsys):
    """Ann adds Bo's renewal on the page; `mand training` records the same on a copy of the ledger as it was. The
    literacy rows and their transitions are the same but for who recorded them: Ann, a person, on the page; Mandately
    on the command line. Bo's old record is closed as replaced on both, and the page says what the command says. The
    screen asked after it shows the record at once."""
    on, until = (MADE - datetime.timedelta(days=2)).date(), (MADE + datetime.timedelta(days=360)).date()
    state = tmp_path / "cli-state"
    state.mkdir()
    shutil.copy(record_srv.ledger, state / "ledger.db")
    before = _record(record_srv)["training"]["records"]
    assert [(r["id"], r["state"]) for r in before] == [("ann@wexby.test", "current"), ("bo@wexby.test", "due")]
    h = sign_in(record_srv, "tok-ann")[0]
    status, _, got = call(record_srv, "POST", "/api/record/training", {
        "person": "bo@wexby.test", "topic": "AI  literacy", "evidence": "cert-9", "on": on.isoformat(),
        "valid_until": until.isoformat()}, headers=h)
    assert status == 200, got
    assert cli.main(["-C", str(record_srv.rules.parent), "training", "bo@wexby.test", "AI literacy", "--evidence",
                     "cert-9", "--on", on.isoformat(), "--valid-until", until.isoformat(), "--unmerged", "--state",
                     str(state)]) == 0
    said = capsys.readouterr().out.strip().splitlines()
    assert got["says"] == " ".join(said) and said[-1].startswith("It replaces the record of ")
    page_led, cli_led = _ledger_of(record_srv), SQLiteLedger(state / "ledger.db")
    try:
        (page_rows, page_moves), (cli_rows, cli_moves) = _literacy(page_led), _literacy(cli_led)
    finally:
        page_led.db.close()
        cli_led.db.close()
    assert page_rows == cli_rows and len(page_rows) == 3
    new = [m for m in page_moves if m[-2] != "mandately"]
    assert {(m[4], m[7], m[8]) for m in new} == {("literacy.recorded", "ann@wexby.test", "person"),
                                                  ("literacy.replaced", "ann@wexby.test", "person")}
    assert [m[:7] for m in page_moves] == [m[:7] for m in cli_moves]     # the same moves, Ann's on the page
    assert {(m[7], m[8]) for m in cli_moves} == {("mandately", "bot")}
    after = {r["id"]: r for r in _record(record_srv)["training"]["records"]}    # as stored: Ann's record read on top
    assert after["bo@wexby.test"]["state"] == "current"
    assert after["bo@wexby.test"]["valid_until"].startswith(until.isoformat())


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_add_a_record_is_refused_in_words_and_keeps_nothing(record_srv):
    """A person without `release` is refused naming who may; a missing topic or proof, a valid-until day on or before
    the day it was done, a day that is no day and a credential's shape are refused in words; nothing is written."""
    led = _ledger_of(record_srv)
    try:
        first = _literacy(led)
    finally:
        led.db.close()
    good = {"person": "cara@wexby.test", "topic": "AI literacy", "evidence": "cert-3"}
    cara = sign_in(record_srv, "tok-cara")[0]
    status, _, r = call(record_srv, "POST", "/api/record/training", good, headers=cara)
    assert status == 403 and r["error"].startswith("Recording training needs `release` in people.yml, and you hold "
                                                   "none, so nothing was recorded.") and OWNER in r["error"]
    ann = sign_in(record_srv, "tok-ann")[0]
    for body, says in (({**good, "topic": " "}, "Name the person and the topic."),
                       ({**good, "evidence": ""}, "Say where the proof is: a certificate's number or a document's path."),
                       ({**good, "on": "2026-11-20", "valid_until": "2026-11-20"},
                        "Valid until is on or before the day the training was done. Give a later day."),
                       ({**good, "on": "the 3rd"}, "Done on is not a day. Pick one, like 2026-11-16."),
                       ({**good, "evidence": "ghp_" + "a1B2" * 9},
                        "Nothing was recorded: it holds what looks like a credential (github-token). Name where the "
                        "proof is, never a secret.")):
        status, _, r = call(record_srv, "POST", "/api/record/training", body, headers=ann)
        assert (status, r["error"]) == (400, says), body
    led = _ledger_of(record_srv)
    try:
        assert _literacy(led) == first
    finally:
        led.db.close()


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_the_chain_check_and_the_last_leak_check_read_as_kept_in_each_state(record_srv):
    """The chain's check is the watch's last pass's (core.passes `pass:last`), read in the request: it holds over the
    made week, then a kept break reads with its seq and why; the leak check is none, then `mand leaks`'s mark with its
    findings by kind and place, then a clean one. What the watch redacted and the erasure records come from the
    ledger's transitions, read again after a pass."""
    from mandately.core import passes
    from mandately.core import reads as core_reads
    from mandately.evidence import leaks
    from test_signin import current as read_now
    led = _ledger_of(record_srv)
    try:
        kept = passes.last(led)                         # the made week's last pass, as the watch kept it
    finally:
        led.db.close()
    assert _record(record_srv)["checked"] == {"chain": None, "leaks": None}     # read tables made again: none kept
    led = _ledger_of(record_srv)
    try:
        core_reads.set_aside(led, passes.LAST, kept, MADE)          # the watch's next pass keeps its record again
    finally:
        led.db.close()
    d = _record(record_srv)
    led = _ledger_of(record_srv)
    try:
        assert d["checked"]["chain"] == {**{k: kept["chain"].get(k) for k in ("holds", "since", "upto", "checked",
                                                                              "erased", "broke", "why")},
                                         "at": kept["at"]}
        assert d["checked"]["chain"]["holds"] and d["checked"]["leaks"] is None
        assert d["redacted"] == {"total": 0, "by": []} and d["erasures"]["total"] == 0
        broke = {**kept, "chain": {**kept["chain"], "holds": False, "broke": 12,
                                   "why": "the chain breaks at seq 12: the entry, or the one before it, changed after "
                                          "it was recorded"}}
        core_reads.set_aside(led, passes.LAST, broke, MADE)
        found = [leaks.Leak("github-token", "/var/agents/run-1.log", 7, ""),
                 leaks.Leak("stripe-key", "/var/agents/t.jsonl", 3, "message.content")]
        led.set_mark(leaks.SCAN, json.dumps(leaks.kept(found, {"a": {}, "b": {}, "c": {}}, MADE)))
        led.record(_redacted("board:WX-3", MADE))
        row = next(r for r in led.rows(kind="literacy") if r.id.startswith("literacy:bo@"))
        seqs = led.erase(row.id, _erasure(row.id, MADE))
    finally:
        led.db.close()
    d = _record(record_srv)
    assert (d["checked"]["chain"]["holds"], d["checked"]["chain"]["broke"]) == (False, 12)
    assert d["checked"]["leaks"] == {"at": MADE.isoformat(), "files": 3, "again": False, "count": 2, "found": [
        ["github-token", "/var/agents/run-1.log", 7, ""], ["stripe-key", "/var/agents/t.jsonl", 3, "message.content"]]}
    d = read_now(record_srv, "/api/record", sign_in(record_srv, "tok-ann")[0])[2]
    assert d["redacted"] == {"total": 1, "by": [["github-token", "data.text", 1]]}
    assert d["erasures"]["total"] == 1 and d["erasures"]["rows"][0]["entries"] == len(seqs) > 0
    assert d["erasures"]["rows"][0]["rule"] == {"file": "lifecycle.yml", "key": "retention.literacy"}
    led = _ledger_of(record_srv)
    try:
        led.set_mark(leaks.SCAN, json.dumps(leaks.kept([], {"a": {}}, MADE, again=True)))
    finally:
        led.db.close()
    assert _record(record_srv)["checked"]["leaks"]["count"] == 0


def _redacted(rid: str, at):
    from mandately.core.ledger import Transition
    return Transition(rid, at, "open", "mandately", "bot", rule="evidence.redacted", verdict="record",
                      data={"kind": "github-token", "field": "data.text"}, event=f"{rid}#redacted")


def _erasure(rid: str, at):
    from mandately.core.ledger import Transition
    from mandately.evidence import chain
    return Transition(rid, at, chain.ERASED, "mandately", "bot", rule="retention.literacy@0123abcd", verdict="record")


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_remove_now_and_scan_now_ask_the_schedules_job_once(record_srv, monkeypatch):
    """Remove now and Scan now are Run now on the job that runs `mand retention --apply` and `mand leaks`: refused in
    words while no scheduler keeps running to take it, then kept once as the person for the next beat, shown on Record
    with who asked; a second ask and a person without `release` are refused. A schedule with no such job draws none,
    and a job that runs `mand retention` alone, the preview, gives no Remove now while it still dates tonight's
    removals."""
    from mandately.core import queue as core_queue
    from mandately.core import schedule as core_schedule
    jobs = _record(record_srv)["jobs"]
    assert {v: (j["name"], j["asked"], j["rule"]) for v, j in jobs.items()} == {
        "retention": ("retention", None, {"file": "schedule.yml", "key": "jobs.retention"}),
        "leaks": ("leaks", None, {"file": "schedule.yml", "key": "jobs.leaks"})}
    ann, cara = sign_in(record_srv, "tok-ann")[0], sign_in(record_srv, "tok-cara")[0]
    status, _, r = call(record_srv, "POST", "/api/jobs/retention/run", {}, headers=ann)
    assert status == 409 and r["error"].startswith("No scheduler keeps running here to take it")
    led = _ledger_of(record_srv)
    try:
        core_queue.hold(led, "queue", core_schedule.load(record_srv.rules), MADE)
    finally:
        led.db.close()
    for job in ("retention", "leaks"):
        status, _, r = call(record_srv, "POST", f"/api/jobs/{job}/run", {}, headers=ann)
        assert status == 200 and r["job"] == job, r
    jobs = _record(record_srv)["jobs"]
    assert {v: j["asked"]["by"] for v, j in jobs.items()} == {"retention": "Ann Smith", "leaks": "Ann Smith"}
    status, _, r = call(record_srv, "POST", "/api/jobs/leaks/run", {}, headers=ann)
    assert status == 409 and "It runs once, on the scheduler's next beat." in r["error"]
    status, _, r = call(record_srv, "POST", "/api/jobs/retention/run", {}, headers=cara)
    assert status == 403 and r["error"].startswith("Running a job now needs `release` in people.yml")
    monkeypatch.setattr(record, "_jobs", lambda folder: core_schedule.Jobs())
    assert _record(record_srv)["jobs"] == {"retention": None, "leaks": None}
    preview = core_schedule.Job("retention", "day", at="03:00", run="mand retention")      # lists, removes nothing
    monkeypatch.setattr(record, "_jobs", lambda folder: core_schedule.Jobs([preview]))
    d = _record(record_srv)
    assert d["jobs"]["retention"] is None                    # no Remove now on a preview: the terminal's line instead
    assert d["retention"]["job"] == "retention"              # its time still dates tonight's removals


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_keys_read_as_mand_ledger_kind_rotation_says(record_srv, capsys):
    """Each key the watch keeps a `rotation` row for reads on Keys in the state and with the due day `mand ledger
    --kind rotation` gives for its row (2.84)."""
    d = _record(record_srv)
    assert cli.main(["-C", str(record_srv.rules.parent), "ledger", "--kind", "rotation", "--json", "--unmerged",
                     "--state", str(Path(record_srv.ledger).parent)]) == 0
    rows = {str(r["data"].get("name") or r["id"].removeprefix("rotation:")): r
            for r in json.loads(capsys.readouterr().out)}
    kept = {k["name"]: k for k in d["keys"]["keys"] if k["kept"]}
    assert set(kept) == {n for n, r in rows.items() if r["closed"] is None or r["state"] == "retired"}
    assert {n: k["state"] for n, k in kept.items()} == {n: rows[n]["state"] for n in kept}
    assert {n: k["due"] for n, k in kept.items() if k["state"] != "retired"} == {
        n: rows[n]["data"].get("due") for n in kept if rows[n]["state"] != "retired"}


def test_standards_reads_each_row_as_its_file_writes_it(tmp_path):
    """Standards draws each obligation of the team's standards.yml as the file writes it: its id, title, the rules
    files and keys or its gap, and whether it is to check (2.102)."""
    import yaml
    team = _rec_team(tmp_path, {"standards.yml": RECORD_STANDARDS})
    drawn = [(r["standard"], r["id"], r["title"], r["gap"], r["to_check"],
              {m["file"]: m["keys"] for m in r["met_by"]}) for r in record.standards(team.folder)["rows"]]
    written = [(std, o["id"], o["title"], o["rules"] == "gap", bool(o.get("to_check")),
                {} if o["rules"] == "gap" else o["rules"])
               for std, rows in yaml.safe_load(RECORD_STANDARDS)["rows"].items() for o in rows]
    assert drawn == written


@pytest.mark.parametrize("file,text", [
    ("connections.yml", "# the board's old token: ghp_" + "a1B2" * 9 + "\n"),
    ("people.yml", "# the team's channel: https://hooks.slack.com/services/T000/B000/XXXXXXXX\n"),
], ids=["a-token", "a-webhook"])
def test_a_rules_change_that_holds_a_credentials_shape_is_refused_naming_its_kind(tmp_path, file, text):
    """The page's check refuses a rules change that holds a credential's shape (evidence.redact `SHAPES`), naming its
    kind and never its value, as the watch removes one before recording (2.83); the same file without it passes."""
    team = _rec_team(tmp_path, {**_record_files(), "connections.yml": "board:\n  kind: multica\n  workspace: wexby\n"})
    hook = "https://hooks.slack.com/services/T000/B000/XXXXXXXX"
    text = (team.folder / file).read_text() + text
    problem = team.check({"path": file, "text": text})["problem"]
    kind = "github-token" if "ghp_" in text else "slack-webhook"
    assert problem == (f"{file} holds what looks like a credential ({kind}). Name a secret by the setting that holds "
                       "it, in keys.yml, never write its value.")
    assert "a1B2" not in problem and hook not in problem
    clean = team.check({"path": "people.yml", "text": (team.folder / "people.yml").read_text()})
    assert clean["problem"] is None


def _record_files() -> dict[str, str]:
    from test_reads import record_files
    return record_files(MADE)


def test_the_export_holds_the_four_files_mand_export_writes_and_the_agt_form(tmp_path, monkeypatch, multica,  # noqa: F811
                                                                             made_weeks, capsys):
    """The page's export and `mand export` over the same ledger hold the same 4 files, the same rows and transitions
    and the same chain in the Microsoft Agent Governance Toolkit's form, which `agt_verify` checks (2.85). Without
    ssh-keygen it skips, and fails in CI."""
    import io
    import zipfile
    from mandately.evidence import export
    from test_reads import RECORD_SIGNER
    from test_retention_export import keypair, need_ssh_keygen
    need_ssh_keygen()
    key, _ = keypair(tmp_path / "keys", RECORD_SIGNER)
    srv = _record_server(tmp_path, monkeypatch, multica, made_weeks, "Owner", key=key)
    try:
        state = tmp_path / "cli-state"
        state.mkdir()
        shutil.copy(srv.ledger, state / "ledger.db")
        assert cli.main(["-C", str(srv.rules.parent), "export", str(tmp_path / "by-command"), "--key", str(key),
                         "--signer", RECORD_SIGNER, "--unmerged", "--state", str(state)]) == 0
        capsys.readouterr()
        status, _, body = call(srv, "POST", "/api/record", {}, headers=sign_in(srv, "tok-ann")[0])
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            z.extractall(tmp_path / "by-page")
            (page,) = {Path(n).parts[0] for n in z.namelist()}
        page, mine = tmp_path / "by-page" / page, tmp_path / "by-command"
        assert sorted(p.name for p in page.iterdir()) == sorted(p.name for p in mine.iterdir()) == [
            "agt-audit.json", "ledger.json", "manifest.json", "manifest.json.sig"]
        for folder in (page, mine):
            assert export.agt_verify(json.loads((folder / "agt-audit.json").read_text())) == []
        a, b = (json.loads((f / "manifest.json").read_text()) for f in (page, mine))
        assert (a["rows"], a["transitions"], a["signer"]) == (b["rows"], b["transitions"], b["signer"])
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize("record_srv", ["Owner"], indirect=True)
def test_record_draws_the_checks_and_does_scan_now_remove_now_and_add_a_record(record_srv, browser, tmp_path):
    """The owner's Record with the made week's last pass kept again and a leak check with a finding, framed at 400 px
    dark and 1280 px light: the chain's check holds on Ledger, the finding by kind and place on Keys, Remove now on
    Retention and Add a record on Training, each with its rule. At 1280 px: Scan now asks the leak check once and draws
    who asked; Add a record writes Bo's renewal, which shows at once. The frames are `area-record-<part>-owner-...png`."""
    from mandately.core import passes
    from mandately.core import queue as core_queue
    from mandately.core import reads as core_reads
    from mandately.core import schedule as core_schedule
    from mandately.evidence import leaks
    from stack_page import word_said
    led = _ledger_of(record_srv)
    try:
        kept = passes.last(led)
    finally:
        led.db.close()
    _record(record_srv)                                 # the page's first read makes its read tables again
    led = _ledger_of(record_srv)
    try:
        core_reads.set_aside(led, passes.LAST, kept, MADE)
        led.set_mark(leaks.SCAN, json.dumps(leaks.kept([leaks.Leak("github-token", "/var/agents/run-1.log", 7, "")],
                                                       {"a": {}, "b": {}}, MADE)))
        core_queue.hold(led, "queue", core_schedule.load(record_srv.rules), MADE)
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width, scheme in ((400, "dark"), (1280, "light")):
        frames = _Frames(record_srv, browser, width, scheme, into)
        p, main = frames.page, frames.page.locator("[data-main]")
        try:
            frames.show("area:record")
            assert main.locator("[data-check-holds]").inner_text() == "The chain holds"
            assert main.locator("[data-chain-check] [data-rule='core/passes.py recorded_in']").count() == 1
            assert main.locator("[data-redacted-none]").count() == 1
            wrong[f"ledger-{width}"] = frames.check("area:record")
            frames.save("area-record-check")
            frames.show("area:record:export")
            assert main.locator("[data-rec-verify]").inner_text().replace("`", "") == (
                "Check it with mand verify on the auditor's machine: an export is checked where the stack is not, "
                "against your published key.")
            frames.show("area:record:retention")
            assert main.locator("[data-run-job=retention] [data-word='run now'] button").inner_text() == "Remove now"
            wrong[f"retention-{width}"] = frames.check("area:record:retention")
            frames.save("area-record-remove-now")
            frames.show("area:record:keys")
            scan = main.locator("[data-last-scan]")
            assert scan.locator("tr[data-finding=github-token]").inner_text().split("\t")[:3] == [
                "github-token", "/var/agents/run-1.log", "7"]
            if width == 1280:
                word = scan.locator("[data-run-job=leaks] [data-word='run now']")
                word.get_by_role("button", name="Scan now").click()
                word.locator(".confirm .btn.primary").click()
                said = word_said(p, word, toast=False)
                assert said.startswith("You said run now on Leak check at ") and said.endswith(
                    "The scheduler runs it on its next beat.")
                scan.locator("[data-run-asked]").wait_for()
                assert scan.locator("[data-run-asked]").inner_text().startswith("Ann Smith asked it at ")
            wrong[f"keys-{width}"] = frames.check("area:record:keys")
            frames.save("area-record-scan")
            frames.show("area:record:training")
            add = main.locator("[data-add-training]")
            if width == 1280:
                add.locator("[data-train=person]").fill("bo@wexby.test")
                add.locator("[data-train=topic]").fill("AI literacy")
                add.locator("[data-train=evidence]").fill("cert-9")
                add.locator("[data-train=until]").fill((MADE + datetime.timedelta(days=360)).date().isoformat())
                add.get_by_role("button", name="Add the record").click()
                add.locator(".confirm .btn.primary").click()
                add.locator("[data-training-said]").wait_for()
                assert add.locator("[data-training-said]").inner_text().startswith(
                    "Recorded bo@wexby.test's training on AI literacy, done ")
                main.locator("[data-training-row='bo@wexby.test'][data-state=current]").wait_for()
            wrong[f"training-{width}"] = frames.check("area:record:training")
            frames.save("area-record-add-training")
        finally:
            p.close()
    assert {k: v for k, v in wrong.items() if v} == {}
