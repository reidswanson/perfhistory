"""A project's sources, made the results to record (`docs/spec.md`, "Collecting")."""

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from perfhistory.errors import PerfhistoryError
from perfhistory.readers import Warn, read_source
from perfhistory.records import Metric, Record
from perfhistory.settings import Settings, Source


@dataclass(frozen=True)
class Result:
    """The metrics of one key, in the section of the table that lists it."""

    section: str
    key: str
    metrics: dict[str, Metric]  # in order


def collect(root: Path, settings: Settings, baseline: str, warn: Warn) -> list[Result]:
    """Every source read for a baseline, made the results to record, in the tables' order."""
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
    return [Result(listed[key], key, _divided(key, kept[key], elements.get(key))) for key in keys]


def sections(settings: Settings) -> dict[str, str]:
    """The section of each key that a row of the settings stands for, each key once.

    A key's section is the id of the table that lists it, and the keys are in the order of
    `docs/spec.md`, "Collecting", step 5.
    """
    found: dict[str, str] = {}
    for table in settings.tables:
        for line in table.lines():
            for key in line.keys:
                # a pivot table's two columns may show one key, which is listed once
                found.setdefault(key, table.id)
    return found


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
        if elements is not None and source.per_element and record.metric != "elements":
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
