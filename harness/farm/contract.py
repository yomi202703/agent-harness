#!/usr/bin/env python3
"""The lane contract: the Specs a lane implements, what it must never touch,
and what it must pass before anything it produced can be integrated.

The hash is taken over the parsed value, not the file bytes, so reformatting
and comments do not move it while any change to a path glob or an acceptance
command does. Where the hash is *stored* is the point: not in this file. A
contract that carries its own hash is checked against itself, so narrowing
forbidden_paths and rewriting the hash passes. The anchor lives in the lane
registry, which is committed when the lane opens.
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TEST_PATHS = ["tests/**", "**/test_*.py", "**/*_test.py"]
REQUIRED = ("lane", "forbidden_paths", "acceptance", "on_deviation")


class ContractError(ValueError):
    """The contract cannot be read as a contract."""


@dataclass(frozen=True)
class Acceptance:
    name: str
    command: list[str]
    red_at_base: str | None = None
    live: bool = False


@dataclass(frozen=True)
class Contract:
    lane: str
    forbidden_paths: list[str]
    acceptance: list[Acceptance]
    on_deviation: str
    test_paths: list[str] = field(default_factory=lambda: list(DEFAULT_TEST_PATHS))
    row_id: str = ""
    spec: str = ""
    # The Spec paths the lane implements. A contract written before this
    # field existed lists them among its owned_paths, which is read instead.
    carried_specs: list[str] = field(default_factory=list)


def _parse(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except OSError as exc:
        raise ContractError(f"{path}: cannot be read: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ContractError(f"{path}: not valid toml: {exc}") from exc


def canonical_payload(data: dict) -> str:
    """The bytes the hash is taken over: the parsed value, sorted, compact."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_of(path: Path) -> str:
    payload = canonical_payload(_parse(path))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load(path: Path) -> Contract:
    data = _parse(path)
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ContractError(f"{path}: missing {', '.join(missing)}")
    if data["on_deviation"] != "stop_and_report":
        raise ContractError(
            f"{path}: on_deviation must be 'stop_and_report', got "
            f"{data['on_deviation']!r} ── a lane that continues past a deviation "
            "has no gate")
    raw_acceptance = data["acceptance"]
    if not isinstance(raw_acceptance, list) or not raw_acceptance:
        raise ContractError(
            f"{path}: acceptance is empty; a contract with nothing to pass "
            "certifies nothing")
    acceptance = []
    for index, item in enumerate(raw_acceptance):
        if not isinstance(item, dict) or "name" not in item or "command" not in item:
            raise ContractError(f"{path}: acceptance[{index}] needs name and command")
        command = item["command"]
        if not isinstance(command, list) or not all(isinstance(c, str) for c in command):
            raise ContractError(
                f"{path}: acceptance[{index}].command must be a list of strings, "
                "not a shell string ── the receipt records argv and has to match")
        red_at_base = item.get("red_at_base")
        if "red_at_base" in item and (
                not isinstance(red_at_base, str) or not red_at_base.strip()):
            raise ContractError(
                f"{path}: acceptance[{index}].red_at_base must be a non-empty string")
        live = item.get("live", False)
        if not isinstance(live, bool):
            raise ContractError(f"{path}: acceptance[{index}].live must be a boolean")
        acceptance.append(Acceptance(name=str(item["name"]), command=list(command),
                                     red_at_base=red_at_base, live=live))
    if not isinstance(data["forbidden_paths"], list):
        raise ContractError(f"{path}: forbidden_paths must be a list of globs")
    carried = data.get("carried_specs", data.get("owned_paths", []))
    if not isinstance(carried, list):
        raise ContractError(f"{path}: carried_specs must be a list of Spec paths")
    return Contract(
        lane=str(data["lane"]),
        forbidden_paths=list(data["forbidden_paths"]),
        acceptance=acceptance,
        on_deviation=str(data["on_deviation"]),
        test_paths=list(data.get("test_paths", DEFAULT_TEST_PATHS)),
        row_id=str(data.get("row_id", "")),
        spec=str(data.get("spec", "")),
        carried_specs=list(carried),
    )
