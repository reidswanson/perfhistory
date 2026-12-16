"""Tests of `settings`, from `docs/spec.md`, "The settings", and `tests/sample/`."""

import json
import posixpath
import re
import tomllib
from collections.abc import Callable
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support import (
    CHART,
    FIRST_COLUMNS,
    FIRST_ROWS,
    FIRST_TABLE,
    PAIRS_TABLE,
    PIVOT_ROWS_TABLE,
    PIVOT_TABLE,
    S_SETTINGS,
    SAMPLE,
    SAMPLE_ROOT,
    changed,
)

from perfhistory.collect import sections
from perfhistory.errors import PerfhistoryError
from perfhistory.settings import (
    Artifact,
    Block,
    Chart,
    Column,
    Command,
    KeyPlace,
    Label,
    Line,
    Row,
    Settings,
    Source,
    Table,
    holds_latest_alone,
    key_noise,
    key_places,
    label_key,
    labels,
    line_label,
    line_parts,
    load_settings,
    panel_title,
    read_settings,
    without_noise,
)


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
min_samples = 1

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
            min_samples=1,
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
            min_samples=1,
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


# The sample's criterion source's min_samples, a line of its own.
MIN_SAMPLES = "min_samples = 1\n"


def with_noise(text: str) -> tuple[str, str]:
    """The change to the sample's file that gives it `noise = {text}` after its `images`."""
    return (IMAGES, f"{IMAGES}noise = {text}\n")


def with_min_samples(criterion: int, gungraun: int, records: int) -> tuple[tuple[str, str], ...]:
    """The changes to the sample's file that give its three sources these `min_samples`."""
    return (
        (MIN_SAMPLES, f"min_samples = {criterion}\n"),
        (RENAME, f"{RENAME}\nmin_samples = {gungraun}"),
        (RECORDS_PATH, f"{RECORDS_PATH}min_samples = {records}\n"),
    )


# docs/spec.md, "The rules": each case's changes, then its noise and its sources' min_samples.
MEASUREMENT_LOADS: list[
    tuple[tuple[tuple[str, str], ...], tuple[tuple[str, float], ...], tuple[int, ...]]
] = [
    # the sample as it is: its criterion source asks for 1, the others for the default 10
    ((), (), (1, 10, 10)),
    # an integer noise is a float
    ((with_noise("{ time_ns = 3 }"),), (("time_ns", 3.0),), (1, 10, 10)),
    # the file's order, which is not the names' order
    (
        (with_noise('{ time_ns = 2.5, "peak bytes" = 1 }'),),
        (("time_ns", 2.5), ("peak bytes", 1.0)),
        (1, 10, 10),
    ),
    # a near miss of above 0
    ((with_noise("{ time_ns = 0.01 }"),), (("time_ns", 0.01),), (1, 10, 10)),
    # a table with no name is as no noise
    ((with_noise("{}"),), (), (1, 10, 10)),
    # a name is any text, the empty text too
    ((with_noise('{ "" = 3 }'),), (("", 3.0),), (1, 10, 10)),
    # noise written as a table of its own, after the last artifact
    (((ARTIFACT, ARTIFACT + "\n[noise]\ntime_ns = 3\n"),), (("time_ns", 3.0),), (1, 10, 10)),
    # 1, 10 and 1000 on a source of each reader
    (with_min_samples(1, 10, 1000), (), (1, 10, 1000)),
    (with_min_samples(10, 1000, 1), (), (10, 1000, 1)),
    (with_min_samples(1000, 1, 10), (), (1000, 1, 10)),
]


@pytest.mark.parametrize(
    ("changes", "noise", "min_samples"),
    MEASUREMENT_LOADS,
    ids=[
        "the sample",
        "noise an integer",
        "two noises",
        "noise just above 0",
        "noise empty",
        "noise of the empty name",
        "noise a table",
        "min_samples 1, 10, 1000",
        "min_samples 10, 1000, 1",
        "min_samples 1000, 1, 10",
    ],
)
def test_measurement_settings_load(
    changes: tuple[tuple[str, str], ...],
    noise: tuple[tuple[str, float], ...],
    min_samples: tuple[int, ...],
) -> None:
    loaded = read_settings(changed(SAMPLE, *changes))
    assert loaded.noise == noise
    # each noise is a float, whatever TOML gave (an int compares equal to a float)
    assert [type(number) for _, number in loaded.noise] == [float] * len(noise)
    assert tuple(source.min_samples for source in loaded.sources) == min_samples
    assert [type(source.min_samples) for source in loaded.sources] == [int] * 3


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


def test_a_star_loads_beside_the_keys_and_the_over_texts() -> None:
    # docs/spec.md, "The rules": only a key and an over text hold no *; this test passes before
    # the rule of * is built, and is kept so that the rule is not applied to every text
    loaded = read_settings(
        changed(
            SAMPLE,
            (FIRST_ROW, '{ key = "query/t4/{}", label = ["threshold *"] }'),
            ('labels = ["Search"]', 'labels = ["Search *"]'),
            ('over_head = "List"', 'over_head = "List *"'),
            (FIRST_COLUMN, '{ head = "Time", metric = "time*ns" }'),
        )
    )
    search = loaded.tables[0]
    assert search.rows[0] == Row("query/t4/{}", ("threshold *",))
    assert (search.labels, search.over_head) == (("Search *",), "List *")
    assert search.columns[0] == Column("Time", "time*ns", None, None, None)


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


# The problem of a noise that is no table.
NOISE_TABLE = "noise must be a table of a number for each metric"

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
    # a key holds no *, which a chart's label shows for its over text (docs/spec.md, "The rules")
    (
        "row key with a star",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t*4/{}", label = ["threshold 4"] }'),),
        'table[0].rows[0].key must be a key with no "*"',
    ),
    (
        "hidden row key with a star",
        SAMPLE,
        ((HIDDEN_ROW, '{ key = "inputs/*" }'),),
        'table[1].rows[0].key must be a key with no "*"',
    ),
    (
        "pivot key with a star",
        PIVOT,
        ((PIVOT_FIRST_KEY, '{ head = "Threshold 4", key = "query/t*4/{}"'),),
        'table[0].columns[0].key must be a key with no "*"',
    ),
    (
        "pivot row key with a star",
        PIVOT_ROWS,
        ((PIVOT_ROWS_FIRST_ROW, '{ key = "t*4", label'),),
        'table[0].rows[0].key must be a key with no "*"',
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
    (
        "over with a star",
        SAMPLE,
        ((OVER, 'over = ["small", "*"]'),),
        'table[0].over must be a list of texts with no "*"',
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
    # of a key: a tab before a *, and a * before a missing {}; the first passes before the rule
    # of * is built, and is kept so that the rule is not checked before a tab
    (
        "a key's tab before its star",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query\\tt*4/{}", label = ["threshold 4"] }'),),
        "table[0].rows[0].key must be a key with no tab and no line break",
    ),
    (
        "a key's star before its missing {}",
        SAMPLE,
        ((FIRST_ROW, '{ key = "query/t*4", label = ["threshold 4"] }'),),
        'table[0].rows[0].key must be a key with no "*"',
    ),
    # of a pivot column's key, a * before a missing {row}; of a pivot row's key, a * before a {}
    (
        "a pivot column key's star before its missing {row}",
        PIVOT_ROWS,
        ((PIVOT_ROWS_COLUMN, '{ head = "Time", key = "query/t*4/{}"'),),
        'table[0].columns[0].key must be a key with no "*"',
    ),
    (
        "a pivot row key's star before its {}",
        PIVOT_ROWS,
        ((PIVOT_ROWS_FIRST_ROW, '{ key = "t*{}", label'),),
        'table[0].rows[0].key must be a key with no "*"',
    ),
    # of an over text: a tab before a *, and a | before a *; both pass before the rule of * is
    # built, and are kept so that the rule is not checked before the others
    (
        "an over text's tab before its star",
        SAMPLE,
        ((OVER, 'over = ["sm\\tall*", "large"]'),),
        "table[0].over must be a list of texts with no tab and no line break",
    ),
    (
        "an over text's bar before its star",
        SAMPLE,
        ((OVER, 'over = ["small", "*|"]'),),
        'table[0].over must be a list of texts with no "|" and no backtick',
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
    # noise and min_samples (docs/spec.md, "The rules" and "The errors")
    *(
        (f"noise = {value}", SAMPLE, (with_noise(value),), NOISE_TABLE)
        for value in ("3", '"3"', "[3]")
    ),
    *(
        (
            f"a noise of {value}",
            SAMPLE,
            (with_noise(f"{{ time_ns = {value} }}"),),
            'noise["time_ns"] must be a number above 0',
        )
        for value in ("0", "-1", '"3"', "true", "inf", "-inf", "nan")
    ),
    # an integer too large for a float, as a band's number is none
    (
        "a noise of 1 and 400 zeros",
        SAMPLE,
        (with_noise(f"{{ time_ns = 1{'0' * 400} }}"),),
        'noise["time_ns"] must be a number above 0',
    ),
    (
        "a noise of a name with a space",
        SAMPLE,
        (with_noise('{ "peak bytes" = 0 }'),),
        'noise["peak bytes"] must be a number above 0',
    ),
    # every name is checked, and not only the first
    (
        "a faulty noise after a sound one",
        SAMPLE,
        (with_noise('{ time_ns = 3, "peak bytes" = 0 }'),),
        'noise["peak bytes"] must be a number above 0',
    ),
    # the name as TOML gives it, and not as JSON or the file writes it
    (
        "a noise of a name with a quote",
        SAMPLE,
        (with_noise('{ "a\\"b" = 0 }'),),
        'noise["a"b"] must be a number above 0',
    ),
    *(
        (
            f"min_samples = {value}",
            SAMPLE,
            ((MIN_SAMPLES, f"min_samples = {value}\n"),),
            "source[0].min_samples must be a whole number above 0",
        )
        for value in ("0", "-1", "1.5", "10.0", "true", '"10"')
    ),
    # min_samples is checked on a source of each reader
    (
        "min_samples = 0 on the gungraun source",
        SAMPLE,
        ((RENAME, f"{RENAME}\nmin_samples = 0"),),
        "source[1].min_samples must be a whole number above 0",
    ),
    (
        "min_samples = 0 on the records source",
        SAMPLE,
        ((RECORDS_PATH, f"{RECORDS_PATH}min_samples = 0\n"),),
        "source[2].min_samples must be a whole number above 0",
    ),
    (
        "source samples",
        SAMPLE,
        ((MIN_SAMPLES, MIN_SAMPLES + "samples = 10\n"),),
        "unknown key source[0].samples",
    ),
    # each new key is known in its own part of the file alone
    (
        "min_samples at the top",
        SAMPLE,
        ((IMAGES, IMAGES + "min_samples = 1\n"),),
        "unknown key min_samples",
    ),
    (
        "noise in a source",
        SAMPLE,
        ((MIN_SAMPLES, MIN_SAMPLES + "noise = { time_ns = 3 }\n"),),
        "unknown key source[0].noise",
    ),
    # noise is checked after explorer and before the runs; its names in the file's order, which
    # is not the names' order; a source's min_samples after its per_element and before its
    # command, whatever the file's order (docs/spec.md, "The errors")
    # explorer's line is put after noise's, so the file's order is not the checks'
    (
        "a faulty explorer before a faulty noise",
        SAMPLE,
        (with_explorer("/x"), with_noise("{ time_ns = 0 }")),
        EXPLORER_BELOW,
    ),
    # noise is a table after the last artifact, so the file's order is not the checks'
    (
        "a faulty noise before a run's missing command",
        SAMPLE,
        ((ARTIFACT, ARTIFACT + "\n[noise]\ntime_ns = 0\n"), (RUN_LINE + "\n", "")),
        'noise["time_ns"] must be a number above 0',
    ),
    # the later fault is no number, which a check of every kind before every sign reports first
    (
        "the first of two faulty noises",
        SAMPLE,
        (with_noise('{ time_ns = 0, "peak bytes" = "3" }'),),
        'noise["time_ns"] must be a number above 0',
    ),
    (
        "a faulty per_element before a faulty min_samples",
        SAMPLE,
        ((MIN_SAMPLES, 'min_samples = 0\nper_element = "yes"\n'),),
        "source[0].per_element must be true or false",
    ),
    (
        "a faulty min_samples before a command not allowed",
        SAMPLE,
        ((MIN_SAMPLES, 'command = "x"\nmin_samples = 0\n'),),
        "source[0].min_samples must be a whole number above 0",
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


# The charts (docs/spec.md, "The settings", "The rules" and "The errors", and "Charts", "The view").

# The sample with the table `pairs` appended, a pivot table with rows.
PAIRS = SAMPLE + PAIRS_TABLE

# The two metrics of the chart `bounds`, as a TOML value.
BOUNDS_METRIC = '["at_most_ratio", "at_least_ratio"]'


def chart(*lines: str, table: str = "search", metric: str = '"time_ns"', base: str = SAMPLE) -> str:
    """`base` with `CHART` appended, of the table and the metric given, and each line after it.

    `metric` is a TOML value, and `table` the id it names.
    """
    text = changed(
        CHART,
        ('table = "search"', f'table = "{table}"'),
        ('metric = "time_ns"', f"metric = {metric}"),
    )
    return base + text + "".join(f"{line}\n" for line in lines)


def numbered(text: str, over: str = '["10", "100"]') -> str:
    """`text`, the sample with a chart, with the over texts of its first table made `over`."""
    return changed(text, (OVER, f"over = {over}"))


# `CHART` as it loads (docs/spec.md, "The settings").
TIMES = Chart(
    "times",
    "search",
    ("time_ns",),
    "entries",
    None,
    None,
    True,
    None,
    False,
    None,
    None,
    "linear",
    None,
    (),
)

# The six labels of `pairs` along the entries that a chart keeps to have six lines.
SIX_PAIRS = (
    '["pairs/whole/a/4", "pairs/whole/b/4", "pairs/internal/a/4", "pairs/internal/b/4", '
    '"pairs/whole/a/5", "pairs/whole/b/5"]'
)

# Seven of them, for seven lines.
SEVEN_PAIRS = SIX_PAIRS[:-1] + ', "pairs/internal/a/5"]'

# A pivot table with rows, appended to the sample: sixteen labels along the entries, which are
# eight lines with panels of rows, one for each column and over text.
MODES_TABLE = """
[[table]]
id = "modes"
over = ["4", "5"]
over_head = "Length"
columns = [
  { head = "a", key = "modes/{row}/a/{}", metric = "at_most_ratio" },
  { head = "b", key = "modes/{row}/b/{}", metric = "at_most_ratio" },
  { head = "c", key = "modes/{row}/c/{}", metric = "at_most_ratio" },
  { head = "d", key = "modes/{row}/d/{}", metric = "at_most_ratio" },
]
rows = [{ key = "whole" }, { key = "internal" }]
"""

# The twelve labels of `modes` along the entries of its columns a, b and c: six lines with
# panels of rows, one for each of those columns and over text.
TWELVE_MODES = [
    f"modes/{row}/{column}/{over}"
    for over in ("4", "5")
    for row in ("whole", "internal")
    for column in ("a", "b", "c")
]

# Those twelve and one of the column d, for seven lines.
THIRTEEN_MODES = [*TWELVE_MODES, "modes/whole/d/4"]

# An over text of more than 640 digits, which is still a number: 1.0.
LONG_ONE = "1." + "0" * 700

# A second chart, `other`, appended after a first.
OTHER = changed(CHART, ('id = "times"', 'id = "other"'))


def test_the_sample_with_a_chart_loads() -> None:
    # docs/spec.md, "The settings": the chart's defaults, after the artifacts and with no
    # explorer
    assert read_settings(SAMPLE + CHART) == replace(SAMPLE_SETTINGS, charts=(TIMES,))


def test_two_charts_load_in_the_files_order() -> None:
    # docs/spec.md, "The settings": every chart, in the file's order and not by its id
    other = replace(TIMES, id="other", y_scale="log")
    assert read_settings(chart() + OTHER + 'y_scale = "log"\n').charts == (TIMES, other)
    assert read_settings(SAMPLE + OTHER + 'y_scale = "log"\n' + CHART).charts == (other, TIMES)


def test_a_chart_beside_an_explorer_loads() -> None:
    loaded = read_settings(changed(chart(), with_explorer("target/benchmarks/index.html")))
    assert (loaded.charts, loaded.explorer) == ((TIMES,), "target/benchmarks/index.html")


# Each case: its id, the file, and the one chart it loads as.
CHARTS_LOADED: list[tuple[str, str, Chart]] = [
    # each TOML key of the example, one at a time, beside what it needs
    ("x entries", chart('x = "entries"'), TIMES),
    ("x over", chart('x = "over"'), replace(TIMES, x="over")),
    ("keys", chart('keys = ["query/t4/small"]'), replace(TIMES, keys=("query/t4/small",))),
    ("panels", chart('panels = "rows"'), replace(TIMES, panels="rows")),
    (
        "share_y false beside panels",
        chart('panels = "rows"', "share_y = false"),
        replace(TIMES, panels="rows", share_y=False),
    ),
    (
        "share_y true beside panels",
        chart('panels = "rows"', "share_y = true"),
        replace(TIMES, panels="rows", share_y=True),
    ),
    ("last", chart("last = 30"), replace(TIMES, last=30)),
    ("last 1", chart("last = 1"), replace(TIMES, last=1)),
    ("relative", chart("relative = true"), replace(TIMES, relative=True)),
    (
        "x_scale log",
        numbered(chart('x = "over"', 'x_scale = "log"')),
        replace(TIMES, x="over", x_scale="log"),
    ),
    (
        "x_scale linear",
        numbered(chart('x = "over"', 'x_scale = "linear"')),
        replace(TIMES, x="over", x_scale="linear"),
    ),
    # numbers of the form of a record's, below 0 and with a fraction, with a linear scale
    (
        "x_scale linear of -1, 0 and 2.5",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["-1", "0", "2.5"]'),
        replace(TIMES, x="over", x_scale="linear"),
    ),
    # a number with an exponent, and numbers whose texts sort otherwise than their values
    (
        "x_scale log of 9, 1e1 and 100",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["9", "1e1", "100"]'),
        replace(TIMES, x="over", x_scale="log"),
    ),
    ("unit", chart('unit = "us"'), replace(TIMES, unit="us")),
    ("y_scale linear", chart('y_scale = "linear"'), TIMES),
    ("y_scale log", chart('y_scale = "log"'), replace(TIMES, y_scale="log")),
    ("band", chart("band = [100, 500]"), replace(TIMES, band=(100.0, 500.0))),
    # a band not above 0 with a linear scale, which only a log scale refuses
    ("band below 0", chart("band = [-1, 0]"), replace(TIMES, band=(-1.0, 0.0))),
    # every key that one x allows, at once
    (
        "every key along the entries",
        chart(
            'x = "entries"',
            'keys = ["query/t4/small"]',
            'panels = "rows"',
            "share_y = false",
            "last = 30",
            "relative = false",
            'unit = "us"',
            'y_scale = "log"',
            "band = [100, 500]",
        ),
        replace(
            TIMES,
            keys=("query/t4/small",),
            panels="rows",
            share_y=False,
            last=30,
            unit="us",
            y_scale="log",
            band=(100.0, 500.0),
        ),
    ),
    (
        "every key along over",
        numbered(
            chart(
                'x = "over"',
                'keys = ["query/t4/*"]',
                'panels = "rows"',
                "share_y = false",
                'x_scale = "log"',
                'unit = "us"',
                'y_scale = "log"',
                "band = [100, 500]",
            )
        ),
        replace(
            TIMES,
            x="over",
            keys=("query/t4/*",),
            panels="rows",
            share_y=False,
            x_scale="log",
            unit="us",
            y_scale="log",
            band=(100.0, 500.0),
        ),
    ),
    # a hidden table, and with its one key and a panel for each row: its table has no over
    (
        "a hidden table",
        chart(table="inputs", metric='"words"'),
        replace(TIMES, table="inputs", metrics=("words",)),
    ),
    (
        "a hidden table with keys and panels",
        chart('keys = ["inputs/small"]', 'panels = "rows"', table="inputs", metric='"words"'),
        replace(TIMES, table="inputs", metrics=("words",), keys=("inputs/small",), panels="rows"),
    ),
    # along over, a label with * for its over text
    (
        "keys along over",
        chart('x = "over"', 'keys = ["query/t4/*"]'),
        replace(TIMES, x="over", keys=("query/t4/*",)),
    ),
    # metric as a list: of one; of one given twice, which counts once; of three of one kind, in
    # the order given
    ("metric a list of one", chart(metric='["time_ns"]'), TIMES),
    ("metric given twice", chart(metric='["time_ns", "time_ns"]'), TIMES),
    (
        "metric three of one kind",
        chart(metric='["time_ns", "cpu_ns", "wall_ns"]'),
        replace(TIMES, metrics=("time_ns", "cpu_ns", "wall_ns")),
    ),
    # two sizes are of one kind
    (
        "metric two sizes",
        chart(metric='["peak_bytes", "heap_bytes"]'),
        replace(TIMES, metrics=("peak_bytes", "heap_bytes")),
    ),
    # one metric given twice is one, so the rule of six does not apply to its eight lines
    (
        "metric given twice of eight lines",
        chart(table="pairs", metric='["at_most_ratio", "at_most_ratio"]', base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio",)),
    ),
    # four names with one given twice are three metrics, the repeat dropped where it stands
    (
        "metric four with one twice",
        chart(metric='["time_ns", "cpu_ns", "time_ns", "wall_ns"]'),
        replace(TIMES, metrics=("time_ns", "cpu_ns", "wall_ns")),
    ),
    # panels of each dimension a table has
    ("panels over", chart('panels = "over"'), replace(TIMES, panels="over")),
    (
        "panels rows along over",
        chart('x = "over"', 'panels = "rows"'),
        replace(TIMES, x="over", panels="rows"),
    ),
    (
        "panels columns of pairs",
        chart('panels = "columns"', table="pairs", metric='"at_most_ratio"', base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio",), panels="columns"),
    ),
    (
        "panels rows of pairs",
        chart('panels = "rows"', table="pairs", metric='"at_most_ratio"', base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio",), panels="rows"),
    ),
    # panels of metrics: share_y false, along each x, of any table, of metrics of any kind, and
    # with any number of lines
    (
        "panels metrics",
        chart('panels = "metrics"'),
        replace(TIMES, panels="metrics", share_y=False),
    ),
    (
        "panels metrics along over",
        chart('x = "over"', 'panels = "metrics"'),
        replace(TIMES, x="over", panels="metrics", share_y=False),
    ),
    (
        "panels metrics of a hidden table",
        chart('panels = "metrics"', table="inputs", metric='"words"'),
        replace(TIMES, table="inputs", metrics=("words",), panels="metrics", share_y=False),
    ),
    (
        "panels metrics of three kinds",
        chart('panels = "metrics"', metric='["time_ns", "instructions", "peak_bytes"]'),
        replace(
            TIMES,
            metrics=("time_ns", "instructions", "peak_bytes"),
            panels="metrics",
            share_y=False,
        ),
    ),
    (
        "panels metrics of eight lines",
        chart('panels = "metrics"', table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(
            TIMES,
            table="pairs",
            metrics=("at_most_ratio", "at_least_ratio"),
            panels="metrics",
            share_y=False,
        ),
    ),
    # band as a table: of one label, and of two in the file's order, which is not the table's
    (
        "band of one label",
        chart('band = { "query/t4/small" = [100, 500] }'),
        replace(TIMES, bands=(("query/t4/small", (100.0, 500.0)),)),
    ),
    (
        "band of two labels",
        chart("[chart.band]", '"query/top10/small" = [20, 100]', '"query/t4/small" = [100, 500]'),
        replace(
            TIMES,
            bands=(("query/top10/small", (20.0, 100.0)), ("query/t4/small", (100.0, 500.0))),
        ),
    ),
    (
        "band of one label along over",
        chart('x = "over"', 'band = { "query/t4/*" = [1, 2] }'),
        replace(TIMES, x="over", bands=(("query/t4/*", (1.0, 2.0)),)),
    ),
    (
        "band of two labels along over",
        chart('x = "over"', 'band = { "query/top10/*" = [1, 2], "query/t4/*" = [3, 4] }'),
        replace(TIMES, x="over", bands=(("query/top10/*", (1.0, 2.0)), ("query/t4/*", (3.0, 4.0)))),
    ),
    (
        "band of a label among the keys",
        chart(
            'keys = ["query/t4/small", "query/t4/large"]', 'band = { "query/t4/large" = [1, 2] }'
        ),
        replace(
            TIMES,
            keys=("query/t4/small", "query/t4/large"),
            bands=(("query/t4/large", (1.0, 2.0)),),
        ),
    ),
    # the rule of six: two lines, four, and six, each of two metrics
    (
        "bounds, of two lines",
        chart('x = "over"', 'panels = "rows"', table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(
            TIMES,
            table="pairs",
            metrics=("at_most_ratio", "at_least_ratio"),
            x="over",
            panels="rows",
        ),
    ),
    (
        "two metrics of four lines",
        chart('x = "over"', table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio", "at_least_ratio"), x="over"),
    ),
    (
        "two metrics of six lines",
        chart(f"keys = {SIX_PAIRS}", table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(
            TIMES,
            table="pairs",
            metrics=("at_most_ratio", "at_least_ratio"),
            keys=(
                "pairs/whole/a/4",
                "pairs/whole/b/4",
                "pairs/internal/a/4",
                "pairs/internal/b/4",
                "pairs/whole/a/5",
                "pairs/whole/b/5",
            ),
        ),
    ),
    # eight labels along the entries, which panels of rows or of columns make four lines
    (
        "two metrics of eight labels and four lines, panels rows",
        chart('panels = "rows"', table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio", "at_least_ratio"), panels="rows"),
    ),
    (
        "two metrics of eight labels and four lines, panels columns",
        chart('panels = "columns"', table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        replace(
            TIMES, table="pairs", metrics=("at_most_ratio", "at_least_ratio"), panels="columns"
        ),
    ),
    # keys in the order given, each once
    (
        "keys with a key twice",
        chart('keys = ["query/t4/large", "query/t4/small", "query/t4/large"]'),
        replace(TIMES, keys=("query/t4/large", "query/t4/small")),
    ),
    (
        "relative false with a unit and a band",
        chart("relative = false", 'unit = "ms"', "band = [1, 2]"),
        replace(TIMES, unit="ms", band=(1.0, 2.0)),
    ),
    # a pivot table with no over, whose labels have no over text
    (
        "keys of a pivot table with no over",
        chart('keys = ["query/t4/small"]', base=PIVOT_NO_OVER),
        replace(TIMES, keys=("query/t4/small",)),
    ),
    # share_y beside each panels that allows it
    (
        "share_y beside panels over",
        chart('panels = "over"', "share_y = false"),
        replace(TIMES, panels="over", share_y=False),
    ),
    (
        "share_y beside panels columns",
        chart(
            'panels = "columns"',
            "share_y = false",
            table="pairs",
            metric='"at_most_ratio"',
            base=PAIRS,
        ),
        replace(TIMES, table="pairs", metrics=("at_most_ratio",), panels="columns", share_y=False),
    ),
    # a pivot table's labels along over, as keys and as a band's
    (
        "keys and a band of a pivot table along over",
        chart(
            'x = "over"',
            'keys = ["pairs/internal/b/*"]',
            'band = { "pairs/internal/b/*" = [1, 2] }',
            table="pairs",
            metric='"at_most_ratio"',
            base=PAIRS,
        ),
        replace(
            TIMES,
            table="pairs",
            metrics=("at_most_ratio",),
            x="over",
            keys=("pairs/internal/b/*",),
            bands=(("pairs/internal/b/*", (1.0, 2.0)),),
        ),
    ),
    # panels of columns of a pivot table with no rows, and of over of a pivot table
    (
        "panels columns of a pivot table with no rows",
        chart('panels = "columns"', base=PIVOT),
        replace(TIMES, panels="columns"),
    ),
    (
        "panels over of a pivot table",
        chart('panels = "over"', table="pairs", metric='"at_most_ratio"', base=PAIRS),
        replace(TIMES, table="pairs", metrics=("at_most_ratio",), panels="over"),
    ),
    # with keys and panels, the lines of the kept labels: twelve labels, six lines
    (
        "two metrics of six lines with keys and panels",
        chart(
            f"keys = {json.dumps(TWELVE_MODES)}",
            'panels = "rows"',
            table="modes",
            metric=BOUNDS_METRIC,
            base=SAMPLE + MODES_TABLE,
        ),
        replace(
            TIMES,
            table="modes",
            metrics=("at_most_ratio", "at_least_ratio"),
            keys=tuple(TWELVE_MODES),
            panels="rows",
        ),
    ),
    # a number of more than 640 digits, whatever the count of a records text's numbers
    (
        "x_scale of an over text of 701 digits",
        numbered(chart('x = "over"', 'x_scale = "linear"'), f'["{LONG_ONE}", "2"]'),
        replace(TIMES, x="over", x_scale="linear"),
    ),
    # a reference line, and a band above 0 on a log scale
    ("band of a line", chart("band = [1, 1]"), replace(TIMES, band=(1.0, 1.0))),
    # the numbers are compared as floats: 2**53 + 1 is 2**53 as a float (docs/spec.md, "The rules")
    (
        "band of integers equal as floats",
        chart("band = [9007199254740993, 9007199254740992]"),
        replace(TIMES, band=(9007199254740992.0, 9007199254740992.0)),
    ),
    (
        "band on a log scale",
        chart('y_scale = "log"', "band = [1.5, 2]"),
        replace(TIMES, y_scale="log", band=(1.5, 2.0)),
    ),
    # above 0 is not at least 1: a number below 1 is above 0
    (
        "band below 1 on a log scale",
        chart('y_scale = "log"', "band = [0.5, 2]"),
        replace(TIMES, y_scale="log", band=(0.5, 2.0)),
    ),
    (
        "band of a label below 1 on a log scale",
        chart('y_scale = "log"', 'band = { "query/t4/small" = [0.5, 2] }'),
        replace(TIMES, y_scale="log", bands=(("query/t4/small", (0.5, 2.0)),)),
    ),
    # each of the eight units, of a time or of a size, whatever the metric
    *[
        (f"unit {unit}", chart(f'unit = "{unit}"'), replace(TIMES, unit=unit))
        for unit in ("s", "ms", "us", "ns", "GB", "MB", "KB", "B")
    ],
    # exponents with a sign and with a capital E, which the pattern of a number takes
    (
        "x_scale log of 1e-1, 1E0 and 1e+2",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["1e-1", "1E0", "1e+2"]'),
        replace(TIMES, x="over", x_scale="log"),
    ),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [case[1:] for case in CHARTS_LOADED],
    ids=[case[0] for case in CHARTS_LOADED],
)
def test_charts_load(text: str, expected: Chart) -> None:
    loaded = read_settings(text).charts
    assert loaded == (expected,)
    # each number of a band is a float, whatever TOML gave
    (got,) = loaded
    pairs = ([got.band] if got.band is not None else []) + [pair for _, pair in got.bands]
    assert all(type(number) is float for pair in pairs for number in pair)
    assert type(got.metrics) is tuple
    assert got.keys is None or type(got.keys) is tuple


# The faults of a band's pair, each as a TOML value and its problem after its place, with a
# linear y_scale.
BAD_PAIRS = [
    ("one number", "1", "must be two numbers, the first not the greater"),
    ("a list of one", "[1]", "must be two numbers, the first not the greater"),
    ("three", "[1, 2, 3]", "must be two numbers, the first not the greater"),
    ("a text", '"1"', "must be two numbers, the first not the greater"),
    ("a list with a text", '["1", 2]', "must be two numbers, the first not the greater"),
    ("true", "true", "must be two numbers, the first not the greater"),
    ("a list with true", "[true, 2]", "must be two numbers, the first not the greater"),
    ("the first the greater", "[2, 1]", "must be two numbers, the first not the greater"),
    ("inf", "[1, inf]", "must be two numbers, the first not the greater"),
    ("nan", "[nan, 1]", "must be two numbers, the first not the greater"),
    # a TOML integer whose float is not finite
    (
        "an integer too large for a float",
        "[1, 1" + "0" * 400 + "]",
        "must be two numbers, the first not the greater",
    ),
]

# The faults of a band's pair with a log y_scale.
BAD_LOG_PAIRS = [
    ("0", "[0, 1]", "must be two numbers above 0"),
    ("-1", "[-1, 1]", "must be two numbers above 0"),
]

# Each case: its id, the file, and the problem after "perfhistory.toml: ".
CHART_ERRORS: list[tuple[str, str, str]] = [
    # the conditions every part has
    (
        "chart a text",
        changed(
            SAMPLE, ('page = "docs/benchmarks.md"\n', 'page = "docs/benchmarks.md"\nchart = "x"\n')
        ),
        "chart must be a list of tables",
    ),
    (
        "chart a list of texts",
        changed(
            SAMPLE,
            ('page = "docs/benchmarks.md"\n', 'page = "docs/benchmarks.md"\nchart = ["x"]\n'),
        ),
        "chart must be a list of tables",
    ),
    ("unknown key", chart('colour = "red"'), "unknown key chart[0].colour"),
    ("id missing", changed(chart(), ('id = "times"\n', "")), "chart[0].id is missing"),
    # an id is as a table's: one that is not a text is "a text"
    ("id not a text", changed(chart(), ('id = "times"', "id = 1")), "chart[0].id must be a text"),
    (
        "id not of a to z",
        changed(chart(), ('id = "times"', 'id = "Times"')),
        "chart[0].id must be letters a to z, digits and _",
    ),
    (
        "id entry",
        changed(chart(), ('id = "times"', 'id = "entry"')),
        "chart[0].id is a region of perfhistory's own",
    ),
    (
        "id entries",
        changed(chart(), ('id = "times"', 'id = "entries"')),
        "chart[0].id is a region of perfhistory's own",
    ),
    (
        "id of a table",
        changed(chart(), ('id = "times"', 'id = "search"')),
        "the id search is used twice",
    ),
    (
        "id of a block",
        changed(chart(), ('id = "times"', 'id = "words"')),
        "the id words is used twice",
    ),
    ("id of another chart", chart() + CHART, "the id times is used twice"),
    # table
    ("table missing", changed(chart(), ('table = "search"\n', "")), "chart[0].table is missing"),
    ("table of no id", chart(table="nothing"), "chart[0].table must be a table's id"),
    # a key with a row of its own reports it whatever its value
    (
        "table not a text",
        changed(chart(), ('table = "search"', "table = 1")),
        "chart[0].table must be a table's id",
    ),
    # metric
    (
        "metric missing",
        changed(chart(), ('metric = "time_ns"\n', "")),
        "chart[0].metric is missing",
    ),
    ("metric a number", chart(metric="1"), "chart[0].metric must be a text that is not empty"),
    ("metric empty", chart(metric='""'), "chart[0].metric must be a text that is not empty"),
    (
        "metric an empty list",
        chart(metric="[]"),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a list of four",
        chart(metric='["a_ns", "b_ns", "c_ns", "d_ns"]'),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a list with a number",
        chart(metric='["time_ns", 1]'),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a list with an empty text",
        chart(metric='["time_ns", ""]'),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a list with a list",
        chart(metric='[["time_ns"]]'),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a list with a table",
        chart(metric="[{ a = 1 }]"),
        "chart[0].metric must be a list of one to three texts that are not empty",
    ),
    (
        "metric a time and a count",
        chart(metric='["time_ns", "instructions"]'),
        "chart[0].metric must be metrics of one unit",
    ),
    (
        "metric a time and a size",
        chart(metric='["time_ns", "peak_bytes"]'),
        "chart[0].metric must be metrics of one unit",
    ),
    # the third name alone of another kind
    (
        "metric two times and a size",
        chart(metric='["time_ns", "cpu_ns", "peak_bytes"]'),
        "chart[0].metric must be metrics of one unit",
    ),
    (
        "metric two of eight lines",
        chart(table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        "chart[0].metric must be one metric, since the chart has 8 lines",
    ),
    # with panels the lines are counted, not the labels: sixteen labels, eight lines
    (
        "metric two of eight lines with panels",
        chart('panels = "rows"', table="modes", metric=BOUNDS_METRIC, base=SAMPLE + MODES_TABLE),
        "chart[0].metric must be one metric, since the chart has 8 lines",
    ),
    # bytes does not end with _bytes, and is of a third kind
    (
        "metric a size and bytes",
        chart(metric='["peak_bytes", "bytes"]'),
        "chart[0].metric must be metrics of one unit",
    ),
    # with keys and panels, the lines of the kept labels: thirteen labels, seven lines
    (
        "metric two of seven lines with keys and panels",
        chart(
            f"keys = {json.dumps(THIRTEEN_MODES)}",
            'panels = "rows"',
            table="modes",
            metric=BOUNDS_METRIC,
            base=SAMPLE + MODES_TABLE,
        ),
        "chart[0].metric must be one metric, since the chart has 7 lines",
    ),
    # one line past the six that load
    (
        "metric two of seven lines",
        chart(f"keys = {SEVEN_PAIRS}", table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        "chart[0].metric must be one metric, since the chart has 7 lines",
    ),
    # x
    ("x neither value", chart('x = "both"'), "chart[0].x must be one of entries, over"),
    ("x not a text", chart("x = 1"), "chart[0].x must be one of entries, over"),
    (
        "x over of a table with no over",
        chart('x = "over"', table="inputs", metric='"words"'),
        "chart[0].x must be entries, since the table inputs has no over",
    ),
    # keys
    ("keys empty", chart("keys = []"), "chart[0].keys is missing"),
    ("keys a text", chart('keys = "query/t4/small"'), "chart[0].keys must be a list of texts"),
    ("keys with a number", chart("keys = [1]"), "chart[0].keys must be a list of texts"),
    (
        "keys of another table",
        chart('keys = ["inputs/small"]'),
        "chart[0].keys must be keys of the table search",
    ),
    (
        "keys along the entries with *",
        chart('keys = ["query/t4/*"]'),
        "chart[0].keys must be keys of the table search",
    ),
    (
        "keys along over with no *",
        chart('x = "over"', 'keys = ["query/t4/small"]'),
        "chart[0].keys must be keys of the table search, with * for its over text",
    ),
    # panels
    (
        "panels none of the four",
        chart('panels = "cells"'),
        "chart[0].panels must be one of rows, columns, over, metrics",
    ),
    (
        "panels not a text",
        chart("panels = 1"),
        "chart[0].panels must be one of rows, columns, over, metrics",
    ),
    (
        "panels over along over",
        chart('x = "over"', 'panels = "over"'),
        "chart[0].panels must be rows or columns, since the chart's x is over",
    ),
    (
        "panels over of a table with no over",
        chart('panels = "over"', table="inputs", metric='"words"'),
        "chart[0].panels must not be over, since the table inputs has no over",
    ),
    (
        "panels columns of a plain table",
        chart('panels = "columns"'),
        "chart[0].panels must not be columns, since the table search is not a pivot table",
    ),
    (
        "panels rows of a pivot table with no rows",
        chart('panels = "rows"', base=PIVOT),
        "chart[0].panels must not be rows, since the table search has no rows",
    ),
    # share_y
    (
        "share_y not true or false",
        chart('panels = "rows"', "share_y = 1"),
        "chart[0].share_y must be true or false",
    ),
    (
        "share_y true without panels",
        chart("share_y = true"),
        "chart[0].share_y is not allowed here",
    ),
    (
        "share_y false without panels",
        chart("share_y = false"),
        "chart[0].share_y is not allowed here",
    ),
    (
        "share_y false with panels metrics",
        chart('panels = "metrics"', "share_y = false"),
        "chart[0].share_y is not allowed here",
    ),
    (
        "share_y true with panels metrics",
        chart('panels = "metrics"', "share_y = true"),
        "chart[0].share_y is not allowed here",
    ),
    # last
    ("last 0", chart("last = 0"), "chart[0].last must be a whole number above 0"),
    ("last -1", chart("last = -1"), "chart[0].last must be a whole number above 0"),
    ("last 1.5", chart("last = 1.5"), "chart[0].last must be a whole number above 0"),
    # a float that is whole is no TOML integer
    ("last 30.0", chart("last = 30.0"), "chart[0].last must be a whole number above 0"),
    ("last true", chart("last = true"), "chart[0].last must be a whole number above 0"),
    ("last a text", chart('last = "30"'), "chart[0].last must be a whole number above 0"),
    ("last along over", chart('x = "over"', "last = 30"), "chart[0].last is not allowed here"),
    # relative
    (
        "relative not true or false",
        chart("relative = 1"),
        "chart[0].relative must be true or false",
    ),
    (
        "relative true along over",
        chart('x = "over"', "relative = true"),
        "chart[0].relative is not allowed here",
    ),
    (
        "relative false along over",
        chart('x = "over"', "relative = false"),
        "chart[0].relative is not allowed here",
    ),
    # x_scale
    (
        "x_scale neither value",
        numbered(chart('x = "over"', 'x_scale = "ln"')),
        "chart[0].x_scale must be one of linear, log",
    ),
    (
        "x_scale not a text",
        numbered(chart('x = "over"', "x_scale = 1")),
        "chart[0].x_scale must be one of linear, log",
    ),
    (
        "x_scale along the entries",
        numbered(chart('x = "entries"', 'x_scale = "linear"')),
        "chart[0].x_scale is not allowed here",
    ),
    (
        "x_scale along the entries by default",
        numbered(chart('x_scale = "log"')),
        "chart[0].x_scale is not allowed here",
    ),
    (
        "x_scale of texts",
        chart('x = "over"', 'x_scale = "linear"'),
        "chart[0].x_scale needs every over text of the table search to be a number",
    ),
    (
        "x_scale of a number not finite",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["10", "1e999"]'),
        "chart[0].x_scale needs every over text of the table search to be a number",
    ),
    (
        "x_scale of numbers that decrease",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["100", "10"]'),
        "chart[0].x_scale needs the over texts of the table search to increase",
    ),
    (
        "x_scale of one number twice",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["1", "1.0"]'),
        "chart[0].x_scale needs the over texts of the table search to increase",
    ),
    # the numbers are compared as floats: 2**53 + 1 is 2**53 as a float (docs/spec.md, "The rules")
    (
        "x_scale of integers equal as floats",
        numbered(
            chart('x = "over"', 'x_scale = "linear"'), '["9007199254740992", "9007199254740993"]'
        ),
        "chart[0].x_scale needs the over texts of the table search to increase",
    ),
    # an increase before the fault, so that every pair is compared
    (
        "x_scale of numbers that increase, then decrease",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["1", "3", "2"]'),
        "chart[0].x_scale needs the over texts of the table search to increase",
    ),
    (
        "x_scale log of 0",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["0", "10"]'),
        "chart[0].x_scale is log, and the over text 0 of the table search is not above 0",
    ),
    (
        "x_scale log of -1",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["-1", "10"]'),
        "chart[0].x_scale is log, and the over text -1 of the table search is not above 0",
    ),
    # the form of a number of a record, which Python's float and a match at the start pass
    *[
        (
            f"x_scale of {over}",
            numbered(chart('x = "over"', 'x_scale = "linear"'), over),
            "chart[0].x_scale needs every over text of the table search to be a number",
        )
        for over in ('["+1", "10"]', '[".5", "10"]', '["1_0", "100"]', '["10", "100x"]')
    ],
    # digits that are not ASCII, Arabic-Indic 1 and 0, which float and \d take
    (
        "x_scale of digits that are not ASCII",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["1", "\u0661\u0660"]'),
        "chart[0].x_scale needs every over text of the table search to be a number",
    ),
    # of two texts not above 0, the first is named
    (
        "x_scale log of -1 and 0",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["-1", "0", "10"]'),
        "chart[0].x_scale is log, and the over text -1 of the table search is not above 0",
    ),
    # unit
    (
        "unit none of the eight",
        chart('unit = "sec"'),
        "chart[0].unit must be one of s, ms, us, ns, GB, MB, KB, B",
    ),
    (
        "unit not a text",
        chart("unit = 1"),
        "chart[0].unit must be one of s, ms, us, ns, GB, MB, KB, B",
    ),
    (
        "unit with relative",
        chart("relative = true", 'unit = "us"'),
        "chart[0].unit is not allowed here",
    ),
    (
        "unit with panels metrics",
        chart('panels = "metrics"', 'unit = "us"'),
        "chart[0].unit is not allowed here",
    ),
    # y_scale
    ("y_scale true", chart("y_scale = true"), "chart[0].y_scale must be one of linear, log"),
    ("y_scale a number", chart("y_scale = 1"), "chart[0].y_scale must be one of linear, log"),
    ("y_scale ln", chart('y_scale = "ln"'), "chart[0].y_scale must be one of linear, log"),
    # band: a pair
    *[
        (f"band {name}", chart(f"band = {value}"), f"chart[0].band {p}")
        for name, value, p in BAD_PAIRS
    ],
    *[
        (f"band log {name}", chart('y_scale = "log"', f"band = {value}"), f"chart[0].band {p}")
        for name, value, p in BAD_LOG_PAIRS
    ],
    # band: a table
    ("band an empty table", chart("band = {}"), "chart[0].band is missing"),
    *[
        (
            f"band label {name}",
            chart(f'band = {{ "query/t4/small" = {value} }}'),
            f'chart[0].band["query/t4/small"] {p}',
        )
        for name, value, p in BAD_PAIRS
    ],
    *[
        (
            f"band label log {name}",
            chart('y_scale = "log"', f'band = {{ "query/t4/small" = {value} }}'),
            f'chart[0].band["query/t4/small"] {p}',
        )
        for name, value, p in BAD_LOG_PAIRS
    ],
    (
        "band label of another table",
        chart('band = { "inputs/small" = [1, 2] }'),
        "chart[0].band must be keys of the table search",
    ),
    (
        "band label along over with no *",
        chart('x = "over"', 'band = { "query/t4/small" = [1, 2] }'),
        "chart[0].band must be keys of the table search, with * for its over text",
    ),
    (
        "band label not among the keys",
        chart('keys = ["query/t4/small"]', 'band = { "query/t4/large" = [1, 2] }'),
        "chart[0].band must be among the chart's keys",
    ),
    # band: not allowed
    (
        "band with relative",
        chart("relative = true", "band = [1, 2]"),
        "chart[0].band is not allowed here",
    ),
    (
        "band table with relative",
        chart("relative = true", 'band = { "query/t4/small" = [1, 2] }'),
        "chart[0].band is not allowed here",
    ),
    (
        "band with panels metrics",
        chart('panels = "metrics"', "band = [1, 2]"),
        "chart[0].band is not allowed here",
    ),
    (
        "band table with panels metrics",
        chart('panels = "metrics"', 'band = { "query/t4/small" = [1, 2] }'),
        "chart[0].band is not allowed here",
    ),
    # a key checked against one before it in the example, though the file gives it first
    (
        "last before x over in the file",
        chart("last = 30", 'x = "over"'),
        "chart[0].last is not allowed here",
    ),
    (
        "unit before relative in the file",
        chart('unit = "us"', "relative = true"),
        "chart[0].unit is not allowed here",
    ),
    (
        "band before a log y_scale in the file",
        chart("band = [0, 1]", 'y_scale = "log"'),
        "chart[0].band must be two numbers above 0",
    ),
    # a second chart is named by its place
    (
        "a second chart",
        chart() + changed(CHART, ('id = "times"', 'id = "other"')) + 'y_scale = "ln"\n',
        "chart[1].y_scale must be one of linear, log",
    ),
]


# The order of a chart's faults (docs/spec.md, "The errors"), each case as `CHART_ERRORS`'.
CHART_ORDER: list[tuple[str, str, str]] = [
    (
        "the first unknown key in the file's order",
        chart("zeta = 1", "alpha = 1"),
        "unknown key chart[0].zeta",
    ),
    (
        "x before y_scale, though the file gives it after",
        chart('y_scale = "ln"', 'x = "both"'),
        "chart[0].x must be one of entries, over",
    ),
    (
        "an unknown key before a missing id",
        changed(chart('colour = "red"'), ('id = "times"\n', "")),
        "unknown key chart[0].colour",
    ),
    # this case passes at the stubs, which read no chart: it pins that a chart is checked after
    # the tables
    (
        "a table's fault before a chart's table",
        changed(chart(table="nothing"), (FIRST_ROW, '{ key = "", label = ["threshold 4"] }')),
        "table[0].rows[0].key must be a text that is not empty",
    ),
    (
        "last's value before its being allowed",
        chart('x = "over"', "last = 0"),
        "chart[0].last must be a whole number above 0",
    ),
    (
        "share_y's value before its being allowed",
        chart("share_y = 1"),
        "chart[0].share_y must be true or false",
    ),
    (
        "relative's value before its being allowed",
        chart('x = "over"', "relative = 1"),
        "chart[0].relative must be true or false",
    ),
    (
        "x_scale's value before its being allowed",
        chart('x_scale = "ln"'),
        "chart[0].x_scale must be one of linear, log",
    ),
    (
        "unit's value before its being allowed",
        chart("relative = true", 'unit = "sec"'),
        "chart[0].unit must be one of s, ms, us, ns, GB, MB, KB, B",
    ),
    (
        "band's value before its being allowed",
        chart('panels = "metrics"', "band = [2, 1]"),
        "chart[0].band must be two numbers, the first not the greater",
    ),
    # a band's value is its being a pair or a table, and a pair's numbers and their order; the
    # rest is checked after its being allowed
    (
        "band's being allowed before its being above 0",
        chart("relative = true", 'y_scale = "log"', "band = [0, 1]"),
        "chart[0].band is not allowed here",
    ),
    (
        "band's being allowed before its having a label",
        chart("relative = true", "band = {}"),
        "chart[0].band is not allowed here",
    ),
    (
        "band's being allowed before a label's pair",
        chart("relative = true", 'band = { "query/t4/small" = [2, 1] }'),
        "chart[0].band is not allowed here",
    ),
    # each key of the example before the next, each with a fault of its own value, and given after
    # the next in the file
    (
        "id before table",
        changed(
            chart(table="nothing"),
            ('id = "times"\ntable = "nothing"\n', 'table = "nothing"\nid = "Times"\n'),
        ),
        "chart[0].id must be letters a to z, digits and _",
    ),
    (
        "metric before x",
        changed(chart(metric="1"), ("metric = 1\n", 'x = "both"\nmetric = 1\n')),
        "chart[0].metric must be a text that is not empty",
    ),
    (
        "panels before share_y",
        chart("share_y = 1", 'panels = "cells"'),
        "chart[0].panels must be one of rows, columns, over, metrics",
    ),
    (
        "share_y before last",
        chart("last = 0", 'panels = "rows"', "share_y = 1"),
        "chart[0].share_y must be true or false",
    ),
    (
        "last before relative",
        chart("relative = 1", "last = 0"),
        "chart[0].last must be a whole number above 0",
    ),
    (
        "relative before x_scale",
        chart('x_scale = "ln"', "relative = 1"),
        "chart[0].relative must be true or false",
    ),
    (
        "x_scale before unit",
        chart('unit = "sec"', 'x_scale = "ln"'),
        "chart[0].x_scale must be one of linear, log",
    ),
    (
        "unit before y_scale",
        chart('y_scale = "ln"', 'unit = "sec"'),
        "chart[0].unit must be one of s, ms, us, ns, GB, MB, KB, B",
    ),
    (
        "y_scale before band",
        chart("band = [2, 1]", 'y_scale = "ln"'),
        "chart[0].y_scale must be one of linear, log",
    ),
    # of one chart
    (
        "table before metric",
        chart(table="nothing", metric="1"),
        "chart[0].table must be a table's id",
    ),
    (
        "x over of a table with no over before keys",
        chart('x = "over"', 'keys = ["nothing"]', table="inputs", metric='"words"'),
        "chart[0].x must be entries, since the table inputs has no over",
    ),
    (
        "keys before panels",
        chart('keys = ["nothing"]', 'panels = "columns"'),
        "chart[0].keys must be keys of the table search",
    ),
    (
        "panels before the metrics' kinds",
        chart('panels = "columns"', metric='["time_ns", "instructions"]'),
        "chart[0].panels must not be columns, since the table search is not a pivot table",
    ),
    (
        "the metrics' kinds before the number of lines",
        chart(table="pairs", metric='["at_most_ratio", "time_ns"]', base=PAIRS),
        "chart[0].metric must be metrics of one unit",
    ),
    (
        "the number of lines before last",
        chart("last = 0", table="pairs", metric=BOUNDS_METRIC, base=PAIRS),
        "chart[0].metric must be one metric, since the chart has 8 lines",
    ),
    (
        "x_scale: a text before a decrease",
        numbered(chart('x = "over"', 'x_scale = "linear"'), '["100", "10", "x"]'),
        "chart[0].x_scale needs every over text of the table search to be a number",
    ),
    (
        "x_scale: a decrease before a text not above 0",
        numbered(chart('x = "over"', 'x_scale = "log"'), '["10", "0"]'),
        "chart[0].x_scale needs the over texts of the table search to increase",
    ),
    (
        "x_scale before y_scale",
        chart('x = "over"', 'x_scale = "linear"', 'y_scale = "ln"'),
        "chart[0].x_scale needs every over text of the table search to be a number",
    ),
    (
        "band: the order before being above 0",
        chart('y_scale = "log"', "band = [2, -1]"),
        "chart[0].band must be two numbers, the first not the greater",
    ),
    (
        "band: a label's pair before the label",
        chart('band = { "nothing" = [2, 1] }'),
        'chart[0].band["nothing"] must be two numbers, the first not the greater',
    ),
    (
        "band: a label of no key before a label not among the keys",
        chart('keys = ["query/t4/small"]', 'band = { "nothing" = [1, 2] }'),
        "chart[0].band must be keys of the table search",
    ),
    # each label whole, in the file's order: the first's last check before the second's first
    (
        "band: each label whole in the file's order",
        chart(
            'keys = ["query/t4/small"]', 'band = { "query/t4/large" = [1, 2], "nothing" = [1, 2] }'
        ),
        "chart[0].band must be among the chart's keys",
    ),
    # a second label's faulty pair after a first label that is not among the keys
    (
        "band: each label whole, before a later label's pair",
        chart(
            'keys = ["query/t4/small"]',
            'band = { "query/t4/large" = [1, 2], "query/t4/small" = [2, 1] }',
        ),
        "chart[0].band must be among the chart's keys",
    ),
    # among the other parts
    (
        "the first chart before the second",
        chart('keys = ["nothing"]')
        + changed(CHART, ('id = "times"', 'id = "other"'))
        + 'y_scale = "ln"\n',
        "chart[0].keys must be keys of the table search",
    ),
    (
        "a chart before a block",
        changed(chart('keys = ["nothing"]'), ('command = "python3 words.py"\n', "")),
        "chart[0].keys must be keys of the table search",
    ),
    (
        "a chart before a key in two rows",
        changed(chart('keys = ["nothing"]'), (HIDDEN_ROW, '{ key = "query/t4/small" }')),
        "chart[0].keys must be keys of the table search",
    ),
    # a chart loads against the first table of its id, which has over where the second has none;
    # this case passes at the stubs, which read no chart
    (
        "a chart against the first of two tables, before the ids",
        changed(chart('x = "over"'), ('id = "inputs"', 'id = "search"')),
        "the id search is used twice",
    ),
    (
        "a chart's fault before two tables of one id",
        changed(chart('keys = ["nothing"]'), ('id = "inputs"', 'id = "search"')),
        "chart[0].keys must be keys of the table search",
    ),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in CHART_ERRORS + CHART_ORDER],
    ids=[case[0] for case in CHART_ERRORS + CHART_ORDER],
)
def test_chart_errors(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


# The labels, the titles and the lines (docs/spec.md, "Charts", "The labels" and "The panels and
# the lines").

SEARCH = read_settings(SAMPLE).tables[0]
PIVOT_SEARCH = read_settings(PIVOT).tables[0]
PIVOT_ROWS_SEARCH = read_settings(PIVOT_ROWS).tables[0]
PAIRS_PAIRS = read_settings(PAIRS).tables[2]
INPUTS_TABLE = read_settings(SAMPLE).tables[1]
PIVOT_NO_OVER_SEARCH = read_settings(PIVOT_NO_OVER).tables[0]
PIVOT_ROWS_NO_OVER_SEARCH = read_settings(PIVOT_ROWS_NO_OVER).tables[0]

# Each table by its name in the cases.
TABLES = {
    "search": SEARCH,
    "PIVOT_TABLE": PIVOT_SEARCH,
    "PIVOT_ROWS_TABLE": PIVOT_ROWS_SEARCH,
    "PAIRS_TABLE": PAIRS_PAIRS,
    "inputs": INPUTS_TABLE,
    "PIVOT_NO_OVER": PIVOT_NO_OVER_SEARCH,
    "PIVOT_ROWS_NO_OVER": PIVOT_ROWS_NO_OVER_SEARCH,
}

# The labels of each table along each x, written by hand, in order.
LABELS: dict[tuple[str, str], tuple[Label, ...]] = {
    ("search", "entries"): (
        Label("query/t4/small", 0, None, "small"),
        Label("query/top10/small", 1, None, "small"),
        Label("query/t4/large", 0, None, "large"),
        Label("query/top10/large", 1, None, "large"),
    ),
    ("search", "over"): (
        Label("query/t4/*", 0, None, None),
        Label("query/top10/*", 1, None, None),
    ),
    # the third column's key is the first's, and is passed over
    ("PIVOT_TABLE", "entries"): (
        Label("query/t4/small", None, 0, "small"),
        Label("query/top10/small", None, 1, "small"),
        Label("query/t4/large", None, 0, "large"),
        Label("query/top10/large", None, 1, "large"),
    ),
    ("PIVOT_TABLE", "over"): (
        Label("query/t4/*", None, 0, None),
        Label("query/top10/*", None, 1, None),
    ),
    ("PIVOT_ROWS_TABLE", "entries"): (
        Label("query/t4/small", 0, 0, "small"),
        Label("query/top10/small", 1, 0, "small"),
        Label("query/t4/large", 0, 0, "large"),
        Label("query/top10/large", 1, 0, "large"),
    ),
    ("PIVOT_ROWS_TABLE", "over"): (
        Label("query/t4/*", 0, 0, None),
        Label("query/top10/*", 1, 0, None),
    ),
    ("PAIRS_TABLE", "entries"): (
        Label("pairs/whole/a/4", 0, 0, "4"),
        Label("pairs/whole/b/4", 0, 1, "4"),
        Label("pairs/internal/a/4", 1, 0, "4"),
        Label("pairs/internal/b/4", 1, 1, "4"),
        Label("pairs/whole/a/5", 0, 0, "5"),
        Label("pairs/whole/b/5", 0, 1, "5"),
        Label("pairs/internal/a/5", 1, 0, "5"),
        Label("pairs/internal/b/5", 1, 1, "5"),
    ),
    # a plain table with no over: no label has an over text
    ("inputs", "entries"): (Label("inputs/small", 0, None, None),),
    # pivot tables with no over; the third column's key is the first's, and is passed over
    ("PIVOT_NO_OVER", "entries"): (
        Label("query/t4/small", None, 0, None),
        Label("query/top10/small", None, 1, None),
    ),
    ("PIVOT_ROWS_NO_OVER", "entries"): (
        Label("query/t4/small", 0, 0, None),
        Label("query/top10/small", 1, 0, None),
    ),
    ("PAIRS_TABLE", "over"): (
        Label("pairs/whole/a/*", 0, 0, None),
        Label("pairs/whole/b/*", 0, 1, None),
        Label("pairs/internal/a/*", 1, 0, None),
        Label("pairs/internal/b/*", 1, 1, None),
    ),
}


@pytest.mark.parametrize(("name", "x"), list(LABELS), ids=[f"{n} {x}" for n, x in LABELS])
def test_labels(name: str, x: str) -> None:
    assert labels(TABLES[name], x) == LABELS[name, x]


# The key that each label along over stands for at each over text of its table, by hand.
LABEL_KEYS: dict[str, list[tuple[str, str, str]]] = {
    "search": [
        ("query/t4/*", "small", "query/t4/small"),
        ("query/t4/*", "large", "query/t4/large"),
        ("query/top10/*", "small", "query/top10/small"),
        ("query/top10/*", "large", "query/top10/large"),
    ],
    "PAIRS_TABLE": [
        ("pairs/whole/a/*", "4", "pairs/whole/a/4"),
        ("pairs/whole/a/*", "5", "pairs/whole/a/5"),
        ("pairs/whole/b/*", "4", "pairs/whole/b/4"),
        ("pairs/whole/b/*", "5", "pairs/whole/b/5"),
        ("pairs/internal/a/*", "4", "pairs/internal/a/4"),
        ("pairs/internal/a/*", "5", "pairs/internal/a/5"),
        ("pairs/internal/b/*", "4", "pairs/internal/b/4"),
        ("pairs/internal/b/*", "5", "pairs/internal/b/5"),
    ],
}
LABEL_KEYS["PIVOT_TABLE"] = LABEL_KEYS["search"]
LABEL_KEYS["PIVOT_ROWS_TABLE"] = LABEL_KEYS["search"]


@pytest.mark.parametrize("name", list(LABEL_KEYS))
def test_label_key(name: str) -> None:
    by_text = {label.text: label for label in LABELS[name, "over"]}
    assert [label_key(by_text[text], over) for text, over, _ in LABEL_KEYS[name]] == [
        key for _, _, key in LABEL_KEYS[name]
    ]


# Each case: the table's name, x, panels, and the panel's title and the line's label of every
# label, in the labels' order, written by hand from docs/spec.md, "The panels and the lines".
TITLES_AND_LINES: list[tuple[str, str, str, list[str], list[str]]] = [
    (
        "search",
        "entries",
        "rows",
        ["query/t4/*", "query/top10/*", "query/t4/*", "query/top10/*"],
        ["small", "small", "large", "large"],
    ),
    (
        "search",
        "entries",
        "over",
        ["small", "small", "large", "large"],
        ["query/t4/*", "query/top10/*", "query/t4/*", "query/top10/*"],
    ),
    ("search", "over", "rows", ["query/t4/*", "query/top10/*"], ["", ""]),
    (
        "PIVOT_TABLE",
        "entries",
        "columns",
        ["query/t4/*", "query/top10/*", "query/t4/*", "query/top10/*"],
        ["small", "small", "large", "large"],
    ),
    (
        "PIVOT_TABLE",
        "entries",
        "over",
        ["small", "small", "large", "large"],
        ["query/t4/*", "query/top10/*", "query/t4/*", "query/top10/*"],
    ),
    ("PIVOT_TABLE", "over", "columns", ["query/t4/*", "query/top10/*"], ["", ""]),
    (
        "PIVOT_ROWS_TABLE",
        "entries",
        "rows",
        ["t4", "top10", "t4", "top10"],
        ["query/*/small", "query/*/small", "query/*/large", "query/*/large"],
    ),
    (
        "PIVOT_ROWS_TABLE",
        "entries",
        "columns",
        ["query/*/*"] * 4,
        ["t4, small", "top10, small", "t4, large", "top10, large"],
    ),
    (
        "PIVOT_ROWS_TABLE",
        "entries",
        "over",
        ["small", "small", "large", "large"],
        ["query/t4/*", "query/top10/*", "query/t4/*", "query/top10/*"],
    ),
    ("PIVOT_ROWS_TABLE", "over", "rows", ["t4", "top10"], ["query/*/*", "query/*/*"]),
    ("PIVOT_ROWS_TABLE", "over", "columns", ["query/*/*", "query/*/*"], ["t4", "top10"]),
    (
        "PAIRS_TABLE",
        "entries",
        "rows",
        ["whole", "whole", "internal", "internal"] * 2,
        [
            "pairs/*/a/4",
            "pairs/*/b/4",
            "pairs/*/a/4",
            "pairs/*/b/4",
            "pairs/*/a/5",
            "pairs/*/b/5",
            "pairs/*/a/5",
            "pairs/*/b/5",
        ],
    ),
    (
        "PAIRS_TABLE",
        "entries",
        "columns",
        ["pairs/*/a/*", "pairs/*/b/*"] * 4,
        [
            "whole, 4",
            "whole, 4",
            "internal, 4",
            "internal, 4",
            "whole, 5",
            "whole, 5",
            "internal, 5",
            "internal, 5",
        ],
    ),
    (
        "PAIRS_TABLE",
        "entries",
        "over",
        ["4", "4", "4", "4", "5", "5", "5", "5"],
        ["pairs/whole/a/*", "pairs/whole/b/*", "pairs/internal/a/*", "pairs/internal/b/*"] * 2,
    ),
    (
        "PAIRS_TABLE",
        "over",
        "rows",
        ["whole", "whole", "internal", "internal"],
        ["pairs/*/a/*", "pairs/*/b/*", "pairs/*/a/*", "pairs/*/b/*"],
    ),
    (
        "PAIRS_TABLE",
        "over",
        "columns",
        ["pairs/*/a/*", "pairs/*/b/*", "pairs/*/a/*", "pairs/*/b/*"],
        ["whole", "whole", "internal", "internal"],
    ),
    # with no over, the line of a row's panel is the empty text
    ("inputs", "entries", "rows", ["inputs/small"], [""]),
    # pivot tables with no over: with neither a row nor an over text, the empty text
    ("PIVOT_NO_OVER", "entries", "columns", ["query/t4/small", "query/top10/small"], ["", ""]),
    ("PIVOT_ROWS_NO_OVER", "entries", "rows", ["t4", "top10"], ["query/*/small"] * 2),
    ("PIVOT_ROWS_NO_OVER", "entries", "columns", ["query/*/small"] * 2, ["t4", "top10"]),
]

# Each different title once and the label of each different line once, in the labels' order,
# written by hand from docs/spec.md, "The panels and the lines", by the case's name, x and panels.
DIFFERENT: dict[tuple[str, str, str], tuple[list[str], list[str]]] = {
    ("search", "entries", "rows"): (["query/t4/*", "query/top10/*"], ["small", "large"]),
    ("search", "entries", "over"): (["small", "large"], ["query/t4/*", "query/top10/*"]),
    ("search", "over", "rows"): (["query/t4/*", "query/top10/*"], [""]),
    ("PIVOT_TABLE", "entries", "columns"): (["query/t4/*", "query/top10/*"], ["small", "large"]),
    ("PIVOT_TABLE", "entries", "over"): (["small", "large"], ["query/t4/*", "query/top10/*"]),
    ("PIVOT_TABLE", "over", "columns"): (["query/t4/*", "query/top10/*"], [""]),
    ("PIVOT_ROWS_TABLE", "entries", "rows"): (
        ["t4", "top10"],
        ["query/*/small", "query/*/large"],
    ),
    ("PIVOT_ROWS_TABLE", "entries", "columns"): (
        ["query/*/*"],
        ["t4, small", "top10, small", "t4, large", "top10, large"],
    ),
    ("PIVOT_ROWS_TABLE", "entries", "over"): (["small", "large"], ["query/t4/*", "query/top10/*"]),
    ("PIVOT_ROWS_TABLE", "over", "rows"): (["t4", "top10"], ["query/*/*"]),
    ("PIVOT_ROWS_TABLE", "over", "columns"): (["query/*/*"], ["t4", "top10"]),
    ("PAIRS_TABLE", "entries", "rows"): (
        ["whole", "internal"],
        ["pairs/*/a/4", "pairs/*/b/4", "pairs/*/a/5", "pairs/*/b/5"],
    ),
    ("PAIRS_TABLE", "entries", "columns"): (
        ["pairs/*/a/*", "pairs/*/b/*"],
        ["whole, 4", "internal, 4", "whole, 5", "internal, 5"],
    ),
    ("PAIRS_TABLE", "entries", "over"): (
        ["4", "5"],
        ["pairs/whole/a/*", "pairs/whole/b/*", "pairs/internal/a/*", "pairs/internal/b/*"],
    ),
    ("PAIRS_TABLE", "over", "rows"): (["whole", "internal"], ["pairs/*/a/*", "pairs/*/b/*"]),
    ("PAIRS_TABLE", "over", "columns"): (["pairs/*/a/*", "pairs/*/b/*"], ["whole", "internal"]),
    ("inputs", "entries", "rows"): (["inputs/small"], [""]),
    ("PIVOT_NO_OVER", "entries", "columns"): (["query/t4/small", "query/top10/small"], [""]),
    ("PIVOT_ROWS_NO_OVER", "entries", "rows"): (["t4", "top10"], ["query/*/small"]),
    ("PIVOT_ROWS_NO_OVER", "entries", "columns"): (["query/*/small"], ["t4", "top10"]),
}


# The parts of a label's line by the panels, as docs/spec.md, "The panels and the lines", says:
# all its parts but that of the panels.
LINE_PARTS: dict[str, Callable[[Label], tuple[int | None, int | None, str | None]]] = {
    "rows": lambda label: (None, label.column, label.over),
    "columns": lambda label: (label.row, None, label.over),
    "over": lambda label: (label.row, label.column, None),
}


@pytest.mark.parametrize(
    ("name", "x", "panels", "titles", "lines"),
    TITLES_AND_LINES,
    ids=[f"{n} {x} {p}" for n, x, p, _, _ in TITLES_AND_LINES],
)
def test_titles_and_lines(
    name: str, x: str, panels: str, titles: list[str], lines: list[str]
) -> None:
    table = TABLES[name]
    these = LABELS[name, x]
    # the title and the line's label of every label
    assert [panel_title(table, label, panels) for label in these] == titles
    assert [line_label(table, label, panels) for label in these] == lines
    # the parts of every label's line: its row, column and over, that of panels made None
    assert [line_parts(label, panels) for label in these] == [
        LINE_PARTS[panels](label) for label in these
    ]
    # each different title once, and the label of each different line once
    first_of_each_line: dict[tuple[int | None, int | None, str | None], str] = {}
    for label, text in zip(these, lines, strict=True):
        first_of_each_line.setdefault(line_parts(label, panels), text)
    different = (list(dict.fromkeys(titles)), list(first_of_each_line.values()))
    assert different == DIFFERENT[name, x, panels]


def test_label_key_along_the_entries() -> None:
    # docs/spec.md, "The labels": a label along the entries is its key, at any over text
    for name in TABLES:
        if TABLES[name].over is None:
            continue
        for label in LABELS[name, "entries"]:
            other = next(text for text in TABLES[name].over or () if text != label.over)
            assert label_key(label, other) == label.text


def test_one_line_is_its_parts_but_one() -> None:
    # docs/spec.md, "The panels and the lines": with panels of columns, two labels of one row and
    # one over text are one line, and two of one row and column are not
    by_text = {label.text: label for label in LABELS["PAIRS_TABLE", "entries"]}
    whole_a_4, whole_b_4, whole_a_5 = (
        by_text[text] for text in ("pairs/whole/a/4", "pairs/whole/b/4", "pairs/whole/a/5")
    )
    assert line_parts(whole_a_4, "columns") == line_parts(whole_b_4, "columns")
    assert line_parts(whole_a_4, "columns") != line_parts(whole_a_5, "columns")


# A noise for a table or a row, a chart's warn, and each key's noise (docs/spec.md, "The settings",
# "The rules" and "The errors").

# The settings `S`, which `tests/support.py` holds: a page, one criterion source, and two tables,
# each of whose rows and tables has a noise or has none. The texts below are parts of it, each
# there exactly once, which `changed` checks where a case replaces one.
S = S_SETTINGS
S_TOP = "noise = { time_ns = 3, instructions = 1 }\n"
S_ROW_A = '{ key = "a", label = ["a"] }'
S_ROW_B = '{ key = "b", label = ["b"], noise = { time_ns = 9 } }'
S_ROW_C = '{ key = "c", label = ["c"] }'
S_ROW_D = '{ key = "d", label = ["d"], noise = { l1_misses = 5 } }'
S_SLOW_NOISE = "noise = { time_ns = 6 }\n"
S_FAST_ID = 'id = "fast"\n'
S_SLOW_ID = 'id = "slow"\n'
# The start of the second table, before which a line of the first table may be written.
S_SLOW_START = f"\n[[table]]\n{S_SLOW_ID}"

# `S` with no noise in any table or row, the top level's kept.
S_TOP_ONLY = changed(
    S,
    (S_ROW_B, '{ key = "b", label = ["b"] }'),
    (S_ROW_D, '{ key = "d", label = ["d"] }'),
    (S_SLOW_NOISE, ""),
)

# `S` with no noise anywhere.
S_NO_NOISE = changed(S_TOP_ONLY, (S_TOP, ""))

# The start of a file of settings that a case adds its tables to.
HEAD = """page = "docs/benchmarks.md"

[[source]]
reader = "criterion"
path = "target/criterion"
"""

# A plain table with over, whose one row has a noise.
OVER_TABLE = """
[[table]]
id = "over"
over = ["1", "2"]
over_head = "N"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "q/{}", label = ["q"], noise = { time_ns = 4 } }]
"""

# The plain table with over, with a second row that has no noise, so that its keys are made over
# by over, each over's rows inside it, and not row by row.
OVER_TWO_ROWS_TABLE = changed(
    OVER_TABLE,
    (
        'rows = [{ key = "q/{}", label = ["q"], noise = { time_ns = 4 } }]',
        'rows = [\n  { key = "q/{}", label = ["q"], noise = { time_ns = 4 } },\n'
        '  { key = "p/{}", label = ["p"] },\n]',
    ),
)

# A pivot table with rows and a noise, whose first row has a noise and whose second has none.
PIVOT_NOISE_ROWS = """
[[table]]
id = "pivot"
labels = ["Op"]
columns = [
  { head = "X", key = "x/{row}", metric = "time_ns" },
  { head = "Y", key = "y/{row}", metric = "time_ns" },
]
rows = [
  { key = "r", label = ["r"], noise = { time_ns = 4 } },
  { key = "s", label = ["s"] },
]
noise = { time_ns = 2 }
"""

# A pivot table with rows, over texts and a noise, whose keys fill both `{row}` and `{}`.
PIVOT_OVER_NOISE_ROWS = """
[[table]]
id = "pivot"
over = ["1", "2"]
over_head = "N"
labels = ["Op"]
columns = [
  { head = "X", key = "x/{row}/{}", metric = "time_ns" },
  { head = "Y", key = "y/{row}/{}", metric = "time_ns" },
]
rows = [
  { key = "r", label = ["r"], noise = { time_ns = 4 } },
  { key = "s", label = ["s"] },
]
noise = { time_ns = 2 }
"""

# A pivot table with no rows and a noise.
PIVOT_NOISE_NO_ROWS = """
[[table]]
id = "pivot"
columns = [
  { head = "X", key = "x", metric = "time_ns" },
  { head = "Y", key = "y", metric = "time_ns" },
]
noise = { time_ns = 2 }
"""

# A hidden table with a noise, whose first row has none and whose second has one below the table's.
HIDDEN_NOISE = """
[[table]]
id = "hidden"
show = false
rows = [{ key = "h1" }, { key = "h2", noise = { time_ns = 2 } }]
noise = { time_ns = 4 }
"""

# A hidden table with no noise, written after `HIDDEN_NOISE`, whose table and last row each name a
# metric that it does not, and whose id is before `hidden` in the alphabet.
AFTER_HIDDEN = """
[[table]]
id = "after"
show = false
rows = [{ key = "z" }]
"""


def noises(loaded: Settings) -> list[tuple[tuple[str, float], ...]]:
    """Each table's noise, then each of its rows', table by table."""
    return [
        noise for table in loaded.tables for noise in (table.noise, *(r.noise for r in table.rows))
    ]


def assert_floats(loaded: Settings) -> None:
    """Every number of every noise table of the settings is a `float`, not an `int`."""
    for noise in [loaded.noise, *noises(loaded)]:
        assert [type(number) for _, number in noise] == [float] * len(noise)


# Each case: its id, the text, and each table's noise, then each of its rows', table by table.
NOISE_LOADS: list[tuple[str, str, list[tuple[tuple[str, float], ...]]]] = [
    # a table's and a row's read where they are, each number a float
    ("S", S, [(), (), (("time_ns", 9.0),), (("time_ns", 6.0),), (), (("l1_misses", 5.0),)]),
    # the file's order, which is not the names' order
    (
        "names not in order",
        changed(
            S_NO_NOISE,
            (S_SLOW_START, "noise = { z_ns = 2, a_ns = 1.5 }\n" + S_SLOW_START),
            (S_ROW_C, '{ key = "c", label = ["c"], noise = { z_ns = 2, a_ns = 1.5 } }'),
        ),
        [(("z_ns", 2.0), ("a_ns", 1.5)), (), (), (), (("z_ns", 2.0), ("a_ns", 1.5)), ()],
    ),
    # a table with no name is as no noise
    (
        "empty tables",
        changed(
            S_NO_NOISE,
            (S_SLOW_START, "noise = {}\n" + S_SLOW_START),
            (S_ROW_A, '{ key = "a", label = ["a"], noise = {} }'),
        ),
        [(), (), (), (), (), ()],
    ),
    # a name is any text, the empty text and one with a space too
    (
        "names empty and with a space",
        changed(
            S_NO_NOISE,
            (S_SLOW_START, 'noise = { "" = 3 }\n' + S_SLOW_START),
            (S_ROW_C, '{ key = "c", label = ["c"], noise = { "p q" = 2 } }'),
        ),
        [(("", 3.0),), (), (), (), (("p q", 2.0),), ()],
    ),
    # a hidden table and its row, which may have no columns and no labels, may have one
    ("hidden", HEAD + HIDDEN_NOISE, [(("time_ns", 4.0),), (), (("time_ns", 2.0),)]),
    # a pivot table with rows and its row, and a pivot table with none
    (
        "pivot with rows",
        HEAD + PIVOT_NOISE_ROWS,
        [(("time_ns", 2.0),), (("time_ns", 4.0),), ()],
    ),
    ("pivot with no rows", HEAD + PIVOT_NOISE_NO_ROWS, [(("time_ns", 2.0),)]),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [case[1:] for case in NOISE_LOADS],
    ids=[case[0] for case in NOISE_LOADS],
)
def test_table_and_row_noises_load(
    text: str, expected: list[tuple[tuple[str, float], ...]]
) -> None:
    loaded = read_settings(text)
    assert noises(loaded) == expected
    assert_floats(loaded)


def test_no_table_or_row_noise_loads_as_none() -> None:
    # Passes at the stubs, and is kept: it pins the fields' defaults, and that the top level's
    # noise is read as before.
    loaded = read_settings(S_TOP_ONLY)
    assert noises(loaded) == [(), (), (), (), (), ()]
    assert loaded.noise == (("time_ns", 3.0), ("instructions", 1.0))
    assert_floats(loaded)


# Each case: its id, the text, and the chart as it loads.
WARN_LOADS: list[tuple[str, str, Chart]] = [
    *(
        (
            f"warn {warn}",
            chart("band = [100, 500]", f'warn = "{warn}"'),
            replace(TIMES, band=(100.0, 500.0), warn=warn),
        )
        for warn in ("outside", "above", "below", "none")
    ),
    # Passes at the stubs, and is kept: the default, with a band and without.
    ("no warn", chart("band = [100, 500]"), replace(TIMES, band=(100.0, 500.0), warn="outside")),
    ("no warn and no band", chart(), replace(TIMES, warn="outside")),
    # warn beside a band of labels, not only a pair
    (
        "warn beside a band of one label",
        chart('band = { "query/t4/small" = [100, 500] }', 'warn = "above"'),
        replace(TIMES, bands=(("query/t4/small", (100.0, 500.0)),), warn="above"),
    ),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [case[1:] for case in WARN_LOADS],
    ids=[case[0] for case in WARN_LOADS],
)
def test_warn_loads(text: str, expected: Chart) -> None:
    assert read_settings(text).charts == (expected,)


# The problems of a table's and a row's noise.
TABLE_NOISE_TABLE = "table[{}].noise must be a table of a number for each metric"
TABLE_NOISE_NUMBER = 'table[0].noise["time_ns"] must be a number above 0'
ROW_NOISE_TABLE = "table[0].rows[1].noise must be a table of a number for each metric"
ROW_NOISE_NUMBER = 'table[0].rows[1].noise["time_ns"] must be a number above 0'
WARN_VALUE = "chart[0].warn must be one of outside, above, below, none"
WARN_NOT_ALLOWED = "chart[0].warn is not allowed here"

# What a noise table may be that no noise table is, and what no noise's number may be.
NOT_TABLES = ("3", '"3"', "[3]", "true")
NOT_ABOVE_0 = ("0", "-1", "true", '"3"', "inf", "nan", "1" + "0" * 400)

# The first table's labels and columns, which the second table's repeat.
FAST_COLUMNS = 'labels = ["Op"]\ncolumns = [{ head = "Time", metric = "time_ns" }]'


def fast_noise(value: str) -> str:
    """`S` with the first table's noise made `value`."""
    return changed(S, (S_SLOW_START, f"noise = {value}\n{S_SLOW_START}"))


def b_noise(value: str) -> str:
    """`S` with the noise of the first table's second row made `value`."""
    return changed(S, (S_ROW_B, f'{{ key = "b", label = ["b"], noise = {value} }}'))


# Each case: its id, the text, and the problem after "perfhistory.toml: ".
NOISE_AND_WARN_ERRORS: list[tuple[str, str, str]] = [
    *(
        (f"table noise {value}", fast_noise(value), TABLE_NOISE_TABLE.format(0))
        for value in NOT_TABLES
    ),
    *(
        (
            f"second table noise {value}",
            changed(S, (S_SLOW_NOISE, f"noise = {value}\n")),
            TABLE_NOISE_TABLE.format(1),
        )
        for value in NOT_TABLES
    ),
    *(
        (f"table noise of {value[:8]}", fast_noise(f"{{ time_ns = {value} }}"), TABLE_NOISE_NUMBER)
        for value in NOT_ABOVE_0
    ),
    *((f"row noise {value}", b_noise(value), ROW_NOISE_TABLE) for value in NOT_TABLES),
    *(
        (f"row noise of {value[:8]}", b_noise(f"{{ time_ns = {value} }}"), ROW_NOISE_NUMBER)
        for value in NOT_ABOVE_0
    ),
    # a row's name as it is written, where the `where` is the longest
    (
        "row noise of a name with a quote",
        changed(S, (S_ROW_A, """{ key = "a", label = ["a"], noise = { 'p"q' = 0 } }""")),
        'table[0].rows[0].noise["p"q"] must be a number above 0',
    ),
    # Pass at the stubs, and are kept: the top level's two messages are as they were.
    ("top level noise 3", changed(S_TOP_ONLY, (S_TOP, "noise = 3\n")), NOISE_TABLE),
    (
        "top level noise of 0",
        changed(S_TOP_ONLY, (S_TOP, "noise = { time_ns = 0 }\n")),
        'noise["time_ns"] must be a number above 0',
    ),
    # a warn's value, matched as it is written, beside a band
    *(
        (f"warn = {value}", chart("band = [100, 500]", f"warn = {value}"), WARN_VALUE)
        for value in ('"up"', "1", "true", '""', '"Above"', '"above "', '["above"]')
    ),
    # a warn of a right value with no band
    *(
        (f"warn {warn} with no band", chart(f'warn = "{warn}"'), WARN_NOT_ALLOWED)
        for warn in ("outside", "above", "below", "none")
    ),
    # Pass at the stubs, and are kept: a noise and a warn are known only where they are added.
    (
        "a column's noise",
        changed(
            S,
            (
                S_FAST_ID + FAST_COLUMNS,
                S_FAST_ID
                + 'labels = ["Op"]\n'
                + 'columns = [{ head = "Time", metric = "time_ns", noise = { time_ns = 3 } }]',
            ),
        ),
        "unknown key table[0].columns[0].noise",
    ),
    (
        "a chart's noise",
        chart("band = [100, 500]", "noise = { time_ns = 3 }"),
        "unknown key chart[0].noise",
    ),
    (
        "a table's warn",
        changed(S, (S_FAST_ID, S_FAST_ID + 'warn = "above"\n')),
        "unknown key table[0].warn",
    ),
    (
        "a row's warn",
        changed(S, (S_ROW_A, '{ key = "a", label = ["a"], warn = "above" }')),
        "unknown key table[0].rows[0].warn",
    ),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in NOISE_AND_WARN_ERRORS],
    ids=[case[0] for case in NOISE_AND_WARN_ERRORS],
)
def test_noise_and_warn_errors(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


def test_a_noise_just_above_0_loads() -> None:
    # the near miss of "a number above 0", in a table's and in a row's
    loaded = read_settings(fast_noise("{ time_ns = 0.001 }"))
    assert loaded.tables[0].noise == (("time_ns", 0.001),)
    loaded = read_settings(b_noise("{ time_ns = 0.001 }"))
    assert loaded.tables[0].rows[1].noise == (("time_ns", 0.001),)


# Each case: its id, the text with two faults, and the problem of the one reported (docs/spec.md,
# "The errors": the order of the checks).
NOISE_AND_WARN_ORDER: list[tuple[str, str, str]] = [
    # the first name in the file's order, which is not the names' order
    (
        "the first of two names at fault in a table's",
        fast_noise("{ z_ns = 0, a_ns = 0 }"),
        'table[0].noise["z_ns"] must be a number above 0',
    ),
    (
        "the first of two names at fault in a row's",
        b_noise("{ z_ns = 0, a_ns = 0 }"),
        'table[0].rows[1].noise["z_ns"] must be a number above 0',
    ),
    # a row's noise after its label, and after its key, each written after the noise
    (
        "a row's label before its noise",
        changed(S, (S_ROW_A, '{ key = "a", noise = 3, label = "x" }')),
        "table[0].rows[0].label must be a list of texts",
    ),
    (
        "a row's missing key before its noise",
        changed(S, (S_ROW_A, '{ noise = 3, label = ["a"] }')),
        "table[0].rows[0].key is missing",
    ),
    # the same of a hidden row, whose label is refused
    (
        "a hidden row's label before its noise",
        changed(
            HEAD + HIDDEN_NOISE, ('{ key = "h1" }', '{ key = "h1", noise = 3, label = ["x"] }')
        ),
        "table[0].rows[0].label is not allowed here",
    ),
    # a table's noise after all its rows, though written before them
    (
        "a second row's key before its table's noise",
        changed(
            S,
            (S_FAST_ID, f"{S_FAST_ID}noise = 3\n"),
            (S_ROW_B, '{ key = "", label = ["b"] }'),
        ),
        "table[0].rows[1].key must be a text that is not empty",
    ),
    # the same of a hidden table and of a pivot table
    (
        "a hidden table's second row's key before its noise",
        changed(
            HEAD + HIDDEN_NOISE,
            ("show = false\n", "show = false\nnoise = 3\n"),
            ('{ key = "h2", noise = { time_ns = 2 } }', '{ key = "" }'),
            ("noise = { time_ns = 4 }\n", ""),
        ),
        "table[0].rows[1].key must be a text that is not empty",
    ),
    (
        "a pivot table's second row's key before its noise",
        changed(
            HEAD + PIVOT_NOISE_ROWS,
            ('id = "pivot"\n', 'id = "pivot"\nnoise = 3\n'),
            ('{ key = "s", label = ["s"] }', '{ key = "", label = ["s"] }'),
            ("noise = { time_ns = 2 }\n", ""),
        ),
        "table[0].rows[1].key must be a text that is not empty",
    ),
    # one row's noise before the next row
    (
        "a first row's noise before a second row's key",
        changed(
            S,
            (S_ROW_A, '{ key = "a", label = ["a"], noise = 3 }'),
            (S_ROW_B, '{ key = "", label = ["b"] }'),
        ),
        "table[0].rows[0].noise must be a table of a number for each metric",
    ),
    # an unknown key before anything else of its part, written after a noise or a warn at fault
    (
        "a table's unknown key before its noise",
        fast_noise("3\n" + COLOR),
        "unknown key table[0].color",
    ),
    (
        "a row's unknown key before its noise",
        changed(S, (S_ROW_A, '{ key = "a", label = ["a"], noise = 3, color = "red" }')),
        "unknown key table[0].rows[0].color",
    ),
    (
        "a chart's unknown key before its warn",
        chart("band = [100, 500]", 'warn = "up"', 'color = "red"'),
        "unknown key chart[0].color",
    ),
    # a chart's warn after its band; its value before its being allowed
    (
        "a band before a warn",
        chart("band = [500, 100]", 'warn = "up"'),
        "chart[0].band must be two numbers, the first not the greater",
    ),
    ("a warn's value before its being allowed", chart('warn = "up"'), WARN_VALUE),
    # each chart's warn as it is read, not in a pass after the charts
    (
        "a first chart's warn before a second chart's band",
        chart("band = [100, 500]", 'warn = "up"') + OTHER + "band = [500, 100]\n",
        WARN_VALUE,
    ),
    # Passes at the stubs, and is kept: the top level's noise before any table's.
    (
        "the top level's noise before a table's",
        changed(fast_noise("3"), (S_TOP, "noise = 3\n")),
        NOISE_TABLE,
    ),
    # each table's noise as it is read, not in a pass after the tables
    (
        "a first table's noise before a second table's id",
        changed(fast_noise("3"), (S_SLOW_ID, "id = 1\n")),
        TABLE_NOISE_TABLE.format(0),
    ),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in NOISE_AND_WARN_ORDER],
    ids=[case[0] for case in NOISE_AND_WARN_ORDER],
)
def test_noise_and_warn_order(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


def in_order(mapping: dict[str, dict[str, float]]) -> list[tuple[str, list[tuple[str, float]]]]:
    """The mapping as lists, so that its order and that of each value is compared too."""
    return [(key, list(value.items())) for key, value in mapping.items()]


def assert_key_noise(text: str, expected: list[tuple[str, list[tuple[str, float]]]]) -> None:
    """`key_noise` of the settings of `text` is `expected`, in order, each number a `float`."""
    got = key_noise(read_settings(text))
    assert in_order(got) == expected
    assert all(type(number) is float for value in got.values() for number in value.values())


def test_key_noise() -> None:
    # docs/spec.md, "The rules": a key's noise for a metric is its row's, or else its table's, or
    # else the top level's; a row's that names one metric keeps its table's for the others
    assert_key_noise(
        S,
        [
            ("a", [("time_ns", 3.0), ("instructions", 1.0)]),
            ("b", [("time_ns", 9.0), ("instructions", 1.0)]),
            ("c", [("time_ns", 6.0), ("instructions", 1.0)]),
            ("d", [("time_ns", 6.0), ("instructions", 1.0), ("l1_misses", 5.0)]),
        ],
    )


# The head of the tables of other shapes, with a top level's noise of a metric that none of them
# names, so that each shape's keys are seen to take the top level's too, and before the others'.
NOISE_HEAD = changed(
    HEAD,
    (
        'page = "docs/benchmarks.md"\n',
        'page = "docs/benchmarks.md"\nnoise = { instructions = 1 }\n',
    ),
)

# Each case: its id, the text, and `key_noise` of its settings, in order.
KEY_NOISE_SHAPES: list[tuple[str, str, list[tuple[str, list[tuple[str, float]]]]]] = [
    # each key of a row of a table with over, not the row's template
    (
        "over",
        NOISE_HEAD + OVER_TABLE,
        [
            ("q/1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("q/2", [("instructions", 1.0), ("time_ns", 4.0)]),
        ],
    ),
    # the keys of a table with over in the order of its lines, over by over, not row by row
    (
        "over with two rows",
        NOISE_HEAD + OVER_TWO_ROWS_TABLE,
        [
            ("q/1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("p/1", [("instructions", 1.0)]),
            ("q/2", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("p/2", [("instructions", 1.0)]),
        ],
    ),
    # each column's key of a pivot row; the row's over its table's, and the table's for a row
    # with none
    (
        "pivot with rows",
        NOISE_HEAD + PIVOT_NOISE_ROWS,
        [
            ("x/r", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("y/r", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("x/s", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("y/s", [("instructions", 1.0), ("time_ns", 2.0)]),
        ],
    ),
    # a pivot table with over: each column's key with both `{row}` and `{}` filled, over by over,
    # each over's rows inside it, each row's columns inside that
    (
        "pivot with rows and over",
        NOISE_HEAD + PIVOT_OVER_NOISE_ROWS,
        [
            ("x/r/1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("y/r/1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("x/s/1", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("y/s/1", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("x/r/2", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("y/r/2", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("x/s/2", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("y/s/2", [("instructions", 1.0), ("time_ns", 2.0)]),
        ],
    ),
    # a pivot table with no rows, from its table's and the top level's
    (
        "pivot with no rows",
        NOISE_HEAD + PIVOT_NOISE_NO_ROWS,
        [
            ("x", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("y", [("instructions", 1.0), ("time_ns", 2.0)]),
        ],
    ),
    # a hidden table's keys; a row's below its table's, so not the largest of the three
    (
        "hidden",
        NOISE_HEAD + HIDDEN_NOISE,
        [
            ("h1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("h2", [("instructions", 1.0), ("time_ns", 2.0)]),
        ],
    ),
    # a table's noise and its last row's not carried into the table after it, and the tables in
    # the file's order, not sorted by their id
    (
        "a table after a table with a noise",
        NOISE_HEAD + HIDDEN_NOISE + AFTER_HIDDEN,
        [
            ("h1", [("instructions", 1.0), ("time_ns", 4.0)]),
            ("h2", [("instructions", 1.0), ("time_ns", 2.0)]),
            ("z", [("instructions", 1.0)]),
        ],
    ),
    # every key, with no noise anywhere
    ("no noise", S_NO_NOISE, [("a", []), ("b", []), ("c", []), ("d", [])]),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [case[1:] for case in KEY_NOISE_SHAPES],
    ids=[case[0] for case in KEY_NOISE_SHAPES],
)
def test_key_noise_of_each_shape(
    text: str, expected: list[tuple[str, list[tuple[str, float]]]]
) -> None:
    assert_key_noise(text, expected)


def test_key_noise_of_a_key_met_again() -> None:
    # two columns of a pivot row that show one key: no fault, and its row's noise
    text = changed(
        HEAD + PIVOT_NOISE_ROWS,
        ('key = "y/{row}"', 'key = "x/{row}"'),
        ('  { key = "s", label = ["s"] },\n', ""),
        ("noise = { time_ns = 2 }\n", ""),
    )
    assert in_order(key_noise(read_settings(text))) == [("x/r", [("time_ns", 4.0)])]


def test_key_noise_of_a_key_of_two_tables() -> None:
    # Settings made by hand, which no file loads as: two tables whose rows have one key. The key
    # met again is passed over, so its noise is that of the first row to stand for it.
    loaded = read_settings(HEAD + HIDDEN_NOISE)
    hidden = loaded.tables[0]
    first = replace(hidden, noise=(), rows=(Row("k", (), (("time_ns", 4.0),)),))
    second = replace(hidden, id="second", noise=(), rows=(Row("k", (), (("time_ns", 2.0),)),))
    got = key_noise(replace(loaded, tables=(first, second)))
    assert in_order(got) == [("k", [("time_ns", 4.0)])]


# A pivot table with rows, whose third row has no noise either, so that two rows of one table
# with no noise of their own are there.
PIVOT_NOISE_THREE_ROWS = changed(
    NOISE_HEAD + PIVOT_NOISE_ROWS,
    (
        '  { key = "s", label = ["s"] },\n',
        '  { key = "s", label = ["s"] },\n  { key = "t", label = ["t"] },\n',
    ),
)
# The noise of a key of the pivot table with rows, or with none, that is not a row's own.
FROM_TABLE = [("instructions", 1.0), ("time_ns", 2.0)]


@pytest.mark.parametrize(
    ("text", "changed_key", "other_key", "expected"),
    [
        (HEAD + PIVOT_NOISE_ROWS, "x/r", "y/r", [("time_ns", 4.0)]),
        (HEAD + OVER_TABLE, "q/1", "q/2", [("time_ns", 4.0)]),
        (PIVOT_NOISE_THREE_ROWS, "x/s", "y/s", FROM_TABLE),
        (PIVOT_NOISE_THREE_ROWS, "x/s", "x/t", FROM_TABLE),
        (NOISE_HEAD + PIVOT_NOISE_NO_ROWS, "x", "y", FROM_TABLE),
        (NOISE_HEAD + OVER_TWO_ROWS_TABLE, "p/1", "p/2", [("instructions", 1.0)]),
        (S_NO_NOISE, "a", "b", []),
    ],
    ids=[
        "two keys of a pivot row",
        "two keys of a row with over",
        "two keys of a pivot row with no noise",
        "keys of two rows with no noise",
        "two keys of a pivot table with no rows",
        "two keys with the top level's noise alone",
        "two keys with no noise",
    ],
)
def test_each_keys_noise_is_its_own(
    text: str, changed_key: str, other_key: str, expected: list[tuple[str, float]]
) -> None:
    got = key_noise(read_settings(text))
    got[changed_key]["time_ns"] = 99.0
    got[changed_key]["other"] = 1.0
    assert list(got[other_key].items()) == expected


# The settings of two plain tables, one of them with over, whose keys are, in order, `a`, `b`, `c`,
# `d/1`, `e/1`, `f/1`, `d/2`, `e/2`, `f/2`.
M = (
    HEAD
    + """
[[table]]
id = "fast"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"] },
  { key = "c", label = ["c"] },
]

[[table]]
id = "slow"
over = ["1", "2"]
over_head = "N"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "d/{}", label = ["d"] },
  { key = "e/{}", label = ["e"] },
  { key = "f/{}", label = ["f"] },
]
"""
)

# A pivot table of two columns and two rows.
PLACES_PIVOT = (
    HEAD
    + """
[[table]]
id = "p"
labels = ["Op"]
columns = [
  { head = "X", key = "x/{row}", metric = "time_ns" },
  { head = "Y", key = "y/{row}", metric = "time_ns" },
]
rows = [
  { key = "r", label = ["r"] },
  { key = "s", label = ["s"] },
]
"""
)


def met_again_in_a_later_table() -> Settings:
    """Settings made by hand, which no file loads as: rows `a` and `b` in `p`, `b` and `c` in `q`.

    docs/spec.md, "The settings": a file with one key in two rows is refused.
    """
    loaded = read_settings(
        HEAD
        + """
[[table]]
id = "p"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"] },
]

[[table]]
id = "q"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "c", label = ["c"] },
  { key = "d", label = ["d"] },
]
"""
    )
    p, q = loaded.tables
    return replace(loaded, tables=(p, replace(q, rows=(Row("b", ("b",)), Row("c", ("c",))))))


def a_table_of_no_key_of_its_own() -> Settings:
    """Settings made by hand, which no file loads as: `a` and `b` in `p`, `b` in `q`, `e` in `r`.

    `q` stands for no key that `p` has not, so a table that gives no new key is still counted.
    docs/spec.md, "The settings": a file with one key in two rows is refused.
    """
    loaded = read_settings(
        HEAD
        + """
[[table]]
id = "p"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "a", label = ["a"] },
  { key = "b", label = ["b"] },
]

[[table]]
id = "q"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "c", label = ["c"] },
  { key = "d", label = ["d"] },
]

[[table]]
id = "r"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [{ key = "e", label = ["e"] }]
"""
    )
    p, q, r = loaded.tables
    return replace(loaded, tables=(p, replace(q, rows=(Row("b", ("b",)),)), r))


# Each case: its id, the settings, and `key_places` of them, in order.
KEY_PLACES: list[tuple[str, Settings, list[tuple[str, KeyPlace]]]] = [
    # the keys of a table with over, over by over, each in its row; a row's place counted in its
    # own table
    (
        "m",
        read_settings(M),
        [
            ("a", KeyPlace(0, 0)),
            ("b", KeyPlace(0, 1)),
            ("c", KeyPlace(0, 2)),
            ("d/1", KeyPlace(1, 0)),
            ("e/1", KeyPlace(1, 1)),
            ("f/1", KeyPlace(1, 2)),
            ("d/2", KeyPlace(1, 0)),
            ("e/2", KeyPlace(1, 1)),
            ("f/2", KeyPlace(1, 2)),
        ],
    ),
    # each column's key of a pivot row, in the row's place
    (
        "pivot-with-rows",
        read_settings(PLACES_PIVOT),
        [
            ("x/r", KeyPlace(0, 0)),
            ("y/r", KeyPlace(0, 0)),
            ("x/s", KeyPlace(0, 1)),
            ("y/s", KeyPlace(0, 1)),
        ],
    ),
    # a pivot table with no rows: no row's place
    (
        "pivot-no-rows",
        read_settings(
            HEAD
            + """
[[table]]
id = "p"
columns = [
  { head = "X", key = "x", metric = "time_ns" },
  { head = "Y", key = "y", metric = "time_ns" },
]
"""
        ),
        [("x", KeyPlace(0, None)), ("y", KeyPlace(0, None))],
    ),
    # one key of two columns of a line, once
    (
        "one-key-in-two-columns",
        read_settings(
            changed(
                PLACES_PIVOT,
                (
                    '{ head = "Y", key = "y/{row}", metric = "time_ns" }',
                    '{ head = "Instructions", key = "x/{row}", metric = "instructions" }',
                ),
            )
        ),
        [("x/r", KeyPlace(0, 0)), ("x/s", KeyPlace(0, 1))],
    ),
    # a key met again keeps its first place, and `c`'s row is counted in its own table, the row
    # before it included
    (
        "met-again-in-a-later-table",
        met_again_in_a_later_table(),
        [("a", KeyPlace(0, 0)), ("b", KeyPlace(0, 1)), ("c", KeyPlace(1, 1))],
    ),
    # a table that stands for no key of its own still counts: `e`'s place is in the third table
    (
        "a-table-of-no-key-of-its-own",
        a_table_of_no_key_of_its_own(),
        [("a", KeyPlace(0, 0)), ("b", KeyPlace(0, 1)), ("e", KeyPlace(2, 0))],
    ),
    # two rows that compare equal, of two tables, at another place in each: each key in its own
    # table's row, counted in that table
    (
        "rows-alike-in-two-tables",
        read_settings(
            HEAD
            + """
[[table]]
id = "p"
labels = ["Op"]
columns = [{ head = "X", key = "x/{row}", metric = "time_ns" }]
rows = [{ key = "r", label = ["r"] }]

[[table]]
id = "q"
labels = ["Op"]
columns = [{ head = "Time", metric = "time_ns" }]
rows = [
  { key = "t", label = ["t"] },
  { key = "r", label = ["r"] },
]
"""
        ),
        [("x/r", KeyPlace(0, 0)), ("t", KeyPlace(1, 0)), ("r", KeyPlace(1, 1))],
    ),
    ("no-table", replace(read_settings(M), tables=()), []),
]


@pytest.mark.parametrize(
    ("loaded", "expected"),
    [case[1:] for case in KEY_PLACES],
    ids=[case[0] for case in KEY_PLACES],
)
def test_key_places(loaded: Settings, expected: list[tuple[str, KeyPlace]]) -> None:
    # docs/spec.md, "Collecting", step 5: the keys in its order, each once, with its place
    assert list(key_places(loaded).items()) == expected


@pytest.mark.parametrize(
    "loaded", [case[1] for case in KEY_PLACES], ids=[case[0] for case in KEY_PLACES]
)
def test_key_noise_and_sections_follow_key_places(loaded: Settings) -> None:
    places = key_places(loaded)
    assert list(key_noise(loaded)) == list(places)
    assert list(sections(loaded).items()) == [
        (key, loaded.tables[place.table].id) for key, place in places.items()
    ]


def test_key_places_changes_nothing_given() -> None:
    given = read_settings(M)
    key_places(given)
    assert given == read_settings(M)


def test_without_noise_states_none() -> None:
    # docs/spec.md, "Measuring the noise": none at the top level, in a table or in a row
    got = without_noise(read_settings(S))
    assert got.noise == ()
    assert noises(got) == [(), (), (), (), (), ()]
    assert in_order(key_noise(got)) == [("a", []), ("b", []), ("c", []), ("d", [])]


def test_without_noise_keeps_everything_else() -> None:
    assert without_noise(read_settings(S)) == read_settings(S_NO_NOISE)


def test_without_noise_changes_nothing_given() -> None:
    given = read_settings(S)
    without_noise(given)
    assert given == read_settings(S)


@pytest.mark.parametrize(
    "text",
    [S_NO_NOISE, changed(SAMPLE, with_explorer("docs/explorer.html")) + CHART],
    ids=["S with no noise", "the sample with an explorer and a chart"],
)
def test_without_noise_of_settings_with_none(text: str) -> None:
    # the sample has runs, a source of each reader, a hidden table, a pivot table, a block and an
    # artifact, and here an explorer and a chart, each of which is kept
    loaded = read_settings(text)
    assert without_noise(loaded) == loaded


def test_without_noise_reaches_every_kind_of_table() -> None:
    # a pivot table with no rows, and a hidden table whose second row has a noise
    loaded = read_settings(HEAD + PIVOT_NOISE_NO_ROWS + HIDDEN_NOISE)
    pivot, hidden = loaded.tables
    assert without_noise(loaded) == replace(
        loaded,
        tables=(
            replace(pivot, noise=()),
            replace(hidden, noise=(), rows=(Row("h1", ()), Row("h2", ()))),
        ),
    )


def settings_of_source(source: str) -> str:
    """Settings of the one source `source`, the lines of its `[[source]]`, and a hidden table."""
    return f"""page = "docs/benchmarks.md"

[[source]]
{source}

[[table]]
id = "t"
show = false
rows = [{{ key = "a" }}]
"""


# docs/spec.md, "Measuring the noise": each case's source, and whether it holds its latest run
# alone.
LATEST_ALONE: list[tuple[str, bool]] = [
    ('reader = "criterion"\npath = "target/criterion"', False),
    ('reader = "gungraun"\npath = "target/gungraun"', True),
    # a `key` given, beside the plain case's default one: the `{id}` of a gungraun source's `key`
    # is the benchmark's, not a baseline
    (f'reader = "gungraun"\npath = "target/gungraun"\n{GUNGRAUN_KEY}', True),
    # gungraun replaces no `{id}` of its path: its summary is still that of its latest run
    ('reader = "gungraun"\npath = "target/gungraun-{id}"', True),
    ('reader = "records"\npath = "target/memory.tsv"', True),
    ('reader = "records"\npath = "target/memory-{id}.tsv"', False),
    ('reader = "records"\npath = "target/{id}/{id}.tsv"', False),
    # only `{id}` itself, in its case, is replaced: neither another placeholder nor the letters
    # `id` is one
    ('reader = "records"\npath = "target/{name}/video-id.tsv"', True),
    ('reader = "records"\ncommand = "python3 memory.py"', True),
    ('reader = "records"\ncommand = "python3 memory.py target/memory.json"', True),
    # only `{id}` itself, in its case, is replaced
    ('reader = "records"\ncommand = "python3 memory.py --id {ID}"', True),
    # `{id}` in the last argument, alone and within it; in one of the middle; and in the first
    ('reader = "records"\ncommand = "python3 memory.py {id}"', False),
    ('reader = "records"\ncommand = "python3 memory.py target/memory-{id}.json"', False),
    ('reader = "records"\ncommand = "python3 memory.py {id} --json"', False),
    ('reader = "records"\ncommand = "{id}/memory"', False),
    # no `{id}` in the text, but the quotes are removed when it is split, which gives the argument
    # `{id}`
    ('reader = "records"\ncommand = "python3 memory.py \'{\'id}"', False),
]


@pytest.mark.parametrize(
    ("source", "expected"), LATEST_ALONE, ids=[s.replace("\n", " ") for s, _ in LATEST_ALONE]
)
def test_holds_latest_alone(source: str, expected: bool) -> None:
    (loaded,) = read_settings(settings_of_source(source)).sources
    assert holds_latest_alone(loaded) is expected


# The top level's `witness` (docs/spec.md, "The settings", "The rules" and "The errors"), written
# after the top level's noise of `S`.


def with_witness(value: str) -> str:
    """`S` with `witness = {value}` after its top level's noise."""
    return changed(S, (S_TOP, f"{S_TOP}witness = {value}\n"))


# Each case: its id, the text, and its `witness` as it loads.
WITNESS_LOADS: list[tuple[str, str, tuple[tuple[str, str], ...]]] = [
    # Passes at the stub, and is kept for an implementation that requires the key.
    ("none", S, ()),
    # a table with no name is as none
    ("empty", with_witness("{}"), ()),
    ("one", with_witness('{ time_ns = "instructions" }'), (("time_ns", "instructions"),)),
    # the file's order, which is not the names' order
    (
        "three",
        with_witness('{ time_ns = "instructions", "ll misses" = "instructions", a = "time_ns" }'),
        (("time_ns", "instructions"), ("ll misses", "instructions"), ("a", "time_ns")),
    ),
    # a name is any text, the empty text too
    ("an empty name", with_witness('{ "" = "x" }'), (("", "x"),)),
    # a text of spaces alone is not empty
    ("a witness of a space", with_witness('{ time_ns = " " }'), (("time_ns", " "),)),
    # each the other's witness, a near miss of a metric's own name
    ("each other's", with_witness('{ a = "b", b = "a" }'), (("a", "b"), ("b", "a"))),
    # the names compared with their case
    ("another case", with_witness('{ time_ns = "Time_ns" }'), (("time_ns", "Time_ns"),)),
    # a name is any text, with the characters that a key or a cell's text refuses: a `|`, a `*`
    # and a tab, which TOML writes `\t`
    ("a bar and a star", with_witness('{ "a|b" = "c*d" }'), (("a|b", "c*d"),)),
    ("a tab", with_witness('{ "a\\tb" = "c" }'), (("a\tb", "c"),)),
    # a table of its own after the last part of the file
    (
        "a table at the end",
        S + '\n[witness]\ntime_ns = "instructions"\n',
        (("time_ns", "instructions"),),
    ),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [case[1:] for case in WITNESS_LOADS],
    ids=[case[0] for case in WITNESS_LOADS],
)
def test_witness_loads(text: str, expected: tuple[tuple[str, str], ...]) -> None:
    assert read_settings(text).witness == expected


WITNESS_TABLE = "witness must be a table of a metric for each metric"
WITNESS_TEXT = 'witness["time_ns"] must be a text that is not empty'

# Each case: its id, the value of `witness`, and the problem after "perfhistory.toml: ".
WITNESS_ERRORS: list[tuple[str, str, str]] = [
    ("a text", '"instructions"', WITNESS_TABLE),
    ("a list", '["instructions"]', WITNESS_TABLE),
    ("a number", "{ time_ns = 3 }", WITNESS_TEXT),
    ("a boolean", "{ time_ns = true }", WITNESS_TEXT),
    ("a float", "{ time_ns = 1.5 }", WITNESS_TEXT),
    ("a table", '{ time_ns = { a = "b" } }', WITNESS_TEXT),
    ("a date", "{ time_ns = 1979-05-27 }", WITNESS_TEXT),
    # a local time, which is no date in Python
    ("a time", "{ time_ns = 07:32:00 }", WITNESS_TEXT),
    ("a list of a text", '{ time_ns = ["instructions"] }', WITNESS_TEXT),
    ("the empty text", '{ time_ns = "" }', WITNESS_TEXT),
    ("its own name", '{ time_ns = "time_ns" }', 'witness["time_ns"] must be another metric'),
    # empty, and the metric's own name: the first of the two checks
    ("empty and its own name", '{ "" = "" }', 'witness[""] must be a text that is not empty'),
    # the first name at fault in the file's order, which is not the names' order: in theirs, `b`
    # is the first at fault
    (
        "the first of two names at fault",
        '{ c = 3, b = "b", a = "c" }',
        'witness["c"] must be a text that is not empty',
    ),
    # both checks of a name before the next name's: checked in two passes, the texts first, `b`
    # would be reported
    (
        "a name's own before the next's text",
        '{ c = "c", b = 3 }',
        'witness["c"] must be another metric',
    ),
    # the name as it is written, with neither its `"` escaped nor its letter that is not ASCII
    ("a name with a quote", "{ 'a\"b' = 3 }", 'witness["a"b"] must be a text that is not empty'),
    ("a name not in ASCII", '{ "é" = "é" }', 'witness["é"] must be another metric'),
]


@pytest.mark.parametrize(
    ("value", "problem"),
    [case[1:] for case in WITNESS_ERRORS],
    ids=[case[0] for case in WITNESS_ERRORS],
)
def test_witness_errors(value: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(with_witness(value))
    assert str(error.value) == f"perfhistory.toml: {problem}"


def toml_string(text: str) -> str:
    """`text` as a TOML basic string, each `"`, `\\` and control character written `\\uXXXX`."""
    escaped = "".join(
        f"\\u{ord(c):04X}" if c in '"\\' or ord(c) < 0x20 or ord(c) == 0x7F else c for c in text
    )
    return f'"{escaped}"'


# A value of each kind TOML has but a text, as written in TOML.
TOML_NOT_TEXTS = [
    "3",
    "-7",
    "1.5",
    "true",
    "false",
    "1979-05-27T07:32:00Z",
    "1979-05-27T07:32:00",
    "1979-05-27",
    "07:32:00",
    '["instructions"]',
    "[]",
    '{ a = "b" }',
    "{}",
]

# The names of a witness: texts of any characters, short so that they meet each other.
WITNESS_NAMES = st.text(st.characters(codec="utf-8"), max_size=3)


@st.composite
def witness_pairs(draw: st.DrawFn) -> list[tuple[str, str | None, str]]:
    """Up to five pairs of a distinct name and its value, each with its value's TOML.

    The value is the text itself, or None for a value of a kind that is not a text. A table is
    drawn either to load, each of its values a text that is not empty and not its name, or with
    each value of any of the kinds, so that a table that loads is drawn often.
    """
    names = draw(st.lists(WITNESS_NAMES, max_size=5, unique=True))
    loads = draw(st.booleans())
    pairs: list[tuple[str, str | None, str]] = []
    for name in names:
        if loads:
            value = draw(a_witness_of(name, names))
            pairs.append((name, value, toml_string(value)))
            continue
        kind = draw(st.sampled_from(["empty", "own", "text", "other"]))
        if kind == "other":
            pairs.append((name, None, draw(st.sampled_from(TOML_NOT_TEXTS))))
            continue
        if kind == "empty":
            value = ""
        elif kind == "own":
            value = name
        else:
            # any text: another name of the table, so that names meet, or one of its own
            value = draw(st.sampled_from(names) | WITNESS_NAMES)
        pairs.append((name, value, toml_string(value)))
    return pairs


def a_witness_of(name: str, names: list[str]) -> st.SearchStrategy[str]:
    """A text that is not empty and not `name`: another of `names`, so that names meet, or one of
    its own."""
    texts = WITNESS_NAMES.filter(lambda text: text not in ("", name))
    others = [other for other in names if other not in ("", name)]
    return st.sampled_from(others) | texts if others else texts


@settings(max_examples=500, deadline=None)
@given(pairs=witness_pairs())
def test_witness_loads_as_a_model_reads_it(pairs: list[tuple[str, str | None, str]]) -> None:
    # docs/spec.md, "The rules" and "The errors": a witness is a text that is not empty, and not
    # the metric's own name; each name is checked in the file's order, its being a text that is not
    # empty and then its being another metric, and the first at fault is reported, the name as it
    # is written
    table = ", ".join(f"{toml_string(name)} = {written}" for name, _, written in pairs)
    text = with_witness(f"{{ {table} }}" if pairs else "{}")
    problem = None
    for name, value, _ in pairs:
        if not value:
            problem = f'witness["{name}"] must be a text that is not empty'
        elif value == name:
            problem = f'witness["{name}"] must be another metric'
        if problem is not None:
            break
    if problem is None:
        assert read_settings(text).witness == tuple((name, value) for name, value, _ in pairs)
    else:
        with pytest.raises(PerfhistoryError) as error:
            read_settings(text)
        assert str(error.value) == f"perfhistory.toml: {problem}"


# Each case: its id, the text with two faults, and the problem of the one reported (docs/spec.md,
# "The errors": `witness` after the top level's `noise` and before the runs).
WITNESS_ORDER: list[tuple[str, str, str]] = [
    # the noise, though written after the witness. Passes at the stub, which checks the noise
    # as before: kept so that the witness is not checked before it
    ("the noise before the witness", changed(S, (S_TOP, "witness = 3\nnoise = 3\n")), NOISE_TABLE),
    ("the witness before a run", with_witness("3") + "\n[[run]]\n", WITNESS_TABLE),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in WITNESS_ORDER],
    ids=[case[0] for case in WITNESS_ORDER],
)
def test_witness_order(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (
            changed(S, (S_FAST_ID, S_FAST_ID + 'witness = { time_ns = "instructions" }\n')),
            "unknown key table[0].witness",
        ),
        (
            changed(S, (S_ROW_A, '{ key = "a", label = ["a"], witness = { time_ns = "b" } }')),
            "unknown key table[0].rows[0].witness",
        ),
    ],
    ids=["a table's", "a row's"],
)
def test_witness_is_of_the_top_level_alone(text: str, problem: str) -> None:
    # docs/spec.md, "The settings": `witness` is a key of the top level, and of no table or row.
    # Passes at the stub: kept so that `witness` is not known wherever `noise` is
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


def test_without_noise_keeps_the_witness() -> None:
    # docs/spec.md, "Measuring the noise": the noise alone is left out
    line = 'witness = { time_ns = "instructions" }\n'
    got = without_noise(read_settings(with_witness('{ time_ns = "instructions" }')))
    assert got.witness == (("time_ns", "instructions"),)
    page = 'page = "docs/benchmarks.md"\n'
    assert got == read_settings(changed(S_NO_NOISE, (page, page + line)))


# The top level's `unaffected` and `affected` (docs/spec.md, "The settings", "The rules" and "The
# errors"), written after the top level's noise of `S`.


def with_lines(*lines: str) -> str:
    """`S` with each of `lines`, each a line of TOML, after its top level's noise."""
    return changed(S, (S_TOP, S_TOP + "".join(f"{line}\n" for line in lines)))


# Path patterns that load, each with its TOML: every wildcard of the page, and the texts that a
# path's rule of "below the root" would refuse but a pattern's does not, `..` and `\` among them,
# and a `..` after the first part, which `posixpath.normpath` would take out.
PATTERNS_THAT_LOAD: list[tuple[str, str]] = [
    ("**", '"**"'),
    ("**/*.md", '"**/*.md"'),
    ("docs/**", '"docs/**"'),
    ("a/**/b", '"a/**/b"'),
    ("a/**/**", '"a/**/**"'),
    ("*", '"*"'),
    ("a*b?", '"a*b?"'),
    ("[a]", '"[a]"'),
    ("../x/**", '"../x/**"'),
    ("..", '".."'),
    ("a/../b", '"a/../b"'),
    ("a/..", '"a/.."'),
    (".github/**", '".github/**"'),
    ("a b", '"a b"'),
    ("a\\b", '"a\\\\b"'),
    ("...", '"..."'),
    ("ü", '"ü"'),
]

# Each case: its id, the text, and its `unaffected` and `affected` as they load.
LISTS_LOAD: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = [
    # Passes at the stub, and is kept for an implementation that requires the keys.
    ("neither", S, (), ()),
    ("unaffected empty alone", with_lines("unaffected = []"), (), ()),
    # an empty `unaffected` allows `affected`
    (
        "affected beside an empty unaffected",
        with_lines("unaffected = []", 'affected = ["a"]'),
        (),
        ("a",),
    ),
    # an empty `affected` loads too
    ("affected empty", with_lines('unaffected = ["a"]', "affected = []"), ("a",), ()),
    # the file's order, which is not alphabetical, and a pattern written twice kept twice
    (
        "both, in the file's order",
        with_lines('unaffected = ["src/**", "docs/**", "src/**"]', 'affected = ["z", "b/**", "a"]'),
        ("src/**", "docs/**", "src/**"),
        ("z", "b/**", "a"),
    ),
    (
        "every pattern, as unaffected",
        with_lines(f"unaffected = [{', '.join(written for _, written in PATTERNS_THAT_LOAD)}]"),
        tuple(pattern for pattern, _ in PATTERNS_THAT_LOAD),
        (),
    ),
    (
        "every pattern, as affected",
        with_lines(
            "unaffected = []",
            f"affected = [{', '.join(written for _, written in PATTERNS_THAT_LOAD)}]",
        ),
        (),
        tuple(pattern for pattern, _ in PATTERNS_THAT_LOAD),
    ),
]


@pytest.mark.parametrize(
    ("text", "unaffected", "affected"),
    [case[1:] for case in LISTS_LOAD],
    ids=[case[0] for case in LISTS_LOAD],
)
def test_the_lists_load(text: str, unaffected: tuple[str, ...], affected: tuple[str, ...]) -> None:
    loaded = read_settings(text)
    assert (loaded.unaffected, loaded.affected) == (unaffected, affected)


UNAFFECTED_LIST = "unaffected must be a list of path patterns"
AFFECTED_LIST = "affected must be a list of path patterns"

# Values that are no list of path patterns, each as written in TOML, with its id.
NOT_PATTERNS: list[tuple[str, str]] = [
    ("a text", '"docs"'),
    ("a table", "{}"),
    ("a number", "[1]"),
    ("a text and a number", '["a", 1]'),
    ("the empty text", '[""]'),
    ("a leading slash", '["/a"]'),
    ("a trailing slash", '["a/"]'),
    ("an empty part", '["a//b"]'),
    ("a dot", '["."]'),
    ("a dot first", '["./a"]'),
    ("a dot inside", '["a/./b"]'),
    ("a dot last", '["a/."]'),
    ("two stars after a letter", '["a**"]'),
    ("two stars before a letter", '["**a"]'),
    ("two stars inside a part", '["a/b**/c"]'),
    ("three stars", '["***"]'),
    # the second alone at fault, so that the first pattern alone is not checked
    ("the second at fault", '["a", "b/"]'),
]

# Each case: its id, the text, and the problem after "perfhistory.toml: ". `affected` is given
# beside an empty `unaffected`, so that it is allowed.
LISTS_ERRORS: list[tuple[str, str, str]] = [
    *(
        (f"unaffected, {name}", with_lines(f"unaffected = {value}"), UNAFFECTED_LIST)
        for name, value in NOT_PATTERNS
    ),
    *(
        (f"affected, {name}", with_lines("unaffected = []", f"affected = {value}"), AFFECTED_LIST)
        for name, value in NOT_PATTERNS
    ),
    ("affected alone", with_lines('affected = ["a"]'), "affected is not allowed here"),
    # an empty `affected` is not allowed alone either
    ("affected empty alone", with_lines("affected = []"), "affected is not allowed here"),
    # its being a list of path patterns before its being allowed
    ("affected alone and no list", with_lines('affected = [""]'), AFFECTED_LIST),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in LISTS_ERRORS],
    ids=[case[0] for case in LISTS_ERRORS],
)
def test_the_lists_errors(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


# Each case: its id, the text with two faults, written in the file in the order opposite to that
# of their checks, and the problem of the one reported (docs/spec.md, "The errors": `unaffected`
# after `witness`, `affected` after `unaffected`, and both before the runs, its being allowed
# among them).
LISTS_ORDER: list[tuple[str, str, str]] = [
    # Passes at the stub, which checks the witness as before: kept so that `unaffected` is not
    # checked before it
    ("the witness before unaffected", with_lines("unaffected = 3", "witness = 3"), WITNESS_TABLE),
    ("unaffected before affected", with_lines("affected = 3", "unaffected = 3"), UNAFFECTED_LIST),
    # the run written as an inline list of tables, so that it comes before `affected` in the file
    (
        "affected before a run",
        with_lines("unaffected = []", "run = [{}]", "affected = 3"),
        AFFECTED_LIST,
    ),
    (
        "affected not allowed before a run",
        with_lines("run = [{}]", 'affected = ["a"]'),
        "affected is not allowed here",
    ),
]


@pytest.mark.parametrize(
    ("text", "problem"),
    [case[1:] for case in LISTS_ORDER],
    ids=[case[0] for case in LISTS_ORDER],
)
def test_the_lists_order(text: str, problem: str) -> None:
    with pytest.raises(PerfhistoryError) as error:
        read_settings(text)
    assert str(error.value) == f"perfhistory.toml: {problem}"


def test_without_noise_keeps_the_lists() -> None:
    # docs/spec.md, "Measuring the noise": the noise alone is left out
    lines = ('unaffected = ["docs/**", "lib/**"]', 'affected = ["lib/core/**"]')
    got = without_noise(read_settings(with_lines(*lines)))
    assert (got.unaffected, got.affected) == (("docs/**", "lib/**"), ("lib/core/**",))
    page = 'page = "docs/benchmarks.md"\n'
    assert got == read_settings(
        changed(S_NO_NOISE, (page, page + "".join(f"{x}\n" for x in lines)))
    )
