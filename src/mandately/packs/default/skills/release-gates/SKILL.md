---
name: release-gates
description: Load before you plan, brief or review a change that will ship to production, and after its deploy runs. Says what a release needs before a person says ship, how to write the ship brief, and how to read the deploy's result, all without production credentials.
---

# Release gates

What a change needs before and after it ships. Everything here works without production credentials. The steps that
need them are named in the brief, and a person, or Mandately's Shipper, runs them once a person says `ship`.

## Before ship: the ship brief

Write one ship brief for the range of commits that will ship, and post it on the ship's issue. It is complete when no
line is left blank.

```markdown
## Ship brief: <first commit>..<last commit>

### What changed
- the commits, and the parts of the product they touch
- the images or packages the deploy will build

### What else moves
- each place the range touches outside the code: database schema, settings and secrets, stored files, caches,
  a third party's settings
- for each, the step that moves it and when: before, during or after the deploy

### Findings
- [ ] each question the range raises, with its answer

### Checks before the deploy
| check | result | who |
|---|---|---|

### Steps after the deploy, written out in full
| # | when | the exact command | who | done |
|---|---|---|---|---|

### Not visible from the repository
- [ ] each place the brief cannot read from the code, marked yes or no by a person
```

Who runs a step:
- **agent**: it needs no credentials, such as a local check, a code change or a request to a public address.
- **person**: it touches production, a cloud account or a secret, or it starts the deploy.
- **automatic**: the deploy pipeline does it. The brief still names it, so nobody runs it twice and nobody assumes it
  ran.

In review, each of these is a finding: a place the range moves with no step, a step without its runner, a step not
written out as a command, or a finding without an answer.

## The rules that hold every time

- **The database moves forward. A rollback moves only code back.** After a migration, the previous image may not start
  against the new schema. Roll forward, or roll back only a part with no schema dependency. Say which in the brief,
  before the deploy.
- **A table the shipped code reads is part of the schema**, whoever made it. A row the new code needs is a step in the
  brief.
- **A status 200 is not "it works".** A page can answer 200 and render nothing. After the deploy, load the real page in
  a browser, and fail on a page error or an empty main heading.
- **A value compiled into a build is checked in the build.** The settings can say one thing while the built bundle
  holds another. Read the artefact itself.
- **A check that cannot see a thing has no opinion about it.** When a check lacks access, it says it could not look.
  It never passes or fails what it did not see.
- **Check the real path.** Run the actual command in the actual environment, not a syntax check, a copied fragment or a
  hand-typed query beside it.
- **A new check is proved once.** Run it against a build that has the defect, and see it fail.

## After the deploy: a run is not a deploy

A pipeline run can report success and ship nothing: a newer run took its place, or the step that picks what to build
picked nothing. After every deploy, whoever started it:

1. finds the run for the commit they meant, not the newest run;
2. reads each job's result, not the run's colour: the deploy job succeeded, and was neither skipped nor cancelled;
3. reads the checks after the deploy the same way: a rollback step that ran is a failed deploy;
4. posts the run, its job results and the commit on the ship's issue.

Skipped or cancelled means nothing shipped. Start the deploy again once nothing else waits. It is never "done".

## Where your team's specifics go

This skill holds the rules that travel. Your deploy commands, your pipeline's names and the places your product keeps
its state belong in your own guide, and the ship brief points at it. A trap your team pays for goes there, in the change
that found it.
