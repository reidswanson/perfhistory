"""The trend images, and which are written where (`docs/spec.md`, "The trends")."""

import posixpath
from collections.abc import Callable, Sequence
from pathlib import Path

from perfhistory.formats import slug
from perfhistory.history import History
from perfhistory.settings import Settings

SVG_START = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="20" viewBox="0 0 80 20">'
GRAY = "#888888"


def trend_svg(points: Sequence[float]) -> str:
    """The text of the trend image of the points."""
    # docs/spec.md, "The trends": the points are divided by their greatest size first, which
    # changes no y, so that low + high and high - low can't overflow near the largest float
    size = max(abs(point) for point in points)
    if size != 0:
        points = [point / size for point in points]
    low, high = min(points), max(points)
    middle = (low + high) / 2
    span = max(high - low, max(abs(low), abs(high)) / 10)
    n = len(points)
    coordinates = []
    for i, value in enumerate(points):
        x = 3 + 74 * i / (n - 1) if n > 1 else 77
        y = 10 - 14 * (value - middle) / span if span != 0 else 10
        coordinates.append((f"{x:.1f}", f"{y:.1f}"))
    line = ""
    if n > 1:
        joined = " ".join(f"{x},{y}" for x, y in coordinates)
        line = f'<polyline points="{joined}" fill="none" stroke="{GRAY}" stroke-width="1.2"/>'
    x, y = coordinates[-1]
    dot = f'<circle cx="{x}" cy="{y}" r="2.2" fill="{GRAY}"/>'
    return f"{SVG_START}{line}{dot}</svg>\n"


def trend_path(settings: Settings, key: str, metric: str) -> str:
    """The path of the trend image of a key's metric, relative to the root."""
    return posixpath.join(settings.images, f"{slug(key)}.{metric}.svg")


def trend_link(settings: Settings, key: str, metric: str) -> str:
    """The link to the trend image of a key's metric, relative to the page."""
    return page_link(settings, trend_path(settings, key, metric))


def page_link(settings: Settings, path: str) -> str:
    """The link to a file below the root, by its path relative to the root, from the page.

    `docs/spec.md`, "The trends" and "The image": the path relative to the page's directory,
    with `/` between its parts.
    """
    # both paths are below the root: given a leading "/", relpath needs no current directory,
    # which it would otherwise ask for, and which may have been removed
    page_directory = "/" + posixpath.dirname(settings.page)
    return posixpath.relpath("/" + path, page_directory)


def trend_cell(settings: Settings, history: History) -> Callable[[str, str], str]:
    """The `trend_cell` of `render_table` for the history.

    It gives the cell of a key's metric: `![trend]({link})` when the history has a point of it,
    and the empty text when it has none.
    """

    def cell(key: str, metric: str) -> str:
        """The cell of the trend image of a key's metric."""
        if not history.points(key, metric):
            return ""
        return f"![trend]({trend_link(settings, key, metric)})"

    return cell


def write_trends(root: Path, settings: Settings, history: History) -> list[str]:
    """Writes the trend images that `stale_trends` would name, and no other: their paths.

    The paths are sorted, each once; an image that is as it would be written is left as it is.
    """
    images = _images(settings, history)
    stale = _stale(root, images)
    for path in stale:
        file = root / path
        # docs/spec.md, "The trends": the directory is made only when an image is written to it
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(images[path])
    return stale


def stale_trends(root: Path, settings: Settings, history: History) -> list[str]:
    """The paths of the trend images that are not as they would be written, sorted, each once."""
    return _stale(root, _images(settings, history))


def _stale(root: Path, images: dict[str, bytes]) -> list[str]:
    """The paths of the images whose file under `root` is not their bytes, sorted, each once."""
    stale = []
    for path, data in images.items():
        file = root / path
        if not file.is_file() or file.read_bytes() != data:
            stale.append(path)
    return sorted(stale)


def _images(settings: Settings, history: History) -> dict[str, bytes]:
    """The bytes of each trend image to write, by its path, for each key and metric with a point."""
    images: dict[str, bytes] = {}
    for table in settings.tables:
        if not table.show:
            continue
        for index, column in enumerate(table.columns):
            if column.format != "trend":
                continue
            # docs/spec.md, "The rules": a trend column shows each key its rows stand for in a
            # plain table, and its own key in a pivot table
            for line in table.lines():
                key = table.key(line, index)
                points = history.points(key, column.metric)
                if points:
                    path = trend_path(settings, key, column.metric)
                    images[path] = trend_svg(points).encode("utf-8")
    return images
