# CLAUDE.md

`perfhistory` records a project's benchmark results over time and shows them in its docs.
It is one Python package, `src/perfhistory/`, with the command `perfhistory`.

- `docs/spec.md`: what the command does, exactly.
  Tests are written from it, not from the code.
- `src/perfhistory/cli.py`: the command.
  The other modules are one part of the specification each, named in `docs/dev/testing.md`.
- `skills/add-benchmarks/`: the Claude Code skill that sets a project up, and upgrades one that is.
- `examples/`: programs that turn another harness's results into records, for a project to copy.
- `scripts/check`: every check, in one script.
- `.githooks/`: copies of the shared hooks, which `dev-workflow` writes: never edit them here.

## Commands

Run from the repository's top; `uv` makes the environment from `uv.lock`.

- Test: `PYTHONWARNDEFAULTENCODING=1 uv run pytest -n auto`, which runs the tests on every core, as `-n auto` asks of `pytest-xdist`, and makes an `open` that names no encoding fail its test, as `scripts/check` does
- Format: `uv run ruff format .`
- Lint: `uv run ruff check .`
- Types: `uv run ty check --error-on-warning` (ty 0.0.112, pinned in `pyproject.toml`)
- Markdown: `uv run rumdl check .` to lint, `uv run rumdl fmt .` to fix (rumdl 0.3.0, pinned in `pyproject.toml`)
- The command, from the working tree: `uv run perfhistory`
- Every check, as CI and a commit to `main` run them: `scripts/check`; those of a commit to a feature branch: `scripts/check standard`; those of the docs: `scripts/check docs`

## Conventions

The conventions shared with the maintainer's other projects are `docs/dev/conventions.md`, and `docs/dev/workflow.md` for how work is planned, tested, committed and merged.
Both pages are copies, the same in every project that follows them, so they are never edited here: a change is made at their source, which the maintainer keeps, and copied from it.
Where this repository departs from them, `docs/dev/exceptions.md` says so.
What this repository adds:

- It is Python, so "Rust repositories" has nothing to apply to.
- Python 3.11 or later, and no dependency at run time but for the extra `perfhistory[charts]`, whose matplotlib and plotly `draw.py` and `explorer.py` alone import: the standard library reads TOML, CSV and JSON.
- Every function has type hints and a docstring: `ruff`'s `ANN` rules ask for the hints, and `ty` checks them.
- `ty` is pinned to an exact version, and a newer one is a change of its own, never part of other work.
- A condition that `docs/spec.md` names raises `PerfhistoryError` with the message the command prints, and the command catches nothing else.
  What the specification does not name, such as a harness's file that is not what the harness writes, ends in Python's traceback.
- Python lines are at most 100 columns.
- `rumdl` is pinned in `pyproject.toml` and run as `uv run rumdl`, so it is not installed with `cargo`.
- Every file the command writes has `\n` line endings, as the repository's own files have, and is UTF-8, named so at each `open`.
- `scripts/check` checks that `uv.lock` matches `pyproject.toml`, runs the five checks (the format check, the lint, the types, the tests and the Markdown check), and runs the tests again on Python 3.11, the oldest supported, at the level `full`, which a commit to `main` runs and one to a feature branch does not; the shared hooks in `.githooks/` run it before a commit or a push (`git config core.hooksPath .githooks`, once per clone), and CI (`.github/workflows/ci.yml`) runs it while the repository is public.
- A code comment cites a page by its path and a section's name, as in `docs/spec.md, "Records"`.
- Readable code comes first: nothing here is a hot path.

@docs/dev/conventions.md

@docs/dev/workflow.md

@docs/dev/exceptions.md

## Project tracking

- `docs/project/roadmap.md`: planned and proposed tasks.
  Move a finished task to `docs/project/changelog.md` in the same commit as the work.
- `docs/project/decisions.md`: choices with significant alternatives, newest first.
- `docs/upgrading.md`: what a project set up for an older version changes, version by version.
  The piece that sets a new version adds its section there, in the page's form: each Must and each May, or `No item:` with its reason.
  A change to its "Moving to a newer version" is made in the skill's "Upgrading a project" too, where the two say the same, and a change to that list in the page; a change to either is made in `docs/spec.md`, "The skill", too, where its last paragraph says the same.
- `.claude/plans/`: plans, one directory each, laid out and edited as `docs/dev/workflow.md`, "Plans", says.
  A plan's `design.md` gives exact function signatures with their types, dataclass definitions, and each error's condition and message.

## Workflow and testing

Follow `docs/dev/workflow.md` unless specifically asked to omit part of it.
What is particular to this repository:

- Tests are in `tests/`, one file for each module, run by `pytest` (`docs/dev/testing.md`).
- A stub's body is `raise NotImplementedError`.
- The checks a piece must pass are those of `scripts/check`, without warning.
- The mutation tool is `mutmut` (`docs/dev/testing.md`, "Mutation testing").
- A released tag is never moved: a fix is a new version.

## Code reviews

When asked to review implementation or test code, unless explicitly asked not to:

- Check the plan, if there is one, for notes on the implementation.
- Verify that the implementation matches `docs/spec.md` and the plan, and say whether the specification was the right way to solve the problem, now that the code can be seen.
- Look for every bug.
- Check the page against the code and assume neither is right.
- For each issue, suggest at least one fix; with more than one, say which and why.
