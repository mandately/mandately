"""STK-3325: playbooks.yml, routing.yml and shift.yml are held to their schemas (`admin/schemas/<file>.json`) when they
load, so a mistake names the file and the path, and the schemas' lists of Mandately's own words match the engine's."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from mandately.core import playbooks, policy, routing, schema, selection, shift
from stack_page import _own_token, open_view
from test_admin import repo, server  # noqa: F401 - fixtures

PACKS = Path(__file__).resolve().parent.parent / "src" / "mandately" / "packs"
CLASSES, RIGHTS = ["A", "B", "C", "D", "E"], ["owner", "release", "go", "ship"]


def _playbooks(text: str):
    return playbooks.parse(text, CLASSES, RIGHTS, ["Builder"])


@pytest.mark.parametrize("parse, text, said", [
    (_playbooks, (PACKS / "default" / "playbooks.yml").read_text().replace("appetite: 3", "appetite: three"),
     "playbooks.yml: playbooks.change.phases[1].appetite is a whole number of agent runs"),
    (routing.parse, "lend:\n  - {from: ops, to: lead, max_hours: soon}\n",
     "routing.yml: lend[0].max_hours is a number of hours above 0"),
    (lambda text: shift.parse(text, lambda name: True), "quiet: {below: 0.3, passes: 0}\n",
     "shift.yml: quiet.passes: a whole number of passes, 1 or more"),
])
def test_a_bad_value_is_refused_naming_the_file_and_the_path(parse, text: str, said: str):
    with pytest.raises(policy.PolicyError) as e:
        parse(text)
    assert str(e.value).startswith(said), str(e.value)


def test_the_schemas_name_the_engines_own_words():
    def enum(name: str, *path: str) -> tuple:
        return tuple(schema.at_path(name, list(path))["enum"])
    assert enum("playbooks.yml", "kinds", "[]") == playbooks.KINDS == enum("shift.yml", "starts_first", "[]")
    names, row = schema.at_path("playbooks.yml", ["checks", "[]"])["oneOf"]      # as before the rows, and a row
    assert tuple(names["enum"]) == playbooks.CHECKS
    assert tuple(row["properties"]["when"]["items"]["enum"]) == tuple(f"not {c}" for c in playbooks.CHECKS)
    assert tuple(row["properties"]["then"]["enum"]) == (*playbooks.CHECK_ASKS.values(), playbooks.PASSES)
    intent = schema.at_path("playbooks.yml", ["mix", "intent"])["items"]["properties"]["kind"]   # the key column
    assert tuple(intent["enum"]) == playbooks.KINDS
    assert enum("shift.yml", "keeps", "[]") == selection.CLASSES
    assert enum("shift.yml", "triggers", "[]", "rows", "[]", "then") == (shift.RAISE, shift.END, shift.NONE)


def test_the_default_packs_files_pass_their_schemas():
    for name in ("playbooks.yml", "shift.yml"):
        schema.check(name, yaml.safe_load((PACKS / "default" / name).read_text()))


# --- the page draws each file's form from its schema, and opening it changes nothing --------------------------------
ROUTING_BY_HAND = f"""format: {policy.RULES_FORMAT}
lane:
  metadata: lane
  titles: {{"shape:": planner}}
routes:
  - {{when: [lane is claude], then: Lander, why: judgement}}
  - {{when: ["lane in [stack, human]"], then: none, why: never an agent's}}
seats:
  build: [Lander, Runner]
other_seat: lead
no_seat: [Scout]
lend:
  - {{from: build, to: lead, max_hours: 5}}
"""
SHIFT_BY_HAND = """services:
  api: {measures: share of api requests answered under 500 ms, target: 99.5%, window: 28 days, owner: owner}
triggers:
  sev1:
    starts_first: [defect, risk]
    rows:
      - {when: [incident, resolved], then: end, why: the incident is resolved}
      - {when: [incident, severity=critical], then: raise, why: "the incident {name} ({severity}){again}"}
      - {when: [], then: none, why: any other incident or item raises nothing}
keeps: [expedite]
quiet: {below: 0.3, passes: 1440}
"""


@pytest.mark.parametrize("name, text", [("playbooks.yml", (PACKS / "default" / "playbooks.yml").read_text()),
                                        ("routing.yml", ROUTING_BY_HAND), ("shift.yml", SHIFT_BY_HAND)])
def test_the_form_opens_each_file_unchanged(server, repo, browser, name: str, text: str):
    (repo / ".mandately" / name).write_text(text)
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, f"file:{name}", token=_own_token(server.url))      # its page in the app (STK-4287)
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        # unchanged: the page's model is the file's value, compared as the page compares them (types kept, key order
        # not a change), so it shows no change to save
        assert page.locator(".changes").count() == 0
        assert errors == []
    finally:
        page.close()
