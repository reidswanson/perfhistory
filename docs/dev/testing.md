# Testing

Status: **built**.

## Where tests live

`tests/test_<module>.py` tests `src/perfhistory/<module>.py`; `PYTHONWARNDEFAULTENCODING=1 uv run pytest -n auto` runs them all, in parallel, a process for each core (`pytest-xdist`), so a test depends on no other test and writes only under its own temporary directory; without `-n auto` they run in one process, as mutmut runs them.
The variable makes Python raise `EncodingWarning` at an `open` that names no encoding, and `filterwarnings = ["error"]` makes that warning fail the test: every file the command writes is UTF-8, named so at each `open`, and a locale whose encoding is UTF-8 would otherwise hide one that is not named.
`scripts/check` sets it on both of its runs of the tests.

| Module | What it holds |
|---|---|
| `errors` | `PerfhistoryError` |
| `formats` | numbers, durations and sizes as text; a key's slug; a value as the history writes it; numbers scaled for a comparison in floats |
| `records` | the records format, read and written |
| `settings` | `perfhistory.toml`, read and checked; a table's labels, its panels' titles and its lines; each key's place and its noise; the settings with none stated; and a source that holds its latest run alone |
| `readers` | criterion's, gungraun's and records' results, read |
| `collect` | a project's sources, made the results to record; and the two sides of the test of an interval against a noise |
| `history` | the history file, written and read; the artifacts; a file written beside itself, and a run's results as the history would give them |
| `compare` | the table of what changed between two entries |
| `noise` | the noise measured from runs, and its text |
| `needed` | whether the files changed may move the benchmarks: the path patterns, the answer and its text, and the files that git says changed |
| `tables` | a table's text from results |
| `page` | the page's regions, filled; a block's command |
| `trend` | a trend image, and which are written where |
| `charts` | a chart's view, model and hash; its image, which are stale, and the charts checked, written and warned of |
| `draw` | a chart's model, drawn as an SVG image with matplotlib |
| `explorer` | the explorer's data and its page, written with plotly |
| `cli` | the command: its arguments, what it prints and its exit status |
| `init` | the files a new project is given |
| `commands` | a command of the settings, or git, run, and its failure worded |
| `awake` | the system asked not to sleep while a run's commands run, and a paused command found by two clocks |

The programs of `examples/` are tested by `tests/test_examples.py`, each run as a command on a file of `tests/examples/`.
`tests/support.py` holds what the test files share.

## Which test to write

[Workflow](workflow.md#which-test-to-write) has the rule, and tests are written before the code they test.
Tests come from [the specification](../spec.md), not from the code.

- **The sample project,** `tests/sample/`, is a small project's files as a harness would leave them: a settings file, criterion's and gungraun's results, a records file and a page.
  A test copies it to a temporary directory and compares what the command writes, byte for byte, with the files of `tests/expected/`.
- **Table tests** for a rule with many cases, as one `pytest.mark.parametrize` over the cases.
- **Property tests** with [hypothesis](https://hypothesis.readthedocs.io/), for what holds on every input: that what the history writes of a number is read back as a number, and that `read_settings` refuses a set of paths exactly when a model of the places written does.

## Mutation testing

[mutmut](https://mutmut.readthedocs.io/) changes the code in small ways, one at a time, and runs the tests on each change; a change no test notices is a gap in the tests, or code that isn't needed.
It closes each piece of work.

```sh
uv run mutmut run
uv run mutmut results
```

The results are written to `mutants/`, which git ignores.

A test's id is ASCII with no backslash.
mutmut runs a mutant's tests by their ids, and pytest escapes any other letter in an id with a backslash, and then cannot select the test by it; mutmut marks such a mutant suspicious and runs none of its tests.

mutmut mutates no decorated function but a `staticmethod` or a `classmethod`, since a decorator runs when its function is defined.
A function the gate must reach has no decorator: a context manager is made by calling `contextlib.contextmanager` on a plain generator function, as `awake.keep_awake` and `cli._kept_awake` are, and not with the decorator, which would take its body out of the gate with nothing to show it.

A survivor is a gap to close, or is listed in its piece's file with why no test can catch it.
Two classes need no line for each: a change to a text that `argparse` shows as help, which no test compares ([the specification](../spec.md), "The command"); and a change to what `draw.py` gives matplotlib for an image's look, which no test compares either ([the specification](../spec.md#drawing), "Drawing").
