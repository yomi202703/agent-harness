#!/usr/bin/env python3
"""veins bulk transcript fetch -- the script tier of the pipeline.

Transcript fetching belongs to the script tier, not to the audition agents.
When each sonnet judge fetched its own batch, concurrency was set by the number
of agents in flight (19 at one point), which walks straight into YouTube's
subtitle rate budget: HTTP 429 / "Sign in to confirm you're not a bot".

Default remains sequential. --workers N (campaign may pass 3-4) fans out
bounded parallelism; on first 429 the pool stops and remaining untried
targets are left for a later resume (cached files are kept).

  python3 fetch_transcripts.py --status candidate --out <dir>
  python3 fetch_transcripts.py --status candidate --out <dir> --workers 4
  python3 fetch_transcripts.py --video <id>... --out <dir>

Already-fetched non-empty files are skipped, so a re-run resumes.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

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
    ap.add_argument(
        "--workers", type=int, default=1,
        help="parallel yt-dlp workers (default 1; campaign may use 3-4). "
             "On first 429 the run stops; re-run resumes from cache.",
    )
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

    workers = max(1, int(args.workers or 1))
    print(f"workers={workers} targets={len(targets)}", flush=True)

    tally = {"ok": 0, "nosub": 0, "blocked": 0, "cached": 0}
    lock = threading.Lock()
    stop = threading.Event()
    done = 0
    total = len(targets)

    # Pre-scan cache so progress numbers stay honest under parallelism
    work = []
    for key, vid in targets:
        out_path = os.path.join(args.out, f"tx-{key}.txt")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            tally["cached"] += 1
            done += 1
            print(f"[{done}/{total}] cached  {vid}", flush=True)
        else:
            work.append((key, vid, out_path))

    def _job(item):
        if stop.is_set():
            return None
        key, vid, out_path = item
        lang = per_video.get(vid, args.lang)
        res = fetch_one(vid, out_path, lang)
        return key, vid, lang, res

    if workers == 1:
        for key, vid, out_path in work:
            if stop.is_set():
                break
            lang = per_video.get(vid, args.lang)
            res = fetch_one(vid, out_path, lang)
            tally[res] += 1
            done += 1
            print(f"[{done}/{total}] {res:7s} {vid} [{lang}]", flush=True)
            if res == "blocked":
                print("rate limited -- stopping. re-run later to resume "
                      "(fetched files are kept).")
                stop.set()
                break
    else:
        # Feed the pool gradually so a mid-run 429 does not leave a huge
        # in-flight storm of doomed yt-dlp processes.
        work_iter = iter(work)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = set()
            for _ in range(min(workers, len(work))):
                try:
                    item = next(work_iter)
                except StopIteration:
                    break
                futs.add(pool.submit(_job, item))
            while futs:
                finished, futs = wait(futs, return_when=FIRST_COMPLETED)
                for fut in finished:
                    result = fut.result()
                    if result is None:
                        continue
                    key, vid, lang, res = result
                    with lock:
                        tally[res] += 1
                        done += 1
                        n = done
                        print(
                            f"[{n}/{total}] {res:7s} {vid} [{lang}]",
                            flush=True,
                        )
                        if res == "blocked" and not stop.is_set():
                            print(
                                "rate limited -- stopping. re-run later to "
                                "resume (fetched files are kept).",
                                flush=True,
                            )
                            stop.set()
                    if not stop.is_set():
                        try:
                            item = next(work_iter)
                        except StopIteration:
                            item = None
                        if item is not None:
                            futs.add(pool.submit(_job, item))

    print(f"\nok={tally['ok']} nosub={tally['nosub']} "
          f"blocked={tally['blocked']} cached={tally['cached']}")


if __name__ == "__main__":
    main()
