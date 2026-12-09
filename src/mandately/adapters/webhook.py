# SPDX-License-Identifier: Apache-2.0
"""A team chat's incoming webhook: what the Slack and Google Chat connections share (adapters.base `Notify`).

The webhook's address is its credential: whoever holds it may post to the space. So it is read on the machine, from the
variable the section's `webhook` names, and never from a rules file; it goes only to the chat's own host and path, and
no message, error or log shows it. A variable must start with the chat's own prefix, so a change to the rules cannot
send another of the machine's variables anywhere.

One POST per notice, with no retry inside the call (the control plane's tools/alert.sh, which pushes the same way):
core.notify tries a failed notice again on its next pass, and after no answer (base.NoAnswer) pushes nothing more to
that chat in the pass, so a chat that is down costs a pass one TIMEOUT. A notice that got no answer
may have arrived, so it can show twice; a notice is never lost for it.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from typing import Mapping

from mandately.adapters.base import NOTICE_MOST, NoAnswer, Notice, refuse
from mandately.adapters.http import NotConnected, Transport, TransportError, urllib_transport

TIMEOUT = 15.0              # seconds a push waits for the chat's answer
SETTINGS = ("webhook", "writes")
NAME = re.compile(r"[A-Z][A-Z0-9_]*")
PUBLIC = ("services", "spaces", "messages")    # the parts of an address every webhook of the chat shares


class Webhook:
    name = ""
    VARIABLE = ""           # the variable read when `webhook` names none
    PREFIX = ""             # the start of every variable the connection may read
    HOST = ""               # the one host it posts to
    PATH = ""               # the start of every address of the chat's webhooks
    ESCAPE = False          # the chat reads &, < and > in a message's text as its own markup

    def __init__(self, webhook: str | None = None, writes: bool = False, transport: Transport | None = None,
                 environ: Mapping[str, str] | None = None) -> None:
        var = self.VARIABLE if webhook is None else webhook
        if not isinstance(var, str) or not NAME.fullmatch(var) or not var.startswith(self.PREFIX):
            raise NotConnected(f"{self.name}: `webhook` names the variable on this machine that holds the webhook's "
                               f"address: {self.VARIABLE}, or a name that starts {self.PREFIX}")
        url = str((os.environ if environ is None else environ).get(var) or "").strip()
        if not url:
            raise NotConnected(f"{self.name}: set {var} on this machine to your webhook's address")
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or (u.hostname or "").lower() != self.HOST or u.port not in (None, 443) \
                or not u.path.startswith(self.PATH) or u.username or u.password:
            raise NotConnected(f"{self.name}: {var} is not a {self.name} webhook's address: it starts "
                               f"https://{self.HOST}{self.PATH}")
        self.variable, self.writes = var, writes is True
        self._url = url
        self._secret = [p for p in (*u.path.split("/"), *(v for _, v in urllib.parse.parse_qsl(u.query)))
                        if len(p) > 6 and p not in PUBLIC]
        self.transport = transport or (lambda m, a, h, b: urllib_transport(m, a, h, b, timeout=TIMEOUT))

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.variable}>"

    # --- the contract --------------------------------------------------------------------------------------------
    def push(self, notice: Notice) -> None:
        refuse(self, "notify")
        body = json.dumps(self.message(notice)).encode()
        headers = {"Content-Type": "application/json; charset=UTF-8", "User-Agent": "mandately"}
        try:
            status, _, raw = self.transport("POST", self._url, headers, body)
        except TransportError as e:
            raise NoAnswer(f"{self.name}: the webhook gave no answer ({self._scrub(e.reason)})") from None
        except Exception as e:  # noqa: BLE001 - whatever failed, its message may hold the address: it is not shown
            raise NoAnswer(f"{self.name}: the webhook gave no answer ({type(e).__name__})") from None
        if not 200 <= status < 300:
            raise RuntimeError(f"{self.name}: the webhook answered HTTP {status}: {self._scrub(self.why(raw))}")

    # --- the message ---------------------------------------------------------------------------------------------
    def message(self, notice: Notice) -> dict:
        return {"text": self.text(notice)}

    def text(self, notice: Notice) -> str:
        """The notice's text, cut at NOTICE_MOST, and the line that opens its issue on the board."""
        text = notice.text if len(notice.text) <= NOTICE_MOST else notice.text[:NOTICE_MOST - 1].rstrip() + "…"
        text = self._esc(text)
        if notice.link:
            text += f"\n<{notice.link}|{self._esc('Open ' + (notice.ref or 'it') + ' on your board')}>"
        elif notice.ref:
            text += f"\n{self._esc('On your board: ' + notice.ref)}."
        return text

    def _esc(self, text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") if self.ESCAPE else text

    def why(self, raw: bytes) -> str:
        """The chat's own reason for a refusal, short."""
        return (raw or b"").decode("utf-8", "replace").strip()[:160] or "no reason given"

    def _scrub(self, text: str) -> str:
        """`text` with every part of the address that is a secret left out."""
        text = str(text).replace(self._url, "the webhook")
        for part in self._secret:
            text = text.replace(part, "…")
        return text
