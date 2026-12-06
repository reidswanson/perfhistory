"""Tests of `draw`, from `docs/spec.md`, "Charts", "Drawing"."""

import importlib.util
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import matplotlib
import matplotlib.pyplot
import pytest
from cycler import cycler

from perfhistory import draw as draw_module
from perfhistory.charts import ChartModel, ModelPanel, Point, Series
from perfhistory.draw import draw, has_matplotlib

SVG = "http://www.w3.org/2000/svg"
DC = "http://purl.org/dc/elements/1.1/"
XLINK = "http://www.w3.org/1999/xlink"

SMALL = Series(
    label="query/t4/small",
    metric=0,
    line=0,
    points=(Point(0, 0.1, 0.09, 0.11), Point(1, 0.12, None, None)),
)
COST = Series(label="cost_$x$", metric=0, line=1, points=(Point(1, 2.0, None, None),))

# The model M: two x texts, one panel with no title and the label `µs`, two series of one metric.
M = ChartModel(
    xs=("a", "b"),
    x_label=None,
    positions=None,
    x_log=False,
    metrics=("time_ns",),
    metric_dashes=False,
    lines=("query/t4/small", "cost_$x$"),
    panels=(ModelPanel(title=None, label="µs", series=(SMALL, COST), bands=()),),
    share_y=True,
    y_log=False,
)

# The model P: M's two series in two panels, each of a metric of its own, with `metric_dashes`.
P = replace(
    M,
    metrics=("at_most_ratio", "at_least_ratio"),
    metric_dashes=True,
    lines=("small", ""),
    panels=(
        ModelPanel(title="first_$p$", label="µs", series=(SMALL,), bands=()),
        ModelPanel(title="second", label="ns", series=(replace(COST, metric=1),), bands=()),
    ),
)


def texts(svg: str) -> list[str]:
    """The whole text of each `text` element of the document, in the document's order."""
    root = ET.fromstring(svg)
    return ["".join(element.itertext()) for element in root.iter(f"{{{SVG}}}text")]


def labeled(n: int) -> list[int]:
    """The indexes of the x texts that are labeled, of `n` x texts with no positions.

    `docs/spec.md`, "Drawing": `k` is `n / 24` rounded up, and index `i` is labeled when
    `(n - 1 - i) % k` is 0.
    """
    k = math.ceil(n / 24)
    return [i for i in range(n) if (n - 1 - i) % k == 0]


def expected_texts(model: ChartModel) -> list[str]:
    """Each text that `docs/spec.md`, "Drawing", says is whole in a `text` element of the image."""
    found: list[str] = []
    if model.positions is None:
        found.extend(model.xs[i] for i in labeled(len(model.xs)))
    if model.x_label is not None:
        found.append(model.x_label)
    for panel in model.panels:
        if panel.title is not None:
            found.append(panel.title)
        found.append(panel.label)
    found.extend(line for line in model.lines if line)
    if model.metric_dashes:
        found.extend(model.metrics)
    return found


def is_number(text: str) -> bool:
    """Whether the text is a number that matplotlib writes for a tick.

    It is one that `float` reads, with matplotlib's minus sign `−` (U+2212) read as `-`; or,
    once its whitespace is taken out, digits, `.`, `−`, `-` and `×` alone, as a log axis's
    `10⁻¹` or `9 × 10⁻²` is written in `tspan`s with spaces and line breaks between them.
    """
    try:
        float(text.replace("\u2212", "-"))
    except ValueError:
        return re.fullmatch("[0-9.\u2212\u00d7-]+", "".join(text.split())) is not None
    return True


def reads_as_float(text: str) -> bool:
    """Whether `float` reads the text, with matplotlib's minus sign `−` (U+2212) read as `-`.

    A linear axis's tick, as `0.5`, is one; a log axis's power, written in `tspan`s, is not.
    """
    try:
        float(text.replace("\u2212", "-"))
    except ValueError:
        return False
    return True


def legend_texts(svg: str) -> list[str]:
    """The texts of the one legend of the document, in the document's order."""
    root = ET.fromstring(svg)
    (legend,) = [element for element in root.iter() if element.get("id", "").startswith("legend")]
    return ["".join(element.itertext()) for element in legend.iter(f"{{{SVG}}}text")]


def expected_legend(model: ChartModel) -> list[str]:
    """The entries of the legend, in order: the lines' labels that are not empty, then the metrics."""
    entries = [line for line in model.lines if line]
    if model.metric_dashes:
        entries.extend(model.metrics)
    return entries


def numbers(svg: str) -> list[float]:
    """The texts of the document's `text` elements that `float` reads, with `−` read as `-`."""
    return [float(text.replace("\u2212", "-")) for text in texts(svg) if reads_as_float(text)]


def marked_lines(svg: str) -> list[list[int]]:
    """Of each panel's group, `axes_1` first, the number of round markers of each of its lines.

    matplotlib gives a panel's group an `id` of `axes_` and its number, and each line drawn in it
    a group of its own, directly under it, whose `id` starts with `line2d`; a line's markers are
    `use` elements, each naming by its `xlink:href` a `path` of the document, which for a round
    marker holds a curve, `C`. The grid's and the ticks' lines are in groups of their own, and an
    error bar's cap, a `line2d` group too, is a marker with no curve, so neither is counted.
    """
    root = ET.fromstring(svg)
    round_paths = {
        element.get("id")
        for element in root.iter(f"{{{SVG}}}path")
        if element.get("id") and "C" in element.get("d", "")
    }
    panels = [
        element for element in root.iter() if re.fullmatch(r"axes_\d+", element.get("id", ""))
    ]
    found: list[list[int]] = []
    for panel in panels:
        counts = [
            sum(
                1
                for use in child.iter(f"{{{SVG}}}use")
                if use.get(f"{{{XLINK}}}href", "").removeprefix("#") in round_paths
            )
            for child in panel
            if child.get("id", "").startswith("line2d")
        ]
        found.append([count for count in counts if count])
    return found


def expected_markers(model: ChartModel) -> list[list[int]]:
    """Of each panel, the number of points of each of its series, in the series' order."""
    return [[len(series.points) for series in panel.series] for panel in model.panels]


def words(svg: str) -> list[str]:
    """The texts of the document's `text` elements that are not numbers, sorted."""
    return sorted(text for text in texts(svg) if not is_number(text))


def in_order(found: list[str], xs: list[str]) -> list[str]:
    """The texts of `found` that are among `xs`, in the order of the document."""
    return [text for text in found if text in xs]


def assert_svg(svg: str) -> None:
    """The text is an SVG document, read by an XML parser, that ends with `</svg>` and one `\n`."""
    assert isinstance(svg, str)
    root = ET.fromstring(svg)
    assert root.tag == f"{{{SVG}}}svg"
    assert svg.endswith("</svg>\n")
    assert not svg.endswith("\n\n")


def with_panel(model: ChartModel, **changes: object) -> ChartModel:
    """The model with its one panel changed."""
    (panel,) = model.panels
    return replace(model, panels=(replace(panel, **changes),))


def with_bands(model: ChartModel, *bands: tuple[float, float]) -> ChartModel:
    """The model with the bands given in its first panel."""
    first, *rest = model.panels
    return replace(model, panels=(replace(first, bands=bands), *rest))


def run_python(code: str, *args: str, cwd: Path, env: dict[str, str] | None = None) -> str:
    """The standard output of `code` run by this Python in a process of its own.

    With `env`, the process has that environment, and otherwise this one's.
    """
    done = subprocess.run(
        [sys.executable, "-c", code, *args],
        capture_output=True,
        check=True,
        cwd=cwd,
        encoding="utf-8",
        env=env,
    )
    return done.stdout


def test_it_is_svg() -> None:
    """The text of `draw(M)` is an SVG document that ends with `</svg>` and one `\n`."""
    assert_svg(draw(M))


def test_its_texts() -> None:
    """Each text that must be is whole in a `text` element, and no other text is there."""
    found = texts(draw(M))
    for text in ("a", "b", "µs", "query/t4/small", "cost_$x$"):
        assert text in found, text
    assert "time_ns" not in found

    found = texts(draw(P))
    for text in (
        "a",
        "b",
        "first_$p$",
        "second",
        "µs",
        "ns",
        "small",
        "at_most_ratio",
        "at_least_ratio",
    ):
        assert text in found, text
    assert found.count("a") == 1
    assert found.count("b") == 1

    # Every text that is not a tick's number, each as often as it must be, and no other.
    assert words(draw(M)) == sorted(["a", "b", "µs", "query/t4/small", "cost_$x$"])
    assert words(draw(P)) == sorted(
        ["a", "b", "first_$p$", "second", "µs", "ns", "small", "at_most_ratio", "at_least_ratio"]
    )

    # The legend's entries in order, the lines' and then the metrics'; sorted, M's would be the
    # other way around.
    assert legend_texts(draw(M)) == ["query/t4/small", "cost_$x$"]
    assert legend_texts(draw(P)) == ["small", "at_most_ratio", "at_least_ratio"]

    under = replace(M, lines=("_under", "cost_$x$"))
    assert "_under" in texts(draw(under))


def test_the_same_text_twice(tmp_path: Path) -> None:
    """Two calls give equal texts, and a call in another process gives the same."""
    first = draw(M)
    assert draw(M) == first

    code = (
        "import sys\n"
        "from perfhistory.charts import ChartModel, ModelPanel, Point, Series\n"
        "from perfhistory.draw import draw\n"
        "model = eval(sys.argv[1])\n"
        "with open(sys.argv[2], 'w', encoding='utf-8', newline='') as file:\n"
        "    file.write(draw(model))\n"
    )
    out = tmp_path / "other.svg"
    run_python(code, repr(M), str(out), cwd=tmp_path)
    with out.open(encoding="utf-8", newline="") as file:
        assert file.read() == first


def test_no_date() -> None:
    """The image holds no `dc:date` element."""
    svg = draw(M)
    assert list(ET.fromstring(svg).iter(f"{{{DC}}}date")) == []
    assert "dc:date" not in svg


def test_nothing_left_behind() -> None:
    """The settings of matplotlib are as they were, and no figure of `pyplot` is open.

    The call is made under a setting that is not matplotlib's default, so that a call that sets
    the defaults for good, as `matplotlib.style.use("default")`, is seen.
    """
    with matplotlib.rc_context({"font.size": 30}):
        before = dict(matplotlib.rcParams)
        draw(M)
        assert dict(matplotlib.rcParams) == before
    assert matplotlib.pyplot.get_fignums() == []


def test_nothing_let_in() -> None:
    """Settings made before the call don't reach the image, which starts from the defaults."""
    plain = draw(M)
    other = cycler(color=["#000000"])
    with matplotlib.rc_context({"font.size": 30, "lines.linewidth": 7, "axes.prop_cycle": other}):
        assert draw(M) == plain


def test_no_matplotlibrc_let_in(tmp_path: Path) -> None:
    """In another process, a `matplotlibrc` of other settings doesn't reach the image."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "matplotlibrc").write_text(
        "font.size: 30\nlines.linewidth: 7\n", encoding="utf-8", newline=""
    )
    code = (
        "import sys\n"
        "from perfhistory.charts import ChartModel, ModelPanel, Point, Series\n"
        "from perfhistory.draw import draw\n"
        "import matplotlib\n"
        "model = eval(sys.argv[1])\n"
        "with open(sys.argv[2], 'w', encoding='utf-8', newline='') as file:\n"
        "    file.write(draw(model))\n"
        "print(matplotlib.rcParams['font.size'])\n"
    )
    out = tmp_path / "other.svg"
    env = {**os.environ, "MATPLOTLIBRC": str(config)}
    # The process read the file, so that the test can fail.
    assert run_python(code, repr(M), str(out), cwd=tmp_path, env=env) == "30.0\n"
    with out.open(encoding="utf-8", newline="") as file:
        assert file.read() == draw(M)


def test_no_matplotlib_use(tmp_path: Path) -> None:
    """In another process, a call of `draw` leaves the backend that the environment chose."""
    code = (
        "import sys\n"
        "import matplotlib\n"
        "from perfhistory.charts import ChartModel, ModelPanel, Point, Series\n"
        "from perfhistory.draw import draw\n"
        "draw(eval(sys.argv[1]))\n"
        "print(matplotlib.get_backend())\n"
    )
    env = {**os.environ, "MPLBACKEND": "pdf"}
    assert run_python(code, repr(M), cwd=tmp_path, env=env) == "pdf\n"


def test_no_pyplot(tmp_path: Path) -> None:
    """In another process, a call of `draw` leaves `matplotlib.pyplot` unimported."""
    code = (
        "import sys\n"
        "from perfhistory.charts import ChartModel, ModelPanel, Point, Series\n"
        "from perfhistory.draw import draw\n"
        "draw(eval(sys.argv[1]))\n"
        "print('matplotlib.pyplot' in sys.modules)\n"
    )
    assert run_python(code, repr(M), cwd=tmp_path) == "False\n"


NINETEEN = replace(
    M,
    lines=tuple(f"k{line:02}" for line in range(19)),
    panels=(
        ModelPanel(
            title=None,
            label="µs",
            series=tuple(
                Series(
                    label=f"k{line:02}",
                    metric=0,
                    line=line,
                    points=(Point(0, 1.0 + line, None, None), Point(1, 2.0 + line, None, None)),
                )
                for line in range(19)
            ),
            bands=(),
        ),
    ),
)

ONE_POINT = replace(
    M,
    lines=("cost_$x$",),
    panels=(ModelPanel(title=None, label="µs", series=(replace(COST, line=0),), bands=()),),
)

NEGATIVE = with_panel(
    M,
    series=(
        replace(SMALL, points=(Point(0, -0.5, -0.6, -0.4), Point(1, 0.12, None, None))),
        COST,
    ),
)

# x texts that no tick of matplotlib's prints, so that a text drawn as a tick is seen.
POSITIONS = replace(M, xs=("x10", "x100"), positions=(10.0, 100.0))

EMPTY_LINE = replace(
    M,
    lines=("",),
    panels=(ModelPanel(title=None, label="µs", series=(SMALL,), bands=()),),
)

THREE_METRICS = replace(
    P,
    metrics=("at_most_ratio", "at_least_ratio", "third_ratio"),
    panels=(
        replace(
            P.panels[0],
            series=(
                SMALL,
                replace(SMALL, metric=2, points=(Point(0, 0.2, None, None),)),
            ),
        ),
        P.panels[1],
    ),
)

# A `_$…$` in each kind of text: an x text, the x-axis's name, a y-axis's label and a metric.
DOLLARS = replace(
    P,
    xs=("a", "b_$c$"),
    x_label="n_$k$",
    metrics=("at_most_$r$", "at_least_ratio"),
    panels=(replace(P.panels[0], label="µs_$y$"), P.panels[1]),
)

# The first series has no point at `a`, so x texts placed in the order met would put `b` first.
SWAPPED = with_panel(M, series=(COST, SMALL))

# A panel whose values are all 0, as a count or a ratio often is.
ZEROS = with_panel(
    ONE_POINT,
    series=(replace(COST, line=0, points=(Point(0, 0.0, None, None), Point(1, 0.0, None, None))),),
)

# One x text, as every chart along the entries has after a project's first record.
ONE_X = replace(
    ONE_POINT,
    xs=("a",),
    panels=(
        ModelPanel(
            title=None,
            label="µs",
            series=(replace(COST, line=0, points=(Point(0, 2.0, None, None),)),),
            bands=(),
        ),
    ),
)

# P over x texts that no tick prints, at their positions on a log axis, with the x-axis's name.
P_POSITIONS = replace(P, xs=("x10", "x100"), positions=(10.0, 100.0), x_log=True, x_label="Length")

# The one line `small` in both of P's panels, as every line is in a chart of panels of rows.
ONE_LINE_TWO_PANELS = replace(
    P,
    lines=("small",),
    panels=(P.panels[0], replace(P.panels[1], series=(replace(COST, metric=1, line=0),))),
)

# Two lines whose labels read the same, which are still two.
SAME_TEXT_LINES = replace(M, lines=("small", "small"))

# A third metric that no series is of.
UNUSED_METRIC = replace(P, metrics=("at_most_ratio", "at_least_ratio", "third_ratio"))

# x texts that read as numbers, as `over` texts of lengths do, with values below 1, so that no
# tick of the y-axis prints them.
NUMBER_X = replace(
    M,
    xs=("100", "200", "5000"),
    lines=("k",),
    panels=(
        ModelPanel(
            title=None,
            label="µs",
            series=(
                Series(
                    label="k",
                    metric=0,
                    line=0,
                    points=tuple(Point(i, 0.1 * (i + 1), None, None) for i in range(3)),
                ),
            ),
            bands=(),
        ),
    ),
)

# P with the one y label of a shared y-axis, as the model of a chart with `share_y` always has.
SHARED_LABEL = replace(P, panels=(P.panels[0], replace(P.panels[1], label="µs")))

# Each case: its id, its model, and the texts that are whole in no `text` element.
KINDS: list[tuple[str, ChartModel, tuple[str, ...]]] = [
    ("y-log", replace(M, y_log=True), ()),
    ("band", with_bands(M, (0.05, 0.15)), ()),
    ("band-equal", with_bands(M, (0.1, 0.1)), ()),
    ("band-far-above", with_bands(M, (900.0, 1000.0)), ()),
    ("one-point", ONE_POINT, ()),
    ("nineteen-lines", NINETEEN, ()),
    ("negative", NEGATIVE, ()),
    ("x-label", replace(M, x_label="Length"), ()),
    ("positions", POSITIONS, ("x10", "x100")),
    ("positions-x-log", replace(POSITIONS, x_log=True), ("x10", "x100")),
    ("empty-line-label", EMPTY_LINE, ()),
    ("p", P, ()),
    ("p-own-y", replace(P, share_y=False), ()),
    ("p-y-log", replace(P, y_log=True), ()),
    ("p-own-y-log", replace(P, share_y=False, y_log=True), ()),
    ("p-two-bands", with_bands(P, (0.05, 0.15), (0.2, 0.2)), ()),
    ("p-three-metrics", THREE_METRICS, ()),
    ("p-no-line-labels", replace(P, lines=("", "")), ()),
    ("p-no-dashes", replace(P, metric_dashes=False), ("at_most_ratio", "at_least_ratio")),
    ("p-dollars", DOLLARS, ()),
    ("p-positions-x-log", P_POSITIONS, ("x10", "x100")),
    ("one-line-two-panels", ONE_LINE_TWO_PANELS, ()),
    ("same-text-lines", SAME_TEXT_LINES, ()),
    ("unused-metric", UNUSED_METRIC, ()),
    ("series-swapped", SWAPPED, ()),
    ("zeros", ZEROS, ()),
    ("one-x-text", ONE_X, ()),
    ("number-x-texts", NUMBER_X, ()),
    ("p-shared-label", SHARED_LABEL, ()),
    (
        "one-x-text-positions-x-log",
        replace(ONE_X, xs=("x10",), positions=(10.0,), x_log=True),
        ("x10",),
    ),
    ("positions-x-log-y-log", replace(POSITIONS, x_log=True, y_log=True), ("x10", "x100")),
]


@pytest.mark.parametrize(
    "model", [model for _, model, _ in KINDS], ids=[name for name, _, _ in KINDS]
)
def test_every_font_names_sans_serif(model: ChartModel) -> None:
    """Every font family the image names ends with the generic `sans-serif`.

    A log axis's powers, which matplotlib writes in `tspan`s of a font of their own, too.
    """
    families = [
        match.group(1)
        for element in ET.fromstring(draw(model)).iter()
        for match in re.finditer(r"font-family:\s*([^;]*)", element.get("style", ""))
    ]
    assert families
    assert [family for family in families if not family.strip().endswith("sans-serif")] == []


@pytest.mark.parametrize(
    ("model", "absent"),
    [(model, absent) for _, model, absent in KINDS],
    ids=[name for name, _, _ in KINDS],
)
def test_each_kind_of_model_draws(model: ChartModel, absent: tuple[str, ...]) -> None:
    """Each kind of model is drawn as SVG that holds its texts, and its legend if it has one."""
    svg = draw(model)
    assert_svg(svg)
    found = texts(svg)
    for text in expected_texts(model):
        assert text in found, text
    for text in absent:
        assert text not in found, text
    # Every text that is not a tick's number, each as often as it must be, and no other.
    assert words(svg) == sorted(text for text in expected_texts(model) if not is_number(text))
    # The ticks' texts are under the last panel alone; no other text of these models reads the same.
    # They are in the document in the order of the axis, which is that of the x texts.
    if model.positions is None:
        xs = [model.xs[i] for i in labeled(len(model.xs))]
        for text in xs:
            assert found.count(text) == 1, text
        assert in_order(found, xs) == xs
    # matplotlib's own tick numbers, as a log axis's powers, are not the text of their formula.
    for text in found:
        assert "\\mathdefault" not in text, text
    # With y_log every panel's y-axis is logarithmic, shared or not: its ticks are powers, which
    # `float` doesn't read, and with no positions, or with a log x-axis, no other tick is a number.
    if model.y_log and (model.positions is None or model.x_log):
        assert [text for text in found if reads_as_float(text)] == []
    # One legend is drawn exactly when a line has a label that is not empty, or with
    # metric_dashes, and none otherwise; matplotlib gives its group an `id` that starts with
    # `legend`.
    ids = [element.get("id", "") for element in ET.fromstring(svg).iter()]
    has_legend = any(line for line in model.lines) or model.metric_dashes
    assert sum(name.startswith("legend") for name in ids) == (1 if has_legend else 0)
    # Its entries are the lines' labels that are not empty, in the lines' order, then the metrics.
    if has_legend:
        assert legend_texts(svg) == expected_legend(model)
    # Each series is drawn in its own panel, as one line with a round marker at each point.
    assert marked_lines(svg) == expected_markers(model)


# COST with its one point at the first x text, in the place of the second.
COST_AT_A = replace(COST, points=(Point(0, 2.0, None, None),))

# NINETEEN with its series 0 and 6 given each other's line: one color, and two dashes.
_NINETEEN_SERIES = list(NINETEEN.panels[0].series)
NINETEEN_SWAPPED = with_panel(
    NINETEEN,
    series=(
        replace(_NINETEEN_SERIES[0], line=6),
        *_NINETEEN_SERIES[1:6],
        replace(_NINETEEN_SERIES[6], line=0),
        *_NINETEEN_SERIES[7:],
    ),
)


def with_second_panel(model: ChartModel, **changes: object) -> ChartModel:
    """The model with its second panel changed."""
    first, second = model.panels
    return replace(model, panels=(first, replace(second, **changes)))


# THREE_METRICS with its first panel's second series of metric 1, in the place of metric 2.
_THREE_FIRST = THREE_METRICS.panels[0]
THIRD_AS_SECOND = replace(
    THREE_METRICS,
    panels=(
        replace(
            _THREE_FIRST, series=(_THREE_FIRST.series[0], replace(_THREE_FIRST.series[1], metric=1))
        ),
        THREE_METRICS.panels[1],
    ),
)


# Each case: its id, and two models that differ in one part, whose images must differ.
PARTS: list[tuple[str, ChartModel, ChartModel]] = [
    ("y-log", M, replace(M, y_log=True)),
    ("x-log", POSITIONS, replace(POSITIONS, x_log=True)),
    ("share-y", P, replace(P, share_y=False)),
    ("band", M, with_bands(M, (0.05, 0.15))),
    ("second-band", with_bands(M, (0.05, 0.15)), with_bands(M, (0.05, 0.15), (1.0, 1.5))),
    (
        "low-and-high",
        M,
        with_panel(
            M,
            series=(
                replace(SMALL, points=(Point(0, 0.1, None, None), Point(1, 0.12, None, None))),
                COST,
            ),
        ),
    ),
    ("point-x", M, with_panel(M, series=(SMALL, COST_AT_A))),
    ("point-x-positions", POSITIONS, with_panel(POSITIONS, series=(SMALL, COST_AT_A))),
    ("positions", POSITIONS, replace(POSITIONS, positions=(10.0, 1000.0))),
    # The texts are the same: the second panel's series is of line 1, and then of line 0.
    ("line-color", P, ONE_LINE_TWO_PANELS),
    ("metric-dash", P, with_second_panel(P, series=(COST,))),
    # The texts are the same: a series of the third metric, dotted, and then of the second, dashed.
    ("third-metric-dash", THREE_METRICS, THIRD_AS_SECOND),
    ("line-dash", NINETEEN, NINETEEN_SWAPPED),
    ("band-second-panel", P, with_second_panel(P, bands=((1.0, 3.0),))),
    (
        "low-and-high-second-panel",
        P,
        with_second_panel(P, series=(replace(COST, metric=1, points=(Point(1, 2.0, 1.5, 2.5),)),)),
    ),
]


@pytest.mark.parametrize(
    ("first", "second"),
    [(first, second) for _, first, second in PARTS],
    ids=[name for name, _, _ in PARTS],
)
def test_each_part_changes_the_image(first: ChartModel, second: ChartModel) -> None:
    """Each part of a model is drawn.

    The parts are its log axes, its sharing of the y-axis, its bands and its bounds, in every
    panel, and where each point is, at its x text's number with positions, and each series' color
    and dash, by its line and its metric.
    """
    assert draw(first) != draw(second)


# NINETEEN with its series 0 and 18 given each other's line: the nineteenth line is solid again.
NINETEEN_LAST = with_panel(
    NINETEEN,
    series=(
        replace(_NINETEEN_SERIES[0], line=18),
        *_NINETEEN_SERIES[1:18],
        replace(_NINETEEN_SERIES[18], line=0),
    ),
)


def test_the_nineteenth_line_is_drawn_as_the_first() -> None:
    """The nineteenth line has the first's color and dash, so the two draw the same text."""
    assert draw(NINETEEN_LAST) == draw(NINETEEN)


# Values far above 0, so that an axis left to matplotlib's own range would start near 10.
SMALL_ABOVE = replace(SMALL, points=(Point(0, 10.0, None, None), Point(1, 12.0, None, None)))
COST_ABOVE = replace(COST, points=(Point(1, 11.0, None, None),))
ABOVE = with_panel(M, series=(SMALL_ABOVE, COST_ABOVE))

# P with a y-axis of each panel's own, each with values far above 0.
ABOVE_OWN = replace(
    P,
    share_y=False,
    panels=(
        replace(P.panels[0], series=(SMALL_ABOVE,)),
        replace(P.panels[1], series=(replace(COST_ABOVE, metric=1),)),
    ),
)

# Each case: its id, its model, and the number of its y-axes, each of which has a tick at 0.
FROM_0: list[tuple[str, ChartModel, int]] = [
    ("one-panel", ABOVE, 1),
    ("own-y", ABOVE_OWN, 2),
    # Nothing is below 0, and the least number is 0: an axis from 0 still.
    ("zeros", ZEROS, 1),
]


@pytest.mark.parametrize(
    ("model", "zeros"),
    [(model, zeros) for _, model, zeros in FROM_0],
    ids=[name for name, _, _ in FROM_0],
)
def test_the_y_axis_is_from_0(model: ChartModel, zeros: int) -> None:
    """Each y-axis that holds nothing below 0 is from 0.

    `0` is one of its ticks, and no tick is below it.
    """
    found = numbers(draw(model))
    assert found.count(0.0) == zeros
    assert [number for number in found if number < 0] == []


# Each case: its id, and a model of which a y-axis holds something below 0.
BELOW_0: list[tuple[str, ChartModel]] = [
    ("value", NEGATIVE),
    # The first panel holds nothing below 0, and shares its axis with the second, which does.
    (
        "shared-value",
        with_second_panel(
            P, series=(replace(COST, metric=1, points=(Point(1, -2.0, None, None),)),)
        ),
    ),
    (
        "low",
        with_panel(
            M,
            series=(
                replace(SMALL, points=(Point(0, 0.1, -0.5, 0.2), Point(1, 0.12, None, None))),
                COST,
            ),
        ),
    ),
    ("band", with_bands(M, (-0.5, 0.15))),
    # The first panel holds nothing below 0, and shares its axis with the second, whose band is.
    ("shared-band", with_second_panel(P, bands=((-1.0, 1.0),))),
]


@pytest.mark.parametrize(
    "model", [model for _, model in BELOW_0], ids=[name for name, _ in BELOW_0]
)
def test_the_y_axis_below_0(model: ChartModel) -> None:
    """A y-axis that holds a value, a bound or a band below 0 is not from 0: a tick is below 0."""
    assert any(number < 0 for number in numbers(draw(model)))


def test_an_own_y_axis_beside_one_below_0() -> None:
    """Without `share_y`, a panel's own numbers decide whether its y-axis is from 0.

    The first panel holds 10 and 12, and is from 0 though the second holds -2 alone, whose
    axis is not from 0: one tick reads 0, and some tick is below 0.
    """
    model = with_second_panel(
        ABOVE_OWN, series=(replace(COST_ABOVE, metric=1, points=(Point(1, -2.0, None, None),)),)
    )
    found = numbers(draw(model))
    assert found.count(0.0) == 1
    assert any(number < 0 for number in found)


def test_the_y_axis_holds_a_band() -> None:
    """A y-axis holds both numbers of a band, one of two equal numbers far above every point too.

    `M`'s values and bounds are at most 2, and its band (5, 5) is the line at 5 alone: its axis
    reaches 5, so a tick reads above 2.5.
    """
    assert max(numbers(draw(with_bands(M, (5.0, 5.0))))) > 2.5


def over_texts(n: int) -> ChartModel:
    """A model of one series over the x texts `e00` to `e{n - 1}`, with a point at each."""
    xs = tuple(f"e{i:02}" for i in range(n))
    series = Series(
        label="k",
        metric=0,
        line=0,
        points=tuple(Point(i, 1.0 + i, None, None) for i in range(n)),
    )
    return replace(
        M,
        xs=xs,
        lines=("k",),
        panels=(ModelPanel(title=None, label="µs", series=(series,), bands=()),),
    )


# Of 24, each; of 25, `e24`, `e22` and every second down to `e00`; of 50, `e49`, `e46` and every
# third down to `e01`, 17 in all.
X_TEXTS: list[tuple[int, list[int]]] = [
    (24, list(range(24))),
    (25, list(range(24, -1, -2))),
    (50, list(range(49, 0, -3))),
]


@pytest.mark.parametrize(("n", "indexes"), X_TEXTS, ids=["24", "25", "50"])
def test_the_x_texts_that_are_labeled(n: int, indexes: list[int]) -> None:
    """Of more than 24 x texts, every `k`-th counting back from the last is labeled.

    Every point is drawn, whether or not its x text is labeled.
    """
    model = over_texts(n)
    svg = draw(model)
    found = [text for text in texts(svg) if text.startswith("e")]
    if n == 50:
        assert len(found) == 17
    # Each once, in the order of the x texts.
    assert found == [f"e{i:02}" for i in sorted(indexes)]
    # A round marker at each of the n points.
    assert marked_lines(svg) == [[n]]


def test_has_matplotlib(monkeypatch: pytest.MonkeyPatch) -> None:
    """`has_matplotlib` is `True` here, and `False` where matplotlib's module is not found."""
    assert has_matplotlib() is True

    # `importlib.util.find_spec` gives `None` for a module whose entry in `sys.modules` is `None`,
    # however `draw.py` imports `find_spec`.
    monkeypatch.setitem(sys.modules, "matplotlib", None)
    assert importlib.util.find_spec("matplotlib") is None
    assert draw_module.has_matplotlib() is False


def test_has_matplotlib_in_another_process(tmp_path: Path) -> None:
    """In another process, which has not imported matplotlib, `has_matplotlib` is `True`.

    The call leaves `matplotlib` unimported.
    """
    code = (
        "import sys\n"
        "from perfhistory.draw import has_matplotlib\n"
        "print(has_matplotlib())\n"
        "print('matplotlib' in sys.modules)\n"
    )
    assert run_python(code, cwd=tmp_path) == "True\nFalse\n"


def test_no_import_without_the_extra(tmp_path: Path) -> None:
    """Importing `perfhistory.draw` and `perfhistory.cli` imports no matplotlib."""
    code = (
        "import sys\n"
        "import perfhistory.draw\n"
        "import perfhistory.cli\n"
        "print('matplotlib' in sys.modules)\n"
    )
    assert run_python(code, cwd=tmp_path) == "False\n"


@pytest.mark.parametrize("module", ["perfhistory.charts", "perfhistory.draw"])
def test_either_module_first(module: str, tmp_path: Path) -> None:
    """In a process of its own, either of the two modules is imported first."""
    assert run_python(f"import {module}\nprint('ok')\n", cwd=tmp_path) == "ok\n"
