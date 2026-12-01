"""The page's regions, filled, and a block's command (`docs/spec.md`, "The page" and "Blocks")."""

import os
import re
import subprocess
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from perfhistory.collect import Result
from perfhistory.errors import PerfhistoryError
from perfhistory.history import Entry, History
from perfhistory.records import Record, write_records
from perfhistory.settings import OWN_REGIONS, Block, Settings
from perfhistory.tables import render_table
from perfhistory.trend import trend_cell

# A marker line, whole: its id is any text of one character or more with no space
# (docs/spec.md, "The page").
MARKER = re.compile(r"<!-- perfhistory:(begin|end) ([^ ]+) -->")

ENTRIES_HEAD = "| Entry | Date | Machine | What changed |\n|---|---|---|---|\n"


def fill(
    text: str,
    page: str,
    texts: Mapping[str, str],
    own: Mapping[str, str],
    hidden: Collection[str] = (),
) -> str:
    """The page's text with its regions filled; `page` is its path, as the errors name it.

    `texts` holds the text of each region the page must have, by id, and `own` that of each of
    perfhistory's own regions, which it may have; `hidden` holds the hidden tables' ids, which
    have no region; an id in none of the three is no table's or block's.
    Each text is as `render_table` or `run_block` gives it; a last line break makes no difference.
    """
    filled: list[str] = []
    seen: set[str] = set()
    # the open region's id and the line of its begin
    open_id: str | None = None
    open_line = 0
    lines = _lines(text)
    for number, line in enumerate(lines, start=1):
        marker = MARKER.fullmatch(line)
        if marker is None:
            if open_id is None:
                filled.append(line)
            continue
        kind, region = marker.groups()
        # docs/spec.md, "The page": the errors found by reading the lines in order
        if open_id is not None and kind == "begin":
            raise PerfhistoryError(f"{page}:{open_line}: the region {open_id} is not closed")
        if kind == "end":
            if region != open_id:
                raise PerfhistoryError(f"{page}:{number}: no region {region} is open")
            filled += _region(region, texts[region] if region in texts else own[region])
            open_id = None
            continue
        if region in hidden:
            raise PerfhistoryError(
                f"{page}:{number}: the table {region} is hidden, and has no region"
            )
        if region not in texts and region not in own:
            raise PerfhistoryError(f"{page}:{number}: no table or block has the id {region}")
        if region in seen:
            raise PerfhistoryError(f"{page}:{number}: a second region for {region}")
        seen.add(region)
        open_id, open_line = region, number
    if open_id is not None:
        raise PerfhistoryError(f"{page}:{open_line}: the region {open_id} is not closed")
    for region in texts:
        if region not in seen:
            raise PerfhistoryError(f"{page}: no region for {region}")
    return "".join(line + "\n" for line in filled)


def entry_table(entry: Entry) -> str:
    """The text of the region `entry`."""
    return ENTRIES_HEAD + _entry_row(entry)


def entries_table(history: History) -> str:
    """The text of the region `entries`."""
    return ENTRIES_HEAD + "".join(_entry_row(entry) for entry in reversed(history.entries))


def run_block(root: Path, settings: Settings, block: Block, entry: Entry) -> str:
    """The text a block's command prints, given the records of the entry."""
    records = [
        Record(result.key, name, metric)
        for result in entry.results
        for name, metric in result.metrics.items()
    ]
    environment = os.environ | {
        "PERFHISTORY_ENTRY_ID": entry.id,
        "PERFHISTORY_ENTRY_DATE": entry.date,
        "PERFHISTORY_ENTRY_MACHINE": entry.machine,
        "PERFHISTORY_ENTRY_TEXT": entry.text,
        "PERFHISTORY_HISTORY": settings.history,
    }
    try:
        # standard error is passed through, to this process's own
        done = subprocess.run(
            block.command.arguments,
            cwd=root,
            input=write_records(records).encode("utf-8"),
            stdout=subprocess.PIPE,
            env=environment,
            check=False,
        )
    except OSError as error:
        raise PerfhistoryError(f"the block {block.id} failed: {error.strerror}") from error
    if done.returncode != 0:
        raise PerfhistoryError(f"the block {block.id} failed: status {done.returncode}")
    lines = _lines(done.stdout.decode("utf-8"))
    # docs/spec.md, "Blocks": put inside its region, a marker line would leave a page that no
    # command can fill
    if any(MARKER.fullmatch(line) for line in lines):
        raise PerfhistoryError(f"the block {block.id} printed a marker line")
    # docs/spec.md, "Blocks": line breaks at the text's end are dropped
    return "\n".join(lines).rstrip("\n")


def check_page(root: Path, settings: Settings, results: Sequence[Result]) -> None:
    """Raises what would stop the page from being filled from the results; writes nothing.

    It runs no block, and draws each shown table with every trend cell empty.
    """
    _check_regions(_read_page(root, settings).decode("utf-8"), settings)
    for table in settings.tables:
        if table.show:
            render_table(table, results, lambda key, metric: "")


def fill_page(root: Path, settings: Settings, history: History, write: bool = True) -> bool:
    """Fills the page from the history's latest entry: whether it changed.

    With `write` false, nothing is written, and the result is whether the page would change;
    the blocks still run, and raise as they would.
    The history has an entry at least: the commands report a history with none before they
    call it.
    """
    data = _read_page(root, settings)
    text = data.decode("utf-8")
    # docs/spec.md, "The page": the page's errors, then the tables', then the blocks'
    _check_regions(text, settings)
    latest = history.entries[-1]
    cell = trend_cell(settings, history)
    texts = {
        table.id: render_table(table, latest.results, cell)
        for table in settings.tables
        if table.show
    }
    for block in settings.blocks:
        texts[block.id] = run_block(root, settings, block, latest)
    own = {"entry": entry_table(latest), "entries": entries_table(history)}
    new = fill(text, settings.page, texts, own).encode("utf-8")
    # docs/spec.md, "The page": it changes when the bytes it would write differ from the file's
    if new == data:
        return False
    if write:
        _write_beside(root / settings.page, new)
    return True


def _lines(text: str) -> list[str]:
    r"""The lines of a text read with universal newlines, each without its line end.

    `\r\n` and a lone `\r` are line ends as `\n` is, and nothing else is one, where
    `str.splitlines` would split at U+2028 and others too (docs/spec.md, "The command").
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[-1] == "":
        # the last line's end, or an empty text
        lines.pop()
    return lines


def _region(region: str, text: str) -> list[str]:
    """The lines of a filled region (docs/spec.md, "The page")."""
    begin = f"<!-- perfhistory:begin {region} -->"
    end = f"<!-- perfhistory:end {region} -->"
    body = text.removesuffix("\n")
    if body == "":
        return [begin, "", end]
    return [begin, "", *body.split("\n"), "", end]


def _read_page(root: Path, settings: Settings) -> bytes:
    """The page's bytes, or the error of there being no page."""
    path = root / settings.page
    if not path.is_file():
        raise PerfhistoryError(f"{settings.page}: no such file; perfhistory init writes one")
    return path.read_bytes()


def _check_regions(text: str, settings: Settings) -> None:
    """Raises the first error of the page's regions, before any table is drawn or block run."""
    ids = [table.id for table in settings.tables if table.show]
    ids += [block.id for block in settings.blocks]
    hidden = [table.id for table in settings.tables if not table.show]
    fill(text, settings.page, dict.fromkeys(ids, ""), dict.fromkeys(OWN_REGIONS, ""), hidden)


def _entry_row(entry: Entry) -> str:
    """The row of an entry in the regions `entry` and `entries`."""
    machine = entry.machine.replace("|", "\\|")
    text = entry.text.replace("|", "\\|")
    return f"| `{entry.id}` | {entry.date} | {machine} | {text} |\n"


def _write_beside(path: Path, data: bytes) -> None:
    """Writes a file beside itself as `{name}.tmp`, flushed to disk, then moves it over itself."""
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        with open(temporary, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
