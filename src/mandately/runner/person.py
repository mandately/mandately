# SPDX-License-Identifier: BUSL-1.1
"""The person runner: `mand runner steps`, on a person's own machine, with their own sign-ins.

It works through the open steps (core.steps) that name that person, one at a time:
- it shows the one thing, who filed it and who last changed its description;
- it refuses a step whose description someone holding no role in people.yml changed after it was filed, since the
  command comes from the board and anyone who can edit the issue can change it;
- it runs the command only on a typed `yes`, in the person's own shell, where its secret is read and stays, in a
  checkout of its own (`in_checkout`), never one anyone works in, its output in a terminal (`shell`): a command prints
  what it prints when a person types it. On 2026-12-06 STK-5005's `gh run rerun` worked and its reply said Not done,
  as `gh` prints its "Requested rerun" line only to a terminal, and the runner read it through a pipe;
- a step whose `returns` names files says which, and where they go, before it runs (core.steps `sends_back`); they are
  read in the folder the command ran in before it goes (`collect`), and after a run that worked attached to the request
  the step serves, those files and nothing else, which the person agreed to by running it. A file missing, over
  MAX_RETURN_BYTES or holding what looks like a credential is not sent, and the step stays open, `Not done`;
- it checks the output for the expected text, shows the output here, and posts only the reply: the reply word, or
  `Not done` (NOT_DONE) when the command failed or its output lacked the expected text, then the exit code and whether
  the expected text was there. The output itself is never posted, even on a failure, because it may hold what the
  command read. None of it leaves this machine, not even scrubbed (the owner's decision of 2026-12-06: running it again
  costs less than one slip). Of a Run from the page, only the result goes to the ledger (core.steps `ran`): whether it
  worked, the exit code and whether the expected text was there; whoever wants to see why runs the command again;
- when the reply says it worked, it moves the step to done on a board that offers `close_step`. The reply alone
  closes it on the ledger, and a step done is never offered again: nor is one the ledger closed when the machine has
  the ledger (`closed`), such as a step answered on the stack's page (STK-3110). A step whose command failed stays
  open, since its person's part is not done yet: they fix what it checks and run it again. Only their own `failed`
  gives it up and closes it (core.steps `closes`). Until 2026-12-04 the runner's reply began with `failed` and so
  closed the step: three of a person's four Runs that evening failed and left the Inbox as done (STK-4911,
  STK-4916, STK-4918).

Two modes run a step without a typed `yes` (STK-4843), each a capability of the system for anyone, a deputy included:
- `--watch` keeps looking, and takes its person's Run from the stack's page as their `yes`: the mark
  `step:run:<key>` the page writes on the ledger (core.steps `ask_run`), taken once (`runs`). It keeps the mark
  `step:runner:<person>` each look, so the page offers Run only while it is connected (core.steps `watching`);
- `--auto` runs each step whose command its person's standing consent runs (people.yml `consent`, an `action: run
  <command>` line, core.deputies `run_line`), and names that line in its reply; any other step it leaves, and so a
  step that sends files back (`returns`), which its person sees named before it runs.
Neither runs a step someone with no role changed at any time after it was filed (each change, not only the last), a
Run whose step's command is not the one its person pressed Run on (the Run keeps its hash, core.steps `digest`), nor a command
the shell cannot read (`bash -n`, `unreadable`): 5 of
143 steps in 30 days began with a stray backtick (STK-3996, STK-4434, STK-4437, STK-4485, STK-4837), which a shell
refuses. A typed `yes` is refused the same. `--for <person>` runs a person's steps as their deputy (core.deputies):
its board account answers, and its words count as theirs where their standing consent allows.
"""
from __future__ import annotations

import errno
import os
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Collection, Mapping

from mandately.adapters.base import WritesOff, offers
from mandately.core import deputies
from mandately.core.policy import PolicySet
from mandately.core.steps import MATCHED, MAX_RETURN_BYTES, NOT_DONE, digest, named, returned, sends_back, unreadable
from mandately.evidence import redact

try:                        # a terminal for the command's output (`shell`); Windows has none, and takes pipes
    import fcntl
    import pty
    import termios
except ImportError:         # pragma: no cover - Windows
    pty = None


@dataclass(frozen=True)
class Outcome:
    ref: str
    result: str                 # ok, failed, skipped, refused, unposted (done here, but the board does not take posts)
    exit: int | None = None
    matched: bool | None = None
    why: str | None = field(default=None, compare=False)    # why it was not run or posted, in words a person reads


# A terminal for the command's output (`shell`): wide, so a table is not cut to 80 columns, with no pager and no colour.
ROWS, COLUMNS = 50, 250
QUIET = {"PAGER": "cat", "GH_PAGER": "cat", "GIT_PAGER": "cat", "NO_COLOR": "1"}
ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[PX^_][^\x1b]*\x1b\\"
                     r"|[()*+][0-9A-Za-z]|[@-Z\\-_=>78])")     # colour, cursor and title codes
LINE_ENDS = re.compile(r"\r+\n")        # a terminal ends a line with \r\n, and one a command ends with \r\n with \r\r\n


def as_printed(raw: str) -> str:
    """What a terminal shows of `raw`, as text: each line ending read as \\n, colour and cursor codes taken out."""
    return ESCAPES.sub("", LINE_ENDS.sub("\n", raw or ""))


CAP = 3     # a watch's Runs going at once, each in a checkout of its own (a large repository's takes gigabytes)


class NoCheckout(Exception):
    """git could not make a step's checkout (`in_checkout`): nothing ran."""


class Stopped(Exception):
    """The runner stopped while the command ran (`Side.stop`): its step gets no reply."""


def shell(command: str, cwd: Path | None = None, side: Side | None = None,
          keep: Callable[[Path], None] | None = None) -> tuple[int, str]:
    """Run `command` in the person's own shell, in `cwd` when given: (exit code, what it printed, `as_printed`). Its
    output and errors go to a terminal of its own, ROWS by COLUMNS, so it prints what it prints when a person types it,
    and its input is /dev/null, so nothing it runs can ask a question and wait (`gh` asks only when both are terminals);
    with QUIET in its environment, nothing pages or colours. Where no terminal opens (Windows), pipes. What it printed
    stays on this machine: it is shown here and checked for the expected text, never sent (module doc). With `side`, a
    watch's Run: in a session of its own, so Ctrl-C at the runner reaches the runner alone, which ends the command
    itself (`Side.stop`) and posts no reply for it (`Stopped`), never a `failed` for a command it ended. `keep` is
    given the folder the command ran in once it ends, before anything removes it: the files a step sends back
    (`collect`)."""
    argv = [os.environ.get("SHELL") or "/bin/sh", "-c", command]
    if side is not None and side.stopping.is_set():
        raise Stopped(command)
    master = child = None
    try:                                    # no `pty` (Windows), or no terminal to open (a box without /dev/pts): pipes
        master, child = pty.openpty() if pty is not None else (None, None)
    except OSError:
        pass
    if child is not None:
        fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
    out = {"stdout": child, "stderr": child} if child is not None else \
        {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    try:
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, cwd=cwd, env={**os.environ, **QUIET},
                             start_new_session=side is not None, **out)
    except BaseException:
        if master is not None:
            os.close(master)
        raise
    finally:
        if child is not None:
            os.close(child)                 # the command holds its end: the last to close it ends the reading
    if side is not None:
        side.hold(p)
    try:
        raw = _read(master) if master is not None else p.stdout.read()
        p.wait()
    except BaseException:                   # Ctrl-C at a typed yes: the command ends too, as subprocess.run ends it
        p.kill()
        p.wait()
        raise
    finally:
        if side is not None:
            side.let_go(p)
        if master is not None:
            os.close(master)
        else:
            p.stdout.close()
    if side is not None and side.stopping.is_set():
        raise Stopped(command)
    if keep is not None:
        keep(Path(cwd) if cwd is not None else Path.cwd())
    return p.returncode, as_printed(raw.decode("utf-8", "replace"))


def _size(n: int) -> str:
    return f"{n:,} bytes" if n < 1000 else f"{round(n / 1000):,} KB" if n < 1_000_000 else f"{n / 1e6:.1f} MB".replace(
        ".0 MB", " MB")


def collect(paths: list[str], where: Path) -> tuple[dict[str, bytes], str | None]:
    """The files a step sends back (core.steps `returned`), read in `where`, the folder its command ran in, before it
    goes: (their bytes by name, None), or ({}, why none is sent, as its reply says it after "but"): one missing or no
    file, one over MAX_RETURN_BYTES, or one holding what looks like a credential (evidence.redact), which never leaves
    the machine, whatever the step says. All or none: the step's filer needs each it named."""
    out: dict[str, bytes] = {}
    for raw in paths:
        f = Path(os.path.expanduser(raw))
        f = f if f.is_absolute() else where / f
        if not f.is_file():
            return {}, f"it made no `{raw}`" if not f.exists() else f"`{raw}` is not a file"
        size = f.stat().st_size
        if size > MAX_RETURN_BYTES:
            return {}, f"`{raw}` is {_size(size)}, over the {_size(MAX_RETURN_BYTES)} a step sends back"
        data = f.read_bytes()
        _, kinds = redact.text(data.decode("utf-8", "replace"))
        if kinds:
            return {}, f"`{raw}` holds what looks like a credential ({', '.join(dict.fromkeys(kinds))}), so it was " \
                       "not sent"
        name, n = f.name, 1
        while name in out:                  # two files of one name from two folders: both go, the second renamed
            n += 1
            name = f"{f.stem}-{n}{f.suffix}"
        out[name] = data
    return out, None


def _read(master: int) -> bytes:
    """All a terminal's output, until no process holds its other end: Linux says EIO then, macOS an empty read."""
    chunks = []
    while True:
        try:
            got = os.read(master, 65536)
        except OSError as e:
            if e.errno != errno.EIO:
                raise
            break
        if not got:
            break
        chunks.append(got)
    return b"".join(chunks)


def _git(where, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True)
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def in_checkout(repo: Path | None, side: Side | None = None) -> Callable[[str], tuple[int, str]]:
    """How the runner runs a step's command: in a checkout of its own, a git worktree of `repo`'s default branch
    (origin/HEAD, else HEAD) made for the run and removed after it, so a step that switches, installs or leaves files
    there never touches a checkout anyone works in: STK-4860's step switched the dev box's shared checkout off its
    branch (2026-12-04). Outside a git repository there is no checkout to touch, and it runs where the runner started.
    NoCheckout when git cannot make one: nothing ran."""
    top = _git(repo, "rev-parse", "--show-toplevel") if repo else None

    def run(command: str, keep: Callable[[Path], None] | None = None) -> tuple[int, str]:
        on = {"side": side} if side else {}
        if keep is not None:
            on["keep"] = keep
        if not top:
            return shell(command, **on)
        base = _git(top, "rev-parse", "--verify", "-q", "origin/HEAD^{commit}") or "HEAD"
        where = tempfile.mkdtemp(prefix="mand-step-")
        made = subprocess.run(["git", "-C", top, "worktree", "add", "-q", "--detach", where, base],
                              capture_output=True, text=True)
        if made.returncode:
            shutil.rmtree(where, ignore_errors=True)
            raise NoCheckout(" ".join(made.stderr.split())[-200:] or f"git worktree add exited {made.returncode}")
        try:
            return shell(command, Path(where), **on)
        finally:            # a worktree with submodules refuses `remove`: its folder goes, and prune forgets it
            gone = subprocess.run(["git", "-C", top, "worktree", "remove", "--force", where], capture_output=True)
            shutil.rmtree(where, ignore_errors=True)
            if gone.returncode:
                subprocess.run(["git", "-C", top, "worktree", "prune"], capture_output=True)
    return run


class Side:
    """A watch's Runs side by side (`mand runner steps --watch`): at most `cap` at once, each on a thread of its own
    with its own checkout (`in_checkout`), so a long command (a server, a 50-minute build) holds up no other Run, and
    the watch keeps looking, and keeping its mark for the page, while they run."""

    def __init__(self, cap: int = CAP):
        self.cap, self.stopping = cap, threading.Event()
        self._threads: dict[str, threading.Thread] = {}
        self._procs: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    def going(self) -> set[str]:
        """The keys of the steps whose run has not ended."""
        with self._lock:
            for key in [k for k, t in self._threads.items() if not t.is_alive()]:
                del self._threads[key]
            return set(self._threads)

    def start(self, key: str, work: Callable[[], None]) -> bool:
        """`work` for the step `key` on a thread of its own; False while it runs, `cap` runs go or the runner stops."""
        going = self.going()
        if key in going or len(going) >= self.cap or self.stopping.is_set():
            return False
        t = threading.Thread(target=work, name=f"step {key}", daemon=True)
        with self._lock:
            self._threads[key] = t
        t.start()
        return True

    def hold(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._procs.add(p)
            late = self.stopping.is_set()
        if late:
            _end(p)

    def let_go(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._procs.discard(p)

    def stop(self, wait: float = 30) -> None:
        """Ctrl-C at the runner: end each command still going, with its children (its session), and wait up to `wait`
        seconds for their threads, which post no reply for it (`Stopped`) and remove its checkout."""
        self.stopping.set()
        with self._lock:
            procs, threads = list(self._procs), list(self._threads.values())
        for p in procs:
            _end(p)
        for t in threads:
            t.join(wait / len(threads))


def _end(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass


def _at(s) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def _holds_a_role(policy: PolicySet, who: str) -> bool:
    p = policy.person(who)
    return p in policy.owner or any(p in people for people in policy.roles.values())


def changed_by_outsider(step: dict, policy: PolicySet) -> str | None:
    """Who changed the step's description after it was filed while holding no role, the first of them; else None.
    Every change counts (`edits`, oldest first), not only the last: a role holder's edit after an outsider's leaves
    the outsider's command in place. A board that gives only the last change is read by it (`edited_by`)."""
    filed = _at(step.get("filed_at"))
    edits = step.get("edits")
    if edits is None:
        edits = [{"by": step.get("edited_by"), "at": step.get("edited_at")}] if step.get("edited_by") else []
    for e in edits:
        by, at = e.get("by"), _at(e.get("at"))
        if by and at and not (filed and at <= filed) and not _holds_a_role(policy, by):
            return by
    return None


def reply(step: dict, ok: bool, code: int | None, matched: bool | None, how: tuple[str, str] = ("", ""),
          sent: str | None = None, unsent: str | None = None) -> str:
    """What is posted: the reply word, or NOT_DONE, which closes nothing (module doc), then the exit code and whether
    the expected text was there. `how`: what ran it without a typed `yes`, its flag and why (`--watch` on a Run, or
    `--auto` under a standing consent line). `sent`: what it sent back and where, a sentence; `unsent`: why the files
    the step names were not sent, which leaves it not done."""
    if code is None:
        return step["reply"]
    said = f"Ran the step's command on my machine (`mand runner steps{how[0]}`{how[1]}): exit code {code}"
    if matched is not None:
        said += ", and " + (MATCHED if matched else "its output did not contain the expected text")
    if unsent:
        said += f", but {unsent}"
    if ok:
        if sent:
            return f"{step['reply']}\n\n{said}. {sent} What it printed stays on my machine."
        return f"{step['reply']}\n\n{said}. The output stays on my machine."
    return f"{NOT_DONE}\n\n{said}. The output stays on my machine. The step stays open: fix what it checks, then run " \
           "it again."


def held(st: dict, policy: PolicySet, waiting: Mapping[str, str] | None, today: str) -> str | None:
    """Why `mand runner steps` leaves the open step `st` (a board's `open_steps` entry) for later, or None: what it
    waits for, read on the stack's ledger (`waiting`: core.steps `waiting` by upper-case key) where this machine has
    one. Without one, an `after` its metadata names holds it, as only the ledger reads whether that is met, and so does
    its day still to come (`today`, YYYY-MM-DD). A step with no marks is run as before (STK-5655)."""
    from mandately.core import checks, selection
    if waiting is not None:
        return waiting.get(str(st["ref"]).upper())
    md, names = st.get("metadata") or {}, selection.marks_of(policy)
    after = str(md.get(names["after"]) or "").strip()
    if after:
        return f"after {after}, which only your stack's ledger reads, and this machine has none"
    day = str(md.get(names["until"]) or "").strip()[:10]
    return f"from {day}" if checks.DAY.fullmatch(day) and checks.to_come(day, today) else None


def drain(board, policy: PolicySet, person: str, ask: Callable[[str], str] | None, say: Callable[[str], None],
          run: Callable[[str], tuple[int, str]] = shell, closed: Collection[str] = (), auto: bool = False,
          runs: Mapping[str, dict] | None = None, for_person: str | None = None,
          take: Callable[[str], None] | None = None,
          told: Callable[[Outcome], None] | None = None,
          hold: Callable[[dict], str | None] | None = None) -> list[Outcome]:
    """Each open step that names `person` (the board's id for them), in turn, but those in `closed` (closed on the
    ledger) and those `hold` says wait (`held`), each said once. `ask` None asks nothing: with `runs` (the Runs its
    person asked for from the page, by key, each with the hash of the command they pressed Run on, `--watch`) or
    `auto` (`--auto`, people.yml `consent` of `for_person`, the
    person by people.yml's name), a step neither covers is left for later, and said once. `take` takes a Run off the
    ledger before anything is run for it, so a Run runs once even when its reply cannot be posted. `told` hears what
    became of each Run from the page, the reason with it, so the page shows it on the step (core.steps `ran`): never
    its output, which stays on this machine."""
    out: list[Outcome] = []
    steps = board.open_steps(person, closed=closed)
    later = {st["ref"]: why for st in steps if hold is not None and (why := hold(st))}
    steps = [st for st in steps if st["ref"] not in later]
    for ref, why in later.items():
        say(f"{ref} waits: {why}. It is not run yet.")
    if not steps and ask is not None:
        say("No other steps wait for you." if later else "No steps wait for you.")
    whose = for_person or policy.person(person)
    lines = policy.standing_consent.get(whose, ())
    wanted = {str(k).upper(): v for k, v in (runs or {}).items()}

    def end(o: Outcome, run_from_page: bool) -> None:
        out.append(o)
        if run_from_page and told is not None and o.result != "skipped":   # a Run left for later is no news for it
            told(o)

    def refused(ref: str, said: str, why: str) -> Outcome:
        say(f"  Not run: {said}")
        return Outcome(ref, "refused", why=why)

    def one(st: dict, mark: dict | None) -> Outcome:
        ref, asked = st["ref"], mark is not None
        # a standing consent runs a command, never sends a file: one its person sees named first (`sends_back`)
        line = deputies.run_line(lines, st.get("command")) if auto and not returned(st.get("returns")) else None
        if ask is None and not asked and line is None:
            return Outcome(ref, "skipped")
        if asked and take is not None:
            take(ref)                           # taken first: it runs once, whatever happens next
        say(f"\n{ref}: {st['what']}")
        say(f"  Filed by {st.get('filed_by') or 'someone the board does not name'}" +
            (f"; its description was last changed by {st['edited_by']}." if st.get("edited_by") else "."))
        outsider = changed_by_outsider(st, policy)
        if outsider:
            return refused(ref, f"{outsider}, who holds no role in your rules, changed it after it was filed. Ask "
                                f"{st.get('filed_by') or 'whoever filed it'} to check the step, then run this again.",
                           f"{outsider}, who holds no role in your rules, changed the step after it was filed")
        if asked and mark.get("command") != digest(st.get("command"), st.get("returns")):
            if line is None:
                what = "its command or what it sends back is" if returned(st.get("returns")) else "its command is"
                return refused(ref, f"{what} not the one pressed Run on, on the stack's page. Check the step, then "
                                    "press Run again.", f"{what} not the one you pressed Run on")
            asked = False                       # its standing consent runs it, whatever the Run was on
        if st.get("command"):
            say(f"  Command:\n    {st['command']}")
            wrong = unreadable(st["command"])
            if wrong:
                return refused(ref, f"the shell cannot read this command ({wrong}). Ask "
                                    f"{st.get('filed_by') or 'whoever filed it'} to fix the step's `run:` line, then "
                                    "run this again.", f"the shell cannot read its command ({wrong})")
            if st.get("expected"):
                say(f"  It worked if the output contains: {st['expected']}")
            back = returned(st.get("returns"))
            if back:
                say("  " + sends_back(st.get("returns"), st.get("request"), ref))
            how = (" --watch", f", on {whose}'s Run from the page") if asked else \
                (" --auto", f", under the standing consent line `{line}`") if line else ("", "")
            if how[0]:
                say("  Running it: " + ("its person asked on the page." if asked else f"`{line}` runs it."))
            elif ask is None or ask("  Type yes to run it here, or press Enter to leave it: ").strip().lower() != "yes":
                return Outcome(ref, "skipped")
            got: list[tuple[dict[str, bytes], str | None]] = []
            try:
                code, output = run(st["command"], keep=lambda where: got.append(collect(back, where))) if back else \
                    run(st["command"])
            except NoCheckout as e:
                return refused(ref, f"no checkout could be made for it ({e}). Check that git works in your "
                                    "repository, then run this again.", f"no checkout could be made for it ({e})")
            if output.strip():
                say(output.rstrip())               # here only: never posted
            matched = None if not st.get("expected") else st["expected"] in output
            ok = code == 0 and matched is not False
            files, unsent = got[0] if got else ({}, None)
            if ok and back and not files:
                ok, unsent = False, unsent or "the runner could not read what it sends back"
        else:
            word = st.get("reply") or "done"
            # a step with no command is a person's hand: never run unasked
            if ask is None or ask(f"  Type {word} once you have done it, or press Enter to leave it: "
                                  ).strip().lower() != word.lower():
                return Outcome(ref, "skipped")
            ok, code, matched, how = True, None, None, ("", "")
            files, unsent = {}, None
        sent = None
        try:
            if ok and files:                    # the request's own: its agent reads its own issue
                target, names = str(st.get("request") or ref), named(list(files))
                try:
                    board.comment_files(target, f"/note {ref} sent back {names} from {whose}'s machine, after its "
                                        "command worked.", files)
                    sent = f"It sent back {names} to {target}."
                except WritesOff:
                    raise
                except Exception as e:  # noqa: BLE001 - not sent: the step stays open and says why
                    ok, unsent = False, f"the board did not take {names} ({type(e).__name__})"
            if unsent:
                say(f"  Not sent: {unsent}.")
            text = reply(st, ok, code, matched, how, sent, unsent)
            board.comment(ref, text)
        except WritesOff:
            text = reply(st, ok, code, matched, how)
            say(f"  Your board connection does not post yet (`writes: true` in connections.yml), so " + (
                "what it sends back was not sent: turn writes on, then run it again." if ok and files else
                f"reply on {ref} yourself: {text.splitlines()[0]}"))
            return Outcome(ref, "unposted", code, matched, why="your board connection does not post yet")
        except Exception as e:
            end(Outcome(ref, "unposted", code, matched, why=f"the board did not take its reply ({type(e).__name__})"),
                mark is not None)
            raise
        say(f"  Replied on {ref}: {text.splitlines()[0]}")
        if ok and offers(board, "issues"):
            try:
                board.close_step(ref)           # the reply closed it on the ledger; the board shows it done too
            except Exception as e:              # the reply is posted and the ledger closed it: only the board lags
                say(f"  The board kept {ref} open ({type(e).__name__}): move it to done there.")
        return Outcome(ref, "ok" if ok else "failed", code, matched, why=unsent)

    for st in steps:
        mark = wanted.get(st["ref"].upper()) if runs is not None else None
        end(one(st, mark), mark is not None)
    return out
