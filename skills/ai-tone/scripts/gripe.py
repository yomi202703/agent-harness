#!/usr/bin/env python3
"""ai-tone 自身への不満を、出たその場で控える。

    gripe.py add --context <何をしていた時か> --quote <owner の言葉そのまま> \
        --expected <何が起きてほしかったか> --unknown <その時点で分からなかったこと>
    gripe.py list [--open | --all]

不満は出た瞬間にしか正確に採れない。後から読む側は「その時何をしていたか」も
「何が起きてほしかったか」も復元できないので、採る時に必須にする。ここを任意に
すると、後で読んだ agent が corpus を読み直す羽目になるか、単に推測で埋める。

`--quote` は owner の言葉そのまま。要約しない。不満は言い回しの中に情報がある
(「なんとも言えん」と「これは違う」は別の状態で、前者を後者に直すと、迷って
いたという事実が消える)。

台帳は `_dev/friction.jsonl`、1 行 1 件の追記のみ。書き換えない。実案件の資料名
が入るので `_dev/` の中に置き、git 追跡下に出さない。
"""
import argparse
import json
import sys
from datetime import date as date_cls
from pathlib import Path

# cwd ではなくパッケージに縛る。相対 `_dev/` にすると、どこから起動したかで
# 別の台帳に書き分かれる。
DEST = Path(__file__).resolve().parents[1] / "_dev" / "friction.jsonl"

FIELDS = ("context", "quote", "expected", "unknown")


def add(record, dest=DEST):
    """1 件を追記して、書いた record を返す。既存行は読まないし触らない。

    record の形はここが唯一の定義。CLI 側にも既定値を置いていた時、`add` を
    直接呼ぶと `status` の無い行が書かれ、`list` の既定(open のみ)に一生
    出てこなかった。控えたのに見えない不満は、控えていないより悪い。
    """
    for f in FIELDS:
        if not str(record.get(f, "")).strip():
            raise ValueError(
                "%s が空。不満はその場でしか採れないので、空欄で通さない ── "
                "分からないなら owner に聞く。埋められないなら UNKNOWN と書く"
                % f)
    record = dict(record)
    record.setdefault("date", date_cls.today().isoformat())
    record.setdefault("status", "open")
    record.setdefault("promoted_to", None)  # 決定に昇格した時だけ見出しを入れる
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def load(dest=DEST):
    if not dest.exists():
        return []
    out = []
    for line in dest.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def cmd_add(args):
    # 既定値はここに置かない。record の形は `add` の 1 箇所だけが決める。
    rec = {"context": args.context, "quote": args.quote,
           "expected": args.expected, "unknown": args.unknown}
    if args.date:
        rec["date"] = args.date
    rec = add(rec, Path(args.dest) if args.dest else DEST)
    print("recorded : %s" % rec["date"])
    print("quote    : %s" % rec["quote"])
    return 0


def cmd_list(args):
    recs = load(Path(args.dest) if args.dest else DEST)
    if not args.all:
        recs = [r for r in recs if r.get("status") == "open"]
    print("gripes   : %d%s" % (len(recs), "" if args.all else " (open)"))
    for r in recs:
        print("\n  %s  [%s]" % (r["date"], r.get("status", "?")))
        print("    状況  : %s" % r["context"])
        print("    不満  : %s" % r["quote"])
        print("    期待  : %s" % r["expected"])
        print("    未知  : %s" % r["unknown"])
        if r.get("promoted_to"):
            print("    昇格先: %s" % r["promoted_to"])
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="record one gripe about this skill")
    a.add_argument("--context", required=True,
                   help="何をしていた時に出た不満か。走行中なら成果物と vault も")
    a.add_argument("--quote", required=True,
                   help="owner の言葉そのまま。要約しない")
    a.add_argument("--expected", required=True,
                   help="代わりに何が起きてほしかったか")
    a.add_argument("--unknown", required=True,
                   help="その時点で owner にも私にも分かっていなかったこと。"
                        "後から復元できない唯一の欄なので、無ければ UNKNOWN と書く")
    a.add_argument("--date", default=None)
    a.add_argument("--dest", default=None)
    a.set_defaults(func=cmd_add)

    l = sub.add_parser("list", help="read the gripe ledger")
    l.add_argument("--all", action="store_true", help="閉じたものも出す")
    l.add_argument("--dest", default=None)
    l.set_defaults(func=cmd_list)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
