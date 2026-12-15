#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
RUNS = Path("_dev/farm/controller/runs")


def directory(repository) -> Path:
    return Path(repository) / RUNS


def new_id(kind: str) -> str:
    return f"{kind}-{uuid.uuid4().hex[:10]}"


def record_path(repository, identity: str) -> Path:
    return directory(repository) / f"{identity}.json"


def output_path(repository, identity: str) -> Path:
    return directory(repository) / f"{identity}.out"


def process_start(pid: int):
    if sys.platform != "darwin":
        return None
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    from harness.supervisor import darwin_process
    info = darwin_process.bsd_info(pid)
    return info and info["start"]


def stop_command(identity: str) -> str:
    return f"python3 {ROOT / 'harness/supervisor/supervisor.py'} stop-run {identity}"


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def read(path) -> dict | None:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def register(repository, identity: str, kind: str, process, **fields) -> dict:
    data = dict(id=identity, kind=kind, repository=str(repository), pid=process.pid,
                start=process_start(process.pid), started_at=time.time(), told=[], stopped=None, **fields)
    write(record_path(repository, identity), data)
    return data


def forget(data: dict) -> None:
    for path in (record_path(data["repository"], data["id"]), output_path(data["repository"], data["id"])):
        try:
            path.unlink()
        except OSError:
            pass


def mark_stopped(path, *, by: str, at: float, command: str) -> dict | None:
    data = read(path)
    if data is None:
        return None
    data["stopped"] = dict(by=by, after_seconds=max(0, round(at - data["started_at"])), command=command)
    write(Path(path), data)
    return data


def stopped_text(data: dict) -> str:
    stopped = (read(record_path(data["repository"], data["id"])) or {}).get("stopped")
    if not stopped:
        return ""
    return (f"it was stopped on `{stopped['command']}` by session {stopped['by']}, "
            f"{stopped['after_seconds']} seconds after it began")
