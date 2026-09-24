# grok-ops skill 実装計画

**目的**: 別llmが grok を呼ぶ直前に読む skill が `skills/grok-ops/` として存在し、SKILL.md の冒頭は operator card、中身はホットパスだけ、問題が起きたときは短い FAQ を開き、全文の計測は skill の中に残る。既存の grok-manual.md は消え、global md から grok への言及と Do it yourself 節が無い。
**方式**: herdr-ops と同じ skill package 形。scripts は作らない。SKILL.md は最小の起動手順。`reference/faq.md` は切り分けと FAQ。grok-manual.md を `git mv` で `reference/grok-manual.md` へ移し、数値と根拠が要るときだけ開く。CLAUDE.md から Do it yourself 節と Grok manual 節を消す。
**入力 frame**: grill slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wA5-p1/state.json`(2026-09-18、live questions 0、gate 通過)。plan のどの一文もこの 4 項目のどれかに遡れる。

- outcome: 別llmが grok を呼ぶ直前に読む SKILL.md があり、冒頭は operator card、中身はホットパスだけ。問題が起きたときは短い FAQ を開く。全文は skill の中に残す。既存の grok manual は削除し、global md から grok への言及を無くす。Do it yourself 節自身も全て消す。例: SKILL.md はホットパスだけ、問題用は FAQ
- constraint: 削除する grok manual の全文は herdr-ops と同じく skill の中に持つ。問題が起きたときに開くのは全文ではなく短い FAQ。例: 全文は skill の中、問題用は FAQ
- out_of_scope: 既存の grok manual を残すこと。global md に grok への言及を残すこと。SKILL.md に全文を載せること。Do it yourself 節を残すこと
- done_criteria: SKILL.md の冒頭が operator card で、既存の grok manual が無く、global md から grok への言及が無く、Do it yourself 節が無く、短い FAQ があり、全文が skill の中にある。例: SKILL.md の冒頭が operator card で FAQ があり grok manual が無い

said 逐語(planner が固有名を書いてよい唯一の源): #1 grok manual / skillmd / 別llm / /herdr-ops。#2 SKILL.md / operator card。#3 ホットパスだけ / 全文は manual。#4 削除 / global md から grok への言及を無くす。#5 OK(全文は skill の中)。#6 OK(終わりの観測はファイル状態)。#7 Do it yourself節自身も全て消してOK。#8 はい(問題用は短い FAQ、全文は skill の中に残す)。

## Global Constraints

- 4 slot の文を逐語で守る。SKILL.md はホットパスだけ。問題用は短い FAQ。全文は skill の中に残すが SKILL.md の Read next の先は FAQ。既存の grok manual を残さない。global md に grok への言及を残さない。Do it yourself 節を残さない。
- skill の directory 名・registry key・frontmatter name はすべて `grok-ops`。said #1「/herdr-ops と同様の処理」。herdr-ops が `herdr` を避けたのと同じ理由で `grok` にはしない(`npx skills add` が同名 directory を上書きする、d-ah-20260909-003)。
- Model-facing 本文(SKILL.md)は英語。commit message も英語。plan と STATUS は owner's language。
- SKILL.md と `reference/faq.md` は skill-shape: 前向き、日付なし、履歴なし、`**` なし、U+2014 em-dash なし、手動 hard-wrap なし。SKILL.md body は `shape_gate.py` の `BODY_CAP`(30 * 1024)未満。frontmatter は name + description だけ。移した `reference/grok-manual.md` には `shape_gate.py skill` を掛けない(採らなかった案)。
- 移した `skills/grok-ops/reference/grok-manual.md` は計測台帳そのものなので書き換えない。byte 数は基線 124742(2026-09-20 再測、`wc -c` と `Path.read_bytes()` の 2 経路。旧ピン 124686 は 56 byte ずれで捨てた)。
- scripts/ は作らない。done_criteria はファイル状態であり、live grok spawn ではない。
- commit しない、push しない、`git add -A` しない。触った path だけ dirty に残す。
- install は `python3 scripts/harnessctl.py --machine mac-main install`。machine を省略しない。
- `~/.grok` を glob しない。credential は named file で読む。
- Fable を agent に使わない。
- Validation の expected は command 自身が判定する(`[ "$a" = "$b" ] && echo MATCH`)。registry の skill 総数や今日の日付を expected にしない。alternation は `grep -E`。
- decisions unit は append-only。既存 unit の grok-manual path は歴史なので書き換えない。
- `_dev/plan/` の既存 plan / audit は凍結。触らない。
- `docs/TODO.md` に grok-ops 行を足すのは owner が次の計測を名指した時だけ。本 plan は TODO を増やさない(herdr-ops の未計測を grok-manual 編集へ回した TODO は、grok-manual が移ったあとも trigger `[next grok-manual edit]` のまま残し、本 plan では書き換えない)。

## 採らなかった案

- SKILL.md に grok-manual の全文を載せる ── said #3「いいえ。ホットパスだけ。全文は manual。」
- grok-manual.md を `harness/global/reference/` に残す ── said #4「削除して欲しい」
- Do it yourself 節を残す、または委譲既定の grok 行だけ消す ── said #7「Do it yourself節自身も全て消してOK」
- global CLAUDE.md に skill への誘導を残す ── herdr-ops と同じく「global md から grok への言及を無くす」(said #4)。session は frontmatter description から skill に辿り着く
- herdr-ops 直写しで grok を spawn/wait する scripts を足す ── said #1 は「参照する用の skill」。said #6 の終わりの観測はファイル状態であり、live spawn 3 回ではない。seats の `scripts/grok.py` が既に wiring を機械化している
- skill 名 `grok` ── herdr-ops が `herdr` を避けたのと同じ(d-ah-20260909-003)
- skill 名 `grok-manual` ── SKILL.md が全文であるように読める。said #3 がそれを拒否した
- 移した grok-manual.md を skill-shape する ── 全文を書き換える仕事は frame に無い。計測の日付と根拠は台帳に残す
- `harness/global/reference/herdr-manual.md` と `doc-governance-detail.md` から grok 語をゼロにする ── herdr-ops の「global md」は `harness/global/CLAUDE.md`(と render された `harness/generated/AGENTS.md`)。herdr-manual.md は herdr の文書として残った
- decisions unit の旧 path を書き換える ── append-only
- CLAUDE.md に skill のホットパスを立ち規則として残す ── skill-shape「every session の立ち規則は CLAUDE.md」だが owner は Do it yourself ごと消せと言った。ホットパスは skill にだけある
- 問題が起きたときに grok-manual 全文を開く ── said #8。Read next の先は短い FAQ。全文は数値と根拠が要るときだけ

---

### Phase 0: 基線の確認

**対象**: 読むのみ。`harness/global/reference/grok-manual.md`、`harness/global/CLAUDE.md`、`skills/herdr-ops/SKILL.md`、`registry.toml`、`~/.claude/CLAUDE.md`
**Interfaces**:
  - Consumes: なし
  - Produces: grok-manual.md の byte 数 124742、行数 948、sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`(2026-09-20 再測、`shasum -a 256` と `hashlib.sha256` の 2 経路)、CLAUDE.md の grok 行数 11 と出現 24、operator card は 24–56 行、`~/.claude/CLAUDE.md` の realpath、file `/tmp/grok-ops-head`(Phase 0 の `git rev-parse HEAD`)。Phase 1 が sha256 を写す。Phase 4 が `/tmp/grok-ops-head` を読む。
**Acceptance**: 上の数がこの session の 2 経路と一致する。一致しなければファイルが動いたので Phase 1 に進まない。
**Validation**:
```bash
# grill-exec runs this in --cwd (the lane). Do not cd to main.
# login bash の python3 は /usr/bin/python3 (3.9、tomllib なし)。homebrew を先にする。
export PATH="/opt/homebrew/bin:$PATH"
set -euo pipefail
python3 -c 'from pathlib import Path; p=Path("harness/global/reference/grok-manual.md"); b=p.read_bytes(); assert len(b)==124742 and b.count(b"\n")==948; print("P0-BYTES-OK")'
wc -c -l harness/global/reference/grok-manual.md | grep -q '948  124742' && echo P0-WC-OK
h1=$(shasum -a 256 harness/global/reference/grok-manual.md | awk '{print $1}')
h2=$(python3 -c 'import hashlib; print(hashlib.sha256(open("harness/global/reference/grok-manual.md","rb").read()).hexdigest())')
[ "$h1" = "03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc" ]
[ "$h1" = "$h2" ]
echo P0-SHA-OK
[ "$(grep -ci grok harness/global/CLAUDE.md)" = "11" ] && echo P0-GREP-OK
python3 -c 'from pathlib import Path; t=Path("harness/global/CLAUDE.md").read_text().lower(); assert t.count("grok")==24; print("P0-COUNT-OK")'
awk '/^## 0\. Operator card$/{s=NR} /^## 1\. /{print s, NR-1; exit}' harness/global/reference/grok-manual.md | grep -q '^24 56$' && echo P0-CARD-RANGE-OK
[ "$(python3 -c 'import os;print(os.path.realpath(os.path.expanduser("~/.claude/CLAUDE.md")))')" = "$HOME/harness/agent-harness/harness/global/CLAUDE.md" ] && echo P0-SYMLINK-OK
grep -q '^## Do it yourself$' harness/global/CLAUDE.md && grep -q '^## Grok manual$' harness/global/CLAUDE.md && echo P0-SECTIONS-OK
python3 scripts/skillctl.py validate --help | grep -q 'names'
python3 scripts/skillctl.py validate herdr-ops | grep -qx 'VALID 1 skills'
echo P0-SKILLCTL-OK
python3 scripts/harnessctl.py --help | grep -q '{install,audit' && python3 scripts/harnessctl.py --help | grep -q -- '--machine' && echo P0-HARNESSCTL-OK
python3 scripts/harnessctl.py audit --help >/dev/null
python3 scripts/harnessctl.py --machine mac-main audit > /tmp/grok-ops-p0-audit.txt || true
grep -qE '^target=claude name=herdr-ops status=(ok-link|drift)$' /tmp/grok-ops-p0-audit.txt
echo P0-AUDIT-HELP-OK
grep -q '^\[skills\.herdr-ops\]$' registry.toml && echo P0-HERDR-OPS-BLOCK-OK
python3 scripts/render_harness.py --help | grep -q -- '--check' && python3 scripts/render_harness.py --help | grep -q -- '--machine' && echo P0-RENDER-HELP-OK
out=$(sh skills/rika-chan/reference/detect.sh); d0=$?
[ "$d0" = "0" ] && echo "$out" | grep -q 'detect: 対象ファイルなし' && echo P0-DETECT-OK
outf=$(sh skills/rika-chan/reference/detect.sh harness/global/CLAUDE.md); d1=$?
[ "$d1" = "0" ] && echo "$outf" | grep -q '^detect:' && echo P0-DETECT-FILE-OK
python3 scripts/harnessctl.py install --help | grep -q -- '--dry-run' && echo P0-INSTALL-HELP-OK
python3 scripts/check_decision_records.py --help | grep -q 'Validate per-unit' && echo P0-DECISION-HELP-OK
python3 -c 'from pathlib import Path; t=Path("skills/rika-chan/reference/shape_gate.py").read_text(); assert "shape_gate.py skill <skill-dir>" in t'
echo P0-SHAPE-GATE-OK
[ ! -e skills/grok-ops ]
echo P0-NO-SKILL-DIR
git rev-parse HEAD > /tmp/grok-ops-head
echo P0-HEAD-OK
```
期待: `P0-BYTES-OK`, `P0-WC-OK`, `P0-SHA-OK`, `P0-GREP-OK`, `P0-COUNT-OK`, `P0-CARD-RANGE-OK`, `P0-SYMLINK-OK`, `P0-SECTIONS-OK`, `P0-SKILLCTL-OK`, `P0-HARNESSCTL-OK`, `P0-AUDIT-HELP-OK`, `P0-HERDR-OPS-BLOCK-OK`, `P0-RENDER-HELP-OK`, `P0-DETECT-OK`, `P0-DETECT-FILE-OK`, `P0-INSTALL-HELP-OK`, `P0-DECISION-HELP-OK`, `P0-NO-SKILL-DIR`, `P0-HEAD-OK`, `P0-SHAPE-GATE-OK` の 20 行。
**Escalation**: byte 数・行数・grok 数が上と違う時。基線が動いたので owner に実測値を示して止まる。数を plan に書き戻して進まない。
**うまくいかない時**: `awk` が 24 56 を返さないなら `## 0. Operator card` 見出しを `sed -n '1,80p' harness/global/reference/grok-manual.md` で探し、見出しの正確な文字列で Validation をやり直す。見出しが無いなら Escalation。

---

### Phase 1: skill package(SKILL.md + 全文の移動 + registry)

**対象**:
- create: `skills/grok-ops/SKILL.md`
- create: `skills/grok-ops/reference/`(directory)
- create: `skills/grok-ops/reference/faq.md`
- modify: `harness/global/reference/grok-manual.md` を `git mv` で `skills/grok-ops/reference/grok-manual.md` へ
- modify: `registry.toml`(末尾、herdr-ops ブロックの後に 1 block)
- test: `python3 scripts/skillctl.py validate grok-ops`

**Interfaces**:
  - Consumes: Phase 0 の byte 数 124742、sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`、operator card 範囲 24–56 行、said #1–#8 の固有名（#8 は FAQ）
  - Produces: 存在する `skills/grok-ops/SKILL.md`(frontmatter name が `grok-ops`、`Read next` が先に `reference/faq.md` を指す)。存在する `skills/grok-ops/reference/faq.md`。存在する `skills/grok-ops/reference/grok-manual.md`(sha256 `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`)。無い `harness/global/reference/grok-manual.md`。`registry.toml` の `[skills.grok-ops]`。Phase 2 が CLAUDE.md から Do it yourself 節と Grok manual 節を消し、Phase 3 が旧 path を書き換え、Phase 4 が install する。

`git mv harness/global/reference/grok-manual.md skills/grok-ops/reference/grok-manual.md`。移した file は 1 byte も編集しない。

`registry.toml` の末尾、最後の `[skills.*]` ブロックの後へ:

```
[skills.grok-ops]
source = "skills/grok-ops"
# claude は別llmが grok を呼ぶ面。codex 面(~/.agents/skills)は grok 自身が読む面。herdr-ops と同じ両面。
targets = ["claude", "codex"]
```

`skills/grok-ops/SKILL.md` は英語。frontmatter は name と description だけ。description は 1024 文字未満で、何をするか・何でないか・trigger を含む。trigger は `grok -p`、grok dispatch、grok CLI wiring、`--json-schema`、`--tools`、`--deny`、permission cancel。一文「Not the full grok manual」を入れる(herdr-ops の「Not an explanation of herdr」に対応)。

本文の形:

1. `# grok-ops`
2. 1 段落: 別llmが grok を呼ぶ直前にこのファイルを読む。ホットパスは operator card。run が仕事をしなかったら `reference/faq.md`。数値と根拠が要るときだけ `reference/grok-manual.md`。
3. `## Hot path` 見出しの直後に、operator card の規則。出典は grok-manual.md 24–56 行。skill-shape するので日付・履歴・`**`・「two things that used to be」は落とす。残す規則(検証が grep する語):
   - pin `-m grok-4.6 --effort high`。`--cwd` は repo の path
   - effort は `high`(xhigh は 4.6 にあり 4.5 に無く、max はどちらにも無い)
   - ツールが要る dispatch に `--json-schema` を渡さない。schema は prompt の OUTPUT CONTRACT、`--output-format json`、`text` の last JSON object
   - `--json-schema` は tool-free のときだけ。そのとき読む field は `structuredOutput`
   - `--permission-mode` を渡さない。headless で止めないなら `--always-approve`
   - containment は dispatch 現場の `--deny`。checkout に書いた deny は folder trust まで inert
   - `--tools` の 1 token 失敗は allow-list 全体を void する。`--disallowed-tools` も同じ。canary は tool 数: file/shell の bound=指定 token 数+2。`web_search`/`web_fetch` を含む list は 6 であり 4 ではない。22=allow-list void、32=flag が CLI に未到達。display 名は使わない
   - `--tools` は filter 名(`run_terminal_cmd`、`web_search`)
   - depth 0 は `--disallowed-tools Agent`。`--no-subagents` は効かない
   - 禁止は `--deny 'Bash(rm *)'` の形。bare の typo prefix は inert。pattern は形だけを止め、`unlink` は通る。shell を外すなら bare `Bash`
   - timeout は CLI flag ではない。process を wrap する。既定 900s、seats は 1800s
   - 同じ材料の 2 回目は `--resume <sid>` と `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=35`
   - 200K を超えると rate が倍、 reportedly 超過分ではなく request 全体。window は 500K、list 価格は最初の 200K
   - side effect が無い run は permission cancel を疑う。7 秒で仕事をしたように見える答えも同じ。1 turn で止まったら `--max-turns` を疑うが、X/web の backend search は `num_turns` を増やさないので 1 turn だけでは穴にしない
   - Size the task up, not down。能力の欠如を断言しない。tool を列挙する
   - `--deny NotebookEdit` は bare でも parenthesised でも 1.0.5 で prefix として exit 1。running CLI の prefix を見る
   - この machine は `~/.grok/config.toml` の `[ui]` で always-approve。permission flag を省略しても全部 approve する
   - `grok inspect` は dispatch の cwd で走る。`--cwd` flag は無い。instruction / hooks / skills / MCP / permission の実 load を見る
4. `## Read next`
   - `reference/faq.md`: 切り分けと FAQ。permission cancel、`--json-schema`、`--tools` の void、22/32/bound、timeout。ホットパスで足りないときの次。
   - `reference/grok-manual.md`: 計測の台帳。数値と根拠が要るときだけ。wiring は §4、flag 表は §5.1。問題の切り分けは faq.md で終わり、ここへは戻らない。

`skills/grok-ops/reference/faq.md` は英語、短い、skill-shape。grok-manual を写さない。載せるのは壊れたときの切り分けだけ:
- side effect が無い / 7 秒で仕事をしたように見える → permission cancel。1 turn で止まったら `--max-turns`。X/web の 1 turn は `num_turns` を増やさない。
- ツールが動かない → `--json-schema` を渡していないか。`--tools` の typo で allow-list が void されていないか。canary が 22 なら void、32 なら flag 未到達。
- `--permission-mode` を渡していないか。NotebookEdit deny が prefix で exit 1 していないか。
- timeout は CLI flag ではない。
各項の数値と長い根拠は `grok-manual.md` の節番号だけを指す。faq.md 自身に計測の日付を書かない。

scripts/ も tests/ も作らない。空の scaffolding を置かない。

**Acceptance**: `skills/grok-ops/` が SKILL.md と `reference/faq.md` と `reference/grok-manual.md` を runtime に持つ。SKILL.md の Read next は先に faq.md。全文は SKILL.md に無い。旧 path の grok-manual.md が無い。registry に `[skills.grok-ops]` がある。
**Validation**:
```bash
# grill-exec runs this in --cwd (the lane). Do not cd to main.
# login bash の python3 は /usr/bin/python3 (3.9、tomllib なし)。homebrew を先にする。
export PATH="/opt/homebrew/bin:$PATH"
set -euo pipefail
[ -f skills/grok-ops/SKILL.md ]
[ -f skills/grok-ops/reference/faq.md ]
[ -f skills/grok-ops/reference/grok-manual.md ]
echo P1-FILES-OK
[ ! -e harness/global/reference/grok-manual.md ]
[ ! -L harness/global/reference/grok-manual.md ]
echo P1-OLD-GONE
python3 -c 'import hashlib; h=hashlib.sha256(open("skills/grok-ops/reference/grok-manual.md","rb").read()).hexdigest(); assert h=="03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc"; print("P1-SHA-OK")'
python3 -c '
from pathlib import Path
t=Path("skills/grok-ops/SKILL.md").read_text()
assert t.startswith("---\nname: grok-ops\n")
heads=[ln for ln in t.splitlines() if ln.startswith("## ")]
assert heads and heads[0]=="## Hot path", heads
fm=t.split("---",2)
assert "Not the full grok manual" in fm[1]
for s in ("grok -p","--json-schema","--tools","--deny","permission cancel"):
    assert s in fm[1], s
hot=t.split("## Hot path",1)[1].split("## Read next",1)[0]
assert "operator card" in hot
for s in ("-m grok-4.6","--effort high","--output-format json","--disallowed-tools Agent","--json-schema","run_terminal_cmd","GROK_AUTO_COMPACT_THRESHOLD_PERCENT","permission cancel","grok inspect","--deny","structuredOutput","200K","unlink","num_turns","--permission-mode","--always-approve","--max-turns","--resume","900s","1800s","bound","22","32","web_search","web_fetch","NotebookEdit","Size the task up","always-approve","--cwd"):
    assert s in hot, s
nxt=t.split("## Read next",1)[1]
assert "reference/faq.md" in nxt
assert nxt.find("reference/faq.md") < nxt.find("reference/grok-manual.md")
print("P1-CARD-OK")
'
python3 -c '
from pathlib import Path
t=Path("skills/grok-ops/reference/faq.md").read_text()
assert "permission cancel" in t
assert "--json-schema" in t
assert "--tools" in t
assert "timeout" in t
assert "22" in t
assert "grok-manual.md" in t
n=len(t.encode())
assert n<8000, n
print("P1-FAQ-OK")

'
python3 -c '
import sys
from pathlib import Path
sys.path.insert(0, "skills/rika-chan/reference")
import shape_gate as g
t=Path("skills/grok-ops/SKILL.md").read_text()
body=t.split("---",2)[2]
assert len(body.encode())<g.BODY_CAP, len(body.encode())
print("P1-SIZE-OK")
'
out=$(sh skills/rika-chan/reference/detect.sh skills/grok-ops/SKILL.md skills/grok-ops/reference/faq.md); detect_rc=$?
[ "$detect_rc" = "0" ] || { echo P1-DETECT-RC-$detect_rc; exit 1; }
echo "$out" | grep -q '^detect:' || { echo P1-DETECT-NO-LINE; exit 1; }
echo "$out" | grep -q 'bold-emphasis' && { echo P1-BOLD-HIT; exit 1; } || echo P1-NO-BOLD
echo "$out" | grep -q 'em-dash' && { echo P1-EMDASH-HIT; exit 1; } || echo P1-NO-EMDASH
echo "$out" | grep -q 'history-voice' && { echo P1-HIST-HIT; exit 1; } || echo P1-NO-HIST
python3 scripts/skillctl.py validate grok-ops | grep -qx 'VALID 1 skills'
echo P1-VALIDATE-OK
grep -q '^\[skills\.grok-ops\]$' registry.toml && grep -A3 '^\[skills\.grok-ops\]$' registry.toml | grep -q 'targets = \["claude", "codex"\]' && echo P1-REG-OK
python3 -c '
from pathlib import Path
root=Path("skills/grok-ops")
files=sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name!=".DS_Store")
dirs=sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir())
links=[p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_symlink()]
assert files==["SKILL.md","reference/faq.md","reference/grok-manual.md"], files
assert dirs==["reference"], dirs
assert links==[], links
print("P1-ONLY-THREE-OK")
'
```
期待: `P1-DETECT-NO-LINE` / `P1-BOLD-HIT` / `P1-EMDASH-HIT` / `P1-HIST-HIT` が出ず、`P1-FILES-OK`, `P1-OLD-GONE`, `P1-SHA-OK`, `P1-CARD-OK`, `P1-FAQ-OK`, `P1-SIZE-OK`, `P1-NO-BOLD`, `P1-NO-EMDASH`, `P1-NO-HIST`, `P1-VALIDATE-OK`, `P1-REG-OK`, `P1-ONLY-THREE-OK` の 12 行。
**Escalation**: なし(新規 file と git mv。revert で戻せる)。
**うまくいかない時**:
- `git mv` が dest directory 無しで失敗するなら先に `mkdir -p skills/grok-ops/reference` してから同じ `git mv` をやり直す。
- detect.sh が history-voice を SKILL.md の `20[0-9][0-9]-[0-9][0-9]` で拾うなら、その日付を本文から削って Validation をやり直す。計測の日付は `reference/grok-manual.md` に残っている。
- `skillctl validate` が frontmatter を拒むなら、name が directory 名 `grok-ops` と一致しているか、description が 1024 文字未満かを見て直す。
- `P1-ONLY-THREE-OK` が assert で落ちるなら、SKILL.md と `reference/faq.md` と `reference/grok-manual.md` 以外の file を消す。

---

### Phase 2: global md から grok 言及と Do it yourself 節を消す

**対象**:
- modify: `harness/global/CLAUDE.md`
- modify: `harness/generated/AGENTS.md`(`python3 scripts/render_harness.py` が書く。手で編集しない)
- test: `python3 scripts/render_harness.py --machine mac-main --check`、`grep -ci grok`

**Interfaces**:
  - Consumes: Phase 1 の「無い `harness/global/reference/grok-manual.md`」。Phase 0 の symlink realpath `$HOME/harness/agent-harness/harness/global/CLAUDE.md`。CLAUDE.md の現行 2 節(`## Do it yourself`、`## Grok manual`)と Documentation governance の句「the same two-tier pattern this file uses for the grok manual.」
  - Produces: grok 語が 0 の `harness/global/CLAUDE.md` と `harness/generated/AGENTS.md`。`## Do it yourself` 見出しが無い。`## Grok manual` 見出しが無い。Language policy と Documentation governance は残る。Phase 4 の done_criteria がこれを読む。

`harness/global/CLAUDE.md` から次を削除する:

- `## Do it yourself` 見出しから、その節の最後の bullet(「Read a tool's config or state directory by named file, never by glob. … rotate it.」)まで。節まるごと。
- `## Grok manual` 見出しから、その節の最後の bullet(「A bare grok run reads this file. … not about the model.」)まで。節まるごと。
- 節の前後の空行は 1 行にする。

残すのは `# Global working preferences`、`## Language policy`、`## Documentation governance`。Documentation governance の 2 本目 bullet にある句 `the same two-tier pattern this file uses for the grok manual.` を `the same two-tier pattern described in that reference file.` に置換する。これで CLAUDE.md から grok 語が消える(Phase 0 の残り 1 語がここ)。

手で `harness/generated/AGENTS.md` を編集しない。CLAUDE.md を保存したあと `python3 scripts/render_harness.py --machine mac-main` を走らせる(herdr-ops 実行時、CLAUDE.md だけ直すと generated が stale になり `test_e2e_harness` が落ちた、d-ah-20260909-003 confirmation)。

`~/.claude/CLAUDE.md` は Phase 0 の symlink なので同じ中身になる。

**Acceptance**: `grep -ci grok harness/global/CLAUDE.md` が 0。同じ判定が `harness/generated/AGENTS.md` と `~/.claude/CLAUDE.md` でも 0。`## Do it yourself` と `## Grok manual` が無い。`python3 scripts/render_harness.py --machine mac-main --check` が exit 0。
**Validation**:
```bash
# grill-exec runs this in --cwd (the lane). Do not cd to main.
# login bash の python3 は /usr/bin/python3 (3.9、tomllib なし)。homebrew を先にする。
export PATH="/opt/homebrew/bin:$PATH"
set -euo pipefail
if grep -q '^## Do it yourself$' harness/global/CLAUDE.md; then echo DIY-PRESENT; exit 1; fi; echo P2-DIY-GONE
if grep -q '^## Grok manual$' harness/global/CLAUDE.md; then echo GROKSEC-PRESENT; exit 1; fi; echo P2-GROKSEC-GONE
if grep -q 'Delegation default' harness/global/CLAUDE.md; then echo DIY-BODY-PRESENT; exit 1; fi; echo P2-DIY-BODY-GONE
if grep -q 'named file, never by glob' harness/global/CLAUDE.md; then echo DIY-GLOB-PRESENT; exit 1; fi; echo P2-DIY-GLOB-GONE
if grep -q 'never use Fable' harness/global/CLAUDE.md; then echo DIY-FABLE-PRESENT; exit 1; fi; echo P2-DIY-FABLE-GONE
if grep -q 'Do not report a number you measured once' harness/global/CLAUDE.md; then echo DIY-NUM-PRESENT; exit 1; fi; echo P2-DIY-NUM-GONE
if grep -q 'Delegate for breadth' harness/global/CLAUDE.md; then echo DIY-BREADTH-PRESENT; exit 1; fi; echo P2-DIY-BREADTH-GONE
if grep -q 'Paths in this file are absolute' harness/global/CLAUDE.md; then echo DIY-ABS-PRESENT; exit 1; fi; echo P2-DIY-ABS-GONE
c=$(grep -ci grok harness/global/CLAUDE.md || true); [ "$c" = "0" ] && echo P2-CLAUDE-GREP-OK
python3 -c 'from pathlib import Path; t=Path("harness/global/CLAUDE.md").read_text().lower(); assert t.count("grok")==0; print("P2-CLAUDE-PY-OK")'
python3 scripts/render_harness.py --machine mac-main
python3 scripts/render_harness.py --machine mac-main --check && echo P2-RENDER-OK
g=$(grep -ci grok harness/generated/AGENTS.md || true); [ "$g" = "0" ] && echo P2-AGENTS-GREP-OK
python3 -c 'from pathlib import Path; t=Path("harness/generated/AGENTS.md").read_text().lower(); assert t.count("grok")==0; print("P2-AGENTS-PY-OK")'
[ "$(python3 -c 'import os;print(os.path.realpath(os.path.expanduser("~/.claude/CLAUDE.md")))')" = "$HOME/harness/agent-harness/harness/global/CLAUDE.md" ]
echo P2-SYMLINK-GREP-OK
grep -q '^## Language policy$' harness/global/CLAUDE.md
grep -q 'Forward-only:' harness/global/CLAUDE.md
grep -q '^## Documentation governance$' harness/global/CLAUDE.md
grep -q 'Four roles: TODO' harness/global/CLAUDE.md
echo P2-KEPT-OK
[ "$(grep -c '^## ' harness/global/CLAUDE.md)" = "2" ] && echo P2-HEADS-OK
```
期待: `DIY-PRESENT` / `GROKSEC-PRESENT` / `DIY-BODY-PRESENT` / `DIY-GLOB-PRESENT` / `DIY-FABLE-PRESENT` / `DIY-NUM-PRESENT` / `DIY-BREADTH-PRESENT` / `DIY-ABS-PRESENT` が出ず、`P2-DIY-GONE`, `P2-GROKSEC-GONE`, `P2-DIY-BODY-GONE`, `P2-DIY-GLOB-GONE`, `P2-DIY-FABLE-GONE`, `P2-DIY-NUM-GONE`, `P2-DIY-BREADTH-GONE`, `P2-DIY-ABS-GONE`, `P2-CLAUDE-GREP-OK`, `P2-CLAUDE-PY-OK`, `P2-RENDER-OK`, `P2-AGENTS-GREP-OK`, `P2-AGENTS-PY-OK`, `P2-SYMLINK-GREP-OK`, `P2-KEPT-OK`, `P2-HEADS-OK` の 16 行。
**Escalation**: なし(CLAUDE.md の削除は git で戻せる)。
**うまくいかない時**:
- render_harness.py が stale 以外の理由で exit 1 なら stderr を読む。machine 名の衝突なら `--machine mac-main` を付けて同じ command をやり直す。
- grep -ci が 0 でないなら、残った行を `grep -ni grok harness/global/CLAUDE.md` で出してその行だけ直す。Do it yourself 以外の grok は Documentation governance の句だけが基線。
- `~/.claude/CLAUDE.md` の realpath が Phase 0 と違うなら、symlink を張り直さず owner に realpath を示す(harness の install 面を独断で動かさない)。Phase 2 の CLAUDE.md 本体は進めてよい。symlink 側の 0 件判定だけ Escalation。

---

### Phase 3: 生きている pointer を新 path へ

**対象**:
- modify: `skills/seats/reference/grok-json.md`、`skills/seats/SKILL.md`、`skills/seats/scripts/grok.py`、`skills/seats/scripts/worker.py`、`skills/seats/scripts/tests/test_grok.py`、`skills/seats/scripts/tests/test_worker.py`、`skills/rika-chan/MEMORY.md`、`harness/global/reference/herdr-manual.md`、`contracts/seats-exsource-14.toml`、`skills/exsource/reference/sources.json`、`docs/STATUS.md`(先頭に 1 entry を足すだけ。既存 bullet の旧 path は歴史なので触らない)
- modify しない: `docs/decisions/**`(append-only)、`_dev/plan/**`(凍結)、`docs/TODO.md`(Global Constraints)
- test: 下の leftover grep と `python3 -m pytest skills/seats/scripts/tests -q`

**Interfaces**:
  - Consumes: Phase 1 の新 path `skills/grok-ops/reference/grok-manual.md`。Phase 2 の CLAUDE.md / AGENTS.md は既に grok 0。
  - Produces: 生きている tree(decisions と `_dev/plan` と STATUS の旧 bullet を除く)に文字列 `harness/global/reference/grok-manual.md` が無い状態。Phase 4 が decisions unit を 1 つ足す。

置換は文字列 `harness/global/reference/grok-manual.md` を `skills/grok-ops/reference/grok-manual.md` にする。絶対 path 形 `~/harness/agent-harness/harness/global/reference/grok-manual.md` も同じ新 path の絶対形 `~/harness/agent-harness/skills/grok-ops/reference/grok-manual.md` にする。basename だけの `grok-manual.md §4.6` は、移した file が同じ名なのでコメントとしては残してよい。

`docs/STATUS.md` の先頭 bullet の前に 1 行: `- 2026-09-18. grok-ops ` で始め、skill ができたこと、grok-manual.md を skill の reference へ移したこと、CLAUDE.md から Do it yourself 節と Grok manual 節を消したこと、未 commit であること。

`harness/global/reference/herdr-manual.md` 533 行の `§grok-manual` の直後に `(skills/grok-ops/reference/grok-manual.md)` を足す。他の行は触らない。

**Acceptance**: leftover grep が decisions / `_dev` / STATUS 既存行 / 新 file 自身以外で 0。seats の pytest が OK。
**Validation**:
```bash
# grill-exec runs this in --cwd (the lane). Do not cd to main.
# login bash の python3 は /usr/bin/python3 (3.9、tomllib なし)。homebrew を先にする。
export PATH="/opt/homebrew/bin:$PATH"
set -euo pipefail
python3 - <<'PY'
import subprocess, sys
r = subprocess.run(
    ["grep", "-F", "-rl", "--exclude-dir=.git", "--exclude-dir=_dev",
     "harness/global/reference/grok-manual.md", "."],
    capture_output=True, text=True)
if r.returncode >= 2:
    print("P3-POINTER-GREP-FAIL")
    sys.exit(1)
hits = []
for ln in r.stdout.splitlines():
    if ln.endswith("skills/grok-ops/reference/grok-manual.md"):
        continue
    if ln.endswith("docs/STATUS.md"):
        continue
    if "/docs/decisions/" in ln:
        continue
    if "/docs/archive/" in ln:
        continue
    if "/graphify-out/" in ln:
        continue
    hits.append(ln)
print("P3-POINTER-OK" if not hits else "P3-POINTER-LEFT " + " ".join(hits))
if hits:
    sys.exit(1)
PY
python3 -m pytest skills/seats/scripts/tests -q > /tmp/grok-ops-seats-tests.txt 2>&1
grep -E -q 'passed' /tmp/grok-ops-seats-tests.txt
echo P3-SEATS-TESTS-OK
awk '/^- 2026-09-18\. grok-ops / && /Do it yourself/ && /skill/ && /未 commit/ && /Grok manual/ && /reference/' docs/STATUS.md | grep -q .
echo P3-STATUS-OK
grep -q '§grok-manual' harness/global/reference/herdr-manual.md
grep -n '§grok-manual' harness/global/reference/herdr-manual.md | grep -q 'skills/grok-ops/reference/grok-manual.md'
! grep -q 'harness/global/reference/grok-manual.md' harness/global/reference/herdr-manual.md
echo P3-HERDR-OK
grep -q 'skills/grok-ops/reference/grok-manual.md' skills/seats/scripts/grok.py
grep -q 'skills/grok-ops/reference/grok-manual.md' skills/seats/scripts/worker.py
grep -q 'skills/grok-ops/reference/grok-manual.md' skills/seats/reference/grok-json.md
grep -q 'skills/grok-ops/reference/grok-manual.md' skills/exsource/reference/sources.json
echo P3-NEW-PATH-OK
```
期待: `P3-POINTER-LEFT` / `P3-POINTER-GREP-FAIL` が出ず、`P3-POINTER-OK`, `P3-SEATS-TESTS-OK`, `P3-STATUS-OK`, `P3-HERDR-OK`, `P3-NEW-PATH-OK` の 5 行。
**Escalation**: なし(コメントと STATUS の 1 行。revert で戻せる)。
**うまくいかない時**:
- leftover が `harness/generated/AGENTS.md` なら Phase 2 の render が旧 path を残している。CLAUDE.md に旧 path が残っていないかを見て、残っていれば Phase 2 の置換をやり直してから `python3 scripts/render_harness.py --machine mac-main` を再実行する。
- seats tests が path 文字列を assert して赤なら、test の expected を新 path に合わせて同じ `python3 -m pytest skills/seats/scripts/tests -q` をやり直す。挙動を変えない。
- MEMORY.md の旧 path が prose の中で折れ行なら、その 1 行だけ新 path に置換する。他の MEMORY 行は触らない。

---

### Phase 4: install と done_criteria の観測、decisions

**対象**:
- create: `docs/decisions/units/d-ah-20260918-006.md`(001–005 が既存。005 は grill readings の unit。衝突したら `grep -l 'question: Where does grok operating knowledge live in the house, and under what name?' docs/decisions/units/d-ah-20260918-*.md`)
- create(repo 外): `~/.claude/skills/grok-ops` と `~/.agents/skills/grok-ops` の symlink。`python3 scripts/harnessctl.py --machine mac-main install` が書く
- modify: なし(Phase 1–3 の repo dirty は残したまま)
- test: `audit`、`python3 scripts/check_decision_records.py`、`python3 -m unittest discover -s tests`、`python3 scripts/skillctl.py validate grok-ops`

**Interfaces**:
  - Consumes: Phase 1 の SKILL.md、`reference/faq.md`、全文 file、registry、Read next が faq.md を先に指すこと。Phase 2 の grok 0 の CLAUDE.md と AGENTS.md。Phase 3 の leftover 0。Phase 0 の `/tmp/grok-ops-head`。
  - Produces: `~/.claude/skills/grok-ops` と `~/.agents/skills/grok-ops` が `ok-link`。done_criteria の 4 点+Do it yourself 不在が機械で見える。decisions unit 1 つ。

install:

```
python3 scripts/harnessctl.py --machine mac-main install
python3 scripts/harnessctl.py --machine mac-main audit
```

decisions unit は d-ah-20260909-003 と同じ 8 field、英語。question は逐語 `Where does grok operating knowledge live in the house, and under what name?`。choice は `skills/grok-ops` で始め、SKILL.md が operator card / ホットパス、問題用は `reference/faq.md`、全文は `reference/grok-manual.md`(git mv、byte 124742)、registry targets claude+codex、CLAUDE.md から Do it yourself と Grok manual を削除、global grok 言及 0。rejected は本 plan「採らなかった案」の各行。unknown-then: 移した grok-manual.md の 1.0.0 行でまだ 1.0.5/1.0.24 に更新していないもの、seats `grok.py` をこの skill から呼ぶ再配線、Do it yourself に居た Fable / glob / 絶対 path 規則の次の置き場。retrigger: grok CLI の major が 1.0.5/1.0.24 から動いたとき、SKILL.md の operator card をその CLI で測り直す。confirmation は Phase 0–4 の Validation 出力行。provenance: date=2026-09-18; actor=the session that executes this plan (write that session's product name, e.g. Claude or Codex); model=the model id that session actually used, copied from its own record, or `unknown` if the record has none; basis=said #1–#8 and grok-manual.md §0; kind=new-skill。

**Acceptance**: done_criteria の観測が揃う。SKILL.md の冒頭側に operator card がある。`harness/global/reference/grok-manual.md` が無い。`skills/grok-ops/reference/grok-manual.md` がある。global CLAUDE.md の grok が 0。Do it yourself 節が無い。両面 `ok-link`。decisions checker が緑。触った path が `git status --porcelain` に出る。commit していない。
**Validation**:
```bash
# grill-exec runs this in --cwd (the lane). Do not cd to main.
# login bash の python3 は /usr/bin/python3 (3.9、tomllib なし)。homebrew を先にする。
export PATH="/opt/homebrew/bin:$PATH"
set -euo pipefail
if python3 scripts/harnessctl.py --machine mac-main install; then
  echo P4-INSTALL-OK
  python3 scripts/harnessctl.py --machine mac-main audit > /tmp/grok-ops-audit.txt || true
  echo P4-AUDIT-RC-OK
  grep -q '^target=claude name=grok-ops status=ok-link$' /tmp/grok-ops-audit.txt
  echo P4-CLAUDE-LINK-OK
  grep -q '^target=codex name=grok-ops status=ok-link$' /tmp/grok-ops-audit.txt
  echo P4-CODEX-LINK-OK
else
  echo P4-INSTALL-BLOCKED
fi
python3 -c '
from pathlib import Path
t=Path("skills/grok-ops/SKILL.md").read_text()
heads=[ln for ln in t.splitlines() if ln.startswith("## ")]
assert heads and heads[0]=="## Hot path", heads
assert "operator card" in t.split("## Read next",1)[0]
nxt=t.split("## Read next",1)[1]
assert "reference/faq.md" in nxt
assert nxt.find("reference/faq.md") < nxt.find("reference/grok-manual.md")
print("P4-CARD-OK")
'
python3 -c '
from pathlib import Path
t=Path("skills/grok-ops/reference/faq.md").read_text()
assert "permission cancel" in t and "--json-schema" in t and "timeout" in t
assert "--tools" in t and "22" in t
assert len(t.encode())<8000
print("P4-FAQ-OK")
'
[ ! -e harness/global/reference/grok-manual.md ]
[ ! -L harness/global/reference/grok-manual.md ]
echo P4-OLD-GONE
python3 -c 'import hashlib; h=hashlib.sha256(open("skills/grok-ops/reference/grok-manual.md","rb").read()).hexdigest(); assert h=="03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc"; print("P4-FULL-IN-SKILL")'
c=$(grep -ci grok harness/global/CLAUDE.md || true); [ "$c" = "0" ]
g=$(grep -ci grok harness/generated/AGENTS.md || true); [ "$g" = "0" ]
echo P4-CLAUDE-GROK-OK
if grep -q '^## Do it yourself$' harness/global/CLAUDE.md; then echo DIY-PRESENT; exit 1; fi; echo P4-DIY-GONE
[ "$(grep -c '^## ' harness/global/CLAUDE.md)" = "2" ] && echo P4-HEADS-OK
if grep -q 'Delegation default' harness/global/CLAUDE.md; then echo DIY-BODY-PRESENT; exit 1; fi; echo P4-DIY-BODY-GONE
if grep -q 'never use Fable' harness/global/CLAUDE.md; then echo DIY-FABLE-PRESENT; exit 1; fi; echo P4-DIY-FABLE-GONE
python3 scripts/skillctl.py validate grok-ops | grep -qx 'VALID 1 skills' && echo P4-VALIDATE-OK
u=$(grep -l 'question: Where does grok operating knowledge live in the house, and under what name?' docs/decisions/units/d-ah-20260918-*.md)
[ "$(echo "$u" | grep -c .)" = "1" ]

grep -E -q '^question: Where does grok operating knowledge live in the house, and under what name\?$' "$u"
grep -E -q '^choice:.*skills/grok-ops' "$u"
grep -q 'rejected' "$u"
grep -q 'unknown-then' "$u"
grep -q 'retrigger' "$u"
grep -q 'confirmation' "$u"
grep -q 'P0-BYTES-OK' "$u"
grep -q 'provenance' "$u"
python3 scripts/check_decision_records.py >/dev/null
echo "P4-DECISION-OK $(basename "$u")"
python3 scripts/render_harness.py --machine mac-main --check && echo P4-RENDER-OK
python3 -m unittest discover -s tests > /tmp/grok-ops-root-tests.txt 2>&1
grep -E -q '^OK' /tmp/grok-ops-root-tests.txt
grep -E -q '^Ran [1-9][0-9]* tests' /tmp/grok-ops-root-tests.txt
echo P4-ROOT-TESTS-OK
m=0
for p in skills/grok-ops harness/global/CLAUDE.md harness/generated/AGENTS.md registry.toml docs/STATUS.md; do
  [ -n "$(git status --porcelain -- "$p")" ] || { echo "NOT-DIRTY $p"; m=1; }
done
for p in skills/seats/scripts/grok.py skills/exsource/reference/sources.json harness/global/reference/herdr-manual.md; do
  [ -e "$p" ] || continue
  [ -n "$(git status --porcelain -- "$p")" ] || { echo "NOT-DIRTY $p"; m=1; }
done
[ -n "$(git status --porcelain -- "$u")" ] || { echo "NOT-DIRTY $u"; m=1; }
[ "$m" = 0 ]
echo P4-UNCOMMITTED-LISTED
if git cat-file -e HEAD:skills/grok-ops/SKILL.md 2>/dev/null; then echo P4-COMMITTED; exit 1; else echo P4-NO-COMMIT; fi
if git cat-file -e HEAD:skills/grok-ops/reference/grok-manual.md 2>/dev/null; then echo P4-MOVED-COMMITTED; exit 1; else echo P4-MOVED-UNCOMMITTED; fi
[ -s /tmp/grok-ops-head ]
if [ "$(git rev-parse HEAD)" = "$(cat /tmp/grok-ops-head)" ]; then echo P4-HEAD-UNCHANGED; else echo P4-HEAD-MOVED; fi
```
期待: `DIY-PRESENT` / `DIY-BODY-PRESENT` / `DIY-FABLE-PRESENT` / `NOT-DIRTY` / `P4-COMMITTED` / `P4-MOVED-COMMITTED` が出ず、`P4-INSTALL-OK` または `P4-INSTALL-BLOCKED`。INSTALL-OK のときだけ `P4-AUDIT-RC-OK` `P4-CLAUDE-LINK-OK` `P4-CODEX-LINK-OK`。常に `P4-CARD-OK`, `P4-FAQ-OK`, `P4-OLD-GONE`, `P4-FULL-IN-SKILL`, `P4-CLAUDE-GROK-OK`, `P4-DIY-GONE`, `P4-DIY-BODY-GONE`, `P4-DIY-FABLE-GONE`, `P4-HEADS-OK`, `P4-VALIDATE-OK`, `P4-DECISION-OK d-ah-20260918-006.md`(衝突時は実番号)、`P4-RENDER-OK`, `P4-ROOT-TESTS-OK`, `P4-UNCOMMITTED-LISTED`, `P4-NO-COMMIT`, `P4-MOVED-UNCOMMITTED`, `P4-HEAD-UNCHANGED` または `P4-HEAD-MOVED`。
**Escalation**:
- `harnessctl install` が unmanaged collision で止まる時。`--replace` を独断で付けない。stderr を owner に示す。
- install が `protected runtime state` / `adopt-state` で exit 2 のとき: この lane から live 面へは載せない。P4-INSTALL-BLOCKED を出して file-state の残りを続ける。install は integrate のあと main からやる。
- `audit` が grok-ops 以外の既存 skill を `ok-link` 以外にする時。本 plan は grok-ops 以外の surface を直す範囲に無い。差分を owner に示す。
**うまくいかない時**:
- install が dirty tree を拒むなら、`git status --porcelain` を残したまま `--dry-run` で衝突の有無を見て、衝突が grok-ops の新規 link だけなら同じ command から `--dry-run` を外して再実行する。既存 skill の衝突なら Escalation。
- decisions 番号 005 が既にあるなら `ls docs/decisions/units/d-ah-20260918-*.md` の最大+1 を使い、Validation の `P4-DECISION-OK` はその basename で通す。
- root tests が generated stale で落ちるなら Phase 2 と同じく `python3 scripts/render_harness.py --machine mac-main` を再実行して suite をやり直す。
- Validation が `P4-COMMITTED` / `P4-MOVED-COMMITTED` を出したら、commit してしまった。`git reset` はしない。sha と `git log -1 --format=%H %s` を owner に示す。
- `P4-HEAD-MOVED` は並行 session が HEAD を進めたとき。porcelain が本 plan の path をまだ dirty ならそのまま進む。HEAD が本 plan の commit なら Escalation。
- Phase 4 の dirty list のうち、Phase 3 開始時点で旧 path を含まない file は dirty 検査から外す。
