"""STK-3321: the keys' registry in keys.yml (evidence.rotation): who holds each key, `held_by: stack:<service>` or
`runner:<zone>` or `outside:<holder>`, the default pack's rows of the stack's own under the team's, and the check against the rest of the
rules: each holder a service of the stack or a zone that lists the key, and, once the team names holders of its own,
a row for each variable and file a connection the rules turn on declares (adapters/needs.py)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import rotation

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
SERVICES = local.carried_services()


def rules(tmp_path: Path, keys: str = "", connections: str = "", zones: str = "") -> Path:
    d = tmp_path / ".mandately"
    d.mkdir(parents=True)
    (d / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\ngit:\n  kind: github\n"
                                       "  repos: [wexby/api]\n" + connections)
    if keys:
        (d / "keys.yml").write_text(keys)
    if zones:
        (d / "zones.yml").write_text(zones)
    return d


def test_a_key_names_who_holds_it_one_holder_or_a_list_and_needs_no_rotation():
    keys = rotation.parse("keys:\n  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n"
                          "  CLAUDE_CODE_OAUTH_TOKEN: {held_by: [runner:worker, runner:lead]}\n"
                          "  OPENROUTER_API_KEY: {rotated: 2026-08-14, every: 90, held_by: runner:worker}\n")
    assert [(k.name, k.held_by, k.due) for k in keys.keys] == [
        ("SENTRY_AUTH_TOKEN", ("stack:mandately",), None),
        ("CLAUDE_CODE_OAUTH_TOKEN", ("runner:worker", "runner:lead"), None),
        ("OPENROUTER_API_KEY", ("runner:worker",), datetime(2026, 11, 12).date())]
    assert [k.name for k in keys.held("runner:worker")] == ["CLAUDE_CODE_OAUTH_TOKEN", "OPENROUTER_API_KEY"]


@pytest.mark.parametrize("text,named", [
    ("keys:\n  K: {held_by: mandately}\n", "keys.K.held_by is stack:<service>, runner:<zone> or outside:<holder>"),
    ("keys:\n  K: {held_by: []}\n", "keys.K.held_by is stack:<service>, runner:<zone> or outside:<holder>"),
    ("keys:\n  K: {held_by: [stack:mandately, 7]}\n", "keys.K.held_by is stack:<service>, runner:<zone> or outside:<holder>"),
    ("keys:\n  K: {held_by: outside}\n", "keys.K.held_by is stack:<service>, runner:<zone> or outside:<holder>"),
    ("keys:\n  K: {}\n", "keys.K needs `rotated` and `every`, or `due`, or `held_by` alone"),
    ("keys:\n  K: {rotated: 2026-11-01, held_by: stack:mandately}\n", "keys.K needs `rotated` and `every`, or `due`"),
    ("keys:\n  K: {held_by: [stack:mandately\n", "keys.yml: not valid YAML (line 3)"),   # the line, never its text
])
def test_a_holder_that_is_neither_a_service_nor_a_zone_is_a_mistake_named_by_its_key(text, named):
    with pytest.raises(policy.PolicyError, match=named.replace("`", ".").replace("(", ".").replace(")", ".")):
        rotation.parse(text)


def test_the_default_packs_rows_hold_the_stacks_own_keys_and_a_teams_row_is_laid_over_them(tmp_path):
    base = rotation.load(tmp_path)                                      # no keys.yml: the default pack's rows alone
    assert base.row("GITHUB_TOKEN").held_by == ("stack:mandately", "stack:dashboards")
    assert base.row("MULTICA_TOKEN").held_by == ("stack:mandately",) and not base.registered
    rotation.check(base, {}, SERVICES, None)                           # the default pack names the stack's services
    d = rules(tmp_path / "team", "keys:\n  GITHUB_TOKEN: {rotated: 2026-11-01, every: 90}\n"
                                 "  MULTICA_TOKEN: {held_by: stack:mandately}\n")
    keys = rotation.load(d)
    gh = keys.row("GITHUB_TOKEN")
    assert (gh.every, gh.held_by) == (90, ("stack:mandately", "stack:dashboards"))   # its rotation, the default holders
    assert not keys.registered                          # the default's own rows, copied: no holder of its own yet
    assert rotation.load(rules(tmp_path / "own", "keys:\n  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n")).registered


def test_a_key_held_and_never_rotated_has_no_rotation_row_and_an_old_row_retires():
    now = datetime(2026, 11, 13, tzinfo=timezone.utc)
    led = SQLiteLedger()
    rotation.read(rotation.parse("keys:\n  SENTRY_AUTH_TOKEN: {due: 2027-01-31}\n"), led, now)
    assert led.get("rotation:SENTRY_AUTH_TOKEN").state == "current"
    rotation.read(rotation.parse("keys:\n  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n"), led, now)
    assert led.get("rotation:SENTRY_AUTH_TOKEN").state == "retired"
    assert [r.id for r in led.rows(kind="rotation")] == ["rotation:SENTRY_AUTH_TOKEN"]


def test_a_key_held_outside_the_stack_is_listed_carried_to_nothing_and_makes_no_registry_of_its_own(tmp_path):
    """A key the team holds where Mandately carries nothing (its product, its CI) is a row all the same, so a consent's
    `keys:` line may name it (core.plans); it is checked against nothing, and a file of such rows alone leaves the
    connections' carry as it was."""
    d = rules(tmp_path, "keys:\n  STRIPE_SECRET_KEY: {held_by: outside:product}\n"
                        "  DEPLOY_SSH_KEY: {held_by: [outside:ci_and_deploy, outside:product], due: 2027-01-31}\n"
                        "  SENTRY_AUTH_TOKEN: {held_by: [stack:mandately, outside:ci_and_deploy]}\n")
    keys = local.load_keys(d, None)
    assert keys.listed == ("STRIPE_SECRET_KEY", "DEPLOY_SSH_KEY", "SENTRY_AUTH_TOKEN")
    assert rotation.carried(keys.row("STRIPE_SECRET_KEY")) == ()
    assert rotation.carried(keys.row("SENTRY_AUTH_TOKEN")) == ("stack:mandately",)
    assert [k.name for k in keys.held("outside:product")] == ["STRIPE_SECRET_KEY", "DEPLOY_SSH_KEY"]
    assert keys.row("DEPLOY_SSH_KEY").due.isoformat() == "2027-01-31"     # rotated as any key
    assert keys.registered                                  # SENTRY_AUTH_TOKEN names the stack: the team's registry
    alone = local.load_keys(rules(tmp_path / "alone", "keys:\n  STRIPE_SECRET_KEY: {held_by: outside:product}\n",
                                  "alerts:\n  - kind: sentry\n    org: wexby\n"), None)
    assert not alone.registered                             # no row for the sentry's keys needed: carried as before
    assert alone.listed == ("STRIPE_SECRET_KEY",)


# --- the check against the rest of the rules, the loader's ----------------------------------------------------------
def test_a_holder_must_be_a_service_the_stack_carries_keys_into(tmp_path):
    d = rules(tmp_path, "keys:\n  K: {held_by: stack:postgres}\n")
    with pytest.raises(CliError, match="keys.yml: keys.K.held_by stack:postgres is no service the stack carries keys "
                                       "into. Those are dashboards, grafana, mandately"):
        local.load_keys(d, None)


def test_a_runner_row_whose_zone_does_not_list_the_key_names_both_files(tmp_path):
    zones = "zones:\n  worker:\n    match: {name: daemon-*}\n    keys: [OTHER_KEY]\n"
    d = rules(tmp_path, "keys:\n  CLAUDE_CODE_OAUTH_TOKEN: {held_by: runner:worker}\n", zones=zones)
    with pytest.raises(CliError, match=r"keys.yml: keys.CLAUDE_CODE_OAUTH_TOKEN.held_by runner:worker, and zones.yml: "
                                       r"zones.worker.keys lacks CLAUDE_CODE_OAUTH_TOKEN"):
        local.load_keys(d, None)
    d = rules(tmp_path / "nozone", "keys:\n  K: {held_by: runner:lead}\n", zones=zones)
    with pytest.raises(CliError, match="held_by runner:lead is no zone of zones.yml"):
        local.load_keys(d, None)
    d = rules(tmp_path / "ok", "keys:\n  OTHER_KEY: {held_by: runner:worker}\n", zones=zones)
    assert local.load_keys(d, None).row("OTHER_KEY").held_by == ("runner:worker",)


def test_a_need_of_a_connection_the_rules_turn_on_with_no_row_names_the_key_and_the_connection(tmp_path):
    """(iii): once the team names holders of its own, its registry covers what its connections read."""
    sentry = "alerts:\n  - kind: sentry\n    org: wexby\n"
    d = rules(tmp_path, "keys:\n  SENTRY_URL: {held_by: stack:mandately}\n", sentry)
    with pytest.raises(CliError, match="keys.yml: keys has no row for SENTRY_AUTH_TOKEN, which the sentry connection in "
                                       "connections.yml reads. Add `SENTRY_AUTH_TOKEN: {held_by: stack:mandately}`"):
        local.load_keys(d, None)
    d = rules(tmp_path / "both", "keys:\n  SENTRY_URL: {held_by: stack:mandately}\n"
                                 "  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n", sentry)
    with pytest.raises(CliError, match="no row for SENTRY_RESOLVE_TOKEN"):     # optional, and still declared (STK-4423)
        local.load_keys(d, None)
    d = rules(tmp_path / "all", "keys:\n  SENTRY_URL: {held_by: stack:mandately}\n"
                                "  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n"
                                "  SENTRY_RESOLVE_TOKEN: {held_by: stack:mandately}\n", sentry)
    assert local.load_keys(d, None).registered
    d = rules(tmp_path / "none", "", sentry)                            # no holders of its own: nothing to check
    assert not local.load_keys(d, None).registered


def test_the_watch_in_the_stacks_image_checks_the_holders_without_the_stacks_files(tmp_path, monkeypatch):
    """The image `mand up` builds leaves `mandately/stack` out (cli/up.py `write_image`): the watch there still loads
    keys.yml, its holders checked against the services compose.yml gives an env file (local.ENV_FILES)."""
    def gone(pkg=None):
        raise CliError("This Mandately has no stack files.")
    monkeypatch.setattr(local, "source", gone)
    assert local.carried_services() == local.ENV_FILES
    d = rules(tmp_path, "keys:\n  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n")
    assert local.load_keys(d, None).row("SENTRY_AUTH_TOKEN").held_by == ("stack:mandately",)


# --- STK-3860: the keys the stack makes itself ----------------------------------------------------------------------
def compose_reads() -> dict[str, set[str]]:
    """{each variable deploy/compose.yml interpolates into a service's environment: the services it goes to}."""
    import re

    import yaml
    doc = yaml.safe_load((PACK.parents[3] / "deploy" / "compose.yml").read_text())
    out: dict[str, set[str]] = {}
    for name, svc in doc["services"].items():
        for v in (svc.get("environment") or {}).values():
            for var in re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", str(v)):
                out.setdefault(var, set()).add(name)
    return out


def test_each_key_the_stack_makes_is_a_default_row_held_by_the_services_compose_gives_it():
    """B58's done-when for the stack's own secrets: each is a row of the default pack, `made` by the stack, held by
    exactly the services compose.yml gives it. Every secret compose reads is one, but the export's signing key, a file
    the owner names (deploy/README.md), which the stack never makes."""
    from mandately.cli import up as up_cli
    made = {k.name: k for k in rotation.made()}
    reads = compose_reads()
    assert set(made) == {"POSTGRES_PASSWORD", "HATCHET_DB_PASSWORD", "MANDATELY_DB_PASSWORD", "GRAFANA_DB_PASSWORD",
                         "HATCHET_ADMIN_PASSWORD", "GRAFANA_ADMIN_PASSWORD", "MANDATELY_SESSION_KEY"}
    for name, k in made.items():
        assert {h.split(":", 1)[1] for h in k.held_by} == reads[name], name
        assert all(h.startswith("stack:") for h in k.held_by)
    secrets = {v for v in reads if v.endswith(("_PASSWORD", "_KEY"))} - {"MANDATELY_EXPORT_KEY"}
    assert secrets == set(made)
    # the passwords mand up never makes again beside a database: the rows Postgres holds, as compose gives them to it
    assert set(up_cli.passwords()) == {n for n, s in reads.items() if "postgres" in s} == {
        "POSTGRES_PASSWORD", "HATCHET_DB_PASSWORD", "MANDATELY_DB_PASSWORD", "GRAFANA_DB_PASSWORD"}
    # each made as its row says, as mand up made them before the rows
    shapes = {n: up_cli.make(k.made) for n, k in made.items()}
    assert all(len(shapes[n]) == 48 and shapes[n].isalnum() for n in up_cli.passwords())
    pw = shapes["HATCHET_ADMIN_PASSWORD"]
    assert pw.startswith("Aa1") and len(pw) == 27 and pw.isalnum()
    assert len(shapes["GRAFANA_ADMIN_PASSWORD"]) == 32
    import base64                       # the page's seal, as Fernet reads one (cli/signin.py): 32 bytes, url-safe
    assert len(base64.urlsafe_b64decode(shapes["MANDATELY_SESSION_KEY"])) == 32


def test_a_made_row_is_mandatelys_own_a_team_may_name_the_key_but_never_make_it(tmp_path):
    """A team's row of a made key's name (a product's own POSTGRES_PASSWORD, held outside) keeps the stack's `made`
    and holds nothing the stack's carry or check reads; a `made` of the team's own is refused, unless it is the default
    row as it is (a test's copy of the pack)."""
    d = rules(tmp_path, "keys:\n  POSTGRES_PASSWORD: {held_by: outside:product}\n")
    keys = local.load_keys(d, None)
    row = keys.row("POSTGRES_PASSWORD")
    assert row.held_by == ("outside:product",) and row.made == rotation.Made("hex", 24)
    assert not keys.registered and "POSTGRES_PASSWORD" in keys.listed
    for text in ("keys:\n  POSTGRES_PASSWORD: {held_by: stack:postgres, made: {as: hex, bytes: 8}}\n",
                 "keys:\n  OUR_SECRET: {held_by: stack:mandately, made: {as: hex, bytes: 24}}\n"):
        (d / "keys.yml").write_text(text)
        with pytest.raises(CliError, match=r"keys\.(POSTGRES_PASSWORD|OUR_SECRET)\.made is Mandately's own"):
            local.load_keys(d, None)
    (d / "keys.yml").write_text((PACK / "keys.yml").read_text())
    assert local.load_keys(d, None).row("POSTGRES_PASSWORD").held_by == ("stack:postgres",)
    (d / "keys.yml").write_text("keys:\n  POSTGRES_PASSWORD: {held_by: stack:postgres, made: {as: hex, bytes: 24, "
                                "colour: red}}\n")
    with pytest.raises(CliError, match="takes `as` and `bytes`, and may take `prefix`, and no other setting"):
        local.load_keys(d, None)
