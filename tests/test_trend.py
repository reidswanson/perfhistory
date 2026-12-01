"""Tests of `trend`, from `docs/spec.md`, "The trends", and the plan's sample project."""

from dataclasses import replace
from pathlib import Path

from perfhistory.collect import Result, collect
from perfhistory.history import Entry, History
from perfhistory.records import Metric
from perfhistory.settings import Settings, load_settings, read_settings
from perfhistory.trend import (
    stale_trends,
    trend_cell,
    trend_link,
    trend_path,
    trend_svg,
    write_trends,
)

EXPECTED = Path(__file__).parent / "expected"
SAMPLE_ROOT = Path(__file__).parent / "sample"
SAMPLE = (SAMPLE_ROOT / "perfhistory.toml").read_text(encoding="utf-8")

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="20" viewBox="0 0 80 20">'
END = "</svg>\n"

THREE = [
    "docs/trend/query-t4-large.time_ns.svg",
    "docs/trend/query-t4-small.time_ns.svg",
    "docs/trend/query-top10-small.time_ns.svg",
]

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

# The plan's pivot file with rows, given a trend column of its one key.
PIVOT_ROWS_TABLE = """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },
  { head = "Trend", key = "query/{row}/{}", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "t4", label = ["threshold 4"] },
  { key = "top10", label = ["`top(10)`"] },
]
"""

# A plain table with no `over`, whose rows are two of the sample's keys.
PLAIN_TABLE = """[[table]]
id = "search"
columns = [
  { head = "Time", metric = "time_ns" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "query/t4/small" },
  { key = "query/t4/large" },
]
"""

TREND_COLUMN = '  { head = "Trend", metric = "time_ns", format = "trend" },\n'


def changed(old: str, new: str) -> Settings:
    """The sample's settings with `old`, found once, replaced by `new`."""
    assert SAMPLE.count(old) == 1
    return read_settings(SAMPLE.replace(old, new))


def pivot() -> Settings:
    """The settings of the plan's pivot file, whose table has no rows."""
    return changed(FIRST_TABLE, PIVOT_TABLE)


def entry(root: Path, settings: Settings, baseline: str, date: str, text: str) -> Entry:
    """The sample's entry of a baseline, collected with these settings, on the machine `box`."""
    results = collect(root, settings, baseline, lambda _: None)
    return Entry(baseline, date, "box", text, tuple(results))


def first(root: Path, settings: Settings) -> History:
    """A history of the sample's entry `first`, collected with these settings."""
    return History((entry(root, settings, "first", "2026-11-27 10:00", "The first entry"),))


def time(key: str, value: float) -> Result:
    """A result of the table `search` with the one metric `time_ns`."""
    return Result("search", key, {"time_ns": Metric(value)})


def svgs(root: Path) -> list[str]:
    """The paths of every image under the root, relative to it, sorted."""
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*.svg"))


def dot(x: str, y: str) -> str:
    """The dot at the last point."""
    return f'<circle cx="{x}" cy="{y}" r="2.2" fill="#888888"/>'


def line(points: str) -> str:
    """The line through the points."""
    return f'<polyline points="{points}" fill="none" stroke="#888888" stroke-width="1.2"/>'


def test_one_point() -> None:
    assert trend_svg([336]) == (
        '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="20" viewBox="0 0 80 20">'
        '<circle cx="77.0" cy="10.0" r="2.2" fill="#888888"/></svg>\n'
    )


def test_two_points_far_apart() -> None:
    # low 300, high 336: middle 318, span 36, a tenth of 336 being less
    assert trend_svg([336, 300]) == SVG + line("3.0,3.0 77.0,17.0") + dot("77.0", "17.0") + END


def test_points_closer_than_a_tenth() -> None:
    # span is 10.1, a tenth of 101, and not 1: 10 + 14 * 0.5 / 10.1 is 10.69...
    assert trend_svg([100, 101]) == SVG + line("3.0,10.7 77.0,9.3") + dot("77.0", "9.3") + END


def test_equal_points() -> None:
    # span is a tenth of 5, and every value is the middle
    assert trend_svg([5, 5, 5]) == (
        SVG + line("3.0,10.0 40.0,10.0 77.0,10.0") + dot("77.0", "10.0") + END
    )


def test_all_zero() -> None:
    # span is 0
    assert trend_svg([0, 0]) == SVG + line("3.0,10.0 77.0,10.0") + dot("77.0", "10.0") + END
    assert trend_svg([0.0]) == SVG + dot("77.0", "10.0") + END


def test_negative_points() -> None:
    # span is a tenth of abs(-101), 10.1, and not 1, the difference
    assert trend_svg([-101, -100]) == SVG + line("3.0,10.7 77.0,9.3") + dot("77.0", "9.3") + END


def test_span_takes_the_greater_size() -> None:
    # span is a tenth of the greater of abs(low) and abs(high), 10, and not 9.1, a tenth of the
    # other: that would give 16.9 and 3.1
    expected = SVG + line("3.0,16.3 77.0,3.7") + dot("77.0", "3.7") + END
    assert trend_svg([91, 100]) == expected
    assert trend_svg([-100, -91]) == expected


def test_points_near_the_largest_float() -> None:
    # docs/spec.md, "The trends": in real numbers, 1.7e308 and 1.6e308 have the middle 1.65e308
    # and the span 0.17e308, a tenth of the greater, so the y's are 10 -+ 14 * 0.05 / 0.17, 5.9
    # and 14.1; low + high, and high - low below, are too large for a float
    expected = SVG + line("3.0,5.9 77.0,14.1") + dot("77.0", "14.1") + END
    assert trend_svg([1.7e308, 1.6e308]) == expected
    # the middle 0 and the span 2e308, so the y's are 17.0 and 3.0
    expected = SVG + line("3.0,17.0 77.0,3.0") + dot("77.0", "3.0") + END
    assert trend_svg([-1e308, 1e308]) == expected


def test_three_points() -> None:
    assert trend_svg([1, 2, 3]) == (
        SVG + line("3.0,17.0 40.0,10.0 77.0,3.0") + dot("77.0", "3.0") + END
    )


def test_nine_points() -> None:
    # the second x is 3 + 74 / 8, 12.25, which `.1f` writes 12.2
    xs = ["3.0", "12.2", "21.5", "30.8", "40.0", "49.2", "58.5", "67.8", "77.0"]
    points = " ".join(f"{x},10.0" for x in xs)
    assert trend_svg([7] * 9) == SVG + line(points) + dot("77.0", "10.0") + END


def test_paths_and_links(sample: Path) -> None:
    settings = load_settings(sample)
    assert trend_path(settings, "query/t4/small", "time_ns") == (
        "docs/trend/query-t4-small.time_ns.svg"
    )
    assert trend_link(settings, "query/t4/small", "time_ns") == "trend/query-t4-small.time_ns.svg"
    # a page at the root, and trends in `img/`
    root = replace(settings, page="benchmarks.md", trends="img")
    assert trend_path(root, "query/t4/small", "time_ns") == "img/query-t4-small.time_ns.svg"
    assert trend_link(root, "query/t4/small", "time_ns") == "img/query-t4-small.time_ns.svg"
    # trends beside the page's directory, and not below it
    beside = replace(settings, trends="img/trend")
    assert trend_path(beside, "Query, T4", "m") == "img/trend/query-t4.m.svg"
    assert trend_link(beside, "Query, T4", "m") == "../img/trend/query-t4.m.svg"


def test_writing_the_trends_of_the_sample(sample: Path) -> None:
    settings = load_settings(sample)
    assert not (sample / "docs/trend").exists()
    assert write_trends(sample, settings, first(sample, settings)) == THREE
    assert svgs(sample) == THREE
    for path in THREE:
        name = Path(path).name
        assert (sample / path).read_bytes() == (EXPECTED / "trend" / name).read_bytes()


def test_the_trends_directory_is_made_with_its_parents(sample: Path) -> None:
    settings = replace(load_settings(sample), trends="img/deep/trend")
    deep = [path.replace("docs/trend/", "img/deep/trend/") for path in THREE]
    assert write_trends(sample, settings, first(sample, settings)) == deep
    assert svgs(sample) == deep


def test_writing_the_trends_of_two_entries(second: Path) -> None:
    # the plan's section 16: `query/t4/small` is 336 and then 300, and the other two keys the
    # same in both entries
    settings = load_settings(second)
    history = History(
        (
            entry(second, settings, "first", "2026-11-27 10:00", "The first entry"),
            entry(second, settings, "second", "2026-11-28 10:00", "Faster"),
        )
    )
    assert write_trends(second, settings, history) == THREE
    same = SVG + line("3.0,10.0 77.0,10.0") + dot("77.0", "10.0") + END
    assert (second / THREE[0]).read_text(encoding="utf-8") == same
    assert (second / THREE[1]).read_text(encoding="utf-8") == (
        SVG + line("3.0,3.0 77.0,17.0") + dot("77.0", "17.0") + END
    )
    assert (second / THREE[2]).read_text(encoding="utf-8") == same


def gappy() -> History:
    """Three entries: `query/t4/small` in the first and the last, `query/t4/large` in the middle."""
    return History(
        (
            Entry("a", "2026-11-27 10:00", "box", "t", (time("query/t4/small", 1),)),
            Entry("b", "2026-11-28 10:00", "box", "t", (time("query/t4/large", 5),)),
            Entry("c", "2026-11-29 10:00", "box", "t", (time("query/t4/small", 3),)),
        )
    )


def test_an_entry_that_lacks_the_key_is_no_point(sample: Path) -> None:
    settings = load_settings(sample)
    # `query/t4/large`, which the latest entry lacks, keeps its image of its one point;
    # `query/top10/small` has no point, and none
    written = [THREE[0], THREE[1]]
    assert write_trends(sample, settings, gappy()) == written
    assert svgs(sample) == written
    assert (sample / THREE[0]).read_text(encoding="utf-8") == SVG + dot("77.0", "10.0") + END
    # two points of `query/t4/small`, not three
    assert (sample / THREE[1]).read_text(encoding="utf-8") == (
        SVG + line("3.0,17.0 77.0,3.0") + dot("77.0", "3.0") + END
    )


def test_trend_cell(sample: Path) -> None:
    settings = load_settings(sample)
    cell = trend_cell(settings, first(sample, settings))
    assert cell("query/t4/small", "time_ns") == "![trend](trend/query-t4-small.time_ns.svg)"
    # a metric the key lacks, and a key the history lacks
    assert cell("query/top10/small", "instructions") == ""
    assert cell("query/top10/large", "time_ns") == ""
    # a metric that is a text is no point
    text = Result("search", "query/t4/small", {"time_ns": Metric("fast")})
    history = History((Entry("first", "2026-11-27 10:00", "box", "t", (text,)),))
    assert trend_cell(settings, history)("query/t4/small", "time_ns") == ""
    # the link is relative to the page
    beside = replace(settings, trends="img/trend")
    assert trend_cell(beside, first(sample, settings))("query/t4/small", "time_ns") == (
        "![trend](../img/trend/query-t4-small.time_ns.svg)"
    )
    # a key whose only point is in an older entry links to its image
    cell = trend_cell(settings, gappy())
    assert cell("query/t4/large", "time_ns") == "![trend](trend/query-t4-large.time_ns.svg)"
    assert cell("query/top10/small", "time_ns") == ""


def test_a_metric_keeps_its_case(sample: Path) -> None:
    # the image's name has the metric as written, and not its slug
    settings = changed(TREND_COLUMN, TREND_COLUMN.replace('"time_ns"', '"Ir"'))
    assert trend_path(settings, "query/t4/small", "Ir") == "docs/trend/query-t4-small.Ir.svg"
    assert trend_link(settings, "query/t4/small", "Ir") == "trend/query-t4-small.Ir.svg"
    counts = Result("search", "query/t4/small", {"Ir": Metric(5)})
    history = History((Entry("first", "2026-11-27 10:00", "box", "t", (counts,)),))
    assert write_trends(sample, settings, history) == ["docs/trend/query-t4-small.Ir.svg"]
    assert svgs(sample) == ["docs/trend/query-t4-small.Ir.svg"]


def test_the_trends_of_the_pivot_file(sample: Path) -> None:
    settings = pivot()
    written = [
        "docs/trend/query-t4-large.time_ns.svg",
        "docs/trend/query-t4-small.time_ns.svg",
    ]
    # the trend column shows `query/t4/{}` alone, and not `query/top10/small`
    assert write_trends(sample, settings, first(sample, settings)) == written
    assert svgs(sample) == written


def test_the_trends_of_a_pivot_file_with_rows(sample: Path) -> None:
    # the column's key with its `{row}` and its `{}` replaced: the sample's three, and none of
    # `query/top10/large`, which has no point
    settings = changed(FIRST_TABLE, PIVOT_ROWS_TABLE)
    assert write_trends(sample, settings, first(sample, settings)) == THREE
    assert svgs(sample) == THREE


def test_the_trends_of_a_plain_table_with_no_over(sample: Path) -> None:
    # each row's key as it is
    settings = changed(FIRST_TABLE, PLAIN_TABLE)
    written = [THREE[0], THREE[1]]
    assert write_trends(sample, settings, first(sample, settings)) == written
    assert svgs(sample) == written


def test_a_trend_column_of_a_pivot_table_shows_its_own_key(sample: Path) -> None:
    # docs/spec.md, "The rules": a pivot table's trend column shows its own key, here not the
    # first column's; `query/top10/large` has no point
    old = '{ head = "Trend", key = "query/t4/{}"'
    settings = read_settings(
        SAMPLE.replace(FIRST_TABLE, PIVOT_TABLE.replace(old, old.replace("t4", "top10")))
    )
    written = ["docs/trend/query-top10-small.time_ns.svg"]
    assert write_trends(sample, settings, first(sample, settings)) == written
    assert svgs(sample) == written


def test_a_hidden_table_before_a_shown_one(sample: Path) -> None:
    # docs/spec.md, "The trends": the trends are those of every shown table, whatever comes
    # before it
    hidden = '[[table]]\nid = "before"\nshow = false\nrows = [{ key = "other/key" }]\n\n'
    settings = changed(FIRST_TABLE, hidden + FIRST_TABLE)
    assert write_trends(sample, settings, first(sample, settings)) == THREE
    assert svgs(sample) == THREE


def test_two_trend_columns_of_one_key(sample: Path) -> None:
    counts = '  { head = "Counts", metric = "instructions", format = "trend" },\n'
    settings = changed(TREND_COLUMN, TREND_COLUMN + counts)
    written = [
        "docs/trend/query-t4-large.instructions.svg",
        "docs/trend/query-t4-large.time_ns.svg",
        "docs/trend/query-t4-small.instructions.svg",
        "docs/trend/query-t4-small.time_ns.svg",
        "docs/trend/query-top10-small.time_ns.svg",
    ]
    # `query/top10/small` has no `instructions`, and so no point for its image
    assert write_trends(sample, settings, first(sample, settings)) == written
    assert svgs(sample) == written


def test_one_image_shown_twice_is_written_once(sample: Path) -> None:
    # two trend columns of one key and one metric, which the settings allow
    trend = '  { head = "Trend", key = "query/t4/{}", metric = "time_ns", format = "trend" },\n'
    again = trend.replace('"Trend"', '"Again"')
    assert PIVOT_TABLE.count(trend) == 1
    settings = changed(FIRST_TABLE, PIVOT_TABLE.replace(trend, trend + again))
    history = first(sample, settings)
    written = [
        "docs/trend/query-t4-large.time_ns.svg",
        "docs/trend/query-t4-small.time_ns.svg",
    ]
    assert stale_trends(sample, settings, history) == written
    assert write_trends(sample, settings, history) == written
    assert svgs(sample) == written


def test_no_point_writes_no_file(sample: Path) -> None:
    settings = load_settings(sample)
    text = Result("search", "query/t4/small", {"time_ns": Metric("fast")})
    history = History((Entry("first", "2026-11-27 10:00", "box", "t", (text,)),))
    assert write_trends(sample, settings, history) == []
    assert svgs(sample) == []
    # nor the directory, and a key with no point has no stale image
    assert not (sample / "docs/trend").exists()
    assert stale_trends(sample, settings, history) == []


def test_stale_trends(sample: Path) -> None:
    settings = load_settings(sample)
    history = first(sample, settings)
    # none is there yet
    assert stale_trends(sample, settings, history) == THREE
    assert svgs(sample) == []
    write_trends(sample, settings, history)
    assert stale_trends(sample, settings, history) == []
    removed = sample / THREE[2]
    removed.unlink()
    altered = sample / THREE[0]
    text = altered.read_bytes().replace(b'cy="10.0"', b'cy="10.1"')
    altered.write_bytes(text)
    assert stale_trends(sample, settings, history) == [THREE[0], THREE[2]]
    # finding them writes nothing
    assert not removed.exists()
    assert altered.read_bytes() == text
    # writing them again puts both right; an image that no column shows is not stale
    (sample / "docs/trend/old.time_ns.svg").write_text("old", encoding="utf-8")
    assert write_trends(sample, settings, history) == THREE
    assert stale_trends(sample, settings, history) == []
    assert (sample / "docs/trend/old.time_ns.svg").read_text(encoding="utf-8") == "old"
