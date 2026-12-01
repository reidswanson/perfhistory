"""A table's text from results (`docs/spec.md`, "The tables")."""

from collections.abc import Callable, Sequence

from perfhistory.collect import Result
from perfhistory.errors import PerfhistoryError
from perfhistory.formats import cell, default_format
from perfhistory.settings import Column, Table

# The formats whose column is aligned as text, under `---` (docs/spec.md, "The tables").
TEXT_FORMATS = ("text", "code", "trend")


def render_table(
    table: Table, results: Sequence[Result], trend_cell: Callable[[str, str], str]
) -> str:
    """The text of a table, drawn from the results.

    `trend_cell` is called with a cell's key and its column's metric, in that order, and gives
    the cell's text.
    Raises the error of a text under a numeric format (`docs/spec.md`, "Formats").
    """
    # docs/spec.md, "The page": each row's key is looked up among all of the results, whatever
    # their section
    found = {result.key: result for result in results}
    pivot = any(column.key is not None for column in table.columns)
    heads = ([table.over_head] if table.over_head is not None else []) + list(table.labels)
    lines = [
        _line(heads + [column.head for column in table.columns]),
        _line(["---"] * len(heads) + [_rule(column) for column in table.columns], spaced=False),
    ]
    for line in table.lines():
        # a plain table's key with no result has no row, and a pivot table's row is shown when
        # one of its keys has one
        if not any(key in found for key in line.keys):
            continue
        cells = [f"`{line.over}`"] if line.over is not None else []
        if line.row is not None:
            cells += line.row.label
        for index, column in enumerate(table.columns):
            key = line.keys[index] if pivot else line.keys[0]
            cells.append(_cell(column, key, found, trend_cell))
        lines.append(_line(cells))
    return "".join(lines)


def _line(cells: list[str], spaced: bool = True) -> str:
    """A line of the table: its cells between bars, each with a space on either side if `spaced`."""
    if spaced:
        return "| " + " | ".join(cells) + " |\n"
    return "|" + "|".join(cells) + "|\n"


def _rule(column: Column) -> str:
    """A column's part of the line under the header."""
    return "---" if column.format in TEXT_FORMATS else "---:"


def _cell(
    column: Column, key: str, found: dict[str, Result], trend_cell: Callable[[str, str], str]
) -> str:
    """A column's cell for a key: its metric in the column's format, or the key's trend cell."""
    if column.format == "trend":
        return trend_cell(key, column.metric)
    result = found.get(key)
    if result is None or column.metric not in result.metrics:
        return ""
    metric = result.metrics[column.metric]
    format = column.format or default_format(column.metric, metric.value)
    text = cell(column.metric, metric, format, column.unit)
    if text is None:
        raise PerfhistoryError(
            f"{key}: {column.metric} is text, and the column {column.head} is {format}"
        )
    return text
