#!/usr/bin/env python3
"""
audition.py -- Phase 2 ledger writer for the veins skill.

Applies audition verdicts (already decided by an opus judge reading a
channel's representative-video transcript -- see _dev/audition-rubric.md)
to the channel state in veins.db (via db.py).

This file does NOT judge. It does not fetch transcripts, does not call any
model, and does not read titles/stars/views to form an opinion. It is
purely a ledger: given a list of {channel_id, verdict, ...} records, it
sets each channel's status to roster (pass), rejected (reject), or hold
(hold); on a re-observation (the channel is already in that status) it
preserves first_seen and appends to re_observed instead of overwriting.
A channel that a verdict names but that is not yet in the db is inserted.
Self-contained stdlib-only Python 3 (sqlite3 via db.py).

State moved from the JSON ledgers to veins.db in Phase 2; the JSON files
remain on disk as a stale backup and are neither read nor written here.
Writes are batched into a single transaction and committed once (atomic).
"""
import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

VALID_VERDICTS = ("pass", "reject", "hold")

# verdict -> target channels.status
VERDICT_STATUS = {"pass": "roster", "reject": "rejected", "hold": "hold"}


# ---------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------

def load_verdicts(path):
    """Load and shape-check the verdict file. Returns a list on success.
    Returns None (caller exits nonzero) only when the file itself cannot
    be read or parsed as a JSON list -- per-entry problems are handled by
    the caller, one entry at a time, without aborting the whole run."""
    if not os.path.exists(path):
        print(f"ERROR: verdict file not found: {path}")
        return None
    try:
        with open(path, "r") as f:
            data = json.load(f)
    except Exception as e:
        print(f"ERROR: could not parse {path} as JSON: {e}")
        return None
    if not isinstance(data, list):
        print(f"ERROR: {path} must contain a JSON list of verdict entries, got {type(data).__name__}")
        return None
    return data


def route_verdict(conn, channel_id, target_status, entry, why, today):
    """Set channel_id's status to target_status in the db.

    Mirrors the JSON dedup_merge: if the channel is already in target_status
    (a re-observation) its first_seen and other fields are preserved and a
    {date, why} is appended to re_observed. Otherwise the channel row is
    inserted or replaced with a fresh record (first_seen=today), matching the
    per-status JSON record shape. decided_date is set to today either way (a
    db-only field; JSON never carried it). Returns "re_observed" or "new".

    --- EVIDENCE: dedup-with-first-seen-preserved / pass-reject-hold routing
    """
    cur_status = db.get_status(conn, channel_id)
    if cur_status == target_status:
        db.append_re_observed(conn, channel_id, today, why, decided_date=today)
        return "re_observed"

    name = entry.get("name")
    if target_status == "roster":
        # roster record: name, handle, first_seen, why
        db.upsert_channel(
            conn, channel_id, status="roster",
            name=name, handle=entry.get("handle"),
            first_seen=today, decided_date=today, why=why,
        )
    elif target_status == "rejected":
        # rejected record: name, reason(->why), first_seen (no handle)
        db.upsert_channel(
            conn, channel_id, status="rejected",
            name=name, first_seen=today, decided_date=today, why=why,
        )
    else:  # hold
        # hold record: name, why, first_seen, representative_video_id
        db.upsert_channel(
            conn, channel_id, status="hold",
            name=name, first_seen=today, decided_date=today, why=why,
            representative_video_id=entry.get("representative_video_id"),
        )
    return "new"


def apply_verdicts(verdict_path):
    verdicts = load_verdicts(verdict_path)
    if verdicts is None:
        return 1

    conn = db.connect()
    db.init_db(conn)
    today = date.today().isoformat()

    n_pass = n_reject = n_hold = 0
    n_resolved = 0  # channels whose status was set/updated this run

    try:
        for i, entry in enumerate(verdicts):
            if not isinstance(entry, dict):
                print(f"ERROR: verdict entry {i} is not an object -- skipped")
                continue
            channel_id = entry.get("channel_id")
            verdict = entry.get("verdict")
            if not channel_id:
                print(f"ERROR: verdict entry {i} has no channel_id -- skipped")
                continue
            if verdict not in VALID_VERDICTS:
                print(f"ERROR: verdict entry {i} (channel_id={channel_id}) has unknown verdict {verdict!r} -- skipped")
                continue

            why = entry.get("why")

            # --- EVIDENCE: reject-is-permanent guard -----------------------
            # rejected is permanent per spec; a later pass/hold verdict for
            # an already-rejected channel must not silently un-reject it.
            if verdict != "reject" and db.get_status(conn, channel_id) == "rejected":
                print(f"WARN: entry {i} channel_id={channel_id} is already permanently rejected -- {verdict} verdict ignored")
                continue

            # --- EVIDENCE: pass/reject/hold routing -------------------------
            route_verdict(conn, channel_id, VERDICT_STATUS[verdict], entry, why, today)
            if verdict == "pass":
                n_pass += 1
            elif verdict == "reject":
                n_reject += 1
            else:
                n_hold += 1
            n_resolved += 1

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # Candidate removal is now implicit: a candidate whose status was changed
    # above is no longer status='candidate', so it drops out of the pending
    # queue without a separate delete step.
    print(f"{n_pass} passed, {n_reject} rejected, {n_hold} held, {n_resolved} resolved (removed from candidates)")
    return 0


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def status():
    conn = db.connect()
    db.init_db(conn)
    try:
        counts = db.status_counts(conn)
    finally:
        conn.close()
    print(f"candidates pending: {counts['candidate']}")
    print(f"roster size: {counts['roster']}")
    print(f"rejected size: {counts['rejected']}")
    print(f"hold size: {counts['hold']}")
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="veins Phase 2 audition ledger writer")
    sub = ap.add_subparsers(dest="command", required=True)

    apply_ap = sub.add_parser("apply", help="apply a verdict.json to the ledgers")
    apply_ap.add_argument("verdict_path", help="path to a verdict JSON file (list of entries)")

    sub.add_parser("status", help="print ledger counts")

    args = ap.parse_args()

    if args.command == "apply":
        sys.exit(apply_verdicts(args.verdict_path))
    elif args.command == "status":
        sys.exit(status())


if __name__ == "__main__":
    main()
