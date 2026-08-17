# ai-tone Implementation Plan (第1段: 捕獲と採点)

> **Executed and superseded ── do not implement this plan.** It was carried out in
> 2026-07, and the unit it built no longer sits where this document names it: ai-tone
> stopped being a skill and became a PostToolUse hook on 2026-08-06 (d-ah-20260806-006),
> so the live paths are `harness/ai-tone/` and `harness/hooks/ai_tone.py`. The 60
> occurrences of `skills/ai-tone/…` below are preserved because a dated plan is a record
> of what was planned, and rewriting them would destroy that; they are not live targets.
> The current procedure is `harness/ai-tone/DOCTRINE.md`. This banner was added on
> 2026-08-17, when a sweep found that the document read as a live work order rather than
> as history: it carries no date of its own and opens by instructing agentic workers to
> implement it task by task, so a worker picking it up would have built the unit a second
> time at a location it no longer occupies.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 人に見せる成果物の下書きに house 辞書を当てて指摘を出し、owner の手直しと突き合わせて 3 列(的中 / 誤検出 / 取りこぼし)に仕分け、承認された対だけを辞書に貯める skill の第1段を出す。

**Architecture:** 4 つの独立した script。`extract.py` が markdown / HTML 本文 / HTML 属性 / JS 文字列リテラルから文の列を取り出し被覆率 gate を持つ。`pair.py` が生成直後と手直し後の文の列を対応付ける。`rules.py` が house 辞書(初日は 2 規則)を当てて指摘を出す。`score.py` が指摘と対応付けを突き合わせて 3 列に仕分け、辞書の下書きを書く。仕分けの確定は owner の承認を経て SKILL.md の手順で行う。検出器(第2段)はここでは作らない。

**Tech Stack:** Python 3.14, 標準ライブラリのみ(re, json, html, difflib, pathlib, argparse), pytest。

## Global Constraints

- 設計は `_dev/plan/ai-tone-design.md`。この計画はその第1段のみを実装する。第2段(検出器)は作らない。
- 被覆率が閾値未満なら比較に進まず被覆率を報告して終了する。既定閾値 `0.80`。
- owner が承認していない対は辞書に入らない。黙って入る経路を作らない。
- 文体ではないと判定された対も判定つきで残す。捨てない。
- 辞書は `~/.claude/tone-dict/`、成果物ごとに 1 ファイル。git 追跡下に置かない。
- 対の捏造をしない。控えが無い / 構成ごと作り直された場合は「採取不能」と記録して終了する。
- 実証済み規則は 2 つのみ。`**` は markdown のみ、em dash は全 kind。それ以外の規則を推測で足さない。
- house の script 慣例に従う: shebang、用途を書いた module docstring、argparse の subcommand、標準ライブラリのみ。

## Files

| Path | Role |
|------|------|
| `skills/ai-tone/SKILL.md` | 読む agent 向けの手順。仕分けの提案と owner 承認の段取り |
| `skills/ai-tone/scripts/extract.py` | 取り出し(md / html body / html attr / js string)+ 被覆率 gate |
| `skills/ai-tone/scripts/pair.py` | 生成直後と手直し後の対応付け |
| `skills/ai-tone/scripts/rules.py` | house 辞書と指摘の生成 |
| `skills/ai-tone/scripts/score.py` | 3 列の仕分けと辞書下書きの書き出し |
| `skills/ai-tone/_dev/decisions.md` | append-only の判断台帳 |
| `skills/ai-tone/_dev/tests/test_extract.py` | 取り出しと被覆率 |
| `skills/ai-tone/_dev/tests/test_pair.py` | 対応付け |
| `skills/ai-tone/_dev/tests/test_rules.py` | 指摘 |
| `skills/ai-tone/_dev/tests/test_score.py` | 3 列 |
| `skills/ai-tone/_dev/fixtures/sample.md` | markdown の fixture |
| `skills/ai-tone/_dev/fixtures/sample_before.html` | JS 文字列と属性を含む HTML |
| `skills/ai-tone/_dev/fixtures/sample_after.html` | 上を手直しした版 |
| `registry.toml` | `[skills.ai-tone]` を追加 |
| `skills/hallmark/SKILL.md` | Step 7 に受け渡しの 1 行(最後の task) |

---

### Task 1: extract.py ── 取り出しと被覆率 gate

**Files:**
- Create: `skills/ai-tone/scripts/extract.py`
- Create: `skills/ai-tone/_dev/decisions.md`(この task で作る。Task 5 は追記するだけ)
- Create: `skills/ai-tone/_dev/fixtures/sample.md`
- Create: `skills/ai-tone/_dev/fixtures/sample_before.html`
- Test: `skills/ai-tone/_dev/tests/test_extract.py`

**Interfaces:**
- Consumes: なし
- Produces: `kana_count(s: str) -> int`、`segments(text: str) -> list[str]`、`extract_markdown(text: str) -> tuple[list[dict], int]`、`extract_html(text: str) -> tuple[list[dict], int]`、`extract(path) -> list[dict]`、`analyze(path) -> dict`、`coverage(total_kana: int, extracted_kana: int) -> float`、定数 `MIN_COVERAGE = 0.80`。unit は `{"kind": str, "addr": str, "text": str}` で kind は `"md"` / `"html-body"` / `"html-attr"` / `"js-string"` のいずれか。
- 抽出器は `(重複除去した unit 列, 重複除去する前に取り出した仮名の総数)` を返す。被覆率はこの第2要素で測る。`analyze` は `{"units", "extracted_kana", "total_kana", "coverage"}` を返す。

**この task は一度実装され、実データで欠陥が出たので書き直す。** 前実装 `ac0b6f2` の欠陥:

1. 文字列リテラルの正規表現 `["'\`]([^"'\`\n]{1,400})["'\`]` が開きと閉じに別種の引用符を許し、中身を 1 文字以上要求していた。JSON の空文字列 `""` で引用符の対応がずれ、以降は値ではなく値の間の記号を拾う。実データで 4576 仮名のうち 325 しか取れなかった。
2. 被覆率を重複除去の**後**で測っていた。データ表はキーや `一致` `要確認` を何百回も繰り返すので、正しく取り出しても分子だけが畳まれる。取り出しの完全性は除去前で測る。
3. HTML を正規表現で剥がしていた。この repo の `docs/decisions/` は search-methods Task 3 で同じ正規表現剥がしを `html.parser.HTMLParser` に置き換えた記録を持つ。同じ轍を踏まない。

**射程外を明示する。** JS で DOM を組み立てる mock 資料(静的 HTML には骨組みしか無く、文言は JS の文字列引数にある形)は対象外。標準ライブラリに JS 構文解析器が無いため、信頼できる取り出しができない。被覆率が床を割って `REFUSED` で終わるのが、この場合の**正しい動作**であって不具合ではない。

- [ ] **Step 1: fixture を置く**

`skills/ai-tone/_dev/fixtures/sample.md`:

```markdown
# 見出し

これは説明の文です。次の文も同じ段落にあります。

- **強調された項目**
- ふつうの項目

最後の段落。ここに全角ダッシュ — を入れています。
```

注: 上の `—` は実際の em dash 文字そのものをファイルに書くこと。エスケープ文字列ではない。

`skills/ai-tone/_dev/fixtures/sample_before.html`:

```html
<!doctype html>
<html><head><title>点検アプリ</title></head>
<body>
<h1>担当者ホーム</h1>
<p>担当者の処理状況を表示します。</p>
<img src="x.png" alt="一覧の図">
<input placeholder="ログインIDを入力してください">
<p>&#x30C6;&#x30B9;&#x30C8;の実体参照です。</p>
<script>
const MSG = "受付フォルダから本日分を取り込みました。";
const WARN = '要確認：登記事項証明書が見当たりません。';
const N = 42;
</script>
</body></html>
```

- [ ] **Step 2: 失敗するテストを書く**

`skills/ai-tone/_dev/tests/test_extract.py`:

```python
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import extract


def test_kana_count_counts_only_kana():
    assert extract.kana_count("あいuえお123漢字") == 4


def test_markdown_units_are_sentences():
    units = extract.extract(FIXTURES / "sample.md")
    texts = [u["text"] for u in units]
    assert "これは説明の文です。" in texts
    assert all(u["kind"] == "md" for u in units)
    assert all(u["addr"].startswith("md:") for u in units)


def test_html_extracts_body_attr_and_js_strings():
    units = extract.extract(FIXTURES / "sample_before.html")
    kinds = {u["kind"] for u in units}
    assert kinds == {"html-body", "html-attr", "js-string"}
    texts = [u["text"] for u in units]
    assert "担当者の処理状況を表示します。" in texts
    assert "一覧の図" in texts
    assert "ログインIDを入力してください" in texts
    assert "受付フォルダから本日分を取り込みました。" in texts
    assert "要確認：登記事項証明書が見当たりません。" in texts


def test_html_resolves_entities():
    units = extract.extract(FIXTURES / "sample_before.html")
    assert any("テスト" in u["text"] for u in units)


def test_js_numeric_literals_are_not_units():
    units = extract.extract(FIXTURES / "sample_before.html")
    assert all(u["text"].strip() != "42" for u in units)


def test_full_extraction_meets_coverage_floor():
    got = extract.analyze(FIXTURES / "sample_before.html")
    assert got["coverage"] >= extract.MIN_COVERAGE


def test_empty_string_literal_does_not_desync_the_scan():
    """空文字列で引用符の対応がずれた ac0b6f2 の回帰テスト。

    実データではこの 1 行の欠陥で 4576 仮名のうち 325 しか取れなかった。
    空文字列のあとに続く値が拾えることを直接に固定する。
    """
    src = ('<html><body><script>\n'
           'const D = {"名前": "山田", "役職": "", "判定": "一致", "備考": "確認済み"};\n'
           '</script></body></html>')
    units, _ = extract.extract_html(src)
    texts = [u["text"] for u in units]
    for expected in ("山田", "一致", "確認済み", "名前", "判定", "備考"):
        assert expected in texts, expected


def test_coverage_counts_occurrences_not_unique_strings():
    """繰り返しの多いデータ表を取りこぼしと誤認しないことの回帰テスト。

    同じ値が 3 回出る文書は、1 回しか出ない文書と同じ被覆率になるべき。
    重複除去の後で測ると 1/3 に落ちる。

    文字列は必ず仮名を含むものにすること。KANA_RE は平仮名と片仮名しか
    数えないので、`要確認` のような全部漢字の語を使うと k1 も k3 も 0 になり、
    壊れた実装でも `0 == 0` で通る空振りのテストになる(実際に一度そうなった)。
    """
    S = "確認をお願いします"          # 仮名 6 文字を含む
    assert extract.kana_count(S) > 0   # 空振りの再発をここで止める
    once = '<html><body><script>const A = ["%s"];</script></body></html>' % S
    thrice = ('<html><body><script>const A = ["%s", "%s", "%s"];'
              '</script></body></html>' % (S, S, S))
    u1, k1 = extract.extract_html(once)
    u3, k3 = extract.extract_html(thrice)
    assert len(u1) == len(u3) == 1        # 対応付けに渡る unit は畳まれたまま
    assert k1 == extract.kana_count(S)
    assert k3 == 3 * k1                   # 被覆率の分子は出現数を数える


def test_script_body_is_not_counted_as_body_text():
    """script の中身が本文に混ざらない(html.parser が境界を持つ)。"""
    src = ('<html><body><p>本文です。</p>'
           '<script>const X = "スクリプトの値";</script></body></html>')
    units, _ = extract.extract_html(src)
    body = [u["text"] for u in units if u["kind"] == "html-body"]
    assert "本文です。" in body
    assert all("スクリプトの値" not in t for t in body)
```

- [ ] **Step 3: テストが落ちることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_extract.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'extract'`

- [ ] **Step 4: extract.py を書く**

`skills/ai-tone/scripts/extract.py`:

```python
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
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

MIN_COVERAGE = 0.80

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
    return text, extract_html(text)


def extract(path):
    """対応付けに渡す unit 列。被覆率が要るなら analyze を使う。"""
    _raw, (units, _k) = _extract_both(path)
    return units


def analyze(path):
    raw, (units, extracted) = _extract_both(path)
    total = kana_count(raw)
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
    if args.out:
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
    r.add_argument("--out", default=None)
    r.add_argument("--min-coverage", type=float, default=MIN_COVERAGE,
                   dest="min_coverage")
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: テストが通ることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_extract.py -q`
Expected: PASS, 7 passed

- [ ] **Step 6: CLI を実データで一度動かす**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 scripts/extract.py run "~/Downloads/<顧客提案資料>.html"`
Expected: **REFUSED、終了コード 2**。この資料は JS で DOM を組み立てる mock で、静的 HTML には仮名 186 しか無く、文言は JS の文字列引数にある。射程外として弾かれるのが正しい動作。床を下げてこれを通そうとしないこと。

数値そのものは実装後に実測して記録する。参考として、書き直し前の実装は 0.068、正規表現の同期ずれを直すと 0.140、被覆率を重複除去の前で測ると 0.606 だった。

`skills/ai-tone/_dev/decisions.md` を新規に作り、次の内容で記録する(Task 5 はこのファイルに追記する)。

```markdown
# ai-tone decisions

## 2026-07-29 被覆率の床を 0.80 に置き、JS 描画資料を射程外とした

この gate が要るのは、調査中に body だけを見て 186/8281(2%)しか読めていない状態で
「指摘 0 件 = 綺麗」と報告しかけたため。人が気付いたのではなく仮名を数え直して偶然
気付いた。機械で止める。

実データ(顧客提案資料(JS 描画の業務APPモック))に対する実測値: <coverage と終了コードを書く>

この資料は静的 HTML が骨組みだけ(html.parser で得た本文の仮名は 186)で、文言は
JS の文字列引数にある。標準ライブラリに JS 構文解析器が無いため信頼して読めない。
REFUSED は正しい動作であり、床を下げて通す対象ではない。markdown と静的 HTML の
成果物では動く。

書き直し前の実装 ac0b6f2 の欠陥と、それぞれを直した後の実測:
- 文字列リテラル正規表現が空文字列 "" で引用符の対応を失う  0.068
- それを直す                                              0.140
- 被覆率を重複除去の前で測る                                0.606
```

- [ ] **Step 7: commit**

```bash
cd ~/harness/agent-harness
git add skills/ai-tone/scripts/extract.py
git commit -m "feat(ai-tone): extraction layer with coverage floor

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

注: `_dev/` は gitignore 対象なので fixture と test は commit されない。これは house の既定であり、この計画では変更しない。

---

### Task 2: pair.py ── 対応付け

**Files:**
- Create: `skills/ai-tone/scripts/pair.py`
- Create: `skills/ai-tone/_dev/fixtures/sample_after.html`
- Test: `skills/ai-tone/_dev/tests/test_pair.py`

**Interfaces:**
- Consumes: `extract.extract`、unit 形 `{"kind","addr","text"}`
- Produces: `PAIR_THRESHOLD = 0.6`、`pair(before: list[dict], after: list[dict], threshold: float = PAIR_THRESHOLD) -> dict`。戻り値は `{"unchanged": list[dict], "changed": list[dict], "added": list[dict], "removed": list[dict]}` で、`changed` の各要素は `{"before": dict, "after": dict, "ratio": float}`。
- `unchanged` に入るのは**手直し前側の unit だけ**。文字列が同一なので手直し後側の unit は新しい情報を持たず、後段(`score.py`)が突き合わせるのも手直し前側の `addr` 空間である。したがって保存則はこう述べる: 手直し前の unit はすべて `unchanged` / `changed.before` / `removed` のいずれか 1 つに、オブジェクトとして 1 度だけ現れる。手直し後の unit は `changed.after` / `added` のいずれかに現れるか、同一文として `unchanged` の相手に消費される。
- 返す unit は呼び出し側の dict そのもの。複製や再構築をしない(後段が同一性で突き合わせる)。

- [ ] **Step 1: 手直し後の fixture を置く**

`skills/ai-tone/_dev/fixtures/sample_after.html`:

```html
<!doctype html>
<html><head><title>点検アプリ</title></head>
<body>
<h1>担当者ホーム</h1>
<p>担当者の対応状況を表示します。</p>
<img src="x.png" alt="一覧の図">
<input placeholder="ログインIDを入力してください">
<p>&#x30C6;&#x30B9;&#x30C8;の実体参照です。</p>
<p>あとから足した段落です。</p>
<script>
const MSG = "受付フォルダから本日分を取り込みました。";
const N = 42;
</script>
</body></html>
```

差分の意図: `担当者の処理状況を表示します。` が `担当者の対応状況を表示します。` に書き換わり(changed、類似度 0.867)、`あとから足した段落です。` が追加され(added)、`要確認：登記事項証明書が見当たりません。` が消えた(removed)。

閾値の較正について。当初この fixture は書き換え後を `担当者がいま抱えている案件を出します。` としていたが、`difflib.SequenceMatcher` の類似度は 0.471 で `PAIR_THRESHOLD = 0.6` に届かず、対にならない。人間の目には同じことの言い換えでも、機械には別の文に見える。

閾値を下げるのではなく fixture を直したのは、下げる根拠が無いため。実際の手直しがどの帯域に散らばるかは、この skill が第1段で集めるまで分からない。0.471 という実測は最初の 1 点として `_dev/decisions.md` に残し、較正はデータが溜まってから行う。それまでは対を捏造しない側に倒す。

- [ ] **Step 2: 失敗するテストを書く**

`skills/ai-tone/_dev/tests/test_pair.py`:

```python
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import extract
import pair


def _load():
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    return pair.pair(b, a)


def test_identical_text_is_unchanged():
    res = _load()
    texts = [u["text"] for u in res["unchanged"]]
    assert "受付フォルダから本日分を取り込みました。" in texts
    assert "ログインIDを入力してください" in texts


def test_reworded_sentence_becomes_a_changed_pair():
    res = _load()
    pairs = [(c["before"]["text"], c["after"]["text"]) for c in res["changed"]]
    assert ("担当者の処理状況を表示します。",
            "担当者の対応状況を表示します。") in pairs


def test_a_rewrite_below_threshold_is_not_paired():
    """人間には言い換えでも、閾値に届かなければ対にしない。

    この 2 文の類似度は 0.471。閾値 0.6 を下げれば対になるが、下げる根拠は
    まだ無い(実際の手直しがどの帯域に出るかは第1段が集めるまで不明)。
    対を捏造するより取りこぼす側に倒す、という設計判断をここで固定する。
    """
    b = [{"kind": "md", "addr": "md:0", "text": "担当者の処理状況を表示します。"}]
    a = [{"kind": "md", "addr": "md:0",
          "text": "担当者がいま抱えている案件を出します。"}]
    res = pair.pair(b, a)
    assert res["changed"] == []
    assert [x["text"] for x in res["removed"]] == ["担当者の処理状況を表示します。"]
    assert [x["text"] for x in res["added"]] == ["担当者がいま抱えている案件を出します。"]
    assert res["removed"][0] is b[0]


def test_new_sentence_is_added_not_paired():
    res = _load()
    assert "あとから足した段落です。" in [u["text"] for u in res["added"]]
    assert all(c["after"]["text"] != "あとから足した段落です。"
               for c in res["changed"])


def test_deleted_sentence_is_removed_not_paired():
    res = _load()
    assert "要確認：登記事項証明書が見当たりません。" in [
        u["text"] for u in res["removed"]]


def test_every_before_unit_lands_in_exactly_one_bucket_by_identity():
    """保存則をオブジェクトの同一性で固定する。

    件数だけを見ていると、unit が返り値から消えていても和が合ってしまう
    (実際にレビューでその穴が見つかった)。`is` で数える。
    """
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    res = pair.pair(b, a)
    for u in b:
        hits = (sum(1 for x in res["unchanged"] if x is u)
                + sum(1 for c in res["changed"] if c["before"] is u)
                + sum(1 for x in res["removed"] if x is u))
        assert hits == 1, u["text"]
    assert len(res["unchanged"]) + len(res["changed"]) + len(res["removed"]) == len(b)


def test_after_units_are_returned_by_identity_where_they_appear():
    """手直し後の unit も、返るときは呼び出し側の dict そのもの。

    `unchanged` は手直し前側だけなので、同一文の手直し後 unit はどこにも
    現れない。これは仕様であって取りこぼしではない。
    """
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    res = pair.pair(b, a)
    for c in res["changed"]:
        assert any(v is c["after"] for v in a)
    for v in res["added"]:
        assert any(x is v for x in a)
    unchanged_texts = {u["text"] for u in res["unchanged"]}
    accounted = (len(res["changed"]) + len(res["added"])
                 + len([v for v in a if v["text"] in unchanged_texts]))
    assert accounted == len(a)


def test_dissimilar_pair_below_threshold_is_not_matched():
    b = [{"kind": "md", "addr": "md:0", "text": "犬が走っています。"}]
    a = [{"kind": "md", "addr": "md:0", "text": "会計年度は四月に始まります。"}]
    res = pair.pair(b, a)
    assert res["changed"] == []
    assert len(res["removed"]) == 1
    assert len(res["added"]) == 1
```

- [ ] **Step 3: テストが落ちることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_pair.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'pair'`

- [ ] **Step 4: pair.py を書く**

`skills/ai-tone/scripts/pair.py`:

```python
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
```

- [ ] **Step 5: テストが通ることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_pair.py -q`
Expected: PASS, 6 passed

- [ ] **Step 6: commit**

```bash
cd ~/harness/agent-harness
git add skills/ai-tone/scripts/pair.py
git commit -m "feat(ai-tone): sentence pairing between draft and edited artifact

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: rules.py ── house 辞書と指摘

**Files:**
- Create: `skills/ai-tone/scripts/rules.py`
- Test: `skills/ai-tone/_dev/tests/test_rules.py`

**Interfaces:**
- Consumes: unit 形 `{"kind","addr","text"}`
- Produces: `RULES: list[dict]`(各要素 `{"id","kinds","pattern","note"}`)、`flag(units: list[dict], rules: list[dict] = RULES) -> list[dict]`。flag の各要素は `{"rule": str, "addr": str, "kind": str, "text": str, "match": str, "note": str}`。

- [ ] **Step 1: 失敗するテストを書く**

`skills/ai-tone/_dev/tests/test_rules.py`:

```python
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import rules

EM = "—"


def test_only_two_proven_rules_exist():
    """推測で規則を足さない。増やす時は decisions に根拠を書いてから。"""
    assert [r["id"] for r in rules.RULES] == ["R001", "R002"]


def test_bold_rule_fires_on_markdown():
    units = [{"kind": "md", "addr": "md:0", "text": "これは**強調**です。"}]
    got = rules.flag(units)
    assert [f["rule"] for f in got] == ["R001"]
    assert got[0]["match"] == "**強調**"


def test_bold_rule_does_not_fire_on_html():
    """HTML では ** が <strong> になっており出現しない。"""
    units = [{"kind": "html-body", "addr": "html-body:0",
              "text": "これは**強調**です。"}]
    assert [f["rule"] for f in rules.flag(units)] == []


def test_emdash_rule_fires_on_every_kind():
    """em dash は記法ではなく文字なので HTML でも markdown でも出る。"""
    for kind in ("md", "html-body", "html-attr", "js-string"):
        units = [{"kind": kind, "addr": kind + ":0",
                  "text": "前" + EM + "後"}]
        assert [f["rule"] for f in rules.flag(units)] == ["R002"], kind


def test_clean_text_produces_no_flags():
    units = [{"kind": "md", "addr": "md:0", "text": "ふつうの文です。"}]
    assert rules.flag(units) == []


def test_flag_carries_addr_and_note():
    units = [{"kind": "md", "addr": "md:7", "text": "これは**強調**です。"}]
    f = rules.flag(units)[0]
    assert f["addr"] == "md:7"
    assert f["kind"] == "md"
    assert f["note"]
```

- [ ] **Step 2: テストが落ちることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_rules.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'rules'`

- [ ] **Step 3: rules.py を書く**

`skills/ai-tone/scripts/rules.py`:

```python
#!/usr/bin/env python3
"""ai-tone の house 辞書: 実証済みの規則だけを持ち、指摘を出す。

    rules.py run <units.json> [--out flags.json]

初日の辞書は 2 件しかない。どちらも owner の CLAUDE.md に既にあり、かつ
外部の実装(blader/humanizer の型 #14 と #15、31.7k star)が独立に同じ結論に
達しているため、推測ではなく検証済みとして扱える。

他人の禁止語リストをここに流し込まないこと。実測では、既存の日本語 preset
(textlint-rule-preset-ai-writing, 96 パターン)を owner の実物 5 本に当てて
0 件だった。当たらない辞書を積むと、指摘が出ない理由が「綺麗だから」なのか
「見ていないから」なのか区別できなくなる。規則を足すのは、第1段が採った
取りこぼしから根拠が出てからで、その根拠は _dev/decisions.md に書く。
"""
import argparse
import json
import re
import sys
from pathlib import Path

ALL_KINDS = ["md", "html-body", "html-attr", "js-string"]

RULES = [
    {
        "id": "R001",
        "kinds": ["md"],
        "pattern": r"\*\*[^*\n]+\*\*",
        "note": "`**` の太字強調。house 規則(CLAUDE.md)。"
                "markdown の記法なので HTML では出現しない。",
    },
    {
        "id": "R002",
        "kinds": ALL_KINDS,
        "pattern": "—",
        "note": "em dash。house 規則(CLAUDE.md)。"
                "記法ではなく文字なので、どの形式でも出る。",
    },
]


def flag(units, rules=RULES):
    """unit 列に辞書を当てて指摘を返す。1 unit が複数の規則に当たることもある。"""
    out = []
    for r in rules:
        pat = re.compile(r["pattern"])
        for u in units:
            if u["kind"] not in r["kinds"]:
                continue
            for m in pat.finditer(u["text"]):
                out.append({
                    "rule": r["id"],
                    "addr": u["addr"],
                    "kind": u["kind"],
                    "text": u["text"],
                    "match": m.group(0),
                    "note": r["note"],
                })
    return out


def cmd_run(args):
    units = json.loads(Path(args.units).read_text(encoding="utf-8"))["units"]
    got = flag(units)
    print("rules    : %d" % len(RULES))
    print("flags    : %d" % len(got))
    for f in got:
        print("  [%s] %s  %s" % (f["rule"], f["addr"], f["match"]))
    if args.out:
        Path(args.out).write_text(
            json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="apply the house dictionary to units")
    r.add_argument("units")
    r.add_argument("--out", default=None)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: テストが通ることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_rules.py -q`
Expected: PASS, 6 passed

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/ai-tone/scripts/rules.py
git commit -m "feat(ai-tone): house dictionary with the two proven rules

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: score.py ── 3 列の仕分けと辞書の下書き

**Files:**
- Create: `skills/ai-tone/scripts/score.py`
- Test: `skills/ai-tone/_dev/tests/test_score.py`

**Interfaces:**
- Consumes: `pair.pair` の戻り値、`rules.flag` の戻り値
- Produces: `score(flags: list[dict], paired: dict) -> dict` → `{"hit": list[dict], "false_positive": list[dict], "miss": list[dict]}`。`draft_ledger(artifact: str, captured_at: str, cov: float, flags: list[dict], paired: dict, scored: dict) -> dict`。`write_ledger(ledger: dict, dest_dir: pathlib.Path) -> pathlib.Path`。定数 `TONE_DICT = Path.home() / ".claude" / "tone-dict"`。

仕分けの定義:
- hit: 指摘が付いた文が書き換わり、指摘した文字列が書き換え後から消えている
- false_positive: 指摘が付いたのに文が変わっていない、または書き換わっても指摘した文字列が残っている
- miss: 書き換わったのに指摘が付いていなかった対

- [ ] **Step 1: 失敗するテストを書く**

`skills/ai-tone/_dev/tests/test_score.py`:

```python
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import score

EM = "—"


def _unit(addr, text, kind="md"):
    return {"kind": kind, "addr": addr, "text": text}


def test_flag_on_a_fixed_sentence_is_a_hit():
    before = _unit("md:0", "前" + EM + "後の説明です。")
    after = _unit("md:0", "前と後の説明です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": before["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert res["false_positive"] == []
    assert res["miss"] == []


def test_flag_on_an_untouched_sentence_is_a_false_positive():
    u = _unit("md:0", "前" + EM + "後の説明です。")
    paired = {"unchanged": [u], "changed": [], "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": u["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["false_positive"]] == ["R002"]
    assert res["hit"] == []


def test_flag_surviving_the_rewrite_is_a_false_positive():
    before = _unit("md:0", "前" + EM + "後の説明です。")
    after = _unit("md:0", "前" + EM + "後の話です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": before["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["false_positive"]] == ["R002"]
    assert res["hit"] == []


def test_unflagged_rewrite_is_a_miss():
    before = _unit("md:0", "担当者の処理状況を表示します。")
    after = _unit("md:0", "担当者がいま抱えている案件を出します。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.5}],
        "added": [], "removed": []}
    res = score.score([], paired)
    assert len(res["miss"]) == 1
    assert res["miss"][0]["before"]["text"] == before["text"]


def test_ledger_pairs_start_pending_and_carry_the_six_fields():
    before = _unit("md:0", "あ。")
    after = _unit("md:0", "い。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.5}],
        "added": [], "removed": []}
    scored = score.score([], paired)
    led = score.draft_ledger("art.html", "2026-07-29", 0.95, [], paired, scored)
    assert led["pairs"][0]["status"] == "pending"
    for field in ("before", "after", "kind", "reason", "layer",
                  "general", "source"):
        assert field in led["pairs"][0]
    assert led["pairs"][0]["kind"] is None
    assert led["pairs"][0]["source"] == "art.html"


def test_write_ledger_lands_one_file_per_artifact(tmp_path):
    led = {"artifact": "a/b/c.html", "captured_at": "2026-07-29", "pairs": []}
    p = score.write_ledger(led, tmp_path)
    assert p.parent == tmp_path
    assert p.suffix == ".json"
    assert "c" in p.name and "2026-07-29" in p.name
    assert json.loads(p.read_text(encoding="utf-8"))["artifact"] == "a/b/c.html"


def test_write_ledger_refuses_to_overwrite(tmp_path):
    led = {"artifact": "c.html", "captured_at": "2026-07-29", "pairs": []}
    score.write_ledger(led, tmp_path)
    try:
        score.write_ledger(led, tmp_path)
    except FileExistsError:
        return
    raise AssertionError("既存の台帳を黙って上書きしてはいけない")


def test_distinct_artifacts_sharing_a_stem_do_not_collide(tmp_path):
    """別の成果物が同じ台帳名に落ちないこと。

    stem だけで名前を作ると `a/c.html` と `b/c.md` が衝突し、2 本目が
    上書き拒否で止まる。拒否は同じ成果物の採り直しのためのもので、
    別物の衝突に使うと捕獲が「もう採点済み」に見えて止まる。
    """
    a = {"artifact": "a/c.html", "captured_at": "2026-07-29", "pairs": []}
    b = {"artifact": "b/c.md", "captured_at": "2026-07-29", "pairs": []}
    pa = score.write_ledger(a, tmp_path)
    pb = score.write_ledger(b, tmp_path)
    assert pa != pb
    assert json.loads(pa.read_text(encoding="utf-8"))["artifact"] == "a/c.html"
    assert json.loads(pb.read_text(encoding="utf-8"))["artifact"] == "b/c.md"


def test_deleted_flagged_sentence_is_a_hit():
    """文ごと消された指摘は hit。指摘した文字列は成果物から出て行った。"""
    u = _unit("md:0", "前" + EM + "後の説明です。")
    paired = {"unchanged": [], "changed": [], "added": [], "removed": [u]}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": u["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert res["false_positive"] == []


def test_every_flag_lands_in_exactly_one_bucket():
    """指摘の分割。1 つの文が複数の指摘を持つ場合も取りこぼさない。

    同じ文に 2 つの指摘があり、書き換えで片方だけが消えた場合、
    hit と false_positive に 1 つずつ入り、合計は指摘の数と一致する。
    """
    before = _unit("md:0", "前" + EM + "後の**強調**です。")
    after = _unit("md:0", "前と後の**強調**です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [
        {"rule": "R002", "addr": "md:0", "kind": "md",
         "text": before["text"], "match": EM, "note": "n"},
        {"rule": "R001", "addr": "md:0", "kind": "md",
         "text": before["text"], "match": "**強調**", "note": "n"},
    ]
    res = score.score(flags, paired)
    assert len(res["hit"]) + len(res["false_positive"]) == len(flags)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert [f["rule"] for f in res["false_positive"]] == ["R001"]
    assert res["miss"] == []
```

- [ ] **Step 2: テストが落ちることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/test_score.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'score'`

- [ ] **Step 3: score.py を書く**

`skills/ai-tone/scripts/score.py`:

```python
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
    r.add_argument("--coverage", type=float, default=1.0)
    r.add_argument("--dest", default=None)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: テストが通ることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/ -q`
Expected: PASS, 26 passed(Task 1 の 7 + Task 2 の 6 + Task 3 の 6 + Task 4 の 7)

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/ai-tone/scripts/score.py
git commit -m "feat(ai-tone): three-column scoring and pending ledger draft

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: SKILL.md と配線 ── 手順・registry・辞書の保護

**Files:**
- Create: `skills/ai-tone/SKILL.md`
- Create: `skills/ai-tone/_dev/decisions.md`
- Modify: `registry.toml`(`[skills.ai-tone]` を追加)

**Interfaces:**
- Consumes: Task 1-4 の 4 script
- Produces: 読む agent 向けの手順。`~/.claude/tone-dict/` が git 追跡下に入らないこと。

- [ ] **Step 1: 辞書の置き場が公開面に乗らないことを確かめる**

Run: `cd ~ && git -C ~/.claude rev-parse --is-inside-work-tree 2>&1; grep -n "tone-dict" ~/.claude/.gitignore 2>/dev/null`
Expected: `~/.claude` が git 管理下なら `.gitignore` に `tone-dict/` を追加する。管理下でなければ追加不要で、その事実を `_dev/decisions.md` に記録する。

- [ ] **Step 2: 追跡下だった場合のみ除外を入れる**

```bash
printf '\n# ai-tone: 成果物の実文が入るため追跡しない\ntone-dict/\n' >> ~/.claude/.gitignore
```

- [ ] **Step 3: leak-check を当てて漏れがないことを確かめる**

Run: `cd ~/harness/agent-harness && bash skills/leak-check/leak_scan.sh --help`
Expected: 使い方が出る。`~/.claude/tone-dict/` を明示ファイル群として渡せることを確認し、その呼び出し方を SKILL.md に書く。

- [ ] **Step 4: SKILL.md を書く**

`skills/ai-tone/SKILL.md`:

```markdown
---
name: ai-tone
description: >-
  Capture what the owner actually rewrites in a Japanese deliverable, and score the house
  dictionary against those rewrites, so a prose detector can later be built from real
  corrections instead of someone else's guesses. Runs at hand-off time on anything a person
  will open and read (hallmark hands the prose layer over at its Step 7; markdown reports and
  work-report output arrive directly). Phase 1 only: it captures and scores, it does not yet
  detect. Not for chat answers, and never for rewriting the artifact on its own.
---

# ai-tone

人に見せる成果物の日本語から AI 臭を減らす。第1段は捕獲と採点だけで、検出器は作らない。

設計とその根拠は `_dev/plan/ai-tone-design.md`(agent-harness)。要点だけ再掲する。

- 既存の日本語 preset(96 パターン)を owner の実物 5 本に当てて 0 件だった。他人の推測を
  持ち込まない。
- 完成品が綺麗なのは owner が出す前に手で直しているから。困りごとは残った AI 臭ではなく
  毎回直す手間で、成功は「人が直す回数が減る」こと。
- したがって正解データは owner の手直しであり、それはどこにも記録されていない。捕獲から始める。

## いつ走るか

人が開いて読む物を渡す時。hallmark が視覚成果物の Step 7 から文章の層を渡してくる。
hallmark を経由しない成果物(markdown の報告書、work-report の本文)は直接ここに来る。
会話の出力は対象外。

## 置き場と実行位置(手順に入る前に固定する)

作業の中間物と辞書は別の場所に置く。混ぜると辞書の「成果物ごとに 1 ファイル」が壊れる。

- 中間物(`before.json` / `after.json` / `flags.json` / `pairs.json`): 
  `~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>/`。以下これを `<vault>` と書く。
  gh-seek が `~/research/gh/<topic>/` を使うのと同じ形。
- 辞書(台帳): `~/.claude/tone-dict/`。`score.py` が既定でここに書く。中間物は置かない。

中間物にも成果物の実文が入る。辞書と同じ扱いにする ── git 追跡下に置かず、外に出さない。

コマンドはすべて **この skill のパッケージ直下** から実行する。`scripts/` は相対で、
repo 直下から走らせると別の `scripts/` を指してしまう。

    cd ~/.claude/skills/ai-tone        # 導入済みの場合
    cd <agent-harness>/skills/ai-tone  # repo で作業している場合

## 手順

### 1. 生成直後に控える

成果物ができた時点、owner が直し始める前に控える。

    python3 scripts/extract.py run <artifact> --out <vault>/before.json

被覆率が床(0.80)を割ったら止まる。止まったら owner に被覆率を報告し、比較に進まない。
取り出せていない本文がある状態で「指摘 0 件」を出すと、綺麗なのか見ていないのか区別が
つかなくなる。

### 2. 出す直前に指摘を出す

    python3 scripts/rules.py run <vault>/before.json --out <vault>/flags.json

辞書は初日 2 件しかないので、指摘はほとんど出ない。markdown では 2 規則、HTML では
em dash の 1 規則だけが動く(`**` は HTML に出現しないため)。これは不具合ではなく、
辞書が空であることの正しい表示。

指摘は chat に要約だけ返し、実体はファイルに残す。chat だけに流すとセッション終了で消え、
3 列の採点ができなくなる。

### 3. owner が直す

ここでは何もしない。owner の代わりに書き換えない。

### 4. 渡す直前に突き合わせる

    python3 scripts/extract.py run <artifact> --out <vault>/after.json
    python3 scripts/pair.py run <vault>/before.json <vault>/after.json --out <vault>/pairs.json
    python3 scripts/score.py run --flags <vault>/flags.json --pairs <vault>/pairs.json \
        --artifact <artifact> --captured-at <YYYY-MM-DD> --coverage <被覆率>

3 列が出る。

- hit: その規則は生きている
- false_positive: 規則を弱めるか外す。根拠を `_dev/decisions.md` に書く
- miss: 新しい規則の種。辞書が育つのはここ

### 5. 仕分けを提案し、owner の承認を取る

台帳の pair は全て `status: "pending"` で書かれる。読む agent が 1 件ずつ案を出す。

- kind: 文体 / 内容 / 事実
- reason: なぜ直したかを owner の言葉で 1 行
- layer: 語彙 / 文の型 / 段落の運び / 断片の粒度 / 構成
- general: 一般の型か、この文書固有か

owner が確認して初めて `status` を `confirmed` か `rejected` にする。承認されていない
pair は辞書として使わない。黙って confirmed にする経路を作らない。

文体ではないと判定された pair も `rejected` として残す。捨てない。第2段で誤検出を
止める材料になる。

### 6. 採取不能な場合

- 控えが無い: 差分は取れない。取れないと言って終わる。現物から手直しを推測しない。
- 構成ごと作り直された: `pair.py` の changed がほぼ空で added/removed が大量になる。
  この時は `score.py` を走らせない(空に近い台帳を辞書に置くと、採れなかったのか
  何も直されなかったのかが後から区別できなくなる)。代わりに `<vault>/uncapturable.json`
  に次の形だけを書いて終わる。辞書(`~/.claude/tone-dict/`)には何も置かない。

      {
        "artifact": "<成果物のパス>",
        "captured_at": "<YYYY-MM-DD>",
        "coverage": <被覆率>,
        "status": "uncapturable",
        "reason": "restructured",
        "counts": {"changed": N, "added": N, "removed": N, "unchanged": N}
      }

  形をここで固定するのは、「記録して終わる」とだけ書くと読み手が独自の schema を
  作ってしまうため。データを捏造しないための skill が、記録の形を捏造させては筋が通らない。
- owner がセッション外で直してそのまま渡した: 控えが残っていれば後から突き合わせられる。
  だから控えは消さない。手順 4 は成果物を渡した後でも走る。

## 辞書

`~/.claude/tone-dict/`、成果物ごとに 1 ファイル。既存ファイルは上書きしない。

repo の外に置くのは成果物が repo をまたぐため。成果物ごとに 1 ファイルにするのは
「その資料の中では他の文は直さなかった」という文脈を保つため。

### 扱い

- 入れるのは書き換わった対だけ。前後の文脈や資料全体は入れない。
- クライアント資料の実文が入る。git 追跡下に置かない。
- 固有名詞は伏せない(伏せると型が見えなくなる)。代わりに辞書を外に出さない。
- 公開の前に leak-check を当てる。

## 第2段へ進む条件

件数では決めない。新しく採った対が既存 entry から予測できる物ばかりになり、
新しい型が 2 回続けて出なかった時点で飽和とみなす。

## これが失敗だと分かる条件

成果物を何本か通した後、採れた対が内容の修正ばかりで文体の修正が 1 件も無い場合。
その時に言えるのは「owner が感じている AI くささは文章の書き換えとして現れていない」で、
文章検出器を作る前提が消える。その時は第2段に進まず、そう報告する。

## 触らない線

- owner の代わりに成果物を書き換えない。指摘して終わる。
- 承認されていない pair を辞書として使わない。
- 実証済みでない規則を `rules.py` に足さない。足す時は根拠を `_dev/decisions.md` に書く。
```

- [ ] **Step 5: decisions.md に追記する**

`skills/ai-tone/_dev/decisions.md` は Task 1 が作り、被覆率の実測値を既に持っている。
このファイルは append-only なので、既存の見出しを書き換えず末尾に足す。

```markdown
## 2026-07-29 第1段は捕獲と採点のみ。検出器は作らない

`textlint-rule-preset-ai-writing`(96 パターン)を owner の実物に当てた結果、
docs/views の HTML 4 本と 顧客提案資料(JS 描画の業務APPモック)(仮名 8281)すべてで 0 件。
合成サンプルには 12 件当たるので計器は正しい。仮名 8281 のうち 6913 が `<script>` に
あることも確認し、日本語を含む文字列リテラル 853 本を抜いて当て直しても 0 件だった。

owner の回答: 完成品が綺麗なのは出す前に手で直しているから。よって症例は下書きにあり、
正解データは owner の手直しである。それはどこにも記録されていない(`docs/views/*.html`
はどれも 1 commit)。ゆえに捕獲から始める。

当てる辞書が無い状態で検出器を作ると、空振りする門になる。

## 2026-07-29 規則は 2 件から始める

`**` 禁止と em dash 禁止のみ。どちらも owner の CLAUDE.md に既にあり、blader/humanizer
(31.7k star)の型 #14 #15 が独立に同じ結論に達している。他の 94 パターンは owner の
成果物に対して未検証。

効く範囲が違うことに注意。`**` は markdown の記法なので HTML では出現しない。
em dash は文字なのでどの形式でも出る。

## 2026-07-29 hallmark は編集する

`docs/decisions/2026-07-21-hallmark-wholesale-adoption.md` により、hallmark は repo 内の
`skills/hallmark` に置かれ registry.toml に登録された harness 管理下の vendored skill。
frontmatter description は既に差し替え済みで、本文にも house style の load 記述が
入っている(SKILL.md:363、`references/visual-design.md` は symlink)。同 ledger は
「編集は安い」と明記し、また「別の routing skill を提案したが owner が否定し、
直すのは 1 行だった」経緯も記録している。

よって Step 7 に受け渡しの 1 行を足す。別の router skill は作らない。
```

- [ ] **Step 6: registry.toml に登録する**

`registry.toml` の `[skills.ai-wiki]` の直前(アルファベット順)に追加:

```toml
[skills.ai-tone]
source = "skills/ai-tone"
targets = ["claude", "codex"]
```

- [ ] **Step 7: 全テストが通ることを確かめる**

Run: `cd ~/harness/agent-harness/skills/ai-tone && python3 -m pytest _dev/tests/ -q`
Expected: PASS, 26 passed

- [ ] **Step 8: commit**

```bash
cd ~/harness/agent-harness
git add skills/ai-tone/SKILL.md registry.toml
git commit -m "feat(ai-tone): run steps, registry entry, tone-dict handling

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: hallmark からの受け渡し(最後の 1 手)

**Files:**
- Modify: `skills/hallmark/SKILL.md`(Step 7 / slop-test の記述の直後)

**Interfaces:**
- Consumes: Task 5 で登録済みの `ai-tone` skill
- Produces: なし(配線のみ)

この task を最後に置くのは、先に入れるとまだ動かない skill を指す行が残るため。

- [ ] **Step 1: 差し込む位置を特定する**

Run: `cd ~/harness/agent-harness && grep -n "slop-test.md" skills/hallmark/SKILL.md | head -3`
Expected: `384:- [\`slop-test.md\`](references/slop-test.md) — **strictly Step 7, after Build.**` を含む行が出る。

- [ ] **Step 2: 1 行足す**

`skills/hallmark/SKILL.md` の該当行の直後に追加:

```markdown
- **Prose layer — hand off to `ai-tone` after the gates.** The 58 gates and the six-axis critique cover the visual surface only; none of them looks at the wording. Once Step 7 passes and before the artifact goes to the person, run the `ai-tone` skill on it. It applies the house prose dictionary, records what it flagged, and later scores those flags against what the owner actually rewrote. It never rewrites the artifact itself. This line is a house addition, not upstream — carry it forward on any re-sync from `github.com/nutlope/hallmark`.
```

- [ ] **Step 3: 文字数の上限に触れていないことを確かめる**

Run: `cd ~/harness/agent-harness && python3 -c "
import re,sys
t=open('skills/hallmark/SKILL.md',encoding='utf-8').read()
m=re.search(r'^description:\s*(.*?)^---', t, re.S|re.M)
print('description chars:', len(m.group(1).strip()) if m else 'not found')"`
Expected: 1024 未満(Codex の上限。ledger が過去に donor がこれを破ったと記録している)。今回の追加は本文であって frontmatter ではないので、値は変わらないはず。

- [ ] **Step 4: skill の検証を通す**

Run: `cd ~/harness/agent-harness && python3 scripts/skillctl.py validate`
Expected: `ai-tone` と `hallmark` を含む全 skill が VALID。落ちたら frontmatter を直してから再実行する(過去に `version` が許可キーでないことで hallmark が弾かれた前例がある)。

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/hallmark/SKILL.md
git commit -m "feat(hallmark): hand the prose layer to ai-tone after Step 7

House addition on vendored content; carry forward on re-sync.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## 第1段の完了条件

- `python3 -m pytest skills/ai-tone/_dev/tests/ -q` が 26 passed
- `extract.py` を実データ(顧客提案資料(JS 描画の業務APPモック))に当てて被覆率が出る
- `~/.claude/tone-dict/` が git 追跡下にない
- hallmark の Step 7 から ai-tone への受け渡しが 1 行入っている
- 成果物を 1 本通して、台帳が 1 ファイルできる(pair は全て pending)

## 第1段では作らないもの

- 検出器(第2段)。辞書が飽和してから。
- `rules.py` への規則追加。取りこぼしから根拠が出てから、decisions に書いてから。
- 成果物の自動書き換え。ai-tone は指摘して終わる。
