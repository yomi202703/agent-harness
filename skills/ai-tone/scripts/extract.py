#!/usr/bin/env python3
"""ai-tone の取り出し層: 成果物から比較可能な文の列を作り、被覆率を測る。

    extract.py run <file> [--out units.json] [--min-coverage 0.80]

取り出しは 4 経路。markdown はそのまま、HTML は本文・属性・script 内の
文字列リテラルの 3 つ。JS 経路が要るのは実測による: あるクライアント資料は
仮名 8281 のうち 6913 が <script> の中にあり、本文だけを見ると 2% しか
読めていないのに 0 件を「綺麗」と誤読しかけた。被覆率 gate はその再発を
機械で止めるためにあり、閾値を割ったら比較に進ませない。
"""
import argparse
import html as html_mod
import json
import re
import sys
from pathlib import Path

MIN_COVERAGE = 0.80

KANA_RE = re.compile(r"[ぁ-んァ-ヶ]")
JA_RE = re.compile(r"[ぁ-んァ-ヶ一-龥]")
SENT_SPLIT_RE = re.compile(r"(?<=[。！？])")
SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>(.*?)</\1>", re.S | re.I)
SCRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")
ATTR_RE = re.compile(
    r'\b(?:alt|title|placeholder|aria-label)\s*=\s*"([^"]*)"|'
    r"\b(?:alt|title|placeholder|aria-label)\s*=\s*'([^']*)'",
    re.I,
)
STR_LIT_RE = re.compile(r"""["'`]([^"'`\n]{1,400})["'`]""")


def kana_count(s):
    """仮名の数。被覆率の分母と分子はどちらもこれで数える。"""
    return len(KANA_RE.findall(s))


def segments(text):
    """比較の単位に切る。句点と改行で割り、空と記号だけの断片は落とす。"""
    out = []
    for line in text.split("\n"):
        for seg in SENT_SPLIT_RE.split(line):
            seg = seg.strip()
            if seg and JA_RE.search(seg):
                out.append(seg)
    return out


def _units(texts, kind, seen):
    """テキスト列を unit 列にする。同じ文字列は最初の 1 つだけ採る。"""
    out = []
    for t in texts:
        if t in seen:
            continue
        seen.add(t)
        out.append({"kind": kind, "addr": "%s:%d" % (kind, len(out)), "text": t})
    return out


def extract_markdown(text):
    seen = set()
    return _units(segments(text), "md", seen)


def extract_html(text):
    seen = set()
    units = []

    scripts = SCRIPT_RE.findall(text)
    stripped = SCRIPT_STYLE_RE.sub(" ", text)

    attrs = []
    for m in ATTR_RE.finditer(stripped):
        val = m.group(1) if m.group(1) is not None else m.group(2)
        attrs.extend(segments(html_mod.unescape(val)))

    body_text = html_mod.unescape(TAG_RE.sub("\n", stripped))
    body = segments(body_text)

    js = []
    for s in scripts:
        for m in STR_LIT_RE.finditer(s):
            lit = html_mod.unescape(m.group(1))
            if JA_RE.search(lit):
                js.extend(segments(lit))

    units += _units(body, "html-body", seen)
    units += _units(attrs, "html-attr", seen)
    units += _units(js, "js-string", seen)
    return units


def extract(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".md", ".markdown", ".txt"):
        return extract_markdown(text)
    return extract_html(text)


def coverage(raw, units):
    """取り出せた仮名 / ファイル全体の仮名。0 除算は 1.0 とみなす。

    unit は同一文字列を 1 つに畳むため、同じ文が body と script の両方に
    出る文書では被覆率が実際より低く出る。床を割った時は、取りこぼしと
    重複畳みのどちらなのかを人が見て判断する。低めに出る側の誤りなので、
    見ていない物を見たことにする方向には倒れない。
    """
    total = kana_count(raw)
    if total == 0:
        return 1.0
    got = sum(kana_count(u["text"]) for u in units)
    return min(got / total, 1.0)


def cmd_run(args):
    path = Path(args.file)
    raw = path.read_text(encoding="utf-8", errors="replace")
    units = extract(path)
    cov = coverage(raw, units)
    print("units    : %d" % len(units))
    print("coverage : %.3f (floor %.2f)" % (cov, args.min_coverage))
    if cov < args.min_coverage:
        print("REFUSED: 被覆率が床を割った。比較に進まない。"
              "取り出せていない本文がある可能性が高い。", file=sys.stderr)
        return 2
    if args.out:
        Path(args.out).write_text(
            json.dumps({"source": str(path), "coverage": cov, "units": units},
                       ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="extract units and check coverage")
    r.add_argument("file")
    r.add_argument("--out", default=None)
    r.add_argument("--min-coverage", type=float, default=MIN_COVERAGE,
                   dest="min_coverage")
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
