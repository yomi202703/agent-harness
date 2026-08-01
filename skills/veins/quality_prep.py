# skills/veins/quality_prep.py
"""Build quality-judge batches + resolve campaign transcript paths.

Does not call an LLM and does not write channel_quality (that is quality_apply).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import db

HERE = Path(__file__).resolve().parent
DEFAULT_LIB_ROOT = Path(os.path.expanduser("~/.claude/veins-lib"))
RUBRIC_REL = "_dev/quality-rubric.md"
RUBRIC_PATH = HERE / RUBRIC_REL
DEFAULT_BATCH_SIZE = 12

PROMPT_BAN = (
    "Do not use subscriber counts or popularity. "
    "Do not emit reject status. "
    "Output JSON array only."
)


def _nonempty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _resolve_campaign_roots(
    *,
    campaign_root: Path | str | None = None,
    campaign_roots: list[Path | str] | None = None,
    lib_root: Path | str | None = None,
    run_id: str | None = None,
) -> list[Path]:
    """Collect campaign run directories to search for transcripts."""
    roots: list[Path] = []
    if campaign_roots:
        roots.extend(Path(p) for p in campaign_roots)
    if campaign_root is not None:
        roots.append(Path(campaign_root))
    if run_id:
        base = Path(lib_root) if lib_root is not None else DEFAULT_LIB_ROOT
        roots.append(base / "campaign" / run_id)
    elif lib_root is not None and not roots:
        camp = Path(lib_root) / "campaign"
        if camp.is_dir():
            roots.extend(sorted(p for p in camp.iterdir() if p.is_dir()))
    # de-dupe preserving order
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        key = str(r.resolve()) if r.exists() else str(r)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def find_transcript(
    channel_id: str,
    video_id: str,
    *,
    campaign_root: Path | str | None = None,
    campaign_roots: list[Path | str] | None = None,
    lib_root: Path | str | None = None,
    run_id: str | None = None,
) -> Path | None:
    """Locate a non-empty transcript for channel/video under campaign waves.

    Search order (exact):
    1. wave-*/transcripts/tx-<channel_id>.txt if exists and non-empty
    2. any wave-*/transcripts/*<video_id>* under the campaign run
    3. None
    """
    roots = _resolve_campaign_roots(
        campaign_root=campaign_root,
        campaign_roots=campaign_roots,
        lib_root=lib_root,
        run_id=run_id,
    )
    # Pass 1: channel file
    for root in roots:
        if not root.is_dir():
            continue
        for wave in sorted(root.glob("wave-*")):
            candidate = wave / "transcripts" / f"tx-{channel_id}.txt"
            if _nonempty_file(candidate):
                return candidate
    # Pass 2: video_id glob
    if video_id:
        for root in roots:
            if not root.is_dir():
                continue
            for wave in sorted(root.glob("wave-*")):
                tx_dir = wave / "transcripts"
                if not tx_dir.is_dir():
                    continue
                matches = sorted(
                    p
                    for p in tx_dir.glob(f"*{video_id}*")
                    if _nonempty_file(p)
                )
                if matches:
                    return matches[0]
    return None


def list_roster_targets(conn) -> list[dict]:
    """Roster channels with a non-empty representative_video_id.

    Each item: {channel_id, name, handle, video_id}.
    """
    out: list[dict] = []
    for cid, row in db.channels_with_status(conn, "roster").items():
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


def list_roster_no_rep_video(conn) -> list[dict]:
    """Roster channels missing representative_video_id.

    Each item: {channel_id, name, handle, video_id: None}.
    """
    out: list[dict] = []
    for cid, row in db.channels_with_status(conn, "roster").items():
        d = dict(row)
        vid = d.get("representative_video_id")
        if vid:
            continue
        out.append(
            {
                "channel_id": cid,
                "name": d.get("name"),
                "handle": d.get("handle"),
                "video_id": None,
            }
        )
    return out


def build_batches(
    targets: list[dict], *, batch_size: int = DEFAULT_BATCH_SIZE
) -> list[list[dict]]:
    """Split targets into batches of batch_size (default 12)."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if not targets:
        return []
    return [
        targets[i : i + batch_size] for i in range(0, len(targets), batch_size)
    ]


def _render_prompt(batch_items: list[dict], batch_json_path: Path, verdict_path: Path) -> str:
    rubric = RUBRIC_PATH if RUBRIC_PATH.is_file() else HERE / RUBRIC_REL
    lines = [
        "# veins quality judge worker",
        "",
        f"Read the quality rubric at: `{rubric}`",
        f"(relative from skill root: `{RUBRIC_REL}`).",
        "",
        "## Rules",
        f"- {PROMPT_BAN}",
        "- Primary evidence = the transcript file for each channel.",
        "- Never apply the ledger. Write verdicts only.",
        f"- Write the verdict JSON array to: `{verdict_path}`",
        "",
        "## Batch",
        f"Batch file: `{batch_json_path}`",
        "",
        "For each item with has_transcript true:",
        "1. Read transcript_path.",
        "2. Apply origin + mechanism_density from the rubric.",
        "3. Emit: channel_id, origin, origin_why, mechanism_density,",
        "   evidence_video_id (from video_id), has_transcript true.",
        "",
        "Items in this batch:",
    ]
    for it in batch_items:
        lines.append(
            f"- {it['channel_id']} video={it.get('video_id')} "
            f"tx={it.get('transcript_path')}"
        )
    lines.append("")
    lines.append(PROMPT_BAN)
    lines.append("")
    return "\n".join(lines)


def prepare_quality_run(
    out_dir: Path | str,
    *,
    conn=None,
    db_path: str | None = None,
    lib_root: Path | str | None = None,
    run_id: str | None = None,
    campaign_root: Path | str | None = None,
    limit: int | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict:
    """List roster targets, resolve transcripts, write batches + auto-no-tx.

    Returns stats dict.
    """
    # Without an explicit campaign_root, always resolve via lib so CLI with
    # neither --run-id nor --campaign-root still scans campaign/* runs.
    if campaign_root is None and lib_root is None:
        lib_root = DEFAULT_LIB_ROOT

    out = Path(out_dir)
    batches_dir = out / "batches"
    verdicts_dir = out / "verdicts"
    batches_dir.mkdir(parents=True, exist_ok=True)
    verdicts_dir.mkdir(parents=True, exist_ok=True)

    own_conn = conn is None
    if own_conn:
        conn = db.connect(db_path) if db_path else db.connect()
        db.init_db(conn)
    try:
        targets = list_roster_targets(conn)
        no_rep = list_roster_no_rep_video(conn)
    finally:
        if own_conn:
            conn.close()

    if limit is not None and limit > 0:
        targets = targets[:limit]

    with_tx: list[dict] = []
    no_tx: list[dict] = []
    for t in targets:
        path = find_transcript(
            t["channel_id"],
            t["video_id"],
            campaign_root=campaign_root,
            lib_root=lib_root,
            run_id=run_id,
        )
        item = dict(t)
        if path is not None:
            item["transcript_path"] = str(path)
            item["has_transcript"] = True
            with_tx.append(item)
        else:
            item["transcript_path"] = None
            item["has_transcript"] = False
            no_tx.append(item)

    # auto stub verdicts for apply without LLM (no-transcript channels)
    stubs = [
        {
            "channel_id": t["channel_id"],
            "origin": "unclear",
            "origin_why": "no transcript available at quality prep",
            "mechanism_density": "low",
            "evidence_video_id": t.get("video_id"),
            "has_transcript": False,
        }
        for t in no_tx
    ]
    auto_path = out / "auto-no-tx.json"
    auto_path.write_text(
        json.dumps(stubs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # apply-ready stubs for roster rows with no representative_video_id
    no_rep_stubs = [
        {
            "channel_id": t["channel_id"],
            "origin": "unclear",
            "origin_why": "no representative_video_id at quality prep",
            "mechanism_density": "low",
            "evidence_video_id": None,
            "has_transcript": False,
        }
        for t in no_rep
    ]
    skipped_path = out / "skipped-no-rep-video.json"
    skipped_path.write_text(
        json.dumps(no_rep_stubs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    batches = build_batches(with_tx, batch_size=batch_size)
    written: list[str] = []
    for i, chunk in enumerate(batches, start=1):
        stem = f"batch-{i:02d}"
        json_path = batches_dir / f"{stem}.json"
        prompt_path = batches_dir / f"{stem}.prompt.md"
        verdict_path = verdicts_dir / f"{stem}.json"
        json_path.write_text(
            json.dumps(chunk, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        prompt_path.write_text(
            _render_prompt(chunk, json_path, verdict_path),
            encoding="utf-8",
        )
        written.append(str(json_path))

    stats = {
        "targets": len(targets),
        "with_transcript": len(with_tx),
        "no_transcript": len(no_tx),
        "no_rep_video": len(no_rep),
        "batches": len(batches),
        "out_dir": str(out),
    }
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Prep quality-judge batches (transcript resolve + batch files)"
    )
    ap.add_argument(
        "--out-dir",
        required=True,
        help="output directory (batches/, auto-no-tx.json, skipped-no-rep-video.json, verdicts/)",
    )
    ap.add_argument(
        "--run-id",
        default=None,
        help="campaign run id under lib/campaign/<run-id>/",
    )
    ap.add_argument(
        "--lib-root",
        default=None,
        help=f"veins-lib root (default: {DEFAULT_LIB_ROOT})",
    )
    ap.add_argument(
        "--campaign-root",
        default=None,
        help="direct path to a campaign run directory (overrides run-id layout)",
    )
    ap.add_argument(
        "--limit",
        type=int,
        default=0,
        help="cap roster targets (0 = all)",
    )
    ap.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"channels per batch (default {DEFAULT_BATCH_SIZE})",
    )
    ap.add_argument(
        "--db",
        dest="db_path",
        default=None,
        help="optional path to veins.db",
    )
    args = ap.parse_args(argv)

    limit = args.limit if args.limit and args.limit > 0 else None
    stats = prepare_quality_run(
        args.out_dir,
        db_path=args.db_path,
        lib_root=args.lib_root,
        run_id=args.run_id,
        campaign_root=args.campaign_root,
        limit=limit,
        batch_size=args.batch_size,
    )
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
