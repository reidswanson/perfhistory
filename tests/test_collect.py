"""Tests of `collect`, from `docs/spec.md`, "Collecting", and `tests/sample/`."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from support import FIRST_TABLE, PIVOT_TABLE, SAMPLE, edit_json

from perfhistory.collect import Result, collect, sections
from perfhistory.errors import PerfhistoryError
from perfhistory.records import Metric
from perfhistory.settings import Settings, Source, load_settings, read_settings

SAMPLE_WARNINGS = [
    "skipped extra: in no table",
    "the counts of query/t4/large are not of the baseline first",
    "skipped query/missing/small: in no table",
]

# The results of the sample for the baseline `first`: each result's section, key and metrics.
SAMPLE_RESULTS = [
    (
        "search",
        "query/t4/small",
        [
            ("time_ns", Metric(336, 330, 343)),
            ("elements", Metric(16)),
            ("instructions", Metric(2049880)),
            ("l1_misses", Metric(11)),
            ("ll_misses", Metric(1)),
            ("peak_bytes", Metric(455000)),
        ],
    ),
    (
        "search",
        "query/top10/small",
        [
            ("time_ns", Metric(1350, 1340, 1370)),
            ("elements", Metric(16)),
        ],
    ),
    (
        "search",
        "query/t4/large",
        [
            ("time_ns", Metric(25100000, 24940000, 25300000)),
            ("instructions", Metric(123456789)),
            ("l1_misses", Metric(35)),
            ("ll_misses", Metric(5)),
            ("peak_bytes", Metric(999999)),
        ],
    ),
    (
        "inputs",
        "inputs/small",
        [
            ("file", Metric("small.txt")),
            ("words", Metric(1000)),
        ],
    ),
]

# The pivot file's table (`tests/support.py`) with its first two columns swapped, so that a
# row's keys start with `top10`'s.
T4_COLUMN = '  { head = "Threshold 4", key = "query/t4/{}", metric = "time_ns" },\n'
TOP10_COLUMN = (
    '  { head = "`top(10)`", key = "query/top10/{}", metric = "time_ns", format = "duration",'
    ' unit = "us" },\n'
)
PIVOT_TABLE_SWAPPED = PIVOT_TABLE.replace(T4_COLUMN + TOP10_COLUMN, TOP10_COLUMN + T4_COLUMN) + "\n"

SMALL_T4 = "target/criterion/query/t4/small/first"
LARGE_T4 = "target/criterion/query/t4/large/first"
EXTRA = "target/criterion/extra/first"
SMALL_T4_SUMMARY = "target/gungraun/on_small/query.t4/summary.json"
LARGE_T4_SUMMARY = "target/gungraun/on_large/query.t4/summary.json"
MISSING_SUMMARY = "target/gungraun/on_small/query.missing/summary.json"


def run(root: Path, settings: Settings | None = None) -> tuple[list[Result], list[str]]:
    """The results of collecting for the baseline `first`, and the warnings given."""
    warnings: list[str] = []
    results = collect(root, settings or load_settings(root), "first", warnings.append)
    return results, warnings


def error(root: Path, settings: Settings | None = None) -> str:
    """The text of the error that collecting for the baseline `first` raises."""
    with pytest.raises(PerfhistoryError) as raised:
        collect(root, settings or load_settings(root), "first", lambda _: None)
    return str(raised.value)


def view(results: list[Result]) -> list[tuple[str, str, list[tuple[str, Metric]]]]:
    """Each result's section, key and metrics, the metrics in their order."""
    return [(result.section, result.key, list(result.metrics.items())) for result in results]


def metrics(results: list[Result], key: str) -> dict[str, Metric]:
    """The metrics of the one result of `key`."""
    (result,) = [result for result in results if result.key == key]
    return result.metrics


def with_sources(
    root: Path, change: Callable[[tuple[Source, ...]], tuple[Source, ...]]
) -> Settings:
    """The sample's settings with their sources changed by `change`."""
    settings = load_settings(root)
    return replace(settings, sources=change(settings.sources))


def records_per_element(root: Path) -> Settings:
    """The sample's settings with the records source given `per_element = true`."""
    return with_sources(root, lambda s: (s[0], s[1], replace(s[2], per_element=True)))


def add_records(root: Path, text: str) -> None:
    """Adds lines to the end of the sample's `target/memory.tsv`."""
    path = root / "target/memory.tsv"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_the_sample(sample: Path) -> None:
    results, warnings = run(sample)
    assert view(results) == SAMPLE_RESULTS
    assert warnings == SAMPLE_WARNINGS


def test_per_element_divides_by_the_elements_of_criterion(sample: Path) -> None:
    results, warnings = run(sample)
    assert metrics(results, "query/t4/small")["instructions"] == Metric(2049880)

    results, warnings = run(sample, records_per_element(sample))
    small = metrics(results, "query/t4/small")
    assert small["time_ns"] == Metric(336, 330, 343)
    assert small["instructions"] == Metric(2049880)
    assert small["peak_bytes"] == Metric(28437.5)
    assert small["peak_bytes"].text is None

    # keys with no `elements` are left as they are, texts and all
    large = metrics(results, "query/t4/large")
    assert large["peak_bytes"] == Metric(999999)
    assert large["peak_bytes"].text == "999999"
    inputs = metrics(results, "inputs/small")
    assert inputs["file"] == Metric("small.txt")
    assert inputs["file"].text == "small.txt"
    assert inputs["words"] == Metric(1000)
    assert inputs["words"].text == "1000"
    assert warnings == SAMPLE_WARNINGS


def test_elements_of_a_records_source(sample: Path) -> None:
    add_records(sample, "query/t4/large\telements\t4\n")
    results, warnings = run(sample, records_per_element(sample))
    assert list(metrics(results, "query/t4/large").items()) == [
        ("time_ns", Metric(6275000, 6235000, 6325000)),
        ("instructions", Metric(30864197.25)),
        ("l1_misses", Metric(8.75)),
        ("ll_misses", Metric(1.25)),
        ("peak_bytes", Metric(249999.75)),
        ("elements", Metric(4)),
    ]
    assert warnings == SAMPLE_WARNINGS


def test_a_criterion_source_that_is_not_divided(sample: Path) -> None:
    settings = with_sources(sample, lambda s: (replace(s[0], per_element=False), s[1], s[2]))
    results, _ = run(sample, settings)
    small = metrics(results, "query/t4/small")
    assert small["time_ns"] == Metric(5376, 5280, 5488)
    assert small["elements"] == Metric(16)
    assert small["instructions"] == Metric(2049880)


@pytest.mark.parametrize(
    ("key", "elements"),
    [
        ("query/t4/large", "0"),
        ("query/t4/large", "many"),
        ("query/t4/large", "-2"),
        # nothing divides the metrics of `inputs/small`, and its `elements` is checked still
        ("inputs/small", "many"),
    ],
)
def test_elements_must_be_a_number_above_0(sample: Path, key: str, elements: str) -> None:
    add_records(sample, f"{key}\telements\t{elements}\n")
    assert error(sample) == f"{key}: elements must be a number above 0"


def test_criterion_elements_of_0_are_checked_by_collecting(sample: Path) -> None:
    edit_json(
        sample / SMALL_T4 / "benchmark.json",
        lambda data: data.update(throughput={"Elements": 0}),
    )
    assert error(sample) == "query/t4/small: elements must be a number above 0"


def test_two_sources_giving_elements_is_found_first(sample: Path) -> None:
    # criterion gives 16, and the records source an `elements` that is no number above 0
    add_records(sample, "query/t4/small\telements\t0\n")
    assert error(sample) == "two sources give elements of query/t4/small"
    # the records source first, so that its `elements` of 0 is the first record checked: the
    # clash is still found, being the first of a record's checks
    settings = with_sources(sample, lambda s: (s[2], s[0], s[1]))
    assert error(sample, settings) == "two sources give elements of query/t4/small"


@pytest.mark.parametrize(
    ("table", "order"),
    [
        (PIVOT_TABLE + "\n", [0, 1, 2, 3]),
        # a row's keys are in its columns' order
        (PIVOT_TABLE_SWAPPED, [1, 0, 2, 3]),
    ],
    ids=["as-given", "columns-swapped"],
)
def test_the_pivot_file(sample: Path, table: str, order: list[int]) -> None:
    path = sample / "perfhistory.toml"
    text = path.read_text(encoding="utf-8")
    start = text.index('[[table]]\nid = "search"')
    end = text.index('[[table]]\nid = "inputs"')
    path.write_text(text[:start] + table + text[end:], encoding="utf-8")
    results, warnings = run(sample)
    assert view(results) == [SAMPLE_RESULTS[i] for i in order]
    assert warnings == SAMPLE_WARNINGS


def test_throughput_bytes_is_divided_as_any_metric(sample: Path) -> None:
    edit_json(
        sample / SMALL_T4 / "benchmark.json",
        lambda data: data.update(throughput={"ElementsAndBytes": {"elements": 16, "bytes": 4096}}),
    )
    results, warnings = run(sample)
    assert list(metrics(results, "query/t4/small").items()) == [
        ("time_ns", Metric(336, 330, 343)),
        ("elements", Metric(16)),
        ("throughput_bytes", Metric(256)),
        ("instructions", Metric(2049880)),
        ("l1_misses", Metric(11)),
        ("ll_misses", Metric(1)),
        ("peak_bytes", Metric(455000)),
    ]
    assert warnings == SAMPLE_WARNINGS

    settings = with_sources(sample, lambda s: (replace(s[0], per_element=False), s[1], s[2]))
    results, _ = run(sample, settings)
    assert metrics(results, "query/t4/small")["throughput_bytes"] == Metric(4096)


def test_a_skipped_key_is_not_checked(sample: Path) -> None:
    # each would be an error of step 3 in a key that a table lists
    edit_json(
        sample / EXTRA / "estimates.json",
        lambda data: data["mean"].update(point_estimate=float("nan")),
    )
    edit_json(
        sample / EXTRA / "benchmark.json",
        lambda data: data.update(throughput={"Elements": 0}),
    )
    edit_json(sample / MISSING_SUMMARY, huge_ir)
    add_records(sample, "nowhere\telements\tmany\n")
    results, warnings = run(sample)
    assert view(results) == SAMPLE_RESULTS
    assert warnings == [*SAMPLE_WARNINGS, "skipped nowhere: in no table"]


def test_dividing_a_text_is_an_error(sample: Path) -> None:
    add_records(sample, "inputs/small\telements\t2\n")
    assert (
        error(sample, records_per_element(sample))
        == "inputs/small: file is text and can't be divided"
    )


def test_two_sources_giving_one_metric(sample: Path) -> None:
    (sample / "target/more.tsv").write_text("query/t4/small\ttime_ns\t1\n", encoding="utf-8")
    settings = with_sources(sample, lambda s: (*s, replace(s[2], path="target/more.tsv")))
    assert error(sample, settings) == "two sources give time_ns of query/t4/small"


def nan_estimate(data: dict[str, Any]) -> None:
    """Makes the mean's `point_estimate` `NaN`."""
    data["mean"]["point_estimate"] = float("nan")


def nan_lower_bound(data: dict[str, Any]) -> None:
    """Makes the mean's `lower_bound` `NaN`."""
    data["mean"]["confidence_interval"]["lower_bound"] = float("nan")


def infinite_bound(data: dict[str, Any]) -> None:
    """Makes the mean's `upper_bound` infinite."""
    data["mean"]["confidence_interval"]["upper_bound"] = float("inf")


def huge_ir(data: dict[str, Any]) -> None:
    """Makes `Ir` an `int` of 401 digits, too large for a `float`."""
    data["profiles"][0]["data"]["total"]["metrics"]["Ir"]["values"]["new"] = 10**400


@pytest.mark.parametrize(
    ("edits", "message"),
    [
        ([(f"{SMALL_T4}/estimates.json", nan_estimate)], "query/t4/small: time_ns"),
        ([(f"{SMALL_T4}/estimates.json", infinite_bound)], "query/t4/small: time_ns"),
        # a key with no elements, so nothing divides the time
        ([(f"{LARGE_T4}/estimates.json", nan_lower_bound)], "query/t4/large: time_ns"),
        # a key with no elements, so nothing divides the count
        ([(LARGE_T4_SUMMARY, huge_ir)], "query/t4/large: instructions"),
        # a key with elements, whose count would be divided by them
        ([(SMALL_T4_SUMMARY, huge_ir)], "query/t4/small: instructions"),
        # criterion reads `query/t4/large` first, and the keys are checked in the tables' order
        (
            [
                (f"{LARGE_T4}/estimates.json", nan_estimate),
                (f"{SMALL_T4}/estimates.json", nan_estimate),
            ],
            "query/t4/small: time_ns",
        ),
    ],
    ids=[
        "NaN",
        "infinite-high",
        "NaN-low-not-divided",
        "huge-int",
        "huge-int-divided",
        "the-tables-order",
    ],
)
def test_a_number_that_is_not_finite(
    sample: Path, edits: list[tuple[str, Callable[[dict[str, Any]], None]]], message: str
) -> None:
    for path, change in edits:
        edit_json(sample / path, change)
    assert error(sample) == f"{message} is not a finite number"


def test_a_number_made_infinite_by_its_division(sample: Path) -> None:
    # finite as read, and `1.7e308 / 0.5` is `inf`, which Python gives without raising
    edit_json(
        sample / f"{LARGE_T4}/estimates.json",
        lambda data: data["mean"].update(point_estimate=1.7e308),
    )
    add_records(sample, "query/t4/large\telements\t0.5\n")
    assert error(sample) == "query/t4/large: time_ns is not a finite number"


def test_the_first_error_of_a_division(sample: Path) -> None:
    # `query/t4/large`'s time made infinite in the criterion source, read first; and a text to
    # divide in `query/t4/small`, which the tables put first
    edit_json(
        sample / f"{LARGE_T4}/estimates.json",
        lambda data: data["mean"].update(point_estimate=1.7e308),
    )
    add_records(sample, "query/t4/small\tnote\tabc\nquery/t4/large\telements\t0.5\n")
    assert (
        error(sample, records_per_element(sample))
        == "query/t4/small: note is text and can't be divided"
    )


def test_the_order_of_the_sources_does_not_change_the_division(sample: Path) -> None:
    settings = with_sources(sample, lambda s: (s[1], s[0], s[2]))
    results, warnings = run(sample, settings)
    # a result's metrics are in the order of the sources
    assert list(metrics(results, "query/t4/small").items()) == [
        ("instructions", Metric(2049880)),
        ("l1_misses", Metric(11)),
        ("ll_misses", Metric(1)),
        ("time_ns", Metric(336, 330, 343)),
        ("elements", Metric(16)),
        ("peak_bytes", Metric(455000)),
    ]
    assert warnings == [
        "the counts of query/t4/large are not of the baseline first",
        "skipped query/missing/small: in no table",
        "skipped extra: in no table",
    ]


def test_a_key_no_source_gave_has_no_result(sample: Path) -> None:
    results, warnings = run(sample)
    assert "query/top10/large" not in [result.key for result in results]
    assert not any("query/top10/large" in warning for warning in warnings)


def test_sections() -> None:
    # docs/spec.md, "Collecting", step 5: the keys in the order the tables show them, each with
    # the id of the table that lists it
    expected = [
        ("query/t4/small", "search"),
        ("query/top10/small", "search"),
        ("query/t4/large", "search"),
        ("query/top10/large", "search"),
        ("inputs/small", "inputs"),
    ]
    assert list(sections(read_settings(SAMPLE)).items()) == expected
    # a pivot table's line shows `query/t4/{}` twice, and the key is there once
    assert SAMPLE.count(FIRST_TABLE) == 1
    pivot = read_settings(SAMPLE.replace(FIRST_TABLE, PIVOT_TABLE))
    assert list(sections(pivot).items()) == expected
