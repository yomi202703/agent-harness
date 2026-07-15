from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from improver.discover.deduper import dedup_key, score
from improver.store.sqlite import Store

logger = logging.getLogger(__name__)

DEFAULT_PLAYBOOKS = ("deadcode", "inconsistency", "gap", "critique")

GEMMA_WORKER_PATH = Path(
    os.environ.get("GEMMA_WORKER_PATH", str(Path.home() / ".claude" / "skills" / "gemma-worker"))
)


async def _run_playbook(playbook: str, task: str) -> dict[str, Any]:
    """Invoke gemma-worker as a subprocess via `uv run --project`.

    Decoupled from improver's venv: gemma-worker keeps its own deps.
    """
    if not GEMMA_WORKER_PATH.exists():
        logger.warning("gemma-worker not found at %s", GEMMA_WORKER_PATH)
        return {"artifacts": [], "trace_id": None, "playbook": playbook}

    cmd = [
        "uv", "run", "--project", str(GEMMA_WORKER_PATH),
        "python", "-m", "gemma_worker.run",
        task,
        "--playbook", playbook,
        "--output", "json",
        "--max-iterations", "1",
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()
    except FileNotFoundError:
        logger.warning("uv not found on PATH")
        return {"artifacts": [], "trace_id": None, "playbook": playbook}

    if proc.returncode not in (0, 2):  # 2 = ROLLBACK verdict, still valid output
        logger.warning(
            "playbook %s exited %s: %s", playbook, proc.returncode, stderr.decode(errors="replace")[:500]
        )
        return {"artifacts": [], "trace_id": None, "playbook": playbook}

    try:
        return json.loads(stdout.decode())
    except json.JSONDecodeError as e:
        logger.warning("playbook %s returned non-JSON: %s", playbook, e)
        return {"artifacts": [], "trace_id": None, "playbook": playbook}


async def discover(
    *,
    repo: str,
    store: Store,
    playbooks: tuple[str, ...] = DEFAULT_PLAYBOOKS,
) -> dict[str, Any]:
    """Run multiple playbooks in parallel, dedupe & insert into backlog."""
    task = f"Scan repository at {repo} and report findings."
    results = await asyncio.gather(*[_run_playbook(pb, task) for pb in playbooks])

    known = await store.known_dedup_keys()
    inserted = 0
    skipped = 0
    trace_ids: list[str] = []
    by_playbook: dict[str, int] = {}

    for pb, res in zip(playbooks, results):
        tid = res.get("trace_id")
        if tid:
            trace_ids.append(tid)
        artifacts = res.get("artifacts") or []
        count_pb = 0
        for art in artifacts:
            if not isinstance(art, dict):
                continue
            kind = str(art.get("kind") or pb)
            evidence = {k: v for k, v in art.items() if k != "kind"}
            key = dedup_key(source=f"gemma:{pb}", kind=kind, evidence=evidence)
            if key in known:
                skipped += 1
                continue
            sc = score(kind=kind, evidence=evidence)
            row_id = await store.upsert_backlog(
                source=f"gemma:{pb}", kind=kind, evidence=evidence, score=sc, dedup_key=key
            )
            if row_id is not None:
                inserted += 1
                known.add(key)
                count_pb += 1
            else:
                skipped += 1
        by_playbook[pb] = count_pb

    return {
        "inserted": inserted,
        "skipped": skipped,
        "trace_ids": trace_ids,
        "by_playbook": by_playbook,
    }
