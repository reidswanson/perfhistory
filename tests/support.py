"""What the test files share: the sample's paths and texts, and helpers that make or read files."""

import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from perfhistory import draw
from perfhistory.awake import Helper
from perfhistory.collect import Result
from perfhistory.history import Entry, History
from perfhistory.records import Metric

SAMPLE_ROOT = Path(__file__).parent / "sample"
EXPECTED = Path(__file__).parent / "expected"

# The text of the sample's `perfhistory.toml` (`tests/sample/`, and docs/spec.md, "A worked
# example").
SAMPLE = (SAMPLE_ROOT / "perfhistory.toml").read_text(encoding="utf-8")

# The sample's criterion results of the baseline `first`, each of which the fixture `second`
# copies to the baseline `second`.
CRITERION_FIRST = [
    "target/criterion/query/t4/small/first",
    "target/criterion/query/top10/small/first",
    "target/criterion/query/t4/large/first",
    "target/criterion/extra/first",
]

# The columns of the sample's first table, as its settings give them.
FIRST_COLUMNS = """columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Instructions", metric = "instructions", format = "count" },
  { head = "Peak", metric = "peak_bytes" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
"""

# The rows of the sample's first table, as its settings give them.
FIRST_ROWS = """rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
  { key = "query/top10/{}", label = ["`top(10)`"] },
]
"""

# The sample's first table, as its settings give it, found once in `SAMPLE`.
FIRST_TABLE = (
    """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
"""
    + FIRST_COLUMNS
    + FIRST_ROWS
)

# The pivot file's table: the sample with its first table made this one shows the same keys.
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

# The table of the pivot file with rows, which the sample's first table is made in its turn.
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

# The error of the chart `times` that is stale on a machine without the extra.
NEEDS_MATPLOTLIB = "the chart times needs matplotlib; install perfhistory[charts]"

# A chart of the sample's first table, appended to the sample's settings.
CHART = """
[[chart]]
id = "times"
table = "search"
metric = "time_ns"
"""

# A pivot table with rows, appended to the sample's settings: a number for each list, mode and
# length.
PAIRS_TABLE = """
[[table]]
id = "pairs"
over = ["4", "5"]
over_head = "Length"
labels = ["Mode"]
columns = [
  { head = "`a`", key = "pairs/{row}/a/{}", metric = "at_most_ratio" },
  { head = "`b`", key = "pairs/{row}/b/{}", metric = "at_most_ratio" },
]
rows = [
  { key = "whole", label = ["whole"] },
  { key = "internal", label = ["internal"] },
]
"""


def changed(text: str, *changes: tuple[str, str]) -> str:
    """`text` with each `old` replaced by its `new`, each `old` found exactly once."""
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def without_matplotlib(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stands for a machine without the extra."""
    monkeypatch.setattr(draw, "has_matplotlib", lambda: False)


def edit_json(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    """Changes the JSON file at `path` by `change`, which edits the object it is given."""
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def files(root: Path) -> dict[str, bytes]:
    """Every file under the root, by its path relative to it."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def entry(id: str, *results: Result, text: str = "t") -> Entry:
    """An entry made by hand, of the date `2026-11-27 10:00` on the machine `box`."""
    return Entry(id, "2026-11-27 10:00", "box", text, results)


def result(key: str, **metrics: Metric) -> Result:
    """A result of the section `s`, made by hand."""
    return Result("s", key, dict(metrics))


# The history `H` (four entries, in order; every metric not named is absent).
H = History(
    (
        entry("o", result("inputs/small", words=Metric(3))),
        entry(
            "a",
            result("query/t4/small", time_ns=Metric(100, 90, 110)),
            result("query/t4/large", time_ns=Metric(2000)),
        ),
        entry(
            "b",
            result("query/t4/small", time_ns=Metric(120)),
            result("query/top10/small", time_ns=Metric("n/a")),
        ),
        entry(
            "c",
            result("query/t4/small", time_ns=Metric(80, 70, 95), instructions=Metric(5000)),
            result("query/t4/large", time_ns=Metric(1500)),
            result("query/top10/small", time_ns=Metric(40)),
        ),
    )
)


def helper(code: str, *arguments: str) -> Helper:
    """A helper that runs `code` with this test's own Python.

    Its program is `sys.executable`, which a warning names.
    """
    return Helper((sys.executable, "-c", code, *arguments))


# The helpers' programs, each run by `helper`. `{dir}` is `sys.argv[1]`, the directory a test
# gives as the helper's one argument, so that no program depends on the directory it starts in.
# Each reads and writes its pipes as bytes, so no platform's line ends are put in on either side.

# Writes `{dir}/started`, then `held`, holds until its standard input ends, then writes
# `{dir}/ended`.
HOLDS = """
import pathlib, sys
pathlib.Path(sys.argv[1], "started").write_text("", encoding="utf-8")
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
pathlib.Path(sys.argv[1], "ended").write_text("", encoding="utf-8")
"""

# As `HOLDS`, with `held` ended by `\\r\\n`, written in two parts, so that the line comes in two
# reads, split between its `\\r` and its `\\n`.
HOLDS_CRLF = """
import pathlib, sys, time
pathlib.Path(sys.argv[1], "started").write_text("", encoding="utf-8")
sys.stdout.buffer.write(b"held\\r")
sys.stdout.buffer.flush()
time.sleep(0.2)
sys.stdout.buffer.write(b"\\n")
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
pathlib.Path(sys.argv[1], "ended").write_text("", encoding="utf-8")
"""

# As `HOLDS`, but writes `refused` 20000 times to standard error, more than a pipe's buffer,
# before `held`.
HOLDS_NOISY = """
import pathlib, sys
pathlib.Path(sys.argv[1], "started").write_text("", encoding="utf-8")
sys.stderr.buffer.write(b"refused\\n" * 20000)
sys.stderr.buffer.flush()
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
pathlib.Path(sys.argv[1], "ended").write_text("", encoding="utf-8")
"""

# Writes `held` and holds until its standard input ends; takes no argument and writes no file.
HOLDS_PLAIN = """
import sys
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
"""


def _says(line: bytes) -> str:
    """A program that writes `line`, holds until its standard input ends, then writes `ended`."""
    return f"""
import pathlib, sys
sys.stdout.buffer.write({line!r})
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
pathlib.Path(sys.argv[1], "ended").write_text("", encoding="utf-8")
"""


# A first line other than `held`.
SAYS_OTHER = _says(b"holding\n")
# `held` with more after it on the line.
SAYS_MORE = _says(b"held and more\n")
# `held` with a space before the line's end.
SAYS_SPACE = _says(b"held \n")
# `held` with two `\r` before the line's end, of which only one is taken from the line.
SAYS_CRCR = _says(b"held\r\r\n")
# `held` on the second line, after a first line that is not `held`.
SAYS_THEN_HELD = _says(b"holding\nheld\n")
# `held` with no line end, then holds until its standard input ends.
HALF_LINE = _says(b"held")

# Writes `refused` to standard error and exits with status 1, having written nothing to
# standard output.
ENDS = """
import sys
sys.stderr.buffer.write(b"refused\\n")
sys.stderr.buffer.flush()
sys.exit(1)
"""

# Ignores `SIGTERM`, so that only a kill ends it; writes its process id to `{dir}/pid`, then
# sleeps, reading nothing.
SILENT = """
import os, pathlib, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path(sys.argv[1], "pid").write_text(str(os.getpid()), encoding="utf-8")
time.sleep(60)
"""

# Writes `held` with no line end and exits with status 0, reading nothing.
NO_LINE_END = """
import sys
sys.stdout.buffer.write(b"held")
sys.stdout.buffer.flush()
sys.exit(0)
"""

# Writes `held` and a lone `\r`, with no `\n`, and exits with status 0, reading nothing.
CR_THEN_END = """
import sys
sys.stdout.buffer.write(b"held\\r")
sys.stdout.buffer.flush()
sys.exit(0)
"""

# Writes `held` and exits with status 1, reading nothing: a helper that held, then ended.
HOLDS_BRIEFLY = """
import sys
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
sys.exit(1)
"""

# Ignores `SIGTERM`, so that only a kill ends it; writes its process id to `{dir}/pid` and
# `held`, then sleeps, reading nothing.
HOLDS_DEAF = """
import os, pathlib, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path(sys.argv[1], "pid").write_text(str(os.getpid()), encoding="utf-8")
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
time.sleep(60)
"""

# Writes `{dir}/shown`: its working directory and its environment's `PERFHISTORY_SEEN`, a line
# each; then `held`, and holds until its standard input ends.
SHOWS = """
import os, pathlib, sys
shown = f"{os.getcwd()}\\n{os.environ.get('PERFHISTORY_SEEN')}\\n"
pathlib.Path(sys.argv[1], "shown").write_text(shown, encoding="utf-8")
sys.stdout.buffer.write(b"held\\n")
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
"""


# The tests' own project `S`, for a key's noise (docs/spec.md, "The rules"): a page, one criterion
# source, and two tables. `a` has the top level's noise alone, `b` its row's `time_ns` of 9, `c`
# its table's `time_ns` of 6, and `d` its table's `time_ns` and its row's `l1_misses` of 5. A
# source appended to it comes after the criterion source.
S_SETTINGS = """\
page = "docs/benchmarks.md"
noise = { time_ns = 3, instructions = 1 }

[[source]]
reader = "criterion"
path = "target/criterion"

[[table]]
id = "fast"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"], noise = { time_ns = 9 } },
]

[[table]]
id = "slow"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "c", label = ["c"] },
  { key = "d", label = ["d"], noise = { l1_misses = 5 } },
]
noise = { time_ns = 6 }
"""

# criterion's `sample.json` of 100 samples.
_HUNDRED_SAMPLES = json.dumps(
    {
        "sampling_mode": "Linear",
        "iters": [float(i) for i in range(1, 101)],
        "times": [float(i) for i in range(1, 101)],
    }
)


def write_criterion_result(
    root: Path, key: str, baseline: str, value: float, low: float, high: float
) -> None:
    """Writes criterion's result of `key` for `baseline` under `S`'s source, `target/criterion`.

    Its mean is `value`, with the interval `low` to `high`, of 100 samples.
    """
    directory = root / "target/criterion" / key / baseline
    directory.mkdir(parents=True)
    benchmark = {"full_id": key, "throughput": None}
    estimates = {
        "mean": {
            "point_estimate": value,
            "confidence_interval": {"lower_bound": low, "upper_bound": high},
        },
        "slope": None,
    }
    (directory / "benchmark.json").write_text(json.dumps(benchmark), encoding="utf-8")
    (directory / "estimates.json").write_text(json.dumps(estimates), encoding="utf-8")
    (directory / "sample.json").write_text(_HUNDRED_SAMPLES, encoding="utf-8")


def git(
    directory: Path, *arguments: str, env: Mapping[str, str] | None = None, fails: bool = False
) -> str:
    """Runs git with `arguments` in `directory`, and gives what it wrote to standard output.

    `env` adds its variables to this process's environment. The test fails where git fails, or,
    with `fails`, where it does not.
    """
    done = subprocess.run(
        ["git", *arguments],
        cwd=directory,
        env={**os.environ, **(env or {})},
        capture_output=True,
        check=False,
    )
    if (done.returncode != 0) != fails:
        pytest.fail(f"git {' '.join(arguments)}: status {done.returncode}\n{done.stderr!r}")
    return done.stdout.decode("utf-8", "backslashreplace")


def git_repository(parent: Path, name: str = "repository") -> Path:
    """Makes `parent / name` a repository with one commit on the branch `main`, and gives it.

    The directory is made if it is not there, and the commit holds every file it already holds.
    It is below `parent`, and never `parent` itself, since git finds no repository in the
    directory that `GIT_CEILING_DIRECTORIES` names for a directory below it (`conftest.py`).
    """
    assert name not in ("", ".") and "/" not in name and ".." not in name, name
    directory = parent / name
    directory.mkdir(parents=True, exist_ok=True)
    git(directory, "init", "--quiet", "--initial-branch=main")
    git(directory, "add", "--all")
    git(directory, "commit", "--quiet", "--allow-empty", "--message", "first")
    return directory


def work_files(root: Path) -> dict[str, bytes]:
    """Every file under the root, by its path relative to it, but those of a `.git` below it.

    No directory of a `.git` is walked and no file of one is read, since git may remove one of
    its own, as a lock or an empty directory of its objects, while the others are.
    """
    found: dict[str, bytes] = {}
    for directory, directories, names in os.walk(root):
        directories[:] = [name for name in directories if name != ".git"]
        for name in names:
            path = Path(directory, name)
            if name != ".git" and path.is_file():
                found[path.relative_to(root).as_posix()] = path.read_bytes()
    return found
