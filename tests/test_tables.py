"""Tests of `tables`, from `docs/spec.md`, "The tables" and "Formats", and the plan's sample."""

from dataclasses import replace
from pathlib import Path

import pytest

from perfhistory.collect import Result, collect
from perfhistory.errors import PerfhistoryError
from perfhistory.formats import slug
from perfhistory.records import Metric
from perfhistory.settings import Column, Row, Settings, Table, load_settings, read_settings
from perfhistory.tables import render_table

SAMPLE_ROOT = Path(__file__).parent / "sample"
SAMPLE = (SAMPLE_ROOT / "perfhistory.toml").read_text(encoding="utf-8")

# The sample's first table, as its settings give it, for `changed`.
FIRST_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Instructions", metric = "instructions", format = "count" },
  { head = "Peak", metric = "peak_bytes" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
  { key = "query/top10/{}", label = ["`top(10)`"] },
]
"""

# The plan's pivot file: the sample's with its first table made this one.
PIVOT_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
columns = [
  { head = "Threshold 4", key = "query/t4/{}", metric = "time_ns" },
  { head = "`top(10)`", key = "query/top10/{}", metric = "time_ns", format = "duration", unit = "us" },
  { head = "Trend", key = "query/t4/{}", metric = "time_ns", format = "trend" },
]
"""

# The plan's pivot file with rows.
PIVOT_ROWS_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },
]
rows = [
  { key = "t4", label = ["threshold 4"] },
  { key = "top10", label = ["`top(10)`"] },
]
"""

SAMPLE_HEAD = (
    "| List | Search | Time | 95% interval | Instructions | Peak | Trend |\n"
    "|---|---|---:|---:|---:|---:|---|\n"
)


def changed(table: str) -> Settings:
    """The sample's settings with its first table replaced by `table`."""
    assert SAMPLE.count(FIRST_TABLE) == 1
    return read_settings(SAMPLE.replace(FIRST_TABLE, table))


def link(key: str, metric: str) -> str:
    """The cell of a trend image, as the sample's page links it."""
    return f"![trend](trend/{slug(key)}.{metric}.svg)"


def no_trend(key: str, metric: str) -> str:
    """A `trend_cell` for a table that has no trend column, which fails if it is called."""
    raise AssertionError(f"trend_cell called with {key} and {metric}")


def results(root: Path, settings: Settings) -> list[Result]:
    """The sample's results for the baseline `first`, collected with these settings."""
    return collect(root, settings, "first", lambda _: None)


def table(*columns: Column, rows: tuple[Row, ...] = ()) -> Table:
    """A shown table made by hand, with no over and no labels."""
    return Table("t", True, None, None, (), columns, rows)


def column(head: str, metric: str, format: str | None = None, key: str | None = None) -> Column:
    """A column made by hand, with no unit."""
    return Column(head, metric, format, None, key)


def test_the_table_of_the_sample(sample: Path) -> None:
    settings = load_settings(sample)
    assert render_table(settings.tables[0], results(sample, settings), link) == SAMPLE_HEAD + (
        "| `small` | threshold 4 | 336 ns | 330 ns–343 ns | 2,049,880 | 455 KB | ![trend](trend/query-t4-small.time_ns.svg) |\n"
        "| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  | ![trend](trend/query-top10-small.time_ns.svg) |\n"
        "| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB | ![trend](trend/query-t4-large.time_ns.svg) |\n"
    )


def test_a_key_is_looked_up_in_any_section(sample: Path) -> None:
    # `docs/spec.md`, "The page": each row's key is looked up among all of the results, so a key
    # recorded under another section, as one moved to another table since, still shows
    settings = load_settings(sample)
    found = [replace(r, section="other") for r in results(sample, settings)]
    assert render_table(settings.tables[0], found, link) == SAMPLE_HEAD + (
        "| `small` | threshold 4 | 336 ns | 330 ns–343 ns | 2,049,880 | 455 KB | ![trend](trend/query-t4-small.time_ns.svg) |\n"
        "| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  | ![trend](trend/query-top10-small.time_ns.svg) |\n"
        "| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB | ![trend](trend/query-t4-large.time_ns.svg) |\n"
    )


def test_a_trend_cell_whatever_the_result(sample: Path) -> None:
    # a trend cell is `trend_cell`'s, whether or not the result has the column's metric:
    # `query/top10/small` has no `instructions`
    trend = '  { head = "Trend", metric = "time_ns", format = "trend" },\n'
    counts = '  { head = "Counts", metric = "instructions", format = "trend" },\n'
    settings = changed(FIRST_TABLE.replace(trend, trend + counts))
    assert render_table(settings.tables[0], results(sample, settings), link) == (
        "| List | Search | Time | 95% interval | Instructions | Peak | Trend | Counts |\n"
        "|---|---|---:|---:|---:|---:|---|---|\n"
        "| `small` | threshold 4 | 336 ns | 330 ns–343 ns | 2,049,880 | 455 KB | ![trend](trend/query-t4-small.time_ns.svg) | ![trend](trend/query-t4-small.instructions.svg) |\n"
        "| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  | ![trend](trend/query-top10-small.time_ns.svg) | ![trend](trend/query-top10-small.instructions.svg) |\n"
        "| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB | ![trend](trend/query-t4-large.time_ns.svg) | ![trend](trend/query-t4-large.instructions.svg) |\n"
    )
    # and whether or not the key has a result: in the pivot file, the row `large` is shown by
    # `query/top10/large`, and its trend cell is that of `query/t4/large`, which has none
    settings = changed(PIVOT_TABLE)
    found = [r for r in results(sample, settings) if r.key != "query/t4/large"]
    found.append(Result("search", "query/top10/large", {"time_ns": Metric(2000)}))
    assert render_table(settings.tables[0], found, link) == (
        "| List | Threshold 4 | `top(10)` | Trend |\n"
        "|---|---:|---:|---|\n"
        "| `small` | 336 ns | 1.35 µs | ![trend](trend/query-t4-small.time_ns.svg) |\n"
        "| `large` |  | 2 µs | ![trend](trend/query-t4-large.time_ns.svg) |\n"
    )


def test_the_pivot_table(sample: Path) -> None:
    settings = changed(PIVOT_TABLE)
    found = results(sample, settings)
    head = "| List | Threshold 4 | `top(10)` | Trend |\n|---|---:|---:|---|\n"
    small = "| `small` | 336 ns | 1.35 µs | ![trend](trend/query-t4-small.time_ns.svg) |\n"
    # `query/top10/large` has no result, and its cell is empty; the unit `us` is drawn `µs`
    assert render_table(settings.tables[0], found, link) == head + small + (
        "| `large` | 25.1 ms |  | ![trend](trend/query-t4-large.time_ns.svg) |\n"
    )
    # with `query/t4/large` taken away too, none of the row's keys has a result, its trend's
    # among them, and the row is not shown
    fewer = [r for r in found if r.key != "query/t4/large"]
    assert render_table(settings.tables[0], fewer, link) == head + small


def test_the_pivot_table_with_rows(sample: Path) -> None:
    settings = changed(PIVOT_ROWS_TABLE)
    # the sample's first three columns; `large` has no result for `top10`
    assert render_table(settings.tables[0], results(sample, settings), no_trend) == (
        "| List | Search | Time |\n"
        "|---|---|---:|\n"
        "| `small` | threshold 4 | 336 ns |\n"
        "| `small` | `top(10)` | 1.35 µs |\n"
        "| `large` | threshold 4 | 25.1 ms |\n"
    )


def test_a_trend_cell_in_a_pivot_table_with_rows(sample: Path) -> None:
    # each row's trend cell is of the column's key with its `{row}` and its `{}` replaced
    time = '  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },\n'
    trend = '  { head = "Trend", key = "query/{row}/{}", metric = "time_ns", format = "trend" },\n'
    assert PIVOT_ROWS_TABLE.count(time) == 1
    settings = changed(PIVOT_ROWS_TABLE.replace(time, time + trend))
    assert render_table(settings.tables[0], results(sample, settings), link) == (
        "| List | Search | Time | Trend |\n"
        "|---|---|---:|---|\n"
        "| `small` | threshold 4 | 336 ns | ![trend](trend/query-t4-small.time_ns.svg) |\n"
        "| `small` | `top(10)` | 1.35 µs | ![trend](trend/query-top10-small.time_ns.svg) |\n"
        "| `large` | threshold 4 | 25.1 ms | ![trend](trend/query-t4-large.time_ns.svg) |\n"
    )


def test_a_pivot_table_with_no_over() -> None:
    pivot = table(
        column("Small", "time_ns", key="query/t4/small"),
        column("Large", "time_ns", key="query/t4/large"),
    )
    found = [
        Result("t", "query/t4/small", {"time_ns": Metric(336)}),
        Result("t", "query/t4/large", {"time_ns": Metric(25100000)}),
    ]
    assert render_table(pivot, found, no_trend) == (
        "| Small | Large |\n|---:|---:|\n| 336 ns | 25.1 ms |\n"
    )


def test_a_table_with_no_over_and_no_labels() -> None:
    plain = table(column("Time", "time_ns"), rows=(Row("a", ()), Row("b", ())))
    found = [
        Result("t", "a", {"time_ns": Metric(336)}),
        Result("t", "b", {"time_ns": Metric(1354)}),
    ]
    assert render_table(plain, found, no_trend) == ("| Time |\n|---:|\n| 336 ns |\n| 1.35 µs |\n")


def test_a_key_with_no_result_has_no_row(sample: Path) -> None:
    settings = load_settings(sample)
    assert render_table(settings.tables[0], [], link) == SAMPLE_HEAD
    # one key with a result, and the others none
    found = [Result("search", "query/top10/small", {"time_ns": Metric(1354)})]
    assert render_table(settings.tables[0], found, link) == SAMPLE_HEAD + (
        "| `small` | `top(10)` | 1.35 µs |  |  |  | ![trend](trend/query-top10-small.time_ns.svg) |\n"
    )


def test_the_line_under_the_header() -> None:
    formats = [
        "duration",
        "interval",
        "bytes",
        "count",
        "number",
        "percent",
        "ratio",
        "rate",
        "text",
        "code",
        "trend",
        None,
    ]
    every = Table(
        "t",
        True,
        ("x",),
        "Over",
        ("Label",),
        tuple(column(str(f), "m", f) for f in formats),
        (Row("k/{}", ("l",)),),
    )
    assert render_table(every, [], no_trend) == (
        "| Over | Label | duration | interval | bytes | count | number | percent | ratio | rate"
        " | text | code | trend | None |\n"
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|\n"
    )


def test_an_empty_cell_leaves_two_spaces() -> None:
    two = table(column("Time", "time_ns"), column("Peak", "peak_bytes"), rows=(Row("k", ()),))
    found = [Result("t", "k", {"peak_bytes": Metric(455000)})]
    assert render_table(two, found, no_trend) == ("| Time | Peak |\n|---:|---:|\n|  | 455 KB |\n")
    found = [Result("t", "k", {"time_ns": Metric(336)})]
    assert render_table(two, found, no_trend) == ("| Time | Peak |\n|---:|---:|\n| 336 ns |  |\n")


def test_a_column_s_unit() -> None:
    # docs/spec.md, "Formats": with a unit, the time is drawn in it whatever its size
    ms = table(Column("Time", "time_ns", "duration", "ms", None), rows=(Row("k", ()),))
    found = [Result("t", "k", {"time_ns": Metric(35800)})]
    assert render_table(ms, found, no_trend) == "| Time |\n|---:|\n| 0.0358 ms |\n"


NUMERIC = ["duration", "interval", "bytes", "count", "number", "percent", "ratio", "rate"]


@pytest.mark.parametrize("format", NUMERIC)
def test_a_text_under_a_numeric_format(format: str) -> None:
    numeric = table(column("Speed", "time_ns", format), rows=(Row("query/t4", ()),))
    found = [Result("t", "query/t4", {"time_ns": Metric("fast")})]
    with pytest.raises(PerfhistoryError) as error:
        render_table(numeric, found, no_trend)
    assert str(error.value) == f"query/t4: time_ns is text, and the column Speed is {format}"


def test_a_text_under_a_numeric_format_in_a_pivot_table(sample: Path) -> None:
    # the error names the column's key with its `{}` replaced
    settings = changed(PIVOT_TABLE)
    found = [
        Result("search", "query/t4/small", {"time_ns": Metric(336)}),
        Result("search", "query/top10/small", {"time_ns": Metric("fast")}),
    ]
    with pytest.raises(PerfhistoryError) as error:
        render_table(settings.tables[0], found, link)
    assert (
        str(error.value)
        == "query/top10/small: time_ns is text, and the column `top(10)` is duration"
    )


def test_a_text_under_any_other_format_is_no_error() -> None:
    other = table(
        column("None", "time_ns"),
        column("Text", "time_ns", "text"),
        column("Code", "time_ns", "code"),
        column("Trend", "time_ns", "trend"),
        rows=(Row("query/t4", ()),),
    )
    found = [Result("t", "query/t4", {"time_ns": Metric("fast")})]
    assert render_table(other, found, lambda key, metric: f"{key} {metric}") == (
        "| None | Text | Code | Trend |\n"
        "|---:|---|---|---|\n"
        "| fast | fast | `fast` | query/t4 time_ns |\n"
    )
