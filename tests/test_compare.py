"""Tests of `compare`, from `docs/spec.md`, "Comparing", and the plan's sample project."""

from pathlib import Path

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


def entry(id: str, *results: Result) -> Entry:
    """An entry made by hand."""
    return Entry(id, "2026-11-27 10:00", "box", "t", results)


def result(key: str, **metrics: Metric) -> Result:
    """A result of the section `s`, made by hand."""
    return Result("s", key, dict(metrics))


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
