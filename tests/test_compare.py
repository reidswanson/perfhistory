"""Tests of `compare`, from `docs/spec.md`, "Comparing", and `tests/sample/`."""

from pathlib import Path

from support import entry, result

from perfhistory.collect import Result, collect
from perfhistory.compare import compare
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
