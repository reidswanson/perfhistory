"""The table of what changed between two entries (`docs/spec.md`, "Comparing")."""

import math

from perfhistory.formats import cell, default_format
from perfhistory.history import Entry
from perfhistory.records import Metric


def compare(a: Entry, b: Entry) -> str:
    """The table of what changed from `a` to `b`, ending in a line break."""
    lines = [f"| Key | Metric | {a.id} | {b.id} | Change |\n", "|---|---|---:|---:|---:|\n"]
    before = {result.key: result.metrics for result in a.results}
    # docs/spec.md, "Comparing": in the order of B's rows
    for result in b.results:
        for name, new in result.metrics.items():
            old = before.get(result.key, {}).get(name)
            if old is None:
                continue
            x, y = old.value, new.value
            # docs/spec.md, "Comparing": a number in both, and not the same number
            if isinstance(x, str) or isinstance(y, str) or x == y:
                continue
            cells = [
                _shown("", Metric(result.key), "code"),
                name.replace("|", "\\|"),
                _shown(name, old, default_format(name, x)),
                _shown(name, new, default_format(name, y)),
                _change(x, y, old, new),
            ]
            lines.append(f"| {' | '.join(cells)} |\n")
    return "".join(lines)


def _shown(name: str, metric: Metric, format: str) -> str:
    """The cell of a metric that is a number, or of a text under `code`."""
    shown = cell(name, metric, format)
    # `cell` gives None only for a text under a numeric format, which no caller passes
    assert shown is not None
    return shown


def _change(x: float, y: float, a: Metric, b: Metric) -> str:
    """The change from `a`, whose value is `x`, to `b`, whose value is `y`, in percent.

    It is marked when the two intervals overlap.
    """
    if x == 0:
        return ""
    percent = (y / x - 1) * 100
    # docs/spec.md, "Comparing": a change too large for a float is the empty text, as from 0
    if not math.isfinite(percent):
        return ""
    change = format(percent, "+.1f")
    # a change that rounds to zero has no sign
    if change in ("+0.0", "-0.0"):
        change = "0.0"
    change += "%"
    if a.low is not None and a.high is not None and b.low is not None and b.high is not None:
        if a.low <= b.high and b.low <= a.high:
            change += " (intervals overlap)"
    return change
