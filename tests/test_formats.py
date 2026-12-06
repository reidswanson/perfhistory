"""Tests of `formats`, from `docs/spec.md`, "Formats", "Records", "The history", "What a time comes
with" and "Comparing".
"""

import math
from fractions import Fraction
from types import FunctionType

import pytest
from hypothesis import event, given, settings
from hypothesis import strategies as st

from perfhistory.formats import (
    cell,
    count,
    default_format,
    duration,
    history_value,
    percent,
    plain,
    rate,
    ratio,
    scaled,
    sig3,
    size,
    slug,
    value_field,
)
from perfhistory.records import Metric, read_field

EXAMPLES: list[tuple[FunctionType, tuple[object, ...], str]] = [
    # docs/spec.md, "Formats", the first table
    (sig3, (336.36,), "336"),
    (sig3, (1354,), "1,350"),
    (sig3, (24.94,), "24.9"),
    (sig3, (0.5,), "0.5"),
    (sig3, (0,), "0"),
    (sig3, (-1354,), "-1,350"),
    (sig3, (0.00001234,), "0.0000123"),
    (duration, (25100000,), "25.1 ms"),
    (duration, (999.6,), "1 µs"),
    (duration, (0,), "0 ns"),
    (duration, (35800, "ms"), "0.0358 ms"),
    (size, (455000,), "455 KB"),
    (size, (999999,), "1 MB"),
    (size, (500000, "MB"), "0.5 MB"),
    (percent, (0.97,), "97%"),
    (percent, (0.0306,), "3.06%"),
    (ratio, (680.4,), "×680"),
    (ratio, (18.42,), "×18.4"),
    (rate, (1234.5,), "1,230 /s"),
    (count, (2049880,), "2,049,880"),
    (count, (2.5,), "2"),
    (plain, (2049880.5,), "2,049,880"),
    (slug, ("pair_estimate/top1000/2of12",), "pair-estimate-top1000-2of12"),
    (count, (-0.4,), "0"),
    (history_value, (-0.0,), "0"),
    # docs/spec.md, "Formats": rounding, signs, slugs, the history's form of a value, and units
    (sig3, (999.6,), "1,000"),
    (sig3, (0.012345,), "0.0123"),
    (duration, (999.4,), "999 ns"),
    (duration, (1e9,), "1 s"),
    (duration, (-1354,), "-1.35 µs"),
    (size, (0,), "0 B"),
    (count, (0.4,), "0"),
    (plain, (16,), "16"),
    (plain, (2.5,), "2.5"),
    (plain, (99.5,), "99.5"),
    (plain, (1234.5,), "1,234"),
    (plain, (-2049880.5,), "-2,049,880"),
    (slug, ("Query, T4",), "query-t4"),
    (history_value, (336.0,), "336"),
    (history_value, (2049880.0,), "2049880"),
    (history_value, (0.000123456789,), "0.000123457"),
    (history_value, (0.00005,), "0.00005"),
    (history_value, (1e-07,), "0.0000001"),
    (history_value, (16,), "16"),
    (history_value, ("small.txt",), "small.txt"),
    (history_value, (None,), ""),
    (duration, (1354, "us"), "1.35 µs"),
    # the `.0f` branch of history_value, where `.6g` written out would differ
    (history_value, (2049887.0,), "2049887"),
    (history_value, (-1234567.0,), "-1234567"),
    # every unit, chosen by size and given
    (size, (2.5e9,), "2.5 GB"),
    (size, (999.6,), "1 KB"),
    (duration, (1.5e9, "s"), "1.5 s"),
    (duration, (1354, "ns"), "1,350 ns"),
    (size, (2.5e9, "GB"), "2.5 GB"),
    (size, (1354, "KB"), "1.35 KB"),
    (size, (1354, "B"), "1,350 B"),
    # a slug's ends, and a letter outside a to z
    (slug, ("/Query/T4/",), "query-t4"),
    (slug, ("café/T4",), "caf-t4"),
    (slug, ("--",), ""),
    # sig3 of a large number, which plain's row of docs/spec.md, "Formats", gives
    (sig3, (2049880,), "2,050,000"),
    # past 2**53, the rounded value as repr writes it, and not the float's binary digits
    (sig3, (1.23e22,), "12,300,000,000,000,000,000,000"),
    (sig3, (-1.23e22,), "-12,300,000,000,000,000,000,000"),
    # past the largest unit
    (duration, (3.6e12,), "3,600 s"),
    (size, (5e12,), "5,000 GB"),
]


@pytest.mark.parametrize(
    ("function", "arguments", "expected"),
    EXAMPLES,
    # in ASCII with no backslash, since pytest escapes any other letter with one, and then
    # cannot select the test by its id, which mutmut does
    ids=[
        f"{f.__name__}{args!r}".encode("ascii", "xmlcharrefreplace").decode()
        for f, args, _ in EXAMPLES
    ],
)
def test_examples(function: FunctionType, arguments: tuple[object, ...], expected: str) -> None:
    assert function(*arguments) == expected


NUMERIC_FORMATS = ["duration", "interval", "bytes", "count", "number", "percent", "ratio", "rate"]

CELLS: list[tuple[str, str, Metric, str, str | None, str | None]] = [
    # each format of docs/spec.md, "Formats", with an interval and without
    ("duration", "time_ns", Metric(1354.0, 1340.0, 1370.0), "duration", None, "1.35 µs"),
    ("duration, no interval", "time_ns", Metric(1354.0), "duration", None, "1.35 µs"),
    ("interval", "time_ns", Metric(1354.0, 1340.0, 1370.0), "interval", None, "1.34 µs–1.37 µs"),
    ("interval, no interval", "time_ns", Metric(1354.0), "interval", None, ""),
    ("bytes", "time_ns", Metric(1354.0, 1340.0, 1370.0), "bytes", None, "1.35 KB"),
    ("bytes, no interval", "time_ns", Metric(1354.0), "bytes", None, "1.35 KB"),
    ("count", "time_ns", Metric(1354.0, 1340.0, 1370.0), "count", None, "1,354"),
    ("count, no interval", "time_ns", Metric(1354.0), "count", None, "1,354"),
    ("number", "time_ns", Metric(1354.0, 1340.0, 1370.0), "number", None, "1,354"),
    ("number, no interval", "time_ns", Metric(1354.0), "number", None, "1,354"),
    ("percent", "time_ns", Metric(1354.0, 1340.0, 1370.0), "percent", None, "135,000%"),
    ("percent, no interval", "time_ns", Metric(1354.0), "percent", None, "135,000%"),
    ("ratio", "time_ns", Metric(1354.0, 1340.0, 1370.0), "ratio", None, "×1,350"),
    ("ratio, no interval", "time_ns", Metric(1354.0), "ratio", None, "×1,350"),
    ("rate", "time_ns", Metric(1354.0, 1340.0, 1370.0), "rate", None, "1,350 /s"),
    ("rate, no interval", "time_ns", Metric(1354.0), "rate", None, "1,350 /s"),
    ("text", "time_ns", Metric(1354.0, 1340.0, 1370.0), "text", None, "1354"),
    ("text, no interval", "time_ns", Metric(1354.0), "text", None, "1354"),
    ("code", "time_ns", Metric(1354.0, 1340.0, 1370.0), "code", None, "`1354`"),
    ("code, no interval", "time_ns", Metric(1354.0), "code", None, "`1354`"),
    # `interval`, by the metric's name, and by a unit
    ("interval of _ns", "time_ns", Metric(336.0, 330.0, 343.0), "interval", None, "330 ns–343 ns"),
    (
        "interval of _bytes",
        "peak_bytes",
        Metric(455000.0, 450000.0, 460000.0),
        "interval",
        None,
        "450 KB–460 KB",
    ),
    ("interval of a number", "words", Metric(1000, 990, 1010), "interval", None, "990–1,010"),
    (
        "interval in ms",
        "time_ns",
        Metric(25100000.0, 24940000.0, 25300000.0),
        "interval",
        "ms",
        "24.9 ms–25.3 ms",
    ),
    # a unit draws each bound in it, whatever the bound's size
    (
        "interval in a unit its size would not choose",
        "time_ns",
        Metric(1354.0, 1340.0, 1370.0),
        "interval",
        "ms",
        "0.00134 ms–0.00137 ms",
    ),
    # a unit draws each bound in it, whatever the metric's name
    ("interval in us", "x", Metric(1354.0, 1340.0, 1370.0), "interval", "us", "1.34 µs–1.37 µs"),
    (
        "interval in MB",
        "x",
        Metric(455000.0, 450000.0, 460000.0),
        "interval",
        "MB",
        "0.45 MB–0.46 MB",
    ),
    # a unit wins over the metric's name
    (
        "interval of _bytes in us",
        "peak_bytes",
        Metric(455000.0, 450000.0, 460000.0),
        "interval",
        "us",
        "450 µs–460 µs",
    ),
    # count and number, which give the same text for 1354, told apart
    ("number of a fraction", "x", Metric(2.5), "number", None, "2.5"),
    ("count of a fraction", "x", Metric(2.5), "count", None, "2"),
    # duration and bytes with a unit
    ("duration in ms", "time_ns", Metric(35800), "duration", "ms", "0.0358 ms"),
    ("bytes in MB", "peak_bytes", Metric(500000), "bytes", "MB", "0.5 MB"),
    # a text under each numeric format
    *[(f"text under {f}", "file", Metric("small.txt"), f, None, None) for f in NUMERIC_FORMATS],
    # `text` and `code`: the value's field, its `|` escaped
    ("text with a bar", "file", Metric("a|b"), "text", None, "a\\|b"),
    ("text that is kept", "n", Metric(7, text="007"), "text", None, "007"),
    ("text of a number with none", "n", Metric(336.0), "text", None, "336"),
    ("code with a bar", "file", Metric("a|b"), "code", None, "`a\\|b`"),
    ("code that is kept", "n", Metric(7, text="007"), "code", None, "`007`"),
    ("a kept text under number", "n", Metric(7, text="007"), "number", None, "7"),
    ("code with a backtick", "file", Metric("a`b"), "code", None, "`` a`b ``"),
    ("code with two backticks", "file", Metric("a``b"), "code", None, "``` a``b ```"),
]


@pytest.mark.parametrize(
    ("name", "metric", "format", "unit", "expected"),
    [case[1:] for case in CELLS],
    ids=[case[0] for case in CELLS],
)
def test_cell(
    name: str, metric: Metric, format: str, unit: str | None, expected: str | None
) -> None:
    assert cell(name, metric, format, unit) == expected


def test_nothing_is_written_as_minus_zero() -> None:
    assert count(-0.4) == "0"
    assert history_value(-0.0) == "0"
    assert sig3(-0.0) == "0"
    assert duration(-0.0) == "0 ns"
    assert size(-0.0) == "0 B"
    assert percent(-0.0) == "0%"
    assert ratio(-0.0) == "×0"
    assert rate(-0.0) == "0 /s"
    assert plain(-0.0) == "0"


# Slack for the float arithmetic of the bounds below, not for the formats.
EPSILON = 1e-9


@settings(max_examples=2000)
@given(sign=st.sampled_from([-1, 1]), e=st.floats(-30, 30))
def test_what_is_written_is_read_as_a_number(sign: int, e: float) -> None:
    x = sign * 10**e

    stored = read_field(history_value(x))
    assert not isinstance(stored, str)
    # `.0f` from 100,000 in size, and `.6g` below it (docs/spec.md, "Formats")
    if abs(x) >= 100_000:
        assert abs(stored - x) <= 0.5
    else:
        assert abs(stored - x) <= 5e-6 * abs(x) * (1 + EPSILON)

    shown = read_field(sig3(x).replace(",", ""))
    assert not isinstance(shown, str)
    # three significant figures
    assert abs(shown - x) <= 5e-3 * abs(x) * (1 + EPSILON)


def test_the_micro_sign() -> None:
    assert duration(1354).split(" ")[1] == "µs"


@pytest.mark.parametrize(
    ("metric", "value", "expected"),
    [
        ("x_ns", 1.0, "duration"),
        ("x_bytes", 1.0, "bytes"),
        ("x", "a", "text"),
        ("x_ns", "a", "text"),
        ("x_bytes", "a", "text"),
        ("x", 1, "number"),
        ("elements", 16, "number"),
        ("ns", 1.0, "number"),
        ("bytes", 1.0, "number"),
        ("x_nsx", 1.0, "number"),
    ],
)
def test_default_format(metric: str, value: int | float | str, expected: str) -> None:
    assert default_format(metric, value) == expected


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        # docs/spec.md, "Records": a value read is written back as it was read
        (Metric(7, text="007"), "007"),
        # docs/spec.md, "The history": a value with no text is written as `history_value` writes it
        (Metric(336.0), "336"),
        (Metric(0.00005), "0.00005"),
        # a text, with no `\` before its `|`, which only a cell escapes
        (Metric("a|b"), "a|b"),
    ],
    ids=["kept-text", "float-336", "small-float", "text-with-a-bar"],
)
def test_value_field(metric: Metric, expected: str) -> None:
    assert value_field(metric) == expected


# Each case: the numbers, and what `scaled` gives of them, by the power of two that brings the
# largest in magnitude to [0.5, 1) (docs/spec.md, "What a time comes with" and "Comparing").
LEAST_SUBNORMAL = 2.0**-1074
SCALED = [
    pytest.param((1.0, 3.0), (0.25, 0.75), id="two"),
    pytest.param((3.0, 1.0), (0.75, 0.25), id="the-order-given-kept"),
    pytest.param((-8.0, 2.0), (-0.5, 0.125), id="the-largest-by-magnitude-a-sign-kept"),
    pytest.param((1.0,), (0.5,), id="one-brought-below-one"),
    pytest.param((0.5,), (0.5,), id="already-in-range"),
    pytest.param((0.0, 4.0, -1.0), (0.0, 0.5, -0.125), id="a-zero-among-others"),
    pytest.param((0.0, 0.0), (0.0, 0.0), id="every-number-zero"),
    pytest.param((3,), (0.75,), id="an-int"),
    pytest.param((0, 0), (0.0, 0.0), id="every-number-the-int-zero"),
    pytest.param((0, 4.0), (0.0, 0.5), id="the-int-zero-among-others"),
    pytest.param(
        (10**17, 2 * 10**17), (10**17 / 2**58, 2 * 10**17 / 2**58), id="ints-beyond-2-to-the-53"
    ),
    pytest.param(
        (1e308, 1.5e308),
        (1e308 / 2.0**1023 / 2, 1.5e308 / 2.0**1023 / 2),
        id="near-the-largest-float",
    ),
    pytest.param(
        (10 * LEAST_SUBNORMAL, 11 * LEAST_SUBNORMAL), (0.625, 0.6875), id="a-subnormal-largest"
    ),
    # just below a power of two, where `math.log2` rounds up to the whole power, and an exponent
    # found by it would bring the largest below 0.5
    pytest.param(
        (math.nextafter(2.0**100, 0),), (1 - 2.0**-53,), id="a-float-just-below-a-power-of-two"
    ),
    pytest.param((2**53 - 1,), ((2**53 - 1) / 2**53,), id="an-int-just-below-a-power-of-two"),
    # exact, so that its expected value depends on no rounding
    pytest.param((1.0, 2.0**-1030), (0.5, 2.0**-1031), id="a-subnormal-result-kept"),
]


@pytest.mark.parametrize(("numbers", "expected"), SCALED)
def test_scaled(numbers: tuple[float, ...], expected: tuple[float, ...]) -> None:
    result = scaled(*numbers)
    assert result == expected
    assert all(type(r) is float for r in result)


def is_power_of_two(p: Fraction) -> bool:
    """Whether `p`, above 0, is 2 to some whole power, positive, negative or 0."""
    n, d = p.numerator, p.denominator
    return p > 0 and (n & (n - 1)) == 0 and (d & (d - 1)) == 0 and (n == 1 or d == 1)


LEAST_NORMAL = Fraction(2.0**-1022)


# Finite floats, subnormals allowed, with 0 and numbers no larger in magnitude than the least
# normal float drawn often enough that a list of all 0, and one whose largest is subnormal, are
# reached; ints that a float holds exactly, whose results are floats too; and the float just below
# each power of two, where an exponent found by `math.log2` is one too large.
SCALED_NUMBERS = st.one_of(
    st.floats(allow_nan=False, allow_infinity=False),
    st.floats(min_value=-(2.0**-1022), max_value=2.0**-1022),
    st.just(0.0),
    st.integers(-(2**53), 2**53),
    st.integers(-1073, 1023).map(lambda k: math.nextafter(2.0**k, 0)),
)


@given(st.lists(SCALED_NUMBERS, min_size=1, max_size=4))
def test_scaled_any_numbers(numbers: list[float | int]) -> None:
    result = scaled(*numbers)
    assert len(result) == len(numbers)
    assert all(type(r) is float for r in result)
    if any(type(n) is int for n in numbers):
        event("an int")
    if all(n == 0 for n in numbers):
        event("every number 0")
        assert all(r == 0.0 for r in result)
        return
    # the first of the numbers largest in magnitude, and its result
    i = max(range(len(numbers)), key=lambda j: abs(numbers[j]))
    m, r = numbers[i], result[i]
    if abs(Fraction(m)) < LEAST_NORMAL:
        event("a subnormal largest")
    assert 0.5 <= abs(r) < 1
    p = Fraction(r) / Fraction(m)
    assert is_power_of_two(p)
    for n, s in zip(numbers, result, strict=True):
        exact = Fraction(n) * p
        if exact == 0 or abs(exact) >= LEAST_NORMAL:
            assert Fraction(s) == exact
        else:
            # rounded, which the rule asks nothing of
            event("a number scaled to below the least normal float")
