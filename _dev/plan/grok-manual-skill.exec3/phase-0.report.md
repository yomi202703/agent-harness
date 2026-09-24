# Phase 0 report

作業ディレクトリ: `~/harness/lane-grok-ops-1`（branch `lane/grok-ops-1`、HEAD `430ab57576a1c55fba0ae93e0e135a373e8d426a`、`main` と同じ commit）。lane の作業ツリーは dirty にしていない（`git status --porcelain` は空）。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。自分が作っていない pane/tab は閉じていない。plan 本体 `_dev/plan/grok-manual-skill.md` は読んでいない・書いていない。

結論: Acceptance の数は 2 経路で plan と一致する。Escalation（byte 数・行数・grok 数が違う時）は未発火。Validation を plan 原文どおり `set -euo pipefail` で走らせ、期待の 20 行がすべて出た。穴は無い。Phase 1 へ進める基線。

## 1. 触った path の一覧

読んだ（対象どおり、書き換えなし）:

- `~/harness/lane-grok-ops-1/harness/global/reference/grok-manual.md`
- `~/harness/lane-grok-ops-1/harness/global/CLAUDE.md`
- `~/harness/lane-grok-ops-1/skills/herdr-ops/SKILL.md`
- `~/harness/lane-grok-ops-1/registry.toml`
- `~/.claude/CLAUDE.md`（named file。symlink。realpath は `~/harness/agent-harness/harness/global/CLAUDE.md`）

読んだ（Validation が `--help` / 本文照合で開く。書き換えなし）:

- `~/harness/lane-grok-ops-1/scripts/skillctl.py`（`--help` と `validate herdr-ops`）
- `~/harness/lane-grok-ops-1/scripts/harnessctl.py`（`--help` / `audit --help` / `install --help` / `--machine mac-main audit`）
- `~/harness/lane-grok-ops-1/scripts/render_harness.py`（`--help`）
- `~/harness/lane-grok-ops-1/scripts/check_decision_records.py`（`--help`）
- `~/harness/lane-grok-ops-1/skills/rika-chan/reference/detect.sh`（空引きと CLAUDE.md 付き）
- `~/harness/lane-grok-ops-1/skills/rika-chan/reference/shape_gate.py`（`shape_gate.py skill <skill-dir>` 文字列の照合）

書いた（Phase 0 の Produces。lane の git ツリー外）:

- `/tmp/grok-ops-head`（中身は `430ab57576a1c55fba0ae93e0e135a373e8d426a` と改行）
- `/tmp/grok-ops-p0-audit.txt`（`python3 scripts/harnessctl.py --machine mac-main audit` の stdout）

Validation が副作用で書いた（`harnessctl --machine mac-main audit` の stamp。lane は dirty にならない）:

- `~/.local/state/agent-harness/rendered/mac-main/20260920T121829-c0f5b045/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T121901-bb994fff/`

この report:

- `~/harness/agent-harness/_dev/plan/grok-manual-skill.exec3/phase-0.report.md`（同ディレクトリの `.tmp` を書いてから rename）

`skills/grok-ops` は存在しない。`_dev/plan/` の既存 plan / audit は書いていない。

## 2. Acceptance を満たしたと言える根拠

plan が要求する数は、この session で 2 経路が一致した。Escalation 条件（byte 数・行数・grok 数が上と違う）は未発火。python は `PATH="/opt/homebrew/bin:$PATH"` のあと `/opt/homebrew/bin/python3`（3.14.7）。login の `/usr/bin/python3`（3.9、tomllib なし）は使っていない。

| 項目 | plan | 経路 1 | 経路 2 |
|---|---|---|---|
| grok-manual.md bytes | 124742 | `Path.read_bytes()` → `len(b)==124742` | `wc -c` → `124742` |
| grok-manual.md 改行数 | 948 | `b.count(b"\n")==948` | `wc -l` → `948` |
| sha256 | `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc` | `shasum -a 256` | `hashlib.sha256`。両者が一致し plan とも一致 |
| CLAUDE.md `grep -ci grok` | 11 | `grep -ci grok` → `11` | （行数側の 2 経路目） |
| CLAUDE.md `"grok"` 出現 | 24 | `read_text().lower().count("grok")` → `24` | （出現側の 2 経路目。`grep -ci` の 11 とは別量） |
| operator card | 24–56 | `awk '/^## 0\. Operator card$/{s=NR} /^## 1\. /{print s, NR-1; exit}'` → `24 56` | 実ファイルの見出し: `## 0. Operator card` は 24 行、次の `## 1. Standing defaults` は 57 行（終端 56） |
| `~/.claude/CLAUDE.md` realpath | `$HOME/harness/agent-harness/harness/global/CLAUDE.md` | `os.path.realpath` | `ls -la` で symlink `-> ../harness/agent-harness/harness/global/CLAUDE.md` |
| `/tmp/grok-ops-head` | Phase 0 の `git rev-parse HEAD` | ファイル内容 `430ab57576a1c55fba0ae93e0e135a373e8d426a` | lane の `git rev-parse HEAD` と同じ。`main` も同じ commit |

`## Do it yourself` と `## Grok manual` は lane の `harness/global/CLAUDE.md` に存在する（`P0-SECTIONS-OK`）。`registry.toml` に `[skills.herdr-ops]` がある。`skills/grok-ops` は無い。`python3 scripts/skillctl.py validate herdr-ops` は `VALID 1 skills`。

`harnessctl --machine mac-main audit` の herdr-ops 行は:

```
target=claude name=herdr-ops status=drift
target=codex name=herdr-ops status=drift
```

grep の expected は `status=(ok-link|drift)` なので `P0-AUDIT-HELP-OK` は成立する。plan 原文は audit をファイルへ落として `|| true` したあと grep するので、audit 自身の exit 1（`drift` は `GOOD_STATUSES` に入らない）は pipeline を殺さない。

## 3. Validation の command を自分で走らせた結果

作業ディレクトリは lane。`cd` して main には行っていない。command は plan 原文（先頭 `export PATH="/opt/homebrew/bin:$PATH"` と `set -euo pipefail` を含む）。exit 0。stdout はそのまま:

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

期待の 20 行。欠けなし。

## 4. 穴

無し。Acceptance の数は 2 経路で plan と一致し、Validation 原文は 20 行を一括で出した。Escalation 欄が名指しする「byte 数・行数・grok 数が上と違う時」には当たらない。
