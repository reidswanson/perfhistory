"""Tests of `compare`, from `docs/spec.md`, "Comparing", and `tests/sample/`."""

import math
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from support import entry, result

from perfhistory.collect import Result, collect
from perfhistory.compare import compare
from perfhistory.formats import scaled
from perfhistory.history import Entry
from perfhistory.records import Metric
from perfhistory.settings import load_settings

HEAD = "| Key | Metric | a | b | Change |\n|---|---|---:|---:|---:|\n"


def sample_entry(root: Path, baseline: str) -> Entry:
    """The sample's results for a baseline, collected, as an entry on the machine `box`."""
    results = collect(root, load_settings(root), baseline, lambda _: None)
    return Entry(baseline, "2026-11-27 10:00", "box", baseline, tuple(results))


def one(key: str, metric: str, a: Metric, b: Metric) -> str:
    """The table of the entries `a` and `b` of one key, each with one metric."""
    return compare(
        entry("a", Result("s", key, {metric: a})), entry("b", Result("s", key, {metric: b}))
    )


def test_the_two_entries_of_the_sample(second: Path) -> None:
    assert compare(sample_entry(second, "first"), sample_entry(second, "second")) == (
        "| Key | Metric | first | second | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% |\n"
    )


def test_only_what_changed_is_listed() -> None:
    a = entry(
        "a",
        result("j", m=Metric(1)),
        result("only_in_a", m=Metric(1)),
        # `n` is before `m` here and after it in `b`, whose order the rows follow
        result(
            "k",
            same=Metric(1),
            text=Metric("x"),
            n=Metric(1),
            mixed=Metric(1),
            only_a=Metric(1),
            m=Metric(2),
            # the same number, with another interval in `b`, or another text
            moved=Metric(5, 4, 6),
            written=Metric(1.1),
        ),
    )
    b = entry(
        "b",
        result(
            "k",
            m=Metric(3),
            only_b=Metric(1),
            n=Metric(2),
            mixed=Metric("1"),
            text=Metric("y"),
            same=Metric(1),
            moved=Metric(5, 3, 7),
            written=Metric(1.1, text="1.10"),
        ),
        result("only_in_b", m=Metric(2)),
        result("j", m=Metric(2)),
    )
    assert compare(a, b) == HEAD + (
        "| `k` | m | 2 | 3 | +50.0% |\n"
        "| `k` | n | 1 | 2 | +100.0% |\n"
        "| `j` | m | 1 | 2 | +100.0% |\n"
    )


def test_a_row_after_metrics_that_give_none() -> None:
    # a metric that is a text in one entry, or the same number in both, gives no row, and the
    # metrics after it in `B`'s result are still listed
    a = entry("a", result("k", text=Metric("x"), same=Metric(1), m=Metric(2)))
    b = entry("b", result("k", text=Metric(1), same=Metric(1), m=Metric(3)))
    assert compare(a, b) == HEAD + "| `k` | m | 2 | 3 | +50.0% |\n"


def test_overlapping_intervals_are_marked() -> None:
    a = Metric(336, 330, 343)
    assert one("k", "time_ns", a, Metric(340, 334, 347)) == HEAD + (
        "| `k` | time_ns | 336 ns | 340 ns | +1.2% (intervals overlap) |\n"
    )
    assert one("k", "time_ns", a, Metric(300, 295, 305)) == HEAD + (
        "| `k` | time_ns | 336 ns | 300 ns | -10.7% |\n"
    )
    # the intervals touch: a.low is b.high
    assert one("k", "time_ns", a, Metric(320, 310, 330)) == HEAD + (
        "| `k` | time_ns | 336 ns | 320 ns | -4.8% (intervals overlap) |\n"
    )
    # and b.low is a.high
    assert one("k", "time_ns", a, Metric(350, 343, 360)) == HEAD + (
        "| `k` | time_ns | 336 ns | 350 ns | +4.2% (intervals overlap) |\n"
    )
    # one of the two with no interval
    assert one("k", "time_ns", a, Metric(340)) == HEAD + (
        "| `k` | time_ns | 336 ns | 340 ns | +1.2% |\n"
    )
    assert one("k", "time_ns", Metric(336), Metric(340, 334, 347)) == HEAD + (
        "| `k` | time_ns | 336 ns | 340 ns | +1.2% |\n"
    )


def test_a_change_from_zero_is_empty() -> None:
    assert one("k", "m", Metric(0), Metric(5)) == HEAD + "| `k` | m | 0 | 5 |  |\n"


def test_a_change_too_large_for_a_float_is_empty() -> None:
    # docs/spec.md, "Comparing": the empty text when the change is not finite, with no mark
    cases = [
        (Metric(1), Metric(1e307)),  # (b / a - 1) * 100 overflows
        (Metric(-1), Metric(1e307)),  # to minus infinity
        (Metric(1e-300), Metric(1e300)),  # b / a overflows
        (Metric(1, 0.5, 1e308), Metric(1e307, 1, 1e308)),  # the intervals overlap
    ]
    for a, b in cases:
        table = one("k", "m", a, b)
        assert table.startswith(HEAD)
        assert table.count("\n") == 3
        assert table.endswith(" |  |\n")


def test_a_change_that_rounds_to_nothing() -> None:
    assert one("k", "m", Metric(100000), Metric(100001)) == HEAD + (
        "| `k` | m | 100,000 | 100,001 | 0.0% |\n"
    )
    assert one("k", "m", Metric(100000), Metric(99999)) == HEAD + (
        "| `k` | m | 100,000 | 99,999 | 0.0% |\n"
    )


def test_a_key_with_a_bar() -> None:
    assert one("a|b", "x|y", Metric(1), Metric(2)) == HEAD + (
        "| `a\\|b` | x\\|y | 1 | 2 | +100.0% |\n"
    )
    # a backtick in the key: a code span between runs of backticks one longer, spaced inside
    assert one("a`b", "m", Metric(1), Metric(2)) == HEAD + ("| `` a`b `` | m | 1 | 2 | +100.0% |\n")


def test_formats_follow_the_name_of_the_metric() -> None:
    a = entry(
        "a",
        result(
            "k",
            x_ns=Metric(1000),
            x_bytes=Metric(1000),
            whole=Metric(3),
            half=Metric(2.5),
            big=Metric(2049880.5),
        ),
    )
    b = entry(
        "b",
        result(
            "k",
            x_ns=Metric(2000),
            x_bytes=Metric(2000),
            whole=Metric(4),
            half=Metric(5),
            big=Metric(2049881.5),
        ),
    )
    assert compare(a, b) == HEAD + (
        "| `k` | x_ns | 1 µs | 2 µs | +100.0% |\n"
        "| `k` | x_bytes | 1 KB | 2 KB | +100.0% |\n"
        "| `k` | whole | 3 | 4 | +33.3% |\n"
        "| `k` | half | 2.5 | 5 | +100.0% |\n"
        "| `k` | big | 2,049,880 | 2,049,882 | 0.0% |\n"
    )


def test_nothing_changed() -> None:
    same = entry("x", result("k", m=Metric(1)))
    assert compare(same, same) == "| Key | Metric | x | x | Change |\n|---|---|---:|---:|---:|\n"
    assert compare(entry("a"), entry("b")) == HEAD


# docs/spec.md, "Comparing": the noise of `time_ns`, in percent, as the settings give it
NOISE = {"time_ns": 3.0}


def test_a_change_within_the_noise_is_marked() -> None:
    # docs/spec.md, "Comparing": `abs(b - a) * 100 <= noise * abs(a)`, so that a change of
    # exactly the noise is within it, where `(b / a - 1) * 100` is 3.0000000000000027 for 103 and
    # for -103; `(within noise)` is the one mark when the intervals overlap too
    cases: list[tuple[str, Metric, Metric, dict[str, float] | None, str]] = [
        ("time_ns", Metric(100), Metric(103), NOISE, "100 ns | 103 ns | +3.0% (within noise)"),
        ("time_ns", Metric(100), Metric(97), NOISE, "100 ns | 97 ns | -3.0% (within noise)"),
        ("time_ns", Metric(1000), Metric(1031), NOISE, "1 µs | 1.03 µs | +3.1%"),
        # printed as 3.0% and still not within it, since `30.4 * 100 > 3 * 1000`: the comparison
        # is of the values, not of the printed percent
        ("time_ns", Metric(1000), Metric(1030.4), NOISE, "1 µs | 1.03 µs | +3.0%"),
        ("time_ns", Metric(1000), Metric(969.6), NOISE, "1 µs | 970 ns | -3.0%"),
        (
            "time_ns",
            Metric(100, 90, 110),
            Metric(102, 95, 109),
            NOISE,
            "100 ns | 102 ns | +2.0% (within noise)",
        ),
        (
            "time_ns",
            Metric(100, 90, 110),
            Metric(105, 95, 115),
            NOISE,
            "100 ns | 105 ns | +5.0% (intervals overlap)",
        ),
        # within the noise, and the two intervals do not overlap: the noise is looked at whatever
        # the intervals are
        (
            "time_ns",
            Metric(100, 99.5, 100.5),
            Metric(102, 101.5, 102.5),
            NOISE,
            "100 ns | 102 ns | +2.0% (within noise)",
        ),
        # within the noise, and one of the two has an interval and the other none
        (
            "time_ns",
            Metric(100, 99, 101),
            Metric(102),
            NOISE,
            "100 ns | 102 ns | +2.0% (within noise)",
        ),
        (
            "time_ns",
            Metric(100),
            Metric(102, 101, 103),
            NOISE,
            "100 ns | 102 ns | +2.0% (within noise)",
        ),
        # the empty change has no mark: this row pins the empty cell, since with `a` 0 the
        # noise's condition is false whatever the noise, and a change too large for a `float`
        # needs a noise above the largest `float` to meet it, so no input reaches the rule's
        # other condition
        ("time_ns", Metric(0), Metric(5), NOISE, "0 ns | 5 ns | "),
        # a metric that the noise does not give
        ("cpu_ns", Metric(100), Metric(101), NOISE, "100 ns | 101 ns | +1.0%"),
        ("time_ns", Metric(100), Metric(101), None, "100 ns | 101 ns | +1.0%"),
        ("time_ns", Metric(-100), Metric(-103), NOISE, "-100 ns | -103 ns | +3.0% (within noise)"),
        # at the edge of a noise that is not a whole number, in floats: the page's comparison,
        # with no division, marks these two, where `abs(b - a) / abs(a) * 100 <= noise` leaves
        # the first unmarked and `abs(b - a) <= noise * abs(a) / 100` the second
        (
            "time_ns",
            Metric(91),
            Metric(94.003),
            {"time_ns": 3.3},
            "91 ns | 94 ns | +3.3% (within noise)",
        ),
        (
            "time_ns",
            Metric(51),
            Metric(54.57),
            {"time_ns": 7.0},
            "51 ns | 54.6 ns | +7.0% (within noise)",
        ),
        # in floats `1.881 * 100` is above `3.3 * 57`, so this one is not within the noise, where
        # `abs(b - a) / abs(a) <= noise / 100` marks it
        ("time_ns", Metric(57), Metric(58.881), {"time_ns": 3.3}, "57 ns | 58.9 ns | +3.3%"),
        # a change that rounds to 0.0% is not the empty text, and is marked
        (
            "time_ns",
            Metric(100000),
            Metric(100001),
            NOISE,
            "100 µs | 100 µs | 0.0% (within noise)",
        ),
        # a noise's name is any text: it is looked up by the metric's name, not by its cell
        ("a|b", Metric(100), Metric(101), {"a|b": 3.0}, "100 | 101 | +1.0% (within noise)"),
        # near the largest `float`, `abs(b - a) * 100` and `noise * abs(a)` are each infinite
        # in floats as written, and the change of 50% is above the noise of 20% all the same;
        # 1e307 ns is 1e298 s, of 299 digits
        (
            "time_ns",
            Metric(1e307),
            Metric(1.5e307),
            {"time_ns": 20.0},
            "10" + ",000" * 99 + " s | 15" + ",000" * 99 + " s | +50.0%",
        ),
        # and a change of 50% within a noise of 60%, whose two sides are each infinite as written
        # too: with the row above, it tells the scaling from a mark that asks the left side to be
        # finite; 1e308 ns is 1e299 s, of 300 digits
        (
            "time_ns",
            Metric(1e308),
            Metric(1.5e308),
            {"time_ns": 60.0},
            "100" + ",000" * 99 + " s | 150" + ",000" * 99 + " s | +50.0% (within noise)",
        ),
        # below the least normal `float`, as written `9.96 * abs(a)` is 99.6 of the least
        # subnormal, which rounds to 100 of it, equal to `abs(b - a) * 100`; scaled, the change of
        # 10% is above the noise of 9.96%; 10 and 11 of the least subnormal are 4.94066e-323 ns and
        # 5.43472e-323 ns, with 322 zeros after the point
        (
            "time_ns",
            Metric(10 * 2.0**-1074),
            Metric(11 * 2.0**-1074),
            {"time_ns": 9.96},
            "0." + "0" * 322 + "494066 ns | 0." + "0" * 322 + "543472 ns | +10.0%",
        ),
        # two `int`s, as "Records" reads a field with no `.` and no exponent, above `2.0 ** 53`:
        # in floats the 1 is lost below a rounding and the change is within the noise, where as
        # exact `int`s `abs(b - a) * 100` is above `noise * abs(a)` by 100
        (
            "time_ns",
            Metric(10**17),
            Metric(10**17 + 3 * 10**15 + 1),
            NOISE,
            "100,000,000 s | 103,000,000 s | +3.0% (within noise)",
        ),
    ]
    tables = [
        compare(
            entry("a", Result("s", "k", {metric: a})),
            entry("b", Result("s", "k", {metric: b})),
            noise,
        )
        for metric, a, b, noise, _ in cases
    ]
    # the metric's cell has each `|` escaped as `\|`
    assert tables == [
        HEAD + "| `k` | " + metric.replace("|", "\\|") + f" | {row} |\n"
        for metric, _, _, _, row in cases
    ]


def test_no_row_for_samples() -> None:
    # docs/spec.md, "Comparing": no row for the metric `samples`, before or after a metric that
    # has one
    a = entry("a", result("k", samples=Metric(10), time_ns=Metric(100)))
    b = entry("b", result("k", samples=Metric(12), time_ns=Metric(200)))
    assert compare(a, b) == HEAD + "| `k` | time_ns | 100 ns | 200 ns | +100.0% |\n"
    a = entry("a", result("k", time_ns=Metric(100), samples=Metric(10)))
    b = entry("b", result("k", time_ns=Metric(100), samples=Metric(12)))
    assert compare(a, b) == HEAD
    # names that begin and end with `samples`, and are not it, keep their rows
    a = entry("a", result("k", samples_bytes=Metric(100), max_samples=Metric(1)))
    b = entry("b", result("k", samples_bytes=Metric(200), max_samples=Metric(2)))
    assert compare(a, b) == HEAD + (
        "| `k` | samples_bytes | 100 B | 200 B | +100.0% |\n"
        "| `k` | max_samples | 1 | 2 | +100.0% |\n"
    )


def test_no_noise() -> None:
    # passes at the stub, which ignores the noise: kept so that `None` and an empty noise each
    # stay as in 0.1, with the intervals' mark
    a = entry("a", result("k", time_ns=Metric(100, 90, 110)))
    b = entry("b", result("k", time_ns=Metric(102, 95, 109)))
    expected = HEAD + "| `k` | time_ns | 100 ns | 102 ns | +2.0% (intervals overlap) |\n"
    assert compare(a, b) == expected
    assert compare(a, b, {}) == expected


# The noise of a key (docs/spec.md, "The rules"): the settings `S` of the tests of `collect`,
# whose top level's noise is `TOP_NOISE`, give each of their four keys the noise below. `b`'s row
# states `time_ns`, `c` and `d` are of a table that states it, `d`'s row states `l1_misses`, and
# `a` has the top level's alone.
TOP_NOISE = {"time_ns": 3.0, "instructions": 1.0}
KEY_NOISE = {
    "a": {"time_ns": 3.0, "instructions": 1.0},
    "b": {"time_ns": 9.0, "instructions": 1.0},
    "c": {"time_ns": 6.0, "instructions": 1.0},
    "d": {"time_ns": 6.0, "instructions": 1.0, "l1_misses": 5.0},
}


def times(id: str, **values: Metric) -> Entry:
    """An entry of one result for each key named, each with its `time_ns` alone."""
    return entry(id, *(result(key, time_ns=metric) for key, metric in values.items()))


def test_each_key_is_marked_by_its_own_noise() -> None:
    # docs/spec.md, "Comparing": a change of 5% is within the 9 of `b`'s row and the 6 of `c`'s
    # and `d`'s table, and not within the top level's 3 that `a` has
    a = times("a", a=Metric(100), b=Metric(100), c=Metric(100), d=Metric(100))
    b = times("b", a=Metric(105), b=Metric(105), c=Metric(105), d=Metric(105))
    assert compare(a, b, TOP_NOISE, KEY_NOISE) == HEAD + (
        "| `a` | time_ns | 100 ns | 105 ns | +5.0% |\n"
        "| `b` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
        "| `c` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
        "| `d` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
    )


def test_the_limit_of_a_keys_noise() -> None:
    # docs/spec.md, "Comparing": `abs(b - a) * 100 <= noise * abs(a)`, on each side of `b`'s 9;
    # `b` at 109.1 and `a` at 103 are marked or not as the top level's 3 would mark them too, and
    # are the other side of each limit
    cases = [
        ("b", Metric(109), "100 ns | 109 ns | +9.0% (within noise)"),
        ("b", Metric(109.1), "100 ns | 109 ns | +9.1%"),
        ("a", Metric(103), "100 ns | 103 ns | +3.0% (within noise)"),
    ]
    tables = [
        compare(times("a", **{key: Metric(100)}), times("b", **{key: new}), TOP_NOISE, KEY_NOISE)
        for key, new, _ in cases
    ]
    assert tables == [HEAD + f"| `{key}` | time_ns | {row} |\n" for key, _, row in cases]


def test_a_key_in_key_noise_never_reads_the_top_levels() -> None:
    # docs/spec.md, "The rules": a key that a row stands for has the noise its row, its table or
    # the top level gives, all three in its mapping; a metric that its mapping lacks has none,
    # whatever `noise` gives
    a = times("a", a=Metric(100))
    b = times("b", a=Metric(105))
    assert compare(a, b, {"time_ns": 50.0}, {"a": {}}) == HEAD + (
        "| `a` | time_ns | 100 ns | 105 ns | +5.0% |\n"
    )


def test_a_key_that_no_row_stands_for_has_the_top_levels_noise() -> None:
    # docs/spec.md, "Comparing": a key that no table stands for any more has the top level's
    # noise. Passes before `key_noise` is read, which gives every key the top level's noise:
    # kept so that such a key does not lose it
    a = times("a", z=Metric(100))
    b = times("b", z=Metric(105))
    assert compare(a, b, {"time_ns": 50.0}, {"a": {}}) == HEAD + (
        "| `z` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
    )


def test_each_metric_of_a_key_has_its_own_noise() -> None:
    # `d` has 6 for `time_ns`, from its table, and 5 for `l1_misses`, from its row
    a = entry("a", result("d", time_ns=Metric(100), l1_misses=Metric(100)))
    b = entry("b", result("d", time_ns=Metric(105), l1_misses=Metric(106)))
    assert compare(a, b, TOP_NOISE, KEY_NOISE) == HEAD + (
        "| `d` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
        "| `d` | l1_misses | 100 | 106 | +6.0% |\n"
    )


def test_the_two_marks_with_a_keys_noise() -> None:
    # docs/spec.md, "Comparing": a change over its key's noise of 9 whose intervals overlap is
    # marked so, and one within it has the one mark. The first passes before `key_noise` is read,
    # being over the top level's 3 as well: kept so that the second mark is still given
    a = times("a", b=Metric(100, 90, 110))
    over = times("b", b=Metric(110, 100, 120))
    within = times("b", b=Metric(105, 95, 115))
    assert compare(a, over, TOP_NOISE, KEY_NOISE) == HEAD + (
        "| `b` | time_ns | 100 ns | 110 ns | +10.0% (intervals overlap) |\n"
    )
    assert compare(a, within, TOP_NOISE, KEY_NOISE) == HEAD + (
        "| `b` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
    )


def test_no_key_noise_is_the_top_levels_alone() -> None:
    # `None` is as an empty mapping, and a call with no `key_noise`, as every other test of this
    # file makes, gives what `noise` alone gives. Passes before `key_noise` is read: kept so that
    # the callers of 0.3 see no change
    a = times("a", k=Metric(100))
    b = times("b", k=Metric(102))
    expected = HEAD + "| `k` | time_ns | 100 ns | 102 ns | +2.0% (within noise) |\n"
    assert compare(a, b, NOISE, None) == expected
    assert compare(a, b, NOISE, {}) == expected
    assert compare(a, b, NOISE) == expected


# The mark of a steady witness (docs/spec.md, "Comparing"). But where a test says otherwise, the
# noise is `STEADY_NOISE`, the witness `WITNESS`, and `time_ns` goes from 100 to 120 with no
# interval, a change of 20% that is past its noise of 5.
STEADY_NOISE = {"time_ns": 5.0, "instructions": 1.0}
WITNESS = {"time_ns": "instructions"}
TIME_ROW = "| `k` | time_ns | 100 ns | 120 ns | +20.0%"
STEADY = " (instructions steady)"


def pair(a: dict[str, Metric], b: dict[str, Metric]) -> tuple[Entry, Entry]:
    """The entries `a` and `b` of the one key `k`, with the metrics given, in their order."""
    return entry("a", Result("s", "k", a)), entry("b", Result("s", "k", b))


def with_count(old: Metric, new: Metric, noise: dict[str, float] = STEADY_NOISE) -> str:
    """The table of `time_ns` from 100 to 120 and `instructions` from `old` to `new`."""
    a, b = pair(
        {"time_ns": Metric(100), "instructions": old},
        {"time_ns": Metric(120), "instructions": new},
    )
    return compare(a, b, noise, None, WITNESS)


def test_each_side_of_a_steady_witness() -> None:
    # docs/spec.md, "Comparing": steady when the two are the same number, or their change is within
    # the witness's noise of 1%, by `abs(b - a) * 100 <= noise * abs(a)`, the limit itself within
    # it, on either side; the row of `instructions` has the mark of its own noise, and never one of
    # a witness, which it has none of
    cases = [
        (1000, 1000, TIME_ROW + STEADY + " |\n"),
        (
            1000,
            1010,
            TIME_ROW
            + STEADY
            + " |\n| `k` | instructions | 1,000 | 1,010 | +1.0% (within noise) |\n",
        ),
        (
            1000,
            990,
            TIME_ROW + STEADY + " |\n| `k` | instructions | 1,000 | 990 | -1.0% (within noise) |\n",
        ),
        (1000, 1011, TIME_ROW + " |\n| `k` | instructions | 1,000 | 1,011 | +1.1% |\n"),
        (1000, 989, TIME_ROW + " |\n| `k` | instructions | 1,000 | 989 | -1.1% |\n"),
        # a witness below 0, within its noise by the `abs` of the comparison
        (
            -1000,
            -1010,
            TIME_ROW
            + STEADY
            + " |\n| `k` | instructions | -1,000 | -1,010 | +1.0% (within noise) |\n",
        ),
        (0, 0, TIME_ROW + STEADY + " |\n"),
        # from 0 the change is the empty text, and no change is within a noise
        (0, 1, TIME_ROW + " |\n| `k` | instructions | 0 | 1 |  |\n"),
        (1, 0, TIME_ROW + " |\n| `k` | instructions | 1 | 0 | -100.0% |\n"),
    ]
    tables = [with_count(Metric(old), Metric(new)) for old, new, _ in cases]
    assert tables == [HEAD + rows for _, _, rows in cases]


def test_a_witness_is_steady_by_the_comparison_in_floats() -> None:
    # docs/spec.md, "Comparing": "by the comparison above", in `float`s after both are scaled. In
    # exact decimals 57 to 58.881 is within 3.3, and unscaled, 1.7e308 to 1e307 at 2 overflows both
    # sides to `inf`, which compare as within; neither is within by the page's comparison.
    # Passes at the stub, which marks nothing: kept so that the witness is tested as the row's own
    # change is, and not in exact arithmetic or without the scaling
    cases = [
        (57, 58.881, 3.3, "| `k` | instructions | 57 | 58.9 | +3.3% |\n"),
        (
            1.7e308,
            1e307,
            2.0,
            f"| `k` | instructions | {int(1.7e308):,} | {int(1e307):,} | -94.1% |\n",
        ),
    ]
    tables = [
        with_count(Metric(old), Metric(new), noise={"time_ns": 5.0, "instructions": noise})
        for old, new, noise, _ in cases
    ]
    assert tables == [HEAD + TIME_ROW + " |\n" + row for _, _, _, row in cases]


def test_a_witness_with_no_noise() -> None:
    # docs/spec.md, "Comparing": a witness for which the key has no noise is steady only when it is
    # the same number, compared as the numbers are and not as `float`s
    noise = {"time_ns": 5.0}
    assert with_count(Metric(1000), Metric(1000), noise=noise) == HEAD + TIME_ROW + STEADY + " |\n"
    assert with_count(Metric(1000), Metric(1001), noise=noise) == HEAD + (
        TIME_ROW + " |\n| `k` | instructions | 1,000 | 1,001 | +0.1% |\n"
    )
    # the same number, and not the same `float`: `2 ** 53 + 1` is `2 ** 53` as a `float`
    big = 2**53
    assert with_count(Metric(big), Metric(big + 1), noise=noise) == HEAD + (
        TIME_ROW
        + " |\n| `k` | instructions | 9,007,199,254,740,992 | 9,007,199,254,740,993 | 0.0% |\n"
    )


# The witness's numbers: integers below 2 ** 64 in magnitude, or finite floats, with the numbers
# at the edges of the rule among them.
WITNESS_NUMBERS = st.one_of(
    st.sampled_from([0, 0.0, -0.0, 1, -1000, 2**53, 2**53 + 1, float(2**53), 1.7e308]),
    st.integers(-(2**64) + 2, 2**64 - 2),
    st.floats(allow_nan=False, allow_infinity=False),
)


# The key's noise for the witness: none, or a percent.
WITNESS_NOISES = st.none() | st.sampled_from([1.0, 3.3]) | st.floats(0.01, 100)


@st.composite
def witness_moves(draw: st.DrawFn) -> tuple[int | float, int | float, float | None]:
    """A witness's two numbers and the key's noise for it.

    With a noise, a quarter of the draws put the second number at the noise's limit. The others
    give the same number, the next number, the first moved by less than about 2%, or any two. The
    next number of an integer is one more or one less, which beyond `2 ** 53` may be the same
    `float`; that of a float is the next `float` either way.
    """
    x = draw(WITNESS_NUMBERS)
    noise = draw(WITNESS_NOISES)
    if noise is not None and draw(st.integers(0, 3)) == 0:
        return x, at_the_limit(draw, x, noise), noise
    return (*other_move(draw, x), noise)


def at_the_limit(draw: st.DrawFn, x: int | float, noise: float) -> int | float:
    """`x` moved by its noise either way, in floats: that float, or the next float either way.

    For an integer below `2 ** 53`, the float may be rounded to the nearest integer. Where a move
    or the next float would leave the finite floats, the other way is taken.
    """
    # the noise divided first, so that the step, at most `abs(x)`, is never `inf`
    step = abs(x) * (noise / 100)
    up = draw(st.booleans())
    y = x + step if up else x - step
    if not math.isfinite(y):
        y = x - step if up else x + step
    beside = math.nextafter(y, draw(st.sampled_from([math.inf, -math.inf])))
    y = draw(st.sampled_from([y, beside if math.isfinite(beside) else y]))
    if isinstance(x, int) and abs(x) < 2**53 and draw(st.booleans()):
        return round(y)
    return y


def other_move(draw: st.DrawFn, x: int | float) -> tuple[int | float, int | float]:
    """`x` and a number from it: the same, the next number, `x` moved by less than about 2%, or any
    number."""
    how = draw(st.sampled_from(["same", "next", "near", "any"]))
    if how == "same":
        return x, x
    if how == "next":
        if isinstance(x, int):
            return x, x + draw(st.sampled_from([1, -1]))
        y = math.nextafter(x, draw(st.sampled_from([math.inf, -math.inf])))
        return x, y if math.isfinite(y) else math.nextafter(x, 0)
    if how == "near":
        if isinstance(x, int) and abs(x) < 2**53:
            return x, x + draw(st.integers(-abs(x) // 50 - 1, abs(x) // 50 + 1))
        moved = draw(st.floats(-0.02, 0.02))
        # moved down where moving up would pass the largest float
        y = x * (1 + moved) if math.isfinite(x * (1 + moved)) else x * (1 - abs(moved))
        return x, y
    return x, draw(WITNESS_NUMBERS)


def steady(x: float, y: float, noise: float | None) -> bool:
    """Whether a witness from `x` to `y` is steady, written from the page's sentence.

    docs/spec.md, "Comparing": the same number, or within the key's noise for the witness by the
    comparison of `(within noise)`, made in floats after both are scaled.
    """
    if x == y:
        return True
    if noise is None:
        return False
    sx, sy = scaled(x, y)
    return abs(sy - sx) * 100 <= noise * abs(sx)


@settings(max_examples=500, deadline=None)
@given(move=witness_moves())
def test_the_steady_mark_is_as_the_page_says(
    move: tuple[int | float, int | float, float | None],
) -> None:
    x, y, noise = move
    noises = {"time_ns": 5.0} | ({} if noise is None else {"instructions": noise})
    (_, _, time_row, *_) = with_count(Metric(x), Metric(y), noise=noises).split("\n")
    assert time_row == TIME_ROW + (STEADY if steady(x, y, noise) else "") + " |"


def test_the_witnesss_noise_is_the_keys() -> None:
    # docs/spec.md, "Comparing": the key's noise for the witness, which `key_noise` gives `a` and
    # `b`, and the top level `z`, which `key_noise` lacks. A change of 2% is past `a`'s 1% and
    # within `b`'s 5% and the top level's 3%, and within the 5% of `time_ns` in each, so that `a`
    # is not steady by the time's noise. `c` is in `key_noise` with no noise for the witness, and
    # never reads the top level's: its witness has none, and is not steady
    top = {"time_ns": 5.0, "instructions": 3.0}
    key_noise = {
        "a": {"time_ns": 5.0, "instructions": 1.0},
        "b": {"time_ns": 5.0, "instructions": 5.0},
        "c": {"time_ns": 5.0},
    }
    keys = ("a", "b", "c", "z")
    a = entry("a", *(result(key, time_ns=Metric(100), instructions=Metric(1000)) for key in keys))
    b = entry("b", *(result(key, time_ns=Metric(120), instructions=Metric(1020)) for key in keys))
    assert compare(a, b, top, key_noise, WITNESS) == HEAD + (
        "| `a` | time_ns | 100 ns | 120 ns | +20.0% |\n"
        "| `a` | instructions | 1,000 | 1,020 | +2.0% |\n"
        "| `b` | time_ns | 100 ns | 120 ns | +20.0% (instructions steady) |\n"
        "| `b` | instructions | 1,000 | 1,020 | +2.0% (within noise) |\n"
        "| `c` | time_ns | 100 ns | 120 ns | +20.0% |\n"
        "| `c` | instructions | 1,000 | 1,020 | +2.0% |\n"
        "| `z` | time_ns | 100 ns | 120 ns | +20.0% (instructions steady) |\n"
        "| `z` | instructions | 1,000 | 1,020 | +2.0% (within noise) |\n"
    )


def test_the_witness_is_of_the_same_key() -> None:
    # docs/spec.md, "The rules" and "Comparing": the witness is the metric of the same key. `p`'s
    # did not move and `q`'s moved by 10%, in either order of the two, so that neither the first
    # key's witness nor the last's stands for the other's
    after = {"p": Metric(1000), "q": Metric(1100)}
    rows = {
        "p": "| `p` | time_ns | 100 ns | 120 ns | +20.0% (instructions steady) |\n",
        "q": (
            "| `q` | time_ns | 100 ns | 120 ns | +20.0% |\n"
            "| `q` | instructions | 1,000 | 1,100 | +10.0% |\n"
        ),
    }
    for keys in (("p", "q"), ("q", "p")):
        a = entry("a", *(result(k, time_ns=Metric(100), instructions=Metric(1000)) for k in keys))
        b = entry("b", *(result(k, time_ns=Metric(120), instructions=after[k]) for k in keys))
        expected = HEAD + "".join(rows[key] for key in keys)
        assert compare(a, b, STEADY_NOISE, None, WITNESS) == expected


def test_a_key_that_lacks_the_witness() -> None:
    # docs/spec.md, "Comparing": steady only when the key has a number for the witness in both
    # entries; a witness that is absent, or a text, has not been seen not to move, and the same
    # text in both is not the same number
    # Passes at the stub, which marks nothing: kept so that a witness that is absent or a text is
    # not taken as one that did not move
    time_a = {"time_ns": Metric(100)}
    time_b = {"time_ns": Metric(120)}
    cases = [
        (time_a, time_b | {"instructions": Metric(1000)}),
        (time_a | {"instructions": Metric(1000)}, time_b),
        (time_a, time_b),
        (time_a | {"instructions": Metric("x")}, time_b | {"instructions": Metric(1000)}),
        (time_a | {"instructions": Metric(1000)}, time_b | {"instructions": Metric("x")}),
        (time_a | {"instructions": Metric("x")}, time_b | {"instructions": Metric("x")}),
    ]
    tables = [compare(*pair(a, b), STEADY_NOISE, None, WITNESS) for a, b in cases]
    assert tables == [HEAD + TIME_ROW + " |\n"] * len(cases)


def test_the_steady_mark_among_the_others() -> None:
    # docs/spec.md, "Comparing": one mark at most; `(within noise)` before the witness's, and the
    # witness's before `(intervals overlap)`
    a, b = pair(
        {"time_ns": Metric(100), "instructions": Metric(1000)},
        {"time_ns": Metric(103), "instructions": Metric(1000)},
    )
    assert compare(a, b, STEADY_NOISE, None, WITNESS) == HEAD + (
        "| `k` | time_ns | 100 ns | 103 ns | +3.0% (within noise) |\n"
    )
    cases = [
        (Metric(1000), "+20.0% (instructions steady) |\n"),
        (
            Metric(1100),
            "+20.0% (intervals overlap) |\n| `k` | instructions | 1,000 | 1,100 | +10.0% |\n",
        ),
    ]
    tables = [
        compare(
            *pair(
                {"time_ns": Metric(100, 90, 130), "instructions": Metric(1000)},
                {"time_ns": Metric(120, 110, 140), "instructions": new},
            ),
            STEADY_NOISE,
            None,
            WITNESS,
        )
        for new, _ in cases
    ]
    assert tables == [HEAD + "| `k` | time_ns | 100 ns | 120 ns | " + end for _, end in cases]
    # a metric with no noise of its own, whose witness has one, is marked all the same
    a, b = pair(
        {"time_ns": Metric(100), "instructions": Metric(1000)},
        {"time_ns": Metric(120), "instructions": Metric(1000)},
    )
    assert compare(a, b, {"instructions": 1.0}, None, WITNESS) == HEAD + TIME_ROW + STEADY + " |\n"
    # a metric that fell past its noise is marked as one that grew is: the mark has no sign
    a, b = pair(
        {"time_ns": Metric(120), "instructions": Metric(1000)},
        {"time_ns": Metric(100), "instructions": Metric(1000)},
    )
    assert compare(a, b, STEADY_NOISE, None, WITNESS) == HEAD + (
        "| `k` | time_ns | 120 ns | 100 ns | -16.7% (instructions steady) |\n"
    )


def test_only_a_metric_that_witness_names() -> None:
    # docs/spec.md, "Comparing": the mark is of a metric that has a witness, and of no other
    a, b = pair(
        {"time_ns": Metric(100), "peak_bytes": Metric(100), "instructions": Metric(1000)},
        {"time_ns": Metric(120), "peak_bytes": Metric(120), "instructions": Metric(1000)},
    )
    assert compare(a, b, STEADY_NOISE, None, WITNESS) == HEAD + (
        TIME_ROW + STEADY + " |\n| `k` | peak_bytes | 100 B | 120 B | +20.0% |\n"
    )
    a, b = pair(
        {"time_ns": Metric(100), "ll_misses": Metric(100), "instructions": Metric(1000)},
        {"time_ns": Metric(120), "ll_misses": Metric(120), "instructions": Metric(1000)},
    )
    assert compare(a, b, STEADY_NOISE, None, {"ll_misses": "instructions"}) == HEAD + (
        TIME_ROW + " |\n| `k` | ll_misses | 100 | 120 | +20.0% (instructions steady) |\n"
    )
    # a witness that has a witness of its own is marked by it, as any other metric is
    a, b = pair(
        {"time_ns": Metric(100), "instructions": Metric(1000), "cycles": Metric(500)},
        {"time_ns": Metric(120), "instructions": Metric(1020), "cycles": Metric(500)},
    )
    chain = {"time_ns": "instructions", "instructions": "cycles"}
    assert compare(a, b, STEADY_NOISE, None, chain) == HEAD + (
        TIME_ROW + " |\n| `k` | instructions | 1,000 | 1,020 | +2.0% (cycles steady) |\n"
    )


def test_an_empty_change_has_no_steady_mark() -> None:
    # docs/spec.md, "Comparing": a change that is the empty text has no mark, from 0 or too large
    # for a `float`, whatever the witness
    # Passes at the stub, which marks nothing: kept so that the mark is not put after an empty change
    big = "10" + ",000" * 99 + " s"
    cases = [
        (Metric(0), Metric(5), "0 ns | 5 ns"),
        (Metric(1), Metric(1e307), f"1 ns | {big}"),
    ]
    tables = [
        compare(
            *pair(
                {"time_ns": old, "instructions": Metric(1000)},
                {"time_ns": new, "instructions": Metric(1000)},
            ),
            STEADY_NOISE,
            None,
            WITNESS,
        )
        for old, new, _ in cases
    ]
    assert tables == [HEAD + f"| `k` | time_ns | {cells} |  |\n" for _, _, cells in cases]


def test_a_witness_with_a_bar() -> None:
    # docs/spec.md, "Comparing": each `|` of the witness's name written `\|`
    a, b = pair(
        {"time_ns": Metric(100), "a|b": Metric(1000)},
        {"time_ns": Metric(120), "a|b": Metric(1000)},
    )
    assert compare(a, b, STEADY_NOISE, None, {"time_ns": "a|b"}) == HEAD + (
        TIME_ROW + " (a\\|b steady) |\n"
    )


def test_no_witness() -> None:
    # `None` is as an empty mapping, and a call with no `witness` gives what it gave in 0.5.
    # Passes at the stub, which ignores the witness: kept so that the callers of 0.5 see no change
    a, b = pair(
        {"time_ns": Metric(100), "instructions": Metric(1000)},
        {"time_ns": Metric(120), "instructions": Metric(1000)},
    )
    expected = HEAD + TIME_ROW + " |\n"
    assert compare(a, b, STEADY_NOISE) == expected
    assert compare(a, b, STEADY_NOISE, None, None) == expected
    assert compare(a, b, STEADY_NOISE, None, {}) == expected
