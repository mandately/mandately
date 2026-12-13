# SPDX-License-Identifier: BUSL-1.1
"""`mand admin` on a laptop, pointed at the team's stack (UI35, STK-3976): the same app as the stack's page, with the
same screens on the same data; a banner under the header says it is `mand admin` and names the stack.

The stack is the page `mand page` serves (cli/admin.py `serve_team`), at `--stack`, else MANDATELY_UI_URL (the
stack's own name for the page's address, deploy/.env), else `DEFAULT`: the SSH tunnel `mand up` prints. Nothing in
`.mandately/` names it.

A person signs in on the laptop's page as on the stack's: the token goes to the stack's sign-in once and on to the team's
Multica there (cli/signin.py), never kept here. The laptop keeps the stack's session (its cookie and the session's own
token) in this process's memory only, for one person: whoever holds the address mand admin printed. Every call a screen
makes then goes to the stack with that session (`forward`), from the stack's own origin, so the stack checks the person's
rights as for its own page. The rules files stay the checkout's (`LOCAL`), and so does the Library's save to them.

A stack that does not answer, or answers as no stack's page, leaves the page reading the rules on this machine alone, as
before, and a banner under the header says why and what to do (`down`).
"""
from __future__ import annotations

import json
import threading
from http.cookies import CookieError, SimpleCookie
from urllib.parse import urlsplit

from mandately.adapters.http import TransportError, urllib_transport
from mandately.cli.local import CliError
from mandately.cli.signin import COOKIE     # the stack's session cookie

DEFAULT = "http://localhost:8780"   # the stack's page through the SSH tunnel `mand up` prints (deploy/README.md)
# The calls the laptop answers itself: the rules files in the checkout, and the Library's check and save of them.
LOCAL = frozenset({"/api/state", "/api/file", "/api/version", "/api/check", "/api/save", "/api/edit", "/api/file-head",
                   "/api/file-form", "/api/file-text", "/api/file-pack", "/api/file-versions"})
TIMEOUT = 30                        # seconds a call to the stack waits for its answer
ASKED = 5                           # seconds the page's load waits for the stack to say who is signed in
PASSED = ("content-type", "content-disposition")  # the stack's answer headers the page gets; never its cookie
WHAT_TO_DO = "Open the SSH tunnel that `mand up` printed, or start `mand admin` with `--stack` and your stack's address."


def address(flag: str | None, env: dict) -> str:
    """The stack's address: `--stack`, else MANDATELY_UI_URL, else DEFAULT, with no trailing slash. HTTPS, or HTTP on
    this machine only (the tunnel): the person's Multica token goes there."""
    url = (flag or env.get("MANDATELY_UI_URL") or DEFAULT).strip().rstrip("/")
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.netloc or u.query or u.fragment:
        raise CliError(f"--stack takes your stack's page address, like {DEFAULT}, not {url}.")
    if u.scheme == "http" and (u.hostname or "") not in ("localhost", "127.0.0.1", "::1"):
        raise CliError(f"--stack takes https for another machine, so your Multica token never crosses the network in "
                       f"the clear, not {url}. Open the SSH tunnel mand up printed and use {DEFAULT}.")
    return url


class Stack:
    """The team's stack, as the laptop's page reaches it, and the one session the laptop holds there."""

    def __init__(self, url: str, transport=urllib_transport):
        self.url, self.transport = url, transport
        u = urlsplit(url)
        self.origin = f"{u.scheme}://{u.netloc}"
        self.lock = threading.Lock()
        self.cookie: str | None = None          # the stack's session cookie
        self.csrf: str | None = None            # the session's own token, which every call sends back
        self.why = "did not answer"             # why the last `session` found no stack's page

    @property
    def signed_in(self) -> bool:
        with self.lock:
            return self.cookie is not None

    def _forget(self) -> None:
        with self.lock:
            self.cookie = self.csrf = None

    def _send(self, method: str, path: str, body: bytes | None, timeout: float = TIMEOUT) -> tuple[int, dict, bytes]:
        with self.lock:
            cookie, csrf = self.cookie, self.csrf
        headers = {"Origin": self.origin, "Accept": "application/json"}
        if cookie:
            headers["Cookie"] = f"{COOKIE}={cookie}"
        if csrf:
            headers["X-Mand-Token"] = csrf
        if body is not None:
            headers["Content-Type"] = "application/json"
        return self.transport(method, self.url + path, headers, body, timeout)

    def down(self) -> dict:
        """What the header says when the stack is not there: why (`session`), what to do and the rule that found the
        address."""
        return {"stack": self.url, "down": f"Your stack at `{self.url}` {self.why}.", "do": WHAT_TO_DO,
                "rule": f"`cli/laptop.py` address: `--stack`, else `MANDATELY_UI_URL`, else `{DEFAULT}`"}

    def session(self) -> tuple[int, dict | None]:
        """GET the stack's /api/session as the session held here: (status, its answer), or (0, None) when the stack did
        not answer or answered as no stack's page (the reason in `why`)."""
        try:
            status, _, raw = self._send("GET", "/api/session", None, ASKED)
        except TransportError:
            self.why = "did not answer"
            return 0, None
        data = _json(raw)
        if data is None or data.get("mode") != "team":
            self.why = "answered as no stack's page"
            return 0, None
        if status == 401:
            self._forget()
        elif status == 200 and data.get("token"):
            with self.lock:
                self.csrf = data["token"]
        return status, data

    def sign_in(self, body: bytes) -> tuple[int, dict]:
        """POST the person's token to the stack's sign-in, once; on its yes, keep its session (the cookie it set, the
        token it gave the page)."""
        self._forget()
        try:
            status, headers, raw = self._send("POST", "/api/sign-in", body)
        except TransportError:
            return 502, {"error": f"Your stack at `{self.url}` did not answer. {WHAT_TO_DO}", "signed_in": False,
                         "scenario": "down"}
        data = _json(raw) or {"error": f"Your stack at {self.url} answered {status}.", "signed_in": False}
        cookie = _cookie(headers.get("set-cookie", ""))
        if status == 200 and cookie and data.get("token"):
            with self.lock:
                self.cookie, self.csrf = cookie, data["token"]
        return status, data

    def sign_out(self) -> None:
        """End the session on the stack too, then forget it here; a stack that did not answer ends it within its
        session's hours."""
        try:
            if self.signed_in:
                self._send("POST", "/api/sign-out", b"{}")
        except TransportError:
            pass
        self._forget()

    def forward(self, method: str, path: str, body: bytes | None) -> tuple[int, dict, bytes]:
        """One call of the page to the stack, with the session held here: the stack's status, the headers the page
        needs (PASSED) and its body. A stack that ends the session (401) is forgotten here too."""
        try:
            status, headers, raw = self._send(method, path, body)
        except TransportError:
            msg = f"Your stack at `{self.url}` did not answer. {WHAT_TO_DO} Then reload the page."
            return 502, {"content-type": "application/json; charset=utf-8"}, json.dumps({"error": msg}).encode()
        if status == 401 and (_json(raw) or {}).get("signed_in") is False:
            self._forget()
        return status, {k: v for k, v in headers.items() if k in PASSED}, raw


    def stream(self, path: str, write) -> None:
        """The stack's /api/events with the session held here, each line handed to `write` as it comes, until the stack
        ends it or a read or a write fails (the page went away: the caller ends there). A stack that refuses the stream
        or does not answer gives one line saying why, as its answer would (a 401 is forgotten here too); the page then
        reads again with backoff (cli/events.py)."""
        import urllib.error
        import urllib.request
        from mandately.cli import events
        with self.lock:
            cookie, csrf = self.cookie, self.csrf
        headers = {"Origin": self.origin, "Accept": "text/event-stream"}
        if cookie:
            headers["Cookie"] = f"{COOKIE}={cookie}"
        if csrf:
            headers["X-Mand-Token"] = csrf
        try:
            answer = urllib.request.urlopen(urllib.request.Request(self.url + path, headers=headers),
                                            timeout=events.BEAT * 2 + TIMEOUT)
        except urllib.error.HTTPError as e:
            data = _json(e.read()) or {"error": f"Your stack at {self.url} answered {e.code}."}
            if e.code == 401 and data.get("signed_in") is False:
                self._forget()
            return write(b"data: " + json.dumps(data).encode() + b"\n\n")
        except (urllib.error.URLError, OSError):
            return write(b"data: " + json.dumps({"error": f"Your stack at `{self.url}` did not answer. {WHAT_TO_DO}"})
                         .encode() + b"\n\n")
        with answer:
            for line in answer:
                write(line)


def _json(raw: bytes) -> dict | None:
    try:
        data = json.loads(raw or b"null")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _cookie(header: str) -> str | None:
    """The stack's session cookie from its Set-Cookie, or None."""
    try:
        jar = SimpleCookie(header)
    except CookieError:
        return None
    return jar[COOKIE].value if COOKIE in jar and jar[COOKIE].value else None
