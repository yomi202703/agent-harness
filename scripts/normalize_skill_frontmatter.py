#!/usr/bin/env python3
"""Convert ambiguous one-line skill descriptions to YAML block scalars."""

from __future__ import annotations

import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def normalize(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return False
    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if end is None:
        return False
    for index in range(1, end):
        line = lines[index]
        if not line.startswith("description:"):
            continue
        value = line.split(":", 1)[1].strip()
        if value.startswith(("|", ">", "'", '"')) or ":" not in value:
            return False
        newline = "\r\n" if line.endswith("\r\n") else "\n"
        lines[index:index + 1] = [f"description: >-{newline}", f"  {value}{newline}"]
        path.write_text("".join(lines), encoding="utf-8")
        return True
    return False


def main() -> int:
    registry = tomllib.loads((ROOT / "registry.toml").read_text(encoding="utf-8"))
    for name, config in registry["skills"].items():
        path = ROOT / config["source"] / "SKILL.md"
        if normalize(path):
            print(f"NORMALIZED {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
