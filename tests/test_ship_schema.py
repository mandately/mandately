"""ship.yml's one definition (STK-3325): its schema, `admin/schemas/ship.yml.json`, holds each key's shape, the page's
form is drawn from it, and `policy.load` holds the file to it. A mistake names the file and the path; what a schema
cannot say (a plane's right, a regular expression, a smoke check's url or workflow, a candidate that checks nothing, a
preflight run's name and command) stays core.policy's."""
from __future__ import annotations

import pytest
import yaml

from conftest import private_pack
from mandately.core import policy, schema
from stack_page import _own_token, form_at, open_view
from test_admin import repo, server  # noqa: F401
from test_integrator_shipper import pol, with_ship  # noqa: F401


def test_a_bad_value_is_refused_with_the_file_and_its_path(with_ship):  # noqa: F811
    with pytest.raises(policy.PolicyError) as e:
        with_ship("deploy: {within_min: 0}\n")
    assert str(e.value) == "ship.yml: deploy.within_min is a number of minutes above 0"
    with pytest.raises(schema.Invalid) as e:
        schema.check("ship.yml", {"deploy": {"steps": [{"job": "deploy", "is": "success", "miss": "maybe"}]}})
    assert (e.value.path, str(e.value)) == ("deploy.steps[0].miss",
                                            "ship.yml: deploy.steps[0].miss is `failed`, `not live` or `owed`")


@pytest.mark.parametrize("text, path, message", [
    ("smoke:\n  - {url: 'https://x.example.com', after: web.yml}\n", "smoke[0].after",
     "ship.yml: smoke[0] takes `url`, `status`, `json`, `tries`, `timeout`, `workflow`, `repo`, `deploy` and `when`"),
    ("deploy: {owed: {every_min: 60, tries: 2, within_min: 120, stale_min: 5}}\n", "deploy.owed.stale_min",
     "ship.yml: deploy.owed takes `every_min`, `tries` and `within_min`, each a number above 0"),
    ("planes:\n  m: {paths: [x], colour: red}\n", "planes.m.colour",
     "ship.yml: planes.m takes `paths`, `unless`, `needs`, `word`, `rollback`, `note` and `deploy`"),
])
def test_an_unknown_key_in_a_block_that_refuses_them_is_refused(with_ship, text, path, message):  # noqa: F811
    with pytest.raises(policy.PolicyError) as e:
        with_ship(text)
    assert str(e.value) == message
    with pytest.raises(schema.Invalid) as e:
        schema.check("ship.yml", yaml.safe_load(text))
    assert e.value.path == path


def test_a_key_left_empty_reads_as_unset(with_ship):  # noqa: F811
    got = with_ship("asks_again:\npreflight: {checks: , in_flight: }\ndeploy:\n  recommend:\n  steps:\n"
                    "    - {job: deploy, is: success, miss: , when: }\nsmoke:\n  - {url: 'https://x.example.com', "
                    "status: , workflow: }\n").ship
    assert (got["asks_again"], got["checks"], got["in_flight"], got["recommend"]) == ("change", "none", "none",
                                                                                      "rollback")
    assert got["steps"] == [{"job": "deploy", "step": None, "is": ("success",), "miss": "failed", "when": []}]
    assert got["smoke"] == [{"url": "https://x.example.com", "status": 200, "when": []}]
    with pytest.raises(policy.PolicyError) as e:
        with_ship("smoke:\n  -\n")
    assert str(e.value) == "ship.yml: smoke[0]: must be a mapping"


def test_the_team_s_own_ship_yml_holds_to_the_schema():
    schema.check("ship.yml", yaml.safe_load((private_pack() / "ship.yml").read_text()))


SHIP_BY_HAND = """\
# Every block a ship path holds, written by hand.
never_deploys:
  match: ['^docs/', '\\\\.md$']
  unless: ['^docs/legal/']
asks_again: departure
planes:
  migrations:
    paths: ["migrations/*"]
    unless: ["migrations/README.md"]
    deploy: deploy.yml
    needs: owner
    word: go
    rollback: never
    note: "Check that last night's backup verified."
  images: {paths: ["Dockerfile"]}
preflight:
  in_flight: wait
  wait_min: 120
  runs:
    - {name: path-smoke, run: "bash scripts/smoke.sh", limit_s: 1500, wait_min: 40, usd: 0.25, when: [rolled]}
candidate:
  - {deploy: app.yml, verify: "bash scripts/check.sh", timeout: 3600, wait_min: 240}
deploy:
  within_min: 90
  recommend: rollforward
  owed: {every_min: 60, tries: 6, within_min: 120}
  nothing: {input: services, is: none, deploy: deploy.yml}
  steps:
    - {job: deploy, step: Roll, is: success, miss: not live, when: [rolled]}
    - {job: grafana, is: [success, skipped, absent], miss: owed}
smoke:
  - {url: "https://api.example.com/health", status: 200, json: {status: healthy, git_sha: "{sha}"}, tries: 3}
  - {workflow: live.yml, repo: acme/web, when: [rolled]}
"""


def test_a_ship_path_opens_unchanged_in_its_form_and_one_value_saves_as_its_line(server, repo, browser):
    path = repo / ".mandately" / "ship.yml"
    path.write_text(SHIP_BY_HAND)
    assert policy.load(repo / ".mandately").ship["within_min"] == 90
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, "file:ship.yml", token=_own_token(server.url))      # its page in the app (STK-4287)
        page.wait_for_selector(".form [data-schemapath]")
        page.wait_for_timeout(250)
        assert page.locator(".changes").count() == 0                  # unchanged: no change to save
        form_at(page, "root[deploy][within_min]")                        # the deploy's fold opened
        field = page.locator("[name='root[deploy][within_min]']")
        assert field.input_value() == "90"
        field.fill("60")
        field.dispatch_event("change")
        with page.expect_request("**/api/edit") as asked:              # the page's model is the file but this one value
            page.get_by_role("button", name="Review and save").click()
        assert asked.value.post_data_json["ops"] == [{"op": "set", "key": ["deploy", "within_min"], "value": 60}]
        page.wait_for_selector(".changes .diff")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_selector(".status.ok:has-text('Saved .mandately/ship.yml')")
        assert path.read_text() == SHIP_BY_HAND.replace("within_min: 90", "within_min: 60")
        assert policy.load(repo / ".mandately").ship["within_min"] == 60
        assert errors == []
    finally:
        page.close()
