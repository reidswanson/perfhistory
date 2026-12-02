"""Tests of `history`, from `docs/spec.md`, "The history", and `tests/sample/`."""

import errno
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest
from support import EXPECTED, entry, result

from perfhistory.collect import Result, collect
from perfhistory.errors import PerfhistoryError
from perfhistory.history import (
    Entry,
    History,
    as_recorded,
    load_history,
    read_history,
    record_entry,
    rename_key,
    write_all,
)
from perfhistory.records import Metric, read_records
from perfhistory.settings import Artifact, Settings, load_settings

HISTORY = "docs/history.csv"
HEADER = "id,date,machine,entry,section,key,metric,value,low,high\n"

# The start of a row of the entry `e`, up to its `metric`, for the cases of reading.
ROW = "e,2026-11-27 10:00,box,t,s,k,"


def sample_entry(root: Path, baseline: str, date: str, text: str) -> Entry:
    """The sample's results for a baseline, collected, as an entry on the machine `box`."""
    results = collect(root, load_settings(root), baseline, lambda _: None)
    return Entry(baseline, date, "box", text, tuple(results))


def first_entry(root: Path) -> Entry:
    """The sample's entry `first`, as docs/spec.md, "A worked example", records it."""
    return sample_entry(root, "first", "2026-11-27 10:00", "The first entry")


def second_entry(root: Path) -> Entry:
    """The sample's entry `second`, of the baseline that the fixture `second` makes."""
    return sample_entry(root, "second", "2026-11-28 10:00", "Faster")


def history_file(root: Path) -> Path:
    """The sample's history file."""
    return root / HISTORY


def lines(root: Path) -> list[str]:
    """The lines of the sample's history file, without their line ends."""
    return history_file(root).read_text(encoding="utf-8").split("\n")[:-1]


def load(root: Path) -> History:
    """The sample's history, loaded."""
    return load_history(root, load_settings(root))


def record(root: Path, new: Entry) -> None:
    """Records an entry in the sample's history."""
    record_entry(root, load_settings(root), new)


def test_recording_the_sample(sample: Path) -> None:
    record(sample, first_entry(sample))
    assert history_file(sample).read_bytes() == (EXPECTED / "history.csv").read_bytes()
    assert (sample / "docs/bounds.tsv").read_bytes() == (sample / "target/bounds.tsv").read_bytes()
    # each file is moved from its `.tmp`, and none is left
    assert list(sample.rglob("*.tmp")) == []


def test_reading_gives_the_entry_back(sample: Path) -> None:
    recorded = first_entry(sample)
    record(sample, recorded)
    history = load(sample)
    assert len(history.entries) == 1
    [read] = history.entries
    assert (read.id, read.date, read.machine, read.text) == (
        "first",
        "2026-11-27 10:00",
        "box",
        "The first entry",
    )
    assert read.results == recorded.results
    # `==` of two dicts ignores their order, which the rows give
    assert [list(r.metrics) for r in read.results] == [list(r.metrics) for r in recorded.results]
    # collecting divides 5376.0 by 16, a float; reading the field `336` gives an int
    time = read.results[0].metrics["time_ns"]
    assert recorded.results[0].metrics["time_ns"].value == 336.0
    assert type(time.value) is int
    assert time.value == 336
    file = read.results[3].metrics["file"]
    assert file.value == "small.txt"
    assert isinstance(file.value, str)


def test_a_missing_file_is_an_empty_history(sample: Path) -> None:
    assert not history_file(sample).exists()
    assert load(sample) == History(())


def test_a_header_alone_is_an_empty_history() -> None:
    assert read_history(HEADER, HISTORY) == History(())


def test_recording_again_replaces_and_moves_last(sample: Path) -> None:
    record(sample, entry("first", result("a", m=Metric(1)), result("b", m=Metric(2))))
    record(sample, entry("second", result("a", m=Metric(3))))
    again = entry("first", result("b", n=Metric(4)), text="again")
    record(sample, again)
    history = load(sample)
    assert [e.id for e in history.entries] == ["second", "first"]
    assert history.entries[1] == again
    assert lines(sample) == [
        HEADER.removesuffix("\n"),
        "second,2026-11-27 10:00,box,t,s,a,m,3,,",
        "first,2026-11-27 10:00,box,again,s,b,n,4,,",
    ]


def test_the_rows_of_a_key_need_not_be_together() -> None:
    text = (
        HEADER
        + "e,2026-11-27 10:00,box,t,s1,a,x,1,,\n"
        + "e,2026-11-27 10:00,box,t,s1,b,x,2,,\n"
        + "e,2026-11-27 10:00,box,t,s2,a,y,3,,\n"
    )
    [read] = read_history(text, HISTORY).entries
    assert read.results == (
        Result("s1", "a", {"x": Metric(1), "y": Metric(3)}),
        Result("s1", "b", {"x": Metric(2)}),
    )
    assert list(read.results[0].metrics) == ["x", "y"]


def test_the_rows_of_an_entry_need_not_be_together(sample: Path) -> None:
    rows = [
        "e,2026-11-27 10:00,box,t,s,a,m,1,,",
        "f,2026-11-27 11:00,box,v,s,a,m,2,,",
        "e,2026-11-28 10:00,other,u,s,b,m,3,,",
    ]
    text = HEADER + "".join(row + "\n" for row in rows)
    e, f = read_history(text, HISTORY).entries
    assert (e.id, f.id) == ("e", "f")
    # an entry's date, machine and text are its first row's
    assert (e.date, e.machine, e.text) == ("2026-11-27 10:00", "box", "t")
    assert e.results == (Result("s", "a", {"m": Metric(1)}), Result("s", "b", {"m": Metric(3)}))

    history_file(sample).parent.mkdir(parents=True, exist_ok=True)
    history_file(sample).write_text(text, encoding="utf-8")
    record(sample, entry("g", result("k", m=Metric(4))))
    assert lines(sample) == [
        HEADER.removesuffix("\n"),
        *rows,
        "g,2026-11-27 10:00,box,t,s,k,m,4,,",
    ]


def test_points() -> None:
    history = History(
        (
            entry("a", result("k", m=Metric(3))),
            entry("b", result("k", other=Metric(1))),
            entry("c", result("k", m=Metric("x"))),
            entry("d", result("j", m=Metric(9))),
            entry("e", result("k", m=Metric(1.5, 1, 2))),
            entry("f", result("k", m=Metric(2))),
        )
    )
    assert history.points("k", "m") == [3, 1.5, 2]
    assert history.points("k", "none") == []
    assert History(()).points("k", "m") == []


def test_points_of_a_key_after_another() -> None:
    # the key is found among an entry's results wherever it is, after another key too
    history = History((entry("a", result("j", m=Metric(9)), result("k", m=Metric(3))),))
    assert history.points("k", "m") == [3]


def test_line_ends_inside_a_field_are_kept(sample: Path) -> None:
    # docs/spec.md, "The command": the history is read by csv with its line ends as they are,
    # so a `\r\n` or a `\r` inside a quoted field is not read as `\n`; a column of the project's
    # own may hold one ("Reading"), and is written back as it was read ("Writing")
    header = HEADER.removesuffix("\n") + ",notes\n"
    text = header + '"e",2026-11-27 10:00,box,t,s,k,m,1,,,"a\r\nb\rc"\r\n'
    assert read_history(text, HISTORY).entries[0].text == "t"
    history_file(sample).parent.mkdir(parents=True, exist_ok=True)
    history_file(sample).write_bytes(text.encode("utf-8"))
    record(sample, entry("f", result("k", m=Metric(2))))
    assert history_file(sample).read_bytes() == (
        header + 'e,2026-11-27 10:00,box,t,s,k,m,1,,,"a\r\nb\rc"\n'
        "f,2026-11-27 10:00,box,t,s,k,m,2,,,\n"
    ).encode("utf-8")


# Each case: the history's text, and the error that reading it gives.
READ_ERRORS = [
    pytest.param(
        "",
        "docs/history.csv: the header has no column id",
        id="empty-file",
    ),
    pytest.param(
        "id,date,machine,entry,section,metric,value,low,high\n",
        "docs/history.csv: the header has no column key",
        id="no-key",
    ),
    pytest.param(
        "id,date,machine,entry,section,metric,low,high\n",
        "docs/history.csv: the header has no column key",
        id="no-key-and-no-value",
    ),
    pytest.param(
        "id,date,machine,entry,section,key,metric,value,low,high,id\n",
        "docs/history.csv: the header has the column id twice",
        id="id-twice",
    ),
    pytest.param(
        "id,date,machine,entry,section,metric,value,low,high,id\n",
        "docs/history.csv: the header has no column key",
        id="no-key-before-id-twice",
    ),
    pytest.param(
        HEADER.removesuffix("\n") + ",name,name\n",
        "docs/history.csv: the header has the column name twice",
        id="other-column-twice",
    ),
    pytest.param(
        HEADER + "e,2026-11-27 10:00,box,t,s,k,m,1,\n",
        "docs/history.csv:2: expected 10 fields",
        id="nine-fields",
    ),
    pytest.param(
        HEADER + ROW + "m,1,,,x\n",
        "docs/history.csv:2: expected 10 fields",
        id="eleven-fields",
    ),
    pytest.param(
        "id,date,entry,section,key,metric,value,low,high\nold,2026-11-01 10:00,box,Old,s,k,m,1,,\n",
        "docs/history.csv:2: expected 9 fields",
        id="ten-fields-under-nine",
    ),
    pytest.param(
        HEADER + ROW + "m,,,\n",
        "docs/history.csv:2: value is empty",
        id="empty-value",
    ),
    pytest.param(
        HEADER + ROW + "m,1,x,2\n",
        "docs/history.csv:2: low is not a number",
        id="low-x",
    ),
    pytest.param(
        HEADER + ROW + "m,1,x,y\n",
        "docs/history.csv:2: low is not a number",
        id="low-before-high-not-numbers",
    ),
    pytest.param(
        HEADER + ROW + "m,1,0,1e999\n",
        "docs/history.csv:2: high is not a number",
        id="high-too-large",
    ),
    pytest.param(
        HEADER + ROW + "m," + "0" * 640 + "1,,\n",
        "docs/history.csv:2: value has more than 640 digits",
        id="value-641-digits",
    ),
    pytest.param(
        HEADER + ROW + "m,1,0," + "0" * 640 + "1\n",
        "docs/history.csv:2: high has more than 640 digits",
        id="high-641-digits",
    ),
    pytest.param(
        HEADER + ROW + "m,1," + "0" * 640 + "1," + "0" * 640 + "1\n",
        "docs/history.csv:2: low has more than 640 digits",
        id="low-before-high-641-digits",
    ),
    pytest.param(
        HEADER + ROW + "m,1,0,\n",
        "docs/history.csv:2: low and high must be given together",
        id="low-alone",
    ),
    pytest.param(
        HEADER + ROW + "m,1,,2\n",
        "docs/history.csv:2: low and high must be given together",
        id="high-alone",
    ),
    pytest.param(
        HEADER + ROW + "m,1,,\n" + ROW + "n,1,,\n" + ROW + "m,2,,\n",
        "docs/history.csv:4: m of k is given twice in the entry e",
        id="twice",
    ),
    pytest.param(
        HEADER + ROW + "m,1,,\n" + ROW + "m,,,\n",
        "docs/history.csv:3: value is empty",
        id="empty-value-before-twice",
    ),
    pytest.param(
        HEADER + ROW + "m,abc,1,2\n",
        "docs/history.csv:2: low and high must be empty for a text",
        id="text-with-interval",
    ),
    pytest.param(
        HEADER + ROW + "m,abc,x,y\n",
        "docs/history.csv:2: low and high must be empty for a text",
        id="text-before-not-numbers",
    ),
    pytest.param(
        HEADER + ROW + "m,abc,0,\n",
        "docs/history.csv:2: low and high must be empty for a text",
        id="text-before-together",
    ),
    pytest.param(
        HEADER + ROW + "m,1,x,\n",
        "docs/history.csv:2: low is not a number",
        id="not-a-number-before-together",
    ),
    pytest.param(
        HEADER + ROW + "m,1," + "0" * 640 + "1,\n",
        "docs/history.csv:2: low has more than 640 digits",
        id="641-digits-before-together",
    ),
    pytest.param(
        HEADER + ROW + "m," + "0" * 640 + "1,1,2\n",
        "docs/history.csv:2: value has more than 640 digits",
        id="641-digits-before-text",
    ),
    pytest.param(
        HEADER + ROW + "m,1,,\n" + "\n" + ROW + "n,,,\n",
        "docs/history.csv:4: value is empty",
        id="empty-line-counted",
    ),
    pytest.param(
        # the row ends on line 3, which csv.reader's line_num gives once the row is read; the
        # line break is in a column of the project's own, which may hold one
        HEADER.removesuffix("\n") + ",notes\n" + ROW + 'm,,,,"two\nlines"\n',
        "docs/history.csv:3: value is empty",
        id="row-of-two-lines",
    ),
    pytest.param(
        HEADER + 'e,2026-11-27 10:00,box,"two\nlines",s,k,m,1,,\n',
        "docs/history.csv:3: entry holds a line break",
        id="a-line-break-in-the-entry",
    ),
    pytest.param(
        HEADER + ROW + 'm,"a\rb",,\n',
        "docs/history.csv:3: value holds a line break",
        id="a-lone-cr-in-a-value",
    ),
    pytest.param(
        # value comes after machine in the header, whatever the file's order
        "value,id,date,machine,entry,section,key,metric,low,high\n"
        '"1\n",e,2026-11-27 10:00,"b\r\nox",t,s,k,m,,\n',
        "docs/history.csv:4: machine holds a line break",
        id="the-first-column-in-the-header-s-order",
    ),
    pytest.param(
        HEADER + 'e,2026-11-27 10:00,box,t,s,"k\nx",m,,,\n',
        "docs/history.csv:3: key holds a line break",
        id="a-line-break-before-an-empty-value",
    ),
    pytest.param(
        HEADER + 'e,2026-11-27 10:00,box,t,s,"k\nx",m,1,\n',
        "docs/history.csv:3: expected 10 fields",
        id="too-few-fields-before-a-line-break",
    ),
]


@pytest.mark.parametrize(("text", "message"), READ_ERRORS)
def test_read_errors(text: str, message: str) -> None:
    with pytest.raises(PerfhistoryError) as raised:
        read_history(text, HISTORY)
    assert str(raised.value) == message


def test_a_text_that_reads_as_a_number_is_kept(sample: Path) -> None:
    read_back = read_records("k\ta\t007\nk\tb\t1.10\n", "x")
    metrics = {one.metric: one.value for one in read_back}
    record(sample, entry("e", Result("s", "k", metrics)))
    assert lines(sample)[1:] == [
        "e,2026-11-27 10:00,box,t,s,k,a,007,,",
        "e,2026-11-27 10:00,box,t,s,k,b,1.10,,",
    ]
    [read] = load(sample).entries
    a = read.results[0].metrics["a"]
    b = read.results[0].metrics["b"]
    assert (a.value, a.text) == (7, "007")
    assert type(a.value) is int
    assert (b.value, b.text) == (1.1, "1.10")

    [large] = read_history(HEADER + ROW + "m,1e999,,\n", HISTORY).entries
    assert large.results[0].metrics["m"].value == "1e999"


def test_other_rows_are_kept_as_read(sample: Path) -> None:
    old = "old,2026-11-01 10:00,box,Old,s,k,m,2.25347e+06,,"
    history_file(sample).parent.mkdir(parents=True, exist_ok=True)
    history_file(sample).write_text(HEADER + old + "\n", encoding="utf-8")
    record(sample, entry("e", result("k", m=Metric(1))))
    assert lines(sample) == [
        HEADER.removesuffix("\n"),
        old,
        "e,2026-11-27 10:00,box,t,s,k,m,1,,",
    ]
    value = load(sample).entries[0].results[0].metrics["m"].value
    assert value == 2253470.0
    assert isinstance(value, float)


def test_a_history_with_no_machine_column(sample: Path) -> None:
    history_file(sample).parent.mkdir(parents=True, exist_ok=True)
    history_file(sample).write_text(
        "id,date,entry,section,key,metric,value,low,high\n"
        "old,2026-11-01 10:00,Old,s,k,m,1,0.5,1.5\n"
        "older,2026-10-01 10:00,Older,s,k,m,2,,\n",
        encoding="utf-8",
    )
    assert [e.machine for e in load(sample).entries] == ["unnamed", "unnamed"]
    record(sample, entry("e", result("k", m=Metric(3))))
    assert lines(sample) == [
        HEADER.removesuffix("\n"),
        "old,2026-11-01 10:00,unnamed,Old,s,k,m,1,0.5,1.5",
        "older,2026-10-01 10:00,unnamed,Older,s,k,m,2,,",
        "e,2026-11-27 10:00,box,t,s,k,m,3,,",
    ]


def test_columns_are_read_by_name(sample: Path) -> None:
    in_order = HEADER + "old,2026-11-01 10:00,box,Old,s,k,m,1,0.5,1.5\n"
    shuffled = (
        "key,name,high,id,metric,value,low,machine,section,entry,date\n"
        "k,The k,1.5,old,m,1,0.5,box,s,Old,2026-11-01 10:00\n"
    )
    assert read_history(shuffled, HISTORY) == read_history(in_order, HISTORY)

    history_file(sample).parent.mkdir(parents=True, exist_ok=True)
    history_file(sample).write_text(shuffled, encoding="utf-8")
    record(sample, entry("e", result("k", m=Metric(3))))
    assert lines(sample) == [
        "id,date,machine,entry,section,key,metric,value,low,high,name",
        "old,2026-11-01 10:00,box,Old,s,k,m,1,0.5,1.5,The k",
        "e,2026-11-27 10:00,box,t,s,k,m,3,,,",
    ]


def test_rename_key(second: Path) -> None:
    sample = second
    record(sample, first_entry(sample))
    record(sample, second_entry(sample))
    settings = load_settings(sample)
    before = history_file(sample).read_text(encoding="utf-8")

    assert rename_key(sample, settings, "query/t4/small", "query/threshold4/small") == 12
    after = history_file(sample).read_text(encoding="utf-8")
    assert after == before.replace(",query/t4/small,", ",query/threshold4/small,")
    assert after.count(",query/threshold4/small,") == 12
    assert load(sample).points("query/threshold4/small", "time_ns") == [336, 300]
    assert load(sample).points("query/t4/small", "time_ns") == []

    with pytest.raises(PerfhistoryError) as raised:
        rename_key(sample, settings, "query/t4/small", "query/x/small")
    assert str(raised.value) == "no key query/t4/small in docs/history.csv"
    assert history_file(sample).read_text(encoding="utf-8") == after

    rename_key(sample, settings, "query/threshold4/small", "query/t4/small")
    with pytest.raises(PerfhistoryError) as raised:
        rename_key(sample, settings, "query/t4/small", "query/top10/small")
    assert str(raised.value) == "the entry first has both query/t4/small and query/top10/small"
    assert history_file(sample).read_text(encoding="utf-8") == before


def test_rename_key_with_no_history(sample: Path) -> None:
    with pytest.raises(PerfhistoryError) as raised:
        rename_key(sample, load_settings(sample), "a", "b")
    assert str(raised.value) == "no key a in docs/history.csv"
    assert not history_file(sample).exists()


FAULTY = HEADER + ROW + "m,,,\n"


@pytest.mark.parametrize("path", [HISTORY, "deep/er/history.csv"])
def test_a_faulty_file_on_disk(sample: Path, path: str) -> None:
    settings: Settings = replace(load_settings(sample), history=path)
    file = sample / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(FAULTY, encoding="utf-8")
    message = f"{path}:2: value is empty"
    with pytest.raises(PerfhistoryError) as raised:
        load_history(sample, settings)
    assert str(raised.value) == message
    with pytest.raises(PerfhistoryError) as raised:
        record_entry(sample, settings, entry("g", result("k", m=Metric(1))))
    assert str(raised.value) == message
    with pytest.raises(PerfhistoryError) as raised:
        rename_key(sample, settings, "k", "j")
    assert str(raised.value) == message
    assert file.read_text(encoding="utf-8") == FAULTY
    assert not (sample / "docs/bounds.tsv").exists()
    assert list(sample.rglob("*.tmp")) == []


def test_small_numbers_stay_numbers(sample: Path) -> None:
    record(sample, entry("e", result("k", a=Metric(0.00005), b=Metric(1e-07))))
    assert lines(sample)[1:] == [
        "e,2026-11-27 10:00,box,t,s,k,a,0.00005,,",
        "e,2026-11-27 10:00,box,t,s,k,b,0.0000001,,",
    ]
    metrics = load(sample).entries[0].results[0].metrics
    assert metrics["a"].value == 0.00005
    assert metrics["b"].value == 1e-07


def test_directories_are_made(sample: Path) -> None:
    settings: Settings = replace(
        load_settings(sample),
        history="deep/er/history.csv",
        artifacts=(Artifact(source="target/bounds.tsv", to="out/of/sight/bounds.tsv"),),
    )
    record_entry(sample, settings, entry("e", result("k", m=Metric(1))))
    assert (sample / "deep/er/history.csv").is_file()
    assert (sample / "out/of/sight/bounds.tsv").read_bytes() == b"bound\t1\n"


def test_a_missing_artifact_writes_nothing(sample: Path) -> None:
    record(sample, entry("first", result("k", m=Metric(1))))
    history_before = history_file(sample).read_bytes()
    bounds_before = (sample / "docs/bounds.tsv").read_bytes()
    (sample / "target/bounds.tsv").unlink()
    with pytest.raises(PerfhistoryError) as raised:
        record(sample, entry("second", result("k", m=Metric(2))))
    assert str(raised.value) == "missing result: target/bounds.tsv; run the benchmarks first"
    assert history_file(sample).read_bytes() == history_before
    assert (sample / "docs/bounds.tsv").read_bytes() == bounds_before
    assert list(sample.rglob("*.tmp")) == []


# The second artifact of two: one that is not there, and one that is a directory.
SECOND_ARTIFACTS = [
    pytest.param("target/missing.tsv", id="missing"),
    pytest.param("target", id="directory"),
]


@pytest.mark.parametrize("source", SECOND_ARTIFACTS)
def test_one_missing_artifact_of_two_writes_nothing(sample: Path, source: str) -> None:
    settings: Settings = replace(
        load_settings(sample),
        artifacts=(
            Artifact(source="target/bounds.tsv", to="docs/bounds.tsv"),
            Artifact(source=source, to="docs/missing.tsv"),
        ),
    )
    with pytest.raises(PerfhistoryError) as raised:
        record_entry(sample, settings, entry("e", result("k", m=Metric(1))))
    assert str(raised.value) == f"missing result: {source}; run the benchmarks first"
    assert not history_file(sample).exists()
    assert not (sample / "docs/bounds.tsv").exists()
    assert not (sample / "docs/missing.tsv").exists()
    assert list(sample.rglob("*.tmp")) == []


def test_an_entry_of_no_results_writes_nothing(sample: Path) -> None:
    # docs/spec.md, "Writing": looked for after the history is read, and before the artifacts
    (sample / "target/bounds.tsv").unlink()
    with pytest.raises(PerfhistoryError) as raised:
        record(sample, entry("first"))
    assert str(raised.value) == "no result to record for first"
    assert not history_file(sample).exists()
    assert not (sample / "docs/bounds.tsv").exists()
    assert list(sample.rglob("*.tmp")) == []

    # recording an id again with no results keeps its rows
    (sample / "target/bounds.tsv").write_bytes(b"bound\t1\n")
    record(sample, entry("first", result("k", m=Metric(1))))
    history_before = history_file(sample).read_bytes()
    (sample / "target/bounds.tsv").write_bytes(b"bound\t2\n")
    with pytest.raises(PerfhistoryError) as raised:
        record(sample, entry("first"))
    assert str(raised.value) == "no result to record for first"
    assert history_file(sample).read_bytes() == history_before
    assert (sample / "docs/bounds.tsv").read_bytes() == b"bound\t1\n"
    assert list(sample.rglob("*.tmp")) == []

    # a faulty history is reported before an entry of no results
    history_file(sample).write_text(FAULTY, encoding="utf-8")
    with pytest.raises(PerfhistoryError) as raised:
        record(sample, entry("first"))
    assert str(raised.value) == f"{HISTORY}:2: value is empty"


def test_an_artifact_is_copied_again(sample: Path) -> None:
    record(sample, entry("first", result("k", m=Metric(1))))
    (sample / "target/bounds.tsv").write_bytes(b"bound\t2\n")
    record(sample, entry("second", result("k", m=Metric(2))))
    assert (sample / "docs/bounds.tsv").read_bytes() == b"bound\t2\n"


def test_a_move_that_fails_leaves_the_history(sample: Path) -> None:
    record(sample, entry("first", result("k", m=Metric(1))))
    before = history_file(sample).read_bytes()
    # an artifact's `to` that is a directory, which no file can be moved over
    (sample / "docs/out").mkdir()
    (sample / "docs/out/kept.txt").write_bytes(b"kept\n")
    settings: Settings = replace(
        load_settings(sample),
        artifacts=(Artifact(source="target/bounds.tsv", to="docs/out"),),
    )
    # docs/spec.md, "Writing", names no such condition, so the error is Python's own
    with pytest.raises(OSError):
        record_entry(sample, settings, entry("second", result("k", m=Metric(2))))
    assert history_file(sample).read_bytes() == before
    assert (sample / "docs/out/kept.txt").read_bytes() == b"kept\n"
    assert list(sample.rglob("*.tmp")) == []


def test_a_move_that_fails_after_one_that_did_not(sample: Path) -> None:
    record(sample, entry("first", result("k", m=Metric(1))))
    before = history_file(sample).read_bytes()
    # the first artifact is moved; the second's `to` is a directory, which no file can be
    # moved over; docs/spec.md, "Writing": the history is left as it was and no `.tmp` is left
    (sample / "docs/out").mkdir()
    settings: Settings = replace(
        load_settings(sample),
        artifacts=(
            Artifact(source="target/bounds.tsv", to="docs/moved.tsv"),
            Artifact(source="target/bounds.tsv", to="docs/out"),
        ),
    )
    with pytest.raises(OSError):
        record_entry(sample, settings, entry("second", result("k", m=Metric(2))))
    assert (sample / "docs/moved.tsv").is_file()
    assert history_file(sample).read_bytes() == before
    assert list(sample.rglob("*.tmp")) == []


def test_a_comma_and_a_quote_in_the_text_of_an_entry(sample: Path) -> None:
    text = 'Faster, "much" faster'
    record(sample, entry("e", result("k", m=Metric(1)), text=text))
    assert load(sample).entries[0].text == text


def test_the_file_has_no_carriage_return(sample: Path) -> None:
    record(sample, first_entry(sample))
    assert b"\r" not in history_file(sample).read_bytes()


def test_a_field_longer_than_csv_reads_by_default(sample: Path) -> None:
    # docs/spec.md, "Reading": a field of any length is read, and csv's default limit is 131072
    long = "x" * 131_073
    text = Metric("y" * 131_073)
    record(sample, entry("e", result("k", m=Metric(1), t=text), text=long))
    read = load(sample).entries[0]
    assert read.text == long
    assert read.results[0].metrics["t"] == text
    record(sample, entry("f", result("k", m=Metric(2))))
    assert [e.id for e in load(sample).entries] == ["e", "f"]


def test_each_tmp_is_flushed_to_disk_before_any_move(
    sample: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "Writing": each `.tmp` is flushed to disk before any is moved
    events: list[tuple[str, int]] = []
    real_fsync = os.fsync
    real_replace = Path.replace

    def fsync(fd: int) -> None:
        events.append(("fsync", os.fstat(fd).st_ino))
        real_fsync(fd)

    def replace_path(self: Path, target: str | os.PathLike[str]) -> Path:
        events.append(("replace", self.stat().st_ino))
        return real_replace(self, target)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(Path, "replace", replace_path)
    record(sample, first_entry(sample))
    moved = [ino for kind, ino in events if kind == "replace"]
    synced = [ino for kind, ino in events if kind == "fsync"]
    first_move = next(i for i, (kind, _) in enumerate(events) if kind == "replace")
    assert all(kind == "fsync" for kind, _ in events[:first_move])
    assert sorted(moved) == sorted(synced)
    assert sorted(moved) == sorted(
        [history_file(sample).stat().st_ino, (sample / "docs/bounds.tsv").stat().st_ino]
    )


def test_the_file_is_utf_8(sample: Path) -> None:
    text = "1 µs — faster"
    record(sample, entry("e", result("k", m=Metric(1)), text=text))
    assert text.encode("utf-8") in history_file(sample).read_bytes()
    assert load(sample).entries[0].text == text


def test_as_recorded_is_what_the_history_gives(sample: Path) -> None:
    # docs/spec.md, "Comparing": a run's results are compared as the history would give them
    recorded = first_entry(sample)
    record(sample, recorded)
    [read] = load(sample).entries
    expected = [as_recorded(r) for r in recorded.results]
    assert expected == list(read.results)
    for got, want in zip(expected, read.results, strict=True):
        assert list(got.metrics) == list(want.metrics)
        for name, metric in got.metrics.items():
            other = want.metrics[name]
            assert type(metric.value) is type(other.value), (got.key, name)
            assert type(metric.low) is type(other.low), (got.key, name)
            assert type(metric.high) is type(other.high), (got.key, name)
            assert metric.text == other.text, (got.key, name)


AS_RECORDED: list[tuple[str, Metric, Metric, type, str]] = [
    # a float of a whole number is written `336`, which reads as an int
    ("whole-float", Metric(336.0), Metric(336), int, "336"),
    # six significant digits
    ("six-digits", Metric(0.1234567), Metric(0.123457), float, "0.123457"),
    # each bound as the history writes it, read back
    ("bounds", Metric(1.5, 1.0000004, 2.0), Metric(1.5, 1, 2), float, "1.5"),
    ("text", Metric("small.txt"), Metric("small.txt"), str, "small.txt"),
    # a value read is written as it was read
    ("kept-text", Metric(7, text="007"), Metric(7), int, "007"),
]


@pytest.mark.parametrize(
    ("metric", "expected", "kind", "text"),
    [case[1:] for case in AS_RECORDED],
    ids=[case[0] for case in AS_RECORDED],
)
def test_as_recorded(metric: Metric, expected: Metric, kind: type, text: str) -> None:
    # docs/spec.md, "Comparing" and "Formats"
    got = as_recorded(Result("search", "query/t4/small", {"m": metric}))
    assert (got.section, got.key, list(got.metrics)) == ("search", "query/t4/small", ["m"])
    [read] = got.metrics.values()
    assert read == expected
    assert type(read.value) is kind
    assert read.text == text
    for bound, want in ((read.low, expected.low), (read.high, expected.high)):
        assert type(bound) is type(want)


def test_write_all(tmp_path: Path) -> None:
    # docs/spec.md, "Writing": a file's directory is made with its parents, and no `.tmp` is left
    one = tmp_path / "a/b/one.txt"
    two = tmp_path / "c/d/two.txt"
    write_all([(one, b"one\n"), (two, b"two\n")])
    assert one.read_bytes() == b"one\n"
    assert two.read_bytes() == b"two\n"
    assert list(tmp_path.rglob("*.tmp")) == []
    # a directory that is not empty, which no file can be moved over; the error is Python's own,
    # the moves stop there, and the `.tmp` of the file not yet moved is removed too
    (tmp_path / "full").mkdir()
    (tmp_path / "full/kept.txt").write_bytes(b"kept\n")
    with pytest.raises(OSError):
        write_all([(tmp_path / "full", b"x\n"), (one, b"again\n")])
    assert (tmp_path / "full/kept.txt").read_bytes() == b"kept\n"
    assert one.read_bytes() == b"one\n"
    assert list(tmp_path.rglob("*.tmp")) == []
    # a file that can't be written, its parent being a file: the `.tmp` written before it is
    # removed, and nothing is moved
    with pytest.raises(OSError):
        write_all([(one, b"again\n"), (one / "x", b"x\n")])
    assert one.read_bytes() == b"one\n"
    assert list(tmp_path.rglob("*.tmp")) == []
    # a `.tmp` that can't be opened, its name too long, in a directory that is there: the
    # `.tmp` written before it is removed, nothing is moved, and the error is the write's own,
    # raised while handling no other
    with pytest.raises(OSError) as raised:
        write_all([(one, b"again\n"), (tmp_path / ("x" * 300), b"x\n")])
    assert raised.value.__context__ is None
    assert one.read_bytes() == b"one\n"
    assert list(tmp_path.rglob("*.tmp")) == []


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root opens a read-only file"
)
def test_write_all_leaves_a_tmp_it_did_not_open(tmp_path: Path) -> None:
    # docs/spec.md, "Writing": a `.tmp` is the call's once it is opened, so one that was there
    # before the call and could not be opened is left as it was found, and the error is the
    # write's own, raised while handling no other
    one = tmp_path / "one.txt"
    one.write_bytes(b"one\n")
    two = tmp_path / "two.txt"
    left = tmp_path / "two.txt.tmp"
    left.write_bytes(b"left\n")
    left.chmod(stat.S_IRUSR)
    with pytest.raises(PermissionError) as raised:
        write_all([(one, b"again\n"), (two, b"two\n")])
    assert raised.value.__context__ is None
    assert left.read_bytes() == b"left\n"
    assert one.read_bytes() == b"one\n"
    assert not two.exists()
    assert list(tmp_path.rglob("*.tmp")) == [left]


def test_write_all_when_a_removal_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # docs/spec.md, "Writing": an error of a removal itself is raised, with the write's as its
    # context, and the removals after it are not made, so the user is told a `.tmp` is left;
    # `Path.unlink` calls `os.unlink`, and the order of the two removals is not pinned
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    tried: list[object] = []

    def denied(path: object, *args: object, **kwargs: object) -> None:
        """Counts a removal, and refuses it."""
        tried.append(path)
        raise OSError(errno.EACCES, "denied")

    monkeypatch.setattr(os, "unlink", denied)
    monkeypatch.setattr(os, "remove", denied)
    with pytest.raises(OSError) as raised:
        write_all([(one, b"one\n"), (two, b"two\n"), (tmp_path / ("x" * 300), b"x\n")])
    monkeypatch.undo()
    assert raised.value.strerror == "denied"
    context = raised.value.__context__
    assert isinstance(context, OSError)
    assert str(context.filename).endswith("x" * 300 + ".tmp")
    assert len(tried) == 1
    assert (tmp_path / "one.txt.tmp").read_bytes() == b"one\n"
    assert (tmp_path / "two.txt.tmp").read_bytes() == b"two\n"
    assert not one.exists()
    assert not two.exists()


def test_write_all_removes_no_tmp_it_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # docs/spec.md, "Writing": when a move fails, the `.tmp` of each file not yet moved is removed,
    # and no other: the removal of a `.tmp` that was moved is not tried; `Path.unlink` calls
    # `os.unlink`
    one = tmp_path / "one.txt"
    two = tmp_path / "two.txt"
    full = tmp_path / "full"
    full.mkdir()
    (full / "kept.txt").write_bytes(b"kept\n")
    tried: list[str] = []
    unlink = os.unlink

    def counted(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        """Counts a removal, and makes it."""
        tried.append(os.path.basename(path))
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", counted)
    with pytest.raises(OSError):
        write_all([(one, b"one\n"), (two, b"two\n"), (full, b"x\n")])
    monkeypatch.undo()
    assert tried == ["full.tmp"]
    assert one.read_bytes() == b"one\n"
    assert two.read_bytes() == b"two\n"
    assert (full / "kept.txt").read_bytes() == b"kept\n"
    assert list(tmp_path.rglob("*.tmp")) == []
