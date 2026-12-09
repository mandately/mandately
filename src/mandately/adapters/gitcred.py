# SPDX-License-Identifier: Apache-2.0
"""The one git credential helper (STK-3321): every git call the stack makes over https (the clone and the fetches of
the rules repository, and the git connection's fetch, push and archive, a box check's fetch among them) asks it for a
credential, and it answers with the git connection's: the GitHub App's installation token when MANDATELY_GITHUB_APP_ID
and MANDATELY_GITHUB_APP_KEY name an App, else GITHUB_TOKEN, else GH_TOKEN, read from its environment on each call and
never stored. An ssh or a local remote keeps the machine's own access, as before: git asks no helper for it.

git runs it as `credential.helper` (gitcredentials(7)): `get` with the protocol, the host and, with
`credential.useHttpPath`, the repository's path on stdin, and the answer on stdout. It answers only for GitHub's host,
the host of GITHUB_API_URL (a GitHub Enterprise server), or the host the caller names (`--host`, the remote a
connection's `git_remote` names), so no other server is ever handed the token. Two callers:
- deploy/entrypoint.sh sets it in the config of the stack's clone of the rules, so each later fetch there asks it too
  (`python3 -m mandately.adapters.gitcred`);
- a connection that holds its current token (adapters/github.py `_git_env`) hands it to one git call's environment
  (`env`): the helper first in git's list of helpers, the token as that call's GITHUB_TOKEN and the App's settings
  left out, so a token the connection minted is used again, never minted anew for each call.

It replaces the `Authorization` header the GitHub connection put in git's environment (`http.extraheader`, STK-3195)
and deploy/git-credential-env, which read GITHUB_TOKEN alone.
"""
from __future__ import annotations

import os
import shlex
import sys
import urllib.parse
from pathlib import Path
from typing import Mapping, TextIO

MODULE = "mandately.adapters.gitcred"
APP = ("MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION")
TOKENS = ("GITHUB_TOKEN", "GH_TOKEN")
# The folder that holds this mandately package: site-packages when it is installed, a checkout's src/ when it runs from
# one (pytest's `pythonpath`, a PYTHONPATH that git's cwd turns into another folder). The helper is another process, so
# it imports from here, or a checkout's git call got no credential and stopped at "could not read Username" (STK-3647).
PACKAGE_ROOT = str(Path(__file__).resolve().parents[2])


def helper(python: str | None = None, host: str = "") -> str:
    """The helper as git's config names it: a shell command, run with this Python and this package, wherever it was
    imported from; with `host`, it answers that remote's host too."""
    start = (f"import sys; r = {PACKAGE_ROOT!r}; r in sys.path or sys.path.insert(0, r); "
             f"from {MODULE} import main; sys.exit(main())")
    return (f"!{shlex.quote(python or sys.executable)} -c {shlex.quote(start)}"
            + (f" --host {shlex.quote(host)}" if host else ""))


def env(remote: str, token: str = "", base: Mapping[str, str] | None = None) -> dict[str, str]:
    """git's environment for one command that reaches `remote`: never a prompt, and over http(s) the one helper before
    any the machine's config names (`credential.helper` emptied, then this), asked with the repository's path; with
    `token`, the connection's current token, which the helper answers with. An ssh or local remote keeps the machine's
    own access."""
    out = {**(os.environ if base is None else base), "GIT_TERMINAL_PROMPT": "0"}
    if not remote.startswith(("https://", "http://")):
        return out
    n = int(out.get("GIT_CONFIG_COUNT") or 0)
    host = urllib.parse.urlsplit(remote).hostname or ""
    for i, (key, value) in enumerate((("credential.helper", ""), ("credential.helper", helper(host=host)),
                                      ("credential.useHttpPath", "true"))):
        out[f"GIT_CONFIG_KEY_{n + i}"], out[f"GIT_CONFIG_VALUE_{n + i}"] = key, value
    out["GIT_CONFIG_COUNT"] = str(n + 3)
    if token:
        for k in (*APP, *TOKENS):
            out.pop(k, None)
        out["GITHUB_TOKEN"] = token
    return out


def hosts(environ: Mapping[str, str]) -> set[str]:
    """The hosts the helper answers for: GitHub's, or the GitHub Enterprise server GITHUB_API_URL names."""
    api = urllib.parse.urlsplit(environ.get("GITHUB_API_URL") or "https://api.github.com")
    host = (api.hostname or "").lower()
    return {"github.com"} if host in ("", "api.github.com") else {host}


def repo_of(path: str) -> str:
    """`owner/name` from the path git gives (`owner/name.git`), for the App's installation on it."""
    parts = path.strip("/").removesuffix(".git").split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 else ""


def credential(environ: Mapping[str, str], path: str = "", err: TextIO | None = None) -> str:
    """The git connection's credential: the App's installation token when its settings are there, else the token. An
    App whose token cannot be made is said on stderr, in one line that holds no secret, and the token is used."""
    if environ.get(APP[0]):
        from mandately.adapters import github
        try:
            app = github.GitHubApp.from_env(environ, environ.get("GITHUB_API_URL") or github.API)
            app.repo = repo_of(path)
            return app.token()
        except Exception as e:  # noqa: BLE001 - the token is the fallback, as without an App
            why = str(e) if isinstance(e, github.NotConnected) else type(e).__name__
            (err or sys.stderr).write(f"mandately: no token from the GitHub App ({why}), so git uses GITHUB_TOKEN\n")
    return next((environ[k] for k in TOKENS if environ.get(k)), "")


def main(argv: list[str] | None = None, stdin: TextIO | None = None, stdout: TextIO | None = None,
         environ: Mapping[str, str] | None = None) -> int:
    """git's `get` (after any `--host <host>`): the credential for an https remote on GitHub's host or a host named,
    nothing for any other; `store` and `erase` are ignored, as nothing is kept."""
    args = list(sys.argv[1:] if argv is None else argv)
    environ = os.environ if environ is None else environ
    named: set[str] = set()
    while args[:1] == ["--host"] and len(args) > 1:
        named.add(args[1].lower())
        args = args[2:]
    if args[:1] != ["get"]:
        return 0
    asked = dict(line.split("=", 1) for line in (stdin or sys.stdin).read().splitlines() if "=" in line)
    host = (asked.get("host") or "").split(":")[0].lower()
    if asked.get("protocol") not in ("https", "http") or host not in hosts(environ) | named:
        return 0
    token = credential(environ, asked.get("path", ""))
    if token:
        (stdout or sys.stdout).write(f"username=x-access-token\npassword={token}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
