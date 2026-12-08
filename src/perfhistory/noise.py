"""The noise measured from runs, and its text (`docs/spec.md`, "Measuring the noise")."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from perfhistory.formats import scaled

LIMIT: Final = 2**53

# A name that TOML reads as a bare key, written as it is (docs/spec.md, "Measuring the noise").
# The class is spelled out, since \d and \w match digits and letters that are not ASCII.
_BARE: Final = re.compile(r"[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class RowNoise:
    """The noise measured for a row that stands out."""

    key: str  # the row's key, as the settings write it
    noise: tuple[tuple[str, int], ...]  # each metric's name and its noise, in the order met


@dataclass(frozen=True)
class TableNoise:
    """The noise measured for a table."""

    id: str
    noise: tuple[tuple[str, int], ...]  # each metric's name and its noise; () for none
    rows: tuple[RowNoise, ...]  # the rows with a noise, in the table's order
    measured: bool  # whether a key of the table has a value of one metric in two runs or more


@dataclass(frozen=True)
class Measured:
    """What `measure` found: each table's noise, and the warnings."""

    tables: tuple[TableNoise, ...]  # one for each table of the settings, in their order
    warnings: tuple[str, ...]  # in the order of docs/spec.md, "Measuring the noise"


def difference(x: int | float, y: int | float) -> int | None:
    """The difference of two values in whole percent, or None when they have none.

    docs/spec.md, "Measuring the noise".
    """
    if x == y:
        return 0
    # compare's test of a change within a noise of n percent, with the smaller value as its base,
    # so that it holds whichever value is A; in floats scaled so that neither side overflows
    # (docs/spec.md, "Comparing" and "Measuring the noise")
    a, b = scaled(x, y)
    change = abs(b - a) * 100
    low = min(abs(a), abs(b))
    if change > float(LIMIT) * low:
        return None
    # The test holds for every n above one for which it holds, so a binary search finds the
    # least: it holds at `high`, and does not below `least`.
    least, high = 1, LIMIT
    while least < high:
        middle = (least + high) // 2
        if change <= float(middle) * low:
            high = middle
        else:
            least = middle + 1
    return high


def noise_text(tables: Sequence[TableNoise]) -> str:
    """What `noise` prints for the tables, each ending in an empty line.

    docs/spec.md, "Measuring the noise".
    """
    text = ""
    for table in tables:
        text += f"[[table]] {table.id}\n"
        if table.noise:
            text += f"noise = {_inline(table.noise)}\n"
        elif table.measured:
            text += "no noise\n"
        else:
            text += "not measured\n"
        for row in table.rows:
            text += f"row {row.key}: noise = {_inline(row.noise)}\n"
        text += "\n"
    return text


def _inline(noise: tuple[tuple[str, int], ...]) -> str:
    """The noise as a TOML inline table, whose keys TOML reads back as the names."""
    return "{ " + ", ".join(f"{_name(name)} = {n}" for name, n in noise) + " }"


def _name(name: str) -> str:
    """The name as a TOML key: bare where TOML allows it, and otherwise a basic string.

    A JSON string is a TOML basic string but for U+007F, which TOML does not allow as it is.
    """
    if _BARE.fullmatch(name):
        return name
    return json.dumps(name, ensure_ascii=False).replace("\x7f", "\\u007f")
