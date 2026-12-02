"""Tests of `commands`, from `docs/spec.md`, "The readers", "Blocks" and "The command"."""

import os
import sys
from pathlib import Path

import pytest

from perfhistory.commands import run_command
from perfhistory.errors import PerfhistoryError


def python(code: str) -> list[str]:
    """The arguments that run `code` with this test's own Python."""
    return [sys.executable, "-c", code]


def failure(arguments: list[str], what: str, capture: bool = True) -> str:
    """The message of the error that running the arguments raises."""
    with pytest.raises(PerfhistoryError) as raised:
        run_command(arguments, Path.cwd(), what, capture=capture)
    return str(raised.value)


def test_what_it_returns(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    # the child writes bytes, so that no platform's line ends are put in on either side
    write_a = python("import sys; sys.stdout.buffer.write(b'a\\n')")
    # with `capture`, what the command wrote to standard output, as bytes
    assert run_command(write_a, tmp_path, "the command x") == b"a\n"
    assert capfd.readouterr().out == ""
    # without, standard output is this process's own
    assert run_command(write_a, tmp_path, "the command x", capture=False) == b""
    assert capfd.readouterr().out == "a\n"


def test_where_and_with_what_it_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # in `root`
    out = run_command(python("import os; print(os.getcwd())"), tmp_path, "the command x")
    assert Path(out.decode("utf-8").strip()).resolve() == tmp_path.resolve()
    # `input` on its standard input
    echo = python("import sys; sys.stdout.write(sys.stdin.read())")
    assert run_command(echo, tmp_path, "the block b", input=b"k\tm\t1\n") == b"k\tm\t1\n"
    # with `env`, that is its whole environment; with none, this process's own
    monkeypatch.setenv("PERFHISTORY_OWN", "own")
    show = python(
        "import os; print(os.environ.get('PERFHISTORY_GIVEN'), os.environ.get('PERFHISTORY_OWN'))"
    )
    # Windows starts no Python without SYSTEMROOT, which is no part of what is tested
    env = {"PERFHISTORY_GIVEN": "given"} | (
        {"SYSTEMROOT": os.environ["SYSTEMROOT"]} if "SYSTEMROOT" in os.environ else {}
    )
    given = run_command(show, tmp_path, "the block b", env=env)
    assert given.decode("utf-8").split() == ["given", "None"]
    own = run_command(show, tmp_path, "the command x")
    assert own.decode("utf-8").split() == ["None", "own"]


def test_standard_error_is_passed_through(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code = "import sys; sys.stderr.buffer.write(b'to standard error\\n')"
    assert run_command(python(code), tmp_path, "the command x") == b""
    assert capfd.readouterr().err == "to standard error\n"


def test_no_shell(tmp_path: Path) -> None:
    # each argument reaches the program as it is, with nothing that a shell would read in it
    code = "import sys; sys.stdout.write('|'.join(sys.argv[1:]))"
    arguments = [*python(code), "$HOME", "a b;c", "*"]
    assert run_command(arguments, tmp_path, "the command x") == b"$HOME|a b;c|*"


@pytest.mark.parametrize("capture", [True, False], ids=["captured", "not-captured"])
def test_a_status_other_than_0(capture: bool) -> None:
    assert (
        failure(python("import sys; sys.exit(3)"), "the block words", capture)
        == "the block words failed: status 3"
    )


def test_a_command_that_cannot_be_started() -> None:
    # the `strerror` of the `OSError` that starting it raises, as POSIX words it; CI runs on
    # Ubuntu alone, and Windows words it otherwise
    assert (
        failure(["perfhistory-no-such-program"], "the command x")
        == "the command x failed: No such file or directory"
    )
