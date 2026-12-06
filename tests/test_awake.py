"""Tests of `awake`, from `docs/spec.md`, "Keeping a run awake"."""

import base64
import inspect
import os
import platform
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from support import (
    CR_THEN_END,
    ENDS,
    HALF_LINE,
    HOLDS,
    HOLDS_BRIEFLY,
    HOLDS_CRLF,
    HOLDS_DEAF,
    HOLDS_NOISY,
    NO_LINE_END,
    SAYS_CRCR,
    SAYS_MORE,
    SAYS_OTHER,
    SAYS_SPACE,
    SAYS_THEN_HELD,
    SHOWS,
    SILENT,
    helper,
)

from perfhistory import awake
from perfhistory.awake import Clocks, Helper

# The helpers' arguments, written out from the page's table of helpers.
WSL_ARGUMENTS = (
    "powershell.exe",
    "-NoLogo",
    "-NoProfile",
    "-NonInteractive",
    "-EncodedCommand",
)
SYSTEMD_INHIBIT = Helper(
    "systemd-inhibit",
    (
        "systemd-inhibit",
        "--what=idle",
        "--who=perfhistory",
        "--why=benchmarks are running",
        "--mode=block",
        "--no-ask-password",
        "sh",
        "-c",
        # `{both}`, one argument
        'systemd-inhibit --what=sleep --who=perfhistory --why="benchmarks are running"'
        " --mode=block --no-ask-password sh -c 'echo held; exec cat >/dev/null'"
        " || { echo held; exec cat >/dev/null; }",
    ),
)
CAFFEINATE = Helper(
    "caffeinate", ("caffeinate", "-i", "sh", "-c", "echo held; exec cat >/dev/null")
)

# `{script}` before it is encoded: the seven lines of the page, each ended by `\n`.
SCRIPT = """\
$ErrorActionPreference = 'Stop'
$member = '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
$power = Add-Type -MemberDefinition $member -Name Power -Namespace Perfhistory -PassThru
if ($power::SetThreadExecutionState([uint32]2147483649) -eq 0) { exit 1 }
[Console]::Out.Write("held`n")
[Console]::Out.Flush()
[void][Console]::In.ReadToEnd()
"""

# Stands for the row of WSL in the table of `helper_for`, whose last argument is checked apart.
WSL = "WSL"

DID_NOT_HOLD = "the machine may sleep during the run: fake did not hold it awake"


# docs/spec.md, "Keeping a run awake": the table of helpers.
@pytest.mark.parametrize(
    ("system", "release", "expected"),
    [
        ("Linux", "6.18.33.2-microsoft-standard-WSL2", WSL),
        # WSL 1 writes the name with a capital
        ("Linux", "4.4.0-19041-Microsoft", WSL),
        # the case of every letter is ignored, and not that of the first alone
        ("Linux", "5.15.0-MICROSOFT-standard", WSL),
        ("Linux", "6.8.0-45-generic", SYSTEMD_INHIBIT),
        ("Darwin", "24.1.0", CAFFEINATE),
        # the release counts for Linux alone
        ("Darwin", "24.1.0-microsoft", CAFFEINATE),
        ("Windows", "11", None),
        # the release counts for Linux alone, and not for every system but `Darwin`
        ("FreeBSD", "14.1-RELEASE-microsoft", None),
        # the system is compared as it is
        ("linux", "6.8.0", None),
        ("", "", None),
    ],
)
def test_helper_for(system: str, release: str, expected: Helper | str | None) -> None:
    got = awake.helper_for(system, release)
    if expected != WSL:
        assert got == expected
        return
    assert got is not None
    script = got.arguments[-1]
    assert got == Helper("powershell.exe", (*WSL_ARGUMENTS, script))
    # base64: ASCII, with `=` only as the padding at its end
    assert script.isascii()
    assert "=" not in script.rstrip("=")
    # UTF-16 with the low byte first and no mark, which would be left as `\ufeff` here
    assert base64.b64decode(script, validate=True).decode("utf-16-le") == SCRIPT


# The second row gives WSL's helper, which a `machine_helper` that passes no release does not.
@pytest.mark.parametrize(
    ("system", "release"), [("Darwin", "24.1.0"), ("Linux", "4.4.0-19041-Microsoft")]
)
def test_machine_helper(monkeypatch: pytest.MonkeyPatch, system: str, release: str) -> None:
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "release", lambda: release)
    assert awake.machine_helper() == awake.helper_for(system, release)


class Block:
    """What the body of a `keep_awake` block saw: how often it ran, and `{dir}`'s files and the
    warnings then."""

    def __init__(self, directory: Path, warnings: list[str]) -> None:
        """A block that has not run, whose helper's directory is `directory`, and whose warnings
        are given to `warnings`."""
        self.directory = directory
        self.warnings = warnings
        self.runs = 0
        self.files: set[str] = set()
        self.seen: list[str] = []

    def run(self) -> None:
        """Notes that the body ran, and the files of the directory and the warnings given so far,
        at that moment."""
        self.runs += 1
        self.files = {p.name for p in self.directory.iterdir()}
        self.seen = list(self.warnings)


def hold(
    tmp_path: Path,
    chosen: Helper | None,
    body: Callable[[], None] = lambda: None,
    **timeouts: float,
) -> tuple[list[str], Block]:
    """Runs a block in `keep_awake(chosen, ...)`, and gives the warnings and what the body saw.

    `body` runs in the block after it is noted.
    """
    warnings: list[str] = []
    block = Block(tmp_path, warnings)
    with awake.keep_awake(chosen, warnings.append, **timeouts):
        block.run()
        body()
    return warnings, block


def gone(pid: int) -> bool:
    """Whether the process `pid` is gone."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def pid(tmp_path: Path) -> int:
    """The process id a helper wrote to `{dir}/pid`."""
    return int((tmp_path / "pid").read_text(encoding="utf-8"))


Wait = tuple[str, float | None]


def watch_waits(monkeypatch: pytest.MonkeyPatch) -> list[Wait]:
    """Puts spies in the place of `Thread.join` and `Popen.wait`, and gives the list to which each
    call is noted, in order, as its name and its timeout, before it calls the original.

    The time a block takes cannot tell which limit was waited where, so the waits are watched.
    """
    waits: list[Wait] = []
    join = threading.Thread.join
    wait = subprocess.Popen.wait

    def joined(thread: threading.Thread, timeout: float | None = None) -> None:
        waits.append(("join", timeout))
        join(thread, timeout)

    def waited(process: subprocess.Popen[bytes], timeout: float | None = None) -> int:
        waits.append(("wait", timeout))
        return wait(process, timeout)

    monkeypatch.setattr(threading.Thread, "join", joined)
    monkeypatch.setattr(subprocess.Popen, "wait", waited)
    return waits


# Each test of a block checks `block.seen == warnings`: every warning is given before the first
# command (docs/spec.md, "Keeping a run awake"), and so before the body.


# docs/spec.md, "Keeping a run awake": the first line `held`, ended by `\n` or `\r\n`.
@pytest.mark.parametrize("program", [HOLDS, HOLDS_CRLF], ids=["lf", "crlf"])
def test_keep_awake_holds(tmp_path: Path, program: str) -> None:
    warnings, block = hold(tmp_path, helper(program, str(tmp_path)))
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings
    # held while the body runs, and ended after it
    assert block.files == {"started"}
    assert (tmp_path / "ended").exists()


# docs/spec.md, "Keeping a run awake": the helper is found on the `PATH`.
def test_keep_awake_found_on_the_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # a bare name that only the `PATH` set here finds
    directory = tmp_path / "bin"
    directory.mkdir()
    (directory / "perfhistory-test-python").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", str(directory))
    chosen = Helper("fake", ("perfhistory-test-python", "-c", HOLDS, str(tmp_path)))
    warnings, block = hold(tmp_path, chosen)
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings
    # held while the body runs, and ended after it
    assert block.files == {"bin", "started"}
    assert (tmp_path / "ended").exists()


def test_keep_awake_no_helper(tmp_path: Path) -> None:
    warnings, block = hold(tmp_path, None)
    assert warnings == [
        "the machine may sleep during the run: no way to keep this system awake is known"
    ]
    assert block.runs == 1
    assert block.seen == warnings


# The warning names the helper's `program`, which here differs from its first argument.
MISSING = Helper("fake", ("perfhistory-no-such-program",))
CANNOT_START = "the machine may sleep during the run: fake failed: No such file or directory"


def test_keep_awake_cannot_start(tmp_path: Path) -> None:
    warnings, block = hold(tmp_path, MISSING)
    assert warnings == [CANNOT_START]
    assert block.runs == 1
    assert block.seen == warnings


def test_keep_awake_cannot_run(tmp_path: Path) -> None:
    # an `OSError` of any kind is the warning, and not that of a missing program alone
    path = tmp_path / "helper"
    path.write_bytes(b"")
    path.chmod(0o644)
    warnings, block = hold(tmp_path, Helper("fake", (str(path),)))
    assert warnings == ["the machine may sleep during the run: fake failed: Permission denied"]
    assert block.runs == 1
    assert block.seen == warnings


# A first line that is not `held`: nothing but the line's end, `\n` and then one `\r`, is taken
# from it, and the first line alone is read, so a `held` after it does not hold.
@pytest.mark.parametrize(
    "program",
    [SAYS_OTHER, SAYS_MORE, SAYS_SPACE, SAYS_CRCR, SAYS_THEN_HELD],
    ids=["other", "more", "space", "cr-cr", "second-line"],
)
def test_keep_awake_another_line(tmp_path: Path, program: str) -> None:
    warnings, block = hold(tmp_path, helper(program, str(tmp_path)))
    assert warnings == [DID_NOT_HOLD]
    assert block.runs == 1
    assert block.seen == warnings
    # ended at once, before the body
    assert block.files == {"ended"}


def test_keep_awake_ends(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    warnings, block = hold(tmp_path, helper(ENDS))
    assert warnings == [DID_NOT_HOLD]
    assert block.runs == 1
    assert block.seen == warnings
    # the helper's standard error is discarded
    assert capfd.readouterr() == ("", "")


# docs/spec.md, "Keeping a run awake": the helper's standard error is discarded, and its standard
# output alone is read for `held`.
def test_keep_awake_noise_on_standard_error(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    warnings, block = hold(tmp_path, helper(HOLDS_NOISY, str(tmp_path)))
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings
    # held while the body runs, and ended after it
    assert block.files == {"started"}
    assert (tmp_path / "ended").exists()
    assert capfd.readouterr() == ("", "")


def test_keep_awake_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits = watch_waits(monkeypatch)
    pids: list[bool] = []
    before: list[list[Wait]] = []

    def body() -> None:
        pids.append(gone(pid(tmp_path)))
        before.append(list(waits))

    start = time.monotonic()
    warnings, block = hold(
        tmp_path, helper(SILENT, str(tmp_path)), body, held_timeout=0.2, end_timeout=0.5
    )
    # a guard against a hang
    assert time.monotonic() - start < 3
    assert warnings == [DID_NOT_HOLD]
    assert block.runs == 1
    assert block.seen == warnings
    # killed before the body
    assert pids == [True]
    # `held_timeout` for the line; `end_timeout` before the kill and for the thread; a helper
    # that did not hold is ended once, before the body
    expected = [("join", 0.2), ("wait", 0.5), ("wait", None), ("join", 0.5)]
    assert before == [expected]
    assert waits == expected


def test_keep_awake_half_a_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits = watch_waits(monkeypatch)
    before: list[list[Wait]] = []
    start = time.monotonic()
    warnings, block = hold(
        tmp_path,
        helper(HALF_LINE, str(tmp_path)),
        lambda: before.append(list(waits)),
        held_timeout=0.5,
    )
    # a guard against a hang
    assert time.monotonic() - start < 3
    assert warnings == [DID_NOT_HOLD]
    assert block.runs == 1
    assert block.seen == warnings
    # ended at once, before the body
    assert block.files == {"ended"}
    # `held_timeout` for the line, and `end_timeout`'s default for a helper that ends when its
    # input does
    expected = [("join", 0.5), ("wait", 5.0), ("join", 5.0)]
    assert before == [expected]
    assert waits == expected


# `held`, or `held` and a lone `\r`, then the output's end: no `\n` ends the line.
@pytest.mark.parametrize("program", [NO_LINE_END, CR_THEN_END], ids=["held", "held-cr"])
def test_keep_awake_no_line_end_then_the_end(tmp_path: Path, program: str) -> None:
    warnings, block = hold(tmp_path, helper(program))
    assert warnings == [DID_NOT_HOLD]
    assert block.runs == 1
    assert block.seen == warnings


def test_keep_awake_holds_then_deaf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waits = watch_waits(monkeypatch)
    before: list[list[Wait]] = []
    start = time.monotonic()
    warnings, block = hold(
        tmp_path,
        helper(HOLDS_DEAF, str(tmp_path)),
        lambda: before.append(list(waits)),
        end_timeout=0.5,
    )
    # a guard against a hang
    assert time.monotonic() - start < 3
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings
    # killed after the block
    assert gone(pid(tmp_path))
    # `held_timeout`'s default for the line, before the body; `end_timeout` before the kill and
    # for the thread, after it
    assert before == [[("join", 10.0)]]
    assert waits == [("join", 10.0), ("wait", 0.5), ("wait", None), ("join", 0.5)]


# docs/spec.md, "Keeping a run awake": a helper that ends before the run does is not reported,
# and its exit status is not read.
def test_keep_awake_holds_then_ends(tmp_path: Path) -> None:
    # the body waits long enough for the helper to have ended
    warnings, block = hold(tmp_path, helper(HOLDS_BRIEFLY), lambda: time.sleep(0.5))
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings


# Each path of `keep_awake` lets an exception of the body leave the block as it was, and an
# interrupt of the body, which is no `Exception`, ends the helper too.
@pytest.mark.parametrize(
    ("program", "raised", "expected", "ended"),
    [
        (HOLDS, KeyError("x"), [], True),
        (
            None,
            KeyError("x"),
            ["the machine may sleep during the run: no way to keep this system awake is known"],
            False,
        ),
        (MISSING, KeyError("x"), [CANNOT_START], False),
        (SAYS_OTHER, KeyError("x"), [DID_NOT_HOLD], True),
        (HOLDS, KeyboardInterrupt(), [], True),
        # of the kind caught at the helper's start, which is caught there alone
        (HOLDS, FileNotFoundError(2, "No such file or directory"), [], True),
    ],
    ids=["holds", "no-helper", "cannot-start", "not-held", "interrupted", "os-error"],
)
def test_keep_awake_the_body_raises(
    tmp_path: Path,
    program: str | Helper | None,
    raised: BaseException,
    expected: list[str],
    ended: bool,
) -> None:
    chosen = helper(program, str(tmp_path)) if isinstance(program, str) else program
    warnings: list[str] = []
    block = Block(tmp_path, warnings)
    with pytest.raises(type(raised)) as left, awake.keep_awake(chosen, warnings.append):
        block.run()
        raise raised
    assert left.value is raised
    assert warnings == expected
    assert block.runs == 1
    assert block.seen == warnings
    # the helper was ended all the same
    assert (tmp_path / "ended").exists() == ended


def test_keep_awake_its_own_directory_and_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # nothing but the arguments and the three streams is given to `Popen`
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.chdir(here)
    monkeypatch.setenv("PERFHISTORY_SEEN", "seen")
    shown: list[list[str]] = []
    warnings, block = hold(
        tmp_path,
        helper(SHOWS, str(tmp_path)),
        lambda: shown.append((tmp_path / "shown").read_text(encoding="utf-8").splitlines()),
    )
    assert warnings == []
    assert block.runs == 1
    assert block.seen == warnings
    [[directory, seen]] = shown
    assert Path(directory).resolve() == here.resolve()
    assert seen == "seen"


def test_keep_awake_interrupted_while_waiting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `keep_awake` waits for the helper's line by joining a reading thread, so the first `join`
    # is that wait
    join = threading.Thread.join
    calls: list[None] = []
    raised = KeyboardInterrupt()

    def interrupted(thread: threading.Thread, timeout: float | None = None) -> None:
        calls.append(None)
        if len(calls) == 1:
            raise raised
        join(thread, timeout)

    monkeypatch.setattr(threading.Thread, "join", interrupted)
    warnings: list[str] = []
    runs = 0
    with (
        pytest.raises(KeyboardInterrupt) as left,
        awake.keep_awake(helper(HOLDS, str(tmp_path)), warnings.append),
    ):
        runs += 1
    # the interrupt goes on as it was, with no warning
    assert left.value is raised
    assert warnings == []
    assert runs == 0
    # the helper was ended all the same
    assert (tmp_path / "ended").exists()


# docs/spec.md, "Keeping a run awake": each fault here is a warning, and nothing is raised.
@pytest.mark.parametrize(
    "chosen",
    [None, MISSING, helper(ENDS)],
    ids=["no-helper", "cannot-start", "ends"],
)
def test_keep_awake_raises_nothing_of_its_own(chosen: Helper | None) -> None:
    with awake.keep_awake(chosen, lambda _: None):
        pass


def test_the_two_limits() -> None:
    # docs/spec.md, "Keeping a run awake": 10 seconds for the line, 5 before a kill
    parameters = inspect.signature(awake.keep_awake).parameters
    held = parameters["held_timeout"].default
    end = parameters["end_timeout"].default
    assert (type(held), held) == (float, 10.0)
    assert (type(end), end) == (float, 5.0)


def paused(duration: str) -> str:
    """The warning of the command `cargo bench -- {id}`, paused for `duration`."""
    return (
        f"the command cargo bench -- {{id}} was paused for about {duration}:"
        " the machine slept, or its clock was set"
    )


# docs/spec.md, "Keeping a run awake": "A paused command".
@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (Clocks(1100.0, 150.0), None),
        (Clocks(1104.75, 150.0), None),
        (Clocks(1105.0, 150.0), paused("5 s")),
        (Clocks(1105.5, 150.0), paused("6 s")),
        # a half goes up, where `round` gives 6
        (Clocks(1106.5, 150.0), paused("7 s")),
        (Clocks(1219.25, 150.0), paused("119 s")),
        (Clocks(1219.5, 150.0), paused("120 s")),
        (Clocks(1220.0, 150.0), paused("2 min")),
        (Clocks(1250.0, 150.0), paused("3 min")),
        (Clocks(1309.0, 150.0), paused("3 min")),
        (Clocks(3980.0, 150.0), paused("48 min")),
        # a clock set back
        (Clocks(1040.0, 150.0), None),
        # the wall clock moved 100 and the monotonic 5
        (Clocks(1100.0, 55.0), paused("95 s")),
    ],
    ids=[
        "0",
        "4.75",
        "5",
        "5.5",
        "6.5",
        "119.25",
        "119.5",
        "120",
        "150",
        "209",
        "2880",
        "-60",
        "95",
    ],
)
def test_pause_warning(after: Clocks, expected: str | None) -> None:
    assert awake.pause_warning("cargo bench -- {id}", Clocks(1000.0, 50.0), after) == expected


def test_read_clocks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "time", lambda: 7.5)
    monkeypatch.setattr(time, "monotonic", lambda: 2.25)
    assert awake.read_clocks() == Clocks(7.5, 2.25)
