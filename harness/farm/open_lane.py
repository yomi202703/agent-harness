#!/usr/bin/env python3
"""Open a lane: make the worktree and anchor its contract in the registry.

Anchoring is the whole reason this is a command rather than a note in a doc.
The hash has to be taken and recorded at the moment the lane starts, by
something other than the lane, or there is nothing to compare the contract
against later.

Stage 4 adds the collision check here, before the worktree is created. Until
then this refuses only what it can see on its own: a lane name already in the
registry, and a contract that does not parse.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"farm_{name}", HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise SystemExit(f"open-lane: cannot load {name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("--worktree", required=True)
    parser.add_argument("--contract", help="default: contracts/<lane>.toml")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--now", help="ISO8601, for tests")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    contract_rel = args.contract or f"contracts/{args.lane}.toml"
    contract_path = repo / contract_rel

    contract_mod = _load("contract")
    registry_mod = _load("registry")
    try:
        contract = contract_mod.load(contract_path)
        digest = contract_mod.sha256_of(contract_path)
    except contract_mod.ContractError as exc:
        print(f"open-lane: {exc}", file=sys.stderr)
        return 1
    if contract.lane != args.lane:
        print(f"open-lane: {contract_rel} names lane {contract.lane!r}, "
              f"not {args.lane!r}", file=sys.stderr)
        return 1

    base = subprocess.run(("git", "-C", str(repo), "rev-parse", "HEAD"),
                          capture_output=True, text=True)
    if base.returncode != 0:
        print(f"open-lane: {base.stderr.strip()}", file=sys.stderr)
        return 1
    base_commit = base.stdout.strip()

    registry_path = repo / "harness" / "farm" / "lanes.jsonl"
    entry = registry_mod.LaneEntry(
        lane=args.lane, worktree=str(Path(args.worktree).resolve()),
        contract=contract_rel, contract_sha256=digest, base_commit=base_commit,
        opened_at=args.now or datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"))
    try:
        registry_mod.append(registry_path, entry)
    except registry_mod.RegistryError as exc:
        print(f"open-lane: {exc}", file=sys.stderr)
        return 1

    made = subprocess.run(
        ("git", "-C", str(repo), "worktree", "add", "-q", "-b",
         f"lane/{args.lane}", str(entry.worktree), base_commit))
    if made.returncode != 0:
        print("open-lane: the registry entry was written but the worktree was "
              "not created; remove the entry by hand before retrying, since "
              "the registry is append-only", file=sys.stderr)
        return made.returncode

    print(f"open-lane: {args.lane} at {entry.worktree}")
    print(f"  contract {contract_rel} anchored at {digest[:12]}")
    print(f"  base {base_commit[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
