"""Tests of `settings`, from `docs/spec.md`, "The settings", and `tests/sample/`."""

import json
import posixpath
import re
import tomllib
from importlib.resources import files
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support import (
    FIRST_COLUMNS,
    FIRST_ROWS,
    FIRST_TABLE,
    PIVOT_ROWS_TABLE,
    PIVOT_TABLE,
    SAMPLE,
    SAMPLE_ROOT,
)

from perfhistory.errors import PerfhistoryError
from perfhistory.settings import (
    Artifact,
    Block,
    Column,
    Command,
    Line,
    Row,
    Settings,
    Source,
    Table,
    load_settings,
    read_settings,
)


def changed(text: str, *changes: tuple[str, str]) -> str:
    """`text` with each `old` replaced by its `new`, each `old` found exactly once."""
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def with_history(path: str) -> tuple[str, str]:
    """The change to the sample's file that gives it `history = "{path}"` after its page."""
    return ('page = "docs/benchmarks.md"\n', f'page = "docs/benchmarks.md"\nhistory = "{path}"\n')


# The sample's `images`, a line of its own.
IMAGES = 'images = "docs/trend"\n'


def with_explorer(path: str) -> tuple[str, str]:
    """The change to the sample's file that gives it `explorer = "{path}"` after its `images`.

    It finds the line `IMAGES`, so it comes before any change of `images` among a case's changes.
    """
    return (IMAGES, f'{IMAGES}explorer = "{path}"\n')


# The sample's one artifact, which a case removes where `images` would hold it.
ARTIFACT = '\n[[artifact]]\nfrom = "target/bounds.tsv"\nto = "docs/bounds.tsv"\n'


SOURCES = """[[source]]
reader = "criterion"
path = "target/criterion"

[[source]]
reader = "gungraun"
path = "target/gungraun"
key = "{function}/{id}/{group}"
rename = [["/on_", "/"]]

[[source]]
reader = "records"
path = "target/memory.tsv"

"""

# The sample's first table with the blank line after it.
FIRST_TABLE_BLOCK = FIRST_TABLE + "\n"

HIDDEN_TABLE = """[[table]]
id = "inputs"
show = false
rows = [{ key = "inputs/small" }]

"""

RUN_LINE = next(line for line in SAMPLE.splitlines() if line.startswith('command = "python3 -c'))

# The pivot file (`tests/support.py`): the sample with its first table made `PIVOT_TABLE`.
PIVOT = changed(SAMPLE, (FIRST_TABLE_BLOCK, PIVOT_TABLE + "\n"))

# The pivot file with rows: the sample with its first table made `PIVOT_ROWS_TABLE`.
PIVOT_ROWS = changed(SAMPLE, (FIRST_TABLE_BLOCK, PIVOT_ROWS_TABLE + "\n"))

# Texts that each occur once in the sample, or in the pivot file named, for `changed`.
FIRST_COLUMN = '{ head = "Time", metric = "time_ns" }'
SECOND_COLUMN = '{ head = "95% interval", metric = "time_ns", format = "interval" }'
TREND_COLUMN = '{ head = "Trend", metric = "time_ns", format = "trend" }'
FIRST_ROW = '{ key = "query/t4/{}", label = ["threshold 4"] }'
SECOND_ROW = '{ key = "query/top10/{}", label = ["`top(10)`"] }'
OVER = 'over = ["small", "large"]'
SEARCH_ID = 'id = "search"\n'
CRITERION_PATH = 'path = "target/criterion"\n'
RECORDS_PATH = 'path = "target/memory.tsv"\n'
GUNGRAUN_KEY = 'key = "{function}/{id}/{group}"'
RENAME = 'rename = [["/on_", "/"]]'
HIDDEN_ROW = '{ key = "inputs/small" }'
PIVOT_FIRST_KEY = '{ head = "Threshold 4", key = "query/t4/{}"'
PIVOT_SECOND = '{ head = "`top(10)`", key = "query/top10/{}", metric'
PIVOT_TREND_KEY = '{ head = "Trend", key = "query/t4/{}"'
PIVOT_ROWS_COLUMN = '{ head = "Time", key = "query/{row}/{}"'
PIVOT_ROWS_FIRST_ROW = '{ key = "t4", label'
PIVOT_ROWS_SECOND_ROW = '{ key = "top10", label'
COLOR = 'color = "red"\n'

# The pivot file with no over and no over_head.
PIVOT_NO_OVER = changed(
    PIVOT,
    (OVER + "\n", ""),
    ('over_head = "List"\n', ""),
    (PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "query/t4/small"'),
    ('key = "query/top10/{}"', 'key = "query/top10/small"'),
    (PIVOT_TREND_KEY, '{ head = "Trend", key = "query/t4/small"'),
)

# The pivot file with rows, with no over and no over_head.
PIVOT_ROWS_NO_OVER = changed(
    PIVOT_ROWS,
    (OVER + "\n", ""),
    ('over_head = "List"\n', ""),
    (PIVOT_ROWS_COLUMN, '{ head = "Time", key = "query/{row}/small"'),
)

# A second shown table, whose trend shows a key of the first table's slug.
OTHER_TABLE = """[[table]]
id = "other"
columns = [{ head = "Trend", metric = "time_ns", format = "trend" }]
rows = [{ key = "Query/T4/small" }]

"""

# A second shown table with no labels, whose row has a label.
LABELLED_TABLE = """[[table]]
id = "other"
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "other", label = ["x"] }]

"""

T4 = Row("query/t4/{}", ("threshold 4",))
TOP10 = Row("query/top10/{}", ("`top(10)`",))
INPUTS = Row("inputs/small", ())

SAMPLE_SETTINGS = Settings(
    page="docs/benchmarks.md",
    history="docs/history.csv",
    images="docs/trend",
    runs=(
        Command(
            'python3 -c "import pathlib; '
            "pathlib.Path('ran-{id}').write_text('', encoding='utf-8')\"",
            (
                "python3",
                "-c",
                "import pathlib; pathlib.Path('ran-{id}').write_text('', encoding='utf-8')",
            ),
        ),
    ),
    sources=(
        Source(
            reader="criterion",
            path="target/criterion",
            command=None,
            key="{function}/{id}",
            rename=(),
            per_element=True,
        ),
        Source(
            reader="gungraun",
            path="target/gungraun",
            command=None,
            key="{function}/{id}/{group}",
            rename=((re.compile("/on_"), "/"),),
            per_element=True,
        ),
        Source(
            reader="records",
            path="target/memory.tsv",
            command=None,
            key="{function}/{id}",
            rename=(),
            per_element=False,
        ),
    ),
    tables=(
        Table(
            id="search",
            show=True,
            over=("small", "large"),
            over_head="List",
            labels=("Search",),
            columns=(
                Column("Time", "time_ns", None, None, None),
                Column("95% interval", "time_ns", "interval", None, None),
                Column("Instructions", "instructions", "count", None, None),
                Column("Peak", "peak_bytes", None, None, None),
                Column("Trend", "time_ns", "trend", None, None),
            ),
            rows=(T4, TOP10),
        ),
        Table(
            id="inputs",
            show=False,
            over=None,
            over_head=None,
            labels=(),
            columns=(),
            rows=(INPUTS,),
        ),
    ),
    blocks=(Block("words", Command("python3 words.py", ("python3", "words.py"))),),
    artifacts=(Artifact("target/bounds.tsv", "docs/bounds.tsv"),),
)


def test_sample_loads() -> None:
    assert load_settings(SAMPLE_ROOT) == SAMPLE_SETTINGS


def test_a_hidden_table_over_texts_loads() -> None:
    text = changed(
        SAMPLE,
        ("show = false\n", 'show = false\nover = ["small"]\n'),
        ('{ key = "inputs/small" }', '{ key = "inputs/{}" }'),
    )
    assert read_settings(text).tables[1] == Table(
        id="inputs",
        show=False,
        over=("small",),
        over_head=None,
        labels=(),
        columns=(),
        rows=(Row("inputs/{}", ()),),
    )


def test_two_trend_columns_of_one_key_load() -> None:
    text = changed(
        SAMPLE,
        (
            '  { head = "Trend", metric = "time_ns", format = "trend" },\n',
            '  { head = "Trend", metric = "time_ns", format = "trend" },\n'
            '  { head = "Counts", metric = "instructions", format = "trend" },\n',
        ),
    )
    columns = read_settings(text).tables[0].columns
    assert len(columns) == 6
    assert columns[4] == Column("Trend", "time_ns", "trend", None, None)
    assert columns[5] == Column("Counts", "instructions", "trend", None, None)


def test_a_trend_metric_with_a_capital_loads() -> None:
    text = changed(
        SAMPLE,
        (
            '  { head = "Trend", metric = "time_ns", format = "trend" },\n',
            '  { head = "Trend", metric = "time_ns", format = "trend" },\n'
            '  { head = "Counts", metric = "Ir", format = "trend" },\n',
        ),
    )
    assert read_settings(text).tables[0].columns[5] == Column("Counts", "Ir", "trend", None, None)


def test_sources_load() -> None:
    text = changed(
        SAMPLE,
        (CRITERION_PATH, CRITERION_PATH + "per_element = false\n"),
        (GUNGRAUN_KEY, 'key = "{module}/{function}"'),
        (RENAME, 'rename = [["/on_(\\\\w+)", "/\\\\1"]]'),
        (RECORDS_PATH, 'command = "python3 memory.py {id}"\n'),
    )
    assert read_settings(text).sources == (
        Source(
            reader="criterion",
            path="target/criterion",
            command=None,
            key="{function}/{id}",
            rename=(),
            per_element=False,
        ),
        Source(
            reader="gungraun",
            path="target/gungraun",
            command=None,
            key="{module}/{function}",
            rename=((re.compile(r"/on_(\w+)"), r"/\1"),),
            per_element=True,
        ),
        Source(
            reader="records",
            path=None,
            command=Command("python3 memory.py {id}", ("python3", "memory.py", "{id}")),
            key="{function}/{id}",
            rename=(),
            per_element=False,
        ),
    )


def test_units_load() -> None:
    text = changed(
        SAMPLE,
        (
            SECOND_COLUMN,
            '{ head = "95% interval", metric = "time_ns", format = "interval", unit = "us" }',
        ),
        (
            '{ head = "Peak", metric = "peak_bytes" }',
            '{ head = "Peak", metric = "peak_bytes", format = "bytes", unit = "MB" }',
        ),
    )
    columns = read_settings(text).tables[0].columns
    assert columns[1] == Column("95% interval", "time_ns", "interval", "us", None)
    assert columns[3] == Column("Peak", "peak_bytes", "bytes", "MB", None)


def test_a_part_that_only_starts_with_dots_loads() -> None:
    text = changed(SAMPLE, ('page = "docs/benchmarks.md"', 'page = "docs/..benchmarks.md"'))
    assert read_settings(text).page == "docs/..benchmarks.md"


def test_paths_load() -> None:
    text = changed(
        SAMPLE,
        (
            'page = "docs/benchmarks.md"\n',
            'page = "docs/benchmarks.md"\nhistory = "data/history.csv"\n',
        ),
        ('images = "docs/trend"', 'images = "images/trend"'),
    )
    loaded = read_settings(text)
    assert loaded.history == "data/history.csv"
    assert loaded.images == "images/trend"


def test_an_artifact_where_the_history_would_be_by_default_loads() -> None:
    # docs/spec.md, "The rules": a history that is given is compared, not the default
    text = changed(
        SAMPLE,
        (
            'page = "docs/benchmarks.md"\n',
            'page = "docs/benchmarks.md"\nhistory = "data/history.csv"\n',
        ),
        ('to = "docs/bounds.tsv"', 'to = "docs/history.csv"'),
    )
    assert read_settings(text).artifacts[0].to == "docs/history.csv"


def test_paths_near_one_another_load() -> None:
    # docs/spec.md, "The rules": a name that starts with another's, a `.tmp` of a path that is
    # not written, an artifact beside images with its name as a prefix, and an artifact whose
    # name is a prefix of images or of another path's directory are each apart
    text = changed(
        SAMPLE,
        (
            'page = "docs/benchmarks.md"\n',
            'page = "docs/benchmarks.md"\nhistory = "docs/history.csv.tmp.tmp"\n',
        ),
        (
            'to = "docs/bounds.tsv"',
            'to = "docs/trends.tsv"\n\n[[artifact]]\nfrom = "target/memory.tsv"\n'
            'to = "perfhistory.toml.tmp"\n\n[[artifact]]\nfrom = "target/memory.tsv"\n'
            'to = "docs/tren"\n\n[[artifact]]\nfrom = "target/memory.tsv"\n'
            'to = "doc"\n\n[[artifact]]\nfrom = "target/memory.tsv"\n'
            'to = "docs/benchmarks.md2/x"',
        ),
    )
    loaded = read_settings(text)
    assert [artifact.to for artifact in loaded.artifacts] == [
        "docs/trends.tsv",
        "perfhistory.toml.tmp",
        "docs/tren",
        "doc",
        "docs/benchmarks.md2/x",
    ]


@pytest.mark.parametrize(
    ("changes", "history", "images"),
    [
        # in a directory below images, and so no image's path
        ((with_history("docs/trend/sub/h.svg"),), "docs/trend/sub/h.svg", "docs/trend"),
        # in images, with no image's name
        ((with_history("docs/trend/history.csv"),), "docs/trend/history.csv", "docs/trend"),
        # images that holds the page and the history
        (
            (
                ('images = "docs/trend"', 'images = "docs"'),
                ('to = "docs/bounds.tsv"', 'to = "data/bounds.tsv"'),
            ),
            "docs/history.csv",
            "docs",
        ),
        # in a directory whose name starts with that of images, and beside images
        ((with_history("docs/trendy/h.svg"),), "docs/trendy/h.svg", "docs/trend"),
        ((with_history("docs/trend.svg"),), "docs/trend.svg", "docs/trend"),
        # below images that is the root, with no artifact, which would be in them
        (
            (
                with_history("docs/h.svg"),
                ('images = "docs/trend"', 'images = "."'),
                ('\n[[artifact]]\nfrom = "target/bounds.tsv"\nto = "docs/bounds.tsv"\n', ""),
            ),
            "docs/h.svg",
            ".",
        ),
    ],
    ids=[
        "below images",
        "in images",
        "images holding the page and the history",
        "in a directory named as images begins",
        "beside images",
        "below images that is the root",
    ],
)
def test_a_page_or_history_inside_images_loads(
    changes: tuple[tuple[str, str], ...], history: str, images: str
) -> None:
    # docs/spec.md, "The rules": a page or a history inside images is allowed, where it is
    # neither images nor an image's path
    loaded = read_settings(changed(SAMPLE, *changes))
    assert (loaded.page, loaded.history, loaded.images) == ("docs/benchmarks.md", history, images)


@pytest.mark.parametrize(
    ("changes", "images", "explorer"),
    [
        # the sample as it is: its images, and no explorer
        ((), "docs/trend", None),
        # an explorer, which is the field's text
        (
            (with_explorer("target/benchmarks/index.html"),),
            "docs/trend",
            "target/benchmarks/index.html",
        ),
        # the text as given, not as it is compared
        ((with_explorer("./Target//index.html"),), "docs/trend", "./Target//index.html"),
        # beside images, with its name as a prefix, and so not inside it
        ((with_explorer("docs/trend.html"),), "docs/trend", "docs/trend.html"),
        # the default of images: the directory images beside the page
        (((IMAGES, ""),), "docs/images", None),
    ],
    ids=[
        "the sample",
        "an explorer",
        "an explorer as given",
        "an explorer beside images",
        "images by default",
    ],
)
def test_images_and_explorer_load(
    changes: tuple[tuple[str, str], ...], images: str, explorer: str | None
) -> None:
    # docs/spec.md, "The settings" and "The rules"
    loaded = read_settings(changed(SAMPLE, *changes))
    assert (loaded.images, loaded.explorer) == (images, explorer)


def test_rules_bind_only_their_own_parts() -> None:
    # a path that perfhistory only reads may be outside the root; a key that no trend column
    # shows may share a slug; and only a trend column's metric is held to its pattern
    text = changed(
        SAMPLE,
        (CRITERION_PATH, 'path = "../target/criterion"\n'),
        ('from = "target/bounds.tsv"', 'from = "/tmp/bounds.tsv"'),
        (HIDDEN_ROW, '{ key = "Query/T4/small" }'),
        ('{ head = "Peak", metric = "peak_bytes" }', '{ head = "Peak", metric = "peak/bytes" }'),
    )
    loaded = read_settings(text)
    assert loaded.sources[0].path == "../target/criterion"
    assert loaded.artifacts[0] == Artifact("/tmp/bounds.tsv", "docs/bounds.tsv")
    assert loaded.tables[1].rows == (Row("Query/T4/small", ()),)
    assert loaded.tables[0].columns[3] == Column("Peak", "peak/bytes", None, None, None)

    # a key that no trend column shows may have an empty slug
    empty_slug = read_settings(changed(SAMPLE, (HIDDEN_ROW, '{ key = "--" }')))
    assert empty_slug.tables[1].rows == (Row("--", ()),)

    # and so may a pivot column's key that is not a trend's, at an over text
    pivot = read_settings(
        changed(
            PIVOT,
            (PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "{}"'),
            (OVER, 'over = ["-", "large"]'),
        )
    )
    assert pivot.tables[0].columns[0].key == "{}"
    assert pivot.tables[0].over == ("-", "large")


def test_a_slug_is_of_the_key_a_trend_shows() -> None:
    # docs/spec.md, "The rules": the slug rule binds each key a trend column shows, which is its
    # template with "{}" made the over text, so a template with no letter of its own loads
    plain = read_settings(changed(SAMPLE, (FIRST_ROW, '{ key = "-/{}", label = ["threshold 4"] }')))
    assert plain.tables[0].rows[0] == Row("-/{}", ("threshold 4",))

    pivot = read_settings(changed(PIVOT, (PIVOT_TREND_KEY, '{ head = "Trend", key = "-/{}"')))
    assert pivot.tables[0].columns[2].key == "-/{}"

    column = '  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },\n'
    trend = '  { head = "Trend", key = "{row}/{}", metric = "time_ns", format = "trend" },\n'
    rows = read_settings(
        changed(
            PIVOT_ROWS,
            (column, column + trend),
            (PIVOT_ROWS_FIRST_ROW, '{ key = "-", label'),
        )
    )
    assert rows.tables[0].columns[1].key == "{row}/{}"
    assert rows.tables[0].rows[0] == Row("-", ("threshold 4",))


def test_every_other_character_loads() -> None:
    # docs/spec.md, "The rules": a text shown in a cell has no "|", no tab and no line break,
    # and may hold any other character
    head = "".join(chr(c) for c in range(32, 127) if chr(c) != "|") + "µ×–"
    # json's escapes are TOML's in a basic string
    loaded = read_settings(changed(SAMPLE, ('head = "Time"', f"head = {json.dumps(head)}")))
    assert loaded.tables[0].columns[0].head == head


def test_template_loads() -> None:
    template = (files("perfhistory") / "templates" / "perfhistory.toml").read_text(encoding="utf-8")
    loaded = read_settings(changed(template, ("{page}", "docs/benchmarks.md")))
    assert loaded == Settings(
        page="docs/benchmarks.md",
        history="docs/history.csv",
        images="docs/images",
        runs=(
            Command(
                "cargo bench --bench search -- --save-baseline {id}",
                ("cargo", "bench", "--bench", "search", "--", "--save-baseline", "{id}"),
            ),
        ),
        sources=(
            Source(
                reader="criterion",
                path="target/criterion",
                command=None,
                key="{function}/{id}",
                rename=(),
                per_element=True,
            ),
        ),
        tables=(
            Table(
                id="search",
                show=True,
                over=None,
                over_head=None,
                labels=("Search",),
                columns=(
                    Column("Time", "time_ns", None, None, None),
                    Column("95% interval", "time_ns", "interval", None, None),
                    Column("Trend", "time_ns", "trend", None, None),
                ),
                rows=(Row("query/t4", ("threshold 4",)),),
            ),
        ),
        blocks=(),
        artifacts=(),
    )


def test_pivot_files_load() -> None:
    pivot = read_settings(PIVOT).tables[0]
    assert pivot.columns == (
        Column("Threshold 4", "time_ns", None, None, "query/t4/{}"),
        Column("`top(10)`", "time_ns", "duration", "us", "query/top10/{}"),
        Column("Trend", "time_ns", "trend", None, "query/t4/{}"),
    )
    assert pivot.labels == ()
    assert pivot.rows == ()

    with_rows = read_settings(PIVOT_ROWS).tables[0]
    assert with_rows.columns == (Column("Time", "time_ns", None, None, "query/{row}/{}"),)
    assert with_rows.labels == ("Search",)
    assert with_rows.rows == (Row("t4", ("threshold 4",)), Row("top10", ("`top(10)`",)))


def test_lines() -> None:
    sample = load_settings(SAMPLE_ROOT)
    assert sample.tables[0].lines() == [
        Line("small", T4, ("query/t4/small",)),
        Line("small", TOP10, ("query/top10/small",)),
        Line("large", T4, ("query/t4/large",)),
        Line("large", TOP10, ("query/top10/large",)),
    ]
    assert sample.tables[1].lines() == [Line(None, INPUTS, ("inputs/small",))]

    hidden_over_two = read_settings(
        changed(
            SAMPLE,
            ("show = false\n", 'show = false\nover = ["small", "large"]\n'),
            ('{ key = "inputs/small" }', '{ key = "inputs/{}" }'),
        )
    ).tables[1]
    inputs = Row("inputs/{}", ())
    assert hidden_over_two.lines() == [
        Line("small", inputs, ("inputs/small",)),
        Line("large", inputs, ("inputs/large",)),
    ]

    assert read_settings(PIVOT).tables[0].lines() == [
        Line("small", None, ("query/t4/small", "query/top10/small", "query/t4/small")),
        Line("large", None, ("query/t4/large", "query/top10/large", "query/t4/large")),
    ]

    t4 = Row("t4", ("threshold 4",))
    top10 = Row("top10", ("`top(10)`",))
    assert read_settings(PIVOT_ROWS).tables[0].lines() == [
        Line("small", t4, ("query/t4/small",)),
        Line("small", top10, ("query/top10/small",)),
        Line("large", t4, ("query/t4/large",)),
        Line("large", top10, ("query/top10/large",)),
    ]

    # a pivot table with no over and no rows is one row
    assert read_settings(PIVOT_NO_OVER).tables[0].lines() == [
        Line(None, None, ("query/t4/small", "query/top10/small", "query/t4/small")),
    ]

    # a pivot table with rows and no over is a line for each row
    assert read_settings(PIVOT_ROWS_NO_OVER).tables[0].lines() == [
        Line(None, t4, ("query/t4/small",)),
        Line(None, top10, ("query/top10/small",)),
    ]

    # a plain table with no over and two rows
    t4_small = Row("query/t4/small", ("threshold 4",))
    top10_small = Row("query/top10/small", ("`top(10)`",))
    plain_no_over = changed(
        SAMPLE,
        (OVER + "\n", ""),
        ('over_head = "List"\n', ""),
        (FIRST_ROW, '{ key = "query/t4/small", label = ["threshold 4"] }'),
        (SECOND_ROW, '{ key = "query/top10/small", label = ["`top(10)`"] }'),
    )
    assert read_settings(plain_no_over).tables[0].lines() == [
        Line(None, t4_small, ("query/t4/small",)),
        Line(None, top10_small, ("query/top10/small",)),
    ]


def test_pivot() -> None:
    # docs/spec.md, "The rules": a table is a pivot table when a column of it has a `key`
    search, inputs = read_settings(SAMPLE).tables
    assert search.pivot is False
    assert inputs.pivot is False
    assert read_settings(PIVOT).tables[0].pivot is True
    assert read_settings(PIVOT_ROWS).tables[0].pivot is True


def test_key() -> None:
    # docs/spec.md, "The rules": a plain table's line stands for one key, which each of its
    # columns shows
    search = read_settings(SAMPLE).tables[0]
    assert len(search.columns) == 5
    lines = search.lines()
    assert [line.keys for line in lines] == [
        ("query/t4/small",),
        ("query/top10/small",),
        ("query/t4/large",),
        ("query/top10/large",),
    ]
    for line in lines:
        assert [search.key(line, column) for column in range(5)] == [line.keys[0]] * 5
    # a pivot table's column shows its own key, and two columns may show the same one
    pivot = read_settings(PIVOT).tables[0]
    small = pivot.lines()[0]
    assert small.over == "small"
    assert [pivot.key(small, column) for column in range(3)] == [
        "query/t4/small",
        "query/top10/small",
        "query/t4/small",
    ]


MINIMAL = """page = "{page}"

[[source]]
reader = "criterion"
path = "target/criterion"

[[table]]
id = "search"
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "query" }]
"""


@pytest.mark.parametrize(
    ("page", "history", "images"),
    [
        ("benchmarks.md", "history.csv", "images"),
        (
            "docs/dev/benchmarks/README.md",
            "docs/dev/benchmarks/history.csv",
            "docs/dev/benchmarks/images",
        ),
    ],
)
def test_defaults_follow_the_page(page: str, history: str, images: str) -> None:
    loaded = read_settings(changed(MINIMAL, ("{page}", page)))
    assert loaded == Settings(
        page=page,
        history=history,
        images=images,
        runs=(),
        sources=(
            Source(
                reader="criterion",
                path="target/criterion",
                command=None,
                key="{function}/{id}",
                rename=(),
                per_element=True,
            ),
        ),
        tables=(
            Table(
                id="search",
                show=True,
                over=None,
                over_head=None,
                labels=(),
                columns=(Column("Time", "time_ns", None, None, None),),
                rows=(Row("query", ()),),
            ),
        ),
        blocks=(),
        artifacts=(),
    )


# The problem of an explorer that is no path below the root.
EXPLORER_BELOW = "explorer must be a path below the root"

# Each case: its id, the file it changes, the changes, and the problem after "perfhistory.toml: ",
# or None where the parser's message is not compared.
ERRORS: list[tuple[str, str, tuple[tuple[str, str], ...], str | None]] = [
    ("page removed", SAMPLE, (('page = "docs/benchmarks.md"\n', ""),), "page is missing"),
    ("page = 1", SAMPLE, (('page = "docs/benchmarks.md"', "page = 1"),), "page must be a text"),
    (
        "page empty",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = ""'),),
        "page must be a text that is not empty",
    ),
    (
        "row key empty",
        SAMPLE,
        ((FIRST_ROW, '{ key = "", label = ["threshold 4"] }'),),
        "table[0].rows[0].key must be a text that is not empty",
    ),
    (
        "row key with a tab",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query\\tt4/{}", label = ["threshold 4"] }'),),
        "table[0].rows[0].key must be a key with no tab and no line break",
    ),
    (
        "column metric empty",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "" }'),),
        "table[0].columns[0].metric must be a text that is not empty",
    ),
    (
        "over with an empty text",
        SAMPLE,
        ((OVER, 'over = ["small", ""]'),),
        "table[0].over must be a list of texts that are not empty",
    ),
    (
        "pivot with rows, row key empty",
        PIVOT_ROWS,
        ((PIVOT_ROWS_FIRST_ROW, '{ key = "", label'),),
        "table[0].rows[0].key must be a text that is not empty",
    ),
    (
        "unknown key at the top",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', COLOR + 'page = "docs/benchmarks.md"\n'),),
        "unknown key color",
    ),
    (
        "unknown key in a table",
        SAMPLE,
        ((SEARCH_ID, SEARCH_ID + COLOR),),
        "unknown key table[0].color",
    ),
    (
        "unknown key in a table with no id",
        SAMPLE,
        ((SEARCH_ID, COLOR),),
        "unknown key table[0].color",
    ),
    (
        "unknown key in a block",
        SAMPLE,
        (('id = "words"\n', 'id = "words"\n' + COLOR),),
        "unknown key block[0].color",
    ),
    ("no source", SAMPLE, ((SOURCES, ""),), "source is missing"),
    (
        "unknown reader",
        SAMPLE,
        (('reader = "criterion"', 'reader = "junit"'),),
        "source[0].reader must be one of criterion, gungraun, records",
    ),
    (
        "criterion with a command",
        SAMPLE,
        ((CRITERION_PATH, CRITERION_PATH + 'command = "x"\n'),),
        "source[0].command is not allowed here",
    ),
    (
        "records with a path and a command",
        SAMPLE,
        ((RECORDS_PATH, RECORDS_PATH + 'command = "x"\n'),),
        "source[2].command is not allowed here",
    ),
    (
        "records with neither",
        SAMPLE,
        ((RECORDS_PATH, ""),),
        "source[2].path is missing",
    ),
    (
        "pivot column with no key",
        PIVOT,
        ((PIVOT_SECOND, '{ head = "`top(10)`", metric'),),
        "table[0].columns[1].key is missing",
    ),
    (
        "pivot with labels",
        PIVOT,
        (('over_head = "List"\n', 'over_head = "List"\nlabels = ["Search"]\n'),),
        "table[0].labels is not allowed here",
    ),
    (
        "pivot key with row but no rows",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "query/{row}/{}"'),),
        'table[0].columns[0].key must be a key with no "{row}"',
    ),
    ("over empty", SAMPLE, ((OVER, "over = []"),), "table[0].over is missing"),
    (
        "show not a boolean",
        SAMPLE,
        ((SEARCH_ID, SEARCH_ID + 'show = "yes"\n'),),
        "table[0].show must be true or false",
    ),
    (
        "labels a text",
        SAMPLE,
        (('labels = ["Search"]', 'labels = "Search"'),),
        "table[0].labels must be a list of texts",
    ),
    (
        "rows of texts",
        SAMPLE,
        ((FIRST_ROWS, 'rows = ["query/t4/{}"]\n'),),
        "table[0].rows must be a list of tables",
    ),
    (
        "hidden table with no rows",
        SAMPLE,
        ((f"rows = [{HIDDEN_ROW}]", "rows = []"),),
        "table[1].rows is missing",
    ),
    ("no table", SAMPLE, ((FIRST_TABLE_BLOCK + HIDDEN_TABLE, ""),), "table is missing"),
    (
        "hidden table with columns",
        SAMPLE,
        (("show = false\n", 'show = false\ncolumns = [{ head = "File", metric = "file" }]\n'),),
        "table[1].columns is not allowed here",
    ),
    (
        "hidden row with a label",
        SAMPLE,
        ((HIDDEN_ROW, '{ key = "inputs/small", label = ["x"] }'),),
        "table[1].rows[0].label is not allowed here",
    ),
    (
        "criterion with a key",
        SAMPLE,
        ((CRITERION_PATH, CRITERION_PATH + 'key = "{function}"\n'),),
        "source[0].key is not allowed here",
    ),
    (
        "criterion with no path",
        SAMPLE,
        ((CRITERION_PATH, ""),),
        "source[0].path is missing",
    ),
    (
        "column with no head",
        SAMPLE,
        ((FIRST_COLUMN, '{ metric = "time_ns" }'),),
        "table[0].columns[0].head is missing",
    ),
    (
        "row with no label",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}" }'),),
        "table[0].rows[0].label is missing",
    ),
    (
        "unknown key in a run",
        SAMPLE,
        (("[[run]]\n", "[[run]]\n" + COLOR),),
        "unknown key run[0].color",
    ),
    (
        "unknown key in a source",
        SAMPLE,
        (('[[source]]\nreader = "criterion"', '[[source]]\ncolor = "red"\nreader = "criterion"'),),
        "unknown key source[0].color",
    ),
    (
        "unknown key in a column",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", color = "red" }'),),
        "unknown key table[0].columns[0].color",
    ),
    (
        "unknown key in a row",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}", label = ["threshold 4"], color = "red" }'),),
        "unknown key table[0].rows[0].color",
    ),
    (
        "unknown key in an artifact",
        SAMPLE,
        (("[[artifact]]\n", "[[artifact]]\n" + COLOR),),
        "unknown key artifact[0].color",
    ),
    (
        "pivot key with no {}",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "query/t4"'),),
        'table[0].columns[0].key must be a key with "{}" once',
    ),
    (
        "pivot with rows, key with no {row}",
        PIVOT,
        (('over_head = "List"\n', 'over_head = "List"\nrows = [{ key = "t4" }]\n'),),
        'table[0].columns[0].key must be a key with "{row}" once',
    ),
    (
        "pivot file with rows, key with no {row}",
        PIVOT_ROWS,
        ((PIVOT_ROWS_COLUMN, '{ head = "Time", key = "query/t4/{}"'),),
        'table[0].columns[0].key must be a key with "{row}" once',
    ),
    (
        "pivot row key with {}",
        PIVOT_ROWS,
        ((PIVOT_ROWS_FIRST_ROW, '{ key = "t{}", label'),),
        'table[0].rows[0].key must be a key with no "{}"',
    ),
    (
        "pivot key in two rows",
        PIVOT,
        (
            (PIVOT_SECOND, '{ head = "`top(10)`", key = "query/t4/{}", metric'),
            (HIDDEN_ROW, '{ key = "query/t4/small" }'),
        ),
        "the key query/t4/small is in two rows",
    ),
    (
        "unit with no format",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", unit = "ms" }'),),
        "table[0].columns[0].unit is not allowed here",
    ),
    (
        "duration in KB",
        SAMPLE,
        (
            (
                FIRST_COLUMN,
                '{ head = "Time", metric = "time_ns", format = "duration", unit = "KB" }',
            ),
        ),
        "table[0].columns[0].unit must be one of s, ms, us, ns",
    ),
    (
        "interval in sec",
        SAMPLE,
        (
            (
                SECOND_COLUMN,
                '{ head = "95% interval", metric = "time_ns", format = "interval", unit = "sec" }',
            ),
        ),
        "table[0].columns[1].unit must be one of s, ms, us, ns, GB, MB, KB, B",
    ),
    (
        "gungraun key of an unknown field",
        SAMPLE,
        ((GUNGRAUN_KEY, 'key = "{name}"'),),
        "source[1].key must be a template of {function}, {id}, {group} and {module}",
    ),
    (
        "rename not an expression",
        SAMPLE,
        ((RENAME, 'rename = [["(", ""]]'),),
        "source[1].rename[0] must be a regular expression",
    ),
    # re.compile refuses these by OverflowError and RecursionError, and not by re.error
    (
        "rename of a repetition too large",
        SAMPLE,
        ((RENAME, 'rename = [["a{4294967296}", ""]]'),),
        "source[1].rename[0] must be a regular expression",
    ),
    (
        "rename of groups nested too deep",
        SAMPLE,
        ((RENAME, 'rename = [["' + "(" * 100_000 + ")" * 100_000 + '", ""]]'),),
        "source[1].rename[0] must be a regular expression",
    ),
    (
        "rename not a pair",
        SAMPLE,
        ((RENAME, 'rename = [["a"]]'),),
        "source[1].rename must be a list of pairs of texts",
    ),
    (
        "rename with a group it lacks",
        SAMPLE,
        ((RENAME, 'rename = [["a", "\\\\1"]]'),),
        "source[1].rename[0] must be a replacement its expression takes",
    ),
    (
        "rename with a named group it lacks",
        SAMPLE,
        ((RENAME, 'rename = [["a", "\\\\g<x>"]]'),),
        "source[1].rename[0] must be a replacement its expression takes",
    ),
    (
        "gungraun key with a format spec",
        SAMPLE,
        ((GUNGRAUN_KEY, 'key = "{function:>3}"'),),
        "source[1].key must be a template of {function}, {id}, {group} and {module}",
    ),
    (
        "over with a tab",
        SAMPLE,
        ((OVER, 'over = ["sm\\tall", "large"]'),),
        "table[0].over must be a list of texts with no tab and no line break",
    ),
    (
        "head with a line break",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "a\\nb", metric = "time_ns" }'),),
        "table[0].columns[0].head must be a text with no tab and no line break",
    ),
    (
        "page above the root",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "../benchmarks.md"'),),
        "page must be a path below the root",
    ),
    (
        "artifact to an absolute path",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "/tmp/bounds.tsv"'),),
        "artifact[0].to must be a path below the root",
    ),
    # a ":" names a drive on Windows (docs/spec.md, "The rules")
    (
        "page on a drive",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "C:/benchmarks.md"'),),
        "page must be a path below the root",
    ),
    (
        "images with a colon",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/trend:x"'),),
        "images must be a path below the root",
    ),
    (
        "artifact to a drive with no slash",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "C:bounds.tsv"'),),
        "artifact[0].to must be a path below the root",
    ),
    # rows of the wrong type are rows, so neither labels nor "{row}" is refused for them
    (
        "pivot with rows, rows not a list",
        PIVOT_ROWS,
        (
            (
                """rows = [
  { key = "t4", label = ["threshold 4"] },
  { key = "top10", label = ["`top(10)`"] },
]
""",
                'rows = "x"\n',
            ),
        ),
        "table[0].rows must be a list of tables",
    ),
    (
        "key with an empty slug",
        SAMPLE,
        ((SECOND_ROW, '{ key = "/{}", label = ["`top(10)`"] }'), (OVER, 'over = ["-"]')),
        "table[0].rows[1].key must be a key with a letter or a digit",
    ),
    (
        "id with a capital",
        SAMPLE,
        ((SEARCH_ID, 'id = "Search"\n'),),
        "table[0].id must be letters a to z, digits and _",
    ),
    (
        "id used twice",
        SAMPLE,
        (('id = "words"', 'id = "search"'),),
        "the id search is used twice",
    ),
    (
        "id of perfhistory's own",
        SAMPLE,
        (('id = "words"', 'id = "entry"'),),
        "block[0].id is a region of perfhistory's own",
    ),
    (
        "over with no over_head",
        SAMPLE,
        (('over_head = "List"\n', ""),),
        "table[0].over_head is missing",
    ),
    (
        "over_head with no over",
        SAMPLE,
        ((OVER + "\n", ""),),
        "table[0].over_head is not allowed here",
    ),
    (
        "row key with no {}",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4", label = ["threshold 4"] }'),),
        'table[0].rows[0].key must be a key with "{}" once',
    ),
    (
        "row key with {} and no over",
        SAMPLE,
        ((HIDDEN_ROW, '{ key = "inputs/{}" }'),),
        'table[1].rows[0].key must be a key with no "{}"',
    ),
    (
        "label too short",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}", label = [] }'),),
        "table[0].rows[0].label must be a list of 1 texts",
    ),
    (
        "unknown format",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", format = "big" }'),),
        "table[0].columns[0].format must be one of duration, interval, bytes, count, number,"
        " percent, ratio, rate, text, code, trend",
    ),
    ("no columns", SAMPLE, ((FIRST_COLUMNS, "columns = []\n"),), "table[0].columns is missing"),
    (
        "hidden table with labels",
        SAMPLE,
        (("show = false\n", 'show = false\nlabels = ["x"]\n'),),
        "table[1].labels is not allowed here",
    ),
    (
        "hidden table with over_head",
        SAMPLE,
        (
            ("show = false\n", 'show = false\nover = ["small"]\nover_head = "List"\n'),
            (HIDDEN_ROW, '{ key = "inputs/{}" }'),
        ),
        "table[1].over_head is not allowed here",
    ),
    (
        "trend metric with a slash",
        SAMPLE,
        ((TREND_COLUMN, '{ head = "Trend", metric = "time/ns", format = "trend" }'),),
        "table[0].columns[4].metric must be letters, digits and _",
    ),
    (
        "two keys of one slug",
        SAMPLE,
        ((SECOND_ROW, '{ key = "Query/T4/{}", label = ["`top(10)`"] }'),),
        "the keys query/t4/small and Query/T4/small share the trend image name query-t4-small",
    ),
    (
        "key in two rows",
        SAMPLE,
        ((SECOND_ROW, '{ key = "query/t4/{}", label = ["`top(10)`"] }'),),
        "the key query/t4/small is in two rows",
    ),
    (
        "block command empty",
        SAMPLE,
        (('command = "python3 words.py"', 'command = ""'),),
        "block[0].command must be a command",
    ),
    (
        "run command unsplittable",
        SAMPLE,
        ((RUN_LINE, 'command = "echo \'x"'),),
        "run[0].command must be a command",
    ),
    # the five with a "|"
    (
        "over_head with a bar",
        SAMPLE,
        (('over_head = "List"', 'over_head = "a|b"'),),
        'table[0].over_head must be a text with no "|"',
    ),
    (
        "head with a bar",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "a|b", metric = "time_ns" }'),),
        'table[0].columns[0].head must be a text with no "|"',
    ),
    (
        "labels with a bar",
        SAMPLE,
        (('labels = ["Search"]', 'labels = ["a|b"]'),),
        'table[0].labels must be a list of texts with no "|"',
    ),
    (
        "label with a bar",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}", label = ["a|b"] }'),),
        'table[0].rows[0].label must be a list of texts with no "|"',
    ),
    (
        "over with a bar",
        SAMPLE,
        ((OVER, 'over = ["sm|all", "large"]'),),
        'table[0].over must be a list of texts with no "|" and no backtick',
    ),
    (
        "over with a backtick",
        SAMPLE,
        ((OVER, 'over = ["sm`all", "large"]'),),
        'table[0].over must be a list of texts with no "|" and no backtick',
    ),
    # the order of the errors (docs/spec.md, "The errors")
    (
        "parts in the example's order, not the file's",
        SAMPLE,
        (
            (SOURCES, ""),
            (FIRST_TABLE_BLOCK + HIDDEN_TABLE, FIRST_TABLE_BLOCK + HIDDEN_TABLE + SOURCES),
            ('reader = "criterion"', 'reader = "junit"'),
            (SEARCH_ID, 'id = "Search"\n'),
        ),
        "source[0].reader must be one of criterion, gungraun, records",
    ),
    (
        "a table's keys in the example's order, not the file's",
        SAMPLE,
        ((SEARCH_ID + OVER + "\n", 'over = []\nid = "Search"\n'),),
        "table[0].id must be letters a to z, digits and _",
    ),
    (
        "the first unknown key in the file's order",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'zeta = 1\nalpha = 1\npage = "docs/benchmarks.md"\n'),),
        "unknown key zeta",
    ),
    (
        "an unknown key before another fault of its part",
        SAMPLE,
        ((SEARCH_ID, 'id = "Search"\n' + COLOR),),
        "unknown key table[0].color",
    ),
    (
        "of two faults in one value, the first the list names",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query\\tt4", label = ["threshold 4"] }'),),
        "table[0].rows[0].key must be a key with no tab and no line break",
    ),
    (
        "an id used twice before a key in two rows",
        SAMPLE,
        (
            ('id = "words"', 'id = "search"'),
            (SECOND_ROW, '{ key = "query/t4/{}", label = ["`top(10)`"] }'),
        ),
        "the id search is used twice",
    ),
    (
        "a key in two rows before two keys of one slug",
        SAMPLE,
        (
            (SECOND_ROW, '{ key = "Query/T4/{}", label = ["`top(10)`"] }'),
            (HIDDEN_ROW, '{ key = "query/t4/small" }'),
        ),
        "the key query/t4/small is in two rows",
    ),
    # required keys
    ("run with no command", SAMPLE, ((RUN_LINE + "\n", ""),), "run[0].command is missing"),
    (
        "source with no reader",
        SAMPLE,
        (('reader = "criterion"\n', ""),),
        "source[0].reader is missing",
    ),
    ("table with no id", SAMPLE, ((SEARCH_ID, ""),), "table[0].id is missing"),
    (
        "column with no metric",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time" }'),),
        "table[0].columns[0].metric is missing",
    ),
    (
        "row with no key",
        SAMPLE,
        ((FIRST_ROW, '{ label = ["threshold 4"] }'),),
        "table[0].rows[0].key is missing",
    ),
    ("block with no id", SAMPLE, (('id = "words"\n', ""),), "block[0].id is missing"),
    (
        "block with no command",
        SAMPLE,
        (('command = "python3 words.py"\n', ""),),
        "block[0].command is missing",
    ),
    (
        "artifact with no from",
        SAMPLE,
        (('from = "target/bounds.tsv"\n', ""),),
        "artifact[0].from is missing",
    ),
    (
        "artifact with no to",
        SAMPLE,
        (('to = "docs/bounds.tsv"\n', ""),),
        "artifact[0].to is missing",
    ),
    # history, images, and paths
    (
        "history above the root",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "../history.csv"\n',
            ),
        ),
        "history must be a path below the root",
    ),
    (
        "history empty",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "docs/benchmarks.md"\nhistory = ""\n'),),
        "history must be a text that is not empty",
    ),
    (
        "images with a backslash",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs\\\\trend"'),),
        "images must be a path below the root",
    ),
    (
        "page with .. inside",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "docs/../benchmarks.md"'),),
        "page must be a path below the root",
    ),
    # the slug rule in pivot tables, and across tables
    (
        "pivot with no rows, a trend key with an empty slug",
        PIVOT,
        ((PIVOT_TREND_KEY, '{ head = "Trend", key = "/{}"'), (OVER, 'over = ["-"]')),
        "table[0].columns[2].key must be a key with a letter or a digit",
    ),
    (
        "pivot with rows, a trend key with an empty slug",
        PIVOT_ROWS,
        (
            (
                '  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },\n',
                '  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },\n'
                '  { head = "Trend", key = "{row}/{}", metric = "time_ns", format = "trend" },\n',
            ),
            (PIVOT_ROWS_SECOND_ROW, '{ key = "/", label'),
            (OVER, 'over = ["-"]'),
        ),
        "table[0].rows[1].key must be a key with a letter or a digit",
    ),
    (
        "two keys of one slug in two tables",
        SAMPLE,
        ((HIDDEN_TABLE, HIDDEN_TABLE + OTHER_TABLE),),
        "the keys query/t4/small and Query/T4/small share the trend image name query-t4-small",
    ),
    # units
    (
        "bytes in ms",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", format = "bytes", unit = "ms" }'),),
        "table[0].columns[0].unit must be one of GB, MB, KB, B",
    ),
    # "exactly once"
    (
        "row key with {} twice",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/{}/{}", label = ["threshold 4"] }'),),
        'table[0].rows[0].key must be a key with "{}" once',
    ),
    (
        "pivot key with {row} twice",
        PIVOT_ROWS,
        ((PIVOT_ROWS_COLUMN, '{ head = "Time", key = "query/{row}/{row}/{}"'),),
        'table[0].columns[0].key must be a key with "{row}" once',
    ),
    # a source's fields, and the ids of perfhistory's own
    (
        "gungraun key with {{",
        SAMPLE,
        ((GUNGRAUN_KEY, 'key = "{{function}}"'),),
        "source[1].key must be a template of {function}, {id}, {group} and {module}",
    ),
    (
        "per_element not a boolean",
        SAMPLE,
        ((CRITERION_PATH, CRITERION_PATH + 'per_element = "yes"\n'),),
        "source[0].per_element must be true or false",
    ),
    (
        "block id entries",
        SAMPLE,
        (('id = "words"', 'id = "entries"'),),
        "block[0].id is a region of perfhistory's own",
    ),
    (
        "table id entry",
        SAMPLE,
        ((SEARCH_ID, 'id = "entry"\n'),),
        "table[0].id is a region of perfhistory's own",
    ),
    # a value of the wrong type: "a text" is named before the values a text may take
    (
        "reader not a text",
        SAMPLE,
        (('reader = "criterion"', "reader = 1"),),
        "source[0].reader must be a text",
    ),
    (
        "format not a text",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", format = 1 }'),),
        "table[0].columns[0].format must be a text",
    ),
    ("id not a text", SAMPLE, ((SEARCH_ID, "id = 1\n"),), "table[0].id must be a text"),
    (
        "command not a text",
        SAMPLE,
        (('command = "python3 words.py"', "command = 1"),),
        "block[0].command must be a text",
    ),
    ("over a text", SAMPLE, ((OVER, 'over = "small"'),), "table[0].over must be a list of texts"),
    (
        "columns a text",
        SAMPLE,
        ((FIRST_COLUMNS, 'columns = "x"\n'),),
        "table[0].columns must be a list of tables",
    ),
    (
        "label a text",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}", label = "x" }'),),
        "table[0].rows[0].label must be a list of texts",
    ),
    (
        "rename a text",
        SAMPLE,
        ((RENAME, 'rename = "x"'),),
        "source[1].rename must be a list of pairs of texts",
    ),
    (
        "run a text",
        SAMPLE,
        (("[[run]]\n" + RUN_LINE + "\n", 'run = "x"\n'),),
        "run must be a list of tables",
    ),
    # a pattern matched whole, a line break at its end included
    (
        "id with a line break at its end",
        SAMPLE,
        ((SEARCH_ID, 'id = "search\\n"\n'),),
        "table[0].id must be letters a to z, digits and _",
    ),
    (
        "id with a dash",
        SAMPLE,
        ((SEARCH_ID, 'id = "search-x"\n'),),
        "table[0].id must be letters a to z, digits and _",
    ),
    (
        "trend metric with a line break at its end",
        SAMPLE,
        ((TREND_COLUMN, '{ head = "Trend", metric = "time_ns\\n", format = "trend" }'),),
        "table[0].columns[4].metric must be letters, digits and _",
    ),
    # a \r is a line break
    (
        "row key with a CR",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query\\rt4/{}", label = ["threshold 4"] }'),),
        "table[0].rows[0].key must be a key with no tab and no line break",
    ),
    (
        "head with a CR",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "a\\rb", metric = "time_ns" }'),),
        "table[0].columns[0].head must be a text with no tab and no line break",
    ),
    (
        "over with a CR",
        SAMPLE,
        ((OVER, 'over = ["sm\\rall", "large"]'),),
        "table[0].over must be a list of texts with no tab and no line break",
    ),
    # a pivot table with no over
    (
        "pivot with no over, key with {}",
        PIVOT_NO_OVER,
        ((PIVOT_FIRST_KEY.replace("{}", "small"), PIVOT_FIRST_KEY),),
        'table[0].columns[0].key must be a key with no "{}"',
    ),
    # a row's label
    (
        "label too long",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t4/{}", label = ["a", "b"] }'),),
        "table[0].rows[0].label must be a list of 1 texts",
    ),
    (
        "label in a table with no labels",
        SAMPLE,
        ((HIDDEN_TABLE, HIDDEN_TABLE + LABELLED_TABLE),),
        "table[2].rows[0].label must be a list of 0 texts",
    ),
    # a unit beside a format that takes none
    (
        "count in ms",
        SAMPLE,
        (
            (
                '{ head = "Instructions", metric = "instructions", format = "count" }',
                '{ head = "Instructions", metric = "instructions", format = "count", unit = "ms" }',
            ),
        ),
        "table[0].columns[2].unit is not allowed here",
    ),
    # malformed templates, commands and renames
    (
        "gungraun key with an open brace",
        SAMPLE,
        ((GUNGRAUN_KEY, 'key = "{function"'),),
        "source[1].key must be a template of {function}, {id}, {group} and {module}",
    ),
    (
        "gungraun key with a close brace",
        SAMPLE,
        ((GUNGRAUN_KEY, 'key = "a}"'),),
        "source[1].key must be a template of {function}, {id}, {group} and {module}",
    ),
    (
        "block command of spaces",
        SAMPLE,
        (('command = "python3 words.py"', 'command = "   "'),),
        "block[0].command must be a command",
    ),
    (
        "rename of three texts",
        SAMPLE,
        ((RENAME, 'rename = [["a", "b", "c"]]'),),
        "source[1].rename must be a list of pairs of texts",
    ),
    (
        "rename of a number",
        SAMPLE,
        ((RENAME, 'rename = [[1, "b"]]'),),
        "source[1].rename must be a list of pairs of texts",
    ),
    # ids used twice, and the whole file's conditions after every part
    (
        "id of two tables",
        SAMPLE,
        (('id = "inputs"', 'id = "search"'),),
        "the id search is used twice",
    ),
    (
        "an artifact's fault before an id used twice",
        SAMPLE,
        (('id = "words"', 'id = "search"'), ('to = "docs/bounds.tsv"', 'to = "/tmp/bounds.tsv"')),
        "artifact[0].to must be a path below the root",
    ),
    # no two of the paths that perfhistory writes are one, each as posixpath.normpath gives it
    (
        "artifact to the history",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/./history.csv"'),),
        "artifact[0].to is the same path as history",
    ),
    (
        "artifact to the page",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/benchmarks.md"'),),
        "artifact[0].to is the same path as page",
    ),
    (
        "history the page",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "docs//benchmarks.md"\n',
            ),
        ),
        "history is the same path as page",
    ),
    (
        "the page where the history is by default",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "docs/history.csv"\n'),),
        "history is the same path as page",
    ),
    (
        "two artifacts of one to",
        SAMPLE,
        (
            (
                'to = "docs/bounds.tsv"',
                'to = "docs/bounds.tsv"\n\n[[artifact]]\nfrom = "target/memory.tsv"\n'
                'to = "./docs/bounds.tsv"',
            ),
        ),
        "artifact[1].to is the same path as artifact[0].to",
    ),
    # a path's case is folded, a path and its `.tmp` are one file, none is the same path as
    # perfhistory.toml, and no artifact's `to` is in images (docs/spec.md, "The rules")
    (
        "artifact to the history in another case",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "Docs/History.csv"'),),
        "artifact[0].to is the same path as history",
    ),
    (
        "artifact to the history's .tmp",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/history.csv.tmp"'),),
        "artifact[0].to is the same path as the .tmp file of history",
    ),
    (
        "the history an artifact's .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "docs/./bounds.tsv.TMP"\n',
            ),
        ),
        "history is the same path as the .tmp file of artifact[0].to",
    ),
    (
        "the page the .tmp of the history by default",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "docs/history.csv.tmp"\n'),),
        "page is the same path as the .tmp file of history",
    ),
    (
        "artifact to perfhistory.toml",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "perfhistory.toml"'),),
        "artifact[0].to is the same path as perfhistory.toml",
    ),
    (
        "history perfhistory.toml",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "./perfhistory.toml"\n',
            ),
        ),
        "history is the same path as perfhistory.toml",
    ),
    (
        "page perfhistory.toml in another case",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "PerfHistory.toml"\n'),),
        "page is the same path as perfhistory.toml",
    ),
    (
        "artifact in images",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/trend/bounds.tsv"'),),
        "artifact[0].to is inside images",
    ),
    (
        "artifact in images in another case",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "Docs/Trend/x/bounds.tsv"'),),
        "artifact[0].to is inside images",
    ),
    (
        "artifact the images' directory",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/trend/"'),),
        "images is the same path as artifact[0].to",
    ),
    (
        "artifact in images that is the root",
        SAMPLE,
        (('images = "docs/trend"', 'images = "."'),),
        "artifact[0].to is inside images",
    ),
    (
        "perfhistory.toml before inside images",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "."'),
            ('to = "docs/bounds.tsv"', 'to = "perfhistory.toml"'),
        ),
        "artifact[0].to is the same path as perfhistory.toml",
    ),
    (
        "an artifact the history before inside images",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "docs"'),
            ('to = "docs/bounds.tsv"', 'to = "docs/history.csv"'),
        ),
        "artifact[0].to is the same path as history",
    ),
    (
        # artifact[1].to has history as its .tmp, and is the .tmp of artifact[0].to
        "the first path before it that is one",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "docs/a.tmp.tmp"\n',
            ),
            (
                'to = "docs/bounds.tsv"',
                'to = "docs/a"\n\n[[artifact]]\nfrom = "target/memory.tsv"\nto = "docs/a.tmp"',
            ),
        ),
        "history is the same path as the .tmp file of artifact[1].to",
    ),
    # no place is inside another (docs/spec.md, "The rules")
    (
        "artifact inside the history",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/history.csv/x"'),),
        "artifact[0].to is inside history",
    ),
    (
        "history inside an artifact",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "docs/bounds.tsv/history.csv"\n',
            ),
        ),
        "history is inside artifact[0].to",
    ),
    (
        "history inside the page in another case",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/benchmarks.md"\nhistory = "Docs/Benchmarks.md/h.csv"\n',
            ),
        ),
        "history is inside page",
    ),
    (
        "artifact holding the page and the history",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "images/trend"'),
            ('to = "docs/bounds.tsv"', 'to = "Docs"'),
        ),
        "page is inside artifact[0].to",
    ),
    (
        "artifact inside another artifact",
        SAMPLE,
        (
            (
                'to = "docs/bounds.tsv"',
                'to = "docs/x"\n\n[[artifact]]\nfrom = "target/memory.tsv"\nto = "docs/x/y"',
            ),
        ),
        "artifact[1].to is inside artifact[0].to",
    ),
    (
        "artifact holding another artifact",
        SAMPLE,
        (
            (
                'to = "docs/bounds.tsv"',
                'to = "docs/x/y"\n\n[[artifact]]\nfrom = "target/memory.tsv"\nto = "docs/./x"',
            ),
        ),
        "artifact[0].to is inside artifact[1].to",
    ),
    (
        "artifact holding images",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "out/a/trend"'),
            ('to = "docs/bounds.tsv"', 'to = "Out/A"'),
        ),
        "images is inside artifact[0].to",
    ),
    (
        "the page inside an artifact before the artifact holding images",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs"'),),
        "page is inside artifact[0].to",
    ),
    (
        "two keys of one slug before a path written twice",
        SAMPLE,
        (
            (SECOND_ROW, '{ key = "Query/T4/{}", label = ["`top(10)`"] }'),
            ('to = "docs/bounds.tsv"', 'to = "docs/history.csv"'),
        ),
        "the keys query/t4/small and Query/T4/small share the trend image name query-t4-small",
    ),
    # a file written is not the root itself (docs/spec.md, "The rules")
    (
        "page the root",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "."'),),
        "page must be a path below the root",
    ),
    (
        "page the root with a slash",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "./"'),),
        "page must be a path below the root",
    ),
    (
        "history the root",
        SAMPLE,
        (with_history("."),),
        "history must be a path below the root",
    ),
    (
        "artifact the root",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "./."'),),
        "artifact[0].to must be a path below the root",
    ),
    # images is not the page or the history, nor inside either, and neither is an image's path
    (
        "images the page",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/benchmarks.md"'),),
        "images is the same path as page",
    ),
    (
        "an artifact the page before images the page",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "docs/benchmarks.md"'),
            ('to = "docs/bounds.tsv"', 'to = "docs/benchmarks.md"'),
        ),
        "artifact[0].to is the same path as page",
    ),
    (
        "images the page by default",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "docs/images"'),
            ('images = "docs/trend"\n', ""),
        ),
        "images is the same path as page",
    ),
    (
        "images the history in another case",
        SAMPLE,
        (('images = "docs/trend"', 'images = "Docs/History.csv"'),),
        "images is the same path as history",
    ),
    (
        "images inside the page",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/benchmarks.md/trend"'),),
        "images is inside page",
    ),
    (
        "images inside the history",
        SAMPLE,
        (with_history("docs/h"), ('images = "docs/trend"', 'images = "docs/h/t"')),
        "images is inside history",
    ),
    (
        "history an image's path",
        SAMPLE,
        (with_history("docs/trend/query-t4-small.time_ns.svg"),),
        "history is an image's path",
    ),
    (
        "history an image's path in another case",
        SAMPLE,
        (with_history("Docs/Trend/H.SVG"),),
        "history is an image's path",
    ),
    (
        "page an image's path in images that is the root",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "x.svg"'),
            ('images = "docs/trend"', 'images = "."'),
        ),
        "page is an image's path",
    ),
    # images is not the same path as a file's .tmp file or perfhistory.toml, nor inside either
    # (docs/spec.md, "The rules")
    (
        "images the history's .tmp",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/history.csv.tmp"'),),
        "images is the same path as the .tmp file of history",
    ),
    (
        "images inside the page's .tmp",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/benchmarks.md.tmp/t"'),),
        "images is inside the .tmp file of page",
    ),
    (
        "images an artifact's .tmp",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/bounds.tsv.tmp"'),),
        "images is the same path as the .tmp file of artifact[0].to",
    ),
    (
        "images perfhistory.toml",
        SAMPLE,
        (('images = "docs/trend"', 'images = "perfhistory.toml"'),),
        "images is the same path as perfhistory.toml",
    ),
    (
        "images inside perfhistory.toml in another case",
        SAMPLE,
        (('images = "docs/trend"', 'images = "PerfHistory.toml/t"'),),
        "images is inside perfhistory.toml",
    ),
    # the order of the places (docs/spec.md, "The errors")
    (
        "the page perfhistory.toml before images that is",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "perfhistory.toml"'),
            ('images = "docs/trend"', 'images = "perfhistory.toml"'),
        ),
        "page is the same path as perfhistory.toml",
    ),
    (
        "the page the history's .tmp before images the history",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/x.tmp"\nhistory = "docs/x"\n',
            ),
            ('images = "docs/trend"', 'images = "docs/x"'),
        ),
        "page is the same path as the .tmp file of history",
    ),
    (
        "the history the page's .tmp before images the history's .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/a"\nhistory = "docs/a.tmp"\n',
            ),
            ('images = "docs/trend"', 'images = "docs/a.tmp.tmp"'),
        ),
        "history is the same path as the .tmp file of page",
    ),
    (
        "the page the history's .tmp before the history an image's path",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/trend/a.svg.tmp"\nhistory = "docs/trend/a.svg"\n',
            ),
        ),
        "page is the same path as the .tmp file of history",
    ),
    # neither the page nor the history is inside an image's path (docs/spec.md, "The rules")
    (
        "history inside an image's path",
        SAMPLE,
        (with_history("docs/trend/query-t4-small.time_ns.svg/history.csv"),),
        "history is inside an image's path",
    ),
    (
        "page inside an image's path in another case in images that is the root",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "X.SVG/benchmarks.md"'),
            ('images = "docs/trend"', 'images = "."'),
        ),
        "page is inside an image's path",
    ),
    # the order of the places, and a path's own fault before them (docs/spec.md, "The errors")
    (
        "the page the history's .tmp before images inside the history",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/h.tmp"\nhistory = "docs/h"\n',
            ),
            ('images = "docs/trend"', 'images = "docs/h/t"'),
        ),
        "page is the same path as the .tmp file of history",
    ),
    (
        "the history the page's .tmp before images inside the history's .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/a"\nhistory = "docs/a.tmp"\n',
            ),
            ('images = "docs/trend"', 'images = "docs/a.tmp.tmp/t"'),
        ),
        "history is the same path as the .tmp file of page",
    ),
    (
        "history the root before images the page",
        SAMPLE,
        (with_history("."), ('images = "docs/trend"', 'images = "docs/benchmarks.md"')),
        "history must be a path below the root",
    ),
    # no place is inside a file's .tmp file (docs/spec.md, "The rules")
    (
        "the page inside the history's .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/h.tmp/benchmarks.md"\nhistory = "docs/h"\n',
            ),
        ),
        "page is inside the .tmp file of history",
    ),
    (
        "artifact inside the history's .tmp in another case",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "Docs/History.csv.TMP/x"'),),
        "artifact[0].to is inside the .tmp file of history",
    ),
    # the places in their order, images the last of them (docs/spec.md, "The errors")
    (
        "the history the page before images an artifact's .tmp",
        SAMPLE,
        (
            with_history("docs/benchmarks.md"),
            ('images = "docs/trend"', 'images = "docs/bounds.tsv.tmp"'),
        ),
        "history is the same path as page",
    ),
    (
        "the history the page before images perfhistory.toml",
        SAMPLE,
        (
            with_history("docs/benchmarks.md"),
            ('images = "docs/trend"', 'images = "perfhistory.toml"'),
        ),
        "history is the same path as page",
    ),
    (
        "the history the page before an artifact perfhistory.toml",
        SAMPLE,
        (
            with_history("docs/benchmarks.md"),
            ('to = "docs/bounds.tsv"', 'to = "perfhistory.toml"'),
        ),
        "history is the same path as page",
    ),
    (
        "an artifact the history before images the page",
        SAMPLE,
        (
            ('images = "docs/trend"', 'images = "docs/benchmarks.md"'),
            ('to = "docs/bounds.tsv"', 'to = "docs/history.csv"'),
        ),
        "artifact[0].to is the same path as history",
    ),
    # images inside an artifact's .tmp file (docs/spec.md, "The rules")
    (
        "images inside an artifact's .tmp",
        SAMPLE,
        (('images = "docs/trend"', 'images = "docs/bounds.tsv.tmp/t"'),),
        "images is inside the .tmp file of artifact[0].to",
    ),
    # no place is inside perfhistory.toml (docs/spec.md, "The rules")
    (
        "page inside perfhistory.toml",
        SAMPLE,
        (('page = "docs/benchmarks.md"', 'page = "perfhistory.toml/benchmarks.md"'),),
        "page is inside perfhistory.toml",
    ),
    (
        "artifact inside perfhistory.toml in another case",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "PerfHistory.toml/x"'),),
        "artifact[0].to is inside perfhistory.toml",
    ),
    # a tab or a line break in an over_head and in a pivot column's key (docs/spec.md,
    # "The rules")
    (
        "over_head with a tab",
        SAMPLE,
        (('over_head = "List"', 'over_head = "a\\tb"'),),
        "table[0].over_head must be a text with no tab and no line break",
    ),
    (
        "pivot key with a line break",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "query\\nt4/{}"'),),
        "table[0].columns[0].key must be a key with no tab and no line break",
    ),
    # texts that are not empty
    (
        "source path empty",
        SAMPLE,
        ((CRITERION_PATH, 'path = ""\n'),),
        "source[0].path must be a text that is not empty",
    ),
    (
        "pivot key empty",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = ""'),),
        "table[0].columns[0].key must be a text that is not empty",
    ),
    (
        "artifact from empty",
        SAMPLE,
        (('from = "target/bounds.tsv"', 'from = ""'),),
        "artifact[0].from must be a text that is not empty",
    ),
    (
        "artifact to empty",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = ""'),),
        "artifact[0].to must be a text that is not empty",
    ),
    # two keys of one slug that a pivot table's trend column shows, in two of its rows
    (
        "two keys of one slug in a pivot table",
        PIVOT,
        (
            (OVER, 'over = ["small", "Small"]'),
            (PIVOT_TREND_KEY, '{ head = "Trend", key = "query/top10/x/{}"'),
        ),
        "the keys query/top10/x/small and query/top10/x/Small share the trend image name"
        " query-top10-x-small",
    ),
    # a block and an artifact of the wrong type
    (
        "block a text",
        SAMPLE,
        (
            ('[[block]]\nid = "words"\ncommand = "python3 words.py"\n', ""),
            ('page = "docs/benchmarks.md"\n', 'page = "docs/benchmarks.md"\nblock = "x"\n'),
        ),
        "block must be a list of tables",
    ),
    (
        "artifact a text",
        SAMPLE,
        (
            ('[[artifact]]\nfrom = "target/bounds.tsv"\nto = "docs/bounds.tsv"\n', ""),
            ('page = "docs/benchmarks.md"\n', 'page = "docs/benchmarks.md"\nartifact = "x"\n'),
        ),
        "artifact must be a list of tables",
    ),
    # a value of the wrong type
    (
        "over_head not a text",
        SAMPLE,
        (('over_head = "List"', "over_head = 1"),),
        "table[0].over_head must be a text",
    ),
    (
        "pivot key not a text",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = 1'),),
        "table[0].columns[0].key must be a text",
    ),
    (
        "unit not a text",
        SAMPLE,
        ((FIRST_COLUMN, '{ head = "Time", metric = "time_ns", format = "duration", unit = 1 }'),),
        "table[0].columns[0].unit must be a text",
    ),
    # the mutation gate's cases
    (
        "gungraun key not a text",
        SAMPLE,
        ((GUNGRAUN_KEY, "key = 1"),),
        "source[1].key must be a text",
    ),
    (
        "records command blank",
        SAMPLE,
        ((RECORDS_PATH, 'command = "   "\n'),),
        "source[2].command must be a command",
    ),
    (
        "labels with a tab",
        SAMPLE,
        (('labels = ["Search"]', 'labels = ["Sea\\trch"]'),),
        "table[0].labels must be a list of texts with no tab and no line break",
    ),
    # the old key, trends, looked for as an unknown key is, in the file's order among them
    # (docs/spec.md, "The errors")
    (
        "trends",
        SAMPLE,
        ((IMAGES, 'trends = "docs/trend"\n'),),
        "trends is named images since 0.2.0",
    ),
    (
        # whatever its value: the old key is reported for its name
        "trends beside images",
        SAMPLE,
        ((IMAGES, IMAGES + "trends = 1\n"),),
        "trends is named images since 0.2.0",
    ),
    (
        "an unknown key before trends",
        SAMPLE,
        ((IMAGES, 'colour = "red"\ntrends = "docs/trend"\n'),),
        "unknown key colour",
    ),
    (
        "trends before an unknown key",
        SAMPLE,
        ((IMAGES, 'trends = "docs/trend"\ncolour = "red"\n'),),
        "trends is named images since 0.2.0",
    ),
    # below the top level, trends is a key that is not known as any other is
    (
        "trends in a run",
        SAMPLE,
        ((RUN_LINE + "\n", RUN_LINE + '\ntrends = "x"\n'),),
        "unknown key run[0].trends",
    ),
    # images' own faults of its type and its emptiness, which a directory has as a file does
    # (docs/spec.md, "The rules")
    ("images a number", SAMPLE, ((IMAGES, "images = 1\n"),), "images must be a text"),
    (
        "images empty",
        SAMPLE,
        ((IMAGES, 'images = ""\n'),),
        "images must be a text that is not empty",
    ),
    # explorer's own faults (docs/spec.md, "The rules" and "The errors")
    (
        "explorer a number",
        SAMPLE,
        ((IMAGES, IMAGES + "explorer = 1\n"),),
        "explorer must be a text",
    ),
    ("explorer empty", SAMPLE, (with_explorer(""),), "explorer must be a text that is not empty"),
    ("explorer absolute", SAMPLE, (with_explorer("/x"),), EXPLORER_BELOW),
    ("explorer with a backslash", SAMPLE, (with_explorer("a\\\\b"),), EXPLORER_BELOW),
    ("explorer on a drive", SAMPLE, (with_explorer("C:/x"),), EXPLORER_BELOW),
    ("explorer above the root", SAMPLE, (with_explorer("../x"),), EXPLORER_BELOW),
    # a part that is .. after the first, and a colon that names no drive
    ("explorer with .. inside", SAMPLE, (with_explorer("a/../b"),), EXPLORER_BELOW),
    ("explorer with a colon", SAMPLE, (with_explorer("docs/a:b"),), EXPLORER_BELOW),
    ("explorer the root", SAMPLE, (with_explorer("."),), EXPLORER_BELOW),
    ("explorer the root with a slash", SAMPLE, (with_explorer("./"),), EXPLORER_BELOW),
    # explorer is checked where its TOML key stands, after images and before the runs, whatever
    # the file's order (docs/spec.md, "The errors")
    (
        "a faulty explorer before a run's missing command",
        SAMPLE,
        (with_explorer("/x"), (RUN_LINE + "\n", "")),
        EXPLORER_BELOW,
    ),
    (
        "a faulty images before a faulty explorer",
        SAMPLE,
        ((IMAGES, 'explorer = "/x"\nimages = "/x"\n'),),
        "images must be a path below the root",
    ),
    # explorer is a place, a file, after the artifacts and before images (docs/spec.md,
    # "The rules")
    (
        "explorer perfhistory.toml",
        SAMPLE,
        (with_explorer("perfhistory.toml"),),
        "explorer is the same path as perfhistory.toml",
    ),
    (
        "explorer the page",
        SAMPLE,
        (with_explorer("docs/benchmarks.md"),),
        "explorer is the same path as page",
    ),
    (
        "explorer the history in another case",
        SAMPLE,
        (with_explorer("Docs/./History.csv"),),
        "explorer is the same path as history",
    ),
    (
        "explorer an artifact",
        SAMPLE,
        (with_explorer("docs/bounds.tsv"),),
        "explorer is the same path as artifact[0].to",
    ),
    (
        "explorer the history's .tmp",
        SAMPLE,
        (with_explorer("docs/history.csv.tmp"),),
        "explorer is the same path as the .tmp file of history",
    ),
    (
        "an artifact the explorer's .tmp",
        SAMPLE,
        (with_explorer("out/e.html"), ('to = "docs/bounds.tsv"', 'to = "out/e.html.tmp"')),
        "artifact[0].to is the same path as the .tmp file of explorer",
    ),
    (
        "explorer inside perfhistory.toml in another case",
        SAMPLE,
        (with_explorer("PerfHistory.toml/e.html"),),
        "explorer is inside perfhistory.toml",
    ),
    (
        "explorer inside the page",
        SAMPLE,
        (with_explorer("docs/benchmarks.md/e.html"),),
        "explorer is inside page",
    ),
    (
        "the page inside explorer",
        SAMPLE,
        (with_explorer("Docs"),),
        "page is inside explorer",
    ),
    (
        "an artifact inside explorer",
        SAMPLE,
        (with_explorer("out"), ('to = "docs/bounds.tsv"', 'to = "out/bounds.tsv"')),
        "artifact[0].to is inside explorer",
    ),
    (
        "explorer inside the page's .tmp",
        SAMPLE,
        (with_explorer("docs/benchmarks.md.tmp/e.html"),),
        "explorer is inside the .tmp file of page",
    ),
    (
        "an artifact inside the explorer's .tmp",
        SAMPLE,
        (with_explorer("out/e.html"), ('to = "docs/bounds.tsv"', 'to = "out/e.html.tmp/x"')),
        "artifact[0].to is inside the .tmp file of explorer",
    ),
    (
        "explorer inside images",
        SAMPLE,
        (with_explorer("docs/trend/index.html"),),
        "explorer is inside images",
    ),
    (
        "explorer inside images in another case",
        SAMPLE,
        (with_explorer("Docs/Trend/sub/index.html"),),
        "explorer is inside images",
    ),
    # not inside images at all, so its being an image's path is no other message
    (
        "explorer an image's path",
        SAMPLE,
        (with_explorer("docs/trend/e.svg"),),
        "explorer is inside images",
    ),
    (
        "explorer inside images that is the root",
        SAMPLE,
        (with_explorer("e.html"), (IMAGES, 'images = "."\n'), (ARTIFACT, "")),
        "explorer is inside images",
    ),
    (
        "images explorer",
        SAMPLE,
        (with_explorer("docs/trend"),),
        "images is the same path as explorer",
    ),
    (
        "images the explorer's .tmp",
        SAMPLE,
        (with_explorer("out/e.html"), (IMAGES, 'images = "out/e.html.tmp"\n')),
        "images is the same path as the .tmp file of explorer",
    ),
    (
        "images inside explorer",
        SAMPLE,
        (with_explorer("out/e.html"), (IMAGES, 'images = "out/e.html/img"\n')),
        "images is inside explorer",
    ),
    (
        "images inside the explorer's .tmp",
        SAMPLE,
        (with_explorer("out/e.html"), (IMAGES, 'images = "out/e.html.tmp/img"\n')),
        "images is inside the .tmp file of explorer",
    ),
    # the order of the places, explorer after the artifacts and before images (docs/spec.md,
    # "The errors")
    (
        "an artifact the page before explorer the page",
        SAMPLE,
        (
            with_explorer("docs/benchmarks.md"),
            ('to = "docs/bounds.tsv"', 'to = "docs/benchmarks.md"'),
        ),
        "artifact[0].to is the same path as page",
    ),
    (
        "explorer the page before images the page",
        SAMPLE,
        (with_explorer("docs/benchmarks.md"), (IMAGES, 'images = "docs/benchmarks.md"\n')),
        "explorer is the same path as page",
    ),
    # explorer after every artifact, and not only the first: the second artifact's fault, the
    # history, comes before explorer's, the page
    (
        "a second artifact the history before explorer the page",
        SAMPLE,
        (
            with_explorer("docs/benchmarks.md"),
            (
                ARTIFACT,
                ARTIFACT + '\n[[artifact]]\nfrom = "target/bounds.tsv"\nto = "docs/history.csv"\n',
            ),
        ),
        "artifact[1].to is the same path as history",
    ),
    ("not TOML", "page =", (), None),
]


@pytest.mark.parametrize(
    ("text", "changes", "problem"),
    [case[1:] for case in ERRORS],
    ids=[case[0] for case in ERRORS],
)
def test_errors(text: str, changes: tuple[tuple[str, str], ...], problem: str | None) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(changed(text, *changes))
    if problem is None:
        # docs/spec.md, "The errors": the message of the parser, tomllib
        with pytest.raises(tomllib.TOMLDecodeError) as parsed:
            tomllib.loads(changed(text, *changes))
        assert str(error.value) == f"perfhistory.toml: {parsed.value}"
    else:
        assert str(error.value) == f"perfhistory.toml: {problem}"


def test_a_file_that_is_not_utf8(tmp_path: Path) -> None:
    # docs/spec.md, "The errors": a file that is not UTF-8 is not TOML
    content = b'page = "caf\xe9.md"\n'
    (tmp_path / "perfhistory.toml").write_bytes(content)
    with pytest.raises(PerfhistoryError) as error:
        load_settings(tmp_path)
    # the decoder's message
    with pytest.raises(UnicodeDecodeError) as decoded:
        content.decode("utf-8")
    assert str(error.value) == f"perfhistory.toml: {decoded.value}"


# The property test of the paths written (docs/spec.md, "The rules"): a model of the places,
# written from the rule's terms and not from its order, against `read_settings`.

# The parts of a path: a .tmp file's name, an image's name, the settings' name, and each in
# another case.
PATH_PARTS = (
    "a",
    "B",
    "x",
    "a.tmp",
    "b.tmp.tmp",
    "a.svg",
    "A.SVG",
    "a.svg.tmp",
    "perfhistory.toml",
    "Perfhistory.toml.tmp",
)


@st.composite
def paths(draw: st.DrawFn) -> str:
    """A path below the root of one to three parts, sometimes as `./x` or `x//y`."""
    path = "/".join(draw(st.lists(st.sampled_from(PATH_PARTS), min_size=1, max_size=3)))
    if draw(st.booleans()):
        path = path.replace("/", "//", 1)
    if draw(st.booleans()):
        path = f"./{path}"
    return path


@st.composite
def images_paths(draw: st.DrawFn) -> str:
    """`images`: the root, as `.` or `./`, in about one draw in ten, and otherwise a path.

    Every artifact's `to` is inside the root, so a root drawn as often as a path would leave few
    examples that load with an artifact.
    """
    if draw(st.integers(0, 9)) == 5:  # not 0 or 9, which hypothesis draws more often
        return draw(st.sampled_from([".", "./"]))
    return draw(paths())


# A problem of the paths names a place first, in 0.1.0's wording and in the rule's
# (docs/spec.md, "The errors"), so a refusal by another rule is told from it.
PLACE_PROBLEM = re.compile(
    r"perfhistory\.toml: (perfhistory\.toml|page|history|artifact\[\d+\]\.to|explorer|images) is "
)


def compared(path: str) -> str:
    """A path as it is compared: normalized, and its case folded."""
    return posixpath.normpath(path).casefold()


def is_inside(path: str, outer: str) -> bool:
    """Whether a compared path is inside the compared `outer`: below it, or any path but `.`."""
    return (outer == "." and path != ".") or path.startswith(f"{outer}/")


def image_path(path: str, images: str) -> str | None:
    """`"is"` of a compared path that is an image's path, `"inside"` of one inside one, or None."""
    if images == ".":
        rest = path
    elif is_inside(path, images):
        rest = path[len(images) + 1 :]
    else:
        return None
    first, *others = rest.split("/")
    if not first.endswith(".svg"):
        return None
    return "inside" if others else "is"


def model_refuses(
    page: str, history: str, images: str, tos: list[str], explorer: str | None
) -> bool:
    """Whether a model of the places written refuses these paths."""
    given = [explorer] if explorer is not None else []
    files = [compared(path) for path in (page, history, *tos, *given)]
    # what each place claims: perfhistory.toml itself, and a file its path and its .tmp file
    claims = [["perfhistory.toml"]] + [[path, f"{path}.tmp"] for path in files]
    folder = compared(images)
    for i, these in enumerate(claims):
        for j, those in enumerate(claims):
            if i != j and any(a == b or is_inside(a, b) for a in these for b in those):
                return True
    if any(folder == claim or is_inside(folder, claim) for these in claims for claim in these):
        return True
    # each artifact's `to` and the explorer: nowhere inside images
    if any(is_inside(path, folder) for path in files[2:]):
        return True
    return any(image_path(path, folder) is not None for path in files[:2])


@settings(max_examples=1000, deadline=None)
@given(
    page=paths(),
    history=paths(),
    images=images_paths(),
    tos=st.lists(paths(), max_size=2),
    explorer=st.none() | paths(),
)
def test_the_paths_written_are_refused_as_a_model_refuses_them(
    page: str, history: str, images: str, tos: list[str], explorer: str | None
) -> None:
    explorer_line = f'explorer = "{explorer}"\n' if explorer is not None else ""
    text = (
        f'page = "{page}"\nhistory = "{history}"\nimages = "{images}"\n{explorer_line}\n'
        '[[source]]\nreader = "criterion"\npath = "target/criterion"\n\n'
        '[[table]]\nid = "inputs"\nshow = false\nrows = [{ key = "inputs/small" }]\n'
    ) + "".join(f'\n[[artifact]]\nfrom = "target/bounds.tsv"\nto = "{to}"\n' for to in tos)
    try:
        loaded = read_settings(text)
    except PerfhistoryError as error:
        assert PLACE_PROBLEM.match(str(error)), str(error)
        assert model_refuses(page, history, images, tos, explorer), str(error)
    else:
        assert not model_refuses(page, history, images, tos, explorer)
        assert (loaded.page, loaded.history, loaded.images) == (page, history, images)
        assert [artifact.to for artifact in loaded.artifacts] == tos
        assert loaded.explorer == explorer
