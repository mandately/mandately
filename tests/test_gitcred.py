"""STK-3321: one git credential helper (adapters/gitcred.py) answers every git call the stack makes over https.

It replaces the GitHub connection's `http.extraheader` (STK-3195) and deploy/git-credential-env's read of GITHUB_TOKEN:
the rules clone and its fetches (deploy/entrypoint.sh sets it in the clone's config), and the connection's fetch, push
and archive (adapters/github.py `_git_env`) ask it, and it answers with the connection's credential, the App's token
before the token. An ssh or local remote keeps the machine's own access.
"""
from __future__ import annotations

import ast
import io
import os
import subprocess
from pathlib import Path

import pytest

from mandately.adapters import github, gitcred
from mandately.adapters.http import NotConnected

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "mandately"
NETWORK = {"fetch", "push", "clone", "ls-remote", "pull"}        # the git verbs that reach a remote
RUNNERS = {"run", "_run", "quiet", "git", "_git"}                 # how src/ runs git
# The git calls that reach a remote without the helper, each with why: a person's own checkout on their machine (their
# own git access, as before), a local path, or the rules checkout, which the entrypoint configures with the helper in
# the stack. A new one fails (v) until it goes through gitcred.env or is named here with its reason.
MACHINE = "a person's checkout on their own machine: their own git access"
RULES = "the rules checkout: in the stack its config names the helper (deploy/entrypoint.sh)"
LOCAL = "a local path: no credential"
ALLOWED = {
    ("cli/local.py", "main_branch"): RULES, ("cli/local.py", "merged_rules"): RULES,
    ("cli/grafana.py", "main_ref"): RULES,
    ("cli/ready.py", "_git_checks"): MACHINE, ("cli/init.py", "_open_pr"): MACHINE, ("cli/start.py", "*"): MACHINE,
    ("cli/init.py", "*"): MACHINE, ("cli/ready.py", "*"): MACHINE,
    ("runner/clones.py", "_listed"): LOCAL, ("runner/clones.py", "_fetch"): LOCAL,
    ("runner/outbox.py", "take"): LOCAL,
}


def _strings(node) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _names(node) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}


def network_git_calls() -> list[tuple[str, str, int, bool]]:
    """(file, function, line, whether the function hands git the helper) for each call in src/ that runs git with a
    verb that reaches a remote."""
    out = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text())
        rel = path.relative_to(SRC).as_posix()
        for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            helped = {"_git_env", "env"} & _names(fn) and ("gitcred" in _names(fn) or "_git_env" in _names(fn))
            for call in [n for n in ast.walk(fn) if isinstance(n, ast.Call)]:
                name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
                if name not in RUNNERS:
                    continue
                said = set().union(*(_strings(a) for a in call.args)) if call.args else set()
                gitty = name in ("git", "_git") or "git" in said or {"TREES_GIT", "git"} & set().union(
                    *(_names(a) for a in call.args))
                if gitty and NETWORK & said:
                    out.append((rel, fn.name, call.lineno, bool(helped)))
    return out


# --- (v): one helper answers every git call ---------------------------------------------------------------------------
def test_every_git_call_in_src_that_reaches_a_remote_goes_through_the_one_helper():
    found = network_git_calls()
    assert any(f == "adapters/github.py" for f, *_ in found)            # the scan sees the connection's calls
    bypass = [f"{f}:{line} ({fn})" for f, fn, line, helped in found
              if not helped and (f, fn) not in ALLOWED and (f, "*") not in ALLOWED]
    assert bypass == [], "a git call that reaches a remote without adapters/gitcred.py: " + ", ".join(bypass)


def test_the_connections_git_environment_is_the_helpers_and_nothing_sets_a_header_or_another_helper():
    src = (SRC / "adapters" / "github.py").read_text()
    fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "_git_env")
    assert "gitcred" in _names(fn)
    for path in SRC.rglob("*.py"):                    # as a string the code hands git, not a docstring's mention
        said = _strings(ast.parse(path.read_text()))
        assert not any("http.extraheader" in x and "`" not in x for x in said), path
        assert "credential.helper" not in said or path.name == "gitcred.py", path
    entry = (ROOT / "deploy" / "entrypoint.sh").read_text()
    assert f"-m {gitcred.MODULE}" in entry and "config --replace-all credential.helper" in entry
    assert f"exec python3 -m {gitcred.MODULE}" in (ROOT / "deploy" / "git-credential-env").read_text()
    assert "git-credential-env" not in (ROOT / "deploy" / "Dockerfile").read_text()


# --- the helper ---------------------------------------------------------------------------------------------------
def ask(environ: dict, text: str, err: io.StringIO | None = None) -> str:
    out = io.StringIO()
    assert gitcred.main(["get"], io.StringIO(text), out, environ) == 0
    return out.getvalue()


def test_it_answers_githubs_host_with_the_token_and_no_other_server():
    environ = {"GITHUB_TOKEN": "ghp_one", "GH_TOKEN": "gho_two"}
    assert ask(environ, "protocol=https\nhost=github.com\npath=wexby/api.git\n") == \
        "username=x-access-token\npassword=ghp_one\n"
    assert ask({"GH_TOKEN": "gho_two"}, "protocol=https\nhost=github.com\n").endswith("password=gho_two\n")
    assert ask(environ, "protocol=https\nhost=gitlab.example\n") == ""          # never handed to another server
    assert ask(environ, "protocol=ssh\nhost=github.com\n") == ""
    enterprise = {**environ, "GITHUB_API_URL": "https://ghe.wexby.test/api/v3"}
    assert ask(enterprise, "protocol=https\nhost=ghe.wexby.test\n").endswith("password=ghp_one\n")
    assert ask(enterprise, "protocol=https\nhost=github.com\n") == ""
    out = io.StringIO()
    assert gitcred.main(["store"], io.StringIO("protocol=https\nhost=github.com\npassword=x\n"), out, environ) == 0
    assert out.getvalue() == ""                                                    # nothing kept
    out = io.StringIO()                                     # the remote a connection's git_remote names, by its caller
    assert gitcred.main(["--host", "127.0.0.1", "get"], io.StringIO("protocol=http\nhost=127.0.0.1:8080\n"), out,
                        environ) == 0
    assert out.getvalue().endswith("password=ghp_one\n")


def test_with_an_app_it_answers_with_the_apps_token_for_the_repository_git_names(monkeypatch):
    made = []

    class App:
        repo = ""

        def token(self):
            made.append(self.repo)
            return "ghs_app"
    monkeypatch.setattr(github.GitHubApp, "from_env", classmethod(lambda cls, env, api, transport=None: App()))
    environ = {"MANDATELY_GITHUB_APP_ID": "7", "MANDATELY_GITHUB_APP_KEY": "/srv/app.pem", "GITHUB_TOKEN": "ghp_one"}
    assert ask(environ, "protocol=https\nhost=github.com\npath=wexby/api.git\n").endswith("password=ghs_app\n")
    assert made == ["wexby/api"]


def test_an_app_whose_token_cannot_be_made_leaves_git_on_the_token_and_says_so_without_a_secret(monkeypatch, capsys):
    def refuse(cls, env, api, transport=None):
        raise NotConnected("github: the App's private key /srv/app.pem can be read by other users of this machine")
    monkeypatch.setattr(github.GitHubApp, "from_env", classmethod(refuse))
    environ = {"MANDATELY_GITHUB_APP_ID": "7", "MANDATELY_GITHUB_APP_KEY": "/srv/app.pem", "GITHUB_TOKEN": "ghp_one"}
    assert ask(environ, "protocol=https\nhost=github.com\n").endswith("password=ghp_one\n")
    err = capsys.readouterr().err
    assert "no token from the GitHub App" in err and "so git uses GITHUB_TOKEN" in err and "ghp_one" not in err


def test_a_connections_git_environment_puts_the_helper_first_with_its_token_and_leaves_ssh_alone():
    base = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly", "GIT_CONFIG_VALUE_0": "true",
            "MANDATELY_GITHUB_APP_ID": "7", "MANDATELY_GITHUB_APP_KEY": "/srv/app.pem", "GH_TOKEN": "gho_x"}
    got = gitcred.env("https://github.com/wexby/api.git", "ghs_minted", base)
    assert got["GIT_CONFIG_COUNT"] == "4" and got["GIT_CONFIG_KEY_0"] == "user.useConfigOnly"
    assert [(got[f"GIT_CONFIG_KEY_{i}"], got[f"GIT_CONFIG_VALUE_{i}"]) for i in (1, 2, 3)] == [
        ("credential.helper", ""), ("credential.helper", gitcred.helper(host="github.com")),
        ("credential.useHttpPath", "true")]
    assert got["GITHUB_TOKEN"] == "ghs_minted" and got["GIT_TERMINAL_PROMPT"] == "0"
    assert not {"MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "GH_TOKEN"} & set(got)   # minted once, used again
    assert not any("ghs_minted" in v for k, v in got.items() if k != "GITHUB_TOKEN")
    ssh = gitcred.env("git@github.com:wexby/api.git", "ghs_minted", base)
    assert ssh == {**base, "GIT_TERMINAL_PROMPT": "0"}                             # the machine's own access


def test_git_itself_takes_the_credential_from_the_helper(tmp_path):
    """`git credential fill`, as a fetch asks it, with the machine's own helpers set aside. The dynamic loader's path
    is kept: CI's Python has a shared libpython and no rpath, and does not start as the helper without it. No
    PYTHONPATH: the helper imports the package its caller imported, installed or not (STK-3647: from a checkout with
    no install it could not import mandately, and git stopped at "could not read Username")."""
    base = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    if "LD_LIBRARY_PATH" in os.environ:
        base["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
    environ = gitcred.env("https://github.com/wexby/api.git", "ghs_minted", base)
    r = subprocess.run(["git", "-c", "credential.helper=store", "credential", "fill"], env=environ, text=True,
                       input="protocol=https\nhost=github.com\npath=wexby/api.git\n\n", capture_output=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    assert "username=x-access-token" in r.stdout and "password=ghs_minted" in r.stdout


@pytest.mark.parametrize("remote", ["https://github.com/wexby/api.git", "git@github.com:wexby/api.git"])
def test_the_github_connection_hands_git_its_own_token_through_the_helper_and_mints_none_for_ssh(remote):
    f = github.GitHubForge(repos=["wexby/api"], token="ghp_conn")
    minted = []
    f.http.auth = lambda: minted.append(1) or "ghs_app"
    got = f._git_env(remote)
    if remote.startswith("https"):
        assert got["GITHUB_TOKEN"] == "ghs_app" and minted == [1]
    else:
        assert minted == [] and "credential.helper" not in got.values()
