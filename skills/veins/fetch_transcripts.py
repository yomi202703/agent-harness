#!/usr/bin/env python3
"""veins bulk transcript fetch -- the script tier of the pipeline.

Transcript fetching belongs to the script tier, not to the audition agents.
When each sonnet judge fetched its own batch, concurrency was set by the number
of agents in flight (19 at one point), which walks straight into YouTube's
subtitle rate budget: HTTP 429 / "Sign in to confirm you're not a bot".

Here the fetch is sequential and throttled, so the rate is a property of the
pipeline rather than of how wide main happened to fan out. Judges then read
local files and never touch the network. Measured: ~3.3s/video, zero 429.

  python3 fetch_transcripts.py --status candidate --out <dir>
  python3 fetch_transcripts.py --video <id>... --out <dir>

Already-fetched non-empty files are skipped, so a re-run resumes.
"""
import argparse
import json
import os
import subprocess
import sys

import db

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO_PY = os.path.join(HERE, "video.py")


def fetch_one(video_id, out_path, lang):
    """Returns 'ok' | 'nosub' | 'blocked'."""
    r = subprocess.run(
        [sys.executable, VIDEO_PY, f"https://www.youtube.com/watch?v={video_id}",
         out_path, "--lang", lang],
        capture_output=True, text=True, timeout=400,
    )
    if r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
        return "ok"
    blob = (r.stdout or "") + (r.stderr or "")
    return "blocked" if ("429" in blob or "not a bot" in blob.lower()) else "nosub"


def targets_from_status(status):
    conn = db.connect()
    out = []
    for cid, row in db.channels_with_status(conn, status).items():
        vid = dict(row).get("representative_video_id")
        if vid:
            out.append((cid, vid))
    return out


def langs_from_screen(path):
    """{video_id: lang} from a screen.py run.

    screen.py reads defaultAudioLanguage from the Data API, i.e. the language
    actually SPOKEN. Requesting that language is what stops yt-dlp handing back
    a machine-translated track: asking a Spanish video for `en` returns
    YouTube's auto-translated English subtitles, which read as fluent and are
    silently wrong on every proper noun. That failure corrupted 35 of 100
    judgements before it was caught.
    """
    if not path or not os.path.exists(path):
        return {}
    out = {}
    for r in json.load(open(path, encoding="utf-8")):
        lang = r.get("audio_language")
        if r.get("video_id") and lang:
            # en-GB / zh-Hant etc: keep the base tag, yt-dlp matches it loosely
            out[r["video_id"]] = lang.split("-")[0]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", help="fetch for all channels with this status")
    ap.add_argument("--video", action="append", default=[],
                    help="explicit video id (repeatable); named tx-<id>.txt")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--lang", default="en,ja",
                    help="fallback subtitle language preference, in order "
                         "(default en,ja); overridden per-video by --from-screen")
    ap.add_argument("--from-screen", metavar="PATH",
                    help="screen-input.json from screen.py; uses each video's "
                         "real spoken language instead of the --lang guess")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    targets = targets_from_status(args.status) if args.status else []
    targets += [(v, v) for v in args.video]
    if not targets:
        print("no targets")
        return

    per_video = langs_from_screen(args.from_screen)
    if per_video:
        print(f"per-video languages from screen: {len(per_video)}")
    tally = {"ok": 0, "nosub": 0, "blocked": 0, "cached": 0}
    for i, (key, vid) in enumerate(targets, 1):
        out_path = os.path.join(args.out, f"tx-{key}.txt")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            tally["cached"] += 1
            continue
        lang = per_video.get(vid, args.lang)
        res = fetch_one(vid, out_path, lang)
        tally[res] += 1
        print(f"[{i}/{len(targets)}] {res:7s} {vid} [{lang}]", flush=True)
        if res == "blocked":
            # The budget is shared across the whole run, so one 429 means the
            # next call is likely to hit it too. Stop rather than burn the
            # remaining targets into false 'no captions' results.
            print("rate limited -- stopping. re-run later to resume "
                  "(fetched files are kept).")
            break

    print(f"\nok={tally['ok']} nosub={tally['nosub']} "
          f"blocked={tally['blocked']} cached={tally['cached']}")


if __name__ == "__main__":
    main()
