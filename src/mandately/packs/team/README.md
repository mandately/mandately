## The small team pack

These rules start from the small team pack: 2 to 10 people and their agents. They are the default rules with the
changes below.

**Classes.** A irreversible or external work starts on a release and merges on a go, and ships on the owner's `ship`
only. B money and C what users see start on a release, merge on a go and ship on a `ship`. D internal and E reading
and reporting start and merge alone.

**People.** The owner holds every right. The people you named besides the owner may release, go and ship, except a
`ship` for class A, which stays with the owner.

**Timeouts.** A review is asked for after 8 hours, then again a day later. Blocked work asks its assignee after a
day, again a day later, then the owner. In `lifecycle.yml`, under `request` and `build`: `in_review` and `blocked`.
