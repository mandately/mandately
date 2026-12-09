"""Where a value comes from (UI30), held across the screens that say it (STK-3967): a value the engine supplies itself
is Mandately's own default, named by its file and the constant it comes from, and the default pack is only ever a file
of packs/default/."""
from __future__ import annotations

import importlib
import shutil
from datetime import datetime, timezone

import pytest
import yaml

from mandately.cli import company, flowrules, page, shiprules, stages
from mandately.core import policy

NOW = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
PACKAGE = policy.DEFAULT_PACK.parent.parent        # src/mandately


def _froms(node, at: str = ""):
    """Every origin in a read's output, {layer, file, key}, with where it sits."""
    if isinstance(node, dict):
        if isinstance(node.get("layer"), str) and "file" in node:
            yield at, node
        for k, v in node.items():
            yield from _froms(v, f"{at}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _froms(v, f"{at}[{i}]")


def _defines(file: str, key: str) -> bool:
    """Whether `file` of the package defines the name a key of Mandately's own default opens with: `ROUNDS`,
    `PATH.new_development.exit`, `_ship deploy.recommend`."""
    if not (PACKAGE / file).is_file() or not file.endswith(".py"):
        return False
    module = importlib.import_module("mandately." + file[:-3].replace("/", "."))
    return hasattr(module, key.split(" ", 1)[0].split(".", 1)[0])


def _team(tmp_path, keep: tuple[str, ...], extra: dict[str, str]):
    """A rules folder with the default pack's `keep` files and `extra` of its own, the rest left to the default pack."""
    folder = tmp_path / ".mandately"
    folder.mkdir()
    for name in keep:
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    for name, text in extra.items():
        (folder / name).write_text(text)
    return folder


REQUIRED = tuple(policy.FILES)
_PLAYBOOKS = yaml.safe_load((policy.DEFAULT_PACK / "playbooks.yml").read_text())
_PLAYBOOKS.pop("projects")
CONNS = "board: {kind: multica, workspace: wexby}\ngit: {kind: github, repos: [wexby/api]}\n"
FOLDERS = {
    # the required files alone: playbooks.yml, prices.yml, schedule.yml and the rest are the default pack's
    "pack": (REQUIRED, {"connections.yml": CONNS}),
    # a playbooks.yml without `projects` (the engine's path) and a ship.yml that leaves its defaults out
    "engine": (REQUIRED, {"connections.yml": CONNS, "playbooks.yml": yaml.safe_dump(_PLAYBOOKS, sort_keys=False),
                          "ship.yml": "deploy:\n  within_min: 30\n"}),
}


def _reads(folder) -> dict[str, dict]:
    """Each screen's read that says where a value comes from, over the rules alone."""
    pol = policy.load(folder)
    conns = {"git": {"kind": "github", "repos": ["wexby/api"]}}
    return {"Flows > Projects": stages.data(pol, None, NOW),
            "Flows > Pull requests": flowrules.changes(pol, None, None, NOW),
            "Flows > Incidents": flowrules.incidents(pol, conns, None, NOW, folder),
            "Flows > Ships": shiprules.data(pol, folder, conns, None, NOW),
            "Settings > Company": company.data(pol, folder)}


@pytest.mark.parametrize("name", FOLDERS)
def test_no_screen_calls_a_value_from_outside_packs_default_the_default_pack(tmp_path, name):
    """Each origin a screen's read gives: `default pack` names a file of packs/default/ (as `packs/default/people.yml`
    or by its name, `playbooks.yml`); Mandately's own default names a file of the package and a name that file
    defines (its constant, or the function that gives the value); no other layer but the team's."""
    keep, extra = FOLDERS[name]
    seen = {page.PACK: set(), page.OWN_DEFAULT: set()}
    for screen, out in _reads(_team(tmp_path, keep, extra)).items():
        for at, o in _froms(out):
            where = f"{screen} {at}: {o['layer']} · {o['file']} · {o.get('key')}"
            assert o["layer"] in (page.TEAM, page.PACK, page.OWN_DEFAULT), where
            if o["layer"] == page.PACK:
                file = o["file"].removeprefix("packs/default/")
                assert (policy.DEFAULT_PACK / file).is_file(), f"{where}: no such file in packs/default/"
            if o["layer"] == page.OWN_DEFAULT:
                assert _defines(o["file"], o["key"]), f"{where}: names nothing its file defines"
            if o["layer"] != page.TEAM:
                seen[o["layer"]].add(screen)
    if name == "pack":                  # the test reads what it holds: the default pack's files are named
        assert {"Flows > Projects", "Settings > Company"} <= seen[page.PACK]
    else:                               # and the engine's defaults on each of the four screens
        assert {"Flows > Projects", "Flows > Pull requests", "Flows > Ships", "Settings > Company"} \
            <= seen[page.OWN_DEFAULT]


def test_each_field_on_company_names_mandatelys_own_default_or_says_its_file_must_set_it(tmp_path):
    """Settings > Company: every key a section draws as a field has its row in cli/company.py `OWN_DEFAULTS`, and each
    row names a file of the package and a name that file defines; review rounds name what Flows > Pull requests
    names."""
    folder = _team(tmp_path, REQUIRED + ("prices.yml",),
                   {"connections.yml": CONNS + "alerts: {kind: sentry}\ncloud: {kind: hetzner}\n"})
    d = company.data(policy.load(folder), folder)
    drawn = {(name, f["key"]) for name, fields in d["fields"].items() for f in fields}
    pack_keys = {(name, k) for name, keys in company.PACK_KEYS.items() for k in keys}
    assert drawn - set(company.OWN_DEFAULTS) - pack_keys == set()
    assert pack_keys & set(company.OWN_DEFAULTS) == set()          # the pack's value is never Mandately's own
    for (name, key), at in company.OWN_DEFAULTS.items():
        if at is not None:
            assert _defines(*at.split(" ", 1)), (name, key, at)
    rounds = flowrules.changes(policy.load(folder), None, None, NOW)["holds"]["rounds"]["from"]
    assert company.own_default("classes.yml", "review_rounds") == {**{k: rounds[k] for k in ("layer", "file", "key")},
                                                                   "value": 2}


PACK_FILES = ("people.yml", "classes.yml", "sensitive.yml", "prices.yml")


def test_a_value_the_loader_takes_from_the_default_pack_is_never_called_mandatelys_own_default(tmp_path, monkeypatch):
    """The class, not one key: for each key Company draws as a field of a file the default pack holds, a team's file
    that leaves the key out is loaded twice, once with the pack's row and once without it. Where the rules differ, the
    loader takes the key from the pack (`_levels`, `_people_value`, `_waiting_order`), so the key is one of
    core.policy `PACK_ROWS` or cli/company.py `PACK_KEYS`, and its `OWN_DEFAULTS` row, if any, names a constant, never a
    function that reads the pack (`_people_default`, `_levels`)."""
    import yaml
    original = policy.default_document
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    fields = company.data(policy.load(folder), folder)["fields"]
    for name in PACK_FILES:
        pack = original(name)
        for key in [f["key"] for f in fields[name] if f["key"] in pack]:
            team = {k: v for k, v in yaml.safe_load((policy.DEFAULT_PACK / name).read_text()).items() if k != key}
            (folder / name).write_text(yaml.safe_dump(team, sort_keys=False))
            monkeypatch.setattr(policy, "default_document", original)
            try:
                with_row = policy.load(folder)
            except policy.PolicyError:                                  # a key the file must set: no default at all
                assert company.OWN_DEFAULTS[(name, key)] is None, f"{name} {key}: required, yet a default is named"
                continue
            monkeypatch.setattr(policy, "default_document",
                                lambda n, _k=key, _n=name: {k: v for k, v in original(n).items()
                                                            if not (n == _n and k == _k)})
            if policy.load(folder) == with_row:
                continue
            assert key in (*policy.PACK_ROWS.get(name, ()), *company.PACK_KEYS.get(name, ())), \
                f"{name} {key}: the loader takes it from the default pack; Company must say so"
            at = company.OWN_DEFAULTS.get((name, key))
            if at is not None:
                file, constant = at.split(" ", 1)
                module = importlib.import_module("mandately." + file[:-3].replace("/", "."))
                assert not callable(getattr(module, constant)), f"{name} {key}: {at} reads the default pack"
        monkeypatch.setattr(policy, "default_document", original)
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)


def test_company_names_the_default_pack_for_levels_a_team_file_leaves_out(tmp_path):
    """classes.yml `levels` left out of the team's file: the loader takes the default pack's (core.policy `_levels`),
    so Company's line names the pack, never Mandately's own default."""
    import yaml
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    doc = yaml.safe_load((folder / "classes.yml").read_text())
    doc.pop("levels")
    (folder / "classes.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol = policy.load(folder)
    levels = {f["key"]: f for f in company.data(pol, folder)["fields"]["classes.yml"]}["levels"]
    assert (levels["counts"], levels["own_default"]) == ("default pack", None)
    assert [(x["layer"], x["file"], x["counts"]) for x in levels["layers"]] == [
        ("default pack", "packs/default/classes.yml", True), ("team", "classes.yml", False)]
    assert set(pol.levels) == set(levels["value"])                  # the value the loader read


def test_mandatelys_own_default_gives_its_value_where_it_is_a_constant_of_its_file():
    """STK-4103: a change names the value it replaces, "0, was 2, Mandately's own default": `own_default` gives the
    constant's value as the file would hold it, and none where the default is a function, a class or a constant in
    another form than the file's."""
    from mandately.core import schema
    assert page.own_default("classes.yml", "review_rounds")["value"] == policy.ROUNDS == 2
    assert page.own_default("people.yml", "timezone")["value"] is None                  # `_timezone`: a function
    assert page.own_default("schedule.yml", "limits.silent")["value"] is None           # seconds; the file says minutes
    assert page.own_default("playbooks.yml", "marks.until")["value"] == "start_date"    # its entry of `WAIT_MARKS`
    for (name, key), at in page.OWN_DEFAULTS.items():
        found = page.own_default(name, key)
        if at is not None and found["value"] is not None:
            schema.check(page.kind_of(name), found["value"], key)                      # as the file would hold it
