"""cli/yamledit's edits of one list entry (STK-3325): a one-line `- {...}` entry changes only the value that changed,
a quoted value may hold brackets and commas, and an entry written again keeps its end comment, whatever quotes or
apostrophes its values hold."""
from __future__ import annotations

import pytest
import yaml

from mandately.cli import yamledit


@pytest.mark.parametrize("value", ["don't stop", '"a\\"b"', "'it''s'", "'a # b'", '"x # y"', "plain"])
def test_an_entry_written_again_keeps_its_end_comment(value):
    text = f"w:\n  - {{note: {value}, x: 1}}   # c\nz: 1  # z\n"
    out = yamledit.put(text, ("w", "0", "y"), 3)
    assert out.splitlines()[1].endswith("  # c") and out.splitlines()[2] == "z: 1  # z"
    assert yaml.safe_load(out)["w"][0] == {**yaml.safe_load(text)["w"][0], "y": 3}


def test_a_value_changed_in_its_entry_changes_only_that_value():
    text = "w:\n  - {name: a, pattern: '^[a-z], (x)$', n: 1}  # kept\n"
    out = yamledit.put(text, ("w", "0", "n"), 2)
    assert out == "w:\n  - {name: a, pattern: '^[a-z], (x)$', n: 2}  # kept\n"


def test_a_quoted_value_with_brackets_and_commas_is_changed_in_place():
    text = 'w:\n  - {name: a, pattern: "[a-z]{2}, \\"q\\"", n: 1}\n'
    out = yamledit.put(text, ("w", "0", "pattern"), "^b$")
    assert out == "w:\n  - {name: a, pattern: ^b$, n: 1}\n"


def test_an_entry_over_more_lines_is_written_on_one_line_without_a_comment_from_inside_it():
    text = "w:\n  - name: a   # inside\n    x: 1\nz: 1\n"
    out = yamledit.put(text, ("w", "0", "x"), 2)
    assert yaml.safe_load(out) == {"w": [{"name": "a", "x": 2}], "z": 1}


@pytest.mark.parametrize("line, comment", [
    ("k: don't  # c\n", "# c"),
    ("k: 'a # b'  # c\n", "# c"),
    ('k: "a \\" # b"  # c\n', "# c"),
    ("k: 'it''s # no'  # c\n", "# c"),
    ("k: [a, 'b # c', d] # e\n", "# e"),
    ("- 'x' # c\n", "# c"),
    ("k: a#b\n", ""),
    ("k: v\n", ""),
])
def test_the_end_comment_of_a_line_is_found_past_quotes_and_apostrophes(line, comment):
    col, text = yamledit._comment(line)
    assert text == comment and (not comment or line[col:].rstrip("\n") == comment)
