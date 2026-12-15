<!-- area: 710 Reports All reports -->
<!-- in docs/workspace-management/the-app.md: app 90 -->
## Reports

Reports, under Reports, shows one week beside the week before it and your baseline. It reads your ledger, so it comes from
your stack, on its page or through `mand admin`, and says when it was read, with Read again. Every number is counted once, by its definition in
`core/metrics.py`, and names that definition as its rule, such as `core/metrics.py release_to_done_median_h` (release to
done). Nothing on it is typed by hand: every line `mand report` and `mand headline` print is on it with the same value,
and the Grafana pages show the same numbers.

Under the week, the filters and the baseline come 4 sections, each at its own address behind a row of links: The week
(`/reports`), Every number (`?tab=numbers`), More reports (`?tab=reports`) and By outcome (`?tab=outcomes`). Each keeps
the week and the filter in its address, such as `/reports?week=2026-W46&tab=numbers`, so Back, a new tab and a link you
send all open it. Each card and table reads on its own, so the page draws what is ready first. The three numbers, Every
number and the outcome layer's lines take longest, so they show their shape in grey until they land. Another week or
filter keeps what was shown, marked Updating, until its own numbers land. A past week is read once and kept, from
Mandately's first pass an hour or more after the week ended.

From the top:

| part | what it shows | the rule |
|---|---|---|
| Week | this week so far, or one of the 7 weeks before it, from Monday. A week with nothing on the ledger says so and is not measured: the ledger cannot tell a quiet week from one nobody watched. | `core/metrics.py` `recorded` |
| From and To | a date range in the week's place: whole days in UTC, up to 366 of them, such as 1 to 10 December. Every number counts those days, beside the same number of days just before them, and the address keeps them (`?since=2026-12-01&until=2026-12-10`). Show the week takes the range off. | `cli/reports.py` `span_of` |
| Filters | Project, Kind, Class, Playbook and Agent, one at a time. Each offers All (your whole team), the values the week's issues hold, and None (the work with no value for it). An issue takes its own value, else the nearest issue's above it; by Agent, the agents whose runs worked on it. With one on, a banner names it, every number on the screen counts that slice only, and Show the whole team turns it off. The baseline and the report sections count your whole team, so they say "whole team, not sliced", and no baseline number stands beside the slice's. | `core/metrics.py` `sliced`, `rebase` |
| No baseline yet | "No baseline yet: the schedule measures your history on its next run, or run `mand baseline` now." | `core/metrics.py` `rebase` |
| Your baseline | once one is recorded: when it was measured and over what window, such as "over 12 to 15 November 2026 (3 days)". Measure again asks the schedule's baseline job to run now, and needs `release` in `people.yml`. Its scheduler measures your history again on its next beat and replaces the baseline, as `mand baseline --replace` does in a terminal. The job's own runs still measure only while no baseline is recorded. Until the run ends, the card says who asked and when, so nobody asks twice. After it, the card shows the new time and window and who asked. The ledger keeps that run with who asked and the window it measured. On Mandately's stack, the watch service measures the baseline itself and takes Measure again within a minute, once. While that service is stopped, or busy for over 5 minutes, the page says so and keeps nothing. | `baseline.py` `capture`, `core/queue.py` `ask`, `core/queue.py` `take_stack`, `schedule.yml` `jobs.baseline.unless` |
| Watch week | while `watch` stands on your control issue: the decisions the rules made since, how many would have asked, and how many of those agreed with what your team did. With no ask, it says there is nothing to compare. | `core/metrics.py` `verdicts` |
| The three numbers | release to done, cost per merged change and oversight hours, each with the count behind it, last week and the baseline. A number nothing in the week counts toward says "Nothing in this period counts toward it yet". Oversight hours also name where their caps come from, Mandately's own default `core/metrics.py` `OVERSIGHT_CAPS`, and the caps in words, as the Issue page says them: how long each answer, step and review counts at most. No rules key sets them, so the line is read-only. | `core/metrics.py` `HEADLINE`, `OVERSIGHT_CAPS` |
| Merged changes per week | the last 4 weeks up to the one shown, as bars, with the baseline's merged changes per week as a line. | `core/metrics.py` `merged_changes` |
| Time in each state | the median hours of the spells that ended in the week, in the order of `lifecycle.yml`, and the work in progress at its end. | `core/metrics.py` `flow`, `lifecycle.yml` `request.states` |
| What the rules said | went ahead without a person, needed a person's word, refused and recorded only, then "35 of the 38 asks agreed with what happened." | `core/metrics.py` `verdicts` |
| Delivery | deploys, deploys per week, change lead time, change fail rate and time to recover, once your ledger holds a deploy, and what lies behind them, as `mand report` says it. | `core/metrics.py` `dora` |
| Every number | each number `core/metrics.py` counts, one row each, with this week, last week and the baseline; oversight hours with their caps, as in the three numbers. Then the minutes idle with work waiting, for each day of the week and each agent, beside the minutes a reason a person set held it, such as a `hold` or the admission windows: the whole team, never sliced. Then the time to content: for each screen opened in the week, how often it opened, the share of opens that showed its content within 200 ms, and the time 95 opens in 100 showed it within, as the browsers that opened it measured it. | `core/metrics.py` and the number's key; `core/idle.py record`; `cli/reports.py seen_week` |
| Flow | the work in progress at the end and each state's median hours with the times measured, this week, last week and the baseline. | `core/metrics.py` `flow` |
| Changes that came back, Learning, Scripts and agents | the report sections of `mand report`, with what lies behind this week's numbers. | `core/metrics.py` `escapes`, `learning`, `scripts` |
| Training records | who is current, who is due and who has no record, then each record with its topic and until when it holds. | `core/metrics.py` `literacy` |
| Where your team and the rules differed | each rule, how many times on how many issues, and the first 5 of them. | `core/metrics.py` `verdicts` |
| Grafana pages | the stack's 6 Grafana pages, each beside the part of this app that shows the same numbers: Headline numbers, Flow, Delivery, What the rules said, Escapes, learning and scripts, and Health, which is Overview's What needs you. | `deploy/grafana/build.py` `BUILDERS` |
| Issue age | the issues open at the end of the week or range, by how long each had been open then: under a day, 1 to 3 days, 3 to 7 days, 1 to 2 weeks, 2 to 4 weeks and over 4 weeks, with the median. A filter counts its slice only. | `core/metrics.py` `age` |
| Outcome items over time, across projects | each project's outcome items over the last 5 weeks, as Projects draws one project's, added up week by week: the items done against the lists. With a Project filter, that project's alone; with another filter, your whole team's. | `core/outcomes.py` `outcome_items` |
| By outcome | the outcome layer's lines, as `mand headline` and `mand report` print them: the shifts for every project, then each project's lines (outcome items true, in work, waiting and dropped, work that serves an outcome, the mix by run cost and by people's minutes, asks per person, phases past their appetite and the rest), each with what lies behind it, its window and its source. With a filter on, they count your whole team. | `core/outcomes.py` and the line's key |

Every number opens the rows it counts, beside the page: press it, such as 22 beside Merged changes. The rows show each
issue or change with its title, when it counted and the values the number reads of it, the first 50 and then Show all.
They are counted by the same function that counts the number, over the same week or range and filter. Export as CSV
saves the same rows as a file named for the number and the period, such as `merged_changes-2026-W47.csv`, one column
per value. The address keeps the open number (`?open=merged_changes`), and Close or Escape closes it. The outcome
layer's lines are sentences: they open no rows.

Open in Grafana opens the stack's dashboard for a part, where the stack has Grafana's address in `GRAFANA_URL`: Headline
numbers, Flow, What the rules said, Delivery, and Escapes, learning and scripts, and all 6 under Grafana pages. They
stay as links: nothing here replaces them. How each number is counted is in
[How reports are derived](../insights/how-reports-are-derived.md).
