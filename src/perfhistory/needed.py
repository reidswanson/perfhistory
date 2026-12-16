"""Whether the files changed may move the benchmarks (`docs/spec.md`, "Whether a run is needed")."""

import functools
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

from perfhistory.commands import run_command
from perfhistory.errors import PerfhistoryError
from perfhistory.settings import Settings


@dataclass(frozen=True)
class Changes:
    """The files of a repository, each by its path from the root."""

    changed: tuple[str, ...]  # changed since the commit: sorted, each once
    present: tuple[str, ...]  # on disk, and tracked or not ignored: sorted, each once


@dataclass(frozen=True)
class Answer:
    """What the settings' lists say of the files changed."""

    changed: int  # how many files changed
    moving: tuple[str, ...]  # those that may move the benchmarks, sorted
    stale: tuple[int, ...]  # the place in `affected` of each stale pattern, in order


# What a wildcard inside a part takes: any characters but a `/`, or one of them.
_WILDCARDS = {"*": "[^/]*", "?": "[^/]"}


def matches(pattern: str, path: str) -> bool:
    """Whether the path pattern, one that the settings take, matches the path."""
    return _compiled(pattern).fullmatch(path) is not None


@functools.cache
def _compiled(pattern: str) -> re.Pattern[str]:
    """The compiled expression of a path pattern, made once for each pattern."""
    return re.compile(_expression(pattern), re.DOTALL)


def _expression(pattern: str) -> str:
    """The regular expression of a path pattern.

    It is matched with `re.DOTALL` against the whole path: `fnmatch`'s `*` matches a `/`, and
    Python 3.11 has no `glob.translate`. A `**` before the last part takes no part or more, each
    with its `/`; as the last part, one or more. Inside any other part, `*` and `?` take no `/`,
    and every other character matches itself (docs/spec.md, "Whether a run is needed").
    """
    parts = pattern.split("/")
    expression = ""
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if part == "**":
            expression += ".+" if last else "(?:.*/)?"
            continue
        expression += "".join(_WILDCARDS.get(character, re.escape(character)) for character in part)
        if not last:
            expression += "/"
    return expression


def answer(settings: Settings, changes: Changes) -> Answer:
    """What `unaffected` and `affected` say of the changes."""
    moving = tuple(path for path in changes.changed if _may_move(settings, path))
    stale = tuple(
        i
        for i, pattern in enumerate(settings.affected)
        if not any(matches(pattern, path) for path in changes.present)
    )
    return Answer(len(changes.changed), moving, stale)


def _may_move(settings: Settings, path: str) -> bool:
    """Whether a changed file may move the benchmarks.

    It may unless a pattern of `unaffected` matches it and none of `affected` does (docs/spec.md,
    "Whether a run is needed").
    """
    return not any(matches(pattern, path) for pattern in settings.unaffected) or any(
        matches(pattern, path) for pattern in settings.affected
    )


def answer_text(answer: Answer, since: str) -> str:
    """What the command prints to standard output, each line ending with a line break.

    The first of the rows of docs/spec.md, "Whether a run is needed", that holds.
    """
    if answer.changed == 0:
        return f"the benchmarks are not needed: no file changed since {since}\n"
    if answer.moving:
        head = (
            "the benchmarks are needed: of the files changed, "
            f"{len(answer.moving)} of {answer.changed} may move them\n"
        )
        # a line break in a path is printed as it is
        return head + "".join(f"  {path}\n" for path in answer.moving)
    if answer.stale:
        return "the benchmarks are needed: a pattern of affected matches no file\n"
    return (
        "the benchmarks are not needed: of the files changed, "
        f"0 of {answer.changed} may move them\n"
    )


def stale_warnings(settings: Settings, answer: Answer) -> list[str]:
    """The warning of each stale pattern, without its `warning: `."""
    return [f"affected[{i}] matches no file: {settings.affected[i]}" for i in answer.stale]


def read_changes(root: Path, since: str) -> Changes:
    """The files changed since the merge base of `since` and `HEAD`, and those on disk.

    It runs git in the root and then in the repository's top, and raises the first error of
    docs/spec.md, "Whether a run is needed", that holds.
    """
    # docs/spec.md, "Whether a run is needed": the repository is found from the root, though a
    # hook has a `GIT_DIR`; `GIT_INDEX_FILE` stays
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_PREFIX")
    }

    def git(directory: Path, *arguments: str, what: str | None = None) -> bytes:
        """What git writes to standard output, run in `directory` with the arguments."""
        command = ("git", *arguments)
        return run_command(command, directory, what or f"the command {' '.join(command)}", env=env)

    top = Path(os.fsdecode(_less_line_break(git(root, "rev-parse", "--show-toplevel"))))
    prefix = _text(_less_line_break(git(root, "rev-parse", "--show-prefix")))
    try:
        commit = git(
            top, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{since}^{{commit}}"
        )
    except PerfhistoryError as error:
        raise PerfhistoryError(f"git has no commit {since}") from error
    # a `REF` of `^main` gives the commit with a `^` before it
    if commit.startswith(b"^"):
        raise PerfhistoryError(f"git has no commit {since}")
    try:
        base = git(top, "merge-base", _text(_less_line_break(commit)), "HEAD")
    except PerfhistoryError as error:
        raise PerfhistoryError(f"git has no commit that {since} and HEAD share") from error
    differ = git(
        top,
        *("-c", "diff.autoRefreshIndex=true", "diff", "--name-only", "--no-renames"),
        *("--no-ext-diff", "--ignore-submodules=none", "-z", _text(_less_line_break(base)), "--"),
        what="the command git diff",
    )
    untracked = git(
        top, "ls-files", "--others", "--exclude-standard", "-z", what="the command git ls-files"
    )
    tracked = git(top, "ls-files", "--cached", "-z", what="the command git ls-files")
    # git lists a tracked file that was removed; asked of the bytes, since a decoded name may be
    # no file's
    on_disk = [
        path for path in _paths(tracked) if os.path.lexists(os.path.join(os.fsencode(top), path))
    ]
    return Changes(
        changed=_from_root([*_paths(differ), *_paths(untracked)], prefix),
        present=_from_root([*on_disk, *_paths(untracked)], prefix),
    )


def _less_line_break(output: bytes) -> bytes:
    """The output less one line break at its end, where it has one."""
    return output.removesuffix(b"\n")


def _text(name: bytes) -> str:
    """A name decoded as UTF-8, a byte that is not UTF-8 written as `backslashreplace` does."""
    return name.decode("utf-8", "backslashreplace")


def _paths(output: bytes) -> list[bytes]:
    """The paths of a list that git gave with `-z`, each of which ends with a NUL."""
    return output.split(b"\0")[:-1]


def _from_root(paths: list[bytes], prefix: str) -> tuple[str, ...]:
    """The paths, each from the top, as paths from the root: sorted, and each once.

    `posixpath.relpath` also takes off the `/` that git writes after a repository inside this one,
    and, given absolute paths, reads no current directory.
    """
    return tuple(sorted({posixpath.relpath(f"/{_text(path)}", f"/{prefix}") for path in paths}))
