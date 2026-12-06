"""What the test files share: the sample's paths and texts, and helpers that make or read files."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from perfhistory import draw
from perfhistory.collect import Result
from perfhistory.history import Entry, History
from perfhistory.records import Metric

SAMPLE_ROOT = Path(__file__).parent / "sample"
EXPECTED = Path(__file__).parent / "expected"

# The text of the sample's `perfhistory.toml` (`tests/sample/`, and docs/spec.md, "A worked
# example").
SAMPLE = (SAMPLE_ROOT / "perfhistory.toml").read_text(encoding="utf-8")

# The sample's criterion results of the baseline `first`, each of which the fixture `second`
# copies to the baseline `second`.
CRITERION_FIRST = [
    "target/criterion/query/t4/small/first",
    "target/criterion/query/top10/small/first",
    "target/criterion/query/t4/large/first",
    "target/criterion/extra/first",
]

# The columns of the sample's first table, as its settings give them.
FIRST_COLUMNS = """columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Instructions", metric = "instructions", format = "count" },
  { head = "Peak", metric = "peak_bytes" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
"""

# The rows of the sample's first table, as its settings give them.
FIRST_ROWS = """rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
  { key = "query/top10/{}", label = ["`top(10)`"] },
]
"""

# The sample's first table, as its settings give it, found once in `SAMPLE`.
FIRST_TABLE = (
    """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
"""
    + FIRST_COLUMNS
    + FIRST_ROWS
)

# The pivot file's table: the sample with its first table made this one shows the same keys.
PIVOT_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
columns = [
  { head = "Threshold 4", key = "query/t4/{}", metric = "time_ns" },
  { head = "`top(10)`", key = "query/top10/{}", metric = "time_ns", format = "duration", unit = "us" },
  { head = "Trend", key = "query/t4/{}", metric = "time_ns", format = "trend" },
]
"""

# The table of the pivot file with rows, which the sample's first table is made in its turn.
PIVOT_ROWS_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },
]
rows = [
  { key = "t4", label = ["threshold 4"] },
  { key = "top10", label = ["`top(10)`"] },
]
"""

# The error of the chart `times` that is stale on a machine without the extra.
NEEDS_MATPLOTLIB = "the chart times needs matplotlib; install perfhistory[charts]"

# A chart of the sample's first table, appended to the sample's settings.
CHART = """
[[chart]]
id = "times"
table = "search"
metric = "time_ns"
"""

# A pivot table with rows, appended to the sample's settings: a number for each list, mode and
# length.
PAIRS_TABLE = """
[[table]]
id = "pairs"
over = ["4", "5"]
over_head = "Length"
labels = ["Mode"]
columns = [
  { head = "`a`", key = "pairs/{row}/a/{}", metric = "at_most_ratio" },
  { head = "`b`", key = "pairs/{row}/b/{}", metric = "at_most_ratio" },
]
rows = [
  { key = "whole", label = ["whole"] },
  { key = "internal", label = ["internal"] },
]
"""


def changed(text: str, *changes: tuple[str, str]) -> str:
    """`text` with each `old` replaced by its `new`, each `old` found exactly once."""
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def without_matplotlib(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stands for a machine without the extra."""
    monkeypatch.setattr(draw, "has_matplotlib", lambda: False)


def edit_json(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    """Changes the JSON file at `path` by `change`, which edits the object it is given."""
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def files(root: Path) -> dict[str, bytes]:
    """Every file under the root, by its path relative to it."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def entry(id: str, *results: Result, text: str = "t") -> Entry:
    """An entry made by hand, of the date `2026-11-27 10:00` on the machine `box`."""
    return Entry(id, "2026-11-27 10:00", "box", text, results)


def result(key: str, **metrics: Metric) -> Result:
    """A result of the section `s`, made by hand."""
    return Result("s", key, dict(metrics))


# The history `H` (four entries, in order; every metric not named is absent).
H = History(
    (
        entry("o", result("inputs/small", words=Metric(3))),
        entry(
            "a",
            result("query/t4/small", time_ns=Metric(100, 90, 110)),
            result("query/t4/large", time_ns=Metric(2000)),
        ),
        entry(
            "b",
            result("query/t4/small", time_ns=Metric(120)),
            result("query/top10/small", time_ns=Metric("n/a")),
        ),
        entry(
            "c",
            result("query/t4/small", time_ns=Metric(80, 70, 95), instructions=Metric(5000)),
            result("query/t4/large", time_ns=Metric(1500)),
            result("query/top10/small", time_ns=Metric(40)),
        ),
    )
)
