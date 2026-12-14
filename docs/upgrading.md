# Upgrading a project

Status: **built**.

What a project that uses `perfhistory` changes when it moves to a newer version.
[The changelog](project/changelog.md) says what each version built; this page says what a project set up before that version does about it.

## Moving to a newer version

1. **Install the version,** by the line of [Installing it](../README.md#installing-it) that the project was installed with, the one with the extra where it draws charts or an explorer, with the version's tag.
   The line replaces the version installed; `uv tool upgrade` does not, since an install names its tag.
   `perfhistory --version` then prints the version.
2. **Find the version the project was set up for,** wherever the project names a version of `perfhistory`:
   - a tag, as `@v0.4.0`, in a line that installs or runs it, as its CI's `page --check` line, or in its conventions;
   - the version with no `v`, beside the name, as "`perfhistory` 0.4.0";
   - a commit in such a line, as `perfhistory@edb4c61…`, whose version is the tag that `git ls-remote --tags https://github.com/reidswanson/perfhistory` lists it under, or, for a commit that is no tag's, the newest tag before it, which `git describe --tags --abbrev=0 <commit>` gives in a clone;
   - a link into the repository at a tag, as one to `blob/v0.4.0/docs/spec.md`.

   Where they name more than one version, it is the oldest.
   A dated record, as an entry of the project's changelog or of its decisions, or of the page's History, is read only where nothing else names a version, and the newest version of those is then taken: such a record keeps its text, and says what the project once took up.
   Where any version that the project names, a dated record's among them, is newer than the one installed, whatever the oldest is, the project is not moved back: install that version first.
   The version bounds the Mays of step 5 alone; where the project names none, the Mays of every section of [The items](#the-items) are read.
3. **Do each Must that applies,** of every version up to the version installed, the oldest version first, whatever step 2 found: each item says how to tell whether it applies, and a project whose tags were moved by hand may have left one undone.
4. **Run `perfhistory page --check`,** which writes nothing.
   An error of the settings is a Must that is not done yet.
   Where a Must changed a source or its program, then run the benchmarks once, with `perfhistory run <id>`, under an id that is no entry's, and `perfhistory compare --baseline <id>`, which records nothing: where the source gives what it gave, each key of the latest entry has a row, and no warning names a key that only one of the two has, but for a benchmark that the project added or removed since that entry.
   Where the check says that the page or an image is stale, run `perfhistory page`: a page is what one version of `perfhistory` draws.
   Read the diff of the page against the page before the upgrade, whatever drew it: a Must's `perfhistory rename` fills the page as `perfhistory page` does.
   An upgrade records nothing, so a number that the page shows differently is a format that changed, or a fault.
   `perfhistory page` removes no image, whether or not it ran, so one that the page no longer names is removed by hand: under `images`, the settings' or by default the directory `images` beside the page, and, where the settings name neither `images` nor `trends`, in the directory `trend` beside it too, where the default was before 0.2.0.
   The page names an image by its path from the page, as `trend/<name>` before 0.2.0, and that path is what is looked for: the images drawn under `images` that replace the old ones have the same names.
5. **Take or leave each May that applies,** of each version after the project's, up to the version installed, the oldest version first.
   A May whose test is a warning of `perfhistory report --baseline <id>` is tested by a run, as the one of step 4, or as the last of a measuring of the noise, which is then the first May done: with no run, it is not tested.
   Where a May that changes a benchmark or a source is taken after this upgrade's measuring of the noise, measure the noise again when it is done: the noise measured before it is of the benchmarks as they were.
   Where the measuring of the noise asks that an entry be recorded again, record one of the code as it now is, under an id that is no entry's, and replace none: an entry from before the upgrade keeps what it was measured from.
   A May that changes a benchmark or a source is a change of the project as any other, and records an entry where the project's rules ask for one, as where it adds a metric.
   Where this is the machine that the history's latest entry names, and `PERFHISTORY_MACHINE` names another, or names none and the history's name is not `unnamed`, an entry recorded here is recorded with `--machine` and the history's name, so that it is not drawn as another machine's.
   Where `PERFHISTORY_MACHINE` names none and the history's name is `unnamed`, the two agree whatever the machine, so whether this is the machine the history was measured on is judged, not read: where it is, nothing is renamed, and where it is not, the sentences below of another machine apply.
   Where this is another machine, it either replaces the history's, so that the project's entries are recorded on it from now on, or is a passing one, as a laptop or a contributor's: on a passing one, leave each May that changes a benchmark, a `[[run]]` or a source, or that measures the noise, to be taken on the history's machine, and record and measure nothing here.
   Where this machine replaces the history's, before the first May done that can record an entry, one taken after its report among them, record one of the code as it is first, under an id that is no entry's, so that no comparison holds the change of machine with a May's, and measure the noise again once it is recorded, as [Good measurements](../README.md#good-measurements) says, before a May's comparison.
   That entry, and each entry recorded here after it, is recorded under a name of this machine, by `--machine` or `PERFHISTORY_MACHINE`.
   That measuring is the May of the noise measured by `perfhistory noise`, taken whether or not the project would take it, and is written under the page's "Machine" as that item's `Do:` says.
   Where a text of the project, a rule of its conventions or a sentence of its docs or its settings' comments, says how a thing is done or what it does that a May taken changes, as a noise worked out by hand or a band that warns on both sides, change it with it.
6. **Change each version that step 2 found** to the version installed: a tag to its tag, the version with no `v` to the version, a commit to the commit of that tag, which `git ls-remote https://github.com/reidswanson/perfhistory 'refs/tags/<tag>^{}'` gives, and a link to that tag.
   A dated record, as an entry of the project's changelog or of its decisions, or of the page's History, keeps its text.
   A line that installs or runs `perfhistory` from its repository with no tag, as `uvx --from git+https://github.com/reidswanson/perfhistory perfhistory page --check`, names no version for step 2 to find, and runs `main`: give it the version's tag.

The skill `add-benchmarks` does these with the user, when asked to upgrade a project ([the specification](spec.md#the-skill)).

## The items

Each version has a section, newest first.
An item is of one of two kinds:

- **Must:** until it is done, the project is refused with an error, or its results are read wrongly.
- **May:** something the version added that a project set up before it lacks, which the project takes or leaves.

Each item says where it **applies**, by a test of the project's files, by what the command prints or, for a May, by a question for its user, and what to **do**.
A version with no item asks nothing of a project.

### 0.5.1

- **Must: the runs of `perfhistory noise` are `noise_1` and after.**
  Applies: where a file of the project, as a script or a page of its docs, names `noise-1`, `noise-2` or a later one as a run that `perfhistory noise` makes, as a `perfhistory report --baseline noise-3`.
  Do: write the id with `_`, as `noise_3`.
  What criterion saved under the old ids is of no run that is made now, so such a line would read the last measuring before this version, with no error; those files are removed by hand where they are not wanted.
- **May: the noise of every source.**
  Applies: where the page's "Machine" says that the noise was measured from runs made by `perfhistory run`, by `perfhistory noise` with their ids; a question for the user: whether that was because a `run` command refused the id `noise-1`, as gungraun's does with `--save-baseline={id}`.
  Do: measure the noise again with `perfhistory noise`, with no `ID`, as the item of 0.5.0 says, which now measures a source that holds its latest run alone too, and write under the page's "Machine" that it measured it.
- **May: the conventions say which ids gungraun takes.**
  Applies: where a `[[run]]` of `perfhistory.toml` gives `{id}` to gungraun's `--save-baseline`, and the project's conventions do not say that the id of `perfhistory run <id>` then holds only letters, digits and `_`.
  Do: add it to their rule of `perfhistory run <id>`: gungraun takes a baseline's name of those characters alone, and refuses any other, as the `-` and `.` of an id such as `v0.2.0` ([the specification](spec.md#the-history)).
- **May: the conventions name the version.**
  Applies: where no line of the project's conventions names the tag it is set up for and says how a newer version is taken up.
  Do: add a line that names the version and its tag, as "`perfhistory` 0.4.0, at the tag `v0.4.0`", and says that a newer version is taken up as this page says; where a line names the version or its tag, give it what it lacks of the two and of that clause.
  Step 2 above then finds it.

### 0.5.0

- **May: the noise measured by `perfhistory noise`.**
  Applies: where the settings state no `noise`, or the page's "Machine" does not say that `perfhistory noise` measured the one they state.
  Do: measure the noise as [Good measurements](../README.md#good-measurements) says, paste the lines it prints into the settings, in the place of every `noise` stated, and say under the page's "Machine", which is added where the page has none, that `perfhistory noise` measured it.
  It reads no history and records nothing.

### 0.4.0

- **May: a noise for each table, and for a row.**
  Applies: where the settings state a `noise` at the top level.
  Do: the item of 0.5.0, which prints a `noise` for each table and takes the top level's away.
- **May: the side of a chart's band that warns.**
  Applies: where a `[[chart]]` has a `band` and no `warn`; a question for the user: whether its band is a value to stay under, a budget, a value to stay over, a floor, or a range to stay in.
  Do: give it `warn = "above"` for a budget, or `warn = "below"` for a floor ([the specification](spec.md#the-rules)), and no `warn` for a range, which then warns on either side, as before.
  `warn` changes nothing that is drawn.

### 0.3.1

- **May: the first `[[run]]` makes the directory of each run's files.**
  Applies: where a source's file, or a file that a `[[run]]` writes, is in a directory that the project's `.gitignore` ignores, and neither a `[[run]]` nor the project's build makes that directory.
  Do: add a first `[[run]]` that makes it, as `command = "mkdir -p target"`.
  `perfhistory run` then works in a new clone, where the directory was made by hand.

### 0.3.0

- **May: the rule of a run that was paused.**
  Applies: where the project's conventions do not say what is done with a run in which `perfhistory run` warns that a command was paused.
  Do: add the rule that such a run is run again, and is not compared or recorded ([the specification](spec.md#keeping-a-run-awake)).
- **May: `--allow-sleep`.**
  Applies: where a script of the project runs `perfhistory run` without it; a question for the user: whether its machine is one that is not to be asked to stay awake, or one on which `run` warns `the machine may sleep during the run` on every run.
  Do: give that `run` the option `--allow-sleep`.

### 0.2.0

- **Must: `trends` is named `images`.**
  Applies: where `perfhistory.toml` has the key `trends`, which is the error `trends is named images since 0.2.0`.
  Do: rename the key, with its path as it was.
  A project with neither key had its trend images in the directory `trend` beside the page, where the default is now `images`: step 4's `perfhistory page` draws them there and writes the page's links, and the directory `trend` is then removed; or the settings name it, as `images = "docs/trend"` for a page in `docs`, and nothing moves.
- **Must: no `*` in a key.**
  Applies: where a row's or a column's `key`, or a text of `over`, holds a `*`, which is the error `{where} must be a key with no "*"` or `{where} must be a list of texts with no "*"`.
  Do: write the key, or the text of `over`, with no `*` in the settings; where the harness still gives a key with one, give the source a `rename` that takes it out ([the specification](spec.md#the-rules)); and give the history's rows the new keys, each with `perfhistory rename OLD NEW`, every key that holds the text of `over` among them, so that each keeps its trend.
- **Must: `samples` is the number of a key's measurements.**
  Applies: where a program of the project's own, or a records file, gives a metric named `samples` that its code or its docs do not count as its key's measurements; one that is not a whole number above 0 is the error `{key}: samples must be a whole number above 0`.
  Do: give the metric another name, in the program that prints it and in each column of the settings that shows it; no command renames a metric, so a program writes the new name in the history's `metric` column, and changes nothing else of the file.
- **Must: a copy of a program of `examples/`.**
  Applies: where a program of the project that reads hyperfine's or pytest-benchmark's JSON, as a copy of `hyperfine_records.py` or `pytest_benchmark_records.py` is, under whatever name, prints no `samples`.
  Do: take the tag's copy, and keep in it what the project changed of its own.
  A copy from before this version gives each time the least and the greatest of its runs as its interval, which `compare` and collecting read as a confidence interval, and gives no `samples`, so each time is warned of.
  The values it gives are the same; the intervals are narrower for a key of five runs or more, as hyperfine's ten at least are, wider for one of two or three, and none for one of a single run, and each key gains `samples`.
  No entry is recorded for it: the entries recorded before keep the least and the greatest time as their intervals, and the next entry recorded has the new intervals and `samples`.
- **May: what a time comes with.**
  Applies: where `perfhistory report --baseline <id>`, after a run, warns of a time with no interval, no `samples`, or fewer than ten ([the specification](spec.md#what-a-time-comes-with)).
  Do: give the harness its warm-up and its ten samples, as [Good measurements](../README.md#good-measurements) says; a time that can only be taken once gets a source with `min_samples = 1`.
  A criterion source gives `samples` since this version, with no change to the project: no entry is recorded for it, and the next entry recorded has it.
- **May: charts, and the explorer.**
  Applies: where the settings have no `[[chart]]` or no `explorer`; a question for the user: whether the project wants the one it lacks.
  Do: install the extra `perfhistory[charts]`, and add a `[[chart]]` or the setting `explorer`, as [Charts and the explorer](../README.md#charts-and-the-explorer) says.
- **May: a `noise`.**
  Applies: where the settings state none.
  Do: the item of 0.5.0.

### 0.1.1

No item: a fault of the paths that was refused is refused still, and which of two faults is reported first may differ.
