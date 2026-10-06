# doc 全体を ASCII 構造にする 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** plan / grill / logic の 3 種の doc を「冒頭にブロック 1 枚 + 散文」から「doc 全体が構造で、文が各ノードにぶら下がる」形へ既定を移す。

**Architecture:** 変更は doc 規約のみでコードの挙動は変わらない。実体は 3 ファイル: reference 本体 (`harness/global/reference/ascii-structure.md`) を書き直し、常駐規律 (`harness/global/CLAUDE.md` の `## Structure before prose`) を差し替え、それを消費する 2 つの SKILL.md を追随させる。`scripts/check_ascii_width.py` は無改修で使える ── 節ごとに `structure` fence が残るので、検査対象の抽出ロジックが変わらないため。

**Tech Stack:** markdown, Python 3 (`scripts/render_harness.py`, `scripts/check_ascii_width.py`, `scripts/skillctl.py`, `scripts/harnessctl.py`), pytest.

## Global Constraints

- 言語方針: reference / SKILL.md / decisions / commit message は英語。plan doc と grill 出力と chat は日本語。
- 出力体裁: `**` の bold 強調を使わない。em-dash (—) を使わない。`──` は可。
- 第三者パッケージ (`~/.claude/plugins/cache/superpowers-dev/`) の中身を編集しない。
- 既存の日本語 doc を一括で書き換えない (forward-only)。
- `_dev/archive/decisions/2026-07-23-ascii-structure-blocks.md` は書き換えない。append-only の台帳なので新規 1 本を足す。
- `skills/grill/SKILL.md` の作法 (`## Q` 見出し、決着節の分離、精度優先) は変えない。
- 構造ブロック内の全行は表示幅 100 桁以内 (全角 2 桁換算)。
- 罫線は左と上のみ。右端を閉じない。

---

## File Structure

- `harness/global/reference/ascii-structure.md` (modify, 全面書き直し) ── 形と規律の本体。英語。
- `harness/global/CLAUDE.md` (modify, `## Structure before prose` 節のみ) ── 常駐する数行。
- `harness/generated/AGENTS.md` (generated) ── `render_harness.py` が再生成。手で編集しない。
- `skills/grill/SKILL.md` (modify, 1 行) ── 冒頭ブロック前提の記述を全体構造化へ。
- `skills/grill-plan/SKILL.md` (modify, `## Required header` 節) ── `## 地図` の扱いを変える。
- `_dev/archive/decisions/2026-07-24-whole-doc-ascii-structure.md` (create) ── 上書き決定の記録。
- `docs/STATUS.md` (modify) ── 現況スナップショット。
- `scripts/check_ascii_width.py` ── 無改修。Task 1 で無改修で足りることを実証する。

---

## Task 1: reference 本体の書き直し

**Files:**
- Modify: `harness/global/reference/ascii-structure.md` (全面置換, 現行 151 行)
- Test: `python3 scripts/check_ascii_width.py harness/global/reference/ascii-structure.md`

**Interfaces:**
- Consumes: なし (最初の task)
- Produces: 後続 task が指す節名 ── `## Draw the skeleton first`, `## Rules`, `## The three forms`, `## When density breaks the drawing`。Task 2 の CLAUDE.md と Task 3 の 2 つの SKILL.md はこのファイル path (`harness/global/reference/ascii-structure.md`) を参照する。

- [ ] **Step 1: 現行ファイルの幅検査が通ることを確認する (回帰の基準線)**

Run:
```bash
cd "$(git rev-parse --show-toplevel)"
python3 scripts/check_ascii_width.py harness/global/reference/ascii-structure.md; echo "exit=$?"
```
Expected: `exit=0` (出力なし)

- [ ] **Step 2: ファイルを以下の内容で全面置換する**

`harness/global/reference/ascii-structure.md`:

````markdown
# ASCII structure blocks

Read this when writing a plan doc, a grill question set, or an explanation of
how some code works. Those three kinds of doc are structured end to end: the
doc is the drawing, and the sentences hang off its nodes. A single block at the
head of an otherwise linear doc is the degenerate case. It is correct when the
doc is short and wrong when it is not.

## Why the whole doc, not a block at the head

The owner's perceptual reasoning runs well ahead of verbal reasoning, and
processing speed is average. Reading a doc top to bottom is the owner's slowest
path to its shape; seeing the shape laid out in space is the fastest.

A block at the head got that far and stopped. It still forced a round trip:
read the drawing, jump down into the prose, lose the drawing, scroll back up.
That round trip is the cost being removed here. When the sentences live inside
the structure, seeing the shape and reading the text are one movement.

ASCII carries this where a rendered format does not, for two reasons that have
nothing to do with distribution:

- Inventing a shape costs nothing. There is no styling step, so the shape can
  be chosen per doc rather than picked from a fixed set. Do not reach for a
  template. Draw what this particular doc is.
- Editing is cheap. A shape can be refined in place over several passes, so a
  first draft does not have to be right.

Two rendered forms were considered and rejected, for reasons that also tell you
when NOT to reach for them:

- A separate HTML view (an editor surface, a served page). It splits view from
  truth, which imposes freshness management and a server. The owner ran that
  split before and the standing loop went unused
  (`_dev/archive/decisions/2026-07-19-ivy-skill-retirement.md`).
- Mermaid. Its layout engine, not the author, decides coordinates, so adding
  one node reshuffles the whole picture and spatial arrangement cannot carry
  meaning. Mermaid is widely used because it renders everywhere, which is
  distribution, not expressiveness.

## Draw the skeleton first

Emit the nodes and the lines with no prose in them, and ask the owner once
whether the shape is right. Fill in the prose only after that answer.

Editing ASCII is cheap, but writing a whole doc onto the wrong shape is the one
expensive mistake available here. This step is what prevents it, and it is the
reason the drawing may be chosen freely: the owner sees the choice before it
costs anything.

## Rules

- Box rules are drawn on the left and on the top. Never close the right edge.
  Nothing then has to line up at the end of a line, so a full-width character
  that a font does not render at exactly two columns breaks nothing. This is
  what lets Japanese prose sit inside the structure at all.
- The main line runs vertically. Only branches that leave the main line and end
  (errors, rejects, logs) go sideways, and each such branch fits on one line.
  A main line growing sideways is the signal to redraw it vertically. Vertical
  space is unbounded; horizontal space is capped at 80 to 100 columns in a
  terminal or a chat pane, and that cap is the only hard wall.
- One `structure` fence per section. Markdown headings stay outside the fences.
  Wrapping a whole doc in one fence kills its headings and links; leaving the
  drawing unfenced lets a strict markdown renderer join consecutive lines and
  destroy it.
- Every line inside a `structure` block stays within 100 display columns, with
  a full-width CJK character counting as 2. In Japanese that is about 50
  characters, which is a reasonable line length for prose as well. Other fenced
  blocks are unbounded: quoted markdown and code have their own reasons to be
  wide. Check it with `python3 scripts/check_ascii_width.py <path>...` in
  agent-harness.
- A node that points outside the doc carries `file:line`. A drawing that has
  drifted from the source then shows up as a reference that no longer resolves.
  Nodes do not cross-reference sections of their own doc: the node holds the
  text, so there is nowhere else to send the reader.
- Fewer than four nodes: write prose instead. A block written as ceremony stops
  being written at all.

## The three forms

These are starting points, not templates. The shape is chosen per doc.

### Plan: the map

Phases chained downward, each carrying its state and the sentences that belong
to it.

```structure
▶ P1 base ── done
  │
  │ terminal and multiplexer land first. wezterm only, no fallback path.
  ↓
▶ P2 captain ── open ── current
  │
  │ the captain clones and spawns each crewmate
  │ the gate runs all six checks; a failure sends the work back to P1
  │ └ no retry, by design: a silent retry hides which check failed
  ↓
  P3 retire ── open
  │
  │ drop the old runner. keep its config file.
  ↓
  done
```

### Grill: the branch board plus the settled list

Open questions expand into their options and carry the reasoning under them;
settled ones collapse to one line. Both grow downward only.

Do NOT draw a tree of questions. A grill artifact is a flat set of `## Q`
headings, and what branches is the options under a question, not the questions
themselves.

```structure
open
  Q1  when do we retire the old runner
      ├ A at two weeks stable      fast / no undo
      ├ B all six checks pass      slow / safe      ◀ my read
      └ C keep it indefinitely     defers the call
      │
      │ B costs about a week. A is the only one that cannot be undone,
      │ which is why the read lands on B rather than on speed.

settled
  terminal   → wezterm
  strategy   → management layer first
  nix        → deferred (owner)
```

### Logic: the flow

The main line runs down. Each node carries `file:line`, so a block that has
drifted from the source shows up as a reference that no longer resolves.

```structure
  input
   │
   ▼
  parse ── src/reader.py:41
   │
   │ tolerates a missing trailing newline. everything else is a hard error.
   ▼
  gate ── src/gate.py:88
   │
   │ all judgment lands here. nothing downstream re-decides.
   ├──▶ reject ── src/gate.py:140 ──▶ log
   ▼
  emit ── src/emit.py:12
   │
   ▼
  output
```

## When density breaks the drawing

The default is a single node-link shape. What follows is an escape route, not a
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

An adjacency matrix is the one place a right-hand edge appears, because its
columns must align. Keep its labels to short ASCII identifiers and put any
Japanese in the prose above or below it.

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

- [ ] **Step 3: 幅検査が通ることを確認する (無改修で足りることの実証)**

Run:
```bash
python3 scripts/check_ascii_width.py harness/global/reference/ascii-structure.md; echo "exit=$?"
```
Expected: `exit=0`

- [ ] **Step 4: 既存の幅検査テストが壊れていないことを確認する**

Run:
```bash
python3 -m pytest tests/test_check_ascii_width.py -q
```
Expected: 8 passed

- [ ] **Step 5: 右端を閉じた罫線が新 reference に残っていないことを確認する**

Run:
```bash
grep -n "─┐\|─┘\|─┤\|│ *│" harness/global/reference/ascii-structure.md; echo "exit=$?"
```
Expected: `exit=1` (一致なし)。探しているのは右上・右下の角と右側の縦罫線であって、左端の縦線 `│` 単体ではない。左端の `│` は本文をぶら下げる正規の連結線なので一致してはならない。`exit=0` で行が出た場合、その行は右端を閉じているので Step 2 の内容へ差し戻して直す。

- [ ] **Step 6: Commit**

```bash
git add harness/global/reference/ascii-structure.md
git commit -m "docs: structure the whole doc, not just its head block

The head block still forced a round trip between drawing and prose. Prose
now hangs off the nodes. Box rules are left and top only, so nothing has to
align at the right edge and CJK text can sit inside the structure. Adds the
skeleton-first step and the one-fence-per-section rule.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: 常駐規律の差し替えと再レンダー

**Files:**
- Modify: `harness/global/CLAUDE.md` (`## Structure before prose` 節のみ)
- Generated: `harness/generated/AGENTS.md` (`render_harness.py` が書く。手で編集しない)
- Test: `python3 scripts/render_harness.py --check`

**Interfaces:**
- Consumes: Task 1 が確定させた path `harness/global/reference/ascii-structure.md` と節の存在。
- Produces: 全セッションに注入される 6 行の規律。Task 3 の SKILL.md はこの規律と矛盾しない文言にする。

- [ ] **Step 1: 差し替え前の render が通ることを確認する (回帰の基準線)**

Run:
```bash
python3 scripts/render_harness.py --check; echo "exit=$?"
```
Expected: `exit=0`

- [ ] **Step 2: `## Structure before prose` 節を丸ごと置換する**

`harness/global/CLAUDE.md` の現行 `## Structure before prose` 節 (見出し行から、次の `## Do it yourself` の直前まで) を以下で置換する。`## Do it yourself` 以降は触らない。

```markdown
## Structure before prose

A plan doc, a grill question set, and an explanation of how code works are
structured end to end: the doc is the drawing, and the sentences hang off its
nodes. A single block at the head of an otherwise linear doc is the degenerate
case, correct only when the doc is short.

- Draw the skeleton first (nodes and lines, no prose), ask the owner once whether the shape is right, then fill in the prose. Writing a whole doc onto the wrong shape is the one expensive mistake here.
- The shape is chosen per doc, not picked from a template. ASCII is used because inventing a shape costs nothing and editing it is cheap.
- Box rules go on the left and the top. Never close the right edge: nothing then has to align, which is what lets CJK prose sit inside the structure. The main line runs vertically; only branches that leave it and end (errors, rejects, logs) go sideways, one line each.
- One `structure` fence per section, with markdown headings outside the fences. Every line inside a fence stays within 100 display columns, counting a full-width CJK character as 2.
- Fewer than four nodes: write prose. A node pointing outside the doc carries `file:line`.
- Forms, the density escape route, and the rest: `harness/global/reference/ascii-structure.md`.
```

- [ ] **Step 3: 再レンダーして Codex 面まで反映する**

Run:
```bash
python3 scripts/render_harness.py
python3 scripts/render_harness.py --check; echo "exit=$?"
```
Expected: `exit=0`

- [ ] **Step 4: 生成物に新しい文言が乗ったことを確認する**

Run:
```bash
grep -c "Never close the right edge" harness/generated/AGENTS.md harness/global/CLAUDE.md
```
Expected: 両ファイルとも `1`

- [ ] **Step 5: 参照が生きていることを確認する**

Run:
```bash
python3 scripts/harnessctl.py audit 2>&1 | tail -5
```
Expected: dangling 参照なしで正常終了。`ok-link` の件数が前回記録の 103 から減っていないこと。

- [ ] **Step 6: Commit**

```bash
git add harness/global/CLAUDE.md harness/generated/AGENTS.md
git commit -m "docs: make whole-doc structure the resident rule

Replaces the head-block wording in Structure before prose. Adds the
skeleton-first step, the never-close-the-right-edge rule that makes CJK
prose safe inside a drawing, and one fence per section.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: skill 配線

**Files:**
- Modify: `skills/grill/SKILL.md:34`
- Modify: `skills/grill-plan/SKILL.md:37-43` (`## Required header` 内の `## 地図` 部分)
- Test: `python3 scripts/skillctl.py validate --all`

**Interfaces:**
- Consumes: Task 1 の reference path と `## Draw the skeleton first` 節、Task 2 の常駐規律。
- Produces: なし (末端)。

- [ ] **Step 1: 検証が通ることを確認する (回帰の基準線)**

Run:
```bash
python3 scripts/skillctl.py validate --all 2>&1 | tail -3
```
Expected: 38 skills valid

- [ ] **Step 2: `skills/grill/SKILL.md` の 34 行目を置換する**

現行 34 行目 (`- 冒頭に構造ブロックを置く。…` で始まる 1 行) を以下の 1 行で置換する。他の行は触らない。

```markdown
- 問い木そのものを構造にする。未決の問いを選択肢ごと展開した「分岐盤」と、決着を1行に畳んだ一覧を縦にだけ伸ばし、各問いの検討はその問いの下に線でぶら下げる(開き fence は ```` ```structure ````、節ごとに1枚)。罫線は左と上だけで右端を閉じない ── 日本語をそのまま構造の中に書くための規律。問いが3つ未満なら書かない。まず骨(問いと選択肢だけ)を出して人に形を確かめてから中身を埋める。形と規律は `harness/global/reference/ascii-structure.md`。問いを木として描かないこと ── 枝分かれしているのは問いでなく選択肢の方で、実際の出力は `## Q` の平坦な並びである。
```

- [ ] **Step 3: `skills/grill-plan/SKILL.md` の `## 地図` 部分を置換する**

`## Required header` 節の中の以下 7 行 (37 行目 `## 地図` から 43 行目 `harness/global/reference/ascii-structure.md`.>` まで):

```markdown
## 地図

<An ASCII structure block, fence `structure`: phases chained downward, each
with its state, the current position, and the body section that holds it.
Vertical main line, every node resolving to a section, within 100 display
columns. Omit it when the plan has fewer than four phases. Form and rules:
`harness/global/reference/ascii-structure.md`.>
```

を以下で置換する:

```markdown
## 地図

<An ASCII structure block, fence `structure`: phases chained downward, each
with its state, the current position, and the sentences that belong to it.
The map is not a summary of a prose body below it; the phases below are
written in the same form, one `structure` fence per section, so the reader
never leaves the drawing. Vertical main line, box rules on the left and top
only with the right edge left open, every line within 100 display columns.
Omit it when the plan has fewer than four phases. Draw the skeleton and
confirm the shape with the human before filling in any prose. Form and
rules: `harness/global/reference/ascii-structure.md`.>
```

- [ ] **Step 4: 検証と幅検査を通す**

Run:
```bash
python3 scripts/skillctl.py validate --all 2>&1 | tail -3
python3 scripts/check_ascii_width.py skills/grill/SKILL.md skills/grill-plan/SKILL.md; echo "exit=$?"
```
Expected: 38 skills valid、`exit=0`

- [ ] **Step 5: 冒頭ブロック前提の言い回しが残っていないことを確認する**

Run:
```bash
grep -rn "冒頭に構造ブロック\|block at the head of" skills/ harness/global/CLAUDE.md; echo "exit=$?"
```
Expected: `exit=1` (一致なし)。reference 本体の `A single block at the head` は意図的な記述なので、この grep の対象 (skills/ と CLAUDE.md) には含まれない。

- [ ] **Step 6: Commit**

```bash
git add skills/grill/SKILL.md skills/grill-plan/SKILL.md
git commit -m "docs: point grill and grill-plan at whole-doc structure

Both skills described a block at the head with a prose body under it. The
question board and the phase map are now the doc itself, drawn one fence per
section with the right edge left open, and the skeleton is confirmed with
the human before any prose is written.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: 記録と全数検証

**Files:**
- Create: `_dev/archive/decisions/2026-07-24-whole-doc-ascii-structure.md`
- Modify: `docs/STATUS.md`
- Test: `python3 -m pytest tests/ -q`, `python3 scripts/harnessctl.py audit`

**Interfaces:**
- Consumes: Task 1-3 の全成果。
- Produces: なし (末端)。

- [ ] **Step 1: decisions を新規 1 本書く**

`_dev/archive/decisions/2026-07-24-whole-doc-ascii-structure.md`:

```markdown
# 2026-07-24 The whole doc is the structure, not just its head block

Supersedes `2026-07-23-ascii-structure-blocks.md`, which is left unedited: the
ledger is append-only and the earlier entry is the record of what was tried.

The call (owner, brainstorming session 2026-07-24; design in
`_dev/archive/superpowers/specs/2026-07-23-whole-doc-ascii-structure-design.md`): plan
docs, grill question sets, and logic explanations are structured end to end.
The sentences hang off the nodes of the drawing. A single block at the head of
an otherwise linear doc survives as the degenerate case for short docs.

## Why the head block was not enough

It removed one cost and left another. The reader saw the shape at the top, then
jumped down into the prose, lost the shape, and scrolled back. The round trip
between drawing and text was still there, and scroll cost was the thing the
owner wanted gone. Putting the text inside the structure removes it.

## Why the shape is chosen per doc rather than fixed

Two properties of ASCII that a rendered format does not have. Inventing a shape
costs nothing, because there is no styling step; so the drawing can fit this
doc instead of being picked from a catalogue. And editing is cheap, so a shape
can be refined over passes rather than got right once. Fixing a layout in the
rule would have discarded both. The rule therefore constrains what must not be
re-chosen (vertical main line, four-node floor, 100 columns, `file:line` for
outside references) and leaves the rest to the writer.

The cost of that freedom is landing on a wrong shape after the prose is
written. The skeleton-first step pays it: nodes and lines with no prose, one
question to the owner, then fill.

## Why the right edge is never closed

The 2026-07-23 rule kept Japanese out of the boxes and put it in a legend,
because a full-width character is not exactly two columns in every font and the
right-hand rule would not line up. Whole-doc structure makes that rule
impossible to keep, since the prose has nowhere else to go. Dropping the right
edge dissolves the problem instead of solving it: with nothing to align at the
end of a line, font variance has no effect. Box rules are drawn on the left and
the top only. The one exception is an adjacency matrix, whose columns must
align and whose labels stay ASCII.

## Fence granularity

One `structure` fence per section, with markdown headings outside the fences.
Wrapping a whole doc in one fence kills its headings and links. Leaving the
drawing unfenced lets a strict markdown renderer join consecutive lines. This
choice was made in design rather than by the owner, and it is what keeps
`scripts/check_ascii_width.py` working with no change: the extraction logic
still finds fences carrying the `structure` info string.

## What landed

- `harness/global/reference/ascii-structure.md`: rewritten. Skeleton-first,
  the left-and-top rule, one fence per section, and the three forms redrawn
  with prose inside them.
- `harness/global/CLAUDE.md` section `## Structure before prose`: six lines,
  re-rendered into `harness/generated/AGENTS.md`.
- `skills/grill/SKILL.md` and `skills/grill-plan/SKILL.md`: the question board
  and the phase map are now the doc, not a summary above one.
- `scripts/check_ascii_width.py`: unchanged, and that was verified rather than
  assumed.

## Retirement condition

Replaces the condition carried in the 2026-07-23 entry. Fall back to the
head-block-only form if either holds: the owner starts skipping the structure
and reading only the sentences, or the skeleton-confirmation step turns into a
substantial redraw every time. If the fallback also fails to hold, withdraw the
rule and record that here. ivy's failure mode was a standing artifact nobody
used, and nothing in this change prevents a repeat on its own.
```

- [ ] **Step 2: STATUS の該当段落を差し替える**

`docs/STATUS.md` の 5 行目 (ASCII structure block を説明している段落) を以下で置換する:

```markdown
- Plan docs, grill question sets, and logic explanations are structured end to end: the doc is the drawing and the sentences hang off its nodes, one `structure` fence per section, box rules on the left and top only so CJK prose sits inside safely (`harness/global/CLAUDE.md` section `## Structure before prose`, detail in `harness/global/reference/ascii-structure.md`, wired into `skills/grill` and `skills/grill-plan`, width machine-checked by `scripts/check_ascii_width.py` with no change needed). decisions/2026-07-24-whole-doc-ascii-structure supersedes the 2026-07-23 head-block entry and carries why the shape is chosen per doc and why the right edge is never closed. The skeleton-first confirmation step is the guard against writing a doc onto the wrong shape.
```

- [ ] **Step 3: 全数検証を回す**

Run:
```bash
python3 -m pytest tests/ -q 2>&1 | tail -3
python3 scripts/skillctl.py validate --all 2>&1 | tail -2
python3 scripts/render_harness.py --check; echo "render=$?"
python3 scripts/harnessctl.py audit 2>&1 | tail -3
python3 scripts/check_ascii_width.py \
  harness/global/reference/ascii-structure.md \
  harness/global/CLAUDE.md \
  skills/grill/SKILL.md \
  skills/grill-plan/SKILL.md \
  docs/STATUS.md \
  _dev/archive/decisions/2026-07-24-whole-doc-ascii-structure.md \
  _dev/archive/superpowers/specs/2026-07-23-whole-doc-ascii-structure-design.md \
  _dev/archive/superpowers/plans/2026-07-24-whole-doc-ascii-structure.md; echo "width=$?"
```
Expected: 155 tests pass (Task で新規テストを足していないので件数は同じ)、38 skills valid、`render=0`、audit に drift なし、`width=0`

- [ ] **Step 4: Commit**

```bash
git add _dev/archive/decisions/2026-07-24-whole-doc-ascii-structure.md docs/STATUS.md
git commit -m "docs: record the whole-doc structure decision

Supersedes the 2026-07-23 head-block entry without editing it. Carries why
the shape is chosen per doc, why the right edge is never closed, the fence
granularity call made in design, and the replacement retirement condition.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## 受け入れ基準との対応

- 基準 1 (reference が新形式、右を閉じない規律) → Task 1
- 基準 2 (CLAUDE.md 差し替え、render --check 通過) → Task 2 Step 2-3
- 基準 3 (check_ascii_width が全対象 doc で clean) → Task 4 Step 3
- 基準 4 (新規 plan 1 本が全体構造化されている) → spec `2026-07-23-whole-doc-ascii-structure-design.md` が既に該当 (commit 861e1cb)
- 基準 5 (骨 → 合意 → 本文 が明文化され grill-plan から参照) → Task 1 Step 2 の `## Draw the skeleton first` と Task 3 Step 3

## うまくいかない時

- Task 2 Step 3 の `render_harness.py --check` が落ちる場合、`harness/generated/AGENTS.md` を手で直さない。`harness/global/CLAUDE.md` を直して再レンダーする。生成物は常に再生成で合わせる。
- Task 3 Step 5 の grep が `skills/` で一致を返す場合、置換漏れの行がある。その行を Step 2 または Step 3 の内容へ直す。
- Task 4 Step 3 の pytest が 155 未満を報告する場合、collect エラーを疑う。この計画はテストを削っていないので、件数の減少は必ず異常である。
