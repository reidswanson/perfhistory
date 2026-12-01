"""Fixtures shared by the tests."""

import os
import shutil
from pathlib import Path

import pytest

SAMPLE_ROOT = Path(__file__).parent / "sample"


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    """A copy of `tests/sample/` in a temporary directory, which a test may change."""
    root = tmp_path / "sample"
    shutil.copytree(SAMPLE_ROOT, root)
    return root


@pytest.fixture(autouse=True)
def no_perfhistory_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Takes every `PERFHISTORY_` name out of the environment, so no test reads the machine's."""
    for name in list(os.environ):
        if name.startswith("PERFHISTORY_"):
            monkeypatch.delenv(name)
