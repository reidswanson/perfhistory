"""A command of the settings, or git, run.

(`docs/spec.md`, "The readers", "Blocks", "The command" and "Whether a run is needed".)
"""

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from perfhistory.errors import PerfhistoryError


def run_command(
    arguments: Sequence[str],
    root: Path,
    what: str,
    *,
    input: bytes | None = None,
    capture: bool = True,
    env: Mapping[str, str] | None = None,
) -> bytes:
    """Runs the arguments with no shell, in `root`, and gives what they wrote to standard output.

    Standard error is this process's own. `input`, when given, is the command's standard input,
    which is this process's own otherwise. With `capture`, it gives what the command wrote to
    standard output; without, standard output is this process's own, and it gives no byte.
    `env`, when given, is the command's whole environment, which is this process's own
    otherwise. An `OSError` at the start raises `PerfhistoryError` with `{what} failed:
    {strerror}`, and a status other than 0 `{what} failed: status {returncode}`. The callers
    replace `{id}` in the arguments, and decode what it gives.
    """
    try:
        done = subprocess.run(
            list(arguments),
            cwd=root,
            input=input,
            stdout=subprocess.PIPE if capture else None,
            env=env,
            check=False,
        )
    except OSError as error:
        raise PerfhistoryError(f"{what} failed: {error.strerror}") from error
    if done.returncode != 0:
        raise PerfhistoryError(f"{what} failed: status {done.returncode}")
    return done.stdout if capture else b""
