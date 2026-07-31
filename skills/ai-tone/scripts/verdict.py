#!/usr/bin/env python3
"""指摘 1 件ごとの owner の可否を貯める。この skill の正解データはここに溜まる。

    verdict.py show   --flags <flags.json>
    verdict.py record --flags <flags.json> --artifact <path> --fix 1,3 --leave 2
    verdict.py tally  [--rule R002]

2026-07-31 に正解データを owner の手直しから owner の可否に変えた(_dev/decisions.md)。
owner は after を確認せず、直す理由も言葉にしていない。だから聞くのは「直す / 直さない」
だけで、理由の欄を持たない ── 言葉にしていないものを欄にすると、埋めるのは推測になる。

台帳は `~/.claude/tone-dict/verdicts.jsonl`、追記のみ。1 行 1 可否。辞書の他の
ファイルは成果物ごとに 1 つだが、これは 1 本にまとめてある。可否は「その成果物の
中で他の文はどうだったか」ではなく「その規則が何回生き残ったか」を数えるためのもので、
数える単位が規則の側にあるため。どの走行から来たかは各行が持っている。

実文が入るので git 追跡下に置かない。tone-dict の他のファイルと同じ扱い。
"""
import argparse
import json
import sys
from datetime import date as date_cls
from pathlib import Path

DEST = Path.home() / ".claude" / "tone-dict" / "verdicts.jsonl"

VERDICTS = ("fix", "leave")

# 可否から辞書を読む時の対応。3 列のうち miss はここでは出ない ── 指摘できなかった
# 直しは、owner が自分で直さない限り発生しないため(差分の経路でだけ採れる)。
COLUMN = {"fix": "hit", "leave": "false_positive"}


def load(dest=DEST):
    if not dest.exists():
        return []
    return [json.loads(l) for l in
            dest.read_text(encoding="utf-8").splitlines() if l.strip()]


def key_of(rec):
    """同じ指摘を指す鍵。走行が変わっても同じ指摘なら同じ鍵になる。"""
    return (rec["artifact"], rec["rule"], rec["addr"], rec["match"])


def parse_spec(spec):
    """`1,3-5` を {1,3,4,5} にする。人が chat で答える形に合わせてある。"""
    out = set()
    for part in str(spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            lo, hi = part.split("-", 1)
            out |= set(range(int(lo), int(hi) + 1))
        else:
            out.add(int(part))
    return out


def build(flags, artifact, fix, leave, captured_at, seen_keys=()):
    """番号の指定を可否の行にする。番号は `show` が出した並びの 1 始まり。

    番号を鍵にしているのは、chat で owner が答える形がそれだから ── 「1 と 3 は
    直す」に対して addr を書かせると、答えるより先に読む手間が増える。
    """
    both = fix & leave
    if both:
        raise ValueError("同じ番号が fix と leave の両方にある: %s"
                         % sorted(both))
    bad = {i for i in (fix | leave) if not 1 <= i <= len(flags)}
    if bad:
        raise ValueError("指摘は %d 件しか無いのに %s が指定された"
                         % (len(flags), sorted(bad)))
    out = []
    for i in sorted(fix | leave):
        f = flags[i - 1]
        rec = {
            "artifact": str(artifact),
            "captured_at": captured_at,
            "rule": f["rule"],
            "origin": f["origin"],
            "source": f["source"],
            "addr": f["addr"],
            "kind": f["kind"],
            "match": f["match"],
            "text": f["text"],
            "verdict": "fix" if i in fix else "leave",
        }
        # 同じ指摘に前の可否があれば印を付ける。消さずに足すのは、気が変わった
        # ことがそれ自体データだから ── 上書きすると、規則が揺れているのか
        # 一度で決まったのかが後から区別できない。
        rec["repeat"] = key_of(rec) in set(seen_keys)
        out.append(rec)
    return out


def append(records, dest=DEST):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("a", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return records


def tally(records):
    """規則ごとの fix / leave。剪定はこの数字を見て決める。"""
    out = {}
    for r in records:
        cell = out.setdefault(r["rule"], {"origin": r["origin"],
                                          "fix": 0, "leave": 0})
        cell[r["verdict"]] += 1
    return out


def _flags_of(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cmd_show(args):
    flags = _flags_of(args.flags)
    if not flags:
        print("指摘 0 件。可否を取るものが無い。")
        return 0
    print("指摘 %d 件。番号で答える(例: --fix 1,3 --leave 2)。" % len(flags))
    for i, f in enumerate(flags, 1):
        print("\n  %2d) [%s/%s] %s" % (i, f["rule"], f["origin"], f["addr"]))
        print("      当たり: %s" % f["match"])
        print("      本文  : %s" % f["text"][:70])
        print("      規則  : %s" % f["note"])
    return 0


def cmd_record(args):
    flags = _flags_of(args.flags)
    fix, leave = parse_spec(args.fix), parse_spec(args.leave)
    if not (fix or leave):
        print("可否が 1 件も指定されていない。推測で埋めない。", file=sys.stderr)
        return 2
    dest = Path(args.dest) if args.dest else DEST
    known = [key_of(r) for r in load(dest)]
    recs = build(flags, args.artifact, fix, leave,
                 args.captured_at or date_cls.today().isoformat(), known)
    append(recs, dest)
    print("記録     : %d 件 (fix %d / leave %d)"
          % (len(recs), len(fix), len(leave)))
    rest = len(flags) - len(recs)
    if rest:
        # 黙って leave にしない。答えていないことと「直さない」は別の状態で、
        # 前者を後者に均すと、規則が生き残った証拠が水増しされる。
        print("未回答   : %d 件。答えていないものは記録していない。" % rest)
    print("台帳     : %s" % dest)
    return 0


def cmd_tally(args):
    recs = load(Path(args.dest) if args.dest else DEST)
    if args.rule:
        recs = [r for r in recs if r["rule"] == args.rule]
    t = tally(recs)
    print("可否      : %d 件 / 規則 %d 本" % (len(recs), len(t)))
    for rid in sorted(t):
        c = t[rid]
        print("  %-5s %-9s fix %2d / leave %2d   → %s"
              % (rid, c["origin"], c["fix"], c["leave"],
                 COLUMN["fix" if c["fix"] >= c["leave"] else "leave"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("show", help="number the flags so the owner can answer")
    s.add_argument("--flags", required=True)
    s.set_defaults(func=cmd_show)

    r = sub.add_parser("record", help="append the owner's fix/leave verdicts")
    r.add_argument("--flags", required=True)
    r.add_argument("--artifact", required=True)
    r.add_argument("--fix", default="", help="直すと言われた番号。例: 1,3-5")
    r.add_argument("--leave", default="", help="直さないと言われた番号")
    r.add_argument("--captured-at", default=None, dest="captured_at")
    r.add_argument("--dest", default=None)
    r.set_defaults(func=cmd_record)

    t = sub.add_parser("tally", help="read the ledger, rule by rule")
    t.add_argument("--rule", default=None)
    t.add_argument("--dest", default=None)
    t.set_defaults(func=cmd_tally)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
