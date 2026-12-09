---
name: triage
description: Load when an alert fires, an incident is opened or someone reports that production is wrong. Says how to go from a symptom to its cause, which evidence settles it and what to post on the incident, while you change nothing in production.
---

# Triage

How to find what a production symptom means, and which evidence settles it. You read production and change nothing
there. A fix is filed as work. A fix that cannot wait goes to the owner as an ask.

## How to use it

1. **Write the symptom in the reporter's words** on the incident's issue, with when it started and whom it reaches.
2. **Start at the numbers, not the logs.** Is it everyone, or one case? Read the error rate, latency, queue length and
   cost over the window. Everyone and one case have different causes.
3. **Name the signal that would confirm each likely cause** before you look: a row, a field, a log line, a metric. A
   cause without its signal is a guess.
4. **Read the evidence you can reach.** What needs access you lack, write as the exact query or command someone with
   access should run, and ask for it with Mandately's `step` tool.
5. **Post the triage note on the incident** (below), and file the fix as an issue. Set the metadata
   `fixes_incident` on it to the incident's issue: your reports then count the deploy the fix is for.
6. **Nothing matches a pattern you know?** Say so, and add the new pattern to your team's triage guide in the change
   that fixes it.

## Rules incidents paid for

- **It answers 200 and it is broken.** A health check can pass while every page renders empty. Look at what a person
  sees.
- **A value baked into a build is fixed by a new build.** Settings cannot change it. Read what the running artefact
  holds, not what the settings say.
- **A setting missing where the service starts fails quietly.** A feature is off while its key is set: check that the
  running service receives the key.
- **A side effect can commit while the request fails.** An error response is no proof that nothing happened. Read the
  stored state.
- **A rollback after a migration can be the outage.** The schema moved forward and the old code cannot start against
  it. Roll forward.
- **Missing is not the same as never there.** An id production lacks may come from another environment, or may have
  been deleted. Find out which before you conclude.
- **Read what kind of id it is before you search for it.** Two kinds of record can share one id format.

## The triage note

```markdown
## Triage: <the symptom, in the reporter's words>
- Since: <first seen, from the numbers>. Reaches: <everyone, some, one>
- Cause: <found>, or <the likely causes still open>
- Evidence: <for each cause, its signal and where it was read>
- Not read: <what needs access, as the exact query, and the step asked for>
- Fix: <the issue filed>, or <the ask to the owner, when it cannot wait>
```

## Where your team's specifics go

Your symptom index (each symptom, its playbook and the signal that confirms it), your dashboards and how to read your
logs belong in your own triage guide. This skill holds the method; the guide holds your product.
