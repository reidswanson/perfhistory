"""A new project's files, from the package's templates (`docs/spec.md`, "`init`")."""

from importlib.resources import files
from pathlib import Path

from perfhistory.errors import PerfhistoryError
from perfhistory.settings import load_settings, read_settings

# The page when neither `--page` nor a `perfhistory.toml` names one (docs/spec.md, "`init`").
DEFAULT_PAGE = "docs/dev/benchmarks/README.md"

SETTINGS = "perfhistory.toml"


def init(root: Path, page: str | None = None) -> list[str]:
    """The lines to print, once `perfhistory.toml` and the page are written into `root`.

    Each file is written only when it is not there, and gives the line `wrote {path}` or
    `kept {path}`; the lines of `templates/next.txt` follow, each `{page}` replaced by the page's
    path. `page` is `--page`, if given; without it, the page is that of the `perfhistory.toml`
    already there, whose error is raised before anything is written, or else
    `docs/dev/benchmarks/README.md`.
    Raises `PerfhistoryError` for a path of the two that is there and is not a file, before
    anything is written.
    """
    # docs/spec.md, "`init`": perfhistory.toml first, and before it is loaded
    _check_file(root, SETTINGS)
    if page is None:
        page = load_settings(root).page if (root / SETTINGS).exists() else DEFAULT_PAGE
    _check_file(root, page)
    # docs/spec.md, "`init`": the root is made with its parents, as the page's directory is
    root.mkdir(parents=True, exist_ok=True)
    lines = [
        _write_new(root, SETTINGS, _settings_text(page)),
        _write_new(root, page, _template("page.md")),
    ]
    return lines + _template("next.txt").replace("{page}", page).splitlines()


def page_problem(page: str) -> str | None:
    """Why `perfhistory.toml`, as `init` would write it for `page`, does not load, or None.

    The problem is that of `docs/spec.md`, "The errors", without its `perfhistory.toml: `.
    `page` holds no `"` and no control character, so the TOML text is well formed.
    """
    try:
        read_settings(_settings_text(page))
    except PerfhistoryError as error:
        return str(error).removeprefix(f"{SETTINGS}: ")
    return None


def _settings_text(page: str) -> str:
    """The text of `perfhistory.toml` for the page `page`: the template, its `{page}` replaced."""
    return _template("perfhistory.toml").replace("{page}", page)


def _check_file(root: Path, path: str) -> None:
    """Raises `PerfhistoryError` when `path` below the root is there and is not a file."""
    file = root / path
    if file.exists() and not file.is_file():
        raise PerfhistoryError(f"{path} is not a file")


def _template(name: str) -> str:
    """The text of a template of the package, found where the package is installed."""
    return (files("perfhistory") / "templates" / name).read_text(encoding="utf-8")


def _write_new(root: Path, path: str, text: str) -> str:
    """Writes `text` to `path` below the root, with its directory, unless the file is there.

    The line to print: `wrote {path}`, or `kept {path}` for a file that was there.
    """
    file = root / path
    if file.exists():
        return f"kept {path}"
    file.parent.mkdir(parents=True, exist_ok=True)
    # as bytes, so that the line ends are the template's `\n` on every platform
    file.write_bytes(text.encode("utf-8"))
    return f"wrote {path}"
