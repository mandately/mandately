"""A file whose diff GitHub does not show (a diff too large to show) is read from the change's two commits, so its
credential names are checked instead of holding the change for the owner's `go`: three files of two changes waited for a
go only because GitHub left the patch out (STK-3249). The GitHub connection reads it with its own git access in its blobless clone, from the change's merge base
to its head (`patches`), and the check reads it only where the hold would come: on an issue whose consent binds keys.
A file it cannot read either still waits for the owner, as before. The change's fingerprint reads it on every change, so
a file counts by its lines, not by its blob, which moves whenever main changes it elsewhere (STK-5197)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mandately.core.ledger import SQLiteLedger
from fake_http import forge
from test_merge_check import OWNER_WAITS, Board, connect, pol, run  # noqa: F401  (pol is a fixture)

BIG = "".join(f"row_{i} = {i}\n" for i in range(3000))


@pytest.fixture
def origin(tmp_path):
    """wx/api with a change `fix` that adds lines to a large file, then main moving on after it branched."""
    o = tmp_path / "remotes" / "wx" / "api"
    o.mkdir(parents=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(o), "-c", "user.name=Dev", "-c", "user.email=dev@x", *args],
                              check=True, capture_output=True, text=True).stdout.strip()
    git("init", "--quiet", "-b", "main")
    (o / "src").mkdir()
    (o / "src" / "big.py").write_text(BIG)
    (o / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00binary")
    git("add", ".")
    git("commit", "--quiet", "-m", "main")
    git("checkout", "--quiet", "-b", "fix")
    secret = "row_1500 = 1500\nkey = os.environ['STRIPE_SECRET_KEY']\n"
    (o / "src" / "big.py").write_text(BIG.replace("row_1500 = 1500\n", secret))
    (o / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00other binary")
    git("commit", "--quiet", "-am", "the change")
    head = git("rev-parse", "HEAD")
    git("checkout", "--quiet", "main")
    (o / "src" / "big.py").write_text(BIG + "DEPLOY_TOKEN = None   # main's own, after the change branched\n")
    git("commit", "--quiet", "-am", "main moves on")
    return tmp_path, head


def test_the_connection_reads_an_unshown_diff_from_the_merge_base_to_the_head(origin):
    tmp, head = origin
    f, _ = forge(clones=tmp / "clones", git_remote=str(tmp / "remotes" / "{repo}"))
    got = f.patches("wx/api", head, ["src/big.py", "logo.png"])
    added = [line[1:] for line in got["src/big.py"].splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert added == ["key = os.environ['STRIPE_SECRET_KEY']"]       # main's later line is not the change's
    assert got["logo.png"] is None                                   # binary: no lines to read
    assert (tmp / "clones" / "wx-api.merges.git").is_dir()           # the clone merged_tree keeps
    assert f.patches("wx/api", head, ["src/big.py"]) == {"src/big.py": got["src/big.py"]}   # read once per head


def test_without_a_clone_or_a_fetch_the_connection_reads_none(origin):
    tmp, head = origin
    assert forge()[0].patches("wx/api", head, ["src/big.py"]) == {"src/big.py": None}       # no clone here
    f, _ = forge(clones=tmp / "clones", git_remote=str(tmp / "nowhere" / "{repo}"))
    assert f.patches("wx/api", head, ["src/big.py"]) == {"src/big.py": None}               # the fetch fails


# --- through the watch ------------------------------------------------------------------------------------------------
BIG_FILE = {"filename": "src/big.py", "status": "modified", "additions": 4000}    # a diff too large to show
DIFF = "@@ -1500,1 +1500,2 @@\n row_1500 = 1500\n+{line}\n"


def read_by(forge_, diff: str | None, asked: list):
    def patches(repo, sha, paths):
        asked.append((repo, paths))
        return {p: diff for p in paths}
    forge_.patches = patches


def test_a_credential_in_an_unshown_diff_fails_on_its_name_not_on_the_owner(pol):
    board, led, asked = Board(), SQLiteLedger(), []
    repo, f = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [BIG_FILE]
    read_by(f, DIFF.format(line="key = os.environ['STRIPE_SECRET_KEY']"), asked)
    run(pol, led, board, repo, f, 10)
    assert asked == [("wx/api", ["src/big.py"])] * 2      # the fingerprint's and the check's: GitHub's reads git once a head
    assert repo.statuses()[-1][1:] == ("failure", "Outside WX-21's consent: needs keys: STRIPE_SECRET_KEY.")


def test_an_unshown_diff_with_no_credential_no_longer_waits_for_the_owner(pol):
    board, led, asked = Board(), SQLiteLedger(), []
    repo, f = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [BIG_FILE]
    read_by(f, DIFF.format(line="row_new = 1"), asked)
    run(pol, led, board, repo, f, 10)
    assert asked and repo.statuses()[-1][1:] == ("pending", "Waits for a go from ann or bea.")


def test_a_file_the_blobs_cannot_give_either_still_waits_for_the_owner(pol):
    board, led, asked = Board(), SQLiteLedger(), []
    repo, f = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [BIG_FILE]
    read_by(f, None, asked)
    run(pol, led, board, repo, f, 10)
    assert asked and repo.statuses()[-1][1:] == ("pending", OWNER_WAITS.replace("`", ""))


def test_without_keys_bound_the_check_reads_no_diff_and_only_the_fingerprint_does(pol):
    board, led, asked = Board(), SQLiteLedger(), []
    board.said[0].data["consent_block"] = "scope: wx/api:src/\\*"                   # no keys: line
    repo, f = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [BIG_FILE]
    read_by(f, None, asked)
    run(pol, led, board, repo, f, 10)
    assert asked == [("wx/api", ["src/big.py"])]          # the fingerprint's alone (STK-5197)
    assert repo.statuses()[-1][1:] == ("pending", "Waits for a go from ann or bea.")
