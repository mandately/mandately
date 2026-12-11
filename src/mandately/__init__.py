# SPDX-License-Identifier: BUSL-1.1
"""Mandately: the operating model as code.

The core is three things: the policy (files a team edits by pull request), the enforcement (pure functions over the
policy and the ledger) and the ledger (one row per unit of work, the same shape for every kind). Adapters connect a
board and a git provider by contract; the core never imports a vendor.
"""

__version__ = "0.1.1"
