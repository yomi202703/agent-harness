# 検索クエリ構築 102 本のカタログ 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 102 本の論文を「実行に何が要るか」で棚に並べ、多重タグを付けた日本語カタログ `_dev/archive/views/search-methods-catalog.html` を、データファイルから再現可能に生成する。

**Architecture:** データ(`catalog/*.jsonl`)と表示(`build_catalog.py`)を分ける。棚とタグの語彙は `catalog/vocab.py` に 1 箇所だけ定義し、検証器・生成器・監査プロンプトがすべてそこを参照する。61 本の実行可能性判定は grok に出し、付与の監査も grok に出す。main loop は付与と組み立てだけを持つ。

**Tech Stack:** Python 3(標準ライブラリのみ)、grok CLI(`grok-4.7`、`--effort high`、`--always-approve`)、`design/predelivery.py` と `design/perception_gate.py`。

## Global Constraints

- 出力の日本語。`**` 太字は使わない。em-dash は使わない(`──` は可)。
- 数字は一次ファイルから計算する。会話やこれまでのレポートの値を転記しない。
- `skills/*/_dev/` は `.gitignore:8` により追跡されない。したがってスクリプトとデータは
  コミットされない。コミット対象は `_dev/archive/views/search-methods-catalog.html` と
  `_dev/archive/superpowers/` 配下のみ。各 Task の commit ステップはこれに従う。
- grok の起動は必ず `--always-approve` を付ける。付けないと 0.2.112 以降は
  untrusted folder でツール呼び出しが `Cancelled` になり、出力が空のまま exit 0 になる
  (`docs/decisions/units/d-ah-20260726-010.md`)。
- grok worker には追記型の出力契約を渡す。1 件確定するごとに `>>` で 1 行追記させ、
  最後にまとめて書かせない(`d-ah-20260726-009`)。
- 棚は 1 論文 1 つ。タグは 4 軸それぞれ 0 個以上。クエリ操作タグは最低 1 つ。
- 「ここでは実行できない」は費用の判定であって論文の価値の判定ではない。この一文を
  判定プロンプトと出力ドキュメントの両方に入れる。

**基準パス:**
- 作業ディレクトリ `skills/search-methods/_dev/experiments/2026-07-27-adopt/`(以下 `$E`)
- リポジトリ root `~/harness/agent-harness`

---

## File Structure

| ファイル | 責務 |
| --- | --- |
| `$E/catalog/vocab.py` | 棚 6 種とタグ 4 軸の語彙。唯一の定義元 |
| `$E/catalog/validate.py` | `assign.jsonl` と `exec-61.jsonl` の検証。網羅と語彙の 2 点 |
| `$E/catalog/test_catalog.py` | vocab / validate / build のテスト |
| `$E/catalog/exec-61.jsonl` | 61 本の実行可能性判定(grok 出力を正規化したもの) |
| `$E/catalog/assign.jsonl` | 102 本の棚とタグ |
| `$E/catalog/build_catalog.py` | jsonl から HTML を生成 |
| `_dev/archive/views/search-methods-catalog.html` | 成果物。追跡される唯一のファイル |

---

## Task 1: 語彙と検証器

**Files:**
- Create: `$E/catalog/vocab.py`
- Create: `$E/catalog/validate.py`
- Test: `$E/catalog/test_catalog.py`

**Interfaces:**
- Produces: `vocab.SHELVES` (dict: id -> 日本語ラベル), `vocab.TAGS` (dict: 軸名 -> tuple[str]),
  `validate.check_assign(rows, all_ids) -> list[str]`(エラー文字列のリスト、空なら合格),
  `validate.check_exec(rows, expected_ids) -> list[str]`

- [ ] **Step 1: 失敗するテストを書く**

```python
# $E/catalog/test_catalog.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vocab, validate


def test_shelves_are_six_and_ordered():
    assert list(vocab.SHELVES) == ["s1", "s2", "s3", "s4", "s5", "s6"]
    assert vocab.SHELVES["s1"].startswith("LLM だけで")


def test_tag_axes():
    assert set(vocab.TAGS) == {"op", "slot", "failure", "portability"}
    assert "書き換え" in vocab.TAGS["op"]
    assert "触らない" in vocab.TAGS["op"]


def test_check_assign_flags_missing_paper():
    rows = [{"id": "2604.01417", "shelf": "s1", "op": ["書き換え"],
             "slot": [], "failure": [], "portability": []}]
    errs = validate.check_assign(rows, {"2604.01417", "2604.02431"})
    assert any("2604.02431" in e for e in errs)


def test_check_assign_flags_unknown_shelf_and_tag():
    rows = [{"id": "x", "shelf": "s9", "op": ["書き換え"],
             "slot": [], "failure": [], "portability": []},
            {"id": "y", "shelf": "s1", "op": ["存在しないタグ"],
             "slot": [], "failure": [], "portability": []}]
    errs = validate.check_assign(rows, {"x", "y"})
    assert any("s9" in e for e in errs)
    assert any("存在しないタグ" in e for e in errs)


def test_check_assign_requires_one_op_tag():
    rows = [{"id": "x", "shelf": "s1", "op": [], "slot": [],
             "failure": [], "portability": []}]
    errs = validate.check_assign(rows, {"x"})
    assert any("op" in e for e in errs)


def test_check_exec_requires_three_valued_verdict():
    rows = [{"id": "x", "verdict": "MAYBE", "why": "..."}]
    errs = validate.check_exec(rows, {"x"})
    assert any("MAYBE" in e for e in errs)
```

- [ ] **Step 2: テストが落ちることを確認**

Run: `cd $E/catalog && python3 -m pytest test_catalog.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'vocab'`

- [ ] **Step 3: 最小の実装を書く**

```python
# $E/catalog/vocab.py
"""棚とタグの唯一の定義元。

検証器・生成器・grok に渡すプロンプトがすべてここを読む。二重定義すると、
片方だけ直したときに検証を通る不正なデータが生まれる。
"""

SHELVES = {
    "s1": "LLM だけで今週試せる",
    "s2": "索引か統計を自分で持つ必要がある",
    "s3": "訓練かラベルか production ログが要る",
    "s4": "人間が手順の一部",
    "s5": "クエリを書き換えないが判断に効く",
    "s6": "この設定には移せない",
}

SHELF_NOTE = {
    "s5": "軸が違う。棚1から4は費用の判定、棚5は役割の判定。混ざっていることを承知で採る",
    "s6": "費用の判定であって、論文の価値の判定ではない",
}

TAGS = {
    "op": ("書き換え", "語を足す", "分解", "返りで直す", "候補選択", "ベクトル", "触らない"),
    "slot": ("投げる前", "投げた後", "計画", "人に訊く", "経路選択"),
    "failure": ("語彙の噛み合わせ", "複数条件の取りこぼし", "近傍が違う",
                "言い換えすぎて逸れる", "対話の文脈落ち", "網羅不足", "軌跡の失敗"),
    "portability": ("boolean 索引に載る", "密索引が要る", "訓練が要る"),
}
```

```python
# $E/catalog/validate.py
"""assign.jsonl と exec-61.jsonl の検証。

網羅(1 本も落ちていないか)と語彙(勝手な棚やタグが混ざっていないか)の 2 点だけを見る。
判定の中身の正しさは検証できない。それは監査(Task 4)の仕事。
"""
import vocab

EXEC_VERDICTS = ("そのまま実行できる", "部品を1つ落とせば実行できる", "ここでは実行できない")


def check_assign(rows, all_ids):
    errs = []
    seen = set()
    for r in rows:
        pid = r.get("id")
        if pid in seen:
            errs.append(f"{pid}: 重複")
        seen.add(pid)
        if r.get("shelf") not in vocab.SHELVES:
            errs.append(f"{pid}: 未知の棚 {r.get('shelf')!r}")
        for axis, allowed in vocab.TAGS.items():
            got = r.get(axis, [])
            if not isinstance(got, list):
                errs.append(f"{pid}: {axis} が list でない")
                continue
            for t in got:
                if t not in allowed:
                    errs.append(f"{pid}: {axis} に未知のタグ {t!r}")
        if not r.get("op"):
            errs.append(f"{pid}: op タグが 1 つもない")
    for missing in sorted(all_ids - seen):
        errs.append(f"{missing}: assign にない")
    for extra in sorted(seen - all_ids):
        errs.append(f"{extra}: 対象外の id が assign にある")
    return errs


def check_exec(rows, expected_ids):
    errs = []
    seen = set()
    for r in rows:
        pid = r.get("id")
        seen.add(pid)
        if r.get("verdict") not in EXEC_VERDICTS:
            errs.append(f"{pid}: 未知の判定 {r.get('verdict')!r}")
        if not (r.get("why") or "").strip():
            errs.append(f"{pid}: why が空")
    for missing in sorted(expected_ids - seen):
        errs.append(f"{missing}: exec 判定がない")
    return errs
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd $E/catalog && python3 -m pytest test_catalog.py -v`
Expected: PASS(6 件)

- [ ] **Step 5: コミット**

`$E` は `.gitignore` により追跡されないため、この Task にコミットするファイルはない。
`git status --short` を実行し、出力が空(または無関係な変更のみ)であることを確認して次へ進む。

---

## Task 2: 61 本の実行可能性判定

**Files:**
- Create: `$E/catalog/exec61-prompt-1.md`, `-2.md`, `-3.md`
- Create: `$E/catalog/exec-61.jsonl`
- Create: `$E/catalog/methods61.md`(判定対象の一覧、生成物)

**Interfaces:**
- Consumes: `validate.check_exec`
- Produces: `exec-61.jsonl`、1 行 1 論文で `{"id","verdict","why"}`

- [ ] **Step 1: 判定対象の一覧を生成する**

```python
# $E/catalog/make_methods61.py
"""61 本の判定対象一覧を作る。phaseA で OFF_TARGET になったものが対象。

本文由来の手順をそのまま載せる。要旨は載せない。要旨だけで判定すると、
2026-07-27 に 6 割が反転した失敗をもう一度踏む。
"""
import json, os
E = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/..")
G = os.path.abspath(E + "/../../goldset/cs-IR-2026Q2")
V = json.load(open(f"{E}/phaseA/verdicts.json"))["phaseA"]
T = {json.loads(l)["id"]: json.loads(l)["title"] for l in open(f"{G}/raw/slice.jsonl")}
off = [p for p, v in sorted(V.items()) if v["target"] == "OFF_TARGET"]
with open(f"{os.path.dirname(os.path.abspath(__file__))}/methods61.md", "w") as fh:
    for n, p in enumerate(off, 1):
        fh.write(f"## {n}. {p}\n{T[p]}\n\n{V[p]['procedure']}\n\n"
                 f"full text: {G}/fulltext/{p}.txt\n\n")
print(len(off))
```

Run: `cd $E/catalog && python3 make_methods61.py`
Expected: `61`

- [ ] **Step 2: 判定プロンプトを 3 本作る**

基準節は `$E/phaseA2/prompt-1.md` の
`# The test, stated once so it is applied the same way every time` 以降を逐語で使う。
書き換えない。41 本と 61 本が違う物差しで測られると棚が意味を失うため。

```bash
cd $E/catalog
for n in 1 2 3; do
  { echo "Judge whether each method can be executed in this setting. These 61 were"
    echo "never judged for executability: an earlier pass stopped at calling them"
    echo "off target, and that call rested on a definition the owner never ratified."
    echo "\"Cannot be executed here\" is a statement about cost in this setting, never"
    echo "about the paper's value."
    echo
    echo "The methods: $PWD/methods61.md"
    echo "61 entries, each with the title, the procedure taken from the full text,"
    echo "and a path to the full text if you need it."
    echo
    echo "Take entries whose number mod 3 equals $((n % 3)), counting from 1."
    echo
    sed -n '/# The test, stated once/,$p' ../phaseA2/prompt-1.md \
      | sed "s#out-1.md#$PWD/out-$n.md#"
    echo
    echo "Output contract: APPEND one line per method to $PWD/out-$n.md with a shell"
    echo ">> as you settle it. Never accumulate and write at the end."
    echo "Line format, pipe separated, exactly three fields:"
    echo "  <arxiv id> | そのまま実行できる|部品を1つ落とせば実行できる|ここでは実行できない | <why in one line>"
  } > exec61-prompt-$n.md
done
wc -l exec61-prompt-*.md
```

Expected: 3 ファイル、それぞれ 30 行前後

- [ ] **Step 3: grok を 3 体走らせる**

```bash
cd ~/harness/agent-harness
for n in 1 2 3; do
  grok --always-approve -m grok-4.7 --effort high --output-format json \
    --prompt-file skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/exec61-prompt-$n.md \
    > skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/exec61-raw-$n.json 2>&1 &
done
wait
```

Expected: `out-1.md` から `out-3.md` が生成され、3 本合計で 61 行

- [ ] **Step 4: jsonl に正規化して検証する**

```python
# $E/catalog/normalize_exec.py
"""grok の 3 本の出力を 1 本の jsonl にする。行の取りこぼしを検証で捕まえる。"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate
H = os.path.dirname(os.path.abspath(__file__))
E = os.path.abspath(H + "/..")
V = json.load(open(f"{E}/phaseA/verdicts.json"))["phaseA"]
expected = {p for p, v in V.items() if v["target"] == "OFF_TARGET"}
rows = []
for f in sorted(glob.glob(f"{H}/out-*.md")):
    for line in open(f):
        p = [x.strip() for x in line.split("|")]
        if len(p) >= 3 and re.fullmatch(r"\d{4}\.\d{4,5}", p[0]):
            rows.append({"id": p[0], "verdict": p[1], "why": "|".join(p[2:])})
errs = validate.check_exec(rows, expected)
with open(f"{H}/exec-61.jsonl", "w") as fh:
    for r in rows:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"rows={len(rows)} expected={len(expected)}")
print("errors:", *errs, sep="\n  ") if errs else print("errors: none")
sys.exit(1 if errs else 0)
```

Run: `cd $E/catalog && python3 normalize_exec.py`
Expected: `rows=61 expected=61` と `errors: none`、exit 0。
足りない行があれば、その id だけを渡して該当の grok を再実行してから再度走らせる。

- [ ] **Step 5: コミット**

追跡ファイルなし。`git status --short` が空であることを確認して次へ。

---

## Task 3: 102 本に棚とタグを付ける

**Files:**
- Create: `$E/catalog/assign.jsonl`
- Create: `$E/catalog/check_assign.py`

**Interfaces:**
- Consumes: `validate.check_assign`, `exec-61.jsonl`, `phaseA2/out-*.md`
- Produces: `assign.jsonl`、1 行 1 論文で
  `{"id","shelf","op":[],"slot":[],"failure":[],"portability":[],"ja":["3行の日本語"],"run":"棚1棚2のみ1行"}`

- [ ] **Step 1: 棚の初期値を実行可能性から機械的に作る**

```python
# $E/catalog/seed_assign.py
"""棚の初期値を実行可能性判定から機械的に置く。タグと日本語は main loop が後で書く。

s1/s2/s3 の切り分けは、判定が「そのまま実行できる」でも索引が要るかどうかで割れる。
seed はそこまで決められないので、s1 と s3 と s6 だけ置き、残りは空にして
main loop に判断させる。空のまま検証を通さないのは check_assign の役目。
"""
import json, glob, os, re, sys
H = os.path.dirname(os.path.abspath(__file__))
E = os.path.abspath(H + "/..")
V = json.load(open(f"{E}/phaseA/verdicts.json"))["phaseA"]
a2 = {}
for f in sorted(glob.glob(f"{E}/phaseA2/out-*.md")):
    for line in open(f):
        m = re.match(r'^\s*(\d{4}\.\d{4,5})\s*\|\s*(USABLE_REDUCED|USABLE|NOT_HERE)\b', line)
        if m:
            a2.setdefault(m.group(1), m.group(2))
ex = {json.loads(l)["id"]: json.loads(l)["verdict"] for l in open(f"{H}/exec-61.jsonl")}
SEED = {"USABLE": "s1", "USABLE_REDUCED": "s3", "NOT_HERE": "s6",
        "そのまま実行できる": "s1", "部品を1つ落とせば実行できる": "s3",
        "ここでは実行できない": "s6"}
rows = []
for pid in sorted(V):
    v = a2.get(pid) or ex.get(pid)
    rows.append({"id": pid, "shelf": SEED.get(v, ""), "op": [], "slot": [],
                 "failure": [], "portability": [], "ja": [], "run": ""})
with open(f"{H}/assign.jsonl", "w") as fh:
    for r in rows:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
print(len(rows), "seeded;", sum(1 for r in rows if not r["shelf"]), "with no shelf")
```

Run: `cd $E/catalog && python3 seed_assign.py`
Expected: `102 seeded; 0 with no shelf`

- [ ] **Step 2: 検証器を走らせて、何が足りないかを出す**

```python
# $E/catalog/check_assign.py
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate
H = os.path.dirname(os.path.abspath(__file__))
E = os.path.abspath(H + "/..")
all_ids = set(json.load(open(f"{E}/phaseA/verdicts.json"))["phaseA"])
rows = [json.loads(l) for l in open(f"{H}/assign.jsonl")]
errs = validate.check_assign(rows, all_ids)
missing_ja = [r["id"] for r in rows if len(r.get("ja", [])) != 3]
missing_run = [r["id"] for r in rows if r["shelf"] in ("s1", "s2") and not r.get("run")]
print(f"vocab/coverage errors: {len(errs)}")
for e in errs[:20]:
    print("  ", e)
print(f"ja が 3 行でないもの: {len(missing_ja)}")
print(f"棚1棚2 で run が空のもの: {len(missing_run)}")
sys.exit(1 if (errs or missing_ja or missing_run) else 0)
```

Run: `cd $E/catalog && python3 check_assign.py`
Expected: `vocab/coverage errors: 0`、`ja が 3 行でないもの: 102`、exit 1

- [ ] **Step 3: main loop が 102 本を埋める**

`$E/phaseA/verdicts.json` の `procedure` を読み、1 本ずつ次を決めて `assign.jsonl` を書き換える。

- 棚: seed を出発点にする。seed は s1 / s3 / s6 しか置かないので、索引や統計が要るものを
  s2 へ、人に訊く動作が方法の本体のものを s4 へ、クエリを書き換えないが判断に効くものを
  s5 へ動かす。動かした場合は seed との差分を `catalog/shelf-moves.md` に 1 行ずつ記録する。
- タグ: 4 軸すべてを見る。op は最低 1 つ。複数該当するものは複数付ける。
  既知の複数所属: 2607.20431 は `書き換え` と `返りで直す`、2605.29271 は `書き換え` と
  `語を足す`、2606.13905 は `語を足す` と `返りで直す`、2606.10621 は `書き換え` と
  `語を足す`、2606.28566 は `分解` と `返りで直す`、2605.29307 は `返りで直す` と `計画`、
  2605.00560 は `候補選択` と `返りで直す`。
- ja: 日本語 3 行。本文由来の手順から起こす。要旨からは書かない。
- run: 棚 1 と棚 2 のものだけ、実際に何を走らせることになるかを 1 行。

- [ ] **Step 4: 検証器が通ることを確認**

Run: `cd $E/catalog && python3 check_assign.py`
Expected: すべて 0、exit 0

- [ ] **Step 5: コミット**

追跡ファイルなし。`git status --short` が空であることを確認して次へ。

---

## Task 4: 付与の監査

**Files:**
- Create: `$E/catalog/audit-prompt-1.md`, `-2.md`
- Create: `$E/catalog/audit-1.md`, `audit-2.md`
- Create: `$E/catalog/audit-response.md`

**Interfaces:**
- Consumes: `assign.jsonl`, `vocab.py`
- Produces: 修正済み `assign.jsonl` と、修正しなかった指摘の理由を書いた `audit-response.md`

- [ ] **Step 1: 監査用の資料を作る**

```python
# $E/catalog/make_audit_input.py
"""監査者に渡す資料。main の付与理由は渡さない。

渡すのは、手順テキストと付いた棚・タグだけ。理由を渡すと、監査者は理由の
筋の通り具合を採点してしまい、テキストに対する検査にならない。
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vocab
H = os.path.dirname(os.path.abspath(__file__))
E = os.path.abspath(H + "/..")
V = json.load(open(f"{E}/phaseA/verdicts.json"))["phaseA"]
rows = [json.loads(l) for l in open(f"{H}/assign.jsonl")]
with open(f"{H}/audit-input.md", "w") as fh:
    fh.write("# 棚の定義\n")
    for k, v in vocab.SHELVES.items():
        fh.write(f"- {k}: {v}\n")
    fh.write("\n# タグの定義\n")
    for axis, vals in vocab.TAGS.items():
        fh.write(f"- {axis}: {' / '.join(vals)}\n")
    fh.write("\n# 付与\n")
    for n, r in enumerate(rows, 1):
        fh.write(f"\n## {n}. {r['id']}  棚={r['shelf']}  "
                 f"op={r['op']} slot={r['slot']} failure={r['failure']} "
                 f"portability={r['portability']}\n{V[r['id']]['procedure']}\n")
print(len(rows))
```

Run: `cd $E/catalog && python3 make_audit_input.py`
Expected: `102`

- [ ] **Step 2: 監査プロンプトを 2 本作る**

```bash
cd $E/catalog
for n in 1 2; do
  { echo "You audit an assignment of 102 papers to shelves and tags. You did not make it."
    echo
    echo "Input: $PWD/audit-input.md ── the shelf and tag definitions, then one entry"
    echo "per paper carrying its assigned shelf and tags and the procedure taken from"
    echo "the paper's full text. The assigner's reasoning is deliberately withheld:"
    echo "your job is to check the assignment against the procedure text, not to grade"
    echo "an argument."
    echo
    echo "Take entries whose number mod 2 equals $((n % 2)), counting from 1."
    echo
    echo "For each entry you take, decide whether the procedure text supports the"
    echo "assignment. Report ONLY the ones it does not support. Do not re-assign the"
    echo "whole set; that is not an audit."
    echo
    echo "Two failures to look for specifically, both of which happened in this project"
    echo "on 2026-07-27:"
    echo " - a tag axis applied on one side only, so a paper is excluded by a rule that"
    echo "   another paper was let through on"
    echo " - a shelf that encodes what the assigner thought the paper was ABOUT rather"
    echo "   than what running it would COST here"
    echo
    echo "Output contract: APPEND one line per finding to $PWD/audit-$n.md with a shell"
    echo ">> as you settle it. Never accumulate and write at the end."
    echo "Line format, pipe separated:"
    echo "  <arxiv id> | shelf|op|slot|failure|portability | <what the text supports instead> | <quote from the procedure>"
    echo "When you finish your share, append a final line: DONE | <n> findings"
  } > audit-prompt-$n.md
done
wc -l audit-prompt-*.md
```

Expected: 2 ファイル

- [ ] **Step 3: grok を 2 体走らせる**

```bash
cd ~/harness/agent-harness
for n in 1 2; do
  grok --always-approve -m grok-4.7 --effort high --output-format json \
    --prompt-file skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/audit-prompt-$n.md \
    > skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/audit-raw-$n.json 2>&1 &
done
wait
tail -1 skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/audit-1.md
tail -1 skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/audit-2.md
```

Expected: 両方の末尾に `DONE | <n> findings`

- [ ] **Step 4: 指摘を 1 件ずつ処理する**

指摘ごとに、手順テキストを自分で読み直して、直すか直さないかを決める。
直したものは `assign.jsonl` を書き換える。直さなかったものは `audit-response.md` に
`<id> | 直さない | <理由>` を 1 行で書く。理由なしで棄却しない。

- [ ] **Step 5: 検証器を再実行して通すことを確認**

Run: `cd $E/catalog && python3 check_assign.py`
Expected: すべて 0、exit 0

- [ ] **Step 6: コミット**

追跡ファイルなし。`git status --short` が空であることを確認して次へ。

---

## Task 5: HTML を生成する

**Files:**
- Create: `$E/catalog/build_catalog.py`
- Modify: `$E/catalog/test_catalog.py`(レンダリングのテストを追加)
- Create: `_dev/archive/views/search-methods-catalog.html`

**Interfaces:**
- Consumes: `assign.jsonl`, `vocab.py`, `raw/slice.jsonl`, `fulltext/*.MISSING`
- Produces: `_dev/archive/views/search-methods-catalog.html`

- [ ] **Step 1: 失敗するテストを追加する**

```python
# $E/catalog/test_catalog.py に追記
import build_catalog


def test_card_has_link_and_tags():
    row = {"id": "2604.01417", "shelf": "s1", "op": ["書き換え"], "slot": ["投げる前"],
           "failure": [], "portability": ["boolean 索引に載る"],
           "ja": ["一行目", "二行目", "三行目"], "run": "何を走らせるか"}
    html = build_catalog.card(row, "A Title")
    assert 'href="https://arxiv.org/abs/2604.01417"' in html
    assert "書き換え" in html and "投げる前" in html
    assert "一行目" in html and "三行目" in html
    assert "何を走らせるか" in html


def test_card_omits_run_line_when_absent():
    row = {"id": "x", "shelf": "s3", "op": ["分解"], "slot": [], "failure": [],
           "portability": [], "ja": ["a", "b", "c"], "run": ""}
    html = build_catalog.card(row, "T")
    assert "何を走らせるか" not in html
    assert 'class="run"' not in html


def test_index_groups_by_tag():
    rows = [{"id": "a", "shelf": "s1", "op": ["書き換え"], "slot": [], "failure": [],
             "portability": [], "ja": ["1", "2", "3"], "run": "r"},
            {"id": "b", "shelf": "s1", "op": ["書き換え", "語を足す"], "slot": [],
             "failure": [], "portability": [], "ja": ["1", "2", "3"], "run": "r"}]
    idx = build_catalog.index_by(rows, "op")
    assert idx["書き換え"] == ["a", "b"]
    assert idx["語を足す"] == ["b"]
```

- [ ] **Step 2: テストが落ちることを確認**

Run: `cd $E/catalog && python3 -m pytest test_catalog.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'build_catalog'`

- [ ] **Step 3: 生成器を書く**

`design/templates/editorial.html` の骨格と `design/registers.css` の editorial register を
インライン展開する。トークンは `_dev/archive/views/search-methods-journey.html` の `:root` ブロックを
そのまま使う(同じ register で同じ subject family なので、揃える)。

必須の構成要素:
- 冒頭に、このカタログが何で、何が入っていないかを 3 行
- 棚 5 の軸が違うことの明記(`vocab.SHELF_NOTE`)
- 棚ごとの節。節見出しに件数
- カード: `card(row, title)`
- 本文が取れなかった 6 本の独立ブロック(`fulltext/*.MISSING` から生成、件数の脚注にしない)
- 巻末索引 2 つ: `index_by(rows, "op")` と `index_by(rows, "failure")`
- 表は横罫のみ、id 列に fill と重いインク、リンクは ink 色で hover のみアクセント

- [ ] **Step 4: テストと生成を走らせる**

Run: `cd $E/catalog && python3 -m pytest test_catalog.py -v && python3 build_catalog.py`
Expected: PASS(9 件)、`_dev/archive/views/search-methods-catalog.html` が生成される

- [ ] **Step 5: 再現性を確認する**

```bash
cd ~/harness/agent-harness
md5 _dev/archive/views/search-methods-catalog.html
python3 skills/search-methods/_dev/experiments/2026-07-27-adopt/catalog/build_catalog.py
md5 _dev/archive/views/search-methods-catalog.html
```

Expected: 2 つの md5 が一致

- [ ] **Step 6: コミット**

```bash
cd ~/harness/agent-harness
git add _dev/archive/views/search-methods-catalog.html
git commit -m "search-methods: a catalogue of the 102 papers, shelved by what running them costs

The reader takes these into their own searching, so the first axis is what a
method needs to run rather than what it does to a query. Membership is multiple
tags on four axes, because seven of the papers belong to two families equally and
a single-membership tree had to lie about them. The 61 the earlier pass had
called off target carry the executability judgement they were never given.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: ゲート

**Files:**
- Modify: `_dev/archive/views/search-methods-catalog.html`(ゲートの指摘に応じて)

**Interfaces:**
- Consumes: `_dev/archive/views/search-methods-catalog.html`

- [ ] **Step 1: 機械ゲートを走らせる**

```bash
cd ~/harness/agent-harness
python3 design/predelivery.py _dev/archive/views/search-methods-catalog.html \
  --palette text=#1f1d1a bg=#eae8e4 primary=#2f6b4f accent=#2f6b4f
```

Expected: structure / palette separation / svg が ok。contrast の
`dark text / primary fill` は FAIL が出るが、このページはその組を描画しないので該当しない。
実際に使う組を単体で確認する:

```bash
python3 design/check_contrast.py '#2f6b4f' '#e5e9e4'
python3 design/check_contrast.py '#5f5a53' '#f7f6f3'
```

Expected: 両方 PASS

- [ ] **Step 2: 禁止台帳をチェックリストとして読む**

`harness/global/reference/visual-design.md` の forbidden ledger を上から当てる。
特に、棚が順序を主張していないか(棚 1 から 6 は費用の順であって優劣ではない)、
カードが全部同じ枠になっていないか、状態色を分類に使っていないかの 3 点。

- [ ] **Step 3: 知覚ゲートを走らせる**

```bash
cd ~/harness/agent-harness
python3 design/perception_gate.py _dev/archive/views/search-methods-catalog.html \
  --subject "検索クエリ構築の手法カタログ" \
  --focus "今週試せる棚が最初に来ていること" \
  --entry "表題、次に棚1の見出し" \
  --shape "comparison"
```

- [ ] **Step 4: 知覚ゲートを main 以外に 2 回読ませる**

```bash
S=/tmp/catalog-perc
mkdir -p $S
# gate の出力から REVIEWER PROMPT 節を切り出して $S/perc.txt に置く
grok --always-approve -m grok-4.7 --effort high --output-format json \
  --prompt-file $S/perc.txt > $S/perc-1.json 2>&1
```

Expected: entry が表題、priority の上位に棚 1、shape が comparison。
1 回目が欠陥を返したら直して 2 回目を回す。2 回とも通るまで次へ進まない。

- [ ] **Step 5: 直しがあればコミット**

```bash
cd ~/harness/agent-harness
git add _dev/archive/views/search-methods-catalog.html
git commit -m "search-methods: fix what the blind perception pass read wrong in the catalogue

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Self-Review

**spec の網羅:** spec の各節と Task の対応。

| spec の節 | Task |
| --- | --- |
| 工程1 61 本の判定 | Task 2 |
| 工程2 棚とタグの付与 | Task 3 |
| 工程3 監査 | Task 4 |
| 工程4 HTML 生成 | Task 5 |
| 工程5 ゲート | Task 6 |
| 棚 6 種 | Task 1 `vocab.SHELVES` |
| タグ 4 軸 | Task 1 `vocab.TAGS` |
| 棚 5 の軸が違うことの明記 | Task 1 `vocab.SHELF_NOTE`、Task 5 Step 3 |
| 各項目の形(リンク / 3 行 / run / タグ) | Task 5 Step 1 のテスト |
| 巻末索引 2 つ | Task 5 `index_by` |
| 入れないもの | Task 5 Step 3 の冒頭 3 行 |
| 本文が取れなかった 6 本 | Task 5 Step 3 の独立ブロック |
| 完了条件 5 つ | Task 3 Step 4、Task 4 Step 5、Task 5 Step 5、Task 6 Step 1、Task 6 Step 4 |

**未解決のまま残すもの** は spec の同名節に書かれており、実装で閉じるものではないので
Task を持たない。カタログ本文にその 2 点を書く必要はない(spec の読者向けであって
カタログの読者向けではない)。

**placeholder:** なし。すべての step に実際のコードかコマンドが入っている。

**型の一貫性:** `card(row, title)` と `index_by(rows, axis)` は Task 5 のテストと
Step 3 の記述で同じ名前。`check_assign(rows, all_ids)` と `check_exec(rows, expected_ids)` は
Task 1 の定義と Task 2 / Task 3 の呼び出しで一致。`assign.jsonl` の列は
Task 3 の Interfaces と Task 5 のテストで一致。
