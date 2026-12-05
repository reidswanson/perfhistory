"""Prints a records text of what `pytest --benchmark-json` wrote.

Usage: `python3 pytest_benchmark_records.py FILE`.
A record for each of the file's `benchmarks`, keyed by its `name`: `time_ns`, its `stats.mean`,
with a 95% confidence interval of the mean, and `samples`, its `stats.rounds`, the number of its
runs.
A benchmark of fewer than two rounds, or whose `stddev` is `null`, has no interval.
A `name` has no module, so where two files have tests of one name, take `fullname` instead.
For perfhistory (https://github.com/reidswanson/perfhistory), to copy and change; it needs the
standard library alone.
"""

import json
import math
import sys


def main() -> None:
    """Prints the records of the file named by the one argument."""
    with open(sys.argv[1], encoding="utf-8") as file:
        data = json.load(file)
    lines = []
    for result in data["benchmarks"]:
        key = result["name"]
        stats = result["stats"]
        lines.append(time_line(key, stats["mean"], stats["stddev"], stats["rounds"]))
        lines.append(f"{key}\tsamples\t{stats['rounds']}\n")
    # the records text is UTF-8 with `\n` line ends, whatever the platform's own
    sys.stdout.buffer.write("".join(lines).encode("utf-8"))


def time_line(key: str, mean: float, stddev: float | None, n: int) -> str:
    """The `time_ns` line of a mean of `n` samples, in seconds, with its interval if it has one.

    The interval is the mean less and plus `1.96 * stddev / sqrt(n)`, the normal distribution's
    95%; fewer than two samples, or a `stddev` of `null`, give none.
    """
    if n < 2 or stddev is None:
        return f"{key}\ttime_ns\t{nanoseconds(mean)}\n"
    half = 1.96 * stddev / math.sqrt(n)
    low, high = nanoseconds(mean - half), nanoseconds(mean + half)
    return f"{key}\ttime_ns\t{nanoseconds(mean)}\t{low}\t{high}\n"


def nanoseconds(seconds: float) -> str:
    """A time in seconds, written in nanoseconds with no fraction."""
    return f"{seconds * 1e9:.0f}"


if __name__ == "__main__":
    main()
