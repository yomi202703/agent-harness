#!/usr/bin/env python3
"""vendored な natural-japanese の lint.py を走らせ、指摘を ai-tone の形に写す。

    deep.py run <artifact> [--out deep.json] [--genre essay|tech|business] [--all]

`rules.py` が正規表現で見えるものだけを見るのに対し、こちらは形態素解析と統計で
しか見えないものを見る ── 文長の分散、体言止め率、段落頭の接続詞率、語彙多様性
(MTLD)、n-gram の反復、無生物主語、具体性の不足。移植ではなく呼び出しなのは、
2393 行を書き写すと上流が閾値を直した時にこちらが黙って古い値のまま残るため。
上流はコーパス(人間 103 文書 / AI 81 文書)で閾値を校正しており、その校正結果が
定数として lint.py に入っている。写した瞬間にその履歴から切れる。

出す物は指摘だけで、成果物は書き換えない。ai-tone の触らない線はこの層にも効く。

## 規則の単位

上流の category を 1 規則として数え、id は `NJ-<category>`。上流が閾値を校正した
単位が category なので、false_positive を返す時もその単位になる。1 つの category
が複数の当たりを出すことはあり、それは `rules.py` の 1 規則が複数の unit に当たる
のと同じ扱い。

## 既定で落とす category

`forbidden_phrase` と `translationese` は落とす。同じ一覧を 2026-08-17 に N001〜
N055 として `rules.py` へ入れてあり、両方出すと owner が同じ当たりに二度答える。
3 列は規則ごとに付くので、それは規則が生き残った証拠の水増しになる。両方見たい
時は `--all`。ただし控えるのは片方だけにする。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LINT = (REPO / "skills" / "natural-japanese" / "vendor" / "natural-japanese"
        / "skills" / "natural-japanese" / "scripts" / "lint.py")

NJ_UPSTREAM = "coji/natural-japanese@0f1cc1c"

# `rules.py` の N001〜N055 が同じ一覧を持っている category。
OWNED_BY_REGEX_LANE = ("forbidden_phrase", "translationese")

# lint.py が読めるのは素の本文。HTML の markup は取り除かずに渡すことになり、
# タグが文として数えられて統計が狂う。extract.py 側の html-body を渡す道は
# まだ無いので、ここでは受けないと言って止める ── 黙って走らせて出た数字は、
# 何を測ったのか後から誰にも分からない。
READABLE_SUFFIXES = (".md", ".markdown", ".txt")


def _lint(artifact, genre=None):
    if not LINT.is_file():
        raise SystemExit(
            "vendored lint.py が無い: %s\n"
            "skills/natural-japanese/vendor/ が欠けている。NOTICE.md を読む。" % LINT)
    if shutil.which("uv") is None:
        raise SystemExit(
            "uv が要る。lint.py は PEP 723 で sudachipy を pin しており、"
            "system python に入れると pin が黙って効かなくなる。")
    argv = ["uv", "run", str(LINT), "--json", str(artifact)]
    if genre:
        argv += ["--genre", genre]
    # 走らせるだけで vendor が汚れる。python は import した先の隣に
    # `__pycache__/*.pyc` を書くので、無改変を約束した木に upstream が持たない
    # ファイルが増える。実際に 2026-08-17 の最初の走行で 1 件出て、leak-check の
    # DATAFILE が拾って気付いた。NOTICE.md の主張を守るのはこの 1 行である。
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run(argv, capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise SystemExit("lint.py が %d で落ちた:\n%s" % (p.returncode, p.stderr.strip()))
    return json.loads(p.stdout)


def to_flags(report, keep_all=False):
    """lint.py の findings を ai-tone の flag に写す。欄は増やさない。

    `verdict.py` はこの 8 欄しか読まないので、増やすと片方の経路でしか使えない
    flag ができる。severity と related_lines は note に畳んで持つ ── 落とすと、
    owner が「直さない」と答えた時に、上流が弱いと判定していたのかどうかが読め
    なくなる。
    """
    out = []
    for f in report.get("findings", []):
        cat = f["category"]
        if cat in OWNED_BY_REGEX_LANE and not keep_all:
            continue
        note = "%s。上流の severity=%s。外部由来(%s lint.py %s)。" % (
            f.get("detail", "").strip() or cat, f.get("severity", "?"),
            NJ_UPSTREAM, cat)
        if f.get("related_lines"):
            note += "関連行: %s。" % ", ".join(str(n) for n in f["related_lines"])
        out.append({
            "rule": "NJ-%s" % cat,
            "origin": "external",
            "source": "%s lint.py %s" % (NJ_UPSTREAM, cat),
            # 行番号であって unit の序数ではないので、`md:0` と同じ名前空間に
            # 置かない。verdict の同一性キーは (artifact, rule, addr, match)。
            "addr": "deep:L%s" % f.get("line", "?"),
            "kind": "md",
            "text": f.get("excerpt", ""),
            # 統計由来の指摘には「当たった文字列」が無く、excerpt が指し先そのもの。
            # 空を入れると同一性キーが潰れるので category で埋める。
            "match": f.get("excerpt") or cat,
            "note": note,
        })
    return out


def cmd_run(args):
    artifact = Path(args.artifact).expanduser()
    if not artifact.is_file():
        print("そんな成果物は無い: %s" % artifact, file=sys.stderr)
        return 2
    if artifact.suffix.lower() not in READABLE_SUFFIXES:
        print("deep lane が受けるのは %s だけ: %s\n"
              "HTML は markup を落とさずに渡すことになり統計が狂う。"
              % ("/".join(READABLE_SUFFIXES), artifact.name), file=sys.stderr)
        return 2

    report = _lint(artifact, args.genre)
    flags = to_flags(report, keep_all=args.all)
    dropped = len(report.get("findings", [])) - len(flags)

    by_rule = {}
    for f in flags:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    print("deep     : %s" % LINT.relative_to(REPO))
    print("findings : %d  (regex lane が持つ %d 件を落とした)"
          % (len(flags), dropped))
    for rule, n in sorted(by_rule.items()):
        print("  %-40s %d" % (rule, n))
    for f in flags:
        print("  [%s] %s  %s" % (f["rule"], f["addr"], f["text"][:60]))
    if args.out:
        Path(args.out).write_text(
            json.dumps(flags, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the vendored linter and map its findings")
    r.add_argument("artifact")
    r.add_argument("--out", default=None)
    r.add_argument("--genre", default=None,
                   choices=["essay", "tech", "business"],
                   help="上流のジャンル別閾値プロファイル")
    r.add_argument("--all", action="store_true",
                   help="regex lane が持つ category も落とさずに出す")
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
