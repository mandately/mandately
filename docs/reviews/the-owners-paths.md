# The owner's paths

`sensitive.yml` lists the paths that always need the owner's go, whatever the class of the work. A change that touches
one of them waits for the owner. It also says what else the [merge check](how-a-change-merges.md) reads in a change:
generated output, the largest file and the credential names a change may add. It lists the checks you know are red,
which hold nothing, the paths every change may touch, such as your agents' notes, and the paths a person looks at.

The rule is `sensitive.yml` `go_paths`, read by the merge check on every change. No consent stands for the owner's
go on a path in `sensitive.yml` `never_consent`, and only the owner, as `people.yml` `owner` names them, gives that go.

## Change it in the app

Settings > Company, The owner's paths and keys: each key below is one setting there. Change one, see the one line it
changes, and open the pull request. Flows > Pull requests shows the same keys under What the merge check holds. The
pull request is itself a change to `.mandately/sensitive.yml`, so it waits for the owner's go.

<!-- figure: owners-paths | Settings > Company: the owner's paths and keys, each a setting of sensitive.yml -->

## The default

<!-- pack: sensitive.yml -->

The rules themselves are among them, so changing a rule needs the owner's go too.

## Settings

### `go_paths`

Path patterns, matched against every path a change touches:

- `*` matches any characters, slashes included, so `infra/*` covers everything under `infra/`.
- `?` matches one character.
- `[ab]` matches one of the characters inside.

A pattern without a wildcard matches that one file.

A pattern holds in every repository your rules read. Start it with a repository's name and a colon, and it holds in
that repository only: `api:alembic/*` holds a change to `alembic/env.py` in `api`, and none in `web`. The name is the
repository's own, `api`, or with its owner, `wexby-labs/api`. A colon always names a repository.

When the merge check has no repository for a change, every pattern holds it, the stricter reading.

A GitHub Actions workflow that `go_paths` holds, a file under `.github/workflows/`, needs no owner's go when its diff
adds no secret, no trigger and no permission. The merge check reads each added line for `secrets`, and each added or
removed line for the `on:` key and what sits under it and the `permissions:` key and what sits under it, comments left
out. So a dropped `branches:` filter or a dropped `contents: read` waits as a new trigger does. A new step or a
changed command passes on to its class's word, and the check names each workflow it cleared. A workflow the change
adds, renames or copies into the folder, one that changes any of the three, or one whose diff GitHub does not show,
still waits for the owner's go, and the check says why. The issue's `scope:` still binds the workflow, as it binds any
path here.

### `free_paths`

Path patterns every change may touch, whatever its issue's consent, matched as `go_paths` are, a repository's name
included. The default lists your agents' notes: an `AGENTS.md` at any depth. An agent writes what it learned there, in
the change that taught it, so its issue's `scope:` lines need not name the file.

A path here is in every issue's [consent](../intake/consent.md), and nothing more: a path that `go_paths` also holds
still waits for the owner's go.

### `look_paths`

Optional, none unless you set it. Path patterns of what draws something on a screen, matched as `go_paths` are, a
repository's name included. Under a [`check: visual`](../intake/consent.md#the-lines) line, a change waits for a
person's look only when it touches one of them. A change that touches none merges without a look, and its
[merge check](how-a-change-merges.md#what-else-holds-a-change) says so in one line naming `look_paths`. The exception
is an item whose own `check` metadata says `visual`: it waits for its look whatever its change touches. Set it only on
the item whose look is owed on a change that draws nothing, never on every item. A person's `ok`
is about those paths alone. It stands over a new commit that adds and removes the same lines in them, though the
change's other files moved: a docs line, a new code file, a copy of main that came or went. A line moved in them
waits for a new look.

Without `look_paths`, every change under a visual check waits for its look. When the merge check has no paths for a
change, it waits too, the stricter reading.

### `never_consent`

Optional, none unless you set it. The paths no consent gives the owner's go on, however an issue's `scope:` names
them, read as `go_paths` are: what CI runs, and the rules of who merges what, this check among them. A change to one
always waits for the owner's own go, even where [`consent_stands_for_owner_go`](../reference/rules/classes.md#consent-stands-for-owner-go)
is `true`.

```yaml title=".mandately/sensitive.yml"
never_consent:
  - ".github/workflows/*"
  - ".mandately/people.yml"
  - ".mandately/classes.yml"
  - ".mandately/sensitive.yml"
```

### `never_deputy`

Optional, none unless you set it. The paths a person's [deputy](../workspace-management/people-and-rights.md#deputy) never gives the go on, read as
`go_paths` are. A change to one waits for a person's own go, whatever the deputy says.

Mandately always keeps `people.yml`, `classes.yml`, `sensitive.yml`, `zones.yml`, `routing.yml` and `keys.yml` from a
deputy: who holds what, and the zone, seat and credential names a deputy has. Name here what else sets a deputy's
reach on your team, such as your limits or your sign-in code.

An ask about work whose consent covers one of these goes to the person, never to the deputy. So a `scope:` line that
covers one and reaches past it, such as `src/*` over `src/admin/app/*`, is named at
[filing](../work-and-ships/who-starts-first.md#what-a-filing-names) until it is narrowed or the brief names that path.

```yaml title=".mandately/sensitive.yml"
never_deputy:
  - "ceilings.yml"
  - "api:app/auth/*"
```

### `generated`

Path patterns of generated output, matched as `go_paths` are, a repository's name included. A change that adds or
edits one waits for the owner's go, and consent never covers it. Removing generated output needs no go.

### `max_blob_mb`

The largest file a change may hold, in megabytes. A change that adds or edits a larger file waits for the owner's go, and
consent never covers it. Mandately reads each file's size only when this is set. Without it, any size passes.

### `keys`

What reads as a credential's name in the lines a change adds. On an issue whose consent has a `keys:` line, a name the
change adds that the line does not list fails the merge check. A `go` changes nothing: the change passes once the name
leaves it, or once a person who may release adds the name to the issue's consent. The merge check asks them on the
issue, naming the lines it needs.

- `names`: names to find whatever their shape, such as `DSN`.
- `pattern`: a regular expression for the other names, with no groups. Without it, a word in capitals that holds
  `TOKEN`, `KEY`, `SECRET` or `PASSWORD`, such as `STRIPE_SECRET_KEY`. `""` reads only `names`.
- `reads`: where those other names are read from the environment or a secret store, as rows. With it, a name the
  pattern finds counts only on an added line a row reads it from, so a constant such as `FLOW_KEYS`, an attribute, a
  test's fixture or a line in your docs is no credential. Each row has `files`, path patterns (`!` takes one out, and a
  pattern with no `/` matches a file's name), and `read`, a regular expression that captures the name as
  `(?P<name>...)`, read line by line. Without `reads`, the pattern reads every added line.

A name the change only moves is not one it adds: a name its removed lines or the lines around them hold is left out.

On such an issue, a file whose added lines GitHub does not show, such as a diff too large to show, is read from the
change's two commits instead, with the git connection's own access. A file that cannot be read that way either waits
for the owner's go: its names could not be read.

### `steward`

The changes your Steward merges alone. The Steward is an agent you trust to read a change in your place. Its pass stands
for the owner's go on the paths you list here, and nowhere else. When its pass counts, and how the canary tests it, is
on [The Steward](the-steward.md).

- `agent`: the agent, as `people.yml` lists it under `agents`. A name on the board never makes an agent the Steward.
- `merges`: path patterns, read as `go_paths` are, a repository's name included.
- `canary`: optional. `issue`, where the canary asks, your control issue without it; `every_days`, how often, 7 by
  default; `timeout_min`, how long the Steward has to answer, 120 by default.

#### The canary

Read [The canary](the-steward.md#the-canary) on The Steward.

### `known_red`

The checks your main branch requires that you know are red, each with the issue that makes it green. A listed check
holds no change in its repository. It holds nothing while it is red on main, and nothing while it is red, running or
missing on a change. The merge check names it and its issue below its first line.

- `repo`: the repository, by its own name, `api`, or with its owner, `wexby-labs/api`.
- `check`: the check's name as your forge shows it, such as `e2e`.
- `issue`: the issue that makes it green, such as `WX-9`.

While a check is listed, a change merges without it passing, and a red on main in that check is not kept on the
ledger or run again. Remove the entry in the change that makes it green, and the check holds changes again. Without
`known_red`, every required check holds the change it is red on.

### `format`

The layout this file is written in. A file without it is format 1. Leave it as it is: when a new version of Mandately
changes the layout, `mand upgrade --apply` rewrites the file and this number. Read more on the
[Upgrades](../workspace-management/upgrades.md) page.

## Change it

Your deploy configuration and the Dockerfile now wait for the owner too:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
  - "infra/*"
  - "deploy/*"
  - "Dockerfile"
```

Keep `.mandately/*` in the list, or a change to your rules could merge without the owner.

Database migrations wait for the owner in the `api` repository only, and the rules in every repository:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
  - "api:alembic/*"
```

Built output now waits for the owner too:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
generated:
  - "*node_modules/*"
  - "dist/*"
  - "*__pycache__/*"
```

Your Steward merges changes to the docs of your `rules` repository alone, while the rest of that repository waits for
the owner:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
  - "rules:*"
steward:
  agent: Steward
  merges:
    - "rules:docs/*"
```

Large files and one more credential name are checked too:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
max_blob_mb: 5
keys:
  names: [DSN]
```

A credential is a name your code reads from the environment, an env file, a compose `environment:` entry or a GitHub
secret, never a constant that holds `KEY`, and never a name your tests set or read (`!tests/*`):

```yaml title=".mandately/sensitive.yml"
keys:
  reads:
    - files: ["*.py", "!tests/*"]
      read: '(?:environ\.get|getenv)\(\s*[''"](?P<name>[A-Z][A-Z0-9_]*)[''"]'
    - files: ["*.env", ".env.*"]
      read: '^\s*(?:export\s+)?(?P<name>[A-Z][A-Z0-9_]*)='
    - files: ["*compose*.yml"]
      read: '^\s*-?\s*(?P<name>[A-Z][A-Z0-9_]*)\s*[:=]'
    - files: [".github/workflows/*"]
      read: '\bsecrets\.(?P<name>[A-Z][A-Z0-9_]*)'
```

Your agents' notes and your contributing guide may change in any issue's work, in every repository:

```yaml title=".mandately/sensitive.yml"
free_paths:
  - "AGENTS.md"
  - "*/AGENTS.md"
  - "CONTRIBUTING.md"
```

Under a visual check, a person looks only at changes to your app's screens and to the site in `web`:

```yaml title=".mandately/sensitive.yml"
look_paths:
  - "app/screens/*"
  - "app/components/*"
  - "web:src/*"
```

The end-to-end tests in `api` are red until WX-9 lands, and hold nothing until then:

```yaml title=".mandately/sensitive.yml"
go_paths:
  - ".mandately/*"
  - ".github/workflows/*"
known_red:
  - repo: api
    check: e2e
    issue: WX-9
```
