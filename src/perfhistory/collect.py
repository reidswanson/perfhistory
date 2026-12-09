"""A project's sources, made the results to record (`docs/spec.md`, "Collecting")."""

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from perfhistory.errors import PerfhistoryError
from perfhistory.formats import history_value, scaled
from perfhistory.readers import Warn, read_source
from perfhistory.records import Metric, Record, Value
from perfhistory.settings import Settings, Source, key_noise, key_places


@dataclass(frozen=True)
class Result:
    """The metrics of one key, in the section of the table that lists it."""

    section: str
    key: str
    metrics: dict[str, Metric]  # in order


def collect(root: Path, settings: Settings, baseline: str, warn: Warn) -> list[Result]:
    """Every source read for a baseline, made the results to record, in the tables' order.

    It warns of each measurement that lacks what a time comes with (docs/spec.md, "What a time
    comes with"), once the results are made and only when no error was found.
    """
    listed = sections(settings)
    # each key's records, with the source of each, in the sources' order
    kept: dict[str, list[tuple[Source, Record]]] = {}
    for source in settings.sources:
        skipped: list[str] = []
        for record in read_source(root, source, baseline, warn):
            if record.key in listed:
                kept.setdefault(record.key, []).append((source, record))
            elif record.key not in skipped:
                skipped.append(record.key)
        for key in skipped:
            warn(f"skipped {key}: in no table")

    # docs/spec.md, "Collecting", step 5: the keys in the tables' order
    keys = [key for key in listed if key in kept]
    elements = _check(keys, kept)
    results = [
        Result(listed[key], key, _divided(key, kept[key], elements.get(key))) for key in keys
    ]
    # docs/spec.md, "Collecting", step 6: only once no step before found an error,
    # after every other warning
    for warning in _measurement_warnings(results, kept, key_noise(settings)):
        warn(warning)
    return results


def sections(settings: Settings) -> dict[str, str]:
    """The section of each key that a table of the settings stands for, each key once.

    A key's section is the id of the table that lists it, and the keys are in the order of
    `docs/spec.md`, "Collecting", step 5.
    """
    return {key: settings.tables[place.table].id for key, place in key_places(settings).items()}


def _check(keys: list[str], kept: dict[str, list[tuple[Source, Record]]]) -> dict[str, int | float]:
    """Checks the records kept (docs/spec.md, "Collecting", step 3), and gives each `elements`."""
    given = Counter(
        (record.key, record.metric) for records in kept.values() for _, record in records
    )
    elements: dict[str, int | float] = {}
    for key in keys:
        for _, record in kept[key]:
            if given[key, record.metric] > 1:
                raise PerfhistoryError(f"two sources give {record.metric} of {key}")
            metric = record.value
            if record.metric == "elements":
                count = metric.value
                # `not count > 0`, so that a NaN is refused too
                if isinstance(count, str) or not count > 0:
                    raise PerfhistoryError(f"{key}: elements must be a number above 0")
                elements[key] = count
            elif record.metric == "samples" and not _is_whole_count(metric.value):
                raise PerfhistoryError(f"{key}: samples must be a whole number above 0")
            _check_finite(key, record.metric, metric)
    return elements


def _divided(
    key: str, records: list[tuple[Source, Record]], elements: int | float | None
) -> dict[str, Metric]:
    """A key's metrics, each divided by `elements` where its source asks it to be.

    docs/spec.md, "Collecting", step 4.
    """
    metrics: dict[str, Metric] = {}
    for source, record in records:
        metric = record.value
        # `samples` is a count of the key's and not of an element's
        divides = record.metric not in ("elements", "samples")
        if elements is not None and source.per_element and divides:
            if isinstance(metric.value, str):
                raise PerfhistoryError(f"{key}: {record.metric} is text and can't be divided")
            metric = Metric(
                metric.value / elements,
                None if metric.low is None else metric.low / elements,
                None if metric.high is None else metric.high / elements,
            )
            _check_finite(key, record.metric, metric)
        metrics[record.metric] = metric
    return metrics


def _check_finite(key: str, name: str, metric: Metric) -> None:
    """Raises the error of a value, `low` or `high` that is not a finite number."""
    for number in (metric.value, metric.low, metric.high):
        if number is None or isinstance(number, str):
            continue
        try:
            finite = math.isfinite(number)
        except OverflowError:
            # an `int` too large for a `float`
            finite = False
        if not finite:
            raise PerfhistoryError(f"{key}: {name} is not a finite number")


def _is_whole_count(value: Value) -> bool:
    """Whether a `samples` is a whole number above 0: an `int`, as the records read one."""
    # a `bool` is no value that a reader gives, so an `int` is told from a `float` by its type
    return isinstance(value, int) and value > 0


def _measurement_warnings(
    results: list[Result],
    kept: dict[str, list[tuple[Source, Record]]],
    noise: dict[str, dict[str, float]],
) -> list[str]:
    """The warnings of the measurements (docs/spec.md, "What a time comes with").

    Each record of the results, a key's metric with the source that gave it, is looked at
    for the four problems of the page's table, in the order of the results and of each
    result's metrics; the records of one problem of one metric make one warning. `noise` is
    each result's key's noise for each metric, as `key_noise` gives it.
    """
    # one dict for each row of the page's table of problems: each (metric, problem) text met,
    # in the order its first record is met, with the keys of its records
    rows: list[dict[tuple[str, str], list[str]]] = [{}, {}, {}, {}]
    no_interval, no_samples, fewer_samples, wider_than_noise = range(4)

    def found(row: int, name: str, problem: str, key: str) -> None:
        rows[row].setdefault((name, problem), []).append(key)

    for result in results:
        samples = result.metrics.get("samples")
        # step 3 has checked that a `samples` is an `int`
        count = None if samples is None else cast(int, samples.value)
        for source, record in kept[result.key]:
            name = record.metric
            metric = result.metrics[name]
            if isinstance(metric.value, str):
                continue
            if name.endswith("_ns") and source.min_samples > 1:
                if metric.low is None:
                    found(no_interval, name, "no interval", result.key)
                if count is None:
                    found(no_samples, name, "no samples", result.key)
                elif count < source.min_samples:
                    problem = f"fewer than {source.min_samples} samples"
                    found(fewer_samples, name, problem, result.key)
            # every result's key is one a table stands for (`sections`),
            # as every key of `key_noise` is
            limit = noise[result.key].get(name)
            if limit is not None and _wider_than_noise(metric, limit):
                problem = f"an interval wider than the noise of {history_value(limit)}%"
                found(wider_than_noise, name, problem, result.key)

    warnings: list[str] = []
    for row in rows:
        for (name, problem), keys in row.items():
            more = "" if len(keys) == 1 else f" and {len(keys) - 1} more"
            warnings.append(f"{name}: {problem} for {keys[0]}{more}")
    return warnings


def interval_reach(metric: Metric) -> tuple[float, float] | None:
    """The two sides of the test of a number's interval against a noise, or None.

    `(above, base)`: the interval reaches further than a noise of `n` percent when
    `above > n * base` (docs/spec.md, "What a time comes with"). None for a metric that is not
    looked at: a text, a 0, or a number with no interval.
    """
    value = metric.value
    if isinstance(value, str) or value == 0 or metric.low is None or metric.high is None:
        return None
    # docs/spec.md, "What a time comes with": the comparison in floats, after `scaled`; the bounds
    # are subtracted after the scaling, since their width as written may overflow where neither
    # bound does
    value, low, high = scaled(value, metric.low, metric.high)
    return (high - low) * 50, abs(value)


def _wider_than_noise(metric: Metric, noise: float) -> bool:
    """Whether a number's interval reaches further to either side than its metric's noise.

    The page's comparison, and not a division, so that a bound of exactly the noise is not
    above it (docs/spec.md, "What a time comes with").
    """
    reach = interval_reach(metric)
    if reach is None:
        return False
    above, base = reach
    return above > noise * base
