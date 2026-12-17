"""Tests of `cli`, from `docs/spec.md`, "The command" and "A worked example", in `tests/sample/`."""

import json
import os
import re
import shutil
import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest
from support import (
    CHART,
    CRITERION_FIRST,
    ENDS,
    EXPECTED,
    HOLDS,
    HOLDS_PLAIN,
    NEEDS_MATPLOTLIB,
    S_SETTINGS,
    SAMPLE_ROOT,
    changed,
    edit_json,
    files,
    git,
    git_repository,
    helper,
    without_matplotlib,
    work_files,
    write_criterion_result,
)

from perfhistory import awake, draw
from perfhistory import explorer as explorer_module
from perfhistory.awake import Clocks, Helper
from perfhistory.charts import chart_hash, chart_model
from perfhistory.cli import main
from perfhistory.explorer import explorer_data, explorer_page
from perfhistory.history import History, load_history
from perfhistory.settings import load_settings

AFTER = (EXPECTED / "benchmarks.md").read_text(encoding="utf-8")

PAGE = "docs/benchmarks.md"
HISTORY = "docs/history.csv"
IMAGES = "docs/trend"

COMMANDS = (
    "init",
    "run",
    "report",
    "record",
    "page",
    "compare",
    "noise",
    "needed",
    "rename",
    "explorer",
)

# The line of the version, from the package's installed metadata, where `pyproject.toml` puts it
# (docs/spec.md, "The command").
VERSION = f"perfhistory {version('perfhistory')}"

# The warnings of collecting the sample for the baseline `first` (docs/spec.md, "A worked
# example").
FIRST_WARNINGS = (
    "warning: skipped extra: in no table\n"
    "warning: the counts of query/t4/large are not of the baseline first\n"
    "warning: skipped query/missing/small: in no table\n"
)

# The table of the region `search` once the entry `first` is recorded, as the expected page has it.
SEARCH_TABLE = "".join(line for line in AFTER.splitlines(keepends=True) if line.startswith("|"))

# The same table drawn with no history, every trend cell empty.
SEARCH_TABLE_NO_TRENDS = (
    "| List | Search | Time | 95% interval | Instructions | Peak | Trend |\n"
    "|---|---|---:|---:|---:|---:|---|\n"
    "| `small` | threshold 4 | 336 ns | 330 ns–343 ns | 2,049,880 | 455 KB |  |\n"
    "| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  |  |\n"
    "| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB |  |\n"
)

# The sample's first run command, as `perfhistory.toml` has it.
FIRST_RUN = (
    r"""command = "python3 -c \"import pathlib; """
    r'''pathlib.Path('ran-{id}').write_text('', encoding='utf-8')\""'''
)

# A second run command, which renames what the first wrote.
SECOND_RUN = (
    r"""command = "python3 -c \"import pathlib; """
    r'''pathlib.Path('ran-{id}').rename('then-{id}')\""'''
)

# A run command that writes to both of the terminal's streams, and its text as TOML reads it.
TERMINAL_RUN = (
    r'''command = "python3 -c \"import sys; print('out'); print('err', file=sys.stderr)\""'''
)
TERMINAL_TEXT = "python3 -c \"import sys; print('out'); print('err', file=sys.stderr)\""

WORDS_REGION = "<!-- perfhistory:begin words -->\n\nStale text.\n\n<!-- perfhistory:end words -->\n"

# The region `words` once a record has filled it.
WORDS_REGION_FILLED = (
    "<!-- perfhistory:begin words -->\n\nThe small list has 1000 words.\n\n"
    "<!-- perfhistory:end words -->\n"
)

NOT_UP_TO_DATE = "is not what the history gives; perfhistory page writes it"

# A run command that exits with status 0 while the helper `HOLDS` holds, `started` in the root
# and `ended` not, and with 1 otherwise.
HELD_RUN = (
    r"""command = "python3 -c \"import pathlib; """
    r"""raise SystemExit(int(not pathlib.Path('started').exists() """
    r'''or pathlib.Path('ended').exists()))\""'''
)

# A run command that interrupts its parent, `perfhistory` itself, as Ctrl-C does, and its text.
INTERRUPTING_RUN = (
    r"""command = "python3 -c \"import os, signal; """
    r'''os.kill(os.getppid(), signal.SIGINT)\""'''
)
INTERRUPTING_TEXT = 'python3 -c "import os, signal; os.kill(os.getppid(), signal.SIGINT)"'

# The texts of `FIRST_RUN` and `SECOND_RUN` as written, `{id}` not replaced, as a warning names
# a command.
FIRST_TEXT = (
    "python3 -c \"import pathlib; pathlib.Path('ran-{id}').write_text('', encoding='utf-8')\""
)
SECOND_TEXT = "python3 -c \"import pathlib; pathlib.Path('ran-{id}').rename('then-{id}')\""

# A run command that fails with status 3, and its error.
FAILING_RUN = r'command = "python3 -c \"raise SystemExit(3)\" {id}"'
FAILING_ERROR = 'error: the command python3 -c "raise SystemExit(3)" {id} failed: status 3\n'

# The warnings of a helper that does not hold (docs/spec.md, "Keeping a run awake").
NO_HELPER = (
    "warning: the machine may sleep during the run: no way to keep this system awake is known\n"
)
NOT_HELD = (
    f"warning: the machine may sleep during the run: {sys.executable} did not hold it awake\n"
)

# The clocks of a command paused for 2880 seconds, and of one after it that was not paused.
PAUSED_CLOCKS = (
    Clocks(1000.0, 50.0),
    Clocks(3980.0, 150.0),
    Clocks(4000.0, 170.0),
    Clocks(4010.0, 180.0),
)


@dataclass(frozen=True)
class Output:
    """What the command returned and printed."""

    status: int
    out: str
    err: str


def perfhistory(capsys: pytest.CaptureFixture[str], *args: str) -> Output:
    """Runs the command with `args` in the current directory."""
    capsys.readouterr()
    status = main(list(args))
    captured = capsys.readouterr()
    return Output(status, captured.out, captured.err)


def usage_error(output: Output, message: str) -> None:
    """Checks that `output` is the usage error `message`: 2, and its line last on standard error."""
    assert output.status == 2
    assert output.err.endswith(f"error: {message}\n")
    assert output.out == ""


def record(
    capsys: pytest.CaptureFixture[str],
    entry_id: str,
    text: str,
    date: str,
    machine: str = "box",
) -> Output:
    """Runs `record` with a date and a machine, and checks that it succeeded."""
    output = perfhistory(capsys, "record", entry_id, text, "--date", date, "--machine", machine)
    assert output.status == 0, output.err
    assert output.out == f"recorded {entry_id} in {HISTORY}\n"
    return output


def record_first(capsys: pytest.CaptureFixture[str], machine: str = "box") -> Output:
    """Records the sample's entry `first`, as docs/spec.md, "A worked example", does."""
    return record(capsys, "first", "The first entry", "2026-11-27 10:00", machine)


def record_second(capsys: pytest.CaptureFixture[str], machine: str = "box") -> Output:
    """Records the entry `second` of the fixture `second`, on the day after `first`."""
    return record(capsys, "second", "Faster", "2026-11-28 10:00", machine)


def own_warnings(err: str) -> list[str]:
    """The lines of standard error, less the warnings of collecting the sample's results.

    Checks that the lines kept are the last of standard error, since collecting comes first.
    """
    collecting = ("warning: skipped ", "warning: the counts of ")
    lines = err.splitlines()
    own = [line for line in lines if not line.startswith(collecting)]
    assert lines[len(lines) - len(own) :] == own, err
    return own


def history(root: Path) -> History:
    """The sample's history, loaded."""
    return load_history(root, load_settings(root))


def change(path: Path, old: str, new: str) -> None:
    """Changes a text file, `old` found once in it."""
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def change_settings(root: Path, old: str, new: str) -> None:
    """Changes the sample's `perfhistory.toml`, `old` found once in it."""
    change(root / "perfhistory.toml", old, new)


def report(table: str) -> str:
    """What `report` prints of the sample's one shown table."""
    return f"### search\n\n{table}\n"


def page_with(table: str) -> str:
    """The expected page with another table in the region `search`."""
    return AFTER.replace(SEARCH_TABLE, table)


@pytest.fixture(autouse=True)
def held_helper(monkeypatch: pytest.MonkeyPatch) -> None:
    """Puts a helper that holds in the place of the machine's, so no test asks the machine.

    A test that needs another helper puts it in place in its turn.
    """
    monkeypatch.setattr(awake, "machine_helper", lambda: helper(HOLDS_PLAIN))


def asks_nothing() -> Helper | None:
    """Stands for `machine_helper` where it must not be called: fails the test."""
    pytest.fail("machine_helper was called")


def use_helper(monkeypatch: pytest.MonkeyPatch, found: Helper | None) -> None:
    """Makes `machine_helper` give `found`."""
    monkeypatch.setattr(awake, "machine_helper", lambda: found)


def script_clocks(
    monkeypatch: pytest.MonkeyPatch,
    *clocks: Clocks,
    at_read: Callable[[], None] | None = None,
) -> list[Clocks]:
    """Makes `read_clocks` give each of `clocks` in turn, and fail the test once they are spent.

    Calls `at_read`, where one is given, at each read, before the clocks are given.
    Gives the list of those not read yet.
    """
    left = list(clocks)

    def read_clocks() -> Clocks:
        """The next of the clocks."""
        if at_read is not None:
            at_read()
        if not left:
            pytest.fail("the clocks were read once too often")
        return left.pop(0)

    monkeypatch.setattr(awake, "read_clocks", read_clocks)
    return left


def paused(command: str, duration: str = "48 min") -> str:
    """The warning of `command` paused for `duration` (docs/spec.md, "Keeping a run awake")."""
    return (
        f"warning: the command {command} was paused for about {duration}: "
        "the machine slept, or its clock was set\n"
    )


# The arguments, and the options


def test_each_tag_the_docs_name_is_the_version() -> None:
    # the README's installs and the skill's links name the release's tag, so that a release
    # which changes `pyproject.toml` alone leaves none of them behind; the skill names the
    # version with no `v` too, where its upgrade compares it with the version installed
    top = Path(__file__).parent.parent
    tag = f"v{version('perfhistory')}"
    for page, count in (("README.md", 3), ("skills/add-benchmarks/SKILL.md", 5)):
        text = (top / page).read_text(encoding="utf-8")
        tags = re.findall(r"perfhistory(?:@|/blob/|/)(v[0-9][0-9A-Za-z.]*)", text)
        assert tags == [tag] * count, page
    # the oldest version with a section of the upgrading page, which the upgrade's step 2 names
    oldest = {"0.1.1"}
    text = (top / "skills/add-benchmarks/SKILL.md").read_text(encoding="utf-8")
    named = set(re.findall(r"v?[0-9]+\.[0-9]+\.[0-9]+", text))
    assert named - oldest == {tag, version("perfhistory")}
    # a release adds its section to the upgrading page, as its newest
    lines = (top / "docs/upgrading.md").read_text(encoding="utf-8").splitlines()
    sections = [line for line in lines if line.startswith("### ")]
    assert sections[:1] == [f"### {version('perfhistory')}"]
    # the spec names the version it is of
    lines = (top / "docs/spec.md").read_text(encoding="utf-8").splitlines()
    assert f"This page says what version {version('perfhistory')} does, exactly." in lines


def test_version(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    for option in ("--version", "-V"):
        assert perfhistory(capsys, option) == Output(0, f"{VERSION}\n", "")
    # without arguments, `main` reads `sys.argv`, whatever its first is named
    monkeypatch.setattr(sys, "argv", ["anything", "--version"])
    capsys.readouterr()
    assert main() == 0
    assert capsys.readouterr().out == f"{VERSION}\n"
    # a subcommand after the option is not run
    assert perfhistory(capsys, "--version", "run", "first") == Output(0, f"{VERSION}\n", "")
    assert not (sample / "ran-first").exists()
    # a usage error that this page words is still that error, and the version is not printed
    usage_error(perfhistory(capsys, "--version", "run", "new"), 'the entry id can\'t be "new"')
    # after the subcommand's name, the option is a usage error of argparse's own
    output = perfhistory(capsys, "run", "first", "--version")
    assert output.status == 2
    assert output.out == ""
    assert not (sample / "ran-first").exists()


def test_help(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    long = perfhistory(capsys, "--help")
    short = perfhistory(capsys, "-h")
    assert long.status == 0 and long.err == ""
    assert short == long
    assert VERSION in long.out.splitlines()
    for command in COMMANDS:
        long = perfhistory(capsys, command, "--help")
        short = perfhistory(capsys, command, "-h")
        assert long.status == 0 and long.err == "", command
        assert short == long, command
        assert long.out.startswith(f"usage: perfhistory {command}"), command
        assert VERSION not in long.out.splitlines(), command
    # the help is all that any of them did
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "args",
    [
        ["--help", "--version"],
        ["--version", "--help"],
        ["-h", "-V"],
        ["-V", "-h"],
    ],
    ids=["help-version", "version-help", "h-V", "V-h"],
)
def test_help_wins_over_the_version(
    args: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    alone = perfhistory(capsys, "--help")
    assert perfhistory(capsys, *args) == Output(0, alone.out, "")


def test_no_subcommand(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    usage_error(perfhistory(capsys), "a command is required")


# The root


def test_the_root_is_found_from_a_directory_below(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    at_the_root = perfhistory(capsys, "report", "--baseline", "first")
    assert at_the_root == Output(0, report(SEARCH_TABLE_NO_TRENDS), FIRST_WARNINGS)
    monkeypatch.chdir(sample / "docs")
    assert perfhistory(capsys, "report", "--baseline", "first") == at_the_root
    deeper = sample / "docs/deeper"
    deeper.mkdir()
    monkeypatch.chdir(deeper)
    assert perfhistory(capsys, "report", "--baseline", "first") == at_the_root
    # the nearest directory that holds perfhistory.toml is the root, and not one further up
    (sample / "docs/perfhistory.toml").write_text('color = "red"\n', encoding="utf-8")
    assert perfhistory(capsys, "report", "--baseline", "first") == Output(
        1, "", "error: perfhistory.toml: unknown key color\n"
    )


# Each command but `init`, its arguments valid.
COMMANDS_WITH_A_ROOT = [
    ["run", "first"],
    ["report"],
    ["record", "first", "The first entry"],
    ["page"],
    ["page", "--check"],
    ["compare"],
    ["compare", "--baseline", "other"],
    ["noise", "first", "second"],
    ["noise"],
    ["needed", "--since", "main"],
    ["rename", "query/t4/small", "query/t4/x"],
    ["explorer"],
]
COMMAND_IDS = [
    "run",
    "report",
    "record",
    "page",
    "page-check",
    "compare",
    "compare-run",
    "noise-ids",
    "noise",
    "needed",
    "rename",
    "explorer",
]


@pytest.mark.parametrize("args", COMMANDS_WITH_A_ROOT, ids=COMMAND_IDS)
def test_no_settings_above(
    args: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    directory = Path.cwd()
    assert perfhistory(capsys, *args) == Output(
        1,
        "",
        f"error: no perfhistory.toml in {directory} or above it; perfhistory init writes one\n",
    )
    assert list(empty.iterdir()) == []


def test_root_option(
    sample: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "nothing").mkdir(parents=True)
    monkeypatch.chdir(elsewhere)
    # a --root that holds no perfhistory.toml, or does not exist, named by the option's text, for
    # every command
    for args in COMMANDS_WITH_A_ROOT:
        for text in ("nothing", "nothing/", str(elsewhere / "nothing"), "missing"):
            assert perfhistory(capsys, "--root", text, *args) == Output(
                1, "", f"error: no perfhistory.toml in {text}; perfhistory init writes one\n"
            ), (args, text)
    # and none is looked for above it, as the sample's docs/ shows
    monkeypatch.chdir(sample)
    for args in COMMANDS_WITH_A_ROOT:
        assert perfhistory(capsys, "--root", "docs", *args) == Output(
            1, "", "error: no perfhistory.toml in docs; perfhistory init writes one\n"
        ), args
    # given from elsewhere, absolute or relative
    expected = Output(0, report(SEARCH_TABLE_NO_TRENDS), FIRST_WARNINGS)
    monkeypatch.chdir(elsewhere)
    assert perfhistory(capsys, "--root", str(sample), "report", "--baseline", "first") == expected
    assert perfhistory(capsys, "--root", "../sample", "report", "--baseline", "first") == expected
    # `run` and `record` act in the root, and not in the current directory
    assert perfhistory(capsys, "--root", "../sample", "run", "first").status == 0
    assert (sample / "ran-first").exists()
    output = perfhistory(
        capsys,
        "--root",
        "../sample",
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "box",
    )
    assert output == Output(0, f"recorded first in {HISTORY}\n", FIRST_WARNINGS)
    assert (sample / HISTORY).read_bytes() == (EXPECTED / "history.csv").read_bytes()
    assert list(elsewhere.iterdir()) == [elsewhere / "nothing"]
    assert list((elsewhere / "nothing").iterdir()) == []


# report


def test_report(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    before = files(sample)
    assert perfhistory(capsys, "report", "--baseline", "first") == Output(
        0, report(SEARCH_TABLE_NO_TRENDS), FIRST_WARNINGS
    )
    assert files(sample) == before
    # the trend cells are those of the history as it is
    record_first(capsys)
    before = files(sample)
    assert perfhistory(capsys, "report", "--baseline", "first") == Output(
        0, report(SEARCH_TABLE), FIRST_WARNINGS
    )
    assert files(sample) == before
    # two shown tables, each in the settings' order
    change_settings(
        sample, "show = false\n", 'show = true\ncolumns = [{ head = "Words", metric = "words" }]\n'
    )
    before = files(sample)
    assert perfhistory(capsys, "report", "--baseline", "first") == Output(
        0,
        report(SEARCH_TABLE) + "### inputs\n\n| Words |\n|---:|\n| 1,000 |\n\n",
        FIRST_WARNINGS,
    )
    assert files(sample) == before


def test_report_without_a_baseline_reads_new(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    before = files(sample)
    assert perfhistory(capsys, "report") == Output(
        1,
        "",
        "error: no criterion results for the baseline new under target/criterion; "
        "run the benchmarks first\n",
    )
    assert files(sample) == before


# record


def test_record(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    output = record_first(capsys)
    assert output.err == FIRST_WARNINGS
    assert (sample / HISTORY).read_bytes() == (EXPECTED / "history.csv").read_bytes()
    assert (sample / PAGE).read_bytes() == (EXPECTED / "benchmarks.md").read_bytes()
    images = sorted(p.name for p in (sample / IMAGES).iterdir())
    assert images == sorted(p.name for p in (EXPECTED / "trend").iterdir())
    for name in images:
        assert (sample / IMAGES / name).read_bytes() == (EXPECTED / "trend" / name).read_bytes()
    assert (sample / "docs/bounds.tsv").read_bytes() == (sample / "target/bounds.tsv").read_bytes()


def test_record_checks_the_page_first(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change(sample / PAGE, WORDS_REGION, "")
    before = files(sample)
    output = perfhistory(
        capsys,
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "box",
    )
    assert output == Output(1, "", FIRST_WARNINGS + f"error: {PAGE}: no region for words\n")
    assert files(sample) == before
    assert not (sample / HISTORY).exists()
    assert not (sample / "docs/bounds.tsv").exists()
    assert not (sample / IMAGES).exists()


def test_record_warns_only_after_the_check(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    record_first(capsys)
    change(sample / PAGE, WORDS_REGION_FILLED, "")
    before = files(sample)
    # `replacing the entry first` and the machine's warning would be due, after the check
    output = perfhistory(
        capsys,
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "other",
    )
    assert output == Output(1, "", FIRST_WARNINGS + f"error: {PAGE}: no region for words\n")
    assert files(sample) == before


def test_record_checks_the_formats(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change(
        sample / "target/memory.tsv",
        "query/t4/small\tpeak_bytes\t455000",
        "query/t4/small\tpeak_bytes\tbig",
    )
    change_settings(
        sample,
        '{ head = "Peak", metric = "peak_bytes" }',
        '{ head = "Peak", metric = "peak_bytes", format = "bytes" }',
    )
    before = files(sample)
    output = perfhistory(
        capsys,
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "box",
    )
    assert output == Output(
        1,
        "",
        FIRST_WARNINGS
        + "error: query/t4/small: peak_bytes is text, and the column Peak is bytes\n",
    )
    assert files(sample) == before
    assert not (sample / HISTORY).exists()


def test_record_writes_nothing_for_a_carriage_return_in_a_field(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "The command": a records file is read with universal newlines, so a \r in a
    # field ends its line, and no history that no command could read is written
    monkeypatch.chdir(sample)
    (sample / "target/memory.tsv").write_bytes(b"inputs/small\tfile\tsmall\rtxt\n")
    before = files(sample)
    output = perfhistory(
        capsys,
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "box",
    )
    assert output.status == 1
    assert output.err.endswith("error: target/memory.tsv:2: unexpected line 'txt'\n")
    assert files(sample) == before


def test_record_keeps_the_entry_when_a_block_fails(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    words = (sample / "words.py").read_bytes()
    sample_page = (sample / PAGE).read_bytes()
    (sample / "words.py").write_text("raise SystemExit(4)\n", encoding="utf-8")
    # the check runs no block, so the entry is recorded and the artifact copied before the block
    # fails; the page is not written, and the trends, which come after it, are not
    output = perfhistory(
        capsys,
        "record",
        "first",
        "The first entry",
        "--date",
        "2026-11-27 10:00",
        "--machine",
        "box",
    )
    assert output == Output(1, "", FIRST_WARNINGS + "error: the block words failed: status 4\n")
    assert (sample / HISTORY).read_bytes() == (EXPECTED / "history.csv").read_bytes()
    assert (sample / "docs/bounds.tsv").read_bytes() == (sample / "target/bounds.tsv").read_bytes()
    assert (sample / PAGE).read_bytes() == sample_page
    assert not (sample / IMAGES).exists()
    # the block put right, `page` fills the page and writes the trends
    (sample / "words.py").write_bytes(words)
    images = sorted(p.name for p in (EXPECTED / "trend").iterdir())
    assert perfhistory(capsys, "page") == Output(
        0, f"wrote {PAGE}\n" + "".join(f"wrote {IMAGES}/{name}\n" for name in images), ""
    )
    assert (sample / PAGE).read_bytes() == (EXPECTED / "benchmarks.md").read_bytes()
    for name in images:
        assert (sample / IMAGES / name).read_bytes() == (EXPECTED / "trend" / name).read_bytes()


def test_record_warns_of_another_machine(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    assert own_warnings(record_first(capsys).err) == []
    after_first = (second / HISTORY).read_bytes()
    output = record_second(capsys, machine="other")
    assert own_warnings(output.err) == [
        "warning: the latest entry was measured on box and this one on other"
    ]
    latest = history(second).entries[-1]
    assert (latest.id, latest.machine) == ("second", "other")
    # the same machine: no warning
    (second / HISTORY).write_bytes(after_first)
    assert own_warnings(record_second(capsys).err) == []
    assert [e.id for e in history(second).entries] == ["first", "second"]


def test_record_warns_of_what_is_gone(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    record_first(capsys)
    after_first = (second / HISTORY).read_bytes()
    settings = (second / "perfhistory.toml").read_text(encoding="utf-8")
    top10 = second / "target/criterion/query/top10/small/second"
    shutil.rmtree(top10)
    gone_top10 = [
        "warning: time_ns of query/top10/small was in the latest entry and has no result now",
        "warning: elements of query/top10/small was in the latest entry and has no result now",
    ]
    # after the machine's warning, when both are due
    output = record_second(capsys, machine="other")
    assert own_warnings(output.err) == [
        "warning: the latest entry was measured on box and this one on other",
        *gone_top10,
    ]
    latest = history(second).entries[-1]
    assert latest.id == "second"
    assert "query/top10/small" not in [r.key for r in latest.results]
    (second / HISTORY).write_bytes(after_first)
    assert own_warnings(record_second(capsys).err) == gone_top10
    # no row of the settings stands for the key any longer
    (second / HISTORY).write_bytes(after_first)
    change_settings(second, '  { key = "query/top10/{}", label = ["`top(10)`"] },\n', "")
    assert own_warnings(record_second(capsys).err) == []
    # a key no row stands for does not end the warnings of the keys after it in the entry, as
    # `query/t4/large` is after `query/top10/small`
    (second / HISTORY).write_bytes(after_first)
    t4_large = second / "target/criterion/query/t4/large/second"
    shutil.move(t4_large, second / "t4-large-second")
    assert own_warnings(record_second(capsys).err) == [
        "warning: time_ns of query/t4/large was in the latest entry and has no result now",
    ]
    shutil.move(second / "t4-large-second", t4_large)
    (second / "perfhistory.toml").write_text(settings, encoding="utf-8")
    # a key whose time is gone and whose counts are still there
    (second / HISTORY).write_bytes(after_first)
    shutil.copytree(second / "target/criterion/query/top10/small/first", top10)
    shutil.rmtree(second / "target/criterion/query/t4/small/second")
    assert own_warnings(record_second(capsys).err) == [
        "warning: time_ns of query/t4/small was in the latest entry and has no result now",
        "warning: elements of query/t4/small was in the latest entry and has no result now",
    ]


def test_record_warns_of_replacing(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    record_first(capsys)
    # an id the history lacks
    assert own_warnings(record_second(capsys).err) == []
    # before the machine's warning, when both are due
    output = record_first(capsys, machine="other")
    assert own_warnings(output.err) == [
        "warning: replacing the entry first",
        "warning: the latest entry was measured on box and this one on other",
    ]
    assert [e.id for e in history(second).entries] == ["second", "first"]
    output = record_first(capsys, machine="other")
    assert own_warnings(output.err) == ["warning: replacing the entry first"]
    assert [e.id for e in history(second).entries] == ["second", "first"]


def test_record_defaults(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)

    def latest(*args: str) -> tuple[str, str]:
        """Records `first` with `args`, and gives the date and the machine recorded."""
        output = perfhistory(capsys, "record", "first", "The first entry", *args)
        assert output.status == 0, output.err
        entry = history(sample).entries[-1]
        return entry.date, entry.machine

    # no --date: now, in the history's form
    start = datetime.now().replace(second=0, microsecond=0)
    date, _ = latest("--machine", "box")
    end = datetime.now()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", date)
    assert start <= datetime.strptime(date, "%Y-%m-%d %H:%M") <= end
    # a date typed otherwise is recorded in the history's form
    assert latest("--date", "2026-1-5 9:05")[0] == "2026-01-05 09:05"
    # a year before 1000 keeps the form's four digits
    assert latest("--date", "0999-01-05 09:05")[0] == "0999-01-05 09:05"
    # the machine
    assert latest()[1] == "unnamed"
    monkeypatch.setenv("PERFHISTORY_MACHINE", "lab")
    assert latest()[1] == "lab"
    assert latest("--machine", "box")[1] == "box"
    assert latest("--machine", "")[1] == "lab"
    monkeypatch.setenv("PERFHISTORY_MACHINE", "")
    assert latest()[1] == "unnamed"
    monkeypatch.delenv("PERFHISTORY_MACHINE")
    assert latest("--machine", "")[1] == "unnamed"
    # the machine checked is the one chosen: the option's, when the environment's is not one line
    monkeypatch.setenv("PERFHISTORY_MACHINE", "a\nb")
    assert latest("--machine", "box")[1] == "box"


def test_record_takes_a_version_as_an_id(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    for path in CRITERION_FIRST:
        shutil.copytree(sample / path, sample / path.replace("/first", "/v0.2.0-rc_1"))
    record(capsys, "v0.2.0-rc_1", "A release", "2026-11-27 10:00")
    assert [e.id for e in history(sample).entries] == ["v0.2.0-rc_1"]


@pytest.mark.parametrize(
    ("args", "environment", "message"),
    [
        (
            ["a/b", "x"],
            None,
            'the entry id a/b must be letters, digits, ".", "_" and "-", '
            "and start with a letter or a digit",
        ),
        (
            [".hidden", "x"],
            None,
            'the entry id .hidden must be letters, digits, ".", "_" and "-", '
            "and start with a letter or a digit",
        ),
        (["new", "x"], None, 'the entry id can\'t be "new"'),
        (["base", "x"], None, 'the entry id can\'t be "base"'),
        (["change", "x"], None, 'the entry id can\'t be "change"'),
        (["report", "x"], None, 'the entry id can\'t be "report"'),
        (["first", "x", "--date", "2026-11-27"], None, '--date must be "YYYY-MM-DD HH:MM"'),
        # the checks in the page's order: the id, the date, the machine, then the entry
        (["new", ""], None, 'the entry id can\'t be "new"'),
        (["first", "", "--date", "x"], None, '--date must be "YYYY-MM-DD HH:MM"'),
        (["first", ""], None, "the entry must be one line of text"),
        (["first", "a\nb"], None, "the entry must be one line of text"),
        (["first", "a\rb"], None, "the entry must be one line of text"),
        (["first", "x", "--machine", "a\nb"], None, "the machine must be one line of text"),
        (["first", "x", "--machine", "a\rb"], None, "the machine must be one line of text"),
        (["first", "x"], "a\nb", "the machine must be one line of text"),
    ],
    ids=[
        "slash",
        "dot-first",
        "new",
        "base",
        "change",
        "report",
        "date-alone",
        "id-before-entry",
        "date-before-entry",
        "entry-empty",
        "entry-lf",
        "entry-cr",
        "machine-lf",
        "machine-cr",
        "environment-lf",
    ],
)
def test_record_usage_errors(
    args: list[str],
    environment: str | None,
    message: str,
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(sample)
    if environment is not None:
        monkeypatch.setenv("PERFHISTORY_MACHINE", environment)
    before = files(sample)
    usage_error(perfhistory(capsys, "record", *args), message)
    assert files(sample) == before


# page


def test_page(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    before = files(sample)
    assert perfhistory(capsys, "page") == Output(
        1, "", "error: the history has no entry; record one first\n"
    )
    assert files(sample) == before
    record_first(capsys)
    change(sample / PAGE, "| 336 ns |", "| 1 ns |")
    assert perfhistory(capsys, "page") == Output(0, f"wrote {PAGE}\n", "")
    assert (sample / PAGE).read_bytes() == (EXPECTED / "benchmarks.md").read_bytes()
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")
    # a line outside every region is the project's own
    change(sample / PAGE, "Between.\n", "Between, changed.\n")
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")
    assert "Between, changed.\n" in (sample / PAGE).read_text(encoding="utf-8")
    change(sample / PAGE, "Between, changed.\n", "Between.\n")
    # `page` writes the trends too, and names each that was stale, in sorted order: here not the
    # order the table shows them in, which has `query-top10-small` before `query-t4-large`
    large = sample / IMAGES / "query-t4-large.time_ns.svg"
    top10 = sample / IMAGES / "query-top10-small.time_ns.svg"
    large.unlink()
    top10.write_text("<svg/>\n", encoding="utf-8")
    assert perfhistory(capsys, "page") == Output(
        0,
        f"{PAGE} is up to date\nwrote {IMAGES}/{large.name}\nwrote {IMAGES}/{top10.name}\n",
        "",
    )
    for image in (large, top10):
        assert image.read_bytes() == (EXPECTED / "trend" / image.name).read_bytes()
    # the page and a trend both stale: the page's line first
    change(sample / PAGE, "| 336 ns |", "| 1 ns |")
    large.unlink()
    assert perfhistory(capsys, "page") == Output(
        0, f"wrote {PAGE}\nwrote {IMAGES}/{large.name}\n", ""
    )
    assert (sample / PAGE).read_bytes() == (EXPECTED / "benchmarks.md").read_bytes()
    assert large.read_bytes() == (EXPECTED / "trend" / large.name).read_bytes()


def test_page_check(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", "error: the history has no entry; record one first\n"
    )
    record_first(capsys)
    for path in sample.rglob("*"):
        os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    before = files(sample)
    assert perfhistory(capsys, "page", "--check") == Output(0, f"{PAGE} is up to date\n", "")
    assert files(sample) == before
    assert all(p.stat().st_mtime_ns == 1_000_000_000 for p in sample.rglob("*"))
    # a line changed by hand inside a region
    change(sample / PAGE, "| 336 ns |", "| 1 ns |")
    edited = (sample / PAGE).read_bytes()
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", f"error: {PAGE} {NOT_UP_TO_DATE}\n"
    )
    assert (sample / PAGE).read_bytes() == edited
    # the page is named before a stale trend
    large = sample / IMAGES / "query-t4-large.time_ns.svg"
    top10 = sample / IMAGES / "query-top10-small.time_ns.svg"
    large.unlink()
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", f"error: {PAGE} {NOT_UP_TO_DATE}\n"
    )
    # the page right, and trend images missing or changed: the first in sorted order
    shutil.copyfile(EXPECTED / "benchmarks.md", sample / PAGE)
    top10.write_text("<svg/>\n", encoding="utf-8")
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", f"error: {IMAGES}/query-t4-large.time_ns.svg {NOT_UP_TO_DATE}\n"
    )
    assert not large.exists()
    shutil.copyfile(EXPECTED / "trend" / large.name, large)
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", f"error: {IMAGES}/query-top10-small.time_ns.svg {NOT_UP_TO_DATE}\n"
    )
    assert top10.read_text(encoding="utf-8") == "<svg/>\n"
    # it runs the blocks
    shutil.copyfile(EXPECTED / "trend" / top10.name, top10)
    (sample / "words.py").write_text("raise SystemExit(4)\n", encoding="utf-8")
    assert perfhistory(capsys, "page", "--check") == Output(
        1, "", "error: the block words failed: status 4\n"
    )


# compare

COMPARE_HEAD = "| Key | Metric | first | second | Change |\n|---|---|---:|---:|---:|\n"
COMPARE_ROW = "| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% |\n"


def test_compare(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    # no entry: without ids, too few; with them, the first that the history lacks
    assert perfhistory(capsys, "compare") == Output(
        1, "", "error: the history has fewer than two entries\n"
    )
    assert perfhistory(capsys, "compare", "first", "second") == Output(
        1, "", f"error: no entry first in {HISTORY}\n"
    )
    record_first(capsys)
    assert perfhistory(capsys, "compare") == Output(
        1, "", "error: the history has fewer than two entries\n"
    )
    assert perfhistory(capsys, "compare", "first", "second") == Output(
        1, "", f"error: no entry second in {HISTORY}\n"
    )
    record_second(capsys)
    before = files(second)
    expected = Output(0, COMPARE_HEAD + COMPARE_ROW, "")
    assert perfhistory(capsys, "compare") == expected
    assert perfhistory(capsys, "compare", "first", "second") == expected
    assert perfhistory(capsys, "compare", "second", "first") == Output(
        0,
        "| Key | Metric | second | first | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `query/t4/small` | time_ns | 300 ns | 336 ns | +12.0% |\n",
        "",
    )
    usage_error(perfhistory(capsys, "compare", "first"), "compare takes two entries or none")
    usage_error(
        perfhistory(capsys, "compare", "--baseline", "other", "first"),
        "compare takes two entries or none",
    )
    # the first of A and B that the history lacks
    for args, missing in (
        (["none", "first"], "none"),
        (["first", "none"], "none"),
        (["x", "y"], "x"),
    ):
        assert perfhistory(capsys, "compare", *args) == Output(
            1, "", f"error: no entry {missing} in {HISTORY}\n"
        )
    assert files(second) == before


def test_compare_warns_of_two_machines(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    record_first(capsys)
    record_second(capsys, machine="other")
    assert perfhistory(capsys, "compare") == Output(
        0, COMPARE_HEAD + COMPARE_ROW, "warning: first was measured on box and second on other\n"
    )


def test_compare_warns_of_a_key_in_one_entry(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    record_first(capsys)
    record_second(capsys)
    assert perfhistory(capsys, "compare", "first", "second") == Output(
        0, COMPARE_HEAD + COMPARE_ROW, ""
    )
    # `third`: no `query/top10/small`, and a key that `second` lacks
    for path in CRITERION_FIRST:
        if "top10" not in path:
            shutil.copytree(
                second / path.replace("/first", "/second"),
                second / path.replace("/first", "/third"),
            )
    change_settings(
        second,
        'rows = [{ key = "inputs/small" }]',
        'rows = [{ key = "inputs/small" }, { key = "extra" }]',
    )
    record(capsys, "third", "Another", "2026-11-29 10:00", machine="other")
    expected = Output(
        0,
        "| Key | Metric | second | third | Change |\n|---|---|---:|---:|---:|\n",
        "warning: second was measured on box and third on other\n"
        "warning: query/top10/small is only in second\n"
        "warning: extra is only in third\n",
    )
    assert perfhistory(capsys, "compare", "second", "third") == expected
    assert perfhistory(capsys, "compare") == expected


def test_compare_with_a_run(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    # with no entry, nothing is collected, and so nothing is warned of
    assert perfhistory(capsys, "compare", "--baseline", "other") == Output(
        1, "", "error: the history has no entry; record one first\n"
    )
    # a value that a records source wrote with more figures than `history_value` keeps
    with (sample / "target/memory.tsv").open("a", encoding="utf-8") as memory:
        memory.write("query/t4/large\tratio\t12.3456789\n")
    record_first(capsys)
    before = files(sample)
    output = perfhistory(capsys, "compare", "--baseline", "other")
    assert output.status == 0
    assert output.out == (
        "| Key | Metric | first | other | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% |\n"
    )
    assert own_warnings(output.err) == ["warning: query/top10/small is only in first"]
    assert files(sample) == before
    # the run's interval, 295 ns to 332 ns, overlaps the entry's, 330 ns to 343 ns
    estimates = sample / "target/criterion/query/t4/small/other/estimates.json"
    edit_json(
        estimates, lambda data: data["mean"]["confidence_interval"].update(upper_bound=5312.0)
    )
    output = perfhistory(capsys, "compare", "--baseline", "other")
    assert output.status == 0
    assert output.out == (
        "| Key | Metric | first | other | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% (intervals overlap) |\n"
    )
    usage_error(
        perfhistory(capsys, "compare", "first", "second", "--baseline", "other"),
        "--baseline takes no A and B",
    )


# The warnings of collecting the fixture `second` for the baseline `second`, but for the noise's.
SECOND_WARNINGS = (
    "warning: skipped extra: in no table\n"
    "warning: the counts of query/t4/large are not of the baseline second\n"
    "warning: the counts of query/missing/small are not of the baseline second\n"
    "warning: the counts of query/t4/small are not of the baseline second\n"
    "warning: skipped query/missing/small: in no table\n"
)


@pytest.mark.parametrize(
    ("noise", "change", "wider"),
    [
        ("20", "-10.7% (within noise)", ""),
        # passes at the stub, which ignores the noise; kept so that a `compare` that marks every
        # change once a noise is given is found
        (
            "1",
            "-10.7%",
            "warning: time_ns: an interval wider than the noise of 1% "
            "for query/t4/small and 1 more\n",
        ),
    ],
)
def test_compare_reads_the_noise(
    noise: str,
    change: str,
    wider: str,
    second: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # docs/spec.md, "Comparing": the settings' noise, in each of the three forms; a change of
    # 10.7% is within a noise of 20 and not of 1. Collecting `second` for `--baseline` warns, of a
    # noise of 1 and not of 20, of `query/t4/small`'s 295 to 305 ns about 300 (`10 * 50 > 300`)
    # and `query/top10/small`'s 1.34 to 1.37 µs about 1.35 (`30 * 50 > 1350`), and not of
    # `query/t4/large`'s 24.94 to 25.3 ms about 25.1 (`0.36 * 50 < 25.1`) (docs/spec.md, "What a
    # time comes with")
    monkeypatch.chdir(second)
    change_settings(
        second,
        'images = "docs/trend"\n',
        f'images = "docs/trend"\nnoise = {{ time_ns = {noise} }}\n',
    )
    row = f"| `query/t4/small` | time_ns | 336 ns | 300 ns | {change} |\n"
    record_first(capsys)
    output = perfhistory(capsys, "compare", "--baseline", "second")
    assert output == Output(0, COMPARE_HEAD + row, SECOND_WARNINGS + wider)
    record_second(capsys)
    expected = Output(0, COMPARE_HEAD + row, "")
    assert perfhistory(capsys, "compare", "first", "second") == expected
    assert perfhistory(capsys, "compare") == expected


# Each of `a`, `b`, `c` and `d` at 100, in the entries of `project_s`.
ALL_AT_100 = {"a": 100, "b": 100, "c": 100, "d": 100}


def project_s(
    root: Path,
    one: dict[str, int],
    two: dict[str, int],
    run: dict[str, tuple[float, float, float]] | None = None,
) -> None:
    """Writes `S` to `root`, with a history of the entries `one` and `two`.

    Each entry gives each key named its `time_ns`, with no interval; a key that no row stands for
    is of the section `gone`. `run` gives each key its criterion result for the baseline `run`,
    its `time_ns`, `low` and `high`, each of 100 samples.
    """
    (root / "perfhistory.toml").write_text(S_SETTINGS, encoding="utf-8")
    (root / "docs").mkdir()
    sections = {"a": "fast", "b": "fast", "c": "slow", "d": "slow"}
    lines = ["id,date,machine,entry,section,key,metric,value,low,high\n"]
    for id, date, values in (("one", "2026-11-27 10:00", one), ("two", "2026-11-28 10:00", two)):
        for key, value in values.items():
            section = sections.get(key, "gone")
            lines.append(f"{id},{date},box,Entry {id},{section},{key},time_ns,{value},,\n")
    (root / HISTORY).write_text("".join(lines), encoding="utf-8")
    for key, (value, low, high) in (run or {}).items():
        write_criterion_result(root, key, "run", value, low, high)


def test_compare_marks_each_key_by_its_noise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "Comparing": a change of 5% is within `b`'s row's noise of 9 and `c`'s table's
    # 6, and not `a`'s 3 of the top level; `d` is the same number in both entries, and has no row
    monkeypatch.chdir(tmp_path)
    project_s(tmp_path, ALL_AT_100, {"a": 105, "b": 105, "c": 105, "d": 100})
    expected = Output(
        0,
        "| Key | Metric | one | two | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `a` | time_ns | 100 ns | 105 ns | +5.0% |\n"
        "| `b` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
        "| `c` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n",
        "",
    )
    assert perfhistory(capsys, "compare") == expected
    assert perfhistory(capsys, "compare", "one", "two") == expected


def test_compare_with_a_run_marks_each_key_by_its_noise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "Comparing": the run against the latest entry, `two`, as two recorded entries
    # are, `b` and `c` within their row's and their table's noise and `a` not; each interval of the
    # run, 1 to either side, is within every key's noise, so nothing is warned of
    monkeypatch.chdir(tmp_path)
    run = {
        "a": (105.0, 104.0, 106.0),
        "b": (105.0, 104.0, 106.0),
        "c": (105.0, 104.0, 106.0),
        "d": (100.0, 99.0, 101.0),
    }
    project_s(tmp_path, ALL_AT_100, ALL_AT_100, run)
    assert perfhistory(capsys, "compare", "--baseline", "run") == Output(
        0,
        "| Key | Metric | two | run | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `a` | time_ns | 100 ns | 105 ns | +5.0% |\n"
        "| `b` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n"
        "| `c` | time_ns | 100 ns | 105 ns | +5.0% (within noise) |\n",
        "",
    )


def test_compare_gives_a_key_in_no_row_the_top_levels_noise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "Comparing": a key that no table stands for any more has the top level's
    # noise, here 3 for a change of 2%; it is in both entries, of one machine, so nothing is warned
    # of. Passes before a key's noise is read, which gives every key the top level's: kept so that
    # such a key neither loses it nor ends the command in a `KeyError`
    monkeypatch.chdir(tmp_path)
    project_s(tmp_path, ALL_AT_100 | {"z": 100}, ALL_AT_100 | {"z": 102})
    assert perfhistory(capsys, "compare", "one", "two") == Output(
        0,
        "| Key | Metric | one | two | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `z` | time_ns | 100 ns | 102 ns | +2.0% (within noise) |\n",
        "",
    )


def project_witness(root: Path) -> None:
    """Writes a project of one key, `k`, whose settings give `time_ns` the witness `instructions`.

    The top level gives `time_ns` a noise of 5% and the table gives `instructions` 1%. Its history
    has `k`'s `time_ns` and `instructions` at 100 and 1,000 in `one` and at 120 and 1,005 in
    `two`, and its run gives them 144, between 143 and 145 of 100 samples, and 1,010.
    """
    (root / "perfhistory.toml").write_text(
        'page = "docs/benchmarks.md"\n'
        "noise = { time_ns = 5 }\n"
        'witness = { time_ns = "instructions" }\n'
        "\n"
        "[[source]]\n"
        'reader = "records"\n'
        'path = "target/records.tsv"\n'
        "\n"
        "[[table]]\n"
        'id = "ops"\n'
        'labels = ["Op"]\n'
        'columns = [{ head = "Time", metric = "time_ns" }]\n'
        'rows = [{ key = "k", label = ["k"] }]\n'
        "noise = { instructions = 1 }\n",
        encoding="utf-8",
    )
    (root / "docs").mkdir()
    (root / HISTORY).write_text(
        "id,date,machine,entry,section,key,metric,value,low,high\n"
        "one,2026-11-27 10:00,box,Entry one,ops,k,time_ns,100,,\n"
        "one,2026-11-27 10:00,box,Entry one,ops,k,instructions,1000,,\n"
        "two,2026-11-28 10:00,box,Entry two,ops,k,time_ns,120,,\n"
        "two,2026-11-28 10:00,box,Entry two,ops,k,instructions,1005,,\n",
        encoding="utf-8",
    )
    (root / "target").mkdir()
    (root / "target/records.tsv").write_text(
        "k\ttime_ns\t144\t143\t145\nk\tsamples\t100\nk\tinstructions\t1010\n", encoding="utf-8"
    )


def test_compare_marks_a_steady_witness(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "Comparing": the settings' witness, and the table's noise of it, between two
    # entries and between the latest entry and a run; a change of 20% of the time is past its 5%,
    # and the count's of 0.5% is within its 1%
    monkeypatch.chdir(tmp_path)
    project_witness(tmp_path)
    assert perfhistory(capsys, "compare", "one", "two") == Output(
        0,
        "| Key | Metric | one | two | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `k` | time_ns | 100 ns | 120 ns | +20.0% (instructions steady) |\n"
        "| `k` | instructions | 1,000 | 1,005 | +0.5% (within noise) |\n",
        "",
    )
    assert perfhistory(capsys, "compare", "--baseline", "run") == Output(
        0,
        "| Key | Metric | two | run | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `k` | time_ns | 120 ns | 144 ns | +20.0% (instructions steady) |\n"
        "| `k` | instructions | 1,005 | 1,010 | +0.5% (within noise) |\n",
        "",
    )


def test_report_warns_of_each_keys_noise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "What a time comes with": 10% to either side is wider than each key's noise,
    # and the keys of the three noises are warned of apart, in the order of their first records
    monkeypatch.chdir(tmp_path)
    ten = (100.0, 90.0, 110.0)
    project_s(tmp_path, ALL_AT_100, ALL_AT_100, {"a": ten, "b": ten, "c": ten, "d": ten})
    assert perfhistory(capsys, "report", "--baseline", "run") == Output(
        0,
        "### fast\n\n"
        "| Op | Time |\n|---|---:|\n| a | 100 ns |\n| b | 100 ns |\n\n"
        "### slow\n\n"
        "| Op | Time |\n|---|---:|\n| c | 100 ns |\n| d | 100 ns |\n\n",
        "warning: time_ns: an interval wider than the noise of 3% for a\n"
        "warning: time_ns: an interval wider than the noise of 9% for b\n"
        "warning: time_ns: an interval wider than the noise of 6% for c and 1 more\n",
    )


# noise (docs/spec.md, "Measuring the noise")

# A key's `time_ns`, `low` and `high` in a run.
Triple = tuple[float, float, float]

# The triple of a key that a test does not name.
USUAL: Triple = (100, 99, 101)

# The keys of `S`, in the order of the results.
S_KEYS = ("a", "b", "c", "d")

# Each key of `S` taken out of a run.
NONE_OF_S: dict[str, Triple | None] = dict.fromkeys(S_KEYS)

# The ids of the runs of the form with no `ID`, three of them.
NOISE_IDS = ("noise_1", "noise_2", "noise_3")

# The `run` command of `R`, the project of the tests of `noise` with no `ID`: `S` with `bench.py`
# as its one `run` command.
BENCH_RUN = 'command = "python3 bench.py {id}"'

# The records source of `R` with counts, and of a test with `ID`s.
COUNTS_LINES = 'reader = "records"\npath = "target/counts.tsv"'
COUNTS_SOURCE = f"\n[[source]]\n{COUNTS_LINES}\n"

# A gungraun source whose directory is not there.
GUNGRAUN_SOURCE = '\n[[source]]\nreader = "gungraun"\npath = "target/gungraun"\n'

# `R`'s `bench.py`: writes each key of the id that `runs.json` gives it, with
# `write_criterion_result`, and `target/counts.tsv` where the id has `counts`; exits with 1 for an
# id that `runs.json` lacks, and writes nothing to its streams.
BENCH = f"""
import json, pathlib, sys
sys.path.insert(0, {str(Path(__file__).parent)!r})
from support import write_criterion_result
runs = json.loads(pathlib.Path("runs.json").read_text(encoding="utf-8"))
run_id = sys.argv[1]
if run_id not in runs:
    sys.exit(1)
for key, value in runs[run_id].items():
    if key == "counts":
        pathlib.Path("target").mkdir(exist_ok=True)
        line = f"a\\tinstructions\\t{{value}}\\n"
        pathlib.Path("target/counts.tsv").write_bytes(line.encode("utf-8"))
    else:
        write_criterion_result(pathlib.Path("."), key, run_id, *value)
"""


def printed(fast: str, slow: str) -> str:
    """What `noise` prints of `S`: the second line of `fast` and of `slow`, and no row's line."""
    return f"[[table]] fast\n{fast}\n\n[[table]] slow\n{slow}\n\n"


def latest_alone(origin: str) -> str:
    """The warning of a source that holds its latest run alone, with `ID`s."""
    return (
        f"warning: {origin} holds its latest run alone, and is not measured: "
        "perfhistory noise with no ID measures it\n"
    )


def write_runs(root: Path, runs: dict[str, dict[str, Triple | None]]) -> None:
    """Writes criterion's results of each run: every key of `S` at `USUAL`, but those named.

    A key named with `None` has no result in the run; a key named that `S` lacks is written too.
    """
    for run_id, changes in runs.items():
        triples: dict[str, Triple | None] = dict.fromkeys(S_KEYS, USUAL) | changes
        for key, triple in triples.items():
            if triple is not None:
                write_criterion_result(root, key, run_id, *triple)


def project_ids(
    root: Path,
    runs: dict[str, dict[str, Triple | None]],
    settings: str = S_SETTINGS,
) -> None:
    """Writes `settings` to `root`, and the runs as `write_runs` does."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "perfhistory.toml").write_text(settings, encoding="utf-8")
    write_runs(root, runs)


def r_runs(
    changes: dict[str, dict[str, Any]],
    ids: tuple[str, ...] = NOISE_IDS,
    usual: Triple = USUAL,
) -> dict[str, dict[str, Any]]:
    """The object of `R`'s `runs.json`: every key of `S` at `usual` in each run, but those named.

    A key named with `None` is left out of its run.
    """
    runs: dict[str, dict[str, Any]] = {}
    for run_id in ids:
        run: dict[str, Any] = {key: list(usual) for key in S_KEYS} | changes.get(run_id, {})
        runs[run_id] = {key: value for key, value in run.items() if value is not None}
    return runs


def write_runs_json(root: Path, runs: dict[str, dict[str, Any]]) -> None:
    """Writes `R`'s `runs.json`."""
    (root / "runs.json").write_text(json.dumps(runs), encoding="utf-8")


def project_r(
    root: Path,
    runs: dict[str, dict[str, Any]],
    source: str = "",
    run: str = BENCH_RUN,
) -> None:
    """Writes `R` to `root`: `S`, then `source`, then the `run` command, with `bench.py`."""
    root.mkdir(parents=True, exist_ok=True)
    settings = S_SETTINGS + source + f"\n[[run]]\n{run}\n"
    (root / "perfhistory.toml").write_text(settings, encoding="utf-8")
    (root / "bench.py").write_text(BENCH, encoding="utf-8")
    write_runs_json(root, runs)


def saved(root: Path, key: str, run_id: str) -> bool:
    """Whether criterion's result of `key` is saved under `run_id`."""
    return (root / "target/criterion" / key / run_id / "benchmark.json").is_file()


# The second run of `test_noise`: `a` by 2%, `c` by 5% and `d` by 1%.
TWO: dict[str, Triple | None] = {"a": (102, 101, 103), "c": (105, 104, 106), "d": (101, 100, 102)}

# What `test_noise` prints of its two runs.
TWO_RUNS_OUT = (
    "[[table]] fast\nnoise = { time_ns = 2 }\n\n[[table]] slow\nnoise = { time_ns = 5 }\n\n"
)


@pytest.fixture
def no_helper_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Makes a look for a helper fail the test."""
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)


@pytest.mark.usefixtures("no_helper_asked")
def test_noise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `fast` has `a`'s 2; `slow` has `c`'s 5 and not `d`'s 1, two rows changed being too few for
    # one to stand out
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}, "two": TWO})
    assert perfhistory(capsys, "noise", "one", "two") == Output(0, TWO_RUNS_OUT, "")


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_writes_nothing_and_reads_no_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}, "two": TWO})
    before = files(tmp_path)
    assert perfhistory(capsys, "noise", "one", "two") == Output(0, TWO_RUNS_OUT, "")
    assert files(tmp_path) == before
    # a history file that `load_history` would refuse is not read
    (tmp_path / "docs").mkdir()
    (tmp_path / HISTORY).write_text("not a history", encoding="utf-8")
    before = files(tmp_path)
    assert perfhistory(capsys, "noise", "one", "two") == Output(0, TWO_RUNS_OUT, "")
    assert files(tmp_path) == before


# 5% to either side, wider than the top level's noise of 3 that `S` states.
WIDE: Triple = (100, 95, 105)

# `b` 9.5% to either side, wider than its row's noise of 9, and `c` 7%, wider than its table's 6.
WIDER_THAN_STATED: dict[str, Triple | None] = {"b": (100, 90.5, 109.5), "c": (100, 93, 107)}

# What `report` warns of a run of `WIDE` and `WIDER_THAN_STATED`, under the noise stated.
STATED_WARNINGS = (
    "warning: time_ns: an interval wider than the noise of 3% for a\n"
    "warning: time_ns: an interval wider than the noise of 9% for b\n"
    "warning: time_ns: an interval wider than the noise of 6% for c\n"
)


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_does_not_read_the_noise_stated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # each interval is wider than its key's noise stated, of the top level, a row or a table, and
    # none than the 10% measured; `report` reads the noise stated, and warns
    monkeypatch.chdir(tmp_path)
    run = dict.fromkeys(S_KEYS, WIDE) | WIDER_THAN_STATED
    project_ids(tmp_path, {"one": run, "two": run | {"a": (110, 105, 115)}})
    assert perfhistory(capsys, "noise", "one", "two") == Output(
        0, printed("noise = { time_ns = 10 }", "no noise"), ""
    )
    assert perfhistory(capsys, "report", "--baseline", "one").err == STATED_WARNINGS


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_warns_of_collecting_once_and_then_of_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `a` in `one` reaches 10% to either side, wider than the 2 measured
    monkeypatch.chdir(tmp_path)
    project_ids(
        tmp_path,
        {
            "one": {"a": (100, 90, 110), "z": USUAL},
            "two": {"a": (102, 101, 103), "b": None, "z": USUAL},
        },
    )
    assert perfhistory(capsys, "noise", "one", "two") == Output(
        0,
        printed("noise = { time_ns = 2 }", "no noise"),
        "warning: skipped z: in no table\n"
        "warning: b has no result in two\n"
        "warning: time_ns: an interval reaches 10%, wider than the noise of 2% of the table fast, "
        "for a in one\n",
    )


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_gives_each_text_of_collecting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    # `two` warns of `y` and then of `z`, so `z` is given before, but not just before
    project_ids(tmp_path, {"one": {"z": USUAL}, "two": {"y": USUAL, "z": USUAL}})
    assert perfhistory(capsys, "noise", "one", "two") == Output(
        0,
        printed("no noise", "no noise"),
        "warning: skipped z: in no table\nwarning: skipped y: in no table\n",
    )


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_of_three_runs_in_the_order_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # 102 against 99 is 4, more than 100 against either: every two runs are compared
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}, "two": {"a": (102, 101, 103)}, "three": {"a": (99, 98, 100)}})
    expected = Output(0, printed("noise = { time_ns = 4 }", "no noise"), "")
    assert perfhistory(capsys, "noise", "one", "two", "three") == expected
    assert perfhistory(capsys, "noise", "three", "two", "one") == expected
    # each order names the run that lacks the key, and no other
    shutil.rmtree(tmp_path / "target/criterion/b/three")
    expected = Output(0, expected.out, "warning: b has no result in three\n")
    assert perfhistory(capsys, "noise", "one", "two", "three") == expected
    assert perfhistory(capsys, "noise", "three", "two", "one") == expected


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_of_a_run_with_no_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # nothing is saved under `three`, whose collecting would be the reader's error: the runs
    # after the one with no result are not collected
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}, "two": NONE_OF_S | {"z": USUAL}})
    expected = Output(1, "", "warning: skipped z: in no table\nerror: no result for the run two\n")
    assert perfhistory(capsys, "noise", "one", "two", "three") == expected
    # `one`'s `y` would be warned of had `one` been collected
    write_criterion_result(tmp_path, "y", "one", *USUAL)
    assert perfhistory(capsys, "noise", "two", "one") == expected


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_of_an_id_with_no_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}})
    assert perfhistory(capsys, "noise", "one", "nine") == Output(
        1,
        "",
        "error: no criterion results for the baseline nine under target/criterion; "
        "run the benchmarks first\n",
    )


# Each `--runs` text that is not one to three ASCII digits making 2 or more.
BAD_RUNS = ["1", "0", "001", "x", "2.5", "+3", "-1", "1000", "0002", "٣", "3\n", " 3", ""]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["one"], "noise takes two runs or more, or none"),
        (["one", "--runs", "3"], "noise takes two runs or more, or none"),
        (["one", "one"], "noise takes each run once"),
        (["one", "two", "one"], "noise takes each run once"),
        # the id given twice is neither the first nor the last
        (["one", "two", "two", "three"], "noise takes each run once"),
        (["one", "one", "--runs", "3"], "noise takes each run once"),
        (["one", "two", "--runs", "3"], "--runs takes no ID"),
        (["--runs", "3", "one", "two"], "--runs takes no ID"),
        (["one", "two", "--runs", "3", "--allow-sleep"], "--runs takes no ID"),
        (["one", "two", "--allow-sleep"], "--allow-sleep takes no ID"),
        (["one", "two", "--runs", "x"], "--runs takes no ID"),
        *((["--runs", n], "--runs must be a whole number from 2 to 999") for n in BAD_RUNS),
        # `argparse`'s own error, which passes at the stub: kept so that a parser that takes the
        # `ID`s apart from each other is found
        (["one", "--runs", "3", "two"], "unrecognized arguments: two"),
    ],
)
@pytest.mark.usefixtures("no_helper_asked")
def test_noise_usage_errors(
    args: list[str],
    message: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # no result of any run and no `run` command: collecting or running would be another error
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {})
    before = files(tmp_path)
    usage_error(perfhistory(capsys, "noise", *args), message)
    assert files(tmp_path) == before


@pytest.mark.parametrize("runs", ["100", "999"])
@pytest.mark.usefixtures("no_helper_asked")
def test_noise_runs_takes_three_digits(
    runs: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the project of `test_noise_usage_errors`: the error of no `run` command shows that the usage
    # check took the number, and no run is made
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {})
    assert perfhistory(capsys, "noise", "--runs", runs) == Output(
        1, "", "error: perfhistory.toml has no run command\n"
    )


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_takes_any_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `new` and `base` are criterion's own runs, which no entry may be named
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"base": {}, "new": TWO})
    assert perfhistory(capsys, "noise", "base", "new") == Output(0, TWO_RUNS_OUT, "")


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_finds_the_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    project_ids(root, {"one": {}, "two": TWO})
    (root / "docs").mkdir()
    monkeypatch.chdir(root / "docs")
    assert perfhistory(capsys, "noise", "one", "two") == Output(0, TWO_RUNS_OUT, "")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert perfhistory(capsys, "--root", "../root", "noise", "one", "two") == Output(
        0, TWO_RUNS_OUT, ""
    )
    assert list(elsewhere.iterdir()) == []


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_gives_a_text_of_one_run_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # two sources of one run give one text, which `report` gives twice
    monkeypatch.chdir(tmp_path)
    sources = (
        '\n[[source]]\nreader = "records"\npath = "target/x-{id}.tsv"\n'
        '\n[[source]]\nreader = "records"\npath = "target/y-{id}.tsv"\n'
    )
    project_ids(tmp_path, {"one": {}, "two": {}}, S_SETTINGS + sources)
    for name in ("x-one", "x-two", "y-one", "y-two"):
        (tmp_path / f"target/{name}.tsv").write_bytes(b"z\ttime_ns\t5\n")
    assert perfhistory(capsys, "noise", "one", "two") == Output(
        0, printed("no noise", "no noise"), "warning: skipped z: in no table\n"
    )
    assert perfhistory(capsys, "report", "--baseline", "one").err == (
        "warning: skipped z: in no table\nwarning: skipped z: in no table\n"
    )


# `counts.py` of the last case of `test_noise_with_ids_reads_no_source_of_the_latest_run`: the
# count of `a` for the run its one argument names.
COUNTS_PY = """
import sys
count = "1000" if sys.argv[1] == "one" else "1010"
sys.stdout.write(f"a\\tinstructions\\t{count}\\n")
"""

FAILING_SOURCE_TEXT = 'python3 -c "raise SystemExit(3)"'


@pytest.mark.parametrize(
    ("settings", "counts_py", "expected", "report_err"),
    [
        (
            S_SETTINGS + GUNGRAUN_SOURCE,
            False,
            Output(
                0, printed("noise = { time_ns = 2 }", "no noise"), latest_alone("target/gungraun")
            ),
            "warning: no gungraun summary under target/gungraun; run with --save-summary=json\n",
        ),
        (
            # the path as the settings give it, `./` and all
            S_SETTINGS + GUNGRAUN_SOURCE + COUNTS_SOURCE.replace('"target/', '"./target/'),
            False,
            Output(
                0,
                printed("noise = { time_ns = 2 }", "no noise"),
                latest_alone("target/gungraun") + latest_alone("./target/counts.tsv"),
            ),
            None,
        ),
        (
            changed(
                S_SETTINGS,
                ('reader = "criterion"\npath = "target/criterion"', COUNTS_LINES),
            ),
            False,
            Output(1, "", latest_alone("target/counts.tsv") + "error: no result for the run one\n"),
            None,
        ),
        (
            S_SETTINGS
            + '\n[[source]]\nreader = "records"\ncommand = "python3 -c \\"raise SystemExit(3)\\""\n',
            False,
            Output(
                0,
                printed("noise = { time_ns = 2 }", "no noise"),
                latest_alone(f"the output of {FAILING_SOURCE_TEXT}"),
            ),
            f"error: the command {FAILING_SOURCE_TEXT} failed: status 3\n",
        ),
        (
            S_SETTINGS + '\n[[source]]\nreader = "records"\ncommand = "python3 counts.py {id}"\n',
            True,
            Output(0, printed("noise = { time_ns = 2, instructions = 1 }", "no noise"), ""),
            None,
        ),
    ],
    ids=["gungraun", "records-path", "no-source-read", "records-command", "command-with-id"],
)
@pytest.mark.usefixtures("no_helper_asked")
def test_noise_with_ids_reads_no_source_of_the_latest_run(
    settings: str,
    counts_py: bool,
    expected: Output,
    report_err: str | None,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `target/counts.tsv` gives `a` the count 1000, which, were it read, would give each run the
    # same; a command with no `{id}` is not run, and one with `{id}` is run for each run
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {"one": {}, "two": {"a": (102, 101, 103)}}, settings)
    (tmp_path / "target/counts.tsv").write_bytes(b"a\tinstructions\t1000\n")
    if counts_py:
        (tmp_path / "counts.py").write_text(COUNTS_PY, encoding="utf-8")
    assert perfhistory(capfd, "noise", "one", "two") == expected
    # `report` reads such a source, for the contrast
    if report_err is not None:
        assert perfhistory(capfd, "report", "--baseline", "one").err == report_err


# What the form with no `ID` prints of `MADE_RUNS`, first in `test_noise_makes_three_runs`.
MADE_RUNS_OUT = printed("noise = { time_ns = 4 }", "no noise")

# The runs of `test_noise_makes_three_runs`: `noise_2` and `noise_3` differ by 4%.
MADE_RUNS = r_runs({"noise_2": {"a": [102, 101, 103]}, "noise_3": {"a": [99, 98, 100]}})


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_makes_three_runs(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `capfd` sees what the `run` commands write, which is nothing
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, MADE_RUNS)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(0, MADE_RUNS_OUT, "")
    assert [saved(tmp_path, "a", run_id) for run_id in (*NOISE_IDS, "noise_4")] == [
        True,
        True,
        True,
        False,
    ]


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_runs_option(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # each case a root of its own
    two_runs = tmp_path / "two"
    project_r(two_runs, MADE_RUNS)
    monkeypatch.chdir(two_runs)
    assert perfhistory(capfd, "noise", "--runs", "2", "--allow-sleep") == Output(
        0, printed("noise = { time_ns = 2 }", "no noise"), ""
    )
    assert not saved(two_runs, "a", "noise_3")
    # 99 against 110 is 12
    four_runs = tmp_path / "four"
    project_r(four_runs, MADE_RUNS | r_runs({"noise_4": {"a": [110, 109, 111]}}, ("noise_4",)))
    monkeypatch.chdir(four_runs)
    assert perfhistory(capfd, "noise", "--runs", "4", "--allow-sleep") == Output(
        0, printed("noise = { time_ns = 12 }", "no noise"), ""
    )
    # a leading 0 is taken
    leading_zeros = tmp_path / "leading-zeros"
    project_r(leading_zeros, MADE_RUNS)
    monkeypatch.chdir(leading_zeros)
    assert perfhistory(capfd, "noise", "--runs", "002", "--allow-sleep") == Output(
        0, printed("noise = { time_ns = 2 }", "no noise"), ""
    )
    assert not saved(leading_zeros, "a", "noise_3")


# A run command that refuses its id, with status 2, where it holds any character but letters,
# digits and `_`, as gungraun refuses such a baseline's name; and its `baseline.py`.
BASELINE_RUN = 'command = "python3 baseline.py {id}"'
BASELINE = """
import re, sys
sys.exit(0 if re.fullmatch(r"[A-Za-z0-9_]+", sys.argv[1]) else 2)
"""


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_ids_are_a_baseline_gungraun_takes(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a run command which refuses, as gungraun does, a baseline's name with any character but
    # letters, digits and `_` takes every id of the runs, of one digit and of two; each case a
    # root of its own, and the runs of `noise_4` and after at `USUAL`, so the noise is still 4%
    later_ids = tuple(f"noise_{n}" for n in range(4, 13))
    cases = [
        ("three", MADE_RUNS, ()),
        ("twelve", MADE_RUNS | r_runs({}, later_ids), ("--runs", "12")),
    ]
    for name, runs, options in cases:
        root = tmp_path / name
        project_r(root, runs, run=BASELINE_RUN + "\n\n[[run]]\n" + BENCH_RUN)
        (root / "baseline.py").write_text(BASELINE, encoding="utf-8")
        monkeypatch.chdir(root)
        assert perfhistory(capfd, "noise", *options, "--allow-sleep") == Output(
            0, MADE_RUNS_OUT, ""
        ), name


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_collects_each_run_before_the_next(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `target/counts.tsv` holds the latest run's count alone: read after all three runs, it would
    # give each the same
    monkeypatch.chdir(tmp_path)
    runs = r_runs(
        {"noise_1": {"counts": 1000}, "noise_2": {"counts": 1010}, "noise_3": {"counts": 1000}}
    )
    project_r(tmp_path, runs, COUNTS_SOURCE)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        0, printed("noise = { instructions = 1 }", "no noise"), ""
    )
    # with `ID`s, the source is not read
    assert perfhistory(capfd, "noise", "noise_1", "noise_2") == Output(
        0, printed("no noise", "no noise"), latest_alone("target/counts.tsv")
    )
    # an id that gungraun would refuse is the user's to give: the command refuses none
    write_runs(tmp_path, {"v0.1-a": {}, "v0.1-b": {}})
    assert perfhistory(capfd, "noise", "v0.1-a", "v0.1-b") == Output(
        0, printed("no noise", "no noise"), latest_alone("target/counts.tsv")
    )


@pytest.mark.parametrize(
    ("runs", "run", "clocks", "paused_id", "saved_ids", "stale_ids"),
    [
        # `noise_1` has no result, which a run collected before the check would end in
        (
            MADE_RUNS | r_runs({"noise_1": NONE_OF_S}, ("noise_1",)),
            BENCH_RUN,
            PAUSED_CLOCKS[:2],
            "noise_1",
            (),
            (),
        ),
        # `b` saved under `noise_3` before the command stays: its run is never made
        (
            MADE_RUNS,
            BENCH_RUN,
            PAUSED_CLOCKS[2:] + PAUSED_CLOCKS[:2],
            "noise_2",
            ("noise_1", "noise_2"),
            ("noise_3",),
        ),
        # the run's first command paused and its second not: the run is paused all the same
        (
            MADE_RUNS,
            BENCH_RUN + '\n\n[[run]]\ncommand = "python3 -c pass"',
            PAUSED_CLOCKS,
            "noise_1",
            ("noise_1",),
            (),
        ),
    ],
    ids=["first", "second", "first-command"],
)
@pytest.mark.usefixtures("no_helper_asked")
def test_noise_ends_at_a_paused_run(
    runs: dict[str, dict[str, Any]],
    run: str,
    clocks: tuple[Clocks, ...],
    paused_id: str,
    saved_ids: tuple[str, ...],
    stale_ids: tuple[str, ...],
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the clocks of each run's commands up to the paused run: a read after it fails the test
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, runs, run=run)
    for run_id in stale_ids:
        write_criterion_result(tmp_path, "b", run_id, *USUAL)
    stale = [tmp_path / "target/criterion/b" / run_id / "benchmark.json" for run_id in stale_ids]
    stale_bytes = [path.read_bytes() for path in stale]
    left = script_clocks(monkeypatch, *clocks)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        1,
        "",
        paused("python3 bench.py {id}")
        + f"error: the run {paused_id} was paused; run perfhistory noise again\n",
    )
    assert left == []
    assert [saved(tmp_path, "a", run_id) for run_id in NOISE_IDS] == [
        run_id in saved_ids for run_id in NOISE_IDS
    ]
    assert [path.read_bytes() for path in stale] == stale_bytes


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_ends_at_a_failing_run_command(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # no criterion result is saved: a run collected would be the reader's error
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, MADE_RUNS, run=FAILING_RUN)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(1, "", FAILING_ERROR)


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_with_no_run_command(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # without `--allow-sleep`, and no helper is looked for; what was saved under `noise_1` is not
    # removed, the error coming before anything else
    monkeypatch.chdir(tmp_path)
    project_ids(tmp_path, {})
    write_criterion_result(tmp_path, "a", "noise_1", *USUAL)
    before = files(tmp_path)
    assert perfhistory(capfd, "noise") == Output(
        1, "", "error: perfhistory.toml has no run command\n"
    )
    assert files(tmp_path) == before


def test_noise_looks_for_one_helper(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    use_helper(monkeypatch, None)
    project_r(tmp_path, MADE_RUNS)
    assert perfhistory(capfd, "noise") == Output(0, MADE_RUNS_OUT, NO_HELPER)


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_of_a_run_made_with_no_result(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    z = {"z": [100, 99, 101]}
    runs = r_runs({"noise_1": z, "noise_2": dict.fromkeys(S_KEYS) | z})
    project_r(tmp_path, runs)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        1, "", "warning: skipped z: in no table\nerror: no result for the run noise_2\n"
    )
    assert not saved(tmp_path, "a", "noise_3")


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_makes_runs_without_the_noise_stated(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # as `test_noise_does_not_read_the_noise_stated`, in the form that makes the runs; `d` is
    # left out of `noise_2` and `c` of `noise_3`, so that the warnings name the runs made, in the
    # order made
    monkeypatch.chdir(tmp_path)
    wider = {key: list(triple or ()) for key, triple in WIDER_THAN_STATED.items()}
    changes: dict[str, dict[str, Any]] = {run_id: dict(wider) for run_id in NOISE_IDS}
    changes["noise_2"]["a"] = [110, 105, 115]
    changes["noise_2"]["d"] = None
    changes["noise_3"]["c"] = None
    project_r(tmp_path, r_runs(changes, usual=WIDE))
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        0,
        printed("noise = { time_ns = 10 }", "no noise"),
        "warning: d has no result in noise_2\nwarning: c has no result in noise_3\n",
    )
    assert perfhistory(capfd, "report", "--baseline", "noise_1").err == STATED_WARNINGS


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_of_a_table_not_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `c` and `d` are in no run, and are not warned of: their table was not measured
    monkeypatch.chdir(tmp_path)
    none_of_slow: dict[str, Triple | None] = {"c": None, "d": None}
    project_ids(tmp_path, {"one": none_of_slow, "two": none_of_slow | {"a": (102, 101, 103)}})
    assert perfhistory(capsys, "noise", "one", "two") == Output(
        0,
        "[[table]] fast\nnoise = { time_ns = 2 }\n\n[[table]] slow\nnot measured\n\n",
        "",
    )


# `bench.py` of `test_noise_removes_what_criterion_saved_under_a_runs_id`: `R`'s, with `a` moved
# from `target/criterion` to `target/other`, a second criterion source; it ends with an error
# where `target/other` already has `a` under the id.
BENCH_TWO_SOURCES = (
    BENCH
    + """
moved = pathlib.Path("target/criterion/a", run_id)
if moved.is_dir():
    other = pathlib.Path("target/other/a", run_id)
    other.mkdir(parents=True)
    for file in moved.iterdir():
        file.rename(other / file.name)
    moved.rmdir()
"""
)

# The criterion source of `S`, and the source `target/other` before it.
CRITERION_SOURCE = '[[source]]\nreader = "criterion"\npath = "target/criterion"'
TWO_CRITERION_SOURCES = (
    '[[source]]\nreader = "criterion"\npath = "target/other"\n\n' + CRITERION_SOURCE
)


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_removes_what_criterion_saved_under_a_runs_id(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, r_runs({}))
    change_settings(tmp_path, CRITERION_SOURCE, TWO_CRITERION_SOURCES)
    (tmp_path / "bench.py").write_text(BENCH_TWO_SOURCES, encoding="utf-8")
    # another id, and one that starts with the run's
    write_criterion_result(tmp_path, "b", "base", *USUAL)
    write_criterion_result(tmp_path, "b", "noise_10", *USUAL)
    # a directory of the id inside another, which the removal of the first takes with it
    write_criterion_result(tmp_path, "f", "noise_1", *USUAL)
    write_criterion_result(tmp_path, "f/noise_1", "noise_1", *USUAL)
    # what the second source saved under the id: `e`, which, left, is warned of
    write_criterion_result(tmp_path, "e", "noise_1", *USUAL)
    (tmp_path / "target/other/e").mkdir(parents=True)
    (tmp_path / "target/criterion/e/noise_1").rename(tmp_path / "target/other/e/noise_1")
    # a `benchmark.json` below a directory of the id, which is not its parent
    write_criterion_result(tmp_path, "g/noise_1", "new", *USUAL)
    # a directory of the id with no `benchmark.json`, and one outside the sources' paths
    notes = tmp_path / "target/criterion/keep/noise_1/notes.txt"
    notes.parent.mkdir(parents=True)
    notes.write_text("keep", encoding="utf-8")
    outside = tmp_path / "target/noise_1/benchmark.json"
    outside.parent.mkdir(parents=True)
    outside.write_text("{}", encoding="utf-8")
    kept = [
        tmp_path / "target/criterion/b/base/benchmark.json",
        tmp_path / "target/criterion/b/noise_10/benchmark.json",
        tmp_path / "target/criterion/g/noise_1/new/benchmark.json",
        notes,
        outside,
    ]
    kept_bytes = [path.read_bytes() for path in kept]
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        0, printed("no noise", "no noise"), ""
    )
    assert not (tmp_path / "target/criterion/f/noise_1").exists()
    assert not (tmp_path / "target/other/e/noise_1").exists()
    # a second time in the same root, from a directory below it: `bench.py` fails at a result
    # already there, and `b`, which no run makes now, would be read from the first time
    no_b: dict[str, dict[str, Any]] = {run_id: {"b": None} for run_id in NOISE_IDS}
    write_runs_json(tmp_path, r_runs(no_b | {"noise_2": {"a": [102, 101, 103], "b": None}}))
    monkeypatch.chdir(tmp_path / "target")
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        0,
        printed("noise = { time_ns = 2 }", "no noise"),
        "warning: b has no result in any run\n",
    )
    for run_id in NOISE_IDS:
        assert not (tmp_path / "target/criterion/b" / run_id).exists(), run_id
    assert [path.read_bytes() for path in kept] == kept_bytes


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_passes_on_what_the_run_commands_write(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # each run's two commands write `out` and `err`, before the lines that `noise` prints; the
    # warning of collecting `noise_1` is printed when it is given, before `noise_2` is made
    monkeypatch.chdir(tmp_path)
    runs = MADE_RUNS | r_runs({"noise_1": {"z": [100, 99, 101]}}, ("noise_1",))
    project_r(tmp_path, runs, run=BENCH_RUN + "\n\n[[run]]\n" + TERMINAL_RUN)
    assert perfhistory(capfd, "noise", "--runs", "2", "--allow-sleep") == Output(
        0,
        "out\nout\n" + printed("noise = { time_ns = 2 }", "no noise"),
        "err\nwarning: skipped z: in no table\nerr\n",
    )


@pytest.mark.parametrize(
    ("second", "expected", "saved_ids"),
    [
        # `HELD_RUN` exits with 1, and the command with it, unless the helper has started and
        # not ended: one helper holds through every run
        (HELD_RUN, Output(0, MADE_RUNS_OUT, ""), NOISE_IDS),
        # `noise_1`'s `bench.py` runs before its `FAILING_RUN`, and no run is made after it
        (FAILING_RUN, Output(1, "", FAILING_ERROR), ("noise_1",)),
    ],
    ids=["held", "failing"],
)
def test_noise_holds_one_helper_through_every_run(
    second: str,
    expected: Output,
    saved_ids: tuple[str, ...],
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    use_helper(monkeypatch, helper(HOLDS, str(tmp_path)))
    project_r(tmp_path, MADE_RUNS, run=BENCH_RUN + "\n\n[[run]]\n" + second)
    assert perfhistory(capfd, "noise") == expected
    # the helper is ended once the runs are measured, or the command ends in an error
    assert (tmp_path / "ended").exists()
    assert [saved(tmp_path, "a", run_id) for run_id in NOISE_IDS] == [
        run_id in saved_ids for run_id in NOISE_IDS
    ]


@pytest.mark.usefixtures("no_helper_asked")
def test_noise_clears_no_source_of_another_reader(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a gungraun source's directory holds a `benchmark.json` under a directory of the run's id;
    # it holds no summary, which collecting warns of once for the three runs
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, MADE_RUNS, GUNGRAUN_SOURCE)
    kept = tmp_path / "target/gungraun/x/noise_1/benchmark.json"
    kept.parent.mkdir(parents=True)
    kept.write_text("{}", encoding="utf-8")
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(
        0,
        MADE_RUNS_OUT,
        "warning: no gungraun summary under target/gungraun; run with --save-summary=json\n",
    )
    assert kept.read_bytes() == b"{}"


@pytest.mark.parametrize(
    ("sources", "bench", "stderr"),
    [
        # a source of another reader, which is not cleared
        (
            GUNGRAUN_SOURCE + "\n" + CRITERION_SOURCE,
            BENCH,
            "warning: no gungraun summary under target/gungraun; run with --save-summary=json\n",
        ),
        # a criterion source whose path is not yet a directory, which `bench.py` makes in the run
        (TWO_CRITERION_SOURCES, BENCH_TWO_SOURCES, ""),
    ],
    ids=["another-reader", "no-directory"],
)
@pytest.mark.usefixtures("no_helper_asked")
def test_noise_clears_a_criterion_source_after_one_not_cleared(
    sources: str,
    bench: str,
    stderr: str,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # docs/spec.md, "Measuring the noise": each criterion source is cleared, whatever comes
    # before it; `e`, saved under `noise_1` in `target/criterion` and left, is warned of
    monkeypatch.chdir(tmp_path)
    project_r(tmp_path, MADE_RUNS)
    change_settings(tmp_path, CRITERION_SOURCE, sources)
    (tmp_path / "bench.py").write_text(bench, encoding="utf-8")
    write_criterion_result(tmp_path, "e", "noise_1", *USUAL)
    assert perfhistory(capfd, "noise", "--allow-sleep") == Output(0, MADE_RUNS_OUT, stderr)
    assert not (tmp_path / "target/criterion/e/noise_1").exists()


# needed (docs/spec.md, "Whether a run is needed", and "The command")


def needed_project(sample: Path) -> Path:
    """The sample made a repository, with lists in its settings and a file `lib/core/a`.

    `lib/` can't move the benchmarks but for `lib/core/`, and `docs/` can't either.
    """
    change_settings(
        sample,
        'images = "docs/trend"\n',
        'images = "docs/trend"\nunaffected = ["docs/**", "lib/**"]\naffected = ["lib/core/**"]\n',
    )
    (sample / "lib/core").mkdir(parents=True)
    (sample / "lib/core/a").write_text("a\n", encoding="utf-8")
    return git_repository(sample.parent, sample.name)


def change_docs(root: Path) -> None:
    """Changes the page, a file under `docs/`, on disk."""
    with open(root / PAGE, "a", encoding="utf-8") as page:
        page.write("More.\n")


def change_src(root: Path) -> None:
    """Writes `src/a`, a file that neither list names, not tracked."""
    (root / "src").mkdir()
    (root / "src/a").write_text("a\n", encoding="utf-8")


NOT_NEEDED = Output(
    0, "the benchmarks are not needed: of the files changed, 0 of 1 may move them\n", ""
)
NEEDED = Output(
    0, "the benchmarks are needed: of the files changed, 1 of 2 may move them\n  src/a\n", ""
)


def test_needed_not(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = needed_project(sample)
    monkeypatch.chdir(root)
    change_docs(root)
    assert perfhistory(capsys, "needed", "--since", "main") == NOT_NEEDED


def test_needed_of_nothing_changed(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # the `REF` the user gave, which is not `main`, and not the commit it names
    root = needed_project(sample)
    monkeypatch.chdir(root)
    assert perfhistory(capsys, "needed", "--since", "HEAD") == Output(
        0, "the benchmarks are not needed: no file changed since HEAD\n", ""
    )


def test_needed(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = needed_project(sample)
    monkeypatch.chdir(root)
    change_docs(root)
    change_src(root)
    assert perfhistory(capsys, "needed", "--since", "main") == NEEDED


@pytest.mark.parametrize(
    ("change", "since", "stdout"),
    [
        (change_docs, "main", "the benchmarks are needed: a pattern of affected matches no file\n"),
        (
            change_src,
            "main",
            "the benchmarks are needed: of the files changed, 1 of 1 may move them\n  src/a\n",
        ),
        (None, "HEAD", "the benchmarks are not needed: no file changed since HEAD\n"),
    ],
    ids=["docs", "src", "nothing"],
)
def test_needed_warns_of_a_stale_pattern(
    change: Callable[[Path], None] | None,
    since: str,
    stdout: str,
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # docs/spec.md, "Whether a run is needed": the warning comes whatever line is printed then
    root = needed_project(sample)
    monkeypatch.chdir(root)
    # a second stale pattern, in the commit of the rename, so that the settings are not among
    # the files changed: each is warned of, on a line of its own, in the settings' order
    git(root, "mv", "lib/core", "lib/heart")
    change_settings(root, 'affected = ["lib/core/**"]', 'affected = ["lib/core/**", "gone/**"]')
    git(root, "commit", "--quiet", "--all", "--message", "rename")
    if change is not None:
        change(root)
    assert perfhistory(capsys, "needed", "--since", since) == Output(
        0,
        stdout,
        "warning: affected[0] matches no file: lib/core/**\n"
        "warning: affected[1] matches no file: gone/**\n",
    )


def test_needed_writes_nothing_reads_no_history_and_runs_no_command(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a history that `load_history` would refuse, committed, and the sample's `[[run]]` command,
    # which writes `ran-{id}`
    (sample / HISTORY).write_text("not a history", encoding="utf-8")
    root = needed_project(sample)
    monkeypatch.chdir(root)
    change_docs(root)
    change_src(root)
    before = work_files(root)
    assert perfhistory(capsys, "needed", "--since", "main") == NEEDED
    assert work_files(root) == before


def test_needed_usage(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "The command": `--since` is required, and its absence is `argparse`'s own
    # usage error. Passes at the stub, whose parser is the command's: kept so that a default for
    # `--since` is found
    root = needed_project(sample)
    monkeypatch.chdir(root)
    usage_error(perfhistory(capsys, "needed"), "the following arguments are required: --since")


def test_needed_error(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = needed_project(sample)
    monkeypatch.chdir(root)
    change_docs(root)
    assert perfhistory(capsys, "needed", "--since", "nope") == Output(
        1, "", "error: git has no commit nope\n"
    )


def test_needed_from_below_the_root_and_with_root(
    sample: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = needed_project(sample)
    change_docs(root)
    change_src(root)
    monkeypatch.chdir(root / "docs")
    assert perfhistory(capsys, "needed", "--since", "main") == NEEDED
    # from outside the repository, the root given relative and absolute
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    for given in ("../sample", str(root)):
        assert perfhistory(capsys, "--root", given, "needed", "--since", "main") == NEEDED, given


# rename

RENAMED_SMALL = (
    "| `small` | threshold 4 | 300 ns | 295 ns–305 ns | 2,049,880 | 455 KB "
    "| ![trend](trend/query-threshold4-small.time_ns.svg) |\n"
)
TOP10_SMALL = (
    "| `small` | `top(10)` | 1.35 µs | 1.34 µs–1.37 µs |  |  "
    "| ![trend](trend/query-top10-small.time_ns.svg) |\n"
)
RENAMED_LARGE = (
    "| `large` | threshold 4 | 25.1 ms | 24.9 ms–25.3 ms | 123,456,789 | 1 MB "
    "| ![trend](trend/query-threshold4-large.time_ns.svg) |\n"
)
SEARCH_HEAD = (
    "| List | Search | Time | 95% interval | Instructions | Peak | Trend |\n"
    "|---|---|---:|---:|---:|---:|---|\n"
)


def test_rename(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    # no history: no row has the key
    assert perfhistory(capsys, "rename", "query/t4/small", "query/t4/x") == Output(
        1, "", f"error: no key query/t4/small in {HISTORY}\n"
    )
    assert not (second / HISTORY).exists()
    record_first(capsys)
    record_second(capsys)
    change_settings(second, 'key = "query/t4/{}"', 'key = "query/threshold4/{}"')
    before = files(second)
    # errors, each writing nothing
    assert perfhistory(capsys, "rename", "query/t4/x", "query/t4/y") == Output(
        1, "", f"error: no key query/t4/x in {HISTORY}\n"
    )
    usage_error(
        perfhistory(capsys, "rename", "query/t4/small", ""),
        "a key is text with no tab and no line break",
    )
    for new in ("query/t4\tsmall", "query/t4\nsmall", "query/t4\rsmall"):
        usage_error(
            perfhistory(capsys, "rename", "query/t4/small", new),
            "a key is text with no tab and no line break",
        )
    usage_error(
        perfhistory(capsys, "rename", "query/t4/small", "query/t4/small"),
        "OLD and NEW are the same key",
    )
    assert files(second) == before
    # the row of `small` alone, under the new key, which keeps its trend
    assert perfhistory(capsys, "rename", "query/t4/small", "query/threshold4/small") == Output(
        0, f"renamed query/t4/small to query/threshold4/small in 12 rows of {HISTORY}\n", ""
    )
    assert (second / PAGE).read_text(encoding="utf-8") == page_with(
        SEARCH_HEAD + RENAMED_SMALL + TOP10_SMALL
    )
    assert (second / IMAGES / "query-threshold4-small.time_ns.svg").read_text(encoding="utf-8") == (
        '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="20" viewBox="0 0 80 20">'
        '<polyline points="3.0,3.0 77.0,17.0" fill="none" stroke="#888888" stroke-width="1.2"/>'
        '<circle cx="77.0" cy="17.0" r="2.2" fill="#888888"/></svg>\n'
    )
    assert perfhistory(capsys, "rename", "query/t4/large", "query/threshold4/large") == Output(
        0, f"renamed query/t4/large to query/threshold4/large in 10 rows of {HISTORY}\n", ""
    )
    assert (second / PAGE).read_text(encoding="utf-8") == page_with(
        SEARCH_HEAD + RENAMED_SMALL + TOP10_SMALL + RENAMED_LARGE
    )
    keys = {r.key for e in history(second).entries for r in e.results}
    assert "query/t4/small" not in keys and "query/t4/large" not in keys


# run


@pytest.mark.parametrize(
    ("entry_id", "message"),
    [
        ("new", 'the entry id can\'t be "new"'),
        ("base", 'the entry id can\'t be "base"'),
        ("change", 'the entry id can\'t be "change"'),
        ("report", 'the entry id can\'t be "report"'),
        (
            "a/b",
            'the entry id a/b must be letters, digits, ".", "_" and "-", '
            "and start with a letter or a digit",
        ),
    ],
    ids=["new", "base", "change", "report", "slash"],
)
def test_run_usage_errors(
    entry_id: str,
    message: str,
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(sample)
    before = files(sample)
    usage_error(perfhistory(capsys, "run", entry_id), message)
    assert files(sample) == before


def test_run(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `capfd` captures the process's own streams, which the commands write to, as `capsys` does
    # not: so what they print is seen, and `run` prints nothing of its own
    # in the root, from a directory below it
    monkeypatch.chdir(sample / "docs")
    assert perfhistory(capfd, "run", "first") == Output(0, "", "")
    assert (sample / "ran-first").exists()
    assert not (sample / "docs/ran-first").exists()
    (sample / "ran-first").unlink()
    # the second command renames what the first wrote, so it ran after it
    change_settings(sample, FIRST_RUN, FIRST_RUN + "\n\n[[run]]\n" + SECOND_RUN)
    assert perfhistory(capfd, "run", "first") == Output(0, "", "")
    assert not (sample / "ran-first").exists()
    assert (sample / "then-first").exists()
    # the commands' output is the terminal's, not taken and dropped
    change_settings(sample, FIRST_RUN + "\n\n[[run]]\n" + SECOND_RUN, TERMINAL_RUN)
    assert perfhistory(capfd, "run", "first") == Output(0, "out\n", "err\n")


def test_run_stops_at_a_failure(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    settings = (sample / "perfhistory.toml").read_text(encoding="utf-8")
    failing = r'command = "python3 -c \"raise SystemExit(3)\" {id}"'
    change_settings(sample, FIRST_RUN, failing + "\n\n[[run]]\n" + FIRST_RUN)
    assert perfhistory(capsys, "run", "first") == Output(
        1, "", 'error: the command python3 -c "raise SystemExit(3)" {id} failed: status 3\n'
    )
    assert not (sample / "ran-first").exists()
    # a command that can't be started: the OSError's strerror
    (sample / "perfhistory.toml").write_text(settings, encoding="utf-8")
    missing = 'command = "perfhistory-no-such-program {id}"'
    change_settings(sample, FIRST_RUN, missing + "\n\n[[run]]\n" + FIRST_RUN)
    assert perfhistory(capsys, "run", "first") == Output(
        1,
        "",
        "error: the command perfhistory-no-such-program {id} failed: No such file or directory\n",
    )
    assert not (sample / "ran-first").exists()


def test_run_with_no_command(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change_settings(sample, "[[run]]\n" + FIRST_RUN + "\n\n", "")
    assert perfhistory(capsys, "run", "first") == Output(
        1, "", "error: perfhistory.toml has no run command\n"
    )


# run, kept awake (docs/spec.md, "Keeping a run awake"). `capfd` sees the commands' streams, and
# anything of the helper's that was not discarded.


def test_run_holds_the_helper_while_the_commands_run(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, helper(HOLDS, str(sample)))
    change_settings(sample, FIRST_RUN, HELD_RUN + "\n\n[[run]]\n" + HELD_RUN)
    # each command exits with 0 only if the helper had started and not ended when it ran: one
    # helper holds for the whole run, since one ended after the first command leaves `ended`
    assert perfhistory(capfd, "run", "first") == Output(0, "", "")
    assert (sample / "ended").exists()


def test_run_with_no_helper(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, None)
    change_settings(sample, FIRST_RUN, TERMINAL_RUN + "\n\n[[run]]\n" + TERMINAL_RUN)
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS[:2], *PAUSED_CLOCKS[:2])
    # the helper's warning stands before what the commands wrote, and is given once for the whole
    # run; the pauses' stand after it, one for each of the two commands, though their texts are one
    assert perfhistory(capfd, "run", "first") == Output(
        0, "out\nout\n", NO_HELPER + "err\nerr\n" + 2 * paused(TERMINAL_TEXT)
    )
    assert left == []


@pytest.mark.parametrize(
    "args",
    [["run", "--allow-sleep", "first"], ["run", "first", "--allow-sleep"]],
    ids=["before", "after"],
)
def test_run_allow_sleep_asks_nothing(
    args: list[str],
    sample: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # passes at the stubs, which have the option and look for no helper: kept for an
    # implementation that looks for one all the same
    monkeypatch.chdir(sample)
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)
    assert perfhistory(capfd, *args) == Output(0, "", "")
    assert (sample / "ran-first").exists()


def test_run_allow_sleep_runs_in_the_root(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "The command": `--allow-sleep` changes only what is asked of the system, and
    # the commands still run in the root, from a directory below it
    monkeypatch.chdir(sample / "docs")
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)
    assert perfhistory(capfd, "run", "first", "--allow-sleep") == Output(0, "", "")
    assert (sample / "ran-first").exists()
    assert not (sample / "docs/ran-first").exists()


def no_run_command(root: Path) -> None:
    """Takes the sample's one `run` command out of its settings."""
    change_settings(root, "[[run]]\n" + FIRST_RUN + "\n\n", "")


def unknown_key(root: Path) -> None:
    """Puts the unknown key `color` at the top of the sample's settings."""
    settings = root / "perfhistory.toml"
    settings.write_text('color = "red"\n' + settings.read_text(encoding="utf-8"), encoding="utf-8")


def is_error(message: str) -> Callable[[Output], None]:
    """A check that an output is the error `message`, and nothing else."""

    def check(output: Output) -> None:
        """Checks `output` whole."""
        assert output == Output(1, "", f"error: {message}\n")

    return check


@pytest.mark.parametrize(
    ("prepare", "entry_id", "check"),
    [
        (no_run_command, "first", is_error("perfhistory.toml has no run command")),
        (unknown_key, "first", is_error("perfhistory.toml: unknown key color")),
        (
            lambda root: None,
            "new",
            lambda output: usage_error(output, 'the entry id can\'t be "new"'),
        ),
    ],
    ids=["no-run-command", "unknown-key", "usage"],
)
def test_run_asks_nothing_before_the_errors(
    prepare: Callable[[Path], None],
    entry_id: str,
    check: Callable[[Output], None],
    sample: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # passes at the stubs, which look for no helper: kept for an implementation that looks for
    # one before the settings are read or a run command is found
    monkeypatch.chdir(sample)
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)
    prepare(sample)
    check(perfhistory(capfd, "run", entry_id))


def test_run_warns_of_a_paused_command(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change_settings(sample, FIRST_RUN, FIRST_RUN + "\n\n[[run]]\n" + TERMINAL_RUN)
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS)
    # the first command was paused and the second wrote `err`: the warning comes after the last
    # command, not after its own; the second, not paused, has none
    assert perfhistory(capfd, "run", "first") == Output(0, "out\n", "err\n" + paused(FIRST_TEXT))
    assert (sample / "ran-first").exists()
    assert left == []


def test_run_warns_of_two_paused_commands(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change_settings(sample, FIRST_RUN, FIRST_RUN + "\n\n[[run]]\n" + SECOND_RUN)
    # what the root holds at each read: the first command writes `ran-first`, the second renames
    # it `then-first`
    seen: list[tuple[bool, bool]] = []

    def note() -> None:
        """Notes whether each command's file is in the root."""
        seen.append(((sample / "ran-first").exists(), (sample / "then-first").exists()))

    left = script_clocks(
        monkeypatch,
        Clocks(0.0, 0.0),
        Clocks(2890.0, 10.0),
        Clocks(2890.0, 10.0),
        Clocks(2900.0, 15.0),
        at_read=note,
    )
    # in the order of the commands, which is not that of their pauses
    assert perfhistory(capfd, "run", "first") == Output(
        0, "", paused(FIRST_TEXT, "48 min") + paused(SECOND_TEXT, "5 s")
    )
    assert left == []
    # the clocks are read just before each command starts and just after it ends
    assert seen == [(False, False), (True, False), (True, False), (False, True)]


def test_run_warns_of_a_paused_command_that_fails(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change_settings(sample, FIRST_RUN, FAILING_RUN + "\n\n[[run]]\n" + FIRST_RUN)
    # the clocks of the failing command alone: a read for the command not run fails the test
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS[:2])
    # the warning stands before the error
    assert perfhistory(capfd, "run", "first") == Output(
        1, "", paused('python3 -c "raise SystemExit(3)" {id}') + FAILING_ERROR
    )
    assert not (sample / "ran-first").exists()
    assert left == []


def test_run_warns_of_a_paused_command_that_cannot_start(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    change_settings(sample, FIRST_RUN, 'command = "perfhistory-no-such-program {id}"')
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS[:2])
    # the clocks are read for a command that could not start, too
    assert perfhistory(capfd, "run", "first") == Output(
        1,
        "",
        paused("perfhistory-no-such-program {id}")
        + "error: the command perfhistory-no-such-program {id} failed: No such file or directory\n",
    )
    assert left == []


def test_run_allow_sleep_still_warns_of_a_pause(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)
    change_settings(sample, FIRST_RUN, FIRST_RUN + "\n\n[[run]]\n" + TERMINAL_RUN)
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS)
    assert perfhistory(capfd, "run", "first", "--allow-sleep") == Output(
        0, "out\n", "err\n" + paused(FIRST_TEXT)
    )
    assert (sample / "ran-first").exists()
    assert left == []


def test_run_ends_the_helper_when_a_command_fails(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, helper(HOLDS, str(sample)))
    change_settings(sample, FIRST_RUN, FAILING_RUN)
    assert perfhistory(capfd, "run", "first") == Output(1, "", FAILING_ERROR)
    assert (sample / "ended").exists()


def test_run_with_a_helper_that_does_not_hold(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, helper(ENDS))
    change_settings(sample, FIRST_RUN, TERMINAL_RUN)
    # the helper's own `refused` on its standard error is discarded
    assert perfhistory(capfd, "run", "first") == Output(0, "out\n", NOT_HELD + "err\n")


def test_run_warns_of_a_pause_when_interrupted(
    sample: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, helper(HOLDS, str(sample)))
    change_settings(sample, FIRST_RUN, FIRST_RUN + "\n\n[[run]]\n" + TERMINAL_RUN)
    interrupt = KeyboardInterrupt()
    left = list(PAUSED_CLOCKS[:2])
    calls: list[None] = []

    def read_clocks() -> Clocks:
        """The clocks of the paused first command, then the interrupt, at the second's start."""
        calls.append(None)
        if not left:
            raise interrupt
        return left.pop(0)

    monkeypatch.setattr(awake, "read_clocks", read_clocks)
    capfd.readouterr()
    with pytest.raises(KeyboardInterrupt) as raised:
        main(["run", "first"])
    captured = capfd.readouterr()
    # the warning is given whatever ended the run, and the helper is ended too
    assert raised.value is interrupt
    assert (captured.out, captured.err) == ("", paused(FIRST_TEXT))
    assert (sample / "ran-first").exists()
    assert (sample / "ended").exists()
    # the clocks are never read for the second command, which was not started
    assert len(calls) == 3


@pytest.mark.skipif(sys.platform == "win32", reason="a SIGINT by os.kill ends the process")
def test_run_warns_of_a_pause_when_a_command_is_interrupted(
    sample: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    # Python's own handler of SIGINT, which a process started with SIGINT ignored, as a
    # background job or a mutation tool's worker is, lacks; the one found is put back afterwards
    found = signal.signal(signal.SIGINT, signal.default_int_handler)
    request.addfinalizer(lambda: signal.signal(signal.SIGINT, found))
    monkeypatch.chdir(sample)
    use_helper(monkeypatch, helper(HOLDS, str(sample)))
    change_settings(sample, FIRST_RUN, INTERRUPTING_RUN + "\n\n[[run]]\n" + FIRST_RUN)
    left = script_clocks(monkeypatch, *PAUSED_CLOCKS[:2])
    capfd.readouterr()
    # the command interrupts `run` in its wait for the command, as Ctrl-C does
    with pytest.raises(KeyboardInterrupt):
        main(["run", "first"])
    captured = capfd.readouterr()
    # the clocks are read after a command that an interrupt ended, and its pause is warned of
    assert (captured.out, captured.err) == ("", paused(INTERRUPTING_TEXT))
    assert not (sample / "ran-first").exists()
    assert (sample / "ended").exists()
    assert left == []


# A records source's command that writes what the sample's records file holds, in the place of
# its `path`, and the warning of what only the entry `first` has against the run `other`.
RECORDS_COMMAND = (
    r"""command = "python3 -c \"import pathlib, sys; sys.stdout.write("""
    r'''pathlib.Path('target/memory.tsv').read_text(encoding='utf-8'))\""'''
)
ONLY_IN_FIRST = ["warning: query/top10/small is only in first"]


def report_first(capsys: pytest.CaptureFixture[str]) -> None:
    """Checks `report --baseline first` whole."""
    assert perfhistory(capsys, "report", "--baseline", "first") == Output(
        0, report(SEARCH_TABLE_NO_TRENDS), FIRST_WARNINGS
    )


def record_first_whole(capsys: pytest.CaptureFixture[str]) -> None:
    """Checks `record first` whole, and the history it writes."""
    assert record_first(capsys).err == FIRST_WARNINGS
    assert Path(HISTORY).read_bytes() == (EXPECTED / "history.csv").read_bytes()


def compare_other(capsys: pytest.CaptureFixture[str]) -> None:
    """Records `first`, and checks `compare --baseline other`."""
    record_first(capsys)
    output = perfhistory(capsys, "compare", "--baseline", "other")
    assert (output.status, output.out) == (
        0,
        "| Key | Metric | first | other | Change |\n"
        "|---|---|---:|---:|---:|\n"
        "| `query/t4/small` | time_ns | 336 ns | 300 ns | -10.7% |\n",
    )
    assert own_warnings(output.err) == ONLY_IN_FIRST


@pytest.mark.parametrize(
    "check",
    [report_first, record_first_whole, compare_other],
    ids=["report", "record", "compare"],
)
def test_no_other_command_keeps_awake(
    check: Callable[[pytest.CaptureFixture[str]], None],
    sample: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # passes at the stubs, which ask nothing and read no clock: kept for an implementation that
    # does either around every command it runs, a records source's command included
    monkeypatch.chdir(sample)
    change_settings(sample, 'path = "target/memory.tsv"', RECORDS_COMMAND)
    monkeypatch.setattr(awake, "machine_helper", asks_nothing)
    script_clocks(monkeypatch)
    check(capfd)


def test_run_help_names_allow_sleep(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # passes at the stubs, which have the option: kept for an implementation that loses it
    monkeypatch.chdir(tmp_path)
    output = perfhistory(capsys, "run", "--help")
    assert output.status == 0
    assert "--allow-sleep" in output.out


# errors


@pytest.mark.parametrize("args", COMMANDS_WITH_A_ROOT, ids=COMMAND_IDS)
def test_an_error_is_printed_once(
    args: list[str],
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(sample)
    settings = sample / "perfhistory.toml"
    settings.write_text('color = "red"\n' + settings.read_text(encoding="utf-8"), encoding="utf-8")
    before = files(sample)
    assert perfhistory(capsys, *args) == Output(
        1, "", "error: perfhistory.toml: unknown key color\n"
    )
    assert files(sample) == before


# charts (docs/spec.md, "The image", and "The command")

IMAGE = f"{IMAGES}/times.svg"
LOG_ERROR = "the chart times is log, and time_ns of query/t4/small is 0 at first"
NO_POINT = "warning: the chart times has no point\n"


def add_chart(root: Path, *lines: str, id: str = "times", metric: str = "time_ns") -> None:
    """Appends a chart of the table `search` to the settings, each line after it, and its region
    to the page; `CHART` itself with the defaults, as the sample with a chart has it."""
    text = CHART.replace('id = "times"', f'id = "{id}"').replace("time_ns", metric)
    settings = root / "perfhistory.toml"
    settings.write_text(
        settings.read_text(encoding="utf-8") + text + "".join(f"{line}\n" for line in lines),
        encoding="utf-8",
    )
    page = root / PAGE
    region = f"<!-- perfhistory:begin {id} -->\n\n<!-- perfhistory:end {id} -->\n"
    page.write_text(page.read_text(encoding="utf-8") + region, encoding="utf-8")


def append_settings(root: Path, line: str) -> None:
    """Appends a line to the settings: to the last chart, when they end with one."""
    settings = root / "perfhistory.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + f"{line}\n", encoding="utf-8")


def chart_image(root: Path, id: str = "times") -> bytes:
    """The image of the chart `id` that the history gives: `draw` of its model, then its hash."""
    settings = load_settings(root)
    [chart] = [c for c in settings.charts if c.id == id]
    model = chart_model(settings, history(root), chart)
    assert model is not None
    return f"{draw.draw(model)}<!-- perfhistory:{chart_hash(model)} -->\n".encode()


def chart_filled(id: str = "times") -> str:
    """The region of the chart `id`, filled with its link."""
    return (
        f"<!-- perfhistory:begin {id} -->\n\n![{id}](trend/{id}.svg)\n\n"
        f"<!-- perfhistory:end {id} -->\n"
    )


def zero_small(root: Path, baseline: str) -> None:
    """Makes the mean of `query/t4/small` in criterion's baseline 0, so its `time_ns` is 0."""
    estimates = root / f"target/criterion/query/t4/small/{baseline}/estimates.json"
    edit_json(estimates, lambda data: data["mean"].update(point_estimate=0.0))


def record_args(entry_id: str, text: str, date: str, machine: str = "box") -> list[str]:
    """The arguments of `record`, with a date and a machine."""
    return ["record", entry_id, text, "--date", date, "--machine", machine]


FIRST_ARGS = record_args("first", "The first entry", "2026-11-27 10:00")
SECOND_ARGS = record_args("second", "Faster", "2026-11-28 10:00")
# On another machine, so that the warning of the machine would be due after the checks.
SECOND_OTHER_ARGS = record_args("second", "Faster", "2026-11-28 10:00", "other")


def test_record_draws_the_chart(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    assert record_first(capsys).err == FIRST_WARNINGS
    assert (sample / PAGE).read_text(encoding="utf-8") == AFTER + chart_filled()
    # of a model that holds the new entry
    settings = load_settings(sample)
    model = chart_model(settings, history(sample), settings.charts[0])
    assert model is not None
    assert model.xs == ("first",)
    assert (sample / IMAGE).read_bytes() == chart_image(sample)
    # recording the id again draws its entry once
    output = record_first(capsys)
    assert own_warnings(output.err) == ["warning: replacing the entry first"]
    model = chart_model(settings, history(sample), settings.charts[0])
    assert model is not None
    assert model.xs == ("first",)
    assert (sample / IMAGE).read_bytes() == chart_image(sample)


def test_record_checks_the_history_as_it_will_be(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # the entry it replaces is not in it: its 0 is no error of a log chart
    monkeypatch.chdir(sample)
    add_chart(sample)
    zero_small(sample, "first")
    record_first(capsys)
    append_settings(sample, 'y_scale = "log"')
    shutil.copyfile(
        SAMPLE_ROOT / "target/criterion/query/t4/small/first/estimates.json",
        sample / "target/criterion/query/t4/small/first/estimates.json",
    )
    record_first(capsys)
    assert (sample / IMAGE).read_bytes() == chart_image(sample)


def without_region(root: Path, id: str) -> None:
    """Takes the region `id` out of the page, with the line break after its end line."""
    page = root / PAGE
    text = page.read_text(encoding="utf-8")
    begin = text.index(f"<!-- perfhistory:begin {id} -->")
    end = f"<!-- perfhistory:end {id} -->\n"
    page.write_text(text[:begin] + text[text.index(end) + len(end) :], encoding="utf-8")


def test_record_checks_the_charts(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    add_chart(second, 'y_scale = "log"')
    record_first(capsys)
    # a model's error: the history, the page, the images and the artifacts are as they were,
    # and no warning is printed, though the machine's would be due after the checks
    zero_small(second, "second")
    (second / "target/bounds.tsv").write_text("changed\n", encoding="utf-8")
    before = files(second)
    output = perfhistory(capsys, *SECOND_OTHER_ARGS)
    assert output.status == 1
    assert output.out == ""
    message = "the chart times is log, and time_ns of query/t4/small is 0 at second"
    assert own_warnings(output.err) == [f"error: {message}"]
    assert files(second) == before
    # the page is checked before the charts
    without_region(second, "search")
    before = files(second)
    output = perfhistory(capsys, *SECOND_OTHER_ARGS)
    assert output.status == 1
    assert output.out == ""
    assert own_warnings(output.err) == [f"error: {PAGE}: no region for search"]
    assert files(second) == before


def test_record_needs_matplotlib(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(second)
    add_chart(second)
    record_first(capsys)
    (second / "target/bounds.tsv").write_text("changed\n", encoding="utf-8")
    before = files(second)
    without_matplotlib(monkeypatch)
    # no warning is printed, though the machine's would be due after the checks
    output = perfhistory(capsys, *SECOND_OTHER_ARGS)
    assert output.status == 1
    assert output.out == ""
    assert own_warnings(output.err) == [f"error: {NEEDS_MATPLOTLIB}"]
    assert files(second) == before


def test_record_reports_a_run_with_no_result_before_the_charts(
    second: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # docs/spec.md, "The command": a run with no result is reported once the page is checked,
    # before the charts are and before any warning; recording `first` again would leave its
    # chart stale, which needs matplotlib, and the machine's warning would be due
    monkeypatch.chdir(second)
    add_chart(second)
    record_first(capsys)
    record_second(capsys)
    settings = second / "perfhistory.toml"
    text = settings.read_text(encoding="utf-8")
    sources = text[text.index("[[source]]") : text.index("[[table]]")]
    change_settings(second, sources, '[[source]]\nreader = "records"\npath = "target/none.tsv"\n\n')
    (second / "target/none.tsv").write_text("", encoding="utf-8")
    before = files(second)
    without_matplotlib(monkeypatch)
    output = perfhistory(capsys, *record_args("first", "Again", "2026-11-29 10:00", "other"))
    assert output == Output(1, "", "error: no result to record for first\n")
    assert files(second) == before


def outside(key: str, value: str) -> str:
    """The warning of a point of `time_ns` at `first` outside the band of the chart `banded`."""
    return f"warning: time_ns of {key} is {value} at first, outside the band of the chart banded"


def test_record_warns_of_the_charts(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a chart with no point, before one with a band, in the settings' order: the warnings of the
    # bands come first all the same
    monkeypatch.chdir(sample)
    add_chart(sample, metric="cpu_ns")
    add_chart(sample, "band = [1, 2]", id="banded")
    assert own_warnings(record_first(capsys).err) == [
        outside("query/t4/small", "336"),
        outside("query/top10/small", "1350"),
        outside("query/t4/large", "25100000"),
        NO_POINT.removesuffix("\n"),
    ]
    # after the other three, of the history as it was
    shutil.rmtree(sample / "target/criterion/query/top10/small/first")
    output = record_first(capsys, machine="other")
    assert own_warnings(output.err) == [
        "warning: replacing the entry first",
        "warning: the latest entry was measured on box and this one on other",
        "warning: time_ns of query/top10/small was in the latest entry and has no result now",
        "warning: elements of query/top10/small was in the latest entry and has no result now",
        outside("query/t4/small", "336"),
        outside("query/t4/large", "25100000"),
        NO_POINT.removesuffix("\n"),
    ]


def test_record_warns_of_the_values_as_recorded(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # 336.0000001 is outside the band, but the history holds it as 336, which is inside it
    monkeypatch.chdir(sample)
    add_chart(sample, 'band = { "query/t4/small" = [1, 336] }')
    estimates = sample / "target/criterion/query/t4/small/first/estimates.json"
    edit_json(estimates, lambda data: data["mean"].update(point_estimate=5376.0000016))
    assert record_first(capsys).err == FIRST_WARNINGS
    [result] = [r for r in history(sample).entries[0].results if r.key == "query/t4/small"]
    assert result.metrics["time_ns"].value == 336


def project_budget(root: Path, value: int) -> None:
    """Writes a project of one key, `k`, whose run gives it the time `value`.

    Its chart `budget` has `band = [100, 500]` and `warn = "above"`, and its chart `idle`, after
    it, is of a metric that no run gives, so it has no point.
    """
    (root / "perfhistory.toml").write_text(
        'page = "docs/benchmarks.md"\n'
        "\n"
        "[[source]]\n"
        'reader = "records"\n'
        'path = "target/records.tsv"\n'
        "min_samples = 1\n"
        "\n"
        "[[table]]\n"
        'id = "ops"\n'
        'labels = ["Op"]\n'
        'columns = [{ head = "Time", metric = "time_ns" }]\n'
        'rows = [{ key = "k", label = ["k"] }]\n'
        "\n"
        "[[chart]]\n"
        'id = "budget"\n'
        'table = "ops"\n'
        'metric = "time_ns"\n'
        "band = [100, 500]\n"
        'warn = "above"\n'
        "\n"
        "[[chart]]\n"
        'id = "idle"\n'
        'table = "ops"\n'
        'metric = "cpu_ns"\n',
        encoding="utf-8",
    )
    (root / "docs").mkdir()
    (root / PAGE).write_text(
        "".join(
            f"<!-- perfhistory:begin {id} -->\n\n<!-- perfhistory:end {id} -->\n"
            for id in ("ops", "budget", "idle")
        ),
        encoding="utf-8",
    )
    (root / "target").mkdir()
    (root / "target/records.tsv").write_text(f"k\ttime_ns\t{value}\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("value", "err"),
    [
        # under the band, which a chart that warns above it does not warn of
        pytest.param(50, NO_POINT.replace("times", "idle"), id="under"),
        # over it, warned of before the chart with no point
        pytest.param(
            900,
            "warning: time_ns of k is 900 at first, above the band of the chart budget\n"
            + NO_POINT.replace("times", "idle"),
            id="over",
        ),
    ],
)
def test_record_warns_by_the_side_of_a_band(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    value: int,
    err: str,
) -> None:
    # docs/spec.md, "The command", "A point outside its band", with a chart's `warn`
    monkeypatch.chdir(tmp_path)
    project_budget(tmp_path, value)
    output = record(capsys, "first", "The first entry", "2026-11-27 10:00")
    assert output == Output(0, f"recorded first in {HISTORY}\n", err)
    assert [e.id for e in history(tmp_path).entries] == ["first"]


def test_page_writes_the_charts(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # two charts, whose images sort before and after the trend images
    monkeypatch.chdir(sample)
    add_chart(sample)
    add_chart(sample, id="plot")
    record_first(capsys)
    for name in ("times.svg", "plot.svg", "query-t4-large.time_ns.svg"):
        (sample / IMAGES / name).unlink()
    (sample / IMAGES / "query-top10-small.time_ns.svg").write_text("<svg/>\n", encoding="utf-8")
    assert perfhistory(capsys, "page") == Output(
        0,
        f"{PAGE} is up to date\n"
        f"wrote {IMAGES}/plot.svg\n"
        f"wrote {IMAGES}/query-t4-large.time_ns.svg\n"
        f"wrote {IMAGES}/query-top10-small.time_ns.svg\n"
        f"wrote {IMAGES}/times.svg\n",
        "",
    )
    assert (sample / IMAGE).read_bytes() == chart_image(sample)
    assert (sample / IMAGES / "plot.svg").read_bytes() == chart_image(sample, "plot")
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")
    # without matplotlib, with no chart stale: matplotlib is needed only to draw a stale chart
    without_matplotlib(monkeypatch)
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")


def test_page_needs_matplotlib(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    record_first(capsys)
    # the page, a trend image and the chart image all stale: nothing is written
    change(sample / PAGE, "| 336 ns |", "| 1 ns |")
    (sample / IMAGES / "query-t4-large.time_ns.svg").unlink()
    (sample / IMAGE).unlink()
    before = files(sample)
    without_matplotlib(monkeypatch)
    assert perfhistory(capsys, "page") == Output(1, "", f"error: {NEEDS_MATPLOTLIB}\n")
    assert files(sample) == before


def test_page_reports_the_page_before_a_chart(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    zero_small(sample, "first")
    record_first(capsys)
    append_settings(sample, 'y_scale = "log"')
    page = (sample / PAGE).read_bytes()
    without_region(sample, "search")
    before = files(sample)
    assert perfhistory(capsys, "page") == Output(1, "", f"error: {PAGE}: no region for search\n")
    assert files(sample) == before
    (sample / PAGE).write_bytes(page)
    before = files(sample)
    assert perfhistory(capsys, "page") == Output(1, "", f"error: {LOG_ERROR}\n")
    assert files(sample) == before


def test_page_warns_of_a_chart_with_no_point(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    record_first(capsys)
    # a point outside its band is not warned of
    append_settings(sample, "band = [1, 2]")
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\nwrote {IMAGE}\n", "")
    # its region is emptied, and its image left as it is
    image = (sample / IMAGE).read_bytes()
    change_settings(sample, 'metric = "time_ns"\nband', 'metric = "cpu_ns"\nband')
    assert perfhistory(capsys, "page") == Output(0, f"wrote {PAGE}\n", NO_POINT)
    assert (sample / PAGE).read_text(encoding="utf-8") == AFTER + (
        "<!-- perfhistory:begin times -->\n\n<!-- perfhistory:end times -->\n"
    )
    assert (sample / IMAGE).read_bytes() == image
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", NO_POINT)


def restore_older(root: Path, capsys: pytest.CaptureFixture[str], *names: str) -> None:
    """Records `second`, then puts back the images `names` as they were after `first` alone."""
    older = {name: (root / IMAGES / name).read_bytes() for name in names}
    record_second(capsys)
    for name, data in older.items():
        (root / IMAGES / name).write_bytes(data)


# Each case of `page --check`, on the fixture `second`: the chart's id and metric; what is done
# before the entry `first` is recorded, and after it; whether matplotlib is installed; and what
# the check prints.
PAGE_CHECKS = [
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: perfhistory(capsys, "page"),
        True,
        Output(0, f"{PAGE} is up to date\n", ""),
        id="up-to-date",
    ),
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: restore_older(root, capsys, "times.svg"),
        True,
        Output(1, "", f"error: {IMAGE} {NOT_UP_TO_DATE}\n"),
        id="another-entry",
    ),
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: restore_older(root, capsys, "times.svg", "query-t4-small.time_ns.svg"),
        True,
        Output(1, "", f"error: {IMAGES}/query-t4-small.time_ns.svg {NOT_UP_TO_DATE}\n"),
        id="a-trend-image-sorted-first",
    ),
    pytest.param(
        ("plot", "time_ns"),
        None,
        lambda root, capsys: restore_older(root, capsys, "plot.svg", "query-t4-small.time_ns.svg"),
        True,
        Output(1, "", f"error: {IMAGES}/plot.svg {NOT_UP_TO_DATE}\n"),
        id="a-chart-image-sorted-first",
    ),
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: None,
        False,
        Output(0, f"{PAGE} is up to date\n", ""),
        id="without-matplotlib",
    ),
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: restore_older(root, capsys, "times.svg"),
        False,
        Output(1, "", f"error: {IMAGE} {NOT_UP_TO_DATE}\n"),
        id="stale-without-matplotlib",
    ),
    pytest.param(
        ("times", "time_ns"),
        lambda root: zero_small(root, "first"),
        lambda root, capsys: append_settings(root, 'y_scale = "log"'),
        True,
        Output(1, "", f"error: {LOG_ERROR}\n"),
        id="a-models-error",
    ),
    pytest.param(
        ("times", "cpu_ns"),
        None,
        lambda root, capsys: None,
        True,
        Output(0, f"{PAGE} is up to date\n", ""),
        id="no-point",
    ),
    # every point of `first` is outside the band, and none is warned of
    pytest.param(
        ("times", "time_ns"),
        None,
        lambda root, capsys: (
            append_settings(root, "band = [1, 2]"),
            perfhistory(capsys, "page"),
        ),
        True,
        Output(0, f"{PAGE} is up to date\n", ""),
        id="a-point-outside-its-band",
    ),
]


@pytest.mark.parametrize(("chart", "before", "after", "matplotlib", "expected"), PAGE_CHECKS)
def test_page_check_with_a_chart(
    second: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    chart: tuple[str, str],
    before: Callable[[Path], None] | None,
    after: Callable[[Path, pytest.CaptureFixture[str]], object],
    matplotlib: bool,
    expected: Output,
) -> None:
    monkeypatch.chdir(second)
    id, metric = chart
    add_chart(second, id=id, metric=metric)
    if before is not None:
        before(second)
    record_first(capsys)
    after(second, capsys)
    if not matplotlib:
        without_matplotlib(monkeypatch)
    unchanged = files(second)
    assert perfhistory(capsys, "page", "--check") == expected
    assert files(second) == unchanged


def test_rename_draws_the_chart(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # every point of `first` is outside the band, and none is warned of
    monkeypatch.chdir(sample)
    add_chart(sample, "band = [1, 2]")
    record_first(capsys)
    image = (sample / IMAGE).read_bytes()
    change_settings(sample, 'key = "query/t4/{}"', 'key = "query/threshold4/{}"')
    assert perfhistory(capsys, "rename", "query/t4/small", "query/threshold4/small") == Output(
        0, f"renamed query/t4/small to query/threshold4/small in 6 rows of {HISTORY}\n", ""
    )
    assert (sample / IMAGE).read_bytes() == chart_image(sample)
    assert (sample / IMAGE).read_bytes() != image


def test_rename_warns_of_a_chart_with_no_point(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample, metric="cpu_ns")
    record_first(capsys)
    assert perfhistory(capsys, "rename", "query/t4/small", "query/t4/x") == Output(
        0, f"renamed query/t4/small to query/t4/x in 6 rows of {HISTORY}\n", NO_POINT
    )


def test_rename_needs_matplotlib(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    record_first(capsys)
    change_settings(sample, 'key = "query/t4/{}"', 'key = "query/threshold4/{}"')
    page = (sample / PAGE).read_bytes()
    images = files(sample / IMAGES)
    with_matplotlib = draw.has_matplotlib
    without_matplotlib(monkeypatch)
    assert perfhistory(capsys, "rename", "query/t4/small", "query/threshold4/small") == Output(
        1, "", f"error: {NEEDS_MATPLOTLIB}\n"
    )
    # the history renamed, and the page and every image as they were
    keys = {r.key for e in history(sample).entries for r in e.results}
    assert "query/threshold4/small" in keys and "query/t4/small" not in keys
    assert (sample / PAGE).read_bytes() == page
    assert files(sample / IMAGES) == images
    # `page`, with matplotlib again, writes them
    monkeypatch.setattr(draw, "has_matplotlib", with_matplotlib)
    assert perfhistory(capsys, "page") == Output(
        0,
        f"wrote {PAGE}\nwrote {IMAGES}/query-threshold4-small.time_ns.svg\nwrote {IMAGE}\n",
        "",
    )
    assert (sample / IMAGE).read_bytes() == chart_image(sample)


def test_rename_without_matplotlib_with_no_chart_stale(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `inputs/small` is a key of the hidden table `inputs`, which no chart draws; the block
    # `words` reads it, so the page changes, and every image is as it was
    monkeypatch.chdir(sample)
    add_chart(sample)
    record_first(capsys)
    change_settings(sample, 'key = "inputs/small"', 'key = "inputs/tiny"')
    images = files(sample / IMAGES)
    without_matplotlib(monkeypatch)
    assert perfhistory(capsys, "rename", "inputs/small", "inputs/tiny") == Output(
        0, f"renamed inputs/small to inputs/tiny in 2 rows of {HISTORY}\n", ""
    )
    assert files(sample / IMAGES) == images
    # the page it wrote is what the history gives
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")


def test_report_writes_no_image(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    add_chart(sample)
    record_first(capsys)
    (sample / IMAGE).unlink()
    before = files(sample)
    assert perfhistory(capsys, "report", "--baseline", "first").status == 0
    assert files(sample) == before


# explorer (docs/spec.md, "The explorer", and "The command")

EXPLORER = "target/explorer.html"


def set_explorer(root: Path) -> None:
    """Gives the sample's settings `explorer = "target/explorer.html"`."""
    change_settings(
        root, 'images = "docs/trend"\n', f'images = "docs/trend"\nexplorer = "{EXPLORER}"\n'
    )


def explorer_of(root: Path) -> bytes:
    """The explorer of the root's settings and history, with plotly's own script, as its bytes.

    `explorer_data` and `explorer_page` each have tests of their own in `test_explorer.py`.
    """
    import plotly.offline

    settings = load_settings(root)
    data = explorer_data(settings, load_history(root, settings))
    return explorer_page(data, plotly.offline.get_plotlyjs()).encode("utf-8")


def test_explorer(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample)
    set_explorer(sample)
    record_first(capsys)
    before = files(sample)
    assert perfhistory(capsys, "explorer") == Output(0, f"wrote {EXPLORER}\n", "")
    after = files(sample)
    # the explorer is the one file written, so no `.tmp` is left beside it
    assert after.keys() - before.keys() == {EXPLORER}
    assert {path: after[path] for path in before} == before
    # the page of the root's settings and history, with plotly's script, whole: UTF-8, `\n` line
    # ends
    assert after[EXPLORER] == explorer_of(sample)
    assert after[EXPLORER].startswith(b"<!doctype html>")
    assert b'"id":"first"' in after[EXPLORER]


def test_explorer_checks_no_chart(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a relative chart whose first point is 0, which `page` refuses: the explorer draws no chart,
    # so it checks none, and is written
    monkeypatch.chdir(sample)
    set_explorer(sample)
    add_chart(sample)
    zero_small(sample, "first")
    record_first(capsys)
    append_settings(sample, "relative = true")
    message = "the chart times is relative, and time_ns of query/t4/small is 0 at first"
    assert perfhistory(capsys, "page") == Output(1, "", f"error: {message}\n")
    before = files(sample)
    assert perfhistory(capsys, "explorer") == Output(0, f"wrote {EXPLORER}\n", "")
    after = files(sample)
    assert after.keys() - before.keys() == {EXPLORER}
    assert {path: after[path] for path in before} == before
    assert after[EXPLORER] == explorer_of(sample)


@pytest.mark.parametrize(
    ("explorer", "entry", "plotly", "message"),
    [
        (False, True, True, "perfhistory.toml has no explorer"),
        (True, False, True, "the history has no entry; record one first"),
        (True, True, False, "the explorer needs plotly; install perfhistory[charts]"),
        (False, False, True, "perfhistory.toml has no explorer"),
        (False, True, False, "perfhistory.toml has no explorer"),
        (True, False, False, "the history has no entry; record one first"),
        (False, False, False, "perfhistory.toml has no explorer"),
    ],
    ids=[
        "no-explorer",
        "no-entry",
        "no-plotly",
        "no-explorer-no-entry",
        "no-explorer-no-plotly",
        "no-entry-no-plotly",
        "none",
    ],
)
def test_explorer_errors(
    explorer: bool,
    entry: bool,
    plotly: bool,
    message: str,
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(sample)
    if explorer:
        set_explorer(sample)
    if entry:
        record_first(capsys)
    if not plotly:
        # stands for a machine without the extra
        monkeypatch.setattr(explorer_module, "has_plotly", lambda: False)
    before = files(sample)
    assert perfhistory(capsys, "explorer") == Output(1, "", f"error: {message}\n")
    assert files(sample) == before


def test_explorer_replaces_the_file(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # the explorer is written always, whatever was there, and not checked first
    monkeypatch.chdir(sample)
    set_explorer(sample)
    record_first(capsys)
    (sample / EXPLORER).write_text("an older explorer\n", encoding="utf-8")
    assert perfhistory(capsys, "explorer") == Output(0, f"wrote {EXPLORER}\n", "")
    assert (sample / EXPLORER).read_bytes() == explorer_of(sample)
    assert not (sample / f"{EXPLORER}.tmp").exists()


@pytest.mark.parametrize(
    ("explorer", "written"),
    [
        ("out/a/x.html", "out/a/x.html"),
        # the message names the explorer as the settings give it, its `./` and `//` kept
        ("./out//x.html", "out/x.html"),
    ],
)
def test_explorer_makes_its_directory(
    explorer: str,
    written: str,
    sample: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(sample)
    change_settings(
        sample, 'images = "docs/trend"\n', f'images = "docs/trend"\nexplorer = "{explorer}"\n'
    )
    record_first(capsys)
    assert not (sample / "out").exists()
    before = files(sample)
    assert perfhistory(capsys, "explorer") == Output(0, f"wrote {explorer}\n", "")
    after = files(sample)
    assert after.keys() - before.keys() == {written}
    assert after[written].decode().startswith("<!doctype html>")


def test_explorer_by_no_other_command(
    sample: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `record` and `page` write no explorer, and `page --check` does not look for one: each
    # prints what it prints with no `explorer` set
    monkeypatch.chdir(sample)
    set_explorer(sample)
    assert record_first(capsys).err == FIRST_WARNINGS
    assert perfhistory(capsys, "page") == Output(0, f"{PAGE} is up to date\n", "")
    assert perfhistory(capsys, "page", "--check") == Output(0, f"{PAGE} is up to date\n", "")
    assert not (sample / EXPLORER).exists()


def test_explorer_in_the_root(
    sample: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the explorer is written below the root, and not below the current directory: run from the
    # root's docs/, and with --root from elsewhere
    monkeypatch.chdir(sample)
    set_explorer(sample)
    record_first(capsys)
    before = files(sample)
    monkeypatch.chdir(sample / "docs")
    assert perfhistory(capsys, "explorer") == Output(0, f"wrote {EXPLORER}\n", "")
    after = files(sample)
    assert after.keys() - before.keys() == {EXPLORER}
    assert {path: after[path] for path in before} == before
    (sample / EXPLORER).unlink()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert perfhistory(capsys, "--root", "../sample", "explorer") == Output(
        0, f"wrote {EXPLORER}\n", ""
    )
    after = files(sample)
    assert after.keys() - before.keys() == {EXPLORER}
    assert {path: after[path] for path in before} == before
    assert list(elsewhere.iterdir()) == []


def test_explorer_help(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # `test_help` checks that `explorer -h` prints a help of its own; the command's help names it
    # among its commands, since argparse's usage line names them all as `<command>`
    monkeypatch.chdir(tmp_path)
    output = perfhistory(capsys, "--help")
    assert output.status == 0
    assert "explorer" in [line.split()[0] for line in output.out.splitlines() if line.strip()]
