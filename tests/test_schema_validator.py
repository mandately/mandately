"""The validator's own rules (core/schema.py, STK-3325 review): YAML reads `2026-01-01` as a date, `2026:` as a number
and `key:` with nothing after it as null, and Python's `$` holds before a last newline. Each case here is a file the
hand-written checks refused before the schemas took over, which must stay refused with the file and the path (never
an AttributeError), or a file whose null must read as unset."""
from __future__ import annotations

import datetime
import shutil

import pytest
import yaml

from mandately.core import policy, schedule, schema
from mandately.runner import zones

DAY = datetime.date(2026, 1, 1)


def _pack(tmp_path, name: str, edit) -> object:
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / name).write_text(yaml.safe_dump(edit(yaml.safe_load((d / name).read_text()))))
    return d


def _default(name: str) -> dict:
    return yaml.safe_load((policy.DEFAULT_PACK / name).read_text())


def _whole(name: str, doc: dict) -> dict:
    """`doc` over the default pack's file of that name, where it has one: a whole file, so only the change is wrong."""
    p = policy.DEFAULT_PACK / name
    return {**(yaml.safe_load(p.read_text()) if p.is_file() else {}), **doc}


def _with(doc: dict, path: tuple, value) -> dict:
    out = node = yaml.safe_load(yaml.safe_dump(doc))
    for k in path[:-1]:
        node = node[k] if isinstance(node, list) else node.setdefault(k, {})
    node[path[-1]] = value
    return out


# --- a date is text only where a node takes a date -------------------------------------------------------------------
@pytest.mark.parametrize("name, path", [
    ("people.yml", ("waiting_link",)),
    ("lifecycle.yml", ("asks", "tell", "role")),
    ("lifecycle.yml", ("landing", "refused", "role")),
])
def test_a_date_where_text_is_read_is_refused_when_the_rules_load(tmp_path, name, path):
    with pytest.raises(policy.PolicyError, match=rf"^{name.replace('.', '[.]')}: "):
        policy.load(_pack(tmp_path, name, lambda d: _with(d, path, DAY)))


@pytest.mark.parametrize("name, path", [
    ("lifecycle.yml", ("main", "red", 0)),
    ("prices.yml", ("currency",)),
    ("guides.yml", ("guides", 0, "name")),
])
def test_a_date_is_no_text_in_a_node_that_takes_text(name, path):
    with pytest.raises(schema.Invalid) as e:
        schema.check(name, _with(_default(name), path, DAY))
    assert e.value.path == ".".join(str(k) for k in path).replace(".0", "[0]")


@pytest.mark.parametrize("name, doc, path", [
    ("sensitive.yml", {"known_red": [{"repo": DAY, "check": "c", "issue": "WX-1"}]}, "known_red[0].repo"),
    ("zones.yml", {"zones": {"w": {"match": {"label": DAY}}}}, "zones.w.match.label"),
    ("schedule.yml", {"jobs": {"watch": {"every": DAY, "run": "mand watch --once"}}}, "jobs.watch.every"),
    ("schedule.yml", {"jobs": {"watch": {"every": "day", "at": DAY, "run": "mand watch --once"}}}, "jobs.watch.at"),
])
def test_a_date_is_no_text_where_a_row_takes_text(name, doc, path):
    with pytest.raises(schema.Invalid) as e:
        schema.check(name, _whole(name, doc))
    assert e.value.path == path


def test_a_date_stays_text_where_the_node_takes_a_date():
    schema.check("keys.yml", {"keys": {"MY_KEY": {"rotated": DAY, "every": 90}}})
    schema.check("connections.yml", [{"kind": "sentry", "since": DAY}], "alerts")


def test_a_playbook_phase_named_by_a_date_is_refused(tmp_path):
    def edit(d):
        first = next(iter(d["playbooks"].values()))
        first["phases"][0]["name"] = DAY
        return d
    with pytest.raises(policy.PolicyError, match=r"^playbooks\.yml: playbooks\.\w+\.phases\[0\]"):
        policy.load(_pack(tmp_path, "playbooks.yml", edit))


# --- a pattern's `$` is the very end ----------------------------------------------------------------------------------
@pytest.mark.parametrize("name, doc", [
    ("lifecycle.yml", {"words": {"zap\n": "hold"}}),
    ("schedule.yml", {"jobs": {"watch\n": {"every": "minute", "run": "mand watch --once"}}}),
    ("schedule.yml", {"jobs": {"watch": {"every": "day", "at": "09:00\n", "run": "mand watch --once"}}}),
    ("keys.yml", {"keys": {"MY_KEY\n": {"rotated": DAY, "every": 90}}}),
    ("classes.yml", {"work_classes": ["standard\n"]}),
])
def test_a_trailing_newline_does_not_pass_a_pattern(name, doc):
    with pytest.raises(schema.Invalid):
        schema.check(name, _whole(name, doc))
    schema.check(name, _whole(name, _stripped(doc)))


def _stripped(v):
    if isinstance(v, dict):
        return {_stripped(k): _stripped(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_stripped(x) for x in v]
    return v.strip() if isinstance(v, str) else v


def test_a_pattern_without_anchors_is_still_found_anywhere():
    assert schema._regex("[^!]").search("!tests/*") and not schema._regex("[^!]").search("!")
    assert schema._regex("^a[$]b$").search("a$b") and not schema._regex("^a[$]b$").search("a$b\n")


# --- a key is text ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, doc, path", [
    ("prices.yml", {"caps": {2026: {"month": 5}}}, "caps.2026"),
    ("prices.yml", {"subscriptions": {7: {"list": 20, "billed": 20}}}, "subscriptions.7"),
    ("lifecycle.yml", {"asks": {"also": {5: ["go"]}}}, "asks.also.5"),
    ("ship.yml", {"smoke": [{"url": "https://a.example/h", "status": 200, "json": {5: "x"}}]}, "smoke[0].json.5"),
])
def test_a_key_yaml_reads_as_a_number_is_refused(name, doc, path):
    with pytest.raises(schema.Invalid) as e:
        schema.check(name, _whole(name, doc))
    assert e.value.path == path and "write it in quotes" in str(e.value)


def test_a_bare_on_still_names_a_reactions_key():
    """A format-4 row's bare `on`, which YAML 1.1 reads as true, is its `on`: the step to format 5 reads it so."""
    doc = policy.upgraded("lifecycle.yml", _whole("lifecycle.yml", {
        "format": 4, "reactions": {"after": {True: "after.closed", "wake": "holder"}}}))
    schema.check("lifecycle.yml", doc)
    assert doc["reactions"]["after"]["when"][0] == "after_closed" and doc["reactions"]["after"]["then"] == "wake holder"


# --- null is unset ----------------------------------------------------------------------------------------------------
def test_a_key_with_nothing_after_it_takes_its_default(tmp_path):
    base = policy.load(policy.DEFAULT_PACK)
    pol = policy.load(_pack(tmp_path, "lifecycle.yml", lambda d: {**_with(d, ("asks", "quiet"), None),
                                                                 "reactions": None}))
    assert pol.reactions == base.reactions
    assert schema.read("lifecycle.yml", {"quiet": None, "closed_days": 7}, "asks") == {"closed_days": 7}


def test_a_class_consent_with_nothing_after_it_is_unset(tmp_path):
    def edit(d):
        first = next(iter(d["classes"]))
        return _with(d, ("classes", first, "consent"), None)
    pol = policy.load(_pack(tmp_path, "classes.yml", edit))
    assert pol is not None


def test_a_signature_with_nothing_after_it_signs_nothing(tmp_path):
    """`signature:` with nothing after it signs nothing, as before the schemas (its node's `x-empty`); a file without
    the key signs with the default pack's line. The schema describes the value: it never changes what a file meant."""
    assert policy.load(policy.DEFAULT_PACK).signature == "Posted by Mandately."
    def without(d):
        return {k: v for k, v in d.items() if k != "signature"}
    assert policy.load(_pack(tmp_path / "a", "lifecycle.yml", without)).signature == "Posted by Mandately."
    assert policy.load(_pack(tmp_path / "b", "lifecycle.yml", lambda d: {**d, "signature": None})).signature is None
    assert policy.load(_pack(tmp_path / "c", "lifecycle.yml", lambda d: {**d, "signature": ""})).signature is None
    read = schema.read("lifecycle.yml", {**_default("lifecycle.yml"), "signature": None, "test_command": None})
    assert read["signature"] == "" and "test_command" not in read                  # only `x-empty` keeps its nothing


def test_a_row_with_nothing_after_it_is_an_empty_row(tmp_path):
    with pytest.raises(policy.PolicyError, match=r"^lifecycle\.yml: run\.wakes\.x"):
        policy.load(_pack(tmp_path, "lifecycle.yml", lambda d: _with(d, ("run", "wakes"), {"x": None})))
    with pytest.raises(policy.PolicyError, match=r"^zones\.yml: zones\.w"):
        (tmp_path / "zones.yml").write_text("zones:\n  w:\n")
        zones.load(tmp_path)


def test_an_empty_list_entry_stays_a_mistake():
    with pytest.raises(schema.Invalid) as e:
        schema.check("lifecycle.yml", _with(_default("lifecycle.yml"), ("main", "red"), ["failure", None]))
    assert e.value.path == "main.red[1]"


# --- what base refused and the schema now says too --------------------------------------------------------------------
@pytest.mark.parametrize("owner", ["", "  "])
def test_a_fixed_states_blank_owner_is_refused(owner):
    for kind, state in (("incident", "open"), ("ship", "riding")):
        with pytest.raises(schema.Invalid) as e:
            schema.check("lifecycle.yml", _with(_default("lifecycle.yml"), (kind, "states", state, "owner"), owner))
        assert e.value.path == f"{kind}.states.{state}.owner"


def test_a_reads_row_whose_one_pattern_only_takes_out_is_refused():
    with pytest.raises(schema.Invalid) as e:
        schema.check("sensitive.yml", _whole("sensitive.yml", {"keys": {"reads": [{"files": "!", "read": "(?P<name>X)"}]}}))
    assert e.value.path == "keys.reads[0].files"
    schema.check("sensitive.yml", _whole("sensitive.yml", {"keys": {"reads": [{"files": "*.py",
                                                                               "read": "(?P<name>X)"}]}}))


def test_schedule_reads_a_job_left_empty_as_a_job_without_its_keys():
    with pytest.raises(policy.PolicyError, match=r"jobs\.watch"):
        schedule.parse("jobs:\n  watch:\n")


# --- a table's shape is checked before its rows are read --------------------------------------------------------------
@pytest.mark.parametrize("key, value", [("models", True), ("caps", 5), ("subscriptions", "x")])
def test_a_prices_table_that_is_no_mapping_is_refused_in_words(tmp_path, key, value):
    with pytest.raises(policy.PolicyError, match=rf"^prices\.yml: `{key}` maps "):
        policy.load(_pack(tmp_path, "prices.yml", lambda d: {**d, key: value}))


def test_two_deploy_workflows_without_an_environment_say_so_in_their_own_words():
    doc = {"board": {"kind": "multica", "workspace": "w"},
           "git": {"kind": "github", "repos": ["acme/app"],
                   "deploy_workflows": {"acme/app": [{"workflow": "a.yml"}, {"workflow": "b.yml"}]}}}
    with pytest.raises(schema.Invalid) as e:
        schema.check("connections.yml", doc)
    assert str(e.value) == ("connections.yml: git.deploy_workflows.acme/app: with more than one workflow, each names "
                            "its environment")


@pytest.mark.parametrize("written, read", [("yes", "true"), ("true", "true"), ("on", "true"), ("off", "false")])
def test_a_key_yaml_reads_as_true_or_false_is_named_as_yaml_read_it(written, read):
    """`yes:` is read as true: the mistake names the key as YAML read it and the words that read so, never `on`."""
    text = (policy.DEFAULT_PACK / "classes.yml").read_text()
    doc = yaml.safe_load(text.replace("classes:\n", f"classes:\n  {written}: {{start: go, merge: go, ship: go}}\n", 1))
    with pytest.raises(schema.Invalid) as e:
        schema.check("classes.yml", doc)
    words = "yes, true or on" if read == "true" else "no, false or off"
    assert e.value.path == f"classes.{read}"
    assert str(e.value) == (f"classes.yml: classes.{read}: YAML reads a key written {words} as {read}, and a key here "
                            "is text: write it in quotes")


# --- a `-` in a name pattern is escaped for the browser's `v` flag and still means a hyphen (STK-3877) ----------------
@pytest.mark.parametrize("name, doc, ok", [
    ("schedule.yml", {"jobs": {"nightly-sweep": {"every": "day", "at": "09:00", "run": "mand watch --once"}}}, True),
    ("schedule.yml", {"jobs": {"nightly_sweep": {"every": "day", "at": "09:00", "run": "mand watch --once"}}}, False),
    ("schedule.yml", {"jobs": {"Nightly-sweep": {"every": "day", "at": "09:00", "run": "mand watch --once"}}}, False),
    ("prices.yml", {"caps": {"team-llm": {"month": 5}}}, True),
    ("prices.yml", {"caps": {"team_llm": {"month": 5}}}, False),
])
def test_a_name_with_a_hyphen_is_accepted_and_one_with_an_underscore_is_refused(name, doc, ok):
    if ok:
        schema.check(name, _whole(name, doc))
    else:
        with pytest.raises(schema.Invalid):
            schema.check(name, _whole(name, doc))
