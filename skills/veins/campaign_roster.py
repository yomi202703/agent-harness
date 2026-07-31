#!/usr/bin/env python3
"""veins roster campaign runner (Phase 0 scaffold and later phases).

Phase 0: `init` creates a campaign run directory under
~/.claude/veins-lib/campaign/<run_id>/ with fixed constants, a read-only
status snapshot from veins.db, and initial state.json.

Phase 1 prep: requeue hold (with video) → list candidates → fetch
transcripts → nosub park → write audition batches + worker prompts.

Later tasks grow this CLI: inject, expand, run, report.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import campaign_lib  # local: skills/veins/campaign_lib.py
import db  # local: skills/veins/db.py

HERE = os.path.dirname(os.path.abspath(__file__))
AUDITION_PY = os.path.join(HERE, "audition.py")
FETCH_TRANSCRIPTS_PY = os.path.join(HERE, "fetch_transcripts.py")
PROMPT_TEMPLATE = os.path.join(HERE, "_dev", "campaign-audition-prompt.md")

# Chunk size when calling audition requeue/park via subprocess.
REQUEUE_CHUNK = 50


# ---------------------------------------------------------------------------
# Pure helpers (unit-testable without network or live db)
# ---------------------------------------------------------------------------


def list_status_with_video(conn, status: str) -> list[dict[str, Any]]:
    """Channels in `status` that have a non-empty representative_video_id.

    Each item: {channel_id, name, handle, video_id}.
    """
    out: list[dict[str, Any]] = []
    for cid, row in db.channels_with_status(conn, status).items():
        d = dict(row)
        vid = d.get("representative_video_id")
        if not vid:
            continue
        out.append(
            {
                "channel_id": cid,
                "name": d.get("name"),
                "handle": d.get("handle"),
                "video_id": vid,
            }
        )
    return out


def transcript_path_for(transcripts_dir: str, channel_id: str) -> str:
    """Path convention matching fetch_transcripts.py --status: tx-{channel_id}.txt."""
    return os.path.join(transcripts_dir, f"tx-{channel_id}.txt")


def attach_transcript_paths(
    targets: list[dict[str, Any]], transcripts_dir: str
) -> list[dict[str, Any]]:
    """Return new target dicts with transcript_path filled."""
    out = []
    for t in targets:
        item = dict(t)
        item["transcript_path"] = transcript_path_for(
            transcripts_dir, item["channel_id"]
        )
        out.append(item)
    return out


def has_nonempty_transcript(path: str) -> bool:
    return os.path.isfile(path) and os.path.getsize(path) > 0


def partition_by_transcript(
    targets: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split targets into (with_transcript, nosub) by transcript_path presence."""
    with_tx: list[dict[str, Any]] = []
    nosub: list[dict[str, Any]] = []
    for t in targets:
        path = t.get("transcript_path") or ""
        if has_nonempty_transcript(path):
            with_tx.append(t)
        else:
            nosub.append(t)
    return with_tx, nosub


def build_batches(
    items: list[dict[str, Any]], batch_size: int
) -> list[dict[str, Any]]:
    """Split items into batch payloads: {batch_id: BNN, items: [...]}."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    chunks = campaign_lib.chunked(items, batch_size)
    batches: list[dict[str, Any]] = []
    for i, chunk in enumerate(chunks, start=1):
        batches.append(
            {
                "batch_id": f"B{i:02d}",
                "items": [
                    {
                        "channel_id": it["channel_id"],
                        "name": it.get("name"),
                        "handle": it.get("handle"),
                        "video_id": it["video_id"],
                        "transcript_path": it["transcript_path"],
                    }
                    for it in chunk
                ],
            }
        )
    return batches


def render_prompt(template: str, batch_json: str, output_path: str) -> str:
    """Substitute BATCH_JSON and OUTPUT_PATH placeholders in the worker template."""
    return (
        template.replace("BATCH_JSON", batch_json).replace(
            "OUTPUT_PATH", output_path
        )
    )


def write_batch_files(
    wave_path: str,
    items: list[dict[str, Any]],
    batch_size: int,
    template_path: str | None = None,
) -> list[str]:
    """Write batches/batch-NN.json and batches/batch-NN.prompt.md under wave_path.

    Returns absolute paths of written batch JSON files.
    """
    batches_dir = os.path.join(wave_path, "batches")
    verdicts_dir = os.path.join(wave_path, "verdicts")
    os.makedirs(batches_dir, exist_ok=True)
    os.makedirs(verdicts_dir, exist_ok=True)

    tpl_path = template_path or PROMPT_TEMPLATE
    if not os.path.isfile(tpl_path):
        raise FileNotFoundError(f"audition prompt template missing: {tpl_path}")
    with open(tpl_path, encoding="utf-8") as f:
        template = f.read()

    batches = build_batches(items, batch_size)
    written: list[str] = []
    for b in batches:
        bid = b["batch_id"]  # B01
        # file stem: batch-01 (drop leading B)
        stem = f"batch-{bid[1:]}"
        json_path = os.path.join(batches_dir, f"{stem}.json")
        prompt_path = os.path.join(batches_dir, f"{stem}.prompt.md")
        out_verdict = os.path.join(verdicts_dir, f"{stem}.json")
        campaign_lib.write_json(json_path, b)
        prompt_body = render_prompt(template, json_path, out_verdict)
        with open(prompt_path, "w", encoding="utf-8") as f:
            f.write(prompt_body)
            if not prompt_body.endswith("\n"):
                f.write("\n")
        written.append(json_path)
    return written


# ---------------------------------------------------------------------------
# Side-effect wrappers (importable for monkeypatch; default = subprocess)
# ---------------------------------------------------------------------------


def call_requeue(channel_ids: list[str]) -> int:
    """Requeue hold → candidate. Prefer in-process audition.requeue."""
    if not channel_ids:
        return 0
    import audition  # local

    return audition.requeue(channel_ids)


def call_park(channel_ids: list[str], reason: str = "no_captions_campaign") -> int:
    """Park channels that cannot supply captions."""
    if not channel_ids:
        return 0
    import audition  # local

    return audition.park(channel_ids, reason)


def call_fetch_transcripts(transcripts_dir: str, status: str = "candidate") -> int:
    """Sequential fetch via fetch_transcripts.py. Returns process exit code."""
    os.makedirs(transcripts_dir, exist_ok=True)
    r = subprocess.run(
        [
            sys.executable,
            FETCH_TRANSCRIPTS_PY,
            "--status",
            status,
            "--out",
            transcripts_dir,
        ],
        cwd=HERE,
    )
    return int(r.returncode or 0)


def call_apply_verdicts(verdict_path: str) -> int:
    """Apply a merged verdict JSON list. Prefer in-process audition.apply_verdicts."""
    import audition  # local

    return audition.apply_verdicts(verdict_path)


def collect_verdict_paths(wdir: str) -> list[str]:
    """Sorted list of wave-NNN/verdicts/*.json (batch verdict files only)."""
    vdir = os.path.join(wdir, "verdicts")
    if not os.path.isdir(vdir):
        return []
    paths = [
        os.path.join(vdir, name)
        for name in os.listdir(vdir)
        if name.endswith(".json") and os.path.isfile(os.path.join(vdir, name))
    ]
    return sorted(paths)


def net_new_enqueued_from_wave(wdir: str) -> int:
    """Read net_new_enqueued left by inject/expand; 0 for pure audition waves."""
    enq_path = os.path.join(wdir, "enqueued.json")
    if not os.path.isfile(enq_path):
        return 0
    try:
        enq = campaign_lib.read_json(enq_path)
    except (OSError, json.JSONDecodeError, ValueError):
        return 0
    if not isinstance(enq, dict):
        return 0
    if enq.get("net_new_enqueued") is not None:
        return int(enq["net_new_enqueued"])
    if enq.get("count") is not None:
        return int(enq["count"])
    ids = enq.get("channel_ids")
    if isinstance(ids, list):
        return len(ids)
    return 0


def requeue_in_chunks(channel_ids: list[str], chunk_size: int = REQUEUE_CHUNK) -> int:
    """Call requeue in chunks of chunk_size. Returns last non-zero rc or 0."""
    last_rc = 0
    for chunk in campaign_lib.chunked(channel_ids, chunk_size):
        rc = call_requeue(chunk)
        if rc:
            last_rc = rc
    return last_rc


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_init(args) -> int:
    """Create campaign run dir: constants.json, snapshot.json, state.json.

    Snapshot is read-only against the live db (no status mutations).
    """
    run_id = args.run_id or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    root = campaign_lib.init_run_dir(run_id)
    conn = db.connect()
    db.init_db(conn)
    try:
        snap = campaign_lib.snapshot_status_ids(conn)
    finally:
        conn.close()
    campaign_lib.write_json(
        os.path.join(root, "snapshot.json"),
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {k: len(v) for k, v in snap.items()},
            "ids": snap,
        },
    )
    campaign_lib.write_json(
        os.path.join(root, "state.json"),
        {
            "run_id": run_id,
            "phase": "phase1",
            "wave": 0,
            "auditions_p2": 0,
            "stop_reason": None,
            "dry_flags": [],
            "phase1_done": False,
            "inject_done": False,
        },
    )
    print(root)
    return 0


def _load_state(run_id: str) -> dict:
    path = os.path.join(campaign_lib.campaign_root(run_id), "state.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f"state.json missing for run {run_id!r}; run init first ({path})"
        )
    return campaign_lib.read_json(path)


def _save_state(run_id: str, state: dict) -> None:
    path = os.path.join(campaign_lib.campaign_root(run_id), "state.json")
    campaign_lib.write_json(path, state)


def _resolve_wave(state: dict, wave_arg: int | None) -> int:
    """Pick wave number: CLI override, else state.wave, else 1 for first prep."""
    if wave_arg is not None:
        if wave_arg < 1:
            raise ValueError("wave must be >= 1")
        return wave_arg
    w = int(state.get("wave") or 0)
    return w if w >= 1 else 1


def cmd_phase1_prep(args) -> int:
    """Requeue holds, list candidates, fetch transcripts, write batches.

    Always writes nosub.json for channels with missing/empty transcripts so
    operators can park later. Parking is opt-in only: without --park-nosub,
    nosub channels are not parked (safe when fetch_transcripts stops early on
    429 and remaining candidates were never tried).

    Safety flags (for tests / controlled smoke):
      --skip-fetch   do not call fetch_transcripts (classify existing files only)
      --park-nosub   park nosub channels with reason no_captions_campaign
      --skip-requeue do not requeue holds
    """
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    state = _load_state(run_id)
    constants = campaign_lib.load_constants(run_id)
    batch_size = int(constants.get("BATCH_SIZE") or campaign_lib.DEFAULTS["BATCH_SIZE"])
    wave = _resolve_wave(state, getattr(args, "wave", None))
    wdir = campaign_lib.wave_dir(run_id, wave)
    os.makedirs(wdir, exist_ok=True)
    transcripts_dir = os.path.join(wdir, "transcripts")
    os.makedirs(transcripts_dir, exist_ok=True)

    # 1–2. requeue holds that have a representative video
    requeued_ids: list[str] = []
    if not getattr(args, "skip_requeue", False):
        conn = db.connect()
        db.init_db(conn)
        try:
            holds = list_status_with_video(conn, "hold")
        finally:
            conn.close()
        requeued_ids = [h["channel_id"] for h in holds]
        if requeued_ids:
            print(f"requeue {len(requeued_ids)} hold channel(s) with video")
            requeue_in_chunks(requeued_ids)
        else:
            print("requeue: no hold channels with representative_video_id")
    else:
        print("requeue: skipped (--skip-requeue)")

    # 3. list candidates with video → targets.json
    conn = db.connect()
    db.init_db(conn)
    try:
        candidates = list_status_with_video(conn, "candidate")
    finally:
        conn.close()
    targets = attach_transcript_paths(candidates, transcripts_dir)
    targets_path = os.path.join(wdir, "targets.json")
    campaign_lib.write_json(
        targets_path,
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "count": len(targets),
            "items": targets,
        },
    )
    print(f"targets: {len(targets)} → {targets_path}")

    # 4. fetch transcripts
    if not getattr(args, "skip_fetch", False):
        print(f"fetch: --status candidate --out {transcripts_dir}")
        fetch_rc = call_fetch_transcripts(transcripts_dir, status="candidate")
        if fetch_rc != 0:
            print(f"warn: fetch_transcripts exit {fetch_rc}", file=sys.stderr)
    else:
        print("fetch: skipped (--skip-fetch)")

    # 5. nosub vs with transcript
    with_tx, nosub = partition_by_transcript(targets)
    nosub_path = os.path.join(wdir, "nosub.json")
    nosub_ids = [t["channel_id"] for t in nosub]
    campaign_lib.write_json(
        nosub_path,
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "count": len(nosub),
            "channel_ids": nosub_ids,
            "items": nosub,
            "reason": "no_captions_campaign",
        },
    )
    print(f"nosub: {len(nosub)}  with_transcript: {len(with_tx)}")

    if nosub_ids and getattr(args, "park_nosub", False):
        print(f"park {len(nosub_ids)} channel(s) reason=no_captions_campaign")
        call_park(nosub_ids, reason="no_captions_campaign")
    elif nosub_ids:
        print("park: skipped (default; pass --park-nosub to park)")

    # 6. batches + prompts
    template_path = getattr(args, "template", None) or PROMPT_TEMPLATE
    written = write_batch_files(
        wdir, with_tx, batch_size, template_path=template_path
    )
    print(f"batches: {len(written)} under {os.path.join(wdir, 'batches')}")

    # update state
    state["wave"] = wave
    state["phase"] = "phase1"
    # phase1_done only when nothing left to judge after prep
    if not with_tx and not targets:
        # no candidates with video at all
        state["phase1_done"] = True
    elif not with_tx and targets:
        # all nosub/parked → inventory drain complete for this prep
        state["phase1_done"] = True
    else:
        state["phase1_done"] = False
    _save_state(run_id, state)

    campaign_lib.append_run_event(
        run_id,
        {
            "type": "phase1_prep",
            "at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "requeued": len(requeued_ids),
            "targets": len(targets),
            "nosub": len(nosub),
            "batches": len(written),
            "skip_fetch": bool(getattr(args, "skip_fetch", False)),
            "park_nosub": bool(getattr(args, "park_nosub", False)),
        },
    )

    print(wdir)
    return 0


def cmd_write_batches(args) -> int:
    """(Re)write batch JSON + prompts from wave targets / existing transcripts.

    Does not requeue, fetch, or park. Useful after a partial fetch resume.
    Reads wave-NNN/targets.json if present; else re-lists candidates from db.
    """
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    state = _load_state(run_id)
    constants = campaign_lib.load_constants(run_id)
    batch_size = int(
        getattr(args, "batch_size", None)
        or constants.get("BATCH_SIZE")
        or campaign_lib.DEFAULTS["BATCH_SIZE"]
    )
    wave = _resolve_wave(state, getattr(args, "wave", None))
    wdir = campaign_lib.wave_dir(run_id, wave)
    transcripts_dir = os.path.join(wdir, "transcripts")

    targets_path = os.path.join(wdir, "targets.json")
    if os.path.isfile(targets_path):
        payload = campaign_lib.read_json(targets_path)
        items = payload.get("items") or []
        # refresh transcript_path in case transcripts_dir moved
        items = attach_transcript_paths(
            [
                {
                    "channel_id": t["channel_id"],
                    "name": t.get("name"),
                    "handle": t.get("handle"),
                    "video_id": t["video_id"],
                }
                for t in items
            ],
            transcripts_dir,
        )
    else:
        conn = db.connect()
        db.init_db(conn)
        try:
            candidates = list_status_with_video(conn, "candidate")
        finally:
            conn.close()
        items = attach_transcript_paths(candidates, transcripts_dir)
        os.makedirs(wdir, exist_ok=True)
        campaign_lib.write_json(
            targets_path,
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "wave": wave,
                "count": len(items),
                "items": items,
            },
        )

    with_tx, nosub = partition_by_transcript(items)
    nosub_path = os.path.join(wdir, "nosub.json")
    campaign_lib.write_json(
        nosub_path,
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "count": len(nosub),
            "channel_ids": [t["channel_id"] for t in nosub],
            "items": nosub,
            "reason": "no_captions_campaign",
        },
    )

    template_path = getattr(args, "template", None) or PROMPT_TEMPLATE
    written = write_batch_files(
        wdir, with_tx, batch_size, template_path=template_path
    )
    print(
        f"write-batches wave={wave}: with_tx={len(with_tx)} nosub={len(nosub)} "
        f"batches={len(written)}"
    )
    print(wdir)
    return 0


def cmd_apply_wave(args) -> int:
    """Merge batch verdicts, single-writer apply, stats, roster regression check.

    Steps:
      1. Collect wave-NNN/verdicts/*.json
      2. merge → wave-NNN/merged-verdicts.json
      3. Snapshot roster ids before apply
      4. audition.apply_verdicts(merged_path)
      5. Compute stats (judged / new roster / pass|reject|hold)
      6. Write stats.json; update state.json
      7. roster_regression vs snapshot start roster → REGRESSION.json + nonzero

    Live db is only touched via apply_verdicts (and regression read). Tests must
    monkeypatch db.connect and/or call_apply_verdicts.
    """
    run_id = args.run_id
    wave = int(args.wave)
    phase = args.phase
    if wave < 1:
        print("error: --wave must be >= 1", file=sys.stderr)
        return 2
    if phase not in ("phase1", "phase2"):
        print("error: --phase must be phase1 or phase2", file=sys.stderr)
        return 2

    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    state = _load_state(run_id)
    constants = campaign_lib.load_constants(run_id)
    wdir = campaign_lib.wave_dir(run_id, wave)
    os.makedirs(wdir, exist_ok=True)

    # 1–2. collect + merge
    paths = collect_verdict_paths(wdir)
    merged = campaign_lib.merge_verdict_files(paths)
    merged_path = os.path.join(wdir, "merged-verdicts.json")
    campaign_lib.write_json(merged_path, merged)
    print(f"merged: {len(merged)} verdict(s) from {len(paths)} file(s) → {merged_path}")

    # 3. pre-apply roster snapshot
    conn = db.connect()
    db.init_db(conn)
    try:
        pre_roster = set(db.channel_ids_with_status(conn, "roster"))
    finally:
        conn.close()

    # 4. single apply
    apply_rc = call_apply_verdicts(merged_path)
    if apply_rc != 0:
        print(f"error: apply_verdicts exit {apply_rc}", file=sys.stderr)
        return int(apply_rc) if apply_rc else 1

    # post-apply roster + regression inputs
    conn = db.connect()
    db.init_db(conn)
    try:
        post_roster = set(db.channel_ids_with_status(conn, "roster"))
        snap_path = os.path.join(root, "snapshot.json")
        start_roster: set[str] = set()
        if os.path.isfile(snap_path):
            snap = campaign_lib.read_json(snap_path)
            ids = (snap.get("ids") or {}).get("roster") or []
            start_roster = set(ids)
        regressed = campaign_lib.roster_regression(start_roster, conn)
    finally:
        conn.close()

    # 5–6. stats + state
    core = campaign_lib.compute_apply_stats(pre_roster, post_roster, merged)
    net_new = net_new_enqueued_from_wave(wdir)
    stats: dict[str, Any] = {
        **core,
        "net_new_enqueued": net_new,
        "reject_count": core["reject"],
        "hold_count": core["hold"],
        "wave": wave,
        "phase": phase,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "verdict_files": len(paths),
        "pre_roster_count": len(pre_roster),
        "post_roster_count": len(post_roster),
    }
    dry = campaign_lib.is_wave_dry(stats, constants)
    stats["dry"] = dry

    stats_path = campaign_lib.write_wave_stats(run_id, wave, stats)
    print(
        f"stats: judged={stats['judged_count']} new_roster={stats['new_roster_count']} "
        f"pass={stats['pass']} reject={stats['reject']} hold={stats['hold']} "
        f"net_new_enqueued={net_new} dry={dry} → {stats_path}"
    )

    state["wave"] = wave
    state["phase"] = phase
    state["roster_count"] = len(post_roster)
    if phase == "phase2":
        state["auditions_p2"] = int(state.get("auditions_p2") or 0) + int(
            stats["judged_count"]
        )
        state["waves"] = int(state.get("waves") or 0) + 1
        dry_flags = list(state.get("dry_flags") or [])
        dry_flags.append(dry)
        state["dry_flags"] = dry_flags
    _save_state(run_id, state)

    campaign_lib.append_run_event(
        run_id,
        {
            "type": "apply_wave",
            "at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "phase": phase,
            "judged_count": stats["judged_count"],
            "new_roster_count": stats["new_roster_count"],
            "net_new_enqueued": net_new,
            "dry": dry,
            "regression": len(regressed),
        },
    )

    # 7. regression guard (start roster ∩ now rejected)
    if regressed:
        reg_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "wave": wave,
            "phase": phase,
            "channel_ids": regressed,
            "count": len(regressed),
            "message": (
                "start-snapshot roster channels are now rejected; "
                "reject-is-permanent should have blocked this for pre-existing "
                "rejected rows — investigate apply path or snapshot drift"
            ),
        }
        reg_wave = os.path.join(wdir, "REGRESSION.json")
        reg_root = os.path.join(root, "REGRESSION.json")
        campaign_lib.write_json(reg_wave, reg_payload)
        campaign_lib.write_json(reg_root, reg_payload)
        print(
            f"REGRESSION: {len(regressed)} start-roster id(s) now rejected → {reg_root}",
            file=sys.stderr,
        )
        return 1

    print(wdir)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="veins roster campaign runner")
    sub = ap.add_subparsers(dest="command", required=True)

    init_ap = sub.add_parser(
        "init",
        help="Phase 0 scaffold: campaign dir, constants, status snapshot, state",
    )
    init_ap.add_argument(
        "--run-id",
        default=None,
        help="campaign run id (default: UTC timestamp YYYYMMDDTHHMMSSZ)",
    )

    prep_ap = sub.add_parser(
        "phase1-prep",
        help="Phase 1: requeue holds, list targets, fetch transcripts, write batches",
    )
    prep_ap.add_argument("--run-id", required=True, help="campaign run id")
    prep_ap.add_argument(
        "--wave",
        type=int,
        default=None,
        help="wave number (default: state.wave or 1)",
    )
    prep_ap.add_argument(
        "--skip-fetch",
        action="store_true",
        help="do not run fetch_transcripts.py (tests / offline)",
    )
    prep_ap.add_argument(
        "--skip-requeue",
        action="store_true",
        help="do not requeue hold channels",
    )
    prep_ap.add_argument(
        "--park-nosub",
        action="store_true",
        help="park nosub channels (default: write nosub.json only, do not park)",
    )
    prep_ap.add_argument(
        "--template",
        default=None,
        help="path to campaign-audition-prompt.md (default: skills/veins/_dev/...)",
    )

    wb_ap = sub.add_parser(
        "write-batches",
        help="(Re)write batch JSON + prompts from targets/transcripts only",
    )
    wb_ap.add_argument("--run-id", required=True, help="campaign run id")
    wb_ap.add_argument(
        "--wave",
        type=int,
        default=None,
        help="wave number (default: state.wave or 1)",
    )
    wb_ap.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="override BATCH_SIZE from constants",
    )
    wb_ap.add_argument(
        "--template",
        default=None,
        help="path to campaign-audition-prompt.md",
    )

    aw_ap = sub.add_parser(
        "apply-wave",
        help="Merge batch verdicts, single apply, write stats, check roster regression",
    )
    aw_ap.add_argument("--run-id", required=True, help="campaign run id")
    aw_ap.add_argument("--wave", type=int, required=True, help="wave number (>= 1)")
    aw_ap.add_argument(
        "--phase",
        required=True,
        choices=("phase1", "phase2"),
        help="campaign phase for this apply",
    )

    args = ap.parse_args()

    if args.command == "init":
        return cmd_init(args)
    if args.command == "phase1-prep":
        return cmd_phase1_prep(args)
    if args.command == "write-batches":
        return cmd_write_batches(args)
    if args.command == "apply-wave":
        return cmd_apply_wave(args)
    ap.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
