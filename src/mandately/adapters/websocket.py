# SPDX-License-Identifier: Apache-2.0
"""A websocket client on the standard library alone (RFC 6455), for a connection that pushes word of its changes
(adapters/base.py `Stream`, STK-4776): it opens over ws or wss, sends text and reads text, answering the server's
pings itself. No extension and no compression; what it sends is one masked frame, what it reads may come in parts.
Like `http.Client`, it holds its headers in memory and never writes them to a message."""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import urllib.parse

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"     # RFC 6455's, for the server's accept
TEXT, BINARY, CLOSE, PING, PONG = 0x1, 0x2, 0x8, 0x9, 0xA
MOST = 1 << 20                  # the most a message may hold, in bytes: a change's signal is a few kilobytes


class Closed(ConnectionError):
    """The connection did not open, or it closed."""


def connect(url: str, headers: dict | None = None, timeout: float = 30) -> "Socket":
    """The open connection to `url` (ws:// or wss://), its handshake made with `headers` beside its own; Closed when
    the server answers anything but the upgrade."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("ws", "wss") or not u.hostname:
        raise Closed(f"not a websocket address: {u.scheme}://{u.hostname or ''}")
    port = u.port or (443 if u.scheme == "wss" else 80)
    sock = socket.create_connection((u.hostname, port), timeout)
    try:
        if u.scheme == "wss":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        lines = [f"GET {u.path or '/'}{'?' + u.query if u.query else ''} HTTP/1.1", f"Host: {u.netloc}",
                 "Upgrade: websocket", "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13",
                 *(f"{k}: {v}" for k, v in (headers or {}).items())]
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        reader = sock.makefile("rb")
        status = reader.readline().decode("latin-1").split()
        got = {}
        while (line := reader.readline().decode("latin-1").strip()):
            name, _, value = line.partition(":")
            got[name.strip().lower()] = value.strip()
        if len(status) < 2 or status[1] != "101":
            raise Closed(f"the server answered {' '.join(status[1:]) or 'nothing'} where it should upgrade")
        if got.get("sec-websocket-accept") != base64.b64encode(hashlib.sha1(key.encode() + GUID).digest()).decode():
            raise Closed("the server's upgrade did not answer this connection's key")
        return Socket(sock, reader)
    except BaseException:
        sock.close()
        raise


class Socket:
    """An open websocket: `send` a text, `recv` the next text, `close`."""

    def __init__(self, sock, reader) -> None:
        self.sock, self.reader = sock, reader

    def settimeout(self, seconds: float | None) -> None:
        """How long `recv` waits for the server's next frame (a ping counts) before it raises TimeoutError."""
        self.sock.settimeout(seconds)

    def send(self, text: str, opcode: int = TEXT) -> None:
        data = text.encode() if isinstance(text, str) else text
        n = len(data)
        head = struct.pack("!BB", 0x80 | opcode, 0x80 | n) if n < 126 else \
            struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n) if n < 1 << 16 else \
            struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
        mask = os.urandom(4)            # a client masks every frame it sends
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self) -> str:
        """The next text or binary message, as text; a ping is answered on the way. Closed when the server closes."""
        parts: list[bytes] = []
        while True:
            fin, opcode, data = self._frame()
            if opcode == PING:
                self.send(data, PONG)
            elif opcode == CLOSE:
                raise Closed("the server closed the connection")
            elif opcode != PONG:
                parts.append(data)
                if sum(map(len, parts)) > MOST:
                    raise Closed(f"a message longer than {MOST} bytes")
                if fin:
                    return b"".join(parts).decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self.send(b"", CLOSE)
        except OSError:
            pass
        finally:
            self.sock.close()

    def _frame(self) -> tuple[bool, int, bytes]:
        b1, b2 = self._read(2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._read(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read(8))[0]
        if n > MOST:
            raise Closed(f"a frame longer than {MOST} bytes")
        mask = self._read(4) if b2 & 0x80 else None
        data = self._read(n)
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return bool(b1 & 0x80), b1 & 0x0F, data

    def _read(self, n: int) -> bytes:
        got = self.reader.read(n) if n else b""
        if len(got) < n:
            raise Closed("the connection ended")
        return got
