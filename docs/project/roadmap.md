# Roadmap

Status: **record**.

Planned work is agreed, in rough order.
Proposed work is not yet agreed.
A finished task moves to [changelog.md](changelog.md) in the same commit as the work.

## Planned

- **Charts and an explorer,** as [the specification](../spec.md#charts) says.
- **Warnings of a time that comes without an interval or its samples, and a project's noise,** as [the specification](../spec.md#what-a-time-comes-with) says.

## Proposed

- **A column computed from two results,** such as a speed-up over a reference.
- **Readers of its own for other harnesses,** where the programs of `examples/` are not enough.
- **Comparing only entries of one machine,** in `compare`, the trends and the charts.
- **Removing images that no row or chart uses.**
- **Renaming every key of a prefix at once,** where `rename` takes one key.
- **Printing where standard output is not UTF-8:** a character the encoding lacks, as a table's en dash, `µ` or `×`, or one of a key or a path, ends the command that prints it in Python's `UnicodeEncodeError` there.
- **`init` where a directory of the page's path is a file:** it writes `perfhistory.toml` and then ends in Python's traceback, where it should find the fault before it writes.
- **Two `trend` columns of one key whose metrics differ only in case,** as `Time_ns` and `time_ns`: they share an image on a file system that folds case.
- **Bars of a few keys side by side,** as a chart.
- **A `compare` that exits with an error** when a metric grew by more than a share given, for a project's CI.
- **A row of the geometric mean of the changes** in `compare`, and a line of it in the explorer's relative view.
- **A chart along `over` of two entries,** the latest beside one named.
- **A noise for each table or key,** where one for a metric is too coarse.
- **A warning at `run` of a machine that is busy,** by its load average, where the platform has one.
