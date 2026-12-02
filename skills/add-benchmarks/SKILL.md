---
name: add-benchmarks
description: Sets a project up to benchmark itself and to record the results over time with perfhistory, in a history file and in a page of its docs that shows them. Use when the user asks to add benchmarks to a project, or to track a project's benchmark results.
---

# Add benchmarks

You are setting a project up so that its benchmarks are recorded over time with `perfhistory`, and shown in a page of its docs.
`perfhistory` does what happens once a measurement exists; the project keeps its own benchmarks, and you write them with the user.

The specification is `docs/spec.md` of <https://github.com/reidswanson/perfhistory>, at the tag the user installed, as <https://github.com/reidswanson/perfhistory/blob/v0.1.0/docs/spec.md>.
Read the section a step names before you do the step, and take what `perfhistory` does from there, not from this page.

Do these in order.
Where a step says "ask", ask the user and wait for the answer.

1. **Check that `perfhistory` is installed:** run `perfhistory --version`.
   If it is not found, show the user how to install it, as "Using it" of the README at <https://github.com/reidswanson/perfhistory#using-it> does, and stop.
2. **Read the project:** its language, its build tool, any benchmark it has already, and how its docs are laid out and written.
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
   When that directory does not hold them, as when the skill was copied rather than linked, take them from the tag, at `https://raw.githubusercontent.com/reidswanson/perfhistory/v0.1.0/examples/<name>`.
   Each run's files, as a records source's file named by `{id}`, go in a directory that the project's `.gitignore` ignores, such as Rust's `target/`; add the directory to `.gitignore` when it is not.
   What is committed is `perfhistory.toml`, the history, the page, the trend images and the artifacts.
   The spec's sections "The settings", "The readers", "Records" and "Programs that print records" say what each source reads.

   A table of one metric of several keys side by side, as each step of a pipeline at each size, is a pivot table ("The settings").
   A column computed from others, as a total or a share, is not a table's: it is a block, a program that reads the records and prints Markdown ("Blocks"), or it is dropped; ask the user which.
   Show the user the tables and blocks you have in mind: their rows, their columns and their `over` texts.
5. **Plan the work** as the project's own workflow says, if it has one: the benchmarks, the settings, the page and the line in its conventions are pieces of a plan there.
   Without one, tell the user the steps below and ask whether to go on.
6. **Write the benchmarks,** on fixed inputs: committed, or made from a fixed seed.
   Keep the benchmarks the project has, and change of them only what step 3 agreed.
   Run each once, and show the user what it measured.
7. **Run `perfhistory init`,** with `--page` when the project's docs have a place for the page other than `docs/dev/benchmarks/README.md` ("Starting a project").
   Then replace the examples of `perfhistory.toml` with the project's runs, sources and tables, and write each section of the page, with a region for each shown table and block ("The page", "The tables", "Blocks").
   When `init` kept a page that was there, add the regions to it in place of its hand-written tables of current results, and keep its prose.
   Add each of the template's sections that it lacks, as `templates/page.md` words them ("`init`"): "Machine", and "History" with the region `entries`; and add the region `entry` where it shows its current results.
   Ask the user whether results it records by hand from before, such as dated sections of numbers, stay under that History as the record of what was measured before `perfhistory`, or go.
   Where the project's docs say how to run the benchmarks, make them name `perfhistory run` and `perfhistory record` in place of the harness's own commands.
   Then run the benchmarks with `perfhistory run baseline`, and show the user the tables with `perfhistory report --baseline baseline`, which writes nothing.
   The tables, the blocks and the page may change after this without another run; a change to the benchmarks, the `[[run]]` commands or the sources needs `perfhistory run baseline` again.
8. **Record the baseline:** ask the user for a short name for this machine, as `desktop` or `ryzen-3900x`, and tell them to set `PERFHISTORY_MACHINE` to it in their shell's profile, so that every entry recorded here names it ("The command").
   Then `perfhistory record baseline "The baseline"`, with `--machine` and the name if the variable is not set in your shell yet.
   Describe that machine under its name where the page says what the entries were measured on.
   If the page has the template's line `Status: **planned**: the first entry is not yet recorded.`, change it as the project's docs write a page's status, or remove it where they have none.
   Show the user the page.
9. **Add the rules** to the project's conventions, where its `CLAUDE.md` or contributing page keeps them:
   - Before a change is committed, `perfhistory run <id>` and then `perfhistory compare --baseline <id>` say whether it moved the numbers, `<id>` being the id it would be recorded as, any id that is no entry's, as `try` is when none is in mind yet.
   - A change that moves the numbers records an entry in the same commit, with `perfhistory record <id> "<what changed>"` and no second run, and says under the page's History what changed and why.
   - In a project that takes pull requests, the maintainer records the entry after the merge, on the machine the history names: two branches that each record one conflict in the history, the page and the images, and a contributor's times are another machine's.
   - `perfhistory page --check` is run before a commit and in CI, by the line of <https://github.com/reidswanson/perfhistory#in-a-projects-ci>, in a job given no secret, since the check runs the project's blocks.
     It compares no time, so it passes on any machine.

   Show the user the lines you added.
   Then, where the project has CI, show the user a job for it that installs `uv`, as with `astral-sh/setup-uv`, and anything the blocks run, and then runs the line of the README named above, given no secret; ask, and add it to the project's CI when they agree.
   Where the project has no CI, the rule is all.

Do not:

- **Benchmark anything the user did not agree to measure** in step 3.
- **Run the benchmarks in CI** or record times there: a CI machine's times are noise.
  CI runs `perfhistory page --check`, and nothing else of `perfhistory`.
- **Write a current result into the page by hand:** each is in a region that `perfhistory` fills, or the page goes stale unseen.
- **Name an entry `new`, `base`, `change` or `report`:** these are criterion's own names, and `perfhistory` refuses them ("The command").
  The first entry is `baseline`.
