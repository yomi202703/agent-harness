"""The agent-harness home checkout and the repositories the farm drives.

Moved from the removed controller.py: `scripts/setup_repo.py` lists a repository
here and the Supervisor reads the list (docs/specs/farm-rebuild.md item 2).
"""
from __future__ import annotations

from pathlib import Path

# The farm writes these in a configured repository's main checkout on every
# lane; scripts/records.py relies on git ignoring them.
FARM_IGNORED = ("/_dev/farm/controller/", "/_dev/farm/rounds/", "/_dev/farm/records/")
# One absolute main-checkout path per line, in the checkout and ignored by git;
# `scripts/setup_repo.py` appends a repository's line as its last step.
REPOSITORIES = Path("_dev/farm/repositories")


def home_checkout() -> Path:
    return (Path.home() / "harness/agent-harness").expanduser().resolve()


def listed(checkout: Path) -> list[Path]:
    """The repositories `checkout` lists: only lines that end with a newline,
    so a read made while `setup_repo.py` writes adds nothing that is not listed."""
    try:
        text = (Path(checkout) / REPOSITORIES).read_text()
    except FileNotFoundError:
        return []
    lines = text.split("\n")[:-1]  # the last piece has no newline after it
    return [Path(line.strip()).expanduser().resolve() for line in lines if line.strip()]


def registered(root: Path, checkout: Path) -> bool:
    """Whether the list of `checkout` names `root`."""
    target = Path(root).resolve()
    return target in listed(checkout)
