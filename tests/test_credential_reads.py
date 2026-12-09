"""STK-3249 (STK-3214's credential-name false alarms: seven on 2026-11-12): a name is a credential the change adds when
an added line reads it from the environment or a secret store, as sensitive.yml `keys.reads` says in rows, never
because an upper-case word in code, a test or a doc holds KEY or TOKEN; and a name the change only moves is not added.

Without `keys.reads`, `keys.pattern` reads every added line as before, so no team's guardrail narrows by an upgrade;
the move rule holds for every team, since a moved line adds nothing. `keys.names` counts wherever it appears."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from conftest import private_pack
from mandately.core import gate, policy

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
# The rows a team writes (the operating team's pack's, in its own words there): environment reads in code, an env file's line,
# a compose `environment:` entry, an interpolation in YAML, a tokens file's or a secret store's value; tests and docs
# hold none.
READS = r"""keys:
  reads:
    - files: ["*.py", "!tests/*", "!test_*.py"]
      read: 'environ\s*\[\s*[''"](?P<name>[A-Z][A-Z0-9_]*)[''"]'
    - files: ["*.py", "!tests/*", "!test_*.py"]
      read: '(?:environ\.get|getenv|environ\.setdefault)\(\s*[''"](?P<name>[A-Z][A-Z0-9_]*)[''"]'
    - files: ["*.py", "!tests/*", "!test_*.py"]
      read: '\.get\(\s*[''"](?P<name>[A-Z][A-Z0-9_]*)[''"]'
    - files: ["*.env", ".env", ".env.*", "*.env.example", "*/env"]
      read: '^\s*(?:export\s+)?(?P<name>[A-Z][A-Z0-9_]*)='
    - files: ["*compose*.yml", "*compose*.yaml"]
      read: '^\s*-?\s*(?P<name>[A-Z][A-Z0-9_]*)\s*[:=]'
    - files: ["*.yml", "*.yaml", "!tests/*"]
      read: '\$\{(?P<name>[A-Z][A-Z0-9_]*)'
    - files: [".github/workflows/*"]
      read: '\bsecrets\.(?P<name>[A-Z][A-Z0-9_]*)'
"""


def rules(tmp_path: Path, sensitive: str) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "sensitive.yml").write_text('go_paths: [".mandately/*"]\n' + sensitive)
    return policy.load(d)


def change(*files: tuple[str, str]) -> list[dict]:
    """A change's files as the forge gives them: (path, unified diff)."""
    return [{"path": p, "status": "modified", "additions": patch.count("\n+"), "patch": patch} for p, patch in files]


def one(path: str, *lines: str) -> list[dict]:
    return change((path, "@@ -1,1 +1,2 @@\n x = 1\n" + "".join(f"+{line}\n" for line in lines)))


# Each of 2026-11-12's seven, in the shape it had (STK-3214, STK-3249): none reads a secret.
SEVEN = {
    "SEAT_TOKENS": one("src/mandately/core/seats.py",
                       'SETTING = "MANDATELY_SEAT_TOKENS"   # the files of the seats\' keys', "SEAT_TOKENS = ()"),
    "SEAT_KEY": one("src/mandately/core/seats.py", 'SEAT_KEY = "seat"   # a key of the lend row'),
    "PUBKEY": one("scripts/mandately/backup/backup.sh",
                  'PUBKEY="${BACKUP_PUBKEY:-${HERE}/../../../infrastructure/backup/pubkey.asc}"'),
    "FLOW_KEYS": one("src/mandately/adapters/github.py",
                     'FLOW_KEYS = ("workflow", "paths", "inputs", "environment", "after")'),
    "VAR_KEYWORD": one("src/mandately/cli/local.py",
                       "    if k in accepts or any(p.kind is p.VAR_KEYWORD for p in accepts.values())})"),
    "a test's example": one("tests/test_team_grafana.py", '    tokens(SALES_RO_PASSWORD="ro-pw-1")',
                            '    assert local.read_env_file(env)["MANDATELY_GRAFANA_SALES_RO_PASSWORD"] == "ro-pw-1"'),
    "a doc's example": one("docs/install.md", "      password: ${SALES_RO_PASSWORD}",
                           "1. Put the secret in `~/.config/mandately/env`, as `SALES_RO_PASSWORD=` and its value."),
}
# GIT_CONFIG_KEY_ was on main and only moved into a helper (mandately#207): removed in one hunk, added in another.
MOVED = change(("src/mandately/adapters/github.py",
                "@@ -1350,3 +1350,2 @@ def _push(self):\n"
                '-            env.update({"GIT_CONFIG_COUNT": str(n + 1), f"GIT_CONFIG_KEY_{n}": "http.extraheader",\n'
                '-                        f"GIT_CONFIG_VALUE_{n}": header})\n'
                "+            env.update(_access(n, header))\n"
                "@@ -1400,0 +1400,3 @@ def _push(self):\n"
                "+def _access(n, header):\n"
                '+    return {"GIT_CONFIG_COUNT": str(n + 1), f"GIT_CONFIG_KEY_{n}": "http.extraheader",\n'
                '+            f"GIT_CONFIG_VALUE_{n}": header}\n'))


@pytest.mark.parametrize("case", sorted(SEVEN))
def test_with_reads_none_of_the_seven_is_a_credential(tmp_path, case):
    assert gate.added_credentials(SEVEN[case], rules(tmp_path, READS)) == []


def test_a_name_the_change_only_moves_is_not_added_with_or_without_reads(tmp_path):
    for text in (READS, ""):
        assert gate.added_credentials(MOVED, rules(tmp_path / str(len(text)), text)) == []
    moved_and_new = MOVED + one("src/mandately/adapters/github.py", "DEPLOY_TOKEN = None")
    assert gate.added_credentials(moved_and_new, rules(tmp_path / "plain", "")) == ["DEPLOY_TOKEN"]


@pytest.mark.parametrize("path, line, name", [
    ("src/app/billing.py", "key = os.environ['STRIPE_SECRET_KEY']", "STRIPE_SECRET_KEY"),
    ("src/app/seats.py", 'token = os.getenv("SEAT_TOKEN")', "SEAT_TOKEN"),
    ("src/app/api.py", 'token = os.environ.get("API_TOKEN", "")', "API_TOKEN"),
    ("src/mandately/cli/grafana.py", 'pw = values.get("GRAFANA_ADMIN_PASSWORD") or ""', "GRAFANA_ADMIN_PASSWORD"),
    ("deploy/.env.example", "API_TOKEN=", "API_TOKEN"),
    ("deploy/compose.yml", "      DEPLOY_TOKEN: ${DEPLOY_TOKEN:-}", "DEPLOY_TOKEN"),
    ("deploy/compose.yml", "      - SENTRY_AUTH_TOKEN=abc", "SENTRY_AUTH_TOKEN"),
    (".mandately/grafana/datasources/facts.yml", "      password: ${FACTS_RO_PASSWORD}", "FACTS_RO_PASSWORD"),
    (".github/workflows/release.yml", "          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}", "NPM_TOKEN"),
], ids=["environ[]", "getenv", "environ.get", "a tokens file", "an env file", "compose ${}", "compose list",
        "grafana ${}", "actions secret"])
def test_with_reads_a_name_read_from_the_environment_or_a_secret_store_still_is(tmp_path, path, line, name):
    assert gate.added_credentials(one(path, line), rules(tmp_path, READS)) == [name]


def test_without_reads_the_pattern_reads_every_added_line_as_before(tmp_path):
    plain = rules(tmp_path, "")
    assert gate.added_credentials(SEVEN["FLOW_KEYS"], plain) == ["FLOW_KEYS"]
    assert gate.added_credentials(SEVEN["a doc's example"], plain) == ["SALES_RO_PASSWORD"]
    assert plain.key_reads == ()


def test_a_listed_name_counts_wherever_it_appears_reads_or_not(tmp_path):
    pol = rules(tmp_path, READS + "  names: [DSN, SEAT_KEY]\n")
    assert gate.added_credentials(one("src/app/db.py", "DSN = 'postgres://x'"), pol) == ["DSN"]
    assert gate.added_credentials(SEVEN["SEAT_KEY"], pol) == ["SEAT_KEY"]


def test_a_shaped_name_read_where_no_row_holds_its_file_is_not_one(tmp_path):
    pol = rules(tmp_path, READS)
    assert gate.added_credentials(one("tests/test_api.py", "key = os.environ['STRIPE_SECRET_KEY']"), pol) == []
    assert gate.added_credentials(one("scripts/run.sh", 'curl -H "x: ${API_TOKEN}"'), pol) == []
    assert pol.credentials("key = os.environ['STRIPE_SECRET_KEY']") == []     # no path: only `names` count


@pytest.mark.parametrize("text, why", [
    ("keys:\n  reads: environ\n", "`keys.reads` is a list of rows"),
    ("keys:\n  reads:\n    - {files: ['*.py']}\n", "row 1 holds `files` and `read`"),
    ("keys:\n  reads:\n    - {files: [], read: '(?P<name>A)'}\n", "row 1's `files` is a list of path patterns"),
    ("keys:\n  reads:\n    - {files: ['*.py'], read: 'environ'}\n", "row 1's `read` captures the name as (?P<name>"),
    ("keys:\n  reads:\n    - {files: ['*.py'], read: '(?P<name>'}\n", "row 1's `read` is not a regular expression"),
    ("keys:\n  reads:\n    - {files: ['*.py'], read: '(?P<name>A)', why: x}\n", "row 1 holds `files` and `read`"),
])
def test_a_wrong_reads_row_names_its_row(tmp_path, text, why):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, text)
    assert why in str(e.value) and str(e.value).startswith("sensitive.yml: ")


def test_the_private_pack_reads_credentials_as_these_rows_do(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    pol = policy.load(d)
    assert pol.key_reads, "the operating team's pack sets keys.reads"
    for case, files in SEVEN.items():
        assert gate.added_credentials(files, pol) == [], case
    assert gate.added_credentials(MOVED, pol) == []
    assert gate.added_credentials(one("src/app/billing.py", "key = os.environ['STRIPE_SECRET_KEY']"), pol) == [
        "STRIPE_SECRET_KEY"]
    assert gate.added_credentials(one("deploy/.env.example", "API_TOKEN="), pol) == ["API_TOKEN"]
    # the pack's TypeScript and images read secrets too: process.env, import.meta.env, a Dockerfile's ARG and ENV
    for path, line, name in (("admin/src/lib/auth.ts", "const s = process.env.NEXTAUTH_SECRET", "NEXTAUTH_SECRET"),
                             ("web/src/db.tsx", 'const k = process.env["SERVICE_ROLE_KEY"]', "SERVICE_ROLE_KEY"),
                             ("app/lib/api.ts", "const k = import.meta.env.VITE_API_KEY", "VITE_API_KEY"),
                             ("web/Dockerfile", "ARG NEXT_PUBLIC_ANON_KEY", "NEXT_PUBLIC_ANON_KEY")):
        assert gate.added_credentials(one(path, line), pol) == [name], path
    assert gate.added_credentials(one("admin/src/auth.test.ts", "process.env.FAKE_TOKEN = 'x'"), pol) == []
    # B23's tests (STK-3313, test_merge_check.py `B23_TEST`): no credential under tests/, two in the package
    from test_merge_check import B23_TEST
    assert gate.added_credentials(one("tests/test_lander.py", *B23_TEST), pol) == []
    assert gate.added_credentials(one("src/mandately/runner/clones.py", *B23_TEST), pol) == [
        "MANDATELY_ZONE_TOKEN", "GIT_CONFIG_KEY_0"]
