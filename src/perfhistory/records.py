"""The records format, read and written (`docs/spec.md`, "Records")."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from perfhistory.errors import PerfhistoryError

Value = int | float | str

NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?")

# The most digits a field of a number's form may have: the least limit that Python allows on the
# digits `int` reads, so that `int` takes every field that passes (docs/spec.md, "Records").
MAX_DIGITS = 640


@dataclass(frozen=True)
class Metric:
    """A named value of a key: a number or a text, and for a number an optional interval."""

    value: Value
    low: float | None = None
    high: float | None = None
    # the value's field as it was read, when it was read
    text: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Record:
    """One key, one metric and its value."""

    key: str
    metric: str
    value: Metric


def read_records(text: str, origin: str) -> list[Record]:
    """The records of a records text; `origin` names it in an error."""
    records: list[Record] = []
    seen: set[tuple[str, str]] = set()
    for number, line in enumerate(text.split("\n"), start=1):
        line = line.removesuffix("\r")
        if line == "" or line.startswith("#"):
            continue
        try:
            record = _read_line(line)
        except ValueError:
            # a field of a number's form with too many digits
            record = None
        if record is None:
            raise PerfhistoryError(f"{origin}:{number}: unexpected line {line!r}")
        if (record.key, record.metric) in seen:
            raise PerfhistoryError(
                f"{origin}:{number}: {record.metric} of {record.key} is given twice"
            )
        seen.add((record.key, record.metric))
        records.append(record)
    return records


def _read_line(line: str) -> Record | None:
    """The record of a line that is neither empty nor a comment, or None if it breaks a rule."""
    fields = line.split("\t")
    if len(fields) not in (3, 5):
        return None
    key, metric, value_field = fields[:3]
    if key == "" or metric == "" or value_field == "":
        return None
    value = read_field(value_field)
    low: float | None = None
    high: float | None = None
    if len(fields) == 5 and fields[3:] != ["", ""]:
        # an empty field is read as the empty text, so one bound alone is refused here too
        low_value = read_field(fields[3])
        high_value = read_field(fields[4])
        if isinstance(value, str) or isinstance(low_value, str) or isinstance(high_value, str):
            return None
        low, high = low_value, high_value
    return Record(key, metric, Metric(value, low, high, text=value_field))


def write_records(records: Iterable[Record]) -> str:
    """The records text of `records`, every line of five fields."""
    # imported here, since formats imports this module
    from perfhistory.formats import history_value

    lines = []
    for record in records:
        metric = record.value
        value = metric.text if metric.text is not None else history_value(metric.value)
        low = history_value(metric.low)
        high = history_value(metric.high)
        lines.append(f"{record.key}\t{record.metric}\t{value}\t{low}\t{high}\n")
    return "".join(lines)


def universal_newlines(text: str) -> str:
    r"""The text with each `\r\n` made one `\n`, and then each `\r` left made a `\n`.

    Nothing else changes, so U+2028 and the other line ends of `str.splitlines` stay as they are.
    `readers` calls it on a records text, and `page` on the page and a block's text.
    """
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_field(field: str) -> Value:
    """A number when the field is one, else the text.

    A field of a number's form that is too large for a `float` is a text.
    Raises ValueError for a field of a number's form with more than 640 digits.
    """
    if NUMBER.fullmatch(field) is None:
        return field
    if sum(character.isdigit() for character in field) > MAX_DIGITS:
        raise ValueError(f"a number of more than {MAX_DIGITS} digits")
    number = float(field)
    if math.isinf(number):
        return field
    if "." in field or "e" in field or "E" in field:
        return number
    return int(field)
