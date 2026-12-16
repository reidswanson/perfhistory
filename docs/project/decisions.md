# Decisions

Status: **record**.

Choices where there were significant alternatives, newest first.
Each records what was decided and why, so it isn't reopened by accident.
Open work is in [roadmap.md](roadmap.md).

## 2026-12-16: a run only when the files ask for one, and a change its witness does not bear out

- **Decided:** a project names for a metric its `witness`, as `instructions` for `time_ns`, and `compare` marks a change past its noise whose witness stayed within its own `(instructions steady)` ([Comparing](../spec.md#comparing)).
  `perfhistory needed --since REF` says, by the settings' lists `unaffected` and `affected`, whether the files changed may move the benchmarks ([Whether a run is needed](../spec.md#whether-a-run-is-needed)).
  What records an entry stays the project's rule, which the skill writes, with one run at the end of each plan whatever `needed` says; a row marked steady is looked into at a change and at that run alike.
- **Why:** a noise is measured from runs of one build, and two builds of the same code differ by more: in one project five entries in a row recorded a change where nothing measured had changed, times by 6 to 59% and a count of cache misses by 6.8%, while no count of instructions moved by more than 0.25%.
  Each was run and recorded for nothing, and the charts filled with them.
  A file that neither list names counts, and a pattern of `affected` that matches no file makes a run needed, so that a list gone stale costs a run and is not a change passed over.
  Turned down: a witness that must be equal, since the counts moved a little at each of the five; a noise measured across builds, which would hide a real change of 5 to 10%; a run of the counts alone, whose numbers may be divided by an `elements` that only the timed run gives; finding the files by an analysis of the code, as by the build, by coverage or by a call graph, which counts each one that the benchmarks link, run in their setup or may reach, whether or not it affects what is measured, and needs support for each language; and recording an entry for each build, so that the next change is not charged with its shift, since the next build has a shift of its own.
- **Costs:** a change slower by less than the witness's noise in instructions, or slower with no more of them, is marked and not recorded, unless a change of what the benchmarks time or read, or of how they are run, explains it.
  A project states a noise for its witness by hand where the measuring gives none.
  A key with no count has no witness, and its changes are read as before.
  A list is the project's to keep: a file that comes to matter under a pattern of `unaffected` is passed over where no pattern of `affected` goes stale.

## 2026-12-13: an upgrade is made on the history's machine

- **Decided:** the skill's "Upgrading a project", and the upgrading page's steps, take an upgrade to be made on the machine that the history's latest entry names, and say nothing of one made on another ([Upgrading a project](../upgrading.md#moving-to-a-newer-version)).
  The skill reads that machine's name beside `PERFHISTORY_MACHINE` and asks nothing of the machine: an entry that the upgrade records is recorded under the history's name, with `--machine` where the variable does not give it, and a variable that names the machine otherwise is set to that name, or kept, with a rule of `--machine` in the project's conventions, as the user says.
- **Why:** a project's benchmarks cannot now be run on a machine other than its history's, so an upgrade on another machine does not happen, and text for it could be neither tried nor used.
  An entry recorded under another name is drawn as another machine's, so the history's name is given where the variable differs; the variable is kept where the user says so, since every project recorded from that shell reads it, and their histories may hold its name.
  Turned down: what 0.5.1 did, which asked whether this is the history's machine, and on another whether it replaces the history's or is a passing one, and on one that replaces it recorded its first entry and measured its noise inside the upgrade; it took three exceptions to "an upgrade records nothing" and a noise measured whether or not the user took its item, every review of it found a fault, and no project could follow it.
  Turned down too: leaving the Mays that need a run on another machine to the history's, which is less text for a case that still does not happen.
- **Costs:** a user who does upgrade on another machine is told only that the skill takes this to be the history's machine: where they do not stop it, an entry it records there is under the history's name where `--machine` gives it, with no warning from `record`, and the skill offers to set the variable to that name or to add a rule of it to the conventions.
  An upgrade on another machine is proposed in the roadmap, for when the benchmarks can be run on one.

## 2026-12-13: the runs of `noise` are `noise_1` and after

- **Decided:** `perfhistory noise`, with no `ID`, makes its runs under `noise_1` to `noise_{N}`, in the place of the `noise-1` and after of the decision of 2026-12-08, which stands in all else ([the specification](../spec.md#measuring-the-noise)).
- **Why:** gungraun takes a baseline's name of letters, digits and `_` alone, so a project whose gungraun `[[run]]` saves its baseline by `{id}` failed at that command in every run of a measuring, on every machine.
  The way for a failing command, runs by id, does not read gungraun's source, which holds its latest run alone, so such a project could measure no noise of its counts by any way the docs gave; a trial of the upgrade on a project found it.
  `_` is the one separator that criterion and gungraun both take.
  Turned down: an option that names the ids, which every gungraun project would have to know to give, for a fault of the default; and limiting every id that `record` takes to those characters, which would refuse histories that are valid today.
- **Costs:** a line of a project that names a run of `noise` by its old id reads the last measuring before 0.5.1, with no error: the upgrading page's 0.5.1 has a Must for it.
  What criterion saved under the old ids stays under `target/` until it is removed by hand.

## 2026-12-10: a project is upgraded by a page of items, which the skill follows

- **Decided:** [Upgrading a project](../upgrading.md) says what a project set up for an older version changes, version by version: each item a Must or a May, with a test of where it applies and what to do.
  The skill `add-benchmarks` has a second list of steps, for a project that has a `perfhistory.toml`, which does what the page says, with the user.
  The project's version is found by a tag, a version with no `v`, a commit or a link that the project names, as its CI's line does, and from now on by a line of its conventions that the skill writes.
  It bounds the Mays alone: every Must is tested on every upgrade, and where a project names no version, every item's own test decides.
  A dated record of the project keeps its text, and is read for the version only where nothing else names one.
  A release adds its section to the page.
- **Why:** a project set up for an older version had only the changelog to go by, which says what each version built and not what a project does about it, and the skill could only set a project up.
  The items are a page and not part of the skill, since a project is upgraded by hand too, and the skill already takes what the command does from the specification and not from its own text: a release then adds a section, and the skill's steps stay.
  They are not the changelog's entries, which are a record of what was built, in prose, and are not rewritten.
  Each item has a test of the project's files, or of what the command prints, and a May may ask its user, since no file of a project states its version: a project that names none is upgraded by the tests alone.
  A Must is tested whatever version is found, since a project whose tags were moved by hand names the newer one, and a Must left undone may give no error.
  A dated record is not read beside the other lines, since it is never changed, and the oldest version found would then be the oldest the project ever had, at every upgrade.
  The upgrade is a part of `add-benchmarks` and not a skill of its own, since each May is done by a step that the skill has for a new project, as its measuring of the noise, which a second skill would repeat.
- **Costs:** a release has one more page to keep, and an item left out of it is not found by any check.
  A project that names no tag and whose user does not know its version has every section read.
  The version in a project's conventions is a line that a hand can leave stale; a setting that the command checks is proposed in the roadmap.

## 2026-12-08: `noise` makes the runs, or reads runs already made, compares them with each other, and prints the noise

- **Decided:** `perfhistory noise` measures a project's noise, as [the specification](../spec.md#measuring-the-noise) says.
  With no `ID` it makes three runs, or `--runs N`, under the ids `noise-1` and after, kept awake as `run` keeps one, removes before each run what criterion saved before under its id, and collects each before the next starts; with two `ID`s or more it reads runs that `perfhistory run` made under them.
  It compares every two of the runs, and a difference is a whole percent: the least at which `compare` would mark the change `(within noise)`, whichever of the two were `A`.
  It prints a `noise` for each table, and for a row that stands out, for pasting into `perfhistory.toml`, and reads no history.
  A run that was paused is an error.
- **Why:** the decision of 2026-12-07, "A table and a row may state a noise, and a key's noise is its row's, or its table's, or the top level's", stands: this entry measures what that one states, which was worked out by hand, step by step, each easy to get a little wrong.
  The runs are compared with each other and not with the latest entry, so a noise is measured before a first entry, on a new machine and for a table just added, and a change of the code since the latest entry is not counted as noise.
  The command makes the runs because a gungraun source, or a records source that no `{id}` reaches, holds its latest run alone: read once, after the last run, it gives each run the same numbers, and the noise measured would be none.
  Collected between the runs, it is read while it holds each run's.
  Making them is also one command where there were three or four, through the function `run` uses, so the machine is kept awake and a pause found with no second copy of either.
  Three runs and not two, since a row stands out by chance about half as often from three.
  Runs already made can be named because benchmarks that run for hours are not run three times at one sitting; a source that holds its latest run alone is then not read, and is warned of.
  A paused run is an error, since a noise measured from it is too wide, with nothing to say so once the line is pasted.
  Before each run, what criterion's reader would read for its id is removed: criterion saves a run only for the benchmarks that run, so a benchmark that ran in an earlier measuring and not in this one, as one behind a feature now off, would be read as each run's from its old files, with no warning that it did not run; `perfhistory` alone names the ids `noise-1` and after.
  Every two runs are compared, since any two may be the two that `compare` reads later.
  The command has the values, so it asks `compare`'s own question rather than rounding what `compare` prints, and by the smaller of the two values, so that a noise is a property of the pair.
  A row that stands out is given its own noise, and the table's is taken from its other rows, which is the stricter for them; a warning leaves open looking into the benchmark instead.
  The lines are printed, since the standard library writes no TOML and the settings' comments and layout are the user's.
- **Costs:** the user still pastes the lines and removes the old ones.
  With `ID`s, a source that holds its latest run alone is not measured, and on a machine where a `run` command fails, the runs are made with `run` and named, and criterion's files of a named `ID` that its run did not save again are read as that run's, so each measuring names `ID`s of its own.
  What the harnesses print stands before the lines to paste, on standard output too.
  The runs replace what was saved under `noise-1` and the ids after it, and criterion's files of each of those ids are removed before its run, so `report --baseline noise-2` no longer reads a benchmark that did not run in the last measuring.
  Two runs back to back differ by less than two runs a week apart, which the noise then understates.
  The command trusts that the runs are of the same code.
  A whole percent is coarse for a count that differs by a hundredth of one.
- **Alternatives:** each run against the latest entry, or the latest entry beside the runs, which both depend on that entry being this machine's and this code's; `run` given a `--runs`, which leaves the measuring a second command and the collecting between the runs to nobody; with `ID`s, reading a source that holds its latest run alone and passing over its values one by one, which needs the readers to say which record is of which run, or an error, which refuses the form to a project whose times are measured rightly; collecting after a failed command, which measures from a run that may be half made; running a paused run again by itself, which may never end on a machine that keeps sleeping; leaving criterion's files of a run's id from before, with the advice to remove them first, which leaves a benchmark that did not run silent where the advice is not taken; a warning for each key of a table that no run has a result of, in the place of `not measured`, which buries the other warnings, where the printed line is what is pasted and acted on; the page's sentence alone for a key that no run has a result of in a table that is measured, which leaves nothing in the output to tell a row that did not run from one that did not stand out; writing `perfhistory.toml`, which the standard library cannot do without losing the user's comments and layout; comparing each run with the first alone, which leaves out pairs that `compare` may read later; a noise with decimals, which says more than two or three runs know; the table's noise from all its rows, with the split in the warning alone, which marks more changes of its other rows `(within noise)` where a row truly stands out; asking for four rows changed, or three runs, before a row stands out; one warning of a wide interval for a whole table, which lets one benchmark raise the noise of every row beside it; the warnings of collecting given for each run with its id, which changes a text that three other commands share.

## 2026-12-07: A table and a row may state a noise, and a key's noise is its row's, or its table's, or the top level's

- **Decided:** a `[[table]]` and a row may each have a `noise`, of the form the top level's has, as [the specification](../spec.md#the-rules) says.
  A key's noise for a metric is the number its row's `noise` gives the metric, or else its table's, or else the top level's: the three are merged metric by metric, so a row that states `time_ns` alone keeps its table's noise for every other metric.
  `compare` marks a change by its key's noise, and collecting warns of an interval wider than its key's.
  A key that no table stands for has the top level's alone, and nothing states "no noise" for a key under a table that has one.
- **Why:** the decision of 2026-12-02, "A project states its noise, and `compare` reads a change against it", stands; this entry takes up the alternative that one kept as proposed, a noise for each table or key, and ends the cost that one names, one noise for a metric.
  `zimo-scorer`'s table builds, of ten samples at a millisecond each, differ by about 6% between two runs of the same code, and its per-hand times by about 2%: one noise that covers the builds marks a real change of 4% in a per-hand time `(within noise)`.
  A project's benchmarks of one kind are a table already, and the kinds are what differ in noise: a build of ten samples, a per-hand time, a count.
  Every key has exactly one row and one table, so a key's noise is found with no matching and no order of rules.
  A row is given a noise because one metric of it stands out: were a row's `noise` to replace its table's whole, the row would lose every other metric's noise unremarked.
  Nothing asks for a way to state no noise, and a benchmark that is not steady is mended and not excused; a row steadier than its table states its own measured noise, which may be below its table's.
- **Costs:** three places where a noise may be, and a rule of precedence to read a key's from them.
  One number serves both `compare`'s mark and the warning of a wide interval, so neither is turned off for a key alone, and a row's noise below what its intervals reach is warned of at each run.
  The noise is still a percent, which is large for a count of a few dozen events, and a key of an older entry that no table stands for any more is read against the top level's.
- **Alternatives:** a pattern of keys, as `noise = [{ keys = "build/.*", time_ns = 6 }]`, which needs a rule for two patterns that fit one key and a second place where keys are named; a noise by table alone, which leaves one unsteady benchmark to set its table's; a row's `noise` that replaces its table's whole; a way to state no noise for a key, which nothing asks for yet.

## 2026-12-07: A chart's `warn` says on which side of its band `record` warns

- **Decided:** a chart with a `band` may have a `warn`, which is `outside`, `above`, `below` or `none`, and `outside` when it is not given, as [the specification](../spec.md#the-command) says.
  `record` warns of a point below its band or above it with `outside`, above it alone with `above`, below it alone with `below`, and of none with `none`.
  The warning says `above` or `below` where that side is asked for, and `outside` keeps its text.
  `warn` changes nothing that is drawn and is no part of the chart's model, so no image becomes stale.
- **Why:** the decision of 2026-12-02, "A band is a label's, and `record` warns of a point outside it", stands for a chart with no `warn`; this entry gives the warning a side, where that one has none.
  Where a band is a budget, a time under it is good news: `zimo-scorer`'s `waits/random`, at 47 ns against an estimate of 100 to 500 ns, would be warned of at every entry, and a warning that is always there teaches its reader to pass over the one that matters.
  A chart's bands are of one meaning, budgets or ranges expected, so the side is the chart's.
  `above` and `below` say what the project asked to be told, and a project that gives no `warn` sees no change.
  A setting that made every image stale would send each project through `perfhistory page` for nothing.
- **Costs:** one key more of a chart, allowed only beside a `band`; two texts more of one warning, for whoever reads `record`'s output by program; and one side for all of a chart's bands, so a chart of a budget and of an expected range is two charts.
- **Alternatives:** a `warn` for each label, which the TOML table of `band` has no room for without a new form; a band open on one side, as `[null, 500]`, which changes what is drawn where the fault is in what is warned; naming the side under `outside` too, which changes a text that projects' notes may quote, for no setting they made; `warn` as a part of the model.

## 2026-12-06: `run` asks the system not to sleep, by one helper for the whole run

- **Decided:** unless `--allow-sleep` is given, `run` starts one program, the helper, before its first command and ends it after its last, as [the specification](../spec.md#keeping-a-run-awake) says: `powershell.exe` under WSL, `systemd-inhibit` on other Linux and `caffeinate` on macOS, by the system's table there.
  The helper writes the line `held` once it holds its request, and `run` waits for the line before its first command; where there is no helper, or it can't be started or does not hold, `run` warns and runs the commands anyway.
- **Why:** under WSL a host's sleep paused a run for 48 minutes, and the benchmark it fell in had a wider interval and no other sign; every project that runs its benchmarks with `run` gets the request with no setting.
  One program for the whole run, held by a pipe, is the same on each system, leaves each command exactly as it was, with its process, its status and its terminal, and is released even when `run` is killed.
  It narrows the decision of 2026-12-02, "`perfhistory` does not look at the machine", which stands: no command reads the machine's load, its power or its CPU's frequency, and what is asked here is asked the same way on every run and tested with a program of the tests' own.
- **Costs:** a process beside the benchmarks, idle while they run; a start of about half a second under WSL, before the first command; a warning on every run on a system with no helper, until `--allow-sleep` is given; nothing on native Windows; and three programs' arguments that no test of CI runs for real.
- **Alternatives:** each command wrapped, as `caffeinate -i {command}`, which changes the process that the terminal and the status belong to, has no form under WSL, and lets the machine sleep between two commands; D-Bus or `ctypes` from Python, which is a way for each system with no program to put in its place in a test; a dependency such as `wakepy`, which the rule of no dependency at run time turns down; a setting of `perfhistory.toml`, turned down since whether a machine can be kept awake is the machine's and the file is the project's; no line from the helper, which would leave a request that was refused, as a policy of `logind`'s may refuse `systemd-inhibit`'s, unseen.

## 2026-12-06: A paused command is found by two clocks, and warned of

- **Decided:** `run` reads the wall clock and the monotonic clock before and after each command, and warns of each command whose wall clock moved 5 seconds or more further than its monotonic one, once the last command has run or one has failed, as [the specification](../spec.md#keeping-a-run-awake) says; the warning stops nothing.
- **Why:** a helper does not stop a closed lid or a sleep asked for by hand, and a pause is otherwise seen only as a wider interval.
  The two clocks need nothing of the system, are read the same way on Linux, macOS and WSL, and cost nothing.
- **Costs:** a clock that was set, by hand or by a time service's step, is warned of as a pause, so the warning names both; a pause under 5 seconds is not found; none is found on native Windows; and `record` does not know that the run it records was paused.
- **Alternatives:** `CLOCK_BOOTTIME` against `CLOCK_MONOTONIC`, which no setting of the clock disturbs, turned down since it is Linux's alone and does not move when Windows pauses a WSL machine; an error, which would throw away the commands that were not paused, and whose cause may be a clock that was set; a warning after each command, lost above the next harness's output; a mark left for `record`, which is a file of state that `run` has none of today, and which the roadmap keeps as proposed.

## 2026-12-05: A chart that can't be drawn stops `record`

- **Decided:** a chart whose model has an error, a relative chart whose first point is not above 0 or a log chart with a value not above 0, stops `record` before anything is written, as it stops `page`, as [the specification](../spec.md#the-model) says.
- **Why:** the page is filled from the history, and an entry recorded beside a chart that can't be drawn would leave a history from which no command can fill the page until the settings change.
  The error names the chart, the series' label and the point's x text, which along the entries is the entry, and nothing is lost: the run is still where the harness saved it.
- **Costs:** a chart's settings can decide what is recorded, which the band's decision turned down for a band: a count that reaches 0 under a log chart, or an old 0 that `last` makes the first point of a relative chart, stops `record` until the chart is changed in `perfhistory.toml`.
- **Alternatives:** a warning and an empty region, as a chart with no point has, which the roadmap keeps as proposed.

## 2026-12-03: A key holds no `*`

- **Decided:** a row's `key`, a column's `key` and a text of `over` hold no `*`, as [the specification](../spec.md#the-rules) says.
- **Why:** a chart's label shows a key's `over` text as `*`, so a `*` of the key's own would make one label stand for two keys.
- **Costs:** it breaks a project of 0.1 whose key holds one, which renames it.
- **Alternatives:** allowing it, with the key a label stands for found from its parts, turned down since no harness's key has a `*`.

## 2026-12-02: The projects adapt to the charts

- **Decided:** `perfhistory` draws one kind of chart, and a project that drew another changes what it records or how it shows it.
- **Why:** the charts were left out of 0.1.0 because `zimo-scorer`'s and `subexpectations`' differ most; taking each as it was needed a layout, colors and titles of its own, two scales and a program of the project's own for charts not drawn from the history.
  What they show is two things, metrics over the entries and metrics along a parameter, and one shape shows both.
- **Costs:** `zimo-scorer`'s title that says whether a time is within its estimate becomes a warning of `record`; `subexpectations` records its pair ratios in the history, some hundred rows an entry, in one table of both modes, and its panels are one above the other where they were side by side.
- **Alternatives:** a setting for each touch of each chart; a program of the project's own that draws an image, which a block can already link to.

## 2026-12-02: A grammar of benchmarks: a chart maps a table's dimensions to four channels

- **Decided:** the numbers of a table differ in five dimensions, its rows, its columns, its `over` texts, the entries and the metrics, and a chart shows them in four channels, its x-axis, its panels, its lines' colors and its lines' dashes.
  A chart says which dimension is its x-axis (`x`) and which its panels (`panels`), the metrics among those it may name; the dashes are the metrics, when `metric` lists more than one and they are not the panels; and every dimension left is the colors.
  A feature asked of the charts is one of four things, or it is not `perfhistory`'s: a dimension, a channel, a filter of a dimension, as `keys` and `last` are, or a number made from the numbers, as `relative` is.
- **Why:** a chart with one channel beside the x-axis, the color, can't draw two of the projects' charts as they are, since each needs one of the other two: `zimo-scorer`'s headline its panels, and `subexpectations`' pair bounds its panels and its dashes, where two bounds of one list are read against each other.
  The two settings say what a chart shows, and none says how it looks, so the look stays `perfhistory`'s.
  Saying it as a grammar tells a later task where it belongs: bars are a second mark, a machine's entries a filter, a computed column a number made from numbers.
- **Costs:** a model of panels of series, where one channel beside the x-axis would need only a list of series; the rule of six lines; and a table shaped for its chart where a project wants panels of what its tables keep apart, since a dimension is what one table declares.
  The dimensions are a table's three and no more: a key is a text with one hole, and not a list of named parameters, so a fourth way in which keys differ is no dimension.
- **Alternatives:** one chart for each panel and each metric, which the user turned down for what it lost; panels given as lists of labels, which repeats the table; keys of named parameters, `query/{threshold}/{size}`, a grammar in full and a far larger change to the records, the settings and every project's history.

## 2026-12-02: A chart is a table's metrics

- **Decided:** a chart names a table and one metric to three, and is drawn along the entries or along the table's `over` texts; `keys` keeps some of the table's labels, on either axis.
- **Why:** a table already says which keys belong together, what its parameter is and how its keys differ, so a chart needs no list of series of its own, and the explorer is every table's views with no setting at all.
  `keys` is allowed along `over` too because a key is in one table only, so a project could not make a second table of the lines it wants, and would have to shape its shown tables to its charts.
- **Costs:** a key is in one table, so a chart can't mix the keys of two; the metrics of one chart are three at most, and of one kind where they share its y-axis, a dash for each.
  With `panels = "metrics"` each has a panel, a y-axis and a unit of its own, so that a time is drawn above its counts on one x-axis; such a chart has no `band` and no `unit`, which are of one metric.
- **Alternatives:** a chart that lists its own keys and labels, which repeats the tables; charts of the explorer's views alone, with no image in the page; metrics as dashes alone, which left a time and its counts to two charts whose x-axes do not line up.

## 2026-12-02: Panels share a y-axis, unless the chart says not

- **Decided:** a chart's panels are one above the other on one x-axis, and have one y-axis, range and unit, unless the chart gives `share_y = false`; each panel then has its own.
- **Why:** both are wanted: `subexpectations` reads its two modes against each other, and `zimo-scorer`'s three operations differ a hundredfold, so that one axis would flatten two of them.
  It is a setting because no rule could choose: the numbers can't, since a chart whose axes changed as its history grew would say two things in two weeks, and nothing else in the settings knows whether the panels are to be compared.
  The default is the shared axis, which can't mislead: two panels with axes of their own look alike whatever their sizes.
- **Costs:** one setting more, and a unit for each panel without it.
  Panels of the metrics always have their own, and take no `share_y`: metrics that are to share an axis are dashes.
- **Alternatives:** always shared, with a log y-axis or `relative` for panels of different sizes; always their own; panels side by side, or wrapped into rows, which a setting of the look would have to choose.

## 2026-12-02: A line is labeled by its key

- **Decided:** a series' label is its key, and along `over` the key as written with `*` for its `{}`.
  With `panels`, a panel's title and a line's label are the parts of that key that are theirs, as they are written in the table, with `*` for the other's.
- **Why:** a key is unique and is what `compare` and the history show; a table's labels are Markdown, may be empty, may hold what is no name, as an estimate, and a pivot table's rows may have none, so two lines could share a label.
  A panel's lines differ in less than their keys, and the whole key under each would say the panel's part once for every line.
- **Costs:** a project whose keys read badly renames them, with `perfhistory rename`; a long key makes a wide legend, and the image grows to hold it; a line's label in a panel is a part, as `small` or `query/*/small`, and not a key that can be searched for.
- **Alternatives:** the row's label texts joined, with rules for backticks, empty texts and pivot tables; a `labels` setting of the chart.

## 2026-12-02: An x-axis is of evenly spaced texts, unless its chart gives a scale

- **Decided:** the entries and the `over` texts are categories, evenly spaced in their order; a chart along `over` whose table's texts are all numbers may give `x_scale`, `linear` or `log`, and its points then stand at their numbers.
  Such an x-axis is one of numbers, with matplotlib's own ticks; along `over` the axis is named by the table's `over_head`.
  The y-axis has the setting of the same form, `y_scale`, which is `linear` unless it is `log`.
- **Why:** entries are not evenly spaced in time, and `over` texts such as 10, 100 and 1,000 look as on a log axis with no setting at all.
  But a chart of a metric against a size is how a project shows how its code scales, and its shape is the point: times for 100, 200, 500, 1,000 and 5,000 items, evenly spaced, draw a linear algorithm as a curve.
- **Costs:** one setting more, with its rules for texts that are numbers; without it, `over` texts of 1, 2 and 10 are evenly spaced; with it, a tick need not stand at an `over` text, since a tick at each would write 100 and 200 over each other beside 5,000.
- **Alternatives:** evenly spaced texts alone, turned down for the shape above; reading `over` texts as numbers wherever every one is, with no setting, which would space texts such as years or versions by their size unasked; the names `scale` and `log = true`, of which neither said its axis.

## 2026-12-02: A chart may show its last entries, and labels at most 24 of them

- **Decided:** a chart along the entries draws every entry, or with `last` the last that many; whatever their number, at most 24 x texts are labeled, every k-th counting back from the latest.
- **Why:** a history grows for as long as its project lives, and a hundred ids on one axis are a black bar; github-action-benchmark has the same limit for the same reason.
  The rule of the labels needs no setting and keeps every point; `last` is for a history so long that what changed lately is flat against it.
- **Costs:** an entry whose id is not labeled is found in the explorer, or in the page's table of entries.
- **Alternatives:** no limit; `last` alone, which leaves every chart without it to grow unreadable.

## 2026-12-02: A chart may be relative to its first point

- **Decided:** a chart along the entries with `relative = true` divides each line by its first point.
- **Why:** lines of very different sizes, 40 ns beside 2,000 ns, leave the small one flat at the bottom, and a log y-axis shows sizes and not change; the explorer could already do this and an image could not.
- **Costs:** the chart shows no unit and no band, which are refused beside it; a line whose first point is not above 0 is an error.
- **Alternatives:** the explorer's checkbox alone; a reference entry named in the settings, which every project would have to keep up.

## 2026-12-02: A band is a label's, and `record` warns of a point outside it

- **Decided:** a chart's `band` is one pair for every label, or a pair for each label it names; a band is drawn in the panels of its series, and `record` warns when the entry it records has a point outside one.
  A band of two equal numbers is a reference line: it is drawn, and nothing is warned of against it.
- **Why:** a band says what is expected of a benchmark, and two benchmarks seldom expect the same: `zimo-scorer` estimates 20 to 100 ns for one operation and 100 to 500 ns for another, which one band for a chart could show only as two charts.
  `zimo-scorer`'s chart also said in its title whether the latest time was within its estimate; the bands' numbers are in the settings, so the check costs no setting.
  A line is what a chart of ratios is read against, as `subexpectations`' bounds against 1, and almost no point is on it: warned of as a band, it would give that project some 250 warnings at every `record`.
- **Costs:** two forms of one key, and two meanings of a pair, by whether its numbers differ; a warning and not an error, so nothing stops a run; a gate that fails is the roadmap's proposed task of `compare`.
  Every band is drawn in the one green, so two different bands in one panel don't say whose each is: a chart with a panel for each such label does.
- **Alternatives:** one band for a chart; a band on a table's row, which stands for several keys and names no metric; a setting of its own for a reference line, which is one key more for what a pair of equal numbers already draws; no check, with the band a drawing alone; an error, which would make a chart's look decide what can be recorded.

## 2026-12-02: Every image is in one directory, `images`

- **Decided:** the trend images and the chart images are both written to the directory `images`, which was `trends`; its default is `images` beside the page.
- **Why:** a trend image's name always has a `.` before its `.svg` and a chart image's never has, so the two can't share a name, and the rule of the paths already covers "a file of the directory whose name ends with `.svg`"; a directory of the charts' own would be a second place with its own rules, errors and tests, and a project whose images are in `.` could have no chart.
- **Costs:** a breaking change: a project renames its `trends` key to `images`, and one that relied on the default moves its directory `trend` to `images` or names it; the old key is an error that names the new one.
- **Alternatives:** a second directory `charts`; keeping the name `trends` for a directory that holds charts too.

## 2026-12-02: matplotlib draws the charts, behind an extra

- **Decided:** matplotlib draws a chart's image and plotly the explorer, both installed by the extra `perfhistory[charts]`; without it, everything of 0.1.0 works, and `page --check` checks the charts too.
- **Why:** axes, ticks, legends and log scales are matplotlib's work, and a project with tables alone installs nothing.
- **Costs:** matplotlib's SVG differs between its versions, so an image is checked by a hash of what it was drawn from, and an image edited by hand is not found; no test compares an image.
- **Alternatives:** SVG written by hand, as the trends are, with the same bytes on every run, a byte-for-byte check and no dependency, at the cost of axes, ticks and text layout of `perfhistory`'s own; the user chose matplotlib with that in view.

## 2026-12-02: The explorer is a command, and is not committed

- **Decided:** `perfhistory explorer` writes the explorer; `record` and `page` do not, and no command checks it.
- **Why:** it holds plotly's script, of several megabytes, and is every number of the history again.
- **Costs:** it is as old as its last run.
- **Alternatives:** writing it with every `record`, which asks plotly of every project that has `explorer` set; a page that loads a pinned plotly.js from its CDN, with an integrity hash, which needs no package and is small enough to commit, but can't be read without the network and trusts a third server, where the extra already exists for matplotlib.

## 2026-12-02: A time is expected to come with an interval and its samples

- **Decided:** a time, a metric whose name ends with `_ns`, is expected to come with an interval and with its key's `samples`, ten at least; collecting warns of each that does not, and stops nothing.
  A source's `min_samples` changes the ten, and a source with `min_samples = 1` is asked for nothing.
- **Why:** `perfhistory` measures nothing, so the one thing it can know of a measurement is what came with it; a time with no interval says nothing of its noise, and one of a few samples little.
  A time is found by its name because a default format and a chart's unit already are, so no setting names the metrics to check, and counts and sizes, which are exact, are asked for nothing.
  The check is on unless a source turns it down, since a project that must ask for a warning does not get it; it is a source's because a source is one harness's run, and a project with criterion's times may also time one long run once.
  One warning names the first key and counts the others, so a records program with no interval gives a line and not one for each key.
- **Costs:** a project whose records program prints a time alone is warned at every `report`, `record` and `compare --baseline` until the program prints more or its source says `min_samples = 1`; a time whose name does not end with `_ns` is not checked; ten is one number for every harness.
- **Alternatives:** an error, which would stop a project from recording what it has; a setting that names the metrics to check; a setting of the whole file, which can't tell a harness's samples from one long run; a warning for each key.

## 2026-12-02: `samples` is a metric of its key, recorded as any other

- **Decided:** the number of samples is the metric `samples` of a key, as `elements` is: the criterion reader gives it from `sample.json`, a records program prints it, and the history records it; collecting divides nothing by it and it by nothing, and `compare` has no row of it.
- **Why:** a records text has a key, a metric and a value and no place for more, and `elements` already says something of a key in a metric; recorded, the history says how well each entry was measured and not only what was.
  `compare` passes it over because hyperfine and pytest-benchmark choose their number of runs by the clock, so it differs between two runs of the same code, and would be a row for every key.
- **Costs:** a row more for each timed key of each entry; the explorer has a view of it; one number for a key, so two sources that each time one key can't both give it.
  The sample project of the tests and of the specification's worked example has no `sample.json`, and its criterion source says `min_samples = 1`, so that every test of 0.1 compares what it compared.
- **Alternatives:** a metric for each time, as `time_ns_samples`; a sixth field of a record, which every reader of the format would have to learn; a count that collecting checks and drops, which keeps the history as it was and loses what it would say.

## 2026-12-02: A project states its noise, and `compare` reads a change against it

- **Decided:** the settings' `noise` gives a metric the percent by which it differs between two runs of the same code on the project's machine.
  `compare` marks a change of that size or less `(within noise)`, and collecting warns of an interval that is wider.
  The skill measures it with a second run of the code just recorded, and nothing warns of a project that states none.
- **Why:** a harness's interval is of one run, and two runs of the same code differ by more: criterion can give an interval of half a percent for a time that moves by three between runs.
  So `(intervals overlap)` is too weak a test of whether a change is real, and only the project's machine knows the right one.
  It is in percent, as `compare` prints a change, so the number read off one is the number written in the other.
- **Costs:** a number that a person measures and that goes stale when the machine changes; one noise for a metric, though a benchmark of nanoseconds is noisier than one of seconds; a project with none is told nothing, where a warning would have asked every project of 0.1 for one.
- **Alternatives:** a default, as five percent, which is wrong for most machines in one direction or the other; a noise estimated from the history, whose entries differ because the code did; a noise for each table or key, which the roadmap keeps as proposed; a command that runs the benchmarks twice and writes the setting, for what `run` and `compare --baseline` already show; a warning when a time has no noise.

## 2026-12-02: An interval is a 95% confidence interval, and the example programs give one

- **Decided:** the interval of a time is where its value is expected to be: `hyperfine_records.py` and `pytest_benchmark_records.py` print the mean with 1.96 standard errors to either side, where they printed the least and the greatest time, and the number of runs as `samples`.
- **Why:** criterion's interval is a 95% confidence interval, and one meaning for every source lets one width be read against the noise, and lets `(intervals overlap)` mean one thing; the least and the greatest of ten runs are far wider, and the greatest is whatever else the machine did.
- **Costs:** 1.96 is the normal distribution's, a little narrow for few samples, about an eighth at ten; a project that copied a program of 0.1 keeps its least and greatest until it copies again, and its column's head should then say `95% interval`.
- **Alternatives:** a setting of a source that says which kind its interval is, and a width check for one kind alone; Student's t from a table in each program, thirty numbers more in a file meant to be copied and read; a bootstrap, as criterion's, which needs a seed to print the same twice.

## 2026-12-02: `perfhistory` does not look at the machine

- **Decided:** no command reads the machine's load, its power or its CPU's frequency; the skill asks the user for a steady machine, and the page's "Machine" says how a run is kept steady.
- **Why:** each is read another way on each platform, and some nowhere: WSL has no governor to read.
  A check that can't be made on the maintainer's own machine would be tested on none, and one that warns on every run is not read; the noise, measured, says what such a check would guess at.
- **Costs:** a run on a busy machine is found only by its wide intervals, or by `compare`.
- **Alternatives:** the load average before `run`, on the platforms that have one, which the roadmap keeps as proposed.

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
