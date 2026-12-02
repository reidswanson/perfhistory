"""Tests of `records`, from `docs/spec.md`, "Records", and the plan's cases of `records`."""

import pytest

from perfhistory.errors import PerfhistoryError
from perfhistory.records import (
    Metric,
    Record,
    read_field,
    read_records,
    universal_newlines,
    write_records,
)

ORIGIN = "target/memory.tsv"

# Each record as (key, metric, value, the value's type, low, high, text).
Seen = tuple[str, str, int | float | str, type, float | None, float | None, str | None]

TOO_LARGE_INT = "1" + "0" * 400

# docs/spec.md, "Records": more than 640 digits is neither a number nor a text
DIGITS_640 = "0" * 639 + "1"
DIGITS_641 = "0" * 640 + "1"

RESULTS: list[tuple[str, str, list[Seen]]] = [
    ("an int", "a\tm\t1", [("a", "m", 1, int, None, None, "1")]),
    ("an interval", "a\tm\t1.50\t1\t2", [("a", "m", 1.5, float, 1, 2, "1.50")]),
    ("leading zeros", "a\tm\t007", [("a", "m", 7, int, None, None, "007")]),
    ("a negative int", "a\tm\t-3", [("a", "m", -3, int, None, None, "-3")]),
    ("an exponent", "a\tm\t1e3", [("a", "m", 1000.0, float, None, None, "1e3")]),
    ("a negative exponent", "a\tm\t2.5E-05", [("a", "m", 0.000025, float, None, None, "2.5E-05")]),
    ("an exponent with a plus", "a\tm\t1E+3", [("a", "m", 1000.0, float, None, None, "1E+3")]),
    ("an exponent with no digits", "a\tm\t1e", [("a", "m", "1e", str, None, None, "1e")]),
    # texts that Python's int or float would take as numbers, and the pattern does not
    ("a plus sign", "a\tm\t+1", [("a", "m", "+1", str, None, None, "+1")]),
    ("no digit before the point", "a\tm\t.5", [("a", "m", ".5", str, None, None, ".5")]),
    ("no digit after the point", "a\tm\t1.", [("a", "m", "1.", str, None, None, "1.")]),
    ("nan", "a\tm\tnan", [("a", "m", "nan", str, None, None, "nan")]),
    ("inf", "a\tm\tinf", [("a", "m", "inf", str, None, None, "inf")]),
    ("an underscore", "a\tm\t1_000", [("a", "m", "1_000", str, None, None, "1_000")]),
    ("a space", "a\tm\t 1", [("a", "m", " 1", str, None, None, " 1")]),
    ("an Arabic-Indic digit", "a\tm\t١", [("a", "m", "١", str, None, None, "١")]),
    ("a text", "a\tm\tsmall.txt", [("a", "m", "small.txt", str, None, None, "small.txt")]),
    ("an empty interval", "a\tm\t1\t\t", [("a", "m", 1, int, None, None, "1")]),
    ("an empty interval, CRLF", "a\tm\t1\t\t\r\n", [("a", "m", 1, int, None, None, "1")]),
    ("a last line ending in CR", "a\tm\t1\r", [("a", "m", 1, int, None, None, "1")]),
    ("passed over", "\n# note\na\tm\t1", [("a", "m", 1, int, None, None, "1")]),
    (
        "two records",
        "a\tm\t1\nb\tm\tx\n",
        [("a", "m", 1, int, None, None, "1"), ("b", "m", "x", str, None, None, "x")],
    ),
    (
        "two metrics of one key",
        "a\tm\t1\na\tn\t2",
        [("a", "m", 1, int, None, None, "1"), ("a", "n", 2, int, None, None, "2")],
    ),
    ("a text with an empty interval", "a\tm\tx\t\t", [("a", "m", "x", str, None, None, "x")]),
    ("the empty text", "", []),
    # characters that str.splitlines breaks at, and the page does not
    ("a form feed", "a\tm\tx\x0cy", [("a", "m", "x\x0cy", str, None, None, "x\x0cy")]),
    (
        "a line separator",
        "a\tm\tx y",
        [("a", "m", "x y", str, None, None, "x y")],
    ),
    ("an underflow", "a\tm\t1e-999", [("a", "m", 0.0, float, None, None, "1e-999")]),
    # a field of a number's form that is too large for a float is a text
    ("a value too large", "a\tm\t1e999", [("a", "m", "1e999", str, None, None, "1e999")]),
    (
        "a negative value too large",
        "a\tm\t-1e999",
        [("a", "m", "-1e999", str, None, None, "-1e999")],
    ),
    ("a hash too large", "a\tm\t12e4567", [("a", "m", "12e4567", str, None, None, "12e4567")]),
    (
        "an int too large for a float",
        f"a\tm\t{TOO_LARGE_INT}",
        [("a", "m", TOO_LARGE_INT, str, None, None, TOO_LARGE_INT)],
    ),
    ("640 digits", f"a\tm\t{DIGITS_640}", [("a", "m", 1, int, None, None, DIGITS_640)]),
]


ERRORS: list[tuple[str, str, str]] = [
    ("two fields", "a\tm", f"{ORIGIN}:1: unexpected line 'a\\tm'"),
    ("two fields, CRLF", "a\tm\r\n", f"{ORIGIN}:1: unexpected line 'a\\tm'"),
    ("line 3", "\n# note\na\tm", f"{ORIGIN}:3: unexpected line 'a\\tm'"),
    ("four fields", "a\tm\t1\t2", f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t2'"),
    ("no key", "\tm\t1", f"{ORIGIN}:1: unexpected line '\\tm\\t1'"),
    ("no metric", "a\t\t1", f"{ORIGIN}:1: unexpected line 'a\\t\\t1'"),
    ("no value", "a\tm\t", f"{ORIGIN}:1: unexpected line 'a\\tm\\t'"),
    ("a high alone", "a\tm\t1\t\t2", f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t\\t2'"),
    ("a low alone", "a\tm\t1\t1\t", f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t1\\t'"),
    ("a low that is text", "a\tm\t1\tx\t2", f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\tx\\t2'"),
    (
        "an interval of a text",
        "a\tm\ttext\t1\t2",
        f"{ORIGIN}:1: unexpected line 'a\\tm\\ttext\\t1\\t2'",
    ),
    (
        "an interval of a value too large",
        "a\tm\t1e999\t1\t2",
        f"{ORIGIN}:1: unexpected line 'a\\tm\\t1e999\\t1\\t2'",
    ),
    (
        "a low too large",
        "a\tm\t1\t1e999\t2",
        f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t1e999\\t2'",
    ),
    (
        "a high too large",
        "a\tm\t1\t1\t1e999",
        f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t1\\t1e999'",
    ),
    (
        "a value of 641 digits",
        f"a\tm\t{DIGITS_641}",
        f"{ORIGIN}:1: unexpected line " + repr("a\tm\t" + DIGITS_641),
    ),
    (
        "a 1 and 640 zeros",
        "a\tm\t1" + "0" * 640,
        f"{ORIGIN}:1: unexpected line " + repr("a\tm\t1" + "0" * 640),
    ),
    (
        "an exponent of 640 digits",
        "a\tm\t1e" + "0" * 639 + "5",
        f"{ORIGIN}:1: unexpected line " + repr("a\tm\t1e" + "0" * 639 + "5"),
    ),
    (
        "a low of 641 digits",
        f"a\tm\t1\t{DIGITS_641}\t2",
        f"{ORIGIN}:1: unexpected line " + repr("a\tm\t1\t" + DIGITS_641 + "\t2"),
    ),
    ("given twice", "a\tm\t1\na\tm\t1", f"{ORIGIN}:2: m of a is given twice"),
    ("one field", "a", f"{ORIGIN}:1: unexpected line 'a'"),
    ("six fields", "a\tm\t1\t1\t2\tx", f"{ORIGIN}:1: unexpected line 'a\\tm\\t1\\t1\\t2\\tx'"),
    ("a line of spaces", "   ", f"{ORIGIN}:1: unexpected line '   '"),
    ("after an empty line ending in CR", "\r\na\tm", f"{ORIGIN}:2: unexpected line 'a\\tm'"),
]


CASES = [*RESULTS, *ERRORS]


@pytest.mark.parametrize(
    ("text", "expected"), [case[1:] for case in CASES], ids=[case[0] for case in CASES]
)
def test_read(text: str, expected: list[Seen] | str) -> None:
    if isinstance(expected, str):
        with pytest.raises(PerfhistoryError) as error:
            read_records(text, ORIGIN)
        assert str(error.value) == expected
    else:
        seen = [
            (
                r.key,
                r.metric,
                r.value.value,
                type(r.value.value),
                r.value.low,
                r.value.high,
                r.value.text,
            )
            for r in read_records(text, ORIGIN)
        ]
        assert seen == expected


def test_write_then_read() -> None:
    records = [
        Record("query/t4/small", "elements", Metric(16)),
        Record("query/t4/small", "time_ns", Metric(336.36, 330.5, 343.25)),
        Record("query/t4/small", "share", Metric(0.0306)),
        Record("inputs/small", "file", Metric("small.txt")),
        Record("inputs/small", "words", Metric(1000.0)),
    ]
    text = write_records(records)
    assert text == (
        "query/t4/small\telements\t16\t\t\n"
        "query/t4/small\ttime_ns\t336.36\t330.5\t343.25\n"
        "query/t4/small\tshare\t0.0306\t\t\n"
        "inputs/small\tfile\tsmall.txt\t\t\n"
        "inputs/small\twords\t1000\t\t\n"
    )
    assert all(len(line.split("\t")) == 5 for line in text.removesuffix("\n").split("\n"))
    read = read_records(text, ORIGIN)
    assert read == records
    # a float that is a whole number comes back an int, which Python holds equal to it
    assert type(read[-1].value.value) is int
    # a record that was read is written with its value's field as it was
    assert write_records(read_records("a\tm\t1.50", ORIGIN)) == "a\tm\t1.50\t\t\n"


# Each field, and what read_field gives: a value of its type.
FIELDS: list[tuple[str, str, int | float | str, type]] = [
    # too large for a float, and so a text
    ("too large", "1e999", "1e999", str),
    ("too large, negative", "-1e999", "-1e999", str),
    ("just too large", "1.8e308", "1.8e308", str),
    ("a hash too large", "12e4567", "12e4567", str),
    ("an int too large for a float", TOO_LARGE_INT, TOO_LARGE_INT, str),
    # the largest sizes that are numbers
    ("an int of 309 digits", "1" + "0" * 308, 10**308, int),
    ("a float near the limit", "1.7e308", 1.7e308, float),
    ("an underflow", "1e-999", 0.0, float),
    ("leading zeros", "007", 7, int),
    ("a text", "x", "x", str),
    # more than 640 digits raises, whatever float makes of the field
    ("640 digits", DIGITS_640, 1, int),
    ("641 digits", DIGITS_641, "", ValueError),
    ("641 digits, negative", "-" + DIGITS_641, "", ValueError),
    ("a 1 and 640 zeros", "1" + "0" * 640, "", ValueError),
    ("641 digits with a point", "1." + "0" * 640, "", ValueError),
]


@pytest.mark.parametrize(
    ("field", "expected", "kind"), [case[1:] for case in FIELDS], ids=[case[0] for case in FIELDS]
)
def test_read_field(field: str, expected: int | float | str, kind: type) -> None:
    if kind is ValueError:
        with pytest.raises(ValueError):
            read_field(field)
        return
    value = read_field(field)
    assert value == expected
    assert type(value) is kind


# Each text, and what universal_newlines gives of it (docs/spec.md, "The command": a records text
# is read with universal newlines).
NEWLINES: list[tuple[str, str, str]] = [
    ("each line end", "a\r\nb\rc\n", "a\nb\nc\n"),
    ("the empty text", "", ""),
    ("a lone CR", "\r", "\n"),
    ("a CR before a CRLF", "\r\r\n", "\n\n"),
    ("an LF before a CR", "a\n\rb", "a\n\nb"),
    # a line end of str.splitlines that is not one here
    ("a line separator", "a b", "a b"),
]


@pytest.mark.parametrize(
    ("text", "expected"), [case[1:] for case in NEWLINES], ids=[case[0] for case in NEWLINES]
)
def test_universal_newlines(text: str, expected: str) -> None:
    assert universal_newlines(text) == expected
