# Changelog

Status: **record**.

Finished tasks, newest first, under the version that has them.

- **0.1.1**, 2026-12-02: one rule keeps the paths written apart, in the place of a list of pairs ([the specification](../spec.md#the-rules)): no place is another, or another's `.tmp` file, or inside either.
  It refuses what the list refused; a path that is `perfhistory.toml` or a `.tmp` file, and an artifact's `to` that is `trends`, are now reported as `the same path as` it, and which of two faults is reported first may differ.
- **0.1.0**, 2026-12-02: the first version ([the specification](../spec.md)): a project's `perfhistory.toml` names its sources, tables, blocks and artifacts; readers for criterion, gungraun and records, and two programs that make records of hyperfine's and pytest-benchmark's results; a history of entries, each with its machine; the page's tables, plain and pivot, and blocks, and the latest entry and the list of entries, filled from the history; a trend image for each row; a run compared with the latest entry before it is recorded; and the commands `init`, `run`, `report`, `record`, `page`, `compare` and `rename`; with the skill `add-benchmarks`.
