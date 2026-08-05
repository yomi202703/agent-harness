#!/usr/bin/env python3
"""Do the receipts cover the contract, and do they belong to this tree?

Three things are checked per acceptance entry, and the third is the one that
matters: a receipt that does not name the tree it certifies can be reused at a
later, broken commit. An empty tree id (which `run.sh` writes when it runs
outside a git repository) never satisfies anything, including another empty
one ── otherwise two unknowns would agree.
"""
from __future__ import annotations

import json
from pathlib import Path


def _load(path: Path) -> dict | str:
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        return f"cannot be read: {exc}"
    except json.JSONDecodeError as exc:
        return f"is not json: {exc}"


def check_receipts(receipt_dir: Path, expected: list[tuple[str, list[str]]],
                   tree: str) -> list[str]:
    issues: list[str] = []
    for name, argv in expected:
        path = receipt_dir / f"{name}.json"
        if not path.is_file():
            issues.append(f"{name}: no receipt at {path}")
            continue
        data = _load(path)
        if isinstance(data, str):
            issues.append(f"{name}: receipt {data}")
            continue
        if data.get("argv") != argv:
            issues.append(
                f"{name}: receipt argv {data.get('argv')!r} is not the contract's "
                f"{argv!r}")
            continue
        code = data.get("exit")
        if code != 0:
            issues.append(f"{name}: receipt records exit {code}")
            continue
        got = data.get("tree")
        if not tree or not got or got != tree:
            issues.append(
                f"{name}: receipt tree {got!r} does not certify {tree!r}")
    return issues
