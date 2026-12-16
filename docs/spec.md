# The specification

Status: **built**.

`perfhistory` records a project's benchmark results over time and shows them in its docs: a history of entries, the tables of a page, a trend image for each row, and charts.
A project keeps its own benchmarks, in whatever harness suits its language.
`perfhistory` reads what they produce, as the project's settings file, `perfhistory.toml`, tells it to; records it in the history under an id; and fills the page's tables from the history.
What the settings can't say, a program of the project's own says, in any language: a program that prints records feeds the history, and a program that reads records and prints Markdown fills a block of the page.

This page says what version 0.6.0 does, exactly.
The terms it uses:

- **A project:** a repository that uses `perfhistory`.
  Its **root** is the directory that holds its `perfhistory.toml`.
- **A line break:** a `\n` or a `\r`.
- **A key:** the name of one thing measured, as `query/t4/small`: any text with no tab and no line break.
- **A metric:** a named value of a key, as `time_ns`: a number, or a text, and for a number an optional interval, `low` and `high`.
- **A time:** a metric whose name ends with `_ns`, as a metric's default format takes it ([Formats](#formats)), and which is expected to come with an interval and its samples ([What a time comes with](#what-a-time-comes-with)).
- **A record:** one key, one metric and its value ([Records](#records)).
- **A result:** a key with all its metrics, under the table that lists it.
- **An entry:** the results recorded under one id, with a date, a machine and a line of text ([The history](#the-history)).
- **A baseline:** the name a harness saved a run under.
  An entry's id is its baseline's name.

## A project's files

Every path of the settings is relative to the root, with `/` between its parts.

| File | Where | What it holds | Read by | Written by |
|---|---|---|---|---|
| The settings | `perfhistory.toml` in the root | the run commands, the sources, the tables, the charts, the blocks, the artifacts and the paths below ([The settings](#the-settings)) | every command; `init` only when it is there and `--page` is not given | `init`, only when it is not there |
| A source's results | its `path`, or what its `command` prints | what a harness measured ([The readers](#the-readers)) | `report`, `record`, `compare --baseline`, `noise` | the harness, which `run` runs, and `noise` with no `ID` |
| The history | `history`; by default `history.csv` beside the page | every entry, a row for each metric ([The history](#the-history)) | `report`, `record`, `page`, `compare`, `rename` | `record` and `rename` |
| The page | `page` | the project's Markdown, with regions that `perfhistory` fills ([The page](#the-page)) | `record`, `page`, `rename` | `record`, `page` and `rename`, only when filling changes it; `init`, from its template, only when it is not there |
| The images | under `images`; by default the directory `images` beside the page | the trend images, one for each key and metric that a `trend` column shows ([The trends](#the-trends)), and the chart images, one for each chart with a point ([Charts](#charts)) | `page --check` | `record`, `page` and `rename` |
| An artifact | its `to` | a copy of its `from` ([The history](#the-history)) | whatever program of the project reads it, such as a block's | `record` |
| The explorer | `explorer`; none by default, and then `perfhistory explorer` is an error | every view of the history along the entries, in one HTML file ([The explorer](#the-explorer)) | none | `explorer` |

`page --check` reads the page, the trend images and the chart images, and writes nothing.
`report` reads the history for its trend cells only.

In a message, and in `PERFHISTORY_HISTORY` ([Blocks](#blocks)), the page, the history, the explorer and a trend image are named by their paths relative to the root, with `/` between their parts: `page`, `history` and `explorer` as the settings give them, the history's default as `history.csv` joined to the page's directory, and a trend image as [The trends](#the-trends) names it.
A chart image is named in a message by its path relative to the root, as a trend image is.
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
images = "docs/dev/benchmarks/images"        # default: the directory images beside the page
explorer = "target/benchmarks/index.html"    # default: none
noise = { time_ns = 3 }                      # default: none; how far a metric of any key differs between two runs of the same code, in percent
witness = { time_ns = "instructions" }       # default: none; for a metric, the metric of the same key that vouches for its change
unaffected = ["docs/**", "parser/**"]        # default: none; the files that can't move the benchmarks
affected = ["parser/tables/**"]              # default: none; the files of unaffected that can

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
min_samples = 10                    # any reader; default 10; 1 asks nothing of the source's times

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
  { key = "query/top10/{}", label = ["top 10"], noise = { time_ns = 9 } },   # noise's default: its table's; of every key the row stands for
]
noise = { time_ns = 6 }       # default: the top level's; of every key the table stands for

[[chart]]                     # any number
id = "search_times"
table = "search"              # a table's id
metric = "time_ns"            # or a list of one to three, each drawn with a dash of its own
x = "entries"                 # "entries" or "over"; default "entries"
keys = ["query/t4/small"]     # default: every label of the table; along over, as "query/t4/*"
panels = "rows"               # "rows", "columns", "over" or "metrics"; default: one panel
share_y = false               # default true; only with panels of rows, columns or over
last = 30                     # default: every entry; only with x = "entries"
relative = false              # default false; only with x = "entries"
x_scale = "log"               # "linear" or "log"; default: evenly spaced texts; only with x = "over"
unit = "us"                   # default: chosen by the values' size
y_scale = "linear"            # "linear" or "log"; default "linear"
band = [100, 500]             # default: none; or a pair for each label, as below
warn = "above"                # "outside", "above", "below" or "none"; default "outside"; only with band

[[block]]                     # any number
id = "speedup"
command = "python3 scripts/speedup_table.py"

[[artifact]]                  # any number
from = "target/benchmarks/bounds.tsv"
to = "docs/dev/benchmarks/bounds.tsv"
```

The example holds every key of a chart for its comments, and so does not load as it stands: `x_scale` is refused beside `x = "entries"`.

A chart's `band` that is a pair is the band of every label of the chart.
One that is a TOML table gives a pair to each label it names, and none to the others; it is written in the chart's line, as `band = { "query/t4/small" = [100, 500] }`, or as a table of the chart:

```toml
[chart.band]
"query/t4/small" = [100, 500]
"query/top10/small" = [20, 100]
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

- A TOML key of the example whose comment gives no default is required: `page`, a run's `command`, a source's `reader`, a table's `id`, a column's `head` and `metric`, a row's `key`, a chart's `id`, `table` and `metric`, a block's `id` and `command`, and an artifact's `from` and `to`; and a row's `label` when its table has `labels`.
  Those that the rules below require of some parts only are said there.
- An `id` matches `[a-z0-9_]+`, and no two of the tables, the charts and the blocks share one.
  None is `entry` or `entries`, which are regions of `perfhistory`'s own ([The page](#the-page)).
- A `command` is split into arguments as a POSIX shell would, with `shlex.split`, and run with no shell; it is not empty.
  `{id}` stands for an entry's id in a `run` command ([The command](#the-command)), and for the baseline in a records source's `path` and `command` ([The readers](#the-readers)); a block's command is run as it is written.
  So the file is trusted as the project's build file is: whoever runs `perfhistory` in a project runs what its `perfhistory.toml` names.
- A criterion or gungraun source has a `path` and no `command`; a records source has exactly one of the two.
- A source's `key` is given only for gungraun, and is a template whose fields are `{function}`, `{id}`, `{group}` and `{module}`, each such a name between `{` and `}`: it holds no other `{` or `}`, so that `{name}`, `{function:>3}` and `{{` are none.
- A source's `min_samples`, of any reader, is a TOML integer above 0, and 10 when it is not given; `true` is none ([What a time comes with](#what-a-time-comes-with)).
- A table is a **pivot** table when a column of it has a `key`, and then every column of it has one; any other table is a **plain** one.
  A hidden table, which has no columns, is plain.
- A plain table has one row at least; a pivot table may have none, and is then shown as one row for each text of `over`, or as one row.
  A pivot table with no rows has no `labels`, since no row of it has a `label` to put under them.
- An `over`, when given, has one text at least.
- A row's `key`, a column's `metric` and `key`, a source's `path`, an artifact's `from` and `to`, and `page`, `history`, `images` and `explorer` are each not empty, and neither is any text of `over`.
  A row's `key` and a column's `key` hold no tab and no line break, which no key has.
  They hold no `*` either, and neither does a text of `over`: a chart's label shows a key's `over` text as `*` ([The labels](#the-labels)), so a `*` of the key's own would make one label stand for two keys.
- In a pivot table, a column's `key` holds `{}` exactly once when the table has `over`, and none otherwise; and `{row}` exactly once when the table has `rows`, and none otherwise.
  In a pivot table, a row's `key` is the text put in place of `{row}`: it is not empty, and holds no `{}`.
  So a row of a pivot table stands for one key for each column, and two columns of it may show the same key, as a time and its trend do.
- A column's `unit` is given only beside a `format` of `duration`, `bytes` or `interval`: one of `s`, `ms`, `us` and `ns` for the first, of `GB`, `MB`, `KB` and `B` for the second, and of those eight for the third.
- An `over_head`, a column's `head`, and each text of `labels`, of a row's `label` and of `over` holds no `|`, which would end its cell.
  A text of `over` holds no backtick either, since it is shown in a code span.
  Each of them holds no tab and no line break: a line break would end its row, and a text of `over` is put into a key, which has neither.
- Each pair of `rename` is two texts, the first a regular expression that `re.compile` takes and the second a replacement that `re.sub` takes for it: `\1` and `\g<name>` ask for a group the expression must have.
- `page`, `history`, `images`, an artifact's `to` and `explorer`, which `perfhistory` writes, are paths below the root: relative, with no `\`, no `:` and no part that is `..`.
  The `:` is refused on every platform, since on Windows it names a drive, as in `C:/docs`, and no Windows file name holds one.
  `page`, `history`, an artifact's `to` and `explorer` are files, so none is the root itself: a path that `posixpath.normpath` gives as `.`, as `.` and `./` are, is not below the root; `images`, a directory, may be `.`.
- The **places** are the paths that a command writes or must leave as they are, in this order: `perfhistory.toml`; `page`; `history`; each artifact's `to`; `explorer`, when it is given; and `images`.
  `page`, `history`, an artifact's `to` and `explorer` are files that `perfhistory` writes whole, each beside itself as `{name}.tmp` and then moved over itself ([Writing](#writing)): such a file's **`.tmp` file** is its path with `.tmp` after it.
  `images` is a directory, into which the trend images and the chart images are written.
  No place is another, or another's `.tmp` file, or inside either: one write would replace the other's file, or would need a directory where the other's file stands, so that an artifact's `to` of `docs/history.csv/x` would make the history a directory, and no command could read it again.
  A path is **inside** another when it is below it, and every path but `.` is inside `.`.
  One thing is allowed: `page`, `history` and `perfhistory.toml` may be inside `images`, as `docs/benchmarks.md` is when `images` is `docs`, where none is an **image's path** or inside one.
  An image's path is a file of `images` itself, and not of a directory below it, whose name ends with `.svg`: an image of that name would replace the file, or would be written where its directory stands.
  An artifact's `to` and `explorer` are nowhere inside `images`, even where neither is an image's path: `images` holds what `perfhistory` draws, and a file copied or written there is refused.
  A trend image and a chart image never share a name: a trend image's name is `{slug}.{metric}.svg`, which has a `.` before its `.svg`, and a chart image's is `{id}.svg`, whose id has none.
  Each path is compared as `posixpath.normpath` gives it and with its case folded by `str.casefold`, so that `docs/./x`, `docs//x` and `Docs/X` are `docs/x`: the usual file systems of macOS and Windows take two names that differ only in case for one file.
  `history` and `images` are their defaults when the file gives none.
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
- A chart's `table` is the id of a table of the file, shown or hidden.
- A chart's `metric` is a text that is not empty, or a list of one to three such texts, of which one given twice counts once.
  A repeat is dropped where it stands before the texts are counted, so `["time_ns", "cpu_ns", "time_ns", "wall_ns"]` is the three metrics `time_ns`, `cpu_ns` and `wall_ns`.
  With more than one they share a y-axis, unless the chart's `panels` is `metrics`, so they are of one kind: every name ends with `_ns`, or every name ends with `_bytes`, or none ends with either.
  With `panels` of `metrics` each metric has a panel and a y-axis of its own, and they may be of any kinds.
- A chart's `x` is `entries` or `over`, and is `over` only when its table has `over`.
- A chart's `keys` is a list of one text at least, each a label that its table has along the chart's `x` ([The labels](#the-labels)): along the entries a key that a row of the table stands for, and along `over` a label as it is written there, `query/t4/*`.
  A label given twice counts once.
- A chart's `panels` is `rows`, `columns`, `over` or `metrics`: a dimension that its table has and that is not the chart's `x`, or the metrics, which every chart has.
  `rows` is of a plain table, or of a pivot table with rows; `columns` is of a pivot table; `over` is of a table with `over`, in a chart whose `x` is `entries`; and `metrics` is of any table, along either `x`.
- A chart's `share_y`, given only with `panels` of `rows`, `columns` or `over`, is `true` or `false`.
  With `panels` of `metrics` each panel has its own y-axis, and the chart loads with `share_y` false.
- A chart of more than one metric, whose `panels` is not `metrics`, has six lines at most, since a line's color is then all that tells it from another: the lines that its table has along its `x`, with its `keys` and its `panels` ([The panels and the lines](#the-panels-and-the-lines)).
- A chart's `last`, given only when its `x` is `entries`, is a TOML integer above 0; `true` is none.
- A chart's `relative`, given only when its `x` is `entries`, is `true` or `false`.
- A chart's `x_scale`, given only when its `x` is `over`, is `linear` or `log`.
  Every `over` text of its table is then a number: it matches the pattern of a number of [Records](#records), whatever its count of digits, and Python's `float` of it is finite.
  The numbers increase, each one's `float` greater than the one before it, since a line joins its points in the texts' order.
  With an `x_scale` of `log`, each of those numbers is above 0.
- A chart's `unit` is one of `s`, `ms`, `us`, `ns`, `GB`, `MB`, `KB` and `B`, and is not given when `relative` is `true` or `panels` is `metrics`, whose panels each choose their own.
- A chart's `y_scale` is `linear` or `log`, and `linear` when it is not given.
- A chart's `band` is a pair, or a TOML table of one label at least with a pair for each; it is not given when `relative` is `true` or `panels` is `metrics`, since a pair is in one metric's unit.
  A pair is a list of two numbers, the first's `float` not greater than the second's, and both above 0 when `y_scale` is `log`.
  A pair of two equal numbers is a **reference line**: it is drawn as a line, and `record` warns of nothing against it ([The command](#the-command)).
  A number is a TOML integer or float whose Python `float` is finite; `true` is none, and neither is an integer too large for a `float`, as a 1 followed by 400 zeros.
  Each label of a `band` that is a table is one that the chart keeps: a label that its table has along the chart's `x`, and one of its `keys` when it has them.
  A chart's `warn`, given only beside a `band`, is `outside`, `above`, `below` or `none`, and `outside` when it is not given: the side of a band on which `record` warns of a point ([The command](#the-command)).
  It changes nothing that is drawn, and is no part of the chart's model ([The model](#the-model)), so giving it or changing it makes no image stale.
- A **noise table** is a TOML table that gives a number to a metric's name: the metric's noise, in percent, which is how far its value differs between two runs of the same code on the project's machine ([What a time comes with](#what-a-time-comes-with), [Comparing](#comparing)).
  The number is a TOML integer or float whose Python `float` is finite and above 0; `true` is none, and neither is an integer too large for a `float`.
  A name is any text, and one that no metric has changes nothing; a table with no name is as none.
- The top level's `noise`, a table's `noise` and a row's `noise` are each a noise table, and each may be absent; a hidden table and its rows may have one.
  **A key's noise** for a metric is the number that its row's `noise` gives the metric's name; or else the number that its table's gives it; or else the number that the top level's gives it; and the key has no noise for a metric that none of the three names.
  So a row that states `time_ns` alone keeps its table's noise for every other metric.
  A key's row is the row that stands for it, and its table that row's, or, in a pivot table with no rows, the table whose column stands for it: no two rows of the file stand for one key.
  A key that no table of the file stands for, as an older entry's may be, has the top level's noise alone.
- `witness` is a TOML table that gives a metric's name to a metric's name: for a metric, its **witness**, the metric of the same key that says whether a change of the first is one of the code measured, as a count of instructions does of a time ([Comparing](#comparing)).
  A witness is a text that is not empty, and not the metric's own name.
  A name is any text, and one that no metric has changes nothing; a table with no name is as none.
- `unaffected` and `affected` are each a list of **path patterns**, which may be empty ([Whether a run is needed](#whether-a-run-is-needed)).
  `affected` is given only beside `unaffected`.
  A path pattern is a text of parts with `/` between them, none of which is empty or `.`, so that it neither starts nor ends with a `/`; and `**` stands in it only as a whole part.
- Nothing in the file has a TOML key that [The settings](#the-settings) does not name: the top level, and each run, source, table, column, row, chart, block and artifact.

### The errors

Each is `perfhistory.toml: {problem}`, where `{where}` names the place as `table[0].rows[1].key` or `chart[0].band`, counting from 0; the pair of a label in a chart's `band` is named as `chart[0].band["query/t4/small"]`, the label as it is written, between `["` and `"]`:

| Condition | `{problem}` |
|---|---|
| the file is not TOML, or is not UTF-8, which TOML must be | the parser's message, or for a file that is not UTF-8 the decoder's |
| a TOML key that is not known | `unknown key {where}` |
| `trends` at the top level | `trends is named images since 0.2.0` |
| a required TOML key is absent, or a list that must have one item at least has none | `{where} is missing` |
| a value of the wrong type, or not one of those allowed | `{where} must be {what}` |
| a TOML key given where a rule forbids it | `{where} is not allowed here` |
| a column with no `key` in a pivot table | `{where} is missing`, for the first such column |
| an id that is `entry` or `entries` | `{where} is a region of perfhistory's own` |
| an id used twice | `the id {id} is used twice` |
| a chart's `table` that is no table's id | `{where} must be a table's id` |
| a chart's `metric` that is a list, and not one of one to three texts that are not empty | `{where} must be a list of one to three texts that are not empty` |
| a chart's `metric` whose names are of two kinds, in a chart whose `panels` is not `metrics` | `{where} must be metrics of one unit` |
| a chart's `metric` of more than one, in a chart of more than six lines whose `panels` is not `metrics` | `{where} must be one metric, since the chart has {n} lines`, `{n}` being their number |
| a chart's `x` that is neither value | `{where} must be one of entries, over` |
| a chart's `x` that is `over`, of a table with no `over` | `{where} must be entries, since the table {table} has no over` |
| a chart's `keys` that is empty | `{where} is missing` |
| a chart's `keys`, along the entries, with a text that is no key of its table | `{where} must be keys of the table {table}` |
| a chart's `keys`, along `over`, with a text that is no label of its table | `{where} must be keys of the table {table}, with * for its over text` |
| a chart's `panels` that is none of the four | `{where} must be one of rows, columns, over, metrics` |
| a chart's `panels` that is `over`, with its `x` `over` | `{where} must be rows or columns, since the chart's x is over` |
| a chart's `panels` that is `rows`, of a pivot table with no rows | `{where} must not be rows, since the table {table} has no rows` |
| a chart's `panels` that is `columns`, of a plain table | `{where} must not be columns, since the table {table} is not a pivot table` |
| a chart's `panels` that is `over`, of a table with no `over` | `{where} must not be over, since the table {table} has no over` |
| a chart's `share_y` without `panels`, or with `panels` `metrics`; its `last` or `relative` with its `x` `over`; its `x_scale` with its `x` `entries`; its `unit` or `band` with `relative` `true`, or with `panels` `metrics` | `{where} is not allowed here` |
| a chart's `last` that is no integer above 0 | `{where} must be a whole number above 0` |
| a chart's `x_scale` or `y_scale` that is neither value | `{where} must be one of linear, log` |
| a chart's `x_scale`, of a table with an `over` text that is no number | `{where} needs every over text of the table {table} to be a number` |
| a chart's `x_scale`, of a table whose `over` texts are numbers that do not increase | `{where} needs the over texts of the table {table} to increase` |
| a chart's `x_scale` that is `log`, of a table with an `over` text not above 0 | `{where} is log, and the over text {text} of the table {table} is not above 0`, for the first such text |
| a chart's `unit` that is none of the eight | `{where} must be one of s, ms, us, ns, GB, MB, KB, B` |
| a chart's `band` that is neither a list nor a table; or a pair, the chart's or a label's, that is not two numbers, or whose first is the greater | `{where} must be two numbers, the first not the greater` |
| a pair, the chart's or a label's, with a number not above 0, with a `y_scale` of `log` | `{where} must be two numbers above 0` |
| a chart's `band` that is a table with no label | `{where} is missing` |
| a chart's `band` with a label that is none of its table's, along the entries and along `over` | the two messages of `keys`, with `{where}` the `band` |
| a chart's `band` with a label that is not one of its `keys` | `{where} must be among the chart's keys` |
| a chart's `warn` that is none of the four | `{where} must be one of outside, above, below, none` |
| a chart's `warn` without a `band` | `{where} is not allowed here` |
| a `noise` that is no table, the top level's, a table's or a row's | `{where} must be a table of a number for each metric` |
| a noise that is no number above 0 | `{where}["{metric}"] must be a number above 0`, the name as it is written, between `["` and `"]` |
| a `witness` that is no table | `{where} must be a table of a metric for each metric` |
| a witness that is no text, or is empty | `{where}["{metric}"] must be a text that is not empty`, the name as it is written, between `["` and `"]` |
| a witness that is the metric's own name | `{where}["{metric}"] must be another metric` |
| an `unaffected` or an `affected` that is no list of path patterns | `{where} must be a list of path patterns` |
| an `affected` without `unaffected` | `{where} is not allowed here` |
| a source's `min_samples` that is no integer above 0 | `{where} must be a whole number above 0` |
| a key in two rows | `the key {key} is in two rows` |
| two keys of one slug | `the keys {key} and {other} share the trend image name {slug}`, the two in the order their rows are shown in |
| two places that are one path | `{place} is the same path as {other}`, `{place}` being the later of the two in the places' order |
| a place that is a file's `.tmp` file | `{place} is the same path as the .tmp file of {file}` |
| a place inside another | `{inner} is inside {outer}` |
| a place inside a file's `.tmp` file | `{inner} is inside the .tmp file of {file}` |
| `page` or `history` that is an image's path | `{where} is an image's path` |
| `page` or `history` that is inside an image's path | `{where} is inside an image's path` |

`{where}` of a noise table is `noise` for the top level's, as `table[0].noise` for a table's and as `table[0].rows[1].noise` for a row's, so the top level's two messages are `noise must be a table of a number for each metric` and `noise["{metric}"] must be a number above 0`.

A chart's other faults have the messages that this table gives their kind: `chart[0].id is missing`, `chart[0].id must be letters a to z, digits and _`, `chart[0].id is a region of perfhistory's own`, `the id {id} is used twice`, `chart[0].metric must be a text that is not empty`, for a `metric` that is no list, `chart[0].keys must be a list of texts`, `chart[0].share_y must be true or false`, `chart[0].relative must be true or false` and `unknown key chart[0].colour`; and so do those of `explorer`, as `explorer must be a path below the root`, and of the places, as `explorer is inside images`.
A TOML key of a chart whose fault has a row of its own in the table above reports that row's message whatever its value, one that is not a text included, as `metric`'s does, and the rule of two faults below does not apply to it: `x = 1` is `chart[0].x must be one of entries, over`, and `table = 1` is `chart[0].table must be a table's id`.
A chart's `id` is as a table's, so `id = 1` is `chart[0].id must be a text`.

A place of [The rules](#the-rules) is named `perfhistory.toml`, `page`, `history`, `artifact[0].to`, counting from 0, `explorer` or `images`.
`{what}` is, by the kind of value: `a text`, `a text that is not empty`, `true or false`, `a list of texts`, `a list of texts that are not empty`, `a list of tables`, `a list of pairs of texts`, `a regular expression`, `a replacement its expression takes`, `one of {values}` with the values in the order this page lists them and `, ` between them (the readers as the example's comment gives them, the formats as [Formats](#formats) gives them, and the units as [The rules](#the-rules) gives them), `letters a to z, digits and _`, `letters, digits and _`, `a command`, `a key with no tab and no line break`, `a key with no "*"`, `a key with "{}" once`, `a key with no "{}"`, `a key with "{row}" once`, `a key with no "{row}"`, `a list of {n} texts`, `a template of {function}, {id}, {group} and {module}`, `a text with no "|"`, `a list of texts with no "|"`, `a list of texts with no "|" and no backtick`, `a text with no tab and no line break`, `a list of texts with no tab and no line break`, `a list of texts with no "*"`, `a path below the root`, `a key with a letter or a digit`, `a table's id`, `a list of one to three texts that are not empty`, `metrics of one unit`, `one of entries, over`, `one of rows, columns, over, metrics`, `one of linear, log`, `one of outside, above, below, none`, `a whole number above 0`, `two numbers, the first not the greater`, `two numbers above 0`, `a table of a number for each metric`, `a number above 0`, `a table of a metric for each metric`, `another metric`, `a list of path patterns`.
Of two faults in one value, the one this list names first is reported.
The first error found is the one reported, the parts checked in the order of the example of [The settings](#the-settings), whatever their order in the file.
In each part of the file (the top level, and each run, source, table, column, row, chart, block and artifact), a TOML key that is not known is looked for before anything else of that part, and the first of them in the file's order is the one reported.
A `trends` at the top level is looked for as a TOML key that is not known is, and reported if it is the first of them in the file's order.
`noise` is checked after `explorer` and before the runs: its being a table, and then each name's number, in the file's order.
`witness` is checked after the top level's `noise`: its being a table, and then each name's witness, in the file's order, its being a text that is not empty and then its being another metric.
`unaffected` is checked after `witness`, and `affected` after `unaffected`: its being a list of path patterns, and then its being allowed.
A row's `noise` is checked after its `label`, and a table's `noise` after its rows: its being a table, and then each name's number, in the file's order.
A source's `min_samples` is checked after its `per_element` and before its `command`.

The charts are checked after the tables and before the blocks, each chart whole before the next: a TOML key of it that is not known before anything else of it, and then its TOML keys in the order of the example.

- Of one key, its value is checked first, then its being allowed beside the keys before it, and then what it must be against the chart's table.
  A key that is itself at fault is reported there, so nothing after it is checked against it.
- A chart's `table` names the first table of the file with that id; two tables of one id are a condition of the whole file, reported after the charts.
- What a key waits for is checked at the later key of the two:
  - at `x`: its being `over` of a table with no `over`;
  - at `keys`: each being a label of the table along the `x`;
  - at `panels`, given or not: its value; its being `over` beside an `x` of `over`; its being a dimension that the table has; then, unless it is `metrics`, the kinds of the chart's metrics, and then the number of its lines, both reported with `{where}` the chart's `metric`;
  - at `x_scale`: the table's `over` texts being numbers, then their increasing, then, with `log`, their being above 0;
  - at `band`, which is after `y_scale`: its value, checked before its being allowed, is its being a pair or a table and, when it is a pair, its two numbers and their order; after its being allowed, a pair's being above 0; of a table, its having a label, and then each label in the file's order, its pair first, then its being a label of the chart's table, then its being among the chart's `keys`.
- A chart's `warn` is checked after its `band`: its value, and then its being allowed.

The conditions of the whole file are looked for last, in the order of the table above: an id used twice, a table's, a chart's or a block's; a key in two rows; two keys of one slug; and then the paths.
The places are looked at in their order, from the second, each against every place before it, in their order, and the first fault found is reported.
Of a place and one before it, the faults are looked for in this order: the two being one path; the later being the earlier's `.tmp` file, and then the earlier being the later's; the later being inside the earlier, and then the earlier inside the later, where that is a fault, or else the earlier being an image's path, and then inside one; the later being inside the earlier's `.tmp` file, and then the earlier inside the later's.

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
- Beside a result's `estimates.json`, criterion writes `sample.json`, which holds each sample it took.
  The **samples** are the number of items of the `iters` of the file `sample.json` beside the result's `benchmark.json`, when the file is there; a result has none otherwise, with no error.
- The metrics, in order: `time_ns`, the estimate's `point_estimate` with `confidence_interval.lower_bound` and `upper_bound` as its interval, as criterion gives them, for one iteration; then `elements`, when the result has them; then `throughput_bytes`, when it has bytes; then `samples`, when it has them, an `int`.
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
Each takes one argument, a JSON file, and prints a records text to standard output: for each result in the file's order, a record of its `time_ns` and then one of its `samples`.
Every time is in seconds multiplied by 1e9 and written by Python's `.0f` format, and `samples` is written as an `int`.

| Program | The file | The key | `time_ns` | `samples` |
|---|---|---|---|---|
| `hyperfine_records.py` | what `hyperfine --export-json` writes | each of `results`: its `command`, which is its name when it was given one | its `mean`, with its `stddev` | the number of its `times` |
| `pytest_benchmark_records.py` | what `pytest --benchmark-json` writes | each of `benchmarks`: its `name`, which has no module, so that two files' tests of one name need its `fullname` instead | its `stats.mean`, with its `stats.stddev` | its `stats.rounds` |

A project uses one as a source's command, with a file for each run:

```toml
[[run]]
command = "mkdir -p target"

[[run]]
command = "hyperfine --export-json target/bench-{id}.json 'my-tool input.txt'"

[[source]]
reader = "records"
command = "python3 scripts/hyperfine_records.py target/bench-{id}.json"
```

The first `run` makes the directory, since neither hyperfine nor pytest-benchmark makes that of the file it writes, and a directory that `.gitignore` ignores is not in a new clone.

The interval of a time is a 95% confidence interval of the mean, as criterion's is: with `n` samples, `low` and `high` are the mean less and plus `1.96 * stddev / sqrt(n)`, each made nanoseconds after that.
A result of fewer than two samples, or whose standard deviation is `null`, as hyperfine writes for one run, has no interval: its `time_ns` line has three fields.
1.96 is the normal distribution's, which is a little narrow for few samples: about an eighth at ten.

## Collecting

Collecting reads every source for a baseline and gives the results to record.

1. Each source is read, in the settings' order.
2. As each source is read, a key of it that no row of any table stands for is dropped, with the warning `skipped {key}: in no table`, after the reader's own warnings for that source.
3. Once every source is read, the records kept are checked:
   - The same metric of the same key from two sources is the error `two sources give {metric} of {key}`, `elements` among them.
   - Every `elements` is a number above 0, whether or not anything is divided by it: one that is a text, or a number that is not above 0, is the error `{key}: elements must be a number above 0`.
   - Every `samples` is a whole number above 0: an `int`, as [Records](#records) reads one, that is above 0.
     A text, a number with a `.` or an exponent, or a number that is not above 0 is the error `{key}: samples must be a whole number above 0`.
   - A value, a `low` or a `high` that is not finite, as a harness's `NaN` is, or that is an `int` too large for a `float`, as a harness's JSON may hold, is the error `{key}: {metric} is not a finite number`: it would be read back from the history as a text.
4. In a source with `per_element` true, every metric of a key that has `elements`, except `elements` itself and `samples`, which is a count of the key's and not of an element's, is divided by them, its interval too: the `elements` that any source gave for that key, a criterion one or a records one, wherever that source stands in the settings.
   A text among the metrics to divide is the error `{key}: {metric} is text and can't be divided`, and a divided metric has no `text`.
   A divided value, `low` or `high` that is not finite, as a number near the largest `float` divided by `elements` below 1 is, is the error `{key}: {metric} is not a finite number`, as in step 3.
   A key to which no source gave `elements` is left as it is, texts and all, each metric with the `text` it had.
5. The results are in the order of the tables, and in each the order its rows are shown in ([The tables](#the-tables)), the keys of a pivot table's row in its columns' order, each once; a key no source gave has no result.
   A result's metrics are in the order of the sources, and in each the reader's order.
6. Once the results are made, and only when no step before found an error, the measurements are looked at, and warned of, as [What a time comes with](#what-a-time-comes-with) says, after every other warning of collecting.

Step 3 takes the keys in step 5's order, and each key's records in the order of the sources and, in each, the reader's; it makes a record's four checks in the order they are listed, and the first error it finds is the one reported.
Step 4 takes the keys and each key's metrics in the same order, and the first error it finds is the one reported.

So `report`, `record` and `compare --baseline`, which collect, each warn of the measurements; `record`'s own warnings come after them.
`noise` collects too, and warns of them, but for an interval wider than a noise ([Measuring the noise](#measuring-the-noise)).
Everywhere else `samples` is a metric as any other: the history records it, a column may show it, and the explorer has a view of it.

A result's **section** is the id of the table that lists its key.

### What a time comes with

A good measurement of a time is an estimate of many samples that says how sure it is, so a time is expected to come with an interval, and its key with `samples`: the number of measurements the key's times were estimated from.
A source says how many it asks for in its `min_samples`, ten unless given; a source with `min_samples = 1` asks nothing of its times, since one measurement has no interval.
`perfhistory` measures nothing, so it can't make a benchmark a good one: it says what a good measurement comes with, and warns of what it was not given.

Each record of the results is looked at for these **problems**, a record being a key's metric with the source that gave it:

| The record | Its problem | `{problem}` |
|---|---|---|
| a time that is a number, of a source whose `min_samples` is above 1 | it has no `low` and `high` | `no interval` |
| the same | its key has no `samples`, from any source | `no samples` |
| the same | its key's `samples` is below the source's `min_samples` | `fewer than {min_samples} samples` |
| a metric, a time or not, that is a number other than 0, with a `low` and a `high`, for which its key has a noise ([The rules](#the-rules)) | `(high - low) * 50 > noise * abs(value)`: its interval reaches further to either side than its noise | `an interval wider than the noise of {noise}%` |

`{noise}` is the number as `history_value` writes it: `3` for 3 and for 3.0, and `2.5`.
The comparison is made in Python's `float`s, after the value, its `low` and its `high` are scaled by the power of two that brings the largest of them in magnitude to between 0.5 and 1, the exponent that `math.frexp` gives, so that neither side overflows to `inf`, and no value within `2.0 ** 1021` of the largest falls below the least normal `float`: an interval of exactly the noise in its decimals is not wider than it only when the two sides are equal in `float`s.
The numbers are those of the results, after step 4, which changes no share: a value and its interval are divided by the same `elements`.

The records with one problem of one metric, which is the same `{problem}` text, are warned of once:

```text
{metric}: {problem} for {key}
{metric}: {problem} for {key} and {n} more
```

`{key}` is that of the first such record, and the second form is for `n` others, one or more.
The records are taken in the order of the results, and each result's metrics in theirs.
The warnings are in the order of the rows of the table of problems above, and those of one row in the order in which the first record of each is met.
A problem's text holds its noise, so the keys of two noises, as two tables' may be, are warned of apart, each warning in the place of its first record.

A project makes each go away by what it measures, or by saying what it expects: more runs, a records program that prints an interval and `samples`, a quieter machine, or a `min_samples` or a `noise` that says what its harness and its machine can give.
What no data shows, a warm-up and a steady machine, the skill `add-benchmarks` and the page's template ask for ([Starting a project](#starting-a-project)).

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
  Where a `run` command gives `{id}` to gungraun's `--save-baseline`, a run's id holds only the letters `A` to `Z` and `a` to `z`, the digits and `_`: gungraun refuses any other character, and the command fails.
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
`record` looks for it earlier, once the page is checked and before the charts' check and its warnings ([The command](#the-command)), so that a run with no result is not reported as a chart's fault, such as a stale chart's need of matplotlib.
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
- The page has exactly one region for each shown table, each chart and each block, and no other but `perfhistory`'s own, `entry` and `entries`, each of which it may have once.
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
| an id that is no table's, block's or chart's, nor `perfhistory`'s own | `{page}:{line}: no table, block or chart has the id {id}` |
| an id that is a hidden table's | `{page}:{line}: the table {id} is hidden, and has no region` |
| an id with two regions | `{page}:{line}: a second region for {id}` |
| a shown table, chart or block with no region | `{page}: no region for {id}` |

The errors are found by reading the page's lines in order, `{line}` counting from 1, and the first found is the one reported:

- **A begin line while no region is open:** an id that is no table's, block's or chart's, nor `perfhistory`'s own, is the fourth row's error, a hidden table's is the fifth's, and an id that has had a region already is the sixth's; otherwise the region opens.
- **A begin line while a region is open,** or the page's end while one is: the open region is not closed, and `{line}` is the line of its begin.
- **An end line:** it closes the open region when that has its id; otherwise no region of its id is open.
- **After the last line:** `no region for {id}`, for the first shown table that has none, or else the first such chart, or else the first such block, each in the settings' order.

Filling the page looks for its errors in this one order, in every command that fills it, and reports the first it finds: the page is read first, with the errors above; then each shown table is drawn, in the settings' order, with the error of [Formats](#formats) of a text under a numeric format; then the charts are checked ([The image](#the-image)); then each block is run, in the settings' order, with its errors ([Blocks](#blocks)).
So a page that can't be filled is reported before any block runs.
Nothing is written before the last block has run, so a chart that can't be drawn leaves the page as it was.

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
It runs no block, and does not look at the charts' models, but for their regions: `record` checks the charts apart ([The command](#the-command)).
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

For each column of a shown table whose format is `trend`, and each key it shows ([The rules](#the-rules)), the trend of that column's metric is written to `{images}/{slug(key)}.{metric}.svg`, when the history has a point for it.
The column's cell is `![trend]({link})`, the link being the file's path relative to the page's directory, with `/` between its parts; and the empty text when the history has no point.
An image that two columns show, of one key and one metric, is written once.
The images' directory is made with its parents when an image is written to it and it is not there, so a history with no point makes none.

The **stale** trends are the paths of each of those images that is not there, or is not what would be written, sorted and each once; finding them writes nothing.
A key and metric with no point has no image, and so none that is stale.

## Charts

A chart is a `[[chart]]` of the settings ([The settings](#the-settings)): a table's metrics, drawn as an image in the page.
matplotlib draws it, which the extra `perfhistory[charts]` installs with plotly; without the extra, everything works but drawing a chart and writing the explorer, and `page --check` checks the charts too.

### The view

A table has three **dimensions** at most, the ways in which its keys differ: its `rows`; its `columns`, when it is a pivot table; and its `over` texts.
The entries and the metrics are two more, which every table has.
A chart shows them in four **channels**: its x-axis, its panels, its lines' colors and its lines' dashes.
The x-axis is the entries or the `over` texts; the panels are the dimension that `panels` names, which may be the metrics; the dashes are the metrics, when the chart has more than one and they are not its panels; and every dimension left is the lines' colors.

A view is what a chart draws of its table, before any unit or scale: one metric or more, along the entries or along the table's `over` texts, in one panel or in a panel for each value of one dimension.
It has:

- its **x texts**, in order;
- its **metrics**, as they are given;
- its **lines**, each a label, counted from 0;
- its **panels**, in order, each with a title, or none, and its **series**.

A series has the label it is of, the index of its metric, the index of its line, and its points; a point has the index of its x text, counting from 0, its value, and its `low` and `high` when the history has both.
A metric whose value is a text is no point, as in a trend.
Every number of a view is a `float`: 100 is 100.0.

#### The labels

A table has its **labels** along an x-axis, whatever the history holds; a series is of one label and one metric.

**Along the entries** (`x` is `entries`):

- There is a label for each key the table stands for, once: the keys of each of its lines in the lines' order ([The tables](#the-tables), "The rows shown"), a pivot table's line giving a key for each column, and a key met again passed over.
- The label is the key.

**Along `over`** (`x` is `over`):

- In a plain table there is a label for each row, in order.
  In a pivot table there is one for each row and each column, the rows in order and within each the columns in order, or for each column when the table has no rows; a column whose `key` is that of a column before it is passed over.
- The label is the row's `key`, or the column's `key` with its `{row}` replaced by the row's `key`, as written, with its `{}` shown as `*`: `query/t4/*`.

A label has its **parts**: the row it comes of, but in a pivot table with no rows; in a pivot table, the column, the first of its `key`; and, along the entries of a table with `over`, the `over` text.
With `keys`, only the labels given are kept, in the table's order and not that of `keys`.

#### The panels and the lines

Without `panels`, the view has one panel, with no title, and each label is a line of its own, whose label it is.

With `panels` of `metrics`, the series of one metric share a panel, whose title is the metric's name, and each label is a line of its own, whose label it is, as without `panels`.

With `panels` of `rows`, `columns` or `over`, the labels with the same part of that dimension share a panel, and two labels are one line when all their other parts are the same.
So a line has one color in every panel, and a panel holds each line once for each metric.
A panel's title and a line's label are:

| `panels` | The table | A panel's title | A line's label |
|---|---|---|---|
| `rows` | plain | the row's `key`, with its `{}` shown as `*` | the `over` text, along the entries of a table with `over`; otherwise the empty text |
| `rows` | pivot | the row's `key` | the column's `key`, with its `{row}` shown as `*`, and its `{}` replaced by the `over` text along the entries, or shown as `*` along `over` |
| `columns` | pivot | the column's `key`, with its `{row}` and its `{}` each shown as `*` | the row's `key` and then the `over` text, those the label has, with a comma and a space between two, as `whole, 4`; with neither, the empty text |
| `over` | plain | the `over` text | the row's `key`, with its `{}` shown as `*` |
| `over` | pivot | the `over` text | the column's `key`, with its `{row}` replaced by the row's `key`, and its `{}` shown as `*` |

A line is its parts and not its text: two lines whose labels read the same are still two.
**The lines a chart has**, which the rule of six counts ([The rules](#the-rules)), are the lines of the labels it keeps, whatever the history holds.

#### The series

A view is made in these steps:

1. **The x texts.**
   Along the entries they are the ids of the entries in which the key of one kept label at least has one of the metrics as a number, in the history's order; with `last`, the last that many of them, or all when there are fewer.
   So an entry from before a table's benchmarks were written takes no room.
   Along `over` they are the table's `over` texts, all of them, in order.
2. **The series:** one for each kept label, in order, and for each metric, in order.
   Along the entries its points are the metric of the label's key in each of those entries that has it as a number.
   Along `over` they are drawn from the latest entry: for each `over` text, the metric of the key the label stands for there, when that entry has it as a number.
3. **A series with no point is left out.**
4. **The panels and the lines** are those of the series left, each counted from 0 in the order in which its first series is met.
   So a panel or a line with no point is not in the view, and a series' `line` is its line's index.
   With `panels` of `metrics`, the panels are in the metrics' order, whichever series is met first.
5. **A panel's series** keep their order: label by label, each one's metrics in order.

A history with no entry gives a view with no x text along the entries, and no series, line or panel along either.

### The model

A chart's **model** is everything its image is drawn from.
It is made from its view, with the chart's metrics, `keys`, `last` and `panels`, in these steps, in order:

1. A chart whose view has no series has no model, and so no image.
2. **Relative:** with `relative`, each series is divided by the value of its first point, its `low`s and `high`s too, so that every line starts at 1.
   A first point whose value is not above 0 is the error `the chart {id} is relative, and {metric} of {label} is {value} at {x}`, for the first such series, the panels in order and each one's series in order.
   The label of every y-axis is then `relative to the first point`, and the chart has no unit.
3. **The unit,** otherwise, is the chart's `unit`.
   A panel's metrics are the chart's, or with `panels` of `metrics` the panel's one, here and in step 5.
   Without one, for metrics whose names end with `_ns` it is the largest of `s`, `ms`, `us` and `ns` in which the greatest size of the points' values is 1 or more, or `ns` when none is; for those whose names end with `_bytes`, the same over `GB`, `MB`, `KB` and `B`; and any other metrics have none.
   The values alone choose it: no `low`, `high` or band.
   With `share_y`, or with one panel, the points are those of the whole chart, and every panel has the one unit; without it, each panel's unit is chosen by its own points.
4. **The numbers:** each value, `low` and `high` of a panel, and the two numbers of each of its bands, is divided by the size of the panel's unit, or left as it is with no unit.
   A unit of time's size is in nanoseconds and a unit of size's in bytes ([Formats](#formats)), whatever the metric's name, as a column's `unit` is read: `unit = "ms"` divides `instructions` by 1,000,000, and `unit = "MB"` divides `time_ns` by 1,000,000.
   So a band is given in the settings as the history holds the metric: `band = [100, 500]` is 100 to 500 ns of a `time_ns`, whatever the axis's unit.
5. **The label** of a panel's y-axis is its unit, `us` written `µs` with U+00B5; or with no unit the metrics' names, as they are given, with a comma and a space between two: `at_most_ratio, at_least_ratio`.
6. **`y_log`** is whether the chart's `y_scale` is `log`.
   On such a chart, a point whose value, as the history holds it, is not above 0 is the error `the chart {id} is log, and {metric} of {label} is {value} at {x}`; the first such point is reported, the panels in order, each one's series in order and each one's points in order.
   A point whose `low` or `high` is not above 0 loses both, since a log axis has no place for the bound.
7. **The bands:** a series' band is the chart's pair, or the pair that the chart's `band` gives its label; in a chart of several metrics, each series of a label has that label's band.
   A panel's bands are those of its series, each different pair once, in the order in which they are met.
8. **The positions:** with `x_scale`, `positions` is Python's `float` of each x text, and `x_log` is whether `x_scale` is `log`; without it, `positions` is `None` and `x_log` is `False`.
9. **The x-axis's name:** `x_label` is the table's `over_head` for a chart along `over` of a table that has one, as it is written; and `None` along the entries, and for a hidden table, which has none.
10. **`metrics`, `lines` and `share_y`** are the view's and the chart's, and a panel's title is the view's.
    `metric_dashes` is whether the chart has more than one metric and its `panels` is not `metrics`.

In both errors `{metric}` is the series' metric, `{label}` is its label, `{value}` is as `history_value` writes the value as the history holds it, before anything divides it ([Formats](#formats)), and `{x}` is the point's x text.
The error of step 2 is looked for before that of step 6.

**The hash** of a model is the SHA-256, in lower-case hexadecimal, of the UTF-8 bytes of this text: the JSON object of the two members `drawing`, the number `DRAWING` of [Drawing](#drawing), and `model`, the model as `dataclasses.asdict` gives it, written by `json.dumps` with `sort_keys=True`, `ensure_ascii=False` and `separators=(",", ":")`.
For a model of the metric `time_ns` and one series of the label `k`, of the one point 1.5 at the x text `a`, with the label `ns`, it is the hash of:

```text
{"drawing":1,"model":{"lines":["k"],"metric_dashes":false,"metrics":["time_ns"],"panels":[{"bands":[],"label":"ns","series":[{"label":"k","line":0,"metric":0,"points":[{"high":null,"low":null,"value":1.5,"x":0}]}],"title":null}],"positions":null,"share_y":true,"x_label":null,"x_log":false,"xs":["a"],"y_log":false}}
```

### The image

A chart's image is `{images}/{id}.svg`, in the settings' `images` directory, beside the trend images.
It is the text of `draw` ([Drawing](#drawing)), then the line `<!-- perfhistory:{hash} -->` with the model's hash, then `\n`, in UTF-8.

- A chart has a region in the page, of its id, as a shown table and a block have.
  Its text is `![{id}]({link})`, the link being the image's path relative to the page's directory, with `/` between its parts; and the empty text when the chart has no model.
- The **stale** charts are the paths of each image, of a chart with a model, that is not there, or whose last line is not the model's hash line, sorted; finding them writes nothing and needs no matplotlib.
  The last line is what follows the last `\n` of the file's text, once one `\n` at its end, if it has one, is dropped, or the whole text when no `\n` is left; a file that is not UTF-8 is stale.
  The file is read as it is, and not with universal newlines: a `\r` before a `\n` is part of its line, so an image whose hash line ends with `\r\n` is stale.
  A chart with no model has no image, and so none that is stale; an image it had before is left as it is.
- Writing the charts draws each stale one and writes it, making the directory with its parents; an image that is not stale is left as it is.
- **Checking the charts** finds, before anything is written, what would stop them from being written: each model's error ([The model](#the-model)), the charts in the settings' order; then, when a chart is stale and matplotlib is not installed, the error `the chart {id} needs matplotlib; install perfhistory[charts]`, for the first stale chart in the settings' order.
  `page --check`, which draws nothing, does not look for the second.

### Drawing

`draw(model)` gives the text of the model's image, drawn with matplotlib.

**The x texts that are labeled,** in a model without positions: with `n` x texts, `k` is `n / 24` rounded up, and the x text of index `i` is labeled when `(n - 1 - i) % k` is 0.
So 24 texts or fewer are all labeled, and of more, every `k`-th counting back from the last, which always is.
Every point is drawn, whether or not its x text is labeled.
A model with positions labels no x text: its x-axis is one of numbers, with matplotlib's own ticks.

What must hold, and what the tests compare:

- It is an SVG document, read by an XML parser, that ends with `</svg>` and one `\n`.
- Each labeled x text, the x-axis's name when the model has one, each panel's title, each y-axis's label, each line's label that is not empty and, of a model with `metric_dashes`, each metric's name is in it as text, whole, in a `text` element (`svg.fonttype` is `none`).
  In a model without positions, the x-axis's ticks have exactly the labeled x texts as their texts, so an x text that is not labeled is the text of no tick of the x-axis, though another text may read the same, as a y-axis's tick `5` beside an entry `5`; a model with positions has matplotlib's own tick texts, which are not looked for.
  A model without `metric_dashes` names a metric only where it is a panel's title or a y-axis's label.
  Each of those texts is drawn as it is written: a `$` starts no formula, and a `_` no subscript; and a line whose label starts with `_` has its entry in the legend as any other.
  The numbers of matplotlib's own ticks are drawn as matplotlib writes them, so that a log axis's `10²` is a power, and not the text of its formula.
- The same model gives the same text, in one run and in another: `svg.hashsalt` is `perfhistory`, and the image holds no date.
  It gives the same text on another machine too: drawing starts from matplotlib's defaults, under `matplotlib.style.context("default")`, so neither a `matplotlibrc` nor a setting made before the call reaches the image, whose hash can't tell.
- Drawing changes nothing that the next call sees: it uses a `Figure` of its own under `matplotlib.rc_context`, and neither `pyplot` nor `matplotlib.use`.
- Each panel's y-axis is from 0 when nothing it holds is below 0: no value, `low` or `high` of a point, and no number of a band, of the panel or, with `share_y`, of every panel.
  `0` is then one of its ticks, however far above it the values are.
  For a model with `y_log`, it is logarithmic instead, in every panel, whether or not the panels share it.
- Each panel's y-axis holds every point, every error bar and both numbers of every band of the panel, so that a band of two equal numbers far above the points is still in its panel, its line at its number.
  With `share_y`, every panel's y-axis is the one that holds those of them all.
- Every font family the image names ends with the generic family `sans-serif`, so that a viewer without matplotlib's own font draws another sans-serif one: a text's, and each part of a log axis's power, which matplotlib writes in a font of its own.
- The legend's entries are in this order: one for each line whose label is not empty, in the lines' order, and then, in a model with `metric_dashes`, one for each metric, in the metrics' order.

The look, which no test compares:

- The panels in one column, the first on top, each 7.5 inches wide, and 3.5 inches high when there is one or 2.4 when there are more, on a transparent background; the image is as large as holds everything drawn, the legend included, with 0.2 inches around it (`bbox_inches="tight"`, `pad_inches=0.2`), so a long legend makes the image wider or taller and is never cut.
- Text, axes and grid in the gray `#888888`, the grid on the y-axis alone at an opacity of 0.3, and no top or right edge.
- The font is a sans-serif one.
- A panel's title, when it has one, above it at its left.
- Every panel has the one x-axis.
  Without positions, the x texts evenly spaced, in order, with half a step of room at either end.
  The x-axis then has a tick at each labeled x text and no other, each text slanted by 30 degrees with its right end at its tick.
  With positions, each point at its x text's number, on a linear x-axis or, with `x_log`, a logarithmic one, with matplotlib's own room at the ends, and with matplotlib's own ticks and their numbers, as it places them for that scale: x texts that are close as numbers, as 100 and 200 beside 5,000, would be written over each other.
  Either way the ticks' texts are under the last panel alone, and the x-axis's name, when the model has one, is under them, in the middle.
- A line with round markers for each series, each marker drawn whole, though its point be on a panel's edge, as a value of 0 on an axis from 0 is, in the color of its line: the six Okabe–Ito colors that show on a light and on a dark background, `#0072B2`, `#E69F00`, `#009E73`, `#D55E00`, `#CC79A7` and `#56B4E9`, in that order.
  In a model without `metric_dashes`, the first six lines are solid, the next six dashed, the next six dotted, and the nineteenth solid again.
  In a model with it, the dash is the metric's: the first solid with filled markers, the second dashed and the third dotted, both with open markers, so that a series of one point still shows which it is.
- Error bars, in its series' color, at each point with a `low` and a `high`.
- Each band of a panel as a strip of the gray at an opacity of 0.15 from its first number to its second, with a dash-dot line of the gray at the second, under every series; a band of two equal numbers is the line alone.
  The dash-dot is no line's and no metric's, so a band is not taken for a line of the data.
- One legend with no frame, of one column, outside the panels on the right with its top at the first panel's: each line's entry in its color, and each metric's, by its name, in the gray with its dash and its markers.
  A model with no such entry, no `metric_dashes` and one line with an empty label, has no legend.

`DRAWING` is 1.
It is raised by one whenever a change to `draw.py` or to its matplotlib settings changes what an image shows, so that every image is then stale and is drawn again; the commit that raises it says why.
A newer matplotlib that draws the same model otherwise raises nothing: the image is what the hash was drawn from, and not its bytes.

## Comparing

`compare` draws a table of what changed between two entries, `A` and `B`, for pasting into a project's own notes.

- A row for each key and metric that is a number in both and not the same number, in the order of `B`'s rows; but none for the metric `samples`, which a harness that runs by the clock gives a different number at each run.
- The cells: the key as a `code` cell shows a value ([Formats](#formats)); the metric, each `|` of its name written `\|`; `A`'s value and `B`'s, each in the metric's default format; and the change.
- The change is `(b / a - 1) * 100` to one decimal with its sign, and `%`: `-10.7%`, `+3.0%`; `0.0%`, with no sign, when it rounds to that; the empty text when `a` is 0, or when the change is too large for a `float`, as from 1 to `1e307`.
  The change has one mark at most.
  A change that is the empty text has no mark.
  When the change is not the empty text, its key has a noise for the metric ([The rules](#the-rules)), and `abs(b - a) * 100 <= noise * abs(a)`, a space and `(within noise)` follow the change: it is no larger than two runs of the same code differ by.
  The comparison is made in Python's `float`s, after both values are scaled by the power of two that brings the larger in magnitude to between 0.5 and 1, the exponent that `math.frexp` gives, so that neither side overflows to `inf`, and no value within `2.0 ** 1021` of the larger falls below the least normal `float`; the scaling is exact for the larger, and changes no mark, since a smaller value that it makes inexact is below a rounding of the larger: a change of exactly the noise in its decimals is within it only when the two sides are equal in `float`s, as 100 to 103 at a noise of 3 is, and 57 to 58.881 at 3.3 is not.
  Otherwise, when the metric has a witness ([The rules](#the-rules)), and the witness is **steady**, a space and `({witness} steady)` follow it, as `+6.9% (instructions steady)`, each `|` of the witness's name written `\|`.
  A witness is steady when the key has a number for it in both entries, and the two are the same number, or their change is within the key's noise for the witness, by the comparison above; so a witness for which the key has no noise is steady only when it is the same number.
  Otherwise, when both have intervals and they overlap (`a.low <= b.high` and `b.low <= a.high`), a space and `(intervals overlap)` follow it.
  The noise and the witness are those of the settings as they are when `compare` runs, whichever entries it compares.
  A key's row and table are those of the settings then too, so a key that no table stands for any more has the top level's noise.
  A harness's interval is of one run, and two runs differ by more than it says, so `(within noise)` is a stronger mark than `(intervals overlap)`, and a change with no mark is one to believe.
  A noise is measured from runs of one build, and two builds of the same code may differ by more, as where a change elsewhere in a program moves the code measured to another place in memory.
  So `({witness} steady)` says that the metric moved and its witness did not, and no more: most often the build moved it, but a slower memory access or a branch guessed wrong more often moves a time with no change to the count of instructions.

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

## Measuring the noise

`noise` measures how far two runs of the same code differ, and prints a `noise` for each table, and for a row that stands out ([The rules](#the-rules)), for pasting into `perfhistory.toml`.
It reads no history and records nothing, and writes no file of its own: what is written is what the harnesses save; with no `ID` it also removes, before each run, what criterion saved before under the run's id.
It has two forms.

**With no `ID`,** it makes the runs itself: `--runs N` of them, three without the option, under the ids `noise_1` to `noise_{N}`.
Each holds only letters, digits and `_`, which gungraun takes as a baseline's name ([The history](#the-history)).
Before a run's first command, it removes, under the `path` of each criterion source, each directory named as the run's id that holds a file `benchmark.json`, with all it holds: what criterion's reader would read for the run ([The readers](#the-readers)).
Criterion saves a run only for the benchmarks that run, so a benchmark's files of the id from before, as those of one behind a feature that is now off, would otherwise be read as this run's.
Nothing else is removed, and what a harness saves again under the id replaces what it saved before.
Each run is made as `run` makes one ([The command](#the-command)): every `run` command in order, in the root, with the run's id as its `{id}`, and with the warning of each command that was paused once the run's last command has run ([Keeping a run awake](#keeping-a-run-awake)).
Unless `--allow-sleep` is given, the system is asked not to sleep, as `run` asks it, by one helper for all the runs: it is started before the first run's first command, and ended once the last run is collected, or when anything else ends the command.
With no `run` command: the error `perfhistory.toml has no run command`, found before anything is asked of the system.
A command that fails is `run`'s error, after the warnings of that run's pauses, and no run is made after it.
Where a `run` command fails on this machine, as gungraun's does on one with no `valgrind`, the runs are made with `perfhistory run ID`, each of which saves what the commands before the failing one measured, and are measured by their ids, in the second form.
A run with a command that was paused is the error `the run {ID} was paused; run perfhistory noise again`, after the warnings of its pauses: a paused run is not collected and nothing is measured from it, and no run is made after it.
Each run is collected as soon as its commands have run, and before the next run starts, so that a source which holds its latest run alone, below, is read while what it holds is that run's.
A records source's `command` is run then, as part of collecting: the system is still asked not to sleep, but the command is not looked at for a pause, as no command of a source is ([Keeping a run awake](#keeping-a-run-awake)).
What the `run` commands write goes where `run` sends it, their standard output among it, so it stands before the lines that `noise` prints.

**With two `ID`s or more,** it makes no run and asks nothing of the system: each `ID` is a run that `perfhistory run ID` made, and they are collected in the order given.
Criterion's files of an `ID` from before that its run did not save again, as those of a benchmark that did not run, are read as that run's ([The readers](#the-readers)), so each `ID` a measuring names is one that no run but its own was saved under.
This form is for benchmarks too long to run several times at one sitting.
A source **holds its latest run alone** when it is a gungraun source, whose summary is that of its latest run ([The readers](#the-readers)), or a records source that no `{id}` reaches: one with a `path` that holds no `{id}`, or with a `command` none of whose arguments holds `{id}`.
Such a source is read the same way for every `ID`, so what it gives is of no run that an `ID` names: a file read again gives every `ID` the same numbers, and a command that measures anew gives numbers of no run made before.
In this form it is not read, and is as if the settings had no such source.
So a key that only such a source gives is, in a measured table, warned of as having no result in any run.
For each such source, in the settings' order and before anything is collected, the command warns `{origin} holds its latest run alone, and is not measured: perfhistory noise with no ID measures it`: `{origin}` is the source's `path` as the settings give it, or `the output of {command}` for a source with a command, the command as the settings give it.
A records source whose `command` holds `{id}` is read, its command run once for each `ID`.

In both forms each run is collected for its id as the baseline ([Collecting](#collecting)), as if the settings stated no `noise`, at the top level, in a table or in a row: a noise from before is what is measured again, so no interval is read against it.
A warning of collecting is given once: a text that collecting has given, for this run or for one before it, is not given again.
So a warning of collecting names no run, but for gungraun's `the counts of {key} are not of the baseline {baseline}`, which names its run and is given for each; `report --baseline ID` gives those of one run.
A run with no result is the error `no result for the run {ID}`, found as soon as that run is collected, so the runs after it are not collected, and with no `ID` are not made.

- **A value** is what a run has for a key's metric: the number that reading the history would give for it, as `as_recorded` gives it ([Comparing](#comparing)).
  A text is no value, and the metric `samples` has none, as it has no row in `compare`.
- **The difference of two values** `x` and `y` is a whole number of percent: 0 when they are the same number, and otherwise the least whole number `n` from 1 to `2 ** 53` for which `abs(y - x) * 100 <= n * min(abs(x), abs(y))`.
  It is the least noise at which `compare` would mark the change `(within noise)` whichever of the two were `A`.
  The comparison is made in Python's `float`s, `n` among them, after both values are scaled as [Comparing](#comparing) scales them; `2 ** 53` is the whole number up to which every whole number is a `float`.
  Two values for which no such `n` holds have no difference, as when one is 0 and the other is not: a change from 0 has no percent.
- **A key's difference** of a metric is the largest of the differences of every two of its values, each of another run.
  It has none when fewer than two runs have a value of it, or when two of its values have no difference.
- **A row's difference** of a metric is the largest of the differences of those of its keys that have one, the keys being those it stands for with every text of `over`, and 0 when none of them has one; a row has **changed** in the metric when that is above 0.
  A key's row and its table are those of [The rules](#the-rules).
- **A row stands out** in a metric when three or more rows of its table have changed in it, and its difference is more than twice that of each other row that has.
  In each metric, at most one row of a table does.
- **A table's noise** of a metric is the largest of the differences of its keys, but for the keys of a row that stands out in the metric; a table has none when no such key has a difference above 0.
  **A row's noise** of a metric is its difference, and only a row that stands out in the metric has one.

The command prints, for each table of the settings, shown or hidden, in their order:

```text
[[table]] {id}
noise = { {metric} = {n}, {metric} = {n} }
row {key}: noise = { {metric} = {n} }

```

- The second line is the table's noise: each metric that has one, with its number.
  A table with none has the line `no noise` in its place: its runs were compared, and no key of it differed by a percent.
  A table is **measured** when a key of it has a value of one metric in two runs or more; a table that is not has the line `not measured` in that place, and no line of a row: nothing of it was compared.
- A line follows for each row with a noise, in the rows' order: `{key}` is the row's `key` as the settings write it, and the line holds each metric that the row has a noise of.
- An empty line ends each table.
- The metrics of a line are in the order in which they are met: the table's keys in the order of the results ([Collecting](#collecting), step 5), each key's runs in the order given, and each result's metrics in theirs.
- `{metric}` is written as a TOML key: as it is when it is one or more of the ASCII letters, the digits, `_` and `-`, and otherwise as `json.dumps` writes it with `ensure_ascii=False`, each U+007F then written `\u007f`, which is a TOML basic string.
  `{n}` is in decimal digits.

The lines are the whole of what the runs measured.
A project pastes each `noise` into its `[[table]]`, and a row's into its row, and removes every other `noise`, the top level's among them, since a noise from before that the measuring does not give again would stay its keys'.
With `ID`s, a `noise` stated for a metric of a source that was not read stays, since it was not measured, unless a line gives a noise of the same metric in the same place, which is then pasted and stands for the source's keys too, unmeasured; a row's own `noise` keeps theirs.
So does every `noise` that a table printed with `not measured` states, its rows' among them.
And so does the `noise` that a row states, where no key of it has a value of one metric in two runs or more: nothing of the row was compared.
Each key's noise is then no smaller than its difference.
Where a metric is a witness ([The rules](#the-rules)), and the line of a table whose keys have it gives it no noise, as where a count did not differ between the runs, the project adds one by hand, as `instructions = 1`, the least that `noise` prints, after each measuring.
Without it, the least change of the witness between two builds would leave the witness not steady, and its own row with no mark.

After the warnings of collecting, the command warns, in this order:

1. **What a run lacks.**
   For each run in the order given, and each key in the order of the results: `{key} has no result in {ID}`, when another run has a result of the key and this run has none; and otherwise, for each metric of the key but `samples`, in the order met, that another run's result has and this run's lacks, `{metric} of {key} has no result in {ID}`.
   Then, for each key of a measured table that no run has a result of, in the order of the results: `{key} has no result in any run`.
2. **A change with no percent:** `{metric} of {key} is {x} in {ID} and {y} in {ID}: a change with no percent`, for each key in the order of the results, and each metric in the order met, two of whose values have no difference.
   The two are the first such, the runs taken in the order given, the first run of a pair before the second; `{x}` and `{y}` are each as the history would write it ([The history](#the-history)).
3. **A row that stands out:** `{metric} of the row {key} stands out in the table {id}: {n}% where no other row is above {m}%`, for each table in order and each metric in the order met.
   `{n}` is the row's noise, and `{m}` the table's.
   A row may stand out by chance, the more so in a table of few rows measured from two runs: a project that takes it so leaves the row's line out, and writes `{n}` as its table's noise of the metric.
4. **An interval wider than the noise measured.**
   Each record of each run is looked at as [What a time comes with](#what-a-time-comes-with) looks at one for its fourth problem, with the numbers of the results as collected, which are those `report` reads, and with the noise measured in the place of the key's noise: its row's for the metric when its row has one, or else its table's, and a key with neither is not looked at.
   With `ID`s, a source not read gives no `elements`, so a key that `report` divides by them is not divided here, which changes no percent.
   The records whose interval is wider are warned of once for each metric and each row: those of one metric, of the keys of one row, which are under one noise, the row's or its table's.
   A pivot table with no rows is as one row.

   ```text
   {metric}: an interval reaches {c}%, wider than the noise of {n}% of {where}, for {key} in {ID}
   {metric}: an interval reaches {c}%, wider than the noise of {n}% of {where}, for {key} in {ID} and {k} more
   ```

   `{where}` is `the table {id}`, or `the row {key} of the table {id}`.
   `{key} in {ID}` is the first such record, and the second form is for `k` others, one or more; the records are taken run by run in the order given, each run's results in order, and each result's metrics in theirs, and the warnings are in the order in which the first record of each is met.
   `{c}` is the least whole number from 1 to `2 ** 53` that none of the warning's intervals is wider than, by the same comparison, `c` among its `float`s: the noise that would cover the row's intervals, written as a `noise` of the row's own, or, where most of a table's rows are warned of, the largest of their `{c}` as the table's.
   Where no such number is, the warning has `further than any percent` in the place of `{c}%`.

So a noise is measured from the runs alone: before a first entry is recorded, on a new machine, or for a table just added.
With `ID`s, a run that an entry was recorded from is a run as any other, while the harness still has what it saved under its id.
The runs must be of the same code: `noise` can't tell a change of the code from a difference between two runs.

## Whether a run is needed

`needed` says whether the files changed since a commit may move the benchmarks, by the settings' `unaffected` and `affected`.
It runs no benchmark, reads no history and writes no file of the project; git may refresh its own index.

- **The files changed** are those that differ, as they are on disk, from the merge base of the commit `REF` and `HEAD`, the commit where the work since `REF` began: each file that was changed, added or removed since, whether or not it is committed or staged, a file that was renamed under both its names; and each file that git neither tracks nor ignores.
  So what `REF`'s branch gained since is not among them; and where `HEAD` is `REF` itself, as on `main` with a `REF` of `main`, once a branch is merged too, only what is not committed is.
- **A directory that is one path:** a submodule, and a repository inside this one that git does not track, are each one path, their directory's, as `vendor/x`, and none of their files has a path of its own.
  A submodule has changed when its commit has, or when a file in it is changed or not tracked.
  So the pattern `vendor/x` names it, and `vendor/x/**` matches nothing of it.
- **A path** is a file's path from the root, with `/` between its parts: a file of the repository that is outside the root, where the root is not the repository's top, has a path that starts with `../`, as `../parser/lib.rs`.
  A byte of a name that is not UTF-8 is written as Python's `backslashreplace` writes it.
- **A path pattern matches** a path when its parts match the path's, all of them, in order.
  A part `**` matches any number of parts, none included, but as the last part it matches one or more: `docs/**` matches every file below `docs`, at any depth, and `**/*.md` every file whose name ends with `.md`.
  In any other part, `*` matches any number of characters, none included, and `?` one character; every other character matches itself, `[` and `\` among them.
  Case counts, and a name that starts with `.` is as any other.
  So is a part that is `..`: `**/*.md` matches `../README.md`, and `**` every file of the repository.
- **A changed file may move the benchmarks** unless a pattern of `unaffected` matches it and none of `affected` does.
  So a file that neither names counts, and with no `unaffected` every file does.
- **A pattern of `affected` is stale** when it matches no file that is on disk and that git tracks or does not ignore, as after its directory was renamed.
  The files it was written for may then be under `unaffected` alone, and their changes would be passed over, so the benchmarks are needed for any change until it is mended.
  A stale pattern of `unaffected` is not looked for: what it named counts again.

It warns of each stale pattern, in the settings' order: `affected[{i}] matches no file: {pattern}`, counting from 0.
Then it prints the first of these that holds:

| When | The output |
|---|---|
| no file changed | `the benchmarks are not needed: no file changed since {REF}` |
| `n` files, one or more, of the `m` changed may move the benchmarks | `the benchmarks are needed: of the files changed, {n} of {m} may move them`, and then each of the `n` paths after two spaces, with a line break after it, sorted; a line break in a path is printed as it is |
| a pattern of `affected` is stale | `the benchmarks are needed: a pattern of affected matches no file` |
| otherwise | `the benchmarks are not needed: of the files changed, 0 of {m} may move them` |

It exits 0 with either answer: the status says whether it could tell, and the first line says what.

The answer is as good as the lists, and says nothing of what git does not see: an input that `.gitignore` ignores, a file that git was told to take as unchanged, by `git update-index` with `--assume-unchanged` or `--skip-worktree`, a newer compiler, or another machine.

It runs `git`, in the root and then in the repository's top, and git's own messages go to standard error.
It needs git 2.30 or later, the first whose `rev-parse` takes `--end-of-options`, which keeps a `REF` such as `-x` from being read as an option; an older git may refuse every `REF`.
Git's environment is the command's own without `GIT_DIR`, `GIT_WORK_TREE` and `GIT_PREFIX`, so that the repository is found from the root: a hook in a linked worktree has a `GIT_DIR`, with which git takes the directory it runs in for the repository's top.
Its errors, the first of them that holds:

| Condition | The error |
|---|---|
| `git` can't be started, or the root is in no work tree | `the command git rev-parse --show-toplevel failed: {cause}` or `the command git rev-parse --show-prefix failed: {cause}`, by the command that failed ([The readers](#the-readers)) |
| `REF` names no commit | `git has no commit {REF}` |
| `REF` and `HEAD` have no commit in common, or `HEAD` names none | `git has no commit that {REF} and HEAD share` |
| git can't list the files changed, or those on disk, as where its index is damaged, or a filter that the repository requires is not installed | `the command git diff failed: {cause}` or `the command git ls-files failed: {cause}`, by the command that failed |

## The explorer

`perfhistory explorer` writes one HTML file, to the settings' `explorer`, of every view along the entries ([The view](#the-view)), drawn with plotly, and prints `wrote {explorer}`.
It is written whole, beside itself and then moved, as the page is, and always: the file is not committed, and no command checks it.
Its directory is made with its parents when it is not there, as the history's is ([Writing](#writing)).

| Condition | Error |
|---|---|
| the settings have no `explorer` | `perfhistory.toml has no explorer` |
| the history has no entry | `the history has no entry; record one first` |
| plotly is not installed | `the explorer needs plotly; install perfhistory[charts]` |

They are looked for in that order, and nothing is written when one is found.

### Its data

A JSON object of two members:

- `entries`: for each entry of the history, in order, an object of its `id`, `date`, `machine` and `text`.
- `views`: for each table of the settings, in order, shown or hidden, and each metric that a result of one of its keys has in the history, an object of exactly four members, made from the view of that table and that one metric along the entries, with no `keys`, `last` or `panels` ([The view](#the-view)), which has one panel:
  - `table`, the table's id;
  - `metric`, the metric's name;
  - `label`, the y-axis's label, as [The model](#the-model) gives it for a chart of that view alone, whatever the table's charts say: with no `unit`, not relative and on a linear axis;
  - `series`: for each series of the view's panel, an object of its `label`; `x`, the index among `entries` of each point's entry; `y`, each point's value in the unit that the label names; and `low` and `high`, each point's bounds in that unit, or `null` for a point with none.

  A table's metrics are in the order they are first met, reading the history's entries in order, each entry's results in order and each result's metrics in order, a result counting when its key is one the table stands for.
  A view with no series is left out.

### Its page

The file is the text of `src/perfhistory/templates/explorer.html`, read as `init` reads its templates, with `{plotly}` replaced by plotly's script, as `plotly.offline.get_plotlyjs()` gives it, and `{data}` by the data, written by `json.dumps` with `ensure_ascii=False` and `separators=(",", ":")`, each `<` of it made the six characters `\u003c`, so that nothing in it can end its script or open a comment.
The two are replaced in one pass, so that neither is searched for the other's marker.
The page has a control for the view, one for the machine whose entries are drawn, one for drawing each line relative to its first point and one for a log scale, and each line has its error bars.
No test runs the page's script.

## The command

```text
perfhistory [--root DIR] [-V | --version] <command>

  init [--page PATH]
  run ID [--allow-sleep]
  report [--baseline ID]
  record ID ENTRY [--date "YYYY-MM-DD HH:MM"] [--machine NAME]
  page [--check]
  compare [A B | --baseline ID]
  noise [ID ID [ID ...]] [--runs N] [--allow-sleep]
  needed --since REF
  rename OLD NEW
  explorer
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
  A text that is not UTF-8 ends in Python's traceback, but for `perfhistory.toml`, which is then not TOML ([The errors](#the-errors)), and for a path that git gives `needed` ([Whether a run is needed](#whether-a-run-is-needed)).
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
| `run ID` | Runs each `run` command in order, in the root, with `{id}` replaced by `ID`, and with the terminal's own input and output, while the system is asked not to sleep, and then warns of each command that was paused ([Keeping a run awake](#keeping-a-run-awake)); with `--allow-sleep` it asks nothing of the system. One that can't be started or exits with a status other than 0 is the error `the command {command} failed: {cause}` ([The readers](#the-readers)), the command as written with its `{id}` not replaced, and the rest are not run, so a command whose tool a machine may lack, as gungraun's `valgrind`, is put last. With no `run` command: the error `perfhistory.toml has no run command`, found before anything is asked of the system. |
| `report` | Collects for the baseline, `new` without `--baseline`, and prints each shown table: `### {id}`, an empty line, the table, an empty line. The trend cells are those of the history as it is. It writes nothing, and draws no chart. |
| `record ID ENTRY` | Collects for the baseline `ID`; checks the page against the results ([Checking](#checking)); with no result, ends in the error `no result to record for {ID}` ([Writing](#writing)); checks the charts ([The image](#the-image)) against the history as it will be: its entries without one of this id, and then the entry, each result as `as_recorded` gives it, which is as reading the history would give it ([Comparing](#comparing)); records the entry and copies the artifacts ([The history](#the-history)); fills the page ([The page](#the-page)); writes the trends ([The trends](#the-trends)) and then the charts; prints `recorded {ID} in {history}`. |
| `page` | Fills the page, which checks the charts before any block runs, and writes the trends and the charts from the history, and prints `wrote {page}` or `{page} is up to date`, and then `wrote {path}` for each trend image ([The trends](#the-trends)) and each chart image ([The image](#the-image)) that was stale before it was written, the two kinds together in sorted order: so each file that changed is named by a `wrote` line, and no other is. Then it warns `the chart {id} has no point`, for each chart with no model, in the settings' order. With no entry: the error `the history has no entry; record one first`. `page --check` writes nothing: it runs the blocks, checks the charts without the need of matplotlib, and prints `{page} is up to date` when the page, every trend image and every chart image are what the history gives. Otherwise, for the page if it is not, or else for the first of the stale trend images and chart images, the two kinds together in sorted order, the error `{path} is not what the history gives; perfhistory page writes it`. So it reports a model's error where filling finds it, needs no matplotlib, and warns of no chart. |
| `compare` | Prints the table of [Comparing](#comparing) for the last two entries, the older as `A`, or for `A` and `B`. Without ids, the error `the history has fewer than two entries`; with them, `no entry {id} in {history}` for the first of `A` and `B` that the history lacks. Giving one id is the usage error `compare takes two entries or none`. `compare --baseline ID` prints it for the latest entry as `A` and, as `B`, the run collected for the baseline `ID`, which it does not record; with no entry, the error `the history has no entry; record one first`, found before the run is collected, so that nothing is collected and nothing warned of; with `A` and `B` too, the usage error `--baseline takes no A and B`. |
| `noise` | Prints the noise measured from runs ([Measuring the noise](#measuring-the-noise)): with no `ID`, from `--runs N` runs that it makes, three without the option, kept awake unless `--allow-sleep` is given; with two `ID`s or more, from the runs that `run` made under them. It reads no history. The usage errors, the first of them that holds: one `ID` alone is `noise takes two runs or more, or none`; an `ID` given twice is `noise takes each run once`; `--runs` beside an `ID` is `--runs takes no ID`; `--allow-sleep` beside an `ID` is `--allow-sleep takes no ID`; and an `N` that is not one to three of the digits `0` to `9`, or is below 2, is `--runs must be a whole number from 2 to 999`. The `ID`s are given together, before the options or after them. An `ID` is any text, as that of `compare --baseline` is: `new` and `base` are criterion's own runs. |
| `needed` | Prints whether the files changed since `REF` may move the benchmarks ([Whether a run is needed](#whether-a-run-is-needed)). `--since` is required, and its absence is `argparse`'s own usage error. |
| `rename OLD NEW` | Renames the key `OLD` to `NEW` in the history ([Renaming a key](#renaming-a-key)), then fills the page and writes the trends and the charts as `page` does, printing none of its lines but its warnings, and prints `renamed {OLD} to {NEW} in {n} rows of {history}`. So an error of the charts' check, as the need of matplotlib of a chart that draws the key, is reported once the history is renamed, as a failing block's is: the history stays renamed, the page and the images are as they were, and `perfhistory page` writes them once the fault is mended. The row of `perfhistory.toml`, and a chart's `keys` there, are the user's to change, before or after. A `NEW` that is empty, or holds a tab or a line break, is the usage error `a key is text with no tab and no line break`, and a `NEW` that is `OLD` is the usage error `OLD and NEW are the same key`. |
| `explorer` | Writes the explorer ([The explorer](#the-explorer)). |

For `record`:

- `ID` must be an entry's id ([The history](#the-history)): otherwise the usage errors `the entry id {id} must be letters, digits, ".", "_" and "-", and start with a letter or a digit` and, for `new`, `base`, `change` and `report`, `the entry id can't be "{id}"`, exit 2.
- `--date` must be a date of the history's form, by `datetime.strptime`: otherwise the usage error `--date must be "YYYY-MM-DD HH:MM"`.
  Without it, the date is now.
  The history gets the date in its own form, whatever was typed: `2026-1-5 9:05` is recorded `2026-01-05 09:05`.
- The machine is `--machine`; without it, or when it is empty, the environment's `PERFHISTORY_MACHINE`; without that, or when it is empty, `unnamed`.
  A machine that holds a line break, from the option or from the environment, is the usage error `the machine must be one line of text`.
- `ENTRY` must not be empty and must hold no line break: otherwise the usage error `the entry must be one line of text`.
- The warnings come after the page, the run's having a result and the charts are checked, and before anything is written, in the order of the five items below: the first three against the history as it was, and the last two against the history as it will be.
- When the history has an entry of this id, the warning `replacing the entry {ID}`: recording it again removes its rows and makes it the latest ([The history](#the-history)).
- When the history has an entry, and its latest entry's machine is not this one's, the warning `the latest entry was measured on {its machine} and this one on {machine}`.
- For each metric of each key of the latest entry, where a row of the settings stands for the key and the results now have no such metric of it, the warning `{metric} of {key} was in the latest entry and has no result now`, in that entry's order.
  So a benchmark that did not run does not drop off the page unremarked; and a key whose times are gone but whose counts remain, which are then divided by no `elements` ([Collecting](#collecting)), is warned of by its `time_ns` and its `elements`.
- **A point outside its band:** `{metric} of {label} is {value} at {x}, {side} the band of the chart {id}`.
  It is for each chart with a `band`, a model and a `warn` that is not `none`, in the settings' order, each of its panels in order, and each series of the panel that has a band ([The model](#the-model), step 7) whose two numbers differ, in order: along the entries, for the series' point at the last x text, when it has one there; along `over`, for each of its points in order.
  A chart along the entries warns only when its last x text is the id of the latest entry of that history, the one being recorded: when that entry has none of the chart's points, the chart's last x text is an older entry's, which was warned of when it was recorded, and nothing is warned of now.
  With a `warn` of `outside`, a point is warned of when its value is below the first number of its series' band or above the second, and `{side}` is `outside`; with `above`, when its value is above the second, and `{side}` is `above`; with `below`, when its value is below the first, and `{side}` is `below`.
  `{metric}` is the series' metric, `{label}` its label, `{value}` is as `history_value` writes the value as the history holds it, and `{x}` is the point's x text.
  So the entry being recorded is the one warned of, and `page` and `rename`, which record nothing, do not warn.
  A band of two equal numbers is a reference line, which a point is measured against and is not expected to be on, so no point is warned of for it.
- **A chart with no point:** `the chart {id} has no point`, for each chart with no model, in the settings' order.
  `page` and `rename` warn it too, as their rows of the table above say.
  So a chart whose metric is misspelled, or whose metric the latest entry lacks along `over`, does not leave its region empty unremarked.

`run` checks `ID` the same way.

## Keeping a run awake

A machine that goes to sleep while a benchmark runs pauses it, and the benchmark shows a wider interval and no other sign.
So `run` asks the system not to sleep while its commands run, and warns of a command that was paused all the same.
Neither stops a command, changes what a command is given, or changes the status `run` exits with: each fault here is a warning.
`noise` with no `ID` does both as `run` does, with one helper for all its runs, and ends in an error after a run that was paused; a records source's `command`, run as each run is collected, is kept awake but not looked at for a pause ([Measuring the noise](#measuring-the-noise)).
No other command does either: `report`, `record`, `compare --baseline` and `noise` with `ID`s run a records source's command as before.

**The helper.**
Unless `--allow-sleep` is given, `run` starts one program, the helper, once the settings are read and a `run` command is found, and before its first command.
The helper asks the system not to sleep on idle, writes the line `held` to its standard output, and holds the request until its standard input ends.
Which program it is depends on the system, by `platform.system()` and `platform.release()`:

| The system | The helper's arguments |
|---|---|
| `Linux`, with a release that holds `microsoft`, its case ignored, which is WSL | `powershell.exe` `-NoLogo` `-NoProfile` `-NonInteractive` `-EncodedCommand` `{script}` |
| `Linux`, with any other release | `systemd-inhibit` `--what=idle` `--who=perfhistory` `--why=benchmarks are running` `--mode=block` `--no-ask-password` `sh` `-c` `{both}` |
| `Darwin` | `caffeinate` `-i` `sh` `-c` `{hold}` |
| any other, native Windows among them | none |

`{hold}` is the one argument `echo held; exec cat >/dev/null`.
`{both}` is the one argument below, which holds `{hold}` twice: once the request of `idle` is held, it asks for one of `sleep` as well, and where that is refused it holds the first alone.

```sh
systemd-inhibit --what=sleep --who=perfhistory --why="benchmarks are running" --mode=block --no-ask-password sh -c 'echo held; exec cat >/dev/null' || { echo held; exec cat >/dev/null; }
```

`logind` grants a request of `idle` to every session and one of `sleep` to a local session alone, so a run over SSH holds the first and a run at the machine holds both, and each writes `held` once.
A desktop puts an idle machine to sleep by a timer of its own, and may read either request, or neither: Plasma, from 5.21 on, reads both, and either one stops its sleep.
The second is asked for a desktop that reads neither, since such a desktop asks `logind` for the sleep, and `logind`, from `systemd` 257 on, refuses it while a request of `sleep` is held.
Before 257 `logind` does not refuse the user who holds the request, so there a desktop that reads neither still sleeps, with no warning, and the warning of a paused command, below, is what finds it.
A desktop may also keep its display on while a request of `idle` is held, as Plasma does.

`{script}` is the text below, with `\n` at the end of each of its seven lines, encoded as UTF-16 with the low byte first and no mark, and then as base64, which is how PowerShell takes a script with no quoting:

```powershell
$ErrorActionPreference = 'Stop'
$member = '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
$power = Add-Type -MemberDefinition $member -Name Power -Namespace Perfhistory -PassThru
if ($power::SetThreadExecutionState([uint32]2147483649) -eq 0) { exit 1 }
[Console]::Out.Write("held`n")
[Console]::Out.Flush()
[void][Console]::In.ReadToEnd()
```

2147483649 is `ES_CONTINUOUS | ES_SYSTEM_REQUIRED`, written in decimal since PowerShell reads `0x80000001` as a negative number.
Under WSL the helper is Windows's own, since the host is what sleeps, and a request made of the Linux inside it would hold nothing.
A WSL whose release does not hold `microsoft`, as one with a kernel of its user's own, is taken for Linux: its `systemd-inhibit` may take a request that holds nothing of the host, with no warning, and the warning of a paused command, below, is then what finds a sleep.

The helper is found on the `PATH`, and is run with no shell, in `run`'s own directory and environment.
Its standard input is a pipe that `run` holds, its standard output a pipe that `run` reads, and its standard error is discarded.
`run` waits up to 10 seconds for the helper's first line, which must be `held` ended by `\n` or `\r\n`; its commands start only then, so that the helper's own start is no part of what they measure.
Each of these is a warning, given before the first command, and the commands then run as they would with `--allow-sleep`:

| When | The warning |
|---|---|
| the system has no helper | `the machine may sleep during the run: no way to keep this system awake is known` |
| the helper can't be started | `the machine may sleep during the run: {program} failed: {cause}`, the cause being the `strerror` of the `OSError`, as `No such file or directory` |
| the helper's first line is not `held`, or its standard output ends before a line's end, `held` with no line end among it, or no line comes in 10 seconds | `the machine may sleep during the run: {program} did not hold it awake` |

`{program}` is the first of the helper's arguments: `powershell.exe`, `systemd-inhibit` or `caffeinate`.
The third warning gives no cause, since the helper's standard error is discarded: the helper's arguments, run by hand in a shell, show what it wrote.
A helper that did not hold is ended at once, before the first command.

The helper is ended when the last command has run, or one has failed, or anything else ends `run`: its standard input is closed, and one that has not ended 5 seconds later is killed.
Its exit status is not read.
Should `run` itself be killed, the pipe closes with it, and the helper ends on its own.

With `--allow-sleep`, no helper is started and none of the three warnings is given: it is for a machine that has no helper, such as one in CI, or whose user wants none.

A helper stops the sleep of an idle machine, and on Linux, where the request of `sleep` was granted and `systemd` is 257 or later, a sleep that is asked of `logind` too.
A closed lid, an empty battery and, everywhere else, a sleep asked for by hand still pause a run, and so may a helper that ended early, which nothing reports; the warning below is for all of them.

**A paused command.**
`run` reads two clocks just before each command starts and just after it ends, whether it failed or not: the wall clock, `time.time()`, and the monotonic clock, `time.monotonic()`.
On Linux and on macOS the monotonic clock stops while the machine sleeps, and under WSL while Windows pauses the Linux, and the wall clock is set right afterwards.
The command's pause is how far the wall clock moved further than the monotonic one, in seconds:

```text
pause = (wall after - wall before) - (monotonic after - monotonic before)
```

A pause of 5 seconds or more is the warning:

```text
the command {command} was paused for about {duration}: the machine slept, or its clock was set
```

`{command}` is the command as written, with its `{id}` not replaced, as its error has it.
`{duration}` is `{n} s` for a pause below 120 seconds, `n` being the pause rounded to a whole second, a half up; and `{n} min` from 120 seconds on, `n` being the pause in minutes rounded the same way: `5 s`, `120 s` for 119.5 seconds, `2 min`, `48 min`.
A pause below 5 seconds, a negative one among them, as of a clock set back, warns of nothing.

The warnings come once the last command has run, or one has failed, in the commands' order, and before the error of a command that failed, so that they are the last lines of a long run and not lost above a harness's output.
`--allow-sleep` does not change them.
A command that was paused is one to run again: its results are still where the harness saved them, and `record` does not know of the pause.

The wall clock also moves when it is set, by hand or by a time service's step, and `run` can't tell that from a sleep, so the warning names both.
On native Windows Python's monotonic clock goes on through a sleep, so no pause is found there.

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
Then `perfhistory.toml` as `init` would write it for that page must load: its text is read as [The rules](#the-rules) say, and an error of it is the usage error `--page {path} can't be the page: {problem}`, `{problem}` being that of [The errors](#the-errors), as `page is the same path as perfhistory.toml`, or `history is the same path as page` for `docs/history.csv`, whose `history` beside it is itself.
So `init` never writes a `perfhistory.toml` that does not load.
A path of the two that is there and is not a file, such as a directory, is the error `{path} is not a file`, found before anything is written: `perfhistory.toml` first, and then the page.

`templates/perfhistory.toml` is the example of [The settings](#the-settings) with its `page` the text `{page}`, which `init` replaces, and no `history` and no `images`, so that both are beside the page.
`explorer`, `noise`, `witness`, `unaffected`, `affected`, the second run, the two sources after the first, the chart, the block and the artifact are there as comments: the comments of `explorer`, `noise`, `witness`, `unaffected` and `affected` are the template's own, and the chart's has its `id`, `table` and `metric` alone.
`min_samples` is a comment in the criterion source, the one a new project runs, and the gungraun source, a comment, lacks the line that the example has there.
The table has no `over`, no `noise` and one row with no `{}` and no `noise`, and the chart's comment has no `warn`.
With its `{page}` replaced, it loads without error:

```toml
# The settings of perfhistory (https://github.com/reidswanson/perfhistory); docs/spec.md there says what each one means.
# Replace the examples with this project's benchmarks.

page = "{page}"  # required
# explorer = "target/benchmarks/index.html"   # written by perfhistory explorer; not committed
# noise = { time_ns = 3 }       # how far a metric differs between two runs of the same code, in percent; default none
# witness = { time_ns = "instructions" }   # compare marks a time that moved where its count of instructions did not; default none
# unaffected = ["docs/**"]      # the files that can't move the benchmarks, for perfhistory needed; default none
# affected = ["docs/inputs/**"] # the files of unaffected that can; default none

[[run]]                       # any number
command = "cargo bench --bench search -- --save-baseline {id}"

# [[run]]                       # gungraun writes its summary only when asked
# command = "cargo bench --bench counts -- --save-baseline={id} --save-summary=json"

[[source]]                    # one at least
reader = "criterion"          # "criterion", "gungraun" or "records"
path = "target/criterion"
# min_samples = 10              # any reader; default 10; 1 asks nothing of the source's times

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

# [[chart]]                     # any number; needs perfhistory[charts]
# id = "search_times"
# table = "search"
# metric = "time_ns"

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

The machine the entries were measured on, and how a run is kept steady: nothing else running, on mains power, and the CPU's frequency held where it can be.
How far two runs of the same code differ here, which `noise` in `perfhistory.toml` states.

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

The repository's `skills/add-benchmarks/` is a Claude Code skill, `add-benchmarks`, used by linking its directory into `~/.claude/skills/`, for when a user asks to add benchmarks to a project, to track its benchmark results, to bring its existing benchmarks and results into `perfhistory`, or to upgrade a project that is set up to a newer `perfhistory`.
Its steps for a project that is not set up, in order:

1. It asks the user whether they want charts or the explorer, and checks that `perfhistory` is installed, with the extra `perfhistory[charts]` when they do.
2. It reads the project.
3. It asks the user which operations decide the project's speed or size, and on which inputs, proposing a list from the code.
4. It chooses the harness for the language: for Rust, criterion, with gungraun for counts where `valgrind` is there; for Python, pytest-benchmark, and for a whole command's time, hyperfine, each with a copy of its program of [Programs that print records](#programs-that-print-records); otherwise whatever the language has, printing records, with a file for each run named by `{id}`.
   A column computed from others, as a total or a share, is a [block](#blocks), or is dropped.
   Each run's files go in a directory that the project's `.gitignore` ignores, which the first `[[run]]` makes, with `mkdir -p`, where the project's build does not.
   It gives each harness what makes its times good ones, a warm-up and ten samples at least, and gives a time that can only be taken once a source with `min_samples = 1`, which it asks the user for.
5. It plans the work as the project's own workflow says.
6. It writes the benchmarks, on fixed inputs, keeping those the project has, built as the project is released and with each result kept where the compiler can't drop it.
7. It runs `perfhistory init`, and writes the settings and the page, or adds the regions to a page that was there in place of its hand-written tables.
   To such a page it adds the template's sections "Machine" and "History", with the region `entries`, and the region `entry`, where it lacks them.
   Where the user wants charts, it offers a chart along the entries of the table that decides the project's speed, with its region under the page's "Current results", naming `panels` where its lines are too many or too different for one panel, `panels = "metrics"` for a time above its counts, a `metric` that is a list for up to three metrics of each line, and a band for each label, the range each key is expected in, and where the user wants the explorer, it sets `explorer` to a path that the project's `.gitignore` ignores.
   Where a key has a time and a count of instructions, it writes a `witness`.
   It asks the user which files can't move the benchmarks, and writes them as `unaffected`, with those under its patterns that can as `affected`.
   It asks what a chart's band is, and gives a chart whose band is a budget `warn = "above"`, and one whose band is a floor `warn = "below"`.
   Where the project has a history of its own from before, a record of its results over time in any form, as a CSV file, a harness's saved runs or dated sections of numbers in its page, it asks the user whether `perfhistory` takes it up: a CSV file with [the history](#the-history)'s columns, with or without `machine`, becomes the `history`, and a record of another form is written over under those columns by a program, which asks the user for what the record does not hold, or left as a record, at a path other than the `history`'s.
   Before any benchmark runs, it checks that the file is where `history` names, since a file that is not there is read as a history with no entry, reads it with `perfhistory compare`, and checks what [reading](#reading) does not: that each id and each date is of the history's form, that the entries are oldest first, since the latest is the id that appears last, and that the metrics have the names the sources give, since a metric of another name is another metric and nothing warns of it.
   A program mends each, with the user's agreement, and changes no number but to convert a unit to its metric's.
   It gives a file with no `machine` column one, with the name of the machine its entries were measured on, since the first write would give it `unnamed`, and step 8 gives this machine the same name where it is the same one; where it is another, it tells the user that the comparison holds the difference between the two.
   The first run then takes an id that no entry of the file has, in the place of `baseline` here and in the next step, and is read against the file's latest entry with `perfhistory compare --baseline` before it is recorded: a key that changed is renamed, in the source or in the file, a key of both with no row is a metric of another name, and a run that measures something other than the file's rows do is mended in its source, or by converting the file's unit.
   Then it runs the benchmarks with `perfhistory run baseline`, and shows the tables with `perfhistory report --baseline baseline`, mending a warning of a measurement by the run, and not by a setting, unless the user agrees.
   A run in which `run` warns that a command was paused is run again, here and in the steps after, before it is compared or recorded, and the user is told of a warning that the machine may sleep, and keeps it awake by hand or agrees to `--allow-sleep`.
8. It asks the user to name the machine in `PERFHISTORY_MACHINE`, and records the baseline with `perfhistory record baseline "The baseline"`.
   It changes the status line of a page that `init` wrote, which says the first entry is not yet recorded.
   Then it measures the noise, on a machine left alone, with `perfhistory noise`, which makes three runs more ([Measuring the noise](#measuring-the-noise)), and writes each table's as its `noise`, and a row's that was printed, in the place of any from before, and under the page's "Machine".
   Where the settings have a `witness` and a table's line gives the metric that vouches no noise, it adds one by hand, as `instructions = 1`, at each measuring.
   It tells the user of each warning: of a row that stands out, which keeps its noise, or is looked into as a benchmark that is not steady, or is given back to its table, whose noise is then the row's percent, and of an interval wider than the noise measured, which is mended by the benchmark or, if the user agrees, covered by the percent the warning gives, as its row's noise or, where most of a table's rows are warned of, as the table's; and it tells the user of a noise above 5%.
9. It adds to the project's conventions that `perfhistory needed --since <branch>`, `<branch>` being the one the change goes into, says whether the benchmarks are run for a change, and that where they are, `perfhistory run <id>` and then `perfhistory compare --baseline <id>`, under the id the change would be recorded as, say whether the change moved the numbers, and that a change which moved them records that run as an entry in the same commit.
   `needed` is asked on the change's own branch, or before the change is committed; where the maintainer records after a merge, `--since` names the commit that the branch was at before that merge, or before the first of the merges not yet measured; a file that `unaffected` does not name counts; and a warning of a stale pattern of `affected` is mended in the change that finds it.
   In a project that takes pull requests, the maintainer records the entry after the merge, on the machine the history names.
   It adds one rule for reading the marks of `compare`, at a change and at the run at the end of a plan alike, which says when the numbers moved, when a run is made again, and when a row marked `({witness} steady)` counts: only where a change of what the benchmarks time or read, or of how they are run, explains it; a change that adds or removes a benchmark, or a metric of one, records an entry whatever the marks, since `compare` has no row of what only one side has; the benchmarks are run with nothing else running; a run in which `run` warns that a command was paused is run again; and the noise is measured again, with `perfhistory noise`, when the machine changes, once an entry is recorded on the new one, and when a table, or a metric of one, is added.
   Once at the end of each plan, or before each release where the project has no plans, the benchmarks are run and compared whatever `needed` says, and a run that moved the numbers is recorded in a commit of its own.
   It adds too that `perfhistory page --check`, which compares no time and needs no extra, is run before a commit and in CI, in a job given no secret, since the check runs the project's blocks, and, with the user's agreement, adds the job to the project's CI where it has one.
   It adds too the version the project is set up for, with its tag, and that a newer one is taken up with the skill or as [Upgrading a project](upgrading.md) says.

For a project that is set up, one with a `perfhistory.toml`, the skill has a second list, "Upgrading a project", which does what [Upgrading a project](upgrading.md#moving-to-a-newer-version) says, with the user.
It checks that the version installed is the skill's, shows the install line where it is older, and stops where it is newer; it finds the version the project was set up for, by a tag, a version with no `v`, a commit or a link that the project names, or asks, and stops where any version that the project names is newer than its own; and it lists each Must of that page that applies to the project, whatever that version, and each May of the versions since that does, by the item's own test, the oldest version first, with each rule of step 9 that the project's conventions lack; it asks whether the project is of the kind that a rule names, as one that takes pull requests, where its docs and records do not say.
It plans the work as the project's own workflow says, and asks whether the upgrade is one change or two where the project's conventions keep the move of `perfhistory`'s version as a change of its own.
It does each Must, recording nothing for it, and shows the diff of each; it runs `perfhistory page --check`, and, where a Must changed a source and the user agrees, runs the benchmarks once and compares the run with the latest entry, recording nothing; and it fills the page with `perfhistory page` where the check finds it stale, telling the user of a number that the page shows differently, and removes an image that the page no longer names where the user agrees.
It reads an item whose test needs a run by `perfhistory report --baseline` of that run, of the last run of a measuring of the noise, or of a run that the user agrees to, and tells the user of one left untested.
It does each May that the user takes, by the step above that does the same for a new project, and records an entry for one where step 9's rules ask for it, under the history's name of the machine, with `--machine` where `PERFHISTORY_MACHINE` does not give that name.
It takes the upgrade to be made on the machine that the history's latest entry names, and tells the user so; where the variable names none and the history's name is not `unnamed`, it tells the user to set the variable to that name in their shell's profile.
It changes each text of the project that a May taken makes untrue; it changes each version that the project names, but for a dated record's, and gives the version's tag to a line that installs or runs `perfhistory` with none, where the user agrees; and it brings the rules of the project's conventions to step 9's, adding each that they lack, a rule of a kind of project only where the project is of it, with a rule of `--machine` where the user keeps a variable that names the history's machine otherwise, and beside the fullest statement of their rules where they state them in more than one place, and, with the user's agreement, the job of `perfhistory page --check` to a CI that has none.
It changes no value, id or date of the history, and records no entry for the upgrade itself.

## A worked example

A small project, set up as below, whose benchmarks have run under the baseline `first`.

### Its settings

```toml
page = "docs/benchmarks.md"
images = "docs/trend"

[[run]]
command = "python3 -c \"import pathlib; pathlib.Path('ran-{id}').write_text('', encoding='utf-8')\""

[[source]]
reader = "criterion"
path = "target/criterion"
min_samples = 1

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

[[chart]]
id = "times"
table = "search"
metric = "time_ns"
panels = "rows"

[[block]]
id = "words"
command = "python3 words.py"

[[artifact]]
from = "target/bounds.tsv"
to = "docs/bounds.tsv"
```

So the history is `docs/history.csv`.
The chart is this page's alone: the sample of the tests, `tests/sample/`, has none.

### What the harnesses left

criterion's files, each `benchmark.json` beside an `estimates.json`, under `target/criterion/`:

| Directory | `full_id` | `throughput` | `mean`: point, lower, upper | `slope` |
|---|---|---|---|---|
| `query/t4/small/first` | `query/t4/small` | `{"Elements": 16}` | 5376.0, 5280.0, 5488.0 | `null` |
| `query/t4/small/other` | `query/t4/small` | `{"Elements": 16}` | 4800.0, 4720.0, 4880.0 | `null` |
| `query/top10/small/first` | `query/top10/small` | `{"Elements": 16}` | 99999.0, 99999.0, 99999.0 | 21600.0, 21440.0, 21920.0 |
| `query/t4/large/first` | `query/t4/large` | `null` | 25100000.0, 24940000.0, 25300000.0 | absent |
| `extra/first` | `extra` | `null` | 1.0, 1.0, 1.0 | `null` |

The example leaves out the `sample.json` that criterion writes beside each, so its criterion source asks nothing of its times.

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

<!-- perfhistory:begin times -->

<!-- perfhistory:end times -->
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

It copies `target/bounds.tsv` to `docs/bounds.tsv`, writes three trend images and the chart's image, `docs/trend/times.svg`, and makes the page:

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

<!-- perfhistory:begin times -->

![times](trend/times.svg)

<!-- perfhistory:end times -->
```

Each trend image is the one point's: `{line}` empty and the dot at `cx="77.0" cy="10.0"`.
`query/top10/large` has no result, so its row is not shown.

The chart's model has the x text `first`; the lines `small` and `large`; `share_y` true, and so the one unit `ms`, the largest in which the greatest value, 25,100,000 ns, is 1 or more; and two panels, each with the label `ms`.
The panel `query/t4/*` has `query/t4/small`, of the line `small`, with the point 0.000336 and its bounds 0.00033 and 0.000343, and `query/t4/large`, of the line `large`, with 25.1 and 24.94 and 25.3.
The panel `query/top10/*` has `query/top10/small`, of the line `small`, with 0.00135 and 0.00134 and 0.00137.
With `share_y = false`, the first panel would have `ms` still and the second `µs`, with 1.35.
The image's last line is `<!-- perfhistory:{hash} -->`, with the model's hash, whose digits this page does not give.
