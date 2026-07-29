#!/usr/bin/env python3
"""ai-tone の対応付け層: 生成直後と手直し後の文を突き合わせる。

    pair.py run <before.json> <after.json> [--out pairs.json]

行の差分ではなく文の対応付けで比較する。手直しで行はずれるので行番号は
使えない。同一文をまず外し、残りを総当たりの類似度で貪欲に対にする。
閾値未満しか相手がいない文は対にせず、追加または削除として扱う。
対を捏造しないため、閾値を下げて無理に結びつけることはしない。
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

PAIR_THRESHOLD = 0.6


def _ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def pair(before, after, threshold=PAIR_THRESHOLD):
    """unit 列 2 本を unchanged / changed / added / removed に分ける。

    保存則: 手直し前の unit はすべて unchanged / changed の before /
    removed のいずれか 1 つに、オブジェクトとして 1 度だけ現れる。

    `unchanged` に入るのは手直し前側だけであることに注意。文字列が同一なので
    手直し後側の unit は新しい情報を持たず、後段が突き合わせるのも手直し前側の
    addr 空間なので、載せても誰も読まない。手直し後の unit は changed の after
    か added に現れるか、同一文として unchanged の相手に消費される。

    返すのは呼び出し側の dict そのもの。複製しない。
    """
    after_by_text = {}
    for v in after:
        after_by_text.setdefault(v["text"], []).append(v)

    unchanged, rest_b, used_after = [], [], set()
    for u in before:
        bucket = after_by_text.get(u["text"])
        if bucket:
            v = bucket.pop(0)
            used_after.add(id(v))
            unchanged.append(u)
        else:
            rest_b.append(u)
    rest_a = [v for v in after if id(v) not in used_after]

    cands = []
    for i, u in enumerate(rest_b):
        for j, v in enumerate(rest_a):
            r = _ratio(u["text"], v["text"])
            if r >= threshold:
                cands.append((r, i, j))
    cands.sort(key=lambda c: (-c[0], c[1], c[2]))

    used_b, used_a, changed = set(), set(), []
    for r, i, j in cands:
        if i in used_b or j in used_a:
            continue
        used_b.add(i)
        used_a.add(j)
        changed.append({"before": rest_b[i], "after": rest_a[j],
                        "ratio": round(r, 4)})

    removed = [u for i, u in enumerate(rest_b) if i not in used_b]
    added = [v for j, v in enumerate(rest_a) if j not in used_a]
    return {"unchanged": unchanged, "changed": changed,
            "added": added, "removed": removed}


def cmd_run(args):
    before = json.loads(Path(args.before).read_text(encoding="utf-8"))["units"]
    after = json.loads(Path(args.after).read_text(encoding="utf-8"))["units"]
    res = pair(before, after, threshold=args.threshold)
    print("unchanged: %d" % len(res["unchanged"]))
    print("changed  : %d" % len(res["changed"]))
    print("added    : %d" % len(res["added"]))
    print("removed  : %d" % len(res["removed"]))
    if args.out:
        Path(args.out).write_text(
            json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="pair two extracted unit files")
    r.add_argument("before")
    r.add_argument("after")
    r.add_argument("--out", default=None)
    r.add_argument("--threshold", type=float, default=PAIR_THRESHOLD)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
