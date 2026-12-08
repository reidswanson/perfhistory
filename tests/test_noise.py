"""Tests of `noise`, from `docs/spec.md`, "Measuring the noise"."""

import threading
import tomllib
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from perfhistory.formats import scaled
from perfhistory.noise import LIMIT, RowNoise, TableNoise, difference, noise_text

# docs/spec.md, "Measuring the noise": each case's two values and their difference, each case run
# in both orders.
DIFFERENCES: list[tuple[int | float, int | float, int | None]] = [
    # the same number, an `int` and a `float` among them, and 0
    (100, 100, 0),
    (100, 100.0, 0),
    (0, 0.0, 0),
    (100, 101, 1),
    # a change below one percent is one, not 0
    (100, 100.0001, 1),
    (100, 103, 3),
    # a change just above a whole percent is the next one up
    (100, 103.0001, 4),
    # by the smaller value, not by the first: 5% of 1000, where 50 is below 5% of 1050
    (1000, 1050, 5),
    (1000, 1051, 6),
    # 36 is 12% of 300 and under 11% of 336
    (336, 300, 12),
    # 100 is 100% of the smaller, and 50% of the larger
    (200, 100, 100),
    # by the values' magnitudes, not their signs
    (-100, -103, 3),
    (-1, 1, 200),
    (7, 7.21, 3),
    # 10.3 - 10 is above 0.3 in `float`s, so 3 does not hold, as for 57 and 58.881 at 3.3
    (10, 10.3, 4),
    (57, 58.881, 4),
    # the quotient `abs(y - x) * 100 / low` is exactly 275.0 once scaled, but the test does not hold
    # at 275, so a division rounded up gives 275
    (3, 0.8, 276),
    (12, 3.2, 276),
    # two `int`s that differ, and are one `float` once scaled
    (2**53, 2**53 + 1, 1),
    # a change from 0 has no percent
    (0, 5, None),
    # a change larger than `LIMIT` percent
    (1, 1e300, None),
    (1e-300, 1e300, None),
    # unscaled, the change times 100 overflows to inf, and so does `n` times the smaller from 18
    (1e307, 1.7e308, 1600),
]


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [case for x, y, d in DIFFERENCES for case in ((x, y, d), (y, x, d))],
    ids=[f"{a!r} {b!r}" for x, y, _ in DIFFERENCES for a, b in ((x, y), (y, x))],
)
def test_difference(x: int | float, y: int | float, expected: int | None) -> None:
    got = difference(x, y)
    assert got == expected
    assert type(got) is type(expected)


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        # 90071992547409 * 100 is 9007199254740900, the last such product below `2 ** 53`
        (1, 90071992547410, 9007199254740900),
        # 90071992547410 * 100 is above `2 ** 53`, so no `n` holds
        (1, 90071992547411, None),
        # the change times 100 is exactly `LIMIT` times the smaller, once scaled, so `LIMIT` itself
        (100, 2**53 + 100, LIMIT),
        # and just above it, so no `n` holds
        (100, 2**53 + 102, None),
    ],
)
def test_difference_near_the_limit(x: int, y: int, expected: int | None) -> None:
    got = difference(x, y)
    assert got == expected
    assert type(got) is type(expected)


def test_difference_far_from_one() -> None:
    # An answer that no pass over every whole number up to it reaches in a test's time: the call
    # runs in a thread joined with a timeout, so that such a pass fails here and does not hang the
    # run.
    outcome: list[int | None] = []
    failure: list[BaseException] = []

    def call() -> None:
        try:
            outcome.append(difference(1, 10**13 + 1))
        except BaseException as error:  # noqa: BLE001 - raised again below, in the test's thread
            failure.append(error)

    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive(), "difference(1, 10 ** 13 + 1) did not finish in 10 seconds"
    if failure:
        raise failure[0]
    (got,) = outcome
    assert got == 10**15
    assert type(got) is int


def reference_difference(x: int | float, y: int | float) -> int:
    """The difference by its definition, `n` counted up from 1; for values of at most 400%."""
    if x == y:
        return 0
    a, b = scaled(x, y)
    low = min(abs(a), abs(b))
    n = 1
    while not abs(b - a) * 100 <= float(n) * low:
        n += 1
    return n


@settings(max_examples=1000, deadline=None)
@given(st.integers(1, 1_000_000), st.floats(0.2, 5))
def test_difference_is_the_least_whole_percent(x: int, factor: float) -> None:
    y = x * factor
    assert difference(x, y) == reference_difference(x, y)
    assert difference(x, y) == difference(y, x)


# A decimal of two places, and the value `k` percent above it, in either order: the change is then
# a whole percent of the smaller, and in `float`s the test falls on either side of it, where a
# division rounded up and the definition part.
DECIMAL_PAIRS = st.tuples(st.integers(1, 100_000), st.integers(1, 400), st.booleans()).map(
    lambda t: (
        (float(Decimal(t[0]) / 100), float(Decimal(t[0]) * (100 + t[1]) / 10_000))
        if t[2]
        else (float(Decimal(t[0]) * (100 + t[1]) / 10_000), float(Decimal(t[0]) / 100))
    )
)


@settings(max_examples=1000, deadline=None)
@given(DECIMAL_PAIRS)
def test_difference_is_the_least_whole_percent_of_decimals(pair: tuple[float, float]) -> None:
    x, y = pair
    assert difference(x, y) == reference_difference(x, y)
    assert difference(x, y) == difference(y, x)


def one_table(name: str) -> str:
    """The text of a measured table `t` whose one metric is `name`, of a noise of 1, with a row `r`
    whose one metric is `name`, of a noise of 2."""
    return noise_text([TableNoise("t", ((name, 1),), (RowNoise("r", ((name, 2),)),), True)])


def test_noise_text() -> None:
    tables = [
        TableNoise(
            "fast",
            (("time_ns", 2), ("l1_misses", 1)),
            (
                RowNoise("q/{}", (("time_ns", 4), ("l1_misses", 3))),
                RowNoise("a", (("time_ns", 9),)),
            ),
            True,
        ),
        TableNoise("slow", (("time_ns", 5),), (), True),
        TableNoise("sizes", (), (), True),
        TableNoise("counts", (), (), False),
    ]
    assert noise_text(tables) == (
        "[[table]] fast\n"
        "noise = { time_ns = 2, l1_misses = 1 }\n"
        "row q/{}: noise = { time_ns = 4, l1_misses = 3 }\n"
        "row a: noise = { time_ns = 9 }\n"
        "\n"
        "[[table]] slow\n"
        "noise = { time_ns = 5 }\n"
        "\n"
        "[[table]] sizes\n"
        "no noise\n"
        "\n"
        "[[table]] counts\n"
        "not measured\n"
        "\n"
    )


def test_no_table_is_the_empty_text() -> None:
    assert noise_text([]) == ""


# docs/spec.md, "Measuring the noise": each name, as it is written, and the test's id, which is
# ASCII with no backslash (docs/dev/testing.md, "Mutation testing").
NAMES = [
    ("time_ns", "time_ns", "time_ns"),
    ("l1-misses", "l1-misses", "l1-misses"),
    # a bare key may start with a digit, `_` or `-`
    ("99th", "99th", "99th"),
    ("_", "_", "underscore"),
    ("-x", "-x", "leading-hyphen"),
    ("a b", '"a b"', "space"),
    # a dotted key would be a table in TOML
    ("a.b", '"a.b"', "dot"),
    ('q"x', '"q\\"x"', "quote"),
    # a letter, but not an ASCII one, and not escaped
    ("é", '"é"', "e-acute"),
    # digits, but not ASCII ones, which `\d` and `str.isdigit` take
    ("p٩٩", '"p٩٩"', "arabic-indic-digits"),
    ("", '""', "empty"),
    ("x\x01y", '"x\\u0001y"', "control-U+0001"),
    # which `json.dumps` writes as it is, and a TOML basic string can't hold
    ("x\x7fy", '"x\\u007fy"', "delete-U+007F"),
    # where `$` would match before the final newline
    ("a\n", '"a\\n"', "final-newline"),
]


@pytest.mark.parametrize(
    ("name", "written"), [(name, written) for name, written, _ in NAMES], ids=[i for *_, i in NAMES]
)
def test_a_name_is_written_as_a_toml_key(name: str, written: str) -> None:
    assert one_table(name) == (
        f"[[table]] t\nnoise = {{ {written} = 1 }}\nrow r: noise = {{ {written} = 2 }}\n\n"
    )


# A name: any text with no surrogate, or one of a bare key's characters, which would otherwise be
# drawn seldom.
NAME = st.one_of(
    st.text(st.characters(exclude_categories=["Cs"]), max_size=8),
    st.text(st.sampled_from("az09_-"), min_size=1, max_size=8),
)


@settings(max_examples=1000, deadline=None)
@given(st.dictionaries(NAME, st.integers(1, LIMIT), min_size=1, max_size=4))
def test_a_noise_reads_back_as_toml(noise: dict[str, int]) -> None:
    text = noise_text([TableNoise("t", tuple(noise.items()), (), True)])
    # the table's line, `noise = ` and its inline table
    line = text.split("\n")[1]
    assert line.startswith("noise = ")
    read = tomllib.loads(line)["noise"]
    assert list(read.items()) == list(noise.items())
