# Conventions

<!-- A copy of the shared page conventions.md at 0b27e4c7770e: never edit it here -->

Status: **built**.

The conventions of every repository that follows them, with [workflow.md](workflow.md) for how work is planned, tested, committed and merged.
This page is the same in every such repository.
The repository's `CLAUDE.md` adds what is its own, such as its checks and where its algorithm pages live.
Where this repository departs from the page, [exceptions.md](exceptions.md) says so, and it wins; everything it does not name applies as written.

## Every repository

### Text and Markdown

- Everything written in a repository is in American English: its docs, its comments, its messages and the names in its code.
  Text written before the repository followed this rule is corrected as it is touched: prose where it is edited, and a name in code only by renaming all of its uses at once, which an edit to one use does not ask for.
  A dated entry of the repository's records is history, and keeps its spelling.
- Markdown has one sentence per line, with no length limit, so a changed sentence is a changed line in a diff.
  `rumdl` 0.3.0 checks it: `.rumdl.toml` holds the rules, `rumdl check .` must pass, and `rumdl fmt .` fixes what it can.
  The section for the repository's language, below, says how `rumdl` is installed; a repository with neither language says so in its `CLAUDE.md`.
- Text files have `\n` line endings on every platform: `.gitattributes` has `* text=auto eol=lf`.

### Checks

- The repository's checks, which its `CLAUDE.md` lists, pass with warnings as errors on every commit that reaches a feature branch or `main`.
  The section for the repository's language, below, says what they are at least.
- One script runs them all: `scripts/check`, a POSIX shell script that takes no arguments and may be run from anywhere in the repository.
  It runs every check, whether or not one before it failed, and prints `==> <command>` before each.
  It ends with `checks passed` and the status 0 when every check passed, and otherwise with `checks failed:` and each failed command on a line of its own, on standard error, and the status 1.
- Git's hooks run the script: the repository commits copies of the shared hooks `pre-commit`, `pre-merge-commit` and `pre-push` in `.githooks/`, and each clone turns them on once with `git config core.hooksPath .githooks`.
  - Before a commit on any branch but a piece branch ([workflow.md](workflow.md#branches-and-commits)), the first two refuse a tree with a change that is not staged or with a file that is not tracked or ignored, so that the checks see what is committed, and then run the script and refuse the commit if it fails.
    `.gitignore` has `.claude/plans/`, so that a plan is never such a file.
  - `pre-push` refuses to push to such a branch a commit whose files have not passed the checks in this work tree, and runs them itself when the commit is `HEAD` and nothing in the work tree or the index differs from it.
  - A clone keeps each tree that passed in `.git/checked-trees`, and a linked worktree in a ledger of its own, so that no tree that passed is checked again in that work tree.
  - A commit on a piece branch, or on no branch, is not checked, since a step's commit need not pass.
  - Git runs no hook for a fast-forward merge, a rebase, a cherry-pick or a revert, nor when `git reset` or `git branch -f` moves a branch.
    A commit that one of these puts on a branch that is checked is refused by `pre-push` where the repository has a remote, and whoever makes one runs `scripts/check` by hand first.
  - `--no-verify` skips the hooks, and is used only where the user says so.
  - A repository may keep hooks of its own in `.githooks/`, each under a name that no shared hook has, as `post-commit`, and each named in its `CLAUDE.md`.
    A shared hook is never replaced or edited: a repository that needs more of one has the shared hook changed, for every repository.
- Where the repository has CI, it runs the checks only while the repository is public, when GitHub's standard runners are free: its workflow, `.github/workflows/ci.yml`, has one job, which sets up the tools the checks need and runs `scripts/check`, under `if: ${{ !github.event.repository.private }}`.
  A private repository therefore spends no minutes and has its hooks as its only gate, and making it public turns its CI on.
- A repository whose checks ran otherwise before it followed this rule is brought to it by a task on its roadmap.
- No check reads the plans, `.claude/plans/`: they are not in git, and a plan quotes malformed Markdown, other pages' links and sketches of code on purpose.
  `.rumdl.toml` leaves the directory out (`exclude` under `[global]`), and so do the settings of any other tool that would read it, such as `ruff`'s `extend-exclude`.

### Algorithm pages

Each significant algorithm a repository implements has a page of its own in its developer docs, written by the plan that adds the algorithm and named in its `design.md`.
An algorithm page has these:

- **The idea:** the page opens with prose on the algorithm's main idea and the insights that motivate how it works.
- **The steps:** a step-by-step guide follows, one part at a time: what the part does and how.
- **The code:** where the prose describes what the code does, it links to the lines that do it, as [Links to code](#links-to-code) says, and says how that code carries the idea out.
- **Names:** a well-known algorithm or data structure is named where it is used, with a link to its description: a Wikipedia article, or a primary source such as its paper or its author's site.
- **Examples:** small examples make an abstract or intricate idea concrete.
- **Diagrams:** a diagram shows a structure or a process wherever it helps the reader, of whatever kind fits.
  It need not be clearer than the prose: a diagram that reinforces the prose, or gives another way to think about the idea, earns its place too.
  Some examples, not a complete list: a graph for an adjacency list, a tree for nested text, a state machine, a flow of steps, a table's layout in memory, or a sequence of calls.
  A diagram is Mermaid, which GitHub draws and a diff can read, or a text drawing in a code block.

A review of an algorithm page checks the prose against the code and assumes neither is right: the code may be right and the prose wrong, the prose right and the code wrong, both wrong, or both right.
Each disagreement is a finding, which says which side is wrong and why.

### Links to code

A link from a page of the docs to lines of code names, in backticks as its text, an item on the first line it points to, as in ``[`decompose`](path/to/file.rs#L42)``, or `#L42-L51` for a range, so that a check can tell when the code has moved.

- Where the repository runs such a check, its `CLAUDE.md` names it.
- The commit that moves the code fixes the links to it, whatever its piece's files.
- A review still checks that each link points at the lines its prose describes, which no check can know.

### Command-line tools

Every command-line tool that the repository offers its users has a help option and a version option.
A command-line tool is a program or script run from a shell, whatever arguments it takes; it is offered to users when it is meant for a use beyond the repository's own development, which its README or user docs usually show by presenting it as something to run.
A program that serves only the repository's own development is not covered, even where the README presents it, such as a script of its checks or benchmarks, a script that sets up a working copy, a test, or a hook.

- `-h` and `--help` print the help to stdout and exit with status 0.
  Each subcommand has them too, and prints its own help.
- `-V` and `--version` print one line, `<name> <version>`, to stdout and exit with status 0.
  `<name>` is the command's name, as its usage line gives it.
  Only the top-level command has them.
  That line is the version's one fixed form: a script or another tool that needs the version reads it from this option.
- The top-level command's help names the version too, wherever it fits, as a convenience for its reader.
- Help takes precedence: given both to the top-level command, in either order, the command prints the help and nothing else.
  A test runs both orders, since a parser such as Python's `argparse` acts on whichever comes first.
- A package's version is written in one place: the file that declares the package or its workspace, such as `Cargo.toml` or `pyproject.toml`.
  A tool gets its version from that file, when it is built or when it runs, and never from a second copy in its code, so a release changes one line.
  A script that is part of no package prints the version of the repository's package or workspace.
- A command-line tool written before the repository followed this rule is brought to it by a task on the repository's roadmap.

### Workflow

Work is planned in pieces, built test-first, and merged a plan at a time: [workflow.md](workflow.md) has the rules.
In short: a feature branch per plan, a branch per piece with a commit per step, each finished piece squashed into the feature branch, and the feature branch merged into `main` with `git merge --no-ff`; a plan of one piece has no feature branch, and its piece branch is squashed into `main`.

## Rust repositories

- Edition 2024.
  The MSRV is the stable release when it was last raised, and the root `Cargo.toml` holds it (`rust-version`); raise it freely while nothing outside depends on the crates.
- In a workspace, shared package metadata and lints live in the root `Cargo.toml` (`[workspace.package]`, `[workspace.lints]`); each crate inherits them with `field.workspace = true` and `[lints] workspace = true`.
- Lints: clippy `all` + `pedantic` warn, `unsafe_code` denied, clippy `undocumented_unsafe_blocks` warn, `missing_docs` warn, so every public item needs a `///` doc comment.
- Safe code is a strong preference, not a rule.
  `unsafe` is used only where safe code was tried and measured to fall short, or where no safe way exists, as at some foreign-function boundaries.
  Each use has `#[expect(unsafe_code, reason = "…")]` on the smallest item that holds it, a `// SAFETY:` comment that says why each of its requirements holds, and an entry in the repository's decisions that records the need and the safe code it replaced.
- Rust doc comments are wrapped at 100 columns.
- The mutation tool is `cargo mutants`.
- `rumdl` is installed with `cargo install rumdl@0.3.0 --locked`.
- The checks are at least fmt, clippy, test, doc and the Markdown check.

## Python repositories

- Python 3.11 or later, and `pyproject.toml` holds the oldest version supported (`requires-python`).
- `uv` runs everything: the dev tools are in the `dev` group of `pyproject.toml`, and `uv.lock` is committed.
- `ruff` formats and lints, with lines of at most 100 columns.
- `ty` checks the types, pinned to an exact version in the dev dependencies.
  It does not report a missing type hint, so ruff's `ANN` rules are selected beside it.
  It is upgraded as a change of its own, never as part of other work.
  If it gives wrong results for a library the repository depends on, the repository may use another checker, and records why in its decisions.
- The tests are run by `pytest`, with `hypothesis` for property tests, and the mutation tool is `mutmut`.
  A warning raised in a test fails it: `pyproject.toml` has `filterwarnings = ["error"]` under `[tool.pytest.ini_options]`.
- `rumdl` is one of the dev tools, pinned to its exact version and run as `uv run rumdl`.
- The checks are at least format, lint, types, test and the Markdown check.
