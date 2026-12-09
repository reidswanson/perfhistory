"""The noise measured from runs, and its text (`docs/spec.md`, "Measuring the noise")."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Final

from perfhistory.collect import Result
from perfhistory.formats import scaled, value_field
from perfhistory.history import as_recorded
from perfhistory.records import Metric
from perfhistory.settings import Settings, Table

LIMIT: Final = 2**53

# A name that TOML reads as a bare key, written as it is (docs/spec.md, "Measuring the noise").
# The class is spelled out, since \d and \w match digits and letters that are not ASCII.
_BARE: Final = re.compile(r"[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class RowNoise:
    """The noise measured for a row that stands out."""

    key: str  # the row's key, as the settings write it
    noise: tuple[tuple[str, int], ...]  # each metric's name and its noise, in the order met


@dataclass(frozen=True)
class TableNoise:
    """The noise measured for a table."""

    id: str
    noise: tuple[tuple[str, int], ...]  # each metric's name and its noise; () for none
    rows: tuple[RowNoise, ...]  # the rows with a noise, in the table's order
    measured: bool  # whether a key of the table has a value of one metric in two runs or more


@dataclass(frozen=True)
class Measured:
    """What `measure` found: each table's noise, and the warnings."""

    tables: tuple[TableNoise, ...]  # one for each table of the settings, in their order
    warnings: tuple[str, ...]  # in the order of docs/spec.md, "Measuring the noise"


def difference(x: int | float, y: int | float) -> int | None:
    """The difference of two values in whole percent, or None when they have none.

    docs/spec.md, "Measuring the noise".
    """
    if x == y:
        return 0
    # compare's test of a change within a noise of n percent, with the smaller value as its base,
    # so that it holds whichever value is A; in floats scaled so that neither side overflows
    # (docs/spec.md, "Comparing" and "Measuring the noise")
    a, b = scaled(x, y)
    return _least_percent(abs(b - a) * 100, min(abs(a), abs(b)))


def _least_percent(above: float, base: float) -> int | None:
    """The least whole `n` of 1 to `LIMIT` for which `above <= float(n) * base`, or None.

    The test of a difference, and of an interval that a noise covers (docs/spec.md, "Measuring
    the noise"), each given its numbers already scaled.
    """
    if above > float(LIMIT) * base:
        return None
    # The test holds for every n above one for which it holds, so a binary search finds the
    # least: it holds at `high`, and does not below `least`.
    least, high = 1, LIMIT
    while least < high:
        middle = (least + high) // 2
        if above <= float(middle) * base:
            high = middle
        else:
            least = middle + 1
    return high


@dataclass(frozen=True)
class _Place:
    """Where a key stands in the settings: its table's place, and its row's, if it has a row."""

    table: int
    row: int | None  # None in a pivot table with no rows


# A run's value of a key's metric: the run's place among the runs, and the metric as recorded.
_Value = tuple[int, Metric]


def measure(settings: Settings, runs: Sequence[tuple[str, Sequence[Result]]]) -> Measured:
    """The noise measured from the runs, each an id with its results as `collect` gave them.

    docs/spec.md, "Measuring the noise": each table's noise and each row's, and the warnings
    that follow those of collecting.
    """
    places = _places(settings)
    ids = [run_id for run_id, _ in runs]
    # each run's results by their key, as reading the history would give them; a result whose
    # key no line stands for is passed over
    recorded = [
        {result.key: as_recorded(result) for result in results if result.key in places}
        for _, results in runs
    ]
    keys_of: list[list[str]] = [[] for _ in settings.tables]
    for key, place in places.items():
        keys_of[place.table].append(key)
    orders = [_order_met(keys, recorded) for keys in keys_of]
    values = {
        (key, name): _values(recorded, key, name)
        for key, place in places.items()
        for name in orders[place.table]
    }
    differences = {pair: _key_difference(found) for pair, found in values.items()}

    tables = []
    # each row's noise of each metric, by the row's place, for the fourth kind of warning
    row_noise: dict[_Place, dict[str, int]] = {}
    for index, table in enumerate(settings.tables):
        measured = any(
            len(values[(key, name)]) >= 2 for key in keys_of[index] for name in orders[index]
        )
        noise, rows = _table_noise(table, keys_of[index], places, orders[index], differences)
        tables.append(
            TableNoise(
                table.id,
                noise,
                tuple(RowNoise(table.rows[row].key, rows[row]) for row in sorted(rows)),
                measured,
            )
        )
        row_noise |= {_Place(index, row): dict(found) for row, found in rows.items()}

    warnings = [
        *_lacked(places, ids, recorded, orders, tables),
        *_no_percent(places, ids, orders, values),
        *_standing_out(tables, orders),
        *_wider(settings, places, runs, tables, row_noise),
    ]
    return Measured(tuple(tables), tuple(warnings))


def _places(settings: Settings) -> dict[str, _Place]:
    """Each key that a line stands for, in the order of the results, with its place.

    A key met again is passed over, as `key_noise` passes it over (docs/spec.md, "Measuring the
    noise").
    """
    places: dict[str, _Place] = {}
    for index, table in enumerate(settings.tables):
        for line in table.lines():
            # the row by its place, found by identity: two rows that compare equal are two rows
            row = (
                None
                if line.row is None
                else next(i for i, row in enumerate(table.rows) if row is line.row)
            )
            for key in line.keys:
                places.setdefault(key, _Place(index, row))
    return places


def _order_met(keys: Sequence[str], recorded: Sequence[dict[str, Result]]) -> list[str]:
    """The names of a table's metrics, in the order in which they are first met.

    Key by key, run by run, and each result's metrics in order: `samples` is passed over, and a
    text's name is among them (docs/spec.md, "Measuring the noise").
    """
    order: list[str] = []
    for key in keys:
        for found in recorded:
            if key in found:
                for name in found[key].metrics:
                    if name != "samples" and name not in order:
                        order.append(name)
    return order


def _values(recorded: Sequence[dict[str, Result]], key: str, name: str) -> list[_Value]:
    """Each run's value of the key's metric, in the order of the runs.

    A text is no value (docs/spec.md, "Measuring the noise"); `samples`, which has none, is no
    name of the order met, so it is never asked for.
    """
    found = []
    for index, results in enumerate(recorded):
        metric = results[key].metrics.get(name) if key in results else None
        if metric is not None and not isinstance(metric.value, str):
            found.append((index, metric))
    return found


def _number(metric: Metric) -> int | float:
    """The metric's value, which `_values` has kept only when it is a number."""
    assert not isinstance(metric.value, str)
    return metric.value


def _key_difference(values: Sequence[_Value]) -> int | None:
    """A key's difference: the largest of every two of its values, or None.

    None with fewer than two values, or when two of them have no difference.
    """
    if len(values) < 2:
        return None
    found = [difference(_number(x), _number(y)) for (_, x), (_, y) in combinations(values, 2)]
    if None in found:
        return None
    return max(n for n in found if n is not None)


def _table_noise(
    table: Table,
    keys: Sequence[str],
    places: dict[str, _Place],
    order: Sequence[str],
    differences: dict[tuple[str, str], int | None],
) -> tuple[tuple[tuple[str, int], ...], dict[int, tuple[tuple[str, int], ...]]]:
    """The table's noise, and the noise of each row that stands out, by the row's place.

    Both are found from the differences of the table's keys (docs/spec.md, "Measuring the
    noise").
    """
    noise: list[tuple[str, int]] = []
    rows: dict[int, list[tuple[str, int]]] = {}
    for name in order:
        found = [(key, n) for key in keys if (n := differences[(key, name)]) is not None]
        # a row's difference is the largest of its keys', and 0 when none of them has one
        by_row = [0] * len(table.rows)
        for key, n in found:
            row = places[key].row
            if row is not None:
                by_row[row] = max(by_row[row], n)
        changed = [row for row, n in enumerate(by_row) if n > 0]
        out = _row_that_stands_out(changed, by_row)
        if out is not None:
            rows.setdefault(out, []).append((name, by_row[out]))
            noise.append((name, max(by_row[row] for row in changed if row != out)))
        else:
            largest = max((n for _, n in found), default=0)
            if largest > 0:
                noise.append((name, largest))
    return tuple(noise), {row: tuple(found) for row, found in rows.items()}


def _row_that_stands_out(changed: Sequence[int], by_row: Sequence[int]) -> int | None:
    """The row that stands out among those that have changed, or None.

    It is the row whose difference is more than twice each other's, when three or more rows
    have changed.
    """
    if len(changed) < 3:
        return None
    largest = max(changed, key=lambda row: by_row[row])
    if all(by_row[largest] > 2 * by_row[row] for row in changed if row != largest):
        return largest
    return None


def _lacked(
    places: dict[str, _Place],
    ids: Sequence[str],
    recorded: Sequence[dict[str, Result]],
    orders: Sequence[Sequence[str]],
    tables: Sequence[TableNoise],
) -> list[str]:
    """The first kind of warning, what a run lacks.

    Run by run and key by key, and then each key of a measured table that no run has a result
    of.
    """
    warnings = []
    for index, run_id in enumerate(ids):
        for key, place in places.items():
            others = [found[key] for i, found in enumerate(recorded) if i != index and key in found]
            if key not in recorded[index]:
                if others:
                    warnings.append(f"{key} has no result in {run_id}")
                continue
            held = recorded[index][key].metrics
            for name in orders[place.table]:
                if name not in held and any(name in other.metrics for other in others):
                    warnings.append(f"{name} of {key} has no result in {run_id}")
    for key, place in places.items():
        if tables[place.table].measured and all(key not in found for found in recorded):
            warnings.append(f"{key} has no result in any run")
    return warnings


def _no_percent(
    places: dict[str, _Place],
    ids: Sequence[str],
    orders: Sequence[Sequence[str]],
    values: dict[tuple[str, str], list[_Value]],
) -> list[str]:
    """The second kind of warning, a change with no percent.

    Key by key, and each metric in the order met, of the first two values in the runs' order
    that have no difference.
    """
    warnings = []
    for key, place in places.items():
        for name in orders[place.table]:
            for (i, x), (j, y) in combinations(values[(key, name)], 2):
                if difference(_number(x), _number(y)) is None:
                    warnings.append(
                        f"{name} of {key} is {value_field(x)} in {ids[i]} and {value_field(y)} "
                        f"in {ids[j]}: a change with no percent"
                    )
                    break
    return warnings


def _standing_out(tables: Sequence[TableNoise], orders: Sequence[Sequence[str]]) -> list[str]:
    """The third kind of warning, a row that stands out: table by table, metric by metric."""
    warnings = []
    for table, order in zip(tables, orders, strict=True):
        noise = dict(table.noise)
        for name in order:
            for row in table.rows:
                own = dict(row.noise)
                if name in own:
                    # a row stands out only beside two other rows that have changed, so the table
                    # has a noise of the metric (docs/spec.md, "Measuring the noise")
                    warnings.append(
                        f"{name} of the row {row.key} stands out in the table {table.id}: "
                        f"{own[name]}% where no other row is above {noise[name]}%"
                    )
    return warnings


def _wider(
    settings: Settings,
    places: dict[str, _Place],
    runs: Sequence[tuple[str, Sequence[Result]]],
    tables: Sequence[TableNoise],
    row_noise: dict[_Place, dict[str, int]],
) -> list[str]:
    """The fourth kind of warning, an interval wider than the noise measured.

    One for each metric and each row, in the order in which its first record is met.
    """
    # each group's records, each its key, its run's id and its least cover or None, keyed by the
    # metric and the key's place, in the order met
    groups: dict[tuple[str, _Place], list[tuple[str, str, int | None]]] = {}
    noises: dict[tuple[str, _Place], tuple[int, str]] = {}
    for run_id, results in runs:
        for result in results:
            place = places.get(result.key)
            if place is None:
                continue
            for name, metric in result.metrics.items():
                found = _noise_of(settings, tables, row_noise, place, name)
                value = metric.value
                if (
                    found is None
                    or isinstance(value, str)
                    or value == 0
                    or metric.low is None
                    or metric.high is None
                ):
                    continue
                # docs/spec.md, "What a time comes with": the comparison in floats, after `scaled`
                scaled_value, low, high = scaled(value, metric.low, metric.high)
                above, base = (high - low) * 50, abs(scaled_value)
                if above > float(found[0]) * base:
                    groups.setdefault((name, place), []).append(
                        (result.key, run_id, _least_percent(above, base))
                    )
                    # a group has one noise, fixed by its metric and its place
                    noises.setdefault((name, place), found)
    warnings = []
    for (name, place), records in groups.items():
        n, where = noises[(name, place)]
        covers = [c for _, _, c in records]
        reaches = (
            "further than any percent"
            if None in covers
            else f"{max(c for c in covers if c is not None)}%"
        )
        key, run_id, _ = records[0]
        more = "" if len(records) == 1 else f" and {len(records) - 1} more"
        warnings.append(
            f"{name}: an interval reaches {reaches}, wider than the noise of {n}% of {where}, "
            f"for {key} in {run_id}{more}"
        )
    return warnings


def _noise_of(
    settings: Settings,
    tables: Sequence[TableNoise],
    row_noise: dict[_Place, dict[str, int]],
    place: _Place,
    name: str,
) -> tuple[int, str] | None:
    """The noise measured for a key's metric, with its place as a warning writes it, or None.

    It is its row's when its row has one of the metric, and otherwise its table's.
    """
    table = settings.tables[place.table]
    if name in row_noise.get(place, {}):
        assert place.row is not None
        where = f"the row {table.rows[place.row].key} of the table {table.id}"
        return row_noise[place][name], where
    noise = dict(tables[place.table].noise)
    if name in noise:
        return noise[name], f"the table {table.id}"
    return None


def noise_text(tables: Sequence[TableNoise]) -> str:
    """What `noise` prints for the tables, each ending in an empty line.

    docs/spec.md, "Measuring the noise".
    """
    text = ""
    for table in tables:
        text += f"[[table]] {table.id}\n"
        if table.noise:
            text += f"noise = {_inline(table.noise)}\n"
        elif table.measured:
            text += "no noise\n"
        else:
            text += "not measured\n"
        for row in table.rows:
            text += f"row {row.key}: noise = {_inline(row.noise)}\n"
        text += "\n"
    return text


def _inline(noise: tuple[tuple[str, int], ...]) -> str:
    """The noise as a TOML inline table, whose keys TOML reads back as the names."""
    return "{ " + ", ".join(f"{_name(name)} = {n}" for name, n in noise) + " }"


def _name(name: str) -> str:
    """The name as a TOML key: bare where TOML allows it, and otherwise a basic string.

    A JSON string is a TOML basic string but for U+007F, which TOML does not allow as it is.
    """
    if _BARE.fullmatch(name):
        return name
    return json.dumps(name, ensure_ascii=False).replace("\x7f", "\\u007f")
