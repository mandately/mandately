# SPDX-License-Identifier: BUSL-1.1
"""The workflow check (STK-4843): the merge check clears a change to a GitHub Actions workflow that adds no secret, no
trigger and no permission, read from its diff, and names what it checked; anything else stays the owner's go.

A workflow runs with the repository's secrets, so sensitive.yml `go_paths` holds `.github/workflows/*` on most teams,
and every change there waited for the owner's go: STK-4786's passed change waited on a person for a workflow edit
that added a step (STK-4812). It reads each changed line, added or removed, with its comment taken off (`_bare`), and
these keep the go:
- a secret: an added line that names `secrets` (`secrets.NAME`, `secrets: inherit`, `secrets[...]`);
- a trigger: the `on:` key itself or any line under it, added or removed, list items included, so a dropped
  `branches:` filter keeps the go as a new event does; where the hunk does not show the key a line sits under, a key
  that only a trigger takes (an event's name, `branches`, `paths`, `types`, `cron`, ...), a line under one, or a list
  item of plain values whose key the hunk does not show either, as a trigger's filters are;
- a permission: the `permissions:` key, at the top or in a job, or any line under it, added or removed, so a dropped
  `contents: read` keeps the go; where the hunk does not show the key above, a scope `permissions` takes set to
  `read`, `write` or `none`;
- a line in flow style (`{on: ..., permissions: ...}`) that names any of these keys;
- a whole file the change adds, renames or copies into the folder: all of it is new, and what it held before was
  read under no workflow's rules.
A removed workflow is cleared. A file whose diff the forge did not give stays the owner's go: what it changes cannot
be read. The folder is GitHub's own (`WORKFLOWS`), never a team's value; the consent's `scope:` and the credential
names a change adds (sensitive.yml `keys`) are checked as for any path. New: the control plane held every workflow
change for the owner (policy/constitution.json `owner_go_always`) and had no such check.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

WORKFLOWS = re.compile(r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$")
SECRET = re.compile(r"\bsecrets\b", re.I)
KEY = re.compile(r"""^(?P<dash>-\s+)?(?P<key>"[^"]*"|'[^']*'|[^\s:#'"][^:#]*?)\s*:(?:\s+(?P<value>.*?))?\s*$""")
TRIGGER_KEYS = frozenset({
    "on", "true", "branches", "branches-ignore", "tags", "tags-ignore", "paths", "paths-ignore", "types", "cron",
    "workflows", "inputs",
    # GitHub's events that start a workflow
    "branch_protection_rule", "check_run", "check_suite", "create", "delete", "deployment", "deployment_status",
    "discussion", "discussion_comment", "fork", "gollum", "issue_comment", "issues", "label", "merge_group",
    "image_version", "milestone", "page_build", "project", "project_card", "project_column", "public",
    "pull_request", "pull_request_review", "pull_request_review_comment",
    "pull_request_target", "push", "registry_package", "release", "repository_dispatch", "schedule", "status", "watch",
    "workflow_call", "workflow_dispatch", "workflow_run"})
PERMISSION_KEYS = frozenset({
    "actions", "attestations", "checks", "contents", "deployments", "discussions", "id-token", "issues", "models",
    "packages", "pages", "pull-requests", "repository-projects", "security-events", "statuses"})
GRANTS = frozenset({"read", "write", "none", "read-all", "write-all"})
WHOLE = ("added", "renamed", "copied")      # a file new to the folder: every line of it is read as added
FLOW_KEY = re.compile(r"""(?:^|[{,])\s*("[^"]*"|'[^']*'|[\w-]+)\s*:""")


@dataclass(frozen=True)
class Read:
    path: str
    cleared: bool
    why: str            # what it adds that keeps the owner's go, or what it checked


def is_workflow(path: str) -> bool:
    return bool(WORKFLOWS.search(path))


def _key(text: str) -> tuple[int, str | None, str | None]:
    """(the indent of the line's key, the key, its value) of one YAML line; (indent, None, None) for a line that sets no
    key, such as a list item that is a value or a line of a block of text."""
    indent = len(text) - len(text.lstrip(" "))
    m = KEY.match(text.strip())
    if m is None:
        return indent, None, None
    if m["dash"]:
        indent += len(m["dash"])
    return indent, m["key"].strip("\"'").lower(), (m["value"] or "").strip("\"' ").lower() or None


def _bare(text: str) -> str:
    """A YAML line without its comment: a `#` at the start or after a space, outside quotes."""
    quote = None
    for i, ch in enumerate(text):
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
    return text.rstrip()


def _flow(text: str) -> list[str]:
    """The keys a line in flow style names (`{on: push, permissions: write-all}`), lower case; [] for a block line."""
    if "{" not in text:
        return []
    return [k.strip("\"' ").lower() for k in FLOW_KEY.findall(text)]


def added(patch: str) -> list[str]:
    """Why each changed line of a workflow's `patch`, added or removed, widens what it may do or drops a limit on it,
    once each: a secret, a trigger or a permission; [] when it changes none (the module docstring)."""
    found: list[str] = []
    stack: list[tuple[int, str]] = []       # the keys above the line the hunk shows, by indent
    for line in patch.splitlines():
        if line.startswith("@@"):
            stack = []                      # a new hunk: what sits above its first line is not shown
            continue
        if not line or line[0] not in " +-":
            continue                        # `\ No newline` is no line
        text = _bare(line[1:])
        if not text.strip():
            continue
        indent, key, value = _key(text)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        chain = [k for _, k in stack]
        if line[0] in "+-":
            root = key if indent == 0 else (stack[0][1] if stack and stack[0][0] == 0 else None)
            if line[0] == "+" and SECRET.search(text):
                found.append("a secret (`secrets`)")
            flow = _flow(text)
            if root in ("on", "true") or "on" in flow or "true" in flow:
                found.append("a trigger (`on:`)")
            elif root is None and (key in TRIGGER_KEYS or any(k in TRIGGER_KEYS for k in chain)):
                found.append(f"a trigger (`{key or chain[-1]}:`)")
            elif root is None and key is None and not chain and text.lstrip().startswith("-"):
                found.append("a trigger's list item, under a key the diff does not show")
            if key == "permissions" or "permissions" in chain or "permissions" in flow:
                found.append("a permission (`permissions:`)")
            elif root is None and key in PERMISSION_KEYS and value in GRANTS:
                found.append(f"a permission (`{key}: {value}`)")
        if key is not None:
            stack.append((indent, key))
    return list(dict.fromkeys(found))


def check(files: list[dict] | None, paths: list[str]) -> list[Read]:
    """The workflow check of each workflow among a change's `paths`, from what the forge read of its `files` (path,
    status, patch): cleared when its diff adds no secret, trigger or
    permission and drops no limit on them. A workflow the change adds, renames or copies, or whose patch the forge did
    not give, is not cleared. [] when the change touches no workflow."""
    by = {str(f.get("path")): f for f in files or []}
    out: list[Read] = []
    for p in paths:
        if not is_workflow(p):
            continue
        f = by.get(p)
        if f is not None and f.get("status") == "removed":
            out.append(Read(p, True, "removed, so it adds nothing"))
        elif f is not None and f.get("status") in WHOLE:
            out.append(Read(p, False, f"{f['status']}, so all of it is new"))
        elif f is None or f.get("patch") is None:
            out.append(Read(p, False, "its diff could not be read"))
        elif why := added(str(f["patch"])):
            out.append(Read(p, False, "it changes " + ", ".join(why)))
        else:
            out.append(Read(p, True, "it changes no secret, trigger or permission"))
    return out


def said(reads: list[Read]) -> str:
    """The merge check's line naming what the workflow check read, or "" when it read none."""
    if not reads:
        return ""
    cleared = [r for r in reads if r.cleared]
    kept = [r for r in reads if not r.cleared]
    parts = []
    if cleared:
        parts.append("cleared " + "; ".join(f"`{r.path}` ({r.why})" for r in cleared))
    if kept:
        parts.append("left to the owner's go " + "; ".join(f"`{r.path}` ({r.why})" for r in kept))
    return "The workflow check read the diff's `secrets`, `on:` and `permissions:` lines: " + ", and ".join(parts) + "."
