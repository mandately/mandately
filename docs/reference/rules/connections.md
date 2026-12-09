# connections.yml

`connections.yml` names the board and the repositories Mandately reads, and the cloud your test boxes run in. It holds
no credentials: each connection finds its token on the machine that runs the watch. Each section has its own page under
[Integrations](../../integrations/index.md), with its settings, an example and its tokens. This page lists each section's
keys, with where each is explained.

## Change it in the app

Settings > Setup > Integrations holds each connection: the board, git, alerts, spend, the team chat and the cloud
for test boxes.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## An example

The file `mand init` writes, and what each card on Integrations says, is on
[Integrations](../../integrations/integrations.md#a-connection).

## The board

`board` takes `kind`, `workspace`, `server`, `project`, `profile`, `writes`, `control`, `adopt` and `steps`. `writes`
may name each write instead: `asks`, `intake`, `dispatch`, `timeouts` and `shipping`. Each is on
[Multica](../../integrations/multica.md#its-settings).

### One write at a time

Read [One write at a time](../../integrations/multica.md#one-write-at-a-time) on Multica.

## Git

`git` takes `kind`, `repos`, `issue_prefix`, `api`, `agent_markers`, `deploys`, `environments`, `workflows`,
`writes`, `check_context`, `merges`, `deploy_workflows` and `identities`. A repository's list of deploy workflows takes
`workflow`, `paths`, `inputs` (a value, or `run`), `environment` and `after`. Each is on
[GitHub](../../integrations/github.md#its-settings).

### Several deploy workflows

Read [Several deploy workflows](../../integrations/github.md#several-deploy-workflows) on GitHub.

## Alerts

`alerts` is a list of sources. Each takes `kind`, `project`, `triage`, `resolve_after`, `metadata`, `down_after`,
`reask_min`, `reopen_min`, `refire_new_h`, `max_open` and `server`, then its own: Grafana's `url` and `key_labels`,
Sentry's `org`, `url`, `environment`, `projects` and `since`, and a probe's `probes` (each `url`, `status`, `expect`
and `name`), `control`, `tries` and `timeout`. Each is on [Alerts](../../integrations/alerts.md).

### Reset, start or wait

Read [Reset, start or wait](../../integrations/alerts.md#reset-start-or-wait) on Alerts.

### Grafana

Read [Grafana](../../integrations/alerts.md#grafana) on Alerts.

### Sentry

Read [Sentry](../../integrations/alerts.md#sentry) on Alerts.

### Uptime probes

Read [Uptime probes](../../integrations/alerts.md#uptime-probes) on Alerts.

## Test boxes

`cloud` takes `kind`, `writes`, `compose`, `web`, `env_file`, `idle_hours`, `max_hours`, `max_boxes`, `cost`,
`setup`, `folder`, `setup_timeout`, `merged`, `carry`, `reruns` (each `name`, `match`, `unless`, `after_min`, `times`,
`then` and `only`), `hold_hours`, `grace_hours`, `look`, `repos`, `before`, `tokens`, `grid`, `parts` (each `paths`
and `issues`) and `unboxed`, then its cloud's own: Hetzner's `type`, `location`, `image`, `firewall`, `network` and `address`, AWS's
`region`, `type`, `image`, `subnet`, `security_group`, `address` and `disk_gb`, and Azure's `subscription`,
`resource_group`, `location`, `subnet`, `size`, `image`, `address` and `disk_gb`. Each is on
[Cloud for test boxes](../../integrations/cloud-for-test-boxes.md#its-settings).

### Hetzner

Read [Hetzner](../../integrations/cloud-for-test-boxes.md#hetzner) on Cloud for test boxes.

### AWS

Read [AWS](../../integrations/cloud-for-test-boxes.md#aws) on Cloud for test boxes.

### Azure

Read [Azure](../../integrations/cloud-for-test-boxes.md#azure) on Cloud for test boxes.

## Tokens

A token is never in this file. Each connection's page names the tokens it reads on the machine and the host it sends
each to: [Multica](../../integrations/multica.md#tokens), [GitHub](../../integrations/github.md#tokens),
[Alerts](../../integrations/alerts.md#tokens), [Spend sources](../../integrations/spend-sources.md#tokens),
[Team chat](../../integrations/team-chat.md#tokens) and [Cloud for test boxes](../../integrations/cloud-for-test-boxes.md#tokens).

## Spend

`spend` is a list of sources. Each takes `kind` and `budgets`, then its own: `url`, `writes`, `workspace`,
`subscription`, `currency`, `count`, `max_requests_month`, `tokens`, `databases`, `query`, `leave_out`, `repos`,
`runners`, `table`, `services`, `parts` (each `resource_group` and `services`) and `streak` (`services`, `min` and
`days`), as each source's table says. Each is on [Spend sources](../../integrations/spend-sources.md#the-sources).

### OpenRouter

Read [OpenRouter](../../integrations/spend-sources.md#openrouter) on Spend sources.

### GitHub Actions

Read [GitHub Actions](../../integrations/spend-sources.md#github-actions) on Spend sources.

### AWS

Read [AWS](../../integrations/spend-sources.md#aws) on Spend sources.

### Hetzner

Read [Hetzner](../../integrations/spend-sources.md#hetzner) on Spend sources.

### Portkey

Read [Portkey](../../integrations/spend-sources.md#portkey) on Spend sources.

### LiteLLM

Read [LiteLLM](../../integrations/spend-sources.md#litellm) on Spend sources.

### Azure OpenAI

Read [Azure OpenAI](../../integrations/spend-sources.md#azure-openai) on Spend sources.

### Azure

Read [Azure](../../integrations/spend-sources.md#azure) on Spend sources.

### Anthropic

Read [Anthropic](../../integrations/spend-sources.md#anthropic) on Spend sources.

### OpenAI

Read [OpenAI](../../integrations/spend-sources.md#openai) on Spend sources.

### Google Cloud

Read [Google Cloud](../../integrations/spend-sources.md#google-cloud) on Spend sources.

### Your database's costs

Read [Your database's costs](../../integrations/spend-sources.md#your-database-s-costs) on Spend sources.

### CI jobs

Read [CI jobs](../../integrations/spend-sources.md#ci-jobs) on Spend sources.

## Notices

`notify` takes `kind`, `webhook`, `writes`, `link`, `quiet` (`from` and `until`), `rules` and `other_every_h`. Each
rule takes `id`, `when`, `match`, `then`, `why`, `quiet` and `every_h`, or the first way, `route` and `kind`. Each is
on [Team chat](../../integrations/team-chat.md#its-settings).

### What your own scripts say

Read [What your own scripts say](../../integrations/team-chat.md#what-your-own-scripts-say) on Team chat.

## The default

The default pack has no `connections.yml`: `mand init` writes yours, with your board and your
repositories, as [An example](#an-example) shows.
