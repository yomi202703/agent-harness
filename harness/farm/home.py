from __future__ import annotations

from pathlib import Path

FARM_IGNORED = ("/_dev/farm/controller/", "/_dev/farm/rounds/", "/_dev/farm/records/")
REPOSITORIES = Path("_dev/farm/repositories")
HOME_CHECKOUT = "harness/agent-harness"


def home_checkout() -> Path:
    return (Path.home() / HOME_CHECKOUT).expanduser().resolve()


def listed(checkout: Path) -> list[Path]:
    try:
        text = (Path(checkout) / REPOSITORIES).read_text()
    except FileNotFoundError:
        return []
    lines = text.split("\n")[:-1]
    return [Path(line.strip()).expanduser().resolve() for line in lines if line.strip()]


def registered(root: Path, checkout: Path) -> bool:
    target = Path(root).resolve()
    return target in listed(checkout)
