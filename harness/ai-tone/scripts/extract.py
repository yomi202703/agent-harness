#!/usr/bin/env python3
"""ai-tone の取り出し層: 成果物から比較可能な文の列を作り、被覆率を測る。

    extract.py run <file> --out units.json [--min-coverage 0.80]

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
from html.parser import HTMLParser
from pathlib import Path

MIN_COVERAGE = 0.80

# unit の kind 語彙。取り出し層が出しうる種類はここが唯一の定義で、
# `rules.py` の ALL_KINDS はこれを取り込む。両方が独立に同じ 4 語を
# 持っていた頃、5 つ目を足すと辞書側が追従せず、「全 kind に効く」と
# 宣言した規則がその kind を素通りする経路があった(指摘漏れは 0 件と
# 同じ見え方をするので、綺麗なのかと区別がつかない)。
# `_collect` がここに無い kind を拒むので、宣言せずに足すことはできない。
KINDS = ("md", "html-body", "html-attr", "js-string")

KANA_RE = re.compile(r"[ぁ-んァ-ヶ]")
JA_RE = re.compile(r"[ぁ-んァ-ヶ一-龥]")
SENT_SPLIT_RE = re.compile(r"(?<=[。！？])")

# 文字列リテラル。開きと閉じは同じ種類でなければならず、中身は空でもよい。
# 種類を混ぜて中身に 1 文字以上を要求した前実装は、JSON の空文字列 "" で
# 引用符の対応を失い、以降は値ではなく値の間の記号を拾っていた。
JS_PATTERNS = (
    re.compile(r'"((?:[^"\\\n]|\\.)*)"'),
    re.compile(r"'((?:[^'\\\n]|\\.)*)'"),
    re.compile(r"`((?:[^`\\]|\\.)*)`", re.S),
)

ATTR_NAMES = ("alt", "title", "placeholder", "aria-label")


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
    """テキスト列を unit 列にする。同じ文字列は最初の 1 つだけ採る。

    畳むのは対応付けのため。被覆率の分子はここではなく `_collect` が
    畳む前に数える。
    """
    out = []
    for t in texts:
        if t in seen:
            continue
        seen.add(t)
        out.append({"kind": kind, "addr": "%s:%d" % (kind, len(out)), "text": t})
    return out


class _Reader(HTMLParser):
    """本文・対象属性・script の中身を、境界を持って集める。

    正規表現でタグを剥がすのはやめた。この repo は search-methods Task 3 で
    同じ正規表現剥がしを HTMLParser に置き換えており、理由は実体参照が
    タグ文字に化ける・ブロック境界が偽の一致を作る・入れ子や閉じ忘れの
    script が漏れる、の 3 経路が正規表現の形のままでは潰せなかったこと。
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth_skip = 0
        self.in_script = False
        self.body = []
        self.attrs = []
        self.scripts = []

    def _take_attrs(self, attrs):
        for k, v in attrs:
            if k and k.lower() in ATTR_NAMES and v:
                self.attrs.append(v)

    def handle_starttag(self, tag, attrs):
        self._take_attrs(attrs)
        if tag in ("script", "style"):
            self.depth_skip += 1
            self.in_script = tag == "script"

    def handle_startendtag(self, tag, attrs):
        # 空要素 (<img ... />) は starttag を経由しないことがある
        self._take_attrs(attrs)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.depth_skip:
            self.depth_skip -= 1
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts.append(data)
        elif not self.depth_skip:
            self.body.append(data)


def _collect(texts, kind, seen, units, tally):
    """段落を文に割り、被覆率の分子を数えてから unit に畳む。

    数えるのは畳む前。畳んだ後で数えると、同じ値を何百回も繰り返す
    データ表が取りこぼしに見える(実測: 実データで 0.606 が 0.140 に落ちた)。
    """
    if kind not in KINDS:
        raise ValueError(
            "unknown kind %r. KINDS に足してから使う ── "
            "宣言していない kind は rules.py の ALL_KINDS にも入らず、"
            "その経路だけ規則が当たらないまま 0 件になる" % (kind,))
    segs = []
    for t in texts:
        segs.extend(segments(t))
    tally[0] += sum(kana_count(s) for s in segs)   # 畳む前に数える
    units.extend(_units(segs, kind, seen))


def extract_markdown(text):
    seen, units, tally = set(), [], [0]
    _collect([text], "md", seen, units, tally)
    return units, tally[0]


def extract_html(text):
    reader = _Reader()
    reader.feed(text)
    reader.close()

    js_literals = []
    for chunk in reader.scripts:
        for pat in JS_PATTERNS:
            for m in pat.finditer(chunk):
                lit = m.group(1)
                if JA_RE.search(lit):
                    js_literals.append(lit)

    seen, units, tally = set(), [], [0]
    _collect(reader.body, "html-body", seen, units, tally)
    _collect(reader.attrs, "html-attr", seen, units, tally)
    _collect(js_literals, "js-string", seen, units, tally)
    return units, tally[0]


def _extract_both(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".md", ".markdown", ".txt"):
        return text, extract_markdown(text)
    return html_mod.unescape(text), extract_html(text)


def extract(path):
    """対応付けに渡す unit 列。被覆率が要るなら analyze を使う。"""
    _raw, (units, _k) = _extract_both(path)
    return units


def analyze(path):
    denom, (units, extracted) = _extract_both(path)
    total = kana_count(denom)
    return {"units": units, "extracted_kana": extracted,
            "total_kana": total, "coverage": coverage(total, extracted)}


def coverage(total_kana, extracted_kana):
    """取り出した仮名 / ファイル全体の仮名。0 除算は 1.0 とみなす。

    分子は重複除去の前に数えた出現数。畳んだ後で数えると、同じ値を
    何百回も繰り返すデータ表が取りこぼしに見える。
    """
    if total_kana == 0:
        return 1.0
    return min(extracted_kana / total_kana, 1.0)


def cmd_run(args):
    path = Path(args.file)
    got = analyze(path)
    print("units    : %d" % len(got["units"]))
    print("coverage : %.3f (floor %.2f)  [%d/%d kana]"
          % (got["coverage"], args.min_coverage,
             got["extracted_kana"], got["total_kana"]))
    if got["coverage"] < args.min_coverage:
        print("REFUSED: 被覆率が床を割った。比較に進まない。\n"
              "  この成果物は信頼して差分を取れない、という判定であって不具合ではない。\n"
              "  JS で DOM を組み立てる mock 資料は既知の射程外。",
              file=sys.stderr)
        return 2
    Path(args.out).write_text(
        json.dumps({"source": str(path), "coverage": got["coverage"],
                    "units": got["units"]},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="extract units and check coverage")
    r.add_argument("file")
    r.add_argument("--out", required=True,
                   help="unit 列の置き場。既定値は置かず、省略も許さない ── "
                        "控えずに走らせると、台帳に数だけ残って突き合わせる"
                        "実体が消える(2026-07-30 に第1対をこれで失った)")
    r.add_argument("--min-coverage", type=float, default=MIN_COVERAGE,
                   dest="min_coverage")
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
