#!/usr/bin/env python3
"""A one-shot mark that integrate.sh passed every gate for one commit.

Read by the reference-transaction hook, which is the layer that reaches every
executor ── a Claude PreToolUse hook sees only that session's Bash calls, and
the delegation default here is a different CLI entirely.

What this is not: proof against a party that wants to forge it. Everything on
this machine runs as one uid, so an agent that reads this file can write it.
It closes the accidental path (a bare `git merge` that skips the gate) and the
lazy one, for every executor, which the Claude-only hook could not do. If a
forged attestation is ever observed, the escalation is an identity the lane
does not have, not a longer file format.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SHA = re.compile(r"\A[0-9a-f]{7,64}\Z")
TTL_SECONDS = 300


def _path(dir: Path, commit: str) -> Path:
    if not SHA.match(commit):
        raise ValueError(f"not a commit id: {commit!r}")
    return dir / f"{commit}.json"


def mint(dir: Path, commit: str, now: float) -> Path:
    path = _path(dir, commit)
    dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"commit": commit, "minted_at": now}),
                    encoding="utf-8")
    return path


def consume(dir: Path, commit: str, now: float, ttl: int = TTL_SECONDS) -> str | None:
    try:
        path = _path(dir, commit)
    except ValueError as exc:
        return str(exc)
    if not path.is_file():
        return (f"no attestation for {commit[:12]}; integrate through "
                "~/harness/agent-harness/harness/farm/integrate.sh rather than "
                "merging directly")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        minted = float(data["minted_at"])
    except (OSError, ValueError, KeyError) as exc:
        return f"attestation for {commit[:12]} is unreadable: {exc}"
    if now - minted > ttl:
        return (f"attestation for {commit[:12]} is stale "
                f"({int(now - minted)}s old, ttl {ttl}s); re-run integrate.sh")
    path.unlink()
    return None
