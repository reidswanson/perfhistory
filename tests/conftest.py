"""Fixtures shared by the tests."""

import os
import shutil
from pathlib import Path

import pytest
from support import CRITERION_FIRST, SAMPLE_ROOT, edit_json


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    """A copy of `tests/sample/` in a temporary directory, which a test may change."""
    root = tmp_path / "sample"
    shutil.copytree(SAMPLE_ROOT, root)
    return root


@pytest.fixture
def second(sample: Path) -> Path:
    """The sample with the baseline `second`: criterion's `first`, `query/t4/small` faster.

    Its mean is 4800.0, with 4720.0 and 4880.0, so 300 for each of its 16 elements, with 295
    and 305; gungraun's summaries and `target/memory.tsv` are the sample's, as they were.
    """
    for path in CRITERION_FIRST:
        shutil.copytree(sample / path, sample / path.replace("/first", "/second"))
    estimates = sample / "target/criterion/query/t4/small/second/estimates.json"
    mean = {
        "point_estimate": 4800.0,
        "confidence_interval": {"lower_bound": 4720.0, "upper_bound": 4880.0},
    }
    edit_json(estimates, lambda data: data.update(mean=mean))
    return sample


@pytest.fixture(autouse=True)
def no_perfhistory_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Takes every `PERFHISTORY_` name out of the environment, so no test reads the machine's."""
    for name in list(os.environ):
        if name.startswith("PERFHISTORY_"):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def no_git_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Gives git an environment of the test's own, so that no test reads the machine's settings.

    Every `GIT_` name is taken out, since a shell or a hook that runs the tests may have a
    `GIT_DIR` or a `GIT_INDEX_FILE` that names this repository. Then no file of settings is read
    but a repository's own, no repository above the test's temporary directory is found, and the
    author and the committer are set.
    """
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Tester")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "tester@example.com")
