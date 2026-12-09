# GitHub

GitHub is where Mandately reads your code: the repositories your rules name, their pull requests, checks and deploys.
Once your rules are on, it posts the merge check on each pull request, and it can merge and start your deploys. The
rule is `connections.yml` `git`, and Mandately signs in with its GitHub App or a token, `MANDATELY_GITHUB_APP_ID` or
`GITHUB_TOKEN` in `keys.yml`.

```yaml title=".mandately/connections.yml"
git:
  kind: github
  repos:
    - acme/api
    - acme/web
  writes: true
  issue_prefix: ACME
```

## The GitHub sign-in

Mandately reads GitHub with the first of these it finds on the machine that runs the watch: a GitHub App of its own,
`GITHUB_TOKEN`, `GH_TOKEN`, or the GitHub command line's sign-in, `gh auth login`. `mand start` signs in to GitHub as
the account your agents push as, and Mandately uses that sign-in too. What each needs, permission by permission, is in
[A GitHub token](../getting-started/on-a-multica-you-run.md#a-github-token).

A GitHub App has a rate limit of its own. Give Mandately one when your token is shared, with your CI or with your
people's own `gh`: otherwise a baseline over a busy history shares that limit with them. Mandately signs the App's
token itself and replaces it every hour. Set `MANDATELY_GITHUB_APP_INSTALLATION` too if the App is installed on more
than one account, and keep the private key readable by this user only. `MANDATELY_GITHUB_APP_ID` is the App's ID, or
its client ID, from which Mandately reads the ID.

## The merge check, required on main

Once your rules are on, Mandately posts the merge check on each open pull request's latest commit (git's `writes`).
Main waits for it once it requires it: on [Integrations](integrations.md), an owner presses Require it on main, and
Mandately adds `mandately/merge-check` to what main requires, for each repository it watches. It never removes a check
that is already required. Or do it by hand, in your repository's settings on GitHub: only a repository admin can. The
setup check reads it as its Branch protection piece.

A token's status check can come from any account that may write to your repository, an agent's push account too. An
App posts the merge check as its own check run, which needs Checks: read and write. Main can then require
the check from that App alone, so an agent's push account cannot turn it green. [Require the check from Mandately's App](../getting-started/on-a-multica-you-run.md#require-the-check-from-mandately-s-app)
says how to make one.

## Its settings

| setting | what it is |
|---|---|
| `kind` | `github` |
| `repos` | the repositories to read, as owner/name |
| `issue_prefix` | your board's issue key, such as `ACME`: a pull request naming ACME-12 belongs to that issue |
| `api` | the GitHub API you expect, as a check, such as `https://github.acme.dev/api/v3` for GitHub Enterprise: a token goes only to the host it came with, and a different one here stops the connection |
| `agent_markers` | words that, in a commit's co-author line, mark an agent's work |
| `deploys` | what counts as a deploy: `deployments` (the default), `releases`, `workflow` or `none` |
| `environments` | the deployment environments that count; `production` unless you say otherwise |
| `workflows` | with `deploys: workflow`, the GitHub Actions workflows that deploy, each by its name or its file, such as `[deploy]` or `[deploy.yml]`. Each run of one on your main branch counts as a deploy once it ends: a success as a success, a failure or a time-out as a failed deploy. A run that was cancelled or skipped counts as none, and a run started again counts once, as its latest attempt. Leave it out when `deploy_workflows` names the workflow: Mandately reads the runs of the workflows it starts. Needs Actions: read |
| `writes` | `false` in the watch week; `true` lets Mandately post the merge check and its asks on pull requests. With the rules on, `mand init` writes it `true` beside the board's, so a new board's Integrations can require the check on main. Each pass of `mand watch` posts the check on every open pull request's latest commit: it passes when the change may merge; it is pending while the change waits for a person's word, and names the word and who can give it; it fails when a file is outside the consent of the issue the change names where the scope binds it ([`consent_scope`](../reference/rules/classes.md#consent-scope)), and names the `scope:` line it needs. A `go` changes nothing there: the check passes once the file leaves the change, or once a person who may release posts that line in a `## Consent` block on the issue |
| `check_context` | the merge check's name, which branch protection can require; `mandately/merge-check` unless you say otherwise. With a GitHub App, Mandately posts it as the App's check run, and Require it on main names the App as its source, so a check of that name from any other account counts for nothing. With a token, it is a commit status, which any account that may write to the repository can post too. Read [Require the check from Mandately's App](#the-merge-check-required-on-main) |
| `merges` | `false` unless you say otherwise: Mandately posts the merge check and merges nothing. `squash`, `merge` or `rebase` lets it merge each pull request whose check passed at its latest commit, once the checks your main branch requires are green there, by that method. Pull requests merge in the order their checks passed. When GitHub will not merge one, your Integrator agent is asked on its issue, once for each commit. Needs `writes: true`, and a token that may read which checks your main branch requires: read access to administration, unless a ruleset requires the merge check. Read [Integrator](../agents-and-automation/roles/integrator.md) |
| `deploy_workflows` | the workflow that deploys each repository, such as `{acme/api: deploy.yml}`. A person's `ship` starts it on the main branch with GitHub Actions' `workflow_dispatch`, so its credentials stay in GitHub. It starts only while that branch is at the newest merge Mandately has read. A repository can list several workflows instead, chosen by the paths a change touches: read [Several deploy workflows](#several-deploy-workflows). None unless you name one. Needs `writes: true`, and the board's too. Read [Shipper](../agents-and-automation/roles/shipper.md) |
| `identities` | the GitHub logins that act, kept apart, such as `{gate: acme-gate[bot], lander: acme-lander[bot], agents: [acme-agents[bot]]}`: `gate` posts the merge check, `lander` merges, and `agents` lists the logins your agents push with. A merge check another login posted counts as not passed, so nothing merges on it. A status or check run from one of `agents` counts for nothing, so an agent cannot turn a required check green. An agent's login may be neither the merge check's login nor the lander's. With a GitHub App, the merge check's login is the App's, its name and `[bot]`. Only Mandately reads `identities`: GitHub itself merges on any account's check until main requires it from the App. None unless you name them. Read [Who posts it](../reviews/how-a-change-merges.md#who-posts-it) |

## Several deploy workflows

A repository can deploy in more than one way, such as a web app and a mobile app. List each workflow under it:

```yaml title=".mandately/connections.yml"
git:
  kind: github
  repos: [acme/product]
  writes: true
  deploy_workflows:
    acme/product:
      - workflow: app-release.yml
        paths: ["app/*", "packages/*"]
        environment: app-store
        inputs:
          sha: "{sha}"
          channel: production
      - workflow: deploy.yml
        environment: production
        inputs:
          services: {run: .mandately/scripts/services.sh}
```

Each entry takes these keys:

- `workflow`: the workflow's file.
- `paths`: the path patterns that choose it. A `ship` starts it when a change it carries touches one. A workflow
  without `paths` takes the rest, the paths no other workflow names.
- `inputs`: what the workflow starts with. A value, where `{sha}` becomes the commit it deploys, or `run:` and a
  command whose output is the value.
- `environment`: the deployment environment its deploy comes back from. With more than one workflow, each names its
  own, so each deploy comes back to the workflow that started it. A missing or shared one is an error that names the
  workflow. List each under `environments` too.
- `after`: another workflow of the same repository that this one starts after, such as `after: deploy.yml` for an
  app that needs the API it calls. One `ship` starts this one only once that one has shipped, at the commit that one
  shipped, even if your main branch has moved on since. So its `inputs` carry `{sha}`, or the file is an error. If
  that one fails or stops, this one does not start, and one line on the issue says so. If that one has nothing to
  ship, this one starts at once.

Here a `ship` of a change under `app/` starts `app-release.yml` only, and a change under `api/` starts `deploy.yml`. A
change that touches both starts both. A change that merged while the Shipper was off has no paths on record, so it
starts every workflow. Each workflow rides the train as a place of its own, such as `acme/product (deploy.yml)`, and
ships on its own. When `app-release.yml` fails and `deploy.yml` succeeds, the app's changes wait for your next `ship`,
which starts `app-release.yml` only.

A `run:` command runs on the machine that runs `mand`, in your repository's folder, before Mandately reads GitHub. It
gets the repository, the commit, the workflow and the changed paths, one per line, in `MANDATELY_REPO`,
`MANDATELY_SHA`, `MANDATELY_WORKFLOW` and `MANDATELY_PATHS`; the commit that workflow's last successful deploy shipped in
`MANDATELY_BASE`, unset before the first; the requests the deploy carries, with their metadata, as JSON in
`MANDATELY_REQUESTS` (`[{"issue": "WX-12", "metadata": {...}}]`); and no token. When a change merged while the Shipper
was off, Mandately has no paths for it on record: the paths are then the files git shows changed since
`MANDATELY_BASE`, and before the first deploy `MANDATELY_PATHS` is unset. A command that reads files of the
repository names them under `files:` (`{run: ..., files: [app/app.config.ts]}`), and Mandately brings them at the commit
and at the base first, so the stack's checkout holds them when the command reads them. It runs with that machine's access, so name
a command your agents cannot change, such as a script under `.mandately/`. On the stack, the folder is the stack's own
checkout of your repository, whose files stay as they were when the stack was set up: a script that must be the one on
`main` reads itself at the commit, as in `sh -c 'git show "$MANDATELY_SHA:.mandately/scripts/mode.py" | python3 -'`.
Keep it under `.mandately/`: the stack's checkout fetches a file's contents only when something reads it, the command
has no token to fetch with, and the watch reads every file of `.mandately/` each time your rules change on `main`. When it fails, or runs past 60 seconds, that workflow
stays unstarted and Mandately says so on the issue. The ledger keeps the names of the inputs sent, never their values.

## What a pass asks of GitHub

Each pass of `mand watch` first asks GitHub whether anything changed in each repository: its open pull requests and
its events, each asked with the answer GitHub gave last time. When neither changed, GitHub answers "not modified", which
costs nothing from your rate limit, and the pass reads nothing more there. A quiet pass makes 2 calls a repository. A
repository is read in full when something changed, while a check runs or a new commit waits for its checks, for 10
minutes after Mandately starts a run, and at least once an hour. So a check someone runs again by hand shows within
that hour. A commit's files and finished checks are read once and kept.

## Tokens

The token is never in `connections.yml`. Mandately reads it on the machine that runs the watch, together with the
host it was issued for, and sends it only there:

| token | its host |
|---|---|
| a GitHub App: `MANDATELY_GITHUB_APP_ID`, and `MANDATELY_GITHUB_APP_KEY`, the path to its private key | `GITHUB_API_URL`, else github.com |
| `GITHUB_TOKEN`, else `GH_TOKEN` | `GITHUB_API_URL`, else github.com |
| the GitHub command line's sign-in | the host `api` names, else github.com |

To use GitHub Enterprise, set `GITHUB_API_URL` on the machine, beside its token, and name the same API in `api`.
