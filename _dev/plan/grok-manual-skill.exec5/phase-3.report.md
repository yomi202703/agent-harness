# Phase 3 report: 生きている pointer を新 path へ

Lane: `~/harness/lane-grok-ops-1` @ `430ab57576a1c55fba0ae93e0e135a373e8d426a` (`lane/grok-ops-1`).
cwd から出ていない。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。作っていない pane は閉じていない。
Verdict: 現行 plan の Validation は 5 行すべて出て exit 0。Acceptance を満たす。穴 1 件(下記 4)。plan は書き換えていない。Phase 4 へ渡せる状態。

---

## 1. 触った path

Repo 内 (lane)、本 phase の対象:

- modify: `skills/seats/scripts/grok.py`
  - コメント 1 行。`harness/global/reference/grok-manual.md` を `skills/grok-ops/reference/grok-manual.md` に置換
- modify: `skills/seats/scripts/worker.py`
  - コメント 1 行。同じ置換
- modify: `skills/seats/reference/grok-json.md`
  - 本文 1 行。同じ置換
- modify: `skills/exsource/reference/sources.json`
  - `date.note` 1 行。同じ置換
- modify: `harness/global/reference/herdr-manual.md`
  - 533 行の `§grok-manual` の直後に `(skills/grok-ops/reference/grok-manual.md)` を足した。他の行は触っていない
- modify: `docs/STATUS.md`
  - 先頭 bullet の前に 1 行だけ足した。既存 bullet(2026-08-25 の旧 path を含む)は歴史なので触っていない

`git diff --stat` (本 phase の 6 file):

```
 docs/STATUS.md                           | 2 ++
 harness/global/reference/herdr-manual.md | 2 +-
 skills/exsource/reference/sources.json   | 2 +-
 skills/seats/reference/grok-json.md      | 2 +-
 skills/seats/scripts/grok.py             | 2 +-
 skills/seats/scripts/worker.py           | 2 +-
 6 files changed, 7 insertions(+), 5 deletions(-)
```

plan の modify 一覧にあって本 phase では触っていないもの:

- `skills/seats/SKILL.md` — 文字列は basename `grok-manual.md 4.6` のみ。plan は basename を残してよいとしている
- `skills/seats/scripts/tests/test_grok.py` — 同上
- `skills/seats/scripts/tests/test_worker.py` — 同上
- `contracts/seats-exsource-14.toml` — コメントは `grok-manual 5.2` のみ。フル path は無い
- `skills/rika-chan/MEMORY.md` — tree に無い(下記 4)

触っていないもの: `docs/decisions/**`、`_dev/plan/**`(凍結。この report は brief が名指した completion signal)、`docs/TODO.md`、`skills/grok-ops/reference/grok-manual.md`(byte 数は `wc -c` と `Path.read_bytes()` の 2 経路で 124742)。絶対 path 形 `~/harness/agent-harness/harness/global/reference/grok-manual.md` は生きている tree に無かった。

`git status --short` (lane、Phase 1–2 の dirty を含む):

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
?? skills/grok-ops/SKILL.md
?? skills/grok-ops/reference/faq.md
```

---

## 2. Acceptance

満たした。根拠:

- leftover grep(`grep -F -rl --exclude-dir=.git --exclude-dir=_dev harness/global/reference/grok-manual.md .`)の生ヒットは 5 本: `./docs/STATUS.md`、`./docs/decisions/units/d-ah-20260915-008.md`、`./docs/decisions/units/d-ah-20260825-003.md`、`./docs/decisions/units/d-ah-20260910-004.md`、`./docs/decisions/units/d-ah-20260810-010.md`。Validation の skip(STATUS 既存行、decisions、`_dev` は exclude-dir、新 file 自身)を除くと 0。`P3-POINTER-OK`
- seats pytest: `python3 -m pytest skills/seats/scripts/tests -q` は `773 passed in 43.06s`。`/tmp/grok-ops-seats-tests.txt` に `passed` がある。挙動は変えていない。`P3-SEATS-TESTS-OK`
- STATUS 先頭 bullet は `- 2026-09-18. grok-ops ` で始まり、`Do it yourself` / `skill` / `未 commit` / `Grok manual` / `reference` を同一行に持つ。`P3-STATUS-OK`
- herdr-manual.md 533 行に `§grok-manual (skills/grok-ops/reference/grok-manual.md)` があり、旧 path 文字列は無い。`P3-HERDR-OK`
- 新 path が `skills/seats/scripts/grok.py`、`skills/seats/scripts/worker.py`、`skills/seats/reference/grok-json.md`、`skills/exsource/reference/sources.json` の 4 本にある。`P3-NEW-PATH-OK`

---

## 3. Validation の出力

Plan 本文の Validation を lane cwd で走らせた。login bash の python3 を避けるため `PATH="/opt/homebrew/bin:$PATH"` (`/opt/homebrew/bin/python3`、3.14.7)。先頭に `pwd` を足して cwd を確認した以外は plan の command どおり。exit 0。stdout そのまま:

```
~/harness/lane-grok-ops-1
P3-POINTER-OK
P3-SEATS-TESTS-OK
P3-STATUS-OK
P3-HERDR-OK
P3-NEW-PATH-OK
```

期待 5 行はすべて出た。`P3-POINTER-LEFT` / `P3-POINTER-GREP-FAIL` は出ていない。先頭の cwd 行は plan の期待 5 行には含まれない。

---

## 4. 穴

1 件。plan は書き換えない。Acceptance は満たしたのでここでは止まらない。

plan の modify 一覧は `skills/rika-chan/MEMORY.md` を名指す。この tree にその file は無い。`git log -- skills/rika-chan/MEMORY.md` の先頭は `e4da3991 rika-chan: dismantle MEMORY.md by routing every bullet to its destination`(同一メッセージの `d530b39b` もある)。`git ls-files skills/rika-chan` は `SKILL.md`、`agents/openai.yaml`、`reference/*` だけで MEMORY.md は無い。`skills/rika-chan` 配下に旧 path 文字列も無い。うまくいかない時は「MEMORY.md の旧 path が prose の中で折れ行なら、その 1 行だけ新 path に置換する」と書いてあるが、置換先の file 自体が無い。

同じ一覧の `skills/seats/SKILL.md`、`skills/seats/scripts/tests/test_grok.py`、`skills/seats/scripts/tests/test_worker.py`、`contracts/seats-exsource-14.toml` は存在するが、置換対象の文字列 `harness/global/reference/grok-manual.md` を持たない。持っているのは basename だけで、plan はそれを残してよいとしている。

選べる案:

- 案 1: 無い file と basename だけの file は no-op。leftover grep が 0 なら Acceptance は満たす。本 phase はこれで進めた。
- 案 2: MEMORY.md を再作成して新 path を書く。rika-chan が dismantle した file を invent する。
- 案 3: basename だけの 4 file にフル path を足す。plan の「basename だけの `grok-manual.md §4.6` はコメントとしては残してよい」に反する。
- 案 4: ここで止まり、planner が modify 一覧を直すのを待つ。Escalation 欄は無し。

目に見える条件:

- 案 1 を選ぶ: leftover grep の skip 後ヒットが 0 である(いまこの状態。`P3-POINTER-OK`)。
- 案 2 を選ぶ: owner が「MEMORY.md をこの phase で戻せ」と名指したとき。
- 案 3 を選ぶ: leftover grep がそれらの file を `P3-POINTER-LEFT` で名指したとき。名指していない。
- 案 4 を選ぶ: Escalation が人を呼ぶとき。欄は無し。

選ぶのは案 1。挙動は変えていない。seats tests は path 文字列を assert していなかったので expected の書き換えは不要だった。
