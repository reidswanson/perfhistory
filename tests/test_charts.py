"""Tests of `charts`, from `docs/spec.md`, "Charts" and "The command"."""

import hashlib
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import fields, is_dataclass, replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from support import (
    CHART,
    FIRST_TABLE,
    NEEDS_MATPLOTLIB,
    PAIRS_TABLE,
    PIVOT_ROWS_TABLE,
    PIVOT_TABLE,
    SAMPLE,
    H,
    changed,
    entry,
    without_matplotlib,
)
from support import result as make_result

from perfhistory import charts as charts_module
from perfhistory import draw
from perfhistory.charts import (
    ChartModel,
    ModelPanel,
    Panel,
    Point,
    Series,
    View,
    axis,
    band_warnings,
    chart_hash,
    chart_model,
    chart_path,
    chart_text,
    check_charts,
    empty_charts,
    stale_charts,
    view,
    write_charts,
)
from perfhistory.errors import PerfhistoryError
from perfhistory.history import Entry, History
from perfhistory.records import Metric
from perfhistory.settings import Chart, Settings, Table, read_settings


def indexes(value: object) -> Iterator[object]:
    """Every index of a view or a model: each point's `x` and each series' `metric` and `line`."""
    if is_dataclass(value):
        for field in fields(value):
            if field.name in ("x", "metric", "line"):
                yield getattr(value, field.name)
            else:
                yield from indexes(getattr(value, field.name))
    elif isinstance(value, tuple):
        for item in value:
            yield from indexes(item)


def numbers(value: object) -> Iterator[object]:
    """Every number of a view or a model but its indexes: values, bounds, bands and positions."""
    if is_dataclass(value):
        for field in fields(value):
            if field.name not in ("x", "metric", "line"):
                yield from numbers(getattr(value, field.name))
    elif isinstance(value, tuple):
        for item in value:
            yield from numbers(item)
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield value


def same(actual: object, expected: object) -> None:
    """`actual` is `expected`, whole, every number of it is a `float` and every index an `int`
    (docs/spec.md, "The view")."""
    assert actual == expected
    assert all(type(number) is float for number in numbers(actual))
    assert all(type(index) is int for index in indexes(actual))


def pt(x: int, value: float, low: float | None = None, high: float | None = None) -> Point:
    """A point, with no bound unless given."""
    return Point(x, value, low, high)


def divided(series: Series, by: float) -> Series:
    """The series with each value, `low` and `high` divided by `by`."""
    return replace(
        series,
        points=tuple(
            Point(
                p.x,
                p.value / by,
                None if p.low is None else p.low / by,
                None if p.high is None else p.high / by,
            )
            for p in series.points
        ),
    )


def relative(series: Series) -> Series:
    """The series divided by the value of its first point."""
    return divided(series, series.points[0].value)


def model(
    xs: tuple[str, ...],
    lines: tuple[str, ...],
    panels: tuple[ModelPanel, ...],
    metrics: tuple[str, ...] = ("time_ns",),
    x_label: str | None = None,
    positions: tuple[float, ...] | None = None,
    x_log: bool = False,
    metric_dashes: bool = False,
    share_y: bool = True,
    y_log: bool = False,
) -> ChartModel:
    """A model, with the defaults of the models of `H`."""
    return ChartModel(
        xs, x_label, positions, x_log, metrics, metric_dashes, lines, panels, share_y, y_log
    )


def one_panel(
    label: str, *series: Series, bands: tuple[tuple[float, float], ...] = ()
) -> tuple[ModelPanel, ...]:
    """The one panel, with no title, of a model of no `panels`."""
    return (ModelPanel(None, label, series, bands),)


def with_metric(history: History, id: str, key: str, name: str, metric: Metric) -> History:
    """The history with the metric `name` of `key` in the entry `id` made `metric`."""
    assert any(e.id == id and r.key == key for e in history.entries for r in e.results)
    return History(
        tuple(
            replace(
                e,
                results=tuple(
                    replace(r, metrics={**r.metrics, name: metric})
                    if e.id == id and r.key == key
                    else r
                    for r in e.results
                ),
            )
            for e in history.entries
        )
    )


# The pivot file and the pivot file with rows: the sample with its first table made each.
PIVOT = changed(SAMPLE, (FIRST_TABLE, PIVOT_TABLE))
PIVOT_ROWS = changed(SAMPLE, (FIRST_TABLE, PIVOT_ROWS_TABLE))
# The sample with the table `pairs` appended.
PAIRS = SAMPLE + PAIRS_TABLE

SEARCH = read_settings(SAMPLE).tables[0]
INPUTS = read_settings(SAMPLE).tables[1]
PIVOT_SEARCH = read_settings(PIVOT).tables[0]
PIVOT_ROWS_SEARCH = read_settings(PIVOT_ROWS).tables[0]
PAIRS_PAIRS = read_settings(PAIRS).tables[2]

# The points of the view of `time_ns` of `H` along the entries, by label.
T4_SMALL = (pt(0, 100, 90, 110), pt(1, 120), pt(2, 80, 70, 95))
TOP10_SMALL = (pt(2, 40),)
T4_LARGE = (pt(0, 2000), pt(2, 1500))
# The points of the view of `time_ns` of `H` along `over`, by label.
T4_OVER = (pt(0, 80, 70, 95), pt(1, 1500))
TOP10_OVER = (pt(0, 40),)

ABC = ("a", "b", "c")
SMALL_LARGE = ("small", "large")


def plain(xs: tuple[str, ...], *series: tuple[str, tuple[Point, ...]]) -> View:
    """A view of `time_ns` with no `panels`: a line for each series, in order, in one panel."""
    return View(
        xs,
        ("time_ns",),
        tuple(label for label, _ in series),
        (
            Panel(
                None,
                tuple(
                    Series(label, 0, line, points) for line, (label, points) in enumerate(series)
                ),
            ),
        ),
    )


ENTRIES_VIEW = plain(
    ABC,
    ("query/t4/small", T4_SMALL),
    ("query/top10/small", TOP10_SMALL),
    ("query/t4/large", T4_LARGE),
)
LAST_2_VIEW = plain(
    ("b", "c"),
    ("query/t4/small", (pt(0, 120), pt(1, 80, 70, 95))),
    ("query/top10/small", (pt(1, 40),)),
    ("query/t4/large", (pt(1, 1500),)),
)
OVER_VIEW = plain(SMALL_LARGE, ("query/t4/*", T4_OVER), ("query/top10/*", TOP10_OVER))

# Each view of `H` and its arguments: the table, the metrics, `x`, `keys`, `last` and `panels`.
VIEWS_OF_H = [
    # Views of `search` along one axis, with no `panels` and one metric.
    pytest.param(SEARCH, ["time_ns"], "entries", None, None, None, ENTRIES_VIEW, id="first"),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        ["query/t4/large"],
        None,
        None,
        plain(("a", "c"), ("query/t4/large", (pt(0, 2000), pt(1, 1500)))),
        id="keys",
    ),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        ["query/t4/large", "query/t4/small"],
        None,
        None,
        plain(ABC, ("query/t4/small", T4_SMALL), ("query/t4/large", T4_LARGE)),
        id="keys-in-the-tables-order",
    ),
    pytest.param(SEARCH, ["time_ns"], "entries", None, 2, None, LAST_2_VIEW, id="last-2"),
    pytest.param(SEARCH, ["time_ns"], "entries", None, 3, None, ENTRIES_VIEW, id="last-3"),
    pytest.param(SEARCH, ["time_ns"], "entries", None, 5, None, ENTRIES_VIEW, id="last-5"),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        ["query/t4/large"],
        1,
        None,
        plain(("c",), ("query/t4/large", (pt(0, 1500),))),
        id="keys-last-1",
    ),
    # `last` counts the x texts, and not the entries: `b` has no number of `query/t4/large`.
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        ["query/t4/large"],
        2,
        None,
        plain(("a", "c"), ("query/t4/large", (pt(0, 2000), pt(1, 1500)))),
        id="keys-last-2",
    ),
    pytest.param(SEARCH, ["time_ns"], "over", None, None, None, OVER_VIEW, id="over"),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "over",
        ["query/top10/*"],
        None,
        None,
        plain(SMALL_LARGE, ("query/top10/*", TOP10_OVER)),
        id="over-keys",
    ),
    pytest.param(
        SEARCH,
        ["instructions"],
        "entries",
        None,
        None,
        None,
        View(
            ("c",),
            ("instructions",),
            ("query/t4/small",),
            (Panel(None, (Series("query/t4/small", 0, 0, (pt(0, 5000),)),)),),
        ),
        id="instructions",
    ),
    pytest.param(
        SEARCH,
        ["peak_bytes"],
        "entries",
        None,
        None,
        None,
        View((), ("peak_bytes",), (), ()),
        id="no-point",
    ),
    pytest.param(
        SEARCH,
        ["peak_bytes"],
        "over",
        None,
        None,
        None,
        View(SMALL_LARGE, ("peak_bytes",), (), ()),
        id="no-point-over",
    ),
    # The two pivot tables, and the hidden table `inputs`.
    pytest.param(PIVOT_SEARCH, ["time_ns"], "entries", None, None, None, ENTRIES_VIEW, id="pivot"),
    pytest.param(PIVOT_SEARCH, ["time_ns"], "over", None, None, None, OVER_VIEW, id="pivot-over"),
    pytest.param(
        PIVOT_ROWS_SEARCH, ["time_ns"], "over", None, None, None, OVER_VIEW, id="pivot-rows-over"
    ),
    pytest.param(
        INPUTS,
        ["words"],
        "entries",
        None,
        None,
        None,
        View(
            ("o",),
            ("words",),
            ("inputs/small",),
            (Panel(None, (Series("inputs/small", 0, 0, (pt(0, 3),)),)),),
        ),
        id="hidden",
    ),
    # Views of `search` with `panels`, or with more than one metric.
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "rows",
        View(
            ABC,
            ("time_ns",),
            SMALL_LARGE,
            (
                Panel(
                    "query/t4/*",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/t4/large", 0, 1, T4_LARGE),
                    ),
                ),
                Panel("query/top10/*", (Series("query/top10/small", 0, 0, TOP10_SMALL),)),
            ),
        ),
        id="panels-rows",
    ),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "over",
        View(
            ABC,
            ("time_ns",),
            ("query/t4/*", "query/top10/*"),
            (
                Panel(
                    "small",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                    ),
                ),
                Panel("large", (Series("query/t4/large", 0, 0, T4_LARGE),)),
            ),
        ),
        id="panels-over",
    ),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "entries",
        ["query/top10/small", "query/t4/large"],
        None,
        "rows",
        View(
            ("a", "c"),
            ("time_ns",),
            SMALL_LARGE,
            (
                Panel("query/top10/*", (Series("query/top10/small", 0, 0, (pt(1, 40),)),)),
                Panel(
                    "query/t4/*",
                    (Series("query/t4/large", 0, 1, (pt(0, 2000), pt(1, 1500))),),
                ),
            ),
        ),
        id="panels-rows-keys",
    ),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "over",
        None,
        None,
        "rows",
        View(
            SMALL_LARGE,
            ("time_ns",),
            ("",),
            (
                Panel("query/t4/*", (Series("query/t4/*", 0, 0, T4_OVER),)),
                Panel("query/top10/*", (Series("query/top10/*", 0, 0, TOP10_OVER),)),
            ),
        ),
        id="over-panels-rows",
    ),
    pytest.param(
        SEARCH,
        ["time_ns", "instructions"],
        "entries",
        None,
        None,
        None,
        View(
            ABC,
            ("time_ns", "instructions"),
            ("query/t4/small", "query/top10/small", "query/t4/large"),
            (
                Panel(
                    None,
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/t4/small", 1, 0, (pt(2, 5000),)),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                        Series("query/t4/large", 0, 2, T4_LARGE),
                    ),
                ),
            ),
        ),
        id="two-metrics",
    ),
    pytest.param(
        SEARCH,
        ["peak_bytes", "time_ns"],
        "entries",
        ["query/t4/large"],
        None,
        None,
        View(
            ("a", "c"),
            ("peak_bytes", "time_ns"),
            ("query/t4/large",),
            (Panel(None, (Series("query/t4/large", 1, 0, (pt(0, 2000), pt(1, 1500))),)),),
        ),
        id="two-metrics-first-without-point",
    ),
    pytest.param(
        SEARCH,
        ["time_ns", "instructions"],
        "entries",
        None,
        None,
        "metrics",
        View(
            ABC,
            ("time_ns", "instructions"),
            ("query/t4/small", "query/top10/small", "query/t4/large"),
            (
                Panel(
                    "time_ns",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                        Series("query/t4/large", 0, 2, T4_LARGE),
                    ),
                ),
                Panel("instructions", (Series("query/t4/small", 1, 0, (pt(2, 5000),)),)),
            ),
        ),
        id="panels-metrics",
    ),
    pytest.param(
        SEARCH,
        ["peak_bytes", "time_ns"],
        "entries",
        ["query/t4/large"],
        None,
        "metrics",
        View(
            ("a", "c"),
            ("peak_bytes", "time_ns"),
            ("query/t4/large",),
            (Panel("time_ns", (Series("query/t4/large", 1, 0, (pt(0, 2000), pt(1, 1500))),)),),
        ),
        id="panels-metrics-one-panel",
    ),
    pytest.param(
        SEARCH,
        ["time_ns"],
        "over",
        None,
        None,
        "metrics",
        View(
            SMALL_LARGE,
            ("time_ns",),
            ("query/t4/*", "query/top10/*"),
            (
                Panel(
                    "time_ns",
                    (
                        Series("query/t4/*", 0, 0, T4_OVER),
                        Series("query/top10/*", 0, 1, TOP10_OVER),
                    ),
                ),
            ),
        ),
        id="over-panels-metrics",
    ),
    # The panels' titles and the lines' labels of the two pivot tables, along the entries.
    pytest.param(
        PIVOT_SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "columns",
        View(
            ABC,
            ("time_ns",),
            SMALL_LARGE,
            (
                Panel(
                    "query/t4/*",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/t4/large", 0, 1, T4_LARGE),
                    ),
                ),
                Panel("query/top10/*", (Series("query/top10/small", 0, 0, TOP10_SMALL),)),
            ),
        ),
        id="pivot-columns",
    ),
    pytest.param(
        PIVOT_SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "over",
        View(
            ABC,
            ("time_ns",),
            ("query/t4/*", "query/top10/*"),
            (
                Panel(
                    "small",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                    ),
                ),
                Panel("large", (Series("query/t4/large", 0, 0, T4_LARGE),)),
            ),
        ),
        id="pivot-over-panels",
    ),
    pytest.param(
        PIVOT_ROWS_SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "rows",
        View(
            ABC,
            ("time_ns",),
            ("query/*/small", "query/*/large"),
            (
                Panel(
                    "t4",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/t4/large", 0, 1, T4_LARGE),
                    ),
                ),
                Panel("top10", (Series("query/top10/small", 0, 0, TOP10_SMALL),)),
            ),
        ),
        id="pivot-rows-rows",
    ),
    pytest.param(
        PIVOT_ROWS_SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "columns",
        View(
            ABC,
            ("time_ns",),
            ("t4, small", "top10, small", "t4, large"),
            (
                Panel(
                    "query/*/*",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                        Series("query/t4/large", 0, 2, T4_LARGE),
                    ),
                ),
            ),
        ),
        id="pivot-rows-columns",
    ),
    pytest.param(
        PIVOT_ROWS_SEARCH,
        ["time_ns"],
        "entries",
        None,
        None,
        "over",
        View(
            ABC,
            ("time_ns",),
            ("query/t4/*", "query/top10/*"),
            (
                Panel(
                    "small",
                    (
                        Series("query/t4/small", 0, 0, T4_SMALL),
                        Series("query/top10/small", 0, 1, TOP10_SMALL),
                    ),
                ),
                Panel("large", (Series("query/t4/large", 0, 0, T4_LARGE),)),
            ),
        ),
        id="pivot-rows-over-panels",
    ),
    # The two pivot tables along `over`, with `panels` of `columns`.
    pytest.param(
        PIVOT_SEARCH,
        ["time_ns"],
        "over",
        None,
        None,
        "columns",
        View(
            SMALL_LARGE,
            ("time_ns",),
            ("",),
            (
                Panel("query/t4/*", (Series("query/t4/*", 0, 0, T4_OVER),)),
                Panel("query/top10/*", (Series("query/top10/*", 0, 0, TOP10_OVER),)),
            ),
        ),
        id="pivot-over-columns",
    ),
    pytest.param(
        PIVOT_ROWS_SEARCH,
        ["time_ns"],
        "over",
        None,
        None,
        "columns",
        View(
            SMALL_LARGE,
            ("time_ns",),
            ("t4", "top10"),
            (
                Panel(
                    "query/*/*",
                    (
                        Series("query/t4/*", 0, 0, T4_OVER),
                        Series("query/top10/*", 0, 1, TOP10_OVER),
                    ),
                ),
            ),
        ),
        id="pivot-rows-over-columns",
    ),
]


@pytest.mark.parametrize(
    ("table", "metrics", "x", "keys", "last", "panels", "expected"), VIEWS_OF_H
)
def test_views_of_h(
    table: Table,
    metrics: list[str],
    x: str,
    keys: list[str] | None,
    last: int | None,
    panels: str | None,
    expected: View,
) -> None:
    same(view(H, table, metrics, x, keys, last, panels), expected)


@pytest.mark.parametrize(
    ("x", "expected"),
    [
        ("entries", View((), ("time_ns",), (), ())),
        ("over", View(SMALL_LARGE, ("time_ns",), (), ())),
    ],
)
def test_view_of_no_entry(x: str, expected: View) -> None:
    same(view(History(()), SEARCH, ["time_ns"], x), expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param(
            60,
            plain(SMALL_LARGE, ("query/t4/*", (pt(0, 60),))),
            id="number",
        ),
        pytest.param("n/a", View(SMALL_LARGE, ("time_ns",), (), ()), id="text"),
    ],
)
def test_view_over_is_of_the_latest_entry(value: int | str, expected: View) -> None:
    # docs/spec.md, "The series": along `over`, the points are drawn from the latest entry, and
    # not from each key's latest number. `medium` is no over text of the table, so
    # `query/t4/medium` is no key that a label stands for, and gives no point.
    history = History(
        (
            *H.entries,
            entry(
                "d",
                make_result("query/t4/small", time_ns=Metric(value)),
                make_result("query/t4/medium", time_ns=Metric(7)),
            ),
        )
    )
    same(view(history, SEARCH, ["time_ns"], "over"), expected)


def test_view_over_of_a_latest_entry_with_no_key_of_the_table() -> None:
    # The latest entry is the history's last, though it holds no key of the table.
    history = History((*H.entries, entry("d", make_result("inputs/small", words=Metric(4)))))
    same(view(history, SEARCH, ["time_ns"], "over"), View(SMALL_LARGE, ("time_ns",), (), ()))


def test_view_point_at_its_over_text() -> None:
    # docs/spec.md, "The view": a point's `x` is the index of its x text, and not its place among
    # the label's points: `query/t4/*` has no number at `small` in `c`.
    history = with_metric(H, "c", "query/t4/small", "time_ns", Metric("n/a"))
    expected = plain(SMALL_LARGE, ("query/t4/*", (pt(1, 1500),)), ("query/top10/*", TOP10_OVER))
    same(view(history, SEARCH, ["time_ns"], "over"), expected)


def test_view_series_emptied_by_last() -> None:
    # docs/spec.md, "The series", step 3: `query/t4/large`'s one point is at `a`, which `last`
    # leaves out, so it has no series and no line.
    history = History(tuple(e for e in H.entries if e.id != "c"))
    expected = plain(("b",), ("query/t4/small", (pt(0, 120),)))
    same(view(history, SEARCH, ["time_ns"], "entries", last=1), expected)


@pytest.mark.parametrize(
    ("x", "last", "expected"),
    [
        pytest.param("entries", None, replace(ENTRIES_VIEW, xs=("z", "y", "x")), id="entries"),
        pytest.param("entries", 2, replace(LAST_2_VIEW, xs=("y", "x")), id="last-2"),
        pytest.param("over", None, OVER_VIEW, id="over"),
    ],
)
def test_view_in_the_history_order(x: str, last: int | None, expected: View) -> None:
    # docs/spec.md, "The history": the entries are in the order in which their ids first appear,
    # and the latest is the last of them, `x`, though `z` sorts last.
    names = {"a": "z", "b": "y", "c": "x"}
    history = History(tuple(replace(e, id=names.get(e.id, e.id)) for e in H.entries))
    same(view(history, SEARCH, ["time_ns"], x, last=last), expected)


@pytest.mark.parametrize(
    ("panels", "expected"),
    [
        pytest.param(
            "over",
            View(
                ("a", "c"),
                ("time_ns",),
                ("query/top10/*", "query/t4/*"),
                (
                    Panel("small", (Series("query/top10/small", 0, 0, (pt(1, 40),)),)),
                    Panel("large", (Series("query/t4/large", 0, 1, (pt(0, 2000), pt(1, 1500))),)),
                ),
            ),
            id="lines",
        ),
        pytest.param(
            "rows",
            View(
                ("a", "c"),
                ("time_ns",),
                SMALL_LARGE,
                (
                    Panel("query/top10/*", (Series("query/top10/small", 0, 0, (pt(1, 40),)),)),
                    Panel(
                        "query/t4/*",
                        (Series("query/t4/large", 0, 1, (pt(0, 2000), pt(1, 1500))),),
                    ),
                ),
            ),
            id="panels",
        ),
    ],
)
def test_view_in_the_order_met(panels: str, expected: View) -> None:
    # docs/spec.md, "The series", step 4: a line's index, and a panel's, is the order in which its
    # first series is met, and not that of its first label: `query/t4/small` has no number here.
    history = H
    for id in ("a", "b", "c"):
        history = with_metric(history, id, "query/t4/small", "time_ns", Metric("n/a"))
    same(view(history, SEARCH, ["time_ns"], "entries", panels=panels), expected)


def test_view_panel_series_in_the_labels_order() -> None:
    # docs/spec.md, "The series", step 5: a panel's series keep the labels' order, and not their
    # lines': in the panel `large`, `query/t4/large` is of line 1 and `query/top10/large` of line 0.
    history = H
    for id in ("a", "b", "c"):
        history = with_metric(history, id, "query/t4/small", "time_ns", Metric("n/a"))
    *before, last = history.entries
    last = replace(
        last, results=(*last.results, make_result("query/top10/large", time_ns=Metric(30)))
    )
    history = History((*before, last))
    expected = View(
        ("a", "c"),
        ("time_ns",),
        ("query/top10/*", "query/t4/*"),
        (
            Panel("small", (Series("query/top10/small", 0, 0, (pt(1, 40),)),)),
            Panel(
                "large",
                (
                    Series("query/t4/large", 0, 1, (pt(0, 2000), pt(1, 1500))),
                    Series("query/top10/large", 0, 0, (pt(1, 30),)),
                ),
            ),
        ),
    )
    same(view(history, SEARCH, ["time_ns"], "entries", panels="over"), expected)


# A pivot table with rows, two of whose labels have lines that read the same with
# `panels = "columns"`: `a` at `b, c` and `a, b` at `c`.
SAME_TEXT_TABLE = """
[[table]]
id = "same"
over = ["b, c", "c"]
over_head = "Text"
columns = [{ head = "Time", key = "k/{row}/{}", metric = "time_ns" }]
rows = [{ key = "a" }, { key = "a, b" }]
"""
SAME_TEXT_LABELS = ("k/a/b, c", "k/a, b/b, c", "k/a/c", "k/a, b/c")


def test_view_line_is_its_parts() -> None:
    # docs/spec.md, "The panels and the lines": a line is its parts and not its text, so two
    # lines whose labels read the same are still two.
    table = read_settings(SAMPLE + SAME_TEXT_TABLE).tables[2]
    history = History(
        (
            entry(
                "a",
                *(
                    make_result(key, time_ns=Metric(i + 1))
                    for i, key in enumerate(SAME_TEXT_LABELS)
                ),
            ),
        )
    )
    expected = View(
        ("a",),
        ("time_ns",),
        ("a, b, c", "a, b, b, c", "a, c", "a, b, c"),
        (
            Panel(
                "k/*/*",
                tuple(Series(key, 0, i, (pt(0, i + 1),)) for i, key in enumerate(SAME_TEXT_LABELS)),
            ),
        ),
    )
    same(view(history, table, ["time_ns"], "entries", panels="columns"), expected)


# The history `B`: one entry, `a`, of the table `pairs`; a metric not given is absent.
B = History(
    (
        entry(
            "a",
            make_result("pairs/whole/a/4", at_most_ratio=Metric(1.5), at_least_ratio=Metric(0.5)),
            make_result("pairs/whole/a/5", at_most_ratio=Metric(2), at_least_ratio=Metric(0.25)),
            make_result("pairs/whole/b/4", at_most_ratio=Metric(1.25), at_least_ratio=Metric(0.5)),
            make_result("pairs/internal/a/4", at_most_ratio=Metric(3)),
        ),
    )
)

RATIOS = ("at_most_ratio", "at_least_ratio")

# The series of the view of `B` along `over`, of each label and metric.
WHOLE_A_MOST = (pt(0, 1.5), pt(1, 2))
WHOLE_A_LEAST = (pt(0, 0.5), pt(1, 0.25))
WHOLE_B_MOST = (pt(0, 1.25),)
WHOLE_B_LEAST = (pt(0, 0.5),)
INTERNAL_A_MOST = (pt(0, 3),)

B_OVER_ROWS = View(
    ("4", "5"),
    RATIOS,
    ("pairs/*/a/*", "pairs/*/b/*"),
    (
        Panel(
            "whole",
            (
                Series("pairs/whole/a/*", 0, 0, WHOLE_A_MOST),
                Series("pairs/whole/a/*", 1, 0, WHOLE_A_LEAST),
                Series("pairs/whole/b/*", 0, 1, WHOLE_B_MOST),
                Series("pairs/whole/b/*", 1, 1, WHOLE_B_LEAST),
            ),
        ),
        Panel("internal", (Series("pairs/internal/a/*", 0, 0, INTERNAL_A_MOST),)),
    ),
)

VIEWS_OF_B = [
    pytest.param(RATIOS, "over", None, "rows", B_OVER_ROWS, id="over-rows"),
    pytest.param(
        RATIOS,
        "over",
        None,
        "columns",
        View(
            ("4", "5"),
            RATIOS,
            ("whole", "internal"),
            (
                Panel(
                    "pairs/*/a/*",
                    (
                        Series("pairs/whole/a/*", 0, 0, WHOLE_A_MOST),
                        Series("pairs/whole/a/*", 1, 0, WHOLE_A_LEAST),
                        Series("pairs/internal/a/*", 0, 1, INTERNAL_A_MOST),
                    ),
                ),
                Panel(
                    "pairs/*/b/*",
                    (
                        Series("pairs/whole/b/*", 0, 0, WHOLE_B_MOST),
                        Series("pairs/whole/b/*", 1, 0, WHOLE_B_LEAST),
                    ),
                ),
            ),
        ),
        id="over-columns",
    ),
    pytest.param(
        RATIOS,
        "over",
        None,
        None,
        View(
            ("4", "5"),
            RATIOS,
            ("pairs/whole/a/*", "pairs/whole/b/*", "pairs/internal/a/*"),
            (
                Panel(
                    None,
                    (
                        Series("pairs/whole/a/*", 0, 0, WHOLE_A_MOST),
                        Series("pairs/whole/a/*", 1, 0, WHOLE_A_LEAST),
                        Series("pairs/whole/b/*", 0, 1, WHOLE_B_MOST),
                        Series("pairs/whole/b/*", 1, 1, WHOLE_B_LEAST),
                        Series("pairs/internal/a/*", 0, 2, INTERNAL_A_MOST),
                    ),
                ),
            ),
        ),
        id="over",
    ),
    pytest.param(
        RATIOS,
        "entries",
        None,
        "columns",
        View(
            ("a",),
            RATIOS,
            ("whole, 4", "internal, 4", "whole, 5"),
            (
                Panel(
                    "pairs/*/a/*",
                    (
                        Series("pairs/whole/a/4", 0, 0, (pt(0, 1.5),)),
                        Series("pairs/whole/a/4", 1, 0, (pt(0, 0.5),)),
                        Series("pairs/internal/a/4", 0, 1, (pt(0, 3),)),
                        Series("pairs/whole/a/5", 0, 2, (pt(0, 2),)),
                        Series("pairs/whole/a/5", 1, 2, (pt(0, 0.25),)),
                    ),
                ),
                Panel(
                    "pairs/*/b/*",
                    (
                        Series("pairs/whole/b/4", 0, 0, (pt(0, 1.25),)),
                        Series("pairs/whole/b/4", 1, 0, (pt(0, 0.5),)),
                    ),
                ),
            ),
        ),
        id="entries-columns",
    ),
    pytest.param(
        RATIOS,
        "entries",
        None,
        "rows",
        View(
            ("a",),
            RATIOS,
            ("pairs/*/a/4", "pairs/*/b/4", "pairs/*/a/5"),
            (
                Panel(
                    "whole",
                    (
                        Series("pairs/whole/a/4", 0, 0, (pt(0, 1.5),)),
                        Series("pairs/whole/a/4", 1, 0, (pt(0, 0.5),)),
                        Series("pairs/whole/b/4", 0, 1, (pt(0, 1.25),)),
                        Series("pairs/whole/b/4", 1, 1, (pt(0, 0.5),)),
                        Series("pairs/whole/a/5", 0, 2, (pt(0, 2),)),
                        Series("pairs/whole/a/5", 1, 2, (pt(0, 0.25),)),
                    ),
                ),
                Panel("internal", (Series("pairs/internal/a/4", 0, 0, (pt(0, 3),)),)),
            ),
        ),
        id="entries-rows",
    ),
    # The panels are in the metrics' order, though the first series met is of the second.
    pytest.param(
        ("at_least_ratio", "at_most_ratio"),
        "entries",
        ["pairs/internal/a/4", "pairs/whole/a/5"],
        "metrics",
        View(
            ("a",),
            ("at_least_ratio", "at_most_ratio"),
            ("pairs/internal/a/4", "pairs/whole/a/5"),
            (
                Panel("at_least_ratio", (Series("pairs/whole/a/5", 0, 1, (pt(0, 0.25),)),)),
                Panel(
                    "at_most_ratio",
                    (
                        Series("pairs/internal/a/4", 1, 0, (pt(0, 3),)),
                        Series("pairs/whole/a/5", 1, 1, (pt(0, 2),)),
                    ),
                ),
            ),
        ),
        id="entries-metrics",
    ),
]


@pytest.mark.parametrize(("metrics", "x", "keys", "panels", "expected"), VIEWS_OF_B)
def test_views_of_b(
    metrics: tuple[str, ...],
    x: str,
    keys: list[str] | None,
    panels: str | None,
    expected: View,
) -> None:
    same(view(B, PAIRS_PAIRS, metrics, x, keys, None, panels), expected)


# The eight labels of `pairs` along the entries, in order.
PAIRS_LABELS = (
    "pairs/whole/a/4",
    "pairs/whole/b/4",
    "pairs/internal/a/4",
    "pairs/internal/b/4",
    "pairs/whole/a/5",
    "pairs/whole/b/5",
    "pairs/internal/a/5",
    "pairs/internal/b/5",
)


def test_view_lines_counted_label_by_label() -> None:
    # docs/spec.md, "The series", step 4: the lines are counted in the order in which their first
    # series is met, label by label, and not as the panels are walked: so `internal, 4`, met in
    # the second panel, comes before `whole, 5`, met in the first.
    history = History(
        (
            entry(
                "a",
                make_result("pairs/whole/a/4", at_most_ratio=Metric(1)),
                make_result("pairs/internal/b/4", at_most_ratio=Metric(2)),
                make_result("pairs/whole/a/5", at_most_ratio=Metric(3)),
            ),
        )
    )
    expected = View(
        ("a",),
        ("at_most_ratio",),
        ("whole, 4", "internal, 4", "whole, 5"),
        (
            Panel(
                "pairs/*/a/*",
                (
                    Series("pairs/whole/a/4", 0, 0, (pt(0, 1),)),
                    Series("pairs/whole/a/5", 0, 2, (pt(0, 3),)),
                ),
            ),
            Panel("pairs/*/b/*", (Series("pairs/internal/b/4", 0, 1, (pt(0, 2),)),)),
        ),
    )
    same(view(history, PAIRS_PAIRS, ["at_most_ratio"], "entries", panels="columns"), expected)


def test_view_checks_no_rule_of_six() -> None:
    history = History(
        (
            entry(
                "a",
                *(
                    make_result(key, at_most_ratio=Metric(i + 1))
                    for i, key in enumerate(PAIRS_LABELS)
                ),
            ),
        )
    )
    expected = View(
        ("a",),
        ("at_most_ratio",),
        PAIRS_LABELS,
        (
            Panel(
                None,
                tuple(Series(key, 0, i, (pt(0, i + 1),)) for i, key in enumerate(PAIRS_LABELS)),
            ),
        ),
    )
    same(view(history, PAIRS_PAIRS, ["at_most_ratio"], "entries"), expected)


def test_view_numbers_are_floats() -> None:
    history = History((entry("a", make_result("query/t4/small", time_ns=Metric(100, 90, 110))),))
    point = view(history, SEARCH, ["time_ns"], "entries").panels[0].series[0].points[0]
    assert point == Point(0, 100.0, 90.0, 110.0)
    assert type(point.value) is float
    assert type(point.low) is float
    assert type(point.high) is float


@pytest.mark.parametrize(
    ("metrics", "unit", "values", "expected"),
    [
        (["time_ns"], None, [999], ("ns", 1.0)),
        (["time_ns"], None, [1000], ("µs", 1000.0)),
        (["time_ns"], None, [-2_500_000], ("ms", 1_000_000.0)),
        (["time_ns"], None, [], ("ns", 1.0)),
        (["peak_bytes"], None, [1_500_000], ("MB", 1_000_000.0)),
        (["time_ns"], "s", [3], ("s", 1_000_000_000.0)),
        (["time_ns"], "s", [5_000_000_000_000], ("s", 1_000_000_000.0)),
        (["instructions"], None, [5_000_000], ("instructions", 1.0)),
        (["instructions"], "ms", [5000], ("ms", 1_000_000.0)),
        (["time_ns"], "MB", [5000], ("MB", 1_000_000.0)),
        (["at_most_ratio", "at_least_ratio"], None, [1.5], ("at_most_ratio, at_least_ratio", 1.0)),
        (["time_ns", "cpu_ns"], None, [1500], ("µs", 1000.0)),
        # At each limit of a unit.
        (["time_ns"], None, [1_000_000_000], ("s", 1_000_000_000.0)),
        (["time_ns"], None, [999_999], ("µs", 1000.0)),
        (["peak_bytes"], None, [999], ("B", 1.0)),
        (["peak_bytes"], None, [1000], ("KB", 1000.0)),
        (["peak_bytes"], None, [2_500_000_000], ("GB", 1_000_000_000.0)),
        (["time_ns"], None, [1_000_000], ("ms", 1_000_000.0)),
        (["peak_bytes"], None, [999_999], ("KB", 1000.0)),
        (["peak_bytes"], None, [1_000_000], ("MB", 1_000_000.0)),
        (["peak_bytes"], None, [1_000_000_000], ("GB", 1_000_000_000.0)),
        # The chart's unit `us` is written with U+00B5.
        (["time_ns"], "us", [5], ("µs", 1000.0)),
        # The kind is the first metric's.
        (["instructions", "time_ns"], None, [5000], ("instructions, time_ns", 1.0)),
        # Three metrics with no unit, each named.
        (
            ["at_most_ratio", "at_least_ratio", "mean_ratio"],
            None,
            [1.5],
            ("at_most_ratio, at_least_ratio, mean_ratio", 1.0),
        ),
        # With no value of 1 or more, the kind's least unit.
        (["time_ns"], None, [0.5], ("ns", 1.0)),
        (["peak_bytes"], None, [0.5], ("B", 1.0)),
        (["peak_bytes"], None, [], ("B", 1.0)),
        # The greatest size of every value: not the first's, the last's or the greatest value's.
        (["time_ns"], None, [5, -2_500_000, 5], ("ms", 1_000_000.0)),
        # The kind is told by the ending with its `_`.
        (["nbytes"], None, [5000], ("nbytes", 1.0)),
        # Any iterable, read once: an iterator made afresh at each run of the test, so that a
        # second run in one process, as mutmut's, is not given one already read.
        (["time_ns"], None, lambda: iter([5, -2_500_000, 5]), ("ms", 1_000_000.0)),
        (["peak_bytes"], None, lambda: iter([]), ("B", 1.0)),
        # A chart's unit of each kind, whatever the values would choose.
        (["time_ns"], "ns", [5_000_000], ("ns", 1.0)),
        (["peak_bytes"], "B", [5_000_000], ("B", 1.0)),
        (["peak_bytes"], "KB", [5], ("KB", 1000.0)),
        (["peak_bytes"], "GB", [5], ("GB", 1_000_000_000.0)),
    ],
)
def test_axis(
    metrics: list[str],
    unit: str | None,
    values: Iterable[float] | Callable[[], Iterator[float]],
    expected: tuple[str, float],
) -> None:
    label, size = axis(metrics, unit, values if isinstance(values, Iterable) else values())
    assert (label, size) == expected
    assert type(size) is float


def times(*lines: str, metric: str = '"time_ns"', base: str = SAMPLE) -> Settings:
    """`base` with `CHART`, the chart `times` of the table `search`, and each line after it.

    `metric` is a TOML value.
    """
    text = changed(CHART, ('metric = "time_ns"', f"metric = {metric}"))
    return read_settings(base + text + "".join(f"{line}\n" for line in lines))


def model_of(settings: Settings, history: History = H) -> ChartModel | None:
    """The model of the settings' one chart."""
    return chart_model(settings, history, settings.charts[0])


T4_SMALL_SERIES = Series("query/t4/small", 0, 0, T4_SMALL)
TOP10_SMALL_SERIES = Series("query/top10/small", 0, 1, TOP10_SMALL)
T4_LARGE_SERIES = Series("query/t4/large", 0, 2, T4_LARGE)
H_LINES = ("query/t4/small", "query/top10/small", "query/t4/large")
LAST_2_SERIES = LAST_2_VIEW.panels[0].series
OVER_SERIES = OVER_VIEW.panels[0].series


def first_series(by: float) -> tuple[Series, ...]:
    """The series of the view of `time_ns` of `H` along the entries, each divided by `by`."""
    return tuple(divided(s, by) for s in (T4_SMALL_SERIES, TOP10_SMALL_SERIES, T4_LARGE_SERIES))


# The panels of the view of `time_ns` of `H` along the entries with `panels = "rows"`, by title.
ROWS_T4 = (Series("query/t4/small", 0, 0, T4_SMALL), Series("query/t4/large", 0, 1, T4_LARGE))
ROWS_TOP10 = (Series("query/top10/small", 0, 0, TOP10_SMALL),)


def rows_model(t4: ModelPanel, top10: ModelPanel, share_y: bool = True) -> ChartModel:
    """A model of `H` with `panels = "rows"`."""
    return model(ABC, SMALL_LARGE, (t4, top10), share_y=share_y)


def rows_panels(
    t4_label: str,
    t4_by: float,
    top10_label: str,
    top10_by: float,
    t4_bands: tuple[tuple[float, float], ...] = (),
    top10_bands: tuple[tuple[float, float], ...] = (),
) -> tuple[ModelPanel, ModelPanel]:
    """The two panels of `panels = "rows"`, each of its label, divisor and bands."""
    return (
        ModelPanel("query/t4/*", t4_label, tuple(divided(s, t4_by) for s in ROWS_T4), t4_bands),
        ModelPanel(
            "query/top10/*",
            top10_label,
            tuple(divided(s, top10_by) for s in ROWS_TOP10),
            top10_bands,
        ),
    )


MODELS_OF_H = [
    # Models of `times` with one panel.
    pytest.param(
        times(),
        model(ABC, H_LINES, one_panel("µs", *first_series(1000))),
        id="as-it-is",
    ),
    pytest.param(
        times('keys = ["query/t4/small"]'),
        model(
            ABC,
            ("query/t4/small",),
            one_panel("ns", Series("query/t4/small", 0, 0, T4_SMALL)),
        ),
        id="keys",
    ),
    pytest.param(
        times("last = 2"),
        model(("b", "c"), H_LINES, one_panel("µs", *(divided(s, 1000) for s in LAST_2_SERIES))),
        id="last",
    ),
    pytest.param(
        times("relative = true"),
        model(
            ABC,
            H_LINES,
            one_panel(
                "relative to the first point",
                Series(
                    "query/t4/small", 0, 0, (pt(0, 1, 0.9, 1.1), pt(1, 1.2), pt(2, 0.8, 0.7, 0.95))
                ),
                Series("query/top10/small", 0, 1, (pt(2, 1),)),
                Series("query/t4/large", 0, 2, (pt(0, 1), pt(2, 0.75))),
            ),
        ),
        id="relative",
    ),
    pytest.param(
        times("relative = true", "last = 2"),
        model(
            ("b", "c"),
            H_LINES,
            one_panel(
                "relative to the first point",
                Series("query/t4/small", 0, 0, (pt(0, 1), pt(1, 80 / 120, 70 / 120, 95 / 120))),
                Series("query/top10/small", 0, 1, (pt(1, 1),)),
                Series("query/t4/large", 0, 2, (pt(1, 1),)),
            ),
        ),
        id="relative-last",
    ),
    pytest.param(
        times('unit = "ms"', "band = [100, 500]"),
        model(
            ABC,
            H_LINES,
            one_panel(
                "ms",
                *first_series(1_000_000),
                bands=((100 / 1_000_000, 500 / 1_000_000),),
            ),
        ),
        id="unit-band",
    ),
    pytest.param(
        times('unit = "MB"'),
        model(ABC, H_LINES, one_panel("MB", *first_series(1_000_000))),
        id="unit-of-size",
    ),
    pytest.param(
        times(metric='"instructions"'),
        model(
            ("c",),
            ("query/t4/small",),
            one_panel("instructions", Series("query/t4/small", 0, 0, (pt(0, 5000),))),
            metrics=("instructions",),
        ),
        id="instructions",
    ),
    pytest.param(
        times('unit = "ms"', metric='"instructions"'),
        model(
            ("c",),
            ("query/t4/small",),
            one_panel("ms", Series("query/t4/small", 0, 0, (pt(0, 0.005),))),
            metrics=("instructions",),
        ),
        id="instructions-unit",
    ),
    pytest.param(
        times(metric='"peak_bytes"'),
        None,
        id="no-model",
    ),
    pytest.param(
        times('x = "over"', 'y_scale = "log"'),
        model(
            SMALL_LARGE,
            ("query/t4/*", "query/top10/*"),
            one_panel("µs", *(divided(s, 1000) for s in OVER_SERIES)),
            x_label="List",
            y_log=True,
        ),
        id="over-log",
    ),
    # The values alone choose the unit: no band and no `high`.
    pytest.param(
        times('keys = ["query/t4/small"]', "band = [100, 5000]"),
        model(
            ABC,
            ("query/t4/small",),
            one_panel("ns", Series("query/t4/small", 0, 0, T4_SMALL), bands=((100.0, 5000.0),)),
        ),
        id="band-chooses-no-unit",
    ),
    pytest.param(
        times('unit = "us"'),
        model(ABC, H_LINES, one_panel("µs", *first_series(1000))),
        id="unit-us",
    ),
    # The metrics and `metric_dashes` are the chart's, though `H` has no `cpu_ns`.
    pytest.param(
        times(metric='["time_ns", "cpu_ns"]'),
        model(
            ABC,
            H_LINES,
            one_panel("µs", *first_series(1000)),
            metrics=("time_ns", "cpu_ns"),
            metric_dashes=True,
        ),
        id="metric-with-no-series",
    ),
    # Models of `times` with `panels = "rows"`.
    pytest.param(
        times('panels = "rows"'),
        rows_model(*rows_panels("µs", 1000, "µs", 1000)),
        id="rows",
    ),
    pytest.param(
        times('panels = "rows"', "share_y = false"),
        rows_model(*rows_panels("µs", 1000, "ns", 1), share_y=False),
        id="rows-not-shared",
    ),
    pytest.param(
        times('panels = "rows"', "share_y = false", 'unit = "ms"'),
        rows_model(*rows_panels("ms", 1_000_000, "ms", 1_000_000), share_y=False),
        id="rows-not-shared-unit",
    ),
    pytest.param(
        times('panels = "rows"', "band = [100, 500]"),
        rows_model(
            *rows_panels("µs", 1000, "µs", 1000, t4_bands=((0.1, 0.5),), top10_bands=((0.1, 0.5),))
        ),
        id="rows-band",
    ),
    pytest.param(
        times(
            'panels = "rows"',
            "share_y = false",
            'band = { "query/top10/small" = [20, 100] }',
        ),
        rows_model(*rows_panels("µs", 1000, "ns", 1, top10_bands=((20.0, 100.0),)), share_y=False),
        id="rows-band-of-a-label",
    ),
    pytest.param(
        times(
            'panels = "rows"',
            'band = { "query/t4/small" = [1000, 3000], "query/t4/large" = [100, 500] }',
        ),
        # The bands in the order met, which is not theirs sorted.
        rows_model(*rows_panels("µs", 1000, "µs", 1000, t4_bands=((1.0, 3.0), (0.1, 0.5)))),
        id="rows-two-bands",
    ),
    pytest.param(
        times('panels = "rows"', "relative = true"),
        rows_model(
            ModelPanel(
                "query/t4/*",
                "relative to the first point",
                (relative(ROWS_T4[0]), relative(ROWS_T4[1])),
                (),
            ),
            ModelPanel(
                "query/top10/*",
                "relative to the first point",
                (Series("query/top10/small", 0, 0, (pt(2, 1),)),),
                (),
            ),
        ),
        id="rows-relative",
    ),
    pytest.param(
        times(
            'panels = "rows"',
            'band = { "query/t4/small" = [100, 500], "query/t4/large" = [100, 500] }',
        ),
        rows_model(*rows_panels("µs", 1000, "µs", 1000, t4_bands=((0.1, 0.5),))),
        id="rows-one-band-once",
    ),
    pytest.param(
        times('panels = "rows"', 'band = { "query/top10/large" = [100, 500] }'),
        # A panel's bands are its series', and `query/top10/large` has none.
        rows_model(*rows_panels("µs", 1000, "µs", 1000)),
        id="rows-band-of-a-label-with-no-series",
    ),
    # A panel for each metric.
    pytest.param(
        times('panels = "metrics"', metric='["time_ns", "instructions"]'),
        model(
            ABC,
            H_LINES,
            (
                ModelPanel("time_ns", "µs", first_series(1000), ()),
                ModelPanel(
                    "instructions",
                    "instructions",
                    (Series("query/t4/small", 1, 0, (pt(2, 5000),)),),
                    (),
                ),
            ),
            metrics=("time_ns", "instructions"),
            share_y=False,
        ),
        id="panels-metrics",
    ),
    pytest.param(
        times('panels = "metrics"', "relative = true", metric='["time_ns", "instructions"]'),
        model(
            ABC,
            H_LINES,
            (
                ModelPanel(
                    "time_ns",
                    "relative to the first point",
                    tuple(relative(s) for s in first_series(1)),
                    (),
                ),
                ModelPanel(
                    "instructions",
                    "relative to the first point",
                    (Series("query/t4/small", 1, 0, (pt(2, 1),)),),
                    (),
                ),
            ),
            metrics=("time_ns", "instructions"),
            share_y=False,
        ),
        id="panels-metrics-relative",
    ),
    # Each panel's unit is chosen by its own points: 5000 of `instructions` would choose `µs`.
    pytest.param(
        times(
            'panels = "metrics"',
            'keys = ["query/t4/small"]',
            metric='["time_ns", "instructions"]',
        ),
        model(
            ABC,
            ("query/t4/small",),
            (
                ModelPanel("time_ns", "ns", (Series("query/t4/small", 0, 0, T4_SMALL),), ()),
                ModelPanel(
                    "instructions",
                    "instructions",
                    (Series("query/t4/small", 1, 0, (pt(2, 5000),)),),
                    (),
                ),
            ),
            metrics=("time_ns", "instructions"),
            share_y=False,
        ),
        id="panels-metrics-own-unit",
    ),
]


@pytest.mark.parametrize(("settings", "expected"), MODELS_OF_H)
def test_models_of_h(settings: Settings, expected: ChartModel | None) -> None:
    same(model_of(settings), expected)


def test_high_chooses_no_unit() -> None:
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(100, 90, 1100))
    expected = model(
        ABC,
        ("query/t4/small",),
        one_panel(
            "ns",
            Series("query/t4/small", 0, 0, (pt(0, 100, 90, 1100), *T4_SMALL[1:])),
        ),
    )
    same(model_of(times('keys = ["query/t4/small"]'), history), expected)


def test_last_leaves_a_value_out_of_the_unit() -> None:
    # The view's points choose the unit, and not the 5000 at `a`, which `last` leaves out.
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(5000))
    expected = model(
        ("b", "c"),
        ("query/t4/small",),
        one_panel("ns", Series("query/t4/small", 0, 0, (pt(0, 120), pt(1, 80, 70, 95)))),
    )
    same(model_of(times('keys = ["query/t4/small"]', "last = 2"), history), expected)


def test_model_of_three_metrics() -> None:
    # docs/spec.md, "The model", step 10: `metric_dashes` is of more than one metric, and not of
    # two; three is the most a chart may have.
    history = with_metric(H, "c", "query/t4/small", "wall_ns", Metric(90))
    t4_small, top10_small, t4_large = first_series(1000)
    expected = model(
        ABC,
        H_LINES,
        one_panel(
            "µs",
            t4_small,
            Series("query/t4/small", 2, 0, (pt(2, 0.09),)),
            top10_small,
            t4_large,
        ),
        metrics=("time_ns", "cpu_ns", "wall_ns"),
        metric_dashes=True,
    )
    same(model_of(times(metric='["time_ns", "cpu_ns", "wall_ns"]'), history), expected)


def test_model_with_metric_dashes() -> None:
    # Two metrics of two kinds and no `panels`, which the settings refuse, given by hand.
    settings = times()
    chart = replace(
        settings.charts[0], metrics=("time_ns", "instructions"), keys=("query/t4/small",)
    )
    expected = model(
        ABC,
        ("query/t4/small",),
        one_panel(
            "µs",
            divided(Series("query/t4/small", 0, 0, T4_SMALL), 1000),
            Series("query/t4/small", 1, 0, (pt(2, 5.0),)),
        ),
        metrics=("time_ns", "instructions"),
        metric_dashes=True,
    )
    same(chart_model(settings, H, chart), expected)


# The history `N`: the sample's table `search` over the texts 10 and 100, with one entry.
N = History(
    (
        entry(
            "a",
            make_result("query/t4/10", time_ns=Metric(5)),
            make_result("query/t4/100", time_ns=Metric(50)),
        ),
    )
)
# The heading holds a backtick, so that an `x_label` stripped of its Markdown is told apart.
LENGTH = "Length (`n`)"
NUMBERED = changed(
    SAMPLE,
    ('over = ["small", "large"]', 'over = ["10", "100"]'),
    ('over_head = "List"', f'over_head = "{LENGTH}"'),
)
HIDDEN_NUMBERED = changed(
    SAMPLE,
    (
        FIRST_TABLE,
        """[[table]]
id = "search"
show = false
over = ["10", "100"]
rows = [
  { key = "query/t4/{}" },
  { key = "query/top10/{}" },
]
""",
    ),
)


def n_model(x_label: str | None, positions: tuple[float, ...] | None, x_log: bool) -> ChartModel:
    """A model of `N` along `over`."""
    return model(
        ("10", "100"),
        ("query/t4/*",),
        one_panel("ns", Series("query/t4/*", 0, 0, (pt(0, 5), pt(1, 50)))),
        x_label=x_label,
        positions=positions,
        x_log=x_log,
    )


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param(times('x = "over"', base=NUMBERED), n_model(LENGTH, None, False), id="as-is"),
        pytest.param(
            times('x = "over"', 'x_scale = "linear"', base=NUMBERED),
            n_model(LENGTH, (10.0, 100.0), False),
            id="linear",
        ),
        pytest.param(
            times('x = "over"', 'x_scale = "log"', base=NUMBERED),
            n_model(LENGTH, (10.0, 100.0), True),
            id="log",
        ),
        pytest.param(
            times('x = "over"', base=HIDDEN_NUMBERED), n_model(None, None, False), id="hidden"
        ),
    ],
)
def test_models_of_n(settings: Settings, expected: ChartModel) -> None:
    same(model_of(settings, N), expected)


def test_positions_of_texts_that_are_not_whole() -> None:
    # docs/spec.md, "The model", step 8: a position is Python's `float` of its x text, which may
    # be any number of "Records", and not only a whole one.
    settings = times(
        'x = "over"',
        'x_scale = "log"',
        base=changed(NUMBERED, ('over = ["10", "100"]', 'over = ["0.5", "1e3"]')),
    )
    history = History(
        (
            entry(
                "a",
                make_result("query/t4/0.5", time_ns=Metric(5)),
                make_result("query/t4/1e3", time_ns=Metric(50)),
            ),
        )
    )
    expected = model(
        ("0.5", "1e3"),
        ("query/t4/*",),
        one_panel("ns", Series("query/t4/*", 0, 0, (pt(0, 5), pt(1, 50)))),
        x_label=LENGTH,
        positions=(0.5, 1000.0),
        x_log=True,
    )
    same(model_of(settings, history), expected)


def bounds(*lines: str) -> Settings:
    """The sample with `pairs` and the chart `bounds` of it, and each line after it."""
    text = changed(
        CHART,
        ('id = "times"', 'id = "bounds"'),
        ('table = "search"', 'table = "pairs"'),
        ('metric = "time_ns"', 'metric = ["at_most_ratio", "at_least_ratio"]'),
    )
    lines = ('x = "over"', 'panels = "rows"', *lines)
    return read_settings(PAIRS + text + "".join(f"{line}\n" for line in lines))


def bounds_model(
    positions: tuple[float, ...] | None,
    whole_bands: tuple[tuple[float, float], ...],
    internal_bands: tuple[tuple[float, float], ...],
) -> ChartModel:
    """The model of the chart `bounds` on `B`."""
    label = "at_most_ratio, at_least_ratio"
    whole, internal = B_OVER_ROWS.panels
    return model(
        ("4", "5"),
        ("pairs/*/a/*", "pairs/*/b/*"),
        (
            ModelPanel("whole", label, whole.series, whole_bands),
            ModelPanel("internal", label, internal.series, internal_bands),
        ),
        metrics=RATIOS,
        x_label="Length",
        positions=positions,
        metric_dashes=True,
    )


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param(bounds(), bounds_model(None, (), ()), id="as-is"),
        pytest.param(bounds('x_scale = "linear"'), bounds_model((4.0, 5.0), (), ()), id="linear"),
        pytest.param(
            bounds("band = [1, 1]"),
            bounds_model(None, ((1.0, 1.0),), ((1.0, 1.0),)),
            id="band",
        ),
        pytest.param(
            bounds('band = { "pairs/internal/a/*" = [1, 2] }'),
            bounds_model(None, (), ((1.0, 2.0),)),
            id="band-of-a-label",
        ),
    ],
)
def test_models_of_b(settings: Settings, expected: ChartModel) -> None:
    same(model_of(settings, B), expected)


def test_band_of_a_label_of_its_second_metric_alone() -> None:
    # docs/spec.md, "The model", step 7: each series of a label has the label's band, and
    # `pairs/internal/b/*` has a series of `at_least_ratio` alone.
    (first,) = B.entries
    history = History(
        (
            replace(
                first,
                results=(
                    *first.results,
                    make_result("pairs/internal/b/4", at_least_ratio=Metric(0.5)),
                ),
            ),
        )
    )
    whole, internal = bounds_model(None, (), ()).panels
    internal = replace(
        internal,
        series=(*internal.series, Series("pairs/internal/b/*", 1, 1, (pt(0, 0.5),))),
        bands=((1.0, 2.0),),
    )
    expected = replace(bounds_model(None, (), ()), panels=(whole, internal))
    same(model_of(bounds('band = { "pairs/internal/b/*" = [1, 2] }'), history), expected)


ZERO = Metric(0, 70, 95)

MODEL_ERRORS = [
    pytest.param(
        times('y_scale = "log"'),
        with_metric(H, "c", "query/t4/small", "time_ns", ZERO),
        "the chart times is log, and time_ns of query/t4/small is 0 at c",
        id="log",
    ),
    pytest.param(
        times('x = "over"', 'y_scale = "log"'),
        with_metric(H, "c", "query/t4/small", "time_ns", ZERO),
        "the chart times is log, and time_ns of query/t4/* is 0 at small",
        id="log-over",
    ),
    pytest.param(
        times("relative = true"),
        with_metric(H, "a", "query/t4/small", "time_ns", Metric(0, 90, 110)),
        "the chart times is relative, and time_ns of query/t4/small is 0 at a",
        id="relative",
    ),
    pytest.param(
        times("relative = true", 'y_scale = "log"'),
        with_metric(H, "a", "query/t4/small", "time_ns", Metric(0, 90, 110)),
        "the chart times is relative, and time_ns of query/t4/small is 0 at a",
        id="relative-before-log",
    ),
    pytest.param(
        times("relative = true"),
        with_metric(H, "a", "query/t4/small", "time_ns", Metric(-1)),
        "the chart times is relative, and time_ns of query/t4/small is -1 at a",
        id="relative-below-0",
    ),
    # The value as `history_value` writes it, not as `str` does.
    pytest.param(
        times('y_scale = "log"'),
        with_metric(H, "c", "query/t4/small", "time_ns", Metric(-0.0)),
        "the chart times is log, and time_ns of query/t4/small is 0 at c",
        id="log-float-minus-0",
    ),
    pytest.param(
        times("relative = true"),
        with_metric(H, "a", "query/t4/small", "time_ns", Metric(-1e-07)),
        "the chart times is relative, and time_ns of query/t4/small is -0.0000001 at a",
        id="relative-float-small",
    ),
    # The log error of a relative chart: the value the history holds, not -0.6.
    pytest.param(
        times("relative = true", 'y_scale = "log"'),
        with_metric(H, "b", "query/t4/small", "time_ns", Metric(-60)),
        "the chart times is log, and time_ns of query/t4/small is -60 at b",
        id="log-of-relative",
    ),
    # Every series is looked at for the error of `relative` before any for the log error, which
    # `query/t4/small`, the first series, has at `c`.
    pytest.param(
        times("relative = true", 'y_scale = "log"'),
        with_metric(
            with_metric(H, "c", "query/t4/small", "time_ns", ZERO),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is relative, and time_ns of query/t4/large is 0 at a",
        id="relative-before-log-of-another-series",
    ),
    # The first of two points not above 0: in the series' order, not the x texts'.
    pytest.param(
        times('y_scale = "log"'),
        with_metric(
            with_metric(H, "c", "query/t4/small", "time_ns", ZERO),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is log, and time_ns of query/t4/small is 0 at c",
        id="log-series-order",
    ),
    # Within a series, in the points' order.
    pytest.param(
        times('y_scale = "log"'),
        with_metric(
            with_metric(H, "c", "query/t4/small", "time_ns", ZERO),
            "b",
            "query/t4/small",
            "time_ns",
            Metric(-1),
        ),
        "the chart times is log, and time_ns of query/t4/small is -1 at b",
        id="log-points-order",
    ),
    # With `panels = "rows"`, in the panels' order: `query/t4/large` is in the first panel.
    pytest.param(
        times('y_scale = "log"'),
        with_metric(
            with_metric(H, "c", "query/top10/small", "time_ns", Metric(0)),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is log, and time_ns of query/top10/small is 0 at c",
        id="log-no-panels",
    ),
    pytest.param(
        times('panels = "rows"', 'y_scale = "log"'),
        with_metric(
            with_metric(H, "c", "query/top10/small", "time_ns", Metric(0)),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is log, and time_ns of query/t4/large is 0 at a",
        id="log-panels-order",
    ),
    pytest.param(
        times("relative = true"),
        with_metric(
            with_metric(H, "c", "query/top10/small", "time_ns", Metric(0)),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is relative, and time_ns of query/top10/small is 0 at c",
        id="relative-no-panels",
    ),
    pytest.param(
        times('panels = "rows"', "relative = true"),
        with_metric(
            with_metric(H, "c", "query/top10/small", "time_ns", Metric(0)),
            "a",
            "query/t4/large",
            "time_ns",
            Metric(0),
        ),
        "the chart times is relative, and time_ns of query/t4/large is 0 at a",
        id="relative-panels-order",
    ),
    # A message names the metric of its series, in a chart of two.
    pytest.param(
        bounds('y_scale = "log"'),
        with_metric(B, "a", "pairs/whole/a/4", "at_least_ratio", Metric(0)),
        "the chart bounds is log, and at_least_ratio of pairs/whole/a/* is 0 at 4",
        id="log-second-metric",
    ),
]


@pytest.mark.parametrize(("settings", "history", "message"), MODEL_ERRORS)
def test_model_errors(settings: Settings, history: History, message: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        model_of(settings, history)
    assert str(error.value) == message


@pytest.mark.parametrize("low", [0, -1])
def test_log_drops_a_bound_not_above_0(low: int) -> None:
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(100, low, 110))
    series = first_series(1000)
    first = replace(series[0], points=(pt(0, 0.1), *series[0].points[1:]))
    expected = model(ABC, H_LINES, one_panel("µs", first, *series[1:]), y_log=True)
    same(model_of(times('y_scale = "log"'), history), expected)


@pytest.mark.parametrize("high", [0, -1])
def test_log_drops_both_bounds_for_a_high_not_above_0(high: int) -> None:
    # docs/spec.md, "The model", step 6: a point whose `low` or `high` is not above 0 loses both.
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(100, 90, high))
    series = first_series(1000)
    first = replace(series[0], points=(pt(0, 0.1), *series[0].points[1:]))
    expected = model(ABC, H_LINES, one_panel("µs", first, *series[1:]), y_log=True)
    same(model_of(times('y_scale = "log"'), history), expected)


@pytest.mark.parametrize("low", [0, -1])
def test_linear_keeps_a_bound_not_above_0(low: int) -> None:
    # docs/spec.md, "The model", step 6: only a log axis drops a bound.
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(100, low, 110))
    series = first_series(1000)
    first = replace(series[0], points=(pt(0, 0.1, low / 1000, 0.11), *series[0].points[1:]))
    expected = model(ABC, H_LINES, one_panel("µs", first, *series[1:]))
    same(model_of(times(), history), expected)


def test_relative_last_value_0() -> None:
    history = with_metric(H, "c", "query/t4/small", "time_ns", ZERO)
    expected = model(
        ABC,
        H_LINES,
        one_panel(
            "relative to the first point",
            Series("query/t4/small", 0, 0, (pt(0, 1, 0.9, 1.1), pt(1, 1.2), pt(2, 0, 0.7, 0.95))),
            Series("query/top10/small", 0, 1, (pt(2, 1),)),
            Series("query/t4/large", 0, 2, (pt(0, 1), pt(2, 0.75))),
        ),
    )
    same(model_of(times("relative = true"), history), expected)


def test_log_value_above_0_below_1() -> None:
    # docs/spec.md, "The model", step 6: only a value not above 0 is the error of a log axis.
    history = with_metric(H, "c", "query/t4/small", "time_ns", Metric(0.5))
    series = first_series(1000)
    first = replace(series[0], points=(*series[0].points[:2], pt(2, 0.0005)))
    expected = model(ABC, H_LINES, one_panel("µs", first, *series[1:]), y_log=True)
    same(model_of(times('y_scale = "log"'), history), expected)


def test_relative_first_value_above_0_below_1() -> None:
    # docs/spec.md, "The model", step 2: only a first point not above 0 is the error of relative.
    history = with_metric(H, "a", "query/t4/small", "time_ns", Metric(0.5))
    expected = model(
        ABC,
        H_LINES,
        one_panel(
            "relative to the first point",
            Series("query/t4/small", 0, 0, (pt(0, 1), pt(1, 240), pt(2, 160, 140, 190))),
            Series("query/top10/small", 0, 1, (pt(2, 1),)),
            Series("query/t4/large", 0, 2, (pt(0, 1), pt(2, 0.75))),
        ),
    )
    same(model_of(times("relative = true"), history), expected)


# The model of docs/spec.md, "The model", and the text whose hash is its hash.
HASHED = model(
    ("a",),
    ("k",),
    one_panel("ns", Series("k", 0, 0, (pt(0, 1.5),))),
)
HASHED_TEXT = (
    '{"drawing":1,"model":{"lines":["k"],"metric_dashes":false,"metrics":["time_ns"],'
    '"panels":[{"bands":[],"label":"ns","series":[{"label":"k","line":0,"metric":0,'
    '"points":[{"high":null,"low":null,"value":1.5,"x":0}]}],"title":null}],'
    '"positions":null,"share_y":true,"x_label":null,"x_log":false,"xs":["a"],"y_log":false}}'
)


def test_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = hashlib.sha256(HASHED_TEXT.encode("utf-8")).hexdigest()
    assert chart_hash(HASHED) == expected
    # The `µ` is written as it is, not escaped (`ensure_ascii=False`).
    micro = replace(HASHED, panels=(replace(HASHED.panels[0], label="µs"),))
    micro_text = HASHED_TEXT.replace('"label":"ns"', '"label":"µs"')
    assert micro_text != HASHED_TEXT
    assert chart_hash(micro) == hashlib.sha256(micro_text.encode("utf-8")).hexdigest()
    panel = HASHED.panels[0]
    others = [
        replace(
            HASHED,
            panels=(replace(panel, series=(Series("k", 0, 0, (pt(0, 2.5),)),)),),
        ),
        replace(HASHED, positions=(1.0,)),
        replace(HASHED, x_label="List"),
        replace(HASHED, metric_dashes=True),
        replace(HASHED, y_log=True),
        replace(HASHED, panels=(replace(panel, bands=((1.0, 2.0),)),)),
        replace(HASHED, share_y=False),
    ]
    hashes = [chart_hash(other) for other in others]
    monkeypatch.setattr("perfhistory.draw.DRAWING", 2)
    hashes.append(chart_hash(HASHED))
    assert expected not in hashes
    assert len(set(hashes)) == len(hashes)


# The property test: a generated history of the sample's four keys, each with two metrics.
FOUR_KEYS = ("query/t4/small", "query/top10/small", "query/t4/large", "query/top10/large")
TWO_METRICS = ("time_ns", "cpu_ns")

# A key's metric in an entry: a number, a text, or absent (None).
values = st.one_of(
    st.none(),
    st.just("n/a"),
    st.integers(min_value=-(10**9), max_value=10**9),
    st.floats(min_value=-1e9, max_value=1e9, allow_nan=False),
)

# A key's two metrics in an entry, each drawn apart.
Cell = tuple[int | float | str | None, int | float | str | None]
cells_of_an_entry = st.lists(st.tuples(values, values), min_size=4, max_size=4)
# An entry of no cell, drawn as often as any other, so that one falls inside the window of `last`.
entries_of_cells = st.one_of(st.just([(None, None)] * 4), cells_of_an_entry)


def generated(cells: list[list[Cell]], ids: list[str]) -> History:
    """A history of an entry for each list of cells, of the id in its place in `ids`, each cell a
    key's `time_ns` and `cpu_ns`."""
    entries: list[Entry] = []
    for i, cell_row in enumerate(cells):
        results = []
        for key, cell in zip(FOUR_KEYS, cell_row, strict=True):
            metrics = {
                name: Metric(value)
                for name, value in zip(TWO_METRICS, cell, strict=True)
                if value is not None
            }
            if metrics:
                results.append(make_result(key, **metrics))
        entries.append(entry(ids[i], *results))
    return History(tuple(entries))


def flat(v: View) -> list[tuple[str, int, tuple[tuple[str, float], ...]]]:
    """The view's series out of their panels, each as its label, metric and points by x text."""
    return sorted(
        (s.label, s.metric, tuple((v.xs[p.x], p.value) for p in s.points))
        for panel in v.panels
        for s in panel.series
    )


def line_of(label: str, panels: str | None) -> str:
    """The label of the line of a label along the entries of `search` (docs/spec.md, "The panels
    and the lines"): with `rows` its over text, with `over` its row's key with `*` for its over
    text, and otherwise the label itself."""
    row, over = label.rsplit("/", 1)
    if panels == "rows":
        return over
    if panels == "over":
        return f"{row}/*"
    return label


def panel_of(label: str, metric: int, panels: str | None) -> str | None:
    """The title of the panel of a label's series along the entries of `search` (docs/spec.md,
    "The panels and the lines"): with `rows` its row's key with `*` for its over text, with `over`
    its over text, with `metrics` its metric's name, and without `panels` None."""
    row, over = label.rsplit("/", 1)
    if panels == "rows":
        return f"{row}/*"
    if panels == "over":
        return over
    if panels == "metrics":
        return TWO_METRICS[metric]
    return None


def one_line(a: str, b: str, panels: str | None) -> bool:
    """Whether two labels along the entries of `search` are one line: with `rows` the same over
    text, with `over` the same row, and otherwise the same label."""
    return line_of(a, panels) == line_of(b, panels)


@given(
    cells=st.lists(entries_of_cells, min_size=1, max_size=5),
    last=st.integers(min_value=1, max_value=6),
    order=st.permutations([f"e{i}" for i in range(5)]),
)
def test_view_holds_every_series(cells: list[list[Cell]], last: int, order: list[str]) -> None:
    # The ids come sorted, reversed or mixed: the x texts are in the history's order.
    history = generated(cells, order)
    numbered = [
        (order[i], key, metric, float(value))
        for i, cell_row in enumerate(cells)
        for key, cell in zip(FOUR_KEYS, cell_row, strict=True)
        for metric, value in enumerate(cell)
        if isinstance(value, int | float)
    ]
    ids = [order[i] for i in range(len(cells)) if any(n[0] == order[i] for n in numbered)]

    whole = view(history, SEARCH, TWO_METRICS, "entries")
    assert whole.xs == tuple(ids)
    whole_points = sorted(
        (whole.xs[p.x], s.label, s.metric, p.value)
        for panel in whole.panels
        for s in panel.series
        for p in s.points
    )
    assert whole_points == sorted(numbered)

    shown = view(history, SEARCH, TWO_METRICS, "entries", last=last)
    kept = ids[-last:]
    assert shown.xs == tuple(kept)
    points = sorted(
        (shown.xs[p.x], s.label, s.metric, p.value)
        for panel in shown.panels
        for s in panel.series
        for p in s.points
    )
    assert points == sorted(n for n in numbered if n[0] in kept)
    # A series that `last` leaves with no point is left out, with its line.
    assert all(panel.series for panel in shown.panels)
    assert all(s.points for panel in shown.panels for s in panel.series)
    shown_lines = {s.line for panel in shown.panels for s in panel.series}
    assert shown_lines == set(range(len(shown.lines)))

    for panels in (None, "rows", "over", "metrics"):
        v = view(history, SEARCH, TWO_METRICS, "entries", panels=panels)
        assert v.xs == whole.xs
        assert flat(v) == flat(whole)
        assert all(panel.series for panel in v.panels)
        used = {s.line for panel in v.panels for s in panel.series}
        assert used == set(range(len(v.lines)))
        every = [s for panel in v.panels for s in panel.series]
        for s in every:
            for t in every:
                assert (s.line == t.line) == one_line(s.label, t.label, panels)
            assert v.lines[s.line] == line_of(s.label, panels)
        # The lines are counted in the order in which their first series is met: label by label,
        # in the table's order, and each label's metrics in order.
        met: list[int] = []
        in_order = sorted(every, key=lambda s: (FOUR_KEYS.index(s.label), s.metric))
        for s in in_order:
            if s.line not in met:
                met.append(s.line)
        assert met == list(range(len(v.lines)))
        # Each series is in the panel of its label's title, and the panels are in the order in
        # which their first series is met, or with `metrics` in the metrics' order.
        for panel in v.panels:
            for s in panel.series:
                assert panel.title == panel_of(s.label, s.metric, panels)
        titles: list[str | None] = []
        for s in in_order:
            title = panel_of(s.label, s.metric, panels)
            if title not in titles:
                titles.append(title)
        if panels == "metrics":
            titles = [name for name in TWO_METRICS if name in titles]
        assert [panel.title for panel in v.panels] == titles
        # A panel's series keep their order: label by label, and each label's metrics in order.
        for panel in v.panels:
            places = [(FOUR_KEYS.index(s.label), s.metric) for s in panel.series]
            assert places == sorted(places)

    # Along `over`, the points are the last entry's numbers, each at the index of its over text,
    # whatever the entries before it hold.
    last_entry = []
    for key, cell in zip(FOUR_KEYS, cells[-1], strict=True):
        row, over = key.rsplit("/", 1)
        for metric, value in enumerate(cell):
            if isinstance(value, int | float):
                last_entry.append((f"{row}/*", metric, SMALL_LARGE.index(over), float(value)))
    for panels in (None, "rows", "metrics"):
        v = view(history, SEARCH, TWO_METRICS, "over", panels=panels)
        assert v.xs == ("small", "large")
        over_points = sorted(
            (s.label, s.metric, p.x, p.value)
            for panel in v.panels
            for s in panel.series
            for p in s.points
        )
        assert over_points == sorted(last_entry)


# The image, checking the charts and the warnings (docs/spec.md, "The image", and "The command",
# "A point outside its band" and "A chart with no point")

IMAGE = "docs/trend/times.svg"

# The sample with its images in a directory outside the page's.
PICTURES = changed(SAMPLE, ('images = "docs/trend"', 'images = "pictures"'))

# `H` with `query/t4/small` of `c` made 0, which a log chart can't draw.
H_C0 = with_metric(H, "c", "query/t4/small", "time_ns", ZERO)

LOG_ERROR = "the chart times is log, and time_ns of query/t4/small is 0 at c"


def hash_line(settings: Settings, history: History) -> bytes:
    """The last line of the image of the settings' one chart, with no line end."""
    m = model_of(settings, history)
    assert m is not None
    return f"<!-- perfhistory:{chart_hash(m)} -->".encode()


def image_bytes(settings: Settings, history: History) -> bytes:
    """The image of the settings' one chart: `draw` of its model, its hash line and `\\n`."""
    m = model_of(settings, history)
    assert m is not None
    return draw.draw(m).encode("utf-8") + hash_line(settings, history) + b"\n"


def every_file(root: Path) -> dict[str, bytes]:
    """Every file under the root, by its path relative to it."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


# A second chart, `alpha`, appended after `times`: of the same table and metric, so that its id
# sorts before `times` and comes after it in the settings' order.
ALPHA = ("", "[[chart]]", 'id = "alpha"', 'table = "search"', 'metric = "time_ns"')
ALPHA_IMAGE = "docs/trend/alpha.svg"


@pytest.mark.parametrize(
    ("settings", "path", "text"),
    [
        pytest.param(times(), IMAGE, "![times](trend/times.svg)", id="the-sample"),
        pytest.param(
            times(base=PICTURES),
            "pictures/times.svg",
            "![times](../pictures/times.svg)",
            id="images-outside-the-pages-directory",
        ),
        pytest.param(times(metric='"peak_bytes"'), IMAGE, "", id="no-model"),
    ],
)
def test_the_path_and_the_text(settings: Settings, path: str, text: str) -> None:
    chart = settings.charts[0]
    assert chart_path(settings, chart) == path
    assert chart_text(settings, H, chart) == text


def test_write_charts(tmp_path: Path) -> None:
    settings = times()
    # the directory is not there, and is made with its parents
    assert write_charts(tmp_path, settings, H) == [IMAGE]
    assert every_file(tmp_path) == {IMAGE: image_bytes(settings, H)}
    # again: nothing is stale, and the image is left as it is
    image = tmp_path / IMAGE
    os.utime(image, ns=(1_000_000_000, 1_000_000_000))
    assert write_charts(tmp_path, settings, H) == []
    assert every_file(tmp_path) == {IMAGE: image_bytes(settings, H)}
    assert image.stat().st_mtime_ns == 1_000_000_000


def test_write_charts_sorted(tmp_path: Path) -> None:
    assert write_charts(tmp_path, times(*ALPHA), H) == [ALPHA_IMAGE, IMAGE]


def test_write_charts_leaves_an_image_that_is_not_stale(tmp_path: Path) -> None:
    # `times` written, then `alpha` added: only `alpha` is stale, and `times` is left as it is
    assert write_charts(tmp_path, times(), H) == [IMAGE]
    image = tmp_path / IMAGE
    os.utime(image, ns=(1_000_000_000, 1_000_000_000))
    settings = times(*ALPHA)
    assert write_charts(tmp_path, settings, H) == [ALPHA_IMAGE]
    assert image.stat().st_mtime_ns == 1_000_000_000
    assert every_file(tmp_path) == {
        ALPHA_IMAGE: image_bytes(times(), H),
        IMAGE: image_bytes(times(), H),
    }


# Each case: the settings, the file's bytes made from the image that would be written and its hash
# line, or None for no file, and whether the image is stale.
STALE = [
    pytest.param(times(), lambda right, line: None, True, id="no-file"),
    pytest.param(
        times(),
        lambda right, line: right.replace(line, b"<!-- perfhistory:" + b"0" * 64 + b" -->"),
        True,
        id="another-hash",
    ),
    # only the last line is compared, and one `\n` at the file's end is dropped, if it has one
    pytest.param(times(), lambda right, line: right, False, id="as-written"),
    pytest.param(
        times(), lambda right, line: b"<svg/>\n" + line, False, id="no-line-end-after-the-hash"
    ),
    pytest.param(
        times(), lambda right, line: b"<svg/>\n" + line + b"\n", False, id="another-drawing"
    ),
    # with no `\n` left, the last line is the whole text
    pytest.param(times(), lambda right, line: line, False, id="the-hash-line-alone"),
    pytest.param(
        times(), lambda right, line: line + b"\n", False, id="the-hash-line-alone-with-a-line-end"
    ),
    pytest.param(times(), lambda right, line: right + b"x\n", True, id="a-line-after-the-hash"),
    pytest.param(
        times(), lambda right, line: right + b"\n", True, id="an-empty-line-after-the-hash"
    ),
    pytest.param(times(), lambda right, line: b"\xff" + right, True, id="not-utf-8"),
    pytest.param(times(), lambda right, line: b"", True, id="empty"),
    # an image is read as it is, and not with universal newlines
    pytest.param(times(), lambda right, line: right[:-1] + b"\r\n", True, id="crlf-after-the-hash"),
    # a chart with no model has no image, and an image it had before is left as it is
    pytest.param(
        times(metric='"peak_bytes"'), lambda right, line: b"<svg/>\n", False, id="no-model"
    ),
    pytest.param(
        times(metric='"peak_bytes"'), lambda right, line: None, False, id="no-model-no-file"
    ),
]


@pytest.mark.parametrize(("settings", "content", "stale"), STALE)
def test_stale_charts(
    tmp_path: Path,
    settings: Settings,
    content: Callable[[bytes, bytes], bytes | None],
    stale: bool,
) -> None:
    data = content(image_bytes(times(), H), hash_line(times(), H))
    if data is not None:
        (tmp_path / "docs/trend").mkdir(parents=True)
        (tmp_path / IMAGE).write_bytes(data)
    before = every_file(tmp_path)
    assert stale_charts(tmp_path, settings, H) == ([IMAGE] if stale else [])
    # finding them writes nothing
    assert every_file(tmp_path) == before


def test_write_charts_of_a_chart_with_no_model(tmp_path: Path) -> None:
    # a chart with no model has no image: nothing is written, nor its directory made
    assert write_charts(tmp_path, times(metric='"peak_bytes"'), H) == []
    assert list(tmp_path.iterdir()) == []


def test_stale_charts_sorted(tmp_path: Path) -> None:
    assert stale_charts(tmp_path, times(*ALPHA), H) == [ALPHA_IMAGE, IMAGE]


def test_a_chart_with_no_model_before_a_stale_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `times` has no model, and so no image; `alpha`, after it, is stale all the same
    settings = times(*ALPHA, metric='"peak_bytes"')
    assert stale_charts(tmp_path, settings, H) == [ALPHA_IMAGE]
    without_matplotlib(monkeypatch)
    with pytest.raises(PerfhistoryError) as error:
        check_charts(tmp_path, settings, H)
    assert str(error.value) == "the chart alpha needs matplotlib; install perfhistory[charts]"
    monkeypatch.undo()
    assert write_charts(tmp_path, settings, H) == [ALPHA_IMAGE]
    assert every_file(tmp_path) == {ALPHA_IMAGE: image_bytes(times(), H)}


def test_a_changed_history(tmp_path: Path) -> None:
    settings = times()
    write_charts(tmp_path, settings, H)
    # a fourth point of `query/t4/small`
    fourth = History((*H.entries, entry("d", make_result("query/t4/small", time_ns=Metric(90)))))
    assert stale_charts(tmp_path, settings, fourth) == [IMAGE]
    assert write_charts(tmp_path, settings, fourth) == [IMAGE]
    assert every_file(tmp_path) == {IMAGE: image_bytes(settings, fourth)}
    assert stale_charts(tmp_path, settings, fourth) == []


# A second chart, `logs`, appended after `times`: of `time_ns` too, on a log axis.
LOGS = ("", "[[chart]]", 'id = "logs"', 'table = "search"', 'metric = "time_ns"', 'y_scale = "log"')

# Each case: the settings, the history, whether the chart's image is written first, whether
# matplotlib is installed, `drawing`, and the error, or None.
CHECKS = [
    pytest.param(times('y_scale = "log"'), H_C0, False, True, True, LOG_ERROR, id="a-models-error"),
    pytest.param(times(), H, False, False, True, NEEDS_MATPLOTLIB, id="needs-matplotlib"),
    pytest.param(times(), H, True, False, True, None, id="not-stale-without-matplotlib"),
    # a chart with no model has no image, and so none that is stale
    pytest.param(
        times(metric='"peak_bytes"'), H, False, False, True, None, id="no-model-without-matplotlib"
    ),
    pytest.param(
        times(*LOGS),
        H_C0,
        False,
        False,
        True,
        "the chart logs is log, and time_ns of query/t4/small is 0 at c",
        id="the-models-error-of-the-second-before-the-firsts-need",
    ),
    # of two models' errors, the first chart's in the settings' order, though `logs` sorts first
    pytest.param(
        times('y_scale = "log"', *LOGS),
        H_C0,
        False,
        True,
        True,
        LOG_ERROR,
        id="two-models-errors-in-the-settings-order",
    ),
    pytest.param(times(), H, False, False, False, None, id="not-drawing-stale"),
    pytest.param(
        times('y_scale = "log"'), H_C0, False, True, False, LOG_ERROR, id="not-drawing-error"
    ),
]


@pytest.mark.parametrize(
    ("settings", "history", "written", "matplotlib", "drawing", "message"), CHECKS
)
def test_check_charts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    history: History,
    written: bool,
    matplotlib: bool,
    drawing: bool,
    message: str | None,
) -> None:
    if written:
        write_charts(tmp_path, settings, history)
    if not matplotlib:
        without_matplotlib(monkeypatch)
    before = every_file(tmp_path)
    if message is None:
        check_charts(tmp_path, settings, history, drawing=drawing)
    else:
        with pytest.raises(PerfhistoryError) as error:
            check_charts(tmp_path, settings, history, drawing=drawing)
        assert str(error.value) == message
    # checking writes nothing
    assert every_file(tmp_path) == before


def test_the_first_stale_chart_in_the_settings_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = times(*ALPHA)
    without_matplotlib(monkeypatch)
    # both stale: `times`, before `alpha` in the settings, though after it sorted
    with pytest.raises(PerfhistoryError) as error:
        check_charts(tmp_path, settings, H)
    assert str(error.value) == NEEDS_MATPLOTLIB
    # `times` written, and `alpha` stale
    (tmp_path / "docs/trend").mkdir(parents=True)
    (tmp_path / IMAGE).write_bytes(image_bytes(times(), H))
    with pytest.raises(PerfhistoryError) as error:
        check_charts(tmp_path, settings, H)
    assert str(error.value) == "the chart alpha needs matplotlib; install perfhistory[charts]"


def counted_models(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replaces `charts.chart_model` by one that gives what it gives and appends the chart's id of
    each call, in the order of the calls, to the list returned."""
    calls: list[str] = []
    made = charts_module.chart_model

    def counting(settings: Settings, history: History, chart: Chart) -> ChartModel | None:
        calls.append(chart.id)
        return made(settings, history, chart)

    monkeypatch.setattr(charts_module, "chart_model", counting)
    return calls


@pytest.mark.parametrize(
    ("written", "matplotlib", "drawing", "message"),
    [
        pytest.param(False, False, True, NEEDS_MATPLOTLIB, id="without-matplotlib"),
        # these two pass when `check_charts` makes the models again only to find the stale ones,
        # and are kept for an implementation that makes them again in another branch
        pytest.param(False, False, False, None, id="not-drawing"),
        pytest.param(False, True, True, None, id="with-matplotlib"),
        # the image of `times` is there, so that its hash is compared with its model
        pytest.param(
            True,
            False,
            True,
            "the chart alpha needs matplotlib; install perfhistory[charts]",
            id="an-image-there-without-matplotlib",
        ),
    ],
)
def test_check_charts_makes_each_model_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    written: bool,
    matplotlib: bool,
    drawing: bool,
    message: str | None,
) -> None:
    settings = times(*ALPHA)
    if written:
        (tmp_path / "docs/trend").mkdir(parents=True)
        (tmp_path / IMAGE).write_bytes(image_bytes(times(), H))
    # otherwise both charts are stale, since the root has no image
    if matplotlib:
        monkeypatch.setattr(draw, "has_matplotlib", lambda: True)
    else:
        without_matplotlib(monkeypatch)
    # the calls are taken after the image is written, which makes a model of its own
    calls = counted_models(monkeypatch)
    if message is None:
        check_charts(tmp_path, settings, H, drawing=drawing)
    else:
        with pytest.raises(PerfhistoryError) as error:
            check_charts(tmp_path, settings, H, drawing=drawing)
        assert str(error.value) == message
    # each chart's model once, in the settings' order
    assert calls == ["times", "alpha"]


def test_divided() -> None:
    series = Series("k", 1, 2, (Point(0, 100.0, 90.0, 110.0), Point(2, 50.0, None, None)))
    assert charts_module.divided(series, 1000.0) == Series(
        "k", 1, 2, (Point(0, 0.1, 0.09, 0.11), Point(2, 0.05, None, None))
    )
    assert charts_module.divided(series, 1.0) == series


def outside(metric: str, label: str, value: str, x: str, chart: str = "times") -> str:
    """The warning of a point outside its band."""
    return f"{metric} of {label} is {value} at {x}, outside the band of the chart {chart}"


# Each outside the band [90, 110], of the chart `times` along the entries of `H`.
OUTSIDE_C = [
    outside("time_ns", "query/t4/small", "80", "c"),
    outside("time_ns", "query/top10/small", "40", "c"),
    outside("time_ns", "query/t4/large", "1500", "c"),
]

# `H` without its entry `c`, and with a fifth entry `d` that has none of the chart's points.
H_TO_B = History(H.entries[:3])
H_D = History((*H.entries, entry("d", make_result("inputs/small", words=Metric(4)))))
# `H` with a fifth entry `d` of `query/t4/small` alone, outside the band [90, 110].
H_D_SMALL = History((*H.entries, entry("d", make_result("query/t4/small", time_ns=Metric(80)))))

WARNINGS = [
    pytest.param(times("band = [90, 110]"), H, OUTSIDE_C, id="band"),
    pytest.param(
        times("band = [80, 1500]"),
        H,
        [outside("time_ns", "query/top10/small", "40", "c")],
        id="a-number-of-the-band-is-inside",
    ),
    pytest.param(
        times("band = [90, 110]"),
        H_TO_B,
        [outside("time_ns", "query/t4/small", "120", "b")],
        id="the-last-x-text-alone",
    ),
    pytest.param(times("band = [90, 110]"), H_D, [], id="an-older-last-x-text"),
    pytest.param(times("band = [90, 110]", 'x = "over"'), H_D, [], id="over-with-no-point"),
    pytest.param(
        times("band = [90, 110]", 'x = "over"'),
        H,
        [
            outside("time_ns", "query/t4/*", "80", "small"),
            outside("time_ns", "query/t4/*", "1500", "large"),
            outside("time_ns", "query/top10/*", "40", "small"),
        ],
        id="over",
    ),
    # the panels in order, and each one's series in order, which is not the lines' order
    pytest.param(
        times("band = [90, 110]", 'panels = "rows"'),
        H,
        [OUTSIDE_C[0], OUTSIDE_C[2], OUTSIDE_C[1]],
        id="panels",
    ),
    pytest.param(times("band = [90, 110]", 'unit = "ms"'), H, OUTSIDE_C, id="unit"),
    pytest.param(
        times('band = { "query/t4/small" = [90, 110] }'),
        H,
        OUTSIDE_C[:1],
        id="a-band-of-a-label",
    ),
    pytest.param(
        bounds('band = { "pairs/whole/a/*" = [1, 2] }'),
        B,
        [
            outside("at_least_ratio", "pairs/whole/a/*", "0.5", "4", "bounds"),
            outside("at_least_ratio", "pairs/whole/a/*", "0.25", "5", "bounds"),
        ],
        id="two-metrics",
    ),
    pytest.param(times("band = [100, 100]"), H, [], id="a-reference-line"),
    pytest.param(bounds("band = [1, 1]"), B, [], id="a-reference-line-of-two-metrics"),
    pytest.param(
        times('band = { "query/t4/small" = [100, 100], "query/top10/small" = [90, 110] }'),
        H,
        [outside("time_ns", "query/top10/small", "40", "c")],
        id="a-reference-line-and-a-band",
    ),
    pytest.param(times(), H, [], id="no-band"),
    # along `over`, each point of a series in order: `small` is inside, and `large` after it is not
    pytest.param(
        times("band = [70, 110]", 'x = "over"'),
        H,
        [
            outside("time_ns", "query/t4/*", "1500", "large"),
            outside("time_ns", "query/top10/*", "40", "small"),
        ],
        id="over-a-point-inside-before-one-outside",
    ),
    # a chart with a band and no model, then one that warns
    pytest.param(
        times("band = [90, 110]", *ALPHA, "band = [90, 110]", metric='"peak_bytes"'),
        H,
        [
            outside("time_ns", "query/t4/small", "80", "c", "alpha"),
            outside("time_ns", "query/top10/small", "40", "c", "alpha"),
            outside("time_ns", "query/t4/large", "1500", "c", "alpha"),
        ],
        id="a-chart-with-no-model-before-one-that-warns",
    ),
    # a chart whose last x text is an older entry's, then one whose last x text is the latest's
    pytest.param(
        times('keys = ["query/t4/large"]', "band = [90, 110]", *ALPHA, "band = [90, 110]"),
        H_D_SMALL,
        [outside("time_ns", "query/t4/small", "80", "d", "alpha")],
        id="an-older-last-x-text-before-a-chart-that-warns",
    ),
    pytest.param(
        times("band = [90, 110]", *ALPHA, "band = [90, 110]"),
        H,
        [
            *OUTSIDE_C,
            outside("time_ns", "query/t4/small", "80", "c", "alpha"),
            outside("time_ns", "query/top10/small", "40", "c", "alpha"),
            outside("time_ns", "query/t4/large", "1500", "c", "alpha"),
        ],
        id="two-charts-in-the-settings-order",
    ),
]


@pytest.mark.parametrize(("settings", "history", "expected"), WARNINGS)
def test_band_warnings(settings: Settings, history: History, expected: list[str]) -> None:
    assert band_warnings(settings, history) == expected


# The side a band warns on (docs/spec.md, "The rules", a chart's `warn`, and "The command", "A
# point outside its band").

# A project of one table, `ops`, of the rows `rows`, with no `over` unless `over` gives one.
OPS = """\
page = "docs/benchmarks.md"

[[source]]
reader = "records"
path = "target/records.tsv"
min_samples = 1

[[table]]
id = "ops"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
"""

ONE_ROW = '{ key = "k", label = ["k"] }'

# The chart `budget` of `ops`, with each line after it.
BUDGET = ("", "[[chart]]", 'id = "budget"', 'table = "ops"', 'metric = "time_ns"')

# The values of a chart's `warn`, with `None` for none given; `warn_line` gives the lines of each.
WARNS: list[str | None] = [None, "outside", "above", "below", "none"]


def warn_line(warn: str | None) -> tuple[str, ...]:
    """The lines that give a chart the `warn`, or none for `None`."""
    return () if warn is None else (f'warn = "{warn}"',)


def ops(*lines: str, rows: str = ONE_ROW, over: str | None = None) -> Settings:
    """`OPS` with its rows and its `over`, then each line after it."""
    text = OPS + f"rows = [{rows}]\n"
    if over is not None:
        text += f'over = {over}\nover_head = "Size"\n'

    return read_settings(text + "".join(f"{line}\n" for line in lines))


def budget(*lines: str) -> Settings:
    """`OPS` of the one key `k`, with the chart `budget` and each line after it."""
    return ops(*BUDGET, *lines)


def side(side: str, value: str, x: str = "e", label: str = "k", chart: str = "budget") -> str:
    """The warning of a point of `time_ns` on the side `side` of its band."""
    return f"time_ns of {label} is {value} at {x}, {side} the band of the chart {chart}"


def latest(value: float) -> History:
    """A history of `k` along the entries: 10 at `o1`, 1000 at `o2` and `value` at `e`.

    The older two are outside the band `[100, 500]` on either side, and are never warned of.
    """
    return History(
        (
            entry("o1", make_result("k", time_ns=Metric(10))),
            entry("o2", make_result("k", time_ns=Metric(1000))),
            entry("e", make_result("k", time_ns=Metric(value))),
        )
    )


# The band `B`: each `warn` and each value of `k` at the latest entry, and the side warned of, or
# None for no warning.
B_SIDES = {
    None: ("outside", None, None, None, "outside"),
    "outside": ("outside", None, None, None, "outside"),
    "above": (None, None, None, None, "above"),
    "below": ("below", None, None, None, None),
    "none": (None, None, None, None, None),
}
B_VALUES = (50, 100, 300, 500, 900)


@pytest.mark.parametrize(
    ("warn", "value", "expected"),
    [
        pytest.param(warn, value, expected, id=f"{warn or 'not-given'}-{value}")
        for warn, sides in B_SIDES.items()
        for value, expected in zip(B_VALUES, sides, strict=True)
    ],
)
def test_band_warnings_by_side(warn: str | None, value: int, expected: str | None) -> None:
    # a band's own numbers are inside it, under every `warn`
    settings = budget("band = [100, 500]", *warn_line(warn))
    assert band_warnings(settings, latest(value)) == (
        [] if expected is None else [side(expected, str(value))]
    )


# `k` along `over`, of the texts `1` to `7`: under the band at `1`, `4` and `6` (60, 20, 80),
# over it at `2`, `5` and `7` (700, 900, 600), and inside it at `3`. On each side the three are in
# neither ascending nor descending order, and the first, the last and the most extreme are three
# points, so a side's warnings are of each of its points in order, and not of the first, the last
# or the most extreme alone, nor in the order of their values.
OVER_SEVEN = History(
    (
        entry(
            "e",
            make_result("k/1", time_ns=Metric(60)),
            make_result("k/2", time_ns=Metric(700)),
            make_result("k/3", time_ns=Metric(300)),
            make_result("k/4", time_ns=Metric(20)),
            make_result("k/5", time_ns=Metric(900)),
            make_result("k/6", time_ns=Metric(80)),
            make_result("k/7", time_ns=Metric(600)),
        ),
    )
)


@pytest.mark.parametrize(
    ("warn", "expected"),
    [
        pytest.param(
            "outside",
            [
                side("outside", "60", "1", "k/*"),
                side("outside", "700", "2", "k/*"),
                side("outside", "20", "4", "k/*"),
                side("outside", "900", "5", "k/*"),
                side("outside", "80", "6", "k/*"),
                side("outside", "600", "7", "k/*"),
            ],
            id="outside",
        ),
        pytest.param(
            "above",
            [
                side("above", "700", "2", "k/*"),
                side("above", "900", "5", "k/*"),
                side("above", "600", "7", "k/*"),
            ],
            id="above",
        ),
        pytest.param(
            "below",
            [
                side("below", "60", "1", "k/*"),
                side("below", "20", "4", "k/*"),
                side("below", "80", "6", "k/*"),
            ],
            id="below",
        ),
        pytest.param("none", [], id="none"),
    ],
)
def test_band_warnings_by_side_along_over(warn: str, expected: list[str]) -> None:
    settings = ops(
        *BUDGET,
        'x = "over"',
        "band = [100, 500]",
        *warn_line(warn),
        rows='{ key = "k/{}", label = ["k"] }',
        over='["1", "2", "3", "4", "5", "6", "7"]',
    )
    assert band_warnings(settings, OVER_SEVEN) == expected


def test_band_warnings_by_side_of_each_label() -> None:
    # `m` at 1000 is under its own band and over `k`'s: only `k` is warned of
    settings = ops(
        *BUDGET,
        'band = { "k" = [100, 500], "m" = [2000, 3000] }',
        'warn = "above"',
        rows='{ key = "k", label = ["k"] }, { key = "m", label = ["m"] }',
    )
    history = History(
        (
            entry(
                "e",
                make_result("k", time_ns=Metric(900)),
                make_result("m", time_ns=Metric(1000)),
            ),
        )
    )
    assert band_warnings(settings, history) == [side("above", "900")]


@pytest.mark.parametrize("warn", WARNS[1:])
@pytest.mark.parametrize("value", [50, 900])
def test_band_warnings_by_side_of_a_reference_line(warn: str, value: int) -> None:
    settings = budget("band = [300, 300]", *warn_line(warn))
    assert band_warnings(settings, latest(value)) == []


def test_band_warnings_by_side_of_two_charts() -> None:
    # the first chart warns of nothing, and the second is still looked at
    settings = budget(
        "band = [100, 500]",
        'warn = "none"',
        *(line.replace('"budget"', '"second"') for line in BUDGET),
        "band = [100, 500]",
        'warn = "above"',
    )
    assert band_warnings(settings, latest(900)) == [side("above", "900", chart="second")]


def test_band_warnings_by_side_of_an_older_last_x_text() -> None:
    # `k`'s last point is at `o`, and the latest entry `e` has none of the chart's points
    settings = budget("band = [100, 500]", 'warn = "above"')
    history = History(
        (
            entry("o", make_result("k", time_ns=Metric(900))),
            entry("e", make_result("other", time_ns=Metric(900))),
        )
    )
    assert band_warnings(settings, history) == []


def test_band_warnings_by_side_of_a_unit() -> None:
    # the band is of the value as the history holds it, in ns, and so is the text
    settings = budget('unit = "us"', "band = [100, 500]", 'warn = "above"')
    assert band_warnings(settings, latest(900)) == [side("above", "900")]


@pytest.mark.parametrize("warn", WARNS[1:])
def test_warn_is_no_part_of_the_model(warn: str) -> None:
    history = latest(900)
    plain = budget("band = [100, 500]")
    warned = budget("band = [100, 500]", *warn_line(warn))
    expected = chart_model(plain, history, plain.charts[0])
    actual = chart_model(warned, history, warned.charts[0])
    assert expected is not None
    assert actual is not None
    same(actual, expected)
    assert chart_hash(actual) == chart_hash(expected)


def test_warn_makes_no_image_stale(tmp_path: Path) -> None:
    history = latest(900)
    plain = budget("band = [100, 500]")
    [path] = write_charts(tmp_path, plain, history)
    image = tmp_path / path
    os.utime(image, ns=(1_000_000_000, 1_000_000_000))
    before = every_file(tmp_path)
    warned = budget("band = [100, 500]", 'warn = "above"')
    assert stale_charts(tmp_path, warned, history) == []
    assert write_charts(tmp_path, warned, history) == []
    assert every_file(tmp_path) == before
    assert image.stat().st_mtime_ns == 1_000_000_000


@pytest.mark.parametrize(
    ("settings", "history", "expected"),
    [
        pytest.param(times(metric='"peak_bytes"'), H, ["times"], id="no-point"),
        pytest.param(times(), H, [], id="a-point"),
        pytest.param(times('x = "over"'), H_D, ["times"], id="over-with-no-point"),
        pytest.param(
            times(*ALPHA[:-1], 'metric = "peak_bytes"', metric='"peak_bytes"'),
            H,
            ["times", "alpha"],
            id="two-in-the-settings-order",
        ),
        pytest.param(
            times(*ALPHA[:-1], 'metric = "peak_bytes"'), H, ["alpha"], id="the-second-alone"
        ),
    ],
)
def test_empty_charts(settings: Settings, history: History, expected: list[str]) -> None:
    assert empty_charts(settings, history) == expected
