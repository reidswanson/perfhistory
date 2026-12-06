"""The history file, written and read, and the artifacts (`docs/spec.md`, "The history")."""

import csv
import dataclasses
import io
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from perfhistory.collect import Result
from perfhistory.errors import PerfhistoryError
from perfhistory.formats import history_value, value_field
from perfhistory.records import Metric, Value, read_field
from perfhistory.settings import Settings

HEADER: Final = [
    "id",
    "date",
    "machine",
    "entry",
    "section",
    "key",
    "metric",
    "value",
    "low",
    "high",
]
# The columns as perfhistory writes them; a file may lack `machine`, and may have others
# (docs/spec.md, "The history").

# The machine of every entry of a file with no `machine` column (docs/spec.md, "Reading").
UNNAMED: Final = "unnamed"

# The longest field that csv reads, set before reading the history (docs/spec.md, "Reading").
FIELD_SIZE_LIMIT: Final = 2**31 - 1


@dataclass(frozen=True)
class Entry:
    """One entry of the history: its id, date, machine, text and results."""

    id: str
    date: str
    machine: str
    text: str
    results: tuple[Result, ...]  # in the rows' order


@dataclass(frozen=True)
class History:
    """The entries of the history."""

    entries: tuple[Entry, ...]  # in order; the latest last

    def points(self, key: str, metric: str) -> list[float]:
        """The metric's numbers over the entries that have it as one, in order."""
        points: list[float] = []
        for entry in self.entries:
            for result in entry.results:
                if result.key != key or metric not in result.metrics:
                    continue
                value = result.metrics[metric].value
                if not isinstance(value, str):
                    points.append(value)
        return points


@dataclass(frozen=True)
class _File:
    """A history file as it was read: its columns, its rows' fields by column, and its entries."""

    columns: list[str]
    rows: list[dict[str, str]]
    history: History


def read_history(text: str, path: str) -> History:
    """The history in a file's text; `path` is the file's, as the errors name it."""
    return _parse(text, path).history


def load_history(root: Path, settings: Settings) -> History:
    """The history of the settings' file under `root`, with no entry when there is no file."""
    return _load(root, settings).history


def record_entry(root: Path, settings: Settings, entry: Entry) -> None:
    """Records an entry in the history, replacing every row of its id, and copies the artifacts."""
    file = _load(root, settings)
    check_entry(entry.id, entry.results)
    for artifact in settings.artifacts:
        if not (root / artifact.source).is_file():
            raise PerfhistoryError(f"missing result: {artifact.source}; run the benchmarks first")
    # docs/spec.md, "Writing": the other ids' rows as they were, then the entry's
    rows = [row for row in file.rows if row["id"] != entry.id]
    for result in entry.results:
        for name, metric in result.metrics.items():
            fields = [
                entry.id,
                entry.date,
                entry.machine,
                entry.text,
                result.section,
                result.key,
                name,
                value_field(metric),
                history_value(metric.low),
                history_value(metric.high),
            ]
            rows.append(dict(zip(HEADER, fields, strict=True)))
    writes = [
        (root / artifact.to, (root / artifact.source).read_bytes())
        for artifact in settings.artifacts
    ]
    # the history last, so that a move that fails leaves it as it was
    writes.append((root / settings.history, _write(file.columns, rows).encode("utf-8")))
    write_all(writes)


def with_entry(history: History, entry: Entry) -> History:
    """The history as reading it would give it once `record_entry` has recorded the entry.

    `docs/spec.md`, "Writing": the entries of the other ids stay in their order, and the entry
    follows them, each of its results as `as_recorded` gives it.
    """
    recorded = dataclasses.replace(entry, results=tuple(as_recorded(r) for r in entry.results))
    return History((*(old for old in history.entries if old.id != entry.id), recorded))


def check_entry(entry_id: str, results: Sequence[Result]) -> None:
    """Raises when an entry of these results has none (`docs/spec.md`, "Writing").

    An entry of no rows would remove its id from the history.
    """
    if not results:
        raise PerfhistoryError(f"no result to record for {entry_id}")


def rename_key(root: Path, settings: Settings, old: str, new: str) -> int:
    """Gives every row of the history whose key is `old` the key `new`: the rows changed."""
    file = _load(root, settings)
    changed = sum(row["key"] == old for row in file.rows)
    if changed == 0:
        raise PerfhistoryError(f"no key {old} in {settings.history}")
    for entry in file.history.entries:
        keys = {result.key for result in entry.results}
        if old in keys and new in keys:
            raise PerfhistoryError(f"the entry {entry.id} has both {old} and {new}")
    rows = [row | {"key": new} if row["key"] == old else row for row in file.rows]
    text = _write(file.columns, rows)
    write_all([(root / settings.history, text.encode("utf-8"))])
    return changed


def _load(root: Path, settings: Settings) -> _File:
    """The settings' history file under `root` as it was read, empty when there is no file."""
    path = root / settings.history
    if not path.exists():
        return _File(list(HEADER), [], History(()))
    # docs/spec.md, "The command": the history is read by csv with its line ends as they are
    with open(path, encoding="utf-8", newline="") as stream:
        return _parse(stream.read(), settings.history)


def _parse(text: str, path: str) -> _File:
    """A history file's text as it was read; `path` names it in an error."""
    # docs/spec.md, "Reading": a field of any length is read, where csv's default limit is
    # 131072 characters; the largest C long of every platform, which sys.maxsize is not on Windows
    csv.field_size_limit(FIELD_SIZE_LIMIT)
    reader = csv.reader(io.StringIO(text, newline=""))
    columns = next(reader, [])
    # docs/spec.md, "Reading": a missing column first, then one named twice
    for column in HEADER:
        if column != "machine" and column not in columns:
            raise PerfhistoryError(f"{path}: the header has no column {column}")
    for index, column in enumerate(columns):
        if column in columns[:index]:
            raise PerfhistoryError(f"{path}: the header has the column {column} twice")

    rows: list[dict[str, str]] = []
    # each entry's first row, and its results by key, in the order they first appear
    firsts: dict[str, dict[str, str]] = {}
    results: dict[str, dict[str, Result]] = {}
    for fields in reader:
        if not fields:
            # an empty line, which csv.reader has counted
            continue
        where = f"{path}:{reader.line_num}"
        if len(fields) != len(columns):
            raise PerfhistoryError(f"{where}: expected {len(columns)} fields")
        row = dict(zip(columns, fields, strict=True))
        # docs/spec.md, "Reading": each field of the ten columns is one line, as the page's
        # tables and a block's records text need; a column of the project's own may hold any
        for column in HEADER:
            if "\n" in row.get(column, "") or "\r" in row.get(column, ""):
                raise PerfhistoryError(f"{where}: {column} holds a line break")
        metric = _metric(row, where)
        entry = results.setdefault(row["id"], {})
        firsts.setdefault(row["id"], row)
        result = entry.setdefault(row["key"], Result(row["section"], row["key"], {}))
        if row["metric"] in result.metrics:
            raise PerfhistoryError(
                f"{where}: {row['metric']} of {row['key']} is given twice in the entry {row['id']}"
            )
        result.metrics[row["metric"]] = metric
        rows.append(row)

    entries = tuple(
        Entry(
            entry_id,
            first["date"],
            first.get("machine", UNNAMED),
            first["entry"],
            tuple(results[entry_id].values()),
        )
        for entry_id, first in firsts.items()
    )
    return _File(columns, rows, History(entries))


def _metric(row: dict[str, str], where: str) -> Metric:
    """The metric of a row, checked in the order of `docs/spec.md`, "Reading"."""
    if row["value"] == "":
        raise PerfhistoryError(f"{where}: value is empty")
    read: dict[str, Value] = {}
    for column in ("value", "low", "high"):
        try:
            read[column] = read_field(row[column])
        except ValueError:
            raise PerfhistoryError(f"{where}: {column} has more than 640 digits") from None
    value = read["value"]
    if isinstance(value, str) and (row["low"] != "" or row["high"] != ""):
        raise PerfhistoryError(f"{where}: low and high must be empty for a text")
    bounds: list[float | None] = []
    for column in ("low", "high"):
        bound = read[column]
        if row[column] == "":
            bounds.append(None)
        elif isinstance(bound, str):
            raise PerfhistoryError(f"{where}: {column} is not a number")
        else:
            bounds.append(bound)
    low, high = bounds
    if (low is None) != (high is None):
        raise PerfhistoryError(f"{where}: low and high must be given together")
    return Metric(value, low, high, text=row["value"])


def _write(columns: list[str], rows: list[dict[str, str]]) -> str:
    """The text of a history file: the ten columns, then the file's others, in their order."""
    others = [column for column in columns if column not in HEADER]
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER + others)
    for row in rows:
        # docs/spec.md, "Writing": `unnamed` under `machine` when the file had no such column,
        # and the empty text under another column for a new row
        fields = row | {"machine": row.get("machine", UNNAMED)}
        writer.writerow([fields.get(column, "") for column in HEADER + others])
    return stream.getvalue()


def as_recorded(result: Result) -> Result:
    """A result of a run, each metric as reading the history would give it.

    Each metric's field is `value_field` of it, and its `low` and `high` are `history_value` of
    each, and the three are read as a row's are (`docs/spec.md`, "Comparing"); the metric given
    has the field as its `text`, and the result keeps its section and its key. A result that
    `collect` gave raises nothing.
    """
    metrics = {}
    for name, metric in result.metrics.items():
        row = {
            "value": value_field(metric),
            "low": history_value(metric.low),
            "high": history_value(metric.high),
        }
        metrics[name] = _metric(row, f"{result.key} {name}")
    return Result(result.section, result.key, metrics)


def write_all(writes: Sequence[tuple[Path, bytes]]) -> None:
    """Writes each file beside itself as `{name}.tmp`, then moves each over itself, in order.

    A file's directory is made with its parents (`docs/spec.md`, "Writing"). Every `.tmp` is
    written and flushed to disk before any is moved. A `.tmp` is the call's once it is opened:
    when a write or a move fails, each `.tmp` that the call opened and has not moved is removed,
    and no other, and the exception of the write or the move is raised as it is. An error of a
    removal itself is raised with the first as its context, and the removals after it are not
    made.
    """
    # each `.tmp` the call opened, with its file, in order; the first `moved` of them are moved
    opened: list[tuple[Path, Path]] = []
    moved = 0
    try:
        for path, data in writes:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f"{path.name}.tmp")
            # docs/spec.md, "Writing": flushed to disk, so that a crash after the move can't
            # leave the file empty
            with open(temporary, "wb") as stream:
                # the call's from here: one that could not be opened is left as it was found
                opened.append((temporary, path))
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        for temporary, path in opened:
            temporary.replace(path)
            moved += 1
    except BaseException:
        # docs/spec.md, "Writing": a `.tmp` that was moved is gone, and the others are removed;
        # an error of a removal is raised, with this one as its context
        for temporary, _ in opened[moved:]:
            temporary.unlink(missing_ok=True)
        raise
