"""Tests of `needed`, from `docs/spec.md`, "Whether a run is needed"."""

import os
import shutil
import sys
from dataclasses import replace
from fnmatch import fnmatchcase
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support import SAMPLE, git, git_repository, work_files

from perfhistory.errors import PerfhistoryError
from perfhistory.needed import (
    Answer,
    Changes,
    answer,
    answer_text,
    matches,
    read_changes,
    stale_warnings,
)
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


# read_changes (docs/spec.md, "Whether a run is needed": the files changed, a directory that is one
# path, a path, and the errors)


def write(root: Path, path: str, text: str = "text\n") -> None:
    """Writes the file at `path` below `root`, and the directories it is in."""
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


def repository(tmp_path: Path, *paths: str, name: str = "repository") -> Path:
    """A repository `name` whose first commit, on `main`, holds a file at each of `paths`."""
    directory = tmp_path / name
    for path in paths:
        write(directory, path)
    return git_repository(tmp_path, name)


def commit(root: Path, message: str = "more") -> None:
    """Commits every change of the work tree."""
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "--allow-empty", "--message", message)


def test_read_changes_of_each_kind(tmp_path: Path) -> None:
    root = repository(
        tmp_path, "m_commit", "s_staged", "u_unstaged", "r_removed", "d_deleted", "c_cached"
    )
    write(root, "o_old")
    write(root, "k_same")
    links = sys.platform != "win32"
    if links:
        # a link to no file, as into a directory that a build makes, which is on disk
        os.symlink("missing", root / "l_link")
    commit(root)
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "m_commit", "changed\n")
    write(root, "n_added")
    git(root, "rm", "--quiet", "r_removed")
    commit(root)
    write(root, "s_staged", "changed\n")
    write(root, "t_new_staged")
    git(root, "add", "s_staged", "t_new_staged")
    write(root, "u_unstaged", "changed\n")
    # new, in a new directory, and first in the sorted order though git lists it last
    write(root, "a_dir/untracked")
    (root / "d_deleted").unlink()
    git(root, "rm", "--quiet", "--cached", "c_cached")
    git(root, "mv", "o_old", "b_renamed")
    # git's diff lists `c_cached` and its list of the files not tracked lists it again; the lists
    # put together and not sorted would put `a_dir/untracked` last
    assert read_changes(root, "main") == Changes(
        changed=(
            "a_dir/untracked",
            "b_renamed",
            "c_cached",
            "d_deleted",
            "m_commit",
            "n_added",
            "o_old",
            "r_removed",
            "s_staged",
            "t_new_staged",
            "u_unstaged",
        ),
        present=(
            "a_dir/untracked",
            "b_renamed",
            "c_cached",
            "k_same",
            *(["l_link"] if links else []),
            "m_commit",
            "n_added",
            "s_staged",
            "t_new_staged",
            "u_unstaged",
        ),
    )


def test_read_changes_in_a_merge_stopped_at_its_conflict(tmp_path: Path) -> None:
    root = repository(tmp_path, "a", "b")
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "a", "work\n")
    commit(root)
    git(root, "switch", "--quiet", "main")
    write(root, "a", "main\n")
    commit(root)
    git(root, "switch", "--quiet", "work")
    git(root, "merge", "--quiet", "main", fails=True)
    # git's list of the files in the index has `a` three times, one for each side of the conflict
    assert read_changes(root, "main") == Changes(changed=("a",), present=("a", "b"))


def test_read_changes_of_a_file_changed_back(tmp_path: Path) -> None:
    root = repository(tmp_path, "a")
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "a", "changed\n")
    commit(root)
    # as it was at the merge base, on disk, and not staged
    write(root, "a")
    assert read_changes(root, "main") == Changes(changed=(), present=("a",))


def test_read_changes_of_ignored_files(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    write(root, ".gitignore", "*.log\n")
    # never tracked, since the first commit adds what `.gitignore` does not ignore: an ignored file
    # written again, below
    write(root, "old.log")
    root = git_repository(tmp_path)
    write(root, "kept.log")
    git(root, "add", "--force", "kept.log")
    commit(root)
    write(root, "old.log", "changed\n")
    write(root, "new.log")
    write(root, "kept.log", "changed\n")
    assert read_changes(root, "main") == Changes(
        changed=("kept.log",), present=(".gitignore", "kept.log")
    )


def test_read_changes_after_ref_moved_on(tmp_path: Path) -> None:
    root = repository(tmp_path, "m", "w")
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "w", "work\n")
    commit(root)
    git(root, "switch", "--quiet", "main")
    write(root, "m", "main\n")
    commit(root)
    git(root, "switch", "--quiet", "work")
    # what `main` gained since `work` began is not among them
    assert read_changes(root, "main") == Changes(changed=("w",), present=("m", "w"))
    git(root, "switch", "--quiet", "main")
    git(root, "merge", "--quiet", "--no-ff", "--message", "merge", "work")
    assert read_changes(root, "main") == Changes(changed=(), present=("m", "w"))
    assert read_changes(root, "HEAD^1") == Changes(changed=("w",), present=("m", "w"))


def test_read_changes_takes_each_form_of_ref(tmp_path: Path) -> None:
    root = repository(tmp_path, "a", "b")
    git(root, "tag", "--annotate", "--message", "a tag", "start")
    full = git(root, "rev-parse", "HEAD").strip()
    short = git(root, "rev-parse", "--short", "HEAD").strip()
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "a", "changed\n")
    commit(root)
    write(root, "b", "changed\n")
    expected = Changes(changed=("a", "b"), present=("a", "b"))
    assert short != full
    for ref in ("main", "start", full, short, "HEAD~1"):
        assert read_changes(root, ref) == expected, ref


def test_read_changes_takes_a_ref_that_starts_with_a_dash(tmp_path: Path) -> None:
    # a branch `-x`, which `git branch` refuses and `git update-ref` makes, names a commit, so it is
    # a `REF` as any other and not an option of git's (docs/spec.md, "Whether a run is needed")
    root = repository(tmp_path, "a", "b")
    git(root, "update-ref", "refs/heads/-x", "main")
    git(root, "switch", "--quiet", "--create", "work")
    write(root, "a", "changed\n")
    commit(root)
    expected = Changes(changed=("a",), present=("a", "b"))
    assert read_changes(root, "main") == expected
    assert read_changes(root, "-x") == expected


# The name of `bench_repository`'s directory: it ends with a space, which a top taken from git's
# output with `strip` loses, but on Windows, which drops a space at a name's end; and on Linux it
# has a byte that is not UTF-8, which a top decoded as UTF-8 does not name.
BENCH_NAME = {"linux": os.fsdecode(b"repository \xff "), "win32": "repository"}.get(
    sys.platform, "repository "
)
# The name of its root's directory: it starts with a space, which a prefix taken from git's output
# with `strip` loses, and on Linux has a byte that is not UTF-8, which a prefix made a path with
# `os.fsdecode`, as the top is, writes otherwise than the paths of git's lists.
BENCH = os.fsdecode(b" bench\xff") if sys.platform == "linux" else " bench"


def bench_repository(tmp_path: Path) -> Path:
    """A repository whose root is the directory `BENCH`: `x` in it, `lib/a` and `top` committed,
    each then changed, and `lib/new` not tracked."""
    top = repository(tmp_path, f"{BENCH}/x", "lib/a", "top", name=BENCH_NAME)
    for path in (f"{BENCH}/x", "lib/a", "top"):
        write(top, path, "changed\n")
    write(top, "lib/new")
    return top


# What `read_changes` gives of `bench_repository`.
BENCH_CHANGES = Changes(
    changed=("../lib/a", "../lib/new", "../top", "x"),
    present=("../lib/a", "../lib/new", "../top", "x"),
)


def test_read_changes_of_a_root_below_the_top(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    top = bench_repository(tmp_path)
    monkeypatch.chdir(top / BENCH)
    assert read_changes(top / BENCH, "main") == BENCH_CHANGES
    # git's own setting that makes its diff's paths relative to the directory it runs in
    git(top, "config", "diff.relative", "true")
    assert read_changes(top / BENCH, "main") == BENCH_CHANGES
    # nothing depends on the current directory
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert read_changes(top / BENCH, "main") == BENCH_CHANGES
    # nor on a current directory that was removed, but on Windows, which cannot remove it
    if sys.platform != "win32":
        elsewhere.rmdir()
        assert read_changes(top / BENCH, "main") == BENCH_CHANGES


# Names that git quotes in a list without `-z`, or that a list split at line breaks would cut; but
# on Windows, which refuses a `"` and a line feed in a name.
NAMES = ["a b", "ü", *([] if sys.platform == "win32" else ['q"', "l\nf"])]


def test_read_changes_of_names(tmp_path: Path) -> None:
    # each name committed and then changed, under `t/`, and new and not tracked, under `u/`
    root = tmp_path / "repository"
    (root / "t").mkdir(parents=True)
    names = [os.fsencode(name) for name in NAMES]
    texts = list(NAMES)
    if sys.platform == "linux":
        # a byte that is not UTF-8, which macOS refuses in a name
        names.append(b"\xff")
        texts.append("\\xff")
    for name in names:
        with open(os.path.join(os.fsencode(root / "t"), name), "wb") as file:
            file.write(b"text\n")
    git_repository(tmp_path)
    (root / "u").mkdir()
    for directory in (b"t", b"u"):
        for name in names:
            with open(os.path.join(os.fsencode(root), directory, name), "wb") as file:
                file.write(b"changed\n")
    paths = tuple(sorted(f"{directory}/{text}" for directory in "tu" for text in texts))
    assert read_changes(root, "main") == Changes(changed=paths, present=paths)


def test_read_changes_of_directories_that_are_one_path(tmp_path: Path) -> None:
    source = repository(tmp_path, "file")
    root = tmp_path / "top"
    write(root, "a")
    root = git_repository(tmp_path, "top")
    for name in ("vendor/sub", "vendor/same", "vendor/new", "vendor/moved"):
        git(
            root,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "--quiet",
            "add",
            str(source),
            name,
        )
    commit(root)
    # a file that the submodule's own repository tracks, changed
    write(root, "vendor/sub/file", "changed\n")
    # a file that the submodule's own repository does not track, which git's diff passes over
    # unless it is told not to ignore submodules
    write(root, "vendor/new/untracked")
    # a commit of the submodule's own, with its work tree clean and the top's index as it was
    git(root / "vendor/moved", "commit", "--quiet", "--allow-empty", "--message", "moved")
    # a repository inside this one that git does not track, with a commit of its own
    nest = root / "nest"
    write(nest, "inner")
    git_repository(root, "nest")
    assert read_changes(root, "main") == Changes(
        changed=("nest", "vendor/moved", "vendor/new", "vendor/sub"),
        present=(
            ".gitmodules",
            "a",
            "nest",
            "vendor/moved",
            "vendor/new",
            "vendor/same",
            "vendor/sub",
        ),
    )


def test_read_changes_in_a_hooks_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    top = bench_repository(tmp_path)
    monkeypatch.chdir(top / BENCH)
    # git gives a hook these: with `GIT_DIR`, git takes the directory it runs in for the top, and
    # with `GIT_WORK_TREE` the directory it names; git itself does not read `GIT_PREFIX`
    monkeypatch.setenv("GIT_DIR", str(top / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(top / BENCH))
    monkeypatch.setenv("GIT_PREFIX", "")
    assert read_changes(top / BENCH, "main") == BENCH_CHANGES
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    monkeypatch.delenv("GIT_PREFIX")
    # the index of a commit being made, which a hook is given, and which is kept
    write(top, ".gitignore", "ign\n")
    write(top, "ign")
    shutil.copyfile(top / ".git/index", top / ".git/other-index")
    other = {"GIT_INDEX_FILE": str(top / ".git/other-index")}
    git(top, "add", "--force", "ign", env=other)
    without = Changes(
        changed=("../.gitignore", *BENCH_CHANGES.changed),
        present=("../.gitignore", *BENCH_CHANGES.present),
    )
    assert read_changes(top / BENCH, "main") == without
    monkeypatch.setenv("GIT_INDEX_FILE", other["GIT_INDEX_FILE"])
    assert read_changes(top / BENCH, "main") == Changes(
        changed=("../.gitignore", "../ign", *BENCH_CHANGES.changed),
        present=("../.gitignore", "../ign", *BENCH_CHANGES.present),
    )


def test_read_changes_of_nothing_changed(tmp_path: Path) -> None:
    root = repository(tmp_path, "a")
    assert read_changes(root, "main") == Changes(changed=(), present=("a",))
    # a file whose time alone changed, which git lists unless it refreshes its index first
    git(root, "config", "diff.autoRefreshIndex", "false")
    os.utime(root / "a", (1_000_000_000, 1_000_000_000))
    assert read_changes(root, "main") == Changes(changed=(), present=("a",))


def assert_error(root: Path, since: str, message: str) -> None:
    """Checks that `read_changes` raises `message` and writes nothing under `root`."""
    before = work_files(root)
    with pytest.raises(PerfhistoryError) as error:
        read_changes(root, since)
    assert str(error.value) == message
    assert work_files(root) == before


def test_read_changes_in_no_repository(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    write(plain, "a")
    assert_error(plain, "main", "the command git rev-parse --show-toplevel failed: status 128")


def test_read_changes_with_no_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = repository(tmp_path, "a")
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert_error(
        root, "main", "the command git rev-parse --show-toplevel failed: No such file or directory"
    )


@pytest.mark.parametrize("since", ["nope", "", "-x", "^main", "HEAD:a"])
def test_read_changes_of_no_commit(
    since: str, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    root = repository(tmp_path, "a")
    write(root, "a", "changed\n")
    capfd.readouterr()
    assert_error(root, since, f"git has no commit {since}")
    if since == "nope":
        assert capfd.readouterr().err == ""


def test_read_changes_with_no_commit_in_common(tmp_path: Path) -> None:
    root = repository(tmp_path, "a")
    git(root, "switch", "--quiet", "--orphan", "lone")
    write(root, "b")
    commit(root, "lone")
    git(root, "switch", "--quiet", "main")
    assert_error(root, "lone", "git has no commit that lone and HEAD share")


@pytest.mark.parametrize(
    ("since", "message"),
    [
        ("main", "git has no commit that main and HEAD share"),
        # a `REF` that names no commit as well: its error comes first
        ("nope", "git has no commit nope"),
    ],
)
def test_read_changes_on_a_branch_with_no_commit(since: str, message: str, tmp_path: Path) -> None:
    root = repository(tmp_path, "a")
    git(root, "switch", "--quiet", "--orphan", "new")
    write(root, "b")
    assert_error(root, since, message)


def test_read_changes_when_git_cannot_diff(tmp_path: Path) -> None:
    root = repository(tmp_path, "a")
    write(root, ".gitattributes", "a filter=x\n")
    commit(root, "filter")
    git(root, "config", "filter.x.clean", str(tmp_path / "missing"))
    git(root, "config", "filter.x.required", "true")
    write(root, "a", "changed\n")
    assert_error(root, "main", "the command git diff failed: status 128")


# A program `git` that writes a line to standard error and exits 3 where each of its words is
# among its arguments, and otherwise runs the real git, `{real}`, with them.
FAKE_GIT = """#!{python}
import os, sys
if all(word in sys.argv[1:] for word in {words!r}):
    sys.stderr.write("fake git: no\\n")
    sys.exit(3)
os.execv({real!r}, [{real!r}, *sys.argv[1:]])
"""


@pytest.mark.skipif(sys.platform == "win32", reason="a script with a `#!` line is no program")
@pytest.mark.parametrize(
    ("words", "orphan", "since", "message", "err"),
    [
        (
            ["ls-files"],
            False,
            "main",
            "the command git ls-files failed: status 3",
            "fake git: no\n",
        ),
        (
            ["ls-files", "--cached"],
            False,
            "main",
            "the command git ls-files failed: status 3",
            "fake git: no\n",
        ),
        # the second command of the root, after `--show-toplevel` ran: the error names the one
        # that failed
        (
            ["--show-prefix"],
            False,
            "main",
            "the command git rev-parse --show-prefix failed: status 3",
            "fake git: no\n",
        ),
        # a `REF` that names no commit as well: its error comes first, and `ls-files` never runs
        (["ls-files"], False, "nope", "git has no commit nope", ""),
        # a `HEAD` with no commit as well: its error comes first, and `ls-files` never runs;
        # git's own `merge-base` writes its message, whose wording is git's, so `err` is None
        (["ls-files"], True, "main", "git has no commit that main and HEAD share", None),
    ],
    ids=["ls-files", "cached", "show-prefix", "no-ref", "no-head"],
)
def test_read_changes_when_a_command_of_git_fails(
    words: list[str],
    orphan: bool,
    since: str,
    message: str,
    err: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    root = repository(tmp_path, "a")
    if orphan:
        git(root, "switch", "--quiet", "--orphan", "new")
    write(root, "a", "changed\n")
    real = shutil.which("git")
    assert real is not None
    fake = tmp_path / "bin/git"
    write(tmp_path, "bin/git", FAKE_GIT.format(python=sys.executable, words=words, real=real))
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")
    capfd.readouterr()
    assert_error(root, since, message)
    # git's own messages go to standard error, as git wrote them
    written = capfd.readouterr().err
    if err is None:
        assert "fake git: no" not in written
    else:
        assert written == err
