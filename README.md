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
uv tool install git+https://github.com/reidswanson/perfhistory@v0.4.0
```

For a project with charts or the explorer, install it with the extra `perfhistory[charts]`, which adds matplotlib and plotly:

```sh
uv tool install "perfhistory[charts] @ git+https://github.com/reidswanson/perfhistory@v0.4.0"
```

To work on `perfhistory` itself, install it from a clone's top instead:

```sh
uv tool install --editable .
```

With `--editable`, a change in the clone takes effect in every project at once.

`perfhistory` runs on Linux and macOS, WSL included; Windows itself is not tested.

Name each machine once, in your shell's profile, since an entry's machine is what keeps two machines' times apart:

```sh
export PERFHISTORY_MACHINE=desktop
```

Without it, or `record`'s `--machine`, an entry is recorded on `unnamed`.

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

- `perfhistory run <id>`: runs the benchmarks, and saves them under the id, which is no entry's yet: the id the change would be recorded as, or `try` when none is in mind.
  It asks the system not to sleep while they run, and warns of a command that was paused, whose run is one to run again, under the same id ([Keeping a run awake](docs/spec.md#keeping-a-run-awake)); `--allow-sleep` asks nothing, as on a machine in CI.
- `perfhistory compare --baseline <id>`: has the change moved the numbers?
  It compares the run with the latest entry, recording nothing.
- `perfhistory record <id> "<what changed>"`: if it has, records the run that `compare` read in the history, running nothing itself, and fills the page and its images.
- `perfhistory compare`: compares the last two entries.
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
`report`, `record` and `compare --baseline` warn of each that does not; none of the warnings stops a command.
A source's `min_samples` says how many samples it asks for, and `min_samples = 1` asks nothing of its times, for a time that can only be taken once.

A project's `noise` states how far two runs of the same code differ on its machine, in percent for each metric, as `noise = { time_ns = 3 }`: for every key at the top of `perfhistory.toml`, for a table's keys in its `[[table]]`, and for one row's in the row.
A key's noise is its row's, or else its table's, or else the top one, metric by metric, since a build timed ten times and a loop timed a million differ by different amounts.
Measure it on a machine left alone: run the benchmarks twice more after an entry is recorded on the same machine, compare each run with it, and take, for each table and each metric with a change of one of that table's keys in either of the two comparisons, a time or not, the largest change among those keys in the two, whatever its sign, rounded up to a whole percent, and up to the next one where `compare` printed it as a whole percent, as `+3.0%` is to 4, since its printing to one decimal may hide up to 0.05 of a percent.
That number is the metric's noise in that table.
A metric that changed in none of a table's keys has no noise there, which is right, since its runs do not differ, so the top level states none, and a top-level `noise` from before is removed, as its keys would take it.
A row whose largest change of a metric is more than twice that of every other row of its table, where three rows or more have one, is a benchmark to look into, or is given a noise of its own, its change rounded as a table's is, and its table's noise is then taken from its other rows.
A noise from before, a table's or a row's, that this measuring does not give again is removed, as its keys would keep it.
A `[[table]]` added later, or a metric that a table gains, has no noise until it is measured so, against the entry that adds it.
Then `perfhistory report --baseline <id>` of the last run, as `record` and `compare --baseline` do, warns of an interval wider than its key's noise: mend the run, with more samples, and then record the entry again, under its own id, and measure the noise again, or raise its table's noise, or its row's, to cover the interval.
`compare` marks a change no larger than its key's noise `(within noise)`: it moved nothing.
A machine that sleeps in the middle of a run pauses a benchmark, so `run` asks it not to, and warns of a command over which the wall clock moved 5 seconds or more further than the monotonic one.
What no data shows, a warm-up and a steady machine, is the project's to give: the skill `add-benchmarks` gives each harness its flags, and the page's "Machine" says how a run is kept steady.

### In a project's CI

```sh
uvx --from git+https://github.com/reidswanson/perfhistory@v0.4.0 perfhistory page --check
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
