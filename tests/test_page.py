"""Tests of `page`, from `docs/spec.md`, "The page", "Blocks" and "The image", and the sample."""

import os
from dataclasses import replace
from pathlib import Path

import pytest
from support import CHART, EXPECTED, SAMPLE_ROOT, files

from perfhistory import draw
from perfhistory.collect import Result, collect
from perfhistory.errors import PerfhistoryError
from perfhistory.history import Entry, History, load_history, record_entry
from perfhistory.page import check_page, entries_table, entry_table, fill, fill_page, run_block
from perfhistory.records import Metric
from perfhistory.settings import Settings, load_settings

PAGE = "docs/benchmarks.md"
BEFORE = (SAMPLE_ROOT / PAGE).read_text(encoding="utf-8")
AFTER = (EXPECTED / "benchmarks.md").read_text(encoding="utf-8")

WORDS_COMMAND = 'command = "python3 words.py"'
WORDS_LINE = "The small list has 1000 words."

BEGIN_SEARCH = "<!-- perfhistory:begin search -->"
END_SEARCH = "<!-- perfhistory:end search -->"
BEGIN_WORDS = "<!-- perfhistory:begin words -->"
END_WORDS = "<!-- perfhistory:end words -->"

# The text of the region `search` once filled from the entry `first`, its two marker lines
# apart.
SEARCH_TABLE = AFTER[AFTER.index(BEGIN_SEARCH) + len(BEGIN_SEARCH) : AFTER.index(END_SEARCH)]

ENTRIES_HEAD = "| Entry | Date | Machine | What changed |\n|---|---|---|---|\n"

# The regions `entry` and `entries`, unfilled, to put after the sample's page.
OWN_REGIONS = (
    "\n"
    "<!-- perfhistory:begin entry -->\n"
    "<!-- perfhistory:end entry -->\n"
    "\n"
    "<!-- perfhistory:begin entries -->\n"
    "<!-- perfhistory:end entries -->\n"
)


def page_file(root: Path) -> Path:
    """The sample's page."""
    return root / PAGE


def write_page(root: Path, text: str) -> None:
    """Writes the sample's page, its bytes as given."""
    page_file(root).write_bytes(text.encode("utf-8"))


def read_page(root: Path) -> bytes:
    """The bytes of the sample's page."""
    return page_file(root).read_bytes()


def change_settings(root: Path, old: str, new: str) -> Settings:
    """Changes the sample's `perfhistory.toml`, `old` found once in it, and loads it."""
    path = root / "perfhistory.toml"
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")
    return load_settings(root)


def set_block(root: Path, program: str) -> Settings:
    """Makes the block `words` run `program`, a Python program written to the root."""
    (root / "block.py").write_text(program, encoding="utf-8")
    return change_settings(root, WORDS_COMMAND, 'command = "python3 block.py"')


def record(root: Path, baseline: str, date: str, text: str) -> History:
    """Collects the sample for a baseline, records it on the machine `box`, and loads the history."""
    settings = load_settings(root)
    results = collect(root, settings, baseline, lambda _: None)
    record_entry(root, settings, Entry(baseline, date, "box", text, tuple(results)))
    return load_history(root, settings)


def first(root: Path) -> History:
    """The sample's history with its entry `first` (docs/spec.md, "A worked example")."""
    return record(root, "first", "2026-11-27 10:00", "The first entry")


def both(root: Path) -> History:
    """The history of the fixture `second`, once the entries `first` and `second` are recorded."""
    first(root)
    return record(root, "second", "2026-11-28 10:00", "Faster")


def fill_error(root: Path, history: History) -> str:
    """The message of the error that filling the page raises; the page is left as it was."""
    before = read_page(root) if page_file(root).exists() else None
    with pytest.raises(PerfhistoryError) as error:
        fill_page(root, load_settings(root), history)
    if before is not None:
        assert read_page(root) == before
    return str(error.value)


def test_filling_the_sample(sample: Path) -> None:
    history = first(sample)
    settings = load_settings(sample)
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == (EXPECTED / "benchmarks.md").read_bytes()
    # again, nothing changes, and nothing is written
    os.utime(page_file(sample), ns=(1_000_000_000, 1_000_000_000))
    assert fill_page(sample, settings, history) is False
    assert page_file(sample).stat().st_mtime_ns == 1_000_000_000
    assert read_page(sample) == (EXPECTED / "benchmarks.md").read_bytes()
    # with `write` false, on the page that is right: it would not change
    assert fill_page(sample, settings, history, write=False) is False
    assert page_file(sample).stat().st_mtime_ns == 1_000_000_000
    # with `write` false, on the page as it was before: it would change, and is not written
    write_page(sample, BEFORE)
    assert fill_page(sample, settings, history, write=False) is True
    assert read_page(sample) == BEFORE.encode("utf-8")
    assert list(sample.rglob("*.tmp")) == []


def test_fill_changes_only_the_regions(sample: Path) -> None:
    history = first(sample)
    # lines of the project's own: spaces at a line's end, a tab, near misses of a marker line,
    # one indented as a page shows a marker as an example, and empty lines; and a region with
    # stale text
    outside = [
        "# Benchmarks  ",
        "\tA line with a tab.",
        "  " + BEGIN_SEARCH,
        "<!-- perfhistory:begin search-->",
        "<!--  perfhistory:begin search -->",
        BEGIN_SEARCH + " ",
        "<!-- perfhistory:begin  -->",
        # characters that `str.splitlines` takes for line ends, and universal newlines do not
        "A form feed \x0c and a file separator \x1c.",
        "A next line \x85 here.",
        "A line separator   and a paragraph separator  .",
    ]
    page = (
        "\n".join(outside)
        + "\n"
        + BEGIN_SEARCH
        + "\nStale table.\n\n"
        + END_SEARCH
        + "\nRight after.\n"
        + BEGIN_WORDS
        + "\n"
        + END_WORDS
        + "\n\n\nTwo empty lines before.\n"
    )
    write_page(sample, page)
    assert fill_page(sample, load_settings(sample), history) is True
    expected = (
        "\n".join(outside)
        + "\n"
        + BEGIN_SEARCH
        + SEARCH_TABLE
        + END_SEARCH
        + "\nRight after.\n"
        + BEGIN_WORDS
        + "\n\n"
        + WORDS_LINE
        + "\n\n"
        + END_WORDS
        + "\n\n\nTwo empty lines before.\n"
    )
    assert read_page(sample) == expected.encode("utf-8")


def lines(*texts: str) -> str:
    """A page of these lines, each ending with `\\n`."""
    return "".join(text + "\n" for text in texts)


FILL_ERRORS = [
    pytest.param(
        lines(BEGIN_SEARCH, BEGIN_WORDS, END_WORDS, END_SEARCH),
        f"{PAGE}:1: the region search is not closed",
        id="unclosed-by-a-begin",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS),
        f"{PAGE}:1: the region search is not closed",
        id="unclosed-by-a-begin-of-its-own-id",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, "<!-- perfhistory:begin other -->", END_SEARCH),
        f"{PAGE}:1: the region search is not closed",
        id="unclosed-by-a-begin-of-an-unknown-id",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, "", BEGIN_WORDS, "Text."),
        f"{PAGE}:4: the region words is not closed",
        id="unclosed-at-the-end",
    ),
    pytest.param(
        lines("# Benchmarks", END_SEARCH, BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS),
        f"{PAGE}:2: no region search is open",
        id="an-end-with-none-open",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, "<!-- perfhistory:begin other -->"),
        f"{PAGE}:3: no table, block or chart has the id other",
        id="an-unknown-id",
    ),
    pytest.param(
        lines("<!-- perfhistory:begin Search -->", "<!-- perfhistory:end Search -->"),
        f"{PAGE}:1: no table, block or chart has the id Search",
        id="an-id-in-the-wrong-case",
    ),
    pytest.param(
        lines("<!-- perfhistory:begin inputs -->", "<!-- perfhistory:end inputs -->"),
        f"{PAGE}:1: the table inputs is hidden, and has no region",
        id="a-hidden-table",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, "<!-- perfhistory:begin inputs -->", END_SEARCH),
        f"{PAGE}:1: the region search is not closed",
        id="unclosed-by-a-begin-of-a-hidden-table",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS, "", BEGIN_SEARCH, END_SEARCH),
        f"{PAGE}:6: a second region for search",
        id="a-second-region",
    ),
    pytest.param(
        lines("# Benchmarks", BEGIN_WORDS, END_WORDS),
        f"{PAGE}: no region for search",
        id="a-table-with-no-region",
    ),
    pytest.param(
        lines("# Benchmarks", BEGIN_SEARCH, END_SEARCH),
        f"{PAGE}: no region for words",
        id="a-block-with-no-region",
    ),
    pytest.param(
        lines(
            BEGIN_SEARCH,
            END_SEARCH,
            BEGIN_WORDS,
            END_WORDS,
            "<!-- perfhistory:begin entry -->",
            "<!-- perfhistory:end entry -->",
            "<!-- perfhistory:begin entry -->",
            "<!-- perfhistory:end entry -->",
        ),
        f"{PAGE}:7: a second region for entry",
        id="a-second-region-entry",
    ),
    pytest.param(
        BEFORE + lines("", "```markdown", BEGIN_SEARCH, END_SEARCH, "```"),
        f"{PAGE}:19: a second region for search",
        id="a-region-in-a-fenced-block",
    ),
    pytest.param(
        None,
        f"{PAGE}: no such file; perfhistory init writes one",
        id="no-page-at-all",
    ),
]


@pytest.mark.parametrize(("page", "message"), FILL_ERRORS)
def test_fill_errors(sample: Path, page: str | None, message: str) -> None:
    history = first(sample)
    if page is None:
        page_file(sample).unlink()
    else:
        write_page(sample, page)
    assert fill_error(sample, history) == message
    if page is None:
        assert not page_file(sample).exists()


def test_a_page_with_crlf_line_ends(sample: Path) -> None:
    history = first(sample)
    settings = load_settings(sample)
    write_page(sample, BEFORE.replace("\n", "\r\n"))
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.encode("utf-8")
    # and with a lone `\r` for each line end
    write_page(sample, BEFORE.replace("\n", "\r"))
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.encode("utf-8")
    # the page without the `\n` of its last line is given one
    write_page(sample, BEFORE.removesuffix("\n"))
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.encode("utf-8")
    # a page whose regions are right changes when its bytes would: by its line ends alone, or
    # by the line end of its last line; with `write` false, it would change and is not written
    for filled in [AFTER.replace("\n", "\r\n"), AFTER.removesuffix("\n")]:
        write_page(sample, filled)
        assert fill_page(sample, settings, history, write=False) is True
        assert read_page(sample) == filled.encode("utf-8")
        assert fill_page(sample, settings, history) is True
        assert read_page(sample) == AFTER.encode("utf-8")
    # a block that prints `\r\n`, or a lone `\r`, gives the region of one that prints `\n`
    expected = AFTER.replace(WORDS_LINE, "a\nb").encode("utf-8")
    settings = set_block(sample, "")
    for program in [
        "import sys\nsys.stdout.buffer.write(b'a\\r\\nb\\r\\n')\n",
        "import sys\nsys.stdout.buffer.write(b'a\\rb\\r')\n",
        "import sys\nsys.stdout.buffer.write(b'a\\nb\\n')\n",
    ]:
        (sample / "block.py").write_text(program, encoding="utf-8")
        write_page(sample, BEFORE)
        assert fill_page(sample, settings, history) is True
        assert read_page(sample) == expected
    # and a line separator it prints is no line end
    program = "import sys\nsys.stdout.buffer.write('a\\u2028b\\n'.encode('utf-8'))\n"
    (sample / "block.py").write_text(program, encoding="utf-8")
    write_page(sample, BEFORE)
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.replace(WORDS_LINE, "a b").encode("utf-8")


# The text of the table `search` of the entry `first`, as `render_table` gives it.
TABLE_TEXT = SEARCH_TABLE.removeprefix("\n\n").removesuffix("\n")

ENTRY_ROW = "| `first` | 2026-11-27 10:00 | box | The first entry |\n"

FILL_CASES = [
    pytest.param(BEFORE, {}, AFTER, id="the-sample"),
    pytest.param(BEFORE, {"entry": ENTRIES_HEAD + ENTRY_ROW}, AFTER, id="an-own-region-it-lacks"),
    pytest.param(
        BEFORE + OWN_REGIONS,
        {"entry": ENTRIES_HEAD + ENTRY_ROW, "entries": ""},
        AFTER
        + lines(
            "",
            "<!-- perfhistory:begin entry -->",
            "",
            "| Entry | Date | Machine | What changed |",
            "|---|---|---|---|",
            ENTRY_ROW.removesuffix("\n"),
            "",
            "<!-- perfhistory:end entry -->",
            "",
            "<!-- perfhistory:begin entries -->",
            "",
            "<!-- perfhistory:end entries -->",
        ),
        id="the-own-regions-it-has",
    ),
]


@pytest.mark.parametrize(("page", "own", "expected"), FILL_CASES)
def test_fill(page: str, own: dict[str, str], expected: str) -> None:
    # each text as `render_table` and `run_block` give it: a table's with its last `\n`, and a
    # block's without
    texts = {"search": TABLE_TEXT, "words": WORDS_LINE}
    assert fill(page, PAGE, texts, own) == expected


# Each case: the page, the texts, the hidden tables' ids, and the error.
FILL_FAULTS = [
    pytest.param(
        lines("# Benchmarks"),
        {"b": "", "a": ""},
        (),
        "x.md: no region for b",
        id="no-region-in-the-order-of-the-texts",
    ),
    pytest.param(
        lines(BEGIN_SEARCH),
        {"search": ""},
        (),
        "x.md:1: the region search is not closed",
        id="the-page-named-as-given",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS),
        {"search": ""},
        (),
        "x.md:3: no table, block or chart has the id words",
        id="an-id-the-texts-lack",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS),
        {"search": ""},
        ("words",),
        "x.md:3: the table words is hidden, and has no region",
        id="an-id-given-as-hidden",
    ),
]


@pytest.mark.parametrize(("page", "texts", "hidden", "message"), FILL_FAULTS)
def test_fill_faults(
    page: str, texts: dict[str, str], hidden: tuple[str, ...], message: str
) -> None:
    with pytest.raises(PerfhistoryError) as error:
        fill(page, "x.md", texts, {}, hidden)
    assert str(error.value) == message


def test_the_first_error_is_reported(sample: Path) -> None:
    history = first(sample)
    # the region search, which is not closed at the page's end either
    write_page(sample, lines(BEGIN_SEARCH, END_WORDS))
    assert fill_error(sample, history) == f"{PAGE}:2: no region words is open"
    # the table before the block
    write_page(sample, lines("# Benchmarks"))
    assert fill_error(sample, history) == f"{PAGE}: no region for search"


def with_text_instructions(history: History) -> History:
    """The history with `instructions` of `query/t4/small` in its latest entry made a text."""
    *older, latest = history.entries
    results = tuple(
        Result(r.section, r.key, {**r.metrics, "instructions": Metric("many")})
        if r.key == "query/t4/small"
        else r
        for r in latest.results
    )
    return History((*older, replace(latest, results=results)))


TABLE_ERROR = "query/t4/small: instructions is text, and the column Instructions is count"


def test_the_order_of_the_errors(sample: Path) -> None:
    # `docs/spec.md`, "The page": the page's errors, then the tables', then the blocks'
    history = first(sample)
    texts = with_text_instructions(history)
    [entry] = texts.entries
    unclosed = lines(BEGIN_SEARCH, BEGIN_WORDS, END_WORDS)
    # the page before the tables, from both
    write_page(sample, unclosed)
    assert fill_error(sample, texts) == f"{PAGE}:1: the region search is not closed"
    with pytest.raises(PerfhistoryError) as error:
        check_page(sample, load_settings(sample), entry.results)
    assert str(error.value) == f"{PAGE}:1: the region search is not closed"
    # the page before the blocks, which do not run
    set_block(sample, "import pathlib\npathlib.Path('ran').touch()\nraise SystemExit(2)\n")
    write_page(sample, lines(BEGIN_SEARCH, END_SEARCH))
    assert fill_error(sample, history) == f"{PAGE}: no region for words"
    assert not (sample / "ran").exists()
    # the tables before the blocks
    write_page(sample, BEFORE)
    assert fill_error(sample, texts) == TABLE_ERROR
    assert not (sample / "ran").exists()
    # and the block's error, once the page and the tables are right
    assert fill_error(sample, history) == "the block words failed: status 2"


def test_check_page(sample: Path) -> None:
    settings = load_settings(sample)
    results = collect(sample, settings, "first", lambda _: None)
    before = files(sample)
    check_page(sample, settings, results)
    assert files(sample) == before
    # a region removed
    write_page(sample, BEFORE.replace(BEGIN_WORDS, "").replace(END_WORDS, ""))
    with pytest.raises(PerfhistoryError) as error:
        check_page(sample, settings, results)
    assert str(error.value) == f"{PAGE}: no region for words"
    write_page(sample, BEFORE)
    # a text under the column Peak, which has no format, is no error; under Instructions, whose
    # format is `count`, it is the error of `docs/spec.md`, "Formats"
    [small, *rest] = results
    peak = {**small.metrics, "peak_bytes": Metric("big")}
    check_page(sample, settings, [Result(small.section, small.key, peak), *rest])
    counts = {**small.metrics, "instructions": Metric("many")}
    with pytest.raises(PerfhistoryError) as error:
        check_page(sample, settings, [Result(small.section, small.key, counts), *rest])
    assert str(error.value) == (
        "query/t4/small: instructions is text, and the column Instructions is count"
    )
    # it runs no block
    settings = change_settings(sample, WORDS_COMMAND, 'command = "no-such-command-perfhistory"')
    before = files(sample)
    check_page(sample, settings, results)
    assert files(sample) == before
    # the regions of perfhistory's own are no error
    write_page(sample, BEFORE + OWN_REGIONS)
    check_page(sample, settings, results)
    # no page at all
    page_file(sample).unlink()
    with pytest.raises(PerfhistoryError) as error:
        check_page(sample, settings, results)
    assert str(error.value) == f"{PAGE}: no such file; perfhistory init writes one"


def test_a_block_reads_the_records_of_the_entry(sample: Path) -> None:
    [entry] = first(sample).entries
    settings = set_block(sample, "import sys\nsys.stdout.write(sys.stdin.read())\n")
    # the entry's fifteen records, in the history's order, less the last line's `\n`
    assert run_block(sample, settings, settings.blocks[0], entry) == (
        "query/t4/small\ttime_ns\t336\t330\t343\n"
        "query/t4/small\telements\t16\t\t\n"
        "query/t4/small\tinstructions\t2049880\t\t\n"
        "query/t4/small\tl1_misses\t11\t\t\n"
        "query/t4/small\tll_misses\t1\t\t\n"
        "query/t4/small\tpeak_bytes\t455000\t\t\n"
        "query/top10/small\ttime_ns\t1350\t1340\t1370\n"
        "query/top10/small\telements\t16\t\t\n"
        "query/t4/large\ttime_ns\t25100000\t24940000\t25300000\n"
        "query/t4/large\tinstructions\t123456789\t\t\n"
        "query/t4/large\tl1_misses\t35\t\t\n"
        "query/t4/large\tll_misses\t5\t\t\n"
        "query/t4/large\tpeak_bytes\t999999\t\t\n"
        "inputs/small\tfile\tsmall.txt\t\t\n"
        "inputs/small\twords\t1000\t\t"
    )


def test_trailing_line_breaks_of_a_block_are_dropped(sample: Path) -> None:
    history = first(sample)
    settings = set_block(sample, "print('x')\nprint()\nprint()\n")
    assert run_block(sample, settings, settings.blocks[0], history.entries[0]) == "x"
    assert fill_page(sample, settings, history) is True
    region = BEGIN_WORDS + "\n\nx\n\n" + END_WORDS + "\n"
    assert region in read_page(sample).decode("utf-8")
    assert read_page(sample) == AFTER.replace(WORDS_LINE, "x").encode("utf-8")
    # with `write` false the block still runs: once its text changes, the page would change
    assert fill_page(sample, settings, history, write=False) is False
    (sample / "block.py").write_text("print('y')\n", encoding="utf-8")
    assert fill_page(sample, settings, history, write=False) is True
    assert read_page(sample) == AFTER.replace(WORDS_LINE, "x").encode("utf-8")
    # only line breaks are dropped: a last letter is kept
    (sample / "block.py").write_text("print('x X')\nprint()\n", encoding="utf-8")
    assert run_block(sample, settings, settings.blocks[0], history.entries[0]) == "x X"


@pytest.mark.parametrize("program", ["", "print()\nprint()\n"], ids=["nothing", "line-breaks"])
def test_an_empty_block(sample: Path, program: str) -> None:
    history = first(sample)
    settings = set_block(sample, program)
    assert run_block(sample, settings, settings.blocks[0], history.entries[0]) == ""
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.replace(WORDS_LINE + "\n\n", "").encode("utf-8")
    assert BEGIN_WORDS + "\n\n" + END_WORDS + "\n" in read_page(sample).decode("utf-8")


def test_a_block_is_given_the_entry(sample: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PERFHISTORY_TEST_OWN", "kept")
    program = (
        "import os\n"
        "for name in sorted(os.environ):\n"
        "    if name.startswith('PERFHISTORY_'):\n"
        "        print(name + '=' + os.environ[name])\n"
    )
    settings = set_block(sample, program)
    entry = Entry("e-1", "2026-11-28 10:00", "lab", "What changed", ())
    assert run_block(sample, settings, settings.blocks[0], entry) == (
        "PERFHISTORY_ENTRY_DATE=2026-11-28 10:00\n"
        "PERFHISTORY_ENTRY_ID=e-1\n"
        "PERFHISTORY_ENTRY_MACHINE=lab\n"
        "PERFHISTORY_ENTRY_TEXT=What changed\n"
        "PERFHISTORY_HISTORY=docs/history.csv\n"
        "PERFHISTORY_TEST_OWN=kept"
    )
    # a history that the settings name is given as they write it
    settings = change_settings(
        sample,
        'page = "docs/benchmarks.md"\n',
        'page = "docs/benchmarks.md"\nhistory = "data/h.csv"\n',
    )
    assert "PERFHISTORY_HISTORY=data/h.csv\n" in run_block(
        sample, settings, settings.blocks[0], entry
    )


def test_the_regions_of_perfhistory_itself(second: Path) -> None:
    history = both(second)
    write_page(second, BEFORE + OWN_REGIONS)
    assert fill_page(second, load_settings(second), history) is True
    later = AFTER.replace("| 336 ns | 330 ns–343 ns |", "| 300 ns | 295 ns–305 ns |") + lines(
        "",
        "<!-- perfhistory:begin entry -->",
        "",
        "| Entry | Date | Machine | What changed |",
        "|---|---|---|---|",
        "| `second` | 2026-11-28 10:00 | box | Faster |",
        "",
        "<!-- perfhistory:end entry -->",
        "",
        "<!-- perfhistory:begin entries -->",
        "",
        "| Entry | Date | Machine | What changed |",
        "|---|---|---|---|",
        "| `second` | 2026-11-28 10:00 | box | Faster |",
        "| `first` | 2026-11-27 10:00 | box | The first entry |",
        "",
        "<!-- perfhistory:end entries -->",
    )
    assert read_page(second) == later.encode("utf-8")
    # each `|` of a machine or of an entry's text is written `\|`
    barred = Entry("x", "2026-11-27 10:00", "b|ox", "a|b", ())
    assert entry_table(barred) == ENTRIES_HEAD + "| `x` | 2026-11-27 10:00 | b\\|ox | a\\|b |\n"
    assert entries_table(History((barred,))) == entry_table(barred)
    # the sample's page has neither, and is no error
    write_page(second, BEFORE)
    assert fill_page(second, load_settings(second), history) is True


def test_a_block_that_fails(sample: Path) -> None:
    history = first(sample)
    [entry] = history.entries
    settings = set_block(sample, "raise SystemExit(2)\n")
    with pytest.raises(PerfhistoryError) as error:
        run_block(sample, settings, settings.blocks[0], entry)
    assert str(error.value) == "the block words failed: status 2"
    # filling the page raises it, and leaves the page as it was
    assert fill_error(sample, history) == "the block words failed: status 2"
    # and so does filling it with `write` false, which runs the blocks too
    with pytest.raises(PerfhistoryError) as error:
        fill_page(sample, settings, history, write=False)
    assert str(error.value) == "the block words failed: status 2"
    assert read_page(sample) == BEFORE.encode("utf-8")
    settings = change_settings(
        sample, 'command = "python3 block.py"', 'command = "no-such-command-perfhistory"'
    )
    with pytest.raises(PerfhistoryError) as error:
        run_block(sample, settings, settings.blocks[0], entry)
    assert str(error.value) == "the block words failed: No such file or directory"


@pytest.mark.parametrize(
    "printed",
    [[END_WORDS], ["x", BEGIN_SEARCH, "y"], ["<!-- perfhistory:end nothing -->"]],
    ids=["an-end-line", "a-begin-line-between-two", "an-id-no-table-has"],
)
def test_a_block_that_prints_a_marker_line(sample: Path, printed: list[str]) -> None:
    history = first(sample)
    settings = set_block(sample, "".join(f"print({line!r})\n" for line in printed))
    with pytest.raises(PerfhistoryError) as error:
        fill_page(sample, settings, history)
    assert str(error.value) == "the block words printed a marker line"
    assert read_page(sample) == BEFORE.encode("utf-8")


def test_an_indented_marker_line_is_text(sample: Path) -> None:
    # a line that is not exactly a marker line, as a page shows one as an example
    history = first(sample)
    settings = set_block(sample, f"print({'  ' + END_WORDS!r})\n")
    assert fill_page(sample, settings, history) is True
    assert read_page(sample) == AFTER.replace(WORDS_LINE, "  " + END_WORDS).encode("utf-8")


def test_a_block_is_given_and_prints_utf_8(sample: Path) -> None:
    # `docs/spec.md`, "The command": what a command is given and prints is UTF-8
    settings = set_block(sample, "import sys\nsys.stdout.write(sys.stdin.read())\n")
    result = Result("search", "µ/é", {"note": Metric("café – ×2")})
    entry = Entry("e", "2026-11-27 10:00", "box", "t", (result,))
    assert run_block(sample, settings, settings.blocks[0], entry) == "µ/é\tnote\tcafé – ×2\t\t"


def test_the_blocks_in_the_settings_order(sample: Path) -> None:
    # the block `b` is before `words` in the settings, and after it in the page
    history = first(sample)
    (sample / "b.py").write_text("raise SystemExit(3)\n", encoding="utf-8")
    change_settings(
        sample,
        '[[block]]\nid = "words"\n',
        '[[block]]\nid = "b"\ncommand = "python3 b.py"\n\n[[block]]\nid = "words"\n',
    )
    set_block(sample, "raise SystemExit(2)\n")
    # with no region for either, the first in the settings' order is reported
    write_page(sample, lines(BEGIN_SEARCH, END_SEARCH))
    assert fill_error(sample, history) == f"{PAGE}: no region for b"
    # with both, the first to fail in the settings' order
    write_page(
        sample, BEFORE + lines("", "<!-- perfhistory:begin b -->", "<!-- perfhistory:end b -->")
    )
    assert fill_error(sample, history) == "the block b failed: status 3"


def test_a_hidden_table_needs_no_region(sample: Path) -> None:
    # the sample's table `inputs` is hidden, and its page has no region for it
    assert "inputs" not in BEFORE
    history = first(sample)
    assert fill_page(sample, load_settings(sample), history) is True


def test_the_page_comes_from_the_latest_entry(second: Path) -> None:
    history = both(second)
    # a block that prints its entry's id, and the time of `query/t4/small` it is given
    program = (
        "import os, sys\n"
        "print(os.environ['PERFHISTORY_ENTRY_ID'])\n"
        "for line in sys.stdin:\n"
        "    if line.startswith('query/t4/small\\ttime_ns\\t'):\n"
        "        print(line.rstrip('\\n'))\n"
    )
    settings = set_block(second, program)
    assert fill_page(second, settings, history) is True
    page = read_page(second).decode("utf-8")
    assert (
        "| `small` | threshold 4 | 300 ns | 295 ns–305 ns | 2,049,880 | 455 KB |"
        " ![trend](trend/query-t4-small.time_ns.svg) |\n"
    ) in page
    assert "336 ns" not in page
    region = BEGIN_WORDS + "\n\nsecond\nquery/t4/small\ttime_ns\t300\t295\t305\n\n" + END_WORDS
    assert region in page


def test_a_trend_cell_with_no_point_is_empty(sample: Path) -> None:
    # the sample's table with a trend of `instructions`, which `query/top10/small` lacks
    trend = '  { head = "Trend", metric = "time_ns", format = "trend" },\n'
    counts = '  { head = "Counts", metric = "instructions", format = "trend" },\n'
    history = first(sample)
    settings = change_settings(sample, trend, trend + counts)
    assert fill_page(sample, settings, history) is True
    expected = (
        AFTER.replace("| Trend |\n", "| Trend | Counts |\n")
        .replace("|---|\n", "|---|---|\n")
        .replace(
            "query-t4-small.time_ns.svg) |\n",
            "query-t4-small.time_ns.svg) | ![trend](trend/query-t4-small.instructions.svg) |\n",
        )
        .replace("query-top10-small.time_ns.svg) |\n", "query-top10-small.time_ns.svg) |  |\n")
        .replace(
            "query-t4-large.time_ns.svg) |\n",
            "query-t4-large.time_ns.svg) | ![trend](trend/query-t4-large.instructions.svg) |\n",
        )
    )
    assert read_page(sample) == expected.encode("utf-8")


# The sample with a chart: `CHART` appended to its settings, and its region to its page
# (docs/spec.md, "The image").

BEGIN_TIMES = "<!-- perfhistory:begin times -->"
END_TIMES = "<!-- perfhistory:end times -->"
CHART_REGION = lines(BEGIN_TIMES, "", END_TIMES)
CHART_FILLED = lines(BEGIN_TIMES, "", "![times](trend/times.svg)", "", END_TIMES)

CHART_LOG_ERROR = "the chart times is log, and time_ns of query/t4/small is 0 at first"
NEEDS_MATPLOTLIB = "the chart times needs matplotlib; install perfhistory[charts]"


def with_chart(root: Path, *chart_lines: str) -> Settings:
    """The sample with a chart, each line appended to the chart, loaded."""
    settings = root / "perfhistory.toml"
    text = settings.read_text(encoding="utf-8")
    settings.write_text(
        text + CHART + "".join(f"{line}\n" for line in chart_lines), encoding="utf-8"
    )
    write_page(root, read_page(root).decode("utf-8") + CHART_REGION)
    return load_settings(root)


def with_zero(history: History) -> History:
    """The history with `time_ns` of `query/t4/small` in its latest entry made 0."""
    *older, latest = history.entries
    results = tuple(
        Result(r.section, r.key, {**r.metrics, "time_ns": Metric(0.0, 330.0, 343.0)})
        if r.key == "query/t4/small"
        else r
        for r in latest.results
    )
    return History((*older, replace(latest, results=results)))


REGIONS = [
    pytest.param(None, None, id="filled"),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH, BEGIN_WORDS, END_WORDS),
        f"{PAGE}: no region for times",
        id="no-region",
    ),
    pytest.param(
        lines(BEGIN_WORDS, END_WORDS),
        f"{PAGE}: no region for search",
        id="a-tables-before-a-charts",
    ),
    pytest.param(
        lines(BEGIN_SEARCH, END_SEARCH),
        f"{PAGE}: no region for times",
        id="a-charts-before-a-blocks",
    ),
    pytest.param(
        lines(
            BEGIN_SEARCH,
            END_SEARCH,
            BEGIN_WORDS,
            END_WORDS,
            BEGIN_TIMES,
            END_TIMES,
            "<!-- perfhistory:begin plot -->",
            "<!-- perfhistory:end plot -->",
        ),
        f"{PAGE}:7: no table, block or chart has the id plot",
        id="an-unknown-id",
    ),
]


@pytest.mark.parametrize(("page", "message"), REGIONS)
def test_a_charts_region(sample: Path, page: str | None, message: str | None) -> None:
    settings = with_chart(sample)
    history = first(sample)
    [entry] = history.entries
    if page is None:
        assert fill_page(sample, settings, history) is True
        assert read_page(sample) == (AFTER + CHART_FILLED).encode("utf-8")
        check_page(sample, settings, entry.results)
        return
    write_page(sample, page)
    assert fill_error(sample, history) == message
    # checking the page finds the same, from the regions alone
    with pytest.raises(PerfhistoryError) as error:
        check_page(sample, settings, entry.results)
    assert str(error.value) == message


def test_the_order_of_filling_with_a_chart(sample: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # docs/spec.md, "The page": the page's errors, then the tables', then the charts', then the
    # blocks'
    with_chart(sample, 'y_scale = "log"')
    history = first(sample)
    zero = with_zero(history)
    set_block(sample, "import pathlib\npathlib.Path('ran').touch()\n")
    # a model's error: after a table's, and before a block runs
    assert fill_error(sample, with_text_instructions(zero)) == TABLE_ERROR
    assert fill_error(sample, zero) == CHART_LOG_ERROR
    assert not (sample / "ran").exists()
    # with `write` false too
    with pytest.raises(PerfhistoryError) as error:
        fill_page(sample, load_settings(sample), zero, write=False)
    assert str(error.value) == CHART_LOG_ERROR
    assert not (sample / "ran").exists()
    # the need of matplotlib of a stale chart, the same, with the page as it was
    settings = change_settings(sample, 'y_scale = "log"', 'y_scale = "linear"')
    monkeypatch.setattr(draw, "has_matplotlib", lambda: False)
    assert fill_error(sample, with_text_instructions(history)) == TABLE_ERROR
    assert fill_error(sample, history) == NEEDS_MATPLOTLIB
    assert not (sample / "ran").exists()
    assert not (sample / "docs/trend/times.svg").exists()
    # and with `write` false it is not looked for: the block runs, and nothing is written
    before = read_page(sample)
    assert fill_page(sample, settings, history, write=False) is True
    assert (sample / "ran").exists()
    assert read_page(sample) == before
