# ASCII 構造ブロック 実装 plan

> For agentic workers: REQUIRED SUB-SKILL: superpowers:subagent-driven-development または superpowers:executing-plans でタスク単位に実行。チェックボックスで進捗管理。

設計: `_dev/plan/ascii-structure-blocks.md`(承認済み、2026-07-23)。

Goal: plan / grill / logic 説明の doc が冒頭で全体の形を見せ、本文は必要な箇所だけ読めばよくなる状態を、global 規律 + reference doc + skill 配線として実装する。

Architecture: 二層。global `harness/global/CLAUDE.md` に常駐する数行の規律(何を置くか、縦基調、アンカー必須、3ノード床)と、`harness/global/reference/ascii-structure.md` に条件付き詳細(3 面の形、密度の退避動線、CJK 幅)。global CLAUDE.md は `scripts/render_harness.py` 経由で `harness/generated/AGENTS.md` に render されるため、Codex 面にも同じ規律が乗る。第三者パッケージ(superpowers)は編集せず、global CLAUDE.md が user instruction として上書きする経路だけを使う。

Tech stack: markdown / Python 3(`scripts/render_harness.py`, `scripts/skillctl.py`, `scripts/harnessctl.py`)/ unittest。

## 地図

```structure
  ┌ T1 規約の家 ────────────┐ 未   ← 現在地
  │ reference + global + 再  │      § Task 1
  │ render                   │
  └──┬──────────────────────┘
     ↓
  ┌ T2 skill 配線 ──────────┐ 未
  │ grill / grill-plan       │      § Task 2
  │ + ivy 参照の修正         │
  └──┬──────────────────────┘
     ↓
  ┌ T3 幅の機械検査(追加) ─┐ 未
  │ check_ascii_width.py     │      § Task 3
  └──┬──────────────────────┘
     ↓
  ┌ T4 記録と後始末 ────────┐ 未
  │ install / decisions/TODO │      § Task 4
  └─────────────────────────┘
```

## Global Constraints(全タスクに適用)

- 第三者パッケージ `~/.claude/plugins/cache/superpowers-dev/` の中身を編集しない。効かせるのは global CLAUDE.md 経由のみ。
- 言語方針: `harness/global/reference/*.md` と `skills/*/SKILL.md` は英語。`_dev/plan/` の doc は日本語。commit message は英語。
- 出力体裁: `**` の bold を使わない。em-dash を使わない(`──` は節の区切りとして可)。
- 既存の日本語 doc を一括翻訳・一括書き換えしない(言語方針の forward-only)。
- `skills/grill` の既存作法(`## Q` 見出し、決まったこと節の分離、精度優先)を変えない。足すのは冒頭ブロックの規約参照のみ。
- ivy アプリ `~/Projects/ivy` には触らない。
- leak-check の pre-commit / pre-push hook を無効化・迂回しない。
- 機械識別子は `mac-main`(`--machine mac-main`)。ホスト名にフォールバックさせない。
- 構造ブロックは開き fence に `structure` の info string を付ける。幅 100 桁(全角 = 2 桁)の規律が縛るのはこのブロックだけで、引用した markdown やコードのブロックは対象外。

---

### Task 1: 規約の家(reference doc 新設 + global CLAUDE.md + 再 render)

Files:
- Create: `harness/global/reference/ascii-structure.md`
- Modify: `harness/global/CLAUDE.md`(新節を「Documentation governance」の後に挿入、および「Conditional detail」一覧に 1 行追加)
- Regenerate: `harness/generated/AGENTS.md`(`render_harness.py` が書く。手で編集しない)

Interfaces:
- Produces: reference doc の path `harness/global/reference/ascii-structure.md`。Task 2 の skill 配線と Task 3 の validator doc 文言がこの path を参照する。
- Produces: global 規律の見出し `## Structure before prose`。Task 4 の decisions がこの見出し名で参照する。

- [ ] Step 1: reference doc を新規作成する

`harness/global/reference/ascii-structure.md` に以下を丸ごと書く(英語)。

````markdown
# ASCII structure blocks

Read this when writing a plan doc, a grill question set, or an explanation of
how some code works. It defines the block that opens such a doc: a fixed-width
drawing that shows the whole shape on one screen, so the body is read only
where the reader decides to read it.

## Why a block and not a rendered diagram

The owner's perceptual reasoning runs well ahead of verbal reasoning, and
processing speed is average. Reading a doc top to bottom is the owner's slowest
path to its shape; seeing the shape laid out in space is the fastest. So the
doc leads with the shape.

Two forms were considered and rejected, for reasons that also tell you when NOT
to reach for them:

- A separate HTML view (an editor surface, a served page). It splits view from
  truth, which imposes freshness management and a server. A block that lives
  inside the same markdown file has neither. The owner ran that split before and
  the standing loop went unused (`_dev/archive/decisions/2026-07-19-ivy-skill-retirement.md`).
- Mermaid. Its layout engine, not the author, decides coordinates, so adding one
  node reshuffles the whole picture and spatial arrangement cannot carry meaning.
  Mermaid is widely used because it renders everywhere, which is distribution,
  not expressiveness. A hand-placed block keeps distribution (terminal, chat,
  diff, any markdown viewer all show the same thing) and returns placement to
  the author.

## Rules

- The main line runs vertically. Only branches that leave the main line and end
  (errors, rejects, logs) go sideways, and each such branch fits on one line.
  A main line growing sideways is the signal to redraw it vertically. Vertical
  space is unbounded; horizontal space is capped at 80 to 100 columns in a
  terminal or a chat pane, and that cap is the only hard wall.
- Open the block with the info string `structure`, so its fence line reads
  ```` ```structure ````. That marks it as a drawing rather than quoted code,
  makes every structure block greppable, and scopes the width rule below to
  drawings only.
- Every line inside a `structure` block stays within 100 display columns, with
  a full-width CJK character counting as 2. Other fenced blocks are unbounded:
  quoted markdown and code have their own reasons to be wide.
- Every node resolves to a place in the body: a heading name (`§ Phase 2`) or a
  `file:line`. A block whose nodes point nowhere sends the reader back to
  reading top to bottom, which defeats the block.
- Fewer than four nodes: write prose instead. A block written as ceremony stops
  being written at all.
- Labels inside boxes and matrix headers are short ASCII identifiers. Japanese
  goes in a legend directly under the block or in the body. Full-width
  characters are two columns wide and not every font honours that exactly, so
  mixing them into a drawn box breaks alignment across environments.

## The three forms

### Plan: the map

Phases chained downward, each carrying its state, the current position, and the
body section that holds it.

```structure
  ┌ P1 base ───────────────┐ done
  │ terminal + multiplexer │      § Phase 1
  └──┬─────────────────────┘
     ↓
▶ ┌ P2 captain ────────────┐ open   ← current
  │ clone / spawn / gate   │      § Phase 2
  └──┬─────────────────────┘
     ↓
  ┌ P3 retire ─────────────┐ open
  │ drop the old runner    │      § Phase 3
  └────────────────────────┘
```

### Grill: the branch board plus the settled list

Open questions expand into their options; settled ones collapse to one line.
Both grow downward only.

Do NOT draw a tree of questions. A grill artifact is a flat set of `## Q`
headings, and what branches is the options under a question, not the questions
themselves. Hang a derived question one level under its parent only when one
actually arises; never as a standing hierarchy.

```structure
open
  Q1  when do we retire the old runner                § Q1
      ├ A at two weeks stable      fast / no undo
      ├ B all six checks pass      slow / safe      ◀ my read
      └ C keep it indefinitely     defers the call
  Q2  where is the crew model pinned                  § Q2
      ├ A settings, forced         certain / blunt   ◀ my read
      └ B spawn convention         precise / unverified

settled
  terminal      → wezterm                    § settled
  strategy      → management layer first
  nix           → deferred (owner)
```

### Logic: the flow

The main line runs down. The legend carries `file:line`, so a block that has
drifted from the source shows up as a reference that no longer resolves.

```structure
      input
       │
       ▼
  ┌──────────┐
  │  parse   │   src/reader.py:41
  └────┬─────┘
       ▼
  ┌──────────┐
  │  gate    │   src/gate.py:88    ← all judgment lands here
  └──┬────┬──┘
     │    └──▶ reject    src/gate.py:140 ──▶ log
     ▼
  ┌──────────┐
  │  emit    │   src/emit.py:12
  └────┬─────┘
       ▼
      output
```

## When density breaks the drawing

The default is a single node-link block. What follows is an escape route, not a
starting point. Do not reach for it before the drawing actually fails.

- 12 nodes or fewer, edges at most 1.5x the node count, within 100 columns:
  stay with node-link.
- Beyond that, or any back edge (a cycle): switch to an adjacency matrix. The
  diagonal becomes the reference line, so marks confined below it read as a
  cleanly layered structure and any mark above it is exactly where the cycle is.
  It also survives width: at four columns per node, 30 nodes fit in 100 columns.
- 50 nodes or so: give up on one drawing and split. Several small per-subsystem
  blocks plus one index.
- The escape is a different form, never a different notation. Density is a limit
  of node-link as a form, so mermaid, D2, or HTML degrade at the same density.

```structure
                 depends on →
             cfg  log  net  db  auth cache sess
  cfg         ·    ·    ·    ·    ·    ·    ·
  log         ●    ·    ·    ·    ·    ·    ·
  net         ●    ●    ·    ·    ·    ·    ·
  auth        ●    ●    ●    ●    ·    ·    ·
  session     ●    ●    ·    ●    ●    ●    ·
```
````

- [ ] Step 2: global CLAUDE.md に新節を挿入する

`harness/global/CLAUDE.md` の「## Documentation governance」節の最後の段落(`File-mediated state/signal traces ...` で終わる段落)の直後、「## Do it yourself」の直前に、以下をそのまま挿入する。

```markdown
## Structure before prose

A plan doc, a grill question set, and an explanation of how code works each
open with an ASCII structure block: the whole shape on one screen, so the body
is read only where the reader decides to read it.

- Open the block with the info string `structure`. The main line runs vertically. Only branches that leave the main line and end (errors, rejects, logs) go sideways, one line each. Every line inside a `structure` block stays within 100 display columns, counting a full-width CJK character as 2.
- Every node resolves to a place in the body: a heading name or `file:line`. A block whose nodes point nowhere sends the reader back to reading top to bottom.
- Fewer than four nodes: write prose. A block written as ceremony stops being written.
- Forms, the density escape route, and the CJK width rule: `harness/global/reference/ascii-structure.md`.
```

- [ ] Step 3: Conditional detail 一覧に 1 行足す

同じファイルの「## Conditional detail (read the reference doc when the topic is in play)」節、`Visual/UI design across surfaces ...` の行の直後に挿入する。

```markdown
- ASCII structure blocks at the head of plan, grill, and logic docs: `ascii-structure.md`.
```

- [ ] Step 4: render 前に stale を確認する

Run: `python3 scripts/render_harness.py --check`
Expected: 終了コード 1、stderr に `STALE ` が出て `harness/generated/AGENTS.md` を含む。これは正常(CLAUDE.md を編集したので生成物が古い)。ここで STALE が出ない場合は Step 2/3 の編集が入っていないので戻る。

- [ ] Step 5: 再 render する

Run: `python3 scripts/render_harness.py`
Expected: `WROTE .../harness/generated/AGENTS.md` が出る。

- [ ] Step 6: 同期を確認する

Run: `python3 scripts/render_harness.py --check`
Expected: 終了コード 0、出力なし。

Run: `grep -c "ascii-structure" harness/generated/AGENTS.md`
Expected: `2`(規律節の末尾ポインタ + Conditional detail の行)。

- [ ] Step 7: 幅を実測する

Run:
```bash
awk 'BEGIN{FS="";inb=0}
     /^```structure$/{inb=1; next}
     /^```$/{if(inb){inb=0}; next}
     inb{w=0; for(i=1;i<=NF;i++){c=$i; if (c ~ /[ -~]/) w+=1; else w+=2}
         if (w>100) print FILENAME":"NR" width="w}' \
  harness/global/reference/ascii-structure.md harness/global/CLAUDE.md
```
Expected: 出力なし。`structure` の付いたブロックだけを見るので、引用した markdown やコードの長い行は対象外。

- [ ] Step 8: 既存テストを通す

Run: `python3 -m unittest discover -s tests`
Expected: `OK`。失敗が出た場合は Task 1 の編集が原因かを切り分ける(`tests/test_render_harness.py` 以外の失敗は Task 1 と無関係の可能性が高い。その場合は `git stash` して同じテストを走らせ、編集前から失敗しているか確認する)。

- [ ] Step 9: commit

```bash
git add harness/global/reference/ascii-structure.md harness/global/CLAUDE.md harness/generated/AGENTS.md
git commit -m "docs: require an ASCII structure block at the head of plan, grill, and logic docs"
```

うまくいかない時:
- Step 6 で `grep -c` が 2 にならない: render_global() が Conditional detail 節を落としている可能性。`grep -n "visual-design" harness/generated/AGENTS.md` で既存行が render されているか確認する。render されているのに新行だけ無ければ挿入位置を誤っているので Step 3 に戻る。
- Step 8 で `tests/test_render_harness.py` が落ちる: 期待値を doc 側に合わせるのではなく、まずテストが CLAUDE.md の内容そのものを固定しているか読む。固定していれば、そのテストの期待値更新も本タスクの一部として同じ commit に含める。

---

### Task 2: skill 配線(grill / grill-plan)と ivy 参照の修正

Files:
- Modify: `skills/grill/SKILL.md`(「## 作法(問い木の書き方)」に 1 項追加、「## 出力の置き場」の ivy 行を差し替え)
- Modify: `skills/grill-plan/SKILL.md`(「## Required header」に 1 項追加)

Interfaces:
- Consumes: Task 1 が作った `harness/global/reference/ascii-structure.md`。
- Produces: なし(後続タスクはこの編集に依存しない)。

- [ ] Step 1: grill に構造ブロックの規約を足す

`skills/grill/SKILL.md` の「## 作法(問い木の書き方)」節、先頭の「質問は見出しにする。」で始まる項目の直前に、以下のバレットを挿入する。

```markdown
- 冒頭に構造ブロックを置く。未決の問いを選択肢ごと展開した「分岐盤」と、決着を1行に畳んだ一覧を、縦にだけ伸ばして先頭に書く。各行は本文の `## Q` 見出しに解決できること。問いが3つ未満なら書かない。形と規律は `harness/global/reference/ascii-structure.md`。問いを木として描かないこと ── 枝分かれしているのは問いでなく選択肢の方で、実際の出力は `## Q` の平坦な並びである。
```

- [ ] Step 2: grill の ivy 参照を現況に直す

同ファイル「## 出力の置き場」節の以下の行を置換する。

置換前:
```markdown
- 人が答える面は ivy(md をそのまま開いて注記を刺せる常駐画面)。この skill は作る側、ivy は読む/書き込む側。
```

置換後:
```markdown
- 人が答える面は md そのもの。owner は問い木ファイルを直接読み、chat か md への追記で答える。専用の常駐画面は持たない(ivy 方法論 skill は 2026-07-19 に退役: `_dev/archive/decisions/2026-07-19-ivy-skill-retirement.md`)。
```

- [ ] Step 3: grill-plan に構造ブロックの規約を足す

`skills/grill-plan/SKILL.md` の「## Required header」節、`Every plan starts with this, filled in:` の直後の fenced block の中、`**方式**:` の行の直後に以下を挿入する。

```markdown
## 地図

<An ASCII structure block: phases chained downward, each with its state, the
current position, and the body section that holds it. Vertical main line,
every node resolving to a section, within 100 display columns. Omit it when
the plan has fewer than four phases. Form and rules:
`harness/global/reference/ascii-structure.md`.>
```

- [ ] Step 4: skill を検証する

Run: `python3 scripts/skillctl.py validate --all`
Expected: 失敗なしで終了(終了コード 0)。

- [ ] Step 5: dangling 参照が残っていないか確認する

Run: `grep -rn "ivy" skills/grill/SKILL.md skills/grill-plan/SKILL.md`
Expected: 出力は Step 2 で入れた退役の 1 行のみ。

- [ ] Step 6: commit

```bash
git add skills/grill/SKILL.md skills/grill-plan/SKILL.md
git commit -m "docs(grill): open question sets and plans with an ASCII structure block; drop the retired ivy pointer"
```

うまくいかない時:
- `skillctl.py validate --all` が本タスクと無関係の skill で落ちる: 対象2本だけを見る手段が無ければ、`git stash` して同じコマンドを走らせ、編集前から落ちているかを確認する。編集前から落ちているなら本タスクの担当外として記録だけ残し、先へ進む。
- Step 3 の挿入位置(fenced block の中)が skillctl の frontmatter 検査と衝突する場合: block の外、`## Required header` 節の末尾に独立した段落として置き、本文で「plan の 地図 節に置く」と書く。

---

### Task 3(追加提案): 幅の機械検査

設計 doc には無い追加です。受け入れ基準4(fenced block 内が 100 桁以内)を目視でなく機械で担保するためのもので、不要なら owner はこの Task ごと落として構いません。落としても Task 1 Step 7 の awk による手動計測は残ります。

Files:
- Create: `scripts/check_ascii_width.py`
- Create: `tests/test_check_ascii_width.py`

Interfaces:
- Produces: `check_ascii_width.main(argv: list[str] | None = None) -> int`。引数はファイル path の並び。開き fence の info string が `structure` のブロックの中の行だけを検査し、表示幅 100 桁超の行があれば stderr に `path:line width=N` を出して 1 を返す。違反が無ければ 0。
- Produces: `check_ascii_width.display_width(text: str) -> int`。East Asian Wide / Fullwidth を 2、それ以外を 1 として数える。

- [ ] Step 1: 失敗するテストを書く

`tests/test_check_ascii_width.py`:

```python
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_ascii_width


class DisplayWidthTest(unittest.TestCase):
    def test_ascii_counts_one_per_char(self):
        self.assertEqual(check_ascii_width.display_width("abc"), 3)

    def test_fullwidth_counts_two(self):
        self.assertEqual(check_ascii_width.display_width("あい"), 4)

    def test_box_drawing_counts_one(self):
        self.assertEqual(check_ascii_width.display_width("┌──┐"), 4)


class MainTest(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".md", delete=False, encoding="utf-8"
        )
        handle.write(text)
        handle.close()
        return handle.name

    def test_long_line_outside_a_block_is_ignored(self):
        path = self.write("x" * 200 + "\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_long_line_inside_a_structure_block_fails(self):
        path = self.write("```structure\n" + "x" * 101 + "\n```\n")
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            self.assertEqual(check_ascii_width.main([path]), 1)
        self.assertIn("width=101", buffer.getvalue())

    def test_structure_block_at_the_limit_passes(self):
        path = self.write("```structure\n" + "x" * 100 + "\n```\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_unmarked_block_is_ignored(self):
        # Quoted markdown and code have their own reasons to be wide.
        path = self.write("```python\n" + "x" * 300 + "\n```\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_structure_block_quoted_inside_a_longer_fence_is_checked(self):
        # A doc that quotes a reference doc wraps it in four backticks; the
        # structure block inside is still a drawing and still bound.
        path = self.write(
            "````markdown\n```structure\n" + "x" * 101 + "\n```\n````\n"
        )
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            self.assertEqual(check_ascii_width.main([path]), 1)
        self.assertIn("width=101", buffer.getvalue())
```

- [ ] Step 2: 落ちることを確認する

Run: `python3 -m unittest tests.test_check_ascii_width -v`
Expected: FAIL。`ModuleNotFoundError: No module named 'check_ascii_width'`。

- [ ] Step 3: 実装する

`scripts/check_ascii_width.py`:

```python
#!/usr/bin/env python3
"""Fail when a structure block exceeds the display-width cap.

The cap exists because a structure block is read in a terminal or a chat pane,
where 80 to 100 columns is the practical ceiling. Prose wraps and survives; a
drawing does not. Only blocks opened with the `structure` info string are
checked, so prose, quoted markdown, and code stay unbounded.
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

LIMIT = 100
MARKER = "structure"


def display_width(text: str) -> int:
    """Columns the text occupies in a monospace cell grid."""
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in text
    )


def violations(path: Path) -> list[tuple[int, int]]:
    """Return (line number, width) for over-wide lines in structure blocks.

    Only a fence carrying the `structure` info string opens a checked block, so
    a doc that quotes a reference doc inside four backticks still has the
    structure block within it checked, while its surrounding quote is not.
    """
    found: list[tuple[int, int]] = []
    fence = 0
    for number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            marker = len(stripped) - len(stripped.lstrip("`"))
            info = stripped[marker:].strip()
            if fence == 0:
                if info == MARKER:
                    fence = marker
                continue
            if marker >= fence and not info:
                fence = 0
                continue
        if fence == 0:
            continue
        width = display_width(line)
        if width > LIMIT:
            found.append((number, width))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    failed = False
    for path in args.paths:
        for number, width in violations(path):
            print(f"{path}:{number} width={width}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] Step 4: 通ることを確認する

Run: `python3 -m unittest tests.test_check_ascii_width -v`
Expected: `OK`(8 tests)。

- [ ] Step 5: 実物に当てる

Run:
```bash
python3 scripts/check_ascii_width.py \
  harness/global/reference/ascii-structure.md \
  harness/global/CLAUDE.md \
  _dev/plan/ascii-structure-blocks.md \
  _dev/plan/ascii-structure-blocks-impl.md
```
Expected: 出力なし、終了コード 0。

- [ ] Step 6: 全体テストを通す

Run: `python3 -m unittest discover -s tests`
Expected: `OK`。

- [ ] Step 7: reference doc から validator を指す

`harness/global/reference/ascii-structure.md` の「## Rules」節、100 桁の項目の末尾に以下を追記する。

```markdown
  Check it with `python3 scripts/check_ascii_width.py <path>...` in agent-harness.
```

Run: `python3 scripts/render_harness.py --check`
Expected: 終了コード 0(reference doc は AGENTS.md に render されないため stale にならない)。stale が出た場合は `python3 scripts/render_harness.py` を走らせて再確認する。

- [ ] Step 8: commit

```bash
git add scripts/check_ascii_width.py tests/test_check_ascii_width.py \
  harness/global/reference/ascii-structure.md
git commit -m "feat: check fenced-block display width for structure blocks"
```

うまくいかない時:
- `east_asian_width` が期待と違う分類を返す文字が出る(box-drawing の一部は環境により Ambiguous "A"): "A" は 1 として数える現行実装のままにする。owner の端末は等幅で box-drawing を 1 桁で描いているため、これが実態に合う。テストの `test_box_drawing_counts_one` がこれを固定している。
- テストの import path 挿入(`sys.path.insert`)が既存テストの流儀と違う場合: `tests/test_render_harness.py` の import の書き方に合わせる。挙動が同じなら流儀を優先する。

---

### Task 4: 反映、記録、後始末

Files:
- Modify: `docs/TODO.md`(P2 項目 1 行を削除)
- Create: `_dev/archive/decisions/2026-07-23-ascii-structure-blocks.md`
- Modify: `docs/STATUS.md`(当セッションの行を追記)

Interfaces:
- Consumes: Task 1 の見出し名 `## Structure before prose` と reference path、Task 2 で直した grill の ivy 行、Task 3 の validator path(Task 3 を落とした場合は該当文を削る)。

- [ ] Step 1: 実行時面へ install する

Run: `python3 scripts/harnessctl.py --machine mac-main install`
Expected: 成功終了。

Run: `python3 scripts/harnessctl.py --machine mac-main audit`
Expected: 全対象が `ok-link`、surface drift なし。

- [ ] Step 2: 実行時の CLAUDE.md に規律が乗ったか確認する

Run: `grep -c "Structure before prose" ~/.claude/CLAUDE.md`
Expected: `1`。

- [ ] Step 3: TODO の該当行を消す

`docs/TODO.md` から以下の 1 行を削除する。

```
- P2: Brainstorm plan-artifact format: md/ascii vs lavish HTML; owner has prior adopt-then-drop history with an HTML planning surface as ivy (`_dev/plan/ade-absorption.md` ブレスト予約) [owner opens the brainstorm]
```

- [ ] Step 4: decisions を 1 本書く

`_dev/archive/decisions/2026-07-23-ascii-structure-blocks.md` を作成する(英語、append-only ledger)。内容は最低限これを含めること。

- The call: markdown stays; the overview is carried by an ASCII structure block at the head of the doc. lavish HTML and mermaid were both considered and declined.
- Why not lavish: a separate view splits view from truth and imposes freshness management plus a server. The prior run of that split (ivy) left a standing loop nobody used, per `2026-07-19-ivy-skill-retirement.md`.
- Why not mermaid: its layout engine owns coordinates, so placement cannot carry meaning and one added node reshuffles the picture. Its popularity is distribution, not expressiveness.
- The perceptual basis the owner supplied (WAIS-IV: PRI 130, VCI 108, PSI 98) and what it implies: lead with shape, read prose selectively.
- What landed: `harness/global/CLAUDE.md` section `## Structure before prose`, `harness/global/reference/ascii-structure.md`, pointers from `skills/grill` and `skills/grill-plan`, and (if Task 3 ran) `scripts/check_ascii_width.py`.
- The retirement condition, carried over from the plan: if the owner skips the block and goes straight to the body, or writers start omitting it, narrow the requirement to docs with eight or more nodes; if it still does not hold, withdraw the rule and record that here.
- Also fixed in passing: `skills/grill/SKILL.md` pointed at ivy as the answering surface, which had been retired on 2026-07-19.

- [ ] Step 5: STATUS を更新する

`docs/STATUS.md` の先頭の日付ブロックに、この作業の 1 行を足す(英語、短く)。

- [ ] Step 6: 受け入れ基準を掃き出す

設計 doc `_dev/plan/ascii-structure-blocks.md` の「受け入れ基準」を上から順に確認し、結果を Step 4 の decisions に書く。

1. Run: `grep -c "Structure before prose" harness/global/CLAUDE.md` → `1`。Run: `grep -c "ascii-structure.md" harness/global/CLAUDE.md` → `2`。Run: `python3 scripts/render_harness.py --check` → 終了コード 0。
2. Run: `test -f harness/global/reference/ascii-structure.md && grep -c "adjacency matrix" harness/global/reference/ascii-structure.md` → `1` 以上。
3. Run: `grep -c "ascii-structure.md" skills/grill/SKILL.md skills/grill-plan/SKILL.md` → 各 `1`。Run: `grep -c "2026-07-19" skills/grill/SKILL.md` → `1`。
4. Run(Task 3 を実施した場合): `python3 scripts/check_ascii_width.py harness/global/reference/ascii-structure.md harness/global/CLAUDE.md _dev/plan/ascii-structure-blocks.md _dev/plan/ascii-structure-blocks-impl.md` → 出力なし。Task 3 を落とした場合は Task 1 Step 7 の awk を同じ 4 ファイルに当てる。
5. これは運用で見る基準なので、この時点では「未測定」と decisions に明記する。判定材料が揃うのは、ノード 3 個以下の doc を実際に書いた時。ここで測ったふりをしない。

- [ ] Step 7: 全体検証

Run: `python3 scripts/render_harness.py --check`
Expected: 終了コード 0。

Run: `python3 -m unittest discover -s tests`
Expected: `OK`。

Run: `bash skills/leak-check/leak_scan.sh --staged`(staged 済みの状態で)
Expected: hit なし、または既知 template の warn のみ。

- [ ] Step 8: commit

```bash
git add docs/TODO.md _dev/archive/decisions/2026-07-23-ascii-structure-blocks.md docs/STATUS.md
git commit -m "docs: record the ASCII structure block decision and clear the brainstorm TODO"
```

うまくいかない時:
- `harnessctl install` が unmanaged collision で止まる: 置換を明示要求せずに強行しない。衝突している path を報告し、owner の判断を仰ぐ(install は環境を書き換えるため、ここは唯一の human gate)。
- `leak_scan.sh --staged` が hit を出す: commit せず、hit の fingerprint を報告する。doc しか触っていないので誤検知の可能性が高いが、判断を自分でしない。

---

## 実行後に残ること(この plan の範囲外)

- dogfood の実測は次に書く grill 出力と plan で行う。既存の日本語 doc に遡って構造ブロックを足すことはしない(言語方針と同じ forward-only)。
- 撤退判断(8 ノード以上に狭める / 規約撤回)は運用してから。判断材料は「owner が本文へ直行しているか」「書く側が省略し始めたか」の 2 点。
