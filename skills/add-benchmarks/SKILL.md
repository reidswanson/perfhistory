---
name: add-benchmarks
description: Sets a project up to benchmark itself and to record the results over time with perfhistory, in a history file and in a page of its docs that shows them. Use when the user asks to add benchmarks to a project, to track a project's benchmark results, or to bring a project's existing benchmarks and results into perfhistory.
---

# Add benchmarks

You are setting a project up so that its benchmarks are recorded over time with `perfhistory`, and shown in a page of its docs.
`perfhistory` does what happens once a measurement exists; the project keeps its own benchmarks, and you write them with the user.

The specification is `docs/spec.md` of <https://github.com/reidswanson/perfhistory>, at the tag the user installed, as <https://github.com/reidswanson/perfhistory/blob/v0.4.0/docs/spec.md>.
Read the section a step names before you do the step, and take what `perfhistory` does from there, not from this page.

Do these in order.
Where a step says "ask", ask the user and wait for the answer.

1. **Check that `perfhistory` is installed:** ask the user whether they want charts in the page, and the explorer of the history, which need the extra `perfhistory[charts]`.
   Then run `perfhistory --version`.
   If it is not found, show the user the one install that fits their answer, with the extra or without, as "Installing it" of the README at <https://github.com/reidswanson/perfhistory#installing-it> does, and stop.
   If it is found and the user wants either, check that the extra is there, with `"$(dirname "$(readlink -f "$(command -v perfhistory)")")/python" -c "import matplotlib, plotly"`, which runs the Python that `perfhistory` was installed with.
   Where that fails, show them the install with the extra, and wait until the check passes.
2. **Read the project:** its language, its build tool, any benchmark it has already, any record of its results over time, in whatever form, and how its docs are laid out and written.
   Read its `CLAUDE.md`, its contributing page and its workflow, if it has them, since steps 5 and 9 follow them.
   Show the user, in a few lines, what you found.
3. **Ask what matters:** which operations decide the project's speed or size, on which inputs, and against what target, if any.
   Propose a list from the code, and from the benchmarks it has: each operation, the inputs to run it on, and what to measure of it, such as its time, its instruction count or its peak memory.
   Ask the user to change the list, and measure only what they agree to.
4. **Choose the harness** for the language, and tell the user why:
   - **Rust:** criterion for times.
     Add gungraun for instruction and cache-miss counts where `valgrind` is there, run with `--save-summary=json` by a `[[run]]` after criterion's: `perfhistory run` stops at the first command that fails, so a machine without `valgrind` still has its times.
     For memory, an example that prints records.
   - **Python:** pytest-benchmark, with a copy of `examples/pytest_benchmark_records.py` as a records source's command.
   - **A whole command's time:** hyperfine, with a copy of `examples/hyperfine_records.py`.
   - **Anything else:** whatever the language has, with a program that prints records, writing a file for each run named by `{id}`.

   A project that has benchmarks keeps its harness, unless the user agrees to change it.
   The two programs are in the clone this skill is linked from, at `"$(readlink -f ~/.claude/skills/add-benchmarks)/../../examples"`.
   When that directory does not hold them, as when the skill was copied rather than linked, take them from the tag, at `https://raw.githubusercontent.com/reidswanson/perfhistory/v0.4.0/examples/<name>`.
   Each run's files, as a records source's file named by `{id}`, go in a directory that the project's `.gitignore` ignores, such as Rust's `target/`; add the directory to `.gitignore` when it is not.
   Neither pytest-benchmark nor hyperfine makes the directory of the file it writes, and a new clone has no directory that is ignored: where the project's build does not make it, as `cargo` makes `target/`, the first `[[run]]` is `mkdir -p` of it, as `command = "mkdir -p target"`, and it is not made by hand.
   What is committed is `perfhistory.toml`, the history, the page, the images and the artifacts.
   The spec's sections "The settings", "The readers", "Records" and "Programs that print records" say what each source reads.

   Give each harness what makes its times good ones: runs before the first one timed, so that the code is warm, and ten samples at least, with an interval and the number of samples recorded ("What a time comes with"):
   - **criterion** as it is: it warms up for three seconds and takes 100 samples.
     Set no `sample_size` below 10.
   - **pytest-benchmark** run with `--benchmark-warmup=on` and `--benchmark-min-rounds=10`.
   - **hyperfine** with `--warmup 3`, and its own least of ten runs left as it is.
   - **A program of the project's own:** runs before the first one timed, ten timed runs at least, and a record of its interval and of `samples`, as the two programs print them.

   A time that can only be taken once, as a run of minutes, gets a source with `min_samples = 1`, which asks nothing of its times: ask the user before you write one.

   A table of one metric of several keys side by side, as each step of a pipeline at each size, is a pivot table ("The settings").
   A column computed from others, as a total or a share, is not a table's: it is a block, a program that reads the records and prints Markdown ("Blocks"), or it is dropped; ask the user which.
   Show the user the tables and blocks you have in mind: their rows, their columns and their `over` texts.
5. **Plan the work** as the project's own workflow says, if it has one: the benchmarks, the settings, the page and the line in its conventions are pieces of a plan there.
   Without one, tell the user the steps below and ask whether to go on.
6. **Write the benchmarks,** on fixed inputs: committed, or made from a fixed seed.
   Keep the benchmarks the project has, and change of them only what step 3 agreed.
   Build what they time as the project is released, with its optimizations, and keep each result where the compiler can't drop it, as Rust's `black_box` does.
   Run each once, and show the user what it measured.
7. **Run `perfhistory init`,** with `--page` when the project's docs have a place for the page other than `docs/dev/benchmarks/README.md` ("Starting a project").
   Then replace the examples of `perfhistory.toml` with the project's runs, sources and tables, and write each section of the page, with a region for each shown table and block ("The page", "The tables", "Blocks").
   When `init` kept a page that was there, add the regions to it in place of its hand-written tables of current results, and keep its prose.
   Add each of the template's sections that it lacks, as `templates/page.md` words them ("`init`"): "Machine", and "History" with the region `entries`; and add the region `entry` where it shows its current results.
   Results it records by hand from before, such as dated sections of numbers, are a history from before: ask the user whether `perfhistory` takes them up, as below.
   Where it does not, ask whether they stay under that History as the record of what was measured before `perfhistory`, or go; where it does, they go once its entries are in the history, unless the user keeps them.
   Where the user wants charts (step 1), offer them a chart along the entries of the table that decides the project's speed ("Charts"): a `[[chart]]` of that table and its time, with its region under the page's "Current results".
   Where its lines are too many or too different in size for one panel, `panels` gives each row, column or `over` text a panel of its own, with `share_y = false` when their sizes differ.
   `panels = "metrics"` draws a time above its counts, each metric in a panel with a y-axis of its own.
   A `metric` that is a list draws up to three metrics of each line, each with a dash of its own.
   A `band` for each label draws the range each key is expected in, and `record` warns of a point outside it.
   Ask the user what a band is: where it is a budget, a value to stay under, give the chart `warn = "above"`, so that `record` warns only of a point over it; where it is a floor, a value to stay over, as a rate, give it `warn = "below"`; and where it is a range to stay in, write no `warn`, so that `record` warns of a point on either side.
   Where the user wants the explorer, set `explorer` to a path that the project's `.gitignore` ignores, as `target/benchmarks/index.html`, and tell them that `perfhistory explorer` writes it ("The explorer").
   Where the project has a history of its own from before, a record of its results over time in any form, ask the user whether `perfhistory` takes it up as its history, so that the trends and the charts start at its first entry and not at this one ("The history").
   Such a record is a CSV file, a JSON file, a harness's saved runs, as pytest-benchmark's `.benchmarks/` or criterion's saved baselines, or dated tables or sections of numbers in a page.
   Whatever a program changes of such a file below, it changes with the user's agreement, and you show them the diff:
   - **A CSV file with the columns `id`, `date`, `entry`, `section`, `key`, `metric`, `value`, `low` and `high`** can be the history: set `history` to its path, or move it to where `history` names.
     A record of any other form can't: ask the user whether to write a program that writes it over as a CSV file under those columns, or to leave it as the record of what was measured before.
     Such a program writes what the bullets below ask of a file: for each entry an id and a date of the history's form, oldest first, and for each row the key and the metric as the sources give them here, the value in that metric's unit, for each element where the source's `per_element` is true ("Collecting"), and under `section` the id of the table that lists the key.
     What the record does not hold, as an entry's date or the line that says what changed, ask the user for, and invent none of it.
     It is run once, and is committed only where the user wants it kept.
     A file left as a record is not where `history` names: where it is, as a `history.csv` beside the page, set `history` to another path, or `record` ends in an error of its header.
   - **The file is read before any benchmark runs:** check first that a file is at the path `history` names, since one that is not there is read as a history with no entry, with no error.
     Then run `perfhistory compare`, which reads the history and writes nothing.
     It prints a table, or the error `the history has fewer than two entries`, when the file reads; any other error names what "Reading" refuses, as an empty `value` or a row given twice, and is mended in the file.
     The error `the header has no column id` of a file that has one is a byte-order mark before it, as a spreadsheet writes: remove the mark.
   - **Reading checks no id and no date,** so read them yourself: each id is one that `record` takes, of letters, digits, `.`, `_` and `-` and none of `new`, `base`, `change` and `report`, and each date is `YYYY-MM-DD HH:MM` ("The history").
     One that is not is written over in that form by a program.
   - **The entries are oldest first:** the latest entry is the id that appears last, whatever the dates say, and a run is compared with that one.
     Check the order in which the ids first appear against their dates, and where it is another order, as newest first, put the rows in order with a program that changes no field.
   - **The file names its metrics as the sources do:** list the names under its `metric` column beside those the sources give, as `time_ns`.
     A metric of another name, as `time`, is another metric to `perfhistory`: its trend ends at the file's last entry, and nothing warns of it.
     No command renames a metric, so a program writes the new name in the file's `metric` column.
     Where the unit differs too, as milliseconds for the nanoseconds of `time_ns`, ask the user whether the program converts those numbers, or the file is left as the record of what was measured before.
   - **The file has a `machine` column, or gets one:** a file with none is read with the machine `unnamed` in every entry, and the first command that writes the history writes the column with that name in every row.
     So ask the user for the name of the machine its entries were measured on, and add the column with that name in every row before anything is recorded.
     Ask whether that machine, or the one the file's latest entry names, is this one: where it is, step 8 gives this machine the same name, and where it is not, tell the user that the comparison below holds the difference between the two machines, which `compare --baseline` does not warn of.
   - **The first run here takes an id that no entry of the file has,** since recording an id again replaces that entry's rows: where `baseline` is taken, ask the user for another id, and for a line that says what the entry is, and use them wherever this step and the next say `baseline` and "The baseline".
   - **The run is read against the file before it is recorded:** once the benchmarks have run, below, run `perfhistory compare --baseline <id>`, which compares the run with the file's latest entry and records nothing ("Comparing"), and show the user what it prints.
     A warning `{key} is only in {id}` of a benchmark that both have is a key that changed: give the run the old key with the source's `rename`, or the old rows the new key with `perfhistory rename OLD NEW`, as the user chooses.
     The source's `rename` is one line for many keys that changed the same way; `perfhistory rename` takes one key at a time, and fills the page from the file's latest entry as `perfhistory page` does, so a fault of the page it reports is mended there, the history staying renamed ("The command").
     A benchmark that is new, or gone, is warned of the same way, and needs nothing.
     A key that both have and that has no row in the table, where a time is hardly the same to its last figure in two runs, is a metric of another name: mend it as above.
     A change that neither a change of the code nor another machine explains, as a thousandfold or by the number of a benchmark's elements, is a run that measures something other than the file's rows do, in another unit or not for each element: mend the source, as with its `per_element` ("Collecting"), or convert the file's unit as above, and change no number of the file otherwise.

   Where the project's docs say how to run the benchmarks, make them name `perfhistory run` and `perfhistory record` in place of the harness's own commands.
   Then run the benchmarks with `perfhistory run baseline`, and show the user the tables with `perfhistory report --baseline baseline`, which writes nothing.
   Whenever `run` warns that a command was paused, here and in each later step, the machine slept in it or its clock was set ("Keeping a run awake"): run `perfhistory run` again, under the same id, before anything is compared or recorded; and when it warns that the machine may sleep, tell the user, who keeps it awake by hand or agrees to `--allow-sleep`.
   A warning of a measurement that `report` prints ("What a time comes with") is mended by the run, with more samples, an interval or a quieter machine, and not by a setting, unless the user agrees.
   The tables, the blocks and the page may change after this without another run; a change to the benchmarks, the `[[run]]` commands or the sources needs `perfhistory run baseline` again.
8. **Record the baseline:** ask the user for a short name for this machine, as `desktop` or `ryzen-3900x`, or take the name a history from before gives it (step 7), and tell them to set `PERFHISTORY_MACHINE` to it in their shell's profile, so that every entry recorded here names it ("The command").
   Then `perfhistory record baseline "The baseline"`, with `--machine` and the name if the variable is not set in your shell yet.
   Describe that machine under its name where the page says what the entries were measured on.
   If the page has the template's line `Status: **planned**: the first entry is not yet recorded.`, change it as the project's docs write a page's status, or remove it where they have none.
   Then measure the noise, how far two runs of the same code differ here ("Comparing"): ask the user to leave the machine alone, and run `perfhistory run again` and then `perfhistory compare --baseline again`, twice.
   For each `[[table]]` of the settings, and each metric with a row of one of that table's keys in either of the two tables that `compare` printed, a time or not, take the largest change among those rows in the two, whatever its sign, rounded up to a whole percent, and up to the next one where `compare` printed it as a whole percent, as `+3.0%` is to 4, since its printing to one decimal may hide up to 0.05 of a percent; write it as the metric's noise in that `[[table]]`, as `noise = { time_ns = 3 }`, and write no `noise` at the top level ("The rules").
   Then look for a row that stands out, for each metric apart, in each `[[table]]` in which three or more rows of its `rows` have a change of the metric: a row's change is the largest of the metric among the keys the row stands for, in the two tables that `compare` printed, whatever its sign.
   Where one row's change is more than twice that of every other such row of its table, tell the user, with the row's `key`, the metric, its change and the largest of the others'.
   The user says whether the row gets a `noise` of its own for the metric, which is its change rounded as a table's is, the table's then being taken from its other rows, or the benchmark is looked into as one that is not steady, the table's noise staying as it was measured.
   Then check the noise against the intervals with `perfhistory report --baseline again`, which writes nothing: where it warns of an interval wider than the noise, tell the user, and mend it by the run, with more samples, or, if the user agrees, raise the noise that the key has for the metric, its row's where its row states one for the metric and its table's otherwise, to cover the interval, the least whole percent that its reach, `(high - low) * 50 / abs(value)`, is not above, or, where the key has a row that states none and its table's other rows' intervals are within the table's noise, give that row a `noise` of its own of that number, and run `perfhistory report --baseline again` again, until it warns of no interval wider than its key's noise, since a warning names the first alone of the keys it stands for.
   A run mended here is not the one the entry and the noise were measured from: run and record again, under its own id, the entry the noise was measured against, which replaces it, here with `perfhistory run baseline` and `perfhistory record baseline "The baseline"`, and measure the noise again.
   A noise above 5%, a table's or a row's, is told to the user, with what steadies a machine: nothing else running, mains power, and the CPU's frequency held; the user says whether to keep the number, or to mend the machine, and then run and record the baseline again, as above, before the noise is measured again, since a baseline of the machine before its mend would put the mend's change in the noise.
   Write each table's noise kept, and each row's, under the page's "Machine", with how it was measured.
   Show the user the page.
9. **Add the rules** to the project's conventions, where its `CLAUDE.md` or contributing page keeps them:
   - Before a change is committed, `perfhistory run <id>` and then `perfhistory compare --baseline <id>` say whether it moved the numbers, `<id>` being the id it would be recorded as, any id that is no entry's, as `try` is when none is in mind yet.
   - A change whose rows are each marked `(within noise)` moved nothing, and records no entry for its numbers.
   - A change with a row of neither mark moved the numbers.
     A change with a row marked `(intervals overlap)` and no row of neither mark is run again, under the same id, and moved the numbers only if the second run's `compare --baseline` has a row with neither mark, which is then the run recorded.
   - A change that adds or removes a benchmark, or a metric of one, records an entry whatever the marks: `compare` has no row of what only one side has, and warns only of a key, as `{key} is only in {id}`.
   - A change that moves the numbers records an entry in the same commit, with `perfhistory record <id> "<what changed>"` and no run after the one `compare` read, and says under the page's History what changed and why.
   - In a project that takes pull requests, the maintainer records the entry after the merge, on the machine the history names: two branches that each record one conflict in the history, the page and the images, and a contributor's times are another machine's.
   - `perfhistory page --check` is run before a commit and in CI, by the line of <https://github.com/reidswanson/perfhistory#in-a-projects-ci>, in a job given no secret, since the check runs the project's blocks.
     It compares no time, so it passes on any machine, and draws no chart, so it needs no extra.
   - The benchmarks are run with nothing else running.
   - A run in which `perfhistory run` warns that a command was paused is run again, and is not compared or recorded.
   - When the machine changes, an entry of the code as it is is recorded on it first, with `perfhistory run <id>` and `perfhistory record <id> "<the new machine>"`, and the noise is then measured again against that entry, as <https://github.com/reidswanson/perfhistory#good-measurements> says: measured against an entry of another machine, it would hold the difference between the two machines.
   - A `[[table]]` added later, or a metric that a table's keys gain later, has no noise until it is measured: after the entry that adds it is recorded, its noise is measured against that entry, as <https://github.com/reidswanson/perfhistory#good-measurements> says, and written in its `[[table]]` and under the page's "Machine".

   Show the user the lines you added.
   Then, where the project has CI, show the user a job for it that installs `uv`, as with `astral-sh/setup-uv`, and anything the blocks run, and then runs the line of the README named above, given no secret; ask, and add it to the project's CI when they agree.
   Where the project has no CI, the rule is all.

Do not:

- **Benchmark anything the user did not agree to measure** in step 3.
- **Silence a warning of a measurement** with a `min_samples` or a larger `noise`, a table's or a row's, that the user did not agree to.
- **Run the benchmarks in CI** or record times there: a CI machine's times are noise.
  CI runs `perfhistory page --check`, and nothing else of `perfhistory`.
- **Write a current result into the page by hand:** each is in a region that `perfhistory` fills, or the page goes stale unseen.
- **Record under an id that a history taken up from before has,** which would replace that entry.
- **Change a number of a history taken up from before,** but to convert its unit to the metric's, by a program the user agreed to.
- **Name an entry `new`, `base`, `change` or `report`:** these are criterion's own names, and `perfhistory` refuses them ("The command").
  The first entry is `baseline`, unless a history from before has one of that id.
