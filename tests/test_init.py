"""Tests of `init`, from `docs/spec.md`, "Starting a project", and `tests/sample/`."""

import shutil
from importlib.resources import files as resources
from pathlib import Path

import pytest
from support import SAMPLE_ROOT

from perfhistory.cli import main
from perfhistory.errors import PerfhistoryError
from perfhistory.history import load_history
from perfhistory.init import init
from perfhistory.page import fill_page
from perfhistory.settings import load_settings

SPEC = Path(__file__).parent.parent / "docs/spec.md"

TEMPLATES = resources("perfhistory") / "templates"
PAGE_TEMPLATE = (TEMPLATES / "page.md").read_bytes()
SETTINGS_TEMPLATE = (TEMPLATES / "perfhistory.toml").read_text(encoding="utf-8")
NEXT_TEMPLATE = (TEMPLATES / "next.txt").read_text(encoding="utf-8")

DEFAULT_PAGE = "docs/dev/benchmarks/README.md"

PAGE_ERROR = "--page must be a path below the root, with / between its parts"


def settings_for(page: str) -> bytes:
    """The bytes of `perfhistory.toml` as `init` writes it for the page `page`."""
    return SETTINGS_TEMPLATE.replace("{page}", page).encode("utf-8")


def next_lines(page: str) -> list[str]:
    """The lines of `templates/next.txt`, each `{page}` replaced by `page`."""
    return NEXT_TEMPLATE.replace("{page}", page).splitlines()


def tree(root: Path) -> dict[str, bytes]:
    """Every file under the root, by its path relative to it."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def spec_block(intro: str, fence: str) -> bytes:
    """The text of the first fenced block `fence` after the first line of `docs/spec.md` that
    starts with `intro`, each of its lines ending with `\\n`."""
    lines = SPEC.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(intro))
    opening = next(i for i in range(start + 1, len(lines)) if lines[i] == fence)
    closing = next(i for i in range(opening + 1, len(lines)) if lines[i] == "```")
    return "".join(f"{line}\n" for line in lines[opening + 1 : closing]).encode("utf-8")


@pytest.mark.parametrize(
    ("name", "intro", "fence"),
    [
        ("perfhistory.toml", "`templates/perfhistory.toml` is", "```toml"),
        ("page.md", "`templates/page.md`:", "```markdown"),
        ("next.txt", "`templates/next.txt`:", "```text"),
    ],
)
def test_the_templates_are_the_specifications(name: str, intro: str, fence: str) -> None:
    assert (TEMPLATES / name).read_bytes() == spec_block(intro, fence)


def test_the_settings_template_names_the_lists() -> None:
    # docs/spec.md, "`init`": after the line of `noise`, the lines of `witness`, `unaffected` and
    # `affected`, byte for byte, with nothing between the line of `explorer` and the first run but
    # the line of `noise` and these three
    explorer = (
        '# explorer = "target/benchmarks/index.html"   # written by perfhistory explorer;'
        " not committed\n"
    )
    noise = (
        "# noise = { time_ns = 3 }       # how far a metric differs between two runs of the same"
        " code, in percent; default none\n"
    )
    lists = (
        '# witness = { time_ns = "instructions" }   # compare marks a time that moved where its'
        " count of instructions did not; default none\n"
        '# unaffected = ["docs/**"]      # the files that can\'t move the benchmarks, for'
        " perfhistory needed; default none\n"
        '# affected = ["docs/inputs/**"] # the files of unaffected that can; default none\n'
    )
    assert explorer + noise + lists + "\n[[run]]" in SETTINGS_TEMPLATE


def test_in_an_empty_directory(tmp_path: Path) -> None:
    assert init(tmp_path) == [
        "wrote perfhistory.toml",
        f"wrote {DEFAULT_PAGE}",
        *next_lines(DEFAULT_PAGE),
    ]
    assert tree(tmp_path) == {
        "perfhistory.toml": settings_for(DEFAULT_PAGE),
        DEFAULT_PAGE: PAGE_TEMPLATE,
    }


def test_page_option(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    page = "docs/benchmarks.md"
    assert init(root, page) == [
        "wrote perfhistory.toml",
        f"wrote {page}",
        *next_lines(page),
    ]
    assert tree(root) == {"perfhistory.toml": settings_for(page), page: PAGE_TEMPLATE}
    settings = load_settings(root)
    assert (settings.page, settings.history) == (page, "docs/history.csv")
    # a page already there is kept
    kept = tmp_path / "kept"
    (kept / "docs").mkdir(parents=True)
    (kept / page).write_bytes(b"# Our benchmarks\n")
    assert init(kept, page)[:2] == ["wrote perfhistory.toml", f"kept {page}"]
    assert (kept / page).read_bytes() == b"# Our benchmarks\n"
    # a --page that is not below the root, which the parser refuses
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    for text in (
        "/x",
        "a\\b",
        "C:/x",
        "../x",
        "docs/../x",
        'a"b',
        "",
        # a control character, which `page = "{page}"` can't hold, but for the tab, which is
        # refused with them
        "docs/a\nb.md",
        "docs/a\tb.md",
        "docs/a\x00b.md",
        "docs/a\x1fb.md",
        "docs/a\x7fb.md",
    ):
        capsys.readouterr()
        assert main(["init", "--page", text]) == 2, text
        captured = capsys.readouterr()
        assert captured.err.endswith(f"error: {PAGE_ERROR}\n"), text
        assert captured.out == "", text
        assert list(empty.iterdir()) == [], text
    # a --page whose perfhistory.toml would not load: the settings' problem
    for text, problem in (
        ("perfhistory.toml", "page is the same path as perfhistory.toml"),
        ("docs/history.csv", "history is the same path as page"),
        # the history beside the page is inside it, and is looked at before images, which is too
        ("docs/", "history is inside page"),
        # the root itself is not a file (docs/spec.md, "The rules")
        (".", "page must be a path below the root"),
        ("./", "page must be a path below the root"),
        # images beside the page, docs/images, is the page itself
        ("docs/images", "images is the same path as page"),
        # the page's own fault, inside perfhistory.toml, before images beside it is
        ("perfhistory.toml/benchmarks.md", "page is inside perfhistory.toml"),
    ):
        capsys.readouterr()
        assert main(["init", "--page", text]) == 2, text
        captured = capsys.readouterr()
        assert captured.err.endswith(f"error: --page {text} can't be the page: {problem}\n"), text
        assert captured.out == "", text
        assert list(empty.iterdir()) == [], text
    # through the command: the last character that is not a control character, and the first
    # after them, and a capital letter
    for text in ("docs/a b.md", "docs/a~b.md", "docs/a\x80b.md", "docs/X.md"):
        fresh = tmp_path / "fresh"
        capsys.readouterr()
        assert main(["--root", str(fresh), "init", "--page", text]) == 0, text
        lines = ["wrote perfhistory.toml", f"wrote {text}", *next_lines(text)]
        assert capsys.readouterr().out == "".join(f"{line}\n" for line in lines), text
        assert tree(fresh) == {"perfhistory.toml": settings_for(text), text: PAGE_TEMPLATE}, text
        assert load_settings(fresh).page == text
        shutil.rmtree(fresh)


def test_a_path_that_is_not_a_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # the page a directory: from --page, from perfhistory.toml, and the root itself
    root = tmp_path / "project"
    (root / "docs").mkdir(parents=True)
    for page in ("docs", "."):
        with pytest.raises(PerfhistoryError) as error:
            init(root, page)
        assert str(error.value) == f"{page} is not a file"
        assert tree(root) == {}
    (root / "perfhistory.toml").write_bytes(settings_for("docs"))
    with pytest.raises(PerfhistoryError) as error:
        init(root)
    assert str(error.value) == "docs is not a file"
    assert tree(root) == {"perfhistory.toml": settings_for("docs")}
    # perfhistory.toml a directory, found before the page and before it is loaded
    other = tmp_path / "other"
    (other / "perfhistory.toml").mkdir(parents=True)
    (other / "docs").mkdir()
    for page in (None, "docs"):
        with pytest.raises(PerfhistoryError) as error:
            init(other, page)
        assert str(error.value) == "perfhistory.toml is not a file"
        assert tree(other) == {}
    # through the command
    monkeypatch.chdir(root)
    capsys.readouterr()
    assert main(["init", "--page", "docs"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "error: docs is not a file\n")


def test_existing_files_are_kept(tmp_path: Path) -> None:
    settings = (SAMPLE_ROOT / "perfhistory.toml").read_bytes()
    root = tmp_path / "project"
    root.mkdir()
    (root / "perfhistory.toml").write_bytes(settings)
    # the page that perfhistory.toml names
    page = "docs/benchmarks.md"
    assert init(root) == ["kept perfhistory.toml", f"wrote {page}", *next_lines(page)]
    assert tree(root) == {"perfhistory.toml": settings, page: PAGE_TEMPLATE}
    # both there
    assert init(root) == ["kept perfhistory.toml", f"kept {page}", *next_lines(page)]
    assert tree(root) == {"perfhistory.toml": settings, page: PAGE_TEMPLATE}
    # --page wins over the page that perfhistory.toml names
    other = "docs/other.md"
    assert init(root, other) == ["kept perfhistory.toml", f"wrote {other}", *next_lines(other)]
    assert tree(root) == {"perfhistory.toml": settings, page: PAGE_TEMPLATE, other: PAGE_TEMPLATE}
    # a perfhistory.toml that does not load, and no --page: its error, and nothing written
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "perfhistory.toml").write_bytes(b"page = 1\n")
    with pytest.raises(PerfhistoryError) as error:
        init(broken)
    assert str(error.value) == "perfhistory.toml: page must be a text"
    assert tree(broken) == {"perfhistory.toml": b"page = 1\n"}
    # with --page, it is not loaded
    assert init(broken, other) == ["kept perfhistory.toml", f"wrote {other}", *next_lines(other)]
    assert tree(broken) == {"perfhistory.toml": b"page = 1\n", other: PAGE_TEMPLATE}


def test_what_init_writes_is_a_project(tmp_path: Path) -> None:
    init(tmp_path)
    settings = load_settings(tmp_path)
    assert settings.history == "docs/dev/benchmarks/history.csv"
    (tmp_path / settings.history).write_text(
        "id,date,machine,entry,section,key,metric,value,low,high\n"
        "first,2026-11-27 10:00,box,The first entry,search,query/t4,time_ns,336,330,343\n",
        encoding="utf-8",
    )
    history = load_history(tmp_path, settings)
    assert fill_page(tmp_path, settings, history) is True
    entry = (
        "| Entry | Date | Machine | What changed |\n"
        "|---|---|---|---|\n"
        "| `first` | 2026-11-27 10:00 | box | The first entry |\n"
    )
    search = (
        "| Search | Time | 95% interval | Trend |\n"
        "|---|---:|---:|---|\n"
        "| threshold 4 | 336 ns | 330 ns–343 ns | ![trend](images/query-t4.time_ns.svg) |\n"
    )
    expected = PAGE_TEMPLATE.decode("utf-8")
    for region, text in (("entry", entry), ("search", search), ("entries", entry)):
        empty = f"<!-- perfhistory:begin {region} -->\n\n<!-- perfhistory:end {region} -->\n"
        filled = (
            f"<!-- perfhistory:begin {region} -->\n\n{text}\n<!-- perfhistory:end {region} -->\n"
        )
        assert expected.count(empty) == 1, region
        expected = expected.replace(empty, filled)
    assert (tmp_path / DEFAULT_PAGE).read_text(encoding="utf-8") == expected


def test_through_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a directory below a project's root: init writes into it, and looks no higher
    above = tmp_path / "above"
    shutil.copytree(SAMPLE_ROOT, above)
    before = tree(above)
    below = above / "new"
    below.mkdir()
    monkeypatch.chdir(below)
    lines = ["wrote perfhistory.toml", f"wrote {DEFAULT_PAGE}", *next_lines(DEFAULT_PAGE)]
    capsys.readouterr()
    assert main(["init"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "".join(f"{line}\n" for line in lines)
    assert captured.err == ""
    assert tree(below) == {
        "perfhistory.toml": settings_for(DEFAULT_PAGE),
        DEFAULT_PAGE: PAGE_TEMPLATE,
    }
    assert {k: v for k, v in tree(above).items() if not k.startswith("new/")} == before
    # --root names the directory to write into
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert main(["--root", "../../elsewhere", "init"]) == 0
    assert capsys.readouterr().out == "".join(f"{line}\n" for line in lines)
    assert tree(elsewhere) == tree(below)
    # a --root that is not there is made, with its parents
    assert main(["--root", "../../fresh/project", "init"]) == 0
    assert capsys.readouterr().out == "".join(f"{line}\n" for line in lines)
    assert tree(tmp_path / "fresh/project") == tree(below)
    # a --root that is there and is not a directory: its error, with the option's text
    (tmp_path / "a-file").write_bytes(b"")
    assert main(["--root", "../..//a-file", "init"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "error: ../..//a-file is not a directory\n")
    assert (tmp_path / "a-file").read_bytes() == b""
    # an error of the perfhistory.toml that is there is the command's
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "perfhistory.toml").write_bytes(b"page = 1\n")
    monkeypatch.chdir(broken)
    capsys.readouterr()
    assert main(["init"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "error: perfhistory.toml: page must be a text\n")
    assert tree(broken) == {"perfhistory.toml": b"page = 1\n"}
