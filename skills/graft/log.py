#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""graft radar ログ管理 ── 標準の台帳 + 被薦テスト。stdlib only.

radar ログ = ~/.claude/graft-lib/radar/log.jsonl(1行1 entry・追記)。
成功の観測(2026-07-14): 他人が X を薦めてきた時、X が既にこのログに、その日付より
前で載っている状態。被薦が驚きでなくなる = 遅れていない。recall がそのテスト。

entry の形:
  {"logged": "2026-07-14", "url": "...", "title": "...", "source": "arxiv:cs.AI",
   "why": "設計的重要性を1-2行", "merit": "high|mid|hold", "status": "new|adopted"}

使い方:
  python3 log.py add notes.json     # merit 判定済み entry を合流(url で dedup・再観測は日付追記)
  python3 log.py recall <語>        # 被薦テスト: 語で radar ログを引き、載っていれば日付を出す
  python3 log.py digest [--days N]  # 直近ログ(既定 30日)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

LIB = os.path.expanduser("~/.claude/graft-lib/radar")
LOG = os.path.join(LIB, "log.jsonl")


def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def read_log():
    if not os.path.exists(LOG):
        return []
    out = []
    for line in open(LOG):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def write_log(entries):
    os.makedirs(LIB, exist_ok=True)
    with open(LOG, "w") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def cmd_add(path):
    notes = json.load(open(path))
    incoming = notes.get("entries", notes if isinstance(notes, list) else [])
    log = read_log()
    by_url = {e["url"]: e for e in log}
    added, reobserved = 0, 0
    for e in incoming:
        url = e.get("url")
        if not url:
            continue
        e.setdefault("logged", today())
        e.setdefault("status", "new")
        if url in by_url:
            prev = by_url[url]
            if e.get("verified"):
                # 段2b(一次資料)の確定 ── 要旨判定を上書きする(初出日付は保持)
                prev["merit"] = e.get("merit", prev.get("merit"))
                prev["why"] = e.get("why", prev.get("why"))
                prev["verified"] = True
                if e.get("verdict"):
                    prev["verdict"] = e["verdict"]
            # 既出は初出日付を保持し、再観測を1行足す(捨てない)
            seen = prev.setdefault("reobserved", [])
            seen.append(e["logged"])
            reobserved += 1
        else:
            by_url[url] = e
            log.append(e)
            added += 1
    write_log(log)
    print(f"radar ログ: +{added} 新規 / {reobserved} 再観測 / 計 {len(log)} 件")


def cmd_recall(query):
    q = query.lower()
    log = read_log()
    hits = [e for e in log
            if q in (e.get("title", "") + " " + e.get("url", "") + " "
                     + e.get("why", "")).lower()]
    if not hits:
        print(f"被薦テスト『{query}』: ログに無し ── これは遅れ(源の穴)。次段で源を足す。")
        return 1
    print(f"被薦テスト『{query}』: {len(hits)} 件が既にログ済み(遅れていない)")
    for e in sorted(hits, key=lambda e: e.get("logged", "")):
        extra = f"  再観測 {len(e['reobserved'])}回" if e.get("reobserved") else ""
        print(f"  {e.get('logged')}  [{e.get('merit','?')}] {e.get('title','')[:80]}{extra}")
        print(f"           {e.get('url')}")
    return 0


def cmd_digest(days):
    from datetime import timedelta
    cut = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    log = [e for e in read_log() if e.get("logged", "") >= cut]
    print(f"radar ログ 直近{days}日: {len(log)} 件")
    for e in sorted(log, key=lambda e: e.get("logged", ""), reverse=True):
        print(f"  {e.get('logged')}  [{e.get('merit','?')}] {e.get('title','')[:80]}")
        if e.get("why"):
            print(f"           why: {e['why'][:100]}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("path")
    r = sub.add_parser("recall"); r.add_argument("query")
    d = sub.add_parser("digest"); d.add_argument("--days", type=int, default=30)
    args = ap.parse_args()
    if args.cmd == "add":
        cmd_add(args.path)
    elif args.cmd == "recall":
        sys.exit(cmd_recall(args.query))
    elif args.cmd == "digest":
        cmd_digest(args.days)


if __name__ == "__main__":
    main()
