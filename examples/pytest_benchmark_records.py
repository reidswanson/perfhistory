"""Prints a records text of what `pytest --benchmark-json` wrote.

Usage: `python3 pytest_benchmark_records.py FILE`.
A record for each of the file's `benchmarks`, keyed by its `name`: `time_ns`, its `stats.mean`,
with its `stats.min` and `stats.max` as the interval.
A `name` has no module, so where two files have tests of one name, take `fullname` instead.
The interval is the least and the greatest time, not a confidence interval.
For perfhistory (https://github.com/reidswanson/perfhistory), to copy and change; it needs the
standard library alone.
"""

import json
import sys


def main() -> None:
    """Prints the records of the file named by the one argument."""
    with open(sys.argv[1], encoding="utf-8") as file:
        data = json.load(file)
    lines = []
    for result in data["benchmarks"]:
        key = result["name"]
        times = result["stats"]
        mean, low, high = (nanoseconds(times[name]) for name in ("mean", "min", "max"))
        lines.append(f"{key}\ttime_ns\t{mean}\t{low}\t{high}\n")
    # the records text is UTF-8 with `\n` line ends, whatever the platform's own
    sys.stdout.buffer.write("".join(lines).encode("utf-8"))


def nanoseconds(seconds: float) -> str:
    """A time in seconds, written in nanoseconds with no fraction."""
    return f"{seconds * 1e9:.0f}"


if __name__ == "__main__":
    main()
