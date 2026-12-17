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
- **A warning at `run` of a machine that is busy,** by its load average, where the platform has one.
- **A chart that can't be drawn as a warning,** with its region left empty, where it is now an error that stops `record`: a log chart with a value not above 0, or a relative one whose first point is not.
- **Keeping native Windows awake, and finding a pause there:** `run` has no helper on it, and Python's monotonic clock goes on through a sleep there.
- **`record` warning of a run that `run` found paused,** which needs `run` to leave a mark of it.
- **Trying `run`'s helper on a GNOME desktop:** whether `systemd-inhibit`'s two requests keep one awake was not seen, and on a `systemd` below 257 GNOME may sleep through both ([Keeping a run awake](../spec.md#keeping-a-run-awake)); if it does, the helper asks GNOME itself, as by `gnome-session-inhibit`.
- **Trying `run`'s helper on a Windows laptop with Modern Standby (S0 Low Power Idle):** whether Windows keeps the request of the system that the WSL helper makes once the display turns off was not seen, nor looked at, on such a laptop ([Keeping a run awake](../spec.md#keeping-a-run-awake)); if it does not, the pause's warning still finds the sleep.
- **Trying `run`'s helper on macOS and on a Plasma desktop:** `caffeinate`'s row was never run, and what Plasma does with `systemd-inhibit`'s two requests was read in its source and not seen ([Keeping a run awake](../spec.md#keeping-a-run-awake)).
  On a Mac, `pmset -g assertions` should list the request during a run; on Plasma, with "Sleep after" set to its shortest, a run should outlast it, at the machine and over SSH, with `systemd-inhibit --list` naming `perfhistory` twice at the machine and once over SSH, and the Power and Battery applet naming `perfhistory` and `benchmarks are running` among what blocks sleep.
- **A noise that is a count and not a percent,** for a metric of few events, as a cache-miss count of a few dozen, where one event is several percent.
- **A `warn` for each label of a chart's band,** where a chart's bands are of two meanings.
- **`noise` writing `perfhistory.toml` itself,** where it prints the lines to paste.
- **The check before a commit names a commit, not a tag:** the `uvx` line of the README's "In a project's CI", which the `add-benchmarks` skill has a project run before a commit too, names a tag, and `uv` fetches a tag's ref on every run, so the check needs the network each time and, with none, hangs and then fails; a line that names the tag's commit runs from `uv`'s cache, so the README and the skill would give that form for the check before a commit.
- **A setting that names the version a project is set up for,** which the command checks against its own, where the version is now a line of the project's conventions.
- **An upgrade on a machine that is not the history's,** which the skill `add-benchmarks` and the upgrading page take not to happen, since a project's benchmarks are now run on its history's machine alone.
- **A status of `needed` that gives its answer,** for a script or a hook, apart from the status of an error.
- **A run of the counts alone that says whether the timed run is needed,** where a project has a count that hardly differs between builds, as gungraun's `instructions`: it measures what a change did, and needs no list of files.
  A count that is divided by the `elements` that only the timed run gives must first be made comparable with the history's, and a slowdown with no more instructions is not seen.
