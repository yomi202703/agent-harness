#!/usr/bin/env python3
"""ai-tone 自身の問題を、出たその場で控える。

    problem.py add --context <どこで出たか> --quote <owner の言葉そのまま> \
        --expected <どうなれば閉じられるか> --unknown <その時点で分からなかったこと>
    problem.py close <id> --as fixed|adopted|declined|not-a-problem --ref <根拠>
    problem.py list [--all]

問題は出た瞬間にしか正確に採れない。後から読む側は「その時何をしていたか」も
「どうなれば直ったと言えるか」も復元できないので、採る時に必須にする。

不満ではなく問題として扱う、というのがこの台帳の性格を決めている。不満は閉じる
条件を持たないが、問題は持つ。だから `close` は必ず `--ref` を要求する ── 何を
見れば閉じてよいと分かるのかを指させないものは、まだ閉じられない。

壊れているものと、そうしたいという意見の両方がここに入る。控える時に型は聞かず、
閉じ方の語で分ける(`fixed` / `adopted` / `declined` / `not-a-problem`)。

`--quote` は owner の言葉そのまま。要約しない。問題の言い回しには情報がある
(「なんとも言えん」と「これは違う」は別の状態で、前者を後者に直すと、迷って
いたという事実が消える)。

台帳は `_dev/problems.jsonl`、追記のみ。閉じる時も既存行を書き換えず、close の
行を足す。いつ閉じたかが残り、元の主張は原文のまま残る。実案件の資料名が入るので
`_dev/` の中に置き、git 追跡下に出さない。
"""
import argparse
import json
import sys
from datetime import date as date_cls
from pathlib import Path

# cwd ではなくパッケージに縛る。相対 `_dev/` にすると、どこから起動したかで
# 別の台帳に書き分かれ、どちらにも全部が無い状態になる。
DEST = Path(__file__).resolve().parents[1] / "_dev" / "problems.jsonl"

FIELDS = ("context", "quote", "expected", "unknown")
# 閉じ方。控える時に「問題か意見か」を聞かないので、その判断は閉じる時まで
# 遅らせる ── 出た瞬間には本人にも分からないことがあり(2026-07-30-2 と -5 は
# owner が「なんだろう」と言いながら出した)、その時点で型を要求すると推測で
# 埋まる。閉じる時なら、直したのか採ったのか見送ったのかは分かっている。
#   fixed          直した(壊れていたもの)
#   adopted        採った(意見)
#   declined       採らなかった(意見)
#   not-a-problem  そもそも壊れていなかった
# `decided` は 2026-07-30-2 で一度だけ使い、この 4 語に置き換えた。読む側は
# 既存の値をそのまま出すので、過去の行は壊れない。
CLOSE_AS = ("fixed", "adopted", "declined", "not-a-problem")

# 誰が言い出したか。既定は owner ── この台帳は owner の異議を受けるために
# 作った。ただし使っていて私が見つける問題もあり(実演で辞書を汚した件が
# それ)、その時に `quote` へ自分の言葉を入れると、owner の言葉そのままと
# いう欄の意味が壊れる。欄を分ける。
RAISED_BY = ("owner", "claude")


def load(dest=DEST):
    if not dest.exists():
        return []
    return [json.loads(l) for l in
            dest.read_text(encoding="utf-8").splitlines() if l.strip()]


def _append(record, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def next_id(events, today):
    """その日の連番。台帳を読んで決めるので、同じ台帳に二重には振られない。"""
    n = sum(1 for e in events
            if e.get("kind") == "problem" and e.get("id", "").startswith(today))
    return "%s-%d" % (today, n + 1)


def add(record, dest=DEST):
    """問題を 1 件追記して、書いた record を返す。

    record の形はここが唯一の定義。CLI 側にも既定値を置いていた時、`add` を
    直接呼ぶと種別の無い行が書かれ、`list` に一生出てこなかった。控えたのに
    見えない問題は、控えていないより悪い。
    """
    for f in FIELDS:
        if not str(record.get(f, "")).strip():
            raise ValueError(
                "%s が空。問題はその場でしか採れないので、空欄で通さない ── "
                "分からないなら owner に聞く。埋められないなら UNKNOWN と書く"
                % f)
    by = record.get("raised_by", "owner")
    if by not in RAISED_BY:
        raise ValueError("raised_by は %s のいずれか" % " / ".join(RAISED_BY))
    events = load(dest)
    record = dict(record)
    record.setdefault("date", date_cls.today().isoformat())
    record["raised_by"] = by
    record["kind"] = "problem"
    record.setdefault("id", next_id(events, record["date"]))
    return _append(record, dest)


def close(pid, as_, ref, dest=DEST, date=None):
    """閉じる。既存行は書き換えず close の行を足す。

    `ref` を必須にしているのが、不満ではなく問題として扱うことの実体である。
    何を見れば閉じてよいと分かるのかを指させないものは、まだ閉じられない。
    """
    if as_ not in CLOSE_AS:
        raise ValueError("--as は %s のいずれか" % " / ".join(CLOSE_AS))
    if not str(ref or "").strip():
        raise ValueError(
            "--ref が空。閉じてよいと分かる根拠(decisions の見出し、commit、"
            "走行の出力)を指す ── 指せないなら、その問題はまだ閉じられない")
    events = load(dest)
    known = {e["id"] for e in events if e.get("kind") == "problem"}
    if pid not in known:
        raise ValueError("%s という問題は台帳に無い" % pid)
    if pid in {e["id"] for e in events if e.get("kind") == "close"}:
        raise ValueError("%s は既に閉じている。閉じ直さない" % pid)
    return _append({"id": pid, "kind": "close",
                    "date": date or date_cls.today().isoformat(),
                    "as": as_, "ref": ref}, dest)


def fold(events):
    """問題の行に、あれば close の行を畳んで返す。台帳自体は畳まない。"""
    closes = {e["id"]: e for e in events if e.get("kind") == "close"}
    out = []
    for e in events:
        if e.get("kind") != "problem":
            continue
        c = closes.get(e["id"])
        out.append(dict(e, status="open" if c is None else c["as"],
                        closed_by=c))
    return out


def cmd_add(args):
    # 既定値はここに置かない。record の形は `add` の 1 箇所だけが決める。
    rec = {"context": args.context, "quote": args.quote,
           "expected": args.expected, "unknown": args.unknown,
           "raised_by": args.raised_by}
    if args.date:
        rec["date"] = args.date
    rec = add(rec, Path(args.dest) if args.dest else DEST)
    print("recorded : %s" % rec["id"])
    print("quote    : %s" % rec["quote"])
    return 0


def cmd_close(args):
    c = close(args.id, args.as_, args.ref,
              Path(args.dest) if args.dest else DEST)
    print("closed   : %s as %s" % (c["id"], c["as"]))
    print("ref      : %s" % c["ref"])
    return 0


def cmd_list(args):
    recs = fold(load(Path(args.dest) if args.dest else DEST))
    if not args.all:
        recs = [r for r in recs if r["status"] == "open"]
    print("problems : %d%s" % (len(recs), "" if args.all else " (open)"))
    for r in recs:
        print("\n  %s  [%s]  by %s"
              % (r["id"], r["status"], r.get("raised_by", "owner")))
        print("    出所  : %s" % r["context"])
        print("    問題  : %s" % r["quote"])
        print("    閉条件: %s" % r["expected"])
        print("    未知  : %s" % r["unknown"])
        if r["closed_by"]:
            print("    根拠  : %s (%s)"
                  % (r["closed_by"]["ref"], r["closed_by"]["date"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="record one problem with this skill")
    a.add_argument("--context", required=True,
                   help="どこで出た問題か。走行中なら成果物と vault も")
    a.add_argument("--quote", required=True,
                   help="言い出した側の言葉そのまま。要約しない")
    a.add_argument("--expected", required=True,
                   help="どうなれば閉じられるか。不満と問題を分けているのはここ")
    a.add_argument("--unknown", required=True,
                   help="その時点で owner にも私にも分かっていなかったこと。"
                        "後から復元できない唯一の欄なので、無ければ UNKNOWN と書く")
    a.add_argument("--raised-by", default="owner", choices=RAISED_BY,
                   dest="raised_by",
                   help="言い出した側。owner の異議が既定で、使っていて私が"
                        "見つけた問題は claude")
    a.add_argument("--date", default=None)
    a.add_argument("--dest", default=None)
    a.set_defaults(func=cmd_add)

    c = sub.add_parser("close", help="close a problem, pointing at the evidence")
    c.add_argument("id")
    c.add_argument("--as", dest="as_", required=True, choices=CLOSE_AS)
    c.add_argument("--ref", required=True,
                   help="閉じてよいと分かる根拠。decisions の見出し、commit、"
                        "走行の出力など、後から見に行けるもの")
    c.add_argument("--dest", default=None)
    c.set_defaults(func=cmd_close)

    l = sub.add_parser("list", help="read the problem ledger")
    l.add_argument("--all", action="store_true", help="閉じたものも出す")
    l.add_argument("--dest", default=None)
    l.set_defaults(func=cmd_list)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
