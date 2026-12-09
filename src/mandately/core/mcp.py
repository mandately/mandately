# SPDX-License-Identifier: BUSL-1.1
"""Mandately's MCP server: the protocol, over stdio, with the standard library only (STK-2675).

An MCP client (Claude Code, or the agent runtime Multica's daemon starts) runs `mand mcp` and talks JSON-RPC 2.0 to it,
one message per line on stdin and stdout. The server answers `initialize`, `ping`, `tools/list` and `tools/call`;
notifications get no answer. The tools themselves are core.tools.

Every call's arguments are checked against its tool's input schema first (`check`, the part of JSON Schema the tools
use: types, required keys, no others, enums, patterns, lengths, item counts and a number's bounds). A call that fails the check, or a tool
that refuses, answers as a tool result with `isError`, so the agent reads why and can call again; only a message the
server cannot read at all is a JSON-RPC error.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Callable, IO


PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")     # newest first: what an `initialize` may agree on
PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS = -32700, -32600, -32601, -32602
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}


@dataclass(frozen=True)
class Result:
    text: str                       # what the agent reads
    data: dict | None = None        # the same, as structured content
    error: bool = False             # a refusal or a failure: nothing was done


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    schema: dict                    # the input schema
    run: Callable[[object, dict], Result]     # (the context, the checked arguments) -> Result

    def listed(self) -> dict:
        return {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema}


def check(schema: dict, value, where: str = "") -> list[str]:
    """Why `value` does not fit `schema`, one line each; [] when it fits."""
    name = where or "the value"
    kind = schema.get("type")
    if kind and not (isinstance(value, TYPES[kind]) and not (kind in ("integer", "number") and isinstance(value, bool))):
        return [f"{name} is {'an' if kind[0] in 'aeiou' else 'a'} {kind}"]
    out: list[str] = []
    if kind == "number" and "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        out.append(f"{name} is above {schema['exclusiveMinimum']}")
    if kind == "number" and "maximum" in schema and value > schema["maximum"]:
        out.append(f"{name} is at most {schema['maximum']}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{name} is one of {', '.join(map(str, schema['enum']))}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            out.append(f"{name} is empty" if schema.get("minLength") == 1 else
                       f"{name} has at least {schema['minLength']} characters")
        if len(value) > schema.get("maxLength", len(value)):
            out.append(f"{name} has at most {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{name} has the wrong form" + (f" ({schema['description']})" if schema.get("description")
                                                        else ""))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            out.append(f"{name} has at least {schema['minItems']} item{'s' * (schema['minItems'] != 1)}")
        if len(value) > schema.get("maxItems", len(value)):
            out.append(f"{name} has at most {schema['maxItems']} items")
        for i, item in enumerate(value):
            out += check(schema.get("items", {}), item, f"{name}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                out.append(f"`{key}` is missing" if not where else f"{where}.{key} is missing")
        if schema.get("additionalProperties") is False:
            out += [f"`{k}` is not an argument of this tool" if not where else f"{where}.{k} is not a key here"
                    for k in value if k not in props]
        for key, sub in props.items():
            if key in value:
                out += check(sub, value[key], f"{where}.{key}" if where else f"`{key}`")
    return out


class Server:
    """One client's session. `context` builds what the tools need, once, at the first call: a server that cannot
    start (no rules merged, no board) still answers `initialize` and `tools/list`, and says why at each call."""

    def __init__(self, tools: list[Tool], context: Callable[[], object], instructions: str = "",
                 version: str = "") -> None:
        self.tools = {t.name: t for t in tools}
        self._make, self._context = context, None
        self.instructions, self.version = instructions, version

    def context(self):
        if self._context is None:
            self._context = self._make()
        return self._context

    def handle(self, message) -> dict | list | None:
        """The answer to one message (a request, a notification, or a batch of them); None when none is due."""
        if isinstance(message, list):
            out = [a for a in (self.handle(m) for m in message) if a is not None]
            return out or None
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"),
                                                                                                   str):
            return _error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST,
                          "Not a JSON-RPC 2.0 request")
        if "id" not in message:
            return None                             # a notification: initialized, cancelled, ...
        rid, method, params = message["id"], message["method"], message.get("params") or {}
        if method == "initialize":
            asked = params.get("protocolVersion")
            return _ok(rid, {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": {"name": "mandately", "title": "Mandately", "version": self.version},
                             **({"instructions": self.instructions} if self.instructions else {})})
        if method == "ping":
            return _ok(rid, {})
        if method == "tools/list":
            return _ok(rid, {"tools": [t.listed() for t in self.tools.values()]})
        if method == "tools/call":
            tool = self.tools.get(params.get("name"))
            if tool is None:
                return _error(rid, INVALID_PARAMS, f"No tool called {params.get('name')!r}. The tools: "
                                                   + ", ".join(self.tools))
            return _ok(rid, self.call(tool, params.get("arguments") or {}))
        return _error(rid, NO_METHOD, f"Mandately's server does not answer {method}")

    def call(self, tool: Tool, args) -> dict:
        wrong = check(tool.schema, args)
        if wrong:
            return _result(Result(f"Nothing was done: {'; '.join(wrong)}. Call {tool.name} again with that fixed.",
                                  {"problems": wrong}, error=True))
        try:
            return _result(tool.run(self.context(), args))
        except Exception as e:  # noqa: BLE001 - a failure is the agent's to read, never the end of the session
            why = str(e).rstrip(".") or type(e).__name__
            return _result(Result(f"Mandately could not do this: {why}. Nothing was posted. The merge check still "
                                  "decides the merge.", {"failed": why}, error=True))

    def serve(self, stdin: IO[str], stdout: IO[str]) -> None:
        """Answer messages from `stdin` on `stdout`, one per line, until stdin closes."""
        for line in stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as e:
                answer = _error(None, PARSE_ERROR, f"Not JSON: {e.msg}")
            else:
                answer = self.handle(message)
            if answer is not None:
                stdout.write(json.dumps(answer) + "\n")
                stdout.flush()


def _ok(rid, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _result(r: Result) -> dict:
    out = {"content": [{"type": "text", "text": r.text}], "isError": r.error}
    if r.data is not None:
        out["structuredContent"] = r.data
    return out
