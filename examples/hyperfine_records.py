"""Prints a records text of what `hyperfine --export-json` wrote.

Usage: `python3 hyperfine_records.py FILE`.
A record for each of the file's `results`, keyed by its `command`: `time_ns`, its `mean`, with a
95% confidence interval of the mean, and `samples`, the number of its runs.
A result of fewer than two runs, or whose `stddev` is `null`, as hyperfine writes for one run, has
no interval.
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
    for result in data["results"]:
        key = result["command"]
        samples = len(result["times"])
        lines.append(time_line(key, result["mean"], result["stddev"], samples))
        lines.append(f"{key}\tsamples\t{samples}\n")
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
