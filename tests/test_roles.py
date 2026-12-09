"""The role register (STK-2683): each role as `roles/<role>.md`, the default pack's 11 and the operating team's
register under one schema, a team's `.mandately/roles/` over the default file by file, and every refusal naming its file
and key."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from conftest import own_roles, private_pack
from mandately.core import roles
from mandately.core.policy import PolicyError
from mandately.runner import zones

ELEVEN = {"Chief of staff", "Planner", "Builder", "Conductor", "Reviewer", "Merge check", "Integrator", "Shipper",
          "Minter", "Ops", "Doctor"}
REVIEWER = """---
name: Reviewer
does: Reviews each change before it merges.
may: [review]
identity: {agent: Critic}
model: {claude: claude-opus-5-5, codex: gpt-5.5}
zone: review
---
Our own reviewer.
"""


def role(name: str, *, may: str = "[ask]", identity: str = "{agent: Helper}", extra: str = "") -> str:
    return f"---\nname: {name}\ndoes: Helps.\nmay: {may}\nidentity: {identity}\n{extra}---\nIt helps.\n"


def write(rules: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (rules / name).parent.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(text)
    return rules


# --- the packs ---------------------------------------------------------------------------------------------------------
def test_the_default_pack_carries_the_eleven_roles_and_they_load():
    reg = roles.pack()
    assert {r.name for r in reg} == ELEVEN
    assert all(r.does and r.may and r.description.strip() for r in reg)
    assert {r.name for r in reg if r.agent is None} == {"Merge check", "Shipper", "Minter"}
    assert all(r.model is None for r in reg if r.agent is None)


def test_stk_4739_the_builder_puts_back_what_the_runtime_carried_before_it_asks_for_a_review():
    """STK-4245 and STK-4532: the builder mentioned the Reviewer at a commit whose runtime commits carried files outside
    its issue, the Reviewer passed it, and the Lander refused it (`lander.refused`). The builder's guide reads those
    files the way the Lander does (runner.clones `RUNTIME`, core.lander SET_TO_MAIN), and the Reviewer's passes none."""
    from mandately.core import lander
    from mandately.runner import clones
    builder, reviewer = (next(r for r in roles.pack() if r.name == n).description for n in ("Builder", "Reviewer"))
    assert f"--grep='^{clones.RUNTIME}'" in builder and "git checkout main -- <path>" in builder
    assert "main's version" in builder and "main's version" in lander.SET_TO_MAIN
    assert builder.index("Before it asks for a review") < builder.index("It never reviews its own change")
    assert "runtime's own commits is not passed" in " ".join(reviewer.split())


def test_the_private_packs_register_loads_under_the_same_schema_and_names_its_sources():
    reg = own_roles()
    builders = {"Lander", "Runner", "Scout", "Builder Azure"}
    assert {r.name for r in reg} == ELEVEN - {"Merge check", "Builder", "Doctor"} | {"Steward Fable"} | builders
    folder = private_pack() / roles.DIR
    assert all("# Sources: " in (folder / r.file.rsplit("/", 1)[-1]).read_text() for r in reg)
    by = {r.name: r for r in reg}
    assert (by["Planner"].model, by["Planner"].zone) == ("claude-fable-5-1", None)      # §6: zone none
    assert by["Scout"].model == {"omp": "openrouter/z-ai/glm-5.3-flash"}
    assert by["Builder Azure"].model == {"omp": "azure/gpt-5.6-sol"}
    # the roles that take items carry their agent's capacity (STK-2685); without one, 1
    assert {n: by[n].slots for n in ("Lander", "Runner", "Scout", "Planner", "Builder Azure")} == {
        "Lander": 2, "Runner": 1, "Scout": 1, "Planner": 1, "Builder Azure": 1}
    assert by["Lander"].capacity == 2 and by["Builder Azure"].capacity is None


def test_the_private_packs_register_holds_build_roles_apart_from_its_reviewers():
    """Separation of duties on real data: the register loads with roles that write a change (build) and roles that
    pass one (review, check), and no identity holds both."""
    reg = own_roles()
    writes = {r.identity for r in reg if set(r.may) & set(roles.WRITES)}
    passes = {r.identity for r in reg if set(r.may) & set(roles.REVIEWS)}
    assert writes == {"the agent Lander", "the agent Runner", "the agent Scout", "the agent Builder Azure"}
    assert passes == {"the agent Conductor", "the agent Reviewer", "the agent Steward Fable"}
    assert not writes & passes


def test_the_default_register_keeps_its_values_and_capacity_counts_one_without_the_key():
    reg = roles.pack()
    assert all((r.capacity is None and r.slots == 1) or r.name == "Builder" for r in reg)
    assert {r.name for r in reg if r.takes_items} == {"Chief of staff", "Planner", "Builder"}   # they plan or build


def test_a_team_adds_a_builder_role_with_its_capacity_and_the_rules_load_it(tmp_path):
    rules = tmp_path / ".mandately"
    shutil.copytree(roles.DEFAULT_PACK, rules)
    write(rules, {"roles/builder.md": role("Builder", may="[build, ask]", identity="{agent: Builder}",
                                           extra="capacity: 3\n")})
    by = {r.name: r for r in roles.load(rules)}
    assert (by["Builder"].capacity, by["Builder"].slots, by["Builder"].takes_items) == (3, 3, True)
    assert set(by) == ELEVEN
    write(rules, {"roles/builder.md": role("Builder", may="[ask]", identity="{agent: Builder}", extra="capacity: 3\n")})
    with pytest.raises(PolicyError, match="`capacity` is for a role that takes items"):
        roles.load(rules)


def test_without_a_folder_of_its_own_a_team_runs_the_default_register(tmp_path):
    assert roles.load(tmp_path) == roles.load(tmp_path / "nowhere") != []
    assert [r.name for r in roles.load(tmp_path)] == [r.name for r in roles.pack()]


# --- a team's files over the pack ----------------------------------------------------------------------------------------
def test_a_team_file_replaces_only_the_role_of_its_file_name(tmp_path):
    write(tmp_path, {"roles/reviewer.md": REVIEWER})
    reg = {r.name: r for r in roles.load(tmp_path)}
    assert set(reg) == ELEVEN
    assert reg["Reviewer"].file == "roles/reviewer.md" and reg["Reviewer"].agent == "Critic"
    assert reg["Reviewer"].model == {"claude": "claude-opus-5-5", "codex": "gpt-5.5"}
    assert reg["Conductor"].file == "packs/default/roles/conductor.md"


def test_a_team_file_of_a_new_name_adds_a_role_and_retired_retires_a_pack_role(tmp_path):
    write(tmp_path, {"roles/builder.md": role("Builder", may="[build]", identity="{agent: Lander}"),
                     "roles/minter.md": "---\nname: Minter\nretired: true\n---\n"})
    names = {r.name for r in roles.load(tmp_path)}
    assert names == ELEVEN - {"Minter"}


@pytest.mark.parametrize("text", ["---\nname: Revewer\nretired: true\n---\n", "---\nretired: true\n---\n"],
                         ids=["with its name", "without a name"])
def test_a_file_retiring_a_role_the_pack_does_not_have_is_refused(tmp_path, text):
    """A misspelled file name would retire nothing and say nothing: it names the pack's role files instead."""
    write(tmp_path, {"roles/revewer.md": text})
    with pytest.raises(PolicyError) as e:
        roles.load(tmp_path)
    assert str(e.value) == ("roles/revewer.md: `retired` retires the pack's role of the same file name, and the pack "
                            "has no revewer.md (its role files: builder.md, chief-of-staff.md, conductor.md, "
                            "doctor.md, integrator.md, "
                            "merge-check.md, minter.md, ops.md, planner.md, reviewer.md, shipper.md)")


# --- the zone and agent checks ---------------------------------------------------------------------------------------
def test_a_zone_is_checked_only_when_the_team_has_zones_yml(tmp_path):
    write(tmp_path, {"roles/reviewer.md": REVIEWER})
    assert roles.load(tmp_path, zones=[z.name for z in zones.load(tmp_path)])        # no zones.yml: unchecked
    write(tmp_path, {"zones.yml": "zones:\n  agents:\n    match: {name: \"multica-daemon*\"}\n"})
    with pytest.raises(PolicyError, match=r"^roles/reviewer\.md: `zone` is review, which zones\.yml does not name$"):
        roles.load(tmp_path, zones=[z.name for z in zones.load(tmp_path)])
    write(tmp_path, {"zones.yml": "zones:\n  review:\n    match: {name: \"reviewer*\"}\n"})
    assert roles.load(tmp_path, zones=[z.name for z in zones.load(tmp_path)])


def test_the_private_packs_zones_load_and_name_every_zone_its_roles_name(tmp_path):
    """STK-3063: the pack's zones.yml, one zone per control-plane container, loads with its roles; only the
    Integrator's zone may push."""
    pack = private_pack()
    named = zones.load(pack)
    assert [z.name for z in named] == ["worker", "lead", "review", "steward", "ops-read", "land"]
    shutil.copytree(pack / "roles", tmp_path / "roles")
    shutil.copy(pack / "zones.yml", tmp_path / "zones.yml")
    assert roles.load(tmp_path, zones=[z.name for z in zones.load(tmp_path)])
    assert [z.name for z in named if z.push] == ["land"]
    by = {z.name: z for z in named}
    assert {"/home/agent/repos", "/home/agent/multica_workspaces"} <= set(by["worker"].writes)
    assert {"MULTICA_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"} <= set(by["worker"].keys)
    assert {"MULTICA_TOKEN", "GRAFANA_URL", "GRAFANA_READ_TOKEN", "SENTRY_AUTH_TOKEN"} <= set(by["ops-read"].keys)
    assert all(z.pattern and z.pattern.startswith("multica-") for z in named)


def test_an_agent_is_checked_only_when_the_team_has_agent_files(tmp_path):
    write(tmp_path, {"roles/reviewer.md": REVIEWER})
    assert roles.load(tmp_path, agents=[])
    with pytest.raises(PolicyError, match=r"^roles/reviewer\.md: `identity` is the agent Critic, which no file in "
                                          r"agents/ names$"):
        roles.load(tmp_path, agents=["Claude"])
    assert roles.load(tmp_path, agents=["claude", "critic"])         # matched in any case; the pack's roles unchecked


# --- each refusal names its file and key ---------------------------------------------------------------------------------
REFUSED = [
    ("a word not on the list", role("Helper", may="[ask, merge]"),
     "roles/helper.md: `may` names merge, which is not a word here (the words: file, plan, brief, dispatch, build, "
     "review, check, land, deploy, mint, read, ask, heal)"),
    ("an agent holding a person's word", role("Helper", may="[ask, go]"),
     "roles/helper.md: `may` names go, a person's word. An agent's word, or Mandately's, never counts as a person's: "
     "people.yml says who may say it"),
    ("Mandately holding a person's word", role("Helper", may="[ship]", identity="mandately"),
     "roles/helper.md: `may` names ship, a person's word. An agent's word, or Mandately's, never counts as a person's: "
     "people.yml says who may say it"),
    ("an unknown key", role("Helper", extra="seat: lead\n"),
     "roles/helper.md: `seat` is not a key here (it takes name, does, may, identity, model, zone, capacity, "
     "retired)"),
    ("a name that is not its file's", role("Assistant"),
     "roles/helper.md: `name` is Assistant, so the file is named assistant.md"),
    ("no name", "---\ndoes: Helps.\nmay: [ask]\nidentity: mandately\n---\nIt helps.\n",
     "roles/helper.md: `name` is the role's name, such as Reviewer"),
    ("no does", "---\nname: Helper\nmay: [ask]\nidentity: mandately\n---\nIt helps.\n",
     "roles/helper.md: `does` is one line: what the role is for"),
    ("no may", "---\nname: Helper\ndoes: Helps.\nidentity: mandately\n---\nIt helps.\n",
     "roles/helper.md: `may` lists what the role may do, from: file, plan, brief, dispatch, build, review, check, "
     "land, deploy, mint, read, ask, heal"),
    ("an identity of neither kind", role("Helper", identity="Helper"),
     "roles/helper.md: `identity` is {agent: <name>}, the agent that acts as the role, or `mandately` when Mandately "
     "itself does it"),
    ("a model on Mandately's role", role("Helper", identity="mandately", extra="model: claude-opus-5-5\n"),
     "roles/helper.md: `model` is for a role an agent acts as, and Mandately itself does this one"),
    ("a model of the wrong shape", role("Helper", extra="model: [claude-opus-5-5]\n"),
     "roles/helper.md: `model` is one model, or a map from each lane to its model"),
    ("a zone of the wrong shape", role("Helper", extra="zone: [lead]\n"),
     "roles/helper.md: `zone` is the name of one zone in zones.yml"),
    ("retired with more", "---\nname: Helper\nretired: true\nmay: [ask]\n---\n",
     "roles/helper.md: `retired` is true, with the role's `name` at most, to retire the pack's role"),
    ("off, which YAML reads as false", "---\nname: Helper\noff: true\n---\n",
     "roles/helper.md: a key reads as true or false, as `off` and `on` do in YAML. To retire the pack's role, write "
     "`retired: true`"),
    ("no description", "---\nname: Helper\ndoes: Helps.\nmay: [ask]\nidentity: mandately\n---\n",
     "roles/helper.md: the role's description follows the second `---` line"),
    ("no block", "Helper helps.\n",
     "roles/helper.md: starts with a block between two `---` lines that names the role"),
    ("capacity on a role that takes no items", role("Helper", may="[review, ask]", extra="capacity: 2\n"),
     "roles/helper.md: `capacity` is for a role that takes items (one that may build or plan), and this one may "
     "review, ask"),
    ("capacity that is no count", role("Helper", may="[build]", extra="capacity: 0\n"),
     "roles/helper.md: `capacity` is a whole number of items, 1 or more"),
    ("capacity as true", role("Helper", may="[build]", extra="capacity: true\n"),
     "roles/helper.md: `capacity` is a whole number of items, 1 or more"),
    ("one role that writes and reviews", role("Helper", may="[build, review]"),
     "roles/helper.md: `identity` is the agent Helper, which may review a change and also write one (`build`, in "
     "this file). Give one of them to another agent: no one identity does both"),
]


@pytest.mark.parametrize("why,text,message", REFUSED, ids=[r[0] for r in REFUSED])
def test_each_refusal_names_its_file_and_key(tmp_path, why, text, message):
    write(tmp_path, {"roles/helper.md": text})
    with pytest.raises(PolicyError) as e:
        roles.load(tmp_path)
    assert str(e.value) == message


def test_one_identity_that_writes_in_one_role_and_reviews_in_another_is_refused(tmp_path):
    """Separation of duties (NIST SP 800-53 AC-5): the default Reviewer is the agent Reviewer, so a team role that
    builds as Reviewer is refused, naming both files."""
    write(tmp_path, {"roles/builder.md": role("Builder", may="[build]", identity="{agent: Reviewer}")})
    with pytest.raises(PolicyError) as e:
        roles.load(tmp_path)
    assert str(e.value) == ("packs/default/roles/reviewer.md: `identity` is the agent Reviewer, which may review a "
                            "change and also write one (`build` in roles/builder.md). Give one of them to another "
                            "agent: no one identity does both")
    write(tmp_path, {"roles/builder.md": role("Builder", may="[build]", identity="{agent: Lander}")})
    assert "Builder" in {r.name for r in roles.load(tmp_path)}


def test_stk_4601_a_roles_agent_named_with_its_model_is_found_by_agent_id():
    """`Conductor (Claude Opus 5.5)` on the board is the Conductor role's agent (STK-3765). agent_id compared the whole
    board name, so the consent_fix waker, asks.roles and asks.tell found nobody; two such agents are still neither."""
    from mandately.core.events import Actor

    class Board:
        def __init__(self, *names):
            self.names = names

        def people(self):
            return [Actor("ann", "Ann (owner)", "person"), *(Actor(f"a{i}", n, "agent") for i, n in enumerate(self.names))]

    register = [roles.Role("roles/conductor.md", "Conductor", "Plans.", ("plan",), "", agent="Conductor")]
    assert roles.agent_id(Board("Conductor (Claude Opus 5.5)"), register, "conductor") == "a0"
    assert roles.agent_id(Board("Conductor"), register, "Conductor") == "a0"
    assert roles.agent_id(Board("Conductor (Claude Opus 5.5)", "Conductor (Claude Sonnet 5.5)"), register,
                          "Conductor") is None
