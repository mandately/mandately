"""The merge check with the Reviewer (STK-2684): a class that merges on `review` passes a change once the Reviewer's
review passed it at its head commit, with no person's word. The watch asks the Reviewer once per head commit; a push
needs a new review; `changes` keeps it waiting; a review from anyone but the Reviewer counts for nothing; a person's go
still passes it; the owner's paths still wait for the owner; with no role that may review it stays pending. End to end
through `engine.apply` and `watch.run_once`, with a stand-in board and the GitHub connection on recorded-shape
responses (test_merge_check.py's): no test touches the network."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeBoard, OWN, own_people, own_roles, private_pack
from mandately.adapters.base import WritesOff
from mandately.core import engine, gate, policy, review, roles, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0, board as multica_board, entry, multica_routes
from test_mcp import call, posts, server, text as said, timeline
from test_merge_check import A, B, C, REF, connect

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
ANN = Actor("ann", "Ann", "person")
REVIEWER = Actor("multica-agent:a-rev", "Reviewer", "agent")
CLAUDE = Actor("multica-agent:a-claude", "claude", "agent")
REVIEWER_FILE = "---\nname: Reviewer\nrole: Reviews each change before it merges.\n---\nReview what you are asked.\n"


def rules(tmp_path: Path, reviewer_file: bool = True, classes: str | None = None) -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)               # the pack's register comes along in roles/
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [Reviewer, multica-agent:a-claude]\naliases:\n  multica-agent:a-rev: Reviewer\n")
    text = (d / "classes.yml").read_text()
    (d / "classes.yml").write_text(classes or text.replace("D: {name: internal and reversible, start: alone, merge: "
                                                           "alone,", "D: {name: internal and reversible, start: alone, "
                                                                     "merge: review,"))
    if reviewer_file:
        (d / "agents").mkdir()
        (d / "agents" / "reviewer.md").write_text(REVIEWER_FILE)
    return d


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return policy.load(rules(tmp_path))


class Board(FakeBoard):
    """WX-21, class D, its consent `scope: wx/api:src/*` and `infra/*`; `say` adds a comment, by Ann unless named."""
    capabilities = frozenset({"runs"})
    writes = True

    def __init__(self) -> None:
        self.said = [Event("board", "issue.created", T0, "WX-21", ANN,
                           {"status": "todo", "title": "Search", "labels": ["impact-d"],
                            "consent_block": "scope: wx/api:src/\\*\nscope: wx/api:infra/\\*\nkeys: none"},
                           id="b:created")]
        self.woken: list[tuple[str, str, str]] = []
        self.on_board = [ANN, REVIEWER, CLAUDE]

    def say(self, minutes: float, text: str, by: Actor = ANN, edited: bool = False) -> None:
        self.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-21", by,
                               {"text": text, **({"edited": True} if edited else {})}, id=f"b:{minutes}"))

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at < until]

    def people(self):
        return list(self.on_board)

    def comment(self, ref, text, mention=()):
        return "c-1"

    def wake(self, ref, agent, text):
        if not self.writes:
            raise WritesOff("fake", "board")
        self.woken.append((ref, agent, text))
        return "c-2"


def run(pol, led, board, repo, forge, minutes: float) -> watch.PassResult:
    repo.now = T0 + timedelta(minutes=minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now)


def merged(pol, led, minutes: float):
    """The pull request's merge, recorded as the forge would report it: its verdict and whether the team agreed."""
    return engine.apply(Event("git", "pr.merged", T0 + timedelta(minutes=minutes), REF, Actor("dev", "dev", "person"),
                              {"repo": "wx/api", "number": 21, "issue": "WX-21", "paths": ["src/search.py"],
                               "merged_by": "dev"}, id=f"m:{minutes}"), pol, led)


def test_a_d_change_merges_after_the_reviewers_pass_at_its_head_without_a_person(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()

    r = run(pol, led, board, repo, forge, 10)                   # head A waits for the Reviewer, never for a person
    assert repo.statuses() == [(A, "pending", "Waits for a review from Reviewer at aaaaaaa.")]
    assert r.reviews == 1 and [(ref, who) for ref, who, _ in board.woken] == [("WX-21", "multica-agent:a-rev")]
    request = board.woken[0][2]
    assert f"Review {REF} at `{A}`" in request and "`review` tool" in request
    assert run(pol, led, board, repo, forge, 11).reviews == 0 and len(board.woken) == 1     # one request per head

    board.say(12, review.text(review.PASS, A, ["Reads well."]), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1] == (A, "success", f"Reviewer passed it at aaaaaaa. (classes.D.merge@{pol.version[:8]})")
    t = merged(pol, led, 16)                                    # merged with no person's word anywhere
    assert (t.verdict, t.agrees) == ("proceed", True) and t.rule.startswith("classes.D.merge@")
    assert not [x for x in led.transitions("board:WX-21") if x.actor_type == "person" and x.rule.startswith("command.")]


def test_stk_5702_a_trial_of_an_outside_pull_request_stays_pending_after_the_reviewers_pass_at_every_head(pol):
    """STK-5702: the issue's `public_pr` mark names the outside pull request it tries against main, so its merge check
    reads pending "Trial" (lifecycle.yml `waits.merge`), the Reviewer's pass at its head included, at every head."""
    board, led = Board(), SQLiteLedger()
    e = board.said[0]
    board.said[0] = Event(e.source, e.kind, e.at, e.ref, e.actor,
                          {**e.data, "metadata": {"public_pr": "wx/public#12"}}, id=e.id)
    repo, forge = connect()
    trial = ("WX-21 tries wx/public#12 against main, so it stays a draft. The import brings it in once wx/public#12 "
             "merges.")
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", trial)]
    board.say(12, review.text(review.PASS, A, ["Reads well."]), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1] == (A, "pending", trial)
    repo.push(B)
    board.say(17, review.text(review.PASS, B, []), REVIEWER)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1] == (B, "pending", trial)
    assert led.get(f"git:{REF}").data["judged"]["why"] == "trial"


def test_a_push_after_the_pass_waits_again_with_a_new_request(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success")

    repo.push(B)                                                # the pass was for older code
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1] == (B, "pending", "Waits for a review from Reviewer at bbbbbbb.")
    assert [w[2].split("`")[1] for w in board.woken] == [A, B]  # a new request, for the new head
    assert merged(pol, led, 21).verdict == "ask"


def test_a_pass_at_an_older_commit_or_from_anyone_but_the_reviewer_counts_for_nothing(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(B)
    run(pol, led, board, repo, forge, 10)
    board.say(11, review.text(review.PASS, A, []), REVIEWER)                   # an older commit
    board.say(12, review.text(review.PASS, B, []), ANN)                        # a person
    board.say(13, review.text(review.PASS, B, []), CLAUDE)                     # another agent, the builder
    board.say(14, review.text(review.PASS, B, []), Actor("multica-agent:a-x", "Reviewer", "agent"))  # not in people.yml
    board.say(15, review.text(review.PASS, B, []), REVIEWER, edited=True)      # changed after it was posted
    board.say(16, review.text(review.PASS, B, []), Actor(CLAUDE.id, "Reviewer", "agent"))  # a listed agent renamed
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1] == (B, "pending", "Waits for a review from Reviewer at bbbbbbb.")
    got = {t.at.minute: (t.verdict, t.rule) for t in led.transitions("board:WX-21") if t.rule.startswith("reviewer.")}
    assert got == {11: ("proceed", "reviewer.pass"), 12: ("refuse", "reviewer.pass"),
                   13: ("refuse", "reviewer.pass"), 14: ("refuse", "reviewer.pass"),
                   15: ("refuse", "reviewer.pass"), 16: ("refuse", "reviewer.pass")}
    assert [r["sha"] for r in led.get("board:WX-21").data["reviews"]] == [A]   # only the Reviewer's is kept


def test_changes_at_the_head_keep_it_waiting_until_a_later_pass(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.CHANGES, A, ["The search ignores case."]), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1] == (A, "pending", "Reviewer asked for changes at aaaaaaa. It waits for a new commit and "
                                                 "a new review.")
    assert len(board.woken) == 1                                # asked once, answered: nobody is asked again
    board.say(16, review.text(review.PASS, A, []), REVIEWER)     # the latest review at the head decides
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_a_persons_go_passes_it_and_the_go_names_them(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    assert "A go from ann or bea passes it too." in gate.merge_check(REF, ["src/search.py"], pol, led, "WX-21",
                                                                     sha=A).summary
    board.say(12, "go")
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success") and "ann gave the go" in repo.statuses()[-1][2]


def test_an_owners_path_still_waits_for_the_owners_go_after_a_pass(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "infra/main.tf"])
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "pending") and "owner" in repo.statuses()[-1][2]
    assert board.woken == []                                    # it waits for the owner, so nobody is asked to review


@pytest.mark.parametrize("change, line", [
    ("no agent file",
     "Waits for a review. Reviewer and Conductor may review, but no file in .mandately/agents/ defines it."),
    ("role retired", "Waits for a review. No role in your register may review.")])
def test_with_no_role_that_can_review_it_stays_pending_and_a_go_still_passes_it(tmp_path, change, line):
    d = rules(tmp_path, reviewer_file=change != "no agent file")
    if change == "role retired":
        (d / "roles").mkdir(exist_ok=True)
        for name in ("Reviewer", "Conductor"):                  # the pack's two roles that may review
            (d / "roles" / f"{name.lower()}.md").write_text(f"---\nname: {name}\nretired: true\n---\n")
    pol = policy.load(d)
    assert pol.reviewers == () and pol.no_reviewer
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", line)] and board.woken == []
    board.say(12, "go")
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_a_team_role_names_its_own_reviewer_by_its_file(tmp_path):
    d = rules(tmp_path)
    (d / "roles").mkdir(exist_ok=True)
    (d / "roles" / "reviewer.md").write_text("---\nname: Reviewer\ndoes: Reviews each change.\nmay: [review]\n"
                                             "identity: {agent: Critic}\n---\nReads each change.\n")
    (d / "agents" / "critic.md").write_text(REVIEWER_FILE.replace("Reviewer", "Critic"))
    assert policy.load(d).no_reviewer == "Critic may review, but people.yml does not list it under agents."
    people = (d / "people.yml").read_text()
    (d / "people.yml").write_text(people.replace("agents: [Reviewer,", "agents: [critic, Reviewer,"))  # any case
    assert policy.load(d).reviewers == ("Critic",)


def test_an_agent_people_yml_does_not_list_is_no_reviewer_for_the_check_the_tool_or_the_request(tmp_path):
    """The policy, the engine, the tool and the watch give one answer: the Reviewer is listed under `agents`."""
    d = rules(tmp_path)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: []\n")
    pol = policy.load(d)
    line = "Reviewer may review, but people.yml does not list it under agents."
    assert pol.reviewers == () and pol.no_reviewer == line
    assert not review.by_reviewer(Actor("multica-agent:r1", "Reviewer", "agent"), pol)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    r = run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", f"Waits for a review. {line}")]
    assert board.woken == [] and r.unchecked == []                  # nobody to ask, so no request at all


@pytest.mark.parametrize("people", [
    "agents: [Reviewer]\naliases:\n  multica-agent:a-rev: Reviewer\n",       # its name, its board id an alias of it
    "agents: [multica-agent:a-rev]\naliases:\n  Reviewer: multica-agent:a-rev\n"])  # its board id, its name an alias
def test_people_yml_lists_the_reviewer_by_name_or_alias_and_only_that_id_counts(tmp_path, people):
    d = rules(tmp_path)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  go: [ann]\n" + people)
    pol = policy.load(d)
    assert pol.reviewers == ("Reviewer",) and pol.no_reviewer == ""
    assert review.by_reviewer(REVIEWER, pol)
    assert not review.by_reviewer(Actor("multica-agent:r1", "Reviewer", "agent"), pol)   # a name is no right


def test_the_request_waits_while_the_board_writes_are_off_and_goes_once_they_are_on(pol):
    board, led = Board(), SQLiteLedger()
    board.writes = False
    repo, forge = connect()
    assert run(pol, led, board, repo, forge, 10).reviews == 0 and board.woken == []
    assert repo.statuses() == [(A, "pending", "Waits for a review from Reviewer at aaaaaaa.")]
    board.writes = True
    assert run(pol, led, board, repo, forge, 11).reviews == 1


def test_a_reviewer_the_board_does_not_have_is_named_and_asked_again_later(pol):
    board, led = Board(), SQLiteLedger()
    board.on_board = [ANN, CLAUDE]
    repo, forge = connect()
    r = run(pol, led, board, repo, forge, 10)
    assert r.reviews == 0 and r.unchecked == [f"{REF}: the review request: Reviewer is not an agent on the board that "
                                              "people.yml lists under agents"]
    board.on_board = [ANN, REVIEWER, CLAUDE]
    assert run(pol, led, board, repo, forge, 11).reviews == 1
    repo.open = False                                           # merged or closed: its mark goes
    run(pol, led, board, repo, forge, 12)
    assert led.marks("review:") == {}


@pytest.mark.parametrize("classes, needle", [
    ("default: D\nclasses:\n  D: {start: review, merge: review}\n", "classes.D.start: `review` is for `merge` only"),
    ("default: D\nclasses:\n  D: {start: alone, merge: approve}\n", "is neither `alone`, `review` nor a role")])
def test_review_is_a_merge_value_only(tmp_path, classes, needle):
    with pytest.raises(policy.PolicyError) as e:
        policy.load(rules(tmp_path, classes=classes))
    assert e.value.args[0].startswith("classes.yml: ") and needle in e.value.args[0]


def test_a_persons_role_named_review_is_refused_beside_merge_review(tmp_path):
    d = rules(tmp_path)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  review: [bea]\n")
    with pytest.raises(policy.PolicyError, match="people.yml: roles.review"):
        policy.load(d)


def test_the_default_pack_merges_alone_and_the_private_pack_merges_on_its_conductors_review(tmp_path):
    shutil.copytree(PACKS / "default", tmp_path / "default")
    default = policy.load(tmp_path / "default")
    assert {k: c.merge for k, c in default.classes.items()} == {"A": "go", "B": "go", "C": "go", "D": "alone",
                                                                "E": "alone"}
    assert default.reviewers == () and "agents/" in default.no_reviewer     # the pack ships roles, a team its agents
    assert default.review_rounds == 2                                       # unset: the control plane's two rounds
    shutil.copytree(private_pack(), tmp_path / OWN)
    own = policy.load(tmp_path / OWN)
    # one review, the Conductor's (STK-3030): every class merges on it, and the third round of changes asks a person
    assert {c.merge for c in own.classes.values()} == {"review"} and own.review_rounds == 2
    assert {r.name for r in own_roles() if "review" in r.may} == {"Reviewer", "Conductor", "Steward Fable"}


def test_the_review_line_reads_back_however_it_was_copied():
    assert review.parse(f"Review passed at `{A}`.\n\n- fine") == review.Review("pass", A)
    assert review.parse(f"**review asks for changes at {A.upper()}**") == review.Review("changes", A)
    assert review.parse(f"Review passed at `{A[:7]}`.") is None                 # a prefix never names a commit
    assert review.parse(f"I think the review passed at {A}.") is None
    assert review.at(A, A.upper()) and not review.at(A, B)


def test_a_prefix_of_the_head_does_not_count():
    head = "abc1234" + "f" * 33
    assert not review.at("abc1234", head) and not review.at(head[:39], head) and review.at(head, head)
    assert review.parse("Review passed at `abc1234`.") is None


# --- the review tool ------------------------------------------------------------------------------------------------
@pytest.fixture
def claude_reviews(tmp_path: Path) -> policy.PolicySet:
    """test_mcp's policy, with claude (the run's agent on WX-7) as the Reviewer."""
    d = rules(tmp_path / "claude")
    (d / "people.yml").write_text("owner: [ann@wexby.example]\nroles:\n  release: [ann@wexby.example]\n"
                                  "  go: [ann@wexby.example]\n  ship: [ann@wexby.example]\n"
                                  "agents: [claude, mandately@wexby.example]\n"
                                  "aliases:\n  multica-agent:a-claude: claude\n")
    (d / "agents" / "reviewer.md").write_text(REVIEWER_FILE.replace("Reviewer", "claude"))
    (d / "roles").mkdir(exist_ok=True)
    (d / "roles" / "reviewer.md").write_text("---\nname: Reviewer\ndoes: Reviews each change.\nmay: [review]\n"
                                             "identity: {agent: claude}\n---\nReads each change.\n")
    return policy.load(d)


def test_the_reviewers_run_posts_its_review_in_the_shape_the_engine_reads(claude_reviews):
    s, fake = server(claude_reviews)
    out = call(s, "review", {"issue": "WX-7", "sha": A.upper(), "verdict": "changes", "findings": ["Add a test."]})
    assert not out.get("isError") and said(out).startswith("Your review is on WX-7. It asks for changes at aaaaaaa.")
    body = posts(fake, "/api/issues/WX-7/comments")[-1]
    assert body["content"] == f"Review asks for changes at `{A}`.\n\n- Add a test."
    assert body["suppress_agent_ids"]                           # a review starts nobody's run
    assert review.parse(body["content"]) == review.Review("changes", A)


def test_the_review_tool_passes_work_with_nothing_to_land_in_the_shape_the_engine_reads(claude_reviews):
    """STK-5124: `lands: none` passes a read, with no commit to name or the head it was read at."""
    s, fake = server(claude_reviews)
    out = call(s, "review", {"issue": "WX-7", "verdict": "pass", "lands": "none"})
    assert not out.get("isError") and said(out).startswith("Your review is on WX-7. It passes it with nothing to land")
    body = posts(fake, "/api/issues/WX-7/comments")[-1]
    assert body["content"] == "Review passed with nothing to land."
    assert review.parse(body["content"]) == review.Review(review.NONE, "")
    call(s, "review", {"issue": "WX-7", "sha": A, "verdict": "pass", "lands": "none", "findings": ["Read it."]})
    assert posts(fake, "/api/issues/WX-7/comments")[-1]["content"] == (f"Review passed with nothing to land at `{A}`."
                                                                       "\n\n- Read it.")
    out = call(s, "review", {"issue": "WX-7", "verdict": "changes", "lands": "none", "findings": ["Say four."]})
    assert out["isError"] and "`lands: none` passes work with nothing to land" in said(out)
    out = call(s, "review", {"issue": "WX-7", "verdict": "pass"})
    assert out["isError"] and "a review names the commit it reviewed" in said(out)


def test_the_review_tool_as_served_takes_lands_and_needs_only_the_verdict(pol):
    """STK-5027's escape on 2026-12-10 said its run's review tool had no `lands` and still needed `sha`. It did not
    reproduce: the tool has listed `lands` since 796af7883 (STK-5124). This holds the schema `mandately mcp` lists
    (cli/mcp.py serves tools.TOOLS through mcp.Server), so a pass with nothing to land stays inside it."""
    s, _ = server(pol)
    listed = s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    [schema] = [t["inputSchema"] for t in listed if t["name"] == "review"]
    assert schema["required"] == ["verdict"]
    assert schema["properties"]["lands"]["enum"] == ["none"] and "sha" in schema["properties"]


@pytest.mark.parametrize("args", [
    {"sha": A, "verdict": "pass"},
    {"sha": A, "verdict": "changes", "findings": ["Add a test."]},
    {"verdict": "pass", "lands": "none"},
], ids=["pass", "changes", "lands-none"])
def test_stk_5240_a_closed_issue_takes_no_review_and_nothing_is_posted(claude_reviews, args):
    """STK-5240 was closed when the Conductor passed it at 10:03Z on 2026-12-10: the review was taken, and the Lander,
    which lands nothing on closed work (core.lander), never landed it. The control plane recorded `approve` and
    `request-changes` only on an open row (its policy/requests.yml:112-127, refused at cp/request.py:369-371)."""
    done = entry("g4", 20, "member", "u-ann", "status_changed", details={"from": "in_progress", "to": "done"})
    s, fake = server(claude_reviews, tl=[*timeline(), done])
    out = call(s, "review", {"issue": "WX-7", **args})
    assert out["isError"] and said(out) == ("Refused, nothing posted: WX-7 is closed (`done`), and the Lander lands "
                                            "nothing on closed work, so a review of it counts for nothing. If more of "
                                            "it is to be done, file it as a new request with plan's `request`, or ask "
                                            "a person to reopen it.")
    assert posts(fake, "/api/issues/WX-7/comments") == []
    s, fake = server(claude_reviews)                            # open, the same call reviews as before
    assert not call(s, "review", {"issue": "WX-7", **args}).get("isError")
    assert len(posts(fake, "/api/issues/WX-7/comments")) == 1


def test_the_review_tool_refuses_changes_without_findings_and_anyone_but_the_reviewer(claude_reviews, pol):
    s, fake = server(claude_reviews)
    out = call(s, "review", {"issue": "WX-7", "sha": A, "verdict": "changes"})
    assert out["isError"] and "`changes` needs your findings" in said(out)
    s, fake = server(claude_reviews, env={})                     # a person's own session
    out = call(s, "review", {"issue": "WX-7", "sha": A, "verdict": "pass"})
    assert out["isError"] and said(out).endswith("a review counts only from claude, and this is a person's session.")
    s, fake = server(pol)                                       # claude's run, where the Reviewer is another agent
    out = call(s, "review", {"issue": "WX-7", "sha": A, "verdict": "pass"})
    assert out["isError"] and said(out).endswith("only from Reviewer, and this run is claude's.")
    assert posts(fake) == []


def test_the_review_tool_takes_only_the_full_hash(claude_reviews):
    s, fake = server(claude_reviews)
    for short in (A[:7], A[:39]):
        assert call(s, "review", {"issue": "WX-7", "sha": short, "verdict": "pass"})["isError"]
    assert posts(fake) == []


def test_the_review_tool_refuses_a_reviewer_people_yml_does_not_list(tmp_path, claude_reviews):
    d = tmp_path / "claude" / ".mandately"
    (d / "people.yml").write_text((d / "people.yml").read_text().replace("agents: [claude, ", "agents: ["))
    s, fake = server(policy.load(d))                            # claude's run, its agent unlisted
    out = call(s, "review", {"issue": "WX-7", "sha": A, "verdict": "pass"})
    assert out["isError"] and said(out).startswith("Refused, nothing posted: claude may review, but people.yml does "
                                                   "not list it under agents.")
    assert posts(fake) == []


# --- Multica's wake -------------------------------------------------------------------------------------------------
def test_multica_wakes_the_one_agent_and_suppresses_every_other():
    agents = [{"id": "a-claude", "name": "claude"}, {"id": "a-rev", "name": "Reviewer"}]
    routes = {**multica_routes(), "/api/agents": agents,
              ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}
    b, fake = multica_board(routes, writes=True)
    assert b.wake("WX-1", "multica-agent:a-rev", "Review wx/api#21.") == "c-9"
    (body,) = [body for method, path, _, body in fake.sent if method == "POST"]
    assert body == {"content": "[@Reviewer](mention://agent/a-rev)\n\nReview wx/api#21.",
                    "suppress_agent_ids": ["a-claude"]}
    with pytest.raises(ValueError, match="no agent"):
        b.wake("WX-1", "multica-agent:a-gone", "Review wx/api#21.")
    with pytest.raises(WritesOff):
        multica_board(routes)[0].wake("WX-1", "multica-agent:a-rev", "Review wx/api#21.")


# --- one review, the Conductor's (STK-3030) ---------------------------------------------------------------------------
CONDUCTOR = Actor("multica-agent:a-cond", "Conductor", "agent")
STEWARD = Actor("multica-agent:a-stew", "Steward Fable", "agent")


def own_pack(tmp_path: Path) -> policy.PolicySet:
    """The operating team's own rules with made-up people: its three agents that may review on the board."""
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    own_people(d, owner=["ann"], roles={"release": ["ann"], "go": ["ann"]},
               agents=["Conductor", "Reviewer", "Steward Fable"],
               aliases={"multica-agent:a-cond": "Conductor", "multica-agent:a-rev": "Reviewer",
                        "multica-agent:a-stew": "Steward Fable"})
    shutil.rmtree(d / "agents")
    (d / "agents").mkdir()
    for name in ("Conductor", "Reviewer", "Steward Fable"):
        (d / "agents" / f"{roles.file_name(name)}").write_text(REVIEWER_FILE.replace("Reviewer", name))
    return policy.load(d)


def test_in_the_private_pack_only_the_conductors_pass_at_the_head_lets_a_change_through(tmp_path):
    pol = own_pack(tmp_path)
    assert pol.reviewers == ("Conductor",) and pol.no_reviewer == ""
    assert pol.release_reviewers == ("Reviewer",)        # the release check is the Reviewer's alone (STK-3345)
    led = SQLiteLedger()
    board = Board()
    for e in board.said:
        engine.apply(e, pol, led)

    def check(sha: str = A) -> gate.Check:
        return gate.merge_check(REF, ["src/search.py"], pol, led, "WX-21", sha=sha)

    def at_merge() -> str:                                      # what the rules say of merging it now
        return engine.decide(Event("git", "pr.merged", T0, REF, ANN, {"repo": "wx/api", "issue": "WX-21",
                                                                       "paths": ["src/search.py"], "head_sha": A}),
                             pol, led).verdict

    assert (check().conclusion, check().title) == ("pending", "Waits for a review from Conductor")
    for minutes, who in ((1, REVIEWER), (2, STEWARD)):          # the Sonnet Reviewer's pass, the Steward's: nothing
        board.say(minutes, review.text(review.PASS, A, []), who)
        t = engine.apply(board.said[-1], pol, led)
        assert (t.verdict, t.rule) == ("refuse", "reviewer.pass")
        assert check().conclusion == "pending" and at_merge() == "ask"
    board.say(4, review.text(review.PASS, B, []), CONDUCTOR)    # the Conductor's, at another commit: nothing
    engine.apply(board.said[-1], pol, led)
    assert check().conclusion == "pending"
    board.say(5, review.text(review.PASS, A, []), CONDUCTOR)    # the Conductor's, at the head: it may merge
    engine.apply(board.said[-1], pol, led)
    assert check().conclusion == "success" and check().title == "May merge"
    assert at_merge() == "proceed"
    assert check(C).conclusion == "pending"                     # a new head needs a new review: no supersede


def test_the_release_check_by_delegation_reads_the_reviewer_alone_in_the_private_pack(tmp_path):
    pol = own_pack(tmp_path)
    assert review.by_release_reviewer(REVIEWER, pol) and not review.by_reviewer(REVIEWER, pol)
    assert not review.by_release_reviewer(CONDUCTOR, pol) and review.by_reviewer(CONDUCTOR, pol)
    assert not review.by_release_reviewer(STEWARD, pol) and not review.by_reviewer(STEWARD, pol)


def test_in_the_private_pack_a_proposal_wakes_the_reviewer_and_only_its_agree_releases(tmp_path):
    """STK-3345: the control plane asks its one REVIEWER and counts only that agent's answer (release_guard
    `proposal_text`, `review_of`). The board lists the Steward and the Conductor first, as Multica's `people()` sorts
    them by id; the proposal still wakes the Reviewer, and an agree from either of the others releases nothing."""
    import test_delegation as td
    from mandately.core import intake, selection
    pol = own_pack(tmp_path)

    class Listed(td.Board):
        def people(self):
            return [ANN, STEWARD, CONDUCTOR, REVIEWER]

    b, led = Listed(), SQLiteLedger()
    b.file("STK-1", 0, consent_block="scope: acme/api:docs/x.md\nkeys: none")     # its class's lines (STK-3326)
    first = td.run(pol, led, b, 10, first=True)
    assert first.delegation.proposed == ["STK-1"]
    assert [(ref, agent) for ref, agent, _ in b.woken] == [("STK-1", REVIEWER.id)]
    b.add("issue.comment", 20, "STK-1", STEWARD, text="reviewed: agree")
    b.add("issue.comment", 21, "STK-1", CONDUCTOR, text="reviewed: agree")
    then = td.run(pol, led, b, 25)
    assert then.delegation.released == [] and not intake.released(led.get("board:STK-1"), pol, led)
    b.add("issue.comment", 30, "STK-1", REVIEWER, text="reviewed: agree")
    last = td.run(pol, led, b, 35)
    assert last.delegation.released == ["STK-1"]
    (released,) = [t for t in led.transitions("board:STK-1") if t.rule == selection.RELEASED]
    assert released.actor == pol.person(REVIEWER.id) == "Reviewer"                # the Reviewer's release


def test_a_proposal_wakes_the_first_release_reviewer_in_the_policys_order_on_the_board(tmp_path):
    from mandately.core import delegation
    pol = own_pack(tmp_path)
    pol.release_reviewers = ("Steward Fable", "Reviewer")
    assert delegation.reviewer([CONDUCTOR, REVIEWER, STEWARD], pol) == STEWARD.id      # the policy's order
    assert delegation.reviewer([CONDUCTOR, REVIEWER], pol) == REVIEWER.id              # the next one on the board
    assert delegation.reviewer([CONDUCTOR, ANN], pol) is None                          # none of them is there


class Asking(Board):
    """The fake board, keeping each comment the watch posts."""
    def __init__(self) -> None:
        super().__init__()
        self.posted: list[tuple[str, str]] = []

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text))
        return f"c-{len(self.posted)}"


def asks_of(board) -> list[tuple[str, str]]:
    """The asks posted: the default pack's `request.changes` notes that nobody is woken, on work no agent holds, aside."""
    return [(ref, text) for ref, text in board.posted if text.startswith("ASK")]


def rounds(pol, led, board, repo, forge, heads, start: int = 10) -> None:
    """For each head, 10 minutes apart from `start`: the watch asks for a review there, and the Reviewer asks for
    changes at it."""
    for i, sha in enumerate(heads):
        repo.push(sha)
        run(pol, led, board, repo, forge, start + 10 * i)
        board.say(start + 10 * i + 2, review.text(review.CHANGES, sha, ["The search ignores case."]), REVIEWER)


def test_the_third_round_of_changes_asks_the_owner_and_nobody_reviews_again(pol):
    board, led = Asking(), SQLiteLedger()
    repo, forge = connect()
    rounds(pol, led, board, repo, forge, [A, B])
    run(pol, led, board, repo, forge, 25)
    assert asks_of(board) == []                                 # two rounds go back to the builder, as before
    rounds(pol, led, board, repo, forge, [C], start=26)         # the third
    run(pol, led, board, repo, forge, 30)
    got = [(t.verdict, t.rule.split("@")[0]) for t in led.transitions("board:WX-21") if t.event.startswith("b:")
           and "review" in t.rule]
    assert got == [("proceed", "reviewer.changes")] * 2 + [("ask", "classes.review_rounds")]
    (ask,) = [text for ref, text in asks_of(board) if ref == "WX-21"]
    assert ask.startswith("ASK (release): The review of WX-21 is past its rounds of changes.\nReviewer asked for "
                          "changes at ccccccc, round 3. Your rules allow 2 before a person decides. "
                          f"(classes.review_rounds@{pol.version[:8]})")
    assert "Recommended: none" in ask and "Reply: `release` or `go` or `hold`." in ask
    (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("classes.review_rounds@")]
    assert (row.state, row.data["needs"], row.data["who"]) == ("open", "release", ["ann"])
    assert [r["sha"] for r in led.get("board:WX-21").data["reviews"]] == [A, B, C]     # the third is kept too

    D = "d" * 40
    repo.push(D)                                                # the builder pushes again: nobody is asked to review
    run(pol, led, board, repo, forge, 40)
    assert repo.statuses()[-1] == (D, "pending", "Waits for a person after 3 rounds of changes. Your rules allow 2 "
                                                 "before a person decides.")
    assert [w[2].split("`")[1] for w in board.woken] == [A, B, C]

    board.say(41, "release")                                    # another round
    run(pol, led, board, repo, forge, 45)
    assert led.get(row.id).outcome == "release"
    assert [w[2].split("`")[1] for w in board.woken] == [A, B, C, D]
    assert repo.statuses()[-1] == (D, "pending", "Waits for a review from Reviewer at ddddddd.")
    board.say(46, review.text(review.CHANGES, D, ["Still ignores case."]), REVIEWER)    # the fourth asks again
    run(pol, led, board, repo, forge, 50)
    assert repo.statuses()[-1][2].startswith("Waits for a person after 4 rounds of changes.")
    assert len([1 for ref, text in board.posted if text.startswith("ASK (release)")]) == 2

    board.say(51, "go")                                         # the owner takes it over
    run(pol, led, board, repo, forge, 55)
    assert repo.statuses()[-1][:2] == (D, "success") and "ann gave the go" in repo.statuses()[-1][2]


def test_a_hold_stops_a_review_past_its_rounds(pol):
    board, led = Asking(), SQLiteLedger()
    repo, forge = connect()
    rounds(pol, led, board, repo, forge, [A, B, C])
    run(pol, led, board, repo, forge, 40)
    board.say(41, "hold")
    run(pol, led, board, repo, forge, 45)
    assert repo.statuses()[-1] == (C, "pending", "ann said hold; it merges after a go or release.")
    (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("classes.review_rounds@")]
    assert led.get(row.id).outcome == "hold"


def test_one_send_back_over_two_changes_is_one_round(pol):
    """Two changes on one issue (two repos landing together): a send-back that names both is one round, a second on
    one of them the second, within the cap; the third asks a holder of release."""
    board, led = Board(), SQLiteLedger()
    engine.apply(board.said[0], pol, led)
    E, other = "e" * 40, "wx/api#22"

    def push(ref: str, sha: str, minutes: float) -> None:
        engine.apply(Event("git", "pr.head", T0 + timedelta(minutes=minutes), ref, CLAUDE,
                           {"repo": "wx/api", "number": int(ref.split("#")[1]), "issue": "WX-21", "head_sha": sha,
                            "paths": ["src/search.py"]}, id=f"g:{ref}:{minutes}"), pol, led)

    def changes(sha: str, minutes: float):
        return engine.apply(Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-21", REVIEWER,
                                  {"text": review.text(review.CHANGES, sha, ["The search ignores case."])},
                                  id=f"b:{minutes}"), pol, led)

    push(REF, A, 0)
    push(other, B, 0)
    first = [changes(A, 1), changes(B, 2)]                      # the first send-back names both changes
    push(REF, C, 15)                                            # the builder answers on one of them
    second = changes(C, 20)
    assert [(t.verdict, t.rule.split("@")[0]) for t in [*first, second]] == [("proceed", "reviewer.changes")] * 3
    assert engine.rounds(led.get("board:WX-21").data["reviews"]) == [T0 + timedelta(minutes=m) for m in (1, 20)]
    assert engine.over_rounds("WX-21", pol, led) is None        # two rounds, within review_rounds: 2

    push(other, E, 25)                                          # the other change answers the second send-back late
    third = changes(E, 30)
    assert (third.verdict, third.rule.split("@")[0]) == ("ask", "classes.review_rounds")
    assert third.reason.startswith("Reviewer asked for changes at eeeeeee, round 3.")
    assert engine.over_rounds("WX-21", pol, led) == 3
    check = gate.merge_check(other, ["src/search.py"], pol, led, issue="WX-21", sha=E)
    assert (check.conclusion, check.title) == ("pending", "Waits for a person after 3 rounds of changes")


def started(board: Board, task: str, minutes: float, agent: Actor = CLAUDE) -> None:
    """A run of `agent` on WX-21 that began at `minutes`, as a board's daemon reports it."""
    board.said.append(Event("board", "run.started", T0 + timedelta(minutes=minutes), f"WX-21/runs/{task}", agent,
                            {"job_id": task, "request": "WX-21", "agent": agent.id, "runner": "multica"},
                            id=f"run:{task}:started"))


def passes(pol, led, board, *minutes: float) -> None:
    """A watch pass at each of `minutes`, over the board alone: the Lander's work has no change open to read."""
    for m in minutes:
        watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=m))


def review_verdicts(led) -> list[tuple[str, str]]:
    return [(t.verdict, t.rule.split("@")[0]) for t in led.transitions("board:WX-21")
            if t.rule.startswith(("reviewer.", "classes.review_rounds"))]


def test_stk_3590_two_send_backs_of_two_reviews_each_are_two_rounds_and_a_release_after_them_asks_nothing(pol):
    """STK-3590 (mandately#338): work in two repositories that the Lander lands, so while the Reviewer asks for
    changes no change is open (the Lander opens one at a passed commit) and no review names its change. The Reviewer
    sent the work back twice, each time as two reviews seconds apart, one at each repository's head, its own run before
    each, the builder's run between the two. That is two rounds, within review_rounds: 2: nothing asks a person, and the
    owner's `release` after them leaves nothing waiting. Before, each review was a round of its own: 4, the third and
    the fourth asked, and a `release` said after the fourth began left the third waiting for good."""
    board, led = Asking(), SQLiteLedger()
    S1, M1, M2, S2 = "1" * 40, "2" * 40, "3" * 40, "4" * 40
    started(board, "build-1", 0)
    started(board, "review-1", 50, REVIEWER)
    board.say(60.2, review.text(review.CHANGES, S1, ["The wake comes twice."]), REVIEWER)    # 19:44:12
    board.say(60.3, review.text(review.CHANGES, M1, ["The same round as the other head."]), REVIEWER)   # 19:44:18
    passes(pol, led, board, 61)
    started(board, "build-2", 61)                               # the builder answers
    started(board, "review-2", 118, REVIEWER)
    board.say(120.17, review.text(review.CHANGES, M2, ["One wake per head."]), REVIEWER)     # 20:44:10
    board.say(120.18, review.text(review.CHANGES, S2, ["The same round as the other head."]), REVIEWER)  # 20:44:11
    passes(pol, led, board, 121)
    assert review_verdicts(led) == [("proceed", "reviewer.changes")] * 4
    kept = led.get("board:WX-21").data["reviews"]
    assert [r["change"] for r in kept] == [None] * 4             # no change is open while it goes back
    began = engine.acted([r for r in led.rows(kind="run") if r.id.startswith("board:WX-21/runs/")],
                         list(led.transitions("board:WX-21")), pol)
    assert began == [T0, T0 + timedelta(minutes=61)]           # the builder's runs; the Reviewer's are not counted
    assert engine.rounds(kept, began) == [T0 + timedelta(minutes=m) for m in (60.2, 120.17)]
    assert engine.rounds(kept) == [T0 + timedelta(minutes=60.2)]   # without them, one send-back goes on
    assert engine.over_rounds("WX-21", pol, led) is None

    board.say(1000, "release")                                  # the owner's word, the next morning
    passes(pol, led, board, 1001)
    assert engine.over_rounds("WX-21", pol, led) is None
    assert [text for ref, text in board.posted if text.startswith("ASK (release)")] == []
    assert [r for r in led.rows(kind="ask") if str(r.data.get("rule")).startswith("classes.review_rounds")] == []


def test_a_release_answers_every_round_past_the_cap_that_began_before_it_and_a_pass_answers_none(pol):
    """A round past the cap waits for a person. A `release` said after a later round began answers it and every round
    before it, each with one more round; a round that begins after the release asks again. A pass in between answers
    nothing: past the cap a person decides (the control plane asked the owner, agents/conductor.md:113)."""
    board, led = Asking(), SQLiteLedger()
    for i, c in enumerate("abcd"):                              # four send-backs, each after a run of the builder
        started(board, f"build-{i}", 10 * i)
        board.say(10 * i + 5, review.text(review.CHANGES, c * 40, ["The search ignores case."]), REVIEWER)
    passes(pol, led, board, 40)
    assert review_verdicts(led) == [("proceed", "reviewer.changes")] * 2 + [("ask", "classes.review_rounds")] * 2
    assert engine.over_rounds("WX-21", pol, led) == 3

    started(board, "build-4", 41)
    board.say(45, review.text(review.PASS, "e" * 40, []), REVIEWER)     # the builder's next commit passes
    passes(pol, led, board, 46)
    assert engine.over_rounds("WX-21", pol, led) == 3          # a review answers no round past the cap

    board.say(50, "release")                                    # said after the fourth round began
    passes(pol, led, board, 51)
    assert engine.over_rounds("WX-21", pol, led) is None       # it answers the third and the fourth

    started(board, "build-5", 52)
    board.say(55, review.text(review.CHANGES, "f" * 40, ["Still ignores case."]), REVIEWER)
    passes(pol, led, board, 56)
    assert review_verdicts(led)[-1] == ("ask", "classes.review_rounds")
    assert engine.over_rounds("WX-21", pol, led) == 5          # the fifth began after it: a person decides again


def test_a_release_said_for_the_issue_on_another_issue_answers_its_rounds_ask(pol):
    """STK-3590: the owner's `release` came from another issue, naming it (2026-11-16, said on the control issue). The
    engine records the word on the issue it names, and the pass closes that issue's asks it answers, as for a word said
    there. Before, only the comment's own issue was read, and the rounds ask stayed open on the owner's Inbox."""
    board, led = Asking(), SQLiteLedger()
    repo, forge = connect()
    rounds(pol, led, board, repo, forge, [A, B, C])
    run(pol, led, board, repo, forge, 40)
    (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("classes.review_rounds@")]
    assert led.get(row.id).state == "open"
    board.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=41), "WX-9", ANN,
                            {"text": "release WX-21"}, id="b:wx9"))
    run(pol, led, board, repo, forge, 45)
    assert [(t.rule, t.verdict) for t in led.transitions("board:WX-21") if t.event == "b:wx9#for:WX-21"] == [
        ("command.release", "proceed")]
    assert (led.get(row.id).state, led.get(row.id).outcome) == ("answered", "release")
    assert engine.over_rounds("WX-21", pol, led) is None


def test_review_rounds_sets_the_cap(tmp_path):
    d = rules(tmp_path)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "review_rounds: 1\n")
    pol = policy.load(d)
    board, led = Asking(), SQLiteLedger()
    repo, forge = connect()
    rounds(pol, led, board, repo, forge, [A])
    run(pol, led, board, repo, forge, 15)
    assert asks_of(board) == []
    rounds(pol, led, board, repo, forge, [B], start=16)
    run(pol, led, board, repo, forge, 25)
    assert [text.splitlines()[1] for ref, text in asks_of(board)] == [
        f"Reviewer asked for changes at bbbbbbb, round 2. Your rules allow 1 before a person decides. "
        f"(classes.review_rounds@{pol.version[:8]})"]


@pytest.mark.parametrize("value", ["0", "two", "true", "1.5"])
def test_review_rounds_is_a_whole_number_of_one_or_more(tmp_path, value):
    d = rules(tmp_path)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + f"review_rounds: {value}\n")
    with pytest.raises(policy.PolicyError, match="classes.yml: `review_rounds` is a whole number"):
        policy.load(d)


def test_review_by_names_the_roles_whose_review_counts(tmp_path):
    d = rules(tmp_path)
    (d / "agents" / "conductor.md").write_text(REVIEWER_FILE.replace("Reviewer", "Conductor"))
    people = (d / "people.yml").read_text().replace("agents: [Reviewer,", "agents: [Conductor, Reviewer,")
    (d / "people.yml").write_text(people)
    assert policy.load(d).reviewers == ("Reviewer", "Conductor")    # both may review in the default register
    (d / "people.yml").write_text(people + "review_by: [conductor]\n")
    pol = policy.load(d)
    assert (pol.reviewers, pol.release_reviewers) == (("Conductor",), ("Reviewer", "Conductor"))   # no `release_by`
    (d / "people.yml").write_text(people + "review_by: [Planner]\n")
    pol = policy.load(d)
    assert pol.reviewers == () and pol.no_reviewer == ("people.yml `review_by` names Planner, and no role of that name "
                                                       "may review.")
    for bad in ("Conductor", "[]", "[1]"):
        (d / "people.yml").write_text(people + f"review_by: {bad}\n")
        with pytest.raises(policy.PolicyError, match="people.yml: `review_by` is a list of role names"):
            policy.load(d)


def test_release_by_names_the_roles_whose_check_releases_by_delegation(tmp_path):
    """STK-3345: people.yml `release_by` narrows who checks a release, as `review_by` narrows the merge's review, and
    leaves the merge's review alone."""
    d = rules(tmp_path)
    (d / "agents" / "conductor.md").write_text(REVIEWER_FILE.replace("Reviewer", "Conductor"))
    people = (d / "people.yml").read_text().replace("agents: [Reviewer,", "agents: [Conductor, Reviewer,")
    (d / "people.yml").write_text(people + "release_by: [conductor]\n")
    pol = policy.load(d)
    assert (pol.reviewers, pol.release_reviewers) == (("Reviewer", "Conductor"), ("Conductor",))
    (d / "people.yml").write_text(people + "review_by: [Conductor]\nrelease_by: [Reviewer]\n")
    pol = policy.load(d)
    assert (pol.reviewers, pol.release_reviewers) == (("Conductor",), ("Reviewer",))
    assert pol.is_release_reviewer(REVIEWER.id) and not pol.is_reviewer(REVIEWER.id)
    (d / "people.yml").write_text(people + "release_by: [Planner]\n")
    pol = policy.load(d)
    assert pol.release_reviewers == () and pol.reviewers == ("Reviewer", "Conductor")
    for bad in ("Reviewer", "[]", "[1]"):
        (d / "people.yml").write_text(people + f"release_by: {bad}\n")
        with pytest.raises(policy.PolicyError, match="people.yml: `release_by` is a list of role names"):
            policy.load(d)


CO_AUTHOR = "Search\n\nCo-Authored" + "-By: Claude <x@y>"    # in two parts, as the publish filter scans


def sessions(tmp_path: Path) -> policy.PolicySet:
    """The rules above, with `dev` holding people.yml `session`: their own sessions land their work, review or not."""
    d = rules(tmp_path)
    people = (d / "people.yml").read_text()
    (d / "people.yml").write_text(people.replace("  ship: [ann]\n", "  ship: [ann]\n  session: [dev]\n"))
    return policy.load(d)


def test_a_persons_session_change_the_watch_never_saw_open_asks_nobody_to_review_it(tmp_path):
    """STK-3289 instance 5 (STK-3314): a person's session pull request, an agent's co-author line in its commits,
    opened before the watch's window, so its row never learned who opened it. Its class merges on `review`, but its
    author's `session` lands it without one (core.engine `_merge`): the check passes and the Reviewer is not asked.
    A pin: 4801221f (STK-3352, #243) fixed it, when `gate.merge_check` began to put the opener into its probe."""
    pol = sessions(tmp_path)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect(moved=T0 - timedelta(days=2))        # opened and last moved before the watch began
    repo.fake.routes["/repos/wx/api/pulls/21/commits"] = [{"commit": {"message": CO_AUTHOR}}]

    r = run(pol, led, board, repo, forge, 10)
    assert forge.open_changes()[0]["author"] == Actor("dev", "dev", "agent")      # typed `agent` by the co-author line
    assert (r.reviews, board.woken) == (0, [])
    assert repo.statuses() == [(A, "success", f"dev landed it from their own session, which needs no go. "
                                              f"(people.roles.session@{pol.version[:8]})")]


def test_a_builders_change_of_a_class_that_merges_on_review_still_asks_the_reviewer(tmp_path):
    """The same change opened by a login people.yml names no `session` for (STK-3314): the Reviewer is asked."""
    pol = sessions(tmp_path)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect(moved=T0 - timedelta(days=2))
    repo.fake.routes["/repos/wx/api/pulls/21/commits"] = [{"commit": {"message": CO_AUTHOR}}]
    pr = repo.pr
    repo.pr = lambda: {**pr(), "user": {"login": "builder", "type": "User"}}

    r = run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", "Waits for a review from Reviewer at aaaaaaa.")]
    assert r.reviews == 1 and [(ref, who) for ref, who, _ in board.woken] == [("WX-21", "multica-agent:a-rev")]
    c = gate.merge_check(REF, ["src/search.py"], pol, led, "WX-21", Actor("bot-x", "bot-x", "bot"), sha=A)
    assert c.review is not None                 # a bot's login is no person's session, whatever people.yml names
