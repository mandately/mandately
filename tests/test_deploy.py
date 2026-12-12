"""The central stack's files (deploy/): the compose file's rules, the settings it reads, the image pins and the timer.

The scripts' behaviour without Docker is tests/deploy_test.sh; the stack itself is the rehearsal's (deploy/rehearse.sh).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest
import yaml
from conftest import private_names

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
COMPOSE = yaml.safe_load((DEPLOY / "compose.yml").read_text())
SERVICES = COMPOSE["services"]
NAME = re.compile(r"^([A-Z_][A-Z0-9_]*)=(.*)$")


def env_example() -> dict[str, str]:
    return {m[1]: m[2] for line in (DEPLOY / ".env.example").read_text().splitlines() if (m := NAME.match(line))}


def interpolated(text: str) -> set[str]:
    """The names compose substitutes: ${NAME}, ${NAME:-default}, ${NAME:?message}."""
    return set(re.findall(r"\$\{([A-Z_][A-Z0-9_]*)", text))


def test_the_stack_is_postgres_hatchet_mandately_its_page_its_dashboards_and_grafana_under_one_project_name():
    assert COMPOSE["name"] == "mandately"
    assert set(SERVICES) == {"postgres", "hatchet", "mandately", "page", "dashboards", "grafana"}


@pytest.mark.parametrize("name", sorted(SERVICES))
def test_every_image_is_pinned_to_a_version(name):
    svc = SERVICES[name]
    if "image" not in svc:
        assert svc["build"]["dockerfile"] == "deploy/Dockerfile"        # built from this checkout
        return
    image = svc["image"]
    tag = image.rsplit(":", 1)[1] if ":" in image.rsplit("/", 1)[-1] else ""
    assert tag and tag != "latest" and re.search(r"\d", tag), f"{name}: {image} is not pinned to a version"


def test_the_images_the_scripts_and_the_dockerfile_use_are_pinned_too():
    froms = re.findall(r"^FROM\s+(\S+)", (DEPLOY / "Dockerfile").read_text(), re.M)
    assert froms and all(re.search(r":\d[\w.-]*$", f) for f in froms), froms
    aws = re.search(r"^AWS_CLI_IMAGE=(\S+)$", (DEPLOY / "lib.sh").read_text(), re.M)
    assert aws and re.search(r":\d+\.\d+\.\d+$", aws[1]), "the AWS CLI image is not pinned"


def test_the_image_points_openssl_at_the_system_roots_it_installs():
    text = (DEPLOY / "Dockerfile").read_text()      # psycopg's own OpenSSL misses them for sslrootcert=system
    assert "ca-certificates" in text
    assert re.search(r"^ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates\.crt$", text, re.M)


@pytest.mark.parametrize("name", sorted(SERVICES))
def test_every_service_has_a_healthcheck_and_a_named_volume(name):
    svc = SERVICES[name]
    assert svc.get("healthcheck", {}).get("test"), f"{name} has no healthcheck"
    named = {v.split(":", 1)[0] for v in svc.get("volumes", []) if not v.startswith((".", "/", "${"))}
    assert named and named <= set(COMPOSE["volumes"]), f"{name} keeps its data in no named volume"


def test_every_published_port_is_on_loopback_and_postgres_only_for_mand_on_this_server():
    """Postgres is published so every `mand` on the server reads the stack's ledger (STK-3013), on 127.0.0.1 only."""
    assert SERVICES["postgres"]["ports"] == ["127.0.0.1:${POSTGRES_PORT:-5432}:5432"]
    for name, svc in SERVICES.items():
        for p in svc.get("ports", []):
            assert str(p).startswith("127.0.0.1:"), f"{name} publishes {p} beyond this server"
            assert name == "postgres" or not str(p).endswith(":5432"), f"{name} publishes Postgres"


def test_the_rehearsal_publishes_every_port_of_its_own_so_it_runs_beside_the_live_stack():
    """load_env keeps only what rehearse.sh exported, so a published port it leaves out comes from the live .env and
    the copy's `up` fails with 'port is already allocated' (the Reviewer's finding on STK-2681, POSTGRES_PORT)."""
    published = {}
    for svc in SERVICES.values():
        for p in svc.get("ports", []):
            m = re.fullmatch(r"127\.0\.0\.1:\$\{([A-Z_][A-Z0-9_]*_PORT):-(\d+)\}:\d+", str(p))
            assert m, f"{p} publishes a port the rehearsal cannot move"
            published[m[1]] = int(m[2])
    assert set(published) == {"POSTGRES_PORT", "HATCHET_PORT", "HATCHET_GRPC_PORT", "GRAFANA_PORT", "MANDATELY_PORT"}
    script = (DEPLOY / "rehearse.sh").read_text()
    before_env = script[:script.index('load_env "$DEPLOY_DIR/.env"')]
    exported = {k: int(v) for line in before_env.splitlines() if line.startswith("export ")
                for k, v in re.findall(r"\b([A-Z_]+_PORT)=(\d+)\b", line)}
    assert set(published) <= set(exported), f"rehearse.sh leaves {set(published) - set(exported)} to the live .env"
    ports = [exported[k] for k in published]
    assert len(set(ports)) == len(ports) and not set(ports) & set(published.values()), ports


def test_postgres_is_the_major_version_hatchet_documents():
    assert re.fullmatch(r"postgres:15\.\d+-bookworm", SERVICES["postgres"]["image"]), SERVICES["postgres"]["image"]


def test_hatchet_queues_on_postgres_alone():
    env = SERVICES["hatchet"]["environment"]
    assert env["SERVER_MSGQUEUE_KIND"] == "postgres"
    assert env["DATABASE_URL"].startswith("postgresql://hatchet:") and "@postgres:5432/hatchet" in env["DATABASE_URL"]
    assert "hatchet_config:/config" in SERVICES["hatchet"]["volumes"]       # its keys, which the backup copies


def test_the_watch_and_the_dashboards_keep_the_ledger_in_the_mandately_database():
    """STK-2958: both open the ledger through MANDATELY_LEDGER_URL, as the mandately role, with the password from the
    .env; the healthcheck asks `mand` where the ledger lives instead of opening a SQLite file."""
    for name in ("mandately", "dashboards"):
        url = SERVICES[name]["environment"]["MANDATELY_LEDGER_URL"]
        assert url == "postgresql://mandately:${MANDATELY_DB_PASSWORD}@postgres:5432/mandately?sslmode=disable", name
    assert SERVICES["mandately"]["healthcheck"]["test"] == [      # healthy while it waits for the rules, and while it
        "CMD-SHELL",                                              # passes (STK-3202), at the cadence the watch wrote
        "[ -f /state/waiting-watch ] || mand ledger --state /state --watched"]                          # (STK-3309)
    assert "ledger.db" not in yaml.safe_dump(SERVICES["mandately"]["healthcheck"])


def test_no_file_of_the_stack_states_a_watch_cadence_of_its_own():
    """STK-3309: the stack's watch passes at schedule.yml's `watch` cadence, and its healthcheck reads the one the watch
    wrote; no setting beside it (MANDATELY_WATCH_EVERY was 5 minutes while the schedule said every minute)."""
    from mandately import cli
    files = [f for f in DEPLOY.rglob("*") if f.is_file()]
    assert files and not [f.name for f in files if b"WATCH_EVERY" in f.read_bytes()]
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["watch", "--every", "5m"])
    assert cli.parser().parse_args(["ledger", "--watched"]).watched is True


def test_no_file_of_the_stack_states_a_dashboards_cadence_of_its_own():
    """STK-3366: the stack's dashboards write at schedule.yml's `dashboards` cadence, as the watch passes at its own; no
    setting beside it (MANDATELY_DASHBOARDS_EVERY and `mand dashboards --every`, both 15m, while the schedule had no
    dashboards job)."""
    from mandately import cli
    files = [f for f in DEPLOY.rglob("*") if f.is_file()]
    assert files and not [f.name for f in files if b"DASHBOARDS_EVERY" in f.read_bytes()]
    assert SERVICES["dashboards"]["command"] == ["dashboards"]
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["dashboards", "--every", "15m"])


def test_hatchet_makes_its_first_user_from_the_settings_never_the_docs_default():
    env = SERVICES["hatchet"]["environment"]
    assert env["ADMIN_EMAIL"].startswith("${HATCHET_ADMIN_EMAIL:?")
    assert env["ADMIN_PASSWORD"].startswith("${HATCHET_ADMIN_PASSWORD:?")
    assert "Admin123" not in (DEPLOY / "README.md").read_text()


def test_every_setting_the_stack_reads_is_named_in_env_example_and_none_has_a_value():
    names = env_example()
    used = interpolated((DEPLOY / "compose.yml").read_text())
    scripts = "\n".join((DEPLOY / f).read_text() for f in ("backup.sh", "restore.sh", "lib.sh"))
    used |= set(re.findall(r"\b((?:BACKUP|AWS)_[A-Z0-9_]+)\b", scripts)) - {"AWS_CLI_IMAGE"}
    assert used - set(names) == set(), "read but not in .env.example"
    assert set(names) - used == set(), "in .env.example but read by nothing"
    assert {k: v for k, v in names.items() if v} == {}, "a value is written into .env.example"


def test_the_env_file_and_the_build_context_keep_secrets_out():
    assert ".env" in (DEPLOY / ".gitignore").read_text().split()
    ignore = (DEPLOY / "Dockerfile.dockerignore").read_text().split()
    assert "*" in ignore and not [e for e in ignore if e.startswith("!") and ".env" in e]
    copied = re.findall(r"^COPY\s+(.+?)\s+\S+$", (DEPLOY / "Dockerfile").read_text(), re.M)
    assert all(".env" not in c for c in copied)


def test_the_postgres_init_script_makes_both_databases_with_their_own_roles():
    text = (DEPLOY / "postgres-init.sh").read_text()
    assert '"hatchet:${HATCHET_DB_PASSWORD:?}"' in text and '"mandately:${MANDATELY_DB_PASSWORD:?}"' in text
    assert "CREATE DATABASE :\"name\" OWNER :\"name\"" in text
    assert "./postgres-init.sh:/docker-entrypoint-initdb.d/" in " ".join(SERVICES["postgres"]["volumes"])


def test_the_backup_runs_nightly_at_0230_utc_by_timer_and_by_cron():
    assert "OnCalendar=*-*-* 02:30:00 UTC" in (DEPLOY / "mandately-backup.timer").read_text()
    assert "Persistent=true" in (DEPLOY / "mandately-backup.timer").read_text()
    assert "ExecStart=/opt/mandately/deploy/backup.sh" in (DEPLOY / "mandately-backup.service").read_text()
    cron = [l for l in (DEPLOY / "mandately-backup.cron").read_text().splitlines() if l and not l.startswith("#")]
    assert cron == ["30 2 * * * root /opt/mandately/deploy/backup.sh >>/var/log/mandately-backup.log 2>&1"]


def test_the_backup_encrypts_before_upload_and_the_restore_checks_before_it_writes():
    backup = (DEPLOY / "backup.sh").read_text()
    assert backup.index("BACKUP_S3_URI is set but BACKUP_GPG_KEY is not") < backup.index("dump_counted")
    assert "upload_guard" in (DEPLOY / "lib.sh").read_text().split("upload() {", 1)[1]
    restore = (DEPLOY / "restore.sh").read_text()
    assert restore.index("differs from the manifest") < restore.index("pg_restore -U")
    assert restore.index("already holds data") < restore.index("pg_restore -U")
    assert "--no-owner --no-acl" in restore


def test_the_restore_stops_the_whole_stack_so_no_service_writes_while_it_replaces_the_data():
    """A service left running reconnects to the recreated database (the page makes the ledger's tables) and writes to
    /state, so pg_restore --exit-on-error fails after --replace already dropped the old data. The restore stops every
    service rather than a list of names, which would miss the next service added to compose.yml."""
    restore = (DEPLOY / "restore.sh").read_text()
    stop = "dc stop >/dev/null 2>&1 || true\ndc up -d --wait postgres\n"
    assert stop in restore and restore.index(stop) < restore.index("DROP DATABASE")


def test_the_backup_counts_tables_in_the_dumps_snapshot_and_the_restore_checks_that_count():
    lib = (DEPLOY / "lib.sh").read_text()
    counted = lib.split("dump_counted() {", 1)[1].split("\n}\n", 1)[0]
    assert "pg_export_snapshot()" in counted and '--snapshot="\\$SNAPSHOT"' in counted and "${TABLES_SQL}" in counted
    assert 'table_count() { psql_q "$1" "$TABLES_SQL"; }' in lib
    assert '"$(cat "$work/$db.tables")"' in (DEPLOY / "backup.sh").read_text()
    restore = (DEPLOY / "restore.sh").read_text()
    assert 'want=$(manifest_tables "$work/manifest.json" "$db")' in restore and "have=$(table_count" in restore
    assert not any("toc_tables" in (DEPLOY / f).read_text() for f in ("lib.sh", "backup.sh", "restore.sh"))


def test_the_readme_says_how_to_install_back_up_and_restore():
    text = (DEPLOY / "README.md").read_text()
    for heading in ("## Install", "## Backups", "## Restore", "## Upgrades"):
        assert heading in text, heading


@pytest.mark.parametrize("path", sorted(p.name for p in DEPLOY.iterdir() if p.is_file()))
def test_every_file_in_deploy_is_general_since_it_is_published(path):
    text = (DEPLOY / path).read_text()
    assert not private_names(text) and not re.search(r"hetzner|\bstk-\d+", text, re.I), \
        f"{path} names something of ours"
    assert "\u2014" not in text, f"{path} has an em-dash"


def test_the_entrypoint_gives_every_verb_that_keeps_state_the_stacks_state_folder():
    """A verb that takes `--state` and runs without it reads an empty folder in the container: on the rehearsal stack
    `mand upgrade` said "Nothing to migrate" beside a real ledger (STK-2697, 2026-11-07)."""
    from mandately import cli
    sub = next(a for a in cli.parser()._actions if isinstance(a, argparse._SubParsersAction))
    sub.fill(*sub.choices)                      # each verb's options, which it gets once it is chosen (STK-3765)
    takes_state = {verb for verb, p in sub.choices.items() if any("--state" in a.option_strings for a in p._actions)}
    given: set[str] = set()
    for m in re.finditer(r"^\s*([a-z| ]+)\)\s*(?:\n\s*)?exec mand -C \"\$repo\" \S+ --state /state",
                         (DEPLOY / "entrypoint.sh").read_text(), re.M):
        given |= {v.strip() for v in m.group(1).split("|")}
    assert takes_state and given == takes_state


def test_the_entrypoint_waits_for_the_rules_on_main_and_starts_the_baseline_with_the_watch():
    """STK-3080: one `mand up` starts all five services; the watch and the dashboards wait, healthy, for the rules."""
    text = (DEPLOY / "entrypoint.sh").read_text()
    assert "origin/$branch:.mandately/people.yml" in text and "/state/waiting-$verb" in text
    assert "origin/main" not in text and "ls-remote --symref origin HEAD" in text
    assert "baseline --state /state --if-none" in text
    assert "waiting-dashboards" in SERVICES["dashboards"]["healthcheck"]["test"][-1]


def rendered(name: str, env: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """A service's environment and its bind mounts (target: source) as docker compose fills them in from a .env:
    ${NAME}, ${NAME:-default} and ${NAME:+alternative}."""
    def fill(text: str) -> str:
        def one(m: re.Match) -> str:
            v, op, word = env.get(m[1], ""), m[2], m[3] or ""
            return (v or word) if op == ":-" else (word if v else "") if op == ":+" else v
        return re.sub(r"\$\{([A-Z_][A-Z0-9_]*)(?:(:-|:\+|:\?)([^}]*))?\}", one, text)
    svc = SERVICES[name]
    environment = {k: fill(str(v)) for k, v in svc["environment"].items()}
    mounts = {}
    for v in svc.get("volumes", []):
        source, target = fill(v).rsplit(":ro", 1)[0].split(":", 1)
        if source.startswith("/"):
            mounts[target] = source
    return environment, mounts


APP_ENV = {"MANDATELY_GITHUB_APP_ID": "5702209", "MANDATELY_GITHUB_APP_KEY": "/home/ann/.config/mandately/app.pem",
           "MANDATELY_GITHUB_APP_INSTALLATION": "77", "GITHUB_TOKEN": "ghp_stack"}


STACK_OWN = {"GITHUB_TOKEN", "MULTICA_TOKEN", "MANDATELY_OWN_GITHUB_TOKEN", "MANDATELY_ZONE_CLONES",
             "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION"}


@pytest.mark.parametrize("name", ["mandately", "dashboards"])
def test_the_app_reaches_every_service_that_reads_github_by_its_rows_and_its_env_file(name):
    """STK-3202: the watch posts the merge check as the App, so the dashboards read GitHub as it too. STK-3321: by the
    default pack's rows, into each service's env file, which compose names; compose lists none of the stack's own keys,
    as a line there would win over the env file."""
    from mandately.cli import local
    from mandately.evidence import rotation
    rows = rotation.defaults()
    for k in ("GITHUB_TOKEN", "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY",
              "MANDATELY_GITHUB_APP_INSTALLATION"):
        assert f"stack:{name}" in rows.row(k).held_by, k
    assert SERVICES[name]["env_file"] == [{"path": local.carried_services(COMPOSE)[name], "required": False}]
    env, mounts = rendered(name, APP_ENV)
    assert not STACK_OWN & set(env) and not any("github_app_key" in t for t in mounts)


BOX_ENV = {"AWS_ACCESS_KEY_ID": "AKIDBACKUP", "AWS_SECRET_ACCESS_KEY": "backup-only"}     # the backup's S3 keys


def test_the_watch_gets_its_connections_secrets_from_connections_env_alone_with_the_box_host_keys_in_its_state():
    """B31, B35, B38 by the one way (cli/up.py `carry`): compose lists no connection's variable and mounts
    no key of a connection's; the watch alone reads connections.env, which mand up writes, and the override mounts each
    file it names. The host key the Minter keeps for each box goes in the state volume, which it may write."""
    env, mounts = rendered("mandately", BOX_ENV)
    assert SERVICES["mandately"]["env_file"] == [{"path": "connections.env", "required": False}]
    assert env["MANDATELY_BOX_HOSTS"] == "/state/box-hosts"
    assert "AWS_ACCESS_KEY_ID" not in env                                  # the backup's keys never reach the watch
    listed = set(SERVICES["mandately"]["environment"])
    assert not listed & {"AWS_SECRET_ACCESS_KEY", "HCLOUD_TOKEN", "AZURE_CLIENT_SECRET", "MANDATELY_BOX_KEY",
                         "MANDATELY_INBOX_TOKENS", "MANDATELY_SEAT_TOKENS"}
    assert not any("box_key" in target for target in mounts)
    from mandately.cli import local
    assert local.carried_services(COMPOSE) == {"mandately": "connections.env", "dashboards": "dashboards.env",
                                               "grafana": "grafana.env"} == local.ENV_FILES   # STK-3321: each one's own


def test_every_service_that_holds_the_github_token_holds_the_app_too():
    from mandately.evidence import rotation
    rows = rotation.defaults()
    for holder in rows.row("GITHUB_TOKEN").held_by:
        assert {"MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION"} <= {
            k.name for k in rows.held(holder)}, holder
    for name, svc in SERVICES.items():
        assert not STACK_OWN & set(svc.get("environment") or {}), name


def test_the_watch_in_the_stack_posts_as_the_app_and_says_so(tmp_path, monkeypatch):
    """A watch built from the stack's environment makes the App's connection, not a token's, and Integrations' GitHub
    card and `mand ready` name the App as the merge check's source (STK-3167's lines)."""
    from mandately.adapters import github
    from mandately.cli import integrations
    key = tmp_path / "app.pem"
    key.write_text("-----BEGIN RSA PRIVATE KEY-----\n")
    key.chmod(0o600)
    env, _ = rendered("mandately", {})
    env = {**APP_ENV, "MANDATELY_GITHUB_APP_KEY": str(key), **env}      # connections.env, under compose's own lines
    inside = env                                                         # the key mounted at its own path (STK-3321)
    seen = []

    def transport(method, url, headers, body):
        seen.append(url)
        raise AssertionError("no call while the watch is built")
    forge = github.GitHubForge(repos=["wexby/api"], env=inside, transport=transport)
    assert isinstance(forge.app, github.GitHubApp) and forge.app.installation == "77" and seen == []
    assert integrations.github_source(env) == integrations.APP
    card = integrations._status("github_app", None, None, {}, source=integrations.github_source(env), repos=[],
                                environ=env, links={}, control_issue=None, incidents=0, boxes=0)
    assert card == ("Connected", "Mandately's own name on the merge check", None)
    token_only = {"GITHUB_TOKEN": "ghp_stack", **rendered("mandately", {})[0]}
    assert github.GitHubForge(repos=["wexby/api"], env=token_only, transport=transport).app is None
    assert integrations.github_source(token_only) == integrations.OWN
