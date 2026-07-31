#!/usr/bin/env python3
"""Pure helpers for the veins roster campaign (no network, no LLM)."""
from __future__ import annotations

import json
import os
import tempfile
from typing import Any

import db

DEFAULTS: dict[str, Any] = {
    "DRY_WAVES": 3,
    "YIELD_TAU": 0.05,
    "ENQUEUE_EPS": 10,
    "MAX_WAVES": 12,
    "MAX_AUDITIONS_P2": 800,
    "MAX_ROSTER": 400,
    "BATCH_SIZE": 12,
    "REPEAT_RESAMPLE": 4,
    "SEARCH_WINDOW": "month",
    "CONCEPT_LIMIT": 40,
}

VEINS_LIB = os.path.expanduser("~/.claude/veins-lib")
CAMPAIGN_BASE = os.path.join(VEINS_LIB, "campaign")


def campaign_root(run_id: str) -> str:
    return os.path.join(CAMPAIGN_BASE, run_id)


def wave_dir(run_id: str, wave: int) -> str:
    return os.path.join(campaign_root(run_id), f"wave-{wave:03d}")


def write_json(path: str, obj: Any) -> None:
    """Atomically write JSON to path (temp file + os.replace)."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def read_json(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def init_run_dir(run_id: str, constants: dict | None = None) -> str:
    """Create campaign run directory and write constants.json. Returns root path."""
    root = campaign_root(run_id)
    os.makedirs(root, exist_ok=True)
    c = dict(DEFAULTS if constants is None else constants)
    write_json(os.path.join(root, "constants.json"), c)
    return root


def load_constants(run_id: str) -> dict:
    return read_json(os.path.join(campaign_root(run_id), "constants.json"))


def write_wave_stats(run_id: str, wave: int, stats: dict) -> str:
    """Write wave stats.json; returns the path written."""
    wdir = wave_dir(run_id, wave)
    os.makedirs(wdir, exist_ok=True)
    path = os.path.join(wdir, "stats.json")
    write_json(path, stats)
    return path


def append_run_event(run_id: str, event: dict) -> None:
    """Append one JSON object as a line to events.jsonl (append-only)."""
    root = campaign_root(run_id)
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "events.jsonl")
    line = json.dumps(event, ensure_ascii=False)
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def chunked(items: list, size: int) -> list[list]:
    if size < 1:
        raise ValueError("size must be >= 1")
    return [items[i : i + size] for i in range(0, len(items), size)]


def is_wave_dry(stats: dict, constants: dict | None = None) -> bool:
    c = constants or DEFAULTS
    judged = int(stats.get("judged_count") or 0)
    new_r = int(stats.get("new_roster_count") or 0)
    enq = int(stats.get("net_new_enqueued") or 0)
    if judged == 0:
        yield_low = True
    else:
        yield_low = (new_r / judged) < float(c["YIELD_TAU"])
    enq_low = enq < int(c["ENQUEUE_EPS"])
    return yield_low and enq_low


def is_dry_stop(recent_dry_flags: list[bool], constants: dict | None = None) -> bool:
    c = constants or DEFAULTS
    n = int(c["DRY_WAVES"])
    if len(recent_dry_flags) < n:
        return False
    return all(recent_dry_flags[-n:])


def safety_stop(state: dict, constants: dict | None = None) -> str | None:
    c = constants or DEFAULTS
    if int(state.get("waves") or 0) >= int(c["MAX_WAVES"]):
        return "max_waves"
    if int(state.get("auditions_p2") or 0) >= int(c["MAX_AUDITIONS_P2"]):
        return "max_auditions_p2"
    if int(state.get("roster_count") or 0) >= int(c["MAX_ROSTER"]):
        return "max_roster"
    return None


def snapshot_status_ids(conn) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for st in db.VALID_STATUSES:
        ids = sorted(db.channel_ids_with_status(conn, st))
        out[st] = ids
    return out


def roster_regression(start_roster: set[str], conn) -> list[str]:
    now_rejected = db.channel_ids_with_status(conn, "rejected")
    return sorted(start_roster & now_rejected)


def merge_verdict_files(paths: list[str]) -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for path in paths:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"{path}: expected list of verdicts")
        for entry in data:
            if not isinstance(entry, dict):
                continue
            cid = entry.get("channel_id")
            if not cid or cid in seen:
                continue
            seen.add(cid)
            merged.append(entry)
    return merged


def compute_apply_stats(
    pre_roster: set[str], post_roster: set[str], merged: list[dict]
) -> dict:
    """Stats for one apply-wave from before/after roster sets and merged verdicts.

    new_roster_* = channels present in post but not pre (became roster this apply).
    pass/reject/hold count merged verdict values (not final db status).
    """
    new_roster = post_roster - pre_roster
    judged = len(merged)
    return {
        "judged_count": judged,
        "new_roster_count": len(new_roster),
        "new_roster_ids": sorted(new_roster),
        "pass": sum(1 for m in merged if m.get("verdict") == "pass"),
        "reject": sum(1 for m in merged if m.get("verdict") == "reject"),
        "hold": sum(1 for m in merged if m.get("verdict") == "hold"),
    }
