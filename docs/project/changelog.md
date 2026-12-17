# Changelog

Status: **record**.

Finished tasks, newest first, under the version that has them.
A change that leaves the command as it is has no version, and its line has only its date, unless it changes the skill `add-benchmarks`, which reads the repository's pages at its own tag.

- **0.6.0**, 2026-12-16: a run only when needed, and a mark for a change that its count does not bear out.
  `perfhistory needed --since REF` says whether the files changed since `REF` may move the benchmarks, by the settings' new `unaffected` and `affected` ([the specification](../spec.md#whether-a-run-is-needed)).
  The settings' new `witness` names, for a metric, the one that vouches for its change, and `compare` marks a change past its noise whose witness stayed within its own, as `(instructions steady)` ([the specification](../spec.md#comparing)).
  The skill writes the three settings and the rules that go with them.
  A project that has none of the three sees no change.
- 2026-12-14: Each check has a level, `docs`, `standard` or `full`: the shared hooks run `scripts/check standard` before a commit to a feature branch and the full set before one to `main`, skip a tree that has passed, which `scripts/check` now records too, and run only the checks of the docs for a commit that changes only files of the docs.
  The tests run in parallel, a process for each core: `scripts/check` gives pytest `-n auto`, with `pytest-xdist` a new dev dependency.
- **0.5.2**, 2026-12-13: the skill's upgrade is made on the history's machine.
  "Upgrading a project" takes the upgrade to be made on the machine that the history's latest entry names, and asks nothing of the machine: in 0.5.1 it asked whether this was that machine, and on another, whether it replaced the history's, and on one that did, recorded its first entry and measured its noise itself.
  It still records an entry under the history's name, with `--machine` where `PERFHISTORY_MACHINE` does not give it.
  [Upgrading a project](../upgrading.md) says the same in its step 5, and its section of 0.5.2 has no item.
  Nothing of the command changes.
- **0.5.1**, 2026-12-13: the skill `add-benchmarks` upgrades a project ([Upgrading a project](../upgrading.md)).
  A new page, `docs/upgrading.md`, says what a project set up for an older version changes, version by version since 0.1.1: each Must, without which the project is refused or read wrongly, and each May, which it takes or leaves, each with a test of where it applies.
  For a project that has a `perfhistory.toml`, the skill checks the version installed, finds the version the project was set up for by a tag, a version with no `v`, a commit or a link that it names, does each Must that applies, fills the page as the newer version draws it, does each May of the versions since that the user takes, changes each version the project names, and brings the rules of its conventions to the skill's.
  A project set up by the skill now names its version in its conventions.
  The README says how a newer version is installed.
  `perfhistory noise` makes its runs under the ids `noise_1` to `noise_{N}`, where they were `noise-1` and after, which gungraun refuses as a baseline's name: a project whose gungraun `[[run]]` saves its baseline by `{id}` failed in every run, and can now measure its noise.
  **Breaking:** a script or a page of a project that names `noise-1` or a later one as a run of `perfhistory noise` writes it with `_`, or reads the last measuring before this version, with no error.
  Nothing else of the command changes.
- 2026-12-09: The checks are run by `scripts/check`, which the shared hooks in `.githooks/` run before a commit or a push to any branch but a piece branch, once a clone has run `git config core.hooksPath .githooks`; CI is one job that runs the same script, while the repository is public.
- **0.5.0**, 2026-12-09: `perfhistory noise` measures the noise ([the specification](../spec.md#measuring-the-noise)).
  `perfhistory noise` runs the benchmarks three times, or `--runs N` times, as `perfhistory run` runs them, under the ids `noise-1` to `noise-{N}`, collects each run before the next starts, compares every two of them, and prints each table's `noise`, for pasting into `perfhistory.toml`: for each metric, the largest difference among the table's keys, the least whole percent at which `compare` would mark the change `(within noise)`.
  Before each run it removes what criterion saved before under the run's id, so that a benchmark that no longer runs is not read from an earlier measuring.
  A run that was paused ends it in an error.
  `perfhistory noise ID ID [ID ...]` measures from runs already made, for benchmarks too long to run several times at one sitting, and does not read a source that holds its latest run alone, gungraun's or a records source's whose path or command has no `{id}`, which it warns of.
  A table with no result to compare is printed with `not measured`, and keeps its noise.
  Where three rows or more of a table changed, and one by more than twice each of the others, that row is printed a `noise` of its own, the table's is taken from the other rows, and the row is warned of.
  It warns of a key or a metric that a run lacks, of a key that every run lacks, of a change from 0, which has no percent, and, row by row, of an interval wider than the noise it measured, with the percent that would cover it.
  It reads no history, so a noise is measured before a first entry, on a new machine, and for a table just added.
  The skill `add-benchmarks` and the README measure the noise with it, where they said how to by hand.
  Nothing else of the command changes.
- **0.4.0**, 2026-12-07: a noise for a table or a row, and a band that warns on one side ([the specification](../spec.md#the-rules)).
  A `[[table]]` and a row may each have a `noise`, of the form the top level's has, and a key's noise is its row's, or else its table's, or else the top level's, metric by metric: a row that states `time_ns` keeps its table's `l1_misses`.
  `compare` marks a change `(within noise)` by its key's noise, and the warning of an interval wider than the noise is by its key's too, the keys of two noises warned of apart.
  A `[[chart]]` with a `band` may have a `warn`, the side of the band on which `record` warns of a point: `outside`, as before and by default, `above`, `below` or `none`, which warns of nothing; the warning says `above the band` or `below the band` where a side is asked for, and `outside the band` as before.
  `warn` changes nothing that is drawn, so it makes no image stale.
  The skill `add-benchmarks` measures the noise table by table, writes each under its `[[table]]`, tells the user of a row that stands out, and asks what a chart's band is, giving a band that is a budget `warn = "above"`, and one that is a floor `warn = "below"`.
  Settings that loaded before load as before, with the same meaning.
- **0.3.1**, 2026-12-07: the skill `add-benchmarks` takes up a history from before ([the specification](../spec.md#the-skill)).
  Where a project already keeps a record of its results over time, in any form, the skill asks whether `perfhistory` takes it up as its history, so that the trends and the charts start at its first entry: a CSV file of the history's columns as it is, and any other record written over by a program.
  It checks that the file is where `history` names and reads it before any benchmark runs, checks its ids, its dates, the order of its entries, its metrics' names and its machine, gives the first run an id the file lacks, and reads that run against the file's latest entry with `compare --baseline` before it is recorded.
  It asks about charts before it shows an install, checks that the extra is there, and has the first `[[run]]` make the directory of each run's files where the build does not.
  Nothing of the command changes.
- **0.3.0**, 2026-12-07: `run` keeps the machine awake ([the specification](../spec.md#keeping-a-run-awake)).
  While its commands run, `run` asks the system not to sleep, by one helper for the whole run: `caffeinate` on macOS, `systemd-inhibit` on Linux, and Windows's own `powershell.exe` under WSL, where the host is what sleeps.
  Where it can't, it warns `the machine may sleep during the run: no way to keep this system awake is known`, `the machine may sleep during the run: {program} failed: {cause}` or `the machine may sleep during the run: {program} did not hold it awake`, and runs the commands anyway.
  `run ID --allow-sleep` asks nothing of the system and gives none of the three, as on a machine in CI.
  Once the commands have run, or one has failed, `run` warns `the command {command} was paused for about {duration}: the machine slept, or its clock was set` of each command over which the wall clock moved 5 seconds or more further than the monotonic one, and of a clock that was set, which it can't tell from a sleep; such a command is one to run again.
  Nothing of it is an error, and nothing changes what a command is given or the status `run` exits with.
  Native Windows has neither: no helper, so the first warning on each run without `--allow-sleep`, and no pause found, since Python's monotonic clock goes on through a sleep there.
- **0.2.0**, 2026-12-05: charts and an explorer ([the specification](../spec.md#charts)).
  A `[[chart]]` of the settings draws a table's metrics as an image in the page, along the entries or along the table's `over` texts: a color for each line, a dash for each metric of up to three, a panel for each row, column, `over` text or metric with `panels`, on one y-axis or with `share_y = false` each on its own, and a band for the chart or for each label.
  `page --check` checks each image by a hash of what it was drawn from.
  `record` warns of a point outside its band, but for a band of two equal numbers, which is a reference line, and of a chart with no point.
  `perfhistory explorer` writes one HTML file of every table's metrics over the entries.
  Both need the extra `perfhistory[charts]`, which installs matplotlib and plotly; without it everything else works as before.
  **Breaking:** the setting `trends` is now `images`, the directory of the trend images and the chart images, and its default is `images` beside the page, where it was `trend`: a project renames the key, and one that gave none moves its directory or names it; the old key is the error `trends is named images since 0.2.0`.
  **Breaking:** a row's or a column's `key`, and a text of `over`, holds no `*`, which a chart's label shows for an `over` text: a project whose key holds one renames it, and is refused with `{where} must be a key with no "*"` or `{where} must be a list of texts with no "*"` until it does.
  **Breaking:** the metric `samples` now has a meaning, the number of its key's measurements, as `elements` is the number of its elements: collecting refuses one that is not a whole number above 0, and a project that used the name for something else renames its metric.
  The messages that named `trends` name `images`, and `a trend image's path` reads `an image's path`.
  The page's error for a region of an unknown id now reads `no table, block or chart has the id {id}`.
  A time, a metric whose name ends with `_ns`, is now expected to come with an interval and with its key's `samples`, ten at least: collecting warns of each that does not, and a source's `min_samples` says what it asks, 1 for nothing ([the specification](../spec.md#what-a-time-comes-with)).
  The criterion reader gives `samples` from `sample.json`, and the two programs of `examples/` print it, with a 95% confidence interval of the mean where they printed the least and the greatest time.
  `noise` in the settings states how far a metric differs between two runs of the same code, in percent: `compare` marks a change of that size or less `(within noise)`, and collecting warns of an interval that is wider.
  `compare` has no row for `samples`.
- **0.1.1**, 2026-12-02: one rule keeps the paths written apart, in the place of a list of pairs ([the specification](../spec.md#the-rules)): no place is another, or another's `.tmp` file, or inside either.
  It refuses what the list refused; a path that is `perfhistory.toml` or a `.tmp` file, and an artifact's `to` that is `trends`, are now reported as `the same path as` it, and which of two faults is reported first may differ.
- **0.1.0**, 2026-12-02: the first version ([the specification](../spec.md)): a project's `perfhistory.toml` names its sources, tables, blocks and artifacts; readers for criterion, gungraun and records, and two programs that make records of hyperfine's and pytest-benchmark's results; a history of entries, each with its machine; the page's tables, plain and pivot, and blocks, and the latest entry and the list of entries, filled from the history; a trend image for each row; a run compared with the latest entry before it is recorded; and the commands `init`, `run`, `report`, `record`, `page`, `compare` and `rename`; with the skill `add-benchmarks`.
