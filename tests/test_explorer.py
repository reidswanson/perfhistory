"""Tests of `explorer`, from `docs/spec.md`, "The explorer"."""

import importlib.util
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from support import (
    CHART,
    EXPECTED,
    FIRST_TABLE,
    PAIRS_TABLE,
    PIVOT_ROWS_TABLE,
    PIVOT_TABLE,
    SAMPLE,
    entry,
)
from support import result as make_result

from perfhistory import explorer as explorer_module
from perfhistory.explorer import explorer_data, explorer_page, has_plotly
from perfhistory.history import Entry, History
from perfhistory.records import Metric
from perfhistory.settings import read_settings

TEMPLATE = (Path(__file__).parent.parent / "src/perfhistory/templates/explorer.html").read_text(
    encoding="utf-8"
)

# A stand-in for plotly's script, which holds no marker, no `<` and no `;`.
PLOTLY = "/* plotly */ var Plotly = {}"

SETTINGS = read_settings(SAMPLE)

# The history `H` (four entries, in order; every metric not named is absent).
H = History(
    (
        entry("o", make_result("inputs/small", words=Metric(3))),
        entry(
            "a",
            make_result("query/t4/small", time_ns=Metric(100, 90, 110)),
            make_result("query/t4/large", time_ns=Metric(2000)),
        ),
        entry(
            "b",
            make_result("query/t4/small", time_ns=Metric(120)),
            make_result("query/top10/small", time_ns=Metric("n/a")),
        ),
        entry(
            "c",
            make_result("query/t4/small", time_ns=Metric(80, 70, 95), instructions=Metric(5000)),
            make_result("query/t4/large", time_ns=Metric(1500)),
            make_result("query/top10/small", time_ns=Metric(40)),
        ),
    )
)


def entry_data(id: str, text: str = "t") -> dict[str, object]:
    """An entry of the data, as `tests/support.py`'s `entry` makes it."""
    return {"id": id, "date": "2026-11-27 10:00", "machine": "box", "text": text}


def series_data(
    label: str, x: list[int], y: list[float], low: list[float | None], high: list[float | None]
) -> dict[str, object]:
    """A series of a view of the data."""
    return {"label": label, "x": x, "y": y, "low": low, "high": high}


# The data of `H`, written by hand from docs/spec.md, "The explorer", "Its data": the points' `x`
# are indexes among all four entries, so `a`, `b` and `c` are 1, 2 and 3, and the times are in
# µs, the unit that their greatest value, 2000 ns, chooses.
DATA_OF_H: dict[str, object] = {
    "entries": [entry_data("o"), entry_data("a"), entry_data("b"), entry_data("c")],
    "views": [
        {
            "table": "search",
            "metric": "time_ns",
            "label": "µs",
            "series": [
                series_data(
                    "query/t4/small",
                    [1, 2, 3],
                    [0.1, 0.12, 0.08],
                    [0.09, None, 0.07],
                    [0.11, None, 0.095],
                ),
                series_data("query/top10/small", [3], [0.04], [None], [None]),
                series_data("query/t4/large", [1, 3], [2.0, 1.5], [None, None], [None, None]),
            ],
        },
        {
            "table": "search",
            "metric": "instructions",
            "label": "instructions",
            "series": [series_data("query/t4/small", [3], [5000.0], [None], [None])],
        },
        {
            "table": "inputs",
            "metric": "words",
            "label": "words",
            "series": [series_data("inputs/small", [0], [3.0], [None], [None])],
        },
    ],
}


def assert_data(data: dict[str, object], expected: dict[str, object]) -> None:
    """`data` is `expected`, and is written as it is, so that `3` is not `3.0`.

    `==` takes an `int` for the `float` it equals, and `json.dumps` tells them apart.
    """
    assert data == expected
    assert json.dumps(data) == json.dumps(expected)


def run_python(code: str, cwd: Path) -> str:
    """The standard output of `code` run by this Python in a process of its own."""
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        check=True,
        cwd=cwd,
        encoding="utf-8",
    )
    return done.stdout


def data_line(page: str) -> str:
    """The text after `const DATA = ` in the page, up to the `;` that ends its line."""
    [line] = [line for line in page.split("\n") if line.startswith("const DATA = ")]
    assert line.endswith(";")
    return line.removeprefix("const DATA = ").removesuffix(";")


# Its data (docs/spec.md, "The explorer", "Its data")


def test_data_of_h() -> None:
    """The data of `H`: its four entries, and the three views, each of exactly four members."""
    data = explorer_data(SETTINGS, H)
    assert_data(data, DATA_OF_H)
    assert list(data) == ["entries", "views"]
    views = data["views"]
    assert isinstance(views, list)
    for v in views:
        assert list(v) == ["table", "metric", "label", "series"]


def test_data_of_entries_as_they_are() -> None:
    """Each entry is in the data with its own date, machine and text, in the history's order and
    not that of its dates."""
    dated = [
        ("2026-11-28 09:00", "box", "the inputs"),
        ("2026-11-26 12:30", "laptop", "first search"),
        ("2026-11-29 08:15", "box", "faster small"),
        ("2026-11-27 23:59", "ci", "top 10"),
    ]
    history = History(
        tuple(
            Entry(e.id, date, machine, text, e.results)
            for e, (date, machine, text) in zip(H.entries, dated, strict=True)
        )
    )
    entries = [
        {"id": e.id, "date": date, "machine": machine, "text": text}
        for e, (date, machine, text) in zip(H.entries, dated, strict=True)
    ]
    assert_data(explorer_data(SETTINGS, history), {**DATA_OF_H, "entries": entries})


@pytest.mark.parametrize(
    "lines",
    [
        # Its last entry, a panel for each row, and the unit `ns`, of `query/t4/large` alone.
        pytest.param(
            'keys = ["query/t4/large"]\nlast = 1\npanels = "rows"\nunit = "ns"\n', id="keys"
        ),
        # Each series divided by its first point, on a log axis.
        pytest.param('relative = true\ny_scale = "log"\n', id="relative"),
        # Along the table's `over` texts, from the latest entry.
        pytest.param('x = "over"\n', id="over"),
    ],
)
def test_data_of_h_with_a_chart(lines: str) -> None:
    """A chart of the table changes none of its views: each is along the entries, with no `keys`,
    `last` or `panels`, and its label and numbers are those of a chart of the view alone, with no
    `unit`, not relative and on a linear axis."""
    assert_data(explorer_data(read_settings(SAMPLE + CHART + lines), H), DATA_OF_H)


def test_data_of_h_with_a_log_chart() -> None:
    """A chart of the table on a log axis does not make its view log: a point's bound of 0 is
    kept, where a log axis would drop both of the point's bounds.

    `time_ns` of `query/t4/small` in `c` has the `low` 0.
    """
    a, b, c = H.entries[1:]
    small, large, top10 = c.results
    small = replace(small, metrics={**small.metrics, "time_ns": Metric(80, 0, 95)})
    history = History((H.entries[0], a, b, replace(c, results=(small, large, top10))))
    views = DATA_OF_H["views"]
    assert isinstance(views, list)
    expected: dict[str, object] = {
        **DATA_OF_H,
        "views": [
            {
                "table": "search",
                "metric": "time_ns",
                "label": "µs",
                "series": [
                    series_data(
                        "query/t4/small",
                        [1, 2, 3],
                        [0.1, 0.12, 0.08],
                        [0.09, None, 0.0],
                        [0.11, None, 0.095],
                    ),
                    series_data("query/top10/small", [3], [0.04], [None], [None]),
                    series_data("query/t4/large", [1, 3], [2.0, 1.5], [None, None], [None, None]),
                ],
            },
            *views[1:],
        ],
    }
    settings = read_settings(SAMPLE + CHART + 'y_scale = "log"\n')
    assert_data(explorer_data(settings, history), expected)


@pytest.mark.parametrize(
    "table",
    [
        # A pivot table with no rows: a key for each `over` text and each column, its third
        # column's key, that of its first, passed over.
        pytest.param(PIVOT_TABLE, id="pivot"),
        # A pivot table with rows, whose one column's key holds both `{row}` and `{}`.
        pytest.param(PIVOT_ROWS_TABLE, id="pivot-rows"),
        # The pivot table with its second column's `unit` made `ms`, which `H`'s values do not
        # choose: the view's unit is still `µs`.
        pytest.param(PIVOT_TABLE.replace('unit = "us"', 'unit = "ms"'), id="pivot-unit-ms"),
    ],
)
def test_data_of_h_with_a_pivot_table(table: str) -> None:
    """The sample's first table made a pivot table that stands for the same keys gives the data of
    `H`: along the entries, its labels are `query/t4/small`, `query/top10/small` and
    `query/t4/large`, in that order, each once.

    A column's `unit` is not the view's: the view's label and numbers are those of a chart with
    no `unit`, whose unit its values choose.
    """
    settings = read_settings(SAMPLE.replace(FIRST_TABLE, table))
    assert_data(explorer_data(settings, H), DATA_OF_H)


def test_data_of_an_entry_with_no_point() -> None:
    """Each entry of the history is in the data, one with no point in any view included, and a
    point's `x` is its entry's index among them all.

    An entry `d`, between `o` and `a`, has only a result of `other`, a key no table stands for, so
    the `x` of `search`'s points are one more than in the data of `H`.
    """
    d = entry("d", make_result("other", a_metric=Metric(1)))
    history = History((H.entries[0], d, *H.entries[1:]))
    expected: dict[str, object] = {
        "entries": [
            entry_data("o"),
            entry_data("d"),
            entry_data("a"),
            entry_data("b"),
            entry_data("c"),
        ],
        "views": [
            {
                "table": "search",
                "metric": "time_ns",
                "label": "µs",
                "series": [
                    series_data(
                        "query/t4/small",
                        [2, 3, 4],
                        [0.1, 0.12, 0.08],
                        [0.09, None, 0.07],
                        [0.11, None, 0.095],
                    ),
                    series_data("query/top10/small", [4], [0.04], [None], [None]),
                    series_data("query/t4/large", [2, 4], [2.0, 1.5], [None, None], [None, None]),
                ],
            },
            {
                "table": "search",
                "metric": "instructions",
                "label": "instructions",
                "series": [series_data("query/t4/small", [4], [5000.0], [None], [None])],
            },
            {
                "table": "inputs",
                "metric": "words",
                "label": "words",
                "series": [series_data("inputs/small", [0], [3.0], [None], [None])],
            },
        ],
    }
    assert_data(explorer_data(SETTINGS, history), expected)


@pytest.mark.parametrize(
    ("history", "views"),
    [
        # The result of `other`, a key that no table stands for, has `a_metric` before any key of
        # the table `search` does, and does not count. `c_metric` is first met in `a` as a text,
        # which counts, and is a number only in `b`, after the other two.
        pytest.param(
            History(
                (
                    entry(
                        "a",
                        make_result("other", a_metric=Metric(1)),
                        make_result("query/t4/small", c_metric=Metric("n/a")),
                    ),
                    entry(
                        "b",
                        make_result(
                            "query/t4/small",
                            b_metric=Metric(2),
                            a_metric=Metric(3),
                            c_metric=Metric(4),
                        ),
                    ),
                )
            ),
            [("search", "c_metric"), ("search", "b_metric"), ("search", "a_metric")],
            id="a-text-counts",
        ),
        # The entries in order, and not the labels: `query/t4/small` is the table's first label,
        # and its `y_metric` is met only in the second entry.
        pytest.param(
            History(
                (
                    entry("a", make_result("query/t4/large", x_metric=Metric(1))),
                    entry("b", make_result("query/t4/small", y_metric=Metric(2))),
                )
            ),
            [("search", "x_metric"), ("search", "y_metric")],
            id="entries-first",
        ),
        # An entry's results in their order, and not the table's: `query/t4/small` comes before
        # `query/top10/small` in the table.
        pytest.param(
            History(
                (
                    entry(
                        "a",
                        make_result("query/top10/small", p_metric=Metric(1)),
                        make_result("query/t4/small", q_metric=Metric(2)),
                    ),
                )
            ),
            [("search", "p_metric"), ("search", "q_metric")],
            id="results-in-order",
        ),
        # Each table's metrics in the order of its own keys' results: `y_metric` is met first in
        # `inputs/small`, a key of `inputs` and not of `search`, so `search` has `x_metric` first.
        pytest.param(
            History(
                (
                    entry(
                        "a",
                        make_result("inputs/small", y_metric=Metric(1)),
                        make_result("query/t4/small", x_metric=Metric(2)),
                    ),
                    entry("b", make_result("query/t4/small", y_metric=Metric(3))),
                )
            ),
            [("search", "x_metric"), ("search", "y_metric"), ("inputs", "y_metric")],
            id="each-table-its-own",
        ),
    ],
)
def test_metrics_in_the_order_met(history: History, views: list[tuple[str, str]]) -> None:
    """A table's metrics are in the order they are first met, reading the history's entries in
    order, each entry's results in order and each result's metrics in order, a result counting
    when its key is one the table stands for."""
    data = explorer_data(SETTINGS, history)
    data_views = data["views"]
    assert isinstance(data_views, list)
    assert [(v["table"], v["metric"]) for v in data_views] == views


def test_views_of_a_pivot_table() -> None:
    """A pivot table's views have a series for each key that a row and a column stand for, in
    the table's order: along the entries, each `over` text, each row and each column.

    Its eight keys are in the history in another order, so that the order of the series is the
    table's alone. A bound that the history holds as an `int`, as `pairs/whole/b/4`'s, is a
    `float` in the data, though no unit divides it. `at_least_ratio`, which no column shows, has
    a view. `pairs/whole/a/6`, at no `over` text of the table, counts for nothing: its
    `at_most_ratio`, met before any other metric, does not put `at_most_ratio` first, and its
    `x_metric` has no view.
    """
    settings = read_settings(SAMPLE + PAIRS_TABLE)
    history = History(
        (
            entry(
                "a",
                make_result("pairs/whole/a/6", at_most_ratio=Metric(7), x_metric=Metric(9)),
                make_result(
                    "pairs/internal/b/5", at_least_ratio=Metric(0.5), at_most_ratio=Metric(1)
                ),
                make_result("pairs/whole/b/5", at_most_ratio=Metric(9)),
                make_result("pairs/whole/a/4", at_most_ratio=Metric(2)),
            ),
            entry(
                "b",
                make_result("pairs/internal/a/5", at_most_ratio=Metric(4)),
                make_result("pairs/internal/a/4", at_most_ratio=Metric(8)),
                make_result("pairs/whole/b/4", at_most_ratio=Metric(3, 2, 4)),
                make_result("pairs/whole/a/5", at_most_ratio=Metric(5)),
                make_result("pairs/internal/b/4", at_most_ratio=Metric(6)),
            ),
        )
    )
    expected: dict[str, object] = {
        "entries": [entry_data("a"), entry_data("b")],
        "views": [
            {
                "table": "pairs",
                "metric": "at_least_ratio",
                "label": "at_least_ratio",
                "series": [series_data("pairs/internal/b/5", [0], [0.5], [None], [None])],
            },
            {
                "table": "pairs",
                "metric": "at_most_ratio",
                "label": "at_most_ratio",
                "series": [
                    series_data("pairs/whole/a/4", [0], [2.0], [None], [None]),
                    series_data("pairs/whole/b/4", [1], [3.0], [2.0], [4.0]),
                    series_data("pairs/internal/a/4", [1], [8.0], [None], [None]),
                    series_data("pairs/internal/b/4", [1], [6.0], [None], [None]),
                    series_data("pairs/whole/a/5", [1], [5.0], [None], [None]),
                    series_data("pairs/whole/b/5", [0], [9.0], [None], [None]),
                    series_data("pairs/internal/a/5", [1], [4.0], [None], [None]),
                    series_data("pairs/internal/b/5", [0], [1.0], [None], [None]),
                ],
            },
        ],
    }
    assert_data(explorer_data(settings, history), expected)


def test_data_of_no_entry() -> None:
    """A history of no entry has no entries and no views."""
    assert explorer_data(SETTINGS, History(())) == {"entries": [], "views": []}


def test_view_with_no_series_left_out() -> None:
    """A metric of a table's key whose every value is a text has a view of no series, left out.

    `peak_bytes` of `query/t4/large` in `c`, the text `n/a`, adds no view to the data of `H`.
    """
    a, b, c = H.entries[1:]
    small, large, top10 = c.results
    large = replace(large, metrics={**large.metrics, "peak_bytes": Metric("n/a")})
    history = History((H.entries[0], a, b, replace(c, results=(small, large, top10))))
    assert_data(explorer_data(SETTINGS, history), DATA_OF_H)


def test_view_with_no_series_before_others() -> None:
    """A view of no series is left out, and the table's views after it are kept.

    `peak_bytes` of `query/t4/small` in `a`, the text `n/a`, before its `time_ns`, is the first
    metric of `search` met, and its view, of no series, is left out of the data of `H`.
    """
    a, b, c = H.entries[1:]
    small, large = a.results
    small = replace(small, metrics={"peak_bytes": Metric("n/a"), **small.metrics})
    history = History((H.entries[0], replace(a, results=(small, large)), b, c))
    assert_data(explorer_data(SETTINGS, history), DATA_OF_H)


@pytest.mark.parametrize(
    ("metric", "peak"),
    [
        # 2,500,000 bytes, in MB.
        pytest.param(
            Metric(2_500_000),
            {
                "table": "search",
                "metric": "peak_bytes",
                "label": "MB",
                "series": [series_data("query/t4/large", [3], [2.5], [None], [None])],
            },
            id="MB",
        ),
        # 900,000 bytes, in KB, though its `high`, 1,100,000, would choose MB: the values alone
        # choose the unit.
        pytest.param(
            Metric(900_000, 800_000, 1_100_000),
            {
                "table": "search",
                "metric": "peak_bytes",
                "label": "KB",
                "series": [series_data("query/t4/large", [3], [900.0], [800.0], [1100.0])],
            },
            id="KB",
        ),
    ],
)
def test_view_of_a_size(metric: Metric, peak: dict[str, object]) -> None:
    """A size is in the unit that its greatest value chooses, as a time is.

    `peak_bytes` of `query/t4/large` in `c` adds a view of `search` after `instructions`.
    """
    a, b, c = H.entries[1:]
    small, large, top10 = c.results
    large = replace(large, metrics={**large.metrics, "peak_bytes": metric})
    history = History((H.entries[0], a, b, replace(c, results=(small, large, top10))))
    views = DATA_OF_H["views"]
    assert isinstance(views, list)
    expected = {**DATA_OF_H, "views": [*views[:2], peak, views[2]]}
    assert_data(explorer_data(SETTINGS, history), expected)


# Its page (docs/spec.md, "The explorer", "Its page")


def test_page_of_h() -> None:
    """The page of the data of `H` is `tests/expected/explorer.html`, byte for byte."""
    expected = (EXPECTED / "explorer.html").read_bytes()
    assert explorer_page(DATA_OF_H, PLOTLY).encode() == expected


def test_page_escapes_each_less_than() -> None:
    """Each `<` of the data is `\\u003c`, so nothing in it ends its script or opens a comment.

    A `<` is in an entry's text, and in a view's table, metric and label and a series' label.
    A `>` and a `&` are as they are. The data still reads back as it was given.
    """
    data: dict[str, object] = {
        "entries": [entry_data("a", "</script><!--<script> & &amp;")],
        "views": [
            {
                "table": "t</script>",
                "metric": "m<!--",
                "label": "<b>",
                "series": [series_data("k</script>", [0], [1.0], [None], [None])],
            }
        ],
    }
    page = explorer_page(data, PLOTLY)
    assert "\\u003c/script>\\u003c!--\\u003cscript> & &amp;" in page
    assert page.count("</script>") == 2
    assert "<!--" not in page
    assert "<" not in data_line(page)
    assert json.loads(data_line(page)) == data


def test_page_in_one_pass() -> None:
    """A script that holds `{data}` and a `<`, and data that holds `{plotly}`, are each as they
    are: the script's `<` is not escaped as the data's is."""
    script = "var marker = '{data}'; if (1 < 2) {}"
    data: dict[str, object] = {"entries": [entry_data("a", "{plotly}")], "views": []}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    before, _, rest = TEMPLATE.partition("{plotly}")
    middle, _, after = rest.partition("{data}")
    assert explorer_page(data, script) == before + script + middle + text + after


# Its import (docs/spec.md, "The explorer"; the extra `perfhistory[charts]`)


def test_has_plotly(monkeypatch: pytest.MonkeyPatch) -> None:
    """`has_plotly` is `True` here, and `False` where plotly's module is not found."""
    assert has_plotly() is True

    # `importlib.util.find_spec` gives `None` for a module whose entry in `sys.modules` is `None`,
    # however `explorer.py` imports `find_spec`.
    monkeypatch.setitem(sys.modules, "plotly", None)
    assert importlib.util.find_spec("plotly") is None
    assert explorer_module.has_plotly() is False


def test_has_plotly_in_another_process(tmp_path: Path) -> None:
    """In another process, which has not imported plotly, `has_plotly` is `True`.

    The call leaves `plotly` unimported.
    """
    code = (
        "import sys\n"
        "from perfhistory.explorer import has_plotly\n"
        "print(has_plotly())\n"
        "print('plotly' in sys.modules)\n"
    )
    assert run_python(code, cwd=tmp_path) == "True\nFalse\n"


def test_no_import_without_the_extra(tmp_path: Path) -> None:
    """Importing `perfhistory.explorer` and `perfhistory.cli` imports neither plotly nor
    matplotlib."""
    code = (
        "import sys\n"
        "import perfhistory.explorer\n"
        "import perfhistory.cli\n"
        "print('plotly' in sys.modules)\n"
        "print('matplotlib' in sys.modules)\n"
    )
    assert run_python(code, cwd=tmp_path) == "False\nFalse\n"
