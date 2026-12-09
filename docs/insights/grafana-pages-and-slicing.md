# Grafana pages and slicing

Mandately's stack draws your numbers on 6 Grafana pages, beside the app. Each page draws the numbers `mand report`
shows, written from your ledger, so both agree for the same window. On Reports in the app, you can also read every
number for one slice of your work: one project, kind of work, impact class, playbook or agent.

## The six pages

The stack's `dashboards` service writes the numbers and the health lines into its database every 15 minutes, by
default. Grafana only reads them, through a login that may only read.

| page | what it draws | where the app shows the same |
|---|---|---|
| Headline numbers | release to done, cost and oversight hours per merged change, against your baseline | Reports, The week: [The three numbers](the-three-numbers.md) |
| Flow | work in progress and the time work spends in each state | Reports, Every number: Flow |
| Delivery | DORA's four keys, from the deploys on your ledger | Reports, The week: Delivery |
| What the rules said | each verdict your rules gave, per day | Reports, More reports |
| Escapes, learning and scripts | changes that came back after their merge, what your team changed after its runs, and what Mandately's scripts did in place of agents | Reports, More reports |
| Health | what needs a person now, each job of your schedule with its last run, and how long the watch's pass took | Overview, What is off: [What needs you](what-needs-you.md) |

On Reports, More reports lists the 6 pages, each beside the part of the app that draws the same numbers. Open in
Grafana opens a page, once your stack has Grafana's address in `GRAFANA_URL`.

<!-- figure: reports-grafana | Reports, More reports: the 6 Grafana pages, each beside the part of the app that shows the same numbers. -->

## Open them

Grafana listens on your server's loopback only. `mand up` prints the SSH tunnel and the port Grafana took, 3000
unless another service holds it: [Run it on a server](../getting-started/turn-your-rules-on.md#run-it-on-a-server) says how. Sign in as `admin`, or
the `GRAFANA_ADMIN_USER` you set, with the `GRAFANA_ADMIN_PASSWORD` in the stack's `.env`. Anonymous access and sign-up
are off.

## Slice the numbers

The Grafana pages draw your whole team. To read one slice, use the filters on Reports in the app: Project, Kind,
Class, Playbook and Agent, one at a time. Each offers All, your whole team, the values the week's issues hold, and
None, the work with no value for it.

With one on, a banner names it, and every number on the screen counts that slice only. Show the whole team turns it
off. Your baseline and the report sections count your whole team, so they say "whole team, not sliced", and no baseline
number stands beside the slice's.

A number keeps its definition in a slice: only which issues count changes, with their changes, runs, deploys and
incidents. An issue takes its own value, else the value of the nearest issue above it. Read
[One slice of the work](how-reports-are-derived.md#one-slice-of-the-work) for how each fact is read, and what counts
only in the whole.

## Your own pages and datasources

Grafana draws your own pages beside Mandately's. Put each one, as Grafana's JSON, in `.mandately/grafana/dashboards/`
in your rules repository. A folder there is a folder in Grafana. Once a page is merged on main, the next pass of the
stack's `mand dashboards` brings it, within 15 minutes by default, and a page you take off main goes the same way. Grafana refuses
an edit made in it, so a change is a pull request.

A page that reads a database of your own needs its datasource: a file in `.mandately/grafana/datasources/`, in
Grafana's provisioning format. Name each secret there, never write it:

```yaml
apiVersion: 1
datasources:
  - name: sales
    uid: sales
    type: grafana-postgresql-datasource
    url: sales-db:5432
    user: grafana_ro
    jsonData: {database: sales, sslmode: disable}
    secureJsonData:
      password: ${SALES_RO_PASSWORD}
```

Then, on the server:

1. Put the secret in `~/.config/mandately/env`, as `SALES_RO_PASSWORD=` and its value. When your `keys.yml` names
   holders of its own, give the secret its row there too: `SALES_RO_PASSWORD: {held_by: stack:grafana}`.
2. When the database runs in a container on this server, name that container's docker network there too, as
   `MANDATELY_GRAFANA_NETWORKS=sales_default`. Grafana joins it and reaches the database by its service's name.
3. Run `mand up` in your checkout. It writes the datasource from main, gives Grafana the secret through
   `grafana.env` in the stack's folder, which only Grafana reads, and restarts Grafana.

`mand up` leaves out a datasource that writes a secret, takes the stack's own (`mandately`) or names one of the stack's
own settings, and says why. Your datasource is never Grafana's default: the stack's is. A change to a datasource takes
effect at the next `mand up`.

## A Grafana sign-in for each person

To give each person a Grafana sign-in of their own, run `mand up --users` in your checkout, from a terminal. It makes an
account for each person `people.yml` names: the owner an Admin, everyone else a Viewer, never an agent. Each new
account's one-time password shows on your terminal only. Hand it over: it is changed at the first sign-in. An account
that exists is left as it is.

## The rules behind them

- The 6 pages: `deploy/grafana/build.py` `BUILDERS`, written from Mandately's code, never edited.
- How often their numbers are written: `schedule.yml` `jobs.dashboards`, every 15 minutes by default.
- One slice: `core/metrics.py` `sliced`, by one of `core/metrics.py` `FACTS`.
- Who gets a Grafana sign-in: `people.yml`, the owner an Admin and everyone else a Viewer.
