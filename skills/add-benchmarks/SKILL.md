---
name: add-benchmarks
description: Sets a project up to benchmark itself and to record the results over time with perfhistory, in a history file and in a page of its docs that shows them, and moves a project that is set up to a newer perfhistory. Use when the user asks to add benchmarks to a project, to track a project's benchmark results, to bring a project's existing benchmarks and results into perfhistory, or to upgrade a project that uses perfhistory to a newer version of it.
---

# Add benchmarks

You are setting a project up so that its benchmarks are recorded over time with `perfhistory`, and shown in a page of its docs.
`perfhistory` does what happens once a measurement exists; the project keeps its own benchmarks, and you write them with the user.

The specification is `docs/spec.md` of <https://github.com/reidswanson/perfhistory>, at the tag the user installed, as <https://github.com/reidswanson/perfhistory/blob/v0.6.0/docs/spec.md>.
Read the section a step names before you do the step, and take what `perfhistory` does from there, not from this page.

A project that has a `perfhistory.toml` is set up already.
When the user asks to upgrade such a project, to move it to a newer `perfhistory`, or to take up what a newer version added, do "Upgrading a project", at the end of this page, in the place of the steps below.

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
     gungraun takes a baseline's name of letters, digits and `_` alone, so where its `[[run]]` saves one by `{id}`, each id the project runs under is of those, as `perfhistory noise`'s are.
     For memory, an example that prints records.
   - **Python:** pytest-benchmark, with a copy of `examples/pytest_benchmark_records.py` as a records source's command.
   - **A whole command's time:** hyperfine, with a copy of `examples/hyperfine_records.py`.
   - **Anything else:** whatever the language has, with a program that prints records, writing a file for each run named by `{id}`.

   A project that has benchmarks keeps its harness, unless the user agrees to change it.
   The two programs are in the clone this skill is linked from, at `"$(readlink -f ~/.claude/skills/add-benchmarks)/../../examples"`.
   When that directory does not hold them, as when the skill was copied rather than linked, take them from the tag, at `https://raw.githubusercontent.com/reidswanson/perfhistory/v0.6.0/examples/<name>`.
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
   Where a key has a time and a count of instructions, as gungraun's `instructions`, write `witness = { time_ns = "instructions" }` at the top of the settings, with each count of misses that is measured, as `l1_misses = "instructions"` and `ll_misses = "instructions"`, in it, so that `compare` marks what a build moved and the code did not ("Comparing").
   Ask the user which files can't move the benchmarks, proposing a list from what they measure, and write it as `unaffected`, with those under its patterns that can as `affected` ("Whether a run is needed"): the docs, and a crate, a package or a directory that the benchmarks do not measure, though they may be built with it.
   Leave out each file that you or the user are unsure of, since a file that neither list names counts; and name in `affected` what the benchmarks read of a part that `unaffected` names, as its types, its tables or a test that pins what they are given.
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
   Then measure the noise, how far two runs of the same code differ here ("Measuring the noise"): ask the user to leave the machine alone, and run `perfhistory noise`, which runs the benchmarks three times, under the ids `noise_1` to `noise_3`, compares every two of the three runs, and writes nothing to the settings.
   Where it ends in the error of a run that was paused, run it again.
   Where it ends in the error of a `run` command that fails on this machine, as gungraun's with no `valgrind`, make the runs with `perfhistory run noise_20261208T1405_1` and `perfhistory run noise_20261208T1405_2`, with the date and time the measuring starts in the place of `20261208T1405`, each of which saves what the commands before the failing one measured, and run `perfhistory noise noise_20261208T1405_1 noise_20261208T1405_2`, which does not read a source that holds its latest run alone and warns of each: a `noise` stated for its metrics stays.
   Criterion's files of an id from before that its run did not save again are read as that run's, so each id a measuring names is one that no run but its own was saved under, as these, with the time in them, are, even on a measuring again the same day.
   Paste each table's `noise` line that it prints into that `[[table]]`, and a row's into that row, and write no `noise` at the top level ("The rules").
   Where the settings have a `witness`, and the line of a table whose keys have the metric that vouches, as `instructions`, gives it no noise, or the table has none, add it by hand, as `instructions = 1`, at this measuring and at each one after: a count that does not differ between two runs still differs a little between two builds, and with no noise it would not be steady, and its own row would have no mark.
   On a measuring again, first remove each `noise` that an earlier one wrote, a row's among them, but for those that this step says stay: the lines printed are the whole of what the runs measured.
   A table printed with `not measured` had no result to compare: tell the user, and leave whatever `noise` it states.
   Where it warns that a key or a metric has no result in a run, a benchmark did not run: mend it, and measure again, in the same form.
   Where it warns that a key has no result in any run, tell the user, and leave whatever `noise` its row states where no other key of the row has a result in two runs, since nothing of the row was compared.
   Where it warns of a change with no percent, tell the user: the metric is 0 in a run, and has no noise in percent.
   Where it warns that a row stands out, tell the user, with the warning.
   The user says whether the row keeps the `noise` of its own that was printed, or the benchmark is looked into as one that is not steady, or, where the row is a benchmark as its table's others are and stood out by chance, its line is left out and its percent is written as the table's.
   Where it warns of an interval wider than the noise measured, which it does once for each row, tell the user, and mend it by the benchmark, with more samples, or, if the user agrees, cover it: write the percent that the warning says the interval reaches as the `noise` of the metric in the row of the key that the warning names, or in its table where the table has no rows, or, where most of a table's rows are warned of, write the largest of their percents as the table's.
   Then run `perfhistory report --baseline` with the last id the measuring named (`noise_3` after `perfhistory noise` by itself), which writes nothing, and tell the user if it still warns of an interval wider than a noise.
   A benchmark mended here is not what the entry and the noise were measured from: run and record again, under its own id, the entry, which replaces it, here with `perfhistory run baseline` and `perfhistory record baseline "The baseline"`, and measure the noise again, in the same form.
   A noise above 5%, a table's or a row's, is told to the user, with what steadies a machine: nothing else running, mains power, and the CPU's frequency held; the user says whether to keep the number, or to mend the machine, and then run and record the baseline again, as above, and measure the noise again, since an entry of the machine before its mend would put the mend's change in the next comparison.
   Write each table's noise kept, and each row's, under the page's "Machine", with how it was measured.
   Show the user the page.
9. **Add the rules** to the project's conventions, where its `CLAUDE.md` or contributing page keeps them:
   - Before the benchmarks are run for a change, `perfhistory needed --since <the branch the change goes into>` says whether they are: where it says that they are not needed, none is run and no entry is recorded.
     It is asked on the change's own branch, or before the change is committed.
     Where the maintainer records after a merge, `--since` names the commit that the branch was at before that merge, or before the first of the merges not yet measured: with the branch's own name, it sees only what is not committed, and, after a merge with nothing uncommitted, says that no file changed.
     A file that `unaffected` in `perfhistory.toml` does not name counts, so a new one costs a run until it is listed; a warning of a stale pattern of `affected` is mended in the change that finds it.
   - Before a change is committed, `perfhistory run <id>` and then `perfhistory compare --baseline <id>` say whether it moved the numbers, `<id>` being the id it would be recorded as, any id that is no entry's, as `try` is when none is in mind yet; where a `[[run]]` gives it to gungraun's `--save-baseline`, it holds only letters, digits and `_`, which gungraun takes as a baseline's name.
   - The marks of `compare` say whether the numbers moved, at a change and at the run at the end of a plan alike:
     - A row marked `(within noise)` moved nothing.
     - A row marked `(<metric> steady)`, as `(instructions steady)`, is most often a build that moved a time and not the code, and counts for nothing, unless something changed since the latest entry **explains** it: a change that gives this row's benchmark a reason to move as it did with its count hardly moved, as another layout of the data it reads, another order of its reads, a condition that the processor guesses wrong more often, or another way to run it, as a `[[run]]` that pins it to a core.
       That the code it times changed is not enough, and a change of what builds or sets up its inputs explains the row only where the inputs themselves are then different, in what they hold or in how they are laid out.
     - A run with a row of no mark moved the numbers.
     - A run with no such row, but with one marked `(intervals overlap)` or a steady one that is explained, is made again, under the same id, and moved the numbers only if the second run has a row of no mark or a steady one that is explained, which is then the run recorded.
     - Any other run moved nothing, and records no entry for its numbers.
   - Once at the end of each plan, or before each release where the project has no plans, the benchmarks are run and compared whatever `needed` says: this finds what the lists of `perfhistory.toml` passed over, and a slowdown that no count shows.
   - A change that adds or removes a benchmark, or a metric of one, records an entry whatever the marks: `compare` has no row of what only one side has, and warns only of a key, as `{key} is only in {id}`.
   - A run that moved the numbers is recorded as an entry, with `perfhistory record <id> "<what changed>"` and no run after the one `compare` read, in the same commit as the change it was made for, or in a commit of its own where it is made at the end of a plan, before a release or after a merge; the page's History says what changed since the latest entry and why the numbers moved, or that no change explains it.
   - In a project that takes pull requests, the maintainer records the entry after the merge, on the machine the history names: two branches that each record one conflict in the history, the page and the images, and a contributor's times are another machine's.
   - `perfhistory page --check` is run before a commit and in CI, by the line of <https://github.com/reidswanson/perfhistory#in-a-projects-ci>, in a job given no secret, since the check runs the project's blocks.
     It compares no time, so it passes on any machine, and draws no chart, so it needs no extra.
   - The benchmarks are run with nothing else running.
   - A run in which `perfhistory run` warns that a command was paused is run again, and is not compared or recorded.
   - When the machine changes, an entry of the code as it is is recorded on it first, with `perfhistory run <id>` and `perfhistory record <id> "<the new machine>"`, so that no comparison holds the difference between the two machines, and the noise is measured again there, with `perfhistory noise`, as <https://github.com/reidswanson/perfhistory#good-measurements> says, there too where a `run` command fails.
   - A `[[table]]` added later, or a metric that a table's keys gain later, has no noise until it is measured: `perfhistory noise`, on the code that has it, as <https://github.com/reidswanson/perfhistory#good-measurements> says, prints its lines, which are pasted as that section says, with the noise of a `witness` that it adds by hand, and written under the page's "Machine".
   - The project is set up for `perfhistory` 0.6.0, which is installed at the tag `v0.6.0` by the line of <https://github.com/reidswanson/perfhistory#installing-it>; a newer version is taken up with the skill `add-benchmarks`, when asked to upgrade the project, or as <https://github.com/reidswanson/perfhistory/blob/main/docs/upgrading.md> says, and either changes this line and the tag of the CI's line.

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

## Upgrading a project

You are moving a project that is set up to the version of `perfhistory` that this skill is of, 0.6.0.
What each version asks of a project is `docs/upgrading.md` of the repository, at that tag: read it in the clone this skill is linked from, at `"$(readlink -f ~/.claude/skills/add-benchmarks)/../../docs/upgrading.md"`, and where that file is not there, as when the skill was copied rather than linked, at <https://github.com/reidswanson/perfhistory/blob/v0.6.0/docs/upgrading.md>.
Read it first, and take each version's items from there, not from this page: its "Moving to a newer version" is what these steps do with the user.
"Step 2 above" and the like name a step of the list this page opens with.

Do these in order.
Where a step says "ask", ask the user and wait for the answer.

1. **Check the version installed:** run `perfhistory --version`.
   Where it is not found, or prints a version below 0.6.0, show the user the install line of this version, `uv tool install git+https://github.com/reidswanson/perfhistory@v0.6.0`, or, where the project's `perfhistory.toml` has a `[[chart]]` or an `explorer`, `uv tool install "perfhistory[charts] @ git+https://github.com/reidswanson/perfhistory@v0.6.0"`, tell them that the line replaces the version installed, and wait until `perfhistory --version` prints 0.6.0.
   Where it prints a version above 0.6.0, this skill is older than the command: tell the user to bring the clone that the skill is linked from to that version's tag, and stop.
   Where the project has a `[[chart]]` or an `explorer`, check that the extra is there, as step 1 above does.
2. **Find the version the project was set up for,** as step 2 of `docs/upgrading.md` says, and take from there, not from this page, the forms a project names a version in, which of several is the project's, and how a dated record is read.
   The clone in which that step's `git describe` is run, for a commit that is no tag's, is the one this skill is linked from: `git -C "$(readlink -f ~/.claude/skills/add-benchmarks)/../.." describe --tags --abbrev=0 <commit>`.
   Where the project names no version, or a commit whose version neither `git ls-remote` nor that clone gives, as where the skill was copied or its clone lacks the commit, ask the user; and where the user does not know, read the **May** items of every section of the page, from that of 0.1.1.
   Where any version that the project names, a dated record's among them, is above 0.6.0, whatever the oldest is, the project is newer than this skill: tell the user to bring the clone that the skill is linked from, and the command, to that version, and stop.
   Tell the user the two versions, or that the project names none.
   Where they are the same, say so, and ask whether to read the **May** items of every section all the same, as where the project names no version, for one that the project left.
3. **Read the project,** as step 2 above does: its `perfhistory.toml`, its page, its history's header and its latest entry, its CI, and the rules of `perfhistory` in its conventions.
   Then read the machine that the history's latest entry names beside `PERFHISTORY_MACHINE` in your shell: an upgrade is made on the machine that the history names, and this list says nothing of one made on another.
   Tell the user that this upgrade takes this machine to be the one that the history names `<the history's name>`, and stop where they say that it is not.
   - **The variable gives the history's name, or names none where the history's name is `unnamed`:** change nothing: `record` writes that name, and nothing is renamed.
   - **The variable names none, and the history's name is not `unnamed`:** an entry that this upgrade records is recorded with `--machine` and the history's name; tell the user to set the variable to that name in their shell's profile, as step 8 above does.
   - **The variable gives another name:** it names this machine otherwise, so an entry that this upgrade records is recorded with `--machine` and the history's name.
     Where the history's name is `unnamed`, the project never named its machine: tell the user so, and ask nothing of the variable, since neither the variable nor a rule of `unnamed` would pick this machine out.
     Otherwise, tell the user that the variable names this machine so for every project recorded from this shell, and ask whether to set it to the history's name in their shell's profile, or to keep it, where step 9 adds to the project's conventions a rule that, on the machine that the history names `<the history's name>`, where `PERFHISTORY_MACHINE` names it otherwise, an entry is recorded with `--machine <the history's name>`.

   Then list for the user, version by version, the oldest first, each item of the page that applies to the project, by the item's own `Applies:`, with what doing it would change: each **Must** of every section, whatever version step 2 found, and each **May** of the sections after that version.
   Items that share a `Do:`, as those of the noise, are listed once, under the newest version.
   An item whose test needs a run, as a warning that `report` prints, is listed as one to be seen at step 7.
   An item whose `Do:` is a rule of the conventions is listed as one that step 9 does, and is not asked about.
   List with them each other rule of step 9 above that the project's conventions lack, which step 9 adds too, so that the user has seen every one before step 4's question.
   A rule of step 9 above whose text names a kind of project, as the one of a project that takes pull requests, is listed as one that step 9 adds where the project's docs or records say that it is of that kind, and is left out where they say that it is not; where they say neither, ask the user whether it is.
   Every **Must** is done; ask which of the other **May** items the project takes, with each question that an `Applies:` has for the user.
4. **Plan the work** as the project's own workflow says, if it has one, as step 5 above does: an upgrade is a change of the project, and is committed as its changes are.
   Without one, tell the user the steps below and ask whether to go on.
   Where the project's conventions keep the move of `perfhistory`'s version as a change of its own, ask the user whether the upgrade is that one change, or two, made in this order: steps 5, 6 and 8, the move with its **Must** items and its page, and then steps 7 and 9, the **May** items and the rules.
5. **Do each Must,** the oldest version first, as its item says, and show the user the diff of each.
   A program that changes the history changes it with the user's agreement, and changes no value, no id and no date of it.
   A **Must** records nothing, one that changes a source among them: tell the user that the entries recorded before keep what they hold, and that the next entry recorded has what the source now gives.
   A `perfhistory rename` fills the page and writes the images as `perfhistory page` does, so the page it draws is read at step 6.
   Then run `perfhistory page --check`, which writes nothing: an error of the settings is a **Must** that is not done yet, and is mended before anything else.
   Where a **Must** changed a source or the program of one, ask the user whether to run the benchmarks once, to see that the source gives what it gave: `perfhistory run <id>`, under an id that is no entry's, as `try`, and then `perfhistory compare --baseline <id>`, which records nothing.
   Each key of the latest entry then has a row, and no warning says that a key is only in one of the two, but for a benchmark that the project added or removed since that entry; a fault is mended in the source, and the run made again.
   Where the user does not agree, tell them that the next run is the first of the source as it now is.
6. **Fill the page:** where the check says that the page or an image is stale, run `perfhistory page`, since a page is what one version of `perfhistory` draws.
   Show the user the diff of the page against the page as it was before the upgrade, whatever drew it, a rename of step 5 among them, and not the diff of `perfhistory page` alone.
   An upgrade records nothing: where a number that the page shows changed, tell the user, with the diff, and go on only when they agree that it is a format that changed.
   `perfhistory page` removes no image, whether or not it ran here: list the images that the page no longer names, in the directories that step 4 of `docs/upgrading.md` gives and by the path it says an image is looked for by, and remove them where the user agrees.
   `perfhistory page --check` then passes.
7. **Do each May the user took,** the oldest version first, as its item says, by the step above that does the same for a new project: the measuring of the noise of step 8 above, the chart and its band of step 7 above, the witness and the two lists of step 7 above, and the flags of a harness and its first `[[run]]` of step 4 above.
   Where the page has no "Machine" for the noise to be written under, add the section as step 7 above adds it to a page that `init` kept.
   Where step 3 listed an item to be seen by a run, see it first, by `perfhistory report --baseline <id>`, which writes nothing: of the run that step 5 made; or, where there is none and the user took the item of the noise, of the last run of its measuring, which is then the first **May** done; or, with neither, of a run that the user agrees to, `perfhistory run <id>`, under an id that is no entry's.
   Where the report warns as the item says, ask whether the project takes the item, as step 3 asked of the others; where no run is made, tell the user that the item was not tested.
   Where a **May** that changes a benchmark, a `[[run]]` or a source is done after this upgrade's measuring of the noise, as an item seen by its last run and then taken, measure the noise again once the item is done, and paste its lines in the place of the first: the noise measured before it is of the benchmarks as they were.
   Where step 8 above says to run and record the baseline again, the upgrade records an entry of its own, under an id that is no entry's, and replaces none.
   A change to a benchmark, a `[[run]]` or a source is read as the rules of step 9 above say, with `perfhistory run <id>` and `perfhistory compare --baseline <id>`, and records an entry where it moved the numbers, or where it added or removed a metric, as `samples`, whatever the marks; nothing else of an upgrade records one.
   Where a text of the project, a rule of its conventions or a sentence of its docs or its settings' comments, says how a thing is done or what it does that a May taken changes, as a noise worked out by hand or a band that warns on both sides, change it with it, and show the user the lines.
8. **Change each version** that step 2 found to this one, the CI's line among them, but for a dated record's: a tag to `v0.6.0`, the version with no `v` to 0.6.0, a commit to that tag's commit, which `git ls-remote https://github.com/reidswanson/perfhistory 'refs/tags/v0.6.0^{}'` gives, and a link to the tag.
   A line that installs or runs `perfhistory` from its repository with no tag, as a CI's `uvx --from git+https://github.com/reidswanson/perfhistory perfhistory page --check`, runs `main`: give it this version's tag, as step 1's lines have it, where the user agrees.
   Show the user the lines.
9. **Bring the project's rules to step 9's,** above: add each rule that the project's conventions lack, a **May**'s among them, as the rule of the version, without asking, since a project that this skill sets up has every one; and change each that says what step 9 above no longer does, as a noise worked out by hand.
   A rule whose text names a kind of project, as the one of a project that takes pull requests, is added only where step 3 found the project to be of that kind.
   Where the user kept, at step 3, a `PERFHISTORY_MACHINE` that names the history's machine otherwise, add the rule that, on the machine that the history names `<the history's name>`, where `PERFHISTORY_MACHINE` names it otherwise, an entry is recorded with `--machine <the history's name>`.
   Where the project has neither a `CLAUDE.md` nor a contributing page, ask the user where the rules go; where its conventions state the rules of `perfhistory` in more than one place, as in `CLAUDE.md` and in a page that it includes, the rules go beside their fullest statement, and tell the user of the others.
   Keep the project's own wording where it says the same.
   Show the user the lines you changed.
   Where the project has CI and no job of it runs `perfhistory page --check`, show the user the job and ask, as step 9 above does.

Do not:

- **Change a value, an id or a date of the history.**
  A **Must** renames a key or a metric there, and nothing else.
- **Record an entry for the upgrade itself:** it moves no number.
- **Do a May the user did not take,** but for a rule of the conventions, which step 9 adds.
- **Leave a Must untested,** of any version up to 0.6.0: the project's version bounds the **May** items alone.
