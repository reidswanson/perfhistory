"""The readers of criterion's, gungraun's and records' results (`docs/spec.md`, "The readers")."""

import json
import posixpath
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from perfhistory.errors import PerfhistoryError
from perfhistory.records import Metric, Record, read_records, universal_newlines
from perfhistory.settings import TEMPLATE_FIELD, Source

Warn = Callable[[str], None]

RUN_FIRST = "run the benchmarks first"

# The fields of a gungraun source's `key`, and the summary's field that fills each
# (docs/spec.md, "gungraun").
GUNGRAUN_FIELDS = {
    "function": "function_name",
    "id": "id",
    "group": "group",
    "module": "module_path",
}


@dataclass(frozen=True)
class _Result:
    """One result of a reader: what names it in the source, its key after `rename`, its records."""

    name: str
    key: str
    records: list[Record]


def read_source(root: Path, source: Source, baseline: str, warn: Warn) -> list[Record]:
    """The records of one source for a baseline, after its `rename`, in the reader's order."""
    if source.reader == "criterion":
        results = _criterion(root, source, baseline)
    elif source.reader == "gungraun":
        results = _gungraun(root, source, baseline, warn)
    else:
        results = _records(root, source, baseline)
    names: dict[str, str] = {}
    for result in results:
        # docs/spec.md, "The readers": two results of one source made the same key
        if names.setdefault(result.key, result.name) != result.name:
            raise PerfhistoryError(
                f"{_origin(source, baseline)}: two results are named {result.key}"
            )
    return [record for result in results for record in result.records]


def _renamed(source: Source, key: str) -> str:
    """A key after the source's `rename`, each pair in order."""
    for pattern, replacement in source.rename:
        key = pattern.sub(replacement, key)
    return key


def _origin(source: Source, baseline: str) -> str:
    """What names a source in an error: its path with its `{id}` replaced, or its command."""
    if source.command is not None:
        return f"the output of {source.command.text}"
    assert source.path is not None
    return source.path.replace("{id}", baseline)


def _files(root: Path, path: str, name: str) -> list[tuple[str, Path]]:
    """Each file of a name under a directory, by its path's text relative to the directory.

    The text has `/` between its parts, and the files are in the order of their texts
    (docs/spec.md, "criterion").
    """
    directory = root / path
    found = [(file.relative_to(directory).as_posix(), file) for file in directory.rglob(name)]
    return sorted(found, key=lambda pair: pair[0])


# A harness's JSON has no type to check it against: a file that is not what the harness writes
# ends in Python's traceback (docs/spec.md, "The readers").
def _read_json(file: Path) -> Any:  # noqa: ANN401
    """The JSON of a harness's file."""
    return json.loads(file.read_text(encoding="utf-8"))


# criterion


def _criterion(root: Path, source: Source, baseline: str) -> list[_Result]:
    """The results of a criterion source for a baseline."""
    assert source.path is not None
    if not (root / source.path).is_dir():
        raise PerfhistoryError(f"missing result: {source.path}; {RUN_FIRST}")
    files = [
        (text, file)
        for text, file in _files(root, source.path, "benchmark.json")
        if file.parent.name == baseline
    ]
    if not files:
        raise PerfhistoryError(
            f"no criterion results for the baseline {baseline} under {source.path}; {RUN_FIRST}"
        )
    return [
        _criterion_result(source, posixpath.join(source.path, text), file) for text, file in files
    ]


def _criterion_result(source: Source, shown: str, file: Path) -> _Result:
    """The result of one `benchmark.json`, which `shown` names relative to the root."""
    estimates_file = file.parent / "estimates.json"
    if not estimates_file.is_file():
        shown_estimates = posixpath.join(posixpath.dirname(shown), "estimates.json")
        raise PerfhistoryError(f"missing result: {shown_estimates}; {RUN_FIRST}")
    benchmark = _read_json(file)
    estimates = _read_json(estimates_file)
    key = _renamed(source, benchmark["full_id"])

    slope = estimates.get("slope")
    estimate = slope if isinstance(slope, dict) else estimates["mean"]
    interval = estimate["confidence_interval"]
    records = [
        Record(
            key,
            "time_ns",
            Metric(estimate["point_estimate"], interval["lower_bound"], interval["upper_bound"]),
        )
    ]

    throughput = benchmark["throughput"]
    elements = None
    size = None
    if isinstance(throughput, dict):
        if "Elements" in throughput:
            elements = throughput["Elements"]
        elif "ElementsAndBytes" in throughput:
            elements = throughput["ElementsAndBytes"]["elements"]
            size = throughput["ElementsAndBytes"]["bytes"]
        elif "Bytes" in throughput:
            size = throughput["Bytes"]
        elif "BytesDecimal" in throughput:
            size = throughput["BytesDecimal"]
    if elements is not None:
        records.append(Record(key, "elements", Metric(elements)))
    if size is not None:
        records.append(Record(key, "throughput_bytes", Metric(size)))
    return _Result(shown, key, records)


# gungraun


@dataclass(frozen=True)
class _Summary:
    """The result of one `summary.json`, and the baselines the file names."""

    result: _Result
    baselines: list[str | None]


def _gungraun(root: Path, source: Source, baseline: str, warn: Warn) -> list[_Result]:
    """The results of a gungraun source for a baseline, which warns of counts of another."""
    assert source.path is not None
    files = _files(root, source.path, "summary.json") if (root / source.path).is_dir() else []
    if not files:
        warn(f"no gungraun summary under {source.path}; run with --save-summary=json")
        return []
    results = []
    for text, file in files:
        result = _gungraun_result(source, posixpath.join(source.path, text), file)
        if baseline != "new" and result.baselines[0] != baseline:
            warn(f"the counts of {result.result.key} are not of the baseline {baseline}")
        results.append(result.result)
    return results


def _gungraun_result(source: Source, shown: str, file: Path) -> _Summary:
    """The result of one `summary.json`, which `shown` names relative to the root."""
    summary = _read_json(file)
    # the version is checked before anything else of the file is read
    if summary.get("version") != "7":
        version = json.dumps(summary["version"]) if "version" in summary else "none"
        raise PerfhistoryError(f'{shown}: summary version {version}, and perfhistory reads "7"')

    def field(match: re.Match[str]) -> str:
        """The text of one field of the key's template; `null` or absent is the empty text."""
        value = summary.get(GUNGRAUN_FIELDS[match.group(1)])
        return "" if value is None else str(value)

    name = TEMPLATE_FIELD.sub(field, source.key)
    key = _renamed(source, name)

    counts = summary["profiles"][0]["data"]["total"]["metrics"]
    if "Ir" not in counts:
        raise PerfhistoryError(f"{shown}: no Ir in the summary")

    def count(name: str) -> int:
        """The count of one of gungraun's metrics, for the latest run."""
        return counts[name]["values"]["new"]

    records = [Record(key, "instructions", Metric(count("Ir")))]
    if "LLhits" in counts and "RamHits" in counts:
        records.append(Record(key, "l1_misses", Metric(count("LLhits") + count("RamHits"))))
        records.append(Record(key, "ll_misses", Metric(count("RamHits"))))
    return _Summary(_Result(shown, key, records), summary["baselines"])


# records


def _records(root: Path, source: Source, baseline: str) -> list[_Result]:
    """The results of a records source for a baseline, one for each key in the text's order."""
    origin = _origin(source, baseline)
    if source.command is not None:
        text = _run(root, source, baseline)
    else:
        file = root / origin
        if not file.is_file():
            raise PerfhistoryError(f"missing result: {origin}; {RUN_FIRST}")
        text = file.read_bytes().decode("utf-8")
    # read with universal newlines, so that no carriage return reaches the history
    # (docs/spec.md, "The command")
    text = universal_newlines(text)
    # each record is a result of its own, named by its key as read, so that two keys made one
    # clash and the records keep the text's order
    results = []
    for record in read_records(text, origin):
        key = _renamed(source, record.key)
        results.append(_Result(record.key, key, [Record(key, record.metric, record.value)]))
    return results


def _run(root: Path, source: Source, baseline: str) -> str:
    """What a records source's command writes to standard output, run in the root."""
    assert source.command is not None
    arguments = [argument.replace("{id}", baseline) for argument in source.command.arguments]
    try:
        # standard error is passed through, to this process's own
        done = subprocess.run(arguments, cwd=root, stdout=subprocess.PIPE, check=False)
    except OSError as error:
        raise PerfhistoryError(
            f"the command {source.command.text} failed: {error.strerror}"
        ) from error
    if done.returncode != 0:
        raise PerfhistoryError(
            f"the command {source.command.text} failed: status {done.returncode}"
        )
    return done.stdout.decode("utf-8")
