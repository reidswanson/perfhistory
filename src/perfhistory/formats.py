"""Numbers, durations and sizes as text; a key's slug; a value as the history writes it.

Also numbers scaled for a comparison in floats (`docs/spec.md`, "What a time comes with" and
"Comparing").

`docs/spec.md`, "Formats".
"""

import math
import re
from decimal import Decimal

from perfhistory.records import Metric, Value

# Each unit with its size in the smallest, largest first.
TIME_UNITS: tuple[tuple[str, float], ...] = (("s", 1e9), ("ms", 1e6), ("us", 1e3), ("ns", 1))
SIZE_UNITS: tuple[tuple[str, float], ...] = (("GB", 1e9), ("MB", 1e6), ("KB", 1e3), ("B", 1))

# The formats whose cell is a number, under which a text is an error.
NUMERIC_FORMATS: frozenset[str] = frozenset(
    ["duration", "interval", "bytes", "count", "number", "percent", "ratio", "rate"]
)

NOT_SLUG = re.compile(r"[^a-z0-9]+")
BACKTICKS = re.compile(r"`+")


def _round3(x: float) -> float:
    """`x` rounded to three significant figures, and 0 for 0."""
    if x == 0:
        return 0
    return round(x, 2 - math.floor(math.log10(abs(x))))


def _written_out(text: str) -> str:
    """A number's text with its exponent written out in full (`docs/spec.md`, "Formats")."""
    if "e" in text:
        return format(Decimal(text), "f")
    return text


def _whole(x: float) -> str:
    """`x` rounded to a whole number with thousands' commas; an `int` has no minus zero."""
    return f"{round(x):,}"


def sig3(x: float) -> str:
    """`x` rounded to three significant figures."""
    rounded = _round3(x)
    if rounded == 0:
        return "0"
    if abs(rounded) >= 100:
        # repr is the rounded value's shortest text, where past 2**53 the float's own value has
        # more digits than three
        return f"{int(Decimal(repr(rounded))):,}"
    return _written_out(format(rounded, "g"))


def _in_units(x: float, units: tuple[tuple[str, float], ...], unit: str | None) -> str:
    """`x` in `unit`, or else in the largest of `units` in which it rounds to 1 or more."""
    if unit is None:
        unit, scale = units[-1]
        for name, size in units:
            if abs(_round3(x / size)) >= 1:
                unit, scale = name, size
                break
    else:
        scale = dict(units)[unit]
    shown = "µs" if unit == "us" else unit
    return f"{sig3(x / scale)} {shown}"


def duration(ns: float, unit: str | None = None) -> str:
    """A time of `ns` nanoseconds, in a unit chosen by its size or in `unit`."""
    return _in_units(ns, TIME_UNITS, unit)


def size(n: float, unit: str | None = None) -> str:
    """A size of `n` bytes, in a unit chosen by its size or in `unit`."""
    return _in_units(n, SIZE_UNITS, unit)


def percent(x: float) -> str:
    """A fraction `x` as a percentage."""
    return f"{sig3(100 * x)}%"


def ratio(x: float) -> str:
    """`x` as a ratio, after a multiplication sign."""
    return f"×{sig3(x)}"


def rate(x: float) -> str:
    """`x` as a number for each second."""
    return f"{sig3(x)} /s"


def count(x: float) -> str:
    """`x` rounded to a whole number, with thousands' commas."""
    return _whole(x)


def plain(x: float) -> str:
    """`x` with no digit before the point rounded away."""
    if abs(x) >= 100:
        return count(x)
    return sig3(x)


def slug(key: str) -> str:
    """The name of a key's trend images."""
    return NOT_SLUG.sub("-", key.lower()).strip("-")


def history_value(value: Value | None) -> str:
    """How a value is stored in the history, never with an exponent."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return str(value)
    if value == 0:
        return "0"
    if abs(value) >= 100_000:
        return format(value, ".0f")
    return _written_out(format(value, ".6g"))


def value_field(metric: Metric) -> str:
    """How a metric's value is written to a field, of a records text or of the history.

    Also what a `text` cell shows before its `|` is escaped: the metric's `text` when it has one,
    and otherwise `history_value(metric.value)`.
    """
    return metric.text if metric.text is not None else history_value(metric.value)


def default_format(metric: str, value: Value) -> str:
    """The format of a metric named `metric` of `value` in a column that gives none."""
    if isinstance(value, str):
        return "text"
    if metric.endswith("_ns"):
        return "duration"
    if metric.endswith("_bytes"):
        return "bytes"
    return "number"


def _bound(name: str, value: Value, bound: float, unit: str | None) -> str:
    """One bound of an interval, drawn as `docs/spec.md`, "Formats", says of `interval`."""
    if unit in dict(TIME_UNITS):
        return duration(bound, unit)
    if unit in dict(SIZE_UNITS):
        return size(bound, unit)
    shown = default_format(name, value)
    if shown == "duration":
        return duration(bound)
    if shown == "bytes":
        return size(bound)
    return plain(bound)


def _code_span(text: str) -> str:
    """`text` in a code span, between backticks one longer than its longest run of them."""
    longest = max((len(run) for run in BACKTICKS.findall(text)), default=0)
    if longest == 0:
        return f"`{text}`"
    fence = "`" * (longest + 1)
    return f"{fence} {text} {fence}"


def cell(name: str, metric: Metric, format: str, unit: str | None = None) -> str | None:
    """The metric `name` in every format but trend; None for a text under a numeric one."""
    value = metric.value
    if format in ("text", "code"):
        text = value_field(metric).replace("|", "\\|")
        return text if format == "text" else _code_span(text)
    if format not in NUMERIC_FORMATS:
        raise ValueError(f"cell does not draw the format {format}")
    if isinstance(value, str):
        return None
    if format == "interval":
        if metric.low is None or metric.high is None:
            return ""
        low = _bound(name, value, metric.low, unit)
        high = _bound(name, value, metric.high, unit)
        return f"{low}–{high}"
    if format == "duration":
        return duration(value, unit)
    if format == "bytes":
        return size(value, unit)
    if format == "count":
        return count(value)
    if format == "number":
        return plain(value)
    if format == "percent":
        return percent(value)
    if format == "ratio":
        return ratio(value)
    return rate(value)


def scaled(*numbers: float) -> tuple[float, ...]:
    """The numbers, scaled by the power of two that brings the largest in magnitude to [0.5, 1).

    Each result is a `float`, an `int`'s too, in the order given.
    When every number is 0, each result is 0.0.
    It is given one number at least, each finite and no `int` too large for a `float`; given none,
    or one that is neither, it may fail in any way.

    `docs/spec.md`, "What a time comes with" and "Comparing".
    """
    # The numbers of a comparison in floats are scaled so that neither side of it overflows to
    # inf, and no number within 2.0 ** 1021 of the largest falls below the least normal float; the
    # scaling is exact for the largest, and changes no mark, since a smaller number that it makes
    # inexact is below a rounding of the largest. When every number is 0, `frexp` gives the
    # exponent 0.
    exponent = math.frexp(max(abs(n) for n in numbers))[1]
    return tuple(math.ldexp(n, -exponent) for n in numbers)
