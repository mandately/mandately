"""STK-3042 B54: the stack's Grafana draws a team's own pages and datasources beside Mandately's, from its rules.

- Pages: every `.json` under `.mandately/grafana/dashboards/` on main, written by each `mand dashboards` pass into the
  stack's team_grafana volume (cli/grafana.py `sync`), which Grafana reads read-only through a second provider; a
  folder there is a folder in Grafana. Only what is merged is drawn, and a page taken off main goes.
- Datasources: `.mandately/grafana/datasources/*.yml` on main, in Grafana's provisioning format, written by `mand up`
  (`datasources`), each secret named as `${NAME}` and never written: its value goes from the tokens file to the stack's
  grafana.env, which compose gives Grafana alone (STK-3225). MANDATELY_GRAFANA_NETWORKS names the docker
  networks on this server Grafana joins to reach them. A team's datasource is never the default and never the stack's.
- Accounts: `mand up --users` makes a Grafana account for each person people.yml names (the owner an Admin, the rest
  Viewers, never an agent), each one-time password on the terminal only.

docker is faked as in test_up.py; the rules are a real repository with an origin (test_ready's `team`)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from mandately.cli import grafana, local
from mandately.cli import up as up_cli
from test_ready import merge, rules, team  # noqa: F401  (team is a fixture)
from test_up import Docker, done, installed, machine, run_up, stack, wheel  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
SALES = """\
apiVersion: 1
datasources:
  - name: sales
    uid: sales
    type: grafana-postgresql-datasource
    access: proxy
    url: sales-db:5432
    user: grafana_ro
    isDefault: true
    editable: false
    jsonData:
      database: sales
      sslmode: disable
    secureJsonData:
      password: ${SALES_RO_PASSWORD}
"""
PAGE = {"uid": "team-summary", "title": "Summary", "panels": []}


class Networks(Docker):
    """docker, with the networks this server has."""

    def __init__(self, networks=("sales_net",), **kw):
        super().__init__(**kw)
        self.networks = set(networks)

    def run(self, argv):
        if argv[1:3] == ["network", "inspect"]:
            self.calls.append(argv)
            return done(argv, 0, "[{}]\n") if argv[3] in self.networks else \
                done(argv, 1, "", f"Error response from daemon: network {argv[3]} not found\n")
        return super().run(argv)


def put(repo: Path, files: dict[str, str | None]) -> None:
    """Files under .mandately/grafana/ (None takes one away), merged on main."""
    for rel, text in files.items():
        p = repo / ".mandately" / "grafana" / rel
        if text is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    merge(repo)


def tokens(**values: str) -> None:
    local.write_private(local.env_file(), "".join(f"{k}={v}\n" for k, v in values.items()))


def restarts(docker: Docker) -> int:
    return sum(1 for a in docker.started if a[-2:] == ["restart", "grafana"])


@pytest.fixture
def ruled(machine, team, monkeypatch):
    """`mand up` run in a checkout of the team's rules, merged on main."""
    rules(team)
    monkeypatch.chdir(team)
    return team


# --- datasources, at mand up -----------------------------------------------------------------------------------------
def test_up_gives_grafana_the_teams_datasource_from_main_its_secret_by_name_and_its_network(ruled):
    put(ruled, {"datasources/sales.yml": SALES})
    tokens(SALES_RO_PASSWORD="ro-pw-1", MANDATELY_GRAFANA_NETWORKS="sales_net")
    docker = Networks()
    out, _ = run_up(docker, typed=["mul_1", "ghp_1", ""])
    written = stack() / "grafana" / "provisioning" / "datasources" / "team-sales.yml"
    (ds,) = yaml.safe_load(written.read_text())["datasources"]
    assert ds["uid"] == "sales" and ds["url"] == "sales-db:5432" and ds["secureJsonData"] == {
        "password": "${SALES_RO_PASSWORD}"}
    assert ds["isDefault"] is False                         # the stack's own source stays the default
    assert (stack() / "grafana" / "provisioning" / "datasources" / "mandately.yml").is_file()
    secrets = stack() / grafana.GRAFANA_ENV                 # STK-3225: the one way a secret reaches the stack
    assert local.read_env_file(secrets) == {"SALES_RO_PASSWORD": "ro-pw-1"} and secrets.stat().st_mode & 0o777 == 0o600
    doc = yaml.safe_load((stack() / "compose.override.yml").read_text())
    g = doc["services"]["grafana"]
    own = yaml.safe_load((stack() / "compose.yml").read_text())["services"]["grafana"]    # STK-3321: compose names it
    assert own["env_file"] == [{"path": grafana.GRAFANA_ENV, "required": False}] and "environment" not in g
    assert g["networks"] == ["default", "grafana_1"]
    assert doc["networks"]["grafana_1"] == {"name": "sales_net", "external": True}
    for f in (written, stack() / "compose.override.yml", stack() / ".env"):
        assert "ro-pw-1" not in f.read_text()               # the value is in grafana.env alone
    assert "ro-pw-1" not in out
    assert ("Grafana reads your datasource sales (.mandately/grafana/datasources/sales.yml), with SALES_RO_PASSWORD "
            f"from {up_cli._home(local.env_file())}.") in out
    assert "Grafana joins the network sales_net." in out
    assert restarts(docker) == 1                            # provisioned datasources are read at Grafana's start

    up_cli.set_env(stack() / ".env", {"MANDATELY_GRAFANA_SALES_RO_PASSWORD": "ro-pw-0"})    # B54's name, before
    again = Networks(volume=True)
    run_up(again)
    assert restarts(again) == 0                             # nothing changed: Grafana is left as it is
    assert local.read_env_file(stack() / ".env")["MANDATELY_GRAFANA_SALES_RO_PASSWORD"] == ""      # emptied

    put(ruled, {"datasources/sales.yml": None})             # taken off main
    tokens()
    gone = Networks(volume=True)
    out, _ = run_up(gone)
    assert not written.exists() and restarts(gone) == 1
    assert local.read_env_file(stack() / grafana.GRAFANA_ENV) == {}
    assert "grafana" not in yaml.safe_load((stack() / "compose.override.yml").read_text())["services"]


@pytest.mark.parametrize("text,why", [
    (SALES.replace("${SALES_RO_PASSWORD}", "hunter2"),
     "writes its secret secureJsonData.password. Name it as ${NAME}, put NAME=<the secret> in the tokens file, and "
     "commit no secret"),
    (SALES.replace("uid: sales", "uid: mandately"), "takes the stack's own datasource, mandately. Give it its own uid "
     "and name"),
    (SALES.replace("${SALES_RO_PASSWORD}", "${GF_SERVER_ROOT_URL}"),
     "names GF_SERVER_ROOT_URL, a setting of the stack's own. Name its secret otherwise"),
    ("apiVersion: 1\ndatasources: [unclosed\n", "is not YAML Grafana reads"),
], ids=["a secret written", "the stack's own", "the stack's setting", "not yaml"])
def test_a_datasource_that_writes_a_secret_or_takes_the_stacks_is_left_out_and_said(ruled, text, why):
    put(ruled, {"datasources/sales.yml": SALES, "datasources/bad.yml": text})
    tokens(SALES_RO_PASSWORD="ro-pw-1")
    out, _ = run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    folder = stack() / "grafana" / "provisioning" / "datasources"
    assert sorted(p.name for p in folder.iterdir()) == ["mandately.yml", "team-sales.yml"]
    assert f".mandately/grafana/datasources/bad.yml {why}. Grafana does not get it." in out
    assert "hunter2" not in out and "hunter2" not in (stack() / ".env").read_text()


def test_a_secret_the_tokens_file_lacks_and_a_network_this_server_lacks_are_said(ruled):
    put(ruled, {"datasources/sales.yml": SALES})
    tokens(MANDATELY_GRAFANA_NETWORKS="sales_net,no_such_net")
    out, _ = run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    home = up_cli._home(local.env_file())
    assert (stack() / "grafana" / "provisioning" / "datasources" / "team-sales.yml").is_file()
    assert (f"The datasource sales names SALES_RO_PASSWORD, which {home} lacks, so it cannot sign in. Put it there, "
            "then run mand up again.") in out
    assert (f"MANDATELY_GRAFANA_NETWORKS in {home} names no_such_net, which is no docker network on this server, so "
            "Grafana does not join it.") in out
    doc = yaml.safe_load((stack() / "compose.override.yml").read_text())
    assert [n["name"] for n in doc["networks"].values()] == ["sales_net"]


def test_outside_a_checkout_of_the_rules_up_provisions_none_of_the_teams_datasources(machine):
    out, _ = run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    folder = stack() / "grafana" / "provisioning" / "datasources"
    assert sorted(p.name for p in folder.iterdir()) == ["mandately.yml"]
    assert "datasource" not in out


# --- pages, each pass of the dashboards ------------------------------------------------------------------------------
def test_the_dashboards_pass_draws_the_teams_merged_pages_with_their_folders(team, tmp_path):
    rules(team)
    put(team, {"dashboards/Sales/summary.json": json.dumps(PAGE), "dashboards/top.json": json.dumps(PAGE),
               "dashboards/broken.json": "{not json", "dashboards/notes.md": "not a page"})
    (team / ".mandately" / "grafana" / "dashboards" / "draft.json").write_text(json.dumps(PAGE))    # not merged
    dest = tmp_path / "team-grafana"
    got = grafana.sync(team, grafana.main_ref(team), dest)
    pages = dest / "dashboards"
    assert sorted(str(p.relative_to(pages)) for p in pages.rglob("*") if p.is_file()) == [
        "Sales/summary.json", "top.json"]
    assert json.loads((pages / "Sales" / "summary.json").read_text()) == PAGE
    assert got.refused == [".mandately/grafana/dashboards/broken.json is not a JSON object, so Grafana does not "
                           "draw it."]
    assert (got.written, got.removed) == (2, 0)

    again = grafana.sync(team, grafana.main_ref(team), dest)
    assert (again.written, again.removed) == (0, 0)          # unchanged: nothing written, Grafana reads nothing new

    (team / ".mandately" / "grafana" / "dashboards" / "draft.json").unlink()   # never merged
    put(team, {"dashboards/Sales/summary.json": None})    # taken off main
    gone = grafana.sync(team, grafana.main_ref(team), dest)
    assert gone.removed == 1 and not (pages / "Sales").exists()
    assert [p.name for p in pages.iterdir()] == ["top.json"]


def test_a_team_without_pages_gets_an_empty_folder_and_a_pass_without_the_volume_writes_nothing(team, tmp_path,
                                                                                               monkeypatch):
    rules(team)
    dest = tmp_path / "team-grafana"
    got = grafana.sync(team, grafana.main_ref(team), dest)
    assert (dest / "dashboards").is_dir() and not any((dest / "dashboards").iterdir())
    assert (got.written, got.removed, got.refused) == (0, 0, [])
    monkeypatch.delenv(grafana.TEAM_ENV, raising=False)
    assert grafana.pass_pages(team, "origin/main") is None    # the host's own mand dashboards: no volume, nothing


# --- the stack's files ----------------------------------------------------------------------------------------------
def test_the_stack_gives_the_dashboards_the_volume_and_grafana_reads_it_through_a_provider_of_its_own():
    c = yaml.safe_load((DEPLOY / "compose.yml").read_text())
    s = c["services"]
    assert "team_grafana" in c["volumes"]
    assert "team_grafana:/team-grafana" in s["dashboards"]["volumes"]
    assert s["dashboards"]["environment"][grafana.TEAM_ENV] == "/team-grafana"
    assert "team_grafana:/etc/grafana/team:ro" in s["grafana"]["volumes"]
    for svc in ("mandately", "page"):           # the watch and the page never write it: they read it to count (Overview)
        assert [v for v in s[svc]["volumes"] if "team_grafana" in v] == ["team_grafana:/opt/mandately/grafana/team:ro"]
    (p,) = yaml.safe_load((DEPLOY / "grafana" / "provisioning" / "dashboards" / "team.yml").read_text())["providers"]
    assert p["options"] == {"path": "/etc/grafana/team/dashboards", "foldersFromFilesStructure": True}
    assert p["allowUiUpdates"] is False and p["disableDeletion"] is False and "folder" not in p
    # the volume takes the folder's owner from the image when the dashboards first mount it, after Grafana did
    docker = (DEPLOY / "Dockerfile").read_text()
    assert "/team-grafana/dashboards" in docker and "chown mandately:mandately /state /work /team-grafana" in docker


def test_up_writes_the_team_provider_into_the_stacks_folder(machine):
    run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    assert (stack() / "grafana" / "provisioning" / "dashboards" / "team.yml").is_file()


# --- accounts ---------------------------------------------------------------------------------------------------------
PEOPLE = """\
owner: [Ann@Wexby.example]
roles:
  release: [bo@wexby.example, ann@wexby.example]
  box: [cy]
agents: [claude, mandately@wexby.example]
boxes:
  dee: {issue: WX-9}
"""


def test_the_accounts_are_the_people_people_yml_names_never_an_agent():
    assert grafana.accounts(yaml.safe_load(PEOPLE)) == [("ann", "Admin"), ("bo", "Viewer"), ("cy", "Viewer"),
                                                       ("dee", "Viewer")]


class Grafana:
    """Grafana's admin API, as `mand up --users` calls it: who exists, then a new account and its role."""

    def __init__(self, exists=("bo",)):
        self.exists, self.calls, self.n = set(exists), [], 10

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/api/health" or path == "/api/org":
            return 200, {}
        if path.startswith("/api/users/lookup?loginOrEmail="):
            return (200, {}) if path.rsplit("=", 1)[1] in self.exists else (404, {})
        if (method, path) == ("POST", "/api/admin/users"):
            self.n += 1
            self.exists.add(body["login"])
            return 200, {"id": self.n}
        if method == "PATCH" and path.startswith("/api/org/users/"):
            return 200, {}
        raise AssertionError(f"unexpected call: {method} {path}")


def test_up_users_makes_each_missing_account_with_its_password_on_the_terminal_only(ruled):
    (ruled / ".mandately" / "people.yml").write_text(PEOPLE.split("boxes:")[0])
    merge(ruled)
    run_up(Networks(), typed=["mul_1", "ghp_1", ""])            # the stack, with its admin login in the .env
    api, terminal, lines = Grafana(), [], []
    docker = Networks(volume=True)
    io = up_cli.Io(run=docker.run, stream=docker.stream, secret=lambda p: "", ask=None, out=lines.append,
                   free=lambda port: True, grafana=lambda admin, url: api,
                   terminal=lambda: terminal.append)
    from mandately import cli
    assert up_cli.cmd_up(cli.parser().parse_args(["up", "--users"]), io) == 0
    assert docker.started == []                                 # it starts nothing
    made = [b for m, p, b in api.calls if (m, p) == ("POST", "/api/admin/users")]
    assert [b["login"] for b in made] == ["ann", "cy"]          # bo exists: left alone
    assert [(p, b) for m, p, b in api.calls if m == "PATCH"] == [("/api/org/users/11", {"role": "Admin"})]
    out = "\n".join(lines)
    for b in made:
        assert b["password"] not in out                         # on the terminal alone
        assert any(b["password"] in t and b["login"] in t for t in terminal)
    assert "Grafana account ann (Admin)" in terminal[0]
    assert "bo has a Grafana account already, left as it is." in out and "2 Grafana accounts made." in out


def test_up_users_without_a_terminal_makes_nothing(ruled):
    run_up(Networks(), typed=["mul_1", "ghp_1", ""])
    api, lines = Grafana(), []
    docker = Networks(volume=True)
    io = up_cli.Io(run=docker.run, stream=docker.stream, secret=lambda p: "", ask=None, out=lines.append,
                   free=lambda port: True, grafana=lambda admin, url: api,
                   terminal=lambda: None)
    from mandately import cli
    with pytest.raises(local.CliError, match="needs a terminal: each new account's one-time password goes there"):
        up_cli.cmd_up(cli.parser().parse_args(["up", "--users"]), io)
    assert not any(m == "POST" for m, _, _ in api.calls)
