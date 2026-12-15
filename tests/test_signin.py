"""The stack's page behind the team's Multica sign-in (STK-3068, UI13): `mand page` serves the rules studio over the
rules merged on main; a person signs in with their Multica token, Multica says who they are, people.yml says what they
may do, and a wrong or expired token is refused in plain words."""
from __future__ import annotations

import base64
import http.client
import json
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from mandately import cli
from mandately.adapters import http as mhttp
from mandately.adapters import multica as madapter
from mandately.cli import admin, page, signin
from mandately.cli.local import CliError
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger

PEOPLE = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo]
  go: [bo]
  ship: []
agents: [builder@wexby.test]
aliases:
  bo@wexby.test: bo
"""
CONNECTIONS = "board:\n  kind: multica\n  workspace: wexby\n"
ACCOUNTS = {"tok-ann": {"id": "u1", "email": "Ann@wexby.test", "name": "Ann Smith"},
            "tok-bo": {"id": "u2", "email": "bo@wexby.test", "name": "Bo Lind"},
            "tok-cara": {"id": "u3", "email": "cara@wexby.test", "name": "Cara Diaz"},
            "tok-builder": {"id": "u4", "email": "builder@wexby.test", "name": "Builder"},
            "tok-elsewhere": {"id": "u5", "email": "dan@other.dev", "name": "Dan"}}


# --- a Multica that answers who a token is -------------------------------------------------------------------------
class FakeMultica:
    """The two calls the sign-in makes, `/api/me` and `/api/workspaces`, for the tokens in ACCOUNTS; a token in
    `revoked`, or any other, gets 401 as Multica gives it. The issue page's third, `/api/issues/<key>`, answers the
    issues in `issues` to a token that reads the workspace wexby; a token in `moved` reads another workspace only. `routes` answers any other
    read by its path: a body, or (status, body); `files` a download by its path, its bytes. While `down`, every call gets 503; a path in `slow` answers after its
    seconds."""

    def __init__(self):
        self.down = False
        self.revoked: set[str] = set()
        self.moved: set[str] = set()
        self.issues: dict[str, dict] = {}
        self.calls: list[str] = []
        self.routes: dict = {}
        self.files: dict[str, bytes] = {}
        self.slow: dict[str, float] = {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):  # noqa: N802
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                fake.calls.append(self.path.split("?")[0])
                time.sleep(fake.slow.get(self.path.split("?")[0], 0))
                if fake.down:
                    return self._send(503, {"error": "unavailable"})
                me = ACCOUNTS.get(token) if token not in fake.revoked else None
                if me is None:
                    return self._send(401, {"error": "invalid token"})
                if self.path.startswith("/api/me"):
                    return self._send(200, me)
                other = token == "tok-elsewhere" or token in fake.moved
                if self.path.split("?")[0] == "/api/workspaces":
                    slug = "other" if other else "wexby"
                    return self._send(200, [{"id": f"ws-{slug}", "slug": slug, "name": slug.title()}])
                url = urlsplit(self.path)
                if url.path.startswith("/api/issues/") and not other \
                        and parse_qs(url.query).get("workspace_id") == ["ws-wexby"]:
                    found = fake.issues.get(unquote(url.path.removeprefix("/api/issues/")))
                    if found is not None:
                        return self._send(200, found)
                path = self.path.split("?")[0]
                if path in fake.routes:
                    got = fake.routes[path]
                    return self._send(*got) if isinstance(got, tuple) else self._send(200, got)
                if path in fake.files:                  # an attachment's download: its bytes
                    data = fake.files[path]
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
                self._send(404, {})

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def multica():
    m = FakeMultica()
    yield m
    m.close()


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    """A clone whose origin's main holds the team's rules: the default pack's, this people.yml and a Multica board."""
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test"}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "rules.git", tmp_path / "rules"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    folder = work / ".mandately"
    folder.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    (folder / "people.yml").write_text(PEOPLE)
    (folder / "connections.yml").write_text(CONNECTIONS)
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "The rules from mand init")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(work, "git", "remote", "set-head", "origin", "main")
    return work


ENV = {"HATCHET_URL": "http://localhost:8888", "GRAFANA_URL": "http://localhost:3000",
       "MULTICA_APP_URL": "https://multica.example"}


@pytest.fixture
def stack(repo, tmp_path, multica):
    """The page as the stack serves it (`mand page`): the merged rules, signed in against the fake Multica, and
    the watch's ledger in the state folder (`ledger`, its file), where a word given on the page waits."""
    env = {**ENV, "MULTICA_SERVER_URL": multica.url}
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", env, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger = state / "ledger.db"
    srv.multica_host = urlsplit(multica.url).netloc
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def call(srv, method: str, path: str, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}"}
    if body is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    conn.request(method, path, json.dumps(body) if body is not None else None, {k: v for k, v in h.items() if v})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    head = {k.lower(): v for k, v in r.getheaders()}
    return r.status, head, json.loads(data or b"{}") if head.get("content-type", "").startswith("application/json") else data


def current(srv, path: str, headers=None):
    """GET a screen as the ledger reads now: the page serves a stored screen at once and queues its re-read when the
    ledger moved (core.reads `Keeper.screen`), so a test that wrote to the ledger itself reads it again once the re-read
    is done."""
    call(srv, "GET", path, headers=headers)
    srv.keeper.settle()
    return call(srv, "GET", path, headers=headers)


def sign_in(srv, token: str) -> tuple[dict, dict]:
    """(headers for later calls: the session's cookie and token, the person) after a sign-in that must work."""
    status, head, data = call(srv, "POST", "/api/sign-in", {"token": token})
    assert status == 200, data
    cookie = head["set-cookie"].split(";")[0]
    return {"Cookie": cookie, "X-Mand-Token": data["token"]}, data["person"]


# --- who is who ------------------------------------------------------------------------------------------------------
def test_a_multica_email_maps_through_people_yml_to_its_rights(tmp_path):
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, d / name)
    (d / "people.yml").write_text(PEOPLE)
    pol = policy.load(d)
    ann = signin.rights_of(pol, "ANN@wexby.test ", "Ann Smith")
    assert (ann.id, ann.owner, ann.rights, ann.read_only, ann.said()) == \
        ("ann@wexby.test", True, ("release", "go", "ship"), False, "owner")
    bo = signin.rights_of(pol, "bo@wexby.test", "Bo Lind")       # through `aliases`, as on the board
    assert (bo.id, bo.owner, bo.rights, bo.said()) == ("bo", False, ("release", "go"), "release, go")
    cara = signin.rights_of(pol, "cara@wexby.test", "Cara Diaz")
    assert (cara.rights, cara.read_only, cara.said()) == ((), True, "read only")
    assert signin.rights_of(pol, "builder@wexby.test").agent


def test_the_header_names_a_person_by_a_name_and_a_login_only_when_nothing_else_names_them(tmp_path):
    """The header's name (the canvas's AppShell: "Olivia"): the one Multica gives when it reads as a name, else a name
    people.yml's `aliases` give the person's id (`Ann: ann@wexby.test`, where Multica gives the login "annsmith"),
    else Multica's name as it is."""
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, d / name)
    (d / "people.yml").write_text(PEOPLE + "  Ann: ann@wexby.test\n")
    pol = policy.load(d)
    assert signin.called(pol, signin.rights_of(pol, "ann@wexby.test", "annsmith")) == "Ann"
    assert signin.called(pol, signin.rights_of(pol, "ann@wexby.test", "Ann Smith")) == "Ann Smith"
    assert signin.called(pol, signin.rights_of(pol, "bo@wexby.test", "Bo Lind")) == "Bo Lind"
    assert signin.called(pol, signin.rights_of(pol, "cara@wexby.test", "cara")) == "cara"     # the login, last


def test_a_refusal_names_the_multica_it_asked_and_says_which_case_it_is(multica):
    """STK-3177: a token refused, a Multica not reached, an account outside the workspace and a Multica in trouble each
    say so, with the host the token went to, so a token sent to the wrong Multica reads as that."""
    host = re.escape(multica.url.removeprefix("http://"))
    check = signin.multica_check(multica.url, "wexby")
    assert check("tok-ann") == ("ann@wexby.test", "Ann Smith")
    with pytest.raises(signin.SignInRefused, match=f"^Multica at {host} did not accept that token. Check that it was "
                                                   "made on that Multica and copied whole."):
        check("tok-nobody")
    with pytest.raises(signin.SignInRefused, match=f"^That account is not in the workspace wexby on Multica at {host}."):
        check("tok-elsewhere")
    with pytest.raises(signin.SignInRefused, match="^Mandately could not reach Multica at 127.0.0.1:9, so your token "
                                                   "was not checked."):
        signin.multica_check("http://127.0.0.1:9", "wexby")("tok-ann")
    multica.down = True
    with pytest.raises(signin.SignInRefused, match=f"^Multica at {host} answered 503, so your token was not checked"):
        check("tok-ann")


def test_the_sign_in_asks_the_multica_the_watch_reads_never_multica_cloud(repo, tmp_path, multica, monkeypatch):
    """STK-3177: with no MULTICA_SERVER_URL and no `board.server`, the watch's board connection reads the multica CLI's
    login; the sign-in sends a person's token to that server, and nothing goes to Multica Cloud."""
    home = tmp_path / "home"
    (home / ".multica" / "profiles" / "wx").mkdir(parents=True)
    (home / ".multica" / "config.json").write_text(json.dumps({"server_url": multica.url, "token": "tok-watch"}))
    (home / ".multica" / "profiles" / "wx" / "config.json").write_text(
        json.dumps({"server_url": "http://dl.example:8080", "token": "tok-dl"}))
    sent: list[str] = []
    real = mhttp.urllib_transport

    def transport(method, url, headers, body, timeout=60):
        sent.append(urlsplit(url).netloc)
        return real(method, url, headers, body, timeout)

    monkeypatch.setattr(mhttp, "urllib_transport", transport)
    rules = policy.load(repo / ".mandately")
    board = {"kind": "multica", "workspace": "wexby"}
    team = signin.team_from(lambda: rules, {"board": board}, {}, home=home)
    assert team.server == multica.url == madapter.board_server(env={}, home=home)
    assert madapter.MulticaBoard("wexby", env={}, home=home).http.base == multica.url     # the watch's own board
    _, person = team.sign_in("tok-ann")
    assert person.id == "ann@wexby.test"
    with pytest.raises(signin.SignInRefused, match=re.escape(f"Multica at {urlsplit(multica.url).netloc} did not")):
        team.sign_in("tok-nobody")
    assert sent and set(sent) == {urlsplit(multica.url).netloc}
    assert "/api/me" in multica.calls
    # found as the watch finds it: a profile's login, `board.server`, MULTICA_TOKEN's server; Cloud only as its board is
    assert signin.team_from(lambda: rules, {"board": {**board, "profile": "wx"}}, {}, home=home).server == \
        "http://dl.example:8080"
    assert signin.team_from(lambda: rules, {"board": {**board, "server": "http://own.example"}}, {}, home=home).server \
        == "http://own.example"
    assert signin.team_from(lambda: rules, {"board": board}, {"MULTICA_TOKEN": "t", "MULTICA_SERVER_URL": "http://a.example"},
                            home=home).server == "http://a.example"
    assert signin.team_from(lambda: rules, {"board": board}, {"MULTICA_TOKEN": "t"}, home=home).server == madapter.CLOUD
    assert signin.team_from(lambda: rules, {"board": board}, {}, home=tmp_path / "nobody").server == madapter.CLOUD
    # under the stack, MULTICA_SERVER_URL still wins
    assert signin.team_from(lambda: rules, {"board": {**board, "server": "http://own.example"}},
                            {"MULTICA_SERVER_URL": "http://multica-backend:8080"}, home=home).server == \
        "http://multica-backend:8080"


def test_a_session_ends_when_its_token_is_revoked_or_its_day_is_over(tmp_path):
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, d / name)
    (d / "people.yml").write_text(PEOPLE)
    pol, now, good = policy.load(d), [1000.0], {"tok-ann"}

    def check(token):
        if token not in good:
            raise signin.SignInRefused("Multica did not accept that token.")
        return "ann@wexby.test", "Ann Smith"
    team = signin.Team(rules=lambda: pol, check=check, clock=lambda: now[0])
    sid, person = team.sign_in("tok-ann")
    assert person.owner and team.session(sid)[1] == person
    now[0] += team.recheck() - 1
    good.clear()                                   # revoked in Multica: still trusted until the next check
    assert team.session(sid) is not None
    now[0] += 2
    assert team.session(sid) is None and team.session(sid) is None     # asked again, refused, signed out
    good.add("tok-ann")
    sid, _ = team.sign_in("tok-ann")
    now[0] += team.ttl() + 1
    assert team.session(sid) is None
    with pytest.raises(signin.SignInRefused, match="agent's account"):
        signin.Team(rules=lambda: pol, check=lambda t: ("builder@wexby.test", "Builder")).sign_in("tok-builder")
    for bad in ("", "  ", "two words", "x" * 5000):
        with pytest.raises(signin.SignInRefused):
            team.sign_in(bad)
    for _ in range(signin.MAX_FAILS):
        with pytest.raises(signin.SignInRefused, match="did not accept"):
            team.sign_in("tok-wrong")
    with pytest.raises(signin.SignInRefused, match="Too many sign-ins failed"):
        team.sign_in("tok-ann")
    now[0] += 61
    assert team.sign_in("tok-ann")[1].owner


def test_a_multica_that_does_not_answer_the_recheck_signs_nobody_out(tmp_path):
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, d / name)
    (d / "people.yml").write_text(PEOPLE)
    pol, now, down, calls, meanwhile = policy.load(d), [1000.0], [False], [], []

    def check(token):
        calls.append(token)
        if down[0]:
            now[0] += signin.RETRY + 1             # a Multica that hangs answers 503 only after the HTTP timeouts
            if len(calls) == 2:
                meanwhile.append(team.session(sid))  # the page's other calls while this recheck waits
            raise signin.SignInRefused("Multica answered 503, so your token was not checked.", "down")
        return "ann@wexby.test", "Ann Smith"
    team = signin.Team(rules=lambda: pol, check=check, clock=lambda: now[0])
    sid, person = team.sign_in("tok-ann")
    signed_in = now[0]
    now[0] += team.recheck() + 1
    down[0] = True                                 # Multica restarts or answers 503: the token was not refused
    assert team.session(sid)[1] == person
    assert meanwhile[0][1] == person               # kept, and not asked a second time while the first runs
    now[0] += signin.RETRY - 1
    assert team.session(sid)[1] == person          # RETRY counts from Multica's answer, not from when it was asked
    assert calls == ["tok-ann"] * 2                # sign-in, then the one recheck
    assert team.sessions_of("ann@wexby.test", sid)[0]["checked"] == signin._iso(signed_in)  # no yes was heard
    down[0] = False
    now[0] += 1
    assert team.session(sid)[1] == person          # still signed in once Multica is back, and asked again then
    assert len(calls) == 3
    assert team.sessions_of("ann@wexby.test", sid)[0]["checked"] == signin._iso(now[0])


# --- sessions that outlive a restart (STK-3042) ---------------------------------------------------------------------
def rules_with(tmp_path, hours=None) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    d.mkdir(exist_ok=True)
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, d / name)
    (d / "people.yml").write_text(PEOPLE + (f"session_hours: {hours}\n" if hours is not None else ""))
    return policy.load(d)


def teams(tmp_path, pol, key: str | None, good: set | None = None, clock=None):
    """team(): the stack's sign-in as one start of the service makes it, with the sessions file in its state folder."""
    good = {"tok-ann"} if good is None else good
    now = clock or [1000.0]

    def check(token):
        if token not in good:
            raise signin.SignInRefused("Multica did not accept that token.")
        return "ann@wexby.test", "Ann Smith"
    return lambda k=key: signin.Team(rules=lambda: pol, check=check, clock=lambda: now[0],
                                     store=tmp_path / "state" / signin.STORE, key=k), now, good


def test_a_session_outlives_a_restart_and_its_file_holds_no_token(tmp_path):
    key = base64.urlsafe_b64encode(b"k" * 32).decode()
    team, now, _ = teams(tmp_path, rules_with(tmp_path), key)
    sid, person = team().sign_in("tok-ann")
    after = team()                                   # the stack restarted: a new process, the same state folder
    got = after.session(sid)
    assert got is not None and got[1] == person and got[0].token == "tok-ann"
    assert after.names() == {"ann@wexby.test": "Ann Smith"}
    held = (tmp_path / "state" / signin.STORE)
    assert oct(held.stat().st_mode & 0o777) == "0o600"
    text = held.read_text()
    assert "tok-ann" not in text and sid not in text and got[0].csrf not in text   # the token and the cookie: never
    after.sign_out(sid)
    assert team().session(sid) is None               # signed out: gone from the file too


def test_a_changed_or_missing_key_signs_everyone_in_again(tmp_path):
    key = base64.urlsafe_b64encode(b"k" * 32).decode()
    other = base64.urlsafe_b64encode(b"o" * 32).decode()
    team, now, _ = teams(tmp_path, rules_with(tmp_path), key)
    sid, _ = team().sign_in("tok-ann")
    assert team(other).session(sid) is None          # a changed key reads no session
    assert team(key).session(sid) is None            # and the file it read is the new key's, empty
    (tmp_path / "bare").mkdir()
    keyless, _, _ = teams(tmp_path / "bare", rules_with(tmp_path / "bare"), None)
    sid, _ = keyless().sign_in("tok-ann")            # no key: memory only, as before, and nothing is written
    assert keyless().session(sid) is None and not (tmp_path / "bare" / "state" / signin.STORE).exists()


def test_the_session_length_is_people_yml_session_hours_and_12_by_default(tmp_path):
    key = base64.urlsafe_b64encode(b"k" * 32).decode()
    for hours, alive, gone in ((None, 11.9, 12.1), (168, 167.9, 168.1)):
        sub = tmp_path / str(hours)
        sub.mkdir()
        team, now, _ = teams(sub, rules_with(sub, hours), key)
        t = team()
        sid, _ = t.sign_in("tok-ann")
        assert f"Max-Age={(hours or 12) * 3600}" in t.cookie(sid)
        now[0] += alive * 3600
        assert team().session(sid) is not None       # rechecked with Multica, across a restart too
        now[0] = 1000.0 + gone * 3600
        assert team().session(sid) is None
    (tmp_path / "bad").mkdir()
    for bad in (0, 2161, "a week"):
        with pytest.raises(policy.PolicyError, match="is a whole number of hours from 1 to 2160"):
            rules_with(tmp_path / "bad", bad)


def test_the_session_length_and_its_recheck_are_the_default_packs_rows(tmp_path):
    rows = policy.default_document("people.yml")
    pol = rules_with(tmp_path)                       # a people.yml that names neither
    assert (pol.session_hours, pol.session_recheck_min) == (rows["session_hours"], rows["session_recheck_min"])
    team = signin.Team(rules=lambda: pol, check=lambda t: ("ann@wexby.test", "Ann Smith"))
    assert team.ttl() == rows["session_hours"] * 3600 and team.recheck() == rows["session_recheck_min"] * 60
    (tmp_path / ".mandately" / "people.yml").write_text(PEOPLE + "session_recheck_min: 5\n")
    assert policy.load(tmp_path / ".mandately").session_recheck_min == 5
    (tmp_path / ".mandately" / "people.yml").write_text(PEOPLE + "session_recheck_min: 61\n")
    with pytest.raises(policy.PolicyError, match="is a whole number of minutes from 1 to 60"):
        policy.load(tmp_path / ".mandately")


def test_a_revoked_token_still_ends_its_session_after_a_restart(tmp_path):
    key = base64.urlsafe_b64encode(b"k" * 32).decode()
    team, now, good = teams(tmp_path, rules_with(tmp_path), key)
    sid, _ = team().sign_in("tok-ann")
    good.clear()                                     # revoked in Multica
    now[0] += team().recheck() + 1
    assert team().session(sid) is None
    good.add("tok-ann")
    assert team().session(sid) is None               # ended for good: gone from the file


# --- the stack's server ----------------------------------------------------------------------------------------------
def test_the_stack_asks_for_the_sign_in_before_anything_and_refuses_a_wrong_token(stack):
    status, _, data = call(stack, "GET", "/api/session")
    assert status == 401 and data["mode"] == "team" and not data["signed_in"] and data["workspace"] == "wexby"
    assert call(stack, "GET", "/api/state")[0] == 401
    assert call(stack, "GET", "/api/state", headers={"X-Mand-Token": "anything"})[0] == 401
    status, head, data = call(stack, "POST", "/api/sign-in", {"token": "tok-nobody"})
    assert status == 401 and "set-cookie" not in head
    assert data["error"] == (f"Multica at {stack.multica_host} did not accept that token. Check that it was made on "
                             "that Multica and copied whole. If it was revoked, make a new one under API Tokens.")
    status, _, data = call(stack, "POST", "/api/sign-in", {"token": "tok-elsewhere"})
    assert status == 401 and "not in the workspace wexby" in data["error"]
    status, _, page = call(stack, "GET", "/")
    assert status == 200 and b'<div id="root">' in page      # the app's page, which draws the sign-in


def test_a_signed_in_person_gets_their_name_rights_and_a_session_of_their_own(stack):
    status, head, data = call(stack, "POST", "/api/sign-in", {"token": "tok-ann"})
    assert status == 200
    cookie = head["set-cookie"]
    assert cookie.startswith(f"{signin.COOKIE}=") and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert "Secure" not in cookie                             # on loopback; MANDATELY_UI_URL https adds it
    assert data["person"] == {"id": "ann@wexby.test", "name": "Ann Smith", "owner": True, "called": "Ann Smith",
                              "rights": ["release", "go", "ship"], "read_only": False, "said": "owner",
                              "summary": "owner"}
    assert data["links"] == {"board": "https://multica.example", "hatchet": "http://localhost:8888",
                             "grafana": "http://localhost:3000"}
    h = {"Cookie": cookie.split(";")[0], "X-Mand-Token": data["token"]}
    status, _, state = call(stack, "GET", "/api/state", headers=h)
    assert status == 200 and {f["path"] for f in state["files"]} >= {"people.yml", "connections.yml"}
    status, _, f = call(stack, "GET", "/api/file?path=people.yml", headers=h)
    assert status == 200 and f["text"] == PEOPLE and f["versions"][0]["subject"] == "The rules from mand init"
    assert call(stack, "GET", "/api/state", headers={**h, "X-Mand-Token": "stolen"})[0] == 403
    assert call(stack, "GET", "/api/state", headers={"X-Mand-Token": data["token"]})[0] == 401
    status, _, me = call(stack, "GET", "/api/session", headers={"Cookie": h["Cookie"]})
    assert status == 200 and me["person"]["said"] == "owner" and me["token"] == data["token"]
    status, head, _ = call(stack, "POST", "/api/sign-out", headers=h)
    assert status == 200 and "Max-Age=0" in head["set-cookie"]
    assert call(stack, "GET", "/api/state", headers=h)[0] == 401


def test_another_apps_cookie_on_the_same_host_does_not_sign_the_person_out(stack):
    """A browser sends every cookie localhost holds, from any port: one http.cookies cannot read (a JSON value, a
    space, a reserved name) before the session's hid it, and every call came back signed out."""
    h, _ = sign_in(stack, "tok-ann")
    for before in ('ph_x_posthog={"distinct_id":"a b"}', "foo=bar baz", "Path=/", "x=\\u00e9"):
        mixed = {**h, "Cookie": f"{before}; {h['Cookie']}; after=1"}
        assert call(stack, "GET", "/api/state", headers=mixed)[0] == 200, before
    assert signin.sid_of("") is None and signin.sid_of("mand_session=") is None
    assert signin.sid_of("a=1; mand_session=abc ; b=2") == "abc"


def test_rights_follow_people_yml_and_nothing_is_written_from_the_stack(stack, repo, tmp_path):
    bo, person = sign_in(stack, "tok-bo")
    assert (person["id"], person["said"], person["read_only"]) == ("bo", "release, go", False)
    cara, person = sign_in(stack, "tok-cara")
    assert (person["said"], person["read_only"]) == ("read only", True)
    status, _, data = call(stack, "POST", "/api/sign-in", {"token": "tok-builder"})
    assert status == 401 and "agent's account" in data["error"]
    save = {"path": "people.yml", "text": PEOPLE.replace("ship: []", "ship: [bo]"), "hash": None}
    status, _, data = call(stack, "POST", "/api/save", save, headers=bo)
    assert status == 403 and data["error"].startswith("Nothing is written on your stack's server: Save opens a pull request")
    status, _, data = call(stack, "POST", "/api/save", save, headers=cara)
    assert status == 403 and "read-only for you" in data["error"] and "cara@wexby.test" in data["error"]
    assert call(stack, "POST", "/api/edit", {"save": True}, headers=bo)[0] == 403
    status, _, data = call(stack, "POST", "/api/check", {"path": "people.yml", "text": PEOPLE}, headers=cara)
    assert status == 200 and data["ok"]                        # a check reads, so a read-only person may run it
    assert (tmp_path / "state" / "ui-rules" / "people.yml").read_text() == PEOPLE
    assert (repo / ".mandately" / "people.yml").read_text() == PEOPLE


def test_a_right_given_by_a_merged_change_counts_on_the_next_read(stack, repo, monkeypatch):
    cara, person = sign_in(stack, "tok-cara")
    assert person["read_only"]
    (repo / ".mandately" / "people.yml").write_text(PEOPLE.replace("ship: []", "ship: [cara@wexby.test]"))
    sh(repo, "git", "commit", "--quiet", "-am", "Cara may ship")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet", "origin")            # what the watch's pass does
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    status, _, me = call(stack, "GET", "/api/session", headers={"Cookie": cara["Cookie"]})
    assert status == 200 and me["person"]["said"] == "ship"


def test_another_site_and_another_name_are_refused(stack, repo, tmp_path, multica):
    h, _ = sign_in(stack, "tok-ann")
    port = stack.server_address[1]
    status, _, _ = call(stack, "POST", "/api/check", {"path": "people.yml", "text": PEOPLE},
                        headers={**h, "Origin": "https://evil.example"})
    assert status == 403
    assert call(stack, "POST", "/api/sign-in", {"token": "tok-ann"}, headers={"Origin": "https://evil.example"})[0] == 403
    assert call(stack, "POST", "/api/check", {"path": "people.yml", "text": PEOPLE},
                headers={**h, "Origin": f"http://127.0.0.1:{port}"})[0] == 200
    assert call(stack, "GET", "/api/session", headers={"Host": "mandately.wexby.test"})[0] == 403
    behind = admin.serve_team(repo, tmp_path / "proxied", "127.0.0.1:0",
                              {**ENV, "MULTICA_SERVER_URL": multica.url, "MANDATELY_UI_URL": "https://mandately.wexby.test"},
                              announce=lambda _: None)
    threading.Thread(target=behind.serve_forever, daemon=True).start()
    try:
        status, head, _ = call(behind, "POST", "/api/sign-in", {"token": "tok-ann"},
                               headers={"Host": "mandately.wexby.test", "Origin": "https://mandately.wexby.test"})
        assert status == 200 and "Secure" in head["set-cookie"]      # behind the team's TLS proxy
        # the same page opened on this machine (an SSH tunnel's http://localhost): no Secure, which Safari would not
        # keep there, so its sign-in came back signed out on every load
        status, head, _ = call(behind, "POST", "/api/sign-in", {"token": "tok-ann"})
        assert status == 200 and "Secure" not in head["set-cookie"]
        status, head, _ = call(behind, "POST", "/api/sign-out", headers={"Host": "mandately.wexby.test"})
        assert "Max-Age=0" in head["set-cookie"] and "Secure" in head["set-cookie"]
    finally:
        behind.shutdown()
        behind.server_close()


def test_the_stack_needs_a_multica_board_and_merged_rules(repo, tmp_path, multica):
    (repo / ".mandately" / "connections.yml").write_text("git:\n  kind: github\n")
    sh(repo, "git", "commit", "--quiet", "-am", "No board")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    with pytest.raises(signin.NotConnected, match="needs a Multica board"):
        admin.serve_team(repo, tmp_path / "ui", "127.0.0.1:0", {"MULTICA_SERVER_URL": multica.url})
    with pytest.raises(CliError, match="like 127.0.0.1:8780"):
        admin.serve_team(repo, tmp_path / "ui", "8780", {})


def test_mand_local_admin_stays_without_a_sign_in(repo):
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, _, data = call(srv, "GET", "/api/session")
        assert (status, data) == (200, {"mode": "local", "not_built": admin.NOT_BUILT, "issue_link": None,
                                        "rules_docs": admin.rules_docs(), "rule_words": admin.rule_words(),
                                        "paths": page.paths()})      # each view's address in the app (the UI kit's plan, STK-4284)
        assert call(srv, "POST", "/api/sign-in", {"token": "tok-ann"}, headers={"X-Mand-Token": "t0ken"})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


# --- the page in a browser -------------------------------------------------------------------------------------------
def test_the_page_signs_in_shows_the_person_and_switches_off_what_is_not_built(stack, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(stack.url)
        form = page.locator("[data-sign-in]")
        form.wait_for()
        assert page.locator("h1").inner_text() == "Sign in to Mandately"
        assert "workspace wexby" in form.inner_text() and page.locator("[data-person]").count() == 0
        assert page.locator("[data-side]").is_hidden()
        page.fill("#mand-token", "tok-nobody")                 # a wrong or expired token
        page.click("text=Sign in with Multica >> nth=-1")
        page.wait_for_selector("[data-sign-in-status].bad")
        assert f"Multica at {stack.multica_host} did not accept that token." in \
            page.locator("[data-sign-in-status]").inner_text()
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-person]")
        assert page.locator("[data-person]").inner_text() == "Ann Smith\nowner · signed in with Multica"
        page.wait_for_selector("[data-main][data-shown='area:overview'] .studio h1")   # the rules read: the stack's home
        assert page.evaluate("location.pathname") == "/overview"
        # the rules as merged on main, passing their check: the header says nothing of them (the canvas's AppShell)
        assert page.locator("[data-banner=check], [data-banner=laptop]").count() == 0
        page.locator("[data-out=board]").wait_for()             # the links out are Overview's, not the header's
        assert page.locator("header [data-out], header a[target=_blank]").count() == 0
        links = {a.get_attribute("data-out"): a.get_attribute("href") for a in page.locator("a[data-out]").all()}
        assert links == {"board": "https://multica.example", "hatchet": "http://localhost:8888",
                         "grafana": "http://localhost:3000"}
        from stack_page import open_view
        open_view(page, stack.url, "file:people.yml")               # its page in the app, Settings > Files (STK-4287)
        main = page.locator("[data-main][data-shown='file:people.yml']")
        main.locator("[data-tab=text]").click()                      # a section's link (STK-5474)
        pr = main.locator("[data-file-pr]").first                  # Save opens a pull request here (STK-3078)
        pr.wait_for()
        assert pr.locator("button").inner_text() == "Open as a pull request" and pr.locator("button").is_disabled()
        assert pr.locator(".hint").inner_text() == "Change the text first: it holds your rules as merged."
        open_view(page, stack.url, "file:guides.yml")               # the default pack's file, not in the folder
        main = page.locator("[data-main][data-shown='file:guides.yml']")
        main.locator("[data-tab=text]").click()                      # the Text section's own: off until the text changes
        assert main.get_by_role("button", name="Open as a pull request", exact=True).is_disabled()
        assert main.locator("[data-write-pack='guides.yml']").is_enabled()   # Files writes the pack's text as it is
        page.reload()                                           # the session outlives a reload
        page.wait_for_selector("[data-person]")
        assert page.locator("[data-sign-out]").is_hidden()      # Sign out is in your menu, not the header's row
        _sign_out(page)
        page.wait_for_selector("[data-sign-in]")
        assert page.locator("[data-person]").count() == 0
        page.reload()
        page.wait_for_selector("[data-sign-in]")
        assert errors == []
    finally:
        page.close()


def test_a_person_without_rights_signs_in_read_only(stack, browser):
    page = browser.new_page(viewport={"width": 390, "height": 900})
    try:
        page.goto(stack.url)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.locator("[data-who-open]").click()                 # a phone shows your mark: your menu names you
        assert page.locator("[data-who-says]").inner_text() == "Cara Diaz\nread only · signed in with Multica"
    finally:
        page.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_the_sign_in_is_one_panel_in_the_middle_that_names_the_workspace_and_where_the_token_goes(stack, browser, width):
    """STK-3177: one centred panel, a heading on one line that is not the button's words, a link to make a token, where
    the token goes, and the workspace in the bar; nothing wider than the window."""
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(stack.url)
        form = page.locator("[data-sign-in]")
        form.wait_for()
        box, head = form.bounding_box(), page.locator("[data-sign-in] h1")
        assert abs((box["x"] + box["width"] / 2) - width / 2) <= 2            # in the middle, not pinned to the left
        assert box["width"] <= 30 * 16 + 1 and (width < 600 or box["width"] >= 400)
        assert head.inner_text() != page.locator("[data-sign-in] button[type=submit]").inner_text()
        size = float(head.evaluate("e => parseFloat(getComputedStyle(e).lineHeight)"))
        assert head.bounding_box()["height"] < size * 1.5                       # one line, at desktop and on a phone
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        link = page.locator("[data-tokens-link]")
        assert link.inner_text() == "Open your Multica settings"
        assert link.get_attribute("href") == "https://multica.example/wexby/settings"
        assert f"your team's Multica at {stack.multica_host} only" in page.locator("[data-token-goes]").inner_text()
        space = page.locator("[data-team]")
        assert space.is_visible() and space.locator("[data-team-shown]").inner_text() == "wexby"
        assert space.get_attribute("title") == "Workspace wexby"
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-who-open]")                               # you, signed in
        menu = page.locator("[data-side]") if width > 760 else page.locator("[data-menu]")    # a phone: behind Menu
        menu.wait_for()
        assert menu.is_visible()
        if width > 760:                                  # signed in: the workspace beside Mandately; on a phone, the state
            assert space.locator("[data-team-shown]").inner_text() == "wexby"
        else:
            assert not space.is_visible()
        assert page.locator(".layout.alone").count() == 0                       # the shell keeps its menu column
        assert errors == []
    finally:
        page.close()


# --- the shell (STK-3070, UI2, UI4, UI5): the areas, Not built yet, the three layers and a person's word ---------------
# An area whose screen comes later (STK-3709, UI29): {view: (key, title, issue)}, the issue an item of STK-3667.


def _signed_in(stack, browser, width=1280):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(stack.url)                                      # signed out, /api/session answers 401: not an error
    page.fill("#mand-token", "tok-ann")
    page.click("button[type=submit]")
    page.wait_for_selector("[data-main][data-shown] .studio h1")
    page.on("console", lambda m: m.type == "error" and page.errors.append(m.text))
    return page


def _sign_out(page):
    """Sign out as a person does: open your menu (you, in the header's right end) and press Sign out in it."""
    page.locator("[data-who-open]").click()
    page.locator("[data-who-menu] [data-sign-out]").click()


def _menu(page):
    """At a phone's width the menu sits behind Menu (STK-3709, the canvas's AppPhone): open it, once."""
    if page.locator("[data-menu]").is_visible() and page.locator(".layout.menu-open").count() == 0:
        page.locator("[data-menu]").click()


def _view(page, view):
    """Open a view at its address in the app (the UI kit's inventory, decision 1), mand admin's own token kept."""
    from urllib.parse import urlsplit
    from stack_page import _own_token, open_view
    u = urlsplit(page.url)
    open_view(page, f"{u.scheme}://{u.netloc}", view, token=_own_token(page.url))


def test_the_session_names_what_is_not_built_and_where_its_issue_is(stack, repo, tmp_path, multica):
    _, _, data = call(stack, "POST", "/api/sign-in", {"token": "tok-ann"})
    assert data["issue_link"] == "https://multica.example/wexby/issues/{ref}"      # notify.link's shape
    assert data["tokens_link"] == "https://multica.example/wexby/settings"         # where a person makes a token
    assert data["multica"] == urlsplit(multica.url).netloc                          # where the token goes
    from mandately.cli import page
    screens = {k for s in page.found() for k in s.not_built}               # each screen's own (cli/page.py)
    assert set(data["not_built"]) == screens == set(admin.NOT_BUILT)
    assert "save" not in data["not_built"]                                      # built: STK-3078
    assert "rules_pr" not in data["not_built"]                                  # built: STK-2976
    assert "word" not in data["not_built"]                                      # built: STK-3069
    assert "record" not in data["not_built"]                                    # built: STK-3103
    assert {"overview", "watch"} & set(data["not_built"]) == set()              # built: STK-3072
    assert "inbox" not in data["not_built"]                                     # built: STK-2971
    assert "agents" not in data["not_built"]                                    # built: STK-3077
    assert all(nb["issue"].startswith("STK-") and nb["what"] for nb in data["not_built"].values())
    bare = admin.serve_team(repo, tmp_path / "bare", "127.0.0.1:0", {"MULTICA_SERVER_URL": multica.url},
                            announce=lambda _: None)                            # no MULTICA_APP_URL: a key, no link
    threading.Thread(target=bare.serve_forever, daemon=True).start()
    try:
        assert call(bare, "GET", "/api/session")[2]["issue_link"] is None
        assert call(bare, "GET", "/api/session")[2]["tokens_link"] is None
    finally:
        bare.shutdown()
        bare.server_close()


@pytest.mark.parametrize("width", [1280, 390])
def test_the_shell_shows_every_area_in_the_menu(stack, browser, width):
    import stack_page                       # the menu, each screen's test file gives
    page = _signed_in(stack, browser, width)
    try:
        page.locator("[data-main][data-shown='area:overview'] .studio h1").wait_for()   # the stack opens on Overview,
        assert page.evaluate("location.pathname") == "/overview"                       # its home, from `/`
        side = page.locator(".side [data-view]")                               # a phone: Inbox, then Overview
        page.locator(".side [data-view]").first.wait_for(state="attached")    # drawn once /api/counts answers
        heads = page.locator(".side .sec-h")
        views = "els => els.map((e) => e.dataset.view)"
        assert side.evaluate_all(views) == stack_page.menu(phone=width <= 760, settings=False)       # the work menu,
        assert heads.evaluate_all("els => els.map((e) => e.textContent)") == ["Work", "Agents", "Reports"]
        _menu(page)                                      # then the settings menu its foot swaps in (STK-5188)
        page.locator(".side [data-menu-swap=settings]").click()
        assert side.evaluate_all(views) == stack_page.menu(phone=width <= 760, settings=True)
        assert heads.evaluate_all("els => els.map((e) => e.textContent)") == ["Setup", "Company", "Flows"]
        page.locator("[data-watch-badge]").wait_for()
        assert page.locator("[data-watch-badge]").inner_text() == "Rules on · writes off"    # the pill's state
        _view(page, "area:overview")                                           # the links out work today
        page.wait_for_selector("a[data-out]")                                  # drawn once /api/overview answers
        outs = {a.get_attribute("data-out"): a.get_attribute("href") for a in page.locator("a[data-out]").all()}
        assert outs == {"board": "https://multica.example", "hatchet": "http://localhost:8888",
                        "grafana": "http://localhost:3000"}
        record = page.locator("[data-overview] a[data-record]")              # the record's row opens Record
        assert record.get_attribute("href") == "/record"
        _view(page, "flow:request")                                           # a flow opens in it
        assert page.locator(".studio h1").inner_text() == "Issues"
        page.locator("[data-home]").click()                                   # the mark goes home: Overview
        page.locator("[data-main][data-shown='area:overview'] .studio h1").wait_for()
        assert page.errors == []
    finally:
        page.close()


def test_each_phase_shows_its_layers_and_core_opens_read_only_until_edit_rules(stack, browser):
    page = _signed_in(stack, browser)
    try:
        _view(page, "flow:request")
        phases = page.get_by_role("tablist", name="The playbook's phases")
        for i, name in enumerate(["release", "plan", "design", "build", "review", "merge", "follow ups"]):
            phases.locator(".pstep").nth(i).click()
            detail = page.locator(".detail")
            assert detail.locator("h2").inner_text() == name
            assert detail.locator(".col > [data-layer]").evaluate_all("els => els.map((e) => e.dataset.layer)") == \
                ["decide", "decide", "connect"], name
            assert detail.locator("[data-core] [data-layer=core]").count() == 1, name      # Core, on every phase
            assert detail.locator(".adv-b").count() == 0, name                              # collapsed
        phases.locator(".pstep", has_text="build").click()
        head = page.locator("[data-core=ph-change-build] .adv-h")
        assert head.get_attribute("aria-expanded") == "false"
        head.click()
        head = page.locator("[data-core=ph-change-build] .adv-h")
        assert head.get_attribute("aria-expanded") == "true"
        body = page.locator("[data-core=ph-change-build] .adv-b")
        assert "Read-only" in body.inner_text() and body.locator("input:enabled, select:enabled").count() == 0   # selection.yml's values drawn shut (STK-4067)
        body.locator("[data-edit-rules]").click()           # editable: the lifecycle editor's fields, each a setting
        body = page.locator("[data-core=ph-change-build] .adv-b")
        body.locator("[data-lifecycle] input, [data-lifecycle] select").first.wait_for()
        # each value a setting that opens its own pull request once changed: no draft, nothing to open yet
        assert body.locator("[data-setting]").count() > 0 and body.locator("[data-setting-open]").count() == 0
        body.locator("[data-edit-rules]").click()
        page.locator("[data-core=ph-change-build] .adv-h").click()            # Hide closes it again
        assert page.locator("[data-core=ph-change-build] .adv-b").count() == 0
        phases.locator(".pstep", has_text="plan").click()
        page.locator("[data-core=ph-change-plan] .adv-h").click()
        assert "Read-only" in page.locator("[data-core=ph-change-plan] .adv-b").inner_text()
        assert page.locator("[data-draft]").inner_text() == "" and page.errors == []      # the app keeps no draft
    finally:
        page.close()
