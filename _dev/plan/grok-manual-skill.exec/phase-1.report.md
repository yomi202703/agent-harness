# Phase 1 report: grok-ops skill package

Lane: `~/harness/lane-grok-ops-1` @ `430ab57576a1c55fba0ae93e0e135a373e8d426a` (`lane/grok-ops-1`, same tree as `main`).
Verdict: **stopped before any write**. Plan の Phase 1 Validation が pin する grok-manual の sha256 / byte 数が、HEAD 上の file と一致しない。package は作っていない。`git mv` もしていない。registry も触っていない。

---

## 1. 触った path

Repo 内: **なし**。

作成しなかったもの:

- `skills/grok-ops/SKILL.md`
- `skills/grok-ops/reference/faq.md`
- `skills/grok-ops/reference/grok-manual.md`
- `registry.toml` の `[skills.grok-ops]`

残っているもの:

- `harness/global/reference/grok-manual.md` (旧 path のまま)
- `skills/grok-ops/` は存在しない

この report 自身は brief が名指した completion signal で、作業結果ではない。

---

## 2. Acceptance

満たしていない。根拠:

- `skills/grok-ops/` が無い。SKILL.md / faq.md / 移した grok-manual.md が無い。
- 旧 path `harness/global/reference/grok-manual.md` が残っている。
- `registry.toml` に `[skills.grok-ops]` が無い。
- Read next / operator card / 全文の配置は、file が無いので観測できない。

Phase 1 Escalation は「なし」。止めた理由は Escalation ではなく、brief の「plan に穴があったら直さずに report へ穴として書いて止めてください」。穴は §4。

---

## 3. Validation の出力

Plan 本文の Validation は `cd ~/harness/agent-harness` から始まる。作業 cwd は lane (`~/harness/lane-grok-ops-1`) で、HEAD は main と同じ `430ab575`。package 未作成なので最初の `[ -f skills/grok-ops/SKILL.md ]` で落ちる。lane から plan の先頭 4 行だけを走らせた:

```
[ -f skills/grok-ops/SKILL.md ]
[ -f skills/grok-ops/reference/faq.md ]
[ -f skills/grok-ops/reference/grok-manual.md ]
echo P1-FILES-OK
```

出力 (empty stdout, `set -e`):

```
P1-VALIDATION-EXIT=1
```

期待 12 行 (`P1-FILES-OK` … `P1-ONLY-THREE-OK`) は 0 行。穴を確認するために、**移す前の** 現行 file へ Phase 1 が pin する sha を 2 経路で当てた出力が次。これが止まりの観測。

```
h1=03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc
h2=03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc
SHA-TWO-ROUTE-MATCH
P1-SHA-MISMATCH
bytes 124742
newlines 948
     948  124742 harness/global/reference/grok-manual.md
=== git mv source still at old path ===
-rw-r--r--@ 1 ivymee  staff  124742 Sep 20 02:31 harness/global/reference/grok-manual.md
GROK-OPS-ABSENT
=== HEAD ===
430ab57576a1c55fba0ae93e0e135a373e8d426a
=== tmp phase0 head ===
NO-TMP-HEAD
```

`h1` は `shasum -a 256`、`h2` は `hashlib.sha256(Path.read_bytes())`。2 経路は一致する。plan の expected `48012f42f971d6455ce65f41a19ff82e7b2e1613e3c25353558bbb6ce4d29a4c` (124686 bytes) とは一致しない。`/tmp/grok-ops-head` は無い (Phase 0 はこの machine 上で完走していない)。

`python3 scripts/skillctl.py validate grok-ops` は走らせていない。registry に key が無く、source dir も無い。

---

## 4. 穴 (一件)

Phase 1 は Phase 0 基線 sha256 `48012f42f971d6455ce65f41a19ff82e7b2e1613e3c25353558bbb6ce4d29a4c` / 124686 bytes を Consumes し、移した file がそれと byte 一致することを Acceptance / Validation (`P1-SHA-OK`) にする。その blob は commit `2281da14` (`2026-09-10`, `--json-schema` 再計測) の `harness/global/reference/grok-manual.md`。

HEAD `430ab575` (`2026-09-20 01:01:37 +0800`, `retire the recall skill and repository, MCP registration first`) は同じ path を 124742 bytes / sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc` に更新している。行数はどちらも 948。差は 1 行だけ:

```
- | One live MCP server, `recall` | `~/.claude.json` | `mcps` |
+ | One live MCP server, `recall` ── retired 2026-09-20, so a bare run now loads none | `~/.claude.json` | `mcps` |
```

(`git diff 2281da14 430ab575 -- harness/global/reference/grok-manual.md`)

plan は凍結なので expected sha をこちらで書き戻さない。移した file は 1 byte も編集しない、とも plan が言う。現行 file を `git mv` すると `P1-SHA-OK` が assert で落ちる。2281da14 の中身に戻してから `git mv` すると、recall 退役の 1 行が台帳から消える。どちらも Phase 1 を plan 通り完走できない。

named file `~/.claude.json` を key 名だけ読んだ: `mcpServers` は空、`recall_in_mcpServers` は False。`recall` という key は `/skillUsage/recall` に 1 件 (usage 統計で、MCP server ではない)。いまの machine では 430ab575 の「bare run now loads none」が真。

### 選べる案

1. **expected を現行 HEAD に差し替えて Phase 1 を再走**。pin は sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`、byte 数 124742。worker は plan を書き換えない。owner が plan の Consumes / Validation を直すか、brief で「現行 sha で P1-SHA-OK を読め」と上書きする。そのあと lane で `git mv` + SKILL.md + faq.md + registry を plan 通りやる。
2. **grok-manual.md を `2281da14` の blob に戻してから plan 通り Phase 1 を走らせる**。expected sha / 124686 が通る。recall 退役の 1 行は台帳から消える。
3. **現行 file を無編集で `git mv` し、P1-SHA-OK だけ失敗として後続へ進む**。plan の期待は 12 行で、これは Validation を黙って緩める。採らない。

### どちらを選ぶかの目に見える条件

`~/.claude.json` の `mcpServers` に `recall` が無いか。

- 無い (いま無い) → 430ab575 の 1 行が台帳として真。案 1。
- 有る → 退役行は嘘になる。案 2 で 2281da14 に戻すか、その場の MCP 状態を測り直してから expected を決める。

plan を直すのは owner。この worker はどちらも選ばず、package を作らずに止める。
