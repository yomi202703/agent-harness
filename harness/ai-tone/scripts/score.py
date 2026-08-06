#!/usr/bin/env python3
"""ai-tone の採点層: 指摘と実際の手直しを突き合わせ、辞書の下書きを書く。

    score.py run --flags flags.json --pairs pairs.json \\
        --artifact <path> --captured-at YYYY-MM-DD [--dest DIR]

3 列に分ける。

- hit            指摘した文が直り、指摘した文字列が消えた → その規則は生きている
- false_positive 指摘したのに直っていない、または直っても文字列が残った → 規則を弱めるか外す
- miss           直ったのに指摘できなかった → 新しい規則の種。辞書が育つのはここ

台帳には owner が承認するまで status="pending" で入る。承認は SKILL.md の
手順で行い、このスクリプトは判定を確定させない。文体ではないと判定された対も
status="rejected" として残す(捨てない)。第2段で誤検出を止める材料になる。
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

TONE_DICT = Path.home() / ".claude" / "tone-dict"

LAYERS = ["語彙", "文の型", "段落の運び", "断片の粒度", "構成"]


def score(flags, paired):
    """指摘と対応付けから 3 列を作る。"""
    changed_by_addr = {c["before"]["addr"]: c for c in paired["changed"]}
    unchanged_addrs = {u["addr"] for u in paired["unchanged"]}
    removed_addrs = {u["addr"] for u in paired["removed"]}

    hit, false_positive = [], []
    flagged_addrs = set()
    for f in flags:
        flagged_addrs.add(f["addr"])
        ch = changed_by_addr.get(f["addr"])
        if ch is not None:
            if f["match"] in ch["after"]["text"]:
                false_positive.append(dict(f, why="書き換わったが指摘箇所は残った"))
            else:
                hit.append(dict(f, after=ch["after"]["text"]))
        elif f["addr"] in unchanged_addrs:
            false_positive.append(dict(f, why="文が変わっていない"))
        elif f["addr"] in removed_addrs:
            hit.append(dict(f, after=None, why="文ごと削除された"))
        else:
            false_positive.append(dict(f, why="対応付け不能"))

    # 指摘が付いた文は、書き換えの理由が指摘と無関係でも miss に入らない。
    # 既知の限界。addr 単位でしか結び付けられないため。第2段で辞書を作る時に、
    # hit と false_positive の内訳を見て判断する材料が要る場合はここを見直す。
    miss = [c for c in paired["changed"]
            if c["before"]["addr"] not in flagged_addrs]
    return {"hit": hit, "false_positive": false_positive, "miss": miss}


def draft_ledger(artifact, captured_at, cov, flags, paired, scored):
    """台帳の下書き。owner が承認するまで判定欄は空(None)で置く。"""
    pairs = []
    for c in paired["changed"]:
        pairs.append({
            "before": c["before"]["text"],
            "after": c["after"]["text"],
            "ratio": c["ratio"],
            "unit_kind": c["before"]["kind"],
            "flagged": any(f["addr"] == c["before"]["addr"] for f in flags),
            "kind": None,
            "reason": None,
            "layer": None,
            "general": None,
            "source": artifact,
            "status": "pending",
        })
    return {
        "artifact": artifact,
        "captured_at": captured_at,
        "coverage": cov,
        "counts": {
            "flags": len(flags),
            "hit": len(scored["hit"]),
            "false_positive": len(scored["false_positive"]),
            "miss": len(scored["miss"]),
            "added": len(paired["added"]),
            "removed": len(paired["removed"]),
        },
        "layers_allowed": LAYERS,
        "pairs": pairs,
    }


def _slug(s):
    stem = Path(s).stem
    return re.sub(r"[^\w\-.]+", "-", stem, flags=re.U).strip("-") or "artifact"


def ledger_name(artifact, captured_at):
    """台帳のファイル名。読める stem + 全体の指紋。

    stem だけでは別の成果物が同じ名前に落ちる(`a/c.html` と `b/c.md` は
    どちらも `c`、記号だけの stem はどれも `artifact`)。そこで衝突すると
    上書き拒否が発火し、「もう採点済み」に見えて捕獲が止まる。上書き拒否は
    同じ成果物を同じ日に採り直した時のためのものなので、別物の衝突に
    使ってはいけない。指紋は成果物のパス全体から採るので別物は必ず分かれ、
    同じ成果物は必ず同じ名前になる。
    """
    digest = hashlib.sha1(str(artifact).encode("utf-8")).hexdigest()[:8]
    return "%s-%s-%s.json" % (_slug(artifact), captured_at, digest)


def write_ledger(ledger, dest_dir=TONE_DICT):
    """成果物ごとに 1 ファイル。既存は黙って上書きしない。"""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / ledger_name(ledger["artifact"], ledger["captured_at"])
    if path.exists():
        raise FileExistsError(
            "%s は既にある。上書きは採取済みの判断を消すので拒否する。" % path)
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    return path


def cmd_run(args):
    flags = json.loads(Path(args.flags).read_text(encoding="utf-8"))
    paired = json.loads(Path(args.pairs).read_text(encoding="utf-8"))
    scored = score(flags, paired)
    print("hit            : %d" % len(scored["hit"]))
    print("false_positive : %d" % len(scored["false_positive"]))
    print("miss           : %d" % len(scored["miss"]))
    led = draft_ledger(args.artifact, args.captured_at, args.coverage,
                       flags, paired, scored)
    if args.dry_run:
        # 辞書は証拠しか持たない。試し走行の対をここに置くと、後から証拠と
        # 区別できない ── 実演で書いた行を手で消した実例が 2026-07-30 にある。
        print("ledger         : 書かない(--dry-run)")
        print("                 対 %d 件は捨てられる。辞書に残すなら "
              "--dry-run を外して走らせ直す。" % len(led["pairs"]))
        return 0
    path = write_ledger(led, Path(args.dest) if args.dest else TONE_DICT)
    print("ledger         : %s (全 pair は status=pending)" % path)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="score flags against pairs, draft a ledger")
    r.add_argument("--flags", required=True)
    r.add_argument("--pairs", required=True)
    r.add_argument("--artifact", required=True)
    r.add_argument("--captured-at", required=True, dest="captured_at")
    r.add_argument("--coverage", type=float, required=True,
                   help="extract.py が報告した被覆率。既定値は置かない ── "
                        "測っていない数を台帳に入れると、後から測定と区別できない")
    # 「どこに書くか」と「書かない」は同時に言えない。黙ってどちらかを勝たせない。
    where = r.add_mutually_exclusive_group()
    where.add_argument("--dest", default=None)
    where.add_argument("--dry-run", action="store_true", dest="dry_run",
                       help="3 列を出すだけで辞書に書かない。試し走行と実演はこれ ── "
                            "合成の対が辞書に入ると、証拠と区別できなくなる")
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
