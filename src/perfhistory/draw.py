"""A chart's model, drawn with matplotlib (`docs/spec.md`, "Drawing")."""

from __future__ import annotations

import importlib.util
import io
import math
import re
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.lines import Line2D
    from matplotlib.typing import LineStyleType, RcKeyType

    from perfhistory.charts import ChartModel, ModelPanel

# docs/spec.md, "Drawing": raised by one whenever a change to this module or to its matplotlib
# settings changes what an image shows, so that every image is stale and is drawn again; the
# commit that raises it says why. `charts.py` reads it as `draw.DRAWING`, through the module.
DRAWING: Final = 1

# docs/spec.md, "Drawing", "The look": text, axes and grid; each metric's legend entry; bands.
_GRAY: Final = "#888888"
# The six Okabe-Ito colors that show on a light and on a dark background, a line's by its index.
_COLORS: Final = ("#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9")
# Solid, dashed and dotted: a line's every six lines, or a metric's with `metric_dashes`.
_DASHES: Final[tuple[LineStyleType, ...]] = ("-", "--", ":")
# A band's dash, which no line and no metric has.
_BAND_DASH: Final[LineStyleType] = "-."

# Inches: a panel's width, its height alone or among others, and the room between two panels,
# as a fraction of a panel's height, which holds the title of the panel below.
_WIDTH: Final = 7.5
_HEIGHT_ONE: Final = 3.5
_HEIGHT_MANY: Final = 2.4
_SPACE: Final = 0.25

# docs/spec.md, "Drawing": the labeled x texts are every `k`-th of more than this many.
_MOST_LABELED: Final = 24

# A font family that the SVG's styles name, to its `;` or the style's end.
_FAMILY: Final = re.compile(r"font-family: ([^;\"]*)")

# Applied over matplotlib's defaults, under `matplotlib.style.context("default")`.
_SETTINGS: Final[dict[RcKeyType, Any]] = {
    "svg.fonttype": "none",
    "svg.hashsalt": "perfhistory",
    "font.family": "sans-serif",
    "text.color": _GRAY,
    "axes.edgecolor": _GRAY,
    "axes.labelcolor": _GRAY,
    "axes.titlecolor": _GRAY,
    "xtick.color": _GRAY,
    "ytick.color": _GRAY,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "grid.color": _GRAY,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
}


def has_matplotlib() -> bool:
    """Whether matplotlib, of the extra `perfhistory[charts]`, can be imported.

    It looks for the module and does not import it.
    """
    return importlib.util.find_spec("matplotlib") is not None


def draw(model: ChartModel) -> str:
    """The text of the model's image, an SVG document drawn with matplotlib.

    `docs/spec.md`, "Drawing", says what it holds; matplotlib is imported inside the functions
    that draw, and never at the module's top.
    """
    import matplotlib
    import matplotlib.style
    from matplotlib.figure import Figure

    # docs/spec.md, "Drawing": from matplotlib's defaults, so that neither a `matplotlibrc` nor
    # a setting made before the call reaches the image; both contexts restore what they change.
    with matplotlib.style.context("default"), matplotlib.rc_context(_SETTINGS):
        count = len(model.panels)
        height = _HEIGHT_ONE if count == 1 else _HEIGHT_MANY
        figure = Figure(figsize=(_WIDTH, height * count + height * _SPACE * (count - 1)))
        # The panels fill the figure, each `_WIDTH` wide, and `bbox_inches="tight"` makes the
        # image as large as holds what is drawn outside them: ticks, labels and the legend.
        grid = {"left": 0, "right": 1, "bottom": 0, "top": 1, "hspace": _SPACE}
        axes = figure.subplots(
            count, 1, sharex=True, sharey=model.share_y, squeeze=False, gridspec_kw=grid
        )[:, 0]
        for ax, panel in zip(axes, model.panels, strict=True):
            _draw_panel(ax, panel, model)
        _y_axes(list(axes), model)
        _x_axis(axes[-1], model)
        _legend(axes[0], model)
        out = io.StringIO()
        figure.savefig(
            out,
            format="svg",
            bbox_inches="tight",
            pad_inches=0.2,
            transparent=True,
            metadata={"Date": None},
        )
    return _generic(out.getvalue())


def _generic(svg: str) -> str:
    """The SVG with `sans-serif` after each font family that does not end with it.

    `docs/spec.md`, "Drawing": every font family ends with the generic `sans-serif`. matplotlib
    names its whole list of fonts for a text, but its own font alone for a log axis's powers,
    which it writes in `tspan`s.
    """

    def named(match: re.Match[str]) -> str:
        """The family of this match, with the generic family after it if it lacks one."""
        family = match.group(1)
        if family.endswith("sans-serif"):
            return match.group(0)
        return f"font-family: {family}, sans-serif"

    return _FAMILY.sub(named, svg)


def _style(model: ChartModel, line: int, metric: int) -> tuple[str, LineStyleType, str]:
    """The color, the dash and the markers' face of a series of this line and this metric.

    `docs/spec.md`, "Drawing", "The look": a line's color is its index's, six apart; its dash is
    its metric's with `metric_dashes`, the first with filled markers and the others open, and
    otherwise its index's, solid, dashed and dotted by six, and solid again at the nineteenth.
    """
    color = _COLORS[line % len(_COLORS)]
    if model.metric_dashes:
        return color, _DASHES[metric], color if metric == 0 else "none"
    return color, _DASHES[line // len(_COLORS) % len(_DASHES)], color


def _x(model: ChartModel, index: int) -> float:
    """Where the x text of this index is on the x-axis: its number, or its index."""
    if model.positions is None:
        return float(index)
    return model.positions[index]


def _draw_panel(ax: Axes, panel: ModelPanel, model: ChartModel) -> None:
    """Draw the panel's series, their error bars and its bands, with its title and its label."""
    for series in panel.series:
        color, dash, face = _style(model, series.line, series.metric)
        xs = [_x(model, point.x) for point in series.points]
        ax.plot(
            xs,
            [point.value for point in series.points],
            color=color,
            linestyle=dash,
            marker="o",
            markerfacecolor=face,
            # docs/spec.md, "Drawing", "The look": every marker whole, at a panel's edge too.
            clip_on=False,
        )
        bounded = [point for point in series.points if point.low is not None]
        if bounded:
            ax.vlines(
                [_x(model, point.x) for point in bounded],
                [point.low for point in bounded],
                [point.high for point in bounded],
                color=color,
            )
    for low, high in panel.bands:
        if low != high:
            ax.axhspan(low, high, color=_GRAY, alpha=0.15, linewidth=0)
        # Below every series, as the strip is, so that it crosses no line or marker.
        ax.axhline(high, color=_GRAY, linestyle=_BAND_DASH, zorder=1)
    if panel.title is not None:
        ax.set_title(panel.title, loc="left", parse_math=False)
    ax.set_ylabel(panel.label, parse_math=False)


def _held(panel: ModelPanel) -> list[float]:
    """Every number the panel's y-axis holds: each point's value, `low` and `high`, and bands."""
    numbers = [number for band in panel.bands for number in band]
    for series in panel.series:
        for point in series.points:
            numbers.append(point.value)
            numbers.extend(bound for bound in (point.low, point.high) if bound is not None)
    return numbers


def _y_axes(axes: list[Axes], model: ChartModel) -> None:
    """Make each panel's y-axis logarithmic, or from 0 when nothing it holds is below 0.

    `docs/spec.md`, "Drawing": with `share_y`, what every panel holds decides.
    """
    if model.y_log:
        for ax in axes:
            ax.set_yscale("log")
        return
    shared = [number for panel in model.panels for number in _held(panel)]
    for ax, panel in zip(axes, model.panels, strict=True):
        held = shared if model.share_y else _held(panel)
        if min(held) >= 0:
            # docs/spec.md, "Drawing": the axis holds every point. matplotlib's margin
            # at the top is a fraction of the data's spread, so 0 is put in the data first, and
            # the margin is of 0 to the greatest number; otherwise a time far above 0 would have
            # its highest point on the panel's edge, its marker cut. After everything is drawn.
            ax.update_datalim([(0.0, 0.0)], updatex=False)
            ax.autoscale_view(scalex=False)
            ax.set_ylim(bottom=0)


def _x_axis(ax: Axes, model: ChartModel) -> None:
    """Set the one x-axis, which the last panel's ticks and name show for every panel."""
    if model.positions is None:
        n = len(model.xs)
        # docs/spec.md, "Drawing", "The x texts that are labeled".
        k = math.ceil(n / _MOST_LABELED)
        labeled = [i for i in range(n) if (n - 1 - i) % k == 0]
        ax.set_xlim(-0.5, n - 0.5)
        ax.set_xticks(
            labeled,
            labels=[model.xs[i] for i in labeled],
            rotation=30,
            horizontalalignment="right",
            rotation_mode="anchor",
            parse_math=False,
        )
    elif model.x_log:
        ax.set_xscale("log")
    if model.x_label is not None:
        ax.set_xlabel(model.x_label, parse_math=False)


def _legend(ax: Axes, model: ChartModel) -> None:
    """Draw the one legend, right of the panels with its top at the first's, if it has an entry.

    `docs/spec.md`, "Drawing": an entry for each line whose label is not empty, in the lines'
    order, and then, with `metric_dashes`, one for each metric, in the metrics' order.
    """
    from matplotlib.lines import Line2D

    handles: list[Line2D] = []
    labels: list[str] = []
    for index, label in enumerate(model.lines):
        if label:
            color, dash, face = _style(model, index, 0)
            handles.append(
                Line2D([], [], color=color, linestyle=dash, marker="o", markerfacecolor=face)
            )
            labels.append(label)
    if model.metric_dashes:
        for index, metric in enumerate(model.metrics):
            face = _GRAY if index == 0 else "none"
            handles.append(
                Line2D(
                    [], [], color=_GRAY, linestyle=_DASHES[index], marker="o", markerfacecolor=face
                )
            )
            labels.append(metric)
    if not handles:
        return
    # Given its handles and labels, a legend keeps a label that starts with `_`.
    legend = ax.legend(handles, labels, loc="upper left", bbox_to_anchor=(1.02, 1), borderaxespad=0)
    for text in legend.get_texts():
        text.set_parse_math(False)
