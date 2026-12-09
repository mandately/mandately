# keys.yml

`keys.yml` names the keys your team holds, who holds each, and the day each is due to be rotated. `mand up` gives each
key to the part of the stack that holds it, and nothing else. When a key's due day comes, you are asked once to rotate
it. The file also says where the leak check looks for a credential your agents left behind. It is optional: without it,
the stack gets what your connections read, and nothing is asked.

The file holds names, holders and days, never a value. If anything in it has the shape of a credential, Mandately
refuses the file and names the key, without repeating what it found.

```yaml title=".mandately/keys.yml"
keys:
  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}
  CLAUDE_CODE_OAUTH_TOKEN: {held_by: [runner:worker, runner:review]}
  OPENROUTER_API_KEY: {rotated: 2026-10-14, every: 90, held_by: runner:worker}
  DEPLOY_KEY: {due: 2027-01-31}
  STRIPE_SECRET_KEY: {held_by: outside:product}
scan:
  - ~/.claude/projects
  - /var/log/agents
```

## Change it in the app

Reports > Record > Keys holds each key and where the leak check looks.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/keys.yml.json`, when these docs are built. What each one does, with an
example, is on [Zones and keys](../../agents-and-automation/zones-and-keys.md#the-keys-your-team-holds).

<!-- settings: keys.yml -->

## When a key is due

This part is on its own page now: read [Key rotation and leaks](../../workspace-management/key-rotation-and-leaks.md#when-a-key-is-due).

## The leak check

This part is on its own page now: read [Key rotation and leaks](../../workspace-management/key-rotation-and-leaks.md#the-leak-check).

## When a key is missing

This part is on its own page now: read [Key rotation and leaks](../../workspace-management/key-rotation-and-leaks.md#when-a-key-is-missing).

## The default

<!-- pack: keys.yml -->

## Change it

Edit the file and open a pull request. It is in `.mandately/`, so the change waits for the owner's go. The watch
reads it again on its next pass after the merge, and `mand up` carries the keys again on its next run.
