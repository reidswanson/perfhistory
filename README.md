# perfhistory

Records a project's benchmark results over time and shows them in its docs: a history of entries, the tables of a page, a trend image for each row, and charts.

A project keeps its own benchmarks, in whatever harness suits its language.
`perfhistory` reads what they produce, as a settings file, `perfhistory.toml`, tells it to.

- [The specification](docs/spec.md): the settings, the formats and the command.
- [The docs](docs/README.md): the rest, for working on `perfhistory` itself.

## Using it

### Installing it

Once per machine:

```sh
uv tool install git+https://github.com/reidswanson/perfhistory@v0.6.0
```

For a project with charts or the explorer, install it with the extra `perfhistory[charts]`, which adds matplotlib and plotly:

```sh
uv tool install "perfhistory[charts] @ git+https://github.com/reidswanson/perfhistory@v0.6.0"
```

To work on `perfhistory` itself, install it from a clone's top instead:

```sh
uv tool install --editable .
```

With `--editable`, a change in the clone takes effect in every project at once.
A clone that is worked on turns on the shared hooks once, with `git config core.hooksPath .githooks`; they run `scripts/check` before a commit or a push to any branch but a piece branch: every check for `main`, and all but the run on Python 3.11 for another branch ([Conventions](docs/dev/conventions.md#checks)).

`perfhistory` runs on Linux and macOS, WSL included; Windows itself is not tested.

Name each machine once, in your shell's profile, since an entry's machine is what keeps two machines' times apart:

```sh
export PERFHISTORY_MACHINE=desktop
```

Without it, or `record`'s `--machine`, an entry is recorded on `unnamed`.

### Upgrading it

Install the newer tag by the same line, which replaces the version installed; `uv tool upgrade` does not, since an install names its tag.
A project set up for an older version then does what [Upgrading a project](docs/upgrading.md) says of each version since.
The skill `add-benchmarks` does it with you, when asked to upgrade the project.
The skill is the clone's: check out the same tag in the clone it is linked from before it is asked.

### Setting a project up

With [Claude Code](https://code.claude.com), link the skill `add-benchmarks` from a clone's top:

```sh
ln -s "$PWD/skills/add-benchmarks" ~/.claude/skills/add-benchmarks
```

Then `/add-benchmarks`, in a session in a project, sets it up: it agrees with you on what to measure, writes the benchmarks, the settings and the page, and records the first entry.

By hand, `perfhistory init` writes `perfhistory.toml` and the page, and prints the four steps that follow:

1. In `perfhistory.toml`, replace the examples with the project's benchmarks.
2. In the page, write each section, with a region for each table.
3. `perfhistory run baseline`, then `perfhistory record baseline "The baseline"`.
4. Add to the project's `CLAUDE.md` or contributing page that a change which moves the numbers records an entry in the same commit.

Once the first entry is recorded, change the status line of a page that `init` wrote, which says it is not.

`perfhistory` reads criterion's and gungraun's results itself.
For another harness, a program prints records: `examples/` has two, for hyperfine and for pytest-benchmark, each to copy into a project and name as a records source's command ([Programs that print records](docs/spec.md#programs-that-print-records)).

### Day to day

- `perfhistory needed --since main`: may the change have moved the numbers at all?
  It compares the files changed since the branch left `main` with the settings' `unaffected` and `affected`, and says whether the benchmarks are needed, running none of them.
  On `main` itself it sees only what is not committed: after a merge, `--since` names the commit that `main` was at before it.
  It needs git 2.30 or later.
- `perfhistory run <id>`: runs the benchmarks, and saves them under the id, which is no entry's yet: the id the change would be recorded as, or `try` when none is in mind.
  It asks the system not to sleep while they run, and warns of a command that was paused, whose run is one to run again, under the same id ([Keeping a run awake](docs/spec.md#keeping-a-run-awake)); `--allow-sleep` asks nothing, as on a machine in CI.
- `perfhistory compare --baseline <id>`: has the change moved the numbers?
  It compares the run with the latest entry, recording nothing.
- `perfhistory record <id> "<what changed>"`: if it has, records the run that `compare` read in the history, running nothing itself, and fills the page and its images.
- `perfhistory compare`: compares the last two entries.
- `perfhistory noise`: runs the benchmarks three times, measures the noise from the three runs, and prints each table's `noise` for pasting into `perfhistory.toml`; `perfhistory noise <id> <id>` measures it from runs already made.
- `perfhistory rename <old> <new>`: renames a key in the history, when a benchmark is renamed.
- `perfhistory page --check`: checks, before a commit, that the page and its images are what the history gives.

[The command](docs/spec.md#the-command) says what each does, exactly.

### Charts and the explorer

A `[[chart]]` in `perfhistory.toml` draws a table's metrics as an image in the page, along the entries or along the table's `over` texts ([Charts](docs/spec.md#charts)):

```toml
[[chart]]
id = "search_times"
table = "search"
metric = "time_ns"
```

Its region in the page is where the image goes, as a table's is:

```markdown
<!-- perfhistory:begin search_times -->

<!-- perfhistory:end search_times -->
```

`record` and `perfhistory page` draw it into the settings' `images` directory, beside the trend images.
Its other settings say what it shows: which keys, which entries, a panel for each row, column, `over` text or metric, and a band each key is expected in.
`record` warns of a point of the latest entry outside its band, or with a chart's `warn` only of one over it (`above`), as where a band is a budget, or under it (`below`), as where it is a floor.

`perfhistory explorer` writes one HTML file, at the settings' `explorer`, of every table's metrics over the entries, to look through in a browser ([The explorer](docs/spec.md#the-explorer)).
It is not committed, so `explorer` names a path that the project's `.gitignore` ignores, as `target/benchmarks/index.html`.

Both need the extra `perfhistory[charts]`; without it everything else works.

### Good measurements

`perfhistory` measures nothing, so it can't make a benchmark a good one, but it says what a good measurement comes with, and warns of what it was not given ([What a time comes with](docs/spec.md#what-a-time-comes-with)).
A time, a metric whose name ends with `_ns`, is expected to come with an interval and with its key's `samples`, ten at least.
`report`, `record`, `compare --baseline` and `noise` warn of each that does not; none of the warnings stops a command.
A source's `min_samples` says how many samples it asks for, and `min_samples = 1` asks nothing of its times, for a time that can only be taken once.

A project's `noise` states how far two runs of the same code differ on its machine, in percent for each metric, as `noise = { time_ns = 3 }`: for every key at the top of `perfhistory.toml`, for a table's keys in its `[[table]]`, and for one row's in the row.
A key's noise is its row's, or else its table's, or else the top one, metric by metric, since a build timed ten times and a loop timed a million differ by different amounts.
`perfhistory noise` measures it ([Measuring the noise](docs/spec.md#measuring-the-noise)): on a machine left alone, it runs the benchmarks three times, under the ids `noise_1` to `noise_3`, or as many times as `--runs` says, compares every two of the runs, and prints each table's `noise`: for each metric, a time or not, the largest difference among the table's keys, in whole percent.
Before each run it removes what criterion saved before under the run's id, so that a benchmark that no longer runs is not read from an earlier measuring.
A run that was paused ends it in an error, and it is run again.
Where the benchmarks are too long to run three times at one sitting, run each by itself, as `perfhistory run night_20261208` and `perfhistory run night_20261209`, and `perfhistory noise night_20261208 night_20261209` measures from those; it does not read a source that holds its latest run alone, as gungraun's counts and a records source whose path or command has no `{id}` are, and warns of each.
Criterion's files of an id from before that its run did not save again are read as that run's, so each id a measuring names is one that no run but its own was saved under, as these, with the day in them, are.
That is also the way on a machine where a `run` command fails, as gungraun's does with no `valgrind`: `perfhistory noise` by itself ends in that command's error, and each `perfhistory run` saves what the commands before it measured.
Paste each table's line into its `[[table]]`, and a row's into its row, and remove every other `noise`, the top level's too, but for one of a metric that was not read: a metric that differed in none of a table's keys has no noise there, which is right, since its runs do not differ, and a noise from before that the measuring does not give again would stay its keys'.
Where the settings have a `witness`, and a table's line gives the metric that vouches no noise, add one by hand, as `instructions = 1`, after each measuring: builds move a count a little even where runs do not ([Fewer runs and entries](#fewer-runs-and-entries)).
A table printed with `not measured` had no result to compare, as when its benchmarks did not run here: its `noise` stays, and its rows'.
In a table that was measured, a key that no run has a result of is warned of, and a `noise` that its row states stays too where no other key of the row was compared.
Where three rows or more of a table changed, and one by more than twice each of the others, `noise` prints that row a `noise` of its own, takes the table's from the other rows, and warns of the row: a benchmark to look into, or a line to paste into the row.
A row stands out by chance too, most often in a table of few rows measured from two runs, and more runs make it rare: to undo it, leave the row's line out and write its percent as the table's.
It warns too, row by row, of an interval wider than the noise it measured, with the percent that would cover that row's: mend the benchmark, with more samples, record again an entry that was measured before the mend, and measure again; or give the row of the key that the warning names, or its table where the table has no rows, a `noise` of its own of that percent; or, where most of a table's rows are warned of, write the largest of their percents as the table's.
Measure the noise again when the machine changes, and when a `[[table]]`, or a metric of one, is added: the measuring needs no entry, but on a new machine record an entry of the code as it is first, so that no comparison holds the difference between the two machines.
`compare` marks a change no larger than its key's noise `(within noise)`: it moved nothing.
A machine that sleeps in the middle of a run pauses a benchmark, so `run` asks it not to, and warns of a command over which the wall clock moved 5 seconds or more further than the monotonic one.
What no data shows, a warm-up and a steady machine, is the project's to give: the skill `add-benchmarks` gives each harness its flags, and the page's "Machine" says how a run is kept steady.

### Fewer runs and entries

A change of a parser's comments need not run the benchmarks of its tables, and a benchmark that a new build moved is no news of the code.
Three settings at the top of `perfhistory.toml` keep both out of the history:

- **`unaffected`** lists the files that can't move the benchmarks, as `["docs/**", "parser/**"]`, and **`affected`** those of them that can after all, as `["parser/tables/**"]`.
  `perfhistory needed --since main` checks the files changed against the two lists ([Whether a run is needed](docs/spec.md#whether-a-run-is-needed)).
  A file that neither names counts, so a list that is behind costs a run; and where a directory that `affected` names is renamed, `needed` warns, and asks for a run at any change until the list is mended.
- **`witness`** names, for a metric, the one that vouches for its change, as `{ time_ns = "instructions" }`.
  Two builds of the same code differ by more than two runs of one, which is all that a `noise` measures; a count of instructions hardly differs between them.
  `compare` marks a time that moved where its count stayed within its noise `(instructions steady)` ([Comparing](docs/spec.md#comparing)).
  The count needs a noise for that: where `perfhistory noise` prints none for it, write `instructions = 1` in the table's `noise`.

Neither is proof: a file that was listed wrongly is passed over, and code can be slower with no more instructions.
So run the benchmarks once at the end of each plan, or before each release, whatever `needed` says.
A row marked steady, then or at any change, records an entry only where a change of what the benchmarks time or read, or of how they are run, explains it ([the skill's step 9](skills/add-benchmarks/SKILL.md) has the whole rule).

### In a project's CI

```sh
uvx --from git+https://github.com/reidswanson/perfhistory@v0.6.0 perfhistory page --check
```

It names a tag, since a page is what one version of `perfhistory` draws.
It needs no extra, charts or not: it draws nothing, and finds a stale chart by the hash its image ends with.
The job installs `uv` first, as with `astral-sh/setup-uv`, and anything the project's blocks run.
Give the job no secret: the check runs the project's blocks.

## AI disclosure

Most of this project's code, tests and documentation were written by AI models, from specifications and reviews directed by a human.
Much of what the project accepts and what it produces has been reviewed with care.
Large parts of the code and tests behind that have not been read line by line by a person.
Use it at your own risk; the license's disclaimer of warranty applies.

## License

MIT or Apache-2.0, at your choice ([LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE)).
