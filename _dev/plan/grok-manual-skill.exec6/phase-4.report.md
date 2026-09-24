# Phase 4 report: install と done_criteria の観測、decisions

Lane: `~/harness/lane-grok-ops-1` (`lane/grok-ops-1`).
cwd から出ていない。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。作っていない pane は閉じていない。`--replace` も `adopt-state` も付けていない。
plan 本体は書き換えていない。

Verdict: file-state の done_criteria は機械で見える。両面 `ok-link` は満たさない。Validation 原文は `P4-INSTALL-BLOCKED` のあと file-state 側を全部出し、exit 0。live 面への install は Escalation 2 どおりこの lane ではやらない。

Phase 開始時 HEAD pin は `/tmp/grok-ops-head` の `430ab57576a1c55fba0ae93e0e135a373e8d426a`。観測時点の `git rev-parse HEAD` は `a8fd2b50cf99710c66b4f7ec05e143742f627231`（subject `retire the recall skill and repository, MCP registration first`、grok-ops は HEAD に無い）。`P4-HEAD-MOVED`。本 plan の commit ではないので HEAD は触っていない。

---

## 1. 触った path

Repo 内 (lane)、本 phase の対象:

- create: `docs/decisions/units/d-ah-20260918-006.md`
  - 番号 006 は exec5 が既に同 question で書いていたので新番号は切っていない。Validation の `grep -l` が 1 本であることと衝突回避が一致する。
  - 8 field。question は逐語。choice は `` `skills/grok-ops` `` で始まる。rejected は plan「採らなかった案」の各行。
  - 本 session が足したもの: confirmation の Phase 4 行、および Validation の `^question:` / `^choice:` を通す列 0 の 2 行（穴 2）。`python3 scripts/check_decision_records.py` は exit 0。
- create(repo 外、未達): `~/.claude/skills/grok-ops` と `~/.agents/skills/grok-ops`。named path で確認し、どちらも存在しない。`python3 scripts/harnessctl.py --machine mac-main install` は protected runtime state で exit 2。リンクは作っていない。

modify: なし、が本 phase の対象。ただし 13:11 に lane の tracked dirty が HEAD へ戻っていた（穴 3）。本 session は `git reset` を走らせていない。Phase 1–3 の file-state を phase report から復元した:

- `git mv harness/global/reference/grok-manual.md skills/grok-ops/reference/grok-manual.md`（中身 sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`、byte 124742）
- `harness/global/CLAUDE.md`（Do it yourself / Grok manual 削除、Documentation governance の grok 句を Phase 2 と同じ置換。byte 1454、Phase 2 report と同じ）
- `registry.toml`（末尾 `[skills.grok-ops]`）
- `python3 scripts/render_harness.py --machine mac-main` が `harness/generated/AGENTS.md` を書いた
- Phase 3 の 6 file: `skills/seats/scripts/grok.py`、`skills/seats/scripts/worker.py`、`skills/seats/reference/grok-json.md`、`skills/exsource/reference/sources.json`、`harness/global/reference/herdr-manual.md`、`docs/STATUS.md`

`skills/grok-ops/SKILL.md` と `skills/grok-ops/reference/faq.md` は untracked のまま残っていたので中身は触っていない。`skills/grok-ops/reference/grok-manual.md` の本文は書き換えていない。

本 phase が走らせた command の副作用(repo 外、本 plan の create ではない):

- `harnessctl --machine mac-main install` が `~/.local/state/agent-harness/rendered/mac-main/20260920T131306-4dce3cc0/` と `.../20260920T132619-791e8703/` に render 成果を書いた。
- 1 回目の install が group `20260920T130531-5b87122d` を `RECOVERED` した（exec5 の prepared group。skill mutation は無い）。消していない。

`git status --porcelain`（lane、復元後）:

```
 M docs/STATUS.md
 M harness/generated/AGENTS.md
 M harness/global/CLAUDE.md
 M harness/global/reference/herdr-manual.md
 M registry.toml
 M skills/exsource/reference/sources.json
R  harness/global/reference/grok-manual.md -> skills/grok-ops/reference/grok-manual.md
 M skills/seats/reference/grok-json.md
 M skills/seats/scripts/grok.py
 M skills/seats/scripts/worker.py
?? docs/decisions/units/d-ah-20260918-006.md
?? skills/grok-ops/SKILL.md
?? skills/grok-ops/reference/faq.md
```

`git diff --cached --name-status` 上の grok-manual は `R100`。commit していない。

この report 自身は brief が名指した completion signal。plan 本体は読んでいない範囲を書いていない。

---

## 2. Acceptance

file-state は満たした。両面 `ok-link` は満たしていない。根拠:

満たす側(lane のファイル状態):

- SKILL.md の最初の `## ` は `## Hot path`。`## Read next` より前に `operator card`。Read next は `reference/faq.md` が `reference/grok-manual.md` より先。`P4-CARD-OK`
- `harness/global/reference/grok-manual.md` は file でも symlink でも無い。`P4-OLD-GONE`
- `skills/grok-ops/reference/grok-manual.md` がある。sha256 は上の値。`P4-FULL-IN-SKILL`
- `grep -ci grok harness/global/CLAUDE.md` は 0。generated AGENTS.md も 0。`P4-CLAUDE-GROK-OK`
- `## Do it yourself` は無い。`Delegation default` も `never use Fable` も無い。`^## ` は 2 本。`P4-DIY-GONE` / `P4-HEADS-OK` / `P4-DIY-BODY-GONE` / `P4-DIY-FABLE-GONE`
- `python3 scripts/skillctl.py validate grok-ops` は `VALID 1 skills`。`P4-VALIDATE-OK`
- `python3 scripts/check_decision_records.py` は exit 0。unit は 1 本 `d-ah-20260918-006.md`。`P4-DECISION-OK d-ah-20260918-006.md`
- `python3 scripts/render_harness.py --machine mac-main --check` は exit 0。`P4-RENDER-OK`
- root tests: `Ran 633 tests in 157.887s` / `OK`。`P4-ROOT-TESTS-OK`
- 本 plan の path は porcelain に出る。`HEAD:skills/grok-ops/SKILL.md` も `HEAD:skills/grok-ops/reference/grok-manual.md` も無い。`P4-UNCOMMITTED-LISTED` / `P4-NO-COMMIT` / `P4-MOVED-UNCOMMITTED`

満たさない側:

- 両面 `ok-link` が無い。named path `~/.claude/skills/grok-ops` と `~/.agents/skills/grok-ops` は存在しない。install 後に別途走らせた audit は `target=claude name=grok-ops status=missing` と `target=codex name=grok-ops status=missing`。
- Escalation 2: install が `protected runtime state` で exit 2。`--replace` は付けない。P4-INSTALL-BLOCKED を出して file-state の残りを続けた。install は integrate のあと main からやる。

Escalation 3 にも当たる: lane から見た audit は grok-ops 以外の既存 skill を `ok-link` 以外にする。本 plan は grok-ops 以外の surface を直す範囲に無い。差分は §3 の補足。

`DIY-PRESENT` / `DIY-BODY-PRESENT` / `DIY-FABLE-PRESENT` / `NOT-DIRTY` / `P4-COMMITTED` / `P4-MOVED-COMMITTED` は出ていない。

---

## 3. Validation の出力

Plan 本文の Validation を lane cwd で走らせた。login bash の python3 を避けるため `PATH="/opt/homebrew/bin:$PATH"`（`/opt/homebrew/bin/python3`、3.14.7）。command は plan 原文（`if install; then ... else echo P4-INSTALL-BLOCKED; fi` を含む）。2 回目（穴 3 の復元後）は exit 0。

stdout そのまま:

```
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/claude-hooks.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/claude-settings.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/codex-hooks.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/claude-mcp.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/codex-mcp.toml
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T132619-791e8703/manifest.json
P4-INSTALL-BLOCKED
P4-CARD-OK
P4-FAQ-OK
P4-OLD-GONE
P4-FULL-IN-SKILL
P4-CLAUDE-GROK-OK
P4-DIY-GONE
P4-HEADS-OK
P4-DIY-BODY-GONE
P4-DIY-FABLE-GONE
P4-VALIDATE-OK
P4-DECISION-OK d-ah-20260918-006.md
P4-RENDER-OK
P4-ROOT-TESTS-OK
P4-UNCOMMITTED-LISTED
P4-NO-COMMIT
P4-MOVED-UNCOMMITTED
P4-HEAD-MOVED
```

stderr そのまま:

```
ERROR protected runtime state: claude/leak-check/_dev exists only in runtime; run adopt-state before install; claude/leak-check/.leak-denylist exists only in runtime; run adopt-state before install; codex/leak-check/_dev exists only in runtime; run adopt-state before install; codex/leak-check/.leak-denylist exists only in runtime; run adopt-state before install; claude/rika-chan/_dev exists only in runtime; run adopt-state before install; codex/rika-chan/_dev exists only in runtime; run adopt-state before install; claude/work-report/_dev exists only in runtime; run adopt-state before install; claude/work-report/local_defaults.json exists only in runtime; run adopt-state before install; codex/work-report/_dev exists only in runtime; run adopt-state before install; claude/work-report/local_defaults.json exists only in runtime; run adopt-state before install; claude/xlsx-router/_dev exists only in runtime; run adopt-state before install; codex/xlsx-router/_dev exists only in runtime; run adopt-state before install
```

期待どおり `P4-INSTALL-OK` / `P4-AUDIT-RC-OK` / `P4-CLAUDE-LINK-OK` / `P4-CODEX-LINK-OK` は INSTALL-BLOCKED の枝なので出ていない。常に期待される残りは全部出た。

1 回目（復元前）は `P4-INSTALL-BLOCKED` `P4-CARD-OK` `P4-FAQ-OK` のあと `[ ! -e harness/global/reference/grok-manual.md ]` で exit 1。その時点で旧 path が通常 file として戻っていた（穴 3）。

install を外した補足（plan の command ではない）:

`python3 scripts/skillctl.py install grok-ops --dry-run` は exit 0 で:

```
LINK claude/grok-ops -> ~/harness/lane-grok-ops-1/skills/grok-ops
LINK codex/grok-ops -> ~/harness/lane-grok-ops-1/skills/grok-ops
```

実リンクは張っていない。

`python3 scripts/harnessctl.py --machine mac-main audit`（INSTALL-BLOCKED のあと、 Escalation 3 用）の grok-ops 以外で `ok-link` 以外:

```
target=claude name=chatgpt-app status=drift
target=claude name=exsource status=drift
target=claude name=grill status=drift
target=codex name=grill status=drift
target=claude name=grill-plan status=ok-copy
target=claude name=herdr-ops status=drift
target=codex name=herdr-ops status=drift
target=claude name=leak-check status=drift
target=codex name=leak-check status=drift
target=claude name=rika-chan status=drift
target=codex name=rika-chan status=drift
target=claude name=seats status=drift
target=claude name=work-report status=drift
target=codex name=work-report status=drift
target=claude name=xlsx-router status=drift
target=codex name=xlsx-router status=drift
```

live の symlink 実体は main checkout。lane の `skill.source` と `dest.resolve()` が不一致なので、lane から見ると既存 skill は already-linked ではない。protected runtime path（`_dev` 等）が live dest にだけ在る、が install を止めている。本 plan は grok-ops 以外を直していない。

root tests 要約（`/tmp/grok-ops-root-tests.txt`）: `Ran 633 tests in 157.887s` / `OK`。

---

## 4. 穴

3 件。plan は書き換えない。file-state は進めた。live install は Escalation が名指すのでこの lane では止める。

### 穴 1（Escalation 2、file-state は続ける）: lane から `harnessctl install` が grok-ops の新規 link に届かない

`--repo` 省略時の repo は lane。既存 skill の dest は main を指す。already-linked 判定は path の resolve 一致なのでスキップされず、live 側にだけ在る `_dev` / `.leak-denylist` / `local_defaults.json` が protected runtime state になる。衝突メッセージの前に exit 2。`--replace` を独断で付けない、と Escalation が言う。audit も grok-ops 以外を `ok-link` 以外にする。

選べる案:

- 案 1: この lane から live 面へは載せない。stderr を owner に示す。`--replace` も `adopt-state` も付けない。リンクは作らない。P4-INSTALL-BLOCKED のあと file-state を続ける。本 phase はこれ。
- 案 2: `python3 scripts/skillctl.py install grok-ops`（names 付き）だけを走らせ、grok-ops の 2 link を lane 実体へ張る。dry-run は exit 0。plan 原文の Validation 先頭は `harnessctl install` のままなので、その command はまだ落ちる。
- 案 3: `adopt-state` のあと `harnessctl install --replace`。既存 skill の dest を lane に張り替える。Escalation が禁じている。
- 案 4: main の tree に grok-ops を書いて main から install する。cwd から出る。
- 案 5: この lane が main に載ったあと、main checkout から同じ `harnessctl --machine mac-main install` を走らせる。既存 dest は main 実体と一致し、grok-ops だけが新規 LINK になる形。

目に見える条件:

- 案 1 を選ぶ: `python3 scripts/harnessctl.py --machine mac-main install` が protected runtime state で exit 2 である（いまこの状態）。Escalation は `--replace` を独断で付けない。install は integrate のあと main からやる。
- 案 2 を選ぶ: owner が「skillctl で grok-ops だけ張れ」と名指し、かつ Validation 先頭の `harnessctl install` をその実行から外すと書いたとき。
- 案 3 を選ぶ: owner が `--replace`（と必要なら adopt-state）を名指したとき。欄は禁じている。
- 案 4 を選ぶ: owner が「この phase で main を書け」と名指したとき。
- 案 5 を選ぶ: `git -C ~/harness/agent-harness rev-parse HEAD` の tree に `skills/grok-ops` があり、その checkout で `dest.resolve()` が既存 skill の already-linked になるとき。main はいま `94c4c31e` で `skills/grok-ops` は無い。

選ぶのは案 1。

### 穴 2（plan の Validation grep）: `^question:` / `^choice:` と unit 形 `- field:`

unit 形は `- question:`。checker はそれで緑。plan 原文は行頭 `question:` を要求する。003 と同じ 8 field のままでは、install が通っても `set -e` で `P4-DECISION-OK` の前に落ちる。

選べる案:

- 案 A: unit を `- question:` のまま残し、原文 Validation はここで落ちる。
- 案 B: 列 0 に `question:` と `choice: skills/grok-ops` をもう 1 行ずつ足して grep だけ通す。form の field ではない。checker は列 0 の非 field を無視する。
- 案 C: planner が `^question:` を `^- question:` に直す。plan は凍結なので本 phase ではやらない。

目に見える条件: 案 A は checker が `- field:` を要求し、かつ原文 Validation を通さなくてよいとき。案 B は原文 Validation を unit 形より優先して通すとき。案 C は planner が Validation を直すとき。

選ぶのは案 B。列 0 の 2 行を 006 の provenance の後に置いた。checker は exit 0。`P4-DECISION-OK d-ah-20260918-006.md` が出た。

### 穴 3（止まらない、復元した）: 13:11 に lane の tracked dirty が消えた

本 session 開始直後の porcelain は Phase 1–3 の dirty（`R` の git mv と ` M` の CLAUDE.md 等）だった。13:11 に worktree の `ORIG_HEAD` が書かれ、tracked な編集は HEAD `a8fd2b50` の内容に戻った。untracked の `SKILL.md` / `faq.md` / `d-ah-20260918-006.md` は残った。`skills/grok-ops/reference/grok-manual.md` は index に載っていたので消えた。本 session の argv は `git reset` を走らせていない。`git reflog` の worktree log は空。

1 回目の Validation は復元前で、旧 path が通常 file として在るために `P4-OLD-GONE` の直前で落ちた。

選べる案:

- 案 R1: Phase 1–3 report から file-state を復元する。CLAUDE.md の byte 1454 が Phase 2 report と一致することを 2 経路の確認にする。本 phase はこれ。
- 案 R2: ここで止まり、owner に lane が reset されたことを示す。file-state の done_criteria は見えないまま。
- 案 R3: `git reset` でさらに戻す。plan は `git reset` をしない。

目に見える条件: 案 R1 は Phase 2 report が CLAUDE.md を 1454 byte / grok 0 と書いていて、復元後の `Path.read_bytes()` が同じ数であること（いま 1454、grok 0）。案 R2 は復元せずに report だけ書くとき。案 R3 は Validation が `P4-COMMITTED` を出したときだけ plan が名指す対応で、今回は出していない。

選ぶのは案 R1。`P4-HEAD-MOVED` は並行 session が HEAD を進めたとき、と plan が書いており、porcelain が本 plan の path をまだ dirty ならそのまま進む。HEAD subject は grok-ops の commit ではない。
