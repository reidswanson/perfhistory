# Workflow

<!-- A copy of the shared page workflow.md at 1ef52d95ecec: never edit it here -->

Status: **built**.

How work is planned, tested, committed and merged, as part of [the conventions](conventions.md).
This page is the same in every repository that follows it.
The repository's `CLAUDE.md` adds what the page leaves to it: its language, where its tests live and its checks.
Where this repository departs from the page, [exceptions.md](exceptions.md) says so, and it wins; everything it does not name applies as written.

## Plans

Work of more than one step starts with a plan, and the plan is approved before anything is written.
"Frontier" is the most capable model available, "lower tier" a cheaper one no weaker than Opus 5.5, and "any tier" any model.
A plan is written by a frontier model and [reviewed](#reviewing-a-plan) before it is approved.
A plan is a directory, `.claude/plans/<timestamp>-<name>/`, in the repository that does most of the work.
The timestamp is `%Y%m%dT%H%M%S`, as in `20261009T134205-some-plan/`.
A plan is not in git: the repository's docs, roadmap, changelog and decisions are written from it and never cite it.

| File | What it holds |
|---|---|
| `README.md` | The context, [the table of pieces](#the-table-of-pieces), and what the plan leaves out. Every session reads it, so it stays short. |
| `design.md` | The engineering specification: everything needed to build the plan, with nothing left to ask or to choose. |
| `decisions.md` | A dated log, newest last, of every choice made after the plan was approved. |
| `pieces/NN-name.md` | One piece of the work, from [the piece template](#the-piece-template). |
| `review.md` | The reviews of the plan, before it is approved ([Reviewing a plan](#reviewing-a-plan)) and once it is built ([Finishing a plan](#finishing-a-plan)): one section per review, titled `Review N, before approval: <model>, <date>` or `Review N, at the finish: <model>, <date>`, with numbered findings, each marked fixed or declined with its reason. |

The first line under each file's title names the model that wrote it, as in `Written by: Opus 5.5`.
A finished plan is marked so: as a paragraph of its own right after the `Written by:` line of its `README.md`, or of its single file if it is one, it gets the line `Finished: <timestamp>`, with the local time in ISO 8601 to the second, as in `Finished: 2026-11-30T14:05:00`.
A plan of more than one piece is finished when every piece is Done and [its review](#finishing-a-plan) is closed; a plan of one piece, when its piece is Done.
The line is added as soon as the plan is finished, by the session that sets its last piece Done or closes its review, without being asked, and before the plan is merged, or squashed if it has one piece.

`design.md` is a rigorous engineering specification, not a sketch.
Someone who has read it and their piece file, and nothing else of the plan, can build the piece exactly, without asking a question or making a choice of their own.
For everything the plan adds or changes, it gives:

- **The interface:** exact signatures, type definitions and error types, each with its documented behavior.
  The repository's `CLAUDE.md` says what that means in its language.
- **The behavior:** what each function gives for every kind of input, the edge cases included; each error with the condition that raises it and its exact message; and the algorithm, wherever more than one would fit the signature.
- **The formats:** every file, output and message the work reads or writes, byte for byte where a test compares it.
- **The layout:** each file and directory created or changed, and each dependency or setting added.
- **The test inputs,** where the plan's tests are data: each case's input in full, and what its expected output must show.
- **The algorithm pages:** each significant algorithm the plan adds or changes, and the page of the developer docs that explains it, as the repository's conventions ask.
- **The reasons:** for each choice, what was turned down and why, so that no session reopens it without new grounds.

A decision is a strong preference, not a proof, whoever made it, the user included.
A session that finds a clearly better solution, on grounds the decision did not weigh, stops and reports it; it never departs from the decision on its own.
The user decides, and the change is logged as any other.

A plan that changes no code still specifies its formats, its layout and the content of what it writes.
A gap found later is a defect of the plan: the choice is logged under the piece's "Decisions", and `design.md` is corrected where it stands.
It is a blueprint, not the code: it says what must hold, and leaves the bodies to the implementer.
A plan of one piece may be a single file, `<timestamp>-<name>.md`, with the template's sections.
Its reviews as a plan are subsections of its "Reviews", titled as the sections of `review.md` are.
After writing a plan to its directory, stop and ask for instructions.

### Reviewing a plan

A plan is reviewed before it is approved, since every piece builds from it and a fault in it reaches all of them.

1. **Reviews of the plan,** each in a session of its own that has not read its author's reasoning: as many as the user wants, by a model of any tier, the last by a frontier model.
   Each reads the whole plan and writes numbered findings, each with its fix, to its `review.md`.
2. **The user decides each finding:** to fix, or declined with its reason, marked in `review.md`.
3. **A frontier session revises the plan** where it stands.
4. **The review is repeated** when its fixes were serious; the user decides when to stop, the last review is a frontier one, and the plan is approved once its findings are closed.

The review asks:

- **Completeness:** could each piece be built from `design.md` and its piece file alone, with no question to ask and no choice to make?
- **Tests:** does each piece's test specification cover what the piece must do, its edge cases and errors included?
- **Approach:** is the plan the right way to solve its problem, and are its pieces small and in the right order?
- **Records:** does it name every page, roadmap line, changelog entry and decision the work will change?

### Editing a plan

- **Edit in place.**
  `design.md` and the piece files say what is true now.
  When something changes, change the text where it stands, and add a dated line to `decisions.md` that says what changed and why.
- **No appended sections.**
  Never add a section such as "After the review" to a file: a reader should not have to reconcile a text with its corrections.
- **A fix is a piece.**
  Work that a review adds after its piece is Done becomes a new numbered piece, not a section of the old one.
- **A choice the specification didn't make** is written under "Decisions" in its piece file when it is made.
- **A session reads `README.md` and its own piece file**, and `design.md` where the piece cites it.
  It shouldn't need the rest.

### Status

A piece has one status, in its file and in the `README.md` table: Planned, Tests approved, Implemented, Reviewed or Done.
A piece with no code is Implemented once it is written, and Reviewed once its review is revised.
Done is set only when the user says so, after the last review.

### The table of pieces

The `README.md` of a plan that is a directory has a section "The pieces": a table with one row per piece, in order, and exactly these columns, so that the table reads the same in every plan of every repository.

| #   | Piece       | Status      | Needs | Code | Test reviews | Impl reviews | Mutants |
| --- | ----------- | ----------- | ----- | ---- | ------------ | ------------ | ------- |
| 01  | The records | Done        | none  | no   | -            | 1/1          | -       |
| 02  | The parser  | Reviewed    | 01    | yes  | 2/2          | 2/2          | 0       |
| 03  | The command | Implemented | 01    | yes  | 2/2          | 1/0          | -       |

Reviews of the plan: 2 before approval, 0 at the finish.

- **#** is the piece's number, as in the name of its file.
- **Piece** is its name, as in the title of its file.
- **Status** is its [status](#status).
- **Needs** is the numbers of the pieces it depends on, as in `01, 02`, or `none`.
- **Code** is `yes` if the piece changes code and `no` if not; a piece with `no` is [written, reviewed once and revised](#the-cycle-for-a-piece).
- **Test reviews** is the reviews of the piece's tests finished so far, a stroke, and the revisions that followed them: `2/1` is a second review whose revision is still to be made.
- **Impl reviews** is the same for the reviews of its implementation.
  A piece with no code has `-` under "Test reviews", and its reviews and revisions are counted here.
- **Mutants** is `-` until the mutation gate has run, and then the number of mutants that survived its last run; a piece with no code keeps `-`.

The number of reviews is the number of subsections of that kind under the piece file's "Reviews": a subsection's title starts with `Tests` or with `Implementation`, and every subsection of a piece with no code counts as the second kind.
The session that finishes a review, a revision or the mutation gate changes the piece's cell, and a session that changes a piece's status changes it in the table and in the piece file.
The line under the table counts the sections of the plan's `review.md`, of each of its two kinds, and the session that writes such a review adds one.

### The piece template

```markdown
# Piece NN: <name>

Written by: <model>

Status: Planned

Depends on: <pieces, or none>

## Goal

What the piece adds, in a few sentences, and what it leaves to later pieces.

## Files

Each file the piece creates or changes. A session changes nothing outside them.

## Specification

The piece's part of `design.md`, by section name, and anything narrower than it.

## Test specification

Each test to write: what it checks, the rule or doc it comes from, and its kind
(golden file, property test or unit test).

## Decisions

Dated. Each choice the specification didn't make, with what was chosen and why.

## Reviews

One subsection per review, titled `Tests review N: <model>, <date>` or `Implementation review N: <model>, <date>`, with numbered findings.
The revision marks each finding fixed, or declined with its reason.

## Verification

The commands that show the piece is finished, and the mutation gate's result.
```

## The cycle for a piece

A piece of code is built test-first.
Each step is a session of its own, so that no reviewer has read its author's reasoning.
The plan has already fixed what the piece builds: `design.md` its signatures, and the piece file its test specification.

1. **Stubs** (any tier): the piece's types and signatures from `design.md`, with bodies that only fail (`todo!()` in Rust, `raise NotImplementedError` in Python).
2. **Tests** (lower tier): the tests, from the test specification.
   They compile, and each fails at a stub.
3. **Review of the tests** (lower tier).
4. **Revision of the tests** (lower tier).
5. **Review of the tests** (lower tier, or frontier if the user chooses), which also asks whether the test specification was right.
6. **Revision of the tests** (the tier of step 5).
   The piece is now Tests approved.
7. **Implementation** (lower tier): the code, until the tests and the repository's checks pass.
   The piece is now Implemented.
8. **Review of the implementation** (lower tier).
9. **Revision of the implementation** (lower tier).
10. **Review of the implementation** (lower tier, or frontier if the user chooses), which also asks whether the specification was the right way to solve the problem.
11. **Revision of the implementation** (the tier of step 10).
12. **The mutation gate:** run the repository's mutation tool on the piece's code.
    Each mutant that survives is a missing test, code that isn't needed, or a change with no effect, and the piece file says which.
    The piece is now Reviewed.

The rules of the cycle:

- **Tests come from the specification, the docs and the rules**, or from a brute-force reference, never from the implementation.
- **The implementer changes no test and no stub's signature.**
  If one looks wrong, it stops and reports; a frontier session decides whether the test or the specification changes, and the change is logged.
- **A gap in the plan stops the step that finds it.**
  The session reports it, and a frontier session corrects the plan, as [Plans](#plans) says, before the step goes on.
- **Every review is a full review**, written into the piece file's "Reviews".
  The first review of the tests and of the implementation also checks the plain things: every case of the test specification is there, nothing outside the piece's files changed, the checks pass, and an implementation commit touched no test.
- **Every finding comes with a fix,** in every review, of a plan or of a piece: at least one, and with more than one, which the reviewer would take and why.
- **Passing tests do not show that the code is right.**
  The implementer builds to the specification, and a review reads the code against it and looks for what no test reaches.
  A fault found this way gets a failing test first, written from the specification, and then its fix.
- **A review round is repeated** when the last one found something serious; the user decides when to stop.
- **A piece with no code** (docs, records, configuration) is written, reviewed once and revised.

## Finishing a plan

A plan of more than one piece ends with a review of the plan as a whole, before its feature branch is merged.
Each piece's reviews saw one piece; this one sees what the pieces add up to.

1. **Reviews of the plan,** each in a session of its own, once every piece is Done and squashed into the feature branch: as many as the user wants, by a model of any tier, the last by a frontier model.
   Each reads `README.md`, `design.md` and the feature branch's whole change against `main`, and writes numbered findings, each with its fix, to the plan's `review.md`.
2. **The user decides each finding:** to fix, or declined with its reason, marked in `review.md`.
3. **Each fix is a new numbered piece**, built with [the cycle for a piece](#the-cycle-for-a-piece).
4. **The review is repeated** when its fixes were serious; the user decides when to stop, the last review is a frontier one, and the plan is finished once its findings are closed.
5. **The plan is marked finished:** its `README.md` gets its `Finished:` line, without being asked, and the feature branch is then merged.

The review asks:

- **Purpose:** does the plan as built do what its `README.md` says it is for, with nothing of `design.md` missing and nothing left unjoined between pieces?
- **Redundancy:** did the pieces add anything twice: helpers, types, tests or docs that repeat each other, or something the repository already had?
- **Simplification:** with the whole implementation in view, what could be simpler or better: an abstraction only one caller uses, a layer the later pieces made needless, a design the code shows was not the best?
- **Quality:** is the whole as readable, maintainable and efficient as the repository's goals ask?
- **Records:** do the docs, changelog, decisions and benchmarks, where there are any, agree with what was built, and does each significant algorithm have its page, with links that point at the code as it now is?
- **The table:** do the statuses, the counts of reviews and the mutation results of the `README.md` table agree with the piece files, and its line of the plan's reviews with `review.md`, which the review reads for this question?

## Which test to write

- **Golden files** for behavior seen from outside: an input beside its expected output, a directory of them run by one test function, so that a new case is a new file.
  Malformed inputs are golden files too, each beside the errors it should give.
  An expected output is written or read line by line by hand, and never accepted from the implementation unread.
- **Property tests** for what holds on every input: it returns, its invariants hold, a round trip gives back what went in, it agrees with a brute-force reference.
  A property test is as good as its generators, so run the mutation tool against it alone to see what it reaches.
- **Unit tests** for what those two can't reach or pin down cheaply: a private helper with intricate logic, a limit that is hard to hit from outside.
  One test over a table of cases, not many tests that differ by a value.
- **The mutation tool decides what is redundant:** a unit test that catches no mutant the integration tests miss is a candidate to remove.

## Branches and commits

- **A feature branch per plan**, off `main`, named for the plan.
  A plan of one piece has none: its piece branch is off `main` and is squashed into `main`.
- **A branch per piece**, off the feature branch's tip, with one piece open at a time unless two are independent.
- **A commit per step** on the piece branch, for each step that changes the repository.
  These commits need not pass the tests.
  Their messages name the piece and the step: `Piece 3 (stubs)`, `Piece 3 (tests): write`, `Piece 3 (tests): revise after review 2`, `Piece 3 (impl): write`, `Piece 3 (impl): revise after review 1`.
- **A finished piece is squashed into the feature branch** (`git merge --squash`, then one commit whose message describes the piece), once it is Done.
  That commit passes every check, and holds the records the piece moved: its changelog entry, its decisions, and its benchmark entry where the repository keeps benchmarks.
  Its branch is then deleted (`git branch -D`), and the next piece starts from the feature branch's tip, never from an old piece branch.
- **A finished plan is merged into `main` with `git merge --no-ff`**, never squashed, so `git log --first-parent main` shows one line per plan and the commits under it are one per piece.
  A plan is merged once it has its `Finished:` line ([Plans](#plans)).
  The roadmap's task moves to the changelog in the plan's last piece; a piece the plan's review adds corrects that entry if it changes what was built.
- **If `main` moves while a feature branch is open**, merge `main` into it between pieces.
- **An agent asks before it commits, merges or deletes a branch**, each time.
