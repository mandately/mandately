# Alerts

Grafana, Sentry and uptime probes: the sources whose alerts become incidents. The rule is `connections.yml` `alerts`,
and each source reads its own token on the machine: `GRAFANA_TOKEN`, `SENTRY_AUTH_TOKEN`, and `HCLOUD_TOKEN` for a
server it may reset.

Optional: `alerts`, the alerts source Mandately reads, so an alert that fires becomes an incident with its issue on your
board, for the [Ops](../agents-and-automation/roles/ops.md) agent to triage. It needs a `board`, and files nothing until the board's `writes`
is `true`. Until then each incident is recorded on the ledger and nothing is posted.

Name a source: your Grafana's alert rules, your Sentry's issues, or uptime probes on your public addresses. To read
more than one, list them, each kind once. Each source keeps its own incidents and its own settings: one source's
quiet pass never stops another's incident.

```yaml title=".mandately/connections.yml"
alerts:
  - {kind: probe, probes: [https://api.acme.example/health], project: Operations}
  - {kind: sentry, org: acme, since: 2026-11-16, project: Operations}
  - {kind: grafana, url: https://acme.grafana.net, project: Operations}
```

The form on your stack's page edits the list and each source's settings. It shows the settings a source has, and
every setting of a source you add there. To give a source you have a setting it lacks, edit the file.

```yaml title=".mandately/connections.yml"
alerts:
  kind: grafana
  url: https://acme.grafana.net
  project: Operations
  triage: skills/prod-triage/SKILL.md
  metadata: {impact: E}
```

## Settings every source takes

| setting | what it is |
|---|---|
| `kind` | `grafana`, `sentry` or `probe` |
| `project` | the board project each incident's issue is filed in, by id or name; else the board's `project`. Use a project your board connection reads, so Mandately sees the issue close |
| `triage` | the triage guide the note on each issue names: a path in your repository, such as a skill |
| `resolve_after` | how many passes in a row the alert must be gone before its incident counts as stopped; 2 unless you say otherwise. A read that fails, or one with no alert rules, projects or probes at all, counts as none |
| `metadata` | metadata set on each incident's issue, such as `{impact: E}`, so the work takes your reading class and starts alone |
| `down_after` | how many passes in a row an alert must fire before it opens its incident, or wakes one that stopped; 1 unless you say otherwise. A read that fails counts as none and leaves the count as it is. Above 1, an alert that fired and cleared between two passes opens nothing |
| `reask_min` | how many minutes pass before the owner is asked again about an incident nobody triages, while it fires and the last ask has no answer. Each ask says what the source says now and replaces the one before. Leave it out to ask once |
| `reopen_min` | how many minutes after its issue closes an alert that fires again reopens the same incident: its issue goes back to todo and to Ops, with a note that it is flapping. Leave it out to open a new incident each time |
| `refire_new_h` | how many hours after an incident stops firing an alert that fires again opens a new incident, linking the old one. Before that, it fires again on the same incident. Leave it out for no limit |
| `max_open` | how many new incidents one source may open in one pass. More than that open as one incident that lists every alert. Leave it out for no limit |
| `server` | the Hetzner server this source's incidents are about: its id, such as `12345`, or its public IPv4 address. Each incident then asks the people who hold `prod` whether to reset or start it, or wait ([below](#reset-start-or-wait)). Leave it out for none |

These five keys set how often you hear of an alert. Each default keeps one incident per alert, opened on its first
pass. For an outage that flaps, or a burst of new errors, set them:

```yaml title=".mandately/connections.yml"
alerts:
  - {kind: probe, probes: [https://api.acme.example/health], down_after: 3, reask_min: 30, reopen_min: 30}
  - {kind: grafana, url: https://acme.grafana.net, refire_new_h: 6}
  - {kind: sentry, org: acme, since: 2026-11-16, max_open: 3}
```

The watch passes once a minute (the `watch` job in `schedule.yml`). So `down_after: 3` opens an incident on the third
failed pass in a row, 2 to 3 minutes after the outage began.

## Reset, start or wait

With `server`, a down incident gets one ask with three possible replies. You reply on the incident's issue, and
Mandately carries the reply out through Hetzner.

```yaml title=".mandately/connections.yml"
alerts:
  - {kind: probe, probes: [https://api.acme.example/health], down_after: 3, reask_min: 30, server: 203.0.113.7}
```

The replies:

- `reset`: Mandately asks Hetzner to reset the server, a hard power cycle. Offered while Hetzner shows the server on,
  or cannot say.
- `start`: Mandately asks Hetzner to power the server on. Offered in place of `reset` when Hetzner shows the server
  off.
- `wait`: nothing is done.

How it works:

- The ask. Each incident of this source asks once while it fires, whether or not Ops triages it. It replaces the ask
  to assign the issue. It is for the people who hold `prod` ([People and rights](../workspace-management/people-and-rights.md#roles)): the owner, and anyone listed
  under `prod`. It goes to one of them ([`ask_to`](../workspace-management/people-and-rights.md#ask-to)), as a comment on the incident's issue that
  mentions them, and any of them may reply. Before it asks, Mandately reads one thing: whether Hetzner shows the server on or off. With
  `reask_min`, it asks again that many minutes after the last ask or the last reply, while the alert fires. The ask
  closes when the alert stops firing.
- The reply. Write the word on the first line of a new comment, on its own or with a note after a colon, such as
  `reset: the api answers nothing`. It counts when it comes after the latest ask, from a person who holds `prod`, and is
  a reply that ask offers. The ask then closes with the word, who said it and when. Anyone else's word is recorded as
  refused and changes nothing, as is a word in an edited comment. A word said before the latest ask is no reply.
- The record. Mandately records the reply before it calls Hetzner, so a pass that stops halfway never sends it twice.
  Hetzner's answer is a transition on the incident: accepted, or failed with Hetzner's message. One note on the issue
  says what was done. While the board's writes are off, or in the watch week, a reply is recorded and nothing is sent.

Ops reads the same note: these replies are Mandately's to carry out, so Ops leaves the server alone. Mandately reads
`HCLOUD_TOKEN` on the machine (below), a read and write token of the project the server runs in.

## Grafana

| setting | what it is |
|---|---|
| `url` | the Grafana you expect, as a check: a token goes only to `GRAFANA_URL`, the server it came with, and a different one here stops the connection |
| `key_labels` | the labels that tell one alert of a rule from another, such as `[environment]`; else every label but Grafana's own. Each rule and value of these labels is one incident at a time |

An alert that fires and clears between two passes is read from Grafana's state history, so it still gets its
incident. A rule with the label `smoke_test` set to `true` is a smoke test: its issue is filed unassigned, with its
note, and closes itself.

## Sentry

```yaml title=".mandately/connections.yml"
alerts:
  kind: sentry
  org: acme
  since: 2026-11-16
  project: Operations
```

| setting | what it is |
|---|---|
| `org` | your Sentry organisation, by its slug |
| `url` | the Sentry you expect, as a check: a token goes only to `SENTRY_URL`, else `https://sentry.io`, and a different one here stops the connection |
| `environment` | the environment read; `production` unless you say otherwise. A development, test or local environment stops the connection, so its errors never become incidents |
| `projects` | the projects read, by slug, such as `[api, web]`; else every project in the organisation |
| `since` | a date or a time. An issue that began firing before it opens nothing until it regresses or escalates. Set it to the day you start, so the issues you already know about open nothing |

An unresolved issue fires while Sentry calls it new, regressed or escalating. Each issue is one incident at a time. It
stops firing when you resolve or archive it in Sentry, when Sentry calls it ongoing, or after 24 hours with no event.
An issue that began and was resolved between two passes is read too, so it still gets its incident.

When you close an incident as done, Mandately resolves its Sentry issue, in the next release where the project has
releases, else plainly. A comeback then arrives as regressed and opens a new incident. This needs
`SENTRY_RESOLVE_TOKEN`, a second token that may write your issues (Issue & Event: write). Without it, Mandately
resolves nothing. A resolve that fails is tried again on each pass. After 30 minutes of failures, one notice says why,
and one more says when it works again. An incident whose issue you mark a duplicate follows the original issue, and
closing that one as done resolves both. Any other cancel leaves Sentry as it is.

## Uptime probes

```yaml title=".mandately/connections.yml"
alerts:
  kind: probe
  probes:
    - {url: https://api.acme.example/health, expect: healthy, name: The api is down}
    - https://acme.example/
  control: https://www.cloudflare.com/cdn-cgi/trace
  project: Operations
```

| setting | what it is |
|---|---|
| `probes` | the addresses to probe, each an address or `{url, status, expect, name}`: `status` is the answer you expect, 200 unless you say otherwise; `expect` is text the answer must hold; `name` is what its incident is called, else "the address is down" |
| `control` | an address outside your own, probed when one of yours fails. When it fails too, this machine reaches nothing, so the pass counts nothing. Without it, every failure counts |
| `tries` | how many times in a row a probe must fail in one pass before it fires, 5 seconds apart; 3 unless you say otherwise |
| `timeout` | how many seconds each try waits for an answer; 10 unless you say otherwise |

Each address is one incident at a time. A probe sends no token and follows a redirect only within its own host. It
sees only the moment it runs, so an outage between two passes is not seen. With the defaults, an address must fail 3
tries in one pass to open its incident, and answer for 2 passes in a row to stop it.

`tries` and `down_after` count different things. `tries` is the failed tries inside one pass, 5 seconds apart, before
the probe counts the pass as failed. `down_after` is the failed passes in a row before the incident opens. With
`tries: 3` and `down_after: 3`, an address fails 9 tries over 3 passes, about 2 to 3 minutes. Set `tries: 1` to count
passes alone.

## Tokens

A token is never in `connections.yml`. Mandately reads each one on the machine that runs the watch, together with the
host it was issued for, and sends it only there. A probe sends none.

| token | its host |
|---|---|
| `GRAFANA_TOKEN`, a service account's token that may read alert rules | `GRAFANA_URL` |
| `SENTRY_AUTH_TOKEN`, a token that may read your organisation, its projects and their issues (`org:read`, `project:read`, `event:read`) | `SENTRY_URL`, else sentry.io |
| `SENTRY_RESOLVE_TOKEN`, optional: a token that may write your issues (Issue & Event: write), used only to resolve the issue of an incident closed as done | `SENTRY_URL`, else sentry.io |
| `HCLOUD_TOKEN`, for a source's `server`: a read and write token of the project the server runs in. Test boxes read the same token, so a server and your boxes share one project | `api.hetzner.cloud` |
