"""A run kept awake, and a command that was paused (`docs/spec.md`, "Keeping a run awake")."""

import base64
import platform
import subprocess
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import IO, Final

HELD: Final = "held"
HELD_TIMEOUT: Final = 10.0  # seconds waited for the helper's first line
END_TIMEOUT: Final = 5.0  # seconds waited for the helper to end, before it is killed
PAUSE_THRESHOLD: Final = 5.0  # seconds; a pause below it is not warned of
MAY_SLEEP: Final = "the machine may sleep during the run"
# The first line that holds: `held`, ended by `\n` or `\r\n`:
# docs/spec.md, "Keeping a run awake".
_HELD_LINES: Final = (f"{HELD}\n".encode(), f"{HELD}\r\n".encode())

# `{hold}` of docs/spec.md, "Keeping a run awake".
HOLD: Final = "echo held; exec cat >/dev/null"
# `{both}` of docs/spec.md, "Keeping a run awake": a request of `sleep`, or `{hold}` alone.
BOTH: Final = (
    'systemd-inhibit --what=sleep --who=perfhistory --why="benchmarks are running"'
    f" --mode=block --no-ask-password sh -c '{HOLD}' || {{ {HOLD}; }}"
)
# The script of WSL's helper, docs/spec.md, "Keeping a run awake", before it is encoded.
POWERSHELL_SCRIPT: Final = (
    "$ErrorActionPreference = 'Stop'\n"
    '$member = \'[DllImport("kernel32.dll")] public static extern uint'
    " SetThreadExecutionState(uint esFlags);'\n"
    "$power = Add-Type -MemberDefinition $member -Name Power -Namespace Perfhistory -PassThru\n"
    "if ($power::SetThreadExecutionState([uint32]2147483649) -eq 0) { exit 1 }\n"
    '[Console]::Out.Write("held`n")\n'
    "[Console]::Out.Flush()\n"
    "[void][Console]::In.ReadToEnd()\n"
)


@dataclass(frozen=True)
class Helper:
    """The program that asks the system not to sleep until its standard input ends."""

    arguments: tuple[str, ...]  # the whole command, the program first

    @property
    def program(self) -> str:
        """The program as a warning names it: the first of `arguments`."""
        return self.arguments[0]


@dataclass(frozen=True)
class Clocks:
    """The two clocks, read at one moment, in seconds."""

    wall: float  # `time.time()`
    monotonic: float  # `time.monotonic()`


def helper_for(system: str, release: str) -> Helper | None:
    """Gives the helper of a `platform.system()` and a `platform.release()`, or `None`.

    It is the row of the helpers' table in `docs/spec.md`, "Keeping a run awake": WSL's for
    `Linux` with a release that holds `microsoft`, its case ignored; `systemd-inhibit` for any
    other `Linux`; `caffeinate` for `Darwin`; and `None` for any other system, compared as it
    is. It looks for no program.
    """
    if system == "Linux":
        if "microsoft" in release.lower():
            script = base64.b64encode(POWERSHELL_SCRIPT.encode("utf-16-le")).decode("ascii")
            return Helper(
                (
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-NonInteractive",
                    "-EncodedCommand",
                    script,
                )
            )
        return Helper(
            (
                "systemd-inhibit",
                "--what=idle",
                "--who=perfhistory",
                "--why=benchmarks are running",
                "--mode=block",
                "--no-ask-password",
                "sh",
                "-c",
                BOTH,
            )
        )
    if system == "Darwin":
        return Helper(("caffeinate", "-i", "sh", "-c", HOLD))
    return None


def machine_helper() -> Helper | None:
    """Gives the helper of the system this runs on: `helper_for` of `platform`'s two functions."""
    return helper_for(platform.system(), platform.release())


def _hold_awake(
    helper: Helper | None,
    warn: Callable[[str], None],
    *,
    held_timeout: float = HELD_TIMEOUT,
    end_timeout: float = END_TIMEOUT,
) -> Generator[None, None, None]:
    """Holds the machine awake by `helper` while the block runs, and gives `warn` what fails.

    The block runs exactly once, whatever the helper does, and nothing of its own is raised.
    With no helper, one that can't be started, or one whose first line is not `held` within
    `held_timeout` seconds, the block runs with the warning of
    `docs/spec.md`, "Keeping a run awake". The helper is ended once: its standard input
    closed, and killed if it has not ended `end_timeout` seconds later. It is `keep_awake`'s
    generator, with no decorator, so that `mutmut` mutates it.
    """
    if helper is None:
        warn(f"{MAY_SLEEP}: no way to keep this system awake is known")
        yield
        return
    try:
        # The directory and the environment are the process's own.
        process = subprocess.Popen(
            helper.arguments,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        warn(f"{MAY_SLEEP}: {helper.program} failed: {error.strerror}")
        yield
        return
    assert process.stdin is not None
    assert process.stdout is not None
    stdin, stdout = process.stdin, process.stdout
    lines: list[bytes] = []
    reader = threading.Thread(target=lambda: lines.append(stdout.readline()), daemon=True)
    # The helper is ended whatever stops the wait for its line or the body, an interrupt
    # among them.
    try:
        reader.start()
        reader.join(held_timeout)
        if lines and lines[0] in _HELD_LINES:
            yield
            return
        warn(f"{MAY_SLEEP}: {helper.program} did not hold it awake")
    finally:
        _end(process, stdin, stdout, reader, end_timeout)
    # A helper that did not hold was ended before the block.
    yield


def _end(
    process: subprocess.Popen[bytes],
    stdin: IO[bytes],
    stdout: IO[bytes],
    reader: threading.Thread,
    end_timeout: float,
) -> None:
    """Ends the helper `process`, once, as `docs/spec.md`, "Keeping a run awake", says.

    It closes the helper's standard input, kills it if it has not ended `end_timeout` seconds
    later, and closes its standard output once `reader` has ended. The output is never closed
    while `reader` may still be in `readline`, since that `close` would wait for the pipe's
    buffer, which the reader holds.
    """
    stdin.close()
    try:
        process.wait(timeout=end_timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    reader.join(end_timeout)
    if not reader.is_alive():
        stdout.close()


keep_awake: Final = contextmanager(_hold_awake)


def read_clocks() -> Clocks:
    """Reads the wall clock and the monotonic clock."""
    return Clocks(time.time(), time.monotonic())


def pause_warning(command: str, before: Clocks, after: Clocks) -> str | None:
    """Gives the warning of `command`'s pause between two readings, or `None` below the limit.

    The limit is `PAUSE_THRESHOLD`. The pause is how far the wall clock moved further than the
    monotonic one, worded as `docs/spec.md`, "Keeping a run awake", says.
    """
    pause = (after.wall - before.wall) - (after.monotonic - before.monotonic)
    if pause < PAUSE_THRESHOLD:
        return None
    # Seconds below 2 minutes, and minutes from then on, each rounded with a half up, which
    # `round` does not do; the limit is of the pause before it is rounded.
    if pause < 120:
        duration = f"{int(pause + 0.5)} s"
    else:
        duration = f"{int(pause / 60 + 0.5)} min"
    return (
        f"the command {command} was paused for about {duration}:"
        " the machine slept, or its clock was set"
    )
