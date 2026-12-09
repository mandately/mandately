"""STK-3225: the one way a connection's secrets reach the stack's watch; STK-3321: from the keys' registry.

`mand up` reads the rules on main and, for each connection they turn on, writes what it declares (adapters/needs.py)
from the tokens file into connections.env in the stack's folder, which compose gives the watch alone: a variable as
MANDATELY_<KIND>_<NAME>, a file by its own variable, mounted read-only at its path. It replaces the per-variable lines
of compose.yml (B21's webhooks had none), B31's MANDATELY_CLOUD_* names and fixed box-key mounts, and the .env's
MANDATELY_INBOX_TOKENS and MANDATELY_SEAT_TOKENS (B35, B38); Grafana's datasource secrets go the same way into
grafana.env (test_team_grafana). Since STK-3321 each key goes by its keys.yml row (`held_by: stack:<service>`): the
stack's own (its GitHub and Multica tokens) by the default pack's rows, into the watch's and the dashboards' env files.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from mandately.adapters import needs
from mandately.cli import local
from mandately.cli import up as up_cli
from test_ready import merge, rules, team  # noqa: F401  (team is a fixture)
from test_up import (Docker, box_key, installed, machine, run_up, stack, stack_uid_is,  # noqa: F401  (fixtures)
                     wheel)

WEBHOOK = "https://chat.googleapis.com/v1/spaces/AAA/messages?key=k&token=not0a0real0hook"


@pytest.fixture
def ruled(machine, team, monkeypatch):
    """`mand up` run in a checkout of the team's rules, merged on main: a board and git."""
    rules(team)
    monkeypatch.chdir(team)
    return team


def turn_on(repo: Path, text: str) -> None:
    """Sections added to connections.yml, merged on main."""
    p = repo / ".mandately" / "connections.yml"
    p.write_text(p.read_text() + text)
    merge(repo)


def tokens(text: str) -> None:
    local.write_private(local.env_file(), text)


# The stack's own keys as `run_up(Docker(), typed=["mul_1", "ghp_1", ""])` decides them: the default pack's rows give
# them to the watch under their own names (STK-3321).
OWN = {"MULTICA_TOKEN": "mul_1", "GITHUB_TOKEN": "ghp_1"}


def carried() -> dict[str, str]:
    return local.read_env_file(stack() / up_cli.CONNECTIONS_ENV)


def env_file(service: str) -> dict[str, str]:
    return local.read_env_file(stack() / local.carried_services()[service])


def mounted() -> list[str]:
    return yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"]["mandately"].get("volumes", [])


# --- (i), (ii): only what the rules' connections declare -------------------------------------------------------------
def test_the_chats_webhook_the_rules_name_reaches_the_watch_and_nothing_else_from_the_tokens_file(ruled, capsys):
    """B21: `notify.webhook: GOOGLE_CHAT_ALERTS_WEBHOOK` stopped every pass, as compose gave the watch no such name."""
    turn_on(ruled, "notify:\n  kind: googlechat\n  webhook: GOOGLE_CHAT_ALERTS_WEBHOOK\n  writes: true\n")
    tokens(f"GOOGLE_CHAT_ALERTS_WEBHOOK={WEBHOOK}\nOTHER_SECRET=s3cret\nSENTRY_AUTH_TOKEN=sntrys_x\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_GOOGLECHAT_GOOGLE_CHAT_ALERTS_WEBHOOK": WEBHOOK}   # no sentry in the rules
    assert (stack() / up_cli.CONNECTIONS_ENV).stat().st_mode & 0o777 == 0o600
    compose = yaml.safe_load((stack() / "compose.yml").read_text())["services"]["mandately"]
    assert compose["env_file"] == [{"path": up_cli.CONNECTIONS_ENV, "required": False}]
    assert not [k for k in compose["environment"] if "WEBHOOK" in k or k.startswith(("AWS_", "HCLOUD", "AZURE_"))]
    assert (f"The watch reads 1 variable of your connections from {up_cli._home(stack() / up_cli.CONNECTIONS_ENV)}, "
            "taken from the tokens file: MANDATELY_GOOGLECHAT_GOOGLE_CHAT_ALERTS_WEBHOOK.") in out
    assert "not0a0real0hook" not in out + "".join(capsys.readouterr()) + (stack() / ".env").read_text()
    out, _ = run_up(Docker(volume=True))
    assert "variable of your connections" not in out                       # unchanged: nothing said again
    environ = {**up_cli.watch_environ(), "GRAFANA_URL": "http://localhost:3000"}
    assert needs.kind_env("googlechat", environ)["GOOGLE_CHAT_ALERTS_WEBHOOK"] == WEBHOOK


def test_a_variable_outside_the_connections_prefix_is_never_carried(ruled):
    turn_on(ruled, "notify:\n  kind: googlechat\n  webhook: OTHER_SECRET\n  writes: true\n")
    tokens(f"OTHER_SECRET=s3cret\nGOOGLE_CHAT_WEBHOOK_URL={WEBHOOK}\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == OWN                    # the connection refuses the name, so nothing goes in its place


# --- (iii): the cloud's keys and the box key, from the declaration ---------------------------------------------------
def test_the_clouds_keys_and_the_box_key_reach_the_watch_from_the_declaration_and_the_key_is_never_read(
        ruled, monkeypatch, capsys):
    """STK-3042 B31, now by the one way: the keys in connections.env, the box key mounted at its own path."""
    from mandately.adapters import github
    stack_uid_is(monkeypatch, None)
    key = box_key(ruled.parent)
    turn_on(ruled, "cloud:\n  kind: aws\n  region: eu-central-1\n  writes: true\n")
    tokens(f"AWS_ACCESS_KEY_ID=AKIDEXAMPLE\nAWS_SECRET_ACCESS_KEY=wJalrEXAMPLEKEY\nHCLOUD_TOKEN=hc_x\n"
           f"MANDATELY_BOX_KEY={key}\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_AWS_AWS_ACCESS_KEY_ID": "AKIDEXAMPLE",
                         "MANDATELY_AWS_AWS_SECRET_ACCESS_KEY": "wJalrEXAMPLEKEY",
                         "MANDATELY_BOX_KEY": str(key.resolve())}            # no Hetzner: the rules name aws
    assert mounted() == [f"{key.resolve()}:{key.resolve()}:ro", f"{key.resolve()}.pub:{key.resolve()}.pub:ro"]
    assert f"The watch has the box key {key.resolve()}, mounted read-only." in out
    assert f"cannot read the box key {key}. Let them read it, and nobody else: setfacl -m u:10001:r {key}." in out
    seen = out + "".join(capsys.readouterr()) + (stack() / ".env").read_text() + (stack() / up_cli.OVERRIDE).read_text()
    assert "not0a0real0box0key" not in seen and "wJalrEXAMPLEKEY" not in out
    monkeypatch.setattr(github, "acl_users", lambda path: {github.STACK_UID: 0o4, -1: 0})   # setfacl -m u:10001:r
    out, _ = run_up(Docker(volume=True))
    assert "setfacl" not in out and "box key" not in out                   # nothing changed, nothing said again
    tokens("")                                                              # the keys taken out of the file
    key.unlink()
    run_up(Docker(volume=True))
    assert carried() == OWN and mounted() == []


def test_a_box_key_without_its_public_half_is_not_carried_and_says_how_to_make_the_pair(ruled):
    key = box_key(ruled.parent)
    key.with_name("mandately_boxes.pub").unlink()
    turn_on(ruled, "cloud:\n  kind: hetzner\n  writes: true\n")
    tokens(f"HCLOUD_TOKEN=hc_x\nMANDATELY_BOX_KEY={key}\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_HETZNER_HCLOUD_TOKEN": "hc_x"} and mounted() == []
    assert (f"The box key {key} has no {key}.pub beside it, so the watch starts no test box. Make the pair with "
            f"ssh-keygen -t ed25519 -N '' -f {key}, then run mand up again.") in out


def test_the_old_names_in_the_stacks_env_are_emptied(ruled):
    """B31's MANDATELY_CLOUD_* and box-key paths, B35's and B38's file lists: compose reads none of them now."""
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    old = {k: "x" for k in up_cli.LEGACY}
    up_cli.set_env(stack() / ".env", old)
    run_up(Docker(volume=True))
    e = local.read_env_file(stack() / ".env")
    assert {e[k] for k in up_cli.LEGACY} == {""}
    assert e.get("AWS_ACCESS_KEY_ID", "") == ""                            # the backup's names are left alone


# --- (iv): a declared variable the tokens file lacks -----------------------------------------------------------------
def test_a_variable_the_rules_connections_need_and_the_tokens_file_lacks_is_named(ruled):
    turn_on(ruled, "cloud:\n  kind: hetzner\n  writes: true\n")
    tokens("")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert (f"Your rules turn on a connection that reads HCLOUD_TOKEN, which {up_cli._home(local.env_file())} lacks, "
            "so the watch goes without it. Put it there, then run mand up again.") in out


# --- two connections that read one name, and the stack's own -------------------------------------------------------
def test_two_connections_that_read_one_name_each_get_their_own_value(ruled, monkeypatch):
    """The boxes' AWS login may not read the bill: aws_costs takes its own key under its own name."""
    turn_on(ruled, "cloud:\n  kind: aws\n  region: eu-central-1\n  writes: true\n"
                   "spend:\n  kind: aws_costs\n  budgets:\n    aws: '123456789012'\n")
    tokens("AWS_ACCESS_KEY_ID=AKIDBOXES\nAWS_SECRET_ACCESS_KEY=boxes-secret\n"
           "MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID=AKIDBILL\nMANDATELY_AWS_COSTS_AWS_SECRET_ACCESS_KEY=bill-secret\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    got = carried()
    assert (got["MANDATELY_AWS_AWS_ACCESS_KEY_ID"], got["MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID"]) == ("AKIDBOXES",
                                                                                                      "AKIDBILL")
    environ = up_cli.watch_environ()
    assert needs.kind_env("aws_costs", environ)["AWS_SECRET_ACCESS_KEY"] == "bill-secret"
    assert needs.kind_env("aws", environ)["AWS_SECRET_ACCESS_KEY"] == "boxes-secret"
    assert "AWS_ACCESS_KEY_ID" not in needs.kind_env("hetzner", environ)    # a connection reads its own alone


def test_the_alerts_grafana_reads_its_own_address_not_the_stacks_grafana(monkeypatch):
    """The stack's watch has GRAFANA_URL, the stack's own Grafana; a grafana alerts source in the stack reads yours."""
    monkeypatch.setenv("GRAFANA_URL", "http://localhost:3000")
    monkeypatch.setenv("MANDATELY_GRAFANA_GRAFANA_URL", "https://wexby.grafana.net")
    monkeypatch.setenv("MANDATELY_GRAFANA_GRAFANA_TOKEN", "glsa_not0real")
    monkeypatch.delenv("GRAFANA_TOKEN", raising=False)
    source = local.build_adapter("alerts", {"kind": "grafana", "url": "https://wexby.grafana.net"})
    assert type(source).__name__ == "GrafanaAlerts"


def test_the_board_and_git_credentials_go_as_the_stack_decided_them_by_the_default_rows(ruled):
    """STK-3321: the default pack's rows give the watch and the dashboards the stack's own keys, under their own names
    and as this run decided them: the token typed at the prompt, the tokens file's GITHUB_TOKEN only as a token of its
    own for the page's Test, and no App key without an App."""
    tokens("MULTICA_TOKEN=mul_x\nGITHUB_TOKEN=ghp_x\nMANDATELY_GITHUB_APP_KEY=/srv/app.pem\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_OWN_GITHUB_TOKEN": "ghp_x"}
    assert env_file("dashboards") == {"GITHUB_TOKEN": "ghp_1"}
    assert env_file("grafana") == {}
    compose = yaml.safe_load((stack() / "compose.yml").read_text())["services"]
    for service in ("mandately", "dashboards"):             # compose's own lines would win over the env file
        assert not {"GITHUB_TOKEN", "MULTICA_TOKEN", "MANDATELY_OWN_GITHUB_TOKEN", "MANDATELY_GITHUB_APP_ID",
                    "MANDATELY_ZONE_CLONES"} & set(compose[service]["environment"])


# --- files: the seats' keys and the people's board tokens -----------------------------------------------------------
def test_the_seats_keys_and_the_board_tokens_are_mounted_read_only_and_never_read(ruled, monkeypatch, capsys):
    """STK-3042 B35 and B38, now by the one way: the board connection declares both lists of files."""
    stack_uid_is(monkeypatch, None)
    home = ruled.parent
    ops, ann, gone = home / "seats" / "ops.token", home / "people" / "ann.token", home / "seats" / "lead.token"
    for f in (ops, ann):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("sk-not0a0real0key\n")
        f.chmod(0o600)
    tokens(f"MANDATELY_SEAT_TOKENS={ops}:{gone}\nMANDATELY_INBOX_TOKENS={ann}\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_SEAT_TOKENS": str(ops), "MANDATELY_INBOX_TOKENS": str(ann)}
    assert sorted(mounted()) == sorted([f"{ops}:{ops}:ro", f"{ann}:{ann}:ro"])
    svc = yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"]
    assert "volumes" not in svc["dashboards"]
    assert f"The watch has the seat's key in {ops}, mounted read-only." in out
    assert f"The watch has the board token in {ann}, mounted read-only." in out
    assert (f"cannot read the seat's key in {ops}. Let them read it, and nobody else: setfacl -m u:10001:r {ops}. "
            "Until then the watch lends no seat with it.") in out
    assert (f"MANDATELY_SEAT_TOKENS in {up_cli._home(local.env_file())} names {gone}, which is not a file on this "
            "server, so the watch lends no seat with it.") in out
    assert "not0a0real0key" not in out + "".join(capsys.readouterr()) + (stack() / ".env").read_text()
    tokens("")                                                              # taken out of the tokens file
    run_up(Docker(volume=True))
    assert carried() == OWN and mounted() == []


# --- outside a checkout of the rules ----------------------------------------------------------------------------------
def test_up_outside_a_checkout_of_the_rules_leaves_connections_env_and_its_mounts_as_they_were(ruled, monkeypatch):
    key = box_key(ruled.parent)
    turn_on(ruled, "cloud:\n  kind: hetzner\n  writes: true\n")
    tokens(f"HCLOUD_TOKEN=hc_x\nMANDATELY_BOX_KEY={key}\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    before, mounts = carried(), mounted()
    monkeypatch.chdir(ruled.parent)                                         # no rules here
    tokens("")
    out, _ = run_up(Docker(volume=True))
    assert carried() == before and mounted() == mounts and mounts
    assert (f"mand up ran outside a checkout of your rules, so mand up carried no connection's variables: "
            f"{up_cli._home(stack() / up_cli.CONNECTIONS_ENV)} keeps them as it had them.") in out


# --- (v): what mand up changes outside the stack is said before it is changed ---------------------------------------
def test_the_wake_hooks_file_is_named_before_it_is_written(tmp_path):
    said: list[str] = []

    class Wake:
        @staticmethod
        def settings_path(environ):
            return tmp_path / "settings.json"

        @staticmethod
        def install(path):
            said.append(f"WROTE {path}")
            return True

    class Schedule:
        @staticmethod
        def install_here(root, out):
            said.append("SCHEDULE")

    up_cli.install_here(tmp_path, said.append, Wake, Schedule)
    first = said.index(f"Next, outside the stack: the wake hook in {tmp_path / 'settings.json'}, and the schedule's "
                       "jobs on this machine.")
    assert first < said.index(f"WROTE {tmp_path / 'settings.json'}") < said.index("SCHEDULE")


def test_the_tokens_file_is_named_before_mand_up_writes_the_ledgers_address_there(machine):
    said: list[str] = []
    real = up_cli.set_env

    def set_env(path, changes):
        said.append(f"WROTE {path}")
        real(path, changes)

    values = {"MANDATELY_DB_PASSWORD": "pw", "POSTGRES_PORT": "5432"}
    up_cli.set_env, saved = set_env, up_cli.set_env
    try:
        assert up_cli.point_ledger(values, said.append)
    finally:
        up_cli.set_env = saved
    f = up_cli._home(local.env_file())
    assert said.index(f"Next, outside the stack: MANDATELY_LEDGER_URL in the tokens file {f}.") < said.index(
        f"WROTE {local.env_file()}")


# --- STK-3321: the keys' registry drives the one carrier -------------------------------------------------------------
def registry(repo: Path, text: str) -> None:
    """The team's keys.yml, merged on main."""
    (repo / ".mandately" / "keys.yml").write_text(text)
    merge(repo)


def test_a_key_row_held_by_the_watch_reaches_connections_env_and_nothing_else_does(ruled):
    """(i): a row `held_by: stack:mandately` carries its key into the watch's env file alone, under its own name when no
    connection reads it, and a connection's key without such a row reaches no service."""
    turn_on(ruled, "alerts:\n  - kind: sentry\n    org: wexby\n")
    registry(ruled, "keys:\n  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}\n  SENTRY_URL: {held_by: runner:build}\n"
                    "  SENTRY_RESOLVE_TOKEN: {held_by: stack:mandately}\n  PAGER_TOKEN: {held_by: stack:mandately}\n")
    p = ruled / ".mandately" / "zones.yml"
    p.write_text(p.read_text().replace("keys: []", "keys: [SENTRY_URL]"))
    merge(ruled)
    tokens("SENTRY_AUTH_TOKEN=sntrys_x\nSENTRY_URL=https://de.sentry.io\nSENTRY_RESOLVE_TOKEN=sntrys_w\n"
           "PAGER_TOKEN=pg_x\nOTHER_SECRET=s3cret\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == {**OWN, "MANDATELY_SENTRY_SENTRY_AUTH_TOKEN": "sntrys_x",
                         "MANDATELY_SENTRY_SENTRY_RESOLVE_TOKEN": "sntrys_w", "PAGER_TOKEN": "pg_x"}
    assert env_file("dashboards") == {"GITHUB_TOKEN": "ghp_1"} and env_file("grafana") == {}


def test_the_rows_say_which_service_holds_the_stacks_own_and_their_mounts_follow(ruled, machine):
    """(ii): the clones, the App, Grafana's secret and the GitHub token go where their rows say; a team's row moves
    one, and the lines and mounts are today's."""
    from mandately.adapters import github
    zone = machine / "zone" / "repos"
    zone.mkdir(parents=True)
    key = ruled.parent / "app.pem"
    key.write_text("-----BEGIN RSA PRIVATE KEY-----\nnot0a0real0key\n")
    key.chmod(0o600)
    tokens(f"MANDATELY_ZONE_CLONES={zone}\nMANDATELY_GITHUB_APP_ID=5702209\nMANDATELY_GITHUB_APP_KEY={key}\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    svc = yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"]
    assert svc["mandately"]["volumes"] == [f"{key}:{key}:ro", f"{zone}:{zone}:ro"]
    assert svc["mandately"]["group_add"] == [str(zone.stat().st_gid)]
    assert svc["dashboards"]["volumes"] == [f"{key}:{key}:ro"] and "group_add" not in svc["dashboards"]
    assert f"The watch lands what the Reviewer passes from the agents' clones in {zone}, which it reads only." in out
    assert f"The stack posts the merge check as Mandately's GitHub App 5702209, with the key in {key}." in out
    registry(ruled, "keys:\n  MANDATELY_ZONE_CLONES: {held_by: stack:dashboards}\n"
                    "  MANDATELY_GITHUB_APP_KEY: {held_by: stack:mandately}\n"
                    "  MANDATELY_GITHUB_APP_ID: {held_by: stack:mandately}\n")
    run_up(Docker(volume=True))
    svc = yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"]
    assert svc["dashboards"]["volumes"] == [f"{zone}:{zone}:ro"] and "group_add" in svc["dashboards"]
    assert svc["mandately"]["volumes"] == [f"{key}:{key}:ro"] and "group_add" not in svc["mandately"]
    assert set(env_file("dashboards")) == {"GITHUB_TOKEN", "MANDATELY_ZONE_CLONES"}
    assert github.APP_ID in carried()


def test_with_a_registry_a_datasource_secret_goes_to_grafana_only_by_its_row(ruled):
    from test_team_grafana import SALES, Networks, put
    put(ruled, {"datasources/sales.yml": SALES})
    registry(ruled, "keys:\n  OTHER_KEY: {held_by: stack:mandately}\n")
    tokens("SALES_RO_PASSWORD=ro-pw-1\nOTHER_KEY=x\n")
    out, _ = run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    assert env_file("grafana") == {}
    assert ("The datasource sales names SALES_RO_PASSWORD, which keys.yml holds for no stack:grafana, so it cannot "
            "sign in. Add `SALES_RO_PASSWORD: {held_by: stack:grafana}` to keys.yml by pull request.") in out
    registry(ruled, "keys:\n  OTHER_KEY: {held_by: stack:mandately}\n  SALES_RO_PASSWORD: {held_by: stack:grafana}\n")
    run_up(Networks(volume=True))
    assert env_file("grafana") == {"SALES_RO_PASSWORD": "ro-pw-1"} and "SALES_RO_PASSWORD" not in carried()


def test_a_key_the_stack_makes_is_never_carried_from_the_tokens_file(ruled):
    """STK-3860: a key the stack makes (the default pack's rows with `made`) goes into the stack's .env, made there, and
    into no service's env file, though the tokens file holds it and a team's row names it, as a team does for its
    product's POSTGRES_PASSWORD."""
    (ruled / ".mandately" / "keys.yml").write_text("keys:\n  POSTGRES_PASSWORD: {held_by: outside:product}\n"
                                                    "  MANDATELY_SESSION_KEY: {held_by: stack:mandately}\n")
    merge(ruled)
    tokens("POSTGRES_PASSWORD=from0tokens\nMANDATELY_DB_PASSWORD=from0tokens\nMANDATELY_SESSION_KEY=from0tokens\n"
           "GRAFANA_ADMIN_PASSWORD=from0tokens\nGRAFANA_DB_PASSWORD=from0tokens\n")
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert carried() == OWN
    assert env_file("dashboards") == {"GITHUB_TOKEN": "ghp_1"} and env_file("grafana") == {}
    e = local.read_env_file(stack() / ".env")
    from mandately.evidence import rotation
    assert all(e[k.name] and e[k.name] != "from0tokens" for k in rotation.made())
