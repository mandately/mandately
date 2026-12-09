"""A team's host box (STK-4431): the team's Mac on a dedicated host, under people.yml `boxes` with `kind: mac_host`.
`up` allocates the host and starts the Mac on it, `down` releases it at the end of the host's 24 hours, and the window
ends by itself. Through `watch.run_once` against the Minter tests' board and a cloud in memory (fake_cloud.py), and
the AWS adapter's host calls against EC2 in memory: no real cloud or network.

T0 is Monday 7 December 2026, 09:00 UTC; the Mac's standing issue is WX-50."""
from __future__ import annotations

import shutil
import urllib.parse
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from mandately.adapters import aws
from mandately.adapters.base import COST, KEEP, UNTIL, Missing, NotAllowed, NotReady, WritesOff, stamp
from mandately.core import boxes, minter, personal, policy, words
from test_minter import ANN, DEV, PACKS
from test_personal import BOX, NOBODY, OPS, Team, at

MAC = "mac"
ROW = f"box:personal/{MAC}"
SPEC = {"issue": BOX, "kind": "mac_host", "image": "role=mac-host", "zone": "eu-central-1a", "type": "mac2-m2.metal"}


def rules(tmp: Path, **box) -> Path:
    d = tmp / ".mandately"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(yaml.safe_dump({
        "owner": [ANN], "roles": {"release": [ANN], "go": [ANN], "ship": [ANN], "box": [OPS], "accept": [DEV]},
        "agents": ["agent-claude"], "boxes": {MAC: {**SPEC, **box}}}, sort_keys=False))
    return d


class Mac(Team):
    def row(self):
        return self.ledger.get(ROW)

    def run(self, now):
        self.cloud.now = now
        return super().run(now)

    def live_hosts(self) -> list[dict]:
        return [h for h in self.cloud.hosts_made.values() if h["state"] != "released"]

    def rules_of(self) -> list[str]:
        return [t.rule for t in self.ledger.transitions(ROW)]


@pytest.fixture
def mac(tmp_path) -> Mac:
    t = Mac(tmp_path, policy.load(rules(tmp_path)))
    t.run(at(0, 9))                                          # the first pass: the words so far are history
    return t


# --- the rules -----------------------------------------------------------------------------------------------------
def test_a_mac_host_box_is_the_teams_named_by_its_own_name_with_no_hours(tmp_path):
    (b,) = policy.load(rules(tmp_path)).boxes
    assert (b.person, b.issue, b.host, b.image, b.zone, b.type, b.start, b.stop) == \
        (MAC, BOX, True, "role=mac-host", "eu-central-1a", "mac2-m2.metal", None, None)
    assert b.whose == "the team's box mac"


@pytest.mark.parametrize("box,says", [
    ({"kind": "pc_host"}, "boxes.mac.kind: `pc_host` is not one of mac_host"),
    ({"image": None}, "boxes.mac.image is the image its machine starts from"),
    ({"zone": ""}, "boxes.mac.zone is the zone its host is allocated in"),
    ({"type": None}, "boxes.mac.type is its host's type"),
    ({"start": "06:00"}, "`start` is not a key of a mac_host box"),
    ({"timezone": "Mars/Olympus"}, "timezone: `Mars/Olympus` is no time zone"),
    ({"tags": "purpose"}, "boxes.mac.tags is key=value, a comma between several"),
    ({"tags": "purpose=mac, owner=a b"}, "boxes.mac.tags is key=value"),
    ({"tags": f"{KEEP}=false"}, f"boxes.mac.tags: {KEEP} is a tag Mandately sets itself"),
])
def test_a_mistake_in_a_mac_host_box_names_its_key(tmp_path, box, says):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "people.yml").read_text())
    doc["boxes"][MAC] = {k: v for k, v in {**SPEC, **box}.items() if v is not None}
    (d / "people.yml").write_text(yaml.safe_dump(doc))
    with pytest.raises(policy.PolicyError, match=says.replace("(", r"\(")):
        policy.load(d)


def test_a_mac_host_box_names_nobody(tmp_path):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "people.yml").read_text())
    for who in (DEV, "agent-claude"):
        (d / "people.yml").write_text(yaml.safe_dump({**doc, "boxes": {who: SPEC}}))
        with pytest.raises(policy.PolicyError, match="a mac_host box is the team's, so its name names nobody"):
            policy.load(d)


# --- up, down and the window ---------------------------------------------------------------------------------------
def test_up_allocates_the_host_and_starts_the_mac_from_the_image_and_posts_its_address(mac):
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    [(host, h)] = mac.cloud.hosts_made.items()
    [(box, made)] = mac.cloud.made.items()
    assert (h["type"], h["zone"], made["host"], made["image"]) == ("mac2-m2.metal", "eu-central-1a", host,
                                                                   "role=mac-host")
    for labels in (h["labels"], made["labels"]):
        assert labels[KEEP] == "true" and labels[COST] == boxes.COST and labels[UNTIL] == stamp(at(1, 9, 2))
        assert labels[f"{minter.LABEL}-box"] == minter.labels(mac.ledger, ROW)[f"{minter.LABEL}-box"]
    name = minter.box_name(ROW)
    assert mac.notes() == [
        f"`up`: allocated host {host} (mac2-m2.metal in eu-central-1a) for {OPS}. It is released at 09:02 on 8 "
        "December (UTC), the end of its 24 hours or of the hours asked, and costs until then. "
        f"The Mac {name} ({box}) starts on it now, from role=mac-host; its address follows once the cloud gives it. "
        f"The Mac {name} answers at {made['address']}.\n"]
    assert mac.row().state == "up" and mac.row().data["release_at"] == at(1, 9, 2).isoformat()
    assert mac.rules_of() == ["minter.planned", personal.HOST_ALLOCATED, personal.HOST_STARTED]
    mac.run(at(0, 12))
    assert len(mac.notes()) == 1                             # nothing came due, nothing posted


def test_the_boxs_tags_go_on_the_host_and_the_mac_beside_mandatelys_own(tmp_path):
    pol = policy.load(rules(tmp_path, tags="purpose=mac-host, team=ios"))
    assert pol.boxes[0].tags == (("purpose", "mac-host"), ("team", "ios"))
    t = Mac(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up", who=OPS)
    t.run(at(0, 9, 2))
    [h] = t.cloud.hosts_made.values()
    [made] = t.cloud.made.values()
    for labels in (h["labels"], made["labels"]):
        assert labels["purpose"] == "mac-host" and labels["team"] == "ios" and labels[KEEP] == "true"
        assert labels[minter.LABEL] == minter.labels(t.ledger)[minter.LABEL]


def test_the_window_ends_by_itself_with_one_note_an_hour_before(mac):
    mac.say(at(0, 9, 1), "up", who=ANN)                      # the owner
    mac.run(at(0, 9, 2))
    mac.run(at(1, 8, 1))
    mac.run(at(1, 8, 30))
    assert mac.notes()[1:] == ["The host is released at 09:02 on 8 December (UTC), within the hour, and the Mac with "
                               "it. `up <hours>` keeps it longer.\n"]
    mac.run(at(1, 9, 3))
    assert mac.live_hosts() == [] and mac.cloud.up() == [] and mac.row().state == "planned"
    assert mac.notes()[-1].startswith("Released host h-0001 after 24.02 hours, and removed the Mac ")
    released = list(mac.ledger.transitions(ROW))[-1]
    assert (released.rule, released.data["hours"], released.data["cost"]) == (personal.HOST_RELEASED, 24.02,
                                                                              boxes.COST)


def test_down_before_the_24_hours_schedules_the_release_and_after_them_releases_now(mac):
    mac.say(at(0, 9, 1), "up 30", who=OPS)
    mac.run(at(0, 9, 2))
    assert "released at 15:01 on 8 December (UTC)" in mac.notes()[0]        # the hours asked reach past the window
    mac.say(at(0, 10), "down", who=OPS)
    mac.run(at(0, 10, 1))
    assert mac.notes()[-1] == ("`down`: the host's 24 hours run to 09:02 on 8 December (UTC). The Mac stays until "
                               "then; then it is removed and the host released. `up` before then keeps it.\n")
    assert mac.live_hosts() and mac.cloud.running()          # still there: the host costs until then anyway
    assert list(mac.ledger.transitions(ROW))[-1].rule == personal.HOST_SCHEDULED
    mac.run(at(1, 9, 3))
    assert mac.live_hosts() == [] and mac.notes()[-1].startswith("Released host h-0001 after 24.02 hours")
    # after the 24 hours, `down` releases now
    mac.say(at(2, 9), "up 30", who=OPS)
    mac.run(at(2, 9, 1))
    mac.say(at(3, 10), "down", who=ANN)
    mac.run(at(3, 10, 1))
    assert mac.live_hosts() == [] and mac.notes()[-1].startswith("Released host h-0002 after 25 hours")
    assert mac.rules_of().count(personal.HOST_RELEASED) == 2


def test_a_second_up_allocates_nothing_says_who_has_it_and_until_when_and_its_hours_move_the_release(mac):
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    mac.say(at(0, 11), "up", who=ANN)
    mac.run(at(0, 11, 1))
    assert mac.notes()[-1] == (f"`up`: the Mac is up already, for {OPS}, until 09:02 on 8 December (UTC). Nothing "
                               "more is allocated.\n")
    mac.say(at(0, 12), "up 48", who=ANN)
    mac.run(at(0, 12, 1))
    assert mac.notes()[-1].endswith("until 12:00 on 9 December (UTC). Nothing more is allocated.\n")
    assert len(mac.cloud.hosts_made) == 1 and mac.cloud.calls.count(("allocate_host", "h-0001")) == 1
    mac.run(at(1, 9, 3))
    assert mac.live_hosts()                                  # the `up 48` holds it past the window
    mac.run(at(2, 12, 1))
    assert mac.live_hosts() == []


def test_a_word_from_someone_without_box_does_nothing(mac):
    mac.say(at(0, 9, 1), "up", who=NOBODY)
    mac.say(at(0, 9, 2), "up", who="agent-claude", kind="agent")
    mac.say(at(0, 9, 3), "up", who=DEV)                      # a person, but holds no `box`, and the box is nobody's
    mac.run(at(0, 9, 5))
    assert mac.cloud.hosts_made == {} and mac.notes() == []
    reasons = [t.reason for t in mac.ledger.transitions(f"board:{BOX}") if t.rule == personal.UP]
    assert reasons[0] == f"{NOBODY} said `up` on the team's box mac without holding `box`, so it changes nothing."
    assert reasons[2] == f"{DEV} said `up` on the team's box mac without holding `box`, so it changes nothing."
    assert {t.verdict for t in mac.ledger.transitions(f"board:{BOX}") if t.rule == personal.UP} == {"refuse"}


def test_the_page_takes_a_word_on_the_mac_only_from_a_holder_of_box_or_the_owner(mac):
    with pytest.raises(words.NoRight, match=f"`up` on the team's box mac is for the owner or whoever holds `box` in "
                                            f"people.yml, so nothing was recorded. {ANN} and {OPS} may say "
                                            "it."):
        words.check(mac.pol, DEV, BOX, "up", mac.ledger, None)
    assert words.check(mac.pol, OPS, BOX, "up 30", mac.ledger, None) == ("up", BOX)
    with pytest.raises(words.Refused, match="Say how many hours, 1 to 168"):
        words.check(mac.pol, OPS, BOX, "up 0", mac.ledger, None)


def test_a_full_host_quota_allocates_nothing_and_says_so(mac):
    mac.cloud.host_quota = 0                                 # a host the account holds outside Mandately
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    assert mac.cloud.hosts_made == {} and mac.row().state == "planned"
    assert mac.notes() == ["Your cloud account refused it (fake: this login may not change dedicated hosts "
                           "(HostLimitExceeded: the account's host quota is full)), so nothing is allocated. Say `up` "
                           "again once it may.\n"]
    mac.run(at(0, 9, 3))
    assert len(mac.notes()) == 1                             # never asked again without a word


def test_a_missing_image_allocates_nothing_and_the_note_names_it(mac):
    mac.cloud.missing_image = True                           # no image carries role=mac-host yet
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    assert mac.cloud.hosts_made == {} and mac.row().state == "planned"
    assert mac.notes() == ["`up`: nothing is allocated, since the Mac could not start (fake: no image of this account "
                           "carries role=mac-host in eu-central-1a). Say `up` again once that is fixed.\n"]
    mac.run(at(0, 9, 3))
    assert len(mac.notes()) == 1 and mac.cloud.calls.count(("check_host", "role=mac-host")) == 1
    mac.cloud.missing_image = False
    mac.say(at(0, 10), "up", who=OPS)
    mac.run(at(0, 10, 1))
    assert len(mac.live_hosts()) == 1 and len(mac.cloud.up()) == 1


def test_a_failure_while_the_host_bills_names_the_error_once_per_kind(mac, monkeypatch):
    def fails(*a):
        raise RuntimeError(why[0])
    why = ["aws: no free address for a machine on host h-0001"]
    monkeypatch.setattr(mac.cloud, "run_on_host", fails)
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    assert mac.live_hosts() and mac.cloud.up() == []
    assert mac.notes()[-1].endswith(f"The cloud did not do it (RuntimeError: {why[0]}). A later pass asks again.\n")
    mac.run(at(0, 9, 3))
    assert len(mac.notes()) == 1                             # the same failure is said once
    why[0] = "aws: something else"
    mac.run(at(0, 9, 4))
    assert mac.notes()[-1] == "The cloud did not do it (RuntimeError: aws: something else). A later pass asks again.\n"
    monkeypatch.undo()
    mac.run(at(0, 9, 5))
    assert len(mac.cloud.up()) == 1 and "failed" not in mac.row().data["window"]


def test_a_host_still_taking_its_mac_away_is_released_on_a_later_pass_and_an_up_meanwhile_waits(mac):
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    mac.cloud.scrub = 1
    mac.run(at(1, 9, 3))
    assert mac.live_hosts() and mac.cloud.up() == []         # the Mac removed, the host not yet released
    assert mac.notes()[-1].startswith(f"The Mac {minter.box_name(ROW)} is removed. Host h-0001 is released once the "
                                      "cloud lets it go")
    mac.say(at(1, 9, 3), "up", who=OPS)
    mac.run(at(1, 9, 4))
    assert mac.live_hosts() == [] and mac.cloud.up() == []
    assert mac.notes()[-1] == ("`up`: the host is being released now. Say `up` again once the note says it is. "
                               "Released host h-0001 after 24.03 hours. `up` allocates a new one.\n")
    mac.say(at(1, 10), "up", who=OPS)
    mac.run(at(1, 10, 1))
    assert [h["id"] for h in mac.live_hosts()] == ["h-0002"]


def test_a_host_that_takes_no_mac_yet_gets_it_on_a_later_pass(mac):
    mac.cloud.host_busy = 1
    mac.say(at(0, 9, 1), "up", who=OPS)
    mac.run(at(0, 9, 2))
    assert mac.live_hosts() and mac.cloud.up() == [] and mac.rules_of()[-1] == personal.HOST_ALLOCATED
    mac.run(at(0, 9, 3))
    assert len(mac.cloud.up()) == 1 and mac.rules_of()[-1] == personal.HOST_STARTED
    assert "answers at 100.64.0.1" in mac.notes()[-1]


def test_with_the_clouds_writes_off_nothing_is_allocated(tmp_path):
    t = Mac(tmp_path, policy.load(rules(tmp_path)))
    t.cloud.writes = False
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up", who=OPS)
    t.run(at(0, 9, 2))
    assert t.cloud.hosts_made == {} and t.notes() == []


# --- the AWS adapter's hosts ---------------------------------------------------------------------------------------
class EC2Hosts:
    """EC2's dedicated hosts in memory: AllocateHosts, DescribeHosts, ReleaseHosts, and RunInstances on a host from the
    account's own image found by its tags."""

    def __init__(self) -> None:
        self.hosts, self.calls, self.params = {}, [], {}
        self.unreleased = 0                     # ReleaseHosts that answer `unsuccessful` first
        self.quota = 1
        self.no_image = False                   # DescribeImages finds none
        self.subnets = {"subnet-b1": "eu-central-1b", "subnet-a1": "eu-central-1a", "subnet-a2": "eu-central-1a"}
        self.full: set[str] = set()             # subnets with no free address
        self.ran_in: list[str | None] = []      # the subnet of each RunInstances

    def __call__(self, method, url, headers, body):
        p = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()}
        action = p.pop("Action")
        p.pop("Version")
        self.calls.append(action)
        self.params[action] = p
        return getattr(self, action)(p)

    @staticmethod
    def _xml(action, inner):
        return 200, {}, (f'<{action}Response xmlns="http://ec2.amazonaws.com/doc/2016-11-15/"><requestId>r</requestId>'
                         f"{inner}</{action}Response>").encode()

    def AllocateHosts(self, p):
        if len(self.hosts) >= self.quota:
            return 400, {}, (b"<Response><Errors><Error><Code>HostLimitExceeded</Code><Message>Your requested quantity "
                             b"exceeds your quota</Message></Error></Errors></Response>")
        n, tags = 1, {}
        while f"TagSpecification.1.Tag.{n}.Key" in p:
            tags[p[f"TagSpecification.1.Tag.{n}.Key"]] = p[f"TagSpecification.1.Tag.{n}.Value"]
            n += 1
        host = f"h-0{len(self.hosts) + 1:016x}"
        self.hosts[host] = {"type": p["InstanceType"], "zone": p["AvailabilityZone"], "tags": tags, "on": []}
        return self._xml("AllocateHosts", f"<hostIdSet><item>{host}</item></hostIdSet>")

    def DescribeHosts(self, p):
        want = {p[k].removeprefix("tag:"): p[k.replace("Name", "Value.1")] for k in p
                if k.endswith(".Name") and p[k].startswith("tag:")}
        items = "".join(
            f"<item><hostId>{h}</hostId><state>available</state><availabilityZone>{v['zone']}</availabilityZone>"
            f"<allocationTime>2026-12-07T09:02:00.000Z</allocationTime><hostProperties><instanceType>{v['type']}"
            f"</instanceType></hostProperties><instances>{''.join(f'<item><instanceId>{i}</instanceId></item>' for i in v['on'])}"
            f"</instances><tagSet>{''.join(f'<item><key>{k}</key><value>{x}</value></item>' for k, x in v['tags'].items())}"
            "</tagSet></item>" for h, v in self.hosts.items() if all(v["tags"].get(k) == x for k, x in want.items()))
        return self._xml("DescribeHosts", f"<hostSet>{items}</hostSet>")

    def DescribeImages(self, p):
        assert p.get("ImageId.1") == "ami-0mac" or \
            (p["Owner.1"], p["Filter.2.Name"], p["Filter.2.Value.1"]) == ("self", "tag:role", "mac-host")
        if self.no_image:
            return self._xml("DescribeImages", "<imagesSet/>")
        return self._xml("DescribeImages", "<imagesSet><item><imageId>ami-0mac</imageId><creationDate>2026-11-30T00:00:00"
                                           ".000Z</creationDate><rootDeviceName>/dev/sda1</rootDeviceName></item>"
                                           "</imagesSet>")

    def DescribeSubnets(self, p):
        asked = [p[k] for k in sorted(p) if k.startswith("SubnetId.")]
        if any(s not in self.subnets for s in asked):
            return 400, {}, (b"<Response><Errors><Error><Code>InvalidSubnetID.NotFound</Code><Message>The subnet ID "
                             b"does not exist</Message></Error></Errors></Response>")
        items = "".join(f"<item><subnetId>{s}</subnetId><availabilityZone>{self.subnets[s]}</availabilityZone></item>"
                        for s in asked)
        return self._xml("DescribeSubnets", f"<subnetSet>{items}</subnetSet>")

    def RunInstances(self, p):
        self.ran_in.append(p.get("NetworkInterface.1.SubnetId"))
        if self.ran_in[-1] in self.full:
            return 400, {}, (b"<Response><Errors><Error><Code>InsufficientFreeAddressesInSubnet</Code><Message>No "
                             b"free address</Message></Error></Errors></Response>")
        self.hosts[p["Placement.HostId"]]["on"].append("i-0mac")
        return self._xml("RunInstances", "<instancesSet><item><instanceId>i-0mac</instanceId></item></instancesSet>")

    def ReleaseHosts(self, p):
        host = p["HostId.1"]
        if self.unreleased:
            self.unreleased -= 1
            return self._xml("ReleaseHosts", f"<successful/><unsuccessful><item><error><code>Client.InvalidHost.Occupied"
                                             f"</code><message>The host has instances</message></error><resourceId>"
                                             f"{host}</resourceId></item></unsuccessful>")
        self.hosts.pop(host, None)
        return self._xml("ReleaseHosts", f"<successful><item>{host}</item></successful><unsuccessful/>")


LABELS = {"mandately": "abc123", COST: "acme-boxes", KEEP: "true", UNTIL: "20261208T090200Z"}


def ec2(api: EC2Hosts, tmp: Path, writes: bool = True, **kw) -> aws.AwsCloud:
    key = tmp / "box"
    key.write_text("private")
    key.with_name("box.pub").write_text("ssh-ed25519 AAAA mandately-boxes")
    return aws.AwsCloud(writes=writes, region="eu-central-1", transport=api, security_group="sg-1",
                        env={"AWS_ACCESS_KEY_ID": "AKIDEXAMPLE", "AWS_SECRET_ACCESS_KEY": "secret",
                             "MANDATELY_BOX_KEY": str(key)}, **kw)


def test_aws_allocates_a_host_runs_the_mac_on_it_from_the_tagged_image_and_releases_it(tmp_path):
    api = EC2Hosts()
    cloud = ec2(api, tmp_path)
    host = cloud.allocate_host("mac2-m2.metal", "eu-central-1a", LABELS)
    p = api.params["AllocateHosts"]
    assert (p["InstanceType"], p["AvailabilityZone"], p["Quantity"], p["AutoPlacement"]) == \
        ("mac2-m2.metal", "eu-central-1a", "1", "off")
    assert p["TagSpecification.1.ResourceType"] == "dedicated-host" and api.hosts[host]["tags"] == LABELS
    with pytest.raises(NotAllowed, match="HostLimitExceeded"):
        cloud.allocate_host("mac2-m2.metal", "eu-central-1a", LABELS)
    assert cloud.check_host("role=mac-host", "eu-central-1a") == "ami-0mac" and "DescribeSubnets" not in api.calls
    mac = cloud.run_on_host(host, "mandately-mac", "role=mac-host", "mac2-m2.metal", "eu-central-1a", LABELS)
    p = api.params["RunInstances"]
    assert mac == "i-0mac" and (p["ImageId"], p["Placement.HostId"], p["Placement.Tenancy"], p["InstanceType"]) == \
        ("ami-0mac", host, "host", "mac2-m2.metal")
    assert (p["InstanceInitiatedShutdownBehavior"], p["SecurityGroupId.1"], "UserData" in p) == ("stop", "sg-1", False)
    [found] = cloud.hosts({"mandately": "abc123"})
    assert (found["id"], found["type"], found["zone"], found["machines"]) == (host, "mac2-m2.metal", "eu-central-1a",
                                                                              ["i-0mac"])
    assert found["allocated"].isoformat() == "2026-12-07T09:02:00+00:00" and cloud.hosts({"mandately": "x"}) == []
    api.unreleased = 1
    with pytest.raises(NotReady, match="Client.InvalidHost.Occupied: The host has instances"):
        cloud.release_host(host)
    cloud.release_host(host)
    assert api.hosts == {} and api.calls.count("ReleaseHosts") == 2


def test_aws_hosts_refuse_with_writes_off_and_an_image_id_is_taken_as_it_is(tmp_path):
    api = EC2Hosts()
    off = ec2(api, tmp_path, writes=False)
    for call in (lambda: off.allocate_host("mac2-m2.metal", "eu-central-1a", LABELS),
                 lambda: off.run_on_host("h-1", "m", "ami-1", "mac2-m2.metal", "eu-central-1a", LABELS),
                 lambda: off.release_host("h-1")):
        with pytest.raises(WritesOff):
            call()
    assert api.calls == [] and aws._host_image("ami-0abc") == ("ami-0abc", ())
    assert aws._host_image("role=mac-host, golden") == (None, (("role", "mac-host"), ("golden", None)))


def test_aws_runs_the_mac_in_a_subnet_of_the_hosts_zone_with_the_connections_group(tmp_path):
    api = EC2Hosts()
    api.full = {"subnet-a1"}
    cloud = ec2(api, tmp_path, subnet=["subnet-b1", "subnet-a1", "subnet-a2"], address="private")
    assert cloud.check_host("role=mac-host", "eu-central-1a") == "ami-0mac"
    host = cloud.allocate_host("mac2-m2.metal", "eu-central-1a", LABELS)
    assert cloud.run_on_host(host, "mandately-mac", "ami-0mac", "mac2-m2.metal", "eu-central-1a", LABELS) == "i-0mac"
    assert api.ran_in == ["subnet-a1", "subnet-a2"]          # subnet-b1 is in another zone; subnet-a1 is full
    p = api.params["RunInstances"]
    assert {k: v for k, v in p.items() if k.startswith("NetworkInterface.")} == {
        "NetworkInterface.1.DeviceIndex": "0", "NetworkInterface.1.SubnetId": "subnet-a2",
        "NetworkInterface.1.AssociatePublicIpAddress": "false", "NetworkInterface.1.SecurityGroupId.1": "sg-1"}
    assert "SecurityGroupId.1" not in p and p["Placement.HostId"] == host
    assert ec2(EC2Hosts(), tmp_path, subnet="subnet-a1").machines._net("subnet-a1")[
        "NetworkInterface.1.AssociatePublicIpAddress"] == "true"


@pytest.mark.parametrize("setting,zone,missing,says", [
    ({"subnet": ["subnet-b1"]}, "eu-central-1a", False,
     "no subnet of `cloud.subnet` (subnet-b1) is in eu-central-1a, the host's zone"),
    ({"subnet": "subnet-zz"}, "eu-central-1a", False, "a subnet of `cloud.subnet` (subnet-zz) is not in eu-central-1"),
    ({}, "eu-central-1a", True, "no image of this account carries role=mac-host in eu-central-1"),
])
def test_aws_checks_the_image_and_the_zones_subnet_before_a_host_is_allocated(tmp_path, setting, zone, missing, says):
    api = EC2Hosts()
    api.no_image = missing
    with pytest.raises(Missing, match=says.replace("(", r"\(").replace(")", r"\)")):
        ec2(api, tmp_path, **setting).check_host("role=mac-host", zone)
    assert "AllocateHosts" not in api.calls and "RunInstances" not in api.calls
