# Phase 0 report

作業ディレクトリ: `~/harness/lane-grok-ops-1`（branch `lane/grok-ops-1`、HEAD `430ab57576a1c55fba0ae93e0e135a373e8d426a`）。lane の作業ツリーは dirty にしていない。commit / push / `git add -A` はしていない。`herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` は走らせていない。自分が作っていない pane/tab は閉じていない。

結論: Acceptance の数は 2 経路で plan と一致する。Validation を plan 原文どおり `set -euo pipefail` で走らせると 10 行目 `P0-HARNESSCTL-OK` の直後で exit 1 し、期待の 20 行は出ない。原因は基線の移動ではなく、`harnessctl audit` が drift で exit 1 を返すことと `pipefail` の組み合わせ。これは Escalation（byte / 行 / grok 数が違う）ではなく plan の穴なので、数を plan に書き戻さず、Phase 1 には進まない。

## 1. 触った path の一覧

読んだ（対象どおり、書き換えなし）:

- `~/harness/lane-grok-ops-1/harness/global/reference/grok-manual.md`
- `~/harness/lane-grok-ops-1/harness/global/CLAUDE.md`
- `~/harness/lane-grok-ops-1/skills/herdr-ops/SKILL.md`
- `~/harness/lane-grok-ops-1/registry.toml`
- `~/.claude/CLAUDE.md`（symlink。realpath は `~/harness/agent-harness/harness/global/CLAUDE.md`）

書いた（Phase 0 の Produces。lane の git ツリー外）:

- `/tmp/grok-ops-head`（中身は `430ab57576a1c55fba0ae93e0e135a373e8d426a` と改行）

Validation が副作用で書いた（`python3 scripts/harnessctl.py --machine mac-main audit` の stamp。lane は dirty にならない）:

- `~/.local/state/agent-harness/rendered/mac-main/20260920T102820-79380e66/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T102826-61741048/`
- `~/.local/state/agent-harness/rendered/mac-main/20260920T102856-d5612d50/`

この report:

- `~/harness/agent-harness/_dev/plan/grok-manual-skill.exec1/phase-0.report.md`（同ディレクトリの `.tmp` を書いてから rename）

`skills/grok-ops` は存在しない。`_dev/plan/` の既存 plan / audit は読んでいない・書いていない。

## 2. Acceptance を満たしたと言える根拠

plan が要求する数は、この session で 2 経路が一致した。Escalation 条件（byte 数・行数・grok 数が上と違う）は未発火。

| 項目 | plan | 経路 1 | 経路 2 |
|---|---|---|---|
| grok-manual.md bytes | 124742 | `Path.read_bytes()` → `len(b)==124742` | `wc -c` → `124742` |
| grok-manual.md 改行数 | 948 | `b.count(b"\n")==948` | `wc -l` → `948` |
| sha256 | `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc` | `shasum -a 256` | `hashlib.sha256`。両者が一致し plan とも一致 |
| CLAUDE.md `grep -ci grok` | 11 | `grep -ci grok` → `11` | （行数側の 2 経路目） |
| CLAUDE.md `"grok"` 出現 | 24 | `read_text().lower().count("grok")` → `24` | （出現側の 2 経路目。`grep -ci` の 11 とは別量） |
| operator card | 24–56 | `awk '/^## 0\. Operator card$/{s=NR} /^## 1\. /{print s, NR-1; exit}'` → `24 56` | 見出しを `sed` 相当で読んだ実ファイルでも `## 0. Operator card` は 24 行、次の `## 1. Standing defaults` は 57 行 |
| `~/.claude/CLAUDE.md` realpath | `$HOME/harness/agent-harness/harness/global/CLAUDE.md` | `os.path.realpath` | `ls -la` で symlink `-> ../harness/agent-harness/harness/global/CLAUDE.md` |
| `/tmp/grok-ops-head` | Phase 0 の `git rev-parse HEAD` | ファイル内容 `430ab57576a1c55fba0ae93e0e135a373e8d426a` | lane の `git rev-parse HEAD` と同じ |

`## Do it yourself` と `## Grok manual` は lane の `harness/global/CLAUDE.md` に存在する（`P0-SECTIONS-OK`）。`registry.toml` に `[skills.herdr-ops]` がある。`skills/grok-ops` は無い。

数字は一致しているので「ファイルが動いたので Phase 1 に進まない」という Acceptance 側の停止条件には当たらない。止まっている理由は §4 の穴だけ。

## 3. Validation の command を自分で走らせた結果

作業ディレクトリは lane。`cd` して main には行っていない。command は plan 原文（先頭 `set -euo pipefail` を含む）。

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

が `pipefail` で非 0。`harnessctl audit` の exit は 1。stdout の herdr-ops 行は:

```
target=claude name=herdr-ops status=drift
```

この行は grep の正規表現に合う（確認時 `grep-exit=0`）。失敗しているのは grep ではなく audit の exit 1 が `pipefail` でパイプライン全体に伝わること。

### 3.2 穴のあとに残りの印だけ分けて走らせた結果

plan 原文の一括実行ではない。止まった箇所より後ろを同じ cwd で続けた。stdout はそのまま:

```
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

detect.sh 無引数: exit 0、`detect: 対象ファイルなし`。detect.sh に `harness/global/CLAUDE.md` を渡したとき: exit 0、先頭 `detect:`。`/tmp/grok-ops-head` はこの塊で書いた。

期待 20 行のうち、原文一括では 10 行だけ。分け打ちを足しても `P0-AUDIT-HELP-OK` は一度も echo されていない（audit 行が pipefail で落ちるため）。20 行そろったとは言わない。

## 4. 穴

一件: Validation が `set -euo pipefail` のまま `python3 scripts/harnessctl.py --machine mac-main audit` を grep にパイプしている。`audit` は herdr-ops が `status=drift` のとき（他 target が drift のときも）exit 1 を返す。正規表現は `ok-link|drift` を許しているので、plan は drift を失敗と見ていない。それでも pipefail が audit の exit 1 を一括 Validation の失敗にする。基線の byte / 行 / sha / grok 数は動いていない。

選べる案:

- 案 A: Phase 0 を未完了とする。owner が plan の Validation を直すまで Phase 1 に進まない。直し方の例は、その 1 行だけ `set +o pipefail` にする、または `audit` のあとに `|| true` を足して grep の成否だけを見る、のいずれか。数を plan に書き戻す必要はない。
- 案 B: Acceptance の数は 2 経路一致、herdr-ops 行は `status=drift` で grep は通る、残り印は分け打ちで全部出た、として Phase 1 に進む。Validation 原文は 20 行を出していない。

どちらを選ぶかを決める目に見える条件:

- `python3 scripts/harnessctl.py --machine mac-main audit; echo $?` が 0 なら穴は消える。そのときは原文 Validation を再実行して 20 行出るかを見る。
- 0 でない（この session では 1、herdr-ops は `drift`）なら、plan が audit の nonzero exit を無視すると一文で言うまで Phase 1 に進まない（案 A）。owner が「grep が `ok-link|drift` に当たれば Validation は足りる」と明示したときだけ案 B。

この session は案 A で止まる。Phase 1 用の sha256 と `/tmp/grok-ops-head` は測れてファイルに残っているが、20 行そろった完了とは扱わない。
