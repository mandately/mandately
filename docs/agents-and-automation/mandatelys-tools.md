# Mandately's tools

Mandately's MCP server gives your agents tools for what only an agent can do: read its brief, check a path, ask a
person, leave its note. The tools are Mandately's own code, so no rules file adds one. Who may call `plan`, `review`
and `heal` is your register's: each role's `may` in `roles/<role>.md`.

## Add Mandately's tools to Multica

Multica keeps a library of MCP servers for your workspace, and each agent gets the ones you give it. Once your rules
are on, one command does it all:

```bash
mand agents push
```

It adds Mandately's server to the library when the library lacks it, then gives it to each agent in
`.mandately/agents/`. It makes each agent your board lacks, too: read [Your agents' definitions](agents-as-files.md#your-agents-definitions).
`mand ready` names each agent that still lacks the server.

It needs `writes: true` for the board, and a Multica login with the rights for each change. A workspace owner or admin
makes agents and adds a server to the library. An agent's owner or an admin changes that agent: its instructions,
its skills and its servers. So the install guide makes the Mandately account an admin.

You need `mand` installed on the machine where Multica's daemon runs your agents, on the daemon's PATH. The server reads
your rules as merged on main, from the repository Multica clones for each run, and it reads the issue with the run's own
Multica login. Where the watch's ledger is on that machine, the tools also hear the words people gave on your stack's
page, which never reach the board: a `release` there counts for `brief` and `plan` as one on the board. The runner
counts a `release` there the same way before it starts a job.

In the watch week, Mandately changes nothing on your board, so the push waits. To give your agents the tools before
then, add the server by hand:

::: steps
::: step Write the server's entry
Save this as `mandately-mcp.json`:

```json title="mandately-mcp.json"
{"command": "mand", "args": ["mcp"]}
```
:::

::: step Add it to your workspace's library
A workspace owner or admin runs:

```bash
multica workspace mcp add mandately --server-config-file mandately-mcp.json
```

Then find its id:

```bash
multica workspace mcp list
```
:::

::: step Give it to each agent
For each agent, with its id from `multica agent list`:

```bash
multica agent mcp add <agent-id> <server-id>
```

Its next run starts the server with the run. Until your rules are on, each tool answers that they are off.
:::
:::

If your `connections.yml` names a board `server`, it must be the Multica server your agents' runs use.

## The tools

Each tool checks its input against its schema first. A call that does not fit says why and does nothing. Each tool
works on the issue it is given, or the issue the branch names. In the watch week, every tool answers that your rules
are not on yet, and does nothing.

| tool | what it does | what it returns |
|---|---|---|
| `brief` | Reads the issue from your board and your rules for it. | Its state, its impact class and whose word it needs to start and to merge, whether it waits for a `release` or is on hold, its consent, the paths that always need the owner's go, and the asks on it with their replies. The consent is the one its release bound, read from the line each release posts ([Consent at release](../intake/consent.md#consent-at-release)). |
| `bounds` | Checks paths before the agent changes them. | For each path: inside the issue's consent, outside it, or always needing the owner's go. |
| `ask` | Asks a person to decide, in the one ask shape: what to decide, why it is theirs, the replies with what each does, the one it recommends, and what happens with no answer. It goes to one person whose work it is, when they hold the ask's kind as a right in `people.yml`, else to one who holds it, as an ask issue under the issue, assigned to them. When the board refuses that assignment, the ask issue is filed unassigned and its comment mentions them. The ask issue goes into the issue's `after` mark in the same call, so the work waits for the answer. A wait the agent writes naming it is then no [`own_item_waits`](../reference/rules/heals.md#work-that-does-not-flow) finding, and the answer wakes the agent once. When the board refuses that write, the answer says so and the ask stays posted. Read [Ask](../intake/asks.md#when-mandately-asks) and [People and rights](../workspace-management/people-and-rights.md#ask-to). | Who it asked, the ask issue, the comment it posted and the `after` it wrote. |
| `step` | Files one thing only a person can do as a step for them, under the issue: what to do, the command that does it on their machine, what its output shows when it worked, the files it sends back (`returns`), and the word they reply. With `action`, the step says it carries out the act an `action:` line of the work's consent names: work whose consent names one closes only once such a step is done. It goes to the person the agent names, one of your rules' people. With none named, it goes to the owner, unless the row for `*` in [`ask_to`](../workspace-management/people-and-rights.md#ask-to) names `filer`: then to the work's person, else the next match in that row, then the owner. The step is filed with nobody assigned and names its person, so it is on their [Inbox](../workspace-management/the-app.md#inbox) on the stack and stays out of their board Inbox, which holds asks only. With `after`, `after_kind: code` or `day`, it reaches them once what it waits for is met, as work waits (`after_kind: code` waits for the deploy where your rules read one, so leave it out when the merge is enough); a `do` that opens with a condition, such as "Once WX-12 has merged", and names none of them is refused. Read [A step that waits](../work-and-ships/steps-for-a-person.md#a-step-that-waits). | The step's key. The person does it with `mand runner steps`. |
| `note` | Posts the agent's end note on the issue: what it did, what it changed, what it checked, and what is still unchecked. A run that found nothing for it to do, such as a wake on work that waits for its merge or for a person, leaves no note. With `waits_on`, it first records what the work waits on in its `waits_on` mark, as the doctor's `wait` does: the answer to a time limit's wake. The wait opens with what ends it: an ask answered (`answered WX-9`), an issue released, closed or merged (`released WX-7`, `merged WX-7`), its code live (`live WX-7`), or a day or a time in UTC. A wait on a person is the ask to them: ask them first, then name the ask's issue. One that names nothing that ends it is refused, and so is one whose end came already. With `class_fix`, work for a repeat request says which class fix it is, in a line of its own: `Class fix:` with `rule row`, `new kind`, `adapter`, `reply binding` or `verifier`, then what it covers beyond the times listed. | The comment it posted, and the wait it recorded. |
| `propose` | Proposes new text for one file under `skills/` or `docs/`, with why it should change. It opens a pull request on a new branch, with one commit that sets the file to exactly that text, and names the issue in its title. It writes nothing to main. | The pull request, its address and its branch. It says when the file is outside the issue's consent, and whether the merge check then fails until a person adds a scope line for it ([`consent_scope`](../reference/rules/classes.md#consent-scope)). It also says when the file always needs the owner's go. |
| `inbox` | Lists what waits on a person: the owner, unless the agent names another person your rules name. It reads the ledger the watch keeps and changes nothing. | Their open asks with the replies each takes, each exception's ask marked with its kind (check, appetite, cost, rework or shift), their open steps but those that wait, the issues waiting for their release, and the issues assigned to them that are neither an ask nor a step. Then, apart under `Reads:`, the reads of the last 7 days, for a person who may `release`: they never count as what waits. Read [Zoom and exceptions](../planning/appetite-and-zoom.md). |
| `review` | For the Reviewer's or the Steward's run: posts its review of a change on the change's issue, at the commit it reviewed, by its full 40-character hash: `pass`, or `changes` with its findings. The merge check counts it only from your Reviewer or your Steward, and only while that commit is the change's latest. Work with nothing to land, such as a read, is passed with `lands: none` and no commit: it closes once nothing on it is open, and it is refused while a change names the issue or a builder's branch of it has a commit main lacks. A closed issue takes no review: file more of its work as a new request with `plan`, or ask a person to reopen it. A pass of work for a repeat request that adds engine code, net of what it deletes there, is refused until its builder's end note names its class fix: a line the Reviewer, or anyone but the builder, writes counts for nothing. Any pass of such work waits until the request's plan has filled `## The class` and a `## Done when` that names more than the issues it lists. Read [A fix for a repeat request names its class](../reviews/the-reviewer.md#a-fix-for-a-repeat-request-names-its-class), [Pass work with nothing to land](../reviews/the-reviewer.md#pass-work-with-nothing-to-land), [Merge after the Reviewer's check](../reviews/how-a-change-merges.md#merge-after-the-reviewer-s-check) and [The Steward](../reviews/the-steward.md). | The comment it posted, and the commit it names. |
| `plan` | Before a request is released, posts the Planner's draft of it: its playbook, class, kind of work and consent, each with what it was proposed from. Once it is released, files its plan: each item a sub-issue under it, with a title, the brief it is built from, the role it goes to, what it waits on in `after`, an item by its number and an issue outside the plan by its key (each item's close, which is its merge, the request itself, planned onto itself, by its own land, and another issue's close; with `after_kind: code`, their code live where it runs, not their close: its `after_kind` mark. Where your rules read a deploy, live is that deploy, production for a product repository, so leave `after_kind` out when the merge is enough), the day or the time it waits until (its `waits_on` mark: never an issue, which goes in `after`, and never a person, who is asked once the item is filed; a brief's first line holds nothing) and what it serves. A key of the request or above it, of no issue, or of work that waits back on the item is refused, naming the chain. Then it posts the plan on the request. It also files new work the run found, with `request`, its `## Consent` block written from the call's values. Only the agent of a role that may `plan` calls it, from its run on the issue. | The draft it posted, the keys it filed and the plan in order, with a line for each 2 items that name the same file and wait on neither, or the new issue's key. Read [The Planner's draft](../intake/write-a-request.md#the-planner-s-draft), [New work, filed with its consent](../intake/write-a-request.md#new-work-an-agent-files) and [How a plan becomes work](../planning/plans-and-items.md). |
| `explain` | Records why your rows and your control plane differed on the issue's admission or class, when the difference is no fault of the rows. It goes on the watch's ledger beside the comparison, and the [widening on evidence](../work-and-ships/who-starts-first.md#widening-on-evidence) counts that difference as explained. It names the issue's one difference without an explanation, or the comparison the agent names by its event. A run explains only on its own issue. | The difference it explained, or who explained it already. With several waiting and none named, the refusal lists their events. |
| `heal` | For the doctor's run, on a finding that went on to its role: sorts it. `wait` records what the work waits on in its `waits_on` mark, opening with what ends it; `upkeep` does one act the finding's [heals.yml row](../reference/rules/heals.md#by-hand) lets a role do by hand; `person` says what a person must do; `defect` gives its escape class: `one-off`, `repeated` with its two real instances, or `design`. A person's piece and a defect go into the next [daily digest](../reference/rules/heals.md#digest-at) with its words. Only the agent of a role that may `heal` calls it, from its run on the finding's issue, naming in `finding` the finding its wake named; a finding that cleared since is refused, never another sorted in its place. Read [The doctor](roles/doctor.md). | What it did. A `wait` or an `upkeep` is a heal on the finding, which [`repeats`](../reference/rules/lifecycle.md#repeats) counts. |
| `rerun` | Asks the Integrator to run the failed jobs of the agent's change again at its latest commit, when the agent reads the red as flaky. The Integrator does so on its next pass while a required check is red there and the commit has re-runs left: [`reruns`](../reference/rules/lifecycle.md#change), 2 by default, its own re-runs counted. An update of the change spends none. When the change's box check failed at that commit, its test box runs the check again once a commit, and the Integrator runs a red check's failed jobs as well: read [A FAIL that runs again after a fix](../work-and-ships/test-boxes.md#a-fail-that-runs-again-after-a-fix). Read [A required check that is red](../work-and-ships/landing.md#a-required-check-that-is-red). | That it asked, and which re-run of the commit it is, or that the box check runs again. Once the commit's re-runs are spent, it says so and asks nothing. |

`inbox`, `explain`, `heal` and `rerun` use the ledger that `mand watch` keeps in the state folder:
`~/.local/share/mandately/<owner>-<repo>/`, or `$MANDATELY_HOME`, or the folder `--state` names. None makes a ledger of
its own. Where the server holds that ledger, the watch's machine or `mand mcp --state` set to the watch's folder, they
read and write it directly, and `explain` posts nothing on the board.

An agent's run usually holds no ledger: Multica's daemon runs it on another machine, or in a container that reaches
your board and never your stack's database. There, `explain`, `heal` and `rerun` first make every check they can from
the board, then post the call on the run's issue, as the run's own login. The watch's next pass reads that comment,
runs the same tool as that agent with its own ledger, and says on the issue what it did or why it did not. It counts
only from an agent's login: the same comment from a person does nothing. `inbox` only reads, so with no ledger it says
so and reads nothing. In a session you start by hand with no ledger, all four say there is none and do nothing.

An ask is refused, with the reason, unless it is clear: one decision, exact replies, one of them recommended or
none with the reason, and at most 150 words before its details. An ask for `go`, `ship` or `release` offers a reply
that begins with that word. An equal ask that is still open is not posted again. Once a person answered it, the
same question asked again opens with "Asked again:", who answered, their reply and when, and the tool tells the
agent that answer.

A review is refused, with the reason, and posts nothing when its commit is not a full 40-character hash, when `changes`
comes without findings, when a finding looks like it holds a credential, or when the run is not your Reviewer's.

The tools that post, `ask`, `step`, `note`, `review` and `plan`, post as the run's own Multica login, and a run posts
only on its own issue. `heal` writes as that login too, on the finding's issue only: a mark, a wake or a closed ask's
issue, as the finding's row allows. A call the watch runs for a run with no ledger writes as the watch's login. None of them posts a credential: a text that looks like one is refused. A step's command reads its secret on
the person's machine.

## Read more

- [Agents as files](agents-as-files.md): the three layers, and the push that gives each agent the tools.
- [The wake hook and the brief](the-wake-hook-and-the-brief.md): the same brief in a session a person starts.
- [What a role may do](roles/index.md#what-a-role-may-do): the words of `may`.
