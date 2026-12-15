# SPDX-License-Identifier: BUSL-1.1
"""The sign-in of the UI the stack serves (STK-3068, UI13): a person signs in with their Multica token, and their rights
come from people.yml.

The page sends the token once. It goes to the team's own Multica, the server the watch's board connection talks to, never
anywhere else (STK-3177: a self-hosted team's token went to Multica Cloud): `/api/me` says who it belongs to, and the workspace the rules name (connections.yml `board.workspace`) must be one the token reads, so only the team
gets in. The person is their Multica email, through people.yml's `aliases` like any id on the board; their rights are
the ones people.yml gives that person. Someone people.yml gives no right signs in too and sees everything read-only, and
so does a person's deputy, as that person (`rights_of`).

A session sits behind a random cookie the page cannot read, for at most people.yml's `session_hours` (the default
pack's 12 unless it says). Its token is asked about again every people.yml `session_recheck_min` (the default pack's
10): a token revoked in Multica ends the session within that time. A Multica that does not answer ends none: the
token is asked about again a minute later (`RETRY`).
The issue page reads an issue's description with the same token (`multica_describe`, STK-3105), so a person sees only
what their board shows them.

Sessions outlive a restart of the stack (STK-3042) when the stack holds its session key (MANDATELY_SESSION_KEY, which
`mand up` writes once into its .env) and the `cryptography` package (the `sessions` extra, in the stack's image): each
is kept in the state folder's STORE, mode 0600, under the SHA-256 of its cookie, with the person, when it started and
when Multica last said yes, and the token and the page's check sealed together with that key (Fernet: AES with an
HMAC, so a changed sealed value is refused). Neither the token nor the cookie is ever written in the clear. A missing
or changed key reads no session, so everyone signs in again; without the key or the package, sessions live in this
process only, as before, and nothing is written.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urlsplit

from mandately.adapters.http import HttpError, NotConnected, TransportError
from mandately.adapters.multica import MulticaBoard, board_server
from mandately.core import names as core_names
from mandately.core.names import name_of

COOKIE = "mand_session"
STORE = "sessions.json"     # the sessions kept in the stack's state folder, sealed with its session key
MAX_SESSIONS = 1000         # the oldest go first beyond this: a page that signs in again and again holds no memory
MAX_FAILS = 10              # failed sign-ins a minute, from anywhere, before the page waits: no guessing tokens through it
SHOWN = 3                   # the rights the header names beside a person's name; their menu names every one (STK-4017)
HANDLE = 12                 # a session's handle on Settings > You: the start of its hash, never a cookie that works
RETRY = 60                  # seconds a session waits to ask Multica again, after a recheck it did not answer


SCENARIOS = ("wrong_token", "not_in_workspace", "agent", "down", "signed_out", "empty", "too_many")


class SignInRefused(ValueError):
    """A sign-in Multica or the rules refused, with the words the page shows and its scenario (the canvas's AppSignIn,
    one of SCENARIOS), which the page draws as its own line: a wrong token, an account not in the workspace, an
    agent's account, a Multica that did not answer, or no token."""

    def __init__(self, message: str, scenario: str = "wrong_token"):
        super().__init__(message)
        self.scenario = scenario


@dataclass(frozen=True)
class Person:
    """Who signed in: their id in people.yml (their Multica email, or what `aliases` maps it to), the name Multica
    gives, and what people.yml lets them do."""
    id: str
    name: str
    owner: bool = False
    rights: tuple[str, ...] = ()
    agent: bool = False
    deputy: str | None = None       # the deputy's own account, signed in as its person with their read rights alone

    @property
    def read_only(self) -> bool:
        return not self.owner and not self.rights

    def said(self) -> str:
        """How the page names their rights, every one, in their menu: "owner", "release, go" or "read only"."""
        if self.owner:
            return "owner"
        return ", ".join(self.rights) if self.rights else "read only"

    def summary(self) -> str:
        """Their rights as the header says them under their name, short for anyone: `said` up to SHOWN rights, else
        the first SHOWN and how many more ("release, go, ship and 11 more"). At 1280 px a releaser's 14 rights by name
        cut the team, the watch's line and Go to to a few letters each (STK-4017); their menu says `said`."""
        if self.owner or len(self.rights) <= SHOWN:
            return self.said()
        return f"{', '.join(self.rights[:SHOWN])} and {len(self.rights) - SHOWN} more"

    def json(self) -> dict:
        return {"id": self.id, "name": self.name, "owner": self.owner, "rights": list(self.rights),
                "read_only": self.read_only, "said": self.said(), "summary": self.summary(),
                **({"deputy": self.deputy} if self.deputy else {})}


def rights_of(policy, email: str, name: str = "") -> Person:
    """The person a Multica email is under the rules, and their rights (core.names `rights_of`, which decides them),
    with the name Multica gives: a person's deputy is named for its person ("Ann's deputy for ann")."""
    r = core_names.rights_of(policy, email)
    if r["deputy"]:
        return Person(r["id"], f"{name or r['deputy']} for {r['id']}", deputy=r["deputy"])
    if r["agent"]:
        return Person(r["id"], name or r["id"], agent=True)
    return Person(r["id"], name or r["id"], owner=r["owner"], rights=r["rights"])




def called(policy, person: Person) -> str:
    """How the page's header names the signed-in person (the canvas's AppShell: "Olivia"), as every screen does."""
    return name_of(policy, person.id, person.name)


def host_of(server: str) -> str:
    """How a refusal names the Multica it asked: its host and port, as a person sees it in an address."""
    return urlsplit(server).netloc or server


def multica_check(server: str, workspace: str) -> Callable[[str], tuple[str, str]]:
    """check(token) -> (email, name): the account a Multica token belongs to, read from the team's own Multica. Raises
    SignInRefused, naming the server it asked, when Multica refuses the token, when it cannot be reached or answers with
    an error, or when the token reads no workspace of that name."""
    host = host_of(server)

    def check(token: str) -> tuple[str, str]:
        board = MulticaBoard(workspace, server=server, token=token, env={})
        board.http.retries = 1                      # a person waits for the answer: one retry, not a minute of them
        board.http.sleep = lambda _s: time.sleep(min(_s, 1.0))
        try:
            me = board.http.get("/api/me") or {}
            email = str(me.get("email") or "").strip().lower()
            if not email:
                raise SignInRefused(f"Multica at {host} gave no email address for that token. Sign in with a "
                                    "person's own token, not an agent's.", "agent")
            board.workspace                         # the token must read the team's workspace
        except HttpError as e:
            if e.status in (401, 403):
                raise SignInRefused(f"Multica at {host} did not accept that token. Check that it was made on that "
                                    "Multica and copied whole. If it was revoked, make a new one under API "
                                    "Tokens.") from e
            raise SignInRefused(f"Multica at {host} answered {e.status}, so your token was not checked. Try again "
                                "in a minute.", "down") from e
        except TransportError as e:
            raise SignInRefused(f"Mandately could not reach Multica at {host}, so your token was not checked. Try "
                                "again in a minute.", "down") from e
        except NotConnected as e:
            raise SignInRefused(f"That account is not in the workspace {workspace} on Multica at {host}. Sign in "
                                "with the account your team invited.", "not_in_workspace") from e
        return email, str(me.get("name") or email)
    return check


def multica_describe(server: str, workspace: str) -> Callable[[str, str], str | None]:
    """describe(token, key) -> the description of issue `key` as the board gives it to that token, for the issue page's
    wish (STK-3105): "" when it has none, None when this token reads nothing of it (another workspace, an issue it may
    not see, or a Multica that does not answer). None says nothing of why, so the page names no other workspace."""
    def describe(token: str, key: str) -> str | None:
        try:
            board = MulticaBoard(workspace, server=server, token=token, env={})
            board.http.retries = 1                  # a person waits for the page: one retry, not a minute of them
            board.http.sleep = lambda _s: time.sleep(min(_s, 1.0))
            issue = board._get(f"/api/issues/{quote(key, safe='')}") or {}
        except (HttpError, TransportError, NotConnected, ValueError):
            return None
        if not isinstance(issue, dict) or str(issue.get("identifier") or key).upper() != key.upper():
            return None
        text = issue.get("description")
        return text if isinstance(text, str) else ""
    return describe


@dataclass
class _Session:
    token: str              # the person's Multica token: memory only
    email: str
    name: str
    csrf: str               # what the page sends back on every call, as X-Mand-Token
    started: float
    checked: float
    retry: float = 0.0      # no recheck before this: none while one runs, none for RETRY after Multica did not answer


@dataclass
class Team:
    """The stack's sign-in: who may open the page and what each person may do.

    `rules()` is the PolicySet now (people.yml as merged on main), read on every call, so a right given or taken by a
    merged pull request counts at once. `check(token)` is `multica_check`'s, or a test's; `describe(token, key)` is
    `multica_describe`'s, an issue's description as the board gives it to that person. `server` is the Multica every
    token goes to (`team_from`), which the page names. `links` are the addresses the
    page links to: the board, Hatchet and Grafana. `hosts` are the names the page may be opened at besides this machine
    (the team's own proxy). `secure` sets the cookie for HTTPS only, for a page behind a TLS proxy."""
    rules: Callable[[], object]
    check: Callable[[str], tuple[str, str]]
    store: Path | None = None           # the sessions file in the state folder; None: sessions in this process only
    key: str | None = None              # the stack's session key, MANDATELY_SESSION_KEY; None: nothing is kept
    workspace: str = ""
    server: str = ""
    describe: Callable[[str, str], str | None] = lambda _token, _key: None
    reader: Callable[[str], object] | None = None     # a person's token -> the board, read as them (`board_reader`)
    links: dict[str, str] = field(default_factory=dict)
    hosts: tuple[str, ...] = ()
    secure: bool = False
    clock: Callable[[], float] = time.time
    _sessions: dict[str, _Session] = field(default_factory=dict)
    _fails: list[float] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _loaded: bool = False

    def keeps(self) -> str:
        """Where a signed-in person's token is kept, for the words under the sign-in's field (UI19): `sealed` in the
        state folder with the stack's session key, or `memory`, this process only, never written."""
        return "sealed" if self._sealer() is not None else "memory"

    def ttl(self) -> int:
        """A session's longest life in seconds: people.yml `session_hours` (core.policy, the default pack's row)."""
        return int(self.rules().session_hours) * 3600

    def recheck(self) -> int:
        """How often a session's token is shown to Multica again, in seconds: people.yml `session_recheck_min`."""
        return int(self.rules().session_recheck_min) * 60

    def _sealer(self):
        """The Fernet that seals what is kept, or None without the key or the package (nothing is kept then)."""
        if not self.store or not self.key:
            return None
        try:
            from cryptography.fernet import Fernet
            return Fernet(self.key.encode())
        except (ImportError, ValueError):
            return None

    def _load(self) -> None:
        """Read the kept sessions once (under the lock): each one the key unseals; one it cannot is dropped, and the
        file written again without it."""
        if self._loaded:
            return
        self._loaded = True
        sealer = self._sealer()
        if sealer is None or not self.store.is_file():
            return
        from cryptography.fernet import InvalidToken
        try:
            kept = json.loads(self.store.read_text()).get("sessions") or {}
        except (OSError, ValueError, AttributeError):
            return
        dropped = False
        for h, rec in kept.items():
            try:
                secret = json.loads(sealer.decrypt(str(rec["sealed"]).encode()))
                self._sessions[h] = _Session(secret["token"], rec["email"], rec["name"], secret["csrf"],
                                             float(rec["started"]), float(rec["checked"]))
            except (InvalidToken, KeyError, TypeError, ValueError):
                dropped = True                  # another key's, or not whole: that person signs in again
        if dropped:
            self._save()                        # nothing another key sealed stays on disk

    def _save(self) -> None:
        """Write the sessions held now (under the lock), sealed, mode 0600, in one rename."""
        sealer = self._sealer()
        if sealer is None:
            return
        kept = {h: {"email": s.email, "name": s.name, "started": s.started, "checked": s.checked,
                    "sealed": sealer.encrypt(json.dumps({"token": s.token, "csrf": s.csrf}).encode()).decode()}
                for h, s in self._sessions.items()}
        self.store.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store.with_name(self.store.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"sessions": kept}, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.store)

    def sign_in(self, token: str) -> tuple[str, Person]:
        """(the session id for the cookie, the person) for a Multica token; SignInRefused in plain words otherwise."""
        token = token.strip() if isinstance(token, str) else ""
        if not token:
            raise SignInRefused("Paste your Multica token to sign in.", "empty")
        if len(token) > 4096 or any(c.isspace() for c in token):
            raise SignInRefused("That is no Multica token. Copy it again from Multica, with nothing around it.")
        now = self.clock()
        with self._lock:
            self._fails[:] = [t for t in self._fails if now - t < 60]
            if len(self._fails) >= MAX_FAILS:
                raise SignInRefused("Too many sign-ins failed in the last minute. Wait a minute, then try again.",
                                    "too_many")
        try:
            email, name = self.check(token)
        except SignInRefused:
            with self._lock:
                self._fails.append(now)
            raise
        person = rights_of(self.rules(), email, name)
        if person.agent:
            raise SignInRefused(f"{person.name} is an agent's account in people.yml. Sign in with your own account.",
                                "agent")
        sid = secrets.token_urlsafe(32)
        with self._lock:
            self._load()
            if len(self._sessions) >= MAX_SESSIONS:
                oldest = min(self._sessions, key=lambda k: self._sessions[k].started)
                del self._sessions[oldest]
            self._sessions[_hash(sid)] = _Session(token, email, name, secrets.token_urlsafe(24), now, now)
            self._save()
        return sid, person

    def names(self) -> dict[str, str]:
        """The name Multica gives each person signed in now, by their Multica email (core.words `names`)."""
        with self._lock:
            self._load()
            return {s.email.strip().lower(): s.name for s in self._sessions.values() if s.name}

    def session(self, sid: str | None) -> tuple[_Session, Person] | None:
        """The session and its person for a cookie, or None when there is none, it is past its life (`ttl`), or its
        token no longer passes Multica's check (asked again every `recheck`, one call at a time, and `RETRY` seconds
        later when Multica does not answer)."""
        if not sid:
            return None
        with self._lock:
            self._load()
            s = self._sessions.get(_hash(sid))
        if s is None:
            return None
        now = self.clock()
        if now - s.started > self.ttl():
            self.sign_out(sid)
            return None
        with self._lock:
            due = now - s.checked > self.recheck() and now >= s.retry
            if due:
                s.retry = float("inf")              # this call asks; the page's others go on as the session was
        if due:
            retry = 0.0
            try:
                s.email, s.name = self.check(s.token)
            except SignInRefused as e:
                if e.scenario != "down":            # a Multica that did not answer refused nothing
                    self.sign_out(sid)
                    return None
                retry = self.clock() + RETRY        # counted from its answer, however long Multica took to give it
            else:
                s.checked = now
                with self._lock:
                    self._save()
            finally:
                s.retry = retry
        person = rights_of(self.rules(), s.email, s.name)
        if person.agent:
            self.sign_out(sid)
            return None
        return s, person

    def sign_out(self, sid: str | None) -> None:
        with self._lock:
            self._load()
            if self._sessions.pop(_hash(sid or ""), None) is not None:
                self._save()

    def sessions_of(self, email: str, sid: str | None) -> list[dict]:
        """Settings > You (STK-3735): the person's own sessions now, newest first, each by a handle that is no cookie
        (the start of its hash), when it started, when Multica last said yes and when it ends; `here` is the one `sid`
        names. Never a token, a cookie or another person's."""
        mine, here, now = email.strip().lower(), _hash(sid or ""), self.clock()
        with self._lock:
            self._load()
            kept = [(h, s) for h, s in self._sessions.items() if s.email.strip().lower() == mine
                    and now - s.started <= self.ttl()]
        return [{"id": h[:HANDLE], "here": h == here, "started": _iso(s.started), "checked": _iso(s.checked),
                 "ends": _iso(s.started + self.ttl())} for h, s in sorted(kept, key=lambda x: -x[1].started)]

    def end(self, email: str, handle: str) -> bool:
        """Sign out one of the person's own sessions by its handle (`sessions_of`); whether there was one to end."""
        mine = email.strip().lower()
        with self._lock:
            self._load()
            found = [h for h, s in self._sessions.items() if isinstance(handle, str) and len(handle) == HANDLE
                     and h.startswith(handle) and s.email.strip().lower() == mine]
            for h in found:
                del self._sessions[h]
            if found:
                self._save()
        return bool(found)

    @staticmethod
    def csrf_ok(s: _Session, sent: str) -> bool:
        return hmac.compare_digest(sent or "", s.csrf)

    def cookie(self, sid: str, max_age: int | None = None, loopback: bool = False) -> str:
        """The Set-Cookie value: readable by this server only (HttpOnly), sent by this site only (SameSite=Strict), for
        the session's life unless `max_age` says (0 ends it). Secure behind the team's TLS proxy, but not for the page
        opened on this machine's own address (`loopback`, an SSH tunnel's http://localhost), where a browser may keep
        no Secure cookie: Safari's sign-in came back signed out on every load."""
        max_age = self.ttl() if max_age is None else max_age
        return (f"{COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
                + ("; Secure" if self.secure and not loopback else ""))


def sid_of(header: str) -> str | None:
    """The session cookie's value from a request's Cookie header, read pair by pair. A browser sends every cookie its
    host holds, from any port, and http.cookies stops reading at the first one it cannot parse (a JSON value, a space):
    another local app's cookie on localhost hid this one, and every call came back signed out."""
    for pair in (header or "").split(";"):
        name, eq, value = pair.strip().partition("=")
        if eq and name.strip() == COOKIE and value.strip():
            return value.strip()
    return None


def _iso(t: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def _hash(sid: str) -> str:
    """What a session is kept under: the SHA-256 of its cookie, so the file never holds a cookie that works."""
    return hashlib.sha256(sid.encode()).hexdigest()



def board_reader(server: str, workspace: str) -> Callable[[str], MulticaBoard]:
    """reader(token) -> the team's board, read with a signed-in person's own Multica token: what a screen shows of the
    board is what that person may read there. Writes stay off."""
    def reader(token: str) -> MulticaBoard:
        board = MulticaBoard(workspace, server=server, token=token, env={})
        board.http.retries = 1                      # a person waits for the answer
        board.http.sleep = lambda _s: time.sleep(min(_s, 1.0))
        return board
    return reader


def team_from(rules: Callable[[], object], conns: dict, env: dict, home: Path | None = None,
              state: Path | None = None) -> Team:
    """The stack's Team from the rules' connections.yml and the service's environment: Multica at MULTICA_SERVER_URL
    (the address the stack reaches it at), else the server the watch's board connection talks to, found the same way
    (`board_server`: `board.server`, else MULTICA_TOKEN's MULTICA_SERVER_URL, else the multica CLI's login for
    `board.profile` under `home`), so Multica Cloud only when that connection is Cloud; the workspace `board.workspace`;
    the page's own public address MANDATELY_UI_URL (its host may open the page, HTTPS makes the cookie Secure); and
    the links MULTICA_APP_URL, HATCHET_URL and GRAFANA_URL. A screen reads the board as the signed-in person
    (`board_reader`). Sessions are kept in `state`'s STORE, sealed with MANDATELY_SESSION_KEY, when both are given."""
    board = conns.get("board") or {}
    if board.get("kind") != "multica" or not board.get("workspace"):
        raise NotConnected("The sign-in needs a Multica board in connections.yml (`board.kind: multica` and "
                           "`board.workspace`).")
    server = env.get("MULTICA_SERVER_URL") or board_server(board.get("server"), board.get("profile"), env, home)
    workspace = str(board["workspace"])
    public = env.get("MANDATELY_UI_URL") or ""
    host = urlsplit(public).netloc.lower() if public else ""
    links = {k: v for k, v in (("board", env.get("MULTICA_APP_URL") or ""), ("hatchet", env.get("HATCHET_URL") or ""),
                               ("grafana", env.get("GRAFANA_URL") or "")) if v.startswith(("http://", "https://"))}
    return Team(rules=rules, check=multica_check(server, workspace), workspace=workspace, server=server,
                store=(state / STORE) if state else None, key=env.get("MANDATELY_SESSION_KEY") or None,
                describe=multica_describe(server, workspace),
                reader=board_reader(server, workspace), links=links,
                hosts=(host,) if host else (), secure=public.startswith("https://"))
