"""The explorer, every view along the entries drawn with plotly (`docs/spec.md`, "The explorer")."""

import importlib.util
import json
import re
from importlib.resources import files
from pathlib import Path
from typing import Final

from perfhistory.charts import Series, axis, view
from perfhistory.history import History, write_all
from perfhistory.settings import Settings, Table, labels

# The two markers of the template, each replaced in one pass (docs/spec.md, "Its page").
_MARKERS: Final = re.compile(r"\{plotly\}|\{data\}")


def has_plotly() -> bool:
    """Whether plotly, of the extra `perfhistory[charts]`, can be imported.

    It looks for the module and does not import it.
    """
    return importlib.util.find_spec("plotly") is not None


def explorer_data(settings: Settings, history: History) -> dict[str, object]:
    """The explorer's data: the history's entries, and each table's views along the entries.

    `docs/spec.md`, "The explorer", "Its data", says what it holds.
    """
    # the index among the entries of each entry's id, which a point's `x` is
    index = {entry.id: i for i, entry in enumerate(history.entries)}
    views: list[dict[str, object]] = []
    for table in settings.tables:
        for metric in _metrics(history, table):
            # docs/spec.md, "Its data": along the entries, with no `keys`, `last` or `panels`,
            # and so one panel, or none when the view has no series
            shown = view(history, table, (metric,), "entries")
            if not shown.panels:
                continue
            [panel] = shown.panels
            # the label of a chart of the view alone: no `unit`, not relative, a linear axis
            label, size = axis(
                (metric,), None, (point.value for one in panel.series for point in one.points)
            )
            views.append(
                {
                    "table": table.id,
                    "metric": metric,
                    "label": label,
                    "series": [_series(one, shown.xs, index, size) for one in panel.series],
                }
            )
    return {
        "entries": [
            {"id": entry.id, "date": entry.date, "machine": entry.machine, "text": entry.text}
            for entry in history.entries
        ],
        "views": views,
    }


def explorer_page(data: dict[str, object], plotly: str) -> str:
    """The explorer's page: its template with `plotly`'s script and `data` put in, in one pass.

    `docs/spec.md`, "The explorer", "Its page", says how; `data` is what `explorer_data` gave, so
    it raises nothing.
    """
    # docs/spec.md, "Its page": no `<` of the data can end its script or open a comment
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    inserted = {"{plotly}": plotly, "{data}": text}
    # one pass, so that neither text is searched for the other's marker
    return _MARKERS.sub(lambda match: inserted[match.group()], _template())


def write_explorer(root: Path, settings: Settings, history: History) -> None:
    """Writes the explorer's page to the settings' `explorer`, below `root`, whole.

    plotly is imported here, and nowhere else. The caller has found that the settings have an
    `explorer`, the history an entry and the machine plotly (`docs/spec.md`, "The explorer").
    """
    import plotly.offline

    assert settings.explorer is not None
    page = explorer_page(explorer_data(settings, history), plotly.offline.get_plotlyjs())
    write_all([(root / settings.explorer, page.encode("utf-8"))])


def _metrics(history: History, table: Table) -> list[str]:
    """The table's metrics, in the order they are first met in the history.

    `docs/spec.md`, "Its data": the entries in order, each one's results in order and each
    result's metrics in order, a result counting when its key is one the table stands for.
    """
    keys = {label.text for label in labels(table, "entries")}
    found: dict[str, None] = {}
    for entry in history.entries:
        for result in entry.results:
            if result.key in keys:
                found.update(dict.fromkeys(result.metrics))
    return list(found)


def _series(
    series: Series, xs: tuple[str, ...], index: dict[str, int], size: float
) -> dict[str, object]:
    """A series of a view of the data, its numbers divided by its unit's `size`.

    A point's `x` is the index among the history's entries of its x text, an entry's id.
    """
    # divided as `charts._divided` divides a chart's series (docs/spec.md, "The model", step 4):
    # each value, low and high by the size, None kept, since docs/spec.md, "Its data", gives a
    # view's numbers in the axis's unit
    points = series.points
    return {
        "label": series.label,
        "x": [index[xs[point.x]] for point in points],
        "y": [point.value / size for point in points],
        "low": [None if point.low is None else point.low / size for point in points],
        "high": [None if point.high is None else point.high / size for point in points],
    }


def _template() -> str:
    """The text of the explorer's template, read as `init` reads its templates."""
    return (files("perfhistory") / "templates" / "explorer.html").read_text(encoding="utf-8")
