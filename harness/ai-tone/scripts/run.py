#!/usr/bin/env python3
"""手順1と2を 1 コマンドにまとめる。使うことを安くするためだけの層。

    run.py start <artifact> [--date YYYY-MM-DD] [--deep [--genre G]]
    run.py check <artifact> [--date YYYY-MM-DD] [--deep [--genre G]]

vault を作り、控えを取り、指摘を出すところまでを続けて走らせる。判断は何もせず、
`extract` と `rules` をそのまま呼ぶ ── ここに規則も閾値も置かない。置くと、同じ
成果物を手で走らせた時と結果が変わりうる。

この層がある理由は 1 つだけで、この skill は「使いながら気に入らない所を見つける」
形で育てると決まっているから。走らせるのに 4 コマンドとパス 3 本の組み立てが要ると、
規則の良し悪しではなく摩擦の方が先に loop を止める。

床を割った時は `rules` に進まない。取り出せていない本文がある状態の指摘 0 件は、
綺麗なのか見ていないのか区別できない。

`check` は既に作られている成果物に辞書を当てるだけの経路(2026-07-31 に owner の
求めで追加)。控え(before.json)は作らず、既にあるものにも触らない ── 作成後の
成果物は既に owner の手が入っている可能性があり、それを控えにすると「手直しの
前」ではなくなる。証拠は採れない、指摘だけ出る、と分かる形で分けてある。

`--deep` は vendored な natural-japanese の検出器を追加で当てる(2026-08-17)。
正規表現では見えないもの ── 文長の分散、体言止め率、語彙多様性、無生物主語 ──
だけをそこから採る。形態素解析を伴うので既定では走らない。出力は別ファイルで、
regex lane の flags.json とは混ぜない。
"""
import argparse
import subprocess
import sys
from datetime import date as date_cls
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT_ROOT = Path.home() / "research" / "ai-tone"


def vault_for(artifact, day):
    """成果物ごと・日ごとに 1 つ。stem が同じでも日が違えば別の走行になる。"""
    return VAULT_ROOT / ("%s-%s" % (Path(artifact).stem, day))


def _call(script, *argv):
    return subprocess.run([sys.executable, str(HERE / script), *argv]).returncode


def _deep(artifact, out, genre=None):
    """vendored な natural-japanese の検出器を追加で当てる。

    別ファイルに落とすのは、regex lane の flags.json と混ぜないため。両者は
    規則の単位も addr の名前空間も違うので、1 本にすると後から「どちらの lane が
    出した指摘か」を数え直せなくなる。deep 側は形態素解析を伴うので、hook から
    自動では走らない ── ここは手で `--deep` と書いた時だけ通る。
    """
    argv = ["run", str(artifact), "--out", str(out)]
    if genre:
        argv += ["--genre", genre]
    return _call("deep.py", *argv)


def cmd_start(args):
    artifact = Path(args.artifact).expanduser()
    if not artifact.is_file():
        print("そんな成果物は無い: %s" % artifact, file=sys.stderr)
        return 2
    vault = vault_for(artifact, args.date or date_cls.today().isoformat())
    vault.mkdir(parents=True, exist_ok=True)
    print("vault    : %s" % vault)

    rc = _call("extract.py", "run", str(artifact), "--out", str(vault / "before.json"))
    if rc != 0:
        # 床割れ(2)もここで止まる。控えは書かれていないので、比較には進まない。
        print("控えを取れなかったので指摘に進まない。", file=sys.stderr)
        return rc

    rc = _call("rules.py", "run", str(vault / "before.json"),
               "--out", str(vault / "flags.json"))
    if rc != 0:
        return rc

    if args.deep:
        rc = _deep(artifact, vault / "deep.json", args.genre)
        if rc != 0:
            return rc

    print("\n次: owner が %s を直す。直したら手順4(渡す直前の突き合わせ)。" % artifact.name)
    print("控えは手順4まで消さない ── 成果物は手が入る前に上書きされることがある。")
    return 0


def next_check_path(vault):
    """`check-1.json` から順に空いている名を返す。既存は上書きしない。

    同じ成果物を直しながら何度も当てるのが `check` の使い方なので、上書きすると
    前回何を指摘したかが消える。何回目で何が消えたかは、規則が効いたかどうかの
    唯一の手掛かりである(対が採れない経路なので、3 列では追えない)。
    """
    n = 1
    while (vault / ("check-%d.json" % n)).exists():
        n += 1
    return vault / ("check-%d.json" % n)


def cmd_check(args):
    """作成後の成果物に辞書を当てる。控えは作らないし、既存の控えも触らない。"""
    artifact = Path(args.artifact).expanduser()
    if not artifact.is_file():
        print("そんな成果物は無い: %s" % artifact, file=sys.stderr)
        return 2
    vault = vault_for(artifact, args.date or date_cls.today().isoformat())
    vault.mkdir(parents=True, exist_ok=True)
    snap = next_check_path(vault)
    print("vault    : %s" % vault)

    rc = _call("extract.py", "run", str(artifact), "--out", str(snap))
    if rc != 0:
        print("取り出せなかったので指摘に進まない。", file=sys.stderr)
        return rc

    rc = _call("rules.py", "run", str(snap),
               "--out", str(snap.with_suffix(".flags.json")))
    if rc != 0:
        return rc

    if args.deep:
        rc = _deep(artifact, snap.with_suffix(".deep.json"), args.genre)
        if rc != 0:
            return rc

    print("\nこれは指摘だけの走行。対は採れない ── この成果物には手直しの前の"
          "控えが無いため。")
    print("owner の手直しを証拠として残すなら、直す前に `start` を走らせる。")
    print("指摘を見て私が書き換えることはしない。直すのは owner。")
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="steps 1 and 2 in one call")
    s.add_argument("artifact")
    s.add_argument("--date", default=None)
    s.add_argument("--deep", action="store_true",
                   help="vendored な natural-japanese の検出器も当てる(形態素解析)")
    s.add_argument("--genre", default=None,
                   choices=["essay", "tech", "business"],
                   help="--deep の時だけ効く。上流のジャンル別閾値プロファイル")
    s.set_defaults(func=cmd_start)

    c = sub.add_parser("check", help="flag an artifact that already exists")
    c.add_argument("artifact")
    c.add_argument("--date", default=None)
    c.add_argument("--deep", action="store_true",
                   help="vendored な natural-japanese の検出器も当てる(形態素解析)")
    c.add_argument("--genre", default=None,
                   choices=["essay", "tech", "business"],
                   help="--deep の時だけ効く。上流のジャンル別閾値プロファイル")
    c.set_defaults(func=cmd_check)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
