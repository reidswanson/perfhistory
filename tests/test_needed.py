"""Tests of `needed`, from `docs/spec.md`, "Whether a run is needed"."""

from dataclasses import replace
from fnmatch import fnmatchcase

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support import SAMPLE

from perfhistory.needed import Answer, Changes, answer, answer_text, matches, stale_warnings
from perfhistory.settings import read_settings

# Each case: a pattern, the paths it matches, and paths it does not (docs/spec.md, "Whether a run
# is needed": "A path pattern matches").
MATCHES: list[tuple[str, list[str], list[str]]] = [
    # a last `**` takes one part or more, at any depth, a name that starts with `.` among them,
    # and the case counts
    ("docs/**", ["docs/a", "docs/a/b/c", "docs/.a"], ["docs", "docs2/a", "x/docs/a", "Docs/a"]),
    # a first `**` takes no part or more, and `..` is a part like any other
    ("**/*.md", ["a.md", "x/a.md", "x/y/a.md", ".md", "../a.md"], ["a.mdx", "a.md/b", "axmd"]),
    ("**", ["a", "a/b", "../a"], []),
    # a `**` between two parts takes none or more of them, whole
    ("a/**/b", ["a/b", "a/x/b", "a/x/y/b"], ["a/xb", "ab", "a/b/c"]),
    # a `**` before the last takes none, and the last one or more
    ("a/**/**", ["a/b", "a/b/c"], ["a"]),
    # `*` takes no `/`: `fnmatch`'s does
    ("*", ["a", ".a"], ["a/b"]),
    # the whole path from its start: `PurePath.match` matches from the right
    ("a/*", ["a/b"], ["a/b/c", "a"]),
    ("a*b", ["ab", "axxb", "a b"], ["a/b", "abc", "xab"]),
    # `?` takes one character, which may be one that is not ASCII, and never a `/`
    ("a?b", ["axb", "aüb"], ["ab", "a/b", "axxb"]),
    # every other character matches itself, as in a text that is escaped: `[` is no class, `+`
    # and `(` are no operators, and `\d` is no digit
    ("[ab].c", ["[ab].c"], ["a.c"]),
    ("a+(b)\\d", ["a+(b)\\d"], ["aab1"]),
    # the whole path to its end: `$` would match before a last line feed
    ("a", ["a"], ["a/b", "b/a", "a\n"]),
    # `*` takes a line feed
    ("a*", ["a\nb"], []),
    # so do `**`, last or before a part, and `?`: `.` of an expression takes none without DOTALL
    ("docs/**", ["docs/a\nb", "docs/a\n/b"], []),
    ("a/**/b", ["a/x\ny/b"], []),
    ("**", ["a\nb"], []),
    ("a?b", ["a\nb"], []),
    # `..` is matched as itself, and not taken by a wildcard's part or dropped
    ("../x/**", ["../x/a"], ["x/a", "../../x/a"]),
]


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        (pattern, path, expected)
        for pattern, yes, no in MATCHES
        for path, expected in [*((p, True) for p in yes), *((p, False) for p in no)]
    ],
)
def test_matches(pattern: str, path: str, expected: bool) -> None:
    assert matches(pattern, path) is expected


def reference_matches(pattern: list[str], path: list[str]) -> bool:
    """Whether the parts of a pattern match those of a path, by docs/spec.md, "A path pattern
    matches": a `**` takes any number of parts, but as the last part one or more, and any other
    part is matched against one part by `fnmatchcase`, which agrees with the rule inside a part
    made of `a`, `b`, `*` and `?`."""
    if not pattern:
        return not path
    first, rest = pattern[0], pattern[1:]
    if first == "**":
        if not rest:
            return len(path) >= 1
        return any(reference_matches(rest, path[i:]) for i in range(len(path) + 1))
    return bool(path) and fnmatchcase(path[0], first) and reference_matches(rest, path[1:])


PATTERN_PARTS = st.lists(st.sampled_from(["a", "b", "*", "?", "a*", "**"]), min_size=1, max_size=4)
PATH_PARTS = st.lists(st.sampled_from(["a", "b", "ab"]), min_size=1, max_size=4)


@settings(max_examples=2000, deadline=None)
@given(pattern=PATTERN_PARTS, path=PATH_PARTS)
def test_matches_agrees_with_a_reference(pattern: list[str], path: list[str]) -> None:
    expected = reference_matches(pattern, path)
    assert matches("/".join(pattern), "/".join(path)) is expected


# The sample's settings, with the lists of docs/spec.md's kind: `lib/` can't move the benchmarks
# but for `lib/core/` and `lib/key.rs`.
LISTED = replace(
    read_settings(SAMPLE),
    unaffected=("docs/**", "lib/**"),
    affected=("lib/core/**", "lib/key.rs"),
)
# The files on disk, of which each pattern of `affected` matches one.
PRESENT = ("lib/core/a", "lib/key.rs")

# Each case: its id, the lists where they are not `LISTED`'s, the files changed, the files on
# disk, and the answer.
Lists = tuple[tuple[str, ...], tuple[str, ...]]
ANSWERS: list[tuple[str, Lists | None, tuple[str, ...], tuple[str, ...], Answer]] = [
    ("a file in neither list", None, ("src/a.rs",), PRESENT, Answer(1, ("src/a.rs",), ())),
    ("a file under docs", None, ("docs/a.md",), PRESENT, Answer(1, (), ())),
    ("a file under lib", None, ("lib/x.rs",), PRESENT, Answer(1, (), ())),
    ("a file under lib/core", None, ("lib/core/b",), PRESENT, Answer(1, ("lib/core/b",), ())),
    ("lib/key.rs", None, ("lib/key.rs",), PRESENT, Answer(1, ("lib/key.rs",), ())),
    (
        "three of five",
        None,
        ("docs/a.md", "lib/core/b", "lib/key.rs", "lib/x.rs", "src/a.rs"),
        PRESENT,
        Answer(5, ("lib/core/b", "lib/key.rs", "src/a.rs"), ()),
    ),
    # with no `unaffected` every file moves, one under docs among them
    (
        "no lists",
        ((), ()),
        ("docs/a.md", "src/a.rs"),
        PRESENT,
        Answer(2, ("docs/a.md", "src/a.rs"), ()),
    ),
    # `unaffected = []`, beside the `affected` it allows, is the same
    (
        "unaffected empty",
        ((), ("lib/core/**", "lib/key.rs")),
        ("docs/a.md", "src/a.rs"),
        PRESENT,
        Answer(2, ("docs/a.md", "src/a.rs"), ()),
    ),
    ("no file changed", None, (), PRESENT, Answer(0, (), ())),
    # a stale pattern is found though no file changed, so that its warning is given
    ("no file changed, lib/key.rs not on disk", None, (), ("lib/core/a",), Answer(0, (), (1,))),
    # a file that `affected` alone matches, under no pattern of `unaffected`
    (
        "affected alone matches",
        (("docs/**",), ("lib/core/**", "lib/key.rs")),
        ("lib/core/b",),
        PRESENT,
        Answer(1, ("lib/core/b",), ()),
    ),
    # a pattern of `affected` that matches no file on disk is stale, by its place, whatever changed
    ("lib/key.rs not on disk", None, ("docs/a.md",), ("lib/core/a",), Answer(1, (), (1,))),
    ("neither on disk", None, ("docs/a.md",), (), Answer(1, (), (0, 1))),
    # a file removed is among the files changed and not on disk: it moves, and its pattern is stale
    (
        "lib/key.rs removed",
        None,
        ("lib/key.rs",),
        ("lib/core/a",),
        Answer(1, ("lib/key.rs",), (1,)),
    ),
    # `docs/**`, of `unaffected`, matches no file on disk, and is not stale
    (
        "unaffected matches no file",
        None,
        ("lib/x.rs",),
        ("lib/core/a", "lib/key.rs"),
        Answer(1, (), ()),
    ),
]


@pytest.mark.parametrize(
    ("lists", "changed", "present", "expected"),
    [case[1:] for case in ANSWERS],
    ids=[case[0] for case in ANSWERS],
)
def test_answer(
    lists: Lists | None,
    changed: tuple[str, ...],
    present: tuple[str, ...],
    expected: Answer,
) -> None:
    given = LISTED if lists is None else replace(LISTED, unaffected=lists[0], affected=lists[1])
    assert answer(given, Changes(changed, present)) == expected


# Each case: the answer, `REF`, and the whole text (docs/spec.md, "Whether a run is needed": the
# first of the table's rows that holds).
ANSWER_TEXTS: list[tuple[Answer, str, str]] = [
    (Answer(0, (), ()), "main", "the benchmarks are not needed: no file changed since main\n"),
    # the `REF` given, whatever it is
    (
        Answer(0, (), ()),
        "v0.5.0",
        "the benchmarks are not needed: no file changed since v0.5.0\n",
    ),
    # nothing changed, before a stale pattern
    (Answer(0, (), (0,)), "main", "the benchmarks are not needed: no file changed since main\n"),
    (
        Answer(3, (), ()),
        "main",
        "the benchmarks are not needed: of the files changed, 0 of 3 may move them\n",
    ),
    (
        Answer(3, (), (1,)),
        "main",
        "the benchmarks are needed: a pattern of affected matches no file\n",
    ),
    (
        Answer(3, ("a/b", "c"), ()),
        "main",
        "the benchmarks are needed: of the files changed, 2 of 3 may move them\n  a/b\n  c\n",
    ),
    # a file that may move them, before a stale pattern
    (
        Answer(1, ("c",), (0,)),
        "main",
        "the benchmarks are needed: of the files changed, 1 of 1 may move them\n  c\n",
    ),
    # a line break in a path printed as it is, neither escaped nor taken out
    (
        Answer(2, ("a\nb", "c"), ()),
        "main",
        "the benchmarks are needed: of the files changed, 2 of 2 may move them\n  a\nb\n  c\n",
    ),
]


@pytest.mark.parametrize(("given", "since", "expected"), ANSWER_TEXTS)
def test_answer_text(given: Answer, since: str, expected: str) -> None:
    assert answer_text(given, since) == expected


def test_stale_warnings() -> None:
    # docs/spec.md, "Whether a run is needed": each stale pattern, in the settings' order, by its
    # place counting from 0
    given = replace(LISTED, affected=("lib/core/**", "lib/key.rs", "src/*.rs"))
    assert stale_warnings(given, Answer(1, (), (0, 2))) == [
        "affected[0] matches no file: lib/core/**",
        "affected[2] matches no file: src/*.rs",
    ]


def test_no_stale_warnings() -> None:
    assert stale_warnings(LISTED, Answer(1, (), ())) == []
