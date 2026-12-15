# Incidents

An incident is an alert that fired: a Grafana alert, a Sentry issue that is new, regressed or escalating, or a probe
of one of your addresses that fails. Your alerts connection reads them (connections.yml `alerts`). Each becomes a row
on your ledger and an issue on your board for the agent that acts as Ops (`roles/ops.md`). lifecycle.yml names the
states it moves through (`incident`) and how your team marks the fix (`fixes`).

Work > Incidents opens with a line of numbers: the incidents open now (the count beside Incidents in the menu), those
resolved that have not closed yet, those closed in the last 30 days, and how many of those had a fix. A shift that stands comes first. Then what is open now: each open incident with its holder, its source
and its path, or that none is open and what the watch reads. A table by source counts the incidents each source closed
in the last 30 days, their median time open and how many had a fix. Under it is the change fail rate this week. Then
the closed incidents follow, grouped by the week each opened, the newest week first. Each is one line with its
severity, its name, its source, its path as five dots, how long it was open and how it ended. The chevron opens it: its
path with the time it entered each state, when it opened and closed, who held it, the rules it reads, its issue and its
fix. A week folds by its heading and keeps its count.

<!-- figure: incidents | Work > Incidents in a busy week: each incident from its alert to closed, and the shift one raised -->

## Where an incident comes from

An alert. With an `alerts` connection in `connections.yml`, each pass of `mand watch` reads the alerts firing in your
Grafana, the new, regressed or escalating issues in your Sentry, or the probes on your public addresses that fail. Each
new one becomes an incident on the ledger and an issue on your board, assigned to the agent named Ops.
Assigning the issue starts its run. The issue holds one triage note:

- what fired, its severity and since when, with its labels and links;
- the triage guide to follow, the path your `triage` setting names;
- "Read production and change nothing";
- how to mark the fix: file it as its own issue, with the metadata `fixes_incident` set to the incident's issue. Read
  [Change fail rate](../insights/how-reports-are-derived.md#change-fail-rate);
- how to close it: write the outcome on the issue and move it to done.

Mandately notes on the same issue when the alert fires again or stops firing. Closing the issue closes the incident
with its outcome. An alert that fires again after its issue closed gets a new issue, which links the old one. The
board's writes must be on: with `writes: false`, the incident is recorded and nothing is posted. Read
[Alerts](../integrations/alerts.md) for each setting.

If you retire this role, or give it to Mandately itself, or your board has no agent of its name, the issue opens
unassigned. The owner then gets one ask on it.

A person opens one too: Open an incident on Work > Incidents, or `incident sev2: checkout fails` on your control issue.
Its issue is filed for Ops with its triage note on the next pass, as an alert's is. It goes in the project your first
alerts source names, with its metadata, and the note names its triage guide. A person who files an issue on the
board under the `incident` playbook opens one as well; it is held by whoever it is assigned to.

## Act on an incident

A person who holds `prod` in `people.yml` acts on an incident on Work > Incidents, or with the same word on its issue on
the board: Mark triaged (`triaged`), Mark resolved (`resolved`), Close (`closed`), a note (`note: <what you found>`) and
its fix (`fix WX-59`). Each is recorded as that person's word on the watch's next pass, and the page's word is posted on
the issue, so Ops reads it there. Close closes the issue on your board as done, and the incident closes with it. Read
[On an incident](../reference/words-and-levers.md#on-an-incident) for each word.

## Severity

Each incident keeps the severity its source gives it: a Grafana alert's `severity` label, or a Sentry issue's level. A
probe gives none, and the triage note says "not given". Your rules read it where a row names it, as
`severity=<value>`:

- A [shift](the-shift.md) trigger raises the shift on it. The default pack's `sev1` trigger raises it for an incident
  of severity `sev1` or `critical`, until the incident is resolved.
- The incident playbook in `playbooks.yml` runs the incident's own work, and its `diagnose` phase produces its
  severity and cause.

A red main is an incident too, with no alert: your lifecycle.yml `main` block's `incident` rows give its severity, `sev
2` by default, while a check stays red after its re-runs. Read [When main is red](landing.md#when-main-is-red).

## Its states

Mandately moves an incident between 5 states, the `incident` block of lifecycle.yml:

- `open`: on the ledger, with no issue yet. The board's writes are off, or the board did not take the issue.
- `triaging`: its issue is with the Ops agent, or with the person it was assigned to.
- `waiting`: nobody triages it, so the owner was asked.
- `resolved`: the alert stopped firing. The issue stays open until someone writes the outcome and closes it.
- `closed`: its issue closed, and the incident keeps the issue's outcome.

Give a state an `owner` and a `timeout_h` to be asked when an incident waits there too long, and `limits` to wake an
agent first. A limit acts on the incident's issue: `then: wake assignee` on `resolved`, with `counts: work`, wakes the
agent that holds it once per incident, to write the outcome and close it. Read [`incident`](../reference/rules/lifecycle.md#incident) for the block, and [Timeouts](../reference/rules/lifecycle.md#timeouts).

## Mark the fix

The fix is work of its own: Ops files it as its own issue, with the metadata `fixes_incident` set to the incident's
issue. A merged commit whose message carries the line `Fixes-Incident: WX-58` marks its change the same way, where
your GitHub connection reads merges, and `fix WX-59` on the incident's issue names a fix from the incident's side. What marks a change as a fix is your lifecycle.yml `fixes`. A change carrying the mark, on itself or on the
issue it names, means the deploy before it failed, and the report counts it in the
[change fail rate](../insights/how-reports-are-derived.md#change-fail-rate). Any one match counts:

- `labels`: a label on the pull request or the issue. The default pack names `hotfix` and `incident`.
- `projects`: a board project that holds only incidents.
- `metadata`: a board field and the value, or a list of values, that marks a fix, or `"*"` for any value.

Until a change or an issue carries the mark, the change fail rate shows no signal. Read
[`fixes`](../reference/rules/lifecycle.md#fixes) for the block.
