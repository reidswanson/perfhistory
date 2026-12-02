# Roadmap

Status: **record**.

Planned work is agreed, in rough order.
Proposed work is not yet agreed.
A finished task moves to [changelog.md](changelog.md) in the same commit as the work.

## Planned

- **Charts in the page,** each an image drawn from the history with matplotlib, as the settings name it: a metric of a few keys over the entries, a metric against a table's `over` texts, and a few keys side by side.
  `zimo-scorer` and `subexpectations` each draw theirs with a script of their own.
- **An explorer page,** one HTML file drawn with plotly and not committed: every key and metric of the history, each series shown or hidden, as it is or against the first entry.
- **Both behind an extra,** `perfhistory[charts]`, so that a project with tables and trends alone installs nothing more.
  `page --check` compares a chart by a hash of what it was drawn from, kept in the image, since matplotlib's output differs between its versions.
- **One rule for the paths written,** in the place of the list of pairs in [the specification](../spec.md#the-rules): of the places a command writes or must leave as they are (`page`, `history`, each artifact's `to`, the `.tmp` file of each, `trends`, a trend image's path and `perfhistory.toml`), none is another or below another, but for a page or a history inside `trends` that is not a trend image's path.
  The list grew a pair at a time, and each review of it found a pair it had missed; the one rule changes some of the errors' messages.
  The list now refuses exactly what that rule does; a property test that compares `read_settings` with a model of the places written, whether or not the settings load, shows the two agree, and is written first.

## Proposed

- **A column computed from two results,** such as a speed-up over a reference.
- **Readers of its own for other harnesses,** where the programs of `examples/` are not enough.
- **Comparing only entries of one machine,** in `compare` and in the trends.
- **Removing trend images that no row uses.**
- **Renaming every key of a prefix at once,** where `rename` takes one key.
- **Printing where standard output is not UTF-8:** a character the encoding lacks, as a table's en dash, `µ` or `×`, or one of a key or a path, ends the command that prints it in Python's `UnicodeEncodeError` there.
- **`init` where a directory of the page's path is a file:** it writes `perfhistory.toml` and then ends in Python's traceback, where it should find the fault before it writes.
- **Two `trend` columns of one key whose metrics differ only in case,** as `Time_ns` and `time_ns`: they share an image on a file system that folds case.
