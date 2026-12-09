# SPDX-License-Identifier: BUSL-1.1
"""Evidence: what makes the ledger a record an auditor can rely on. Redaction first: no secret is written
(`redact`). The hash chain links every transition to the one before it and steps over what retention removed
(`chain`). The signed export is a copy of the ledger an auditor checks against the team's published key (`export`). The rest of
a secret's life: each key the team names, by name only, asks for its rotation when it falls due (`rotation`), and the
leak check names a credential an agent left in a transcript or run output by its kind and place (`leaks`)."""
