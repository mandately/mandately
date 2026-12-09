# SPDX-License-Identifier: BUSL-1.1
"""`python -m mandately.cli`: what `mand schedule` runs each job's command with, so a job runs with the same Mandately
whether or not `mand` is on the PATH."""
from mandately.cli import main

raise SystemExit(main())
