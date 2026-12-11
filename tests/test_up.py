"""`mand up` (STK-2681): Mandately's central stack from the installed package alone, beside the team's own Multica.

The agent containers and CI have no Docker, so `docker` is faked: these tests hold what `mand up` writes and asks
docker for. A real `docker compose up` next to a self-hosted Multica is the clean-box rehearsal's (STK-2807).
"""
from __future__ import annotations

import base64
import json
import os
import pty
import select
import shutil
import stat
import subprocess
import sys
import time
import tomllib
import zipfile
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

import pytest
import yaml

from mandately import cli
from mandately.cli import local, ready
from mandately.cli import schedule as schedule_cli
from mandately.cli import up as up_cli
from mandately.core.ledger import SCHEMA_VERSION, Row, SQLiteLedger, Transition
from mandately.core import token_choice
from test_ledger_store import stand  # noqa: F401  (a fixture: Postgres played by a SQLite file per URL)
from test_ready import ORDER, env, rules, team  # noqa: F401  (team is a fixture)

ROOT = Path(__file__).resolve().parents[1]
MULTICA_PS = "multica-backend-1\tghcr.io/multica-ai/multica-backend:v0.6.2\tmultica\n"
HATCHET_TOKEN = "eyJhbGciOiJFUzI1NiIsImtpZCI6IndvcmtlciJ9.eyJzdWIiOiI3MDdkMDg1NSJ9.c2lnbmVk"   # a JWT's shape
MULTICA_NET = {"Networks": {"multica_default": {"IPAddress": "172.18.0.3"}},
               "Ports": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}}


def done(argv, code=0, out="", err=""):
    return subprocess.CompletedProcess(argv, code, out, err)


class Docker:
    """docker as `mand up` and `mand ready` ask it: a self-hosted Multica or none, the ports its containers publish,
    whether the stack's database volume is there."""

    def __init__(self, multica=False, ports="", volume=False, refused=False, ps=None, backend=MULTICA_PS,
                 token=HATCHET_TOKEN):
        self.multica, self.ports, self.volume, self.refused, self.ps = multica, ports, volume, refused, ps
        self.backend, self.token = backend, token
        self.calls: list[list[str]] = []
        self.started: list[list[str]] = []

    def run(self, argv):
        self.calls.append(argv)
        a = argv[1:]
        if a[:1] == ["version"]:
            return done(argv, 1, "", "permission denied while trying to connect to the Docker daemon socket") \
                if self.refused else done(argv, 0, "29.9.3\n")
        if a[:2] == ["compose", "version"]:
            return done(argv, 0, "Docker Compose version v2.40.0\n")
        if a[:1] == ["ps"] and "label=com.docker.compose.service=backend" in a:
            return done(argv, 0, self.backend if self.multica else "")
        if a[:1] == ["ps"]:
            return done(argv, 0, self.ports)
        if a[:1] == ["inspect"]:
            return done(argv, 0, json.dumps(MULTICA_NET) + "\n")
        if a[:2] == ["volume", "ls"]:
            return done(argv, 0, "mandately_postgres_data\n" if self.volume else "")
        if a[:1] == ["compose"] and "ps" in a:
            return done(argv, 0, self.ps or "")
        if a[:1] == ["compose"] and "exec" in a and a[a.index("exec"):][:3] == ["exec", "-T", "hatchet"]:
            return done(argv, 0, self.token + "\n") if self.token else done(argv, 1, "", "tenant not found\n")
        raise AssertionError(f"unexpected docker call: {argv}")

    def stream(self, argv):
        self.started.append(argv)
        self.volume = True              # compose made the stack's volumes
        return 0


@pytest.fixture(scope="session")
def wheel(tmp_path_factory) -> Path:
    """The wheel of this checkout, built from a copy so the build leaves nothing in the repository."""
    tree = tmp_path_factory.mktemp("tree")
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(ROOT / name, tree / name)
    for name in ("src", "deploy"):
        shutil.copytree(ROOT / name, tree / name, ignore=shutil.ignore_patterns("__pycache__", ".env"))
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run([sys.executable, "-m", "pip", "wheel", str(tree), "--no-deps", "--quiet", "-w", str(out)],
                   check=True)
    return next(out.glob("mandately-*.whl"))


@pytest.fixture(scope="session")
def installed(wheel, tmp_path_factory) -> Path:
    """The wheel unpacked as pip installs it: `mandately/` beside its `.dist-info`."""
    site = tmp_path_factory.mktemp("site")
    zipfile.ZipFile(wheel).extractall(site)
    return site


def dist_of(site: Path):
    return next(metadata.distributions(path=[str(site)]))


@pytest.fixture
def machine(tmp_path, monkeypatch, installed):
    """A server: its own home, no tokens in the environment, mand installed from the wheel."""
    for k in ("MULTICA_TOKEN", "MULTICA_SERVER_URL", "MULTICA_APP_URL", "GITHUB_TOKEN", "GH_TOKEN",
              "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home" / ".local" / "share" / "mandately"))
    monkeypatch.chdir(tmp_path)                     # not a checkout: the rules repository is given
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home" / ".claude"))     # the wake hook goes in this user's
    monkeypatch.setattr(schedule_cli, "install_here", lambda root, out: True)       # the schedule is not made here
    monkeypatch.setattr(local, "package_dir", lambda: installed / "mandately")
    monkeypatch.setattr(up_cli.metadata, "distribution", lambda name: dist_of(installed))
    monkeypatch.setattr(up_cli, "has_psycopg", lambda: True)    # the agent containers and CI have none
    monkeypatch.setattr(up_cli, "gh_token", lambda: "")          # no gh sign-in, unless a test signs in
    monkeypatch.setenv("MANDATELY_LEDGER_URL", "")      # so a URL a verb loads from the tokens file goes after the test
    monkeypatch.delenv("MANDATELY_LEDGER_URL")
    return tmp_path


def run_up(docker, typed=(), busy=(), extra=()):
    """`mand up` with docker faked; (what it printed, what each hidden prompt asked)."""
    lines, asked, typed = [], [], list(typed)

    def secret(prompt):
        asked.append(prompt)
        return typed.pop(0) if typed else ""

    def ask(prompt):
        raise AssertionError(f"asked in the open: {prompt}")

    args = cli.parser().parse_args(["up", "--rules-repo", "https://github.com/wexby/api.git",
                                    "--admin-email", "ann@wexby.test", *extra])
    io = up_cli.Io(run=docker.run, stream=docker.stream, secret=secret, ask=ask, out=lines.append,
                   free=lambda port: port not in busy)
    assert up_cli.cmd_up(args, io) == 0
    cli.ending(args)                                # as `mand up` ends, in cli `main`
    return "\n".join(lines), asked


def stack() -> Path:
    return up_cli.stack_dir()


# --- the package -------------------------------------------------------------------------------------------------
def test_the_package_list_names_every_package_in_src():
    listed = set(tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["packages"])
    found = {".".join(p.parent.relative_to(ROOT / "src").parts) for p in (ROOT / "src").rglob("__init__.py")}
    assert found <= listed, f"a package pyproject.toml leaves out of the wheel: {sorted(found - listed)}"
    assert "mandately.stack" in listed


def test_the_wheel_carries_the_stack_and_its_image_builds_from_the_installed_package(wheel, installed, tmp_path):
    names = set(zipfile.ZipFile(wheel).namelist())
    tree = [f"{t}/{f.relative_to(ROOT / 'deploy' / t)}" for t in up_cli.TREES for f in (ROOT / "deploy" / t).rglob("*")
            if f.is_file()]
    for f in (*up_cli.FILES, *up_cli.IMAGE_FILES, *tree):
        assert f"mandately/stack/{f}" in names, f"the wheel lacks {f}"
    assert not [n for n in names if n.startswith("mandately/stack/") and n.endswith(("/.env", "/.gitignore"))]

    # The image's build context, from the unpacked wheel alone, builds a wheel of its own with the same package.
    src = local.source(installed / "mandately")
    assert src == installed / "mandately" / "stack"
    image = tmp_path / "image"
    up_cli.write_image(image, src, installed / "mandately", dist_of(installed))
    ignore = (image / "deploy" / "Dockerfile.dockerignore").read_text().split()
    for kept in (e[1:].rstrip("/") for e in ignore if e.startswith("!")):
        assert (image / kept).exists(), f"deploy/Dockerfile copies {kept}, and the context lacks it"
    assert not (image / "src" / "mandately" / "stack").exists()
    out = tmp_path / "built"
    subprocess.run([sys.executable, "-m", "pip", "wheel", str(image), "--no-deps", "--quiet", "-w", str(out)],
                   check=True)
    built = zipfile.ZipFile(next(out.glob("mandately-*.whl")))
    have = set(built.namelist())
    assert {"mandately/cli/__init__.py", "mandately/packs/default/people.yml", "mandately/admin/app/index.html"} <= have
    meta = next(n for n in have if n.endswith(".dist-info/METADATA"))
    text = built.read(meta).decode()
    assert "Requires-Dist: PyYAML>=6" in text and 'extra == "postgres"' in text
    points = built.read(meta.replace("METADATA", "entry_points.txt")).decode()
    assert "mand = mandately.cli:main" in points


# --- Multica on the same server ----------------------------------------------------------------------------------
def test_it_finds_a_self_hosted_multica_by_its_backend_and_its_network():
    m = up_cli.find_multica(Docker(multica=True).run)
    assert m == up_cli.Multica("multica", "multica-backend-1", "multica_default", 8080)
    assert m.url == "http://backend:8080"                   # its service, as every container on its network reaches it


def test_without_multica_on_the_server_it_finds_none():
    assert up_cli.find_multica(Docker().run) is None
    other = Docker(multica=True, backend="api-backend-1\tacme/backend:2\tacme\n")    # another project's backend
    assert up_cli.find_multica(other.run) is None


def test_it_keeps_off_taken_ports_and_never_gives_two_services_one_port():
    taken = up_cli.docker_ports(Docker(ports="127.0.0.1:3000->3000/tcp\n127.0.0.1:8080->8080/tcp\n").run)
    assert taken == {3000, 8080}
    assert up_cli.pick_port(3000, taken, lambda p: True) == 3001
    assert up_cli.pick_port(3000, taken, lambda p: p != 3001) == 3002          # a bind says 3001 is held too
    assert up_cli.pick_port(8888, taken, lambda p: True) == 8888


def test_the_override_joins_multicas_network_and_reaches_its_own_postgres_by_a_name_multica_lacks():
    m = up_cli.Multica("multica", "multica-backend-1", "multica_default", 8080)
    doc = yaml.safe_load(up_cli.override(m))
    assert doc["networks"] == {"multica": {"name": "multica_default", "external": True}}
    svc = doc["services"]
    assert svc["mandately"]["networks"] == ["default", "multica"]
    assert svc["page"] == svc["mandately"]                  # the page, apart from the watch, holds what it holds
    assert svc["postgres"]["networks"] == {"default": {"aliases": ["mandately-postgres"]}}
    assert "@mandately-postgres:5432/mandately" in svc["mandately"]["environment"]["MANDATELY_LEDGER_URL"]
    assert "networks" not in svc["dashboards"] and "networks" not in svc.get("hatchet", {})
    assert {svc[s]["build"]["context"] for s in ("mandately", "dashboards")} == {"./image"}
    alone = yaml.safe_load(up_cli.override(None))
    assert "networks" not in alone and set(alone["services"]) == {"mandately", "page", "dashboards"}


# --- mand up -----------------------------------------------------------------------------------------------------
def test_up_beside_a_self_hosted_multica_writes_the_stack_and_starts_it(machine):
    docker = Docker(multica=True, ports="127.0.0.1:3000->3000/tcp, 127.0.0.1:8080->8080/tcp\n")
    out, asked = run_up(docker, typed=["mul_typed", "ghp_typed", ""])
    d = stack()
    assert (d / "compose.yml").read_text() == (ROOT / "deploy" / "compose.yml").read_text()
    assert (d / "grafana" / "dashboards" / "headline.json").is_file()
    assert (d / "image" / "deploy" / "Dockerfile").is_file() and (d / "image" / "pyproject.toml").is_file()
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
    assert stat.S_IMODE((d / "postgres-init.sh").stat().st_mode) == 0o755
    assert stat.S_IMODE((d / "grafana" / "provisioning").stat().st_mode) == 0o755      # grafana reads its mount

    e = local.read_env_file(d / ".env")
    assert stat.S_IMODE((d / ".env").stat().st_mode) == 0o600
    assert e["GRAFANA_PORT"] == "3001" and e["GRAFANA_URL"] == "http://localhost:3001"      # Multica's web has 3000
    assert e["HATCHET_PORT"] == "8888" and e["HATCHET_URL"] == "http://localhost:8888"
    assert e["POSTGRES_PORT"] == "5432"
    assert e["MULTICA_SERVER_URL"] == "http://backend:8080"
    assert e["MULTICA_TOKEN"] == "mul_typed" and e["GITHUB_TOKEN"] == "ghp_typed"
    assert e["MANDATELY_RULES_REPO"] == "https://github.com/wexby/api.git"
    for k in up_cli.passwords():
        assert len(e[k]) == 48 and e[k].isalnum()
    pw = e["HATCHET_ADMIN_PASSWORD"]
    assert 8 <= len(pw) <= 64 and pw.isalnum() and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
    assert e["HATCHET_ADMIN_EMAIL"] == "ann@wexby.test" and e["GRAFANA_ADMIN_PASSWORD"]
    text = (d / ".env").read_text()
    assert text.startswith(up_cli.ENV_HEADER) and "Copy this file" not in text
    assert set(e) >= set(local.read_env_file(ROOT / "deploy" / ".env.example"))     # every setting, with its comment

    assert len(asked) == 3 and "Multica token" in asked[0] and "GitHub token" in asked[1] and "Claude" in asked[2]
    [argv] = docker.started
    assert argv[:2] == ["docker", "compose"] and argv[-10:] == ["up", "-d", "--build", "--wait", *up_cli.SERVICES]
    assert argv[argv.index("-f") + 3] == str(d / "compose.override.yml")
    # Multica's own project only read: every other call reads, and the one that starts names the stack's folder only
    assert {c[1] for c in docker.calls} <= {"version", "compose", "ps", "inspect", "volume"}
    composed = [c for c in docker.calls if c[1] == "compose"]
    assert composed[0] == ["docker", "compose", "version"]
    assert all(c[3] == str(d) and "exec" in c for c in composed[1:])     # the stack's Hatchet, for the worker's token
    assert argv[3] == str(d) and "-p" not in argv and "--project-name" not in argv
    assert "joins its network multica_default" in out and "Port 3000 is taken, so Grafana listens on 3001." in out
    assert "ssh -L 8780:127.0.0.1:8780 -L 3001:127.0.0.1:3001 -L 8888:127.0.0.1:8888 you@" in out
    assert "visit http://localhost:8780 and sign in with your Multica token" in out


def test_a_typed_secret_reaches_only_the_env_file(machine, capsys):
    docker = Docker()
    out, _ = run_up(docker, typed=["mul_s3cret-board", "ghp_s3cret-git", "sk-ant-s3cret"])
    seen = out + "".join(capsys.readouterr()) + json.dumps(docker.calls + docker.started)
    for s in ("mul_s3cret-board", "ghp_s3cret-git", "sk-ant-s3cret"):
        assert s not in seen
    assert local.read_env_file(stack() / ".env")["GITHUB_TOKEN"] == "ghp_s3cret-git"
    tokens = local.env_file()
    assert local.read_env_file(tokens)["ANTHROPIC_API_KEY"] == "sk-ant-s3cret"      # for mand runner start
    assert stat.S_IMODE(tokens.stat().st_mode) == 0o600
    assert "ANTHROPIC_API_KEY" not in local.read_env_file(stack() / ".env")


def test_tokens_in_the_tokens_file_are_used_without_a_prompt(machine, monkeypatch):
    monkeypatch.setenv("MULTICA_TOKEN", "mul_filed")
    monkeypatch.setenv("GH_TOKEN", "ghp_filed")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-filed")
    monkeypatch.setenv("MULTICA_SERVER_URL", "https://multica.wexby.test")
    out, asked = run_up(Docker())
    assert asked == []
    e = local.read_env_file(stack() / ".env")
    assert (e["MULTICA_TOKEN"], e["GITHUB_TOKEN"]) == ("mul_filed", "ghp_filed")
    assert e["MULTICA_SERVER_URL"] == "https://multica.wexby.test"
    assert "No Multica runs on this server, so the stack joins no network." in out
    assert "networks" not in yaml.safe_load((stack() / "compose.override.yml").read_text())


def test_with_no_github_token_the_stack_runs_on_the_gh_sign_in_and_takes_its_new_token(machine, monkeypatch, capsys):
    """Day one on the gh sign-in (STK-3079): no GitHub token is asked for; the stack's is the sign-in's, marked so for
    Integrations' GitHub card, and a later run takes the sign-in's new token after gh auth login again."""
    from mandately.cli import integrations
    monkeypatch.setattr(up_cli, "gh_token", lambda: "gho_signin0one")
    out, asked = run_up(Docker(), typed=["mul_1", ""])
    assert [a for a in asked if "GitHub" in a] == []
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.SOURCE]) == ("gho_signin0one", up_cli.GH)
    assert "Mandately's reads and posts use your gh sign-in." in out
    assert integrations.github_source(e, local.env_file()) == integrations.GH_SIGNIN
    monkeypatch.setattr(up_cli, "gh_token", lambda: "gho_signin0two")
    out2, _ = run_up(Docker(volume=True))
    assert local.read_env_file(stack() / ".env")["GITHUB_TOKEN"] == "gho_signin0two"
    seen = out + out2 + "".join(capsys.readouterr())
    assert "gho_signin0one" not in seen and "gho_signin0two" not in seen


def test_the_address_people_open_multica_at_reaches_the_stack(machine, monkeypatch):
    monkeypatch.setenv("MULTICA_APP_URL", "http://localhost:3000")         # mand start writes it in the tokens file
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert local.read_env_file(stack() / ".env")["MULTICA_APP_URL"] == "http://localhost:3000"


def test_a_github_token_in_the_tokens_file_wins_over_the_gh_sign_in(machine, monkeypatch):
    monkeypatch.setattr(up_cli, "gh_token", lambda: "gho_signin")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_filed")
    run_up(Docker(), typed=["mul_1", ""])
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e.get(up_cli.SOURCE, "")) == ("ghp_filed", "")


OWN_TOKEN = "github_pat_11OWN0secret0value0never0shown"


def test_use_its_own_token_after_the_gh_sign_in_drops_the_sign_ins_mark(machine, stand, monkeypatch):
    from mandately.cli import integrations
    monkeypatch.setattr(up_cli, "gh_token", lambda: "gho_signin")
    run_up(Docker(), typed=["mul_1", ""])
    url = up_cli.ledger_url(local.read_env_file(stack() / ".env"))
    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": OWN_TOKEN})
    run_up(Docker(volume=True))
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.SOURCE]) == ("gho_signin", up_cli.GH)
    assert integrations.github_source(e, local.env_file()) == integrations.GH_SIGNIN
    led = stand.Ledger(url)
    token_choice.choose(led, "ann@wexby.test", "Ann Smith", "wexby-bot", datetime.now(timezone.utc))
    led.close()
    run_up(Docker(volume=True))
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.SOURCE]) == (OWN_TOKEN, "")
    assert integrations.github_source(e, local.env_file()) == integrations.OWN


def test_use_its_own_token_moves_the_stack_once_an_owner_chose_it_and_never_shows_it(machine, stand, capsys):
    from mandately.cli import integrations
    run_up(Docker(), typed=["mul_1", "ghp_signin", ""])                 # day one: the sign-in's token
    e = local.read_env_file(stack() / ".env")
    url = up_cli.ledger_url(e)
    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": OWN_TOKEN})          # a token of its own, in the tokens file

    docker = Docker(volume=True)
    out, asked = run_up(docker)                                           # brought to the stack, for the page's Test
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.OWN]) == ("ghp_signin", OWN_TOKEN)
    home = up_cli._home(local.env_file())
    assert (f"A GitHub token of Mandately's own is in {home}. To use it, test it on Integrations' GitHub card and "
            "choose Use its own token there. Then run mand up again.") in out
    assert [a for a in asked if "Claude" not in a] == []
    first = (stack() / ".env").read_text()
    assert run_up(Docker(volume=True))[0].count("A GitHub token of Mandately's own") == 1
    assert (stack() / ".env").read_text() == first                        # no choice yet: nothing replaced

    led = stand.Ledger(url)                                               # an owner's Use its own token, on the page
    token_choice.choose(led, "ann@wexby.test", "Ann Smith", "wexby-bot", datetime.now(timezone.utc))
    led.close()
    docker = Docker(volume=True)
    out, _ = run_up(docker)
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.OWN]) == (OWN_TOKEN, "")
    assert (f"Mandately's posts and reads now use its own GitHub token, from {home}, as Ann Smith chose. Your "
            "agents' pushes stay on your sign-in.") in out
    assert len(docker.started) == 1                                       # compose up restarts the watch on it
    led = stand.Ledger(url)
    c = token_choice.chosen(led)
    assert c["state"] == "done" and c["done"]
    assert OWN_TOKEN not in json.dumps(led.marks(""))
    led.close()
    seen = out + "".join(capsys.readouterr()) + json.dumps(docker.calls + docker.started)
    assert OWN_TOKEN not in seen and "ghp_signin" not in seen

    out, _ = run_up(Docker(volume=True))                                  # done: a later run keeps it
    assert "GitHub token" not in out and local.read_env_file(stack() / ".env")["GITHUB_TOKEN"] == OWN_TOKEN


def test_a_token_changed_after_the_choice_waits_for_a_new_test_and_choice(machine, stand):
    from mandately.cli import integrations
    run_up(Docker(), typed=["mul_1", "ghp_signin", ""])
    url = up_cli.ledger_url(local.read_env_file(stack() / ".env"))
    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": OWN_TOKEN})
    run_up(Docker(volume=True))
    led = stand.Ledger(url)
    token_choice.choose(led, "ann@wexby.test", "Ann Smith", "wexby-bot", datetime.now(timezone.utc))
    led.close()
    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": "github_pat_other"})     # changed after Ann tested and chose
    out, _ = run_up(Docker(volume=True))
    e = local.read_env_file(stack() / ".env")
    assert (e["GITHUB_TOKEN"], e[up_cli.OWN]) == ("ghp_signin", "github_pat_other")
    led = stand.Ledger(url)
    c = token_choice.chosen(led)
    led.close()
    assert c["state"] == "dropped" and c["why"] == (f"The token in {up_cli._home(local.env_file())} changed after Ann "
                                                    "Smith chose it. Test it, then use it again.")
    assert "To use it, test it on Integrations' GitHub card" in out

    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": "ghp_signin"})           # the file names the stack's own again
    run_up(Docker(volume=True))
    assert local.read_env_file(stack() / ".env")[up_cli.OWN] == ""            # nothing waits any more


def test_a_stack_whose_ledger_is_down_keeps_the_token_waiting(machine):
    local.env_file().parent.mkdir(parents=True, exist_ok=True)
    up_cli.set_env(local.env_file(), {"GITHUB_TOKEN": OWN_TOKEN})

    def down(url):
        raise OSError("connection refused")

    have = {"GITHUB_TOKEN": "ghp_signin", "POSTGRES_PORT": "5432", "MANDATELY_DB_PASSWORD": "pw"}
    new: dict[str, str] = {}
    lines, after = up_cli.switch_token(have, new, up_cli.Io(ledger=down))
    assert new == {up_cli.OWN: OWN_TOKEN} and after is None
    assert lines[0].startswith("A GitHub token of Mandately's own is in ")


def test_a_second_run_keeps_the_env_and_asks_nothing(machine):
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    first = (stack() / ".env").read_text()
    (stack() / "backup-key.asc").write_text("a key the person put there\n")
    docker = Docker(volume=True, ports="127.0.0.1:3000->3000/tcp\n")       # its own Grafana holds 3000 now
    out, asked = run_up(docker)
    assert (stack() / ".env").read_text() == first
    assert [a for a in asked if "Claude" not in a] == []                    # only the skipped Claude key, again
    assert (stack() / "backup-key.asc").is_file()
    assert "Port 3000 is taken" not in out and len(docker.started) == 1


def test_a_database_without_its_passwords_stops_it_before_anything_is_written(machine):
    with pytest.raises(local.CliError, match="lacks POSTGRES_PASSWORD"):
        run_up(Docker(volume=True))
    assert not (stack() / ".env").exists()


def test_a_docker_that_refuses_this_user_says_how_to_join_its_group(machine):
    with pytest.raises(local.CliError, match="usermod -aG docker"):
        run_up(Docker(refused=True))


def test_one_run_starts_all_six_services_whether_or_not_the_rules_are_on_main(machine, monkeypatch):
    """The watch, the page and the dashboards wait for the rules themselves (deploy/entrypoint.sh, cli/watch.py
    `cmd_page`), so `mand up` runs once."""
    docker = Docker()
    out, _ = run_up(docker, typed=["mul_1", "ghp_1"])
    assert docker.started[0][-6:] == ["postgres", "hatchet", "mandately", "page", "dashboards", "grafana"]
    assert "wait: " not in out and "sign in with your Multica token" in out
    assert "start by themselves" in out and "run mand up again" not in out


def test_up_stop_stops_the_six_services_keeps_their_data_and_up_starts_them_again(machine):
    """`mand up --stop`, which Settings > Setup check names beside `mand up`: docker compose stop, never down, so the
    volumes and the stack's folder stay as they were; with no stack here, it says how to start one."""
    docker, lines = Docker(), []
    io = up_cli.Io(run=docker.run, stream=docker.stream, out=lines.append)
    args = cli.parser().parse_args(["up", "--stop"])
    with pytest.raises(local.CliError, match=r"No stack in .+ to stop\. To start one, run mand up\."):
        up_cli.cmd_up(args, io)
    assert docker.started == []
    run_up(docker, typed=["mul_1", "ghp_1"])
    files = sorted(p.relative_to(stack()) for p in stack().rglob("*"))
    assert up_cli.cmd_up(args, io) == 0
    assert docker.started[-1][-7:] == ["stop", "postgres", "hatchet", "mandately", "page", "dashboards", "grafana"]
    assert not [a for a in docker.started if "down" in a]
    assert sorted(p.relative_to(stack()) for p in stack().rglob("*")) == files      # nothing written or removed
    assert lines[-1] == ("Mandately's stack in ~/.local/share/mandately/stack is stopped, its data kept. To start it "
                         "again, run mand up.")


def test_up_adds_the_wake_hook_and_installs_the_schedule_on_its_own_machine(machine, monkeypatch, team):
    monkeypatch.setattr(up_cli.local, "repo_root", lambda start: team)
    seen = []
    monkeypatch.setattr(schedule_cli, "install_here", lambda root, out: seen.append(root) or out("Installed 9 jobs."))
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1"])
    from mandately.cli import wake
    assert wake.installed(wake.settings_path(os.environ))
    assert "Added the wake hook" in out and seen == [team] and "Installed 9 jobs." in out
    again, _ = run_up(Docker(), typed=[])
    assert "The wake hook is in" in again and "Added the wake hook" not in again       # once


def test_up_goes_on_when_the_wake_settings_are_not_valid_json(machine, monkeypatch):
    from mandately.cli import wake
    path = wake.settings_path(os.environ)
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1"])
    assert "The wake hook is not installed" in out and "mand wake install" in out
    assert path.read_text() == "{not json"


def test_up_ends_with_the_first_missing_piece_of_mand_ready(machine, monkeypatch, team):
    monkeypatch.setattr(up_cli.local, "repo_root", lambda start: team)
    said = []
    monkeypatch.setattr(ready, "ending", lambda root, state, out: (said.append(root), out("First missing: the daemon.")))
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1"])
    assert said == [team] and out.splitlines()[-1] == "First missing: the daemon."


# --- one ledger and one watch on the server (STK-3013) -------------------------------------------------------------
def test_postgres_moves_off_a_taken_port_like_grafana_and_hatchet(machine):
    out, _ = run_up(Docker(ports="0.0.0.0:5432->5432/tcp\n"), typed=["mul_1", "ghp_1", ""])    # Multica's postgres
    assert local.read_env_file(stack() / ".env")["POSTGRES_PORT"] == "5433"
    assert "Port 5432 is taken, so Postgres listens on 5433." in out
    assert "@127.0.0.1:5433/mandately" in local.read_env_file(local.env_file())["MANDATELY_LEDGER_URL"]


def test_up_points_every_mand_here_at_the_stacks_ledger_and_a_later_verb_opens_it(machine, stand, capsys):
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    e = local.read_env_file(stack() / ".env")
    url = f"postgresql://mandately:{e['MANDATELY_DB_PASSWORD']}@127.0.0.1:5432/mandately?sslmode=disable"
    tokens = local.env_file()
    assert local.read_env_file(tokens)["MANDATELY_LEDGER_URL"] == url
    assert stat.S_IMODE(tokens.stat().st_mode) == 0o600
    assert "Every mand on this server now reads the stack's ledger, at 127.0.0.1:5432" in out
    assert e["MANDATELY_DB_PASSWORD"] not in out

    stand.Ledger(url).close()                           # the stack's watch made its ledger
    capsys.readouterr()
    assert "MANDATELY_LEDGER_URL" not in os.environ
    assert cli.main(["ledger", "--state", str(machine / "state")]) == 0         # loads the tokens file, as every verb
    said = capsys.readouterr().out
    assert said.startswith("The ledger is postgresql://mandately:[redacted:url-password]@127.0.0.1:5432/mandately")
    assert not (machine / "state" / "ledger.db").exists()


def test_a_stack_that_could_not_start_leaves_every_mand_on_the_ledger_it_had(machine):
    docker = Docker()
    docker.stream = lambda argv: 1
    with pytest.raises(local.CliError, match="could not start the stack"):
        run_up(docker, typed=["mul_1", "ghp_1", ""])
    assert "MANDATELY_LEDGER_URL" not in local.read_env_file(local.env_file())


def test_a_second_run_never_rewrites_a_ledger_url_in_use(machine):
    tokens = local.env_file()
    tokens.parent.mkdir(parents=True, exist_ok=True)
    local.write_private(tokens, "GITHUB_TOKEN=ghp_1\nMANDATELY_LEDGER_URL=postgresql://ours@db.wexby.test/ledger\n")
    out, _ = run_up(Docker(), typed=["mul_1", ""])
    assert local.read_env_file(tokens)["MANDATELY_LEDGER_URL"] == "postgresql://ours@db.wexby.test/ledger"
    assert "names another ledger in MANDATELY_LEDGER_URL, so mand up leaves it" in out
    local.write_private(tokens, "")
    run_up(Docker(volume=True))
    first = tokens.read_text()
    run_up(Docker(volume=True))
    assert tokens.read_text() == first and first.count("MANDATELY_LEDGER_URL=") == 1


def test_a_sqlite_ledger_on_this_server_is_copied_into_the_stacks_once_before_the_watch_starts(machine, team, stand,
                                                                                               monkeypatch):
    monkeypatch.chdir(team)                             # mand up in the checkout: its state folder holds the file
    state = local.state_dir(team)
    at = datetime(2026, 11, 2, 9, tzinfo=timezone.utc)
    old = SQLiteLedger(local.ledger_file(state))
    old.put(Row("board:WX-1", "request", "todo", at, at))
    old.record(Transition("board:WX-1", at, "todo", "ann", "person"))
    old.db.close()
    docker = Docker()
    out, _ = run_up(docker, typed=["mul_1", "ghp_1", ""])
    assert [a[-2:] for a in docker.started] == [["--wait", "postgres"], list(up_cli.SERVICES[-2:])]
    assert stand.copies == 1 and "Copied the ledger in" in out and "1 row, 1 transition" in out
    url = local.read_env_file(local.env_file())["MANDATELY_LEDGER_URL"]
    led = stand.Ledger(url)
    assert [r.id for r in led.rows()] == ["board:WX-1"] and led.marks(local.COPIED)
    led.close()
    assert stand.opened == stand.closed
    out, _ = run_up(Docker(volume=True))
    assert stand.copies == 1 and "Copied" not in out and "not copied" not in out           # once
    assert local.ledger_file(state).is_file()           # kept as it was; nothing opens it with the URL set


def test_without_psycopg_it_stops_before_anything_starts(machine, monkeypatch):
    monkeypatch.setattr(up_cli, "has_psycopg", lambda: False)
    docker = Docker()
    with pytest.raises(local.CliError, match=r"pipx inject mandately 'psycopg\[binary\]'"):
        run_up(docker)
    assert docker.started == [] and not stack().exists()


def test_schedule_install_on_a_stack_server_installs_no_watch(machine, team, stand, monkeypatch, capsys):
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    rules(team)
    calls, units = [], machine / "units"
    monkeypatch.setattr(schedule_cli, "unit_dir", lambda: units)
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: True)
    monkeypatch.setattr(schedule_cli, "session_dir", lambda: None)
    monkeypatch.setattr(schedule_cli, "_linger_off", lambda: False)
    monkeypatch.setattr(schedule_cli, "_run", lambda argv: calls.append(argv) or done(argv))
    capsys.readouterr()
    assert cli.main(["-C", str(team), "schedule", "install"]) == 0
    out = capsys.readouterr().out
    assert ("Mandately's stack on this server runs the watch, baseline and dashboards jobs, so this schedule leaves "
            "them out.") in out                                      # the dashboards job too (STK-3366)
    names = {f.name for f in units.iterdir()}
    assert not {"mandately-watch.timer", "mandately-baseline.timer", "mandately-dashboards.timer"} & names
    assert "mandately-report.timer" in names
    enable = next(c for c in calls if c[2:4] == ["enable", "--now"])
    assert "mandately-watch.timer" not in enable

    assert cli.main(["-C", str(team), "schedule", "--list"]) == 0
    assert "`mand watch --once`, run by Mandately's stack on this server." in capsys.readouterr().out


def test_the_queue_and_hatchet_leave_the_watch_to_the_stack(machine, team, monkeypatch, capsys):
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    rules(team)
    ran = []
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: ran.append(argv[1]) or 0)
    monkeypatch.setenv("MANDATELY_LEDGER_URL", "")      # the queue's own marks, in a SQLite file here
    assert cli.main(["-C", str(team), "schedule", "--once"]) == 0
    assert "watch" not in ran and "dashboards" not in ran and "report" in ran
    assert "leaves them out" in capsys.readouterr().out

    from mandately.adapters import hatchet
    started = []

    class Hatchet:
        def __init__(self, *a, **k):
            pass

        def start(self, jobs):
            started.extend(j.name for j in jobs if j.runnable)
            return started

        def serve(self):
            pass
    monkeypatch.setattr(hatchet, "HatchetScheduler", Hatchet)
    assert cli.main(["-C", str(team), "schedule", "--with", "hatchet"]) == 0
    assert "watch" not in started and "dashboards" not in started and "report" in started


def test_up_stops_a_watch_timer_an_earlier_install_left(machine, team, monkeypatch):
    units = machine / "units"
    monkeypatch.setattr(schedule_cli, "unit_dir", lambda: units)
    units.mkdir()
    for job, cmd in (("watch", "mand watch --once"), ("report", "mand report")):
        (units / f"mandately-{job}.service").write_text(f"[Service]\nWorkingDirectory={team}\nExecStart=/usr/bin/{cmd}\n")
        (units / f"mandately-{job}.timer").write_text("[Timer]\nOnCalendar=minutely\n")
    calls = []
    monkeypatch.setattr(schedule_cli, "_run", lambda argv: calls.append(argv) or done(argv))
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert ["systemctl", "--user", "disable", "--now", "mandately-watch.timer"] in calls
    assert sorted(f.name for f in units.iterdir()) == ["mandately-report.service", "mandately-report.timer"]
    assert "Stopped the schedule's watch timer: the stack runs it now." in out


def test_mand_ready_counts_the_stacks_watch_on_a_stack_server(team, tmp_path):
    rules(team)
    ok = ("ok", "5 services healthy in ~/.local/share/mandately/stack, and every mand here reads its ledger", "")
    e = env(tmp_path, installed=None)
    e.stack = lambda: ok
    by = {p.key: p for p in ready.check(team, tmp_path / "state", e)}
    assert by["schedule"].state == "missing" and by["schedule"].detail == (
        "nothing runs your other jobs on this machine; the stack runs the watch")
    assert "leaves the watch to the stack" in by["schedule"].fix
    e = env(tmp_path)
    e.stack = lambda: ok
    by = {p.key: p for p in ready.check(team, tmp_path / "state", e)}
    assert by["schedule"].state == "ok" and by["schedule"].detail.endswith("; the stack runs the watch")


def just_now(url):
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def test_mand_ready_finds_a_stack_whose_ledger_mand_here_does_not_read(machine):
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    rows = [{"Service": s, "State": "running", "Health": "healthy"} for s in up_cli.SERVICES]
    healthy = Docker(ps=json.dumps(rows)).run
    assert up_cli.status(healthy, passed=just_now)[0] == "ok"
    tokens = local.env_file()
    local.write_private(tokens, "MANDATELY_LEDGER_URL=postgresql://ours@db.wexby.test/ledger\n")
    state, detail, fix = up_cli.status(healthy)
    assert state == "missing" and "names another ledger" in detail and fix.startswith("Take MANDATELY_LEDGER_URL out")
    local.write_private(tokens, "")
    state, detail, fix = up_cli.status(healthy)
    assert state == "missing" and "not the stack's" in detail and fix.startswith("Run mand up again")


# --- a hidden prompt ---------------------------------------------------------------------------------------------
def test_a_hidden_prompt_never_shows_what_is_typed():
    """On a real terminal: the prompt shows, the typed token does not."""
    code = "from mandately.cli import up; v = up.hidden('Token: '); print('read', len(v), 'characters')"
    pid, fd = pty.fork()
    if pid == 0:                                                            # the child: mand's prompt on a terminal
        os.environ["PYTHONPATH"] = str(ROOT / "src")
        os.execv(sys.executable, [sys.executable, "-c", code])
    seen, sent, until = b"", False, time.monotonic() + 30
    while time.monotonic() < until:
        ready_fds, _, _ = select.select([fd], [], [], 0.5)
        if ready_fds:
            try:
                chunk = os.read(fd, 1024)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
        if not sent and b"Token: " in seen:
            os.write(fd, b"ghp_typed-at-the-prompt\n")
            sent = True
    os.waitpid(pid, 0)
    text = seen.decode(errors="replace")
    assert "Token: " in text and "read 23 characters" in text
    assert "ghp_typed-at-the-prompt" not in text


def test_mand_up_writes_the_page_session_key_once_keeps_it_and_never_shows_it(machine, capsys):
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    key = local.read_env_file(stack() / ".env")["MANDATELY_SESSION_KEY"]
    assert len(base64.urlsafe_b64decode(key)) == 32                # Fernet's form (cli.signin)
    again, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert local.read_env_file(stack() / ".env")["MANDATELY_SESSION_KEY"] == key     # a new one signs everyone out
    assert key not in out + again + "".join(capsys.readouterr())


# --- mand init and mand ready ------------------------------------------------------------------------------------
def test_after_init_a_stack_on_this_machine_hears_the_next_step(machine, team):
    said: list[str] = []
    up_cli.after_init(team, said.append)
    assert said == []                                                       # no stack: nothing to say
    d = stack()
    d.mkdir(parents=True)
    local.write_private(d / ".env", "MANDATELY_RULES_REPO=\nPOSTGRES_PASSWORD=kept\n")
    up_cli.after_init(team, said.append)
    assert said and "start by themselves" in said[0] and "run mand up again" not in said[0]
    assert local.read_env_file(d / ".env")["POSTGRES_PASSWORD"] == "kept"


def test_mand_ready_reads_the_stack_mand_up_set_up(machine):
    assert up_cli.status(Docker().run) is None                              # none here: no line at all
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    rows = [{"Service": s, "State": "running", "Health": "healthy"} for s in up_cli.SERVICES]
    assert up_cli.status(Docker(ps="\n".join(json.dumps(r) for r in rows)).run, passed=just_now)[0] == "ok"
    rows[2]["State"], rows[3]["Health"] = "restarting", "unhealthy"
    state, detail, fix = up_cli.status(Docker(ps=json.dumps(rows)).run)
    assert state == "missing" and detail.startswith("mandately and page are not running and healthy")
    assert "mand up" in fix


def test_the_stack_is_checked_after_git_fetch_and_before_the_agents_tools(team, tmp_path):
    rules(team)
    e = env(tmp_path)
    e.stack = lambda: ("missing", "mandately is not running and healthy", "Run mand up.")
    pieces = ready.check(team, tmp_path / "state", e)
    keys = [p.key for p in pieces]
    assert keys == ORDER[:ORDER.index("tools")] + ["stack"] + ORDER[ORDER.index("tools"):]
    assert ready.text(pieces).endswith("First missing: Mandately's stack. Run mand up.")


# --- STK-3019: the watch reaches Multica, and ready reads the watch, not the containers ----------------------------
def test_the_watch_gets_multicas_address_on_its_network_not_the_hosts_loopback(machine, monkeypatch):
    """The rehearsal from nothing: every watch pass failed, "connection refused", because the stack's watch had the
    host's MULTICA_SERVER_URL, a loopback address, which inside its container is the container. The .env gets
    Multica's service name, a loopback one there is replaced, and docker compose runs without the host's copy in its
    environment (compose takes its own environment's value over the .env's)."""
    seen = []
    docker = Docker(multica=True, ports="127.0.0.1:8080->8080/tcp\n")
    docker.stream = lambda argv: seen.append(os.environ.get("MULTICA_SERVER_URL")) or 0
    monkeypatch.setenv("MULTICA_SERVER_URL", "http://127.0.0.1:8080")       # the host's mand, from its tokens file
    run_up(docker, typed=["mul_1", "ghp_1", ""])
    assert local.read_env_file(stack() / ".env")["MULTICA_SERVER_URL"] == "http://backend:8080"
    assert seen and set(seen) == {None}                                      # not in compose's environment
    assert os.environ["MULTICA_SERVER_URL"] == "http://127.0.0.1:8080"       # the host's mand keeps it
    env = stack() / ".env"
    env.write_text(env.read_text().replace("http://backend:8080", "http://localhost:8080"))
    run_up(docker)
    assert local.read_env_file(env)["MULTICA_SERVER_URL"] == "http://backend:8080"     # an earlier loopback, replaced
    env.write_text(env.read_text().replace("http://backend:8080", "https://board.wexby.test"))
    run_up(docker)
    assert local.read_env_file(env)["MULTICA_SERVER_URL"] == "https://board.wexby.test"  # a person's own, kept


def test_ready_says_the_stack_is_ok_only_when_its_watch_passed(machine):
    """The rehearsal's ready said "5 services healthy" while every watch pass failed: it reads the watch's last pass
    from the stack's ledger."""
    from datetime import datetime, timedelta, timezone
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    rows = [{"Service": s, "State": "running", "Health": "healthy"} for s in up_cli.SERVICES]
    healthy = Docker(ps=json.dumps(rows)).run
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    state, detail, fix, reason = up_cli.status(healthy, passed=lambda url: None, now=now)
    assert state == "missing" and detail.endswith("and the watch has not passed yet")
    assert "docker compose logs mandately" in fix and reason == up_cli.FIRST_PASS     # mand start waits on it
    state, detail, _ = up_cli.status(healthy, passed=lambda url: now - timedelta(hours=2), now=now)
    assert state == "missing" and "the watch last passed" in detail                 # no reason: nothing waits on it
    state, detail, _ = up_cli.status(healthy, passed=lambda url: now - timedelta(minutes=4), now=now)
    assert state == "ok" and "the watch passed at" in detail

    def unreachable(url):
        raise OSError("connection refused")
    state, detail, _ = up_cli.status(healthy, passed=unreachable, now=now)
    assert state == "unread" and "connection refused" in detail


# --- the schedule's Hatchet worker on this server (STK-3203) -------------------------------------------------------
def test_up_writes_the_hatchet_workers_settings_into_the_tokens_file_and_never_shows_the_token(machine):
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    tokens = local.read_env_file(local.env_file())
    assert tokens["HATCHET_CLIENT_TOKEN"] == HATCHET_TOKEN
    assert tokens["HATCHET_CLIENT_HOST_PORT"] == "127.0.0.1:7077"      # the token names hatchet:7077, the stack's
    assert tokens["HATCHET_CLIENT_TLS_STRATEGY"] == "none"
    assert stat.S_IMODE(local.env_file().stat().st_mode) == 0o600
    assert HATCHET_TOKEN not in out
    assert "reaches the stack's Hatchet at 127.0.0.1:7077" in out and "mand schedule install --with hatchet" in out
    assert local.read_env_file(stack() / ".env")["HATCHET_GRPC_PORT"] == "7077"
    assert set(local.HATCHET_KEYS) <= set(local.TOKEN_KEYS)        # a tmux session drops the shell's, reads the file


def test_up_asks_hatchet_for_the_token_as_its_docs_say_once_it_answers(machine):
    docker, order = Docker(), []
    stream, run = docker.stream, docker.run
    docker.stream = lambda argv: order.append("up") or stream(argv)
    docker.run = lambda argv: order.append("exec" if "exec" in argv else "read") or run(argv)
    run_up(docker, typed=["mul_1", "ghp_1", ""])
    assert order.index("exec") > order.index("up")                 # once compose waited for Hatchet's healthcheck
    [made] = [c for c in docker.calls if "exec" in c]
    assert made[made.index("exec"):] == ["exec", "-T", "hatchet", "/hatchet-admin", "token", "create", "--config",
                                         "/config", "--tenant-id", up_cli.HATCHET_TENANT, "--name", "mandately-worker",
                                         "--expiresIn", "87600h"]


def test_a_token_already_in_the_tokens_file_is_kept_with_its_address(machine):
    tokens = local.env_file()
    tokens.parent.mkdir(parents=True, exist_ok=True)
    local.write_private(tokens, "HATCHET_CLIENT_TOKEN=ours.of.old\nHATCHET_CLIENT_HOST_PORT=hatchet.wexby.test:443\n")
    docker = Docker()
    out, _ = run_up(docker, typed=["mul_1", "ghp_1", ""])
    have = local.read_env_file(tokens)
    assert have["HATCHET_CLIENT_TOKEN"] == "ours.of.old" and have["HATCHET_CLIENT_HOST_PORT"] == "hatchet.wexby.test:443"
    assert "HATCHET_CLIENT_TLS_STRATEGY" not in have
    assert not [c for c in docker.calls if "exec" in c] and "reaches the stack's Hatchet" not in out
    run_up(Docker(volume=True))                         # a second run: the one it wrote is kept too
    assert local.read_env_file(tokens)["HATCHET_CLIENT_TOKEN"] == "ours.of.old"


def test_a_hatchet_that_makes_no_token_leaves_the_file_and_says_so(machine):
    out, _ = run_up(Docker(token=""), typed=["mul_1", "ghp_1", ""])
    assert "HATCHET_CLIENT_TOKEN" not in local.read_env_file(local.env_file())
    assert "Hatchet made no token for a worker on this server (tenant not found)" in out
    out, _ = run_up(Docker(volume=True, token="Error: could not load config"))     # a message, never written
    assert "HATCHET_CLIENT_TOKEN" not in local.read_env_file(local.env_file())
    assert "Hatchet made no token" in out


def test_hatchets_port_for_workers_moves_off_a_taken_one(machine):
    out, _ = run_up(Docker(ports="0.0.0.0:7077->7077/tcp\n"), typed=["mul_1", "ghp_1", ""])
    assert local.read_env_file(stack() / ".env")["HATCHET_GRPC_PORT"] == "7078"
    assert local.read_env_file(local.env_file())["HATCHET_CLIENT_HOST_PORT"] == "127.0.0.1:7078"
    assert "Port 7077 is taken, so Hatchet's port for workers listens on 7078." in out


def test_up_starts_a_hatchet_worker_installed_before_it_again(machine, team, monkeypatch):
    units = machine / "units"
    monkeypatch.setattr(schedule_cli, "unit_dir", lambda: units)
    units.mkdir()
    (units / schedule_cli.WORKER).write_text(schedule_cli.worker_unit(str(team), "-/env", "/usr/bin/mand"))
    calls = []
    monkeypatch.setattr(schedule_cli, "_run", lambda argv: calls.append(argv) or done(argv))
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert ["systemctl", "--user", "restart", schedule_cli.WORKER] in calls
    assert not any(c[2:3] == ["disable"] for c in calls) and (units / schedule_cli.WORKER).is_file()
    assert "Started the schedule's Hatchet worker again, so it leaves the stack's jobs to the stack" in out


# --- Mandately's GitHub App on the stack (STK-3202) ----------------------------------------------------------------
def app_tokens(tmp_path: Path, **extra) -> Path:
    """Mandately's tokens file naming a GitHub App whose key is a file of this user's alone."""
    key = tmp_path / "home" / ".config" / "mandately" / "app.pem"
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text("-----BEGIN RSA PRIVATE KEY-----\nnot0a0real0key0and0never0copied\n")
    key.chmod(0o600)
    lines = {"MANDATELY_GITHUB_APP_ID": "5702209", "MANDATELY_GITHUB_APP_KEY": "~/.config/mandately/app.pem",
             "MANDATELY_GITHUB_APP_INSTALLATION": "77", **extra}
    local.write_private(local.env_file(), "".join(f"{k}={v}\n" for k, v in lines.items()))
    return key


APP_KEYS = ("MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION")


def held(service: str) -> dict[str, str]:
    """A service's env file, as the carrier wrote it from the keys' rows (STK-3321)."""
    return local.read_env_file(stack() / local.carried_services()[service])


def stack_uid_is(monkeypatch, name: str | None) -> None:
    """This server's account with the stack's uid (10001): `name`, or none when None. Other uids read the real pwd."""
    import pwd
    from mandately.adapters import github
    real = pwd.getpwuid

    def getpwuid(uid):
        if uid != github.STACK_UID:
            return real(uid)
        if name is None:
            raise KeyError(f"getpwuid(): uid not found: {uid}")
        return pwd.struct_passwd((name, "x", uid, uid, "", f"/home/{name}", "/bin/bash"))
    monkeypatch.setattr(up_cli.pwd, "getpwuid", getpwuid)


def test_up_carries_the_github_app_into_the_stack_by_its_keys_path_and_never_reads_the_key(machine, monkeypatch,
                                                                                           capsys):
    from mandately.adapters import github
    stack_uid_is(monkeypatch, None)
    key = app_tokens(machine)
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    app = {"MANDATELY_GITHUB_APP_ID": "5702209", "MANDATELY_GITHUB_APP_KEY": str(key.resolve()),
           "MANDATELY_GITHUB_APP_INSTALLATION": "77"}
    for service in ("mandately", "dashboards"):             # the default pack's rows: the watch's and the dashboards'
        assert {k: held(service).get(k) for k in APP_KEYS} == app
        assert held(service)["GITHUB_TOKEN"] == "ghp_1"     # kept: the stack's clone of the rules reads with it
        mounts = yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"][service]["volumes"]
        assert mounts == [f"{key.resolve()}:{key.resolve()}:ro"]
    assert {k: local.read_env_file(stack() / ".env").get(k, "") for k in APP_KEYS} == dict.fromkeys(APP_KEYS, "")
    assert held("grafana") == {}
    assert f"The stack posts the merge check as Mandately's GitHub App 5702209, with the key in {key.resolve()}." in out
    assert f"cannot read the App's key {key}. Let them read it, and nobody else: setfacl -m u:10001:r {key}." in out
    assert out.count("setfacl -m") == 1                     # one key, said once though two services hold it
    seen = out + "".join(capsys.readouterr()) + (stack() / ".env").read_text()
    assert "not0a0real0key" not in seen                       # named, never read
    monkeypatch.setattr(github, "acl_users", lambda path: {github.STACK_UID: 0o4, -1: 0})   # setfacl -m u:10001:r
    out, _ = run_up(Docker(volume=True))
    assert "setfacl" not in out and "posts the merge check as" not in out     # nothing changed, nothing said again


def test_up_never_says_to_grant_the_key_to_uid_10001_while_it_is_someones_account(machine, monkeypatch):
    """With LDAP or a second local user on uid 10001, setfacl -m u:10001:r would let that person read the App's key,
    and the App may write checks and settings: mand up names the account and asks for the uid to be freed first."""
    from mandately.adapters import github
    stack_uid_is(monkeypatch, "dana")
    key = app_tokens(machine)
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert "setfacl -m" not in out
    assert (f"cannot read the App's key {key}. On this server that uid is the account dana, so letting the services "
            "read it would let dana read it too. Give dana another uid first, until getent passwd 10001 prints "
            "nothing, then run mand up again. Until then the watch cannot reach GitHub." in out)
    monkeypatch.setattr(github, "acl_users", lambda path: {github.STACK_UID: 0o4, -1: 0})   # granted all the same
    out, _ = run_up(Docker(volume=True))
    assert "setfacl -m" not in out
    assert (f"run as uid 10001, the account dana on this server, so dana can read the App's key {key} too. "
            f"Unless dana is the stack's own account, take that back with setfacl -x u:10001 {key}, and give dana "
            "another uid." in out)
    stack_uid_is(monkeypatch, None)                                           # the uid freed
    out, _ = run_up(Docker(volume=True))
    assert "dana" not in out and "setfacl" not in out


def test_without_an_app_in_the_tokens_file_the_stacks_app_settings_are_empty(machine):
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert not set(APP_KEYS) & (set(held("mandately")) | set(held("dashboards")))
    app_tokens(machine)
    run_up(Docker(volume=True))
    assert held("mandately")["MANDATELY_GITHUB_APP_ID"] == held("dashboards")["MANDATELY_GITHUB_APP_ID"] == "5702209"
    local.write_private(local.env_file(), "GITHUB_TOKEN=ghp_1\n")         # the App taken out of the file
    run_up(Docker(volume=True))
    assert not set(APP_KEYS) & (set(held("mandately")) | set(held("dashboards")))
    assert held("mandately")["GITHUB_TOKEN"] == "ghp_1"
    assert "volumes" not in yaml.safe_load((stack() / up_cli.OVERRIDE).read_text())["services"]["dashboards"]


def test_an_app_whose_key_is_no_file_leaves_the_stack_on_its_token(machine):
    """A bind mount of a path that is not there makes a folder at it, owned by root: the path goes only when it is a
    file."""
    app_tokens(machine, MANDATELY_GITHUB_APP_KEY="/etc/mandately/no-such-key.pem")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert not set(APP_KEYS) & (set(held("mandately")) | set(held("dashboards")))
    assert (f"MANDATELY_GITHUB_APP_KEY in {up_cli._home(local.env_file())} names /etc/mandately/no-such-key.pem, which "
            "is not a file on this server, so the stack posts the merge check with GITHUB_TOKEN.") in out


def test_the_stacks_user_may_read_a_key_it_owns_or_that_its_acl_names_with_read(tmp_path, monkeypatch):
    from mandately.adapters import github
    key = tmp_path / "app.pem"
    key.write_text("x")
    key.chmod(0o600)
    assert not up_cli.readable_by_stack(key)
    monkeypatch.setattr(github, "acl_users", lambda path: {github.STACK_UID: 0o4, -1: 0})
    assert up_cli.readable_by_stack(key)
    monkeypatch.setattr(github, "acl_users", lambda path: {github.STACK_UID: 0o2, -1: 0})       # write, no read
    assert not up_cli.readable_by_stack(key)


# --- the watch's healthcheck (STK-3202) --------------------------------------------------------------------------
def test_the_watch_is_stale_after_three_of_its_intervals_and_at_least_15_minutes(tmp_path):
    from datetime import timedelta
    now = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
    led = SQLiteLedger(tmp_path / "ledger.db")
    assert up_cli.stale(led, tmp_path, 300, now) is None                       # never passed, never started: unknown
    led.set_cursor("watch:board", now - timedelta(minutes=14))
    led.set_cursor("watch:git", now - timedelta(minutes=14))
    assert up_cli.stale(led, tmp_path, 300, now) is None
    led.set_cursor("watch:git", now - timedelta(minutes=16))
    led.set_cursor("watch:board", now - timedelta(minutes=16))
    said = up_cli.stale(led, tmp_path, 300, now)
    assert said == ("The watch last passed at 11:44 UTC on 11 November 2026, more than 15 minutes ago. Read its "
                    "messages with docker compose logs mandately.")
    assert up_cli.stale(led, tmp_path, 60, now) == said                      # 3 minutes is less than the 15
    assert up_cli.stale(led, tmp_path, 600, now) is None                      # 3 of 10 minutes: 30
    started = tmp_path / up_cli.WATCH_STARTED
    started.write_text("")
    os.utime(started, (now.timestamp() - 120, now.timestamp() - 120))         # restarted, its first pass under way
    assert up_cli.stale(led, tmp_path, 300, now) is None
    os.utime(started, (now.timestamp() - 3600, now.timestamp() - 3600))
    assert up_cli.stale(led, tmp_path, 300, now) == said


def box_key(tmp_path: Path) -> Path:
    """Mandately's box key, a pair of this user's alone at the usual place."""
    key = tmp_path / "home" / ".ssh" / "mandately_boxes"
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nnot0a0real0box0key0and0never0copied\n")
    key.chmod(0o600)
    key.with_name("mandately_boxes.pub").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIexample mandately-boxes\n")
    return key


def test_up_lets_the_watch_read_the_zones_clones_read_only_with_their_group(machine):
    """STK-3042 B23: a board's own daemon leaves its agents' commits in folders of clones on this server, and the watch
    lands the reviewed ones from there (core.lander `run_clones`). mand up mounts each folder read-only at its own path
    and gives the watch the folder's group, so a pack the agent's git made readable by its group alone is read too."""
    zone, gone = machine / "zone" / "repos", machine / "no-such-folder"
    zone.mkdir(parents=True)
    local.write_private(local.env_file(), f"MANDATELY_ZONE_CLONES={zone}:{gone}\n")
    out, _ = run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert held("mandately")["MANDATELY_ZONE_CLONES"] == str(zone)    # the default pack's row: the watch's alone
    assert "MANDATELY_ZONE_CLONES" not in held("dashboards")
    svc = yaml.safe_load((stack() / "compose.override.yml").read_text())["services"]
    assert svc["mandately"]["volumes"] == [f"{zone}:{zone}:ro"]
    assert svc["mandately"]["group_add"] == [str(zone.stat().st_gid)]
    assert "volumes" not in svc["dashboards"] and "group_add" not in svc["dashboards"]
    assert f"The watch lands what the Reviewer passes from the agents' clones in {zone}, which it reads only." in out
    assert (f"MANDATELY_ZONE_CLONES in {up_cli._home(local.env_file())} names {gone}, which is not a folder on this "
            "server, so the watch lands nothing from it.") in out
    local.write_private(local.env_file(), "")                              # taken out of the tokens file
    out, _ = run_up(Docker(volume=True))
    assert "MANDATELY_ZONE_CLONES" not in held("mandately")
    svc = yaml.safe_load((stack() / "compose.override.yml").read_text())["services"]
    assert "volumes" not in svc["mandately"] and "group_add" not in svc["mandately"]
    assert "agents' clones" not in out


def test_the_watchs_environment_is_what_compose_gives_it_from_the_env_as_this_server_sees_it(tmp_path):
    """STK-3224: `mand ready` on the stack's server checks the credential the stack's watch has, not this shell's."""
    d = tmp_path / "stack"
    assert up_cli.watch_environ(d) is None                            # no stack here
    d.mkdir()
    shutil.copy(local.source() / "compose.yml", d / "compose.yml")
    (d / up_cli.OVERRIDE).write_text("services: {}\n")
    (d / ".env").write_text("MANDATELY_GITHUB_APP_ID=6\nGITHUB_TOKEN=ghp_old\nMANDATELY_EXPORT_KEY=/srv/sign\n"
                            "MANDATELY_DB_PASSWORD=pw\nSLACK_WEBHOOK_URL=https://hooks.slack.com/services/x\n")
    (d / up_cli.CONNECTIONS_ENV).write_text("MANDATELY_GITHUB_APP_ID=7\nMANDATELY_GITHUB_APP_KEY=/srv/app.pem\n")
    got = up_cli.watch_environ(d)
    assert got["MANDATELY_GITHUB_APP_ID"] == "7"                     # the watch's env file, not the .env (STK-3321)
    assert got["MANDATELY_GITHUB_APP_KEY"] == "/srv/app.pem"         # mounted at its own path: the file on this server
    assert "GITHUB_TOKEN" not in got                                  # compose gives the watch none from the .env
    assert got["MANDATELY_EXPORT_KEY"] == "/srv/sign"                 # mounted at /run/...: the file on this server
    assert "MANDATELY_WATCH_EVERY" not in got                         # schedule.yml's watch job says (STK-3309)
    assert got["MANDATELY_LEDGER_URL"] == "postgresql://mandately:pw@postgres:5432/mandately?sslmode=disable"
    assert "SLACK_WEBHOOK_URL" not in got                              # in the .env, but compose gives it no one
    (d / "compose.yml").write_text("services: [")
    assert up_cli.watch_environ(d) == {}


def test_each_services_env_file_is_read_as_this_server_holds_it_for_ready(tmp_path):
    """STK-3321: `mand ready` checks each key a row says a service of the stack holds against that service's env file,
    each by the name compose.yml gives it; a file not there holds nothing."""
    d = tmp_path / "stack"
    assert up_cli.held_environ(d) is None                             # no stack here
    d.mkdir()
    shutil.copy(local.source() / "compose.yml", d / "compose.yml")
    (d / up_cli.OVERRIDE).write_text("services: {}\n")
    (d / ".env").write_text("GITHUB_TOKEN=ghp_old\n")
    (d / "dashboards.env").write_text("GITHUB_TOKEN=ghp_x\n")
    got = up_cli.held_environ(d)
    assert got == {"mandately": (up_cli.CONNECTIONS_ENV, {}), "dashboards": ("dashboards.env", {"GITHUB_TOKEN": "ghp_x"}),
                   "grafana": ("grafana.env", {})}
    (d / "compose.yml").write_text("services: [")                    # unread: the files compose.yml names here
    assert set(up_cli.held_environ(d)) == set(local.ENV_FILES)


# --- mand up --follow: the stack at a checkout's main (STK-3350) ---------------------------------------------------
from mandately.cli import follow  # noqa: E402
from mandately.core import notify, policy  # noqa: E402

RUNNING = "\n".join(json.dumps({"Service": s, "State": "running", "Health": "healthy"}) for s in up_cli.SERVICES)


def git(*args, cwd) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class Upstream:
    """Mandately's repository on its remote, and the server's checkout of it, whose origin the host's fetch keeps
    current: `merge` lands a commit on the remote's main and fetches it, as hostfetch.sh does every minute."""

    def __init__(self, tmp: Path):
        self.remote, self.checkout = tmp / "remote", tmp / "mandately"
        (self.remote / "src" / "mandately" / "core").mkdir(parents=True)
        git("init", "-q", "-b", "main", cwd=self.remote)
        self.n = 0
        self.first = self.merge(SCHEMA_VERSION, fetch=False)
        git("clone", "-q", str(self.remote), str(self.checkout), cwd=tmp)
        git("checkout", "-q", "-b", "work", cwd=self.checkout)      # the checkout's own branch is never what follows

    def merge(self, schema: str = SCHEMA_VERSION, fetch: bool = True) -> str:
        self.n += 1
        (self.remote / follow.LEDGER).write_text(f'SCHEMA_VERSION = "{schema}"        # the ledger\n')
        (self.remote / "CHANGE").write_text(f"{self.n}\n")
        git("add", "-A", cwd=self.remote)
        git("-c", "user.name=Ann", "-c", "user.email=ann@wexby.test", "commit", "-qm", f"change {self.n}",
            cwd=self.remote)
        if fetch:
            git("fetch", "-q", "origin", cwd=self.checkout)
        return git("rev-parse", "HEAD", cwd=self.remote)


class Server:
    """What the job reaches on the server: git (real, on the checkout), docker (faked), pip and the new `mand up`
    (faked: an install records its commit; `mand up` writes built-from from it, or stops as `up` says)."""

    def __init__(self, docker: "Docker", installed: str | None = None):
        self.docker, self.installed = docker, installed
        self.pips: list[list[str]] = []
        self.ups: list[list[str]] = []
        self.up: tuple[int, str] = (0, "")
        self.pip_fails = False

    def run(self, argv):
        if argv[0] == "git":
            return subprocess.run(argv, capture_output=True, text=True)
        return self.docker.run(argv)

    def long(self, argv, timeout):
        if argv[1:4] == ["-m", "pip", "install"]:
            self.pips.append(argv)
            if self.pip_fails:
                return done(argv, 1, "", "ERROR: Could not find a version that satisfies the requirement psycopg\n")
            self.installed = argv[-1].rsplit("@", 1)[1]
            return done(argv, 0)
        self.ups.append(argv)
        code, err = self.up
        if code:
            return done(argv, code, "Starting the stack in ~/.local/share/mandately/stack.\n", err)
        (up_cli.stack_dir() / up_cli.BUILT_FROM).write_text(f"{self.installed}\n")
        return done(argv, 0, "Mandately's stack runs: Postgres, Hatchet, the watch with Mandately's page.\n")


@pytest.fixture
def server(machine, stand, monkeypatch):
    """A stack mand up set up from commit A, a ledger at this code's schema in its Postgres, main at A: (upstream,
    server)."""
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    ups = Upstream(machine)
    (stack() / up_cli.BUILT_FROM).write_text(ups.first + "\n")
    stand.Ledger(up_cli.ledger_url(local.read_env_file(stack() / ".env"))).close()
    srv = Server(Docker(ps=RUNNING), installed=ups.first)
    monkeypatch.setattr(follow, "installed_commit", lambda: srv.installed)
    monkeypatch.setattr(schedule_cli, "_ours", lambda root=None: {})      # no Hatchet worker on this server
    return ups, srv


def tick(ups: Upstream, srv: Server) -> tuple[int, list[str]]:
    lines: list[str] = []
    args = cli.parser().parse_args(["-C", str(ups.checkout.parent), "up", "--follow", str(ups.checkout)])
    io = up_cli.Io(run=srv.run, out=lines.append, long=srv.long)
    return up_cli.cmd_up(args, io), lines


def marks(stand) -> dict[str, dict]:
    led = stand.Ledger(up_cli.ledger_url(local.read_env_file(stack() / ".env")))
    try:
        return {k: json.loads(v) for k, v in led.marks(follow.MARK).items()}
    finally:
        led.close()


def test_mand_up_records_what_the_stack_was_built_from_once_it_started(machine, monkeypatch, installed):
    dist = dist_of(installed)
    assert up_cli.source_of(dist) == f"version {dist.version}"         # a wheel or a folder: no commit recorded
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    assert up_cli.built_from(stack()) == f"version {dist.version}"
    pip_said = installed / dist._path.name / "direct_url.json"      # pip's record of an install from git
    pip_said.write_text(json.dumps({"url": "file://localhost/srv/mandately",
                                    "vcs_info": {"vcs": "git", "commit_id": "b" * 40}}))
    try:
        run_up(Docker())
        assert up_cli.built_from(stack()) == "b" * 40
    finally:
        pip_said.unlink()


def test_a_stack_built_from_an_older_commit_than_main_installs_main_and_starts_again_once(server, stand):
    ups, srv = server
    b = ups.merge()
    rc, lines = tick(ups, srv)
    assert rc == 0 and len(srv.pips) == 2 and len(srv.ups) == 1
    deps, own = srv.pips
    assert deps[-1] == own[-1] == f"mandately[{','.join(follow.extras())}] @ git+file://localhost{ups.checkout}@{b}" \
        if follow.extras() else deps[-1].endswith(f"@ git+file://localhost{ups.checkout}@{b}")
    assert "--force-reinstall" in own and "--no-deps" in own and "--force-reinstall" not in deps
    assert srv.ups[0][1:] == ["-m", "mandately.cli", "-C", str(ups.checkout.parent), "up", "--no-prompt"]
    assert up_cli.built_from(stack()) == b
    assert json.loads((stack() / follow.STATE).read_text())["commit"] == b
    assert lines[0].endswith(f"Installed main at {b[:8]} from {ups.checkout}.")
    assert lines[1].endswith(f"Recreated the stack at main, {b[:8]}: it ran {ups.first[:8]}.") and len(lines) == 2
    assert marks(stand) == {}
    assert tick(ups, srv) == (0, []) and len(srv.ups) == 1                  # at main: nothing


def test_the_commit_the_stack_runs_is_kept_on_its_ledger_by_its_repository_once(server, stand, monkeypatch):
    """STK-4129: what an `after` on a fix's code reads to know the fix is live (core.waits `after_live`): the mark
    `runs:<repo>`, the checkout's origin as `owner/name`, once the stack runs main, and for a stack found at main with
    none. STK-4098 merged at 19:25Z on 2026-11-23 and the stack ran it at 19:30Z, which only follow.json said."""
    ups, srv = server
    monkeypatch.setattr(follow, "origin_repo", lambda run, checkout: "acme/mandately")

    def runs() -> dict:
        led = stand.Ledger(up_cli.ledger_url(local.read_env_file(stack() / ".env")))
        try:
            return {k: json.loads(v) for k, v in led.marks(follow.RUNS).items()}
        finally:
            led.close()
    assert tick(ups, srv) == (0, []) and runs()["runs:acme/mandately"]["commit"] == ups.first    # found at main
    assert srv.pips == srv.ups == []
    b = ups.merge()
    found = runs()[f"runs:acme/mandately@{ups.first}"]
    assert tick(ups, srv)[0] == 0 and runs() == {"runs:acme/mandately": {"commit": b, "at": runs()[
        "runs:acme/mandately"]["at"]}, f"runs:acme/mandately@{b}": runs()["runs:acme/mandately"],
        f"runs:acme/mandately@{ups.first}": found}          # STK-4305: each commit's first time stays
    assert found["commit"] == ups.first and found["at"] < runs()["runs:acme/mandately"]["at"]
    assert json.loads((stack() / follow.STATE).read_text())["runs"] == b
    monkeypatch.setattr(follow, "_mark", lambda *a: pytest.fail("the mark is kept once per commit"))
    assert tick(ups, srv) == (0, [])
    monkeypatch.undo()
    assert follow.origin_repo(srv.run, ups.checkout) is None               # a folder whose own origin names none
    assert follow.ORIGIN.search("git@github.com:acme/mandately.git")["repo"] == "acme/mandately"
    assert follow.ORIGIN.search(str(ups.remote)) is None
    assert follow.ORIGIN.search("file://localhost/srv/mandately") is None  # a folder, never `srv/mandately`


def test_a_folder_origin_writes_the_mark_under_its_own_origins_repository(server, stand):
    """STK-4168: the stack's checkout is a clone of a folder (the server's own clone), so `runs:<repo>` was never
    written there and `after_live` never held. The folder's own origin names the repository, read through folders."""
    ups, srv = server
    git("remote", "add", "origin", "https://github.com/acme/mandately.git", cwd=ups.remote)
    assert follow.origin_repo(srv.run, ups.checkout) == "acme/mandately"
    assert tick(ups, srv) == (0, [])                                        # found at main
    led = stand.Ledger(up_cli.ledger_url(local.read_env_file(stack() / ".env")))
    try:
        assert json.loads(led.marks(follow.RUNS)["runs:acme/mandately"])["commit"] == ups.first
    finally:
        led.close()
    git("remote", "set-url", "origin", f"file://localhost{ups.checkout}", cwd=ups.remote)   # a loop of folders
    assert follow.origin_repo(srv.run, ups.checkout) is None


def test_a_stack_at_main_does_nothing(server):
    ups, srv = server
    assert tick(ups, srv) == (0, [])
    assert srv.pips == srv.ups == [] and not (stack() / follow.STATE).exists()
    assert all(c[1] != "compose" for c in srv.docker.calls)                # not even docker is asked


def test_two_commits_merged_between_runs_install_the_newer_once(server):
    ups, srv = server
    ups.merge()
    c = ups.merge()
    assert tick(ups, srv)[0] == 0
    assert [p[-1].rsplit("@", 1)[1] for p in srv.pips] == [c, c] and len(srv.ups) == 1
    assert up_cli.built_from(stack()) == c


def test_main_follows_origin_never_the_checkouts_own_branch(server):
    ups, srv = server
    (ups.checkout / "LOCAL").write_text("a session's change\n")
    git("add", "LOCAL", cwd=ups.checkout)
    git("-c", "user.name=Ann", "-c", "user.email=ann@wexby.test", "commit", "-qm", "local", cwd=ups.checkout)
    assert tick(ups, srv) == (0, []) and srv.pips == []


def test_a_stopped_service_is_left_alone_said_once_and_tried_again(server):
    ups, srv = server
    b = ups.merge()
    rows = [{"Service": s, "State": "exited" if s == "mandately" else "running"} for s in up_cli.SERVICES]
    srv.docker.ps = "\n".join(json.dumps(r) for r in rows)
    rc, lines = tick(ups, srv)
    assert rc == 0 and srv.pips == srv.ups == []
    assert len(lines) == 1 and "mandately is not running, and a stopped service is left alone" in lines[0]
    assert tick(ups, srv) == (0, [])                                        # said once
    srv.docker.ps = RUNNING
    rc, lines = tick(ups, srv)
    assert rc == 0 and up_cli.built_from(stack()) == b and len(srv.ups) == 1


@pytest.mark.parametrize("stops, why", [
    ("The stack's database is there, but ~/.local/share/mandately/stack/.env lacks POSTGRES_PASSWORD. Put back the "
     ".env it was made with, then run mand up again: a new password would lock the stack out of its own data.",
     "lacks POSTGRES_PASSWORD"),
    ("mand up needs an answer it would ask for at a prompt (The Mandately account's Multica token, mul_... (hidden)), "
     "and runs with --no-prompt. Put it in ~/.config/mandately/env or the stack's .env, then run mand up.",
     "Multica token"),
    ("docker compose could not start the stack. Its messages are above. To read a service's log, run docker compose "
     "logs <service> in ~/.local/share/mandately/stack.", "could not start the stack"),
])
def test_a_mand_up_that_stops_is_named_once_on_the_log_and_the_chat_and_never_tried_again(server, stand, stops, why):
    ups, srv = server
    b = ups.merge()
    srv.up = (1, f"Building mandately\n{stops}\n")
    rc, lines = tick(ups, srv)
    assert rc == 1 and len(srv.ups) == 1
    [line] = [x for x in lines if "needs a person" in x]
    assert f"main is at {b[:8]}, which needs a person: mand up stopped" in line and why in line
    assert line.endswith(f"Not tried again for {b[:8]}.")
    assert why in (stack() / follow.LOG).read_text()
    said = marks(stand)["follow:stack"]
    assert said["commit"] == b and why in said["text"]
    assert tick(ups, srv) == (0, []) and len(srv.ups) == 1 and len(srv.pips) == 2      # once per change

    led = stand.Ledger(up_cli.ledger_url(local.read_env_file(stack() / ".env")))      # the team chat's notice
    try:
        found = [n for n in notify.notices(notify.Settings(), policy.load(policy.DEFAULT_PACK), led,
                                           datetime.now(timezone.utc)) if n.kind == "stack.behind"]
    finally:
        led.close()
    assert [n.text for n in found] == [said["text"]]

    c = ups.merge()                                                         # a newer main is a new change
    srv.up = (0, "")
    rc, lines = tick(ups, srv)
    assert rc == 0 and up_cli.built_from(stack()) == c and marks(stand) == {}


def test_a_mand_up_past_its_time_is_named_once_never_tried_twice(server, stand):
    ups, srv = server
    ups.merge()
    up = srv.long

    def slow(argv, timeout):
        if "--no-prompt" in argv:
            raise subprocess.TimeoutExpired(argv, timeout)
        return up(argv, timeout)
    srv.long = slow
    rc, lines = tick(ups, srv)
    assert rc == 1 and "mand up stopped (It ran past 50 minutes and was stopped)" in lines[-1]
    assert tick(ups, srv) == (0, [])


def test_a_ledger_migration_is_named_and_nothing_is_installed(server, stand):
    ups, srv = server
    b = ups.merge(schema=str(int(SCHEMA_VERSION) + 1))
    rc, lines = tick(ups, srv)
    assert rc == 1 and srv.pips == srv.ups == []
    assert f"its ledger moves from schema {SCHEMA_VERSION} to schema {int(SCHEMA_VERSION) + 1}" in lines[0]
    assert "mand upgrade --apply" in lines[0]
    assert marks(stand)["follow:stack"]["commit"] == b
    assert tick(ups, srv) == (0, [])


def test_pip_that_cannot_install_is_named_once(server, stand):
    ups, srv = server
    ups.merge()
    srv.pip_fails = True
    rc, lines = tick(ups, srv)
    assert rc == 1 and srv.ups == [] and "pip could not install it (ERROR: Could not find a version" in lines[0]
    assert tick(ups, srv) == (0, [])


def test_a_change_to_the_schedules_own_loop_says_the_worker_starts_again_by_itself(server, stand, monkeypatch):
    """STK-4126 (STK-3765 item 4): the line told the owner to restart the worker by hand. The worker, a service, now
    starts again by itself once a run ends with no other going (cli/schedule.py `_changed`), so nobody is asked."""
    ups, srv = server
    monkeypatch.setattr(schedule_cli, "_ours", lambda root=None: {Path(schedule_cli.WORKER): "x"})
    (ups.remote / "src" / "mandately" / "core" / "queue.py").write_text("# the queue\n")
    b = ups.merge()
    rc, lines = tick(ups, srv)
    assert rc == 0 and up_cli.built_from(stack()) == b
    assert "changes the schedule's own loop (src/mandately/core/queue.py)" in lines[-1]
    assert "the Hatchet worker starts again by itself once this run ends with no other going" in lines[-1]
    assert "systemctl" not in lines[-1] and "follow:worker" not in marks(stand)


def test_no_stack_here_to_follow_says_so(machine, tmp_path):
    args = cli.parser().parse_args(["up", "--follow", str(tmp_path)])
    with pytest.raises(local.CliError, match="No stack in .* to follow. Run mand up once"):
        up_cli.cmd_up(args, up_cli.Io(run=Docker().run, out=print))


def test_no_prompt_starts_a_set_up_stack_and_leaves_this_machines_schedule_as_it_is(machine, monkeypatch):
    """The follow job runs it inside the schedule's Hatchet worker, which leave_watch would start again, mid-job."""
    run_up(Docker(), typed=["mul_1", "ghp_1", ""])
    monkeypatch.setattr(schedule_cli, "leave_watch", lambda out: pytest.fail("started the schedule's worker again"))
    monkeypatch.setattr(up_cli, "install_here", lambda *a: pytest.fail("installed this machine's schedule"))
    docker = Docker(volume=True)
    out, asked = run_up(docker, extra=("--no-prompt",))
    assert asked == [] and len(docker.started) == 1 and "schedule and wake hook stay as they were" in out


def test_no_prompt_names_what_it_would_ask_and_asks_nothing(machine):
    args = cli.parser().parse_args(["up", "--rules-repo", "https://github.com/wexby/api.git", "--admin-email",
                                    "ann@wexby.test", "--no-prompt"])
    asked = []
    io = up_cli.Io(run=Docker().run, stream=Docker().stream, secret=asked.append, ask=asked.append, out=print,
                   free=lambda port: True)
    with pytest.raises(local.CliError, match=r"needs an answer it would ask for at a prompt \(The Mandately "
                                             r"account's Multica token"):
        up_cli.cmd_up(args, io)
    assert asked == [] and not (stack() / ".env").exists()

