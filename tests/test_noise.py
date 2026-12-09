"""Tests of `noise`, from `docs/spec.md`, "Measuring the noise"."""

import threading
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support import changed

from perfhistory.collect import Result, sections
from perfhistory.formats import scaled, value_field
from perfhistory.history import as_recorded
from perfhistory.noise import (
    LIMIT,
    Measured,
    RowNoise,
    TableNoise,
    difference,
    measure,
    noise_text,
)
from perfhistory.records import Metric
from perfhistory.settings import Settings, key_noise, read_settings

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


# The settings `M` of the tests of `measure`: the plain table `fast`, of the keys `a`, `b` and `c`,
# and the table `slow`, whose `over` makes the keys `d/1`, `e/1`, `f/1`, `d/2`, `e/2` and `f/2`.
M_TEXT = """\
page = "docs/benchmarks.md"

[[source]]
reader = "criterion"
path = "target/criterion"

[[table]]
id = "fast"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"] },
  { key = "c", label = ["c"] },
]

[[table]]
id = "slow"
over = ["1", "2"]
over_head = "N"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "d/{}", label = ["d"] },
  { key = "e/{}", label = ["e"] },
  { key = "f/{}", label = ["f"] },
]
"""
M = read_settings(M_TEXT)

SLOW_KEYS = ("d/1", "e/1", "f/1", "d/2", "e/2", "f/2")

# What a test gives a key in a run: its metrics, or its `time_ns`, as a `Metric` or a number.
Given = int | float | Metric | dict[str, Metric]


def results(
    given: Mapping[str, Given] | None = None, lacks: Iterable[str] = (), of: Settings = M
) -> list[Result]:
    """A run of the settings: a result of each of their keys in the order of the results, each in
    its table's section, but for the keys it lacks.

    A key given a dict has those metrics, in their order; a key given a `Metric` or a number has
    that `time_ns` alone; and any other key has the `time_ns` 100.

    A key given or lacked that the settings do not have is refused: it would be passed over, and
    its case would test less than it says.
    """
    given = given or {}
    lacks = tuple(lacks)
    keys = sections(of)
    unknown = [key for key in (*given, *lacks) if key not in keys]
    assert not unknown, f"no key of the settings: {unknown}"
    run = []
    for key, section in keys.items():
        if key in lacks:
            continue
        value = given.get(key, 100)
        if isinstance(value, dict):
            metrics = dict(value)
        elif isinstance(value, Metric):
            metrics = {"time_ns": value}
        else:
            metrics = {"time_ns": Metric(value)}
        run.append(Result(section, key, metrics))
    return run


def time_ns(n: int) -> tuple[tuple[str, int], ...]:
    """A noise of `n` of `time_ns` alone."""
    return (("time_ns", n),)


def in_m(
    fast: tuple[tuple[str, int], ...] = (),
    slow: tuple[tuple[str, int], ...] = (),
    *,
    fast_rows: tuple[RowNoise, ...] = (),
    slow_rows: tuple[RowNoise, ...] = (),
    warnings: tuple[str, ...] = (),
) -> Measured:
    """What `measure` gives of `M` when both its tables are measured."""
    return Measured(
        (TableNoise("fast", fast, fast_rows, True), TableNoise("slow", slow, slow_rows, True)),
        warnings,
    )


Runs = list[tuple[str, list[Result]]]


def checked(of: Settings, runs: Sequence[tuple[str, Sequence[Result]]]) -> Measured:
    """What `measure` gives, once each noise is seen to be an `int` and each `measured` a `bool`,
    which `==` passes over: a noise of `2.0` equals one of `2`, and a `measured` of 1 `True`.
    """
    got = measure(of, runs)
    for table in got.tables:
        assert type(table.measured) is bool
        noises = [*table.noise, *(pair for row in table.rows for pair in row.noise)]
        assert all(type(n) is int for _, n in noises)
    return got


# docs/spec.md, "Measuring the noise": a table's noise is its own, and a row's difference is the
# largest of its keys', here `d/1`'s 5 above `d/2`'s 3.
TABLE_AT_A_TIME: Runs = [
    ("one", results()),
    ("two", results({"a": 102, "c": 101, "d/1": 105, "d/2": 103, "e/2": 101})),
]


def test_a_table_at_a_time() -> None:
    assert checked(M, TABLE_AT_A_TIME) == in_m(time_ns(2), time_ns(5))


# The settings of the one table `fast`, of the rows `a`, `b`, `c` and `g`.
FOUR_ROWS = read_settings("""\
page = "docs/benchmarks.md"

[[source]]
reader = "criterion"
path = "target/criterion"

[[table]]
id = "fast"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"] },
  { key = "c", label = ["c"] },
  { key = "g", label = ["g"] },
]
""")


def stands_out(n: int, of: int) -> str:
    """The warning that the row `a` of `fast` stands out in `time_ns`, by `n` over `of`."""
    return (
        f"time_ns of the row a stands out in the table fast: {n}% where no other row is above {of}%"
    )


# docs/spec.md, "Measuring the noise": a row stands out when three rows or more have changed and
# its difference is more than twice each other's; each case's settings, its `two`, and what
# `measure` gives.
STANDS_OUT = [
    pytest.param(
        M,
        {"a": 107, "b": 103, "c": 101},
        in_m(time_ns(3), fast_rows=(RowNoise("a", time_ns(7)),), warnings=(stands_out(7, 3),)),
        id="first-row",
    ),
    # a row other than the first, over the larger of the other two
    pytest.param(
        M,
        {"a": 101, "b": 109, "c": 102},
        in_m(
            time_ns(2),
            fast_rows=(RowNoise("b", time_ns(9)),),
            warnings=(
                "time_ns of the row b stands out in the table fast: 9% where no other row is "
                "above 2%",
            ),
        ),
        id="middle-row",
    ),
    # exactly twice is not more than twice
    pytest.param(M, {"a": 106, "b": 103, "c": 101}, in_m(time_ns(6)), id="twice"),
    # two rows that have changed, and one that has not
    pytest.param(M, {"a": 107, "c": 101}, in_m(time_ns(7)), id="two-changed"),
    pytest.param(M, {"a": 107, "b": 107, "c": 101}, in_m(time_ns(7)), id="two-largest"),
    # more than twice the least, and not more than twice the next
    pytest.param(M, {"a": 107, "b": 101, "c": 104}, in_m(time_ns(7)), id="not-over-the-next"),
    # more than three rows that have changed
    pytest.param(
        FOUR_ROWS,
        {"a": 109, "b": 102, "c": 101, "g": 104},
        Measured(
            (TableNoise("fast", time_ns(4), (RowNoise("a", time_ns(9)),), True),),
            (stands_out(9, 4),),
        ),
        id="four-changed",
    ),
    # three rows of four that have changed: not every row need have changed
    pytest.param(
        FOUR_ROWS,
        {"a": 107, "b": 103, "c": 101},
        Measured(
            (TableNoise("fast", time_ns(3), (RowNoise("a", time_ns(7)),), True),),
            (stands_out(7, 3),),
        ),
        id="three-of-four-changed",
    ),
]


@pytest.mark.parametrize(("of", "two", "expected"), STANDS_OUT)
def test_a_row_stands_out(of: Settings, two: dict[str, int], expected: Measured) -> None:
    assert checked(of, [("one", results(of=of)), ("two", results(two, of=of))]) == expected


def test_a_rows_difference_is_its_keys_largest() -> None:
    # `d/2`'s 9 is not more than twice `d/1`'s 5, but the row's 9 is more than twice `e`'s 4.
    runs = [
        ("one", results()),
        ("two", results({"d/1": 105, "d/2": 109, "e/1": 104, "f/1": 102, "f/2": 102})),
    ]
    assert checked(M, runs) == in_m(
        slow=time_ns(4),
        slow_rows=(RowNoise("d/{}", time_ns(9)),),
        warnings=(
            "time_ns of the row d/{} stands out in the table slow: 9% where no other row is "
            "above 4%",
        ),
    )


# Distinct ids, not in the order of their names as texts.
RUN_IDS = ("one", "two", "three", "four")


# docs/spec.md, "Measuring the noise": a key's difference is the largest of every two of its values;
# each case's values of `a`, one for each run, and the noise of `fast`.
EVERY_TWO = [
    # 102 and 99 differ by 4, where each run against the first gives 2.
    pytest.param((100, 102, 99), 4, id="not-against-the-first"),
    # 102 and 99 differ by 4, where each run against the first, and each against the one before
    # it, gives 2.
    pytest.param((100, 102, 100, 99), 4, id="not-against-the-one-before"),
]


@pytest.mark.parametrize(("values", "noise"), EVERY_TWO)
def test_every_two_runs_are_compared(values: tuple[int, ...], noise: int) -> None:
    runs = [(id, results({"a": a})) for id, a in zip(RUN_IDS, values, strict=False)]
    assert checked(M, runs) == in_m(time_ns(noise))


@settings(max_examples=300, deadline=None)
@given(st.lists(st.integers(90, 110), min_size=2, max_size=4))
def test_the_noise_is_the_largest_difference_of_every_two(values: list[int]) -> None:
    # `a` alone changes, so the table's noise is `a`'s difference: the largest `difference` of
    # every two of its values, here found by trying each pair, in either order.
    runs = [(id, results({"a": a})) for id, a in zip(RUN_IDS, values, strict=False)]
    largest = max(difference(x, y) or 0 for x in values for y in values)
    assert checked(M, runs) == in_m(time_ns(largest) if largest else ())


def test_the_metrics_in_the_order_met() -> None:
    # `samples` and a text have no value; `instructions` is met after `time_ns`, in `a`, though
    # `b` gives it first, and its name sorts first.
    runs = [
        (
            "one",
            results(
                {
                    "a": {
                        "time_ns": Metric(100),
                        "instructions": Metric(1000),
                        "samples": Metric(100),
                        "commit": Metric("abc"),
                    },
                    "b": {"instructions": Metric(1000), "time_ns": Metric(100)},
                }
            ),
        ),
        (
            "two",
            results(
                {
                    "a": {
                        "time_ns": Metric(103),
                        "instructions": Metric(1000),
                        "samples": Metric(90),
                        "commit": Metric("def"),
                    },
                    "b": {"instructions": Metric(1010), "time_ns": Metric(100)},
                }
            ),
        ),
    ]
    assert checked(M, runs) == in_m((("time_ns", 3), ("instructions", 1)))


def test_the_metrics_in_the_order_met_of_another_order() -> None:
    # `a` gives `instructions` first, so it is met first.
    runs = [
        (
            "one",
            results(
                {
                    "a": {
                        "instructions": Metric(1000),
                        "time_ns": Metric(100),
                        "samples": Metric(100),
                        "commit": Metric("abc"),
                    },
                    "b": {"instructions": Metric(1000), "time_ns": Metric(100)},
                }
            ),
        ),
        (
            "two",
            results(
                {
                    "a": {
                        "instructions": Metric(1010),
                        "time_ns": Metric(103),
                        "samples": Metric(90),
                        "commit": Metric("def"),
                    },
                    "b": {"instructions": Metric(1010), "time_ns": Metric(100)},
                }
            ),
        ),
    ]
    assert checked(M, runs) == in_m((("instructions", 1), ("time_ns", 3)))


def test_the_metrics_in_the_order_met_of_a_text() -> None:
    # `a` gives `instructions` as a text, before `time_ns`: its name is met first all the same,
    # where the names of the values alone would put `time_ns` first.
    runs = [
        (
            "one",
            results(
                {
                    "a": {"instructions": Metric("n/a"), "time_ns": Metric(100)},
                    "b": {"time_ns": Metric(100), "instructions": Metric(1000)},
                }
            ),
        ),
        (
            "two",
            results(
                {
                    "a": {"instructions": Metric("n/a"), "time_ns": Metric(103)},
                    "b": {"time_ns": Metric(100), "instructions": Metric(1010)},
                }
            ),
        ),
    ]
    assert checked(M, runs) == in_m((("instructions", 1), ("time_ns", 3)))


def test_the_metrics_in_the_order_met_key_by_key() -> None:
    # `a` meets `instructions` in `two`, before `b` meets `cycles` in `one`: the order is that of
    # each key and then each run, where run by run and then key by key would put `cycles` first.
    runs = [
        (
            "one",
            results(
                {
                    "a": {"time_ns": Metric(100)},
                    "b": {
                        "cycles": Metric(100),
                        "instructions": Metric(1000),
                        "time_ns": Metric(100),
                    },
                }
            ),
        ),
        (
            "two",
            results(
                {
                    "a": {"time_ns": Metric(103), "instructions": Metric(1000)},
                    "b": {
                        "cycles": Metric(105),
                        "instructions": Metric(1010),
                        "time_ns": Metric(100),
                    },
                }
            ),
        ),
    ]
    assert checked(M, runs) == in_m(
        (("time_ns", 3), ("instructions", 1), ("cycles", 5)),
        warnings=("instructions of a has no result in one",),
    )


def test_the_metrics_in_the_order_met_of_a_key_the_first_run_lacks() -> None:
    # `a` is first in the order of the results though `one` lacks it, so its `time_ns` is met
    # before `b`'s `instructions`, where the keys in the order the runs give them put `b` first.
    def b(instructions: int) -> dict[str, Metric]:
        return {"instructions": Metric(instructions), "time_ns": Metric(100)}

    runs = [
        ("one", results({"b": b(1000)}, lacks=("a",))),
        (
            "two",
            results({"a": {"time_ns": Metric(103), "instructions": Metric(1000)}, "b": b(1010)}),
        ),
        (
            "three",
            results({"a": {"time_ns": Metric(100), "instructions": Metric(1000)}, "b": b(1000)}),
        ),
    ]
    assert checked(M, runs) == in_m(
        (("time_ns", 3), ("instructions", 1)), warnings=("a has no result in one",)
    )


def test_the_metrics_in_the_order_met_of_each_table() -> None:
    # `fast` meets `time_ns` first, in `a`, and `slow` meets `instructions` first, in `d/1`: each
    # table has its own order met, where one order for all the tables puts `time_ns` first in both.
    runs = [
        (
            "one",
            results(
                {
                    "a": {"time_ns": Metric(100), "instructions": Metric(1000)},
                    "d/1": {"instructions": Metric(1000), "time_ns": Metric(100)},
                }
            ),
        ),
        (
            "two",
            results(
                {
                    "a": {"time_ns": Metric(102), "instructions": Metric(1020)},
                    "d/1": {"instructions": Metric(1010), "time_ns": Metric(103)},
                }
            ),
        ),
    ]
    assert checked(M, runs) == in_m(
        (("time_ns", 2), ("instructions", 2)), (("instructions", 1), ("time_ns", 3))
    )


def test_a_row_stands_out_in_one_metric_alone() -> None:
    # `b` stands out in `time_ns` alone, so its `instructions` is under the table's noise, and the
    # table's noise of `instructions` is taken from `b` too.
    def run(a: tuple[int, int], b: tuple[int, int, Metric], c: tuple[int, int]) -> list[Result]:
        return results(
            {
                "a": {"time_ns": Metric(a[0]), "instructions": Metric(a[1])},
                "b": {"time_ns": Metric(b[0]), "instructions": b[2]},
                "c": {"time_ns": Metric(c[0]), "instructions": Metric(c[1])},
            }
        )

    runs = [
        ("one", run((100, 1000), (100, 1000, Metric(1000, 950, 1050)), (100, 1000))),
        ("two", run((101, 1020), (109, 1010, Metric(1010)), (102, 1000))),
    ]
    assert checked(M, runs) == in_m(
        (("time_ns", 2), ("instructions", 2)),
        fast_rows=(RowNoise("b", time_ns(9)),),
        warnings=(
            "time_ns of the row b stands out in the table fast: 9% where no other row is above 2%",
            "instructions: an interval reaches 5%, wider than the noise of 2% of the table fast, "
            "for b in one",
        ),
    )


def test_what_a_run_lacks() -> None:
    runs = [
        ("one", results({"a": {"time_ns": Metric(100), "instructions": Metric(1000)}})),
        ("two", results({"a": {"time_ns": Metric(102)}}, lacks=("b", "c"))),
        (
            "three",
            results(
                {"a": {"time_ns": Metric(100), "instructions": Metric(1010)}}, lacks=("b", "c")
            ),
        ),
    ]
    # Run by run and then key by key, where key by key would give `b` in `three` before `c` in
    # `two`.
    assert checked(M, runs) == in_m(
        (("time_ns", 2), ("instructions", 1)),
        warnings=(
            "instructions of a has no result in two",
            "b has no result in two",
            "c has no result in two",
            "b has no result in three",
            "c has no result in three",
        ),
    )


LATER_RUN_HAS = [
    # A key the first run lacks is warned of as one a later run lacks.
    pytest.param(
        [
            ("one", results(lacks=("c",))),
            ("two", results({"a": 102})),
            ("three", results({"c": 101}, lacks=("b",))),
        ],
        in_m(time_ns(2), warnings=("c has no result in one", "b has no result in three")),
        id="the-first-run-lacks-it",
    ),
    # `four`'s keys are warned of in the order of the results, `a` before `c`, where the keys in
    # the order the runs give them, `one` lacking `a`, put `c` first.
    pytest.param(
        [
            ("one", results(lacks=("a",))),
            ("two", results({"a": 102})),
            ("three", results()),
            ("four", results(lacks=("a", "c"))),
        ],
        in_m(
            time_ns(2),
            warnings=(
                "a has no result in one",
                "a has no result in four",
                "c has no result in four",
            ),
        ),
        id="in-the-order-of-the-results",
    ),
]


@pytest.mark.parametrize(("runs", "expected"), LATER_RUN_HAS)
def test_what_a_run_lacks_of_a_key_that_a_later_run_has(runs: Runs, expected: Measured) -> None:
    assert checked(M, runs) == expected


def test_what_a_run_lacks_of_a_text_and_of_samples() -> None:
    # A text is a metric a run has; `samples` is warned of by no one, in `one` alone or in `two`
    # alone. `b` lacks three metrics in `two`, each warned of in the table's order met, `time_ns`,
    # `commit` and then `instructions`, which is neither `b`'s order nor that of the names sorted.
    runs = [
        (
            "one",
            results(
                {
                    "a": {
                        "time_ns": Metric(100),
                        "samples": Metric(10),
                        "commit": Metric("abc"),
                    },
                    "b": {
                        "time_ns": Metric(100),
                        "instructions": Metric(1000),
                        "commit": Metric("abc"),
                    },
                }
            ),
        ),
        ("two", results({"a": {"time_ns": Metric(100)}, "b": {"samples": Metric(10)}})),
    ]
    assert checked(M, runs) == in_m(
        warnings=(
            "commit of a has no result in two",
            "time_ns of b has no result in two",
            "commit of b has no result in two",
            "instructions of b has no result in two",
        )
    )


# docs/spec.md, "Measuring the noise": two values with no difference give their key none, and a
# warning of the first such pair; each case's runs, and what `measure` gives.
NO_PERCENT = [
    pytest.param(
        [
            ("one", results({"a": 0})),
            ("two", results({"a": 5, "b": 103})),
            ("three", results({"a": 6})),
        ],
        in_m(
            time_ns(3),
            warnings=("time_ns of a is 0 in one and 5 in two: a change with no percent",),
        ),
        id="from-0",
    ),
    pytest.param(
        [("one", results({"a": 5})), ("two", results({"a": 5})), ("three", results({"a": 0}))],
        in_m(warnings=("time_ns of a is 5 in one and 0 in three: a change with no percent",)),
        id="to-0-in-the-last-pair",
    ),
    pytest.param(
        [("one", results({"a": Metric(7, text="007")})), ("two", results({"a": 0}))],
        in_m(warnings=("time_ns of a is 007 in one and 0 in two: a change with no percent",)),
        id="as-the-history-writes-it",
    ),
    # a `float` is written as the history writes it, where `str` gives `0.0` and `1e-07`
    pytest.param(
        [("one", results({"a": Metric(0.0)})), ("two", results({"a": Metric(1e-07)}))],
        in_m(warnings=("time_ns of a is 0 in one and 0.0000001 in two: a change with no percent",)),
        id="a-float-as-the-history-writes-it",
    ),
    pytest.param(
        [
            (
                "one",
                results({"a": {"time_ns": Metric(0), "instructions": Metric(0)}, "b": 0}),
            ),
            (
                "two",
                results({"a": {"time_ns": Metric(5), "instructions": Metric(5)}, "b": 5}),
            ),
        ],
        in_m(
            warnings=(
                "time_ns of a is 0 in one and 5 in two: a change with no percent",
                "instructions of a is 0 in one and 5 in two: a change with no percent",
                "time_ns of b is 0 in one and 5 in two: a change with no percent",
            )
        ),
        id="key-by-key",
    ),
    # `d/1` has no difference, and its row has `d/2`'s all the same: 9, which stands out, where a
    # row given no difference by such a key leaves `slow` a noise of 9 and no row.
    pytest.param(
        [
            ("one", results({"d/1": 0})),
            ("two", results({"d/1": 5, "d/2": 109, "e/1": 104, "f/1": 102})),
        ],
        in_m(
            slow=time_ns(4),
            slow_rows=(RowNoise("d/{}", time_ns(9)),),
            warnings=(
                "time_ns of d/1 is 0 in one and 5 in two: a change with no percent",
                "time_ns of the row d/{} stands out in the table slow: 9% where no other row is "
                "above 4%",
            ),
        ),
        id="a-key-of-a-row-of-two",
    ),
]


@pytest.mark.parametrize(("runs", "expected"), NO_PERCENT)
def test_a_change_with_no_percent(runs: Runs, expected: Measured) -> None:
    assert checked(M, runs) == expected


# docs/spec.md, "Measuring the noise", and "What a time comes with": an interval wider than the
# noise measured; each case's runs, and what `measure` gives.
WIDER = [
    pytest.param(
        [
            ("one", results({"a": Metric(100, 99, 101), "b": Metric(100, 90, 110)})),
            ("two", results({"a": Metric(102, 96, 108), "b": Metric(100, 88, 112)})),
        ],
        in_m(
            time_ns(2),
            warnings=(
                "time_ns: an interval reaches 12%, wider than the noise of 2% of the table fast, "
                "for b in one and 1 more",
                "time_ns: an interval reaches 6%, wider than the noise of 2% of the table fast, "
                "for a in two",
            ),
        ),
        id="rows-and-runs",
    ),
    pytest.param(
        [
            (
                "one",
                results(
                    {
                        "d/1": Metric(100, 95, 105),
                        "e/1": Metric(100, 96, 104),
                        "d/2": Metric(100, 94, 106),
                    }
                ),
            ),
            ("two", results({"d/2": 102})),
        ],
        in_m(
            slow=time_ns(2),
            warnings=(
                "time_ns: an interval reaches 6%, wider than the noise of 2% of the table slow, "
                "for d/1 in one and 1 more",
                "time_ns: an interval reaches 4%, wider than the noise of 2% of the table slow, "
                "for e/1 in one",
            ),
        ),
        id="a-row-of-two-keys",
    ),
    # three records of one group, of two keys and of two runs: its percent is that of the widest,
    # `d/1` in `one`, where the last, `d/1` in `two`, reaches 6%
    pytest.param(
        [
            ("one", results({"d/1": Metric(100, 80, 120), "d/2": Metric(100, 95, 105)})),
            ("two", results({"d/1": Metric(102, 96, 108)})),
        ],
        in_m(
            slow=time_ns(2),
            warnings=(
                "time_ns: an interval reaches 20%, wider than the noise of 2% of the table slow, "
                "for d/1 in one and 2 more",
            ),
        ),
        id="the-widest-of-three-records",
    ),
    # exactly the noise is not wider than it
    pytest.param(
        [
            ("one", results({"a": Metric(100, 98, 102)})),
            ("two", results({"a": Metric(102, 100, 104)})),
        ],
        in_m(time_ns(2)),
        id="the-limit",
    ),
    pytest.param(
        [
            ("one", results({"a": Metric(100, 90, 110), "d/1": Metric(100, 95, 105)})),
            ("two", results({"a": 102, "d/2": 102})),
        ],
        in_m(
            time_ns(2),
            time_ns(2),
            warnings=(
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
                "for a in one",
                "time_ns: an interval reaches 5%, wider than the noise of 2% of the table slow, "
                "for d/1 in one",
            ),
        ),
        id="two-tables-of-one-noise",
    ),
    # `slow`'s record is met in `one`, before `fast`'s in `two`: the groups are in the order met,
    # where the tables' order would put `fast` first.
    pytest.param(
        [
            ("one", results({"d/1": Metric(100, 95, 105)})),
            ("two", results({"a": Metric(102, 92, 112), "d/2": 102})),
        ],
        in_m(
            time_ns(2),
            time_ns(2),
            warnings=(
                "time_ns: an interval reaches 5%, wider than the noise of 2% of the table slow, "
                "for d/1 in one",
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
                "for a in two",
            ),
        ),
        id="tables-in-the-order-met",
    ),
    # `b` gives `fast` a noise of `time_ns`; `a` is 0, `b` has no interval, `c`'s `instructions`
    # has none measured, and `slow` has no noise at all, though `d/1` reaches 60%, wider than a
    # noise of 50% that settings may state.
    pytest.param(
        [
            (
                "one",
                results(
                    {
                        "a": Metric(0, -5, 5),
                        "c": {"time_ns": Metric(100), "instructions": Metric(1000, 900, 1100)},
                        "d/1": Metric(100, 40, 160),
                    }
                ),
            ),
            (
                "two",
                results(
                    {
                        "a": Metric(0, -5, 5),
                        "b": 102,
                        "c": {"time_ns": Metric(100), "instructions": Metric(1000, 900, 1100)},
                        "d/1": Metric(100, 40, 160),
                    }
                ),
            ),
        ],
        in_m(time_ns(2)),
        id="not-looked-at",
    ),
    # one record of two metrics, each wider: a group for each metric, in the result's order
    pytest.param(
        [
            (
                "one",
                results(
                    {
                        "a": {
                            "time_ns": Metric(100, 90, 110),
                            "instructions": Metric(1000, 900, 1100),
                        }
                    }
                ),
            ),
            ("two", results({"a": {"time_ns": Metric(102), "instructions": Metric(1020)}})),
        ],
        in_m(
            (("time_ns", 2), ("instructions", 2)),
            warnings=(
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
                "for a in one",
                "instructions: an interval reaches 10%, wider than the noise of 2% of the table "
                "fast, for a in one",
            ),
        ),
        id="two-metrics-of-one-record",
    ),
    # `b`'s result gives `instructions` before `time_ns`, where the table meets `time_ns` first in
    # `a`: the groups are in the result's order, not the table's order met.
    pytest.param(
        [
            (
                "one",
                results(
                    {
                        "a": {"time_ns": Metric(100), "instructions": Metric(1000)},
                        "b": {
                            "instructions": Metric(1000, 900, 1100),
                            "time_ns": Metric(100, 90, 110),
                        },
                    }
                ),
            ),
            (
                "two",
                results(
                    {
                        "a": {"time_ns": Metric(102), "instructions": Metric(1020)},
                        "b": {"instructions": Metric(1000), "time_ns": Metric(100)},
                    }
                ),
            ),
        ],
        in_m(
            (("time_ns", 2), ("instructions", 2)),
            warnings=(
                "instructions: an interval reaches 10%, wider than the noise of 2% of the table "
                "fast, for b in one",
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
                "for b in one",
            ),
        ),
        id="a-records-metrics-in-its-order",
    ),
    # a negative value, compared by its magnitude
    pytest.param(
        [("one", results({"a": Metric(-100, -110, -90)})), ("two", results({"a": -102}))],
        in_m(
            time_ns(2),
            warnings=(
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
                "for a in one",
            ),
        ),
        id="a-negative-value",
    ),
    # unscaled, the interval times 50 and the noise times the value are both inf
    pytest.param(
        [
            ("one", results({"a": Metric(1e308, 5e307, 1.5e308)})),
            ("two", results({"a": 1e308, "b": 102})),
        ],
        in_m(
            time_ns(2),
            warnings=(
                "time_ns: an interval reaches 50%, wider than the noise of 2% of the table fast, "
                "for a in one",
            ),
        ),
        id="near-the-largest-float",
    ),
    # `(high - low) * 50` is 30.000000000000004, above 75 times 0.4, which is 30.0, though their
    # quotient is exactly 75.0: the interval is wider than 75%, and 76 is the least that covers it.
    pytest.param(
        [
            ("one", results({"a": 100, "b": Metric(0.4, 0.2, 0.8)})),
            ("two", results({"a": 175, "b": 0.4})),
        ],
        in_m(
            time_ns(75),
            warnings=(
                "time_ns: an interval reaches 76%, wider than the noise of 75% of the table fast, "
                "for b in one",
            ),
        ),
        id="not-by-a-division",
    ),
]


@pytest.mark.parametrize(("runs", "expected"), WIDER)
def test_an_interval_wider_than_the_noise_measured(runs: Runs, expected: Measured) -> None:
    assert checked(M, runs) == expected


# docs/spec.md, "Measuring the noise": an interval read against its row's noise, where a row stands
# out; each case's runs, and what `measure` gives.
UNDER_A_ROW = [
    pytest.param(
        [
            ("one", results({"a": Metric(100, 90, 110), "b": Metric(100, 95, 105)})),
            ("two", results({"a": Metric(107, 97, 117), "b": Metric(103, 98, 108), "c": 101})),
        ],
        in_m(
            time_ns(3),
            fast_rows=(RowNoise("a", time_ns(7)),),
            warnings=(
                "time_ns of the row a stands out in the table fast: 7% where no other row is "
                "above 3%",
                "time_ns: an interval reaches 10%, wider than the noise of 7% of the row a of the "
                "table fast, for a in one and 1 more",
                "time_ns: an interval reaches 5%, wider than the noise of 3% of the table fast, "
                "for b in one and 1 more",
            ),
        ),
        id="the-row-a",
    ),
    # the row is named by its key, `d/{}`, and not by the record's, `d/1`
    pytest.param(
        [
            ("one", results({"d/1": Metric(100, 90, 110)})),
            ("two", results({"d/1": 109, "e/1": 104, "f/1": 102})),
        ],
        in_m(
            slow=time_ns(4),
            slow_rows=(RowNoise("d/{}", time_ns(9)),),
            warnings=(
                "time_ns of the row d/{} stands out in the table slow: 9% where no other row is "
                "above 4%",
                "time_ns: an interval reaches 10%, wider than the noise of 9% of the row d/{} of "
                "the table slow, for d/1 in one",
            ),
        ),
        id="the-row-d",
    ),
]


@pytest.mark.parametrize(("runs", "expected"), UNDER_A_ROW)
def test_an_interval_under_a_rows_noise(runs: Runs, expected: Measured) -> None:
    assert checked(M, runs) == expected


def test_an_interval_is_of_the_result_as_given() -> None:
    # As recorded, the interval is (100, 98, 102), exactly 2%; as given, it is wider.
    runs = [
        ("one", results({"a": Metric(100.00001, 97.99999, 102.00001)})),
        ("two", results({"a": 102})),
    ]
    assert checked(M, runs) == in_m(
        time_ns(2),
        warnings=(
            "time_ns: an interval reaches 3%, wider than the noise of 2% of the table fast, "
            "for a in one",
        ),
    )


def test_an_interval_after_a_key_of_no_line() -> None:
    # docs/spec.md, "Measuring the noise": each record of each run is looked at, so a result whose
    # key no line stands for, which is passed over, leaves the results after it in its run.
    runs = [
        (
            "one",
            [
                Result("fast", "zzz", {"time_ns": Metric(100)}),
                *results({"a": Metric(100, 90, 110)}),
            ],
        ),
        ("two", results({"a": 102})),
    ]
    assert checked(M, runs) == in_m(
        time_ns(2),
        warnings=(
            "time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
            "for a in one",
        ),
    )


def test_a_difference_is_of_the_values_as_recorded() -> None:
    # Both are recorded as 100.
    runs = [("one", results({"a": 100.0000001})), ("two", results({"a": 100.0000002}))]
    assert checked(M, runs) == in_m()


# docs/spec.md, "Measuring the noise": a group has `further than any percent` when a record of it
# is wider at the limit too; each case's `a` in `one` and in `two`, and what follows `for a in one`.
NO_PERCENT_COVERS = [
    pytest.param(Metric(1e-300, 0, 1e300), Metric(2e-300), "", id="one-record"),
    # the group's other record is covered by 150%, and is its last
    pytest.param(
        Metric(1e-300, 0, 1e300), Metric(2e-300, 0, 6e-300), " and 1 more", id="the-first-of-two"
    ),
    # and is its first
    pytest.param(
        Metric(1e-300, 0, 3e-300), Metric(2e-300, 0, 1e300), " and 1 more", id="the-last-of-two"
    ),
]


@pytest.mark.parametrize(("one", "two", "more"), NO_PERCENT_COVERS)
def test_an_interval_that_no_percent_covers(one: Metric, two: Metric, more: str) -> None:
    runs = [("one", results({"a": one})), ("two", results({"a": two}))]
    assert checked(M, runs) == in_m(
        time_ns(100),
        warnings=(
            "time_ns: an interval reaches further than any percent, wider than the noise of 100% "
            f"of the table fast, for a in one{more}",
        ),
    )


def test_the_four_kinds_of_warning_in_their_order() -> None:
    runs = [
        ("one", results({"a": Metric(100, 90, 110), "b": 0})),
        (
            "two",
            results(
                {"a": 107, "b": 5, "c": 101, "d/2": 109, "e/2": 104, "f/2": 102}, lacks=("d/1",)
            ),
        ),
    ]
    assert checked(M, runs) == in_m(
        time_ns(7),
        time_ns(4),
        slow_rows=(RowNoise("d/{}", time_ns(9)),),
        warnings=(
            "d/1 has no result in two",
            "time_ns of b is 0 in one and 5 in two: a change with no percent",
            "time_ns of the row d/{} stands out in the table slow: 9% where no other row is "
            "above 4%",
            "time_ns: an interval reaches 10%, wider than the noise of 7% of the table fast, "
            "for a in one",
        ),
    )


# The settings of the one table `fast`, of the one row `a`.
ONE_ROW = read_settings("""\
page = "docs/benchmarks.md"

[[source]]
reader = "criterion"
path = "target/criterion"

[[table]]
id = "fast"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "a", label = ["a"] }]
""")


def both(fast: bool, slow: bool, *warnings: str) -> Measured:
    """`M` with no noise, each table measured or not."""
    return Measured(
        (TableNoise("fast", (), (), fast), TableNoise("slow", (), (), slow)), tuple(warnings)
    )


# docs/spec.md, "Measuring the noise": a table is measured when a key of it has a value of one
# metric in two runs or more; each case's settings and runs, and what `measure` gives.
MEASURED = [
    pytest.param(M, [], both(False, False), id="no-run"),
    pytest.param(M, [("one", results({"a": 103}))], both(False, False), id="one-run"),
    pytest.param(M, [("one", results()), ("two", results())], both(True, True), id="the-same"),
    pytest.param(
        M,
        [("one", results({"a": Metric("x")})), ("two", results({"a": 5}))],
        both(True, True),
        id="a-text-in-one",
    ),
    pytest.param(
        M,
        [("one", results(lacks=SLOW_KEYS)), ("two", results(lacks=SLOW_KEYS))],
        both(True, False),
        id="no-run-has-slow",
    ),
    pytest.param(
        M,
        [("one", results()), ("two", results(lacks=SLOW_KEYS))],
        both(True, False, *(f"{key} has no result in two" for key in SLOW_KEYS)),
        id="one-run-has-slow",
    ),
    pytest.param(
        M,
        [
            ("one", results({key: {"time_ns": Metric(100)} for key in "abc"})),
            ("two", results({key: {"instructions": Metric(1000)} for key in "abc"})),
        ],
        both(
            False,
            True,
            "instructions of a has no result in one",
            "instructions of b has no result in one",
            "instructions of c has no result in one",
            "time_ns of a has no result in two",
            "time_ns of b has no result in two",
            "time_ns of c has no result in two",
        ),
        id="no-shared-metric",
    ),
    pytest.param(
        ONE_ROW,
        [("one", results({"a": 0}, of=ONE_ROW)), ("two", results({"a": 5}, of=ONE_ROW))],
        Measured(
            (TableNoise("fast", (), (), True),),
            ("time_ns of a is 0 in one and 5 in two: a change with no percent",),
        ),
        id="no-difference",
    ),
    # a text, and `samples`, are no value: a key whose one shared metric is either is not measured
    pytest.param(
        ONE_ROW,
        [
            ("one", results({"a": Metric("x")}, of=ONE_ROW)),
            ("two", results({"a": 5}, of=ONE_ROW)),
        ],
        Measured((TableNoise("fast", (), (), False),), ()),
        id="a-text-and-a-number",
    ),
    pytest.param(
        ONE_ROW,
        [
            ("one", results({"a": {"samples": Metric(10)}}, of=ONE_ROW)),
            ("two", results({"a": {"samples": Metric(10)}}, of=ONE_ROW)),
        ],
        Measured((TableNoise("fast", (), (), False),), ()),
        id="samples-alone",
    ),
]


@pytest.mark.parametrize(("of", "runs", "expected"), MEASURED)
def test_measured_or_not(of: Settings, runs: Runs, expected: Measured) -> None:
    assert checked(of, runs) == expected


# The settings of one table, `p`, around its text.
def one_table_settings(table: str) -> Settings:
    """Settings of the one table whose text is given."""
    return read_settings(
        'page = "docs/benchmarks.md"\n\n[[source]]\nreader = "criterion"\n'
        'path = "target/criterion"\n\n' + table
    )


PIVOT_WITH_ROWS = one_table_settings("""\
[[table]]
id = "p"
labels = ["Op"]
columns = [
  { head = "X", key = "x/{row}", metric = "time_ns" },
  { head = "Y", key = "y/{row}", metric = "time_ns" },
]
rows = [
  { key = "r", label = ["r"] },
  { key = "s", label = ["s"] },
  { key = "t", label = ["t"] },
]
""")

PIVOT_NO_ROWS = one_table_settings("""\
[[table]]
id = "p"
columns = [
  { head = "X", key = "x", metric = "time_ns" },
  { head = "Y", key = "y", metric = "time_ns" },
  { head = "Z", key = "z", metric = "time_ns" },
]
""")

# A pivot table `p` and a plain table `q`, each of a row `r` that compares equal to the other's.
TWO_ROWS_ALIKE = one_table_settings("""\
[[table]]
id = "p"
labels = ["Op"]
columns = [{ head = "X", key = "x/{row}", metric = "time_ns" }]
rows = [{ key = "r", label = ["r"] }]

[[table]]
id = "q"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "r", label = ["r"] }]
""")

# A pivot table whose two columns show one key, `x/{row}`, which `read_settings` accepts.
ONE_KEY_TWICE = one_table_settings("""\
[[table]]
id = "p"
labels = ["Op"]
columns = [
  { head = "Time", key = "x/{row}", metric = "time_ns" },
  { head = "Instructions", key = "x/{row}", metric = "instructions" },
]
rows = [
  { key = "r", label = ["r"] },
  { key = "s", label = ["s"] },
]
""")

# `M` with `fast` hidden.
HIDDEN = read_settings(
    changed(
        M_TEXT,
        (
            'labels = ["Op"]\ncolumns = [{ head = "Time", metric = "time_ns" }]\nrows = [\n'
            '  { key = "a", label = ["a"] },',
            'show = false\nrows = [\n  { key = "a" },',
        ),
        ('  { key = "b", label = ["b"] },', '  { key = "b" },'),
        ('  { key = "c", label = ["c"] },', '  { key = "c" },'),
    )
)

# `fast`, and a table `again` of the rows `a` and `g`, made by hand: `read_settings` refuses a key
# in two rows.
TWICE = replace(
    M,
    tables=(
        M.tables[0],
        replace(
            M.tables[0],
            id="again",
            rows=(M.tables[0].rows[0], replace(M.tables[0].rows[0], key="g", label=("g",))),
        ),
    ),
)

# A result of a key that no line stands for.
UNKNOWN = {"time_ns": Metric(100)}

# docs/spec.md, "Measuring the noise": tables of other shapes; each case's settings and runs, and
# what `measure` gives.
SHAPES = [
    pytest.param(
        PIVOT_WITH_ROWS,
        [
            ("one", results(of=PIVOT_WITH_ROWS)),
            ("two", results({"y/r": 109, "x/s": 104, "x/t": 102}, of=PIVOT_WITH_ROWS)),
        ],
        Measured(
            (TableNoise("p", time_ns(4), (RowNoise("r", time_ns(9)),), True),),
            ("time_ns of the row r stands out in the table p: 9% where no other row is above 4%",),
        ),
        id="pivot-with-rows",
    ),
    pytest.param(
        PIVOT_NO_ROWS,
        [
            ("one", results(of=PIVOT_NO_ROWS)),
            ("two", results({"x": 102, "y": 104, "z": 109}, of=PIVOT_NO_ROWS)),
        ],
        Measured((TableNoise("p", time_ns(9), (), True),), ()),
        id="pivot-with-no-rows",
    ),
    pytest.param(
        PIVOT_NO_ROWS,
        [
            (
                "one",
                results({"x": Metric(100, 90, 110), "y": Metric(100, 90, 110)}, of=PIVOT_NO_ROWS),
            ),
            ("two", results({"x": 102, "y": 104, "z": 109}, of=PIVOT_NO_ROWS)),
        ],
        Measured(
            (TableNoise("p", time_ns(9), (), True),),
            (
                "time_ns: an interval reaches 10%, wider than the noise of 9% of the table p, "
                "for x in one and 1 more",
            ),
        ),
        id="pivot-with-no-rows-is-one-group",
    ),
    pytest.param(
        HIDDEN,
        [
            ("one", results(of=HIDDEN)),
            ("two", results({"a": 102, "c": 101, "d/1": 105, "d/2": 103, "e/2": 101}, of=HIDDEN)),
        ],
        in_m(time_ns(2), time_ns(5)),
        id="hidden",
    ),
    pytest.param(
        TWICE,
        [("one", results(of=TWICE)), ("two", results({"a": 102}, of=TWICE))],
        Measured((TableNoise("fast", time_ns(2), (), True), TableNoise("again", (), (), True)), ()),
        id="a-key-in-two-tables",
    ),
    # `zzz` is in two runs, which would give `fast` 50, and is lacked by `three`, which would warn.
    pytest.param(
        M,
        [
            ("one", [*results(), Result("fast", "zzz", {"time_ns": Metric(100, 50, 150)})]),
            ("two", [*results(), Result("fast", "zzz", {"time_ns": Metric(150)})]),
            ("three", results()),
        ],
        in_m(),
        id="a-key-of-no-line",
    ),
    # the rows `r` of `p` and of `q` compare equal, and are each a group of its own table
    pytest.param(
        TWO_ROWS_ALIKE,
        [
            (
                "one",
                results(
                    {"x/r": Metric(100, 90, 110), "r": Metric(100, 80, 120)}, of=TWO_ROWS_ALIKE
                ),
            ),
            ("two", results({"x/r": 102, "r": 102}, of=TWO_ROWS_ALIKE)),
        ],
        Measured(
            (TableNoise("p", time_ns(2), (), True), TableNoise("q", time_ns(2), (), True)),
            (
                "time_ns: an interval reaches 10%, wider than the noise of 2% of the table p, "
                "for x/r in one",
                "time_ns: an interval reaches 20%, wider than the noise of 2% of the table q, "
                "for r in one",
            ),
        ),
        id="two-rows-alike-in-two-tables",
    ),
    # `x/r` and `x/s` are each shown by two columns, and each warned of once
    pytest.param(
        ONE_KEY_TWICE,
        [
            ("one", results({"x/r": 0}, of=ONE_KEY_TWICE)),
            ("two", results({"x/r": 5, "x/s": 102}, of=ONE_KEY_TWICE)),
            ("three", results({"x/r": 6}, lacks=["x/s"], of=ONE_KEY_TWICE)),
        ],
        Measured(
            (TableNoise("p", time_ns(2), (), True),),
            (
                "x/s has no result in three",
                "time_ns of x/r is 0 in one and 5 in two: a change with no percent",
            ),
        ),
        id="a-key-a-line-shows-twice",
    ),
]


@pytest.mark.parametrize(("of", "runs", "expected"), SHAPES)
def test_tables_of_other_shapes(of: Settings, runs: Runs, expected: Measured) -> None:
    assert checked(of, runs) == expected


# `M` with a noise stated at the top level, in each table and in a row of each.
M_NOISY = read_settings(
    changed(
        M_TEXT,
        (
            'page = "docs/benchmarks.md"\n',
            'page = "docs/benchmarks.md"\nnoise = { time_ns = 50 }\n',
        ),
        ('id = "fast"\n', 'id = "fast"\nnoise = { time_ns = 50 }\n'),
        ('id = "slow"\n', 'id = "slow"\nnoise = { time_ns = 50 }\n'),
        ('{ key = "a", label = ["a"] }', '{ key = "a", label = ["a"], noise = { time_ns = 50 } }'),
        (
            '{ key = "d/{}", label = ["d"] }',
            '{ key = "d/{}", label = ["d"], noise = { time_ns = 50 } }',
        ),
    )
)


@pytest.mark.parametrize(
    ("runs", "expected"),
    [pytest.param(TABLE_AT_A_TIME, in_m(time_ns(2), time_ns(5)), id="table-at-a-time"), *WIDER],
)
def test_a_noise_the_settings_state_is_not_read(runs: Runs, expected: Measured) -> None:
    # the noise is stated where the test says
    assert M_NOISY.noise == time_ns(50)
    assert all(table.noise == time_ns(50) for table in M_NOISY.tables)
    assert key_noise(M_NOISY)["a"] == key_noise(M_NOISY)["d/1"] == {"time_ns": 50}
    assert checked(M_NOISY, runs) == expected


def snapshot(runs: Sequence[tuple[str, Sequence[Result]]]) -> object:
    """Everything of the runs, in order: each metric's text among it, which `==` passes over."""
    return [
        (
            id,
            [
                (
                    result.section,
                    result.key,
                    [(name, m.value, m.low, m.high, m.text) for name, m in result.metrics.items()],
                )
                for result in run
            ],
        )
        for id, run in runs
    ]


def test_nothing_given_is_changed() -> None:
    runs = [
        (
            "one",
            results(
                {
                    "a": {
                        "time_ns": Metric(100.00001, 90, 110),
                        "samples": Metric(10),
                        "commit": Metric("abc"),
                    },
                    "b": 0,
                    "c": Metric(7, text="007"),
                }
            ),
        ),
        (
            "two",
            results(
                {"a": 107, "b": 5, "c": 101, "d/2": 109, "e/2": 104, "f/2": 102}, lacks=("d/1",)
            ),
        ),
    ]
    before = deepcopy(runs)
    seen = snapshot(runs)
    measure(M, runs)
    assert runs == before
    assert snapshot(runs) == seen


def three_rows(
    a: tuple[int, int],
    b: tuple[int, int],
    c: tuple[int, int],
    slow: Mapping[str, int] | None = None,
) -> list[Result]:
    """A run of `M` in which `a`, `b` and `c` have each a `time_ns` and an `instructions`, and the
    keys of `slow` given have that `time_ns`.
    """
    return results(
        {
            **{
                key: {"time_ns": Metric(t), "instructions": Metric(i)}
                for key, (t, i) in zip("abc", (a, b, c), strict=True)
            },
            **(slow or {}),
        }
    )


TWO_METRICS = [
    # `c` stands out in `time_ns`, which is met first, and `a`, before it, in `instructions`
    pytest.param(
        three_rows((101, 1090), (102, 1010), (109, 1020)),
        in_m(
            (("time_ns", 2), ("instructions", 2)),
            fast_rows=(
                RowNoise("a", (("instructions", 9),)),
                RowNoise("c", time_ns(9)),
            ),
            warnings=(
                "time_ns of the row c stands out in the table fast: 9% where no other row is "
                "above 2%",
                "instructions of the row a stands out in the table fast: 9% where no other row "
                "is above 2%",
            ),
        ),
        id="two-rows",
    ),
    pytest.param(
        three_rows((101, 1010), (109, 1090), (102, 1020)),
        in_m(
            (("time_ns", 2), ("instructions", 2)),
            fast_rows=(RowNoise("b", (("time_ns", 9), ("instructions", 9))),),
            warnings=(
                "time_ns of the row b stands out in the table fast: 9% where no other row is "
                "above 2%",
                "instructions of the row b stands out in the table fast: 9% where no other row "
                "is above 2%",
            ),
        ),
        id="one-row",
    ),
    # a row stands out in each table: the warnings table by table, where metric by metric would
    # put `slow`'s `time_ns` first
    pytest.param(
        three_rows((101, 1090), (102, 1010), (101, 1020), {"d/1": 109, "e/1": 104, "f/1": 102}),
        in_m(
            (("time_ns", 2), ("instructions", 2)),
            time_ns(4),
            fast_rows=(RowNoise("a", (("instructions", 9),)),),
            slow_rows=(RowNoise("d/{}", time_ns(9)),),
            warnings=(
                "instructions of the row a stands out in the table fast: 9% where no other row "
                "is above 2%",
                "time_ns of the row d/{} stands out in the table slow: 9% where no other row is "
                "above 4%",
            ),
        ),
        id="two-tables",
    ),
]


@pytest.mark.parametrize(("two", "expected"), TWO_METRICS)
def test_two_metrics_with_a_row_that_stands_out(two: list[Result], expected: Measured) -> None:
    one = three_rows((100, 1000), (100, 1000), (100, 1000))
    assert checked(M, [("one", one), ("two", two)]) == expected


NO_RUN_HAS = [
    # after the warnings of a run, and only in a measured table
    pytest.param(
        [
            ("one", results(lacks=("a", *SLOW_KEYS))),
            ("two", results({"b": 102}, lacks=("a", "c", *SLOW_KEYS))),
        ],
        Measured(
            (TableNoise("fast", time_ns(2), (), True), TableNoise("slow", (), (), False)),
            ("c has no result in two", "a has no result in any run"),
        ),
        id="after-a-run",
    ),
    # of the first kind of warning, so before a change with no percent
    pytest.param(
        [
            ("one", results({"b": 0}, lacks=("a",))),
            ("two", results({"b": 5, "c": 102}, lacks=("a",))),
        ],
        in_m(
            time_ns(2),
            warnings=(
                "a has no result in any run",
                "time_ns of b is 0 in one and 5 in two: a change with no percent",
            ),
        ),
        id="before-a-change-with-no-percent",
    ),
    # run by run over the keys of every table, where table by table gives `b` in `two` before
    # `d/1` in `one`; and `a`, of `fast`, after `d/1`, of the later table `slow`
    pytest.param(
        [("one", results(lacks=("a", "d/1"))), ("two", results(lacks=("a", "b")))],
        in_m(
            warnings=(
                "d/1 has no result in one",
                "b has no result in two",
                "a has no result in any run",
            )
        ),
        id="over-the-keys-of-every-table",
    ),
]


@pytest.mark.parametrize(("runs", "expected"), NO_RUN_HAS)
def test_a_key_that_no_run_has(runs: Runs, expected: Measured) -> None:
    assert checked(M, runs) == expected


def run_values(
    key: str, name: str, given: Sequence[Mapping[str, Result]]
) -> list[tuple[int, Metric]]:
    """Each run that has a value of the key's metric, by its place, with its metric as recorded.

    A value is the number that `as_recorded` gives: a text is none, and `samples` has none.
    """
    found = []
    for place, run in enumerate(given):
        if key not in run or name == "samples":
            continue
        metric = as_recorded(run[key]).metrics.get(name)
        if metric is not None and not isinstance(metric.value, str):
            found.append((place, metric))
    return found


def pairs(count: int) -> list[tuple[int, int]]:
    """Every two of `count` things, by their places, in the order (0, 1), (0, 2), …, (1, 2), …"""
    return [(i, j) for i in range(count) for j in range(i + 1, count)]


def number(metric: Metric) -> int | float:
    """A metric's value, which is a number."""
    assert not isinstance(metric.value, str)
    return metric.value


def key_difference(values: Sequence[tuple[int, Metric]]) -> int | None:
    """The largest difference of every two of the values, or None when there are fewer than two
    or two of them have none."""
    if len(values) < 2:
        return None
    found = [difference(number(values[i][1]), number(values[j][1])) for i, j in pairs(len(values))]
    if None in found:
        return None
    return max(n for n in found if n is not None)


def least_cover(metric: Metric) -> int | None:
    """The least `c` of 1 to `LIMIT` that the metric's interval is not wider than, or None when
    it is wider at `LIMIT` too; tried by halves, since being wider holds below wherever it holds.
    """
    assert metric.low is not None and metric.high is not None
    value, low, high = scaled(number(metric), metric.low, metric.high)

    def wider(c: int) -> bool:
        """Whether the interval is wider than a noise of `c` percent."""
        return (high - low) * 50 > float(c) * abs(value)

    if wider(LIMIT):
        return None
    least, most = 1, LIMIT
    while least < most:
        middle = (least + most) // 2
        if wider(middle):
            least = middle + 1
        else:
            most = middle
    return least


def expected_measure(settings: Settings, runs: Sequence[tuple[str, Sequence[Result]]]) -> Measured:
    """What `measure` gives, written plainly from `docs/spec.md`, "Measuring the noise"."""
    tables = settings.tables
    ids = [id for id, _ in runs]

    # The keys: each the first line's to stand for it, with its table and its row by its place.
    place: dict[str, tuple[int, int | None]] = {}
    for t, table in enumerate(tables):
        for line in table.lines():
            row = None
            if line.row is not None:
                row = next(r for r, each in enumerate(table.rows) if each is line.row)
            for key in line.keys:
                place.setdefault(key, (t, row))
    keys = list(place)
    keys_of = [[key for key in keys if place[key][0] == t] for t in range(len(tables))]

    # Each run's result of each key, as given; a result of a key of no line is passed over.
    given: list[dict[str, Result]] = []
    for _, results_of_run in runs:
        run: dict[str, Result] = {}
        for result in results_of_run:
            if result.key in place:
                run.setdefault(result.key, result)
        given.append(run)

    # The order met of each table: its keys, each key's runs, each result's metrics.
    met: list[list[str]] = []
    for t in range(len(tables)):
        names: list[str] = []
        for key in keys_of[t]:
            for run in given:
                if key in run:
                    for name in run[key].metrics:
                        if name != "samples" and name not in names:
                            names.append(name)
        met.append(names)

    def difference_of(key: str, name: str) -> int | None:
        """The key's difference of the metric."""
        return key_difference(run_values(key, name, given))

    # The noise, and whether each table is measured.
    noises: list[TableNoise] = []
    stands_out_warnings: list[str] = []
    for t, table in enumerate(tables):
        measured = any(
            len(run_values(key, name, given)) >= 2 for key in keys_of[t] for name in met[t]
        )
        if not measured:
            noises.append(TableNoise(table.id, (), (), False))
            continue
        table_noise: list[tuple[str, int]] = []
        row_noise: dict[int, list[tuple[str, int]]] = {}
        for name in met[t]:
            differences = {key: difference_of(key, name) for key in keys_of[t]}
            # each row's difference: the largest of its keys' that have one, or 0
            rows = {}
            for r in range(len(table.rows)):
                of_row = [
                    d for key, d in differences.items() if place[key][1] == r and d is not None
                ]
                rows[r] = max(of_row, default=0)
            changed = [r for r in rows if rows[r] > 0]
            out = None
            if len(changed) >= 3:
                for r in changed:
                    if all(rows[r] > 2 * rows[other] for other in changed if other != r):
                        out = r
            if out is not None:
                n = max(rows[r] for r in changed if r != out)
                table_noise.append((name, n))
                row_noise.setdefault(out, []).append((name, rows[out]))
                stands_out_warnings.append(
                    f"{name} of the row {table.rows[out].key} stands out in the table "
                    f"{table.id}: {rows[out]}% where no other row is above {n}%"
                )
            else:
                n = max((d for d in differences.values() if d is not None), default=0)
                if n > 0:
                    table_noise.append((name, n))
        noises.append(
            TableNoise(
                table.id,
                tuple(table_noise),
                tuple(RowNoise(table.rows[r].key, tuple(row_noise[r])) for r in sorted(row_noise)),
                True,
            )
        )

    # 1. What a run lacks.
    warnings: list[str] = []
    for this, run in enumerate(given):
        others = [other for o, other in enumerate(given) if o != this]
        for key in keys:
            if key not in run:
                if any(key in other for other in others):
                    warnings.append(f"{key} has no result in {ids[this]}")
                continue
            for name in met[place[key][0]]:
                held = any(key in other and name in other[key].metrics for other in others)
                if held and name not in run[key].metrics:
                    warnings.append(f"{name} of {key} has no result in {ids[this]}")
    for key in keys:
        if noises[place[key][0]].measured and not any(key in run for run in given):
            warnings.append(f"{key} has no result in any run")

    # 2. A change with no percent: the first pair of the key's values that has no difference.
    for key in keys:
        for name in met[place[key][0]]:
            values = run_values(key, name, given)
            for i, j in pairs(len(values)):
                (x_run, x), (y_run, y) = values[i], values[j]
                if difference(number(x), number(y)) is None:
                    warnings.append(
                        f"{name} of {key} is {value_field(x)} in {ids[x_run]} and "
                        f"{value_field(y)} in {ids[y_run]}: a change with no percent"
                    )
                    break

    # 3. A row that stands out, table by table and metric by metric.
    warnings += stands_out_warnings

    # 4. An interval wider than the noise measured: the wider records, each the run's id, the
    # key and the metric as given, grouped by the table, the row and the metric.
    groups: dict[tuple[int, int | None, str], list[tuple[str, str, Metric]]] = {}
    noise_of_group: dict[tuple[int, int | None, str], tuple[int, str]] = {}
    for (id, _), run in zip(runs, given, strict=True):
        for key, result in run.items():
            t, r = place[key]
            table = tables[t]
            for name, metric in result.metrics.items():
                value = metric.value
                if isinstance(value, str) or value == 0:
                    continue
                if metric.low is None or metric.high is None:
                    continue
                row = None
                if r is not None:
                    row = next((x for x in noises[t].rows if x.key == table.rows[r].key), None)
                if row is not None and name in dict(row.noise):
                    n = dict(row.noise)[name]
                    where = f"the row {row.key} of the table {table.id}"
                elif name in dict(noises[t].noise):
                    n = dict(noises[t].noise)[name]
                    where = f"the table {table.id}"
                else:
                    continue
                scaled_value, low, high = scaled(value, metric.low, metric.high)
                if (high - low) * 50 > float(n) * abs(scaled_value):
                    group = (t, r, name)
                    groups.setdefault(group, []).append((id, key, metric))
                    noise_of_group[group] = (n, where)
    for group, records in groups.items():
        n, where = noise_of_group[group]
        covers = [least_cover(metric) for _, _, metric in records]
        if None in covers:
            reaches = "further than any percent"
        else:
            reaches = f"{max(c for c in covers if c is not None)}%"
        first_id, first_key, _ = records[0]
        more = f" and {len(records) - 1} more" if len(records) > 1 else ""
        warnings.append(
            f"{group[2]}: an interval reaches {reaches}, wider than the noise of {n}% of "
            f"{where}, for {first_key} in {first_id}{more}"
        )

    return Measured(tuple(noises), tuple(warnings))


# The orders of a result's metrics that a generated run draws from.
METRIC_ORDERS = (
    ("time_ns",),
    ("instructions",),
    ("time_ns", "instructions"),
    ("instructions", "time_ns"),
)

# A metric of a generated run: 0 or a whole number of 90 to 110, with no interval or one of a
# whole number `w` of 1 to 30 on either side, a value of 0 among them. 0 is one value of 22, and
# not one draw of two: a key whose values have a 0 and another has no difference, and with 0 at
# one half nearly every key had none, and no row stood out in 500 examples.
GENERATED_METRIC = st.builds(
    lambda value, w: Metric(value) if w is None else Metric(value, value - w, value + w),
    st.sampled_from((0, *range(90, 111))),
    st.one_of(st.none(), st.integers(1, 30)),
)


@st.composite
def generated_runs(draw: st.DrawFn) -> Runs:
    """Runs of `M`: 2 to 4 of them, of the ids `one` to `four`, in which each key, in the order of
    the results, has a result or none, of `time_ns`, `instructions` or both, in either order.

    The chance of a result is drawn once for the example, one half or seven eighths: at one half
    alone, three rows of `fast` seldom have values in two runs, and a row seldom stands out; at
    seven eighths alone, a table is seldom not measured, and a key seldom in no run.
    """
    sides = draw(st.sampled_from((2, 8)))
    runs: Runs = []
    for id in RUN_IDS[: draw(st.integers(2, 4))]:
        run = []
        for key, section in sections(M).items():
            if draw(st.integers(1, sides)) > 1:
                order = draw(st.sampled_from(METRIC_ORDERS))
                run.append(Result(section, key, {name: draw(GENERATED_METRIC) for name in order}))
        runs.append((id, run))
    return runs


@settings(max_examples=500, deadline=None)
@given(generated_runs())
def test_measure_agrees_with_the_reference(runs: Runs) -> None:
    assert checked(M, runs) == expected_measure(M, runs)
