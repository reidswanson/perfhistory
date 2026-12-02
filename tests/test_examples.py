"""Tests of the programs of `examples/`, from `docs/spec.md`, "Programs that print records"."""

import subprocess
import sys
from pathlib import Path

import pytest

from perfhistory.records import Metric, Record, read_records

TOP = Path(__file__).parent.parent
EXAMPLES = TOP / "examples"
FILES = Path(__file__).parent / "examples"


def run(program: str, file: str) -> subprocess.CompletedProcess[str]:
    """A program of `examples/` run as a command on a file of `tests/examples/`.

    `-I -S` leave out the environment's site-packages, where `perfhistory` is, so the program
    runs on the standard library alone.
    """
    return subprocess.run(
        [sys.executable, "-I", "-S", str(EXAMPLES / program), str(FILES / file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_hyperfine() -> None:
    done = run("hyperfine_records.py", "hyperfine.json")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "sleep 0.01\ttime_ns\t12345679\t11900000\t13100000\n"
    assert read_records(done.stdout, "hyperfine") == [
        Record("sleep 0.01", "time_ns", Metric(12345679, 11900000, 13100000)),
    ]


def test_pytest_benchmark() -> None:
    done = run("pytest_benchmark_records.py", "pytest-benchmark.json")
    assert done.returncode == 0, done.stderr
    assert done.stdout == (
        "test_parse\ttime_ns\t250000\t210000\t340000\n"
        "test_load\ttime_ns\t1500000000\t1400000000\t1600000000\n"
    )
    assert read_records(done.stdout, "pytest-benchmark") == [
        Record("test_parse", "time_ns", Metric(250000, 210000, 340000)),
        Record("test_load", "time_ns", Metric(1500000000, 1400000000, 1600000000)),
    ]


@pytest.mark.parametrize("program", ["hyperfine_records.py", "pytest_benchmark_records.py"])
def test_an_example_needs_nothing_installed(program: str) -> None:
    text = (EXAMPLES / program).read_text(encoding="utf-8")
    assert "import perfhistory" not in text
    assert "from perfhistory" not in text
