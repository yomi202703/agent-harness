#!/usr/bin/env python3
"""veins metadata screen -- the cheap gate-1 pre-filter, ahead of transcript fetch.

Why. Of 177 rejects in the 2026-07-19 run, the large majority failed gate 1
(domain), not gate 2 (mechanism) -- football, movie trailers, TV news, aviation
documentaries. Every one of those had a transcript fetched and read first.
The description is enough to make that call, and it is far cheaper to get.

Measured on 24 labelled channels (12 roster / 12 rejected), judged blind from
description text alone with a deliberately conservative "keep unless sure":

  full description (~1-2.7k chars)  42% of transcript fetches avoided, 0 good videos lost
  150-char search snippet           33% avoided, but 1 good video lost

So this uses the FULL description, which needs the Data API: videos.list is
1 quota unit for up to 50 video ids, against a 10,000 unit/day free quota.
(The related-video graph has no API equivalent -- relatedToVideoId was removed
2023-08-07 -- but descriptions do, which is why the API earns its place here
and nowhere else.)

Two further fields, both verified against known cases rather than assumed:

  defaultAudioLanguage  RELIABLE and load-bearing. Verified: ja-native channels
                        report ja, Computerphile en-GB, a captionless ambient
                        channel None. This is what prevents the language bug
                        that corrupted 35 of 100 judgements in the first run --
                        fetch_transcripts can now ask for the ORIGINAL audio
                        language instead of guessing en and silently receiving
                        a machine-translated track.

  contentDetails.caption UNRELIABLE, deliberately unused. It reports whether
                        the uploader supplied a caption file, not whether
                        auto-generated ASR captions exist. Verified false on
                        three videos whose transcripts we had already
                        successfully fetched. It cannot predict transcript
                        availability; do not reintroduce it as a filter.

This module only FETCHES metadata and records it. The keep/drop judgement is a
sonnet agent's, reading the description against gate 1 of the rubric -- never a
keyword match, and never the channel name or any popularity signal.

  export YOUTUBE_API_KEY=...
  python3 screen.py --status candidate --out <dir>
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

import db

API = "https://www.googleapis.com/youtube/v3/videos"
BATCH = 50  # videos.list accepts up to 50 ids for the same 1 quota unit


def fetch_metadata(video_ids, api_key):
    """Return {video_id: {...}} for up to BATCH ids. One quota unit per call."""
    out = {}
    for i in range(0, len(video_ids), BATCH):
        chunk = video_ids[i:i + BATCH]
        url = f"{API}?" + urllib.parse.urlencode({
            "part": "snippet,contentDetails",
            "id": ",".join(chunk),
            "key": api_key,
        })
        try:
            raw = urllib.request.urlopen(url, timeout=30).read()
            data = json.loads(raw)
        except Exception as e:
            print(f"WARN: videos.list failed for batch {i // BATCH + 1}: {e}")
            continue
        if "error" in data:
            print(f"ERROR: {data['error'].get('message', '')[:200]}")
            return out
        for item in data.get("items", []):
            s = item.get("snippet", {})
            out[item["id"]] = {
                "video_id": item["id"],
                "channel": s.get("channelTitle"),
                "title": s.get("title"),
                "description": s.get("description", ""),
                # The original spoken language. fetch_transcripts should request
                # THIS, not a guessed en -- see module docstring.
                "audio_language": s.get("defaultAudioLanguage") or s.get("defaultLanguage"),
            }
        print(f"  batch {i // BATCH + 1}: {len(chunk)} ids -> {len(data.get('items', []))} items "
              f"(1 quota unit)", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description="veins metadata screen (pre-transcript)")
    ap.add_argument("--status", default="candidate", help="channel status to screen (default candidate)")
    ap.add_argument("--out", required=True, help="output directory for the screening set")
    ap.add_argument("--api-key-env", default="YOUTUBE_API_KEY")
    args = ap.parse_args()

    api_key = os.environ.get(args.api_key_env)
    if not api_key:
        sys.exit(f"{args.api_key_env} is not set in this shell. "
                 f"It lives in ~/.zshrc, which non-interactive shells do not read; "
                 f"run via `zsh -ic '...'` or export it first.")

    conn = db.connect()
    targets = {}
    for cid, row in db.channels_with_status(conn, args.status).items():
        vid = dict(row).get("representative_video_id")
        if vid:
            targets[vid] = cid
    if not targets:
        print(f"no channels with status={args.status} carry a representative video")
        return

    print(f"screening {len(targets)} videos "
          f"({(len(targets) + BATCH - 1) // BATCH} quota unit(s))")
    meta = fetch_metadata(list(targets), api_key)

    os.makedirs(args.out, exist_ok=True)
    rows = []
    for vid, cid in targets.items():
        m = meta.get(vid)
        if not m:
            # No metadata is not evidence of being off-domain: keep it, and let
            # the transcript decide. Mirrors the rubric's hold-not-reject rule.
            rows.append({"channel_id": cid, "video_id": vid, "description": "",
                         "audio_language": None, "note": "metadata unavailable -- do not drop on this"})
            continue
        rows.append({"channel_id": cid, **m})
    path = os.path.join(args.out, "screen-input.json")
    json.dump(rows, open(path, "w"), ensure_ascii=False, indent=1)

    langs = {}
    for r in rows:
        langs[r.get("audio_language")] = langs.get(r.get("audio_language"), 0) + 1
    print(f"\nwrote {len(rows)} rows -> {path}")
    print(f"missing metadata: {sum(1 for r in rows if not r.get('description'))}")
    print(f"audio languages: {dict(sorted(langs.items(), key=lambda kv: -kv[1]))}")
    print("\nNext: a sonnet agent judges gate 1 from `description` only "
          "(conservative: drop only when confident), then fetch transcripts "
          "for the survivors using each row's audio_language.")


if __name__ == "__main__":
    main()
