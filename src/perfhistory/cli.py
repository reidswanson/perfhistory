"""The command, `perfhistory` (`docs/spec.md`, "The command")."""

import argparse
import os
import re
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Final

from perfhistory import __version__, awake, explorer
from perfhistory.charts import (
    band_warnings,
    check_charts,
    empty_charts,
    stale_charts,
    write_charts,
)
from perfhistory.collect import Result, collect, sections
from perfhistory.commands import run_command
from perfhistory.compare import compare
from perfhistory.errors import PerfhistoryError
from perfhistory.history import (
    UNNAMED,
    Entry,
    History,
    as_recorded,
    check_entry,
    load_history,
    record_entry,
    rename_key,
    with_entry,
)
from perfhistory.init import init, page_problem
from perfhistory.page import check_page, fill_page
from perfhistory.settings import SETTINGS, Settings, key_noise, load_settings
from perfhistory.tables import render_table
from perfhistory.trend import stale_trends, trend_cell, write_trends

# An entry's id, and the ids that are criterion's own directories (docs/spec.md, "The history").
ENTRY_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
RESERVED_IDS: Final = ("new", "base", "change", "report")

# The history's form of a date (docs/spec.md, "The history").
DATE_FORMAT: Final = "%Y-%m-%d %H:%M"

# The variable that names the machine when `--machine` does not (docs/spec.md, "The command").
MACHINE_VARIABLE: Final = "PERFHISTORY_MACHINE"

# The errors of `page`, `page --check` and `compare --baseline` (docs/spec.md, "The command").
NO_ENTRY: Final = "the history has no entry; record one first"
NOT_UP_TO_DATE: Final = "is not what the history gives; perfhistory page writes it"


def main(argv: Sequence[str] | None = None) -> int:
    """The exit status, in every case: the command run with `argv`, or with `sys.argv` without it.

    A usage error, the help and the version return the status of `argparse`'s `SystemExit`; an
    error of `docs/spec.md` is printed as `error: {message}` and returns 1; any other exception
    is not caught.
    """
    parser, commands = _parser()
    try:
        args = parser.parse_args(argv)
        command: str | None = args.command
        if command is not None:
            _check(commands[command], args)
        if args.version:
            print(f"perfhistory {__version__}")
            return 0
        if command is None:
            parser.error("a command is required")
        _dispatch(args)
    except SystemExit as stop:
        return _status(stop.code)
    except PerfhistoryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _parser() -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    """The command's parser, and each subcommand's by its name."""
    parser = argparse.ArgumentParser(
        prog="perfhistory",
        description="Records a project's benchmark results over time and shows them in its docs.",
        epilog=f"perfhistory {__version__}",
    )
    parser.add_argument(
        "--root",
        metavar="DIR",
        help=f"the project's root; default: the nearest directory with {SETTINGS}",
    )
    parser.add_argument("-V", "--version", action="store_true", help="print the version and exit")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    init = subparsers.add_parser("init", help=f"write {SETTINGS} and the page")
    init.add_argument("--page", metavar="PATH", help="the page's path below the root")

    run = subparsers.add_parser("run", help="run the benchmarks, saved under an id")
    run.add_argument("id", metavar="ID", help="the id to save the results under")
    run.add_argument(
        "--allow-sleep", action="store_true", help="do not ask the system to stay awake"
    )

    report = subparsers.add_parser("report", help="print the tables of a run")
    report.add_argument(
        "--baseline", metavar="ID", default="new", help="the run to collect; default: new"
    )

    record = subparsers.add_parser("record", help="record a run as an entry of the history")
    record.add_argument("id", metavar="ID", help="the run to collect, and the entry's id")
    record.add_argument("entry", metavar="ENTRY", help="what changed, in one line")
    record.add_argument("--date", metavar='"YYYY-MM-DD HH:MM"', help="the date; default: now")
    record.add_argument(
        "--machine",
        metavar="NAME",
        help=f"the machine; default: ${MACHINE_VARIABLE}, or {UNNAMED}",
    )

    page = subparsers.add_parser("page", help="fill the page and write the trends and charts")
    page.add_argument(
        "--check", action="store_true", help="write nothing; fail if the page is not up to date"
    )

    compare = subparsers.add_parser("compare", help="compare two entries, or an entry and a run")
    compare.add_argument("a", metavar="A", nargs="?", help="the older entry")
    compare.add_argument("b", metavar="B", nargs="?", help="the newer entry")
    compare.add_argument("--baseline", metavar="ID", help="compare the latest entry with this run")

    rename = subparsers.add_parser("rename", help="rename a key in the history")
    rename.add_argument("old", metavar="OLD", help="the key's name in the history")
    rename.add_argument("new", metavar="NEW", help="its new name")

    explorer_parser = subparsers.add_parser(
        "explorer", help="write the explorer, an HTML page of the history"
    )

    commands = {
        "init": init,
        "run": run,
        "report": report,
        "record": record,
        "page": page,
        "compare": compare,
        "rename": rename,
        "explorer": explorer_parser,
    }
    return parser, commands


def _check(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Checks the subcommand's arguments, each fault the usage error of `parser`'s `error`.

    `record`'s date and machine are made their final values: the date in the history's form,
    now without `--date`, and the machine from the option, the environment or `unnamed`.
    """
    command: str = args.command
    if command in ("run", "record"):
        _check_id(parser, args.id)
    if command == "record":
        if args.date is None:
            args.date = _history_date(datetime.now())
        else:
            try:
                args.date = _history_date(datetime.strptime(args.date, DATE_FORMAT))
            except ValueError:
                parser.error('--date must be "YYYY-MM-DD HH:MM"')
        machine = args.machine or os.environ.get(MACHINE_VARIABLE) or UNNAMED
        if _has_break(machine):
            parser.error("the machine must be one line of text")
        args.machine = machine
        if not args.entry or _has_break(args.entry):
            parser.error("the entry must be one line of text")
    elif command == "init" and args.page is not None:
        if not _is_below_root(args.page):
            parser.error("--page must be a path below the root, with / between its parts")
        problem = page_problem(args.page)
        if problem is not None:
            parser.error(f"--page {args.page} can't be the page: {problem}")
    elif command == "compare":
        if (args.a is None) != (args.b is None):
            parser.error("compare takes two entries or none")
        if args.baseline is not None and args.a is not None:
            parser.error("--baseline takes no A and B")
    elif command == "rename":
        if not args.new or "\t" in args.new or _has_break(args.new):
            parser.error("a key is text with no tab and no line break")
        if args.new == args.old:
            parser.error("OLD and NEW are the same key")


def _history_date(date: datetime) -> str:
    """`date` in the history's form, `YYYY-MM-DD HH:MM` (docs/spec.md, "The history").

    Not by `strftime("%Y")`, which glibc does not pad to four digits before the year 1000.
    """
    return date.isoformat(sep=" ", timespec="minutes")


def _check_id(parser: argparse.ArgumentParser, entry_id: str) -> None:
    """Checks that `entry_id` is an entry's id, each fault the usage error of `parser`'s `error`."""
    if ENTRY_ID.fullmatch(entry_id) is None:
        parser.error(
            f'the entry id {entry_id} must be letters, digits, ".", "_" and "-", '
            "and start with a letter or a digit"
        )
    if entry_id in RESERVED_IDS:
        parser.error(f'the entry id can\'t be "{entry_id}"')


def _has_break(text: str) -> bool:
    """Whether `text` holds a line break, a line feed or a carriage return."""
    return "\n" in text or "\r" in text


def _is_below_root(path: str) -> bool:
    """Whether `path` is a path below the root that `page = "{path}"` holds as it is.

    docs/spec.md, "`init`": no `"` and no control character, which a TOML text can't hold as
    they are, but for the tab, which is refused with them.
    """
    return (
        path != ""
        and not path.startswith("/")
        and not any(c in path for c in '\\:"')
        and not any(ord(c) < 0x20 or ord(c) == 0x7F for c in path)
        and ".." not in path.split("/")
    )


def _status(code: object) -> int:
    """The exit status of a `SystemExit`'s code: 0 for None, the code when it is a number."""
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    return 1


def _dispatch(args: argparse.Namespace) -> None:
    """Runs the subcommand that `args` names, with its checked arguments."""
    root: str | None = args.root
    command: str = args.command
    if command == "init":
        _init(root, args.page)
    elif command == "run":
        _run(root, args.id, args.allow_sleep)
    elif command == "report":
        _report(root, args.baseline)
    elif command == "record":
        _record(root, args.id, args.entry, args.date, args.machine)
    elif command == "page":
        _page(root, args.check)
    elif command == "compare":
        _compare(root, args.a, args.b, args.baseline)
    elif command == "rename":
        _rename(root, args.old, args.new)
    else:
        _explorer(root)


# Each subcommand, from `--root` as given (None without it): it finds the root and loads the
# settings itself, prints what it prints, and raises `PerfhistoryError` on an error.


def _init(root: str | None, page: str | None) -> None:
    """`init`: writes the two files into the root, or the current directory, and prints its lines.

    `page` is `--page`, checked, or None without it.
    """
    # docs/spec.md, "`init`": named by the option's text, which `Path` would normalize
    if root is not None and Path(root).exists() and not Path(root).is_dir():
        raise PerfhistoryError(f"{root} is not a directory")
    # docs/spec.md, "The command": init's root is the current directory, with no looking above
    for line in init(Path(root) if root is not None else Path.cwd(), page):
        print(line)


def _run(root: str | None, entry_id: str, allow_sleep: bool) -> None:
    """`run ID`: runs each `run` command in order, in the root, `{id}` replaced by `entry_id`.

    Unless `allow_sleep`, the system is asked not to sleep while the commands run.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    if not settings.runs:
        raise PerfhistoryError(f"{SETTINGS} has no run command")
    # docs/spec.md, "Keeping a run awake": one helper for the whole run, looked for only now
    if allow_sleep:
        _run_commands(directory, settings, entry_id)
    else:
        with awake.keep_awake(awake.machine_helper(), _warn):
            _run_commands(directory, settings, entry_id)


def _run_commands(directory: Path, settings: Settings, entry_id: str) -> None:
    """Runs each `run` command in order, and then warns of each one that was paused.

    The clocks are read just before each command starts and just after it ends, whatever
    ended it; the pauses' warnings are given whatever ended the loop (`docs/spec.md`,
    "Keeping a run awake").
    """
    warnings: list[str] = []
    try:
        for run in settings.runs:
            arguments = [argument.replace("{id}", entry_id) for argument in run.arguments]
            before = awake.read_clocks()
            try:
                # the terminal's own input and output, which none of the three is taken from
                run_command(arguments, directory, f"the command {run.text}", capture=False)
            finally:
                after = awake.read_clocks()
                warning = awake.pause_warning(run.text, before, after)
                if warning is not None:
                    warnings.append(warning)
    finally:
        for warning in warnings:
            _warn(warning)


def _report(root: str | None, baseline: str) -> None:
    """`report`: prints each shown table of the run collected for `baseline`; writes nothing."""
    directory = _find_root(root)
    settings = load_settings(directory)
    results = collect(directory, settings, baseline, _warn)
    cell = trend_cell(settings, load_history(directory, settings))
    texts = [
        f"### {table.id}\n\n{render_table(table, results, cell)}\n"
        for table in settings.tables
        if table.show
    ]
    print("".join(texts), end="")


def _record(root: str | None, entry_id: str, entry: str, date: str, machine: str) -> None:
    """`record ID ENTRY`: records the run `entry_id` as an entry, then fills the page and images.

    The images are the trends and the charts.

    `date` is in the history's form and `machine` is final, each as `_check` made it.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    results = collect(directory, settings, entry_id, _warn)
    # docs/spec.md, "Checking": before anything is written, and before the warnings
    check_page(directory, settings, results)
    # docs/spec.md, "The command": a run with no result, before the charts' check and the warnings,
    # so that it is not reported as a chart's fault
    check_entry(entry_id, results)
    history = load_history(directory, settings)
    new = Entry(entry_id, date, machine, entry, tuple(results))
    # docs/spec.md, "The command": the charts are checked against the history as it will be
    future = with_entry(history, new)
    check_charts(directory, settings, future)
    _warn_of_record(settings, history, entry_id, machine, results)
    for text in band_warnings(settings, future):
        _warn(text)
    _warn_of_empty_charts(settings, future)
    record_entry(directory, settings, new)
    history = load_history(directory, settings)
    fill_page(directory, settings, history)
    write_trends(directory, settings, history)
    write_charts(directory, settings, history)
    print(f"recorded {entry_id} in {settings.history}")


def _page(root: str | None, check: bool) -> None:
    """`page`: fills the page and writes the trends and the charts.

    With `check`, it checks them, writing nothing and drawing nothing.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    history = load_history(directory, settings)
    if not history.entries:
        raise PerfhistoryError(NO_ENTRY)
    if check:
        # with `write` false, the blocks still run, and raise as they would
        stale = fill_page(directory, settings, history, write=False)
        if stale:
            raise PerfhistoryError(f"{settings.page} {NOT_UP_TO_DATE}")
        # docs/spec.md, "The command": the first of the stale images, the two kinds together
        images = sorted(
            stale_trends(directory, settings, history) + stale_charts(directory, settings, history)
        )
        if images:
            raise PerfhistoryError(f"{images[0]} {NOT_UP_TO_DATE}")
        print(f"{settings.page} is up to date")
        return
    changed = fill_page(directory, settings, history)
    # docs/spec.md, "The command": a `wrote` line for each image written, those that were stale,
    # the two kinds together in sorted order
    images = sorted(
        write_trends(directory, settings, history) + write_charts(directory, settings, history)
    )
    print(f"wrote {settings.page}" if changed else f"{settings.page} is up to date")
    for path in images:
        print(f"wrote {path}")
    _warn_of_empty_charts(settings, history)


def _compare(root: str | None, a: str | None, b: str | None, baseline: str | None) -> None:
    """`compare`: prints the table of two entries, or of the latest entry and a run.

    `a` and `b` are both given or both None, and `baseline` is None when they are given.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    history = load_history(directory, settings)
    entries = history.entries
    if baseline is not None:
        # docs/spec.md, "The command": found before the run is collected
        if not entries:
            raise PerfhistoryError(NO_ENTRY)
        results = collect(directory, settings, baseline, _warn)
        entry_a = entries[-1]
        entry_b = Entry(baseline, "", "", "", tuple(as_recorded(result) for result in results))
    elif a is None or b is None:
        if len(entries) < 2:
            raise PerfhistoryError("the history has fewer than two entries")
        entry_a, entry_b = entries[-2], entries[-1]
    else:
        by_id = {entry.id: entry for entry in entries}
        for entry_id in (a, b):
            if entry_id not in by_id:
                raise PerfhistoryError(f"no entry {entry_id} in {settings.history}")
        entry_a, entry_b = by_id[a], by_id[b]
    # docs/spec.md, "Comparing": a run that is not recorded has no machine to warn of
    if baseline is None and entry_a.machine != entry_b.machine:
        _warn(
            f"{entry_a.id} was measured on {entry_a.machine} and {entry_b.id} on {entry_b.machine}"
        )
    for one, other in ((entry_a, entry_b), (entry_b, entry_a)):
        keys = {result.key for result in other.results}
        for result in one.results:
            if result.key not in keys:
                _warn(f"{result.key} is only in {one.id}")
    print(compare(entry_a, entry_b, dict(settings.noise), key_noise(settings)), end="")


def _rename(root: str | None, old: str, new: str) -> None:
    """`rename OLD NEW`: renames the key in the history, then fills the page and images.

    It fills them as `page` does, printing none of its lines but its warnings.

    `new` is not empty, holds no tab and no line break, and is not `old`.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    rows = rename_key(directory, settings, old, new)
    # a history with a row of the key has an entry, which `fill_page` asks for
    history = load_history(directory, settings)
    fill_page(directory, settings, history)
    write_trends(directory, settings, history)
    write_charts(directory, settings, history)
    _warn_of_empty_charts(settings, history)
    print(f"renamed {old} to {new} in {rows} rows of {settings.history}")


def _explorer(root: str | None) -> None:
    """`explorer`: writes the explorer to the settings' `explorer` and prints `wrote {explorer}`.

    It looks for the three errors of `docs/spec.md`, "The explorer", in their order, before it
    writes anything; plotly by `explorer.has_plotly`, through the module.
    """
    directory = _find_root(root)
    settings = load_settings(directory)
    if settings.explorer is None:
        raise PerfhistoryError(f"{SETTINGS} has no explorer")
    history = load_history(directory, settings)
    if not history.entries:
        raise PerfhistoryError(NO_ENTRY)
    if not explorer.has_plotly():
        raise PerfhistoryError("the explorer needs plotly; install perfhistory[charts]")
    # docs/spec.md, "The explorer": written always, and no chart is checked, since none is drawn
    explorer.write_explorer(directory, settings, history)
    # named as the settings give it
    print(f"wrote {settings.explorer}")


def _find_root(root: str | None) -> Path:
    """The project's root (docs/spec.md, "The command").

    It is `--root`, or else the nearest of the current directory and its parents that holds
    `perfhistory.toml`.
    """
    if root is not None:
        directory = Path(root)
        if not (directory / SETTINGS).is_file():
            raise PerfhistoryError(f"no {SETTINGS} in {root}; perfhistory init writes one")
        return directory
    current = Path.cwd()
    for directory in (current, *current.parents):
        if (directory / SETTINGS).is_file():
            return directory
    raise PerfhistoryError(f"no {SETTINGS} in {current} or above it; perfhistory init writes one")


def _warn(text: str) -> None:
    """Prints a warning to standard error."""
    print(f"warning: {text}", file=sys.stderr)


def _warn_of_empty_charts(settings: Settings, history: History) -> None:
    """Warns of each chart with no point, in the settings' order (`docs/spec.md`, "The command")."""
    for chart_id in empty_charts(settings, history):
        _warn(f"the chart {chart_id} has no point")


def _warn_of_record(
    settings: Settings, history: History, entry_id: str, machine: str, results: list[Result]
) -> None:
    """Warns of what recording the results as `entry_id` changes, against the history as it was.

    In the order of `docs/spec.md`, "The command": an entry replaced, another machine, and each
    metric of the latest entry that has no result now.
    """
    if any(entry.id == entry_id for entry in history.entries):
        _warn(f"replacing the entry {entry_id}")
    if not history.entries:
        return
    latest = history.entries[-1]
    if latest.machine != machine:
        _warn(f"the latest entry was measured on {latest.machine} and this one on {machine}")
    standing = sections(settings)
    now = {result.key: result.metrics for result in results}
    for result in latest.results:
        if result.key not in standing:
            continue
        for metric in result.metrics:
            if metric not in now.get(result.key, {}):
                _warn(f"{metric} of {result.key} was in the latest entry and has no result now")
