# Roadmap

Status: **record**.

Planned work is agreed, in rough order.
Proposed work is not yet agreed.
A finished task moves to [changelog.md](changelog.md) in the same commit as the work.

## Planned

None.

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
- **A chart that can't be drawn as a warning,** with its region left empty, where it is now an error that stops `record`: a log chart with a value not above 0, or a relative one whose first point is not.
- **`run` keeping the machine awake, and warning of a run that was paused,** by default, so that every project that runs its benchmarks with `run` has both.
  While its commands run, `run` asks the system not to sleep: `caffeinate -i` on macOS, `systemd-inhibit --what=idle:sleep` on Linux, and under WSL, whose host is what sleeps, `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` through `powershell.exe -EncodedCommand`, which needs no quoting and is released when its standard input closes; where none can be had, it runs the commands anyway, with a warning.
  Nothing stops a closed lid or a sleep asked for by hand, so `run` also warns of a command over which the wall clock moved further than `time.monotonic()`, which stops while the machine sleeps or a WSL host pauses the VM.
  A pause is otherwise hard to see: under WSL a host's sleep paused a run for 48 minutes, and the benchmark it fell in had a wider interval and no other sign.
