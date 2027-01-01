"""A released request planned, split and given to agents with no person in between (STK-2685): the `plan` tool files
the items and its plan comment, the watch keeps the plan and gives each item to its role's agent within capacity.

End to end through `engine.apply` and `watch.run_once`, with the real Multica connection on a Multica-shaped board
(fake_http.py's `Fake` transport, with state: issues, timelines and runs change as the writes land), so no test
touches the network. WX-7 is class C: it starts on Ann's `release`, and a release covers its sub-issues. The register
is the team's (`.mandately/roles/` over the default pack's), handed to the tool and the watch as the CLI does."""
from __future__ import annotations

import json
import shutil
import urllib.parse
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from conftest import FakeBoard, own_roles, private_pack, no_filing
from mandately.adapters import multica
from mandately.adapters.base import WritesOff
from mandately.core import asks, control, dispatch, health, mcp, plans, policy, roles, selection, tools, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import MEMBERS, T0, WS, Fake, at, entry

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "src" / "mandately" / "packs"
ANN = "ann@wexby.example"
AGENTS = [{"id": "a-planner", "name": "Planner"}, {"id": "a-builder", "name": "Builder"},
          {"id": "a-tester", "name": "Tester"}]
TOKENS = {"mul_planner": ("agent", "a-planner"), "mul_builder": ("agent", "a-builder"),
          "mul_mand": ("member", "u-mand"), "mul_ann": ("member", "u-ann")}
CONSENT = "scope: wexby/api:src/*\nkeys: none"
ROLE = ("---\nname: {name}\ndoes: Builds items.\nmay: [build, ask]\nidentity: {{agent: {name}}}\ncapacity: 1\n---\n"
        "{name}.\n")
ITEMS = [{"title": "Mirror the login form", "brief": "Copy the form from the old page.", "role": "Builder"},
         {"title": "Write the login tests", "brief": "Cover the form's three states.", "role": "Tester"},
         {"title": "Wire the form to the api", "brief": "Post the form to /v1/login.", "role": "builder"}]


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    return d


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:
    return policy.load(rules)


@pytest.fixture
def reg(rules: Path) -> list[roles.Role]:
    return roles.load(rules)


class Board(Fake):
    """Multica, as its API answers: issues with their timelines and runs, changed by the writes that reach it. Who
    wrote is the token's account (TOKENS)."""

    def __init__(self) -> None:
        super().__init__({})
        self.clock = 0.0                        # minutes after T0; each write takes one
        self.issues: dict[str, dict] = {}
        self.timelines: dict[str, list[dict]] = {}
        self.runs: dict[str, list[dict]] = {}
        self.n = 30
        self.file("Login page", f"Move the login page.\n\n## Consent\n{CONSENT}\n", {"impact": "C"},
                  ("member", "u-ann"), key="WX-7", status="todo")

    # --- what a test does on the board ---
    def tick(self, minutes: float = 1) -> str:
        self.clock += minutes
        return at(self.clock)

    def file(self, title, description, metadata, by, key=None, parent=None, status="backlog") -> str:
        if key is None:
            self.n += 1
            key = f"WX-{self.n}"
        now = self.tick()
        self.issues[key] = {"id": f"id-{key}", "identifier": key, "title": title, "status": status,
                            "description": description, "metadata": dict(metadata), "labels": [],
                            "project_id": "p-1", "parent_issue_id": parent, "assignee_type": None,
                            "assignee_id": None, "created_at": now, "updated_at": now,
                            "creator_type": by[0], "creator_id": by[1]}
        self.timelines[key] = [{**entry(f"{key}-created", self.clock, *by, "created")}]
        self.runs.setdefault(key, [])
        return key

    def say(self, key: str, text: str, by=("member", "u-ann")) -> None:
        self._log(key, by, content=text)

    def move(self, key: str, status: str, by=("member", "u-ann")) -> None:
        self._log(key, by, "status_changed", details={"from": self.issues[key]["status"], "to": status})
        self.issues[key]["status"] = status

    def run(self, key: str, task: str, agent: str, done: bool = False) -> None:
        """An agent's run on `key` starts (Multica's daemon), or the one started finishes. Neither changes the issue,
        as on Multica: its `updated_at` stays (STK-3398)."""
        made = next((r for r in self.runs[key] if r["id"] == task), None)
        if done:
            made.update(status="completed", completed_at=self.tick())
        elif made is not None:                  # one the board made earlier (`queue`): a daemon takes it now
            made.update(status="running", started_at=self.tick())
        else:
            now = self.tick()
            self.runs[key].append({"id": task, "agent_id": agent, "kind": "assignment", "created_at": now,
                                   "started_at": now, "status": "running"})

    def queue(self, key: str, task: str, agent: str) -> None:
        """The board makes a run on `key` that no daemon has started yet."""
        self.runs[key].append({"id": task, "agent_id": agent, "kind": "assignment", "created_at": self.tick(),
                               "started_at": None, "status": "queued"})

    def _log(self, key, by, action=None, **kw) -> None:
        self.tick()
        i = len(self.timelines[key]) + 1
        self.timelines[key].append(entry(f"{key}-{i}", self.clock, *by, action, **kw))
        self.issues[key]["updated_at"] = at(self.clock)

    def key_of(self, ref: str) -> str:
        return next(k for k, i in self.issues.items() if ref in (k, i["id"]))

    # --- the API ---
    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((u.path, q))
        by = TOKENS[headers["Authorization"].removeprefix("Bearer ")]
        parts = u.path.strip("/").split("/")
        if method != "GET":
            data = json.loads(body)
            self.sent.append((method, u.path, q, data))
            return 201, {}, json.dumps(self._write(method, parts, data, by)).encode()
        out = self._read(parts, q)
        return (404, {}, b'{"message": "Not Found"}') if out is None else (200, {}, json.dumps(out).encode())

    def _read(self, parts, q):
        static = {"api/workspaces": [{"id": WS, "slug": "wexby", "issue_prefix": "WX"}],
                  "api/me": {"id": "u-mand", "email": "Mandately@Wexby.example", "name": "Mandately"},
                  f"api/workspaces/{WS}/members": MEMBERS, "api/agents": AGENTS,
                  "api/projects": [{"id": "p-1", "title": "Internal product"}],
                  "api/issue-statuses": {"statuses": [{"key": k, "name": k, "category": k} for k in
                                                      ("backlog", "todo", "in_progress", "in_review", "done",
                                                       "cancelled")]}}
        path = "/".join(parts)
        if path in static:
            return static[path]
        if path == "api/issues":
            rows = sorted(self.issues.values(), key=lambda i: i["updated_at"], reverse=True)
            return {"issues": rows if q.get("offset", "0") == "0" else []}
        if parts[:2] == ["api", "agents"] and parts[3:] == ["tasks"]:      # the agent's runs, newest first, each
            rows = [{**{f: v for f, v in r.items() if f != "usage"}, "issue_id": self.issues[k]["id"]}   # without usage
                    for k, rs in self.runs.items() for r in rs if r.get("agent_id") == parts[2]]
            return sorted(rows, key=lambda r: r.get("created_at") or r.get("started_at") or "", reverse=True)
        if parts[:2] == ["api", "issues"]:
            try:
                key = self.key_of(parts[2])
            except StopIteration:
                return None
            tail = parts[3] if len(parts) > 3 else None
            if tail == "children":              # Multica's sub-issues, grouped by stage as `multica issue children`
                return {"stages": [], "unstaged": [i for i in self.issues.values()
                                                   if i.get("parent_issue_id") == self.issues[key]["id"]]}
            return {None: self.issues[key], "timeline": self.timelines[key], "task-runs": self.runs[key]}[tail]
        return None

    def _write(self, method, parts, data, by):
        if parts == ["api", "issues"] and method == "POST":
            key = self.file(data["title"], data["description"], data.get("metadata") or {}, by,
                            parent=data.get("parent_issue_id"), status=data.get("status", "todo"))
            return self.issues[key]
        key = self.key_of(parts[2])
        if parts[3:4] == ["comments"]:
            self.say(key, data["content"], by)
            return {"id": self.timelines[key][-1]["id"]}
        if parts[3:4] == ["metadata"]:
            self.issues[key]["metadata"][parts[4]] = data["value"]
            return {}
        issue = self.issues[key]
        if "description" in data:               # set_description: Multica's timeline says it changed, not to what
            self._log(key, by, "description_updated")
            issue.update(description=data["description"], **({"title": data["title"]} if "title" in data else {}))
        if "assignee_id" in data:
            self._log(key, by, "assignee_changed", details={"to_id": data["assignee_id"],
                                                            "to_type": data["assignee_type"]})
            issue.update(assignee_type=data["assignee_type"], assignee_id=data["assignee_id"])
        if "status" in data:
            self.move(key, data["status"], by)
        return issue


def connect(board: Board, token: str, writes: bool = True) -> multica.MulticaBoard:
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token=token, writes=writes,
                                transport=board)


def planner_call(pol, reg, board: Board, args: dict, task: str = "t-plan", token: str = "mul_planner",
                 on: bool = True, control: str | None = None, ledger: SQLiteLedger | None = None) -> dict:
    """The `plan` tool, called in the Planner's run on WX-7 (MULTICA_TASK_ID), through the MCP server; `control`: the
    control issue, as connections.yml `control` names it; `ledger`: the watch's, where the server holds it."""
    env = {"MULTICA_TASK_ID": task} if task else {}
    ctx = tools.Context(policy=pol, board=connect(board, token), env=env, repo="wexby/api", on=on, roles=reg,
                        ledger=ledger)
    ctx.control = control
    s = mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0")
    out = s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plan", "arguments": args}})
    return out["result"]


def text(result: dict) -> str:
    return result["content"][0]["text"]


def pass_(pol, reg, board: Board, led: SQLiteLedger, writes: bool = True, first: bool = False,
          control: str | None = None) -> watch.PassResult:
    board.tick()
    return watch.run_once(pol, led, connect(board, "mul_mand", writes), start=T0 - timedelta(minutes=5) if first
                          else None, now=T0 + timedelta(minutes=board.clock), roles=reg, control_issue=control)


def assigned(board: Board) -> list[tuple[str, str, str | None]]:
    """Every assignment that reached the board: (issue, agent, the status it moved to in the same write, if any)."""
    return [(p.split("/")[3], b["assignee_id"], b.get("status")) for m, p, _, b in board.sent
            if m == "PUT" and "assignee_id" in b]


@pytest.fixture
def released(pol) -> Board:
    """WX-7 on the board, released by Ann, with the Planner's run on it."""
    b = Board()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    return b


# --- the whole way -------------------------------------------------------------------------------------------------
def test_a_released_request_is_planned_split_and_given_to_agents_within_capacity(pol, reg, released):
    b, led = released, SQLiteLedger()
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filed"] == ["WX-31", "WX-32", "WX-33"] and r["structuredContent"]["as"] == "Planner"
    assert text(r).startswith("Filed WX-31 for Builder, WX-32 for Tester, WX-33 for Builder under WX-7, and the plan "
                              "is on WX-7.")
    # each item: under WX-7, unassigned in todo (no run starts), its role and the request's class and consent
    for key, role in (("WX-31", "Builder"), ("WX-32", "Tester"), ("WX-33", "Builder")):
        i = b.issues[key]
        assert (i["parent_issue_id"], i["status"], i["assignee_id"]) == ("id-WX-7", "todo", None)
        assert i["metadata"] == {"impact": "C", "role": role, "plan": "WX-7"}     # the tool's mark (STK-3369)
        assert i["description"].endswith(f"\n\n## Consent\n{CONSENT}\n")
    (plan,) = [b for m, p, _, b in b.sent if m == "POST" and p.endswith("/comments")]
    assert plan["content"] == ("Plan for WX-7, in order:\n1. WX-31 for Builder: Mirror the login form\n"
                               "2. WX-32 for Tester: Write the login tests\n3. WX-33 for Builder: Wire the form to the "
                               "api\n\n" + plans.FOOT + "\n\n" + plans.MARK)
    assert plan["suppress_agent_ids"] == ["a-builder", "a-planner", "a-tester"]  # a plan starts no run itself

    # the next pass keeps the plan and gives the first items to their agents, up to each role's capacity
    res = pass_(pol, reg, b, led, first=True)
    row = led.get("board:WX-7")
    assert [(i.key, i.role, i.order) for i in plans.items(row)] == [("WX-31", "Builder", 1), ("WX-32", "Tester", 2),
                                                                     ("WX-33", "Builder", 3)]
    assert [t.rule for t in led.transitions("board:WX-7") if t.rule == "plan.filed"] == ["plan.filed"]
    assert res.assigned == 2 and assigned(b) == [("WX-31", "a-builder", None), ("WX-32", "a-tester", None)]
    assert all(m == "GET" or "mention" not in json.dumps(body) for m, _, _, body in b.sent)   # no person was asked
    (t,) = [t for t in led.transitions("board:WX-31") if t.rule == dispatch.RULE]
    assert (t.actor, t.reason) == ("mandately", "Gave WX-31 to Builder, as Builder: 1 of 1 at once.")

    # a rerun assigns nobody twice, and the third item waits for the Builder's slot
    assert pass_(pol, reg, b, led).assigned == 0 and len(assigned(b)) == 2
    b.run("WX-31", "t-b1", "a-builder")
    assert pass_(pol, reg, b, led).assigned == 0            # a live run holds the slot
    b.run("WX-31", "t-b1", "a-builder", done=True)
    res = pass_(pol, reg, b, led)
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)
    assert pass_(pol, reg, b, led).assigned == 0 and len(assigned(b)) == 3


def test_an_item_waits_until_the_item_and_the_issue_outside_the_plan_it_waits_on_close(pol, reg, released):
    """STK-6039: `after` takes an item's number and an issue's key outside the plan, mixed: both go on its `after` mark
    and its plan line, and it is given once each is closed."""
    b, led = released, SQLiteLedger()
    b.file("Login copy", "The copy.", {}, ("member", "u-ann"), key="WX-40", status="todo")
    items = [ITEMS[0], {**ITEMS[1], "after": [1, "wx-40"]}]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": items})
    assert not r["isError"] and b.issues["WX-32"]["metadata"]["after"] == "WX-31, WX-40", text(r)
    (plan,) = [d for m, p, _, d in b.sent if m == "POST" and p.endswith("/comments")]
    assert "\n2. WX-32 for Tester, after WX-31, WX-40: Write the login tests\n" in plan["content"]
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None)]   # the Tester is free, but WX-32 waits on WX-31
    b.run("WX-31", "t-b1", "a-builder")
    b.run("WX-31", "t-b1", "a-builder", done=True)
    pass_(pol, reg, b, led)
    assert len(assigned(b)) == 1                              # finished is not closed
    b.move("WX-31", "done", ("agent", "a-builder"))
    pass_(pol, reg, b, led)
    assert len(assigned(b)) == 1                              # WX-40 is open still
    b.move("WX-40", "done")
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-32", "a-tester", None)


STK_3668 = [   # STK-3668's plan of 2026-11-24 in its shape: the second item changes what the first and the third do
    {"title": "Flows refuses a deploy workflow the git connection lacks", "role": "Builder",
     "brief": "Add the check to `src/mandately/cli/admin.py:640` (`_inspect`), with its test."},
    {"title": "A row of a list by its place", "role": "Builder",
     "brief": "Read `smoke.0` in `src/mandately/cli/admin.py` and `src/mandately/cli/page.py` `get`."},
    {"title": "Agents refuses a model prices.yml lacks", "role": "Builder",
     "brief": "A check of `roles/*.md` in `src/mandately/cli/page.py`, beside `PARTS`; see `cloud.parts`."}]


def test_stk_3668_items_that_name_the_same_file_with_no_after_between_them_are_noted_not_refused(pol, reg, released):
    """K4 (STK-3765 round 3): STK-4069 with STK-4065, and STK-4064 with STK-4065, changed the same files and ran at once,
    then conflicted. The plan tool files them and says so, one line per pair with the file, as the control plane's
    `host_only_note` noted a brief's host paths (cp/request.py:525-535); a pair with an `after` between them, either way
    or through another item, has none."""
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": STK_3668})
    assert not r["isError"], text(r)
    assert r["structuredContent"]["same_files"] == [["WX-31", "WX-32", "src/mandately/cli/admin.py"],
                                                    ["WX-32", "WX-33", "src/mandately/cli/page.py"]]
    assert ("\nWX-31 and WX-32 both change `src/mandately/cli/admin.py`, with no `after` between them, so they may run "
            "at once and conflict: give one an `after` on the other, or make the shared piece its own item first.") \
        in text(r)
    assert plans.paths_in(STK_3668[2]["brief"]) == ["roles/*.md", "src/mandately/cli/page.py"]   # no `cloud.parts`
    b = Board()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    chained = [STK_3668[0], {**STK_3668[1], "after": [1]}, {**STK_3668[2], "after": [2]}]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": chained})
    assert not r["isError"] and "same_files" not in r["structuredContent"] and "both change" not in text(r)


def test_an_item_that_waits_for_code_carries_its_after_kind_mark(pol, reg, released):
    """STK-4168: `after_kind: code` writes the item's `after_kind` mark beside its `after`, which a `waits` row reads
    with `after_live`; an `after_kind` with no `after` names no code and is refused, nothing filed."""
    b = released
    bad = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**ITEMS[0], "after_kind": "code"}]})
    assert bad["isError"] and "item 1 waits for the code of no item" in text(bad) and "WX-31" not in b.issues
    b.file("Login api", "The api.", {}, ("member", "u-ann"), key="WX-40", status="todo")
    items = [ITEMS[0], {**ITEMS[1], "after": [1, "WX-40"], "after_kind": "code"}, {**ITEMS[2], "after": [1]}]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": items})
    assert not r["isError"], text(r)
    assert b.issues["WX-32"]["metadata"]["after"] == "WX-31, WX-40"
    assert b.issues["WX-32"]["metadata"]["after_kind"] == "code"
    assert "after_kind" not in b.issues["WX-33"]["metadata"]
    wrong = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**ITEMS[0], "title": "Other", "after_kind": "x"}]})
    assert wrong["isError"]


def test_a_hold_on_the_request_stops_further_assignments_until_a_new_release(pol, reg, released):
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "hold: the api is moving")
    b.run("WX-31", "t-b1", "a-builder")
    b.run("WX-31", "t-b1", "a-builder", done=True)
    assert pass_(pol, reg, b, led).assigned == 0 and len(assigned(b)) == 2
    b.say("WX-7", "release")
    assert pass_(pol, reg, b, led).assigned == 1 and assigned(b)[-1][0] == "WX-33"


def test_with_writes_off_the_plan_is_kept_and_nothing_is_posted_or_read(pol, reg, released):
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    sent = len(b.sent)
    res = pass_(pol, reg, b, led, writes=False, first=True)
    assert res.assigned == 0 and len(b.sent) == sent       # nothing posted
    assert [i.key for i in plans.items(led.get("board:WX-7"))] == ["WX-31", "WX-32", "WX-33"]   # recorded all the same
    assert not any(t.rule == dispatch.RULE for t in led.transitions())


def test_a_second_call_files_only_the_items_the_plan_lacks(pol, reg, released):
    b = released
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:2]})
    more = [{**ITEMS[0], "title": "  mirror the LOGIN form "}, ITEMS[1], {**ITEMS[2], "after": [1]}]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": more})
    assert r["structuredContent"]["filed"] == ["WX-33"] and "2 were on the plan already." in text(r)
    assert b.issues["WX-33"]["metadata"]["after"] == "WX-31"            # its number maps to the key filed before
    *_, last = [b for m, p, _, b in b.sent if m == "POST" and p.endswith("/comments")]
    assert "3. WX-33 for Builder, after WX-31: Wire the form to the api" in last["content"]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": more})
    assert text(r) == "Nothing filed: every item is on WX-7's plan already (WX-31, WX-32, WX-33)."
    assert len([p for m, p, *_ in b.sent if m == "POST" and p == "/api/issues"]) == 3


def test_an_item_names_what_it_serves_and_one_without_it_is_filed_all_the_same(pol, reg, released):
    """STK-2761: `serves` is the outcome item's number or a standing issue's key; the plan line carries it, the ledger
    keeps it, and an item without it is still filed (the checks ask about it, core.checks)."""
    b, led = released, SQLiteLedger()
    items = [{**ITEMS[0], "serves": "2"}, {**ITEMS[1], "after": [1], "serves": "wx-353"}, ITEMS[2]]
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": items})
    assert not r["isError"] and r["structuredContent"]["filed"] == ["WX-31", "WX-32", "WX-33"], text(r)
    (plan,) = [b for m, p, _, b in b.sent if m == "POST" and p.endswith("/comments")]
    assert plan["content"].startswith("Plan for WX-7, in order:\n1. WX-31 for Builder, serves 2: Mirror the login "
                                      "form\n2. WX-32 for Tester, after WX-31, serves WX-353: Write the login tests\n"
                                      "3. WX-33 for Builder: Wire the form to the api\n")
    pass_(pol, reg, b, led, first=True)
    assert [i.serves for i in plans.items(led.get("board:WX-7"))] == ["2", "WX-353", None]
    bad = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**ITEMS[0], "title": "Other", "serves": "two"}]})
    assert bad["isError"] and "`items`[0].serves has the wrong form" in text(bad)


def test_an_item_that_waits_on_a_date_or_a_person_is_not_given(pol, reg, released):
    """An item's `waits_on` sets its mark, which holds it (STK-3280); a brief's first line `Waits on:` holds nothing. A
    wait on a person is the ask to them, raised once the item is filed, so the plan's `waits_on` takes a day or a time
    (core.waits `write`, STK-6056)."""
    b, led = released, SQLiteLedger()
    assert "a wait on a person is the ask to them" in refused(planner_call(pol, reg, b, {"issue": "WX-7", "items": [
        {**ITEMS[0], "waits_on": "Ann: the copy for the form"}]}))
    items = [{**ITEMS[0], "waits_on": "2099-01-04: Ann's copy for the form"},
             {**ITEMS[1], "waits_on": "2099-01-05"},
             {**ITEMS[2], "brief": "Waits on: Ann: the copy.\n\nCopy the form from the old page."}]
    planner_call(pol, reg, b, {"issue": "WX-7", "items": items})
    pass_(pol, reg, b, led, first=True)
    assert [led.get(f"board:{k}").data["route"]["wait"] for k in ("WX-31", "WX-32", "WX-33")] == \
        ["date", "date", "none"]
    assert [k for k, *_ in assigned(b)] == ["WX-33"]


def test_a_run_woken_by_a_word_alone_holds_no_slot(pol, reg, released):
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.run("WX-31", "t-b2", "a-builder")                 # woken by Ann's word: it ends without working
    pass_(pol, reg, b, led)
    (run,) = [r for r in led.rows(kind="run") if r.closed is None and r.data["request"] == "WX-31"]
    assert len(assigned(b)) == 2                        # the live run holds the Builder's slot
    run.data["woken_by"] = "word"                       # as the engine marks it (core.engine `_woken_by_word`)
    led.put(run)
    assert pass_(pol, reg, b, led).assigned == 1 and assigned(b)[-1][0] == "WX-33"


def test_an_item_whose_metadata_the_board_did_not_take_stays_filed_once(pol, reg, released):
    real = Board._write

    def no_metadata(self, method, parts, data, by):
        if parts[3:4] == ["metadata"] and parts[2] == "WX-31":
            raise RuntimeError("the board is down")
        return real(self, method, parts, data, by)
    released._write = no_metadata.__get__(released)
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS[:2]})
    assert not r["isError"] and r["structuredContent"]["filed"] == ["WX-31", "WX-32"]
    assert "WX-31 is filed without its impact, role, plan metadata: set it on the board." in text(r)
    released._write = real.__get__(released)
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS[:2]})
    assert r["structuredContent"]["filed"] == []                       # WX-31 is on the plan: never filed again
    assert len([p for m, p, *_ in released.sent if m == "POST" and p == "/api/issues"]) == 2


# --- what counts as a plan -----------------------------------------------------------------------------------------
def test_a_plan_typed_by_a_person_or_a_builder_counts_for_nothing(pol, reg, released):
    no_filing(pol)                                           # not about the filing check: its items are filed late
    b, led = released, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)                      # Mandately runs: what is filed now is no running plan
    for key in ("WX-31", "WX-32"):
        b.file(f"Item {key}", "x", {}, ("member", "u-ann"), key=key, parent="id-WX-7")
    shape = plans.text("WX-7", [plans.Item("WX-31", "Item WX-31", "Builder", 1),
                                plans.Item("WX-32", "Item WX-32", "Tester", 2)])
    b.say("WX-7", shape)                                     # Ann types it
    b.say("WX-7", shape, ("agent", "a-builder"))             # a builder posts it
    pass_(pol, reg, b, led)
    assert plans.items(led.get("board:WX-7")) == [] and assigned(b) == []
    b.say("WX-7", shape, ("agent", "a-planner"))             # the Planner posts it: it counts
    pass_(pol, reg, b, led)
    assert [i.key for i in plans.items(led.get("board:WX-7"))] == ["WX-31", "WX-32"] and len(assigned(b)) == 2


# --- refusals --------------------------------------------------------------------------------------------------------
def refused(r: dict) -> str:
    assert r["isError"], text(r)
    return text(r)


def test_the_plan_is_refused_on_a_request_not_released(pol, reg):
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    assert refused(planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})) == (
        "Refused, nothing filed: WX-7 is not released yet. Its class C starts on a `release` from a person who holds "
        "it, so plan it once they say it.")
    b.say("WX-7", "release")
    b.say("WX-7", "hold")
    b.say("WX-7", "go")                                          # a `go` lifts no hold (lifecycle.yml hold.lifted_by)
    assert refused(planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})) == (
        f"Refused, nothing filed: WX-7 is on hold since {ANN} said `hold`. Plan it once a person says `release` or "
        "`appetite`.")
    assert not [m for m, *_ in b.sent]


def test_the_plan_is_refused_for_a_role_not_in_the_register_or_one_that_takes_no_items(pol, reg, released):
    takers = "Builder, Chief of staff, Planner, Tester"
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [{**ITEMS[0], "role": "Designer"}]})) == (
        f"Refused, nothing filed: item 1 goes to Designer, which is no role in your register. The roles that take "
        f"items: {takers}.")
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1], "role": "reviewer"}]})
                   ) == ("Refused, nothing filed: item 2 goes to Reviewer, which takes no items. A role takes items "
                         f"when an agent acts as it and it may build or plan: {takers}.")
    assert not [m for m, *_ in released.sent]


def test_the_plan_is_refused_from_a_person_and_from_a_builder_agent(pol, reg, released):
    released.run("WX-7", "t-build", "a-builder")
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS}, task="")) == (
        "Refused, nothing filed: only the agent of a role that may plan files a plan, from its own run on WX-7. This "
        "is a person's session. Your register gives `plan` to Chief of staff, Planner.")
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS}, task="t-build",
                                token="mul_builder")) == (
        "Refused, nothing filed: only the agent of a role that may plan files a plan, from its own run on WX-7. This "
        "is Builder's run. Your register gives `plan` to Chief of staff, Planner.")
    assert not [m for m, *_ in released.sent]


def test_the_plan_is_refused_for_a_wait_on_nothing_before_it_a_secret_or_a_twice_named_title(pol, reg, released):
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": [{**ITEMS[0], "after": [2]}, ITEMS[1]]})
    assert refused(r) == ("Refused, nothing filed: item 1 waits on item 2, which is neither an item before it in the "
                          "plan nor an issue's key. An item waits on items listed above it, by their number, and on "
                          "issues outside the plan, by their key.")
    for after, said in (([1], "item 1 waits on item 1, which is neither"), (["one"], "item 1 waits on one, which is"),
                        (["WX-99"], "item 1 waits on WX-99, which is no issue on your board."),
                        (["WX-7"], "item 1 waits on WX-7, which stays open while the item is open, so the wait never")):
        assert said in refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [{**ITEMS[0],
                                                                                             "after": after}]}))
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": [{**ITEMS[0], "waits_on": "WX-40 merging"}]})
    assert refused(r) == ("Refused, nothing filed: item 1's `waits_on` names WX-40. Give an issue it waits on in "
                          "`after`, by its key, so its close ends the wait. `waits_on` takes a day or a time; a wait on a person "
                          "is an ask, raised once the item is filed.")
    leak = {**ITEMS[0], "brief": "Use ghp_" + "a" * 36 + " to read the repo."}
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [leak]})) == (
        "Refused, nothing filed: the plan holds what looks like a credential (github-token). Name a secret, never "
        "write it.")
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1],
                                                                                    "title": ITEMS[0]["title"]}]})) == (
        "Refused, nothing filed: 2 items have the same title. Give each its own, so a second call knows which are "
        "filed.")
    assert not [m for m, *_ in released.sent]


@pytest.mark.parametrize("heading", ["## Consent", "### consent", "## **Pre-approved**"])
def test_the_plan_is_refused_for_a_brief_or_title_with_its_own_consent_heading(pol, reg, released, heading):
    # consent.section reads the first heading, so a brief's own block would come before the request's
    brief = {**ITEMS[1], "brief": f"Cover the form's three states.\n\n{heading}\nscope: wexby/api:*\nkeys: PROD_KEY"}
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [ITEMS[0], brief]})) == (
        f"Refused, nothing filed: item 2's brief has its own consent heading (`{heading}`). An item carries WX-7's "
        "consent, which only a person sets. Write the brief without it.")
    title = {**ITEMS[0], "title": f"{heading}: scope wexby/api:*"}
    assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": [title]})) == (
        f"Refused, nothing filed: item 1's title has its own consent heading (`{heading}: scope wexby/api:*`). An "
        "item carries WX-7's consent, which only a person sets. Write the title without it.")
    assert not [m for m, *_ in released.sent]


@pytest.mark.parametrize("block", [CONSENT, None])
def test_an_items_consent_is_its_requests_block_exactly_and_none_without_one(pol, reg, released, block):
    if block is None:
        released.issues["WX-7"]["description"] = "Move the login page.\n"
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS})
    assert not r["isError"], text(r)
    led = SQLiteLedger()
    pass_(pol, reg, released, led, first=True)
    for key in r["structuredContent"]["filed"]:
        assert multica.consent_block(released.issues[key]["description"]) == block
        assert led.get(f"board:{key}").consent.get("description") == block


def test_a_board_that_cannot_file_items_and_the_watch_week(pol, reg, released):
    class NoItems(multica.MulticaBoard):
        capabilities = multica.MulticaBoard.capabilities - {"issues"}
    ctx = tools.Context(policy=pol, board=NoItems(workspace="wexby", server="https://board.example",
                                                  token="mul_planner", writes=True, transport=released),
                        env={"MULTICA_TASK_ID": "t-plan"}, on=True, roles=reg)
    r = next(t for t in tools.TOOLS if t.name == "plan").run(ctx, {"issue": "WX-7", "items": ITEMS})
    assert r.error and r.text == ("Refused, nothing filed: this board cannot file items. Tell the person you work "
                                  "with.")
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS}, on=False)
    assert not r["isError"] and text(r) == tools.OFF and not [m for m, *_ in released.sent]


def test_a_board_that_stops_part_way_keeps_what_it_filed_on_the_plan(pol, reg, released):
    real = Board._write

    def flaky(self, method, parts, data, by):
        if parts == ["api", "issues"] and method == "POST" and self.n == 32:
            raise RuntimeError("the board is down")
        return real(self, method, parts, data, by)
    released._write = flaky.__get__(released)
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS})
    assert refused(r).startswith("Refused after 2 filed: the board did not file item 3 (")
    assert text(r).endswith("The plan on WX-7 lists the 2 filed. Call `plan` again with the same items to file the "
                            "rest.")
    released._write = real.__get__(released)
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS})
    assert r["structuredContent"]["filed"] == ["WX-33"]


def merge(pol, led: SQLiteLedger, key: str, number: int, minutes: float) -> None:
    """A pull request named for `key` opens and merges, as the git connection sends it to the watch."""
    from mandately.core import engine
    from mandately.core.events import Actor, Event
    data = {"repo": "wexby/api", "number": number, "title": f"{key}: the change", "issue": key,
            "issue_from": "title", "author": "agent-claude", "author_type": "agent", "paths": ["src/form.py"]}
    who, when = Actor("agent-claude", "Claude", "agent"), T0 + timedelta(minutes=minutes)
    engine.apply(Event("git", "pr.opened", when, f"wexby/api#{number}", who, data, id=f"gh:{number}:opened"), pol, led)
    engine.apply(Event("git", "pr.merged", when, f"wexby/api#{number}", who, {**data, "sha": f"{number:07d}"},
                       id=f"gh:{number}:merged"), pol, led)


def test_stk_5227_a_plan_on_an_item_whose_own_change_merged_is_refused_toward_its_request(pol, reg, released):
    """STK-5227 was planned from a run on STK-4677, an item whose own change (#1858) had merged, and no admission could
    give it out. The plan is refused, nothing filed, and the refusal names the request above it; that request takes
    the same item, and new items still once its own change merged (the control plane's cp/request.py:309-313)."""
    b, led = released, SQLiteLedger()
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})["isError"]      # WX-31
    pass_(pol, reg, b, led, first=True)
    b.tick()
    merge(pol, led, "WX-31", 41, b.clock)
    b.run("WX-31", "t-plan-31", "a-planner")
    sent = len(b.sent)
    r = planner_call(pol, reg, b, {"issue": "WX-31", "items": [ITEMS[1]]}, task="t-plan-31", ledger=led)
    assert refused(r) == ("Refused, nothing filed: WX-31 is an item whose own change merged, and nothing is given out "
                          "under merged work. Plan it on WX-7, which takes new items for work that must land with a "
                          "merged one.")
    assert b.sent[sent:] == [] and "WX-32" not in b.issues
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:2]}, ledger=led)
    assert not r["isError"] and r["structuredContent"]["filed"] == ["WX-32"]
    b.tick()
    merge(pol, led, "WX-7", 42, b.clock)                            # the request's own change merges
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS}, ledger=led)
    assert not r["isError"] and r["structuredContent"]["filed"] == ["WX-33"]


def test_stk_5747_the_watch_marks_a_merged_item_on_the_board_so_a_run_with_no_ledger_refuses_its_plan(pol, reg,
                                                                                                    released):
    """STK-4677 shows `in_review` on the board after its change merged, and a run's replay of the board holds no land
    rows, so `plan` from a run saw nothing merged. The watch marks the item with its merged commit; the run's plan,
    with no ledger, is refused naming the request. A revert clears the mark, and the plan is filed."""
    from mandately.core import closing, engine
    from mandately.core.events import Actor, Event
    b, led = released, SQLiteLedger()
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})["isError"]      # WX-31
    b.issues["WX-31"]["metadata"]["more_lands"] = "true"           # another part lands later: it stays open
    b.say("WX-31", "Another part lands later.")
    pass_(pol, reg, b, led, first=True)
    b.tick()
    merge(pol, led, "WX-31", 41, b.clock)
    pass_(pol, reg, b, led)
    assert b.issues["WX-31"]["status"] != "done"
    assert b.issues["WX-31"]["metadata"][closing.MERGED_MARK] == "0000041"
    marks = len([d for m, p, _, d in b.sent if p.endswith(f"/metadata/{closing.MERGED_MARK}")])
    pass_(pol, reg, b, led)                                         # written once: the row holds it now
    assert len([d for m, p, _, d in b.sent if p.endswith(f"/metadata/{closing.MERGED_MARK}")]) == marks
    b.run("WX-31", "t-plan-31", "a-planner")
    sent = len(b.sent)
    r = planner_call(pol, reg, b, {"issue": "WX-31", "items": [ITEMS[1]]}, task="t-plan-31")    # no ledger: a run's
    assert refused(r) == ("Refused, nothing filed: WX-31 is an item whose own change merged, and nothing is given out "
                          "under merged work. Plan it on WX-7, which takes new items for work that must land with a "
                          "merged one.")
    assert b.sent[sent:] == [] and "WX-32" not in b.issues
    b.tick()
    engine.apply(Event("git", "change.reverted", T0 + timedelta(minutes=b.clock), "wexby/api#41",
                       Actor("agent-claude", "Claude", "agent"),
                       {"repo": "wexby/api", "by": "wexby/api#43", "by_sha": "0000043"}, id="gh:43:reverts:41"),
                 pol, led)
    pass_(pol, reg, b, led)
    assert b.issues["WX-31"]["metadata"][closing.MERGED_MARK] == ""
    r = planner_call(pol, reg, b, {"issue": "WX-31", "items": [ITEMS[1]]}, task="t-plan-31")
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filed"] == ["WX-32"]


def descriptions(b: Board) -> list[dict]:
    return [d for m, _, _, d in b.sent if m == "PUT" and "description" in d]


def test_stk_5737_a_brief_given_with_the_requests_own_key_goes_into_its_description_once(pol, reg, released):
    """STK-5737's brief, given with the request's own key, went nowhere. It is written above the consent block, which
    stays byte for byte, and the same call again writes nothing."""
    b = released
    tail = b.issues["WX-7"]["description"][b.issues["WX-7"]["description"].index("## Consent"):]
    call = {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder",
                                        "brief": "Build the form alone.\n\nCheck its three states."}]}
    r = planner_call(pol, reg, b, call)
    assert not r["isError"], text(r)
    assert r["structuredContent"]["described"] == ["WX-7"] and r["structuredContent"]["filed"] == []
    assert ("It wrote the brief of WX-7 into its description, above the consent block, which it left as it was."
            in text(r))
    assert b.issues["WX-7"]["description"] == ("Move the login page.\n\n## Brief\n\nBuild the form alone.\n\n"
                                               f"Check its three states.\n\n{tools.BRIEF_END}\n\n" + tail)
    assert multica.consent_block(b.issues["WX-7"]["description"]) == CONSENT and len(descriptions(b)) == 1
    r = planner_call(pol, reg, b, call)
    assert not r["isError"] and "described" not in r["structuredContent"] and len(descriptions(b)) == 1


def test_stk_5737_a_sub_issue_named_by_key_takes_its_brief_and_marks_and_a_second_call_writes_nothing(pol, reg,
                                                                                                    released):
    """A keyed sub-issue's brief replaces the `## Brief` section there, the rest kept; its `after`, `after_kind` and
    `waits_on` become its marks, as a filed item's do, and its `after` is on the plan, which dispatch reads. STK-6039:
    an `after` on an issue whose wait comes back to the item, through a request's item or an `after` mark, is refused
    with the chain."""
    b = released
    b.file("Login form", f"Filed by hand.\n\n## Brief\n\nOld words.\n\n## Notes\nKeep me.\n\n## Consent\n{CONSENT}\n",
           {"impact": "C"}, ("member", "u-ann"), key="WX-8", parent="id-WX-7", status="todo")
    b.file("Login copy", "The copy.", {}, ("member", "u-ann"), key="WX-40", status="todo")
    item = {"key": "WX-8", "role": "Builder", "brief": "Mirror the form.", "after": [1, "WX-40"], "after_kind": "code",
            "waits_on": "2099-01-04: Ann's copy"}
    call = {"issue": "WX-7", "items": [ITEMS[0], item]}
    r = planner_call(pol, reg, b, call)
    assert not r["isError"], text(r)
    assert b.issues["WX-8"]["description"] == (f"Filed by hand.\n\n## Brief\n\nMirror the form.\n\n{tools.BRIEF_END}\n\n"
                                               f"## Notes\nKeep me.\n\n## Consent\n{CONSENT}\n")
    assert b.issues["WX-8"]["metadata"] == {"impact": "C", "after": "WX-31, WX-40", "after_kind": "code",
                                            "waiting_on": "2099-01-04: Ann's copy"}
    (plan,) = [d for m, p, _, d in b.sent if m == "POST" and p.endswith("/comments")]
    assert "\n2. WX-8 for Builder, after WX-31, WX-40: Login form\n" in plan["content"]
    sent = len(b.sent)
    r = planner_call(pol, reg, b, call)
    assert not r["isError"] and b.sent[sent:] == []                 # its brief and its marks are there already
    b.file("Login epic", f"The epic.\n\n## Consent\n{CONSENT}\n", {"impact": "C"}, ("member", "u-ann"), key="WX-50",
           status="todo")
    b.say("WX-50", "release")
    b.run("WX-50", "t-plan-50", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-50", "items": [{**ITEMS[2], "after": ["WX-8"]}]}, task="t-plan-50")
    (fn,) = r["structuredContent"]["filed"]
    b.file("Login check", "The check.", {"after": "WX-7"}, ("member", "u-ann"), key="WX-51", status="todo")
    for items, chain in (([ITEMS[0], {**item, "after": [1, "WX-50"]}], f"2 waits on WX-50, which waits back on it: "
                                                                       f"WX-8 -> WX-50 -> {fn} -> WX-8."),
                         ([{**ITEMS[1], "after": ["WX-51"]}], "1 waits on WX-51, which waits back on it: item 1 -> "
                                                              "WX-51 -> WX-7.")):
        assert refused(planner_call(pol, reg, b, {**call, "items": items})) == (
            f"Refused, nothing filed: item {chain} Name in `after` the item it waits on, never work that waits on it.")


def test_stk_5739_a_brief_with_its_own_headings_is_replaced_whole_and_the_sections_after_it_stay_once(pol, reg,
                                                                                                    released):
    """The review of STK-5739: a brief with its own `##` headings, replaced by another, left its later sections under
    the new one, as the section ended at its first heading. The section the tool writes ends with its own line, so a
    replace removes exactly it: the next brief alone is there, `## Filed by Mandately` after it stays once, and the
    consent block is byte for byte. A `## Brief` written by hand, as STK-5739's, ends at its next heading."""
    b = released
    b.file("Login form", "Filed by hand.\n\n## Brief\n\nFirst words, by hand.\n\n## Filed by Mandately\n\nFrom an escape."
           f"\n\n## Consent\n{CONSENT}\n",
           {"impact": "C"}, ("member", "u-ann"), key="WX-8", parent="id-WX-7", status="todo")
    tail = f"## Consent\n{CONSENT}\n"

    def brief(words: str) -> str:
        assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": [
            {"key": "WX-8", "role": "Builder", "brief": words}]})["isError"]
        return b.issues["WX-8"]["description"]

    old = brief("Old goal.\n\n## Why\n\nOld why.\n\n## Change\n\nOld change.")
    assert old == ("Filed by hand.\n\n## Brief\n\nOld goal.\n\n## Why\n\nOld why.\n\n## Change\n\nOld change.\n\n"
                   f"{tools.BRIEF_END}\n\n## Filed by Mandately\n\nFrom an escape.\n\n" + tail)
    new = brief("New goal.\n\n## Why\n\nNew why.")
    assert new == (f"Filed by hand.\n\n## Brief\n\nNew goal.\n\n## Why\n\nNew why.\n\n{tools.BRIEF_END}\n\n"
                   "## Filed by Mandately\n\nFrom an escape.\n\n" + tail)
    assert new.count("## Filed by Mandately") == new.count("## Brief") == new.count(tools.BRIEF_END) == 1
    assert "Old" not in new and new.endswith(tail) and multica.consent_block(new) == CONSENT
    shorter = brief("New goal.")                                    # a brief inside the one there is still new
    assert shorter == f"Filed by hand.\n\n## Brief\n\nNew goal.\n\n{tools.BRIEF_END}\n\n" + new.split(
        f"{tools.BRIEF_END}\n\n", 1)[1] and len(descriptions(b)) == 3
    assert brief("New goal.") == shorter and len(descriptions(b)) == 3  # and the same one again writes nothing


def test_stk_5737_a_brief_the_board_does_not_write_goes_under_its_item_in_the_plan(pol, reg, released, monkeypatch):
    def no(self, ref, text, title=None):
        raise NotImplementedError("this board writes no description")
    monkeypatch.setattr(multica.MulticaBoard, "set_description", no)
    b = released
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder",
                                                               "brief": "Build the form alone."}]})
    assert not r["isError"] and r["structuredContent"]["brief_in_plan"] == ["WX-7"]
    assert ("The board did not write WX-7's description (this board writes no description), so its brief is under "
            "it in the plan comment.") in text(r)
    (plan,) = [d["content"] for m, p, _, d in b.sent if m == "POST" and p.endswith("/comments")]
    assert plan.startswith("Plan for WX-7, in order:\n1. WX-7 for Builder: WX-7\n   > Build the form alone.\n\n")
    assert plans.parse(plan) == ("WX-7", [plans.Item("WX-7", "WX-7", "Builder", 1)])
    assert b.issues["WX-7"]["description"].startswith("Move the login page.\n\n## Consent")


# --- the pieces ------------------------------------------------------------------------------------------------------
def test_a_plan_comment_reads_back_whatever_the_board_made_of_its_keys():
    body = plans.text("WX-7", [plans.Item("WX-31", "A: b, c", "Chief of staff", 1),
                               plans.Item("WX-32", "D", "Builder", 2, ("WX-31",))])
    linked = body.replace("WX-31", "[WX-31](mention://issue/id-WX-31)")
    assert plans.parse(body) == plans.parse(linked) == ("WX-7", [
        plans.Item("WX-31", "A: b, c", "Chief of staff", 1), plans.Item("WX-32", "D", "Builder", 2, ("WX-31",))])
    assert plans.parse(body.removesuffix(plans.MARK) + "Planned by hand.") is None
    assert plans.parse("Plan for WX-7, in order:\n\n" + plans.MARK) is None


def test_assign_moves_an_item_out_of_backlog_in_the_same_write_and_leaves_a_todo_one_as_it_is(released):
    b = released
    for key, status in (("WX-31", "backlog"), ("WX-32", "todo")):
        b.file(f"Item {key}", "x", {}, ("member", "u-ann"), key=key, parent="id-WX-7", status=status)
    board = connect(b, "mul_mand")
    board.assign("WX-31", "multica-agent:a-builder")
    board.assign("WX-32", "multica-agent:a-tester")
    assert assigned(b) == [("WX-31", "a-builder", "todo"), ("WX-32", "a-tester", None)]
    with pytest.raises(ValueError, match="not an agent of this workspace"):
        board.assign("WX-32", "multica-agent:a-nobody")
    with pytest.raises(WritesOff):
        connect(b, "mul_mand", writes=False).assign("WX-32", "multica-agent:a-tester")


def test_both_packs_load_and_carry_their_capacity():
    assert all(r.capacity is None for r in roles.pack())       # the default pack keeps its values
    private_pack()
    assert {r.name: r.slots for r in own_roles() if r.takes_items} == {
        "Builder Azure": 1, "Chief of staff": 1, "Conductor": 1, "Lander": 2, "Planner": 1, "Runner": 1, "Scout": 1}
    assert {r.name: r.capacity for r in own_roles() if r.capacity} == {
        "Lander": 2, "Planner": 1, "Runner": 1, "Scout": 1}


def test_a_key_a_plan_lists_from_another_issue_is_never_given(pol, reg, released):
    """Only a sub-issue of the request is given under its plan: a key typed or copied from elsewhere is reported in
    `unassigned`, and the hold read is the item's own lineage, never the request's."""
    b, led = released, SQLiteLedger()
    b.file("Another request", "x", {"impact": "C"}, ("member", "u-ann"), key="WX-8", status="todo")
    b.say("WX-8", "release")
    b.file("Mine", "x", {}, ("member", "u-ann"), key="WX-31", parent="id-WX-7", status="todo")
    b.file("Loose", "x", {}, ("member", "u-ann"), key="WX-40", status="todo")
    b.file("Theirs", "x", {}, ("member", "u-ann"), key="WX-41", parent="id-WX-8", status="todo")
    b.say("WX-7", plans.text("WX-7", [plans.Item("WX-40", "Loose", "Builder", 1),
                                      plans.Item("WX-41", "Theirs", "Tester", 2),
                                      plans.Item("WX-31", "Mine", "Builder", 3)]), ("agent", "a-planner"))
    res = pass_(pol, reg, b, led, first=True)
    assert [i.key for i in plans.items(led.get("board:WX-7"))] == ["WX-40", "WX-41", "WX-31"]
    assert assigned(b) == [("WX-31", "a-builder", None)]
    assert res.unassigned == ["WX-40: it is under no issue, not WX-7, so WX-7's plan does not give it",
                              "WX-41: it is under WX-8, not WX-7, so WX-7's plan does not give it"]
    assert not any(t.rule == dispatch.RULE for k in ("WX-40", "WX-41") for t in led.transitions(f"board:{k}"))


def _no_plan_comment(board: Board, times: int = 1) -> None:
    """The board refuses the next `times` comments on WX-7, after the items are filed."""
    real, left = board._write, [times]           # over any other fault the test set

    def refuse(method, parts, data, by):
        if parts[3:4] == ["comments"] and parts[2] == "WX-7" and left[0]:
            left[0] -= 1
            raise RuntimeError("the board is down")
        return real(method, parts, data, by)
    board._write = refuse


def filed_issues(board: Board) -> int:
    """How many issues the board holds under WX-7."""
    return len([i for i in board.issues.values() if i["parent_issue_id"] == "id-WX-7"])


def test_a_plan_comment_the_board_refuses_names_every_filed_key_and_a_second_call_files_none_twice(pol, reg, released):
    b, led = released, SQLiteLedger()
    _no_plan_comment(b)
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    why = refused(r).split("plan comment on WX-7 (", 1)[1].split("). ", 1)[0]
    assert "the board is down" in why
    assert text(r) == (
        f"Refused after 3 filed: the board did not take the plan comment on WX-7 ({why}). WX-31, WX-32, WX-33 are "
        "under WX-7 but on no plan, so no agent gets them. Call `plan` again with the same items and `filed` as "
        "[WX-31, WX-32, WX-33]. It files none of them twice, then posts the plan.")
    assert filed_issues(b) == 3
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == []                                  # on no plan: nobody gets them yet

    # without `filed`, a second call would file them again: so the refusal names them, and the call passes them back
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS, "filed": ["WX-31", "wx-32", "WX-33"]})
    assert not r["isError"], text(r)
    assert filed_issues(b) == 3                               # none filed twice
    assert (r["structuredContent"]["filed"], r["structuredContent"]["found"]) == ([], ["WX-31", "WX-32", "WX-33"])
    assert text(r).startswith("The plan is on WX-7. WX-31, WX-32, WX-33 were filed by an earlier call. The watch")
    assert pass_(pol, reg, b, led).assigned == 2              # the plan counts, and the items go to their agents


def test_a_board_that_stops_part_way_and_refuses_the_plan_comment_too(pol, reg, released):
    real = Board._write

    def flaky(self, method, parts, data, by):
        if parts == ["api", "issues"] and method == "POST" and self.n == 32:
            raise RuntimeError("the board is down")
        return real(self, method, parts, data, by)
    released._write = flaky.__get__(released)
    _no_plan_comment(released)
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS})
    first, second = refused(r).split("(", 2)[1:]
    assert text(r) == (
        f"Refused after 2 filed: the board did not file item 3 ({first.split(')', 1)[0]}), nor take the plan comment "
        f"on WX-7 ({second.split(')', 1)[0]}). WX-31, WX-32 are under WX-7 but on no plan, so no agent gets them. "
        "Call `plan` again with the same items and `filed` as [WX-31, WX-32]. It files none of them twice, files the "
        "rest, then posts the plan.")
    released._write = real.__get__(released)
    assert filed_issues(released) == 2
    r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS, "filed": ["WX-31", "WX-32"]})
    assert not r["isError"], text(r)
    assert (r["structuredContent"]["filed"], r["structuredContent"]["found"]) == (["WX-33"], ["WX-31", "WX-32"])
    assert text(r).startswith("Filed WX-33 for Builder under WX-7, and the plan is on WX-7. WX-31, WX-32 were filed "
                              "by an earlier call.")
    assert filed_issues(released) == 3


def test_filed_takes_only_a_sub_issue_of_the_request_with_one_of_the_items_titles(pol, reg, released):
    released.file("Loose", "x", {}, ("member", "u-ann"), key="WX-40", status="todo")
    released.file("Something else", "x", {}, ("member", "u-ann"), key="WX-41", parent="id-WX-7", status="todo")
    for k in ("WX-40", "WX-41", "WX-99"):
        assert refused(planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS, "filed": [k]})) == (
            f"Refused, nothing filed: {k} is no sub-issue of WX-7 with the title of one of these items. Name in "
            "`filed` only the keys a refused `plan` call gave you.")
    assert not [m for m, *_ in released.sent]


# --- admission by the selection rows (STK-2986) ---------------------------------------------------------------------
# The rows a team's selection.yml holds for admission, as the operating team's pack writes them (A1 to A16; that pack is private,
# so these tests carry their own copy). Every other table catches all, which the live admission never reads.
ADMIT_ROWS = yaml.safe_load("""
admission:
  - {when: [human_task], then: skip, why: "A1: a task for a person"}
  - {when: [host_session], then: skip, why: "A2: host-session work waits for a session"}
  - {when: [shipper_train], then: skip, why: "A3: a train is the shipper's"}
  - {when: ["not released"], then: skip, why: "A4: not released"}
  - {when: [running, ops_held], then: skip, why: "A5: the Ops agent"}
  - {when: [running, holder_counted], then: skip, why: "A5: its lineage is counted already"}
  - {when: [running, lineage_waits], then: freed, why: "A6: its lineage waits on no agent"}
  - {when: [running], then: slot, why: "A7: released work an agent holds takes a slot"}
  - {when: [awaits_admission, holder_self, "not after_holds", "not parked", candidate], then: candidate,
     why: "A8: released, its own release, nothing before it and no date to come"}
  - {when: [], then: skip, why: "A8: nothing to admit"}
candidate:
  - {when: [no_row], then: candidate, why: "A9: no row yet"}
  - {when: ["not request_row", row_released], then: skip, why: "A9: its parent carries it"}
  - {when: ["not request_row"], then: candidate, why: "A9: past its release"}
  - {when: ["not row_filed", past_admission], then: skip, why: "A9: the lifecycle no longer admits it"}
  - {when: [row_waits], then: skip, why: "A9: its own row waits"}
  - {when: [], then: candidate, why: "A9: may be admitted"}
admit:
  - {when: [holds_slot], then: skip, why: "A12: it holds a slot already"}
  - {when: [expedite, mode_stop], then: skip, why: "A13: no expedite in stop"}
  - {when: [expedite, mode_limit], then: skip, why: "A13: no expedite under the lead seat's limit"}
  - {when: [expedite, expedite_full], then: skip, why: "A13: `expedite_limit` reached"}
  - {when: [expedite], then: admit, why: "A13: expedite runs outside WIP and the windows"}
  - {when: [lower_blocked], then: block, why: "A14: a lower class never jumps a waiting higher one"}
  - {when: ["not mode_run"], then: block, why: "A14: the squad is not in run"}
  - {when: ["not window_open"], then: block, why: "A14: outside the windows"}
  - {when: [wip_full], then: block, why: "A14: every WIP slot is held"}
  - {when: [share_full], then: hold, why: "A15: harness work at its split cap while product work waits"}
  - {when: [], then: admit, why: "A14: a slot is free"}
class:
  - {when: [lineage_class], then: lineage_class, why: "A16: metadata `class` on it or above it"}
  - {when: [rule_class], then: rule_class, why: "A16: the class of the `unasked` rule that releases it"}
  - {when: [evaluate_title], then: intangible, why: "A16: an evaluation"}
  - {when: [due_date], then: fixed_date, why: "A16: a due date"}
  - {when: [], then: standard, why: "A16: the default"}
order:
  admission: [class, research_last, due_date, released_at, release_pos]
  auto_candidates: [oldest]
  auto_release: [project_released_longest_ago, oldest]
""")


def selecting(rules: Path, params: dict | None, capacity: int = 9) -> tuple[policy.PolicySet, list[roles.Role]]:
    """The team's rules with a selection.yml of ADMIT_ROWS and these `params` (None: no file), each role taking
    `capacity` items at once, so the admission's WIP is what holds work back."""
    for name in ("Builder", "Tester"):
        (rules / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name).replace("capacity: 1",
                                                                                           f"capacity: {capacity}"))
    if params is not None:
        rows = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
                for t, spec in selection.TABLES.items()}
        (rules / "selection.yml").write_text(yaml.safe_dump({**rows, **ADMIT_ROWS, "params": params}, sort_keys=False))
    return policy.load(rules), roles.load(rules)


def request(pol, reg, b: Board, title: str, metadata: dict | None = None) -> str:
    """A released request with its Planner's run, planned into one item for the Builder."""
    key = b.file(title, f"{title}.\n\n## Consent\n{CONSENT}\n", {"impact": "C", **(metadata or {})},
                 ("member", "u-ann"), status="todo")
    b.say(key, "release")
    b.run(key, f"t-plan-{key}", "a-planner")
    r = planner_call(pol, reg, b, {"issue": key, "items": [{"title": f"{title}: build it", "brief": "Build it.",
                                                            "role": "Builder"}]}, task=f"t-plan-{key}")
    assert not r["isError"], text(r)
    return key


def items_of(b: Board, key: str) -> list[str]:
    return [k for k, i in b.issues.items() if i["parent_issue_id"] == f"id-{key}"]


def given(b: Board, key: str) -> bool:
    """Was an item of request `key` given to an agent?"""
    return any(k in items_of(b, key) for k, _, _ in assigned(b))


def admitted(led: SQLiteLedger, key: str) -> list[tuple[str, str]]:
    """The admission decisions recorded on request `key`: (rule, reason)."""
    return [(t.rule, t.reason) for t in led.transitions(f"board:{key}") if t.rule.startswith(selection.ADMIT)]


def test_without_selection_yml_dispatch_gives_what_it_gave_before(rules, released):
    pol, reg = selecting(rules, None)
    assert pol.selection is None
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert given(b, "WX-7") and given(b, second)                # no WIP: both start
    assert not any(t.rule.startswith(selection.ADMIT) for t in led.transitions())
    assert all("admission" not in r.data for r in led.rows(kind="request"))


def test_wip_holds_a_second_request_until_the_first_closes_and_the_decision_is_recorded_once(rules, released):
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert given(b, "WX-7") and not given(b, second)
    assert admitted(led, "WX-7") == [("selection.admit.admit", "Admitted WX-7, class standard: A14: a slot is free.")]
    assert admitted(led, second) == [("selection.admit.block", "Not admitted (`block`): A14: every WIP slot is held.")]
    pass_(pol, reg, b, led)
    assert len(admitted(led, second)) == 1 and not given(b, second)     # nothing changed: nothing recorded again
    b.move("WX-7", "done")
    pass_(pol, reg, b, led)
    assert given(b, second) and admitted(led, second)[-1][0] == "selection.admit.admit"


def passed_over(led: SQLiteLedger, key: str) -> list[str]:
    """Why passes gave the items of request `key` to nobody, as their rows recorded it, oldest first."""
    return [t.reason for k in plans.items(led.get(f"board:{key}")) for t in led.transitions(f"board:{k.key}")
            if t.rule == dispatch.WAITS_RULE]


def test_an_item_a_pass_passes_over_says_why_on_its_row_once_per_reason(rules, released):
    """STK-3859: STK-3700 sat admitted and unassigned 22 hours while newer items were given out, and no pass said why:
    `gate` and `shut_why` returned "" for most of their reasons, and `run` reported nothing for "". Its time limit's wake,
    its ask and `mand health` read the reason its row keeps."""
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert passed_over(led, second) == [f"Not given out: its request {second} is not admitted now: A14: every WIP slot "
                                        "is held (selection.yml `admit`)."]                   # once, though two passes
    (item,) = plans.items(led.get(f"board:{second}"))
    assert led.get(f"board:{item.key}").data[dispatch.PASSED_OVER]["why"].startswith(f"its request {second} is not")
    b.move("WX-7", "done")
    pass_(pol, reg, b, led)
    assert given(b, second) and dispatch.PASSED_OVER not in led.get(f"board:{item.key}").data   # given: no wait left


def test_a_request_that_gave_its_slot_up_says_what_its_work_waits_on_and_host_work_is_never_passed_over(pol,
                                                                                                         monkeypatch):
    """Live after mandately#421 installed (2026-11-19 18:42Z): STK-3904 read "its request STK-3903 is not admitted
    now: A14: a slot is free", the admission that had stood before STK-3903 gave its slot up (`freed`: its item waits
    on STK-3927); and STK-3335, host-session work, was "passed over" though no agent takes it."""
    from mandately.core.ledger import Row
    monkeypatch.setattr(dispatch, "ready", lambda *a, **k: True)
    req = Row("board:WX-7", "request", "building", T0, T0, data={
        "admission": {"verdict": "admit", "why": "A14: a slot is free", "table": "admit"},
        "freed": {"wait": "every sub-issue waits: WX-31 (after WX-40)"}})
    levers = control.Levers()
    said = dispatch.shut_why(req, pol, SQLiteLedger(), T0, levers, admitted=set())
    assert said == "its request WX-7 is not admitted now: it gave its slot up (every sub-issue waits: WX-31 (after WX-40))"
    req.data.pop("freed")                                       # an admit that stands names no reason
    assert dispatch.shut_why(req, pol, SQLiteLedger(), T0, levers, admitted=set()) == "its request WX-7 is not admitted now"
    host = Row("board:WX-8", "request", "built", T0, T0, data={"route": {"kind": "host"}, "parent": "WX-7"})
    assert not dispatch.waiting(host, pol, SQLiteLedger())


def test_an_item_whose_agent_has_no_free_slot_says_so_on_its_row(rules, released):
    pol, reg = selecting(rules, {"wip": 5}, capacity=1)
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert passed_over(led, second) == ["Not given out: its agent has no free slot."]


def test_expedite_runs_outside_wip_up_to_its_limit_and_wip_is_never_exceeded(rules, released):
    pol, reg = selecting(rules, {"wip": 1, "expedite_limit": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    first = request(pol, reg, b, "Prod is down", {"class": "expedite"})
    again = request(pol, reg, b, "Prod is down again", {"class": "expedite"})
    later = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert [given(b, k) for k in ("WX-7", first, again, later)] == [True, True, False, False]
    assert admitted(led, first)[0][1] == "Admitted {}, class expedite: A13: expedite runs outside WIP and the " \
                                         "windows.".format(first)
    assert admitted(led, again) == [("selection.admit.skip", "Not admitted (`skip`): A13: `expedite_limit` reached.")]
    assert admitted(led, later)[0][0] == "selection.admit.block"
    held = [r for r in led.rows(kind="request") if dispatch.holds_slot(r, led)]
    assert sum(1 for r in held if r.data["admission"]["class"] != "expedite") == 1      # WIP 1, expedite beside it


def test_outside_the_windows_only_expedite_starts(rules, released):
    # T0 is Monday 16 November 2026, 10:00 in Amsterdam: the one window is the weekend
    pol, reg = selecting(rules, {"timezone": "Europe/Amsterdam", "wip": 5,
                                 "windows": [{"days": "weekends", "from": "00:00", "to": "24:00"}]})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    urgent = request(pol, reg, b, "Prod is down", {"class": "expedite"})
    pass_(pol, reg, b, led, first=True)
    assert given(b, urgent) and not given(b, "WX-7")
    assert admitted(led, "WX-7")[0][1] == "Not admitted (`block`): A14: outside the windows."


def test_harness_work_at_its_split_cap_waits_while_product_work_starts(rules, released):
    pol, reg = selecting(rules, {"wip": 2, "split": "50/50"})
    b, led = released, SQLiteLedger()
    b.issues["WX-7"]["metadata"]["type"] = "harness"
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    harness = request(pol, reg, b, "Tidy the CI", {"type": "harness"})
    product = request(pol, reg, b, "Signup page", {"type": "product"})
    pass_(pol, reg, b, led, first=True)
    assert [given(b, k) for k in ("WX-7", harness, product)] == [True, False, True]
    assert admitted(led, harness)[0] == ("selection.admit.hold", "Not admitted (`hold`): A15: harness work at its "
                                                                 "split cap while product work waits.")


def test_a_higher_class_takes_its_agents_next_free_slot_before_older_work(rules, released):
    """Items are given in the admission's order (selection.yml `order.admission`, class first), not plan order: a
    fixed-date request admitted while its agent was full takes the agent's next free slot ahead of an older standard
    one (STK-4907 on 2026-12-04: the Lander's freed slots went to two older standard requests; an expedite one now
    waits for no slot at all, below)."""
    pol, reg = selecting(rules, {"wip": 5}, capacity=1)
    b, led = released, SQLiteLedger()
    b.run("WX-7", "t-busy", "a-builder")                            # the Builder's one slot, on other work
    older = request(pol, reg, b, "Signup page")
    dated = request(pol, reg, b, "Year-end report", {"class": "fixed_date"})
    pass_(pol, reg, b, led, first=True)
    assert [admitted(led, k)[0][1].split(": ", 1)[0] for k in (older, dated)] == \
        [f"Admitted {older}, class standard", f"Admitted {dated}, class fixed_date"]
    assert not given(b, older) and not given(b, dated)              # admitted, the agent full
    b.run("WX-7", "t-busy", "a-builder", done=True)
    pass_(pol, reg, b, led)
    assert [given(b, k) for k in (older, dated)] == [False, True]


def test_an_expedite_item_goes_to_a_full_agent_one_at_a_time(rules, released):
    """An item of a request admitted as expedite waits for no free slot, as it waits for no WIP (STK-4907 on 2026-12-04:
    admitted expedite at 19:08, given out at 21:03, after two `capacity` words, while runs woken on work the Lander
    already held refilled its slots): it goes to its full agent, one such item at a time. A standard request still
    waits for a free slot."""
    pol, reg = selecting(rules, {"wip": 5, "expedite_limit": 1}, capacity=1)
    b, led = released, SQLiteLedger()
    b.run("WX-7", "t-busy", "a-builder")                            # the Builder's one slot, on other work
    older = request(pol, reg, b, "Signup page")
    urgent = b.file("Prod is down", f"Prod is down.\n\n## Consent\n{CONSENT}\n", {"impact": "C", "class": "expedite"},
                    ("member", "u-ann"), status="todo")
    b.say(urgent, "release")
    b.run(urgent, f"t-plan-{urgent}", "a-planner")
    r = planner_call(pol, reg, b, {"issue": urgent, "items": [
        {"title": "Roll it back", "brief": "Roll back the release.", "role": "Builder"},
        {"title": "Find the cause", "brief": "Find what broke.", "role": "Builder"}]}, task=f"t-plan-{urgent}")
    assert not r["isError"], text(r)
    pass_(pol, reg, b, led, first=True)
    gone = [k for k, _, _ in assigned(b) if k in items_of(b, urgent)]
    assert len(gone) == 1 and not given(b, older)                   # past the full Builder, one at a time
    assert passed_over(led, older) == ["Not given out: its agent has no free slot."]
    assert any(t.reason.endswith("2 of 1 at once, expedite past its slots.") for t in led.transitions(f"board:{gone[0]}"))


def test_an_admitted_request_still_waits_for_a_free_agent(rules, released):
    pol, reg = selecting(rules, {"wip": 5}, capacity=1)
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert admitted(led, second)[0][0] == "selection.admit.admit" and not given(b, second)   # the Builder's one slot
    assert given(b, "WX-7")


def test_a_row_that_needs_a_fact_mandately_cannot_read_admits_nothing_and_health_names_it(rules, released):
    # an `unasked` rule matches WX-7's project and title, and the board names no filer for it: its class is not known,
    # so it is held, never admitted
    pol, reg = selecting(rules, {"unasked": [{"project": "Internal product", "title_prefix": "Login",
                                              "class": "expedite", "creator": ANN}]})
    b, led = released, SQLiteLedger()
    b.issues["WX-7"]["creator_id"] = None
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert not given(b, "WX-7")
    assert admitted(led, "WX-7") == [("selection.admit.not_compared", "WX-7 waits: the row \"A16: the class of the "
                                      "`unasked` rule that releases it\" needs rule_class, which Mandately "
                                      "cannot read, so nothing admits it.")]
    (f,) = [f for f in health.check(pol, led, T0 + timedelta(hours=1), T0) if f.kind == "held_admissions"]
    assert f.units == ["board:WX-7"] and f.data["held"][0]["unknown"] == ["rule_class"]


# --- a slot freed while the work waits on no agent, and taken back (STK-3003, A6) ------------------------------------
ASK = ("ASK (decide): Widen the scope to docs/?\nThe login page has a docs page.\n\nOptions:\n- `widen`: the docs page "
       "changes too (recommended)\n- `narrow`: it stays\n\nIf no answer: docs/ stays as it is.\nReply: `widen` or "
       "`narrow`.\n\n" + asks.TOOL_MARK)
# the same ask about the request's one item WX-31: an ask on a request with open work counts through that work, and
# one whose question names an item alone is that item's wait (core.selection `row_wait`, STK-5505)
ASK_ITEM = ASK.replace("Widen the scope", "WX-31: widen the scope", 1)


def slot_moves(led: SQLiteLedger, key: str) -> list[str]:
    """The admission moves recorded on request `key`, by rule: admitted, blocked, freed, taken back."""
    return [t.rule.removeprefix(selection.ADMIT + ".") for t in led.transitions(f"board:{key}")
            if t.rule.startswith(selection.ADMIT)]


def test_a_request_parked_on_an_ask_frees_its_slot_and_takes_it_back_when_one_is_free(rules, released):
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert given(b, "WX-7") and not given(b, second)

    b.say("WX-7", ASK_ITEM, by=("agent", "a-builder"))    # the Builder asks Ann about WX-31: WX-7 waits on a person
    pass_(pol, reg, b, led)
    assert given(b, second)                               # WIP 1, and the next admitted request starts
    assert slot_moves(led, "WX-7") == ["admit", "freed"] and slot_moves(led, second) == ["block", "admit"]
    (freed,) = [t for t in led.transitions("board:WX-7") if t.rule == selection.FREED]
    assert freed.reason == (f"WX-7 gives its slot up while its work waits on no agent (every sub-issue waits: WX-31 "
                            f"(an ask to {ANN})): A6: its lineage waits on no agent.")
    assert not dispatch.holds_slot(led.get("board:WX-7"), led)
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]   # recorded once

    b.say("WX-7", "widen")                                # answered: WX-7 waits on an agent again, and on a slot
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "block"] and dispatch.holds_slot(led.get(f"board:{second}"),
                                                                                           led)
    assert not dispatch.holds_slot(led.get("board:WX-7"), led)    # it never pushes the request that took it out

    b.move(second, "done")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "block", "retake"]
    (back,) = [t for t in led.transitions("board:WX-7") if t.rule == selection.RETAKE]
    assert back.reason == "WX-7 takes its slot back, class standard: A14: a slot is free."
    row = led.get("board:WX-7")
    assert dispatch.holds_slot(row, led) and "freed" not in row.data and row.data["admission"]["verdict"] == "admit"


def test_a_request_frees_its_slot_only_once_every_open_item_waits(rules, released):
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:2]})
    pass_(pol, reg, b, led, first=True)
    b.say("WX-31", ASK, by=("agent", "a-builder"))       # one item waits on Ann, the Tester's is still with its agent
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit"]
    b.move("WX-32", "done", ("agent", "a-tester"))
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == f"every sub-issue waits: WX-31 (an ask to {ANN})"


def test_stk_3449_a_request_waiting_out_its_quiet_time_holds_no_slot(rules, released):
    """A request stays open for the quiet time after its last item closed (lifecycle.yml `landing.quiet_min`), and
    no agent acts on it then: it gives its slot up, as work that waits on a person does, so the 120 minutes cost the
    team no slot. Once the time has passed it waits on an agent again (the one who judges work that did not land)."""
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert given(b, "WX-7") and not given(b, second)
    b.move("WX-31", "done")                               # Ann closes its one item
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").closed is None and slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == ("every sub-issue is closed, and it stays open 120 min "
                                                           "after the last")
    assert given(b, second)                               # WIP 1: the next request starts inside the quiet time
    b.tick(125)
    now = T0 + timedelta(minutes=b.clock)
    assert selection.lineage_wait("WX-7", now, pol, led) is None


@pytest.mark.parametrize("step", ["planned", "asked", "answered"])
def test_the_comparison_and_the_slot_count_read_one_wait(rules, released, step):
    # one set of inputs through both callers: the `lineage_waits` fact the watch's comparison reads, and the slot count
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    if step != "planned":
        b.say("WX-7", ASK_ITEM, by=("agent", "a-builder"))
    if step == "answered":
        b.say("WX-7", "widen")
    pass_(pol, reg, b, led)
    now = T0 + timedelta(minutes=b.clock)
    fact = selection.issue_facts("WX-7", now, pol, led, pol.selection["params"])["lineage_waits"]()
    assert "lineage_waits" not in selection.CONTROL_PLANE_ONLY
    assert fact == selection.lineage_wait("WX-7", now, pol, led)
    assert bool(fact) == (step == "asked") == (dispatch._holding("WX-7", pol, led, now)[0] == "freed") == \
        (not dispatch.holds_slot(led.get("board:WX-7"), led))


def test_a_run_with_no_end_past_its_limit_frees_its_agents_slot_once(rules, reg, released):
    """A run whose end the board never reported holds its agent's slot until its `run` state's limit ends it on the
    ledger (core.timeouts `end`, STK-3284); the agent's next item is then given, once."""
    life = (rules / "lifecycle.yml").read_text()
    life = life.replace("    started: {category: started}", "    started: {timeout_h: 4, close_to: lost}", 1)
    life = life.replace("    cancelled: {terminal: true, category: cancelled}\n  events:\n    run.started",
                        "    cancelled: {terminal: true, category: cancelled}\n    lost: {terminal: true}\n  events:\n    run.started", 1)
    (rules / "lifecycle.yml").write_text(life)
    pol, b, led = policy.load(rules), released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")                 # its end never comes
    assert pass_(pol, reg, b, led).assigned == 0
    b.tick(200)
    assert pass_(pol, reg, b, led).assigned == 0        # within its limit, the run holds the Builder's slot
    b.tick(60)
    res = pass_(pol, reg, b, led)                       # past it: ended on the ledger, the slot is free
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    assert (run.state, run.outcome) == ("lost", "lost") and run.closed is not None
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)
    assert pass_(pol, reg, b, led).assigned == 0 and len(assigned(b)) == 3
    assert len([t for t in led.transitions(run.id) if t.event.endswith("#timeout.close")]) == 1   # ended once


# --- every run end is recorded (STK-3398) ----------------------------------------------------------------------------
class Quiet(FakeBoard):
    """A board with nothing to say: a pass on it runs only the ledger's own time limits."""
    name = "quiet"
    writes = False                      # it has no write of its own


def test_a_run_that_outlives_its_issues_last_change_frees_its_agents_slot_when_it_ends(pol, reg, released):
    """STK-3398: a Lander works on for minutes after its last comment, and a run's end changes nothing on its issue.
    Read through the issues that changed, 11 of its runs in a day ended on the board and stayed `started` on the
    ledger, each holding a slot: with 3 held and a capacity of 2 it was given nothing from 07:42Z to 10:04Z on
    2026-11-13, and again in the afternoon. The run is read from its agent's runs: its start and its end are each
    recorded by the pass after it, whatever the issue did."""
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")                 # started: nothing on the issue says so
    assert pass_(pol, reg, b, led).assigned == 0
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    assert (run.state, run.closed) == ("started", None)
    b.say("WX-31", "The form is mirrored; pushing it now.", ("agent", "a-builder"))    # its last comment
    assert pass_(pol, reg, b, led).assigned == 0        # the pass that reads the comment: the run is still going
    changed = b.issues["WX-31"]["updated_at"]
    b.tick(4)
    assert pass_(pol, reg, b, led).assigned == 0        # the passes in between: nothing changed, the run goes on
    b.tick(3)
    b.run("WX-31", "t-b1", "a-builder", done=True)      # it ends 8 minutes after its last comment
    assert b.issues["WX-31"]["updated_at"] == changed   # and the issue is as it was
    ended = T0 + timedelta(minutes=b.clock)
    res = pass_(pol, reg, b, led)
    run = led.get(run.id)
    assert (run.state, run.outcome, run.closed) == ("done", "done", ended)
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)       # its slot is free


def test_an_end_no_pass_read_is_recorded_by_the_next_pass_at_the_time_it_ended(pol, reg, released):
    """The stack on 2026-11-13: three Lander runs `started` on the ledger at 16:22Z that the board had ended at
    13:00:16Z (STK-3353), 14:03:11Z (STK-3359) and 14:46:29Z (STK-3235), every pass's window long past them. Each pass
    asks the board for the end of every run the ledger holds with none (the control plane recorded each pass what a
    listed run still lacked, cp/intake.py `run_rows`): it is recorded once, at the time the run ended."""
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")
    pass_(pol, reg, b, led)
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    b.run("WX-31", "t-b1", "a-builder", done=True)
    ended = T0 + timedelta(minutes=b.clock)
    b.tick(180)
    led.set_cursor("watch:board", T0 + timedelta(minutes=b.clock))     # three hours of passes that did not read it
    assert led.get(run.id).closed is None
    res = pass_(pol, reg, b, led)
    row = led.get(run.id)
    assert (row.state, row.closed, row.data["outcome"]) == ("done", ended, "ok")
    (end,) = [t for t in led.transitions(run.id) if t.event == "multica:run:t-b1:finished"]
    assert end.at == ended
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)
    pass_(pol, reg, b, led)
    assert len([t for t in led.transitions(run.id) if t.event == "multica:run:t-b1:finished"]) == 1    # once


def test_a_run_the_time_limit_ended_still_gets_the_end_the_board_gives(rules, reg, released):
    """Ten runs the 4-hour limit ended on 2026-11-13 had finished on the board hours before, and none took its end:
    their minutes, usage and error stayed unrecorded. A run the limit ended is asked for with the open ones. The
    limit's close stays (core.timeouts), and the end is recorded once."""
    life = (rules / "lifecycle.yml").read_text()
    life = life.replace("    started: {category: started}", "    started: {timeout_h: 4, close_to: lost}", 1)
    life = life.replace("    cancelled: {terminal: true, category: cancelled}\n  events:\n    run.started",
                        "    cancelled: {terminal: true, category: cancelled}\n    lost: {terminal: true}\n  events:\n    run.started", 1)
    (rules / "lifecycle.yml").write_text(life)
    pol, b, led = policy.load(rules), released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")
    pass_(pol, reg, b, led)
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.runs["WX-31"][-1]["usage"] = [{"provider": "claude", "model": "claude-big", "input_tokens": 12,
                                     "output_tokens": 3400, "cache_read_tokens": 0, "cache_write_tokens": 0}]
    ended = T0 + timedelta(minutes=b.clock)
    b.tick(300)
    led.set_cursor("watch:board", T0 + timedelta(minutes=b.clock))
    watch.run_once(pol, led, Quiet(), now=T0 + timedelta(minutes=b.clock), roles=reg)       # the limit alone
    row = led.get(run.id)
    assert (row.state, row.outcome, "outcome" in row.data) == ("lost", "lost", False)
    closed = row.closed
    pass_(pol, reg, b, led)
    row = led.get(run.id)
    assert (row.state, row.outcome, row.closed) == ("lost", "lost", closed)             # the limit's close stays
    assert (row.data["outcome"], row.data["usage"][0]["output_tokens"]) == ("ok", 3400)
    assert [t.at for t in led.transitions(run.id) if t.event == "multica:run:t-b1:finished"] == [ended]
    pass_(pol, reg, b, led)
    assert len([t for t in led.transitions(run.id) if t.event == "multica:run:t-b1:finished"]) == 1


def queued_limit(rules: Path, row: str = "queued: {timeout_h: 24, close_to: lost}") -> policy.PolicySet:
    """The rules, with `row` for a run's `queued` state and the terminal state `lost` it ends to."""
    life = (rules / "lifecycle.yml").read_text()
    for a, b in (("    queued: {category: unstarted}", f"    {row}"),
                 ("    cancelled: {terminal: true, category: cancelled}\n  events:\n    run.started",
                  "    cancelled: {terminal: true, category: cancelled}\n    lost: {terminal: true}\n  events:\n    run.started")):
        assert life.count(a) == 1
        life = life.replace(a, b)
    (rules / "lifecycle.yml").write_text(life)
    return policy.load(rules)


def test_a_run_the_board_made_and_nothing_started_holds_its_slot_until_its_states_limit(rules, reg, released):
    """The control plane filed a run's row at first sight, `dispatched` until a daemon took it, and ended one nothing
    took in a day (policy/lifecycle.yml:593, `dispatched` after: 1440, fire: dead). Here the board's run is `queued`
    from the time it was made and holds its agent's slot; with a limit on the state it ends there, once, and the
    slot is free. Nobody is asked and nothing is written to the board."""
    pol, b, led = queued_limit(rules), released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.queue("WX-31", "t-b1", "a-builder")               # made by the assignment; no daemon takes it
    made = T0 + timedelta(minutes=b.clock)
    assert pass_(pol, reg, b, led).assigned == 0
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    assert (run.state, run.closed, run.opened) == ("queued", None, made)
    b.tick(23 * 60)
    assert pass_(pol, reg, b, led).assigned == 0        # within the day: it holds the Builder's slot
    b.tick(70)
    sent = len(b.sent)
    res = pass_(pol, reg, b, led)
    run = led.get(run.id)
    assert (run.state, run.outcome) == ("lost", "lost") and run.closed is not None
    (t,) = [t for t in led.transitions(run.id) if t.event.endswith("#timeout.close")]
    assert t.rule.startswith("timeout.run.queued.close@")
    assert t.reason.startswith("No end was seen in 24.2 hours in `queued`, past its limit of 24 hours.")
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)       # the slot is free
    assert [m for m, p, _, _ in b.sent[sent:] if m == "POST" and p.endswith("/comments")] == []
    assert pass_(pol, reg, b, led).assigned == 0
    assert len([t for t in led.transitions(run.id) if t.event.endswith("#timeout.close")]) == 1


def test_a_queued_run_with_no_limit_waits_and_one_a_daemon_takes_starts(pol, reg, released):
    """The default pack sets no limit on `queued`: the run waits, and holds its slot. Once a daemon takes it, it is
    `started` as any run, from the time the board made it."""
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.queue("WX-31", "t-b1", "a-builder")
    made = T0 + timedelta(minutes=b.clock)
    b.tick(3 * 24 * 60)
    assert pass_(pol, reg, b, led).assigned == 0
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    assert (run.state, run.closed) == ("queued", None)
    b.run("WX-31", "t-b1", "a-builder")
    assert pass_(pol, reg, b, led).assigned == 0
    run = led.get(run.id)
    assert (run.state, run.closed, run.opened) == ("started", None, made)
    b.run("WX-31", "t-b1", "a-builder", done=True)
    assert pass_(pol, reg, b, led).assigned == 1 and led.get(run.id).state == "done"


def test_a_queued_run_that_ends_without_starting_is_recorded_and_frees_its_slot(pol, reg, released):
    """A run cancelled before a daemon took it, or failed waiting for its folder (the control plane's STK-2746: such
    a run's end was never recorded), ends on the ledger with 0 minutes, by the pass after."""
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    b.queue("WX-31", "t-b1", "a-builder")
    pass_(pol, reg, b, led)
    b.tick(5)
    b.runs["WX-31"][-1].update(status="failed", completed_at=b.tick(), error="the folder never came")
    pass_(pol, reg, b, led)
    (run,) = [r for r in led.rows(kind="run") if r.data.get("request") == "WX-31"]
    assert (run.state, run.data["minutes"], run.data["error"]) == ("failed", 0.0, "the folder never came")
    assert run.closed is not None


# --- a request Mandately itself released and planned, through the private pack's rows (STK-3229) ---------------------
OUTCOMES = ("Mandately does everything the control plane did", "0.1.0 is published",
            "The UI works end to end", "Wexby Labs' six-week trial has run")


class OutcomesBoard(Board):
    """The board, its project carrying an outcome list (a `## Outcomes` block in its description, `outcomes`)."""
    outcomes = OUTCOMES

    def _read(self, parts, q):
        if "/".join(parts) == "api/projects":
            return [{"id": "p-1", "title": "Internal product",
                     "description": "## Outcomes\nstage: new development\noutcome:\n" +
                                    "".join(f"- {o}\n" for o in self.outcomes)}]
        return super()._read(parts, q)


def private_rows(rules: Path) -> tuple[policy.PolicySet, list[roles.Role]]:
    """The team's rules with the operating team's own selection.yml, as its private pack carries it."""
    shutil.copy(private_pack() / "selection.yml", rules / "selection.yml")
    return policy.load(rules), roles.load(rules)


def released_and_planned(pol, reg, b: Board, serves: str | None = "1", **md) -> str:
    """STK-3211's shape: a request a person filed and released, its Planner's plan of one item serving the first
    outcome item (`serves`; None: an item that names none), and no other work."""
    key = b.file("Schedule check", f"Ready to release (impact D): the schedule check.\n\n## Consent\n{CONSENT}\n",
                 {"impact": "D", "ledger_kind": "request", "host_session": "false", **md}, ("member", "u-ann"))
    b.say(key, "release")
    b.run(key, f"t-plan-{key}", "a-planner")
    item = {"title": "Read the jobs' last runs", "brief": "Build it.", "role": "Builder",
            **({"serves": serves} if serves else {})}
    r = planner_call(pol, reg, b, {"issue": key, "items": [item]}, task=f"t-plan-{key}")
    assert not r["isError"], text(r)
    return key


def test_a_request_released_and_planned_in_mandately_is_admitted_by_the_private_rows(rules):
    # STK-3211, 2026-11-11: released 22:39Z, planned 23:10Z, "Not admitted (`skip`): A8: nothing to admit" at 23:14Z.
    # The plan served one outcome item of four, and the outcome check asked about the other three (checks 1b), which
    # read as the request's own wait (A9 `row_waits`). Since STK-3214 check 1b asks only about what the plan served, so
    # this shape raises no ask and is admitted on main too. The asks that still reach admission are the request's own:
    # the list changed (1c, the next tests), and 1b's `_dropped` and the closing ask of `_outcomes`.
    pol, reg = private_rows(rules)
    b, led = OutcomesBoard(), SQLiteLedger()
    key = released_and_planned(pol, reg, b)
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert admitted(led, key) == [("selection.admit.admit", f"Admitted {key}, class standard: A14: a slot is free.")]
    assert given(b, key)
    assert selection.row_wait(key, T0 + timedelta(minutes=b.clock), pol, led) is None


def test_a_planned_item_that_serves_no_outcome_item_waits_for_its_person_and_frees_the_slot(rules):
    # The Conductor's review of STK-3229: the check's ask on an item that serves nothing says "no agent gets <item>. It
    # waits for your word.", and dispatch gives it to nobody (`checks.serves`), so that ask is a wait on a person: the
    # request's only work waits on no agent, and it must not keep a slot it cannot use (docs/rules/index.md, A6).
    pol, reg = private_rows(rules)
    b, led = OutcomesBoard(), SQLiteLedger()
    key = released_and_planned(pol, reg, b, serves=None)
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    (item,) = items_of(b, key)
    rules_on = {r.refs[0]: str(r.data.get("rule")) for r in led.rows(kind="ask") if r.closed is None}
    assert rules_on[f"board:{item}"].startswith("checks.serves_outcome")      # the item serves nothing: it was asked
    assert not given(b, key)
    now = T0 + timedelta(minutes=b.clock)
    assert selection.row_wait(item, now, pol, led) is not None
    assert selection.lineage_wait(key, now, pol, led) is not None
    assert dispatch._holding(key, pol, led, now)[0] == "freed"


def test_a_request_whose_outcome_list_changed_before_admission_is_admitted_while_the_ask_waits(rules):
    # The Conductor's review of STK-3229, round 2: check 1c asks on the request itself when its project's list changes
    # after it was shaped, and "plans for <request> are checked against the list as it was agreed" if nobody answers.
    # That ask waits on nobody, so it must not read as the request's wait (A9 `row_waits`): before core.checks `own`,
    # A8's catch-all skipped the request and its item reached nobody.
    pol, reg = private_rows(rules)
    no_filing(pol)                                           # not about the filing check
    b, led = OutcomesBoard(), SQLiteLedger()
    key = released_and_planned(pol, reg, b)
    b.issues[key]["start_date"] = "2099-01-01"               # shaped with the list, not admitted yet (a date to come)
    pass_(pol, reg, b, led, first=True)
    assert admitted(led, key) == []                          # its day to come holds it before the rows read it
    b.outcomes = (*OUTCOMES, "The docs are findable")        # the list changes before admission
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)     # past the overlap of the release's answer (STK-3326): an edit whose window holds an
    #                             entry read already is not seen (adapters/multica.py `_issue_events`, `if not out`)
    b.issues[key].update(start_date=None, updated_at=b.tick())   # an edit the board shows by its `updated_at` alone
    pass_(pol, reg, b, led)
    rules_on = {r.refs[0]: str(r.data.get("rule")) for r in led.rows(kind="ask") if r.closed is None}
    assert rules_on[f"board:{key}"].startswith("checks.serves_outcome")      # 1c asked on the request
    assert admitted(led, key)[-1] == ("selection.admit.admit", f"Admitted {key}, class standard: A14: a slot is free.")
    assert given(b, key)


def test_a_check_ask_on_the_request_while_its_item_is_with_an_agent_keeps_the_slot(rules):
    # The same 1c ask raised after admission, while its one item is with an agent: work goes on (its `if_no_answer`),
    # so the request still waits on an agent and holds its slot (docs/rules/index.md, A6), not "freed".
    pol, reg = private_rows(rules)
    b, led = OutcomesBoard(), SQLiteLedger()
    key = released_and_planned(pol, reg, b)
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert given(b, key)
    b.outcomes = (*OUTCOMES, "The docs are findable")
    pass_(pol, reg, b, led)
    rules_on = {r.refs[0]: str(r.data.get("rule")) for r in led.rows(kind="ask") if r.closed is None}
    assert rules_on[f"board:{key}"].startswith("checks.serves_outcome")
    now = T0 + timedelta(minutes=b.clock)
    assert selection.lineage_wait(key, now, pol, led) is None
    assert dispatch._holding(key, pol, led, now)[0] == "slot"
    assert not [d for d, _ in admitted(led, key) if d == "selection.admit.freed"]


@pytest.mark.parametrize("why", ["hold", "parked", "after"])
def test_the_private_rows_still_hold_back_a_request_held_parked_or_after_open_work(rules, why):
    pol, reg = private_rows(rules)
    b, led = OutcomesBoard(), SQLiteLedger()
    key = released_and_planned(pol, reg, b, **({"after": "WX-7"} if why == "after" else {}))
    if why == "parked":
        b.issues[key]["start_date"] = "2099-01-01"
    if why == "hold":
        b.say(key, "hold")
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert not given(b, key)
    # a hold is the request's latest word, so it is not released (A4), and a start date to come or an `after` on open
    # work is a wait (core.waits): dispatch never reads any of them for admission
    assert admitted(led, key) == []


def test_stk_3868_a_release_ask_its_release_left_open_closes_and_its_requests_items_are_given(rules, monkeypatch):
    # STK-3638, STK-3646 and STK-3688 on the ledger (their items STK-3700, STK-3702 and STK-3707): each request's
    # consent ask for a `release` was open when the owner said `release` for them on the control issue at 11:20Z on
    # 2026-11-16. That pass read only the comment's own issue (core.watch `_said_for` came at 21:19Z), so the asks
    # stayed open. Each read as its request's own wait (A9 `row_waits`), the admission said "A8: nothing to admit"
    # once the plan came, and the Lander, holding 0 of 3 slots, got none of the three items for two days. Since STK-5505
    # an ask on a request with open work counts only through that work: the ask left open holds no planned request back.
    from mandately.core import consent, delegation
    from mandately.core.events import Event
    (rules / "roles" / "builder.md").write_text(ROLE.format(name="Builder").replace("capacity: 1", "capacity: 2"))
    pol, reg = private_rows(rules)
    b, led = OutcomesBoard(), SQLiteLedger()
    control = b.file("Mandately control", "Mandately's control issue.", {}, ("member", "u-ann"), status="todo")
    keys = [b.file(f"Fix {n}", f"Ready to release (impact D).\n\n## Consent\n{CONSENT}\n",
                   {"impact": "D", "ledger_kind": "request", "host_session": "false"}, ("member", "u-ann"))
            for n in ("one", "two", "three")]
    pass_(pol, reg, b, led, first=True, control=control)
    now = T0 + timedelta(minutes=b.clock)
    for key in keys:                                    # the release ask, as core.delegation `consent_asks` opens it
        ask = delegation.consent_ask(key, ["scope: wexby/api:src/*"], consent.Consent(), pol)
        asks.opened(ask, Event("board", "delegation.consent", now, key, asks.ASKER, id=f"board:{key}#consent_ask"),
                    selection.ASKED, None, now, led)
    b.say(control, "release " + " ".join(keys))
    monkeypatch.setattr(watch, "_unanswered", lambda ledger: set())    # a pass that reads none of the issues it names
    pass_(pol, reg, b, led, control=control)
    for key in keys:                                    # released, planned, and its ask left open
        b.run(key, f"t-plan-{key}", "a-planner")
        r = planner_call(pol, reg, b, {"issue": key, "items": [{"title": f"{key}: build it", "brief": "Build it.",
                                                                "role": "Builder", "serves": "1"}]},
                         task=f"t-plan-{key}", control=control)
        assert not r["isError"], text(r)
    pass_(pol, reg, b, led, control=control)
    opened = {r.refs[0] for r in led.rows(kind="ask") if r.closed is None and r.data.get("rule") == selection.ASKED}
    assert opened == {f"board:{k}" for k in keys}
    for key in keys:    # STK-5505: with its item open, its ask counts through the item, so it starts all the same
        assert admitted(led, key) == [("selection.admit.admit", f"Admitted {key}, class standard: A14: a slot is free.")]
    assert [k for k in keys if given(b, k)] == keys[:2]

    monkeypatch.undo()
    pass_(pol, reg, b, led, control=control)
    closed = [r for r in led.rows(kind="ask") if r.data.get("rule") == selection.ASKED]
    assert sorted((r.refs[0], r.state, r.outcome) for r in closed) == [(f"board:{k}", "answered", "release")
                                                                       for k in sorted(keys)]
    for key in keys:
        assert selection.row_wait(key, T0 + timedelta(minutes=b.clock), pol, led) is None
        assert admitted(led, key)[-1] == ("selection.admit.admit", f"Admitted {key}, class standard: A14: a slot is free.")
    assert [k for k in keys if given(b, k)] == keys[:2]     # the Builder's two slots, in plan order: no more
    assert sum(1 for i, a, _ in assigned(b) if a == "a-builder") == 2


def test_stk_6169_a_requests_wait_or_after_on_its_own_items_holds_none_of_them(pol, reg, released, rules):
    """STK-6169: the Conductor's `note` recorded STK-6003's close as waiting on "merged STK-6169", the item it planned
    that minute, and dispatch read the request as waiting (`shut_why`) and the item as held by the wait above it
    (lifecycle.yml `waits.holds` `above`): the item waited on the request, and the request on the item's merge, 15 hours
    (12-21 23:55 to 12-22 14:44) until the Conductor took the mark off by hand. A request's wait or `after` that names
    an item of its own plan is a wait for its own work (core.waits `own_work`): each item is given as if it were not
    there, its slot stays, and its close still waits for it.
    STK-6726: STK-6638 was planned at 19:17 into item 1 and itself, `after: 1, STK-6691`; the plan tool wrote the
    request's `after` as its mark, its own item STK-6726 among it, and the admission's A8 row (`after_holds`) read that
    item as open work it waited on, so the request kept `A8: nothing to admit (after STK-6726)` past 22:00 and its item
    was passed over. core.waits `after_left` leaves a row's own plan items out for every reader."""
    from mandately.core import checks, waits
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    b.issues["WX-7"]["metadata"].update(waiting_on="merged WX-33: WX-33's merge", after="WX-32")
    b._log("WX-7", ("member", "u-ann"), "metadata_updated")
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None), ("WX-32", "a-tester", None)]
    now = T0 + timedelta(minutes=b.clock)
    row = led.get("board:WX-7")
    assert waits.held(row, pol, led, checks.instant(now)) is not None       # its close still waits for its items
    assert selection.lineage_wait("WX-7", now, pol, led) is None            # its items are agents' work: it keeps a slot
    b.run("WX-31", "t-b1", "a-builder")
    b.run("WX-31", "t-b1", "a-builder", done=True)
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-33", "a-builder", None)                  # the item its wait names, given too

    def admission(after: str | None) -> tuple[Board, SQLiteLedger]:   # STK-6726: the first admission, A8 `after_holds`
        pol, reg = selecting(rules, {"wip": 6})
        b, led = Board(), SQLiteLedger()                                # WX-7, as `released` gives it
        b.say("WX-7", "release")
        b.run("WX-7", "t-plan", "a-planner")
        planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
        if after:
            b.issues["WX-7"]["metadata"].update(after=after)       # the request's own item, as the plan tool marks it
            b.issues["WX-7"]["updated_at"] = b.tick()
        pass_(pol, reg, b, led, first=True)
        pass_(pol, reg, b, led)
        return b, led

    assert given(admission(None)[0], "WX-7")                       # without the mark, the item is given
    b, led = admission("WX-31")
    assert given(b, "WX-7"), admitted(led, "WX-7")
