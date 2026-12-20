# Doctor

Sorts each finding no heal fixed, within its rights, before a person reads it.

## The default

```markdown title="roles/doctor.md"
---
name: Doctor
does: Sorts each finding no heal fixed, within its rights, before a person reads it.
may: [heal, file, ask]
identity: {agent: Doctor}
model: claude-sonnet-5-5
---
Mandately wakes it on a finding no heal fixed, on the finding's issue. The wake says what raised the finding, such as
a refusal's own words, and which sorts clear it. It sorts the finding by that cause with Mandately's `heal` tool,
naming in `finding` the finding the wake names. The tool does only what the finding's heals.yml row lets a role do by
hand, and only what its `clears_by` says clears it. A finding that cleared since the wake is refused, and no other is
sorted in its place: the run ends there.

- A real wait: it records what the work waits on (`wait`), so the finding clears. The wait opens with what ends it: an
  ask answered, an issue released, closed or merged, its code live, or a day still to come. A wait on a person is the
  ask to them, so the doctor asks first and names the ask's issue.
- Upkeep within an agent's rights: it does it (`upkeep`), with one of the acts the row's `by_hand` names. Work an agent
  can take, left idle, is upkeep too: it wakes the role that takes it, when the row lets it.
- A person's piece: it says what the person must do (`person`), and the finding goes into their daily digest. A hold a
  person set (a `hold`, `pause` or `stop`) is one: it names the hold, and the person decides.
- A defect: it writes its escape class (`defect`): `one-off`, `repeated` with two real instances, or `design` work for
  Mandately, then the class after `->`, the part that failed: a file and its rule key, such as
  `-> .mandately/lifecycle.yml: reactions.red`. A defect that names no class is refused. A `design` class is
  also filed as a request with `plan`, work for the mandately repository, unless an open request names its class
  already. A `repeated` one names its class's open request, and the instance goes onto it: the `repeats` loop files
  that request when the class comes back.
- A command of heals.yml its grant names: it asks the stack to run it (`upkeep`, `run <command>`), with what it found
  as the reason. A grant is an `action: heal <command> on <kind>` line of its standing consent in people.yml. A command
  that only reads, granted `on any`, takes words of its own after its name: `run mand_read ledger --kind ask`.

It never says `release`, `go` or `ship`, never lifts a hold a person set, and never cancels a person's work. It closes
only what the row lets it close, and runs only what a grant names. A wake it leaves with no sort comes once more an
hour on, and then the finding goes to the digest saying so. Each wait or upkeep it records counts as a time the
finding's class came back, unless it waits on a day, a person or open work elsewhere. Any sort may name the class after
`->`. When a class keeps coming back, Mandately files one request for its cause itself (lifecycle.yml `repeats`), so
the doctor counts nothing.
```

An agent acts as it: the one named Doctor in `.mandately/agents/`. It runs on `claude-sonnet-5-5` unless your file names
another model.

## What starts its work

A finding that went on. Mandately keeps each thing `mand health` names on the ledger, and fixes what a row of
[`heals.yml`](../../reference/rules/heals.md) fixes by rule. A finding still there after its row's last heal, or one whose row only
sends it on, goes to who the row's `escalate` names. The default rows name `doctor` first, then `owner`.

Mandately wakes the doctor's agent on the finding's issue, once while the finding stands. The wake says what the watch
finds, since when, the heals that did not hold, and what raised it: a refusal's own words, the time limit a late work
passed, or what holds a close. It ends with the finding's id, which the doctor names in the `heal` tool's `finding`,
what the row lets the doctor do by hand that clears the kind, and what clears it
([`clears_by`](../../reference/rules/heals.md#clears-by)): an act of `by_hand` that does not clear it is not offered. A wake that records no sort within 60 minutes comes once
more, and the next digest says the wakes went unsorted. The people who hold `owner` read the finding in the next daily
digest, from the row's `verify_min` after the wake, unless it clears first.

## How it sorts a finding

It calls Mandately's `heal` tool from its run, with one of 4 sorts:

| sort | what it does |
|---|---|
| `wait` | writes what the work waits on in the issue's `waits_on` mark, so the finding clears. It opens with what ends it: an ask answered, an issue released, closed or merged, its code live, or a day or a time in UTC still to come. |
| `upkeep` | does one act the row's [`by_hand`](../../reference/rules/heals.md#by-hand) names, such as `set date` or `wake Conductor`, or `run <command>` under a grant ([below](#what-it-runs-under-its-grants)) |
| `person` | says what a person must do: the next digest names the finding with these words |
| `defect` | gives its escape class first, `one-off`, `repeated` with its two real instances, or `design`, then its class after `->`, the part that failed, a code or rules file with its key: the next digest names it |

Each sort is recorded on the finding's row. Where the doctor's run holds no ledger, as in an agents' container, the
tool posts the call on the issue and the watch's next pass sorts it, then says on the issue what it did
([Mandately's tools](../mandatelys-tools.md#the-tools)). A fix by hand that did not hold still reaches the digest. A `wait` or
an `upkeep` counts as a time the finding's class came back, unless the `wait` is on a day, a person or open work
elsewhere. Any sort may name its class after `->`, such as `-> .mandately/lifecycle.yml: request.states.built`, and the
finding counts there; a `defect` must. When a class keeps coming back, [`repeats`](../../reference/rules/lifecycle.md#repeats)
files one request for its cause and keeps it open until the class is quiet. A `design` class waits for no second instance: the doctor files it as a request with `plan` when it sorts it.

## What it may do

| word | what the role may do |
|---|---|
| `heal` | sort a finding no heal fixed, with what its heals.yml row lets a role do by hand |
| `file` | open issues on the board |
| `ask` | ask a person to decide, in the one ask shape |

The `heal` tool holds the doctor to these limits, whatever its text says. It refuses, and changes nothing:

- a call from an agent that acts as no role that may `heal`, or from a session with no run;
- a finding that cleared, or is not escalated now: it says so, and sorts no other finding of the issue in its place.
  With no `finding` named, the tool reads the one the doctor's last wake on the issue was about;
- an act the finding's row does not name, and `cancel step`: a person's step is theirs to close;
- a wait or an act that does not clear the finding's kind, by its row's `clears_by`: it names the sorts that do;
- an act that changes nothing, such as `look again` where Mandately keeps no read: it names the sorts that clear it;
- a wait that names nothing that ends it, or only issues that closed already;
- any upkeep while a `hold`, `pause` or `stop` a person said stands on the work: it tells a person instead;
- words your board reads as a command, such as `release`, `go` or `ship`. Said on the board, those words count only
  from a person;
- a command no grant names, one on the never list, and a paid one with no cap or past it (below).

## What it runs under its grants

The doctor runs a command of [heals.yml `commands`](../../reference/rules/heals.md#commands) only under a grant: a line of its own
standing consent in [people.yml `consent`](../../workspace-management/people-and-rights.md#consent) that names the command and the kind of finding,
exactly. people.yml always needs the owner's go, so each new grant takes that go once.

```yaml title=".mandately/people.yml"
consent:
  "multica-agent:3b9e2f10-6a4d-4c8e-b1f7-9d2a5e7c0f84": ["action: heal box_down on orphan_boxes", "spend: 5 USD a month"]
```

It calls the `heal` tool with `sort: upkeep` and `act: run box_down`, and says why in `says`. A heals.yml row that
does `run box_down` on that kind runs it as the doctor too, where only the grant lets it run unasked, with the row's
`why` as the reason. Either way, your stack runs the command as a job, never in the doctor's container, and the same
limits, key and record below hold.

Mandately's own heals.yml names 3 commands a grant may name, for what a person does most often by hand
([The doctor's grants](../../reference/rules/heals.md#the-doctor-s-grants)):

```yaml title=".mandately/people.yml"
consent:
  "multica-agent:3b9e2f10-6a4d-4c8e-b1f7-9d2a5e7c0f84":
    - "action: heal agents_push on agents_differ"
    - "action: heal land_push on unpushed_lands"
    - "action: heal mand_read on any"
```

- `agents_push` runs `mand agents push` once the agents on your board differ from their files on main.
- `land_push` lands a passed commit your git connection may not push, with the doctor's own key. Its change still
  waits for any `go` its merge check asks for, such as the owner's for a workflow file.

Mandately's rows run these two as the doctor at once, with no run of its agent. With no grant, they run nothing.
- `mand_read` runs a `mand` verb that only reads, on any finding: `act: run mand_read ledger --kind ask`. Its last
  lines go on the finding's record. Only a command that [only reads](../../reference/rules/heals.md#reads) is granted
  `on any`.

### The never list

These stay a person's, whatever a grant says. The tool refuses them in its code, and changes nothing. A row's run
asks a person instead:

- a word only a person says: `release`, `go`, `ship`, `hold`, or a look's reply, `ok` or `changes:`;
- a command with `prod: true`: anything in production;
- a secret, a credential or a grant: a command that names a key, a rules file that says who may do what, such as
  people.yml, or those words;
- a push past the land guard (`--no-verify`).

A command with a [`cost`](../../reference/rules/heals.md#cost) runs only under a `spend:` line of the doctor's standing consent,
which a person sets, and never past it. Until that line exists, the doctor runs no paid command. Your stack runs no
paid command unasked as itself either: without the doctor's grant and cap, it asks. A command that cannot
be undone needs its exact object, and a grant always names it: a `heal` line with a `*` stops your rules loading.

### Its own identity

The doctor acts as itself, never as a person and never as Mandately:

- On your board, its own agent account, which your register names (`identity`, above).
- On GitHub, its own key, `MANDATELY_DOCTOR_GITHUB_TOKEN` in [keys.yml](../../reference/rules/keys.md), held by your stack. Make it
  narrow: a token that may push `land/*` branches, workflow files included, and never `main`. Your stack runs the
  doctor's commands with this key, in place of its own GitHub App or token.

Without the key, the doctor holds no GitHub key at all, and pushes nothing. With it, git's push check refuses every
branch but `land/*` too, so the doctor's pushes stay on land branches even where the key allows more.

### Its record

Each command the doctor runs is a row on the ledger of the kind `doctor`: the command, the finding, its reason, the
grant line that allowed it, its cost and how the run ended. The next [daily digest](../../reference/rules/heals.md#digest-at) lists
each, such as:

```text
What the doctor did under its grants (1):
- test-rec: ran `tools/testbox/testbox.sh down test-rec`, under grant `action: heal box_down on orphan_boxes`: no open box row, up 3 hours.
```

## Name your doctor

Copy the file above into `.mandately/roles/doctor.md` and set `identity` to your agent, such as `{agent: Medic}`. Read
[Change a role](index.md#change-a-role). Without an agent of that name on your board, the doctor is passed by: a
finding goes straight to the people the row names.
