# SPDX-License-Identifier: BUSL-1.1
"""`mand start`: from a bare server to "Nothing is missing" in one command (STK-3079, board 28 of the design canvas).
`cli/__init__.py` only registers it.

It does the install guide's "Start from nothing" in its order, and stops only where a person decides or signs in: the
installs (one yes, one sudo), the board (Multica on this server or Multica Cloud), the owner's email and the team's,
the Claude sign-in, the GitHub sign-in, mand init's 3 questions, the merge of the rules (a yes, the owner's go) and the
merge check required on main (a yes). Each step looks first at what is there and skips what is done, so a run that
stopped goes on from where it stopped when it is run again.

1. The server: Linux with systemd for its user (the daemon's service), sizes named, the system named when it is not
   Ubuntu 24.04 or Debian 12 or later, which are the ones it installs on.
2. What is missing among git, gh, Docker with compose, the multica command and Claude Code, listed, then installed on
   one yes: one `sudo -v`, then apt, Docker's own install script, the docker group and linger as root, and Multica's and
   Claude Code's install scripts as the user. A user just added to the docker group runs on in `sg docker`.
3. The board. On this server: Multica's own install script, pinned to the version the guide is tested with
   (`ready.MULTICA_TESTED`), then through Multica's API (adapters/multica.py `MulticaServer`) the owner, the workspace,
   the Mandately account as an admin, its personal access token, and an invitation for each person. A sign-in code is
   read from the backend's log when Multica has no mail service, and asked for when it has one. The account's email is
   `--account-email`, else `mandately@` and the owner's domain when that is a company's, else asked for: a public mail
   domain's `mandately@` is a stranger's mailbox. The account signs in before the owner invites it as an admin, so no
   admin invitation goes to an address whose code nobody answered. On Multica Cloud the
   accounts are made in the browser: it prints the steps and asks for the workspace and the account's token.
   `~/.config/mandately/env` gets MULTICA_TOKEN, MULTICA_SERVER_URL and MULTICA_WORKSPACE_ID.
4. The daemon, as files: the multica command signed in as the Mandately account (the token on stdin, never argv), its
   autostart, and a systemd drop-in, `multica-daemon.service.d/mandately.conf`, with Claude Code's token file as its
   EnvironmentFile and a PATH that finds mand and claude.
5. Claude Code's sign-in: `claude setup-token` in a terminal of its own, the token it prints taken from its output
   (hidden paste when it cannot be read), saved in `~/.config/multica-daemon.env` (0600), the daemon restarted, and the
   sign-in proven with one short turn (`ready.signin`, STK-3065).
6. GitHub: `gh auth login` by device code, `gh auth setup-git`. Mandately reads and posts with this sign-in too
   (`up.gh_token`); a token of its own is a card on Integrations.
7. The repository: cloned with gh into the home folder (or the checkout it runs in), git's name and email from the
   GitHub sign-in when git has none, and registered with the workspace. A board with no project gets its first one,
   named for the repository at stage new development, since each request names its project (STK-5210). Multica's
   child_done wake is turned off on the workspace (`child_done_off`, STK-5500): it would run a parent's agent when its
   sub-issues close, an ask answered among them, and post that run's output itself.
8. The rules: mand init's 3 questions (`init_command.run_init`), the pull request, "Merge it now?" (gh merges it as
   the person signed in), then "Require Mandately's merge check on main?" (adapters/github.py `protect`) once the rules
   are on.
9. `mand up` once (the stack, the wake hook, the schedule), then `mand agents push` (the agents, the repository
   registered, the control issue), then `mand ready`: "Nothing is missing", or the first piece missing with its fix.
   When the only piece missing is the watch's first pass on the new stack, it says so and waits for that pass, up to
   FIRST_PASS_WAIT, then checks again (`first_pass`, STK-5424).

Multica's API for accounts, workspaces, invitations and tokens is read from Multica 0.8.1's source; a call it refuses
prints the step to do by hand. Docker, the board and the person's terminal are behind `Io`, faked in
tests/test_start.py.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import platform
import re
import select
import shlex
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from mandately import __version__
from mandately.cli import local
from mandately.cli import ready as ready_cli
from mandately.cli import up as up_cli
from mandately.cli.local import CliError
from mandately.core import schema

AGAIN = "Then run mand start again: it goes on from where it stopped."
SYSTEMS = {"ubuntu": (24, 4), "debian": (12,)}         # what it installs on: Ubuntu 24.04 and Debian 12, or later
MEMORY_GB, DISK_GB = 4, 20                              # Multica, the stack and the agents' checkouts, roughly
MULTICA_REF = f"v{ready_cli.MULTICA_TESTED}"
MULTICA_INSTALL = f"https://raw.githubusercontent.com/multica-ai/multica/{MULTICA_REF}/scripts/install.sh"
# Multica's install script always takes the latest multica command, and its server the `latest` images (STK-2807 run 3
# found 0.8.2 on a box set up "at 0.8.1"), so the command comes from its tested release and the images by their tag
MULTICA_RELEASE = f"https://github.com/multica-ai/multica/releases/download/{MULTICA_REF}/"
MULTICA_SERVER_ENV = Path(".multica/server/.env")     # the script's own settings for its server (MULTICA_INSTALL_DIR)
ARCH = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
CLAUDE_INSTALL = "https://claude.ai/install.sh"
DOCKER_INSTALL = "https://get.docker.com"
APT = {"git": "git", "gh": "gh", "curl": "curl"}       # a command, and the package that brings it
UNIT = "multica-daemon.service"                         # the service `multica daemon autostart enable` writes
DROP_IN = Path(".config/systemd/user") / f"{UNIT}.d" / "mandately.conf"
DAEMON_ENV = Path(".config/multica-daemon.env")         # Claude Code's token, for the daemon's service
CODE = re.compile(r"\[DEV\] Verification code for (\S+): (\d{6})")
TOKEN_SHAPE = re.compile(r"sk-ant-oat01-[A-Za-z0-9_-]{20,}")
ESCAPES = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-_]")
WIDE = 500                      # columns of claude setup-token's terminal, so its address and token stay on one line
CODE_WAIT = 15                  # seconds the sign-in code may take to reach the backend's log
DAEMON_WAIT = 30                # seconds the daemon may take to say it runs after a restart
PROOF_WAIT = 15                 # seconds the restarted daemon's environment may take to read (STK-2807 run 3)
REEXEC = "MANDATELY_START_GROUP"    # set when it runs on in `sg docker`, so it never does twice
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# public mail domains: anyone may own mandately@ there. A name in PUBLIC_ANY counts under every ending (gmx.de, yahoo.fr).
PUBLIC_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com", "me.com",
               "mac.com", "proton.me", "protonmail.com", "pm.me", "aol.com", "mail.com", "zoho.com", "fastmail.com",
               "hey.com", "tutanota.com", "tuta.io", "web.de", "mail.ru", "qq.com", "163.com", "ymail.com"}
PUBLIC_ANY = {"gmx", "yahoo", "hotmail", "outlook", "live", "yandex"}


# --- what it reads from and says to the outside ---------------------------------------------------------------------
def _capture(argv: list[str], input: str | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=600, input=input,
                              stdin=None if input is not None else subprocess.DEVNULL,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})     # git never waits on a prompt
    except FileNotFoundError:
        return subprocess.CompletedProcess(argv, 127, "", f"{argv[0]}: not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", f"{argv[0]}: no answer in 600 seconds")


def _attach(argv: list[str]) -> int:
    """A command on the person's own terminal: a sign-in, sudo's password, an installer's progress."""
    try:
        return subprocess.run(argv).returncode
    except FileNotFoundError:
        return 127


def _shown(argv: list[str]) -> tuple[int, str]:
    """A command in a terminal of its own, WIDE columns, that the person sees and types into as usual, and whose output
    is kept: `claude setup-token` prints the token there."""
    import fcntl
    import pty
    import struct
    import termios
    import tty

    rows = 40
    with contextlib.suppress(OSError):
        rows = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0" * 8))[0] or rows
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execvp(argv[0], argv)
        finally:
            os._exit(127)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, WIDE, 0, 0))
    kept = bytearray()
    stdin = 0 if os.isatty(0) else None         # no terminal (a pipe, a test): nothing to pass on
    restore = None
    if stdin is not None:
        restore = termios.tcgetattr(stdin)
        tty.setraw(stdin)
    try:
        while True:
            ready, _, _ = select.select([fd] + ([stdin] if stdin is not None else []), [], [])
            if fd in ready:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    data = b""
                if not data:
                    break
                kept.extend(data)
                os.write(1, data)
            if stdin is not None and stdin in ready:
                data = os.read(stdin, 1024)
                if data:
                    os.write(fd, data)
    finally:
        if restore is not None:
            termios.tcsetattr(stdin, termios.TCSAFLUSH, restore)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status), kept.decode(errors="replace")


def _os_release() -> dict:
    try:
        text = Path("/etc/os-release").read_text()
    except OSError:
        return {}
    pairs = (ln.split("=", 1) for ln in text.splitlines() if "=" in ln)
    return {k.strip(): v.strip().strip('"') for k, v in pairs}


def _sizes() -> tuple[float, float]:
    """(memory, free disk in the home folder), in GB."""
    memory = 0.0
    with contextlib.suppress(OSError, ValueError, IndexError):
        line = next(ln for ln in Path("/proc/meminfo").read_text().splitlines() if ln.startswith("MemTotal:"))
        memory = int(line.split()[1]) / 1024 / 1024
    return memory, shutil.disk_usage(Path.home()).free / 1024 ** 3


def _reexec(argv: list[str]) -> None:
    os.execvp(argv[0], argv)


@dataclass
class Io:
    """Everything `mand start` reads from and says to the outside, swappable in tests."""
    run: Callable[..., subprocess.CompletedProcess] = None    # a command whose output it reads: (argv, input=None)
    attach: Callable[[list[str]], int] = None       # a command on the person's terminal
    shown: Callable[[list[str]], tuple[int, str]] = None    # a command on its own terminal, its output kept
    ask: Callable[[str], str] = None
    secret: Callable[[str], str] = None
    out: Callable[[str], None] = None
    which: Callable[[str], str | None] = None
    transport: object = None                        # the board's HTTP transport (adapters/http.py); None: urllib
    sleep: Callable[[float], None] = None
    clock: Callable[[], float] = None
    reexec: Callable[[list[str]], None] = None
    os_release: Callable[[], dict] = None
    sizes: Callable[[], tuple[float, float]] = None
    daemon: Callable[[], dict | None] = None        # this machine's daemon, as `mand ready` reads it
    ready: object = None                            # ready_cli.Env, for the sign-in's proof and the last check
    up: Callable = None                             # `mand up`
    init: Callable = None                           # mand init's questions and pull request: init_command.run_init
    agents: Callable = None                         # `mand agents push`
    build: Callable = None                          # local.build_adapter
    environ: dict = field(default_factory=lambda: os.environ)
    home: Path = None

    def __post_init__(self):
        self.run = self.run or _capture
        self.attach = self.attach or _attach
        self.shown = self.shown or _shown
        self.ask = self.ask or up_cli._ask
        self.secret = self.secret or up_cli.hidden
        self.out = self.out or (lambda s="": print(s, flush=True))
        self.which = self.which or shutil.which
        self.sleep = self.sleep or time.sleep
        self.clock = self.clock or time.time
        self.reexec = self.reexec or _reexec
        self.os_release = self.os_release or _os_release
        self.sizes = self.sizes or _sizes
        self.daemon = self.daemon or ready_cli._daemon
        self.ready = self.ready or ready_cli.Env()
        self.up = self.up or up_cli.cmd_up
        self.init = self.init or _run_init
        self.agents = self.agents or _push_agents
        self.build = self.build or local.build_adapter
        self.home = self.home or Path.home()


def _run_init(args, pack_suggestion: str):
    from mandately.cli import init_command
    return init_command.run_init(args, show=False, pack_suggestion=pack_suggestion, agents_sign=True)


def _push_agents(root: Path) -> int:
    from mandately.cli import agents as agents_cli
    return agents_cli.cmd_agents(argparse.Namespace(action="push", names=[], unmerged=False, state=None, runtime=None,
                                                    repo=str(root)))


def _yes(io: Io, question: str, suggestion: str = "yes") -> bool:
    said = io.ask(f"{question} [{suggestion}] ").strip().lower() or suggestion
    return said in ("y", "yes")


def _first(text: str) -> str:
    return next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "no reason given")


def _why(r: subprocess.CompletedProcess) -> str:
    return _first(r.stderr or r.stdout).rstrip(".")


def _home(io: Io, p: Path) -> str:
    return "~/" + str(p.relative_to(io.home)) if p.is_relative_to(io.home) else str(p)


# --- 1. the server --------------------------------------------------------------------------------------------------
def server(io: Io) -> None:
    if not sys.platform.startswith("linux"):
        raise CliError("mand start sets up a Linux server. On this machine, follow the install guide's other path, "
                       "You already use Multica.")
    if io.run(["systemctl", "--user", "show-environment"]).returncode != 0:
        raise CliError("This session has no systemd for your user, which the daemon needs to keep running after you "
                       "sign out. Sign in to the server with ssh as this user, not through su or sudo -i, then run mand "
                       "start again. On a server without systemd, set it up by hand, as the install guide's Start from "
                       "nothing by hand says.")
    memory, disk = io.sizes()
    if (memory and memory < MEMORY_GB) or disk < DISK_GB:
        io.out(f"This server has {memory:.0f} GB of memory and {disk:.0f} GB free. Multica, Mandately's stack and your "
               f"agents need about {MEMORY_GB} GB and {DISK_GB} GB, so they may run short.")


def supported(release: dict) -> bool:
    want = SYSTEMS.get(release.get("ID", ""))
    try:
        have = tuple(int(x) for x in release.get("VERSION_ID", "").split("."))
    except ValueError:
        return False
    return want is not None and have >= want


# --- 2. the installs ------------------------------------------------------------------------------------------------
@dataclass
class Plan:
    found: list[str]
    missing: list[str]                  # what a person reads: "the multica command", "Claude Code"
    root: list[str]                     # the lines run as root, under one sudo
    user: list[str]                     # the lines run as this user
    inject: bool = False                # psycopg beside this mand, by pipx


def multica_command() -> str:
    """The root line that puts the multica command of the tested release in /usr/local/bin, where Multica's install
    script puts it, from that release's own archive: the script itself always takes the latest."""
    arch = ARCH.get(platform.machine().lower(), "amd64")
    url = f"{MULTICA_RELEASE}multica-cli-{ready_cli.MULTICA_TESTED}-linux-{arch}.tar.gz"
    return (f'd=$(mktemp -d) && curl -fsSL {url} | tar -xz -C "$d" multica && '
            f'install -m 0755 "$d/multica" /usr/local/bin/multica && rm -rf "$d"')


def multica_version(io: Io) -> str:
    """The multica command's version, as `multica version` says it ("multica 0.8.1 (commit ...)"), or ''."""
    r = io.run(["multica", "version"])
    words = (r.stdout or "").split() if r.returncode == 0 else []
    return words[1].lstrip("v") if len(words) > 1 else ""


def pin_multica(io: Io) -> None:
    """After Multica's install script: the tested multica command back in place of the latest it took, and the tested
    images kept in its server's settings, so a restart of Multica's stack keeps them too."""
    if multica_version(io) != ready_cli.MULTICA_TESTED:
        if io.attach(["sudo", "sh", "-c", "set -e; " + multica_command()]) != 0:
            raise CliError(f"The multica command of Multica {ready_cli.MULTICA_TESTED} did not install; its messages "
                           "are above. " + AGAIN)
    f = io.home / MULTICA_SERVER_ENV
    if f.is_file():
        up_cli.set_env(f, {"MULTICA_IMAGE_TAG": MULTICA_REF})


def _pipx() -> bool:
    return "pipx" in Path(sys.prefix).parts and Path(sys.prefix).name == "mandately"


def plan(io: Io) -> Plan:
    user = io.environ.get("USER") or os.environ.get("USER") or "root"
    found, missing, apt, root, mine = [], [], [], [], []
    for cmd in ("git", "gh"):
        if io.which(cmd):
            found.append(cmd)
        else:
            missing.append(cmd)
            apt.append(APT[cmd])
    docker = io.which("docker")
    compose = bool(docker) and io.run(["docker", "compose", "version"]).returncode == 0
    if docker and compose:
        v = io.run(["docker", "version", "--format", "{{.Client.Version}}"])
        found.append(f"Docker {'.'.join(v.stdout.strip().split('.')[:2])}" if v.returncode == 0 and v.stdout.strip()
                     else "Docker")
    elif docker:
        missing.append("Docker's compose plugin")
        apt.append("docker-compose-plugin")
    else:
        missing.append("Docker")
        root += [f"curl -fsSL {DOCKER_INSTALL} | sh", f"usermod -aG docker {shlex.quote(user)}"]
    if not io.which("curl") and (not docker or not io.which("multica") or not io.which("claude")):
        apt.append("curl")
    if io.which("multica"):
        found.append("the multica command")
    else:
        missing.append("the multica command")
        root.append(multica_command())
    if io.which("claude") or (io.home / ".local/bin/claude").is_file():
        found.append("Claude Code")
    else:
        missing.append("Claude Code")
        mine.append(f"curl -fsSL {CLAUDE_INSTALL} | bash")
    inject = not up_cli.has_psycopg() and _pipx()
    if inject:
        missing.append("psycopg, for the stack's ledger")
    linger = io.run(["loginctl", "show-user", user, "--property=Linger"])
    if "Linger=yes" not in (linger.stdout or ""):
        root.append(f"loginctl enable-linger {shlex.quote(user)}")
    if apt:
        root[:0] = ["apt-get update -qq", "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "
                    + " ".join(dict.fromkeys(apt))]
    return Plan(found, missing, root, mine, inject)


def _names(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def installs(io: Io, argv: list[str]) -> None:
    """What is missing, installed with one sudo. The PATH and the docker group are seen to on every run: a run in the
    session an earlier run installed in finds what it put in ~/.local/bin, and a docker group it joined."""
    _on_path(io)
    p = plan(io)
    if p.missing or p.root:
        _install(io, p)
    else:
        io.out(f"Found: {_names(p.found)}. Nothing to install.")
    docker_group(io, argv)


def _install(io: Io, p: Plan) -> None:
    io.out(f"Found: {_names(p.found) if p.found else 'none of them'}."
           + (f" To install: {_names(p.missing)}." if p.missing else ""))
    if p.missing and not supported(io.os_release()):
        name = io.os_release().get("PRETTY_NAME") or "this system"
        raise CliError(f"mand start installs on Ubuntu 24.04 and Debian 12, or later, and this server runs {name}. "
                       f"Install {_names(p.missing)} by hand. " + AGAIN)
    linger = any(ln.startswith("loginctl") for ln in p.root)
    question = ("Install them with sudo?" if p.missing else
                "Keep your agents running after you sign out? This needs sudo once.")
    if p.missing and linger:
        io.out("With the same sudo, your agents keep running after you sign out.")
    if not _yes(io, question):
        raise CliError(f"Nothing was installed. Install {_names(p.missing)} by hand. " + AGAIN if p.missing else
                       "Linger stays off: the daemon stops when you sign out. Run sudo loginctl enable-linger $USER, "
                       "then run mand start again.")
    if p.root:
        if io.attach(["sudo", "-v"]) != 0:
            raise CliError("sudo refused. Run mand start as a user that may use sudo.")
        if io.attach(["sudo", "sh", "-c", "set -e; " + "; ".join(p.root)]) != 0:
            raise CliError("An install as root failed; its messages are above. " + AGAIN)
    for line in p.user:
        if io.attach(["bash", "-c", f"set -o pipefail; {line}"]) != 0:
            raise CliError(f"An install failed: {line}. Its messages are above. " + AGAIN)
    if p.inject and io.attach(["pipx", "inject", "mandately", "psycopg[binary]"]) != 0:
        raise CliError("pipx could not add psycopg beside mand. Run pipx inject mandately 'psycopg[binary]'. " + AGAIN)


def _on_path(io: Io) -> None:
    """The folders the installers write to, on this run's PATH, so the next steps find what they installed."""
    have = io.environ.get("PATH", "").split(os.pathsep)
    add = [d for d in (str(io.home / ".local/bin"), "/usr/local/bin") if d not in have]
    if add:
        io.environ["PATH"] = os.pathsep.join([*add, *have])


def docker_group(io: Io, argv: list[str]) -> None:
    """A user just added to the docker group is in it from their next sign-in: this run goes on in `sg docker`.
    A user never added (Docker there before mand start) is told how: `sg` would only ask for a group password."""
    r = io.run(["docker", "version", "--format", "{{.Server.Version}}"])
    if r.returncode == 0 or "permission denied" not in (r.stderr or "").lower():
        return
    user = io.environ.get("USER") or os.environ.get("USER") or "root"
    groups = io.run(["id", "-nG", user])
    if groups.returncode == 0 and "docker" not in groups.stdout.split():
        raise CliError(f"Docker refuses {user}, who is not in the docker group. Run sudo usermod -aG docker {user} "
                       "and sign out and in again. " + AGAIN)
    if io.environ.get(REEXEC):
        raise CliError("Docker still refuses this user. Sign out and in again, so the docker group applies. " + AGAIN)
    io.environ[REEXEC] = "1"
    io.out("You are in the docker group now. mand start goes on with it.")
    io.reexec(["sg", "docker", "-c", shlex.join(argv)])


# --- 3. the board -----------------------------------------------------------------------------------------------------
@dataclass
class Board:
    server: str                 # Multica's API, as this server's mand and the multica command reach it
    app: str                    # where people open it
    workspace: dict             # id, slug
    token: str                  # the Mandately account's personal access token
    owner: str                  # the owner's email
    people: list[str]           # everyone else invited
    here: bool                  # Multica runs on this server


def _workspace_slug(args, repository: str | None) -> str:
    raw = args.workspace or (repository.rsplit("/", 1)[-1] if repository else socket.gethostname().split(".")[0])
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if not slug:
        raise CliError("Name your workspace with --workspace, in lowercase letters, digits and hyphens.")
    return slug


def known_board(io: Io) -> Board | None:
    """The board an earlier run set up, from Mandately's tokens file, when its token still opens the workspace."""
    from mandately.adapters import multica
    filed = local.read_env_file(local.env_file())
    token, ws = filed.get("MULTICA_TOKEN", ""), filed.get("MULTICA_WORKSPACE_ID", "")
    if not token or not ws:
        return None
    url = filed.get("MULTICA_SERVER_URL") or multica.CLOUD
    try:
        b = multica.MulticaBoard(workspace=ws, server=url, token=token, transport=io.transport)
        space = b.workspace
        members = b.http.get(f"/api/workspaces/{space['id']}/members") or []
        me = str((b.http.get("/api/me") or {}).get("email") or "")
    except Exception:  # noqa: BLE001 - any failure: the board is set up again
        return None
    owner = next((str(m.get("email")) for m in members if m.get("role") == "owner"), "")
    people = [str(m.get("email")) for m in members if m.get("role") != "owner" and m.get("email") != me]
    return Board(url, filed.get("MULTICA_APP_URL", ""), space, token, owner, people, url != multica.CLOUD)


def board(args, io: Io, repository: str | None) -> Board:
    found = known_board(io)
    if found:
        io.out(f"Your board: the workspace {found.workspace.get('slug')}, signed in as the Mandately account.")
        return found
    where = args.board
    while where is None:
        said = io.ask("Your board: Multica on this server, or Multica Cloud? [this server] ").strip().lower()
        if said in ("", "this server", "here", "server", "this"):
            where = "here"
        elif said in ("cloud", "multica cloud"):
            where = "cloud"
        else:
            io.out("Type this server or cloud.")
    people = ask_people(io)
    made = on_this_server(args, io, people, repository) if where == "here" else on_cloud(args, io, people, repository)
    keep_board(made)
    return made


def ask_people(io: Io) -> list[str]:
    while True:
        said = io.ask("Owner's email, then your team's, separated by commas: ")
        people = list(dict.fromkeys(p.strip().lower() for p in said.split(",") if p.strip()))
        bad = [p for p in people if not EMAIL.fullmatch(p)]
        if people and not bad:
            return people
        io.out(f"{bad[0]} is not an email address." if bad else "Give the owner's email at least.")


def keep_board(b: Board) -> None:
    """The board in Mandately's tokens file, which every mand on this server reads."""
    from mandately.adapters import multica
    f = local.env_file()
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    values = {"MULTICA_TOKEN": b.token, "MULTICA_WORKSPACE_ID": str(b.workspace["id"])}
    if b.server != multica.CLOUD:
        values["MULTICA_SERVER_URL"] = b.server
    if b.app:
        values["MULTICA_APP_URL"] = b.app
    up_cli.set_env(f, values)
    os.environ.update(values)
    local.FROM_FILE.update(values)


def _published(io: Io, container: str, port: int) -> int | None:
    r = io.run(["docker", "port", container, f"{port}/tcp"])
    m = re.search(r":(\d+)\s*$", (r.stdout or "").strip().splitlines()[0]) if r.returncode == 0 and r.stdout else None
    return int(m[1]) if m else None


def _frontend(io: Io, project: str) -> str | None:
    r = io.run(["docker", "ps", "--filter", f"label=com.docker.compose.project={project}", "--filter",
                "label=com.docker.compose.service=frontend", "--format", "{{.Names}}"])
    return _first(r.stdout) if r.returncode == 0 and (r.stdout or "").strip() else None


def multica_here(io: Io) -> up_cli.Multica:
    found = up_cli.find_multica(io.run)
    if found:
        return found
    io.out(f"Installing Multica {ready_cli.MULTICA_TESTED} on this server, with its own install script. Its images "
           "take a few minutes.")
    if io.attach(["bash", "-c", f"set -o pipefail; curl -fsSL {MULTICA_INSTALL} | MULTICA_SELFHOST_REF={MULTICA_REF} "
                  f"MULTICA_IMAGE_TAG={MULTICA_REF} bash -s -- --with-server"]) != 0:
        raise CliError("Multica's install script failed; its messages are above. " + AGAIN)
    pin_multica(io)
    found = up_cli.find_multica(io.run)
    if not found:
        raise CliError("Multica's install script ended, and no Multica backend runs on this server. Check docker ps. "
                       + AGAIN)
    return found


def public_mail(domain: str) -> bool:
    """A domain anyone may have a mailbox on, so its `mandately@` is nobody's on the team."""
    domain = domain.lower()
    return domain in PUBLIC_MAIL or domain.split(".", 1)[0] in PUBLIC_ANY


def account_email(args, io: Io, people: list[str]) -> str:
    """The Mandately account's email: one the person gave, or `mandately@` and a company's domain, never an address the
    run made up on a public mail domain. Multica sends the account's sign-in code there."""
    owner = people[0]
    domain = owner.split("@", 1)[1]
    if args.account_email:
        given = args.account_email.strip().lower()
        if not EMAIL.fullmatch(given):
            raise CliError(f"{args.account_email} is not an email address. Give --account-email an address your team "
                           "reads.")
        if given in people:
            raise CliError(f"{given} is a person's email. Give --account-email an address of the account's own.")
        return given
    if not public_mail(domain):
        return f"mandately@{domain}"
    io.out(f"Your email is on {domain}, so the Mandately account needs an address of its own that your team reads: "
           "Multica sends its sign-in code there.")
    while True:
        said = io.ask("The Mandately account's email: ").strip().lower()
        if not EMAIL.fullmatch(said):
            io.out(f"{said} is not an email address." if said else "Give the account's email.")
        elif said in people:
            io.out(f"{said} is a person's email. Give the account an address of its own.")
        else:
            return said


def on_this_server(args, io: Io, people: list[str], repository: str | None) -> Board:
    from mandately.adapters import multica as adapter
    from mandately.adapters.http import HttpError, TransportError
    owner, team = people[0], people[1:]
    account = account_email(args, io, people)
    m = multica_here(io)
    port = _published(io, m.container, m.port) or m.port
    front = _frontend(io, m.project)
    app = f"http://localhost:{(_published(io, front, 3000) if front else None) or 3000}"
    url = f"http://localhost:{port}"
    image = io.run(["docker", "inspect", "--format", "{{.Config.Image}}", m.container])
    tag = re.search(r":v?(\d+\.\d+\.\d+)\s*$", image.stdout or "") if image.returncode == 0 else None
    api = adapter.MulticaServer(url, io.transport)
    slug = _workspace_slug(args, repository)
    try:
        owner_session = sign_in(api, owner, m.container, io)
        space = api.create_workspace(owner_session, slug, slug)
        session = sign_in(api, account, m.container, io, account=True)  # makes the account and proves its mailbox
        api.name(session, "Mandately")
        api.invite(owner_session, space["id"], account, "admin")         # only then the admin invitation
        for inv in api.invitations(session):
            if inv.get("workspace_id") == space["id"]:
                api.accept(session, inv["id"])
        token = api.create_token(session, f"Mandately on {socket.gethostname()}")
        invited = [p for p in team if api.invite(owner_session, space["id"], p, "member")]
    except (HttpError, TransportError) as e:
        raise CliError(f"Multica refused a step of the setup ({e}). Make the workspace and the Mandately account in "
                       f"your browser at {app}, as the install guide's Start from nothing by hand says. Put the "
                       "account's token in ~/.config/mandately/env as MULTICA_TOKEN, with MULTICA_SERVER_URL and "
                       "MULTICA_WORKSPACE_ID. " + AGAIN) from e
    io.out(f"Multica {tag[1] + ' ' if tag else ''}is up. Made the workspace {slug} and its Mandately account, "
           f"{account}.")
    for p in invited:
        io.out(f"Invited {p}. They sign in to Multica at {app} with that email to join.")
    io.out(f"The owner, {owner}, signs in at {app} with that email.")
    return Board(url, app, space, token, owner, team, True)


def sign_in(api, email: str, container: str, io: Io, account: bool = False) -> str:
    """A session for `email`: a sign-in code sent, then read from the backend's log, where Multica writes it when it
    sends no email, or asked for. No code, or one Multica refuses, stops the run: for the Mandately account, with
    `--account-email`, since a mailbox nobody reads is the likely cause."""
    from mandately.adapters.http import HttpError
    whose = f"{email}, the Mandately account's email (--account-email)" if account else email
    retry = (f" If nobody reads {email}, give the account an address your team reads with --account-email. "
             if account else " ")
    since = int(io.clock())
    try:
        api.send_code(email)
    except HttpError as e:
        if e.status != 429:
            raise
        io.out("Multica sends one code a minute. Waiting for the next one.")
        io.sleep(60)
        since = int(io.clock())
        api.send_code(email)
    code = None
    for _ in range(CODE_WAIT):
        logs = io.run(["docker", "logs", "--since", str(since), container])
        code = next((c for e, c in reversed(CODE.findall((logs.stdout or "") + (logs.stderr or "")))
                     if e.lower() == email), None)
        if code:
            break
        io.sleep(1)
    if not code:
        code = io.ask(f"Multica sent a sign-in code to {whose}. The code: ").strip()
    if not code:
        raise CliError(f"No sign-in code was given for {email}, so nothing more was made on your board." + retry + AGAIN)
    try:
        return api.verify_code(email, code)
    except HttpError as e:
        if e.status != 400:
            raise
        raise CliError(f"Multica refused the sign-in code for {email} ({e})." + retry + AGAIN) from e


def on_cloud(args, io: Io, people: list[str], repository: str | None) -> Board:
    from mandately.adapters import multica
    io.out("On Multica Cloud, the accounts are made in your browser, at multica.ai:")
    io.out("  1. Sign in as the owner, make your workspace and invite " + (_names(people[1:]) if people[1:] else
                                                                           "your team") + ".")
    io.out("  2. Invite an email address you keep for Mandately, as an admin, and accept it as that account.")
    io.out("  3. Signed in as that account, make a personal access token under API Tokens. It starts with mul_.")
    while True:
        slug = io.ask(f"Your workspace's slug, the short name in its address: [{_workspace_slug(args, repository)}] "
                      ).strip() or _workspace_slug(args, repository)
        token = io.secret("The Mandately account's token, mul_... (hidden): ")
        if not token.startswith("mul_"):
            io.out("That is not the token. It starts with mul_.")
            continue
        try:
            space = multica.MulticaBoard(workspace=slug, server=multica.CLOUD, token=token,
                                         transport=io.transport).workspace
        except Exception as e:  # noqa: BLE001 - a refused token or an unknown workspace: said, then asked again
            io.out(f"Multica Cloud did not open the workspace {slug} with that token ({e}).")
            continue
        return Board(multica.CLOUD, "https://multica.ai", space, token, people[0], people[1:], False)


# --- 4. the daemon --------------------------------------------------------------------------------------------------
def drop_in(path: str) -> str:
    """The systemd drop-in for the daemon's service: Claude Code's token file, and a PATH that finds mand and claude."""
    value = path.replace("%", "%%").replace('"', "")
    return ("# Written by mand start: Claude Code's token for your agents, and the commands they run.\n[Service]\n"
            "EnvironmentFile=-%h/.config/multica-daemon.env\n"
            f'Environment="PATH={value}"\n')


def daemon_path(io: Io) -> str:
    """This run's PATH, with the folders of mand, claude and multica first, as the daemon's runs need them."""
    have = io.environ.get("PATH", "").split(os.pathsep)
    mand = Path(sys.argv[0]).resolve().parent if Path(sys.argv[0]).name in ("mand", "mandately") else None
    first = [str(d) for d in (mand, *(Path(w).parent for w in map(io.which, ("mand", "claude", "multica")) if w))
             if d]
    return os.pathsep.join(dict.fromkeys([*first, str(io.home / ".local/bin"), *have]))


def daemon(b: Board, io: Io) -> None:
    """The multica command signed in as the Mandately account, its autostart, and the drop-in, as files."""
    if b.here:
        for key, value in (("server_url", b.server), ("app_url", b.app)):
            r = io.run(["multica", "config", "set", key, value])
            if r.returncode != 0:
                raise CliError(f"multica config set {key} failed ({_why(r)}). " + AGAIN)
    r = io.run(["multica", "login", "--token"], input=b.token + "\n")
    if r.returncode != 0:
        raise CliError(f"The multica command did not sign in with the Mandately account's token ({_why(r)}). " + AGAIN)
    r = io.run(["multica", "daemon", "autostart", "enable"])
    if r.returncode != 0 and "not created by multica" not in ((r.stderr or "") + (r.stdout or "")).lower():
        # a unit written by hand, as the install guide had it, stays; the drop-in below applies to it too
        raise CliError(f"multica daemon autostart enable failed ({_why(r)}). " + AGAIN)
    f = io.home / DROP_IN
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(drop_in(daemon_path(io)))


def restart(io: Io) -> None:
    io.run(["systemctl", "--user", "daemon-reload"])
    io.run(["multica", "daemon", "stop"])               # one started by hand, before its service takes over
    r = io.run(["systemctl", "--user", "restart", UNIT])
    if r.returncode != 0:
        raise CliError(f"The daemon's service did not start ({_why(r)}). Read journalctl --user -u {UNIT}. " + AGAIN)
    for _ in range(DAEMON_WAIT):
        if io.daemon():
            return
        io.sleep(1)
    raise CliError(f"The daemon's service started, and the daemon says it is not running after {DAEMON_WAIT} seconds. "
                   f"Read journalctl --user -u {UNIT}. " + AGAIN)


# --- 5. Claude Code's sign-in ---------------------------------------------------------------------------------------
def token_in(text: str) -> str | None:
    """The sign-in token in what `claude setup-token` printed, its terminal's escapes taken out; None when none is."""
    found = TOKEN_SHAPE.findall(ESCAPES.sub("", text or ""))
    return found[-1] if found else None


def has_token(io: Io) -> bool:
    filed = local.read_env_file(io.home / DAEMON_ENV)
    return (filed.get("CLAUDE_CODE_OAUTH_TOKEN", "").startswith(ready_cli.TOKEN)
            or filed.get("ANTHROPIC_API_KEY", "").startswith(ready_cli.KEY))


def claude_token(io: Io) -> None:
    """Claude's sign-in for the agents: the token `claude setup-token` prints, saved where the daemon reads it."""
    io.out("Sign in to Claude for your agents. Open the address below, sign in, paste the code.")
    claude = io.which("claude") or str(io.home / ".local/bin/claude")
    _, said = io.shown([claude, "setup-token"])
    token = token_in(said)
    for _ in range(2):
        if token:
            break
        typed = io.secret("Paste the token Claude printed, sk-ant-oat01-... (hidden): ")
        token = typed if typed.startswith(ready_cli.TOKEN) else None
        if not token:
            io.out("That is not the token. It starts sk-ant-oat01-, and the code from the browser comes before it.")
    if not token:
        raise CliError("No token was saved. Run claude setup-token yourself, and save the token as the install guide "
                       "says. " + AGAIN)
    f = io.home / DAEMON_ENV
    f.parent.mkdir(parents=True, exist_ok=True)
    up_cli.set_env(f, {"CLAUDE_CODE_OAUTH_TOKEN": token})


def prove(io: Io) -> bool:
    """One short turn in the restarted daemon's environment. Just after a restart that environment may not read yet
    (STK-2807 run 3), so an unread piece is read again for PROOF_WAIT seconds before mand ready is left to prove it."""
    piece = ready_cli.signin(io.ready)
    for _ in range(PROOF_WAIT):
        if piece.state != "unread":
            break
        io.sleep(1)
        piece = ready_cli.signin(io.ready)
    if piece.state == "ok":
        io.out("Claude answered for your server's agents. Saved where the daemon reads it.")
        return True
    if piece.state == "unread":
        io.out("The token is saved where the daemon reads it. mand ready proves it with Claude at the end.")
        return True
    io.out(f"{piece.label}: {piece.detail}.")
    return piece.state != "missing"


def claude(io: Io) -> None:
    if not has_token(io):
        claude_token(io)
    restart(io)
    if not prove(io):
        claude_token(io)
        restart(io)
        if not prove(io):
            io.out("mand ready checks the sign-in again at the end.")


# --- 6. GitHub ------------------------------------------------------------------------------------------------------
def github(io: Io) -> dict:
    """The GitHub account the agents push as, signed in with gh: its login, name, email and id."""
    import json
    if io.run(["gh", "auth", "status", "--hostname", "github.com"]).returncode != 0:
        io.out("Sign in to GitHub as the account your agents push as. gh shows a code to type at "
               "github.com/login/device.")
        if io.attach(["gh", "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"]) != 0:
            raise CliError("The GitHub sign-in did not finish. " + AGAIN)
    io.run(["gh", "auth", "setup-git", "--hostname", "github.com"])
    r = io.run(["gh", "api", "user"])
    try:
        user = json.loads(r.stdout) if r.returncode == 0 else {}
    except ValueError:
        user = {}
    if not user.get("login"):
        raise CliError(f"gh is signed in, and GitHub did not say who as ({_why(r)}). " + AGAIN)
    io.out(f"Signed in as {user['login']}. Mandately uses this sign-in too.")
    return user


# --- 7. the repository ----------------------------------------------------------------------------------------------
def repository_name(said: str) -> str | None:
    m = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)?([\w.-]+/[\w.-]+?)(?:\.git)?/?", said.strip())
    return m[1] if m else None


def which_repository(args, io: Io) -> tuple[str | None, Path | None]:
    """(owner/name, the checkout it runs in) from the argument, else this checkout, else (None, None) for the
    question after the GitHub sign-in."""
    here = local.repo_root(Path(args.repo).resolve() if args.repo else Path.cwd())
    mine = local.github_repo(here) if here else None
    if args.repository:
        name = repository_name(args.repository)
        if not name:
            raise CliError(f"{args.repository} is no GitHub repository. Name it as owner/name.")
        return name, here if mine and mine.lower() == name.lower() else None
    return (mine, here) if mine else (None, None)


def repository(name: str | None, here: Path | None, user: dict, b: Board, io: Io) -> Path:
    while not name:
        name = repository_name(io.ask("Which repository holds your rules? Its owner/name on GitHub: "))
    identity(user, io)
    root, cloned = here, False
    if root is None:
        dest = io.home / name.split("/", 1)[1]
        if local.repo_root(dest) == dest and (local.github_repo(dest) or "").lower() == name.lower():
            root = dest
        elif dest.exists():
            raise CliError(f"{_home(io, dest)} is there and is no checkout of {name}. Move it, or run mand start in "
                           "your checkout. " + AGAIN)
        else:
            r = io.run(["gh", "repo", "clone", name, str(dest)])
            if r.returncode != 0:
                raise CliError(f"gh could not clone {name} ({_why(r)}). Check that {user['login']} may read it. "
                               + AGAIN)
            root, cloned = dest, True
    registered = register(name, b, io)
    if cloned:
        io.out(f"Cloned {name} into {_home(io, root)}" + (", and registered it with the workspace." if registered
                                                           else "."))
    else:
        io.out(f"Your checkout of {name} is {_home(io, root)}." + (" It is registered with the workspace."
                                                                   if registered else ""))
    if not registered:
        io.out(f"Register it in your workspace's settings at {b.app or 'Multica'}: your agents' runs start in it.")
    return root


def identity(user: dict, io: Io) -> None:
    """git's name and email for the commits of the setup, from the GitHub sign-in, when git has none."""
    noreply = f"{user.get('id')}+{user['login']}@users.noreply.github.com"
    for key, value in (("user.name", user.get("name") or user["login"]), ("user.email", user.get("email") or noreply)):
        if io.run(["git", "config", "--global", key]).returncode != 0:
            io.run(["git", "config", "--global", key, str(value)])


def register(name: str, b: Board, io: Io) -> bool:
    from mandately.adapters import multica
    try:
        multica.MulticaBoard(workspace=str(b.workspace["id"]), server=b.server, token=b.token, writes=True,
                             transport=io.transport).add_repositories([f"https://github.com/{name}"])
    except Exception:  # noqa: BLE001 - the line says what to do; mand agents push registers it again
        return False
    return True


FIRST_PROJECT = "## Outcomes\nstage: new development\n"    # its outcome list is a person's, written on Projects


def first_project(name: str, b: Board, io: Io) -> None:
    from mandately.adapters import multica
    title = name.split("/", 1)[-1]
    try:
        made = multica.MulticaBoard(workspace=str(b.workspace["id"]), server=b.server, token=b.token, writes=True,
                                    transport=io.transport).first_project(title, FIRST_PROJECT)
    except Exception:  # noqa: BLE001 - the line says what to do
        io.out("Make a project on your board for your team's work: each request names the project it belongs to.")
        return
    if made:
        io.out(f"Made the project {made} on your board, for your team's work. Write what it must deliver on Projects "
               "once the stack is up.")


def child_done_off(b: Board, io: Io) -> None:
    """Multica's child_done wake off on the board: when a sub-issue closes it runs the parent's agent, whose output
    Multica posts itself, so an answered ask would wake its work's agent to post a reply nobody asked for (STK-5500)."""
    from mandately.adapters import base, multica
    try:
        wrote = multica.MulticaBoard(workspace=str(b.workspace["id"]), server=b.server, token=b.token, writes=True,
                                     transport=io.transport).child_done_off()
    except base.NotAllowed:
        return io.out("Multica refused to turn off its child_done wake: only a workspace owner or admin may. Make the "
                      "Mandately account an admin of the workspace, then run mand start again.")
    except Exception as e:  # noqa: BLE001 - said, with what to do; the setup goes on
        return io.out(f"Could not turn off Multica's child_done wake ({_first(str(e))}). The setup goes on. Run mand "
                      "start again to turn it off.")
    io.out("Turned off Multica's child_done wake on your board: an answered ask wakes no agent on its work." if wrote
           else "Multica's child_done wake is off on your board already.")


# --- 8. the rules ---------------------------------------------------------------------------------------------------
def rules_on(root: Path) -> Path | None:
    try:
        return local.merged_rules(root, local.state_dir(root) / "start-rules")
    except (CliError, OSError):
        return None


def rules(root: Path, name: str, b: Board, io: Io) -> Path | None:
    """The rules on main: mand init's questions, its pull request, and the merge on the person's yes. The rules'
    folder, or None while they wait."""
    on = rules_on(root)
    if on:
        io.out("Your rules are on main.")
        return on
    r = io.run(["gh", "pr", "list", "--repo", name, "--head", "mandately/init", "--state", "open", "--json", "url",
                "--jq", ".[0].url"])
    url = (r.stdout or "").strip() if r.returncode == 0 else ""
    if not url:
        args = argparse.Namespace(repo=str(root), pack=None, answers=None, workspace=str(b.workspace.get("slug")),
                                  branch="mandately/init", no_push=False, yes=True, owner=b.owner, unmerged=False,
                                  state=None)
        opened = io.init(args, "team" if b.people else "default")
        if opened is None or not opened.url or "/pull/" not in opened.url:
            raise CliError((opened.next_step if opened else "No pull request was opened.")
                           + " Once it is merged, run mand start again.")
        url = opened.url
    number = url.rstrip("/").rsplit("/", 1)[-1]
    io.out(f"Opened {name}#{number}, Mandately: your team's rules. Its body lists every default.")
    if not _yes(io, "Merge it now? This is your go on the rules."):
        io.out(f"It waits for you at {url}. Merge it there, then run mand start again.")
        return None
    why = ""
    for how in ("--merge", "--squash", "--rebase"):
        m = io.run(["gh", "pr", "merge", url, how])
        if m.returncode == 0:
            break
        why = _why(m)
    else:
        io.out(f"GitHub did not merge it ({why}). Merge it at {url}, then run mand start again.")
        return None
    io.run(["git", "-C", str(root), "pull", "--ff-only", "--quiet"])      # the rules in this checkout too
    return rules_on(root)


def protect(folder: Path, io: Io) -> None:
    """Main requires Mandately's merge check, on the person's yes, once the rules post it."""
    from mandately.adapters.base import Refused
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    git = local.load_connections(folder).get("git") or {}
    if not git.get("repos"):
        return
    if git.get("writes") is not True:
        io.out("Your rules watch for a week first. Once they are on, mand ready asks for the merge check on main.")
        return
    forge = io.build("git", schema.over(git, writes=True))
    app = forge.app is not None     # with an App, main requires the check from it (STK-3166)
    source = " from Mandately's GitHub App" if app else ""
    lacking = []
    for repo in forge.repos:
        try:
            branch = forge.access(repo)["branch"]
            if app:
                lacks = forge.merge_check_required(repo, branch) != "app"
            else:
                required = forge.required_checks(repo, branch)
                lacks = required is None or forge.check_context not in required
        except (HttpError, TransportError, NotConnected):
            lacks = True
        if lacks:
            lacking.append(repo)
    if not lacking:
        io.out(f"Main requires {forge.check_context}{source} already.")
        return
    if not _yes(io, "Require Mandately's merge check on main?"):
        io.out("Main merges without it. mand ready names it until it is required.")
        return
    for repo in lacking:
        try:
            forge.protect(repo)
        except (PermissionError, Refused) as e:
            io.out(str(e).removeprefix("github: "))
        else:
            io.out(f"Main in {repo} requires {forge.check_context}{source} now. Nothing else in its protection "
                   "changed.")


# --- 9. the stack, the agents, the check ----------------------------------------------------------------------------
def stack(root: Path, io: Io) -> None:
    with ready_cli.held():
        io.up(argparse.Namespace(repo=str(root), dir=None, rules_repo=None, admin_email=None), claude_prompt=False)


def agents(root: Path, folder: Path | None, io: Io) -> None:
    if folder is None:
        return
    with ready_cli.held():
        try:
            io.agents(root)
        except CliError as e:
            io.out(f"Your agents are not on the board yet: {e}")


# The longest `mand start` waits for the watch's first pass on the stack it started: as long as the stack's healthcheck
# gives that pass (cli/up.py `stale`, WATCH_PASSED), so past it the stack is missing whatever the pass does (STK-5424).
FIRST_PASS_WAIT = int(up_cli.WATCH_PASSED.total_seconds())
FIRST_PASS_EVERY = 10   # seconds between two reads of the stack while it waits


def first_pass(pieces: list, io: Io) -> bool:
    """Whether the watch's first pass on the stack ended while `mand start` waited for it, which it does only when
    that pass is all that is missing (cli/up.py FIRST_PASS). It reads the stack alone while it waits, never the rest."""
    missing = [p for p in pieces if p.state == "missing"]
    if not missing or any(p.key != "stack" or p.reason != up_cli.FIRST_PASS for p in missing):
        return False
    io.out(f"Waiting for the watch's first pass, up to {FIRST_PASS_WAIT // 60} minutes. It ends a few minutes after "
           "the stack starts.")
    began = io.clock()
    while (waited := io.clock() - began) < FIRST_PASS_WAIT:   # the clock, as each read of the stack takes time too
        io.sleep(min(FIRST_PASS_EVERY, FIRST_PASS_WAIT - waited))
        read = io.ready.stack()
        if not read or read[3:4] != (up_cli.FIRST_PASS,):
            if read and read[0] == "ok":
                io.out(f"The watch's first pass ended after a wait of {round(io.clock() - began)} seconds.")
            return True
    io.out(f"The watch's first pass has not ended after {FIRST_PASS_WAIT // 60} minutes.")
    return False


def finish(root: Path, b: Board, io: Io) -> int:
    state = local.state_dir(root)
    workspace = str(b.workspace.get("slug") or "")
    pieces = ready_cli.check(root, state, io.ready, workspace=workspace)
    if first_pass(pieces, io):
        pieces = ready_cli.check(root, state, io.ready, workspace=workspace)
    with contextlib.suppress(Exception):
        ready_cli._keep(state, pieces)
    first = next((p for p in pieces if p.state == "missing"), None)
    io.out("")
    if first:
        io.out(f"First missing: {ready_cli.p_lower(first.label)}. {first.fix}".rstrip())
        io.out("Once it is fixed, run mand start again. mand ready shows every piece.")
        return 1
    port = local.read_env_file(up_cli.stack_dir() / ".env").get("MANDATELY_PORT") or up_cli.PORTS["MANDATELY_PORT"]
    io.out(f"Nothing is missing. Open Overview: http://localhost:{port}")
    return 0


def cmd_start(args, io: Io | None = None) -> int:
    io = io or Io()
    io.out(f"Mandately {__version__} sets up your team's server. About 15 minutes, most of it downloads.")
    server(io)
    installs(io, [sys.executable, "-m", "mandately.cli", *sys.argv[1:]])
    name, here = which_repository(args, io)
    b = board(args, io, name)
    daemon(b, io)
    claude(io)
    user = github(io)
    root = repository(name, here, user, b, io)
    if name is None:
        name = local.github_repo(root)
    first_project(name, b, io)
    child_done_off(b, io)
    folder = rules(root, name, b, io)
    if folder:
        protect(folder, io)
    stack(root, io)
    agents(root, folder, io)
    if folder:
        io.out("The baseline is measuring from your history. Overview shows it when it is done.")
    return finish(root, b, io)


COMMANDS = {"start": cmd_start}
