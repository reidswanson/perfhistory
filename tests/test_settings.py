"""Tests of `settings`, from `docs/spec.md`, "The settings", and the plan's cases of `settings`."""

import json
import re
import tomllib
from importlib.resources import files
from pathlib import Path

import pytest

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

SAMPLE_ROOT = Path(__file__).parent / "sample"
SAMPLE = (SAMPLE_ROOT / "perfhistory.toml").read_text(encoding="utf-8")


def changed(text: str, *changes: tuple[str, str]) -> str:
    """`text` with each `old` replaced by its `new`, each `old` found exactly once."""
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def with_history(path: str) -> tuple[str, str]:
    """The change to the sample's file that gives it `history = "{path}"` after its page."""
    return ('page = "docs/benchmarks.md"\n', f'page = "docs/benchmarks.md"\nhistory = "{path}"\n')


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

FIRST_COLUMNS = """columns = [
  { head = "Time", metric = "time_ns" },
  { head = "95% interval", metric = "time_ns", format = "interval" },
  { head = "Instructions", metric = "instructions", format = "count" },
  { head = "Peak", metric = "peak_bytes" },
  { head = "Trend", metric = "time_ns", format = "trend" },
]
"""

FIRST_ROWS = """rows = [
  { key = "query/t4/{}", label = ["threshold 4"] },
  { key = "query/top10/{}", label = ["`top(10)`"] },
]
"""

FIRST_TABLE = (
    """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
"""
    + FIRST_COLUMNS
    + FIRST_ROWS
    + "\n"
)

HIDDEN_TABLE = """[[table]]
id = "inputs"
show = false
rows = [{ key = "inputs/small" }]

"""

RUN_LINE = next(line for line in SAMPLE.splitlines() if line.startswith('command = "python3 -c'))

# The plan's pivot file: the sample's with its first table made this one.
PIVOT = changed(
    SAMPLE,
    (
        FIRST_TABLE,
        """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
columns = [
  { head = "Threshold 4", key = "query/t4/{}", metric = "time_ns" },
  { head = "`top(10)`", key = "query/top10/{}", metric = "time_ns", format = "duration", unit = "us" },
  { head = "Trend", key = "query/t4/{}", metric = "time_ns", format = "trend" },
]

""",
    ),
)

# The plan's pivot file with rows.
PIVOT_ROWS = changed(
    SAMPLE,
    (
        FIRST_TABLE,
        """[[table]]
id = "search"
over = ["small", "large"]
over_head = "List"
labels = ["Search"]
columns = [
  { head = "Time", key = "query/{row}/{}", metric = "time_ns" },
]
rows = [
  { key = "t4", label = ["threshold 4"] },
  { key = "top10", label = ["`top(10)`"] },
]

""",
    ),
)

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
    trends="docs/trend",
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
        ('trends = "docs/trend"', 'trends = "images/trend"'),
    )
    loaded = read_settings(text)
    assert loaded.history == "data/history.csv"
    assert loaded.trends == "images/trend"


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
    # not written, an artifact beside trends with its name as a prefix, and an artifact whose
    # name is a prefix of trends or of another path's directory are each apart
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
    ("changes", "history", "trends"),
    [
        # in a directory below trends, and so no trend image's path
        ((with_history("docs/trend/sub/h.svg"),), "docs/trend/sub/h.svg", "docs/trend"),
        # in trends, with no image's name
        ((with_history("docs/trend/history.csv"),), "docs/trend/history.csv", "docs/trend"),
        # trends that hold the page and the history
        (
            (
                ('trends = "docs/trend"', 'trends = "docs"'),
                ('to = "docs/bounds.tsv"', 'to = "data/bounds.tsv"'),
            ),
            "docs/history.csv",
            "docs",
        ),
        # tests review 1: in a directory whose name starts with that of trends, and beside trends
        ((with_history("docs/trendy/h.svg"),), "docs/trendy/h.svg", "docs/trend"),
        ((with_history("docs/trend.svg"),), "docs/trend.svg", "docs/trend"),
        # tests review 3: below trends that are the root, with no artifact, which would be in them
        (
            (
                with_history("docs/h.svg"),
                ('trends = "docs/trend"', 'trends = "."'),
                ('\n[[artifact]]\nfrom = "target/bounds.tsv"\nto = "docs/bounds.tsv"\n', ""),
            ),
            "docs/h.svg",
            ".",
        ),
    ],
    ids=[
        "below trends",
        "in trends",
        "trends holding the page and the history",
        "in a directory named as trends begins",
        "beside trends",
        "below trends that are the root",
    ],
)
def test_a_page_or_history_inside_trends_loads(
    changes: tuple[tuple[str, str], ...], history: str, trends: str
) -> None:
    # docs/spec.md, "The rules": a page or a history inside trends is allowed, where it is
    # neither trends nor a trend image's path
    loaded = read_settings(changed(SAMPLE, *changes))
    assert (loaded.page, loaded.history, loaded.trends) == ("docs/benchmarks.md", history, trends)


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
        trends="docs/trend",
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
    ("page", "history", "trends"),
    [
        ("benchmarks.md", "history.csv", "trend"),
        (
            "docs/dev/benchmarks/README.md",
            "docs/dev/benchmarks/history.csv",
            "docs/dev/benchmarks/trend",
        ),
    ],
)
def test_defaults_follow_the_page(page: str, history: str, trends: str) -> None:
    loaded = read_settings(changed(MINIMAL, ("{page}", page)))
    assert loaded == Settings(
        page=page,
        history=history,
        trends=trends,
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
    ("no table", SAMPLE, ((FIRST_TABLE + HIDDEN_TABLE, ""),), "table is missing"),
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
        "trends with a colon",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/trend:x"'),),
        "trends must be a path below the root",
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
            (FIRST_TABLE + HIDDEN_TABLE, FIRST_TABLE + HIDDEN_TABLE + SOURCES),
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
    # history, trends, and paths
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
        "trends with a backslash",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs\\\\trend"'),),
        "trends must be a path below the root",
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
    # implementation review 2 of piece 05: a path's case is folded, a path and its `.tmp` are
    # one file, none is perfhistory.toml, and no artifact's `to` is in trends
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
        "artifact[0].to is the .tmp file of history",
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
        "history is the .tmp file of artifact[0].to",
    ),
    (
        "the page the .tmp of the history by default",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "docs/history.csv.tmp"\n'),),
        "page is the .tmp file of history",
    ),
    (
        "artifact to perfhistory.toml",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "perfhistory.toml"'),),
        "artifact[0].to is perfhistory.toml",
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
        "history is perfhistory.toml",
    ),
    (
        "page perfhistory.toml in another case",
        SAMPLE,
        (('page = "docs/benchmarks.md"\n', 'page = "PerfHistory.toml"\n'),),
        "page is perfhistory.toml",
    ),
    (
        "artifact in trends",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/trend/bounds.tsv"'),),
        "artifact[0].to is inside trends",
    ),
    (
        "artifact in trends in another case",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "Docs/Trend/x/bounds.tsv"'),),
        "artifact[0].to is inside trends",
    ),
    (
        "artifact the trends' directory",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs/trend/"'),),
        "artifact[0].to is inside trends",
    ),
    (
        "artifact in trends that are the root",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "."'),),
        "artifact[0].to is inside trends",
    ),
    (
        "perfhistory.toml before inside trends",
        SAMPLE,
        (
            ('trends = "docs/trend"', 'trends = "."'),
            ('to = "docs/bounds.tsv"', 'to = "perfhistory.toml"'),
        ),
        "artifact[0].to is perfhistory.toml",
    ),
    (
        "inside trends before the same path",
        SAMPLE,
        (
            ('trends = "docs/trend"', 'trends = "docs"'),
            ('to = "docs/bounds.tsv"', 'to = "docs/history.csv"'),
        ),
        "artifact[0].to is inside trends",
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
        "history is the .tmp file of artifact[1].to",
    ),
    # implementation review 3 of piece 05: no path written is inside another, and no artifact's
    # `to` holds trends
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
            ('trends = "docs/trend"', 'trends = "images/trend"'),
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
        "artifact holding trends",
        SAMPLE,
        (
            ('trends = "docs/trend"', 'trends = "out/a/trend"'),
            ('to = "docs/bounds.tsv"', 'to = "Out/A"'),
        ),
        "trends is inside artifact[0].to",
    ),
    (
        "holding trends before the page inside it",
        SAMPLE,
        (('to = "docs/bounds.tsv"', 'to = "docs"'),),
        "trends is inside artifact[0].to",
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
    # piece 09: a file written is not the root itself (docs/spec.md, "The rules")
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
    # piece 09: neither the page nor the history is trends, holds it, or is a trend image's path
    (
        "trends the page",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/benchmarks.md"'),),
        "trends is the same path as page",
    ),
    (
        "trends the page before an artifact the page",
        SAMPLE,
        (
            ('trends = "docs/trend"', 'trends = "docs/benchmarks.md"'),
            ('to = "docs/bounds.tsv"', 'to = "docs/benchmarks.md"'),
        ),
        "trends is the same path as page",
    ),
    (
        "trends the page by default",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "docs/trend"'),
            ('trends = "docs/trend"\n', ""),
        ),
        "trends is the same path as page",
    ),
    (
        "trends the history in another case",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "Docs/History.csv"'),),
        "trends is the same path as history",
    ),
    (
        "trends inside the page",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/benchmarks.md/trend"'),),
        "trends is inside page",
    ),
    (
        "trends inside the history",
        SAMPLE,
        (with_history("docs/h"), ('trends = "docs/trend"', 'trends = "docs/h/t"')),
        "trends is inside history",
    ),
    (
        "history a trend image's path",
        SAMPLE,
        (with_history("docs/trend/query-t4-small.time_ns.svg"),),
        "history is a trend image's path",
    ),
    (
        "history a trend image's path in another case",
        SAMPLE,
        (with_history("Docs/Trend/H.SVG"),),
        "history is a trend image's path",
    ),
    (
        "page a trend image's path in trends that are the root",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "x.svg"'),
            ('trends = "docs/trend"', 'trends = "."'),
        ),
        "page is a trend image's path",
    ),
    # piece 09, tests review 1: trends is not the .tmp file of a path written, nor below one, and
    # not perfhistory.toml, nor below it (docs/spec.md, "The rules")
    (
        "trends the history's .tmp",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/history.csv.tmp"'),),
        "trends is the .tmp file of history",
    ),
    (
        "trends inside the page's .tmp",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/benchmarks.md.tmp/t"'),),
        "trends is inside the .tmp file of page",
    ),
    (
        "trends an artifact's .tmp",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/bounds.tsv.tmp"'),),
        "trends is the .tmp file of artifact[0].to",
    ),
    (
        "trends perfhistory.toml",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "perfhistory.toml"'),),
        "trends is perfhistory.toml",
    ),
    (
        "trends inside perfhistory.toml in another case",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "PerfHistory.toml/t"'),),
        "trends is inside perfhistory.toml",
    ),
    # piece 09, tests review 1: the order of one path's faults (docs/spec.md, "The errors")
    (
        "the page perfhistory.toml before trends that are",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "perfhistory.toml"'),
            ('trends = "docs/trend"', 'trends = "perfhistory.toml"'),
        ),
        "page is perfhistory.toml",
    ),
    (
        "trends the history before the page its .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/x.tmp"\nhistory = "docs/x"\n',
            ),
            ('trends = "docs/trend"', 'trends = "docs/x"'),
        ),
        "trends is the same path as history",
    ),
    (
        "trends the history's .tmp before the history the page's",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/a"\nhistory = "docs/a.tmp"\n',
            ),
            ('trends = "docs/trend"', 'trends = "docs/a.tmp.tmp"'),
        ),
        "trends is the .tmp file of history",
    ),
    (
        "history a trend image's path before the page its .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/trend/a.svg.tmp"\nhistory = "docs/trend/a.svg"\n',
            ),
        ),
        "history is a trend image's path",
    ),
    # piece 09, tests review 2: neither the page nor the history is below a trend image's path
    # (docs/spec.md, "The rules")
    (
        "history inside a trend image's path",
        SAMPLE,
        (with_history("docs/trend/query-t4-small.time_ns.svg/history.csv"),),
        "history is inside a trend image's path",
    ),
    (
        "page inside a trend image's path in another case in trends that are the root",
        SAMPLE,
        (
            ('page = "docs/benchmarks.md"', 'page = "X.SVG/benchmarks.md"'),
            ('trends = "docs/trend"', 'trends = "."'),
        ),
        "page is inside a trend image's path",
    ),
    # piece 09, tests review 2: the orders of holding trends, and of a root path (docs/spec.md,
    # "The errors")
    (
        "trends inside the history before the page its .tmp",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/h.tmp"\nhistory = "docs/h"\n',
            ),
            ('trends = "docs/trend"', 'trends = "docs/h/t"'),
        ),
        "trends is inside history",
    ),
    (
        "trends inside the history's .tmp before the history the page's",
        SAMPLE,
        (
            (
                'page = "docs/benchmarks.md"\n',
                'page = "docs/a"\nhistory = "docs/a.tmp"\n',
            ),
            ('trends = "docs/trend"', 'trends = "docs/a.tmp.tmp/t"'),
        ),
        "trends is inside the .tmp file of history",
    ),
    (
        "history the root before trends the page",
        SAMPLE,
        (with_history("."), ('trends = "docs/trend"', 'trends = "docs/benchmarks.md"')),
        "history must be a path below the root",
    ),
    # piece 09, tests review 3: no path written is inside another's .tmp file (docs/spec.md,
    # "The rules")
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
    # piece 09, tests review 3: one path at a time, and trends after them all (docs/spec.md,
    # "The errors")
    (
        "the history the page before trends an artifact's .tmp",
        SAMPLE,
        (
            with_history("docs/benchmarks.md"),
            ('trends = "docs/trend"', 'trends = "docs/bounds.tsv.tmp"'),
        ),
        "history is the same path as page",
    ),
    (
        "the history the page before trends perfhistory.toml",
        SAMPLE,
        (
            with_history("docs/benchmarks.md"),
            ('trends = "docs/trend"', 'trends = "perfhistory.toml"'),
        ),
        "history is the same path as page",
    ),
    # piece 09, tests review 3: trends below an artifact's .tmp file (docs/spec.md, "The rules")
    (
        "trends inside an artifact's .tmp",
        SAMPLE,
        (('trends = "docs/trend"', 'trends = "docs/bounds.tsv.tmp/t"'),),
        "trends is inside the .tmp file of artifact[0].to",
    ),
    # piece 09, implementation review 1: no path written is below perfhistory.toml (docs/spec.md,
    # "The rules")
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
    # tests review 3: a tab or a line break in an over_head and in a pivot column's key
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
