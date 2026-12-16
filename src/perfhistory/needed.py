"""Whether the files changed may move the benchmarks (`docs/spec.md`, "Whether a run is needed")."""

import functools
import re
from dataclasses import dataclass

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
