# grok-manual-skill 実装計画 ── 監査履歴

plan 本体: `_dev/plan/grok-manual-skill.md`。1 行 = 1 往復。収束 = `rounds.py count` が 0。raw は `~/.claude/seats-rounds/grok-manual-skill-13805e17/`。

## frame-doubt (coldread、slot table 非表示)

- dest `_dev/plan/grok-manual-skill.frame-doubt/g1/00-coldread.json`、$0.53、grok-4.7。
- `frame_doubt.py diff` は outcome / out_of_scope / done_criteria で live-only `SKILL.md`。seat の significance は `SKILL.md` を日本語に接着して書いており、`proper_tokens` の `\b` が拾えない。said #2 が `SKILL.md` を含むので owner 未発言の名ではない。frame は保つ。

## seats 第 1 世代

- 席: coldread(coverage)、assumption(interfaces)、attacker(validations)、citation(citations)。grill-plan の first generation。
- 未表示: grill の経緯(coldread)、既に書いた仮定の一覧(assumption)、設計意図(attacker)、主張が正しいか(citation)。
- `rounds.py open --plan _dev/plan/grok-manual-skill.md --seats coldread,assumption,attacker,citation`。state `~/.claude/seats-rounds/grok-manual-skill-13805e17`。

- round 1 count: `seats-rounds grok-manual-skill-13805e17 round 1: 0 findings but holes ['coldread', 'assumption', 'attacker', 'citation'] — a hole is not zero. DO NOT STOP`。4 席とも grok TimeoutExpired 1800s。
- 処置: brief を計画本体だけに縮小(grok-manual.md 全文を開くな、max 8 findings)。`SEATS_PARALLEL=2`。
- round 2 count: `seats-rounds grok-manual-skill-13805e17 round 2: 1 findings but holes ['coldread', 'assumption', 'attacker'] — a hole is not zero. DO NOT STOP`。citation だけ着地。coldread/assumption/attacker は再び 1800s timeout。
- 処置: r2-citation-0 folded。plan 114 行「数秒で何も起きない run は permission cancel」を grok-manual.md:47 の文(side effect が無い / 7秒で仕事をしたように見える / 1 turn なら `--max-turns`)に直した。CLAUDE.md の「ended in a second or two with nothing to show」は Do it yourself 節の別文。次 round は grok が 2 回 timeout したので `--substitute-runtime grok=codex`(fallback run)。
- round 3 count: `seats-rounds grok-manual-skill-13805e17 round 3: 21 findings (coldread=3, assumption=8, attacker=8, citation=2), 21 without disposition — NOT ZERO. DO NOT STOP`。runtime は 4 席とも codex。
- 処置: 20 folded、1 refuted(r3-coldread-2: global md は herdr-ops と同じく CLAUDE.md。herdr-manual.md に grok が残るのは採らなかった案)。plan 側は sha256 pin、Hot path が最初の `##`、DIY 本文の残骸 grep、detect/skillctl/harnessctl/render/check_decision --help、leftover に json/txt/sh と pipefail、audit pipefail、body の 30KB、`git cat-file HEAD:skills/grok-ops/SKILL.md` で未 commit、X/web 1 turn を `--max-turns` にしない。
- round 4 count: `seats-rounds grok-manual-skill-13805e17 round 4: 23 findings (coldread=3, assumption=7, attacker=8, citation=5), 23 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 22 folded、1 refuted(r4-coldread-0: ホットパスだけは全文対比、herdr-ops も Hot path 以外の見出しを持つ)。card 語を増やす、detect の file 引数と rc、install --help、leftover を subprocess 1 本、dirty list を Phase 3 全 path、dirs==[reference]、wc の生出力を捨てる、provenance の actor/model を書き方で固定。
- round 5 count: `seats-rounds grok-manual-skill-13805e17 round 5: 19 findings (coldread=3, assumption=7, attacker=8, citation=1), 19 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 14 folded、5 refuted(Phase 3 leftover が completeness、8 field は d-ah-20260909-003 写し、git/wc/unittest は POSIX、STATUS 旧 path は歴史)。Hot path 内だけ token 検査、description 検査、detect rc、HIT は exit 1、DIY sentinel 追加、leftover 失敗は exit 1、moved file の未 commit、canary の 3 値の意味。
- round 6 count: `seats-rounds grok-manual-skill-13805e17 round 6: 14 findings (coldread=2, assumption=0, attacker=8, citation=4), 14 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 13 folded、1 refuted(STATUS 日付は grill 日 2026-09-18)。frontmatter trigger 全語、CLAUDE.md の `##` は 2、old path は `! -L`、Read next に path、grep -F、skip は endswith、Ran [1-9] tests、P4 sha256、canary 6≠4、`--disallowed-tools` 同罠、900s/1800s、200K は request 全体。
- round 7 count: `seats-rounds grok-manual-skill-13805e17 round 7: 15 findings (coldread=0, assumption=8, attacker=7, citation=0), 15 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 13 folded、2 refuted(said は plan 冒頭、detect.sh に --help 無し)。render に `--machine mac-main`、Phase 1 Produces に旧 path 不在、forbidden マーカーは exit 1、decision の 8 field grep、STATUS に Do it yourself。
- round 8 count: `seats-rounds grok-manual-skill-13805e17 round 8: 18 findings (coldread=1, assumption=6, attacker=8, citation=3), 18 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 16 folded、2 refuted(token grep は floor、Terminal-Bench 履歴は skill-shape 禁止)。全 Validation に `set -euo pipefail`、DIY 残骸は if/exit 1、`--exclude-dir=decisions`、STATUS 同一行 awk、render 残件に `--machine`、NotebookEdit と Size the task up。
- round 9 count: `seats-rounds grok-manual-skill-13805e17 round 9: 12 findings (coldread=0, assumption=4, attacker=8, citation=0), 12 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 10 folded、2 refuted(新 manual は endswith skip、grok --help は §0 の写し)。`cmd && echo OK` を独立した `[ ]` / grep 行に分解して set -e が止まる。Phase 1 Produces の「CLAUDE.md を消し」を 2 節削除に訂正。
- round 10 count: `seats-rounds grok-manual-skill-13805e17 round 10: 13 findings (coldread=1, assumption=2, attacker=8, citation=2), 13 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 10 folded、3 refuted(## 2 で節全体、confirmation は自 run、dirty skip 済み)。残る && を分解、symlink 0、STATUS に 未 commit、§grok-manual 行に新 path、question 全文、always-approve、NotebookEdit parenthesised。
- round 11 count: `seats-rounds grok-manual-skill-13805e17 round 11: 5 findings (coldread=0, assumption=2, attacker=3, citation=0), 5 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 5 folded。Phase 0 に skill dir 不在と HEAD sha。Phase 4 は HEAD 不変。symlink realpath 再確認。question 行アンカー。
- round 12 count: `seats-rounds grok-manual-skill-13805e17 round 12: 11 findings (coldread=0, assumption=4, attacker=5, citation=2), 11 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 9 folded、2 refuted(confirmation は 期待トークン、dirty skip は うまくいかない時)。`/tmp/grok-ops-head` を Interfaces に、leftover は `/docs/decisions/` を path で skip、STATUS に Grok manual、choice: 行、HEAD 不変のみ、`--cwd`、size は shape_gate.py BODY_CAP。
- round 13 count: `seats-rounds grok-manual-skill-13805e17 round 13: 5 findings (coldread=0, assumption=1, attacker=4, citation=0), 5 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 5 folded。Phase 0 で shape_gate.py を herdr-ops に。retained 節の本文 grep。unittest `^OK`。pipefail を P4 全体で維持。
- round 14 count: `seats-rounds grok-manual-skill-13805e17 round 14: 3 findings (coldread=0, assumption=0, attacker=2, citation=1), 3 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 2 folded、1 refuted(moved manual は skill-shape しない)。STATUS に reference、confirmation に P0-BYTES-OK、SKILL.md の size は BODY_CAP だけ。
- round 15 count: `seats-rounds grok-manual-skill-13805e17 round 15: 1 findings but holes ['attacker'] — a hole is not zero. DO NOT STOP`。attacker は `exit 1: Your workspace is out of credits`。coldread/citation は 0。assumption 1 件は folded。次は grok=opus(fallback; codex attacker が credit 切れ)。
- round 16 count: `seats-rounds grok-manual-skill-13805e17 round 16: 21 findings (coldread=5, assumption=6, attacker=7, citation=3), 21 without disposition — NOT ZERO. DO NOT STOP`。runtime opus。`--fresh` で対話履歴が切れたため再発見が混ざる。
- 処置: 18 folded、3 refuted。leftover は graphify-out と docs/archive を skip、STATUS に reference、herdr-manual 533 に path を足す、audit 行を Phase 0 で測る、validate herdr-ops、sources.json を Phase 3 対象、shape_gate を herdr-ops に掛けない、HEAD-MOVED 許容、unit 006、registry は末尾、`[ui]` のみ。
- 監査は zero に達していない。codex 側は r14=3 → r15=1+attacker hole。opus 切替が r16=21 を開いた。plan 本文は `_dev/plan/grok-manual-skill.md`。
- 2026-09-19 said #8: 問題が起きたときに開くのは短い FAQ。全文は skill の中に残す。plan を三段に直した: SKILL.md → `reference/faq.md` → `reference/grok-manual.md`。seats 再監査はしていない。
- 2026-09-20 FAQ 後の座席を新規 open --force。grok、SEATS_PARALLEL=2。
- round 1 count: `seats-rounds grok-manual-skill-13805e17 round 1: 21 findings (coldread=6, assumption=7, attacker=8, citation=0), 21 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 14 folded、7 refuted。faq 8000 byte と必須語、Read next から §6 を外す、P4 が faq を先に指す、pytest、AGENTS.md grok 0、dirty は存在する pointer だけ。冒頭は herdr-ops 形、STATUS 日付は grill 日、unit は question で探す。
- round 2 count: `seats-rounds grok-manual-skill-13805e17 round 2: 4 findings (coldread=0, assumption=2, attacker=2, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP`
- 処置: 4 folded。Phase 3 は pytest、decisions に FAQ と said #8、P4-FAQ に --tools/22、NEW-PATH に worker.py と grok-json.md。
- round 3 count: `seats-rounds grok-manual-skill-13805e17 round 3: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged`
- FAQ 追加後の座席はここで閉じた。runtime grok。実行はしていない。
