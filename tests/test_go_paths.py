"""Go paths per repository (STK-3004): sensitive.yml writes a path as `<repo>:<glob>`, which holds in that repository
only, or as a bare glob, which holds in every one; with no repository known, every pattern holds. The operating team's pack's
paths are the control plane's gate/sensitive-paths.txt, repository by repository."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from conftest import private_pack
from mandately.core import brief, engine, gate, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
BOT = Actor("claude", "Claude", "agent")


def rules(tmp_path: Path, sensitive: str) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    (d / "sensitive.yml").write_text(sensitive)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path, 'go_paths: [".mandately/*", "api:alembic/*"]\ngenerated: ["web:dist/*"]\n')


def test_a_repository_pattern_holds_in_its_repository_and_a_bare_one_in_every_one(pol):
    assert pol.sensitive(["alembic/env.py", "src/a.py"], "api") == ["alembic/env.py"]
    assert pol.sensitive(["alembic/env.py"], "web") == []
    assert pol.sensitive(["alembic/env.py"], "wexby-labs/api") == ["alembic/env.py"]    # owner/name, as consent
    assert pol.sensitive([".mandately/classes.yml"], "api") == pol.sensitive([".mandately/classes.yml"], "web") \
        == [".mandately/classes.yml"]
    assert pol.generated_paths(["dist/app.js"], "web") == ["dist/app.js"] and not pol.generated_paths(["dist/a"], "api")


def test_with_no_repository_known_every_pattern_holds(pol):
    assert pol.sensitive(["alembic/env.py"]) == pol.sensitive(["alembic/env.py"], "") == ["alembic/env.py"]
    assert pol.generated_paths(["dist/app.js"]) == ["dist/app.js"]


def test_an_owner_and_name_pattern_holds_in_that_repository_only(tmp_path):
    p = rules(tmp_path, 'go_paths: ["wexby-labs/api:alembic/*"]\n')
    assert p.sensitive(["alembic/1.py"], "wexby-labs/api") == ["alembic/1.py"] and p.sensitive(["alembic/1.py"], "api")
    assert p.sensitive(["alembic/1.py"], "other/api") == []


@pytest.mark.parametrize("entry", ["a b:alembic/*", "api:", ":alembic/*", "api:alembic:x"])
def test_a_colon_in_another_shape_names_the_file_and_the_entry(tmp_path, entry):
    with pytest.raises(policy.PolicyError, match=re.escape(f'sensitive.yml: `go_paths` entry "{entry}"')):
        rules(tmp_path, yaml.safe_dump({"go_paths": [entry]}))
    with pytest.raises(policy.PolicyError, match="sensitive.yml: `generated` entry"):
        rules(tmp_path / "g", yaml.safe_dump({"generated": [entry]}))


def ev(kind: str, ref: str, minutes: int = 0, **data) -> Event:
    return Event("git", kind, T0.replace(minute=minutes), ref, BOT, data)


def test_the_engine_holds_a_merge_in_api_and_not_one_in_web(pol):
    led = SQLiteLedger()
    for repo in ("api", "web"):
        engine.apply(ev("pr.opened", f"{repo}#3", repo=repo, number=3, paths=["alembic/env.py"]), pol, led)
    api = engine.apply(ev("pr.merged", "api#3", 5, paths=["alembic/env.py"]), pol, led)     # the repo its row learned
    web = engine.apply(ev("pr.merged", "web#3", 5, paths=["alembic/env.py"]), pol, led)
    assert api.rule.startswith("sensitive.go_paths@") and "alembic/env.py" in api.reason
    assert web.rule.startswith("classes.C.merge@")
    push = engine.decide(ev("push.main", "web@abc", repo="web", paths=["alembic/env.py"]), pol, led)
    assert not push.rule.startswith("sensitive.go_paths@")


def test_the_merge_check_reads_the_repository_from_the_change(pol):
    led = SQLiteLedger()
    api = gate.merge_check("api#3", ["alembic/env.py"], pol, led)
    web = gate.merge_check("web#3", ["alembic/env.py"], pol, led)
    assert "always need the owner's go: alembic/env.py" in api.summary
    assert "owner's go" not in web.summary
    built = gate.merge_check("web#4", ["dist/app.js"], pol, led)
    assert "dist/app.js (generated output)" in built.summary
    assert "generated output" not in gate.merge_check("api#4", ["dist/app.js"], pol, led).summary


def test_the_brief_names_a_repositorys_path_in_a_sentence(pol):
    row = Row("board:WX-1", "request", pol.start_state, T0, T0, data={"title": "Search"})
    text = brief.brief_text("WX-1", "WX", row, pol, SQLiteLedger())
    assert "These paths always need the owner's go: .mandately/*, alembic/* in api." in text
