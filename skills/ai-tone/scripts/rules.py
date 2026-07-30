#!/usr/bin/env python3
"""ai-tone の house 辞書: 実証済みの規則だけを持ち、指摘を出す。

    rules.py run <units.json> [--out flags.json]

初日の辞書は 2 件しかない。どちらも owner の CLAUDE.md に既にあり、かつ
外部の実装(blader/humanizer の型 #14 と #15、31.7k star)が独立に同じ結論に
達しているため、推測ではなく検証済みとして扱える。

他人の禁止語リストをここに流し込まないこと。実測では、既存の日本語 preset
(textlint-rule-preset-ai-writing, 96 パターン)を owner の実物 5 本に当てて
0 件だった。当たらない辞書を積むと、指摘が出ない理由が「綺麗だから」なのか
「見ていないから」なのか区別できなくなる。規則を足すのは、第1段が採った
取りこぼしから根拠が出てからで、その根拠は _dev/decisions.md に書く。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract  # noqa: E402  (自分の隣を先に見せてから取り込む)

# kind 語彙は取り出し層が持つ。ここで書き写さないのは、両方が独立に同じ 4 語を
# 持っていると extract 側に 5 つ目が増えた時に追従せず、`kinds: ALL_KINDS` と
# 書いて「全 kind に効く」と宣言した規則がその kind を素通りするため。
ALL_KINDS = list(extract.KINDS)

RULES = [
    {
        "id": "R001",
        "kinds": ["md"],
        "pattern": r"\*\*[^*\n]+\*\*",
        "note": "`**` の太字強調。house 規則(CLAUDE.md)。"
                "markdown の記法なので HTML では出現しない。",
    },
    {
        "id": "R002",
        "kinds": ALL_KINDS,
        "pattern": "—",
        "note": "em dash。house 規則(CLAUDE.md)。"
                "記法ではなく文字なので、どの形式でも出る。",
    },
]


def flag(units, rules=RULES):
    """unit 列に辞書を当てて指摘を返す。1 unit が複数の規則に当たることもある。"""
    out = []
    for r in rules:
        pat = re.compile(r["pattern"])
        for u in units:
            if u["kind"] not in r["kinds"]:
                continue
            for m in pat.finditer(u["text"]):
                out.append({
                    "rule": r["id"],
                    "addr": u["addr"],
                    "kind": u["kind"],
                    "text": u["text"],
                    "match": m.group(0),
                    "note": r["note"],
                })
    return out


def cmd_run(args):
    units = json.loads(Path(args.units).read_text(encoding="utf-8"))["units"]
    got = flag(units)
    print("rules    : %d" % len(RULES))
    print("flags    : %d" % len(got))
    for f in got:
        print("  [%s] %s  %s" % (f["rule"], f["addr"], f["match"]))
    if args.out:
        Path(args.out).write_text(
            json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="apply the house dictionary to units")
    r.add_argument("units")
    r.add_argument("--out", default=None)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
