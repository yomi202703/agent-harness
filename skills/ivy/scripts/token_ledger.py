#!/usr/bin/env python3
# ivy token-ledger ── 「どの作業単位で token を使ったか」の帰属台帳(owner 要望 2026-07-08)。
# 設計思想: token_report.py(scripts/)は Claude Code の JSONL から「実測総量」を出す(受動・全体)。
# こちらは能動・作業単位 ── 何をやった時にいくら使ったかを人が後で読める帰属を残す。
# 今後の app 開発にも転用できるよう、器(serve/workbench)とは独立した単機能 CLI+append-only JSONL に切る。
#
# 台帳 = ivy/.ivy/token-ledger.jsonl(append-only・1行1イベント)。フィールド:
#   ts(ISO8601) / label(作業単位・"/" で階層) / tokens(概算 output token) / source / detail
#
# 使い方:
#   token_ledger.py add   --label "夜間yolo/ADE/実装" --tokens 12000 [--source main] [--detail "..."]
#   token_ledger.py report                       # label 前置きで集計(木)+ 総計
#   token_ledger.py report --since 2026-07-08     # 日付フィルタ
import json, os, argparse

LEDGER = os.path.expanduser("~/.claude/skills/ivy/.ivy/token-ledger.jsonl")

def add(a):
    rec = {"ts": a.ts, "label": a.label, "tokens": int(a.tokens), "source": a.source, "detail": a.detail}
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"logged {a.tokens} tok → {a.label}")

def read(since=None):
    rows = []
    if not os.path.isfile(LEDGER):
        return rows
    for line in open(LEDGER, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if since and r.get("ts", "") < since:
            continue
        rows.append(r)
    return rows

def report(a):
    rows = read(a.since)
    if not rows:
        print("(台帳は空)")
        return
    # label を "/" で階層集計
    tree = {}
    total = 0
    for r in rows:
        tok = int(r.get("tokens", 0))
        total += tok
        parts = r.get("label", "?").split("/")
        for i in range(len(parts)):
            key = "/".join(parts[: i + 1])
            tree[key] = tree.get(key, 0) + tok
    for key in sorted(tree):
        depth = key.count("/")
        bar = "  " * depth
        leaf = key.split("/")[-1]
        print(f"{tree[key]:>10,}  {bar}{leaf}")
    print(f"{'─' * 10}")
    print(f"{total:>10,}  総計({len(rows)} イベント)")

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("add")
    pa.add_argument("--label", required=True)
    pa.add_argument("--tokens", required=True)
    pa.add_argument("--ts", default=None)
    pa.add_argument("--source", default="main")
    pa.add_argument("--detail", default="")
    pr = sub.add_parser("report")
    pr.add_argument("--since", default=None)
    a = p.parse_args()
    if a.cmd == "add":
        if a.ts is None:
            # Date が使える環境で呼ぶ前提(caller が --ts を渡すのが確実)。無ければ空文字。
            a.ts = os.environ.get("IVY_TS", "")
        add(a)
    else:
        report(a)

if __name__ == "__main__":
    main()
