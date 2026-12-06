"""Tests of `readers`, from `docs/spec.md`, "The readers", and `tests/sample/`."""

import json
import re
import shlex
import shutil
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from support import edit_json

from perfhistory.errors import PerfhistoryError
from perfhistory.readers import read_source
from perfhistory.records import Metric, Record
from perfhistory.settings import Command, Source, load_settings

RUN_FIRST = "run the benchmarks first"
PY = shlex.quote(sys.executable)

SMALL_T4 = "target/criterion/query/t4/small/first"
SMALL_T4_SUMMARY = "target/gungraun/on_small/query.t4/summary.json"


def criterion(root: Path) -> Source:
    """The sample's criterion source."""
    return load_settings(root).sources[0]


def gungraun(root: Path) -> Source:
    """The sample's gungraun source."""
    return load_settings(root).sources[1]


def records(root: Path) -> Source:
    """The sample's records source, of the path `target/memory.tsv`."""
    return load_settings(root).sources[2]


def command(text: str) -> Command:
    """A command as the settings make it: its text, split as a POSIX shell would."""
    return Command(text, tuple(shlex.split(text)))


def records_source(
    path: str | None = None, run: str | None = None, rename: tuple[tuple[str, str], ...] = ()
) -> Source:
    """A records source of a path or a command, with its `rename` pairs."""
    return Source(
        reader="records",
        path=path,
        command=None if run is None else command(run),
        key="{function}/{id}",
        rename=tuple((re.compile(pattern), replacement) for pattern, replacement in rename),
        per_element=False,
    )


def python(code: str, *arguments: str) -> str:
    """A command's text that runs `code` in this test's Python, with `arguments` as written."""
    return " ".join([PY, "-c", shlex.quote(code), *arguments])


def printing(text: str) -> str:
    """A command's text that writes `text` to standard output."""
    return python(f"import sys; sys.stdout.write({text!r})")


def read(root: Path, source: Source, baseline: str = "first") -> tuple[list[Record], list[str]]:
    """The records of a source for a baseline, and the warnings given while reading it."""
    warnings: list[str] = []
    result = read_source(root, source, baseline, warnings.append)
    return result, warnings


def error(root: Path, source: Source, baseline: str = "first") -> str:
    """The text of the error that reading a source for a baseline raises."""
    with pytest.raises(PerfhistoryError) as raised:
        read_source(root, source, baseline, lambda _: None)
    return str(raised.value)


def of_key(result: list[Record], key: str) -> list[Record]:
    """The records of one key, in order."""
    return [record for record in result if record.key == key]


# criterion


def test_criterion_of_the_sample(sample: Path) -> None:
    assert read(sample, criterion(sample)) == (
        [
            Record("extra", "time_ns", Metric(1.0, 1.0, 1.0)),
            Record("query/t4/large", "time_ns", Metric(25100000.0, 24940000.0, 25300000.0)),
            Record("query/t4/small", "time_ns", Metric(5376.0, 5280.0, 5488.0)),
            Record("query/t4/small", "elements", Metric(16)),
            # the slope, which the file has, and not the mean of 99999.0
            Record("query/top10/small", "time_ns", Metric(21600.0, 21440.0, 21920.0)),
            Record("query/top10/small", "elements", Metric(16)),
        ],
        [],
    )


def test_criterion_reads_one_baseline(sample: Path) -> None:
    assert read(sample, criterion(sample), "other") == (
        [
            Record("query/t4/small", "time_ns", Metric(4800.0, 4720.0, 4880.0)),
            Record("query/t4/small", "elements", Metric(16)),
        ],
        [],
    )


@pytest.mark.parametrize(
    ("throughput", "expected"),
    [
        ({"Bytes": 1048576}, [("throughput_bytes", 1048576)]),
        ({"BytesDecimal": 1000000}, [("throughput_bytes", 1000000)]),
        (
            {"ElementsAndBytes": {"elements": 16, "bytes": 4096}},
            [("elements", 16), ("throughput_bytes", 4096)],
        ),
        ({"Bits": 8}, []),
        # 0 elements are read as they are: Collecting checks them (docs/spec.md, "criterion")
        ({"Elements": 0}, [("elements", 0)]),
        (
            {"ElementsAndBytes": {"elements": 0, "bytes": 4096}},
            [("elements", 0), ("throughput_bytes", 4096)],
        ),
    ],
    ids=["Bytes", "BytesDecimal", "ElementsAndBytes", "Bits", "Elements-0", "ElementsAndBytes-0"],
)
def test_criterion_bytes(
    sample: Path, throughput: dict[str, Any], expected: list[tuple[str, int]]
) -> None:
    edit_json(
        sample / SMALL_T4 / "benchmark.json",
        lambda data: data.update(throughput=throughput),
    )
    result, warnings = read(sample, criterion(sample))
    assert of_key(result, "query/t4/small") == [
        Record("query/t4/small", "time_ns", Metric(5376.0, 5280.0, 5488.0)),
        *(Record("query/t4/small", metric, Metric(value)) for metric, value in expected),
    ]
    assert warnings == []


# The records of the sample's criterion source for the baseline `first`, but `query/t4/small`'s.
OTHER_CRITERION_RECORDS = [
    Record("extra", "time_ns", Metric(1.0, 1.0, 1.0)),
    Record("query/t4/large", "time_ns", Metric(25100000.0, 24940000.0, 25300000.0)),
    Record("query/top10/small", "time_ns", Metric(21600.0, 21440.0, 21920.0)),
    Record("query/top10/small", "elements", Metric(16)),
]

SMALL_T4_TIME = Record("query/t4/small", "time_ns", Metric(5376.0, 5280.0, 5488.0))

# The records of the sample's `query/t4/small` for the baseline `first`.
SMALL_T4_RECORDS = [SMALL_T4_TIME, Record("query/t4/small", "elements", Metric(16))]


def write_sample_json(directory: Path, iters: list[float]) -> None:
    """Writes criterion's `sample.json` of these `iters` into `directory`."""
    (directory / "sample.json").write_text(
        json.dumps({"sampling_mode": "Linear", "iters": iters, "times": [10.0, 20.0, 30.0]}),
        encoding="utf-8",
    )


# The `iters` of a sample.json: their number, 3, is neither their last, their sum nor their greatest.
ITERS = [5.0, 10.0, 15.0]


@pytest.mark.parametrize(
    ("directory", "iters", "throughput", "expected"),
    [
        (SMALL_T4, ITERS, None, [("elements", 16), ("samples", 3)]),
        # 0 samples are read as they are: Collecting refuses them (docs/spec.md, "criterion")
        (SMALL_T4, [], None, [("elements", 16), ("samples", 0)]),
        (
            SMALL_T4,
            ITERS,
            {"ElementsAndBytes": {"elements": 16, "bytes": 64}},
            [("elements", 16), ("throughput_bytes", 64), ("samples", 3)],
        ),
        # bytes and no elements
        (SMALL_T4, ITERS, {"Bytes": 64}, [("throughput_bytes", 64), ("samples", 3)]),
        # `extra`'s throughput is null: no elements and no bytes
        ("target/criterion/extra/first", ITERS, None, [("samples", 3)]),
    ],
    ids=["three", "none", "after the bytes", "bytes alone", "no throughput"],
)
def test_criterion_samples(
    sample: Path,
    directory: str,
    iters: list[float],
    throughput: dict[str, Any] | None,
    expected: list[tuple[str, int]],
) -> None:
    # docs/spec.md, "criterion": the samples are the number of items of `iters` of the
    # `sample.json` beside the result's `benchmark.json`, and come last, an int, whatever else
    # the result has; the results with no `sample.json` have none
    write_sample_json(sample / directory, iters)
    if throughput is not None:
        edit_json(
            sample / directory / "benchmark.json",
            lambda data: data.update(throughput=throughput),
        )
    key = "extra" if directory.endswith("extra/first") else "query/t4/small"
    records: list[Record] = []
    for record in [*OTHER_CRITERION_RECORDS[:2], *SMALL_T4_RECORDS, *OTHER_CRITERION_RECORDS[2:]]:
        if record.key != key:
            records.append(record)
        elif record.metric == "time_ns":
            records.append(record)
            records.extend(Record(key, metric, Metric(value)) for metric, value in expected)
    result, warnings = read(sample, criterion(sample))
    assert result == records
    assert warnings == []
    # Metric(3.0) compares equal to Metric(3)
    samples = next(record for record in result if record.metric == "samples")
    assert type(samples.value.value) is int


def test_criterion_samples_of_another_baseline(sample: Path) -> None:
    # docs/spec.md, "criterion": the sample.json beside `other`'s benchmark.json is not `first`'s
    write_sample_json(sample / "target/criterion/query/t4/small/other", ITERS)
    assert read(sample, criterion(sample)) == (
        [
            *OTHER_CRITERION_RECORDS[:2],
            *SMALL_T4_RECORDS,
            *OTHER_CRITERION_RECORDS[2:],
        ],
        [],
    )


def test_criterion_order_is_that_of_the_paths_texts(sample: Path) -> None:
    # `-` is before `/`, so `query/t4-x/…` is before `query/t4/…` as texts, and after as parts
    other = sample / "target/criterion/query/t4-x/first"
    shutil.copytree(sample / "target/criterion/query/t4/large/first", other)
    edit_json(
        other / "benchmark.json",
        lambda data: data.update(
            function_id="t4-x",
            value_str=None,
            full_id="query/t4-x",
            directory_name="query/t4-x",
            title="query/t4-x",
        ),
    )
    result, _ = read(sample, criterion(sample))
    assert [record.key for record in result] == [
        "extra",
        "query/t4-x",
        "query/t4/large",
        "query/t4/small",
        "query/t4/small",
        "query/top10/small",
        "query/top10/small",
    ]


def remove_criterion(root: Path) -> None:
    """Removes the criterion source's directory."""
    shutil.rmtree(root / "target/criterion")


def criterion_a_file(root: Path) -> None:
    """Makes the criterion source's path a file."""
    remove_criterion(root)
    (root / "target/criterion").write_text("", encoding="utf-8")


def remove_estimates(root: Path) -> None:
    """Removes the `estimates.json` of `query/t4/small` of the baseline `first`."""
    (root / SMALL_T4 / "estimates.json").unlink()


def unchanged(root: Path) -> None:
    """Changes nothing."""


@pytest.mark.parametrize(
    ("change", "baseline", "message"),
    [
        (remove_criterion, "first", f"missing result: target/criterion; {RUN_FIRST}"),
        (criterion_a_file, "first", f"missing result: target/criterion; {RUN_FIRST}"),
        (
            unchanged,
            "none",
            f"no criterion results for the baseline none under target/criterion; {RUN_FIRST}",
        ),
        (remove_estimates, "first", f"missing result: {SMALL_T4}/estimates.json; {RUN_FIRST}"),
    ],
    ids=["no-directory", "a-file", "no-baseline", "no-estimates"],
)
def test_criterion_errors(
    sample: Path, change: Callable[[Path], None], baseline: str, message: str
) -> None:
    change(sample)
    assert error(sample, criterion(sample), baseline) == message


# gungraun


def test_gungraun_of_the_sample(sample: Path) -> None:
    assert read(sample, gungraun(sample)) == (
        [
            Record("query/t4/large", "instructions", Metric(123456789)),
            Record("query/t4/large", "l1_misses", Metric(35)),
            Record("query/t4/large", "ll_misses", Metric(5)),
            Record("query/missing/small", "instructions", Metric(1)),
            Record("query/missing/small", "l1_misses", Metric(2)),
            Record("query/missing/small", "ll_misses", Metric(1)),
            Record("query/t4/small", "instructions", Metric(32798080)),
            Record("query/t4/small", "l1_misses", Metric(176)),
            Record("query/t4/small", "ll_misses", Metric(16)),
        ],
        ["the counts of query/t4/large are not of the baseline first"],
    )


def test_gungraun_warns_only_for_a_named_baseline(sample: Path) -> None:
    first, _ = read(sample, gungraun(sample))
    assert read(sample, gungraun(sample), "new") == (first, [])
    # a baseline that no summary names warns of each, in the order of the paths
    assert read(sample, gungraun(sample), "other") == (
        first,
        [
            "the counts of query/t4/large are not of the baseline other",
            "the counts of query/missing/small are not of the baseline other",
            "the counts of query/t4/small are not of the baseline other",
        ],
    )
    # only the first of the baselines counts, and not any of them, nor the last
    edit_json(sample / SMALL_T4_SUMMARY, lambda data: data.update(baselines=["other", "first"]))
    assert read(sample, gungraun(sample)) == (
        first,
        [
            "the counts of query/t4/large are not of the baseline first",
            "the counts of query/t4/small are not of the baseline first",
        ],
    )


def test_gungraun_fields(sample: Path) -> None:
    source = replace(gungraun(sample), key="{module}:{function}:{id}:{group}")
    result, _ = read(sample, source)
    assert [record.key for record in result[::3]] == [
        "counts:query:t4:on_large",
        "counts:query:missing:on_small",
        "counts:query:t4:on_small",
    ]

    edit_json(sample / SMALL_T4_SUMMARY, lambda data: data.update(id=None))
    result, _ = read(sample, source)
    assert result[-1].key == "counts:query::on_small"

    edit_json(sample / SMALL_T4_SUMMARY, lambda data: data.pop("id"))
    result, _ = read(sample, source)
    assert result[-1].key == "counts:query::on_small"


def test_a_gungraun_key_is_filled_by_its_fields(sample: Path) -> None:
    source = replace(
        gungraun(sample), path="target/gungraun/on_small", key="{module}::{function}-{id}"
    )
    result, _ = read(sample, source)
    assert of_key(result, "counts::query-t4") == [
        Record("counts::query-t4", "instructions", Metric(32798080)),
        Record("counts::query-t4", "l1_misses", Metric(176)),
        Record("counts::query-t4", "ll_misses", Metric(16)),
    ]


def remove_ir(data: dict[str, Any]) -> None:
    """Takes `Ir` out of a summary."""
    del data["profiles"][0]["data"]["total"]["metrics"]["Ir"]


def version_8_and_no_profiles(data: dict[str, Any]) -> None:
    """Gives a summary the `version` "8", and takes out every count."""
    data["version"] = "8"
    del data["profiles"]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (remove_ir, "no Ir in the summary"),
        (lambda data: data.update(version="8"), 'summary version "8", and perfhistory reads "7"'),
        (lambda data: data.update(version=7), 'summary version 7, and perfhistory reads "7"'),
        (lambda data: data.pop("version"), 'summary version none, and perfhistory reads "7"'),
        # a `version` that is `null` is there, and is written as `json.dumps` writes it
        (lambda data: data.update(version=None), 'summary version null, and perfhistory reads "7"'),
        # the version is checked before anything else of the file is read
        (version_8_and_no_profiles, 'summary version "8", and perfhistory reads "7"'),
    ],
    ids=[
        "no-Ir",
        "version-text-8",
        "version-number-7",
        "no-version",
        "version-null",
        "version-first",
    ],
)
def test_gungraun_errors(
    sample: Path, change: Callable[[dict[str, Any]], None], problem: str
) -> None:
    edit_json(sample / SMALL_T4_SUMMARY, change)
    assert error(sample, gungraun(sample)) == f"{SMALL_T4_SUMMARY}: {problem}"


@pytest.mark.parametrize("count", ["RamHits", "LLhits"])
def test_gungraun_without_cache_counts(sample: Path, count: str) -> None:
    def remove(data: dict[str, Any]) -> None:
        del data["profiles"][0]["data"]["total"]["metrics"][count]

    edit_json(sample / SMALL_T4_SUMMARY, remove)
    result, warnings = read(sample, gungraun(sample))
    assert of_key(result, "query/t4/small") == [
        Record("query/t4/small", "instructions", Metric(32798080)),
    ]
    assert of_key(result, "query/t4/large") == [
        Record("query/t4/large", "instructions", Metric(123456789)),
        Record("query/t4/large", "l1_misses", Metric(35)),
        Record("query/t4/large", "ll_misses", Metric(5)),
    ]
    assert warnings == ["the counts of query/t4/large are not of the baseline first"]


def test_gungraun_reads_the_first_profile(sample: Path) -> None:
    def second_profile(data: dict[str, Any]) -> None:
        counts = {name: {"values": {"new": 1}} for name in ["Ir", "LLhits", "RamHits"]}
        data["profiles"].append({"data": {"total": {"metrics": counts}}})

    edit_json(sample / SMALL_T4_SUMMARY, second_profile)
    result, _ = read(sample, gungraun(sample))
    assert of_key(result, "query/t4/small") == [
        Record("query/t4/small", "instructions", Metric(32798080)),
        Record("query/t4/small", "l1_misses", Metric(176)),
        Record("query/t4/small", "ll_misses", Metric(16)),
    ]


@pytest.mark.parametrize(
    "path",
    ["target/empty", "target/nowhere", "target/memory.tsv", "target/criterion"],
    ids=["an-empty-directory", "no-path", "a-file", "a-directory-of-no-summary"],
)
def test_gungraun_with_no_summary(sample: Path, path: str) -> None:
    (sample / "target/empty").mkdir()
    assert read(sample, replace(gungraun(sample), path=path)) == (
        [],
        [f"no gungraun summary under {path}; run with --save-summary=json"],
    )


# records

MEMORY = [
    Record("query/t4/small", "peak_bytes", Metric(455000)),
    Record("query/t4/large", "peak_bytes", Metric(999999)),
    Record("inputs/small", "file", Metric("small.txt")),
    Record("inputs/small", "words", Metric(1000)),
]


def test_records_from_a_file_and_from_a_command(sample: Path) -> None:
    assert read(sample, records(sample)) == (MEMORY, [])
    # the command runs in the root, where the relative path is found
    cat = python("import sys; sys.stdout.write(open('target/memory.tsv', encoding='utf-8').read())")
    assert read(sample, records_source(run=cat)) == (MEMORY, [])


def test_records_command_passes_its_standard_error_through(
    sample: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    run = python("import sys; sys.stderr.write('note\\n'); print('k\\tm\\t1')")
    assert read(sample, records_source(run=run)) == ([Record("k", "m", Metric(1))], [])
    assert capfd.readouterr().err == "note\n"


def test_records_of_a_baseline(sample: Path) -> None:
    (sample / "target/first.tsv").write_text("k\tm\t1\n", encoding="utf-8")
    source = records_source(path="target/{id}.tsv")
    assert read(sample, source) == ([Record("k", "m", Metric(1))], [])
    assert error(sample, source, "none") == f"missing result: target/none.tsv; {RUN_FIRST}"

    # `{id}` is replaced inside an argument, and the error names the command as written
    run = python(
        "import sys\n"
        "if sys.argv[1] == 'at-none':\n"
        "    sys.exit(3)\n"
        "print(sys.argv[1] + '\\tm\\t1')",
        "at-{id}",
    )
    source = records_source(run=run)
    assert read(sample, source) == ([Record("at-first", "m", Metric(1))], [])
    assert read(sample, source, "new") == ([Record("at-new", "m", Metric(1))], [])
    assert error(sample, source, "none") == f"the command {run} failed: status 3"


EXIT_3 = python("import sys; sys.exit(3)")
MALFORMED = printing("k\tm\t1\nbad\n")


@pytest.mark.parametrize(
    ("path", "run", "message"),
    [
        ("target/absent.tsv", None, f"missing result: target/absent.tsv; {RUN_FIRST}"),
        ("target/criterion", None, f"missing result: target/criterion; {RUN_FIRST}"),
        (None, EXIT_3, f"the command {EXIT_3} failed: status 3"),
        (
            None,
            "no-such-command-of-perfhistory x",
            "the command no-such-command-of-perfhistory x failed: No such file or directory",
        ),
        (None, MALFORMED, f"the output of {MALFORMED}:2: unexpected line 'bad'"),
    ],
    ids=["no-file", "a-directory", "status-3", "no-such-command", "malformed-output"],
)
def test_records_errors(sample: Path, path: str | None, run: str | None, message: str) -> None:
    assert error(sample, records_source(path=path, run=run)) == message


def test_records_errors_of_a_file(sample: Path) -> None:
    (sample / "target/memory.tsv").write_text("k\tm\t1\nbad\n", encoding="utf-8")
    assert error(sample, records(sample)) == "target/memory.tsv:2: unexpected line 'bad'"
    (sample / "target/first.tsv").write_text("bad\n", encoding="utf-8")
    # the origin is the path with its `{id}` replaced
    source = records_source(path="target/{id}.tsv")
    assert error(sample, source) == "target/first.tsv:1: unexpected line 'bad'"


@pytest.mark.parametrize("end", ["\r", "\r\n", "\n"], ids=["CR", "CRLF", "LF"])
def test_a_records_file_with_carriage_returns(sample: Path, end: str) -> None:
    # docs/spec.md, "The command": a records file is read with universal newlines
    memory = sample / "target/memory.tsv"
    memory.write_bytes(memory.read_bytes().replace(b"\n", end.encode("utf-8")))
    assert read(sample, records(sample)) == (MEMORY, [])


def test_a_records_command_with_carriage_returns(sample: Path) -> None:
    # and so is what a records source's command writes
    source = records_source(run=printing("a\tm\t1\rb\tm\t2\r"))
    assert read(sample, source) == ([Record("a", "m", Metric(1)), Record("b", "m", Metric(2))], [])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # a \r inside a field ends its line, and what follows it is a line of its own
        (b"inputs/small\tfile\tsmall\rtxt\n", "target/memory.tsv:2: unexpected line 'txt'"),
        # a \r\n is one line end, so the line after it is the second
        (b"inputs/small\tfile\tsmall\r\nbad\r\n", "target/memory.tsv:2: unexpected line 'bad'"),
    ],
    ids=["CR in a field", "the line after a CRLF"],
)
def test_a_carriage_return_inside_a_field(sample: Path, text: bytes, expected: str) -> None:
    # docs/spec.md, "The command": a records file is read with universal newlines, so a {line}
    # counts the lines after the translation
    (sample / "target/memory.tsv").write_bytes(text)
    assert error(sample, records(sample)) == expected


def test_rename(sample: Path) -> None:
    # each pair in order: the second matches only what the first made
    (sample / "target/first.tsv").write_text("a/b\tm\t1\n", encoding="utf-8")
    source = records_source(path="target/{id}.tsv", rename=(("a", "b"), ("b/b", "c")))
    assert read(sample, source) == ([Record("c", "m", Metric(1))], [])

    # two keys made one, whatever their metrics
    (sample / "target/first.tsv").write_text("x/1\tm\t1\nx/2\tn\t2\n", encoding="utf-8")
    source = records_source(path="target/{id}.tsv", rename=(("/[0-9]", ""),))
    assert error(sample, source) == "target/first.tsv: two results are named x"

    run = printing("x/1\tm\t1\nx/2\tm\t2\n")
    source = records_source(run=run, rename=(("/[0-9]", ""),))
    assert error(sample, source) == f"the output of {run}: two results are named x"

    # a criterion source's keys are renamed too
    source = replace(criterion(sample), rename=((re.compile("^query/"), "q/"),))
    result, _ = read(sample, source)
    assert [record.key for record in result] == [
        "extra",
        "q/t4/large",
        "q/t4/small",
        "q/t4/small",
        "q/top10/small",
        "q/top10/small",
    ]

    # the origin of a criterion source's error is its path as the settings give it
    source = replace(criterion(sample), rename=((re.compile("/(small|large)$"), ""),))
    assert error(sample, source) == "target/criterion: two results are named query/t4"

    # and of a gungraun source's, two summaries made one key by its template
    source = replace(gungraun(sample), key="{function}/{id}")
    assert error(sample, source) == "target/gungraun: two results are named query/t4"
