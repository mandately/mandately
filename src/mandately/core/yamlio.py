# SPDX-License-Identifier: BUSL-1.1
"""YAML read as fast as the machine allows (STK-4288): PyYAML's libyaml loader where PyYAML was built with libyaml, its
pure-Python SafeLoader otherwise, so a Mandately installed without libyaml still reads every file, only slower. Both
build the same objects (tests/test_yamlio.py reads every YAML file and front matter in this repository both ways). On
the stack's own rules, libyaml read them 7.5 times faster (core.policy's whole load, 0.555 s to 0.074 s), and the
page's rules state 4.9 times faster (1.859 s to 0.383 s): time a pass and every screen spent parsing YAML."""
from __future__ import annotations

import yaml

LOADER = yaml.CSafeLoader if getattr(yaml, "__with_libyaml__", False) else yaml.SafeLoader


def yaml_load(stream):
    """The one YAML document in `stream` (text, bytes or an open file), as `yaml.safe_load` reads it."""
    return yaml.load(stream, Loader=LOADER)  # noqa: S506 - a safe loader, libyaml's or PyYAML's own
