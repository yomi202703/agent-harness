#!/usr/bin/env python3
"""Called by the reference-transaction hook. Exits 0 to allow, 1 to refuse.

Kept out of the shell hook so the decision is testable and so a syntax error
in a judgement lands in one place. In scope this fails closed: a lane head we
recognise with no valid attestation is refused. Out of scope it allows, since
a merge whose second parent is not a registered lane is not a lane integration.
"""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path


def _load(path: Path, name: str):
    # Python 3.14 dataclasses need the module registered before exec_module.
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("hookcheck: usage: hookcheck.py <repo-root> <commit>",
              file=sys.stderr)
        return 1
    root, commit = Path(argv[1]), argv[2]
    farm = root / "harness" / "farm"
    registry_path = farm / "lanes.jsonl"
    if not registry_path.is_file():
        return 0
    registry = _load(farm / "registry.py", "farm_registry")
    attest = _load(farm / "attest.py", "farm_attest")
    try:
        entries = registry.read(registry_path)
    except registry.RegistryError as exc:
        print(f"hookcheck: registry unreadable: {exc}", file=sys.stderr)
        return 1
    if not entries:
        return 0
    reason = attest.consume(root / "_dev" / "farm" / "attest", commit,
                            now=time.time())
    if reason is None:
        return 0
    print(f"hookcheck: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
