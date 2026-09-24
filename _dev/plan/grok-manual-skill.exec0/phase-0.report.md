# Phase 0 report

作業ディレクトリ: `~/harness/lane-grok-ops-1` (`lane/grok-ops-1`)
HEAD: `430ab57576a1c55fba0ae93e0e135a373e8d426a` (`/tmp/grok-ops-head` に同じ値を書いた)
結果: **Acceptance 未達。Escalation。Phase 1 に進まない。**

## 1. 触った path

読み取り（対象どおり）:

- `~/harness/lane-grok-ops-1/harness/global/reference/grok-manual.md`
- `~/harness/lane-grok-ops-1/harness/global/CLAUDE.md`
- `~/harness/lane-grok-ops-1/skills/herdr-ops/SKILL.md`
- `~/harness/lane-grok-ops-1/registry.toml`
- `~/.claude/CLAUDE.md`（named file。symlink。realpath は `~/harness/agent-harness/harness/global/CLAUDE.md`）

読み取り（基線の第二経路と比較・drift の切り分け）:

- `~/harness/agent-harness/harness/global/reference/grok-manual.md`
- `~/harness/agent-harness/harness/global/CLAUDE.md`
- `~/harness/lane-grok-ops-1/scripts/harnessctl.py`（`ok-link` / `drift` の判定）
- `~/harness/lane-grok-ops-1/scripts/skillctl.py`（同上）
- `~/.claude/skills/herdr-ops` と `~/.agents/skills/herdr-ops` の symlink 先（named path。glob していない）

書き込み:

- `/tmp/grok-ops-head`（Validation が要求する Phase 0 の成果物）
- この report（`.tmp` を書いてから rename）

触っていない:

- plan 本体 `_dev/plan/grok-manual-skill.md`
- 作業ツリーの tracked file（`git status` は `## lane/grok-ops-1` のみ。dirty なし）
- commit / push / `git add -A` なし
- `herdr server stop` / `herdr update` / 引数なし herdr leaf / `herdr machine` なし
- `~/.grok` の glob なし

## 2. Acceptance を満たしたと言える根拠

満たしていない。plan が固定した grok-manual.md の byte 数と sha256 が、この session の 2 経路と一致しない。Escalation: 「byte 数・行数・grok 数が上と違う時。基線が動いたので owner に実測値を示して止まる。数を plan に書き戻して進まない。」

| 項目 | plan（2026-09-18） | 経路1 | 経路2 | 一致 |
|---|---|---|---|---|
| bytes | 124686 | `wc -c` → 124742 | `Path.read_bytes()` → 124742 | 否 |
| 行数（改行数） | 948 | `wc -l` → 948 | `b.count(b"\n")` → 948 | 是 |
| sha256 | `48012f42f971d6455ce65f41a19ff82e7b2e1613e3c25353558bbb6ce4d29a4c` | `shasum -a 256` → `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc` | `hashlib.sha256` → 同じ | 否（2経路同士は一致） |
| CLAUDE.md `grep -ci grok` | 11 | `grep -ci` → 11 | 行単位の `in ln.lower()` → 11 | 是 |
| CLAUDE.md `"grok"` 出現 | 24 | `read_text().lower().count("grok")` → 24 | 同上を main checkout でも再測 → 24 | 是 |
| operator card | 24–56 行 | `awk` → `24 56` | 見出し `## 0. Operator card` が 24 行目、`## 1. Standing defaults` が 58 行目（終端 56） | 是 |

同じ 2 経路を main checkout（`~/harness/agent-harness`、HEAD 同じ `430ab575`）でも取った。bytes 124742、nl 948、sha256 `03bcd31f…` で worktree と同一。ファイルは worktree だけが動いたのではなく、main も同じ内容。

差分の出所（`git diff 2281da14 HEAD -- harness/global/reference/grok-manual.md`）:

- 旧 blob `2281da14:harness/global/reference/grok-manual.md` は bytes 124686、nl 948、sha256 `48012f42f971d6455ce65f41a19ff82e7b2e1613e3c25353558bbb6ce4d29a4c`（plan の基線と一致。`git cat-file -s` と `hashlib.sha256` の 2 経路）。
- HEAD `430ab575`（2026-09-20、「retire the recall skill and repository, MCP registration first」）が 1 行だけ置換。`+56` bytes、行数は 948 のまま。
- 置換箇所は 688 行: `One live MCP server, \`recall\`` → `One live MCP server, \`recall\` ── retired 2026-09-20, so a bare run now loads none`。
- 同じ commit が `harness/global/CLAUDE.md` 31 行も置換したが、`grok` の行数 11 と出現 24 は変わっていない。

よって「ファイルが動いたので Phase 1 に進まない」。

Validation の 20 行のうち、この session で出たもの:

- 出なかった: `P0-BYTES-OK`, `P0-WC-OK`, `P0-SHA-OK`（上の不一致。最初の `assert` で script は止まった）
- 出た（assert のあと独立に再走させて確認）: `P0-GREP-OK`, `P0-COUNT-OK`, `P0-CARD-RANGE-OK`, `P0-SYMLINK-OK`, `P0-SECTIONS-OK`, `P0-SKILLCTL-OK`, `P0-HARNESSCTL-OK`, `P0-HERDR-OPS-BLOCK-OK`, `P0-RENDER-HELP-OK`, `P0-DETECT-OK`, `P0-DETECT-FILE-OK`, `P0-INSTALL-HELP-OK`, `P0-DECISION-HELP-OK`, `P0-SHAPE-GATE-OK`, `P0-NO-SKILL-DIR`, `P0-HEAD-OK`
- worktree から走らせると出ない: `P0-AUDIT-HELP-OK`（`status=drift`）。plan 本文どおり `cd ~/harness/agent-harness` した subshell では `target=claude name=herdr-ops status=ok-link` と `target=codex name=herdr-ops status=ok-link` が出る。installed symlink の実体は main checkout の `skills/herdr-ops` なので、worktree の `skill.source` と `dest.resolve()` が不一致になる。これは Escalation の対象（byte / 行 / grok 数）ではない。止めているのは grok-manual.md の byte/sha だけ。

## 3. Validation の command を自分で走らせた結果

作業ディレクトリ制約のため `cd ~/harness/agent-harness` は使わず、同等の tree である worktree で走らせた。`set -euo pipefail` のままなので、最初の assert で終わる。

```
Traceback (most recent call last):
  File "<string>", line 1, in <module>
    from pathlib import Path; p=Path("harness/global/reference/grok-manual.md"); b=p.read_bytes(); assert len(b)==124686 and b.count(b"\n")==948; print("P0-BYTES-OK")
                                                                                                          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError
```

続けて、同じ command の残りを `set -e` なしで走らせた出力（計測。plan の Validation ブロックそのものではない）:

```
P0-GREP: 11
P0-GREP-OK
count 24
P0-COUNT-OK
card-range: 24 56
P0-CARD-RANGE-OK
realpath: ~/harness/agent-harness/harness/global/CLAUDE.md
P0-SYMLINK-OK
P0-SECTIONS-OK
skillctl-help-names-OK
VALID 1 skills
P0-SKILLCTL-OK
P0-HARNESSCTL-OK
audit-help-exit0
target=claude name=herdr-ops status=drift
target=codex name=herdr-ops status=drift
P0-AUDIT-HELP-FAIL
P0-HERDR-OPS-BLOCK-OK
P0-RENDER-HELP-OK
detect_exit=0
detect: 対象ファイルなし
P0-DETECT-OK
detect_file_exit=0
detect: existence 系 detector 候補 18 件(use-vs-mention・自己参照 FP・自分が足した行かはモデルが判断)
  [em-dash] 2件
    harness/global/CLAUDE.md:11  - Must-read-minimum state layer (optional, per-repo): two files opened at every session start — know
    harness/global/CLAUDE.md:15  - Delegation default: grok, not claude. Wherever a spawn chooses its own harness — a shell-launched 
  [history-voice] 3件
    harness/global/CLAUDE.md:15  - Delegation default: grok, not claude. Wherever a spawn chooses its own harness — a shell-launched 
    harness/global/CLAUDE.md:19  - Paths in this file are absolute on purpose. The repo nests a directory named `harness` inside a re
    harness/global/CLAUDE.md:31  - A bare grok run reads this file. grok scans claude's directories by default, so on every run from 
  [negative-no-positive] 13件 (対の positive があるか読む)
    harness/global/CLAUDE.md:6  - Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs
    harness/global/CLAUDE.md:10  - Four roles: TODO = what is next, STATUS = where things stand and is rewritten each session, decisi
    harness/global/CLAUDE.md:11  - Must-read-minimum state layer (optional, per-repo): two files opened at every session start — know
    harness/global/CLAUDE.md:15  - Delegation default: grok, not claude. Wherever a spawn chooses its own harness — a shell-launched 
    harness/global/CLAUDE.md:16  - Agent model policy: never use Fable models for agents.
    harness/global/CLAUDE.md:17  - Delegate for breadth (fan-out search), not for judgments that should be grounded in primary source
    harness/global/CLAUDE.md:18  - Do not report a number you measured once. Re-derive it by a second route before it becomes evidenc
    harness/global/CLAUDE.md:20  - Read a tool's config or state directory by named file, never by glob. Credential files sit beside 
    harness/global/CLAUDE.md:25  - Do not hand grok a task down a tier because it is grok. 4.6 beats 4.5 on every benchmark its vendo
    harness/global/CLAUDE.md:26  - Two claims this file used to carry are withdrawn, and both were load-bearing. Terminal-shaped loop
    harness/global/CLAUDE.md:27  - Never assert grok lacks a capability, and never assume a tool's arguments - enumerate its tools an
    harness/global/CLAUDE.md:28  - Launch shape: `grok -p <prompt> -m grok-4.6 --effort high --output-format json`, with the schema w
    harness/global/CLAUDE.md:30  - Cost has a 200K cliff that doubles the rate on the whole request, so chunk to stay under it. This 
P0-DETECT-FILE-OK
P0-INSTALL-HELP-OK
P0-DECISION-HELP-OK
P0-SHAPE-GATE-OK
P0-NO-SKILL-DIR
P0-HEAD-OK
HEAD=430ab57576a1c55fba0ae93e0e135a373e8d426a
cwd=~/harness/lane-grok-ops-1
```

byte / sha の実測（2 経路）:

```
=== wc ===
     948  124742 harness/global/reference/grok-manual.md
=== python Path.read_bytes ===
bytes 124742
newlines 948
endswith_nl True
=== shasum ===
03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc  harness/global/reference/grok-manual.md
=== hashlib ===
03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc
```

## 4. 穴

一件。plan が凍結した grok-manual.md 基線（124686 / 948 / `48012f42…`、2026-09-18）は commit `2281da14` の blob であり、HEAD `430ab575`（2026-09-20）で +56 bytes・sha 変更済み。行数と CLAUDE.md の grok 数は残っている。plan は書き換えない。数を plan に書き戻して進まない。

選べる案:

- **A. 基線を HEAD に取り直す。** 新しい数は bytes 124742、nl 948、sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`（`wc`/`Path.read_bytes`、`shasum`/`hashlib`）。Phase 1 の sha 写し先もこれに合わせる。`git mv` は現ファイルを触らず移すので、移した先の byte 数は 124742 になる。
- **B. grok-manual.md を `2281da14` の blob に戻してから Phase 0 をやり直す。** plan の 124686 / `48012f42…` が再び合う。CLAUDE.md 31 行の recall 退役文は残ったままだと manual と食い違う。両方戻すなら `430ab575` の当該 2 ファイル分を巻き戻すことになる。

どちらを選ぶかの目に見える条件:

- 430ab575 の recall 退役（manual 688 行と CLAUDE.md 31 行）を、移す計測台帳の現行の文として残すなら **A**。条件: owner が「基線は HEAD `430ab575` の 124742 / `03bcd31f…`」と Phase 0/1 の expected を取り直すと言ったとき。
- plan に書いてある 124686 を動かさず、`git mv` 後も `shape_gate.py` を掛けない計測台帳の byte 数が 124686 のままである必要があるなら **B**。条件: owner が「430ab575 の manual 1 行は本 plan の入力ではない。2281da14 の blob を移せ」と言ったとき。

この worker はどちらも選ばない。Escalation は owner の手番。
