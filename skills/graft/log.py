#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""graft radar ログ管理 ── 標準の台帳 + 被薦テスト。stdlib only.

radar ログ = ~/.claude/graft-lib/radar/log.jsonl(1行1 entry・追記)。
成功の観測(2026-07-14): 他人が X を薦めてきた時、X が既にこのログに、その日付より
前で載っている状態。被薦が驚きでなくなる = 遅れていない。recall がそのテスト。

entry の形:
  {"logged": "2026-07-14", "url": "...", "title": "...", "source": "arxiv:cs.AI",
   "why": "設計的重要性を1-2行", "merit": "high|mid|hold", "status": "new|adopted"}

遅延台帳 = 同ディレクトリの late.jsonl。graft の外の経路で重要物を後追いで
知った事象を1行ずつ貯め、「どのレーンなら最速で拾えたか」の集計で源の穴を
数字にする。レーン追加はこの台帳の証拠からだけ行う。

使い方:
  python3 log.py add notes.json     # merit 判定済み entry を合流(url で dedup・再観測は日付追記)
  python3 log.py recall <語>        # 被薦テスト: 語で radar ログを引き、載っていれば日付を出す
  python3 log.py digest [--days N]  # 直近ログ(既定 30日)
  python3 log.py late <名> --via <知った経路> [--url U] [--public YYYY-MM-DD]
                   [--earliest <レーン|none>] [--note ...]   # 出遅れ事象を記録
  python3 log.py late               # 遅延台帳と源の穴の集計
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

LIB = os.path.expanduser("~/.claude/graft-lib/radar")
LOG = os.path.join(LIB, "log.jsonl")
LATE = os.path.join(LIB, "late.jsonl")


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
        print(f"被薦テスト『{query}』: ログに無し ── これは遅れ(源の穴)。")
        print("  遅延台帳へ記録: python3 log.py late <名> --via <知った経路> "
              "--public <公開日> --earliest <レーン|none>")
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


def read_late():
    if not os.path.exists(LATE):
        return []
    out = []
    for line in open(LATE):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def cmd_late_add(args):
    entry = {"logged": today(), "name": args.name, "via": args.via,
             "earliest": args.earliest}
    if args.url:
        entry["url"] = args.url
    if args.public:
        try:
            public = datetime.strptime(args.public, "%Y-%m-%d")
            entry["public"] = args.public
            entry["lag_days"] = max(
                0, (datetime.strptime(today(), "%Y-%m-%d") - public).days)
        except ValueError:
            print(f"--public は YYYY-MM-DD 形式: {args.public!r}", file=sys.stderr)
            return 1
    if args.note:
        entry["note"] = args.note
    os.makedirs(LIB, exist_ok=True)
    with open(LATE, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    lag = f"{entry['lag_days']}日遅れ" if "lag_days" in entry else "遅れ日数不明"
    print(f"遅延台帳: 記録した ── {args.name}({lag}・最速レーン={args.earliest})")
    return 0


def cmd_late_digest():
    entries = read_late()
    if not entries:
        print("遅延台帳: 空 ── 記録された出遅れ事象なし。")
        return
    print(f"遅延台帳: {len(entries)} 件")
    for e in sorted(entries, key=lambda e: e.get("logged", "")):
        lag = f"{e['lag_days']}日遅れ" if "lag_days" in e else "遅れ日数不明"
        print(f"  {e.get('logged')}  {e.get('name','')[:60]}  ({lag})")
        print(f"           知った経路: {e.get('via','?')} / 最速レーン: {e.get('earliest','?')}")
    holes = {}
    for e in entries:
        lane = e.get("earliest", "?")
        holes[lane] = holes.get(lane, 0) + 1
    print("源の穴の集計(最速レーン別) ── レーン追加はこの証拠からだけ:")
    for lane, count in sorted(holes.items(), key=lambda kv: -kv[1]):
        print(f"  {lane}: {count} 件")
    if holes.get("none"):
        print("  ※ none が積み上がる = 既存源の増量では埋まらない。新レーンの発明が要る信号。")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("path")
    r = sub.add_parser("recall"); r.add_argument("query")
    d = sub.add_parser("digest"); d.add_argument("--days", type=int, default=30)
    late = sub.add_parser("late")
    late.add_argument("name", nargs="?")
    late.add_argument("--url")
    late.add_argument("--via", help="実際に知った経路(例: 被薦・X で見た・記事)")
    late.add_argument("--public", help="公開/発表日 YYYY-MM-DD")
    late.add_argument("--earliest", default="none",
                      help="最速で拾えたはずの既存レーン(arxiv/github-new/release/watchlist:<名>)、無ければ none")
    late.add_argument("--note")
    args = ap.parse_args()
    if args.cmd == "add":
        cmd_add(args.path)
    elif args.cmd == "recall":
        sys.exit(cmd_recall(args.query))
    elif args.cmd == "digest":
        cmd_digest(args.days)
    elif args.cmd == "late":
        if args.name is None:
            cmd_late_digest()
        elif not args.via:
            print("記録には --via <知った経路> が要る。", file=sys.stderr)
            sys.exit(2)
        else:
            sys.exit(cmd_late_add(args))


if __name__ == "__main__":
    main()
