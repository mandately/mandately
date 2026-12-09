"""The runner as a container image and as one file (STK-3009). No test here needs Docker: the image's build is held
to what its install step does, from exactly the files the Dockerfile copies, and the one file runs in a Python that
cannot import Mandately."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from mandately import __version__
from mandately.evidence.redact import SECRET_KEY
from mandately.runner import binary

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "Dockerfile"


def instructions(text: str) -> list[tuple[str, str]]:
    """(INSTRUCTION, arguments) per line, continuations joined, comments dropped."""
    text = re.sub(r"\\\n", " ", "\n".join(x for x in text.splitlines() if not x.lstrip().startswith("#")))
    return [(m.group(1).upper(), m.group(2).strip()) for m in re.finditer(r"^\s*(\w+)\s+(.*)$", text, re.M)]


def final_stage() -> list[tuple[str, str]]:
    steps = instructions(DOCKERFILE.read_text())
    last = max(i for i, (k, _) in enumerate(steps) if k == "FROM")
    return steps[last:]


def loader(env: dict[str, str]) -> dict[str, str]:
    """A hand-built environment for starting this Python, with the dynamic loader's path kept: a Python built with a
    shared libpython and no rpath (CI's) does not start without it. It puts no module on Python's path."""
    if "LD_LIBRARY_PATH" in os.environ:
        env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
    return env


def rules(tmp_path) -> str:
    """A team's repository with the default rules and no board, for `mand runner start --unmerged`."""
    work = tmp_path / "rules"
    shutil.copytree(ROOT / "src" / "mandately" / "packs" / "default", work / ".mandately")
    (work / ".mandately" / "connections.yml").write_text("git: {kind: github, repos: [wexby/api]}\n")
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    return str(work)


# --- the image -------------------------------------------------------------------------------------------------------
def test_the_image_starts_mand_runner_start_through_the_stacks_entrypoint_as_a_user_of_its_own():
    stage = dict(final_stage())
    assert stage["ENTRYPOINT"] == '["/opt/mandately/deploy/entrypoint.sh"]' and stage["CMD"] == '["runner", "start"]'
    assert stage["USER"] == "mandately" and "MANDATELY_KEYS_DIR=/keys" in stage["ENV"]
    entry = (ROOT / "deploy" / "entrypoint.sh").read_text()
    assert re.search(r"\|\s*runner\s*\|", entry)          # the verb runs against the rules clone with --state /state


def test_the_image_pins_its_bases_and_holds_no_key():
    steps = instructions(DOCKERFILE.read_text())
    bases = [a.split()[0] for k, a in steps if k == "FROM"] + \
        [m for k, a in steps if k == "COPY" for m in re.findall(r"--from=(\S+:\S+)", a)]
    assert bases and all(re.search(r":\d+\.\d+\.\d+", b) for b in bases), bases
    named = [w.split("=")[0] for k, a in steps if k in ("ENV", "ARG") for w in a.split()]
    assert not [n for n in named if SECRET_KEY.match(n)], named
    copied = [w for k, a in steps if k == "COPY" and "--from" not in a for w in a.split()[:-1]]
    assert copied and all((ROOT / w).exists() for w in copied), copied
    assert not [w for w in copied if re.search(r"(^|/)\.env$|keys", w)]


def test_the_images_install_step_builds_from_exactly_what_it_copies_and_runs_mand_runner_start(tmp_path):
    tree = tmp_path / "context"
    for k, a in instructions(DOCKERFILE.read_text()):
        if k == "COPY" and "--from" not in a and not a.split()[-1].startswith("/"):
            for src in a.split()[:-1]:
                p, to = ROOT / src, tree / src
                to.parent.mkdir(parents=True, exist_ok=True)
                if p.is_dir():
                    shutil.copytree(p, to, ignore=shutil.ignore_patterns("__pycache__"))
                else:
                    shutil.copy2(p, to)
    out = tmp_path / "wheel"
    r = subprocess.run([sys.executable, "-m", "pip", "wheel", str(tree), "--no-deps", "--quiet", "-w", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    [whl] = out.glob("mandately-*.whl")
    site = tmp_path / "site"
    zipfile.ZipFile(whl).extractall(site)
    assert (site / "mandately" / "stack" / "entrypoint.sh").is_file()
    env = loader({"PATH": os.environ["PATH"], "HOME": str(tmp_path), "PYTHONPATH": str(site),
                  "MANDATELY_ENV_FILE": str(tmp_path / "no-env")})
    r = subprocess.run([sys.executable, "-c", "import sys; from mandately.cli import main; sys.exit(main())", "-C",
                        rules(tmp_path), "runner", "--unmerged", "--state", str(tmp_path / "state"), "start", "--once",
                        "--run", "agent"], capture_output=True, text=True, env=env, cwd=tmp_path)
    assert r.returncode == 1 and "Your connections name no board" in r.stderr, r.stderr


# --- the one file ----------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def one_file(tmp_path_factory) -> Path:
    return binary.build(tmp_path_factory.mktemp("dist") / "mand")


def bare(tmp_path, *argv) -> subprocess.CompletedProcess:
    """A Python with nothing installed: no site-packages (-S), no PYTHONPATH or working folder on its path (-I)."""
    env = loader({"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MANDATELY_ENV_FILE": str(tmp_path / "no-env")})
    return subprocess.run([sys.executable, "-I", "-S", *map(str, argv)], capture_output=True, text=True, env=env,
                          cwd=tmp_path)


def test_the_one_file_runs_mand_where_mandately_is_not_installed(one_file, tmp_path):
    assert bare(tmp_path, "-c", "import mandately").returncode == 1
    assert bare(tmp_path, "-c", "import yaml").returncode == 1
    r = bare(tmp_path, one_file, "--version")
    assert (r.returncode, r.stdout) == (0, f"mandately {__version__}\n"), r.stderr
    [cache] = (tmp_path / ".cache" / "mandately").iterdir()
    r = bare(tmp_path, one_file, "-C", rules(tmp_path), "runner", "--unmerged", "start", "--once", "--run", "agent")
    assert r.returncode == 1 and "Your connections name no board" in r.stderr, r.stderr
    assert list((tmp_path / ".cache" / "mandately").iterdir()) == [cache]       # unpacked once, then reused


def test_the_one_file_is_executable_carries_the_packs_and_the_stack_and_nothing_private(one_file, tmp_path):
    assert one_file.read_bytes().startswith(b"#!/usr/bin/env python3\n") and os.access(one_file, os.X_OK)
    names = zipfile.ZipFile(one_file).namelist()
    for want in ("__main__.py", "lib/mandately/cli/__init__.py", "lib/mandately/packs/default/classes.yml",
                 "lib/mandately/stack/compose.yml", "lib/mandately/admin/schemas/zones.yml.json", "lib/yaml/__init__.py",
                 "lib/licences/PyYAML-LICENSE"):
        assert want in names, want
    assert not [n for n in names if n.endswith((".pyc", ".so")) or "__pycache__" in n or n.endswith("/.env")]
    assert not [n for n in names if n.endswith("standards.yml")]
    assert binary.build(tmp_path / "again").read_bytes() == one_file.read_bytes()   # the same package, the same file
