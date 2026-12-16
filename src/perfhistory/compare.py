"""The table of what changed between two entries (`docs/spec.md`, "Comparing")."""

import math
from collections.abc import Mapping

from perfhistory.formats import cell, default_format, scaled
from perfhistory.history import Entry
from perfhistory.records import Metric


def compare(
    a: Entry,
    b: Entry,
    noise: Mapping[str, float] | None = None,
    key_noise: Mapping[str, Mapping[str, float]] | None = None,
    witness: Mapping[str, str] | None = None,
) -> str:
    """The table of what changed from `a` to `b`, ending in a line break.

    `noise` gives a metric's noise in percent for a key that `key_noise` lacks, and `key_noise`
    gives each of its keys its noise for each metric; `witness` gives a metric's name its
    witness's (docs/spec.md, "Comparing"); `None` is as an empty mapping.
    """
    noise = noise or {}
    key_noise = key_noise or {}
    witness = witness or {}
    lines = [f"| Key | Metric | {a.id} | {b.id} | Change |\n", "|---|---|---:|---:|---:|\n"]
    before = {result.key: result.metrics for result in a.results}
    # docs/spec.md, "Comparing": in the order of B's rows
    for result in b.results:
        old_metrics = before.get(result.key, {})
        for name, new in result.metrics.items():
            # docs/spec.md, "Comparing": no row for `samples`, which differs at each run
            if name == "samples":
                continue
            old = old_metrics.get(name)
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
                _change(
                    x,
                    y,
                    old,
                    new,
                    _noise(result.key, name, noise, key_noise),
                    _steady(
                        result.key, name, old_metrics, result.metrics, noise, key_noise, witness
                    ),
                ),
            ]
            lines.append(f"| {' | '.join(cells)} |\n")
    return "".join(lines)


def _noise(
    key: str, name: str, noise: Mapping[str, float], key_noise: Mapping[str, Mapping[str, float]]
) -> float | None:
    """The noise of `key` for the metric `name`, or None (docs/spec.md, "Comparing").

    A key in `key_noise` has its mapping there whole, and never reads `noise`.
    """
    if key in key_noise:
        return key_noise[key].get(name)
    return noise.get(name)


def _steady(
    key: str,
    name: str,
    old_metrics: Mapping[str, Metric],
    new_metrics: Mapping[str, Metric],
    noise: Mapping[str, float],
    key_noise: Mapping[str, Mapping[str, float]],
    witness: Mapping[str, str],
) -> str | None:
    """The name of the metric `name`'s witness when it is steady for `key`, or None.

    `old_metrics` and `new_metrics` are the key's metrics in the first entry and the second.
    docs/spec.md, "Comparing": the key has a number for the witness in both entries,
    and the two are the same number, or their change is within the key's noise for the witness.
    """
    other = witness.get(name)
    if other is None:
        return None
    old = old_metrics.get(other)
    new = new_metrics.get(other)
    if old is None or new is None:
        return None
    x, y = old.value, new.value
    if isinstance(x, str) or isinstance(y, str):
        return None
    # the same number, compared as the numbers are, and not as floats
    if x == y or _within(x, y, _noise(key, other, noise, key_noise)):
        return other
    return None


def _within(x: float, y: float, noise: float | None) -> bool:
    """Whether the change from `x` to `y` is within `noise`, in percent; with None it is not.

    docs/spec.md, "Comparing": the page's comparison in floats, after `scaled`, and not the
    printed percent, so that a change whose two sides are equal in floats is within it.
    """
    if noise is None:
        return False
    x, y = scaled(x, y)
    return abs(y - x) * 100 <= noise * abs(x)


def _shown(name: str, metric: Metric, format: str) -> str:
    """The cell of a metric that is a number, or of a text under `code`."""
    shown = cell(name, metric, format)
    # `cell` gives None only for a text under a numeric format, which no caller passes
    assert shown is not None
    return shown


def _change(
    x: float, y: float, a: Metric, b: Metric, noise: float | None, steady: str | None
) -> str:
    """The change from `a`, whose value is `x`, to `b`, whose value is `y`, in percent.

    It is marked when it is within `noise`, the metric's noise in percent or None; otherwise when
    `steady`, the name of its witness where that is steady, is not None; and otherwise when the two
    intervals overlap.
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
    if _within(x, y, noise):
        return change + " (within noise)"
    if steady is not None:
        shown = steady.replace("|", "\\|")
        return change + f" ({shown} steady)"
    if a.low is not None and a.high is not None and b.low is not None and b.high is not None:
        if a.low <= b.high and b.low <= a.high:
            change += " (intervals overlap)"
    return change
