# Phase 0 report

作業ディレクトリ: `~/harness/lane-grok-ops-1`（branch `lane/grok-ops-1`、HEAD `430ab57576a1c55fba0ae93e0e135a373e8d426a`）。lane の作業ツリーは dirty にしていない。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。自分が作っていない pane/tab は閉じていない。plan 本体は読んでいない・書いていない。

結論: Acceptance の数は 2 経路で plan と一致する。Escalation（byte 数・行数・grok 数が違う）は未発火。Validation を plan 原文どおり `set -euo pipefail` で走らせると 10 行目 `P0-HARNESSCTL-OK` の直後で exit 1 し、期待の 20 行は出ない。原因は基線の移動ではなく、`harnessctl audit` が drift で exit 1 を返すことと `pipefail` の組み合わせ。plan の穴なので数を plan に書き戻さず、Phase 1 には進まない。

## 1. 触った path の一覧

読んだ（対象どおり、書き換えなし）:

- `~/harness/lane-grok-ops-1/harness/global/reference/grok-manual.md`
- `~/harness/lane-grok-ops-1/harness/global/CLAUDE.md`
- `~/harness/lane-grok-ops-1/skills/herdr-ops/SKILL.md`
- `~/harness/lane-grok-ops-1/registry.toml`
- `~/.claude/CLAUDE.md`（symlink。realpath は `~/harness/agent-harness/harness/global/CLAUDE.md`）

書いた（Phase 0 の Produces。lane の git ツリー外）:

- `/tmp/grok-ops-head`（中身は `430ab57576a1c55fba0ae93e0e135a373e8d426a` と改行。plan 原文の一括実行はここまで届かなかったので、診断側で同じ `git rev-parse HEAD` を書いた）

Validation が副作用で書いた（`python3 scripts/harnessctl.py --machine mac-main audit` の stamp。lane は dirty にならない）:

- `~/.local/state/agent-harness/rendered/mac-main/20260920T103411-125cb31a/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T103437-1e600e42/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T103513-74726f5f/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T103514-da70c941/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T103536-d764e31d/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T103536-f2ec54da/`

この report:

- `~/harness/agent-harness/_dev/plan/grok-manual-skill.exec2/phase-0.report.md`（同ディレクトリの `.tmp` を書いてから rename）

`skills/grok-ops` は存在しない。`_dev/plan/` の既存 plan / audit は書いていない。

## 2. Acceptance を満たしたと言える根拠

plan が要求する数は、この session で 2 経路が一致した。Escalation 条件（byte 数・行数・grok 数が上と違う）は未発火。python は `PATH="/opt/homebrew/bin:$PATH"` のあと `/opt/homebrew/bin/python3`（3.14.7）。

| 項目 | plan | 経路 1 | 経路 2 |
|---|---|---|---|
| grok-manual.md bytes | 124742 | `Path.read_bytes()` → `len(b)==124742` | `wc -c` → `124742` |
| grok-manual.md 改行数 | 948 | `b.count(b"\n")==948` | `wc -l` → `948` |
| sha256 | `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc` | `shasum -a 256` | `hashlib.sha256`。両者が一致し plan とも一致 |
| CLAUDE.md `grep -ci grok` | 11 | `grep -ci grok` → `11` | （行数側の 2 経路目） |
| CLAUDE.md `"grok"` 出現 | 24 | `read_text().lower().count("grok")` → `24` | （出現側の 2 経路目。`grep -ci` の 11 とは別量） |
| operator card | 24–56 | `awk '/^## 0\. Operator card$/{s=NR} /^## 1\. /{print s, NR-1; exit}'` → `24 56` | 実ファイルの見出し: `## 0. Operator card` は 24 行、次の `## 1. Standing defaults` は 57 行 |
| `~/.claude/CLAUDE.md` realpath | `$HOME/harness/agent-harness/harness/global/CLAUDE.md` | `os.path.realpath` | `ls -la` で symlink `-> ../harness/agent-harness/harness/global/CLAUDE.md` |
| `/tmp/grok-ops-head` | Phase 0 の `git rev-parse HEAD` | ファイル内容 `430ab57576a1c55fba0ae93e0e135a373e8d426a` | lane の `git rev-parse HEAD` と同じ |

`## Do it yourself` と `## Grok manual` は lane の `harness/global/CLAUDE.md` に存在する（`P0-SECTIONS-OK`）。`registry.toml` に `[skills.herdr-ops]` がある。`skills/grok-ops` は無い。

数字は一致しているので「ファイルが動いたので Phase 1 に進まない」という Acceptance 側の停止条件には当たらない。止まっている理由は §4 の穴だけ。

## 3. Validation の command を自分で走らせた結果

作業ディレクトリは lane。`cd` して main には行っていない。command は plan 原文（先頭 `export PATH="/opt/homebrew/bin:$PATH"` と `set -euo pipefail` を含む）。

### 3.1 plan 原文どおりの一括実行（exit 1）

stdout はそのまま:

```
P0-BYTES-OK
P0-WC-OK
P0-SHA-OK
P0-GREP-OK
P0-COUNT-OK
P0-CARD-RANGE-OK
P0-SYMLINK-OK
P0-SECTIONS-OK
P0-SKILLCTL-OK
P0-HARNESSCTL-OK
```

ここで止まった。出なかった印は `P0-AUDIT-HELP-OK` 以降 10 行。`python3 scripts/harnessctl.py audit --help` 自体は exit 0。次の行:

```
python3 scripts/harnessctl.py --machine mac-main audit | grep -qE '^target=claude name=herdr-ops status=(ok-link|drift)$'
```

が `pipefail` で非 0。

同じ pipeline を `/bin/bash` でも再現した（grill-exec の Validation は bash）。stdout に `SHOULD-NOT-REACH` は出ず、`BASH-PIPEFAIL-EXIT=1`。

### 3.2 止まった行の実測（plan 原文の外。穴の切り分け用）

`python3 scripts/harnessctl.py --machine mac-main audit` の exit は 1。stdout の herdr-ops 行は:

```
target=claude name=herdr-ops status=drift
target=codex name=herdr-ops status=drift
```

`GOOD_STATUSES` は `ok-link` / `ok-copy` / `ok-merge` / `not-managed` で、`drift` は含まれない。`harnessctl.py` 1197–1198 行が `any(row["status"] not in GOOD_STATUSES)` なら return 1。grep の expected は `(ok-link|drift)` なので、行そのものはマッチする。

`/bin/bash` で `PIPESTATUS`:

```
PIPESTATUS=1 0
GREP_EXIT=0
```

左（audit）が 1、右（grep）が 0。`pipefail` が無ければ pipeline は 0 で、`P0-AUDIT-HELP-OK` は出る。

### 3.3 残り印（plan 原文の外。pipefail を外して同じ command を後ろから走らせた）

stdout:

```
P0-AUDIT-HELP-OK
P0-HERDR-OPS-BLOCK-OK
P0-RENDER-HELP-OK
P0-DETECT-OK
P0-DETECT-FILE-OK
P0-INSTALL-HELP-OK
P0-DECISION-HELP-OK
P0-SHAPE-GATE-OK
P0-NO-SKILL-DIR
P0-HEAD-OK
```

残り 10 行は、audit の exit を pipeline に載せなければ全部出る。detect.sh 空引きは exit 0 で `detect: 対象ファイルなし`。CLAUDE.md 付きは exit 0 で `detect:` 行がある（em-dash / history-voice の指摘は CLAUDE.md 向けで、Phase 0 の expected は `^detect:` だけ）。

これは Validation の通過ではない。plan 原文は 20 行を一括で要求しており、原文は 10 行で死ぬ。

## 4. 穴

一件: Validation が `set -euo pipefail` のまま `harnessctl audit | grep` している。`audit` は herdr-ops が `drift` でも（他 skill / surface が `drift` でも）exit 1 を返す。grep の expected は `status=(ok-link|drift)` で、今回の herdr-ops 行は `drift` に入る。基線の数は動いていない。Escalation 欄が名指しするのは byte 数・行数・grok 数が違う時だけで、この形はそこに入らない。

選べる案:

- 案 A: plan の穴として止める。数は plan に書き戻さない。Phase 1 に進まない。Validation を直すのは planner の仕事で、直すならその一行だけ audit の exit 1 を pipeline に載せない（例: `{ python3 scripts/harnessctl.py --machine mac-main audit || true; } | grep -qE '...'`）。`|| true` を grep 側に置く案は採らない（herdr-ops 行が消えても通る）。
- 案 B: この worker が Validation を緩めて残り 10 行を通し、Phase 1 に進む。brief は plan を直さず穴として書いて止まれと言っているので採らない。
- 案 C: audit の exit 1 を Escalation（基線が動いた）と読む。Escalation は byte / 行 / grok 数が違う時だけ。数は一致し、herdr-ops 行は expected の `(ok-link|drift)` に入る。採らない。

目に見える条件:

- `PIPESTATUS` が `1 0`（audit=1, grep=0）かつ herdr-ops 行が `status=(ok-link|drift)` → この穴。plan を直すまで Phase 1 に進まない。
- `PIPESTATUS` が `1 1`（grep も失敗＝行が無い、または status が expected の外）→ 基線の skill 形が動いた。それも Phase 1 に進まないが、穴の種類が違う。
- byte / 行 / sha256 / grok 数が plan と違う → Escalation。数を plan に書き戻して進まない。

選ぶのは案 A。この session の実測は `PIPESTATUS=1 0` で herdr-ops は `status=drift`。
