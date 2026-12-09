# Training records

A `literacy` row is one person's training record: the topic, the day it was done, a reference to its evidence, such
as a certificate's number, and the day it is valid until. Your team sets that day on each record. Mandately sets no
period of its own.

```bash
mand training ann "AI basics" --evidence cert-7 --on 2026-11-16 --valid-until 2027-11-16
```

It records the row. Without `--on`, the day is today; without `--valid-until`, the record stays current. A renewal
closes the record before it for the same person and topic, so retention can remove the older one. Record's Training
tab adds the same record with Add a record, written as the person who adds it, who holds `release` in `people.yml`.

`mand report` shows who is current and who is due at the end of its window. For each person and topic it reads the
latest record, so a renewal replaces the one before it. A record is due from its valid-until day on, and a record with
no valid-until day stays current. The people `people.yml` names, the owner and each role, are listed when they have no
record. An export holds every training record, as it holds every other row.

<!-- figure: record-training | Record, Training: each person's latest record per topic, current or due. -->
