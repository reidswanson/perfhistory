"""`perfhistory.toml`, read and checked (`docs/spec.md`, "The settings")."""

import math
import posixpath
import re
import shlex
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, Literal, NoReturn

from perfhistory.errors import PerfhistoryError
from perfhistory.formats import SIZE_UNITS, TIME_UNITS, slug
from perfhistory.records import NUMBER

# The settings file's name, the one place it is written.
SETTINGS: Final = "perfhistory.toml"


@dataclass(frozen=True)
class Command:
    """A command of the settings, run with no shell."""

    text: str  # as written, and as every message gives it
    # split; `run` and a records source replace "{id}", in each, when they run
    arguments: tuple[str, ...]


@dataclass(frozen=True)
class Source:
    """Where a reader finds a harness's results."""

    reader: str  # "criterion", "gungraun" or "records"
    path: str | None  # a records source's with its "{id}", if it has one
    command: Command | None
    key: str  # "{function}/{id}" unless given, whatever the reader
    rename: tuple[tuple[re.Pattern[str], str], ...]
    per_element: bool  # unless given: True for criterion and gungraun, False for records
    min_samples: int = 10  # the TOML key `min_samples`, or 10


@dataclass(frozen=True)
class Column:
    """A column of a shown table."""

    head: str
    metric: str
    format: str | None
    unit: str | None
    key: str | None  # a pivot table's, with its "{}" and its "{row}"


@dataclass(frozen=True)
class Row:
    """A row of a table."""

    key: str  # with its "{}", if the table has over; a pivot table's is the text of "{row}"
    label: tuple[str, ...]
    # each metric's name and its noise, in the file's order; () without `noise`
    noise: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class Line:
    """A row of a table as it is shown, with the keys it stands for."""

    over: str | None  # the over text, if the table has over
    row: Row | None  # None in a pivot table with no rows
    keys: tuple[str, ...]  # a plain table's one key; a pivot table's, one for each column


@dataclass(frozen=True)
class Table:
    """A table of the settings, shown or hidden."""

    id: str
    show: bool
    over: tuple[str, ...] | None
    over_head: str | None
    labels: tuple[str, ...]
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    # each metric's name and its noise, in the file's order; () without `noise`
    noise: tuple[tuple[str, float], ...] = ()

    def lines(self) -> list[Line]:
        """Each row shown, in order, with the keys it stands for."""
        overs: tuple[str | None, ...] = self.over if self.over is not None else (None,)
        lines = []
        for over in overs:
            if self.pivot:
                rows: tuple[Row | None, ...] = self.rows if self.rows else (None,)
                for row in rows:
                    keys = tuple(
                        _key_of(column.key, over, row)
                        for column in self.columns
                        if column.key is not None
                    )
                    lines.append(Line(over, row, keys))
            else:
                for row in self.rows:
                    lines.append(Line(over, row, (_key_of(row.key, over, None),)))
        return lines

    @property
    def pivot(self) -> bool:
        """Whether a column of the table names its key."""
        return _is_pivot(self.columns)

    def key(self, line: Line, column: int) -> str:
        """The key that the column shows in the line.

        `column` counts the table's columns from 0, and `line` is one of `lines()`; the key is
        `line.keys[column]` in a pivot table, and `line.keys[0]` in a plain one.
        """
        return line.keys[column] if self.pivot else line.keys[0]


@dataclass(frozen=True)
class Block:
    """A region of the page that a program of the project's own fills."""

    id: str
    command: Command


@dataclass(frozen=True)
class Artifact:
    """A file that `record` copies."""

    source: str  # the settings' `from`
    to: str


@dataclass(frozen=True)
class Chart:
    """A chart of the settings: a table's metrics, drawn."""

    id: str
    table: str  # the id of a table of the settings
    metrics: tuple[str, ...]  # the TOML key `metric`: one to three, each once, in the order given
    x: str  # "entries" or "over"
    keys: tuple[str, ...] | None  # the labels kept, or None for every one
    panels: str | None  # "rows", "columns", "over" or "metrics": a panel for each, or None for one
    share_y: bool  # True unless given; False with `panels` "metrics", where it is not given
    last: int | None  # the last entries drawn, or None for every one
    relative: bool
    x_scale: str | None  # "linear" or "log": the x-axis of numbers, or None for evenly spaced texts
    unit: str | None
    y_scale: str  # "linear" unless given, or "log"
    band: tuple[float, float] | None  # the band of every label, in the metric's own unit
    # or, with a TOML table, each label and its band, in the order given
    bands: tuple[tuple[str, tuple[float, float]], ...]
    warn: str = "outside"  # "outside", "above", "below" or "none": the side `record` warns on


# `band` and `bands` are the one TOML key `band`: a pair gives the first, and a table the second.
# One of the two at most is given; without the key they are None and ().


@dataclass(frozen=True)
class Label:
    """A label of a table along an x-axis, with its parts (docs/spec.md, "The labels")."""

    text: str  # a key, or along over a key with * for its over text
    row: int | None  # the index of its row among the table's; None in a pivot table with no rows
    column: int | None  # in a pivot table, the index of its column, the first of its key; else None
    over: str | None  # along the entries of a table with over, its over text; else None


@dataclass(frozen=True)
class Settings:
    """The settings of a project."""

    page: str
    history: str
    images: str
    runs: tuple[Command, ...]
    sources: tuple[Source, ...]
    tables: tuple[Table, ...]
    blocks: tuple[Block, ...]
    artifacts: tuple[Artifact, ...]
    charts: tuple[Chart, ...] = ()
    explorer: str | None = None  # the explorer's file, as given, or None
    # each metric's name and its noise, in the file's order
    noise: tuple[tuple[str, float], ...] = ()
    # each metric's name and its witness's, in the file's order; () without `witness`
    witness: tuple[tuple[str, str], ...] = ()
    unaffected: tuple[str, ...] = ()  # the path patterns, in the file's order
    affected: tuple[str, ...] = ()


# The TOML keys of each part, in the order of the example of docs/spec.md, "The settings".
TOP_KEYS = (
    "page",
    "history",
    "images",
    "explorer",
    "noise",
    "witness",
    "unaffected",
    "affected",
    "run",
    "source",
    "table",
    "chart",
    "block",
    "artifact",
)
RUN_KEYS = ("command",)
SOURCE_KEYS = ("reader", "path", "key", "rename", "per_element", "min_samples", "command")
TABLE_KEYS = ("id", "show", "over", "over_head", "labels", "columns", "rows", "noise")
COLUMN_KEYS = ("head", "key", "metric", "format", "unit")
ROW_KEYS = ("key", "label", "noise")
BLOCK_KEYS = ("id", "command")
ARTIFACT_KEYS = ("from", "to")
CHART_KEYS = (
    "id",
    "table",
    "metric",
    "x",
    "keys",
    "panels",
    "share_y",
    "last",
    "relative",
    "x_scale",
    "unit",
    "y_scale",
    "band",
    "warn",
)

READERS = ("criterion", "gungraun", "records")
FORMATS = (
    "duration",
    "interval",
    "bytes",
    "count",
    "number",
    "percent",
    "ratio",
    "rate",
    "text",
    "code",
    "trend",
)
UNITS = {
    "duration": tuple(name for name, _ in TIME_UNITS),
    "bytes": tuple(name for name, _ in SIZE_UNITS),
    "interval": tuple(name for name, _ in TIME_UNITS + SIZE_UNITS),
}
OWN_REGIONS = ("entry", "entries")
CHART_XS = ("entries", "over")
CHART_PANELS = ("rows", "columns", "over", "metrics")
CHART_SCALES = ("linear", "log")
CHART_UNITS = UNITS["interval"]
CHART_WARNS = ("outside", "above", "below", "none")
# A chart of more than one metric has this many lines at most (docs/spec.md, "The rules").
MOST_LINES = 6

ID = re.compile(r"[a-z0-9_]+")
TREND_METRIC = re.compile(r"[A-Za-z0-9_]+")
TEMPLATE_FIELD = re.compile(r"\{(function|id|group|module)\}")

DEFAULT_KEY = "{function}/{id}"

# A TOML table, as tomllib gives it.
Data = dict[str, object]


def read_settings(text: str) -> Settings:
    """The settings of the text of a `perfhistory.toml`, checked."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        _fail(str(error))
    _unknown(data, "", TOP_KEYS)

    page = _path(data, "", "page")
    if page is None:
        _fail("page is missing")
    history = _path(data, "", "history")
    images = _path(data, "", "images", is_file=False)
    explorer = _path(data, "", "explorer")
    noise = _noise(data, "")
    witness = _witness(data)
    unaffected = _patterns(data, "unaffected")
    affected = _patterns(data, "affected")
    # an `unaffected` that is an empty list allows it (docs/spec.md, "The settings", "The rules")
    if "affected" in data and "unaffected" not in data:
        _not_allowed("affected")
    folder = posixpath.dirname(page)

    runs = tuple(_run(run, f"run[{i}]") for i, run in enumerate(_tables(data, "", "run")))
    sources = tuple(
        _source(source, f"source[{i}]")
        for i, source in enumerate(_tables(data, "", "source", required=True))
    )
    tables = tuple(
        _table(table, f"table[{i}]")
        for i, table in enumerate(_tables(data, "", "table", required=True))
    )
    charts = tuple(
        _chart(chart, f"chart[{i}]", tables) for i, chart in enumerate(_tables(data, "", "chart"))
    )
    blocks = tuple(
        _block(block, f"block[{i}]") for i, block in enumerate(_tables(data, "", "block"))
    )
    artifacts = tuple(
        _artifact(artifact, f"artifact[{i}]")
        for i, artifact in enumerate(_tables(data, "", "artifact"))
    )

    _check_ids(tables, charts, blocks)
    _check_rows(tables)
    _check_slugs(tables)
    if history is None:
        history = posixpath.join(folder, "history.csv")
    if images is None:
        images = posixpath.join(folder, "images")
    _check_paths(page, history, images, artifacts, explorer)

    return Settings(
        page=page,
        history=history,
        images=images,
        runs=runs,
        sources=sources,
        tables=tables,
        blocks=blocks,
        artifacts=artifacts,
        charts=charts,
        explorer=explorer,
        noise=noise,
        witness=witness,
        unaffected=unaffected,
        affected=affected,
    )


def load_settings(root: Path) -> Settings:
    """The settings of `root/perfhistory.toml`, checked."""
    try:
        text = (root / SETTINGS).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        # a file that is not UTF-8 is not TOML (docs/spec.md, "The errors")
        _fail(str(error))
    return read_settings(text)


@dataclass(frozen=True)
class KeyPlace:
    """Where a key stands in the settings: its table's place, and its row's, if it has a row."""

    table: int  # the place of its table in the settings' `tables`
    row: int | None  # its row's place in the table's `rows`; None in a pivot table with no rows


def key_places(settings: Settings) -> dict[str, KeyPlace]:
    """Each key that a table of the settings stands for, once, with its place.

    The keys are in the order of docs/spec.md, "Collecting", step 5, and a key met again keeps
    the place of the first line to stand for it.
    """
    places: dict[str, KeyPlace] = {}
    for index, table in enumerate(settings.tables):
        for line in table.lines():
            # the row by its place, found by identity: two rows that compare equal are two rows
            row = (
                None
                if line.row is None
                else next(i for i, other in enumerate(table.rows) if other is line.row)
            )
            for key in line.keys:
                places.setdefault(key, KeyPlace(index, row))
    return places


def key_noise(settings: Settings) -> dict[str, dict[str, float]]:
    """Each key's noise for each metric, for every key that a table of the settings stands for.

    docs/spec.md, "The rules": a key's noise for a metric is its row's, or else its table's,
    or else the top level's.
    """
    top = dict(settings.noise)
    noise: dict[str, dict[str, float]] = {}
    for key, place in key_places(settings).items():
        table = settings.tables[place.table]
        row = dict(table.rows[place.row].noise) if place.row is not None else {}
        noise[key] = top | dict(table.noise) | row
    return noise


def without_noise(settings: Settings) -> Settings:
    """The settings with no noise stated: none at the top level, in a table or in a row.

    Everything else is as it is (docs/spec.md, "Measuring the noise").
    """
    tables = tuple(
        replace(table, noise=(), rows=tuple(replace(row, noise=()) for row in table.rows))
        for table in settings.tables
    )
    return replace(settings, noise=(), tables=tables)


def holds_latest_alone(source: Source) -> bool:
    """Whether the source gives the same numbers whatever the baseline: its latest run's.

    docs/spec.md, "Measuring the noise".
    """
    # gungraun reads its latest summary whatever the baseline, and replaces no {id} of its path;
    # a records source reads a run only where {id}, which collecting replaces, reaches its path
    # or one of its command's arguments
    # (docs/spec.md, "gungraun", "records" and "Measuring the noise")
    if source.reader == "gungraun":
        return True
    if source.reader != "records":
        return False
    if source.command is not None:
        return not any("{id}" in argument for argument in source.command.arguments)
    assert source.path is not None
    return "{id}" not in source.path


# The labels, the panels' titles and the lines (docs/spec.md, "Charts", "The view"): the one
# place that makes them, for the checks of a chart here and for `charts.view`. Given a `panels`
# that the table can't have, as "columns" of a plain table, the three that take one may fail in
# any way; none is given "metrics", which is no part of a label.


def labels(table: Table, x: str) -> tuple[Label, ...]:
    """The labels of the table along `x`, "entries" or "over", in the table's order.

    They are the same whatever the history holds. Along "over" the table has `over`.
    """
    found: list[Label] = []
    if x == "entries":
        # the keys of each line shown, in the lines' order, a key met again passed over
        # (docs/spec.md, "The labels"); a row given twice, which `_check_rows` reports after the
        # charts, gives keys already met, so its index is never read
        seen: set[str] = set()
        for line in table.lines():
            row_index = None if line.row is None else table.rows.index(line.row)
            for (column_index, _), key in zip(_templates(table), line.keys, strict=True):
                if key not in seen:
                    seen.add(key)
                    found.append(Label(key, row_index, column_index, line.over))
    else:
        # a label for each row and column, a column of a key met before passed over
        firsts: dict[str, int | None] = {}
        for column_index, template in _templates(table):
            firsts.setdefault(template, column_index)
        rows: list[tuple[int | None, Row | None]] = list(enumerate(table.rows)) or [(None, None)]
        for row_index, row in rows:
            for template, column_index in firsts.items():
                text = _key_of(template, "*", row)
                found.append(Label(text, row_index, column_index, None))
    return tuple(found)


def label_key(label: Label, over: str) -> str:
    """The key that a label along "over" stands for at an over text of its table.

    A label along "entries" stands for its `text`.
    """
    # a key holds no * (docs/spec.md, "The rules"): a label along "over" has one *, its over
    # text's place, and a label along "entries" has none, and so is its own text
    return label.text.replace("*", over)


def panel_title(table: Table, label: Label, panels: str) -> str:
    """The title of the label's panel, with `panels` "rows", "columns" or "over"."""
    if panels == "rows":
        row = _row_of(table, label)
        # a pivot table's row key holds no {} (docs/spec.md, "The rules"), so is its own title
        return row.key.replace("{}", "*")
    if panels == "columns":
        return _column_of(table, label).replace("{row}", "*").replace("{}", "*")
    return _over_of(label)


def line_label(table: Table, label: Label, panels: str) -> str:
    """The label of the label's line, with `panels` "rows", "columns" or "over"."""
    if panels == "rows":
        if not table.pivot:
            return label.over or ""
        over = label.over if label.over is not None else "*"
        return _column_of(table, label).replace("{row}", "*").replace("{}", over)
    if panels == "columns":
        row = _row_of(table, label).key if label.row is not None else None
        return ", ".join(part for part in (row, label.over) if part is not None)
    if table.pivot:
        row = _row_of(table, label) if label.row is not None else None
        return _key_of(_column_of(table, label), "*", row)
    return _row_of(table, label).key.replace("{}", "*")


def line_parts(label: Label, panels: str) -> tuple[int | None, int | None, str | None]:
    """What tells a label's line from another: its `row`, `column` and `over`.

    That of `panels` is made None; two labels are one line when these are equal.
    """
    return (
        None if panels == "rows" else label.row,
        None if panels == "columns" else label.column,
        None if panels == "over" else label.over,
    )


def _templates(table: Table) -> list[tuple[int | None, str]]:
    """Each key template of a table, with its column's index in a pivot table, or None.

    A plain table's one template is `{row}`, which `_key_of` makes the row's own key.
    """
    if table.pivot:
        return [(i, column.key) for i, column in enumerate(table.columns) if column.key is not None]
    return [(None, "{row}")]


def _row_of(table: Table, label: Label) -> Row:
    """The row a label comes of; it has one."""
    if label.row is None:
        raise ValueError(f"the label {label.text} has no row")
    return table.rows[label.row]


def _column_of(table: Table, label: Label) -> str:
    """The key template of the column a label comes of; it has one."""
    key = table.columns[label.column].key if label.column is not None else None
    if key is None:
        raise ValueError(f"the label {label.text} has no column")
    return key


def _over_of(label: Label) -> str:
    """The over text of a label; it has one."""
    if label.over is None:
        raise ValueError(f"the label {label.text} has no over text")
    return label.over


# The parts of the file, each checked in the order of docs/spec.md, "The errors".


def _noise(data: Data, where: str) -> tuple[tuple[str, float], ...]:
    """The `noise` of the part `where`: each name with its number, in the file's order, or ().

    `where` is the part's name: "" for the top level, as `table[0]` for a table and
    `table[0].rows[1]` for a row.
    """
    here = _at(where, "noise")
    value = data.get("noise", {})
    if not isinstance(value, dict):
        _must(here, "a table of a number for each metric")
    noise = []
    for name, given in value.items():
        number = _finite(given)
        if number is None or number <= 0:
            # the name as TOML gives it (docs/spec.md, "The errors")
            _must(f'{here}["{name}"]', "a number above 0")
        noise.append((name, number))
    return tuple(noise)


def _witness(data: Data) -> tuple[tuple[str, str], ...]:
    """The top level's `witness`: each metric's name with its witness's, in the file's order, or ().

    The checks are those of docs/spec.md, "The errors", in its order: both of one name's before
    the next name's.
    """
    here = _at("", "witness")
    value = data.get("witness", {})
    if not isinstance(value, dict):
        _must(here, "a table of a metric for each metric")
    witness = []
    for name, given in value.items():
        # the name as TOML gives it (docs/spec.md, "The errors")
        where = f'{here}["{name}"]'
        if not isinstance(given, str) or given == "":
            _must(where, "a text that is not empty")
        if given == name:
            _must(where, "another metric")
        witness.append((name, given))
    return tuple(witness)


def _patterns(data: Data, key: str) -> tuple[str, ...]:
    """The path patterns of the top level's `key`, in the file's order, or () without it.

    docs/spec.md, "The settings".
    """
    if key not in data:
        return ()
    value = data[key]
    if not isinstance(value, list) or not all(_is_pattern(pattern) for pattern in value):
        _must(key, "a list of path patterns")
    return tuple(value)


def _is_pattern(value: object) -> bool:
    """Whether `value` is a path pattern.

    That is a text of parts with `/` between them, none empty or `.`, in which `**` stands only as
    a whole part (docs/spec.md, "The settings", "The rules").
    """
    if not isinstance(value, str):
        return False
    return all(
        part not in ("", ".") and ("**" not in part or part == "**") for part in value.split("/")
    )


def _source(data: Data, where: str) -> Source:
    """A source of the settings."""
    _unknown(data, where, SOURCE_KEYS)
    reader = _required_text(data, where, "reader")
    if reader not in READERS:
        _must(_at(where, "reader"), f"one of {', '.join(READERS)}")
    records = reader == "records"

    path = _not_empty(data, where, "path")
    if path is None and not (records and "command" in data):
        _missing(_at(where, "path"))

    key = DEFAULT_KEY
    if "key" in data:
        if reader != "gungraun":
            _not_allowed(_at(where, "key"))
        key = _required_text(data, where, "key")
        rest = TEMPLATE_FIELD.sub("", key)
        if "{" in rest or "}" in rest:
            _must(_at(where, "key"), "a template of {function}, {id}, {group} and {module}")

    rename = _rename(data, where)

    per_element = data.get("per_element", not records)
    if not isinstance(per_element, bool):
        _must(_at(where, "per_element"), "true or false")

    min_samples = data.get("min_samples", 10)
    if not isinstance(min_samples, int) or isinstance(min_samples, bool) or min_samples <= 0:
        _must(_at(where, "min_samples"), "a whole number above 0")

    command = None
    if "command" in data:
        if not records or path is not None:
            _not_allowed(_at(where, "command"))
        command = _command(data, where, "command")

    return Source(reader, path, command, key, rename, per_element, min_samples)


def _rename(data: Data, where: str) -> tuple[tuple[re.Pattern[str], str], ...]:
    """A source's `rename`, each pair's expression compiled."""
    value = data.get("rename", [])
    here = _at(where, "rename")
    if not isinstance(value, list) or not all(
        isinstance(pair, list) and len(pair) == 2 and all(isinstance(t, str) for t in pair)
        for pair in value
    ):
        _must(here, "a list of pairs of texts")
    pairs: list[tuple[str, str]] = [(pair[0], pair[1]) for pair in value]
    patterns = []
    for i, (expression, _) in enumerate(pairs):
        try:
            patterns.append(re.compile(expression))
        # a repetition too large, and groups nested too deep, are refused without re.error
        except (re.error, OverflowError, RecursionError):
            _must(f"{here}[{i}]", "a regular expression")
    for i, (pattern, (_, replacement)) in enumerate(zip(patterns, pairs, strict=True)):
        try:
            # the replacement is parsed before any match is looked for
            pattern.sub(replacement, "")
        except (re.error, IndexError):
            _must(f"{here}[{i}]", "a replacement its expression takes")
    return tuple(zip(patterns, (replacement for _, replacement in pairs), strict=True))


def _table(data: Data, where: str) -> Table:
    """A table of the settings."""
    _unknown(data, where, TABLE_KEYS)
    table_id = _id(data, where)

    show = data.get("show", True)
    if not isinstance(show, bool):
        _must(_at(where, "show"), "true or false")

    over = _over(data, where)

    columns_value = data.get("columns")
    rows_value = data.get("rows")
    pivot = isinstance(columns_value, list) and any(
        isinstance(column, dict) and "key" in column for column in columns_value
    )
    # rows of the wrong type count as rows, so that their own check reports them
    has_rows = rows_value is not None and rows_value != []

    over_head = None
    if show and over is not None:
        over_head = _cell_text(data, where, "over_head")
        if over_head is None:
            _missing(_at(where, "over_head"))
    elif "over_head" in data:
        _not_allowed(_at(where, "over_head"))

    labels: tuple[str, ...] = ()
    if "labels" in data:
        if not show or (pivot and not has_rows):
            _not_allowed(_at(where, "labels"))
        labels = _cell_texts(data, where, "labels")

    columns: tuple[Column, ...] = ()
    if not show:
        if "columns" in data:
            _not_allowed(_at(where, "columns"))
    else:
        columns = tuple(
            _column(column, f"{where}.columns[{i}]", over, pivot, has_rows)
            for i, column in enumerate(_tables(data, where, "columns", required=True))
        )

    rows = tuple(
        _row(row, f"{where}.rows[{i}]", show, over, labels, columns)
        for i, row in enumerate(_tables(data, where, "rows", required=not pivot))
    )

    # read after all its rows (docs/spec.md, "The errors")
    noise = _noise(data, where)

    return Table(table_id, show, over, over_head, labels, columns, rows, noise)


def _over(data: Data, where: str) -> tuple[str, ...] | None:
    """A table's `over`, or None when it has none."""
    if "over" not in data:
        return None
    here = _at(where, "over")
    over = _texts(data, where, "over")
    if not over:
        _missing(here)
    if any(text == "" for text in over):
        _must(here, "a list of texts that are not empty")
    if any("|" in text or "`" in text for text in over):
        _must(here, 'a list of texts with no "|" and no backtick')
    if any(_has_tab_or_break(text) for text in over):
        _must(here, "a list of texts with no tab and no line break")
    # a chart's label shows an over text as * (docs/spec.md, "The rules")
    if any("*" in text for text in over):
        _must(here, 'a list of texts with no "*"')
    return over


def _column(
    data: Data, where: str, over: tuple[str, ...] | None, pivot: bool, has_rows: bool
) -> Column:
    """A column of a shown table."""
    _unknown(data, where, COLUMN_KEYS)
    head = _cell_text(data, where, "head")
    if head is None:
        _missing(_at(where, "head"))
    is_trend = data.get("format") == "trend"

    key = None
    if pivot:
        key = _key(data, where, "key")
        if key is None:
            _missing(_at(where, "key"))
        here = _at(where, "key")
        if over is not None and key.count("{}") != 1:
            _must(here, 'a key with "{}" once')
        if over is None and "{}" in key:
            _must(here, 'a key with no "{}"')
        if has_rows and key.count("{row}") != 1:
            _must(here, 'a key with "{row}" once')
        if not has_rows and "{row}" in key:
            _must(here, 'a key with no "{row}"')
        if is_trend and not has_rows:
            _check_slug(here, [_key_of(key, text, None) for text in over or (None,)])

    metric = _not_empty(data, where, "metric")
    if metric is None:
        _missing(_at(where, "metric"))
    if is_trend and TREND_METRIC.fullmatch(metric) is None:
        _must(_at(where, "metric"), "letters, digits and _")

    format = _text(data, where, "format")
    if format is not None and format not in FORMATS:
        _must(_at(where, "format"), f"one of {', '.join(FORMATS)}")

    unit = None
    if "unit" in data:
        units = UNITS.get(format or "")
        if units is None:
            _not_allowed(_at(where, "unit"))
        unit = _required_text(data, where, "unit")
        if unit not in units:
            _must(_at(where, "unit"), f"one of {', '.join(units)}")

    return Column(head, metric, format, unit, key)


def _row(
    data: Data,
    where: str,
    show: bool,
    over: tuple[str, ...] | None,
    labels: tuple[str, ...],
    columns: tuple[Column, ...],
) -> Row:
    """A row of a table, whose shown columns are `columns`."""
    _unknown(data, where, ROW_KEYS)
    here = _at(where, "key")
    key = _key(data, where, "key")
    if key is None:
        _missing(here)
    trends = [column for column in columns if column.format == "trend"]
    if _is_pivot(columns):
        if "{}" in key:
            _must(here, 'a key with no "{}"')
        row = Row(key, ())
        _check_slug(
            here,
            [
                _key_of(column.key, text, row)
                for column in trends
                if column.key is not None
                for text in over or (None,)
            ],
        )
    else:
        if over is not None and key.count("{}") != 1:
            _must(here, 'a key with "{}" once')
        if over is None and "{}" in key:
            _must(here, 'a key with no "{}"')
        if trends:
            _check_slug(here, [_key_of(key, text, None) for text in over or (None,)])

    label: tuple[str, ...] = ()
    if not show:
        if "label" in data:
            _not_allowed(_at(where, "label"))
    elif labels or "label" in data:
        if "label" not in data:
            _missing(_at(where, "label"))
        label = _texts(data, where, "label")
        if len(label) != len(labels):
            _must(_at(where, "label"), f"a list of {len(labels)} texts")
        label = _cell_texts(data, where, "label")
    # read after its label (docs/spec.md, "The errors")
    return Row(key, label, _noise(data, where))


def _chart(data: Data, where: str, tables: tuple[Table, ...]) -> Chart:
    """A chart of the settings, checked against the first of `tables` of the id it names.

    Its TOML keys are checked in the order of the example, each its value first, then its being
    allowed beside the keys before it, then what it must be against the table
    (`docs/spec.md`, "The errors").
    """
    _unknown(data, where, CHART_KEYS)
    chart_id = _id(data, where)

    if "table" not in data:
        _missing(_at(where, "table"))
    table = next((t for t in tables if t.id == data["table"]), None)
    if table is None:
        _must(_at(where, "table"), "a table's id")

    metrics = _chart_metrics(data, where)

    x = _one_of(data, where, "x", CHART_XS) if "x" in data else "entries"
    if x == "over" and table.over is None:
        _must(_at(where, "x"), f"entries, since the table {table.id} has no over")
    found = labels(table, x)
    texts = [label.text for label in found]

    keys = None
    if "keys" in data:
        keys = tuple(dict.fromkeys(_texts(data, where, "keys")))
        if not keys:
            _missing(_at(where, "keys"))
        if any(key not in texts for key in keys):
            _not_labels(_at(where, "keys"), table, x)

    panels = _chart_panels(data, where, table, x)
    if panels != "metrics":
        _check_lines(where, found, metrics, keys, panels)

    share_y = panels != "metrics"
    if "share_y" in data:
        share_y = data["share_y"]
        if not isinstance(share_y, bool):
            _must(_at(where, "share_y"), "true or false")
        if panels in (None, "metrics"):
            _not_allowed(_at(where, "share_y"))

    last = None
    if "last" in data:
        last = data["last"]
        if not isinstance(last, int) or isinstance(last, bool) or last <= 0:
            _must(_at(where, "last"), "a whole number above 0")
        if x != "entries":
            _not_allowed(_at(where, "last"))

    relative = data.get("relative", False)
    if not isinstance(relative, bool):
        _must(_at(where, "relative"), "true or false")
    if "relative" in data and x != "entries":
        _not_allowed(_at(where, "relative"))

    x_scale = None
    if "x_scale" in data:
        x_scale = _one_of(data, where, "x_scale", CHART_SCALES)
        if x != "over":
            _not_allowed(_at(where, "x_scale"))
        _check_numbers(_at(where, "x_scale"), table, x_scale)

    # a unit and a band are of one metric's values as they are (docs/spec.md, "The rules")
    of_one_unit = not relative and panels != "metrics"
    unit = None
    if "unit" in data:
        unit = _one_of(data, where, "unit", CHART_UNITS)
        if not of_one_unit:
            _not_allowed(_at(where, "unit"))

    y_scale = "linear"
    if "y_scale" in data:
        y_scale = _one_of(data, where, "y_scale", CHART_SCALES)

    band = None
    bands: tuple[tuple[str, tuple[float, float]], ...] = ()
    if "band" in data:
        here = _at(where, "band")
        value = data["band"]
        # its value, a table or a pair, is checked before its being allowed
        if isinstance(value, dict):
            if not of_one_unit:
                _not_allowed(here)
            bands = _bands(here, value, table, x, texts, keys, y_scale)
        else:
            band = _pair(here, value)
            if not of_one_unit:
                _not_allowed(here)
            _check_above_0(here, band, y_scale)

    warn = "outside"
    if "warn" in data:
        warn = _one_of(data, where, "warn", CHART_WARNS)
        if band is None and not bands:
            _not_allowed(_at(where, "warn"))

    return Chart(
        id=chart_id,
        table=table.id,
        metrics=metrics,
        x=x,
        keys=keys,
        panels=panels,
        share_y=share_y,
        last=last,
        relative=relative,
        x_scale=x_scale,
        unit=unit,
        y_scale=y_scale,
        band=band,
        bands=bands,
        warn=warn,
    )


def _chart_metrics(data: Data, where: str) -> tuple[str, ...]:
    """A chart's `metric`: a text, or a list of one to three texts, each once."""
    here = _at(where, "metric")
    if "metric" not in data:
        _missing(here)
    value = data["metric"]
    if isinstance(value, list):
        if not all(isinstance(metric, str) and metric for metric in value):
            _must(here, "a list of one to three texts that are not empty")
        # a repeat is dropped where it stands before the texts are counted
        metrics = tuple(dict.fromkeys(value))
        if not 1 <= len(metrics) <= 3:
            _must(here, "a list of one to three texts that are not empty")
        return metrics
    if not isinstance(value, str) or not value:
        _must(here, "a text that is not empty")
    return (value,)


def _chart_panels(data: Data, where: str, table: Table, x: str) -> str | None:
    """A chart's `panels`, a dimension its table has and that is not its `x`, or None."""
    if "panels" not in data:
        return None
    here = _at(where, "panels")
    panels = _one_of(data, where, "panels", CHART_PANELS)
    if panels == "over" and x == "over":
        _must(here, "rows or columns, since the chart's x is over")
    if panels == "rows" and not table.rows:
        _fail(f"{here} must not be rows, since the table {table.id} has no rows")
    if panels == "columns" and not table.pivot:
        _fail(f"{here} must not be columns, since the table {table.id} is not a pivot table")
    if panels == "over" and table.over is None:
        _fail(f"{here} must not be over, since the table {table.id} has no over")
    return panels


def _check_lines(
    where: str,
    found: tuple[Label, ...],
    metrics: tuple[str, ...],
    keys: tuple[str, ...] | None,
    panels: str | None,
) -> None:
    """Raises when a chart's metrics, which share a y-axis, are of two kinds or have too many lines.

    `found` are the labels of the chart's table along its `x`, and `panels` is not "metrics"; the
    lines are those of the labels the chart keeps (`docs/spec.md`, "The panels and the lines").
    """
    here = _at(where, "metric")
    if len({_kind(metric) for metric in metrics}) > 1:
        _must(here, "metrics of one unit")
    if len(metrics) == 1:
        return
    kept = [label for label in found if keys is None or label.text in keys]
    if panels is None:
        lines = len(kept)
    else:
        lines = len({line_parts(label, panels) for label in kept})
    if lines > MOST_LINES:
        _must(here, f"one metric, since the chart has {lines} lines")


def _kind(metric: str) -> str:
    """The kind of a metric by its name: a time, a size, or neither."""
    if metric.endswith("_ns"):
        return "time"
    if metric.endswith("_bytes"):
        return "size"
    return "other"


def _check_numbers(where: str, table: Table, x_scale: str) -> None:
    """Raises unless the table's over texts are numbers that increase, above 0 for a log scale."""
    over = table.over or ()
    if not all(NUMBER.fullmatch(text) and math.isfinite(float(text)) for text in over):
        _fail(f"{where} needs every over text of the table {table.id} to be a number")
    numbers = [float(text) for text in over]
    if any(a >= b for a, b in zip(numbers, numbers[1:], strict=False)):
        _fail(f"{where} needs the over texts of the table {table.id} to increase")
    if x_scale == "log":
        for text, number in zip(over, numbers, strict=True):
            if number <= 0:
                problem = f"is log, and the over text {text} of the table {table.id} is not above 0"
                _fail(f"{where} {problem}")


def _pair(where: str, value: object) -> tuple[float, float]:
    """A band's pair: two numbers, the first not the greater, each a `float`."""
    if isinstance(value, list) and len(value) == 2:
        numbers = [_finite(number) for number in value]
        low, high = numbers
        if low is not None and high is not None and low <= high:
            return (low, high)
    _must(where, "two numbers, the first not the greater")


def _finite(value: object) -> float | None:
    """A TOML integer or float as a `float`; None if it is neither or its `float` is not finite."""
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except OverflowError:
        # an integer too large for a float
        return None
    return number if math.isfinite(number) else None


def _check_above_0(where: str, pair: tuple[float, float], y_scale: str) -> None:
    """Raises when a band's pair, of a log y_scale, has a number not above 0."""
    if y_scale == "log" and pair[0] <= 0:
        _must(where, "two numbers above 0")


def _bands(
    where: str,
    value: Data,
    table: Table,
    x: str,
    texts: list[str],
    keys: tuple[str, ...] | None,
    y_scale: str,
) -> tuple[tuple[str, tuple[float, float]], ...]:
    """A chart's `band` that is a table: each label whole, in the file's order, with its pair.

    `texts` are the texts of the labels of the chart's table along its `x`.
    """
    if not value:
        _missing(where)
    bands = []
    for label, given in value.items():
        pair = _pair(f'{where}["{label}"]', given)
        _check_above_0(f'{where}["{label}"]', pair, y_scale)
        if label not in texts:
            _not_labels(where, table, x)
        if keys is not None and label not in keys:
            _must(where, "among the chart's keys")
        bands.append((label, pair))
    return tuple(bands)


def _not_labels(where: str, table: Table, x: str) -> NoReturn:
    """Raises the error of a text that is no label of a chart's table along its `x`."""
    if x == "over":
        _must(where, f"keys of the table {table.id}, with * for its over text")
    _must(where, f"keys of the table {table.id}")


def _one_of(data: Data, where: str, key: str, values: tuple[str, ...]) -> str:
    """A TOML key of a chart, which the part has, that is one of `values`.

    Any other value, one that is not a text included, is refused with its row's message.
    """
    value = data[key]
    if not isinstance(value, str) or value not in values:
        _must(_at(where, key), f"one of {', '.join(values)}")
    return value


def _block(data: Data, where: str) -> Block:
    """A block of the settings."""
    _unknown(data, where, BLOCK_KEYS)
    block_id = _id(data, where)
    return Block(block_id, _command(data, where, "command"))


def _artifact(data: Data, where: str) -> Artifact:
    """An artifact of the settings."""
    _unknown(data, where, ARTIFACT_KEYS)
    source = _not_empty(data, where, "from")
    if source is None:
        _missing(_at(where, "from"))
    to = _path(data, where, "to")
    if to is None:
        _missing(_at(where, "to"))
    return Artifact(source, to)


def _run(data: Data, where: str) -> Command:
    """A run of the settings."""
    _unknown(data, where, RUN_KEYS)
    return _command(data, where, "command")


# The conditions of the whole file, looked for last.


def _check_ids(
    tables: tuple[Table, ...], charts: tuple[Chart, ...], blocks: tuple[Block, ...]
) -> None:
    """No two of the tables, charts and blocks share an id."""
    seen: set[str] = set()
    for part_id in [part.id for part in (*tables, *charts, *blocks)]:
        if part_id in seen:
            _fail(f"the id {part_id} is used twice")
        seen.add(part_id)


def _check_rows(tables: tuple[Table, ...]) -> None:
    """No two rows of the file stand for the same key."""
    seen: set[str] = set()
    for table in tables:
        for line in table.lines():
            for key in dict.fromkeys(line.keys):
                if key in seen:
                    _fail(f"the key {key} is in two rows")
                seen.add(key)


def _check_slugs(tables: tuple[Table, ...]) -> None:
    """No two keys that trend columns show share a slug."""
    seen: dict[str, str] = {}
    for table in tables:
        trends = [i for i, column in enumerate(table.columns) if column.format == "trend"]
        if not trends:
            continue
        for line in table.lines():
            for key in (table.key(line, i) for i in trends):
                other = seen.setdefault(slug(key), key)
                if other != key:
                    _fail(f"the keys {other} and {key} share the trend image name {slug(key)}")


@dataclass(frozen=True)
class _Place:
    """A path that a command writes or must leave as it is (`docs/spec.md`, "The rules")."""

    name: str  # as a message gives it
    path: str  # compared: normalized, and its case folded
    kind: Literal["kept", "file", "directory"]
    may_be_inside_images: bool  # perfhistory.toml, page and history: images may hold it


def _check_paths(
    page: str,
    history: str,
    images: str,
    artifacts: tuple[Artifact, ...],
    explorer: str | None,
) -> None:
    """No place is another, or another's `.tmp` file, or inside either.

    But `perfhistory.toml`, the page and the history may be inside `images` where none is an
    image's path or inside one (`docs/spec.md`, "The rules").
    """
    _check_places(_places(page, history, images, artifacts, explorer))


def _places(
    page: str,
    history: str,
    images: str,
    artifacts: tuple[Artifact, ...],
    explorer: str | None,
) -> list[_Place]:
    """The places of the settings, in the order they are looked at."""
    return [
        _Place(SETTINGS, SETTINGS, "kept", may_be_inside_images=True),
        _Place("page", _compared(page), "file", may_be_inside_images=True),
        _Place("history", _compared(history), "file", may_be_inside_images=True),
        *(
            _Place(f"artifact[{i}].to", _compared(artifact.to), "file", may_be_inside_images=False)
            for i, artifact in enumerate(artifacts)
        ),
        *(
            [_Place("explorer", _compared(explorer), "file", may_be_inside_images=False)]
            if explorer is not None
            else []
        ),
        _Place("images", _compared(images), "directory", may_be_inside_images=False),
    ]


def _check_places(places: list[_Place]) -> None:
    """Raises the first fault of two places, each looked at against those before it."""
    for at, p in enumerate(places):
        for q in places[:at]:
            _check_pair(p, q)


def _check_pair(p: _Place, q: _Place) -> None:
    """Raises the first fault of a place `p` and a place `q` before it.

    The faults are looked for in the order of `docs/spec.md`, "The errors".
    """
    p_tmp = f"{p.path}.tmp" if p.kind == "file" else None
    q_tmp = f"{q.path}.tmp" if q.kind == "file" else None
    if p.path == q.path:
        _fail(f"{p.name} is the same path as {q.name}")
    if p.path == q_tmp:
        _fail(f"{p.name} is the same path as the .tmp file of {q.name}")
    if q.path == p_tmp:
        _fail(f"{q.name} is the same path as the .tmp file of {p.name}")
    if _is_inside(p.path, q.path):
        _fail(f"{p.name} is inside {q.name}")
    if _is_inside(q.path, p.path):
        if p.kind == "directory" and q.may_be_inside_images:
            # page, history or perfhistory.toml inside images: allowed where none is an image's
            # path (docs/spec.md, "The rules")
            image = _trend_image(q.path, p.path)
            if image == "is":
                _fail(f"{q.name} is an image's path")
            if image == "inside":
                _fail(f"{q.name} is inside an image's path")
        else:
            _fail(f"{q.name} is inside {p.name}")
    if q_tmp is not None and _is_inside(p.path, q_tmp):
        _fail(f"{p.name} is inside the .tmp file of {q.name}")
    if p_tmp is not None and _is_inside(q.path, p_tmp):
        _fail(f"{q.name} is inside the .tmp file of {p.name}")


def _is_inside(path: str, outer: str) -> bool:
    """Whether a compared path is below the compared `outer`; every path but `.` is inside `.`."""
    return (outer == "." and path != ".") or path.startswith(f"{outer}/")


def _trend_image(path: str, folder: str) -> Literal["is", "inside"] | None:
    """`"is"` when a compared path is an image's path, `"inside"` when inside one, or None.

    The path is inside the compared `folder`, which is `images`. An image's path is a file of
    `images` itself whose name ends with `.svg`: the part of the path right after `folder`
    (`docs/spec.md`, "The rules").
    """
    rest = path if folder == "." else path.removeprefix(f"{folder}/")
    parts = rest.split("/")
    if not parts[0].endswith(".svg"):
        return None
    return "is" if len(parts) == 1 else "inside"


def _compared(path: str) -> str:
    """A path written, as it is compared with another: normalized, and its case folded."""
    return posixpath.normpath(path).casefold()


# Helpers.


def _fail(problem: str) -> NoReturn:
    """Raises the error of the settings whose problem is `problem`."""
    raise PerfhistoryError(f"{SETTINGS}: {problem}")


def _must(where: str, what: str) -> NoReturn:
    """Raises the error of a value of the wrong type, or not one of those allowed."""
    _fail(f"{where} must be {what}")


def _missing(where: str) -> NoReturn:
    """Raises the error of a required TOML key that is absent, or a list with no item."""
    _fail(f"{where} is missing")


def _not_allowed(where: str) -> NoReturn:
    """Raises the error of a TOML key given where a rule forbids it."""
    _fail(f"{where} is not allowed here")


def _at(where: str, key: str) -> str:
    """The name of the TOML key `key` of the part `where`."""
    return f"{where}.{key}" if where else key


def _unknown(data: Data, where: str, known: tuple[str, ...]) -> None:
    """Raises for the first TOML key of a part, in the file's order, that it does not know.

    A `trends` at the top level, the name of `images` in 0.1, is such a key with a message of
    its own (`docs/spec.md`, "The errors").
    """
    for key in data:
        if key not in known:
            if not where and key == "trends":
                _fail("trends is named images since 0.2.0")
            _fail(f"unknown key {_at(where, key)}")


def _has_tab_or_break(text: str) -> bool:
    """Whether `text` holds a tab or a line break."""
    return any(character in text for character in "\t\n\r")


def _text(data: Data, where: str, key: str) -> str | None:
    """A text of the part, or None when it is absent."""
    if key not in data:
        return None
    value = data[key]
    if not isinstance(value, str):
        _must(_at(where, key), "a text")
    return value


def _required_text(data: Data, where: str, key: str) -> str:
    """A text of the part, which it must have."""
    text = _text(data, where, key)
    if text is None:
        _missing(_at(where, key))
    return text


def _not_empty(data: Data, where: str, key: str) -> str | None:
    """A text of the part that is not empty, or None when it is absent."""
    text = _text(data, where, key)
    if text == "":
        _must(_at(where, key), "a text that is not empty")
    return text


def _key(data: Data, where: str, name: str) -> str | None:
    """A key of a row or a column: not empty, with no tab, no line break and no `*`."""
    key = _not_empty(data, where, name)
    if key is not None and _has_tab_or_break(key):
        _must(_at(where, name), "a key with no tab and no line break")
    # a chart's label shows an over text as * (docs/spec.md, "The rules")
    if key is not None and "*" in key:
        _must(_at(where, name), 'a key with no "*"')
    return key


def _path(data: Data, where: str, key: str, is_file: bool = True) -> str | None:
    """A path that perfhistory writes, below the root, or None when it is absent.

    A file's path is not the root itself; a directory's, as `images` is, may be
    (`docs/spec.md`, "The rules").
    """
    path = _not_empty(data, where, key)
    if path is not None and (
        path.startswith("/")
        or "\\" in path
        or ":" in path
        or ".." in path.split("/")
        or (is_file and posixpath.normpath(path) == ".")
    ):
        _must(_at(where, key), "a path below the root")
    return path


def _cell_text(data: Data, where: str, key: str) -> str | None:
    """A text shown in a table's cell, or None when it is absent."""
    text = _text(data, where, key)
    if text is not None and "|" in text:
        _must(_at(where, key), 'a text with no "|"')
    if text is not None and _has_tab_or_break(text):
        _must(_at(where, key), "a text with no tab and no line break")
    return text


def _texts(data: Data, where: str, key: str) -> tuple[str, ...]:
    """A list of texts of the part, which it has."""
    value = data[key]
    if not isinstance(value, list) or not all(isinstance(text, str) for text in value):
        _must(_at(where, key), "a list of texts")
    return tuple(value)


def _cell_texts(data: Data, where: str, key: str) -> tuple[str, ...]:
    """A list of texts, each shown in a table's cell, which the part has."""
    texts = _texts(data, where, key)
    if any("|" in text for text in texts):
        _must(_at(where, key), 'a list of texts with no "|"')
    if any(_has_tab_or_break(text) for text in texts):
        _must(_at(where, key), "a list of texts with no tab and no line break")
    return texts


def _tables(data: Data, where: str, key: str, required: bool = False) -> list[Data]:
    """A list of TOML tables of the part, with one at least when it is required."""
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        _must(_at(where, key), "a list of tables")
    if required and not value:
        _missing(_at(where, key))
    return value


def _id(data: Data, where: str) -> str:
    """The id of a table or a block."""
    part_id = _required_text(data, where, "id")
    if ID.fullmatch(part_id) is None:
        _must(_at(where, "id"), "letters a to z, digits and _")
    if part_id in OWN_REGIONS:
        _fail(f"{_at(where, 'id')} is a region of perfhistory's own")
    return part_id


def _command(data: Data, where: str, key: str) -> Command:
    """A command of the part, which it has, split as a POSIX shell would."""
    text = _required_text(data, where, key)
    try:
        arguments = shlex.split(text)
    except ValueError:
        arguments = []
    if not arguments:
        _must(_at(where, key), "a command")
    return Command(text, tuple(arguments))


def _key_of(template: str, over: str | None, row: Row | None) -> str:
    """A key that a template of a row or a column stands for, at an over text and a row."""
    key = template
    if row is not None:
        key = key.replace("{row}", row.key)
    if over is not None:
        key = key.replace("{}", over)
    return key


def _is_pivot(columns: tuple[Column, ...]) -> bool:
    """Whether a table of these columns is a pivot one: a column of it names its key."""
    return any(column.key is not None for column in columns)


def _check_slug(where: str, keys: list[str]) -> None:
    """Raises when a key that a trend column shows has an empty slug."""
    if any(slug(key) == "" for key in keys):
        _must(where, "a key with a letter or a digit")
