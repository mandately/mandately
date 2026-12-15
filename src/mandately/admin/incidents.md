<!-- area: 440 Work Incidents -->
<!-- counted: 50 Incidents -->
<!-- count says: 30 Beside Incidents, it is the incidents open and not yet resolved. -->
<!-- in docs/workspace-management/the-app.md: app 80 -->
## Incidents

Incidents, under Work, shows each incident open now, from its alert or its filing to closed, and those closed in the
last 30 days. It reads your ledger, so
it comes from your stack, on its page or through `mand admin`, and says when it was read: "As of 10:42", with Read again. Every row names the rule
that decides it, with its file, such as `lifecycle.yml incident.states` or `shift.yml triggers.sev1`.

From the top:

| part | what it shows | the rule |
|---|---|---|
| A shift stands | what raised the shift and when, by which trigger, such as "Raised by WX-61 (critical) at 09:58, by the sev1 trigger", which kinds of work start first and which classes keep their place, and when it ends. End the shift says `shift end` on your control issue. | `shift.yml` `triggers.<name>` and its `starts_first` (for a shift a trigger raised), `starts_first` (for a person's `shift`) and `keeps`, `core/control.py` `control.shift_end`, `people.yml` `roles.release` |
| Each incident | the most severe first, Sentry's `fatal` before `critical`: its severity, and "now high" where it last fired at another; its issue and name, who holds it (the Ops agent) and where it came from: Sentry, a Grafana alert, an uptime probe, your main's checks or the board. An incident that fired again after it resolved says how often, and one that reopened soon after its close says when. Then its state on the path, Open, Triaging, Waiting, Resolved and Closed, with the time it entered each. | `lifecycle.yml` `incident.states`, `connections.yml` `alerts` (its source's own entry, such as `alerts[1]`), `lifecycle.yml` `main.incident` |
| What is true of it now | "untriaged 40 min" while no triage note is on its issue and nobody said `triaged`; "fix WX-59 in review" once a change or an issue names it as its fix, or a person linked it; "watched 2 quiet passes" once its alert stopped firing. | `core/health.py` `health.untriaged`, `core/incidents.py` `fixes_incident`, `connections.yml` `alerts.resolve_after` |
| Its acts | Mark triaged while nobody has, Mark resolved until it is, and Close; under Add a note or link its fix, a note and its fix, an issue such as WX-59 or a change such as acme/api#12. A red main's incident takes a note alone, and an issue filed under the `incident` playbook a note and Close. | `core/incidents.py` `said`, `people.yml` `roles.prod` |
| Open an incident | its severity, sev1 to sev3, and what is wrong. Open the incident says `incident sev2: <what is wrong>` on your control issue. On its next pass the watch files its issue for Ops with its triage note, as for an alert, and asks the owner when nobody triages it. | `core/incidents.py` `said`, `people.yml` `roles.prod` |
| No incident is open | the change fail rate this week: "Change fail rate this week: 1 of 2 deploys." While an incident waits for its fix, it says the rate is open, and why. | `core/metrics.py` `dora` |
| Closed in the last 30 days | folded under the open incidents, with how many: "Closed in the last 30 days (3)". Open it for one line per incident that closed in those days, the newest first. Each line has its severity, issue and name, source, how long it was open, the day it closed, how it ended and its fix. How it ended is done or cancelled, as its issue closed, or main green again. The issue holds the rest. With none closed, there is no fold. | `cli/incidents.py` `CLOSED_DAYS` (Mandately's own default), `lifecycle.yml` `incident.states`, `core/incidents.py` `fixes_incident` |
| No alerts source | "Your rules name no alerts source, so incidents are filed on the board by people.", with a link to Integrations. | `connections.yml` `alerts` |

An issue a person files on the board under the `incident` playbook shows here too, held by whoever it is assigned to.
A fix is marked so the change fail rate counts it: Ops sets `fixes_incident` on the fix's issue to the incident's issue,
and the deploy that was live when the incident opened counts as failed once the fix ships.

End the shift follows the pattern for a word above: kept on the ledger as you, said on your control issue, and recorded
on the watch's next pass. A word you said shows as said at once. Only a person who holds `release` in `people.yml` may
say `shift end`. For anyone else the button is switched off, naming who may.

Each act on an incident is the same: your word on the incident's issue (`triaged`, `resolved`, `closed`, `note: ...`,
`fix WX-59`), or on your control issue to open one, as if you typed it there on the board. The watch records it as
yours on its next pass and posts it on the issue, so Ops and your board read the same. Close closes the incident's issue
on your board as done, and the incident closes with it. Only a person who holds `prod` in `people.yml` may act on an
incident; the owner always does. A word that would change nothing, such as `triaged` twice or a fix Mandately has not
read yet, is refused in words and nothing is kept. How an incident moves is in
[Incidents](../work-and-ships/incidents.md), and what raises a shift in [The shift](../work-and-ships/the-shift.md).
