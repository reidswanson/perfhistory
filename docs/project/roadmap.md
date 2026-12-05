# Roadmap

Status: **record**.

Planned work is agreed, in rough order.
Proposed work is not yet agreed.
A finished task moves to [changelog.md](changelog.md) in the same commit as the work.

## Planned

- **Charts in the page,** each an image drawn from the history with matplotlib, as the settings name it: a metric of a few keys over the entries, a metric against a table's `over` texts, and a few keys side by side.
  `zimo-scorer` and `subexpectations` each draw theirs with a script of their own.
- **An explorer page,** one HTML file drawn with plotly and not committed: every key and metric of the history, each series shown or hidden, as it is or against the first entry.
- **Both behind an extra,** `perfhistory[charts]`, so that a project with tables and trends alone installs nothing more.
  `page --check` compares a chart by a hash of what it was drawn from, kept in the image, since matplotlib's output differs between its versions.

## Proposed

- **A column computed from two results,** such as a speed-up over a reference.
- **Readers of its own for other harnesses,** where the programs of `examples/` are not enough.
- **Comparing only entries of one machine,** in `compare` and in the trends.
- **Removing trend images that no row uses.**
- **Renaming every key of a prefix at once,** where `rename` takes one key.
- **Printing where standard output is not UTF-8:** a character the encoding lacks, as a table's en dash, `µ` or `×`, or one of a key or a path, ends the command that prints it in Python's `UnicodeEncodeError` there.
- **`init` where a directory of the page's path is a file:** it writes `perfhistory.toml` and then ends in Python's traceback, where it should find the fault before it writes.
- **Two `trend` columns of one key whose metrics differ only in case,** as `Time_ns` and `time_ns`: they share an image on a file system that folds case.
- **`run` keeping the machine awake, and warning of a run that was paused,** by default, so that every project that runs its benchmarks with `run` has both.
  While its commands run, `run` asks the system not to sleep: `caffeinate -i` on macOS, `systemd-inhibit --what=idle:sleep` on Linux, and under WSL, whose host is what sleeps, `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` through `powershell.exe -EncodedCommand`, which needs no quoting and is released when its standard input closes; where none can be had, it runs the commands anyway, with a warning.
  Nothing stops a closed lid or a sleep asked for by hand, so `run` also warns of a command over which the wall clock moved further than `time.monotonic()`, which stops while the machine sleeps or a WSL host pauses the VM.
  A pause is otherwise hard to see: under WSL a host's sleep paused a run for 48 minutes, and the benchmark it fell in had a wider interval and no other sign.
