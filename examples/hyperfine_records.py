"""Prints a records text of what `hyperfine --export-json` wrote.

Usage: `python3 hyperfine_records.py FILE`.
A record for each of the file's `results`, keyed by its `command`: `time_ns`, its `mean`, with its
`min` and `max` as the interval.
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
    for result in data["results"]:
        key = result["command"]
        times = result
        mean, low, high = (nanoseconds(times[name]) for name in ("mean", "min", "max"))
        lines.append(f"{key}\ttime_ns\t{mean}\t{low}\t{high}\n")
    # the records text is UTF-8 with `\n` line ends, whatever the platform's own
    sys.stdout.buffer.write("".join(lines).encode("utf-8"))


def nanoseconds(seconds: float) -> str:
    """A time in seconds, written in nanoseconds with no fraction."""
    return f"{seconds * 1e9:.0f}"


if __name__ == "__main__":
    main()
