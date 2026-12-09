# Security

## Report a vulnerability

Report it in private: open this repository's Security tab and choose "Report a vulnerability". Please do not open a
public issue for it.

Tell us what you found, how to reproduce it, which version you ran (`mand --version`) and what an attacker could do
with it. We confirm that we received it, tell you what happens next, and credit you in the fix's release notes unless
you prefer not.

## Supported versions

Fixes go into the latest release. Update with `pipx upgrade mandately`.

## How Mandately handles your access

- It reads a board and git providers with credentials you give it on your machine. These are environment variables,
  or the sign-in of the `multica` and `gh` command lines.
- It never writes a token to a file. The file `.mandately/connections.yml` names only a workspace and repositories.
- It runs on your machine, or on a server of yours, and sends your code nowhere. Your agents keep using your model
  accounts as they do today.
- The ledger is a SQLite file on your machine, outside your repository. With Mandately's stack, it is in the stack's own
  Postgres, on your server.
- In the watch week it only reads. Writing to the board or to GitHub stays off until a person turns it on, in a pull
  request that changes `connections.yml`.
