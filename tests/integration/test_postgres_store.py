"""`mand` with MANDATELY_LEDGER_URL on a real Postgres (cli/local.py `open_ledger`, STK-2958): a team's SQLite ledger
is copied in by the first watch, unchanged and kept, and the watch, report, headline, health and ledger verbs then
work on Postgres. Runs on the rehearsal stack, see README.md here; test_ledger_store.py tests the same choice without
a database."""
from __future__ import annotations

import json

from mandately import cli
from mandately.adapters.postgres import PostgresLedger
from mandately.cli import local
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import chain
from test_cli import fake_sources, merge_init, repo, write_answers  # noqa: F401 - fixtures


def run(capsys, repo, *args: str) -> tuple[int, str, str]:
    rc = cli.main(["-C", str(repo), *args])
    out, err = capsys.readouterr()
    return rc, out, err


def test_the_first_watch_moves_a_sqlite_ledger_into_postgres_and_every_verb_reads_it(  # noqa: F811
        repo, fake_sources, monkeypatch, capsys, postgres_dsn):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    state = local.state_dir(repo)
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    src = SQLiteLedger(state / "ledger.db")
    before, rows = list(src.chain()), list(src.rows())
    _, want, _ = run(capsys, repo, "report", "--since", "2026-10-12", "--until", "2026-10-13", "--json")

    dsn = postgres_dsn()
    monkeypatch.setenv("MANDATELY_LEDGER_URL", dsn)
    rc, out, err = run(capsys, repo, "watch", "--once")
    assert rc == 0, err
    assert f"Copied the ledger in {state / 'ledger.db'} into the Postgres ledger at" in out
    assert f"{len(rows)} rows, {len(before)} transitions" in out and "recorded 0 new" in out
    pg = PostgresLedger(dsn)
    assert list(pg.chain()) == before and list(pg.rows()) == rows and chain.verify(pg.chain()) == []
    assert list(SQLiteLedger(state / "ledger.db").chain()) == before            # the file is kept as it was
    pg.close()

    rc, got, err = run(capsys, repo, "report", "--since", "2026-10-12", "--until", "2026-10-13", "--json")
    assert rc == 0 and json.loads(got) == json.loads(want), err
    for verb in (["headline", "--since", "2026-10-12", "--until", "2026-10-13"], ["health"], ["ledger"]):
        rc, out, err = run(capsys, repo, *verb)
        assert rc == 0, err
    rc, out, _ = run(capsys, repo, "watch", "--once")
    assert rc == 0 and "Copied" not in out
