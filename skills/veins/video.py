#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""veins video -> transcript. Fetches a YouTube video's subtitles as plain
text so the audition and ingest tiers can read the transcript as the primary
source instead of watching. veins-owned (originally shared with graft's video
lane, now a standalone copy so veins runs no graft code).

Subtitles are fetched via yt-dlp (a reliable scriptable path): manual subs
first, then auto subs. Dependency-free unauthenticated scraping is not used --
YouTube blocks it and it is unstable.

Dependency: yt-dlp (brew install yt-dlp). If absent, it prints how to install
and exits.

Usage:
  python3 video.py <youtube-url> [outfile] [--lang en,ja]
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile


def has_ytdlp():
    return subprocess.call(["which", "yt-dlp"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL) == 0


def vtt_to_text(vtt):
    out, prev = [], None
    for line in vtt.splitlines():
        line = line.strip()
        if (not line or line == "WEBVTT" or "-->" in line
                or line.startswith(("Kind:", "Language:", "NOTE"))
                or re.match(r"^\d+$", line)):
            continue
        line = re.sub(r"<[^>]+>", "", line)  # inline tag 除去
        line = re.sub(r"\s+", " ", line).strip()
        if line and line != prev:  # 自動字幕の rolling 重複を潰す
            out.append(line)
            prev = line
    return "\n".join(out)


def fetch_transcript(url, langs):
    if not has_ytdlp():
        return None, "yt-dlp が無い。`brew install yt-dlp` で入れる(または /antigravity で手動起こし)。"
    with tempfile.TemporaryDirectory() as d:
        tmpl = os.path.join(d, "sub.%(ext)s")
        for auto in ("--write-sub", "--write-auto-sub"):  # 手動字幕を先に
            subprocess.run(
                ["yt-dlp", "--skip-download", auto, "--sub-lang", langs,
                 "--sub-format", "vtt", "-o", tmpl, url],
                capture_output=True, timeout=120)
            vtts = [f for f in os.listdir(d) if f.endswith(".vtt")]
            if vtts:
                raw = open(os.path.join(d, vtts[0]), encoding="utf-8", errors="replace").read()
                return vtt_to_text(raw), None
    return None, "字幕が見つからない(字幕無効の動画か lang 不一致)。--lang を変えるか /antigravity で起こす。"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("outfile", nargs="?")
    ap.add_argument("--lang", default="en,ja")
    args = ap.parse_args()

    txt, err = fetch_transcript(args.url, args.lang)
    if txt is None:
        print(err, file=sys.stderr)
        sys.exit(1)
    if args.outfile:
        open(args.outfile, "w").write(txt)
        print(f"{len(txt)} 文字 → {args.outfile}")
    else:
        sys.stdout.write(txt)


if __name__ == "__main__":
    main()
