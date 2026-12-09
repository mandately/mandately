# SPDX-License-Identifier: Apache-2.0
"""JSON over HTTPS with the standard library only: what the board and git connections share.

A connection reads and writes through a `Client`; its transport is swappable, so a test serves recorded responses and no test
touches the network. A token is held in memory, sent only in the header, and never written to a message or a log. A
client talks to one host, the one its token was issued for: it refuses any other URL (a `Link: next` included), and a
redirect to another host is not followed, but by `download`, which fetches it without the client's headers.
"""
from __future__ import annotations

import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Iterator

from mandately.adapters.base import outside

# (method, url, headers, body) -> (status, headers with lower-case names, body)
Transport = Callable[[str, str, dict, bytes | None], tuple[int, dict, bytes]]

RETRY_STATUS = (429, 500, 502, 503, 504)
MAX_WAIT = 65 * 60          # the longest a rate limit is waited out before the read gives up, in seconds: GitHub's
                            # hourly window, so a spent limit is always waited out, never fatal
RESERVE = 50                # with no limit given, the calls a read leaves for the token's other users
# A read is a guest on its token, which the team's CI and people share: it never takes the last fifth of an hourly
# limit, nor its last thousand calls (half, on a small limit), and waits for the reset instead.
GUEST_SHARE, GUEST_FLOOR = 0.2, 1000
# Each limit's window (GitHub's X-RateLimit-Resource): search allows 30 a minute, so a read waits there only when it
# is spent; a limit not named here is paced like `core`.
WINDOWS = {"core": "hour", "graphql": "hour", "search": "minute", "code_search": "minute"}


NOT_MODIFIED = object()     # what `request` returns for a conditional GET's 304: the last answer still holds


class BudgetSpent(RuntimeError):
    """A read spent the REST calls it said it needed (its budget) and stopped rather than carry on."""


def reserve(limit: int | None, window: str) -> int:
    """The calls a read leaves untouched in a limit of `limit` a `window`."""
    if window == "minute":
        return 0
    if not limit:
        return RESERVE
    return int(max(GUEST_SHARE * limit, min(GUEST_FLOOR, limit / 2)))


def _quiet(message: str) -> None:
    pass


# Where a client says it is waiting for a rate limit to reset (the CLI sets it to stderr); silent by default.
notify = _quiet


def _clock_text(epoch: float) -> str:
    return time.strftime("%H:%M UTC", time.gmtime(epoch))


class NotConnected(RuntimeError):
    """A connection is not configured well enough to read; the message says what to set."""


class ForeignHost(RuntimeError):
    """A request for a host other than the client's own: refused before anything is sent."""


def origin(url: str) -> str:
    """scheme://host[:port], lower case, with the scheme's default port left out: what decides where a token goes."""
    u = urllib.parse.urlsplit(url.strip())
    scheme, host = u.scheme.lower(), (u.hostname or "").lower()
    port = u.port if u.port and (scheme, u.port) not in (("https", 443), ("http", 80)) else None
    return f"{scheme}://{host}" + (f":{port}" if port else "")


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only within the host it was sent to; one to another host comes back as its 3xx."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if origin(newurl) != origin(req.full_url):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirects)


class TransportError(RuntimeError):
    """A request that got no HTTP answer: the connection dropped, was refused, or timed out. The message names the
    method, the host and the path, never a header or a query."""

    def __init__(self, method: str, url: str, reason: str) -> None:
        u = urllib.parse.urlsplit(url)
        self.reason = reason
        super().__init__(f"{method} {u.netloc}{u.path}: no answer ({reason})")


# What a dropped, refused or timed-out connection raises below urllib (HTTPError, a real answer, is caught first).
NETWORK_ERRORS = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, socket.timeout,
                  ssl.SSLError)


class HttpError(RuntimeError):
    """A request failed for good. The message names the method, the path and the status, never a header."""

    def __init__(self, method: str, url: str, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.status, self.body, self.headers = status, body, headers or {}
        u = urllib.parse.urlsplit(url)
        super().__init__(f"{method} {u.netloc}{u.path}: HTTP {status} {body[:200].decode('utf-8', 'replace').strip()}")

    @property
    def limited(self) -> bool:
        """Turned away unread by a rate limit (429, or a 403 that says so): the same request may be answered later."""
        return self.status == 429 or self.status == 403 and (
            self.headers.get("x-ratelimit-remaining") == "0" or bool(self.headers.get("retry-after"))
            or b"rate limit" in (self.body or b"").lower())


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float = 60) -> tuple:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()
    except NETWORK_ERRORS as e:
        reason = getattr(e, "reason", None) or e
        raise TransportError(method, url, f"{type(e).__name__}: {str(reason)[:120]}") from e


def next_link(link: str | None) -> str | None:
    """The `rel="next"` URL of an RFC 8288 Link header (GitHub's pagination), else None."""
    for part in (link or "").split(","):
        url, _, rest = part.partition(";")
        if 'rel="next"' in rest:
            return url.strip().strip("<>")
    return None


class Client:
    def __init__(self, base: str, headers: dict, transport: Transport | None = None, retries: int = 4,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time) -> None:
        self.base = base.rstrip("/")
        self.origin = origin(self.base)
        self.host = urllib.parse.urlsplit(self.base).netloc     # what its calls' time is counted under
        self.headers = {"Accept": "application/json", "User-Agent": "mandately", **headers}
        self.transport = transport or urllib_transport
        self.retries, self.sleep, self.clock = retries, sleep, clock
        self.calls = 0          # requests made, for the read's own report
        self.budget: int | None = None      # the REST calls this read may make (a baseline's estimate); None: no cap
        self.auth: Callable[[], str] | None = None   # a token that changes (a GitHub App's): read before each request
        self.wrote: Callable[[str], None] | None = None     # told the URL of each write that may have been made
        self._etags: dict[str, tuple[str, object]] = {}     # url -> (ETag, body) of a conditional GET's last answer

    def url(self, path: str, params: dict | None = None) -> str:
        url = path if path.startswith("http") else f"{self.base}{path}"
        if params:
            q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
            url += ("&" if "?" in url else "?") + q
        return url

    def request(self, url: str, method: str = "GET", body: dict | None = None,
                retry_failures: bool = True, extra: dict | None = None) -> tuple[object, dict]:
        """Send one request: (the parsed JSON, the response headers). Waits out a rate limit (GitHub's secondary one
        included) up to MAX_WAIT, and retries a 5xx, a 429 or a request that got no answer (a dropped, refused or
        timed-out connection) with backoff; with `retry_failures` False only a rate limit is retried, for a write that
        a failed attempt may already have made. Any other failure raises HttpError, or TransportError when the last
        attempt got no answer. `extra` adds headers; with If-None-Match among them a 304 answers NOT_MODIFIED."""
        data, headers = None, {}
        if body is not None:
            data, headers = json.dumps(body).encode(), {"Content-Type": "application/json"}
        status, rh, raw = self._exchange(url, method, data, {**headers, **(extra or {})}, retry_failures,
                                         "If-None-Match" in (extra or {}))
        if status == 304:
            return NOT_MODIFIED, rh
        return (json.loads(raw) if raw else None), rh

    def raw(self, url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None,
            retry_failures: bool = True) -> tuple[bytes, dict]:
        """Send one request whose body is not JSON, or whose answer is not (a form, XML): (the body, the response
        headers). `headers` are added to the client's own. Retries, and fails, as `request` does."""
        status, rh, raw = self._exchange(url, method, data, headers or {}, retry_failures, False)
        return raw, rh

    def download(self, path: str, params: dict | None = None) -> bytes:
        """GET a file that is not JSON, such as a job's log: its bytes. A redirect to another host (GitHub serves a log
        from its storage, at a short-lived signed address) is followed once, by https only and with none of the
        client's headers, so the token stays with its own host. Raises HttpError when an answer is not a 2xx, as
        `request` does."""
        url = self.url(path, params)
        status, rh, raw = self._exchange(url, "GET", None, {}, True, False, redirects=True)
        if status < 300:
            return raw
        where = urllib.parse.urljoin(url, rh["location"])
        if urllib.parse.urlsplit(where).scheme != "https":
            raise HttpError("GET", url, status, b"redirected to an address that is not https")
        self.calls += 1
        status, _, raw = self.transport("GET", where, {"User-Agent": "mandately"}, None)
        if not 200 <= status < 300:
            raise HttpError("GET", where, status, raw)
        return raw

    def _exchange(self, url: str, method: str, data: bytes | None, more: dict, retry_failures: bool,
                  conditional: bool, redirects: bool = False) -> tuple[int, dict, bytes]:
        """One request and its retries: (status, headers, body) of a 2xx answer, of a 304 when `conditional`, or of a
        redirect with its `location` when `redirects`."""
        if origin(url) != self.origin:
            raise ForeignHost(f"{method} refused: {origin(url)} is not {self.origin}, the host this connection's token "
                              "is for")
        if self.budget is not None and self.calls >= self.budget:
            raise BudgetSpent(f"stopped after {self.calls} calls to {urllib.parse.urlsplit(url).netloc}, the most this "
                              "read said it needed; nothing from it was recorded")
        headers = self.headers
        if self.auth is not None:
            headers = {**headers, "Authorization": f"Bearer {self.auth()}"}
        headers = {**headers, **more}
        for attempt in range(self.retries + 1):
            self.calls += 1
            asked = time.monotonic()
            try:
                status, rh, raw = self.transport(method, url, headers, data)
            except TransportError:
                outside(self.host, time.monotonic() - asked)
                if not retry_failures or attempt == self.retries:
                    raise
                self.sleep(min(60.0, 2.0 ** attempt))
                continue
            outside(self.host, time.monotonic() - asked, status == 304)
            if 200 <= status < 300 or (status == 304 and conditional) or \
                    (redirects and status in (301, 302, 303, 307, 308) and rh.get("location")):
                self._pace(url, rh)
                return status, rh, raw
            wait = self._wait(status, rh, attempt, retry_failures, raw)
            if wait is not None and wait > 60:
                notify(f"{urllib.parse.urlsplit(url).netloc}: rate limit reached; waiting until "
                       f"{_clock_text(self.clock() + wait)} to go on.")
            if wait is None or attempt == self.retries:
                raise HttpError(method, url, status, raw, rh)
            self.sleep(wait)
        raise AssertionError("unreachable")

    def get(self, path: str, params: dict | None = None) -> object:
        return self.request(self.url(path, params))[0]

    def conditional(self, path: str, params: dict | None = None) -> tuple[object, bool | None, dict]:
        """GET, as a conditional request: the ETag of the last answer for the same URL goes with it, and an unchanged
        answer (304, which GitHub does not count against the rate limit) gives that answer's body again. Returns (body,
        new, headers): `new` is False for an unchanged answer, True for a changed one, None for one with no ETag,
        which no later answer can be compared with."""
        url = self.url(path, params)
        tag, last = self._etags.get(url, (None, None))
        data, headers = self.request(url, extra={"If-None-Match": tag} if tag else None)
        if data is NOT_MODIFIED:
            return last, False, headers
        if not headers.get("etag"):
            self._etags.pop(url, None)
            return data, None, headers
        self._etags[url] = (headers["etag"], data)
        return data, True, headers

    def send(self, method: str, path: str, body: dict, params: dict | None = None, idempotent: bool = False) -> object:
        """Write: `method` with a JSON body. Only an `idempotent` write is retried after a server failure. `wrote` is
        told of each write but one the server turned away (a 4xx), which made nothing."""
        url, made = self.url(path, params), True
        try:
            return self.request(url, method, body, retry_failures=idempotent)[0]
        except HttpError as e:
            made = e.status >= 500
            raise
        finally:
            if self.wrote is not None and made:
                self.wrote(url)

    def pages(self, path: str, params: dict | None = None) -> Iterator[object]:
        """Every item of a list endpoint that pages by Link header (GitHub), page by page, in the server's order."""
        url: str | None = self.url(path, params)
        while url:
            data, headers = self.request(url)
            yield from (data or [])
            url = next_link(headers.get("link"))

    def _pace(self, url: str, headers: dict) -> None:
        """After an answer: when the token's calls left this window fall to RESERVE, wait for the window to reset
        before the next call, so a long read never spends the whole limit the token's other users share."""
        left, reset = headers.get("x-ratelimit-remaining"), headers.get("x-ratelimit-reset")
        resource = (headers.get("x-ratelimit-resource") or "core").lower()
        window = WINDOWS.get(resource, "hour")
        try:
            left_n, wait = int(left), float(reset) - self.clock() + 1
            limit = int(headers["x-ratelimit-limit"]) if headers.get("x-ratelimit-limit") else None
        except (TypeError, ValueError):
            return
        if left_n <= reserve(limit, window) and 0 < wait <= MAX_WAIT:
            kind = "" if resource == "core" else f"{resource} "
            notify(f"{urllib.parse.urlsplit(url).netloc}: {left_n} {kind}calls left this {window} for this token; "
                   f"waiting until {_clock_text(self.clock() + wait)}, when the limit resets, so its other users keep "
                   "theirs.")
            self.sleep(wait)

    def _wait(self, status: int, headers: dict, attempt: int, retry_failures: bool = True,
              body: bytes = b"") -> float | None:
        """Seconds to wait before retrying, or None when the failure is final. A rate limit means the request was
        turned away unread, so it is always waited out; GitHub's secondary limit, without a Retry-After, a minute
        more each time (its documentation: wait at least a minute)."""
        if status in (403, 429) and headers.get("x-ratelimit-remaining") == "0":
            reset = float(headers.get("x-ratelimit-reset") or 0)
            wait = max(1.0, reset - self.clock())
            return wait if wait <= MAX_WAIT else None
        if status in (403, 429) and headers.get("retry-after"):
            wait = float(headers["retry-after"])
            return wait if wait <= MAX_WAIT else None
        if status in (403, 429) and b"secondary rate limit" in (body or b"").lower():
            wait = 60.0 * (attempt + 1)
            return wait if wait <= MAX_WAIT else None
        if status == 429 or (status in RETRY_STATUS and retry_failures):
            return min(60.0, 2.0 ** attempt)
        return None
