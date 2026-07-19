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

    Every path -- roster, rejected and hold alike -- records what the judge
    actually looked at: representative_video_id (which video was watched),
    observed_format (what kind of video it was) and novelty_note (prior art,
    if any was named). Previously only the hold path kept the video id, a
    leftover of the pre-db JSON record shapes; that dropped the evidence
    behind exactly the verdicts that are permanent, leaving a rejection with
    no way to check afterwards what it was judged on.

    --- EVIDENCE: dedup-with-first-seen-preserved / pass-reject-hold routing
    """
    cur_status = db.get_status(conn, channel_id)
    if cur_status == target_status:
        db.append_re_observed(conn, channel_id, today, why, decided_date=today)
        return "re_observed"

    name = entry.get("name")
    # --- EVIDENCE: judge-observation record kept on all three paths --------
    record = dict(
        representative_video_id=entry.get("representative_video_id"),
        observed_format=entry.get("observed_format"),
        novelty_note=entry.get("novelty_note"),
    )
    # The three paths differ only in status, and in roster alone carrying a
    # handle; everything else -- name, first_seen, decided_date, why, and the
    # shared observation record -- is identical across them.
    if target_status == "roster":
        db.upsert_channel(
            conn, channel_id, status="roster",
            name=name, handle=entry.get("handle"),
            first_seen=today, decided_date=today, why=why,
            **record,
        )
    elif target_status == "rejected":
        db.upsert_channel(
            conn, channel_id, status="rejected",
            name=name, first_seen=today, decided_date=today, why=why,
            **record,
        )
    else:  # hold
        db.upsert_channel(
            conn, channel_id, status="hold",
            name=name, first_seen=today, decided_date=today, why=why,
            **record,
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
# unreject
# ---------------------------------------------------------------------------

def unreject(channel_ids):
    """Return explicitly-named rejected channels to `candidate`, filing the
    rejection being overturned into re_observed first.

    This is the deliberate human door for when the RULE changed (a rubric
    revision makes a past rejection wrong), not a way around the
    reject-is-permanent guard in apply_verdicts. That guard stays exactly as
    it is: a verdict file can never un-reject a channel by itself, because a
    judge re-encountering a channel must not quietly overturn a standing
    decision. Reopening is a separate, explicit, per-id act -- which is why
    it lives in its own subcommand and names every id on the command line.

    Only channels currently in `rejected` are touched; anything else is
    reported and left alone.

    Each reopened channel is left honestly undecided: the old rejection's
    {date, why} is appended to re_observed (dated by its own decided_date
    when known, marked as reopened), and only then are the row's why and
    decided_date cleared. The overturned rejection is moved into history,
    never dropped -- losing the grounds of a rejection is the exact defect
    this whole change set exists to close, and an override is precisely the
    moment that history becomes worth having. Clearing the live fields is
    what makes the row stop claiming a current verdict it no longer holds.

    --- EVIDENCE: unreject moves only rejected channels back to candidate
    """
    conn = db.connect()
    db.init_db(conn)
    today = date.today().isoformat()
    n_reopened = 0
    try:
        for channel_id in channel_ids:
            row = db.get_channel(conn, channel_id)
            if row is None:
                print(f"SKIP: {channel_id} is not in the ledger -- nothing to unreject")
                continue
            # screened-out is reopenable here too: it was decided from a
            # description alone, so it is even weaker than a rejection and
            # has more reason to be revisited.
            if row["status"] not in ("rejected", "screened-out"):
                print(f"SKIP: {channel_id} is {row['status']}, "
                      f"not rejected/screened-out -- left untouched")
                continue

            # File the rejection we are overturning into re_observed before
            # clearing it. Date it by the rejection's own decided_date so the
            # history entry says when the call was made, not when it was
            # undone; today's date is carried in the why text instead.
            old_why = row["why"]
            old_date = row["decided_date"] or row["first_seen"] or today
            db.append_re_observed(
                conn, channel_id, old_date,
                f"rejected: {old_why} [reopened {today}: rule change]",
            )
            db.reset_to_candidate(conn, channel_id)
            print(f"UNREJECTED: {channel_id} rejected -> candidate (rejection filed to re_observed)")
            n_reopened += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"{n_reopened} of {len(channel_ids)} reopened as candidates")
    return 0


# ---------------------------------------------------------------------------
# park / requeue
# ---------------------------------------------------------------------------

def park(channel_ids, reason):
    """Move explicitly-named channels to the terminal status `parked`:
    out of every loop (digest hold list, re-audition, candidate queue), kept
    in the ledger so a future crawl recognizes and skips them.

    parked is for channels that structurally cannot supply judgment material
    (e.g. no captions, so no transcript, and titles are never judged). It is
    not a verdict: nothing was concluded about quality, we just stop spending
    on them. Like unreject, this is an explicit per-id act -- the old status
    and why are filed into re_observed before the row takes the park reason,
    so the history of what was observed survives.
    """
    conn = db.connect()
    db.init_db(conn)
    today = date.today().isoformat()
    n_parked = 0
    try:
        for channel_id in channel_ids:
            row = db.get_channel(conn, channel_id)
            if row is None:
                print(f"SKIP: {channel_id} is not in the ledger -- nothing to park")
                continue
            if row["status"] == "parked":
                print(f"SKIP: {channel_id} is already parked")
                continue
            old_date = row["decided_date"] or row["first_seen"] or today
            if row["why"]:
                db.append_re_observed(
                    conn, channel_id, old_date,
                    f"{row['status']}: {row['why']} [parked {today}]",
                )
            db.set_status(conn, channel_id, "parked", decided_date=today,
                          why=f"parked: {reason}")
            print(f"PARKED: {channel_id} {row['status']} -> parked")
            n_parked += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"{n_parked} of {len(channel_ids)} parked")
    return 0


def screen_apply(path):
    """Apply a metadata-screen verdict file: {"channel_id", "screen", "why"}.

    The screen judges gate 1 from the DESCRIPTION only, before any transcript
    exists. That is much weaker evidence than a transcript, so a drop lands in
    `screened-out`, never `rejected`: reject is permanent and is reserved for
    a judgement made on the primary source. `screened-out` keeps the channel
    out of the pending queue (so it is not re-screened and re-billed every
    run) while remaining reopenable via `unreject`.

    Entries with screen == "keep" are intentionally no-ops: they stay
    `candidate` and flow on to transcript fetch and the real audition.
    """
    with open(path, encoding="utf-8") as f:
        entries = json.load(f)
    conn = db.connect()
    db.init_db(conn)
    today = date.today().isoformat()
    n_drop = n_keep = n_skip = 0
    try:
        for e in entries:
            channel_id = e.get("channel_id")
            if not channel_id:
                continue
            if e.get("screen") != "drop":
                n_keep += 1
                continue
            row = db.get_channel(conn, channel_id)
            if row is None:
                print(f"SKIP: {channel_id} not in ledger")
                n_skip += 1
                continue
            if row["status"] != "candidate":
                # Never let a cheap screen overturn a decision already made on
                # stronger evidence (roster/rejected/hold all outrank it).
                print(f"SKIP: {channel_id} is {row['status']}, not candidate")
                n_skip += 1
                continue
            db.set_status(conn, channel_id, "screened-out", decided_date=today,
                          why=f"screened-out (description-only gate 1): {e.get('why', '')}")
            n_drop += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"{n_drop} screened-out, {n_keep} kept as candidate, {n_skip} skipped")
    return 0


def requeue(channel_ids):
    """Return explicitly-named hold channels to `candidate` so the next
    normal audition judges them alongside everything else -- the fold that
    replaced the separate hold re-audition ceremony (plan curation-page,
    2026-07-17). Only hold rows are touched; the hold verdict's why is filed
    into re_observed first, mirroring unreject."""
    conn = db.connect()
    db.init_db(conn)
    today = date.today().isoformat()
    n_requeued = 0
    try:
        for channel_id in channel_ids:
            row = db.get_channel(conn, channel_id)
            if row is None:
                print(f"SKIP: {channel_id} is not in the ledger -- nothing to requeue")
                continue
            if row["status"] != "hold":
                print(f"SKIP: {channel_id} is {row['status']}, not hold -- left untouched")
                continue
            old_date = row["decided_date"] or row["first_seen"] or today
            if row["why"]:
                db.append_re_observed(
                    conn, channel_id, old_date,
                    f"hold: {row['why']} [requeued {today}]",
                )
            db.reset_to_candidate(conn, channel_id)
            print(f"REQUEUED: {channel_id} hold -> candidate")
            n_requeued += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"{n_requeued} of {len(channel_ids)} requeued as candidates")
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
    print(f"parked size: {counts['parked']}")
    print(f"screened-out size: {counts['screened-out']}")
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

    screen_ap = sub.add_parser(
        "screen-apply",
        help="apply a metadata-screen verdict file (drops -> screened-out)")
    screen_ap.add_argument("path", help="screen verdict JSON")

    # A subcommand, not a top-level option: as an option with nargs="+" it
    # greedily swallows a following subcommand, so `--unreject UCaaa apply
    # verdict.json` takes "apply" and the path as channel ids, skips them,
    # applies nothing, and still exits 0. Reporting success having done
    # nothing is the worst failure available here.
    unreject_ap = sub.add_parser(
        "unreject",
        help="return the named rejected channels to candidate (explicit human "
             "override for when the rubric changed; does not weaken the "
             "reject-is-permanent guard on `apply`)",
    )
    unreject_ap.add_argument(
        "channel_ids", nargs="+", metavar="CHANNEL_ID",
        help="channel id(s) to reopen; non-rejected ids are reported and skipped",
    )

    park_ap = sub.add_parser(
        "park",
        help="move the named channels to the terminal status `parked` (no "
             "judgment material available; not a verdict, just stop spending)",
    )
    park_ap.add_argument(
        "channel_ids", nargs="+", metavar="CHANNEL_ID",
        help="channel id(s) to park; already-parked ids are reported and skipped",
    )
    park_ap.add_argument(
        "--reason", default="no judgment material (caption-less)",
        help="short reason stored as the row's why (default: caption-less)",
    )

    requeue_ap = sub.add_parser(
        "requeue",
        help="return the named hold channels to candidate so the next normal "
             "audition judges them (replaces the hold re-audition ceremony)",
    )
    requeue_ap.add_argument(
        "channel_ids", nargs="+", metavar="CHANNEL_ID",
        help="channel id(s) to requeue; non-hold ids are reported and skipped",
    )

    args = ap.parse_args()

    if args.command == "apply":
        sys.exit(apply_verdicts(args.verdict_path))
    elif args.command == "screen-apply":
        return screen_apply(args.path)
    elif args.command == "status":
        sys.exit(status())
    elif args.command == "unreject":
        sys.exit(unreject(args.channel_ids))
    elif args.command == "park":
        sys.exit(park(args.channel_ids, args.reason))
    elif args.command == "requeue":
        sys.exit(requeue(args.channel_ids))


if __name__ == "__main__":
    main()
