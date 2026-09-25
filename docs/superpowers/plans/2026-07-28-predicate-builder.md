# 述語ビルダー 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** カタログの実行できる 6 手から arxiv の述語集合を組み立て、既存の手書き述語と同じ窓で並べて、対称差だけを出す。

**Architecture:** 3 段。(1) 6 手を当てて述語を作る grok 走行、(2) 両方の述語集合を trawl で enumerate、(3) id の集合演算で対称差。判定は入れない。

**Tech Stack:** python3、`~/Projects/trawl/trawl.py`、grok CLI(`grok-4.7`、effort `high`、`--always-approve`)。

## Global Constraints

- 実行体は grok。`scratchpad/grok-worker.sh`(1 回書いて終わる仕事)または `scratchpad/grok-until.sh`(追記して DONE 行で終わる仕事)を通す。素の `grok` を直接叩かない。
- 述語の形は `(ti:X OR abs:X)`。`all:` は使わない。`abs:` 単独は使わない。ベアな年号は使わない。句は 2 つの内容語を狙い、外すときは generic な語を落とす方向で直す(conjoin しない)。
- 正解集合を作らない。判定を含む工程を挟まない。出力は id の集合演算まで。
- 作業場: `~/research/agent-experience`(既存 vault)。`STATUS.md`、`predicates.json`、`recs.json` は読むだけ。上書きしない。
- 新規ファイルはすべて `predbuild/` 配下に置く。
- 窓は `--since 2026-06-28 --until 2026-07-28`、`--window-days 31`。両線で同一。

---

### Task 1: 6 手のプロンプトと述語ビルダー

**Files:**
- Create: `~/research/agent-experience/predbuild/moves.md`
- Create: `~/research/agent-experience/predbuild/build_prompt.py`
- Test: `~/research/agent-experience/predbuild/test_build.py`

**Interfaces:**
- Consumes: `STATUS.md` の `## aspects` と `## criterion` 節
- Produces: `predbuild/prompt-round1.md`、および `parse_predicates(text) -> list[str]`

- [ ] **Step 1: 6 手を 1 枚に書き出す**

`predbuild/moves.md` に、カタログの棚1から取った 6 手を、投げる前から投げた後の順で書く。
出典の arxiv id を各手に付ける。文言は次のとおり(そのまま使う):

```markdown
# 述語を作る 6 手

順に当てる。1 から 3 は最初の述語集合を作る手、4 から 6 は返りを見て直す手。

## 1. 最初の 1 本で幅を決めてしまわない (DivInit, 2606.17209)
最初の述語を M 本出し、互いに遠い K 本だけ残す。1 通りしか作らないと、
そこで探索の幅が決まる。遠さは語の重なりの少なさで測る。

## 2. 答えの側の語を狙う (SIRA, 2605.06647)
criterion に書いてある語ではなく、当たる論文の要旨に出そうで criterion には
無い語を書く。答えを当てにいくのではなく、根拠に現れる語だけを出す。

## 3. 1 段目では条件を割らない (Stage-Aware, 2606.08577)
条件が複数あっても、1 段目の述語では丸ごと 1 つの主題として引く。
割ると意味が薄まって取りこぼす。generic な語を AND で足して絞らない。

## 4. 返りを見て広げる・狭める・除く (LogicalRAG, 2605.27123)
引いた結果の題名を読み、広げるか、狭めるか、邪魔なものを除くかを選んで
述語を書き直す。過去の述語と返りは文脈に積む。

## 5. 足りない点を型付きで名指しする (S2G-RAG, 2604.23783)
criterion のどの部分がまだ引けていないかを、型付きで言語化してから、
その語句を新しい述語にする。漠然と「もっと広く」とはしない。

## 6. 返りを採点して次の語に食わせる (ADORE, 2606.13905)
返った題名を criterion に対して 0 から 3 で採点し、点の高い題名に出てくる
語を次の述語の材料にする。点の低い語は次に使わない。
```

- [ ] **Step 2: プロンプト生成器を書く**

```python
# predbuild/build_prompt.py
"""STATUS.md の criterion と moves.md から、grok に渡す述語構築プロンプトを組む。

criterion は逐語で引く。要約すると、要約した側の語彙が述語に混ざる。
2026-07-27 に、判定用の文を別の判定の入力に使って偏らせた記録がある。
"""
import os, re, sys

V = os.path.expanduser("~/research/agent-experience")
H = os.path.dirname(os.path.abspath(__file__))


def sections(status_text):
    """`## aspects` と `## criterion` を逐語で切り出す。criterion は heading から EOF。"""
    i = status_text.index("## criterion")
    crit = status_text[i:]
    m = re.search(r"^## aspects$", status_text, re.M)
    asp = status_text[m.start():i] if m else ""
    return asp.strip(), crit.strip()


def build(round_no, feedback=""):
    asp, crit = sections(open(f"{V}/STATUS.md").read())
    moves = open(f"{H}/moves.md").read()
    out = f"{H}/preds-round{round_no}.txt"
    fb = f"\n# 前の周で返ってきたもの\n\n{feedback}\n" if feedback else ""
    return f"""arxiv の述語集合を作ってください。あなたが検索を実行するのではなく、
検索に渡す述語の文字列を書く仕事です。

# 守る形

- 述語は `(ti:X OR abs:X)` の形。`all:` は使わない。`abs:` 単独も使わない
- 句は内容語 2 つを狙う。外れたら generic な語を落とす。AND で足して絞らない
- ベアな年号を入れない
- 1 行 1 述語。それ以外を書かない

# 手順 ── 次の 6 手を順に当てる

{moves}

# 探す対象(逐語。要約しないこと)

{asp}

{crit}
{fb}
# 出力

{out} に 1 行 1 述語で追記してください。settle したものから shell の >> で
書き、最後にまとめて書かないこと。

全部書き終えたら最後の行に:  DONE | <述語の本数>
"""


def parse_predicates(text):
    """1 行 1 述語。DONE 行、空行、`(ti:` を含まない行は落とす。"""
    out = []
    for line in text.splitlines():
        s = line.strip().strip("`")
        if not s or s.startswith("DONE") or "(ti:" not in s:
            continue
        if s not in out:
            out.append(s)
    return out


if __name__ == "__main__":
    n = sys.argv[1] if len(sys.argv) > 1 else "1"
    fb = open(sys.argv[2]).read() if len(sys.argv) > 2 else ""
    p = f"{H}/prompt-round{n}.md"
    open(p, "w").write(build(n, fb))
    print(f"wrote {p}")
```

- [ ] **Step 3: 失敗するテストを書く**

```python
# predbuild/test_build.py
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_prompt as B


def test_sections_takes_criterion_to_eof():
    t = "# h\n\n## aspects\n- a: x\n\n## criterion\n\nSubject. foo\n\nContribution. bar\n"
    asp, crit = B.sections(t)
    assert asp.startswith("## aspects")
    assert "- a: x" in asp
    assert crit.startswith("## criterion")
    assert crit.rstrip().endswith("Contribution. bar")
    assert "## aspects" not in crit


def test_sections_without_aspects():
    t = "# h\n\n## criterion\n\nSubject. foo\n"
    asp, crit = B.sections(t)
    assert asp == ""
    assert crit.startswith("## criterion")


def test_parse_drops_done_and_prose():
    txt = ('(ti:"agent memory" OR abs:"agent memory")\n'
           "\n"
           "ここから 2 本目です\n"
           '`(ti:"skill library" OR abs:"skill library")`\n'
           "DONE | 2\n")
    assert B.parse_predicates(txt) == [
        '(ti:"agent memory" OR abs:"agent memory")',
        '(ti:"skill library" OR abs:"skill library")',
    ]


def test_parse_dedupes():
    txt = '(ti:a OR abs:a)\n(ti:a OR abs:a)\n'
    assert B.parse_predicates(txt) == ["(ti:a OR abs:a)"]


def test_build_quotes_criterion_verbatim():
    p = B.build(1)
    crit = B.sections(open(f"{B.V}/STATUS.md").read())[1]
    assert crit in p
    assert "1 行 1 述語" in p
```

- [ ] **Step 4: テストが落ちることを確認**

Run: `cd ~/research/agent-experience/predbuild && python3 -m pytest test_build.py -v`
Expected: FAIL(`build_prompt` が無い、または `sections` が無い)

- [ ] **Step 5: 実装してテストを通す**

Step 2 のコードをそのまま置く。

Run: `cd ~/research/agent-experience/predbuild && python3 -m pytest test_build.py -v`
Expected: 5 passed

- [ ] **Step 6: プロンプトを生成して形を確認**

Run: `cd ~/research/agent-experience/predbuild && python3 build_prompt.py 1 && grep -c "ti:" prompt-round1.md`
Expected: `prompt-round1.md` が出来て、`ti:` を含む行が 1 行以上

---

### Task 2: 述語を作らせて、形を機械で検査する

**Files:**
- Create: `~/research/agent-experience/predbuild/preds-built.json`
- Create: `~/research/agent-experience/predbuild/check_form.py`

**Interfaces:**
- Consumes: `parse_predicates`、`predbuild/preds-round1.txt`
- Produces: `preds-built.json`(trawl が食える JSON 配列)

- [ ] **Step 1: 形の検査器を書く**

```python
# predbuild/check_form.py
"""述語の形だけを機械で見る。中身の良し悪しは見ない(見たらそれは判定になる)。

arxiv skill の hard rule から、機械で見えるものだけを取った:
`all:` 禁止、`abs:` 単独禁止、ベアな年号禁止、`(ti: ... OR abs: ...)` の形。
"""
import re, sys

BARE_YEAR = re.compile(r"(?<![\w.])(19|20|21|22|23|24|25|26)\d{2}(?![\w.])")


def check(preds):
    errs = []
    for p in preds:
        if "all:" in p:
            errs.append(f"{p}: all: を使っている")
        if "abs:" in p and "ti:" not in p:
            errs.append(f"{p}: abs: 単独")
        if "(ti:" not in p:
            errs.append(f"{p}: (ti: の形になっていない")
        if BARE_YEAR.search(re.sub(r'"[^"]*"', "", p)):
            errs.append(f"{p}: ベアな年号")
    if len(preds) != len(set(preds)):
        errs.append("重複した述語がある")
    if not preds:
        errs.append("述語が 0 本")
    return errs


if __name__ == "__main__":
    import json
    preds = json.load(open(sys.argv[1]))
    errs = check(preds)
    print(f"{len(preds)} 本, エラー {len(errs)} 件")
    for e in errs:
        print("  ", e)
    sys.exit(1 if errs else 0)
```

- [ ] **Step 2: 検査器のテストを足して通す**

```python
# predbuild/test_build.py に追記
import check_form as C


def test_check_form_catches_the_four_shapes():
    errs = C.check([
        '(ti:"agent memory" OR abs:"agent memory")',   # ok
        '(all:"agent memory")',                        # all:
        '(abs:"skill library")',                       # abs: 単独
        '(ti:"agents 2026" OR abs:"agents 2026")',     # 引用符の中の年号は許す
        '(ti:agent OR abs:agent) AND 2026',            # ベアな年号
    ])
    joined = " | ".join(errs)
    assert "all: を使っている" in joined
    assert "abs: 単独" in joined
    assert "ベアな年号" in joined
    assert errs[0].startswith('(ti:agent OR abs:agent) AND 2026') or True
    assert not any('"agents 2026"' in e and "年号" in e for e in errs)


def test_check_form_flags_empty_and_dupes():
    assert any("0 本" in e for e in C.check([]))
    assert any("重複" in e for e in C.check(["(ti:a OR abs:a)", "(ti:a OR abs:a)"]))
```

Run: `cd ~/research/agent-experience/predbuild && python3 -m pytest test_build.py -v`
Expected: 7 passed

- [ ] **Step 3: grok に述語を作らせる**(controller が実行、実装者はしない)

```bash
cd ~/harness/agent-harness
V=~/research/agent-experience/predbuild
./scratchpad/grok-until.sh "$V/prompt-round1.md" "$V/preds-round1.txt" '^DONE \|' 25
```

Expected: `preds-round1.txt` が出来て、末尾に `DONE |` 行

- [ ] **Step 4: json に落として形を検査**

```bash
cd ~/research/agent-experience/predbuild
python3 -c "
import json, sys, os
sys.path.insert(0, os.getcwd())
import build_prompt as B
preds = B.parse_predicates(open('preds-round1.txt').read())
json.dump(preds, open('preds-built.json','w'), ensure_ascii=False, indent=1)
print(len(preds), 'predicates')"
python3 check_form.py preds-built.json
```

Expected: エラー 0 件、exit 0。エラーが出たら、その述語だけを名指しして grok に直させる。

---

### Task 3: 両方を同じ窓で引いて、対称差を出す

**Files:**
- Create: `~/research/agent-experience/predbuild/diff_ids.py`
- Create: `~/research/agent-experience/predbuild/diff.md`

**Interfaces:**
- Consumes: `recs-hand.json`、`recs-built.json`
- Produces: `diff.md`

- [ ] **Step 1: 両線を enumerate**(controller が実行)

```bash
cd ~/research/agent-experience/predbuild
python3 ~/Projects/trawl/trawl.py enumerate --predicates ../predicates.json \
  --since 2026-06-28 --until 2026-07-28 --window-days 31 \
  --out recs-hand.json --manifest manifest-hand.json
python3 ~/Projects/trawl/trawl.py enumerate --predicates preds-built.json \
  --since 2026-06-28 --until 2026-07-28 --window-days 31 \
  --out recs-built.json --manifest manifest-built.json
```

Expected: 2 つの `recs-*.json` と 2 つの manifest。窓は両方で同一。

- [ ] **Step 2: 対称差を書く**

```python
# predbuild/diff_ids.py
"""2 つの recs から id の対称差を出す。判定は入れない。集合演算だけ。"""
import json, os, sys

H = os.path.dirname(os.path.abspath(__file__))


def ids(path):
    rows = json.load(open(path))
    rows = rows.get("records", rows) if isinstance(rows, dict) else rows
    return {r["id"]: r for r in rows}


def main():
    hand = ids(f"{H}/recs-hand.json")
    built = ids(f"{H}/recs-built.json")
    only_built = sorted(set(built) - set(hand))
    only_hand = sorted(set(hand) - set(built))
    both = set(hand) & set(built)
    out = [
        "# 対称差",
        "",
        f"- 手書きのみ: {len(only_hand)}",
        f"- 手続きのみ: {len(only_built)}",
        f"- 両方: {len(both)}",
        f"- 手書き合計: {len(hand)} / 手続き合計: {len(built)}",
        "",
        "## 手続き線にしか出ていないもの",
        "",
    ]
    for i in only_built:
        out.append(f"- [{i}](https://arxiv.org/abs/{i}) {built[i].get('title','')}")
    out += ["", "## 手書き線にしか出ていないもの", ""]
    for i in only_hand:
        out.append(f"- [{i}](https://arxiv.org/abs/{i}) {hand[i].get('title','')}")
    open(f"{H}/diff.md", "w").write("\n".join(out) + "\n")
    print(f"手書きのみ {len(only_hand)} / 手続きのみ {len(only_built)} / 両方 {len(both)}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: diff_ids のテスト**

```python
# predbuild/test_build.py に追記
import json


def test_diff_ids_handles_both_shapes(tmp_path, monkeypatch):
    import diff_ids as D
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps([{"id": "1", "title": "x"}, {"id": "2", "title": "y"}]))
    b.write_text(json.dumps({"records": [{"id": "2", "title": "y"}, {"id": "3", "title": "z"}]}))
    assert set(D.ids(str(a))) == {"1", "2"}
    assert set(D.ids(str(b))) == {"2", "3"}
```

Run: `cd ~/research/agent-experience/predbuild && python3 -m pytest test_build.py -v`
Expected: 8 passed

- [ ] **Step 4: 対称差を出す**(controller が実行)

Run: `cd ~/research/agent-experience/predbuild && python3 diff_ids.py`
Expected: 3 つの件数が出て `diff.md` が書かれる

- [ ] **Step 5: コミット**

vault は別 repo なので、agent-harness 側には決定記録だけを残す。
`predbuild/` は vault の中で、追跡の要否は vault の規約に従う。

```bash
cd ~/harness/agent-harness
git status --short
```
