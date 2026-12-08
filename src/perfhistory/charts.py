"""A chart's view, its model and its hash (`docs/spec.md`, "Charts")."""

import dataclasses
import hashlib
import json
import posixpath
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn

from perfhistory import draw
from perfhistory.errors import PerfhistoryError
from perfhistory.formats import SIZE_UNITS, TIME_UNITS, history_value
from perfhistory.history import Entry, History
from perfhistory.records import Metric, Value
from perfhistory.settings import (
    Chart,
    Label,
    Settings,
    Table,
    label_key,
    labels,
    line_label,
    line_parts,
    panel_title,
)
from perfhistory.trend import page_link

# The label of every y-axis of a relative chart (docs/spec.md, "The model", step 2).
_RELATIVE: Final = "relative to the first point"


@dataclass(frozen=True)
class Point:
    """A point of a series: a metric's value at one x text."""

    x: int  # the index of its x text
    value: float
    low: float | None
    high: float | None


@dataclass(frozen=True)
class Series:
    """The points of one label and one metric."""

    label: str  # the label it is of: a key, or along over a key with * for its over text
    metric: int  # the index of its metric among the view's
    line: int  # the index of its line among the view's
    points: tuple[Point, ...]  # one at least, in the order of their x


@dataclass(frozen=True)
class Panel:
    """A panel of a view, with its series."""

    title: str | None  # None in a view with no `panels`; a metric's name with "metrics"
    series: tuple[Series, ...]  # one at least


@dataclass(frozen=True)
class View:
    """A table's metrics along one x-axis, before any unit or scale (`docs/spec.md`, "The view")."""

    xs: tuple[str, ...]
    metrics: tuple[str, ...]  # as given
    lines: tuple[str, ...]  # the label of each line
    panels: tuple[Panel, ...]


@dataclass(frozen=True)
class ModelPanel:
    """A panel of a chart's model, with its y-axis's label and its bands."""

    title: str | None
    label: str  # the y-axis's
    series: tuple[Series, ...]  # one at least; every number in the axis's unit
    bands: tuple[tuple[float, float], ...]  # each once, in the axis's unit


@dataclass(frozen=True)
class ChartModel:
    """Everything a chart's image is drawn from (`docs/spec.md`, "The model")."""

    xs: tuple[str, ...]
    x_label: str | None  # the name of the x-axis: along over, the table's `over_head`
    positions: tuple[float, ...] | None  # the number of each x text, or None for evenly spaced
    x_log: bool
    metrics: tuple[str, ...]
    metric_dashes: bool  # whether a line's dash is its metric's: more than one, and no panel each
    lines: tuple[str, ...]
    panels: tuple[ModelPanel, ...]  # one at least
    share_y: bool
    y_log: bool


def view(
    history: History,
    table: Table,
    metrics: Sequence[str],
    x: str,
    keys: Collection[str] | None = None,
    last: int | None = None,
    panels: str | None = None,
) -> View:
    """The view of the table's metrics along `x`, "entries" or "over" (`docs/spec.md`, "The view").

    It keeps the labels of `keys`, or every one; with `last`, the last that many x texts along the
    entries; and with `panels`, a panel for each value of that dimension.
    """
    kept = [label for label in labels(table, x) if keys is None or label.text in keys]
    x_texts = _x_texts(history, table, kept, metrics, x, last)
    xs = tuple(text for text, _, _ in x_texts)

    # docs/spec.md, "The series", steps 2 and 3: a series for each kept label and each metric, in
    # order, and none with no point
    found: list[tuple[Label, int, tuple[Point, ...]]] = []
    for label in kept:
        for index, name in enumerate(metrics):
            points = []
            for i, (_, results, over) in enumerate(x_texts):
                key = label.text if over is None else label_key(label, over)
                metric = results.get(key, {}).get(name)
                if metric is None:
                    continue
                value = metric.value
                # a metric whose value is a text is no point (docs/spec.md, "The view")
                if not isinstance(value, str):
                    points.append(_point(i, value, metric.low, metric.high))
            if points:
                found.append((label, index, tuple(points)))

    # docs/spec.md, "The series", steps 4 and 5: the lines and the panels in the order met, each
    # panel's series in the labels' order
    lines: dict[object, int] = {}
    line_texts: list[str] = []
    # each panel's title and series, by what tells the panel from another
    titles: dict[object, str | None] = {}
    members: dict[object, list[Series]] = {}
    for label, index, points in found:
        line_key, line_text = _line_of(table, label, panels)
        if line_key not in lines:
            lines[line_key] = len(line_texts)
            line_texts.append(line_text)
        panel_key, title = _panel_of(table, label, index, metrics, panels)
        titles.setdefault(panel_key, title)
        members.setdefault(panel_key, []).append(Series(label.text, index, lines[line_key], points))
    order: list[object] = list(members)
    if panels == "metrics":
        # docs/spec.md, "The series", step 4: in the metrics' order, whichever is met first
        order = [index for index in range(len(metrics)) if index in members]
    return View(
        xs,
        tuple(metrics),
        tuple(line_texts),
        tuple(Panel(titles[k], tuple(members[k])) for k in order),
    )


# An x text, the results there by key, and the over text a label along "over" stands for there.
_XText = tuple[str, dict[str, dict[str, Metric]], str | None]


def _x_texts(
    history: History,
    table: Table,
    kept: Sequence[Label],
    metrics: Sequence[str],
    x: str,
    last: int | None,
) -> list[_XText]:
    """Each x text of a view, with what its points are read from (`docs/spec.md`, "The series")."""
    if x == "over":
        # drawn from the latest entry, whatever it holds
        latest = _results(history.entries[-1]) if history.entries else {}
        return [(over, latest, over) for over in table.over or ()]
    x_texts: list[_XText] = []
    for entry in history.entries:
        results = _results(entry)
        if any(
            not isinstance(results[label.text][name].value, str)
            for label in kept
            if label.text in results
            for name in metrics
            if name in results[label.text]
        ):
            x_texts.append((entry.id, results, None))
    if last is not None:
        x_texts = x_texts[-last:]
    return x_texts


def _results(entry: Entry) -> dict[str, dict[str, Metric]]:
    """An entry's metrics by key; a key is in an entry once (`docs/spec.md`, "Reading")."""
    return {result.key: result.metrics for result in entry.results}


def _point(x: int, value: float, low: float | None, high: float | None) -> Point:
    """The point of a metric's number and its bounds, every number of it a `float`.

    It has the `low` and `high` when the history has both (`docs/spec.md`, "The view").
    """
    if low is None or high is None:
        return Point(x, float(value), None, None)
    return Point(x, float(value), float(low), float(high))


def _line_of(table: Table, label: Label, panels: str | None) -> tuple[object, str]:
    """What tells a label's line from another, and the line's label.

    `docs/spec.md`, "The panels and the lines": without `panels`, or with "metrics", each label is
    a line of its own; otherwise two labels are one line when their other parts are the same.
    """
    if panels is None or panels == "metrics":
        return label, label.text
    return line_parts(label, panels), line_label(table, label, panels)


def _panel_of(
    table: Table, label: Label, metric: int, metrics: Sequence[str], panels: str | None
) -> tuple[object, str | None]:
    """What tells a series' panel from another, and the panel's title.

    `docs/spec.md`, "The panels and the lines": the labels with the same part of the dimension
    of `panels` share a panel, and with "metrics" the series of one metric do.
    """
    if panels is None:
        return None, None
    if panels == "metrics":
        return metric, metrics[metric]
    part = {"rows": label.row, "columns": label.column, "over": label.over}[panels]
    return part, panel_title(table, label, panels)


def axis(metrics: Sequence[str], unit: str | None, values: Iterable[float]) -> tuple[str, float]:
    """The label of a y-axis of these metrics whose points have these values, and its unit's size.

    The size is in the metrics' own unit; `unit` is a chart's, or None (`docs/spec.md`, "The
    model", steps 3 to 5).
    """
    if unit is not None:
        return _unit_label(unit), float(dict(TIME_UNITS + SIZE_UNITS)[unit])
    # the kind of the metrics is that of the first
    if metrics[0].endswith("_ns"):
        units = TIME_UNITS
    elif metrics[0].endswith("_bytes"):
        units = SIZE_UNITS
    else:
        return ", ".join(metrics), 1.0
    greatest = max((abs(value) for value in values), default=0.0)
    # the largest unit in which the greatest size is 1 or more, or else the least
    name, size = next(((n, s) for n, s in units if greatest >= s), units[-1])
    return _unit_label(name), float(size)


def _unit_label(unit: str) -> str:
    """A unit as a y-axis's label shows it: `us` with U+00B5 (`docs/spec.md`, "The model")."""
    return "µs" if unit == "us" else unit


def chart_model(settings: Settings, history: History, chart: Chart) -> ChartModel | None:
    """The chart's model, or None when the chart has no point (`docs/spec.md`, "The model")."""
    table = _table_of(settings, chart)
    shown = _view_of(settings, history, chart)
    if not _has_model(shown):
        return None
    every = [series for panel in shown.panels for series in panel.series]
    # docs/spec.md, "The model", step 2's error, looked for before step 6's
    if chart.relative:
        for series in every:
            if series.points[0].value <= 0:
                _fail(history, table, chart, shown, "relative", series, series.points[0])
    # docs/spec.md, "The model", step 6's error, of the values as the history holds them:
    # dividing by a first point above 0 keeps a value's sign
    y_log = chart.y_scale == "log"
    if y_log:
        for series in every:
            for point in series.points:
                if point.value <= 0:
                    _fail(history, table, chart, shown, "log", series, point)

    panels = []
    for panel in shown.panels:
        if chart.relative:
            label, size = _RELATIVE, 1.0
            in_unit = tuple(divided(s, s.points[0].value) for s in panel.series)
        else:
            # docs/spec.md, "The model", step 3: with `share_y`, or one panel, the points of the
            # whole chart choose the unit
            chosen = every if chart.share_y or len(shown.panels) == 1 else panel.series
            # a panel's metrics are the chart's, or with "metrics" the panel's one
            names = (
                (shown.metrics[panel.series[0].metric],)
                if chart.panels == "metrics"
                else chart.metrics
            )
            values = (point.value for series in chosen for point in series.points)
            label, size = axis(names, chart.unit, values)
            in_unit = tuple(divided(s, size) for s in panel.series)
        if y_log:
            in_unit = tuple(_log_bounds(s) for s in in_unit)
        # docs/spec.md, "The model", step 7: a panel's bands are its series', each pair once, in
        # the order met
        pairs: list[tuple[float, float]] = []
        for series in panel.series:
            band = _band(chart, series.label)
            if band is not None:
                pair = (band[0] / size, band[1] / size)
                if pair not in pairs:
                    pairs.append(pair)
        panels.append(ModelPanel(panel.title, label, in_unit, tuple(pairs)))

    # docs/spec.md, "The model", steps 8 to 10
    positions = None if chart.x_scale is None else tuple(float(text) for text in shown.xs)
    return ChartModel(
        xs=shown.xs,
        x_label=table.over_head if chart.x == "over" else None,
        positions=positions,
        x_log=chart.x_scale == "log",
        metrics=shown.metrics,
        metric_dashes=len(chart.metrics) > 1 and chart.panels != "metrics",
        lines=shown.lines,
        panels=tuple(panels),
        share_y=chart.share_y,
        y_log=y_log,
    )


def divided(series: Series, by: float) -> Series:
    """The series with each value, `low` and `high` divided by `by`, a `None` kept."""
    return dataclasses.replace(
        series,
        points=tuple(
            Point(
                p.x,
                p.value / by,
                None if p.low is None else p.low / by,
                None if p.high is None else p.high / by,
            )
            for p in series.points
        ),
    )


def _log_bounds(series: Series) -> Series:
    """The series with each point whose `low` or `high` is not above 0 losing both.

    `docs/spec.md`, "The model", step 6: a log axis has no place for the bound. A point has
    both bounds or neither.
    """
    return dataclasses.replace(
        series,
        points=tuple(
            Point(p.x, p.value, None, None)
            if p.low is not None and p.high is not None and (p.low <= 0 or p.high <= 0)
            else p
            for p in series.points
        ),
    )


def _fail(
    history: History,
    table: Table,
    chart: Chart,
    shown: View,
    what: str,
    series: Series,
    point: Point,
) -> NoReturn:
    """Raises the error of a point not above 0, of a chart that is `relative` or `log`.

    `docs/spec.md`, "The model": the value is as `history_value` writes it as the history holds
    it, before anything divides it.
    """
    value = _held(history, table, chart, shown, series, point)
    raise PerfhistoryError(
        f"the chart {chart.id} is {what}, and {shown.metrics[series.metric]} of {series.label} "
        f"is {history_value(value)} at {shown.xs[point.x]}"
    )


def _held(
    history: History, table: Table, chart: Chart, shown: View, series: Series, point: Point
) -> Value:
    """The point's value as the history holds it, before `_point` made it a `float`."""
    text = shown.xs[point.x]
    if chart.x == "over":
        label = next(label for label in labels(table, "over") if label.text == series.label)
        entry = history.entries[-1]
        key = label_key(label, text)
    else:
        entry = next(entry for entry in history.entries if entry.id == text)
        key = series.label
    return _results(entry)[key][shown.metrics[series.metric]].value


def chart_hash(model: ChartModel) -> str:
    """The model's hash, which its image is checked by (`docs/spec.md`, "The model")."""
    # `draw.DRAWING`, read through the module, so that a test's change of it is seen
    text = json.dumps(
        {"drawing": draw.DRAWING, "model": dataclasses.asdict(model)},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chart_path(settings: Settings, chart: Chart) -> str:
    """The path of the chart's image, relative to the root (`docs/spec.md`, "The image")."""
    return posixpath.join(settings.images, f"{chart.id}.svg")


def chart_text(settings: Settings, history: History, chart: Chart) -> str:
    """The text of the chart's region in the page (`docs/spec.md`, "The image").

    It is `![{id}]({link})`, the link being the image's path relative to the page's directory,
    and the empty text when the chart has no model.
    """
    if not _has_model(_view_of(settings, history, chart)):
        return ""
    return f"![{chart.id}]({page_link(settings, chart_path(settings, chart))})"


def stale_charts(root: Path, settings: Settings, history: History) -> list[str]:
    """The paths of the stale chart images, sorted (`docs/spec.md`, "The image").

    It writes nothing and needs no matplotlib.
    """
    return sorted(path for _, path, _ in _stale(root, settings, _models(settings, history)))


def check_charts(root: Path, settings: Settings, history: History, drawing: bool = True) -> None:
    """Raises what would stop the charts from being written (`docs/spec.md`, "The image").

    Each model's error first, the charts in the settings' order; then, with `drawing`, the need of
    matplotlib of the first stale chart. With `drawing` false, that need is not looked for.
    """
    # every model is made before any image is read, so that a model's error comes first, and
    # once, so that the stale images are found among the same models
    models = _models(settings, history)
    # `draw.has_matplotlib`, read through the module, so that a test's change of it is seen
    if not drawing or draw.has_matplotlib():
        return
    stale = _stale(root, settings, models)
    if stale:
        chart, _, _ = stale[0]
        raise PerfhistoryError(
            f"the chart {chart.id} needs matplotlib; install perfhistory[charts]"
        )


def write_charts(root: Path, settings: Settings, history: History) -> list[str]:
    """Draws and writes each stale chart image: their paths, sorted.

    An image that is not stale is left as it is. It does not call `check_charts`: each of its
    callers has, by filling the page just before.
    """
    stale = _stale(root, settings, _models(settings, history))
    for _, path, model in stale:
        file = root / path
        # docs/spec.md, "The image": the directory is made only when an image is written to it
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(draw.draw(model).encode("utf-8") + _hash_line(model) + b"\n")
    return sorted(path for _, path, _ in stale)


def empty_charts(settings: Settings, history: History) -> list[str]:
    """The ids of the charts with no model, in the settings' order."""
    return [
        chart.id for chart in settings.charts if not _has_model(_view_of(settings, history, chart))
    ]


def band_warnings(settings: Settings, history: History) -> list[str]:
    """The texts of the warnings of a point outside its band, in their order.

    `docs/spec.md`, "The command", "A point outside its band": the history is the one as it
    will be once the entry being recorded is in it.
    """
    warnings: list[str] = []
    for chart in settings.charts:
        if chart.band is None and not chart.bands:
            continue
        shown = _view_of(settings, history, chart)
        if not _has_model(shown):
            continue
        # along the entries, a last x text that is not the latest entry's id was warned of when
        # it was recorded
        if chart.x == "entries" and shown.xs[-1] != history.entries[-1].id:
            continue
        table = _table_of(settings, chart)
        for panel in shown.panels:
            for series in panel.series:
                band = _band(chart, series.label)
                # a band of two equal numbers is a reference line, which no point is warned of for
                if band is None or band[0] == band[1]:
                    continue
                points = series.points
                if chart.x == "entries":
                    points = tuple(p for p in points if p.x == len(shown.xs) - 1)
                for point in points:
                    side = _side(chart.warn, point.value, band)
                    if side is None:
                        continue
                    value = _held(history, table, chart, shown, series, point)
                    warnings.append(
                        f"{shown.metrics[series.metric]} of {series.label} is "
                        f"{history_value(value)} at {shown.xs[point.x]}, "
                        f"{side} the band of the chart {chart.id}"
                    )
    return warnings


def _side(warn: str, value: float, band: tuple[float, float]) -> str | None:
    """The side of the band a point is warned of on by the chart's `warn`, or `None` for none.

    `docs/spec.md`, "The command", "A point outside its band": `outside` warns of a point on
    either side of its band, `above` of one over it alone, `below` of one under it alone, and
    `none` of none, so its last line is a point within the band, one on the side its `warn` does
    not ask for, or any point under `none`.
    """
    first, second = band
    if warn == "outside" and (value < first or value > second):
        return "outside"
    if warn == "above" and value > second:
        return "above"
    if warn == "below" and value < first:
        return "below"
    return None


def _table_of(settings: Settings, chart: Chart) -> Table:
    """The table the chart is of."""
    return next(table for table in settings.tables if table.id == chart.table)


def _view_of(settings: Settings, history: History, chart: Chart) -> View:
    """The chart's view, with its metrics, `keys`, `last` and `panels`.

    It has no panel when the chart has no model (`docs/spec.md`, "The model", step 1).
    """
    table = _table_of(settings, chart)
    return view(history, table, chart.metrics, chart.x, chart.keys, chart.last, chart.panels)


def _has_model(shown: View) -> bool:
    """Whether the chart of this view has a model: a view with no series has none.

    `docs/spec.md`, "The model", step 1. A view has a panel only when it has a series.
    """
    return bool(shown.panels)


def _band(chart: Chart, label: str) -> tuple[float, float] | None:
    """The band of the chart's series of this label, or None (`docs/spec.md`, "The model", step 7).

    It is the chart's pair, or the pair that the chart's `band` gives the label. The model draws
    it, and `band_warnings` warns of a point outside it, so both take it from here.
    """
    if chart.band is not None:
        return chart.band
    return dict(chart.bands).get(label)


def _hash_line(model: ChartModel) -> bytes:
    """The last line of the model's image, with no line end (`docs/spec.md`, "The image")."""
    return f"<!-- perfhistory:{chart_hash(model)} -->".encode()


def _models(settings: Settings, history: History) -> list[tuple[Chart, ChartModel | None]]:
    """Each chart with its model, or None when it has none, in the settings' order."""
    return [(chart, chart_model(settings, history, chart)) for chart in settings.charts]


def _stale(
    root: Path, settings: Settings, models: list[tuple[Chart, ChartModel | None]]
) -> list[tuple[Chart, str, ChartModel]]:
    """Each stale chart, with its image's path and its model, in the order of `models`.

    `models` is each chart's, as `_models` gives them. `docs/spec.md`, "The image": a chart with
    no model has no image, and so none that is stale.
    """
    stale = []
    for chart, model in models:
        if model is None:
            continue
        path = chart_path(settings, chart)
        if _last_line(root / path) != _hash_line(model):
            stale.append((chart, path, model))
    return stale


def _last_line(file: Path) -> bytes | None:
    r"""The last line of an image, or None when there is no file or it is not UTF-8.

    `docs/spec.md`, "The image": what follows the last `\n`, once one `\n` at the end is
    dropped, or the whole text when no `\n` is left. The file is read as it is, and not with
    universal newlines, so a `\r` before a `\n` is part of its line.
    """
    if not file.is_file():
        return None
    data = file.read_bytes()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return data.removesuffix(b"\n").rpartition(b"\n")[2]
