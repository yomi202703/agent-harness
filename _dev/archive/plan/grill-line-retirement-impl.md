# grill 動線撤去 実装計画

> 実行者へ: この計画は `superpowers:subagent-driven-development`(推奨)または
> `superpowers:executing-plans` で task 単位に実装する。step は `- [ ]` の checkbox で追う。

目的: 自前の設計・計画・実行 skill 4本(grill / grill-plan / orchestrate / yolo)と、
それに紐づく型付き agent 3体を撤去し、参照していた側を superpowers の skill 名に付け替える。

方針: 撤去は「消す前に記録を逃がす」順序で行う。ledger 退避 → skill 削除 → agent 削除 →
参照の付け替え → 台帳更新 → render と install。各 task は独立に検証コマンドを持ち、
1 task 1 commit。decisions unit だけは規約により単独 commit にする。

対象: markdown(SKILL.md、reference、global doc、四役台帳)、`registry.toml`、
`harness/agents/`。Python コードの変更は無い。

設計書: `_dev/plan/grill-line-retirement-design.md`(commit a4ac675)

## Global Constraints

- 出力体裁: `**` の太字を使わない。em dash(—)を使わない。global CLAUDE.md の
  `## Output style` が skill テンプレートより優先する。
- 言語: model 向け doc(SKILL.md、reference、決定台帳、commit message)は英語。
  human 向け(この計画、`_dev/plan/`、chat)は日本語。
- `skills/*/_dev/` は `.gitignore:7` で無視されている。`git mv` は失敗するので `mv` を使う。
- `docs/TODO.md` と `docs/STATUS.md` の行番号は当てにしない。並行セッションが同じツリーを
  編集しうるため、対象は本文の文字列で特定する。
- 共有 working tree で走る。別セッションが同じ tree を同時に編集しており、`docs/TODO.md`
  ほか十数パスに未 commit の変更がある。規約は `harness/global/reference/parallel-claude-sessions.md`。
  `git add -A` と `git add <ディレクトリ>` を使わない ── 他セッターの WIP を巻き込む。
  自分のファイルだけを明示パスで `git add` するか、`git commit -- <path>` を使う。
  他セッションが編集中のファイル(`docs/TODO.md`)は private index で自分の hunk だけを
  commit する: `GIT_INDEX_FILE=<tmp> git read-tree HEAD` → `git apply --cached` →
  同じ変数付きで commit → `git reset HEAD -- <paths>` で共有 index を戻す。
- branch を切らない。tree は現在 `arena-skill` にいる。ここで commit する。
- 検証コマンドは `AGENTS.md` に従う。skill 内容やパスを変えたら
  `python3 scripts/skillctl.py validate --all`、registry を変えたら
  `python3 -m unittest discover -s tests`。
- install は必ず machine 識別子を渡す。この Mac は `mac-main`。
- commit message 末尾に `Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>`。

---

## 設計書からの逸脱(実行前に owner の判断が要る1点)

設計書 D 節は TODO の「66 と 72(owner opens the grill)」を won't do として削除する、と
書いた。実物を読み直すと、この2件は grill についての項目ではない。

- 「Grill whether to adopt Kun Chen's Nix/nix-darwin base at all」── 中身は Nix 採用の可否で、
  `cleanup=zap` が brew パッケージを消す衝突が論点。grill は trigger の語でしかない。
- 「context-prepay mechanism grill (veins harvest item 2)」── 中身は構造図を1回生成して
  `--append-system-prompt` で前置きする機構の設計。これも grill は trigger の語。

削除すると実在の作業項目が2件消える。Task 8 では、この2件は削除せず trigger の語だけ
「[owner opens the design]」に書き換える。won't do にするのは grill 自体を対象にした
「Settle the grill intake premise-verification design」1件と、orchestrate/grill-line の2件。

---

## Task 1: skill-local ledger と進行中の問い木を退避する

Files:
- Create: `_dev/archive/skill-retirement-2026-07/grill/`(`skills/grill/_dev/` の中身)
- Create: `_dev/archive/skill-retirement-2026-07/grill-plan/`
- Create: `_dev/archive/skill-retirement-2026-07/orchestrate/`
- Create: `_dev/archive/skill-retirement-2026-07/yolo/`
- Move: `_dev/grill/*.md` → `_dev/archive/grill/`

Interfaces:
- Produces: 退避済みのパス。Task 2 はこれが済んでいることを前提に skill ディレクトリを消す。

- [ ] Step 1: 退避元が存在することを確認する

```bash
cd ~/harness/agent-harness
ls skills/grill/_dev skills/grill-plan/_dev skills/orchestrate/_dev skills/yolo/_dev
ls _dev/grill/
```

期待: `skills/grill/_dev` に `decisions.md` `STATUS.md` `TODO.md` `archive/` `plan/`、
`_dev/grill/` に4本の `.md`。

- [ ] Step 2: skill-local ledger を archive へ移す

`skills/*/_dev/` は gitignore 済みなので `git mv` は使えない。ここでは `cp -R` で複製だけ
しておき、元は Task 2 の `rm -rf` が skill ディレクトリごと消す。先に消さないのは、
Task 2 の関門(退避済みかの確認)がまだ通っていないため。

```bash
cd ~/harness/agent-harness
for s in grill grill-plan orchestrate yolo; do
  mkdir -p "_dev/archive/skill-retirement-2026-07/$s"
  cp -R "skills/$s/_dev/." "_dev/archive/skill-retirement-2026-07/$s/"
done
find _dev/archive/skill-retirement-2026-07/grill -type f | sort
```

期待: `decisions.md` `STATUS.md` `TODO.md` に加え `archive/grill/` 3本と `plan/` 1本。

- [ ] Step 3: 進行中の問い木4本を archive へ移す

```bash
cd ~/harness/agent-harness
git mv _dev/grill/ai-tone-gate.md _dev/archive/grill/ai-tone-gate.md
git mv _dev/grill/grill-intake-premise-verify.md _dev/archive/grill/grill-intake-premise-verify.md
git mv _dev/grill/screenshot-shelf.md _dev/archive/grill/screenshot-shelf.md
mv _dev/grill/repo-knowledge-layer.md _dev/archive/grill/repo-knowledge-layer.md
rmdir _dev/grill
```

`repo-knowledge-layer.md` は untracked なので `git mv` ではなく `mv`。
`git mv` が「not under version control」で失敗した場合は、そのファイルも `mv` に切り替える。

- [ ] Step 4: 退避後の状態を確認する

```bash
cd ~/harness/agent-harness
test ! -d _dev/grill && echo "_dev/grill removed"
ls _dev/archive/grill/ | wc -l
```

期待: `_dev/grill removed` と、`19`(既存15 + 移した4)。

- [ ] Step 5: commit

```bash
cd ~/harness/agent-harness
git add _dev/archive/skill-retirement-2026-07 _dev/archive/grill
git commit -m "archive: freeze the grill-line ledgers and the live question trees

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

pre-commit の leak gate が走る。hit が出たら止めて内容を確認する(退役 ledger は
harness 内部の記述のみのはずなので、hit は想定外)。

---

## Task 2: skill 4本と registry エントリを消す

Files:
- Delete: `skills/grill/` `skills/grill-plan/` `skills/orchestrate/` `skills/yolo/`
- Modify: `registry.toml`(4ブロック)

Interfaces:
- Consumes: Task 1 の退避が完了していること。
- Produces: `scripts/seams.py` が clean を返す状態。

- [ ] Step 1: 退避が済んでいることを再確認する(消す前の最後の関門)

```bash
cd ~/harness/agent-harness
test -f _dev/archive/skill-retirement-2026-07/grill/decisions.md && echo ok-grill
test -f _dev/archive/skill-retirement-2026-07/orchestrate/decisions.md && echo ok-orch
```

期待: `ok-grill` と `ok-orch` の両方。片方でも出なければ Task 1 に戻る。

- [ ] Step 2: skill ディレクトリを消す

```bash
cd ~/harness/agent-harness
git rm -r --quiet skills/grill skills/grill-plan skills/orchestrate skills/yolo
rm -rf skills/grill skills/grill-plan skills/orchestrate skills/yolo
```

`git rm -r` は gitignore された `_dev/` を残すので、続けて `rm -rf` で完全に消す。

- [ ] Step 3: registry.toml の4ブロックを消す

`registry.toml` から次の4ブロックを、直後の空行ごと削除する。

```toml
[skills.grill]
source = "skills/grill"
targets = ["claude", "codex"]

[skills.grill-plan]
source = "skills/grill-plan"
targets = ["claude", "codex"]
```

```toml
[skills.orchestrate]
source = "skills/orchestrate"
targets = ["claude", "codex"]
```

```toml
[skills.yolo]
source = "skills/yolo"
targets = ["claude", "codex"]
```

- [ ] Step 4: registry と filesystem の突合が通ることを確認する

```bash
cd ~/harness/agent-harness
python3 scripts/seams.py; echo "exit=$?"
python3 scripts/skillctl.py validate --all; echo "exit=$?"
```

期待: 両方 `exit=0`。`seams.py` が未登録ディレクトリを報告したら、Step 2 の `rm -rf` が
残骸を残している。

- [ ] Step 5: テストを回す

```bash
cd ~/harness/agent-harness
python3 -m unittest discover -s tests 2>&1 | tail -5
```

期待: `OK`。registry を変えたので AGENTS.md の規則によりこれは必須。

- [ ] Step 6: commit

```bash
cd ~/harness/agent-harness
git add registry.toml
git add -u skills/grill skills/grill-plan skills/orchestrate skills/yolo
git commit -m "retire: remove grill, grill-plan, orchestrate and yolo

The design intake, the plan writer and both execution modes move to the
superpowers plugin. Nothing is grafted onto it.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: 型付き agent 3体を両面から消す

Files:
- Delete: `harness/agents/claude/implementer.md` `reviewer.md` `fixer.md`
- Delete: `harness/agents/codex/implementer.toml` `reviewer.toml` `fixer.toml`

Interfaces:
- Consumes: Task 2 で orchestrate が消えていること(この3体の唯一の配り手)。
- Produces: `researcher` だけが残った agent セット。rika-chan の blind-sweep が使う。

- [ ] Step 1: researcher 以外に消費者がいないことを確認する

```bash
cd ~/harness/agent-harness
grep -rn "implementer\|\bfixer\b" skills/ harness/ --include="*.md" --include="*.toml" | grep -v "^harness/agents/"
```

期待: `skills/arena/reference/findings.md` の1行だけ(散文としての言及で、agent の配布では
ない)。それ以外が出たら、その参照を先に処理する。

- [ ] Step 2: researcher が残る側であることを確認する

```bash
cd ~/harness/agent-harness
grep -n "researcher" skills/rika-chan/reference/blind-sweep.md | head -3
```

期待: 「typed `researcher`」を含む行が出る。これが researcher を残す根拠。

- [ ] Step 3: 6ファイルを消す

```bash
cd ~/harness/agent-harness
git rm --quiet harness/agents/claude/implementer.md \
               harness/agents/claude/reviewer.md \
               harness/agents/claude/fixer.md \
               harness/agents/codex/implementer.toml \
               harness/agents/codex/reviewer.toml \
               harness/agents/codex/fixer.toml
ls harness/agents/claude harness/agents/codex
```

期待: 両ディレクトリに `researcher` と、orchestrate と無関係な既存の agent
(`pdf-to-md` `teardown` `work-report` `xlsx-router` 等)だけが残る。

- [ ] Step 4: テストを回す

```bash
cd ~/harness/agent-harness
python3 -m unittest discover -s tests 2>&1 | tail -5
```

期待: `OK`。agent の model mapping が fail closed なので、参照が残っていればここで落ちる。

- [ ] Step 5: commit

```bash
cd ~/harness/agent-harness
git commit -m "retire: remove the implementer, reviewer and fixer typed agents

Their only dispatcher was orchestrate. researcher stays: rika-chan's
blind-sweep dispatches it by name per lane.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: rika-chan から grill fold 工程を外す

Files:
- Modify: `skills/rika-chan/reference/doc-sync.md`
- Modify: `skills/rika-chan/reference/supersession.md`
- Modify: `skills/rika-chan/reference/skill-shape.md`
- Modify: `skills/rika-chan/SKILL.md`

Interfaces:
- Produces: `_dev/grill/` を入力に持たない doc-sync パス。

- [ ] Step 1: doc-sync.md の冒頭説明から fold 句を落とす

old(1文):

```
Bring the repo's four-role ledgers and its grill/plan to current: author what the scope's work changed into STATUS / TODO / decisions, and fold decided grill trees into plan and TODO.
```

new:

```
Bring the repo's four-role ledgers and its `_dev/plan/` docs to current: author what the scope's work changed into STATUS / TODO / decisions.
```

- [ ] Step 2: doc-sync.md の入力の記述を直す

old:

```
- Input is the step-0 understanding: the C0 diff and recent commits (what work happened), plus the repo's four-role docs and any `_dev/grill/` trees.
```

new:

```
- Input is the step-0 understanding: the C0 diff and recent commits (what work happened), plus the repo's four-role docs and any `_dev/plan/` docs.
```

- [ ] Step 3: doc-sync.md の decisions の記述を直す

old(末尾のみ):

```
an unsettled question stays in grill, not the ledger.
```

new:

```
an unsettled question stays in the design doc, not the ledger.
```

- [ ] Step 4: doc-sync.md の `## grill fold` 節を丸ごと消す

`## grill fold` という見出しと、その下の2つのバレット(`- For each _dev/grill/<topic>.md ...`
と `- A grill tree with open questions is left as-is. ...`)を削除する。

- [ ] Step 5: doc-sync.md の forward orphan バレットを消す

old(1行):

```
- A decided grill tree that was never folded into plan/TODO (forward orphan).
```

この行を削除する。

- [ ] Step 6: doc-sync.md の所有範囲の記述を直す

old(末尾のみ):

```
This pass owns only the four-role ledger currency and the grill fold.
```

new:

```
This pass owns only the four-role ledger currency.
```

- [ ] Step 7: supersession.md の1行を直す

old(冒頭のみ):

```
Four-role ledger currency (STATUS/TODO/decisions staleness, grill fold) is the doc-sync pass, run just before this one;
```

new:

```
Four-role ledger currency (STATUS/TODO/decisions staleness) is the doc-sync pass, run just before this one;
```

- [ ] Step 8: skill-shape.md の stale な参照を直す

old:

```
- Does not decide whether the skill should exist. Invoke ivy (grill) alongside for that.
```

new:

```
- Does not decide whether the skill should exist. Invoke `superpowers:brainstorming` alongside for that.
```

`ivy` は既に退役済みで、この行は撤去とは別に古かった。

- [ ] Step 9: rika-chan/SKILL.md の3箇所を直す

description(1箇所):

```
新規実装・調査・設計判断には使わない(それは grill / orchestrate / yolo)。
```

を

```
新規実装・調査・設計判断には使わない(それは superpowers:brainstorming / superpowers:subagent-driven-development)。
```

に。手順の行:

```
2. doc-sync パス(reference/doc-sync.md): 四役台帳と grill/plan を現況へ + global CLAUDE.md 準拠判定(四役構造と出力体裁)。
```

を

```
2. doc-sync パス(reference/doc-sync.md): 四役台帳と _dev/plan/ を現況へ + global CLAUDE.md 準拠判定(四役構造と出力体裁)。
```

に。報告様式の行:

```
- doc-sync(四役+grill): <処置一行 or clean or 対象外>
```

を

```
- doc-sync(四役+plan): <処置一行 or clean or 対象外>
```

に。

- [ ] Step 10: rika-chan に grill が残っていないことを確認する

```bash
cd ~/harness/agent-harness
grep -rn "grill" skills/rika-chan/ ; echo "exit=$?"
```

期待: 出力なしで `exit=1`(grep の no-match)。

- [ ] Step 11: 検証して commit

```bash
cd ~/harness/agent-harness
python3 scripts/skillctl.py validate --all; echo "exit=$?"
git add skills/rika-chan
git commit -m "rika-chan: drop the grill fold pass, its input is gone

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

期待: validate が `exit=0`。

---

## Task 5: arxiv の呼び先を superpowers に差し替える

Files:
- Modify: `skills/arxiv/SKILL.md`
- Modify: `skills/arxiv/reference/vault-schema.md`
- 触らない: `skills/arxiv/scripts/triage.py`

Interfaces:
- Produces: `## criterion` を vault STATUS に書く後段は不変。`triage.py prompt` の読み先は
  変わらない。

- [ ] Step 1: 見出しを直す

old:

```
## Grill the criterion first (mandatory)
```

new:

```
## Settle the criterion first (mandatory)
```

- [ ] Step 2: 呼び出しを差し替える

old(1文の中の一部):

```
Invoke `/grill`, settle subject / contribution / the boundaries the owner has an opinion about, and write the result verbatim into the vault `STATUS.md` under `## criterion`.
```

new:

```
Invoke `/superpowers:brainstorming`, settle subject / contribution / the boundaries the owner has an opinion about, and write the result verbatim into the vault `STATUS.md` under `## criterion`.
```

- [ ] Step 3: 記録先の記述を直す

old(1文の中の一部):

```
The grill tree stays the record: append each question to it as it settles.
```

new:

```
The vault `STATUS.md` stays the record: append each boundary to it as it settles.
```

- [ ] Step 4: aspects の記述を直す

old(1文の中の一部):

```
Settle them in the grill and write them into the vault `STATUS.md` above `## criterion`,
```

new:

```
Settle them in the same conversation and write them into the vault `STATUS.md` above `## criterion`,
```

- [ ] Step 5: vault-schema.md の4箇所を直す

```
STATUS.md            the owner's question, the aspects, and the grilled criterion, verbatim
```
→
```
STATUS.md            the owner's question, the aspects, and the settled criterion, verbatim
```

```
unsettled.md         cases the criterion did not decide, for the next grill
```
→
```
unsettled.md         cases the criterion did not decide, for the next criterion conversation
```

```
Then, under a `## criterion` heading, what the grill settled: subject, contribution, and the boundaries the owner ruled on.
```
→
```
Then, under a `## criterion` heading, what the conversation settled: subject, contribution, and the boundaries the owner ruled on.
```

```
This file is the input to the next grill, so it is written even when the run is otherwise clean.
```
→
```
This file is the input to the next criterion conversation, so it is written even when the run is otherwise clean.
```

- [ ] Step 6: 表の桁がずれていないことを確認する

vault-schema.md のツリー図は空白で桁を揃えている。`STATUS.md` と `unsettled.md` の行を
書き換えた後、説明文の開始列が周囲の行と一致していることを目で確認する。

```bash
cd ~/harness/agent-harness
sed -n '1,20p' skills/arxiv/reference/vault-schema.md
```

- [ ] Step 7: grill が消え、triage.py が無傷であることを確認する

```bash
cd ~/harness/agent-harness
grep -rn "grill" skills/arxiv/ ; echo "grep_exit=$?"
git status --porcelain skills/arxiv/scripts/
```

期待: `grep_exit=1`(no match)。`git status` は空(scripts に変更なし)。

- [ ] Step 8: 検証して commit

```bash
cd ~/harness/agent-harness
python3 scripts/skillctl.py validate --all; echo "exit=$?"
git add skills/arxiv
git commit -m "arxiv: settle the criterion through brainstorming, not grill

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: logic の入口と戻り先を一般化する

Files:
- Modify: `skills/logic/SKILL.md`(5箇所)

- [ ] Step 1: description を直す

old(frontmatter 内の2文):

```
  legend, file:line resolvers, and two completeness ledgers. Reachable from the
  grill line: when understanding how existing code works is the blocker to
  grilling or planning, produce a logic view here and return with it. Consults a
```

new:

```
  legend, file:line resolvers, and two completeness ledgers. Reachable from the
  design line: when understanding how existing code works is the blocker to
  designing or planning, produce a logic view here and return with it. Consults a
```

同じ frontmatter の末尾:

```
  and not for a plan or grill doc's own head diagram (that is the ascii-structure
```
→
```
  and not for a design or plan doc's own head diagram (that is the ascii-structure
```

- [ ] Step 2: 発火条件の段落を直す

old:

```
It fires when understanding an existing subsystem is the blocker. From the grill line that is the "先にコードを読む" step: when reading the code well enough to grill or plan needs a real topology, come here, produce the view, and return with it. This skill does not write the plan; it hands the view back to grill / grill-plan.
```

new:

```
It fires when understanding an existing subsystem is the blocker. From the design line that is the "先にコードを読む" step: when reading the code well enough to design or plan needs a real topology, come here, produce the view, and return with it. This skill does not write the plan; it hands the view back to `superpowers:brainstorming` / `superpowers:writing-plans`.
```

- [ ] Step 3: 比喩の2箇所を直す

```
A single vertical spine hides structure. It reads like a grill tree: a list you scroll, not a shape you see.
```
→
```
A single vertical spine hides structure. It reads like a flat question list: a list you scroll, not a shape you see.
```

```
The narrative / grill tree is a different artifact: minimal, information-stripped, agent-only.
```
→
```
The narrative / question list is a different artifact: minimal, information-stripped, agent-only.
```

- [ ] Step 4: Handoff 節を直す

old:

```
The view is a comprehension artifact. Hand it back to whatever needed the understanding: grill (so the question tree can be built from facts) or grill-plan. This skill does not write the plan or the question tree; it produces the topology they stand on.
```

new:

```
The view is a comprehension artifact. Hand it back to whatever needed the understanding: `superpowers:brainstorming` (so the design questions can be built from facts) or `superpowers:writing-plans`. This skill does not write the plan or the questions; it produces the topology they stand on.
```

- [ ] Step 5: 確認して commit

```bash
cd ~/harness/agent-harness
grep -rn "grill" skills/logic/ ; echo "grep_exit=$?"
python3 scripts/skillctl.py validate --all; echo "exit=$?"
python3 scripts/check_ascii_width.py skills/logic/SKILL.md; echo "width_exit=$?"
git add skills/logic
git commit -m "logic: hand the view back to brainstorming and writing-plans

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

期待: `grep_exit=1`、validate と width が `0`。

---

## Task 7: global doc から grill の語を外す

Files:
- Modify: `harness/global/CLAUDE.md`(3箇所)
- Modify: `harness/global/reference/ascii-structure.md`(2箇所)
- Modify: `harness/global/reference/maintenance-dispatch.md`(1箇所)

Interfaces:
- Produces: 「Structure before prose」の規則は残る。消えるのは grill という語だけ。

- [ ] Step 1: CLAUDE.md の Language policy を直す

old:

```
- Human-facing surfaces stay Japanese: grill trees, plan docs (`_dev/plan/`), narrative, and conversation with the owner. In chat, match the language the owner writes in.
```

new:

```
- Human-facing surfaces stay Japanese: design and plan docs (`_dev/plan/`), narrative, and conversation with the owner. In chat, match the language the owner writes in.
```

- [ ] Step 2: CLAUDE.md の Structure before prose の書き出しを直す

old:

```
A plan doc, a grill question set, and an explanation of how code works are
```

new:

```
A plan doc, a design doc's question set, and an explanation of how code works are
```

規則本体は変えない。変えるのはこの1行の語だけ。

- [ ] Step 3: CLAUDE.md の参照一覧を直す

old:

```
- ASCII structure blocks at the head of plan, grill, and logic docs: `ascii-structure.md`.
```

new:

```
- ASCII structure blocks at the head of design, plan, and logic docs: `ascii-structure.md`.
```

- [ ] Step 4: ascii-structure.md の2箇所を直す

```
Read this when writing a plan doc, a grill question set, or an explanation of
```
→
```
Read this when writing a plan doc, a design doc's question set, or an explanation of
```

```
Do NOT draw a tree of questions. A grill artifact is a flat set of `## Q`
```
→
```
Do NOT draw a tree of questions. A design doc's question set is a flat set of `## Q`
```

- [ ] Step 5: maintenance-dispatch.md の fold 句を落とす

old(1文の中の一部):

```
rika-chan commits a checkpoint first, updates the four-role ledgers and folds settled grill trees into plan and TODO, then runs forward consistency,
```

new:

```
rika-chan commits a checkpoint first, updates the four-role ledgers, then runs forward consistency,
```

- [ ] Step 6: 確認して commit

```bash
cd ~/harness/agent-harness
grep -rn "grill" harness/global/ ; echo "grep_exit=$?"
python3 scripts/check_ascii_width.py harness/global/reference/ascii-structure.md; echo "width_exit=$?"
python3 -m unittest discover -s tests 2>&1 | tail -3
git add harness/global/CLAUDE.md \
        harness/global/reference/ascii-structure.md \
        harness/global/reference/maintenance-dispatch.md
git commit -m "global: drop the grill vocabulary, keep the structure rule

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

期待: `grep_exit=1`、width が `0`、テストが `OK`。

---

## Task 8: TODO を処理する

Files:
- Modify: `docs/TODO.md`

Interfaces:
- Produces: won't do 3件の理由。Task 9 の decisions unit がそれを引く。

行番号は使わない。以下の書き出し文字列で項目を特定する。

- [ ] Step 1: won't do 3件を削除する

次の3項目を行ごと削除する。

1. `- P2: Exercise the new orchestrate durable-artifact contract on one real multi-task run`
   で始まる項目
2. `- P2: Build the plugin export:` で始まる項目(grill-line の plugin 化)
3. `- P2: Settle the grill intake premise-verification design and land it` で始まる項目

削除した3件の全文を、Task 9 で decisions unit に引くため手元に控えておく。

- [ ] Step 2: trigger だけ書き換える2件を直す

`- P2: Grill whether to adopt Kun Chen's Nix/nix-darwin base at all` で始まる項目:

- 先頭の `Grill whether` を `Decide whether` に。
- 末尾の `[owner opens the grill]` を `[owner opens the design]` に。

`- P2: context-prepay mechanism grill (veins harvest item 2)` で始まる項目:

- `context-prepay mechanism grill` を `context-prepay mechanism design` に。
- 末尾の `[owner opens the grill]` を `[owner opens the design]` に。

- [ ] Step 3: 本文中の orchestrate 参照を持つ2件を直す

`- P1: Make the review verdict a checked artifact instead of prose` で始まる項目:
`~/.claude/agents/reviewer.md` と `skills/orchestrate/SKILL.md:86` を根拠に引いているが、
どちらも消えた。該当箇所を次の趣旨に書き換える。

```
The typed reviewer agent and the orchestrate skill that dispatched it were retired on 2026-07-30, so the concrete call sites named here are gone; what survives is the requirement itself, now aimed at whatever review path superpowers dispatches: the verdict must be a parsed artifact, a finding's `file:line` must be cross-checked against the diff, and APPROVED must not be the cheapest string to emit.
```

`- P2: Finish the openclaw triage.` で始まる項目: 未決15件の列挙から
`the yolo admissibility envelope` を落とし、件数の記述を14件に直す。

- [ ] Step 4: TODO に対象語が残っていないことを確認する

```bash
cd ~/harness/agent-harness
grep -n "grill\|orchestrate\|yolo" docs/TODO.md; echo "grep_exit=$?"
```

期待: `grep_exit=1`。Step 3 の書き換え文が `orchestrate` を1回含むので、その1行だけは
残ってよい。その場合は出力がその1行だけであることを確認する。

- [ ] Step 5: 他セッションの未 commit 変更の有無で分岐する

```bash
cd ~/harness/agent-harness
git status --porcelain docs/TODO.md
```

出力が空(= HEAD と一致していた状態から自分だけが編集した)なら、そのまま:

```bash
git add docs/TODO.md
git commit -m "TODO: retire three items with the grill line, re-point two triggers

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

このタスクに入る前から ` M docs/TODO.md` が出ていた場合、そのファイルには他セッションの
変更が同居している。`git add` も `git commit -- <path>` も相手の変更ごと commit するので
どちらも使えない(`git commit -- <path>` が使えるのは working tree のコピーが全部自分の
ものである時だけ)。その場合は commit せず、このタスクを保留にして main に報告する。
自分の hunk だけを private index で切り出す方法は規約にあるが、同一ファイル内で相手の
編集と交錯している時は誤爆しやすいので、相手が commit するのを待つ方を既定とする。

---

## Task 9: decisions unit を発行する(単独 commit)

Files:
- Create: `docs/decisions/units/d-ah-<YYYYMMDD>-<NNN>.md`

Interfaces:
- Consumes: Task 8 で控えた won't do 3件の内容。
- Produces: 撤去の理由と再発火条件の記録。

規約: 1 entry 1 commit。他の変更と混ぜない。

- [ ] Step 1: 次の採番を確認する

```bash
cd ~/harness/agent-harness
ls docs/decisions/units/ | sort | tail -3
date +%Y%m%d
```

その日付の最大連番 + 1 を使う。日付が変わっていれば `-001` から。

- [ ] Step 2: unit を書く

`docs/decisions/units/d-ah-<YYYYMMDD>-<NNN>.md` を作り、以下の形で埋める。
`<NNN>` と日付は Step 1 の実測値。

```markdown
# d-ah-<YYYYMMDD>-<NNN>

- id: d-ah-<YYYYMMDD>-<NNN>
- question: The repo carries its own design intake (grill), plan writer (grill-plan) and two execution modes (orchestrate, yolo) beside the superpowers plugin, which covers the same four jobs. Keep the pair, or retire one side?
- choice: Retire all four and use superpowers as it ships. Nothing is grafted onto it: not grill-plan's per-phase alternative-and-condition rule, not grill's stop-or-shrink gate, not the ascii question-set discipline. Skills that named `/grill` now name the superpowers skill instead rather than inlining a replacement procedure, so no second copy of the procedure exists anywhere. Design and plan docs keep living in `_dev/plan/` as the settled `<topic>-design.md` / `<topic>-impl.md` pair, because that convention predates both lines and is referenced from global CLAUDE.md. Of the four typed agents only `researcher` survives, since rika-chan's blind-sweep dispatches it by name; implementer, reviewer and fixer had orchestrate as their only dispatcher. The Codex surface loses design intake entirely and that is accepted: superpowers is a Claude Code plugin, and design work is now a Claude-session activity.
- rejected:
  - Keep grill-plan alone for its branch rule ── it is the one measured advantage over writing-plans, but keeping one skill of the four preserves a second vocabulary for the same job, which is the duplication being removed.
  - Graft the branch rule and the stop-or-shrink gate onto superpowers as house conventions ── owner ruled against carrying any of it, so the mechanisms are lost deliberately rather than overlooked.
  - Inline the criterion procedure into arxiv instead of naming brainstorming ── rejected as the same duplication one level down; a procedure written into a skill body is a copy that drifts.
  - Copy superpowers into the Codex surface ── it is a plugin cache, so the copy breaks on every plugin update, and the Codex surface is not where design happens.
  - Delete the two TODO items whose only grill content was the trigger phrase ── the Nix adoption question and the context-prepay mechanism are real work; their triggers were re-pointed instead.
- unknown-then: Whether superpowers is sufficient for this repo's design work is untested. The retirement was decided on duplication and on the owner's stated non-use, not on a measurement of the successor. Three named regressions are accepted without a replacement: the structural-leaf bar on re-delegation (orchestrate's workers carried no Agent tool; superpowers dispatches general-purpose, which does), plans that carry a branch per phase (writing-plans does not, and the failure mode was recorded in STATUS before this decision), and the explicit stop-or-shrink gate at intake. Whether the Codex surface actually needed a design path is also unknown: usage there could not be measured, because a raw string match cannot separate an invocation from the skill roster injected into every session.
- confirmation: `python3 scripts/seams.py` exits 0 with no unregistered directory, `python3 scripts/skillctl.py validate --all` exits 0, and `grep -rn "grill" skills/ harness/global/` returns nothing. After `python3 scripts/harnessctl.py --machine mac-main install --replace`, none of `grill`, `grill-plan`, `orchestrate`, `yolo` is present under `~/.claude/skills/` or `~/.agents/skills/`, and none of `implementer`, `reviewer`, `fixer` is present under `~/.claude/agents/`, checked on the filesystem rather than in the install ledger. That confirms removal, not that the successor works; the live half is the next real design task run through brainstorming and writing-plans.
- retrigger: When a design task run through superpowers stalls in a way one of the three named regressions explains. When a plan produced by writing-plans stops at the first divergence from reality. When the Codex surface is asked to do design work. If any of those fires, the answer is a new skill at brainstorming's level, not the return of grill.
- provenance: date=<YYYY-MM-DD>; actor=owner decided, main loop verified the wiring and executed; model=claude-opus-5; basis=`_dev/plan/grill-line-retirement-design.md` (commit a4ac675), `_dev/plan/grill-line-retirement-impl.md`, `~/.claude/history.jsonl` for the invocation record, `~/Projects/requirements-agent/docs/spec.md` for the consulting-agent premise; kind=decided
```

- [ ] Step 3: 形式検査を通す

```bash
cd ~/harness/agent-harness
python3 scripts/check_decision_records.py; echo "exit=$?"
```

期待: `exit=0`。落ちたら `path[:line]: message` が stderr に出るので、指摘された
フィールドを直す。埋められないフィールドは推測せず `UNKNOWN` と書く。

- [ ] Step 4: 単独で commit する

```bash
cd ~/harness/agent-harness
git add docs/decisions/units/
git commit -m "decisions: retire the grill line in favour of superpowers

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

他のファイルを混ぜないこと。日付の外部証明はこの commit の時刻。

---

## Task 10: STATUS を現況に直す

Files:
- Modify: `docs/STATUS.md`

対象は文字列で特定する。

- [ ] Step 1: grill 線の段落を置き換える

`- The grill line is now a chain of single-purpose skills:` で始まる段落を、次に置き換える。

```
- The grill line is retired. `grill`, `grill-plan`, `orchestrate` and `yolo` were removed on 2026-07-30 and their four jobs move to the superpowers plugin as it ships, with nothing grafted on: design intake is `superpowers:brainstorming`, plans are `superpowers:writing-plans`, delegation is `subagent-driven-development` / `dispatching-parallel-agents`, and there is no house permission mode. Skills that named `/grill` now name the superpowers skill rather than carrying a copy of the procedure. Design and plan docs stay in `_dev/plan/` as the `<topic>-design.md` / `<topic>-impl.md` pair. Of the four typed agents only `researcher` survives, because rika-chan's blind-sweep dispatches it by name. The Codex surface has no design intake at all now, which is accepted rather than worked around. Three regressions are accepted and named in the decision record: the structural-leaf bar on re-delegation, plans carrying a branch per phase, and the explicit stop-or-shrink gate.
```

- [ ] Step 2: orchestrate の段落を置き換える

`- The quarantined orchestrate durable-artifact absorption is unblocked and landed,`
で始まる段落を、次に置き換える。

```
- The orchestrate durable-artifact contract (run-directory schema, `run-workspace` / `task-brief` / `review-package`, the typed implementer/reviewer/fixer, the append-only ledger as resume authority) shipped on 2026-07-20 and was removed on 2026-07-30 without ever being exercised on a live delegation. The scripts and the contract text are in the retirement archive under `_dev/archive/skill-retirement-2026-07/orchestrate/` and in git history; nothing about them was measured, so nothing is claimed for or against them.
```

- [ ] Step 3: ascii 段落の grill 参照を直す

`- Plan, grill, and logic docs are structured end to end:` で始まる段落の書き出しを
`- Design, plan, and logic docs are structured end to end:` にし、同じ段落の
`wired into `skills/grill` and `skills/grill-plan`` を
`wired into the design and plan docs themselves` に直す。

- [ ] Step 4: logic 段落の grill 参照を直す

`- The `logic` skill formalizes the code-specific case` で始まる段落の
`It is entered from grill's "先に読む" step and hands the view back to grill/grill-plan.`
を

```
It is entered from the design line's "先に読む" step and hands the view back to brainstorming / writing-plans.
```

に直す。

- [ ] Step 5: superpowers 段落の記述を直す

`- Superpowers 6.1.1 is installed wholesale as a live plugin` で始まる段落の
`Design intake stays with `grill`;` から始まる文を削除し、代わりに1文足す。

```
Design intake moved to `brainstorming` on 2026-07-30 (see the grill-line retirement above); the finding that ran against it then ── that brainstorming re-derives through a nine-item checklist and a serial intake ── was not a blocker to the owner's decision and is recorded here rather than acted on.
```

- [ ] Step 6: 残りの参照を掃除する

```bash
cd ~/harness/agent-harness
grep -n "grill\|orchestrate\|yolo" docs/STATUS.md
```

出た行を1つずつ読み、退役後の事実に合っているか判断する。歴史的記述(過去にそうだった、
という文)はそのままでよい。現況として書かれているものだけ直す。

- [ ] Step 7: commit

```bash
cd ~/harness/agent-harness
git add docs/STATUS.md
git commit -m "STATUS: the grill line is retired

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Task 11: render と install、実面を目で確かめる

Files:
- Modify: `harness/generated/AGENTS.md`(生成物)

Interfaces:
- Consumes: Task 2 から Task 10 のすべて。

- [ ] Step 1: dry run で install の計画を見る

```bash
cd ~/harness/agent-harness
python3 scripts/harnessctl.py --machine mac-main install --replace --dry-run 2>&1 | tail -30
```

保護状態(`protected runtime state:`)のエラーが出ることがある。`skillctl.py` は
インストール対象の `_dev/` が canonical と食い違うと hard stop する設計なので、
退役させる4本についてこれが出た場合は、runtime 側の残骸
(`~/.claude/skills/grill*` など)を先に確認し、`skillctl.py adopt-state` の要否を判断する。
判断がつかなければそこで止めて owner に上げる。勝手に protected state を消さない。

- [ ] Step 2: 本番の install を走らせる

```bash
cd ~/harness/agent-harness
python3 scripts/harnessctl.py --machine mac-main install --replace 2>&1 | tail -20
```

- [ ] Step 3: 実面をファイルシステムで確認する(ledger の出力では確認しない)

```bash
ls ~/.claude/skills/ | grep -E "^(grill|grill-plan|orchestrate|yolo)$"; echo "claude_exit=$?"
ls ~/.agents/skills/ | grep -E "^(grill|grill-plan|orchestrate|yolo)$"; echo "codex_exit=$?"
ls ~/.claude/agents/ | grep -E "^(implementer|reviewer|fixer)\.md$"; echo "agents_exit=$?"
ls ~/.claude/agents/researcher.md && echo "researcher kept"
```

期待: 最初の3つが `exit=1`(no match)、最後が `researcher kept`。
1つでも `exit=0` なら残骸があるので、install の出力を読み直す。

- [ ] Step 4: audit を通す

```bash
cd ~/harness/agent-harness
python3 scripts/harnessctl.py --machine mac-main audit; echo "exit=$?"
```

期待: `exit=0`、全 target が `ok-link`、surface drift なし。

- [ ] Step 5: 全検証をまとめて走らせる

```bash
cd ~/harness/agent-harness
python3 scripts/seams.py; echo "seams=$?"
python3 scripts/skillctl.py validate --all; echo "validate=$?"
python3 scripts/check_decision_records.py; echo "decisions=$?"
python3 scripts/check_ascii_width.py $(git diff --name-only HEAD~10 HEAD -- '*.md') \
  _dev/plan/grill-line-retirement-design.md _dev/plan/grill-line-retirement-impl.md; echo "width=$?"
python3 -m unittest discover -s tests 2>&1 | tail -3
```

`check_ascii_width.py` は `paths` が必須引数(`nargs="+"`)なので、引数なしでは argparse
エラーになる。この走行で触った markdown を明示的に渡す。

期待: すべて `0`、テストが `OK`。

- [ ] Step 6: 生成物の差分を commit する

```bash
cd ~/harness/agent-harness
git status --porcelain harness/generated/
git add harness/generated/
git commit -m "render: regenerate after the grill-line retirement

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

`harness/generated/` に差分が無ければこの commit は不要。その場合は skip する。

- [ ] Step 7: 最終確認

```bash
cd ~/harness/agent-harness
git status --porcelain
git log --oneline -12 | cat
```

期待: working tree が clean。commit が Task 1 から順に並んでいる。

---

## 完了条件

- `skills/` に grill / grill-plan / orchestrate / yolo が無い。
- `harness/agents/` の両面から implementer / reviewer / fixer が消え、researcher が残る。
- `grep -rn "grill" skills/ harness/global/` が無出力。
- `~/.claude/skills/`、`~/.agents/skills/`、`~/.claude/agents/` に残骸が無いことを
  ファイルシステムで確認済み。
- `seams.py` / `skillctl validate --all` / `check_decision_records.py` /
  `check_ascii_width.py` / `harnessctl audit` がすべて exit 0、unittest が OK。
- decisions unit が単独 commit で入っている。
- `docs/STATUS.md` と `docs/TODO.md` が退役後の事実を書いている。
