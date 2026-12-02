# perfhistory

Records a project's benchmark results over time and shows them in its docs: a history of entries, the tables of a page, and a trend image for each row.

A project keeps its own benchmarks, in whatever harness suits its language.
`perfhistory` reads what they produce, as a settings file, `perfhistory.toml`, tells it to.

- [The specification](docs/spec.md): the settings, the formats and the command.
- [The docs](docs/README.md): the rest, for working on `perfhistory` itself.

## Using it

### Installing it

Once per machine:

```sh
uv tool install git+https://github.com/reidswanson/perfhistory@v0.1.0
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
- `perfhistory compare --baseline <id>`: has the change moved the numbers?
  It compares the run with the latest entry, recording nothing.
- `perfhistory record <id> "<what changed>"`: if it has, records the run in the history, with no second run, and fills the page and its trend images.
- `perfhistory compare`: compares the last two entries.
- `perfhistory rename <old> <new>`: renames a key in the history, when a benchmark is renamed.
- `perfhistory page --check`: checks, before a commit, that the page and its trend images are what the history gives.

[The command](docs/spec.md#the-command) says what each does, exactly.

### In a project's CI

```sh
uvx --from git+https://github.com/reidswanson/perfhistory@v0.1.0 perfhistory page --check
```

It names a tag, since a page is what one version of `perfhistory` draws.
The job installs `uv` first, as with `astral-sh/setup-uv`, and anything the project's blocks run.
Give the job no secret: the check runs the project's blocks.

## AI disclosure

Most of this project's code, tests and documentation were written by AI models, from specifications and reviews directed by a human.
Much of what the project accepts and what it produces has been reviewed with care.
Large parts of the code and tests behind that have not been read line by line by a person.
Use it at your own risk; the license's disclaimer of warranty applies.

## License

MIT or Apache-2.0, at your choice ([LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE)).
