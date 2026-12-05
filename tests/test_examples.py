"""Tests of the programs of `examples/`, from `docs/spec.md`, "Programs that print records"."""

import io
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from perfhistory.records import Metric, Record, read_records

TOP = Path(__file__).parent.parent
EXAMPLES = TOP / "examples"
FILES = Path(__file__).parent / "examples"


def run(program: str, file: str) -> subprocess.CompletedProcess[bytes]:
    """A program of `examples/` run as a command on a file of `tests/examples/`.

    `-I -S` leave out the environment's site-packages, where `perfhistory` is, so the program
    runs on the standard library alone.
    Its output is captured as bytes, since text mode's universal newlines would read a `\r\n`
    as `\n` and hide it from a comparison byte for byte.
    """
    return subprocess.run(
        [sys.executable, "-I", "-S", str(EXAMPLES / program), str(FILES / file)],
        capture_output=True,
        check=False,
    )


def run_in_process(program: str, file: str, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """What a program of `examples/` writes, run in this process on a file of `tests/examples/`.

    Its standard output is cp1252 with `\r\n` line ends, as `print` writes on Windows, so that a
    program that `print`s its records gives other bytes than the UTF-8 with `\n` line ends that
    a records text is (docs/spec.md, "Records"), whatever the platform that runs the test.
    A program may end by returning from its code or with `sys.exit`, which the page leaves to it,
    so a `SystemExit` of status 0 is a success, as the run as a command takes it.
    """
    written = io.BytesIO()
    stdout = io.TextIOWrapper(written, encoding="cp1252", newline="\r\n")
    monkeypatch.setattr(sys, "argv", [str(EXAMPLES / program), str(FILES / file)])
    monkeypatch.setattr(sys, "stdout", stdout)
    try:
        runpy.run_path(str(EXAMPLES / program), run_name="__main__")
    except SystemExit as ended:
        assert ended.code in (None, 0), ended.code
    stdout.flush()
    return written.getvalue()


def assert_records(records: list[Record], expected: list[Record]) -> None:
    """Checks that `records` are `expected`, in order, each value of the same type.

    A `Metric` compares 16 and 16.0 equal, so the types are compared too: every value a program
    prints is a whole number, which the records reader gives as an `int`.
    """
    assert records == expected
    for record in records:
        assert type(record.value.value) is int, record


def test_hyperfine(monkeypatch: pytest.MonkeyPatch) -> None:
    # docs/spec.md, "Programs that print records": the mean with a 95% confidence interval of
    # it, `1.96 * 0.0004 / sqrt(16)` = 0.000196 s to either side, and `samples`, the number of
    # `times`; a result whose `stddev` is `null` has no interval, of one run and of two, and one
    # of two runs whose `stddev` is 0 has the interval from the mean to the mean; the key
    # `echo größe` is written in UTF-8, as a records text is, in either run
    expected = (
        b"sleep 0.01\ttime_ns\t12345679\t12149679\t12541679\n"
        b"sleep 0.01\tsamples\t16\n"
        b"echo gr\xc3\xb6\xc3\x9fe\ttime_ns\t1000000\n"
        b"echo gr\xc3\xb6\xc3\x9fe\tsamples\t1\n"
        b"sleep 0.002\ttime_ns\t2000000\n"
        b"sleep 0.002\tsamples\t2\n"
        b"sleep 0.003\ttime_ns\t3000000\t3000000\t3000000\n"
        b"sleep 0.003\tsamples\t2\n"
    )
    done = run("hyperfine_records.py", "hyperfine.json")
    assert done.returncode == 0, done.stderr
    assert done.stderr == b""
    assert done.stdout == expected
    assert run_in_process("hyperfine_records.py", "hyperfine.json", monkeypatch) == expected
    assert_records(
        read_records(done.stdout.decode("utf-8"), "hyperfine"),
        [
            Record("sleep 0.01", "time_ns", Metric(12345679, 12149679, 12541679)),
            Record("sleep 0.01", "samples", Metric(16)),
            Record("echo größe", "time_ns", Metric(1000000)),
            Record("echo größe", "samples", Metric(1)),
            Record("sleep 0.002", "time_ns", Metric(2000000)),
            Record("sleep 0.002", "samples", Metric(2)),
            Record("sleep 0.003", "time_ns", Metric(3000000, 3000000, 3000000)),
            Record("sleep 0.003", "samples", Metric(2)),
        ],
    )


def test_pytest_benchmark(monkeypatch: pytest.MonkeyPatch) -> None:
    # `1.96 * 0.00002 / sqrt(100)` = 0.00000392 s and `1.96 * 0.1 / sqrt(5)` = 0.0876538647 s
    # to either side; each bound is made nanoseconds from the sum in seconds, so that
    # `test_load`'s low is 1412346136, where its mean and half-width rounded apart give
    # 1500000000 - 87653865 = 1412346135; `test_größe`, of one round, has no interval though its
    # `stddev` is 0, and is written in UTF-8, as a records text is, in either run; and
    # `test_flat`, of two rounds and a `stddev` of 0, has the interval from the mean to the mean
    expected = (
        b"test_parse\ttime_ns\t250000\t246080\t253920\n"
        b"test_parse\tsamples\t100\n"
        b"test_load\ttime_ns\t1500000000\t1412346136\t1587653865\n"
        b"test_load\tsamples\t5\n"
        b"test_gr\xc3\xb6\xc3\x9fe\ttime_ns\t2000000000\n"
        b"test_gr\xc3\xb6\xc3\x9fe\tsamples\t1\n"
        b"test_flat\ttime_ns\t500000000\t500000000\t500000000\n"
        b"test_flat\tsamples\t2\n"
    )
    done = run("pytest_benchmark_records.py", "pytest-benchmark.json")
    assert done.returncode == 0, done.stderr
    assert done.stderr == b""
    assert done.stdout == expected
    assert (
        run_in_process("pytest_benchmark_records.py", "pytest-benchmark.json", monkeypatch)
        == expected
    )
    assert_records(
        read_records(done.stdout.decode("utf-8"), "pytest-benchmark"),
        [
            Record("test_parse", "time_ns", Metric(250000, 246080, 253920)),
            Record("test_parse", "samples", Metric(100)),
            Record("test_load", "time_ns", Metric(1500000000, 1412346136, 1587653865)),
            Record("test_load", "samples", Metric(5)),
            Record("test_größe", "time_ns", Metric(2000000000)),
            Record("test_größe", "samples", Metric(1)),
            Record("test_flat", "time_ns", Metric(500000000, 500000000, 500000000)),
            Record("test_flat", "samples", Metric(2)),
        ],
    )


@pytest.mark.parametrize("program", ["hyperfine_records.py", "pytest_benchmark_records.py"])
def test_an_example_needs_nothing_installed(program: str) -> None:
    text = (EXAMPLES / program).read_text(encoding="utf-8")
    assert "import perfhistory" not in text
    assert "from perfhistory" not in text
