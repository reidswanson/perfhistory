"""`perfhistory.toml`, read and checked (`docs/spec.md`, "The settings")."""

import posixpath
import re
import shlex
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, NoReturn

from perfhistory.errors import PerfhistoryError
from perfhistory.formats import SIZE_UNITS, TIME_UNITS, slug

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
    explorer: str | None = None  # the explorer's file, as given, or None


# The TOML keys of each part, in the order of the example of docs/spec.md, "The settings".
TOP_KEYS = (
    "page",
    "history",
    "images",
    "explorer",
    "run",
    "source",
    "table",
    "block",
    "artifact",
)
RUN_KEYS = ("command",)
SOURCE_KEYS = ("reader", "path", "key", "rename", "per_element", "command")
TABLE_KEYS = ("id", "show", "over", "over_head", "labels", "columns", "rows")
COLUMN_KEYS = ("head", "key", "metric", "format", "unit")
ROW_KEYS = ("key", "label")
BLOCK_KEYS = ("id", "command")
ARTIFACT_KEYS = ("from", "to")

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
    blocks = tuple(
        _block(block, f"block[{i}]") for i, block in enumerate(_tables(data, "", "block"))
    )
    artifacts = tuple(
        _artifact(artifact, f"artifact[{i}]")
        for i, artifact in enumerate(_tables(data, "", "artifact"))
    )

    _check_ids(tables, blocks)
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
        explorer=explorer,
    )


def load_settings(root: Path) -> Settings:
    """The settings of `root/perfhistory.toml`, checked."""
    try:
        text = (root / SETTINGS).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        # a file that is not UTF-8 is not TOML (docs/spec.md, "The errors")
        _fail(str(error))
    return read_settings(text)


# The parts of the file, each checked in the order of docs/spec.md, "The errors".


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

    command = None
    if "command" in data:
        if not records or path is not None:
            _not_allowed(_at(where, "command"))
        command = _command(data, where, "command")

    return Source(reader, path, command, key, rename, per_element)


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

    return Table(table_id, show, over, over_head, labels, columns, rows)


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
    return Row(key, label)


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


def _check_ids(tables: tuple[Table, ...], blocks: tuple[Block, ...]) -> None:
    """No two of the tables and blocks share an id."""
    seen: set[str] = set()
    for part_id in [table.id for table in tables] + [block.id for block in blocks]:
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
    """A key of a row or a column: not empty, with no tab and no line break."""
    key = _not_empty(data, where, name)
    if key is not None and _has_tab_or_break(key):
        _must(_at(where, name), "a key with no tab and no line break")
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
