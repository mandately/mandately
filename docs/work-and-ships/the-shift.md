# The shift

When something you agreed on beforehand goes wrong, the shift makes defects and risks start first. It ends on its own
exit, or on your word. You agree what raises it and what ends it in `shift.yml`: the services you measure under
`services`, and the events that raise it under `triggers`.

## What raises it

In the default pack, one thing: an incident of severity 1, until it is resolved.

```yaml title="the default shift.yml"
triggers:                 # each a table of rows, read for each incident and item: the first whose facts all hold
  sev1:                   # an incident of severity 1, until it is resolved
    starts_first: [defect, risk]
    rows:                 # `severity=` the severity your alerts give it
      - {when: [incident, resolved], then: end, why: the incident is resolved}
      - {when: [incident, closed], then: end, why: the incident is closed}
      - {when: [incident, severity=sev1], then: raise, why: "the incident {name} ({severity}){again}"}
      - {when: [incident, severity=critical], then: raise, why: "the incident {name} ({severity}){again}"}
      - {when: [], then: none, why: any other incident or item raises nothing}
```

Each row reads one incident or item. The first row whose facts all hold decides: `end` ends what it raised, `raise`
raises the shift, and the last row catches the rest.

An incident comes from your [alerts connection](../integrations/alerts.md). The incident playbook runs the incident
itself. The shift changes what else starts while it stands.

### Your services

When a service level breaks, defects and risks start first. For that, name the service under `services`, with what
you measure, the target, the window, its owner and the alert that means its budget is spent. The default pack names
no service, and shows one written out:

```yaml title="the default shift.yml"
services: {}              # what you measure, each with its owner, a person in people.yml:
#  api:
#    measures: share of api requests answered under 500 ms
#    target: 99.5%
#    window: 28 days
#    owner: owner
#    alert: api-error-budget        # the alert whose firing means the budget is spent
```

Then add a trigger for its budget, under `triggers`. `budget_api` holds for an incident of the api service's alert:

```yaml title="the default shift.yml"
#  api-budget:            # a service that spent its error budget
#    rows:
#      - {when: [incident, resolved], then: end, why: the incident is resolved}
#      - {when: [incident, closed], then: end, why: the incident is closed}
#      - {when: [budget_api], then: raise, why: "the api service has spent its budget: {name} fired"}
#      - {when: [], then: none, why: any other incident or item raises nothing}
```

A trigger can also be a high security finding, or a compliance item that falls due. Read
[Every setting in shift.yml](#every-setting-in-shift-yml) for every trigger and setting.

## What changes, and what stays

While a shift stands, work starts in this order:

1. the classes under `keeps`: `expedite` in the default
2. the kinds of work under `starts_first`: defects and risks
3. the rest

Each group keeps its usual order. Only the order of what starts next changes. Your agents take as many items at once as
before, work already under way goes on, and nothing is dropped.

## On your control issue

Your [control issue](../reference/words-and-levers.md#the-control-issue) is where the shift shows, and where you steer it. When your
rules raise or end a shift, Mandately records why. Once your rules are on, it posts that there too, mentioning
nobody.

::: says
| On your control issue | What it means |
|---|---|
| The shift starts: `sev1` raised it: the incident High error rate (critical). Defects and risks start first, `expedite` keeps its place, until the incident is resolved. | An alert of severity 1 fired. Defects and risks start first from the next item your agents take. |
| `sev1` reached its exit: the incident High error rate is resolved. The shift ends: admission goes back to its usual order. | The incident resolved. Work starts in your usual order again. |
:::

A person who holds `release` steers it with a word on the first line of a comment there:

- Say `shift` to start one by hand, with no trigger. It stands until `shift end`.
- Say `shift end` to end every shift that stands, also one your rules raised. The same incident raises it again only
  when it fires again.

The line of each `mand watch` pass says when a shift stands, and what raised it. Each step is on the ledger, on the
control issue's row.

## Every setting in shift.yml

A shift changes which kinds of work start first. You agree it beforehand in `shift.yml`: the rows that raise it,
and the exit that ends it. When the event comes, Mandately raises the shift on your
[control issue](../reference/words-and-levers.md#the-control-issue) and says why. The file is optional. Without one, only a person's
`shift` raises it.

<!-- pack: shift.yml -->

`format` is the layout the file is written in, and `mand upgrade` moves it on. While a shift stands, work is admitted in this order: the classes under `keeps`, then the kinds of work under
`starts_first`, then the rest. Each group keeps its usual order. Your `wip`, the expedite limit and the windows stay
the same, and nothing is dropped. Read [Starting work by the rows](who-starts-first.md#starting-work-by-the-rows) for the usual order.

`services` lists what your team measures, keyed by name:

| setting | what it says |
|---|---|
| `measures` | what is measured, such as the share of api requests answered under 500 ms |
| `target` | the level you keep, such as `99.5%` |
| `window` | the time the target is measured over, such as `28 days` |
| `owner` | the person who answers for it: the owner, or someone with a right in `people.yml`, never an agent |
| `alert` | the alert, by its key or name, whose firing means the service has spent its budget |

`triggers` lists the events that raise the shift, keyed by name. Each trigger is a list of `rows`, read for each
incident and item as the [selection rows](who-starts-first.md) are: a row's facts are under `when`, the first row whose
facts all hold decides, and the last row catches all. A row's `then` is one of these:

- `raise`: it raises the shift. Only an open incident or item raises it.
- `end`: it reached the trigger's exit, so the part of the shift it raised ends.
- `none`: neither.

Put the `end` rows first. Then an incident that resolved never raises the shift. Each fact may follow `not`:

| fact | holds when |
|---|---|
| `incident`, `request` | it is an incident, or an item on your board |
| `resolved`, `closed` | its state is resolved, or it closed |
| `<field>=<value>` | a field of it holds the value, in any case: its board metadata, else its own, such as an incident's `severity` or an item's `work_kind`. For example, `severity=critical` |
| `budget_<service>` | it is an incident of the alert of a service under `services`, such as `budget_api` |
| `has_<mark>` | its metadata `mark` holds a value other than empty, `false`, `no`, `0` or `off`, such as `has_compliance` |
| `due_within_<n>d` | its due date, the board's or else its metadata `due`, is within n days, such as `due_within_14d` |

A raise row's `why` names what raised the shift, in the reason Mandately records. Mandately fills in `{name}`, `{ref}`
(an item's key, an incident's name), `{due}` and `{again}` there, and any field in braces, such as `{severity}`.
`{again}` reads ", fired again" for an incident that fired again, and ", reopened" for an item reopened. The first
`end` row's `why` says when the shift ends, such as "the incident is resolved". This trigger raises the shift on a
security finding rated high or above, until it closes:

```yaml title=".mandately/shift.yml"
triggers:
  security:
    rows:
      - {when: [request, closed], then: end, why: the item closes}
      - when: [request, work_kind=risk, severity=high]
        then: raise
        why: "the security finding {ref}, rated {severity}{again}"
      - when: [request, work_kind=risk, severity=critical]
        then: raise
        why: "the security finding {ref}, rated {severity}{again}"
      - {when: [], then: none, why: any other incident or item raises nothing}
```

A trigger may name its own `starts_first`. Without it, the trigger takes the file's `starts_first`, by default
`[defect, risk]`. `keeps` defaults to `[expedite]`.

Each firing of an incident, and each opening of an item, raises the shift once, and its exit ends it once. An incident
that fires again after it resolved raises the shift anew, and so does an item reopened after it closed. While several
stand, the shift stands until each one's exit has come. A person's `shift end` ends every one that stands. Those raise
it again only when the incident fires again or the item is reopened. A new incident or item raises it too. Each step is
recorded on the control issue's row, and posted there when the board's `writes` is `true`. The pass that opens an
incident reads its alerts last, so that incident raises the shift on the next pass.

`quiet` measures the quiet period after a large piece of work. When released work holds less than `below` of your
capacity for `passes` passes of the watch in a row, Mandately records it once. It also asks the owner on the control
issue: start the next project, or a push on debt. The owner answers with `project` or `debt` there, and the ask
closes with that word on the ledger. Starting the work stays yours. Released work is the requests released and waiting
on nothing. Capacity is your `wip`, or without `selection.yml`, the items your roles take at once. The quiet period
ends when released work rises again, and an ask nobody answered closes then.

A service without an `owner` is refused. So is a trigger without a row that raises it, a row that ends it and a last row
that catches all. A trigger written the old way, with `on` and `exit`, is refused too: write it as rows. The message
names the file and the key.

## Read more

- [Every setting in shift.yml](#every-setting-in-shift-yml): every trigger and setting, and the quiet period after a
  large piece of work.
- [Who starts first](who-starts-first.md): the usual order a shift changes.
- [Incidents](incidents.md): where an incident comes from, and its severity.
- [The control issue](../reference/words-and-levers.md#the-control-issue): every word you can say there.
- [Playbooks](../planning/playbooks.md): the incident playbook, and the kinds of work.
- [Shifts](../insights/how-reports-are-derived.md#shifts): what the report shows for each shift raised in its window.
