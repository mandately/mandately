"""The secrets lifecycle. Redaction (STK-2620): no secret reaches the ledger. The leak check (STK-2973): a credential in
an agent's transcript or run output is named by its kind and place, never its value. Rotation (STK-2973): a key named
in keys.yml gets one ask when its due day comes. The leak set has the shapes of the five October leaks (a model
provider key, a chat webhook, a Redis password, an observability token, a database URL) and of the usual others.

Every value is made up and assembled at run time from parts, so this file holds nothing a secret scanner would flag.
"""
from __future__ import annotations

import base64
import json
import os
import random
import shutil
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.core import policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import leaks, redact, rotation

AT = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
ALNUM = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
HEX = "0123456789abcdef"


def fake(n: int, alphabet: str = ALNUM, seed: int = 0) -> str:
    rnd = random.Random(seed * 1000 + n)
    s = "".join(rnd.choice(alphabet) for _ in range(n))
    return s if any(c.isdigit() for c in s) else s[:-1] + "7"


GOOGLE_KEY = "AI" + "za" + fake(35, ALNUM + "_-", 1)
CHAT_TOKEN = fake(43, ALNUM + "_-", 2)
REDIS_PW = fake(32, ALNUM, 3)
OTLP = "gl" + "c_" + fake(80, ALNUM + "+/=", 4)
OTLP_BASIC = base64.b64encode(f"123456:{OTLP}".encode()).decode()
DB_PW = fake(24, ALNUM, 5)
EXPO = fake(40, ALNUM + "_-", 6)
OPENROUTER = "sk" + "-or-v1-" + fake(64, HEX, 7)
ANTHROPIC = "sk" + "-ant-api03-" + fake(90, ALNUM + "_-", 8)
BING = fake(32, HEX, 9)
GITHUB = "gh" + "p_" + fake(36, ALNUM, 10)
AWS = "AK" + "IA" + fake(16, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", 11)
SLACK_HOOK = "https://hooks.slack" + ".com/services/T" + fake(8, HEX.upper(), 12) + "/B" + fake(8, HEX.upper(), 13) + \
             "/" + fake(24, ALNUM, 14)
JWT = "ey" + "J" + fake(20, ALNUM, 15) + ".ey" + "J" + fake(30, ALNUM, 16) + "." + fake(43, ALNUM + "_-", 17)
PEM = "-----BEGIN " + "RSA PRIVATE KEY-----\n" + fake(64, ALNUM + "+/", 18) + "\n-----END " + "RSA PRIVATE KEY-----"
OPAQUE = fake(32, ALNUM, 19)

# (what leaked, how it was written, the secret that must not survive)
LEAKS = [
    ("a model provider key in an env line", f"GEMINI_API_KEY={GOOGLE_KEY}", GOOGLE_KEY),
    ("a chat webhook URL", f"https://chat.googleapis.com/v1/spaces/AAAA{fake(7)}/messages?key={GOOGLE_KEY}"
                           f"&token={CHAT_TOKEN}", CHAT_TOKEN),
    ("a Redis password in docker inspect", f'"Cmd": ["redis-server", "--requirepass", "{REDIS_PW}"]', REDIS_PW),
    ("a Redis password in a URL", f"REDIS_URL=redis://:{REDIS_PW}@redis:6379/0", REDIS_PW),
    ("a Redis password in its config", f"requirepass {REDIS_PW}", REDIS_PW),
    ("an OTLP token in an exporter header", f"OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20{OTLP_BASIC}",
     OTLP_BASIC),
    ("an observability token on its own", f"the token is {OTLP}", OTLP),
    ("a database URL", f"ANALYTICS_URL=postgresql://analytics_reader:{DB_PW}@10.0.0.5:5432/analytics", DB_PW),
    ("an app build token", f"EXPO_TOKEN={EXPO}", EXPO),
    ("a model router key", f"OPENROUTER_API_KEY={OPENROUTER}", OPENROUTER),
    ("a model key in prose", f"use {ANTHROPIC} for now", ANTHROPIC),
    ("a webmaster key in a query", f"GET https://ssl.bing.com/webmaster/api.svc/json/GetUrlTrafficInfo?apikey={BING}"
                                   f"&siteUrl=https://example.org 503", BING),
    ("a GitHub token", f"git push https://x-access-token:{GITHUB}@github.com/wx/api", GITHUB),
    ("a GitHub token on its own", f"export GH={GITHUB}", GITHUB),
    ("a cloud access key", f"aws configure set aws_access_key_id {AWS}", AWS),
    ("a Slack webhook", f"posting to {SLACK_HOOK}", SLACK_HOOK),
    ("a bearer token", f"curl -H 'Authorization: Bearer {JWT}' https://api.example.org", JWT),
    ("a private key", f"key:\n{PEM}\nend", PEM),
    ("a YAML password", f"password: {OPAQUE}", OPAQUE),
    ("a JSON secret", f'{{"client_secret": "{OPAQUE}"}}', OPAQUE),
]


@pytest.mark.parametrize("what,written,secret", LEAKS, ids=[w for w, _, _ in LEAKS])
def test_every_leak_is_redacted(what, written, secret):
    clean, kinds = redact.text(written)
    assert secret not in clean and kinds and "[redacted:" in clean
    assert all(k == k.lower() and " " not in k for k in kinds)


KEEP = [
    "Merge 0123456789abcdef0123456789abcdef01234567 into main",
    "issue 26e72b6f-df93-4ac5-8988-0dae460102f7",
    "src/auth/token.py and src/auth/password_reset.py",
    "author: Ann, authored 2026-11-16T09:00:00Z",
    "Fix Basic Authentication on the login page",
    "the token implementation moves to the session",
    "https://github.com/wx/api/pull/7#issuecomment-31",
    "Set MULTICA_TOKEN or sign in with the multica CLI",
    "password: must be set",
    "Reverts wx/api#5",
    "Bearer of good news",
    "ann@wexby.example said go",
    "STK-2620: rotate the Redis password (no value here)",
    "app/api/v1/auth.py:212 and helpers/auth.ts: openEmailSignIn",         # a file and line, not a setting
    'inferenceConfig {"maxTokens": 1024} and max_tokens=4096',             # a number
    "the lane passes `max_tokens=self.limit` like the others",            # a count, not a credential
    "ADMIN_AUTH_REQUIRE_BEARER=false",
    "admin auth: requires a bearer token instead",
    "/api/studio-bundle?batch=..&code=..&view=..",                        # placeholders
]


@pytest.mark.parametrize("written", KEEP)
def test_ordinary_text_is_left_alone(written):
    assert redact.text(written) == (written, [])


def test_an_event_is_redacted_everywhere_before_it_is_recorded():
    e = Event("board", "issue.comment", AT, "WX-7", Actor("ann@wexby.example", "Ann"),
              {"text": f"here is the URL: postgresql://reader:{DB_PW}@db:5432/x", "title": "Analytics access",
               "labels": ["infra"], "nested": [{"note": f"EXPO_TOKEN={EXPO}"}], "token": "anything at all",
               "author": "ann", "number": 7}, id="multica:c-1")
    clean, found = redact.event(e)
    assert DB_PW not in str(clean.data) and EXPO not in str(clean.data) and "anything at all" not in str(clean.data)
    assert [(f.kind, f.where) for f in found] == [("url-password", "data.text"), ("setting", "data.nested[0].note"),
                                                  ("named-secret", "data.token")]
    assert clean.id == e.id and clean.at == e.at and clean.ref == e.ref and clean.kind == e.kind
    assert clean.data["title"] == "Analytics access" and clean.data["author"] == "ann" and clean.data["number"] == 7


def test_a_clean_event_comes_back_untouched():
    e = Event("git", "pr.merged", AT, "wx/api#7", Actor("ann", "ann"),
              {"repo": "wx/api", "sha": "0123456789abcdef0123456789abcdef01234567", "paths": ["src/auth/token.py"],
               "commits": [{"sha": "f" * 40, "authored": "2026-11-16T09:00:00Z"}], "author_type": "person"},
              id="github:wx/api#7:merged")
    assert redact.event(e) == (e, []) and redact.event(e)[0] is e


def test_a_finding_names_the_kind_and_place_never_the_value():
    _, found = redact.data({"text": f"EXPO_TOKEN={EXPO} and {GITHUB}"})
    assert {f.kind for f in found} == {"setting", "github-token"}
    assert all(EXPO not in repr(f) and GITHUB not in repr(f) for f in found)


# Anyone who can comment writes the text, and every event is redacted before it is recorded: a long run of name
# characters must not stall the watch pass, and a secret after it is still found.
FLOODS = [
    ("hyphenated words", "x-" * 16000),
    ("a secret name over and over", "xsecret" * 4600),
    ("dotted words", "a." * 16000),
]


@pytest.mark.parametrize("what,flood", FLOODS, ids=[w for w, _ in FLOODS])
def test_a_long_run_of_name_characters_is_redacted_at_once_and_a_secret_after_it_still_is(what, flood):
    start = time.monotonic()
    clean, kinds = redact.text(f"{flood} password: {OPAQUE} postgresql://reader:{DB_PW}@db:5432/x")
    assert time.monotonic() - start < 1.0
    assert OPAQUE not in clean and DB_PW not in clean and kinds == ["url-password", "setting"]



# --- the leak check (STK-2973) ----------------------------------------------------------------------------------------
BEFORE = ["$ mand watch --once", "09:00 read 3 events, recorded 3 new", *KEEP[:3]]
KINDS = {k for k, *_ in (*redact.SHAPES, *redact.PLACES)} | {"named-secret"}


@pytest.mark.parametrize("what,written,secret", LEAKS, ids=[w for w, _, _ in LEAKS])
def test_every_leak_is_found_in_run_output_by_its_kind_and_place(tmp_path, what, written, secret):
    out = tmp_path / "run.log"
    out.write_text("\n".join([*BEFORE, written, "done"]) + "\n")
    found, read = leaks.scan([tmp_path])
    at = len(BEFORE) + 1 + next(i for i, ln in enumerate(written.split("\n")) if redact.text(ln)[1])
    assert found and {x.line for x in found} == {at}                        # a private key: the line it begins on
    assert {x.kind for x in found} <= KINDS                                 # what redaction finds, nothing else
    assert all(x.where.startswith(f"{out.resolve()}:{at}") for x in found)  # and the field, in a line of JSON
    assert secret not in repr(found) and secret not in json.dumps(read)


@pytest.mark.parametrize("what,written,secret", LEAKS, ids=[w for w, _, _ in LEAKS])
def test_every_leak_is_found_in_a_transcript_whatever_json_escapes(tmp_path, what, written, secret):
    turns = [{"type": "user", "message": {"content": "go on"}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": "I ran it:"},
                                                           {"type": "tool_result", "content": written}]},
              "usage": {"input_tokens": 1200, "output_tokens": 40}}]
    (tmp_path / "session.jsonl").write_text("".join(json.dumps(t) + "\n" for t in turns))
    found, _ = leaks.scan([tmp_path / "*.jsonl"])
    assert found and {(x.line, x.field) for x in found} == {(2, "message.content[1].content")}
    assert secret not in repr(found)


def test_ordinary_output_and_transcripts_give_no_leak(tmp_path):
    (tmp_path / "run.log").write_text("\n".join(KEEP) + "\n")
    (tmp_path / "session.jsonl").write_text("".join(json.dumps({"message": {"content": k}, "usage": {
        "input_tokens": 3, "cache_read_input_tokens": 9}}) + "\n" for k in KEEP))
    found, read = leaks.scan([tmp_path])
    assert found == [] and len(read) == 2


def test_a_second_check_names_only_what_was_added_and_a_replaced_file_is_read_again(tmp_path):
    log = tmp_path / "run.log"
    log.write_text(f"EXPO_TOKEN={EXPO}\nfine\n")
    found, seen = leaks.scan([log])
    assert [(x.kind, x.line) for x in found] == [("setting", 1)]
    assert leaks.scan([log], seen)[0] == []                                  # nothing new
    with log.open("a") as f:
        f.write(f"still fine\nexport GH={GITHUB}\n")
    found, seen = leaks.scan([log], seen)
    assert [(x.kind, x.line) for x in found] == [("github-token", 4)]
    log.write_text(f"{OPENROUTER}\n")                                        # replaced by a shorter file
    assert [(x.kind, x.line) for x in leaks.scan([log], seen)[0]] == [("model-api-key", 1)]


SPLIT = json.dumps({"message": {"content": [{"type": "text", "text": json.dumps({"client_secret": OPAQUE})}]}})


def test_a_credential_split_across_two_scans_is_named_once(tmp_path):
    log = tmp_path / "session.jsonl"
    first = json.dumps({"type": "user", "message": {"content": "go on"}}) + "\n"
    cut = SPLIT.index(OPAQUE) + len(OPAQUE) // 2                            # inside the secret
    log.write_text(first + SPLIT[:cut])                                     # a line still being written
    found, seen = leaks.scan([log])
    assert found == [] and seen[str(log.resolve())] == {"bytes": len(first), "lines": 1, "held": len(first) + cut}
    with log.open("a") as f:
        f.write(SPLIT[cut:] + "\n")
    found, seen = leaks.scan([log], seen)
    assert [x.where for x in found] == [f"{log.resolve()}:2 message.content[0].text"] and found[0].kind == "setting"
    assert seen[str(log.resolve())] == {"bytes": log.stat().st_size, "lines": 2}
    assert leaks.scan([log], seen)[0] == [] and OPAQUE not in repr(found) + json.dumps(seen)


def test_a_last_line_with_no_line_end_is_read_once_the_file_stops_growing(tmp_path):
    log = tmp_path / "run.log"
    log.write_text(f"fine\nexport GH={GITHUB}")                             # a finished run's log, no final newline
    found, seen = leaks.scan([log])
    assert found == [] and seen[str(log.resolve())]["bytes"] == len("fine\n")         # just written: held
    found, seen = leaks.scan([log], seen)                                    # the same size an hour on: read
    assert [(x.kind, x.line) for x in found] == [("github-token", 2)]
    assert seen[str(log.resolve())] == {"bytes": log.stat().st_size, "lines": 1}
    assert leaks.scan([log], seen)[0] == []                                  # and never again
    with log.open("a") as f:
        f.write(f" then {ANTHROPIC}\n")                                       # written on: under its own number
    assert [(x.kind, x.line) for x in leaks.scan([log], seen)[0]] == [("model-api-key", 2)]
    old = tmp_path / "old.log"
    old.write_text(f"export GH={GITHUB}")
    os.utime(old, (old.stat().st_mtime - leaks.QUIET,) * 2)                   # not written for a while: read at once
    found, seen = leaks.scan([old])
    assert [(x.kind, x.line) for x in found] == [("github-token", 1)] and leaks.scan([old], seen)[0] == []


def test_a_file_that_is_not_text_or_not_there_is_passed_over(tmp_path):
    (tmp_path / "core.bin").write_bytes(b"\0\1" + f"EXPO_TOKEN={EXPO}".encode())
    assert leaks.scan([tmp_path, tmp_path / "gone.log"]) == ([], {})


PEOPLE = "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n  ops: [ann]\nagents: [claude]\n"


def team_rules(root: Path, keys: str = "", lifecycle: str = "") -> Path:
    d = root / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    if keys:
        (d / "keys.yml").write_text(keys)
    if lifecycle:
        (d / "lifecycle.yml").write_text(lifecycle)
    return d


def test_mand_leaks_names_each_leak_once_and_never_its_value(tmp_path, capsys):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "run.log").write_text(f"ok\nREDIS_URL=redis://:{REDIS_PW}@redis:6379/0\n")
    team_rules(tmp_path / "repo", f"scan: [{logs}]\n")
    args = ["-C", str(tmp_path / "repo"), "leaks", "--unmerged", "--state", str(tmp_path / "state")]
    assert cli.main(args) == 1
    out = capsys.readouterr().out
    assert f"  url-password in {(logs / 'run.log').resolve()}:2" in out and REDIS_PW not in out
    assert "Found 1 credential in 1 file. Rotate each one, then remove it from the file." in out
    assert cli.main(args) == 0 and "No credential found in what was added to 1 file." in capsys.readouterr().out
    assert cli.main([*args, "--again"]) == 1 and REDIS_PW not in capsys.readouterr().out
    marks = SQLiteLedger(tmp_path / "state" / "ledger.db").marks(leaks.MARK)
    assert list(marks) == [f"{leaks.MARK}{(logs / 'run.log').resolve()}"] and REDIS_PW not in str(marks)


def test_mand_leaks_keeps_its_mark_at_the_start_of_a_line_still_being_written(tmp_path, capsys):
    logs = tmp_path / "logs"
    logs.mkdir()
    cut = SPLIT.index(OPAQUE) + 5
    (logs / "session.jsonl").write_text("{}\n" + SPLIT[:cut])
    team_rules(tmp_path / "repo", f"scan: [{logs}]\n")
    args = ["-C", str(tmp_path / "repo"), "leaks", "--unmerged", "--state", str(tmp_path / "state")]
    assert cli.main(args) == 0
    mark = SQLiteLedger(tmp_path / "state" / "ledger.db").marks(leaks.MARK)
    assert json.loads(next(iter(mark.values())))["bytes"] == len("{}\n")
    with (logs / "session.jsonl").open("a") as f:
        f.write(SPLIT[cut:] + "\n")
    capsys.readouterr()
    assert cli.main(args) == 1 and "Found 1 credential in 1 file." in capsys.readouterr().out
    assert cli.main(args) == 0


def test_mand_leaks_reads_the_paths_it_is_given_and_says_when_there_is_nothing_to_read(tmp_path, capsys):
    team_rules(tmp_path / "repo")
    args = ["-C", str(tmp_path / "repo"), "leaks", "--unmerged", "--state", str(tmp_path / "state")]
    assert cli.main(args) == 0 and "names nothing to read" in capsys.readouterr().out
    (tmp_path / "out.txt").write_text(f"use {ANTHROPIC} for now\n")
    assert cli.main([*args, str(tmp_path / "out.txt")]) == 1
    assert "model-api-key in" in capsys.readouterr().out


# --- rotation (STK-2973) ----------------------------------------------------------------------------------------------
from test_incidents import ANN as MEMBER, Board  # noqa: E402 - the board in memory the spend and incident tests use

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
NOV = datetime(2026, 11, 1, 9, tzinfo=timezone.utc)
KEYS = "keys:\n  OPENROUTER_API_KEY: {rotated: 2026-08-14, every: 90}\n  DEPLOY_KEY: {due: 2027-01-31}\n"


def keyed(tmp_path: Path, keys: str = KEYS, people: str = "") -> tuple[policy.PolicySet, rotation.Keys]:
    d = team_rules(tmp_path / "repo", keys)
    (d / "people.yml").write_text(people or f"owner: [{MEMBER}]\nroles:\n  ops: [{MEMBER}]\nagents: [claude]\n")
    pol = policy.load(d)
    return pol, rotation.load(d, pol)


def passes(pol, keys, led, board, *days: int) -> None:
    for n, d in enumerate(days):
        board.clock = NOV + timedelta(days=d - 1)
        watch.run_once(pol, led, board, start=NOV - timedelta(days=1) if not led.cursor("watch:board") else None,
                       now=board.clock, keys=keys)


def rotation_asks(board: Board) -> list[tuple[str, str]]:
    return [(r, t) for r, t, _ in board.posted if t.startswith("ASK")]


def test_keys_yml_names_keys_and_their_due_days():
    keys = rotation.parse(KEYS + "scan: [~/.claude/projects, /var/log/agents]\n")
    assert [(k.name, k.due, k.every) for k in keys.keys] == [("OPENROUTER_API_KEY", date(2026, 11, 12), 90),
                                                             ("DEPLOY_KEY", date(2027, 1, 31), None)]
    assert keys.scan == ("~/.claude/projects", "/var/log/agents") and len(keys.version) == 8
    assert rotation.parse("") == rotation.Keys(version=rotation.parse("").version)


@pytest.mark.parametrize("text,named", [
    (f"keys:\n  OPENROUTER_API_KEY: {OPENROUTER}\n", "keys.OPENROUTER_API_KEY takes `rotated` and `every`, or `due`"),
    (f"keys:\n  {GITHUB}: {{due: 2027-01-31}}\n", "a key's name is a setting's name"),
    (f"keys:\n  DB: {{due: 2027-01-31, password: {OPAQUE}}}\n", "keys.DB.password is not a setting"),
    (f"keys:\n  DB: {{due: 2027-01-31}}\nscan: [postgresql://u:{DB_PW}@db/x]\n", "scan[0] holds a credential"),
    (f"{EXPO}: 1\n", "keys.yml: at the top it takes `keys` and `scan`, and nothing else"),
    ("keys:\n  DB: {rotated: 2026-11-01}\n", "keys.DB needs `rotated` and `every`, or `due`"),
    ("keys:\n  DB: {due: 2027-01-31, every: 30}\n", "keys.DB takes `due`, or `rotated` and `every`, not both"),
    ("keys:\n  DB: {rotated: 2026-11-01, every: 0}\n", "keys.DB.every is a whole number of days above 0"),
    ("keys:\n  DB: {due: soon}\n", "keys.DB.due is a day"),
    ("keys: [DB]\n", "`keys` maps each key's name"),
])
def test_a_mistake_in_keys_yml_names_the_key_and_never_repeats_a_value(text, named):
    with pytest.raises(policy.PolicyError) as e:
        rotation.parse(text)
    assert named in str(e.value)
    assert not any(s in str(e.value) for s in (OPENROUTER, GITHUB, OPAQUE, DB_PW, EXPO))


def test_the_rotation_states_come_from_lifecycle_yml_and_a_mistake_names_the_key(tmp_path):
    pol, keys = keyed(tmp_path)
    assert keys.owner == "owner" and set(keys.states) == {"current", "due", "retired"}
    life = (PACK / "lifecycle.yml").read_text()
    d = team_rules(tmp_path / "ops", KEYS, life.replace("    due: {owner: owner, category: unstarted}", "    due: {owner: ops}"))
    assert rotation.load(d, policy.load(d)).owner == "ops"
    d = team_rules(tmp_path / "bad", KEYS, life.replace("    due: {owner: owner, category: unstarted}", "    due: {owner: legal}"))
    with pytest.raises(policy.PolicyError, match="rotation.states.due.owner `legal` is neither"):
        rotation.load(d, policy.load(d))
    d = team_rules(tmp_path / "old", KEYS, life.split("\n# The states one of your keys")[0])    # from before the block
    assert rotation.load(d, policy.load(d)).states == keys.states


def test_a_due_key_raises_one_ask_and_rotating_it_closes_the_ask(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger()
    passes(pol, keys, led, board, 10, 11)
    row = led.get("rotation:OPENROUTER_API_KEY")
    assert (row.kind, row.state, row.data["due"], row.owner) == ("rotation", "current", "2026-11-12", "owner")
    assert board.filed == [] and led.get("rotation:DEPLOY_KEY").state == "current"
    passes(pol, keys, led, board, 12, 13, 14)                      # due from the 12th: asked once, on its own issue
    row = led.get("rotation:OPENROUTER_API_KEY")
    [filed] = board.filed
    assert row.state == "due" and filed["title"] == "Rotate OPENROUTER_API_KEY: due on 12 November 2026"
    [(issue, ask)] = rotation_asks(board)
    assert issue == filed["key"] and ask.startswith(
        "ASK (go): The key OPENROUTER_API_KEY is due to be rotated. Its due day is 12 November 2026.\n"
        "Your rules rotate it every 90 days, and it was last rotated on 14 August 2026 "
        "(keys.yml: keys.OPENROUTER_API_KEY@")
    assert "Reply: rotate it, then change `keys.OPENROUTER_API_KEY` in keys.yml by pull request or `go`." in ask
    assert led.get(row.data["ask"]["row"]).state == "open"
    again = rotation.load(team_rules(tmp_path / "after", KEYS.replace("2026-08-14", "2026-11-14")), pol)
    passes(pol, again, led, board, 15)                             # rotated and merged: back to current
    row = led.get("rotation:OPENROUTER_API_KEY")
    asked = led.get(row.data["ask"]["row"])
    assert (row.state, row.data["due"]) == ("current", "2027-02-12") and (asked.state, asked.outcome) == ("moved",
                                                                                                         "moved")
    assert len(rotation_asks(board)) == 1 and len(board.filed) == 1
    assert [t.to_state for t in led.transitions("rotation:OPENROUTER_API_KEY")] == ["current", "due", "current"]


def test_a_go_closes_the_ask_and_nobody_is_asked_again_for_that_due_day(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger()
    passes(pol, keys, led, board, 13)
    [(issue, _)] = rotation_asks(board)
    board.held.append(Event("board", "issue.comment", NOV + timedelta(days=13, hours=1), issue,
                            Actor(MEMBER, "Ann", "person"), {"text": "go"}, id="c-go"))
    passes(pol, keys, led, board, 15, 16)
    asked = led.get(led.get("rotation:OPENROUTER_API_KEY").data["ask"]["row"])
    assert (asked.state, asked.data["word"]) == ("answered", "go") and len(rotation_asks(board)) == 1


def test_a_restart_asks_nothing_twice(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger(tmp_path / "ledger.db")
    passes(pol, keys, led, board, 13)
    led.db.close()
    led = SQLiteLedger(tmp_path / "ledger.db")
    passes(pol, rotation.load(tmp_path / "repo" / ".mandately", pol), led, board, 13, 14)
    assert len(rotation_asks(board)) == 1 and len(board.filed) == 1


def test_the_ask_goes_to_the_role_the_due_state_names(tmp_path):
    life = (PACK / "lifecycle.yml").read_text().replace("    due: {owner: owner, category: unstarted}", "    due: {owner: ops}")
    d = team_rules(tmp_path / "ops", KEYS, life)
    (d / "people.yml").write_text(f"owner: [{MEMBER}]\nroles:\n  ops: [{MEMBER}]\nagents: [claude]\n")
    pol = policy.load(d)
    board, led = Board(), SQLiteLedger()
    passes(pol, rotation.load(d, pol), led, board, 13)
    [(_, ask)] = rotation_asks(board)
    row = led.get(led.get("rotation:OPENROUTER_API_KEY").data["ask"]["row"])
    assert ask.startswith("ASK (go): ") and row.data["needs"] == "ops" and row.data["who"] == [MEMBER]


def test_with_writes_off_the_rows_are_recorded_and_nothing_is_posted(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(writes=False), SQLiteLedger()
    passes(pol, keys, led, board, 13)
    assert led.get("rotation:OPENROUTER_API_KEY").state == "due" and board.filed == board.posted == []


def test_a_key_gone_from_keys_yml_retires_and_its_ask_closes(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger()
    passes(pol, keys, led, board, 13)
    passes(pol, rotation.load(team_rules(tmp_path / "less", KEYS.split("\n  DEPLOY")[0].replace(
        "OPENROUTER_API_KEY", "OTHER_KEY") + "\n"), pol), led, board, 14)
    row = led.get("rotation:OPENROUTER_API_KEY")
    assert (row.state, row.outcome) == ("retired", "retired") and row.closed is not None
    assert led.get(row.data["ask"]["row"]).state == "moved" and led.get("rotation:DEPLOY_KEY").state == "retired"
    passes(pol, keys, led, board, 15)                               # named again: it opens again
    assert led.get("rotation:OPENROUTER_API_KEY").closed is None
    assert [t.to_state for t in led.transitions("rotation:OPENROUTER_API_KEY")] == ["due", "retired", "due"]
    assert len([a for _, a in rotation_asks(board) if "key OPENROUTER_API_KEY" in a]) == 1   # its due day was asked


def test_no_value_is_stored_anywhere_on_the_ledger(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger(tmp_path / "ledger.db")
    passes(pol, keys, led, board, 13)
    dump = "\n".join(led.db.iterdump())
    assert "OPENROUTER_API_KEY" in dump and not any(s in dump for s in (OPENROUTER, GITHUB, OPAQUE))


def test_a_pass_that_read_no_keys_yml_leaves_the_keys_as_they_are(tmp_path):
    pol, keys = keyed(tmp_path)
    board, led = Board(), SQLiteLedger()
    passes(pol, keys, led, board, 13)
    board.clock = NOV + timedelta(days=14)
    watch.run_once(pol, led, board, now=board.clock)                 # a caller with no keys
    assert led.get("rotation:OPENROUTER_API_KEY").state == "due" and len(rotation_asks(board)) == 1


def test_a_mistake_in_keys_yml_stops_the_command_with_its_key(tmp_path, capsys):
    team_rules(tmp_path / "repo", "keys:\n  DB: {due: soon}\n")
    assert cli.main(["-C", str(tmp_path / "repo"), "leaks", "--unmerged", "--state", str(tmp_path / "state")]) == 1
    assert "Your rules have a mistake in keys.yml: keys.DB.due is a day" in capsys.readouterr().err


def test_the_keys_page_explains_every_setting_and_the_rotation_states():
    docs = Path(__file__).resolve().parents[1] / "docs"
    life = (docs / "reference" / "rules" / "lifecycle.md").read_text()                     # under Reference, STK-4809
    settings = (docs / "agents-and-automation" / "zones-and-keys.md").read_text()     # beside zones.yml's
    leaks = (docs / "workspace-management" / "key-rotation-and-leaks.md").read_text()     # STK-4808
    assert all(f"`{k}`" in settings for k in ("keys", "scan", *rotation.SETTINGS))
    assert "`--again`" in leaks and "\nmand leaks\n" in leaks
    assert all(f"`{s}`" in life for s in (*rotation.STATES, "rotation"))
