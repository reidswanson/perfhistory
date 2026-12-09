"""Tests of `collect`, from `docs/spec.md`, "Collecting", and `tests/sample/`."""

import math
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from support import (
    FIRST_TABLE,
    PIVOT_TABLE,
    S_SETTINGS,
    SAMPLE,
    edit_json,
    write_criterion_result,
)

from perfhistory.collect import Result, _wider_than_noise, collect, interval_reach, sections
from perfhistory.errors import PerfhistoryError
from perfhistory.formats import history_value
from perfhistory.records import Metric, Value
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
    add_records(sample, "nowhere\telements\tmany\nnowhere\tsamples\t0\n")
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


# The tests' own project `M`, for the rules of docs/spec.md, "What a time comes with": its
# settings, and its files below, with `→` a tab.
M_SETTINGS = """\
page = "docs/benchmarks.md"
noise = { time_ns = 3, peak_bytes = 1 }

[[source]]
reader = "records"
path = "a.tsv"

[[source]]
reader = "records"
path = "b.tsv"
min_samples = 3

[[source]]
reader = "records"
path = "c.tsv"
min_samples = 1

[[table]]
id = "t"
show = false
rows = [
  { key = "k1" }, { key = "k2" }, { key = "k3" }, { key = "k4" },
  { key = "k5" }, { key = "k6" }, { key = "k7" }, { key = "k8" },
]
"""

# `a.tsv`'s source asks for the default of ten samples.
M_FILES = {
    "a.tsv": """\
k1→time_ns→100→97→103
k1→samples→10
k2→time_ns→200
k2→samples→9
k3→time_ns→300→280→320
k3→cpu_ns→50→49→51
k3→peak_bytes→1000→900→1100
k7→time_ns→700→699→701
k8→time_ns→800
""",
    "b.tsv": """\
k4→time_ns→400→399→401
k4→samples→2
k5→time_ns→n/a
""",
    "c.tsv": """\
k6→time_ns→0→0→5
k6→wall_ns→600
k7→samples→50
""",
}

M_RESULTS = [
    ("t", "k1", [("time_ns", Metric(100, 97, 103)), ("samples", Metric(10))]),
    ("t", "k2", [("time_ns", Metric(200)), ("samples", Metric(9))]),
    (
        "t",
        "k3",
        [
            ("time_ns", Metric(300, 280, 320)),
            ("cpu_ns", Metric(50, 49, 51)),
            ("peak_bytes", Metric(1000, 900, 1100)),
        ],
    ),
    ("t", "k4", [("time_ns", Metric(400, 399, 401)), ("samples", Metric(2))]),
    ("t", "k5", [("time_ns", Metric("n/a"))]),
    ("t", "k6", [("time_ns", Metric(0, 0, 5)), ("wall_ns", Metric(600))]),
    # its `samples` from the third source, after the first's time
    ("t", "k7", [("time_ns", Metric(700, 699, 701)), ("samples", Metric(50))]),
    ("t", "k8", [("time_ns", Metric(800))]),
]

M_WARNINGS = [
    "time_ns: no interval for k2 and 1 more",
    "time_ns: no samples for k3 and 1 more",
    "cpu_ns: no samples for k3",
    "time_ns: fewer than 10 samples for k2",
    "time_ns: fewer than 3 samples for k4",
    "time_ns: an interval wider than the noise of 3% for k3",
    "peak_bytes: an interval wider than the noise of 1% for k3",
]

M_NOISE = "noise = { time_ns = 3, peak_bytes = 1 }\n"


def m_results(
    **changed: list[tuple[str, Metric]],
) -> list[tuple[str, str, list[tuple[str, Metric]]]]:
    """`M_RESULTS` with the metrics of each key named changed, and with none for an empty list."""
    return [
        ("t", key, changed.get(key, items))
        for _, key, items in M_RESULTS
        if changed.get(key, items)
    ]


M_ROWS = """\
  { key = "k1" }, { key = "k2" }, { key = "k3" }, { key = "k4" },
  { key = "k5" }, { key = "k6" }, { key = "k7" }, { key = "k8" },
"""
M_ROWS_REVERSED = """\
  { key = "k8" }, { key = "k7" }, { key = "k6" }, { key = "k5" },
  { key = "k4" }, { key = "k3" }, { key = "k2" }, { key = "k1" },
"""


def project_m(root: Path, edits: Sequence[tuple[str, str, str]] = ()) -> Path:
    """Writes `M` to `root`, each edit replacing a text of one file, and gives the root.

    An edit is the file's name, the text it holds once, and the text that takes its place.
    """
    files = {"perfhistory.toml": M_SETTINGS} | {
        name: text.replace("→", "\t") for name, text in M_FILES.items()
    }
    for name, old, new in edits:
        assert files[name].count(old) == 1
        files[name] = files[name].replace(old, new)
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def run_m(root: Path) -> tuple[list[Result], list[str]]:
    """The results of collecting `M` at `root` for the baseline `new`, and the warnings given."""
    warnings: list[str] = []
    results = collect(root, load_settings(root), "new", warnings.append)
    return results, warnings


def error_m(root: Path) -> tuple[str, list[str]]:
    """The text of the error that collecting at `root` for `new` raises, and the warnings given."""
    warnings: list[str] = []
    with pytest.raises(PerfhistoryError) as raised:
        collect(root, load_settings(root), "new", warnings.append)
    return str(raised.value), warnings


def test_the_project_m(tmp_path: Path) -> None:
    results, warnings = run_m(project_m(tmp_path))
    assert view(results) == M_RESULTS
    # each metric as its file gives it: a `samples` is the `int` it was read as, with its text
    for key, count in [("k1", "10"), ("k2", "9"), ("k4", "2"), ("k7", "50")]:
        samples = metrics(results, key)["samples"]
        assert type(samples.value) is int
        assert samples.text == count
    assert warnings == M_WARNINGS


K1_TIME = "k1\ttime_ns\t100\t97\t103\n"


@pytest.mark.parametrize(
    ("edits", "results", "expected"),
    [
        ([("perfhistory.toml", M_NOISE, "")], M_RESULTS, M_WARNINGS[:5]),
        # `a.tsv`'s source asks for one sample, and so for nothing
        (
            [("perfhistory.toml", 'path = "a.tsv"\n', 'path = "a.tsv"\nmin_samples = 1\n')],
            M_RESULTS,
            M_WARNINGS[4:],
        ),
        # `k3`'s `time_ns` is still wider than 3.5%, and `k1`'s is not
        (
            [("perfhistory.toml", M_NOISE, "noise = { time_ns = 3.5 }\n")],
            M_RESULTS,
            [*M_WARNINGS[:5], "time_ns: an interval wider than the noise of 3.5% for k3"],
        ),
        # `k1`'s interval now reaches 3.1% below its value, and is met before `k3`'s
        (
            [("a.tsv", K1_TIME, "k1\ttime_ns\t100\t96.9\t103\n")],
            m_results(k1=[("time_ns", Metric(100, 96.9, 103)), ("samples", Metric(10))]),
            [
                *M_WARNINGS[:5],
                "time_ns: an interval wider than the noise of 3% for k1 and 1 more",
                M_WARNINGS[6],
            ],
        ),
        # an interval near the largest float: both sides of the comparison are `inf` as written,
        # and the scaling keeps them finite, so `(high - low) * 50` is above `3 * abs(value)`:
        # half `k1`'s width of 2e307 is above 3% of 1e308
        (
            [("a.tsv", K1_TIME, "k1\ttime_ns\t1e308\t9e307\t1.1e308\n")],
            m_results(k1=[("time_ns", Metric(1e308, 9e307, 1.1e308)), ("samples", Metric(10))]),
            [
                *M_WARNINGS[:5],
                "time_ns: an interval wider than the noise of 3% for k1 and 1 more",
                M_WARNINGS[6],
            ],
        ),
        # bounds that are `int`s past 2 ** 53 are compared in `float`s: exactly,
        # `(high - low) * 50` is 100 above `3 * value`, and in floats the two sides are equal,
        # so nothing is warned of `k1`
        (
            [
                (
                    "a.tsv",
                    K1_TIME,
                    "k1\ttime_ns\t56294995342131200\t54606145481867263\t57983845202395137\n",
                )
            ],
            m_results(
                k1=[
                    (
                        "time_ns",
                        Metric(56294995342131200, 54606145481867263, 57983845202395137),
                    ),
                    ("samples", Metric(10)),
                ]
            ),
            M_WARNINGS,
        ),
        (
            [("perfhistory.toml", '{ key = "k3" }, ', "")],
            m_results(k3=[]),
            [
                "skipped k3: in no table",
                M_WARNINGS[0],
                "time_ns: no samples for k8",
                M_WARNINGS[3],
                M_WARNINGS[4],
            ],
        ),
        # one sample is the least above 0, and is still fewer than the three `b.tsv` asks for
        (
            [("b.tsv", "k4\tsamples\t2\n", "k4\tsamples\t1\n")],
            m_results(k4=[("time_ns", Metric(400, 399, 401)), ("samples", Metric(1))]),
            M_WARNINGS,
        ),
        # the records are taken in the order of the results, not of the sources
        (
            [("perfhistory.toml", M_ROWS, M_ROWS_REVERSED)],
            M_RESULTS[::-1],
            [
                "time_ns: no interval for k8 and 1 more",
                "time_ns: no samples for k8 and 1 more",
                "cpu_ns: no samples for k3",
                "time_ns: fewer than 3 samples for k4",
                "time_ns: fewer than 10 samples for k2",
                *M_WARNINGS[5:],
            ],
        ),
        # `k7`'s time is of `a.tsv`, which asks for ten, and its `samples` of `c.tsv`, which
        # asks for one: the time's source is the one whose `min_samples` counts
        (
            [("c.tsv", "k7\tsamples\t50\n", "k7\tsamples\t5\n")],
            m_results(k7=[("time_ns", Metric(700, 699, 701)), ("samples", Metric(5))]),
            [
                *M_WARNINGS[:3],
                "time_ns: fewer than 10 samples for k2 and 1 more",
                *M_WARNINGS[4:],
            ],
        ),
        # a width of 6 is no more than 3% of 100 to either side, though the interval reaches
        # 3.5% below its value
        (
            [("a.tsv", K1_TIME, "k1\ttime_ns\t100\t96.5\t102.5\n")],
            m_results(k1=[("time_ns", Metric(100, 96.5, 102.5)), ("samples", Metric(10))]),
            M_WARNINGS,
        ),
        # a width of 10 is no more than 1% of the size of -1000
        (
            [
                (
                    "a.tsv",
                    "k1\tsamples\t10\n",
                    "k1\tsamples\t10\nk1\tpeak_bytes\t-1000\t-1005\t-995\n",
                )
            ],
            m_results(
                k1=[
                    ("time_ns", Metric(100, 97, 103)),
                    ("samples", Metric(10)),
                    ("peak_bytes", Metric(-1000, -1005, -995)),
                ]
            ),
            M_WARNINGS,
        ),
        # a width of 22 is above 1% of the size of -1000, and `k1`'s `peak_bytes` is met before
        # `k3`'s wide `time_ns`, so its warning comes first in the fourth row
        (
            [
                (
                    "a.tsv",
                    "k1\tsamples\t10\n",
                    "k1\tsamples\t10\nk1\tpeak_bytes\t-1000\t-1011\t-989\n",
                )
            ],
            m_results(
                k1=[
                    ("time_ns", Metric(100, 97, 103)),
                    ("samples", Metric(10)),
                    ("peak_bytes", Metric(-1000, -1011, -989)),
                ]
            ),
            [
                *M_WARNINGS[:5],
                "peak_bytes: an interval wider than the noise of 1% for k1 and 1 more",
                M_WARNINGS[5],
            ],
        ),
        # `history_value` writes 0.00001 as it is, where `:g` would write `1e-05`
        (
            [("perfhistory.toml", M_NOISE, "noise = { time_ns = 3, peak_bytes = 0.00001 }\n")],
            M_RESULTS,
            [*M_WARNINGS[:6], "peak_bytes: an interval wider than the noise of 0.00001% for k3"],
        ),
        # a name with `_ns` inside it, and not at its end, is no time
        (
            [("a.tsv", "k2\tsamples\t9\n", "k2\tsamples\t9\nk2\talloc_ns_count\t5\n")],
            m_results(
                k2=[("time_ns", Metric(200)), ("samples", Metric(9)), ("alloc_ns_count", Metric(5))]
            ),
            M_WARNINGS,
        ),
        # a time of 0 is a number, and is expected to come with an interval and `samples`
        (
            [("a.tsv", "k8\ttime_ns\t800\n", "k8\ttime_ns\t0\n")],
            m_results(k8=[("time_ns", Metric(0))]),
            M_WARNINGS,
        ),
        # the records of one problem are warned of once, whatever their sources: `k5`'s time is
        # of `b.tsv`, and `k2`'s, `k3`'s and `k8`'s of `a.tsv`
        (
            [("b.tsv", "k5\ttime_ns\tn/a\n", "k5\ttime_ns\t500\n")],
            m_results(k5=[("time_ns", Metric(500))]),
            [
                "time_ns: no interval for k2 and 2 more",
                "time_ns: no samples for k3 and 2 more",
                *M_WARNINGS[2:],
            ],
        ),
        # a time that is a text is expected to come with nothing, so `k5`'s two samples are not
        # fewer than the three `b.tsv` asks for
        (
            [("b.tsv", "k5\ttime_ns\tn/a\n", "k5\ttime_ns\tn/a\nk5\tsamples\t2\n")],
            m_results(k5=[("time_ns", Metric("n/a")), ("samples", Metric(2))]),
            M_WARNINGS,
        ),
        # `k2`'s source and `k4`'s now each ask for ten: one text, and so one warning
        (
            [("perfhistory.toml", "min_samples = 3\n", "min_samples = 10\n")],
            M_RESULTS,
            [
                *M_WARNINGS[:3],
                "time_ns: fewer than 10 samples for k2 and 1 more",
                *M_WARNINGS[5:],
            ],
        ),
        # each time of a key is looked at, not only its first; and in a row, `k2`'s two times
        # are met before `k4`'s, whatever their metrics
        (
            [("a.tsv", "k2\tsamples\t9\n", "k2\tsamples\t9\nk2\tcpu_ns\t20\n")],
            m_results(
                k2=[("time_ns", Metric(200)), ("samples", Metric(9)), ("cpu_ns", Metric(20))]
            ),
            [
                M_WARNINGS[0],
                "cpu_ns: no interval for k2",
                *M_WARNINGS[1:4],
                "cpu_ns: fewer than 10 samples for k2",
                *M_WARNINGS[4:],
            ],
        ),
        # a source of 2, the least that asks for anything: `k2`'s nine samples are not fewer
        (
            [("perfhistory.toml", 'path = "a.tsv"\n', 'path = "a.tsv"\nmin_samples = 2\n')],
            M_RESULTS,
            [*M_WARNINGS[:3], *M_WARNINGS[4:]],
        ),
        # a width of exactly 3.3% of 91 to either side is not above the noise: in floats,
        # `(94.003 - 87.997) * 50` and `3.3 * 91` are equal, where a division gives a share above
        # 3.3
        (
            [
                ("perfhistory.toml", M_NOISE, "noise = { time_ns = 3.3, peak_bytes = 1 }\n"),
                ("a.tsv", K1_TIME, "k1\ttime_ns\t91\t87.997\t94.003\n"),
            ],
            m_results(k1=[("time_ns", Metric(91, 87.997, 94.003)), ("samples", Metric(10))]),
            [
                *M_WARNINGS[:5],
                "time_ns: an interval wider than the noise of 3.3% for k3",
                M_WARNINGS[6],
            ],
        ),
    ],
    ids=[
        "no-noise",
        "first-source-asks-one",
        "noise-3.5",
        "k1-wider",
        "k1-near-the-largest-float",
        "k1-ints-past-2-to-the-53",
        "k3-in-no-table",
        "k4-one-sample",
        "rows-reversed",
        "k7-five-samples",
        "k1-lopsided",
        "negative-value",
        "negative-value-wider",
        "noise-0.00001",
        "ns-inside-a-name",
        "k8-time-0",
        "k5-a-number",
        "k5-text-with-samples",
        "second-source-asks-ten",
        "k2-second-time",
        "first-source-asks-two",
        "noise-3.3-at-the-bound",
    ],
)
def test_the_project_m_changed(
    tmp_path: Path,
    edits: list[tuple[str, str, str]],
    results: list[tuple[str, str, list[tuple[str, Metric]]]],
    expected: list[str],
) -> None:
    got, warnings = run_m(project_m(tmp_path, edits))
    assert view(got) == results
    assert warnings == expected


@pytest.mark.parametrize(
    ("metric", "noise", "expected"),
    [
        # scaled, the value falls below the least normal float and loses its low bits, so the
        # comparison is always made after the scaling: as written it is not wider, scaled it is
        (Metric(1.0586608791610082e-301, 2.0**30, 2.0**30 + 1), 4.7229477337091345e302, True),
        # as written both sides are `inf`; scaled, `(high - low) * 50` is above
        # `3 * abs(value)`: half a width of 2e307 is above 3% of 1e308
        (Metric(1e308, 9e307, 1.1e308), 3.0, True),
        # the largest in magnitude is `low`, which is below 0: an exponent of `value` or `high`
        # alone, or of the largest without `abs`, overflows at `low`'s scaling
        (Metric(1e-300, -1e308, 2e-300), 3.0, True),
        # the largest in magnitude is `low` and the largest without `abs` is `high`, 0: its
        # exponent leaves both sides `inf`, and the interval unwarned of
        (Metric(-1e308, -1.1e308, 0.0), 3.0, True),
        # a value need not lie within its interval, and here it is the largest in magnitude:
        # scaled, the width falls to 0, and an exponent of `low` and `high` alone overflows at
        # the value's scaling
        (Metric(1e308, 1e-300, 2e-300), 3.0, False),
        # the bounds' width overflows to `inf` as written where neither bound does, so they are
        # subtracted after the scaling: scaled, `(high - low) * 50` is below `150 * abs(value)`:
        # half a width of 2e308 is below 150% of 1e308
        (Metric(1e308, -1e308, 1e308), 150.0, False),
        # the largest in magnitude is the value, which is below 0 and outside its interval:
        # scaled, the width falls to 0, and an exponent of the value without `abs` overflows at
        # the value's scaling
        (Metric(-1e308, 1e-300, 2e-300), 3.0, False),
        # the largest in magnitude is `high`, which is below 0 and below `low`: the width is
        # negative, and an exponent of `high` without `abs` overflows at `high`'s scaling
        (Metric(1e-300, 0.0, -1e308), 3.0, False),
        # the largest in magnitude is subnormal, so its exponent is below -1023: a power of two
        # to multiply by overflows there, where `math.ldexp`'s scaling up is exact; half a width
        # of 1.5e-310 is above 3% of 1e-310, as written and scaled
        (Metric(1e-310, 5e-311, 2e-310), 3.0, True),
    ],
    ids=[
        "value-made-subnormal",
        "near-the-largest-float",
        "largest-is-a-negative-low",
        "largest-is-low-and-high-is-zero",
        "largest-is-the-value",
        "width-overflows-as-written",
        "largest-is-a-negative-value",
        "largest-is-a-negative-high",
        "largest-is-subnormal",
    ],
)
def test_wider_than_noise(metric: Metric, noise: float, expected: bool) -> None:
    assert _wider_than_noise(metric, noise) is expected


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        (Metric("fast"), None),
        (Metric(0, -1, 1), None),
        (Metric(0.0, -1.0, 1.0), None),
        (Metric(100), None),
        (Metric(100, 90, None), None),
        (Metric(100, None, 110), None),
        # scaled by 2 ** -7, since 110 is the largest: the value is 100 / 128 and the width
        # 20 / 128, times 50; each number is exact
        (Metric(100, 90, 110), (7.8125, 0.78125)),
        (Metric(100.0, 90.0, 110.0), (7.8125, 0.78125)),
        # the base is the value's magnitude, and the width is high less low
        (Metric(-100, -110, -90), (7.8125, 0.78125)),
        # scaled by 2 ** -3: the value is 4 / 8 and the width 2 / 8, times 50
        (Metric(4, 3, 5), (12.5, 0.5)),
        # scaled by 2 ** -1: an interval of no width is still looked at
        (Metric(1, 1, 1), (0.0, 0.5)),
    ],
    ids=[
        "text",
        "zero",
        "zero-float",
        "no-interval",
        "no-high",
        "no-low",
        "whole",
        "floats",
        "negative",
        "small",
        "no-width",
    ],
)
def test_interval_reach(metric: Metric, expected: tuple[float, float] | None) -> None:
    # docs/spec.md, "What a time comes with": the two sides of the test, after `scaled`
    got = interval_reach(metric)
    assert got == expected
    if got is not None:
        assert all(type(number) is float for number in got)


def test_interval_reach_near_the_largest_float() -> None:
    # the width as written is finite, but the width times 50 is not; the bounds are subtracted
    # after the scaling, so both sides are finite, and the interval reaches 40 percent
    got = interval_reach(Metric(1e308, 0.9e308, 1.7e308))
    assert got is not None
    above, base = got
    assert math.isfinite(above)
    assert math.isfinite(base)
    assert above > 39 * base
    assert not above > 41 * base


@st.composite
def reached_metrics(draw: st.DrawFn) -> Metric:
    """A whole value, negated or not, whose low and high are each drawn apart from it."""
    value = draw(st.integers(1, 10**6)) * draw(st.sampled_from([1, -1]))
    low = value - draw(st.integers(0, 10**6))
    high = value + draw(st.integers(0, 10**6))
    return Metric(value, low, high)


# Two ties, exact after the scaling by 2 ** -7: 100 / 128 against 1 * 100 / 128, and 150 / 128
# against 1.5 * 100 / 128, where the interval is not wider; the test asserts that each ties.
TIES: tuple[dict[str, Any], ...] = (
    {"metric": Metric(100, 99, 101), "whole": 1, "half": False},
    {"metric": Metric(100, 99, 102), "whole": 1, "half": True},
)


@settings(max_examples=500)
@example(**TIES[0])
@example(**TIES[1])
@given(
    metric=reached_metrics(),
    whole=st.integers(1, 200),
    half=st.booleans(),
)
def test_wider_than_noise_is_the_test_of_interval_reach(
    metric: Metric, whole: int, half: bool
) -> None:
    noise = float(whole) + (0.5 if half else 0.0)
    reach = interval_reach(metric)
    assert reach is not None
    above, base = reach
    if {"metric": metric, "whole": whole, "half": half} in TIES:
        assert above == noise * base
    wider = above > noise * base
    event(f"wider: {wider}")
    assert _wider_than_noise(metric, noise) is wider


def test_samples_is_not_divided(tmp_path: Path) -> None:
    (tmp_path / "perfhistory.toml").write_text(
        f"""\
page = "docs/benchmarks.md"
{M_NOISE}
[[source]]
reader = "records"
path = "a.tsv"
per_element = true

[[table]]
id = "t"
show = false
rows = [{{ key = "k1" }}]
""",
        encoding="utf-8",
    )
    (tmp_path / "a.tsv").write_text(
        "k1\ttime_ns\t1000\t970\t1030\nk1\telements\t10\nk1\tsamples\t20\n", encoding="utf-8"
    )
    results, warnings = run_m(tmp_path)
    assert view(results) == [
        (
            "t",
            "k1",
            [
                ("time_ns", Metric(100, 97, 103)),
                ("elements", Metric(10)),
                ("samples", Metric(20)),
            ],
        )
    ]
    k1 = metrics(results, "k1")
    assert k1["time_ns"].text is None
    assert type(k1["elements"].value) is int
    assert k1["elements"].text == "10"
    assert type(k1["samples"].value) is int
    assert k1["samples"].text == "20"
    assert warnings == []


def test_the_noise_is_checked_after_the_division(tmp_path: Path) -> None:
    # docs/spec.md, "Collecting", step 6: the numbers are those of the results, after step 4.
    # In floats, (101/7 - 99/7) * 50 is above 1 * 100/7, where (101 - 99) * 50 is not above 100.
    (tmp_path / "perfhistory.toml").write_text(
        """\
page = "docs/benchmarks.md"
noise = { time_ns = 1 }

[[source]]
reader = "records"
path = "a.tsv"
per_element = true

[[table]]
id = "t"
show = false
rows = [{ key = "k1" }]
""",
        encoding="utf-8",
    )
    (tmp_path / "a.tsv").write_text(
        "k1\ttime_ns\t100\t99\t101\nk1\telements\t7\nk1\tsamples\t20\n", encoding="utf-8"
    )
    results, warnings = run_m(tmp_path)
    assert view(results) == [
        (
            "t",
            "k1",
            [
                ("time_ns", Metric(100 / 7, 99 / 7, 101 / 7)),
                ("elements", Metric(7)),
                ("samples", Metric(20)),
            ],
        )
    ]
    assert warnings == ["time_ns: an interval wider than the noise of 1% for k1"]


@pytest.mark.parametrize(
    ("edits", "message"),
    [
        *[
            (
                [("a.tsv", "k1\tsamples\t10\n", f"k1\tsamples\t{samples}\n")],
                "k1: samples must be a whole number above 0",
            )
            for samples in ["2.5", "1e1", "0", "-1", "many"]
        ],
        # a check that 0.1 already makes, and so passes before `samples` is checked; the first
        # `samples` met is 0, and of its record the check for two sources comes first
        (
            [
                ("a.tsv", "k1\tsamples\t10\n", "k1\tsamples\t0\n"),
                ("c.tsv", "k7\tsamples\t50\n", "k7\tsamples\t50\nk1\tsamples\t10\n"),
            ],
            "two sources give samples of k1",
        ),
    ],
    ids=["2.5", "1e1", "0", "-1", "many", "two-sources"],
)
def test_the_errors_of_samples(
    tmp_path: Path, edits: list[tuple[str, str, str]], message: str
) -> None:
    assert error_m(project_m(tmp_path, edits)) == (message, [])


EMPTY_SAMPLE = '{"sampling_mode":"Linear","iters":[],"times":[]}'


def test_the_first_of_a_keys_faults_is_the_time(sample: Path) -> None:
    # a check that 0.1 already makes, and so passes before `samples` is checked: the time is the
    # earlier record, and its check of a finite number comes before the check of the later
    # `samples` of 0
    edit_json(sample / SMALL_T4 / "estimates.json", nan_estimate)
    (sample / SMALL_T4 / "sample.json").write_text(EMPTY_SAMPLE, encoding="utf-8")
    assert error(sample) == "query/t4/small: time_ns is not a finite number"


def test_the_first_of_a_keys_faults_is_the_samples(sample: Path) -> None:
    edit_json(sample / SMALL_T4 / "estimates.json", nan_estimate)
    (sample / "target/samples.tsv").write_text("query/t4/small\tsamples\t0\n", encoding="utf-8")
    settings = with_sources(sample, lambda s: (replace(s[2], path="target/samples.tsv"), *s))
    assert error(sample, settings) == "query/t4/small: samples must be a whole number above 0"


def test_the_sample_asks_for_samples(sample: Path) -> None:
    # its criterion source asks for one sample, and so for nothing
    _, warnings = run(sample)
    assert warnings == SAMPLE_WARNINGS

    path = sample / "perfhistory.toml"
    text = path.read_text(encoding="utf-8")
    assert text.count("min_samples = 1\n") == 1
    path.write_text(text.replace("min_samples = 1\n", ""), encoding="utf-8")
    _, warnings = run(sample)
    assert warnings == [*SAMPLE_WARNINGS, "time_ns: no samples for query/t4/small and 2 more"]


FIVE_SAMPLES = (
    '{"sampling_mode":"Linear","iters":[1.0,2.0,3.0,4.0,5.0],"times":[1.0,2.0,3.0,4.0,5.0]}'
)


def test_criterion_samples_are_counted(sample: Path) -> None:
    # criterion's `samples` is the count of its `iters`, an `int` with no text, and is not divided
    # by the key's sixteen elements
    (sample / SMALL_T4 / "sample.json").write_text(FIVE_SAMPLES, encoding="utf-8")
    results, warnings = run(sample)
    section, key, items = SAMPLE_RESULTS[0]
    assert view(results) == [
        (section, key, [*items[:2], ("samples", Metric(5)), *items[2:]]),
        *SAMPLE_RESULTS[1:],
    ]
    assert warnings == SAMPLE_WARNINGS
    samples = metrics(results, "query/t4/small")["samples"]
    assert type(samples.value) is int
    assert samples.text is None

    path = sample / "perfhistory.toml"
    text = path.read_text(encoding="utf-8")
    assert text.count("min_samples = 1\n") == 1
    path.write_text(text.replace("min_samples = 1\n", ""), encoding="utf-8")
    _, warnings = run(sample)
    assert warnings == [
        *SAMPLE_WARNINGS,
        "time_ns: no samples for query/top10/small and 1 more",
        "time_ns: fewer than 10 samples for query/t4/small",
    ]


def test_an_error_leaves_the_warnings_unsaid(tmp_path: Path) -> None:
    root = project_m(tmp_path, [("b.tsv", "k4\tsamples\t2\n", "k4\tsamples\t0\n")])
    assert error_m(root) == ("k4: samples must be a whole number above 0", [])


def test_an_error_of_the_division_leaves_the_warnings_unsaid(tmp_path: Path) -> None:
    # passes before any warning of a measurement is given, and stops one given after the checks
    # of step 3 but before the division of step 4
    root = project_m(
        tmp_path,
        [
            (
                "perfhistory.toml",
                'path = "b.tsv"\nmin_samples = 3\n',
                'path = "b.tsv"\nmin_samples = 3\nper_element = true\n',
            ),
            ("b.tsv", "k5\ttime_ns\tn/a\n", "k5\ttime_ns\tn/a\nk5\telements\t2\n"),
        ],
    )
    assert error_m(root) == ("k5: time_ns is text and can't be divided", [])


# Projects drawn at random for the table of problems of docs/spec.md, "What a time comes with",
# beside `M`, whose cases are the examples: the combinations of a time's kind, its value's sign,
# its interval, its source's `min_samples`, its key's `samples` and its metric's noise.

MEASURED_METRICS = ["time_ns", "cpu_ns", "wall_ns", "alloc_ns_count", "peak_bytes"]
MEASURED_VALUES: list[Value] = ["n/a", 0, 100, -100, 250, 50.0, -50.0]
# each side of an interval, drawn apart, so that it is symmetric or lopsided
INTERVAL_SIDES: list[int | float] = [0, 1, 2, 3, 4, 0.5]
NOISE_METRICS = ["time_ns", "cpu_ns", "peak_bytes", "alloc_ns_count"]
NOISES: list[int | float] = [1, 3, 2.5]

# The four rows of the table of problems, as the `{problem}` texts start.
PROBLEM_ROWS = ["no interval", "no samples", "fewer than ", "an interval wider than the noise of "]


@dataclass(frozen=True)
class MeasuredRecord:
    """A record of a drawn project: a key's metric, and its interval when it has one."""

    key: str
    metric: str
    value: Value
    low: int | float | None = None
    high: int | float | None = None


@dataclass(frozen=True)
class MeasuredProject:
    """A drawn project: its sources' `min_samples`, its table's rows, its files and its noise.

    `min_samples` has the setting of each source, `None` where it is not given; `files` has each
    source's records in the order of its file's lines.
    """

    min_samples: list[int | None]
    rows: list[str]
    files: list[list[MeasuredRecord]]
    noise: dict[str, int | float] | None


@st.composite
def measured_projects(draw: st.DrawFn) -> MeasuredProject:
    """A project that collecting raises no error of, and warns of nothing before step 6."""
    sources = draw(st.integers(1, 3))
    min_samples = [draw(st.sampled_from([None, 1, 2, 3, 10])) for _ in range(sources)]
    keys = [f"k{i}" for i in range(draw(st.integers(1, 5)))]
    rows = list(draw(st.permutations(keys)))
    # the noise is drawn first, so that an interval's width can be drawn from it; it is given in
    # about four projects in five, and its set of names may be empty
    noise = None
    if draw(st.integers(0, 4)) > 0:
        named = sorted(draw(st.sets(st.sampled_from(NOISE_METRICS))))
        noise = {metric: draw(st.sampled_from(NOISES)) for metric in named}
    records: list[list[MeasuredRecord]] = [[] for _ in range(sources)]
    for key in keys:
        for metric in sorted(draw(st.sets(st.sampled_from(MEASURED_METRICS)))):
            source = draw(st.integers(0, sources - 1))
            value = draw(st.sampled_from(MEASURED_VALUES))
            if isinstance(value, str) or not draw(st.booleans()):
                records[source].append(MeasuredRecord(key, metric, value))
                continue
            limit = None if noise is None else noise.get(metric)
            if value != 0 and limit is not None and draw(st.booleans()):
                # exactly the noise, and that less and plus 1
                exact = limit * abs(value) / 50
                width = draw(st.sampled_from([exact, exact - 1, exact + 1]))
                below = draw(st.sampled_from([0, width / 2, width]))
                above = width - below
            else:
                below = draw(st.sampled_from(INTERVAL_SIDES))
                above = draw(st.sampled_from(INTERVAL_SIDES))
            low, high = value - below, value + above
            records[source].append(MeasuredRecord(key, metric, value, low, high))
        samples = draw(st.none() | st.integers(1, 12))
        if samples is not None:
            source = draw(st.integers(0, sources - 1))
            records[source].append(MeasuredRecord(key, "samples", samples))
    files = [list(draw(st.permutations(lines))) for lines in records]
    return MeasuredProject(min_samples, rows, files, noise)


def noise_toml(noise: dict[str, int | float]) -> str:
    """A noise table as TOML's inline table, `{}` for one with no name."""
    if not noise:
        return "{}"
    return "{ " + ", ".join(f"{metric} = {number!r}" for metric, number in noise.items()) + " }"


def write_measured_files(root: Path, files: list[list[MeasuredRecord]]) -> None:
    """Writes each source's file, `s{i}.tsv`, of its records in order."""
    for i, lines in enumerate(files):
        text = ""
        for record in lines:
            # `repr` writes an `int` as `str` does, and a `float` so that it is read back the same
            value = record.value if isinstance(record.value, str) else repr(record.value)
            fields = [record.key, record.metric, value]
            if record.low is not None:
                fields += [repr(record.low), repr(record.high)]
            text += "\t".join(fields) + "\n"
        (root / f"s{i}.tsv").write_text(text, encoding="utf-8")


def write_measured_project(root: Path, project: MeasuredProject) -> None:
    """Writes a drawn project's `perfhistory.toml` and its sources' files to `root`."""
    settings = 'page = "docs/benchmarks.md"\n'
    if project.noise is not None:
        settings += f"noise = {noise_toml(project.noise)}\n"
    for i, min_samples in enumerate(project.min_samples):
        settings += f'\n[[source]]\nreader = "records"\npath = "s{i}.tsv"\n'
        if min_samples is not None:
            settings += f"min_samples = {min_samples}\n"
    rows = ", ".join(f'{{ key = "{key}" }}' for key in project.rows)
    settings += f'\n[[table]]\nid = "t"\nshow = false\nrows = [{rows}]\n'
    (root / "perfhistory.toml").write_text(settings, encoding="utf-8")
    write_measured_files(root, project.files)


def is_wider(record: MeasuredRecord, limit: int | float | None) -> bool:
    """Whether a record's interval reaches further to either side than `limit`."""
    return (
        not isinstance(record.value, str)
        and record.value != 0
        and record.low is not None
        and record.high is not None
        and limit is not None
        and (record.high - record.low) * 50 > limit * abs(record.value)
    )


def problems_of(
    keys: list[str],
    min_samples: list[int | None],
    files: list[list[MeasuredRecord]],
    limit_of: Callable[[str, str], int | float | None],
) -> list[tuple[int, str, str, MeasuredRecord]]:
    """Each problem of a drawn project's records: its row of the table, metric, text and record.

    The records are taken in the order of the results: the keys in the order of `keys`, and each
    key's records in the order of the sources and, in each, of its file's lines. `limit_of` gives
    a key's noise for a metric, or `None` where it has none.
    """
    # every `samples` the generators draw is an `int`
    samples: dict[str, int] = {
        record.key: cast("int", record.value)
        for lines in files
        for record in lines
        if record.metric == "samples"
    }
    problems: list[tuple[int, str, str, MeasuredRecord]] = []
    for key in keys:
        for source, lines in enumerate(files):
            asked = min_samples[source]
            asked = 10 if asked is None else asked
            for record in lines:
                if record.key != key or isinstance(record.value, str):
                    continue
                if record.metric.endswith("_ns") and asked > 1:
                    if record.low is None:
                        problems.append((0, record.metric, "no interval", record))
                    count = samples.get(key)
                    if count is None:
                        problems.append((1, record.metric, "no samples", record))
                    elif count < asked:
                        text = f"fewer than {asked} samples"
                        problems.append((2, record.metric, text, record))
                limit = limit_of(key, record.metric)
                if is_wider(record, limit):
                    text = f"an interval wider than the noise of {history_value(limit)}%"
                    problems.append((3, record.metric, text, record))
    return problems


def measured_problems(project: MeasuredProject) -> list[tuple[int, str, str, MeasuredRecord]]:
    """Each problem of a drawn project's records, every key having the top level's noise."""
    noise = project.noise or {}
    return problems_of(
        project.rows, project.min_samples, project.files, lambda _, metric: noise.get(metric)
    )


def grouped_warnings(problems: list[tuple[int, str, str, MeasuredRecord]]) -> list[str]:
    """The warnings of a drawn project's problems, from docs/spec.md, "What a time comes with":
    the records of one metric and one `{problem}` text are one warning, in the order of the rows
    of the table of problems, and those of one row in the order the first record of each is met.
    """
    grouped: dict[tuple[int, str, str], list[MeasuredRecord]] = {}
    for row, metric, text, record in problems:
        grouped.setdefault((row, metric, text), []).append(record)
    warnings = []
    for (_, metric, text), records in sorted(grouped.items(), key=lambda item: item[0][0]):
        warning = f"{metric}: {text} for {records[0].key}"
        if len(records) > 1:
            warning += f" and {len(records) - 1} more"
        warnings.append(warning)
    return warnings


def expected_warnings(project: MeasuredProject) -> list[str]:
    """The warnings of the measurements of a drawn project with the top level's noise alone."""
    return grouped_warnings(measured_problems(project))


@settings(max_examples=300, deadline=None)
@given(measured_projects())
def test_the_warnings_of_any_measurements(project: MeasuredProject) -> None:
    """A drawn project collects with no error, and warns of its measurements as the reference."""
    # hypothesis runs a function's fixture once for all its examples, so each has a directory
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write_measured_project(root, project)
        warnings: list[str] = []
        collect(root, load_settings(root), "new", warnings.append)
    expected = expected_warnings(project)

    for problem in PROBLEM_ROWS:
        if any(f": {problem}" in warning for warning in expected):
            event(problem.strip())
    if any(warning.endswith(" more") for warning in expected):
        event("and {n} more")
    if any(sum(f": {problem}" in warning for warning in expected) > 1 for problem in PROBLEM_ROWS):
        event("two warnings of one row")
    noise = project.noise or {}
    records = [record for lines in project.files for record in lines]
    if any(
        record.metric in noise
        and record.value != 0
        and not isinstance(record.value, str)
        and record.low is not None
        and record.high is not None
        and (record.high - record.low) * 50 == noise[record.metric] * abs(record.value)
        for record in records
    ):
        event("an interval of exactly the noise")
    warned = [record for _, _, _, record in measured_problems(project)]
    sampled = {record.key for record in records if record.metric == "samples"}
    if any(
        record.metric.endswith("_ns")
        and record.low is not None
        and record.key in sampled
        and record not in warned
        for record in records
    ):
        event("a time with an interval and samples, warned of nothing")

    assert warnings == expected


S_RECORDS = """
[[source]]
reader = "records"
path = "target/records.tsv"
"""


def project_s(
    root: Path,
    times: dict[str, tuple[float, float, float]],
    records: str | None = None,
    baseline: str = "first",
) -> Path:
    """Writes `S` to `root`, and gives the root.

    `times` gives each key that has a criterion result its `time_ns`, `low` and `high`, each
    result of 100 samples; `records`, with `→` a tab, is the file of a records source after the
    criterion source, which there is only when it is given.
    """
    settings = S_SETTINGS
    if records is not None:
        settings += S_RECORDS
        (root / "target").mkdir(exist_ok=True)
        (root / "target/records.tsv").write_text(records.replace("→", "\t"), encoding="utf-8")
    (root / "perfhistory.toml").write_text(settings, encoding="utf-8")
    for key, (value, low, high) in times.items():
        write_criterion_result(root, key, baseline, value, low, high)
    return root


def s_times(**intervals: tuple[float, float]) -> dict[str, tuple[float, float, float]]:
    """Each of `a`, `b`, `c` and `d` at 100, with the interval given, or else 99 to 101."""
    return {key: (100.0, *intervals.get(key, (99.0, 101.0))) for key in "abcd"}


def wider(noise: str, keys: str) -> str:
    """The warning of an interval wider than the noise of `time_ns`."""
    return f"time_ns: an interval wider than the noise of {noise}% for {keys}"


def test_the_warning_of_the_noise_is_by_each_keys(tmp_path: Path) -> None:
    # docs/spec.md, "What a time comes with": 5% to either side is wider than `a`'s 3 alone
    five = (95.0, 105.0)
    root = project_s(tmp_path, s_times(a=five, b=five, c=five, d=five))
    _, warnings = run(root)
    assert warnings == [wider("3", "a")]


def test_the_keys_of_two_noises_are_warned_of_apart(tmp_path: Path) -> None:
    # docs/spec.md, "What a time comes with": 10% to either side is wider than each noise; the
    # three noises' warnings are each in the place of its first record, `a`'s 3 met first and
    # `b`'s 9 before `c`'s 6, and `c` and `d`, of one noise, are warned of together
    ten = (90.0, 110.0)
    root = project_s(tmp_path, s_times(a=ten, b=ten, c=ten, d=ten))
    _, warnings = run(root)
    assert warnings == [wider("3", "a"), wider("9", "b"), wider("6", "c and 1 more")]


def test_the_limit_of_a_keys_noise(tmp_path: Path) -> None:
    # docs/spec.md, "What a time comes with": `(high - low) * 50 > noise * abs(value)`, on each
    # side of `b`'s 9
    exactly = tmp_path / "exactly"
    exactly.mkdir()
    _, warnings = run(project_s(exactly, s_times(b=(91.0, 109.0))))
    assert warnings == []
    over = tmp_path / "over"
    over.mkdir()
    _, warnings = run(project_s(over, s_times(b=(90.9, 109.1))))
    assert warnings == [wider("9", "b")]


def test_a_metric_that_only_a_row_names(tmp_path: Path) -> None:
    # docs/spec.md, "The rules": `d`'s row gives `l1_misses` a noise of 5, and `c`, of the same
    # table, has none for it, so `c`'s interval of 6% is warned of by nothing
    records = "c→l1_misses→100→94→106\nd→l1_misses→100→94→106\n"
    _, warnings = run(project_s(tmp_path, s_times(), records))
    assert warnings == ["l1_misses: an interval wider than the noise of 5% for d"]


def test_the_noise_comes_after_the_other_problems(tmp_path: Path) -> None:
    # docs/spec.md, "What a time comes with": the warnings in the order of the rows of the table
    # of problems, so `d`'s missing samples, the second row's, come before `b`'s noise, the
    # fourth row's, though `b`'s record is met first; `d`'s time is from the records source, which
    # asks for ten samples, and no source gives `d` any
    times = s_times(b=(90.0, 110.0))
    del times["d"]
    root = project_s(tmp_path, times, "d→time_ns→100→99→101\n")
    _, warnings = run(root)
    assert warnings == ["time_ns: no samples for d", wider("9", "b")]


# Projects drawn at random for a key's noise (docs/spec.md, "The rules"), beside those of
# `test_the_warnings_of_any_measurements`: two hidden tables, and a noise table, or none, at the
# top level, in each table and in each row.


@dataclass(frozen=True)
class NoisyProject:
    """A drawn project: its sources' `min_samples`, its tables' rows, its files and its noises.

    `tables` has each table's rows, a row being its key and its noise; `table_noise` has each
    table's noise. A noise is `None` where it is not given, and may be empty.
    """

    min_samples: list[int | None]
    tables: list[list[tuple[str, dict[str, int | float] | None]]]
    table_noise: list[dict[str, int | float] | None]
    noise: dict[str, int | float] | None
    files: list[list[MeasuredRecord]]


@st.composite
def noise_tables(draw: st.DrawFn) -> dict[str, int | float] | None:
    """A noise table, or none, with a number of `NOISES` for each of a drawn set of names.

    It is given two times in three, so that two keys' noises for one metric often differ.
    """
    if draw(st.integers(0, 2)) == 0:
        return None
    named = sorted(draw(st.sets(st.sampled_from(NOISE_METRICS))))
    return {metric: draw(st.sampled_from(NOISES)) for metric in named}


def noise_of(project: NoisyProject, key: str, metric: str) -> int | float | None:
    """A key's noise for a metric, by docs/spec.md, "The rules": its row's, or else its table's,
    or else the top level's, or else none.
    """
    for rows, table_noise in zip(project.tables, project.table_noise, strict=True):
        for row_key, row_noise in rows:
            if row_key == key:
                for given in (row_noise, table_noise, project.noise):
                    if given is not None and metric in given:
                        return given[metric]
                return None
    raise AssertionError(key)


def noisy_keys(project: NoisyProject) -> list[str]:
    """The keys in the order of the results: the tables' order, and each table's rows'."""
    return [key for rows in project.tables for key, _ in rows]


@st.composite
def noisy_projects(draw: st.DrawFn) -> NoisyProject:
    """A project that collecting raises no error of, and warns of nothing before step 6."""
    sources = draw(st.integers(1, 3))
    min_samples = [draw(st.sampled_from([None, 1, 2, 3, 10])) for _ in range(sources)]
    keys = list(draw(st.permutations([f"k{i}" for i in range(draw(st.integers(2, 5)))])))
    # each table's rows are a part of the keys drawn in order, so that each has one at least
    split = draw(st.integers(1, len(keys) - 1))
    tables = [
        [(key, draw(noise_tables())) for key in keys[:split]],
        [(key, draw(noise_tables())) for key in keys[split:]],
    ]
    # the noises are drawn first, so that an interval's width can be drawn from its key's
    shell = NoisyProject(
        min_samples, tables, [draw(noise_tables()), draw(noise_tables())], None, []
    )
    project = replace(shell, noise=draw(noise_tables()))
    records: list[list[MeasuredRecord]] = [[] for _ in range(sources)]
    for key in sorted(keys):
        for metric in sorted(draw(st.sets(st.sampled_from(MEASURED_METRICS), min_size=1))):
            source = draw(st.integers(0, sources - 1))
            value = draw(st.sampled_from(MEASURED_VALUES))
            # a number has an interval three times in four, so that two keys' intervals of one
            # metric are often warned of
            if isinstance(value, str) or draw(st.integers(0, 3)) == 0:
                records[source].append(MeasuredRecord(key, metric, value))
                continue
            limit = noise_of(project, key, metric)
            if value != 0 and limit is not None and draw(st.booleans()):
                # exactly the key's noise, and that less and plus 1
                exact = limit * abs(value) / 50
                width = draw(st.sampled_from([exact, exact - 1, exact + 1]))
                below = draw(st.sampled_from([0, width / 2, width]))
                above = width - below
            else:
                below = draw(st.sampled_from(INTERVAL_SIDES))
                above = draw(st.sampled_from(INTERVAL_SIDES))
            low, high = value - below, value + above
            records[source].append(MeasuredRecord(key, metric, value, low, high))
        samples = draw(st.none() | st.integers(1, 12))
        if samples is not None:
            source = draw(st.integers(0, sources - 1))
            records[source].append(MeasuredRecord(key, "samples", samples))
    files = [list(draw(st.permutations(lines))) for lines in records]
    return replace(project, files=files)


def write_noisy_project(root: Path, project: NoisyProject) -> None:
    """Writes a drawn project's `perfhistory.toml` and its sources' files to `root`."""
    settings = 'page = "docs/benchmarks.md"\n'
    if project.noise is not None:
        settings += f"noise = {noise_toml(project.noise)}\n"
    for i, min_samples in enumerate(project.min_samples):
        settings += f'\n[[source]]\nreader = "records"\npath = "s{i}.tsv"\n'
        if min_samples is not None:
            settings += f"min_samples = {min_samples}\n"
    for i, (rows, table_noise) in enumerate(zip(project.tables, project.table_noise, strict=True)):
        written = []
        for key, row_noise in rows:
            given = "" if row_noise is None else f", noise = {noise_toml(row_noise)}"
            written.append(f'{{ key = "{key}"{given} }}')
        settings += f'\n[[table]]\nid = "t{i}"\nshow = false\nrows = [{", ".join(written)}]\n'
        if table_noise is not None:
            settings += f"noise = {noise_toml(table_noise)}\n"
    (root / "perfhistory.toml").write_text(settings, encoding="utf-8")
    write_measured_files(root, project.files)


def noisy_problems(project: NoisyProject) -> list[tuple[int, str, str, MeasuredRecord]]:
    """Each problem of a drawn project's records, each key having its own noise, the keys in the
    order of the tables and their rows.
    """
    return problems_of(
        noisy_keys(project),
        project.min_samples,
        project.files,
        lambda key, metric: noise_of(project, key, metric),
    )


def noisy_warnings(project: NoisyProject) -> list[str]:
    """The warnings of the measurements of a drawn project, each key by its own noise."""
    return grouped_warnings(noisy_problems(project))


def noisy_events(project: NoisyProject, expected: list[str]) -> None:
    """Notes the cases of a key's noise that a drawn project reaches."""
    tables = {key: i for i, rows in enumerate(project.tables) for key, _ in rows}
    rows = {key: row for table in project.tables for key, row in table}
    records = [record for lines in project.files for record in lines]
    warned = [record for row, _, _, record in noisy_problems(project) if row == 3]
    limits = {(record.metric, noise_of(project, record.key, record.metric)) for record in warned}
    if len({metric for metric, _ in limits}) < len(limits):
        event("two noises of one metric")
    for record in records:
        if isinstance(record.value, str):
            continue
        row = rows[record.key] or {}
        table = project.table_noise[tables[record.key]] or {}
        top = project.noise or {}
        if record.metric in row and record.metric in table:
            if row[record.metric] < table[record.metric]:
                event("a row's noise below its table's")
        if record.metric in row and record.metric not in table and record.metric not in top:
            event("a row's noise alone")
        limit = noise_of(project, record.key, record.metric)
        if (
            limit is not None
            and record.value != 0
            and record.low is not None
            and record.high is not None
            and (record.high - record.low) * 50 == limit * abs(record.value)
        ):
            event("an interval of exactly its key's noise")
    if any(": an interval wider" in w and w.endswith(" more") for w in expected):
        event("and {n} more")


@settings(max_examples=300, deadline=None)
@given(noisy_projects())
def test_the_warnings_of_any_noises(project: NoisyProject) -> None:
    """A drawn project collects with no error, and warns of its measurements as the reference,
    each key by its own noise."""
    # hypothesis runs a function's fixture once for all its examples, so each has a directory
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write_noisy_project(root, project)
        warnings: list[str] = []
        collect(root, load_settings(root), "new", warnings.append)
    expected = noisy_warnings(project)
    noisy_events(project, expected)
    assert warnings == expected
