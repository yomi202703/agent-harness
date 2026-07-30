#!/usr/bin/env python3
"""手順1と2を 1 コマンドにまとめる。使うことを安くするためだけの層。

    run.py start <artifact> [--date YYYY-MM-DD]

vault を作り、控えを取り、指摘を出すところまでを続けて走らせる。判断は何もせず、
`extract` と `rules` をそのまま呼ぶ ── ここに規則も閾値も置かない。置くと、同じ
成果物を手で走らせた時と結果が変わりうる。

この層がある理由は 1 つだけで、この skill は「使いながら気に入らない所を見つける」
形で育てると決まっているから。走らせるのに 4 コマンドとパス 3 本の組み立てが要ると、
規則の良し悪しではなく摩擦の方が先に loop を止める。

床を割った時は `rules` に進まない。取り出せていない本文がある状態の指摘 0 件は、
綺麗なのか見ていないのか区別できない。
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

    print("\n次: owner が %s を直す。直したら手順4(渡す直前の突き合わせ)。" % artifact.name)
    print("控えは手順4まで消さない ── 成果物は手が入る前に上書きされることがある。")
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="steps 1 and 2 in one call")
    s.add_argument("artifact")
    s.add_argument("--date", default=None)
    s.set_defaults(func=cmd_start)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
