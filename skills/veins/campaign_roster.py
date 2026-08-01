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
VEINS_PY = os.path.join(HERE, "veins.py")
SEARCH_PY = os.path.join(HERE, "search.py")
RESOLVE_XPULSE_PY = os.path.join(HERE, "resolve_xpulse_yt.py")
PROMPT_TEMPLATE = os.path.join(HERE, "_dev", "campaign-audition-prompt.md")

# Chunk size when calling audition requeue/park via subprocess.
REQUEUE_CHUNK = 50
# Max --seed flags per veins.py invocation (argv length safety).
SEED_CHUNK = 20
DEFAULT_XPULSE_HANDLES = os.path.expanduser(
    "~/research/x-pulse/roster/handles.txt"
)
# Exit code when external sonnet workers must write verdict batches.
EXIT_AUDITION_NEEDED = 2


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


def call_fetch_transcripts(
    transcripts_dir: str,
    status: str = "candidate",
    workers: int = 1,
) -> int:
    """Fetch via fetch_transcripts.py. workers>1 enables bounded parallel yt-dlp."""
    os.makedirs(transcripts_dir, exist_ok=True)
    cmd = [
        sys.executable,
        FETCH_TRANSCRIPTS_PY,
        "--status",
        status,
        "--out",
        transcripts_dir,
        "--workers",
        str(max(1, int(workers))),
    ]
    r = subprocess.run(cmd, cwd=HERE)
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


def run_script(
    argv: list[str],
    *,
    cwd: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run a sibling script. Monkeypatchable for unit tests.

    Returns {returncode, cmd, stdout, stderr}. When dry_run=True, does not
    spawn a process (returncode 0, empty stdout/stderr).
    """
    cmd = list(argv)
    if dry_run:
        return {"returncode": 0, "cmd": cmd, "stdout": "", "stderr": ""}
    r = subprocess.run(
        cmd,
        cwd=cwd or HERE,
        capture_output=True,
        text=True,
    )
    return {
        "returncode": int(r.returncode or 0),
        "cmd": cmd,
        "stdout": r.stdout or "",
        "stderr": r.stderr or "",
    }


def candidate_count(conn) -> int:
    return int(db.status_counts(conn).get("candidate") or 0)


def resolve_seed_video_ids(conn, channel_ids: list[str]) -> list[str]:
    """Map roster channel ids to seed video ids (latest preferred).

    Prefer latest_video_id, else representative_video_id. Skip missing ids.
    Order follows channel_ids; dedupe video ids (first wins).
    """
    seen: set[str] = set()
    out: list[str] = []
    for cid in channel_ids:
        row = db.get_channel(conn, cid)
        if row is None:
            continue
        d = dict(row)
        vid = d.get("latest_video_id") or d.get("representative_video_id")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        out.append(vid)
    return out


def load_new_roster_ids(
    run_id: str,
    wave: int,
    ids_file: str | None = None,
) -> list[str]:
    """Load new_roster_ids for expand: explicit file or prior wave stats."""
    if ids_file:
        path = os.path.expanduser(ids_file)
        data = campaign_lib.read_json(path)
        if isinstance(data, list):
            return [str(x) for x in data]
        if isinstance(data, dict):
            ids = data.get("new_roster_ids") or data.get("channel_ids") or []
            return [str(x) for x in ids]
        raise ValueError(f"unsupported new-roster-ids payload in {path}")
    # Prefer previous applied wave's stats (expand targets next wave).
    prev = wave - 1
    if prev < 1:
        return []
    stats_path = os.path.join(campaign_lib.wave_dir(run_id, prev), "stats.json")
    if not os.path.isfile(stats_path):
        return []
    stats = campaign_lib.read_json(stats_path)
    ids = stats.get("new_roster_ids") or []
    return [str(x) for x in ids]


def count_batch_json_files(wdir: str) -> int:
    bdir = os.path.join(wdir, "batches")
    if not os.path.isdir(bdir):
        return 0
    return sum(
        1
        for name in os.listdir(bdir)
        if name.startswith("batch-")
        and name.endswith(".json")
        and not name.endswith(".prompt.md")
        and os.path.isfile(os.path.join(bdir, name))
    )


def wave_awaiting_audition(run_id: str, wave: int) -> int:
    """Return batch count if wave has batches but no stats yet; else 0."""
    if wave < 1:
        return 0
    wdir = campaign_lib.wave_dir(run_id, wave)
    stats_path = os.path.join(wdir, "stats.json")
    if os.path.isfile(stats_path):
        return 0
    return count_batch_json_files(wdir)


def print_audition_needed(run_id: str, wave: int, batches: int) -> None:
    path = campaign_lib.wave_dir(run_id, wave)
    line = (
        f"AUDITION_NEEDED run_id={run_id} wave={wave} "
        f"batches={batches} path={path}"
    )
    print(line)
    print(line, file=sys.stderr)


def list_wave_stats(run_id: str) -> list[dict[str, Any]]:
    """Load all wave-NNN/stats.json sorted by wave number."""
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        return []
    out: list[dict[str, Any]] = []
    for name in sorted(os.listdir(root)):
        if not name.startswith("wave-") or not os.path.isdir(
            os.path.join(root, name)
        ):
            continue
        try:
            n = int(name.split("-", 1)[1])
        except ValueError:
            continue
        sp = os.path.join(root, name, "stats.json")
        if not os.path.isfile(sp):
            continue
        try:
            stats = campaign_lib.read_json(sp)
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        if not isinstance(stats, dict):
            continue
        stats = dict(stats)
        stats.setdefault("wave", n)
        out.append(stats)
    out.sort(key=lambda s: int(s.get("wave") or 0))
    return out


def build_report_markdown(
    run_id: str,
    state: dict,
    snapshot: dict | None,
    end_counts: dict[str, int],
    wave_stats: list[dict],
    inject_stats: dict | None,
    regressed: list[str],
) -> str:
    """Pure builder for Phase 3 REPORT.md (Japanese)."""
    start_counts = (snapshot or {}).get("counts") or {}
    start_roster = int(start_counts.get("roster") or 0)
    end_roster = int(end_counts.get("roster") or 0)
    delta_roster = end_roster - start_roster
    stop = state.get("stop_reason") or "(未設定)"

    p1 = [s for s in wave_stats if s.get("phase") == "phase1"]
    p2 = [s for s in wave_stats if s.get("phase") == "phase2"]
    if not p1 and not p2:
        # fall back: treat missing phase as phase1 for early waves
        p1 = [s for s in wave_stats if not s.get("phase")]
        p2 = []

    def _sum_key(rows: list[dict], key: str) -> int:
        return sum(int(r.get(key) or 0) for r in rows)

    p1_judged = _sum_key(p1, "judged_count")
    p1_pass = _sum_key(p1, "pass")
    p1_reject = _sum_key(p1, "reject")
    p1_hold = _sum_key(p1, "hold")

    s3_unresolved = 0
    if inject_stats:
        s3 = inject_stats.get("s3") or {}
        s3_unresolved = int(
            s3.get("unresolved_count")
            or inject_stats.get("s3_unresolved_count")
            or 0
        )

    lines: list[str] = [
        f"# 名簿網羅キャンペーン報告: {run_id}",
        "",
        "## 目的と停止理由",
        "",
        "- 目的: 通常パイプラインを維持したまま、チャンネル名簿（roster / rejected）を網羅レベルまで厚くする。",
        f"- 停止理由 (`stop_reason`): `{stop}`",
        "  - 取りうる値: `dry` / `max_waves` / `max_auditions_p2` / `max_roster`",
        "",
        "## 開始時 vs 終了時 status counts",
        "",
        "| status | 開始 | 終了 |",
        "|--------|------|------|",
    ]
    statuses = sorted(
        set(start_counts) | set(end_counts) | set(db.VALID_STATUSES)
    )
    for st in statuses:
        lines.append(
            f"| {st} | {int(start_counts.get(st) or 0)} | "
            f"{int(end_counts.get(st) or 0)} |"
        )
    lines.extend(
        [
            "",
            "## roster 純増",
            "",
            f"- 開始 roster: {start_roster}",
            f"- 終了 roster: {end_roster}",
            f"- 純増: {delta_roster}",
            "",
            "## Phase1",
            "",
            f"- waves: {len(p1)}",
            f"- judged: {p1_judged}",
            f"- pass: {p1_pass} / reject: {p1_reject} / hold: {p1_hold}",
            "",
            "## Phase2 yield 表",
            "",
            "| wave | judged | new_roster | net_new_enqueued | dry |",
            "|------|--------|------------|------------------|-----|",
        ]
    )
    if p2:
        for s in p2:
            lines.append(
                f"| {s.get('wave')} | {s.get('judged_count', 0)} | "
                f"{s.get('new_roster_count', 0)} | "
                f"{s.get('net_new_enqueued', 0)} | {s.get('dry')} |"
            )
    else:
        lines.append("| (なし) |  |  |  |  |")

    lines.extend(
        [
            "",
            "## 退行 (start roster ∩ now rejected)",
            "",
        ]
    )
    if regressed:
        lines.append(f"- 件数: {len(regressed)}")
        for cid in regressed:
            lines.append(f"- `{cid}`")
    else:
        lines.append("- なし (0)")

    lines.extend(
        [
            "",
            "## S3 unresolved",
            "",
            f"- unresolved handle 数: {s3_unresolved}",
            "",
            "## 明示: 未実行",
            "",
            "- report / deep / curation は本キャンペーンでは**未実行**。",
            "- 終点は roster / rejected / hold / parked の status 遷移のみ。",
            "",
        ]
    )
    return "\n".join(lines)


def record_empty_phase2_wave(
    run_id: str,
    wave: int,
    state: dict,
    constants: dict,
) -> dict:
    """When phase2 prep yields 0 batches, record a dry wave and update state."""
    wdir = campaign_lib.wave_dir(run_id, wave)
    os.makedirs(wdir, exist_ok=True)
    net_new = net_new_enqueued_from_wave(wdir)
    stats: dict[str, Any] = {
        "judged_count": 0,
        "new_roster_count": 0,
        "new_roster_ids": [],
        "pass": 0,
        "reject": 0,
        "hold": 0,
        "reject_count": 0,
        "hold_count": 0,
        "net_new_enqueued": net_new,
        "wave": wave,
        "phase": "phase2",
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "verdict_files": 0,
        "empty_prep": True,
    }
    stats["dry"] = campaign_lib.is_wave_dry(stats, constants)
    campaign_lib.write_wave_stats(run_id, wave, stats)
    state["wave"] = wave
    state["phase"] = "phase2"
    state["auditions_p2"] = int(state.get("auditions_p2") or 0)
    state["waves"] = int(state.get("waves") or 0) + 1
    dry_flags = list(state.get("dry_flags") or [])
    dry_flags.append(bool(stats["dry"]))
    state["dry_flags"] = dry_flags
    _save_state(run_id, state)
    campaign_lib.append_run_event(
        run_id,
        {
            "type": "empty_phase2_wave",
            "at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "net_new_enqueued": net_new,
            "dry": stats["dry"],
        },
    )
    return stats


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

    Phase flag (for run loop phase2 reuse):
      --phase phase1|phase2  (default phase1). phase1_done is only auto-set
      when phase is phase1.
    """
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    phase = getattr(args, "phase", None) or "phase1"
    if phase not in ("phase1", "phase2"):
        print(f"error: phase must be phase1 or phase2, got {phase!r}", file=sys.stderr)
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
        fetch_workers = int(getattr(args, "fetch_workers", None) or 1)
        print(
            f"fetch: --status candidate --out {transcripts_dir} "
            f"--workers {fetch_workers}"
        )
        fetch_rc = call_fetch_transcripts(
            transcripts_dir, status="candidate", workers=fetch_workers
        )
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
    state["phase"] = phase
    # phase1_done only when nothing left to judge. Missing transcripts after a
    # partial/rate-limited fetch are NOT done — candidates still need re-fetch.
    if phase == "phase1":
        if with_tx:
            state["phase1_done"] = False
        else:
            conn = db.connect()
            db.init_db(conn)
            try:
                still_video = list_status_with_video(conn, "candidate")
            finally:
                conn.close()
            # Done only if no candidate with a representative video remains,
            # or all such targets were explicitly parked (opt-in).
            state["phase1_done"] = len(still_video) == 0
    _save_state(run_id, state)

    event_type = "phase1_prep" if phase == "phase1" else "phase2_prep"
    campaign_lib.append_run_event(
        run_id,
        {
            "type": event_type,
            "at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "phase": phase,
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


def cmd_inject(args) -> int:
    """Phase 2 entry: S1 roster re-sample + S2 concept search + S3 x-pulse resolve.

    Runs once per campaign (sets inject_done). Does not audition.
    Prefer after phase1_done; standalone use is allowed with a warning.

    --dry-run: skip real subprocess (unit tests mock run_script either way).
    """
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    state = _load_state(run_id)
    if state.get("inject_done"):
        print(f"inject: already done for {run_id}; no-op")
        return 0
    if not state.get("phase1_done"):
        print(
            "warn: inject is Phase 2 entry; phase1_done is false "
            "(run continues only after inventory drain)",
            file=sys.stderr,
        )

    constants = campaign_lib.load_constants(run_id)
    repeat = int(
        constants.get("REPEAT_RESAMPLE") or campaign_lib.DEFAULTS["REPEAT_RESAMPLE"]
    )
    concept_limit = int(
        constants.get("CONCEPT_LIMIT") or campaign_lib.DEFAULTS["CONCEPT_LIMIT"]
    )
    search_window = str(
        constants.get("SEARCH_WINDOW") or campaign_lib.DEFAULTS["SEARCH_WINDOW"]
    )
    max_fetches = getattr(args, "max_fetches", None)
    dry_run = bool(getattr(args, "dry_run", False))
    handles_path = os.path.expanduser(
        getattr(args, "handles", None) or DEFAULT_XPULSE_HANDLES
    )

    inject_dir = os.path.join(root, "inject")
    os.makedirs(inject_dir, exist_ok=True)
    xpulse_out = os.path.join(inject_dir, "xpulse-candidates.json")

    conn = db.connect()
    db.init_db(conn)
    try:
        before = candidate_count(conn)
    finally:
        conn.close()

    # S1: roster hubs related re-sample (hop 1)
    s1_cmd = [
        sys.executable,
        VEINS_PY,
        "--from-roster",
        "--repeat",
        str(repeat),
        "--max-hop",
        "1",
    ]
    if max_fetches is not None:
        s1_cmd.extend(["--max-fetches", str(int(max_fetches))])
    print(f"inject S1: {' '.join(s1_cmd)}")
    s1 = run_script(s1_cmd, dry_run=dry_run)
    if s1["returncode"] != 0:
        print(
            f"warn: S1 veins.py exit {s1['returncode']}: {(s1.get('stderr') or '')[:400]}",
            file=sys.stderr,
        )

    conn = db.connect()
    db.init_db(conn)
    try:
        after_s1 = candidate_count(conn)
    finally:
        conn.close()

    # S2: concept search inject
    s2_cmd = [
        sys.executable,
        SEARCH_PY,
        "--from-concepts",
        str(concept_limit),
        "--window",
        search_window,
    ]
    print(f"inject S2: {' '.join(s2_cmd)}")
    s2 = run_script(s2_cmd, dry_run=dry_run)
    if s2["returncode"] != 0:
        print(
            f"warn: S2 search.py exit {s2['returncode']}: {(s2.get('stderr') or '')[:400]}",
            file=sys.stderr,
        )

    conn = db.connect()
    db.init_db(conn)
    try:
        after_s2 = candidate_count(conn)
    finally:
        conn.close()

    # S3: x-pulse handles → YT candidates (--out required). Parallel by default.
    s3_workers = int(getattr(args, "xpulse_workers", None) or 8)
    s3_cmd = [
        sys.executable,
        RESOLVE_XPULSE_PY,
        "--handles",
        handles_path,
        "--out",
        xpulse_out,
        "--apply",
        "--workers",
        str(max(1, s3_workers)),
    ]
    if getattr(args, "xpulse_limit", None) is not None:
        s3_cmd.extend(["--limit", str(int(args.xpulse_limit))])
    print(f"inject S3: {' '.join(s3_cmd)}")
    s3 = run_script(s3_cmd, dry_run=dry_run)
    if s3["returncode"] != 0:
        print(
            f"warn: S3 resolve_xpulse_yt.py exit {s3['returncode']}: "
            f"{(s3.get('stderr') or '')[:400]}",
            file=sys.stderr,
        )

    unresolved_path = os.path.join(inject_dir, "unresolved.json")
    s3_unresolved = 0
    if os.path.isfile(unresolved_path):
        try:
            unresolved = campaign_lib.read_json(unresolved_path)
            if isinstance(unresolved, list):
                s3_unresolved = len(unresolved)
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    conn = db.connect()
    db.init_db(conn)
    try:
        after = candidate_count(conn)
    finally:
        conn.close()

    net_new = max(0, after - before)
    stats: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "candidate_before": before,
        "candidate_after": after,
        "net_new_enqueued": net_new,
        "s1": {
            "cmd": s1["cmd"],
            "returncode": s1["returncode"],
            "repeat": repeat,
            "max_hop": 1,
            "max_fetches": max_fetches,
            "candidate_delta": after_s1 - before,
        },
        "s2": {
            "cmd": s2["cmd"],
            "returncode": s2["returncode"],
            "concept_limit": concept_limit,
            "window": search_window,
            "candidate_delta": after_s2 - after_s1,
        },
        "s3": {
            "cmd": s3["cmd"],
            "returncode": s3["returncode"],
            "handles": handles_path,
            "out": xpulse_out,
            "unresolved_count": s3_unresolved,
            "candidate_delta": after - after_s2,
        },
        "s3_unresolved_count": s3_unresolved,
        "dry_run": dry_run,
        "note": (
            "inject is Phase 2 entry after phase1_done; does not audition. "
            "net_new_enqueued is candidate count delta (approx)."
        ),
    }
    stats_path = os.path.join(inject_dir, "stats.json")
    campaign_lib.write_json(stats_path, stats)

    # Side enqueued fragment for apply-wave merge if a wave reuses inject enqueue.
    # Primary home is inject/stats.json; wave enqueued is written by expand.
    state = _load_state(run_id)
    state["inject_done"] = True
    state["phase"] = "phase2"
    _save_state(run_id, state)

    campaign_lib.append_run_event(
        run_id,
        {
            "type": "inject",
            "at": datetime.now(timezone.utc).isoformat(),
            "net_new_enqueued": net_new,
            "s3_unresolved": s3_unresolved,
            "dry_run": dry_run,
        },
    )
    print(
        f"inject done: net_new_enqueued={net_new} s3_unresolved={s3_unresolved} "
        f"→ {stats_path}"
    )
    return 0


def cmd_expand(args) -> int:
    """Expand from new roster hubs (hop 1 related re-sample).

    Seeds: latest_video_id preferred, else representative_video_id.
    Writes wave-NNN/enqueued.json with net_new_enqueued for apply-wave merge.
    Empty new_roster_ids → no-op with net_new_enqueued=0.
    """
    run_id = args.run_id
    wave = int(args.wave)
    if wave < 1:
        print("error: --wave must be >= 1", file=sys.stderr)
        return 2

    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    constants = campaign_lib.load_constants(run_id)
    repeat = int(
        constants.get("REPEAT_RESAMPLE") or campaign_lib.DEFAULTS["REPEAT_RESAMPLE"]
    )
    dry_run = bool(getattr(args, "dry_run", False))
    ids_file = getattr(args, "new_roster_ids_file", None)

    new_ids = load_new_roster_ids(run_id, wave, ids_file=ids_file)
    wdir = campaign_lib.wave_dir(run_id, wave)
    os.makedirs(wdir, exist_ok=True)

    if not new_ids:
        enq = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "new_roster_ids": [],
            "seed_video_ids": [],
            "net_new_enqueued": 0,
            "count": 0,
            "channel_ids": [],
            "note": "empty new_roster_ids; expand no-op",
        }
        enq_path = os.path.join(wdir, "enqueued.json")
        campaign_lib.write_json(enq_path, enq)
        print(f"expand: no-op (empty new_roster_ids) → {enq_path}")
        return 0

    conn = db.connect()
    db.init_db(conn)
    try:
        before = candidate_count(conn)
        seeds = resolve_seed_video_ids(conn, new_ids)
    finally:
        conn.close()

    if not seeds:
        enq = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "new_roster_ids": new_ids,
            "seed_video_ids": [],
            "net_new_enqueued": 0,
            "count": 0,
            "channel_ids": [],
            "note": "no seed videos resolved for new_roster_ids",
        }
        enq_path = os.path.join(wdir, "enqueued.json")
        campaign_lib.write_json(enq_path, enq)
        print(f"expand: no seeds for {len(new_ids)} id(s) → {enq_path}")
        return 0

    results: list[dict] = []
    for chunk in campaign_lib.chunked(seeds, SEED_CHUNK):
        cmd = [sys.executable, VEINS_PY]
        for vid in chunk:
            # Use --seed= so ids starting with '-' are not parsed as flags.
            cmd.append(f"--seed={vid}")
        cmd.extend(["--max-hop", "1", "--repeat", str(repeat)])
        print(f"expand: {' '.join(cmd)}")
        r = run_script(cmd, dry_run=dry_run)
        results.append(r)
        if r["returncode"] != 0:
            print(
                f"warn: expand veins.py exit {r['returncode']}: "
                f"{(r.get('stderr') or '')[:400]}",
                file=sys.stderr,
            )

    conn = db.connect()
    db.init_db(conn)
    try:
        after = candidate_count(conn)
    finally:
        conn.close()

    net_new = max(0, after - before)
    enq = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "wave": wave,
        "new_roster_ids": new_ids,
        "seed_video_ids": seeds,
        "net_new_enqueued": net_new,
        "count": net_new,
        "candidate_before": before,
        "candidate_after": after,
        "repeat": repeat,
        "max_hop": 1,
        "dry_run": dry_run,
        "invocations": len(results),
        "returncodes": [r["returncode"] for r in results],
    }
    enq_path = os.path.join(wdir, "enqueued.json")
    campaign_lib.write_json(enq_path, enq)

    campaign_lib.append_run_event(
        run_id,
        {
            "type": "expand",
            "at": datetime.now(timezone.utc).isoformat(),
            "wave": wave,
            "new_roster_ids": len(new_ids),
            "seeds": len(seeds),
            "net_new_enqueued": net_new,
            "dry_run": dry_run,
        },
    )
    print(f"expand: seeds={len(seeds)} net_new_enqueued={net_new} → {enq_path}")
    return 0


def cmd_report(args) -> int:
    """Phase 3: write Japanese REPORT.md under the campaign run root."""
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    state = _load_state(run_id)
    snap_path = os.path.join(root, "snapshot.json")
    snapshot = campaign_lib.read_json(snap_path) if os.path.isfile(snap_path) else None

    conn = db.connect()
    db.init_db(conn)
    try:
        end_counts = db.status_counts(conn)
        start_roster: set[str] = set()
        if snapshot:
            ids = (snapshot.get("ids") or {}).get("roster") or []
            start_roster = set(ids)
        regressed = campaign_lib.roster_regression(start_roster, conn)
    finally:
        conn.close()

    inject_stats = None
    inject_path = os.path.join(root, "inject", "stats.json")
    if os.path.isfile(inject_path):
        try:
            inject_stats = campaign_lib.read_json(inject_path)
        except (OSError, json.JSONDecodeError, ValueError):
            inject_stats = None

    wave_stats = list_wave_stats(run_id)
    body = build_report_markdown(
        run_id,
        state,
        snapshot,
        end_counts,
        wave_stats,
        inject_stats,
        regressed,
    )
    report_path = os.path.join(root, "REPORT.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(body)
        if not body.endswith("\n"):
            f.write("\n")

    campaign_lib.append_run_event(
        run_id,
        {
            "type": "report",
            "at": datetime.now(timezone.utc).isoformat(),
            "stop_reason": state.get("stop_reason"),
            "path": report_path,
        },
    )
    print(report_path)
    return 0


def _prep_args(
    run_id: str,
    wave: int,
    *,
    phase: str,
    skip_fetch: bool,
    skip_requeue: bool,
    park_nosub: bool,
    template: str | None,
):
    return type(
        "PrepArgs",
        (),
        {
            "run_id": run_id,
            "wave": wave,
            "phase": phase,
            "skip_fetch": skip_fetch,
            "skip_requeue": skip_requeue,
            "park_nosub": park_nosub,
            "template": template,
        },
    )()


def cmd_run(args) -> int:
    """State-machine loop: phase1 drain → inject once → phase2 until stop → report.

    Deterministic steps only. When batches need sonnet audition, exits 2 with
    AUDITION_NEEDED line. External orchestrator writes verdicts, runs
    apply-wave, then re-invokes run to resume from state.json.
    """
    run_id = args.run_id
    root = campaign_lib.campaign_root(run_id)
    if not os.path.isdir(root):
        print(f"error: campaign root missing: {root}", file=sys.stderr)
        return 2

    max_p1 = int(getattr(args, "max_phase1_waves", None) or 50)
    skip_fetch = bool(getattr(args, "skip_fetch", False))
    skip_requeue = bool(getattr(args, "skip_requeue", False))
    # Default False: same safety as phase1-prep. Parking after a mid-queue
    # 429 would permanently park untried candidates as no_captions_campaign.
    park_nosub = bool(getattr(args, "park_nosub", False))
    dry_scripts = bool(getattr(args, "dry_scripts", False))
    template = getattr(args, "template", None)

    # Guard against unbounded empty-wave loops inside one invocation.
    for _step in range(max_p1 + int(campaign_lib.DEFAULTS["MAX_WAVES"]) + 5):
        state = _load_state(run_id)
        constants = campaign_lib.load_constants(run_id)

        if state.get("stop_reason"):
            return cmd_report(
                type("R", (), {"run_id": run_id})()
            )

        wave = int(state.get("wave") or 0)
        awaiting = wave_awaiting_audition(run_id, wave) if wave >= 1 else 0
        if awaiting > 0:
            print_audition_needed(run_id, wave, awaiting)
            return EXIT_AUDITION_NEEDED

        # ---- Phase 1 ----
        if not state.get("phase1_done"):
            next_wave = wave + 1
            if next_wave > max_p1:
                print(
                    f"warn: max-phase1-waves={max_p1} reached; forcing phase1_done",
                    file=sys.stderr,
                )
                state["phase1_done"] = True
                _save_state(run_id, state)
                continue

            prep = _prep_args(
                run_id,
                next_wave,
                phase="phase1",
                skip_fetch=skip_fetch,
                skip_requeue=skip_requeue,
                park_nosub=park_nosub,
                template=template,
            )
            rc = cmd_phase1_prep(prep)
            if rc != 0:
                return rc
            state = _load_state(run_id)
            w = int(state.get("wave") or next_wave)
            n_batches = count_batch_json_files(campaign_lib.wave_dir(run_id, w))
            if n_batches > 0:
                print_audition_needed(run_id, w, n_batches)
                return EXIT_AUDITION_NEEDED
            # 0 batches → phase1_done should be set; loop to inject
            continue

        # ---- Inject once ----
        if not state.get("inject_done"):
            inj = type(
                "Inj",
                (),
                {
                    "run_id": run_id,
                    "dry_run": dry_scripts,
                    "max_fetches": getattr(args, "max_fetches", None),
                    "handles": getattr(args, "handles", None),
                    "xpulse_limit": getattr(args, "xpulse_limit", None),
                },
            )()
            rc = cmd_inject(inj)
            if rc != 0:
                return rc
            continue

        # ---- Phase 2 stop checks (after at least one applied wave updates flags) ----
        reason = campaign_lib.safety_stop(state, constants)
        if reason:
            state["stop_reason"] = reason
            _save_state(run_id, state)
            print(f"stop: {reason}")
            return cmd_report(type("R", (), {"run_id": run_id})())
        if campaign_lib.is_dry_stop(list(state.get("dry_flags") or []), constants):
            state["stop_reason"] = "dry"
            _save_state(run_id, state)
            print("stop: dry")
            return cmd_report(type("R", (), {"run_id": run_id})())

        # ---- Expand (skip on first phase2 wave: waves==0 post-inject) ----
        next_wave = int(state.get("wave") or 0) + 1
        p2_waves_done = int(state.get("waves") or 0)
        if p2_waves_done > 0:
            exp = type(
                "Exp",
                (),
                {
                    "run_id": run_id,
                    "wave": next_wave,
                    "new_roster_ids_file": None,
                    "dry_run": dry_scripts,
                },
            )()
            rc = cmd_expand(exp)
            if rc != 0:
                return rc

        # ---- Phase 2 prep ----
        prep = _prep_args(
            run_id,
            next_wave,
            phase="phase2",
            skip_fetch=skip_fetch,
            skip_requeue=skip_requeue,
            park_nosub=park_nosub,
            template=template,
        )
        rc = cmd_phase1_prep(prep)
        if rc != 0:
            return rc
        state = _load_state(run_id)
        w = int(state.get("wave") or next_wave)
        n_batches = count_batch_json_files(campaign_lib.wave_dir(run_id, w))
        if n_batches > 0:
            print_audition_needed(run_id, w, n_batches)
            return EXIT_AUDITION_NEEDED

        # Empty phase2 prep: record dry wave and re-check stop conditions.
        record_empty_phase2_wave(run_id, w, state, constants)
        continue

    print("error: run loop step budget exhausted", file=sys.stderr)
    return 1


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
        "--phase",
        default="phase1",
        choices=("phase1", "phase2"),
        help="phase label written to state (default phase1)",
    )
    prep_ap.add_argument(
        "--skip-fetch",
        action="store_true",
        help="do not run fetch_transcripts.py (tests / offline)",
    )
    prep_ap.add_argument(
        "--fetch-workers",
        type=int,
        default=1,
        help="parallel yt-dlp workers for transcript fetch (default 1; try 4)",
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

    inj_ap = sub.add_parser(
        "inject",
        help="Phase 2 entry once: S1 veins + S2 search + S3 x-pulse (no audition)",
    )
    inj_ap.add_argument("--run-id", required=True, help="campaign run id")
    inj_ap.add_argument(
        "--dry-run",
        action="store_true",
        help="do not spawn S1/S2/S3 subprocesses (tests)",
    )
    inj_ap.add_argument(
        "--max-fetches",
        type=int,
        default=None,
        help="optional veins.py --max-fetches for S1",
    )
    inj_ap.add_argument(
        "--handles",
        default=None,
        help="x-pulse handles.txt path (default: ~/research/x-pulse/roster/handles.txt)",
    )
    inj_ap.add_argument(
        "--xpulse-limit",
        type=int,
        default=None,
        help="pass --limit N to resolve_xpulse_yt.py",
    )
    inj_ap.add_argument(
        "--xpulse-workers",
        type=int,
        default=8,
        help="parallel workers for S3 resolve_xpulse_yt (default 8)",
    )

    exp_ap = sub.add_parser(
        "expand",
        help="Hop-1 related expand from new_roster_ids into wave enqueued.json",
    )
    exp_ap.add_argument("--run-id", required=True, help="campaign run id")
    exp_ap.add_argument("--wave", type=int, required=True, help="target wave number")
    exp_ap.add_argument(
        "--new-roster-ids-file",
        default=None,
        dest="new_roster_ids_file",
        help="JSON list or {new_roster_ids:[...]} (default: prior wave stats)",
    )
    exp_ap.add_argument(
        "--dry-run",
        action="store_true",
        help="do not spawn veins.py (tests)",
    )

    run_ap = sub.add_parser(
        "run",
        help="Resume state machine: phase1 → inject → phase2 → report; exit 2 if AUDITION_NEEDED",
    )
    run_ap.add_argument("--run-id", required=True, help="campaign run id")
    run_ap.add_argument(
        "--max-phase1-waves",
        type=int,
        default=50,
        help="safety cap on phase1 prep waves (default 50)",
    )
    run_ap.add_argument(
        "--skip-fetch",
        action="store_true",
        help="prep without fetch_transcripts (tests)",
    )
    run_ap.add_argument(
        "--skip-requeue",
        action="store_true",
        help="prep without requeue (tests)",
    )
    run_ap.add_argument(
        "--park-nosub",
        action="store_true",
        help="park nosub after prep (default: off; safe under partial 429 fetch)",
    )
    run_ap.add_argument(
        "--dry-scripts",
        action="store_true",
        help="inject/expand without real S1/S2/S3/veins subprocesses",
    )
    run_ap.add_argument(
        "--template",
        default=None,
        help="audition prompt template path",
    )
    run_ap.add_argument(
        "--handles",
        default=None,
        help="x-pulse handles path for inject",
    )
    run_ap.add_argument(
        "--xpulse-limit",
        type=int,
        default=None,
        help="inject S3 --limit",
    )
    run_ap.add_argument(
        "--max-fetches",
        type=int,
        default=None,
        help="inject S1 --max-fetches",
    )

    rep_ap = sub.add_parser(
        "report",
        help="Write Japanese REPORT.md from state + wave stats + snapshot",
    )
    rep_ap.add_argument("--run-id", required=True, help="campaign run id")

    args = ap.parse_args()

    # run: park_nosub is opt-in via --park-nosub (default False)
    if args.command == "run":
        args.park_nosub = bool(getattr(args, "park_nosub", False))

    if args.command == "init":
        return cmd_init(args)
    if args.command == "phase1-prep":
        return cmd_phase1_prep(args)
    if args.command == "write-batches":
        return cmd_write_batches(args)
    if args.command == "apply-wave":
        return cmd_apply_wave(args)
    if args.command == "inject":
        return cmd_inject(args)
    if args.command == "expand":
        return cmd_expand(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "report":
        return cmd_report(args)
    ap.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
