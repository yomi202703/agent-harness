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
            # 字幕エンドポイントの rate budget は狭い。並列で叩くと 429
            # (Sign in to confirm you're not a bot)が出るので、自前で間隔を空け
            # 429 はリトライで抜ける。回避ではなく行儀の問題。
            subprocess.run(
                ["yt-dlp", "--skip-download", auto, "--sub-lang", langs,
                 "--sub-format", "vtt", "--sleep-requests", "1",
                 "--retries", "3", "--retry-sleep", "5",
                 "-o", tmpl, url],
                capture_output=True, timeout=300)
            vtts = [f for f in os.listdir(d) if f.endswith(".vtt")]
            if vtts:
                # yt-dlp は --sub-lang の全マッチを書き出す(en,ja なら sub.en.vtt と
                # sub.ja.vtt の両方)。listdir 順に取ると英語動画の日本語自動翻訳字幕を
                # 掴みうるので、--lang に書かれた優先順で選ぶ。
                pick = next(
                    (f for lang in langs.split(",")
                     for f in vtts if f.endswith(f".{lang.strip()}.vtt")),
                    sorted(vtts)[0],
                )
                raw = open(os.path.join(d, pick), encoding="utf-8", errors="replace").read()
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
