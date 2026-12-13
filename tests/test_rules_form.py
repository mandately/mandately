"""The page edits every rule the engine runs (STK-3325): each rule kind is a field of the form its file's schema draws,
one change writes only that key with the file's comment-keeping edits (cli/yamledit.py), and before it saves the person
reads what it changes in words and the lines it makes. A key the file lacks is added from its box in the form, and one it
holds goes when its box is unticked; a rules file no pack holds starts from its form. ship.yml's whole file opening
unchanged is tests/test_ship_schema.py's."""
from __future__ import annotations

import difflib
import re

import pytest
import yaml

from mandately.core import policy
from stack_page import _own_token, form_at, open_view
from test_admin import repo, server  # noqa: F401

RUN_WAKES = ("  wakes:\n    failed: {when: [run_ended, state is failed, not paused, not usage_stopped, not control_cancelled, "
             "not on_hold, not run_going], then: wake Conductor, why: a failed run, within_h: 24}   # a failed run "
             "wakes the Conductor\n")      # rules format 5: a row as the step to 5 (core.old_rules `to_5`) writes one
CHANGES = "  changes: in_progress       # a review that asks for changes sends work back here\n"
HOSTS = """\
# How host-session work is marked.
hosts:
  metadata: {host_session: ["true", "yes"]}   # its marks
  note: '(?i)^taken by a host session'          # the note that takes it
"""
LEARNINGS = "learnings:\n  metadata: learnings          # the comments a close resolves\n"
KEYS = """\
keys:
  reads:
    - {files: ["*.py"], read: 'getenv\\("(?P<name>[A-Z_]+)"'}   # where a name is read
"""


def _with(folder, name: str, edit) -> str:
    path = folder / name
    text = edit(path.read_text())
    path.write_text(text)
    policy.load(folder)                 # the rules read before the page opens them
    return text


def _lines(before: str, after: str) -> tuple[list[str], list[str]]:
    diff = [d for d in difflib.ndiff(before.splitlines(), after.splitlines()) if d[:1] in "+-"]
    return [d[2:] for d in diff if d[0] == "-"], [d[2:] for d in diff if d[0] == "+"]


@pytest.fixture
def form(server, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def open_(name: str, tab: str | None = None):
        page.goto("about:blank")                 # a new load: the file read afresh
        open_view(page, server.url, f"file:{name}", token=_own_token(server.url))      # its page in the app (STK-4287)
        page.wait_for_selector(".form [data-schemapath]")
        if tab:
            page.get_by_role("tab", name=tab).click()
        page.wait_for_timeout(250)
        assert page.locator(".changes").count() == 0, name       # opening it makes no change: no bar of changes
        return page

    def save(name: str, box, value: str) -> list[str]:
        if not box.count():                      # a key of lifecycle.yml's More settings: that fold opened first
            page.locator("[data-more-settings] .adv-h[aria-expanded='false']").first.click()
            box.wait_for(state="attached")
        form_at(box.locator("xpath=ancestor::*[contains(@class, 'kit-form')][1]"), box.get_attribute("name"))   # in its
        box.wait_for()                           # own form, its key opened and its entry's tab chosen, as a person would
        box.fill(value)
        box.dispatch_event("change")
        page.get_by_role("button", name="Review and save").click()
        page.wait_for_selector(".changes .diff")
        words = [w.replace("`", "") for w in page.locator("[data-edit-words] li").all_inner_texts()]
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(f".status.ok:has-text('Saved .mandately/{name}')")
        return words

    yield open_, save, page
    page.close()
    assert errors == []


def test_who_a_runs_end_wakes_saves_one_field_as_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "lifecycle.yml", lambda t: t.replace("  events:\n    run.started", RUN_WAKES +
                                                                "  events:\n    run.started", 1))
    open_, save, page = form
    page = open_("lifecycle.yml", "The run")
    box = page.locator("[data-kind-settings='run'] [name='root[wakes][0][then]']")
    assert box.input_value() == "wake Conductor"
    words = save("lifecycle.yml", box, "wake Reviewer")
    after = (folder / "lifecycle.yml").read_text()
    gone, came = _lines(before, after)
    assert len(gone) == len(came) == 1 and "then: wake Reviewer" in came[0] and "# a failed run wakes the Conductor" in came[0]
    assert words == ["Agent runs › Who a run's end wakes › failed › Then: wake Conductor becomes wake Reviewer."]
    assert [r.wake for r in policy.load(folder).reactions if r.key == "run.wakes.failed"] == ["Reviewer"]


def test_review_clicked_straight_from_a_field_lands_and_reads_what_was_typed_last(form, repo):  # noqa: F811
    """A person clicks Review straight from a field they typed in, the button held down 200 ms: the field's blur sends
    its change, whose frame drew the bar again under the click, and Review did nothing (STK-3765: CI's `.changes
    .diff` timeouts, 4 in 7 days). The click lands, and the review holds the field's last value."""
    _with(repo / ".mandately", "lifecycle.yml", lambda t: t.replace("  events:\n    run.started", RUN_WAKES +
                                                                     "  events:\n    run.started", 1))
    open_, _, page = form
    page = open_("lifecycle.yml", "The run")
    form_at(page.locator("[data-kind-settings='run']"), "root[wakes][0][then]")     # its key opened in the run's card
    box = page.locator("[data-kind-settings='run'] [name='root[wakes][0][then]']")
    box.fill("wake Review")
    box.dispatch_event("change")
    box.press_sequentially("er")                         # typed, its change not sent: the click's blur sends it
    page.get_by_role("button", name="Review and save").click(delay=200)
    page.wait_for_selector(".changes .diff")
    assert page.locator("[data-edit-words] li").all_inner_texts() == [
        "Agent runs › Who a run's end wakes › failed › Then: wake Conductor becomes wake Reviewer."]


def test_where_a_review_sends_work_back_saves_one_field_as_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "lifecycle.yml", lambda t: t.replace("  done: done ", CHANGES + "  done: done ", 1))
    open_, save, page = form
    page = open_("lifecycle.yml")
    box = page.locator("[data-kind-settings='request'] [name='root[changes]']")
    assert box.input_value() == "in_progress"
    words = save("lifecycle.yml", box, "todo")
    after = (folder / "lifecycle.yml").read_text()
    gone, came = _lines(before, after)
    assert gone == [CHANGES.rstrip("\n")] and len(came) == 1
    assert re.fullmatch(r"  changes: todo\s+# a review that asks for changes sends work back here", came[0]), came
    assert words == ["Requests › When a review asks for changes: in_progress becomes todo."]
    assert [r.move for r in policy.load(folder).reactions if r.on == "review.changes"] == ["todo"]


def test_how_host_session_work_is_marked_saves_one_field_as_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "lifecycle.yml", lambda t: t + "\n" + HOSTS)
    open_, save, page = form
    page = open_("lifecycle.yml")
    form_at(page, "root[hosts][note]")                                   # More settings, then Host-session work
    box = page.locator("[name='root[hosts][note]']")
    assert box.input_value() == "(?i)^taken by a host session"
    words = save("lifecycle.yml", box, "(?i)^session taken")
    gone, came = _lines(before, (folder / "lifecycle.yml").read_text())
    assert len(gone) == len(came) == 1 and "(?i)^session taken" in came[0] and "# the note that takes it" in came[0]
    assert words == ["Host-session work › Note that takes it: (?i)^taken by a host session becomes (?i)^session taken."]
    assert policy.load(folder).host_note.pattern == "(?i)^session taken"


def test_learnings_absent_from_the_file_are_added_from_their_box_and_then_changed(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = (folder / "lifecycle.yml").read_text()
    # the pack names repeats' learnings source in a comment, never as the file's own key
    assert not re.search(r"^learnings:", before, re.M) and policy.load(folder).learnings_key is None
    open_, save, page = form
    page = open_("lifecycle.yml")
    form_at(page, "root.learnings").locator(".json-editor-opt-in").first.check()      # in More settings, folded
    words = save("lifecycle.yml", page.locator("[name='root[learnings][metadata]']"), "lessons")
    after = (folder / "lifecycle.yml").read_text()
    gone, came = _lines(before, after)
    assert gone == [] and [c.strip() for c in came if c.strip()] == ["learnings:", "metadata: lessons"]
    assert words == ["Learnings › Metadata key: set to lessons."]
    assert policy.load(folder).learnings_key == "lessons"

    before = _with(folder, "lifecycle.yml", lambda t: t.replace("learnings:\n  metadata: lessons\n", LEARNINGS))
    page = open_("lifecycle.yml")
    words = save("lifecycle.yml", page.locator("[name='root[learnings][metadata]']"), "learned")
    gone, came = _lines(before, (folder / "lifecycle.yml").read_text())
    assert len(gone) == len(came) == 1 and "metadata: learned" in came[0] and "# the comments a close resolves" in came[0]
    assert words == ["Learnings › Metadata key: learnings becomes learned."]


def test_the_issue_a_persons_inbox_is_written_to_saves_one_field_as_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "people.yml", lambda t: t.replace("owner: [owner]", "owner: [ann]", 1)
                   + "waiting: {ann: WX-9}       # Ann's Inbox as text\n")
    open_, save, page = form
    page = open_("people.yml")
    box = page.locator("[name='root[waiting][0][value]']")
    assert box.input_value() == "WX-9"
    words = save("people.yml", box, "WX-10")
    gone, came = _lines(before, (folder / "people.yml").read_text())
    assert len(gone) == len(came) == 1 and "WX-10" in came[0] and "# Ann's Inbox as text" in came[0]
    assert words == ["Inbox written as text › ann: WX-9 becomes WX-10."]
    assert policy.load(folder).waiting == {"ann": "WX-10"}


def test_where_a_credential_name_is_read_saves_one_field_as_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "sensitive.yml", lambda t: t + KEYS)
    open_, save, page = form
    page = open_("sensitive.yml")
    box = page.locator("[name='root[keys][reads][0][read]']")
    assert box.input_value() == 'getenv\\("(?P<name>[A-Z_]+)"'
    words = save("sensitive.yml", box, 'environ\\["(?P<name>[A-Z_]+)"\\]')
    gone, came = _lines(before, (folder / "sensitive.yml").read_text())
    assert len(gone) == len(came) == 1 and "environ" in came[0] and "# where a name is read" in came[0]
    assert words == ['Credential names › Where a name is read › entry 1 › Read: getenv\\("(?P<name>[A-Z_]+)" becomes '
                     'environ\\["(?P<name>[A-Z_]+)"\\].']
    [(files, read)] = policy.load(folder).key_reads
    assert files == ("*.py",) and read.pattern == 'environ\\["(?P<name>[A-Z_]+)"\\]'


# --- a key the file holds goes when its box is unticked (STK-3325 review) -----------------------------------------------
def test_unticking_a_key_the_file_holds_removes_its_line(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    before = _with(folder, "lifecycle.yml", lambda t: t + "\n" + LEARNINGS)
    open_, save, page = form
    page = open_("lifecycle.yml")
    form_at(page, "root.learnings").locator(".json-editor-opt-in").first.uncheck()    # in More settings, folded
    page.locator(".changes strong", has_text="1 change not saved").wait_for()
    with page.expect_request("**/api/edit") as asked:                  # the one edit the review sends
        page.get_by_role("button", name="Review and save").click()
    assert asked.value.post_data_json["ops"] == [{"op": "remove", "key": ["learnings"]}]
    page.wait_for_selector(".changes .diff")
    words = [w.replace("`", "") for w in page.locator("[data-edit-words] li").all_inner_texts()]
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_selector(".status.ok:has-text('Saved .mandately/lifecycle.yml')")
    gone, came = _lines(before, (folder / "lifecycle.yml").read_text())
    assert came == [] and [g for g in gone if g.strip()] == LEARNINGS.rstrip("\n").splitlines()
    assert words == ['Learnings: taken out (it was {"metadata":"learnings"}).']
    assert policy.load(folder).learnings_key is None


# --- one field of each other rule kind, with its line's comment kept ----------------------------------------------------
ROUTING = f"""\
# Which agent takes which work.
format: {policy.RULES_FORMAT}
lane:
  metadata: lane          # the board key that names a lane
routes:
  - {{when: [lane is claude], then: Builder, why: judgement work}}
"""
KEYS_YML = "keys:\n  DEPLOY_KEY: {rotated: 2026-10-01, every: 90}   # the deploy key\n"
SHIP_LINE = "deploy:\n  within_min: 90           # minutes from the merge to live\n"


@pytest.mark.parametrize("name, text, field, value, line, said", [
    ("playbooks.yml", None, "root[marks][kind]", "work_kind", "  kind: work_kind",
     "Board marks › Kind of work: kind becomes work_kind."),
    ("shift.yml", None, "root[quiet][below]", "0.5", "  below: 0.5",
     "Quiet period › Below: 0.3 becomes 0.5."),
    ("routing.yml", ROUTING, "root[lane][metadata]", "track", "  metadata: track",
     "Lane › Metadata key: lane becomes track."),
    ("keys.yml", KEYS_YML, "root[keys][0][every]", "30", "  DEPLOY_KEY: {rotated: 2026-10-01, every: 30}",
     "Keys › DEPLOY_KEY › Days between rotations: 90 becomes 30."),
    ("ship.yml", SHIP_LINE, "root[deploy][within_min]", "60", "  within_min: 60",
     "The deploy › Minutes to end: 90 becomes 60."),
])
def test_one_field_of_each_rule_kind_saves_as_its_line_with_its_comment(form, repo, name, text, field, value, line,
                                                                        said):  # noqa: F811
    folder = repo / ".mandately"
    if text is None:
        (folder / name).write_text((policy.DEFAULT_PACK / name).read_text())
    else:
        (folder / name).write_text(text)
    policy.load(folder)
    before = (folder / name).read_text()
    open_, save, page = form
    page = open_(name)
    words = save(name, page.locator(f"[name='{field}']"), value)
    gone, came = _lines(before, (folder / name).read_text())
    assert len(gone) == len(came) == 1 and came[0].startswith(line), (gone, came)
    assert came[0].split("#", 1)[1] == gone[0].split("#", 1)[1]           # the line's own comment, kept
    assert words == [said]
    policy.load(folder)


def test_a_file_the_folder_lacks_and_no_pack_holds_starts_from_its_form(form, repo):  # noqa: F811
    folder = repo / ".mandately"
    assert not (folder / "ship.yml").exists()
    open_, save, page = form
    page = open_("ship.yml")
    assert page.get_by_text("Your folder has no copy of this file, and Mandately runs without it.").count() == 1
    page.locator("[data-schemapath='root.deploy'] .json-editor-opt-in").first.check()
    form_at(page, "root.deploy.within_min").locator(".json-editor-opt-in").first.check()
    words = save("ship.yml", page.locator("[name='root[deploy][within_min]']"), "45")
    assert (folder / "ship.yml").read_text() == "deploy:\n  within_min: 45\n"
    assert words == ["The deploy › Minutes to end: set to 45."]
    assert policy.load(folder).ship["within_min"] == 45


def test_a_zones_file_started_from_its_form_shows_the_first_zones_fields_and_saves_one_that_loads(form, repo):  # noqa: F811
    """json-editor makes a required list's first row itself, without the fields its value lacks: the page gives that
    row every field, as Add does, so the first zone takes its containers and the file it saves loads."""
    from mandately.runner import zones
    folder = repo / ".mandately"
    assert not (folder / "zones.yml").exists()
    open_, save, page = form
    page = open_("zones.yml")
    for field in ("zone", "match][label", "match][name", "push"):
        assert page.locator(f"[name='root[zones][0][{field}]']").count() == 1, field
    assert page.locator("[data-schemapath='root.zones.0.keys']").count() == 1
    assert page.get_by_label("Docker label").count() == 1
    form_at(page, "root[zones][0][zone]")
    page.locator("[name='root[zones][0][zone]']").fill("agents")
    page.locator("[name='root[zones][0][zone]']").dispatch_event("change")
    words = save("zones.yml", page.locator("[name='root[zones][0][match][label]']"), "mandately.zone=agents")
    assert yaml.safe_load((folder / "zones.yml").read_text()) == {"zones": {"agents": {"match": {"label": "mandately.zone=agents"}}}}
    assert [(z.name, z.label, z.pattern) for z in zones.load(folder)] == [("agents", "mandately.zone=agents", None)]
    assert words and all("agents" in w for w in words), words


ZOOM = "zoom:\n  sensitive_d: 3\n  rework: {window: 20, change: 0.28, epic: 0.34}   # the rework lines\n"


def test_unticking_an_entry_of_a_map_no_schema_names_removes_it(form, repo):  # noqa: F811
    """playbooks.yml's zoom.rework names `window` and takes a share for any playbook: json-editor shows each share with
    its box, and unticking it removes that entry (STK-3325)."""
    folder = repo / ".mandately"
    (folder / "playbooks.yml").write_text((policy.DEFAULT_PACK / "playbooks.yml").read_text() + "\n" + ZOOM)
    policy.load(folder)
    open_, save, page = form
    page = open_("playbooks.yml")
    form_at(page, "root.zoom.rework.change").locator(".json-editor-opt-in").first.uncheck()
    page.locator(".changes strong", has_text="1 change not saved").wait_for()
    page.get_by_role("button", name="Review and save").click()
    page.wait_for_selector(".changes .diff")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_selector(".status.ok:has-text('Saved .mandately/playbooks.yml')")
    doc = yaml.safe_load((folder / "playbooks.yml").read_text())
    assert doc["zoom"] == {"sensitive_d": 3, "rework": {"window": 20, "epic": 0.34}}
    policy.load(folder)


def test_a_files_tab_and_the_lifecycle_shown_are_in_its_address(form):  # noqa: F811
    """A rules file's page keeps its tab in its address (`?tab=`, Overview the plain one) and lifecycle.yml's tool the
    lifecycle shown (`?lifecycle=`, the first the plain one), so a reload or a link opens there (STK-4287's sweep)."""
    open_, _, page = form
    page = open_("lifecycle.yml")
    assert "?" not in page.url.split("#")[0]
    page.locator("[data-tab=text]").click()                     # each section a link (STK-5474)
    page.wait_for_url(re.compile(r"[?&]tab=text"))
    page.reload()
    page.locator("[data-tab=text][aria-current=page]").wait_for()
    page.locator("[data-tab=overview]").click()
    page.get_by_role("tab", name="The run").click()
    page.wait_for_url(re.compile(r"[?&]lifecycle=run"))
    assert "tab=" not in page.url
    page.reload()
    page.get_by_role("tab", name="The run", selected=True).wait_for()
    page.locator("[data-kind-settings='run']").wait_for()


def test_classes_later_keys_are_its_more_settings_and_one_changed_there_is_its_line(form, repo):  # noqa: F811
    """classes.yml at rest ran past the bar with every key folded (STK-4287's sweep): its keys from released_with_parent
    on are its More settings, a fold of their own; opening the file and that fold changes nothing, and a value changed
    there is its one line, the file's others as they were."""
    folder = repo / ".mandately"
    (folder / "classes.yml").write_text((policy.DEFAULT_PACK / "classes.yml").read_text())
    before = (folder / "classes.yml").read_text()
    open_, _, page = form
    page = open_("classes.yml")
    more = page.locator("[data-more-settings='classes.yml']")
    assert page.locator("[data-schemapath='root.text']").count() == 1                  # how a class is read: at rest
    assert page.locator("[data-schemapath='root.own_go']").count() == 0                # the rest: under More settings
    form_at(page, "root[own_go]")
    assert more.locator("[data-schemapath='root.own_go']").count() == 1
    assert page.locator(".changes").count() == 0
    page.locator("[name='root[own_go]']").select_option("false")
    page.get_by_role("button", name="Review and save").click()
    page.wait_for_selector(".changes .diff")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_selector(".status.ok:has-text('Saved .mandately/classes.yml')")
    gone, came = _lines(before, (folder / "classes.yml").read_text())
    line = lambda ls: [x.split("#")[0].strip() for x in ls]          # noqa: E731 - each line without its comment
    assert line(gone) == ["own_go: true"] and line(came) == ["own_go: false"]
    assert policy.load(folder).own_go is False


@pytest.mark.parametrize("name", ["people.yml", "classes.yml", "sensitive.yml", "prices.yml"])
def test_a_files_format_is_never_shown_in_its_form_and_stays_in_the_file(form, repo, name):  # noqa: F811
    folder = repo / ".mandately"
    text = (folder / name).read_text() if (folder / name).exists() else (policy.DEFAULT_PACK / name).read_text()
    if not re.search(r"^format:", text, re.M):
        text = "format: 1\n" + text
    (folder / name).write_text(text)
    policy.load(folder)
    open_, save, page = form
    page = open_(name)
    assert page.locator("[data-schemapath='root.format']").count() == 0
    assert page.locator("[name='root[format]']").count() == 0
