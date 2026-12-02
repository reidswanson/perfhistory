# Decisions

Status: **record**.

Choices where there were significant alternatives, newest first.
Each records what was decided and why, so it isn't reopened by accident.
Open work is in [roadmap.md](roadmap.md).

## 2026-12-02: One rule for the paths written

- **Decided:** the paths that a command writes or must leave are a list of places, and no place is another, another's `.tmp` file, or inside either, but for a page, a history or `perfhistory.toml` inside `trends`.
  Two forms of message, `is the same path as` and `is inside`, name every fault but a trend image's path.
- **Why:** the list of pairs grew a pair at a time, and each review of it found a pair it had missed; a later kind of path is a place added, and no pair.
- **Costs:** three messages changed their wording in 0.1.1, and which of two faults is reported first.
- **Alternatives:** keeping every message as it was, which needs a special case of the rule for each; refusing a page inside `trends` too, which would refuse a project whose `trends` is its docs directory; allowing an artifact's `to` inside `trends` where it is no trend image's path, as a page is, which would make one exception for every file, but would load settings that 0.1.0 refused, where this release changes no outcome, and would let a project copy its own files into the directory that `perfhistory` draws into.

## 2026-12-01: A change is compared under an id of its own

- **Decided:** a change is run under the id it would be recorded as, `perfhistory run <id>`, and compared with the latest entry by `perfhistory compare --baseline <id>`; if it moved the numbers, `perfhistory record <id>` records that run with no second one.
  The README and the skill `add-benchmarks` give this to every project.
- **Why:** `run` runs every command and saves every source's files under the id, so what is compared is the change's run, whatever the sources; `record` collects from the saved run, so the run that was compared is the one recorded.
- **Costs:** an id is chosen before it is known whether the change will be recorded; `try` stands in when none is in mind, and is then run again under the entry's id.
- **Alternatives:** `perfhistory compare --baseline new`, criterion's latest run, which needs no `run`; but collecting for `new` reads every source for it, so a records source whose path or command has `{id}` fails, and criterion's `new` is whatever `cargo bench` ran last, which after a filtered run holds some keys of an older run, compared without a word.
  A run under `try` and a second run under the entry's id, which costs a full run on each recorded change.

## 2026-12-01: The tests run with `PYTHONWARNDEFAULTENCODING=1`

- **Decided:** CI's two test steps set `PYTHONWARNDEFAULTENCODING=1`, and `CLAUDE.md` gives the same command for a local run, so that an `open` that names no encoding raises `EncodingWarning`, which `filterwarnings = ["error"]` makes a failure.
- **Why:** every file the command writes is UTF-8, named so at each `open`, but on a machine whose locale's encoding is UTF-8, as CI's is, a test of the bytes passes without it.
  The variable checks every module's opens for one line; a test that ran the code in a subprocess under `-X warn_default_encoding` would check one module, at the cost of a process.
  The tests of pieces 03 and 04 passed under it when it was added.

## 2026-11-30: Paths are portable to Windows

- **Decided:** a path that `perfhistory` writes, `page`, `history`, `trends`, an artifact's `to` and `init --page`, holds no `\`, no `:` and no part that is `..`, on every platform, so that it stays below the root wherever the command runs.
- **Why:** on Windows a `:` names a drive, as in `C:/docs`, and a path below it is outside the root; no Windows file name holds one.
  Every project that uses `perfhistory` today is on Linux, but that is no reason to limit its later use or development on Windows.
- **Costs:** a `:`, which a POSIX file name may hold, is refused there too.
- **Alternatives:** a `perfhistory` for POSIX systems alone, which would accept the `:` and say so in the docs; refusing a `:` only when the command runs on Windows, which would make one `perfhistory.toml` load on one machine and not on another.

## 2026-11-30: A command with a settings file, and programs for what the file can't say

- **Decided:** a project describes its tables in `perfhistory.toml`; a table or a measurement the file can't describe is a program of the project's own, which prints records for the history or reads records and prints a block of the page.
- **Why:** `zimo-scorer` and `subexpectations` are the two projects whose benchmark scripts `perfhistory` is built to take the place of.
  `zimo-scorer`'s report and three of `subexpectations`' tables are rows of keys under columns of metrics, which a file can say; `subexpectations`' other tables each need code.
  A program that speaks a text format can be in the project's language, needs no library, and can be tested alone.
- **Costs:** a block's program is run each time the page is filled; a table that is almost one the file can say needs a program, or a change of layout.
  `zimo-scorer`'s per-hand table is one: it shows its count of hands in a label's cell and a fixed estimate after the numbers, and under a settings file the first is a column of the metric `elements` and the second a label, before the numbers.
- **Alternatives:** a Python library that each project's script calls, which lets every project differ again and makes Python the language of every project's benchmarks; a settings file grown until it can compute, which becomes a language of its own.

## 2026-11-30: Records are tab-separated lines

- **Decided:** one text format, a key, a metric and a value on a line, in both directions.
- **Why:** any language prints it with one line of code; the examples of both `zimo-scorer` and `subexpectations` already print tab-separated lines; a block reads it with a split.
- **Costs:** no nesting, and no tab or line break in a key or a value; a key whose first character is `#` can't be given, since its line is passed over, and such a key of another reader is passed over by a block that reads the text as records are read; a text that reads as a number is one to a numeric column, to a trend and to `compare`, though a column of `text` or `code`, and the history, keep it as it was written, `1.10` or `007`.
- **Alternatives:** JSON, which needs a library in some languages and care with numbers in others; CSV, whose quoting is where hand-written output goes wrong.

## 2026-11-30: The page is drawn from the history

- **Decided:** `record` writes the history and then fills the page from it; `page` does the second step alone.
- **Why:** the page can be redrawn after a change to the settings without rerunning anything; what the page shows is what was recorded, to the digit.
- **Costs:** a number that is shown must be recorded; `report` and `compare --baseline` are the only ways to see a run without recording it.
- **Alternatives:** drawing from the run's files, as the scripts of `zimo-scorer` and `subexpectations` do, which ties the page to a `target/` directory that is not committed.

## 2026-11-30: An entry names its machine

- **Decided:** the history has a `machine` column, set from an option or the environment, and `unnamed` otherwise.
- **Why:** a time means nothing against a time from another machine, and the history is what is compared.
- **Costs:** the histories of `zimo-scorer` and `subexpectations` each gain a column; the name is the user's to keep the same.
- **Alternatives:** the host's name, which would put a private name in a public repository unasked; a description of the processor, which changes with a kernel update and still misses what matters.

## 2026-11-30: The first version stops at the tables and the trends

- **Decided:** 0.1.0 has no headline chart and no interactive page.
- **Why:** the charts of that kind that `zimo-scorer` and `subexpectations` draw differ most, and need a drawing library, where everything else needs none; the tables and the history are what a third project needs first.
- **Costs:** until a later version draws them, each project keeps a chart script.
- **Alternatives:** carrying `subexpectations`' charts over whole, which would fix their design before a second project has used it.

## 2026-11-30: A table is plain or pivot

- **Decided:** a table has a row for each key, with its metrics in the columns, or it is a pivot table, whose columns each name a key, so that a row holds one metric of several keys side by side.
- **Why:** `paper-shaper`'s one table has a row for each size and a column for each step, and `subexpectations` has the shape twice; with a row for each key, `paper-shaper`'s would be thirty-six rows where the project's page has a few.
- **Costs:** two kinds of table in the settings, with rules of their own for `{}` and `{row}`; a pivot table's columns can't be computed from each other, so a total or a share is still a block.
- **Alternatives:** a block for each such table, which puts the commonest shape after the plain one into every project's scripts; one kind of table in which every cell names its key, which makes the plain table as long to write as the pivot one.

## 2026-11-30: Only the keys a table lists are recorded

- **Decided:** a result whose key is in no table is dropped with a warning; a hidden table lists keys that are recorded and not shown.
- **Why:** the history then holds what the project chose to track, and a benchmark added for an experiment does not enter it by accident.
- **Costs:** a new benchmark needs a row before it is recorded.
- **Alternatives:** recording everything a source gives, which fills the history with whatever a harness happens to have on disk.

## 2026-11-30: Types are checked by ty, pinned, with ruff asking for the hints

- **Decided:** the type checker is `ty`, pinned to an exact version in the `dev` dependencies; `ruff`'s `ANN` rules ask that every function has type hints, and a newer `ty` is a change of its own.
- **Why:** `ty` follows the typing specification closely and is fast; the package depends on the standard library alone, so no library's stubs or plugins are there for a young checker to get wrong; and a pin means that no release of `ty` changes what a commit must pass.
- **Costs:** `ty`'s releases are still 0.0.x, so it may miss what an older checker reports, and a newer version may report more or rename a setting; `ty` reports no function that lacks a hint, so that rule is `ruff`'s, in a second tool.
- **Alternatives:** `mypy` in strict mode, which is stable, slower, and asks for the hints by itself; `basedpyright`, which is stable too, and follows the specification less closely than `ty` does.

## 2026-11-30: The workflow and conventions pages are copies, kept the same in every project

- **Decided:** `docs/dev/workflow.md` and `docs/dev/conventions.md` are copies of two pages the maintainer keeps for all of their projects; each is the same in every project that follows it, carries a stamp that names the version it was copied from, and is never edited here; what this repository adds is in its `CLAUDE.md`, and where it departs from a page is in `docs/dev/exceptions.md`, which wins over the page.
- **Why:** the pages were copied by hand between the maintainer's projects and had drifted; a copy in each repository still documents how it was built, which a page kept outside it would not.
- **Costs:** the pages' source is not public, so a reader of this repository sees the pages and not where a change to them is made; the conventions page has a section for Rust repositories, which has nothing to apply to here.
- **Alternatives:** a copy of `zimo-scorer`'s workflow page made by hand, which nothing would keep in step; a link to another repository's page, which would leave this repository without the rules it was built under.
