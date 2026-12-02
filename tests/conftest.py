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
