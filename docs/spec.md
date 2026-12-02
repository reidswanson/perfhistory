# The specification

Status: **built**.

`perfhistory` records a project's benchmark results over time and shows them in its docs: a history of entries, the tables of a page, and a trend image for each row.
A project keeps its own benchmarks, in whatever harness suits its language.
`perfhistory` reads what they produce, as the project's settings file, `perfhistory.toml`, tells it to; records it in the history under an id; and fills the page's tables from the history.
What the settings can't say, a program of the project's own says, in any language: a program that prints records feeds the history, and a program that reads records and prints Markdown fills a block of the page.

This page says what version 0.1.0 does, exactly.
The terms it uses:

- **A project:** a repository that uses `perfhistory`.
  Its **root** is the directory that holds its `perfhistory.toml`.
- **A line break:** a `\n` or a `\r`.
- **A key:** the name of one thing measured, as `query/t4/small`: any text with no tab and no line break.
- **A metric:** a named value of a key, as `time_ns`: a number, or a text, and for a number an optional interval, `low` and `high`.
- **A record:** one key, one metric and its value ([Records](#records)).
- **A result:** a key with all its metrics, under the table that lists it.
- **An entry:** the results recorded under one id, with a date, a machine and a line of text ([The history](#the-history)).
- **A baseline:** the name a harness saved a run under.
  An entry's id is its baseline's name.

## A project's files

Every path of the settings is relative to the root, with `/` between its parts.

| File | Where | What it holds | Read by | Written by |
|---|---|---|---|---|
| The settings | `perfhistory.toml` in the root | the run commands, the sources, the tables, the blocks, the artifacts and the paths below ([The settings](#the-settings)) | every command; `init` only when it is there and `--page` is not given | `init`, only when it is not there |
| A source's results | its `path`, or what its `command` prints | what a harness measured ([The readers](#the-readers)) | `report`, `record`, `compare --baseline` | the harness, which `run` runs |
| The history | `history`; by default `history.csv` beside the page | every entry, a row for each metric ([The history](#the-history)) | `report`, `record`, `page`, `compare`, `rename` | `record` and `rename` |
| The page | `page` | the project's Markdown, with regions that `perfhistory` fills ([The page](#the-page)) | `record`, `page`, `rename` | `record`, `page` and `rename`, only when filling changes it; `init`, from its template, only when it is not there |
| The trend images | under `trends`; by default the directory `trend` beside the page | an image for each key and metric that a `trend` column shows ([The trends](#the-trends)) | `page --check` | `record`, `page` and `rename` |
| An artifact | its `to` | a copy of its `from` ([The history](#the-history)) | whatever program of the project reads it, such as a block's | `record` |

`page --check` reads the page and the trend images, and writes nothing.
`report` reads the history for its trend cells only.

In a message, and in `PERFHISTORY_HISTORY` ([Blocks](#blocks)), the page, the history and a trend image are named by their paths relative to the root, with `/` between their parts: `page` and `history` as the settings give them, the history's default as `history.csv` joined to the page's directory, and a trend image as [The trends](#the-trends) names it.
In [Reading](#reading), `{path}` is the history's.

## Records

A **records text** is how a program hands results to `perfhistory`, and how `perfhistory` hands them to a program.
It is UTF-8, one record on a line, the fields separated by one tab:

```text
{key}	{metric}	{value}
{key}	{metric}	{value}	{low}	{high}
```

Reading a records text:

- It is split at `\n`; a `\r` at a line's end is dropped; a last line with no `\n` counts.
- An empty line, or a line whose first character is `#`, is passed over.
- Any other line must have three fields or five, with a key and a metric that are not empty.
- A field is a **number** when it matches `-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?` whole: an `int` when it has no `.` and no exponent, and otherwise what Python's `float` makes of it.
  A field that matches and has more than 640 digits, counting every `0` to `9` in it, is neither a number nor a text, and its line is unexpected: no program means to write one, as `0` written 1,000 times and then `1`.
  640 is the least limit that Python allows on the digits that `int` reads (`sys.set_int_max_str_digits`), so the rule holds whatever Python's setting, and every number that `perfhistory` writes has fewer ([Formats](#formats)).
  Any other field that matches and that Python's `float` makes infinite, as `1e999` or a 1 followed by 400 zeros, is too large to be a number, and is a text, with a `.` or an exponent or with neither: a hash such as `12e4567` is one.
- A metric keeps the field of `{value}` as its `text`, so that a column of text shows `1.10` and `007` as they were written ([Formats](#formats)).
- `{value}` is a number, or any other text that is not empty.
- `{low}` and `{high}` are both empty or both numbers, and are numbers only when `{value}` is one.
- The same key and metric twice is an error.

A line that breaks a rule is the error `{origin}:{line}: unexpected line {text}`, with the line's number from 1 and `{text}` the line as Python's `repr` writes it, without its `\n` and without the `\r` that was dropped; `{origin}` is the file's path as the settings give it, with its `{id}` replaced ([The readers](#the-readers)), or `the output of {command}`.
A key and metric given twice is `{origin}:{line}: {metric} of {key} is given twice`.

Writing a records text: every line has five fields and ends with `\n`; a value is written as its metric's `text` when it has one and otherwise as `history_value` writes it ([Formats](#formats)), a `low` or `high` as `history_value` writes it, and an absent one as the empty text.

## The settings

`perfhistory.toml` is TOML, read with `tomllib`.
Every path in it is relative to the root, with `/` between its parts.

```toml
page = "docs/dev/benchmarks/README.md"       # required
history = "docs/dev/benchmarks/history.csv"  # default: history.csv beside the page
trends = "docs/dev/benchmarks/trend"         # default: the directory trend beside the page

[[run]]                       # any number
command = "cargo bench --bench search -- --save-baseline {id}"

[[run]]                       # gungraun writes its summary only when asked
command = "cargo bench --bench counts -- --save-baseline={id} --save-summary=json"

[[source]]                    # one at least
reader = "criterion"          # "criterion", "gungraun" or "records"
path = "target/criterion"

[[source]]
reader = "gungraun"
path = "target/gungraun/search/counts"
key = "{function}/{id}/{group}"     # gungraun only; default "{function}/{id}"
rename = [["/on_", "/"]]            # any reader; default none
per_element = true                  # any reader; default true for criterion and gungraun, false for records

[[source]]
reader = "records"
command = "cargo run --release -q --example memory"   # records only: a command or a path, either with {id}

[[table]]                     # one at least
id = "search"
show = true                   # default true
over = ["small", "large"]     # default: none
over_head = "List"            # required with over in a shown table, and only then
labels = ["Search"]           # default: none
columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
]

[[block]]                     # any number
id = "speedup"
command = "python3 scripts/speedup_table.py"

[[artifact]]                  # any number
from = "target/benchmarks/bounds.tsv"
to = "docs/dev/benchmarks/bounds.tsv"
```

A **pivot** table is one whose columns each name the key they show, so that a row holds several keys side by side: here a row for each count of creases, and a column for each step.

```toml
[[table]]
id = "pipeline"
over = ["5", "10", "20"]
over_head = "Creases"
columns = [
  { head = "`node`", key = "node/{}", metric = "time_ns" },
  { head = "`solve`", key = "solve/{}", metric = "time_ns", format = "duration", unit = "ms" },
]
```

### The rules

Each is checked when the file is loaded.

- A TOML key of the example whose comment gives no default is required: `page`, a run's `command`, a source's `reader`, a table's `id`, a column's `head` and `metric`, a row's `key`, a block's `id` and `command`, and an artifact's `from` and `to`; and a row's `label` when its table has `labels`.
  Those that the rules below require of some parts only are said there.
- An `id` matches `[a-z0-9_]+`, and no two of the tables and blocks share one.
  None is `entry` or `entries`, which are regions of `perfhistory`'s own ([The page](#the-page)).
- A `command` is split into arguments as a POSIX shell would, with `shlex.split`, and run with no shell; it is not empty.
  `{id}` stands for an entry's id in a `run` command ([The command](#the-command)), and for the baseline in a records source's `path` and `command` ([The readers](#the-readers)); a block's command is run as it is written.
  So the file is trusted as the project's build file is: whoever runs `perfhistory` in a project runs what its `perfhistory.toml` names.
- A criterion or gungraun source has a `path` and no `command`; a records source has exactly one of the two.
- A source's `key` is given only for gungraun, and is a template whose fields are `{function}`, `{id}`, `{group}` and `{module}`, each such a name between `{` and `}`: it holds no other `{` or `}`, so that `{name}`, `{function:>3}` and `{{` are none.
- A table is a **pivot** table when a column of it has a `key`, and then every column of it has one; any other table is a **plain** one.
  A hidden table, which has no columns, is plain.
- A plain table has one row at least; a pivot table may have none, and is then shown as one row for each text of `over`, or as one row.
  A pivot table with no rows has no `labels`, since no row of it has a `label` to put under them.
- An `over`, when given, has one text at least.
- A row's `key`, a column's `metric` and `key`, a source's `path`, an artifact's `from` and `to`, and `page`, `history` and `trends` are each not empty, and neither is any text of `over`.
  A row's `key` and a column's `key` hold no tab and no line break, which no key has.
- In a pivot table, a column's `key` holds `{}` exactly once when the table has `over`, and none otherwise; and `{row}` exactly once when the table has `rows`, and none otherwise.
  In a pivot table, a row's `key` is the text put in place of `{row}`: it is not empty, and holds no `{}`.
  So a row of a pivot table stands for one key for each column, and two columns of it may show the same key, as a time and its trend do.
- A column's `unit` is given only beside a `format` of `duration`, `bytes` or `interval`: one of `s`, `ms`, `us` and `ns` for the first, of `GB`, `MB`, `KB` and `B` for the second, and of those eight for the third.
- An `over_head`, a column's `head`, and each text of `labels`, of a row's `label` and of `over` holds no `|`, which would end its cell.
  A text of `over` holds no backtick either, since it is shown in a code span.
  Each of them holds no tab and no line break: a line break would end its row, and a text of `over` is put into a key, which has neither.
- Each pair of `rename` is two texts, the first a regular expression that `re.compile` takes and the second a replacement that `re.sub` takes for it: `\1` and `\g<name>` ask for a group the expression must have.
- `page`, `history`, `trends` and an artifact's `to`, which `perfhistory` writes, are paths below the root: relative, with no `\`, no `:` and no part that is `..`.
  The `:` is refused on every platform, since on Windows it names a drive, as in `C:/docs`, and no Windows file name holds one.
  `page`, `history` and an artifact's `to` are files, so none is the root itself: a path that `posixpath.normpath` gives as `.`, as `.` and `./` are, is not below the root; `trends`, a directory, may be `.`.
- `page`, `history` and the artifacts' `to` are files that `perfhistory` writes whole, so none may be a file that another write replaces:
  - none of them is `perfhistory.toml`, which an artifact's `to` would replace with the artifact, nor a path below it, since its directory would stand where the settings are;
  - no artifact's `to` is `trends` or a path below it, where a trend image of the same name would replace it on every `record`;
  - no artifact's `to` holds `trends`, which is a path below it, since its directory would stand where the artifact is moved;
  - neither `page` nor `history` is `trends`, or holds it, since the trends' directory would stand where the file is;
  - neither `page` nor `history` is a trend image's path, nor a path below one: a trend image's path is a file of `trends` itself, and not of a directory below it, whose name ends with `.svg`, where an image of that name would replace the file, or would be written where its directory stands;
  - `trends` is not the `.tmp` file of `page`, `history` or an artifact's `to`, nor a path below one, since the trends' directory would stand where the file is written before it is moved;
  - `trends` is not `perfhistory.toml`, nor a path below it, since the trends' directory would stand where the settings are;
  - no two of them are one file: the same path, or one that is the other with `.tmp` after it, since each is written beside itself as `{name}.tmp` and moved over itself ([Writing](#writing)).
    An artifact's `to` that is `history`, or `history` with `.tmp` after it, would replace the history with the artifact;
  - none of them is inside another, or inside another's `.tmp` file, a path below it: the inner one's directories are made where the outer one is moved, or is written before it is moved, so that an artifact's `to` of `docs/history.csv/x` would make the history a directory, and no command could read it again, and one of `docs/history.csv.tmp/x` would stand where the history is written.

  Each path is compared as `posixpath.normpath` gives it and with its case folded by `str.casefold`, so that `docs/./x`, `docs//x` and `Docs/X` are `docs/x`: the usual file systems of macOS and Windows take two names that differ only in case for one file.
  `history` and `trends` are their defaults when the file gives none, and a `trends` of `.` holds every path.
- A shown table has an `over_head` when it has `over`, and none otherwise.
- A table with `show = false` has no `columns`, `labels` or `over_head`, and its rows no `label`; it may have `over`.
- A shown table has one column at least; a column's `format`, when given, is one of those of [Formats](#formats).
- A column whose format is `trend` has a `metric` that matches `[A-Za-z0-9_]+`, since the name is part of its images' names ([The trends](#the-trends)).
- A row's `label` has as many texts as the table's `labels`.
- In a plain table with `over`, each row's `key` holds `{}` exactly once, and the row stands for one key for each text of `over`, the text put in its place; without `over`, a row's `key` holds no `{}`.
- No two rows of the whole file stand for the same key, a row being counted once for each text of `over`.
- A `trend` column **shows** the keys its cells are of: in a plain table every key its rows stand for, and in a pivot table the column's own.
  A key that a `trend` column shows has a slug that is not empty ([Formats](#formats)), since the slug names its image.
  Its error names the row's `key` in a plain table and in a pivot table with rows, and the column's `key` in a pivot table with none.
- No two different keys that `trend` columns show have the same slug, in one table or two, since the two would share an image; one key that two `trend` columns show, each of its own metric, is no such pair.
- Nothing in the file has a TOML key that [The settings](#the-settings) does not name: the top level, and each run, source, table, column, row, block and artifact.

### The errors

Each is `perfhistory.toml: {problem}`, where `{where}` names the place as `table[0].rows[1].key`, counting from 0:

| Condition | `{problem}` |
|---|---|
| the file is not TOML, or is not UTF-8, which TOML must be | the parser's message, or for a file that is not UTF-8 the decoder's |
| a TOML key that is not known | `unknown key {where}` |
| a required TOML key is absent, or a list that must have one item at least has none | `{where} is missing` |
| a value of the wrong type, or not one of those allowed | `{where} must be {what}` |
| a TOML key given where a rule forbids it | `{where} is not allowed here` |
| a column with no `key` in a pivot table | `{where} is missing`, for the first such column |
| an id that is `entry` or `entries` | `{where} is a region of perfhistory's own` |
| an id used twice | `the id {id} is used twice` |
| a key in two rows | `the key {key} is in two rows` |
| two keys of one slug | `the keys {key} and {other} share the trend image name {slug}`, the two in the order their rows are shown in |
| a path written that is `perfhistory.toml` | `{where} is perfhistory.toml` |
| a path written that is below `perfhistory.toml` | `{where} is inside perfhistory.toml` |
| an artifact's `to` that is `trends` or below it | `{where} is inside trends` |
| `page` or `history` that is `trends` | `trends is the same path as {where}` |
| an artifact's `to`, `page` or `history` that holds `trends` | `trends is inside {where}` |
| `page` or `history` that is a trend image's path | `{where} is a trend image's path` |
| `page` or `history` that is below a trend image's path | `{where} is inside a trend image's path` |
| `trends` that is the `.tmp` file of `page`, `history` or an artifact's `to` | `trends is the .tmp file of {where}` |
| `trends` that is below such a `.tmp` file | `trends is inside the .tmp file of {where}` |
| two paths that are one file, or one inside the other or its `.tmp` file | for the path found and the first path before it that is one file with it, or that it is inside or holds, or whose `.tmp` file it is inside or whose own `.tmp` file holds it: `{where} is the same path as {other}`, `{where}` being the path found and `{other}` that one; or, when one of the two is the other with `.tmp` after it, `{tmp} is the .tmp file of {path}`, `{tmp}` being that one of the two and `{path}` the other; or, when one is inside the other, `{inner} is inside {outer}`, `{inner}` being that one and `{outer}` the other; or, when one is inside the other's `.tmp` file, `{inner} is inside the .tmp file of {outer}`, `{inner}` being that one and `{outer}` the other |
| `trends` that is `perfhistory.toml` | `trends is perfhistory.toml` |
| `trends` that is below `perfhistory.toml` | `trends is inside perfhistory.toml` |

`{what}` is, by the kind of value: `a text`, `a text that is not empty`, `true or false`, `a list of texts`, `a list of texts that are not empty`, `a list of tables`, `a list of pairs of texts`, `a regular expression`, `a replacement its expression takes`, `one of {values}` with the values in the order this page lists them and `, ` between them (the readers as the example's comment gives them, the formats as [Formats](#formats) gives them, and the units as [The rules](#the-rules) gives them), `letters a to z, digits and _`, `letters, digits and _`, `a command`, `a key with no tab and no line break`, `a key with "{}" once`, `a key with no "{}"`, `a key with "{row}" once`, `a key with no "{row}"`, `a list of {n} texts`, `a template of {function}, {id}, {group} and {module}`, `a text with no "|"`, `a list of texts with no "|"`, `a list of texts with no "|" and no backtick`, `a text with no tab and no line break`, `a list of texts with no tab and no line break`, `a path below the root`, `a key with a letter or a digit`.
Of two faults in one value, the one this list names first is reported.
The first error found is the one reported, the parts checked in the order of the example of [The settings](#the-settings), whatever their order in the file.
In each part of the file (the top level, and each run, source, table, column, row, block and artifact), a TOML key that is not known is looked for before anything else of that part, and the first of them in the file's order is the one reported.
The conditions of the whole file are looked for last, in the order of the table above: an id used twice, a key in two rows, two keys of one slug, and then the paths.
The paths are looked at one at a time, `page`, `history` and each artifact's `to`, in that order, and the first with a fault is reported: of one path, it being `perfhistory.toml` first, and then it being inside it; then, for an artifact's `to`, it being inside `trends`, and for `page` or `history`, it being `trends`, then it being a trend image's path, and then it being inside one; then it holding `trends`; then its `.tmp` file being `trends`, and then holding it; then it being one file with a path before it, or one of the two being inside the other, or inside the other's `.tmp` file.
`trends` is looked at after them all: it being `perfhistory.toml`, and then it being inside it.

There being no `perfhistory.toml` is the command's error ([The command](#the-command)), not this section's.

## The readers

Each reader gives records: keys with metrics, in a fixed order.
After a reader, the source's `rename` is applied to each key: each pair in order, `re.sub(pattern, replacement, key)`.
Two keys of one source that are the same after it are the error `{origin}: two results are named {key}`, where `{origin}` is that of [Records](#records): the source's path as the settings give it, with its `{id}` replaced, or `the output of {command}` for a records source with a command.

`{run first}` below is the text `run the benchmarks first`.

A file that is not what its harness writes (JSON that does not parse, or that lacks a field named below) is no error of this section, except for the counts and gungraun's `version`, whose absence the sections below handle.
Python's exception is left to end the command with its traceback: it means a version of the harness that the reader does not know, and the traceback says where.

For a command that fails, here and in [Blocks](#blocks) and [The command](#the-command), `{command}` is its text as the settings give it, and `{cause}` is:

- the `strerror` of the `OSError`, as `No such file or directory`, when the command can't be started;
- `status {n}`, with the process's `returncode`, when it exits with a status other than 0.

### criterion

Under the source's path, every file `benchmark.json` whose directory is named as the baseline is one result, taken in the order of their paths' texts: each path relative to the source's path, with `/` between its parts, compared as a text, so that `query/t4-x/…` comes before `query/t4/…`, `-` being before `/`.

- The key is the file's `full_id`.
- The elements are `throughput.Elements`, or `throughput.ElementsAndBytes.elements`, when `throughput` is an object that has one of the two; a result has none otherwise.
  The reader takes them as they are, 0 among them: [Collecting](#collecting) checks them, and only for a key that a table lists.
- The bytes are `throughput.Bytes`, `throughput.BytesDecimal` or `throughput.ElementsAndBytes.bytes`, when `throughput` is an object that has one of the three.
- The estimate is `slope` of the file `estimates.json` beside it when that is an object, and `mean` otherwise.
- The metrics, in order: `time_ns`, the estimate's `point_estimate` with `confidence_interval.lower_bound` and `upper_bound` as its interval, as criterion gives them, for one iteration; then `elements`, when the result has them; then `throughput_bytes`, when it has bytes.
  A `throughput` of any other kind, as `{"Bits": …}`, gives neither.
  The reader divides nothing: [Collecting](#collecting) divides a time by its `elements`, and a `throughput_bytes` beside them as it does any metric, unless the source has `per_element = false`.

| Condition | Error |
|---|---|
| the path is not a directory | `missing result: {path}; {run first}` |
| no result of the baseline | `no criterion results for the baseline {baseline} under {path}; {run first}` |
| no `estimates.json` beside a `benchmark.json` | `missing result: {file}; {run first}`, the file relative to the root |

### gungraun

Under the source's path, every file `summary.json` is one result, in the order of their paths' texts, as criterion's are.

- The file's `version` is the text `7`, which gungraun 0.20 writes; it is checked before anything else of the file is read.
- The key is the source's `key` with each field replaced by its text: `{function}` the file's `function_name`, `{id}` its `id`, `{group}` its `group` and `{module}` its `module_path`, a field that is `null` or absent being the empty text.
- The counts are `profiles[0].data.total.metrics[name].values.new`.
- The metrics, in order: `instructions`, the count `Ir`; `l1_misses`, `LLhits` plus `RamHits`; `ll_misses`, `RamHits`.
  A summary that lacks `LLhits` or `RamHits`, as one of a run with no cache simulation does, gives `instructions` alone.

When the baseline is not `new` and the first of the file's `baselines` is not the baseline, the reader warns `the counts of {key} are not of the baseline {baseline}`, with the key after `rename`: gungraun keeps only its latest run.

| Condition | Error |
|---|---|
| `version` is not the text `7` | `{file}: summary version {version}, and perfhistory reads "7"`, the file relative to the root, `{version}` as `json.dumps` writes it (the number `8`, the text `"8"`), and `none` for a file with no `version` |
| `Ir` is absent | `{file}: no Ir in the summary`, the file relative to the root |

A path that is not a directory, or that has no `summary.json` under it, gives no result and the warning `no gungraun summary under {path}; run with --save-summary=json`: gungraun writes the file only when asked, and a machine without `valgrind` writes none, and may have no such directory.
So a project's counts are passed over with a warning on a machine that can't measure them, where its times, which every machine can measure, are an error.

### records

The records text ([Records](#records)) of the file at the source's path, or of what the source's command writes to standard output, run in the root with its standard error passed through.
Each `{id}` of the path, and of each argument of the command, is replaced by the baseline, so that a harness with no baselines of its own keeps a file for each run: `new`, for a `report` that names none.
In the errors below `{path}` is the path with its `{id}` replaced, and `{command}` the command as the settings give it.

| Condition | Error |
|---|---|
| the path is not a file | `missing result: {path}; {run first}` |
| the command can't be started, or exits with a status other than 0 | `the command {command} failed: {cause}` |

A records source with no `{id}` has no baseline: `record ID` for an older baseline reads that baseline's times beside what the source gives today, and nothing warns of it.

### Programs that print records

The repository's `examples/` holds two, for a project to copy and change; neither imports `perfhistory`, and each is one file of the standard library alone.
Each takes one argument, a JSON file, and prints a records text to standard output, a record for each result in the file's order, every number a time in seconds multiplied by 1e9 and written by Python's `.0f` format.

| Program | The file | The key | `time_ns`, with its `low` and `high` |
|---|---|---|---|
| `hyperfine_records.py` | what `hyperfine --export-json` writes | each of `results`: its `command`, which is its name when it was given one | its `mean`, `min` and `max` |
| `pytest_benchmark_records.py` | what `pytest --benchmark-json` writes | each of `benchmarks`: its `name`, which has no module, so that two files' tests of one name need its `fullname` instead | its `stats.mean`, `stats.min` and `stats.max` |

A project uses one as a source's command, with a file for each run:

```toml
[[run]]
command = "hyperfine --export-json target/bench-{id}.json 'my-tool input.txt'"

[[source]]
reader = "records"
command = "python3 scripts/hyperfine_records.py target/bench-{id}.json"
```

The interval is the least and the greatest time, not a confidence interval, so a project's column of it should say so in its `head`, as `min–max` does.

## Collecting

Collecting reads every source for a baseline and gives the results to record.

1. Each source is read, in the settings' order.
2. As each source is read, a key of it that no row of any table stands for is dropped, with the warning `skipped {key}: in no table`, after the reader's own warnings for that source.
3. Once every source is read, the records kept are checked:
   - The same metric of the same key from two sources is the error `two sources give {metric} of {key}`, `elements` among them.
   - Every `elements` is a number above 0, whether or not anything is divided by it: one that is a text, or a number that is not above 0, is the error `{key}: elements must be a number above 0`.
   - A value, a `low` or a `high` that is not finite, as a harness's `NaN` is, or that is an `int` too large for a `float`, as a harness's JSON may hold, is the error `{key}: {metric} is not a finite number`: it would be read back from the history as a text.
4. In a source with `per_element` true, every metric of a key that has `elements`, except `elements` itself, is divided by them, its interval too: the `elements` that any source gave for that key, a criterion one or a records one, wherever that source stands in the settings.
   A text among the metrics to divide is the error `{key}: {metric} is text and can't be divided`, and a divided metric has no `text`.
   A divided value, `low` or `high` that is not finite, as a number near the largest `float` divided by `elements` below 1 is, is the error `{key}: {metric} is not a finite number`, as in step 3.
   A key to which no source gave `elements` is left as it is, texts and all, each metric with the `text` it had.
5. The results are in the order of the tables, and in each the order its rows are shown in ([The tables](#the-tables)), the keys of a pivot table's row in its columns' order, each once; a key no source gave has no result.
   A result's metrics are in the order of the sources, and in each the reader's order.

Step 3 takes the keys in step 5's order, and each key's records in the order of the sources and, in each, the reader's; it makes a record's three checks in the order they are listed, and the first error it finds is the one reported.
Step 4 takes the keys and each key's metrics in the same order, and the first error it finds is the one reported.

A result's **section** is the id of the table that lists its key.

## The history

The history is a CSV file, written with Python's `csv` module and `\n` line ends, with the header:

```text
id,date,machine,entry,section,key,metric,value,low,high
```

It has one row for each metric of each result of each entry.
`value` is written as its metric's `text` when it has one and otherwise by `history_value` ([Formats](#formats)), and `low` and `high` by `history_value`.
Each is read as [Records](#records) reads a field, and a metric that is read keeps its `value` field as its `text`.

- **An entry's id** matches `[A-Za-z0-9][A-Za-z0-9._-]*`, so that `v0.2.0` is one, and is none of `new`, `base`, `change` and `report`, which are criterion's own directories beside a baseline's.
  `new` is its latest run, and `base` is where a run with no `--save-baseline` is saved, so the next plain `cargo bench` would replace what an entry of that id was measured from; `change` and `report` hold its comparison and its pages, which a baseline of that name would be written among.
- **Its date** is `YYYY-MM-DD HH:MM`, local time.
- **Its machine** is a text that is not empty, with no line break.
- **Its text,** under the column `entry`, is a line that says what changed.
- **The entries are in the order** in which their ids first appear, and the **latest** is the last of them.
  An entry's date, machine and text are those of its first row.

### Reading

| Condition | Result |
|---|---|
| there is no file | a history with no entry |
| the first line lacks a column the history requires (every one of the ten but `machine`), or the file is empty, and so has no first line to name one | `{path}: the header has no column {column}`, for the first it lacks, in the order of the ten columns above |
| the first line names a column twice | `{path}: the header has the column {column} twice` |
| a row has not as many fields as the first line | `{path}:{line}: expected {n} fields` |
| a field of one of the ten columns holds a line break, a `\n` or a `\r` | `{path}:{line}: {column} holds a line break`, for the first such column, in the order of the ten columns above |
| `value` is empty | `{path}:{line}: value is empty` |
| `value`, `low` or `high` is of a number's form with more than 640 digits ([Records](#records)) | `{path}:{line}: {column} has more than 640 digits`, for the first such column in that order |
| `low` or `high` is not empty beside a `value` that is a text | `{path}:{line}: low and high must be empty for a text` |
| `low` or `high` is neither empty nor a number, as one too large to be a number is not ([Records](#records)) | `{path}:{line}: {column} is not a number` |
| one of `low` and `high` is empty and the other is not | `{path}:{line}: low and high must be given together` |
| a row has the id, key and metric of a row before it | `{path}:{line}: {metric} of {key} is given twice in the entry {id}` |

Of two faults in one row, the one this table names first is reported, and the first row with a fault is the one reported.
`{line}` is the line on which the row ends, counting from 1 with the header, as `csv.reader`'s `line_num` gives it once the row is read; for a row with no line break inside a field, it is the row's own line.
An empty line is passed over, and is counted.
An entry's results are in the order in which their keys first appear among its rows, each with the section of its first row, whether or not a key's rows are together.

A field of any length is read: `csv`'s limit is raised from its default of 131,072 characters to `2**31 - 1`, the largest a C `long` holds on every platform, before the file is read, since `csv` writes a longer field without a word and a history it can't read stops every command.
The file is read by its columns' names, in whatever order its first line gives them.
Nine of the ten are required; a file with no `machine` column is read with the machine `unnamed` in every entry, and a column that is none of the ten is kept as it is and means nothing to `perfhistory`.
Each field of the ten is one line, since a line break would end a row of the page's tables, or a line of a block's records text; a column of the project's own may hold one.
So a history written before a column existed is read as it is, and so is one that a later version, or a project's own script, gave a column more.

### Writing

The first line written is the ten columns in the order above, and after them every other column of the file as it was, in their order.
A row that is kept has each field as it was read, under its column, and `unnamed` under `machine` when the file had no such column; an entry's new rows have the empty text under a column that is none of the ten.

Recording an entry replaces every row of its id: the rows of the other ids stay in their order, each field as it was read, and the entry's rows follow them, in the order of [Collecting](#collecting).
So recording an id again makes it the latest.
An entry with no result is the error `no result to record for {id}`, looked for once the history is read and before the artifacts, and nothing is written: it would leave the history with no row of its id, and so with no such entry, or remove the entry that the id had.
A source can give no result with no error: gungraun's, on a machine without `valgrind`, gives a warning alone ([gungraun](#gungraun)).

The file is written beside itself, as `{name}.tmp`, and then moved over itself.
Each artifact's `from` is copied to its `to` the same way; one that is not a file is the error `missing result: {from}; run the benchmarks first`.
Every `.tmp` file is written, and flushed to disk with `os.fsync`, before any is moved, and none is left behind when a write or a move fails.
So a crash of the machine just after a move can't leave the moved file empty or cut short; the directory is not flushed, which Windows does not allow.
The artifacts are moved first, in the settings' order, and the history last, so that a move that fails leaves the history as it was.
The directory of the history, and of each artifact's `to`, is made with its parents when it is not there.

### Renaming a key

Renaming a key gives every row whose key is `old` the key `new`, each other field as it was read and the rows in their order, so that a benchmark that is renamed keeps its trend; the file is written as above.
Nothing is written when no row has the key, which is the error `no key {old} in {history}`, or when an entry has both keys, which is `the entry {id} has both {old} and {new}`, for the first such entry.

## The tables

A shown table is drawn from a list of results, which may be a run's or an entry's.

- **The rows shown:** for each text of `over` in order, or once when there is none, each row in order, for the key it stands for there; a pivot table with no rows has one row where a plain table has each of its rows.
  A plain table's key with no result has no row; a pivot table's row is not shown when none of its keys has a result.
- **The cells of a row:** the `over` text in a code span, when there is one; the row's `label` texts; then a cell for each column.
- **A column's cell** is its metric in its format, or in the metric's default format when it has none ([Formats](#formats)): the metric of the row's key, or in a pivot table of the column's key for that row, its `{}` replaced by the `over` text and its `{row}` by the row's `key`.
  It is the empty text when that key has no result, or its result no such metric.
  A `trend` column's cell is not drawn from the results: it is the cell of that key's trend image for the column's metric ([The trends](#the-trends)), whether or not the key has a result.
- **The header:** `over_head` when there is one, the `labels`, then each column's `head`.
- **The line under it:** `---:` for a column whose format is not `text`, `code` or `trend`, and `---` for every other cell, written with no spaces: `|---|---|---:|---|`.
  A column with no format is `---:`: a text metric is given `format = "text"` or `"code"` to be aligned as text.

A line of the header or of a row is its cells between bars, with one space on either side of each cell, as `| a | b |`; an empty cell so leaves two spaces between its bars.
The table's text is the header, the line under it and the rows, each ending with `\n`.

## Formats

Each is a function of the package's `formats.py`, by the name the table gives it.

| Function | What it gives |
|---|---|
| `sig3(x)` | `x` rounded to three significant figures: with thousands' commas and no decimals when the rounded value is 100 or more in size, its digits those of Python's `repr` of it, so that `1.23e22` is `12,300,000,000,000,000,000,000` and not the digits of the nearest `float`, otherwise by Python's `g` format, written out in full when that holds an exponent. `336.36` is `336`, `1354` is `1,350`, `24.94` is `24.9`, `0.5` is `0.5`, `0` is `0`, `-1354` is `-1,350`, `0.00001234` is `0.0000123`. |
| `duration(ns, unit)` | `sig3` in the largest of `s`, `ms`, `µs` and `ns` in which the rounded value is at least 1 in size, or in `ns` if in none, then a space and the unit: `25.1 ms`, `1 µs` for 999.6, `0 ns` for 0. The `µ` is U+00B5, the micro sign, and not the Greek letter U+03BC. With a `unit`, one of `s`, `ms`, `us` and `ns`, it is `sig3` of the time in that unit whatever its size, and `us` is written `µs`: `0.0358 ms` for 35800 and `ms`. |
| `size(n, unit)` | the same over `GB`, `MB`, `KB` and `B`, each a thousand of the next: `455 KB`, `1 MB` for 999,999; and `0.5 MB` for 500,000 and the unit `MB`. |
| `percent(x)` | `sig3(100 * x)` and `%`, with no space: `97%` for 0.97, `3.06%` for 0.0306. |
| `ratio(x)` | `×`, the multiplication sign U+00D7, and `sig3(x)`: `×680` for 680.4, `×18.4` for 18.42. |
| `rate(x)` | `sig3(x)`, a space and `/s`: `1,230 /s` for 1234.5. |
| `count(x)` | `x` rounded to a whole number by Python's `round`, so that a half goes to the even number, with thousands' commas: `2,049,880` for 2049880, and `2` for 2.5. |
| `plain(x)` | `count(x)` when `x` is 100 or more in size, `sig3(x)` otherwise, so that no digit before the point is rounded away: `2,049,880` for 2049880.5, where `sig3` gives `2,050,000`. |
| `slug(key)` | `key` in lower case, each run of characters other than `a` to `z` and `0` to `9` made one `-`, with none at either end: `pair_estimate/top1000/2of12` is `pair-estimate-top1000-2of12`. |
| `history_value(v)` | how a value is stored: a text as it is; an `int` in decimal; a `float` by Python's `.0f` format when it is 100,000 or more in size, and by Python's `.6g` format otherwise, written out in full when that holds an exponent; `None` as the empty text. It never writes an exponent. |

Rounding to three significant figures is `round(x, 2 - floor(log10(abs(x))))`, and 0 for 0.
A text with an exponent is **written out in full** as `format(Decimal(text), "f")` gives it: `5e-05` is `0.00005`.
So a number that `perfhistory` writes is read back as a number ([Records](#records)), however small.
A number that rounds to zero is written `0`, with no sign, by every function of the table: `count(-0.4)` is `0`, and `history_value(-0.0)` is `0`.

A column's **format** names how a metric is shown ([The tables](#the-tables)); `unit` is the column's, if it has one ([The settings](#the-settings)):

| Format | The cell |
|---|---|
| `duration` | `duration(value, unit)` |
| `interval` | the metric's `low`, an en dash, its `high`; empty when the metric has no interval. Each bound is drawn as the metric's default format draws a number, which is `duration`, `bytes` or `number` by its name (below). With a `unit`, each is drawn in it: as a duration for a time's unit, and as a size for a size's. |
| `bytes` | `size(value, unit)` |
| `count` | `count(value)` |
| `number` | `plain(value)` |
| `percent` | `percent(value)`: the metric is a fraction, as 0.97 |
| `ratio` | `ratio(value)` |
| `rate` | `rate(value)`: the metric is a number for each second |
| `text` | the metric's `text` when it has one, and otherwise `history_value(value)` |
| `code` | the same, in a code span |
| `trend` | the trend image ([The trends](#the-trends)) |

In a `text` or a `code` cell, each `|` of the value is written `\|`, since it would end the cell.
A `code` value that holds a backtick is put between runs of backticks one longer than the longest run in it, with a space inside each, as Markdown asks: ``` `` a`b `` ```, and ```` ``` a``b ``` ```` for `` a``b ``.

A metric's **default format** is `text` when its value is a text, and otherwise `duration` when its name ends with `_ns`, `bytes` when it ends with `_bytes`, and `number` for any other name.
A text under any format but `text`, `code` and `trend` is the error `{key}: {metric} is text, and the column {head} is {format}`; a column with no format never gives it, since a text's default format is `text`.
Under `trend` a text is no error: it is no point of the trend ([The trends](#the-trends)).

## The page

The page is a Markdown file that the project writes, with **regions** that `perfhistory` fills:

```markdown
<!-- perfhistory:begin search -->

| List | Search | Time |
|---|---|---:|

<!-- perfhistory:end search -->
```

- A region is the lines from one that is exactly `<!-- perfhistory:begin {id} -->` to the next that is exactly `<!-- perfhistory:end {id} -->` with the same id.
  In such a line `{id}` is any text of one character or more with no space, so that a near miss, as `Search` for `search`, is an id no table has and is reported with its line; a line of any other form is the project's own text.
- A marker line is one wherever it stands, inside a fenced block too: a page that shows the markers as an example indents them, or they are read as a region.
- The page has exactly one region for each shown table and for each block, and no other but `perfhistory`'s own, `entry` and `entries`, each of which it may have once.
- Filling a region makes it: its first line, an empty line, the text, an empty line, its last line.
  When the text is empty, it is: its first line, an empty line, its last line.
  Nothing outside the regions changes but its line ends, which are read as [The command](#the-command) says.
- The page is written, beside itself and then moved, only when filling changes it: when the bytes it would write differ from the file's.
  Its line ends are `\n`, and a last line with no line end is given one, so a page whose regions are right is still written when it has a `\r\n` or lacks the line end of its last line, and `page --check` reports it.

| Condition | Error |
|---|---|
| there is no page | `{page}: no such file; perfhistory init writes one` |
| a begin line with no end line of its id after it, before the next begin line | `{page}:{line}: the region {id} is not closed` |
| an end line outside its region | `{page}:{line}: no region {id} is open` |
| an id that is no table's or block's, nor `perfhistory`'s own | `{page}:{line}: no table or block has the id {id}` |
| an id that is a hidden table's | `{page}:{line}: the table {id} is hidden, and has no region` |
| an id with two regions | `{page}:{line}: a second region for {id}` |
| a shown table or block with no region | `{page}: no region for {id}` |

The errors are found by reading the page's lines in order, `{line}` counting from 1, and the first found is the one reported:

- **A begin line while no region is open:** an id that is no table's or block's, nor `perfhistory`'s own, is the fourth row's error, a hidden table's is the fifth's, and an id that has had a region already is the sixth's; otherwise the region opens.
- **A begin line while a region is open,** or the page's end while one is: the open region is not closed, and `{line}` is the line of its begin.
- **An end line:** it closes the open region when that has its id; otherwise no region of its id is open.
- **After the last line:** `no region for {id}`, for the first shown table that has none, or else the first such block, each in the settings' order.

Filling the page looks for its errors in this order, and reports the first it finds: the page is read first, with the errors above; then each shown table is drawn, in the settings' order, with the error of [Formats](#formats) of a text under a numeric format; then each block is run, in the settings' order, with its errors ([Blocks](#blocks)).
So a page that can't be filled is reported before any block runs.

The page is always filled from the latest entry of the history: a table's text is that of [The tables](#the-tables), drawn from the entry's results, with each row's key looked up among all of them.

### The regions of `perfhistory`'s own

A page may have either, both or neither.

- **`entries`** is a table of every entry, the latest first, its lines made as those of [The tables](#the-tables) are, as below.
- **`entry`** is the same table with one row, the latest entry's: the header, the line under it and the first row below.
  It is a table and not a line of prose because an entry's text may hold more than one sentence, and a project's linter may ask for one sentence on a line in prose, though not in a table's cell.

```markdown
| Entry | Date | Machine | What changed |
|---|---|---|---|
| `second` | 2026-11-28 10:00 | box | Faster |
| `first` | 2026-11-27 10:00 | box | The first entry |
```

In both, each `|` of a machine or of an entry's text is written `\|`.

### Checking

Checking the page against a run's results writes nothing, and finds what would stop the page from being filled from them, in the order of filling: the errors above, and then the error of [Formats](#formats) of a text under a numeric format, for each shown table drawn from the results ([The tables](#the-tables)), with every trend cell empty.
It runs no block.
`record` checks before it writes anything ([The command](#the-command)), so that a page whose regions or tables are wrong does not leave an entry recorded beside a stale page.
A block that fails still does, since a block reads the history, which holds the entry only once it is recorded: `perfhistory page` fills the page once the block is put right.

## Blocks

A block's text is what its command writes to standard output, run in the root, given on standard input the records text ([Records](#records)) of the latest entry's results, in the history's order.
Line breaks at the text's end are dropped, and it may be empty.
The command's environment is `perfhistory`'s own and five more: `PERFHISTORY_ENTRY_ID`, `PERFHISTORY_ENTRY_DATE`, `PERFHISTORY_ENTRY_MACHINE` and `PERFHISTORY_ENTRY_TEXT`, the latest entry's, and `PERFHISTORY_HISTORY`, the history's path, named as [A project's files](#a-projects-files) says, for a block that shows more than one entry.
None is named `PERFHISTORY_MACHINE`, which is the user's own machine to `record` ([The command](#the-command)), and need not be the entry's.
A command that can't be started, or exits with a status other than 0, is the error `the block {id} failed: {cause}`, as in [The readers](#the-readers).
A line of the text that is a marker line ([The page](#the-page)) is the error `the block {id} printed a marker line`, found before the page is written: put inside its region, it would leave a page that no command can fill.
A block's program may read the project's files too, such as an artifact, which `record` copies before it fills the page.

## The trends

A trend is an image of one metric of one key over the entries that have it as a number, in their order.

For one point or more, the image is one line ending in `\n`:

```text
<svg xmlns="http://www.w3.org/2000/svg" width="80" height="20" viewBox="0 0 80 20">{line}{dot}</svg>
```

- With `low` and `high` the least and greatest of the points, `middle` is their mean and `span` the greater of `high - low` and a tenth of the greater of `abs(low)` and `abs(high)`.
- The point `i` of `n`, from 0, is at `x = 3 + 74 * i / (n - 1)`, and `x = 77` when there is one point; and at `y = 10 - 14 * (value - middle) / span`, and `y = 10` when `span` is 0.
- `{line}` is empty for one point, and otherwise `<polyline points="{coordinates}" fill="none" stroke="#888888" stroke-width="1.2"/>`, the coordinates each `{x},{y}` to one decimal by Python's `.1f`, with a space between them.
- `{dot}` is `<circle cx="{x}" cy="{y}" r="2.2" fill="#888888"/>` at the last point, likewise.

So points closer than a tenth of their size fill only part of the height, and a run's noise does not look like a change.
The points are first divided by the greater of `abs(low)` and `abs(high)`, when it is not 0, which changes no `y`: so `low + high` and `high - low` are computed with no `float` overflowing, as they would for points near the largest `float`, where they would give coordinates of `inf` or `nan`.

For each column of a shown table whose format is `trend`, and each key it shows ([The rules](#the-rules)), the trend of that column's metric is written to `{trends}/{slug(key)}.{metric}.svg`, when the history has a point for it.
The column's cell is `![trend]({link})`, the link being the file's path relative to the page's directory, with `/` between its parts; and the empty text when the history has no point.
An image that two columns show, of one key and one metric, is written once.
The trends' directory is made with its parents when an image is written to it and it is not there, so a history with no point makes none.

The **stale** trends are the paths of each of those images that is not there, or is not what would be written, sorted and each once; finding them writes nothing.
A key and metric with no point has no image, and so none that is stale.

## Comparing

`compare` draws a table of what changed between two entries, `A` and `B`, for pasting into a project's own notes.

- A row for each key and metric that is a number in both and not the same number, in the order of `B`'s rows.
- The cells: the key as a `code` cell shows a value ([Formats](#formats)); the metric, each `|` of its name written `\|`; `A`'s value and `B`'s, each in the metric's default format; and the change.
- The change is `(b / a - 1) * 100` to one decimal with its sign, and `%`: `-10.7%`, `+3.0%`; `0.0%`, with no sign, when it rounds to that; the empty text when `a` is 0, or when the change is too large for a `float`, as from 1 to `1e307`.
  When both have intervals and they overlap (`a.low <= b.high` and `b.low <= a.high`), a space and `(intervals overlap)` follow it.

```markdown
| Key | Metric | {A} | {B} | Change |
|---|---|---:|---:|---:|
| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% |
```

`B` may be a run that is not recorded ([The command](#the-command), `compare --baseline`).
Its results are those collected, each number as reading the history would give it: what [The history](#the-history) writes for it, the metric's `text` when it has one and `history_value(x)` otherwise, read back as [Records](#records) reads a field.
So a count which has not changed is the same number and has no row, and neither has a value that a records source wrote with more figures than `history_value` keeps.
The run is shown as an entry whose id is its baseline's name, which the header shows, and whose date, machine and text are empty.

When both are recorded entries and their machines differ, the warning `{A} was measured on {machine of A} and {B} on {machine of B}`; a run that is not recorded has no machine, and nothing warns of it.
Then, for each key that one of the two has and the other lacks, the warning `{key} is only in {id}`: `A`'s keys first, each in its entry's order.
The command prints both, the warnings and the table.

## The command

```text
perfhistory [--root DIR] [-V | --version] <command>

  init [--page PATH]
  run ID
  report [--baseline ID]
  record ID ENTRY [--date "YYYY-MM-DD HH:MM"] [--machine NAME]
  page [--check]
  compare [A B | --baseline ID]
  rename OLD NEW
```

The arguments are read with `argparse`, whose `prog` is `perfhistory` however the command was started; its help and its usage errors are its own, the version in the help apart, and a usage error exits 2.
The command's `main` returns the exit status in every case: it catches the `SystemExit` that `argparse` raises, and returns its code.
A usage error that this section words is given to the parser's `error`, so standard error ends with `error: {message}` and a line break; what `argparse` writes before that is its own, and no test compares it.
The command with no subcommand and no version option is the usage error `a command is required`.
The parser does not require the subcommand, since the version option stands without one; `main` asks for it once the arguments are parsed.

- **The root** is `--root`; without it, for `init` the current directory, and for every other command the nearest of the current directory and its parents that holds `perfhistory.toml`.
  None holding it is the error `no perfhistory.toml in {directory} or above it; perfhistory init writes one`, with the current directory's absolute path.
  A `--root` that holds none, for a command other than `init`, is the error `no perfhistory.toml in {directory}; perfhistory init writes one`, with the option's text.
- **Every text is UTF-8:** each file the command reads or writes, and what it gives to and takes from a command it runs, whatever the platform's own encoding.
  The page, a records file, and what a block's or a records source's command writes are read with Python's universal newlines, so that a `\r\n` or a lone `\r` is read as `\n`; the history is read by `csv` with its line ends as they are, as `csv` asks.
  A text that is not UTF-8 ends in Python's traceback, but for `perfhistory.toml`, which is then not TOML ([The errors](#the-errors)).
- **A warning** is printed to standard error as `warning: {text}`, and changes nothing else.
- **An error** of this page that is not a usage error is printed to standard error as `error: {message}`, and the command exits 1.
  What it wrote before the error stays written.
  Any other exception, such as one from a harness's file that is not what the harness writes, is not caught, and ends the command with Python's traceback ([The readers](#the-readers)).
- **`-V` and `--version`** print the one line `perfhistory {version}` to standard output and exit 0; the version is the package's `__version__`, read from its installed metadata, so that `pyproject.toml` alone holds it.
  They are options of the command and not of a subcommand: they stand before the subcommand's name, and after it they are a usage error of `argparse`'s own.
  A subcommand that follows them is not run.
  The option sets a flag, which `main` reads once the arguments are parsed, and is not `argparse`'s `version` action: that action prints where it stands, and so would win over a `--help` after it.
  So a usage error elsewhere in the arguments is still that error, and exits 2.
- **`-h` and `--help`** are `argparse`'s own, on the command and on each subcommand: each prints its own help to standard output and exits 0.
  The command's help names the version: the parser's `epilog` is `perfhistory {version}`.
  A subcommand's help does not.
  Help takes precedence: given both a help option and a version option before the subcommand's name, in either order, the command prints its help and nothing else, and exits 0.
  The shared conventions page asks for all of this ([Command-line tools](dev/conventions.md#command-line-tools)).

| Command | What it does |
|---|---|
| `init` | [Starting a project](#starting-a-project). |
| `run ID` | Runs each `run` command in order, in the root, with `{id}` replaced by `ID`, and with the terminal's own input and output. One that can't be started or exits with a status other than 0 is the error `the command {command} failed: {cause}` ([The readers](#the-readers)), the command as written with its `{id}` not replaced, and the rest are not run, so a command whose tool a machine may lack, as gungraun's `valgrind`, is put last. With no `run` command: the error `perfhistory.toml has no run command`. |
| `report` | Collects for the baseline, `new` without `--baseline`, and prints each shown table: `### {id}`, an empty line, the table, an empty line. The trend cells are those of the history as it is. It writes nothing. |
| `record ID ENTRY` | Collects for the baseline `ID`; checks the page against the results ([Checking](#checking)); records the entry and copies the artifacts ([The history](#the-history)); fills the page ([The page](#the-page)); writes the trends ([The trends](#the-trends)); prints `recorded {ID} in {history}`. |
| `page` | Fills the page and writes the trends from the history, and prints `wrote {page}` or `{page} is up to date`, and then `wrote {path}` for each trend image that was stale ([The trends](#the-trends)) before it was written, in sorted order: so each file that changed is named by a `wrote` line, and no other is. With no entry: the error `the history has no entry; record one first`. `page --check` writes nothing: it runs the blocks, and prints `{page} is up to date` when the page and every trend image are what the history gives. Otherwise, for the page if it is not, or else for the first of the stale trends, the error `{path} is not what the history gives; perfhistory page writes it`. |
| `compare` | Prints the table of [Comparing](#comparing) for the last two entries, the older as `A`, or for `A` and `B`. Without ids, the error `the history has fewer than two entries`; with them, `no entry {id} in {history}` for the first of `A` and `B` that the history lacks. Giving one id is the usage error `compare takes two entries or none`. `compare --baseline ID` prints it for the latest entry as `A` and, as `B`, the run collected for the baseline `ID`, which it does not record; with no entry, the error `the history has no entry; record one first`, found before the run is collected, so that nothing is collected and nothing warned of; with `A` and `B` too, the usage error `--baseline takes no A and B`. |
| `rename OLD NEW` | Renames the key `OLD` to `NEW` in the history ([Renaming a key](#renaming-a-key)), then fills the page and writes the trends as `page` does, printing none of its lines, and prints `renamed {OLD} to {NEW} in {n} rows of {history}`. The row of `perfhistory.toml` is the user's to change, before or after. A `NEW` that is empty, or holds a tab or a line break, is the usage error `a key is text with no tab and no line break`, and a `NEW` that is `OLD` is the usage error `OLD and NEW are the same key`. |

For `record`:

- `ID` must be an entry's id ([The history](#the-history)): otherwise the usage errors `the entry id {id} must be letters, digits, ".", "_" and "-", and start with a letter or a digit` and, for `new`, `base`, `change` and `report`, `the entry id can't be "{id}"`, exit 2.
- `--date` must be a date of the history's form, by `datetime.strptime`: otherwise the usage error `--date must be "YYYY-MM-DD HH:MM"`.
  Without it, the date is now.
  The history gets the date in its own form, whatever was typed: `2026-1-5 9:05` is recorded `2026-01-05 09:05`.
- The machine is `--machine`; without it, or when it is empty, the environment's `PERFHISTORY_MACHINE`; without that, or when it is empty, `unnamed`.
  A machine that holds a line break, from the option or from the environment, is the usage error `the machine must be one line of text`.
- `ENTRY` must not be empty and must hold no line break: otherwise the usage error `the entry must be one line of text`.
- The warnings come after the page is checked and before anything is written, in the order of the three items below, each against the history as it was.
- When the history has an entry of this id, the warning `replacing the entry {ID}`: recording it again removes its rows and makes it the latest ([The history](#the-history)).
- When the history has an entry, and its latest entry's machine is not this one's, the warning `the latest entry was measured on {its machine} and this one on {machine}`.
- For each metric of each key of the latest entry, where a row of the settings stands for the key and the results now have no such metric of it, the warning `{metric} of {key} was in the latest entry and has no result now`, in that entry's order.
  So a benchmark that did not run does not drop off the page unremarked; and a key whose times are gone but whose counts remain, which are then divided by no `elements` ([Collecting](#collecting)), is warned of by its `time_ns` and its `elements`.

`run` checks `ID` the same way.

## Starting a project

### `init`

`init` makes the root with its parents when it is not there, as it makes the page's directory, so that `perfhistory --root new-project init` starts a project in a new directory.
A `--root` that is there and is not a directory is the error `{root} is not a directory`, with the option's text, found before anything is written.
It writes two files into the root, each only when it is not there, and prints for each `wrote {path}` or `kept {path}`:

- `perfhistory.toml`, from `templates/perfhistory.toml`;
- the page, from `templates/page.md`: at `--page`; without it, at the `page` of the `perfhistory.toml` that is already there; and at `docs/dev/benchmarks/README.md` when there is none.

A `perfhistory.toml` that is already there is loaded for its `page` only when `--page` is not given, and an error of it is the command's ([The errors](#the-errors)): nothing is written then.
So `init` without `--page`, in a project that is set up, writes no page that its settings do not use.

Then it prints the text of `templates/next.txt`.
Each `{page}` of `templates/perfhistory.toml` and of `templates/next.txt` is replaced by the page's path, and the page's directory is made with its parents.
`--page` must be a relative path that is not empty, with `/` between its parts, with no `\`, no `:` and no part that is `..`, as the paths of [The rules](#the-rules), and with no `"` and no control character, U+0000 to U+001F or U+007F: otherwise the usage error `--page must be a path below the root, with / between its parts`.
The TOML text `page = "{page}"` can't hold a `"` or a control character as it is, but for the tab, which is refused with them, since no page's name needs one.
Then `perfhistory.toml` as `init` would write it for that page must load: its text is read as [The rules](#the-rules) say, and an error of it is the usage error `--page {path} can't be the page: {problem}`, `{problem}` being that of [The errors](#the-errors), as `page is perfhistory.toml`, or `history is the same path as page` for `docs/history.csv`, whose `history` beside it is itself.
So `init` never writes a `perfhistory.toml` that does not load.
A path of the two that is there and is not a file, such as a directory, is the error `{path} is not a file`, found before anything is written: `perfhistory.toml` first, and then the page.

`templates/perfhistory.toml` is the example of [The settings](#the-settings) with its `page` the text `{page}`, which `init` replaces, and no `history` and no `trends`, so that both are beside the page; the second run, the two sources after the first, the block and the artifact are there as comments; and the table has no `over` and one row with no `{}`.
With its `{page}` replaced, it loads without error:

```toml
# The settings of perfhistory (https://github.com/reidswanson/perfhistory); docs/spec.md there says what each one means.
# Replace the examples with this project's benchmarks.

page = "{page}"  # required

[[run]]                       # any number
command = "cargo bench --bench search -- --save-baseline {id}"

# [[run]]                       # gungraun writes its summary only when asked
# command = "cargo bench --bench counts -- --save-baseline={id} --save-summary=json"

[[source]]                    # one at least
reader = "criterion"          # "criterion", "gungraun" or "records"
path = "target/criterion"

# [[source]]
# reader = "gungraun"
# path = "target/gungraun/search/counts"
# key = "{function}/{id}/{group}"     # gungraun only; default "{function}/{id}"
# rename = [["/on_", "/"]]            # any reader; default none
# per_element = true                  # any reader; default true for criterion and gungraun, false for records

# [[source]]
# reader = "records"
# command = "cargo run --release -q --example memory"   # records only: a command or a path, either with {id}

[[table]]                     # one at least
id = "search"
show = true                   # default true
labels = ["Search"]           # default: none
columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "query/t4", label = ["threshold 4"] },
]

# [[block]]                     # any number
# id = "speedup"
# command = "python3 scripts/speedup_table.py"

# [[artifact]]                  # any number
# from = "target/benchmarks/bounds.tsv"
# to = "docs/dev/benchmarks/bounds.tsv"
```

`templates/page.md`:

```markdown
# Benchmarks

Status: **planned**: the first entry is not yet recorded.

## The benchmarks

What is measured, and by which harness.

## Inputs

What the benchmarks run on, and where it comes from.

## Reading the numbers

What each column means, and what a time is per.

## Machine

The machine the entries were measured on, and how a run is kept steady.

## Running them

`perfhistory run <id>` runs the benchmarks and saves them under an id, and `perfhistory record <id> "<what changed>"` records them here.
`perfhistory` is at <https://github.com/reidswanson/perfhistory>, where its specification says what each command does.

## Current results

<!-- perfhistory:begin entry -->

<!-- perfhistory:end entry -->

### search

<!-- perfhistory:begin search -->

<!-- perfhistory:end search -->

## History

Each entry of `history.csv`, newest first; why the numbers moved is written under the table.

<!-- perfhistory:begin entries -->

<!-- perfhistory:end entries -->
```

`templates/next.txt`:

```text
Next:
  1. In perfhistory.toml, replace the examples with this project's benchmarks.
  2. In {page}, write each section, with a region for each table.
  3. perfhistory run baseline, then perfhistory record baseline "The baseline".
  4. Tell the project's contributors: add to its CLAUDE.md or contributing page that a change
     which moves the numbers records an entry in the same commit.
```

### The skill

The repository's `skills/add-benchmarks/` is a Claude Code skill, `add-benchmarks`, used by linking its directory into `~/.claude/skills/`, for when a user asks to add benchmarks to a project or to track its benchmark results.
Its steps, in order:

1. It checks that `perfhistory` is installed.
2. It reads the project.
3. It asks the user which operations decide the project's speed or size, and on which inputs, proposing a list from the code.
4. It chooses the harness for the language: for Rust, criterion, with gungraun for counts where `valgrind` is there; for Python, pytest-benchmark, and for a whole command's time, hyperfine, each with a copy of its program of [Programs that print records](#programs-that-print-records); otherwise whatever the language has, printing records, with a file for each run named by `{id}`.
   A column computed from others, as a total or a share, is a [block](#blocks), or is dropped.
   Each run's files go in a directory that the project's `.gitignore` ignores.
5. It plans the work as the project's own workflow says.
6. It writes the benchmarks, on fixed inputs, keeping those the project has.
7. It runs `perfhistory init`, and writes the settings and the page, or adds the regions to a page that was there in place of its hand-written tables.
   To such a page it adds the template's sections "Machine" and "History", with the region `entries`, and the region `entry`, where it lacks them.
   Then it runs the benchmarks with `perfhistory run baseline`, and shows the tables with `perfhistory report --baseline baseline`.
8. It asks the user to name the machine in `PERFHISTORY_MACHINE`, and records the baseline with `perfhistory record baseline "The baseline"`.
   It changes the status line of a page that `init` wrote, which says the first entry is not yet recorded.
9. It adds to the project's conventions that `perfhistory run <id>` and then `perfhistory compare --baseline <id>`, under the id the change would be recorded as, say whether a change moved the numbers, and that a change which moved them records that run as an entry in the same commit.
   In a project that takes pull requests, the maintainer records the entry after the merge, on the machine the history names.
10. It adds too that `perfhistory page --check`, which compares no time, is run before a commit and in CI, in a job given no secret, since the check runs the project's blocks, and, with the user's agreement, adds the job to the project's CI where it has one.

## A worked example

A small project, set up as below, whose benchmarks have run under the baseline `first`.

### Its settings

```toml
page = "docs/benchmarks.md"
trends = "docs/trend"

[[run]]
command = "python3 -c \"import pathlib; pathlib.Path('ran-{id}').write_text('', encoding='utf-8')\""

[[source]]
reader = "criterion"
path = "target/criterion"

[[source]]
reader = "gungraun"
path = "target/gungraun"
key = "{function}/{id}/{group}"
rename = [["/on_", "/"]]

[[source]]
reader = "records"
path = "target/memory.tsv"

[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Instructions", metric = "instructions", format = "count" },
  { head = "Peak", metric = "peak_bytes" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
  { key = "query/top10/{}", label = ["`top(10)`"] },
]

[[table]]
id = "inputs"
show = false
rows = [{ key = "inputs/small" }]

[[block]]
id = "words"
command = "python3 words.py"

[[artifact]]
from = "target/bounds.tsv"
to = "docs/bounds.tsv"
```

So the history is `docs/history.csv`.

### What the harnesses left

criterion's files, each `benchmark.json` beside an `estimates.json`, under `target/criterion/`:

| Directory | `full_id` | `throughput` | `mean`: point, lower, upper | `slope` |
|---|---|---|---|---|
| `query/t4/small/first` | `query/t4/small` | `{"Elements": 16}` | 5376.0, 5280.0, 5488.0 | `null` |
| `query/t4/small/other` | `query/t4/small` | `{"Elements": 16}` | 4800.0, 4720.0, 4880.0 | `null` |
| `query/top10/small/first` | `query/top10/small` | `{"Elements": 16}` | 99999.0, 99999.0, 99999.0 | 21600.0, 21440.0, 21920.0 |
| `query/t4/large/first` | `query/t4/large` | `null` | 25100000.0, 24940000.0, 25300000.0 | absent |
| `extra/first` | `extra` | `null` | 1.0, 1.0, 1.0 | `null` |

gungraun's files, each `summary.json` of `version` `7` and `module_path` `counts`, under `target/gungraun/`:

| Directory | `function_name`, `id`, `group` | `baselines` | `Ir`, `LLhits`, `RamHits` |
|---|---|---|---|
| `on_small/query.t4` | `query`, `t4`, `on_small` | `["first", "first"]` | 32798080, 160, 16 |
| `on_large/query.t4` | `query`, `t4`, `on_large` | `[null, null]` | 123456789, 30, 5 |
| `on_small/query.missing` | `query`, `missing`, `on_small` | `["first", "first"]` | 1, 1, 1 |

`target/memory.tsv`, where `→` stands for one tab:

```text
# The peak, in bytes.
query/t4/small→peak_bytes→455000
query/t4/large→peak_bytes→999999→→

inputs/small→file→small.txt
inputs/small→words→1000
```

`target/bounds.tsv` is the one line `bound→1` and its `\n`.
`words.py` reads the records on its standard input and prints one line, `The small list has {n} words.`, with `{n}` the value of `words` of `inputs/small`.

The page, `docs/benchmarks.md`, before:

```markdown
# Benchmarks

Before.

<!-- perfhistory:begin search -->
<!-- perfhistory:end search -->

Between.

<!-- perfhistory:begin words -->

Stale text.

<!-- perfhistory:end words -->

After.
```

### What collecting gives

Collecting for the baseline `first` warns, in this order: `skipped extra: in no table`; `the counts of query/t4/large are not of the baseline first`; `skipped query/missing/small: in no table`.
The directory `other` is another baseline's, and gungraun's `query/missing/on_small` is `query/missing/small` after `rename`.

Its results, in order, each metric as `history_value` writes it with its interval:

| Section | Key | Metrics |
|---|---|---|
| `search` | `query/t4/small` | `time_ns` 336 (330, 343); `elements` 16; `instructions` 2049880; `l1_misses` 11; `ll_misses` 1; `peak_bytes` 455000 |
| `search` | `query/top10/small` | `time_ns` 1350 (1340, 1370); `elements` 16 |
| `search` | `query/t4/large` | `time_ns` 25100000 (24940000, 25300000); `instructions` 123456789; `l1_misses` 35; `ll_misses` 5; `peak_bytes` 999999 |
| `inputs` | `inputs/small` | `file` small.txt; `words` 1000 |

A time and the counts of a key with `elements` are divided by them: `5376.0` by 16 is 336, and `32798080` by 16 is 2049880.
The records source has `per_element` false by default, so `peak_bytes` is as it was written.
`query/top10/small` takes its `slope`, which its `estimates.json` has; `query/t4/large` has no elements, and is divided by nothing.

### The page afterwards

`perfhistory record first "The first entry" --date "2026-11-27 10:00" --machine box` writes `docs/history.csv` with the header and fifteen rows, of which the first two are:

```text
first,2026-11-27 10:00,box,The first entry,search,query/t4/small,time_ns,336,330,343
first,2026-11-27 10:00,box,The first entry,search,query/t4/small,elements,16,,
```

It copies `target/bounds.tsv` to `docs/bounds.tsv`, writes three trend images, and makes the page:

```markdown
# Benchmarks

Before.

<!-- perfhistory:begin search -->

| List | Search | Time | 95% interval | Instructions | Peak | Trend |
|---|---|---:|---:|---:|---:|---|
| `small` | threshold 4 | 336 ns | 330 ns–343 ns | 2,049,880 | 455 KB | ![trend](trend/query-t4-small.time_ns.svg) |
| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  | ![trend](trend/query-top10-small.time_ns.svg) |
| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB | ![trend](trend/query-t4-large.time_ns.svg) |

<!-- perfhistory:end search -->

Between.

<!-- perfhistory:begin words -->

The small list has 1000 words.

<!-- perfhistory:end words -->

After.
```

Each trend image is the one point's: `{line}` empty and the dot at `cx="77.0" cy="10.0"`.
`query/top10/large` has no result, so its row is not shown.
