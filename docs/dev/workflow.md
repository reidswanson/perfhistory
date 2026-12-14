# Workflow

<!-- A copy of the shared page workflow.md at 663d24fba6ec: never edit it here -->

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
| `review.md` | The reviews of the plan, before it is approved ([Reviewing a plan](#reviewing-a-plan)) and once it is built ([Finishing a plan](#finishing-a-plan)): one section per review, titled `Review N, before approval: <model>, <date>` or `Review N, at the finish: <model>, <date>`, with its [findings](#findings), each marked fixed or declined with its reason. |

Every plan has this form, whatever its size: a plan of one piece is a directory with the same files, its piece in `pieces/01-name.md` and its one row in [the table of pieces](#the-table-of-pieces), and is never a single file.
A plan written as a single file before the repository followed this rule keeps its form.
The first line under each file's title names the model that wrote it, as in `Written by: Opus 5.5`.
A finished plan is marked so: as a paragraph of its own right after the `Written by:` line of its `README.md`, it gets the line `Finished: <timestamp>`, with the local time in ISO 8601 to the second, as in `Finished: 2026-11-30T14:05:00`.
A plan of more than one piece is finished when every piece is Done and the user says [its review](#finishing-a-plan) is closed; a plan of one piece, when its piece is Done.
The line is added as soon as the plan is finished, by the session that sets its last piece Done or is told that its review is closed, without being asked, and before the plan is merged, or squashed if it has one piece.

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
The one exception is a reversal made by a revision of the `review-loop` skill, as [the cycle for a piece](#the-cycle-for-a-piece) says.

A plan that changes no code still specifies its formats, its layout and the content of what it writes.
A gap found later is a defect of the plan: the choice is logged under the piece's "Decisions", and `design.md` is corrected where it stands.
It is a blueprint, not the code: it says what must hold, and leaves the bodies to the implementer.
After writing a plan to its directory, stop and ask for instructions.

### Reviewing a plan

A plan is reviewed before it is approved, since every piece builds from it and a fault in it reaches all of them.

1. **Reviews of the plan,** each in a session of its own that has not read its author's reasoning: as many as the user wants, by a model of any tier, the last by a frontier model.
   Each reads the whole plan and writes its [findings](#findings) to its `review.md`.
2. **The user decides each finding:** to fix, or declined with its reason, marked in `review.md`.
3. **The plan is revised** where it stands, as [Editing a plan](#editing-a-plan) says.
4. **The user decides whether the review is repeated,** which the severity of its fixes informs; the last review is a frontier one, and the plan is approved when the user says so.

The review asks:

- **Completeness:** could each piece be built from `design.md` and its piece file alone, with no question to ask and no choice to make?
- **Tests:** does each piece's test specification cover what the piece must do, its edge cases and errors included?
- **Approach:** is the plan the right way to solve its problem, and are its pieces small and in the right order?
- **Records:** does it name every page, roadmap line, changelog entry and decision the work will change?

### Editing a plan

- **Edit in place.**
  `design.md` and the piece files say what is true now.
  When something changes, change the text where it stands, and add a dated line to `decisions.md` that says what changed and why.
- **A frontier session changes the plan,** or a session of any tier that the user has explicitly authorized to make that change.
  An authorization covers the change it names, not later ones, and the line in `decisions.md` says the user authorized it.
  The one standing authorization is the `review-loop` skill's, of [the cycle for a piece](#the-cycle-for-a-piece): unless it is invoked with `plan-edits=ask`, each revision it starts may make the changes to its piece's part of the plan that its fixes need, and logs each as authorized by that invocation.
  It covers no change that alters what another piece builds or has built, and a reversal only as that section says.
- **No appended sections.**
  Never add a section such as "After the review" to a file: a reader should not have to reconcile a text with its corrections.
- **A fix is a piece.**
  Work that a review adds after its piece is Done becomes a new numbered piece, not a section of the old one.
- **A choice the specification didn't make** is written under "Decisions" in its piece file when it is made.
- **A session reads `README.md` and its own piece file**, and `design.md` where the piece cites it.
  It shouldn't need the rest.

### Status

A piece has one status, in its file and in the `README.md` table, which names the last step of [the cycle](#the-cycle-for-a-piece) it has reached:

| Status         | Set by               | The piece has                                                              |
| -------------- | -------------------- | -------------------------------------------------------------------------- |
| Planned        | the plan             | nothing built yet                                                          |
| Stubs written  | step 1               | its types and signatures, with bodies that only fail                       |
| Tests written  | step 2               | its tests, each failing at a stub, with their reviews under way            |
| Tests approved | the user, at step 7  | its tests, approved by the user                                            |
| Impl written   | step 8               | its code, passing the tests and checks, with its reviews under way         |
| Impl approved  | the user, at step 14 | its code, approved by the user after the mutation gate                     |
| Done           | the user, at step 15 | its records written and its verification run, and the user's word that it is finished |

A status only moves forward.
Another round of review leaves the piece where it is, and work found after it is Done is a new piece.
The status and the counts of reviews in [the table of pieces](#the-table-of-pieces) together say which step is next: Tests written with `1/0` is a piece whose first review of its tests waits for its revision, and Tests written with `2/2` is a piece that waits for the user, who approves its tests or asks for a third review.
A piece with no code has no stubs and no tests: it is Impl written once it is written, and Impl approved when the user approves it, after its review and revision.
A session sets Tests approved, Impl approved or Done only after the user has said so, and the user's word covers the piece and the status it names, not later ones.
A second review, a review with no findings and a mutation gate with no survivors are not approval.
A session that finishes a review, a revision, the mutation gate or the finish leaves the status where it is, and after any of these but a review, it says that the piece waits for the user.

### The table of pieces

A plan's `README.md` has a section "The pieces": a table with one row per piece, in order, and exactly these columns, so that the table reads the same in every plan of every repository.

| #   | Piece       | Status        | Needs | Code | Test reviews | Impl reviews | Mutants |
| --- | ----------- | ------------- | ----- | ---- | ------------ | ------------ | ------- |
| 01  | The records | Done          | none  | no   | -            | 1/1          | -       |
| 02  | The parser  | Impl approved | 01    | yes  | 2/2          | 2/2          | 0       |
| 03  | The command | Impl written  | 01    | yes  | 2/2          | 1/0          | -       |
| 04  | The output  | Tests written | 03    | yes  | 1/0          | 0/0          | -       |

Reviews of the plan: 2 before approval, 0 at the finish.

- **#** is the piece's number, as in the name of its file.
- **Piece** is its name, as in the title of its file.
- **Status** is its [status](#status).
- **Needs** is the numbers of the pieces it depends on, as in `01, 02`, or `none`.
- **Code** is `yes` if the piece changes code and `no` if not; a piece with `no` is [written, reviewed and revised](#the-cycle-for-a-piece), with no stubs, tests or mutation gate.
- **Test reviews** is the reviews of the piece's tests finished so far, a stroke, and the revisions that followed them: `2/1` is a second review whose revision is still to be made.
- **Impl reviews** is the same for the reviews of its implementation.
  A piece with no code has `-` under "Test reviews", and its reviews and revisions are counted here.
- **Mutants** is `-` until the mutation gate has run, and then the number of mutants that survived its last run.
  It goes back to `-` when the piece's code or tests change after that run, until the gate has run again; a piece with no code keeps `-`.

The number of reviews is the number of subsections of that kind under the piece file's "Reviews": a subsection's title starts with `Tests` or with `Implementation`, and every subsection of a piece with no code counts as the second kind.
A review with no findings has no revision, and counts as revised: the session that writes it adds one to both numbers of the cell.
The session that finishes a review, a revision or the mutation gate changes the piece's cell, and a session that changes a piece's status changes it in the table and in the piece file.
The line under the table counts the sections of the plan's `review.md`, of each of its two kinds, and the session that writes such a review adds one.
A plan of one piece has no review at the finish, so its line keeps `0 at the finish`.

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

One subsection per review, titled `Tests review N: <model>, <date>` or `Implementation review N: <model>, <date>`, with its findings, as the workflow's "Findings" says.
The revision marks each finding fixed, or proposes to decline it, with its reason.

## Verification

The commands that show the piece is finished, with their results, and the mutation gate's result.
```

## The cycle for a piece

A piece of code is built test-first.
Each step but the user's approvals is a session of its own, so that no reviewer has read its author's reasoning.
The plan has already fixed what the piece builds: `design.md` its signatures, and the piece file its test specification.

1. **Stubs** (any tier): the piece's types and signatures from `design.md`, with bodies that only fail (`todo!()` in Rust, `raise NotImplementedError` in Python).
   The piece is now Stubs written.
2. **Tests** (lower tier): the tests, from the test specification.
   They compile, and each fails at a stub.
   The piece is now Tests written.
3. **Review of the tests** (lower tier).
4. **Revision of the tests** (lower tier).
5. **Review of the tests** (lower tier, or frontier if the user chooses), which also asks whether the test specification was right.
6. **Revision of the tests** (the tier of step 5).
7. **Approval of the tests** (the user): the user approves the tests, or asks for another round of review and revision.
   The piece is now Tests approved.
8. **Implementation** (lower tier), once the piece is Tests approved: the code, until the tests and the repository's checks pass.
   The piece is now Impl written.
9. **Review of the implementation** (lower tier).
10. **Revision of the implementation** (lower tier).
11. **Review of the implementation** (lower tier, or frontier if the user chooses), which also asks whether the specification was the right way to solve the problem.
12. **Revision of the implementation** (the tier of step 11).
13. **The mutation gate** (lower tier): run the repository's mutation tool on the piece's code.
    Each mutant that survives is a missing test, code that isn't needed, or a change with no effect, and the piece file says which.
    The session adds each missing test, written from the specification and never from the mutant, and removes the code that isn't needed; it changes no test that is already there.
    Where the specification does not say what the mutated code must do, that is a gap in the plan.
    A test added here that the code fails has found a fault, which the session fixes.
    It runs the tool again until every mutant left is a change with no effect.
    If the piece's code or tests change after the gate has run, the gate runs again before step 14.
14. **Approval of the implementation** (the user): the user approves the implementation, or asks for another round of review and revision.
    The piece is now Impl approved.
15. **The finish** (any tier): the piece's records are written and staged, and the commands of its "Verification" and the repository's checks are run on that tree, with their results in the piece file.
    The piece is Done when the user says so, and is then squashed, as [Branches and commits](#branches-and-commits) says.

The rules of the cycle:

- **The checks of a piece are those of the level of the branch it is squashed into** ([the conventions](conventions.md#checks)): a feature branch's for a plan of more than one piece, and `main`'s for a plan of one.
  Wherever this section says that the checks pass or are run, it means at that level.
- **Tests come from the specification, the docs and the rules**, or from a brute-force reference, never from the implementation.
- **The implementer changes no test and no stub's signature.**
  If one looks wrong, it stops and reports; a frontier session or the user decides whether the test or the specification changes, and the change is made and logged as [Editing a plan](#editing-a-plan) says.
  The one exception is a reversal made by a revision of the `review-loop` skill, as this section says below.
- **A gap in the plan stops the step that finds it.**
  The session reports it, and the plan is corrected, as [Plans](#plans) and [Editing a plan](#editing-a-plan) say, before the step goes on.
- **Every review is a full review**, written into the piece file's "Reviews", with its [findings](#findings).
  The first review of the tests and of the implementation also checks the plain things: every case of the test specification is there, nothing outside the piece's files changed, the checks pass, and an implementation commit touched no test.
- **Passing tests do not show that the code is right.**
  The implementer builds to the specification, and a review reads the code against it and looks for what no test reaches.
  A fault found this way gets a failing test first, written from the specification, and then its fix.
- **A revision fixes every finding, and declines none on its own.**
  Where it thinks a finding should be declined, it marks the finding `Decline proposed`, with its reason, leaves the work as it is for that finding, and goes on.
  The user settles each at the next approval, step 7 or step 14: the finding becomes `Declined`, or goes back to be fixed.
  No piece is approved while one of its findings is `Decline proposed`.
- **The user decides when the reviews are enough.**
  Two rounds of review and revision are the standard; the user may approve after one, as when the first review of a small piece finds nothing, or ask for a third.
  A session never decides that a round is the last.
- **A piece with no code** (docs, records, configuration) is written, reviewed and revised, and then approved and finished as steps 14 and 15 say.
  One round of review is its standard.

The `review-loop` skill runs the rounds of review and revision for the user, who alone invokes it, on a piece that is Tests written or Impl written.
It starts each review and each revision as a subagent that is given none of its context, which is a session of its own, until as many reviews in a row as the user set have each had no finding above the severity the user set, or the rounds reach the number the user set.
Where the rounds left the reviews room to settle and the last of them starts with the reviews not settled, its review also reads the reviews before it and says why they have not settled, and the user may have that round run on a more capable model.
It then stops, reports each round's findings and asks the user what is next: it sets no status, and it makes the commits of its steps only then, on one question at each report, which names each of them.

A revision that the skill starts may make a reversal without asking: a change that overturns a choice the plan's reasons record, or one that alters or removes a test already there when the implementation is under review.
It makes one only for a finding of severity 4 or 5, on grounds the plan's reasons did not weigh, with evidence it has reproduced (a failing input, two texts that contradict each other, a rule the choice breaks, or a measurement), and only where no earlier reversal touched the same choice or test.
Its line in the plan's decisions opens, after its date, with `Reversal:` and gives the finding, what was overturned with its old text, what replaced it, and the evidence.
A round that made a reversal is followed by another, whose review checks it, unless the rounds have run out; any other reversal is the user's to authorize.

## Finishing a plan

A plan of more than one piece ends with a review of the plan as a whole, before its feature branch is merged.
Each piece's reviews saw one piece; this one sees what the pieces add up to.

1. **Reviews of the plan,** each in a session of its own, once every piece is Done and squashed into the feature branch: as many as the user wants, by a model of any tier, the last by a frontier model.
   Each reads `README.md`, `design.md` and the feature branch's whole change against `main`, and writes its [findings](#findings) to the plan's `review.md`.
   The first of them, and the first after a piece that a review added, also runs the repository's checks at the level of `main` ([the conventions](conventions.md#checks)) on the feature branch's tip, with a clean work tree, and a check that fails is a finding.
2. **The user decides each finding:** to fix, or declined with its reason, marked in `review.md`.
3. **Each fix is a new numbered piece**, built with [the cycle for a piece](#the-cycle-for-a-piece).
4. **The user decides whether the review is repeated,** which the severity of its fixes informs; the last review is a frontier one, and the plan is finished once the user says its review is closed.
5. **The plan is marked finished:** its `README.md` gets its `Finished:` line, without being asked, and the feature branch is then merged.

The review asks:

- **Purpose:** does the plan as built do what its `README.md` says it is for, with nothing of `design.md` missing and nothing left unjoined between pieces?
- **Redundancy:** did the pieces add anything twice: helpers, types, tests or docs that repeat each other, or something the repository already had?
- **Simplification:** with the whole implementation in view, what could be simpler or better: an abstraction only one caller uses, a layer the later pieces made needless, a design the code shows was not the best?
- **Quality:** is the whole as readable, maintainable and efficient as the repository's goals ask?
- **Records:** do the docs, changelog, decisions and benchmarks, where there are any, agree with what was built, and does each significant algorithm have its page, with links that point at the code as it now is?
- **The table:** do the statuses, the counts of reviews and the mutation results of the `README.md` table agree with the piece files, and its line of the plan's reviews with `review.md`, which the review reads for this question?
- **Reversals:** was each reversal right, on the evidence its line gives?
  The review reads, for this question, each line of the plan's `decisions.md` that opens, after its date, with `Reversal:`.

## Findings

Every review, of a plan or of a piece, writes its findings in one form, so that the user can decide them most serious first.

- **Each finding comes with a fix:** at least one, and with more than one, which the reviewer would take and why.
- **Each finding has a severity** from the table below, rated by what happens if its fault stays, not by what its fix costs: a one-line fix can be critical, and a large one minor.
- **Findings are numbered in order of severity,** most serious first, so finding 1 is the most serious.
  Findings of equal severity keep the order in which their faults appear in the work.

| Severity | Name | Left unfixed, the fault |
|---|---|---|
| 5 | critical | gives wrong results, loses or corrupts data, or makes the work unusable, on inputs it will commonly meet; in a plan, it would build the wrong thing |
| 4 | major | gives wrong results or fails on inputs the work must handle but meets less often, such as an edge case the specification names; or leaves a behavior the work must have untested; or leaves a gap in a plan that stops a piece |
| 3 | moderate | breaks nothing now, but has a real cost: a specification two sessions would read differently, a test weaker than it claims, duplicated code that will drift apart, an error message that misleads, or an avoidable cost in time or memory, such as an O(n²) algorithm where an O(n log n) one is plain, or work repeated on each pass of a loop that could be done once before it |
| 2 | minor | costs a reader some time or clarity: a name, a confusing sentence, a missing example |
| 1 | nit | is a matter of taste, with no effect on correctness or on a reader |

A finding is rated by these rules:

- **A silent failure rates above a loud one:** a wrong result with no error is worse than a crash on the same input.
- **A finding of severity 4 or 5 names its scenario:** the input or situation, and what goes wrong.
  A reviewer who cannot name one rates the finding 3 at most.
- **A finding of performance is rated by its effect at the sizes the work must handle:** a cost that makes the work unusable there is a 4 or a 5, an avoidable cost with no harm seen at those sizes is a 3, and a gain too small to notice is a 2 or a 1.
  A repository whose goals put speed first weighs such a cost more.
- **Severity is not certainty:** a reviewer who is unsure whether a fault is real says so in the finding, and keeps its severity.

A finding opens with its number and its severity, by number and name, and the revision adds its mark on a line of its own:

```markdown
1. **Severity 5 (critical).** `parse` drops the last record of a file with no final newline, so a count of its records is one short, with no error.
   Fix: read the last line whether or not a newline ends it, with a golden file that has none.
   Fixed.
2. **Severity 3 (moderate).** `normalize` sums the whole list on each pass of its loop, which is O(n²) where one sum before the loop is O(n).
   Fix: compute the sum once, before the loop.
   Declined: the list holds at most ten items.
```

The marks are `Fixed.`, `Declined: <reason>` and `Decline proposed: <reason>`.
Only the user declines a finding.
In a review of a plan, the user decides each finding before the revision.
In a review of a piece, the revision marks `Decline proposed` what it would decline, and the user settles it when approving, as [the cycle](#the-cycle-for-a-piece) says.

Whether a review is repeated is the user's judgment, which the severities of its findings inform.

## Which test to write

- **Golden files** for behavior seen from outside: an input beside its expected output, a directory of them run by one test function, so that a new case is a new file.
  Malformed inputs are golden files too, each beside the errors it should give.
  An expected output is written or read line by line by hand, and never accepted from the implementation unread.
- **Property tests** for what holds on every input: it returns, its invariants hold, a round trip gives back what went in, it agrees with a brute-force reference.
  A property test is as good as its generators, so run the mutation tool against it alone to see what it reaches.
- **Unit tests** for what those two can't reach or pin down cheaply: a private helper with intricate logic, a limit that is hard to hit from outside.
  One test over a table of cases, not many tests that differ by a value.
- **The mutation tool decides what is redundant:** a unit test that catches no mutant the integration tests miss is a candidate to remove.

The `test-checklist` skill holds the checklist for all of this: a session that writes a test specification, writes tests or reviews either loads it before it starts.

## Branches and commits

- **A feature branch per plan**, off `main`, named for the plan.
  A plan of one piece has none: its piece branch is off `main` and is squashed into `main`.
- **A branch per piece**, off the feature branch's tip, with one piece open at a time unless two are independent.
  It is named `piece/<plan>-NN`, where `<plan>` is the name of the plan's directory without its timestamp and `NN` is the piece's number, as in `piece/some-plan-03`, and no other branch's name starts with `piece/`.
  The hooks of [the conventions](conventions.md#checks) check every commit but those of a piece branch.
  A piece branch made before the repository followed this rule keeps its name until the repository turns its hooks on, and is renamed then, with `git branch -m`, since the hooks would otherwise check each of its commits.
- **A commit per step** on the piece branch, for each step that changes the repository.
  These commits need not pass the tests.
  Their messages name the piece and the step, as [Commit messages](#commit-messages) says.
- **A finished piece is squashed into the feature branch** (`git merge --squash`, then one commit whose message describes the piece), once it is Done.
  That commit passes the checks at the level of its branch, which the finish ran on its tree, and holds the records the piece moved: its changelog entry, its decisions, and its benchmark entry where the repository keeps benchmarks.
  Its branch is then deleted (`git branch -D`), and the next piece starts from the feature branch's tip, never from an old piece branch.
- **A finished plan is merged into `main` with `git merge --no-ff`**, never squashed, so `git log --first-parent main` shows one line per plan and the commits under it are one per piece.
  A plan is merged once it has its `Finished:` line ([Plans](#plans)).
  The roadmap's task moves to the changelog in the plan's last piece; a piece the plan's review adds corrects that entry if it changes what was built.
- **If `main` moves while a feature branch is open**, merge `main` into it between pieces.
- **An agent asks before it commits, merges or deletes a branch**, each time; the `review-loop` skill asks once, at each of its reports, for the commits of its revisions, as [the cycle for a piece](#the-cycle-for-a-piece) says.

### Commit messages

Every commit's message follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) and the 50/72 rule: a subject of at most 50 characters, a blank line, and a body wrapped at 72 columns.

```text
<type>[(<scope>)][!]: <description>

[body]

[footers]
```

As in:

```text
fix(parser): read a last line with no newline

`parse` dropped the last record of a file that did not end in a
newline, so a count of its records was one short, with no error.
```

- **The subject** is a type, an optional scope in parentheses, an optional `!`, a colon, a space and a description.
  It is at most 50 characters in all, its type and scope included; what does not fit goes in the body.
  The description is in the imperative mood, as in `add` and not `added` or `adds`, starts with a lowercase letter unless its first word is a name, and ends with no full stop.
- **The type** is one from the table below, and a commit that fits more than one takes the first that fits, in the table's order.
- **The scope** is optional, and names the part of the repository the commit changes, such as a crate, a module or a page.
  A repository's `CLAUDE.md` may list its scopes.
- **The body** is optional: a subject that says everything needs none.
  It follows a blank line, is wrapped at 72 columns, and says what changed and why, not how.
  One sentence per line is the rule for Markdown, not for a commit's message; a line that cannot be broken, such as a URL, may be longer than 72.
- **The footers** follow the body after a blank line, each a git trailer, such as `Co-Authored-By:`.
- **A breaking change** has `!` before the colon of its subject, and a footer `BREAKING CHANGE: <what breaks>`.

| Type | The commit |
|---|---|
| `revert` | undoes an earlier commit, which its body names by hash |
| `feat` | adds or changes a behavior that a user of the code can see |
| `fix` | corrects a fault in a behavior |
| `perf` | makes the code faster or smaller, with the same behavior |
| `refactor` | restructures the code, with the same behavior |
| `test` | adds or changes tests only |
| `docs` | changes only docs, comments, records or the shared pages |
| `build` | changes the build, the dependencies or a tool's version |
| `ci` | changes the CI's settings |
| `style` | changes formatting only |
| `chore` | is none of the above, such as a change to `.gitignore` |

The commits of a plan:

- **A step's commit** has the piece as its scope, and its description names the step.
  The steps that write or revise tests have the type `test`, the finish has `docs`, and the others have the piece's type, which is the type of its squash commit.
  For a piece whose type is `feat`: `feat(piece-3): write stubs`, `test(piece-3): write tests`, `test(piece-3): revise tests after review 2`, `feat(piece-3): write impl`, `feat(piece-3): revise impl after review 1`, `test(piece-3): add gate tests`, `docs(piece-3): finish`.
  A piece with no code has `write` and `revise after review 1`, as in `docs(piece-1): write`.
- **A piece's squash commit** says what the piece adds, with the type that fits the piece as a whole, and never names the piece by its number: `feat(parser): report each malformed record`, not `feat: piece 3`.
- **The merge of a plan** has a message in the same form, given with `git merge --no-ff -m`, which says what the plan adds.
- **A merge of `main` into a feature branch** keeps the message git gives it.
- **A commit made before the repository followed this rule** keeps its message: history is not rewritten.
