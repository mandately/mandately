## The regulated team pack

These rules start from the regulated team pack: a team that must show a person's word on every change. They are the
default rules with the changes below.

**Classes.** Work with no class counts as B, so it waits for a release, a go and a `ship`. A irreversible or external
and B money start on a release, merge on a go and ship on the owner's `ship` only. C what users see starts on a
release, merges on a go and ships on a `ship`. D internal starts alone and merges on a go. E reading and reporting
starts and merges alone.

**People.** The owner holds every right. The people you named besides the owner may release, go and ship, except a
`ship` for classes A and B, which stays with the owner.

**Paths.** Everything under `.github/` and `migrations/` needs the owner's go, beside the default pack's paths.

**Timeouts.** A review is asked for after 4 hours, again 4 hours later, then the owner. Blocked work asks its
assignee after 8 hours, again 8 hours later, then the owner. A failed deploy and an incident nobody triages are asked
about after 1 hour, then again 1 hour later; a failed deploy then goes to the owner. In `lifecycle.yml`: `in_review`
and `blocked` under `request` and `build`, `failed` under `ship`, `waiting` under `incident`.
