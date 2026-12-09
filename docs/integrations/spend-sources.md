# Spend sources

The bills of the keys your agents call models with and of the tools your team runs on. The rule is
`connections.yml` `spend`, and each source reads its own key on the machine, listed under [Tokens](#tokens).

Optional: a provider's bill, so the ledger holds what was spent there and a budget in [`caps`](../reference/rules/prices.md#caps) can
count it. Where the provider holds a spending limit, it stops that key at the budget's cap. 11 connections ship:
OpenRouter, Portkey, LiteLLM, Azure OpenAI, Anthropic and OpenAI, for the keys your agents call models with, and GitHub
Actions, AWS, Hetzner, Azure and Google Cloud, for the tools your team runs on. 2 more give estimates of your own, never
a bill: [your database's costs](#your-database-s-costs) and [CI jobs](#ci-jobs).

## How a bill is read

The first pass of `mand watch` each UTC day reads each connection's bills for this month so far, before it reads the
budgets. GitHub Actions, AWS, Hetzner, Azure, Google Cloud, Azure OpenAI, Anthropic and OpenAI bill by UTC day, so each
key has a `spend` row for each day. A budget's month is the sum of its days. OpenRouter, Portkey and LiteLLM keep the
month so far only, so each key has one row for the month. The next day's amount replaces a row's amount and never adds
to it.

Every bill a connection reads is a row, in the bill's own currency. `budgets` is optional: it names the bills a budget
counts. A bill that no budget names is still a row, and no budget counts it. A budget that `budgets` names and
[`caps`](../reference/rules/prices.md#caps) does not have is read and recorded the same way, counted by no cap. A budget counts only bills
in the currency of `prices.yml`. A bill in another currency is a row that no budget counts. If a budget names its key,
the reading says the bill was left out. Mandately converts no currency: a bill in EUR stays in EUR.

A connection that bills by day also reads the last day it read in part, so the last day of a month is read whole. Its
first read reaches back to [`backfill_from`](../reference/rules/prices.md#backfill-from) when you set it. Some rows carry measures beside
the cost, such as GitHub's minutes: each connection below names its own.

To read more than one, list them under `spend:`, each with its own `kind`. Name each kind once, and put all of its
budgets in that entry.

```yaml title=".mandately/connections.yml"
spend:
  - kind: openrouter
    budgets:
      agents: mandately-agents
  - kind: github_actions
    budgets:
      ci: acme
```

Each connection reads its token on the machine, never from this file. An entry without a `kind`, with a setting its
connection does not take, or with a kind that reads no bills stops the watch, and the message names the file and the
key. A missing token stops it too, and the message names the variable to set.

## The sources

### OpenRouter

```yaml title=".mandately/connections.yml"
spend:
  kind: openrouter
  budgets:
    agents: mandately-agents
  writes: true
```

| setting | what it is |
|---|---|
| `kind` | `openrouter` |
| `budgets` | each budget and the name of the OpenRouter key it counts, such as `{agents: mandately-agents}`. One key for each budget, so each bill counts once. A budget not in `caps` is read and recorded, counted by no cap |
| `url` | the OpenRouter API you expect, as a check: a key goes only to `OPENROUTER_API_URL`, else `https://openrouter.ai/api/v1`, and a different one here stops the connection |
| `writes` | `false` unless you say otherwise; `true` lets Mandately set each named key's limit to its budget's `month` cap, starting again each UTC month. It sets one only where the key has no limit or a higher one, so a lower limit you set stays. Needs the board's `writes: true` too |

Each named key's spend is in US dollars. OpenRouter keeps running totals only, so a month's spend after its last
reading is not on that month's bill.

Name a key whose spend Mandately does not see in your agents' runs. A run that reports its usage counts at its own
cost already, so its spend on the key would count twice.

### GitHub Actions

```yaml title=".mandately/connections.yml"
spend:
  kind: github_actions
  budgets:
    ci: acme
```

| setting | what it is |
|---|---|
| `kind` | `github_actions` |
| `budgets` | each budget and the GitHub organization whose Actions bill it counts, such as `{ci: acme}`. A budget not in `caps` is read and recorded, counted by no cap |

Each organization's bill is what GitHub bills for Actions minutes and storage each day, in US dollars, after your
plan's free minutes: a day inside them bills 0. Beside it, each day's row has `minutes`, the Actions minutes used, and
`gross`, the cost before the free minutes. The token needs to read the organization's billing: an owner's or a
billing manager's, or a fine-grained token with the organization's Administration permission (read). Your spending
limit stays on GitHub, where you set it. A budget past its cap asks you.

### AWS

```yaml title=".mandately/connections.yml"
spend:
  kind: aws_costs
  budgets:
    aws: "123456789012"
```

| setting | what it is |
|---|---|
| `kind` | `aws_costs` |
| `budgets` | each budget and the 12-digit AWS account whose cost it counts, in quotes, such as `{aws: "123456789012"}`. A budget not in `caps` is read and recorded, counted by no cap |
| `count` | optional: `billed`, what the account is billed after its credits and refunds, so a month your credits pay for bills 0; or `usage`, its cost before them, when the budget should count what your credits pay for too. `billed` unless you say |
| `max_requests_month` | optional: the most Cost Explorer requests in a UTC month, such as `60`. No limit for the month unless you say |

Each account's bill comes from AWS Cost Explorer, by day, which charges $0.01 for each request. Mandately makes one
request a day for every account, at most 4 on one day, and at most `max_requests_month` in a month when you set it.
Beside each day's cost, its row has `usage`, the cost before credits and refunds, and `billed`, the cost after them. A
day a refund makes negative bills 0. With one account in `budgets`, the row also has `bedrock`, the part of `usage` that
Amazon Bedrock's models cost. Cost Explorer splits a request 2 ways at most, so with 2 accounts or more it splits by
account and leaves `bedrock` out. The counts
are kept on the ledger, so a restart keeps them. A second page of results counts as a failed read, never as a second
request. The keys need `ce:GetCostAndUsage` only. An AWS account has no spending limit that stops it, so a budget past
its cap asks you.

### Hetzner

```yaml title=".mandately/connections.yml"
spend:
  kind: hetzner_costs
  budgets:
    boxes: test-boxes
  tokens:
    test-boxes: HCLOUD_TOKEN_BOXES
```

| setting | what it is |
|---|---|
| `kind` | `hetzner_costs` |
| `budgets` | each budget and the Hetzner Cloud project whose cost it counts, by a name of your own, such as `{boxes: test-boxes}`. A budget not in `caps` is read and recorded, counted by no cap |
| `tokens` | optional: each project and the variable on this machine that holds its API token, `HCLOUD_TOKEN` or a name that starts `HCLOUD_TOKEN_`. Without it, the one project in `budgets` reads `HCLOUD_TOKEN`. A token belongs to one project, so two projects need two |

Hetzner has no billing API, so each project's bill is an estimate, by day. It prices the project's servers, primary
IPs, snapshots and backups at Hetzner's list, net of VAT, in euros. Each counts for its hours that day. The estimate
reads what exists today, so each whole day is written once and kept: a server you delete keeps the days it ran. What
was deleted before the first read is missing, as are volumes, load balancers, floating IPs and traffic, so the
estimate is a lower bound. Hetzner has no spending limit, so a budget past its cap asks you.

### Portkey

```yaml title=".mandately/connections.yml"
spend:
  kind: portkey
  budgets:
    agents: mandately-agents
  writes: true
```

| setting | what it is |
|---|---|
| `kind` | `portkey` |
| `budgets` | each budget and the name of the Portkey virtual key it counts, such as `{agents: mandately-agents}`. One key for each budget. A budget not in `caps` is read and recorded, counted by no cap |
| `workspace` | optional: the slug of the Portkey workspace whose costs are read; else every workspace's |
| `url` | the Portkey API you expect, as a check: a key goes only to `PORTKEY_API_URL`, else `https://api.portkey.ai/v1`, and a different one here stops the connection |
| `writes` | `false` unless you say otherwise; `true` lets Mandately set each named key's budget limit to its budget's `month` cap, starting again on the 1st of each month. Needs the board's `writes: true` too |

Each key's cost is in US dollars. Portkey holds a budget limit in whole dollars, $1 or more, so Mandately sets the cap
rounded down. A key with a token limit keeps it, and the reading names the key. A key past its limit stops working
until the month starts again.

### LiteLLM

```yaml title=".mandately/connections.yml"
spend:
  kind: litellm
  budgets:
    agents: mandately-agents
  writes: true
```

| setting | what it is |
|---|---|
| `kind` | `litellm` |
| `budgets` | each budget and the alias of the LiteLLM key it counts, such as `{agents: mandately-agents}`. One key for each budget. A budget not in `caps` is read and recorded, counted by no cap |
| `url` | your proxy's address, as a check: a key goes only to `LITELLM_API_URL`, and a different one here stops the connection |
| `writes` | `false` unless you say otherwise; `true` lets Mandately set each named key's `max_budget` to its budget's `month` cap, with `budget_duration: 30d`, which LiteLLM starts again on the 1st of each month. Needs the board's `writes: true` too |

Each key's spend is the sum of its days this month in your proxy's usage, in US dollars. If the proxy shortens that
list of keys, the read fails, and no bill is smaller than it should be.

### Azure OpenAI

```yaml title=".mandately/connections.yml"
spend:
  kind: azure_openai
  subscription: 00000000-0000-0000-0000-000000000000
  currency: EUR
  budgets:
    agents: acme-openai
```

| setting | what it is |
|---|---|
| `kind` | `azure_openai` |
| `budgets` | each budget and the name of the Azure OpenAI resource whose cost it counts, such as `{agents: acme-openai}`. A budget not in `caps` is read and recorded, counted by no cap |
| `subscription` | the id of the Azure subscription that holds the resources |
| `currency` | optional: the currency your subscription is billed in, such as `EUR`. `USD` unless you say. A cost in another currency fails the read |

Each resource's cost comes from Azure Cost Management, by day, which can be hours behind. The next day's read brings it
up to date. Azure has no spending limit that stops a resource, so a budget past its cap shows on `mand health` and asks you.

### Azure

```yaml title=".mandately/connections.yml"
spend:
  kind: azure_costs
  currency: EUR
  budgets:
    azure: 00000000-0000-0000-0000-000000000000
  parts:
    azure_openai: {resource_group: acme-ai-rg, services: "openai|foundry|cognitive"}
  streak: {services: 5, min: 1, days: 60}
```

| setting | what it is |
|---|---|
| `kind` | `azure_costs` |
| `budgets` | each budget and the id of the Azure subscription whose cost it counts, such as `{azure: 00000000-0000-0000-0000-000000000000}`. A budget not in `caps` is read and recorded, counted by no cap |
| `currency` | optional: the currency your subscription is billed in, such as `EUR`. `USD` unless you say. A cost in another currency fails the read |
| `parts` | optional: each part of the bill to keep beside it, by a name of lower case letters, digits and `_`. A part counts the services whose name matches `services`, a regular expression, in the resource group `resource_group`. Give one or both; case does not matter |
| `streak` | optional: a run of days your team counts, such as the Microsoft for Startups offer's: at least `services` services, each costing at least `min` a day, for `days` days in a row. Mandately keeps it with your rules for your own page, which counts the run from the bills |

The whole subscription's cost comes from Azure Cost Management, by day, which can be hours behind. The next day's read
brings it up to date. Each day's row keeps, beside the cost, what each service cost in each resource group, as
`<service>:<resource group>`, and each part you name. Use `azure_openai` instead to count one Azure OpenAI resource,
and both to count a resource and the whole subscription against two budgets. Azure has no spending limit that stops a
subscription, so a budget past its cap shows on `mand health` and asks you.

### Anthropic

```yaml title=".mandately/connections.yml"
spend:
  kind: anthropic
  budgets:
    agents: mandately-agents
```

| setting | what it is |
|---|---|
| `kind` | `anthropic` |
| `budgets` | each budget and the name of the Anthropic workspace whose cost it counts, such as `{agents: mandately-agents}`. Your organization's first workspace is `Default`. A budget not in `caps` is read and recorded, counted by no cap |

Each workspace's cost comes from the Admin API cost report, by day, in US dollars, with today's cost so far. You set a
workspace's spend limit in the Claude Console: the Admin API cannot set it. So a budget past its cap shows on
`mand health` and asks you.

### OpenAI

```yaml title=".mandately/connections.yml"
spend:
  kind: openai
  budgets:
    agents: mandately-agents
```

| setting | what it is |
|---|---|
| `kind` | `openai` |
| `budgets` | each budget and the name of the OpenAI API key whose cost it counts, such as `{agents: mandately-agents}`. `unsplit` counts the cost no key's tokens explain, and `no key` the calls made without a key, such as the Playground's. A budget not in `caps` is read and recorded, counted by no cap |

OpenAI bills your organisation as a whole, by day, in US dollars, with today's cost so far. Mandately shares each day's
bill out among your API keys by their tokens that day. A line of the bill goes to the keys that used its model that day,
in proportion to their tokens of the kind it bills: input, cached input or output. The shares keep OpenAI's own prices,
so they add up to the day's bill. A line that no key's tokens explain, such as a tool's fee, counts as `unsplit`.

Each key is named as it is in your projects, archived ones included. Two keys of one name are told apart by the end of
their ID, as `name#<last 8>`, and a budget that names such a name stops the read until each key has a name of its own.
If the usage or the keys are unreadable, the whole read fails and tries again the next day, so no day is written in
part. You set a project's budget in the OpenAI dashboard: the Admin API has no way to set it. So a budget past its cap
shows on `mand health` and asks you.

### Google Cloud

```yaml title=".mandately/connections.yml"
spend:
  kind: gcp_costs
  table: acme-billing.billing.gcp_billing_export_v1_000000_AAAAAA_BBBBBB
  services:
    gemini: "gemini|generative language|vertex ai"
  budgets:
    gemini: gemini
    cloud: google_cloud
```

| setting | what it is |
|---|---|
| `kind` | `gcp_costs` |
| `table` | your billing export's table in BigQuery, as `project.dataset.table`. Turn on the standard usage cost export in Cloud Billing first: it names the table `gcp_billing_export_v1_` and your billing account |
| `services` | optional: each key of your own and a regular expression of the services it counts, by their names in the export, case ignored, such as `{gemini: "gemini"}`. A service counts for the first key that matches it. Every other service counts as `google_cloud`. Without `services`, the whole bill is `google_cloud` |
| `budgets` | each budget and the key whose cost it counts: a key of `services`, or `google_cloud`. A budget not in `caps` is read and recorded, counted by no cap |
| `currency` | optional: the currency your billing account is billed in, such as `EUR`. `USD` unless you say. A cost in another currency fails the read |

Each key's cost comes from the export, by the day each service was used, in UTC, with today's cost so far. A day's
cost is after its credits, such as the free ones, and never below 0. Beside it, the row has `gross`, the cost before
credits. Cloud Billing writes the export some hours behind, so the next day's read brings a day up to date.

Each read is one BigQuery query, which runs and is billed in the service account's own project. BigQuery bills a query
by the data it scans, past the first 1 TiB each month, which Google does not charge for. The service account needs BigQuery Data Viewer on the export's dataset, and BigQuery Job User on its own
project. A Cloud Billing budget only alerts, so a budget past its cap shows on `mand health` and asks you.

### Your database's costs

```yaml title=".mandately/connections.yml"
spend:
  kind: postgres_costs
  databases:
    product: DATABASE_URL_PRODUCT
    dev: DATABASE_URL_DEV
  query: |
    SELECT to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
           provider || ':' || model AS key, sum(cost_usd) AS cost, count(*) AS calls
    FROM ai_calls WHERE created_at >= %(since)s AND created_at < %(until)s
    GROUP BY 1, 2
  leave_out: ["own-model:*"]
```

| setting | what it is |
|---|---|
| `kind` | `postgres_costs` |
| `databases` | each database by a name of your own, and the variable on this machine that holds its address, a postgresql:// URL: `DATABASE_URL`, or a name that starts `DATABASE_URL_` |
| `query` | one SELECT, run on each database. `%(since)s` and `%(until)s` are the start and end of the read, in UTC. It gives one row per key and UTC day: `day`, `key` and `cost`. Any other column is a measure beside the cost, a number, such as `calls` |
| `leave_out` | optional: the keys never estimated, as patterns, where `*` is any text. Such as a model of your own that costs nothing by design |
| `currency` | optional: the currency of `cost`, such as `EUR`. `USD` unless you say |

Use it for what your own product records it spent, such as the price it stored with each AI call. Each row is an
estimate of `<database>:<key>` for its day, such as `product:openai:gpt-5`. No budget counts it, and it is never
counted as spend. A row whose cost is empty was never priced, so it is left out. Each day's read covers this month's
days again, so a late row still counts.

Give a login that may only read. The query runs in a read-only transaction that stops after 60 seconds, and a query of
more than one statement is refused.

### CI jobs

```yaml title=".mandately/connections.yml"
spend:
  kind: github_ci
  repos: [acme/app, acme/api]
  runners:
    azure: azure
```

| setting | what it is |
|---|---|
| `kind` | `github_ci` |
| `repos` | the repositories whose CI jobs are read, as owner/name |
| `runners` | optional: each runner of your own by a name of your own, and the start of its jobs' labels, such as `{azure: azure}`. Every other job ran on GitHub's runners |

Each whole UTC day is read once, the day after it ends: the workflow runs created that day that finished, and their
jobs. Each runner of yours has a row each day with its `jobs` and `hours`, 0 on a day with none. Each workflow that ran
on GitHub's runners has a row with its `jobs` and `minutes`, each job rounded up to the minute, as GitHub bills it.
These are measures with no price: what the minutes cost is on the [GitHub Actions](#github-actions) bill. A run still
going when its day is read is left out.

It reads with the GitHub App when you gave Mandately one, so it keeps to the App's own rate limit; else with
`GITHUB_TOKEN`. Either needs read access to the repositories' Actions.

## Tokens

A token is never in `connections.yml`. Mandately reads each one on the machine that runs the watch, together with the
host it was issued for, and sends it only there:

| token | its host |
|---|---|
| `OPENROUTER_PROVISIONING_KEY`, a provisioning key: it may list your keys and set their limits, and calls no model | `OPENROUTER_API_URL`, else openrouter.ai |
| a GitHub App: `MANDATELY_GITHUB_APP_ID`, and `MANDATELY_GITHUB_APP_KEY`, the path to its private key | `GITHUB_API_URL`, else github.com |
| `GITHUB_TOKEN`, else `GH_TOKEN` | `GITHUB_API_URL`, else github.com |
| `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, with `AWS_SESSION_TOKEN` for temporary keys: they may call `ce:GetCostAndUsage` | AWS Cost Explorer, `ce.us-east-1.amazonaws.com` |
| `HCLOUD_TOKEN`, or a variable that starts `HCLOUD_TOKEN_` and the Hetzner connection's `tokens` names: a project's API token, read-only | `api.hetzner.cloud` |
| `PORTKEY_ADMIN_KEY`, an admin API key: it may list your virtual keys, read their costs and set their budget limits | `PORTKEY_API_URL`, else api.portkey.ai |
| `LITELLM_ADMIN_KEY`, your proxy's master key or an admin's key: it may list every key and set its budget | `LITELLM_API_URL`, your proxy's address |
| `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET`, a service principal with Reader on the subscription (Cost Management Reader is enough for `azure_costs`) | its secret to `login.microsoftonline.com`, its token to `management.azure.com` |
| `ANTHROPIC_ADMIN_KEY`, an Admin API key: it may read your organization's costs, and calls no model | `api.anthropic.com` |
| `OPENAI_ADMIN_KEY`, an Admin API key: it may read your organisation's costs, usage, projects and API keys, and calls no model | `api.openai.com` |
| `GCP_BILLING_CREDENTIALS`, the path to a Google Cloud service account's JSON key, else `~/.config/mandately/gcp-billing.json`: it may read your billing export's dataset and run queries in its own project | its signed request to `oauth2.googleapis.com`, its token to `bigquery.googleapis.com` |
| `DATABASE_URL`, or a variable that starts `DATABASE_URL_` and your database's costs' `databases` names: a postgresql:// URL with a login that may only read | the host in the URL |

The Hetzner connection's `tokens` names a variable, never a token, and only a variable whose name starts
`HCLOUD_TOKEN` goes to Hetzner.
