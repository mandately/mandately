# SPDX-License-Identifier: BUSL-1.1
"""The look kit (STK-4844): what a person answering a look (an agent's `ASK (test)`, core.asks) sees beside its
question, read the same on the stack's page (cli/look.py) and by `mand look`, which a person's deputy reads before it
answers `ok` or `changes: ...` as its person would (core.deputies). It holds no word of its own: the reply is said on the
board, or on the page, as any reply.

What it names, for one look (`kit`):
- the frames: the images of the latest comment with images on the look's issue or its request posted before the look
  was asked, as core.shipper `_frames` reads the frames a look saw (`board.comment_images`);
- the frames before: the base commit's, when the box check framed them with the frames (`before/<name>` beside
  `shots/<name>`, connections.yml `cloud.before`, core.minter `_before`); else the frames the latest look answered
  before this one saw, by the same name (`last`), unless they are the very comment this look reads, when no box check
  posted frames between the two (`SAME_POST`: a frame is never compared with itself); else none, and why;
- the consent's `visual` reference (core.consent KINDS, read as core.gate `_check_of` reads `check:`);
- what the box check measured on each frame (core.minter `look_of`, kept on the box row's verdict): sideways scroll,
  text under AA contrast, spacing off the grid and colours outside the team's tokens, matched to a frame by its name;
- whether the look says nothing should change (`same`, core.asks SAME_LINE); then each frame is compared with its frame
  before pixel by pixel (core.pixels, `compared`, `compare_all`), when it is read, and the look's result is one line:
  N frames the same, K changed, M not compared and why (`result`).

A board name flattens a folder (Multica posts `shots/01-390.png` as `shots-01-390.png`), so names are compared with
`/` read as `-` (`flat`). The frames' bytes are read from the board when a person or a deputy asks, never in the
watch's pass, and kept by `Frames` for the page's next read.

New: the control plane showed a look's frames on its train's issue (tools/shipper.py:1064-1095, core.shipper
`_frames`) and nothing beside them."""
from __future__ import annotations

import hashlib
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

from mandately.core import asks, engine, gate, pixels
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet

MOST_FRAMES, FRAME_BYTES = 20, 3_000_000    # a look's frames as core.shipper reads them (LOOK_MAX_FRAMES)
SHOTS, BEFORE = "shots-", "before-"         # the box's frames and the base commit's, as a board names them
URL = re.compile(r"https?://[^\s)>\]`]+")
SAME_POST = ("the last look saw these same frames, and no box check posted new ones since, so there is nothing to "
             "compare them with")


def flat(name: str) -> str:
    return name.replace("/", "-")


def day(at: datetime) -> str:
    at = at.astimezone(timezone.utc)
    return f"{at.day} {at:%B %Y %H:%M} UTC"


def looks(key: str, ledger: Ledger) -> list[Row]:
    """The looks asked on issue `key` or a sub-issue of it, the open ones first, then the latest."""
    rid = f"board:{key.strip().upper()}"
    found = [a for a in ledger.rows(kind="ask") if a.data.get("needs") == "test" and rid in a.refs]
    return sorted(found, key=lambda a: (a.closed is None, a.opened), reverse=True)


def work_of(ask: Row) -> str:
    return ask.refs[0].removeprefix("board:")


def _rows(ask: Row, ledger: Ledger) -> list[str]:
    """The issues whose comments hold a look's frames: its work and the request above it."""
    work = ledger.get(ask.refs[0])
    up = work.data.get("parent") if work is not None else None
    return [work_of(ask), *([str(up).upper()] if up else [])]


def reference(key: str, policy: PolicySet, ledger: Ledger) -> dict | None:
    """The consent's `visual` line on `key` or above it (core.engine `consent_of`): {text, url}, `url` the first link
    in it; None when it names none. A text read, as the consent block is."""
    bound = engine.consent_of(key, policy, ledger)
    said = next((b for k, b in bound.other if k == "visual"), None) if bound is not None else None
    if not said:
        return None
    link = URL.search(said)
    return {"text": said.strip(), "url": link.group(0).rstrip(".,") if link else None}


def _last(ask: Row, tests: list[Row]) -> Row | None:
    """The latest look on the same work answered before `ask` was asked: what its frames before are, without a box's."""
    said = [a for a in tests if a.id != ask.id and a.state == "answered" and a.data.get("said_at")
            and a.refs[:1] == ask.refs[:1] and datetime.fromisoformat(str(a.data["said_at"])) <= ask.opened]
    return max(said, key=lambda a: str(a.data["said_at"]), default=None)


def _measured(ask: Row, ledger: Ledger) -> dict | None:
    """The latest box verdict with the look kit's data (core.minter `look_of`) on the look's work, recorded before it
    was asked: {sha, at, look}."""
    rid = ask.refs[0]
    found = [r.data["verdict"] for r in ledger.rows(kind="box") if rid in r.refs
             and isinstance((r.data.get("verdict") or {}).get("look"), dict) and r.data["verdict"].get("at")
             and datetime.fromisoformat(str(r.data["verdict"]["at"])) <= ask.opened]
    return max(found, key=lambda v: str(v["at"]), default=None)


@dataclass
class Frames:
    """The frames' bytes, read from the board once and kept: {(issue, before): (posted at, {name: bytes or None})}.
    At most KEEP reads, the oldest dropped first."""
    board: object
    kept: dict = field(default_factory=dict)
    KEEP = 8

    def read(self, rows: list[str], before: datetime) -> tuple[str | None, datetime | None, dict[str, bytes | None]]:
        """(the issue, when it was posted, {name: bytes}) of the latest comment with images on one of `rows` before
        `before`; (None, None, {}) when none has any."""
        found = []
        for ref in rows:
            key = (ref, before.isoformat())
            if key not in self.kept:
                self.kept[key] = self.board.comment_images(ref, before, MOST_FRAMES, FRAME_BYTES)
                while len(self.kept) > self.KEEP:
                    self.kept.pop(next(iter(self.kept)))
            if self.kept[key]:
                found.append((ref, *self.kept[key]))
        if not found:
            return None, None, {}
        ref, at, files = max(found, key=lambda f: f[1])
        return ref, at, {flat(n): b for n, b in files.items()}


def kit(ask: Row, policy: PolicySet, ledger: Ledger, frames: Frames | None) -> dict:
    """The look kit of `ask` (the module docstring), its frames named and paired, without their bytes. `frames` None:
    no board connection reads them here, said as `unread`."""
    tests = [a for a in ledger.rows(kind="ask") if a.data.get("needs") == "test"]
    key, rows = work_of(ask), _rows(ask, ledger)
    last = _last(ask, tests)
    out = {"ask": {"id": ask.id, "issue": key, "on": ask.data.get("child") or key, "what": ask.data.get("what") or "",
                   "since": ask.opened.isoformat(), "open": ask.closed is None, "state": ask.state,
                   "same": bool(ask.data.get("same")), "replies": list(ask.data.get("replies") or []),
                   "recommended": ask.data.get("recommended"), "asked_by": ask.data.get("asked_by"),
                   "word": ask.data.get("word"), "by": ask.data.get("by"), "said_at": ask.data.get("said_at"),
                   "heads": sorted(gate.looked_at(ask, ledger))},
           "reference": reference(key, policy, ledger), "frames": [], "before": None, "from": None, "unread": None}
    if frames is None:
        out["unread"] = "Mandately reads a look's frames through your board connection, and none is set up here."
        return out
    ref, at, got = frames.read(rows, ask.opened)
    if ref is None:
        out["unread"] = (f"No comment on {' or '.join(rows)} before the look was asked had frames. The look reads the "
                         "frames posted before it, as the box check posts them.")
        return out
    out["from"] = {"issue": ref, "at": at.isoformat()}
    shown = [n for n in got if not n.startswith(BEFORE)]
    base = {n.removeprefix(BEFORE): n for n in got if n.startswith(BEFORE)}
    measured = _measured(ask, ledger)
    look = (measured or {}).get("look") or {}
    results = {SHOTS + flat(str(f.get("file"))): f for f in look.get("frames") or []}
    prior: dict[str, bytes | None] = {}
    if base:
        b = look.get("before") or {}
        out["before"] = {"source": "base", "sha": b.get("sha"), "why": None}
    elif last is not None:
        was, then, prior = frames.read(_rows(last, ledger), last.opened)
        if (was, then) == (ref, at):            # no box check posted frames between the two looks: no frames before
            prior = {}
        out["before"] = {"source": "look", "ask": last.id, "word": asks.said_word(last),
                         "by": last.data.get("by"), "said_at": last.data.get("said_at"),
                         "at": then.isoformat() if then else None,
                         "why": None if prior else SAME_POST if was is not None and (was, then) == (ref, at)
                         else "the last look's comment held no frames"}
    else:
        b = look.get("before") or {}
        out["before"] = {"source": None, "sha": b.get("sha"),
                         "why": b.get("why") or "no look on this work was answered before, and the box framed no "
                                                 "base: connections.yml `cloud.before` frames one"}
    for name in shown:
        pair = base.get(name.removeprefix(SHOTS)) if base else (name if name in prior else None)
        r = results.get(name) or {}
        out["frames"].append({"name": name, "missing": got[name] is None, "before": pair,
                              "route": r.get("route"), "width": r.get("width"), "overflow": r.get("overflow"),
                              "error": r.get("error") or None, "measures": r.get("measures"),
                              "says": measures_says(r.get("measures")) if r else measures_says(None)})
    out["measured"] = {"sha": measured.get("sha"), "at": measured.get("at")} if measured else None
    return out


def pair_bytes(kit_: dict, name: str, frames: Frames, ask: Row, ledger: Ledger) -> tuple[bytes | None, bytes | None]:
    """(the frame `name`'s bytes, its frame before's) as the kit pairs them, read through `frames`."""
    _, _, got = frames.read(_rows(ask, ledger), ask.opened)
    f = next((x for x in kit_["frames"] if x["name"] == name), None)
    if f is None:
        return None, None
    before = None
    if f["before"] and (kit_.get("before") or {}).get("source") == "base":
        before = got.get(f["before"])
    elif f["before"] and (kit_.get("before") or {}).get("source") == "look" and not kit_["before"].get("why"):
        last = ledger.get(kit_["before"]["ask"])
        before = frames.read(_rows(last, ledger), last.opened)[2].get(f["before"]) if last is not None else None
    return got.get(name), before


COMPARED: dict[str, dict] = {}      # a comparison by its two frames' hashes: the same pair is read once


COMPARING: dict[str, threading.Lock] = {}     # a comparison running: a second read of the same pair waits for it
GUARD = threading.Lock()


def compared(now: bytes | None, before: bytes | None) -> dict:
    """Frame `now` against its frame `before` (core.pixels `compare_apart`, in a process of its own): {same, changed,
    total, share, rows, sizes, says}, or {error, says} when they cannot be compared: `missing` (a frame the board did
    not give), `unread` (a frame core.pixels does not read, said why) or `long` (given up after core.pixels LONGEST)."""
    if now is None or before is None:
        return {"error": "missing", "says": "Not compared: a frame of the pair could not be read from the board."}
    key = hashlib.sha256(now).hexdigest() + hashlib.sha256(before).hexdigest()
    with GUARD:
        lock = COMPARING.setdefault(key, threading.Lock())
    with lock:
        if key not in COMPARED:
            try:
                c = pixels.compare_apart(before, now)
                COMPARED[key] = {"same": c.same, "changed": c.changed, "total": c.total, "share": c.share,
                                 "rows": list(c.rows) if c.rows else None, "sizes": [list(s) for s in c.sizes],
                                 "says": compared_says(c)}
            except pixels.TooLong as e:
                COMPARED[key] = {"error": "long", "says": f"Not compared: {e}."}
            except ValueError as e:
                COMPARED[key] = {"error": "unread", "says": f"Not compared: {e}."}
            while len(COMPARED) > 256:
                COMPARED.pop(next(iter(COMPARED)))
        got = COMPARED[key]
    with GUARD:
        COMPARING.pop(key, None)
    return got


UNPAIRED = {"error": "unpaired", "says": "Not compared: it has no frame before by its name."}
WHY_NOT = {"unpaired": "with no frame before", "missing": "not read from the board",
           "unread": "in a form this does not read", "long": f"given up after {pixels.LONGEST} s"}


def pairs(kit_: dict, frames: Frames, ask: Row, ledger: Ledger) -> dict[str, tuple[bytes | None, bytes | None] | None]:
    """Each frame of the kit with its frame before, as bytes (`pair_bytes`), by name; None for a frame with none."""
    return {f["name"]: pair_bytes(kit_, f["name"], frames, ask, ledger) if f["before"] else None
            for f in kit_["frames"]}


def compare_all(paired: dict[str, tuple[bytes | None, bytes | None] | None]) -> dict[str, dict]:
    """Each pair of `pairs` compared (`compared`), by name; a frame with no frame before is `unpaired`. The pairs run
    side by side, at most core.pixels APART at once."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        got = list(pool.map(lambda p: UNPAIRED if p is None else compared(*p), paired.values()))
    return dict(zip(paired, got))


def result(kit_: dict, compare: dict[str, dict]) -> dict:
    """The look's comparison in one line, over every frame of the kit (`compare`, by name; a frame missing from it was
    not compared): {same, changed, not, why: {error: count}, says}, `says` as `mand look` and the page say it."""
    same = changed = 0
    why: dict[str, int] = {}
    for f in kit_["frames"]:
        c = compare.get(f["name"]) or UNPAIRED
        if c.get("error"):
            why[c["error"]] = why.get(c["error"], 0) + 1
        elif c.get("same"):
            same += 1
        else:
            changed += 1
    n = sum(why.values())
    frame = "frame" if same == 1 else "frames"
    says = f"Pixel by pixel: {same} {frame} the same, {changed} changed, {n} not compared"
    if n:
        says += ": " + ", ".join(f"{k} {WHY_NOT.get(e, e)}" for e, k in why.items())
        before = kit_.get("before") or {}
        if why.get("unpaired") == len(kit_["frames"]) and before.get("why"):
            says += f", as {before['why']}"
    return {"same": same, "changed": changed, "not": n, "why": why, "says": says + "."}


def compared_says(c: pixels.Compared) -> str:
    if c.same:
        return f"No pixel changed: {c.sizes[1][0]} by {c.sizes[1][1]}, the same as before."
    size = "" if c.sizes[0] == c.sizes[1] else \
        f" The frame is {c.sizes[1][0]} by {c.sizes[1][1]}, and was {c.sizes[0][0]} by {c.sizes[0][1]}."
    rows = f", in rows {c.rows[0] + 1:,} to {c.rows[1] + 1:,}" if c.rows else ""
    share = f"{c.share:.2%}" if c.share >= 0.0001 else "under 0.01%"
    return f"{c.changed:,} of {c.total:,} pixels changed ({share}){rows}.{size}"


def measures_says(m: dict | None) -> list[str]:
    """What the box measured on one frame, one line a measure, in words a person reads."""
    if not isinstance(m, dict):
        return ["Not measured: no box check framed it."]
    if m.get("error"):
        return [f"Not measured: {m['error']}."]
    out = []
    c = m.get("contrast") or {}
    out.append(f"Contrast: {c.get('failed', 0)} of {c.get('checked', 0)} texts under AA"
               + "".join(f"; {x['what']} \"{x['text']}\", {x['ratio']} of {x['need']} ({x['color']} on {x['ground']})"
                         for x in c.get("shown") or [])
               + (f"; {c['unknown']} over an image, not measured" if c.get("unknown") else "") + ".")
    g = m.get("grid") or {}
    out.append(f"Spacing: {g.get('off', 0)} of {g.get('checked', 0)} elements off the {g.get('unit')} px grid"
               + "".join(f"; {x['what']} {', '.join(x['off'])}" for x in g.get("shown") or []) + ".")
    t = m.get("tokens")
    out.append("Tokens: not measured, as connections.yml `cloud.tokens` names no file." if not t else
               f"Tokens: {t.get('off', 0)} of {t.get('checked', 0)} colours outside your {t.get('known')} token "
               "colours"
               + "".join(f"; {x['color']} on {x['what']}" for x in t.get("shown") or []) + ".")
    return out


def text(k: dict, compare: dict[str, dict] | None = None, saved: dict[str, str] | None = None) -> str:
    """The kit as `mand look` prints it: the look, its reference, each frame with its frame before, what it measured
    and, `compare`, each comparison by frame; `saved` the file each frame was written to."""
    a = k["ask"]
    since = datetime.fromisoformat(a["since"])
    lines = [f"The look on {a['on']}" + (f", for {a['issue']}" if a["on"] != a["issue"] else "")
             + f", asked {day(since)}: {a['what']}"]
    if a["same"]:
        lines.append("It says nothing should change: each frame is compared with its frame before.")
    if not a["open"]:
        lines.append(f"Answered `{a['word']}` by {a['by']}." if a.get("word") else f"Closed as {a['state']}.")
    r = k.get("reference")
    lines.append(f"Reference: {r['url'] or r['text']}" if r else "Reference: the consent names no `visual` line.")
    if k.get("unread"):
        return "\n".join([*lines, k["unread"]]) + "\n"
    b = k.get("before") or {}
    lines.append(f"Frames: {len(k['frames'])}, posted on {k['from']['issue']} at "
                 f"{day(datetime.fromisoformat(k['from']['at']))}.")
    if b.get("source") == "base":
        lines.append(f"Frames before: the base commit {str(b.get('sha') or '')[:12]}, framed by the box check.")
    elif b.get("source") == "look" and b.get("why") == SAME_POST:
        lines.append(f"Frames before: none, as {b['why']}.")
    elif b.get("source") == "look":
        lines.append(f"Frames before: the frames the last look saw, answered `{b['word']}` by {b['by']}"
                     + (f". {b['why'][0].upper()}{b['why'][1:]}." if b.get("why") else "."))
    else:
        lines.append(f"Frames before: none, as {b.get('why')}.")
    for f in k["frames"]:
        where = f" ({f['route']} at {f['width']} px)" if f.get("route") else ""
        lines.append(f"- {f['name']}{where}" + (f", saved as {saved[f['name']]}" if saved and f["name"] in saved else "")
                     + (": it could not be read from the board." if f["missing"] else ":"))
        if f.get("error") or f.get("overflow"):
            lines.append(f"  The box check: {f['error'] or 'the page is wider than the screen'}.")
        lines += [f"  {x}" for x in f["says"]]
        if f["before"]:
            lines.append(f"  Before: {f['before']}" + (f", saved as {saved[f['before']]}"
                                                        if saved and f["before"] in saved else "") + ".")
        if compare and f["name"] in compare:
            lines.append(f"  {compare[f['name']]['says']}")
    if compare:
        lines.append(result(k, compare)["says"])
    if a["open"]:
        opts = " or ".join(f"`{x}`" for x in a["replies"]) or "a reply"
        lines.append(f"Reply on {a['on']}: {opts}.")
    return "\n".join(lines) + "\n"

