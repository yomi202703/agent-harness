# Phase 4 report: install と done_criteria の観測、decisions

Lane: `~/harness/lane-grok-ops-1` (`lane/grok-ops-1`).
cwd から出ていない。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。作っていない pane は閉じていない。`--replace` は付けていない。
Verdict: Escalation。Acceptance の両面 `ok-link` は満たさない。plan は書き換えていない。ここで止まる。

Phase 開始時 HEAD は `/tmp/grok-ops-head` どおり `430ab57576a1c55fba0ae93e0e135a373e8d426a`。観測時点の `git rev-parse HEAD` は `a8fd2b50cf99710c66b4f7ec05e143742f627231`(同じ subject `retire the recall skill and repository, MCP registration first`、grok-ops は HEAD に無い)。plan の「P4-HEAD-MOVED は並行 session が HEAD を進めたとき。porcelain が本 plan の path をまだ dirty ならそのまま進む。HEAD が本 plan の commit なら Escalation。」に当たり、本 plan の commit ではないので HEAD は触っていない。止めているのは install の Escalation。

---

## 1. 触った path

Repo 内 (lane)、本 phase の対象:

- create: `docs/decisions/units/d-ah-20260918-006.md`
  - 8 field。question は逐語 `Where does grok operating knowledge live in the house, and under what name?`。choice は `` `skills/grok-ops` `` で始まる。rejected は plan「採らなかった案」の各行。`python3 scripts/check_decision_records.py` は exit 0。
- create(repo 外、未達): `~/.claude/skills/grok-ops` と `~/.agents/skills/grok-ops`。named path で確認し、どちらも存在しない。`python3 scripts/harnessctl.py --machine mac-main install` が書くはずだったが、既存 skill の protected runtime state で exit 2。リンクは作っていない。

modify: なし(Phase 1–3 の repo dirty は残したまま)。`skills/grok-ops/reference/grok-manual.md` は書き換えていない。

本 phase が走らせた command の副作用(repo 外、本 plan の create ではない):

- `python3 scripts/harnessctl.py --machine mac-main install`(dry-run と本実行)が `HarnessManager` 初期化で `~/.local/state/agent-harness/rendered/mac-main/20260920T125702-cfa077cb/` と `.../20260920T125913-3279216b/` に render 成果を書いた。
- 本実行が group `~/.local/state/agent-harness/groups/20260920T125914-414415a1.json` を `status=prepared`、transaction なしで残した。skill / surface の mutation は起きていない。次の `harnessctl install` の `recover_incomplete_groups` が空 transaction のまま `failed-restored` にする形。消していない。

`git status --porcelain` から本 plan の path(HEAD 移動後の字面):

```
 M docs/STATUS.md
 M harness/generated/AGENTS.md
 M harness/global/CLAUDE.md
 M harness/global/reference/herdr-manual.md
 M registry.toml
 M skills/exsource/reference/sources.json
D  harness/global/reference/grok-manual.md
A  skills/grok-ops/reference/grok-manual.md
 M skills/seats/reference/grok-json.md
 M skills/seats/scripts/grok.py
 M skills/seats/scripts/worker.py
?? docs/decisions/units/d-ah-20260918-006.md
?? skills/grok-ops/SKILL.md
?? skills/grok-ops/reference/faq.md
```

`git diff --cached --name-status` 上の grok-manual は `R100` のまま。HEAD が pin から動いたので porcelain は `D` + `A` に見える。中身の sha256 は `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`。

HEAD 移動に伴い、本 plan が触っていない hallmark 系 path が index に `A` として見えている。unstage も reset もしていない。

この report 自身は brief が名指した completion signal。plan 本体は読んでいない範囲を書いていない。

---

## 2. Acceptance

満たしていない。根拠:

満たす側(lane のファイル状態、install を除く):

- SKILL.md の最初の `## ` は `## Hot path`。`## Read next` より前に `operator card`。Read next は `reference/faq.md` が `reference/grok-manual.md` より先。
- `harness/global/reference/grok-manual.md` は file でも symlink でも無い。
- `skills/grok-ops/reference/grok-manual.md` がある。sha256 は上の値。
- `grep -ci grok harness/global/CLAUDE.md` は 0。generated AGENTS.md も 0。
- `## Do it yourself` は無い。`Delegation default` も `never use Fable` も無い。`^## ` は 2 本。
- `python3 scripts/skillctl.py validate grok-ops` は `VALID 1 skills`。
- `python3 scripts/check_decision_records.py` は exit 0。unit は 1 本 `d-ah-20260918-006.md`。
- `python3 scripts/render_harness.py --machine mac-main --check` は exit 0。
- 本 plan の path は porcelain に出る。`HEAD:skills/grok-ops/SKILL.md` も `HEAD:skills/grok-ops/reference/grok-manual.md` も無い。commit していない。

満たさない側:

- 両面 `ok-link` が無い。audit は `target=claude name=grok-ops status=missing` と `target=codex name=grok-ops status=missing`。
- plan 原文の Validation は 20 行を出さず、install の直後に exit 2。

Escalation 2 件目にも当たる: lane から見た audit は grok-ops 以外の既存 skill を `ok-link` 以外にする(ほとんど `drift`。`grill-plan` だけ `ok-copy`)。本 plan は grok-ops 以外の surface を直す範囲に無い。差分は §3 の補足。

---

## 3. Validation の出力

Plan 本文の Validation を lane cwd で走らせた。login bash の python3 を避けるため `PATH="/opt/homebrew/bin:$PATH"` (`/opt/homebrew/bin/python3`、3.14.7)。先頭は plan どおり `python3 scripts/harnessctl.py --machine mac-main install`。`set -euo pipefail` のままなので install で止まった。exit 2。

stdout そのまま:

```
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/claude-hooks.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/claude-settings.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/codex-hooks.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/claude-mcp.json
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/codex-mcp.toml
WROTE ~/.local/state/agent-harness/rendered/mac-main/20260920T125913-3279216b/manifest.json
```

stderr そのまま:

```
ERROR protected runtime state: claude/leak-check/_dev exists only in runtime; run adopt-state before install; claude/leak-check/.leak-denylist exists only in runtime; run adopt-state before install; codex/leak-check/_dev exists only in runtime; run adopt-state before install; codex/leak-check/.leak-denylist exists only in runtime; run adopt-state before install; claude/rika-chan/_dev exists only in runtime; run adopt-state before install; codex/rika-chan/_dev exists only in runtime; run adopt-state before install; claude/work-report/_dev exists only in runtime; run adopt-state before install; claude/work-report/local_defaults.json exists only in runtime; run adopt-state before install; codex/work-report/_dev exists only in runtime; run adopt-state before install; codex/work-report/local_defaults.json exists only in runtime; run adopt-state before install; claude/xlsx-router/_dev exists only in runtime; run adopt-state before install; codex/xlsx-router/_dev exists only in runtime; run adopt-state before install
```

期待 20 行は 1 行も出ていない。`P4-AUDIT-RC-OK` 以降に到達していない。`DIY-PRESENT` / `NOT-DIRTY` / `P4-COMMITTED` 系の fail 行も、成功行も無い。

うまくいかない時どおり、同じ command に `--dry-run` を付けて衝突の有無を見た。stderr は上と同じ protected runtime state。exit 2。衝突メッセージ `collision: ...; rerun with --replace` には到達していない。`--replace` は付けていない。

`python3 scripts/skillctl.py install grok-ops --dry-run`(plan の command ではない。衝突が grok-ops の新規 link だけかを見るため)は exit 0 で:

```
LINK claude/grok-ops -> ~/harness/lane-grok-ops-1/skills/grok-ops
LINK codex/grok-ops -> ~/harness/lane-grok-ops-1/skills/grok-ops
```

実リンクは張っていない。

install を外した残り(plan の command ではない。穴の切り分け)の stdout:

```
P4-AUDIT-RC-OK
P4-CLAUDE-LINK-MISS
target=claude name=grok-ops status=missing
target=codex name=grok-ops status=missing
P4-CODEX-LINK-MISS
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
P4-UNIT-PATH docs/decisions/units/d-ah-20260918-006.md
P4-QUESTION-CARET-FAIL
P4-CHOICE-CARET-FAIL
P4-DECISION-OK d-ah-20260918-006.md
P4-RENDER-OK
P4-UNCOMMITTED-LISTED
P4-NO-COMMIT
P4-MOVED-UNCOMMITTED
P4-HEAD-MOVED
```

`P4-QUESTION-CARET-FAIL` / `P4-CHOICE-CARET-FAIL` は plan 原文の `grep -E -q '^question:` / `^choice:` を if で包んだ観測。原文のまま `set -e` なら、install が通ってもここで落ち、`P4-DECISION-OK` は出ない。unit の本文は `- question:` / `- choice:` で、`check_decision_records.py` の field 形。

audit の grok-ops 以外(target=claude|codex、`ok-link` 以外):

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

live の symlink 実体は main checkout(`~/.claude/skills/herdr-ops` → `~/harness/agent-harness/skills/herdr-ops`)。lane の `skill.source` と `dest.resolve()` が不一致なので、lane から見ると既存 skill は already-linked ではない。protected runtime path(`_dev` 等)が live dest にだけ在る、が install を止めている。root tests は install に到達せず走らせていない。

---

## 4. 穴

1 件で止まる。plan は書き換えない。人を呼ぶのは Escalation 欄が名指しした場合で、install がそれ。

### 穴 1(止まる): lane から `harnessctl install` が grok-ops の新規 link に届かない

`--repo` 省略時の repo は lane。既存 skill の dest は main を指す。already-linked 判定は path の resolve 一致なのでスキップされず、live 側にだけ在る `_dev` / `.leak-denylist` / `local_defaults.json` が protected runtime state になる。衝突メッセージの前に exit 2。`--replace` を独断で付けない、と Escalation が言う。audit も grok-ops 以外を `ok-link` 以外にする。

選べる案:

- 案 1: ここで止まる。stderr を owner に示す。`--replace` も `adopt-state` も付けない。リンクは作らない。本 phase はこれ。
- 案 2: `python3 scripts/skillctl.py install grok-ops`(names 付き)だけを走らせ、grok-ops の 2 link を lane 実体へ張る。dry-run は exit 0。plan 原文の Validation 先頭は `harnessctl install` のままなので、その command はまだ落ちる。
- 案 3: `adopt-state` のあと `harnessctl install --replace`。既存 skill の dest を lane に張り替える。Escalation が禁じている。
- 案 4: main の tree に grok-ops を書いて main から install する。cwd から出る。
- 案 5: この lane が main に載ったあと、main checkout から同じ `harnessctl --machine mac-main install` を走らせる。既存 dest は main 実体と一致し、grok-ops だけが新規 LINK になる形。

目に見える条件:

- 案 1 を選ぶ: `python3 scripts/harnessctl.py --machine mac-main install --dry-run` が protected runtime state で exit 2 である(いまこの状態)。Escalation は `--replace` を独断で付けない。
- 案 2 を選ぶ: owner が「skillctl で grok-ops だけ張れ」と名指し、かつ Validation 先頭の `harnessctl install` をその実行から外すと書いたとき。
- 案 3 を選ぶ: owner が `--replace`(と必要なら adopt-state)を名指したとき。欄は禁じている。
- 案 4 を選ぶ: owner が「この phase で main を書け」と名指したとき。
- 案 5 を選ぶ: `git -C ~/harness/agent-harness rev-parse HEAD` の tree に `skills/grok-ops` があり、その checkout で `dest.resolve()` が既存 skill の already-linked になるとき。

選ぶのは案 1。

### 穴 2(install の奥、いまは未到達): Validation の `^question:` / `^choice:`

unit 形は `- question:`。checker はそれで緑。plan 原文は行頭 `question:` を要求する。install が通っても `set -e` で `P4-DECISION-OK` の前に落ちる。

選べる案:

- 案 A: unit を `- question:` のまま残す(いまこの状態。checker が要求する形)。
- 案 B: 列 0 に `question: ...` をもう 1 行足して grep だけ通す。form の field ではない。
- 案 C: planner が `^question:` を `^- question:` に直す。plan は凍結なので本 phase ではやらない。

目に見える条件: 案 A は checker が `- field:` を要求する限り。案 B は owner が「現行 Validation を unit 形より優先して通せ」と名指したとき。案 C は planner が Validation を直すとき。

選ぶのは案 A。穴 1 で止まっているのでここは踏んでいない。

### 穴 3(止まらない): `P4-HEAD-MOVED`

`refs/heads/lane/grok-ops-1` の loose ref は `a8fd2b50`(mtime 2026-09-20 12:57)。`packed-refs` はまだ `430ab575`。`git reset` はしない。HEAD subject は grok-ops の commit ではない。porcelain に本 plan の path が残るので、plan どおり進む。止めているのは穴 1。
